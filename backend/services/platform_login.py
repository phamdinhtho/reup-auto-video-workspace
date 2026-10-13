"""Đăng nhập một nền tảng bằng một cửa sổ Edge/Chrome RIÊNG của ứng dụng, rồi lấy cookie qua Chrome DevTools.

Vì sao không đọc thẳng cookie từ Edge/Chrome của người dùng: từ Chromium 127 cookie trên Windows mã hoá gắn với ứng
dụng (v20) nên yt-dlp không giải mã được, và file cookie bị khoá khi trình duyệt đang mở. Cửa sổ riêng (hồ sơ
`data/login/<nền tảng>/`, tách khỏi hồ sơ của người dùng) cho phép hỏi cookie đã giải mã qua DevTools ngay khi đăng nhập
xong, rồi ghi bằng đúng đường nhập cookie của ứng dụng (services/cookies.py: cookies/<nền tảng>.txt, quyền 600).

Giá trị cookie không bao giờ ra khỏi server, không vào log hay thông báo; trạng thái chỉ có chữ và số lượng.
Nên dùng TÀI KHOẢN PHỤ (quy ước của dự án). Mỗi lúc chỉ một cửa sổ đăng nhập.

Nền tảng hỗ trợ: Bilibili (đã thử tới bước lấy cookie ẩn danh), Douyin và TikTok (cùng cơ chế, cookie đăng nhập
`sessionid`). YouTube/Facebook chưa đưa vào vì Google/Meta hay chặn đăng nhập trên trình duyệt bật cổng gỡ lỗi.
"""

import os
from pathlib import Path
import subprocess
import threading
import time

from fastapi import HTTPException

from backend.config import DATA_DIR
from backend.services import bilibili_browser as bb
from backend.services import cookies as ck

# nền tảng -> (trang đăng nhập, cookie chứng tỏ đã đăng nhập)
LOGINS = {
    "Bilibili": {"url": "https://passport.bilibili.com/login", "cookie": "SESSDATA"},
    "Douyin": {"url": "https://www.douyin.com/", "cookie": "sessionid"},
    "TikTok": {"url": "https://www.tiktok.com/login", "cookie": "sessionid"},
}
LOGIN_ROOT = Path(os.environ.get("PLATFORM_LOGIN_DIR") or DATA_DIR / "login")
LOGIN_TIMEOUT = 600        # giây chờ người dùng đăng nhập xong
POLL_SECONDS = 2.0

_lock = threading.Lock()
_cancel = threading.Event()
_state = {"platform": None, "state": "idle", "message": "", "count": 0, "started_at": 0.0}


def supported() -> list:
    return list(LOGINS)


def status() -> dict:
    with _lock:
        return dict(_state)


def _set(state: str, message: str = "", count: int = 0) -> None:
    with _lock:
        _state.update(state=state, message=message, count=count)


def to_netscape(cookies: list, platform: str) -> str:
    """Đổi danh sách cookie của DevTools (Storage.getCookies) sang dòng Netscape, chỉ giữ cookie của `platform`."""
    lines = []
    for c in cookies or []:
        try:
            domain = str(c.get("domain") or "")
            host = domain.lstrip(".").lower()
            if ck._platform_of(host) != platform or not c.get("name"):
                continue
            exp = c.get("expires")
            expiry = int(exp) if isinstance(exp, (int, float)) and exp > 0 else 0   # cookie phiên: 0
            prefix = "#HttpOnly_" if c.get("httpOnly") else ""
            sub = "TRUE" if domain.startswith(".") else "FALSE"
            secure = "TRUE" if c.get("secure") else "FALSE"
            value = str(c.get("value") or "").replace("\t", " ").replace("\n", " ").replace("\r", " ")
            lines.append("\t".join([prefix + domain, sub, str(c.get("path") or "/"), secure, str(expiry), str(c["name"]), value]))
        except (TypeError, ValueError):
            continue
    return "# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n" if lines else ""


def has_login(cookies: list, platform: str) -> bool:
    """Đã đăng nhập khi có cookie đăng nhập của nền tảng (không rỗng)."""
    name = LOGINS[platform]["cookie"]
    return any(c.get("name") == name and c.get("value") and
               ck._platform_of(str(c.get("domain") or "").lstrip(".").lower()) == platform for c in cookies or [])


def poll_until_logged_in(get_cookies, alive, cancelled, platform: str, timeout: float = LOGIN_TIMEOUT,
                         interval: float = POLL_SECONDS, sleep=time.sleep, clock=time.time) -> list | None:
    """Hỏi cookie định kỳ tới khi đăng nhập xong. Trả danh sách cookie, hoặc None (huỷ / trình duyệt đóng / hết giờ).
    `get_cookies()` trả list; `alive()` cho biết trình duyệt còn mở; `cancelled()` cho biết người dùng huỷ."""
    deadline = clock() + timeout
    while clock() < deadline:
        if cancelled() or not alive():
            return None
        try:
            cookies = get_cookies()
        except Exception:
            cookies = []
        if has_login(cookies, platform):
            return cookies
        sleep(interval)
    return None


def _run(platform: str) -> None:
    exe = bb.find_browser()
    profile = LOGIN_ROOT / platform.lower()
    proc = cdp = None
    try:
        profile.mkdir(parents=True, exist_ok=True)
        try:
            (profile / "DevToolsActivePort").unlink()
        except OSError:
            pass
        flags = ["--no-first-run", "--no-default-browser-check", "--lang=vi", "--window-size=520,760",
                 "--remote-debugging-port=0", f"--user-data-dir={profile}", LOGINS[platform]["url"]]
        proc = subprocess.Popen([exe, *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port, path = bb._read_port(profile, proc)
        cdp = bb._CDP(f"ws://127.0.0.1:{port}{path}")
        _set("waiting", f"Hãy đăng nhập {platform} trong cửa sổ vừa mở (quét mã QR bằng ứng dụng trên điện thoại cũng được).")
        cookies = poll_until_logged_in(
            lambda: cdp.call("Storage.getCookies", timeout=10).get("cookies") or [],
            lambda: proc.poll() is None,
            _cancel.is_set,
            platform,
        )
        if cookies is None:
            _set("failed", "Đã huỷ." if _cancel.is_set() else
                 "Chưa đăng nhập: cửa sổ đã đóng hoặc hết thời gian chờ (10 phút). Bấm nút để thử lại.")
            return
        result = ck.import_cookies(to_netscape(cookies, platform))
        n = (result.get("imported") or {}).get(platform, 0)
        _set("done", f"Đã lưu {n} cookie {platform}. Cửa sổ đăng nhập sẽ tự đóng.", n)
    except HTTPException as e:
        _set("failed", str(e.detail))
    except Exception as e:
        # không đưa chi tiết có thể chứa dữ liệu nhạy cảm; chỉ loại lỗi
        _set("failed", f"Không mở được cửa sổ đăng nhập ({type(e).__name__}).")
    finally:
        if cdp:
            try:
                cdp.call("Browser.close", timeout=3)
            except Exception:
                pass
            cdp.close()
        if proc:
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


def start(platform: str) -> dict:
    """Mở cửa sổ đăng nhập `platform` và theo dõi ở luồng nền. Đang có một cửa sổ chạy thì trả trạng thái hiện có."""
    name = next((p for p in LOGINS if p.lower() == (platform or "").lower()), None)
    if not name:
        raise HTTPException(404, "Nền tảng này chưa hỗ trợ đăng nhập bằng cửa sổ riêng (hãy nhập file cookies.txt).")
    if not bb.find_browser():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _lock:
        if _state["state"] == "waiting":
            return dict(_state)
        _cancel.clear()
        _state.update(platform=name, state="waiting", message=f"Đang mở cửa sổ đăng nhập {name}...", count=0,
                      started_at=time.time())
    threading.Thread(target=_run, args=(name,), daemon=True).start()
    return status()


def cancel() -> dict:
    _cancel.set()
    return status()
