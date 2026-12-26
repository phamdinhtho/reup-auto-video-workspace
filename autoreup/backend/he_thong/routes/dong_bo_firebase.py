"""/api/firebase: trạng thái, đẩy lại, sao lưu và khôi phục dữ liệu nhẹ trên Firebase; xem service dong_bo_firebase."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.models.yeu_cau import YeuCauKhoiPhucFirebase
from backend.database import dong_bo_firebase as dich_vu_firebase


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/firebase")
async def trang_thai_firebase():
    """Đã bật chưa, chế độ (primary = Firebase là nguồn chính), nút đang chờ gửi, lần gửi cuối, lỗi gần nhất, các bản sao lưu.
    Không trả địa chỉ đầy đủ hay dữ liệu."""
    return dich_vu_firebase.trang_thai()


@bo_dinh_tuyen.post("/api/firebase/sync")
async def day_lai_tat_ca_len_firebase():
    """Chế độ bản sao: xếp hàng gửi ngay mọi file trong danh sách trắng (không kéo gì về)."""
    return {"queued": dich_vu_firebase.day_tat_ca(), **dich_vu_firebase.trang_thai()}


@bo_dinh_tuyen.post("/api/firebase/backup")
async def sao_luu_firebase_ngay():
    """Tạo ngay bản sao lưu hôm nay (ghi đè bản cùng ngày) vào data/backup/."""
    return await run_in_threadpool(dich_vu_firebase.sao_luu)


@bo_dinh_tuyen.post("/api/firebase/restore")
async def khoi_phuc_firebase(yeu_cau: YeuCauKhoiPhucFirebase):
    """Ghi lại dữ liệu từ một bản sao lưu lên Firebase. Tự chụp bản hiện tại trước (`before`) để hoàn tác được."""
    return await run_in_threadpool(dich_vu_firebase.khoi_phuc, yeu_cau.file)
