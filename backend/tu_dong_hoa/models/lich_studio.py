"""Mô hình lịch lấy video theo kênh và cấu hình / gửi sang Studio."""

from typing import Literal

from pydantic import BaseModel, Field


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


class CapNhatCauHinhStudio(BaseModel):
    url: str | None = Field(None, max_length=200)      # địa chỉ Studio; chỉ nhận máy này (127.0.0.1 / localhost)
    page: str | None = Field(None, pattern=r"^([a-z0-9-]{2,40})?$")
    targets: list[Literal["facebook", "youtube"]] | None = Field(None, max_length=2)


class YeuCauGuiStudio(BaseModel):
    page: str | None = Field(None, pattern=r"^[a-z0-9-]{2,40}$")
    targets: list[Literal["facebook", "youtube"]] | None = Field(None, min_length=1, max_length=2)
    force: bool = False                                 # gửi lại dù đã có dấu đã gửi
