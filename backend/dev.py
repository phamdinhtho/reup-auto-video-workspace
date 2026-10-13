"""Chạy local: ứng dụng FastAPI kèm phục vụ giao diện trong public/.

    uvicorn backend.dev:app --reload
"""
from fastapi.staticfiles import StaticFiles

from backend.config import ROOT
from backend.main import app

class NoCacheStaticFiles(StaticFiles):
    """Giao diện thay đổi liên tục khi phát triển: yêu cầu trình duyệt luôn hỏi lại server (ETag, nhận 304 nếu chưa đổi).
    Không có Cache-Control thì trình duyệt tự giữ JS/CSS cũ theo Last-Modified và người dùng thấy bản lỗi thời."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


# Gắn sau các router để /api/* được ưu tiên; html=True để "/" trả về index.html
app.mount("/", NoCacheStaticFiles(directory=ROOT / "public", html=True), name="public")
