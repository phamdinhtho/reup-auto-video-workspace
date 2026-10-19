"""Hằng số cấu hình dùng chung toàn hệ thống."""

import os
from pathlib import Path

# Thư mục gốc của dự án
THU_MUC_GOC = Path(__file__).resolve().parent.parent

# Thư mục chứa mọi dữ liệu sinh ra khi chạy (kho video, tác vụ, mô hình, cấu hình...).
# Mặc định data/ trong dự án; đặt biến môi trường DATA_DIR (ví dụ D:\clipnest-data) để chuyển sang ổ khác.
THU_MUC_DU_LIEU = Path(os.environ.get("DATA_DIR") or THU_MUC_GOC / "data")

GIOI_HAN_CHIEU_CAO_TOI_DA = 1080


def _so_nguyen_moi_truong(ten: str) -> int:
    """Số nguyên không âm từ biến môi trường; bỏ trống hoặc sai thì 0."""
    try:
        return max(0, int(os.environ.get(ten) or 0))
    except ValueError:
        return 0


# Tốc độ khung hình tối đa (fps) khi chọn bản để tải
FPS_TOI_DA = _so_nguyen_moi_truong("MAX_FPS")
KHO_FPS_TOI_DA = _so_nguyen_moi_truong("LIBRARY_MAX_FPS")

# Số kết nối song song cho MỘT video khi lưu vào Kho
KHO_SO_KET_NOI = max(1, min(8, _so_nguyen_moi_truong("LIBRARY_CONNECTIONS")))

# Giây tối đa dành cho lượt thử luồng trực tiếp chất lượng cao (1080)
KHO_CHO_TRUC_TIEP = max(20, _so_nguyen_moi_truong("LIBRARY_DIRECT_WAIT") or 75)

CHUOI_DAI_DIEN_BILIBILI = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

NEN_TANG = {
    "YouTube": ("youtube.com", "youtu.be"),
    "TikTok": ("tiktok.com",),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
    "Douyin": ("douyin.com", "iesdouyin.com"),
    "Bilibili": ("bilibili.com", "b23.tv"),
    "Kuaishou": ("kuaishou.com", "chenzhongtech.com", "gifshow.com"),
}

# Tên tương thích chuyển tiếp
ROOT = THU_MUC_GOC
DATA_DIR = THU_MUC_DU_LIEU
MAX_HEIGHT_LIMIT = GIOI_HAN_CHIEU_CAO_TOI_DA
_env_int = _so_nguyen_moi_truong
MAX_FPS = FPS_TOI_DA
LIBRARY_MAX_FPS = KHO_FPS_TOI_DA
LIBRARY_CONNECTIONS = KHO_SO_KET_NOI
LIBRARY_DIRECT_WAIT = KHO_CHO_TRUC_TIEP
BILIBILI_UA = CHUOI_DAI_DIEN_BILIBILI
PLATFORMS = NEN_TANG
