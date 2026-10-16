"""/api/attention: việc cần người dùng để mắt tới (video lỗi, Studio lỗi, cookie hết hạn, ổ đĩa đầy...) cho Tổng quan."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.services import attention
from backend.services import library as lib


router = APIRouter()


@router.get("/api/attention")
async def api_attention():
    if not lib.LIBRARY_ENABLED:
        return {"entries": [], "errors": 0}
    return await run_in_threadpool(attention.snapshot)
