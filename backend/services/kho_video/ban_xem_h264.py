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

from backend.services.he_thong.co_so_tac_vu import THU_MUC_BIEN_TAP, FFMPEG

MA_CODEC_CAN_CHUYEN_MA = {"hevc", "h265", "av1"}   # H.264 và VP9 trình duyệt đều phát được
SO_BAN_XEM_TOI_DA = 12
THU_MUC_BAN_XEM = THU_MUC_BIEN_TAP / "web"

_guard = threading.Lock()
_locks: dict = {}


def ma_codec_hinh(duong_dan: Path) -> str | None:
    """Tên codec luồng hình đầu tiên (hevc, h264, av1...), None nếu không có hình hoặc không đọc được."""
    if not FFMPEG:
        return None
    try:
        ket_qua = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", str(duong_dan)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    tim_thay = re.search(r"Stream #\d+:\d+[^:]*: Video: (\w+)", ket_qua.stderr or "")
    return tim_thay.group(1).lower() if tim_thay else None


def _duong_dan_ban_xem(duong_dan: Path) -> Path:
    thong_tin = duong_dan.stat()
    khoa = hashlib.sha1(f"{duong_dan.resolve()}|{thong_tin.st_size}|{thong_tin.st_mtime_ns}".encode("utf-8")).hexdigest()[:20]
    return THU_MUC_BAN_XEM / f"{khoa}.mp4"


def _don_bo_nho_ban_xem() -> None:
    try:
        cac_tep = sorted(THU_MUC_BAN_XEM.glob("*.mp4"), key=lambda duong_dan: duong_dan.stat().st_mtime)
        for tep_cu in cac_tep[:-SO_BAN_XEM_TOI_DA]:
            tep_cu.unlink(missing_ok=True)
    except OSError:
        pass


def tao_ban_xem_h264(duong_dan: Path) -> Path:
    """File phát được trong trình duyệt: chính `path` nếu hình đã là H.264/VP9 (hoặc không có hình, hoặc thiếu ffmpeg),
    không thì bản H.264 đã dựng sẵn hoặc dựng mới ở đây (chặn tới khi xong; lần sau dùng lại bản nhớ)."""
    if not FFMPEG or not duong_dan.is_file():
        return duong_dan
    tep_dich = _duong_dan_ban_xem(duong_dan)
    if tep_dich.is_file():
        return tep_dich
    with _guard:
        khoa = _locks.setdefault(str(tep_dich), threading.Lock())
    with khoa:
        if tep_dich.is_file():
            return tep_dich
        if ma_codec_hinh(duong_dan) not in MA_CODEC_CAN_CHUYEN_MA:
            return duong_dan
        THU_MUC_BAN_XEM.mkdir(parents=True, exist_ok=True)
        tep_tam = tep_dich.with_suffix(".part.mp4")
        lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(duong_dan),
               "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
               "-vf", "scale=-2:'min(540,ih)'", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", str(tep_tam)]
        ket_qua = subprocess.run(lenh, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if ket_qua.returncode != 0 or not tep_tam.is_file():
            tep_tam.unlink(missing_ok=True)
            return duong_dan
        os.replace(tep_tam, tep_dich)
        _don_bo_nho_ban_xem()
        return tep_dich
