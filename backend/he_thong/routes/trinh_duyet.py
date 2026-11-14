"""/api/browser: xem trình duyệt dùng chung đang mở những cửa sổ nào; xem service trinh_duyet_chung."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.shared.trinh_duyet import trinh_duyet_chung as dich_vu_trinh_duyet


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/browser")
async def trang_thai_trinh_duyet():
    """Bật chưa, có hiện không, đang chạy không và các cửa sổ: owner = autoreup (của một tính năng) hoặc other (cửa sổ chính, tab bạn tự mở).
    Chỉ có tên miền, không có địa chỉ đầy đủ hay tiêu đề."""
    return await run_in_threadpool(dich_vu_trinh_duyet.trang_thai)
