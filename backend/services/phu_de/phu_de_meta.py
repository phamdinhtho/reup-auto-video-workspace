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


def _prepare(item: dict, work) -> str:
    """File mp4 có cả hình và tiếng để gửi: mục lưu tách hình/tiếng thì ghép (chép luồng, không mã hoá lại)."""
    video, _ = lib.source_path(item["id"])
    if not item.get("audio_rel"):
        return video
    audio, _ = lib.source_path(item["id"], "audio")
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
        path = _prepare(item, work)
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
