"""Chạy local: ứng dụng FastAPI kèm phục vụ giao diện trong public/ (không dùng trên Vercel).

    uvicorn backend.dev:app --reload
"""
from fastapi.staticfiles import StaticFiles

from backend.config import ROOT
from backend.main import app

# Gắn sau các router để /api/* được ưu tiên; html=True để "/" trả về index.html
app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="public")
