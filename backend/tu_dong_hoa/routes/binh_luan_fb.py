"""/api/binh-luan-fb: bình luận link YouTube vào bài Facebook (Page) của bản rút gọn; xem tu_dong_hoa/services/binh_luan_fb.py."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.tu_dong_hoa.services import binh_luan_fb


bo_dinh_tuyen = APIRouter()


class YeuCauChayThu(BaseModel):
    dich_id: str = Field(..., pattern=r"^[0-9a-f]{12}$")        # mã nơi đăng Page Facebook đã lưu
    ma_bai: str = Field(..., pattern=r"^\d{6,25}$")             # mã bài trong bảng "Đã đăng" của Business Suite
    link: str = Field(..., max_length=200)                      # link YouTube để thử (chỉ gõ vào ô, KHÔNG đăng)


class YeuCauDatLai(BaseModel):
    da_len: bool                                                # đã xem trên Facebook: bình luận đã có (True) hay chưa (False, cho thử lại)


@bo_dinh_tuyen.get("/api/binh-luan-fb")
async def lay_binh_luan_fb():
    return await run_in_threadpool(binh_luan_fb.trang_thai)


@bo_dinh_tuyen.post("/api/binh-luan-fb/chay")
async def chay_binh_luan_fb():
    """Quét ngay (luồng nền): bình luận các bản rút gọn đã tới hạn."""
    return await run_in_threadpool(binh_luan_fb.chay_nen)


@bo_dinh_tuyen.post("/api/binh-luan-fb/chay-thu")
async def chay_thu_binh_luan_fb(yeu_cau: YeuCauChayThu):
    """Chạy thử trên một bài có sẵn: chuyển sang tư cách Page, gõ bình luận, KHÔNG bấm Đăng, xoá chữ, chuyển về (mất khoảng 1 phút)."""
    return await run_in_threadpool(binh_luan_fb.chay_thu, yeu_cau.dich_id, yeu_cau.ma_bai, yeu_cau.link)


@bo_dinh_tuyen.post("/api/binh-luan-fb/{ma}/dat-lai")
async def dat_lai_binh_luan_fb(ma: str, yeu_cau: YeuCauDatLai):
    return await run_in_threadpool(binh_luan_fb.dat_lai, ma[:40], yeu_cau.da_len)


class YeuCauChuyenVe(BaseModel):
    dich_id: str | None = Field(None, pattern=r"^[0-9a-f]{12}$")   # tuỳ chọn: mở bài này của Page (khi lần lệch chưa ghi bài)
    ma_bai: str | None = Field(None, pattern=r"^\d{6,25}$")


@bo_dinh_tuyen.post("/api/binh-luan-fb/tu-cach/chuyen-ve")
async def chuyen_ve_tu_cach(yeu_cau: YeuCauChuyenVe | None = None):
    """Tự đưa phiên Facebook về tài khoản cá nhân sau một lần chuyển về hỏng (mở lại bài của lần đó, chuyển tư cách, đọc lại)."""
    url = None
    if yeu_cau and yeu_cau.dich_id and yeu_cau.ma_bai:
        from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
        dich = next((d for d in dang.danh_sach_dich() if d.get("id") == yeu_cau.dich_id), None)
        asset = binh_luan_fb.asset_cua(dich or {})
        url = f"https://www.facebook.com/{asset}_{yeu_cau.ma_bai}" if asset else None
    return await run_in_threadpool(binh_luan_fb.sua_tu_cach, url)


@bo_dinh_tuyen.post("/api/binh-luan-fb/tu-cach/da-sua")
async def da_sua_tu_cach():
    """Người dùng đã tự chuyển phiên Facebook về tài khoản cá nhân: bỏ chặn bộ đăng tài khoản cá nhân."""
    await run_in_threadpool(binh_luan_fb.bo_lech_tu_cach)
    return {"ok": True}
