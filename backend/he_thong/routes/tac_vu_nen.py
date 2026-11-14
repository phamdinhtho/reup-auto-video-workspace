"""/api/activity: việc đang chạy nền và kết quả vừa xong (lưu kênh, lưu video, quy trình theo lịch) cho khung hoạt động
nổi ở mọi trang. Nhẹ: không trả chỉ mục Kho."""

import time

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.kho_video.services import kho
from backend.kho_video.services import crawl_kenh as luu_kenh
from backend.tu_dong_hoa.services import quy_trinh


bo_dinh_tuyen = APIRouter()

NHAT_KY_LUU_KENH_TOI_DA = 30    # số dòng kết quả gần nhất của mỗi lần lưu kênh
MUC_QUY_TRINH_TOI_DA = 30       # số video của một lần chạy quy trình
LUOT_LUU_KENH_TOI_DA = 8


def _rut_gon_luot_luu_kenh(luot: dict) -> dict:
    cac_khoa = ("id", "name", "platform", "status", "total", "done", "saved", "skipped", "failed", "current", "error", "created",
            "finished_at")
    ket_qua = {khoa: luot.get(khoa) for khoa in cac_khoa}
    ket_qua["log"] = (luot.get("log") or [])[-NHAT_KY_LUU_KENH_TOI_DA:]
    return ket_qua


# Trường của từng video mà trang Quy trình 3 (public/js/pages/flow/direct.js) đọc để vẽ bảng tiến trình: thành phẩm, viết lại tên/mô tả, lấy ảnh bìa gốc, làm mới
# ảnh bìa, đăng. Chỉ thêm khi video CÓ trường đó (khung hoạt động nổi vẫn nhận đúng năm trường cũ). Trước đây thiếu hết nên bảng của Quy trình 3 không bao giờ thấy
# `product_id`, `meta`, `cover*` (phát hiện khi chạy thử thật 04/11/2026); chuỗi đều ngắn (đã bị cắt ở nơi ghi).
CAC_KHOA_MUC_QUY_TRINH_3 = ("product_id", "meta", "meta_title", "meta_error", "cover_goc", "cover_goc_note", "cover", "cover_info", "cover_note", "cover_error",
                            "dang", "note", "error", "steps")


def _rut_gon_muc_quy_trinh(muc: dict) -> dict:
    # `id` (mã mục Kho) và `job_id` (tác vụ lồng tiếng, chưa có lúc đang nhận dạng giọng) để khung hoạt động mở đúng video ở tab Quy trình
    ket_qua = {khoa: muc.get(khoa) for khoa in ("id", "title", "status", "stage", "job_id")}
    ket_qua.update({khoa: muc[khoa] for khoa in CAC_KHOA_MUC_QUY_TRINH_3 if khoa in muc})
    return ket_qua


def _rut_gon_luot_quy_trinh(luot: dict) -> dict:
    cac_khoa = ("id", "workflow_id", "name", "status", "stage", "trigger", "started_at", "finished_at", "ok", "failed", "skipped", "error", "note", "crawl")
    ket_qua = {khoa: luot.get(khoa) for khoa in cac_khoa}
    ket_qua["items"] = [_rut_gon_muc_quy_trinh(muc) for muc in (luot.get("items") or [])[:MUC_QUY_TRINH_TOI_DA]]
    ket_qua["total"] = len(luot.get("items") or [])
    return ket_qua


@bo_dinh_tuyen.get("/api/activity")
async def lay_tac_vu_nen():
    if not kho.LIBRARY_ENABLED:
        return {"crawls": [], "jobs": [], "runs": [], "now": time.time()}
    cac_luot_quy_trinh = await run_in_threadpool(quy_trinh.public_runs)
    return {
        "crawls": [_rut_gon_luot_luu_kenh(luot) for luot in luu_kenh.list_crawls()[:LUOT_LUU_KENH_TOI_DA]],
        "jobs": kho.active_jobs(),
        "runs": [_rut_gon_luot_quy_trinh(luot) for luot in cac_luot_quy_trinh],
        "now": time.time(),
    }
