"""Module tương thích ngược, chuyển tiếp sang backend.services.nen_tang."""

from backend.services.nen_tang import (  # noqa: F401
    THU_MUC_COOKIE,
    THU_MUC_COOKIE_TAM,
    tuy_chon_cookie,
    tuy_chon_js_runtime,
    tuy_chon_ytdlp,
    nhan_dien_nen_tang,
    COOKIES_DIR,
    COOKIES_TMP_DIR,
    cookie_opts,
    js_runtime_opts,
    ytdlp_opts,
    detect_platform,
)
