"""/api/errors: nhật ký lỗi tập trung và khối chẩn đoán để sao chép (xem services/he_thong/nhat_ky_loi.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.services.he_thong import nhat_ky_loi as nhat_ky
from backend.services.kho_video import kho


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/errors")
async def lay_nhat_ky_loi():
    if not kho.LIBRARY_ENABLED:
        return {"events": [], "diagnostics": "", "kinds": nhat_ky.LOAI_SU_KIEN}
    return await run_in_threadpool(nhat_ky.chup_nhat_ky_loi)
