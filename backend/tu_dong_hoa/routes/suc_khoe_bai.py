"""/api/suc-khoe-bai: hạn chế và chế độ hiển thị của bài YouTube đã đăng (cột "Thông báo" của YouTube Studio); xem tu_dong_hoa/services/suc_khoe_bai.py.
Chỉ đọc trên nền tảng."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.tu_dong_hoa.services import suc_khoe_bai


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/suc-khoe-bai")
async def lay_suc_khoe_bai():
    return await run_in_threadpool(suc_khoe_bai.da_luu)


@bo_dinh_tuyen.post("/api/suc-khoe-bai/kiem")
async def kiem_suc_khoe_bai():
    """Đọc ở luồng nền (mở YouTube Studio > Nội dung của từng kênh nơi đăng, không bấm gì); hỏi lại GET để xem kết quả."""
    return await run_in_threadpool(suc_khoe_bai.chay_nen)
