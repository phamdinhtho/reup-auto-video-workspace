"""Lịch: một nút "Chạy ngay" lấy video mới của các kênh đã chọn và lưu vào kho; có thể tự chạy theo giờ.

Mỗi lần chạy (routine) đi qua các kênh đã bật, lần lượt từng kênh: crawl các video mới nhất (bỏ qua video đã có
trong kho) bằng đúng cơ chế crawl của kho (kho_video/services/kho.py). Cấu hình lưu ở data/schedule.json
(SCHEDULE_FILE), không commit. Bộ định giờ là một luồng nền chạy cùng server, nên chỉ tự chạy khi server đang mở.
"""

from datetime import datetime, timedelta
import os
from pathlib import Path
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.kho_video.services import kho as lib
from backend.kho_video.services import crawl_kenh
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
from backend.kho_video.services.kenh import PROFILE_LIST_UNSUPPORTED, _load_profiles
from backend.database.luu_tru import doc_json, ghi_json, tao_ma_moi


SCHEDULE_FILE = Path(os.environ.get("SCHEDULE_FILE") or THU_MUC_DU_LIEU / "schedule.json")

DEFAULT_LIMIT = 20
HISTORY_MAX = 30
TICK_SECONDS = 20

_lock = threading.Lock()
_current: dict | None = None          # routine đang chạy (hoặc vừa xong) trong bộ nhớ
_started = False


# ---------------------------------------------------------------- lưu cấu hình
def _default_state() -> dict:
    return {"auto": {"enabled": False, "mode": "interval", "every_hours": 6, "at": "08:00", "next_run": None},
            "channels": {}, "history": []}


def _load_state() -> dict:
    data = doc_json(SCHEDULE_FILE, "file lịch")
    base = _default_state()
    if isinstance(data, dict):
        base["auto"].update({k: v for k, v in (data.get("auto") or {}).items() if k in base["auto"]})
        if isinstance(data.get("channels"), dict):
            base["channels"] = data["channels"]
        if isinstance(data.get("history"), list):
            base["history"] = data["history"][:HISTORY_MAX]
    return base


def _save_state(state: dict) -> None:
    ghi_json(SCHEDULE_FILE, state, "file lịch")


# ---------------------------------------------------------------- kênh trong lịch
def _supported(profile: dict) -> bool:
    return (profile.get("platform") not in PROFILE_LIST_UNSUPPORTED
            and nhan_dien_nen_tang(profile.get("url", "")) == profile.get("platform"))


def _channel_cfg(state: dict, profile: dict) -> dict:
    """Cấu hình của một kênh; chưa có thì mặc định bật (riêng YouTube và Bilibili tắt vì chỉ có hình/tiếng tách riêng,
    file lớn, và Bilibili hay tạm chặn khi gọi dồn)."""
    cfg = state["channels"].get(profile["id"])
    if isinstance(cfg, dict):
        return {"enabled": bool(cfg.get("enabled")), "limit": int(cfg.get("limit") or DEFAULT_LIMIT)}
    return {"enabled": profile.get("platform") not in ("YouTube", "Bilibili"), "limit": DEFAULT_LIMIT}


def kenh_dang_bat() -> list:
    """Các kênh đã lưu được bật ở tab Lịch (đúng danh sách `run_now` sẽ lấy video)."""
    with _lock:
        state = _load_state()
        return [p for p in _load_profiles() if _supported(p) and _channel_cfg(state, p)["enabled"]]


def _next_run(auto: dict, now: float) -> float:
    if auto.get("mode") == "daily":
        h, m = (int(x) for x in str(auto.get("at") or "08:00").split(":"))
        t = datetime.fromtimestamp(now).replace(hour=h, minute=m, second=0, microsecond=0)
        if t.timestamp() <= now:
            t += timedelta(days=1)
        return t.timestamp()
    return now + max(1, int(auto.get("every_hours") or 6)) * 3600


def get_overview() -> dict:
    lib.require_library()
    with _lock:
        state = _load_state()
        profiles = _load_profiles()
        channels = []
        for p in profiles:
            if not _supported(p):
                continue
            cfg = _channel_cfg(state, p)
            channels.append({"profile_id": p["id"], "name": p.get("name") or "", "platform": p["platform"],
                             "avatar": p.get("avatar"), **cfg})
        return {
            "auto": state["auto"], "channels": channels, "history": state["history"],
            "current": _public_routine(_current) if _current else None, "now": time.time(),
        }


def update(auto: dict | None, channels: dict | None) -> dict:
    lib.require_library()
    with _lock:
        state = _load_state()
        if auto:
            state["auto"].update({k: v for k, v in auto.items() if v is not None})
            if state["auto"]["enabled"]:
                state["auto"]["next_run"] = _next_run(state["auto"], time.time())
            else:
                state["auto"]["next_run"] = None
        if channels:
            known = {p["id"] for p in _load_profiles()}
            for pid, cfg in channels.items():
                if pid not in known:
                    continue
                cur = state["channels"].get(pid) or {}
                state["channels"][pid] = {
                    "enabled": cfg["enabled"] if cfg.get("enabled") is not None else cur.get("enabled", True),
                    "limit": cfg["limit"] if cfg.get("limit") is not None else cur.get("limit", DEFAULT_LIMIT),
                }
        _save_state(state)
    return get_overview()


# ---------------------------------------------------------------- chạy
def _public_routine(r: dict) -> dict:
    return {k: r[k] for k in ("id", "status", "trigger", "started_at", "finished_at", "items", "saved", "skipped", "failed", "error")}


def _run_routine(routine: dict, profiles: list) -> None:
    """Lần lượt từng kênh: crawl video mới nhất, chờ xong rồi sang kênh kế tiếp."""
    try:
        for item, (profile, limit) in zip(routine["items"], profiles):
            if routine["cancel"]:
                break
            item["status"] = "running"
            try:
                crawl = crawl_kenh.start_crawl(profile, limit, 0)
            except HTTPException as e:
                item["status"], item["error"] = "error", str(e.detail)
                continue
            cid = crawl["id"]
            while True:
                st = crawl_kenh.crawl_state(cid) or crawl
                for k in ("total", "done", "saved", "skipped", "failed"):
                    item[k] = st[k]
                item["current"] = st.get("current")
                if routine["cancel"]:
                    crawl_kenh.cancel_crawl(cid)
                if st["status"] not in ("listing", "running"):
                    break
                time.sleep(1)
            item["status"] = {"done": "done", "cancelled": "cancelled"}.get(st["status"], "error")
            item["error"] = st.get("error")
            item["current"] = None
        routine["status"] = "cancelled" if routine["cancel"] else "done"
    except Exception as e:                                   # không để luồng chết im lặng
        routine["status"] = "error"
        routine["error"] = str(e)[:200]
    finally:
        routine["finished_at"] = time.time()
        routine["saved"] = sum(i.get("saved", 0) for i in routine["items"])
        routine["skipped"] = sum(i.get("skipped", 0) for i in routine["items"])
        routine["failed"] = sum(i.get("failed", 0) for i in routine["items"])
        try:
            with _lock:
                state = _load_state()
                state["history"].insert(0, _public_routine(routine))
                state["history"] = state["history"][:HISTORY_MAX]
                _save_state(state)
        except Exception:
            pass
        if routine["status"] == "done":       # quy trình theo lịch kiểu "sau khi Lịch lấy video xong" đến hạn ngay
            from backend.tu_dong_hoa.services.quy_trinh import notify_crawl_done   # nhập muộn: workflows nhập lại _next_run của file này
            notify_crawl_done()


def run_now(trigger: str = "manual") -> dict:
    """Bắt đầu một lần chạy cho mọi kênh đã bật; đang chạy thì trả lại lần đó."""
    global _current
    lib.require_library()
    with _lock:
        if _current and _current["status"] == "running":
            return _public_routine(_current)
        state = _load_state()
        picked = []
        for p in _load_profiles():
            if not _supported(p):
                continue
            cfg = _channel_cfg(state, p)
            if cfg["enabled"]:
                picked.append((p, cfg["limit"]))
        if not picked:
            raise HTTPException(422, "Chưa có kênh nào được bật trong lịch. Hãy lưu kênh ở tab Kênh đã lưu rồi bật ở đây.")
        _current = routine = {
            "id": tao_ma_moi(), "status": "running", "trigger": trigger, "started_at": time.time(),
            "finished_at": None, "cancel": False, "saved": 0, "skipped": 0, "failed": 0, "error": None,
            "items": [{"profile_id": p["id"], "name": p.get("name") or "", "platform": p["platform"], "limit": limit,
                       "status": "queued", "total": 0, "done": 0, "saved": 0, "skipped": 0, "failed": 0,
                       "current": None, "error": None} for p, limit in picked],
        }
        result = _public_routine(routine)
    threading.Thread(target=_run_routine, args=(routine, picked), daemon=True).start()
    return result


def lan_chay(run_id: str) -> dict | None:
    """Lần lấy video (tab Lịch) mã `run_id`, dạng công khai, nếu đó vẫn là lần gần nhất; None nếu đã có lần khác thay. Dùng cho việc lịch của tầng Lưu trữ
    chờ lần lấy xong."""
    with _lock:
        if _current and _current["id"] == run_id:
            return _public_routine(_current)
    return None


def delete_history(run_id: str | None = None) -> dict:
    """Xoá một lần chạy khỏi lịch sử (hoặc cả lịch sử khi không có mã). Không đụng tới lần chạy đang diễn ra."""
    lib.require_library()
    with _lock:
        state = _load_state()
        state["history"] = [] if run_id is None else [r for r in state["history"] if r.get("id") != run_id]
        _save_state(state)
    return get_overview()


def cancel_run() -> bool:
    with _lock:
        if _current and _current["status"] == "running":
            _current["cancel"] = True
            return True
    return False


# ---------------------------------------------------------------- bộ định giờ
def _tick() -> None:
    with _lock:
        state = _load_state()
    auto = state["auto"]
    if not auto.get("enabled"):
        return
    now = time.time()
    if auto.get("next_run") is None:
        auto["next_run"] = _next_run(auto, now)
        with _lock:
            fresh = _load_state()
            fresh["auto"]["next_run"] = auto["next_run"]
            _save_state(fresh)
        return
    if now < auto["next_run"]:
        return
    try:
        run_now("auto")
    except HTTPException:
        pass                                                # chưa có kênh nào bật: bỏ qua lần này
    with _lock:
        fresh = _load_state()
        fresh["auto"]["next_run"] = _next_run(fresh["auto"], now)
        _save_state(fresh)


def _loop() -> None:
    while True:
        try:
            if lib.LIBRARY_ENABLED:
                _tick()
        except Exception:
            pass
        time.sleep(TICK_SECONDS)


def start_scheduler() -> None:
    """Gọi một lần khi server khởi động."""
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, daemon=True, name="clipnest-scheduler").start()
