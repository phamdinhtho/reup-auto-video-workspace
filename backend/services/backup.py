"""Sao lưu và khôi phục cấu hình: kênh đã lưu, quy trình theo lịch, lịch lấy video, cấu hình Studio.

Chỉ gồm cấu hình người dùng đã dựng công phu và khó dựng lại. KHÔNG bao giờ gồm cookie, khoá API, hồ sơ đăng nhập trình
duyệt, trạng thái chống chặn của nền tảng, và không gồm video hay lịch sử chạy. Khôi phục kiểm tra từng phần bằng đúng các
quy tắc của lúc tạo, bỏ phần không hợp lệ và báo lại, ghi đè phần hợp lệ sau khi chép file cũ sang `.bak`."""

import shutil
import time

from fastapi import HTTPException
from pydantic import ValidationError

from backend.schemas import WorkflowOptions, WorkflowSchedule
from backend.services import library as lib
from backend.services import profiles as profiles_mod
from backend.services import schedule as schedule_mod
from backend.services import studio as studio_mod
from backend.services import workflows as wf_mod

APP = "AutoReup"
VERSION = 1
MAX_BYTES = 2 * 1024 * 1024            # bản sao lưu hợp lệ chỉ vài chục KB; lớn hơn nhiều là file sai
PARTS = ("profiles", "workflows", "schedule", "studio")


def export() -> dict:
    """Bản sao lưu cấu hình hiện tại (JSON thuần, không có bí mật)."""
    with profiles_mod._profiles_lock:
        profiles = profiles_mod._load_profiles()
    with wf_mod._lock:
        workflows = [{k: v for k, v in w.items() if k != "history"} for w in wf_mod._load()]
    with schedule_mod._lock:
        state = schedule_mod._load_state()
    return {
        "app": APP, "version": VERSION, "created": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "profiles": profiles, "workflows": workflows,
        "schedule": {"auto": state["auto"], "channels": state["channels"]},
        "studio": studio_mod._load_cfg(),
    }


def _backup_file(path) -> None:
    """Giữ bản cũ cạnh file (`<tên>.bak`) trước khi ghi đè; lỗi chép không chặn khôi phục."""
    try:
        if path.is_file():
            shutil.copyfile(path, path.with_name(path.name + ".bak"))
    except OSError:
        pass


def _clean_profiles(raw) -> tuple:
    out, skipped, seen_ids, seen_urls = [], 0, set(), set()
    for p in raw if isinstance(raw, list) else []:
        if len(out) >= profiles_mod.PROFILES_MAX:
            skipped += 1
            continue
        pid, url = (p or {}).get("id") if isinstance(p, dict) else None, (p or {}).get("url") if isinstance(p, dict) else None
        if not (isinstance(pid, str) and 0 < len(pid) <= 64 and isinstance(url, str)):
            skipped += 1
            continue
        try:
            platform, norm = profiles_mod.normalize_profile_url(url)      # cùng quy tắc whitelist như lúc lưu kênh
        except HTTPException:
            skipped += 1
            continue
        if pid in seen_ids or norm in seen_urls:
            skipped += 1
            continue
        seen_ids.add(pid)
        seen_urls.add(norm)
        avatar = p.get("avatar")
        entry = {"id": pid, "platform": platform, "url": norm, "name": str(p.get("name") or "")[:100] or norm.rstrip("/").rsplit("/", 1)[-1],
                 "avatar": avatar if isinstance(avatar, str) and avatar.startswith("https://") and len(avatar) <= 500 else None,
                 "added_at": str(p.get("added_at") or "")[:40] or None, "last_checked_at": p.get("last_checked_at") if isinstance(p.get("last_checked_at"), str) else None,
                 "seen_ids": [str(s)[:100] for s in (p.get("seen_ids") or [])[:500]] if isinstance(p.get("seen_ids"), list) else []}
        if isinstance(p.get("crawled_to"), int) and p["crawled_to"] > 0:
            entry["crawled_to"], entry["crawl_complete"] = p["crawled_to"], bool(p.get("crawl_complete"))
        if isinstance(p.get("crawled_at"), (int, float)):
            entry["crawled_at"] = float(p["crawled_at"])
        out.append(entry)
    return out, skipped


def _clean_workflows(raw) -> tuple:
    out, skipped, seen = [], 0, set()
    for w in raw if isinstance(raw, list) else []:
        try:
            if len(out) >= wf_mod.MAX_WORKFLOWS or not isinstance(w, dict):
                raise ValueError
            wid = w.get("id")
            if not (isinstance(wid, str) and 0 < len(wid) <= 64) or wid in seen:
                raise ValueError
            opts = WorkflowOptions(**(w.get("options") or {}))
            options = wf_mod._options_dict(opts)                          # cùng kiểm tra như khi tạo quy trình
            sched = WorkflowSchedule(**{k: v for k, v in (w.get("schedule") or {}).items() if k in WorkflowSchedule.model_fields})
            schedule = wf_mod._apply_schedule({}, sched.model_dump(exclude_none=True))
            name = str(w.get("name") or "").strip()[:60]
            if not name:
                raise ValueError
            limit = max(1, min(50, int(w.get("limit") or 5)))
        except (ValueError, TypeError, ValidationError, HTTPException):
            skipped += 1
            continue
        seen.add(wid)
        out.append({"id": wid, "name": name, "options": options, "sources": wf_mod._clean_sources(w.get("sources")), "limit": limit,
                    "schedule": schedule, "crawl": wf_mod._clean_crawl(w.get("crawl")), "created_at": str(w.get("created_at") or "")[:30] or None})
    return out, skipped


def _clean_schedule(raw, profile_ids: set) -> dict | None:
    if not isinstance(raw, dict):
        return None
    auto = schedule_mod._default_state()["auto"]
    for k, v in (raw.get("auto") or {}).items():
        if k in auto and k != "next_run":
            auto[k] = v
    if auto.get("mode") not in ("interval", "daily"):
        auto["mode"] = "interval"
    auto["enabled"] = bool(auto.get("enabled"))
    try:
        auto["every_hours"] = max(1, min(168, int(auto.get("every_hours") or 6)))
        h, m = (int(x) for x in str(auto.get("at") or "08:00").split(":"))
        auto["at"] = f"{h:02d}:{m:02d}" if 0 <= h < 24 and 0 <= m < 60 else "08:00"
    except (ValueError, TypeError):
        auto["every_hours"], auto["at"] = 6, "08:00"
    auto["next_run"] = schedule_mod._next_run(auto, time.time()) if auto["enabled"] else None
    channels = {}
    for pid, cfg in (raw.get("channels") or {}).items():
        if pid in profile_ids and isinstance(cfg, dict):
            channels[pid] = {"enabled": bool(cfg.get("enabled")), "limit": max(1, min(200, int(cfg.get("limit") or schedule_mod.DEFAULT_LIMIT)))}
    return {"auto": auto, "channels": channels}


def _clean_studio(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    url = str(raw.get("url") or "").strip()
    studio_mod._endpoint(url)                                             # chỉ nhận Studio chạy trên máy này
    return {"url": url.rstrip("/"), "page": str(raw.get("page") or "")[:40],
            "targets": [t for t in dict.fromkeys(raw.get("targets") or []) if t in studio_mod.TARGETS]}


def restore(bundle: dict) -> dict:
    """Khôi phục các phần có trong `bundle`. Trả {restored: {phần: số mục}, skipped: {phần: số mục bỏ qua}, notes: [...]}."""
    lib.require_library()
    if not isinstance(bundle, dict) or bundle.get("app") != APP:
        raise HTTPException(400, "Đây không phải file sao lưu của AutoReup.")
    if not isinstance(bundle.get("version"), int) or bundle["version"] > VERSION:
        raise HTTPException(400, "File sao lưu thuộc phiên bản mới hơn bản AutoReup này, hãy cập nhật AutoReup trước.")
    if wf_mod._active:
        raise HTTPException(409, "Đang có quy trình chạy, hãy chờ xong hoặc huỷ trước khi khôi phục.")
    restored, skipped, notes = {}, {}, []

    if "profiles" in bundle:
        profiles, bad = _clean_profiles(bundle["profiles"])
        with profiles_mod._profiles_lock:
            _backup_file(profiles_mod.PROFILES_FILE)
            profiles_mod._save_profiles(profiles)
        restored["profiles"], skipped["profiles"] = len(profiles), bad
    with profiles_mod._profiles_lock:
        known = {p["id"] for p in profiles_mod._load_profiles()}

    if "workflows" in bundle:
        workflows, bad = _clean_workflows(bundle["workflows"])
        with wf_mod._lock:
            _backup_file(wf_mod.WORKFLOWS_FILE)
            wf_mod._save(workflows)
        restored["workflows"], skipped["workflows"] = len(workflows), bad
        notes.append("Lịch sử chạy của quy trình không nằm trong bản sao lưu.")

    if "schedule" in bundle:
        clean = _clean_schedule(bundle["schedule"], known)
        if clean is not None:
            with schedule_mod._lock:
                state = schedule_mod._load_state()
                _backup_file(schedule_mod.SCHEDULE_FILE)
                schedule_mod._save_state({**state, "auto": clean["auto"], "channels": clean["channels"]})   # giữ lịch sử đang có
            restored["schedule"] = len(clean["channels"])

    if "studio" in bundle:
        try:
            cfg = _clean_studio(bundle["studio"])
        except HTTPException as e:
            cfg = None
            notes.append(f"Bỏ qua cấu hình Studio: {e.detail}")
        if cfg is not None:
            with studio_mod._lock:
                _backup_file(studio_mod.STUDIO_FILE)
                studio_mod._save_cfg(cfg)
            restored["studio"] = 1
    if not restored:
        raise HTTPException(400, "File sao lưu không có phần nào khôi phục được.")
    return {"restored": restored, "skipped": {k: v for k, v in skipped.items() if v}, "notes": notes}
