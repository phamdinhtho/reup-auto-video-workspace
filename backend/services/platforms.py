"""Nhận diện nền tảng theo hostname (whitelist chống SSRF) và cookie tuỳ chọn cho yt-dlp."""

import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from backend.config import PLATFORMS, ROOT


# Cookie (tuỳ chọn) cho từng nền tảng, thứ tự ưu tiên:
#   1. biến môi trường COOKIES_<NỀN TẢNG> chứa nội dung file cookies.txt (định dạng Netscape)
#   2. file cookies/<nền tảng>.txt (đã nằm trong .gitignore)
#   3. COOKIES_FROM_BROWSER=chrome (chỉ dùng khi chạy trên máy cá nhân)
# Cookie chỉ dùng phía server, không bao giờ trả về trình duyệt hay ghi vào log.
COOKIES_DIR = ROOT / "cookies"

COOKIES_TMP_DIR = Path(tempfile.gettempdir())   # /tmp trên macOS/Linux, %TEMP% trên Windows


def _write_private(path: Path, text: str) -> str:
    """Ghi file chỉ chủ sở hữu đọc được (quyền 600) ngay từ lúc tạo."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    return str(path)


def cookie_opts(platform: str) -> dict:
    """Tuỳ chọn yt-dlp để dùng cookie của nền tảng; dict rỗng nếu chưa cấu hình."""
    key = platform.lower()
    tmp_path = COOKIES_TMP_DIR / f"cookies_{key}.txt"   # yt-dlp có thể ghi lại cookie
    content = os.environ.get(f"COOKIES_{key.upper()}", "").strip()
    if content:
        if "\n" not in content:                 # biến môi trường viết trên một dòng
            content = content.replace("\\n", "\n")
        return {"cookiefile": _write_private(tmp_path, content + "\n")}
    local = COOKIES_DIR / f"{key}.txt"
    if local.is_file():
        return {"cookiefile": _write_private(tmp_path, local.read_text(encoding="utf-8"))}
    browser = os.environ.get("COOKIES_FROM_BROWSER", "").strip()
    if browser:
        return {"cookiesfrombrowser": (browser,)}
    return {}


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
