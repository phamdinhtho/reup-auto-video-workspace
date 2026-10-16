"""Thống kê từng kênh đã lưu cho danh sách Kênh đã lưu: bao nhiêu video của kênh đã vào Kho, bao nhiêu chưa xử lý hoặc lỗi,
đã quét tới đâu, lần lấy cuối, kênh có nằm trong Lịch không. Chỉ đọc dữ liệu cục bộ (không gọi nền tảng, nên không tăng
nguy cơ bị chặn); `collect` là hàm thuần để dễ kiểm tra."""

from backend.services import library as lib
from backend.services import library_crawl as crawl
from backend.services import schedule
from backend.services.profiles import _load_profiles


def collect(profiles: list, items: list, sched_state: dict, crawling: set) -> dict:
    """{mã kênh: thống kê}. Mục là video gốc của Kho (bỏ thành phẩm); mục gắn với kênh qua `profile_id`."""
    by_profile: dict = {}
    for it in items:
        pid = it.get("profile_id")
        if not pid or it.get("product"):
            continue
        s = by_profile.setdefault(pid, {"in_library": 0, "unprocessed": 0, "errors": 0, "last_added_at": None})
        s["in_library"] += 1
        status = (it.get("flow") or {}).get("status")
        if status is None:
            s["unprocessed"] += 1
        elif status == "error":
            s["errors"] += 1
        added = it.get("added_at")
        if added and (s["last_added_at"] is None or added > s["last_added_at"]):
            s["last_added_at"] = added
    out = {}
    for p in profiles:
        pid = p.get("id")
        base = by_profile.get(pid) or {"in_library": 0, "unprocessed": 0, "errors": 0, "last_added_at": None}
        supported = schedule._supported(p)
        out[pid] = {
            **base,
            "crawled_to": int(p.get("crawled_to") or 0), "crawl_complete": bool(p.get("crawl_complete")),
            "crawled_at": p.get("crawled_at"),
            "listable": supported,                                           # nền tảng lấy được danh sách video của kênh
            "scheduled": bool(supported and schedule._channel_cfg(sched_state, p)["enabled"]),
            "crawling": pid in crawling,
        }
    return out


def snapshot() -> dict:
    crawling = {c.get("profile_id") for c in crawl.list_crawls() if c.get("status") in ("listing", "running")}
    return collect(_load_profiles(), lib.list_items(), schedule._load_state(), crawling)
