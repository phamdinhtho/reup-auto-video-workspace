"""Khám phá video theo chủ đề: tìm kiếm YouTube (yt-dlp) và Bilibili (API tìm kiếm công khai)."""

import base64
import html
import json
import re
import time
from urllib.parse import quote, urlencode

import yt_dlp
from yt_dlp.networking import Request

from backend.config import BILIBILI_UA
from backend.services.platforms import cookie_opts


# Khám phá video: mã bộ lọc của YouTube (tham số sp trong URL kết quả tìm kiếm)
SORT_CODES = {"relevance": 0, "new": 2, "popular": 3}

PERIOD_CODES = {"any": 0, "hour": 1, "today": 2, "week": 3, "month": 4, "year": 5}

DISCOVER_MAX_LIMIT = 24
# Nút "Xem thêm": vị trí bắt đầu tối đa (tránh kéo mãi một từ khoá, Bilibili chặn 412 khi gọi dồn)
DISCOVER_OFFSET_MAX = 96

# Bilibili: tên tham số order và độ dài khoảng thời gian (giây) của API tìm kiếm
BILIBILI_ORDER = {"popular": "click", "new": "pubdate", "relevance": "totalrank"}

PERIOD_SECONDS = {
    "hour": 3600, "today": 86400, "week": 7 * 86400,
    "month": 30 * 86400, "year": 365 * 86400,
}

# Khám phá: nền tảng theo khu vực, và các tổ hợp chưa làm được kèm lý do
REGION_PLATFORMS = {
    "vn": ("youtube", "tiktok"),
    "cn": ("bilibili", "douyin"),
}

DISCOVER_UNSUPPORTED = {
    "tiktok": (
        "TikTok chưa hỗ trợ khám phá: yt-dlp hiện không lấy được "
        "danh sách video TikTok (extractor bị đánh dấu hỏng)."
    ),
    "douyin": (
        "Douyin chưa hỗ trợ khám phá: yt-dlp không có tìm kiếm/hashtag cho Douyin "
        "(cookie chỉ giúp phân tích từng link Douyin, không giúp lấy danh sách)."
    ),
}

# Mã quốc gia giả lập khi gọi YouTube (kết quả tìm kiếm theo khu vực, mang tính tương đối)
REGION_GEO = {"vn": "VN", "cn": "CN"}


def youtube_search_url(query: str, sort: str, period: str) -> str:
    """Dựng URL kết quả tìm kiếm YouTube kèm bộ lọc (sắp xếp, thời gian, chỉ video).
    Domain cố định, phần người dùng nhập chỉ nằm trong query string đã mã hoá."""
    filters = b""
    if PERIOD_CODES[period]:
        filters += bytes([0x08, PERIOD_CODES[period]])
    filters += bytes([0x10, 0x01])  # chỉ lấy video
    raw = bytes([0x08, SORT_CODES[sort]]) if SORT_CODES[sort] else b""
    raw += bytes([0x12, len(filters)]) + filters
    sp = quote(base64.b64encode(raw).decode(), safe="")
    return (
        "https://www.youtube.com/results"
        f"?search_query={quote(query, safe='')}&sp={quote(sp, safe='')}"
    )


def discover_youtube(query: str, sort: str, period: str, limit: int, region: str, offset: int = 0) -> list:
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,       # chỉ lấy danh sách, không phân tích từng video
        "playlist_items": f"{offset + 1}-{offset + limit}",   # đánh số từ 1
        "cachedir": False,
        "geo_bypass_country": REGION_GEO[region],
        **cookie_opts("youtube"),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(youtube_search_url(query, sort, period), download=False)

    items = []
    for e in info.get("entries") or []:
        vid = e.get("id")
        if not vid or not e.get("url"):
            continue
        items.append({
            "id": vid,
            "title": e.get("title"),
            "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "duration": e.get("duration"),
            "view_count": e.get("view_count"),
            "channel": e.get("channel") or e.get("uploader"),
            "channel_url": e.get("uploader_url") or e.get("channel_url"),
            "url": e["url"],
        })
    return items


def _bilibili_json(ydl, url: str, cookie: str = "") -> dict:
    headers = {"User-Agent": BILIBILI_UA, "Referer": "https://www.bilibili.com/"}
    if cookie:
        headers["Cookie"] = cookie
    data = json.loads(ydl.urlopen(Request(url, headers=headers)).read().decode())
    if data.get("code") != 0:
        raise RuntimeError(data.get("message") or "Bilibili trả lỗi")
    return data["data"]


def _duration_seconds(text) -> int | None:
    """Đổi "2:26" hoặc "1:02:03" thành giây."""
    try:
        parts = [int(p) for p in str(text).split(":")]
    except ValueError:
        return None
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds


def _bilibili_avatar(upic) -> str | None:
    """Ảnh đại diện kênh: API trả `//...` hoặc `https://...`; rỗng thì không có."""
    s = str(upic or "").strip()
    if s.startswith("//"):
        return "https:" + s
    if s.startswith("http://"):
        return "https://" + s[len("http://"):]
    return s if s.startswith("https://") else None


def discover_bilibili(query: str, sort: str, period: str, limit: int, offset: int = 0) -> list:
    opts = {"quiet": True, "cachedir": False, **cookie_opts("bilibili")}
    with yt_dlp.YoutubeDL(opts) as ydl:
        cookie = ""
        if not any(k in opts for k in ("cookiefile", "cookiesfrombrowser")):
            # Bilibili chặn yêu cầu không có buvid; lấy một mã ẩn danh, không cần đăng nhập
            ids = _bilibili_json(ydl, "https://api.bilibili.com/x/frontend/finger/spi")
            cookie = f"buvid3={ids['b_3']}; buvid4={ids['b_4']}"
        params = {
            "search_type": "video",
            "keyword": query,
            "order": BILIBILI_ORDER[sort],
            "page": offset // limit + 1,   # API chia theo trang cỡ `limit`; offset lẻ thì bỏ phần đầu trang
            "page_size": limit,
        }
        if period in PERIOD_SECONDS:
            now = int(time.time())
            params["pubtime_begin_s"] = now - PERIOD_SECONDS[period]
            params["pubtime_end_s"] = now
        data = _bilibili_json(
            ydl,
            "https://api.bilibili.com/x/web-interface/search/type?" + urlencode(params),
            cookie,
        )

    items = []
    for v in (data.get("result") or [])[offset % limit:limit]:
        bvid = v.get("bvid")
        if not bvid:
            continue
        pic = v.get("pic") or ""
        items.append({
            "id": bvid,
            "title": html.unescape(re.sub(r"<[^>]+>", "", v.get("title") or "")),
            "thumbnail": "https:" + pic if pic.startswith("//") else pic,
            "duration": _duration_seconds(v.get("duration")),
            "view_count": v.get("play") if isinstance(v.get("play"), int) else None,
            "channel": v.get("author"),
            "channel_url": f"https://space.bilibili.com/{v['mid']}" if v.get("mid") else None,
            "channel_avatar": _bilibili_avatar(v.get("upic")),
            "url": f"https://www.bilibili.com/video/{bvid}",
        })
    return items
