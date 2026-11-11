"""Viết nội dung chữ bằng trang web chatgpt.com qua một cửa sổ Edge/Chrome THẬT: AI DỰ PHÒNG khi Claude hết lượt (tab Nội dung).

Cùng cách làm với `claude_web` (xem docstring ở đó): trình duyệt thật qua DevTools, KHÔNG giả UA hay che dấu hiệu tự động hoá, đăng nhập MỘT lần
bằng cửa sổ không có cổng gỡ lỗi (nên dùng TÀI KHOẢN PHỤ), phiên và cấu hình riêng (`data/chatgptweb.json`, hồ sơ `data/login/chatgpt-web/`).
Cuộc trò chuyện: việc văn bản của AI dịch (`url=CUOC_VAN_BAN`) DÙNG LẠI cuộc gần nhất và chỉ mở cuộc mới khi cuộc đó lỗi (cùng quy ước với DeepSeek
ở `chat_web`, tránh bị coi là spam); tab Nội dung truyền link cuộc riêng của Page hoặc không truyền gì (cuộc mới). Dọn chat cũ: `clean_old_sessions`. Đọc câu trả lời bằng cùng script `claude_web._STATE_SCRIPT` (nhiều bộ chọn rồi tìm theo cấu trúc).

Điểm riêng: chatgpt.com cho CHAT ẨN DANH (không đăng nhập vẫn có ô chat), nên "đã đăng nhập" không suy ra được từ việc thấy ô chat; ta nhận ra bằng nút
Đăng nhập/Đăng ký của trang (`ANON_SELECTOR`) và coi là chưa đăng nhập khi còn thấy chúng. Giống claude.ai, chatgpt.com đặt Cloudflare phía trước: gặp xác minh
thì báo rõ nguyên nhân (dùng lại `claude_web._thu_thach`), không né.

Biến môi trường khi giao diện đổi: CHATGPT_INPUT_SELECTOR, CHATGPT_MESSAGE_SELECTOR (nhiều bộ ngăn bằng `|`), CHATGPT_STREAMING_SELECTOR, CHATGPT_ANON_SELECTOR;
CHATGPT_SHOW=1 hiện cửa sổ. Các bộ chọn mặc định CHƯA chạy thật với tài khoản của người dùng.
"""

import atexit
import json
import os
from pathlib import Path
import secrets
import threading
import time

from fastapi import HTTPException

from backend.cau_hinh import THU_MUC_DU_LIEU
from backend.services.ai import chat_web, claude_web
from backend.services.tai_ve import trinh_duyet_bilibili
from backend.services.he_thong.luu_tru import doc_json, ghi_json

LABEL = "ChatGPT"
URL_TRANG_CHU = "https://chatgpt.com/"
URL_CUOC_MOI = "https://chatgpt.com/"
TIEN_TO_CUOC = "https://chatgpt.com/c/"
CUOC_VAN_BAN = "van-ban"        # giá trị `url` đặc biệt của ask(): tiếp tục cuộc trò chuyện dùng gần nhất của việc văn bản (AI dịch)
CONFIG_FILE = Path(os.environ.get("CHATGPTWEB_FILE") or THU_MUC_DU_LIEU / "chatgptweb.json")
PROFILE_DIR = Path(os.environ.get("CHATGPTWEB_DIR") or THU_MUC_DU_LIEU / "login") / "chatgpt-web"
INPUT_SELECTOR = os.environ.get("CHATGPT_INPUT_SELECTOR") or '#prompt-textarea, div[contenteditable="true"].ProseMirror, textarea'
MESSAGE_SELECTORS = [x.strip() for x in (os.environ.get("CHATGPT_MESSAGE_SELECTOR") or "").split("|") if x.strip()] or [
    '[data-message-author-role="assistant"]', "article .markdown", ".markdown"]
STREAMING_SELECTOR = os.environ.get("CHATGPT_STREAMING_SELECTOR") or '[data-testid="stop-button"], button[aria-label*="Stop" i]'
ANON_SELECTOR = os.environ.get("CHATGPT_ANON_SELECTOR") or '[data-testid="login-button"], [data-testid="signup-button"]'

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45
ASK_TIMEOUT = 300
CHECK_QUEUE_TIMEOUT = 15
CHECK_READY_TIMEOUT = 25
QUEUE_TIMEOUT = 1800
POLL = 1.0
SETTLE = 2.0
GIVE_UP_STABLE = 60
RESEND_AFTER = 6
TYPE_ATTEMPTS = 3
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0
HET_HAN_MUC_NGHI = 30 * 60

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_session: dict | None = None
_reaper_started = False
_het_han_muc_den = 0.0


class ChatGPTWebError(chat_web.WebChatError):
    """Lỗi viết bằng chatgpt.com; thông báo tiếng Việt, không chứa nội dung phản hồi hay dữ liệu đăng nhập."""


class ChatGPTHetHanMuc(ChatGPTWebError):
    """chatgpt.com báo hết lượt nhắn / giới hạn gói / quá tải: nghỉ rồi hãy thử lại."""


class ChatGPTCuocDay(ChatGPTWebError):
    """Cuộc trò chuyện đã đầy cửa sổ ngữ cảnh ("Cửa sổ ngữ cảnh đã đầy"): không nhắn thêm được, phải sang cuộc mới. KHÔNG phải hết lượt (không nghỉ)."""


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình ChatGPT web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    ghi_json(CONFIG_FILE, cfg, "cấu hình ChatGPT web")


def cuoc_van_ban() -> str:
    """Link cuộc trò chuyện việc văn bản (AI dịch) đang dùng lại, "" nếu chưa có hoặc vừa bỏ vì lỗi."""
    url = str(_read_config().get("cuoc_van_ban") or "")
    return url if url.startswith(TIEN_TO_CUOC) else ""


def quen_cuoc_van_ban() -> None:
    """Bỏ cuộc trò chuyện việc văn bản đang dùng: lượt sau mở cuộc mới. CHỈ gọi khi cuộc đó lỗi (quy ước: dùng lại cuộc cũ, lỗi mới mở cuộc mới)."""
    _ghi_cuoc_van_ban("")


def _ghi_cuoc_van_ban(url: str) -> None:
    try:
        if url != str(_read_config().get("cuoc_van_ban") or ""):
            _update_config(cuoc_van_ban=url)
    except Exception:
        pass                    # không ghi được thì lượt sau mở cuộc mới, không làm hỏng câu trả lời đã có


def enabled() -> bool:
    """Công tắc "Dùng làm dự phòng" của tab Nội dung (viết bài khi Claude hết lượt)."""
    return _read_config().get("enabled") is True


def van_ban_enabled() -> bool:
    """Công tắc "Dùng để dịch và viết nội dung" ở trang AI dịch: ChatGPT làm MỌI việc văn bản thay DeepSeek (dịch lời thoại, viết tên/mô
    tả video, gợi ý hashtag, rút gọn dòng cho vừa thời lượng, đoán ngôn ngữ, chỉnh bài đăng cộng đồng). DeepSeek (09/11/2026, theo yêu cầu
    người dùng) chỉ còn giữ vai trò trích xuất và hiệu đính sub gốc (đọc chữ trên ảnh). Độc lập với `enabled()` (công tắc "dùng làm dự
    phòng" của tab Nội dung): dùng chung phiên đăng nhập nhưng người dùng có thể bật cái này mà không bật cái kia (và ngược lại)."""
    return _read_config().get("van_ban") is True


def van_ban_san_sang() -> bool:
    """`van_ban_enabled()` VÀ đã đăng nhập VÀ không đang nghỉ vì hết lượt — điều kiện thật để gọi `ask()` cho việc văn bản."""
    return van_ban_enabled() and da_dang_nhap() and time.time() >= _het_han_muc_den


def set_van_ban(on: bool) -> dict:
    if on and not da_dang_nhap():
        raise HTTPException(409, "Chưa đăng nhập ChatGPT: hãy bấm Đăng nhập trước.")
    _update_config(van_ban=bool(on))
    return status()


def da_dang_nhap() -> bool:
    return bool(_read_config().get("logged_in_at"))


def san_sang() -> bool:
    return enabled() and da_dang_nhap() and time.time() >= _het_han_muc_den


def con_nghi_giay() -> int:
    return max(0, int(_het_han_muc_den - time.time()))


def set_enabled(on: bool) -> dict:
    if on and not da_dang_nhap():
        raise HTTPException(409, "Chưa đăng nhập ChatGPT: hãy bấm Đăng nhập trước.")
    _update_config(enabled=bool(on))
    return status()


def status() -> dict:
    cfg = _read_config()
    with _login_lock:
        login = {"state": _login["state"], "message": _login["message"]}
    return {"label": LABEL, "enabled": cfg.get("enabled") is True, "van_ban": cfg.get("van_ban") is True,
            "logged_in_at": str(cfg.get("logged_in_at") or ""),
            "browser": trinh_duyet_bilibili.tim_trinh_duyet() is not None, "login": login, "last": dict(_last), "nghi_giay": con_nghi_giay()}


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# ---------------------------------------------------------------- điều khiển trang

_ANON_SCRIPT = """(() => { try { return !!document.querySelector(__ANON__); } catch (e) { return false; } })()"""


def _script(template: str, nonce: str = "", text: str = "") -> str:
    return claude_web.render_script(template, INPUT_SELECTOR, MESSAGE_SELECTORS, STREAMING_SELECTOR, nonce, text)


def _state(cdp, sid, nonce: str = "") -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _script(claude_web._STATE_SCRIPT, nonce)))
    except Exception:
        return {}
    if not isinstance(d, dict):
        return {}
    try:
        d["anonymous"] = chat_web._eval(cdp, sid, _ANON_SCRIPT.replace("__ANON__", json.dumps(ANON_SELECTOR))) is True
    except Exception:
        d["anonymous"] = False
    return d


def _can_dang_nhap(st: dict) -> bool:
    """Trang yêu cầu đăng nhập: đường dẫn đăng nhập hoặc còn thấy nút Đăng nhập/Đăng ký (chat ẩn danh)."""
    return "/auth/" in str(st.get("path") or "") or bool(st.get("anonymous"))


# Biểu ngữ "cuộc trò chuyện đã đầy" của chatgpt.com (ảnh người dùng 12/11/2026: "Cửa sổ ngữ cảnh đã đầy. Bắt đầu cuộc trò chuyện mới kèm bản tóm tắt tự động...").
# Chữ tiếng Anh là bản ĐOÁN theo cách chatgpt.com gọi giới hạn này, chưa thấy tận mắt; đổi giao diện thì chỉnh bằng CHATGPT_FULL_PATTERN (biểu thức chính quy JS, không phân biệt hoa thường).
CUOC_DAY_MAU = os.environ.get("CHATGPT_FULL_PATTERN") or (
    r"cửa sổ ngữ cảnh đã đầy|context window (?:is |has )?(?:full|filled)|(?:conversation|chat) (?:is )?(?:too long|full)"
    r"|reached the maximum length for this conversation|cuộc trò chuyện (?:này )?(?:quá dài|đã đầy)")

# Tìm trong trang một phần tử LÁ (có chữ ngắn) khớp mẫu, bỏ ô soạn tin và mọi phần tử chứa dấu `ref-` của lượt này (lời nhờ của chính ta có thể chứa chữ giống biểu ngữ).
_DAY_SCRIPT = """(() => {
  const nonce = __NONCE__;
  const re = new RegExp(__PATTERN__, 'i');
  for (const el of document.querySelectorAll('body *')) {
    if (el.children.length || el.closest('[contenteditable="true"], textarea, script, style')) continue;
    const t = (el.textContent || '').normalize('NFC');
    if (t.length > 300 || (nonce && t.includes(nonce))) continue;
    if (re.test(t)) return true;
  }
  return false;
})()"""

MSG_CUOC_DAY = "Cuộc trò chuyện ChatGPT đã đầy cửa sổ ngữ cảnh: bỏ cuộc này và mở cuộc mới."


def _cuoc_day(cdp, sid, nonce: str = "") -> bool:
    """Trang đang hiện biểu ngữ "cuộc trò chuyện đã đầy"? Lỗi đọc trang thì coi là không (không chặn việc đang chạy vì một lần đọc hỏng)."""
    try:
        return chat_web._eval(cdp, sid, _DAY_SCRIPT.replace("__NONCE__", json.dumps(nonce)).replace("__PATTERN__", json.dumps(CUOC_DAY_MAU))) is True
    except Exception:
        return False


MSG_CHUA_DANG_NHAP = "Chưa đăng nhập ChatGPT hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại ở tab Kết nối & lịch."
MSG_THU_THACH = claude_web.THU_THACH_THONG_BAO.replace("claude.ai", "chatgpt.com")


# ---------------------------------------------------------------- phiên trình duyệt

def _close_session() -> None:
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def _alive(session: dict) -> bool:
    try:
        session["cdp"].call("Runtime.evaluate", {"expression": "1"}, session=session["sid"], timeout=5)
        return True
    except Exception:
        return False


def _page():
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
    while True:
        time.sleep(10)
        s = _session
        if s is not None and time.time() - s["used"] > IDLE_CLOSE and _browser_lock.acquire(blocking=False):
            try:
                _close_session()
            finally:
                _browser_lock.release()


def _cho_o_chat(cdp, sid, nonce: str, han: float) -> dict:
    """Chờ ô chat hiện VÀ đã đăng nhập. Chưa đăng nhập / bị xác minh thì ChatGPTWebError nêu đúng nguyên nhân."""
    deadline, st, thu_thach_tu = time.time() + han, {}, None
    while time.time() < deadline:
        st = _state(cdp, sid, nonce)
        if claude_web._thu_thach(st):
            thu_thach_tu = thu_thach_tu or time.time()
            if time.time() - thu_thach_tu >= claude_web.THU_THACH_CHO:
                raise ChatGPTWebError(MSG_THU_THACH)
        else:
            thu_thach_tu = None
            if st.get("input"):
                if _can_dang_nhap(st):
                    raise ChatGPTWebError(MSG_CHUA_DANG_NHAP)
                return st
            if "/auth/" in str(st.get("path") or ""):
                raise ChatGPTWebError(MSG_CHUA_DANG_NHAP)
        time.sleep(0.5)
    if claude_web._thu_thach(st):
        raise ChatGPTWebError(MSG_THU_THACH)
    raise ChatGPTWebError("Không thấy ô chat của ChatGPT: giao diện trang có thể đã đổi (chỉnh CHATGPT_INPUT_SELECTOR) "
                          "hoặc trang đang đòi xác minh (đặt CHATGPT_SHOW=1 rồi khởi động lại để hiện cửa sổ và xem).")


def _go_chu(cdp, sid, noi_dung: str) -> None:
    for lan in range(TYPE_ATTEMPTS):
        chat_web._eval(cdp, sid, _script(claude_web._FOCUS_SCRIPT))
        if lan == 0:
            n = chat_web._eval(cdp, sid, _script(claude_web._PASTE_TEXT_SCRIPT, text=noi_dung), timeout=30)
        else:
            cdp.call("Input.insertText", {"text": noi_dung}, session=sid, timeout=30)
            n = chat_web._eval(cdp, sid, _script(claude_web._TYPED_LEN_SCRIPT))
        time.sleep(0.4)
        if isinstance(n, (int, float)) and n > 0:
            return
    raise ChatGPTWebError("Không gõ được vào ô chat của ChatGPT: trang vẫn đang dựng lại hoặc ô nhập đã đổi.")


def _chan_doan(s: dict) -> str:
    return claude_web._chan_doan(s)


def _hoi_mot_lan(prompt: str, done, timeout: float, url: str = "") -> tuple[str, str]:
    cdp, sid = _page()
    dich = url if url.startswith(TIEN_TO_CUOC) else URL_CUOC_MOI          # có link thì tiếp tục cuộc trò chuyện đó (giữ ngữ cảnh, đỡ tạo cuộc mới)
    cdp.call("Page.navigate", {"url": dich}, session=sid, timeout=PAGE_TIMEOUT)
    nonce = "ref-" + secrets.token_hex(5)
    try:
        _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
    except ChatGPTWebError as e:
        if dich == URL_CUOC_MOI or not str(e).startswith("Không thấy ô chat"):
            raise                                                        # chỉ khi cuộc trò chuyện cũ không còn (bị xoá) mới mở cuộc mới; đăng nhập / xác minh là lỗi thật
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
    time.sleep(0.8)
    if dich != URL_CUOC_MOI and _cuoc_day(cdp, sid):
        # Cuộc đã lưu đầy cửa sổ ngữ cảnh: sang cuộc mới NGAY (trước khi gõ), khỏi gửi vào chỗ không ai trả lời rồi chờ hết ASK_TIMEOUT.
        # Link cuộc mới do `ask` ghi đè lên link cũ (việc văn bản) hoặc trả cho người gọi (cuộc riêng của Page).
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
        time.sleep(0.8)
    _go_chu(cdp, sid, f"({nonce})\n{prompt}\n({nonce}-end)")
    chat_web._press_enter(cdp, sid)

    t0 = time.time()
    last_text, changed_at, resent, s = None, t0, False, {}
    while time.time() - t0 < timeout:
        time.sleep(POLL)
        s = _state(cdp, sid, nonce) or s
        if not s:
            continue
        if "/auth/" in str(s.get("path") or ""):
            raise ChatGPTWebError(MSG_CHUA_DANG_NHAP)
        if claude_web._thu_thach(s):
            raise ChatGPTWebError(MSG_THU_THACH)
        if int(s.get("n") or 0) < 1 or not str(s.get("text") or "").strip():
            # Chưa có câu trả lời mà trang hiện biểu ngữ "đã đầy": lượt này vừa làm đầy cuộc (hoặc biểu ngữ hiện muộn sau khi mở). Chỉ xét khi CHƯA có
            # câu trả lời: có rồi mà biểu ngữ hiện sau đó thì câu trả lời vẫn dùng được, lượt kế tiếp sẽ tự sang cuộc mới ở bước kiểm trước khi gửi.
            if _cuoc_day(cdp, sid, nonce):
                raise ChatGPTCuocDay(MSG_CUOC_DAY)
            if not resent and time.time() - t0 > RESEND_AFTER and int(s.get("typed") or 0) > 0:
                chat_web._press_enter(cdp, sid)
                chat_web._eval(cdp, sid, "(() => { const b = document.querySelector('[data-testid=\"send-button\"]:not([disabled])'); if (b) b.click(); })()")
                resent = True
            if s.get("limit"):
                raise ChatGPTHetHanMuc("ChatGPT báo hết lượt nhắn hoặc đang quá tải.")
            continue
        text = str(s.get("text") or "")
        now = time.time()
        if text != last_text:
            last_text, changed_at = text, now
            continue
        if done(text) and now - changed_at >= SETTLE:
            link = str(chat_web._eval(cdp, sid, "location.href") or "")
            _last["cach"] = str((s.get("diag") or {}).get("method") or "")
            return text, (link if link.startswith(TIEN_TO_CUOC) else "")
        if now - changed_at >= GIVE_UP_STABLE and len(text.strip()) >= claude_web.CHU_TOI_THIEU_DE_BO_CUOC:
            raise ChatGPTWebError(f"ChatGPT trả về kết quả sai định dạng (nhận được: \"{' '.join(text.split())[:160]}\"). {_chan_doan(s)}")
    raise ChatGPTWebError(f"ChatGPT không phản hồi sau {int(timeout)} giây. {_chan_doan(s)} (Nếu trang đã có câu trả lời: bộ chọn của chatgpt.com "
                          "có thể đã đổi, chỉnh CHATGPT_MESSAGE_SELECTOR, các bộ chọn ngăn bằng dấu |.)")


# ---------------------------------------------------------------- API cho phần còn lại của app

def ask(prompt: str, done, timeout: float = ASK_TIMEOUT, url: str = "") -> tuple[str, str]:
    """Hỏi ChatGPT. `url` rỗng: cuộc trò chuyện MỚI (tab Nội dung khi Page chưa có cuộc riêng). `url` là link cuộc: tiếp tục cuộc đó (giữ ngữ cảnh,
    không tạo cuộc mới; cuộc đó không còn thì mở cuộc mới). `url=CUOC_VAN_BAN` (mọi việc văn bản của AI dịch): tiếp tục cuộc dùng gần nhất và nhớ
    lại link; cuộc đó lỗi (không trả lời, sai định dạng, không gõ được...) thì quên nó để lần thử lại mở cuộc mới — chưa đăng nhập, bị xác minh, hết
    lượt hay trình duyệt hỏng không phải lỗi của cuộc nên giữ. Mọi prompt phải tự đủ bối cảnh vì cuộc dùng chung cho nhiều việc. Trả (chữ trả lời,
    link cuộc trò chuyện hoặc ""). `ChatGPTHetHanMuc` khi hết lượt (nghỉ HET_HAN_MUC_NGHI giây)."""
    global _het_han_muc_den
    van_ban = url == CUOC_VAN_BAN
    with _login_lock:
        if _login["state"] == "waiting":
            raise ChatGPTWebError("Đang mở cửa sổ đăng nhập ChatGPT, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise ChatGPTWebError("ChatGPT đang bận với lượt khác, hãy thử lại sau.")
    try:
        if van_ban:
            url = cuoc_van_ban()          # đọc trong khoá: lượt ngay trước vừa ghi link là lượt này thấy
        try:
            text, link = _hoi_mot_lan(prompt, done, timeout, url)
        except ChatGPTCuocDay:
            # Lượt này làm đầy cuộc: bỏ cuộc đó rồi gửi lại ĐÚNG lời nhờ vào cuộc mới, một lần (lời nhờ nào cũng tự đủ bối cảnh). Cuộc mới mà vẫn
            # báo đầy thì để lỗi đi lên như mọi lỗi khác, không lặp.
            if van_ban:
                quen_cuoc_van_ban()
            text, link = _hoi_mot_lan(prompt, done, timeout, "")
        if _session is not None:
            _session["used"] = time.time()
        if van_ban and link:
            _ghi_cuoc_van_ban(link)
    except ChatGPTHetHanMuc as e:
        _het_han_muc_den = time.time() + HET_HAN_MUC_NGHI
        _set_last(False, str(e))
        raise
    except chat_web.WebChatError as e:
        if _session is not None:
            _session["used"] = time.time()
        if van_ban and str(e) not in (MSG_CHUA_DANG_NHAP, MSG_THU_THACH):
            quen_cuoc_van_ban()           # cuộc này lỗi: lần thử lại mở cuộc mới
        _set_last(False, str(e))
        raise ChatGPTWebError(str(e)) from None
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = ChatGPTWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return text, link


# Chạy trong trang chatgpt.com đã đăng nhập, dùng chính API mà giao diện của trang dùng: lấy dấu đăng nhập ở /api/auth/session (KHÔNG trả nó ra
# ngoài), liệt kê cuộc trò chuyện mới nhất trước (/backend-api/conversations, order=updated), "xoá" một cuộc bằng PATCH {is_visible: false} (đúng
# việc nút Xoá của trang làm). Cuộc đã ghim/gắn sao không đếm vào `keep` và không bị xoá; cuộc có mã trong `protect` luôn được giữ. Mỗi vòng xoá
# phần cũ rồi hỏi lại từ đầu (danh sách dồn lên sau khi xoá), giãn cách giữa các lệnh xoá. Trả JSON chỉ có số đếm và thông báo lỗi.
_CLEAN_SESSIONS_SCRIPT = """(async (keep, dry, protect) => {
  const out = {ok: false, deleted: 0, would_delete: 0, total: 0, protected: 0};
  let token = '';
  try {
    const r = await fetch('/api/auth/session', {credentials: 'include'});
    const d = await r.json().catch(() => null);
    token = (d && d.accessToken) || '';
  } catch (e) {}
  if (!token) { out.error = 'Không lấy được dấu đăng nhập của trang (chưa đăng nhập hoặc phiên đã hết hạn).'; return JSON.stringify(out); }
  const headers = {'Authorization': 'Bearer ' + token};
  const giu = new Set(protect);
  const ghim = (c) => !!(c.is_starred || c.pinned || c.is_pinned || c.pinned_time);
  for (let round = 0; round < 6; round++) {
    const r = await fetch('/backend-api/conversations?offset=0&limit=100&order=updated', {headers});
    if (!r.ok) { out.error = 'Lấy danh sách cuộc trò chuyện lỗi (HTTP ' + r.status + ').'; return JSON.stringify(out); }
    const d = await r.json().catch(() => null);
    if (!d || !Array.isArray(d.items)) { out.error = 'Danh sách cuộc trò chuyện sai định dạng.'; return JSON.stringify(out); }
    const thuong = d.items.filter(c => c && c.id && !ghim(c));
    const cu = thuong.slice(keep);
    const xoa = cu.filter(c => !giu.has(c.id));
    if (round === 0) { out.total = typeof d.total === 'number' ? d.total : d.items.length; out.protected = cu.length - xoa.length; }
    if (dry) { out.ok = true; out.would_delete = xoa.length; return JSON.stringify(out); }
    let done = 0;
    for (const c of xoa) {
      const x = await fetch('/backend-api/conversation/' + encodeURIComponent(c.id), {
        method: 'PATCH', headers: {...headers, 'Content-Type': 'application/json'}, body: JSON.stringify({is_visible: false})});
      if (!x.ok) { out.error = 'Xoá cuộc trò chuyện lỗi (HTTP ' + x.status + ').'; return JSON.stringify(out); }
      done++;
      await new Promise(res => setTimeout(res, 400));
    }
    out.deleted += done;
    if (!done || d.items.length < 100) break;
  }
  out.ok = true;
  return JSON.stringify(out);
})"""


def _ma_cuoc(url: str) -> str:
    """Mã cuộc trò chuyện trong link https://chatgpt.com/c/<mã>, "" nếu không phải link cuộc."""
    if not str(url or "").startswith(TIEN_TO_CUOC):
        return ""
    return url[len(TIEN_TO_CUOC):].split("?")[0].split("#")[0].split("/")[0]


def clean_old_sessions(keep: int = 2, dry_run: bool = False, giu_lai: list | tuple = ()) -> dict:
    """Xoá các cuộc trò chuyện cũ trên chatgpt.com, chừa `keep` cuộc gần nhất; LUÔN giữ cuộc việc văn bản đang dùng lại (`cuoc_van_ban`) và mọi link
    trong `giu_lai` (cuộc riêng của các Page ở tab Nội dung, người gọi truyền vào), không đụng cuộc đã ghim. `dry_run` chỉ đếm. Lỗi (chưa đăng
    nhập, API từ chối) là ChatGPTWebError, không giả vờ thành công. Trả {ok, provider, label, deleted, would_delete, kept, total, protected}."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise ChatGPTWebError("Đang mở cửa sổ đăng nhập ChatGPT, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise ChatGPTWebError("ChatGPT đang bận với lượt khác, hãy thử lại sau.")
    try:
        bao_ve = sorted({m for m in (_ma_cuoc(u) for u in [cuoc_van_ban(), *giu_lai]) if m})
        try:
            cdp, sid = _page()
            cdp.call("Page.navigate", {"url": URL_TRANG_CHU}, session=sid, timeout=PAGE_TIMEOUT)
            _cho_o_chat(cdp, sid, "", READY_TIMEOUT)
            script = f"({_CLEAN_SESSIONS_SCRIPT})({int(keep)}, {'true' if dry_run else 'false'}, {json.dumps(bao_ve)})"
            raw = cdp.call("Runtime.evaluate", {"expression": script, "awaitPromise": True, "returnByValue": True}, session=sid, timeout=180)
        except ChatGPTWebError:
            raise
        except Exception as e:
            try:
                _close_session()
            except Exception:
                pass
            raise ChatGPTWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).") from None
        if _session is not None:
            _session["used"] = time.time()
        val = (raw.get("result") or {}).get("value")
        try:
            res = json.loads(val) if isinstance(val, str) else {}
        except ValueError:
            res = {}
        if not res.get("ok"):
            raise ChatGPTWebError(f"Không dọn được cuộc trò chuyện của {LABEL}: {res.get('error') or 'trang không trả kết quả'} "
                                  f"(đã xoá {int(res.get('deleted') or 0)} cuộc trước khi lỗi).")
        total, deleted = int(res.get("total") or 0), int(res.get("deleted") or 0)
        return {"ok": True, "provider": "chatgpt", "label": LABEL, "dry_run": bool(dry_run), "deleted": deleted,
                "would_delete": int(res.get("would_delete") or 0), "kept": max(0, total - deleted), "total": total,
                "protected": int(res.get("protected") or 0)}
    finally:
        _browser_lock.release()


def check() -> dict:
    """Kiểm tra nhanh KHÔNG gửi gì: mở trang, thấy ô chat và đã đăng nhập. Trả {ok, ms}."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise ChatGPTWebError("Đang mở cửa sổ đăng nhập ChatGPT, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=CHECK_QUEUE_TIMEOUT):
        raise ChatGPTWebError("ChatGPT đang bận với một lượt khác (có thể lượt đó bị treo): hãy đợi nó xong hoặc khởi động lại AutoReup.")
    t0 = time.time()
    try:
        cdp, sid = _page()
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, "", CHECK_READY_TIMEOUT)
        if _session is not None:
            _session["used"] = time.time()
    except ChatGPTWebError as e:
        _set_last(False, str(e))
        raise
    except chat_web.WebChatError as e:
        _set_last(False, str(e))
        raise ChatGPTWebError(str(e)) from None
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = ChatGPTWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return {"ok": True, "ms": int((time.time() - t0) * 1000)}


# ---------------------------------------------------------------- chẩn đoán cấu trúc trang

# Sơ đồ cấu trúc của khung trò chuyện đang mở: mỗi dòng là một phần tử (thẻ.class{nhãn cấu trúc}:độ dài chữ). Chỉ nhãn cấu trúc (data-turn, data-testid, role,
# data-message-author-role...) và độ dài chữ, KHÔNG có nội dung trò chuyện. Dùng để chỉnh bộ chọn khi chatgpt.com đổi giao diện.
_OUTLINE_SCRIPT = """(() => {
  const cls = (e) => e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/).slice(0, 3).join('.') : '');
  const KEYS = ['data-message-author-role', 'data-turn', 'data-testid', 'role', 'data-message-id'];
  const out = [];
  const walk = (el, depth) => {
    if (out.length >= 160 || depth > 30) return;
    if (el.matches('form, nav, aside, header, footer, script, style, svg, button')) { out.push('  '.repeat(depth) + cls(el) + ' (bỏ qua)'); return; }
    const lab = KEYS.map(k => el.hasAttribute(k) ? k + (k === 'data-message-id' ? '' : '=' + String(el.getAttribute(k)).slice(0, 32)) : '').filter(Boolean).join(',');
    const kids = [...el.children].filter(c => c.children.length || (c.innerText || '').length);
    if (kids.length === 1 && !lab) { walk(kids[0], depth); return; }        // chuỗi phần tử một con không nhãn: gộp, không tốn dòng
    out.push('  '.repeat(depth) + cls(el) + '{' + lab + '}:' + (el.innerText || '').length);
    for (const c of kids) walk(c, depth + 1);
  };
  const root = document.querySelector('main') || document.body;
  walk(root, 0);
  const links = [...document.querySelectorAll('a[href^="/c/"]')].length;
  return JSON.stringify({path: location.pathname.replace(/[0-9a-f-]{20,}/g, '*'), links: links, outline: out});
})()"""


def chan_doan_cuoc_gan_nhat() -> dict:
    """Mở cuộc trò chuyện GẦN NHẤT ở thanh bên (không gửi gì) và trả sơ đồ cấu trúc của khung trò chuyện, để chỉnh bộ chọn. Không trả nội dung trò chuyện."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise ChatGPTWebError("Đang mở cửa sổ đăng nhập ChatGPT, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=CHECK_QUEUE_TIMEOUT):
        raise ChatGPTWebError("ChatGPT đang bận với một lượt khác.")
    try:
        cdp, sid = _page()
        cdp.call("Page.navigate", {"url": URL_TRANG_CHU}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, "", CHECK_READY_TIMEOUT)
        deadline, href = time.time() + 15, ""
        while time.time() < deadline and not href:
            href = str(chat_web._eval(cdp, sid, "(() => { const a = document.querySelector('a[href^=\"/c/\"]'); return a ? a.getAttribute('href') : ''; })()") or "")
            time.sleep(0.5)
        if not href.startswith("/c/"):
            raise ChatGPTWebError("Không thấy cuộc trò chuyện nào ở thanh bên để chẩn đoán (thanh bên có thể đang đóng hoặc đã đổi).")
        cdp.call("Page.navigate", {"url": "https://chatgpt.com" + href}, session=sid, timeout=PAGE_TIMEOUT)
        time.sleep(6)                                         # cuộc trò chuyện cũ tải lịch sử rồi mới dựng khối tin
        d = json.loads(chat_web._eval(cdp, sid, _OUTLINE_SCRIPT) or "{}")
        if _session is not None:
            _session["used"] = time.time()
        return d
    except chat_web.WebChatError as e:
        raise ChatGPTWebError(str(e)) from None
    finally:
        _browser_lock.release()


# ---------------------------------------------------------------- đăng nhập

def _set_login(state: str, message: str = "") -> None:
    with _login_lock:
        _login.update(state=state, message=message)


def _login_run() -> None:
    proc = None
    try:
        _close_session()
        proc = chat_web._launch_plain(URL_TRANG_CHU, profile=PROFILE_DIR)
        _set_login("waiting", "Hãy ĐĂNG NHẬP ChatGPT trong cửa sổ vừa mở (nên dùng tài khoản phụ; chưa đăng nhập thì ChatGPT vẫn cho chat ẩn danh nhưng AutoReup không nhận), "
                              "xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        _set_login("waiting", "Đang kiểm tra phiên đăng nhập...")
        cdp, sid = _page()
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        st, end, thu_thach_tu = {}, time.time() + READY_TIMEOUT, None
        while time.time() < end:
            st = _state(cdp, sid)
            if claude_web._thu_thach(st):
                thu_thach_tu = thu_thach_tu or time.time()
                if time.time() - thu_thach_tu >= claude_web.THU_THACH_CHO:
                    break
            else:
                thu_thach_tu = None
                if st.get("input") or "/auth/" in str(st.get("path") or ""):
                    break
            time.sleep(0.5)
        _close_session()
        if claude_web._thu_thach(st):
            _set_login("failed", "Bạn đã đăng nhập ở cửa sổ riêng, nhưng khi AutoReup mở lại để kiểm tra thì " + MSG_THU_THACH)
            return
        if not st.get("input") or _can_dang_nhap(st):
            _set_login("failed", "Chưa thấy phiên đăng nhập ChatGPT (còn nút Đăng nhập hoặc chưa thấy ô chat): có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại.")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _set_login("done", "Đã đăng nhập ChatGPT. Bấm Kiểm tra rồi bật Dùng làm dự phòng.")
    except chat_web.WebChatError as e:
        _set_login("failed", str(e))
    except Exception as e:
        _set_login("failed", f"Không mở được cửa sổ đăng nhập ({type(e).__name__}).")
    finally:
        if proc is not None and proc.poll() is None:
            try:
                chat_web._shutdown(proc, None)
            except Exception:
                pass
        _browser_lock.release()


def login_start() -> dict:
    if not trinh_duyet_bilibili.tim_trinh_duyet():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _login_lock:
        waiting = _login["state"] == "waiting"
    if waiting:
        return status()
    if not _browser_lock.acquire(blocking=False):
        raise HTTPException(409, "ChatGPT đang viết nội dung, hãy thử lại sau ít giây.")
    _login_cancel.clear()
    with _login_lock:
        _login.update(state="waiting", message="Đang mở cửa sổ đăng nhập...", started_at=time.time())
    threading.Thread(target=_login_run, daemon=True).start()
    return status()


def login_cancel() -> dict:
    _login_cancel.set()
    return status()
