"""TẦNG 1 — LƯU TRỮ: lấy video về Kho và giữ Kho (kênh đã lưu, chỉ mục Kho, file video). Không dựng, không đăng.

Việc lịch của tầng này (đăng ký vào `he_thong.lich_tang`): quét các kênh đã bật ở tab Lịch, hoặc lấy video mới của MỘT kênh.
Nhập các module nặng muộn (trong hàm) để import tầng không kéo cả Kho khi khởi động."""

from fastapi import HTTPException

from backend.services.he_thong import lich_tang

TANG = "luu_tru"


def _quet_kenh(_tham_so: dict) -> dict:
    from backend.services.tu_dong_hoa import lich
    return lich.run_now("auto")          # các kênh bật ở tab Lịch; lỗi 422 nếu chưa có kênh nào bật


def _kiem_tra_crawl(tham_so: dict) -> dict:
    from backend.services.kho_video.kenh import PROFILE_LIST_UNSUPPORTED, _load_profiles
    ma = str(tham_so.get("profile_id") or "").strip()
    kenh = next((p for p in _load_profiles() if p.get("id") == ma), None)
    if not kenh:
        raise HTTPException(422, "Kênh không có trong tab Kênh đã lưu.")
    if kenh.get("platform") in PROFILE_LIST_UNSUPPORTED:
        raise HTTPException(422, "Nền tảng này chưa lấy được danh sách video của kênh.")
    try:
        gioi_han = int(tham_so.get("limit") or 20)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số video phải là số nguyên.") from None
    if not 1 <= gioi_han <= 200:
        raise HTTPException(422, "Số video mỗi lần phải từ 1 đến 200.")
    return {"profile_id": ma, "limit": gioi_han}


def _crawl_mot_kenh(tham_so: dict) -> dict:
    from backend.services.kho_video import crawl_kenh
    from backend.services.kho_video.kenh import _load_profiles
    kenh = next((p for p in _load_profiles() if p.get("id") == tham_so["profile_id"]), None)
    if not kenh:
        raise HTTPException(404, "Kênh đã bị xoá khỏi tab Kênh đã lưu.")
    return crawl_kenh.start_crawl(kenh, int(tham_so["limit"]), 0)


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "quet_kenh", _quet_kenh, "Lấy video mới từ mọi kênh đã bật ở tab Lịch về Kho")
    lich_tang.dang_ky(TANG, "crawl_mot_kenh", _crawl_mot_kenh, "Lấy video mới của MỘT kênh đã lưu về Kho",
                      kiem_tra=_kiem_tra_crawl, tham_so_mau={"profile_id": "<mã kênh>", "limit": 20})
