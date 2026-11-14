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

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

BAT_TRINH_DUYET_BILIBILI = os.environ.get("BILIBILI_BROWSER", "1") != "0"
THU_MUC_HO_SO_BILIBILI = Path(os.environ.get("BILIBILI_BROWSER_DIR") or THU_MUC_DU_LIEU / "bilibili-browser")
CHO_MO_CONG_DIEU_KHIEN = 20
CHO_TAI_TRANG = 25
CHO_ON_DINH_COOKIE = 2.0

_KHOA_TRINH_DUYET = threading.Lock()

# Chạy trong trang: nếu chưa có buvid3 thì xin mã thiết bị như trang Bilibili làm, rồi gọi API bằng cookie của trình duyệt
_KICH_BAN_TRONG_TRANG = """(async () => {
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

_DUONG_DAN_TRINH_DUYET = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def tim_trinh_duyet() -> str | None:
    duong_dan_moi_truong = os.environ.get("CHROME_PATH")
    if duong_dan_moi_truong and Path(duong_dan_moi_truong).is_file():
        return duong_dan_moi_truong
    for ung_vien in _DUONG_DAN_TRINH_DUYET:
        if Path(ung_vien).is_file():
            return ung_vien
    for ten_lenh in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chrome"):
        duong_dan = shutil.which(ten_lenh)
        if duong_dan:
            return duong_dan
    return None


def co_trinh_duyet() -> bool:
    return BAT_TRINH_DUYET_BILIBILI and tim_trinh_duyet() is not None


def trang_goc_bilibili(lien_ket_api: str) -> str:
    """Trang gốc (origin www.bilibili.com) để gọi API từ trong đó. Cố ý dùng một tệp tĩnh nhẹ: trang chủ/trang kênh
    tự bắn hàng chục yêu cầu tới Bilibili ngay lúc tải, tạo đợt dồn khiến chính ta bị 412."""
    return "https://www.bilibili.com/robots.txt"


SU_KIEN_TOI_DA = 200


class _KhachDevTools:
    """Máy khách Chrome DevTools tối thiểu qua WebSocket (gói `websockets`, có sẵn cùng uvicorn)."""

    def __init__(self, url: str):
        from websockets.sync.client import connect

        self.ws = connect(url, max_size=32 * 1024 * 1024, open_timeout=10)
        self.n = 0
        self.su_kien: list = []                      # sự kiện DevTools (có `method`, không phải phản hồi lệnh) đã nhận mà chưa ai lấy; giữ tối đa `SU_KIEN_TOI_DA` cái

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
            self._giu_su_kien(m)

    def _giu_su_kien(self, m: dict) -> None:
        if "method" in m:
            self.su_kien.append(m)
            del self.su_kien[:-SU_KIEN_TOI_DA]

    def xoa_su_kien(self, method: str | None = None) -> None:
        """Bỏ các sự kiện đã nhận (chỉ loại `method` nếu truyền): gọi TRƯỚC thao tác sinh ra sự kiện cần chờ, để không nhầm với sự kiện cũ."""
        self.su_kien[:] = [m for m in self.su_kien if method and m.get("method") != method]

    def cho_su_kien(self, method: str, timeout: float = 8.0) -> dict | None:
        """Chờ sự kiện `method` (ví dụ `Page.fileChooserOpened` sau khi bấm nút chọn file đã bật `Page.setInterceptFileChooserDialog`); trả `params`, hết giờ thì None.
        `call()` chỉ trả phản hồi của lệnh nên các sự kiện đến xen kẽ được giữ lại ở `su_kien` cho hàm này lấy."""
        han = time.time() + timeout
        while True:
            for i, m in enumerate(self.su_kien):
                if m.get("method") == method:
                    del self.su_kien[i]
                    return m.get("params") or {}
            con = han - time.time()
            if con <= 0:
                return None
            try:
                raw = self.ws.recv(timeout=min(con, 1.0))
            except TimeoutError:
                continue
            self._giu_su_kien(json.loads(raw))

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


def _doc_cong_dieu_khien(thu_muc_ho_so: Path, tien_trinh: subprocess.Popen) -> tuple:
    """(cổng, đường dẫn WebSocket của trình duyệt) từ tệp DevToolsActivePort do trình duyệt ghi."""
    tep_cong = thu_muc_ho_so / "DevToolsActivePort"
    han_cho = time.time() + CHO_MO_CONG_DIEU_KHIEN
    while time.time() < han_cho:
        if tien_trinh.poll() is not None:
            raise RuntimeError("Trình duyệt thoát ngay khi mở")
        try:
            cac_dong = tep_cong.read_text(encoding="utf-8").splitlines()
            if len(cac_dong) >= 2 and cac_dong[0].isdigit():
                return int(cac_dong[0]), cac_dong[1]
        except OSError:
            pass
        time.sleep(0.2)
    raise RuntimeError("Trình duyệt không mở được cổng điều khiển")


def goi_api_trong_trinh_duyet(lien_ket_api: str, lien_ket_trang: str | None = None) -> dict:
    """Gọi `api_url` từ trong một trang Bilibili thật và trả JSON đã parse (cả khi `code` khác 0). Lỗi thì RuntimeError."""
    ten_mien = urlparse(lien_ket_api).hostname or ""
    if ten_mien != "api.bilibili.com":
        raise RuntimeError("Chỉ gọi api.bilibili.com")
    duong_dan_trinh_duyet = tim_trinh_duyet()
    if not (BAT_TRINH_DUYET_BILIBILI and duong_dan_trinh_duyet):
        raise RuntimeError("Không có trình duyệt để giả lập")
    trang = lien_ket_trang or trang_goc_bilibili(lien_ket_api)
    with _KHOA_TRINH_DUYET:
        THU_MUC_HO_SO_BILIBILI.mkdir(parents=True, exist_ok=True)
        try:
            (THU_MUC_HO_SO_BILIBILI / "DevToolsActivePort").unlink()
        except OSError:
            pass
        flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                 "--mute-audio", "--lang=vi", "--window-size=1280,800", "--remote-debugging-port=0",
                 f"--user-data-dir={THU_MUC_HO_SO_BILIBILI}", "about:blank"]
        tuy_chon_tien_trinh = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        tien_trinh = subprocess.Popen([duong_dan_trinh_duyet, *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **tuy_chon_tien_trinh)
        devtools = None
        try:
            cong, duong_dan_ws = _doc_cong_dieu_khien(THU_MUC_HO_SO_BILIBILI, tien_trinh)
            devtools = _KhachDevTools(f"ws://127.0.0.1:{cong}{duong_dan_ws}")
            ma_dich = devtools.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            phien = devtools.call("Target.attachToTarget", {"targetId": ma_dich, "flatten": True})["sessionId"]
            devtools.call("Page.enable", session=phien)
            devtools.call("Page.navigate", {"url": trang}, session=phien, timeout=CHO_TAI_TRANG)
            han_cho_trang = time.time() + CHO_TAI_TRANG
            while time.time() < han_cho_trang:
                phan_hoi = devtools.call("Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True}, session=phien)
                if (phan_hoi.get("result") or {}).get("value") == "complete":
                    break
                time.sleep(0.4)
            time.sleep(CHO_ON_DINH_COOKIE)
            bieu_thuc = _KICH_BAN_TRONG_TRANG.replace("__API__", json.dumps(lien_ket_api))
            # Hồ sơ mới chưa có cookie nên lần đầu có thể bị từ chối; cookie do chính trang vừa đặt, thử lại một lần
            van_ban = None
            for lan_thu in range(2):
                phan_hoi = devtools.call("Runtime.evaluate", {"expression": bieu_thuc, "awaitPromise": True, "returnByValue": True},
                                         session=phien, timeout=30)
                van_ban = (phan_hoi.get("result") or {}).get("value")
                try:
                    du_lieu = json.loads(van_ban)
                except (TypeError, ValueError):
                    du_lieu = None
                if isinstance(du_lieu, dict) and du_lieu.get("code") != -1:
                    return du_lieu
                time.sleep(6.0)
            raise RuntimeError(f"Trình duyệt không nhận được JSON (có thể vẫn bị chặn): {str(van_ban)[:120]!r}")
        finally:
            if devtools:
                try:
                    devtools.call("Browser.close", timeout=3)
                except Exception:
                    pass
                devtools.close()
            try:
                tien_trinh.wait(timeout=5)
            except Exception:
                tien_trinh.kill()
