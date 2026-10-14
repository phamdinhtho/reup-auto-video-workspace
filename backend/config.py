"""Hằng số dùng chung."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # thư mục gốc của dự án
# Thư mục chứa mọi dữ liệu sinh ra khi chạy (kho video, tác vụ, mô hình, cấu hình...). Mặc định data/ trong dự án;
# đặt biến môi trường DATA_DIR (ví dụ D:\clipnest-data) để chuyển sang ổ khác. Từng đường dẫn riêng
# (LIBRARY_DIR, EDIT_DIR, PROFILES_FILE...) vẫn ghi đè được và thắng DATA_DIR.
DATA_DIR = Path(os.environ.get("DATA_DIR") or ROOT / "data")


MAX_HEIGHT_LIMIT = 1080


def _env_int(name: str) -> int:
    """Số nguyên không âm từ biến môi trường; bỏ trống hoặc sai thì 0."""
    try:
        return max(0, int(os.environ.get(name) or 0))
    except ValueError:
        return 0


# Tốc độ khung hình tối đa (fps) khi chọn bản để tải: MAX_FPS cho tab Tải video/Quy trình, LIBRARY_MAX_FPS riêng cho
# việc lưu vào Kho. Chỉ là mức ưu tiên: không có bản nào đủ thấp thì lấy bản tốt nhất còn lại và báo `fps_over`.
MAX_FPS = _env_int("MAX_FPS")
LIBRARY_MAX_FPS = _env_int("LIBRARY_MAX_FPS")
# Số kết nối song song cho MỘT video khi lưu vào Kho (1 = như cũ). Chỉ có tác dụng với file lớn và nền tảng không bị phạt
# vì nhiều kết nối; Bilibili luôn dùng 1. Đã đo trên CDN thử: 4 kết nối nhanh gấp ~2,4 lần một kết nối.
LIBRARY_CONNECTIONS = max(1, min(8, _env_int("LIBRARY_CONNECTIONS")))
# Giây tối đa dành cho lượt thử luồng trực tiếp chất lượng cao (1080) khi còn đường khác (snapwc) để thử; hết hạn thì chuyển
# sang đường khác. Muốn ưu tiên 1080×1920 hơn tốc độ thì tăng (ví dụ 240).
LIBRARY_DIRECT_WAIT = max(20, _env_int("LIBRARY_DIRECT_WAIT") or 75)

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
