"""/api/series: series nhiều phần (Phần 1, Phần 2...) gom thành danh sách phát theo từng kênh nguồn"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.mo_hinh import ChuoiPhanDoiTen
from backend.services.kho_video import chuoi_phan

router = APIRouter()


@router.get("/api/series")
async def danh_sach_series(kenh: str | None = Query(None, max_length=300)):
    """Danh sách phát theo kênh nguồn: mỗi kênh có các series, mỗi series có các phần xếp theo số phần. Chỉ đọc dữ liệu cục bộ."""
    return {"kenh": await run_in_threadpool(chuoi_phan.danh_sach_phat, kenh)}


@router.patch("/api/series/{chuoi_id}")
async def doi_ten_series(chuoi_id: str, req: ChuoiPhanDoiTen):
    """Đổi tên series: các phần viết SAU dùng tên mới, tên đã ghép của các phần cũ giữ nguyên."""
    try:
        co = await run_in_threadpool(chuoi_phan.doi_ten, chuoi_id, req.ten)
    except ValueError as loi:
        raise HTTPException(400, str(loi))
    if not co:
        raise HTTPException(404, "Không tìm thấy series.")
    return {"ok": True}


@router.delete("/api/series/{chuoi_id}")
async def xoa_series(chuoi_id: str):
    """Xoá series và danh sách phần của nó (không đụng video trong Kho); phần kế tiếp sẽ mở series mới."""
    if not await run_in_threadpool(chuoi_phan.xoa, chuoi_id):
        raise HTTPException(404, "Không tìm thấy series.")
    return {"ok": True}
