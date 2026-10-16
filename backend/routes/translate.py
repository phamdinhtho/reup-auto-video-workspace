"""POST /api/translate, /api/translate/keys (key AI nhập qua giao diện, không bao giờ trả giá trị key)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import (
    AiConnectionTest, AiEnabledSet, AiKeyCreate, AiKeyUpdate, AiModelsPreview, TranslateRequest, WebChatSet,
)
from backend.services import geminiweb
from backend.services import metaweb
from backend.services import translate as tr
from backend.services import webchat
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


# Dịch bằng trang web chat (DeepSeek) qua cửa sổ trình duyệt đăng nhập sẵn; không có key nào đi qua các route này
@router.get("/api/translate/web")
async def api_webchat_status():
    return webchat.status()


@router.put("/api/translate/web")
async def api_webchat_set(req: WebChatSet):
    return webchat.set_enabled(req.enabled)


@router.post("/api/translate/web/login")
async def api_webchat_login():
    return webchat.login_start()


@router.post("/api/translate/web/login/cancel")
async def api_webchat_login_cancel():
    return webchat.login_cancel()


@router.post("/api/translate/web/check")
async def api_webchat_check():
    """Kiểm tra kết nối nhanh (không nhờ AI dịch): đã đăng nhập và thấy ô chat. Lỗi thì 502 kèm lý do."""
    try:
        return await run_in_threadpool(webchat.check)
    except webchat.WebChatError as e:
        raise HTTPException(502, str(e))


@router.post("/api/translate/web/test")
async def api_webchat_test():
    return await run_in_threadpool(tr.test_webchat)


# Tạo ảnh bìa tiếng Việt bằng trang web Gemini (cửa sổ trình duyệt đăng nhập sẵn, hồ sơ riêng với DeepSeek)
@router.get("/api/thumbnail/gemini")
async def api_gemini_status():
    return geminiweb.status()


@router.put("/api/thumbnail/gemini")
async def api_gemini_set(req: WebChatSet):
    return geminiweb.set_enabled(req.enabled)


@router.post("/api/thumbnail/gemini/login")
async def api_gemini_login():
    return geminiweb.login_start()


@router.post("/api/thumbnail/gemini/login/cancel")
async def api_gemini_login_cancel():
    return geminiweb.login_cancel()


@router.post("/api/thumbnail/gemini/test")
async def api_gemini_test():
    """Kiểm tra phiên đăng nhập: chỉ mở trang và tìm ô chat, không gửi gì và không tốn lượt tạo ảnh."""
    try:
        return await run_in_threadpool(geminiweb.check)
    except geminiweb.GeminiWebError as e:
        raise HTTPException(502, str(e))


@router.get("/api/translate/keys")
async def api_ai_keys():
    return tr.ai_keys_status()


# Công tắc dịch bằng API key (Google AI Studio/Gemini...): tắt thì key vẫn được giữ nhưng không dùng
@router.put("/api/translate/api")
async def api_ai_enabled(req: AiEnabledSet):
    return tr.set_api_enabled(req.enabled)


@router.post("/api/translate/keys")
async def api_ai_key_add(req: AiKeyCreate):
    return tr.add_ai_key(req.provider, req.api_key, req.model, req.base, req.label)


# Liệt kê model cho key chưa lưu: key nằm trong body (không đưa lên URL), server không ghi log
@router.post("/api/translate/models")
async def api_ai_models_preview(req: AiModelsPreview):
    return await run_in_threadpool(tr.preview_ai_models, req.provider, req.api_key, req.base, req.key_id)


# Kiểm tra kết nối bằng giá trị đang nhập trong form (thêm hoặc sửa), chưa cần lưu
@router.post("/api/translate/test")
async def api_ai_connection_test(req: AiConnectionTest):
    return await run_in_threadpool(tr.test_ai_connection, req.provider, req.api_key, req.base, req.model, req.key_id)


@router.patch("/api/translate/keys/{kid}")
async def api_ai_key_update(kid: str, req: AiKeyUpdate):
    return tr.update_ai_key(kid, req.label, req.model, req.api_key, req.base)


@router.delete("/api/translate/keys/{kid}")
async def api_ai_key_delete(kid: str):
    return tr.delete_ai_key(kid)


@router.post("/api/translate/keys/{kid}/activate")
async def api_ai_key_activate(kid: str):
    return tr.activate_ai_key(kid)


@router.get("/api/translate/keys/{kid}/models")
async def api_ai_key_models(kid: str):
    return await run_in_threadpool(tr.list_ai_models, kid)


@router.post("/api/translate/keys/{kid}/test")
async def api_ai_key_test(kid: str):
    return await run_in_threadpool(tr.test_ai_key, kid)


# Meta AI qua trang web (thử nghiệm: phân tích video, chưa nối vào quy trình): đăng nhập và kiểm tra phiên, hồ sơ riêng
@router.get("/api/meta")
async def api_meta_status():
    return metaweb.status()


@router.post("/api/meta/login")
async def api_meta_login():
    return metaweb.login_start()


@router.post("/api/meta/login/cancel")
async def api_meta_login_cancel():
    return metaweb.login_cancel()


@router.post("/api/meta/test")
async def api_meta_test():
    """Kiểm tra phiên đăng nhập: chỉ mở trang và tìm ô nhập, không gửi gì."""
    try:
        return await run_in_threadpool(metaweb.check)
    except metaweb.MetaWebError as e:
        raise HTTPException(502, str(e))
