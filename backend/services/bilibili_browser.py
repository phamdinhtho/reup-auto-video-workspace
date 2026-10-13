"""Đường dự phòng cho Bilibili: gọi API bằng một trình duyệt thật (Edge/Chrome không giao diện) qua Chrome DevTools.

Dùng khi gọi trực tiếp bị 412. Trình duyệt thật tự có đủ vân tay TLS/HTTP2, cookie (buvid, b_nut...) và header như
người dùng thường, nên qua được những lần chặn theo danh tính. Hồ sơ trình duyệt riêng nằm ở `data/bilibili-browser/`
(không đụng hồ sơ Edge/Chrome của người dùng), giữ cookie giữa các lần để trông như một khách quay lại. Mỗi lần gọi mở
một tiến trình trình duyệt rồi đóng ngay; chỉ một lần tại một thời điểm.

Chỉ nhận API do server tự dựng (api.bilibili.com) và trang do server chọn (space.bilibili.com/<mã số> hoặc
www.bilibili.com); không nhận URL từ người dùng. Tắt bằng BILIBILI_BROWSER=0, chọn trình duyệt bằng CHROME_PATH.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse

from backend.config import DATA_DIR

BROWSER_ENABLED = os.environ.get("BILIBILI_BROWSER", "1") != "0"
PROFILE_DIR = Path(os.environ.get("BILIBILI_BROWSER_DIR") or DATA_DIR / "bilibili-browser")
START_TIMEOUT = 20      # giây chờ trình duyệt mở cổng điều khiển
PAGE_TIMEOUT = 25       # giây chờ trang tải xong
SETTLE_SECONDS = 2.0    # để script của trang kịp đặt cookie (buvid, b_nut...)

_lock = threading.Lock()

# Chạy trong trang: nếu chưa có buvid3 thì xin mã thiết bị như trang Bilibili làm, rồi gọi API bằng cookie của trình duyệt
_PAGE_SCRIPT = """(async () => {
  const get = async (u) => (await fetch(u, {credentials: 'include'})).text();
  try {
    if (!document.cookie.includes('buvid3=')) {
      const ids = JSON.parse(await get('https://api.bilibili.com/x/frontend/finger/spi'));
      if (ids.code === 0 && ids.data) {
        const exp = '; domain=.bilibili.com; path=/; max-age=31536000';
        document.cookie = 'buvid3=' + ids.data.b_3 + exp;
        document.cookie = 'buvid4=' + ids.data.b_4 + exp;
      }
    }
    return await get(__API__);
  } catch (e) {
    return JSON.stringify({code: -1, message: String(e)});
  }
})()"""

_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def find_browser() -> str | None:
    env = os.environ.get("CHROME_PATH")
    if env and Path(env).is_file():
        return env
    for c in _CANDIDATES:
        if Path(c).is_file():
            return c
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def available() -> bool:
    return BROWSER_ENABLED and find_browser() is not None


def page_for(api_url: str) -> str:
    """Trang gốc (origin www.bilibili.com) để gọi API từ trong đó. Cố ý dùng một tệp tĩnh nhẹ: trang chủ/trang kênh
    tự bắn hàng chục yêu cầu tới Bilibili ngay lúc tải, tạo đợt dồn khiến chính ta bị 412."""
    return "https://www.bilibili.com/robots.txt"


class _CDP:
    """Máy khách Chrome DevTools tối thiểu qua WebSocket (gói `websockets`, có sẵn cùng uvicorn)."""

    def __init__(self, url: str):
        from websockets.sync.client import connect

        self.ws = connect(url, max_size=32 * 1024 * 1024, open_timeout=10)
        self.n = 0

    def call(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 30) -> dict:
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        self.ws.send(json.dumps(msg))
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise RuntimeError(f"Trình duyệt không trả lời ({method})")
            try:
                raw = self.ws.recv(timeout=left)
            except TimeoutError:
                raise RuntimeError(f"Trình duyệt không trả lời ({method})") from None
            m = json.loads(raw)
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(str(m["error"].get("message") or m["error"]))
                return m.get("result") or {}

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


def _read_port(profile: Path, proc: subprocess.Popen) -> tuple:
    """(cổng, đường dẫn WebSocket của trình duyệt) từ tệp DevToolsActivePort do trình duyệt ghi."""
    f = profile / "DevToolsActivePort"
    deadline = time.time() + START_TIMEOUT
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("Trình duyệt thoát ngay khi mở")
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
            if len(lines) >= 2 and lines[0].isdigit():
                return int(lines[0]), lines[1]
        except OSError:
            pass
        time.sleep(0.2)
    raise RuntimeError("Trình duyệt không mở được cổng điều khiển")


def fetch_json(api_url: str, page_url: str | None = None) -> dict:
    """Gọi `api_url` từ trong một trang Bilibili thật và trả JSON đã parse (cả khi `code` khác 0). Lỗi thì RuntimeError."""
    host = urlparse(api_url).hostname or ""
    if host != "api.bilibili.com":
        raise RuntimeError("Chỉ gọi api.bilibili.com")
    exe = find_browser()
    if not (BROWSER_ENABLED and exe):
        raise RuntimeError("Không có trình duyệt để giả lập")
    page = page_url or page_for(api_url)
    with _lock:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            (PROFILE_DIR / "DevToolsActivePort").unlink()
        except OSError:
            pass
        flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                 "--mute-audio", "--lang=vi", "--window-size=1280,800", "--remote-debugging-port=0",
                 f"--user-data-dir={PROFILE_DIR}", "about:blank"]
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        proc = subprocess.Popen([exe, *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        cdp = None
        try:
            port, path = _read_port(PROFILE_DIR, proc)
            cdp = _CDP(f"ws://127.0.0.1:{port}{path}")
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            sid = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            cdp.call("Page.enable", session=sid)
            cdp.call("Page.navigate", {"url": page}, session=sid, timeout=PAGE_TIMEOUT)
            deadline = time.time() + PAGE_TIMEOUT
            while time.time() < deadline:
                r = cdp.call("Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True}, session=sid)
                if (r.get("result") or {}).get("value") == "complete":
                    break
                time.sleep(0.4)
            time.sleep(SETTLE_SECONDS)
            expr = _PAGE_SCRIPT.replace("__API__", json.dumps(api_url))
            # Hồ sơ mới chưa có cookie nên lần đầu có thể bị từ chối; cookie do chính trang vừa đặt, thử lại một lần
            text = None
            for attempt in range(2):
                r = cdp.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True},
                             session=sid, timeout=30)
                text = (r.get("result") or {}).get("value")
                try:
                    data = json.loads(text)
                except (TypeError, ValueError):
                    data = None
                if isinstance(data, dict) and data.get("code") != -1:
                    return data
                time.sleep(6.0)
            raise RuntimeError(f"Trình duyệt không nhận được JSON (có thể vẫn bị chặn): {str(text)[:120]!r}")
        finally:
            if cdp:
                try:
                    cdp.call("Browser.close", timeout=3)
                except Exception:
                    pass
                cdp.close()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
