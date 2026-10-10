"""Mã tải tạm: đăng ký URL do kết quả phân tích sinh ra để phát lại qua /api/download."""

from collections import OrderedDict
import os
import threading
import time
import uuid


# Tải qua server: ép trình duyệt tải file về và đặt đúng tên.
# Server chỉ tải các URL do chính kết quả phân tích sinh ra, đăng ký bằng mã tạm; không nhận URL tuỳ ý.
# Mặc định bật; đặt PROXY_DOWNLOAD=0 để tắt (khi đó frontend mở link CDN ở tab mới).
PROXY_DOWNLOAD = os.environ.get("PROXY_DOWNLOAD", "1") == "1"

DOWNLOAD_TTL = 1800

DOWNLOAD_MAX_TOKENS = 500

# mã -> (url, đuôi, thời điểm, header cần gửi lên CDN: User-Agent/Referer/Cookie của phiên phân tích)
_download_tokens: "OrderedDict[str, tuple]" = OrderedDict()

_download_lock = threading.Lock()


def _register_download(url: str, ext: str, headers: dict | None = None) -> str | None:
    """Đăng ký URL tải, trả đường dẫn /api/download?t=...; None nếu tắt hoặc URL không hợp lệ."""
    if not PROXY_DOWNLOAD or not url or not url.lower().startswith(("http://", "https://")):
        return None
    token = uuid.uuid4().hex
    now = time.time()
    with _download_lock:
        while _download_tokens and (
            len(_download_tokens) >= DOWNLOAD_MAX_TOKENS
            or now - next(iter(_download_tokens.values()))[2] > DOWNLOAD_TTL
        ):
            _download_tokens.popitem(last=False)
        _download_tokens[token] = (url, ext, now, headers or {})
    return f"/api/download?t={token}"


def headers_for_url(url: str) -> dict:
    """Header đã đăng ký cho một URL tải (TikTok cần cookie của phiên phân tích); {} nếu không có."""
    with _download_lock:
        for entry in reversed(_download_tokens.values()):
            if entry[0] == url:
                return entry[3]
    return {}
