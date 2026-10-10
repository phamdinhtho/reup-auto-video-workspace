"""Phân tích một link video bằng yt-dlp: độ phân giải, link tải, luồng hình/tiếng tách riêng, luồng tiếng lồng."""

from fastapi import HTTPException
import yt_dlp

from backend.config import MAX_HEIGHT_LIMIT
from backend.services.platforms import cookie_opts, detect_platform


DESCRIPTION_MAX = 4000


def _pick_split(info: dict):
    """Chọn luồng hình (≤ 1080p, ưu tiên mp4) và luồng tiếng (ưu tiên m4a) tải trực tiếp qua https."""
    def https(f):
        return f.get("url") and (f.get("protocol") or "").startswith("https")

    videos = [
        f for f in info.get("formats") or []
        if https(f) and f.get("vcodec") not in (None, "none") and f.get("acodec") in (None, "none")
        and f.get("height") and f["height"] <= MAX_HEIGHT_LIMIT
    ]
    audios = [
        f for f in info.get("formats") or []
        if https(f) and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if not videos or not audios:
        return None
    v = max(videos, key=lambda f: (f["height"], f.get("ext") == "mp4", f.get("tbr") or 0))
    a = max(audios, key=lambda f: (f.get("ext") == "m4a", f.get("abr") or 0))
    return {
        "video": {"url": v["url"], "height": v["height"], "ext": v.get("ext") or "mp4"},
        "audio": {"url": a["url"], "ext": a.get("ext") or "m4a"},
    }


def _audio_tracks(info: dict) -> list:
    """Các luồng tiếng riêng theo ngôn ngữ (video lồng tiếng): mỗi ngôn ngữ một luồng tốt nhất.
    Chỉ tính luồng có khai báo ngôn ngữ; trả rỗng nếu video chỉ có một ngôn ngữ."""
    best = {}
    for f in info.get("formats") or []:
        lang = f.get("language")
        if not (lang and f.get("url") and (f.get("protocol") or "").startswith("https")):
            continue
        if f.get("vcodec") not in (None, "none") or f.get("acodec") in (None, "none"):
            continue
        key = (f.get("ext") == "m4a", f.get("abr") or 0)
        if lang not in best or key > best[lang][0]:
            best[lang] = (key, f)
    if len(best) < 2:
        return []
    tracks = [{
        "lang": lang,
        "ext": f.get("ext") or "m4a",
        "abr": round(f["abr"]) if f.get("abr") else None,
        "default": "default" in (f.get("format_note") or "").lower(),
        "url": f["url"],
    } for lang, (_, f) in best.items()]
    return sorted(tracks, key=lambda t: (not t["default"], t["lang"]))


_DL_HEADER_KEYS = ("User-Agent", "Referer", "Origin")


def _dl_headers(jar, base: dict, url: str) -> dict:
    """Header để tải một URL CDN: User-Agent/Referer của yt-dlp và cookie của phiên phân tích (TikTok từ chối nếu thiếu).
    Chỉ dùng phía server, không bao giờ trả về trình duyệt."""
    h = {k: v for k, v in (base or {}).items() if k in _DL_HEADER_KEYS}
    try:
        cookie = jar.get_cookie_header(url)
    except Exception:
        cookie = ""
    if cookie:
        h["Cookie"] = cookie
    return h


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
        "cachedir": False,          # không để yt-dlp ghi cache ra đĩa
        **cookie_opts(platform),
    }
    split = None
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            jar = ydl.cookiejar
    except yt_dlp.utils.DownloadError as e:
        # YouTube và Bilibili thường không có file gộp sẵn: trả link hình và tiếng riêng để người dùng tự ghép
        if platform not in ("YouTube", "Bilibili") or "Requested format is not available" not in str(e):
            raise
        with yt_dlp.YoutubeDL({**opts, "format": "bv*", "ignore_no_formats_error": True}) as ydl:
            info = ydl.extract_info(url, download=False)
            jar = ydl.cookiejar
        split = _pick_split(info)
        if not split:
            raise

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
    if "m3u8" in protocol or "dash" in protocol or split:
        direct_url = None           # luồng phân mảnh/tách riêng, không tải trực tiếp được

    tracks = _audio_tracks(info)
    dl_urls = [direct_url, *(split[k]["url"] for k in ("video", "audio") if split), *(t["url"] for t in tracks)]
    return {
        "_dl": {u: _dl_headers(jar, info.get("http_headers"), u) for u in dl_urls if u},   # header tải theo URL (nội bộ)
        "title": info.get("title"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "max_height": max_height,
        "download_height": split["video"]["height"] if split else info.get("height"),
        "split": split,
        "audio_tracks": tracks,
        "capped": bool(max_height and max_height > MAX_HEIGHT_LIMIT),
        "ext": info.get("ext"),
        "description": (info.get("description") or "")[:DESCRIPTION_MAX],
        "channel": info.get("channel") or info.get("uploader"),
        "channel_url": info.get("channel_url") or info.get("uploader_url"),
        "direct_url": direct_url,
    }


def analyze_or_raise(url: str) -> tuple:
    """Kiểm tra link (whitelist nền tảng), phân tích và đổi lỗi yt-dlp thành HTTPException dễ hiểu.
    Trả (nền tảng, dữ liệu phân tích); dùng chung cho /api/analyze và kho."""
    url = url.strip()
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili")
    try:
        data = analyze_video(url, platform)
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
                "Douyin cần cookie để lấy thông tin video. Hãy cấu hình cookie Douyin (xem docs/cai-dat.md, mục Cookie).",
            )
        raise HTTPException(422, f"Không lấy được thông tin video: {e}")
    if not data["direct_url"] and not data["split"]:
        raise HTTPException(
            422,
            "Video này không có file mp4 gộp sẵn để tải trực tiếp "
            "(thường gặp ở YouTube/Facebook chất lượng cao).",
        )
    data["platform"] = platform
    return platform, data
