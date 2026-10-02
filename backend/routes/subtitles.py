"""GET /api/subtitles"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.services.platforms import detect_platform
from backend.services.subtitles import get_subtitles


router = APIRouter()


@router.get("/api/subtitles")
async def api_subtitles(url: str = Query(..., max_length=500)):
    url = url.strip()
    if detect_platform(url) != "YouTube":
        raise HTTPException(400, "Phụ đề hiện chỉ hỗ trợ video YouTube")
    try:
        return await run_in_threadpool(get_subtitles, url)
    except Exception as e:
        msg = str(e)
        if "429" in msg:
            raise HTTPException(429, "YouTube đang giới hạn lấy phụ đề, hãy thử lại sau ít phút.")
        if "Sign in to confirm" in msg:
            raise HTTPException(
                422,
                "YouTube đang chặn yêu cầu từ máy chủ. Hãy thử lại sau hoặc cấu hình cookie YouTube (xem docs/cai-dat.md, mục Cookie).",
            )
        raise HTTPException(422, f"Không lấy được phụ đề: {msg[:200]}")
