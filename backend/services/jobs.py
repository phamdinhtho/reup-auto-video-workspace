"""Hạ tầng dùng chung cho các tác vụ nền chạy ffmpeg (chỉnh sửa, nhận dạng giọng nói, lồng tiếng)."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

from fastapi import HTTPException

from backend.config import BILIBILI_UA, DATA_DIR
from backend.schemas import EditSource
from backend.services.downloads import DOWNLOAD_TTL, _download_lock, _download_tokens, headers_for_url, working_url
from backend.services.store import new_id


# ---------------------------------------------------------------------------
# Chỉnh sửa video bằng ffmpeg (chỉ chạy trên máy cá nhân đã cài ffmpeg): cắt đoạn, ghép hình + tiếng,
# trích âm thanh, gắn phụ đề. Nguồn là video vừa phân tích (tham chiếu bằng mã tải, không nhận URL tuỳ ý)
# hoặc file người dùng tải lên. Đặt EDITOR=0 để tắt.
# ---------------------------------------------------------------------------
FFMPEG = shutil.which("ffmpeg")

FFPROBE = shutil.which("ffprobe")

EDITOR_ENABLED = bool(FFMPEG and FFPROBE) and os.environ.get("EDITOR", "1") == "1"

EDIT_DIR = Path(os.environ.get("EDIT_DIR") or DATA_DIR / "edit")

EDIT_JOB_TTL = 3600

EDIT_UPLOAD_TTL = 6 * 3600

DUB_JOB_TTL = 7 * 24 * 3600                 # tác vụ lồng tiếng giữ 7 ngày để xem lại trong Lịch sử (xoá tay ở Cài đặt)

EDIT_MAX_CUES = 10000

_edit_jobs: dict = {}

_edit_uploads: dict = {}

_edit_lock = threading.Lock()

_edit_slots = threading.Semaphore(2)

_filters_cache: set | None = None


def _require_editor():
    if not EDITOR_ENABLED:
        raise HTTPException(
            503, "Chỉnh sửa video cần cài ffmpeg (và không đặt EDITOR=0)."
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


def _can_burn() -> bool:
    """Đốt phụ đề cứng được: tự vẽ bằng Pillow (không cần libass) hoặc ffmpeg có libass."""
    from backend.services import burnsub
    return burnsub.available() or "subtitles" in _ffmpeg_filters()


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
            if job["status"] in ("done", "error") and now - job["created"] > (DUB_JOB_TTL if job.get("kind") == "dub" else EDIT_JOB_TTL):
                shutil.rmtree(EDIT_DIR / "jobs" / jid, ignore_errors=True)
                del _edit_jobs[jid]
        for uid, up in list(_edit_uploads.items()):
            if now - up["created"] > EDIT_UPLOAD_TTL:
                Path(up["path"]).unlink(missing_ok=True)
                del _edit_uploads[uid]


_UPLOAD_ID = re.compile(r"^[0-9a-f]{12}$")           # đúng dạng new_id(): chặn mã có ký tự đường dẫn


def _recover_upload(uid: str) -> dict | None:
    """Mã tải lên đã mất khỏi bộ nhớ (server khởi động lại, kể cả khi --reload nạp lại vì sửa mã) nhưng file còn trên đĩa:
    dựng lại mục để phiên chỉnh sửa đang mở dùng tiếp, thay vì báo hết hạn. File quá hạn thì coi như đã hết."""
    if not isinstance(uid, str) or not _UPLOAD_ID.match(uid):
        return None
    for p in (EDIT_DIR / "uploads").glob(f"{uid}.*"):
        try:
            if time.time() - p.stat().st_mtime > EDIT_UPLOAD_TTL:
                return None
            info = _probe(str(p))
        except Exception:
            return None
        up = {"path": str(p), "created": time.time(), **info}
        with _edit_lock:
            _edit_uploads[uid] = up
        return up
    return None


def _upload_from_file(src_path: str, display_name: str) -> dict:
    """Đăng ký một file kết quả (mp4) làm nguồn chỉnh sửa như file tải lên; trả thông tin cho frontend."""
    _edit_cleanup()
    uid = new_id()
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
    if src.kind == "library":
        from backend.services import library as lib      # nhập muộn: library không phụ thuộc jobs, tránh vòng
        path, ext = lib.source_path(src.ref, src.track)
        return path, ext, None
    if src.kind == "upload":
        with _edit_lock:
            up = _edit_uploads.get(src.ref)
        if not up:
            up = _recover_upload(src.ref)
        if not up or not Path(up["path"]).exists():
            raise HTTPException(404, "File tải lên đã hết hạn, hãy tải lại.")
        return up["path"], Path(up["path"]).suffix.lstrip("."), up
    token = src.ref.split("t=")[-1].split("&")[0]            # chấp nhận cả /api/download?t=<mã>
    with _download_lock:
        entry = _download_tokens.get(token)
    if not entry or time.time() - entry[2] > DOWNLOAD_TTL:
        raise HTTPException(404, "Link nguồn đã hết hạn, hãy bấm Lấy thông tin lại.")
    return working_url(token, entry[0], entry[3]), entry[1], None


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
            "marked": bool(job.get("marked")), "note": job.get("note"),
            "parts": [{k: x[k] for k in ("n", "name", "size", "start", "end", "duration")} for x in job.get("parts_info") or []] or None,
            "result": job.get("result"), "files": job.get("files_public"), "meta": job.get("meta"),
            "can_resume": _can_resume(job)}


def _can_resume(job: dict) -> bool:
    """Tác vụ lồng tiếng dừng giữa chừng (tạm dừng, huỷ, lỗi) mà đã có lời gốc thì chạy tiếp được."""
    r = job.get("resume") or {}
    return job.get("kind") == "dub" and job.get("status") in ("paused", "error") and bool(r.get("cues")) and Path(job["dir"]).exists()


def _new_job(kind: str, name: str = "") -> dict:
    jid = new_id()
    job_dir = EDIT_DIR / "jobs" / jid
    job_dir.mkdir(parents=True, exist_ok=True)
    job = {"id": jid, "kind": kind, "status": "queued", "percent": 0.0, "error": None, "created": time.time(),
           "name": name, "size": None, "filename": None, "srt_name": None, "stage": "Đang chờ đến lượt...", "dir": job_dir}
    with _edit_lock:
        _edit_jobs[jid] = job
    _save_job(job)
    return job


# Trạng thái tác vụ lưu ở data/edit/jobs/<id>/job.json (thư mục data đóng vai trò cơ sở dữ liệu cục bộ):
# tải lại trang hay khởi động lại server vẫn thấy tác vụ và các file đã xong.
_SAVED_FIELDS = ("id", "kind", "status", "percent", "error", "created", "name", "size", "filename", "srt_name",
                 "stage", "result", "files_public", "meta", "resume", "done_langs")


def _save_job(job: dict) -> None:
    try:
        data = {k: job.get(k) for k in _SAVED_FIELDS}
        data["files"] = {k: [str(p), nm] for k, (p, nm) in (job.get("files") or {}).items()}
        path = Path(job["dir"]) / "job.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass                                    # không lưu được thì tác vụ vẫn chạy bình thường


def _rebase_job_file(p, job_dir: Path) -> Path:
    """Đường dẫn file của tác vụ đã lưu (tuyệt đối). Thư mục dự án/dữ liệu đã đổi chỗ thì file cũ không còn ở đường
    dẫn đó: lấy phần nằm sau thư mục tác vụ (data/edit/jobs/<mã>/...) rồi nối vào thư mục tác vụ hiện tại."""
    path = Path(p)
    if path.exists():
        return path
    parts = path.parts
    if job_dir.name in parts:
        i = len(parts) - 1 - parts[::-1].index(job_dir.name)
        return job_dir.joinpath(*parts[i + 1:])
    return path


def _load_jobs() -> None:
    """Nạp lại các tác vụ đã lưu khi server khởi động; tác vụ đang chạy dở được đánh dấu lỗi nhưng giữ các file đã xong."""
    root = EDIT_DIR / "jobs"
    if not root.is_dir():
        return
    for f in root.glob("*/job.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            job = {k: d.get(k) for k in _SAVED_FIELDS}
            job["files"] = {k: (_rebase_job_file(p, f.parent), nm) for k, (p, nm) in (d.get("files") or {}).items()}
            job["dir"] = f.parent
            if job["id"] != f.parent.name:
                continue
            if job["status"] in ("queued", "running"):
                if (job.get("resume") or {}).get("cues"):
                    job.update(status="paused", error=None, stage="Server đã khởi động lại, có thể chạy tiếp")
                else:
                    job.update(status="error", error="Server đã khởi động lại khi tác vụ đang chạy. Các ngôn ngữ đã xong vẫn tải được.")
                _save_job(job)
            _edit_jobs[job["id"]] = job
        except Exception:
            continue


def _purge_job(job: dict) -> None:
    """Xoá tác vụ và toàn bộ file của nó (thư mục job, gồm job.json)."""
    with _edit_lock:
        _edit_jobs.pop(job["id"], None)
    shutil.rmtree(job["dir"], ignore_errors=True)


def _check_cancel(job: dict) -> None:
    if job.get("cancel"):
        raise RuntimeError("Đã huỷ")


def _ffmpeg_in(src: str) -> list:
    """Tuỳ chọn đầu vào cho ffmpeg; nguồn là link thì thêm User-Agent và tự nối lại khi đứt."""
    if str(src).startswith("http"):
        opts = ["-user_agent", BILIBILI_UA, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
        extra = {k: v for k, v in headers_for_url(str(src)).items() if k.lower() != "user-agent"}
        if extra:   # Referer/Cookie của phiên phân tích (CDN TikTok từ chối nếu thiếu)
            opts += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in extra.items())]
        return opts
    return []


def _run_proc(job: dict, cmd: list, **kw):
    """Chạy tiến trình con, cho phép huỷ qua job['proc']."""
    proc = subprocess.Popen(cmd, **kw)
    job["proc"] = proc
    return proc


if EDITOR_ENABLED:
    _load_jobs()
