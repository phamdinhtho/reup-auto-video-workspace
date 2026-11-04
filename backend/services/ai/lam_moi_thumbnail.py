"""Bước LÀM MỚI THUMBNAIL bằng AI, dùng chung cho mọi quy trình có ảnh bìa (reup nguyên bản, lồng tiếng Việt hoá, nút ở Kho).

Hai phần, luôn đi cùng nhau:
1. `lay_anh_bia_goc`: lấy ảnh bìa GỐC của video gốc (ảnh Kho đã tải kèm lúc lưu video) làm nền để làm mới.
2. `soan_prompt` + `lam_moi`: MỘT prompt chuẩn duy nhất cho MỌI thumbnail (người dùng chốt 04/11/2026: "chỉ cần tạo 1 prompt chuẩn sử dụng cho toàn bộ thumbnail"):
   làm ảnh trông KHÁC ảnh gốc (đổi khung cắt, góc nhìn, màu sắc, ánh sáng, hậu cảnh) nhưng giữ nguyên chủ đề, VIẾT LẠI chữ trên ảnh thành tiếng Việt với câu chữ khác bản gốc
   (chữ Trung thì dịch, chữ Việt thì diễn đạt lại), và bỏ logo, tên kênh, watermark. Ảnh không có chữ thì không thêm chữ. Không còn bước máy in tên lên ảnh: mọi thứ do AI làm.

AI chính là Gemini; hết hạn mức, chưa bật hoặc lỗi thì chuyển sang Meta AI (phụ) nếu đã đăng nhập. Chỉ có LỜI NHỜ, việc chọn ảnh nền và việc chọn AI nằm ở đây; tạo ảnh vẫn do
`gemini_web.generate_cover` / `meta_web.generate_cover` (cửa sổ trình duyệt, khoá).
"""

import os
from pathlib import Path

from backend.services.ai import gemini_web, meta_web
from backend.services.ai.dich import quy_tac_tien_te
from backend.services.kho_video import kho

# Meta AI là AI PHỤ (người dùng chốt 04/11/2026: "nếu hết hạn mức Gemini thì chuyển qua Meta AI"): chỉ dùng khi Gemini chưa bật, hết hạn mức hoặc lỗi, và chỉ khi đã đăng nhập Meta AI.
# Tắt hẳn bằng biến môi trường THUMBNAIL_META=0.
META_DU_PHONG = os.environ.get("THUMBNAIL_META", "1") != "0"
TEN_AI = {"gemini": "Gemini", "meta": "Meta AI"}
LY_DO_KHONG_CO_AI = ("Gemini chưa bật và Meta AI chưa đăng nhập (trang AI dịch): ảnh bìa mới luôn do AI tạo nên chưa tạo được ảnh. "
                     "Bật Gemini hoặc đăng nhập Meta AI làm dự phòng rồi chạy lại; không có đường làm ảnh tại máy.")
KHAC_TOI_THIEU = 0.08             # độ khác (0..1, cùng thang `anh_bia_moi.do_khac`) dưới mức này thì coi là "còn giống ảnh gốc" và báo cho người dùng

# THỨ TỰ CÂU RẤT QUAN TRỌNG (đã đo khi chạy thật 04/11/2026): việc xử lý CHỮ phải đứng TRƯỚC phần làm mới ảnh và nói rõ "không được xoá trống". Với lời nhờ "làm mới" đứng trước,
# Gemini xoá trắng biển chữ Trung thay vì dịch. Lời nhờ mở đầu bằng "Edit the attached image" và cấm tạo cảnh khác như các lời nhờ cũ của dự án. Số đo "khác ảnh gốc" vẫn báo
# ~25% cho ảnh SAI (cảnh không liên quan) nên không dùng số đo để phát hiện ảnh sai (lỗi ảnh sai đã gặp thật là do `gemini_web` lưu nhầm ảnh lượt cũ, đã sửa ở `_chot_so_luot`).
_MO_DAU = "Edit the attached image. It is the thumbnail of a video. Do TWO jobs of EQUAL importance in ONE edited image: job 1 is the TEXT, job 2 is the PICTURE. "
_CHU = (
    "JOB 1, THE TEXT: rewrite every piece of text and caption that appears on the picture into natural, catchy VIETNAMESE (keep numbers and product "
    "brand names). Keep the same meaning but do NOT copy the original wording: say it in a fresh, short, easy-to-read way, so the text also looks different from the original "
    "(foreign text is translated; text that is already Vietnamese is rephrased in different words). Draw the new text as bold, clearly readable lettering with an outline, "
    "in a similar place and size as the original text. Never leave a sign, board or caption empty and never just delete text. If the picture has no text at all, add no text. "
    "Do not add any other new text, logo or watermark. "
)
_TIEP = "JOB 2, THE PICTURE: "
_LAM_MOI = (
    "Re-shoot THIS SAME picture as if it were a different photo of the same scene: keep the same main subject, characters, objects "
    "and scene, so it is obviously the same topic, but make it look clearly different from the original so the two are not mistaken for the same file. "
    "Do this by changing at least three of: the framing (zoom in or out noticeably and move the subject to another position in the frame), the camera angle (higher, lower or from the side), "
    "the color grading and lighting (for example another time of day, warmer or cooler light), the way the background looks (restyle, blur or extend it), the overall atmosphere. "
    "A result that keeps the same framing, the same camera angle and the same colors as the original is WRONG: the change must be obvious at a glance. "
    "Do NOT replace the picture with a different scene and do NOT invent new main subjects. Keep the exact aspect ratio. Slightly boost contrast, color and sharpness. "
)
# Bỏ dấu vết nguồn: logo, tên kênh...
_LAM_SACH = (
    "REMOVE every logo, watermark, channel name, username, platform name or icon (for example a video-site logo, play button, duration badge or "
    "mascot), filling those areas naturally with the surrounding background so no trace is left. "
)
_CUOI = "Reply with only the edited image."


def soan_prompt() -> str:
    """MỘT lời nhờ chuẩn cho mọi thumbnail. Kèm quy tắc đổi tệ sang đồng của dự án (`dich.quy_tac_tien_te`, cùng quy tắc với lời thoại, tên và mô tả: biển giá "3元" thành "11k",
    không "3 tệ"); quy tắc chỉ có tác dụng khi trên ảnh có giá bằng tệ."""
    return _MO_DAU + _CHU + quy_tac_tien_te("vi") + _TIEP + _LAM_MOI + _LAM_SACH + _CUOI


def meta_san_sang() -> bool:
    """Có thể dùng Meta AI làm dự phòng: chưa tắt bằng THUMBNAIL_META=0 và đã đăng nhập Meta AI ở máy này (chỉ đọc cấu hình)."""
    return META_DU_PHONG and meta_web.da_dang_nhap()


def nguon_kha_dung() -> list:
    """Các AI có thể thử để làm mới thumbnail, theo thứ tự thử: Gemini (chính) rồi Meta AI (phụ)."""
    return [t for t, ok in ((("gemini", gemini_web.enabled()), ("meta", meta_san_sang()))) if ok]


def san_sang() -> bool:
    """Có ít nhất một AI dùng được để làm mới thumbnail."""
    return bool(nguon_kha_dung())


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


def lam_moi(anh_nen: Path, dst: Path, key: str | None = None, anh_goc: Path | None = None) -> dict:
    """Nhờ AI làm mới `anh_nen` rồi lưu ra `dst` (JPEG) bằng CÙNG MỘT lời nhờ (`soan_prompt`). Thử Gemini trước; Gemini chưa bật, hết hạn mức hoặc lỗi thì chuyển sang
    Meta AI (phụ) nếu đã đăng nhập. `anh_goc`: ảnh bìa gốc để đo độ khác (mặc định chính `anh_nen`). `key` (mã mục Kho): lần sau còn lấy được ảnh Gemini bằng
    `gemini_web.check_result` khi lượt treo (Meta AI không có). Trả {"khac", "con_giong", "nguon": "gemini" | "meta", "ly_do_doi": vì sao không dùng Gemini
    (khi `nguon` = "meta" mà Gemini đã thử và lỗi), hoặc None}. Ném `gemini_web.GeminiWebError` khi không AI nào tạo được ảnh (người gọi quyết định; KHÔNG có đường làm tại máy)."""
    prompt = soan_prompt()
    nguon, loi_gemini = None, None
    if gemini_web.enabled():
        try:
            gemini_web.generate_cover(Path(anh_nen), Path(dst), prompt=prompt, key=key)
            nguon = "gemini"
        except gemini_web.GeminiWebError as e:
            if not meta_san_sang():
                raise
            loi_gemini = str(e)
    if nguon is None:
        if not meta_san_sang():
            raise gemini_web.GeminiWebError(LY_DO_KHONG_CO_AI)
        try:
            meta_web.generate_cover(Path(anh_nen), Path(dst), prompt, key)
            nguon = "meta"
        except meta_web.MetaWebError as e:
            raise gemini_web.GeminiWebError((f"Gemini: {loi_gemini}. " if loi_gemini else "") + f"Meta AI: {e}") from None
    khac = do_khac_anh(Path(anh_goc or anh_nen), Path(dst))
    return {"khac": khac, "con_giong": khac is not None and khac < KHAC_TOI_THIEU, "nguon": nguon, "ly_do_doi": loi_gemini if nguon == "meta" else None}
