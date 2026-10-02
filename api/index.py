"""Điểm vào cho Vercel (và `uvicorn api.index:app`). Toàn bộ mã nằm ở thư mục backend/."""
import sys
from pathlib import Path

# Thư mục gốc cần nằm trong sys.path để import được gói backend, cả khi chạy trên Vercel
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.main import app  # noqa: E402,F401
