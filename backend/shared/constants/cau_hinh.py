"""Hằng số cấu hình dùng chung toàn hệ thống."""

import os
from pathlib import Path
import shutil

# Thư mục gốc của dự án
THU_MUC_GOC = Path(__file__).resolve().parent.parent.parent.parent

# Thư mục chứa mọi dữ liệu sinh ra khi chạy (kho video, tác vụ, mô hình, cấu hình...).
# Mặc định data/ trong dự án; đặt biến môi trường DATA_DIR (ví dụ D:\clipnest-data) để chuyển sang ổ khác.
THU_MUC_DU_LIEU = Path(os.environ.get("DATA_DIR") or THU_MUC_GOC / "data")

# Công cụ và thư mục chỉnh sửa video (ffmpeg): hằng số cấp HỆ THỐNG, hơn sáu domain cùng dùng. Quy ước: hằng số chỉ một service dùng thì để
# trong module của service đó; hằng số nhiều domain cùng dùng (môi trường, đường dẫn, công cụ ngoài) mới đặt ở đây.
# Chỉnh sửa/lồng tiếng/nhận dạng giọng nói chỉ chạy trên máy cá nhân đã cài ffmpeg; đặt EDITOR=0 để tắt, EDIT_DIR để đổi thư mục.
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
CO_BIEN_TAP = bool(FFMPEG and FFPROBE) and os.environ.get("EDITOR", "1") == "1"
THU_MUC_BIEN_TAP = Path(os.environ.get("EDIT_DIR") or THU_MUC_DU_LIEU / "edit")


def so_nguyen_moi_truong(ten: str) -> int:
    """Số nguyên không âm từ biến môi trường; bỏ trống hoặc sai thì 0. Service đọc cấu hình số của riêng mình bằng hàm này."""
    try:
        return max(0, int(os.environ.get(ten) or 0))
    except ValueError:
        return 0


# Chuỗi định danh trình duyệt gửi kèm khi tải từ CDN / gọi API Bilibili (5 domain dùng)
CHUOI_DAI_DIEN_BILIBILI = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
