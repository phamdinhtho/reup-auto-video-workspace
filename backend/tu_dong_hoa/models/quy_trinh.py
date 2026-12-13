"""Mô hình quy trình theo lịch: tuỳ chọn xử lý, lịch chạy, tạo / sửa / chạy quy trình."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.dung_video.models.chinh_sua import SubStyle
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, CoverSubs
from backend.giong_noi.models.long_tieng import TenVietsub
from backend.tu_dong_hoa.models.dang_bai import DangTrinhDuyet


MAU_BINH_LUAN_FB = "Xem full ở YouTube nè các đồng đạo: {link}"   # mẫu bình luận mặc định (người dùng đưa ví dụ, 28/11/2026)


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
    # `thumb_vi`, `new_cover`, `cover_style` (ảnh bìa) đã GỠ 11/12/2026: ảnh bìa là lựa chọn của việc «Đăng thành phẩm» ở tầng Studio (`tham_so.anh_bia`), việc
    # «Chuẩn bị ảnh bìa» tạo ảnh trước giờ đăng (`anh_bia_dang`). Quy trình cũ còn các khoá này trong cấu hình: pydantic bỏ qua (chỉ lần chuyển một lần đọc, `chuyen_anh_bia_studio`)
    rewrite_meta: bool = False              # chế độ giữ video gốc: viết lại tên và mô tả (AI) trước khi lưu thành phẩm để đăng (cần save_product); chế độ dịch luôn tự viết lại
    ten_phim: bool = False                  # tên phim riêng (13/12/2026): tên thành "<Tên Phim> | <tình tiết ngắn> (Phần 1/3)" thay cho một câu tình tiết dài (dich._loi_nhac_ten_phim). Chỉ có tác dụng khi quy trình viết lại tên (chế độ dịch: luôn; giữ video gốc: cần `rewrite_meta`); video gốc tiếng Việt ở chế độ dịch cũng được viết lại tên. Như `hashtags`, KHÔNG vào chữ ký công đoạn: bật/tắt không làm lại video đã xử lý, chỉ áp dụng cho video xử lý sau đó
    hashtags: bool = True                   # gắn hashtag AI gợi ý vào thành phẩm để đăng. Tắt (người dùng 21/11/2026: "chuyển hashtag thành optional trong quy trình") thì không gọi AI gợi ý bù hashtag, thành phẩm đăng không kèm hashtag. KHÔNG vào chữ ký công đoạn: bật/tắt không làm viết lại tên hay dựng lại thành phẩm, chỉ áp dụng cho thành phẩm lưu sau đó
    cover_ai: bool = False                  # KHÔNG CÒN DÙNG (04/11/2026: mọi thumbnail mới đều do AI tạo, không tự xử lý): giữ để đọc cấu hình cũ, bị bỏ qua
    shorts: bool = False                    # cắt thêm MỘT bản Shorts dọc 9:16 (đoạn ồn nhất, `shorts_giay` giây) từ thành phẩm dài để đăng riêng lên YouTube, gắn "Video liên quan" về bản dài (cần save_product; 28/11/2026, dung_video/services/cat_shorts.py)
    shorts_giay: int = Field(50, ge=15, le=60)
    # Facebook chỉ đăng BẢN RÚT GỌN (28/11/2026, người dùng chọn cho Thơ Phạm Review): `fb_ngan_phut` phút đầu, cắt ở chỗ lặng gần mốc; video dài khi đó chỉ lên
    # YouTube (cần save_product).
    # Bình luận link YouTube dưới bài Facebook (Page) là công tắc RIÊNG `fb_binh_luan_bat` (29/11/2026, người dùng: "Bình luận link youtube tách ra thành chức
    # năng riêng", chọn áp dụng cho MỌI bài Facebook): bản rút gọn → link video dài, video đầy đủ → link YouTube của chính nó; mẫu `fb_binh_luan` (xoay vòng),
    # chờ `fb_binh_luan_cho` phút sau khi bài lên. None = quy trình cũ chưa đặt: theo `fb_ngan` như trước khi tách (`binh_luan_fb.binh_luan_bat`).
    fb_ngan: bool = False
    fb_ngan_phut: int = Field(15, ge=1, le=120)
    fb_binh_luan_bat: bool | None = None
    fb_binh_luan: list[str] = Field(default_factory=lambda: [MAU_BINH_LUAN_FB], max_length=5)
    fb_binh_luan_cho: int = Field(15, ge=5, le=180)

    @field_validator("fb_binh_luan")
    @classmethod
    def _mau_binh_luan(cls, v):
        """Mỗi mẫu bình luận phải có `{link}` (chỗ đặt link YouTube), tối đa 300 ký tự; bỏ dòng trống. Không còn mẫu nào thì dùng mẫu mặc định."""
        ds = [" ".join(str(x).split()) for x in v or [] if str(x).strip()]
        for x in ds:
            if "{link}" not in x:
                raise ValueError("Mỗi mẫu bình luận phải có {link} (chỗ đặt link YouTube)")
            if len(x) > 300:
                raise ValueError("Mỗi mẫu bình luận tối đa 300 ký tự")
        return ds or [MAU_BINH_LUAN_FB]

    @field_validator("voices_by")
    @classmethod
    def _bo_gioi_tinh_chua_chon_giong(cls, v):
        """Bỏ giới tính không có giọng (null/rỗng) để chỗ dùng phía sau chỉ gặp dict hợp lệ; không còn giới tính nào thì là None."""
        if v is None:
            return None
        return {g: d for g, d in v.items() if d} or None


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


class XepThuTuVideo(BaseModel):
    """Thứ tự xử lý video chờ của một quy trình (mã video Kho, đứng đầu chạy trước); rỗng = về thứ tự mặc định. Máy chủ chỉ giữ mã đang chờ của quy trình."""
    ids: list[str] = Field(default_factory=list, max_length=300)

    @field_validator("ids")
    @classmethod
    def _ma_hop_le(cls, v):
        if any(not re.fullmatch(r"[0-9a-f]{12}", x) for x in v):
            raise ValueError("Mã video không hợp lệ")
        return v
