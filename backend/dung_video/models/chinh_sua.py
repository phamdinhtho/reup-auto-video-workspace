"""Mô hình yêu cầu chỉnh sửa video bằng ffmpeg: nguồn, phụ đề, logo, watermark, vùng che, cắt khung, tác vụ chỉnh sửa và ghép."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator


class EditSource(BaseModel):
    kind: Literal["token", "upload", "library"]
    ref: str                                         # token: mã/URL tải đã đăng ký; upload: mã file; library: mã mục trong kho
    track: Literal["video", "audio"] = "video"       # chỉ dùng với library: "audio" = file tiếng của mục lưu tách riêng


_HEX = r"^#[0-9A-Fa-f]{6}$"


class SubStyle(BaseModel):
    """Kiểu phụ đề cứng (xem phu_de/services/dot_phu_de.py). Tên font phải khớp FONT_FILES ở đó (schemas không import service)."""
    font: Literal["Arial", "Arial Black", "Verdana", "Tahoma", "Georgia", "Times New Roman", "Trebuchet MS"] = "Arial"
    size: float = Field(5.5, ge=2, le=12)             # % cạnh ngắn của khung hình
    color: str = Field("#FFFFFF", pattern=_HEX)
    outline_color: str = Field("#000000", pattern=_HEX)
    outline: float = Field(2.0, ge=0, le=6)
    box: bool = False                                  # nền hộp phía sau chữ
    box_color: str = Field("#000000", pattern=_HEX)
    box_opacity: float = Field(0.6, ge=0, le=1)
    bold: bool = True
    position: Literal["bottom", "middle", "top"] = "bottom"
    margin: float = Field(6.0, ge=0, le=40)            # % chiều cao, tính từ mép trên/dưới


class EditSubtitles(BaseModel):
    mode: Literal["soft", "burn", "file"] = "soft"     # nhúng mềm / đốt lên hình / xuất file .srt riêng
    lang: str = "vi"
    facebook_name: bool = False  # đặt tên file .srt theo chuẩn Facebook (vi_VN, en_US...)
    cues: list[list]            # [bắt đầu (giây), độ dài (giây), nội dung]
    style: SubStyle | None = None   # chỉ dùng khi mode == "burn"


class EditLogo(BaseModel):
    source: EditSource                  # ảnh logo đã tải lên
    position: Literal["tl", "tr", "bl", "br"] = "br"
    x: float | None = None              # vị trí tuỳ ý, 0..1 trên phần còn trống (0 = sát trái/trên, 1 = sát phải/dưới)
    y: float | None = None
    size: float = 15                    # % chiều rộng video
    opacity: float = 1.0


class WatermarkText(BaseModel):
    """Chữ watermark: nội dung và kiểu chữ (font chỉ nhận tên trong phu_de/services/dot_phu_de.FONT_FILES)."""
    text: str = Field(min_length=1, max_length=80)
    font: Literal["Arial", "Arial Black", "Verdana", "Tahoma", "Georgia", "Times New Roman", "Trebuchet MS"] = "Arial"
    color: str = Field("#FFFFFF", pattern=_HEX)
    outline_color: str = Field("#000000", pattern=_HEX)
    outline: float = Field(2.0, ge=0, le=6)
    bold: bool = True


class EditWatermark(WatermarkText):
    x: float = Field(0.04, ge=0, le=1)        # vị trí trên phần còn trống, như logo
    y: float = Field(0.95, ge=0, le=1)
    size: float = Field(25, ge=3, le=80)      # % chiều rộng video
    opacity: float = Field(0.8, ge=0.1, le=1)
    # Dời chỗ (14/11/2026, người dùng: "không đứng yên 1 chỗ mà khoảng 5 phút dịch chuyển random 1 chỗ khác"): cứ mỗi `move_every_min` phút watermark nhảy sang một vị trí ngẫu nhiên khác
    # (đoạn đầu ở đúng x, y đã chọn). None = chưa nói: chỉnh sửa tự động của quy trình dùng mặc định `bien_tap.WM_DOI_CHO_MAC_DINH_PHUT` (quy trình cũ chưa lưu trường này cũng dời),
    # tab Chỉnh sửa tay giữ đứng yên (khung xem trước không vẽ được chuyển động). 0 = đứng yên.
    move_every_min: float | None = Field(None, ge=0, le=60)


class EditRegion(BaseModel):
    """Vùng chữ gốc cần che/xoá, toạ độ theo tỉ lệ 0..1 của khung hình."""
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    mode: Literal["blur", "box", "delogo", "inpaint"] = "blur"   # làm mờ / hộp đen đặc / xoá logo (ffmpeg nội suy từ viền) / tái tạo (OpenCV inpaint)
    start: float = Field(default=0, ge=0)               # đoạn áp dụng, tính bằng giây của video nguồn
    end: float | None = Field(default=None, ge=0)       # None = đến hết
    # Vùng che DI ĐỘNG theo một vật thể đã theo dõi (`POST /api/edit/track`): các điểm [giây của video nguồn, x, y, w, h], toạ độ 0..1.
    # Có `track` thì x/y/w/h ở trên chỉ là khung ban đầu; vùng chỉ có tác dụng từ điểm đầu tới điểm cuối của `track` (hết dấu vết thì không che bừa).
    track: list[list[float]] | None = Field(default=None, max_length=20000)
    # Vùng che theo LỊCH (chữ nhảy vị trí, do bước dò chữ `tim_chu_can_che` dựng): các dòng [giây bắt đầu, giây kết thúc, x, y, w, h] (giây của video nguồn, toạ độ 0..1).
    # Mỗi dòng che đúng hộp đó trong đoạn thời gian đó; x/y/w/h ở trên chỉ là hộp bao. Làm bằng ffmpeg (chuỗi ảnh mặt nạ), nên chỉ nhận mode blur/box.
    windows: list[list[float]] | None = Field(default=None, max_length=20000)
    # Chữ khác ĐÈ lên vùng che (vừa khít hộp, giữ tỉ lệ). Dùng được với vùng cố định và vùng che theo lịch; không dùng với vùng theo dõi vật thể / tái tạo.
    replace: "WatermarkText | None" = None

    @field_validator("windows")
    @classmethod
    def _kiem_tra_windows(cls, v):
        if not v:
            return None
        for p in v:
            if len(p) != 6 or not all(n == n and abs(n) < 1e9 for n in p):
                raise ValueError("Mỗi đoạn che phải có 6 số: giây bắt đầu, giây kết thúc, x, y, w, h")
            t0, t1, x, y, w, h = p
            if t0 < 0 or t1 <= t0 or not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
                raise ValueError("Đoạn che không hợp lệ (thời gian phải tăng, hộp nằm trong khung hình 0..1)")
        return v

    @model_validator(mode="after")
    def _kiem_tra_lich_va_chu_de(self):
        if self.windows or self.replace:
            if self.track or self.mode in ("inpaint", "delogo"):
                raise ValueError("Vùng che theo lịch hoặc có chữ đè chỉ dùng cách che làm mờ hoặc hộp đen (không dùng theo dõi vật thể, tái tạo, xoá logo)")
        return self

    @model_serializer(mode="wrap")
    def _bo_khoa_rong(self, handler):
        # Không có thì KHÔNG ghi khoá: giữ nguyên chữ ký công đoạn "edit" của mọi quy trình cũ có vùng che
        d = handler(self)
        if isinstance(d, dict):
            for k in ("windows", "replace"):
                if d.get(k) is None:
                    d.pop(k, None)
        return d

    @field_validator("track")
    @classmethod
    def _kiem_tra_track(cls, v):
        if v is None:
            return v
        truoc = -1.0
        for p in v:
            if len(p) != 5:
                raise ValueError("Mỗi điểm theo dõi phải có 5 số: giây, x, y, w, h")
            t, x, y, w, h = p
            if not all(map(lambda n: n == n and abs(n) < 1e9, p)):          # chặn NaN / vô cực
                raise ValueError("Điểm theo dõi không hợp lệ")
            if t < truoc or t < 0 or not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
                raise ValueError("Điểm theo dõi phải theo thứ tự thời gian và nằm trong khung hình (0..1)")
            truoc = t
        return v or None


class EditCrop(BaseModel):
    """Cắt khung hình (crop): chỉ GIỮ LẠI vùng này, phần ngoài (logo góc, viền chữ...) bị bỏ. Toạ độ theo tỉ lệ 0..1 của khung hình nguồn.
    Chạy sau che vùng (toạ độ nguồn) và trước đổi khung / phụ đề / logo."""
    x: float = Field(0, ge=0, lt=1)
    y: float = Field(0, ge=0, lt=1)
    w: float = Field(1, ge=0.2, le=1)            # giữ tối thiểu 20% mỗi chiều: nhỏ hơn thì hình vỡ khi phóng lại
    h: float = Field(1, ge=0.2, le=1)
    scale: bool = True                           # phóng phần còn lại về cỡ khung gốc (giữ độ phân giải, ví dụ vẫn 1080p) khi không đổi khung hình xuất

    @model_validator(mode="after")
    def _trong_khung(self):
        if self.x + self.w > 1.0005 or self.y + self.h > 1.0005:
            raise ValueError("Vùng cắt khung hình phải nằm trong khung hình")
        return self


class DetectRegions(BaseModel):
    video: EditSource


class TrackObject(BaseModel):
    """Theo dõi một vật thể do người dùng khoanh ở khung hình giây `t`, từ đó trở đi (xem dung_video/services/theo_vat_the.py)."""
    video: EditSource
    t: float = Field(ge=0)                             # giây của video nguồn, khung hình đã khoanh vật thể
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    until: float | None = Field(default=None, ge=0)    # dừng theo dõi ở giây này (None = đến hết video hoặc đến khi mất vật thể)


class EditJob(BaseModel):
    video: EditSource | None = None
    audio: EditSource | None = None
    start: float = 0
    end: float | None = None
    duration: float | None = None      # thời lượng nguồn (để tính phần trăm)
    output: Literal["mp4", "mp3", "m4a", "srt"] = "mp4"       # "srt": chỉ xuất phụ đề, không cần video
    precise: bool = False              # mã hoá lại để cắt chính xác từng khung hình
    mute: bool = False                 # xuất video không có âm thanh
    subtitles: EditSubtitles | None = None
    logo: EditLogo | None = None
    watermark: EditWatermark | None = None    # chữ in lên hình (vẽ bằng Pillow, chồng như logo)
    regions: list[EditRegion] = Field(default_factory=list, max_length=6)    # che/xoá chữ gốc, chạy trước phụ đề và logo
    crop: EditCrop | None = None                       # cắt khung hình: chỉ giữ vùng này (sau che vùng, trước đổi khung)
    name: str = "video"
    # Khung hình xuất (chỉ mp4): original giữ nguyên; youtube 16:9 (1920x1080), reels 9:16 (1080x1920, dùng cho Facebook
    # Reels / YouTube Shorts), square 1:1 (1080x1080). Khác tỉ lệ nguồn thì xử lý theo `fit`.
    format: Literal["original", "youtube", "reels", "square"] = "original"
    fit: Literal["blur", "crop", "pad"] = "blur"        # blur: giữ đủ hình trên nền mờ · crop: cắt giữa lấp đầy · pad: viền đen
    save_to_library: bool = False                       # nguồn từ Kho: lưu bản xuất vào Kho (ClipNest / Thành phẩm: Chỉnh sửa)
    mark_item: str | None = Field(None, max_length=40)  # mã mục Kho mà nguồn (file tải lên) được tạo ra từ đó, ví dụ video lồng tiếng của tab Quy trình: chỉ để đánh dấu bước "Chỉnh sửa" của mục đó là đã làm tay
    # Chia đoạn đã chọn thành các phần dài tối đa chừng này giây (chỉ mp4, mã hoá lại để cắt đúng mốc); nhiều hơn một phần
    # thì kết quả là file zip và từng phần tải riêng được. Không dùng với phụ đề mềm / file .srt riêng.
    split_seconds: int | None = Field(None, ge=10, le=600)


class ComposeJob(BaseModel):
    clips: list[EditSource]                 # các clip hình ghép theo thứ tự (tiếng gốc của clip bị bỏ)
    audio: EditSource                       # nguồn âm thanh mới (ví dụ video đã có bản dịch tiếng Việt)
    fit: Literal["audio", "loop", "video"] = "audio"   # độ dài kết quả theo âm thanh / lặp video cho đủ âm thanh / theo video
    name: str = "video"
    music: EditSource | None = None         # nhạc nền (None = tắt): lặp cho đủ độ dài, mờ dần ở cuối, trộn nhỏ phía sau âm thanh
    music_volume: float = Field(0.25, ge=0, le=1)   # âm lượng nhạc nền so với âm thanh chính; <= 0,01 coi như tắt
