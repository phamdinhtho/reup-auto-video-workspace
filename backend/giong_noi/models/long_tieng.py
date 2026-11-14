"""Mô hình yêu cầu lồng tiếng, nhận dạng giọng nói và tải mô hình nhận dạng."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from backend.dung_video.models.chinh_sua import EditSource, SubStyle
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, CoverSubs


class ModelReq(BaseModel):
    name: Literal["tiny", "base", "small"] = "small"


class SttJob(BaseModel):
    video: EditSource | None = None
    audio: EditSource | None = None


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
