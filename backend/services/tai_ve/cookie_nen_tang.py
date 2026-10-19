"""Nhập cookie qua giao diện: nhận một file cookies.txt (Netscape) chung, tách theo nền tảng vào cookies/<nền tảng>.txt.

Cookie tương đương quyền đăng nhập: chỉ ghi phía server (quyền 600), không bao giờ trả giá trị về trình duyệt,
không ghi log, không đưa vào thông báo lỗi. Chỉ trả tên nền tảng, số lượng và thời điểm cập nhật.
"""

from datetime import datetime, timezone
import os

from fastapi import HTTPException

from backend.cau_hinh import NEN_TANG
from backend.services.tai_ve.nen_tang import THU_MUC_COOKIE
from backend.services.he_thong.luu_tru import ghi_rieng_tu


KICH_THUOC_TOI_DA = 2_000_000
NEN_TANG_HO_TRO_COOKIE = [p for p in NEN_TANG if p != "Kuaishou"]   # Kuaishou chưa phân tích được nên chưa dùng cookie
# Tên miền phụ cần cho đăng nhập (YouTube lưu một phần cookie đăng nhập ở google.com)
MIEN_BO_SUNG = {"YouTube": ("google.com",)}
_HTTPONLY = "#HttpOnly_"
# Cookie chứng tỏ đã đăng nhập của từng nền tảng (để biết hạn dùng; không phải danh sách cookie cần có)
COOKIE_DANG_NHAP = {
    "Bilibili": ("SESSDATA",),
    "Douyin": ("sessionid", "sessionid_ss"),
    "TikTok": ("sessionid", "sessionid_ss"),
    "YouTube": ("__Secure-3PSID", "SAPISID", "SID"),
    "Facebook": ("xs", "c_user"),
}
SO_NGAY_SAP_HET = 7


def _phan_tich_dong(tho: str):
    """(host, dòng chuẩn hoá) nếu là một dòng cookie Netscape hợp lệ, ngược lại None."""
    dong = tho.strip("\r\n")
    if not dong.strip():
        return None
    than = dong[len(_HTTPONLY):] if dong.startswith(_HTTPONLY) else dong
    if than.startswith("#"):
        return None                      # chú thích
    cac_truong = than.split("\t")
    if len(cac_truong) != 7 or not cac_truong[0].strip() or not cac_truong[5].strip():
        return None
    if cac_truong[1] not in ("TRUE", "FALSE") or cac_truong[3] not in ("TRUE", "FALSE") or not cac_truong[4].strip().lstrip("-").isdigit():
        return None
    return cac_truong[0].strip().lstrip(".").lower(), dong


def _nen_tang_cua(may_chu: str):
    for ten in NEN_TANG_HO_TRO_COOKIE:
        cac_mien = (*NEN_TANG[ten], *MIEN_BO_SUNG.get(ten, ()))
        if any(may_chu == d or may_chu.endswith("." + d) for d in cac_mien):
            return ten
    return None


def _duong_dan_file(nen_tang: str):
    return THU_MUC_COOKIE / f"{nen_tang.lower()}.txt"


def _dem_cookie(duong_dan) -> int:
    try:
        return sum(1 for dong in duong_dan.read_text(errors="ignore").splitlines() if _phan_tich_dong(dong))
    except OSError:
        return 0


def han_dung_dang_nhap(nen_tang: str):
    """Hạn dùng (epoch giây) muộn nhất của cookie đăng nhập trong cookies/<nền tảng>.txt; None nếu không có file, không
    có cookie đăng nhập hoặc chỉ có cookie phiên (không ghi hạn)."""
    cac_ten = COOKIE_DANG_NHAP.get(nen_tang)
    duong_dan = _duong_dan_file(nen_tang)
    if not cac_ten or not duong_dan.is_file():
        return None
    tot_nhat = None
    try:
        cac_dong = duong_dan.read_text(errors="ignore").splitlines()
    except OSError:
        return None
    for dong in cac_dong:
        if not _phan_tich_dong(dong):
            continue
        than = dong[len(_HTTPONLY):] if dong.startswith(_HTTPONLY) else dong
        cac_truong = than.split("\t")
        if len(cac_truong) == 7 and cac_truong[5] in cac_ten and cac_truong[4].strip().isdigit() and int(cac_truong[4]) > 0:
            tot_nhat = max(tot_nhat or 0, int(cac_truong[4]))
    return float(tot_nhat) if tot_nhat else None


def trang_thai_nen_tang(nen_tang: str) -> dict:
    """Trạng thái cookie của một nền tảng: nguồn đang dùng (theo thứ tự ưu tiên của tuy_chon_cookie), không có giá trị."""
    khoa = nen_tang.lower()
    duong_dan = _duong_dan_file(nen_tang)
    thong_tin = {"platform": nen_tang, "source": None, "count": None, "updated_at": None, "file": duong_dan.is_file(),
                 "expires_at": None, "expired": False, "expiring_soon": False}
    if duong_dan.is_file():
        thong_tin["count"] = _dem_cookie(duong_dan)
        thong_tin["updated_at"] = datetime.fromtimestamp(duong_dan.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        han = han_dung_dang_nhap(nen_tang)
        if han:
            bay_gio = datetime.now(timezone.utc).timestamp()
            thong_tin["expires_at"] = datetime.fromtimestamp(han, timezone.utc).isoformat(timespec="seconds")
            thong_tin["expired"] = han < bay_gio
            thong_tin["expiring_soon"] = not thong_tin["expired"] and han - bay_gio < SO_NGAY_SAP_HET * 86400
    if os.environ.get(f"COOKIES_{khoa.upper()}", "").strip():
        thong_tin["source"] = "env"           # biến môi trường được ưu tiên hơn file
    elif duong_dan.is_file():
        thong_tin["source"] = "file"
    elif os.environ.get("COOKIES_FROM_BROWSER", "").strip():
        thong_tin["source"] = "browser"
    return thong_tin


def trang_thai() -> dict:
    return {
        "platforms": [trang_thai_nen_tang(p) for p in NEN_TANG_HO_TRO_COOKIE],
        "browser": os.environ.get("COOKIES_FROM_BROWSER", "").strip() or None,
    }


def nhap_cookie(van_ban: str) -> dict:
    """Tách file cookies.txt theo nền tảng và ghi đè cookie của các nền tảng có trong file."""
    if len(van_ban) > KICH_THUOC_TOI_DA:
        raise HTTPException(413, "File cookie quá lớn")
    theo_nen_tang: dict = {}
    hop_le = bi_bo = 0
    for tho in van_ban.splitlines():
        da_phan_tich = _phan_tich_dong(tho)
        if not da_phan_tich:
            continue
        hop_le += 1
        may_chu, dong = da_phan_tich
        nen_tang = _nen_tang_cua(may_chu)
        if nen_tang:
            theo_nen_tang.setdefault(nen_tang, []).append(dong)
        else:
            bi_bo += 1
    if not hop_le:
        raise HTTPException(400, "Không thấy cookie hợp lệ nào. Cần file cookies.txt định dạng Netscape (xuất bằng tiện ích như Get cookies.txt LOCALLY).")
    if not theo_nen_tang:
        raise HTTPException(422, "File không có cookie của nền tảng nào được hỗ trợ (YouTube, TikTok, Facebook, Douyin, Bilibili).")
    try:
        THU_MUC_COOKIE.mkdir(mode=0o700, exist_ok=True)
        for nen_tang, cac_dong in theo_nen_tang.items():
            duong_dan = _duong_dan_file(nen_tang)
            tam = duong_dan.with_name(duong_dan.name + ".tmp")
            ghi_rieng_tu(tam, "# Netscape HTTP Cookie File\n" + "\n".join(cac_dong) + "\n")
            os.replace(tam, duong_dan)
    except OSError:
        raise HTTPException(503, "Không ghi được thư mục cookies (kiểm tra quyền ghi).")
    return {
        "imported": {p: len(ds) for p, ds in theo_nen_tang.items()},
        "ignored": bi_bo,
        **trang_thai(),
    }


def xoa_cookie_nen_tang(nen_tang: str) -> dict:
    ten = next((p for p in NEN_TANG_HO_TRO_COOKIE if p.lower() == nen_tang.lower()), None)
    if not ten:
        raise HTTPException(404, "Không có nền tảng này")
    try:
        _duong_dan_file(ten).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        raise HTTPException(503, "Không xoá được file cookie")
    return trang_thai()


# Tên tương thích chuyển tiếp
COOKIE_TEXT_MAX = KICH_THUOC_TOI_DA
COOKIE_PLATFORMS = NEN_TANG_HO_TRO_COOKIE
COOKIE_EXTRA_DOMAINS = MIEN_BO_SUNG
LOGIN_COOKIES = COOKIE_DANG_NHAP
EXPIRY_SOON_DAYS = SO_NGAY_SAP_HET
login_expiry = han_dung_dang_nhap
platform_status = trang_thai_nen_tang
status = trang_thai
import_cookies = nhap_cookie
delete_platform = xoa_cookie_nen_tang
