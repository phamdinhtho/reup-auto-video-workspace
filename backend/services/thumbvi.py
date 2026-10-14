"""Ảnh bìa tiếng Việt của một mục trong Kho: dùng chung cho nút ở trang Kho, quy trình theo lịch và gửi sang Studio.

Phần xử lý ảnh nằm ở thumbtext.py; ở đây nối với Kho (ảnh gốc, chỉ mục) và bộ dịch.
"""

from backend.services import geminiweb
from backend.services import library as lib
from backend.services import thumbtext
from backend.services.translate import translate_texts

STUDIO_COVER_MAX = 2 * 1048576   # giới hạn ảnh bìa YouTube (Studio cũng chặn quá mức này)


class ThumbViError(Exception):
    """Lỗi có mã HTTP gợi ý (404 không có ảnh, 422 không có chữ để thay, 502 dịch lỗi, 503 chưa cài OCR)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def localize_item(item_id: str) -> dict:
    """Thay chữ Trung lớn trên ảnh bìa của mục bằng tiếng Việt; ảnh mới `.vi.jpg` nằm cạnh ảnh gốc, không ghi đè.
    Công tắc Gemini (services/geminiweb.py) bật thì Gemini web tự tạo ảnh, lỗi thì báo lỗi chứ KHÔNG tự đổi sang OCR
    (người dùng chọn như vậy); tắt thì OCR tại máy + Pillow. Trả {phrases, skipped, has_thumb_vi, engine}."""
    item = lib.get_item(item_id)
    src = lib._thumb_path(item) if item else None
    if src is None:
        raise ThumbViError(404, "Mục này không có ảnh bìa")
    dst = src.with_name(src.stem + ".vi.jpg")
    if geminiweb.enabled():
        try:
            geminiweb.generate_cover(src, dst)
        except geminiweb.GeminiWebError as e:
            raise ThumbViError(502, str(e))
        lib.set_thumb_vi(item_id, dst.relative_to(lib.LIBRARY_DIR).as_posix())
        return {"phrases": [], "skipped": 0, "has_thumb_vi": True, "engine": "gemini"}
    ok, why = thumbtext.available()
    if not ok:
        raise ThumbViError(503, why)
    try:
        result = thumbtext.localize(src, dst, lambda texts: translate_texts(texts, "vi"))
    except ValueError as e:      # ảnh không có chữ để thay / không đọc được ảnh
        raise ThumbViError(422, str(e))
    except RuntimeError as e:    # dịch lỗi
        raise ThumbViError(502, str(e))
    lib.set_thumb_vi(item_id, dst.relative_to(lib.LIBRARY_DIR).as_posix())
    return {**result, "has_thumb_vi": True, "engine": "ocr"}


def cover_for_studio(item: dict, origin: dict | None = None):
    """Ảnh bìa tiếng Việt để gửi kèm sang Studio: của chính mục (thành phẩm) trước, rồi của video nguồn.
    None nếu chưa có hoặc vượt giới hạn dung lượng."""
    for cand in (item, origin):
        p = lib._thumb_vi_path(cand) if cand else None
        if p is not None and p.stat().st_size <= STUDIO_COVER_MAX:
            return p
    return None
