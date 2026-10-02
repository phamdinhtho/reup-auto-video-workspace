"""Mã tải tạm: đăng ký URL do kết quả phân tích sinh ra để phát lại qua /api/download."""

from collections import OrderedDict
import os
import threading
import time
import uuid


# Tải qua server (chỉ khi chạy trên máy cá nhân): ép trình duyệt tải file về và đặt đúng tên.
# Server chỉ tải các URL do chính kết quả phân tích sinh ra, đăng ký bằng mã tạm; không nhận URL tuỳ ý.
# Tắt khi chạy trên Vercel (không phù hợp truyền file lớn); đặt PROXY_DOWNLOAD=1/0 để ép bật/tắt.
PROXY_DOWNLOAD = os.environ.get("PROXY_DOWNLOAD", "0" if os.environ.get("VERCEL") else "1") == "1"

DOWNLOAD_TTL = 1800

DOWNLOAD_MAX_TOKENS = 500

_download_tokens: "OrderedDict[str, tuple]" = OrderedDict()

_download_lock = threading.Lock()


def _register_download(url: str, ext: str) -> str | None:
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
        _download_tokens[token] = (url, ext, now)
    return f"/api/download?t={token}"
