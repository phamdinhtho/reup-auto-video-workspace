"""Ảnh bìa tiếng Việt của một mục trong Kho: dùng chung cho quy trình theo lịch (công đoạn `cover`), nút Kiểm tra kết quả ở Kho và gửi sang Studio.

Ảnh LUÔN do AI làm (`lam_moi_thumbnail.lam_moi`: Gemini, dự phòng Meta AI, Claude kiểm nếu đã bật). Đường thay chữ Trung tại máy (OCR + Pillow, `chu_anh_bia.py`,
nút "Thay chữ Trung bằng tiếng Việt" và `POST /api/library/{id}/thumb/localize`) đã GỠ 09/12/2026, người dùng: "bỏ ... vì luôn luôn sử dụng AI". Đừng làm lại.
"""

from backend.ai.services import gemini_web, lam_moi_thumbnail
from backend.kho_video.services import kho

GIOI_HAN_ANH_BIA_STUDIO = 2 * 1048576   # giới hạn ảnh bìa YouTube (Studio cũng chặn quá mức này)


class LoiAnhBiaViet(Exception):
    """Lỗi có mã HTTP gợi ý (404 không có ảnh bìa, 502 AI lỗi / Claude kiểm thấy chưa đạt, 503 chưa có AI tạo ảnh nào)."""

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
    """Làm ảnh bìa tiếng Việt `.vi.jpg` cạnh ảnh bìa gốc của mục (không ghi đè ảnh gốc) bằng bước LÀM MỚI THUMBNAIL dùng chung (`lam_moi_thumbnail.lam_moi`): chữ trên ảnh
    thành chữ Việt VÀ ảnh làm mới cho khác ảnh gốc, bỏ logo, tên kênh (người dùng chốt 04/11/2026: không cần công tắc). `tieu_de` (tên tiếng Việt MỚI của video, chỉ khi
    đã được viết lại) thì chữ duy nhất trên ảnh là tiêu đề đó. Chưa có AI tạo ảnh nào: 503; AI lỗi hoặc Claude kiểm thấy chưa đạt cả sau khi vẽ lại: 502 (lỗi gốc ở
    `__cause__`). Trả {has_thumb_vi, engine: "gemini" | "meta", khac, con_giong, ly_do_doi, kiem, kiem_lan_dau}."""
    anh_nguon, anh_dich = _duong_dan_anh(ma_muc)
    if not lam_moi_thumbnail.san_sang():
        raise LoiAnhBiaViet(503, lam_moi_thumbnail.LY_DO_KHONG_CO_AI)
    try:
        kq = lam_moi_thumbnail.lam_moi(anh_nguon, anh_dich, key=ma_muc, **({"tieu_de": tieu_de} if tieu_de else {}))
    except gemini_web.GeminiWebError as loi:
        raise LoiAnhBiaViet(502, str(loi)) from loi
    kho.set_thumb_vi(ma_muc, anh_dich.relative_to(kho.LIBRARY_DIR).as_posix())
    return {"has_thumb_vi": True, "engine": kq["nguon"], "khac": kq["khac"], "con_giong": kq["con_giong"], "ly_do_doi": kq["ly_do_doi"],
            "kiem": kq.get("kiem"), "kiem_lan_dau": kq.get("kiem_lan_dau")}


def anh_bia_cho_studio(muc: dict, muc_goc: dict | None = None):
    """Ảnh bìa tiếng Việt để gửi kèm sang Studio: của chính mục (thành phẩm) trước, rồi của video nguồn.
    None nếu chưa có hoặc vượt giới hạn dung lượng."""
    for ung_cu in (muc, muc_goc):
        duong_dan = kho._thumb_vi_path(ung_cu) if ung_cu else None
        if duong_dan is not None and duong_dan.stat().st_size <= GIOI_HAN_ANH_BIA_STUDIO:
            return duong_dan
    return None
