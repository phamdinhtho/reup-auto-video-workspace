"""/api/thong-bao: thông báo của Windows khi "Cần chú ý" có mục mới (xem he_thong/services/thong_bao_windows.py)."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.models.yeu_cau import YeuCauBatTatThongBao
from backend.he_thong.services import thong_bao_windows


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/thong-bao")
async def trang_thai_thong_bao():
    return await run_in_threadpool(thong_bao_windows.trang_thai)


@bo_dinh_tuyen.put("/api/thong-bao")
async def bat_tat_thong_bao(yeu_cau: YeuCauBatTatThongBao):
    return await run_in_threadpool(thong_bao_windows.dat_bat, yeu_cau.bat)


@bo_dinh_tuyen.post("/api/thong-bao/thu")
async def gui_thong_bao_thu():
    return await run_in_threadpool(thong_bao_windows.gui_thu)
