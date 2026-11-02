"""Bộ test AutoReup."""
import os

# Khi chạy test thì KHÔNG bao giờ đồng bộ lên Firebase thật, kể cả khi data/firebase.json đã bật (test riêng của Firebase tự bật lại với máy chủ giả).
os.environ.setdefault("FIREBASE_SYNC", "0")
