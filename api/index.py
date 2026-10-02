import base64
import os
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

app = FastAPI()

MAX_HEIGHT_LIMIT = 1080

# Khám phá video: mã bộ lọc của YouTube (tham số sp trong URL kết quả tìm kiếm)
SORT_CODES = {"relevance": 0, "new": 2, "popular": 3}
PERIOD_CODES = {"any": 0, "hour": 1, "today": 2, "week": 3, "month": 4, "year": 5}
DISCOVER_MAX_LIMIT = 24

# Khám phá: nền tảng theo khu vực, và các tổ hợp chưa làm được kèm lý do
REGION_PLATFORMS = {
    "vn": ("youtube", "tiktok"),
    "cn": ("douyin",),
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

PLATFORMS = {
    "YouTube": ("youtube.com", "youtu.be"),
    "TikTok": ("tiktok.com",),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
    "Douyin": ("douyin.com", "iesdouyin.com"),
}

# Cookie (tuỳ chọn) cho từng nền tảng, thứ tự ưu tiên:
#   1. biến môi trường COOKIES_<NỀN TẢNG> chứa nội dung file cookies.txt (định dạng Netscape)
#   2. file cookies/<nền tảng>.txt (đã nằm trong .gitignore)
#   3. COOKIES_FROM_BROWSER=chrome (chỉ dùng khi chạy trên máy cá nhân)
# Cookie chỉ dùng phía server, không bao giờ trả về trình duyệt hay ghi vào log.
COOKIES_DIR = Path(__file__).resolve().parent.parent / "cookies"
COOKIES_TMP_DIR = Path("/tmp")


def _write_private(path: Path, text: str) -> str:
    """Ghi file chỉ chủ sở hữu đọc được (quyền 600) ngay từ lúc tạo."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    return str(path)


def cookie_opts(platform: str) -> dict:
    """Tuỳ chọn yt-dlp để dùng cookie của nền tảng; dict rỗng nếu chưa cấu hình."""
    key = platform.lower()
    tmp_path = COOKIES_TMP_DIR / f"cookies_{key}.txt"   # yt-dlp có thể ghi lại cookie
    content = os.environ.get(f"COOKIES_{key.upper()}", "").strip()
    if content:
        if "\n" not in content:                 # biến môi trường viết trên một dòng
            content = content.replace("\\n", "\n")
        return {"cookiefile": _write_private(tmp_path, content + "\n")}
    local = COOKIES_DIR / f"{key}.txt"
    if local.is_file():
        return {"cookiefile": _write_private(tmp_path, local.read_text())}
    browser = os.environ.get("COOKIES_FROM_BROWSER", "").strip()
    if browser:
        return {"cookiesfrombrowser": (browser,)}
    return {}


def detect_platform(url: str):
    """Nhận diện nền tảng theo hostname. Trả về None nếu không hỗ trợ."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    for name, domains in PLATFORMS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return None


def analyze_video(url: str, platform: str) -> dict:
    # Chỉ lấy format đã gộp sẵn video+audio, cao nhất nhưng không quá 1080p.
    # "<=?" cho qua format không rõ chiều cao (Facebook sd/hd không khai báo height)
    fmt = (
        f"b[height<=?{MAX_HEIGHT_LIMIT}][ext=mp4]"
        f"/b[height<=?{MAX_HEIGHT_LIMIT}]"
    )
    opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "format": fmt,
        "cachedir": False,          # môi trường serverless chỉ ghi được /tmp
        **cookie_opts(platform),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    # Độ phân giải tối đa của video (tính trên mọi format có hình)
    heights = [
        f["height"]
        for f in info.get("formats", [])
        if f.get("height") and f.get("vcodec") not in (None, "none")
    ]
    max_height = max(heights) if heights else None

    # Format thực tế được chọn để tải trực tiếp
    protocol = (info.get("protocol") or "")
    direct_url = info.get("url")
    if "m3u8" in protocol or "dash" in protocol:
        direct_url = None           # luồng phân mảnh, không tải trực tiếp được

    return {
        "title": info.get("title"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "max_height": max_height,
        "download_height": info.get("height"),
        "capped": bool(max_height and max_height > MAX_HEIGHT_LIMIT),
        "ext": info.get("ext"),
        "direct_url": direct_url,
    }


class AnalyzeRequest(BaseModel):
    url: str


@app.post("/api/analyze")
async def api_analyze(req: AnalyzeRequest):
    url = req.url.strip()
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook hoặc Douyin")
    try:
        data = await run_in_threadpool(analyze_video, url, platform)
    except Exception as e:
        if "Sign in to confirm" in str(e):
            raise HTTPException(
                422,
                "YouTube đang chặn yêu cầu từ máy chủ (yêu cầu xác minh không phải bot). "
                "Hãy thử video khác hoặc cấu hình cookie YouTube (xem README).",
            )
        if "cookies" in str(e).lower() and platform == "Douyin":
            raise HTTPException(
                422,
                "Douyin cần cookie để phân tích video. Hãy cấu hình cookie Douyin (xem README).",
            )
        raise HTTPException(422, f"Không phân tích được video: {e}")
    if not data["direct_url"]:
        raise HTTPException(
            422,
            "Video này không có file mp4 gộp sẵn để tải trực tiếp "
            "(thường gặp ở YouTube/Facebook chất lượng cao).",
        )
    data["platform"] = platform
    return data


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


def discover_youtube(query: str, sort: str, period: str, limit: int, region: str) -> list:
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,       # chỉ lấy danh sách, không phân tích từng video
        "playlistend": limit,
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
            "url": e["url"],
        })
    return items


@app.get("/api/discover")
async def api_discover(
    region: Literal["vn", "cn"] = "vn",
    platform: Literal["youtube", "tiktok", "douyin"] = "youtube",
    q: str = Query(..., min_length=1, max_length=100),
    sort: Literal["relevance", "popular", "new"] = "popular",
    period: Literal["any", "hour", "today", "week", "month", "year"] = "any",
    limit: int = Query(12, ge=1, le=DISCOVER_MAX_LIMIT),
):
    query = q.strip()
    if not query:
        raise HTTPException(400, "Chủ đề không được để trống")
    if platform not in REGION_PLATFORMS[region]:
        raise HTTPException(400, "Nền tảng này không có ở khu vực đã chọn")
    if platform in DISCOVER_UNSUPPORTED:
        raise HTTPException(501, DISCOVER_UNSUPPORTED[platform])
    try:
        items = await run_in_threadpool(
            discover_youtube, query, sort, period, limit, region
        )
    except Exception as e:
        raise HTTPException(422, f"Không lấy được danh sách video: {e}")
    return {"region": region, "platform": "YouTube", "query": query, "items": items}
