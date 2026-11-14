"""Mô hình yêu cầu tải về: phân tích link, cookie, cấu hình snapwc."""

from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    url: str


class CookieImport(BaseModel):
    text: str    # nội dung cookies.txt; độ dài kiểm ở service (lỗi validate của pydantic sẽ lặp lại nội dung cookie)


class CapNhatCauHinhSnapwc(BaseModel):
    enabled: bool
