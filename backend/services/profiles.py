"""Lưu kênh/tác giả vào file JSON cục bộ và lấy danh sách video của kênh."""

import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlparse

from fastapi import HTTPException
import yt_dlp

from backend.config import ROOT
from backend.services.platforms import cookie_opts, detect_platform


# ---------------------------------------------------------------------------
# Profile: lưu kênh/tác giả để theo dõi. Lưu vào file JSON cục bộ.
# last_checked_at và seen_ids là trường dành sẵn cho luồng theo dõi video mới sau này.
# ---------------------------------------------------------------------------
PROFILES_FILE = Path(
    os.environ.get("PROFILES_FILE")
    or ROOT / "data" / "profiles.json"
)

PROFILES_MAX = 200

PROFILE_VIDEOS_MAX = 24
PROFILE_OFFSET_MAX = 480   # trần vị trí bắt đầu khi "Xem thêm" (mỗi lô tối đa PROFILE_VIDEOS_MAX)

PROFILE_LIST_UNSUPPORTED = {
    "Bilibili": "Bilibili chưa hỗ trợ xem video của kênh: API danh sách video bị chặn (412).",
    "Douyin": "Douyin chưa hỗ trợ xem video của kênh: yt-dlp không có extractor trang cá nhân Douyin.",
    "Facebook": "Facebook chưa hỗ trợ xem video của trang: yt-dlp không lấy được danh sách video.",
}

_profiles_lock = threading.Lock()

# TikTok thỉnh thoảng không trả được "secondary user ID" (lỗi chập chờn của trang hồ sơ). ID này
# cố định theo kênh nên nhớ lại sau lần thành công và dùng "tiktokuser:<id>" cho các lần sau.
_tiktok_sec_uids: dict = {}
_SEC_UID_RE = re.compile(r"^[\w.-]{20,200}$")
_LIST_ATTEMPTS = 3   # số lần thử cho TikTok khi trang hồ sơ không lấy được


def _load_profiles() -> list:
    try:
        data = json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        # Không ghi đè file hỏng; để người dùng tự kiểm tra
        raise HTTPException(500, f"Không đọc được file lưu trữ profile ({PROFILES_FILE.name})")
    return data if isinstance(data, list) else []


def _save_profiles(profiles: list) -> None:
    tmp = PROFILES_FILE.with_name(PROFILES_FILE.name + ".tmp")
    try:
        PROFILES_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, PROFILES_FILE)
    except OSError:
        raise HTTPException(
            503,
            "Không ghi được file lưu trữ profile (kiểm tra quyền ghi thư mục data/).",
        )


def normalize_profile_url(url: str) -> tuple:
    """Kiểm tra link là kênh/trang cá nhân của nền tảng hỗ trợ; trả (nền tảng, link chuẩn hoá)."""
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc nền tảng được hỗ trợ")
    path = urlparse(url).path.rstrip("/")
    host = (urlparse(url).hostname or "").lower()
    segs = [s for s in path.split("/") if s]
    canon = None
    if platform == "YouTube":
        if segs and segs[0].startswith("@"):
            canon = "https://www.youtube.com/" + segs[0]
        elif len(segs) >= 2 and segs[0] in ("channel", "c", "user"):
            canon = f"https://www.youtube.com/{segs[0]}/{segs[1]}"
    elif platform == "TikTok":
        if segs and segs[0].startswith("@") and "video" not in segs:
            canon = "https://www.tiktok.com/" + segs[0]
    elif platform == "Douyin":
        if len(segs) >= 2 and segs[0] == "user":
            canon = f"https://www.douyin.com/user/{segs[1]}"
    elif platform == "Bilibili":
        if host == "space.bilibili.com" and segs and segs[0].isdigit():
            canon = "https://space.bilibili.com/" + segs[0]
    elif platform == "Facebook":
        bad = ("videos", "reel", "watch", "share", "posts", "permalink.php")
        if segs and not any(s in bad for s in segs):
            canon = "https://www.facebook.com/" + "/".join(segs)
    if not canon:
        raise HTTPException(400, "Hãy dán link kênh/trang cá nhân, không phải link một video")
    return platform, canon


def fetch_profile_info(platform: str, url: str) -> dict:
    """Lấy tên và ảnh đại diện của kênh nếu nền tảng cho phép; lỗi thì trả dict rỗng."""
    if platform not in ("YouTube", "TikTok"):
        return {}
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "playlistend": 1,
        "cachedir": False,
        **cookie_opts(platform),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url + "/videos" if platform == "YouTube" else url, download=False)
    except Exception:
        return {}
    avatar = next(
        (t.get("url") for t in info.get("thumbnails") or [] if t.get("id") == "avatar_uncropped"),
        None,
    )
    return {
        "name": info.get("channel") or info.get("uploader") or info.get("title"),
        "avatar": avatar,
    }


def list_profile_videos(profile: dict, limit: int, offset: int = 0) -> list:
    platform = profile["platform"]
    url = profile["url"]
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "playlist_items": f"{offset + 1}-{offset + limit}",   # đánh số từ 1
        "cachedir": False,
        **cookie_opts(platform),
    }
    target = url + "/videos" if platform == "YouTube" else url
    sec_uid = _tiktok_sec_uids.get(url) if platform == "TikTok" else None
    if sec_uid:
        target = "tiktokuser:" + sec_uid
    attempts = _LIST_ATTEMPTS if platform == "TikTok" else 1
    for n in range(attempts):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(target, download=False)
            break
        except yt_dlp.utils.DownloadError:
            if sec_uid:   # ID đã nhớ không dùng được nữa: bỏ đi, thử lại bằng link kênh
                _tiktok_sec_uids.pop(url, None)
                sec_uid, target = None, url
            if n == attempts - 1:
                raise
            time.sleep(1.5)

    handle = ""
    if platform == "TikTok":
        found = str(info.get("id") or "")
        if _SEC_UID_RE.match(found):   # id của danh sách chính là secUid
            _tiktok_sec_uids[url] = found
            handle = urlparse(url).path.strip("/").lstrip("@")

    items = []
    for e in info.get("entries") or []:
        vid, link = e.get("id"), e.get("url") or e.get("webpage_url")
        if not vid or not link:
            continue
        if handle and sec_uid:   # tiktokuser:<secUid> dựng link theo secUid; đổi lại thành tên kênh
            link = link.replace("/@" + sec_uid + "/", "/@" + handle + "/")
        if platform == "YouTube":
            thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        else:
            thumb = next((t.get("url") for t in e.get("thumbnails") or [] if t.get("url")), None)
        items.append({
            "id": vid,
            "title": e.get("title"),
            "thumbnail": thumb,
            "duration": e.get("duration"),
            "view_count": e.get("view_count"),
            "channel": profile["name"],
            "channel_url": url,
            "url": link,
        })
    return items
