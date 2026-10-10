"""POST /api/translate"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import TranslateRequest
from backend.services.translate import TRANSLATE_MAX_ITEMS, translate_status, translate_texts


router = APIRouter()


@router.post("/api/translate")
async def api_translate(req: TranslateRequest):
    if len(req.texts) > TRANSLATE_MAX_ITEMS:
        raise HTTPException(400, f"Tối đa {TRANSLATE_MAX_ITEMS} đoạn mỗi lần dịch")
    items = await run_in_threadpool(translate_texts, req.texts, req.target, req.genre, req.note)
    return {"target": req.target, "translations": items, "warning": translate_status()["warning"]}


@router.get("/api/translate/status")
async def api_translate_status():
    return translate_status()
