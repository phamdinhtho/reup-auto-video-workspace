"""/api/snapwc: công tắc và trạng thái của đường tải Bilibili qua dịch vụ ngoài snapwc.com (xem tai_ve/services/snap_wc.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.tai_ve.models.yeu_cau import CapNhatCauHinhSnapwc
from backend.tai_ve.services import snap_wc as dich_vu_snapwc


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/snapwc")
async def lay_trang_thai_snapwc():
    return await run_in_threadpool(dich_vu_snapwc.status)


@bo_dinh_tuyen.put("/api/snapwc")
async def cap_nhat_cau_hinh_snapwc(yeu_cau: CapNhatCauHinhSnapwc):
    return await run_in_threadpool(dich_vu_snapwc.set_enabled, yeu_cau.enabled)
