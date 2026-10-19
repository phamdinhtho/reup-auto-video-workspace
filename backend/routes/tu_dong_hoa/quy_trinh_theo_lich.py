"""/api/workflows: quy trình theo lịch (nhiều quy trình, mỗi cái có tuỳ chọn, nguồn và lịch riêng; xem services/tu_dong_hoa/quy_trinh.py)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.mo_hinh import TaoQuyTrinh, CapNhatQuyTrinh
from backend.services.tu_dong_hoa import quy_trinh as dich_vu_quy_trinh


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/workflows")
async def liet_ke_quy_trinh():
    return await run_in_threadpool(dich_vu_quy_trinh.get_overview)


@bo_dinh_tuyen.post("/api/workflows")
async def tao_quy_trinh(yeu_cau: TaoQuyTrinh):
    lich = yeu_cau.schedule.model_dump(exclude_none=True) if yeu_cau.schedule else None
    quet_kenh = yeu_cau.crawl.model_dump() if yeu_cau.crawl else None
    return await run_in_threadpool(dich_vu_quy_trinh.create, yeu_cau.name, yeu_cau.options, yeu_cau.sources, yeu_cau.limit, lich, quet_kenh)


@bo_dinh_tuyen.put("/api/workflows/{ma_quy_trinh}")
async def cap_nhat_quy_trinh(ma_quy_trinh: str, yeu_cau: CapNhatQuyTrinh):
    cac_thay_doi = {
        "name": yeu_cau.name, "options": yeu_cau.options, "sources": yeu_cau.sources, "limit": yeu_cau.limit,
        "schedule": yeu_cau.schedule.model_dump(exclude_none=True) if yeu_cau.schedule else None,
        "crawl": yeu_cau.crawl.model_dump() if yeu_cau.crawl else None,
    }
    return await run_in_threadpool(dich_vu_quy_trinh.update, ma_quy_trinh, cac_thay_doi)


@bo_dinh_tuyen.delete("/api/workflows/{ma_quy_trinh}")
async def xoa_quy_trinh(ma_quy_trinh: str):
    return await run_in_threadpool(dich_vu_quy_trinh.delete, ma_quy_trinh)


@bo_dinh_tuyen.post("/api/workflows/{ma_quy_trinh}/run")
async def chay_quy_trinh(ma_quy_trinh: str):
    return await run_in_threadpool(dich_vu_quy_trinh.run_now, ma_quy_trinh, "manual")


@bo_dinh_tuyen.delete("/api/workflows/{ma_quy_trinh}/run")
async def huy_quy_trinh(ma_quy_trinh: str):
    if not dich_vu_quy_trinh.cancel_run(ma_quy_trinh):
        raise HTTPException(404, "Quy trình này không đang chạy")
    return {"ok": True}
