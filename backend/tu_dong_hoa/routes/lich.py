"""/api/schedule: một nút chạy lấy video mới của các kênh đã chọn về kho, và tự chạy theo giờ (xem tu_dong_hoa/services/lich.py)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.tu_dong_hoa.models.lich_studio import ScheduleUpdate
from backend.tu_dong_hoa.services import lich as dich_vu_lich


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/schedule")
async def lay_tong_quan_lich():
    return await run_in_threadpool(dich_vu_lich.get_overview)


@bo_dinh_tuyen.put("/api/schedule")
async def cap_nhat_lich(yeu_cau: ScheduleUpdate):
    tu_dong = yeu_cau.auto.model_dump(exclude_none=True) if yeu_cau.auto else None
    cac_kenh = {ma_kenh: cau_hinh.model_dump(exclude_none=True) for ma_kenh, cau_hinh in yeu_cau.channels.items()} if yeu_cau.channels else None
    return await run_in_threadpool(dich_vu_lich.update, tu_dong, cac_kenh)


@bo_dinh_tuyen.post("/api/schedule/run")
async def chay_lich_ngay():
    return await run_in_threadpool(dich_vu_lich.run_now, "manual")


@bo_dinh_tuyen.delete("/api/schedule/history")
async def xoa_toan_bo_lich_su_lich():
    return await run_in_threadpool(dich_vu_lich.delete_history, None)


@bo_dinh_tuyen.delete("/api/schedule/history/{ma_luot}")
async def xoa_mot_luot_lich_su(ma_luot: str):
    return await run_in_threadpool(dich_vu_lich.delete_history, ma_luot)


@bo_dinh_tuyen.delete("/api/schedule/run")
async def huy_luot_chay_lich():
    if not dich_vu_lich.cancel_run():
        raise HTTPException(404, "Không có lần chạy nào đang diễn ra")
    return {"ok": True}
