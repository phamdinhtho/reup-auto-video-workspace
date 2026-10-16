"""Việc cần người dùng để mắt tới, gom một chỗ cho Tổng quan: video lỗi/tạm dừng, gửi Studio lỗi, cookie sắp hết hạn,
quy trình theo lịch lỗi cả lượt, ổ đĩa sắp đầy. `collect` là hàm thuần (nhận dữ liệu đã đọc sẵn) để dễ kiểm tra;
`snapshot` đọc dữ liệu thật rồi gọi nó."""

import shutil
import time

from backend.services import cookies
from backend.services import library as lib
from backend.services import studio
from backend.services import workflows

ITEMS_SHOWN = 5                      # số video lỗi/tạm dừng/Studio lỗi nêu tên riêng; phần còn lại gộp một dòng
ENTRIES_MAX = 12
RUN_RECENT = 24 * 3600               # chỉ nhắc lượt chạy lỗi trong 24 giờ gần nhất
DISK_WARN = 10 * 1024 ** 3           # còn dưới 10 GB: cảnh báo
DISK_ERROR = 3 * 1024 ** 3           # còn dưới 3 GB: lỗi (tải/dựng video có thể hỏng giữa chừng)

ERROR, WARN = "error", "warn"


def _entry(key, level, title, detail="", href=None, action=None, do=None):
    """Một dòng "cần chú ý". `href` mở trang trong app, `do` là hành động cho giao diện (hiện chỉ có "settings")."""
    return {"key": key, "level": level, "title": title, "detail": detail, "href": href, "action": action, "do": do}


def _gb(n: float) -> str:
    return f"{n / 1024 ** 3:.1f} GB"


def _open(item_id: str) -> str:
    return "library.html?open=" + item_id


def _items(items: list) -> list:
    out = []
    own = [i for i in items if not i.get("missing") and not i.get("product")]
    broken = [i for i in own if (i.get("flow") or {}).get("status") == "error"]
    for i in broken[:ITEMS_SHOWN]:
        f = i["flow"]
        tries = f"đã thử {f.get('attempts')} lần" if f.get("attempts") else "chưa tự thử lại"
        out.append(_entry("flow:" + i["id"], ERROR, "Video xử lý lỗi: " + (i.get("title") or "(không có tiêu đề)"),
                          f"{f.get('error') or 'Không rõ lý do'} ({tries})", _open(i["id"]), "Mở video"))
    if len(broken) > ITEMS_SHOWN:
        out.append(_entry("flow:more", ERROR, f"Còn {len(broken) - ITEMS_SHOWN} video xử lý lỗi nữa", "Lọc \"Lỗi\" ở Quy trình để xem hết.",
                          "flow.html", "Mở Quy trình"))
    paused = [i for i in own if (i.get("flow") or {}).get("status") == "paused"]
    for i in paused[:ITEMS_SHOWN]:
        out.append(_entry("paused:" + i["id"], WARN, "Video đang tạm dừng: " + (i.get("title") or "(không có tiêu đề)"),
                          "Chờ bạn duyệt hoặc bấm tiếp tục.", _open(i["id"]), "Mở video"))
    if len(paused) > ITEMS_SHOWN:
        out.append(_entry("paused:more", WARN, f"Còn {len(paused) - ITEMS_SHOWN} video tạm dừng nữa", "", "flow.html", "Mở Quy trình"))
    # Thành phẩm gửi Studio lỗi: tự gửi lại tối đa AUTO_MAX_RETRIES lần, hết lượt mới cần người
    bad = [i for i in items if not i.get("missing") and (i.get("publish") or {}).get("status") == "error"]
    for i in bad[:ITEMS_SHOWN]:
        p = i["publish"]
        left = studio.AUTO_MAX_RETRIES - (p.get("attempts") or 0)
        hint = f"Còn {left} lần tự gửi lại." if left > 0 else "Hết lượt tự gửi lại, hãy gửi tay."
        out.append(_entry("publish:" + i["id"], ERROR if left <= 0 else WARN, "Gửi Studio lỗi: " + (i.get("title") or "(không có tiêu đề)"),
                          f"{p.get('error') or 'Không rõ lý do'}. {hint}", _open(i["id"]), "Mở video"))
    if len(bad) > ITEMS_SHOWN:
        out.append(_entry("publish:more", WARN, f"Còn {len(bad) - ITEMS_SHOWN} thành phẩm gửi Studio lỗi nữa", "", "library.html", "Mở Kho"))
    return out


def _cookies(status: dict) -> list:
    out = []
    for p in (status or {}).get("platforms") or []:
        name = p.get("platform")
        if p.get("expired"):
            out.append(_entry("cookie:" + name, ERROR, f"Cookie {name} đã hết hạn", "Tải/phân tích video cần đăng nhập sẽ lỗi cho tới khi đăng nhập lại.",
                              action="Mở Cài đặt", do="settings"))
        elif p.get("expiring_soon"):
            out.append(_entry("cookie:" + name, WARN, f"Cookie {name} sắp hết hạn", f"Hết hạn: {(p.get('expires_at') or '')[:10]}.",
                              action="Mở Cài đặt", do="settings"))
    return out


def _runs(runs: list, now: float) -> list:
    out = []
    for r in runs or []:
        done_at = r.get("finished_at")
        if r.get("error") and done_at and now - done_at < RUN_RECENT and r.get("status") not in ("running", "preparing", "queued", "paused"):
            out.append(_entry("run:" + str(r.get("workflow_id") or r.get("id")), ERROR, f"Quy trình {r.get('name') or ''} dừng vì lỗi",
                              str(r["error"])[:200], "schedule.html", "Mở Lịch"))
    return out


def _disk(free: int | None) -> list:
    if free is None or free >= DISK_WARN:
        return []
    level = ERROR if free < DISK_ERROR else WARN
    return [_entry("disk", level, f"Ổ chứa Kho còn {_gb(free)}", "Tải và dựng video cần nhiều chỗ trống; hãy dọn Kho.", "library.html", "Mở Kho")]


def collect(items: list, cookie_status: dict, runs: list, free: int | None, now: float | None = None) -> list:
    """Danh sách việc cần chú ý, lỗi lên trước, tối đa ENTRIES_MAX."""
    now = time.time() if now is None else now
    out = _items(items) + _cookies(cookie_status) + _runs(runs, now) + _disk(free)
    out.sort(key=lambda e: 0 if e["level"] == ERROR else 1)          # sort ổn định: giữ thứ tự gom trong cùng mức
    return out[:ENTRIES_MAX]


def _free_bytes() -> int | None:
    path = lib.LIBRARY_DIR
    while not path.exists() and path != path.parent:
        path = path.parent
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def snapshot() -> dict:
    items = [lib.public_item(i) for i in lib.list_items()]
    entries = collect(items, cookies.status(), workflows.public_runs(), _free_bytes())
    return {"entries": entries, "errors": sum(1 for e in entries if e["level"] == ERROR), "now": time.time()}
