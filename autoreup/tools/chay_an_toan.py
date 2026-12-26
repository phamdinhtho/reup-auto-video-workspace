"""Chạy AutoReup và tự nạp code mới, nhưng CHỈ KHI MÁY RẢNH (28/11/2026, thay `uvicorn --reload` trong run-windows.bat).

`--reload` khởi động lại server NGAY khi một file .py đổi, cắt luôn việc đang chạy (quy trình đang dịch, việc đăng bài, việc lịch: sáng 26/11/2026
có 16 lần chạy tầng Xử lý lỗi "Server đã khởi động lại khi việc đang chạy"). Bộ canh này:
1. chạy server KHÔNG `--reload` (một tiến trình con, nhóm tiến trình riêng);
2. cứ NHIP giây chụp giờ sửa của mọi file .py trong `backend/` (không xem `tests/`, `tools/`: không ảnh hưởng server đang chạy);
3. thấy đổi thì đợi code đứng yên LANG giây (đang sửa nhiều file), rồi hỏi `GET /api/he-thong/ban` (he_thong/services/nap_lai.py) mỗi HOI giây;
   rảnh hai lần liền mới khởi động lại; đang bận thì in ra việc đang chạy và đợi tiếp;
4. dừng server ÊM: gửi Ctrl+Break (Windows) / SIGINT để uvicorn chạy đủ bước tắt của `lifespan` (đóng trình duyệt chung...), quá DUNG_TOI_DA giây mới giết.
Server tự thoát (lỗi cú pháp lúc nạp, cổng đã bị chiếm...) thì sửa code xong sẽ chạy lại ngay. Ctrl+C ở cửa sổ này dừng cả server;
stop-windows.bat dừng từ cửa sổ khác bằng file báo dừng (`file_dung`), cũng êm như Ctrl+C.

Biến môi trường: NAP_LAI_CHO_TOI_DA = số giây chờ máy rảnh tối đa rồi vẫn nạp (mặc định 0 = chờ mãi). Chỉ dùng thư viện chuẩn.
Cách gọi: python tools/chay_an_toan.py [--host 127.0.0.1] [--port 8000] [--app backend.dev:app]"""

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.request

GOC = Path(__file__).resolve().parent.parent
NHIP = 1.5                 # giây giữa hai lần chụp file
LANG = 3.0                 # code phải đứng yên chừng này giây mới tính là sửa xong
HOI = 5.0                  # giây giữa hai lần hỏi máy có bận không
RANH_LIEN = 2              # số lần liền báo rảnh mới khởi động lại (tránh trúng khe giữa hai việc)
DUNG_TOI_DA = 45.0         # giây chờ server tắt êm trước khi giết
WINDOWS = os.name == "nt"


def chup(thu_muc: Path) -> dict:
    """{đường dẫn: giờ sửa (ns)} của mọi file .py trong thư mục, bỏ __pycache__. File đang bị ghi dở / vừa xoá thì bỏ qua."""
    ra = {}
    for p in thu_muc.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        try:
            ra[str(p)] = p.stat().st_mtime_ns
        except OSError:
            pass
    return ra


def khac(cu: dict, moi: dict) -> list:
    """Các file thêm, xoá hoặc sửa giữa hai lần chụp (đã sắp xếp)."""
    return sorted(k for k in cu.keys() | moi.keys() if cu.get(k) != moi.get(k))


def hoi_ban(url: str, cho: float = 10.0) -> tuple:
    """(True | False | None, [việc đang chạy]); None = không hỏi được (server đang khởi động, treo, hay bản cũ chưa có đường dẫn này)."""
    try:
        with urllib.request.urlopen(url, timeout=cho) as r:
            d = json.loads(r.read().decode("utf-8"))
        return bool(d.get("ban")), list(d.get("viec") or [])
    except Exception as e:
        return None, [f"không hỏi được server ({type(e).__name__})"]


class BoCanh:
    """Trạng thái của bộ canh, tách khỏi vòng lặp để test được: `buoc(bay_gio, doi, con_song, hoi)` trả việc cần làm ("" | "chay" | "nap_lai")."""

    def __init__(self, cho_toi_da: float = 0.0):
        self.cho_toi_da = cho_toi_da
        self.cho_tu = None            # lúc thấy code đổi lần đầu mà chưa nạp
        self.doi_cuoi = 0.0           # lúc code đổi gần nhất
        self.file = set()
        self.hoi_cuoi = 0.0
        self.ranh = 0
        self.viec_da_in = None

    def thay_doi(self, bay_gio: float, file: list) -> None:
        if file:
            self.cho_tu = self.cho_tu or bay_gio
            self.doi_cuoi = bay_gio
            self.file.update(file)
            self.ranh = 0

    def buoc(self, bay_gio: float, con_song: bool, hoi) -> str:
        if self.cho_tu is None or bay_gio - self.doi_cuoi < LANG:
            return ""
        if not con_song:                                   # server đã dừng (lỗi lúc nạp...): chạy lại ngay, không cần hỏi
            return "chay"
        if self.cho_toi_da and bay_gio - self.cho_tu >= self.cho_toi_da:
            in_ra(f"Đã chờ máy rảnh {int(bay_gio - self.cho_tu)} giây (NAP_LAI_CHO_TOI_DA): nạp code mới dù việc đang chạy sẽ bị cắt.")
            return "nap_lai"
        if bay_gio - self.hoi_cuoi < HOI:
            return ""
        self.hoi_cuoi = bay_gio
        ban, viec = hoi()
        if ban is False:
            self.ranh += 1
            return "nap_lai" if self.ranh >= RANH_LIEN else ""
        self.ranh = 0
        if viec != self.viec_da_in:
            self.viec_da_in = viec
            in_ra("Có code mới, chờ máy rảnh để nạp lại: " + "; ".join(viec[:4]) + (f" (+{len(viec) - 4})" if len(viec) > 4 else ""))
        return ""

    def da_nap(self) -> None:
        self.cho_tu, self.file, self.ranh, self.viec_da_in = None, set(), 0, None


def file_dung(cong) -> Path:
    """File báo dừng: tools/dung_ca_hai.py (stop-windows.bat) tạo ra, bộ canh đang chạy cổng đó thấy thì xoá file, dừng server êm rồi thoát."""
    return GOC / f".dung-{cong}"


def in_ra(chu: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [nạp code] {chu}", flush=True)


def khoi_dong(lenh: list) -> subprocess.Popen:
    in_ra("Khởi động server: " + " ".join(lenh[1:]))
    co = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0     # Ctrl+Break chỉ tới server, Ctrl+C của cửa sổ chỉ tới bộ canh (bộ canh chuyển tiếp)
    return subprocess.Popen(lenh, cwd=str(GOC), creationflags=co)


def dung(p: subprocess.Popen) -> None:
    """Dừng server êm (uvicorn bắt Ctrl+Break / SIGINT rồi chạy bước tắt của lifespan), quá DUNG_TOI_DA giây thì giết."""
    if p.poll() is not None:
        return
    try:
        p.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
    except Exception:
        pass
    try:
        p.wait(DUNG_TOI_DA)
    except subprocess.TimeoutExpired:
        in_ra(f"Server không tắt sau {int(DUNG_TOI_DA)} giây: buộc dừng.")
        p.kill()
        p.wait()


def main() -> int:
    ap = argparse.ArgumentParser(description="Chạy AutoReup, tự nạp code mới khi máy rảnh.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", default="8000")
    ap.add_argument("--app", default="backend.dev:app")
    a = ap.parse_args()
    lenh = [sys.executable, "-m", "uvicorn", a.app, "--host", a.host, "--port", str(a.port)]
    url = f"http://{a.host}:{a.port}/api/he-thong/ban"
    try:
        cho_toi_da = float(os.environ.get("NAP_LAI_CHO_TOI_DA") or 0)
    except ValueError:
        cho_toi_da = 0.0
    canh = BoCanh(cho_toi_da)
    thu_muc = GOC / "backend"
    anh = chup(thu_muc)
    bao_tat = file_dung(a.port)
    bao_tat.unlink(missing_ok=True)                        # file sót của lần trước không được tắt server vừa mở
    p = khoi_dong(lenh)
    in_ra(f"Đang canh {len(anh)} file .py trong backend/: sửa code thì server tự nạp lại khi KHÔNG có việc nào đang chạy.")
    bao_dung = False
    try:
        while True:
            time.sleep(NHIP)
            if bao_tat.exists():
                bao_tat.unlink(missing_ok=True)
                in_ra("Nhận lệnh tắt từ stop-windows.bat: đang dừng server...")
                dung(p)
                return 0
            bay_gio = time.time()
            con_song = p.poll() is None
            if not con_song and not bao_dung:
                bao_dung = True
                in_ra(f"Server đã dừng (mã {p.returncode}). Sửa code xong sẽ tự chạy lại; hoặc bấm Ctrl+C rồi chạy lại run-windows.bat.")
            moi = chup(thu_muc)
            doi = khac(anh, moi)
            if doi:
                anh = moi
                if canh.cho_tu is None:
                    in_ra(f"Thấy code đổi: {', '.join(Path(f).name for f in doi[:5])}" + (f" (+{len(doi) - 5})" if len(doi) > 5 else ""))
                canh.thay_doi(bay_gio, doi)
            viec = canh.buoc(bay_gio, con_song, lambda: hoi_ban(url))
            if viec:
                n = len(canh.file)
                in_ra(f"Nạp code mới ({n} file đổi)." if viec == "nap_lai" else f"Chạy lại server với code mới ({n} file đổi).")
                dung(p)
                canh.da_nap()
                p = khoi_dong(lenh)
                bao_dung = False
    except KeyboardInterrupt:
        in_ra("Đang dừng server...")
        dung(p)
        return 0


if __name__ == "__main__":
    sys.exit(main())
