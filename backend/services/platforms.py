"""Nhận diện nền tảng theo hostname (whitelist chống SSRF) và cookie tuỳ chọn cho yt-dlp."""

import os
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from backend.config import PLATFORMS, ROOT
from backend.services.store import write_private


# Cookie (tuỳ chọn) cho từng nền tảng, thứ tự ưu tiên:
#   1. biến môi trường COOKIES_<NỀN TẢNG> chứa nội dung file cookies.txt (định dạng Netscape)
#   2. file cookies/<nền tảng>.txt (đã nằm trong .gitignore)
#   3. COOKIES_FROM_BROWSER=chrome (chỉ dùng khi chạy trên máy cá nhân)
# Cookie chỉ dùng phía server, không bao giờ trả về trình duyệt hay ghi vào log.
COOKIES_DIR = ROOT / "cookies"

COOKIES_TMP_DIR = Path(tempfile.gettempdir())   # /tmp trên macOS/Linux, %TEMP% trên Windows


def cookie_opts(platform: str) -> dict:
    """Tuỳ chọn yt-dlp để dùng cookie của nền tảng; dict rỗng nếu chưa cấu hình."""
    key = platform.lower()
    tmp_path = COOKIES_TMP_DIR / f"cookies_{key}.txt"   # yt-dlp có thể ghi lại cookie
    content = os.environ.get(f"COOKIES_{key.upper()}", "").strip()
    if content:
        if "\n" not in content:                 # biến môi trường viết trên một dòng
            content = content.replace("\\n", "\n")
        return {"cookiefile": write_private(tmp_path, content + "\n")}
    local = COOKIES_DIR / f"{key}.txt"
    if local.is_file():
        return {"cookiefile": write_private(tmp_path, local.read_text(encoding="utf-8"))}
    browser = os.environ.get("COOKIES_FROM_BROWSER", "").strip()
    if browser:
        return {"cookiesfrombrowser": (browser,)}
    return {}


def js_runtime_opts() -> dict:
    """YouTube cần một JS runtime ngoài (cùng gói yt-dlp-ejs) để giải thử thách chữ ký; yt-dlp mặc định chỉ bật deno.
    Bật thêm những runtime máy đang có (node, bun); không có cái nào thì để yt-dlp tự xử lý."""
    found = {name: {} for name in ("deno", "node", "bun") if shutil.which(name)}
    return {"js_runtimes": found} if found else {}


def ytdlp_opts(platform: str) -> dict:
    """Tuỳ chọn yt-dlp dùng chung cho mọi lời gọi tới một nền tảng: cookie (cookie_opts) và JS runtime cho YouTube."""
    extra = js_runtime_opts() if platform.lower() == "youtube" else {}
    return {**extra, **cookie_opts(platform)}


def detect_platform(url: str):
    """Nhận diện nền tảng theo hostname. Trả về None nếu không hỗ trợ."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    for name, domains in PLATFORMS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return None
