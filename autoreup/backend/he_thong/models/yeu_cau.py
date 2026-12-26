"""Mô hình yêu cầu của nhóm hệ thống: sao lưu, Firebase, kiểm tra tính năng."""

from pydantic import BaseModel, Field


class YeuCauKhoiPhucSaoLuu(BaseModel):
    bundle: dict                           # nội dung file sao lưu; service sao lưu kiểm tra từng phần


class YeuCauKhoiPhucFirebase(BaseModel):
    file: str = Field(pattern=r"^firebase-\d{8}(-\d{6})?\.json$")   # tên bản sao lưu trong data/backup/ (service kiểm lại và không nhận đường dẫn)


class YeuCauKiemTra(BaseModel):
    """Một lần chạy kiểm tra ở trang Kiểm tra tính năng."""
    url: str = Field("", max_length=2000)   # link video mẫu do người dùng đặt (chỉ kiểm tra phân tích; server tự kiểm whitelist)
    sau: bool = False                        # kiểm tra sâu: mở cửa sổ trình duyệt thật để thử trang web chat (chậm hơn)


class YeuCauBatTatThongBao(BaseModel):
    """Bật / tắt thông báo của Windows khi "Cần chú ý" có mục mới."""
    bat: bool


class YeuCauBanTin(BaseModel):
    """Cài đặt bản tin buổi sáng: bật / tắt, giờ tạo (HH:MM)."""
    bat: bool | None = None
    gio: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class YeuCauTrinhDuyet(BaseModel):
    """Công tắc của trình duyệt dùng chung: mở cửa sổ thu nhỏ ở taskbar."""
    minimized: bool
