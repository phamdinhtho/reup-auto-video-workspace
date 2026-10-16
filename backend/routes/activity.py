"""/api/activity: việc đang chạy nền và kết quả vừa xong (lưu kênh, lưu video, quy trình theo lịch) cho khung hoạt động
nổi ở mọi trang. Nhẹ: không trả chỉ mục Kho."""

import time

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.services import library as lib
from backend.services import library_crawl as crawl
from backend.services import workflows


router = APIRouter()

CRAWL_LOG_TAIL = 30      # số dòng kết quả gần nhất của mỗi lần lưu kênh
RUN_ITEMS_MAX = 30       # số video của một lần chạy quy trình
CRAWLS_MAX = 8


def _crawl(c: dict) -> dict:
    keys = ("id", "name", "platform", "status", "total", "done", "saved", "skipped", "failed", "current", "error", "created",
            "finished_at")
    out = {k: c.get(k) for k in keys}
    out["log"] = (c.get("log") or [])[-CRAWL_LOG_TAIL:]
    return out


def _run(r: dict) -> dict:
    keys = ("id", "workflow_id", "name", "status", "stage", "trigger", "started_at", "finished_at", "ok", "failed", "skipped", "error", "note")
    out = {k: r.get(k) for k in keys}
    out["items"] = [{k: i.get(k) for k in ("title", "status", "stage")} for i in (r.get("items") or [])[:RUN_ITEMS_MAX]]
    out["total"] = len(r.get("items") or [])
    return out


@router.get("/api/activity")
async def api_activity():
    if not lib.LIBRARY_ENABLED:
        return {"crawls": [], "jobs": [], "runs": [], "now": time.time()}
    runs = await run_in_threadpool(workflows.public_runs)
    return {
        "crawls": [_crawl(c) for c in crawl.list_crawls()[:CRAWLS_MAX]],
        "jobs": lib.active_jobs(),
        "runs": [_run(r) for r in runs],
        "now": time.time(),
    }
