"""/api/cookies: nhập/xoá cookie của từng nền tảng (xem tai_ve/services/cookie_nen_tang.py). Không bao giờ trả giá trị cookie."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.tai_ve.models.yeu_cau import CookieImport
from backend.tai_ve.services import cookie_nen_tang as dich_vu_cookie
from backend.tai_ve.services import dang_nhap_nen_tang


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/cookies")
async def lay_trang_thai_cookie():
    return dich_vu_cookie.trang_thai()


@bo_dinh_tuyen.post("/api/cookies")
async def nhap_cookie(yeu_cau: CookieImport):
    return dich_vu_cookie.nhap_cookie(yeu_cau.text)


@bo_dinh_tuyen.get("/api/cookies/login")
async def lay_trang_thai_dang_nhap():
    """Trạng thái cửa sổ đăng nhập riêng (idle | waiting | done | failed) kèm nền tảng đang đăng nhập và danh sách nền
    tảng hỗ trợ. Chỉ chữ và số lượng cookie, không có giá trị cookie."""
    return {**dang_nhap_nen_tang.status(), "supported": dang_nhap_nen_tang.supported()}


@bo_dinh_tuyen.post("/api/cookies/login/{ten_nen_tang}")
async def bat_dau_dang_nhap(ten_nen_tang: str):
    """Mở cửa sổ trình duyệt riêng để đăng nhập nền tảng; cookie được lấy và lưu tự động."""
    return {**dang_nhap_nen_tang.start(ten_nen_tang), "supported": dang_nhap_nen_tang.supported()}


@bo_dinh_tuyen.post("/api/cookies/refresh/{ten_nen_tang}")
async def lam_moi_cookie(ten_nen_tang: str):
    """Làm mới êm cookie của nền tảng đã đăng nhập bằng cửa sổ riêng (mất cỡ 10 giây)."""
    return await run_in_threadpool(dang_nhap_nen_tang.refresh, ten_nen_tang)


@bo_dinh_tuyen.delete("/api/cookies/login")
async def huy_dang_nhap():
    return {**dang_nhap_nen_tang.cancel(), "supported": dang_nhap_nen_tang.supported()}


@bo_dinh_tuyen.delete("/api/cookies/{ten_nen_tang}")
async def xoa_cookie(ten_nen_tang: str):
    return dich_vu_cookie.xoa_cookie_nen_tang(ten_nen_tang)
