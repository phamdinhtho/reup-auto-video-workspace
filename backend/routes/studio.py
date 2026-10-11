"""/api/studio: gửi thành phẩm sang Social Content Studio để duyệt và đăng Facebook / YouTube (xem services/studio.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas import StudioConfigUpdate, StudioSendRequest
from backend.services import studio


router = APIRouter()


@router.get("/api/studio")
async def api_studio_get():
    return await run_in_threadpool(studio.get_status)


@router.put("/api/studio")
async def api_studio_update(req: StudioConfigUpdate):
    return await run_in_threadpool(studio.update_config, req.url, req.page, req.targets)


@router.post("/api/studio/sync")
async def api_studio_sync():
    return await run_in_threadpool(studio.sync)


@router.post("/api/library/{item_id}/studio")
async def api_studio_send(item_id: str, req: StudioSendRequest | None = None):
    req = req or StudioSendRequest()
    return await run_in_threadpool(studio.send_item, item_id, req.page, req.targets, req.force)
