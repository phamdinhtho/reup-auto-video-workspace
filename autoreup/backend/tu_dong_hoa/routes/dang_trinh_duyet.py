"""/api/dang: đăng thành phẩm lên YouTube / Facebook bằng trình duyệt thật (xem tu_dong_hoa/services/dang_trinh_duyet.py)"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.tu_dong_hoa.models.dang_bai import CaiDatNoiDang, DangNoiDang, YeuCauDaDang, YeuCauDang, YeuCauKiemBaiDang
from backend.tang.services import san_sang
from backend.tu_dong_hoa.services import dang_trinh_duyet as dich_vu_dang
from backend.tu_dong_hoa.services import kiem_bai_dang


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/dang")
async def lay_trang_thai_dang():
    return await run_in_threadpool(dich_vu_dang.trang_thai)


@bo_dinh_tuyen.get("/api/kiem-bai-dang")
async def lay_kiem_bai_dang():
    """Kết quả kiểm bài đã đăng THẬT trên nền tảng (lần gần nhất) của các thành phẩm, và lần kiểm bấm tay có đang chạy không."""
    return await run_in_threadpool(kiem_bai_dang.trang_thai)


@bo_dinh_tuyen.post("/api/kiem-bai-dang")
async def chay_kiem_bai_dang(yeu_cau: YeuCauKiemBaiDang | None = None):
    """Kiểm ngay (luồng nền) thành phẩm của video Hoàn thành trên YouTube / TikTok / Facebook: mọi video, hoặc chỉ các video ở `item_ids`. Chỉ XEM danh
    sách bài, không đăng hay dọn gì."""
    return await run_in_threadpool(kiem_bai_dang.chay_nen, yeu_cau.item_ids if yeu_cau else None)


@bo_dinh_tuyen.post("/api/dang/dich")
async def them_noi_dang(yeu_cau: DangNoiDang):
    muc = await run_in_threadpool(dich_vu_dang.them_dich, yeu_cau.nen_tang, yeu_cau.ten, yeu_cau.url, yeu_cau.loai)
    return {"dich": muc}


@bo_dinh_tuyen.put("/api/dang/dich/{dich_id}")
async def sua_noi_dang(dich_id: str, yeu_cau: CaiDatNoiDang):
    """Cài đặt riêng của nơi đăng (YouTube: video dành cho trẻ em)."""
    return {"dich": await run_in_threadpool(dich_vu_dang.sua_cai_dat_dich, dich_id, yeu_cau.model_dump())}


@bo_dinh_tuyen.delete("/api/dang/dich/{dich_id}")
async def xoa_noi_dang(dich_id: str):
    await run_in_threadpool(dich_vu_dang.xoa_dich, dich_id)
    return {"ok": True}


@bo_dinh_tuyen.post("/api/dang/dang-nhap/{nen_tang}")
async def bat_dau_dang_nhap(nen_tang: str):
    return await run_in_threadpool(dich_vu_dang.dang_nhap_bat_dau, nen_tang)


@bo_dinh_tuyen.post("/api/dang/dang-nhap/{nen_tang}/huy")
async def huy_dang_nhap(nen_tang: str):
    return await run_in_threadpool(dich_vu_dang.dang_nhap_huy, nen_tang)


@bo_dinh_tuyen.post("/api/dang/viec/{viec_id}/dung")
async def dung_viec_dang(viec_id: str):
    """Xử lý tay khi việc đăng bị kẹt: đang chạy thì đóng trình duyệt của nó (hàng đợi chạy tiếp), còn chờ tới lượt thì gỡ khỏi hàng."""
    return {"viec": await run_in_threadpool(dich_vu_dang.dung_viec, viec_id)}


@bo_dinh_tuyen.post("/api/library/{ma_muc}/dang")
async def dang_thanh_pham(ma_muc: str, yeu_cau: YeuCauDang):
    if not yeu_cau.chay_thu:
        await run_in_threadpool(san_sang.yeu_cau, ma_muc)          # cổng vào hàng chờ Studio: chỉ video đã xử lý ĐỦ các bước (chạy thử không đăng nên không chặn)
    # nút bấm tay: xếp hàng rồi trả ngay. Đặt ảnh bìa riêng của thành phẩm khi nó có (đăng lại bằng tay cũng phải có thumbnail như đăng theo quy trình),
    # hoặc nguyên ảnh bìa gốc của video gốc khi người dùng chọn (`anh_bia_goc`, đè ảnh bìa riêng)
    viec = await run_in_threadpool(dich_vu_dang.xep_hang, ma_muc, yeu_cau.dich, yeu_cau.force, None, yeu_cau.chay_thu, yeu_cau.nhan_ai,
                                   yeu_cau.anh_bia and dich_vu_dang.co_anh_bia(ma_muc), anh_bia_goc=yeu_cau.anh_bia_goc, yt_hien_thi=yeu_cau.yt_hien_thi)
    return {"viec": viec}


@bo_dinh_tuyen.post("/api/library/{ma_muc}/dang/da-dang")
async def danh_dau_da_dang(ma_muc: str, yeu_cau: YeuCauDaDang):
    """Sửa dấu khi bộ đăng báo lỗi nhưng video thực ra đã lên: đánh dấu đã đăng (không mở trình duyệt, không đăng gì)."""
    return await run_in_threadpool(dich_vu_dang.danh_dau_da_dang, ma_muc, yeu_cau.nen_tang, yeu_cau.link)


@bo_dinh_tuyen.post("/api/dang/dich/{dich_id}/thong-tin")
async def lay_thong_tin_noi_dang(dich_id: str):
    """Mở trình duyệt đã đăng nhập, đọc tên kênh/page và chụp logo (mất vài giây)."""
    try:
        muc = await run_in_threadpool(dich_vu_dang.lay_thong_tin, dich_id)
    except dich_vu_dang.DangLoi as e:
        raise HTTPException(502, str(e))
    return {"dich": muc}


@bo_dinh_tuyen.get("/api/dang/kenh-bai")
async def kenh_cua_bai(link: str = ""):
    """Kênh thật của một bài YouTube đã đăng (hỏi oEmbed của YouTube), cho bài đăng trước khi AutoReup ghi nơi đăng."""
    return await run_in_threadpool(dich_vu_dang.kenh_cua_bai_youtube, link[:300])


@bo_dinh_tuyen.get("/api/dang/anh/{dich_id}")
async def anh_noi_dang(dich_id: str):
    duong_dan = dich_vu_dang.duong_dan_anh(dich_id)
    if duong_dan is None:
        raise HTTPException(404, "Chưa có logo.")
    return FileResponse(duong_dan, media_type="image/png", headers={"Cache-Control": "no-cache"})
