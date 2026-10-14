"""Phân tích một link video bằng yt-dlp: độ phân giải, link tải, luồng hình/tiếng tách riêng, luồng tiếng lồng."""

from fastapi import HTTPException
import yt_dlp

from backend.config import MAX_FPS, MAX_HEIGHT_LIMIT
from backend.services.platforms import detect_platform, ytdlp_opts


DESCRIPTION_MAX = 4000
SPLIT_ALTERNATES = 4          # số luồng thay thế giữ lại cho mỗi loại (hình, tiếng) của video tách riêng


def _format_selector(max_fps: int = 0) -> str:
    """Format gộp sẵn hình+tiếng, cao nhất nhưng không quá 1080p. Có `max_fps` thì thử bản ≤ mức đó trước, không có thì
    rơi về bản tốt nhất. "<=?" cho qua format không rõ chiều cao/fps (Facebook sd/hd không khai báo)."""
    h = f"[height<=?{MAX_HEIGHT_LIMIT}]"
    steps = [f"b{h}[ext=mp4]", f"b{h}"]
    if max_fps:
        f = f"[fps<=?{max_fps}]"
        steps = [f"b{h}{f}[ext=mp4]", f"b{h}{f}", *steps]
    # Bước cuối "b" không lọc: bộ chọn của yt-dlp không so được cạnh ngắn, nên chiều cao > 1080 (video dọc 1080×1920) sẽ
    # làm hỏng cả lần chọn; bản thật sự dùng do _pick_direct chọn lại từ danh sách format
    return "/".join([*steps, "b"])


def _short(f: dict) -> int | None:
    """Cạnh NGẮN của một luồng hình (video dọc 1080×1920 là 1080); chỉ biết chiều cao thì dùng nó. Giới hạn 1080p của app
    tính theo cạnh này: so với chiều cao thì video dọc 1080×1920 (cao 1920) bị loại và rơi xuống 852p."""
    w, h = f.get("width"), f.get("height")
    if w and h:
        return min(int(w), int(h))
    return int(h) if h else None


def _fps(value) -> int | None:
    """fps làm tròn (29.97 → 30); None khi không rõ."""
    try:
        return round(float(value)) or None
    except (TypeError, ValueError):
        return None


def _pick_split(info: dict, max_fps: int = 0):
    """Chọn luồng hình (≤ 1080p, ưu tiên mp4, ≤ max_fps nếu có bản như vậy) và luồng tiếng (ưu tiên m4a) tải trực tiếp qua https."""
    def https(f):
        return f.get("url") and (f.get("protocol") or "").startswith("https")

    videos = [
        f for f in info.get("formats") or []
        if https(f) and f.get("vcodec") not in (None, "none") and f.get("acodec") in (None, "none")
        and _short(f) and _short(f) <= MAX_HEIGHT_LIMIT
    ]
    audios = [
        f for f in info.get("formats") or []
        if https(f) and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if not videos or not audios:
        return None
    if max_fps:   # ưu tiên bản không vượt mức; không bản nào đủ thấp thì giữ nguyên danh sách
        videos = [f for f in videos if not _fps(f.get("fps")) or _fps(f["fps"]) <= max_fps] or videos
    vkey = lambda f: (_short(f), f.get("height") or 0, f.get("ext") == "mp4", f.get("tbr") or 0)       # noqa: E731
    akey = lambda f: (f.get("ext") == "m4a", f.get("abr") or 0)                    # noqa: E731
    v = max(videos, key=vkey)
    a = max(audios, key=akey)
    # Luồng thay thế (tốt nhất trước, không gồm luồng đã chọn): CDN có lúc cắt hẳn MỘT luồng (đã gặp ở Bilibili: bản 852p
    # H.264 bị cắt ở 208 KiB mọi lần trong khi bản HEVC cùng độ phân giải tải 2 MB/s), nên Kho cần luồng khác để đổi sang
    # Cùng đuôi với luồng chính: Kho đặt tên file theo luồng chính, nên webm không được đội lốt .mp4
    v_alt = [x for x in sorted(videos, key=vkey, reverse=True)
             if x["url"] != v["url"] and x.get("ext") == v.get("ext")][:SPLIT_ALTERNATES]
    a_alt = [x for x in sorted(audios, key=akey, reverse=True)
             if x["url"] != a["url"] and x.get("ext") == a.get("ext")][:SPLIT_ALTERNATES]
    return {
        "video": {"url": v["url"], "width": v.get("width"), "height": v["height"], "short": _short(v), "fps": _fps(v.get("fps")),
                  "ext": v.get("ext") or "mp4"},
        "audio": {"url": a["url"], "ext": a.get("ext") or "m4a"},
        "alternates": {
            "video": [{"url": x["url"], "width": x.get("width"), "height": x["height"], "short": _short(x), "fps": _fps(x.get("fps")),
                       "ext": x.get("ext") or "mp4"} for x in v_alt],
            "audio": [{"url": x["url"], "ext": x.get("ext") or "m4a"} for x in a_alt],
        },
    }


def _pick_direct(info: dict, max_fps: int = 0) -> dict | None:
    """Format gộp sẵn hình+tiếng tốt nhất (https, không phải m3u8/dash) có cạnh ngắn ≤ 1080 (ưu tiên mp4, ≤ max_fps nếu có
    bản như vậy). Chọn ở đây chứ không dựa vào bộ chọn của yt-dlp vì nó không so được cạnh ngắn."""
    cands = []
    for f in info.get("formats") or []:
        if not (f.get("url") and (f.get("protocol") or "").startswith("https")):
            continue
        if f.get("vcodec") in (None, "none") or f.get("acodec") in (None, "none"):
            continue
        if _short(f) and _short(f) > MAX_HEIGHT_LIMIT:
            continue
        cands.append(f)
    if max_fps:
        cands = [f for f in cands if not _fps(f.get("fps")) or _fps(f["fps"]) <= max_fps] or cands
    if not cands:
        return None
    return max(cands, key=lambda f: (_short(f) or 0, f.get("height") or 0, f.get("ext") == "mp4", f.get("tbr") or 0))


def _direct_alternates(info: dict, chosen_url: str | None, max_fps: int = 0, ext: str | None = None) -> list:
    """Các file gộp sẵn hình+tiếng khác của video (cùng đuôi với bản đã chọn, https, không phải m3u8/dash), tốt nhất trước,
    để Kho đổi sang khi bản đã chọn bị CDN cắt. Rỗng khi không có."""
    if not chosen_url:
        return []
    ext = ext or info.get("ext")
    out = []
    for f in info.get("formats") or []:
        if not (f.get("url") and f["url"] != chosen_url and (f.get("protocol") or "").startswith("https")):
            continue
        if f.get("vcodec") in (None, "none") or f.get("acodec") in (None, "none") or f.get("ext") != ext:
            continue
        if _short(f) and _short(f) > MAX_HEIGHT_LIMIT:
            continue
        out.append(f)
    if max_fps:
        out = [f for f in out if not _fps(f.get("fps")) or _fps(f["fps"]) <= max_fps] or out
    out.sort(key=lambda f: (_short(f) or 0, f.get("height") or 0, f.get("tbr") or 0), reverse=True)
    return [{"url": f["url"], "width": f.get("width"), "height": f.get("height"), "short": _short(f), "fps": _fps(f.get("fps")),
             "ext": f.get("ext") or "mp4"} for f in out[:SPLIT_ALTERNATES]]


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


def analyze_video(url: str, platform: str, max_fps: int = 0) -> dict:
    # Chỉ lấy format đã gộp sẵn video+audio, cao nhất nhưng không quá 1080p (và ưu tiên ≤ max_fps nếu đặt)
    opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "format": _format_selector(max_fps),
        "cachedir": False,          # không để yt-dlp ghi cache ra đĩa
        **ytdlp_opts(platform),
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
        split = _pick_split(info, max_fps)
        if not split:
            raise

    # Độ phân giải và tốc độ khung hình tối đa của video (tính trên mọi format có hình)
    video_formats = [f for f in info.get("formats", []) if f.get("vcodec") not in (None, "none")]
    shorts = [x for x in (_short(f) for f in video_formats) if x]
    max_height = max(shorts) if shorts else None      # cạnh ngắn: video dọc 1080×1920 là 1080p
    fps_all = [x for x in (_fps(f.get("fps")) for f in video_formats) if x]
    max_fps_seen = max(fps_all) if fps_all else None

    # Format thực tế được chọn để tải trực tiếp
    protocol = (info.get("protocol") or "")
    direct_url = info.get("url")
    direct_ext = info.get("ext")
    download_height = info.get("height")
    download_fps = _fps(info.get("fps"))
    if "m3u8" in protocol or "dash" in protocol or split:
        direct_url = None           # luồng phân mảnh/tách riêng, không tải trực tiếp được
    if split:
        download_height, download_fps = split["video"].get("short") or split["video"]["height"], split["video"]["fps"]
    else:
        picked = _pick_direct(info, max_fps)
        if picked:                  # bản có cạnh ngắn cao nhất ≤ 1080 (yt-dlp không so được cạnh ngắn nên có thể chọn bản thấp)
            direct_url, direct_ext = picked["url"], picked.get("ext")
            download_height, download_fps = _short(picked) or picked.get("height"), _fps(picked.get("fps"))
        elif direct_url and (_short(info) or 0) > MAX_HEIGHT_LIMIT:
            direct_url = None       # bản yt-dlp chọn vượt giới hạn và không có bản nào thấp hơn: coi như không có file gộp sẵn

    tracks = _audio_tracks(info)
    alternates = (split or {}).get("alternates") or {}
    direct_alt = _direct_alternates(info, direct_url, max_fps, direct_ext)
    dl_urls = [direct_url, *(split[k]["url"] for k in ("video", "audio") if split),
               *(a["url"] for k in ("video", "audio") for a in alternates.get(k) or []),
               *(a["url"] for a in direct_alt), *(t["url"] for t in tracks)]
    return {
        "_dl": {u: _dl_headers(jar, info.get("http_headers"), u) for u in dl_urls if u},   # header tải theo URL (nội bộ)
        "title": info.get("title"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "max_height": max_height,
        "download_height": download_height,
        "max_fps": max_fps_seen,
        "download_fps": download_fps,
        "fps_limit": max_fps or None,
        "fps_over": bool(max_fps and download_fps and download_fps > max_fps),   # không có bản nào ≤ mức đặt nên lấy bản cao hơn
        "split": split,
        "direct_alternates": direct_alt,       # chỉ dùng phía server (route /api/analyze bỏ trước khi trả)
        "audio_tracks": tracks,
        "capped": bool(max_height and max_height > MAX_HEIGHT_LIMIT),
        "ext": direct_ext,
        "description": (info.get("description") or "")[:DESCRIPTION_MAX],
        "channel": info.get("channel") or info.get("uploader"),
        "channel_url": info.get("channel_url") or info.get("uploader_url"),
        "direct_url": direct_url,
    }


def analyze_or_raise(url: str, max_fps: int | None = None) -> tuple:
    """Kiểm tra link (whitelist nền tảng), phân tích và đổi lỗi yt-dlp thành HTTPException dễ hiểu.
    Trả (nền tảng, dữ liệu phân tích); dùng chung cho /api/analyze và kho. `max_fps` None là dùng MAX_FPS, 0 là không giới hạn."""
    url = url.strip()
    platform = detect_platform(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili")
    try:
        data = analyze_video(url, platform, MAX_FPS if max_fps is None else max_fps)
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
