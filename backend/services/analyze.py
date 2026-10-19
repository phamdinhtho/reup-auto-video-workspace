"""Module tương thích ngược, chuyển tiếp sang backend.services.phan_tich_video."""

from backend.services.phan_tich_video import (  # noqa: F401
    MO_TA_TOI_DA,
    SO_LUONG_THAY_THE,
    phan_tich_video,
    phan_tich_hoac_bao_loi,
    DESCRIPTION_MAX,
    SPLIT_ALTERNATES,
    analyze_video,
    analyze_or_raise,
)
