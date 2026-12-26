"""/api/health: trang Kiểm tra tính năng. Danh sách kiểm tra và chạy từng kiểm tra một (xem he_thong/services/kiem_tra_tinh_nang.py)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.models.yeu_cau import YeuCauKiemTra
from backend.he_thong.services import kiem_tra_tinh_nang as kiem_tra


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/health/checks")
async def lay_danh_sach_kiem_tra():
    return kiem_tra.danh_sach()


@bo_dinh_tuyen.post("/api/health/run/{ma}")
async def chay_kiem_tra(ma: str, yeu_cau: YeuCauKiemTra | None = None):
    """Chạy MỘT kiểm tra (giao diện gọi song song nhiều kiểm tra). Kết quả lỗi vẫn trả 200 với status = fail."""
    if not kiem_tra.co_kiem_tra(ma):
        raise HTTPException(404, "Không có kiểm tra này")
    yeu_cau = yeu_cau or YeuCauKiemTra()
    return await run_in_threadpool(kiem_tra.chay, ma, {"url": yeu_cau.url, "sau": yeu_cau.sau})
