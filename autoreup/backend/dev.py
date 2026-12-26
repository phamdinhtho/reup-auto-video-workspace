"""Chạy local: ứng dụng FastAPI (chỉ API).

    uvicorn backend.dev:app --reload

Giao diện là project riêng `autoreup-web` (React, cổng 5173, gọi API này qua proxy `/api`); giao diện cũ `public/`
đã gỡ 26/11/2026. Ai mở thẳng cổng của AutoReup (trình duyệt tự mở khi chạy run-windows.bat, dấu trang cũ, link
`ket-qua.html?id=...` do server gợi ý) được chuyển sang đúng trang tương ứng của giao diện React tại `AUTOREUP_WEB_URL`.
"""
import os
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import RedirectResponse

from backend.main import app

# Địa chỉ giao diện React. Chỉ nhận http(s) tới máy này (không chuyển người dùng sang máy lạ do biến môi trường gõ sai).
_MAC_DINH = "http://127.0.0.1:5173"


def dia_chi_giao_dien() -> str:
    url = (os.environ.get("AUTOREUP_WEB_URL") or _MAC_DINH).strip().rstrip("/")
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or p.hostname not in ("127.0.0.1", "localhost") or p.username or p.password:
        return _MAC_DINH
    return url


# Trang của giao diện cũ → route của autoreup-web (cùng bảng với chuyenLienKet ở autoreup-web/src/lib/lien-ket.ts)
TRANG_CU = {
    "index.html": "/",
    "tang.html": "/day-chuyen",
    "schedule.html": "/quy-trinh",
    "lich.html": "/lich",                                    # Việc lịch, giữ `?tang=` (chu_y: việc «Chuẩn bị ảnh bìa», 11/12/2026)
    "ket-qua.html": "/ket-qua",
    "library.html": "/kho",
    "noi-dang.html": "/dang",
    "reels.html": "/reels",
    "noi-dung.html": "/noi-dung",
    "download.html": "/tai-video",
    "discover.html": "/kham-pha",
    "saved.html": "/kenh",
    "flow.html": "/chay-thu-cong",
    "edit.html": "/chinh-sua",
    "ai.html": "/ai",
    "health.html": "/kiem-tra",
    "log.html": "/nhat-ky",
}


def dich_den(trang: str, query: str) -> str:
    """Địa chỉ trang React cho một trang cũ (giữ query: `library.html?open=` đổi thành `/kho?mo=`); trang lạ về Trung tâm điều hành."""
    route = TRANG_CU.get(trang, "/")
    if trang == "library.html" and query.startswith("open="):
        query = "mo=" + query[len("open="):]
    return dia_chi_giao_dien() + route + (f"?{query}" if query else "")


@app.get("/", include_in_schema=False)
async def trang_chu():
    return RedirectResponse(dia_chi_giao_dien() + "/", status_code=307)


@app.get("/{trang}.html", include_in_schema=False)
async def trang_cu(trang: str, request: Request):
    return RedirectResponse(dich_den(f"{trang}.html", request.url.query), status_code=307)
