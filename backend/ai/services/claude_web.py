"""Viết nội dung chữ bằng trang web claude.ai qua một cửa sổ Edge/Chrome THẬT, không cần API key.

Cùng cách làm với `chat_web` (DeepSeek): điều khiển trình duyệt thật qua DevTools, không giả UA, không che dấu hiệu tự động
hoá. Hồ sơ riêng `data/login/claude-web/` (khi bật trình duyệt chung thì dùng hồ sơ chung, xem `trinh_duyet_chung`). Người dùng
đăng nhập MỘT lần bằng cửa sổ riêng không có cổng gỡ lỗi (Google từ chối đăng nhập trong trình duyệt có cổng gỡ lỗi), nên dùng
TÀI KHOẢN PHỤ. Cookie/token nằm trong hồ sơ trình duyệt, không đọc, không log, không đưa vào thông báo lỗi.

Khác `chat_web`: MỖI lượt hỏi mở một cuộc trò chuyện MỚI (`https://claude.ai/new`). Mỗi prompt của tab Nội dung tự đủ bối cảnh
và các bài phải đứng độc lập, nên không cần (và không muốn) trộn ngữ cảnh giữa các lượt. Đổi lại mỗi lượt để lại một cuộc trò
chuyện trong lịch sử tài khoản; link cuộc đó được trả về để lưu cạnh bài.

Khác `chat_web` thứ hai: khoá và phiên riêng, nên việc viết bài bằng Claude không chặn việc dịch bằng DeepSeek.

Giao diện claude.ai thay đổi thì chỉnh bằng biến môi trường: CLAUDE_INPUT_SELECTOR (ô nhập), CLAUDE_MESSAGE_SELECTOR (khối
câu trả lời của trợ lý), CLAUDE_STREAMING_SELECTOR (dấu "đang viết"); CLAUDE_SHOW=1 hiện cửa sổ để nhìn. Các bộ chọn mặc định
CHƯA kiểm trên trang thật (cần đăng nhập): nếu "không thấy ô chat" hoặc "không thấy câu trả lời" thì đây là nơi đầu tiên chỉnh.
"""

import atexit
import json
import os
from pathlib import Path
import secrets
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services.canh_phien_ranh import canh_phien_ranh
from backend.ai.services import chat_web, cho_xac_minh
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.database.luu_tru import doc_json, ghi_json
from backend.ai.services.loi_ai_web import theo_doi

LABEL = "Claude"
URL_TRANG_CHU = "https://claude.ai/"
URL_CUOC_MOI = "https://claude.ai/new"
TIEN_TO_CUOC = "https://claude.ai/chat/"
CONFIG_FILE = Path(os.environ.get("CLAUDEWEB_FILE") or THU_MUC_DU_LIEU / "claudeweb.json")
PROFILE_DIR = Path(os.environ.get("CLAUDEWEB_DIR") or THU_MUC_DU_LIEU / "login") / "claude-web"
SHOW = os.environ.get("CLAUDE_SHOW", "0") == "1"
INPUT_SELECTOR = os.environ.get("CLAUDE_INPUT_SELECTOR") or 'div[contenteditable="true"].ProseMirror, div[contenteditable="true"][role="textbox"], textarea'
# Khối câu trả lời của trợ lý: thử LẦN LƯỢT các bộ chọn (cái đầu tiên có khối nằm sau tin của lượt này thì dùng). Tên class của claude.ai đã đổi theo thời gian
# và CHƯA kiểm trên trang thật, nên ngoài các bộ chọn này còn có cách tìm theo CẤU TRÚC (anh em kế tiếp của tin người dùng, xem _STATE_SCRIPT).
MESSAGE_SELECTORS = [x.strip() for x in (os.environ.get("CLAUDE_MESSAGE_SELECTOR") or "").split("|") if x.strip()] or [
    ".font-claude-response", ".font-claude-message", '[data-testid="assistant-message"]', "[data-is-streaming]"]
MESSAGE_SELECTOR = ", ".join(MESSAGE_SELECTORS)
STREAMING_SELECTOR = os.environ.get("CLAUDE_STREAMING_SELECTOR") or '[data-is-streaming="true"], button[aria-label*="Stop" i]'

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45
ASK_TIMEOUT = 300             # kế hoạch 18 bài là câu trả lời dài (vài nghìn chữ)
CHECK_QUEUE_TIMEOUT = 15
CHECK_READY_TIMEOUT = 25
QUEUE_TIMEOUT = 1800          # giây một lời gọi chờ tới lượt (lịch và nút bấm tay xếp hàng cùng một cửa sổ)
POLL = 1.0
SETTLE = 2.0                  # giây câu trả lời đứng yên và đủ định dạng mới coi là xong
GIVE_UP_STABLE = 60           # giây chữ đứng yên mà vẫn sai định dạng thì bỏ cuộc
CHU_TOI_THIEU_DE_BO_CUOC = 40  # chỉ bỏ cuộc "sai định dạng" khi đã có chừng này chữ: ít hơn thì thường mới là tiêu đề / dấu chờ, AI còn đang nghĩ
RESEND_AFTER = 6
TYPE_ATTEMPTS = 3
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0
HET_HAN_MUC_NGHI = 30 * 60    # claude.ai báo hết lượt: nghỉ chừng này giây rồi mới thử lại (bộ nhớ, mất khi nạp lại server)

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_xac_minh = cho_xac_minh.ChoXacMinh("claude")      # đang chờ người dùng qua màn xác minh Cloudflare (xem cho_xac_minh)
_session: dict | None = None
_reaper_started = False
_het_han_muc_den = 0.0


class ClaudeWebError(chat_web.WebChatError):
    """Lỗi viết bằng claude.ai; thông báo tiếng Việt, không chứa nội dung phản hồi hay dữ liệu đăng nhập."""


class ClaudeHetHanMuc(ClaudeWebError):
    """claude.ai báo hết lượt nhắn / quá tải: người gọi nên nghỉ, đừng thử lại dồn dập."""


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Claude web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    ghi_json(CONFIG_FILE, cfg, "cấu hình Claude web")


def enabled() -> bool:
    return _read_config().get("enabled") is True


def da_dang_nhap() -> bool:
    return bool(_read_config().get("logged_in_at"))


def san_sang() -> bool:
    """Đã đăng nhập, đã bật và không đang nghỉ vì hết lượt."""
    return enabled() and da_dang_nhap() and time.time() >= _het_han_muc_den


def con_nghi_giay() -> int:
    return max(0, int(_het_han_muc_den - time.time()))


def set_enabled(on: bool) -> dict:
    if on and not da_dang_nhap():
        raise HTTPException(409, "Chưa đăng nhập Claude: hãy bấm Đăng nhập trước.")
    _update_config(enabled=bool(on))
    return status()


def status() -> dict:
    cfg = _read_config()
    with _login_lock:
        login = {"state": _login["state"], "message": _login["message"]}
    return {
        "label": LABEL,
        "enabled": cfg.get("enabled") is True,
        "logged_in_at": str(cfg.get("logged_in_at") or ""),
        "browser": dieu_khien_trinh_duyet.tim_trinh_duyet() is not None,
        "login": login,
        "last": dict(_last),
        "nghi_giay": con_nghi_giay(),
        "xac_minh": _xac_minh.can_xac_minh(),
    }


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# ---------------------------------------------------------------- điều khiển trang

# Chạy trong trang: có ô chat không, đường dẫn, chữ câu trả lời của lượt này, có thông báo hết lượt không. Không đọc localStorage/cookie.
# Lượt này gửi tin "(ref-X)\n<prompt>\n(ref-X-end)": tìm hai dấu đó (bỏ qua ô soạn tin) để biết tin của người dùng nằm ở đâu, rồi lấy câu trả lời bằng
# (1) lần lượt các bộ chọn MESSAGE_SELECTORS, khối nằm SAU dấu đầu; không bộ nào khớp thì (2) CẤU TRÚC: tổ tiên chung của hai dấu là tin của người dùng,
# câu trả lời là các phần tử anh em kế tiếp có chữ (leo dần lên cha nếu chưa có). `diag` ghi cách đã lấy và hình dạng trang (chỉ tên thẻ/class, không có chữ).
_STATE_SCRIPT = """(() => {
  const nonce = __NONCE__;
  const input = document.querySelector(__INPUT__);
  const SELS = __MESSAGES__;
  const inComposer = (n) => { const p = n.parentElement; return !!(p && p.closest('[contenteditable="true"], textarea')); };
  const findText = (needle) => {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode; if (n.nodeValue.includes(needle) && !inComposer(n)) return n; }
    return null;
  };
  const cls = (e) => e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/).slice(0, 3).join('.') : '');
  let nodes = [], method = '', counts = {};
  const start = nonce ? findText(nonce) : null;
  const end = nonce ? findText(nonce + '-end') : null;
  let userEl = start ? start.parentElement : null;      // tin của người dùng = tổ tiên chung của hai dấu
  if (start && end) { const r = document.createRange(); r.setStart(start, 0); r.setEnd(end, 0); const c = r.commonAncestorContainer; userEl = c.nodeType === 1 ? c : c.parentElement; }
  if (start) {
    for (const sel of SELS) {
      let found = [];
      try { found = [...document.querySelectorAll(sel)]; } catch (e) {}
      counts[sel] = found.length;
      const after = found.filter(b => start.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
      if (!nodes.length && after.length) { nodes = after; method = sel; }
    }
    if (!nodes.length) {
      for (let el = userEl; el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
        const col = [];
        // bỏ nút bấm và phần tử quá ngắn (dấu "…" cắt bớt tin dài cạnh tin người dùng trên chatgpt.com chiếm chỗ của câu trả lời, đã đo 05/11/2026); bỏ phần tử chứa ô soạn tin (chân trang): lúc Claude còn đang nghĩ thì đó là chữ duy nhất và đứng yên, sẽ bị nhầm là "câu trả lời sai định dạng"
        // bỏ phần tử dính cố định (sticky/fixed): câu trả lời không bao giờ dính; chatgpt.com đặt dòng "ChatGPT có thể mắc lỗi..." trong div.sticky cạnh khung trò chuyện và nó bị đọc thành câu trả lời (lỗi AI web #45, 18/11/2026)
        const dinh = (s) => { try { return /^(sticky|fixed)$/.test(getComputedStyle(s).position); } catch (e) { return false; } };
        for (let s = el.nextElementSibling; s; s = s.nextElementSibling) { if ((s.innerText || '').trim().length >= 4 && !s.matches('button, [role="button"]') && !s.querySelector('[contenteditable="true"], textarea') && !s.matches('[contenteditable="true"], textarea') && !dinh(s)) col.push(s); }
        if (col.length) { nodes = col; method = 'cau-truc'; break; }
      }
    }
  }
  // Sơ đồ cấu trúc quanh tin của người dùng (4 cấp): thẻ.class, tên thuộc tính data-*, và các phần tử anh em kèm độ dài chữ. Không có nội dung trò chuyện.
  const outline = [];
  for (let el = userEl, i = 0; el && el.parentElement && el !== document.body && i < 4; el = el.parentElement, i++) {
    outline.push(cls(el) + '{' + [...el.attributes].map(a => a.name).filter(n => n.startsWith('data-')).slice(0, 3).join(',') + '} sib=' +
                 [...el.parentElement.children].slice(0, 6).map(c => cls(c) + ':' + (c.innerText || '').length).join(' | '));
  }
  const typed = input ? (input.value !== undefined ? input.value : (input.innerText || '')) : '';
  const limitRe = /message limit|usage limit|limit reached|reached your limit|reached our limit|hit the .{0,30}limit|plan limit|usage cap|limit of messages|too many requests|rate limit|out of free messages|free messages|too many messages|overloaded|try again later|come back later|giới hạn tin nhắn|hết lượt|quá tải/i;
  let limit = false;
  for (const el of document.querySelectorAll('body *')) {
    if (el.children.length || el.closest(__MESSAGE__)) continue;
    const t = el.textContent || '';
    if (t.length <= 220 && limitRe.test(t)) { limit = true; break; }
  }
  let streaming = -1;
  try { streaming = document.querySelectorAll(__STREAMING__).length; } catch (e) {}
  return JSON.stringify({input: !!input, path: location.pathname, title: document.title, typed: typed.length, n: nodes.length,
                         text: nodes.map(b => b.innerText || '').join('\\n'), limit: limit, streaming: streaming,
                         diag: {method: method, counts: counts, start: !!start, end: !!end, streaming: streaming, nodes: nodes.slice(0, 4).map(cls), outline: outline}});
})()"""

_FOCUS_SCRIPT = """(() => {
  const el = document.querySelector(__INPUT__);
  if (!el) return false;
  el.focus();
  return document.activeElement === el;
})()"""

# Dán chữ bằng sự kiện paste (ProseMirror xử lý paste chắc hơn gõ từng phím và giữ xuống dòng); trả số ký tự trong ô sau đó
_PASTE_TEXT_SCRIPT = """(() => {
  const el = document.querySelector(__INPUT__);
  if (!el) return -1;
  el.focus();
  const dt = new DataTransfer();
  dt.setData('text/plain', __TEXT__);
  el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
  return (el.value !== undefined ? el.value : (el.innerText || '')).length;
})()"""

_TYPED_LEN_SCRIPT = """(() => {
  const el = document.querySelector(__INPUT__);
  if (!el) return -1;
  return (el.value !== undefined ? el.value : (el.innerText || '')).length;
})()"""

_CLICK_SEND_SCRIPT = """(() => {
  const b = document.querySelector('button[aria-label*="Send" i]:not([disabled]), button[data-testid="send-button"]:not([disabled])');
  if (!b) return false;
  b.click();
  return true;
})()"""


def _dang_nhap_lai(st: dict) -> bool:
    return "/login" in str(st.get("path") or "") or "/logout" in str(st.get("path") or "")


# Cloudflare chặn trước claude.ai bằng trang "xác minh bạn là con người". Trình duyệt do AutoReup điều khiển có cổng gỡ lỗi nên
# `navigator.webdriver` = true (đã đo ở chat_web), Cloudflare nhận ra và đòi xác minh lặp đi lặp lại. AutoReup KHÔNG giả hay che dấu hiệu
# tự động hoá để vượt qua (quy ước của dự án, và đó là cách né một lớp chống bot của trang): chỉ nhận ra trang này và báo rõ nguyên nhân. Người dùng tự qua
# bằng nút Đăng nhập lại (cửa sổ thường, tick ô xác minh); trong lúc chờ, lượt hỏi báo lỗi ngay thay vì mở trang chờ (xem cho_xac_minh).
THU_THACH_CHO = 25            # giây chờ trang xác minh tự qua (trình duyệt thường đôi khi qua được không cần bấm) trước khi báo lỗi
THU_THACH_DAU_HIEU = ("challenge", "just a moment", "chờ một chút", "attention required", "verify you are human")
THU_THACH_THONG_BAO = cho_xac_minh.thong_bao("claude.ai", "Claude")


def _thu_thach(st: dict) -> bool:
    """Trang đang hiện xác minh của Cloudflare (nhận bằng đường dẫn `/api/challenge_redirect` hoặc tiêu đề "Just a moment...", "Chờ một chút...")."""
    t = (str(st.get("title") or "") + " " + str(st.get("path") or "")).lower()
    return any(x in t for x in THU_THACH_DAU_HIEU)


def _chan_doan(s: dict) -> str:
    """Chuỗi chẩn đoán gắn vào lỗi hết giờ / sai định dạng: cách đã lấy câu trả lời, số khối khớp từng bộ chọn, hình dạng trang. Không chứa nội dung trò chuyện."""
    # Số ngắn đứng TRƯỚC: bảng lỗi AI web chỉ giữ 400 ký tự đầu của thông báo, lỗi 15/11/2026 mất "độ dài chữ" vì bộ đếm bộ chọn dài đứng trước.
    d = s.get("diag") or {}
    return (f"[Chẩn đoán: cách lấy={d.get('method') or 'không có'}, thấy tin của lượt này={'có' if d.get('start') else 'không'}, "
            f"độ dài chữ={len(str(s.get('text') or ''))}, dấu đang viết={d.get('streaming')}, đường dẫn={str(s.get('path') or '')[:20]}, "
            f"khối khớp bộ chọn={d.get('counts')}, phần tử lấy được={d.get('nodes')}, cấu trúc={' <- '.join(d.get('outline') or [])}]")


def render_script(template: str, input_sel: str, message_sels: list, streaming_sel: str, nonce: str = "", text: str = "") -> str:
    """Điền bộ chọn vào một mẫu script chạy trong trang. Dùng chung với `chatgpt_web` (cùng cách đọc câu trả lời, khác bộ chọn)."""
    return (template.replace("__INPUT__", json.dumps(input_sel)).replace("__MESSAGES__", json.dumps(message_sels))
            .replace("__MESSAGE__", json.dumps(", ".join(message_sels)))
            .replace("__STREAMING__", json.dumps(streaming_sel)).replace("__NONCE__", json.dumps(nonce))
            .replace("__TEXT__", json.dumps(text)))


def _script(template: str, nonce: str = "", text: str = "") -> str:
    return render_script(template, INPUT_SELECTOR, MESSAGE_SELECTORS, STREAMING_SELECTOR, nonce, text)


def _state(cdp, sid, nonce: str = "") -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _script(_STATE_SCRIPT, nonce)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


# ---------------------------------------------------------------- phiên trình duyệt

def _close_session() -> None:
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def reset_session() -> None:
    if not _browser_lock.acquire(timeout=CHECK_QUEUE_TIMEOUT):
        return
    try:
        _close_session()
    except Exception:
        pass
    finally:
        _browser_lock.release()


def _alive(session: dict) -> bool:
    try:
        session["cdp"].call("Runtime.evaluate", {"expression": "1"}, session=session["sid"], timeout=5)
        return True
    except Exception:
        return False


def _page():
    """(DevTools, sessionId) của tab viết bài; mở cửa sổ nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and (_session["proc"].poll() is not None or not _alive(_session)):
        _close_session()
    if _session is None:
        proc, cdp = chat_web._launch(offscreen=True, profile=PROFILE_DIR)
        try:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
        except Exception:
            chat_web._shutdown(proc, cdp)
            raise
        _session = {"proc": proc, "cdp": cdp, "sid": sid, "used": time.time()}
        if not _reaper_started:
            _reaper_started = True
            atexit.register(_close_session)
            threading.Thread(target=_reap_idle, daemon=True).start()
    return _session["cdp"], _session["sid"]


def _reap_idle() -> None:
    """Luồng nền: đóng cửa sổ khi rảnh quá IDLE_CLOSE giây, không chen vào lúc đang dùng (xem canh_phien_ranh)."""
    canh_phien_ranh(lambda: _session, lambda: IDLE_CLOSE, lambda: _browser_lock, lambda: _close_session())


def _cho_o_chat(cdp, sid, nonce: str, han: float) -> dict:
    """Chờ ô chat hiện. Chưa đăng nhập thì ClaudeWebError; hết hạn thì ClaudeWebError hướng dẫn chỉnh bộ chọn."""
    deadline, st, thu_thach_tu = time.time() + han, {}, None
    while time.time() < deadline:
        st = _state(cdp, sid, nonce)
        if _dang_nhap_lai(st):
            raise ClaudeWebError("Chưa đăng nhập Claude hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.")
        if st.get("input"):
            _xac_minh.xong()
            return st
        if _thu_thach(st):
            thu_thach_tu = thu_thach_tu or time.time()
            if time.time() - thu_thach_tu >= THU_THACH_CHO:
                _xac_minh.gap()
                raise ClaudeWebError(THU_THACH_THONG_BAO)
        else:
            thu_thach_tu = None
        time.sleep(0.5)
    if _thu_thach(st):
        _xac_minh.gap()
        raise ClaudeWebError(THU_THACH_THONG_BAO)
    raise ClaudeWebError("Không thấy ô chat của Claude: giao diện trang có thể đã đổi (chỉnh CLAUDE_INPUT_SELECTOR) "
                         "hoặc trang đang đòi xác minh (đặt CLAUDE_SHOW=1 rồi khởi động lại để hiện cửa sổ và xem).")


def _go_chu(cdp, sid, noi_dung: str) -> None:
    """Đưa `noi_dung` vào ô chat. Dán bằng sự kiện paste; trang không nhận thì gõ bằng insertText."""
    for lan in range(TYPE_ATTEMPTS):
        chat_web._eval(cdp, sid, _script(_FOCUS_SCRIPT))
        if lan == 0:
            n = chat_web._eval(cdp, sid, _script(_PASTE_TEXT_SCRIPT, text=noi_dung), timeout=30)
        else:
            cdp.call("Input.insertText", {"text": noi_dung}, session=sid, timeout=30)
            n = chat_web._eval(cdp, sid, _script(_TYPED_LEN_SCRIPT))
        time.sleep(0.4)
        if isinstance(n, (int, float)) and n > 0:
            return
    raise ClaudeWebError("Không gõ được vào ô chat của Claude: trang vẫn đang dựng lại hoặc ô nhập đã đổi.")


def _hoi_mot_lan(prompt: str, done, timeout: float, url: str = "") -> tuple[str, str]:
    """Mở cuộc trò chuyện mới, gửi `prompt`, chờ `done(chữ)` đúng và chữ đứng yên. Trả (chữ, link cuộc trò chuyện)."""
    cdp, sid = _page()
    dich = url if url.startswith(TIEN_TO_CUOC) else URL_CUOC_MOI          # có link thì tiếp tục cuộc trò chuyện đó (giữ ngữ cảnh, đỡ tạo cuộc mới)
    cdp.call("Page.navigate", {"url": dich}, session=sid, timeout=PAGE_TIMEOUT)
    nonce = "ref-" + secrets.token_hex(5)       # mã riêng của lượt này: chỉ lấy các khối trả lời nằm sau tin chứa mã
    try:
        _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
    except ClaudeWebError as e:
        if dich == URL_CUOC_MOI or not str(e).startswith("Không thấy ô chat"):
            raise                                                        # chỉ khi cuộc trò chuyện cũ không còn (bị xoá) mới mở cuộc mới; đăng nhập / xác minh là lỗi thật
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
    time.sleep(0.8)                              # ô chat hiện trước khi trang dựng xong; gõ ngay dễ bị trang xoá mất
    _go_chu(cdp, sid, f"({nonce})\n{prompt}\n({nonce}-end)")
    chat_web._press_enter(cdp, sid)

    t0 = time.time()
    last_text, changed_at, resent, s = None, t0, False, {}
    while time.time() - t0 < timeout:
        time.sleep(POLL)
        s = _state(cdp, sid, nonce) or s
        if not s:
            continue
        if _dang_nhap_lai(s):
            raise ClaudeWebError("Phiên đăng nhập Claude đã hết hạn: hãy bấm Đăng nhập lại.")
        if _thu_thach(s):
            _xac_minh.gap()
            raise ClaudeWebError(THU_THACH_THONG_BAO)
        if int(s.get("n") or 0) < 1 or not str(s.get("text") or "").strip():
            if not resent and time.time() - t0 > RESEND_AFTER and int(s.get("typed") or 0) > 0:
                chat_web._press_enter(cdp, sid)                          # ô nhập vẫn còn chữ: Enter đầu chưa gửi
                chat_web._eval(cdp, sid, _CLICK_SEND_SCRIPT)             # thử thêm nút Gửi (có thì bấm, không có cũng không sao)
                resent = True
            if s.get("limit"):
                raise ClaudeHetHanMuc("Claude báo hết lượt nhắn hoặc đang quá tải.")
            continue
        text = str(s.get("text") or "")
        now = time.time()
        if text != last_text:
            last_text, changed_at = text, now
            continue
        # KHÔNG chặn theo dấu "đang viết": `done` chỉ đúng khi kết quả đã đủ (đủ dấu kết thúc hoặc mảng JSON trọn vẹn), còn dấu đó từng có thể kẹt lại và làm treo mãi
        if done(text) and now - changed_at >= SETTLE:
            link = str(chat_web._eval(cdp, sid, "location.href") or "")
            _last["cach"] = str((s.get("diag") or {}).get("method") or "")      # bộ chọn (hoặc "cau-truc") đã lấy được câu trả lời, hiện ở status()["last"]
            return text, (link if link.startswith(TIEN_TO_CUOC) else "")
        if now - changed_at >= GIVE_UP_STABLE and len(text.strip()) >= CHU_TOI_THIEU_DE_BO_CUOC:
            raise ClaudeWebError(f"Claude trả về kết quả sai định dạng (nhận được: \"{' '.join(text.split())[:160]}\"). {_chan_doan(s)}")
    raise ClaudeWebError(f"Claude không phản hồi sau {int(timeout)} giây. {_chan_doan(s)} (Nếu trang đã có câu trả lời: bộ chọn của claude.ai có thể đã đổi, "
                         f"chỉnh CLAUDE_MESSAGE_SELECTOR, các bộ chọn ngăn bằng dấu |.)")


# ---------------------------------------------------------------- API cho phần còn lại của app

@theo_doi("claude", "hỏi")
def ask(prompt: str, done, timeout: float = ASK_TIMEOUT, url: str = "") -> tuple[str, str]:
    """Hỏi Claude trong một cuộc trò chuyện MỚI (hoặc tiếp tục cuộc ở `url` nếu có: giữ ngữ cảnh, không tạo cuộc mới; cuộc đó không còn thì mở cuộc mới). Trả (chữ trả lời, link cuộc trò chuyện hoặc ""). Lỗi là ClaudeWebError
    (`ClaudeHetHanMuc` khi hết lượt: đặt nghỉ HET_HAN_MUC_NGHI giây)."""
    global _het_han_muc_den
    with _login_lock:
        if _login["state"] == "waiting":
            raise ClaudeWebError("Đang mở cửa sổ đăng nhập Claude, hãy hoàn tất hoặc huỷ trước.")
    if _xac_minh.dang_cho():
        raise ClaudeWebError(THU_THACH_THONG_BAO)             # vừa gặp xác minh và chưa ai qua: báo ngay, không mở trang chờ ~25 giây
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise ClaudeWebError("Claude đang bận với lượt khác, hãy thử lại sau.")
    try:
        text, link = _hoi_mot_lan(prompt, done, timeout, url)
        if _session is not None:
            _session["used"] = time.time()
    except ClaudeHetHanMuc as e:
        _het_han_muc_den = time.time() + HET_HAN_MUC_NGHI
        _set_last(False, str(e))
        raise
    except chat_web.WebChatError as e:
        if _session is not None:
            _session["used"] = time.time()
        _set_last(False, str(e))
        raise ClaudeWebError(str(e)) from None
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = ClaudeWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return text, link


@theo_doi("claude", "kiểm tra kết nối")
def check() -> dict:
    """Kiểm tra nhanh KHÔNG gửi gì: mở trang, xác nhận đã đăng nhập và thấy ô chat. Trả {ok, ms}."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise ClaudeWebError("Đang mở cửa sổ đăng nhập Claude, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=CHECK_QUEUE_TIMEOUT):
        raise ClaudeWebError("Claude đang bận với một lượt khác (có thể lượt đó bị treo): hãy đợi nó xong hoặc khởi động lại AutoReup.")
    t0 = time.time()
    try:
        cdp, sid = _page()
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, "", CHECK_READY_TIMEOUT)
        if _session is not None:
            _session["used"] = time.time()
    except ClaudeWebError as e:
        _set_last(False, str(e))
        raise
    except chat_web.WebChatError as e:
        _set_last(False, str(e))
        raise ClaudeWebError(str(e)) from None
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = ClaudeWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return {"ok": True, "ms": int((time.time() - t0) * 1000)}


# ---------------------------------------------------------------- đăng nhập

def _set_login(state: str, message: str = "") -> None:
    with _login_lock:
        _login.update(state=state, message=message)


def _login_run() -> None:
    """Chạy ở luồng nền, giữ _browser_lock (do login_start lấy) tới khi xong."""
    proc = None
    da_dong_cua_so = False            # lỗi sau khi người dùng đã đóng cửa sổ là lỗi KIỂM TRA phiên, không phải lỗi mở cửa sổ
    try:
        _close_session()
        proc = chat_web._launch_plain(URL_TRANG_CHU, profile=PROFILE_DIR)
        _set_login("waiting", "Hãy đăng nhập Claude trong cửa sổ vừa mở (nên dùng tài khoản phụ; trang đòi xác minh \"bạn là con người\" thì tick ô đó), "
                              "xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        da_dong_cua_so = True
        _set_login("waiting", "Đang kiểm tra phiên đăng nhập...")
        cdp, sid = _page()
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        st, end, thu_thach_tu = {}, time.time() + READY_TIMEOUT, None
        while time.time() < end:
            st = _state(cdp, sid)
            if st.get("input") or _dang_nhap_lai(st):
                break
            if _thu_thach(st):
                thu_thach_tu = thu_thach_tu or time.time()
                if time.time() - thu_thach_tu >= THU_THACH_CHO:
                    break
            else:
                thu_thach_tu = None
            time.sleep(0.5)
        _close_session()
        if _thu_thach(st):
            _xac_minh.gap()
            _set_login("failed", "Bạn đã đăng nhập ở cửa sổ riêng, nhưng khi AutoReup mở lại để kiểm tra thì " + THU_THACH_THONG_BAO)
            return
        if not st.get("input") or _dang_nhap_lai(st):
            _set_login("failed", "Chưa thấy phiên đăng nhập Claude: có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại.")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _xac_minh.xong(dang_nhap_lai=True)
        _set_last(True)               # trang đã vào được: bỏ "Lần dùng gần nhất lỗi" cũ (thường chính là lỗi xác minh vừa qua)
        _set_login("done", "Đã đăng nhập Claude. Bấm Kiểm tra rồi bật Dùng để viết nội dung.")
    except chat_web.WebChatError as e:
        _set_login("failed", str(e))
    except Exception as e:
        _set_login("failed", chat_web.loi_dang_nhap(e, da_dong_cua_so))
    finally:
        if proc is not None and proc.poll() is None:
            try:
                chat_web._shutdown(proc, None)
            except Exception:
                pass
        _browser_lock.release()


def login_start() -> dict:
    if not dieu_khien_trinh_duyet.tim_trinh_duyet():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _login_lock:
        waiting = _login["state"] == "waiting"
    if waiting:
        return status()
    if not _browser_lock.acquire(blocking=False):
        raise HTTPException(409, "Claude đang viết nội dung, hãy thử lại sau ít giây.")
    _login_cancel.clear()
    with _login_lock:
        _login.update(state="waiting", message="Đang mở cửa sổ đăng nhập...", started_at=time.time())
    threading.Thread(target=_login_run, daemon=True).start()
    return status()


def login_cancel() -> dict:
    _login_cancel.set()
    return status()
