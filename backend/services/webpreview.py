"""Bản xem thử H.264 cho video mà trình duyệt không giải mã được (HEVC/AV1 của Bilibili...).

Video lồng tiếng giữ nguyên luồng hình gốc (`-c:v copy`) nên file cuối vẫn là HEVC: đăng YouTube được, nhưng Edge/Chrome
trên máy không có giải mã HEVC thì chỉ có tiếng, hình đen. Chỉ để XEM trong giao diện, server dựng một bản H.264 nhỏ
(540p) khi được yêu cầu (`?web=1`) và nhớ lại; file thật dùng để xuất/đăng không bị đổi.
"""

import hashlib
import os
import re
import subprocess
import threading
from pathlib import Path

from backend.services.jobs import EDIT_DIR, FFMPEG

NEEDS_TRANSCODE = {"hevc", "h265", "av1"}   # H.264 và VP9 trình duyệt đều phát được
MAX_CACHE_FILES = 12                         # giữ tối đa chừng này bản xem thử, bản cũ nhất bị xoá
WEB_DIR = EDIT_DIR / "web"

_guard = threading.Lock()
_locks: dict = {}


def video_codec(path: Path) -> str | None:
    """Tên codec luồng hình đầu tiên (hevc, h264, av1...), None nếu không có hình hoặc không đọc được."""
    if not FFMPEG:
        return None
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", str(path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"Stream #\d+:\d+[^:]*: Video: (\w+)", r.stderr or "")
    return m.group(1).lower() if m else None


def _cache_path(path: Path) -> Path:
    st = path.stat()
    key = hashlib.sha1(f"{path.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode("utf-8")).hexdigest()[:20]
    return WEB_DIR / f"{key}.mp4"


def _prune() -> None:
    try:
        files = sorted(WEB_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        for old in files[:-MAX_CACHE_FILES]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def ensure(path: Path) -> Path:
    """File phát được trong trình duyệt: chính `path` nếu hình đã là H.264/VP9 (hoặc không có hình, hoặc thiếu ffmpeg),
    không thì bản H.264 đã dựng sẵn hoặc dựng mới ở đây (chặn tới khi xong; lần sau dùng lại bản nhớ)."""
    if not FFMPEG or not path.is_file():
        return path
    dst = _cache_path(path)
    if dst.is_file():
        return dst
    with _guard:
        lock = _locks.setdefault(str(dst), threading.Lock())
    with lock:                                        # nhiều yêu cầu Range cùng lúc chỉ dựng một lần
        if dst.is_file():
            return dst
        if video_codec(path) not in NEEDS_TRANSCODE:
            return path
        WEB_DIR.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".part.mp4")
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(path),
               "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
               "-vf", "scale=-2:'min(540,ih)'", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", str(tmp)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not tmp.is_file():
            tmp.unlink(missing_ok=True)
            return path                               # không dựng được thì trả file gốc: không làm hỏng việc xem
        os.replace(tmp, dst)
        _prune()
        return dst
