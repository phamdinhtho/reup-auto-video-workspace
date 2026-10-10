"""/api/workflows: quy trình theo lịch (nhiều quy trình, mỗi cái có tuỳ chọn, nguồn và lịch riêng; xem services/workflows.py)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import WorkflowCreate, WorkflowUpdate
from backend.services import workflows as wfs


router = APIRouter()


@router.get("/api/workflows")
async def api_workflows_list():
    return await run_in_threadpool(wfs.get_overview)


@router.post("/api/workflows")
async def api_workflows_create(req: WorkflowCreate):
    schedule = req.schedule.model_dump(exclude_none=True) if req.schedule else None
    crawl = req.crawl.model_dump() if req.crawl else None
    return await run_in_threadpool(wfs.create, req.name, req.options, req.sources, req.limit, schedule, crawl)


@router.put("/api/workflows/{wf_id}")
async def api_workflows_update(wf_id: str, req: WorkflowUpdate):
    patch = {
        "name": req.name, "options": req.options, "sources": req.sources, "limit": req.limit,
        "schedule": req.schedule.model_dump(exclude_none=True) if req.schedule else None,
        "crawl": req.crawl.model_dump() if req.crawl else None,
    }
    return await run_in_threadpool(wfs.update, wf_id, patch)


@router.delete("/api/workflows/{wf_id}")
async def api_workflows_delete(wf_id: str):
    return await run_in_threadpool(wfs.delete, wf_id)


@router.post("/api/workflows/{wf_id}/run")
async def api_workflows_run(wf_id: str):
    return await run_in_threadpool(wfs.run_now, wf_id, "manual")


@router.delete("/api/workflows/{wf_id}/run")
async def api_workflows_cancel(wf_id: str):
    if not wfs.cancel_run(wf_id):
        raise HTTPException(404, "Quy trình này không đang chạy")
    return {"ok": True}
