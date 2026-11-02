"""Đồng bộ dữ liệu NHẸ lên Firebase Realtime Database qua REST (chỉ thư viện chuẩn, không thêm gói).

File JSON cục bộ vẫn là nguồn chính (app chạy được khi mất mạng). Mỗi lần `luu_tru.ghi_json` ghi xong một file nằm trong
danh sách trắng `CAC_NUT`, file đó được xếp hàng (giãn `TRE_GHI` giây, gộp các lần ghi liên tiếp) rồi một luồng nền gửi NGUYÊN
VĂN nội dung file lên `<gốc>/<nút>` dưới dạng chuỗi JSON (Firebase bỏ mảng rỗng và giá trị null nên không lưu theo cấu trúc),
kèm `<gốc>/_meta/<nút>` rất nhỏ ({updated_at, may, bytes}) để trình duyệt lắng nghe thời gian thực mà không tải cả dữ liệu.
Lúc khởi động `keo_ve_khi_khoi_dong` so `_meta` với file cục bộ: bản trên Firebase mới hơn thì chép về (giữ bản cũ ở
`<tên>.truoc-firebase`), bản cục bộ mới hơn hoặc Firebase còn trống thì đẩy lên.

KHÔNG bao giờ đồng bộ: cookie, khoá API (`translate.json`), phiên AI web, hồ sơ đăng nhập, video, trạng thái chống chặn.
Mặc định TẮT; bật bằng `data/firebase.json` ({"url": "https://<dự án>-default-rtdb.<vùng>.firebasedatabase.app", "root": "autoreup"})
hoặc biến `FIREBASE_DB_URL`; `FIREBASE_SYNC=0` tắt hẳn. Chỉ nhận địa chỉ https của Firebase (hoặc http cổng cục bộ cho test)."""

import json
import logging
import os
from pathlib import Path
import re
import socket
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from backend.cau_hinh import THU_MUC_DU_LIEU

nhat_ky = logging.getLogger("autoreup.firebase")

TEN_FILE_CAU_HINH = "firebase.json"
GOC_MAC_DINH = "autoreup"
# Danh sách trắng theo tên file trong thư mục data/ -> nút trên Firebase. Chỉ mục Kho (library/index.json) xử lý riêng.
CAC_NUT = {
    "profiles.json": "profiles",
    "workflows.json": "workflows",
    "schedule.json": "schedule",
    "dich_dang.json": "dich_dang",
    "studio.json": "studio",
}
NUT_CHI_MUC = "kho_chi_muc"
TAT_CA_NUT = (*CAC_NUT.values(), NUT_CHI_MUC)
TRE_GHI = float(os.environ.get("FIREBASE_DELAY") or 3)       # giây: gộp các lần ghi liên tiếp của cùng một file
HAN_CHO = 10                                                  # giây cho mỗi lời gọi mạng
KICH_THUOC_TOI_DA = 8 * 1024 * 1024                          # Firebase giới hạn 10 MB mỗi lần ghi
SO_LAN_THU_TOI_DA = 8
LECH_DONG_HO_MS = 2000                                        # chênh dưới mức này coi là cùng thời điểm
HOST_FIREBASE = (".firebasedatabase.app", ".firebaseio.com")

MAY = re.sub(r"[^A-Za-z0-9_.-]", "-", socket.gethostname())[:40] or "may"

_dieu_kien = threading.Condition()
_cho: dict = {}                    # nút -> {"path": Path, "den": thời điểm gửi, "lan": số lần đã thử lỗi}
_luong: threading.Thread | None = None
_dang_gui = 0                      # số lần gửi đang chạy dở (luồng nền đã lấy việc ra khỏi hàng nhưng chưa xong)
_trang_thai = {"lan_cuoi": None, "so_lan_gui": 0, "loi": None, "loi_luc": None, "keo_ve": None}


class LoiFirebase(Exception):
    """Lỗi mạng hoặc phản hồi bất thường từ Firebase (không bao giờ được làm hỏng việc lưu file cục bộ)."""


def _cau_hinh():
    """Trả {"url", "root"} hoặc None khi tắt/chưa cấu hình/địa chỉ không hợp lệ."""
    if os.environ.get("FIREBASE_SYNC") == "0":
        return None
    url, goc = os.environ.get("FIREBASE_DB_URL"), None
    if not url:
        try:
            noi_dung = json.loads((THU_MUC_DU_LIEU / TEN_FILE_CAU_HINH).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(noi_dung, dict) or noi_dung.get("enabled") is False:
            return None
        url, goc = noi_dung.get("url"), noi_dung.get("root")
    if not isinstance(url, str):
        return None
    url = url.strip().rstrip("/")
    phan = urlparse(url)
    host = phan.hostname or ""
    if phan.username or phan.password or phan.query or phan.fragment or phan.path not in ("", "/"):
        return None
    cuc_bo = phan.scheme == "http" and host in ("127.0.0.1", "localhost") and phan.port
    firebase = phan.scheme == "https" and not phan.port and host.endswith(HOST_FIREBASE)
    if not (cuc_bo or firebase):
        return None
    goc = goc or os.environ.get("FIREBASE_ROOT") or GOC_MAC_DINH
    if not isinstance(goc, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", goc):
        return None
    return {"url": url, "root": goc}


def dang_bat() -> bool:
    return _cau_hinh() is not None


def _nut_cua(duong_dan):
    """Nút Firebase của một file, hoặc None nếu file không nằm trong danh sách trắng. Chỉ nhận file ngay trong data/
    (và library/index.json), nên test ghi vào thư mục tạm không bao giờ bị đẩy đi."""
    try:
        p = Path(duong_dan).resolve()
        thu_muc_data = THU_MUC_DU_LIEU.resolve()
        thu_muc_kho = Path(os.environ.get("LIBRARY_DIR") or THU_MUC_DU_LIEU / "library").resolve()
    except OSError:
        return None
    if p.parent == thu_muc_data and p.name in CAC_NUT:
        return CAC_NUT[p.name]
    if p.parent == thu_muc_kho and p.name == "index.json":
        return NUT_CHI_MUC
    return None


def _duong_dan_cua_nut(nut: str) -> Path:
    if nut == NUT_CHI_MUC:
        return Path(os.environ.get("LIBRARY_DIR") or THU_MUC_DU_LIEU / "library") / "index.json"
    return THU_MUC_DU_LIEU / next(ten for ten, n in CAC_NUT.items() if n == nut)


def _goi(cau_hinh, phuong_thuc: str, duong: str, du_lieu=None):
    """Một lời gọi REST tới `<url>/<duong>.json`; trả JSON đã giải mã (None khi nút trống)."""
    dia_chi = f"{cau_hinh['url']}/{duong}.json"
    than = None if du_lieu is None else json.dumps(du_lieu, ensure_ascii=False).encode("utf-8")
    yeu_cau = Request(dia_chi, data=than, method=phuong_thuc, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urlopen(yeu_cau, timeout=HAN_CHO) as phan_hoi:
            noi_dung = phan_hoi.read().decode("utf-8")
    except HTTPError as loi:
        ma = loi.code
        loi.close()
        raise LoiFirebase(f"Firebase trả {ma} ({duong})") from None
    except (URLError, OSError, TimeoutError) as loi:
        raise LoiFirebase(f"Không kết nối được Firebase: {type(loi).__name__}") from None
    try:
        return json.loads(noi_dung) if noi_dung.strip() else None
    except ValueError:
        raise LoiFirebase("Firebase trả dữ liệu không phải JSON") from None


def _day_len(cau_hinh, nut: str, duong_dan: Path) -> None:
    try:
        van_ban = duong_dan.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    if len(van_ban.encode("utf-8")) > KICH_THUOC_TOI_DA:
        raise LoiFirebase(f"File {duong_dan.name} quá lớn để đồng bộ")
    json.loads(van_ban)   # không đẩy file hỏng dở lên làm hỏng bản trên mạng
    bay_gio = int(time.time() * 1000)
    kich_thuoc = len(van_ban.encode("utf-8"))
    # Ghi nhiều đường dẫn trong MỘT lời gọi: dữ liệu và _meta cùng đổi hoặc cùng không đổi
    _goi(cau_hinh, "PATCH", cau_hinh["root"], {
        nut: {"json": van_ban, "updated_at": bay_gio, "may": MAY, "bytes": kich_thuoc},
        f"_meta/{nut}": {"updated_at": bay_gio, "may": MAY, "bytes": kich_thuoc},
    })
    _trang_thai.update(lan_cuoi=bay_gio, so_lan_gui=_trang_thai["so_lan_gui"] + 1, loi=None, loi_luc=None)


def _xep_hang(nut: str, duong_dan: Path, tre: float = None) -> None:
    global _luong
    with _dieu_kien:
        if nut not in _cho:   # đã có lần gửi chờ thì giữ hạn cũ: ghi liên tục vẫn được gửi mỗi TRE_GHI giây
            _cho[nut] = {"path": duong_dan, "den": time.time() + (TRE_GHI if tre is None else tre), "lan": 0}
        if _luong is None or not _luong.is_alive():
            _luong = threading.Thread(target=_vong_ghi, name="firebase-sync", daemon=True)
            _luong.start()
        _dieu_kien.notify_all()


def sau_khi_ghi(duong_dan) -> None:
    """Gọi sau khi một file JSON vừa được ghi xong. Không bao giờ ném lỗi."""
    try:
        if _cau_hinh() is None:
            return
        nut = _nut_cua(duong_dan)
        if nut:
            _xep_hang(nut, Path(duong_dan))
    except Exception:   # noqa: BLE001 - đồng bộ là phần phụ, không được làm hỏng việc lưu
        nhat_ky.exception("Không xếp hàng được lần đồng bộ Firebase")


def _vong_ghi() -> None:
    global _dang_gui
    while True:
        with _dieu_kien:
            while True:
                bay_gio = time.time()
                den_han = [nut for nut, viec in _cho.items() if viec["den"] <= bay_gio]
                if den_han:
                    break
                gan_nhat = min((viec["den"] for viec in _cho.values()), default=None)
                _dieu_kien.wait(None if gan_nhat is None else max(0.05, gan_nhat - bay_gio))
            viec_can_lam = {nut: _cho.pop(nut) for nut in den_han}
            _dang_gui += len(viec_can_lam)
        cau_hinh = _cau_hinh()
        for nut, viec in viec_can_lam.items():
            try:
                if cau_hinh is None:
                    continue
                _day_len(cau_hinh, nut, viec["path"])
            except Exception as loi:   # noqa: BLE001
                viec["lan"] += 1
                _trang_thai.update(loi=str(loi)[:200], loi_luc=int(time.time() * 1000))
                if viec["lan"] >= SO_LAN_THU_TOI_DA:
                    nhat_ky.warning("Bỏ đồng bộ %s sau %d lần lỗi: %s", nut, viec["lan"], loi)
                    continue
                viec["den"] = time.time() + min(300, 5 * 2 ** viec["lan"])
                with _dieu_kien:
                    _cho.setdefault(nut, viec)   # đã có lần ghi mới hơn xếp hàng thì bỏ lần thử lại này
                    _dieu_kien.notify_all()
            finally:
                with _dieu_kien:
                    _dang_gui -= 1


def day_tat_ca() -> int:
    """Xếp hàng gửi NGAY mọi file trong danh sách trắng đang có trên đĩa; trả số file đã xếp."""
    if _cau_hinh() is None:
        return 0
    so = 0
    for nut in TAT_CA_NUT:
        duong_dan = _duong_dan_cua_nut(nut)
        if duong_dan.is_file():
            _xep_hang(nut, duong_dan, tre=0)
            so += 1
    return so


def _ghi_nguyen_tu(duong_dan: Path, van_ban: str) -> None:
    duong_dan.parent.mkdir(parents=True, exist_ok=True)
    file_tam = duong_dan.with_name(duong_dan.name + ".tmp")
    file_tam.write_text(van_ban, encoding="utf-8")
    os.replace(file_tam, duong_dan)


def keo_ve_khi_khoi_dong() -> dict:
    """So `_meta` trên Firebase với file cục bộ. Trả tóm tắt {"keo_ve": [...], "day_len": [...], "loi": ...}.
    Mất mạng hoặc Firebase lỗi thì dừng ngay (không chặn khởi động quá một lời gọi mạng)."""
    ket_qua = {"keo_ve": [], "day_len": [], "loi": None}
    cau_hinh = _cau_hinh()
    if cau_hinh is None:
        return ket_qua
    try:
        meta = _goi(cau_hinh, "GET", f"{cau_hinh['root']}/_meta") or {}
        if not isinstance(meta, dict):
            meta = {}
        for nut in TAT_CA_NUT:
            duong_dan = _duong_dan_cua_nut(nut)
            tren_mang = meta.get(nut) if isinstance(meta.get(nut), dict) else None
            co_file = duong_dan.is_file()
            if tren_mang is None:
                if co_file:
                    _xep_hang(nut, duong_dan, tre=0)
                    ket_qua["day_len"].append(nut)
                continue
            moc_mang = tren_mang.get("updated_at")
            if not isinstance(moc_mang, (int, float)):
                continue
            moc_may = int(duong_dan.stat().st_mtime * 1000) if co_file else 0
            if co_file and moc_may >= moc_mang - LECH_DONG_HO_MS:
                if moc_may > moc_mang + LECH_DONG_HO_MS:
                    _xep_hang(nut, duong_dan, tre=0)
                    ket_qua["day_len"].append(nut)
                continue
            nut_day_du = _goi(cau_hinh, "GET", f"{cau_hinh['root']}/{nut}")
            van_ban = nut_day_du.get("json") if isinstance(nut_day_du, dict) else None
            if not isinstance(van_ban, str):
                continue
            try:
                json.loads(van_ban)
            except ValueError:
                nhat_ky.warning("Bản %s trên Firebase không phải JSON hợp lệ, bỏ qua", nut)
                continue
            if co_file:
                try:
                    if duong_dan.read_text(encoding="utf-8") == van_ban:
                        continue
                    duong_dan.replace(duong_dan.with_name(duong_dan.name + ".truoc-firebase"))
                except OSError:
                    continue
            _ghi_nguyen_tu(duong_dan, van_ban)
            ket_qua["keo_ve"].append(nut)
    except LoiFirebase as loi:
        ket_qua["loi"] = str(loi)
        nhat_ky.warning("Đồng bộ Firebase lúc khởi động: %s", loi)
    except Exception as loi:   # noqa: BLE001
        ket_qua["loi"] = f"{type(loi).__name__}: {loi}"[:200]
        nhat_ky.exception("Đồng bộ Firebase lúc khởi động lỗi")
    _trang_thai["keo_ve"] = ket_qua
    return ket_qua


def trang_thai() -> dict:
    """Tóm tắt cho giao diện. Không trả địa chỉ đầy đủ, chỉ tên máy chủ."""
    cau_hinh = _cau_hinh()
    if cau_hinh is None:
        return {"enabled": False}
    with _dieu_kien:
        dang_cho = sorted(_cho)
    return {
        "enabled": True, "host": urlparse(cau_hinh["url"]).hostname, "root": cau_hinh["root"], "may": MAY,
        "pending": dang_cho, "last_push_at": _trang_thai["lan_cuoi"], "pushes": _trang_thai["so_lan_gui"],
        "error": _trang_thai["loi"], "error_at": _trang_thai["loi_luc"], "startup": _trang_thai["keo_ve"],
    }
