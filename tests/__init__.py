"""Bộ test AutoReup."""
import os

# Khi chạy test thì KHÔNG bao giờ đồng bộ lên Firebase thật, kể cả khi data/firebase.json đã bật (test riêng của Firebase tự bật lại với máy chủ giả).
os.environ.setdefault("FIREBASE_SYNC", "0")

# Cũng không bao giờ dùng trình duyệt chung / hồ sơ thật khi chạy test, kể cả khi data/trinh_duyet.json đã bật (test riêng tự bật lại với đối tượng giả).
os.environ.setdefault("TRINH_DUYET_CHUNG", "0")
os.environ.setdefault("TRINH_DUYET_HIEN", "0")
