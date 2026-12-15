"""GET /api/subtitles; GET/PUT /api/loi-goc/nguon (công tắc nguồn lấy lời gốc dùng AI)"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.phu_de.models.yeu_cau import CapNhatNguonLoiGoc
from backend.ai.services import chat_web, claude_code, grok_web, meta_web, qwen_web
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
from backend.phu_de.services import nguon_loi_goc
from backend.phu_de.services.phu_de_youtube import lay_phu_de_youtube


bo_dinh_tuyen = APIRouter()


def _trang_thai_nguon() -> dict:
    return {**nguon_loi_goc.doc(), "grok_dang_nhap": grok_web.da_dang_nhap(), "meta_dang_nhap": bool(meta_web.status()["logged_in_at"]),
            "qwen_dang_nhap": qwen_web.da_dang_nhap(), "deepseek_bat": chat_web.enabled(),
            "claude_san_sang": claude_code.san_sang()}


@bo_dinh_tuyen.get("/api/loi-goc/nguon")
async def lay_nguon_loi_goc():
    """Năm công tắc: Meta AI nghe (mặc định bật, đứng đầu), Grok nghe và Qwen nghe (riêng từng cái, mặc định bật), đọc chữ trên hình bằng AI trước khi nghe (mặc định tắt) và DeepSeek đọc chữ như ngoại lệ cuối (mặc định bật), kèm đã đăng nhập Meta/Grok/Qwen và DeepSeek đã bật chưa."""
    return _trang_thai_nguon()


@bo_dinh_tuyen.put("/api/loi-goc/nguon")
async def doi_nguon_loi_goc(yeu_cau: CapNhatNguonLoiGoc):
    await run_in_threadpool(lambda: nguon_loi_goc.ghi(**yeu_cau.model_dump(exclude_none=True)))
    return _trang_thai_nguon()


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
