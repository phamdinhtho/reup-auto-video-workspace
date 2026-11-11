"""Thống kê từng kênh đã lưu: số video trong Kho, chưa xử lý hoặc lỗi, mốc quét, lần lấy cuối và trạng thái Lịch.
Chỉ đọc dữ liệu cục bộ, không gọi nền tảng; `gom_thong_ke` là hàm thuần để dễ kiểm tra."""

from backend.services.kho_video import kho
from backend.services.kho_video import crawl_kenh as luu_kenh
from backend.services.tu_dong_hoa import lich
from backend.services.kho_video.kenh import _load_profiles as doc_cac_kenh


def gom_thong_ke(cac_kenh: list, cac_muc: list, trang_thai_lich: dict, dang_quet: set) -> dict:
    """{mã kênh: thống kê}. Mục là video gốc của Kho (bỏ thành phẩm); mục gắn với kênh qua `profile_id`."""
    muc_theo_kenh: dict = {}
    for muc in cac_muc:
        ma_kenh = muc.get("profile_id")
        if not ma_kenh or muc.get("product"):
            continue
        thong_ke = muc_theo_kenh.setdefault(ma_kenh, {"in_library": 0, "unprocessed": 0, "errors": 0, "last_added_at": None})
        thong_ke["in_library"] += 1
        trang_thai = (muc.get("flow") or {}).get("status")
        if trang_thai is None:
            if not muc.get("split_into"):                        # video gốc đã chia: các phần của nó mới là video chưa xử lý
                thong_ke["unprocessed"] += 1
        elif trang_thai == "error":
            thong_ke["errors"] += 1
        luc_them = muc.get("added_at")
        if luc_them and (thong_ke["last_added_at"] is None or luc_them > thong_ke["last_added_at"]):
            thong_ke["last_added_at"] = luc_them
    ket_qua = {}
    for kenh in cac_kenh:
        ma_kenh = kenh.get("id")
        thong_ke_goc = muc_theo_kenh.get(ma_kenh) or {"in_library": 0, "unprocessed": 0, "errors": 0, "last_added_at": None}
        duoc_ho_tro = lich._supported(kenh)
        ket_qua[ma_kenh] = {
            **thong_ke_goc,
            "crawled_to": int(kenh.get("crawled_to") or 0), "crawl_complete": bool(kenh.get("crawl_complete")),
            "crawled_at": kenh.get("crawled_at"),
            "listable": duoc_ho_tro,                                           # nền tảng lấy được danh sách video của kênh
            "scheduled": bool(duoc_ho_tro and lich._channel_cfg(trang_thai_lich, kenh)["enabled"]),
            "crawling": ma_kenh in dang_quet,
        }
    return ket_qua


def chup_thong_ke() -> dict:
    dang_quet = {luot.get("profile_id") for luot in luu_kenh.list_crawls() if luot.get("status") in ("listing", "running")}
    return gom_thong_ke(doc_cac_kenh(), kho.list_items(), lich._load_state(), dang_quet)
