"""/api/stt: tải mô hình whisper và nhận dạng giọng nói"""

import os
import threading

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.giong_noi.models.long_tieng import ModelReq, SttJob
from backend.shared.tac_vu.co_so_tac_vu import _tac_vu_moi, _yeu_cau_bien_tap, _giai_nguon
from backend.giong_noi.services.nhan_dang_giong import _detect_language, _run_model_job, _run_stt_job


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.post("/api/stt/model")
async def tai_mo_hinh_nhan_dang(yeu_cau: ModelReq):
    _yeu_cau_bien_tap()
    os.environ["WHISPER_MODEL_NAME"] = yeu_cau.name
    tac_vu = _tac_vu_moi("model")
    threading.Thread(target=_run_model_job, args=(tac_vu, yeu_cau.name), daemon=True).start()
    return {"id": tac_vu["id"]}


@bo_dinh_tuyen.post("/api/stt/detect")
async def phat_hien_ngon_ngu_noi(yeu_cau: SttJob):
    """Phát hiện ngôn ngữ nói từ 30 giây đầu của âm thanh."""
    _yeu_cau_bien_tap()
    nguon = _giai_nguon(yeu_cau.audio) or _giai_nguon(yeu_cau.video)
    if not nguon:
        raise HTTPException(400, "Chưa chọn nguồn")
    try:
        return await run_in_threadpool(_detect_language, str(nguon[0]))
    except Exception as loi:
        raise HTTPException(422, str(loi)[:300])


@bo_dinh_tuyen.post("/api/stt/jobs")
async def tao_tac_vu_nhan_dang(yeu_cau: SttJob):
    _yeu_cau_bien_tap()
    nguon = _giai_nguon(yeu_cau.audio) or _giai_nguon(yeu_cau.video)
    if not nguon:
        raise HTTPException(400, "Chưa chọn nguồn")
    tac_vu = _tac_vu_moi("stt")
    threading.Thread(target=_run_stt_job, args=(tac_vu, str(nguon[0])), daemon=True).start()
    return {"id": tac_vu["id"]}
