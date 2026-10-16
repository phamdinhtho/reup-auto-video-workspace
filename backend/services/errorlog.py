"""Nhật ký lỗi tập trung: gom lỗi đã xảy ra từ mọi nơi (video xử lý lỗi, gửi Studio lỗi, quy trình theo lịch, lấy video theo lịch,
lưu kênh) thành một danh sách theo thời gian, kèm khối "chẩn đoán" để sao chép khi cần hỏi nhờ. Chỉ đọc dữ liệu đã có,
không ghi gì thêm. `collect` là hàm thuần để dễ kiểm tra."""

import platform
import time

from backend.services import library as lib
from backend.services import library_crawl as crawl
from backend.services import schedule
from backend.services import workflows

EVENTS_MAX = 200
DETAIL_MAX = 300

KINDS = {"video": "Video", "studio": "Studio", "quy trình": "Quy trình", "lịch": "Lịch", "lưu kênh": "Lưu kênh"}


def _epoch(v) -> float:
    """Giờ ISO địa phương ("2026-10-03T11:00:00") hoặc epoch giây -> epoch; không đọc được thì 0 (xuống cuối danh sách)."""
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return time.mktime(time.strptime(str(v)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return 0.0


def _event(kind, at, title, detail, by="", href=None):
    return {"kind": kind, "at": at, "title": (title or "")[:200], "detail": (detail or "Không rõ lý do")[:DETAIL_MAX], "by": by or "", "href": href}


def collect(items: list, workflow_history: list, schedule_history: list, crawls: list) -> list:
    """Danh sách sự kiện lỗi mới nhất trước. `items` là mục Kho dạng công khai (có flow, publish); `workflow_history` là
    [(tên quy trình, [lần chạy])]; `schedule_history` là các lần chạy của tab Lịch; `crawls` là các lần lưu kênh còn trong bộ nhớ."""
    ev = []
    for i in items:
        if i.get("missing") or i.get("product"):
            continue
        f = i.get("flow") or {}
        if f.get("status") == "error":
            ev.append(_event("video", _epoch(f.get("at")), i.get("title"), f.get("error"), f.get("by") or "", "library.html?open=" + i["id"]))
    for i in items:
        p = i.get("publish") or {}
        if p.get("status") == "error" and not i.get("missing"):
            ev.append(_event("studio", _epoch(p.get("sent_at")), i.get("title"), p.get("error"), p.get("page") or "", "library.html?open=" + i["id"]))
    for name, runs in workflow_history:
        for r in runs or []:
            at = _epoch(r.get("finished_at") or r.get("started_at"))
            if r.get("error"):
                ev.append(_event("quy trình", at, f"Quy trình {name} dừng vì lỗi", r["error"], name, "schedule.html"))
            for it in r.get("items") or []:
                if it.get("status") == "error":
                    ev.append(_event("quy trình", at, it.get("title"), it.get("error"), name, "schedule.html"))
    for r in schedule_history or []:
        at = _epoch(r.get("finished_at") or r.get("started_at"))
        if r.get("error"):
            ev.append(_event("lịch", at, "Lấy video theo lịch dừng vì lỗi", r["error"], "", "schedule.html"))
        for it in r.get("items") or []:
            if it.get("status") == "error" and it.get("error"):
                ev.append(_event("lịch", at, f"Lấy video từ kênh {it.get('name') or ''}", it["error"], "", "schedule.html"))
    for c in crawls or []:
        at = _epoch(c.get("finished_at") or c.get("created"))
        for e in c.get("errors") or []:
            ev.append(_event("lưu kênh", at, e.get("title") or f"Lưu kênh {c.get('name') or ''}", e.get("error"), c.get("name") or "", "saved.html"))
    ev.sort(key=lambda e: e["at"], reverse=True)
    seen, out = set(), []
    for e in ev:                                           # cùng video, cùng lý do thì chỉ giữ lần mới nhất (lỗi hiện ở nhiều nguồn)
        key = (e["title"], e["detail"][:80])
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out[:EVENTS_MAX]


def _tool_versions() -> list:
    """Phiên bản và khả năng của máy chạy: đủ để đoán nguyên nhân, không có đường dẫn hay tên người dùng."""
    lines = [f"Python {platform.python_version()} · {platform.system()} {platform.release()}"]
    try:
        import yt_dlp
        lines.append(f"yt-dlp {yt_dlp.version.__version__}")
    except Exception:
        lines.append("yt-dlp: không đọc được phiên bản")
    try:
        from backend.services import dub
        from backend.services.jobs import EDITOR_ENABLED
        lines.append(f"ffmpeg (dựng, chỉnh sửa): {'sẵn sàng' if EDITOR_ENABLED else 'chưa có'}")
        lines.append(f"Giọng đọc edge-tts: {'đã cài' if dub._tts_installed() else 'chưa cài'} · nhận dạng giọng nói: {'sẵn sàng' if workflows._stt_ready() else 'chưa có'}")
    except Exception:
        pass
    return lines


def diagnostics(events: list, limit: int = 10, now: float | None = None) -> str:
    """Khối chữ để sao chép: thông tin máy và vài lỗi gần nhất."""
    now = time.time() if now is None else now
    lines = ["AutoReup · chẩn đoán", time.strftime("Lúc %Y-%m-%d %H:%M:%S", time.localtime(now)), *_tool_versions(), ""]
    if not events:
        lines.append("Không có lỗi nào được ghi nhận.")
    else:
        lines.append(f"{min(limit, len(events))} lỗi gần nhất (trên tổng {len(events)}):")
        for e in events[:limit]:
            when = time.strftime("%d/%m %H:%M", time.localtime(e["at"])) if e["at"] else "--"
            by = f" [{e['by']}]" if e["by"] else ""
            lines.append(f"- {when} {KINDS.get(e['kind'], e['kind'])}{by}: {e['title']} -> {e['detail']}")
    return "\n".join(lines)


def snapshot() -> dict:
    items = [lib.public_item(i) for i in lib.list_items()]
    wf_history = [(w.get("name") or "", w.get("history") or []) for w in workflows._load()]
    events = collect(items, wf_history, schedule._load_state().get("history") or [], crawl.list_crawls())
    return {"events": events, "diagnostics": diagnostics(events), "kinds": KINDS, "now": time.time()}
