"""Đồng bộ dữ liệu NHẸ lên Firebase Realtime Database qua REST (chỉ thư viện chuẩn, không thêm gói).

Có HAI chế độ. (1) BẢN SAO (mặc định khi bật): file JSON cục bộ là nguồn chính (app chạy được khi mất mạng). Mỗi lần `luu_tru.ghi_json` ghi xong một file nằm trong
danh sách trắng `CAC_NUT`, file đó được xếp hàng (giãn `TRE_GHI` giây, gộp các lần ghi liên tiếp) rồi một luồng nền gửi NGUYÊN
VĂN nội dung file lên `<gốc>/<nút>` dưới dạng chuỗi JSON (Firebase bỏ mảng rỗng và giá trị null nên không lưu theo cấu trúc),
kèm `<gốc>/_meta/<nút>` rất nhỏ ({updated_at, may, bytes}) để trình duyệt lắng nghe thời gian thực mà không tải cả dữ liệu.
Lúc khởi động `keo_ve_khi_khoi_dong` so `_meta` với file cục bộ: bản trên Firebase mới hơn thì chép về (giữ bản cũ ở
`<tên>.truoc-firebase`), bản cục bộ mới hơn hoặc Firebase còn trống thì đẩy lên.

(2) CHÍNH (`"primary": true` trong data/firebase.json hoặc `FIREBASE_PRIMARY=1`, người dùng chọn 02/11/2026): Firebase là NGUỒN THẬT
duy nhất của 6 file trên, máy KHÔNG còn file JSON của chúng. `luu_tru.doc_json`/`ghi_json` đọc/ghi một bản trong bộ nhớ (`_bo_nho`, nạp lười từ
Firebase, lúc khởi động nạp hết); ghi đi qua hàng đợi nền giãn `TRE_GHI_CHINH` giây rồi PUT lên Firebase, thất bại thì thử lại mãi (dữ liệu chỉ còn
trong RAM). Chưa nạp được từ Firebase (mất mạng) thì đọc/ghi báo 503, TUYỆT ĐỐI không coi là "trống" để khỏi ghi đè dữ liệu thật. File cục bộ cũ
được chuyển sang `data/backup/truoc-firebase/` lần nạp đầu (cục bộ mới hơn thì đẩy lên trước). Mỗi ngày tự sao lưu toàn bộ về `data/backup/`
(giữ `SO_BAN_SAO_LUU` bản) và có thể khôi phục (`khoi_phuc`); tắt server thì `xa_het` đẩy nốt hàng đợi. Chỉ giả định MỘT máy ghi (ghi sau thắng).

KHÔNG bao giờ đồng bộ: cookie, khoá API (`translate.json`), phiên AI web, hồ sơ đăng nhập, video, trạng thái chống chặn.
Mặc định TẮT; bật bằng `data/firebase.json` ({"url": "https://<dự án>-default-rtdb.<vùng>.firebasedatabase.app", "root": "autoreup"})
hoặc biến `FIREBASE_DB_URL`; `FIREBASE_SYNC=0` tắt hẳn. Chỉ nhận địa chỉ https của Firebase (hoặc http cổng cục bộ cho test)."""

import atexit
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from fastapi import HTTPException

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
HAN_CHO_NAP = 5                                               # giây cho lần nạp nút vào bộ nhớ (chặn các yêu cầu đang chờ nên ngắn hơn)
TRE_GHI_CHINH = float(os.environ.get("FIREBASE_DELAY") or 1)  # chế độ CHÍNH: giây giãn trước khi PUT (mất tối đa chừng này nếu tiến trình bị giết)
SO_BAN_SAO_LUU = 7
THU_MUC_SAO_LUU = "backup"
MAU_TEN_SAO_LUU = re.compile(r"firebase-\d{8}(?:-\d{6})?\.json")
KICH_THUOC_TOI_DA = 8 * 1024 * 1024                          # Firebase giới hạn 10 MB mỗi lần ghi
SO_LAN_THU_TOI_DA = 8
LECH_DONG_HO_MS = 2000                                        # chênh dưới mức này coi là cùng thời điểm
HOST_FIREBASE = (".firebasedatabase.app", ".firebaseio.com")

MAY = re.sub(r"[^A-Za-z0-9_.-]", "-", socket.gethostname())[:40] or "may"

_dieu_kien = threading.Condition()
_cho: dict = {}                    # nút -> {"path": Path, "den": thời điểm gửi, "lan": số lần đã thử lỗi}
_luong: threading.Thread | None = None
_khoa_bo_nho = threading.RLock()
_bo_nho: dict = {}                 # CHẾ ĐỘ CHÍNH: nút -> {"van_ban": chuỗi JSON hoặc None (chưa có dữ liệu), "phien_ban": số lần đổi}
_dang_gui = 0                      # số lần gửi đang chạy dở (luồng nền đã lấy việc ra khỏi hàng nhưng chưa xong)
_trang_thai = {"lan_cuoi": None, "so_lan_gui": 0, "loi": None, "loi_luc": None, "keo_ve": None}


class LoiFirebase(Exception):
    """Lỗi mạng hoặc phản hồi bất thường từ Firebase (không bao giờ được làm hỏng việc lưu file cục bộ)."""


_cau_hinh_nho: tuple = (None, None)   # (chữ ký, kết quả): _cau_hinh được gọi ở MỌI lần đọc/ghi JSON nên không đọc lại file cấu hình mỗi lần


def _cau_hinh():
    """Trả {"url", "root", "chinh"} hoặc None khi tắt/chưa cấu hình/địa chỉ không hợp lệ."""
    global _cau_hinh_nho
    tep = THU_MUC_DU_LIEU / TEN_FILE_CAU_HINH
    try:
        st = tep.stat()
        dau_tep = (st.st_mtime_ns, st.st_size)
    except OSError:
        dau_tep = None
    chu_ky = (str(THU_MUC_DU_LIEU), dau_tep, *(os.environ.get(k) for k in ("FIREBASE_SYNC", "FIREBASE_DB_URL", "FIREBASE_ROOT", "FIREBASE_PRIMARY")))
    if _cau_hinh_nho[0] != chu_ky:
        _cau_hinh_nho = (chu_ky, _doc_cau_hinh())
    return _cau_hinh_nho[1]


def _doc_cau_hinh():
    if os.environ.get("FIREBASE_SYNC") == "0":
        return None
    url, goc, chinh = os.environ.get("FIREBASE_DB_URL"), None, os.environ.get("FIREBASE_PRIMARY") == "1"
    if not url:
        try:
            noi_dung = json.loads((THU_MUC_DU_LIEU / TEN_FILE_CAU_HINH).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(noi_dung, dict) or noi_dung.get("enabled") is False:
            return None
        url, goc = noi_dung.get("url"), noi_dung.get("root")
        chinh = chinh or noi_dung.get("primary") is True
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
    return {"url": url, "root": goc, "chinh": chinh}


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


def _goi(cau_hinh, phuong_thuc: str, duong: str, du_lieu=None, han: float = None):
    """Một lời gọi REST tới `<url>/<duong>.json`; trả JSON đã giải mã (None khi nút trống)."""
    dia_chi = f"{cau_hinh['url']}/{duong}.json"
    than = None if du_lieu is None else json.dumps(du_lieu, ensure_ascii=False).encode("utf-8")
    yeu_cau = Request(dia_chi, data=than, method=phuong_thuc, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urlopen(yeu_cau, timeout=han or HAN_CHO) as phan_hoi:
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


def _day_len(cau_hinh, nut: str, duong_dan) -> None:
    """Gửi một nút. `duong_dan` là None (chế độ CHÍNH) thì lấy bản mới nhất trong bộ nhớ thay vì đọc file."""
    if duong_dan is None:
        with _khoa_bo_nho:
            muc = _bo_nho.get(nut)
            van_ban = muc["van_ban"] if muc else None
        if van_ban is None:
            return
    else:
        try:
            van_ban = duong_dan.read_text(encoding="utf-8")
        except FileNotFoundError:
            return
        json.loads(van_ban)   # không đẩy file hỏng dở lên làm hỏng bản trên mạng
    if len(van_ban.encode("utf-8")) > KICH_THUOC_TOI_DA:
        raise LoiFirebase(f"Nút {nut} quá lớn để đồng bộ")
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
                if viec["path"] is None:   # chế độ CHÍNH: dữ liệu chỉ còn trong RAM nên KHÔNG bao giờ bỏ cuộc
                    nhat_ky.warning("Chưa gửi được %s lên Firebase (lần %d): %s", nut, viec["lan"], loi)
                    viec["den"] = time.time() + min(60, 2 ** min(viec["lan"], 6))
                elif viec["lan"] >= SO_LAN_THU_TOI_DA:
                    nhat_ky.warning("Bỏ đồng bộ %s sau %d lần lỗi: %s", nut, viec["lan"], loi)
                    continue
                else:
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
        "enabled": True, "primary": cau_hinh["chinh"], "backups": liet_ke_sao_luu() if cau_hinh["chinh"] else [],
        "host": urlparse(cau_hinh["url"]).hostname, "root": cau_hinh["root"], "may": MAY,
        "pending": dang_cho, "last_push_at": _trang_thai["lan_cuoi"], "pushes": _trang_thai["so_lan_gui"],
        "error": _trang_thai["loi"], "error_at": _trang_thai["loi_luc"], "startup": _trang_thai["keo_ve"],
    }


# ---------------------------------------------------------------- chế độ CHÍNH: Firebase là nguồn thật, máy không giữ file
def nut_chinh(duong_dan):
    """Nút Firebase nếu file này do Firebase giữ (chế độ CHÍNH đang bật và file nằm trong danh sách trắng), ngược lại None."""
    cau_hinh = _cau_hinh()
    if cau_hinh is None or not cau_hinh["chinh"]:
        return None
    return _nut_cua(duong_dan)


def _chuyen_vao_sao_luu(duong_dan: Path) -> None:
    """File JSON cục bộ cũ không còn dùng nữa: chuyển (không xoá) sang data/backup/truoc-firebase/."""
    thu_muc = THU_MUC_DU_LIEU / THU_MUC_SAO_LUU / "truoc-firebase"
    thu_muc.mkdir(parents=True, exist_ok=True)
    shutil.move(str(duong_dan), str(thu_muc / f"{duong_dan.name}.{time.strftime('%Y%m%d-%H%M%S')}"))


def _nap_nut(nut: str, cau_hinh=None) -> None:
    """Nạp một nút từ Firebase vào bộ nhớ (một lần). Không nạp được thì ném 503 — KHÔNG BAO GIỜ coi là 'trống', vì lần ghi
    kế tiếp sẽ ghi đè dữ liệu thật bằng dữ liệu rỗng. Lần nạp đầu còn xử lý file JSON cục bộ cũ (xem `_chuyen_vao_sao_luu`)."""
    with _khoa_bo_nho:
        if nut in _bo_nho:
            return
        cau_hinh = cau_hinh or _cau_hinh()
        if cau_hinh is None:
            raise HTTPException(503, "Đồng bộ Firebase đang tắt.")
        try:
            tren_mang = _goi(cau_hinh, "GET", f"{cau_hinh['root']}/{nut}", han=HAN_CHO_NAP)
        except LoiFirebase as loi:
            raise HTTPException(503, f"Chưa nạp được dữ liệu '{nut}' từ Firebase ({loi}). Kiểm tra mạng rồi thử lại.") from None
        van_ban = tren_mang.get("json") if isinstance(tren_mang, dict) and isinstance(tren_mang.get("json"), str) else None
        moc_mang = tren_mang.get("updated_at") if isinstance(tren_mang, dict) and isinstance(tren_mang.get("updated_at"), (int, float)) else 0
        can_day = False
        duong_dan = _duong_dan_cua_nut(nut)
        if duong_dan.is_file():
            van_ban_may, hop_le = None, False
            try:
                van_ban_may = duong_dan.read_text(encoding="utf-8")
                json.loads(van_ban_may)
                hop_le = True
            except (OSError, ValueError):
                pass
            try:
                moc_may = int(duong_dan.stat().st_mtime * 1000)
            except OSError:
                moc_may = 0
            if hop_le and van_ban_may != van_ban and (van_ban is None or moc_may > moc_mang + LECH_DONG_HO_MS):
                van_ban, can_day = van_ban_may, True   # bản trên máy mới hơn (hoặc Firebase còn trống): giữ bản này và đẩy lên
            try:
                _chuyen_vao_sao_luu(duong_dan)
            except OSError as loi:
                raise HTTPException(503, f"Không chuyển được file cục bộ cũ {duong_dan.name} vào thư mục sao lưu: {loi}") from None
        _bo_nho[nut] = {"van_ban": van_ban, "phien_ban": 1}
    if can_day:
        _xep_hang(nut, None, tre=0)


def doc_chinh(nut: str):
    """Chuỗi JSON hiện tại của nút (None = chưa có dữ liệu). Ném 503 nếu chưa nạp được từ Firebase."""
    with _khoa_bo_nho:
        if nut not in _bo_nho:
            _nap_nut(nut)
        return _bo_nho[nut]["van_ban"]


def ghi_chinh(nut: str, van_ban: str) -> None:
    """Đặt chuỗi JSON mới của nút: đổi ngay trong bộ nhớ rồi xếp hàng PUT lên Firebase. Chưa nạp được nút thì 503 (không ghi mù)."""
    if len(van_ban.encode("utf-8")) > KICH_THUOC_TOI_DA:
        raise HTTPException(413, f"Dữ liệu '{nut}' quá lớn để lưu lên Firebase.")
    with _khoa_bo_nho:
        if nut not in _bo_nho:
            _nap_nut(nut)
        muc = _bo_nho[nut]
        muc["van_ban"] = van_ban
        muc["phien_ban"] += 1
    _xep_hang(nut, None, tre=TRE_GHI_CHINH)


def chu_ky_chinh(nut: str):
    """(phiên bản, độ dài) của nút trong bộ nhớ, đổi mỗi lần ghi; None nếu chưa nạp. Thay cho (mtime, size) của file."""
    with _khoa_bo_nho:
        muc = _bo_nho.get(nut)
        return None if muc is None else (muc["phien_ban"], len(muc["van_ban"] or ""))


def khoi_dong() -> dict:
    """Gọi đầu `lifespan`. Chế độ CHÍNH: nạp mọi nút vào bộ nhớ (dừng ở nút đầu tiên lỗi để khỏi chờ 6 lần khi mất mạng).
    Chế độ BẢN SAO: so sánh và kéo về như `keo_ve_khi_khoi_dong`."""
    cau_hinh = _cau_hinh()
    if cau_hinh is None:
        return {}
    if not cau_hinh["chinh"]:
        return keo_ve_khi_khoi_dong()
    ket_qua = {"nap": [], "loi": None}
    try:
        for nut in TAT_CA_NUT:
            _nap_nut(nut, cau_hinh)
            ket_qua["nap"].append(nut)
    except HTTPException as loi:
        ket_qua["loi"] = str(loi.detail)
        nhat_ky.warning("Nạp dữ liệu từ Firebase lúc khởi động: %s", loi.detail)
    _trang_thai["keo_ve"] = ket_qua
    return ket_qua


def xa_het(giay: float = 20) -> bool:
    """Đẩy nốt hàng đợi NGAY (bỏ thời gian giãn và chờ thử lại). Gọi khi tắt server vì ở chế độ CHÍNH bản mới nhất chỉ còn trong RAM."""
    han = time.time() + giay
    while time.time() < han:
        with _dieu_kien:
            if not _cho and not _dang_gui:
                return True
            for viec in _cho.values():
                viec["den"] = 0
            _dieu_kien.notify_all()
        time.sleep(0.1)
    return False


atexit.register(xa_het, 10)


# ---------------------------------------------------------------- sao lưu hằng ngày và khôi phục
def _thu_muc_sao_luu() -> Path:
    return THU_MUC_DU_LIEU / THU_MUC_SAO_LUU


def liet_ke_sao_luu() -> list:
    try:
        return sorted((t.name for t in _thu_muc_sao_luu().iterdir() if t.is_file() and MAU_TEN_SAO_LUU.fullmatch(t.name)), reverse=True)
    except OSError:
        return []


def _don_sao_luu_cu() -> None:
    for ten in liet_ke_sao_luu()[SO_BAN_SAO_LUU:]:
        try:
            (_thu_muc_sao_luu() / ten).unlink()
        except OSError:
            pass


def sao_luu(ten_tep: str = None) -> dict:
    """Ghi toàn bộ dữ liệu nhẹ ra data/backup/firebase-YYYYMMDD.json (đọc dễ, JSON thật). Nút đã nạp lấy từ bộ nhớ (mới hơn Firebase
    khi còn lần ghi chưa gửi), nút khác lấy từ Firebase."""
    cau_hinh = _cau_hinh()
    if cau_hinh is None:
        raise HTTPException(409, "Chưa bật đồng bộ Firebase.")
    tren_mang = {}
    try:
        tren_mang = _goi(cau_hinh, "GET", cau_hinh["root"], han=30) or {}
    except LoiFirebase as loi:
        nhat_ky.warning("Sao lưu: không đọc được Firebase (%s), chỉ dùng phần đã nạp trong bộ nhớ", loi)
    nut_du_lieu = {}
    for nut in TAT_CA_NUT:
        with _khoa_bo_nho:
            muc = _bo_nho.get(nut)
            van_ban = muc["van_ban"] if muc else None
        if van_ban is None and isinstance(tren_mang, dict) and isinstance(tren_mang.get(nut), dict):
            van_ban = tren_mang[nut].get("json")
        if isinstance(van_ban, str):
            try:
                nut_du_lieu[nut] = json.loads(van_ban)
            except ValueError:
                continue
    if not nut_du_lieu:
        raise HTTPException(503, "Không có dữ liệu để sao lưu (chưa nạp được từ Firebase).")
    ten = ten_tep or f"firebase-{time.strftime('%Y%m%d')}.json"
    if not MAU_TEN_SAO_LUU.fullmatch(ten):
        raise HTTPException(400, "Tên file sao lưu không hợp lệ.")
    thu_muc = _thu_muc_sao_luu()
    thu_muc.mkdir(parents=True, exist_ok=True)
    duong_dan = thu_muc / ten
    file_tam = duong_dan.with_name(duong_dan.name + ".tmp")
    file_tam.write_text(json.dumps({"app": "AutoReup", "ngay": time.strftime("%Y-%m-%dT%H:%M:%S"), "root": cau_hinh["root"], "nut": nut_du_lieu},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(file_tam, duong_dan)
    _don_sao_luu_cu()
    return {"file": ten, "nodes": sorted(nut_du_lieu), "bytes": duong_dan.stat().st_size}


def khoi_phuc(ten_tep: str) -> dict:
    """Ghi lại dữ liệu từ một bản sao lưu lên Firebase (chế độ CHÍNH). Trước đó tự chụp bản hiện tại để hoàn tác được."""
    cau_hinh = _cau_hinh()
    if cau_hinh is None or not cau_hinh["chinh"]:
        raise HTTPException(409, "Chỉ khôi phục được khi Firebase là nguồn chính.")
    if not MAU_TEN_SAO_LUU.fullmatch(ten_tep or ""):
        raise HTTPException(400, "Tên file sao lưu không hợp lệ.")
    try:
        noi_dung = json.loads((_thu_muc_sao_luu() / ten_tep).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(404, "Không thấy bản sao lưu này.") from None
    except (OSError, ValueError):
        raise HTTPException(422, "Bản sao lưu bị hỏng, không đọc được.") from None
    nut_du_lieu = noi_dung.get("nut") if isinstance(noi_dung, dict) else None
    if not isinstance(nut_du_lieu, dict) or not any(nut in nut_du_lieu for nut in TAT_CA_NUT):
        raise HTTPException(422, "File này không phải bản sao lưu của AutoReup.")
    truoc = sao_luu(time.strftime("firebase-%Y%m%d-%H%M%S.json"))
    da_khoi_phuc = []
    for nut in TAT_CA_NUT:
        if nut in nut_du_lieu:
            ghi_chinh(nut, json.dumps(nut_du_lieu[nut], ensure_ascii=False, separators=(",", ":")))
            da_khoi_phuc.append(nut)
    return {"restored": da_khoi_phuc, "before": truoc["file"]}


def start_sao_luu_hang_ngay() -> None:
    """Luồng nền: mỗi 30 phút kiểm tra, chưa có bản sao lưu của hôm nay thì tạo (`FIREBASE_BACKUP=0` để tắt)."""
    if os.environ.get("FIREBASE_BACKUP") == "0":
        return

    def vong():
        time.sleep(30)
        while True:
            try:
                cau_hinh = _cau_hinh()
                if cau_hinh and cau_hinh["chinh"] and not (_thu_muc_sao_luu() / f"firebase-{time.strftime('%Y%m%d')}.json").exists():
                    sao_luu()
            except Exception:   # noqa: BLE001 - sao lưu hỏng thì thử lại ở lượt sau, không làm sập server
                nhat_ky.exception("Sao lưu Firebase hằng ngày lỗi")
            time.sleep(1800)

    threading.Thread(target=vong, name="firebase-backup", daemon=True).start()
