"""Lời gốc bằng cách gửi một bản NHẸ (hình đen + giọng nói) cho Meta AI nghe (ai/services/meta_web.py): nguồn nghe ĐỨNG ĐẦU của `quy_trinh.gather_cues` (14/11/2026), lỗi hoặc không
phản hồi thì rơi xuống Grok rồi Qwen. Trả [bắt đầu, độ dài, chữ gốc] như các nguồn khác; luôn đi qua bước duyệt phụ đề ở tab Quy trình. CHỈ chép lời, không dịch (bước dịch của quy trình lo);
đã bỏ cách cũ "gửi nguyên video gốc nghe kèm dịch" và tác vụ riêng `meta-transcript`."""

import os
import shutil
import subprocess

from backend.kho_video.services import kho as lib
from backend.ai.services import meta_web
from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy, _do_file
from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP, FFMPEG
from backend.shared.du_lieu.luu_tru import tao_ma_moi
from backend.phu_de.services import do_phu_loi, moc_giong_noi

MAX_MB = 400            # trên mức này không gửi (chưa thử lớn hơn 28 MB; trang có thể từ chối sớm hơn)
# Không giới hạn thời lượng (14/11/2026, người dùng: "Meta AI vẫn nhận" video dài hơn 1 giờ; trước đó `MAX_SECONDS` = 3600 chặn và đẩy thẳng sang Grok). Video dài chỉ làm Meta AI
# trả lời lâu hơn: `meta_web.ask_video(do_dai=)` kéo dài hạn chờ theo thời lượng. Meta AI từ chối thật thì lỗi của nó rơi xuống Grok như mọi lỗi khác.
# Meta AI chỉ cần GIỌNG NÓI nên LUÔN gửi bản nhẹ (hình đen nhỏ + tiếng), kể cả video nhỏ (14/11/2026: bỏ nhánh gửi nguyên video gốc). Đã đo trên video Bilibili 1080x1920
# dài 21 phút (hình 706 MB + tiếng 31 MB): file ghép ~740 MB từng bị từ chối ("lớn hơn 400 MB") và cả quy trình lỗi.
# Bản nhẹ = hình đen nhỏ + tiếng AAC 32 kbps mono 16 kHz (người dùng 14/11/2026: tối ưu dung lượng, "chỉ cần gắn giọng vào nền đen"; thời gian là trên hết).
# Đã đo trên video 75 phút (tiếng gốc AAC 142 kbps stereo, 81 MB): bản 32 kbps ~18,6 MB, chuyển đổi chừng 15 đến 20 giây; mốc giờ lệch 0 ms. GỬI THẬT cho Meta AI (4 phút đầu,
# n = 1): 32 kbps giống lời Qwen đã lưu 95%, 16 kbps chỉ 90% (nghe sai từ hiếm và thành ngữ), nên chọn 32. Chép nguyên tiếng gốc nhanh hơn (1 giây) nhưng 81 MB: chỉ có lợi khi
# upload từ khoảng 42 Mbps trở lên, còn đường chậm thì mất hơn 40 giây. Muốn nhẹ hơn nữa thì hạ hằng số này, nhưng phải thử lại với Meta AI.
AAC_KBPS = 32
AAC_HZ = 16000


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
    """Bản nhẹ để Meta AI nghe (nó chỉ cần giọng nói): mp4 nhỏ có hình đen và tiếng AAC `AAC_KBPS` kbps mono `AAC_HZ` Hz, mốc thời gian giữ nguyên nên lời có mốc giờ
    vẫn khớp. Tiếng lấy từ file tiếng riêng nếu có (mục lưu tách hình/tiếng) hoặc từ chính video; không giải mã video gốc nên video 1080p dài cũng chỉ mất chừng 15 giây.
    Hình đen không có độ dài nên phải cắt đúng bằng thời lượng tiếng. KHÔNG dùng `-shortest` khi biết thời lượng: ffmpeg bản mới còn đệm tới 10 giây
    (`-shortest_buf_duration`) nên bản nhẹ dài gấp đôi với video ngắn (đã gặp khi thử). (Trước 14/11/2026 còn một cách giữ hình thật từ các khung then chốt, bỏ vì
    có lúc ra không có hình và người dùng chỉ cần giọng.)"""
    nguon_tieng = audio or video
    thoi_luong = None
    try:
        thoi_luong = _do_file(nguon_tieng).get("duration")
    except Exception:
        pass
    cat = ["-t", f"{thoi_luong:.3f}"] if thoi_luong else ["-shortest", "-shortest_buf_duration", "0.5"]
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x240:r=2", "-i", nguon_tieng,
            "-map", "0:v:0", "-map", "1:a:0", *cat, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "40", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", f"{AAC_KBPS}k", "-ac", "1", "-ar", str(AAC_HZ), "-movflags", "+faststart", str(out)]
    _chay_ffmpeg(lenh, out)
    if not _ban_nhe_dung_duoc(out, thoi_luong):
        raise RuntimeError("Bản nhẹ để gửi Meta AI tạo ra thiếu hình hoặc tiếng.")
    return str(out)


def _prepare(item: dict, work, job: dict | None = None) -> str:
    """File mp4 để gửi Meta AI: LUÔN là bản nhẹ (hình đen + giọng, xem `_tao_ban_nhe`), tiếng lấy từ file tiếng riêng nếu mục lưu tách hình/tiếng."""
    video, _ = lib.source_path(item["id"])
    audio = lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else None
    if job is not None:
        job["stage"], job["percent"] = "Đang tạo bản nhẹ (hình đen + giọng) để gửi Meta AI...", 4.0
    return _tao_ban_nhe(video, audio, work / "meta-nhe.mp4")


def _doc_muc_db(item: dict, tong: float | None):
    """Mức âm (dB) của cả video gốc (`moc_giong_noi.doc_muc_db`), đọc MỘT lần dùng cho cả đánh giá độ phủ (`do_phu_loi`) lẫn ghim mốc. None khi không đọc được."""
    try:
        video, _ = lib.source_path(item["id"])
        nguon = lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else video
        return moc_giong_noi.doc_muc_db(nguon, 0.0, tong)
    except Exception:
        return None


def _ghim_theo_song_am(lines: list, db) -> list:
    """Meta AI chỉ trả mốc giây gần đúng (số nguyên, lệch trung vị ~1 giây): kéo mỗi mốc về điểm tiếng nói BẮT ĐẦU thật trong sóng âm của video gốc
    (cùng `moc_giong_noi.ghim_dong` mà Grok/Qwen dùng). Lỗi hay âm thanh không đủ rõ (`db` None) thì giữ nguyên mốc Meta AI. Trả cùng dạng `lines`."""
    try:
        dong, _so_ghim = moc_giong_noi.ghim_dong([(g, "", zh) for g, zh, _vi in lines], db=db)
        return [(g, zh, vi) for (g, _n, zh), (_g0, _z0, vi) in zip(dong, lines)]
    except Exception:
        return lines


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
        if os.path.getsize(path) > MAX_MB * 1024 * 1024:
            raise RuntimeError(f"File video lớn hơn {MAX_MB} MB, hãy chia nhỏ hoặc dùng nhận dạng giọng nói tại máy.")
        _kiem_tra_huy(job)
        text = meta_web.ask_video(path, meta_web.prompt_for(lang), job, do_dai=info.get("duration"))
        lines = meta_web.parse_lines(text)
        if not lines:
            raise RuntimeError("Meta AI trả lời nhưng không đúng định dạng từng câu có mốc giờ; thử lại hoặc dùng nhận dạng giọng nói tại máy.")
        tong = info.get("duration")
        job["stage"], job["percent"] = "Đang đối chiếu lời chép với sóng âm...", 92.0
        db = _doc_muc_db(item, tong)

        def viet_tiep(khoang, lan):
            """Nhờ Meta AI viết tiếp trong CHÍNH đoạn chat vừa nghe: trả các dòng của câu trả lời mới (đã gộp và lọc trùng ở `do_phu_loi`)."""
            return meta_web.parse_lines(meta_web.hoi_tiep(meta_web.prompt_tiep(khoang, lang), job, do_dai=tong))
        lines, dg = do_phu_loi.bo_sung_den_du(lines, tong, db, viet_tiep, vi_tri_chu=1, theo_doi=lambda t: job.__setitem__("stage", t),
                                              kiem_tra_huy=lambda: _kiem_tra_huy(job))
        if not dg["du"]:                                          # vẫn thiếu quá dung sai: KHÔNG lưu, báo lỗi để quy trình rơi xuống Grok (lồng tiếng im lặng ở phần thiếu thì tệ hơn)
            raise RuntimeError(do_phu_loi.thong_bao_thieu("Meta AI", dg))
        job["stage"], job["percent"] = "Đang chỉnh mốc giờ theo sóng âm...", 95.0
        lines = _ghim_theo_song_am(lines, db)
        cues = meta_web.to_cues(lines, tong)
        lib.save_cues(item["id"], lang, cues, by="meta")      # lưu ngay: các bước sau hỏng thì lần sau khỏi hỏi Meta AI lại
        return {"lang": lang, "cues": cues, "by": "meta"}
    finally:
        shutil.rmtree(work, ignore_errors=True)
