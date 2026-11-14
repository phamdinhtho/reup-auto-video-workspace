"""Khám phá video theo chủ đề: tìm kiếm YouTube (yt-dlp) và Bilibili (API tìm kiếm công khai)."""

import base64
import html
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import quote, urlencode

import yt_dlp
from yt_dlp.networking import Request

from backend.shared.constants.cau_hinh import CHUOI_DAI_DIEN_BILIBILI, THU_MUC_DU_LIEU
from backend.tai_ve.services.nen_tang import tuy_chon_ytdlp
from backend.shared.du_lieu.luu_tru import ghi_json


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
        "Douyin không tìm kiếm được từ máy chủ: yt-dlp không có tìm kiếm cho Douyin và trang tìm kiếm đòi captcha với "
        "trình duyệt do chương trình điều khiển. Ở trang Khám phá hãy dùng dấu trang \"Lấy từ Douyin\" trong trình duyệt "
        "của bạn rồi bấm Dán danh sách (cookie chỉ giúp phân tích từng link Douyin)."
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
        **tuy_chon_ytdlp("youtube"),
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


# Bilibili chặn 412 khi nhận nhiều yêu cầu ẩn danh liên tiếp (vài chục phút). Các lớp giảm rủi ro, dùng chung cho
# Khám phá và danh sách video kênh:
#   1. nhớ kết quả vừa lấy (kể cả qua lần khởi động lại: data/bilibili.json), và khi Bilibili đang chặn thì
#      dùng lại bản nhớ cũ để người dùng vẫn thấy danh sách (bilibili_take_stale cho biết bản đó cũ tới đâu);
#   2. dùng lại mã thiết bị ẩn danh (buvid), cũng nhớ qua lần khởi động lại;
#   3. ngừng gọi một lúc sau khi bị chặn, nghỉ lâu dần nếu bị chặn liên tiếp (10 phút, 20, 40... tối đa 2 giờ);
#   4. giãn cách các yêu cầu (BILIBILI_MIN_GAP);
#   5. bị 412 khi gọi trực tiếp thì thử một lần qua trình duyệt thật (trinh_duyet_bilibili.py), có nghỉ giữa các lần thử.
# Đã đo (13/10/2026): giả lập vân tay TLS Chrome bằng curl_cffi bị 412 ở đúng endpoint danh sách kênh trong khi
# yêu cầu urllib thường lại qua, nên không dùng cách đó; trình duyệt thật mới là đường dự phòng đáng tin.
BILIBILI_CACHE_TTL = 300     # giây: kết quả tìm kiếm (Khám phá)
BILIBILI_LIST_TTL = 1800     # giây: danh sách video của kênh (ít đổi: mở lại kênh, "Xem thêm", crawl không gọi nữa)
BILIBILI_STALE_MAX = 7 * 86400   # giây: bản nhớ cũ nhất còn dùng được khi Bilibili đang chặn
BILIBILI_CACHE_MAX = 64
BILIBILI_BUVID_TTL = 3600    # giây: xin mã `buvid` mới mỗi lần trông như một thiết bị lạ
BILIBILI_BLOCK_PAUSE = 600   # giây nghỉ sau lần 412 đầu tiên (nhân đôi mỗi lần bị chặn liên tiếp)
BILIBILI_BLOCK_MAX = 7200    # giây: trần thời gian nghỉ
BILIBILI_MIN_GAP = 1.2       # giây tối thiểu giữa hai yêu cầu tới Bilibili
BILIBILI_BROWSER_COOLDOWN = 600   # giây giữa hai lần thử qua trình duyệt thật
BILIBILI_STATE_FILE = Path(os.environ.get("BILIBILI_STATE_FILE") or THU_MUC_DU_LIEU / "bilibili.json")
BILIBILI_PERSIST = os.environ.get("BILIBILI_PERSIST", "1") != "0"

_bili_lock = threading.Lock()
_bili_net_lock = threading.Lock()
_bili_state = {"buvid": "", "buvid_at": 0.0, "blocked_until": 0.0, "block_count": 0, "browser_at": 0.0, "last_call": 0.0}
_bili_cache: dict = {}   # khoá -> (thời điểm lưu, dữ liệu)
_bili_loaded = False
_bili_tl = threading.local()   # stale_at của lần bilibili_cached gần nhất trên luồng này
_BILI_SAVED_KEYS = ("buvid", "buvid_at", "blocked_until", "block_count")


class BilibiliBlocked(RuntimeError):
    """Bilibili đang chặn (412) hoặc đang nghỉ sau lần chặn."""


def _bili_ensure_loaded() -> None:
    """Nạp trạng thái đã lưu (mã thiết bị, thời hạn chặn, bộ nhớ) một lần cho mỗi lần chạy."""
    global _bili_loaded
    if _bili_loaded:
        return
    _bili_loaded = True
    if not BILIBILI_PERSIST:
        return
    try:
        raw = json.loads(BILIBILI_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict):
        return
    with _bili_lock:
        for k in _BILI_SAVED_KEYS:
            v = raw.get(k)
            if isinstance(_bili_state[k], str):
                if isinstance(v, str):
                    _bili_state[k] = v
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                _bili_state[k] = v
        for row in raw.get("cache") or []:
            try:
                key, ts, data = row
                _bili_cache[tuple(key) if isinstance(key, list) else key] = (float(ts), data)
            except (TypeError, ValueError):
                continue


def _bili_save() -> None:
    if not BILIBILI_PERSIST:
        return
    with _bili_lock:
        payload = {k: _bili_state[k] for k in _BILI_SAVED_KEYS}
        payload["cache"] = [[list(k) if isinstance(k, tuple) else k, ts, data] for k, (ts, data) in _bili_cache.items()]
    try:
        ghi_json(BILIBILI_STATE_FILE, payload, "trạng thái Bilibili")
    except Exception:
        pass                                  # không ghi được thì vẫn chạy bình thường (chỉ mất khi khởi động lại)


def _bilibili_blocked_error(wait: float) -> RuntimeError:
    minutes = max(1, round(wait / 60))
    return BilibiliBlocked(f"Bilibili đang tạm chặn truy cập (412), hãy thử lại sau khoảng {minutes} phút")


def _bilibili_block() -> RuntimeError:
    """Ghi nhận bị 412: ngừng gọi một lúc (lâu dần nếu bị liên tiếp) và bỏ mã thiết bị cũ để lần sau xin mã mới."""
    with _bili_lock:
        n = int(_bili_state.get("block_count") or 0) + 1
        pause = min(BILIBILI_BLOCK_PAUSE * 2 ** (n - 1), BILIBILI_BLOCK_MAX)
        _bili_state.update(blocked_until=time.time() + pause, block_count=n, buvid="")
    _bili_save()
    return _bilibili_blocked_error(pause)


def _bili_space_out() -> None:
    """Giãn cách giữa hai yêu cầu liên tiếp (mọi luồng dùng chung) để không bắn dồn."""
    with _bili_net_lock:
        wait = BILIBILI_MIN_GAP - (time.time() - _bili_state["last_call"])
        if wait > 0:
            time.sleep(wait)
        _bili_state["last_call"] = time.time()


def _bilibili_via_browser(url: str):
    """Thử một lần qua trình duyệt thật khi gọi trực tiếp bị 412. Trả `data` nếu được, không thì None."""
    from backend.tai_ve.services import trinh_duyet_bilibili

    if not trinh_duyet_bilibili.co_trinh_duyet():
        return None
    now = time.time()
    if now - _bili_state["browser_at"] < BILIBILI_BROWSER_COOLDOWN:
        return None
    _bili_state["browser_at"] = now
    print("Bilibili trả 412: thử một lần qua trình duyệt thật...")
    try:
        data = trinh_duyet_bilibili.goi_api_trong_trinh_duyet(url)
    except Exception as e:
        print(f"Bilibili: trình duyệt thật không qua được ({e})")
        return None
    if isinstance(data, dict) and data.get("code") == 0:
        print("Bilibili: đã qua được bằng trình duyệt thật")
        return data.get("data") or {}
    print(f"Bilibili: trình duyệt thật nhận code={data.get('code') if isinstance(data, dict) else '?'}")
    return None


def _bilibili_json(ydl, url: str, cookie: str = "", chap_nhan: tuple = (0,)) -> dict:
    """Gọi một API Bilibili, trả `data`. `chap_nhan`: các mã `code` coi là thành công (endpoint `nav` trả -101 khi chưa
    đăng nhập nhưng vẫn kèm khoá ký wbi)."""
    _bili_ensure_loaded()
    wait = _bili_state["blocked_until"] - time.time()
    if wait > 0:
        raise _bilibili_blocked_error(wait)   # đang nghỉ sau 412: không gọi để khỏi bị chặn lâu hơn
    _bili_space_out()
    # Chỉ UA + Referer (đã chạy ổn lâu nay); thêm Origin/Accept/Accept-Language hay giả vân tay Chrome đều bị 412
    headers = {"User-Agent": CHUOI_DAI_DIEN_BILIBILI, "Referer": "https://www.bilibili.com/"}
    if cookie:
        headers["Cookie"] = cookie
    err = None
    data = None
    try:
        data = json.loads(ydl.urlopen(Request(url, headers=headers)).read().decode())
    except Exception as e:
        if "412" not in str(e):
            raise
        err = e
    if err is not None or data.get("code") == -412:
        viaed = _bilibili_via_browser(url)       # trình duyệt thật có thể qua được khi urllib bị chặn
        if viaed is not None:
            _bili_state["block_count"] = 0
            return viaed
        raise _bilibili_block() from err
    if data.get("code") not in chap_nhan:
        raise RuntimeError(data.get("message") or "Bilibili trả lỗi")
    if _bili_state["block_count"]:
        _bili_state["block_count"] = 0            # gọi được trở lại: lần chặn sau tính từ đầu
        _bili_save()
    return data["data"]


def bilibili_cookie(ydl, opts: dict) -> str:
    """Cookie gửi kèm API Bilibili. Rỗng khi đã có cookie đăng nhập (yt-dlp tự gắn); không thì là mã `buvid`
    ẩn danh (không cần đăng nhập), được dùng lại tới BILIBILI_BUVID_TTL (cả qua lần khởi động lại)."""
    if any(k in opts for k in ("cookiefile", "cookiesfrombrowser")):
        return ""
    _bili_ensure_loaded()
    with _bili_lock:
        fresh = _bili_state["buvid"] and time.time() - _bili_state["buvid_at"] < BILIBILI_BUVID_TTL
    if fresh:
        return _bili_state["buvid"]
    ids = _bilibili_json(ydl, "https://api.bilibili.com/x/frontend/finger/spi")
    with _bili_lock:
        _bili_state["buvid"] = f"buvid3={ids['b_3']}; buvid4={ids['b_4']}"
        _bili_state["buvid_at"] = time.time()
        value = _bili_state["buvid"]
    _bili_save()
    return value


def bilibili_cached(key, fetch, ttl: float | None = None):
    """Trả dữ liệu đã nhớ cho `key` nếu còn trong `ttl` (mặc định BILIBILI_CACHE_TTL), không thì gọi `fetch()` rồi
    nhớ lại. Lỗi không được nhớ. Nếu `fetch` báo Bilibili đang chặn mà có bản nhớ cũ (trong BILIBILI_STALE_MAX) thì
    trả bản cũ đó và ghi thời điểm của nó cho bilibili_take_stale()."""
    _bili_ensure_loaded()
    _bili_tl.stale_at = None
    ttl = BILIBILI_CACHE_TTL if ttl is None else ttl
    now = time.time()
    hit = _bili_cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    try:
        data = fetch()
    except BilibiliBlocked:
        if hit and now - hit[0] < BILIBILI_STALE_MAX:
            _bili_tl.stale_at = hit[0]
            return hit[1]
        raise
    with _bili_lock:
        if key not in _bili_cache and len(_bili_cache) >= BILIBILI_CACHE_MAX:
            _bili_cache.pop(next(iter(_bili_cache)), None)   # bỏ mục nhớ lâu nhất
        _bili_cache[key] = (now, data)
    _bili_save()
    return data


def bilibili_take_stale() -> float | None:
    """Thời điểm (epoch) của bản nhớ cũ mà lần bilibili_cached vừa rồi (trên luồng này) phải dùng; None nếu dữ liệu mới."""
    value = getattr(_bili_tl, "stale_at", None)
    _bili_tl.stale_at = None
    return value


def bilibili_trang_thai_chan() -> tuple:
    """(số giây còn phải nghỉ sau lần bị 412, số lần bị chặn liên tiếp). Chỉ đọc, không gọi mạng; trang Kiểm tra tính năng dùng
    để khỏi gọi thêm Bilibili khi đang bị chặn."""
    _bili_ensure_loaded()
    with _bili_lock:
        con_lai = float(_bili_state.get("blocked_until") or 0) - time.time()
        return max(0.0, con_lai), int(_bili_state.get("block_count") or 0)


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
    opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
    with yt_dlp.YoutubeDL(opts) as ydl:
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
        url = "https://api.bilibili.com/x/web-interface/search/type?" + urlencode(params)
        # Khoá bỏ mốc thời gian (đổi theo từng giây) để cùng một lần tìm dùng lại được kết quả đã nhớ
        key = ("search", query, sort, period, offset // limit, limit)
        data = bilibili_cached(
            key, lambda: _bilibili_json(ydl, url, bilibili_cookie(ydl, opts))   # buvid ẩn danh nếu chưa có cookie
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
