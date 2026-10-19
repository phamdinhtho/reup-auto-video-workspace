"""/api/attention: việc cần người dùng để mắt tới (video lỗi, Studio lỗi, cookie hết hạn, ổ đĩa đầy...) cho Tổng quan."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.services.he_thong import chu_y
from backend.services.kho_video import kho


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/attention")
async def lay_muc_chu_y():
    if not kho.LIBRARY_ENABLED:
        return {"entries": [], "errors": 0}
    return await run_in_threadpool(chu_y.chup_trang_thai)
