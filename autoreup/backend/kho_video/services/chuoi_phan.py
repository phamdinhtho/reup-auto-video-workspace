"""Series nhiều phần ("Phần 1", "Phần 2"...) của một KÊNH NGUỒN, lưu ở hai bảng `chuoi_phan` và `chuoi_phan_muc` trong `data/autoreup.db`.

Quy tắc (người dùng chốt 11/11/2026):
- Tên gốc có số phần (Phần 1, Part 2, Tập 3, P4, 第5集...): GIỮ số phần, tên mới viết như bình thường nhưng KHÔNG mang số phần; số phần do máy
  ghép lại (`ghep_ten`, dạng "<tên series> (Phần N)": số phần ở CUỐI trong ngoặc, người dùng chốt 08/12/2026 theo công thức
  "[tình tiết gây tò mò] + [năng lực/biến cố đặc biệt] + (Phần X/Y)"; từ 20/11 tới 08/12/2026 là "Phần N - <tên series>") để mọi phần cùng một cách viết.
- Phần đầu tiên của một series gặp được thì tạo series mới (tên series = tên mới đã bỏ số phần) và lưu phần đó.
- Các phần sau của CÙNG kênh nguồn: so tên gốc (đã bỏ số phần) với các series đã có, đủ giống (`NGUONG_GIONG`) thì dùng lại TÊN SERIES và chỉ đổi
  số phần; không giống thì mở series mới. Mỗi series là một danh sách phát của kênh đó (`danh_sach_phat`).
- Một số phần chỉ có MỘT video trong một series: nếu số phần đó đã có video khác còn trong Kho thì coi là series khác (cùng tên nhưng trùng số).
Chỉ ghi nhận cho video của AutoReup đã được viết lại tên; không động tới Kho. Lỗi DB không được làm hỏng bước viết tên (người gọi bọc `try`)."""

import difflib
import re
import threading
import time
import unicodedata

from backend.database import csdl_chinh
from backend.database.luu_tru import tao_ma_moi
from backend.tai_ve.services import bilibili_nhieu_phan as bnp

NGUONG_GIONG = 0.75        # tỉ lệ giống (0..1, difflib) của hai tên gốc đã bỏ số phần mới coi là cùng một series
TEN_TOI_DA = 100           # tên video tối đa (khớp dich.META_TITLE_MAX)
TEN_NEN = 90               # cả tiêu đề (kể cả nhãn phần) NÊN trong 60–90 ký tự (Reels / Shorts, người dùng 08/12/2026): trần cho tên series AI viết, xem `ten_series_toi_da`
SO_PHAN_TOI_DA = 999
# Series của MỘT video Bilibili nhiều phần (分P, 27/11/2026): khoá `bili:<mã BV>`; các phần (và các mảnh đã chia của từng phần) vào chung một series,
# nên lúc đăng YouTube chúng vào chung một danh sách phát. Mảnh k của phần p ghi số phần `p * HE_SO_MANH + k` (số trong bảng phải khác nhau),
# nhãn hiển thị "Phần p - k/n" lấy từ tên đã ghép (`nhan_cua_phan`).
TIEN_TO_BILI = "bili:"
HE_SO_MANH = 1000
_KHOA_MAY = ("chia:", TIEN_TO_BILI)   # khoá series do máy đặt (không phải tên thật): tra đúng khoá, không tra theo độ giống tên
_khoa = threading.Lock()

_CHU_SO = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _so_trung(s: str) -> int | None:
    """Số Trung Quốc đến 999 ("十二" = 12, "二十" = 20, "一百零五" = 105) hoặc chữ số thường; không hiểu thì None."""
    s = s.strip()
    if s.isdigit():
        return int(s)
    tong, hien = 0, 0
    for c in s:
        if c in _CHU_SO:
            hien = _CHU_SO[c]
        elif c == "十":
            tong += (hien or 1) * 10
            hien = 0
        elif c == "百":
            tong += (hien or 1) * 100
            hien = 0
        else:
            return None
    return tong + hien or None


_TU_PHAN = r"(?:ph[ầa]n|part|pt|t[ậa]p|episode|ep|vol|season)"
# Thứ tự thử: nhãn do MÁY ghép trước ("<tên> (Phần 2/3)", "<tên> (Phần 1 - 2/3)"; kiểu 20/11–08/12/2026 "Phần 1 (2/3) - <tên>"), để tên series có số phần
# riêng ("Tro Tàn Cửu Châu Phần 32 (Phần 1)") đọc đúng số phần của video; rồi dạng có chữ ("Phần 2", "Part 2", "EP02", "第2集"), rồi số trần ở CUỐI tên ("(2)", "#2", "P2")
_MAU = (
    re.compile(r"\(\s*Phần\s+(\d{1,3})(?:\s*/\s*\d{1,3})?(?:\s*[-–—]\s*\d{1,3}\s*/\s*\d{1,3})?\s*\)\s*$", re.I),
    re.compile(r"^Phần\s+(\d{1,3})(?:\s*/\s*\d{1,3})?(?:\s*\(\s*\d{1,3}\s*/\s*\d{1,3}\s*\))?(?=\s*[-–—]\s*\S)", re.I),
    re.compile(r"第\s*([0-9零〇一二两兩三四五六七八九十百]{1,4})\s*[集部期话話章篇季回]"),
    re.compile(r"(?<![\w])(?:" + _TU_PHAN + r")\s*[#.:\-]?\s*(\d{1,3})(?:\s*/\s*\d{1,3})?(?!\d)", re.I),
    re.compile(r"(?<![A-Za-z0-9])P\s?(\d{1,3})(?![A-Za-z0-9])"),
    re.compile(r"[(\[【（]\s*(\d{1,3})\s*[)\]】）]\s*$"),
    re.compile(r"#\s*(\d{1,3})\s*$"),
)


def tach_phan(tieu_de) -> tuple:
    """(tên đã bỏ số phần, số phần hoặc None). Không nhận ra số phần (hoặc số ngoài 1..999) thì trả (tên nguyên văn, None).
    Chỉ cắt đúng đoạn số phần và dọn dấu nối thừa quanh nó ("A - Phần 2 | B" -> "A B")."""
    goc = unicodedata.normalize("NFC", str(tieu_de or "")).strip()
    for mau in _MAU:
        m = mau.search(goc)
        if not m:
            continue
        n = _so_trung(m.group(1))
        if n is None or not 1 <= n <= SO_PHAN_TOI_DA:
            continue
        truoc, sau = goc[:m.start()], goc[m.end():]
        truoc = re.sub(r"[\s\-–—:|·,，、.（(\[【]+$", "", truoc)
        sau = re.sub(r"^[\s\-–—:|·,，、.）)\]】]+", "", sau)
        ten = (truoc + " " + sau).strip() if truoc and sau else (truoc or sau)
        return (ten if ten else goc), n
    return goc, None


# Từ nối không được đứng cuối một tên bị cắt ("..., bản thân và" là lỗi thật 08/12/2026): cắt xong thì bỏ dần các từ này ở cuối.
_TU_NOI_CUOI = {"và", "của", "với", "cùng", "thì", "là", "mà", "để", "cho", "bị", "được", "khi", "rồi", "nhưng", "hay", "hoặc", "lẫn", "từ", "tới",
                "đến", "vào", "ra", "trong", "ngoài", "trên", "dưới", "các", "những", "một", "mỗi", "này", "nên", "vì", "do", "nếu", "càng", "đều"}
_DAU_NGAT = ",;:.!?，。；：！？|–—"


def cat_gon(ten, toi_da: int) -> str:
    """Tên gọn trong `toi_da` ký tự mà không đứt giữa ý: ưu tiên cắt ở dấu ngắt câu (phẩy, chấm...) nếu còn giữ được từ 60% độ dài, không thì ở dấu cách;
    sau đó bỏ từ nối treo ở cuối ("và", "của", "với"...) và dấu câu thừa. Tên đã đủ ngắn thì chỉ gộp khoảng trắng."""
    ten = " ".join(str(ten or "").split())
    if len(ten) <= toi_da:
        return ten
    cat = ten[:toi_da]
    dau = max(cat.rfind(c) for c in _DAU_NGAT)
    if dau >= toi_da * 0.6:
        cat = cat[:dau]
    elif (sp := cat.rfind(" ")) >= toi_da * 0.6:
        cat = cat[:sp]
    tu = cat.rstrip(" -–—:|,;.").split(" ")
    while len(tu) > 1 and tu[-1].lower().strip(",;:.") in _TU_NOI_CUOI:
        tu.pop()
    return " ".join(tu).rstrip(" -–—:|,;.(【[")


def _ghep_nhan(ten: str, nhan: str) -> str:
    """"<tên> (<nhãn>)": nhãn số phần ở CUỐI trong ngoặc (người dùng chốt 08/12/2026), tên cắt gọn (`cat_gon`) cho cả tiêu đề vừa `TEN_TOI_DA` ký tự,
    nhãn luôn giữ nguyên."""
    duoi = f" ({nhan})"
    ten = " ".join(str(ten or "").split()).strip(" -–—:|,;")
    if not ten:
        return nhan
    return cat_gon(ten, max(1, TEN_TOI_DA - len(duoi))) + duoi


def ghep_ten(ten_series: str, so_phan: int, nhan: str | None = None) -> str:
    """"<tên series> (Phần N)": số phần ở CUỐI (người dùng chốt 08/12/2026, công thức "[tình tiết gây tò mò] + [năng lực/biến cố] + (Phần X/Y)";
    20/11–08/12/2026 là "Phần N - <tên series>", trước đó "<tên series> - Phần N"). Cắt gọn tên series cho vừa `TEN_TOI_DA` ký tự, số phần luôn giữ nguyên.
    `nhan` thay nhãn mặc định: phần của video dài đã chia "Phần k/n", mảnh đã chia của video Bilibili nhiều phần "Phần p - k/n"."""
    return _ghep_nhan(ten_series, nhan or f"Phần {int(so_phan)}")


def ten_series_toi_da(nhan: str) -> int:
    """Độ dài tối đa của tên series (AI viết) để cả tiêu đề "<tên> (<nhãn>)" nằm trong `TEN_NEN` ký tự."""
    return max(40, TEN_NEN - len(f" ({nhan})"))


def phan_bilibili(item) -> tuple | None:
    """(mã BV, số phần p) nếu mục Kho là MỘT PHẦN của video Bilibili NHIỀU PHẦN (hoặc một mảnh đã chia của phần đó); None nếu không.
    Mục lưu từ 27/11/2026 có `nhieu_phan` = {bvid, p, tong} (tong = 1: đã hỏi, chỉ có một phần). Mục cũ và các mảnh chia (chép tiêu đề và link của
    phần) nhận ra bằng đuôi tiêu đề " pNN <tên phần>" mà yt-dlp chỉ thêm cho video nhiều phần; số phần lấy từ `?p=` của link, không có thì từ đuôi đó.
    Thành phẩm không tính."""
    if not isinstance(item, dict) or item.get("product"):
        return None
    np_ = item.get("nhieu_phan")
    if isinstance(np_, dict) and np_.get("bvid"):
        try:
            tong, p = int(np_.get("tong") or 0), int(np_.get("p") or 0)
        except (TypeError, ValueError):
            return None
        return (str(np_["bvid"]), p) if tong > 1 and p >= 1 else None
    if str(item.get("platform") or "").lower() != "bilibili":
        return None
    m = bnp.DUOI_TIEU_DE.search(str(item.get("title") or ""))
    bv, p = bnp.bv_va_phan(str(item.get("url") or ""))
    if not m or not bv:
        return None
    return bv, (p or int(m.group(1)))


def vi_tri_trong_video(item, goc=None) -> tuple | None:
    """(khoá video nguồn, số phần, số mảnh) nếu mục Kho chỉ là MỘT PHẦN của một video nguồn: phần của video Bilibili nhiều phần (`bili:<mã BV>`), mảnh của
    phần đó, hoặc mảnh của video dài đã chia (`chia:<mã video gốc>`). None nếu mục là cả một video. Các mục cùng khoá là cùng một video nguồn, xếp theo hai
    số sau ra đúng thứ tự xem. `goc`: mục video gốc của mảnh (nếu còn), để nhận ra số phần khi chính mảnh không còn mang nó. Thành phẩm không tính."""
    if not isinstance(item, dict) or item.get("product"):
        return None
    manh = item.get("part_of") if isinstance(item.get("part_of"), dict) else {}
    try:
        k = int(manh.get("so_phan") or 0)
    except (TypeError, ValueError):
        k = 0
    bili = phan_bilibili(item) or (phan_bilibili(goc) if goc and manh.get("source_id") else None)
    if bili:
        return f"{TIEN_TO_BILI}{bili[0]}", bili[1], k
    return (f"chia:{manh['source_id']}", 0, k) if manh.get("source_id") else None


# Nhãn do máy ghép: kiểu mới ở cuối "(Phần p - k/n)", kiểu 20/11–08/12/2026 ở đầu "Phần p (k/n) - " (đọc lại dữ liệu cũ)
_NHAN_MANH_CUOI = re.compile(r"\(\s*Phần\s+(\d+)\s*[-–—]\s*(\d+)\s*/\s*(\d+)\s*\)\s*$", re.I)
_NHAN_MANH_DAU = re.compile(r"^Phần\s+(\d+)\s*\(\s*(\d+)\s*/\s*(\d+)\s*\)\s*[-–—]", re.I)


def nhan_cua_phan(so_phan: int, ten_moi_day_du: str = "") -> str:
    """Nhãn hiển thị của một phần trong series: "Phần N", hoặc "Phần p - k/n" cho mảnh đã chia của video nhiều phần (số trong bảng >= `HE_SO_MANH`;
    lấy từ tên đã ghép, kiểu mới hay kiểu cũ đều được, không có thì "Phần p.k")."""
    so = int(so_phan or 0)
    if so < HE_SO_MANH:
        return f"Phần {so}"
    ten = " ".join(str(ten_moi_day_du or "").split())
    m = _NHAN_MANH_CUOI.search(ten) or _NHAN_MANH_DAU.match(ten)
    return f"Phần {m.group(1)} - {m.group(2)}/{m.group(3)}" if m else f"Phần {so // HE_SO_MANH}.{so % HE_SO_MANH}"


_SO_PHAN_CUOI_CU = re.compile(r"^(.*\S)\s*[-–—]\s*Phần\s+(\d{1,3}(?:\s*/\s*\d{1,3})?)$", re.I)                         # trước 20/11/2026: "<tên> - Phần N"
_SO_PHAN_DAU_CU = re.compile(r"^Phần\s+(\d{1,3})(?:\s*/\s*(\d{1,3}))?(?:\s*\(\s*(\d{1,3})\s*/\s*(\d{1,3})\s*\))?\s*[-–—]\s*(\S.*)$", re.I)   # 20/11–08/12/2026


def dua_phan_xuong_cuoi(ten) -> str:
    """Tên do máy ghép theo kiểu CŨ (còn trong bộ nhớ tên đã viết `meta_vi` của các lần chạy trước) thành kiểu mới "<tên> (Phần ...)":
    "<tên> - Phần N" (trước 20/11/2026) và "Phần N - <tên>", "Phần k/n - <tên>", "Phần p (k/n) - <tên>" (20/11–08/12/2026). Tên khác giữ nguyên văn."""
    goc = str(ten or "")
    gon = " ".join(goc.split())
    m = _SO_PHAN_DAU_CU.match(gon)
    if m:
        so, tong, k, n, phan_ten = m.groups()
        nhan = f"Phần {so}" + (f"/{tong}" if tong else "") + (f" - {k}/{n}" if k else "")
        return _ghep_nhan(phan_ten, nhan)
    m = _SO_PHAN_CUOI_CU.match(gon)
    if m:
        return _ghep_nhan(m.group(1), "Phần " + m.group(2).replace(" ", ""))
    return goc


def nhan_cuoi(ten) -> tuple | None:
    """(số phần, nhãn) nếu tên kết thúc bằng nhãn phần do máy ghép "(Phần N)", "(Phần k/n)", "(Phần p - k/n)"; None nếu không. Số phần là số ĐẦU của nhãn."""
    m = re.search(r"\(\s*(Phần\s+(\d{1,3})(?:\s*/\s*\d{1,3})?(?:\s*[-–—]\s*\d{1,3}\s*/\s*\d{1,3})?)\s*\)\s*$", " ".join(str(ten or "").split()), re.I)
    return (int(m.group(2)), " ".join(m.group(1).split())) if m else None


def tach_nhan(ten) -> tuple:
    """(tên đã bỏ nhãn phần do máy ghép, nhãn): nhãn kiểu mới ở cuối "(Phần ...)" hoặc kiểu 20/11–08/12/2026 ở đầu "Phần ... - " (nhãn trả theo cách viết
    mới, "Phần p (k/n)" thành "Phần p - k/n"). Không có nhãn thì (tên, "")."""
    gon = " ".join(str(ten or "").split())
    c = nhan_cuoi(gon)
    if c:
        return gon[:gon.rfind("(")].rstrip(" -–—|,;:"), c[1]
    m = _SO_PHAN_DAU_CU.match(gon)
    if m:
        so, tong, k, n, phan_ten = m.groups()
        return phan_ten.strip(), f"Phần {so}" + (f"/{tong}" if tong else "") + (f" - {k}/{n}" if k else "")
    return gon, ""


def _chuan(s) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    return " ".join(re.sub(r"[^\w\s]", " ", s).split())


def do_giong(a, b) -> float:
    """Tỉ lệ giống 0..1 của hai tên (đã bỏ số phần). Một tên nằm trọn trong tên kia (từ 6 ký tự) tính từ 0,9."""
    a, b = _chuan(a), _chuan(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    if min(len(a), len(b)) >= 6 and (a in b or b in a):
        r = max(r, 0.9)
    return r


def khoa_kenh(item: dict) -> str:
    """Khoá kênh nguồn của một mục Kho: nền tảng + tên kênh đã chuẩn hoá (cùng một kênh luôn ra cùng khoá, kể cả khác hoa thường)."""
    return f"{_chuan(item.get('platform'))}|{_chuan(item.get('channel'))}"


def _muc_con(muc_id: str) -> bool:
    from backend.kho_video.services import kho            # nhập muộn: tránh vòng nhập khi kho nạp sớm
    muc = kho.get_item(muc_id)
    return bool(muc) and not muc.get("excluded")          # video đã loại bỏ không còn giữ chỗ phần của nó (từ 13/12/2026 phần vào series ngay khi lưu, chưa cần xử lý)


def _da_chia(muc_id: str) -> bool:
    """Video gốc đã chia thành các mảnh: chỉ các mảnh là phần của danh sách phát (dòng của video gốc ghi từ lúc lưu vào Kho, trước khi chia)."""
    from backend.kho_video.services import kho
    return bool((kho.get_item(muc_id) or {}).get("split_into"))


def _bay_gio() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _tim(db, item: dict, ten_goc: str, so_phan: int):
    """Series của cùng kênh nguồn giống nhất mà còn trống chỗ cho `so_phan` (hoặc đã chính là chỗ của mục này); None nếu không có."""
    ung_vien = []
    for r in db.execute("SELECT * FROM chuoi_phan WHERE kenh = ?", (khoa_kenh(item),)):
        diem = do_giong(ten_goc, r["ten_goc"])
        if diem >= NGUONG_GIONG:
            ung_vien.append((diem, r))
    for _, r in sorted(ung_vien, key=lambda x: x[0], reverse=True):
        cho = db.execute("SELECT muc_id FROM chuoi_phan_muc WHERE chuoi_id = ? AND so_phan = ?", (r["id"], so_phan)).fetchone()
        if cho is None or cho["muc_id"] == item.get("id") or not _muc_con(cho["muc_id"]):
            return dict(r)
    return None


def _tim_khoa(db, ten_goc: str):
    """Series có đúng khoá máy `ten_goc` (`chia:<mã>`, `bili:<BV>`); None nếu không có hoặc `ten_goc` không phải khoá máy (tên thật không tra kiểu này:
    tên của video dài có thể trùng tên gốc đã bỏ số phần của một series phim)."""
    if not str(ten_goc or "").startswith(_KHOA_MAY):
        return None
    r = db.execute("SELECT * FROM chuoi_phan WHERE ten_goc = ? ORDER BY tao_luc LIMIT 1", (ten_goc,)).fetchone()
    return dict(r) if r is not None else None


def tim_theo_khoa(ten_goc: str) -> dict | None:
    """`_tim_khoa` cho người gọi ngoài (chỉ đọc)."""
    db = csdl_chinh.ket_noi()
    try:
        return _tim_khoa(db, ten_goc)
    finally:
        db.close()


def chuoi_cua_cac_muc(ids: list) -> list:
    """Các series (không trùng) đang chứa ít nhất một mục trong `ids`, cũ trước. Chỉ đọc."""
    ids = [m for m in (ids or []) if m]
    if not ids:
        return []
    db = csdl_chinh.ket_noi()
    try:
        return [dict(r) for r in db.execute("SELECT DISTINCT c.* FROM chuoi_phan c JOIN chuoi_phan_muc m ON m.chuoi_id = c.id WHERE m.muc_id IN ("
                                            + ",".join("?" * len(ids)) + ") ORDER BY c.tao_luc", ids)]
    finally:
        db.close()


def _tim_anh_em(db, anh_em: list):
    """Series đang chứa một trong các mục ANH EM (các phần khác của cùng một video dài đã chia); None nếu chưa có. Khác `_tim`: KHÔNG tra theo độ giống tên, vì tên gốc của các phần
    là tên video gốc (có thể là "Phần 32" của cả một bộ phim) và sẽ khớp nhầm vào series của bộ phim."""
    anh_em = [m for m in (anh_em or []) if m]
    if not anh_em:
        return None
    r = db.execute("SELECT c.* FROM chuoi_phan c JOIN chuoi_phan_muc m ON m.chuoi_id = c.id WHERE m.muc_id IN (" + ",".join("?" * len(anh_em)) + ") LIMIT 1", anh_em).fetchone()
    return dict(r) if r is not None else None


def tim_chuoi(item: dict, ten_goc: str, so_phan: int, anh_em: list | None = None) -> dict | None:
    """Series đã có mà video này (phần `so_phan`, tên gốc đã bỏ số phần `ten_goc`) nối tiếp được, hoặc None. Chỉ đọc. `anh_em` (không None) = đây là một PHẦN của video dài đã chia:
    chỉ tìm series của chính mục hoặc của các mục anh em, không tra theo độ giống tên."""
    db = csdl_chinh.ket_noi()
    try:
        cu = db.execute("SELECT c.* FROM chuoi_phan c JOIN chuoi_phan_muc m ON m.chuoi_id = c.id WHERE m.muc_id = ?", (item.get("id"),)).fetchone()
        if cu is not None:                                  # video này đã được ghi: giữ nguyên series cũ (chạy lại cho cùng kết quả)
            return dict(cu)
        return (_tim_khoa(db, ten_goc) or _tim_anh_em(db, anh_em)) if anh_em is not None else _tim(db, item, ten_goc, so_phan)
    finally:
        db.close()


def ghi_phan(item: dict, ten_goc_day_du: str, so_phan: int, ten_series: str, ten_moi_day_du: str = "", anh_em: list | None = None) -> dict:
    """Ghi video vào series của nó (tìm series giống, không có thì tạo mới với `ten_series`) rồi trả series. Gọi lại cho cùng video thì cập nhật chứ
    không nhân đôi. Trả {id, ten_moi, ...} của series."""
    # `anh_em` (không None) = PHẦN của video dài đã chia: series riêng của video gốc đó, tìm theo mục anh em; `ten_goc_day_du` là khoá `chia:<mã video gốc>` (không giống tên thật nào
    # nên các video khác không nhập nhầm vào và `_tim` của chúng không khớp), giữ nguyên không cắt số phần
    ten_goc = ten_goc_day_du if anh_em is not None else tach_phan(ten_goc_day_du)[0]
    with _khoa:
        db = csdl_chinh.ket_noi()
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                bay_gio = _bay_gio()
                cu = db.execute("SELECT c.* FROM chuoi_phan c JOIN chuoi_phan_muc m ON m.chuoi_id = c.id WHERE m.muc_id = ?", (item["id"],)).fetchone()
                chuoi = dict(cu) if cu is not None else ((_tim_khoa(db, ten_goc) or _tim_anh_em(db, anh_em)) if anh_em is not None else _tim(db, item, ten_goc, so_phan))
                if chuoi is None:
                    chuoi = {"id": tao_ma_moi(), "kenh": khoa_kenh(item), "nen_tang": str(item.get("platform") or "")[:40],
                             "ten_kenh": str(item.get("channel") or "")[:120], "profile_id": item.get("profile_id") or None,
                             "ten_goc": ten_goc, "ten_goc_chuan": _chuan(ten_goc), "ten_moi": " ".join(str(ten_series or "").split())[:TEN_TOI_DA],
                             "tao_luc": bay_gio, "sua_luc": bay_gio}
                    db.execute("INSERT INTO chuoi_phan (id, kenh, nen_tang, ten_kenh, profile_id, ten_goc, ten_goc_chuan, ten_moi, tao_luc, sua_luc) "
                               "VALUES (:id,:kenh,:nen_tang,:ten_kenh,:profile_id,:ten_goc,:ten_goc_chuan,:ten_moi,:tao_luc,:sua_luc)", chuoi)
                else:
                    db.execute("UPDATE chuoi_phan SET sua_luc = ? WHERE id = ?", (bay_gio, chuoi["id"]))
                db.execute("DELETE FROM chuoi_phan_muc WHERE muc_id = ? OR (chuoi_id = ? AND so_phan = ?)", (item["id"], chuoi["id"], so_phan))
                db.execute("INSERT INTO chuoi_phan_muc (chuoi_id, so_phan, muc_id, ten_goc_day_du, ten_moi_day_du, tao_luc) VALUES (?,?,?,?,?,?)",
                           (chuoi["id"], int(so_phan), item["id"], str(ten_goc_day_du or "")[:300], str(ten_moi_day_du or "")[:300], bay_gio))
                db.execute("COMMIT")
                return chuoi
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()


def sua_ten_phan(muc_id: str, ten_moi_day_du: str, ten_cu: str | None = None) -> int:
    """Sửa tên đầy đủ đã ghép của MỘT phần trong series (thành phẩm được đổi tên tay, `kho.doi_tieu_de`). `ten_cu` có thì chỉ sửa khi dòng đang mang đúng
    tên đó. Không đổi tên series. Trả số dòng đã sửa."""
    db = csdl_chinh.ket_noi()
    try:
        sql, ts = "UPDATE chuoi_phan_muc SET ten_moi_day_du = ? WHERE muc_id = ?", [str(ten_moi_day_du or "")[:300], muc_id]
        if ten_cu is not None:
            sql, ts = sql + " AND ten_moi_day_du = ?", ts + [str(ten_cu)[:300]]
        return db.execute(sql, ts).rowcount
    finally:
        db.close()


def dang_ky_tu_ban_luu(item: dict, ten_goc_day_du: str, ten_moi_da_luu: str) -> None:
    """Video đã viết tên từ lần chạy trước (dùng lại bản nhớ): bảo đảm nó có trong series để các phần sau nối tiếp được. Không tìm được số phần
    trong tên gốc thì không làm gì. Nếu tên đã lưu chưa có "Phần N" (viết trước khi có tính năng này) thì lấy nguyên tên đó làm tên series."""
    if item.get("part_of") or phan_bilibili(item):        # phần của video dài đã chia / video Bilibili nhiều phần: series riêng, ghi ở `quy_trinh`
        return
    ten_goc, so_phan = tach_phan(ten_goc_day_du)
    if so_phan is None:
        return
    ten_series, so_da_luu = tach_phan(ten_moi_da_luu)
    ghi_phan(item, ten_goc_day_du, so_phan, ten_series if so_da_luu == so_phan else ten_moi_da_luu, ten_moi_da_luu)


TEN_DS_PHAT_TOI_DA = 150     # YouTube cho tên danh sách phát tối đa 150 ký tự


def chuoi_cua_muc(muc: dict) -> dict | None:
    """Series mà một mục Kho thuộc về: video gốc thì theo chính nó, thành phẩm thì theo video gốc của nó (`product.source_id`), vì series ghi
    theo video gốc. Trả {id, ten_moi, so_phan} hoặc None (không thuộc series nào)."""
    sp = muc.get("product") if isinstance(muc.get("product"), dict) else {}
    ma = sp.get("source_id") or muc.get("id")
    if not ma:
        return None
    db = csdl_chinh.ket_noi()
    try:
        r = db.execute("SELECT c.id, c.ten_moi, m.so_phan FROM chuoi_phan c JOIN chuoi_phan_muc m ON m.chuoi_id = c.id WHERE m.muc_id = ?", (ma,)).fetchone()
        return dict(r) if r is not None else None
    finally:
        db.close()


def ten_danh_sach_phat(muc: dict) -> dict | None:
    """Danh sách phát YouTube mà video này cần vào: {chuoi_id, ten} (tên = tên series, tối đa `TEN_DS_PHAT_TOI_DA`), hoặc None nếu không thuộc series."""
    c = chuoi_cua_muc(muc)
    ten = " ".join(str((c or {}).get("ten_moi") or "").split())[:TEN_DS_PHAT_TOI_DA].strip()
    return {"chuoi_id": c["id"], "ten": ten} if c and ten else None


def ten_cua_cac_muc(ids: list) -> dict:
    """{mã video gốc: "<tên series hiện tại> (Phần ...)"} cho các mục đang thuộc một series: tên sẽ dùng khi xử lý, để Kho hiện trước. Chỉ đọc."""
    ids, ra = [m for m in dict.fromkeys(ids or []) if m], {}
    db = csdl_chinh.ket_noi()
    try:
        for i in range(0, len(ids), 500):
            lo = ids[i:i + 500]
            for r in db.execute("SELECT m.muc_id, m.so_phan, m.ten_moi_day_du, c.ten_moi FROM chuoi_phan_muc m JOIN chuoi_phan c ON c.id = m.chuoi_id WHERE m.muc_id IN ("
                                + ",".join("?" * len(lo)) + ")", lo):
                nhan = (nhan_cuoi(r["ten_moi_day_du"]) or (0, ""))[1] or nhan_cua_phan(r["so_phan"], r["ten_moi_day_du"])
                ra[r["muc_id"]] = ghep_ten(r["ten_moi"], r["so_phan"], nhan)
        return ra
    finally:
        db.close()


def ds_phat_da_co() -> list:
    """Các series đã có danh sách phát trên YouTube: [{chuoi_id, ten, ten_goc, noi: [{dich_id, ten}], de_xuat}]. `de_xuat`: tên phim đề xuất (`ghi_de_xuat`), "" = người
    dùng chọn giữ tên cũ, None = chưa có. Chỉ đọc."""
    db = csdl_chinh.ket_noi()
    try:
        ra: dict = {}
        for r in db.execute("SELECT c.id, c.ten_moi, c.ten_goc, d.dich_id, d.ten AS ten_yt, x.ten AS de_xuat FROM chuoi_phan_ds_phat d JOIN chuoi_phan c ON c.id = d.chuoi_id "
                            "LEFT JOIN chuoi_phan_de_xuat x ON x.chuoi_id = c.id ORDER BY d.tao_luc"):
            s = ra.setdefault(r["id"], {"chuoi_id": r["id"], "ten": r["ten_moi"], "ten_goc": r["ten_goc"], "noi": [], "de_xuat": r["de_xuat"]})
            s["noi"].append({"dich_id": r["dich_id"], "ten": r["ten_yt"]})
        return list(ra.values())
    finally:
        db.close()


def ghi_de_xuat(chuoi_id: str, ten: str) -> None:
    """Nhớ tên phim đề xuất cho series đã có danh sách phát trên YouTube; rỗng = người dùng giữ tên cũ (không đề xuất lại)."""
    db = csdl_chinh.ket_noi()
    try:
        db.execute("INSERT INTO chuoi_phan_de_xuat (chuoi_id, ten, tao_luc) SELECT id, ?, ? FROM chuoi_phan WHERE id = ? ON CONFLICT(chuoi_id) DO UPDATE SET ten = excluded.ten",
                   (" ".join(str(ten or "").split())[:TEN_TOI_DA], _bay_gio(), chuoi_id))
    finally:
        db.close()


def da_doi_ds_phat(chuoi_id: str, ten: str) -> bool:
    """Người dùng ĐÃ tự đổi tên danh sách phát của series này trên YouTube thành `ten`: ghi lại tên đó cho mọi nơi đăng (bộ đăng tìm danh sách phát theo đúng tên đã ghi,
    `ten_ds_phat`, và không tạo lại) và làm tên series cho các phần sau. False nếu series không có hoặc chưa có danh sách phát nào."""
    ten = " ".join(str(ten or "").split())[:TEN_TOI_DA]
    if not ten:
        raise ValueError("Tên danh sách phát không được để trống.")
    with _khoa:
        db = csdl_chinh.ket_noi()
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                n = db.execute("UPDATE chuoi_phan_ds_phat SET ten = ? WHERE chuoi_id = ?", (ten, chuoi_id)).rowcount
                if n:
                    # kèm các series cùng kênh đang mượn đúng tên cũ (bản đăng lại của cùng phim): các phần của chúng cũng vào danh sách phát này
                    db.execute("UPDATE chuoi_phan SET ten_moi = ?1, sua_luc = ?2 WHERE id = ?3 OR ((kenh, ten_moi) IN (SELECT kenh, ten_moi FROM chuoi_phan WHERE id = ?3) "
                               "AND id NOT IN (SELECT chuoi_id FROM chuoi_phan_ds_phat))", (ten, _bay_gio(), chuoi_id))
                    db.execute("DELETE FROM chuoi_phan_de_xuat WHERE chuoi_id = ?", (chuoi_id,))
                db.execute("COMMIT")
                return n > 0
            except BaseException:
                db.execute("ROLLBACK")
                raise
        finally:
            db.close()


def ghi_ds_phat(chuoi_id: str, dich_id: str, ten: str) -> None:
    """Nhớ rằng series này đã có danh sách phát (tên `ten`) trên nơi đăng `dich_id`. Gọi lại thì cập nhật."""
    db = csdl_chinh.ket_noi()
    try:
        db.execute("INSERT INTO chuoi_phan_ds_phat (chuoi_id, dich_id, ten, tao_luc) VALUES (?,?,?,?) "
                   "ON CONFLICT(chuoi_id, dich_id) DO UPDATE SET ten = excluded.ten", (chuoi_id, dich_id, str(ten)[:TEN_DS_PHAT_TOI_DA], _bay_gio()))
    finally:
        db.close()


def ten_ds_phat(chuoi_id: str, dich_id: str) -> str | None:
    """Tên danh sách phát series này ĐÃ CÓ trên nơi đăng `dich_id` (None = chưa từng có). Bộ đăng YouTube tìm đúng tên này, không theo tên series hiện tại:
    series đổi tên sau khi đã tạo danh sách phát (08/12/2026: đổi tên series "【Mùa 1-4】..." đã có danh sách phát trên YouTube) thì các phần sau vẫn vào
    danh sách cũ; tìm theo tên mới sẽ không thấy và (vì đã từng tạo) không tạo lại, tức là bỏ sót."""
    db = csdl_chinh.ket_noi()
    try:
        r = db.execute("SELECT ten FROM chuoi_phan_ds_phat WHERE chuoi_id = ? AND dich_id = ?", (chuoi_id, dich_id)).fetchone()
        return (r[0] or "") if r else None
    finally:
        db.close()


def co_ds_phat(chuoi_id: str, dich_id: str) -> bool:
    """Series này đã từng có danh sách phát trên nơi đăng `dich_id` chưa."""
    return ten_ds_phat(chuoi_id, dich_id) is not None


def _dem(db) -> tuple:
    return (db.execute("SELECT COUNT(*) FROM chuoi_phan").fetchone()[0], db.execute("SELECT COUNT(*) FROM chuoi_phan_muc").fetchone()[0])


def quet_kho(thu: bool = False) -> dict:
    """Quét các video gốc đang có trong Kho và ghi vào series những video có số phần trong tên gốc VÀ đã được viết lại tên (`meta_vi`; chưa viết lại
    thì chưa có tên series để nối, lần chạy quy trình sau sẽ tự ghi). Thành phẩm và video đã loại bỏ bị bỏ qua. Xử lý Phần nhỏ trước, nên phần
    đầu tạo series rồi các phần sau nối vào; chạy lại nhiều lần không nhân đôi (mỗi video một dòng). `thu` = chỉ đếm, không ghi.
    Trả số liệu tóm tắt (không kèm tên video)."""
    from backend.kho_video.services import kho            # nhập muộn: tránh vòng nhập
    tk = {"thu": bool(thu), "quet": 0, "thanh_pham": 0, "da_loai_bo": 0, "co_so_phan": 0, "chua_viet_ten": 0, "san_sang": 0,
          "da_ghi": 0, "loi": 0, "series_moi": 0, "phan_moi": 0}
    ung = []
    for it in kho.list_items():
        tk["quet"] += 1
        if it.get("product") or it.get("platform") in ("AutoReup", "ClipNest"):
            tk["thanh_pham"] += 1
            continue
        if it.get("excluded"):
            tk["da_loai_bo"] += 1
            continue
        if it.get("part_of") or it.get("split_into") or phan_bilibili(it):   # phần của video dài đã chia (và video gốc đã chia), video Bilibili nhiều phần: series riêng ghi lúc viết tên, không quét theo số phần trong tên
            continue
        _, so_phan = tach_phan(it.get("title"))
        if so_phan is None:
            continue
        tk["co_so_phan"] += 1
        mv = it.get("meta_vi")
        ten_moi = mv.get("title") if isinstance(mv, dict) and isinstance(mv.get("title"), str) else ""
        if not ten_moi.strip():
            tk["chua_viet_ten"] += 1
            continue
        ung.append((khoa_kenh(it), so_phan, it.get("added_at") or "", it, ten_moi))
    tk["san_sang"] = len(ung)
    if thu:
        return tk
    ung.sort(key=lambda x: (x[0], x[1], x[2]))
    db = csdl_chinh.ket_noi()
    try:
        truoc = _dem(db)
    finally:
        db.close()
    for _, _, _, it, ten_moi in ung:
        try:
            dang_ky_tu_ban_luu(it, it.get("title") or "", ten_moi)
            tk["da_ghi"] += 1
        except Exception:                                # noqa: BLE001 - một video lỗi không làm dừng cả lượt quét
            tk["loi"] += 1
    db = csdl_chinh.ket_noi()
    try:
        sau = _dem(db)
    finally:
        db.close()
    tk["series_moi"], tk["phan_moi"] = sau[0] - truoc[0], sau[1] - truoc[1]
    return tk


# ---------------------------------------------------------------- xem và sửa (API)
def danh_sach_phat(kenh: str | None = None) -> list:
    """Các kênh nguồn có series, mỗi kênh một danh sách phát: [{kenh, nen_tang, ten_kenh, series: [{id, ten, ten_goc, phan: [...]}]}], phần xếp theo số phần.
    `kenh` (khoá từ `khoa_kenh`) chỉ lấy một kênh. `con_trong_kho` cho biết video gốc của phần đó còn trong Kho không."""
    db = csdl_chinh.ket_noi()
    try:
        sql = "SELECT * FROM chuoi_phan" + (" WHERE kenh = ?" if kenh else "") + " ORDER BY ten_kenh, tao_luc"
        cac_chuoi = db.execute(sql, (kenh,) if kenh else ()).fetchall()
        theo_kenh: dict = {}
        for c in cac_chuoi:
            phan = [{"so_phan": m["so_phan"], "nhan": nhan_cua_phan(m["so_phan"], m["ten_moi_day_du"]), "p": m["so_phan"] // HE_SO_MANH or m["so_phan"],
                     "muc_id": m["muc_id"], "ten_goc": m["ten_goc_day_du"], "ten_moi": m["ten_moi_day_du"], "con_trong_kho": _muc_con(m["muc_id"])}
                    for m in db.execute("SELECT * FROM chuoi_phan_muc WHERE chuoi_id = ? ORDER BY so_phan", (c["id"],)) if not _da_chia(m["muc_id"])]
            ds_phat = [{"dich_id": d["dich_id"], "ten": d["ten"]} for d in db.execute("SELECT * FROM chuoi_phan_ds_phat WHERE chuoi_id = ? ORDER BY tao_luc", (c["id"],))]
            k = theo_kenh.setdefault(c["kenh"], {"kenh": c["kenh"], "nen_tang": c["nen_tang"], "ten_kenh": c["ten_kenh"], "series": []})
            k["series"].append({"id": c["id"], "ten": c["ten_moi"], "ten_goc": c["ten_goc"], "tao_luc": c["tao_luc"], "phan": phan, "ds_phat": ds_phat})
        return list(theo_kenh.values())
    finally:
        db.close()


def doi_ten(chuoi_id: str, ten_moi: str) -> bool:
    """Đổi tên series (chỉ ảnh hưởng các phần viết SAU; tên đã ghép của các phần cũ giữ nguyên). False nếu không có series."""
    ten = " ".join(str(ten_moi or "").split())[:TEN_TOI_DA]
    if not ten:
        raise ValueError("Tên series không được để trống.")
    with _khoa:
        db = csdl_chinh.ket_noi()
        try:
            cur = db.execute("UPDATE chuoi_phan SET ten_moi = ?, sua_luc = ? WHERE id = ?", (ten, _bay_gio(), chuoi_id))
            return cur.rowcount > 0
        finally:
            db.close()


def xoa(chuoi_id: str) -> bool:
    """Xoá series và danh sách phần của nó (không đụng video trong Kho). False nếu không có series."""
    with _khoa:
        db = csdl_chinh.ket_noi()
        try:
            return db.execute("DELETE FROM chuoi_phan WHERE id = ?", (chuoi_id,)).rowcount > 0
        finally:
            db.close()
