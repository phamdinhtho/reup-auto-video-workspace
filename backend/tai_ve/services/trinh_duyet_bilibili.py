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
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet

BAT_TRINH_DUYET_BILIBILI = os.environ.get("BILIBILI_BROWSER", "1") != "0"
THU_MUC_HO_SO_BILIBILI = Path(os.environ.get("BILIBILI_BROWSER_DIR") or THU_MUC_DU_LIEU / "bilibili-browser")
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


def co_trinh_duyet() -> bool:
    return BAT_TRINH_DUYET_BILIBILI and dieu_khien_trinh_duyet.tim_trinh_duyet() is not None


def trang_goc_bilibili(lien_ket_api: str) -> str:
    """Trang gốc (origin www.bilibili.com) để gọi API từ trong đó. Cố ý dùng một tệp tĩnh nhẹ: trang chủ/trang kênh
    tự bắn hàng chục yêu cầu tới Bilibili ngay lúc tải, tạo đợt dồn khiến chính ta bị 412."""
    return "https://www.bilibili.com/robots.txt"


def goi_api_trong_trinh_duyet(lien_ket_api: str, lien_ket_trang: str | None = None) -> dict:
    """Gọi `api_url` từ trong một trang Bilibili thật và trả JSON đã parse (cả khi `code` khác 0). Lỗi thì RuntimeError."""
    ten_mien = urlparse(lien_ket_api).hostname or ""
    if ten_mien != "api.bilibili.com":
        raise RuntimeError("Chỉ gọi api.bilibili.com")
    duong_dan_trinh_duyet = dieu_khien_trinh_duyet.tim_trinh_duyet()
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
            cong, duong_dan_ws = dieu_khien_trinh_duyet._doc_cong_dieu_khien(THU_MUC_HO_SO_BILIBILI, tien_trinh)
            devtools = dieu_khien_trinh_duyet._KhachDevTools(f"ws://127.0.0.1:{cong}{duong_dan_ws}")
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
