"""/api/bai-dang: quy trình reup bài đăng (ảnh + chữ) của kênh YouTube lên Facebook (xem tu_dong_hoa/services/bai_dang.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.tu_dong_hoa.models.dang_bai import YeuCauChayBaiDang, YeuCauDatLaiBaiDang
from backend.tu_dong_hoa.services import bai_dang as dich_vu_bai_dang


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/bai-dang")
async def tong_quan_bai_dang():
    return await run_in_threadpool(dich_vu_bai_dang.tong_quan)


@bo_dinh_tuyen.post("/api/bai-dang/chay")
async def chay_bai_dang(yeu_cau: YeuCauChayBaiDang):
    return await run_in_threadpool(
        dich_vu_bai_dang.bat_dau, yeu_cau.kenh_id, yeu_cau.gioi_han, yeu_cau.dich_id, yeu_cau.dich_sang_vi, yeu_cau.ai_chinh_sua, yeu_cau.chay_thu)


@bo_dinh_tuyen.get("/api/bai-dang/chay-thu.png")
async def anh_chay_thu_bai_dang():
    """Ảnh chụp trình soạn bài lúc chạy thử dừng trước nút Đăng (chỉ phục vụ file do chính server ghi ở một đường dẫn cố định)."""
    return FileResponse(await run_in_threadpool(dich_vu_bai_dang.anh_chup_thu), media_type="image/png", headers={"Cache-Control": "no-store"})


@bo_dinh_tuyen.get("/api/bai-dang/chay/{ma_lan}")
async def lan_chay_bai_dang(ma_lan: str):
    return await run_in_threadpool(dich_vu_bai_dang.lay_lan_chay, ma_lan)


@bo_dinh_tuyen.delete("/api/bai-dang/chay/{ma_lan}")
async def huy_bai_dang(ma_lan: str):
    return await run_in_threadpool(dich_vu_bai_dang.huy, ma_lan)


@bo_dinh_tuyen.post("/api/bai-dang/{khoa:path}/dat-lai")
async def dat_lai_bai_dang(khoa: str, yeu_cau: YeuCauDatLaiBaiDang):
    return await run_in_threadpool(dich_vu_bai_dang.dat_lai, khoa, yeu_cau.dich_id, yeu_cau.trang_thai)
