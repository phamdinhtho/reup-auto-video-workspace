"""/api/ai-errors: lỗi của các AI web chat (bảng SQLite `loi_ai_web`, xem services/ai/loi_ai_web.py). Route mỏng, không chứa cookie hay token."""

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.services.ai import loi_ai_web as loi


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/ai-errors/summary")
async def tom_tat_loi_ai():
    """Nhẹ: số lỗi mới + nguồn nào lỗi (thanh trên hỏi định kỳ để hiện biểu tượng)."""
    return await run_in_threadpool(loi.tom_tat)


@bo_dinh_tuyen.get("/api/ai-errors")
async def liet_ke_loi_ai(status: str | None = Query(None, pattern="^(moi|da_sua)$")):
    ds = await run_in_threadpool(loi.liet_ke, status)
    moi = [e for e in ds if e["trang_thai"] == "moi"]
    return {"errors": ds, "new": len(moi), "text": loi.tao_van_ban_gui(moi)}


@bo_dinh_tuyen.post("/api/ai-errors/{ma}/fixed")
async def danh_dau_da_sua(ma: int, fixed: bool = True):
    if not await run_in_threadpool(loi.danh_dau_da_sua, ma, fixed):
        raise HTTPException(404, "Không có lỗi này")
    return await run_in_threadpool(loi.tom_tat)


@bo_dinh_tuyen.post("/api/ai-errors/fixed-all")
async def danh_dau_het_da_sua():
    n = await run_in_threadpool(loi.danh_dau_het_da_sua)
    return {"changed": n, **await run_in_threadpool(loi.tom_tat)}


@bo_dinh_tuyen.delete("/api/ai-errors/{ma}")
async def xoa_loi_ai(ma: int):
    if not await run_in_threadpool(loi.xoa, ma):
        raise HTTPException(404, "Không có lỗi này")
    return await run_in_threadpool(loi.tom_tat)


@bo_dinh_tuyen.delete("/api/ai-errors")
async def xoa_nhieu_loi_ai(scope: str = Query("fixed", pattern="^(fixed|all)$")):
    n = await run_in_threadpool(loi.xoa_da_sua if scope == "fixed" else loi.xoa_het)
    return {"deleted": n, **await run_in_threadpool(loi.tom_tat)}
