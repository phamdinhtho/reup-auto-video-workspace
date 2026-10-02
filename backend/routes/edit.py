"""/api/edit: trạng thái, tải file lên, tạo tác vụ chỉnh sửa, tải kết quả"""

from pathlib import Path
import re
import shutil
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException, Query, Request as HTTPRequest
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.schemas import EditJob
from backend.services.editor import EDIT_IMAGE_EXTS, EDIT_UPLOAD_EXTS, EDIT_UPLOAD_MAX, _build_ffmpeg, _run_edit_job
from backend.services.jobs import EDITOR_ENABLED, EDIT_DIR, _edit_cleanup, _edit_jobs, _edit_lock, _edit_uploads, _ffmpeg_filters, _probe, _require_editor, _resolve_source, _write_srt


router = APIRouter()


@router.get("/api/edit/status")
async def api_edit_status():
    return {
        "enabled": EDITOR_ENABLED,
        "burn": EDITOR_ENABLED and "subtitles" in _ffmpeg_filters(),   # đốt phụ đề cần libass
    }


@router.post("/api/edit/upload")
async def api_edit_upload(request: HTTPRequest, name: str = Query("video", max_length=200)):
    _require_editor()
    ext = Path(name).suffix.lower()
    if ext not in EDIT_UPLOAD_EXTS | EDIT_IMAGE_EXTS:
        raise HTTPException(400, "Định dạng file chưa được hỗ trợ")
    _edit_cleanup()
    uid = uuid.uuid4().hex[:12]
    path = EDIT_DIR / "uploads" / f"{uid}{ext}"
    path.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with open(path, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > EDIT_UPLOAD_MAX:
                    raise HTTPException(413, "File quá lớn (tối đa 2 GB)")
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, "File rỗng")
        info = await run_in_threadpool(_probe, str(path))
    except HTTPException:
        path.unlink(missing_ok=True)
        raise
    except Exception as e:
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(e)[:200])
    with _edit_lock:
        _edit_uploads[uid] = {"path": str(path), "created": time.time(), **info}
    return {"id": uid, "name": Path(name).name[:200], "size": size, **info}


@router.post("/api/edit/jobs")
async def api_edit_create(req: EditJob):
    _require_editor()
    if req.start < 0 or (req.end is not None and req.end <= req.start):
        raise HTTPException(400, "Khoảng cắt không hợp lệ")
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", req.name).strip("._")[:150] or "video"
    if req.output == "srt":
        # Chỉ xuất file phụ đề (có thể cắt theo khoảng thời gian), không dùng ffmpeg và không cần nguồn video
        if not req.subtitles:
            raise HTTPException(400, "Chưa có phụ đề để xuất")
        _edit_cleanup()
        jid = uuid.uuid4().hex[:12]
        job_dir = EDIT_DIR / "jobs" / jid
        job_dir.mkdir(parents=True, exist_ok=True)
        span = (req.end - req.start) if req.end is not None else None
        if _write_srt(job_dir / "subs.srt", req.subtitles.cues, req.start, span) == 0:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(400, "Không có dòng phụ đề nào nằm trong đoạn đã chọn")
        lang = re.sub(r"[^A-Za-z-]", "", req.subtitles.lang)[:8] or "vi"
        with _edit_lock:
            _edit_jobs[jid] = {"id": jid, "status": "done", "percent": 100.0, "error": None, "created": time.time(),
                               "name": f"{base}.{lang}.srt", "size": (job_dir / "subs.srt").stat().st_size,
                               "filename": "subs.srt", "srt_name": None}
        return {"id": jid}
    v = _resolve_source(req.video)
    a = _resolve_source(req.audio)
    length = (req.end - req.start) if req.end is not None else (
        (req.duration - req.start) if req.duration and req.duration > req.start else None
    )
    width = None
    if req.logo and v:
        if req.logo.source.kind != "upload":
            raise HTTPException(400, "Logo phải là ảnh tải lên")
        vinfo = v[2]
        if vinfo is None:                                   # nguồn là link: hỏi ffprobe để biết chiều rộng hình
            try:
                vinfo = await run_in_threadpool(_probe, v[0])
            except Exception:
                vinfo = {}
        width = vinfo.get("width")
    _edit_cleanup()
    jid = uuid.uuid4().hex[:12]
    job_dir = EDIT_DIR / "jobs" / jid
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        cmd = _build_ffmpeg(job_dir, req, v, a, length, width)
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    job = {"id": jid, "status": "queued", "percent": 0.0, "error": None, "created": time.time(),
           "name": f"{base}.{req.output}", "size": None, "filename": None,
           "srt_name": f"{base}.{re.sub(r'[^A-Za-z-]', '', req.subtitles.lang)[:8] or 'vi'}.srt"
           if req.subtitles and req.subtitles.mode == "file" else None}
    with _edit_lock:
        _edit_jobs[jid] = job
    threading.Thread(target=_run_edit_job, args=(jid, cmd, job_dir, length), daemon=True).start()
    return {"id": jid}


@router.get("/api/edit/jobs/{jid}/file")
async def api_edit_file(jid: str):
    job = _edit_jobs.get(jid)
    if not job or job["status"] != "done":
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    path = EDIT_DIR / "jobs" / jid / job["filename"]
    if not path.exists():
        raise HTTPException(404, "File đã bị xoá")
    return FileResponse(path, filename=job["name"])


@router.get("/api/edit/jobs/{jid}/subtitles")
async def api_edit_subtitles(jid: str):
    job = _edit_jobs.get(jid)
    path = EDIT_DIR / "jobs" / jid / "subs.srt"
    if not job or not job.get("srt_name") or not path.exists():
        raise HTTPException(404, "Không có file phụ đề")
    return FileResponse(path, filename=job["srt_name"], media_type="application/x-subrip")
