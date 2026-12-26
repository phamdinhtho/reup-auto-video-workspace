"""/api/errors: nhật ký lỗi tập trung và khối chẩn đoán để sao chép (xem he_thong/services/nhat_ky_loi.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.services import nhat_ky_loi as nhat_ky
from backend.kho_video.services import kho


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/errors")
async def lay_nhat_ky_loi():
    if not kho.LIBRARY_ENABLED:
        return {"events": [], "diagnostics": "", "kinds": nhat_ky.LOAI_SU_KIEN}
    return await run_in_threadpool(nhat_ky.chup_nhat_ky_loi)
