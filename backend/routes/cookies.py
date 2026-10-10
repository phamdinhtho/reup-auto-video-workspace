"""/api/cookies: nhập/xoá cookie của từng nền tảng (xem services/cookies.py). Không bao giờ trả giá trị cookie."""

from fastapi import APIRouter

from backend.schemas import CookieImport
from backend.services import cookies as ck


router = APIRouter()


@router.get("/api/cookies")
async def api_cookies_status():
    return ck.status()


@router.post("/api/cookies")
async def api_cookies_import(req: CookieImport):
    return ck.import_cookies(req.text)


@router.delete("/api/cookies/{platform}")
async def api_cookies_delete(platform: str):
    return ck.delete_platform(platform)
