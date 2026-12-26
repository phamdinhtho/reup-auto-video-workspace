"""Dựng và chạy lệnh ffmpeg cho trình chỉnh sửa video."""

import os
import json
from pathlib import Path
import re
import subprocess
import zipfile

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import CHUOI_DAI_DIEN_BILIBILI, FFMPEG
import math
import random

from backend.dung_video.models.chinh_sua import ComposeJob, EditJob, SubStyle
from backend.phu_de.services import dot_phu_de
from backend.dung_video.services import che_theo_cua_so, xoa_delogo
from backend.shared.tac_vu.co_so_tac_vu import _cac_tac_vu, _khe_bien_tap, _lay_bo_loc_ffmpeg, _tuy_chon_dau_vao_ffmpeg, _do_file, _giai_nguon, _ghi_srt


EDIT_UPLOAD_MAX = 2 * 1024 ** 3

EDIT_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

EDIT_UPLOAD_EXTS = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".m4a", ".mp3", ".wav", ".aac", ".ogg", ".flac"}


COMPOSE_MAX_CLIPS = 30

COMPOSE_MAX_INPUTS = 120


def _co_the_dot_phu_de() -> bool:
    """Đốt phụ đề cứng được: tự vẽ bằng Pillow (không cần libass) hoặc ffmpeg có libass."""
    return dot_phu_de.available() or "subtitles" in _lay_bo_loc_ffmpeg()


def _fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _compose_report(fit: str, vtotal: float, adur: float, length: float) -> dict:
    """So độ dài clip hình với âm thanh để báo người dùng: level "warn" khi kết quả bị khuyết, "info" khi chỉ tự cắt/lặp."""
    v, a = _fmt_dur(vtotal), _fmt_dur(adur)
    diff = _fmt_dur(abs(adur - vtotal))
    msg = level = None
    if abs(adur - vtotal) < 1:                             # lệch dưới 1 giây coi như khớp
        pass
    elif fit == "audio" and vtotal < adur:
        level, msg = "warn", f"Các clip hình chỉ dài {v}, ngắn hơn âm thanh ({a}) {diff}. Đoạn cuối video đang giữ nguyên khung hình cuối. Hãy thêm clip, hoặc chọn \"Lặp video cho đủ âm thanh\"."
    elif fit == "loop" and vtotal < adur:
        level, msg = "info", f"Các clip hình chỉ dài {v}, ngắn hơn âm thanh ({a}) nên đã lặp lại từ đầu cho đủ và cắt phần dư."
    elif fit in ("audio", "loop"):
        level, msg = "info", f"Các clip hình dài {v}, hơn âm thanh ({a}) {diff}. Đã tự cắt video cho vừa độ dài âm thanh."
    elif adur > vtotal:
        level, msg = "warn", f"Âm thanh dài {a}, hơn các clip hình ({v}) {diff}. Video kết thúc sớm nên phần cuối âm thanh bị cắt mất."
    else:
        level, msg = "warn", f"Các clip hình dài {v}, hơn âm thanh ({a}) {diff}. Đoạn cuối video sẽ không có tiếng."
    return {"audio_duration": adur, "video_duration": vtotal, "length": length, "level": level, "message": msg}


def _build_compose(job_dir: Path, req: ComposeJob, clips: list, audio, music=None) -> tuple:
    """Ghép các clip hình (bỏ tiếng) thành một video rồi đặt âm thanh từ nguồn khác, tuỳ chọn trộn thêm nhạc nền
    (`music` = (đường dẫn, đuôi, thông tin probe); nhạc lặp cho đủ độ dài, mờ dần ở cuối, nhỏ hơn âm thanh chính).
    Trả (lệnh, độ dài kết quả, báo cáo độ dài)."""
    if not 1 <= len(clips) <= COMPOSE_MAX_CLIPS:
        raise HTTPException(400, f"Chọn từ 1 đến {COMPOSE_MAX_CLIPS} clip")
    infos = []
    for path, _, probe in clips:
        info = probe or _do_file(str(path))
        if not info.get("has_video") or not info.get("duration"):
            raise HTTPException(400, "Có clip không có hình hoặc không đọc được thời lượng")
        infos.append(info)
    ainfo = audio[2] or _do_file(str(audio[0]))
    if not ainfo.get("has_audio") or not ainfo.get("duration"):
        raise HTTPException(400, "Nguồn âm thanh không có tiếng")
    adur = ainfo["duration"]
    vtotal = sum(i["duration"] for i in infos)
    w, h = infos[0].get("width") or 1280, infos[0].get("height") or 720
    if max(w, h) > 1920:                                   # khung hình theo clip đầu, tối đa 1920 cạnh dài
        k = 1920 / max(w, h)
        w, h = w * k, h * k
    w, h = int(w) // 2 * 2, int(h) // 2 * 2

    reps = 1
    if req.fit == "loop":
        reps = max(1, math.ceil(adur / vtotal))
    seq = [c for _ in range(reps) for c in clips]
    if len(seq) > COMPOSE_MAX_INPUTS:
        raise HTTPException(400, "Clip quá ngắn so với âm thanh nên phải lặp quá nhiều lần, hãy dùng clip dài hơn")
    length = vtotal if req.fit == "video" else adur

    use_music = music is not None and req.music_volume > 0.01
    if use_music:
        minfo = music[2] or _do_file(str(music[0]))
        if not minfo.get("has_audio"):
            raise HTTPException(400, "File nhạc nền không có âm thanh")

    cmd = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats"]
    for path, _, _ in seq:
        cmd += [*_tuy_chon_dau_vao_ffmpeg(str(path)), "-i", str(path)]
    cmd += [*_tuy_chon_dau_vao_ffmpeg(str(audio[0])), "-i", str(audio[0])]
    if use_music:
        cmd += ["-stream_loop", "-1", "-i", str(music[0])]    # nhạc ngắn hơn video thì lặp lại
    steps = [f"[{i}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{i}]"
             for i in range(len(seq))]
    steps.append("".join(f"[v{i}]" for i in range(len(seq))) + f"concat=n={len(seq)}:v=1:a=0[vc]")
    if req.fit == "audio" and adur > vtotal:               # video ngắn hơn âm thanh: giữ khung hình cuối
        steps.append(f"[vc]tpad=stop_mode=clone:stop_duration={adur - vtotal + 0.5:.3f}[vout]")
    else:
        steps.append("[vc]null[vout]")
    amap = f"{len(seq)}:a:0"
    if use_music:
        # Âm thanh chính được đệm im lặng tới hết độ dài trước khi amix: nếu nó ngắn hơn video, amix sẽ "đẩy to" nhạc gấp đôi
        # ngay khi âm thanh chính hết. amix chia mỗi lớp cho 2 nên nhân lại 2 để âm thanh chính giữ nguyên mức.
        fmt = "aformat=sample_rates=44100:channel_layouts=stereo"
        steps += [
            f"[{len(seq)}:a:0]{fmt},apad,atrim=0:{length:.2f},asetpts=PTS-STARTPTS[va]",
            f"[{len(seq) + 1}:a:0]{fmt},volume={req.music_volume:.3f},atrim=0:{length:.2f},asetpts=PTS-STARTPTS,"
            f"afade=t=out:st={max(length - 2, 0):.2f}:d=2[mu]",
            "[va][mu]amix=inputs=2:duration=first:dropout_transition=0,volume=2,alimiter=limit=0.95[aout]",
        ]
        amap = "[aout]"
    cmd += ["-filter_complex", ";".join(steps), "-map", "[vout]", "-map", amap,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-t", f"{length:.3f}", "-movflags", "+faststart", str(job_dir / "out.mp4")]
    return cmd, length, _compose_report(req.fit, vtotal, adur, length)


def _region_filter(r, i: int, src: str, width: int, height: int, offset: float, length: float | None) -> str:
    """Bước lọc che/xoá một vùng chữ gốc (toạ độ pixel chẵn, nằm trong khung hình); kết quả mang nhãn [r<i>]."""
    margin = 2 if r.mode == "delogo" else 0                # delogo đòi vùng nằm lọt trong khung, cách mép
    x = max(margin, int(r.x * width) // 2 * 2)
    y = max(margin, int(r.y * height) // 2 * 2)
    w = min(int(r.w * width) // 2 * 2, width - margin - x) // 2 * 2
    h = min(int(r.h * height) // 2 * 2, height - margin - y) // 2 * 2
    if w < 8 or h < 8:
        raise HTTPException(400, "Vùng xoá chữ/logo quá nhỏ hoặc nằm ngoài khung hình")
    # Đoạn áp dụng: thời gian trong bộ lọc tính từ điểm cắt đầu nên trừ offset
    t0, t1 = max(0.0, r.start - offset), (None if r.end is None else r.end - offset)
    if t1 is not None and t1 <= t0:
        raise HTTPException(400, "Đoạn áp dụng của vùng xoá chữ/logo không hợp lệ (điểm cuối phải sau điểm đầu)")
    if length and t0 >= length:
        raise HTTPException(400, "Có vùng xoá chữ/logo nằm ngoài đoạn video đã chọn")
    if t1 is not None and length and t1 >= length:
        t1 = None
    if t0 <= 0 and t1 is None:
        en = ""
    elif t1 is None:
        en = f":enable='gte(t,{t0:.3f})'"
    else:
        en = f":enable='between(t,{t0:.3f},{t1:.3f})'"
    if r.mode == "box":
        return f"{src}drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill{en}[r{i}]"
    if r.mode == "delogo":
        return f"{src}delogo=x={x}:y={y}:w={w}:h={h}{en}[r{i}]"
    # "blur" (giao diện ghi "Xoá chữ"): từ 20/11/2026 xoá bằng delogo thay cho làm mờ (làm mờ còn dáng chữ), vùng rộng làm mịn thêm (`xoa_delogo`)
    return (f"{src}split[s{i}a][s{i}b];" + xoa_delogo.bo_loc_vung(f"[s{i}b]", f"[s{i}c]", x, y, w, h, width, height) + ";"
            f"[s{i}a][s{i}c]overlay={x}:{y}{en}[r{i}]")


def _crop_box(crop, width: int | None, height: int | None):
    """Vùng giữ lại của bước cắt khung hình, tính ra pixel chẵn (yuv420p đòi số chẵn) nằm trọn trong khung: (x, y, rộng, cao).
    None khi không cắt hoặc vùng phủ gần hết khung (khỏi mã hoá lại vô ích)."""
    if crop is None:
        return None
    if not width or not height:
        raise HTTPException(400, "Không đọc được kích thước hình để cắt khung hình")
    x = int(crop.x * width) // 2 * 2
    y = int(crop.y * height) // 2 * 2
    w = min(int(round(crop.w * width)), width - x) // 2 * 2
    h = min(int(round(crop.h * height)), height - y) // 2 * 2
    if w < 32 or h < 32:
        raise HTTPException(400, "Vùng cắt khung hình quá nhỏ")
    if w >= width - 1 and h >= height - 1:
        return None
    return x, y, w, h


def _vua_khung(w: int, h: int, max_w: int, max_h: int):
    """Cỡ lớn nhất giữ đúng tỉ lệ `w`x`h` mà vừa trong `max_w`x`max_h` (số chẵn): phóng phần đã cắt về cỡ khung gốc."""
    r = min(max_w / w, max_h / h)
    return max(2, int(w * r) // 2 * 2), max(2, int(h * r) // 2 * 2)


# Khung hình xuất theo nền tảng (rộng, cao)
FRAME_SIZES = {"youtube": (1920, 1080), "reels": (1080, 1920), "square": (1080, 1080)}
# Nguồn có cạnh ngắn tới CANH_NGAN_KHUNG_NHO (720p trở xuống) thì xuất khung 720 thay cho khung 1080 (11/12/2026, người dùng chọn): phóng 720p
# lên 1080p không thêm chi tiết mà tốn ~40% CPU dựng (đo trên video dài thật, docs/memory/toi-uu-quy-trinh.md). Đánh đổi: YouTube nén bản 720p
# mạnh hơn bản 1080p. Nguồn trên 720p (900p, 1080p...) vẫn ra khung 1080. KHUNG_THEO_NGUON=0 để luôn xuất khung 1080 như trước.
KHUNG_NHO = {"youtube": (1280, 720), "reels": (720, 1280), "square": (720, 720)}
CANH_NGAN_KHUNG_NHO = 720
KHUNG_THEO_NGUON = os.environ.get("KHUNG_THEO_NGUON", "1") != "0"


def khung_xuat(fmt: str, width: int | None, height: int | None):
    """Khung hình xuất (rộng, cao) của `fmt` cho nguồn `width`x`height` (cỡ thật của video, trước khi cắt khung); None khi giữ khung gốc
    (`original`). Nguồn 720p trở xuống ra khung 720, còn lại khung 1080 (`FRAME_SIZES`)."""
    frame = FRAME_SIZES.get(fmt)
    if frame and KHUNG_THEO_NGUON and width and height and min(width, height) <= CANH_NGAN_KHUNG_NHO:
        return KHUNG_NHO[fmt]
    return frame


def _reframe_steps(src: str, sw: int, sh: int, tw: int, th: int, fit: str, out: str = "[rf]") -> list:
    """Các bước bộ lọc đưa hình `sw`x`sh` về khung `tw`x`th`. Cùng tỉ lệ (lệch dưới 1%) thì chỉ co giãn; khác tỉ lệ thì:
    blur = hình đủ khổ ở giữa trên nền chính nó làm mờ, crop = cắt giữa lấp đầy khung, pad = viền đen."""
    if abs(sw / sh - tw / th) / (tw / th) < 0.01:
        return [f"{src}scale={tw}:{th},setsar=1{out}"]
    if fit == "crop":
        return [f"{src}scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},setsar=1{out}"]
    if fit == "pad":
        return [f"{src}scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:black,setsar=1{out}"]
    # blur: nền = bản phóng lấp đầy rồi thu nhỏ trước khi làm mờ (nhanh hơn nhiều trên máy yếu), hình chính nằm giữa
    return [
        f"{src}split[rfa][rfb]",
        f"[rfa]scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th},scale={tw // 8}:{th // 8},"
        f"boxblur=4:2,scale={tw}:{th}[rfbg]",
        f"[rfb]scale={tw}:{th}:force_original_aspect_ratio=decrease[rffg]",
        f"[rfbg][rffg]overlay=(W-w)/2:(H-h)/2,setsar=1{out}",
    ]


def hinh_hoc_dau_ra(req: EditJob, width: int | None, height: int | None) -> dict:
    """Hình học của khung hình ra: cắt khung (crop, rồi phóng về cỡ khung gốc nếu có `crop.scale`) rồi đổi khung xuất (`req.format`). Trả
    {crop_box, crop_scale, frame, src_w, src_h (cỡ hình ngay trước khi đổi khung), out_w, out_h}. Dùng chung cho `_loc_hinh` và bước dựng gộp của lồng tiếng
    (ảnh phụ đề đốt sau cùng phải vẽ theo đúng cỡ khung ra này)."""
    frame = khung_xuat(req.format, width, height)
    if frame and (not width or not height):
        raise HTTPException(400, "Không đọc được kích thước hình để đổi khung hình xuất")
    crop_box, crop_scale = _crop_box(req.crop, width, height), None
    src_w, src_h = (crop_box[2], crop_box[3]) if crop_box else (width, height)
    if crop_box and not frame and req.crop.scale:
        crop_scale = _vua_khung(src_w, src_h, width, height)
        if crop_scale == (src_w, src_h):
            crop_scale = None
        elif crop_scale:
            src_w, src_h = crop_scale
    out_w, out_h = frame if frame else (src_w, src_h)
    return {"crop_box": crop_box, "crop_scale": crop_scale, "frame": frame, "src_w": src_w, "src_h": src_h, "out_w": out_w, "out_h": out_h}


def anh_xa_y_dau_ra(req: EditJob, width: int, height: int):
    """Hàm đổi vị trí dọc (tỉ lệ 0..1 chiều cao hình NGUỒN) sang vị trí dọc (tỉ lệ 0..1 chiều cao khung RA) sau cắt khung và đổi khung xuất, theo đúng các bước
    của `_loc_hinh`/`_reframe_steps`; None khi hình ra không đổi hình học (nguồn và ra giống nhau). Dùng để phụ đề mới nằm đúng chỗ dải phụ đề gốc đã che."""
    g = hinh_hoc_dau_ra(req, width, height)
    if not g["crop_box"] and not g["frame"]:
        return None
    cy, ch = (g["crop_box"][1], g["crop_box"][3]) if g["crop_box"] else (0, height)
    he_so_cat = (g["src_h"] / ch) if g["crop_scale"] else 1.0           # phóng phần đã cắt về cỡ gốc (chỉ khi không đổi khung xuất)
    tw, th = g["out_w"], g["out_h"]
    sw, sh = g["src_w"], g["src_h"]
    s, bu = 1.0, 0.0                                                    # y_ra = y_trước_đổi_khung * s + bu
    if g["frame"]:
        if abs(sw / sh - tw / th) / (tw / th) < 0.01:
            s = th / sh
        elif req.fit == "crop":
            s = max(tw / sw, th / sh)
            bu = -(sh * s - th) / 2
        else:                                                           # pad và blur: hình đủ khổ ở giữa khung
            s = min(tw / sw, th / sh)
            bu = (th - sh * s) / 2

    def anh_xa(f: float) -> float:
        y = (f * height - cy) * he_so_cat
        return (y * s + bu) / th
    return anh_xa


def vung_dong(regions) -> list:
    """Các vùng không làm được bằng bộ lọc ffmpeg: vùng theo vật thể (`track`) và vùng tái tạo (`inpaint`). Chúng đi bước `che_vung_dong` trước."""
    return [r for r in regions if r.track or r.mode == "inpaint"]


def chuan_bi_vung_dong(req: EditJob, v, a, job_dir: Path, length: float | None):
    """Tách các vùng che theo vật thể / tái tạo (`vung_dong`) khỏi yêu cầu để chúng đi bước `che_vung_dong` riêng trước ffmpeg chính.
    Trả (yêu cầu chỉ còn vùng làm bằng bộ lọc ffmpeg, đường dẫn file trung gian `pre` hoặc None, `buoc_truoc(job, tien_do, dang_ky)` hoặc None).
    Không có vùng nào thuộc loại đó (hoặc không xuất mp4) thì trả (req, None, None) và mọi thứ chạy như cũ. Dùng chung cho tab Chỉnh sửa và chỉnh sửa tự động của quy trình."""
    dong = vung_dong(req.regions) if req.output == "mp4" and v else []
    if not dong:
        return req, None, None
    from backend.dung_video.services import che_vung_dong          # nhập muộn: kéo theo opencv/numpy chỉ khi thật sự có vùng loại này

    pre = job_dir / "pre.mp4"
    req_chinh = req.model_copy(update={"regions": [r for r in req.regions if not any(r is d for d in dong)]})
    tieng = None
    if not req.mute and (a is None or a[0] == v[0]):                    # tiếng cùng nguồn với hình thì mang theo vào file trung gian
        tieng = "copy" if (v[2] or {}).get("acodec") in ("aac", "mp3") else "aac"
    nguon_v, bat_dau, tong = v[0], req.start, req.duration

    def buoc_truoc(job, tien_do, dang_ky):
        che_vung_dong.ap_dung(nguon_v, pre, dong, bat_dau, length, tong, tieng, tien_do, lambda: bool(job.get("cancel")), dang_ky, job_dir / "pre.log")

    return req_chinh, pre, buoc_truoc


_NHAN_TRUNG_GIAN = re.compile(r"\[([A-Za-z_][A-Za-z0-9_]*)\]")


def doi_ten_nhan(buoc: list, tien_to: str, giu: tuple = ()) -> list:
    """Đổi tên mọi nhãn TRUNG GIAN `[ten]` của các bước lọc thành `[<tien_to>ten]`, để ghép chuỗi lọc của chỉnh sửa vào chuỗi lọc khác (bước dựng của lồng tiếng)
    trong MỘT `-filter_complex` mà không trùng nhãn (cả hai đều dùng `[r0]`, `[vout]`, `[s0a]`...; nhãn đầu ra phải duy nhất trong cả đồ thị). Nhãn tham chiếu
    đầu vào như `[3:v]`, `[0:v:0]` có dấu hai chấm nên không bị đụng; nhãn trong `giu` (không kèm ngoặc vuông) cũng giữ nguyên (nhãn do chuỗi ngoài cấp)."""
    return [_NHAN_TRUNG_GIAN.sub(lambda m: m.group(0) if m.group(1) in giu else f"[{tien_to}{m.group(1)}]", b) for b in buoc]


WM_DOI_CHO_MAC_DINH_PHUT = 5.0     # chu kỳ dời chỗ watermark của chỉnh sửa tự động khi quy trình chưa nói gì (`EditWatermark.move_every_min` = None)
WM_DOI_CHO_TOI_DA_DOAN = 400       # tối đa bấy nhiêu vị trí trong một lần dựng (5 phút x 400 = hơn 33 giờ); video dài hơn thì đoạn cuối giữ nguyên vị trí cuối
WM_DOI_CHO_CACH_TOI_THIEU = 0.3    # vị trí mới phải cách vị trí trước ít nhất bấy nhiêu (khoảng cách trên khung 0..1) để người xem thấy nó thật sự dời chỗ


def vi_tri_doi_cho(x0: float, y0: float, so_doan: int, rng: random.Random | None = None) -> list:
    """Vị trí (x, y) của từng đoạn thời gian, theo cùng quy ước với logo/watermark (0..1 trên phần còn trống): đoạn đầu ở đúng (x0, y0), mỗi đoạn sau là điểm ngẫu nhiên
    cách điểm trước ít nhất `WM_DOI_CHO_CACH_TOI_THIEU` (thử tối đa 30 lần, hết lần thì lấy điểm thử cuối)."""
    rng = rng or random.Random()
    out = [(float(x0), float(y0))]
    for _ in range(1, max(1, so_doan)):
        px, py = out[-1]
        x = y = 0.0
        for _ in range(30):
            x, y = rng.random(), rng.random()
            if math.hypot(x - px, y - py) >= WM_DOI_CHO_CACH_TOI_THIEU:
                break
        out.append((x, y))
    return out


def bieu_thuc_theo_doan(gia_tri: list, chu_ky_giay: float) -> str:
    """Biểu thức ffmpeg theo thời gian `t` (giây): `gia_tri[k]` trong đoạn [k x chu kỳ, (k+1) x chu kỳ), đoạn cuối kéo dài mãi. Dựng thành CÂY NHỊ PHÂN `if(lt(t,mốc),trái,phải)`
    (sâu cỡ log2 số đoạn) chứ không lồng tuần tự, để video nhiều giờ không làm biểu thức lồng hàng trăm tầng. Có dấu phẩy nên khi đưa vào bộ lọc phải bọc trong nháy đơn."""
    def dung(lo: int, hi: int) -> str:
        if lo == hi:
            return f"{gia_tri[lo]:.4f}"
        giua = (lo + hi) // 2
        return f"if(lt(t,{(giua + 1) * chu_ky_giay:.3f}),{dung(lo, giua)},{dung(giua + 1, hi)})"
    return dung(0, len(gia_tri) - 1)


def _toa_do_watermark(wm, tong_giay: float) -> tuple:
    """Biểu thức x, y của lớp watermark: đứng yên ở (wm.x, wm.y), hoặc dời chỗ mỗi `move_every_min` phút khi video dài hơn một chu kỳ.
    `tong_giay` = độ dài video dựng ra (0 = chưa biết: coi như rất dài, mọi đoạn đều có vị trí)."""
    x, y = f"(W-w)*{wm.x:.4f}", f"(H-h)*{wm.y:.4f}"
    chu_ky = float(wm.move_every_min or 0) * 60
    if chu_ky < 1:
        return x, y
    tong = tong_giay if tong_giay and tong_giay > 0 else chu_ky * WM_DOI_CHO_TOI_DA_DOAN
    so_doan = min(math.ceil(tong / chu_ky), WM_DOI_CHO_TOI_DA_DOAN)
    if so_doan <= 1:
        return x, y
    vt = vi_tri_doi_cho(wm.x, wm.y, so_doan)
    return (f"(W-w)*{bieu_thuc_theo_doan([p[0] for p in vt], chu_ky)}", f"(H-h)*{bieu_thuc_theo_doan([p[1] for p in vt], chu_ky)}")


def _loc_hinh(job_dir: Path, req: EditJob, v, width: int | None, height: int | None, length: float | None, n: int, src: str, sidecar: bool) -> tuple:
    """Phần HÌNH của chỉnh sửa (che chữ gốc → cắt khung → đổi khung → phụ đề → logo/watermark). Trả (đối số ffmpeg của các đầu vào phụ cần thêm
    (`-i ...`), các bước lọc, nhãn hình đầu ra, có phụ đề mềm không, chỉ số đầu vào phụ đề mềm). `n` = số đầu vào đã có (chỉ số đầu vào phụ bắt
    đầu từ đây), `src` = nhãn hình đầu vào của chuỗi (`[0:v:0]` khi chỉnh sửa riêng; nhãn đầu ra của bước dựng khi gộp vào một lệnh ffmpeg).
    Dùng chung cho `_build_ffmpeg` và bước dựng video của lồng tiếng."""
    dau_vao: list = []
    burn = bool(req.subtitles and req.subtitles.mode == "burn")
    soft = bool(req.subtitles and req.subtitles.mode == "soft")
    overlay = burn and dot_phu_de.available()      # ưu tiên tự vẽ bằng Pillow: không cần libass, có tuỳ chỉnh kiểu chữ
    if burn and not overlay and "subtitles" not in _lay_bo_loc_ffmpeg():
        raise HTTPException(400, "Máy chưa đốt được phụ đề cứng (thiếu Pillow và libass của ffmpeg). Hãy chọn phụ đề mềm hoặc xuất file .srt riêng.")

    # Khung hình xuất theo nền tảng: che chữ gốc ở toạ độ nguồn, rồi đổi khung, rồi phụ đề/logo vẽ trên khung đích
    # Cắt khung hình (crop): chỉ giữ vùng đã chọn; phần sau (đổi khung, phụ đề, logo) làm trên hình đã cắt
    hh = hinh_hoc_dau_ra(req, width, height)
    frame, crop_box, crop_scale = hh["frame"], hh["crop_box"], hh["crop_scale"]
    src_w, src_h, out_w, out_h = hh["src_w"], hh["src_h"], hh["out_w"], hh["out_h"]

    # Đầu vào phụ: logo rồi phụ đề mềm
    logo_idx = sub_idx = wm_idx = None
    if req.logo:
        lp = _giai_nguon(req.logo.source)
        dau_vao += ["-loop", "1", "-i", lp[0]]
        logo_idx, n = n, n + 1
    if req.watermark:
        if not dot_phu_de.available():
            raise HTTPException(400, "Watermark chữ cần Pillow (pip install -r requirements-local.txt).")
        wm = req.watermark
        try:
            png = dot_phu_de.render_text_image(wm.text, wm.font, wm.color, wm.outline_color, wm.outline, wm.bold, job_dir / "wm.png")
        except RuntimeError as e:
            raise HTTPException(400, str(e))
        dau_vao += ["-loop", "1", "-i", str(png)]
        wm_idx, n = n, n + 1
    if req.subtitles and not sidecar:
        srt = job_dir / "subs.srt"
        if _ghi_srt(srt, req.subtitles.cues, req.start, length) == 0:
            raise HTTPException(400, "Không có dòng phụ đề nào nằm trong đoạn đã chọn")
        if soft:
            dau_vao += ["-i", str(srt)]
            sub_idx, n = n, n + 1
    ov_idx = None
    if overlay and req.subtitles and not sidecar:
        if not out_w or not out_h:
            raise HTTPException(400, "Không đọc được kích thước hình để đốt phụ đề")
        lst, count = dot_phu_de.render_overlay(req.subtitles.cues, req.subtitles.style or SubStyle(), out_w, out_h,
                                            job_dir / "ov", req.start, length)
        if not count:
            raise HTTPException(400, "Không có dòng phụ đề nào nằm trong đoạn đã chọn")
        dau_vao += ["-f", "concat", "-safe", "0", "-i", str(lst)]
        ov_idx, n = n, n + 1

    # Vùng che theo lịch (chữ nhảy vị trí) và vùng có chữ đè: mỗi vùng thêm một chuỗi ảnh mặt nạ (và một chuỗi ảnh chữ đè) làm đầu vào, che trong CÙNG lệnh ffmpeg
    lop_vung: dict = {}
    if any(r.windows or r.replace for r in req.regions):
        if not width or not height:
            raise HTTPException(400, "Không đọc được kích thước hình để che chữ")
        tong = length or ((((v[2] or {}).get("duration") or 0) - req.start) if v else 0) or che_theo_cua_so.THOI_GIAN_MAC_DINH
        for i, r in enumerate(req.regions):
            if not (r.windows or r.replace):
                continue
            lop = che_theo_cua_so.chuan_bi(r, width, height, req.start, tong, job_dir / f"cua_so{i}")
            if lop is None:
                continue
            dau_vao += ["-f", "concat", "-safe", "0", "-i", str(lop["mat_na"])]
            lop["i_mat_na"], n = n, n + 1
            if lop["chu"] is not None:
                dau_vao += ["-f", "concat", "-safe", "0", "-i", str(lop["chu"])]
                lop["i_chu"], n = n, n + 1
            lop_vung[i] = lop

    # Bộ lọc hình: (che chữ gốc) rồi (đốt phụ đề) rồi (chèn logo); không có thì chép/mã hoá thẳng
    steps = []
    if req.regions:
        if not width or not height:
            raise HTTPException(400, "Không đọc được kích thước hình để xoá chữ/logo")
        for i, r in enumerate(req.regions):
            if i in lop_vung:
                steps += che_theo_cua_so.bo_loc(lop_vung[i], src, f"[r{i}]", f"z{i}")
            elif r.windows or r.replace:
                continue                                        # không có đoạn nào nằm trong video này: bỏ qua vùng, không báo lỗi
            else:
                steps.append(_region_filter(r, i, src, width, height, req.start, length))
            src = f"[r{i}]"
    if crop_box:
        cx, cy, cw, ch = crop_box
        chain = f"crop={cw}:{ch}:{cx}:{cy}"
        if crop_scale:
            chain += f",scale={crop_scale[0]}:{crop_scale[1]}:flags=lanczos"
        steps.append(f"{src}{chain},setsar=1[cr]")
        src = "[cr]"
    if frame:
        steps += _reframe_steps(src, src_w, src_h, frame[0], frame[1], req.fit)
        src = "[rf]"
    if overlay and ov_idx is not None:
        steps.append(f"{src}[{ov_idx}:v]overlay=0:0:eof_action=pass[bg]")
        src = "[bg]"
    elif burn:
        steps.append(f"{src}subtitles=subs.srt[bg]")
        src = "[bg]"
    # Các lớp chồng lên hình (logo rồi watermark chữ): (đầu vào, % chiều rộng, x, y, độ đậm)
    w = out_w or width or 1280
    overlays = []
    if req.logo:
        m = max(4, round(w * 0.02))
        x = f"{m}" if req.logo.position in ("tl", "bl") else f"W-w-{m}"
        y = f"{m}" if req.logo.position in ("tl", "tr") else f"H-h-{m}"
        if req.logo.x is not None and req.logo.y is not None:
            x = f"(W-w)*{min(max(req.logo.x, 0), 1):.4f}"
            y = f"(H-h)*{min(max(req.logo.y, 0), 1):.4f}"
        overlays.append((logo_idx, min(max(req.logo.size, 3), 60), x, y, req.logo.opacity))
    if req.watermark:
        wm = req.watermark
        tong_wm = length or ((((v[2] or {}).get("duration") or 0) - req.start) if v else 0)
        wx, wy = _toa_do_watermark(wm, tong_wm)
        overlays.append((wm_idx, min(max(wm.size, 3), 80), wx, wy, wm.opacity))
    if overlays:
        for k, (idx, size, x, y, opacity) in enumerate(overlays):
            lw = max(16, round(w * size / 100 / 2) * 2)
            op = min(max(opacity, 0.1), 1.0)
            label = "[vout]" if k == len(overlays) - 1 else f"[ov{k}]"
            steps.append(f"[{idx}:v]scale={lw}:-1,format=rgba,colorchannelmixer=aa={op:.2f}[lg{k}]")
            if "," in x or "," in y:                    # biểu thức dời chỗ có dấu phẩy: bọc nháy đơn để bộ phân tích chuỗi lọc không tách nó thành nhiều bộ lọc
                x, y = f"'{x}'", f"'{y}'"
            steps.append(f"{src}[lg{k}]overlay={x}:{y}:shortest=1{label}")
            src = label
    elif steps:
        steps[-1] = steps[-1].rsplit("[", 1)[0] + "[vout]"     # bước cuối đặt nhãn đầu ra
        src = "[vout]"
    return dau_vao, steps, src, soft, sub_idx


def _build_ffmpeg(job_dir: Path, req: EditJob, v, a, length: float | None, width: int | None, height: int | None = None, pre: Path | None = None) -> list:
    """`pre`: file trung gian do `che_vung_dong.ap_dung` dựng từ đoạn đã cắt của video nguồn (đã che xong các vùng di động / tái tạo). Có thì nó thay video nguồn
    (và tiếng, nếu tiếng cùng nguồn với hình), không cắt `-ss` lần nữa vì đã cắt sẵn; `req.regions` truyền vào chỉ còn các vùng làm bằng bộ lọc ffmpeg."""
    if req.mute and req.output in ("mp3", "m4a"):
        raise HTTPException(400, "Không thể xuất âm thanh khi đã tắt tiếng.")
    if pre is not None and v is not None:
        cung_nguon = bool(a and a[0] == v[0])
        v = (str(pre), "mp4", {"has_video": True, "has_audio": True, "vcodec": "h264", "acodec": "aac", "width": width, "height": height})
        if cung_nguon:
            a = v
    inputs = [x for x in (v, a if a and not req.mute and (not v or a[0] != v[0]) else None) if x]
    if not inputs:
        raise HTTPException(400, "Chưa chọn nguồn video hoặc âm thanh")

    cmd = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats"]
    for path, _, _ in inputs:
        if req.start > 0 and not (pre is not None and str(path) == str(pre)):
            cmd += ["-ss", f"{req.start:.3f}"]
        if length:
            cmd += ["-t", f"{length:.3f}"]
        if str(path).startswith("http"):
            cmd += ["-user_agent", CHUOI_DAI_DIEN_BILIBILI, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
        cmd += ["-i", str(path)]

    n = len(inputs)
    audio_idx = 1 if n > 1 else 0                  # đầu vào chứa tiếng
    sidecar = bool(req.subtitles and req.subtitles.mode == "file")
    if sidecar and _ghi_srt(job_dir / "subs.srt", req.subtitles.cues, req.start, length) == 0:
        raise HTTPException(400, "Không có dòng phụ đề nào nằm trong đoạn đã chọn")
    out = job_dir / f"out.{req.output}"

    def aac_ok(item) -> bool:                      # tiếng có thể chép thẳng (không mã hoá lại)?
        _, ext, probe = item
        return probe.get("acodec") in ("aac", "mp3") if probe else ext in ("m4a", "mp4")

    def h264_ok(item) -> bool:
        _, ext, probe = item
        return probe.get("vcodec") in ("h264", "hevc", "av1", "mpeg4") if probe else ext == "mp4"

    if req.output in ("mp3", "m4a"):
        cmd += ["-map", f"{audio_idx}:a:0", "-vn"]
        if req.output == "mp3":
            cmd += ["-c:a", "libmp3lame", "-q:a", "2"]
        elif aac_ok(inputs[audio_idx]) and not req.precise:
            cmd += ["-c:a", "copy"]
        else:
            cmd += ["-c:a", "aac", "-b:a", "192k"]
        return cmd + [str(out)]

    if v is None or (v[2] and not v[2].get("has_video")):
        raise HTTPException(400, "Nguồn không có hình để xuất mp4, hãy chọn xuất âm thanh.")
    dau_vao, steps, src, soft, sub_idx = _loc_hinh(job_dir, req, v, width, height, length, n, "[0:v:0]", sidecar)
    cmd += dau_vao
    if steps:
        cmd += ["-filter_complex", ";".join(steps), "-map", src]
    else:
        cmd += ["-map", "0:v:0"]
    cmd += ["-an"] if req.mute else ["-map", f"{audio_idx}:a:0?"]
    if soft:
        cmd += ["-map", f"{sub_idx}:0"]

    split = req.split_seconds
    if split and (soft or sidecar):
        raise HTTPException(400, "Chia thành nhiều phần chỉ dùng với phụ đề cứng (in lên hình) hoặc không phụ đề.")
    reencode_v = req.precise or bool(steps) or not h264_ok(inputs[0]) or bool(split)
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"] if reencode_v else ["-c:v", "copy"]
    if not req.mute:
        cmd += ["-c:a", "copy"] if (aac_ok(inputs[audio_idx]) and not req.precise and not split) else ["-c:a", "aac", "-b:a", "192k"]
    if soft:
        lang = "vie" if req.subtitles.lang.startswith("vi") else "und"
        cmd += ["-c:s", "mov_text", "-metadata:s:s:0", f"language={lang}"]
    if split:
        # Khung then chốt đúng mốc mỗi `split` giây rồi cắt phân đoạn: một lệnh ra part_000.mp4, part_001.mp4...
        # segment_time_delta: muxer chỉ cắt ở khung có pts > mốc, nên keyframe đúng mốc bị bỏ qua và phần đầu dài hơn
        # (đo: 25 giây chia 10 giây ra 18,4 + 6,7); cho sai số nhỏ thì ra đúng 10 + 10 + 5.
        return cmd + ["-force_key_frames", f"expr:gte(t,n_forced*{split})", "-f", "segment", "-segment_time", str(split),
                      "-segment_time_delta", "0.05", "-reset_timestamps", "1", "-segment_format", "mp4",
                      "-segment_format_options", "movflags=+faststart", str(job_dir / "part_%03d.mp4")]
    return cmd + ["-movflags", "+faststart", str(out)]


EDIT_PARAMS_MAX_BYTES = 1_500_000    # thông số lưu cùng mục Kho: quá lớn (phụ đề dài) thì bỏ phần phụ đề


def edit_params(req: EditJob) -> dict:
    """Thông số chỉnh sửa lưu cùng mục Kho để mở lại thấy lại: toàn bộ yêu cầu trừ nguồn (nguồn là chính mục Kho)."""
    d = req.model_dump(mode="json", exclude={"video", "audio"})
    if len(json.dumps(d, ensure_ascii=False)) > EDIT_PARAMS_MAX_BYTES:
        d["subtitles"] = None
    return d


def _finalize_parts(job: dict, job_dir: Path) -> None:
    """Xuất chia phần: ffmpeg ra part_001.mp4, part_002.mp4...; một phần thì đổi thành out.mp4, nhiều phần thì gói
    out.zip (mp4 đã nén nên không nén lại) và ghi `parts_info` để tải từng phần."""
    parts = sorted(job_dir.glob("part_*.mp4"))
    if not parts:
        return
    if len(parts) == 1:
        parts[0].replace(job_dir / "out.mp4")
        return
    base = Path(job["name"]).stem
    info, t = [], 0.0
    for n, p in enumerate(parts, 1):
        try:
            dur = float(_do_file(str(p)).get("duration") or 0)
        except Exception:
            dur = 0.0
        info.append({"n": n, "name": f"{base}-p{n}.mp4", "file": p.name, "size": p.stat().st_size,
                     "start": round(t, 2), "end": round(t + dur, 2), "duration": round(dur, 2)})
        t += dur
    with zipfile.ZipFile(job_dir / "out.zip", "w", zipfile.ZIP_STORED) as z:
        for x in info:
            z.write(job_dir / x["file"], x["name"])
    job["parts_info"] = info
    job["name"] = f"{base}.zip"


def _mark_library_edit(job: dict, out: Path) -> None:
    """Xuất từ Kho xong: đánh dấu mục "đã chỉnh sửa" kèm thông số, và (nếu bật) lưu bản xuất vào Kho thay cho bản
    chỉnh sửa trước đó (chia phần thì lưu từng phần). Lỗi chỉ ghi chú vào tác vụ, không làm hỏng việc xuất."""
    info = job.get("lib_edit")
    if not info:
        if job.get("mark_item"):                    # xuất từ video đã lồng tiếng của một mục Kho: chỉ ghi dấu bước, không có thông số để mở lại
            try:
                from backend.dung_video.services import quy_trinh_chuan
                if quy_trinh_chuan.record_manual(job["mark_item"], "edit", "Đã chỉnh sửa (thủ công)"):
                    job["marked"] = True
                else:
                    job["note"] = "Chưa đánh dấu được video trong Kho: không tìm thấy mục."
            except Exception as e:
                job["note"] = f"Chưa đánh dấu được video trong Kho: {str(e)[:120]}"
        return
    from backend.kho_video.services import kho as lib
    try:
        product_ids: list = []
        if info.get("save"):
            title = Path(job["name"]).stem
            parts = job.get("parts_info")
            if parts:
                product_ids = lib.save_edit_products(info["item_id"], [
                    (out.parent / x["file"], f"{title} · phần {x['n']}/{len(parts)}", x.get("duration") or None) for x in parts])
            else:
                product_ids = lib.save_edit_products(info["item_id"], [(out, title, info.get("duration"))])
        p = info["params"]
        lib.set_edit(info["item_id"], {
            "format": p.get("format"), "fit": p.get("fit"), "output": p.get("output"), "name": p.get("name"),
            "product_id": product_ids[0] if product_ids else None, "product_ids": product_ids, "params": p,
        })
        from backend.dung_video.services import quy_trinh_chuan
        quy_trinh_chuan.record_manual(info["item_id"], "edit", "Đã chỉnh sửa (thủ công)")   # hiện xanh ở "Các bước xử lý" của video
        job["marked"] = True
    except Exception as e:
        job["note"] = f"Chưa đánh dấu được video trong Kho: {str(e)[:120]}"


PHAN_TRAM_BUOC_CHE = 70.0      # tác vụ có bước che vùng di động: bước đó chiếm 0..70% thanh tiến độ, ffmpeg chính 70..99%


def _run_edit_job(jid: str, cmd: list, job_dir: Path, length: float | None, buoc_truoc=None) -> None:
    """`buoc_truoc(job, tien_do, dang_ky)`: việc làm TRƯỚC ffmpeg chính (che vùng di động / tái tạo, xem che_vung_dong), chạy trong cùng khe xử lý. Ném lỗi thì tác vụ lỗi."""
    job = _cac_tac_vu[jid]
    with _khe_bien_tap:
        if job.get("cancel"):
            job["status"] = "error"; job["error"] = "Đã huỷ"
            return
        job["status"] = "running"
        goc_tien_do = 0.0
        if buoc_truoc is not None:
            job["stage"] = "Đang che vùng theo vật thể..."
            try:
                buoc_truoc(job, lambda p: job.__setitem__("percent", max(job.get("percent") or 0.0, min(PHAN_TRAM_BUOC_CHE, p * PHAN_TRAM_BUOC_CHE / 100))),
                           lambda tt: job.__setitem__("proc", tt))
            except Exception as e:
                job["status"] = "error"
                job["error"] = "Đã huỷ" if job.get("cancel") or str(e) == "Đã huỷ" else (getattr(e, "detail", None) or str(e))[:300]
                return
            finally:
                job.pop("proc", None)
            if job.get("cancel"):
                job["status"], job["error"] = "error", "Đã huỷ"
                return
            goc_tien_do = PHAN_TRAM_BUOC_CHE
            job["percent"] = goc_tien_do
            job["stage"] = "Đang xuất video..."
        log = open(job_dir / "ffmpeg.log", "w")
        try:
            proc = subprocess.Popen(cmd, cwd=job_dir, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8", errors="replace")
            job["proc"] = proc
            for line in proc.stdout:
                if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                    try:
                        t = int(line.split("=")[1]) / 1_000_000
                    except ValueError:
                        continue
                    if length:
                        job["percent"] = max(goc_tien_do, min(99.0, goc_tien_do + t / length * (100.0 - goc_tien_do)))
            proc.wait()
        except Exception as e:
            job["status"], job["error"] = "error", str(e)[:200]
            return
        finally:
            log.close()
            job.pop("proc", None)
        if job.get("split") and proc.returncode == 0 and not job.get("cancel"):
            _finalize_parts(job, job_dir)
        out = next(job_dir.glob("out.*"), None)
        if job.get("cancel"):
            job["status"], job["error"] = "error", "Đã huỷ"
        elif proc.returncode != 0 or not out or not out.exists():
            tail = (job_dir / "ffmpeg.log").read_text(errors="ignore").strip().splitlines()[-3:]
            job["status"], job["error"] = "error", "ffmpeg lỗi: " + " | ".join(tail)[:300]
        else:
            _mark_library_edit(job, out)                    # trước khi báo xong để giao diện hỏi lại là thấy dấu ngay
            try:                                            # kích thước thật của bản xuất, để giao diện ghi rõ đang ở độ phân giải nào
                probe = _do_file(str(out)) if out.suffix == ".mp4" else {}
                if probe.get("width") and probe.get("height"):
                    job["video"] = {"width": probe["width"], "height": probe["height"]}
            except Exception:
                pass
            job.update(status="done", percent=100.0, size=out.stat().st_size, filename=out.name)
