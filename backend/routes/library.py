"""/api/library: kho lưu file video thật trên máy chạy ClipNest (xem services/library.py)"""

import re
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from backend.config import ROOT
from backend.schemas import LibraryCheck, LibrarySave
from backend.services import library as lib


router = APIRouter()


def _dir_label() -> str:
    try:
        return str(lib.LIBRARY_DIR.relative_to(ROOT))
    except ValueError:
        return str(lib.LIBRARY_DIR)


@router.get("/api/library")
async def api_library_list():
    if not lib.LIBRARY_ENABLED:
        return {"enabled": False, "items": [], "jobs": [], "count": 0, "bytes": 0, "dir": ""}
    items = [lib.public_item(i) for i in lib.list_items()]
    return {
        "enabled": True, "items": items, "jobs": lib.active_jobs(), "dir": _dir_label(),
        "count": len(items), "bytes": sum(i["size"] for i in items),
    }


@router.post("/api/library")
async def api_library_save(req: LibrarySave):
    return lib.start_save(req.url.strip())


@router.post("/api/library/check")
async def api_library_check(req: LibraryCheck):
    if not lib.LIBRARY_ENABLED:
        return {"found": {}}
    return {"found": lib.check_urls(req.urls)}


@router.get("/api/library/jobs/{job_id}")
async def api_library_job(job_id: str):
    st = lib.job_state(job_id)
    if not st:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return st


@router.delete("/api/library/jobs/{job_id}")
async def api_library_job_cancel(job_id: str):
    if not lib.cancel_job(job_id):
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return {"ok": True}


@router.get("/api/library/{item_id}/file")
async def api_library_file(item_id: str, download: bool = False, name: str = Query("", max_length=200)):
    lib.require_library()
    item = lib.get_item(item_id)
    path = lib._file_path(item) if item else None
    if not item or not path.is_file():
        raise HTTPException(404, "Không tìm thấy file trong kho")
    filename = lib.display_name(item, name)
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path, media_type=f"video/{item.get('ext') or 'mp4'}" if item.get("ext") in ("mp4", "webm") else None,
        headers={"Content-Disposition": f"{disposition}; filename=\"{re.sub(r'[^A-Za-z0-9._-]', '_', filename)}\"; filename*=UTF-8\'\'{quote(filename)}"},
    )


@router.get("/api/library/{item_id}/thumb")
async def api_library_thumb(item_id: str):
    lib.require_library()
    item = lib.get_item(item_id)
    if not item or not item.get("thumb") or not (lib.FILES_DIR / item["thumb"]).is_file():
        raise HTTPException(404, "Không có ảnh xem trước")
    return FileResponse(lib.FILES_DIR / item["thumb"], media_type="image/jpeg")


@router.delete("/api/library/{item_id}")
async def api_library_delete(item_id: str):
    lib.require_library()
    if not lib.delete_item(item_id):
        raise HTTPException(404, "Không tìm thấy mục trong kho")
    return {"ok": True}
