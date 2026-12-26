"""Điều khiển một Edge/Chrome THẬT qua Chrome DevTools: tìm trình duyệt trên máy, máy khách DevTools tối thiểu qua WebSocket và
đọc cổng điều khiển do trình duyệt ghi. Phần hạ tầng này dùng chung cho mọi tính năng mở cửa sổ trình duyệt thật (các AI web, đăng
bài, đăng nhập, snapwc, trình duyệt dùng chung) và cả đường dự phòng Bilibili. Không import domain nào.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import time

CHO_MO_CONG_DIEU_KHIEN = 20
SU_KIEN_TOI_DA = 200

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


class _KhachDevTools:
    """Máy khách Chrome DevTools tối thiểu qua WebSocket (gói `websockets`, có sẵn cùng uvicorn)."""

    def __init__(self, url: str):
        from websockets.sync.client import connect

        # `max_queue=None`: luồng nền của `websockets` luôn đọc hết socket. Với mặc định 16, đủ 16 sự kiện DevTools chưa ai lấy (cửa sổ đăng bài
        # giữ lại, cửa sổ AI đang rảnh, trang bật Page/Network vẫn bắn sự kiện) thì luồng đọc DỪNG, khung pong của keepalive kẹt sau các sự kiện đó,
        # sau ~40 giây thư viện tự đóng kết nối ("keepalive ping timeout", 1011) và `close()` treo thêm 10 giây vì không đọc được khung đóng.
        # Đã tái hiện 18/11/2026 bằng Edge thật (trang console.log 5 lần/giây, giữ kết nối 20 giây không đọc). Sự kiện tồn đọng nằm trong bộ nhớ
        # tới lần `call()` kế tiếp; kết nối giữ lâu chỉ có cửa sổ AI (đóng sau vài phút rảnh) và cửa sổ đăng bài (chỉ bật Page) nên không đáng kể.
        self.ws = connect(url, max_size=32 * 1024 * 1024, open_timeout=10, max_queue=None)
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

    def lay_su_kien(self, tien_to: str) -> list:
        """Lấy RA (bỏ khỏi bộ nhớ) mọi sự kiện đã nhận có `method` bắt đầu bằng `tien_to` (ví dụ "Network."), theo thứ tự đến. Không đọc thêm từ kết nối:
        sự kiện đến trong lúc các lệnh `call()` chờ phản hồi. Người gọi bật một miền sự kiện nhiều (Network) thì nên lấy đều tay, vì bộ nhớ chỉ giữ `SU_KIEN_TOI_DA` cái."""
        lay = [m for m in self.su_kien if str(m.get("method") or "").startswith(tien_to)]
        if lay:
            self.su_kien[:] = [m for m in self.su_kien if not str(m.get("method") or "").startswith(tien_to)]
        return lay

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
