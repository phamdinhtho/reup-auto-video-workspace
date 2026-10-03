"""Hạ tầng dùng chung cho các tác vụ nền chạy ffmpeg (chỉnh sửa, nhận dạng giọng nói, lồng tiếng)."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import uuid

from fastapi import HTTPException

from backend.config import BILIBILI_UA, ROOT
from backend.schemas import EditSource
from backend.services.downloads import DOWNLOAD_TTL, _download_lock, _download_tokens


# ---------------------------------------------------------------------------
# Chỉnh sửa video bằng ffmpeg (chỉ chạy trên máy cá nhân đã cài ffmpeg): cắt đoạn, ghép hình + tiếng,
# trích âm thanh, gắn phụ đề. Nguồn là video vừa phân tích (tham chiếu bằng mã tải, không nhận URL tuỳ ý)
# hoặc file người dùng tải lên. Tự tắt khi có biến VERCEL; đặt EDITOR=0 để tắt.
# ---------------------------------------------------------------------------
FFMPEG = shutil.which("ffmpeg")

FFPROBE = shutil.which("ffprobe")

EDITOR_ENABLED = bool(FFMPEG and FFPROBE) and not os.environ.get("VERCEL") and os.environ.get("EDITOR", "1") == "1"

EDIT_DIR = Path(os.environ.get("EDIT_DIR") or ROOT / "data" / "edit")

EDIT_JOB_TTL = 3600

EDIT_UPLOAD_TTL = 6 * 3600

EDIT_MAX_CUES = 3000

_edit_jobs: dict = {}

_edit_uploads: dict = {}

_edit_lock = threading.Lock()

_edit_slots = threading.Semaphore(2)

_filters_cache: set | None = None


def _require_editor():
    if not EDITOR_ENABLED:
        raise HTTPException(
            503, "Chỉnh sửa video chỉ dùng khi chạy trên máy cá nhân và đã cài ffmpeg (không dùng được trên Vercel)."
        )


def _ffmpeg_filters() -> set:
    global _filters_cache
    if _filters_cache is None:
        try:
            out = subprocess.run([FFMPEG, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=20).stdout
            _filters_cache = {line.split()[1] for line in out.splitlines() if len(line.split()) > 2}
        except Exception:
            _filters_cache = set()
    return _filters_cache


def _probe(src: str) -> dict:
    """Đọc thông tin file bằng ffprobe: thời lượng, có hình/tiếng, tên codec."""
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", src],
        capture_output=True, text=True, timeout=60,
    )
    if out.returncode != 0:
        raise ValueError("Không đọc được file (không phải video/âm thanh hợp lệ?)")
    info = json.loads(out.stdout)
    streams = info.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    try:
        duration = float((info.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {
        "duration": duration, "has_video": bool(v), "has_audio": bool(a),
        "vcodec": v and v.get("codec_name"), "acodec": a and a.get("codec_name"),
        "width": v and v.get("width"), "height": v and v.get("height"),
    }


def _edit_cleanup() -> None:
    now = time.time()
    with _edit_lock:
        for jid, job in list(_edit_jobs.items()):
            if job["status"] in ("done", "error") and now - job["created"] > EDIT_JOB_TTL * (3 if job.get("kind") == "dub" else 1):
                shutil.rmtree(EDIT_DIR / "jobs" / jid, ignore_errors=True)
                del _edit_jobs[jid]
        for uid, up in list(_edit_uploads.items()):
            if now - up["created"] > EDIT_UPLOAD_TTL:
                Path(up["path"]).unlink(missing_ok=True)
                del _edit_uploads[uid]


def _upload_from_file(src_path: str, display_name: str) -> dict:
    """Đăng ký một file kết quả (mp4) làm nguồn chỉnh sửa như file tải lên; trả thông tin cho frontend."""
    _edit_cleanup()
    uid = uuid.uuid4().hex[:12]
    dst = EDIT_DIR / "uploads" / f"{uid}.mp4"
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src_path, dst)                      # cùng ổ đĩa thì không tốn thêm dung lượng
    except OSError:
        shutil.copyfile(src_path, dst)
    try:
        info = _probe(str(dst))
    except Exception:
        dst.unlink(missing_ok=True)
        raise
    with _edit_lock:
        _edit_uploads[uid] = {"path": str(dst), "created": time.time(), **info}
    return {"id": uid, "name": display_name, "size": dst.stat().st_size, **info}


def _resolve_source(src: EditSource | None):
    """Trả (đường dẫn hoặc URL, đuôi file, thông tin probe hoặc None); lỗi nếu mã không hợp lệ."""
    if src is None:
        return None
    if src.kind == "upload":
        with _edit_lock:
            up = _edit_uploads.get(src.ref)
        if not up or not Path(up["path"]).exists():
            raise HTTPException(404, "File tải lên đã hết hạn, hãy tải lại.")
        return up["path"], Path(up["path"]).suffix.lstrip("."), up
    token = src.ref.split("t=")[-1].split("&")[0]            # chấp nhận cả /api/download?t=<mã>
    with _download_lock:
        entry = _download_tokens.get(token)
    if not entry or time.time() - entry[2] > DOWNLOAD_TTL:
        raise HTTPException(404, "Link nguồn đã hết hạn, hãy phân tích lại video.")
    return entry[0], entry[1], None


def _srt_time(sec: float) -> str:
    ms = round(sec * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def _write_srt(path: Path, cues: list, start: float, length: float | None) -> int:
    """Ghi SRT, dời mốc thời gian theo điểm bắt đầu cắt và bỏ dòng nằm ngoài đoạn."""
    lines, n = [], 0
    for cue in cues[:EDIT_MAX_CUES]:
        try:
            s, d, text = float(cue[0]) - start, max(float(cue[1]), 1.0), str(cue[2])
        except (TypeError, ValueError, IndexError):
            continue
        e = s + d
        if e <= 0 or (length is not None and s >= length):
            continue
        s = max(s, 0)
        if length is not None:
            e = min(e, length)
        text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", text).strip()[:300]
        if text and e > s:
            n += 1
            lines.append(f"{n}\n{_srt_time(s)} --> {_srt_time(e)}\n{text}\n")
    path.write_text("\n".join(lines), encoding="utf-8")
    return n


def _public_job(job: dict) -> dict:
    return {**{k: job[k] for k in ("id", "status", "percent", "error", "name", "size")},
            "srt_name": job.get("srt_name"), "stage": job.get("stage"),
            "result": job.get("result"), "files": job.get("files_public")}


def _new_job(kind: str, name: str = "") -> dict:
    jid = uuid.uuid4().hex[:12]
    job_dir = EDIT_DIR / "jobs" / jid
    job_dir.mkdir(parents=True, exist_ok=True)
    job = {"id": jid, "kind": kind, "status": "queued", "percent": 0.0, "error": None, "created": time.time(),
           "name": name, "size": None, "filename": None, "srt_name": None, "stage": "Đang chờ đến lượt...", "dir": job_dir}
    with _edit_lock:
        _edit_jobs[jid] = job
    return job


def _check_cancel(job: dict) -> None:
    if job.get("cancel"):
        raise RuntimeError("Đã huỷ")


def _ffmpeg_in(src: str) -> list:
    """Tuỳ chọn đầu vào cho ffmpeg; nguồn là link thì thêm User-Agent và tự nối lại khi đứt."""
    if str(src).startswith("http"):
        return ["-user_agent", BILIBILI_UA, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
    return []


def _run_proc(job: dict, cmd: list, **kw):
    """Chạy tiến trình con, cho phép huỷ qua job['proc']."""
    proc = subprocess.Popen(cmd, **kw)
    job["proc"] = proc
    return proc
