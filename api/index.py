from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

app = FastAPI()

MAX_HEIGHT_LIMIT = 1080

PLATFORMS = {
    "YouTube": ("youtube.com", "youtu.be"),
    "TikTok": ("tiktok.com",),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
}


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


def analyze_video(url: str) -> dict:
    # Chỉ lấy format đã gộp sẵn video+audio, cao nhất nhưng không quá 1080p
    fmt = (
        f"b[height<={MAX_HEIGHT_LIMIT}][ext=mp4]"
        f"/b[height<={MAX_HEIGHT_LIMIT}]"
    )
    opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "format": fmt,
        "cachedir": False,          # môi trường serverless chỉ ghi được /tmp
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
        raise HTTPException(400, "Link không thuộc YouTube, TikTok hoặc Facebook")
    try:
        data = await run_in_threadpool(analyze_video, url)
    except Exception as e:
        raise HTTPException(422, f"Không phân tích được video: {e}")
    if not data["direct_url"]:
        raise HTTPException(
            422,
            "Video này không có file mp4 gộp sẵn để tải trực tiếp "
            "(thường gặp ở YouTube/Facebook chất lượng cao).",
        )
    data["platform"] = platform
    return data
