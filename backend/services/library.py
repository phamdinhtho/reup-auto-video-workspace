"""Kho: lưu file video thật vào một thư mục trên máy chạy ClipNest (mặc định data/library/).

Chỉ nguồn do chính server phân tích ra (qua detect_platform + analyze_video) được tải về kho; không nhận
URL CDN hay đường dẫn tuỳ ý từ trình duyệt. File xếp trong thư mục dễ đọc: <Nền tảng>/<Kênh>/<tiêu đề>.mp4
(ảnh xem trước cùng tên .jpg); đường dẫn tương đối nằm trong index.json (`rel`), tên do server tự dựng từ
dữ liệu phân tích. Video chỉ có hình và tiếng tách riêng (Bilibili, YouTube chất lượng cao) được lưu thành
hai file `<tiêu đề> (hình).mp4` + `<tiêu đề> (tiếng).m4a`, không ghép: bước xử lý sau này tự ghép/lồng tiếng.
Đặt LIBRARY=0 để tắt, LIBRARY_DIR để đổi thư mục.
"""

import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException
import yt_dlp
from yt_dlp.networking import Request

from backend.config import BILIBILI_UA, DATA_DIR
from backend.services.analyze import DESCRIPTION_MAX, analyze_or_raise
from backend.services.platforms import detect_platform
from backend.services.store import new_id, read_json, write_json


LIBRARY_ENABLED = os.environ.get("LIBRARY", "1") != "0"
LIBRARY_DIR = Path(os.environ.get("LIBRARY_DIR") or DATA_DIR / "library")
LEGACY_FILES_DIR = LIBRARY_DIR / "files"   # bản cũ: files/<mã>.<đuôi>, tự chuyển sang cấu trúc mới
INDEX_FILE = LIBRARY_DIR / "index.json"

LIBRARY_PARALLEL = 2          # số video lưu cùng lúc
THUMB_MAX_BYTES = 3 * 1024 * 1024
CHECK_MAX_URLS = 100
ACTIVE_STATUSES = ("queued", "analyzing", "downloading", "processing")   # tác vụ còn chạy (processing: chia/nối video)
PUBLISH_STATUSES = ("sent", "partial", "published", "error")   # dấu gửi sang Studio của một thành phẩm; không có = chưa gửi
FLOW_STATUSES = ("running", "paused", "done", "error")   # dấu quy trình lồng tiếng của một mục; không có dấu = chưa xử lý

_index_lock = threading.Lock()
_index_cache: tuple | None = None   # (chữ ký file, các mục, theo mã, theo khoá): bản chụp CHỈ ĐỌC cho hàm tra cứu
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


def _slug(text: str, max_len: int = 100, default: str = "video") -> str:
    text = unicodedata.normalize("NFD", text or "").replace("đ", "d").replace("Đ", "D")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:max_len].strip("_") or default


# ---------------------------------------------------------------- chỉ mục
def _load_index() -> list:
    data = read_json(INDEX_FILE, "chỉ mục kho")
    items = data if isinstance(data, list) else []
    if any(i.get("filename") and not i.get("rel") for i in items):
        _migrate_legacy(items)
        _save_index(items)
    return items


def _index_sig() -> tuple | None:
    try:
        st = INDEX_FILE.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def _snapshot() -> tuple:
    """(các mục, theo mã, theo khoá) của chỉ mục, dùng lại tới khi file đổi (kể cả sửa tay bên ngoài). Gọi khi đang
    giữ _index_lock. Dict trong đó dùng chung giữa các lần gọi nên chỉ đọc; muốn sửa thì dùng _load_index() (bản mới)."""
    global _index_cache
    sig = _index_sig()
    if _index_cache and sig is not None and _index_cache[0] == sig:
        return _index_cache[1:]
    items = _load_index()
    by_id: dict = {}
    by_key: dict = {}
    for i in items:
        by_id.setdefault(i.get("id"), i)                  # trùng mã thì lấy mục đầu, như tra tuần tự trước đây
        by_key.setdefault(i.get("key"), []).append(i)
    sig = _index_sig()                                    # sau _load_index vì nó có thể di chuyển file và ghi lại chỉ mục
    _index_cache = (sig, items, by_id, by_key) if sig is not None else None
    return items, by_id, by_key


# ---------------------------------------------------------------- tên thư mục / file
def _safe_name(text: str, fallback: str, max_len: int = 80) -> str:
    """Tên thư mục/file đọc được (giữ chữ có dấu), bỏ ký tự cấm và emoji; không bao giờ rỗng hay chứa '/'."""
    text = unicodedata.normalize("NFC", text or "")
    text = re.sub(r"[^\w\s\-.,()#&!']", "", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip(" .-_")
    return text[:max_len].strip(" .-_") or fallback


def _rel_for(platform: str, channel: str, title: str, ext: str, item_id: str) -> str:
    """Đường dẫn tương đối <Nền tảng>/<Kênh>/<tiêu đề>.<đuôi>; trùng tên thì thêm mã ngắn."""
    folder = f"{_safe_name(platform, 'Khác', 30)}/{_safe_name(channel, 'Không rõ kênh', 60)}"
    base = _safe_name(title, "video")
    rel = f"{folder}/{base}.{ext}"
    if (LIBRARY_DIR / rel).exists() or (LIBRARY_DIR / rel).with_suffix(".jpg").exists():
        rel = f"{folder}/{base} [{item_id[:6]}].{ext}"
    return rel


def _inside(path: Path) -> bool:
    try:
        path.resolve().relative_to(LIBRARY_DIR.resolve())
        return True
    except (ValueError, OSError):
        return False


def _migrate_legacy(items: list) -> None:
    """Chuyển file từ files/<mã>.<đuôi> sang <Nền tảng>/<Kênh>/<tiêu đề>.<đuôi> và sửa chỉ mục tại chỗ."""
    for item in items:
        old = LEGACY_FILES_DIR / item.get("filename", "")
        if item.get("rel") or not item.get("filename"):
            continue
        rel = _rel_for(item.get("platform") or "", item.get("channel") or "", item.get("title") or "", item.get("ext") or "mp4", item["id"])
        new = LIBRARY_DIR / rel
        try:
            if old.is_file():
                new.parent.mkdir(parents=True, exist_ok=True)
                os.replace(old, new)
            old_thumb = LEGACY_FILES_DIR / (item.get("thumb") or "")
            if item.get("thumb") and old_thumb.is_file():
                os.replace(old_thumb, new.with_suffix(".jpg"))
        except OSError:
            continue                                   # để nguyên, thử lại lần sau
        item["rel"] = rel
        item["thumb_rel"] = new.with_suffix(".jpg").relative_to(LIBRARY_DIR).as_posix() if item.get("thumb") else None
        item.pop("filename", None)
        item.pop("thumb", None)
    try:
        LEGACY_FILES_DIR.rmdir()                       # chỉ xoá khi đã rỗng
    except OSError:
        pass


def _save_index(items: list) -> None:
    global _index_cache
    _index_cache = None                                   # bỏ bản chụp cũ, kể cả khi ghi dở
    write_json(INDEX_FILE, items, "chỉ mục kho", "thư mục kho")


def _file_path(item: dict) -> Path:
    p = LIBRARY_DIR / (item.get("rel") or "__none__")
    return p if _inside(p) else LIBRARY_DIR / "__invalid__"        # chỉ mục bị sửa tay trỏ ra ngoài kho thì coi như mất file


def _audio_path(item: dict) -> Path | None:
    """File tiếng của mục lưu tách riêng (None nếu mục là file gộp sẵn)."""
    rel = item.get("audio_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) else LIBRARY_DIR / "__invalid__"


def _thumb_path(item: dict) -> Path | None:
    rel = item.get("thumb_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def _srt_path(item: dict) -> Path | None:
    rel = item.get("srt_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def _public_publish(item: dict) -> dict | None:
    p = item.get("publish")
    if not isinstance(p, dict) or p.get("status") not in PUBLISH_STATUSES:
        return None
    return {"status": p["status"], "page": p.get("page"), "targets": p.get("targets") or [], "sent_at": p.get("sent_at"),
            "studio_status": p.get("studio_status"), "dang": p.get("dang") or {}, "error": p.get("error")}


def set_publish(item_id: str, data: dict | None) -> bool:
    """Ghi (hoặc xoá, data None) dấu gửi sang Studio của một mục. Dấu nằm ở chỉ mục nên còn nguyên khi tác vụ hết hạn."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if data is None:
            item.pop("publish", None)
        else:
            item["publish"] = {
                "status": data["status"], "page": (data.get("page") or "")[:40] or None,
                "targets": [str(t)[:12] for t in (data.get("targets") or [])][:4],
                "sent_at": data.get("sent_at") or time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
                "studio_status": (data.get("studio_status") or "")[:20] or None,
                "dang": {str(k)[:12]: {"link": (v or {}).get("link")} for k, v in (data.get("dang") or {}).items()},
                "error": (data.get("error") or "")[:300] or None,
            }
        _save_index(items)
    return True


def _public_flow(item: dict) -> dict | None:
    f = item.get("flow")
    if not isinstance(f, dict) or f.get("status") not in FLOW_STATUSES:
        return None                              # không có dấu = chưa qua quy trình
    return {"status": f["status"], "job_id": f.get("job_id"), "langs": f.get("langs") or [],
            "error": f.get("error"), "at": f.get("at"), "by": f.get("by"), "attempts": f.get("attempts") or 0}


def set_flow(item_id: str, status: str | None, job_id: str | None = None, langs: list | None = None,
             error: str | None = None, only_job: str | None = None, by: str | None = None, attempts: int | None = None) -> bool:
    """Đánh dấu một mục đang/đã qua quy trình lồng tiếng (status None = xoá dấu, coi như chưa xử lý).
    only_job: chỉ ghi khi dấu hiện tại thuộc đúng tác vụ đó, để tác vụ cũ kết thúc không đè lên tác vụ mới hơn.
    by: tên quy trình theo lịch đã chạy video này (None = chạy tay; giữ nguyên khi chỉ đổi trạng thái của cùng tác vụ).
    attempts: số lần quy trình theo lịch đã thử video này (None = giữ số cũ; xoá dấu thì về 0).
    Dấu nằm trong chỉ mục nên còn nguyên sau khi tác vụ hết hạn; bước chạy tự động sau này chọn mục chưa có dấu."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        cur_job = (item.get("flow") or {}).get("job_id")
        if only_job is not None and cur_job != only_job:
            return False
        if status is None:
            if "flow" not in item:
                return True
            del item["flow"]
        else:
            if by is None and job_id and cur_job == job_id:
                by = (item.get("flow") or {}).get("by")
            if attempts is None:
                attempts = (item.get("flow") or {}).get("attempts") or 0
            item["flow"] = {
                "status": status, "job_id": job_id, "langs": [str(l)[:12] for l in (langs or [])][:20],
                "error": (error or "")[:300] or None, "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
                "by": (by or "")[:80] or None, "attempts": int(attempts or 0),
            }
        _save_index(items)
    return True


def tag_profile(item_id: str, profile_id: str) -> None:
    """Gắn kênh đã lưu vào một mục Kho (chỉ khi chưa có)."""
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if item and not item.get("profile_id"):
                item["profile_id"] = profile_id
                _save_index(items)
    except Exception:
        pass                                              # chỉ là gợi ý lọc, không làm hỏng crawl


PRODUCT_PLATFORM = "ClipNest"
PRODUCT_GROUP = "Thành phẩm"


def add_product(src: Path, title: str, workflow: str, source_id: str, duration: float | None = None, job_id: str | None = None,
                srt: Path | None = None, description: str = "") -> dict:
    """Lưu video thành phẩm của một quy trình vào Kho (ClipNest / Thành phẩm: <tên quy trình>). Mục mang dấu `flow` đã xong
    và `product` nên không bao giờ bị quy trình nào lấy xử lý lại."""
    require_library()
    item_id = new_id()
    rel = _rel_for(PRODUCT_PLATFORM, f"{PRODUCT_GROUP}: {workflow}", title or "video", "mp4", item_id)
    dest = LIBRARY_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dest)                                # cùng ổ đĩa thì không tốn thêm dung lượng
    except OSError:
        shutil.copyfile(src, dest)
    thumb = dest.with_suffix(".jpg")
    ffmpeg = shutil.which("ffmpeg")
    has_thumb = bool(ffmpeg) and subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", "0.5", "-i", str(dest), "-frames:v", "1", "-vf", "scale=480:-2", str(thumb)],
        capture_output=True).returncode == 0 and thumb.is_file()
    srt_rel = None
    if srt is not None:                                   # phụ đề đi cạnh thành phẩm để còn gửi sang Studio sau khi tác vụ hết hạn
        try:
            shutil.copyfile(srt, dest.with_suffix(".srt"))
            srt_rel = dest.with_suffix(".srt").relative_to(LIBRARY_DIR).as_posix()
        except OSError:
            srt_rel = None
    now = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
    item = {
        "id": item_id, "key": f"local:{item_id}", "url": "", "platform": PRODUCT_PLATFORM, "title": (title or "video")[:300],
        "channel": f"{PRODUCT_GROUP}: {workflow}"[:120], "channel_url": None, "description": (description or "")[:DESCRIPTION_MAX], "duration": duration, "height": None,
        "ext": "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
        "thumb_rel": thumb.relative_to(LIBRARY_DIR).as_posix() if has_thumb else None, "srt_rel": srt_rel,
        "size": dest.stat().st_size, "added_at": now,
        "flow": {"status": "done", "job_id": job_id, "langs": [], "error": None, "at": now, "by": workflow[:80], "attempts": 1},
        "product": {"workflow": workflow[:80], "source_id": source_id},
    }
    with _index_lock:
        items = _load_index()
        items.append(item)
        _save_index(items)
    return public_item(item)


def public_item(item: dict) -> dict:
    """Mục gửi về trình duyệt: không lộ đường dẫn trên đĩa."""
    p = _file_path(item)
    ap = _audio_path(item)
    return {
        "id": item["id"], "key": item["key"], "url": item["url"], "title": item.get("title"),
        "platform": item.get("platform"), "channel": item.get("channel"), "channel_url": item.get("channel_url"),
        "duration": item.get("duration"), "height": item.get("height"), "ext": item.get("ext"),
        "size": item.get("size") or 0, "added_at": item.get("added_at"), "has_thumb": bool(item.get("thumb_rel")),
        "folder": Path(item["rel"]).parent.as_posix() if item.get("rel") else "",
        "split": bool(item.get("audio_rel")), "audio_ext": item.get("audio_ext"),
        "missing": not p.is_file() or (ap is not None and not ap.is_file()),
        "flow": _public_flow(item),
        "publish": _public_publish(item),
        "has_srt": bool(_srt_path(item)),
        "profile_id": item.get("profile_id"),
        "product": (item.get("product") or {}).get("workflow") or None,   # thành phẩm của một quy trình theo lịch (tên quy trình)
    }


def item_detail(item_id: str) -> dict | None:
    """Một mục kèm mô tả (không đưa mô tả vào danh sách để /api/library gọn)."""
    item = get_item(item_id)
    if not item:
        return None
    return {**public_item(item), "description": item.get("description") or ""}


def source_path(item_id: str, track: str = "video") -> tuple:
    """(đường dẫn file, đuôi) của một mục trong kho dùng làm nguồn xử lý. Chỉ tra theo mã mục trong chỉ mục;
    đường dẫn luôn qua _inside, không nhận đường dẫn từ trình duyệt."""
    require_library()
    item = get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    if track == "audio":
        path = _audio_path(item)
        ext = item.get("audio_ext") or "m4a"
        if path is None:
            raise HTTPException(400, "Mục này không có file tiếng riêng.")
    else:
        path, ext = _file_path(item), item.get("ext") or "mp4"
    if not path.is_file():
        raise HTTPException(404, "File không còn trong thư mục kho, hãy xoá mục này và lưu lại.")
    return str(path), ext


def list_items() -> list:
    """Các mục, mới nhất trước. Dict dùng chung với bản chụp chỉ mục nên người gọi không được sửa."""
    with _index_lock:
        items, _, _ = _snapshot()
    return sorted(items, key=lambda i: i.get("added_at") or "", reverse=True)


def get_item(item_id: str) -> dict | None:
    """Một mục theo mã (dict dùng chung, chỉ đọc); muốn sửa thì đi qua hàm ghi của kho như set_flow."""
    with _index_lock:
        return _snapshot()[1].get(item_id)


def find_by_key(key: str) -> dict | None:
    with _index_lock:
        return next((i for i in _snapshot()[2].get(key, ()) if _file_path(i).is_file()), None)


def check_urls(urls: list) -> dict:
    """{url: id} cho các link đã có file trong kho."""
    out = {}
    with _index_lock:
        by_key = _snapshot()[2]
        for url in urls[:CHECK_MAX_URLS]:
            if not isinstance(url, str):
                continue
            # nhiều mục cùng khoá thì lấy mục sau cùng còn file, như trước đây
            found = next((i for i in reversed(by_key.get(video_key(url), ())) if _file_path(i).is_file()), None)
            if found:
                out[url] = found["id"]
    return out


def delete_item(item_id: str) -> bool:
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        for p in (_file_path(item), _audio_path(item), _thumb_path(item), _srt_path(item)):
            if p is not None:
                try:
                    p.unlink()
                except OSError:
                    pass
        _prune_empty_dirs(_file_path(item).parent)
        _save_index([i for i in items if i.get("id") != item_id])
    return True


def _prune_empty_dirs(folder: Path) -> None:
    """Xoá thư mục kênh/nền tảng khi đã hết file (không bao giờ xoá chính thư mục kho)."""
    lib_root = LIBRARY_DIR.resolve()
    try:
        folder = folder.resolve()
        while folder != lib_root and lib_root in folder.parents:
            folder.rmdir()
            folder = folder.parent
    except OSError:
        pass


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


def _download_stream(url: str, headers: dict | None, dest: Path, job: dict, lo: int, hi: int) -> int:
    """Tải một URL CDN về `dest` (file .part), cập nhật job["percent"] trong khoảng lo..hi; trả số byte đã tải."""
    ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
    try:
        up = _open(ydl, url, headers)   # TikTok cần cookie của phiên phân tích
        total = int(up.headers.get("Content-Length") or 0)
        done = 0
        with open(dest, "wb") as f:
            while chunk := up.read(256 * 1024):
                if job["cancel"]:
                    raise _Cancelled()
                f.write(chunk)
                done += len(chunk)
                if total:
                    job["percent"] = min(hi - 1, lo + round(done * (hi - lo) / total))
        up.close()
    finally:
        ydl.close()
    if done == 0:
        raise RuntimeError("Nền tảng trả về file rỗng (link có thể gắn với IP/header).")
    return done


def _run_job(job_id: str, url: str, platform: str, key: str, profile_id: str | None = None) -> None:
    job = _jobs[job_id]
    parts = []   # file .part đang ghi dở: xoá hết khi lỗi/huỷ
    try:
        with _slots:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "analyzing"
            _, data = analyze_or_raise(url)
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
            final = LIBRARY_DIR / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            part = final.with_name(final.name + ".part")
            parts.append(part)

            job["status"] = "downloading"
            if split:
                vurl, aurl = split["video"]["url"], split["audio"]["url"]
                size = _download_stream(vurl, dl.get(vurl), part, job, 0, 90)   # luồng hình chiếm phần lớn dung lượng
                audio_final = LIBRARY_DIR / audio_rel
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
            item = {
                "id": item_id, "key": key, "url": url, "platform": platform,
                "title": (data.get("title") or "")[:300], "channel": (data.get("channel") or "")[:120],
                "channel_url": (data.get("channel_url") or "")[:300] or None,
                "description": (data.get("description") or "")[:DESCRIPTION_MAX],
                "duration": data.get("duration"), "height": data.get("download_height"),
                "ext": ext, "audio_rel": audio_rel, "audio_ext": audio_ext, "rel": rel, "thumb_rel": thumb_path.relative_to(LIBRARY_DIR).as_posix() if has_thumb else None,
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
        for jid, j in _jobs.items() if j["status"] in ACTIVE_STATUSES
    ]


def display_name(item: dict, name: str = "", audio: bool = False) -> str:
    base = _slug(name or item.get("title") or "")
    base = re.sub(r"[.](mp4|m4a|webm|mp3|mkv)$", "", base)
    if audio:
        return f"{base}.{item.get('audio_ext') or 'm4a'}"
    return f"{base}{'_hinh' if item.get('audio_rel') else ''}.{item.get('ext') or 'mp4'}"


# ---------------------------------------------------------------- crawl: lưu nhiều video của một kênh
CRAWL_MAX = 200               # tối đa video mỗi lần crawl
CRAWL_OFFSET_MAX = 5000       # vị trí bắt đầu tối đa khi "lấy thêm" video cũ hơn
CRAWL_PAUSE = 1.5             # nghỉ giữa hai video để nền tảng không chặn
CRAWL_STOP_AFTER = 5          # dừng khi có từng này video lỗi liên tiếp (thường là nền tảng chặn hoặc không có file gộp)
_crawls: dict = {}            # crawl_id -> trạng thái
_crawls_lock = threading.Lock()
_CRAWL_ACTIVE = ("listing", "running")


def _crawl_public(c: dict) -> dict:
    keys = ("id", "profile_id", "name", "platform", "limit", "offset", "status", "total", "done", "saved", "skipped",
            "failed", "current", "error", "errors", "created")
    return {k: c[k] for k in keys}


def _run_crawl(crawl_id: str, profile: dict) -> None:
    from backend.services.profiles import list_profile_videos   # nhập muộn: tránh phụ thuộc vòng

    c = _crawls[crawl_id]
    videos = None
    try:
        videos = list_profile_videos(profile, c["limit"], c["offset"])
        if c["cancel"]:
            c["status"] = "cancelled"
            return
        c["total"] = len(videos)
        c["status"] = "running"
        if not videos:
            c["status"] = "done"
            return
        streak = 0
        for v in videos:
            if c["cancel"]:
                c["status"] = "cancelled"
                return
            url, title = v.get("url") or "", v.get("title") or ""
            c["current"] = title or url
            try:
                platform, key = _check_link(url)
            except HTTPException as e:
                c["failed"] += 1
                c["errors"].append({"title": title, "error": str(e.detail)})
                c["done"] += 1
                continue
            existing = find_by_key(key)
            if existing:
                if not existing.get("profile_id"):
                    tag_profile(existing["id"], profile["id"])   # video đã có từ trước: gắn thêm kênh để quy trình theo lịch lọc theo kênh
                c["skipped"] += 1
                c["done"] += 1
                continue
            job_id, reused = _new_job(url, platform, key)
            c["job_id"] = job_id
            if not reused:
                _run_job(job_id, url, platform, key, profile["id"])   # chạy ngay trong luồng crawl: lần lượt từng video
            else:                                           # đang được lưu ở nơi khác: chờ xong
                while _jobs.get(job_id, {}).get("status") in ACTIVE_STATUSES and not c["cancel"]:
                    time.sleep(1)
            st = _jobs.get(job_id, {})
            c["done"] += 1
            if st.get("status") == "done":
                c["saved"] += 1
                streak = 0
            elif st.get("status") == "cancelled":
                c["status"] = "cancelled"
                return
            else:
                c["failed"] += 1
                streak += 1
                if len(c["errors"]) < 20:
                    c["errors"].append({"title": title, "error": st.get("error") or "Không lưu được"})
                if streak >= CRAWL_STOP_AFTER:
                    c["error"] = (
                        f"Dừng sau {CRAWL_STOP_AFTER} video lỗi liên tiếp. Lỗi gần nhất: "
                        f"{(st.get('error') or '')[:200]}"
                    )
                    c["status"] = "error"
                    return
            time.sleep(CRAWL_PAUSE)
        c["status"] = "done"
    except HTTPException as e:
        c["status"], c["error"] = "error", str(e.detail)
    except Exception as e:
        c["status"], c["error"] = "error", f"Không lấy được danh sách video của kênh: {str(e)[:200]}"
    finally:
        c["current"] = None
        c["job_id"] = None
        listed = len(videos) if videos is not None else None
        _remember_crawl_progress(
            profile["id"], c["offset"], c["offset"] + c["done"] if listed else 0,
            exhausted=listed is not None and listed < c["limit"] and c["status"] == "done",
        )


def _remember_crawl_progress(profile_id: str, offset: int, reached: int, exhausted: bool) -> None:
    """Ghi vào kênh đã lưu đã quét đến video thứ mấy (`crawled_to`) để "Lấy thêm" tiếp từ đó.
    `crawl_complete` chỉ bật khi quét liền mạch từ mốc cũ mà danh sách hết (không phải nhảy cóc tới vị trí quá cuối)."""
    from backend.services.profiles import _load_profiles, _profiles_lock, _save_profiles   # nhập muộn: tránh phụ thuộc vòng

    try:
        with _profiles_lock:
            profiles = _load_profiles()
            p = next((x for x in profiles if x.get("id") == profile_id), None)
            if not p:
                return
            prev = int(p.get("crawled_to") or 0)
            contiguous = offset <= prev
            p["crawled_to"] = max(prev, reached)
            if exhausted and contiguous:
                p["crawl_complete"] = True
            elif not exhausted and reached > prev:
                p["crawl_complete"] = False             # còn video cũ hơn chưa quét
            _save_profiles(profiles)
    except Exception:
        pass                                              # chỉ là gợi ý cho giao diện, không làm hỏng tác vụ


def start_crawl(profile: dict, limit: int, offset: int = 0) -> dict:
    """Lưu các video mới nhất của một kênh đã lưu vào kho (tuần tự, bỏ qua video đã có). Mỗi kênh một lần chạy."""
    require_library()
    limit = max(1, min(int(limit), CRAWL_MAX))
    offset = max(0, min(int(offset), CRAWL_OFFSET_MAX))
    with _crawls_lock:
        for c in _crawls.values():
            if c["profile_id"] == profile["id"] and c["status"] in _CRAWL_ACTIVE:
                return _crawl_public(c)
        crawl_id = new_id()
        _crawls[crawl_id] = c = {
            "id": crawl_id, "profile_id": profile["id"], "name": profile.get("name") or "", "platform": profile["platform"],
            "limit": limit, "offset": offset, "status": "listing", "total": 0, "done": 0, "saved": 0, "skipped": 0, "failed": 0,
            "current": None, "error": None, "errors": [], "cancel": False, "job_id": None, "created": time.time(),
        }
        while len(_crawls) > 20:
            old = next((k for k, v in _crawls.items() if v["status"] not in _CRAWL_ACTIVE), None)
            if old is None:
                break
            del _crawls[old]
    threading.Thread(target=_run_crawl, args=(crawl_id, dict(profile)), daemon=True).start()
    return _crawl_public(c)


def crawl_state(crawl_id: str) -> dict | None:
    c = _crawls.get(crawl_id)
    return _crawl_public(c) if c else None


def list_crawls() -> list:
    return sorted((_crawl_public(c) for c in _crawls.values()), key=lambda c: c["created"], reverse=True)


def cancel_crawl(crawl_id: str) -> bool:
    c = _crawls.get(crawl_id)
    if not c:
        return False
    c["cancel"] = True
    if c.get("job_id"):
        cancel_job(c["job_id"])                             # dừng cả video đang tải dở
    return True
