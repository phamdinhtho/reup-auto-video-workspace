"""GET /api/download (tải qua server, chỉ chạy máy cá nhân)"""

import re
import time
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request as HTTPRequest
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
import yt_dlp
from yt_dlp.networking import Request

from backend.config import BILIBILI_UA
from backend.services.downloads import DOWNLOAD_TTL, PROXY_DOWNLOAD, _download_lock, _download_tokens


router = APIRouter()


@router.get("/api/download")
async def api_download(request: HTTPRequest, t: str = Query(..., max_length=64), name: str = Query("", max_length=200)):
    with _download_lock:
        entry = _download_tokens.get(t)
    if not PROXY_DOWNLOAD or not entry or time.time() - entry[2] > DOWNLOAD_TTL:
        raise HTTPException(404, "Link tải đã hết hạn, hãy bấm Lấy thông tin lại.")
    url, ext, _, extra = entry
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "video"
    base = re.sub(r"\.(mp4|m4a|webm|mp3|mkv)$", "", base, flags=re.I)[:150]
    filename = f"{base}.{re.sub(r'[^a-z0-9]', '', ext.lower()) or 'mp4'}"

    ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
    up_headers = {"User-Agent": BILIBILI_UA, **extra}   # extra: Referer/Cookie của phiên phân tích (TikTok cần)
    rng = request.headers.get("range", "")
    if re.fullmatch(r"bytes=\d*-\d*", rng):             # cho phép tua khi xem trước
        up_headers["Range"] = rng
    try:
        upstream = await run_in_threadpool(ydl.urlopen, Request(url, headers=up_headers))
    except Exception as e:
        ydl.close()
        raise HTTPException(502, f"Nền tảng từ chối tải file (link có thể gắn với IP/header): {str(e)[:150]}")

    def stream():
        try:
            while chunk := upstream.read(256 * 1024):
                yield chunk
        finally:
            upstream.close()
            ydl.close()

    headers = {"Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{quote(filename)}',
               "Accept-Ranges": "bytes"}
    length = upstream.headers.get("Content-Length")
    if length:
        headers["Content-Length"] = length
    status = 206 if upstream.status == 206 else 200
    if status == 206 and upstream.headers.get("Content-Range"):
        headers["Content-Range"] = upstream.headers["Content-Range"]
    return StreamingResponse(
        stream(), status_code=status,
        media_type=upstream.headers.get("Content-Type") or "application/octet-stream", headers=headers,
    )
