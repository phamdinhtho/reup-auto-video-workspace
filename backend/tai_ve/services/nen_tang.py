"""Nhận diện nền tảng theo hostname (whitelist chống SSRF) và cookie tuỳ chọn cho yt-dlp."""

import os
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from backend.shared.constants.cau_hinh import THU_MUC_GOC
from backend.database.luu_tru import ghi_rieng_tu

# Nền tảng được hỗ trợ -> các tên miền của nó. Đây là whitelist của `nhan_dien_nen_tang` (chống SSRF) và của việc tách cookie theo nền tảng.
# Thêm nền tảng thì thêm ở đây VÀ vào `PLATFORMS` trong public/js/shared/core.js (bản frontend chỉ để gợi ý giao diện).
NEN_TANG = {
    "YouTube": ("youtube.com", "youtu.be"),
    "TikTok": ("tiktok.com",),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
    "Douyin": ("douyin.com", "iesdouyin.com"),
    "Bilibili": ("bilibili.com", "b23.tv"),
    "Kuaishou": ("kuaishou.com", "chenzhongtech.com", "gifshow.com"),
}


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


def tuy_chon_pot() -> dict:
    """PO token cho YouTube: plugin yt-dlp `bgutil-ytdlp-pot-provider` (pip, chạy bằng script Node) tạo token để YouTube cho tải định dạng HD.
    Thiếu token thì client mặc định bị 403 ở mọi định dạng, chỉ vài client (android_vr...) tải được bản 360p (đã đo 28/10/2026). Plugin tự tìm
    script ở `~/bgutil-ytdlp-pot-provider/server`; máy Windows này đặt ở `<ổ của dự án>\\Tools\\bgutil-pot\\server` (ổ D như ffmpeg, whisper) hoặc
    theo biến môi trường BGUTIL_SERVER_HOME. Script chưa build (`build/generate_once.js`) thì dict rỗng.
    `fetch_pot=always` là BẮT BUỘC (đã đo): client `tv` mặc định không đòi PO token nên yt-dlp không đính, mà URL của nó vẫn 403 nếu thiếu `pot`;
    đính vào thì mọi định dạng tới 1080p tải được (HTTP 206). Client `web` thì YouTube ép SABR (không có URL), PO token không giúp được."""
    goc = os.environ.get("BGUTIL_SERVER_HOME", "").strip()
    thu_muc = Path(goc) if goc else Path(THU_MUC_GOC.anchor) / "Tools" / "bgutil-pot" / "server"
    if (thu_muc / "build" / "generate_once.js").is_file():
        return {"extractor_args": {"youtubepot-bgutilscript": {"server_home": [str(thu_muc)]}, "youtube": {"fetch_pot": ["always"]}}}
    return {}


def tuy_chon_ytdlp(nen_tang: str) -> dict:
    """Tuỳ chọn yt-dlp dùng chung cho mọi lời gọi tới một nền tảng: cookie, và cho YouTube thêm JS runtime và PO token."""
    bo_sung = {**tuy_chon_js_runtime(), **tuy_chon_pot()} if nen_tang.lower() == "youtube" else {}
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
