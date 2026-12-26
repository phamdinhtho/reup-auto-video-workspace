"""/api/ten-phim: tên phim đặt ngay ở Kho, đồng bộ với danh sách phát; xem tu_dong_hoa/services/ten_phim.py."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.tu_dong_hoa.services import ten_phim


bo_dinh_tuyen = APIRouter()


class YeuCauDat(BaseModel):
    khoa: list[str] | None = Field(None, max_length=200)        # None = mọi phim chưa có tên; có = nhờ AI đặt LẠI các phim này


class YeuCauSua(BaseModel):
    khoa: str = Field(..., max_length=400)
    ten: str = Field(..., min_length=1, max_length=100)


class YeuCauYoutube(BaseModel):
    ten: str | None = Field(None, max_length=100)               # tên đã sửa trên YouTube; None = giữ tên cũ, không đề xuất nữa


@bo_dinh_tuyen.get("/api/ten-phim")
async def lay_ten_phim():
    """Phim chưa có tên, đã có tên, và phim đã đăng mà danh sách phát trên YouTube cần sửa tay; kèm lượt đang chạy. Chỉ đọc."""
    return await run_in_threadpool(ten_phim.trang_thai)


@bo_dinh_tuyen.post("/api/ten-phim/dat")
async def dat_ten_phim(yeu_cau: YeuCauDat | None = None):
    """Chạy nền: AI đặt tên từ tên gốc, mỗi phim một lần hỏi. 409 nếu đang chạy, chưa AI nào sẵn sàng, hoặc không còn phim cần đặt."""
    return await run_in_threadpool(ten_phim.bat_dau, yeu_cau.khoa if yeu_cau else None)


@bo_dinh_tuyen.post("/api/ten-phim/dung")
async def dung_dat_ten_phim():
    await run_in_threadpool(ten_phim.dung)
    return {"ok": True}


@bo_dinh_tuyen.put("/api/ten-phim")
async def sua_ten_phim(yeu_cau: YeuCauSua):
    """Tự sửa tên một phim chưa đăng: đổi cả series (tên danh sách phát) và thành phẩm chưa gửi đăng."""
    return {"ok": True, "ten": await run_in_threadpool(ten_phim.sua_ten, yeu_cau.khoa, yeu_cau.ten)}


@bo_dinh_tuyen.put("/api/ten-phim/youtube/{chuoi_id}")
async def xac_nhan_ten_youtube(chuoi_id: str, yeu_cau: YeuCauYoutube):
    """Người dùng đã tự sửa tên danh sách phát trên YouTube (`ten`), hoặc chọn giữ tên cũ (`ten` null). Không gọi YouTube."""
    await run_in_threadpool(ten_phim.xac_nhan_youtube, chuoi_id, yeu_cau.ten)
    return {"ok": True}
