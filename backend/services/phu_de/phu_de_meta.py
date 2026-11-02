"""Lời gốc bằng cách gửi video cho Meta AI nghe (services/ai/meta_web.py), một nguồn cạnh nhận dạng giọng nói tại máy và đọc chữ trên hình
(services/phu_de/doc_chu.py). Trả [bắt đầu, độ dài, chữ gốc] như các nguồn khác; luôn đi qua bước duyệt phụ đề ở tab Quy trình."""

import os
import shutil
import subprocess
import threading

from fastapi import HTTPException

from backend.services.kho_video import kho as lib
from backend.services.ai import meta_web
from backend.services.he_thong.co_so_tac_vu import THU_MUC_BIEN_TAP, FFMPEG, _kiem_tra_huy, _tac_vu_moi, _do_file, _yeu_cau_bien_tap
from backend.services.he_thong.luu_tru import tao_ma_moi

MAX_MB = 400            # trên mức này không gửi (chưa thử lớn hơn 28 MB; trang có thể từ chối sớm hơn)
MAX_SECONDS = 3600
# Meta AI chỉ cần GIỌNG NÓI: file lớn hơn mức này thì gửi bản nhẹ (hình nhỏ xíu, tiếng giữ nguyên) thay vì file gốc. Đã đo trên video Bilibili 1080x1920
# dài 21 phút (hình 706 MB + tiếng 31 MB): bản nhẹ 13 MB, tạo trong 21 giây; trước đó file ghép ~740 MB bị từ chối ("lớn hơn 400 MB") và cả quy trình lỗi.
NGUONG_BAN_NHE_MB = 60
KHUNG_HINH_BAN_NHE = "scale=-2:240,fps=2"


def _chay_ffmpeg(lenh: list, out) -> None:
    try:
        r = subprocess.run(lenh, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Tạo bản nhẹ để gửi Meta AI quá lâu, đã dừng.") from None
    if r.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("Không tạo được bản nhẹ để gửi Meta AI: " + (r.stderr or "")[-150:])


def _ban_nhe_dung_duoc(out, thoi_luong: float | None) -> bool:
    """Bản nhẹ có cả hình lẫn tiếng và đủ thời lượng (>= 90% nguồn)?"""
    try:
        info = _do_file(str(out))
    except Exception:
        return False
    if not (info.get("has_video") and info.get("has_audio")):
        return False
    return not thoi_luong or (info.get("duration") or 0) >= thoi_luong * 0.9


def _tao_ban_nhe(video: str, audio: str | None, out) -> str:
    """Bản nhẹ để Meta AI nghe (nó chỉ cần giọng nói): mp4 nhỏ có cả hình và tiếng, mốc thời gian giữ nguyên nên lời có mốc giờ vẫn khớp.
    Tiếng: AAC 48 kbps mono, lấy từ file tiếng riêng nếu có (mục lưu tách hình/tiếng) hoặc từ chính video.
    Cách 1 (nhanh, giữ hình thật): chỉ giải mã khung hình then chốt (`-skip_frame nokey`, nên video 1080p dài vẫn chỉ vài chục giây), thu nhỏ 240p.
    Video ít khung then chốt (ngắn, hoặc nhóm khung hình dài) thì cách này có thể ra KHÔNG có hình: đã gặp khi thử, nên kiểm lại kết quả rồi
    dùng cách 2: hình đen nhỏ + tiếng gốc (không giải mã video gốc, luôn ra đủ hình và tiếng)."""
    nguon_tieng = audio or video
    thoi_luong = None
    try:
        thoi_luong = _do_file(nguon_tieng).get("duration")
    except Exception:
        pass
    ra_tieng = ["-c:a", "aac", "-b:a", "48k", "-ac", "1", "-movflags", "+faststart", str(out)]
    co_ban = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    cach_1 = co_ban + ["-skip_frame", "nokey", "-i", video] + (["-i", audio] if audio else []) + [
        "-map", "0:v:0", "-map", "1:a:0" if audio else "0:a:0", "-vf", KHUNG_HINH_BAN_NHE,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "38", "-pix_fmt", "yuv420p"] + ra_tieng
    try:
        _chay_ffmpeg(cach_1, out)
        if _ban_nhe_dung_duoc(out, thoi_luong):
            return str(out)
    except RuntimeError:
        pass
    # Hình đen không có độ dài nên phải cắt đúng bằng thời lượng tiếng. KHÔNG dùng `-shortest`: ffmpeg bản mới còn đệm tới 10 giây (`-shortest_buf_duration`)
    # nên bản nhẹ dài gấp đôi với video ngắn (đã gặp khi thử).
    cat = ["-t", f"{thoi_luong:.3f}"] if thoi_luong else ["-shortest", "-shortest_buf_duration", "0.5"]
    cach_2 = co_ban + ["-f", "lavfi", "-i", "color=c=black:s=320x240:r=2", "-i", nguon_tieng, "-map", "0:v:0", "-map", "1:a:0", *cat,
                       "-c:v", "libx264", "-preset", "ultrafast", "-crf", "40", "-pix_fmt", "yuv420p"] + ra_tieng
    _chay_ffmpeg(cach_2, out)
    if not _ban_nhe_dung_duoc(out, thoi_luong):
        raise RuntimeError("Bản nhẹ để gửi Meta AI tạo ra thiếu hình hoặc tiếng.")
    return str(out)


def _prepare(item: dict, work, job: dict | None = None) -> str:
    """File mp4 có cả hình và tiếng để gửi. File nhỏ: gửi nguyên (mục lưu tách hình/tiếng thì ghép bằng chép luồng, không mã hoá lại).
    File lớn hơn `NGUONG_BAN_NHE_MB`: bản nhẹ (xem `_tao_ban_nhe`), vì Meta AI chỉ cần giọng nói và từ chối file quá lớn."""
    video, _ = lib.source_path(item["id"])
    audio = lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else None
    tong = os.path.getsize(video) + (os.path.getsize(audio) if audio else 0)
    if tong > NGUONG_BAN_NHE_MB * 1024 * 1024:
        if job is not None:
            job["stage"], job["percent"] = f"Đang tạo bản nhẹ ({tong // (1024 * 1024)} MB gốc) để gửi Meta AI...", 4.0
        return _tao_ban_nhe(video, audio, work / "meta-nhe.mp4")
    if not audio:
        return video
    out = work / "meta.mp4"
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", video, "-i", audio, "-c", "copy",
                        "-movflags", "+faststart", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("Không ghép được hình và tiếng để gửi: " + (r.stderr or "")[-150:])
    return str(out)


def run(job: dict, item: dict, lang: str | None) -> dict:
    saved = lib.get_cues(item["id"])
    if saved and lib.cues_by(item["id"]) == "meta":        # Meta AI đã nghe video này rồi (lần chạy trước hỏng giữa chừng): dùng lại
        job["stage"], job["percent"] = "Dùng lời gốc Meta AI đã lưu", 100.0
        return {"lang": saved[0], "cues": saved[1], "by": "saved"}
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    try:
        job["stage"], job["percent"] = "Đang chuẩn bị video...", 2.0
        path = _prepare(item, work, job)
        info = _do_file(path)
        if (info.get("duration") or 0) > MAX_SECONDS:
            raise RuntimeError("Video dài quá một giờ, hãy chia thành các phần ngắn hơn.")
        if os.path.getsize(path) > MAX_MB * 1024 * 1024:
            raise RuntimeError(f"File video lớn hơn {MAX_MB} MB, hãy chia nhỏ hoặc dùng nhận dạng giọng nói tại máy.")
        _kiem_tra_huy(job)
        text = meta_web.ask_video(path, meta_web.prompt_for(lang), job)
        lines = meta_web.parse_lines(text)
        if not lines:
            raise RuntimeError("Meta AI trả lời nhưng không đúng định dạng từng câu có mốc giờ; thử lại hoặc dùng nhận dạng giọng nói tại máy.")
        cues = meta_web.to_cues(lines, info.get("duration"))
        lib.save_cues(item["id"], lang, cues, by="meta")      # lưu ngay: các bước sau hỏng thì lần sau khỏi hỏi Meta AI lại
        return {"lang": lang, "cues": cues, "by": "meta", "vi": [vi for _, _, vi in lines]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run_job(job: dict, item: dict, lang: str | None) -> None:
    try:
        job["status"] = "running"
        job.update(status="done", percent=100.0, stage="Hoàn tất", result=run(job, item, lang))
    except Exception as e:
        job.update(status="error", error=(str(e) or "Lỗi không rõ")[:300])


def start_job(item_id: str, lang: str | None = None) -> dict:
    """Tác vụ lấy lời gốc bằng Meta AI cho một mục Kho (tiến độ và huỷ qua /api/edit/jobs/{id}); kết quả {lang, cues, by: "meta"}."""
    lib.require_library()
    _yeu_cau_bien_tap()
    if not meta_web.status()["logged_in_at"]:
        raise HTTPException(409, "Chưa đăng nhập Meta AI: vào trang AI dịch, bấm Đăng nhập Meta AI trước.")
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    lib.source_path(item_id)
    job = _tac_vu_moi("stt", item.get("title") or "")
    threading.Thread(target=_run_job, args=(job, item, lang), daemon=True, name=f"clipnest-meta-{job['id']}").start()
    return {"id": job["id"]}
