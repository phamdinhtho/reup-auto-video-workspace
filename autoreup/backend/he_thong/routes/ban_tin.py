"""/api/ban-tin: bản tin buổi sáng (xem he_thong/services/ban_tin.py)."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.models.yeu_cau import YeuCauBanTin
from backend.he_thong.services import ban_tin


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/ban-tin")
async def lay_ban_tin():
    return await run_in_threadpool(ban_tin.trang_thai)


@bo_dinh_tuyen.put("/api/ban-tin")
async def cai_dat_ban_tin(yeu_cau: YeuCauBanTin):
    return await run_in_threadpool(ban_tin.cai_dat, yeu_cau.bat, yeu_cau.gio)


@bo_dinh_tuyen.post("/api/ban-tin/tao")
async def tao_ban_tin_ngay():
    """Tạo bản tin ngay (từ bản tin trước tới giờ); không hiện thông báo. Bản tin sáng hôm sau sẽ tính từ lúc này."""
    await run_in_threadpool(ban_tin.tao)
    return await run_in_threadpool(ban_tin.trang_thai)
