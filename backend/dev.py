"""Chạy local: ứng dụng FastAPI kèm phục vụ giao diện trong public/.

    uvicorn backend.dev:app --reload
"""
from fastapi.staticfiles import StaticFiles

from backend.shared.constants.cau_hinh import THU_MUC_GOC
from backend.main import app

PUBLIC_DIR = THU_MUC_GOC / "public"
COOKIE_NAME = "ar_static"


def _static_version() -> str:
    """Dấu của bộ giao diện hiện tại: thời điểm sửa gần nhất của mọi tệp trong public/. Đổi mỗi khi giao diện đổi."""
    try:
        return str(int(max(f.stat().st_mtime for f in PUBLIC_DIR.rglob("*") if f.is_file())))
    except (OSError, ValueError):
        return "0"


STATIC_VERSION = _static_version()

class NoCacheStaticFiles(StaticFiles):
    """Giao diện thay đổi liên tục khi phát triển: yêu cầu trình duyệt luôn hỏi lại server (ETag, nhận 304 nếu chưa đổi).
    Không có Cache-Control thì trình duyệt tự giữ JS/CSS cũ theo Last-Modified và người dùng thấy bản lỗi thời."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


@app.middleware("http")
async def flush_stale_browser_cache(request, call_next):
    """Trình duyệt đã giữ JS/CSS cũ từ lúc server chưa gửi Cache-Control sẽ không tự hỏi lại. Một lần cho mỗi bản giao
    diện, trả header `Clear-Site-Data: "cache"` (kèm cookie đánh dấu) để trình duyệt bỏ bộ nhớ đệm của địa chỉ này; lần
    tải trang kế tiếp lấy bản mới. Chỉ gắn vào yêu cầu GET trang/API, không phải mỗi tệp tĩnh."""
    response = await call_next(request)
    if request.method == "GET" and request.cookies.get(COOKIE_NAME) != STATIC_VERSION:
        path = request.url.path
        if path == "/" or path.startswith("/api/") or path.endswith(".html"):
            response.headers["Clear-Site-Data"] = '"cache"'
            response.set_cookie(COOKIE_NAME, STATIC_VERSION, max_age=365 * 24 * 3600, samesite="lax", path="/")
    return response


# Gắn sau các router để /api/* được ưu tiên; html=True để "/" trả về index.html
app.mount("/", NoCacheStaticFiles(directory=PUBLIC_DIR, html=True), name="public")
