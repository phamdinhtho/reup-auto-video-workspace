"""Các mô hình dữ liệu (pydantic) của yêu cầu gửi lên API."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_serializer, model_validator


class AnalyzeRequest(BaseModel):
    url: str


class LibrarySave(BaseModel):
    url: str
    # Lưu bằng link tải xuống do người dùng dán (mp4): server tải file đó thay vì tự phân tích và tải; thông tin hiển thị lấy từ
    # thẻ video mà người dùng đang xem (chỉ là chữ, không dùng để tải gì)
    download_url: str | None = Field(None, max_length=4000)
    title: str = Field("", max_length=300)
    channel: str = Field("", max_length=120)
    channel_url: str = Field("", max_length=300)
    description: str = Field("", max_length=4000)
    duration: float | None = Field(None, ge=0, le=86400 * 3)


class LibraryBatch(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=50)


class LibraryCrawl(BaseModel):
    profile_id: str = Field(max_length=64)
    limit: int = Field(20, ge=1, le=200)
    offset: int = Field(0, ge=0, le=5000)   # bắt đầu từ video thứ offset+1 ("Lấy thêm" video cũ hơn)


class ScheduleAuto(BaseModel):
    enabled: bool | None = None
    mode: Literal["interval", "daily"] | None = None
    every_hours: int | None = Field(None, ge=1, le=168)
    at: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class ScheduleChannel(BaseModel):
    enabled: bool | None = None
    limit: int | None = Field(None, ge=1, le=50)


class ScheduleUpdate(BaseModel):
    auto: ScheduleAuto | None = None
    channels: dict[str, ScheduleChannel] | None = Field(None, max_length=200)


class LibrarySplit(BaseModel):
    item_id: str = Field(max_length=64)
    parts: int = Field(2, ge=2, le=20)


class LibraryJoin(BaseModel):
    item_ids: list[str] = Field(min_length=2, max_length=20)
    name: str | None = Field(None, max_length=120)


class LibraryTrim(BaseModel):
    """Cắt MỘT đoạn của video trong kho thành video mới (video cũ giữ nguyên)."""
    item_id: str = Field(max_length=64)
    start: float = Field(0, ge=0)                       # giây bắt đầu đoạn cắt (0 = từ đầu video)
    seconds: float = Field(gt=0, le=6 * 3600)           # độ dài đoạn cắt, giây
    name: str | None = Field(None, max_length=120)      # tiêu đề video mới (bỏ trống = tên gốc + nhãn đoạn)


class LibraryCheck(BaseModel):
    urls: list[str] = Field(max_length=100)


class YeuCauKhoiPhucSaoLuu(BaseModel):
    bundle: dict                           # nội dung file sao lưu; service sao lưu kiểm tra từng phần


class YeuCauKhoiPhucFirebase(BaseModel):
    file: str = Field(pattern=r"^firebase-\d{8}(-\d{6})?\.json$")   # tên bản sao lưu trong data/backup/ (service kiểm lại và không nhận đường dẫn)


class LibraryCleanup(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)
    unposted: bool = False                 # gồm cả video đã có thành phẩm nhưng chưa đăng


class LibraryExclude(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)       # mã video GỐC cần loại bỏ (hoặc khôi phục)


class LibraryWorkflow(BaseModel):
    workflow_id: str = Field(min_length=1, max_length=64)           # quy trình theo lịch sẽ nhận video
    force: bool = False                                             # video đã có quy trình: false thì máy chủ chỉ cảnh báo (409), true mới chuyển


class LibraryCleanupCompleted(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)       # mã video GỐC đã Hoàn thành


class LibraryEstimate(BaseModel):
    item_ids: list[str] = Field(max_length=500)
    langs: int = Field(1, ge=1, le=16)


class YeuCauDichVanBan(BaseModel):
    texts: list[str]
    target: str = Field("vi", pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")
    genre: str | None = Field(None, pattern=r"^[a-z_]{0,20}$")     # thể loại nội dung (mã trong ai/services/dich.GENRES)
    note: str | None = Field(None, max_length=300)                  # ghi chú cách dịch riêng của kênh


# Key AI dịch: độ dài/ký tự của api_key kiểm ở service (lỗi validate của pydantic lặp lại nội dung key)
class TaoKhoaAI(BaseModel):
    provider: str
    api_key: str | None = None
    model: str | None = None      # rỗng = model gợi ý của nhà cung cấp
    base: str | None = None       # địa chỉ API; rỗng = địa chỉ gợi ý của nhà cung cấp (riêng "custom" bắt buộc)
    label: str | None = None


class CapNhatKhoaAI(BaseModel):
    label: str | None = None
    model: str | None = None
    api_key: str | None = None    # rỗng = giữ key đã lưu
    base: str | None = None


class YeuCauKiemTraKetNoiAI(BaseModel):
    provider: str
    model: str | None = None
    api_key: str | None = None    # rỗng + key_id = dùng key đã lưu (hộp Sửa)
    base: str | None = None
    key_id: str | None = Field(None, pattern=r"^[A-Za-z0-9]{1,16}$")


class CapNhatWebChat(BaseModel):
    enabled: bool                 # bật/tắt dịch qua trang web chat (ai/services/chat_web.py)


class NhapCookieGrok(BaseModel):
    # Nội dung cookie đăng nhập grok.com (JSON hoặc Netscape). CỐ Ý KHÔNG đặt `max_length`/ràng buộc nào: khi vi phạm, pydantic đưa nguyên giá trị đã nhập vào thông báo lỗi 422
    # (lộ cookie ra response và log). Kiểm tra độ dài làm trong `grok_web.parse_cookies` với thông báo không chứa nội dung.
    text: str


class CapNhatNguonLoiGoc(BaseModel):
    """Công tắc nguồn lấy lời gốc dùng AI (xem phu_de/services/nguon_loi_goc.py); trường không gửi thì giữ nguyên."""
    meta_nghe: bool | None = None       # Meta AI nghe bản nhẹ (hình đen + giọng), nguồn nghe đứng đầu (mặc định bật)
    grok_nghe: bool | None = None       # Grok nghe âm thanh lấy lời và cảm xúc (mặc định bật)
    qwen_nghe: bool | None = None       # Qwen nghe âm thanh khi Meta AI và Grok không dùng được (mặc định bật; công tắc riêng, chưa đặt thì theo grok_nghe)
    ocr_ai: bool | None = None          # đọc chữ in trên hình bằng AI cho video có phụ đề cứng (mặc định tắt)
    deepseek_cuoi: bool | None = None   # DeepSeek đọc chữ in trên hình như ngoại lệ cuối khi mọi nguồn nghe đều lỗi (mặc định bật; vẫn cần DeepSeek đã bật)


class BatTatDichBangKhoa(BaseModel):
    enabled: bool                 # bật/tắt dịch bằng API key đang dùng (key vẫn được giữ)


class YeuCauXemTruocModelAI(BaseModel):
    provider: str
    api_key: str | None = None    # rỗng + key_id = dùng key đã lưu (hộp Sửa)
    base: str | None = None
    key_id: str | None = Field(None, pattern=r"^[A-Za-z0-9]{1,16}$")


class CookieImport(BaseModel):
    text: str    # nội dung cookies.txt; độ dài kiểm ở service (lỗi validate của pydantic sẽ lặp lại nội dung cookie)


class ProfileCreate(BaseModel):
    url: str
    name: str | None = None
    avatar: str | None = None


class ChuoiPhanDoiTen(BaseModel):
    ten: str = Field(min_length=1, max_length=100)


class CapNhatCauHinhSnapwc(BaseModel):
    enabled: bool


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


class LibraryTrackRegions(BaseModel):
    regions: list[EditRegion] = Field(default_factory=list, max_length=6)       # chỉ nhận vùng đã theo dõi vật thể (mỗi vùng có `track`)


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


class ModelReq(BaseModel):
    name: Literal["tiny", "base", "small"] = "small"


class SttJob(BaseModel):
    video: EditSource | None = None
    audio: EditSource | None = None


class CoverSubs(BaseModel):
    """Che dải phụ đề cứng của video gốc trước khi in phụ đề mới (dải ngang toàn chiều rộng khung hình)."""
    mode: Literal["box", "blur"] = "box"                # hộp đen đặc / làm mờ
    position: Literal["bottom", "middle", "top"] = "bottom"
    height: float = Field(0.16, ge=0.05, le=0.5)        # chiều cao dải che, tỉ lệ chiều cao khung hình
    top: float | None = Field(None, ge=0.0, le=0.95)    # mép trên của dải che (tỉ lệ chiều cao khung hình); có giá trị thì thay cho `position`
    auto: bool = True                                   # tự dò vị trí phụ đề từng lúc rồi che đúng chỗ (phu_de/vi_tri_chu); không dò được thì dùng dải cố định ở trên
    windows: list[list[float]] | None = Field(None, max_length=20000)   # máy chủ điền khi `auto`: các đoạn che [bắt đầu, kết thúc, trên, dưới] (giây, tỉ lệ chiều cao)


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


def _gon_ten_vietsub(v):
    """Tên người vietsub: bỏ ký tự điều khiển và `<` `>` (chữ này được vẽ lên hình và ghi vào .srt), gộp khoảng trắng; rỗng thì None."""
    if v is None:
        return None
    return " ".join(re.sub(r"[\x00-\x1f\x7f<>]", " ", str(v)).split()) or None


TenVietsub = Annotated[Annotated[str, Field(max_length=60)] | None, BeforeValidator(_gon_ten_vietsub)]


class DocThuVanBan(BaseModel):
    """Nghe thử giọng đọc bằng văn bản người dùng dán vào (`POST /api/dub/sample`): mỗi dòng đọc riêng như lúc lồng tiếng. Khác `GET /api/dub/sample`
    (một câu mẫu cố định theo ngôn ngữ). `text` giới hạn rộng ở đây; phần đọc thật được cắt ngắn ở `giong_noi/services/doc_thu.py`."""
    lang: str = Field(min_length=2, max_length=8)
    voice: str = Field("", max_length=80)                    # bỏ trống = giọng mặc định của giới tính
    gender: Literal["Female", "Male"] = "Female"
    rate: int = Field(0, ge=-50, le=50)                      # cùng giới hạn DUB_RATE_LIMIT
    text: str = Field(min_length=1, max_length=6000)


class DubJob(BaseModel):
    video: EditSource | None = None
    audio: EditSource | None = None
    cues: list[list] | None = None          # lời gốc [bắt đầu, độ dài, chữ]; không có thì tự nhận dạng giọng nói
    src_lang: str | None = None
    langs: list[str]
    gender: Literal["Female", "Male"] = "Female"
    voices: dict[str, str] | None = None    # giọng đọc riêng cho từng ngôn ngữ {mã ngôn ngữ: tên giọng edge-tts}
    cue_genders: list[Literal["Female", "Male"] | None] | None = Field(None, max_length=20000)   # giới tính người nói ở từng dòng lời gốc (cùng thứ tự `cues`); None = dùng `gender` cho cả video
    voices_by: dict[str, dict[str, str] | None] | None = None    # giọng riêng theo giới tính rồi ngôn ngữ {Female: {vi: ...}, Male: {...}}, dùng khi có `cue_genders`
    cut_end: float | None = Field(None, ge=0)    # cắt bỏ phần video từ giây này trở đi (đoạn kết thẻ kênh của Bilibili): video, tiếng và lời gốc đều dừng ở đây
    rate: int = Field(0, ge=-50, le=50)     # tốc độ đọc, % so với mặc định
    emotion: bool = True                    # LUÔN BẬT (13/11/2026): nhờ DeepSeek gắn nhãn cảm xúc từng dòng lời gốc rồi đọc có biểu cảm (xem giong_noi/services/cam_xuc.py). Không còn là tuỳ chọn: `create_dub_job` ép True dù yêu cầu gửi false; trường giữ lại để đọc tác vụ và yêu cầu cũ
    keep_original: bool = True              # khi ghép vào mp4: giữ tiếng gốc làm luồng đầu tiên
    make_zip: bool = False                  # tuỳ chọn: gói tất cả mp3 và phụ đề vào một file .zip
    mux_video: bool = False                 # tuỳ chọn: ngoài các file mp3, ghép thêm các luồng tiếng vào một mp4
    render: bool = False                    # render mp4 hoàn chỉnh: tiếng lồng đầu tiên là luồng mặc định
    default_lang: str | None = None         # khi render: ngôn ngữ lồng tiếng làm luồng mặc định (kể cả khi video gốc là tiếng Việt)
    export_srt: bool = True                 # xuất file .srt từng ngôn ngữ (tắt thì không đưa vào kết quả và file zip)
    srt_facebook: bool = False              # đặt tên file .srt theo chuẩn Facebook: <tên>.vi_VN.srt
    burn_subs: bool = False                 # khi render: đốt phụ đề của ngôn ngữ đầu tiên lên hình
    sub_credit: TenVietsub = None           # tên ghi công: câu "Phim được thuyết minh bởi <tên>" chèn sau khi dịch vào khoảng trống không có lời (không ở đầu video), được ĐỌC và có trong .srt / bản in lên hình, chỉ tiếng Việt; rỗng = không ghi
    cover_subs: CoverSubs | None = None     # khi render: che dải phụ đề cứng có sẵn của video gốc (trước khi đốt phụ đề mới)
    auto_edit: AutoEdit | None = None       # khi render: chỉnh sửa tự động bản video vừa dựng, kết quả là file "video-edited"
    sub_style: SubStyle | None = None       # kiểu chữ của phụ đề cứng (mặc định nếu không gửi)
    music: EditSource | None = None         # nhạc nền (file tải lên): trộn vào mọi bản tiếng lồng, lặp lại cho đủ độ dài
    music_volume: float = Field(0.25, ge=0, le=1)   # âm lượng nhạc nền so với giọng đọc
    orig_volume: float = Field(0.0, ge=0, le=1)     # giữ tiếng gốc nhỏ phía sau giọng đọc (0 = tắt)
    duck: bool = True                               # tự hạ tiếng gốc khi có giọng đọc
    genre: str | None = Field(None, pattern=r"^[a-z_]{0,20}$")   # thể loại dịch (xem ai/services/dich.GENRES)
    style_note: str | None = Field(None, max_length=300)         # ghi chú cách dịch riêng
    duration: float | None = None
    name: str = "video"
    meta: dict | None = None                # ngữ cảnh do frontend gửi kèm (lưu cùng tác vụ để mở lại trang vẫn dựng được kết quả)


class DubResume(BaseModel):
    """Chạy tiếp tác vụ lồng tiếng đã tạm dừng: nguồn mới (mã tải vừa phân tích lại), phần còn lại dùng dữ liệu đã lưu."""
    video: EditSource | None = None
    audio: EditSource | None = None


class CapNhatCauHinhStudio(BaseModel):
    url: str | None = Field(None, max_length=200)      # địa chỉ Studio; chỉ nhận máy này (127.0.0.1 / localhost)
    page: str | None = Field(None, pattern=r"^([a-z0-9-]{2,40})?$")
    targets: list[Literal["facebook", "youtube"]] | None = Field(None, max_length=2)


class YeuCauGuiStudio(BaseModel):
    page: str | None = Field(None, pattern=r"^[a-z0-9-]{2,40}$")
    targets: list[Literal["facebook", "youtube"]] | None = Field(None, min_length=1, max_length=2)
    force: bool = False                                 # gửi lại dù đã có dấu đã gửi


class YeuCauChayBaiDang(BaseModel):
    """Quy trình 4 (reup bài đăng ảnh + chữ của kênh YouTube lên Facebook). Kênh và nơi đăng chỉ nhận MÃ đã lưu, không nhận URL."""
    kenh_id: str = Field(..., pattern=r"^[A-Za-z0-9_-]{4,40}$")
    dich_id: str = Field(..., pattern=r"^[A-Za-z0-9_-]{4,40}$")
    gioi_han: int = Field(5, ge=1, le=30)               # số bài mới nhất của kênh được QUÉT mỗi lần chạy
    dich_sang_vi: bool = True                           # dịch chữ sang tiếng Việt (bài đã là tiếng Việt thì giữ)
    ai_chinh_sua: bool = True                           # nhờ AI (DeepSeek) viết lại chữ, bỏ tên nguồn và lời kêu gọi; link và dòng "Nguồn:" luôn bị bỏ bằng mã, tắt AI cũng vậy
    chay_thu: bool = False                              # đi tới nút Đăng rồi dừng, KHÔNG đăng


class YeuCauDatLaiBaiDang(BaseModel):
    dich_id: str = Field(..., pattern=r"^[A-Za-z0-9_-]{4,40}$")
    trang_thai: Literal["da_dang", "chua"]              # da_dang: đã kiểm tra, bài đã lên Facebook; chua: chưa lên, cho đăng lại


class DangTrinhDuyet(BaseModel):
    """Đăng thành phẩm lên các nơi đăng đã lưu (kênh YouTube, page Facebook) bằng cửa sổ trình duyệt thật, sau khi lưu vào Kho."""
    dich: list[str] = Field(min_length=1, max_length=4, description="mã các nơi đăng đã lưu, mỗi nền tảng một nơi")
    nhan_ai: bool = Field(False, description="khai báo video là nội dung do AI tạo/tổng hợp khi đăng (nhãn của nền tảng); không bật được nhãn thì không đăng")
    anh_bia: bool = Field(False, description="đặt ảnh bìa riêng của thành phẩm (ảnh .vi.jpg trong Kho) khi đăng; hiện YouTube, TikTok và Facebook Page tự đặt được, nơi khác ghi lưu ý. Không đặt được thì vẫn đăng")

    @field_validator("dich")
    @classmethod
    def _ma_hop_le(cls, v):
        if any(not re.fullmatch(r"[0-9a-f]{12}", x) for x in v):
            raise ValueError("Mã nơi đăng không hợp lệ")
        return list(dict.fromkeys(v))


class DangNoiDang(BaseModel):
    nen_tang: Literal["youtube", "facebook", "tiktok"]
    ten: str = Field("", max_length=80)
    url: str = Field("", max_length=400)             # Facebook cá nhân không cần link
    loai: Literal["page", "ca_nhan"] | None = None   # chỉ Facebook: page (Meta Business Suite) hoặc tài khoản cá nhân


class YeuCauDang(BaseModel):
    dich: list[str] = Field(min_length=1, max_length=4)
    force: bool = False                                 # đăng lại dù đã có dấu đã đăng
    chay_thu: bool = False                              # làm mọi bước tới nút đăng cuối rồi dừng, không đăng
    nhan_ai: bool = False                               # khai báo nội dung do AI tạo (xem DangTrinhDuyet.nhan_ai)
    anh_bia: bool = True                                # đặt ảnh bìa riêng của thành phẩm nếu có (YouTube, TikTok, Facebook Page); không có ảnh thì bỏ qua

    @field_validator("dich")
    @classmethod
    def _ma_hop_le(cls, v):
        if any(not re.fullmatch(r"[0-9a-f]{12}", x) for x in v):
            raise ValueError("Mã nơi đăng không hợp lệ")
        return list(dict.fromkeys(v))


class YeuCauDaDang(BaseModel):
    nen_tang: Literal["youtube", "facebook", "tiktok"]
    link: str = Field("", max_length=300)


class WorkflowOptions(BaseModel):
    """Tuỳ chọn xử lý của một quy trình theo lịch: ảnh chụp các lựa chọn ở form Quy trình 1 lúc lưu
    (không gồm nhạc nền vì file tải lên hết hạn sau 6 giờ, và không gồm bước duyệt phụ đề vì cần người ngồi duyệt)."""
    mode: Literal["dub", "original"] = "dub"    # dub: dịch, lồng tiếng, dựng lại video; original: giữ video gốc (không render lại), chỉ lưu thành phẩm
    langs: list[str] = Field(min_length=1, max_length=20)
    gender: Literal["Female", "Male"] = "Female"
    auto_gender: bool = False               # nghe giọng người nói trong video gốc để chọn giọng đọc nam/nữ; `gender` chỉ dùng khi không đoán được
    cut_outro: bool = True                  # cắt đoạn kết gắn thêm cuối video (thẻ kênh nền đen của Bilibili), tự dò điểm cắt
    multi_voice: bool = True                # (cần auto_gender) mỗi dòng đọc bằng giọng đúng giới của người nói dòng đó, không chỉ một giọng cho cả video
    voices: dict[str, str] | None = None
    # giọng riêng theo giới tính, dùng khi auto_gender (voices chỉ hợp với `gender`); giới tính chưa chọn giọng nào thì form gửi null
    voices_by: dict[Literal["Female", "Male"], dict[str, str] | None] | None = None
    rate: int = Field(0, ge=-50, le=50)
    emotion: bool = True                    # xem DubJob.emotion: luôn bật, giá trị lưu trong quy trình cũ bị BỎ QUA (`_build_request` luôn đặt True) và không vào chữ ký công đoạn
    render: bool = True
    export_srt: bool = True
    burn_subs: bool = False
    sub_credit: TenVietsub = None           # xem DubJob.sub_credit
    split_over_min: int | None = Field(None, ge=10, le=3000)   # tự CHIA video dài hơn chừng này phút thành nhiều phần trước khi xử lý (None = không chia); xem dung_video/chia_video_dai.py
    split_part_min: int = Field(80, ge=10, le=600)             # độ dài mong muốn mỗi phần (phút): số phần = làm tròn(thời lượng / giá trị này), ít nhất 2
    split_keep_original: bool = False                          # giữ file video gốc sau khi chia (mặc định TẮT theo yêu cầu người dùng: gỡ file gốc nhưng giữ hồ sơ link để quét kênh không tải lại, đỡ tốn gấp đôi dung lượng)
    srt_facebook: bool = False
    sub_style: SubStyle | None = None
    genre: str | None = Field(None, pattern=r"^[a-z_]{0,20}$")
    style_note: str | None = Field(None, max_length=300)
    orig_volume: float = Field(0.0, ge=0, le=1)
    duck: bool = True
    vi_keep: bool = True                    # video gốc tiếng Việt: giữ tiếng gốc làm tiếng mặc định
    vi_default: str | None = Field(None, max_length=8)
    src_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")   # ngôn ngữ nói của video gốc (None = tự nhận diện)
    hard_subs: bool = False                 # video gốc đã có phụ đề in trên hình
    hard_sub_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")   # ngôn ngữ của phụ đề đó (None = giống tiếng nói)
    cover: CoverSubs | None = None          # che phụ đề cứng gốc (cần hard_subs và render)
    auto_edit: AutoEdit | None = None       # chỉnh sửa tự động sau khi dựng video (cần render)
    save_product: bool = True               # lưu video thành phẩm cuối (bản đã chỉnh sửa nếu có) vào Kho: ClipNest / Thành phẩm
    dang: DangTrinhDuyet | None = None      # đăng thành phẩm vừa lưu lên kênh/page đã lưu bằng trình duyệt thật (cần save_product)
    thumb_vi: bool = False                  # tạo ảnh bìa tiếng Việt từ ảnh bìa video gốc (thay chữ Trung), đặt làm ảnh bìa khi đăng (cần save_product)
    rewrite_meta: bool = False              # chế độ giữ video gốc: viết lại tên và mô tả (AI) trước khi lưu thành phẩm để đăng (cần save_product); chế độ dịch luôn tự viết lại
    new_cover: bool = False                 # tạo ảnh bìa MỚI (cả chế độ giữ video gốc lẫn dịch/lồng tiếng từ 11/11/2026) (khung hình khác ảnh bìa gốc + tên thành phẩm in lên) cạnh thành phẩm (cần save_product)
    cover_ai: bool = False                  # KHÔNG CÒN DÙNG (04/11/2026: mọi thumbnail mới đều do AI tạo, không tự xử lý): giữ để đọc cấu hình cũ, bị bỏ qua
    cover_style: Literal["nhan_vat"] | None = None   # kiểu ảnh bìa mới: None = AI làm mới ảnh bìa gốc (như cũ); "nhan_vat" = tự cắt 2 đến 3 nhân vật khác nhau từ video, ghép lại rồi nhờ AI hài hoà và vẽ chữ (giữ nguyên mặt và trang phục)

    @field_validator("voices_by")
    @classmethod
    def _bo_gioi_tinh_chua_chon_giong(cls, v):
        """Bỏ giới tính không có giọng (null/rỗng) để chỗ dùng phía sau chỉ gặp dict hợp lệ; không còn giới tính nào thì là None."""
        if v is None:
            return None
        return {g: d for g, d in v.items() if d} or None


class LibraryOcr(BaseModel):
    """Đọc chữ in sẵn trên hình (phụ đề cứng) của một mục Kho bằng DeepSeek."""
    position: Literal["bottom", "middle", "top"] = "bottom"      # dải hình nơi phụ đề hay nằm
    lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")   # ngôn ngữ của chữ trên hình nếu biết


class LibraryTranscript(BaseModel):
    """Lấy lời gốc của một mục Kho (bản đã lưu, phụ đề YouTube, hoặc nhận dạng giọng nói)."""
    src_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")   # ngôn ngữ nói nếu người dùng đã chỉ rõ
    source: Literal["auto", "asr"] = "auto"   # asr: luôn nhận dạng giọng nói, bỏ qua bản đã lưu và phụ đề có sẵn
    hard_subs: bool = False                   # ô "video gốc có phụ đề in trên hình" ở form (video có thông số này trong Kho cũng tính)
    hard_pos: Literal["auto", "bottom", "middle", "top"] | None = None     # chữ nằm ở đâu nếu form đã chọn: auto = tự dò (thông số riêng của video đè lên)
    hard_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")   # ngôn ngữ chữ trên hình nếu form đã chọn


class LibraryNewCover(BaseModel):
    """Nút "Tạo ảnh bìa mới" ở Kho: luôn nhờ Gemini làm mới ảnh bìa gốc rồi in tên lên (không có đường làm tại máy). `ai` chỉ còn để giữ chữ ký cũ, bị bỏ qua."""
    ai: bool = False
    kieu: Literal["nhan_vat"] | None = None    # None = AI làm mới ảnh bìa gốc; "nhan_vat" = ghép nhân vật cắt từ video (xem WorkflowOptions.cover_style)


class LibraryChiaDai(BaseModel):
    """Nút "Chia video dài thành các phần" ở Kho (dung_video/chia_video_dai.py): dài hơn `over_min` phút thì chia đều, mỗi phần khoảng `part_min` phút."""
    over_min: int = Field(110, ge=10, le=3000)
    part_min: int = Field(80, ge=10, le=600)
    keep_original: bool = False


class LibrarySrcLang(BaseModel):
    """Đặt ngôn ngữ nói của video trong Kho (rỗng = quay về mặc định theo nền tảng)."""
    src_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")


class LibraryParams(BaseModel):
    """Thông số mô tả video gốc trong Kho (chỉ các trường gửi lên mới đổi; rỗng/null/false = xoá, về mặc định)."""
    src_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")
    hard_subs: bool | None = None
    hard_sub_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")
    hard_sub_pos: Literal["auto", "bottom", "middle", "top"] | None = None
    # Param xử lý riêng của video: ghi đè tuỳ chọn ở form khi chạy video này (không đặt = theo form)
    gender: Literal["Female", "Male", "auto"] | None = None      # giọng đọc: nữ / nam / nghe giọng người nói để chọn
    genre: str | None = Field(None, pattern=r"^[a-z_]{0,20}$")   # thể loại dịch


class LibraryProcess(BaseModel):
    """Chạy ngay một mục Kho (nút chạy tay ở tab Quy trình): cùng bộ tuỳ chọn và cùng quy tắc với quy trình theo lịch."""
    options: WorkflowOptions
    cues: list[list] | None = None            # lời gốc đã có (ví dụ đã duyệt); không có thì server tự lấy
    cues_lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")
    cues_by: Literal["saved", "subtitles", "asr", "ocr", "meta"] | None = None     # nguồn của `cues` (trả về từ bước lấy lời gốc)
    music: EditSource | None = None           # nhạc nền (file tải lên): lặp cho đủ độ dài, trộn nhỏ phía sau giọng
    music_volume: float = Field(0.25, ge=0, le=1)
    make_zip: bool = True                     # gói mp3 và phụ đề vào một file .zip
    mux_video: bool = False                   # không dựng lại video (render tắt) mà vẫn ghép các bản tiếng vào một mp4


class WorkflowSchedule(BaseModel):
    enabled: bool | None = None
    mode: Literal["interval", "daily", "after_crawl"] | None = None   # after_crawl: ngay sau khi tab Lịch lấy video xong
    every_hours: int | None = Field(None, ge=1, le=168)
    at: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # Khung giờ chạy tự động trong ngày (có thể qua nửa đêm, ví dụ 22:00 đến 06:00); "Chạy ngay" không bị giới hạn
    window_on: bool | None = None
    window_from: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    window_to: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class WorkflowCrawl(BaseModel):
    """Bước lấy video mới từ kênh đã lưu (crawl) chạy ngay trước khi xử lý, mỗi lần quy trình chạy."""
    profiles: list[str] = Field(default_factory=list, max_length=20)   # mã kênh đã lưu (tab Kênh đã lưu)
    limit: int = Field(20, ge=1, le=50)                                  # số video mới nhất của mỗi kênh


class TaoQuyTrinh(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    options: WorkflowOptions
    sources: list[str] = Field(default_factory=list, max_length=100)   # "Nền tảng" hoặc "Nền tảng/Kênh"; rỗng = cả Kho
    limit: int = Field(5, ge=1, le=50)                                  # số video tối đa mỗi lần chạy
    schedule: WorkflowSchedule | None = None
    crawl: WorkflowCrawl | None = None


class CapNhatQuyTrinh(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    options: WorkflowOptions | None = None
    sources: list[str] | None = Field(None, max_length=100)
    limit: int | None = Field(None, ge=1, le=50)
    schedule: WorkflowSchedule | None = None
    crawl: WorkflowCrawl | None = None


class ChayQuyTrinh(BaseModel):
    """Chạy ngay một quy trình theo lịch. Có `item_ids` thì chỉ xử lý đúng các video Kho đã chọn (bỏ qua giới hạn `limit`); rỗng = tự chọn như thường."""
    item_ids: list[str] = Field(default_factory=list, max_length=50)


class YeuCauKiemTra(BaseModel):
    """Một lần chạy kiểm tra ở trang Kiểm tra tính năng."""
    url: str = Field("", max_length=2000)   # link video mẫu do người dùng đặt (chỉ kiểm tra phân tích; server tự kiểm whitelist)
    sau: bool = False                        # kiểm tra sâu: mở cửa sổ trình duyệt thật để thử trang web chat (chậm hơn)


# ---------------------------------------------------------------- tab Nội dung (noi_dung/services/)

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


class ViecTangTao(BaseModel):
    """Tạo một việc lịch trong một tầng (xem he_thong/services/lich_tang.py)."""
    loai: str = Field(min_length=1, max_length=40)
    ten: str = Field(min_length=1, max_length=80)
    bat: bool = False                         # mặc định TẮT: việc mới phải được bật có chủ đích
    che_do: Literal["khoang", "hang_ngay"] = "khoang"
    moi_gio: float = Field(6, ge=0.05, le=720)
    luc: str = Field("08:00", max_length=5)
    tham_so: dict = Field(default_factory=dict)


class ViecTangSua(BaseModel):
    ten: str | None = Field(None, min_length=1, max_length=80)
    bat: bool | None = None
    che_do: Literal["khoang", "hang_ngay"] | None = None
    moi_gio: float | None = Field(None, ge=0.05, le=720)
    luc: str | None = Field(None, max_length=5)
    tham_so: dict | None = None


class DangThanhPhamTay(BaseModel):
    """Trang Reels: đăng các thành phẩm đã chọn lên các nơi đã chọn (mỗi nền tảng một nơi)."""
    ma_muc: list[str] = Field(min_length=1, max_length=50)
    dich_ids: list[str] = Field(min_length=1, max_length=4)
    nhan_ai: bool = False
    chay_thu: bool = False                    # chạy tới nút đăng cuối rồi dừng: không đăng, không đánh dấu Hoàn thành


class DuyetStudioTay(BaseModel):
    """Duyệt thủ công một thành phẩm vào hàng chờ Studio (bỏ qua lý do về bước xử lý, ghi dấu và ghi chú)."""
    bat: bool
    ghi_chu: str = Field("", max_length=200)
