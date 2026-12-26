"""/api/studio: gửi thành phẩm sang Social Content Studio để duyệt và đăng Facebook / YouTube (xem tu_dong_hoa/services/gui_studio.py)"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.tu_dong_hoa.models.lich_studio import CapNhatCauHinhStudio, YeuCauGuiStudio
from backend.kho_video.services import kho
from backend.tang.services import san_sang
from backend.tu_dong_hoa.services import gui_studio as dich_vu_studio


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/studio")
async def lay_cau_hinh_studio():
    return await run_in_threadpool(dich_vu_studio.get_status)


@bo_dinh_tuyen.put("/api/studio")
async def cap_nhat_cau_hinh_studio(yeu_cau: CapNhatCauHinhStudio):
    return await run_in_threadpool(dich_vu_studio.update_config, yeu_cau.url, yeu_cau.page, yeu_cau.targets)


@bo_dinh_tuyen.post("/api/studio/sync")
async def dong_bo_studio():
    return await run_in_threadpool(dich_vu_studio.sync)


@bo_dinh_tuyen.post("/api/library/{ma_muc}/studio")
async def gui_thanh_pham_sang_studio(ma_muc: str, yeu_cau: YeuCauGuiStudio | None = None):
    yeu_cau = yeu_cau or YeuCauGuiStudio()
    muc = kho.get_item(ma_muc)
    if muc and not muc.get("publish"):                             # cổng vào hàng chờ Studio khi gửi LẦN ĐẦU (gửi lại mục đã vào hàng chờ thì không chặn)
        await run_in_threadpool(san_sang.yeu_cau, ma_muc)
    return await run_in_threadpool(dich_vu_studio.send_item, ma_muc, yeu_cau.page, yeu_cau.targets, yeu_cau.force, True)   # nút bấm tay
