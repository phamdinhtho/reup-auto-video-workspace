#!/usr/bin/env bash
# Chạy ClipNest trên macOS (và Linux): tìm Python 3.10+, tạo .venv nếu chưa có, cài thư viện, mở server local.
#   ./run-mac.sh                 # API http://127.0.0.1:8000; giao diện là autoreup-web (cổng 5173)
#   PORT=9000 ./run-mac.sh       # đổi cổng
#   NO_OPEN=1 ./run-mac.sh       # không tự mở trình duyệt
#   PYTHON=python3.12 ./run-mac.sh   # chỉ định Python muốn dùng
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"

ok_python() {   # Python phải từ 3.10 trở lên (python3 có sẵn của macOS thường là 3.9, quá cũ)
  command -v "$1" >/dev/null 2>&1 && "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null
}

if [ ! -d .venv ]; then
  PY=""
  for cand in "${PYTHON:-}" python3.13 python3.12 python3.11 python3.10 python3 python; do
    [ -n "$cand" ] && ok_python "$cand" && PY="$cand" && break
  done
  if [ -z "$PY" ]; then
    cat >&2 <<'MSG'
Không tìm thấy Python 3.10 trở lên (python3 có sẵn của macOS thường chỉ là 3.9).
Cài một trong hai cách rồi chạy lại ./run-mac.sh:
  - Có Homebrew:   brew install python
  - Không có brew: tải bộ cài macOS tại https://www.python.org/downloads/
MSG
    exit 1
  fi
  "$PY" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
if ! python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Thư mục .venv được tạo bằng Python cũ (< 3.10). Hãy xoá nó (rm -rf .venv) rồi chạy lại." >&2
  exit 1
fi
pip install -q -r requirements-local.txt

command -v ffmpeg >/dev/null 2>&1 || echo "Lưu ý: chưa có ffmpeg nên tab Chỉnh sửa và lồng tiếng bị tắt (xem README để cài)."

# Cập nhật yt-dlp (tối đa một lần mỗi 24 giờ, không bao giờ chặn việc khởi động). Tắt: YTDLP_UPDATE=0; ép ngay: YTDLP_UPDATE=now
python tools/update_ytdlp.py || true

if [ -z "${NO_OPEN:-}" ]; then
  (sleep 2 && open "http://127.0.0.1:${PORT}" 2>/dev/null || true) &
fi
echo "Đang chạy tại http://127.0.0.1:${PORT} (bấm Ctrl + C để dừng)"
echo "Giao diện: chạy autoreup-web (npm run dev) rồi mở http://127.0.0.1:5173 (mở cổng ${PORT} cũng tự chuyển sang đó)"
exec uvicorn backend.dev:app --host 127.0.0.1 --port "$PORT" --reload
