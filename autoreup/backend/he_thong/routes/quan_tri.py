"""/api/quan-tri: số liệu cho trang Tổng quan dạng quản trị (trạng thái AI, hệ thống, hiệu quả từng công đoạn, sản lượng). Chỉ đọc."""

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.services import quan_tri

bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/quan-tri")
async def lay_so_lieu_quan_tri(so_ngay: int = Query(7, ge=1, le=90)):
    """Xem he_thong/services/quan_tri.py. Không mở trình duyệt, không gọi mạng; nhóm nào đọc lỗi thì trống và có lý do ở `loi`."""
    return await run_in_threadpool(quan_tri.tong_hop, so_ngay)
