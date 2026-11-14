"""/api/dub: trạng thái, tạo tác vụ lồng tiếng, tải kết quả"""

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from backend.giong_noi.models.long_tieng import DocThuVanBan, DubJob, DubResume
from backend.giong_noi.services.long_tieng import DUB_LANGS, DUB_RATE_LIMIT, DUB_SAMPLES, _list_voices, _pick_voice, _synthesize_sample, _tts_installed, _voice_ok, create_dub_job, start_dub_thread
from backend.giong_noi.services import doc_thu
from backend.shared.tac_vu.co_so_tac_vu import _cac_tac_vu, _co_the_tiep_tuc, _xoa_tac_vu, _yeu_cau_bien_tap, _luu_tac_vu, _giai_nguon, _dang_ky_tep_ket_qua
from backend.shared.constants.cau_hinh import CO_BIEN_TAP
from backend.giong_noi.services import giong_vieneu
from backend.kho_video.services import ban_xem_h264 as ban_xem
from backend.giong_noi.services.nhan_dang_giong import WHISPER_BIN, _stt_api_configured, _whisper_model_path


bo_dinh_tuyen = APIRouter()


@bo_dinh_tuyen.get("/api/dub/status")
async def lay_trang_thai_long_tieng():
    mo_hinh = _whisper_model_path()
    return {
        "enabled": CO_BIEN_TAP,
        "tts": _tts_installed(),
        "whisper": bool(WHISPER_BIN),
        "model": mo_hinh.exists(),
        "model_name": os.environ.get("WHISPER_MODEL_NAME", "small"),
        "stt_api": _stt_api_configured(),
        "vieneu": giong_vieneu.san_sang(),
        "languages": [{"code": k, "name": v[3]} for k, v in DUB_LANGS.items()],
    }


@bo_dinh_tuyen.get("/api/dub/voices")
async def liet_ke_giong_doc():
    """Các giọng đọc của edge-tts (cộng giọng VieNeu cho tiếng Việt khi đã cấu hình), gom theo mã ngôn ngữ của dự án."""
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    try:
        cac_giong = await _list_voices()
    except Exception:
        raise HTTPException(502, "Không lấy được danh sách giọng đọc (cần mạng).")
    ket_qua = {}
    for ma_ngon_ngu, (_, ma_khu_vuc, _, _) in DUB_LANGS.items():
        tien_to = ma_khu_vuc.split("-")[0]
        ket_qua[ma_ngon_ngu] = [{"name": giong["ShortName"], "locale": giong["Locale"], "gender": giong["Gender"]}
                               for giong in cac_giong if giong["Locale"].split("-")[0] == tien_to]
    ket_qua["vi"] = giong_vieneu.danh_sach_catalog() + ket_qua.get("vi", [])
    for ma_ngon_ngu, (_, ma_khu_vuc, _, _) in DUB_LANGS.items():
        # `default`: giọng mà tác vụ lồng tiếng dùng khi người dùng không chọn riêng (cùng _pick_voice), để giao diện ghi tên
        giong_mac_dinh = {gioi_tinh: _pick_voice(cac_giong, ma_khu_vuc, gioi_tinh) for gioi_tinh in ("Female", "Male")}
        for giong in ket_qua[ma_ngon_ngu]:
            giong["default"] = giong_mac_dinh.get(giong["gender"]) == giong["name"]
    return ket_qua


@bo_dinh_tuyen.get("/api/dub/sample")
async def tao_mau_giong(ngon_ngu: str = Query(..., alias="lang"), ten_giong: str = Query("", alias="voice"),
                        gioi_tinh: str = Query("Female", alias="gender", pattern="^(Female|Male)$"),
                        toc_do: int = Query(0, alias="rate", ge=-DUB_RATE_LIMIT, le=DUB_RATE_LIMIT)):
    """Đọc một câu mẫu để nghe thử giọng (không cần video)."""
    _yeu_cau_bien_tap()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    if ngon_ngu not in DUB_LANGS:
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    try:
        cac_giong = await _list_voices()
    except Exception:
        raise HTTPException(502, "Không lấy được danh sách giọng đọc (cần mạng).")
    if ten_giong and not _voice_ok(cac_giong, ngon_ngu, ten_giong):
        raise HTTPException(400, "Giọng đọc không hợp lệ")
    ten_duoc_chon = ten_giong or _pick_voice(cac_giong, DUB_LANGS[ngon_ngu][1], gioi_tinh)
    if not ten_duoc_chon:
        raise HTTPException(404, "Không có giọng đọc cho ngôn ngữ này")
    try:
        am_thanh = await _synthesize_sample(DUB_SAMPLES[ngon_ngu], ten_duoc_chon, toc_do)
    except giong_vieneu.KhongSanSang as loi:
        raise HTTPException(502, str(loi))
    except Exception:
        raise HTTPException(502, "Không tạo được giọng đọc mẫu (cần mạng).")
    if not am_thanh:
        raise HTTPException(502, "Không tạo được giọng đọc mẫu.")
    loai_am_thanh = "audio/wav" if am_thanh[:4] == b"RIFF" else "audio/mpeg"
    return Response(am_thanh, media_type=loai_am_thanh, headers={"Cache-Control": "no-store"})


@bo_dinh_tuyen.post("/api/dub/sample")
async def doc_thu_van_ban(yeu_cau: DocThuVanBan):
    """Nghe thử giọng đọc bằng văn bản của người dùng (dán vài dòng lời thoại): mỗi dòng đọc riêng như lúc lồng tiếng, ghép thành một file wav.
    Số thứ tự dòng và mốc thời gian .srt tự bỏ; chỉ đọc các dòng đầu (`doc_thu.TOI_DA_KY_TU`), header `X-Doc-Dong: <đã đọc>/<tổng>` cho giao diện báo phần bị cắt."""
    _yeu_cau_bien_tap()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    if yeu_cau.lang not in DUB_LANGS:
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    cac_dong, tong = doc_thu.chuan_bi_van_ban(yeu_cau.text)
    if not cac_dong:
        raise HTTPException(400, "Văn bản không có chữ nào để đọc (số thứ tự dòng và mốc thời gian .srt được bỏ qua).")
    try:
        cac_giong = await _list_voices()
    except Exception:
        raise HTTPException(502, "Không lấy được danh sách giọng đọc (cần mạng).")
    if yeu_cau.voice and not _voice_ok(cac_giong, yeu_cau.lang, yeu_cau.voice):
        raise HTTPException(400, "Giọng đọc không hợp lệ")
    ten_giong = yeu_cau.voice or _pick_voice(cac_giong, DUB_LANGS[yeu_cau.lang][1], yeu_cau.gender)
    if not ten_giong:
        raise HTTPException(404, "Không có giọng đọc cho ngôn ngữ này")
    try:
        am_thanh, so_doc = await doc_thu.doc_thu(cac_dong, ten_giong, yeu_cau.rate)
    except RuntimeError as loi:
        raise HTTPException(502, str(loi))
    return Response(am_thanh, media_type="audio/wav", headers={"Cache-Control": "no-store", "X-Doc-Dong": f"{so_doc}/{tong}"})


@bo_dinh_tuyen.post("/api/dub/jobs")
async def tao_tac_vu_long_tieng(yeu_cau: DubJob):
    return {"id": create_dub_job(yeu_cau)}


@bo_dinh_tuyen.post("/api/dub/jobs/{ma_tac_vu}/files/{khoa_tep}/as-source")
async def dang_ky_tep_lam_nguon(ma_tac_vu: str, khoa_tep: str):
    """Đăng ký file kết quả (mp4) làm nguồn của tab Chỉnh sửa, trả thông tin như khi tải file lên."""
    _yeu_cau_bien_tap()
    tac_vu = _cac_tac_vu.get(ma_tac_vu)
    muc_tep = (tac_vu or {}).get("files", {}).get(khoa_tep) if tac_vu else None
    if not tac_vu or tac_vu["status"] != "done" or not muc_tep or Path(muc_tep[0]).suffix != ".mp4" or not Path(muc_tep[0]).exists():
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    try:
        return await run_in_threadpool(_dang_ky_tep_ket_qua, muc_tep[0], muc_tep[1])
    except Exception as loi:
        raise HTTPException(422, str(loi)[:200])


@bo_dinh_tuyen.get("/api/dub/jobs/{ma_tac_vu}/files/{khoa_tep}")
async def tai_tep_ket_qua(ma_tac_vu: str, khoa_tep: str, xem_tren_web: int = Query(0, alias="web", ge=0, le=1)):
    """web=1: bản H.264 để xem trong trình duyệt khi hình gốc là HEVC/AV1 (xem kho_video/services/ban_xem_h264.py)."""
    tac_vu = _cac_tac_vu.get(ma_tac_vu)
    muc_tep = (tac_vu or {}).get("files", {}).get(khoa_tep) if tac_vu else None
    if not tac_vu or not muc_tep or not Path(muc_tep[0]).exists():
        raise HTTPException(404, "File chưa sẵn sàng hoặc đã hết hạn")
    if xem_tren_web:
        return FileResponse(await run_in_threadpool(ban_xem.tao_ban_xem_h264, Path(muc_tep[0])))
    return FileResponse(muc_tep[0], filename=muc_tep[1])


@bo_dinh_tuyen.delete("/api/dub/jobs/{ma_tac_vu}")
async def xoa_tac_vu_long_tieng(ma_tac_vu: str):
    """Dừng (nếu đang chạy) và xoá tác vụ cùng toàn bộ file đã tạo."""
    _yeu_cau_bien_tap()
    tac_vu = _cac_tac_vu.get(ma_tac_vu)
    if not tac_vu or tac_vu.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if tac_vu["status"] in ("queued", "running"):
        tac_vu["cancel"] = True
        tac_vu["purge"] = True
        tien_trinh = tac_vu.get("proc")
        if tien_trinh and tien_trinh.poll() is None:
            tien_trinh.terminate()
    else:
        _xoa_tac_vu(tac_vu)
    return {"ok": True}


@bo_dinh_tuyen.get("/api/dub/jobs")
async def liet_ke_tac_vu_long_tieng():
    """Lịch sử quy trình lồng tiếng (mới nhất trước): lấy từ các tác vụ còn lưu ở data/edit/jobs."""
    _yeu_cau_bien_tap()
    cac_tac_vu = []
    for tac_vu in _cac_tac_vu.values():
        if tac_vu.get("kind") != "dub":
            continue
        thong_tin = tac_vu.get("meta") or {}
        ket_qua = tac_vu.get("result") or {}
        cac_tac_vu.append({
            "id": tac_vu["id"], "can_resume": _co_the_tiep_tuc(tac_vu), "status": tac_vu["status"], "error": tac_vu.get("error"), "created": tac_vu["created"], "name": tac_vu.get("name"),
            "url": thong_tin.get("url"), "platform": thong_tin.get("platform"), "title": thong_tin.get("titleVi") or thong_tin.get("title"),
            "langs": len(ket_qua.get("langs") or []), "has_video": bool(ket_qua.get("has_video")),
        })
    cac_tac_vu.sort(key=lambda tac_vu: tac_vu["created"], reverse=True)
    return {"items": cac_tac_vu}


@bo_dinh_tuyen.post("/api/dub/jobs/{ma_tac_vu}/pause")
async def tam_dung_tac_vu_long_tieng(ma_tac_vu: str):
    """Tạm dừng: dừng xử lý ngay, giữ các ngôn ngữ đã xong và lời gốc để chạy tiếp (kể cả hôm khác)."""
    _yeu_cau_bien_tap()
    tac_vu = _cac_tac_vu.get(ma_tac_vu)
    if not tac_vu or tac_vu.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if tac_vu["status"] not in ("queued", "running"):
        raise HTTPException(400, "Tác vụ không còn chạy")
    tac_vu["pause"] = True
    tac_vu["cancel"] = True
    tien_trinh = tac_vu.get("proc")
    if tien_trinh and tien_trinh.poll() is None:
        tien_trinh.terminate()
    return {"ok": True}


@bo_dinh_tuyen.post("/api/dub/jobs/{ma_tac_vu}/resume")
async def chay_tiep_tac_vu_long_tieng(ma_tac_vu: str, yeu_cau: DubResume):
    """Chạy tiếp tác vụ đã dừng: bỏ qua nhận dạng giọng nói và các ngôn ngữ đã xong."""
    _yeu_cau_bien_tap()
    if not _tts_installed():
        raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    tac_vu = _cac_tac_vu.get(ma_tac_vu)
    if not tac_vu or tac_vu.get("kind") != "dub":
        raise HTTPException(404, "Không tìm thấy tác vụ")
    if not _co_the_tiep_tuc(tac_vu):
        raise HTTPException(400, "Tác vụ này không chạy tiếp được (chưa có lời gốc hoặc đã xong)")
    nguon_video = _giai_nguon(yeu_cau.video)
    nguon_am_thanh = _giai_nguon(yeu_cau.audio)
    if not nguon_video and not nguon_am_thanh:
        raise HTTPException(400, "Chưa chọn nguồn")
    du_lieu_da_luu = tac_vu["resume"]
    yeu_cau_long_tieng = DubJob(**{**du_lieu_da_luu["req"], "cues": du_lieu_da_luu["cues"], "src_lang": du_lieu_da_luu.get("src_lang"),
                                  "video": yeu_cau.video, "audio": yeu_cau.audio, "meta": tac_vu.get("meta")})
    nguon_nhac = _giai_nguon(yeu_cau_long_tieng.music)
    tac_vu.update(status="queued", error=None, cancel=False, pause=False, purge=False, stage="Đang chờ đến lượt...")
    tac_vu.pop("proc", None)
    _luu_tac_vu(tac_vu)
    start_dub_thread(ma_tac_vu, yeu_cau_long_tieng, nguon_video, nguon_am_thanh, True, nguon_nhac)
    return {"id": ma_tac_vu}
