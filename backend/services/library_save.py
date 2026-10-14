"""Kho: lưu video vào thư mục kho từ một link hoặc một lô link (phần lõi của Kho ở services/library.py).

Chỉ nhận link trang video của nền tảng được hỗ trợ: server tự phân tích (analyze_or_raise) rồi tải `direct_url` hoặc
hai luồng hình/tiếng riêng; không nhận URL CDN hay đường dẫn từ trình duyệt. Crawl cả kênh nằm ở library_crawl.py,
dùng lại _check_link/_new_job/_run_job ở đây.
"""

import os
from pathlib import Path
import re
import shutil
import threading
import time

from fastapi import HTTPException
import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import TransportError

from backend.config import BILIBILI_UA, LIBRARY_MAX_FPS
from backend.services import library as lib      # LIBRARY_DIR đọc qua lib. để thấy giá trị đã được ghi đè (test)
from backend.services.analyze import DESCRIPTION_MAX, analyze_or_raise
from backend.services.library import (
    ACTIVE_STATUSES, _index_lock, _jobs, _jobs_lock, _load_index, _prune_empty_dirs, _rel_for, _safe_name,
    _save_index, find_by_key, public_item, require_library, video_key,
)
from backend.services.platforms import detect_platform
from backend.services.store import new_id


LIBRARY_PARALLEL = 2          # số video lưu cùng lúc
THUMB_MAX_BYTES = 3 * 1024 * 1024
CRAWL_PAUSE = 1.5             # nghỉ giữa hai video (lô, crawl) để nền tảng không chặn
_slots = threading.Semaphore(LIBRARY_PARALLEL)


class _Cancelled(Exception):
    pass


def _open(ydl, url: str, headers: dict | None = None):
    return ydl.urlopen(Request(url, headers={"User-Agent": BILIBILI_UA, **(headers or {})}))


def _fetch_thumb(url: str, dest: Path) -> bool:
    """Ảnh xem trước (tuỳ chọn): lỗi thì bỏ qua, kho vẫn dùng được."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return False
    ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 15})
    try:
        up = _open(ydl, url)
        data = up.read(THUMB_MAX_BYTES + 1)
        up.close()
        if not data or len(data) > THUMB_MAX_BYTES:
            return False
        dest.write_bytes(data)
        return True
    except Exception:
        return False
    finally:
        ydl.close()


STREAM_CHUNK = 4 * 1024 * 1024        # mỗi yêu cầu Range xin tối đa từng này byte: CDN hay cắt kết nối dài (Bilibili ~0,5 MB)
STREAM_CHUNK_MAX = 32 * 1024 * 1024   # đoạn Range lớn dần tới mức này khi CDN không cắt (về STREAM_CHUNK sau mỗi lỗi)
STREAM_STALL_RETRIES = 30           # số lần thử lại liên tiếp mà không tải thêm được byte nào thì bỏ cuộc (~25 phút kiên nhẫn)
STREAM_BACKOFF_MAX = 60               # giây: trần thời gian nghỉ giữa hai lần thử (CDN ẩn danh hay đóng kết nối mới hàng phút)
STREAM_FREE_MARGIN = 512 * 1024 * 1024   # chừa ngần này trống trên ổ khi tải một luồng lớn
STREAM_READ = 16 * 1024               # đọc theo khối nhỏ: khi kết nối bị cắt, thư viện mạng bỏ cả khối đang đệm dở, nên khối
                                      # lớn (256 KiB) làm mất hết tiến độ nếu CDN chỉ trả ~70 KB mỗi kết nối (đã gặp ở Bilibili)


def _sleep_cancellable(job: dict, seconds: float) -> None:
    """Nghỉ `seconds` giây nhưng kiểm tra huỷ mỗi giây (thời gian chờ dài không làm nút Huỷ mất tác dụng)."""
    end = time.time() + seconds
    while True:
        if job["cancel"]:
            raise _Cancelled()
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(1.0, left))


def _download_stream(url: str, headers: dict | None, dest: Path, job: dict, lo: int, hi: int) -> int:
    """Tải một URL CDN về `dest` (file .part), cập nhật job[\"percent\"] trong khoảng lo..hi; trả số byte đã tải.

    Tải theo từng đoạn Range (STREAM_CHUNK) và nối tiếp từ chỗ đã tải khi kết nối bị cắt giữa chừng (IncompleteRead,
    ngắt kết nối...), nên một CDN hay ngắt không làm hỏng cả video. Nguồn không hỗ trợ Range (trả 200) thì đọc trọn
    một lượt; bị cắt giữa chừng thì thử lại và bắt đầu lại từ đầu."""
    done = 0
    total = 0
    stalls = 0
    span = STREAM_CHUNK             # cỡ đoạn Range đang xin
    ydl = None                      # MỘT phiên cho cả file: giữ kết nối, không bắt tay TLS lại mỗi đoạn (đã đo: 3 lần nhanh hơn)
    fresh = True                    # phiên chưa phục vụ đoạn nào (lỗi ở phiên đã dùng có thể chỉ là kết nối cũ bị CDN đóng)
    with open(dest, "wb") as f:
        while True:
            hdrs = dict(headers or {})
            hdrs["Range"] = f"bytes={done}-{done + span - 1}"
            if ydl is None:
                ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
                fresh = True
            got = 0
            status = 200
            try:
                up = _open(ydl, url, hdrs)   # TikTok cần cookie của phiên phân tích
                status = int(getattr(up, "status", None) or 200)
                if status == 200 and done:    # nguồn bỏ qua Range: ghi đè từ đầu, không nối vào dữ liệu cũ
                    f.seek(0)
                    f.truncate()
                    done = 0
                if status == 206:
                    m = re.match(r"bytes (\d+)-(\d+)/(\d+|\*)", up.headers.get("Content-Range") or "")
                    if m and m.group(3).isdigit():
                        total = int(m.group(3))
                else:
                    total = int(up.headers.get("Content-Length") or 0)
                if total and total - done > shutil.disk_usage(dest.parent).free - STREAM_FREE_MARGIN:
                    up.close()
                    raise RuntimeError(f"Ổ đĩa không đủ chỗ trống để lưu video này (cần khoảng {total // 1048576} MB).")
                try:
                    while chunk := up.read(STREAM_READ):
                        if job["cancel"]:
                            raise _Cancelled()
                        f.write(chunk)
                        done += len(chunk)
                        got += len(chunk)
                        if total:
                            job["percent"] = min(hi - 1, lo + round(done * (hi - lo) / total))
                finally:
                    up.close()
            except _Cancelled:
                ydl.close()
                raise
            except Exception as e:
                code = getattr(e, "status", None)
                reused_stale = not got and not fresh and isinstance(e, TransportError)   # kết nối dùng lại bị CDN đóng ngầm
                ydl.close()
                ydl = None                     # kết nối nghi hỏng: lần thử sau dùng phiên mới
                span = STREAM_CHUNK
                if code == 416 and done:       # đã xin vượt quá cuối file: coi như đã đủ
                    break
                if code in (400, 401, 403, 404, 410):   # lỗi hẳn (link hết hạn/không có quyền): thử lại vô ích
                    raise
                if reused_stale:               # mở phiên mới và thử ngay một lần, không tính vào số lần đứng yên
                    continue
                stalls = 0 if got else stalls + 1
                if stalls > STREAM_STALL_RETRIES:
                    raise
                f.flush()
                wait = 0.5 if got else min(3 * stalls, STREAM_BACKOFF_MAX)   # còn nhận được dữ liệu thì nối ngay, chỉ nghỉ dài khi đứng yên
                print(f"Tải luồng bị ngắt ({type(e).__name__}) ở {done} byte, thử lại sau {wait}s (lần {stalls})")
                _sleep_cancellable(job, wait)
                continue
            fresh = False
            if status == 206 and got >= span:       # CDN không cắt: xin đoạn lớn hơn cho đỡ tốn lượt yêu cầu
                span = min(span * 2, STREAM_CHUNK_MAX)
            stalls = 0 if got else stalls + 1
            if status != 206:                  # đọc trọn một lượt (nguồn không hỗ trợ Range)
                break
            if total and done >= total:
                break
            if not got and stalls > STREAM_STALL_RETRIES:
                break
    if ydl is not None:
        ydl.close()
    if done == 0:
        raise RuntimeError("Nền tảng trả về file rỗng (link có thể gắn với IP/header).")
    if total and done < total:
        raise RuntimeError(f"Tải chưa đủ: {done} / {total} byte (nền tảng cắt kết nối).")
    return done

def _run_job(job_id: str, url: str, platform: str, key: str, profile_id: str | None = None) -> None:
    job = _jobs[job_id]
    parts = []   # file .part đang ghi dở: xoá hết khi lỗi/huỷ
    try:
        with _slots:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "analyzing"
            _, data = analyze_or_raise(url, LIBRARY_MAX_FPS)
            direct = data.get("direct_url")
            split = None if direct else data.get("split")
            if not direct and not split:
                raise HTTPException(422, "Video này không có luồng tải trực tiếp nên chưa lưu vào kho được.")
            job["title"] = data.get("title")
            dl = data.get("_dl") or {}
            item_id = new_id()
            title = data.get("title") or ""
            audio_rel = audio_ext = None
            if split:   # hình và tiếng riêng: lưu thành hai file, không ghép
                ext = re.sub(r"[^a-z0-9]", "", (split["video"].get("ext") or "mp4").lower())[:5] or "mp4"
                audio_ext = re.sub(r"[^a-z0-9]", "", (split["audio"].get("ext") or "m4a").lower())[:5] or "m4a"
                short = _safe_name(title, "video", 66)   # chừa chỗ cho hậu tố, để không bị cắt mất khi tiêu đề dài
                rel = _rel_for(platform, data.get("channel") or "", f"{short} (hình)", ext, item_id)
                audio_rel = _rel_for(platform, data.get("channel") or "", f"{short} (tiếng)", audio_ext, item_id)
            else:
                ext = re.sub(r"[^a-z0-9]", "", (data.get("ext") or "mp4").lower())[:5] or "mp4"
                rel = _rel_for(platform, data.get("channel") or "", title, ext, item_id)
            final = lib.LIBRARY_DIR / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            part = final.with_name(final.name + ".part")
            parts.append(part)

            job["status"] = "downloading"
            if split:
                vurl, aurl = split["video"]["url"], split["audio"]["url"]
                size = _download_stream(vurl, dl.get(vurl), part, job, 0, 90)   # luồng hình chiếm phần lớn dung lượng
                audio_final = lib.LIBRARY_DIR / audio_rel
                audio_part = audio_final.with_name(audio_final.name + ".part")
                parts.append(audio_part)
                size += _download_stream(aurl, dl.get(aurl), audio_part, job, 90, 100)
                os.replace(audio_part, audio_final)
            else:
                size = _download_stream(direct, dl.get(direct), part, job, 0, 100)
            os.replace(part, final)
            parts.clear()

            thumb_path = final.with_suffix(".jpg")
            has_thumb = _fetch_thumb(data.get("thumbnail") or "", thumb_path)
            width, height = lib.probe_size(final)          # kích thước thật của file, không phải độ cao lúc phân tích
            item = {
                "id": item_id, "key": key, "url": url, "platform": platform,
                "title": (data.get("title") or "")[:300], "channel": (data.get("channel") or "")[:120],
                "channel_url": (data.get("channel_url") or "")[:300] or None,
                "description": (data.get("description") or "")[:DESCRIPTION_MAX],
                "duration": data.get("duration"), "width": width, "height": height or data.get("download_height"),
                "fps": data.get("download_fps"),
                "ext": ext, "audio_rel": audio_rel, "audio_ext": audio_ext, "rel": rel, "thumb_rel": thumb_path.relative_to(lib.LIBRARY_DIR).as_posix() if has_thumb else None,
                "size": size,
                "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            }
            if profile_id:
                item["profile_id"] = profile_id            # kênh đã lưu mà video được lấy về từ đó (crawl)
            with _index_lock:
                items = _load_index()
                items.append(item)
                _save_index(items)
            job["item"] = public_item(item)
            job["percent"] = 100
            job["status"] = "done"
    except _Cancelled:
        job["status"] = "cancelled"
    except HTTPException as e:
        job["status"], job["error"] = "error", str(e.detail)
    except Exception as e:
        job["status"], job["error"] = "error", f"Không lưu được video vào kho: {str(e)[:200]}"
    finally:
        for part in parts:
            try:
                part.unlink()
            except OSError:
                pass
            _prune_empty_dirs(part.parent)


def _check_link(url: str) -> tuple:
    """(nền tảng, khoá video) của một link trang video; lỗi nếu nền tảng không hỗ trợ."""
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili")
    if platform == "Kuaishou":
        raise HTTPException(422, "Kuaishou (快手) sắp được hỗ trợ, hiện chưa lưu được link này.")
    return platform, video_key(url)


def _new_job(url: str, platform: str, key: str) -> tuple:
    """Đăng ký tác vụ lưu; trả (mã, đã_có_sẵn). Cùng video đang lưu thì dùng lại tác vụ đó."""
    with _jobs_lock:
        for jid, j in _jobs.items():
            if j["key"] == key and j["status"] in ACTIVE_STATUSES:
                return jid, True
        job_id = new_id()
        _jobs[job_id] = {
            "status": "queued", "percent": 0, "url": url, "key": key, "platform": platform,
            "title": None, "item": None, "error": None, "cancel": False, "created": time.time(),
        }
        while len(_jobs) > 100:                            # giữ bộ nhớ gọn: bỏ tác vụ xong cũ nhất
            old = next((k for k, v in _jobs.items() if v["status"] not in ACTIVE_STATUSES), None)
            if old is None:
                break
            del _jobs[old]
    return job_id, False


def start_save(url: str) -> dict:
    """Bắt đầu lưu một link vào kho. Trả {"status": "exists", item} hoặc {"status": "started", job_id}."""
    require_library()
    platform, key = _check_link(url)
    existing = find_by_key(key)
    if existing:
        return {"status": "exists", "item": public_item(existing)}
    job_id, reused = _new_job(url, platform, key)
    if not reused:
        threading.Thread(target=_run_job, args=(job_id, url, platform, key), daemon=True).start()
    return {"status": "started", "job_id": job_id}

BATCH_MAX = 50                # tối đa link mỗi lần dán


def _run_batch(todo: list) -> None:
    """Lưu lần lượt từng video của một lô (không song song, nghỉ giữa các video) để nền tảng không chặn."""
    for n, (job_id, url, platform, key) in enumerate(todo):
        if n:
            time.sleep(CRAWL_PAUSE)
        _run_job(job_id, url, platform, key)   # tác vụ đã bị huỷ thì _run_job tự thoát ngay


def start_batch(urls: list) -> list:
    """Nhận nhiều link trang video, lưu vào kho. Trả kết quả từng link: exists / started / error.
    Link đã có trong kho hoặc đang lưu thì không tải lại; link lỗi không chặn các link còn lại."""
    require_library()
    results, todo, seen = [], [], set()
    for raw in urls[:BATCH_MAX]:
        url = (raw or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        if len(url) > 2000:
            results.append({"url": url[:200], "status": "error", "error": "Link quá dài"})
            continue
        try:
            platform, key = _check_link(url)
        except HTTPException as e:
            results.append({"url": url, "status": "error", "error": str(e.detail)})
            continue
        existing = find_by_key(key)
        if existing:
            results.append({"url": url, "status": "exists", "title": existing.get("title"), "item_id": existing["id"]})
            continue
        job_id, reused = _new_job(url, platform, key)
        if not reused:
            todo.append((job_id, url, platform, key))
        results.append({"url": url, "status": "started", "job_id": job_id, "platform": platform})
    if todo:
        threading.Thread(target=_run_batch, args=(todo,), daemon=True).start()
    return results
