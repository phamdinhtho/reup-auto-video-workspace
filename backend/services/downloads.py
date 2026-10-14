"""Mã tải tạm: đăng ký URL do kết quả phân tích sinh ra để phát lại qua /api/download."""

from collections import OrderedDict
import os
import re
import threading
import time
import uuid

import yt_dlp
from yt_dlp.networking import Request

from backend.config import BILIBILI_UA


# Tải qua server: ép trình duyệt tải file về và đặt đúng tên.
# Server chỉ tải các URL do chính kết quả phân tích sinh ra, đăng ký bằng mã tạm; không nhận URL tuỳ ý.
# Mặc định bật; đặt PROXY_DOWNLOAD=0 để tắt (khi đó frontend mở link CDN ở tab mới).
PROXY_DOWNLOAD = os.environ.get("PROXY_DOWNLOAD", "1") == "1"

DOWNLOAD_TTL = 1800

DOWNLOAD_MAX_TOKENS = 500

# mã -> (url, đuôi, thời điểm, header cần gửi lên CDN: User-Agent/Referer/Cookie của phiên phân tích)
_download_tokens: "OrderedDict[str, tuple]" = OrderedDict()

_download_lock = threading.Lock()

# mã -> [(url, header)] các luồng thay thế cùng nội dung (cùng video, codec khác) khi luồng chính bị CDN cắt
_download_alternates: dict = {}

# mã -> URL đã đọc thử được (trong số luồng chính và thay thế): ffmpeg của tab Chỉnh sửa/Lồng tiếng đọc đúng URL này
_download_chosen: dict = {}

PROBE_BYTES = 1024 * 1024        # đọc thử đầu luồng chính từng này trước khi trả file: CDN có lúc cắt hẳn một luồng ở vài trăm KiB
RESUME_RETRIES = 6               # số lần nối tiếp liền nhau mà không nhận thêm byte nào thì bỏ cuộc


def _register_download(url: str, ext: str, headers: dict | None = None, alternates: list | None = None) -> str | None:
    """Đăng ký URL tải, trả đường dẫn /api/download?t=...; None nếu tắt hoặc URL không hợp lệ.
    `alternates`: [(url, header)] các luồng thay thế (chỉ http/https) để đổi sang khi luồng chính bị CDN cắt."""
    if not PROXY_DOWNLOAD or not url or not url.lower().startswith(("http://", "https://")):
        return None
    token = uuid.uuid4().hex
    now = time.time()
    with _download_lock:
        while _download_tokens and (
            len(_download_tokens) >= DOWNLOAD_MAX_TOKENS
            or now - next(iter(_download_tokens.values()))[2] > DOWNLOAD_TTL
        ):
            old, _ = _download_tokens.popitem(last=False)
            _download_alternates.pop(old, None)
            _download_chosen.pop(old, None)
        _download_tokens[token] = (url, ext, now, headers or {})
        alts = [(u, h or {}) for u, h in (alternates or []) if isinstance(u, str) and u.lower().startswith(("http://", "https://"))]
        if alts:
            _download_alternates[token] = alts
    return f"/api/download?t={token}"


def headers_for_url(url: str) -> dict:
    """Header đã đăng ký cho một URL tải (TikTok cần cookie của phiên phân tích); {} nếu không có."""
    with _download_lock:
        for entry in reversed(_download_tokens.values()):
            if entry[0] == url:
                return entry[3]
        for alts in reversed(_download_alternates.values()):      # luồng thay thế cũng cần Referer/Cookie của phiên phân tích
            for alt_url, alt_headers in alts:
                if alt_url == url:
                    return alt_headers
    return {}


def alternates_for(token: str) -> list:
    with _download_lock:
        return list(_download_alternates.get(token) or [])


def _read_probe(up, limit: int = PROBE_BYTES) -> bytes:
    """Đọc tới `limit` byte đầu (hoặc hết luồng); ném lỗi nếu CDN cắt kết nối giữa chừng."""
    buf = bytearray()
    while len(buf) < limit:
        chunk = up.read(min(64 * 1024, limit - len(buf)))
        if not chunk:
            break
        buf += chunk
    return bytes(buf)


def open_best(candidates: list, rng: str = "") -> tuple:
    """Mở luồng đầu tiên trong `candidates` ([(url, header)], luồng chính trước) đọc được. Có luồng thay thế thì đọc thử
    PROBE_BYTES đầu để phát hiện luồng bị cắt ngay; chỉ có một luồng thì trả thẳng, không đọc trước.
    Trả (upstream, ydl, đã_đọc_trước, url đã dùng, header đã dùng); lỗi của luồng cuối được ném lại."""
    last = None
    for i, (url, extra) in enumerate(candidates):
        ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
        headers = {"User-Agent": BILIBILI_UA, **(extra or {})}   # extra: Referer/Cookie của phiên phân tích (TikTok cần)
        if rng:
            headers["Range"] = rng
        up = None
        try:
            up = ydl.urlopen(Request(url, headers=headers))
            head = _read_probe(up) if len(candidates) > 1 and i < len(candidates) - 1 else b""
            return up, ydl, head, url, extra
        except Exception as e:
            last = e
            if up is not None:
                try:
                    up.close()
                except Exception:
                    pass
            ydl.close()
    raise last


def parse_range_start(rng: str) -> int | None:
    """Vị trí byte bắt đầu của `Range: bytes=a-b` (0 khi không có Range); None khi không tính được (vd. bytes=-500)."""
    if not rng:
        return 0
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng)
    return int(m.group(1)) if m and m.group(1) else None


def resumable_chunks(up, ydl, head: bytes, url: str, extra: dict, start: int | None, end: str = "", sleep=time.sleep):
    """Phát dữ liệu của `up` từng khối; kết nối bị cắt giữa chừng thì mở lại CÙNG luồng bằng Range từ byte đã gửi
    (không đổi luồng vì hai luồng là hai file khác nhau). Không tính được vị trí (`start` None) hoặc nguồn không trả 206
    thì ném lỗi như cũ. Luôn đóng `up` và `ydl` khi xong."""
    sent = start
    stalls = 0
    try:
        if head:
            yield head
            if sent is not None:
                sent += len(head)
        while True:
            try:
                while chunk := up.read(256 * 1024):
                    yield chunk
                    if sent is not None:
                        sent += len(chunk)
                    stalls = 0
                return
            except Exception:
                stalls += 1
                if sent is None or stalls > RESUME_RETRIES:
                    raise
                sleep(0.5)
                try:
                    up.close()
                except Exception:
                    pass
                headers = {"User-Agent": BILIBILI_UA, **(extra or {}), "Range": f"bytes={sent}-{end}"}
                up = ydl.urlopen(Request(url, headers=headers))
                if int(getattr(up, "status", None) or 200) != 206:
                    raise RuntimeError("Nguồn không hỗ trợ nối tiếp (Range).")
    finally:
        try:
            up.close()
        except Exception:
            pass
        ydl.close()


def working_url(token: str, url: str, extra: dict) -> str:
    """URL nên cho ffmpeg đọc: luồng chính, hoặc luồng thay thế đọc được khi luồng chính bị CDN cắt (ffmpeg gặp luồng bị
    cắt vẫn thoát "thành công" với file ngắn ngủn nên không tự phát hiện được). Có luồng thay thế thì đọc thử PROBE_BYTES
    một lần và nhớ kết quả cho mã này; không có thì trả luôn `url`."""
    alts = alternates_for(token)
    if not alts:
        return url
    with _download_lock:
        chosen = _download_chosen.get(token)
    if chosen:
        return chosen
    used = url
    try:
        up, ydl, _, used, _ = open_best([(url, extra), *alts])
        up.close()
        ydl.close()
    except Exception:
        used = url                                            # không thử được thì giữ luồng chính như trước
    with _download_lock:
        if token in _download_tokens:
            _download_chosen[token] = used
    return used
