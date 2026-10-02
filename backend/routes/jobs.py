"""/api/edit/jobs/{id}: xem tiến độ và huỷ (dùng chung cho chỉnh sửa, nhận dạng giọng, lồng tiếng)"""

from fastapi import APIRouter, HTTPException

from backend.services.jobs import _edit_jobs, _public_job


router = APIRouter()


@router.get("/api/edit/jobs/{jid}")
async def api_edit_job(jid: str):
    job = _edit_jobs.get(jid)
    if not job:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return _public_job(job)


@router.delete("/api/edit/jobs/{jid}")
async def api_edit_cancel(jid: str):
    job = _edit_jobs.get(jid)
    if not job:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    job["cancel"] = True
    proc = job.get("proc")
    if proc and proc.poll() is None:
        proc.terminate()
    return {"ok": True}
