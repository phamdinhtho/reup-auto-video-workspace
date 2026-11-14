"""GET /api/download (tải qua server, chỉ chạy máy cá nhân)"""

import re
import time
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request as YeuCauHTTP
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from backend.tai_ve.services import ma_tai as dich_vu_tai


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/download")
async def tai_qua_may_chu(yeu_cau: YeuCauHTTP, ma_tai: str = Query(..., alias="t", max_length=64), ten_file: str = Query("", alias="name", max_length=200)):
    with dich_vu_tai._khoa_ma_tai:
        muc_tai = dich_vu_tai._cac_ma_tai.get(ma_tai)
    if not dich_vu_tai.TAI_QUA_MAY_CHU or not muc_tai or time.time() - muc_tai[2] > dich_vu_tai.THOI_HAN_MA_TAI:
        raise HTTPException(404, "Link tải đã hết hạn, hãy bấm Lấy thông tin lại.")
    url_goc, duoi_tep, _, headers_bo_sung = muc_tai
    ten_goc = re.sub(r"[^A-Za-z0-9._-]+", "_", ten_file).strip("._") or "video"
    ten_goc = re.sub(r"\.(mp4|m4a|webm|mp3|mkv)$", "", ten_goc, flags=re.I)[:150]
    ten_tep = f"{ten_goc}.{re.sub(r'[^a-z0-9]', '', duoi_tep.lower()) or 'mp4'}"

    pham_vi = yeu_cau.headers.get("range", "")
    if not re.fullmatch(r"bytes=\d*-\d*", pham_vi):       # chỉ nhận dạng đơn giản (tua khi xem trước)
        pham_vi = ""
    # Luồng chính trước; CDN có lúc cắt hẳn một luồng (Bilibili) nên còn luồng thay thế thì thử đọc đầu luồng trước khi trả file
    cac_luong = [(url_goc, headers_bo_sung), *dich_vu_tai.luong_thay_the_cho(ma_tai)]
    try:
        luong_tai, phien_ytdlp, phan_dau, url_da_dung, headers_da_dung = await run_in_threadpool(dich_vu_tai.mo_luong_tot_nhat, cac_luong, pham_vi)
    except Exception as loi:
        raise HTTPException(502, f"Nền tảng từ chối tải file (link có thể gắn với IP/header): {str(loi)[:150]}")

    vi_tri_ket_thuc = pham_vi.split("-", 1)[1] if pham_vi else ""
    cac_header = {"Content-Disposition": f'attachment; filename="{ten_tep}"; filename*=UTF-8\'\'{quote(ten_tep)}',
               "Accept-Ranges": "bytes"}
    do_dai = luong_tai.headers.get("Content-Length")
    if do_dai:
        cac_header["Content-Length"] = do_dai
    ma_trang_thai = 206 if luong_tai.status == 206 else 200
    if ma_trang_thai == 206 and luong_tai.headers.get("Content-Range"):
        cac_header["Content-Range"] = luong_tai.headers["Content-Range"]
    vi_tri_bat_dau = dich_vu_tai.doc_pham_vi_bat_dau(pham_vi) if ma_trang_thai == 206 or not pham_vi else None
    return StreamingResponse(
        dich_vu_tai.phat_theo_doi(luong_tai, phien_ytdlp, phan_dau, url_da_dung, headers_da_dung, vi_tri_bat_dau, vi_tri_ket_thuc),
        status_code=ma_trang_thai, media_type=luong_tai.headers.get("Content-Type") or "application/octet-stream", headers=cac_header,
    )
