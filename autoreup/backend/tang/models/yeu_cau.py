"""Mô hình yêu cầu của ba tầng (việc lịch, đăng thành phẩm tay, duyệt Studio)."""

from typing import Literal

from pydantic import BaseModel, Field


class ViecTangTao(BaseModel):
    """Tạo một việc lịch trong một tầng (xem he_thong/services/lich_tang.py)."""
    loai: str = Field(min_length=1, max_length=40)
    ten: str = Field(min_length=1, max_length=80)
    bat: bool = False                         # mặc định TẮT: việc mới phải được bật có chủ đích
    che_do: Literal["khoang", "hang_ngay"] = "khoang"
    moi_gio: float = Field(6, ge=0.05, le=720)
    luc: str = Field("08:00", max_length=5)
    tham_so: dict = Field(default_factory=dict)
    khung_bat: bool = False                   # chỉ tự chạy trong khung giờ khung_tu → khung_den (có thể qua nửa đêm); tắt = không giới hạn
    khung_tu: str = Field("07:00", max_length=5)
    khung_den: str = Field("22:00", max_length=5)


class ViecTangSua(BaseModel):
    ten: str | None = Field(None, min_length=1, max_length=80)
    bat: bool | None = None
    che_do: Literal["khoang", "hang_ngay"] | None = None
    moi_gio: float | None = Field(None, ge=0.05, le=720)
    luc: str | None = Field(None, max_length=5)
    tham_so: dict | None = None
    khung_bat: bool | None = None
    khung_tu: str | None = Field(None, max_length=5)
    khung_den: str | None = Field(None, max_length=5)


class ChuanBiTruoc(BaseModel):
    """Lớp chuẩn bị trước của tầng Xử lý (tu_dong_hoa/services/chuan_bi_truoc.py); thiếu trường nào thì giữ nguyên trường đó."""
    bat: bool | None = None
    so_phim: int | None = Field(None, ge=1, le=5)


class DangThanhPhamTay(BaseModel):
    """Trang Reels: đăng các thành phẩm đã chọn lên các nơi đã chọn (mỗi nền tảng một nơi)."""
    ma_muc: list[str] = Field(min_length=1, max_length=50)
    dich_ids: list[str] = Field(min_length=1, max_length=4)
    nhan_ai: bool = False
    chay_thu: bool = False                    # chạy tới nút đăng cuối rồi dừng: không đăng, không đánh dấu Hoàn thành
    anh_bia_goc: bool = False                 # đặt nguyên ảnh bìa gốc của video gốc thay ảnh bìa AI của thành phẩm
    yt_hien_thi: Literal["cong_khai", "rieng_tu"] | None = None      # chế độ hiển thị trên YouTube; không gửi = như lần trước của video, chưa có thì công khai


class ThuTuDang(BaseModel):
    """Thứ tự đăng xếp tay của một việc đăng: mã thành phẩm theo thứ tự muốn đăng (rỗng = về thứ tự mặc định, cũ nhất trước)."""
    ids: list[str] = Field(default_factory=list, max_length=300)


class DuyetStudioTay(BaseModel):
    """Duyệt thủ công một thành phẩm vào hàng chờ Studio (bỏ qua lý do về bước xử lý, ghi dấu và ghi chú)."""
    bat: bool
    ghi_chu: str = Field("", max_length=200)
