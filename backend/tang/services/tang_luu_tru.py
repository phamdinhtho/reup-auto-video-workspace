"""TẦNG 1 — LƯU TRỮ: lấy video về Kho và giữ Kho (kênh đã lưu, chỉ mục Kho, file video). Không dựng, không đăng.

Việc lịch của tầng này (đăng ký vào `he_thong.lich_tang`): quét các kênh đã bật ở tab Lịch, hoặc lấy video mới của MỘT kênh.
Nhập các module nặng muộn (trong hàm) để import tầng không kéo cả Kho khi khởi động."""

import time

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.tang.services import cho_xong

TANG = "luu_tru"


def _quet_kenh(_tham_so: dict) -> dict:
    """Lấy video từ các kênh bật ở tab Lịch rồi CHỜ xong để ghi kết quả thật; lỗi 422 nếu chưa có kênh nào bật. Tab Lịch tự báo quy trình `after_crawl`."""
    from backend.tu_dong_hoa.services import lich
    lan = lich.run_now("auto")
    mat = {**lan, "status": "khong_ro", "finished_at": time.time()}
    cuoi = cho_xong.cho(lambda: lich.lan_chay(lan["id"]) or mat, lambda t: t.get("finished_at") is not None)
    if cuoi.get("status") == "running":
        return {"trang_thai": "van_chay", "ghi_chu": "Quá thời gian chờ, vẫn đang lấy video: xem kết quả ở tab Lịch."}
    if cuoi.get("status") == "khong_ro":
        return {"trang_thai": "khong_ro", "ghi_chu": "Lần lấy đã bị lần khác thay nên không đọc được kết quả: xem ở tab Lịch."}
    cac_kenh = cuoi.get("items") or []
    if cuoi.get("status") == "error":
        raise HTTPException(500, f"Lần lấy video dừng vì lỗi: {cuoi.get('error') or 'không rõ'}")
    if cac_kenh and all(k.get("status") == "error" for k in cac_kenh):
        raise HTTPException(500, "Mọi kênh đều lỗi: " + "; ".join(f"{k.get('name')}: {str(k.get('error'))[:80]}" for k in cac_kenh[:3]))
    kq = {"trang_thai": "da_huy" if cuoi.get("status") == "cancelled" else "xong", "kenh": len(cac_kenh),
          "luu": sum(k.get("saved") or 0 for k in cac_kenh), "bo_qua": sum(k.get("skipped") or 0 for k in cac_kenh), "loi": sum(k.get("failed") or 0 for k in cac_kenh)}
    kenh_loi = [f"{k.get('name')}: {str(k.get('error'))[:80]}" for k in cac_kenh if k.get("status") == "error"]
    if kenh_loi:
        kq["kenh_loi"] = kenh_loi[:3]
    return kq


def _kiem_tra_crawl(tham_so: dict) -> dict:
    from backend.kho_video.services.kenh import PROFILE_LIST_UNSUPPORTED, _load_profiles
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
    from backend.kho_video.services import crawl_kenh
    from backend.kho_video.services.kenh import _load_profiles
    kenh = next((p for p in _load_profiles() if p.get("id") == tham_so["profile_id"]), None)
    if not kenh:
        raise HTTPException(404, "Kênh đã bị xoá khỏi tab Kênh đã lưu.")
    lan = crawl_kenh.start_crawl(kenh, int(tham_so["limit"]), 0)
    mat = {**lan, "status": "khong_ro"}
    cuoi = cho_xong.cho(lambda: crawl_kenh.crawl_state(lan["id"]) or mat, lambda t: t.get("status") not in ("listing", "running"))
    if cuoi.get("status") in ("listing", "running"):
        return {"trang_thai": "van_chay", "ghi_chu": "Quá thời gian chờ, vẫn đang lấy video: xem kết quả ở tab Kênh đã lưu."}
    if cuoi.get("status") == "khong_ro":
        return {"trang_thai": "khong_ro", "ghi_chu": "Lần lấy đã bị đẩy khỏi bộ nhớ nên không đọc được kết quả."}
    if cuoi.get("status") == "error":
        raise HTTPException(500, f"Lấy video từ kênh {kenh.get('name') or ''} lỗi: {cuoi.get('error') or 'không rõ'}")
    if cuoi.get("status") == "done":
        from backend.tu_dong_hoa.services import quy_trinh
        quy_trinh.notify_crawl_done()      # các quy trình kiểu "sau khi lấy video xong" đến hạn ngay, như khi tab Lịch lấy xong
    return {"trang_thai": "da_huy" if cuoi.get("status") == "cancelled" else "xong", "tong": cuoi.get("total"), "luu": cuoi.get("saved"),
            "bo_qua": cuoi.get("skipped"), "loi": cuoi.get("failed")}


def dang_ky_viec() -> None:
    lich_tang.dang_ky(TANG, "quet_kenh", _quet_kenh, "Lấy video mới từ mọi kênh đã bật ở tab Lịch về Kho")
    lich_tang.dang_ky(TANG, "crawl_mot_kenh", _crawl_mot_kenh, "Lấy video mới của MỘT kênh đã lưu về Kho",
                      kiem_tra=_kiem_tra_crawl, tham_so_mau={"profile_id": "<mã kênh>", "limit": 20})
