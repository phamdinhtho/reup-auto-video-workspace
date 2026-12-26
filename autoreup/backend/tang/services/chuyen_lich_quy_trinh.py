"""Gộp LỊCH RIÊNG của quy trình vào việc lịch «Chạy quy trình» của tầng Xử lý (29/11/2026, người dùng: "chuyển auto run job ở quy trình vào bên màn hình
[Việc lịch] luôn cho đồng bộ", rồi "chuyển luôn cấu hình quy trình qua luôn").

Trước đây quy trình có HAI bộ hẹn giờ song song: lịch riêng (`schedule` của quy trình, bộ định giờ `quy_trinh._tick`) và việc lịch `chay_quy_trinh` của tầng
Xử lý; hai cái cùng bật từng làm "Trẻ em" xử lý gấp đôi (28/11/2026). Từ nay chỉ còn việc lịch: `quy_trinh._tick` chỉ chạy hàng đợi, `_apply_schedule` luôn
tắt lịch riêng. Bước này chạy MỘT lần lúc khởi động (dấu `DAU` trong `lich_tang.db`) để lịch đang bật không bị mất:

- Quy trình bật lịch riêng mà CHƯA có việc «Chạy quy trình» nào đang bật → tạo một việc BẬT cùng lịch: "hằng ngày lúc X" → `hang_ngay` + `luc`, "mỗi N giờ"
  → `khoang` + `moi_gio`; "sau khi lấy video xong" (tầng Xử lý không có kiểu này) → `khoang` mỗi `every_hours` giờ (mặc định 6); khung giờ riêng
  (`window_*`) → khung giờ của việc. Lần chạy kế tiếp giữ đúng mốc lịch riêng đã hẹn (`lan_toi_dau`) nên không chạy sớm hay lỡ một lần. Tên theo kiểu tên
  gợi ý của hộp tạo việc: "Xử lý: <tên quy trình>".
- Đã có việc đang bật (hai lịch trùng) → không tạo thêm, việc lịch thắng.
- Rồi TẮT lịch riêng (các trường khác giữ để đọc dữ liệu cũ).

Lỗi ở một quy trình (tham số không hợp lệ, tầng đủ việc) thì GIỮ lịch riêng của nó, ghi chú và không đặt dấu, lần khởi động sau thử lại; lịch riêng còn bật
lúc đó cũng không chạy (xem `_tick`), Cần chú ý / Dây chuyền báo quy trình không tự chạy."""

import logging
import time

from fastapi import HTTPException

from backend.he_thong.services import lich_tang

log = logging.getLogger("autoreup.tang")
DAU = "da_chuyen_lich_rieng_quy_trinh"


def _lich_viec(s: dict) -> dict:
    """Tham số lịch của việc tầng Xử lý từ lịch riêng `s` của quy trình."""
    ra = {"che_do": "khoang", "moi_gio": 6.0, "luc": "08:00", "khung_bat": False, "khung_tu": "22:00", "khung_den": "06:00"}
    if s.get("mode") == "daily":
        ra.update(che_do="hang_ngay", luc=str(s.get("at") or "08:00"))
    else:
        try:
            ra["moi_gio"] = max(0.05, float(s.get("every_hours") or 6))
        except (TypeError, ValueError):
            pass
    if s.get("window_on") and s.get("window_from") and s.get("window_to") and s["window_from"] != s["window_to"]:
        ra.update(khung_bat=True, khung_tu=str(s["window_from"]), khung_den=str(s["window_to"]))
    return ra


def chuyen() -> dict:
    """Trả {"tao": [tên việc đã tạo], "trung": [tên quy trình đã có việc bật], "ghi_chu": [...]}; {} nếu đã chuyển rồi."""
    from backend.tu_dong_hoa.services import quy_trinh
    if lich_tang.lay_meta(DAU):
        return {}
    with quy_trinh._lock:
        wfs = quy_trinh._load()
    ra: dict = {"tao": [], "trung": [], "ghi_chu": []}
    xong = set()
    viec = lich_tang.danh_sach("xu_ly")
    for w in wfs:
        s = w.get("schedule") or {}
        if not s.get("enabled"):
            continue
        ten_qt = w.get("name") or "Quy trình"
        if any(v["loai"] == "chay_quy_trinh" and v.get("bat") and (v.get("tham_so") or {}).get("workflow_id") == w["id"] for v in viec):
            ra["trung"].append(ten_qt)
            xong.add(w["id"])
            continue
        try:
            lich_tang.tao("xu_ly", "chay_quy_trinh", f"Xử lý: {ten_qt}", bat=True, tham_so={"workflow_id": w["id"], "giu_thanh_pham": 0},
                          lan_toi_dau=s.get("next_run") if s.get("mode") in ("interval", "daily") else None, **_lich_viec(s))
            ra["tao"].append(f"Xử lý: {ten_qt}")
            xong.add(w["id"])
        except HTTPException as loi:
            ra["ghi_chu"].append(f"«{ten_qt}»: chưa tạo được việc lịch ({loi.detail}); lịch riêng được giữ để chuyển lần sau.")
    if xong:
        with quy_trinh._lock:                                    # tắt lịch riêng CHỈ cho quy trình đã có việc lịch thay
            wfs = quy_trinh._load()
            for w in wfs:
                if w.get("id") in xong:
                    w["schedule"] = {**(w.get("schedule") or {}), "enabled": False, "next_run": None}
            quy_trinh._save(wfs)
    if not ra["ghi_chu"]:
        lich_tang.dat_meta(DAU, time.strftime("%Y-%m-%dT%H:%M:%S"))
    if ra["tao"] or ra["trung"] or ra["ghi_chu"]:
        log.info("Đã chuyển lịch riêng của quy trình sang việc lịch tầng Xử lý: %s", ra)
    return ra
