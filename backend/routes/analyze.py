"""POST /api/analyze"""

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.schemas import AnalyzeRequest
from backend.services.analyze import analyze_video
from backend.services.downloads import _register_download
from backend.services.platforms import detect_platform


router = APIRouter()


@router.post("/api/analyze")
async def api_analyze(req: AnalyzeRequest):
    url = req.url.strip()
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin, Bilibili hoặc Kuaishou")
    try:
        data = await run_in_threadpool(analyze_video, url, platform)
    except Exception as e:
        if "Sign in to confirm" in str(e):
            raise HTTPException(
                422,
                "YouTube đang chặn yêu cầu từ máy chủ (yêu cầu xác minh không phải bot). "
                "Hãy thử video khác hoặc cấu hình cookie YouTube (xem docs/cai-dat.md, mục Cookie).",
            )
        if platform == "Bilibili":
            raise HTTPException(
                422,
                "Bilibili chỉ cung cấp luồng hình và tiếng tách riêng (hoặc chặn yêu cầu "
                "từ máy chủ) nên chưa tải trực tiếp được. Hãy mở video trên Bilibili.",
            )
        if "cookies" in str(e).lower() and platform == "Douyin":
            raise HTTPException(
                422,
                "Douyin cần cookie để phân tích video. Hãy cấu hình cookie Douyin (xem docs/cai-dat.md, mục Cookie).",
            )
        raise HTTPException(422, f"Không phân tích được video: {e}")
    if not data["direct_url"] and not data["split"]:
        raise HTTPException(
            422,
            "Video này không có file mp4 gộp sẵn để tải trực tiếp "
            "(thường gặp ở YouTube/Facebook chất lượng cao).",
        )
    data["platform"] = platform
    ext = data.get("ext") or "mp4"
    data["proxy_url"] = _register_download(data["direct_url"], ext)
    if data["split"]:
        data["split"]["video"]["proxy_url"] = _register_download(data["split"]["video"]["url"], data["split"]["video"]["ext"])
        data["split"]["audio"]["proxy_url"] = _register_download(data["split"]["audio"]["url"], data["split"]["audio"]["ext"])
    for t in data["audio_tracks"]:
        t["proxy_url"] = _register_download(t["url"], t["ext"])
    return data
