"""Cập nhật yt-dlp trong môi trường đang chạy, tối đa một lần mỗi 24 giờ. Gọi từ run-windows.bat và run-mac.sh.

Nền tảng hay đổi cấu trúc nên yt-dlp cũ là nguyên nhân lỗi phổ biến nhất ("đột nhiên không tải được"), mà `pip install -r`
không nâng cấp gói đã cài. Script này luôn thoát với mã 0 để không bao giờ chặn việc khởi động: không có mạng thì chỉ cảnh
báo rồi chạy tiếp bản đang có.

    YTDLP_UPDATE=0   tắt hẳn
    YTDLP_UPDATE=now cập nhật ngay, bỏ qua giới hạn 24 giờ
"""

import importlib.metadata
import os
from pathlib import Path
import subprocess
import sys
import time

PERIOD = 24 * 3600
STAMP = Path(sys.prefix) / ".clipnest-ytdlp-check"      # nằm trong .venv nên xoá .venv là xoá luôn mốc
PIP_ARGS = ["-m", "pip", "install", "-q", "-U", "--disable-pip-version-check", "--timeout", "8", "--retries", "1",
            "yt-dlp[default,curl-cffi]"]            # cùng extras với requirements.txt để yt-dlp-ejs và curl-cffi không bị gỡ


def installed_version() -> str | None:
    try:
        return importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        return None


def is_due(stamp: Path = STAMP, now: float | None = None, period: float = PERIOD) -> bool:
    try:
        return (time.time() if now is None else now) - stamp.stat().st_mtime >= period
    except OSError:
        return True                                      # chưa kiểm lần nào


def touch(stamp: Path) -> None:
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
    except OSError:
        pass                                             # không ghi được mốc thì lần sau kiểm lại, không sao


def main(env: dict | None = None, run=subprocess.run, stamp: Path = STAMP, version=installed_version, out=print) -> int:
    env = os.environ if env is None else env
    mode = (env.get("YTDLP_UPDATE") or "").strip().lower()
    if mode == "0":
        return 0
    if mode != "now" and not is_due(stamp):
        return 0
    before = version()
    out("Đang kiểm tra bản mới của yt-dlp...")
    try:
        res = run([sys.executable, *PIP_ARGS], capture_output=True, text=True, timeout=180)
        ok = res.returncode == 0
        detail = (res.stderr or res.stdout or "").strip().splitlines()[-1:] or [""]
    except (OSError, subprocess.SubprocessError) as e:
        ok, detail = False, [str(e)]
    touch(stamp)                                         # thất bại (không mạng) cũng đánh dấu để không chờ lại mỗi lần mở
    if not ok:
        out(f"Chưa cập nhật được yt-dlp (có thể đang không có mạng), dùng bản hiện có {before or '?'}. {detail[0][:150]}".strip())
        return 0
    after = version()
    out(f"yt-dlp: {before} -> {after}" if before != after else f"yt-dlp đã là bản mới nhất ({after}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
