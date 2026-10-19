"""Nhận diện nền tảng theo hostname (whitelist chống SSRF) và cookie tuỳ chọn cho yt-dlp."""

import os
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from backend.cau_hinh import NEN_TANG, THU_MUC_GOC
from backend.services.he_thong.luu_tru import ghi_rieng_tu


# Cookie (tuỳ chọn) cho từng nền tảng, thứ tự ưu tiên:
#   1. biến môi trường COOKIES_<NỀN TẢNG> chứa nội dung file cookies.txt (định dạng Netscape)
#   2. file cookies/<nền tảng>.txt (đã nằm trong .gitignore)
#   3. COOKIES_FROM_BROWSER=chrome (chỉ dùng khi chạy trên máy cá nhân)
# Cookie chỉ dùng phía server, không bao giờ trả về trình duyệt hay ghi vào log.
THU_MUC_COOKIE = THU_MUC_GOC / "cookies"

THU_MUC_COOKIE_TAM = Path(tempfile.gettempdir())   # /tmp trên macOS/Linux, %TEMP% trên Windows


def tuy_chon_cookie(nen_tang: str) -> dict:
    """Tuỳ chọn yt-dlp để dùng cookie của nền tảng; dict rỗng nếu chưa cấu hình."""
    khoa = nen_tang.lower()
    duong_dan_tam = THU_MUC_COOKIE_TAM / f"cookies_{khoa}.txt"   # yt-dlp có thể ghi lại cookie
    noi_dung = os.environ.get(f"COOKIES_{khoa.upper()}", "").strip()
    if noi_dung:
        if "\n" not in noi_dung:                 # biến môi trường viết trên một dòng
            noi_dung = noi_dung.replace("\\n", "\n")
        return {"cookiefile": ghi_rieng_tu(duong_dan_tam, noi_dung + "\n")}
    cuc_bo = THU_MUC_COOKIE / f"{khoa}.txt"
    if cuc_bo.is_file():
        return {"cookiefile": ghi_rieng_tu(duong_dan_tam, cuc_bo.read_text(encoding="utf-8"))}
    trinh_duyet = os.environ.get("COOKIES_FROM_BROWSER", "").strip()
    if trinh_duyet:
        return {"cookiesfrombrowser": (trinh_duyet,)}
    return {}


def tuy_chon_js_runtime() -> dict:
    """YouTube cần một JS runtime ngoài (cùng gói yt-dlp-ejs) để giải thử thách chữ ký; yt-dlp mặc định chỉ bật deno.
    Bật thêm những runtime máy đang có (node, bun); không có cái nào thì để yt-dlp tự xử lý."""
    tim_thay = {ten: {} for ten in ("deno", "node", "bun") if shutil.which(ten)}
    return {"js_runtimes": tim_thay} if tim_thay else {}


def tuy_chon_ytdlp(nen_tang: str) -> dict:
    """Tuỳ chọn yt-dlp dùng chung cho mọi lời gọi tới một nền tảng: cookie và JS runtime cho YouTube."""
    bo_sung = tuy_chon_js_runtime() if nen_tang.lower() == "youtube" else {}
    return {**bo_sung, **tuy_chon_cookie(nen_tang)}


def nhan_dien_nen_tang(url: str):
    """Nhận diện nền tảng theo hostname. Trả về None nếu không hỗ trợ."""
    phan_tich = urlparse(url)
    if phan_tich.scheme not in ("http", "https"):
        return None
    may_chu = (phan_tich.hostname or "").lower()
    for ten, mien in NEN_TANG.items():
        if any(may_chu == d or may_chu.endswith("." + d) for d in mien):
            return ten
    return None


# Tên tương thích chuyển tiếp (giữ để không phá code cũ)
COOKIES_DIR = THU_MUC_COOKIE
COOKIES_TMP_DIR = THU_MUC_COOKIE_TAM
cookie_opts = tuy_chon_cookie
js_runtime_opts = tuy_chon_js_runtime
ytdlp_opts = tuy_chon_ytdlp
detect_platform = nhan_dien_nen_tang
