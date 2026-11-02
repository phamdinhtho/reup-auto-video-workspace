"""/api/firebase: trạng thái và đẩy lại bản sao dữ liệu nhẹ lên Firebase; xem service dong_bo_firebase."""

from fastapi import APIRouter

from backend.services.he_thong import dong_bo_firebase as dich_vu_firebase


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/firebase")
async def trang_thai_firebase():
    """Đã bật chưa, nút nào đang chờ gửi, lần gửi cuối, lỗi gần nhất. Không trả địa chỉ đầy đủ hay dữ liệu."""
    return dich_vu_firebase.trang_thai()


@bo_dinh_tuyen.post("/api/firebase/sync")
async def day_lai_tat_ca_len_firebase():
    """Xếp hàng gửi ngay mọi file trong danh sách trắng (không kéo gì về)."""
    return {"queued": dich_vu_firebase.day_tat_ca(), **dich_vu_firebase.trang_thai()}
