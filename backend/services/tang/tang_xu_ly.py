"""TẦNG 2 — XỬ LÝ VIDEO: lấy video CHƯA XỬ LÝ trong Kho, chạy quy trình chuẩn (nhận dạng, dịch, lồng tiếng, phụ đề, dựng, ảnh bìa) và
trả thành phẩm về Kho. Không tải từ nền tảng, không đăng.

Việc lịch của tầng này: chạy MỘT quy trình đã tạo ở tab Quy trình. Để tầng thật sự tách biệt, quy trình dùng cho tầng này nên để trống
mục lấy video từ kênh (`crawl`, việc của tầng Lưu trữ) và mục đăng (`options.dang`, việc của tầng Studio)."""

from fastapi import HTTPException

from backend.services.he_thong import lich_tang

TANG = "xu_ly"


def _kiem_tra(tham_so: dict) -> dict:
    from backend.services.tu_dong_hoa import quy_trinh
    ma = str(tham_so.get("workflow_id") or "").strip()
    if not quy_trinh.lookup(ma):
        raise HTTPException(422, "Quy trình không có ở tab Quy trình.")
    return {"workflow_id": ma}


def _chay_quy_trinh(tham_so: dict) -> dict:
    from backend.services.tu_dong_hoa import quy_trinh
    return quy_trinh.run_now(tham_so["workflow_id"], "auto")   # máy đang chạy quy trình khác thì 409, lần ghi lỗi để người dùng thấy


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "chay_quy_trinh", _chay_quy_trinh, "Chạy một quy trình (xử lý video chưa xử lý trong Kho)",
                      kiem_tra=_kiem_tra, tham_so_mau={"workflow_id": "<mã quy trình>"})
