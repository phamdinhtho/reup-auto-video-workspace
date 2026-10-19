"""/api/stt: tải mô hình whisper và nhận dạng giọng nói"""

import os
import threading

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.mo_hinh import ModelReq, SttJob
from backend.services.he_thong.co_so_tac_vu import _new_job, _require_editor, _resolve_source
from backend.services.giong_noi.nhan_dang_giong import _detect_language, _run_model_job, _run_stt_job


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.post("/api/stt/model")
async def tai_mo_hinh_nhan_dang(yeu_cau: ModelReq):
    _require_editor()
    os.environ["WHISPER_MODEL_NAME"] = yeu_cau.name
    tac_vu = _new_job("model")
    threading.Thread(target=_run_model_job, args=(tac_vu, yeu_cau.name), daemon=True).start()
    return {"id": tac_vu["id"]}


@bo_dinh_tuyen.post("/api/stt/detect")
async def phat_hien_ngon_ngu_noi(yeu_cau: SttJob):
    """Phát hiện ngôn ngữ nói từ 30 giây đầu của âm thanh."""
    _require_editor()
    nguon = _resolve_source(yeu_cau.audio) or _resolve_source(yeu_cau.video)
    if not nguon:
        raise HTTPException(400, "Chưa chọn nguồn")
    try:
        return await run_in_threadpool(_detect_language, str(nguon[0]))
    except Exception as loi:
        raise HTTPException(422, str(loi)[:300])


@bo_dinh_tuyen.post("/api/stt/jobs")
async def tao_tac_vu_nhan_dang(yeu_cau: SttJob):
    _require_editor()
    nguon = _resolve_source(yeu_cau.audio) or _resolve_source(yeu_cau.video)
    if not nguon:
        raise HTTPException(400, "Chưa chọn nguồn")
    tac_vu = _new_job("stt")
    threading.Thread(target=_run_stt_job, args=(tac_vu, str(nguon[0])), daemon=True).start()
    return {"id": tac_vu["id"]}
