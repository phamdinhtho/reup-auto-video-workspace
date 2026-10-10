"""Lưu kênh/tác giả vào file JSON cục bộ và lấy danh sách video của kênh."""

import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlencode, urlparse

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
    "Douyin": "Douyin chưa hỗ trợ xem video của kênh: yt-dlp không có extractor trang cá nhân Douyin.",
    "Facebook": "Facebook chưa hỗ trợ xem video của trang: yt-dlp không lấy được danh sách video.",
}

# Nền tảng xem được danh sách nhưng chưa tải được video về kho (dùng cho crawl kênh và lịch).
PROFILE_SAVE_UNSUPPORTED = {
    **PROFILE_LIST_UNSUPPORTED,
    "Bilibili": "Bilibili chưa lưu được video vào kho: chỉ có luồng hình và tiếng tách riêng.",
}

BILIBILI_PAGE = 30   # cỡ trang cố định của API danh sách video kênh (đã thử, 30 chạy ổn)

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


def _list_bilibili_videos(profile: dict, limit: int, offset: int) -> list:
    """Video mới nhất của một kênh Bilibili qua API công khai `recArchivesByKeywords` (không cần ký wbi).

    API `space/arc/search` bị chặn 412 nếu không đăng nhập; endpoint này trả danh sách không cần cookie,
    chỉ cần `buvid` ẩn danh như bên Khám phá. Phân trang theo trang cố định BILIBILI_PAGE rồi cắt đúng đoạn.
    """
    from backend.services.discover import _bilibili_json   # nhập muộn: dùng chung cách gọi API Bilibili

    mid = urlparse(profile["url"]).path.strip("/").split("/")[0]
    if not mid.isdigit():
        raise RuntimeError("Link kênh Bilibili không hợp lệ")
    opts = {"quiet": True, "cachedir": False, **cookie_opts("bilibili")}
    first, last = offset // BILIBILI_PAGE, (offset + limit - 1) // BILIBILI_PAGE
    raw = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        cookie = ""
        if not any(k in opts for k in ("cookiefile", "cookiesfrombrowser")):
            ids = _bilibili_json(ydl, "https://api.bilibili.com/x/frontend/finger/spi")
            cookie = f"buvid3={ids['b_3']}; buvid4={ids['b_4']}"
        for page in range(first, last + 1):
            if page > first:
                time.sleep(1)   # nghỉ giữa các trang để không bị Bilibili chặn (412)
            query = urlencode({"mid": mid, "keywords": "", "ps": BILIBILI_PAGE, "pn": page + 1})
            try:
                data = _bilibili_json(ydl, "https://api.bilibili.com/x/series/recArchivesByKeywords?" + query, cookie)
            except yt_dlp.utils.DownloadError as e:
                if "412" in str(e):
                    raise RuntimeError("Bilibili đang tạm chặn truy cập (412), hãy thử lại sau vài phút") from e
                raise
            archives = data.get("archives") or []
            raw.extend(archives)
            if len(archives) < BILIBILI_PAGE:
                break
    start = offset - first * BILIBILI_PAGE
    items = []
    for a in raw[start:start + limit]:
        bvid = a.get("bvid")
        if not bvid:
            continue
        pic = str(a.get("pic") or "")
        items.append({
            "id": bvid,
            "title": a.get("title"),
            "thumbnail": ("https://" + pic[len("http://"):]) if pic.startswith("http://") else (pic or None),
            "duration": a.get("duration") if isinstance(a.get("duration"), int) else None,
            "view_count": (a.get("stat") or {}).get("view"),
            "channel": profile["name"],
            "channel_url": profile["url"],
            "url": f"https://www.bilibili.com/video/{bvid}",
        })
    return items


def list_profile_videos(profile: dict, limit: int, offset: int = 0) -> list:
    platform = profile["platform"]
    url = profile["url"]
    if platform == "Bilibili":
        return _list_bilibili_videos(profile, limit, offset)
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
