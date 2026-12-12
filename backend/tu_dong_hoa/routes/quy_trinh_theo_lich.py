"""/api/workflows: quy trình theo lịch (nhiều quy trình, mỗi cái có tuỳ chọn, nguồn và lịch riêng; xem tu_dong_hoa/services/quy_trinh.py)"""

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.tu_dong_hoa.models.quy_trinh import TaoQuyTrinh, CapNhatQuyTrinh, ChayQuyTrinh, XepThuTuVideo
from backend.tu_dong_hoa.services import nen_mau_quy_trinh, quy_trinh as dich_vu_quy_trinh


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/workflows")
async def liet_ke_quy_trinh():
    return await run_in_threadpool(dich_vu_quy_trinh.get_overview)


@bo_dinh_tuyen.get("/api/workflows/nhe")
async def liet_ke_quy_trinh_nhe():
    """Danh sách quy trình bản NHẸ (mã, tên, loại, nguồn) cho ô chọn quy trình: chỉ đọc cấu hình, không thống kê như GET /api/workflows."""
    return {"workflows": await run_in_threadpool(dich_vu_quy_trinh.danh_sach_nhe)}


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


# Ảnh nền mẫu của khung demo Chỉnh sửa tự động (lưu theo quy trình; chỉ để canh, không ảnh hưởng việc dựng video)
@bo_dinh_tuyen.get("/api/workflows/{ma_quy_trinh}/demo-image/info")
async def thong_tin_anh_nen(ma_quy_trinh: str):
    return await run_in_threadpool(nen_mau_quy_trinh.thong_tin, ma_quy_trinh)


@bo_dinh_tuyen.get("/api/workflows/{ma_quy_trinh}/demo-image")
async def lay_anh_nen(ma_quy_trinh: str):
    duong_dan = await run_in_threadpool(nen_mau_quy_trinh.duong_dan, ma_quy_trinh)
    if duong_dan is None:
        raise HTTPException(404, "Quy trình chưa có ảnh nền mẫu.")
    return FileResponse(duong_dan, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@bo_dinh_tuyen.post("/api/workflows/{ma_quy_trinh}/demo-image")
async def dat_anh_nen(ma_quy_trinh: str, request: Request):
    """Nhận ảnh nguyên bản trong thân yêu cầu (không multipart). Đủ lớn thì dừng sớm, không đọc hết."""
    du_lieu = bytearray()
    async for manh in request.stream():
        du_lieu += manh
        if len(du_lieu) > nen_mau_quy_trinh.TOI_DA_BYTE:
            raise HTTPException(413, "Ảnh quá lớn (tối đa 8 MB).")
    return await run_in_threadpool(nen_mau_quy_trinh.luu, ma_quy_trinh, bytes(du_lieu))


@bo_dinh_tuyen.delete("/api/workflows/{ma_quy_trinh}/demo-image")
async def xoa_anh_nen(ma_quy_trinh: str):
    return await run_in_threadpool(nen_mau_quy_trinh.xoa, ma_quy_trinh)


@bo_dinh_tuyen.post("/api/workflows/{ma_quy_trinh}/run")
async def chay_quy_trinh(ma_quy_trinh: str, yeu_cau: ChayQuyTrinh | None = None):
    ma_video = yeu_cau.item_ids if yeu_cau else None
    return await run_in_threadpool(dich_vu_quy_trinh.run_now, ma_quy_trinh, "manual", ma_video)


@bo_dinh_tuyen.put("/api/workflows/{ma_quy_trinh}/thu-tu")
async def xep_thu_tu_video(ma_quy_trinh: str, yeu_cau: XepThuTuVideo):
    """Thứ tự xử lý video chờ (kéo thả ở danh sách quy trình, Việc lịch › Xử lý video); `ids` rỗng = về thứ tự mặc định (làm lại trước, rồi cũ nhất trước, các phần của một video liền nhau)."""
    return await run_in_threadpool(dich_vu_quy_trinh.dat_thu_tu, ma_quy_trinh, yeu_cau.ids)


@bo_dinh_tuyen.post("/api/workflows/{ma_quy_trinh}/pause")
async def tam_dung_quy_trinh(ma_quy_trinh: str):
    """Tạm dừng quy trình: video đang lồng tiếng được tạm dừng (giữ phần đã làm), lịch tự chạy dừng cho tới khi Chạy tiếp."""
    return await run_in_threadpool(dich_vu_quy_trinh.tam_dung, ma_quy_trinh)


@bo_dinh_tuyen.post("/api/workflows/{ma_quy_trinh}/resume")
async def chay_tiep_quy_trinh(ma_quy_trinh: str):
    """Chạy tiếp quy trình đang tạm dừng: video dở chạy tiếp bằng chính tác vụ cũ, lịch tự chạy hoạt động lại."""
    return await run_in_threadpool(dich_vu_quy_trinh.chay_tiep, ma_quy_trinh)


@bo_dinh_tuyen.delete("/api/workflows/{ma_quy_trinh}/run")
async def huy_quy_trinh(ma_quy_trinh: str):
    if not dich_vu_quy_trinh.cancel_run(ma_quy_trinh):
        raise HTTPException(404, "Quy trình này không đang chạy")
    return {"ok": True}
