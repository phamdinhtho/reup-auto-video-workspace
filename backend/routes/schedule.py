"""/api/schedule: một nút chạy lấy video mới của các kênh đã chọn về kho, và tự chạy theo giờ (xem services/schedule.py)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import ScheduleUpdate
from backend.services import schedule as sch


router = APIRouter()


@router.get("/api/schedule")
async def api_schedule_get():
    return await run_in_threadpool(sch.get_overview)


@router.put("/api/schedule")
async def api_schedule_update(req: ScheduleUpdate):
    auto = req.auto.model_dump(exclude_none=True) if req.auto else None
    channels = {k: v.model_dump(exclude_none=True) for k, v in req.channels.items()} if req.channels else None
    return await run_in_threadpool(sch.update, auto, channels)


@router.post("/api/schedule/run")
async def api_schedule_run():
    return await run_in_threadpool(sch.run_now, "manual")


@router.delete("/api/schedule/history")
async def api_schedule_history_clear():
    return await run_in_threadpool(sch.delete_history, None)


@router.delete("/api/schedule/history/{run_id}")
async def api_schedule_history_delete(run_id: str):
    return await run_in_threadpool(sch.delete_history, run_id)


@router.delete("/api/schedule/run")
async def api_schedule_cancel():
    if not sch.cancel_run():
        raise HTTPException(404, "Không có lần chạy nào đang diễn ra")
    return {"ok": True}
