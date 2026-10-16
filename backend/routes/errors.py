"""/api/errors: nhật ký lỗi tập trung và khối chẩn đoán để sao chép (xem services/errorlog.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.services import errorlog
from backend.services import library as lib


router = APIRouter()


@router.get("/api/errors")
async def api_errors():
    if not lib.LIBRARY_ENABLED:
        return {"events": [], "diagnostics": "", "kinds": errorlog.KINDS}
    return await run_in_threadpool(errorlog.snapshot)
