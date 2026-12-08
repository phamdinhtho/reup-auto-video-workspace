"""Mô hình yêu cầu của AI dịch và các AI web chat."""

from pydantic import BaseModel, Field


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


class CapNhatClaudeCode(BaseModel):
    # Claude qua Claude Code CLI (ai/services/claude_code.py): mục nào bỏ trống thì giữ nguyên
    enabled: bool | None = None
    model: str | None = Field(None, pattern=r"^[a-z]{3,12}$")          # sonnet | opus | haiku (kiểm danh sách ở service; Fable bị chặn)
    nguong: int | None = Field(None, ge=10, le=100)                     # % hạn mức (5 giờ / tuần) đã dùng thì tự nghỉ tới giờ reset
    kiem_anh_bia: bool | None = None                                    # Claude xem ảnh bìa AI vừa tạo, chưa đạt thì nhờ AI vẽ lại (ai/services/kiem_anh_bia.py)


class NhapCookieGrok(BaseModel):
    # Nội dung cookie đăng nhập grok.com (JSON hoặc Netscape). CỐ Ý KHÔNG đặt `max_length`/ràng buộc nào: khi vi phạm, pydantic đưa nguyên giá trị đã nhập vào thông báo lỗi 422
    # (lộ cookie ra response và log). Kiểm tra độ dài làm trong `grok_web.parse_cookies` với thông báo không chứa nội dung.
    text: str


class BatTatDichBangKhoa(BaseModel):
    enabled: bool                 # bật/tắt dịch bằng API key đang dùng (key vẫn được giữ)


class YeuCauXemTruocModelAI(BaseModel):
    provider: str
    api_key: str | None = None    # rỗng + key_id = dùng key đã lưu (hộp Sửa)
    base: str | None = None
    key_id: str | None = Field(None, pattern=r"^[A-Za-z0-9]{1,16}$")
