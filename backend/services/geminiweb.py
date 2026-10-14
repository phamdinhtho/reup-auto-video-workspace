"""Tạo ảnh bìa tiếng Việt bằng trang web Gemini (gemini.google.com/app) qua một cửa sổ Edge/Chrome THẬT, không cần API key.

Cùng cách làm với `webchat.py` (DeepSeek): hồ sơ trình duyệt riêng `data/login/gemini-web/` (không đụng hồ sơ Edge/Chrome
của người dùng, không commit), người dùng đăng nhập MỘT lần bằng cửa sổ thường không có cổng gỡ lỗi (Google từ chối đăng
nhập khi `navigator.webdriver` = true; nên dùng TÀI KHOẢN PHỤ), rồi app mở lại bằng cửa sổ đặt ngoài màn hình để làm việc.
Token/cookie nằm trong hồ sơ, không bao giờ ra khỏi nó: ta chỉ hỏi trang "đã đăng nhập chưa" (đúng/sai).

Một lượt tạo ảnh: mở cuộc trò chuyện mới → dán ảnh bìa gốc vào ô chat (sự kiện paste, không cần chọn file) → gõ yêu cầu
thay chữ Trung bằng tiếng Việt → gửi → chờ ảnh Gemini tạo ra → tải ảnh gốc độ phân giải đầy đủ (đuôi `=s0` của URL ảnh,
đọc bằng `Network.loadNetworkResource` vì ảnh khác nguồn nên `fetch`/canvas trong trang bị chặn) → lưu JPEG.

Không có đường lui trong module này: lỗi thì ném GeminiWebError (thông báo tiếng Việt, không chứa nội dung trả lời dài);
nơi gọi (`thumbvi.localize_item`) quyết định báo lỗi. Giao diện thay đổi thì chỉnh bằng biến môi trường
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

from backend.config import DATA_DIR
from backend.services import bilibili_browser as bb
from backend.services import webchat
from backend.services.store import read_json, write_json

LABEL = "Gemini"
URL = "https://gemini.google.com/app"
CONFIG_FILE = DATA_DIR / "geminiweb.json"
PROFILE = webchat.PROFILE_ROOT / "gemini-web"
SHOW = webchat.SHOW
INPUT_SELECTOR = os.environ.get("GEMINI_INPUT_SELECTOR") or "rich-textarea .ql-editor"
IMAGE_SELECTOR = os.environ.get("GEMINI_IMAGE_SELECTOR") or "generated-image img.image"

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45         # giây chờ ô chat xuất hiện
UPLOAD_TIMEOUT = 40        # giây chờ ảnh dán lên xong
GENERATE_TIMEOUT = 240     # giây chờ Gemini tạo ảnh
QUEUE_TIMEOUT = 900        # giây chờ tới lượt (mỗi lúc một cửa sổ)
POLL = 1.0
SETTLE = 2.0               # giây ảnh đã hiện và đứng yên mới coi là xong
TEXT_ONLY_AFTER = 25       # giây câu trả lời chỉ có chữ, đứng yên: Gemini từ chối/hỏi lại thay vì tạo ảnh
RESEND_AFTER = 6           # giây sau khi gõ Enter mà chưa thấy tin gửi đi thì bấm nút Gửi
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0
SEND_MAX_SIDE = 1600       # thu nhỏ ảnh gốc trước khi dán (nhẹ hơn, Gemini không cần hơn)

PROMPT = (
    "Edit this image. Replace every piece of Chinese text on the cover with a natural, catchy Vietnamese translation "
    "(keep numbers and brand names), keeping the same position, size, font style, colors and outline so it looks like "
    "the original design. Keep everything else exactly the same: the people, the food, the background, the layout and "
    "the aspect ratio. Do not add any new text, logo or watermark. Reply with only the edited image."
)

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_session: dict | None = None
_reaper_started = False


class GeminiWebError(RuntimeError):
    """Lỗi tạo ảnh bằng Gemini web; thông báo là tiếng Việt, không chứa dữ liệu đăng nhập."""


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = read_json(CONFIG_FILE, "cấu hình Gemini web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    write_json(CONFIG_FILE, cfg, "cấu hình Gemini web")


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
        "browser": bb.find_browser() is not None,
        "login": login,
        "last": dict(_last),
    }


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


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

_RECT_SCRIPT = """(() => {
  const all = document.querySelectorAll('model-response');
  const last = all.length ? all[all.length - 1] : null;
  const img = last && last.querySelector(__IMAGE__);
  if (!img) return null;
  const r = img.getBoundingClientRect();
  return JSON.stringify({x: r.x + window.scrollX, y: r.y + window.scrollY, width: r.width, height: r.height});
})()"""


def _js(template: str, **values) -> str:
    out = template.replace("__INPUT__", json.dumps(INPUT_SELECTOR)).replace("__IMAGE__", json.dumps(IMAGE_SELECTOR))
    for k, v in values.items():
        out = out.replace(f"__{k.upper()}__", json.dumps(v))
    return out


def _state(cdp, sid) -> dict:
    try:
        d = json.loads(webchat._eval(cdp, sid, _js(_STATE_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _close_session() -> None:
    """Đóng cửa sổ đang giữ (nếu có). Gọi khi đang giữ _browser_lock, hoặc lúc thoát tiến trình."""
    global _session
    s, _session = _session, None
    if s:
        webchat._shutdown(s["proc"], s["cdp"])


def _page():
    """(DevTools, sessionId) của tab làm việc; mở cửa sổ nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and _session["proc"].poll() is not None:
        _close_session()
    if _session is None:
        proc, cdp = webchat._launch(offscreen=True, profile=PROFILE)
        try:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
        except Exception:
            webchat._shutdown(proc, cdp)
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


def _open_chat(cdp, sid) -> dict:
    """Mở cuộc trò chuyện mới, chờ ô chat; ném lỗi nếu chưa đăng nhập hoặc không thấy ô chat."""
    cdp.call("Page.navigate", {"url": URL}, session=sid, timeout=PAGE_TIMEOUT)
    deadline, st = time.time() + READY_TIMEOUT, {}
    while time.time() < deadline:
        st = _state(cdp, sid)
        if "accounts.google.com" in str(st.get("host") or ""):
            raise GeminiWebError(f"Chưa đăng nhập {LABEL} hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.")
        if st.get("input"):
            # Gemini dựng ô chat trước rồi mới có liên kết tài khoản: chờ thêm một nhịp cho chắc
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


def _read_stream(cdp, sid, handle: str) -> bytes:
    chunks = []
    try:
        while True:
            d = cdp.call("IO.read", {"handle": handle, "size": 1 << 20}, session=sid, timeout=60)
            data = d.get("data") or ""
            chunks.append(base64.b64decode(data) if d.get("base64Encoded") else data.encode("latin-1"))
            if d.get("eof"):
                break
    finally:
        try:
            cdp.call("IO.close", {"handle": handle}, session=sid, timeout=10)
        except Exception:
            pass
    return b"".join(chunks)


def load_resource(cdp, sid, url: str) -> bytes | None:
    """Tải một URL bằng chính trình duyệt (kèm cookie, không bị CORS chặn). None nếu không được."""
    try:
        frame = cdp.call("Page.getFrameTree", session=sid)["frameTree"]["frame"]["id"]
        r = cdp.call("Network.loadNetworkResource", {
            "frameId": frame, "url": url, "options": {"disableCache": True, "includeCredentials": True},
        }, session=sid, timeout=60)
        res = r.get("resource") or {}
        if not res.get("success") or not res.get("stream"):
            return None
        return _read_stream(cdp, sid, res["stream"])
    except Exception:
        return None


def _screenshot_image(cdp, sid) -> bytes | None:
    """Phương án cuối: chụp đúng khung ảnh trên trang (độ phân giải theo khung hiển thị)."""
    try:
        rect = json.loads(webchat._eval(cdp, sid, _js(_RECT_SCRIPT)) or "null")
        if not rect or rect["width"] < 100:
            return None
        shot = cdp.call("Page.captureScreenshot", {
            "format": "png", "captureBeyondViewport": True,
            "clip": {"x": rect["x"], "y": rect["y"], "width": rect["width"], "height": rect["height"], "scale": 1},
        }, session=sid, timeout=30)
        return base64.b64decode(shot.get("data") or "")
    except Exception:
        return None


def _fetch_result(cdp, sid, src: str) -> bytes:
    base = re.sub(r"=[A-Za-z0-9\-]+$", "", src)
    for url in (base + "=s0", src):        # =s0: bản gốc đủ độ phân giải; src: bản xem trước 1024 px
        data = load_resource(cdp, sid, url)
        if data and len(data) > 5000:
            return data
    data = _screenshot_image(cdp, sid)
    if data:
        return data
    raise GeminiWebError(f"{LABEL} đã tạo ảnh nhưng app không tải được ảnh về. Hãy thử lại.")


def _save_jpeg(data: bytes, dst: Path) -> None:
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        raise GeminiWebError(f"Dữ liệu ảnh {LABEL} trả về không đọc được.") from None
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(dst, "JPEG", quality=92)


# ---------------------------------------------------------------- một lượt tạo ảnh

def _generate_locked(src: Path, dst: Path, prompt: str) -> None:
    cdp, sid = _page()
    _open_chat(cdp, sid)
    users_before = int(_state(cdp, sid).get("users") or 0)

    if webchat._eval(cdp, sid, _js(_PASTE_SCRIPT, data=_prepare_image(src))) is not True:
        raise GeminiWebError(f"Không dán được ảnh vào ô chat của {LABEL}.")
    deadline, st = time.time() + UPLOAD_TIMEOUT, {}
    while time.time() < deadline:
        st = _state(cdp, sid)
        if int(st.get("attached") or 0) >= 1 and not st.get("uploading"):
            break
        time.sleep(0.5)
    else:
        raise GeminiWebError(f"{LABEL} không nhận ảnh bìa (có thể giao diện đã đổi hoặc ảnh quá lớn).")
    time.sleep(1.0)                          # cho nút Gửi bật sau khi ảnh tải xong

    if webchat._eval(cdp, sid, _js(_FOCUS_SCRIPT)) is not True:
        raise GeminiWebError(f"Không đặt được con trỏ vào ô chat của {LABEL}.")
    cdp.call("Input.insertText", {"text": prompt}, session=sid, timeout=30)
    time.sleep(0.4)
    webchat._press_enter(cdp, sid)

    t0 = time.time()
    last_key, changed_at, clicked = None, t0, False
    while time.time() - t0 < GENERATE_TIMEOUT:
        time.sleep(POLL)
        s = _state(cdp, sid)
        if not s:
            continue
        if int(s.get("users") or 0) <= users_before:   # tin chưa được gửi đi
            if not clicked and time.time() - t0 > RESEND_AFTER:
                webchat._eval(cdp, sid, _js(_SEND_SCRIPT))
                clicked = True
            continue
        imgs = s.get("imgs") or []
        text = str(s.get("text") or "")
        now = time.time()
        key = (len(imgs), imgs[-1]["src"] if imgs else "", text)
        if key != last_key:
            last_key, changed_at = key, now
            continue
        if imgs and now - changed_at >= SETTLE:
            _save_jpeg(_fetch_result(cdp, sid, imgs[-1]["src"]), dst)
            return
        if not imgs and text and now - changed_at >= TEXT_ONLY_AFTER:
            snippet = " ".join(text.split())[:140]
            raise GeminiWebError(f"{LABEL} không tạo ảnh mà trả lời bằng chữ: “{snippet}”")
    raise GeminiWebError(f"{LABEL} không tạo xong ảnh sau {GENERATE_TIMEOUT} giây.")


def generate_cover(src: Path, dst: Path, prompt: str | None = None) -> None:
    """Gửi ảnh bìa `src` cho Gemini (thay chữ Trung bằng tiếng Việt), lưu ảnh nhận được ra `dst` (JPEG).
    Ném GeminiWebError khi lỗi; không tự đổi sang cách khác."""
    with _login_lock:
        if _login["state"] == "waiting":
            raise GeminiWebError(f"Đang mở cửa sổ đăng nhập {LABEL}, hãy hoàn tất hoặc huỷ trước.")
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GeminiWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    try:
        _generate_locked(src, dst, prompt or PROMPT)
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
    try:
        _close_session()
        proc = webchat._launch_plain(URL, profile=PROFILE)
        _set_login("waiting", f"Hãy đăng nhập {LABEL} trong cửa sổ vừa mở (nên dùng tài khoản phụ), "
                              "xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            webchat._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else
                       "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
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
        _set_login("done", f"Đã đăng nhập {LABEL}. Bấm Kiểm tra rồi bật Dùng để tạo ảnh bìa.")
    except GeminiWebError as e:
        _set_login("failed", str(e))
    except webchat.WebChatError as e:
        _set_login("failed", str(e))
    except Exception as e:
        _set_login("failed", f"Không mở được cửa sổ đăng nhập ({type(e).__name__}).")
    finally:
        if proc is not None and proc.poll() is None:
            try:
                webchat._shutdown(proc, None)
            except Exception:
                pass
        _browser_lock.release()


def login_start() -> dict:
    if not bb.find_browser():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _login_lock:
        if _login["state"] == "waiting":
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
