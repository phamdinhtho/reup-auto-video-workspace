"""Grok (grok.com) qua một cửa sổ Edge/Chrome THẬT, cùng cách làm với `meta_web.py`.

Mục đích: Grok là nơi CHÍNH đọc chữ in trên hình (cho phép đính tới 100 ảnh một tin), DeepSeek là nơi phụ (xem `doc_chu._read_batches`). Bước này CHỈ có phần nền: đăng nhập và kiểm tra phiên.

ĐĂNG NHẬP BẰNG COOKIE (người dùng yêu cầu 12/11/2026): grok.com đặt màn "Thực hiện xác minh bảo mật" của Cloudflare ("Xác minh bạn là con người") ngay khi mở bằng trình duyệt có cổng
gỡ lỗi nên không đăng nhập và không đi qua được bằng cách tự động. Cách đi: người dùng xuất cookie của grok.com từ CHÍNH trình duyệt đã đăng nhập (tiện ích như Cookie-Editor, định dạng JSON
hoặc Netscape cookies.txt, nhớ có `cf_clearance` và `sso`), dán vào trang AI dịch; `import_cookies` lọc chỉ giữ cookie của grok.com / x.ai / x.com, lưu riêng tư (`data/grok_cookies.json`, quyền
600) và `_page()` nạp chúng vào trình duyệt bằng DevTools (`Network.setCookie`) TRƯỚC khi mở trang. `cf_clearance` gắn với User-Agent và địa chỉ mạng của máy đã lấy nó, nên phải xuất từ cùng máy,
cùng trình duyệt (Edge) và cùng mạng. Cách dự phòng: `login_start` mở một cửa sổ thường (không có cổng gỡ lỗi nên Cloudflare không chặn) để tự vượt xác minh và đăng nhập, rồi đóng cửa sổ.

GIÁ TRỊ COOKIE KHÔNG BAO GIỜ ra khỏi máy này: không trả về qua API (chỉ số lượng, tên miền, hạn dùng sớm nhất, có/không `cf_clearance`), không ghi log, không nằm trong thong báo lỗi
(kể cả lỗi kiểm tra dữ liệu: route không đặt giới hạn độ dài trên trường dán cookie vì pydantic lặp lại nội dung đã nhập trong lỗi). Nên dùng TÀI KHOẢN PHỤ. Không giả User-Agent."""

import json
import os
import threading
import time

from fastapi import HTTPException

from backend.cau_hinh import THU_MUC_DU_LIEU
from backend.services.tai_ve import trinh_duyet_bilibili
from backend.services.ai import chat_web
from backend.services.he_thong.luu_tru import doc_json, ghi_json, ghi_rieng_tu

LABEL = "Grok"
URL = "https://grok.com/"
CONFIG_FILE = THU_MUC_DU_LIEU / "grokweb.json"
COOKIE_FILE = THU_MUC_DU_LIEU / "grok_cookies.json"
PROFILE = chat_web.PROFILE_ROOT / "grok-web"
INPUT_SELECTOR = os.environ.get("GROK_INPUT_SELECTOR") or 'textarea, [contenteditable="true"], [role="textbox"]'
MIEN_CHO_PHEP = ("grok.com", "x.ai", "x.com")            # chỉ giữ cookie của các miền này (các miền khác trong tệp xuất bị bỏ, không lưu)
TOI_DA_COOKIE = 200
TOI_DA_GIA_TRI = 8192                                     # byte của một cookie

PAGE_TIMEOUT = 30
READY_TIMEOUT = 45
CLOUDFLARE_CHO = 30                                       # giây chờ màn xác minh Cloudflare tự qua trước khi báo lỗi
QUEUE_TIMEOUT = 900
IDLE_CLOSE = 180
LOGIN_TIMEOUT = 600
LOGIN_POLL = 2.0

_browser_lock = threading.Lock()
_login_lock = threading.Lock()
_login_cancel = threading.Event()
_login = {"state": "idle", "message": "", "started_at": 0.0}
_last = {"ok": None, "message": "", "at": 0.0}
_session: dict | None = None
_reaper_started = False


class GrokWebError(RuntimeError):
    """Lỗi dùng Grok web; thong báo là tiếng Việt, không chứa dữ liệu đăng nhập."""


# ---------------------------------------------------------------- cấu hình

def _read_config() -> dict:
    try:
        d = doc_json(CONFIG_FILE, "cấu hình Grok web")
    except HTTPException:
        return {}
    return d if isinstance(d, dict) else {}


def _update_config(**changes) -> None:
    cfg = _read_config()
    cfg.update(changes)
    for k in [k for k, v in cfg.items() if v is None]:
        cfg.pop(k)
    ghi_json(CONFIG_FILE, cfg, "cấu hình Grok web")


def da_dang_nhap() -> bool:
    """Đã kiểm tra thấy phiên đăng nhập Grok ở máy này (chỉ đọc cấu hình, không mở trình duyệt); phiên có thể đã hết hạn thật, khi đó lần dùng sau báo lỗi rõ ràng."""
    return bool(_read_config().get("logged_in_at"))


def _set_last(ok: bool, message: str = "") -> None:
    _last.update(ok=ok, message=message, at=time.time())


# ---------------------------------------------------------------- cookie

def _mien(domain: str) -> str:
    return str(domain or "").strip().lstrip(".").lower()


def _mien_hop_le(domain: str) -> bool:
    d = _mien(domain)
    return any(d == m or d.endswith("." + m) for m in MIEN_CHO_PHEP)


def _so(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def _chuan_hoa(raw: dict) -> dict | None:
    """Một cookie ở dạng chuẩn {name, value, domain, path, secure, httpOnly, expires, sameSite, hostOnly} hoặc None nếu sai/không đủ."""
    name, value = raw.get("name"), raw.get("value")
    if not isinstance(name, str) or not isinstance(value, str) or not name or any(c in name for c in " \t\r\n;=,"):
        return None
    if len(value.encode("utf-8")) > TOI_DA_GIA_TRI or any(c in value for c in "\r\n\x00"):
        return None
    domain = str(raw.get("domain") or "").strip()
    if not domain:
        return None
    same = str(raw.get("sameSite") or "").lower()
    same = {"no_restriction": "None", "none": "None", "lax": "Lax", "strict": "Strict"}.get(same)
    return {"name": name, "value": value, "domain": domain, "path": str(raw.get("path") or "/") or "/", "secure": bool(raw.get("secure")),
            "httpOnly": bool(raw.get("httpOnly")), "expires": _so(raw.get("expires", raw.get("expirationDate"))), "sameSite": same,
            "hostOnly": bool(raw.get("hostOnly"))}


def _doc_netscape(text: str) -> list:
    out = []
    for dong in text.splitlines():
        dong = dong.strip()
        http_only = dong.startswith("#HttpOnly_")
        if http_only:
            dong = dong[len("#HttpOnly_"):]
        if not dong or dong.startswith("#"):
            continue
        cot = dong.split("\t")
        if len(cot) < 7:
            continue
        out.append({"domain": cot[0], "path": cot[2], "secure": cot[3].upper() == "TRUE", "expires": cot[4], "name": cot[5], "value": "\t".join(cot[6:]),
                    "httpOnly": http_only, "hostOnly": not cot[0].startswith(".")})
    return out


def parse_cookies(text: str) -> tuple:
    """(các cookie hợp lệ của grok.com / x.ai / x.com, số cookie đã bỏ) từ nội dung dán vào: JSON (danh sách, hoặc {"cookies": [...]}) hoặc Netscape cookies.txt. Lỗi là
    GrokWebError với thong báo KHÔNG chứa nội dung đã dán."""
    text = (text or "").strip()
    if not text:
        raise GrokWebError("Chưa dán cookie.")
    if text[0] in "[{":
        try:
            data = json.loads(text)
        except ValueError:
            raise GrokWebError("Cookie dạng JSON bị hỏng (không đọc được). Xuất lại từ tiện ích rồi dán nguyên văn.") from None
        if isinstance(data, dict):
            data = data.get("cookies")
        if not isinstance(data, list):
            raise GrokWebError("Cookie dạng JSON phải là một danh sách (Cookie-Editor: Export > JSON).")
        tho = [c for c in data if isinstance(c, dict)]
    else:
        tho = _doc_netscape(text)
    if not tho:
        raise GrokWebError("Không đọc được cookie nào: dán JSON (Cookie-Editor: Export > JSON) hoặc Netscape cookies.txt.")
    hop_le, bo = [], 0
    for c in tho:
        chuan = _chuan_hoa(c) if _mien_hop_le(c.get("domain")) else None
        if chuan is None:
            bo += 1
        else:
            hop_le.append(chuan)
    if not hop_le:
        raise GrokWebError("Không có cookie nào của grok.com (hoặc x.ai, x.com) trong nội dung đã dán. Hãy xuất cookie khi đang mở trang grok.com.")
    if len(hop_le) > TOI_DA_COOKIE:
        raise GrokWebError(f"Quá nhiều cookie ({len(hop_le)}, tối đa {TOI_DA_COOKIE}).")
    return hop_le, bo


def _doc_cookie() -> list:
    """Các cookie đã lưu (rỗng nếu chưa có hoặc file hỏng). Chỉ dùng trong module này và không bao giờ trả ra ngoài."""
    try:
        data = json.loads(COOKIE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [c for c in data if isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("value"), str)] if isinstance(data, list) else []


def _tom_tat_cookie(cookies: list) -> dict:
    """Thông tin AN TOÀN về bộ cookie (không có tên từng cookie ngoài hai dấu hiệu cần biết, không có giá trị)."""
    han = [c["expires"] for c in cookies if c.get("expires")]
    return {"count": len(cookies), "domains": sorted({_mien(c.get("domain")) for c in cookies}),
            "has_clearance": any(c.get("name") == "cf_clearance" for c in cookies), "has_session": any(c.get("name") in ("sso", "sso-rw") for c in cookies),
            "earliest_expiry": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(min(han))) if han else ""}


def import_cookies(text: str) -> dict:
    """Lưu cookie đăng nhập dán vào (thay bộ cũ). Trả thong tin an toàn: {count, dropped, domains, has_clearance, has_session, earliest_expiry}. Chưa tính là "đã đăng nhập":
    chỉ khi `check()` thấy trang vào được mới ghi `logged_in_at`."""
    cookies, bo = parse_cookies(text)
    COOKIE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tam = COOKIE_FILE.with_name(COOKIE_FILE.name + ".tmp")
    ghi_rieng_tu(tam, json.dumps(cookies, ensure_ascii=False))
    os.replace(tam, COOKIE_FILE)
    _update_config(cookies_at=time.strftime("%Y-%m-%dT%H:%M:%S"), logged_in_at=None)      # cookie mới thì phải kiểm tra lại
    if _browser_lock.acquire(blocking=False):                                              # cửa sổ đang giữ đã nạp bộ cũ: đóng để lần sau nạp bộ mới
        try:
            _close_session()
        finally:
            _browser_lock.release()
    return {**_tom_tat_cookie(cookies), "dropped": bo}


def delete_cookies() -> dict:
    """Xoá bản cookie đã lưu. Cookie đã nạp vào hồ sơ trình duyệt chung thì giữ nguyên (không xoá cookie của cả hồ sơ: sẽ làm mất phiên đăng nhập của các tính năng khác)."""
    try:
        COOKIE_FILE.unlink()
    except OSError:
        pass
    _update_config(cookies_at=None, logged_in_at=None)
    return status()


def _tham_so_cookie(c: dict) -> dict:
    """Tham số `Network.setCookie`. Cookie `__Host-` không được có Domain nên đặt bằng `url`; cookie phiên (không hạn) thì bỏ `expires`."""
    p = {"name": c["name"], "value": c["value"], "path": c.get("path") or "/", "secure": bool(c.get("secure")), "httpOnly": bool(c.get("httpOnly"))}
    if c["name"].startswith("__Host-"):
        p.update(url=f"https://{_mien(c.get('domain'))}/", secure=True, path="/")
    else:
        p["domain"] = _mien(c.get("domain")) if c.get("hostOnly") else "." + _mien(c.get("domain"))
    if c.get("expires"):
        p["expires"] = float(c["expires"])
    if c.get("sameSite"):
        p["sameSite"] = c["sameSite"]
    return p


def _nap_cookie(cdp, sid) -> int:
    """Nạp các cookie đã lưu vào trình duyệt; trả số cookie nạp được. Cookie đã hết hạn thì bỏ qua. Lỗi từng cookie chỉ bỏ qua (không ghi giá trị ở đâu cả)."""
    cookies = _doc_cookie()
    if not cookies:
        return 0
    cdp.call("Network.enable", session=sid)
    bay_gio, ok = time.time(), 0
    for c in cookies:
        if c.get("expires") and c["expires"] < bay_gio:
            continue
        try:
            r = cdp.call("Network.setCookie", _tham_so_cookie(c), session=sid)
            ok += 1 if (r or {}).get("success", True) else 0
        except Exception:
            pass
    return ok


def status() -> dict:
    cfg = _read_config()
    cookies = _doc_cookie()
    with _login_lock:
        login = {"state": _login["state"], "message": _login["message"]}
    return {
        "label": LABEL,
        "logged_in_at": str(cfg.get("logged_in_at") or ""),
        "cookies_at": str(cfg.get("cookies_at") or ""),
        "cookies": _tom_tat_cookie(cookies) if cookies else None,
        "browser": trinh_duyet_bilibili.tim_trinh_duyet() is not None,
        "login": login,
        "last": dict(_last),
    }


# ---------------------------------------------------------------- điều khiển trang

# Trạng thái trang: có ô nhập không, trang còn mời đăng nhập không, có đang ở màn xác minh Cloudflare không, các ô chọn file.
_STATE_SCRIPT = """(() => {
  const text = ((document.body && document.body.innerText) || '').slice(0, 4000);
  const btn = [...document.querySelectorAll('button, [role=button], a')].map((b) => (b.getAttribute('aria-label') || b.innerText || '').trim());
  const editors = [...document.querySelectorAll(__INPUT__)].filter((e) => e.offsetParent !== null);
  const title = document.title || '';
  return JSON.stringify({
    host: location.hostname, path: location.pathname, title: title,
    input: editors.length > 0,
    cloudflare: /just a moment|chờ một chút|attention required|security verification|xác minh bảo mật/i.test(title + ' ' + text.slice(0, 400)),
    login_cta: btn.some((t) => /^(đăng nhập|sign in|log in|login|đăng ký|sign up)$/i.test(t)),
    files: [...document.querySelectorAll('input[type=file]')].map((i) => ({multiple: i.multiple})),
  });
})()"""


def _js(template: str) -> str:
    return template.replace("__INPUT__", json.dumps(INPUT_SELECTOR))


def _state(cdp, sid) -> dict:
    try:
        d = json.loads(chat_web._eval(cdp, sid, _js(_STATE_SCRIPT)))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def signed_in(st: dict) -> bool:
    """Đã đăng nhập: có ô nhập, không còn mời đăng nhập và không ở màn xác minh."""
    return bool(st.get("input")) and not st.get("login_cta") and not st.get("cloudflare")


def _close_session() -> None:
    """Đóng cửa sổ đang giữ (nếu có). Gọi khi đang giữ _browser_lock, hoặc lúc thoát tiến trình."""
    global _session
    s, _session = _session, None
    if s:
        chat_web._shutdown(s["proc"], s["cdp"])


def _page():
    """(DevTools, sessionId) của tab làm việc đã nạp cookie; mở cửa sổ ngoài màn hình nếu chưa có. Gọi khi đang giữ _browser_lock."""
    global _session, _reaper_started
    if _session is not None and (_session["proc"].poll() is not None or not chat_web._alive(_session)):
        _close_session()
    if _session is None:
        proc, cdp = chat_web._launch(size="1280,900", offscreen=True, profile=PROFILE)
        try:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
            _nap_cookie(cdp, sid)
        except Exception:
            chat_web._shutdown(proc, cdp)
            raise
        _session = {"proc": proc, "cdp": cdp, "sid": sid, "used": time.time()}
        if not _reaper_started:
            import atexit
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


def _open(cdp, sid, url: str = URL) -> dict:
    """Mở grok.com và chờ ô nhập. Màn xác minh Cloudflare được chờ tới CLOUDFLARE_CHO giây (đôi khi tự qua nhờ cookie `cf_clearance`) rồi mới báo lỗi."""
    cdp.call("Page.navigate", {"url": url}, session=sid, timeout=PAGE_TIMEOUT)
    t0 = time.time()
    st: dict = {}
    while time.time() - t0 < READY_TIMEOUT:
        st = _state(cdp, sid)
        if st.get("cloudflare"):
            if time.time() - t0 > CLOUDFLARE_CHO:
                raise GrokWebError("Cloudflare đang chặn grok.com (màn \"Xác minh bạn là con người\"). Hãy nhập lại cookie gồm cf_clearance và sso lấy từ CHÍNH trình duyệt và mạng này, "
                                   f"hoặc bấm Đăng nhập {LABEL} để tự vượt xác minh trong cửa sổ thường.")
        elif signed_in(st):
            return st
        elif st.get("login_cta") and st.get("input") is not None and time.time() - t0 > 8:
            break                                   # trang đã dựng xong mà vẫn mời đăng nhập
        time.sleep(0.5)
    if st.get("login_cta"):
        raise GrokWebError(f"Chưa đăng nhập {LABEL}: cookie đã hết hạn, thiếu cookie sso, hoặc chưa nhập. Hãy xuất lại cookie khi đang đăng nhập grok.com rồi dán vào đây.")
    raise GrokWebError(f"Không thấy ô nhập của {LABEL}: giao diện trang có thể đã đổi (chỉnh GROK_INPUT_SELECTOR) hoặc cookie chưa đủ để đăng nhập.")


def check() -> dict:
    """Kiểm tra không gửi gì: nạp cookie, mở trang, xác nhận đã đăng nhập và thấy ô nhập. Thành công thì ghi `logged_in_at`. Trả {ok, ms, files}."""
    if not _browser_lock.acquire(timeout=QUEUE_TIMEOUT):
        raise GrokWebError(f"{LABEL} đang bận với lượt khác, hãy thử lại sau.")
    t0 = time.time()
    try:
        cdp, sid = _page()
        st = _open(cdp, sid)
        if _session is not None:
            _session["used"] = time.time()
    except GrokWebError as e:
        _set_last(False, str(e))
        raise
    except Exception as e:
        try:
            _close_session()
        except Exception:
            pass
        err = GrokWebError(f"Không điều khiển được trình duyệt ({type(e).__name__}: {str(e)[:80]}).")
        _set_last(False, str(err))
        raise err from None
    finally:
        _browser_lock.release()
    _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
    _set_last(True)
    return {"ok": True, "ms": int((time.time() - t0) * 1000), "files": st.get("files") or []}


# ---------------------------------------------------------------- đăng nhập bằng cửa sổ thường (dự phòng khi không có cookie)

def _set_login(state: str, message: str = "") -> None:
    with _login_lock:
        _login.update(state=state, message=message)


def _login_run() -> None:
    """Chạy ở luồng nền, giữ _browser_lock (do login_start lấy) tới khi xong."""
    proc = None
    try:
        _close_session()
        proc = chat_web._launch_plain(URL, profile=PROFILE)
        _set_login("waiting", f"Hãy vượt xác minh và đăng nhập {LABEL} trong cửa sổ vừa mở (nên dùng tài khoản phụ), xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        deadline = time.time() + LOGIN_TIMEOUT
        while proc.poll() is None and time.time() < deadline and not _login_cancel.is_set():
            time.sleep(LOGIN_POLL)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _set_login("failed", "Đã huỷ." if _login_cancel.is_set() else "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        _set_login("waiting", "Đang kiểm tra phiên đăng nhập...")
        cdp, sid = _page()
        try:
            _open(cdp, sid)
            ok, why = True, ""
        except GrokWebError as e:
            ok, why = False, str(e)
        _close_session()
        if not ok:
            _set_login("failed", f"Chưa thấy phiên đăng nhập {LABEL}: có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại. ({why})")
            return
        _update_config(logged_in_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _set_login("done", f"Đã đăng nhập {LABEL}. Bấm Kiểm tra để xem trang có nhận ảnh không.")
    except (GrokWebError, chat_web.WebChatError) as e:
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
        raise HTTPException(409, f"Đang dùng {LABEL}, hãy thử lại sau ít giây.")
    _login_cancel.clear()
    with _login_lock:
        _login.update(state="waiting", message="Đang mở cửa sổ đăng nhập...", started_at=time.time())
    threading.Thread(target=_login_run, daemon=True).start()
    return status()


def login_cancel() -> dict:
    _login_cancel.set()
    return status()
