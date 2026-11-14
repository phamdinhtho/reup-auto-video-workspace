"""Hằng số cấu hình dùng chung toàn hệ thống."""

import os
from pathlib import Path
import shutil

# Thư mục gốc của dự án
THU_MUC_GOC = Path(__file__).resolve().parent.parent.parent.parent

# Thư mục chứa mọi dữ liệu sinh ra khi chạy (kho video, tác vụ, mô hình, cấu hình...).
# Mặc định data/ trong dự án; đặt biến môi trường DATA_DIR (ví dụ D:\clipnest-data) để chuyển sang ổ khác.
THU_MUC_DU_LIEU = Path(os.environ.get("DATA_DIR") or THU_MUC_GOC / "data")

GIOI_HAN_CHIEU_CAO_TOI_DA = 1080

# Công cụ và thư mục chỉnh sửa video (ffmpeg): hằng số cấp HỆ THỐNG, hơn sáu domain cùng dùng. Quy ước: hằng số chỉ một service dùng thì để
# trong module của service đó; hằng số nhiều domain cùng dùng (môi trường, đường dẫn, công cụ ngoài) mới đặt ở đây.
# Chỉnh sửa/lồng tiếng/nhận dạng giọng nói chỉ chạy trên máy cá nhân đã cài ffmpeg; đặt EDITOR=0 để tắt, EDIT_DIR để đổi thư mục.
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
CO_BIEN_TAP = bool(FFMPEG and FFPROBE) and os.environ.get("EDITOR", "1") == "1"
THU_MUC_BIEN_TAP = Path(os.environ.get("EDIT_DIR") or THU_MUC_DU_LIEU / "edit")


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

# Video có luồng trực tiếp 1080: kiên nhẫn tải đúng luồng đó (có tải tiếp khi CDN cắt), snapwc (720p) chỉ là phương án cuối.
# Đặt LIBRARY_PREFER_1080=0 để quay về kiểu ưu tiên tốc độ: thử luồng trực tiếp KHO_CHO_TRUC_TIEP giây rồi chuyển sang snapwc.
KHO_UU_TIEN_1080 = os.environ.get("LIBRARY_PREFER_1080", "1") != "0"

# Giây tối đa dành cho lượt thử luồng trực tiếp chất lượng cao (1080)
KHO_CHO_TRUC_TIEP = max(20, _so_nguyen_moi_truong("LIBRARY_DIRECT_WAIT") or 75)

# Máy chủ CDN thử trước khi tải luồng Bilibili (cùng luồng, chỉ đổi tên máy chủ trong link; BBDown cũng làm vậy). Đã đo
# 19/10/2026 từ Việt Nam: estgcos/mirrorcos 4-6 MB/s bền (mirrorali đã bỏ 19/10/2026: có IP treo, người dùng thấy chậm); akamai bị cắt sau vài MB; mirror hải ngoại (*ov) 0,2-0,4 MB/s.
# Đặt BILIBILI_UPOS_HOSTS="a.bilivideo.com,b.bilivideo.com" để đổi danh sách, "0" để tắt (dùng nguyên link phân tích trả về).
_MAY_CHU_BILIBILI_MAC_DINH = "upos-sz-estgcos.bilivideo.com,upos-sz-mirrorcos.bilivideo.com"
_may_chu_env = os.environ.get("BILIBILI_UPOS_HOSTS")
KHO_BILIBILI_MAY_CHU = [] if _may_chu_env == "0" else [
    h.strip().lower() for h in (_may_chu_env or _MAY_CHU_BILIBILI_MAC_DINH).split(",") if h.strip().lower().endswith(".bilivideo.com")]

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
