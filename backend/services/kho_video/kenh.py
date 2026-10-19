"""Lưu kênh/tác giả vào file JSON cục bộ và lấy danh sách video của kênh."""

import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlencode, urlparse

from fastapi import HTTPException
import yt_dlp

from backend.cau_hinh import THU_MUC_DU_LIEU
from backend.services.tai_ve.nen_tang import tuy_chon_ytdlp, nhan_dien_nen_tang
from backend.services.he_thong.luu_tru import doc_json, ghi_json


# ---------------------------------------------------------------------------
# Profile: lưu kênh/tác giả để theo dõi. Lưu vào file JSON cục bộ.
# last_checked_at và seen_ids là trường dành sẵn cho luồng theo dõi video mới sau này.
# ---------------------------------------------------------------------------
PROFILES_FILE = Path(
    os.environ.get("PROFILES_FILE")
    or THU_MUC_DU_LIEU / "profiles.json"
)

PROFILES_MAX = 200

PROFILE_VIDEOS_MAX = 24
PROFILE_OFFSET_MAX = 480   # trần vị trí bắt đầu khi "Xem thêm" (mỗi lô tối đa PROFILE_VIDEOS_MAX)

PROFILE_LIST_UNSUPPORTED = {
    "Douyin": "Douyin chưa hỗ trợ xem video của kênh: yt-dlp không có extractor trang cá nhân Douyin.",
    "Facebook": "Facebook chưa hỗ trợ xem video của trang: yt-dlp không lấy được danh sách video.",
}

BILIBILI_PS = 30   # số video mỗi lần gọi API danh sách kênh Bilibili: chỉ cỡ này đã chạy được (ps lớn hơn và pn bị 412)

_profiles_lock = threading.Lock()

# TikTok thỉnh thoảng không trả được "secondary user ID" (lỗi chập chờn của trang hồ sơ). ID này
# cố định theo kênh nên nhớ lại sau lần thành công và dùng "tiktokuser:<id>" cho các lần sau.
_tiktok_sec_uids: dict = {}
_SEC_UID_RE = re.compile(r"^[\w.-]{20,200}$")
_LIST_ATTEMPTS = 3   # số lần thử cho TikTok khi trang hồ sơ không lấy được


def _load_profiles() -> list:
    data = doc_json(PROFILES_FILE, "file lưu trữ profile")
    return data if isinstance(data, list) else []


def _save_profiles(profiles: list) -> None:
    ghi_json(PROFILES_FILE, profiles, "file lưu trữ profile")


def normalize_profile_url(url: str) -> tuple:
    """Kiểm tra link là kênh/trang cá nhân của nền tảng hỗ trợ; trả (nền tảng, link chuẩn hoá)."""
    platform = nhan_dien_nen_tang(url)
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


def resolve_video_channel(platform: str, url: str) -> dict:
    """Từ link MỘT video, tìm kênh/tác giả của nó. Trả {"name", "url" (link kênh đã chuẩn hoá), "title", "thumbnail"}.
    Link video đã qua detect_platform ở nơi gọi (whitelist); link kênh dựng ra cũng phải qua normalize_profile_url."""
    opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "cachedir": False,
        "ignore_no_formats_error": True,        # chỉ cần siêu dữ liệu, không cần file tải được
        **tuy_chon_ytdlp(platform),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        raise HTTPException(422, f"Không lấy được thông tin video để tìm kênh: {e}")
    if not isinstance(info, dict):
        raise HTTPException(422, "Không lấy được thông tin video để tìm kênh")

    uid = str(info.get("uploader_id") or "").strip()
    handle = str(info.get("uploader") or "").strip()
    candidates = [info.get("channel_url"), info.get("uploader_url")]
    if platform == "Bilibili" and uid.isdigit():
        candidates.append("https://space.bilibili.com/" + uid)
    elif platform == "TikTok" and handle and re.fullmatch(r"[\w.]{1,50}", handle):
        candidates.append("https://www.tiktok.com/@" + handle)
    elif platform == "Douyin" and uid:
        candidates.append("https://www.douyin.com/user/" + uid)
    for c in candidates:
        if not isinstance(c, str) or not c.startswith("http"):
            continue
        try:
            plat, canon = normalize_profile_url(c)
        except HTTPException:
            continue
        if plat != platform:
            continue
        name = (info.get("channel") or info.get("uploader") or info.get("creator") or "").strip()[:100]
        return {"name": name, "url": canon, "title": info.get("title"), "thumbnail": info.get("thumbnail")}
    raise HTTPException(422, "Không xác định được kênh của video này (nền tảng không cho biết người đăng).")


def _bilibili_profile_info(url: str) -> dict:
    """Tên và avatar của kênh Bilibili qua API công khai `web-interface/card` (nhẹ, không cần ký wbi). Dùng chung lớp
    bảo vệ 412 và bộ nhớ với Khám phá/danh sách kênh; avatar ít đổi nên nhớ 1 ngày. Lỗi thì trả dict rỗng."""
    from backend.services.tai_ve.kham_pha import _bilibili_json, bilibili_cached, bilibili_cookie

    mid = urlparse(url).path.strip("/").split("/")[0]
    if not mid.isdigit():
        return {}

    def fetch() -> dict:
        opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
        with yt_dlp.YoutubeDL(opts) as ydl:
            return _bilibili_json(
                ydl, "https://api.bilibili.com/x/web-interface/card?" + urlencode({"mid": mid, "photo": "false"}),
                bilibili_cookie(ydl, opts),
            )

    try:
        card = (bilibili_cached(("card", mid), fetch, ttl=86400).get("card") or {})
    except Exception:
        return {}
    face = str(card.get("face") or "")
    if face.startswith("http://"):
        face = "https://" + face[len("http://"):]
    return {"name": card.get("name"), "avatar": face if face.startswith("https://") else None}


def fetch_profile_info(platform: str, url: str) -> dict:
    """Lấy tên và ảnh đại diện của kênh nếu nền tảng cho phép; lỗi thì trả dict rỗng."""
    if platform == "Bilibili":
        return _bilibili_profile_info(url)
    if platform not in ("YouTube", "TikTok"):
        return {}
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "playlistend": 1,
        "cachedir": False,
        **tuy_chon_ytdlp(platform),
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
    chỉ cần `buvid` ẩn danh như bên Khám phá. Thử thực tế: `pn` (trang 2 trở đi) và `ps` lớn hơn 30 đều bị
    412 nên chỉ lấy đúng một lần BILIBILI_PS video mới nhất rồi cắt đoạn cần dùng (offset từ 30 trở đi trả
    rỗng). Gọi dồn dập sẽ bị Bilibili tạm chặn vài chục phút.
    """
    # nhập muộn: dùng chung cách gọi, bộ nhớ đệm và chế độ nghỉ sau 412 với Khám phá
    from backend.services.tai_ve.kham_pha import BILIBILI_LIST_TTL, _bilibili_json, bilibili_cached, bilibili_cookie, bilibili_take_stale

    mid = urlparse(profile["url"]).path.strip("/").split("/")[0]
    if not mid.isdigit():
        raise RuntimeError("Link kênh Bilibili không hợp lệ")

    def fetch() -> dict:
        opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
        query = urlencode({"mid": mid, "keywords": "", "ps": BILIBILI_PS})
        with yt_dlp.YoutubeDL(opts) as ydl:
            return _bilibili_json(
                ydl, "https://api.bilibili.com/x/series/recArchivesByKeywords?" + query, bilibili_cookie(ydl, opts)
            )

    # Một lần gọi lấy trọn 30 video mới nhất: mở lại kênh, "Xem thêm" và crawl chỉ cắt từ bản đã nhớ
    data = bilibili_cached(("archives", mid), fetch, ttl=BILIBILI_LIST_TTL)
    stale_at = bilibili_take_stale()   # Bilibili đang chặn: đây là bản nhớ cũ, giao diện báo cho người dùng
    items = []
    for a in (data.get("archives") or [])[offset:offset + limit]:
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
            **({"stale_at": stale_at} if stale_at else {}),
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
        **tuy_chon_ytdlp(platform),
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
