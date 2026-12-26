"""Mô hình bước "Chỉnh sửa tự động" của quy trình: che phụ đề gốc, che chữ theo nội dung / ở góc, logo, watermark."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer

from backend.dung_video.models.chinh_sua import EditCrop, EditRegion, EditWatermark, WatermarkText


class CoverSubs(BaseModel):
    """Che dải phụ đề cứng của video gốc trước khi in phụ đề mới (dải ngang toàn chiều rộng khung hình)."""
    mode: Literal["box", "blur"] = "box"                # hộp đen đặc / làm mờ
    position: Literal["bottom", "middle", "top"] = "bottom"
    height: float = Field(0.16, ge=0.05, le=0.5)        # chiều cao dải che, tỉ lệ chiều cao khung hình
    top: float | None = Field(None, ge=0.0, le=0.95)    # mép trên của dải che (tỉ lệ chiều cao khung hình); có giá trị thì thay cho `position`
    auto: bool = True                                   # tự dò vị trí phụ đề từng lúc rồi che đúng chỗ (phu_de/vi_tri_chu); không dò được thì dùng dải cố định ở trên
    windows: list[list[float]] | None = Field(None, max_length=20000)   # máy chủ điền khi `auto`: các đoạn che [bắt đầu, kết thúc, trên, dưới, trái, phải] (giây, tỉ lệ chiều cao / bề rộng; đoạn 4 số cũ = cả bề rộng)


class AutoEditLogo(BaseModel):
    """Logo mặc định (đã lưu ở tab Chỉnh sửa) tự chèn vào video thành phẩm."""
    position: Literal["tl", "tr", "bl", "br"] = "br"
    size: float = Field(15, ge=3, le=60)        # % chiều rộng video
    opacity: float = Field(1.0, ge=0.1, le=1)
    # Logo riêng của quy trình: mã logo trong thư viện (`dung_video/services/thu_vien_logo`). Không có = dùng logo mặc định đã lưu ở tab Chỉnh sửa.
    file: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")

    @model_serializer(mode="wrap")
    def _bo_file_rong(self, handler):
        # Không chọn logo riêng thì KHÔNG ghi khoá `file`: giữ nguyên chữ ký công đoạn "edit" của mọi quy trình cũ có logo
        d = handler(self)
        if isinstance(d, dict) and d.get("file") is None:
            d.pop("file", None)
        return d


class CoverText(BaseModel):
    """Che một đoạn chữ CỤ THỂ trên hình (ví dụ tên kênh gốc "YTB: Nâu ReviewPhim"), dù nó nhảy vị trí: bước dò chữ đọc chữ trên hình (OCR), so khớp không
    phân biệt hoa thường/dấu, rồi che đúng chỗ và đúng lúc nó xuất hiện. `replace` (tuỳ chọn) là chữ khác đè lên vùng che."""
    text: str = Field(min_length=2, max_length=120)
    mode: Literal["blur", "box"] = "blur"
    replace: WatermarkText | None = None

    @field_validator("text")
    @classmethod
    def _gon_chu(cls, v):
        v = " ".join(str(v).split())
        if len(v) < 2:
            raise ValueError("Chữ cần che quá ngắn")
        return v


class CoverCorners(BaseModel):
    """Che MỌI chữ xuất hiện ở các góc chỉ định (tên kênh, watermark, đồng hồ...): bước dò chữ đọc chữ trong ô góc `w` x `h` (tỉ lệ khung hình), CÓ chữ thì che đúng chỗ
    và đúng lúc đó, không có chữ thì không che gì. Khác `CoverText` ở chỗ không cần biết trước chữ là gì."""
    corners: list[Literal["tl", "tr", "bl", "br"]] = Field(min_length=1, max_length=4)
    w: float = Field(0.35, ge=0.1, le=0.6)       # bề rộng ô dò chữ ở mỗi góc, tỉ lệ chiều rộng khung hình
    h: float = Field(0.15, ge=0.05, le=0.4)      # chiều cao ô dò chữ, tỉ lệ chiều cao khung hình
    mode: Literal["blur", "box"] = "blur"

    @field_validator("corners")
    @classmethod
    def _bo_goc_trung(cls, v):
        return [g for i, g in enumerate(v) if g not in v[:i]]


class AutoEdit(BaseModel):
    """Chỉnh sửa tự động sau khi dựng video lồng tiếng (quy trình theo lịch): cắt đầu/cuối, logo, chữ watermark, che vùng cố định."""
    trim_start: float = Field(0, ge=0, le=600)  # giây cắt bỏ ở đầu
    trim_end: float = Field(0, ge=0, le=600)    # giây cắt bỏ ở cuối
    logo: AutoEditLogo | None = None
    watermark: EditWatermark | None = None
    regions: list[EditRegion] = Field(default_factory=list, max_length=6)
    # Khung hình xuất, cùng nghĩa với EditJob.format/fit: reels 9:16 (Facebook Reels / YouTube Shorts), youtube 16:9, square 1:1
    format: Literal["original", "youtube", "reels", "square"] = "original"
    fit: Literal["blur", "crop", "pad"] = "blur"
    crop: EditCrop | None = None                 # cắt khung hình: chỉ giữ vùng này (bỏ logo góc, viền...), cùng nghĩa với EditJob.crop
    cover_texts: list[CoverText] = Field(default_factory=list, max_length=3)   # che chữ theo NỘI DUNG (tự dò trên hình), kèm chữ đè tuỳ chọn
    cover_corners: CoverCorners | None = None    # che MỌI chữ ở các góc chỉ định (có chữ thì che)

    @model_serializer(mode="wrap")
    def _bo_crop_rong(self, handler):
        # Không có crop thì KHÔNG ghi khoá `crop`: giữ nguyên chữ ký công đoạn "edit" và khoá bản chỉnh sửa đã lưu của mọi quy trình cũ
        # (thêm khoá `crop: null` vào bản dump sẽ làm mọi video đã chỉnh sửa thành "phải làm lại")
        d = handler(self)
        if isinstance(d, dict):
            if d.get("crop") is None:
                d.pop("crop", None)
            if not d.get("cover_texts"):
                d.pop("cover_texts", None)             # như crop: không có thì không ghi khoá
            if d.get("cover_corners") is None:
                d.pop("cover_corners", None)
        return d
