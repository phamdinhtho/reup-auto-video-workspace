"""/api/backup: sao lưu và khôi phục cấu hình (kênh đã lưu, quy trình theo lịch, lịch, Studio); xem services/backup.py"""

import json

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import BackupRestore
from backend.services import backup


router = APIRouter()


@router.get("/api/backup")
async def api_backup_export():
    """Bản sao lưu cấu hình dạng JSON (không có cookie, khoá API, hồ sơ đăng nhập, video)."""
    return await run_in_threadpool(backup.export)


@router.post("/api/backup/restore")
async def api_backup_restore(req: BackupRestore):
    if len(json.dumps(req.bundle, ensure_ascii=False)) > backup.MAX_BYTES:
        raise HTTPException(413, "File sao lưu quá lớn, có thể không phải file của AutoReup.")
    return await run_in_threadpool(backup.restore, req.bundle)
