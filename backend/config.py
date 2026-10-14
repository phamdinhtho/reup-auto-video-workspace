"""Hằng số dùng chung."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # thư mục gốc của dự án
# Thư mục chứa mọi dữ liệu sinh ra khi chạy (kho video, tác vụ, mô hình, cấu hình...). Mặc định data/ trong dự án;
# đặt biến môi trường DATA_DIR (ví dụ D:\clipnest-data) để chuyển sang ổ khác. Từng đường dẫn riêng
# (LIBRARY_DIR, EDIT_DIR, PROFILES_FILE...) vẫn ghi đè được và thắng DATA_DIR.
DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data")


MAX_HEIGHT_LIMIT = 1080


def _env_fps(name: str) -> int:
    """Mức fps tối đa từ biến môi trường: số nguyên dương, 0 (hoặc bỏ trống/sai) là không giới hạn."""
    try:
        return max(0, int(os.environ.get(name) or 0))
    except ValueError:
        return 0


# Tốc độ khung hình tối đa (fps) khi chọn bản để tải: MAX_FPS cho tab Tải video/Quy trình, LIBRARY_MAX_FPS riêng cho
# việc lưu vào Kho. Chỉ là mức ưu tiên: không có bản nào đủ thấp thì lấy bản tốt nhất còn lại và báo `fps_over`.
MAX_FPS = _env_fps("MAX_FPS")
LIBRARY_MAX_FPS = _env_fps("LIBRARY_MAX_FPS")

BILIBILI_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

PLATFORMS = {
    "YouTube": ("youtube.com", "youtu.be"),
    "TikTok": ("tiktok.com",),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
    "Douyin": ("douyin.com", "iesdouyin.com"),
    "Bilibili": ("bilibili.com", "b23.tv"),
    "Kuaishou": ("kuaishou.com", "chenzhongtech.com", "gifshow.com"),
}
