"""/api/cookies: nhập/xoá cookie của từng nền tảng (xem services/cookies.py). Không bao giờ trả giá trị cookie."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas import CookieImport
from backend.services import cookies as ck
from backend.services import platform_login


router = APIRouter()


@router.get("/api/cookies")
async def api_cookies_status():
    return ck.status()


@router.post("/api/cookies")
async def api_cookies_import(req: CookieImport):
    return ck.import_cookies(req.text)


@router.get("/api/cookies/login")
async def api_login_status():
    """Trạng thái cửa sổ đăng nhập riêng (idle | waiting | done | failed) kèm nền tảng đang đăng nhập và danh sách nền
    tảng hỗ trợ. Chỉ chữ và số lượng cookie, không có giá trị cookie."""
    return {**platform_login.status(), "supported": platform_login.supported()}


@router.post("/api/cookies/login/{platform}")
async def api_login_start(platform: str):
    """Mở cửa sổ trình duyệt riêng để đăng nhập `platform`; cookie được lấy và lưu tự động khi đăng nhập xong."""
    return {**platform_login.start(platform), "supported": platform_login.supported()}


@router.post("/api/cookies/refresh/{platform}")
async def api_login_refresh(platform: str):
    """Làm mới êm cookie của nền tảng đã đăng nhập bằng cửa sổ riêng (mất cỡ 10 giây)."""
    return await run_in_threadpool(platform_login.refresh, platform)


@router.delete("/api/cookies/login")
async def api_login_cancel():
    return {**platform_login.cancel(), "supported": platform_login.supported()}


@router.delete("/api/cookies/{platform}")
async def api_cookies_delete(platform: str):
    return ck.delete_platform(platform)
