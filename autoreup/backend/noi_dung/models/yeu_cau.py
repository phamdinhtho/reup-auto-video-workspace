"""Mô hình yêu cầu của tab Nội dung (Page, kế hoạch, bài viết, ảnh, đăng)."""

from typing import Literal

from pydantic import BaseModel, Field


class NdTrang(BaseModel):
    """Tạo Page. Sửa Page dùng `NdSuaTrang` (mọi trường tuỳ chọn)."""
    ten: str = Field(min_length=1, max_length=80)
    chu_de: str = Field(min_length=1, max_length=1000)
    doi_tuong: str = Field("", max_length=300)
    giong_van: str = Field("", max_length=300)
    nen_tang: Literal["facebook", "youtube", "tiktok", "instagram", "threads", "khac"] = "facebook"
    ngon_ngu: str = Field("vi", max_length=10)
    so_ngay: int = Field(3, ge=1, le=7)
    so_bai_ngay: int = Field(6, ge=1, le=12)
    khung_gio: str | list[str] | None = None            # "07:00,09:30,..." hoặc danh sách; thiếu thì tự chia đều
    tu_dong_ke_hoach: bool = False
    gio_lap_ke_hoach: str = Field("05:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    tu_dong_viet: bool = False
    viet_truoc_phut: int = Field(90, ge=0, le=1440)
    tao_anh: bool = True
    ghi_chu: str = Field("", max_length=1000)
    kieu_bai: Literal["dai", "ngan_hai"] = "dai"        # dài (bài đầy đủ) hoặc ngắn hài hước (chữ vài dòng, ảnh có nhân vật + phụ đề)
    nhan_vat: str = Field("", max_length=600)           # mô tả nhân vật cố định (kiểu ngắn hài hước) để các ảnh đồng nhất
    phu_de_do: Literal["ai", "autoreup"] = "ai"         # ai: AI vẽ luôn phụ đề lên ảnh (mặc định); autoreup: AI vẽ ảnh không chữ, AutoReup vẽ phụ đề đủ dấu
    phong_cach: str = Field("", max_length=400)         # phong cách hài / giọng văn riêng của Page (kiểu ngắn hài hước), nối vào prompt chữ
    phien_rieng: bool = True                            # dùng một cuộc trò chuyện riêng của Page với mỗi AI (giữ ngữ cảnh, không tạo cuộc mới mỗi lần)


class NdSuaTrang(BaseModel):
    ten: str | None = Field(None, min_length=1, max_length=80)
    chu_de: str | None = Field(None, min_length=1, max_length=1000)
    doi_tuong: str | None = Field(None, max_length=300)
    giong_van: str | None = Field(None, max_length=300)
    nen_tang: Literal["facebook", "youtube", "tiktok", "instagram", "threads", "khac"] | None = None
    ngon_ngu: str | None = Field(None, max_length=10)
    so_ngay: int | None = Field(None, ge=1, le=7)
    so_bai_ngay: int | None = Field(None, ge=1, le=12)
    khung_gio: str | list[str] | None = None
    tu_dong_ke_hoach: bool | None = None
    gio_lap_ke_hoach: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    tu_dong_viet: bool | None = None
    viet_truoc_phut: int | None = Field(None, ge=0, le=1440)
    tao_anh: bool | None = None
    ghi_chu: str | None = Field(None, max_length=1000)
    luu_tru: bool | None = None
    kieu_bai: Literal["dai", "ngan_hai"] | None = None
    nhan_vat: str | None = Field(None, max_length=600)
    phu_de_do: Literal["ai", "autoreup"] | None = None
    phong_cach: str | None = Field(None, max_length=400)
    phien_rieng: bool | None = None
    tu_dang: bool | None = None                  # tự đăng bài ĐÃ DUYỆT tới giờ (cần Page liên kết Facebook và đã chạy thử); mặc định tắt
    tu_dang_khong_duyet: bool | None = None      # cả bài CHƯA duyệt (chỉ khi tu_dang bật); mặc định tắt


class NdYeuCauKeHoach(BaseModel):
    bat_dau: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")   # rỗng = ngày gợi ý (ngay sau kế hoạch cuối)


class NdSuaBai(BaseModel):
    chu_de: str | None = Field(None, max_length=300)
    tieu_de_du_kien: str | None = Field(None, max_length=300)
    goc_trien_khai: str | None = Field(None, max_length=1200)
    dang_bai: str | None = Field(None, max_length=80)
    muc_tieu: str | None = Field(None, max_length=300)
    gio_du_kien: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    ghi_chu: str | None = Field(None, max_length=1000)
    tieu_de: str | None = Field(None, max_length=300)
    noi_dung: str | None = Field(None, max_length=20000)
    hashtags: str | None = Field(None, max_length=300)
    phu_de: str | None = Field(None, max_length=200)        # câu phụ đề trên ảnh (kiểu ngắn hài hước)
    canh_anh: str | None = Field(None, max_length=800)      # mô tả cảnh để vẽ ảnh (kiểu ngắn hài hước)


class NdTrangThaiBai(BaseModel):
    trang_thai: Literal["chua_viet", "da_viet", "da_duyet", "da_dang", "bo_qua"]


class NdNhieuBai(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=60)


class NdChonAnh(BaseModel):
    anh_id: int


class NdBoQuaAnh(BaseModel):
    bo: bool = True


class NdMauPrompt(BaseModel):
    noi_dung: str = Field(max_length=20000)


class NdCaiDat(BaseModel):
    tam_dung: bool | None = None
    tu_nhap_facebook: bool | None = None       # tự nhập Page Facebook mới từ Nơi đăng (mặc định tắt)


class NdMucNhap(BaseModel):
    id: str = Field(min_length=1, max_length=64)   # mã nơi đăng đã lưu ở mục Lịch (không nhận link)
    goi_y: str = Field("", max_length=500)         # gợi ý cho AI về Page này (vào ô Ghi chú)


class NdNhapFacebook(BaseModel):
    muc: list[NdMucNhap] = Field(min_length=1, max_length=20)
    de_xuat_ai: bool = True


class NdDangBai(BaseModel):
    chay_thu: bool        # BẮT BUỘC, không có mặc định: True = chỉ chạy thử (dừng trước nút Đăng), False = ĐĂNG CÔNG KHAI THẬT


class NdXacNhanDang(BaseModel):
    da_len: bool          # bài đã lên Facebook (True) hay chưa lên, cho phép đăng lại (False)
