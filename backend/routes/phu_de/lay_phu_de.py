"""GET /api/subtitles"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.services.tai_ve.nen_tang import nhan_dien_nen_tang
from backend.services.phu_de.phu_de_youtube import lay_phu_de_youtube


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/subtitles")
async def lay_phu_de(lien_ket: str = Query(..., alias="url", max_length=500)):
    lien_ket = lien_ket.strip()
    if nhan_dien_nen_tang(lien_ket) != "YouTube":
        raise HTTPException(400, "Phụ đề hiện chỉ hỗ trợ video YouTube")
    try:
        return await run_in_threadpool(lay_phu_de_youtube, lien_ket)
    except Exception as loi:
        thong_bao = str(loi)
        if "429" in thong_bao:
            raise HTTPException(429, "YouTube đang giới hạn lấy phụ đề, hãy thử lại sau ít phút.")
        if "Sign in to confirm" in thong_bao:
            raise HTTPException(
                422,
                "YouTube đang chặn yêu cầu từ máy chủ. Hãy thử lại sau hoặc cấu hình cookie YouTube (xem docs/cai-dat.md, mục Cookie).",
            )
        raise HTTPException(422, f"Không lấy được phụ đề: {thong_bao[:200]}")
