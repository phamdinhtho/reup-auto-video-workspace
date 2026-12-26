"""/api/browser: xem trình duyệt dùng chung đang mở những cửa sổ nào, bật / tắt chế độ thu nhỏ; xem service trinh_duyet_chung."""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.models.yeu_cau import YeuCauTrinhDuyet
from backend.shared.trinh_duyet import trinh_duyet_chung as dich_vu_trinh_duyet


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/browser")
async def trang_thai_trinh_duyet():
    """Bật chưa, có hiện không, đang chạy không và các cửa sổ: owner = autoreup (của một tính năng) hoặc other (cửa sổ chính, tab bạn tự mở).
    Chỉ có tên miền, không có địa chỉ đầy đủ hay tiêu đề."""
    return await run_in_threadpool(dich_vu_trinh_duyet.trang_thai)


@bo_dinh_tuyen.put("/api/browser")
async def cai_dat_trinh_duyet(yeu_cau: YeuCauTrinhDuyet):
    """Công tắc "Thu nhỏ cửa sổ trình duyệt": lưu lại, áp luôn cho cửa sổ đang mở rồi trả trạng thái như GET."""
    try:
        await run_in_threadpool(dich_vu_trinh_duyet.dat_thu_nho, yeu_cau.minimized)
    except dich_vu_trinh_duyet.LoiTrinhDuyet as loi:
        raise HTTPException(409, str(loi)) from None
    return await run_in_threadpool(dich_vu_trinh_duyet.trang_thai)
