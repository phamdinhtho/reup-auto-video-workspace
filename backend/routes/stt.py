"""/api/stt: tải mô hình whisper và nhận dạng giọng nói"""

import os
import threading

from fastapi import APIRouter, HTTPException

from backend.schemas import ModelReq, SttJob
from backend.services.jobs import _new_job, _require_editor, _resolve_source
from backend.services.stt import _run_model_job, _run_stt_job


router = APIRouter()


@router.post("/api/stt/model")
async def api_stt_model(req: ModelReq):
    _require_editor()
    os.environ["WHISPER_MODEL_NAME"] = req.name
    job = _new_job("model")
    threading.Thread(target=_run_model_job, args=(job, req.name), daemon=True).start()
    return {"id": job["id"]}


@router.post("/api/stt/jobs")
async def api_stt_create(req: SttJob):
    _require_editor()
    src = _resolve_source(req.audio) or _resolve_source(req.video)
    if not src:
        raise HTTPException(400, "Chưa chọn nguồn")
    job = _new_job("stt")
    threading.Thread(target=_run_stt_job, args=(job, str(src[0])), daemon=True).start()
    return {"id": job["id"]}
