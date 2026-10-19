"""GET /api/discover"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.services.tai_ve.kham_pha import (
    DISCOVER_MAX_LIMIT as SO_KET_QUA_TOI_DA,
    DISCOVER_OFFSET_MAX as DO_DOI_TOI_DA,
    DISCOVER_UNSUPPORTED as NEN_TANG_CHUA_HO_TRO,
    REGION_PLATFORMS as NEN_TANG_THEO_KHU_VUC,
    discover_bilibili as kham_pha_bilibili,
    discover_youtube as kham_pha_youtube,
)
from backend.services.ai.dich import CJK_RE as MA_CHU_CJK, translate_texts as dich_van_ban


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/discover")
async def kham_pha_video(
    khu_vuc: Literal["vn", "cn"] = Query("vn", alias="region"),
    nen_tang: Literal["youtube", "tiktok", "douyin", "bilibili"] = Query("youtube", alias="platform"),
    chu_de: str = Query(..., alias="q", min_length=1, max_length=100),
    cach_sap_xep: Literal["relevance", "popular", "new"] = Query("popular", alias="sort"),
    khoang_thoi_gian: Literal["any", "hour", "today", "week", "month", "year"] = Query("any", alias="period"),
    gioi_han: int = Query(12, alias="limit", ge=1, le=SO_KET_QUA_TOI_DA),
    do_doi: int = Query(0, alias="offset", ge=0, le=DO_DOI_TOI_DA),
    ngon_ngu_tu_khoa: Literal["auto", "none", "en", "zh-CN", "ja", "ko"] = Query("auto", alias="query_lang"),
):
    tu_khoa = chu_de.strip()
    if not tu_khoa:
        raise HTTPException(400, "Chủ đề không được để trống")
    if nen_tang not in NEN_TANG_THEO_KHU_VUC[khu_vuc]:
        raise HTTPException(400, "Nền tảng này không có ở khu vực đã chọn")
    if nen_tang in NEN_TANG_CHUA_HO_TRO:
        raise HTTPException(501, NEN_TANG_CHUA_HO_TRO[nen_tang])
    # Ngôn ngữ dịch từ khoá: "auto" = chỉ dịch tiếng Việt sang tiếng Trung ở khu vực cn
    # (tên riêng/tiếng Anh giữ nguyên); ngôn ngữ cụ thể = dịch nếu từ khoá chưa ở ngôn ngữ đó
    tu_khoa_tim_kiem = tu_khoa
    ngon_ngu_dich = None
    if ngon_ngu_tu_khoa == "auto":
        ngon_ngu_dich = "zh-CN" if khu_vuc == "cn" and not MA_CHU_CJK.search(tu_khoa) else None
    elif ngon_ngu_tu_khoa != "none":
        ngon_ngu_dich = ngon_ngu_tu_khoa
    if ngon_ngu_dich:
        (ban_dich,) = await run_in_threadpool(dich_van_ban, [tu_khoa], ngon_ngu_dich)
        ngon_ngu_nguon = (ban_dich.get("src") or "").split("-")[0]
        can_dich = ngon_ngu_nguon == "vi" if ngon_ngu_tu_khoa == "auto" else ngon_ngu_nguon not in ("", ngon_ngu_dich.split("-")[0])
        if can_dich and not ban_dich.get("error") and ban_dich.get("text"):
            tu_khoa_tim_kiem = ban_dich["text"]
    try:
        if nen_tang == "bilibili":
            cac_video = await run_in_threadpool(
                kham_pha_bilibili, tu_khoa_tim_kiem, cach_sap_xep, khoang_thoi_gian, gioi_han, do_doi
            )
        else:
            cac_video = await run_in_threadpool(
                kham_pha_youtube, tu_khoa_tim_kiem, cach_sap_xep, khoang_thoi_gian, gioi_han, khu_vuc, do_doi
            )
    except Exception as loi:
        raise HTTPException(422, f"Không lấy được danh sách video: {loi}")
    return {
        "region": khu_vuc,
        "platform": "Bilibili" if nen_tang == "bilibili" else "YouTube",
        "query": tu_khoa,
        "search_query": tu_khoa_tim_kiem,
        "items": cac_video,
        "has_more": len(cac_video) >= gioi_han and do_doi + gioi_han < DO_DOI_TOI_DA,
    }
