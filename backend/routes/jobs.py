"""/api/edit/jobs/{id}: xem tiến độ và huỷ (dùng chung cho chỉnh sửa, nhận dạng giọng, lồng tiếng)"""

import re
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException

from backend.services.jobs import EDIT_DIR, _edit_jobs, _edit_lock, _edit_uploads, _public_job, _purge_job, _require_editor
from backend.services.stt import MODELS_DIR


router = APIRouter()


@router.get("/api/edit/jobs/{jid}")
async def api_edit_job(jid: str):
    job = _edit_jobs.get(jid)
    if not job:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return _public_job(job)


@router.delete("/api/edit/jobs/{jid}")
async def api_edit_cancel(jid: str):
    job = _edit_jobs.get(jid)
    if not job:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    job["cancel"] = True
    proc = job.get("proc")
    if proc and proc.poll() is None:
        proc.terminate()
    return {"ok": True}


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


JOB_KINDS = {"dub": "Lồng tiếng", "stt": "Nhận dạng giọng nói", "model": "Tải mô hình", "edit": "Chỉnh sửa"}

UPLOADS_DIR = EDIT_DIR / "uploads"

LOGO_DIR = EDIT_DIR.parent / "logo"

UPLOAD_ID_RE = re.compile(r"^[0-9a-f]{12}$")

MODEL_NAME_RE = re.compile(r"^ggml-[A-Za-z0-9._-]+\.bin$")


def _models() -> list:
    return sorted(MODELS_DIR.glob("ggml-*.bin")) if MODELS_DIR.is_dir() else []


def _logos() -> list:
    return sorted(LOGO_DIR.glob("default.*")) if LOGO_DIR.is_dir() else []


def _entries() -> list:
    """Từng mục dữ liệu trên máy: group (job/upload/tmp/model/logo), id để xoá riêng, nhãn, dung lượng."""
    out = []
    for job in list(_edit_jobs.values()):
        d = job.get("dir")
        out.append({
            "group": "job", "id": job["id"], "label": job.get("name") or "",
            "kind": JOB_KINDS.get(job.get("kind") or "edit", "Chỉnh sửa"),
            "status": job["status"], "created": job.get("created"),
            "size": _dir_size(Path(d)) if d else 0,
        })
    if UPLOADS_DIR.is_dir():
        for f in UPLOADS_DIR.iterdir():
            if f.is_file() and UPLOAD_ID_RE.match(f.stem):
                st = f.stat()
                out.append({"group": "upload", "id": f.stem, "label": f.name, "created": st.st_mtime, "size": st.st_size})
    tmp = _dir_size(EDIT_DIR / "tmp")
    if tmp:
        out.append({"group": "tmp", "id": "all", "label": "File tạm", "size": tmp})
    for f in _models():
        out.append({"group": "model", "id": f.name, "label": f.name, "created": f.stat().st_mtime, "size": f.stat().st_size})
    for f in _logos():
        out.append({"group": "logo", "id": f.name, "label": "Logo mặc định", "created": f.stat().st_mtime, "size": f.stat().st_size})
    out.sort(key=lambda e: e["size"], reverse=True)
    return out


@router.get("/api/data/usage")
async def api_data_usage():
    """Dung lượng file do ứng dụng tạo ra (tác vụ, file tải lên) và mô hình nhận dạng giọng nói, kèm danh sách
    từng mục (`entries`) để giao diện cho xoá riêng từng cái."""
    _require_editor()
    return {
        "jobs": _dir_size(EDIT_DIR / "jobs"),
        "uploads": _dir_size(UPLOADS_DIR),
        "tmp": _dir_size(EDIT_DIR / "tmp"),
        "models": _dir_size(MODELS_DIR),
        "logo": sum(f.stat().st_size for f in _logos()),
        "job_count": len(_edit_jobs),
        "running": sum(1 for j in _edit_jobs.values() if j["status"] in ("queued", "running")),
        "entries": _entries(),
    }


@router.delete("/api/data/items/{group}/{item_id}")
async def api_data_item_delete(group: str, item_id: str):
    """Xoá một mục dữ liệu. Chỉ nhận mã/tên có trong danh sách của /api/data/usage, không nhận đường dẫn tuỳ ý."""
    _require_editor()
    if group == "job":
        job = _edit_jobs.get(item_id)
        if not job:
            raise HTTPException(404, "Không tìm thấy tác vụ")
        if job["status"] in ("queued", "running"):
            job["cancel"] = True
            job["purge"] = job.get("kind") == "dub"     # chỉ tác vụ lồng tiếng tự dọn khi dừng xong
            proc = job.get("proc")
            if proc and proc.poll() is None:
                proc.terminate()
            return {"ok": True, "stopped": True}
        _purge_job(job)
    elif group == "upload":
        if not UPLOAD_ID_RE.match(item_id):
            raise HTTPException(400, "Mã file không hợp lệ")
        for f in UPLOADS_DIR.glob(item_id + ".*"):
            f.unlink(missing_ok=True)
        with _edit_lock:
            _edit_uploads.pop(item_id, None)
    elif group == "tmp":
        shutil.rmtree(EDIT_DIR / "tmp", ignore_errors=True)
    elif group == "model":
        if not MODEL_NAME_RE.match(item_id):
            raise HTTPException(400, "Tên mô hình không hợp lệ")
        (MODELS_DIR / item_id).unlink(missing_ok=True)
    elif group == "logo":
        for f in _logos():
            f.unlink(missing_ok=True)
    else:
        raise HTTPException(404, "Nhóm dữ liệu không hợp lệ")
    return {"ok": True}


@router.delete("/api/data/generated")
async def api_data_clear(everything: bool = False):
    """Xoá file đã tạo (tác vụ, file tải lên, file tạm); bỏ qua tác vụ đang chạy. Giữ nguyên kênh đã lưu và cài đặt.
    Mặc định giữ cả mô hình, logo; `everything=true` xoá luôn hai thứ đó."""
    _require_editor()
    skipped = 0
    for job in list(_edit_jobs.values()):
        if job["status"] in ("queued", "running"):
            skipped += 1
        else:
            _purge_job(job)
    keep = {Path(j["dir"]).name for j in _edit_jobs.values()}
    jobs_dir = EDIT_DIR / "jobs"
    if jobs_dir.is_dir():
        for d in jobs_dir.iterdir():
            if d.name not in keep:
                shutil.rmtree(d, ignore_errors=True)
    if not skipped:
        with _edit_lock:
            _edit_uploads.clear()
        shutil.rmtree(EDIT_DIR / "uploads", ignore_errors=True)
    shutil.rmtree(EDIT_DIR / "tmp", ignore_errors=True)
    if everything:
        for f in _models() + _logos():
            f.unlink(missing_ok=True)
    return {"ok": True, "skipped": skipped}
