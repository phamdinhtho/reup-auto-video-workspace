"""Server so sánh: backend hiện tại + một thư mục giao diện bất kỳ (biến môi trường PUBLIC_DIR).

Dùng bởi run.py --against <git ref>: giao diện của phiên bản cũ được xuất từ git và chạy trên cùng backend, để so
hành vi trang cũ/mới. Chạy: PUBLIC_DIR=<thư mục public> uvicorn tests.browser.serve_public:app
"""

import os
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from backend.main import app

app.mount("/", StaticFiles(directory=Path(os.environ["PUBLIC_DIR"]), html=True), name="public")
