"""Mô hình đăng bằng trình duyệt và quy trình reup bài đăng."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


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


class CaiDatNoiDang(BaseModel):
    """Cài đặt riêng của một nơi đăng đã lưu; chỉ trường gửi lên (khác None) mới đổi."""
    tre_em: bool | None = None                       # chỉ YouTube: video của kênh này "dành cho trẻ em" (YouTube và luật COPPA bắt buộc khai đúng)


class YeuCauDang(BaseModel):
    dich: list[str] = Field(min_length=1, max_length=4)
    force: bool = False                                 # đăng lại dù đã có dấu đã đăng
    chay_thu: bool = False                              # làm mọi bước tới nút đăng cuối rồi dừng, không đăng
    nhan_ai: bool = False                               # khai báo nội dung do AI tạo (xem DangTrinhDuyet.nhan_ai)
    anh_bia: bool = True                                # đặt ảnh bìa riêng của thành phẩm nếu có (YouTube, TikTok, Facebook Page); không có ảnh thì bỏ qua
    anh_bia_goc: bool = False                           # đặt nguyên ảnh bìa gốc của video gốc thay ảnh bìa riêng (đè `anh_bia`)
    yt_hien_thi: Literal["cong_khai", "rieng_tu"] | None = None      # chế độ hiển thị trên YouTube; không gửi = như lần trước của video, chưa có thì công khai

    @field_validator("dich")
    @classmethod
    def _ma_hop_le(cls, v):
        if any(not re.fullmatch(r"[0-9a-f]{12}", x) for x in v):
            raise ValueError("Mã nơi đăng không hợp lệ")
        return list(dict.fromkeys(v))


class YeuCauKiemBaiDang(BaseModel):
    """Kiểm bài đã đăng trên nền tảng. Không có `item_ids`: mọi video Hoàn thành; có thì chỉ các video đó (nút riêng ở từng thẻ của Kho)."""
    item_ids: list[str] | None = Field(None, min_length=1, max_length=500)     # mã video GỐC


class YeuCauDaDang(BaseModel):
    nen_tang: Literal["youtube", "facebook", "tiktok"]
    link: str = Field("", max_length=300)
