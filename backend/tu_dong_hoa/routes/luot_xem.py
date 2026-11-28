"""/api/luot-xem: lượt xem sau khi đăng theo từng quy trình (xem tu_dong_hoa/services/luot_xem.py). Chỉ đọc trên nền tảng."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.tu_dong_hoa.services import luot_xem


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/luot-xem")
async def lay_luot_xem():
    return await run_in_threadpool(luot_xem.trang_thai)


@bo_dinh_tuyen.post("/api/luot-xem/cap-nhat")
async def cap_nhat_luot_xem():
    """Đo lượt xem ngay ở luồng nền (mở TikTok Studio / Business Suite để đọc, không bấm gì); hỏi lại GET để xem kết quả."""
    return await run_in_threadpool(luot_xem.chay_nen)
