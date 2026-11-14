"""/api/csdl: trạng thái và sao lưu cơ sở dữ liệu chính SQLite (xem he_thong/services/csdl_chinh.py)."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.services import csdl_chinh

bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/csdl")
async def trang_thai_csdl():
    return await run_in_threadpool(csdl_chinh.thong_tin)


@bo_dinh_tuyen.post("/api/csdl/sao-luu")
async def sao_luu_csdl():
    return await run_in_threadpool(csdl_chinh.sao_luu)
