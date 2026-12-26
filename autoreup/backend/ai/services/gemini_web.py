"""Tạo ảnh bìa tiếng Việt bằng trang web Gemini (gemini.google.com/app) qua một cửa sổ Edge/Chrome THẬT, không cần API key.

Cùng cách làm với `webchat.py` (DeepSeek): hồ sơ trình duyệt riêng `data/login/gemini-web/` (không đụng hồ sơ Edge/Chrome
của người dùng, không commit), người dùng đăng nhập MỘT lần bằng cửa sổ thường không có cổng gỡ lỗi (Google từ chối đăng
nhập khi `navigator.webdriver` = true; nên dùng TÀI KHOẢN PHỤ), rồi app mở lại bằng cửa sổ đặt ngoài màn hình để làm việc.
Token/cookie nằm trong hồ sơ, không bao giờ ra khỏi nó: ta chỉ hỏi trang "đã đăng nhập chưa" (đúng/sai).

Một lượt tạo ảnh: mở cuộc trò chuyện mới → dán ảnh bìa gốc vào ô chat (sự kiện paste, không cần chọn file) → gõ yêu cầu
thay chữ Trung bằng tiếng Việt → gửi → chờ ảnh Gemini tạo ra → tải ảnh gốc độ phân giải đầy đủ (đuôi `=s0` của URL ảnh,
mở URL ảnh trong tab riêng rồi đọc bằng fetch cùng nguồn, vì `fetch`/canvas trong trang Gemini bị chặn) → lưu JPEG.

Gemini có lúc mới trả "Creating your image" rồi treo, hoặc ra ảnh muộn hơn thời gian app chờ. Khi Gemini đã nhận ảnh mà
lượt lỗi, địa chỉ cuộc trò chuyện (`/app/<mã>`) được nhớ trong `data/geminiweb.json` (`pending`, theo mã mục Kho, giữ
PENDING_TTL); `check_result` mở lại đúng cuộc trò chuyện đó và lấy ảnh nếu đã có. Lượt đang treo của cùng mục được báo thôi
chờ (`_stop_for`) để nhường cửa sổ.

Không có đường lui trong module này: lỗi thì ném GeminiWebError (thông báo tiếng Việt, không chứa nội dung trả lời dài);
nơi gọi (`anh_bia_viet.viet_hoa_muc`) quyết định báo lỗi. Giao diện thay đổi thì chỉnh bằng biến môi trường
GEMINI_INPUT_SELECTOR (ô nhập) và GEMINI_IMAGE_SELECTOR (ảnh trong câu trả lời); WEBCHAT_SHOW=1 để hiện cửa sổ.
Đã đo (14/10/2026, tài khoản người dùng): ô nhập `rich-textarea .ql-editor`; ảnh tạo ra là
`model-response generated-image img.image` (1024 px), đổi hậu tố `=s1024-rj` thành `=s0` ra bản đầy đủ (1365x768);
đã đăng nhập thì có liên kết `a[href*="SignOutOptions"]`.
"""

import atexit
import base64
import io
import json
import os
import re
import threading
import time
from pathlib import Path

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services.canh_phien_ranh import canh_phien_ranh
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
from backend.ai.services import chat_web
from backend.database.luu_tru import doc_json, ghi_json
from backend.ai.services.loi_ai_web import theo_doi

LABEL = "Gemini"
URL = "https://gemini.google.com/app"
CONFIG_FILE = THU_MUC_DU_LIEU / "geminiweb.json"
PROFILE = chat_web.PROFILE_ROOT / "gemini-web"
SHOW = chat_web.SHOW
INPUT_SELECTOR = os.environ.get("GEMINI_INPUT_SELECTOR") or "rich-textarea .ql-editor"
IMAGE_SELECTOR = os.environ.get("GEMINI_IMAGE_SELECTOR") or "generated-image img.image"

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45         # giây chờ ô chat xuất hiện
WARMUP = 5                 # giây chờ trang gắn xong trình xử lý trước khi dán ảnh
PASTE_TRIES = 3            # số lần dán nếu chưa thấy ảnh đính kèm
PASTE_WAIT = 8             # giây chờ ảnh đính kèm hiện sau mỗi lần dán
UPLOAD_TIMEOUT = 40        # giây chờ ảnh dán lên xong
GENERATE_TIMEOUT = 240     # giây chờ Gemini tạo ảnh
QUEUE_TIMEOUT = 900        # giây chờ tới lượt (mỗi lúc một cửa sổ)
POLL = 1.0
SETTLE = 2.0               # giây ảnh đã hiện và đứng yên mới coi là xong
HISTORY_STABLE_READS = 4   # số lần đọc liên tiếp giống nhau (cách 0,5 giây) mới coi lịch sử cuộc trò chuyện đã tải xong, trước khi chốt mốc số lượt
HISTORY_MAX_READS = 24     # tối đa số lần đọc để chờ lịch sử ổn định (≈ 12 giây); hết thì dùng lần đọc cuối
HET_HAN_MUC_NGHI = 1200    # giây Gemini nghỉ (không mở trang, báo lỗi ngay) sau khi báo hết hạn mức tạo ảnh; hạn mức đặt lại lúc nào Gemini không nói
HET_HAN_MUC_MAU = ("limit resets", "reached your limit", "reached the limit", "daily limit", "hết hạn mức", "đã đạt giới hạn", "đạt đến giới hạn", "giới hạn tạo hình ảnh")
_nghi = {"den": 0.0}      # đến lúc này (time.time()) Gemini còn nghỉ vì hết hạn mức
TEXT_ONLY_AFTER = 25       # giây câu trả lời chỉ có chữ, đứng yên: Gemini từ chối/hỏi lại thay vì tạo ảnh (không tính chữ chờ, xem CHO_TAO_ANH)
# Lời TỪ CHỐI rõ ràng của Gemini (chính sách nội dung, không phải hỏi lại hay chữ chờ). Lỗi AI web #57 (20/11/2026): "Sorry, I can't generate unsafe images." với ảnh bìa của một video;
# Meta AI dự phòng vẫn tạo được ảnh. Từ chối thì báo ngay (`GeminiTuChoi`): KHÔNG mở cuộc mới hỏi lại (tốn thêm một lượt tạo ảnh và ~1 phút, thường bị từ chối lại), không nhắc
# "bấm Kiểm tra kết quả" (sẽ không có ảnh nào ra sau đó). Lỗi AI web #117 (04/12/2026, ảnh bìa từ khung hình người dùng chọn): câu từ chối chung chung của Gemini
# “I'm having a hard time fulfilling your request. Can I help you with something else instead?” từng bị báo là "trả lời bằng chữ ... bấm Kiểm tra kết quả".
TU_CHOI_MAU = ("can't generate", "cannot generate", "can not generate", "unable to generate", "not able to generate", "can't create", "cannot create", "unable to create",
               "not able to create", "can't edit", "cannot edit", "unable to edit", "not able to edit", "can't help with", "unsafe image", "against my policies",
               "hard time fulfilling", "không thể tạo", "không thể chỉnh sửa", "không thể giúp", "không tạo được hình ảnh này")
TU_CHOI_SAU = 8            # giây chữ từ chối đứng yên (không ảnh) mới kết luận: Gemini có khi nói "không tạo được đúng như vậy, nhưng..." rồi vẫn ra ảnh
CHO_TAO_ANH = ("creating your image", "đang tạo hình ảnh", "đang tạo ảnh")   # chữ Gemini hiện TRƯỚC khi ảnh ra, không phải từ chối: cứ chờ tới GENERATE_TIMEOUT
# Câu Gemini tự báo lỗi của máy chủ thay vì tạo ảnh. Lỗi AI web #99 (26/11/2026): “I seem to be encountering an error. Can I try something else for you?” ở cả cuộc mới, bị báo
# là "trả lời bằng chữ" kèm lời khuyên "bấm Kiểm tra kết quả" (sai: sẽ không có ảnh). Nay báo `GeminiLoiMayChu` ngay khi chữ đứng yên `TU_CHOI_SAU` giây, không nhớ chờ lấy kết quả;
# cuộc cũ thì vẫn thử lại một lần ở cuộc mới như mọi lỗi. Chỉ xét câu ngắn (`LOI_MAY_CHU_DAI_TOI_DA`). Lỗi AI web #115 (02/12 và 04/12/2026): biến thể quá khứ
# “I encountered an error doing what you asked. Could you try again?” không khớp "encountering an error" nên vẫn bị báo kèm "bấm Kiểm tra kết quả".
LOI_MAY_CHU_MAU = ("encountering an error", "encountered an error", "something went wrong", "an error occurred", "đã xảy ra lỗi", "đã có lỗi xảy ra",
                   "đã xảy ra sự cố")
LOI_MAY_CHU_DAI_TOI_DA = 200
RESEND_AFTER = 6           # giây sau khi gõ Enter mà chưa thấy tin gửi đi thì bấm nút Gửi
CHECK_WAIT = 25            # giây chờ câu trả lời của cuộc trò chuyện cũ hiện đủ khi kiểm tra kết quả
CHECK_TEXT_SETTLE = 6      # giây câu trả lời chỉ có chữ, đứng yên: coi như Gemini chưa ra ảnh
CHECK_QUEUE = 60           # giây chờ lượt đang chạy nhường cửa sổ cho lần kiểm tra
PENDING_TTL = 24 * 3600    # giây nhớ cuộc trò chuyện chưa lấy được ảnh
PENDING_MAX = 20           # số cuộc trò chuyện nhớ tối đa
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0
SEND_MAX_SIDE = 1600       # thu nhỏ ảnh gốc trước khi dán (nhẹ hơn, Gemini không cần hơn)

PROMPT = (
    "Edit this image. Replace every piece of Chinese text on the cover with a natural, catchy Vietnamese translation "
    "(keep numbers and product brand names), keeping the same position, size, font style, colors and outline so it "
    "looks like the original design. Also REMOVE every logo, watermark, channel name, username and platform name or "
    "icon from the image (for example the Bilibili logo, the \"bilibili\" text, its little TV mascot, Douyin or TikTok "
    "marks), and fill those areas naturally with the surrounding background so no trace is left. Keep everything else "
    "exactly the same: the people, the food, the background, the layout and the aspect ratio. Do not add any new text, "
    "logo or watermark. Reply with only the edited image."
)

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_session: dict | None = None
_reaper_started = False
_stop_for = {"key": None}     # mục đang được kiểm tra kết quả: lượt tạo ảnh của mục đó thôi chờ để nhường cửa sổ


class GeminiWebError(RuntimeError):
    """Lỗi tạo ảnh bằng Gemini web; thông báo là tiếng Việt, không chứa dữ liệu đăng nhập."""


class GeminiTuChoi(GeminiWebError):
    """Gemini từ chối tạo ảnh vì chính sách nội dung ("I can't generate unsafe images"). Không phải lỗi giao diện: bảng lỗi AI web không ghi (tên lớp có "tuchoi"),
    không thử lại ở cuộc mới; bên gọi chuyển sang Meta AI như mọi lỗi Gemini."""


class GeminiLoiMayChu(GeminiWebError):
    """Gemini tự báo lỗi thay vì tạo ảnh (“I seem to be encountering an error...”, lỗi AI web #99). Không có ảnh nào ra sau đó nên không nhớ để "Kiểm tra kết quả";
    thông báo có "lỗi phía máy chủ" nên bảng lỗi AI web không ghi. Bên gọi chuyển sang Meta AI như mọi lỗi Gemini."""


class GeminiHetHanMuc(GeminiWebError):
    """Gemini báo hết hạn mức tạo ảnh của tài khoản (đã gặp 04/11/2026: "I can create more images as soon as your limit resets"). Khác lỗi thường ở chỗ chắc chắn các lượt
    kế tiếp cũng hỏng cho tới khi hạn mức đặt lại, nên bên gọi chuyển ngay sang cách khác (Meta AI) và Gemini nghỉ `HET_HAN_MUC_NGHI` giây."""


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Gemini web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    ghi_json(CONFIG_FILE, cfg, "cấu hình Gemini web")


def enabled() -> bool:
    return _read_config().get("enabled") is True


def set_enabled(on: bool) -> dict:
    if on and not _read_config().get("logged_in_at"):
        raise HTTPException(409, f"Chưa đăng nhập {LABEL}: hãy bấm Đăng nhập trước.")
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
        "last_session_url": str(cfg.get("last_session_url") or ""),
    }


def get_last_session_url() -> str:
    return str(_read_config().get("last_session_url") or "")


def set_last_session_url(url: str) -> None:
    _update_config(last_session_url=str(url or ""))


def clear_last_session_url() -> None:
    _update_config(last_session_url="")


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# ---------------------------------------------------------------- cuộc trò chuyện chưa lấy được ảnh

# Gemini có lúc mới trả "Creating your image" rồi treo hoặc ra ảnh muộn hơn thời gian app chờ. Địa chỉ cuộc trò chuyện
# được nhớ trong cấu hình (theo mã mục, không có đường dẫn) để nút Kiểm tra kết quả mở lại đúng chỗ đó lấy ảnh.
_CONV_PATH = re.compile(r"^(/u/\d+)?/app/[0-9A-Za-z_-]{6,}$")


def _conv_url(st: dict) -> str:
    path = str(st.get("path") or "")
    if st.get("host") == "gemini.google.com" and _CONV_PATH.match(path):
        return "https://gemini.google.com" + path
    return ""


def _pending_all() -> dict:
    d = _read_config().get("pending")
    return d if isinstance(d, dict) else {}


def _fresh(v) -> bool:
    try:
        return isinstance(v, dict) and bool(v.get("url")) and time.time() - float(v.get("at") or 0) < PENDING_TTL
    except (TypeError, ValueError):
        return False


def pending_of(key: str | None) -> dict | None:
    v = _pending_all().get(key) if key else None
    return v if _fresh(v) else None


def has_pending(key: str | None) -> bool:
    return pending_of(key) is not None


def _remember(key: str | None, url: str) -> bool:
    """Nhớ cuộc trò chuyện của lượt vừa lỗi. Không ghi được thì thôi (không che lỗi gốc)."""
    if not key or not url:
        return False
    try:
        keep = {k: v for k, v in _pending_all().items() if _fresh(v)}
        keep[key] = {"url": url, "at": time.time()}
        for k in sorted(keep, key=lambda k: keep[k]["at"])[:-PENDING_MAX]:
            keep.pop(k)
        _update_config(pending=keep)
        return True
    except Exception:
        return False


def _forget(key: str | None) -> None:
    if not key or key not in _pending_all():
        return
    try:
        _update_config(pending={k: v for k, v in _pending_all().items() if k != key and _fresh(v)})
    except Exception:
        pass


# ---------------------------------------------------------------- điều khiển trang

# Trạng thái trang: có ô chat, đã đăng nhập, số ảnh đính kèm, đang tải lên, số tin người dùng/trợ lý, ảnh và chữ của
# câu trả lời cuối. Không đọc cookie/localStorage.
_STATE_SCRIPT = """(() => {
  const ed = document.querySelector(__INPUT__);
  const resp = document.querySelectorAll('model-response');
  const last = resp.length ? resp[resp.length - 1] : null;
  const imgs = last ? [...last.querySelectorAll(__IMAGE__)]
    .filter((i) => i.complete && i.naturalWidth > 200).map((i) => ({src: i.src, w: i.naturalWidth, h: i.naturalHeight})) : [];
  const body = last ? (last.querySelector('message-content') || last) : null;
  return JSON.stringify({
    input: !!ed, path: location.pathname, host: location.host,
    signed_in: !!document.querySelector('a[href*="SignOutOptions"]'),
    attached: document.querySelectorAll('uploader-file-preview').length,
    uploading: !!document.querySelector('uploader-file-preview [role="progressbar"], uploader-file-preview mat-progress-spinner'),
    typed: ed ? (ed.innerText || '').trim().length : 0,
    users: document.querySelectorAll('user-query').length, replies: resp.length,
    imgs: imgs, text: body ? (body.innerText || '').slice(0, 400) : ''
  });
})()"""

_FOCUS_SCRIPT = """(() => {
  const el = document.querySelector(__INPUT__);
  if (!el) return false;
  el.focus();
  return document.activeElement === el || el.contains(document.activeElement);
})()"""

_PASTE_SCRIPT = """(() => {
  const ed = document.querySelector(__INPUT__);
  if (!ed) return false;
  const bin = atob(__DATA__);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const dt = new DataTransfer();
  dt.items.add(new File([bytes], 'cover.jpg', {type: 'image/jpeg'}));
  ed.focus();
  ed.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
  return true;
})()"""

_SEND_SCRIPT = """(() => {
  const b = [...document.querySelectorAll('button')].find((x) =>
    /send-button/i.test(x.className.toString()) || /^(gửi tin nhắn|send message|gửi|send)$/i.test((x.getAttribute('aria-label') || '').trim()));
  if (!b || b.disabled) return false;
  b.click();
  return true;
})()"""

_LAST_IMG = """(() => {
  const all = document.querySelectorAll('model-response');
  const last = all.length ? all[all.length - 1] : null;
  return last && last.querySelector(__IMAGE__);
})()"""

_SCROLL_SCRIPT = ("(() => { const img = " + _LAST_IMG + "; if (!img) return false; "
                  "img.scrollIntoView({block: 'center', inline: 'center'}); return true; })()")

_RECT_SCRIPT = ("(() => { const img = " + _LAST_IMG + "; if (!img) return null; const r = img.getBoundingClientRect(); "
                "return JSON.stringify({x: r.x, y: r.y, width: r.width, height: r.height, "
                "vw: window.innerWidth, vh: window.innerHeight}); })()")


def _js(template: str, **values) -> str:
    out = template.replace("__INPUT__", json.dumps(INPUT_SELECTOR)).replace("__IMAGE__", json.dumps(IMAGE_SELECTOR))
    for k, v in values.items():
        out = out.replace(f"__{k.upper()}__", json.dumps(v))
    return out


def _state(cdp, sid) -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js(_STATE_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _close_session() -> None:
    """Đóng cửa sổ đang giữ (nếu có). Gọi khi đang giữ _browser_lock, hoặc lúc thoát tiến trình."""
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def _page():
    """(DevTools, sessionId) của tab làm việc; mở cửa sổ nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and (_session["proc"].poll() is not None or not chat_web._alive(_session)):
        _close_session()        # cửa sổ đã đóng, hoặc còn cửa sổ mà kết nối DevTools đã đứt: mở lại thay vì chờ lệnh hết hạn
    if _session is None:
        # cửa sổ rộng để Gemini dùng bố cục máy tính (cửa sổ hẹp ra bố cục điện thoại)
        proc, cdp = chat_web._launch(size="1280,900", offscreen=True, profile=PROFILE)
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


_FIND_LATEST_CONV_SCRIPT = """(() => {
  const links = [...document.querySelectorAll('a[href*="/app/"]')].map(a => a.href).filter(h => /\/app\/[0-9A-Za-z_-]{6,}$/.test(h));
  return links.length ? links[0] : '';
})()"""


def _open_chat(cdp, sid, url: str | None = None, force_new: bool = False) -> dict:
    """Mở cuộc trò chuyện cũ gần nhất (hoặc cuộc trò chuyện mới nếu `force_new` hoặc chưa có cuộc trò chuyện cũ),
    chờ ô chat; ném lỗi nếu chưa đăng nhập hoặc không thấy ô chat."""
    if force_new:
        target_url = URL
    else:
        target_url = url or get_last_session_url()
        if not target_url:
            cdp.call("Page.navigate", {"url": URL}, session=sid, timeout=PAGE_TIMEOUT)
            deadline = time.time() + 10
            first_conv = ""
            while time.time() < deadline:
                first_conv = str(chat_web._eval(cdp, sid, _FIND_LATEST_CONV_SCRIPT) or "")
                if first_conv:
                    break
                time.sleep(0.5)
            if first_conv:
                target_url = first_conv
                set_last_session_url(target_url)
            else:
                target_url = URL

    cdp.call("Page.navigate", {"url": target_url}, session=sid, timeout=PAGE_TIMEOUT)
    deadline, st = time.time() + READY_TIMEOUT, {}
    while time.time() < deadline:
        st = _state(cdp, sid)
        if "accounts.google.com" in str(st.get("host") or ""):
            raise GeminiWebError(f"Chưa đăng nhập {LABEL} hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.")
        if st.get("input"):
            if st.get("signed_in") or time.time() > deadline - READY_TIMEOUT + 6:
                break
        time.sleep(0.5)
    else:
        raise GeminiWebError(
            f"Không thấy ô chat của {LABEL}: giao diện trang có thể đã đổi (chỉnh GEMINI_INPUT_SELECTOR) hoặc trang "
            "đang đòi xác minh (đặt WEBCHAT_SHOW=1 rồi khởi động lại để hiện cửa sổ và xem)."
        )
    if not st.get("signed_in"):
        raise GeminiWebError(f"Chưa đăng nhập {LABEL} hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.")
    return st


# ---------------------------------------------------------------- ảnh

def _prepare_image(src: Path) -> str:
    """Ảnh bìa gốc -> JPEG (tối đa SEND_MAX_SIDE) -> base64."""
    from PIL import Image
    try:
        im = Image.open(src)
        im.load()
    except Exception:
        raise GeminiWebError("Không đọc được ảnh bìa gốc.") from None
    im = im.convert("RGB")
    im.thumbnail((SEND_MAX_SIDE, SEND_MAX_SIDE))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode("ascii")


_load_note = {"why": ""}      # lý do lần load_resource gần nhất thất bại (chỉ mã/loại lỗi, để chẩn đoán)

# Chạy trong tab đang mở đúng URL ảnh: tài liệu ảnh cùng nguồn nên fetch không bị CORS/CSP chặn
_IMAGE_TAB_SCRIPT = """(async () => {
  if (document.readyState !== 'complete' || !/^(https?|blob):/.test(location.href)) return null;
  const r = await fetch(location.href, {credentials: 'include'});
  if (!r.ok) return 'HTTP ' + r.status;
  const b = await r.blob();
  return await new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(b); });
})()"""


# URL `blob:` của chính trang Gemini thì đọc thẳng trong trang (cùng nguồn, không bị CORS)
_PAGE_FETCH_SCRIPT = """(async () => {
  const r = await fetch(__URL__);
  if (!r.ok) return 'HTTP ' + r.status;
  const b = await r.blob();
  return await new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(b); });
})()"""


def _read_in_page(cdp, sid, url: str) -> bytes | None:
    try:
        r = cdp.call("Runtime.evaluate", {"expression": _PAGE_FETCH_SCRIPT.replace("__URL__", json.dumps(url)),
                                          "awaitPromise": True, "returnByValue": True}, session=sid, timeout=60)
        val = (r.get("result") or {}).get("value")
        if isinstance(val, str) and val.startswith("data:"):
            return base64.b64decode(val.split(",", 1)[1])
        _load_note["why"] = str(val or (r.get("exceptionDetails") or {}).get("text") or "không đọc được")[:60]
    except Exception as e:
        _load_note["why"] = f"{type(e).__name__}: {str(e)[:80]}"
    return None


def load_resource(cdp, sid, url: str) -> bytes | None:
    """Tải một URL ảnh bằng chính trình duyệt (kèm cookie đăng nhập). URL blob: của trang thì đọc ngay trong trang; URL
    http(s) thì mở trong một tab riêng rồi đọc ảnh ngay trong tab đó. Không dùng được `fetch`/canvas trong trang Gemini
    với ảnh lh3.googleusercontent.com (CORS, ảnh bị "tainted") và cũng không dùng được `Network.loadNetworkResource`
    (bị CSP của trang chặn: "CSP violation", đã đo 14/10/2026). None nếu không được."""
    if url.startswith("blob:"):
        data = _read_in_page(cdp, sid, url)
        if data:
            return data
    target = None
    try:
        target = cdp.call("Target.createTarget", {"url": url})["targetId"]
        tsid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        deadline = time.time() + 40
        while time.time() < deadline:
            r = cdp.call("Runtime.evaluate", {"expression": _IMAGE_TAB_SCRIPT, "awaitPromise": True,
                                              "returnByValue": True}, session=tsid, timeout=60)
            val = (r.get("result") or {}).get("value")
            if isinstance(val, str) and val.startswith("data:"):
                return base64.b64decode(val.split(",", 1)[1])
            if isinstance(val, str):
                _load_note["why"] = val[:60]
                return None
            time.sleep(0.5)
        try:   # chỉ ghi nơi/loại/trạng thái tài liệu (không ghi URL: có mã truy cập)
            info = cdp.call("Runtime.evaluate", {
                "expression": "location.protocol + '//' + location.host + ' ' + document.contentType + ' ' + document.readyState",
                "returnByValue": True}, session=tsid, timeout=10)
            _load_note["why"] = "hết thời gian chờ tab ảnh: " + str((info.get("result") or {}).get("value"))[:100]
        except Exception:
            _load_note["why"] = "hết thời gian chờ tab ảnh"
        return None
    except Exception as e:
        _load_note["why"] = f"{type(e).__name__}: {str(e)[:80]}"
        return None
    finally:
        if target:
            try:
                cdp.call("Target.closeTarget", {"targetId": target}, timeout=10)
            except Exception:
                pass


_CANVAS_SCRIPT = ("(() => { const img = " + _LAST_IMG + "; if (!img || !img.naturalWidth) return null; "
                  "const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; "
                  "c.getContext('2d').drawImage(img, 0, 0); return c.toDataURL('image/png'); })()")


def _canvas_image(cdp, sid) -> bytes | None:
    """Ảnh blob: là cùng nguồn với trang nên canvas không bị chặn: lấy đúng điểm ảnh đã giải mã của thẻ <img>."""
    try:
        val = chat_web._eval(cdp, sid, _js(_CANVAS_SCRIPT), timeout=60)
        if isinstance(val, str) and val.startswith("data:"):
            return base64.b64decode(val.split(",", 1)[1])
    except Exception as e:
        _load_note["why"] = f"canvas: {type(e).__name__}: {str(e)[:60]}"
    return None


def _screenshot_image(cdp, sid) -> bytes | None:
    """Phương án cuối: chụp đúng khung ảnh trên trang (độ phân giải theo khung hiển thị). Cuộn ảnh vào giữa khung nhìn
    trước (câu trả lời nằm trong vùng cuộn riêng của Gemini, ngoài khung nhìn thì ảnh chụp ra trang trống), rồi chụp theo
    toạ độ khung nhìn; không thấy ảnh hoặc ảnh bị cắt khỏi khung nhìn thì trả None thay vì chụp bừa."""
    try:
        chat_web._eval(cdp, sid, _js(_SCROLL_SCRIPT))
        time.sleep(0.8)
        raw = chat_web._eval(cdp, sid, _js(_RECT_SCRIPT))
        rect = json.loads(raw) if raw else None
        if not rect or rect["width"] < 100 or rect["height"] < 60:
            return None
        if rect["x"] < 0 or rect["y"] < 0 or rect["x"] + rect["width"] > rect["vw"] + 1 or rect["y"] + rect["height"] > rect["vh"] + 1:
            return None
        shot = cdp.call("Page.captureScreenshot", {
            "format": "png", "captureBeyondViewport": False,
            "clip": {"x": rect["x"], "y": rect["y"], "width": rect["width"], "height": rect["height"], "scale": 1},
        }, session=sid, timeout=30)
        return base64.b64decode(shot.get("data") or "")
    except Exception:
        return None


def _fetch_result(cdp, sid, src: str) -> bytes:
    base = re.sub(r"=[A-Za-z0-9\-]+$", "", src)
    # lh3.googleusercontent.com: =s0 là bản gốc đủ độ phân giải, src là bản xem trước 1024 px; blob: thì chỉ có src
    if src.startswith("blob:"):
        data = _canvas_image(cdp, sid)
        if data and len(data) > 5000:
            return data
    for url in ((src,) if src.startswith("blob:") else (base + "=s0", src)):
        data = load_resource(cdp, sid, url)
        if data and len(data) > 5000:
            return data
    data = _screenshot_image(cdp, sid)
    if data:
        return data
    why = f" ({_load_note['why']})" if _load_note["why"] else ""
    raise GeminiWebError(f"{LABEL} đã tạo ảnh nhưng app không tải được ảnh về{why}. Hãy thử lại.")


def _save_jpeg(data: bytes, dst: Path) -> None:
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        raise GeminiWebError(f"Dữ liệu ảnh {LABEL} trả về không đọc được.") from None
    im = im.convert("RGB")
    try:                                                       # gỡ logo ngôi sao Gemini ở góc phải dưới (17/11/2026, xem xoa_logo_gemini): MỌI ảnh Gemini đi qua đây
        from backend.ai.services import xoa_logo_gemini
        im, _ = xoa_logo_gemini.xoa(im)
    except Exception:
        pass                                                   # gỡ hỏng thì lưu nguyên ảnh, không làm hỏng việc tạo ảnh
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "JPEG", quality=92)


# ---------------------------------------------------------------- một lượt tạo ảnh

def _het_han_muc(text: str) -> bool:
    """Câu trả lời chỉ có chữ là lời báo hết hạn mức tạo ảnh (không phải từ chối nội dung hay chữ chờ)."""
    gon = " ".join(str(text or "").lower().split())
    return bool(gon) and any(mau in gon for mau in HET_HAN_MUC_MAU)


def con_nghi() -> float:
    """Số giây Gemini còn nghỉ vì hết hạn mức (0 nếu đã hết nghỉ)."""
    return max(0.0, _nghi["den"] - time.time())


def _tu_choi(text: str) -> bool:
    """Câu trả lời chỉ có chữ là lời từ chối vì chính sách (không phải hết hạn mức, không phải chữ chờ "Creating your image")."""
    gon = " ".join(str(text or "").lower().replace("’", "'").split())
    return bool(gon) and not _het_han_muc(gon) and not _dang_tao_anh(gon) and any(mau in gon for mau in TU_CHOI_MAU)


def _loi_may_chu(text: str) -> bool:
    """Câu trả lời chỉ có chữ là câu Gemini tự báo lỗi của máy chủ (không phải hết hạn mức, không phải từ chối vì chính sách)."""
    gon = " ".join(str(text or "").lower().replace("’", "'").split())
    return 0 < len(gon) <= LOI_MAY_CHU_DAI_TOI_DA and not _het_han_muc(gon) and not _tu_choi(gon) and any(mau in gon for mau in LOI_MAY_CHU_MAU)


def _dang_tao_anh(text: str) -> bool:
    """Câu trả lời chỉ là chữ chờ của Gemini (“Creating your image”) chứ không phải lời từ chối hay câu hỏi lại: ảnh còn đang được tạo.
    Đã gặp khi chạy thật (29/10/2026): coi chữ này là từ chối thì bỏ cuộc sau 25 giây trong khi ảnh ra ngay sau đó (lấy lại được bằng `check_result`).
    Chỉ nhận câu ngắn: lời từ chối dài có nhắc cụm này vẫn là từ chối."""
    gon = " ".join(text.lower().split())
    return 0 < len(gon) <= 80 and any(mau in gon for mau in CHO_TAO_ANH)


def _chot_so_luot(cdp, sid) -> tuple:
    """(số tin của người dùng, số câu trả lời, src ảnh cuối) của cuộc trò chuyện SAU KHI lịch sử đã tải xong: đọc lặp tới khi `HISTORY_STABLE_READS` lần liên tiếp giống nhau
    (tối đa `HISTORY_MAX_READS` lần). Phải gọi NGAY TRƯỚC khi gửi tin: lỗi đã gặp khi chạy thật (04/11/2026, nhật ký cho thấy `users_before = replies_before = 0` ở MỌI lần
    chạy) là chụp số này ngay sau khi mở cuộc trò chuyện cũ, lúc lịch sử chưa tải, nên hai điều kiện "tin đã gửi" và "có câu trả lời mới" đúng ngay lập tức và ảnh của
    lượt TRƯỚC (trả lời cuối trang, chưa có câu trả lời mới) bị lưu làm kết quả sau 3 giây; ảnh nhận về là ảnh của một lượt cũ, không liên quan tới ảnh đã gửi."""
    cuoi, giong = (0, 0, ""), 0
    for _ in range(HISTORY_MAX_READS):
        st = _state(cdp, sid) or {}
        imgs = st.get("imgs") or []
        hien_tai = (int(st.get("users") or 0), int(st.get("replies") or 0), imgs[-1]["src"] if imgs else "")
        giong = giong + 1 if hien_tai == cuoi else 1
        cuoi = hien_tai
        if giong >= HISTORY_STABLE_READS:
            break
        time.sleep(0.5)
    return cuoi


def _generate_locked(src: Path | None, dst: Path, prompt: str, key: str | None = None, force_new: bool = False, url: str | None = None, rieng: bool = False) -> str:
    """`url`: tiếp tục đúng cuộc trò chuyện này (nhóm chat riêng của Page). `rieng`: lượt của tab Nội dung, KHÔNG đọc và KHÔNG ghi cuộc trò chuyện gần nhất dùng chung
    của phần Kho. Trả link cuộc trò chuyện của lượt vừa tạo ("" nếu không đọc được)."""
    cdp, sid = _page()
    target = url if (url and not force_new) else (URL if force_new else (get_last_session_url() or None))
    is_reusing = bool(not force_new and target and target != URL)
    conv = ""                                    # lỗi AI web #71: lỗi xảy ra TRƯỚC khi gửi tin (mở trang, dán ảnh) cũng đi qua nhánh except đọc biến này, chưa gán thì UnboundLocalError che mất lỗi thật

    try:
        _open_chat(cdp, sid, url=target, force_new=force_new)

        if src is not None:
            # Ô chat hiện trước khi trang gắn xong trình xử lý dán: chờ khởi động rồi dán
            data = _prepare_image(src)
            time.sleep(WARMUP)
            st = {}
            for attempt in range(PASTE_TRIES):
                if chat_web._eval(cdp, sid, _js(_PASTE_SCRIPT, data=data)) is not True:
                    raise GeminiWebError(f"Không dán được ảnh vào ô chat của {LABEL}.")
                seen = time.time() + PASTE_WAIT
                while time.time() < seen:
                    st = _state(cdp, sid)
                    if int(st.get("attached") or 0) >= 1:
                        break
                    time.sleep(0.5)
                if int(st.get("attached") or 0) >= 1:
                    break
            else:
                raise GeminiWebError(f"{LABEL} không nhận ảnh bìa (có thể giao diện đã đổi hoặc ảnh quá lớn).")
            deadline = time.time() + UPLOAD_TIMEOUT
            while time.time() < deadline:
                st = _state(cdp, sid)
                if int(st.get("attached") or 0) >= 1 and not st.get("uploading"):
                    break
                time.sleep(0.5)
            else:
                raise GeminiWebError(f"{LABEL} không tải xong ảnh bìa lên (quá {UPLOAD_TIMEOUT} giây).")
        else:
            time.sleep(WARMUP)                   # tạo ảnh từ chữ: không có ảnh để dán, chỉ chờ trang gắn xong trình xử lý
        time.sleep(1.0)                          # cho nút Gửi bật sau khi ảnh tải xong
        users_before, replies_before, prev_src = _chot_so_luot(cdp, sid)     # lúc này lịch sử đã tải xong: mốc để nhận ra câu trả lời của tin MỚI

        if chat_web._eval(cdp, sid, _js(_FOCUS_SCRIPT)) is not True:
            raise GeminiWebError(f"Không đặt được con trỏ vào ô chat của {LABEL}.")
        cdp.call("Input.insertText", {"text": prompt}, session=sid, timeout=30)
        time.sleep(0.4)
        chat_web._press_enter(cdp, sid)

        t0 = time.time()
        last_key, changed_at, clicked = None, t0, False
        while time.time() - t0 < GENERATE_TIMEOUT:
            time.sleep(POLL)
            if key and _stop_for["key"] == key:        # nút Kiểm tra kết quả cần cửa sổ này
                raise GeminiWebError("Đã dừng chờ để kiểm tra kết quả.")
            s = _state(cdp, sid)
            if not s:
                continue
            conv = _conv_url(s) or conv
            if int(s.get("users") or 0) <= users_before:   # tin chưa được gửi đi
                if not clicked and time.time() - t0 > RESEND_AFTER:
                    chat_web._eval(cdp, sid, _js(_SEND_SCRIPT))
                    clicked = True
                continue
            if int(s.get("replies") or 0) <= replies_before:   # câu trả lời của tin MỚI chưa hiện: ảnh thấy được là của lượt trước trong cuộc trò chuyện cũ
                continue                                       # (đã đo 29/10/2026: không chờ thì lưu nhầm ảnh cũ làm kết quả sau 15 giây)
            imgs = s.get("imgs") or []
            if prev_src and imgs and imgs[-1]["src"] == prev_src:   # lớp chốt thứ hai: ảnh cuối vẫn là ảnh của lượt trước thì chưa phải kết quả
                imgs = []
            text = str(s.get("text") or "")
            now = time.time()
            state_key = (len(imgs), imgs[-1]["src"] if imgs else "", text)
            if state_key != last_key:
                last_key, changed_at = state_key, now
                continue
            if imgs and now - changed_at >= SETTLE:
                _save_jpeg(_fetch_result(cdp, sid, imgs[-1]["src"]), dst)
                _forget(key)
                if conv and not rieng:
                    set_last_session_url(conv)
                return conv
            if not imgs and text and _het_han_muc(text):                      # hạn mức hết thì chắc chắn không ra ảnh: báo ngay, không chờ chữ đứng yên
                _nghi["den"] = time.time() + HET_HAN_MUC_NGHI
                snippet = " ".join(text.split())[:140]
                raise GeminiHetHanMuc(f"{LABEL} hết hạn mức tạo ảnh: “{snippet}”")
            if not imgs and text and now - changed_at >= TU_CHOI_SAU and _tu_choi(text):     # từ chối rõ ràng: báo sớm, không chờ đủ TEXT_ONLY_AFTER
                snippet = " ".join(text.split())[:140]
                raise GeminiTuChoi(f"{LABEL} từ chối tạo ảnh này (chính sách nội dung của Gemini, không phải lỗi giao diện): “{snippet}”")
            if not imgs and text and now - changed_at >= TU_CHOI_SAU and _loi_may_chu(text):  # Gemini tự báo lỗi (lỗi #99): báo sớm, không nhắc "Kiểm tra kết quả"
                snippet = " ".join(text.split())[:140]
                raise GeminiLoiMayChu(f"{LABEL} báo lỗi thay vì tạo ảnh: “{snippet}” (lỗi phía máy chủ Gemini).")
            if not imgs and text and now - changed_at >= TEXT_ONLY_AFTER and not _dang_tao_anh(text):
                snippet = " ".join(text.split())[:140]
                raise GeminiWebError(f"{LABEL} không tạo ảnh mà trả lời bằng chữ: “{snippet}”")
        raise GeminiWebError(f"{LABEL} không tạo xong ảnh sau {GENERATE_TIMEOUT} giây.")
    except GeminiTuChoi:
        raise                                                                   # từ chối vì nội dung: cuộc mới cũng vậy, và không có ảnh nào ra sau để "Kiểm tra kết quả"
    except GeminiWebError as e:
        if is_reusing and not force_new and not (rieng and isinstance(e, GeminiHetHanMuc)):      # hết hạn mức thì cuộc mới cũng không ra ảnh: báo luôn, không tạo thêm cuộc
            # Phiên cũ bị lỗi hoặc hết hạn mức -> Mở phiên mới và thử lại
            if not rieng:
                clear_last_session_url()
            return _generate_locked(src, dst, prompt, key, force_new=True, rieng=rieng)
        if not isinstance(e, GeminiLoiMayChu) and _remember(key, conv) and _stop_for["key"] != key:     # Gemini đã báo lỗi thì không có ảnh nào ra sau
            raise GeminiWebError(f"{e} Ảnh có thể ra sau ít phút: bấm Kiểm tra kết quả.") from None
        raise
    except Exception as e:
        if is_reusing and not force_new:
            if not rieng:
                clear_last_session_url()
            return _generate_locked(src, dst, prompt, key, force_new=True, rieng=rieng)
        raise


_CLEAN_GEMINI_SCRIPT = r"""(async (keep) => {
  const menuBtn = document.querySelector('button[aria-label*="menu" i], button[aria-label*="Trình đơn" i], button[aria-label*="Main menu" i]');
  if (menuBtn && !document.querySelector('div[data-test-id="conversation-item"], a[href*="/app/"]')) {
    menuBtn.click();
    await new Promise(r => setTimeout(r, 800));
  }
  const items = [...document.querySelectorAll('div[data-test-id="conversation-item"], a[href*="/app/"]')].filter(el => {
    const href = el.getAttribute('href') || (el.querySelector('a') && el.querySelector('a').getAttribute('href')) || '';
    return /\/app\/[0-9A-Za-z_-]{6,}$/.test(href);
  });
  const unique = [];
  const seen = new Set();
  for (const it of items) {
    const href = it.getAttribute('href') || (it.querySelector('a') && it.querySelector('a').getAttribute('href')) || '';
    if (href && !seen.has(href)) { seen.add(href); unique.push(it); }
  }
  if (unique.length <= keep) {
    return JSON.stringify({ ok: true, deleted: 0, total: unique.length, kept: unique.length });
  }
  const wait = ms => new Promise(r => setTimeout(r, ms));
  // Đã đo 27/10/2026: <gem-nav-list-item data-test-id="conversation"> chứa link và <gem-icon-button data-test-id="actions-menu-button"><button aria-label="Lựa chọn khác cho …">
  const MORE = '[data-test-id="actions-menu-button"] button, button[aria-label*="Lựa chọn khác" i], button[aria-label*="More options" i], button[aria-label*="Thao tác" i], button[aria-label*="Tùy chọn" i], button[aria-label*="Tuỳ chọn" i]';
  // Nút ⋯ của Gemini nằm cạnh (không phải trong) mục chat và chỉ hiện khi rê chuột: tìm từ mục lên tối đa 4 cấp cha.
  const findMore = (it) => {
    for (let el = it, n = 0; el && n < 5; el = el.parentElement, n++) {
      const b = el.querySelector(MORE);
      if (b) return b;
    }
    return null;
  };
  const hover = (el) => ['pointerover', 'mouseover', 'mouseenter', 'pointermove', 'mousemove'].forEach(t => el.dispatchEvent(new MouseEvent(t, {bubbles: true})));
  // Cấu trúc quanh mục chat (chỉ tên thẻ, class, data-test-id; nhãn nút cắt ngắn) để chỉnh selector khi trang đổi giao diện.
  const dump = (it) => {
    const out = [];
    for (let el = it, n = 0; el && n < 4; el = el.parentElement, n++) {
      const btns = [...el.querySelectorAll('button')].slice(0, 4).map(b => (b.getAttribute('data-test-id') || '') + '|' + (b.getAttribute('aria-label') || '').slice(0, 30));
      out.push(el.tagName.toLowerCase() + '.' + String(el.className || '').split(' ').slice(0, 2).join('.') + '[' + btns.join(';') + ']');
    }
    return out.join(' < ');
  };
  // Bỏ dấu trước khi so để "Xoá" khớp dù trang dùng dấu dựng sẵn hay tổ hợp (đã đo 27/10/2026: menu "Xoá", hộp xác nhận "Huỷ"/"Xoá")
  const plain = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const pick = async (sel, re, tries = 8) => {
    for (let k = 0; k < tries; k++) {
      const el = [...document.querySelectorAll(sel)].find(m => re.test(plain(m.innerText) + ' ' + (m.getAttribute('data-test-id') || '')));
      if (el) return el;
      await wait(150);
    }
    return null;
  };
  // Sau mỗi lần xoá Angular có thể dựng lại danh sách: lấy lại mục theo link thay vì giữ tham chiếu cũ
  const hrefs = unique.slice(keep).map(el => el.getAttribute('href') || (el.querySelector('a') && el.querySelector('a').getAttribute('href')) || '');
  let deleted = 0, error = '';
  for (const href of hrefs) {
    const it = [...document.querySelectorAll('a[href]')].find(a => a.getAttribute('href') === href);
    if (!it) continue;                                     // đã biến mất (xoá từ trước)
    try {
      it.scrollIntoView({ block: 'center' });
      hover(it);
      await wait(150);
      const moreBtn = findMore(it);
      if (!moreBtn) { error = 'không thấy nút ⋯ cạnh đoạn chat. Cấu trúc: ' + dump(it); break; }
      moreBtn.click();
      const delItem = await pick('div[role="menuitem"], button[role="menuitem"], .mat-mdc-menu-item, [data-test-id="delete-button"]', /xoa|delete/);
      if (!delItem) { error = 'menu của đoạn chat không có mục Xoá'; break; }
      delItem.click();
      const confirmBtn = await pick('mat-dialog-actions button, [role="dialog"] button, [role="alertdialog"] button, [data-test-id="confirm-button"]', /xoa|delete|confirm/);
      if (!confirmBtn) { error = 'không thấy nút xác nhận xoá'; break; }
      confirmBtn.click();
      deleted++;
      await wait(600);
    } catch (e) { error = 'lỗi khi bấm: ' + (e && e.message || e); break; }
  }
  return JSON.stringify({ ok: !error, error: error, deleted: deleted, total: unique.length, kept: keep });
})"""


def clean_old_sessions(keep: int = 2) -> dict:
    """Xóa các đoạn session chat cũ của Gemini, chừa lại `keep` đoạn chat gần nhất. Trả {ok, deleted, kept}."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GeminiWebError(f"{LABEL} đang bận, hãy thử lại sau.")
    try:
        cdp, sid = _page()
        _open_chat(cdp, sid, url=URL, force_new=True)
        time.sleep(1.0)
        script = f"({_CLEAN_GEMINI_SCRIPT})({int(keep)})"
        res_raw = cdp.call("Runtime.evaluate", {"expression": script, "awaitPromise": True, "returnByValue": True}, session=sid, timeout=60)
        val = (res_raw.get("result") or {}).get("value")
        res = json.loads(val) if isinstance(val, str) else {}
        total = int(res.get("total") or 0)
        if not res.get("ok") and not int(res.get("deleted") or 0):
            # Không xoá được đoạn nào: báo lỗi thật, không giả vờ "dọn xong" (trước đây luôn trả ok với deleted = 0)
            raise GeminiWebError(f"Không dọn được đoạn chat của {LABEL} ({total} đoạn): {res.get('error') or 'trang không trả kết quả'}. Giao diện trang có thể đã đổi.")
        if not total:
            raise GeminiWebError(f"Không thấy đoạn chat nào trong thanh bên của {LABEL}: giao diện trang có thể đã đổi hoặc chưa đăng nhập.")
        # Cập nhật lại session gần nhất
        first_conv = str(chat_web._eval(cdp, sid, _FIND_LATEST_CONV_SCRIPT) or "")
        set_last_session_url(first_conv)
        return {
            "ok": True,
            "note": res.get("error") or "",
            "provider": "gemini",
            "label": LABEL,
            "deleted": int(res.get("deleted") or 0),
            "kept": int(res.get("kept") or min(int(res.get("total") or 0), keep)),
            "total": int(res.get("total") or 0),
        }
    finally:
        _browser_lock.release()


@theo_doi("gemini", "tạo ảnh bìa")
def generate_cover(src: Path | None, dst: Path, prompt: str | None = None, key: str | None = None, force_new: bool = False, url: str | None = None, rieng: bool = False) -> str:
    """`src` = None: tạo ảnh từ lời nhờ `prompt` (bắt buộc), không đính ảnh gốc; `force_new=True` luôn mở cuộc trò chuyện mới (tab Nội dung); `url` + `rieng=True`: tiếp tục cuộc trò chuyện riêng của một Page (tab Nội dung), trả link cuộc đã dùng.
    Gửi ảnh bìa `src` cho Gemini (thay chữ Trung bằng tiếng Việt), lưu ảnh nhận được ra `dst` (JPEG).
    `key` (mã mục Kho) để lần sau còn lấy được ảnh bằng `check_result` khi lượt này lỗi hoặc treo.
    Ném GeminiWebError khi lỗi (GeminiHetHanMuc khi hết hạn mức tạo ảnh, kể cả khi còn đang nghỉ sau lần báo trước); không tự đổi sang cách khác."""
    if con_nghi() > 0:
        raise GeminiHetHanMuc(f"{LABEL} đang nghỉ vì hết hạn mức tạo ảnh (còn khoảng {round(con_nghi() / 60)} phút rồi thử lại).")
    with _login_lock:
        if _login["state"] == "waiting":
            raise GeminiWebError(f"Đang mở cửa sổ đăng nhập {LABEL}, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GeminiWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        conv = _generate_locked(src, dst, prompt or PROMPT, key, force_new=force_new, url=url, rieng=rieng)
        if _session is not None:
            _session["used"] = time.time()
    except GeminiWebError as e:
        if _session is not None:
            _session["used"] = time.time()
        _set_last(False, str(e))
        raise
    except Exception as e:
        try:
            _close_session()     # kết nối DevTools có thể đã hỏng: lần sau mở lại cửa sổ
        except Exception:
            pass
        err = GeminiWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return conv or ""


def _read_reply(cdp, sid) -> dict:
    """Chờ câu trả lời cuối của cuộc trò chuyện vừa mở hiện đủ: có ảnh và đứng yên, hoặc chỉ có chữ đứng yên (Gemini chưa
    ra ảnh), hoặc hết CHECK_WAIT. Trả trạng thái trang lần đọc cuối."""
    deadline = time.time() + CHECK_WAIT
    last_key, changed_at, st = None, time.time(), {}
    while time.time() < deadline:
        st = _state(cdp, sid)
        imgs = st.get("imgs") or []
        state_key = (len(imgs), imgs[-1]["src"] if imgs else "", st.get("text"))
        now = time.time()
        if state_key != last_key:
            last_key, changed_at = state_key, now
        elif imgs and now - changed_at >= SETTLE:
            break
        elif not imgs and int(st.get("replies") or 0) and now - changed_at >= CHECK_TEXT_SETTLE:
            break
        time.sleep(POLL)
    return st


def check_result(key: str, dst: Path) -> dict:
    """Lấy ảnh Gemini đã tạo ở lượt trước mà app chưa lấy được (Gemini mới trả "Creating your image", hết giờ chờ, hoặc
    lượt đó đang treo): mở lại đúng cuộc trò chuyện đã nhớ, có ảnh thì lưu ra `dst` (JPEG). Lượt tạo ảnh đang chạy của
    cùng mục `key` được báo thôi chờ để nhường cửa sổ. Trả {found: True} hoặc {found: False, note}; ném GeminiWebError khi
    lỗi."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise GeminiWebError(f"Đang mở cửa sổ đăng nhập {LABEL}, hãy hoàn tất hoặc huỷ trước.")
    _stop_for["key"] = key
    try:
        got = _browser_lock.acquire(timeout=CHECK_QUEUE)
    finally:
        _stop_for["key"] = None
    if not got:
        raise GeminiWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        pending = pending_of(key)
        if not pending:
            raise GeminiWebError(
                f"Không có lượt tạo ảnh nào đang chờ kết quả (app chỉ nhớ cuộc trò chuyện {PENDING_TTL // 3600} giờ, và "
                f"chỉ khi {LABEL} đã nhận ảnh gốc). Hãy bấm tạo ảnh bìa lại.")
        cdp, sid = _page()
        _open_chat(cdp, sid, pending["url"])
        st = _read_reply(cdp, sid)
        imgs = st.get("imgs") or []
        if imgs:
            _save_jpeg(_fetch_result(cdp, sid, imgs[-1]["src"]), dst)
            _forget(key)
            result = {"found": True}
        else:
            text = " ".join(str(st.get("text") or "").split())[:140]
            if not int(st.get("replies") or 0):
                note = f"Chưa đọc được câu trả lời của cuộc trò chuyện cũ trên {LABEL}, hãy thử lại sau ít giây."
            else:
                note = f"{LABEL} chưa có ảnh" + (f" (đang hiện: “{text}”)" if text else "") + ". Đợi thêm rồi kiểm tra lại."
            result = {"found": False, "note": note}
        if _session is not None:
            _session["used"] = time.time()
    except GeminiWebError as e:
        if _session is not None:
            _session["used"] = time.time()
        _set_last(False, str(e))
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = GeminiWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _set_last(True)
    return result


@theo_doi("gemini", "kiểm tra kết nối")
def check() -> dict:
    """Kiểm tra không gửi gì: mở trang, xác nhận có ô chat và đã đăng nhập. Trả {ok, ms}."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GeminiWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    t0 = time.time()
    try:
        cdp, sid = _page()
        _open_chat(cdp, sid)
        if _session is not None:
            _session["used"] = time.time()
    except GeminiWebError as e:
        _set_last(False, str(e))
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = GeminiWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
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
        proc = chat_web._launch_plain(URL, profile=PROFILE)
        _set_login("waiting", f"Hãy đăng nhập {LABEL} trong cửa sổ vừa mở (nên dùng tài khoản phụ), "
                              "xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else
                       "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        da_dong_cua_so = True
        _set_login("waiting", "Đang kiểm tra phiên đăng nhập...")
        cdp, sid = _page()
        try:
            _open_chat(cdp, sid)
            ok, why = True, ""
        except GeminiWebError as e:
            ok, why = False, str(e)
        _close_session()
        if not ok:
            _set_login("failed", f"Chưa thấy phiên đăng nhập {LABEL}: có thể bạn đóng cửa sổ trước khi đăng nhập xong. "
                                 f"Bấm nút để thử lại. ({why})")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _set_last(True)               # trang đã vào được sau khi đăng nhập lại: bỏ "Lần gần nhất lỗi" cũ (lỗi AI web #59)
        _set_login("done", f"Đã đăng nhập {LABEL}. Bấm Kiểm tra rồi bật Dùng để tạo ảnh bìa.")
    except GeminiWebError as e:
        _set_login("failed", str(e))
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
    if waiting:                         # status() cũng lấy _login_lock: gọi trong khối trên là tự khoá chết
        return status()
    if not _browser_lock.acquire(blocking=False):
        raise HTTPException(409, f"Đang tạo ảnh bằng {LABEL}, hãy thử lại sau ít giây.")
    _login_cancel.clear()
    with _login_lock:
        _login.update(state="waiting", message="Đang mở cửa sổ đăng nhập...", started_at=time.time())
    threading.Thread(target=_login_run, daemon=True).start()
    return status()


def login_cancel() -> dict:
    _login_cancel.set()
    return status()
