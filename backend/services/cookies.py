"""Nhập cookie qua giao diện: nhận một file cookies.txt (Netscape) chung, tách theo nền tảng vào cookies/<nền tảng>.txt.

Cookie tương đương quyền đăng nhập: chỉ ghi phía server (quyền 600), không bao giờ trả giá trị về trình duyệt,
không ghi log, không đưa vào thông báo lỗi. Chỉ trả tên nền tảng, số lượng và thời điểm cập nhật.
"""

from datetime import datetime, timezone
import os

from fastapi import HTTPException

from backend.config import PLATFORMS
from backend.services.platforms import COOKIES_DIR
from backend.services.store import write_private


COOKIE_TEXT_MAX = 2_000_000
COOKIE_PLATFORMS = [p for p in PLATFORMS if p != "Kuaishou"]   # Kuaishou chưa phân tích được nên chưa dùng cookie
# Tên miền phụ cần cho đăng nhập (YouTube lưu một phần cookie đăng nhập ở google.com)
COOKIE_EXTRA_DOMAINS = {"YouTube": ("google.com",)}
_HTTPONLY = "#HttpOnly_"


def _parse_line(raw: str):
    """(host, dòng chuẩn hoá) nếu là một dòng cookie Netscape hợp lệ, ngược lại None."""
    line = raw.strip("\r\n")
    if not line.strip():
        return None
    body = line[len(_HTTPONLY):] if line.startswith(_HTTPONLY) else line
    if body.startswith("#"):
        return None                      # chú thích
    f = body.split("\t")
    if len(f) != 7 or not f[0].strip() or not f[5].strip():
        return None
    if f[1] not in ("TRUE", "FALSE") or f[3] not in ("TRUE", "FALSE") or not f[4].strip().lstrip("-").isdigit():
        return None
    return f[0].strip().lstrip(".").lower(), line


def _platform_of(host: str):
    for name in COOKIE_PLATFORMS:
        domains = (*PLATFORMS[name], *COOKIE_EXTRA_DOMAINS.get(name, ()))
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return None


def _file_for(platform: str):
    return COOKIES_DIR / f"{platform.lower()}.txt"


def _count_cookies(path) -> int:
    try:
        return sum(1 for ln in path.read_text(errors="ignore").splitlines() if _parse_line(ln))
    except OSError:
        return 0


def platform_status(platform: str) -> dict:
    """Trạng thái cookie của một nền tảng: nguồn đang dùng (theo thứ tự ưu tiên của cookie_opts), không có giá trị."""
    key = platform.lower()
    path = _file_for(platform)
    info = {"platform": platform, "source": None, "count": None, "updated_at": None, "file": path.is_file()}
    if path.is_file():
        info["count"] = _count_cookies(path)
        info["updated_at"] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    if os.environ.get(f"COOKIES_{key.upper()}", "").strip():
        info["source"] = "env"           # biến môi trường được ưu tiên hơn file
    elif path.is_file():
        info["source"] = "file"
    elif os.environ.get("COOKIES_FROM_BROWSER", "").strip():
        info["source"] = "browser"
    return info


def status() -> dict:
    return {
        "platforms": [platform_status(p) for p in COOKIE_PLATFORMS],
        "browser": os.environ.get("COOKIES_FROM_BROWSER", "").strip() or None,
    }


def import_cookies(text: str) -> dict:
    """Tách file cookies.txt theo nền tảng và ghi đè cookie của các nền tảng có trong file."""
    if len(text) > COOKIE_TEXT_MAX:
        raise HTTPException(413, "File cookie quá lớn")
    by_platform: dict = {}
    valid = ignored = 0
    for raw in text.splitlines():
        parsed = _parse_line(raw)
        if not parsed:
            continue
        valid += 1
        host, line = parsed
        platform = _platform_of(host)
        if platform:
            by_platform.setdefault(platform, []).append(line)
        else:
            ignored += 1
    if not valid:
        raise HTTPException(400, "Không thấy cookie hợp lệ nào. Cần file cookies.txt định dạng Netscape (xuất bằng tiện ích như Get cookies.txt LOCALLY).")
    if not by_platform:
        raise HTTPException(422, "File không có cookie của nền tảng nào được hỗ trợ (YouTube, TikTok, Facebook, Douyin, Bilibili).")
    try:
        COOKIES_DIR.mkdir(mode=0o700, exist_ok=True)
        for platform, lines in by_platform.items():
            path = _file_for(platform)
            tmp = path.with_name(path.name + ".tmp")
            write_private(tmp,"# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n")
            os.replace(tmp, path)
    except OSError:
        raise HTTPException(503, "Không ghi được thư mục cookies (kiểm tra quyền ghi).")
    return {
        "imported": {p: len(lines) for p, lines in by_platform.items()},
        "ignored": ignored,
        **status(),
    }


def delete_platform(platform: str) -> dict:
    name = next((p for p in COOKIE_PLATFORMS if p.lower() == platform.lower()), None)
    if not name:
        raise HTTPException(404, "Không có nền tảng này")
    try:
        _file_for(name).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        raise HTTPException(503, "Không xoá được file cookie")
    return status()
