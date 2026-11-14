"""/api/edit: trạng thái, tải file lên, tạo tác vụ chỉnh sửa, tải kết quả"""

import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time

from fastapi import APIRouter, HTTPException, Query, Request as HTTPRequest
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from backend.dung_video.models.chinh_sua import ComposeJob, DetectRegions, EditJob, TrackObject, WatermarkText
from backend.phu_de.services.nhan_dien_vung import tim_vung_logo_phu_de
from backend.giong_noi.services.long_tieng import srt_locale
from backend.dung_video.services import theo_vat_the, thu_vien_logo
from backend.dung_video.services.bien_tap import EDIT_IMAGE_EXTS, EDIT_UPLOAD_EXTS, EDIT_UPLOAD_MAX, _build_compose, _build_ffmpeg, _co_the_dot_phu_de, _run_edit_job, chuan_bi_vung_dong, edit_params, vung_dong
from backend.phu_de.services import dot_phu_de
from backend.kho_video.services import ban_xem_h264 as ban_xem, kho as lib
from backend.shared.tac_vu.co_so_tac_vu import _don_dep_tac_vu, _cac_tac_vu, _khoa_bien_tap, _cac_tep_tai_len, _lay_bo_loc_ffmpeg, _do_file, _yeu_cau_bien_tap, _giai_nguon, _dang_ky_tep_ket_qua, _ghi_srt
from backend.shared.constants.cau_hinh import CO_BIEN_TAP, THU_MUC_BIEN_TAP
from backend.database.luu_tru import tao_ma_moi


router = APIRouter()


@router.get("/api/edit/status")
async def api_edit_status():
    return {
        "enabled": CO_BIEN_TAP,
        "burn": CO_BIEN_TAP and _co_the_dot_phu_de(),   # đốt phụ đề: tự vẽ bằng Pillow hoặc libass của ffmpeg
        "burn_engine": ("overlay" if dot_phu_de.available() else "libass" if "subtitles" in _lay_bo_loc_ffmpeg() else None) if CO_BIEN_TAP else None,
        "burn_fonts": dot_phu_de.available_fonts() if CO_BIEN_TAP else [],
        "burn_fonts_thieu_dau": dot_phu_de.font_thieu_dau() if CO_BIEN_TAP and dot_phu_de.available() else [],   # chữ có dấu tiếng Việt sẽ vẽ bằng font khác
        "track": theo_vat_the.trang_thai() if CO_BIEN_TAP else None,   # bộ theo dõi vật thể: vit (chính xác, cần file mô hình) hay chỉ bản dự phòng
    }


@router.post("/api/edit/upload")
async def api_edit_upload(request: HTTPRequest, name: str = Query("video", max_length=200)):
    _yeu_cau_bien_tap()
    ext = Path(name).suffix.lower()
    if ext not in EDIT_UPLOAD_EXTS | EDIT_IMAGE_EXTS:
        raise HTTPException(400, "Định dạng file chưa được hỗ trợ")
    _don_dep_tac_vu()
    uid = tao_ma_moi()
    path = THU_MUC_BIEN_TAP / "uploads" / f"{uid}{ext}"
    path.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with open(path, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > EDIT_UPLOAD_MAX:
                    raise HTTPException(413, "File quá lớn (tối đa 2 GB)")
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, "File rỗng")
        info = await run_in_threadpool(_do_file, str(path))
    except HTTPException:
        path.unlink(missing_ok=True)
        raise
    except Exception as e:
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(e)[:200])
    with _khoa_bien_tap:
        _cac_tep_tai_len[uid] = {"path": str(path), "created": time.time(), **info}
    return {"id": uid, "name": Path(name).name[:200], "size": size, **info}


# ----- Logo mặc định: tải lên một lần, lần sau dùng lại không hỏi -----
LOGO_DIR = THU_MUC_BIEN_TAP.parent / "logo"

LOGO_MAX = 10 * 1024 * 1024


def _saved_logo() -> Path | None:
    return next((p for p in sorted(LOGO_DIR.glob("default.*")) if p.suffix.lower() in EDIT_IMAGE_EXTS), None)


@router.get("/api/edit/logo")
async def api_logo_status():
    return {"exists": bool(CO_BIEN_TAP and _saved_logo())}


@router.post("/api/edit/logo")
async def api_logo_save(request: HTTPRequest, name: str = Query("logo.png", max_length=200)):
    _yeu_cau_bien_tap()
    ext = Path(name).suffix.lower()
    if ext not in EDIT_IMAGE_EXTS:
        raise HTTPException(400, "Logo phải là ảnh png, jpg hoặc webp")
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LOGO_DIR / f"tmp{ext}"
    size = 0
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > LOGO_MAX:
                    raise HTTPException(413, "Logo quá lớn (tối đa 10 MB)")
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, "File rỗng")
        info = await run_in_threadpool(_do_file, str(tmp))
        if not info.get("has_video") or not info.get("width") or not info.get("height"):
            raise HTTPException(400, "File không phải ảnh hợp lệ")
    except HTTPException:
        tmp.unlink(missing_ok=True)
        raise
    except Exception as e:
        tmp.unlink(missing_ok=True)
        raise HTTPException(422, str(e)[:200])
    for old in LOGO_DIR.glob("default.*"):
        old.unlink(missing_ok=True)
    os.replace(tmp, LOGO_DIR / f"default{ext}")
    return {"exists": True}


@router.delete("/api/edit/logo")
async def api_logo_delete():
    for old in LOGO_DIR.glob("default.*"):
        old.unlink(missing_ok=True)
    return {"exists": False}


@router.get("/api/edit/logo/file")
async def api_logo_file():
    path = _saved_logo()
    if not CO_BIEN_TAP or not path:
        raise HTTPException(404, "Chưa lưu logo")
    return FileResponse(path)


# ----- Thư viện logo: tải lên nhiều logo, mỗi quy trình chọn logo riêng (xem dung_video/services/thu_vien_logo.py) -----
@router.get("/api/edit/logos")
async def api_thu_vien_logo():
    return {"logos": await run_in_threadpool(thu_vien_logo.danh_sach)}


@router.post("/api/edit/logos")
async def api_them_logo(request: HTTPRequest, name: str = Query("logo.png", max_length=200)):
    """Nhận ảnh nguyên bản trong thân yêu cầu (không multipart). Đủ lớn thì dừng sớm."""
    _yeu_cau_bien_tap()
    du_lieu = bytearray()
    async for manh in request.stream():
        du_lieu += manh
        if len(du_lieu) > thu_vien_logo.TOI_DA_BYTE:
            raise HTTPException(413, "Logo quá lớn (tối đa 10 MB).")
    return await run_in_threadpool(thu_vien_logo.luu, bytes(du_lieu), name)


@router.get("/api/edit/logos/{ma}/file")
async def api_logo_thu_vien_file(ma: str):
    f = thu_vien_logo.duong_dan(ma)
    if f is None:
        raise HTTPException(404, "Không tìm thấy logo")
    return FileResponse(f, media_type="image/png", headers={"Cache-Control": "public, max-age=31536000, immutable"})   # mã theo nội dung nên không bao giờ đổi


@router.delete("/api/edit/logos/{ma}")
async def api_xoa_logo_thu_vien(ma: str):
    return await run_in_threadpool(thu_vien_logo.xoa, ma)


@router.post("/api/edit/logo/use")
async def api_logo_use():
    """Đăng ký logo đã lưu làm nguồn (như file tải lên) để dùng trong tác vụ chỉnh sửa."""
    _yeu_cau_bien_tap()
    path = _saved_logo()
    if not path:
        raise HTTPException(404, "Chưa lưu logo")
    _don_dep_tac_vu()
    uid = tao_ma_moi()
    dst = THU_MUC_BIEN_TAP / "uploads" / f"{uid}{path.suffix.lower()}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dst)
    with _khoa_bien_tap:
        _cac_tep_tai_len[uid] = {"path": str(dst), "created": time.time()}
    return {"id": uid}


@router.post("/api/edit/jobs")
async def api_edit_create(req: EditJob):
    _yeu_cau_bien_tap()
    if req.start < 0 or (req.end is not None and req.end <= req.start):
        raise HTTPException(400, "Khoảng cắt không hợp lệ")
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", req.name).strip("._")[:150] or "video"
    if req.output == "srt":
        # Chỉ xuất file phụ đề (có thể cắt theo khoảng thời gian), không dùng ffmpeg và không cần nguồn video
        if not req.subtitles:
            raise HTTPException(400, "Chưa có phụ đề để xuất")
        _don_dep_tac_vu()
        jid = tao_ma_moi()
        job_dir = THU_MUC_BIEN_TAP / "jobs" / jid
        job_dir.mkdir(parents=True, exist_ok=True)
        span = (req.end - req.start) if req.end is not None else None
        if _ghi_srt(job_dir / "subs.srt", req.subtitles.cues, req.start, span) == 0:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(400, "Không có dòng phụ đề nào nằm trong đoạn đã chọn")
        lang = srt_locale(re.sub(r"[^A-Za-z-]", "", req.subtitles.lang)[:8] or "vi", req.subtitles.facebook_name)
        with _khoa_bien_tap:
            _cac_tac_vu[jid] = {"id": jid, "status": "done", "percent": 100.0, "error": None, "created": time.time(),
                               "name": f"{base}.{lang}.srt", "size": (job_dir / "subs.srt").stat().st_size,
                               "filename": "subs.srt", "srt_name": None}
        return {"id": jid}
    v = _giai_nguon(req.video)
    a = _giai_nguon(req.audio)
    length = (req.end - req.start) if req.end is not None else (
        (req.duration - req.start) if req.duration and req.duration > req.start else None
    )
    width = height = None
    if req.logo and v and req.logo.source.kind != "upload":
        raise HTTPException(400, "Logo phải là ảnh tải lên")
    burn_sub = bool(req.subtitles and req.subtitles.mode == "burn")
    if (req.logo or req.regions or burn_sub or req.watermark or req.format != "original") and v:
        vinfo = v[2]
        if vinfo is None:                                   # nguồn là link: hỏi ffprobe để biết chiều rộng hình
            try:
                vinfo = await run_in_threadpool(_do_file, v[0])
            except Exception:
                vinfo = {}
        width, height = vinfo.get("width"), vinfo.get("height")
    # Vùng che theo vật thể hoặc tái tạo (inpaint) không làm bằng bộ lọc ffmpeg được: một bước riêng dựng file trung gian TRƯỚC, ffmpeg chính lấy nó làm nguồn
    if req.output == "mp4" and v and vung_dong(req.regions) and (v[2] is not None and not v[2].get("has_video")):
        raise HTTPException(400, "Nguồn không có hình để che vùng")
    _don_dep_tac_vu()
    jid = tao_ma_moi()
    job_dir = THU_MUC_BIEN_TAP / "jobs" / jid
    job_dir.mkdir(parents=True, exist_ok=True)
    req_chinh, pre, buoc_truoc = chuan_bi_vung_dong(req, v, a, job_dir, length)     # vùng theo vật thể / inpaint: bước riêng dựng file trung gian TRƯỚC ffmpeg chính
    try:
        cmd = await run_in_threadpool(_build_ffmpeg, job_dir, req_chinh, v, a, length, width, height, pre)   # vẽ phụ đề có thể mất vài giây
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    job = {"id": jid, "status": "queued", "percent": 0.0, "error": None, "created": time.time(),
           "name": f"{base}.{req.output}", "size": None, "filename": None,
           "srt_name": f"{base}.{srt_locale(re.sub(r'[^A-Za-z-]', '', req.subtitles.lang)[:8] or 'vi', req.subtitles.facebook_name)}.srt"
           if req.subtitles and req.subtitles.mode == "file" else None}
    if req.split_seconds and req.output == "mp4":
        job["split"] = True            # ffmpeg ra part_NNN.mp4; editor._finalize_parts gói zip và ghi parts_info
    if req.video and req.video.kind == "library":
        # Nguồn từ Kho: khi xuất xong thì đánh dấu mục "đã chỉnh sửa" và lưu thông số để mở lại thấy lại (editor.py)
        job["lib_edit"] = {"item_id": req.video.ref, "params": edit_params(req), "save": req.save_to_library,
                           "duration": length or req.duration}
    elif req.mark_item and lib.get_item(req.mark_item):
        job["mark_item"] = req.mark_item       # nguồn là file tải lên sinh ra từ mục Kho này (tab Quy trình): chỉ đánh dấu bước Chỉnh sửa
    with _khoa_bien_tap:
        _cac_tac_vu[jid] = job
    threading.Thread(target=_run_edit_job, args=(jid, cmd, job_dir, length, buoc_truoc), daemon=True).start()
    return {"id": jid}


@router.post("/api/edit/track")
async def api_edit_track(req: TrackObject):
    """Theo dõi vật thể người dùng khoanh ở giây `t` cho tới hết video (hoặc tới khi mất vật thể, ra khỏi khung hình, đổi cảnh). Tác vụ nền: tiến độ và huỷ qua
    `/api/edit/jobs/{id}`, kết quả ở `result` = {keyframes: [[giây, x, y, w, h]], tracker, start, end, stopped, weak, warnings}."""
    _yeu_cau_bien_tap()
    try:
        import cv2, numpy  # noqa: F401
    except ImportError:
        raise HTTPException(503, "Theo dõi vật thể cần opencv và numpy, hãy chạy: pip install -r requirements-local.txt")
    src = _giai_nguon(req.video)
    if src is None:
        raise HTTPException(400, "Chưa chọn nguồn video")
    info = src[2]
    if info is None:                                        # nguồn là link / mục Kho: hỏi ffprobe
        try:
            info = await run_in_threadpool(_do_file, src[0])
        except Exception:
            raise HTTPException(422, "Không đọc được video nguồn")
    if not info.get("has_video"):
        raise HTTPException(400, "Nguồn không có hình")
    thoi_luong = info.get("duration")
    if thoi_luong and req.t >= thoi_luong - 0.3:
        raise HTTPException(400, "Vị trí đã chọn là cuối video, không còn gì để theo dõi. Hãy tua về trước rồi khoanh vật thể.")
    if req.until is not None and req.until <= req.t + 0.3:
        raise HTTPException(400, "Điểm dừng phải sau vị trí đã chọn")
    _don_dep_tac_vu()
    jid = tao_ma_moi()
    tac_vu = {"id": jid, "kind": "track", "status": "queued", "percent": 0.0, "error": None, "created": time.time(), "name": "Theo dõi vật thể",
              "size": None, "stage": None, "result": None, "dir": str(THU_MUC_BIEN_TAP / "jobs" / jid)}   # `dir` chưa tồn tại: _xoa_tac_vu cần khoá này, rmtree bỏ qua lỗi
    with _khoa_bien_tap:
        _cac_tac_vu[jid] = tac_vu
    threading.Thread(target=theo_vat_the.chay_tac_vu, args=(tac_vu, src[0], (req.x, req.y, req.w, req.h), req.t, req.until, thoi_luong), daemon=True).start()
    return {"id": jid}


@router.post("/api/edit/watermark/preview")
async def api_edit_watermark_preview(req: WatermarkText):
    """Ảnh PNG của chữ watermark (cùng bản vẽ dùng khi xuất) để hiện xem trước trong trình chỉnh sửa."""
    _yeu_cau_bien_tap()
    if not dot_phu_de.available():
        raise HTTPException(400, "Watermark chữ cần Pillow (pip install -r requirements-local.txt).")
    with tempfile.TemporaryDirectory() as d:
        try:
            png = await run_in_threadpool(dot_phu_de.render_text_image, req.text, req.font, req.color, req.outline_color,
                                          req.outline, req.bold, Path(d) / "wm.png")
        except RuntimeError as e:
            raise HTTPException(400, str(e))
        data = png.read_bytes()
    return Response(data, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/api/edit/detect-regions")
async def api_edit_detect_regions(req: DetectRegions):
    """Đoán vị trí logo / phụ đề cứng từ vài khung hình mẫu; chỉ là gợi ý để người dùng chỉnh lại."""
    _yeu_cau_bien_tap()
    src = _giai_nguon(req.video)
    info = src[2]
    if info is None:                                        # nguồn là link: hỏi ffprobe
        try:
            info = await run_in_threadpool(_do_file, src[0])
        except Exception:
            raise HTTPException(422, "Không đọc được video nguồn")
    if not info.get("has_video"):
        raise HTTPException(400, "Nguồn không có hình")
    try:
        found = await run_in_threadpool(tim_vung_logo_phu_de, src[0], info.get("duration") or 0, info.get("width") or 0, info.get("height") or 0)
    except ImportError:
        raise HTTPException(503, "Thiếu thư viện numpy, hãy chạy: pip install -r requirements-local.txt")
    return {"regions": found}


@router.post("/api/edit/compose")
async def api_edit_compose(req: ComposeJob):
    """Ghép nhiều clip hình (tắt tiếng) và đặt âm thanh từ nguồn khác (ví dụ bản dịch tiếng Việt)."""
    _yeu_cau_bien_tap()
    clips = [_giai_nguon(c) for c in req.clips]
    audio = _giai_nguon(req.audio)
    music = _giai_nguon(req.music) if req.music else None     # nhạc nền (file tải lên); mã hết hạn thì báo lỗi rõ ràng
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", req.name).strip("._")[:150] or "video"
    _don_dep_tac_vu()
    jid = tao_ma_moi()
    job_dir = THU_MUC_BIEN_TAP / "jobs" / jid
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        cmd, length, report = await run_in_threadpool(_build_compose, job_dir, req, clips, audio, music)
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(422, str(e)[:200])
    job = {"id": jid, "status": "queued", "percent": 0.0, "error": None, "created": time.time(),
           "name": f"{base}.mp4", "size": None, "filename": None, "srt_name": None}
    with _khoa_bien_tap:
        _cac_tac_vu[jid] = job
    threading.Thread(target=_run_edit_job, args=(jid, cmd, job_dir, length), daemon=True).start()
    return {"id": jid, **report}


@router.post("/api/edit/jobs/{jid}/as-source")
async def api_edit_job_as_source(jid: str):
    """Dùng kết quả mp4 của một tác vụ chỉnh sửa/ghép làm nguồn cho lần chỉnh sửa tiếp."""
    _yeu_cau_bien_tap()
    job = _cac_tac_vu.get(jid)
    path = THU_MUC_BIEN_TAP / "jobs" / jid / (job or {}).get("filename", "x") if job else None
    if not job or job["status"] != "done" or not path or path.suffix != ".mp4" or not path.exists():
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    try:
        return await run_in_threadpool(_dang_ky_tep_ket_qua, str(path), job["name"])
    except Exception as e:
        raise HTTPException(422, str(e)[:200])


@router.get("/api/edit/jobs/{jid}/file")
async def api_edit_file(jid: str, web: int = Query(0, ge=0, le=1)):
    """web=1: bản H.264 để xem trong trình duyệt khi hình gốc là HEVC/AV1 (xem kho_video/services/ban_xem_h264.py)."""
    job = _cac_tac_vu.get(jid)
    if not job or job["status"] != "done":
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    path = THU_MUC_BIEN_TAP / "jobs" / jid / job["filename"]
    if not path.exists():
        raise HTTPException(404, "File đã bị xoá")
    if web:
        return FileResponse(await run_in_threadpool(ban_xem.tao_ban_xem_h264, path))
    return FileResponse(path, filename=job["name"])


@router.get("/api/edit/jobs/{jid}/part/{n}")
async def api_edit_part(jid: str, n: int):
    """Một phần của lần xuất chia phần (n tính từ 1)."""
    job = _cac_tac_vu.get(jid)
    parts = (job or {}).get("parts_info") or []
    if not job or job["status"] != "done" or not 1 <= n <= len(parts):
        raise HTTPException(404, "Không có phần này hoặc đã hết hạn")
    x = parts[n - 1]
    path = THU_MUC_BIEN_TAP / "jobs" / jid / x["file"]
    if not path.is_file():
        raise HTTPException(404, "File đã bị xoá")
    return FileResponse(path, filename=x["name"])


@router.get("/api/edit/jobs/{jid}/subtitles")
async def api_edit_subtitles(jid: str):
    job = _cac_tac_vu.get(jid)
    path = THU_MUC_BIEN_TAP / "jobs" / jid / "subs.srt"
    if not job or not job.get("srt_name") or not path.exists():
        raise HTTPException(404, "Không có file phụ đề")
    return FileResponse(path, filename=job["srt_name"], media_type="application/x-subrip")
