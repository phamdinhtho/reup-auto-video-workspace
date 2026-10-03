"""/api/edit/jobs/{id}: xem tiến độ và huỷ (dùng chung cho chỉnh sửa, nhận dạng giọng, lồng tiếng)"""

import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException

from backend.services.jobs import EDIT_DIR, _edit_jobs, _edit_lock, _edit_uploads, _public_job, _purge_job, _require_editor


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


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


@router.get("/api/data/usage")
async def api_data_usage():
    """Dung lượng file do ứng dụng tạo ra (tác vụ, file tải lên) và mô hình nhận dạng giọng nói (không bị xoá)."""
    _require_editor()
    return {
        "jobs": _dir_size(EDIT_DIR / "jobs"),
        "uploads": _dir_size(EDIT_DIR / "uploads"),
        "tmp": _dir_size(EDIT_DIR / "tmp"),
        "models": _dir_size(EDIT_DIR.parent / "models"),
        "job_count": len(_edit_jobs),
        "running": sum(1 for j in _edit_jobs.values() if j["status"] in ("queued", "running")),
    }


@router.delete("/api/data/generated")
async def api_data_clear():
    """Xoá file đã tạo (tác vụ, file tải lên, file tạm). Giữ nguyên mô hình, logo, kênh đã lưu; bỏ qua tác vụ đang chạy."""
    _require_editor()
    skipped = 0
    for job in list(_edit_jobs.values()):
        if job["status"] in ("queued", "running"):
            skipped += 1
        else:
            _purge_job(job)
    keep = {Path(j["dir"]).name for j in _edit_jobs.values()}
    jobs_dir = EDIT_DIR / "jobs"
    if jobs_dir.is_dir():
        for d in jobs_dir.iterdir():
            if d.name not in keep:
                shutil.rmtree(d, ignore_errors=True)
    if not skipped:
        with _edit_lock:
            _edit_uploads.clear()
        shutil.rmtree(EDIT_DIR / "uploads", ignore_errors=True)
    shutil.rmtree(EDIT_DIR / "tmp", ignore_errors=True)
    return {"ok": True, "skipped": skipped}
