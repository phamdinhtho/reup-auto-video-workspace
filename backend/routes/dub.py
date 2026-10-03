"""/api/dub: trạng thái, tạo tác vụ lồng tiếng, tải kết quả"""

import os
from pathlib import Path
import shutil
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.schemas import DubJob
from backend.services.dub import DUB_LANGS, DUB_MAX_LANGS, _run_dub_job, _tts_installed
from backend.services.jobs import EDIT_DIR, EDITOR_ENABLED, _edit_cleanup, _edit_jobs, _edit_lock, _edit_uploads, _new_job, _probe, _require_editor, _resolve_source
from backend.services.stt import WHISPER_BIN, _stt_api_configured, _whisper_model_path


router = APIRouter()


@router.get("/api/dub/status")
async def api_dub_status():
    model = _whisper_model_path()
    return {
        "enabled": EDITOR_ENABLED,
        "tts": _tts_installed(),
        "whisper": bool(WHISPER_BIN),
        "model": model.exists(),
        "model_name": os.environ.get("WHISPER_MODEL_NAME", "small"),
        "stt_api": _stt_api_configured(),
        "languages": [{"code": k, "name": v[3]} for k, v in DUB_LANGS.items()],
    }


@router.post("/api/dub/jobs")
async def api_dub_create(req: DubJob):
    _require_editor()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    if not req.langs or len(req.langs) > DUB_MAX_LANGS:
        raise HTTPException(400, f"Chọn từ 1 đến {DUB_MAX_LANGS} ngôn ngữ")
    if any(l not in DUB_LANGS for l in req.langs):
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    v = _resolve_source(req.video)
    a = _resolve_source(req.audio)
    if not v and not a:
        raise HTTPException(400, "Chưa chọn nguồn")
    if not req.cues and not (_stt_api_configured() or (WHISPER_BIN and _whisper_model_path().exists())):
        raise HTTPException(400, "Video chưa có lời gốc và máy chưa có bộ nhận dạng giọng nói (xem docs/tinh-nang.md, mục Lồng tiếng).")
    job = _new_job("dub", req.name)
    threading.Thread(target=_run_dub_job, args=(job["id"], req, v, a), daemon=True).start()
    return {"id": job["id"]}


@router.post("/api/dub/jobs/{jid}/files/{key}/as-source")
async def api_dub_as_source(jid: str, key: str):
    """Đăng ký file kết quả (mp4) làm nguồn của tab Chỉnh sửa, trả thông tin như khi tải file lên."""
    _require_editor()
    job = _edit_jobs.get(jid)
    entry = (job or {}).get("files", {}).get(key) if job else None
    if not job or job["status"] != "done" or not entry or Path(entry[0]).suffix != ".mp4" or not Path(entry[0]).exists():
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    _edit_cleanup()
    uid = uuid.uuid4().hex[:12]
    dst = EDIT_DIR / "uploads" / f"{uid}.mp4"
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(entry[0], dst)                      # cùng ổ đĩa thì không tốn thêm dung lượng
    except OSError:
        shutil.copyfile(entry[0], dst)
    try:
        info = await run_in_threadpool(_probe, str(dst))
    except Exception as e:
        dst.unlink(missing_ok=True)
        raise HTTPException(422, str(e)[:200])
    with _edit_lock:
        _edit_uploads[uid] = {"path": str(dst), "created": time.time(), **info}
    return {"id": uid, "name": entry[1], "size": dst.stat().st_size, **info}


@router.get("/api/dub/jobs/{jid}/files/{key}")
async def api_dub_file(jid: str, key: str):
    job = _edit_jobs.get(jid)
    entry = (job or {}).get("files", {}).get(key) if job else None
    if not job or job["status"] != "done" or not entry or not Path(entry[0]).exists():
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    return FileResponse(entry[0], filename=entry[1])
