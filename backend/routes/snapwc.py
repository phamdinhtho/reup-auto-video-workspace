"""/api/snapwc: công tắc và trạng thái của đường tải Bilibili qua dịch vụ ngoài snapwc.com (xem services/snapwc.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas import SnapwcUpdate
from backend.services import snapwc


router = APIRouter()


@router.get("/api/snapwc")
async def api_snapwc_get():
    return await run_in_threadpool(snapwc.status)


@router.put("/api/snapwc")
async def api_snapwc_set(req: SnapwcUpdate):
    return await run_in_threadpool(snapwc.set_enabled, req.enabled)
