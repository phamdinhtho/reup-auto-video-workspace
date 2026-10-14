"""GET /api/download (tải qua server, chỉ chạy máy cá nhân)"""

import re
import time
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request as HTTPRequest
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from backend.services.downloads import (
    DOWNLOAD_TTL, PROXY_DOWNLOAD, _download_lock, _download_tokens, alternates_for, open_best, parse_range_start,
    resumable_chunks,
)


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

    rng = request.headers.get("range", "")
    if not re.fullmatch(r"bytes=\d*-\d*", rng):       # chỉ nhận dạng đơn giản (tua khi xem trước)
        rng = ""
    # Luồng chính trước; CDN có lúc cắt hẳn một luồng (Bilibili) nên còn luồng thay thế thì thử đọc đầu luồng trước khi trả file
    candidates = [(url, extra), *alternates_for(t)]
    try:
        upstream, ydl, head, used_url, used_extra = await run_in_threadpool(open_best, candidates, rng)
    except Exception as e:
        raise HTTPException(502, f"Nền tảng từ chối tải file (link có thể gắn với IP/header): {str(e)[:150]}")

    end = rng.split("-", 1)[1] if rng else ""
    headers = {"Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{quote(filename)}',
               "Accept-Ranges": "bytes"}
    length = upstream.headers.get("Content-Length")
    if length:
        headers["Content-Length"] = length
    status = 206 if upstream.status == 206 else 200
    if status == 206 and upstream.headers.get("Content-Range"):
        headers["Content-Range"] = upstream.headers["Content-Range"]
    start = parse_range_start(rng) if status == 206 or not rng else None
    return StreamingResponse(
        resumable_chunks(upstream, ydl, head, used_url, used_extra, start, end), status_code=status,
        media_type=upstream.headers.get("Content-Type") or "application/octet-stream", headers=headers,
    )
