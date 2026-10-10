"""/api/dub: trạng thái, tạo tác vụ lồng tiếng, tải kết quả"""

import os
import json
from pathlib import Path
import threading

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from backend.schemas import DubJob, DubResume
from backend.services.dub import DUB_LANGS, DUB_MAX_LANGS, DUB_RATE_LIMIT, DUB_SAMPLES, _list_voices, _pick_voice, _run_dub_job, _synthesize_sample, _tts_installed, _voice_ok
from backend.services.jobs import EDITOR_ENABLED, _edit_jobs, _can_resume, _new_job, _purge_job, _require_editor, _save_job, _resolve_source, _upload_from_file
from backend.services.stt import WHISPER_BIN, _stt_api_configured, _whisper_model_path


router = APIRouter()


@router.get("/api/dub/status")
async def api_dub_status():
    model = _whisper_model_path()
    return {
        "enabled": EDITOR_ENABLED,
        "tts": _tts_installed(),
        "whisper": bool(WHISPER_BIN),
        "model": model.exists(),
        "model_name": os.environ.get("WHISPER_MODEL_NAME", "small"),
        "stt_api": _stt_api_configured(),
        "languages": [{"code": k, "name": v[3]} for k, v in DUB_LANGS.items()],
    }


@router.get("/api/dub/voices")
async def api_dub_voices():
    """Các giọng đọc của edge-tts, gom theo mã ngôn ngữ của dự án."""
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    try:
        voices = await _list_voices()
    except Exception:
        raise HTTPException(502, "Không lấy được danh sách giọng đọc (cần mạng).")
    out = {}
    for lang, (_, locale, _, _) in DUB_LANGS.items():
        prefix = locale.split("-")[0]
        out[lang] = [{"name": v["ShortName"], "locale": v["Locale"], "gender": v["Gender"]}
                     for v in voices if v["Locale"].split("-")[0] == prefix]
    return out


@router.get("/api/dub/sample")
async def api_dub_sample(lang: str, voice: str = "", gender: str = Query("Female", pattern="^(Female|Male)$"),
                         rate: int = Query(0, ge=-DUB_RATE_LIMIT, le=DUB_RATE_LIMIT)):
    """Đọc một câu mẫu để nghe thử giọng (không cần video)."""
    _require_editor()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    if lang not in DUB_LANGS:
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    try:
        voices = await _list_voices()
    except Exception:
        raise HTTPException(502, "Không lấy được danh sách giọng đọc (cần mạng).")
    if voice and not _voice_ok(voices, lang, voice):
        raise HTTPException(400, "Giọng đọc không hợp lệ")
    name = voice or _pick_voice(voices, DUB_LANGS[lang][1], gender)
    if not name:
        raise HTTPException(404, "Không có giọng đọc cho ngôn ngữ này")
    try:
        audio = await _synthesize_sample(DUB_SAMPLES[lang], name, rate)
    except Exception:
        raise HTTPException(502, "Không tạo được giọng đọc mẫu (cần mạng).")
    if not audio:
        raise HTTPException(502, "Không tạo được giọng đọc mẫu.")
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/api/dub/jobs")
async def api_dub_create(req: DubJob):
    _require_editor()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    if not req.langs or len(req.langs) > DUB_MAX_LANGS:
        raise HTTPException(400, f"Chọn từ 1 đến {DUB_MAX_LANGS} ngôn ngữ")
    if any(l not in DUB_LANGS for l in req.langs):
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    if any(k not in DUB_LANGS for k in (req.voices or {})):
        raise HTTPException(400, "Ngôn ngữ của giọng đọc không được hỗ trợ")
    v = _resolve_source(req.video)
    a = _resolve_source(req.audio)
    if not v and not a:
        raise HTTPException(400, "Chưa chọn nguồn")
    music = _resolve_source(req.music)           # nhạc nền (file tải lên); mã hết hạn thì báo lỗi rõ ràng
    if not req.cues and not (_stt_api_configured() or (WHISPER_BIN and _whisper_model_path().exists())):
        raise HTTPException(400, "Video chưa có lời gốc và máy chưa có bộ nhận dạng giọng nói (xem docs/tinh-nang.md, mục Lồng tiếng).")
    if req.meta is not None and len(json.dumps(req.meta, ensure_ascii=False)) > 30000:
        raise HTTPException(400, "Dữ liệu đính kèm quá lớn")
    job = _new_job("dub", req.name)
    job["meta"] = req.meta
    job["resume"] = {"req": req.model_dump(exclude={"video", "audio", "cues", "meta"})}      # để chạy tiếp được sau khi tạm dừng
    _save_job(job)
    threading.Thread(target=_run_dub_job, args=(job["id"], req, v, a, False, music), daemon=True).start()
    return {"id": job["id"]}


@router.post("/api/dub/jobs/{jid}/files/{key}/as-source")
async def api_dub_as_source(jid: str, key: str):
    """Đăng ký file kết quả (mp4) làm nguồn của tab Chỉnh sửa, trả thông tin như khi tải file lên."""
    _require_editor()
    job = _edit_jobs.get(jid)
    entry = (job or {}).get("files", {}).get(key) if job else None
    if not job or job["status"] != "done" or not entry or Path(entry[0]).suffix != ".mp4" or not Path(entry[0]).exists():
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    try:
        return await run_in_threadpool(_upload_from_file, entry[0], entry[1])
    except Exception as e:
        raise HTTPException(422, str(e)[:200])


@router.get("/api/dub/jobs/{jid}/files/{key}")
async def api_dub_file(jid: str, key: str):
    job = _edit_jobs.get(jid)
    entry = (job or {}).get("files", {}).get(key) if job else None
    if not job or not entry or not Path(entry[0]).exists():            # file đã xong từng ngôn ngữ tải được ngay, không cần chờ cả tác vụ
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    return FileResponse(entry[0], filename=entry[1])


@router.delete("/api/dub/jobs/{jid}")
async def api_dub_delete(jid: str):
    """Dừng (nếu đang chạy) và xoá tác vụ cùng toàn bộ file đã tạo."""
    _require_editor()
    job = _edit_jobs.get(jid)
    if not job or job.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if job["status"] in ("queued", "running"):
        job["cancel"] = True
        job["purge"] = True                      # luồng nền tự dọn khi dừng xong
        proc = job.get("proc")
        if proc and proc.poll() is None:
            proc.terminate()
    else:
        _purge_job(job)
    return {"ok": True}


@router.get("/api/dub/jobs")
async def api_dub_list():
    """Lịch sử quy trình lồng tiếng (mới nhất trước): lấy từ các tác vụ còn lưu ở data/edit/jobs."""
    _require_editor()
    out = []
    for j in _edit_jobs.values():
        if j.get("kind") != "dub":
            continue
        meta = j.get("meta") or {}
        res = j.get("result") or {}
        out.append({
            "id": j["id"], "can_resume": _can_resume(j), "status": j["status"], "error": j.get("error"), "created": j["created"], "name": j.get("name"),
            "url": meta.get("url"), "platform": meta.get("platform"), "title": meta.get("titleVi") or meta.get("title"),
            "langs": len(res.get("langs") or []), "has_video": bool(res.get("has_video")),
        })
    out.sort(key=lambda x: x["created"], reverse=True)
    return {"items": out}


@router.post("/api/dub/jobs/{jid}/pause")
async def api_dub_pause(jid: str):
    """Tạm dừng: dừng xử lý ngay, giữ các ngôn ngữ đã xong và lời gốc để chạy tiếp (kể cả hôm khác)."""
    _require_editor()
    job = _edit_jobs.get(jid)
    if not job or job.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if job["status"] not in ("queued", "running"):
        raise HTTPException(400, "Tác vụ không còn chạy")
    job["pause"] = True
    job["cancel"] = True
    proc = job.get("proc")
    if proc and proc.poll() is None:
        proc.terminate()
    return {"ok": True}


@router.post("/api/dub/jobs/{jid}/resume")
async def api_dub_resume(jid: str, body: DubResume):
    """Chạy tiếp tác vụ đã dừng: bỏ qua nhận dạng giọng nói và các ngôn ngữ đã xong."""
    _require_editor()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    job = _edit_jobs.get(jid)
    if not job or job.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if not _can_resume(job):
        raise HTTPException(400, "Tác vụ này không chạy tiếp được (chưa có lời gốc hoặc đã xong)")
    v = _resolve_source(body.video)
    a = _resolve_source(body.audio)
    if not v and not a:
        raise HTTPException(400, "Chưa chọn nguồn")
    saved = job["resume"]
    req = DubJob(**{**saved["req"], "cues": saved["cues"], "src_lang": saved.get("src_lang"),
                    "video": body.video, "audio": body.audio, "meta": job.get("meta")})
    music = _resolve_source(req.music)           # nhạc nền đã chọn lúc tạo (lưu trong tác vụ); hết hạn thì phải tải lại
    job.update(status="queued", error=None, cancel=False, pause=False, purge=False, stage="Đang chờ đến lượt...")
    job.pop("proc", None)
    _save_job(job)
    threading.Thread(target=_run_dub_job, args=(jid, req, v, a, True, music), daemon=True).start()
    return {"id": jid}
