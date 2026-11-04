"""Bước LÀM MỚI THUMBNAIL bằng Gemini, dùng chung cho mọi quy trình có ảnh bìa (reup nguyên bản, lồng tiếng Việt hoá, nút ở Kho).

Hai phần, luôn đi cùng nhau:
1. `lay_anh_bia_goc`: lấy ảnh bìa GỐC của video gốc (ảnh Kho đã tải kèm lúc lưu video) làm nền để làm mới.
2. `soan_prompt` + `lam_moi`: MỘT lời nhờ Gemini làm mới ảnh đó cho KHÁC ảnh gốc (đổi khung cắt, góc nhìn, màu sắc, ánh sáng, hậu cảnh) nhưng giữ
   nguyên chủ đề, đồng thời bỏ logo, chữ, tên kênh gốc. Mục đích là mỗi video đăng lại có thumbnail riêng, không phải bản sao của ảnh gốc.

Chỉ có LỜI NHỜ và việc chọn ảnh nền nằm ở đây; tạo ảnh vẫn do `gemini_web.generate_cover` (cửa sổ trình duyệt, khoá, treo/lấy lại kết quả). Tên video
KHÔNG đi qua Gemini: mô hình ảnh hay viết sai dấu tiếng Việt nên tên do máy in sau (xem `dung_video/anh_bia_moi.ve_tieu_de`), trừ chế độ Việt hoá
(`CHE_DO_VIET_HOA`) vốn để Gemini thay chữ Trung bằng chữ Việt ngay trên ảnh.
"""

from pathlib import Path

from backend.services.ai import gemini_web
from backend.services.ai.dich import quy_tac_tien_te
from backend.services.kho_video import kho

CHE_DO_XOA_CHU = "xoa_chu"        # ảnh ra KHÔNG có chữ (tên do máy in sau): quy trình reup nguyên bản và nút "Tạo ảnh bìa mới" ở Kho
CHE_DO_VIET_HOA = "viet_hoa"      # chữ Trung trên ảnh được thay bằng chữ Việt ngay trên ảnh: quy trình lồng tiếng và nút "Việt hoá ảnh bìa" ở Kho
KHAC_TOI_THIEU = 0.08             # độ khác (0..1, cùng thang `anh_bia_moi.do_khac`) dưới mức này thì coi là "còn giống ảnh gốc" và báo cho người dùng

# Phần chung của mọi chế độ: làm mới cho khác ảnh gốc. Đây là nội dung "làm mới" duy nhất: sửa ở đây thì mọi quy trình đổi theo.
# Lần chạy thật đầu tiên (04/11/2026) bản mở đầu "Refresh this video thumbnail ... CLEARLY DIFFERENT" làm Gemini bỏ qua ảnh đính kèm và vẽ một cảnh KHÁC HẲN
# (ảnh gốc là chú heo Pokémon ở quầy xiên nướng, ảnh mới là kênh đào Venice) dù ảnh đã được đính kèm; số đo "khác ảnh gốc" vẫn báo 25%, nên KHÔNG thể dựa vào số đo để
# phát hiện lỗi này. Các lời nhờ cũ của dự án đều mở đầu bằng "Edit this image": lời nhờ phải nói rõ đây là CHỈNH SỬA ảnh đính kèm, cấm tạo cảnh khác.
_MO_DAU = "Edit the attached image. It is the thumbnail of a video. "
_LAM_MOI = (
    "Create a refreshed version of THIS SAME picture: keep the same main subject, characters, objects "
    "and scene, so it is obviously the same topic, but make it look noticeably different from the original so the two are not mistaken for the same file. "
    "Do this by changing at least three of: the framing (tighter or wider crop, zoom, position of the subject), the camera angle, the color grading and lighting, "
    "the way the background looks (restyle, blur or extend it), the overall atmosphere. "
    "Do NOT replace the picture with a different scene and do NOT invent new main subjects. Keep the exact aspect ratio. Slightly boost contrast, color and sharpness. "
)
# Bỏ dấu vết nguồn: logo, chữ, tên kênh...
_LAM_SACH = (
    "REMOVE every logo, watermark, channel name, username, platform name or icon (for example a video-site logo, play button, duration badge or "
    "mascot), filling those areas naturally with the surrounding background so no trace is left. "
)
_XOA_CHU = (
    "Also REMOVE every piece of text and subtitle. Do not add any new text, logo or watermark. Keep the lower fifth of the image uncluttered. "
)
# Chế độ Việt hoá: việc DỊCH chữ Trung đứng ĐẦU và nói rõ không được xoá trống. Lần thử thật 04/11/2026 với lời nhờ "làm mới" đứng trước, Gemini xoá trắng biển chữ Trung
# (không dịch), làm hỏng mục đích của quy trình Việt hoá.
_VIET_HOA = (
    "Your MOST IMPORTANT task: translate every piece of Chinese text in the image into a natural, catchy Vietnamese version (keep numbers and product brand names) and "
    "draw that Vietnamese text in the same place, as bold, clearly readable lettering with an outline. Never leave a sign, board or caption empty and never just delete "
    "the Chinese text: it must be replaced by Vietnamese text. Do not add any other new text, logo or watermark. "
)
_VIET_HOA_TIEP = "Besides the text: "
_CUOI = "Reply with only the edited image."


def soan_prompt(che_do: str = CHE_DO_XOA_CHU) -> str:
    """Lời nhờ Gemini làm mới thumbnail. `che_do` = CHE_DO_XOA_CHU | CHE_DO_VIET_HOA; không nhận ra thì lấy XOA_CHU (an toàn hơn: không thêm chữ).
    Chế độ Việt hoá kèm quy tắc đổi tệ sang đồng của dự án (`dich.quy_tac_tien_te`, cùng quy tắc với lời thoại, tên và mô tả: biển giá "3元" thành "11k", không "3 tệ")."""
    if che_do == CHE_DO_VIET_HOA:
        return _MO_DAU + _VIET_HOA + quy_tac_tien_te("vi") + _VIET_HOA_TIEP + _LAM_MOI + _LAM_SACH + _CUOI
    return _MO_DAU + _LAM_MOI + _LAM_SACH + _XOA_CHU + _CUOI


def _huong(rong: int, cao: int) -> str:
    ti_le = rong / cao
    return "ngang" if ti_le > 1.1 else "doc" if ti_le < 0.9 else "vuong"


def lay_anh_bia_goc(nguon: dict | None, rong: int | None = None, cao: int | None = None) -> tuple:
    """Bước "lấy ảnh bìa gốc của video gốc": (đường dẫn ảnh, "") hoặc (None, lý do không dùng được). `nguon`: mục Kho của VIDEO GỐC.
    `rong`/`cao`: kích thước video sẽ đăng; ảnh bìa gốc khác hướng (ảnh ngang của video dọc, thường là ảnh có hai dải đen) thì không dùng làm nền để
    Gemini không làm ra ảnh sai khổ: khi đó người gọi làm mới từ khung hình của chính video."""
    if not nguon:
        return None, "không có video gốc"
    duong_dan = kho._thumb_path(nguon)
    if duong_dan is None:
        return None, "video gốc chưa có ảnh bìa trong Kho"
    if rong and cao:
        try:
            from PIL import Image
            with Image.open(duong_dan) as anh:
                w, h = anh.size
        except Exception:                                    # không đọc được kích thước (thiếu Pillow, ảnh hỏng): cứ dùng, Gemini tự báo nếu ảnh hỏng
            return duong_dan, ""
        a, b = _huong(w, h), _huong(rong, cao)
        if a != b and "vuong" not in (a, b):
            ten = {"ngang": "ngang", "doc": "dọc", "vuong": "vuông"}              # lý do hiện cho người dùng nên phải có dấu
            return None, f"ảnh bìa gốc {ten[a]} nhưng video {ten[b]}"
    return duong_dan, ""


def do_khac_anh(a: Path, b: Path) -> float | None:
    """Độ khác (0..1) giữa hai file ảnh, cùng thang `anh_bia_moi.do_khac`; None nếu không đo được (thiếu Pillow/numpy, ảnh hỏng)."""
    try:
        from PIL import Image
        from backend.services.dung_video import anh_bia_moi
        with Image.open(a) as x, Image.open(b) as y:
            return anh_bia_moi.do_khac(x.convert("RGB"), y.convert("RGB"))
    except Exception:
        return None


def lam_moi(anh_nen: Path, dst: Path, che_do: str = CHE_DO_XOA_CHU, key: str | None = None, anh_goc: Path | None = None) -> dict:
    """Nhờ Gemini làm mới `anh_nen` rồi lưu ra `dst` (JPEG). `anh_goc`: ảnh bìa gốc để đo độ khác (mặc định chính `anh_nen`). `key` (mã mục Kho): lần sau
    còn lấy được ảnh bằng `gemini_web.check_result` khi lượt này treo. Trả {"khac": độ khác hoặc None, "con_giong": ảnh mới còn giống gốc?, "che_do"}; ném
    `gemini_web.GeminiWebError` khi Gemini lỗi (người gọi quyết định dùng cách khác, không tự đổi ở đây)."""
    gemini_web.generate_cover(Path(anh_nen), Path(dst), prompt=soan_prompt(che_do), key=key)
    khac = do_khac_anh(Path(anh_goc or anh_nen), Path(dst))
    return {"khac": khac, "con_giong": khac is not None and khac < KHAC_TOI_THIEU, "che_do": che_do}
