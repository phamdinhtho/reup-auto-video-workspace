"""POST /api/analyze, POST /api/quality"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.tai_ve.models.yeu_cau import AnalyzeRequest
from backend.tai_ve.services.phan_tich_video import phan_tich_hoac_bao_loi as phan_tich_hoac_bao_loi
from backend.tai_ve.services.ma_tai import dang_ky_ma_tai


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.post("/api/analyze")
async def phan_tich_video(yeu_cau: AnalyzeRequest):
    _, du_lieu = await run_in_threadpool(phan_tich_hoac_bao_loi, yeu_cau.url)
    thong_tin_tai = du_lieu.pop("_dl", {})   # header/cookie phía server, không trả về trình duyệt
    duoi_tep = du_lieu.get("ext") or "mp4"
    cac_luong_thay_the = du_lieu.pop("direct_alternates", None) or []   # chỉ dùng phía server, không trả về trình duyệt
    du_lieu["proxy_url"] = dang_ky_ma_tai(du_lieu["direct_url"], duoi_tep, thong_tin_tai.get(du_lieu["direct_url"]),
                                           [(luong["url"], thong_tin_tai.get(luong["url"])) for luong in cac_luong_thay_the])
    if du_lieu["split"]:
        cac_luong_du_phong = du_lieu["split"].pop("alternates", None) or {}   # chỉ dùng phía server, không trả về trình duyệt
        for loai_luong in ("video", "audio"):
            luong = du_lieu["split"][loai_luong]
            cac_luong_thay_the = [(muc["url"], thong_tin_tai.get(muc["url"])) for muc in cac_luong_du_phong.get(loai_luong) or []]
            luong["proxy_url"] = dang_ky_ma_tai(luong["url"], luong["ext"], thong_tin_tai.get(luong["url"]), cac_luong_thay_the)
    for luong_tieng in du_lieu["audio_tracks"]:
        luong_tieng["proxy_url"] = dang_ky_ma_tai(luong_tieng["url"], luong_tieng["ext"], thong_tin_tai.get(luong_tieng["url"]))
    return du_lieu


KHOA_CHAT_LUONG = ("max_height", "download_height", "max_fps", "download_fps", "fps_limit", "fps_over", "capped")


@bo_dinh_tuyen.post("/api/quality")
async def kiem_tra_chat_luong(yeu_cau: AnalyzeRequest):
    """Độ phân giải và fps của video, không đăng ký mã tải (nút "Kiểm tra chất lượng" ở Khám phá và Kênh đã lưu)."""
    _, du_lieu = await run_in_threadpool(phan_tich_hoac_bao_loi, yeu_cau.url)
    return {khoa: du_lieu.get(khoa) for khoa in KHOA_CHAT_LUONG}
