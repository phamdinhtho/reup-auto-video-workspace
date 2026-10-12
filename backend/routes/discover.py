"""GET /api/discover"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.services.discover import (
    DISCOVER_MAX_LIMIT,
    DISCOVER_OFFSET_MAX,
    DISCOVER_UNSUPPORTED,
    REGION_PLATFORMS,
    discover_bilibili,
    discover_youtube,
)
from backend.services.translate import CJK_RE, translate_texts


router = APIRouter()


@router.get("/api/discover")
async def api_discover(
    region: Literal["vn", "cn"] = "vn",
    platform: Literal["youtube", "tiktok", "douyin", "bilibili"] = "youtube",
    q: str = Query(..., min_length=1, max_length=100),
    sort: Literal["relevance", "popular", "new"] = "popular",
    period: Literal["any", "hour", "today", "week", "month", "year"] = "any",
    limit: int = Query(12, ge=1, le=DISCOVER_MAX_LIMIT),
    offset: int = Query(0, ge=0, le=DISCOVER_OFFSET_MAX),
    query_lang: Literal["auto", "none", "en", "zh-CN", "ja", "ko"] = "auto",
):
    query = q.strip()
    if not query:
        raise HTTPException(400, "Chủ đề không được để trống")
    if platform not in REGION_PLATFORMS[region]:
        raise HTTPException(400, "Nền tảng này không có ở khu vực đã chọn")
    if platform in DISCOVER_UNSUPPORTED:
        raise HTTPException(501, DISCOVER_UNSUPPORTED[platform])
    # Ngôn ngữ dịch từ khoá: "auto" = chỉ dịch tiếng Việt sang tiếng Trung ở khu vực cn
    # (tên riêng/tiếng Anh giữ nguyên); ngôn ngữ cụ thể = dịch nếu từ khoá chưa ở ngôn ngữ đó
    search_query = query
    target = None
    if query_lang == "auto":
        target = "zh-CN" if region == "cn" and not CJK_RE.search(query) else None
    elif query_lang != "none":
        target = query_lang
    if target:
        (tr,) = await run_in_threadpool(translate_texts, [query], target)
        src = (tr.get("src") or "").split("-")[0]
        wanted = src == "vi" if query_lang == "auto" else src not in ("", target.split("-")[0])
        if wanted and not tr.get("error") and tr.get("text"):
            search_query = tr["text"]
    try:
        if platform == "bilibili":
            items = await run_in_threadpool(
                discover_bilibili, search_query, sort, period, limit, offset
            )
        else:
            items = await run_in_threadpool(
                discover_youtube, search_query, sort, period, limit, region, offset
            )
    except Exception as e:
        raise HTTPException(422, f"Không lấy được danh sách video: {e}")
    return {
        "region": region,
        "platform": "Bilibili" if platform == "bilibili" else "YouTube",
        "query": query,
        "search_query": search_query,
        "items": items,
        "has_more": len(items) >= limit and offset + limit < DISCOVER_OFFSET_MAX,
    }
