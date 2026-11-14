"""/api/backup: sao lưu và khôi phục cấu hình; xem service sao lưu."""

import json

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.he_thong.models.yeu_cau import YeuCauKhoiPhucSaoLuu
from backend.he_thong.services import sao_luu_cau_hinh as dich_vu_sao_luu


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/backup")
async def xuat_ban_sao_cau_hinh():
    """Bản sao lưu cấu hình dạng JSON (không có cookie, khoá API, hồ sơ đăng nhập, video)."""
    return await run_in_threadpool(dich_vu_sao_luu.tao_ban_sao_cau_hinh)


@bo_dinh_tuyen.post("/api/backup/restore")
async def khoi_phuc_cau_hinh(yeu_cau: YeuCauKhoiPhucSaoLuu):
    if len(json.dumps(yeu_cau.bundle, ensure_ascii=False)) > dich_vu_sao_luu.KICH_THUOC_TOI_DA:
        raise HTTPException(413, "File sao lưu quá lớn, có thể không phải file của AutoReup.")
    return await run_in_threadpool(dich_vu_sao_luu.khoi_phuc_cau_hinh, yeu_cau.bundle)
