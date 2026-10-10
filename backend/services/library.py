"""Kho: lưu file video thật vào một thư mục trên máy chạy ClipNest (mặc định data/library/).

Chỉ nguồn do chính server phân tích ra (qua detect_platform + analyze_video) được tải về kho; không nhận
URL CDN hay đường dẫn tuỳ ý từ trình duyệt. File lưu theo mã (`files/<id>.<đuôi>`), tên hiển thị nằm trong
index.json. Đặt LIBRARY=0 để tắt, LIBRARY_DIR để đổi thư mục.
"""

import json
import os
from pathlib import Path
import re
import threading
import time
import unicodedata
from urllib.parse import parse_qs, urlparse
import uuid

from fastapi import HTTPException
import yt_dlp
from yt_dlp.networking import Request

from backend.config import BILIBILI_UA, ROOT
from backend.services.analyze import analyze_or_raise
from backend.services.platforms import detect_platform


LIBRARY_ENABLED = os.environ.get("LIBRARY", "1") != "0"
LIBRARY_DIR = Path(os.environ.get("LIBRARY_DIR") or ROOT / "data" / "library")
FILES_DIR = LIBRARY_DIR / "files"
INDEX_FILE = LIBRARY_DIR / "index.json"

LIBRARY_PARALLEL = 2          # số video lưu cùng lúc
THUMB_MAX_BYTES = 3 * 1024 * 1024
CHECK_MAX_URLS = 100

_index_lock = threading.Lock()
_jobs: dict = {}              # job_id -> {status, percent, url, key, title, item, error, cancel}
_jobs_lock = threading.Lock()
_slots = threading.Semaphore(LIBRARY_PARALLEL)


class _Cancelled(Exception):
    pass


def require_library() -> None:
    if not LIBRARY_ENABLED:
        raise HTTPException(503, "Kho đang tắt (LIBRARY=0).")


# ---------------------------------------------------------------- khoá video
def video_key(url: str) -> str:
    """Khoá ổn định của một video: các dạng link khác nhau của cùng video ra cùng khoá."""
    u = urlparse(url)
    host = re.sub(r"^(www|m)\.", "", (u.hostname or "").lower())
    qs = parse_qs(u.query)
    yt = host == "youtu.be" or host.endswith("youtube.com")
    vid = ""
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif yt:
        m = re.match(r"^/(?:shorts|embed|live)/([\w-]+)", u.path)
        vid = (qs.get("v") or [""])[0] or (m.group(1) if m else "")
    elif host.endswith("tiktok.com"):
        m = re.search(r"/video/(\d+)", u.path)
        vid = m.group(1) if m else ""
    if vid:
        return f"{'youtube' if yt else 'tiktok'}:{vid}"
    v = (qs.get("v") or [""])[0]                      # Facebook watch/?v=...
    return host + u.path.rstrip("/") + (f"?v={v}" if v else "")


def _slug(text: str, max_len: int = 100) -> str:
    text = unicodedata.normalize("NFD", text or "").replace("đ", "d").replace("Đ", "D")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:max_len].strip("_") or "video"


# ---------------------------------------------------------------- chỉ mục
def _load_index() -> list:
    try:
        data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise HTTPException(500, f"Không đọc được chỉ mục kho ({INDEX_FILE.name})")   # không ghi đè file hỏng
    return data if isinstance(data, list) else []


def _save_index(items: list) -> None:
    tmp = INDEX_FILE.with_name(INDEX_FILE.name + ".tmp")
    try:
        LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, INDEX_FILE)
    except OSError:
        raise HTTPException(503, "Không ghi được chỉ mục kho (kiểm tra quyền ghi thư mục kho).")


def _file_path(item: dict) -> Path:
    return FILES_DIR / item["filename"]


def public_item(item: dict) -> dict:
    """Mục gửi về trình duyệt: không lộ đường dẫn trên đĩa."""
    p = _file_path(item)
    return {
        "id": item["id"], "key": item["key"], "url": item["url"], "title": item.get("title"),
        "platform": item.get("platform"), "channel": item.get("channel"), "duration": item.get("duration"),
        "height": item.get("height"), "ext": item.get("ext"), "size": item.get("size") or 0,
        "added_at": item.get("added_at"), "has_thumb": bool(item.get("thumb")),
        "missing": not p.is_file(),
    }


def list_items() -> list:
    with _index_lock:
        items = _load_index()
    return sorted(items, key=lambda i: i.get("added_at") or "", reverse=True)


def get_item(item_id: str) -> dict | None:
    with _index_lock:
        return next((i for i in _load_index() if i.get("id") == item_id), None)


def find_by_key(key: str) -> dict | None:
    with _index_lock:
        return next((i for i in _load_index() if i.get("key") == key and _file_path(i).is_file()), None)


def check_urls(urls: list) -> dict:
    """{url: id} cho các link đã có file trong kho."""
    with _index_lock:
        by_key = {i["key"]: i["id"] for i in _load_index() if _file_path(i).is_file()}
    out = {}
    for url in urls[:CHECK_MAX_URLS]:
        if isinstance(url, str) and (found := by_key.get(video_key(url))):
            out[url] = found
    return out


def delete_item(item_id: str) -> bool:
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        for name in (item.get("filename"), item.get("thumb")):
            if name:
                try:
                    (FILES_DIR / name).unlink()
                except OSError:
                    pass
        _save_index([i for i in items if i.get("id") != item_id])
    return True


def usage() -> dict:
    items = list_items()
    return {"count": len(items), "bytes": sum(i.get("size") or 0 for i in items)}


# ---------------------------------------------------------------- lưu video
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


def _run_job(job_id: str, url: str, platform: str, key: str) -> None:
    job = _jobs[job_id]
    part = None
    try:
        with _slots:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "analyzing"
            _, data = analyze_or_raise(url)
            direct = data.get("direct_url")
            if not direct:
                raise HTTPException(
                    422,
                    "Video này chỉ có hình và tiếng tách riêng (không có file gộp sẵn) nên chưa lưu vào kho được. "
                    "Hãy dùng trang Tải video để tải riêng hình và tiếng.",
                )
            job["title"] = data.get("title")
            ext = re.sub(r"[^a-z0-9]", "", (data.get("ext") or "mp4").lower())[:5] or "mp4"
            item_id = uuid.uuid4().hex[:12]
            FILES_DIR.mkdir(parents=True, exist_ok=True)
            part = FILES_DIR / f"{item_id}.{ext}.part"
            final = FILES_DIR / f"{item_id}.{ext}"

            job["status"] = "downloading"
            ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
            try:
                up = _open(ydl, direct, (data.get("_dl") or {}).get(direct))   # TikTok cần cookie của phiên phân tích
                total = int(up.headers.get("Content-Length") or 0)
                done = 0
                with open(part, "wb") as f:
                    while chunk := up.read(256 * 1024):
                        if job["cancel"]:
                            raise _Cancelled()
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            job["percent"] = min(99, round(done * 100 / total))
                up.close()
            finally:
                ydl.close()
            if done == 0:
                raise RuntimeError("Nền tảng trả về file rỗng (link có thể gắn với IP/header).")
            os.replace(part, final)
            part = None

            thumb_name = f"{item_id}.jpg"
            has_thumb = _fetch_thumb(data.get("thumbnail") or "", FILES_DIR / thumb_name)
            item = {
                "id": item_id, "key": key, "url": url, "platform": platform,
                "title": (data.get("title") or "")[:300], "channel": (data.get("channel") or "")[:120],
                "duration": data.get("duration"), "height": data.get("download_height"),
                "ext": ext, "filename": final.name, "thumb": thumb_name if has_thumb else None,
                "size": final.stat().st_size,
                "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            }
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
        if part is not None:
            try:
                part.unlink()
            except OSError:
                pass


def start_save(url: str) -> dict:
    """Bắt đầu lưu một link vào kho. Trả {"status": "exists", item} hoặc {"status": "started", job_id}."""
    require_library()
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili")
    if platform == "Kuaishou":
        raise HTTPException(422, "Kuaishou (快手) sắp được hỗ trợ, hiện chưa lưu được link này.")
    key = video_key(url)
    existing = find_by_key(key)
    if existing:
        return {"status": "exists", "item": public_item(existing)}
    with _jobs_lock:
        for jid, j in _jobs.items():                       # cùng video đang lưu thì dùng lại tác vụ đó
            if j["key"] == key and j["status"] in ("queued", "analyzing", "downloading"):
                return {"status": "started", "job_id": jid}
        job_id = uuid.uuid4().hex[:12]
        _jobs[job_id] = {
            "status": "queued", "percent": 0, "url": url, "key": key, "platform": platform,
            "title": None, "item": None, "error": None, "cancel": False, "created": time.time(),
        }
        while len(_jobs) > 100:                            # giữ bộ nhớ gọn: bỏ tác vụ xong cũ nhất
            old = next((k for k, v in _jobs.items() if v["status"] not in ("queued", "analyzing", "downloading")), None)
            if old is None:
                break
            del _jobs[old]
    threading.Thread(target=_run_job, args=(job_id, url, platform, key), daemon=True).start()
    return {"status": "started", "job_id": job_id}


def job_state(job_id: str) -> dict | None:
    j = _jobs.get(job_id)
    if not j:
        return None
    return {k: j[k] for k in ("status", "percent", "url", "platform", "title", "item", "error")}


def cancel_job(job_id: str) -> bool:
    j = _jobs.get(job_id)
    if not j:
        return False
    j["cancel"] = True
    return True


def active_jobs() -> list:
    return [
        {"id": jid, **{k: j[k] for k in ("status", "percent", "url", "platform", "title")}}
        for jid, j in _jobs.items() if j["status"] in ("queued", "analyzing", "downloading")
    ]


def display_name(item: dict, name: str = "") -> str:
    base = _slug(name or item.get("title") or "")
    return f"{re.sub(r'[.](mp4|m4a|webm|mp3|mkv)$', '', base)}.{item.get('ext') or 'mp4'}"
