"""POST /api/analyze, POST /api/quality"""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas import AnalyzeRequest
from backend.services.analyze import analyze_or_raise
from backend.services.downloads import _register_download


router = APIRouter()


@router.post("/api/analyze")
async def api_analyze(req: AnalyzeRequest):
    _, data = await run_in_threadpool(analyze_or_raise, req.url)
    dl = data.pop("_dl", {})   # header/cookie phía server, không trả về trình duyệt
    ext = data.get("ext") or "mp4"
    direct_alt = data.pop("direct_alternates", None) or []   # chỉ dùng phía server, không trả về trình duyệt
    data["proxy_url"] = _register_download(data["direct_url"], ext, dl.get(data["direct_url"]),
                                           [(a["url"], dl.get(a["url"])) for a in direct_alt])
    if data["split"]:
        alt = data["split"].pop("alternates", None) or {}   # chỉ dùng phía server, không trả về trình duyệt
        for k in ("video", "audio"):
            part = data["split"][k]
            others = [(a["url"], dl.get(a["url"])) for a in alt.get(k) or []]   # luồng thay thế khi luồng chính bị CDN cắt
            part["proxy_url"] = _register_download(part["url"], part["ext"], dl.get(part["url"]), others)
    for t in data["audio_tracks"]:
        t["proxy_url"] = _register_download(t["url"], t["ext"], dl.get(t["url"]))
    return data


QUALITY_KEYS = ("max_height", "download_height", "max_fps", "download_fps", "fps_limit", "fps_over", "capped")


@router.post("/api/quality")
async def api_quality(req: AnalyzeRequest):
    """Độ phân giải và fps của video, không đăng ký mã tải (nút "Kiểm tra chất lượng" ở Khám phá và Kênh đã lưu)."""
    _, data = await run_in_threadpool(analyze_or_raise, req.url)
    return {k: data.get(k) for k in QUALITY_KEYS}
