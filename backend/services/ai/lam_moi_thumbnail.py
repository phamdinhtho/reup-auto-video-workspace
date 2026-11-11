"""Bước LÀM MỚI THUMBNAIL bằng AI, dùng chung cho mọi quy trình có ảnh bìa (reup nguyên bản, lồng tiếng Việt hoá, nút ở Kho).

Hai phần, luôn đi cùng nhau:
1. `lay_anh_bia_goc`: lấy ảnh bìa GỐC của video gốc (ảnh Kho đã tải kèm lúc lưu video) làm nền để làm mới.
2. `soan_prompt` + `lam_moi`: MỘT prompt chuẩn duy nhất cho MỌI thumbnail (người dùng chốt 04/11/2026: "chỉ cần tạo 1 prompt chuẩn sử dụng cho toàn bộ thumbnail"):
   làm ảnh trông KHÁC ảnh gốc (đổi nhân vật, trang phục, tư thế, bối cảnh, khung cắt, góc nhìn, màu sắc, ánh sáng, kiểu poster phim) nhưng giữ nguyên chủ đề, thể loại và tinh thần câu chuyện,
   xử lý chữ trên ảnh (có tiêu đề mới thì chữ duy nhất là tiêu đề đó, vẽ lớn, đậm, viền đen, 3D; không thì viết lại chữ có sẵn thành tiếng Việt với câu chữ khác bản gốc,
   ảnh không có chữ thì không thêm chữ), và bỏ logo, tên kênh, watermark. Không còn bước máy in tên lên ảnh: mọi thứ do AI làm.

AI chính là Gemini; hết hạn mức, chưa bật hoặc lỗi thì chuyển sang Meta AI (phụ) nếu đã đăng nhập. Chỉ có LỜI NHỜ, việc chọn ảnh nền và việc chọn AI nằm ở đây; tạo ảnh vẫn do
`gemini_web.generate_cover` / `meta_web.generate_cover` (cửa sổ trình duyệt, khoá).
"""

import os
from pathlib import Path

from backend.services.ai import gemini_web, meta_web
from backend.services.ai.dich import quy_tac_tien_te
from backend.services.kho_video import chuoi_phan, kho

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
# Chế độ CÓ TIÊU ĐỀ MỚI (người dùng chốt 04/11/2026 sau khi so với prompt của họ: tiêu đề mới đi thẳng vào thumbnail, chữ tiêu đề lớn, đậm, viền đen, 3D, đổ bóng, tự chia dòng,
# nhấn từ khoá). Mọi chữ cũ trên ảnh bị bỏ hết, không dùng lại câu chữ cũ. Chữ vẫn do AI vẽ (máy không in), nên tiêu đề phải ngắn (`dich.compose_meta` nhắm 40 đến 70 ký tự).
TIEU_DE_TOI_DA = 120               # ký tự; dài hơn thì cắt ở ranh giới từ (AI vẽ chữ dài rất dễ sai dấu)
_CHU_TIEU_DE = (
    "JOB 1, THE TEXT: the thumbnail must show exactly this Vietnamese title and NOTHING else. Copy it character by character, keeping every diacritic exactly as written, "
    "with no spelling change and no missing or extra word: \"{tieu_de}\". Delete ALL the original text, captions and signs from the picture and never reuse any wording of them. "
    "Split the title into 2 to 4 well-balanced lines by yourself and make the strongest keywords bigger or in a contrasting color. Draw it as HUGE, bold lettering with a thick black outline, "
    "a 3D extruded look, a drop shadow and eye-catching colors, placed so that it forms a harmonious composition with the characters and is the first thing the eye sees, and so that it is "
    "clearly readable on a phone screen. Do not add any other text, logo or watermark. "
)
# Tiêu đề của video thuộc series ("<tên series> - Phần N", xem services/kho_video/chuoi_phan.py): số phần KHÔNG nằm lẫn trong dòng chữ tiêu đề mà là một NHÃN riêng, chữ in hoa "PHẦN N", cùng kiểu và
# cùng vị trí (góc trên bên trái) ở mọi phần của series để các thumbnail trong một danh sách phát nhìn ra ngay là một bộ. Vẫn do AI vẽ (máy không in chữ lên ảnh, quyết định 04/11/2026), nên nhãn ngắn và
# dặn rõ phải giữ đúng dấu của chữ "PHẦN".
_CHU_TIEU_DE_PHAN = (
    "JOB 1, THE TEXT: the thumbnail must show exactly TWO pieces of text and NOTHING else. "
    "(1) The title. Copy it character by character, keeping every diacritic exactly as written, with no spelling change and no missing or extra word: \"{tieu_de}\". "
    "Split the title into 2 to 4 well-balanced lines by yourself and make the strongest keywords bigger or in a contrasting color. Draw it as HUGE, bold lettering with a thick black outline, "
    "a 3D extruded look, a drop shadow and eye-catching colors, placed so that it forms a harmonious composition with the characters and is the first thing the eye sees, and so that it is "
    "clearly readable on a phone screen. "
    "(2) A separate PART BADGE that reads exactly \"PHẦN {so}\" in capital letters (keep the diacritics of PHẦN exactly, and write the number {so} exactly): draw it as a bold label or ribbon with a thick outline "
    "and a solid contrasting background color in the TOP-LEFT corner, clearly smaller than the title but easy to read on a phone, as if it were the same badge used on every other part of the same series. "
    "Do not put the part number anywhere else and do not merge the badge into the title lines. "
    "Delete ALL the original text, captions and signs from the picture and never reuse any wording of them. Do not add any other text, logo or watermark. "
)
_TIEP = "JOB 2, THE PICTURE: "
# Người dùng chốt 04/11/2026: "đổi nhân vật, trang phục, bối cảnh nên làm vậy cho khác ảnh gốc". Nên AI được vẽ lại cả nhân vật, trang phục, tư thế, biểu cảm, bối cảnh, góc máy; chỉ giữ
# chủ đề, thể loại, bối cảnh chung và tinh thần câu chuyện để ảnh vẫn nói về cùng một nội dung. (Hệ quả đã biết: AI vẽ lại cả mặt người thật nên cần xem ảnh trước khi đăng công khai.)
_LAM_MOI = (
    "Redesign THIS picture into a brand-new, professional cinematic movie-poster style thumbnail of the same story: keep the same topic, genre, general setting and spirit, so it is obviously "
    "about the same content, but make it look clearly different from the original so the two are not mistaken for the same file. "
    "Do this by changing at least three of: the design of the characters (their look, hairstyle, outfit and accessories), their pose and facial expression, the background and the location details, "
    "the framing (zoom in or out noticeably and move the subjects to other positions in the frame), the camera angle (higher, lower or from the side), the color grading and lighting. "
    "A result that keeps the same character design, the same pose, the same framing and the same colors as the original is WRONG: the change must be obvious at a glance. "
    "Make the characters sharp, expressive and full of presence, with dramatic cinematic lighting, vivid colors and depth of field. "
    "Do NOT replace the picture with an unrelated scene or another story. Keep the exact aspect ratio. "
)
# Bỏ dấu vết nguồn: logo, tên kênh...
_LAM_SACH = (
    "REMOVE every logo, watermark, channel name, username, platform name or icon (for example a video-site logo, play button, duration badge or "
    "mascot), filling those areas naturally with the surrounding background so no trace is left. "
)
_CUOI = "Reply with only the edited image."

# Kiểu GHÉP NHÂN VẬT (`kieu="ghep"`, 11/11/2026, người dùng chọn cách C): ảnh đính kèm KHÔNG phải ảnh bìa gốc mà là ảnh ghép thô do máy làm (`dung_video/tach_nhan_vat.py`): 2 đến 3 nhân vật
# cắt từ chính video, dán cạnh nhau trên nền mờ. Khác kiểu thường ở chỗ AI KHÔNG được vẽ lại nhân vật (lời nhờ thường bắt đổi nhân vật, trang phục, tư thế); chỉ làm đẹp: sửa mép cắt, hài hoà
# ánh sáng, dựng nền điện ảnh hợp truyện, vẽ chữ. Phần chữ và bỏ logo giữ nguyên như kiểu thường (khung hình của video thường có dấu mờ kênh gốc dính vào nhân vật).
_MO_DAU_GHEP = ("Edit the attached image. It is a rough composite for the thumbnail of a video: characters that were cut out of the video are pasted side by side over a blurred background. "
                "Do TWO jobs of EQUAL importance in ONE edited image: job 1 is the TEXT, job 2 is the PICTURE. ")
_LAM_MOI_GHEP = (
    "Turn this rough composite into ONE polished, professional cinematic movie-poster style thumbnail. "
    "KEEP every character exactly as they are: the same faces, hairstyles, outfits and accessories, the same left-to-right order and about the same sizes. "
    "Do NOT redraw, replace, add or remove any character and do NOT give anyone a different face or a different outfit. "
    "Do NOT add any extra person. "
    "Clean up the rough cut-out edges so nothing looks pasted: smooth the outlines, remove halos and leftovers of the old background around the characters, keep a clean thin light rim around them, "
    "and blend them into the scene with matching lighting, shadows, color grading and contrast across all characters. "
    "Rebuild the blurred background into a dramatic, well-lit, detailed backdrop that fits the story and the setting shown (extend what the background suggests; do not switch to an unrelated scene), "
    "with depth of field, a subtle glow or vignette and vivid colors. Make the characters sharp, expressive and full of presence. Keep the exact aspect ratio. "
)


def chuan_hoa_tieu_de(tieu_de: str | None) -> str:
    """Tiêu đề sạch để đưa vào lời nhờ: một dòng, bỏ dấu nháy kép (khỏi vỡ chuỗi trích trong lời nhờ), cắt ở ranh giới từ nếu quá `TIEU_DE_TOI_DA`. Rỗng nếu không có chữ."""
    t = " ".join(str(tieu_de or "").replace('"', "'").split())
    if len(t) > TIEU_DE_TOI_DA:
        cat = t[:TIEU_DE_TOI_DA]
        dau_cach = cat.rfind(" ")
        t = (cat[:dau_cach] if dau_cach >= TIEU_DE_TOI_DA * 0.6 else cat).rstrip(" ,;:-")
    return t


def soan_prompt(tieu_de: str | None = None, kieu: str | None = None) -> str:
    """MỘT lời nhờ chuẩn cho mọi thumbnail, hai việc ngang nhau: chữ trên ảnh và ảnh khác ảnh gốc (cho đổi cả nhân vật, trang phục, bối cảnh).
    Không có `tieu_de`: AI viết lại mọi chữ trên ảnh thành tiếng Việt với câu chữ khác bản gốc (ảnh không chữ thì không thêm chữ), kèm quy tắc đổi tệ sang đồng của dự án
    (`dich.quy_tac_tien_te`: biển giá "3元" thành "11k", không "3 tệ"). Có `tieu_de` (tên tiếng Việt MỚI của video): bỏ hết chữ cũ, chữ duy nhất trên ảnh là tiêu đề đó,
    vẽ lớn, đậm, viền đen, 3D, đổ bóng, AI tự chia dòng và nhấn từ khoá."""
    t = chuan_hoa_tieu_de(tieu_de)
    ten, so_phan = chuoi_phan.tach_phan(t) if t else (t, None)
    if so_phan is not None and ten != t:                  # tiêu đề có số phần ("... - Phần 2"): dòng tiêu đề chỉ còn tên chung, số phần thành nhãn riêng
        chu = _CHU_TIEU_DE_PHAN.format(tieu_de=chuan_hoa_tieu_de(ten), so=so_phan)
    else:                                                 # không có số phần, hoặc tiêu đề chỉ gồm "Tập 5" (bỏ số thì hết chữ): giữ cách cũ
        chu = _CHU_TIEU_DE.format(tieu_de=t) if t else _CHU + quy_tac_tien_te("vi")
    if kieu == "ghep":                                    # ảnh đính kèm là ảnh ghép nhân vật: giữ nhân vật, chỉ làm đẹp (xem _LAM_MOI_GHEP)
        return _MO_DAU_GHEP + chu + _TIEP + _LAM_MOI_GHEP + _LAM_SACH + _CUOI
    return _MO_DAU + chu + _TIEP + _LAM_MOI + _LAM_SACH + _CUOI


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


def lam_moi(anh_nen: Path, dst: Path, key: str | None = None, anh_goc: Path | None = None, tieu_de: str | None = None, kieu: str | None = None) -> dict:
    """Nhờ AI làm mới `anh_nen` rồi lưu ra `dst` (JPEG) bằng CÙNG MỘT lời nhờ (`soan_prompt`; `tieu_de` = tên tiếng Việt mới của video thì chữ duy nhất trên ảnh là tiêu đề đó). Thử Gemini trước; Gemini chưa bật, hết hạn mức hoặc lỗi thì chuyển sang
    Meta AI (phụ) nếu đã đăng nhập. `anh_goc`: ảnh bìa gốc để đo độ khác (mặc định chính `anh_nen`). `key` (mã mục Kho): lần sau còn lấy được ảnh Gemini bằng
    `gemini_web.check_result` khi lượt treo (Meta AI không có). Trả {"khac", "con_giong", "nguon": "gemini" | "meta", "ly_do_doi": vì sao không dùng Gemini
    (khi `nguon` = "meta" mà Gemini đã thử và lỗi), hoặc None}. Ném `gemini_web.GeminiWebError` khi không AI nào tạo được ảnh (người gọi quyết định; KHÔNG có đường làm tại máy)."""
    prompt = soan_prompt(tieu_de, kieu)                      # `kieu="ghep"`: `anh_nen` là ảnh ghép nhân vật, không được vẽ lại nhân vật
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
