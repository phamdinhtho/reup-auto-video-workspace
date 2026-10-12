"""POST /api/translate, /api/translate/config (key AI nhập qua giao diện, không bao giờ trả giá trị key)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import TranslateConfig, TranslateRequest
from backend.services import translate as tr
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


@router.get("/api/translate/config")
async def api_translate_config():
    return tr.ai_config_status()


@router.put("/api/translate/config")
async def api_translate_config_save(req: TranslateConfig):
    return tr.save_ai_config(req.provider, req.api_key, req.model, req.base)


@router.delete("/api/translate/config")
async def api_translate_config_delete():
    return tr.delete_ai_config()


@router.post("/api/translate/config/test")
async def api_translate_config_test():
    return await run_in_threadpool(tr.test_ai_config)
