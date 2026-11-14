"""Ảnh bìa tiếng Việt của một mục trong Kho: dùng chung cho nút ở trang Kho, quy trình theo lịch và gửi sang Studio.

Phần xử lý ảnh nằm ở chu_anh_bia.py; ở đây nối với Kho (ảnh gốc, chỉ mục) và bộ dịch.
"""

from backend.ai.services import gemini_web, lam_moi_thumbnail
from backend.kho_video.services import kho
from backend.ai.services import chu_anh_bia
from backend.ai.services.dich import translate_texts

GIOI_HAN_ANH_BIA_STUDIO = 2 * 1048576   # giới hạn ảnh bìa YouTube (Studio cũng chặn quá mức này)


class LoiAnhBiaViet(Exception):
    """Lỗi có mã HTTP gợi ý (404 không có ảnh, 422 không có chữ để thay, 502 dịch lỗi, 503 chưa cài OCR)."""

    def __init__(self, ma_trang: int, thong_bao: str):
        super().__init__(thong_bao)
        self.status = ma_trang


def _duong_dan_anh(ma_muc: str):
    """(ảnh bìa gốc, nơi lưu bản tiếng Việt `.vi.jpg` cạnh nó) của một mục Kho."""
    muc = kho.get_item(ma_muc)
    anh_nguon = kho._thumb_path(muc) if muc else None
    if anh_nguon is None:
        raise LoiAnhBiaViet(404, "Mục này không có ảnh bìa")
    return anh_nguon, anh_nguon.with_name(anh_nguon.stem + ".vi.jpg")


def dang_cho_ket_qua(ma_muc: str) -> bool:
    """Gemini còn một lượt tạo ảnh của mục này chưa lấy được ảnh (nút Kiểm tra kết quả dùng được)."""
    return gemini_web.has_pending(ma_muc)


def kiem_tra_ket_qua(ma_muc: str) -> dict:
    """Lấy ảnh Gemini đã tạo mà lượt trước chưa lấy được (treo, hết giờ chờ, mới trả "Creating your image"). Có ảnh thì lưu
    như `viet_hoa_muc`; chưa có thì trả {found: False, note} để người dùng kiểm tra lại sau."""
    anh_dich = _duong_dan_anh(ma_muc)[1]
    try:
        ket_qua = gemini_web.check_result(ma_muc, anh_dich)
    except gemini_web.GeminiWebError as loi:
        raise LoiAnhBiaViet(502, str(loi))
    if not ket_qua["found"]:
        return {"found": False, "note": ket_qua["note"], "engine": "gemini"}
    kho.set_thumb_vi(ma_muc, anh_dich.relative_to(kho.LIBRARY_DIR).as_posix())
    return {"found": True, "phrases": [], "skipped": 0, "has_thumb_vi": True, "engine": "gemini"}


def viet_hoa_muc(ma_muc: str, tieu_de: str | None = None) -> dict:
    """Thay chữ Trung lớn trên ảnh bìa của mục bằng tiếng Việt; ảnh mới `.vi.jpg` nằm cạnh ảnh gốc, không ghi đè.
    Công tắc Gemini (ai/services/gemini_web.py) bật thì Gemini web tự tạo ảnh, lỗi thì báo lỗi chứ KHÔNG tự đổi sang OCR
    (người dùng chọn như vậy); tắt thì OCR tại máy + Pillow. Lời nhờ Gemini là bước LÀM MỚI THUMBNAIL dùng chung (`lam_moi_thumbnail`, chế độ Việt hoá):
    chữ Trung thành chữ Việt VÀ ảnh làm mới cho khác ảnh gốc, bỏ logo, tên kênh. Quy tắc này luôn áp dụng (người dùng chốt 04/11/2026: không cần công tắc), cùng đường
    `lam_moi_thumbnail.lam_moi` với Quy trình 3. Trả {phrases, skipped, has_thumb_vi, engine} và, khi Gemini làm: `khac` (độ khác ảnh gốc, hoặc None nếu không đo được),
    `con_giong` (ảnh mới còn giống ảnh gốc). `tieu_de` (tên tiếng Việt MỚI của video, chỉ khi đã được viết lại) thì chữ duy nhất trên ảnh là tiêu đề đó; chỉ áp dụng cho đường AI, đường OCR dự phòng không dùng."""
    anh_nguon, anh_dich = _duong_dan_anh(ma_muc)
    if lam_moi_thumbnail.san_sang():                         # Gemini (chính) hoặc Meta AI (phụ): có AI thì LUÔN do AI làm; chỉ khi không có AI nào mới còn OCR tại máy
        try:
            kq = lam_moi_thumbnail.lam_moi(anh_nguon, anh_dich, key=ma_muc, **({"tieu_de": tieu_de} if tieu_de else {}))
        except gemini_web.GeminiWebError as loi:
            raise LoiAnhBiaViet(502, str(loi))
        kho.set_thumb_vi(ma_muc, anh_dich.relative_to(kho.LIBRARY_DIR).as_posix())
        return {"phrases": [], "skipped": 0, "has_thumb_vi": True, "engine": kq["nguon"], "khac": kq["khac"], "con_giong": kq["con_giong"], "ly_do_doi": kq["ly_do_doi"]}
    co_san, ly_do = chu_anh_bia.san_sang()
    if not co_san:
        raise LoiAnhBiaViet(503, ly_do)
    try:
        ket_qua = chu_anh_bia.viet_hoa(anh_nguon, anh_dich, lambda van_ban: translate_texts(van_ban, "vi"))
    except ValueError as loi:      # ảnh không có chữ để thay / không đọc được ảnh
        raise LoiAnhBiaViet(422, str(loi))
    except RuntimeError as loi:    # dịch lỗi
        raise LoiAnhBiaViet(502, str(loi))
    kho.set_thumb_vi(ma_muc, anh_dich.relative_to(kho.LIBRARY_DIR).as_posix())
    return {**ket_qua, "has_thumb_vi": True, "engine": "ocr"}


def anh_bia_cho_studio(muc: dict, muc_goc: dict | None = None):
    """Ảnh bìa tiếng Việt để gửi kèm sang Studio: của chính mục (thành phẩm) trước, rồi của video nguồn.
    None nếu chưa có hoặc vượt giới hạn dung lượng."""
    for ung_cu in (muc, muc_goc):
        duong_dan = kho._thumb_vi_path(ung_cu) if ung_cu else None
        if duong_dan is not None and duong_dan.stat().st_size <= GIOI_HAN_ANH_BIA_STUDIO:
            return duong_dan
    return None
