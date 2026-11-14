"""Ảnh NỀN MẪU của khung demo "Chỉnh sửa tự động", lưu theo từng quy trình (`data/quy_trinh_nen/<mã quy trình>.jpg`).

Người dùng chụp một khung hình thật của video (ví dụ khung có chữ cần che, đúng cỡ video) rồi tải lên để canh vùng che, khung cắt, logo, watermark cho chính xác.
Ảnh chỉ để XEM khi canh: không đi vào chữ ký công đoạn hay lệnh dựng video, nên đổi ảnh không làm video đã xử lý thành "cần làm lại".
Mã quy trình phải đúng dạng và đang tồn tại (đường dẫn file luôn do server dựng từ mã đã kiểm), ảnh được kiểm là ảnh thật bằng Pillow rồi đổi sang JPEG, thu nhỏ cạnh dài.
"""

from io import BytesIO
from pathlib import Path
import re

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU


THU_MUC = THU_MUC_DU_LIEU / "quy_trinh_nen"
TOI_DA_BYTE = 8 * 1024 * 1024
CANH_TOI_DA = 1600                                   # đủ nét để canh chữ nhỏ mà tệp không nặng
_MA = re.compile(r"^[0-9a-f]{12}$")


def _tep(ma: str) -> Path:
    if not _MA.fullmatch(ma or ""):
        raise HTTPException(404, "Không tìm thấy quy trình")
    return THU_MUC / f"{ma}.jpg"


def _kiem_tra_quy_trinh(ma: str) -> None:
    from backend.tu_dong_hoa.services import quy_trinh                 # nhập muộn: quy_trinh.delete cũng gọi sang đây
    quy_trinh._find(quy_trinh._load(), ma)


def duong_dan(ma: str) -> Path | None:
    """Đường dẫn ảnh nền mẫu của quy trình, None khi chưa có."""
    _kiem_tra_quy_trinh(ma)
    f = _tep(ma)
    return f if f.is_file() else None


def thong_tin(ma: str) -> dict:
    """{co, v (dùng để chống bộ nhớ đệm), rong, cao}."""
    f = duong_dan(ma)
    if f is None:
        return {"co": False}
    try:
        from PIL import Image
        with Image.open(f) as im:
            rong, cao = im.size
    except Exception:
        return {"co": False}
    return {"co": True, "v": f.stat().st_mtime_ns, "rong": rong, "cao": cao}


def luu(ma: str, du_lieu: bytes) -> dict:
    """Đặt ảnh nền mẫu: kiểm là ảnh thật, PNG trong suốt thì đặt lên nền trắng, đổi JPEG, thu nhỏ cạnh dài còn `CANH_TOI_DA`."""
    _kiem_tra_quy_trinh(ma)
    f = _tep(ma)
    if not du_lieu:
        raise HTTPException(400, "Tệp rỗng.")
    if len(du_lieu) > TOI_DA_BYTE:
        raise HTTPException(413, "Ảnh quá lớn (tối đa 8 MB).")
    from PIL import Image, ImageOps
    try:
        with Image.open(BytesIO(du_lieu)) as im:
            im.load()
            im = ImageOps.exif_transpose(im).convert("RGBA")          # ảnh chụp bằng điện thoại có thể mang cờ xoay
            nen = Image.new("RGB", im.size, (255, 255, 255))
            nen.paste(im, mask=im.getchannel("A"))
            nen.thumbnail((CANH_TOI_DA, CANH_TOI_DA))
            THU_MUC.mkdir(parents=True, exist_ok=True)
            tam = f.with_suffix(".tmp")
            nen.save(tam, "JPEG", quality=90)
            tam.replace(f)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Tệp không phải ảnh hợp lệ (dùng JPG, PNG hoặc WEBP).") from None
    return thong_tin(ma)


def xoa(ma: str) -> dict:
    _kiem_tra_quy_trinh(ma)
    _tep(ma).unlink(missing_ok=True)
    return {"co": False}


def don_khi_xoa_quy_trinh(ma: str) -> None:
    """Gọi khi quy trình bị xoá: bỏ luôn ảnh nền mẫu (không phát lỗi nếu không có)."""
    try:
        _tep(ma).unlink(missing_ok=True)
    except Exception:
        pass
