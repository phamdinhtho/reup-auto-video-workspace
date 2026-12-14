"""Mô hình yêu cầu của Kho video và kênh đã lưu."""

from typing import Literal

from pydantic import BaseModel, Field

from backend.dung_video.models.chinh_sua import EditRegion, EditSource
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions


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
    workflow_id: str | None = Field(None, max_length=64)      # gán video lưu mới vào quy trình này (hộp "Thêm bằng link", 29/11/2026)


class LibraryCrawl(BaseModel):
    profile_id: str = Field(max_length=64)
    limit: int = Field(20, ge=1, le=200)
    offset: int = Field(0, ge=0, le=5000)   # bắt đầu từ video thứ offset+1 ("Lấy thêm" video cũ hơn)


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


class LibraryCleanup(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)
    unposted: bool = False                 # gồm cả video đã có thành phẩm nhưng chưa đăng


class LibraryExclude(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)       # mã video GỐC cần loại bỏ (hoặc khôi phục)


class LibraryWorkflow(BaseModel):
    workflow_id: str = Field(min_length=1, max_length=64)           # quy trình theo lịch sẽ nhận video
    force: bool = False                                             # video đã có quy trình: false thì máy chủ chỉ cảnh báo (409), true mới chuyển


class LibraryXoaFile(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)       # mã video GỐC cần xoá file, giữ link (tab Link đã lưu)


class LibraryXoaFileSot(BaseModel):
    tep: list[str] = Field(min_length=1, max_length=500)            # đường dẫn tương đối do GET /api/library/file-sot trả; server dò lại trước khi xoá


class LibraryCleanupCompleted(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=500)       # mã video GỐC đã Hoàn thành


class LibraryEstimate(BaseModel):
    item_ids: list[str] = Field(max_length=500)
    langs: int = Field(1, ge=1, le=16)


class ProfileCreate(BaseModel):
    url: str
    name: str | None = None
    avatar: str | None = None


class ChuoiPhanDoiTen(BaseModel):
    ten: str = Field(min_length=1, max_length=100)


class LibraryTieuDe(BaseModel):
    title: str = Field(min_length=1, max_length=300)      # kiểm độ dài thật (sau khi gộp khoảng trắng, tối đa 100) ở `kho.doi_tieu_de`


class LibraryTrackRegions(BaseModel):
    regions: list[EditRegion] = Field(default_factory=list, max_length=6)       # chỉ nhận vùng đã theo dõi vật thể (mỗi vùng có `track`)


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
    # Chữ duy nhất in lên ảnh (như ảnh do quy trình tạo với tên đã viết lại); không có thì AI viết lại chữ sẵn có trên ảnh. Giao diện chưa gửi (06/12/2026: thêm để thử lời nhờ kiểu có tiêu đề trên video thật).
    tieu_de: str | None = Field(None, max_length=200)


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


class LibraryCues(BaseModel):
    """Ghi lời gốc của một mục Kho từ bên ngoài (ví dụ câu trả lời Meta AI người dùng dán lại rồi đã chỉnh giờ): mỗi dòng [bắt đầu, độ dài, chữ]."""
    lang: str | None = Field(None, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")
    cues: list[list] = Field(..., min_length=1)
    by: str = Field("tay", pattern=r"^[a-z][a-z0-9_:]{0,23}$")       # nguồn ghi vào file (meta, ocr, asr...); "tay" = nhập tay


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
