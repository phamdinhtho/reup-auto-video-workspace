"""Vẽ phụ đề (subtitle) tiếng Việt lên ảnh minh hoạ của bài kiểu ngắn hài hước.

AI tạo ảnh (Gemini, Meta AI) hay vẽ sai dấu tiếng Việt hoặc ra chữ vô nghĩa, nên AI chỉ vẽ nhân vật và cảnh, KHÔNG có chữ (chừa trống ~25% phía dưới), còn phụ đề do AutoReup tự vẽ
bằng font đủ dấu (`dot_phu_de.font_path_cho_chu` tự thay font nếu thiếu ký tự, không bao giờ ra ô vuông). Kiểu phụ đề phim: chữ trắng đậm viền đen, căn giữa sát đáy ảnh,
tự chia tối đa `SO_DONG_TOI_DA` dòng và thu nhỏ cho vừa. Ảnh gốc (chưa có phụ đề) được giữ cạnh ảnh kết quả (`<số>_goc.jpg`) để sửa phụ đề rồi vẽ lại không tốn lượt AI.
"""

from pathlib import Path

from backend.services.phu_de import dot_phu_de

SO_DONG_TOI_DA = 3
CHU_TOI_DA = 140                 # phụ đề dài hơn thì không còn là câu chốt (và không vừa ảnh)
NGANG = 0.90                     # phần bề ngang ảnh dành cho chữ
CO_LON_NHAT, CO_NHO_NHAT = 0.085, 0.040      # cỡ chữ theo chiều cao ảnh
LE_DUOI = 0.05                   # khoảng cách từ mép dưới ảnh tới dòng cuối


class LoiPhuDe(RuntimeError):
    """Không vẽ được phụ đề; thông báo tiếng Việt cho người dùng."""


def ten_anh_goc(tep: str) -> str:
    """Tên file ảnh gốc (chưa có phụ đề) ứng với file kết quả `tep` (ví dụ "<mã bài>/3.jpg" -> "<mã bài>/3_goc.jpg")."""
    p = Path(tep)
    return (p.parent / f"{p.stem}_goc{p.suffix}").as_posix()


def _chia_dong(draw, font, chu: str, rong: float) -> list:
    dong, hien = [], ""
    for tu in chu.split():
        thu = f"{hien} {tu}".strip()
        if hien and draw.textlength(thu, font=font) > rong:
            dong.append(hien)
            hien = tu
        else:
            hien = thu
    if hien:
        dong.append(hien)
    return dong


def ve(src: Path, dst: Path, chu: str) -> dict:
    """Vẽ `chu` lên ảnh `src`, lưu JPEG ra `dst`. Trả {co, so_dong, font}. Lỗi (trống, quá dài, không có font, ảnh hỏng) là LoiPhuDe."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise LoiPhuDe("Chưa cài Pillow nên chưa vẽ được phụ đề.") from None
    chu = " ".join(str(chu or "").split())
    if not chu:
        raise LoiPhuDe("Phụ đề đang trống: hãy nhập câu phụ đề cho bài.")
    if len(chu) > CHU_TOI_DA:
        raise LoiPhuDe(f"Phụ đề quá dài ({len(chu)} ký tự, tối đa {CHU_TOI_DA}): hãy rút gọn thành một câu chốt.")
    duong_dan, gia_dam = dot_phu_de.font_path_cho_chu("Arial", True, chu)
    if not duong_dan:
        raise LoiPhuDe("Không tìm thấy font để vẽ phụ đề (cần Arial hoặc DejaVu).")
    try:
        with Image.open(src) as g:
            anh = g.convert("RGB")
    except Exception:
        raise LoiPhuDe("Không đọc được ảnh gốc để vẽ phụ đề (file hỏng hoặc đã bị xoá).") from None
    w, h = anh.size
    draw = ImageDraw.Draw(anh)
    rong = w * NGANG
    nho_nhat = max(8, int(h * CO_NHO_NHAT))
    ket_qua = None
    # ưu tiên HAI dòng với chữ không nhỏ hơn 5,5% chiều cao ảnh (gọn, dễ đọc); không vừa thì cho tới SO_DONG_TOI_DA dòng và thu nhỏ dần
    for so_dong, co_nho in ((2, max(nho_nhat, int(h * 0.055))), (SO_DONG_TOI_DA, nho_nhat)):
        co = max(co_nho, int(h * CO_LON_NHAT))
        while ket_qua is None:
            font = ImageFont.truetype(duong_dan, co)
            dong = _chia_dong(draw, font, chu, rong)
            if len(dong) <= so_dong and all(draw.textlength(d, font=font) <= rong for d in dong):
                ket_qua = (font, dong, co)
                break
            if co <= co_nho:
                break
            co = max(co_nho, int(co * 0.92))
        if ket_qua:
            break
    if ket_qua is None:
        raise LoiPhuDe("Phụ đề quá dài so với ảnh: hãy rút gọn.")
    font, dong, co = ket_qua
    vien = max(2, co // 9) + (1 if gia_dam else 0)
    cao_dong = int(co * 1.2)
    y = int(h * (1 - LE_DUOI)) - cao_dong * len(dong)
    for i, d in enumerate(dong):
        x = (w - draw.textlength(d, font=font)) / 2
        draw.text((x, y + i * cao_dong), d, font=font, fill=(255, 255, 255), stroke_width=vien, stroke_fill=(0, 0, 0))
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    anh.save(dst, "JPEG", quality=92)
    return {"co": co, "so_dong": len(dong), "font": Path(duong_dan).name}
