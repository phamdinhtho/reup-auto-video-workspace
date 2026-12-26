#!/usr/bin/env bash
# Khởi động trong container: màn hình ảo + noVNC (để đăng nhập các trang) rồi tới API.
set -euo pipefail

# Container vừa khởi động nên chưa có Chrome nào chạy: khoá hồ sơ còn lại là của lần bị tắt đột ngột
find /data -maxdepth 4 -name 'Singleton*' \( -type l -o -type f \) -delete 2>/dev/null || true
rm -f /tmp/.X1-lock /tmp/.X11-unix/X1

# Bắt buộc có mật khẩu: trang web bất kỳ trong trình duyệt của máy cũng gọi được WebSocket tới 127.0.0.1
MK=/data/vnc-mat-khau.txt
if [ ! -s "$MK" ]; then
  (umask 077; python -c "import secrets; print(''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(8)))" > "$MK")
fi
(umask 077; tigervncpasswd -f < "$MK" > /tmp/vnc-passwd)

Xtigervnc :1 -geometry "${MAN_HINH:-1600x900}" -depth 24 -localhost=1 -SecurityTypes VncAuth -PasswordFile /tmp/vnc-passwd \
  -AlwaysShared=1 > /tmp/xvnc.log 2>&1 &
for _ in $(seq 50); do [ -S /tmp/.X11-unix/X1 ] && break; sleep 0.1; done
[ -S /tmp/.X11-unix/X1 ] || { echo "Không mở được màn hình ảo:"; cat /tmp/xvnc.log; exit 1; }
openbox > /tmp/openbox.log 2>&1 &
websockify --web /usr/share/novnc 6080 127.0.0.1:5901 > /tmp/websockify.log 2>&1 &

python tools/update_ytdlp.py
exec python -m uvicorn backend.dev:app --host 0.0.0.0 --port 8000
