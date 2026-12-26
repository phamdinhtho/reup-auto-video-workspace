"""Chia, cắt đoạn và nối video trong Kho bằng ffmpeg; kết quả lưu ngược vào Kho (nhóm AutoReup / Đã xử lý).

Chỉ nhận mã mục trong Kho (qua library.source_path, đường dẫn luôn nằm trong thư mục kho). Ghi mã hoá lại để cắt
đúng khung hình và ghép được các clip khác độ phân giải/codec. Mục lưu tách riêng hình và tiếng được ghép khi xử lý.
"""

from pathlib import Path
import shutil
import subprocess
import threading
import time

from fastapi import HTTPException

from backend.kho_video.services import kho as lib
from backend.shared.tac_vu.co_so_tac_vu import _khe_bien_tap, _do_file, _yeu_cau_bien_tap
from backend.shared.constants.cau_hinh import FFMPEG
from backend.database.luu_tru import tao_ma_moi


SPLIT_MAX_PARTS = 20
JOIN_MAX_CLIPS = 20
OUT_PLATFORM = lib.PRODUCT_PLATFORM
OUT_CHANNEL = "Đã xử lý"
JOIN_MAX_SIDE = 1920


class _Cancelled(Exception):
    pass


def _clip(item_id: str) -> dict:
    """Thông tin một mục trong Kho dùng làm đầu vào: đường dẫn hình, đường dẫn tiếng riêng (nếu có), thời lượng, kích thước."""
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    video, _ = lib.source_path(item_id, "video")
    audio = lib.source_path(item_id, "audio")[0] if item.get("audio_rel") else None
    try:
        info = _do_file(video)
    except Exception:
        raise HTTPException(422, f"Không đọc được video \"{(item.get('title') or '')[:60]}\"")
    if not info.get("has_video") or not info.get("duration"):
        raise HTTPException(422, f"\"{(item.get('title') or '')[:60]}\" không có hình hoặc không đọc được thời lượng")
    has_audio = bool(audio) or bool(info.get("has_audio"))
    return {"id": item_id, "title": item.get("title") or "video", "video": video, "audio": audio, "has_audio": has_audio,
            "duration": float(info["duration"]), "width": info.get("width") or 1280, "height": info.get("height") or 720}


def _new_media_job(title: str, key: str) -> tuple:
    job_id = tao_ma_moi()
    job = {"status": "queued", "percent": 0, "url": "", "key": key, "platform": OUT_PLATFORM, "title": title,
           "item": None, "error": None, "cancel": False, "created": time.time()}
    with lib._jobs_lock:
        lib._jobs[job_id] = job
    return job_id, job


def _run_ffmpeg(job: dict, cmd: list, total: float, lo: float, hi: float, log: Path) -> None:
    """Chạy ffmpeg, đọc tiến độ từ -progress, kiểm tra huỷ giữa chừng."""
    with open(log, "w") as errf:
        proc = subprocess.Popen(cmd + ["-progress", "pipe:1", "-nostats"], stdout=subprocess.PIPE, stderr=errf, text=True, encoding="utf-8", errors="replace")
        try:
            for line in proc.stdout:
                if job["cancel"]:
                    raise _Cancelled()
                if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                    try:
                        sec = int(line.split("=")[1]) / 1_000_000
                    except ValueError:
                        continue
                    job["percent"] = min(hi - 1, lo + (hi - lo) * sec / max(total, 0.1))
        except _Cancelled:
            proc.terminate()
            raise
        finally:
            proc.wait()
    if proc.returncode != 0:
        tail = log.read_text(errors="ignore").strip().splitlines()[-2:]
        raise RuntimeError("ffmpeg lỗi: " + " | ".join(tail)[:200])


def _inputs(clips: list) -> tuple:
    """Danh sách đầu vào ffmpeg và chỉ số (hình, tiếng) của từng clip. Tiếng riêng là một đầu vào khác."""
    cmd, idx, n = [], [], 0
    for c in clips:
        v = n
        cmd += ["-i", c["video"]]
        n += 1
        a = None
        if c["audio"]:
            a = n
            cmd += ["-i", c["audio"]]
            n += 1
        elif c["has_audio"]:
            a = v
        idx.append((v, a))
    return cmd, idx


def _register(job_id: str, job: dict, final: Path, rel: str, title: str, duration: float, item_id: str, goc: dict | None = None) -> None:
    """Ghi mục mới vào chỉ mục Kho. `goc`: mục mà video này là một PHẦN của nó, lấy luôn ảnh bìa gốc của mục đó; không có thì ảnh là khung hình đầu."""
    thumb = final.with_suffix(".jpg")
    has_thumb = lib.chep_anh_bia_goc(goc, thumb) or subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", "0.5" if duration > 1 else "0",
                                "-i", str(final), "-frames:v", "1", "-vf", "scale=480:-2", str(thumb)],
                               capture_output=True).returncode == 0 and thumb.is_file()
    info = {}
    try:
        info = _do_file(str(final))
    except Exception:
        pass
    item = {
        "id": item_id, "key": f"local:{item_id}", "url": "", "platform": OUT_PLATFORM, "title": title[:300], "channel": OUT_CHANNEL,
        "channel_url": None, "description": "", "duration": info.get("duration") or duration, "width": info.get("width"), "height": info.get("height"),
        "ext": "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
        "thumb_rel": thumb.relative_to(lib.LIBRARY_DIR).as_posix() if has_thumb else None,
        "size": final.stat().st_size, "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
    }
    with lib._index_lock:
        items = lib._load_index()
        items.append(item)
        lib._save_index(items)
    job["item"] = lib.public_item(item)


# ---------------------------------------------------------------- chia
def _split_worker(job_id: str, clip: dict, parts: int) -> None:
    job = lib._jobs[job_id]
    tmp = lib.LIBRARY_DIR / OUT_PLATFORM / f".tmp-{job_id}"
    try:
        with _khe_bien_tap:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "processing"
            tmp.mkdir(parents=True, exist_ok=True)
            dur = clip["duration"]
            cuts = [round(dur * k / parts, 3) for k in range(1, parts)]
            cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *_inputs([clip])[0],
                   "-map", "0:v:0"]
            if clip["audio"]:
                cmd += ["-map", "1:a:0"]
            elif clip["has_audio"]:
                cmd += ["-map", "0:a:0?"]
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-force_key_frames", ",".join(f"{t:.3f}" for t in cuts),
                    "-c:a", "aac", "-b:a", "160k",
                    "-f", "segment", "-segment_times", ",".join(f"{t:.3f}" for t in cuts), "-reset_timestamps", "1",
                    "-segment_format_options", "movflags=+faststart", str(tmp / "p%02d.mp4")]
            _run_ffmpeg(job, cmd, dur, 0, 95, tmp / "ffmpeg.log")
            outs = sorted(tmp.glob("p*.mp4"))
            if len(outs) < 2:
                raise RuntimeError("Không chia được video (kết quả ít hơn 2 phần).")
            first = None
            for k, src in enumerate(outs, 1):
                item_id = tao_ma_moi()
                title = f"{clip['title']} (phần {k}/{len(outs)})"
                rel = lib._rel_for(OUT_PLATFORM, OUT_CHANNEL, title, "mp4", item_id)
                final = lib.LIBRARY_DIR / rel
                final.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), final)
                _register(job_id, job, final, rel, title, dur / len(outs), item_id, goc=lib.get_item(clip["id"]))
                first = first or job["item"]
                job["percent"] = 95 + 5 * k / len(outs)
            job["item"] = first
            job.update(percent=100, status="done", parts=len(outs))
    except _Cancelled:
        job["status"] = "cancelled"
    except Exception as e:
        job["status"], job["error"] = "error", f"Không chia được video: {str(e)[:200]}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def start_split(item_id: str, parts: int) -> dict:
    lib.require_library()
    _yeu_cau_bien_tap()
    if not 2 <= parts <= SPLIT_MAX_PARTS:
        raise HTTPException(400, f"Chia từ 2 đến {SPLIT_MAX_PARTS} phần")
    clip = _clip(item_id)
    if clip["duration"] / parts < 1.0:
        raise HTTPException(400, "Video quá ngắn để chia thành chừng này phần (mỗi phần cần ít nhất 1 giây)")
    job_id, _ = _new_media_job(f"Chia: {clip['title']}", f"split:{item_id}:{parts}")
    threading.Thread(target=_split_worker, args=(job_id, clip, parts), daemon=True).start()
    return {"job_id": job_id}


# ---------------------------------------------------------------- cắt một đoạn
def _gio_phut(giay: float) -> str:
    giay = int(round(giay))
    return f"{giay // 3600}:{giay % 3600 // 60:02d}:{giay % 60:02d}" if giay >= 3600 else f"{giay // 60}:{giay % 60:02d}"


def _nhan_doan(start: float, length: float) -> str:
    """Nhãn nối vào tên video mới: '10 phút đầu', '90 giây đầu' hoặc 'đoạn 5:00-15:00'."""
    if start < 0.5:
        if length >= 60 and abs(length / 60 - round(length / 60)) < 0.01:
            return f"{round(length / 60)} phút đầu"
        return f"{round(length)} giây đầu"
    return f"đoạn {_gio_phut(start)}-{_gio_phut(start + length)}"


def _trim_cmd(clip: dict, start: float, length: float, out: Path) -> list:
    """Cắt [start, start + length) giây, mã hoá lại để đúng khung hình đầu và cuối. `-ss` đặt TRƯỚC `-i` (tua nhanh tới mốc,
    ffmpeg vẫn giải mã từ khung khoá trước đó nên hình đầu đúng); hình và tiếng riêng (Bilibili) dùng chung một mốc."""
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{start:.3f}", "-i", clip["video"]]
    if clip["audio"]:
        cmd += ["-ss", f"{start:.3f}", "-i", clip["audio"]]
    cmd += ["-map", "0:v:0"]
    if clip["audio"]:
        cmd += ["-map", "1:a:0"]
    elif clip["has_audio"]:
        cmd += ["-map", "0:a:0?"]
    return cmd + ["-t", f"{length:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                  "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]


def _trim_worker(job_id: str, clip: dict, start: float, length: float, title: str) -> None:
    job = lib._jobs[job_id]
    part = None
    try:
        with _khe_bien_tap:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "processing"
            item_id = tao_ma_moi()
            rel = lib._rel_for(OUT_PLATFORM, OUT_CHANNEL, title, "mp4", item_id)
            final = lib.LIBRARY_DIR / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            part = final.with_name(final.stem + ".part.mp4")
            _run_ffmpeg(job, _trim_cmd(clip, start, length, part), length, 0, 98, part.with_suffix(".log"))
            part.with_suffix(".log").unlink(missing_ok=True)
            shutil.move(str(part), final)
            part = None
            _register(job_id, job, final, rel, title, length, item_id)
            job.update(percent=100, status="done")
    except _Cancelled:
        job["status"] = "cancelled"
    except Exception as e:
        job["status"], job["error"] = "error", f"Không cắt được video: {str(e)[:200]}"
    finally:
        if part is not None:
            part.unlink(missing_ok=True)
            part.with_suffix(".log").unlink(missing_ok=True)
            lib._prune_empty_dirs(part.parent)


def start_trim(item_id: str, start: float, length: float, name: str = "") -> dict:
    """Cắt một đoạn của mục Kho thành MỘT mục video mới (khoá `local:<mã>`, nhóm AutoReup / Đã xử lý); mục gốc không bị đụng tới."""
    lib.require_library()
    _yeu_cau_bien_tap()
    clip = _clip(item_id)
    if start >= clip["duration"] - 1.0:
        raise HTTPException(400, f"Điểm bắt đầu vượt quá thời lượng video ({_gio_phut(clip['duration'])})")
    if start + length > clip["duration"] + 0.5:
        raise HTTPException(400, f"Đoạn cần cắt dài hơn phần video còn lại (video dài {_gio_phut(clip['duration'])}, "
                                 f"từ {_gio_phut(start)} chỉ còn {_gio_phut(clip['duration'] - start)})")
    clean = lib._safe_name(name, "", 100) if name else ""
    title = clean or f"{clip['title']} ({_nhan_doan(start, length)})"
    job_id, _ = _new_media_job(f"Cắt: {title}", f"trim:{item_id}:{start:.3f}:{length:.3f}")
    threading.Thread(target=_trim_worker, args=(job_id, clip, start, length, title), daemon=True).start()
    return {"job_id": job_id}


# ---------------------------------------------------------------- nối
def _join_cmd(clips: list, out: Path) -> list:
    first = clips[0]
    k = min(1.0, JOIN_MAX_SIDE / max(first["width"], first["height"]))
    w = max(2, round(first["width"] * k / 2) * 2)
    h = max(2, round(first["height"] * k / 2) * 2)
    in_cmd, idx = _inputs(clips)
    steps, labels = [], []
    for n, (c, (vi, ai)) in enumerate(zip(clips, idx)):
        steps.append(f"[{vi}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                     f"setsar=1,fps=30,format=yuv420p[v{n}]")
        if ai is not None:
            steps.append(f"[{ai}:a:0]aresample=44100,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a{n}]")
        else:   # clip không có tiếng: chèn im lặng đúng thời lượng để các clip sau không lệch
            steps.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{c['duration']:.3f},asetpts=PTS-STARTPTS[a{n}]")
        labels.append(f"[v{n}][a{n}]")
    steps.append("".join(labels) + f"concat=n={len(clips)}:v=1:a=1[vout][aout]")
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *in_cmd,
            "-filter_complex", ";".join(steps), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]


def _join_worker(job_id: str, clips: list, name: str) -> None:
    job = lib._jobs[job_id]
    part = None
    try:
        with _khe_bien_tap:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "processing"
            item_id = tao_ma_moi()
            title = name or f"{clips[0]['title']} (nối {len(clips)} clip)"
            rel = lib._rel_for(OUT_PLATFORM, OUT_CHANNEL, title, "mp4", item_id)
            final = lib.LIBRARY_DIR / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            part = final.with_name(final.stem + ".part.mp4")
            total = sum(c["duration"] for c in clips)
            _run_ffmpeg(job, _join_cmd(clips, part), total, 0, 98, part.with_suffix(".log"))
            part.with_suffix(".log").unlink(missing_ok=True)
            shutil.move(str(part), final)
            part = None
            _register(job_id, job, final, rel, title, total, item_id)
            job.update(percent=100, status="done")
    except _Cancelled:
        job["status"] = "cancelled"
    except Exception as e:
        job["status"], job["error"] = "error", f"Không nối được video: {str(e)[:200]}"
    finally:
        if part is not None:
            part.unlink(missing_ok=True)
            part.with_suffix(".log").unlink(missing_ok=True)
            lib._prune_empty_dirs(part.parent)


def start_join(item_ids: list, name: str = "") -> dict:
    lib.require_library()
    _yeu_cau_bien_tap()
    ids = list(dict.fromkeys(item_ids))                # bỏ mã trùng, giữ thứ tự chọn
    if not 2 <= len(ids) <= JOIN_MAX_CLIPS:
        raise HTTPException(400, f"Nối từ 2 đến {JOIN_MAX_CLIPS} video")
    clips = [_clip(i) for i in ids]
    clean = lib._safe_name(name, "", 100) if name else ""
    job_id, _ = _new_media_job(f"Nối {len(clips)} clip", "join:" + ",".join(ids))
    threading.Thread(target=_join_worker, args=(job_id, clips, clean), daemon=True).start()
    return {"job_id": job_id}
