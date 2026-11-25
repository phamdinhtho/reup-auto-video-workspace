"""Viết nội dung chữ bằng trang web chatgpt.com qua một cửa sổ Edge/Chrome THẬT: AI DỰ PHÒNG khi Claude hết lượt (tab Nội dung).

Cùng cách làm với `claude_web` (xem docstring ở đó): trình duyệt thật qua DevTools, KHÔNG giả UA hay che dấu hiệu tự động hoá, đăng nhập MỘT lần
bằng cửa sổ không có cổng gỡ lỗi (nên dùng TÀI KHOẢN PHỤ), phiên và cấu hình riêng (`data/chatgptweb.json`, hồ sơ `data/login/chatgpt-web/`).
Cuộc trò chuyện: việc văn bản của AI dịch (`url=CUOC_VAN_BAN`) DÙNG LẠI cuộc gần nhất và chỉ mở cuộc mới khi cuộc đó lỗi (cùng quy ước với DeepSeek
ở `chat_web`, tránh bị coi là spam); tab Nội dung truyền link cuộc riêng của Page hoặc không truyền gì (cuộc mới). Dọn chat cũ: `clean_old_sessions`. Đọc câu trả lời bằng cùng script `claude_web._STATE_SCRIPT` (nhiều bộ chọn rồi tìm theo cấu trúc);
trang không cho chữ trả lời dùng được (khối rỗng, nghi pending, sắp báo sai định dạng, hết giờ) thì đối chiếu với API của chính trang (`_theo_api`, lỗi AI web #48).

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
import re
import secrets
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services.canh_phien_ranh import canh_phien_ranh
from backend.ai.services import chat_web, cho_xac_minh, claude_web
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.database.luu_tru import doc_json, ghi_json
from backend.ai.services.loi_ai_web import theo_doi

LABEL = "ChatGPT"
URL_TRANG_CHU = "https://chatgpt.com/"
URL_CUOC_MOI = "https://chatgpt.com/"
TIEN_TO_CUOC = "https://chatgpt.com/c/"
CUOC_VAN_BAN = "van-ban"        # giá trị `url` đặc biệt của ask(): tiếp tục cuộc trò chuyện dùng gần nhất của việc văn bản (AI dịch)
CONFIG_FILE = Path(os.environ.get("CHATGPTWEB_FILE") or THU_MUC_DU_LIEU / "chatgptweb.json")
PROFILE_DIR = Path(os.environ.get("CHATGPTWEB_DIR") or THU_MUC_DU_LIEU / "login") / "chatgpt-web"
# Ô soạn tin THẬT (ProseMirror trong `form` của khung chat; ĐÃ ĐO 20/11/2026: không còn `#prompt-textarea`). KHÔNG dùng `textarea` trơn: sau câu trả lời dịch, chatgpt.com hiện bảng
# khảo sát "Follow my instructions more closely / ..." có ô `textarea` "Share any additional feedback..." (ngoài form) đứng TRƯỚC ô soạn tin, nên `querySelector` khớp nó: lời nhờ được
# gõ vào ô góp ý, ô soạn trống, nút Gửi không hiện (chỉ có nút "Bắt đầu Giọng nói") -> "chưa sẵn sàng nhận tin sau 60 giây ... nút Gửi=không thấy" (lỗi AI web #56).
INPUT_SELECTOR = os.environ.get("CHATGPT_INPUT_SELECTOR") or '#prompt-textarea, form div.ProseMirror[contenteditable="true"]'
# ĐÃ ĐO 13/11/2026 (giao diện "app shell" mới của chatgpt.com): KHÔNG còn `data-message-author-role`, `article` hay `.markdown`. Mỗi lượt là `div[data-talvt-turn-state]`, lượt trả lời nằm trong
# `div[data-content-search-unit-key="...:assistant"]` (có tiêu đề ẩn `h4[data-conversation-role=assistant]` "ChatGPT đã nói:" ở đầu, nên chữ đọc được có tiền tố đó: `bo_nhan_dau`). Bộ chọn cũ giữ phía sau
# cho giao diện cũ. Không khớp bộ chọn nào thì `claude_web._STATE_SCRIPT` rơi sang tìm theo cấu trúc và đọc NHẦM thanh bên (lỗi "sai định dạng" nhận được tiêu đề các cuộc trò chuyện).
MESSAGE_SELECTORS = [x.strip() for x in (os.environ.get("CHATGPT_MESSAGE_SELECTOR") or "").split("|") if x.strip()] or [
    '[data-content-search-unit-key$=":assistant"]', '[data-message-author-role="assistant"]', "article .markdown", ".markdown"]
NHAN_DAU_RE = re.compile(r"^\s*(?:ChatGPT\s+(?:đã nói|said)|Bạn đã nói|You said)\s*:?\s*", re.I)
STREAMING_SELECTOR = os.environ.get("CHATGPT_STREAMING_SELECTOR") or '[data-testid="stop-button"], button[aria-label*="Stop" i], button[aria-label^="Ngừng" i]'
# Văn bản DÀI dán vào ô chat được chatgpt.com gom thành thẻ đính kèm "Văn bản đã dán" (ĐÃ ĐO 13/11/2026: ~38.000 ký tự thành thẻ, ~5.700 ký tự vẫn ở trong ô). Lúc đó ô nhập TRỐNG (độ dài 0), thẻ nằm trong
# `[data-composer-attachments]` (mỗi thẻ có lớp `composer-attachment-surface`, nút xoá có nhãn "Xóa tệp đính kèm văn bản"), và nút tròn ở góc phải hiện "Ngừng" khoảng 6 đến 7 giây rồi mới thành "Gửi":
# bấm Enter lúc đó là gửi hụt (tin nằm chờ). Ô chat còn LƯU NHÁP theo từng cuộc nên một lần dán hỏng để lại chữ lẫn vào lần sau.
ATTACH_SELECTOR = os.environ.get("CHATGPT_ATTACH_SELECTOR") or "[data-composer-attachments] .composer-attachment-surface"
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
PENDING_SAU = 45                # giây sau khi gửi mà CHƯA có dấu hiệu ChatGPT trả lời (không khối trả lời, không nút Ngừng): coi là "pending", làm mới trang để kiểm tin đã lên máy chủ chưa
STUCK_SAU = 120                 # giây ChatGPT đang trả lời (có nút Ngừng) mà chữ đứng yên: coi là kẹt, làm mới trang để đọc lại
PENDING_LAM_MOI_TOI_DA = 2      # số lần làm mới trang vì pending/kẹt trước khi báo `ChatGPTPending`
API_SAU = 15                    # giây sau khi gửi mà trang vẫn KHÔNG cho chữ trả lời dùng được (khối trả lời rỗng, chỉ đọc được theo cấu trúc): hỏi API của trang (`_theo_api`)
API_NHIP = 6                    # giây tối thiểu giữa hai lần hỏi API của trang
API_TIMEOUT = 25
CUOC_DAY_CHO = 4.0              # giây dò biểu ngữ "cuộc đã đầy" sau khi mở cuộc đã lưu (biểu ngữ chỉ hiện SAU khi trang tải xong tin cũ, ĐÃ ĐO ~2 giây)
SAN_SANG_GUI_TOI_DA = 60        # giây chờ nút Gửi bật sau khi dán (thẻ "Văn bản đã dán" mất vài giây xử lý, ĐÃ ĐO ~7 giây cho 38.000 ký tự)
DA_GUI_CHO = 8.0                # giây chờ tin xuất hiện trong cuộc trò chuyện sau mỗi lần bấm gửi
GUI_THU_TOI_DA = 3              # số lần bấm gửi (nút Gửi, Enter, nút Gửi) trước khi báo không gửi được
LOI_LIEN_TIEP_DOI_CUOC = 5      # chỉ sau chừng này lần lỗi LIÊN TIẾP trên cuộc văn bản mới bỏ nó và mở cuộc mới (lỗi lẻ, lỗi đọc câu trả lời, selector hỏng không được đẻ ra cuộc mới mỗi lần)

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_xac_minh = cho_xac_minh.ChoXacMinh("chatgpt")     # đang chờ người dùng qua màn xác minh Cloudflare (xem cho_xac_minh)
_session: dict | None = None
_reaper_started = False
_het_han_muc_den = 0.0
_loi_lien_tiep = 0


class ChatGPTWebError(chat_web.WebChatError):
    """Lỗi viết bằng chatgpt.com; thông báo tiếng Việt, không chứa nội dung phản hồi hay dữ liệu đăng nhập."""


class ChatGPTHetHanMuc(ChatGPTWebError):
    """chatgpt.com báo hết lượt nhắn / giới hạn gói / quá tải: nghỉ rồi hãy thử lại."""


class ChatGPTPending(ChatGPTWebError):
    """Tin đã gửi nhưng ChatGPT không phản hồi (pending) hoặc đang trả lời mà kẹt, dù đã làm mới trang: người gọi thử lại nhanh thay vì chờ hết giờ."""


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
    """Công tắc "Dùng để dịch và viết nội dung" ở trang AI dịch: ChatGPT làm các việc văn bản TRƯỚC DeepSeek (dịch lời thoại, viết tên/mô
    tả video, gợi ý hashtag, rút gọn dòng cho vừa thời lượng, đoán ngôn ngữ, chỉnh bài đăng cộng đồng). DeepSeek luôn giữ trích xuất và hiệu
    đính sub gốc (đọc chữ trên ảnh), và nếu được bật thì thay ChatGPT khi công tắc này tắt hoặc ChatGPT lỗi. Độc lập với `enabled()` (công tắc "dùng làm dự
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
            "browser": dieu_khien_trinh_duyet.tim_trinh_duyet() is not None, "login": login, "last": dict(_last), "nghi_giay": con_nghi_giay(),
            "xac_minh": _xac_minh.can_xac_minh()}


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
# Bỏ cả khối mã và tin người dùng: cuộc dùng lại chứa các bản dịch cũ (mỗi dòng một phần tử trong khối mã), một câu thoại "cuộc trò chuyện này quá dài" không phải biểu ngữ.
_DAY_SCRIPT = """(() => {
  const nonce = __NONCE__;
  const re = new RegExp(__PATTERN__, 'i');
  for (const el of document.querySelectorAll('body *')) {
    if (el.children.length || el.closest('[contenteditable="true"], textarea, script, style, pre, code, [data-content-search-unit-key$=":user"], [data-message-author-role="user"]')) continue;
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


# Tin trả lời của lượt này theo API mà CHÍNH giao diện chatgpt.com dùng để vẽ cuộc trò chuyện (/backend-api/conversation/<mã>, dấu đăng nhập lấy ở /api/auth/session
# và KHÔNG trả ra ngoài; cùng cách `_CLEAN_SESSIONS_SCRIPT` đang dùng). Lỗi AI web #48 (19/11/2026): trang hiện khối trả lời của lượt RỖNG (độ dài chữ 0, không nút Ngừng) cả
# sau hai lần làm mới, nên code đoán "pending" rồi gửi lại cùng lời nhờ 3 lần, trong khi trang không cho biết máy chủ đang làm gì. ĐÃ ĐO cùng ngày: trong lúc ChatGPT viết,
# API trả tin trả lời `in_progress` kèm phần chữ đã có; xong thì `finished_successfully` đúng nguyên văn (8.406 ký tự khớp phần trang hiện), kể cả khi làm mới trang giữa chừng
# (trang trống vài giây sau khi tải lại, API thì không). Tin người dùng của lượt nhận ra bằng mã `ref-` (có trong lời nhờ, hoặc trong ghi chú khi lời nhờ thành tệp đính kèm).
# Chuỗi trả lời = các tin nằm SAU tin đó trên nhánh đang hiện (`current_node`), dừng ở tin người dùng kế tiếp. Trả JSON: ok, user (máy chủ có tin của lượt), msgs (loại,
# trạng thái, độ dài: không có nội dung), tra_loi (tin chữ cuối cùng gửi cho người dùng: trạng thái, end_turn, có phải tin cuối, chữ). `ma` để trống thì lấy từ đường dẫn trang.
_API_SCRIPT = """(async (nonce, ma) => {
  const out = {ok: false};
  try {
    ma = ma || ((location.pathname.match(/^\\/c\\/([0-9a-fA-F-]{36})/) || [])[1] || '');
    if (!ma) { out.loi = 'chưa có mã cuộc'; return JSON.stringify(out); }
    const s = await fetch('/api/auth/session', {credentials: 'include'});
    const sd = await s.json().catch(() => null);
    const tk = (sd && sd.accessToken) || '';
    if (!tk) { out.loi = 'không có dấu đăng nhập'; return JSON.stringify(out); }
    const r = await fetch('/backend-api/conversation/' + encodeURIComponent(ma), {headers: {'Authorization': 'Bearer ' + tk}});
    if (!r.ok) { out.loi = 'HTTP ' + r.status; return JSON.stringify(out); }
    const d = await r.json().catch(() => null);
    const map = (d && d.mapping) || {};
    const chu = (m) => { const c = (m && m.content) || {}; return (Array.isArray(c.parts) ? c.parts.filter(p => typeof p === 'string').join('') : '') + (typeof c.text === 'string' ? c.text : ''); };
    let u = '';
    for (const k in map) { const m = map[k] && map[k].message; if (m && m.author && m.author.role === 'user' && chu(m).includes(nonce)) u = k; }
    out.ok = true; out.user = !!u;
    if (!u) return JSON.stringify(out);
    let chuoi = [], thay = false;
    for (let k = d.current_node; k && map[k]; k = map[k].parent) { if (k === u) { thay = true; break; } chuoi.push(k); }
    if (thay) chuoi.reverse();
    else { chuoi = []; for (let k = u; map[k] && (map[k].children || []).length && chuoi.length < 40; ) { const c = map[k].children; k = c[c.length - 1]; chuoi.push(k); } }
    const tin = [];
    for (const k of chuoi) { const m = map[k] && map[k].message; if (!m || !m.author) continue; if (m.author.role === 'user') break; tin.push(m); }
    out.msgs = tin.map(m => ({role: m.author.role, ct: (m.content || {}).content_type || '', st: m.status || '', len: chu(m).length}));
    for (let i = tin.length - 1; i >= 0; i--) {
      const m = tin[i];
      if (m.author.role === 'assistant' && (m.recipient || 'all') === 'all' && (m.content || {}).content_type === 'text' && (!m.channel || m.channel === 'final')) {
        out.tra_loi = {st: m.status || '', het: m.end_turn === true, cuoi: i === tin.length - 1, text: chu(m)};
        break;
      }
    }
  } catch (e) { out.loi = String(e).slice(0, 80); }
  return JSON.stringify(out);
})"""


def _theo_api(cdp, sid, nonce: str) -> dict:
    """Tin trả lời của lượt (mã `nonce`) theo API của trang, xem `_API_SCRIPT`. {} khi không đọc được; không bao giờ ném (chỉ là nguồn đối chiếu)."""
    try:
        r = cdp.call("Runtime.evaluate", {"expression": f"{_API_SCRIPT}({json.dumps(nonce)}, '')", "returnByValue": True, "awaitPromise": True},
                     session=sid, timeout=API_TIMEOUT)
        d = json.loads((r.get("result") or {}).get("value") or "")
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _xet_api(a: dict) -> str:
    """Kết luận từ `_theo_api`: "xong" (máy chủ có câu trả lời ĐÃ XONG), "dang" (ChatGPT còn đang nghĩ / viết), "chua" (máy chủ có tin của lượt nhưng không có gì
    đang chạy và chưa có câu trả lời xong), "" (không biết: không đọc được, hoặc máy chủ không có tin của lượt: để cách cũ làm mới trang / gửi lại)."""
    if not isinstance(a, dict) or not a.get("ok") or not a.get("user"):
        return ""
    msgs = [m for m in (a.get("msgs") or []) if isinstance(m, dict)]
    if any(str(m.get("st") or "") == "in_progress" for m in msgs):
        return "dang"
    tl = a.get("tra_loi") if isinstance(a.get("tra_loi"), dict) else {}
    if str(tl.get("st") or "").startswith("finished") and (tl.get("het") or tl.get("cuoi")) and str(tl.get("text") or "").strip():
        return "xong"
    return "chua"


def _tom_tat_api(a: dict | None) -> str:
    """Một mẩu ngắn cho chẩn đoán: máy chủ thấy gì ở lượt này (không có nội dung trò chuyện). "" khi chưa hỏi API."""
    if a is None:
        return ""
    if not a:
        return "api=không đọc được"
    if a.get("loi"):
        return f"api=lỗi ({str(a['loi'])[:40]})"
    if not a.get("user"):
        return "api=máy chủ không có tin của lượt này"
    msgs = [m for m in (a.get("msgs") or []) if isinstance(m, dict)]
    if not msgs:
        return "api=máy chủ có tin nhưng chưa có tin trả lời"
    return "api=" + " ".join(f"{m.get('ct') or '?'}:{m.get('st') or '?'}:{m.get('len') or 0}" for m in msgs[-3:])


MSG_CHUA_DANG_NHAP = "Chưa đăng nhập ChatGPT hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại ở tab Kết nối & lịch."
MSG_THU_THACH = cho_xac_minh.thong_bao("chatgpt.com", LABEL)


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
    """Luồng nền: đóng cửa sổ khi rảnh quá IDLE_CLOSE giây, không chen vào lúc đang dùng (xem canh_phien_ranh)."""
    canh_phien_ranh(lambda: _session, lambda: IDLE_CLOSE, lambda: _browser_lock, lambda: _close_session())


def _cho_o_chat(cdp, sid, nonce: str, han: float) -> dict:
    """Chờ ô chat hiện VÀ đã đăng nhập. Chưa đăng nhập / bị xác minh thì ChatGPTWebError nêu đúng nguyên nhân."""
    deadline, st, thu_thach_tu = time.time() + han, {}, None
    while time.time() < deadline:
        st = _state(cdp, sid, nonce)
        if claude_web._thu_thach(st):
            thu_thach_tu = thu_thach_tu or time.time()
            if time.time() - thu_thach_tu >= claude_web.THU_THACH_CHO:
                _xac_minh.gap()
                raise ChatGPTWebError(MSG_THU_THACH)
        else:
            thu_thach_tu = None
            if st.get("input"):
                if _can_dang_nhap(st):
                    raise ChatGPTWebError(MSG_CHUA_DANG_NHAP)
                _xac_minh.xong()
                return st
            if "/auth/" in str(st.get("path") or ""):
                raise ChatGPTWebError(MSG_CHUA_DANG_NHAP)
        time.sleep(0.5)
    if claude_web._thu_thach(st):
        _xac_minh.gap()
        raise ChatGPTWebError(MSG_THU_THACH)
    raise ChatGPTWebError("Không thấy ô chat của ChatGPT: giao diện trang có thể đã đổi (chỉnh CHATGPT_INPUT_SELECTOR) "
                          "hoặc trang đang đòi xác minh (đặt CHATGPT_SHOW=1 rồi khởi động lại để hiện cửa sổ và xem).")


# Trạng thái khung soạn tin: chữ trong ô (đã bỏ khoảng trắng đầu cuối: ô trống của ProseMirror vẫn có 1 ký tự xuống dòng), số thẻ đính kèm, nút Gửi có và đã bật chưa, nút Ngừng.
_SOAN_TIN_SCRIPT = """(() => {
  const el = document.querySelector(__INPUT__);
  if (!el) return null;
  const val = (el.value !== undefined ? el.value : (el.innerText || ''));
  const root = el.closest('form') || document;
  const nut = [...root.querySelectorAll('button')].filter((b) => b.offsetParent !== null);
  const nhan = (b) => (b.getAttribute('aria-label') || '').trim();
  const gui = nut.find((b) => /^(gửi|send)/i.test(nhan(b)) || b.getAttribute('data-testid') === 'send-button');
  const dung = nut.some((b) => /^(ngừng|stop)/i.test(nhan(b)) || b.getAttribute('data-testid') === 'stop-button');
  return JSON.stringify({typed: val.trim().length, chips: document.querySelectorAll(__ATTACH__).length, send: !!gui,
                         send_on: !!gui && !(gui.disabled || gui.getAttribute('aria-disabled') === 'true'), stop: dung});
})()"""

# Xoá nháp: bấm nút xoá của mọi thẻ đính kèm, rồi xoá chữ trong ô.
_XOA_SOAN_SCRIPT = """(() => {
  const att = document.querySelector('[data-composer-attachments]');
  if (att) [...att.querySelectorAll('button[aria-label]')].filter((b) => /xóa|xoá|remove|delete/i.test(b.getAttribute('aria-label'))).forEach((b) => b.click());
  const el = document.querySelector(__INPUT__);
  if (!el) return false;
  el.focus();
  if (el.value !== undefined) { el.value = ''; el.dispatchEvent(new Event('input', {bubbles: true})); }
  else { document.execCommand('selectAll', false); document.execCommand('delete', false); }
  return true;
})()"""

_BAM_GUI_CG_SCRIPT = """(() => {
  const el = document.querySelector(__INPUT__);
  const root = (el && el.closest('form')) || document;
  const b = [...root.querySelectorAll('button')].find((x) => x.offsetParent !== null && (/^(gửi|send)/i.test((x.getAttribute('aria-label') || '').trim()) || x.getAttribute('data-testid') === 'send-button')
                                                 && !x.disabled && x.getAttribute('aria-disabled') !== 'true');
  if (!b) return false;
  b.click();
  return true;
})()"""

# Tin người dùng MỚI so với mốc (`__tinMoi(mốc)`): tin người dùng cuối cùng nằm SAU tin người dùng cuối cùng lúc lấy mốc (`last_user` = khoá `data-content-search-unit-key` /
# `data-message-id` của nó). Mốc không có khoá (cuộc mới chưa có tin, giao diện cũ) thì so SỐ tin. Trả phần tử tin mới cuối cùng hoặc null. Neo theo VỊ TRÍ chứ không theo số khối
# trả lời: lỗi AI web #39 (17/11/2026) đếm khối lúc trang chưa vẽ xong lượt trước, nên câu trả lời của lượt TRƯỚC (bảng thuật ngữ, 43 cặp) bị đọc thành câu trả lời của lượt rà lại.
_JS_TIN_MOI = """
  const __khoa = (e) => e.getAttribute('data-content-search-unit-key') || e.getAttribute('data-message-id') || '';
  const __tinMoi = (base) => {
    const users = [...document.querySelectorAll(__USER__)];
    if (!base.last_user) return users.length > (base.user || 0) ? users[users.length - 1] : null;
    const tu = users.find((u) => __khoa(u) === base.last_user);
    if (!tu) return null;
    const moi = users.filter((u) => tu.compareDocumentPosition(u) & Node.DOCUMENT_POSITION_FOLLOWING);
    return moi.length ? moi[moi.length - 1] : null;
  };
"""

# Tin đã đi: ô soạn đã trống (không chữ, không thẻ) VÀ có một dấu hiệu máy chủ đã nhận: mã `ref-` của lượt hiện trong cuộc trò chuyện, HOẶC nút Ngừng đang hiện (ChatGPT đang trả lời), HOẶC có tin của
# người dùng mới so với mốc trước khi gửi. Không được chỉ dựa vào mã `ref-`: tin DÀI bị chatgpt.com đổi thành tệp "Văn bản đã dán (n).txt — Tài liệu" nên mã biến mất khỏi chữ của trang (ĐÃ ĐO 13/11/2026).
_DA_GUI_SCRIPT = """(() => {""" + _JS_TIN_MOI + """
  const el = document.querySelector(__INPUT__);
  const att = document.querySelectorAll(__ATTACH__).length;
  const val = el ? (el.value !== undefined ? el.value : (el.innerText || '')).trim().length : 0;
  const root = (el && el.closest('form')) || document;
  const dung = [...root.querySelectorAll('button')].some((b) => b.offsetParent !== null && (/^(ngừng|stop)/i.test((b.getAttribute('aria-label') || '').trim()) || b.getAttribute('data-testid') === 'stop-button'));
  return JSON.stringify({trong: val === 0 && att === 0, thay: (document.body.innerText || '').includes(__NONCE__), stop: dung,
                         user: document.querySelectorAll(__USER__).length, moi: !!__tinMoi(__MOC__)});
})()"""

# Mốc TRƯỚC khi gửi: số tin người dùng, khoá của tin người dùng cuối cùng và số khối trả lời khớp từng bộ chọn. Câu trả lời của lượt này là các khối nằm SAU tin người dùng mới (không
# phụ thuộc mã `ref-`, xem `_JS_TIN_MOI`).
USER_SELECTOR = '[data-content-search-unit-key$=":user"], [data-message-author-role="user"]'
_MOC_SCRIPT = """(() => {
  const sels = {};
  for (const sel of __MESSAGES__) { try { sels[sel] = document.querySelectorAll(sel).length; } catch (e) { sels[sel] = 0; } }
  const users = [...document.querySelectorAll(__USER__)];
  const cuoi = users.length ? users[users.length - 1] : null;
  return JSON.stringify({user: users.length, sels: sels,
                         last_user: cuoi ? (cuoi.getAttribute('data-content-search-unit-key') || cuoi.getAttribute('data-message-id') || '') : ''});
})()"""
_TRA_LOI_THEO_MOC_SCRIPT = """(() => {""" + _JS_TIN_MOI + """
  const cuoi = __tinMoi(__MOC__);
  if (!cuoi) return JSON.stringify({n: 0, text: '', sel: ''});
  for (const sel of __MESSAGES__) {
    let found = [];
    try { found = [...document.querySelectorAll(sel)]; } catch (e) {}
    const sau = found.filter((e) => cuoi.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING);
    if (sau.length) return JSON.stringify({n: sau.length, text: sau.map((e) => e.innerText || '').join('\\n'), sel: sel});
  }
  return JSON.stringify({n: 0, text: '', sel: ''});
})()"""
_TIN_MOI_SCRIPT = """(() => {""" + _JS_TIN_MOI + """
  return JSON.stringify({moi: !!__tinMoi(__MOC__)});
})()"""
MOC_DOC_TOI_DA = 10             # lần đọc mốc tối đa (~6 giây) chờ cuộc trò chuyện cũ vẽ xong các lượt trước khi lấy mốc


def _js_soan(template: str, nonce: str = "", moc: dict | None = None) -> str:
    return (template.replace("__INPUT__", json.dumps(INPUT_SELECTOR)).replace("__ATTACH__", json.dumps(ATTACH_SELECTOR)).replace("__NONCE__", json.dumps(nonce))
            .replace("__MESSAGES__", json.dumps(MESSAGE_SELECTORS)).replace("__USER__", json.dumps(USER_SELECTOR)).replace("__MOC__", json.dumps(moc or {"user": 0, "sels": {}})))


def _dau_moc(cdp, sid) -> dict:
    """Mốc đếm tin người dùng / khối trả lời của cuộc trò chuyện ĐANG MỞ, lấy trước khi gửi (lỗi đọc thì mốc rỗng)."""
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js_soan(_MOC_SCRIPT)))
    except Exception:
        return {"user": 0, "sels": {}}
    return d if isinstance(d, dict) and isinstance(d.get("sels"), dict) else {"user": 0, "sels": {}}


def _moc_on_dinh(cdp, sid, cuoc_cu: bool) -> dict:
    """Mốc lấy SAU khi trang đã vẽ xong các lượt cũ: đọc lại tới khi ba lần liền giống nhau (`cuoc_cu`: cuộc trò chuyện có sẵn thì còn phải thấy ít nhất một tin người dùng),
    tối đa `MOC_DOC_TOI_DA` lần. Lỗi AI web #39 (17/11/2026): tin cũ của cuộc tải chậm hơn ô chat, mốc lấy sớm thiếu lượt trước nên câu trả lời của lượt trước bị coi là mới."""
    moc, giong = _dau_moc(cdp, sid), 0
    for _ in range(MOC_DOC_TOI_DA):
        if giong >= 2 and (not cuoc_cu or int(moc.get("user") or 0) > 0):
            break
        time.sleep(0.6)
        moi = _dau_moc(cdp, sid)
        giong = giong + 1 if moi == moc else 0
        moc = moi
    return moc


def _co_tin_moi(cdp, sid, moc: dict) -> bool:
    """Trang đã có tin người dùng MỚI so với mốc chưa (tin của lượt này đã lên cuộc trò chuyện). Lỗi đọc thì coi là chưa."""
    try:
        return bool(json.loads(chat_web._eval(cdp, sid, _js_soan(_TIN_MOI_SCRIPT, moc=moc))).get("moi"))
    except Exception:
        return False


def _tra_loi_theo_moc(cdp, sid, moc: dict) -> dict:
    """{n, text, sel}: các khối trả lời nằm SAU tin người dùng mới so với mốc (câu trả lời của lượt này; chưa có tin mới thì n = 0, không bao giờ là câu trả lời của lượt
    trước). Dùng khi mã `ref-` của lượt không còn trong chữ của trang (tin dài thành tệp đính kèm mà ghi chú có mã không vào được ô)."""
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js_soan(_TRA_LOI_THEO_MOC_SCRIPT, moc=moc)))
    except Exception:
        return {"n": 0, "text": ""}
    return d if isinstance(d, dict) else {"n": 0, "text": ""}


def _doc_soan_tin(cdp, sid) -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js_soan(_SOAN_TIN_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _don_o_soan(cdp, sid) -> None:
    """Xoá nháp còn trong ô chat (chữ và thẻ đính kèm) TRƯỚC khi dán lời nhờ mới: chatgpt.com lưu nháp theo từng cuộc, nên một lần dán hỏng/bị bỏ dở sẽ lẫn vào lần sau. Thử tối đa 3 lần; không xoá được
    thì thôi (không chặn việc đang làm)."""
    for _ in range(3):
        d = _doc_soan_tin(cdp, sid)
        if not d.get("typed") and not d.get("chips"):
            return
        try:
            chat_web._eval(cdp, sid, _js_soan(_XOA_SOAN_SCRIPT))
        except Exception:
            return
        time.sleep(0.8)


# Lời nhờ dài bị chatgpt.com gom thành thẻ "Văn bản đã dán" thì ô tin nhắn TRỐNG. ĐÃ GẶP 15/11/2026 (lời nhờ dịch 17.628 ký tự): ChatGPT không làm mà trả lời bằng một câu HỎI
# LẠI ("Bạn muốn mình dịch toàn bộ sang tiếng Việt... như yêu cầu trong tệp."), và mã `ref-` của lượt không còn trên trang. Gõ thêm dòng ngắn này vào ô, cạnh thẻ: ChatGPT làm ngay,
# và tin của lượt lại có mã `ref-` nên câu trả lời đọc theo mã như tin ngắn (không phải đoán theo số khối, làm mới trang không còn tưởng tin chưa lên rồi gửi trùng).
GHI_CHU_DINH_KEM = ("({nonce}) The attached pasted text is my complete request for this turn. Carry it out now, exactly as written, and reply only in the format "
                    "it asks for. Do not ask me to confirm and do not summarize it. ({nonce}-end)")


def _them_ghi_chu(cdp, sid, ghi_chu: str) -> bool:
    """Gõ `ghi_chu` vào ô chat (đang chỉ có thẻ đính kèm); gõ không vào thì DÁN thử một lần (ghi chú ngắn, vẫn nằm trong ô): thiếu ghi chú thì tin của lượt không có mã `ref-`
    và câu trả lời phải đọc theo mốc (lỗi AI web #39). Trả có vào ô không; không vào thì thôi (vẫn gửi được thẻ như trước, không chặn việc đang làm)."""
    for lan in range(2):
        try:
            chat_web._eval(cdp, sid, _script(claude_web._FOCUS_SCRIPT))
            if lan == 0:
                cdp.call("Input.insertText", {"text": ghi_chu}, session=sid, timeout=30)
            else:
                chat_web._eval(cdp, sid, _script(claude_web._PASTE_TEXT_SCRIPT, text=ghi_chu), timeout=30)
        except Exception:
            continue
        for _ in range(5):
            time.sleep(0.4)
            if _doc_soan_tin(cdp, sid).get("typed"):
                return True
    return False


def _go_chu(cdp, sid, noi_dung: str, ghi_chu: str = "") -> None:
    """Dán lời nhờ vào ô chat. Đã vào ô khi ô có chữ HOẶC có thẻ đính kèm (văn bản dài bị chatgpt.com gom thành thẻ "Văn bản đã dán", ô nhập trống): trước đây chỉ đo độ dài ô nên thấy 0
    rồi dán lại lần nữa (dán trùng, tin gửi hụt). Thành thẻ mà ô trống thì gõ thêm `ghi_chu` (xem GHI_CHU_DINH_KEM)."""
    for lan in range(TYPE_ATTEMPTS):
        chat_web._eval(cdp, sid, _script(claude_web._FOCUS_SCRIPT))
        if lan == 0:
            n = chat_web._eval(cdp, sid, _script(claude_web._PASTE_TEXT_SCRIPT, text=noi_dung), timeout=30)
        else:
            cdp.call("Input.insertText", {"text": noi_dung}, session=sid, timeout=30)
            n = chat_web._eval(cdp, sid, _script(claude_web._TYPED_LEN_SCRIPT))
        for _ in range(5):                                                     # thẻ đính kèm hiện chậm hơn chữ một chút
            time.sleep(0.4)
            d = _doc_soan_tin(cdp, sid)
            if (isinstance(n, (int, float)) and n > 1) or d.get("typed") or d.get("chips"):
                if ghi_chu and d.get("chips") and not d.get("typed"):
                    _them_ghi_chu(cdp, sid, ghi_chu)
                return
    e = ChatGPTWebError("Không gõ được vào ô chat của ChatGPT: trang vẫn đang dựng lại hoặc ô nhập đã đổi.")
    try:                                   # lỗi AI web #78 (24/11/2026, 1 lần, chưa rõ nguyên nhân): ghi trạng thái khung soạn (chỉ số đếm và cờ, không có chữ của tin) vào dòng Chẩn đoán
        d = _doc_soan_tin(cdp, sid)
        e.chan_doan = (f"đường dẫn {str(chat_web._eval(cdp, sid, 'location.pathname') or '')[:12]}, trang {chat_web._eval(cdp, sid, 'document.readyState')}, lời nhờ "
                       f"{len(noi_dung)} ký tự, " + (f"ô soạn: {json.dumps(d, ensure_ascii=False)}" if d else "không thấy ô soạn theo CHATGPT_INPUT_SELECTOR"))
    except Exception:
        pass
    raise e


MSG_CHUA_SAN_SANG = ("ChatGPT chưa sẵn sàng nhận tin sau {giay} giây (văn bản dán còn đang xử lý hoặc nút Gửi không bật), nên chưa gửi. {chi_tiet}")

# Chỉ đọc lúc hết giờ chờ nút Gửi: chữ trên thẻ đính kèm (tên tệp, trạng thái tải lên hay lỗi của thẻ) và thông báo đang hiện của trang (toast/alert). Lỗi AI web #38 (17/11/2026):
# thẻ "Văn bản đã dán" của lời nhờ 17.215 ký tự, ô có ghi chú, nút Gửi có nhưng TẮT suốt 60 giây, không nút Ngừng; chưa biết vì sao, lần sau chữ này cho biết.
_KET_SOAN_SCRIPT = """(() => {
  const gon = (t) => (t || '').replace(/\\s+/g, ' ').trim();
  const the = [...document.querySelectorAll(__ATTACH__)].map((e) => gon(e.innerText).slice(0, 60)).filter((t) => t).join(' | ');
  const bao = [...document.querySelectorAll('[role="alert"], [role="status"], [data-testid*="toast" i], [class*="toast" i]')]
    .filter((e) => e.offsetParent !== null).map((e) => gon(e.innerText)).filter((t) => t).join(' | ');
  return JSON.stringify({the: the.slice(0, 90), bao: bao.slice(0, 140)});
})()"""


def _ket_soan(cdp, sid) -> str:
    """Chuỗi chẩn đoán khi nút Gửi không bật: chữ trên thẻ đính kèm và thông báo của trang (rỗng nếu không có gì hoặc đọc lỗi)."""
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js_soan(_KET_SOAN_SCRIPT)))
    except Exception:
        return ""
    if not isinstance(d, dict):
        return ""
    phan = [f"chữ trên thẻ=\"{d['the']}\"" if d.get("the") else "", f"thông báo của trang=\"{d['bao']}\"" if d.get("bao") else ""]
    return " ".join(p for p in phan if p)


def _cho_san_sang_gui(cdp, sid, han: float = SAN_SANG_GUI_TOI_DA, nonce: str = "") -> dict:
    """Chờ tới khi ô chat có nội dung (chữ hoặc thẻ đính kèm) VÀ nút Gửi đã bật VÀ không còn nút Ngừng (thẻ "Văn bản đã dán" đang xử lý thì nút tròn hiện "Ngừng"). Hết giờ thì báo lỗi nêu rõ
    đang kẹt ở đâu (không gửi bừa: gửi lúc nút chưa sẵn sàng làm tin nằm chờ mãi). Nút Gửi bị khoá mà trang hiện biểu ngữ "Cửa sổ ngữ cảnh đã đầy" (ĐÃ ĐO 13/11/2026: tin dài bị khoá nút Gửi ở
    cuộc đã đầy) thì `ChatGPTCuocDay` ngay để sang cuộc mới, không chờ hết giờ."""
    t0, d, lan = time.time(), {}, 0
    while time.time() - t0 < han:
        d = _doc_soan_tin(cdp, sid)
        if (d.get("typed") or d.get("chips")) and d.get("send_on") and not d.get("stop"):
            return d
        lan += 1
        if lan % 4 == 0 and not d.get("send_on") and _cuoc_day(cdp, sid, nonce):        # mỗi ~2 giây (quét cả trang tốn hơn đọc ô soạn)
            raise ChatGPTCuocDay(MSG_CUOC_DAY)
        time.sleep(0.5)
    them = _ket_soan(cdp, sid)
    ct = (f"[ô có chữ={d.get('typed', '?')} ký tự, thẻ đính kèm={d.get('chips', '?')}, nút Gửi={'bật' if d.get('send_on') else ('có nhưng tắt' if d.get('send') else 'không thấy')}, "
          f"nút Ngừng={'có' if d.get('stop') else 'không'}{', ' + them if them else ''}]")
    raise ChatGPTWebError(MSG_CHUA_SAN_SANG.format(giay=int(han), chi_tiet=ct))


def _da_gui(cdp, sid, nonce: str, cho: float = DA_GUI_CHO, moc: dict | None = None) -> bool:
    t0 = time.time()
    while time.time() - t0 < cho:
        try:
            d = json.loads(chat_web._eval(cdp, sid, _js_soan(_DA_GUI_SCRIPT, nonce, moc=moc)))
        except Exception:
            d = {}
        if isinstance(d, dict) and d.get("trong") and (d.get("thay") or d.get("stop") or (moc is not None and d.get("moi"))):
            return True
        time.sleep(0.5)
    return False


def _gui_tin(cdp, sid, nonce: str, moc: dict | None = None) -> None:
    """Gửi tin ĐÃ dán: chờ nút Gửi sẵn sàng (`_cho_san_sang_gui`), bấm nút Gửi, rồi KIỂM tin đã đi (ô soạn trống và mã của lượt hiện trong cuộc trò chuyện). Chưa đi thì thử Enter rồi bấm lại, tối
    đa `GUI_THU_TOI_DA` lần; vẫn không đi thì báo lỗi (thay vì chờ câu trả lời không bao giờ tới rồi hết ASK_TIMEOUT)."""
    _cho_san_sang_gui(cdp, sid, nonce=nonce)
    for lan in range(GUI_THU_TOI_DA):
        if lan == 1:
            chat_web._press_enter(cdp, sid)
        else:
            chat_web._eval(cdp, sid, _js_soan(_BAM_GUI_CG_SCRIPT))
        if _da_gui(cdp, sid, nonce, moc=moc):
            return
        _cho_san_sang_gui(cdp, sid, han=15, nonce=nonce)                       # nút vẫn đang bận thì chờ nó bật lại rồi mới thử tiếp
    raise ChatGPTWebError("ChatGPT không gửi được tin: nút Gửi đã bật nhưng bấm xong tin vẫn nằm ở ô soạn (không thấy tin của lượt này trong cuộc trò chuyện).")


def bo_nhan_dau(text: str) -> str:
    """Bỏ tiêu đề ẩn "ChatGPT đã nói:" ở đầu chữ đọc từ lượt trả lời (giao diện mới của chatgpt.com đặt nó trong cùng khối với câu trả lời)."""
    return NHAN_DAU_RE.sub("", text or "", count=1)


def _chan_doan(s: dict, api: dict | None = None) -> str:
    """Chẩn đoán dùng chung với claude.ai; đọc theo cấu trúc thì ghi thêm ĐẦU chữ đã đọc (ngắn, đứng trước phần dài vì bảng lỗi chỉ giữ 400 ký tự): lỗi AI web #44
    chỉ biết "39 ký tự" mà không biết trang đang hiện gì ở chỗ câu trả lời (thông báo lỗi, biểu ngữ, dấu đang nghĩ...). Đã hỏi API của trang thì ghi máy chủ thấy gì
    ĐẦU TIÊN (lỗi #48 mất phần sau của chẩn đoán vì bị cắt)."""
    d = claude_web._chan_doan(s)
    if str((s.get("diag") or {}).get("method") or "") == "cau-truc":
        chu = " ".join(str(s.get("text") or "").split())[:60].replace('"', "'")
        d = d.replace("[Chẩn đoán: ", f"[Chẩn đoán: chữ đọc theo cấu trúc=\"{chu}\", ", 1)
    if api is not None:
        d = d.replace("[Chẩn đoán: ", f"[Chẩn đoán: {_tom_tat_api(api)}, ", 1)
    return d


def _tom_tat_tra_loi(text: str, can: int | None = None, dem=None) -> str:
    """Tóm tắt câu trả lời bị coi là sai định dạng (dùng chung `chat_web.tom_tat_tra_loi`)."""
    return chat_web.tom_tat_tra_loi(text, can, dem)


def _tin_da_len(cdp, sid, nonce: str, moc: dict | None) -> bool:
    """Máy chủ đã nhận tin của lượt này chưa: mã `ref-` có trong chữ của trang, hoặc có tin người dùng mới so với mốc trước khi gửi (kéo theo câu trả lời của nó)."""
    try:
        if nonce in str(chat_web._eval(cdp, sid, "document.body.innerText") or ""):
            return True
        if moc is not None and _co_tin_moi(cdp, sid, moc):
            return True
    except Exception:
        return False
    return False


def _lam_moi_trang(cdp, sid, nonce: str, dich: str, moc: dict | None = None) -> bool:
    """Tải lại trang cuộc trò chuyện hiện tại (hoặc `dich` nếu chưa có link cuộc) rồi cho biết tin của lượt này (mã `nonce`) có trong cuộc trò chuyện không, tức máy chủ đã nhận tin. Dùng khi tin "pending":
    trang đứng nhưng máy chủ có thể đã trả lời xong (tải lại là thấy), hoặc chưa bao giờ nhận tin (cần gửi lại)."""
    href = str(chat_web._eval(cdp, sid, "location.href") or "")
    cdp.call("Page.navigate", {"url": href if href.startswith(TIEN_TO_CUOC) else dich}, session=sid, timeout=PAGE_TIMEOUT)
    _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
    for _ in range(6):                                                        # tin cũ của cuộc tải chậm hơn ô chat
        time.sleep(1.0)
        if _tin_da_len(cdp, sid, nonce, moc):
            return True
    return False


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
    day = False
    if dich != URL_CUOC_MOI:
        t_day = time.time()
        while True:                                                            # biểu ngữ "đã đầy" hiện SAU khi trang tải xong tin cũ (~2 giây): dò vài giây thay vì một lần
            day = _cuoc_day(cdp, sid)
            if day or time.time() - t_day >= CUOC_DAY_CHO:
                break
            time.sleep(1.0)
    if day:
        # Cuộc đã lưu đầy cửa sổ ngữ cảnh: sang cuộc mới NGAY (trước khi gõ), khỏi gửi vào chỗ không ai trả lời rồi chờ hết ASK_TIMEOUT.
        # Link cuộc mới do `ask` ghi đè lên link cũ (việc văn bản) hoặc trả cho người gọi (cuộc riêng của Page).
        cdp.call("Page.navigate", {"url": URL_CUOC_MOI}, session=sid, timeout=PAGE_TIMEOUT)
        _cho_o_chat(cdp, sid, nonce, READY_TIMEOUT)
        time.sleep(0.8)
    _don_o_soan(cdp, sid)                                                      # nháp cũ (nếu có) không được lẫn vào lời nhờ này
    # Mốc trước khi gửi (tin dài có thể mất mã `ref-` khỏi chữ của trang, khi đó câu trả lời neo theo tin người dùng mới), lấy khi trang đã vẽ xong các lượt cũ
    moc = _moc_on_dinh(cdp, sid, dich != URL_CUOC_MOI and not day)
    ghi_chu = GHI_CHU_DINH_KEM.format(nonce=nonce)
    _go_chu(cdp, sid, f"({nonce})\n{prompt}\n({nonce}-end)", ghi_chu)
    _gui_tin(cdp, sid, nonce, moc)                                             # chờ nút Gửi sẵn sàng (văn bản dài thành thẻ "Văn bản đã dán" cần vài giây), bấm, rồi kiểm tin đã đi

    t0 = time.time()
    last_text, changed_at, resent, s = None, t0, False, {}
    moc_tien_trien, lam_moi, da_thay_dau_hieu = t0, 0, False                  # mốc lần cuối thấy ChatGPT tiến triển (dấu hiệu trả lời đầu tiên, hoặc chữ đổi)
    lan_do_day = 0.0                                                           # lần cuối dò biểu ngữ "đã đầy" khi chữ chỉ đọc được theo cấu trúc
    api, lan_hoi_api, api_dang = None, 0.0, False                              # lần đọc API của trang gần nhất, lúc đọc, API đang báo ChatGPT còn làm

    def hoi_api() -> str:
        """Hỏi API của trang (cách nhau ít nhất API_NHIP giây, không thì dùng lại lần trước) và trả kết luận của `_xet_api`."""
        nonlocal api, lan_hoi_api
        if api is None or time.time() - lan_hoi_api >= API_NHIP:
            lan_hoi_api = time.time()
            api = _theo_api(cdp, sid, nonce)
        return _xet_api(api)

    def ket_qua(text: str, cach: str) -> tuple[str, str]:
        link = str(chat_web._eval(cdp, sid, "location.href") or "")
        _last["cach"] = cach
        return text, (link if link.startswith(TIEN_TO_CUOC) else "")

    def sai_dinh_dang(text: str, qua_api: bool = False) -> ChatGPTWebError:
        return ChatGPTWebError(f"ChatGPT trả về kết quả sai định dạng ({_tom_tat_tra_loi(text, getattr(done, 'can', None), getattr(done, 'dem', None))}"
                               f"{', đọc qua API của trang' if qua_api else ''}). {_chan_doan(s, api)}")

    while time.time() - t0 < timeout:
        time.sleep(POLL)
        s = _state(cdp, sid, nonce) or s
        if not s:
            continue
        if "/auth/" in str(s.get("path") or ""):
            raise ChatGPTWebError(MSG_CHUA_DANG_NHAP)
        if claude_web._thu_thach(s):
            _xac_minh.gap()
            raise ChatGPTWebError(MSG_THU_THACH)
        if not (s.get("diag") or {}).get("start"):
            # Không thấy mã `ref-` của lượt (tin dài đã thành tệp đính kèm): lấy câu trả lời theo số khối sau mốc thay vì coi là chưa có.
            r = _tra_loi_theo_moc(cdp, sid, moc)
            if int(r.get("n") or 0) > 0:
                s = {**s, "n": int(r["n"]), "text": str(r.get("text") or ""),
                     "diag": {**(s.get("diag") or {}), "method": f"theo mốc ({r.get('sel') or '?'})"}}     # chẩn đoán ghi rõ đã đọc theo mốc chứ không theo mã
        dang_viet = int(s.get("streaming") or 0) > 0
        if (dang_viet or int(s.get("n") or 0) >= 1) and not da_thay_dau_hieu:
            da_thay_dau_hieu, moc_tien_trien = True, time.time()               # ChatGPT bắt đầu trả lời: hết nghi pending
        # Chữ đọc "theo cấu trúc" (không bộ chọn nào khớp khối trả lời nằm sau tin của lượt này) KHÔNG phải bằng chứng ChatGPT đã trả lời: trên giao diện hiện tại cách đó đọc
        # nhầm dòng chân trang "ChatGPT có thể mắc lỗi..." (58 ký tự, lỗi AI web #45) hay một lượt không phải câu trả lời (39 ký tự, lỗi #44, 18/11/2026). Chữ đó chặn mọi phép
        # kiểm "chưa có câu trả lời" ở dưới (biểu ngữ cuộc đã đầy, hết lượt), nên khi đọc theo cấu trúc vẫn dò hai thứ đó, và không cho nó né kiểm pending.
        theo_cau_truc = str((s.get("diag") or {}).get("method") or "") == "cau-truc"
        # Đã có câu trả lời đủ chữ mà ChatGPT không còn viết (không nút Ngừng): đó là câu trả lời ĐÃ XONG, đúng hay sai định dạng do `done` / GIVE_UP_STABLE quyết định ở dưới, KHÔNG phải pending.
        # Trước 15/11/2026 câu trả lời xong mà sai định dạng (ChatGPT hỏi lại) đứng yên quá PENDING_SAU (45 < GIVE_UP_STABLE 60) bị coi là pending: làm mới trang 2 lần rồi mới báo
        # "không phản hồi (pending)", mất ~3 phút trước khi người gọi sang DeepSeek, và lỗi ghi lại không nói ChatGPT đã trả lời gì.
        xong_chu = (not dang_viet and not theo_cau_truc and int(s.get("n") or 0) >= 1
                    and len(bo_nhan_dau(str(s.get("text") or "")).strip()) >= claude_web.CHU_TOI_THIEU_DE_BO_CUOC)
        qua_han = not xong_chu and time.time() - moc_tien_trien > (STUCK_SAU if dang_viet else PENDING_SAU)
        # Trang không cho chữ trả lời dùng được (khối trả lời rỗng hay chỉ có tiêu đề ẩn, chữ chỉ đọc được theo cấu trúc) đã lâu, hoặc sắp coi là pending/kẹt: hỏi API của trang
        # (lỗi AI web #48: khối trả lời RỖNG cả sau hai lần làm mới, code đoán pending rồi gửi lại cùng lời nhờ). Máy chủ có câu trả lời xong thì dùng luôn; ChatGPT còn đang
        # nghĩ / viết thì đó là tiến triển (KHÔNG làm mới trang, không gửi lại, chờ tới hết `timeout`); không biết hoặc máy chủ chưa làm gì thì giữ đường cũ ở dưới.
        trang_trong = theo_cau_truc or not bo_nhan_dau(str(s.get("text") or "")).strip()
        if not xong_chu and (qua_han or api_dang or (trang_trong and time.time() - t0 >= API_SAU)):
            kq_api = hoi_api()
            if kq_api == "xong":
                text = str((api.get("tra_loi") or {}).get("text") or "")
                if done(text):
                    return ket_qua(text, "api")
                raise sai_dinh_dang(text, qua_api=True)
            api_dang = kq_api == "dang"
            if api_dang:
                moc_tien_trien = time.time()
                qua_han = False
        # Kiểm phản hồi: gửi xong mà không thấy dấu hiệu trả lời PENDING_SAU giây (pending), hoặc đang trả lời mà chữ đứng yên STUCK_SAU giây (kẹt) thì tải lại trang: tin đã lên máy chủ thì đọc
        # lại câu trả lời, chưa lên (nháp vẫn nằm đó) thì gửi lại ĐÚNG tin. Làm mới tối đa PENDING_LAM_MOI_TOI_DA lần rồi báo `ChatGPTPending` (người gọi thử lại nhanh, không để bước bị lặng lẽ bỏ qua).
        if qua_han:
            if _cuoc_day(cdp, sid, nonce):                                     # cuộc đầy thì làm mới trang vô ích: sang cuộc mới ngay
                raise ChatGPTCuocDay(MSG_CUOC_DAY)
            if lam_moi >= PENDING_LAM_MOI_TOI_DA:
                raise ChatGPTPending(f"ChatGPT nhận tin nhưng không phản hồi (pending) dù đã làm mới trang {lam_moi} lần. {_chan_doan(s, api)}")
            lam_moi += 1
            if not _lam_moi_trang(cdp, sid, nonce, dich, moc):
                _don_o_soan(cdp, sid)                                          # máy chủ chưa nhận tin: gửi lại đúng lời nhờ, không để nháp cũ lẫn vào
                _go_chu(cdp, sid, f"({nonce})\n{prompt}\n({nonce}-end)", ghi_chu)
                _gui_tin(cdp, sid, nonce, moc)
            moc_tien_trien, da_thay_dau_hieu, last_text, resent = time.time(), False, None, False
            continue
        chua_co = int(s.get("n") or 0) < 1 or not str(s.get("text") or "").strip()
        if chua_co or theo_cau_truc:
            # Chưa có câu trả lời (hoặc chỉ có chữ đọc theo cấu trúc) mà trang hiện biểu ngữ "đã đầy": lượt này vừa làm đầy cuộc (hoặc biểu ngữ hiện muộn sau khi mở). Không xét
            # khi đã có câu trả lời thật: biểu ngữ hiện sau đó thì câu trả lời vẫn dùng được, lượt kế tiếp sẽ tự sang cuộc mới ở bước kiểm trước khi gửi. Đọc theo cấu trúc
            # thì dò thưa hơn (mỗi ~3 giây: quét cả trang tốn hơn đọc trạng thái).
            if chua_co or time.time() - lan_do_day >= 3:
                lan_do_day = time.time()
                if _cuoc_day(cdp, sid, nonce):
                    raise ChatGPTCuocDay(MSG_CUOC_DAY)
            if chua_co and not resent and time.time() - t0 > RESEND_AFTER and int(s.get("typed") or 0) > 0:
                chat_web._press_enter(cdp, sid)
                chat_web._eval(cdp, sid, _js_soan(_BAM_GUI_CG_SCRIPT))     # nút Gửi của khung soạn (nhãn "Gửi"/"Send"; `data-testid="send-button"` không còn từ 20/11/2026)
                resent = True
            if s.get("limit"):
                raise ChatGPTHetHanMuc("ChatGPT báo hết lượt nhắn hoặc đang quá tải.")
            if chua_co:
                continue
        text = bo_nhan_dau(str(s.get("text") or ""))
        now = time.time()
        if text != last_text:
            last_text, changed_at, moc_tien_trien = text, now, now
            continue
        if done(text) and now - changed_at >= SETTLE:
            return ket_qua(text, str((s.get("diag") or {}).get("method") or ""))
        # Còn nút Ngừng (ChatGPT còn làm) thì chữ đứng yên KHÔNG phải câu trả lời sai định dạng: lỗi AI web #61 (21/11/2026), lời nhờ dịch 14.198 ký tự thành tệp đính kèm, ChatGPT
        # ở pha "Đang tìm kiếm và kiểm tra tệp đính kèm" (77 ký tự, dấu đang viết = 1) quá 60 giây thì bị báo sai định dạng; các lô cùng cỡ khác qua được pha này. Khi đó để
        # đường "kẹt" ở trên lo (STUCK_SAU, hỏi API, làm mới trang), bị chặn bởi `timeout` như mọi lượt.
        if now - changed_at >= GIVE_UP_STABLE and len(text.strip()) >= claude_web.CHU_TOI_THIEU_DE_BO_CUOC and not dang_viet:
            # Trước khi kết luận sai định dạng, đối chiếu với máy chủ: chữ trên trang có thể thiếu (trang vẽ dở) trong khi câu trả lời thật đã đủ, hoặc ChatGPT vẫn còn viết.
            kq_api = hoi_api()
            if kq_api == "xong":
                tl = str((api.get("tra_loi") or {}).get("text") or "")
                if done(tl):
                    return ket_qua(tl, "api")
                raise sai_dinh_dang(tl, qua_api=True)
            if kq_api == "dang":
                changed_at = moc_tien_trien = time.time()
                continue
            raise sai_dinh_dang(text)
    if hoi_api() == "xong":                                                    # hết giờ mà máy chủ có câu trả lời đúng: dùng (trang không hiện nó)
        tl = str((api.get("tra_loi") or {}).get("text") or "")
        if done(tl):
            return ket_qua(tl, "api")
    raise ChatGPTWebError(f"ChatGPT không phản hồi sau {int(timeout)} giây. {_chan_doan(s, api)} (Nếu trang đã có câu trả lời: bộ chọn của chatgpt.com "
                          "có thể đã đổi, chỉnh CHATGPT_MESSAGE_SELECTOR, các bộ chọn ngăn bằng dấu |.)")


# ---------------------------------------------------------------- API cho phần còn lại của app

def _cuoc_gan_nhat() -> str:
    """Link cuộc trò chuyện GẦN NHẤT của tài khoản (đầu danh sách ở thanh bên của chatgpt.com), "" nếu không thấy. Dùng khi việc văn bản chưa nhớ cuộc nào: quy ước của mọi AI chat là dùng lại
    đoạn chat gần nhất thay vì mở đoạn mới (người dùng nhắc lại 13/11/2026 khi ChatGPT để lại hàng loạt chat "Dịch sang tiếng Việt"). Mọi lỗi đều nuốt (trả ""): `_hoi_mot_lan` sẽ tự xử lý.
    Gọi khi đang giữ `_browser_lock`."""
    try:
        cdp, sid = _page()
        cdp.call("Page.navigate", {"url": URL_TRANG_CHU}, session=sid, timeout=PAGE_TIMEOUT)
        t0 = time.time()
        while time.time() - t0 < 12:
            href = str(chat_web._eval(cdp, sid, "(() => { const a = document.querySelector('a[href^=\"/c/\"]'); return a ? a.getAttribute('href') : ''; })()") or "")
            if href.startswith("/c/") and len(href) > 4:
                return "https://chatgpt.com" + href.split("?")[0].split("#")[0]
            time.sleep(1.0)
    except Exception:
        pass
    return ""


@theo_doi("chatgpt", "hỏi")
def ask(prompt: str, done, timeout: float = ASK_TIMEOUT, url: str = "") -> tuple[str, str]:
    """Hỏi ChatGPT. `url` rỗng: cuộc trò chuyện MỚI (tab Nội dung khi Page chưa có cuộc riêng). `url` là link cuộc: tiếp tục cuộc đó (giữ ngữ cảnh,
    không tạo cuộc mới; cuộc đó không còn thì mở cuộc mới). `url=CUOC_VAN_BAN` (mọi việc văn bản của AI dịch): tiếp tục cuộc dùng gần nhất và nhớ
    lại link; cuộc đó lỗi (không trả lời, sai định dạng, không gõ được...) thì quên nó để lần thử lại mở cuộc mới — chưa đăng nhập, bị xác minh, hết
    lượt hay trình duyệt hỏng không phải lỗi của cuộc nên giữ. Mọi prompt phải tự đủ bối cảnh vì cuộc dùng chung cho nhiều việc. Trả (chữ trả lời,
    link cuộc trò chuyện hoặc ""). `ChatGPTHetHanMuc` khi hết lượt (nghỉ HET_HAN_MUC_NGHI giây)."""
    global _het_han_muc_den, _loi_lien_tiep
    van_ban = url == CUOC_VAN_BAN
    with _login_lock:
        if _login["state"] == "waiting":
            raise ChatGPTWebError("Đang mở cửa sổ đăng nhập ChatGPT, hãy hoàn tất hoặc huỷ trước.")
    if _xac_minh.dang_cho():
        raise ChatGPTWebError(MSG_THU_THACH)                  # vừa gặp xác minh và chưa ai qua: báo ngay, không mở trang chờ ~25 giây (lỗi AI web #59)
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise ChatGPTWebError("ChatGPT đang bận với lượt khác, hãy thử lại sau.")
    try:
        if van_ban:
            url = cuoc_van_ban()          # đọc trong khoá: lượt ngay trước vừa ghi link là lượt này thấy
            if not url:
                url = _cuoc_gan_nhat()    # chưa nhớ cuộc nào: dùng cuộc gần nhất của tài khoản, không mở cuộc mới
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
        _loi_lien_tiep = 0
    except ChatGPTHetHanMuc as e:
        _het_han_muc_den = time.time() + HET_HAN_MUC_NGHI
        _set_last(False, str(e))
        raise
    except chat_web.WebChatError as e:
        if _session is not None:
            _session["used"] = time.time()
        if van_ban and str(e) not in (MSG_CHUA_DANG_NHAP, MSG_THU_THACH):
            # Quy ước "dùng lại chat gần nhất": một lần lỗi KHÔNG bỏ cuộc (trước đây mọi lỗi đều bỏ, nên lỗi đọc câu trả lời khiến mỗi lần thử đẻ ra một chat mới, bị coi là spam). Chỉ khi cuộc
            # này lỗi liên tiếp LOI_LIEN_TIEP_DOI_CUOC lần mới coi là hỏng thật và lần sau mở cuộc mới (cuộc đầy hoặc đã xoá có đường xử lý riêng).
            _loi_lien_tiep += 1
            if _loi_lien_tiep >= LOI_LIEN_TIEP_DOI_CUOC:
                quen_cuoc_van_ban()
                _loi_lien_tiep = 0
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


@theo_doi("chatgpt", "kiểm tra kết nối")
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
  // Phần tử có shadow root (mở) hoặc iframe/canvas thì luôn ghi, kể cả khi không có con trong DOM thường: câu trả lời vẽ ở đó thì `innerText` của khối là 0
  // (ĐÃ GẶP 15/11/2026). Ghi tên các thuộc tính data-* (không ghi giá trị trừ KEYS) để tìm móc mới khi giao diện đổi.
  const dac = (c) => !!c.shadowRoot || c.matches('iframe, canvas');
  const walk = (el, depth) => {
    if (out.length >= 160 || depth > 30) return;
    if (el.matches('form, nav, aside, header, footer, script, style, svg, button')) { out.push('  '.repeat(depth) + cls(el) + ' (bỏ qua)'); return; }
    // khối mã: chỉ ghi độ dài, không đi vào hàng trăm span tô màu cú pháp (đã ăn hết 160 dòng của sơ đồ 15/11/2026)
    if (el.matches('code, pre')) { out.push('  '.repeat(depth) + cls(el) + ' (khối mã):' + (el.innerText || '').length + '/tc' + (el.textContent || '').length); return; }
    const lab = KEYS.map(k => el.hasAttribute(k) ? k + (k === 'data-message-id' ? '' : '=' + String(el.getAttribute(k)).slice(0, 32)) : '').filter(Boolean).join(',');
    const dataTen = [...el.attributes].map(a => a.name).filter(n => n.startsWith('data-') && !KEYS.includes(n)).slice(0, 4).join(',');
    const kids = [...el.children].filter(c => c.children.length || (c.innerText || '').length || dac(c));
    if (kids.length === 1 && !lab && !dataTen && !dac(el)) { walk(kids[0], depth); return; }        // chuỗi phần tử một con không nhãn: gộp, không tốn dòng
    let them = '';
    if (el.shadowRoot) them += ' [shadow mở: ' + el.shadowRoot.children.length + ' con, chữ ' + (el.shadowRoot.textContent || '').length + ']';
    if (el.matches('iframe')) {
      let host = '', trong = -1;
      try { host = new URL(el.src || 'about:blank', location.href).host; } catch (e) {}
      try { trong = el.contentDocument ? (el.contentDocument.body ? el.contentDocument.body.innerText.length : 0) : -1; } catch (e) { trong = -1; }
      them += ' [iframe host=' + (host || '(trống)') + (el.hasAttribute('srcdoc') ? ' srcdoc' : '') + ', đọc được chữ=' + (trong < 0 ? 'không (khác nguồn)' : trong) + ']';
    }
    out.push('  '.repeat(depth) + cls(el) + '{' + lab + (dataTen ? (lab ? ',' : '') + dataTen : '') + '}:' + (el.innerText || '').length + '/tc' + (el.textContent || '').length + them);
    for (const c of kids) walk(c, depth + 1);
    if (el.shadowRoot) for (const c of [...el.shadowRoot.children]) walk(c, depth + 1);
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
    da_dong_cua_so = False            # lỗi sau khi người dùng đã đóng cửa sổ là lỗi KIỂM TRA phiên, không phải lỗi mở cửa sổ
    try:
        _close_session()
        proc = chat_web._launch_plain(URL_TRANG_CHU, profile=PROFILE_DIR)
        _set_login("waiting", "Hãy ĐĂNG NHẬP ChatGPT trong cửa sổ vừa mở (nên dùng tài khoản phụ; chưa đăng nhập thì ChatGPT vẫn cho chat ẩn danh nhưng AutoReup không nhận). "
                              "Trang đòi xác minh \"bạn là con người\" thì tick ô đó. Xong thì ĐÓNG cửa sổ đó để hoàn tất.")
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
            _xac_minh.gap()
            _set_login("failed", "Bạn đã đăng nhập ở cửa sổ riêng, nhưng khi AutoReup mở lại để kiểm tra thì " + MSG_THU_THACH)
            return
        if not st.get("input") or _can_dang_nhap(st):
            _set_login("failed", "Chưa thấy phiên đăng nhập ChatGPT (còn nút Đăng nhập hoặc chưa thấy ô chat): có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại.")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _xac_minh.xong(dang_nhap_lai=True)
        _set_last(True)               # trang đã vào được: bỏ "Lần dùng gần nhất lỗi" cũ (thường chính là lỗi xác minh vừa qua, lỗi AI web #59)
        _set_login("done", "Đã đăng nhập ChatGPT. Bấm Kiểm tra rồi bật Dùng làm dự phòng.")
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
        raise HTTPException(409, "ChatGPT đang viết nội dung, hãy thử lại sau ít giây.")
    _login_cancel.clear()
    with _login_lock:
        _login.update(state="waiting", message="Đang mở cửa sổ đăng nhập...", started_at=time.time())
    threading.Thread(target=_login_run, daemon=True).start()
    return status()


def login_cancel() -> dict:
    _login_cancel.set()
    return status()
