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

from backend.ai.services import gemini_web, meta_web
from backend.ai.services.dich import quy_tac_tien_te
from backend.kho_video.services import chuoi_phan, kho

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
# Chế độ CÓ TIÊU ĐỀ MỚI (người dùng chốt 04/11/2026: tiêu đề mới đi thẳng vào thumbnail, chữ duy nhất trên ảnh). Mọi chữ cũ trên ảnh bị bỏ hết, không dùng lại câu chữ cũ. Chữ vẫn do AI vẽ
# (máy không in), nên tiêu đề phải ngắn (`dich.compose_meta` nhắm 40 đến 70 ký tự).
# KIỂU CHỮ học từ thumbnail của page khác mà người dùng khen (14/11/2026: "ảnh của page khác làm thực sự đẹp hơn, cần học hỏi"): 2 dòng chữ to, nghiêng nhẹ, viền đen dày, chữ vàng nhấn
# trắng trên dải đỏ nghiêng, xếp ở ĐÁY khung, không đè mặt người. Bản cũ ("2 đến 4 dòng, HUGE, 3D extruded, đổ bóng, đặt ở chỗ hài hoà") làm AI vẽ chữ 4 dòng ở giữa/trên, hiệu ứng 3D rẻ tiền
# và đè lên nền rối. Chữ 3D, phát sáng, nhiều màu đã bỏ có chủ đích; đừng thêm lại.
TIEU_DE_TOI_DA = 120               # ký tự; dài hơn thì cắt ở ranh giới từ (AI vẽ chữ dài rất dễ sai dấu)
DONG_THU_BA_TREN = 55              # tiêu đề dài hơn chừng này ký tự thì chia 3 dòng (tối đa 2 dòng ở các tiêu đề ngắn hơn; mỗi dòng nên ≤ ~26 ký tự để còn chữ to)
_KIEU_CHU = (
    "Make it look like the headline of a top-performing story-channel thumbnail: split the title into exactly {dong} balanced lines by yourself, breaking only between words at natural phrase boundaries, "
    "and stack them at the BOTTOM of the frame, taking at most the bottom {tren} of the image height. "
    "Use flat, clean lettering in a heavy, bold, slightly italic sans-serif with BIG letters (each line about 8% of the image height), a thick black outline and a soft shadow as the only effects, "
    "bright yellow as the main fill and white for the one to three strongest keywords, set on a solid slanted red banner strip behind the lines like a movie-trailer caption. "
    "Use only these two fill colors. "
    "The text must never cover a face or the story prop: the faces stay above the banner. Keep every letter inside a safe margin of 4% from all edges, "
    "and keep the bottom-right corner (about 18% of the width and 12% of the height) free of text because YouTube draws a duration badge there. "
    "It must stay clearly readable on a phone screen at thumbnail size. "
)
_CHU_TIEU_DE = (
    "JOB 1, THE TEXT: the thumbnail must show exactly this Vietnamese title and NOTHING else. Copy it character by character, keeping every diacritic exactly as written, "
    "with no spelling change and no missing or extra word: \"{tieu_de}\". Delete ALL the original text, captions and signs from the picture and never reuse any wording of them. "
    + _KIEU_CHU +
    "Do not add any other text, logo or watermark. "
)
# Tiêu đề của video thuộc series ("Phần N - <tên series>", xem kho_video/services/chuoi_phan.py): số phần KHÔNG nằm lẫn trong dòng chữ tiêu đề mà là một NHÃN riêng, chữ in hoa "PHẦN N", cùng kiểu và
# cùng vị trí (góc trên bên trái) ở mọi phần của series để các thumbnail trong một danh sách phát nhìn ra ngay là một bộ. Vẫn do AI vẽ (máy không in chữ lên ảnh, quyết định 04/11/2026), nên nhãn ngắn và
# dặn rõ phải giữ đúng dấu của chữ "PHẦN".
_CHU_TIEU_DE_PHAN = (
    "JOB 1, THE TEXT: the thumbnail must show exactly TWO pieces of text and NOTHING else. "
    "(1) The title. Copy it character by character, keeping every diacritic exactly as written, with no spelling change and no missing or extra word: \"{tieu_de}\". "
    + _KIEU_CHU +
    "(2) A separate PART BADGE that reads exactly \"PHẦN {so}\" in capital letters (keep the diacritics of PHẦN exactly, and write the number {so} exactly): draw it as a small, flat, "
    "rectangular label (straight, not rotated, not a ribbon) with a solid red background and bold white letters in the TOP-LEFT corner, inside the safe margin, about 14% of the image width, "
    "never covering a face, as if it were the same badge used on every other part of the same series. "
    "Do not put the part number anywhere else and do not merge the badge into the title lines. "
    "Delete ALL the original text, captions and signs from the picture and never reuse any wording of them. Do not add any other text, logo or watermark. "
)
_TIEP = "JOB 2, THE PICTURE: "
# Người dùng chốt 04/11/2026: "đổi nhân vật, trang phục, bối cảnh nên làm vậy cho khác ảnh gốc". Nên AI được vẽ lại cả nhân vật, trang phục, tư thế, biểu cảm, bối cảnh, góc máy; chỉ giữ
# chủ đề, thể loại, bối cảnh chung và tinh thần câu chuyện để ảnh vẫn nói về cùng một nội dung. (Hệ quả đã biết: AI vẽ lại cả mặt người thật nên cần xem ảnh trước khi đăng công khai.)
_LAM_MOI_DAU = (
    "Redesign THIS picture into a brand-new, professional cinematic movie-poster style thumbnail of the same story: keep the same topic, genre, general setting and spirit, so it is obviously "
    "about the same content, but make it look clearly different from the original so the two are not mistaken for the same file. "
    "Do this by changing at least three of: the design of the characters (their look, hairstyle, outfit and accessories), their pose and facial expression, the background and the location details, "
    "the framing (a much tighter close-up, with the subjects in other positions in the frame), the camera angle (higher, lower or from the side), the color grading and lighting. "
    "A result that keeps the same character design, the same pose, the same framing and the same colors as the original is WRONG: the change must be obvious at a glance. "
)
# BỐ CỤC học từ thumbnail đẹp của page khác (14/11/2026, người dùng gửi ảnh "Thợ Sửa Xe Cứu Nữ Tổng Tài Khỏi Âm Mưu Cắt Phanh" và nói "cần học hỏi"): MỘT khoảnh khắc kịch tính ở MỘT nơi, tối đa HAI
# nhân vật chính cận cảnh choán khung (mặt cao ~50 đến 60% khung), nhìn nhau hoặc cùng nhìn một vật của truyện (cái đĩa phanh hỏng), cảm xúc rõ, ánh sáng điện ảnh (nền lạnh tối + ánh ấm lên mặt +
# viền sáng + mưa/bokeh). Bản cũ chỉ bảo "đổi ít nhất ba thứ, poster phim" nên AI dựng hàng chân dung rời rạc (ba mặt khác tuổi xếp ngang kiểu ảnh stock) trên nền xưởng rối.
_AS_MAU = (
    "LIGHT AND COLOR: cinematic and high-contrast, a dark cool background (deep blue or teal) against warm key light on the faces, a thin rim light on hair and shoulders, glossy realistic detail, bokeh, "
    "and weather or atmosphere that fits the scene (rain, mist, sparks, dust), with saturated but natural skin tones. "
)
_BO_CUC = (
    "COMPOSITION, learned from the best-performing story thumbnails: tell ONE dramatic moment in ONE single place, never a collage and never a line-up of portraits. "
    "Show ONE or TWO main subjects only (the hero, plus at most one key person who reacts to or opposes the hero; if the story has no people, ONE hero subject such as an animal, a dish or an object), "
    "as big, tight close-ups that fill the frame: their faces or heads take about 50% to 60% of the image height, with sharp eyes looking at each other or at the same story object and bodies overlapping naturally "
    "(one in front, one a little behind), showing a strong, readable emotion that fits the story (shock, worry, determination, a smirk, fear). "
    "Never add a third face, a row of heads, floating heads or small inset portraits; if the story has more people, show them only as dark, blurred silhouettes far behind. "
    "Include ONE clear story prop in sharp focus that explains the title at a glance (for example a broken car part in a sabotage story, a phone in a phone-repair story), held, pointed at or touched by a character. "
    + _AS_MAU +
    "MEDIUM: keep the same look as the original (photo-real stays photo-real, anime stays anime, 3D animation stays 3D animation) but at premium quality, with attractive, natural, detailed faces, "
    "never plastic and never stock-photo cut-outs. "
)
# Chỗ dành cho chữ: CHỈ khi có tiêu đề (chữ do AI vẽ ở đáy khung, xem `_KIEU_CHU`). Không tiêu đề thì chữ cũ được viết lại ở gần chỗ cũ nên không ép vùng trống.
_CHO_CHU = (
    "SAFE AREAS: keep every face in the upper 70% of the frame and keep the bottom 30% darker and calmer, with no faces, because the headline goes there. "
)
_LAM_MOI_CUOI = "Do NOT replace the picture with an unrelated scene or another story. Keep the exact aspect ratio. "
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
# 14/11/2026 (người dùng: thumbnail ghép ra "quá tệ", ảnh của page khác đẹp hơn hẳn): bản cũ bắt AI "giữ đúng thứ tự trái sang phải và cỡ gần như cũ" nên AI chỉ làm đẹp hàng ba chân dung rời
# nhau (mỗi mặt cao ~30% khung, `tach_nhan_vat.bo_cuc` xếp thẳng hàng) trên nền xưởng rối, đúng kiểu ảnh stock. Nay chỉ GIỮ DANH TÍNH từng người (mặt, tóc, trang phục); bố cục ảnh ghép chỉ là bản
# nháp: được đổi tư thế, cỡ, chồng lên nhau, đổi thứ tự, dựng lại ánh sáng; hai người quan trọng nhất cận cảnh choán khung, người thứ ba nhỏ hơn đứng sau. Vẫn CẤM thêm người và đổi mặt/trang phục.
_LAM_MOI_GHEP = (
    "Turn this rough composite into ONE polished, professional cinematic movie-poster style thumbnail that tells ONE dramatic moment in ONE single place. "
    "KEEP each character's IDENTITY exactly: the same face, hairstyle, outfit and accessories, so the same people are clearly recognisable. "
    "The line-up in the composite is only a rough draft that you must NOT copy: you may re-pose, re-scale, overlap, re-order and re-light the characters. "
    "Make the two most important characters (the most prominent one and the one next to it) dominant: big, tight close-ups that fill the frame, faces about 50% to 60% of the image height, "
    "overlapping naturally (one in front, one a little behind), looking at each other or at the same story object, with a strong, readable emotion. "
    "A third character, if there is one, must be much smaller, placed behind them and partly hidden, never in a row of equally sized faces. "
    "Do NOT add any extra person and do NOT give anyone a different face or a different outfit. "
    "Clean up the rough cut-out edges so nothing looks pasted: smooth the outlines, remove halos and leftovers of the old background around the characters, "
    "and blend them into the scene with matching lighting, shadows, color grading and contrast across all characters. "
    "Rebuild the blurred background into ONE dramatic, well-lit, detailed place that fits the story and the setting shown (extend what the background suggests; do not switch to an unrelated scene), "
    "with depth of field and bokeh. "
    + _AS_MAU +
    "Make the characters sharp, expressive and full of presence, at premium quality and never plastic. Keep the exact aspect ratio. "
)


def chuan_hoa_tieu_de(tieu_de: str | None) -> str:
    """Tiêu đề sạch để đưa vào lời nhờ: một dòng, bỏ dấu nháy kép (khỏi vỡ chuỗi trích trong lời nhờ), cắt ở ranh giới từ nếu quá `TIEU_DE_TOI_DA`. Rỗng nếu không có chữ."""
    t = " ".join(str(tieu_de or "").replace('"', "'").split())
    if len(t) > TIEU_DE_TOI_DA:
        cat = t[:TIEU_DE_TOI_DA]
        dau_cach = cat.rfind(" ")
        t = (cat[:dau_cach] if dau_cach >= TIEU_DE_TOI_DA * 0.6 else cat).rstrip(" ,;:-")
    return t


def so_dong_chu(tieu_de: str) -> tuple:
    """(số dòng chữ, phần chiều cao ảnh tối đa dành cho chữ) theo độ dài tiêu đề: tối đa 2 dòng (30% đáy khung) cho tiêu đề ngắn, tiêu đề dài hơn `DONG_THU_BA_TREN` ký tự thì 3 dòng (38%)
    để mỗi dòng vẫn đủ ngắn và chữ vẫn to. Ảnh mẫu của page khác dùng 2 dòng ~25 ký tự mỗi dòng."""
    return (2, "30%") if len(tieu_de) <= DONG_THU_BA_TREN else (3, "38%")


def soan_prompt(tieu_de: str | None = None, kieu: str | None = None) -> str:
    """MỘT lời nhờ chuẩn cho mọi thumbnail, hai việc ngang nhau: chữ trên ảnh và ảnh khác ảnh gốc (cho đổi cả nhân vật, trang phục, bối cảnh).
    Không có `tieu_de`: AI viết lại mọi chữ trên ảnh thành tiếng Việt với câu chữ khác bản gốc (ảnh không chữ thì không thêm chữ), kèm quy tắc đổi tệ sang đồng của dự án
    (`dich.quy_tac_tien_te`: biển giá "3元" thành "11k", không "3 tệ"). Có `tieu_de` (tên tiếng Việt MỚI của video): bỏ hết chữ cũ, chữ duy nhất trên ảnh là tiêu đề đó,
    vẽ lớn, đậm, viền đen, 3D, đổ bóng, AI tự chia dòng và nhấn từ khoá."""
    t = chuan_hoa_tieu_de(tieu_de)
    ten, so_phan = chuoi_phan.tach_phan(t) if t else (t, None)
    if so_phan is not None and ten != t:                  # tiêu đề có số phần ("Phần 2 - ..."): dòng tiêu đề chỉ còn tên chung, số phần thành nhãn riêng
        ten = chuan_hoa_tieu_de(ten)
        dong, tren = so_dong_chu(ten)
        chu = _CHU_TIEU_DE_PHAN.format(tieu_de=ten, so=so_phan, dong=dong, tren=tren)
    else:                                                 # không có số phần, hoặc tiêu đề chỉ gồm "Tập 5" (bỏ số thì hết chữ): giữ cách cũ
        dong, tren = so_dong_chu(t)
        chu = _CHU_TIEU_DE.format(tieu_de=t, dong=dong, tren=tren) if t else _CHU + quy_tac_tien_te("vi")
    cho_chu = _CHO_CHU if t else ""                       # chỉ chừa đáy khung cho chữ khi chữ do ta đặt (tiêu đề mới); không thì chữ cũ được viết lại gần chỗ cũ
    if kieu == "ghep":                                    # ảnh đính kèm là ảnh ghép nhân vật: giữ danh tính nhân vật, dựng lại bố cục (xem _LAM_MOI_GHEP)
        return _MO_DAU_GHEP + chu + _TIEP + _LAM_MOI_GHEP + cho_chu + _LAM_SACH + _CUOI
    return _MO_DAU + chu + _TIEP + _LAM_MOI_DAU + _BO_CUC + cho_chu + _LAM_MOI_CUOI + _LAM_SACH + _CUOI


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


# Khổ ảnh bìa mới = khổ KHUNG HÌNH của thành phẩm (người dùng chốt 15/11/2026: "mặc định khung hình gốc, nếu có điều chỉnh khung hình thì cũng phải điều chỉnh theo"):
# quy trình không cắt / đổi khung thì là khung của video gốc; có cắt khung hay đổi khung xuất (Reels 9:16, vuông...) thì theo khung đó. Thay quyết định cũ (04/11/2026)
# "giữ tỉ lệ ảnh bìa gốc", vốn cho ảnh bìa 16:9 làm nền cho video vuông và không kiểm khổ ảnh AI trả về.
# AI DỰNG khung, hệ thống KHÔNG cắt (người dùng hỏi lại cùng ngày: "gửi cho AI tạo chứ không phải hệ thống tự cắt phải không"): ảnh nền lệch khổ được đặt TRỌN lên một khung
# đúng khổ (phần thừa là nền mờ) và lời nhờ bảo AI dựng lại cảnh cho kín khung đó (`loi_dan_khung`); ảnh AI trả về không bị cắt.
LECH_DUNG_NEN_TOI_DA = 1.4        # ảnh bìa gốc lệch khổ tới chừng này lần thì đặt vào khung video cho AI dựng lại (16:9 → 4:3 là 1,33); lệch hơn thì AI làm mới từ khung hình của video
LECH_GIU_NGUYEN = 1.08            # ảnh AI trả về lệch khổ tới chừng này lần thì giữ nguyên (nền tảng tự co vừa); lệch hơn = AI không theo khổ: đặt trọn ảnh vào khung trên nền mờ
LECH_BO_QUA = 1.02                # lệch dưới chừng này coi như đúng khổ (làm tròn số điểm ảnh)


def ti_le_chu(rong: int, cao: int) -> str:
    """Tỉ lệ khung dễ đọc cho người dùng: "16:9", "9:16", "1:1", "4:3"...; tỉ lệ lạ thì "1,85:1"."""
    ti_le = rong / cao
    for a, b in ((16, 9), (9, 16), (1, 1), (4, 3), (3, 4), (4, 5), (5, 4), (21, 9), (2, 3), (3, 2)):
        if abs(ti_le / (a / b) - 1) < 0.02:
            return f"{a}:{b}"
    return (f"{ti_le:.2f}:1" if ti_le >= 1 else f"1:{1 / ti_le:.2f}").replace(".", ",")


def do_lech_kho(w: int, h: int, rong: int, cao: int) -> float:
    """Hai khổ lệch nhau bao nhiêu LẦN (≥ 1; 1 = cùng tỉ lệ)."""
    a, b = w / h, rong / cao
    return max(a, b) / min(a, b)


def _cat_giua(anh, rong: int, cao: int):
    """Cắt phần GIỮA của ảnh PIL cho đúng tỉ lệ rong:cao (không đổi cỡ). Chỉ dùng dựng NỀN MỜ đệm (`_dat_tren_nen_mo`), không bao giờ cắt ảnh gửi AI hay ảnh AI trả về."""
    w, h = anh.size
    if w / h > rong / cao:                                    # ảnh rộng hơn khung: cắt bớt hai bên
        moi = max(1, round(h * rong / cao))
        x = (w - moi) // 2
        return anh.crop((x, 0, x + moi, h))
    moi = max(1, round(w * cao / rong))
    y = (h - moi) // 2
    return anh.crop((0, y, w, y + moi))


def _dat_tren_nen_mo(anh, rong: int, cao: int):
    """Đặt TRỌN ảnh vào khung rong:cao, phần thừa là chính ảnh phóng to, làm mờ và tối đi (như khung xuất kiểu nền mờ của video): giữ nguyên mọi
    chữ AI đã vẽ thay vì cắt mất."""
    from PIL import ImageEnhance, ImageFilter
    w, h = anh.size
    if w / h > rong / cao:                                    # khung cao hơn ảnh: khung rộng bằng ảnh
        kw, kh = w, max(1, round(w * cao / rong))
    else:
        kw, kh = max(1, round(h * rong / cao)), h
    nen = _cat_giua(anh, kw, kh).resize((kw, kh))
    nen = ImageEnhance.Brightness(nen.filter(ImageFilter.GaussianBlur(max(kw, kh) / 30))).enhance(0.55)
    nen.paste(anh, ((kw - w) // 2, (kh - h) // 2))
    return nen


def ep_kho(duong_dan: Path, rong: int, cao: int) -> str | None:
    """Kiểm khổ ảnh AI trả về (`duong_dan`, JPEG) so với khung rong:cao. KHÔNG BAO GIỜ cắt ảnh của AI: lệch tới `LECH_GIU_NGUYEN` thì giữ nguyên, trả None;
    lệch hơn (AI không theo khổ đã dặn) thì đặt TRỌN ảnh vào khung đúng khổ trên nền mờ, ghi đè tại chỗ, trả "nen_mo" để người gọi báo người dùng xem lại.
    Không đọc được ảnh thì ném lỗi."""
    from PIL import Image
    with Image.open(duong_dan) as a:
        anh = a.convert("RGB")
    if do_lech_kho(anh.width, anh.height, rong, cao) <= LECH_GIU_NGUYEN:
        return None
    _dat_tren_nen_mo(anh, rong, cao).save(duong_dan, "JPEG", quality=92)
    return "nen_mo"


def loi_dan_khung(rong: int, cao: int, co_dem: bool) -> str:
    """Câu dặn khổ ảnh nối vào lời nhờ khi biết khung của thành phẩm. `co_dem`: ảnh đính kèm có nền mờ đệm thêm (ảnh nền lệch khổ được đặt trọn vào khung):
    bảo AI coi phần đó là chỗ trống, dựng tiếp cảnh cho kín khung, không để lại dải mờ hay viền."""
    huong = {"ngang": "landscape", "doc": "portrait (vertical)", "vuong": "square"}[_huong(rong, cao)]
    cau = f"FRAME: the attached image is exactly {ti_le_chu(rong, cao)} {huong}; your edited image MUST have exactly this {ti_le_chu(rong, cao)} {huong} frame. "
    if co_dem:
        cau += ("The blurred, darkened areas at its edges are only empty padding, not part of the picture: recompose and extend the scene so the new picture "
                "fills the ENTIRE frame edge to edge, with no blurred bands, bars or borders. ")
    return cau


def them_loi_dan_khung(prompt: str, rong: int, cao: int, co_dem: bool = False) -> str:
    """Chèn `loi_dan_khung` vào lời nhờ chuẩn, ngay trước câu kết "Reply with only the edited image." (lời nhờ chuẩn `soan_prompt` không đổi)."""
    dan = loi_dan_khung(rong, cao, co_dem)
    return prompt[: -len(_CUOI)] + dan + _CUOI if prompt.endswith(_CUOI) else prompt + dan


def lay_anh_bia_goc(nguon: dict | None, rong: int | None = None, cao: int | None = None) -> tuple:
    """Bước "lấy ảnh bìa gốc của video gốc": (đường dẫn ảnh, "") hoặc (None, lý do không dùng được). `nguon`: mục Kho của VIDEO GỐC.
    `rong`/`cao`: kích thước KHUNG HÌNH của video sẽ đăng (thành phẩm, sau khi cắt / đổi khung). Ảnh bìa gốc lệch khổ quá `LECH_DUNG_NEN_TOI_DA` (ảnh ngang của
    video dọc, thường có hai dải đen; ảnh 16:9 của video vuông) thì không dùng làm nền vì AI phải bịa thêm quá nhiều: khi đó người gọi làm mới từ khung
    hình của chính video (đã đúng khổ). Lệch ít hơn thì vẫn dùng, `lam_moi(khung=...)` đặt trọn ảnh vào khung đúng khổ cho AI dựng lại (không cắt)."""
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
        if do_lech_kho(w, h, rong, cao) > LECH_DUNG_NEN_TOI_DA:
            a, b = _huong(w, h), _huong(rong, cao)
            if a != b and "vuong" not in (a, b):
                ten = {"ngang": "ngang", "doc": "dọc"}       # lý do hiện cho người dùng nên phải có dấu
                return None, f"ảnh bìa gốc {ten[a]} nhưng video {ten[b]}"
            return None, f"ảnh bìa gốc {ti_le_chu(w, h)} nhưng khung video {ti_le_chu(rong, cao)}"
    return duong_dan, ""


def do_khac_anh(a: Path, b: Path) -> float | None:
    """Độ khác (0..1) giữa hai file ảnh, cùng thang `anh_bia_moi.do_khac`; None nếu không đo được (thiếu Pillow/numpy, ảnh hỏng)."""
    try:
        from PIL import Image
        from backend.dung_video.services import anh_bia_moi
        with Image.open(a) as x, Image.open(b) as y:
            return anh_bia_moi.do_khac(x.convert("RGB"), y.convert("RGB"))
    except Exception:
        return None


def lam_moi(anh_nen: Path, dst: Path, key: str | None = None, anh_goc: Path | None = None, tieu_de: str | None = None, kieu: str | None = None,
            khung: tuple | None = None) -> dict:
    """Nhờ AI làm mới `anh_nen` rồi lưu ra `dst` (JPEG) bằng CÙNG MỘT lời nhờ (`soan_prompt`; `tieu_de` = tên tiếng Việt mới của video thì chữ duy nhất trên ảnh là tiêu đề đó). Thử Gemini trước; Gemini chưa bật, hết hạn mức hoặc lỗi thì chuyển sang
    Meta AI (phụ) nếu đã đăng nhập. `anh_goc`: ảnh bìa gốc để đo độ khác (mặc định chính `anh_nen`). `key` (mã mục Kho): lần sau còn lấy được ảnh Gemini bằng
    `gemini_web.check_result` khi lượt treo (Meta AI không có). `khung` = (rộng, cao) của khung hình thành phẩm: AI DỰNG ảnh theo đúng khổ đó, hệ thống không cắt: ảnh nền
    lệch khổ được đặt TRỌN vào khung đúng khổ (nền mờ đệm), lời nhờ thêm `loi_dan_khung` (khổ phải ra, dựng tiếp cảnh cho kín phần đệm); ảnh AI trả về chỉ được kiểm
    (`ep_kho`). Trả {"khac", "con_giong", "nguon": "gemini" | "meta", "ly_do_doi": vì sao không dùng Gemini (khi `nguon` = "meta" mà Gemini đã thử và lỗi), hoặc None,
    "khung_chinh": None | "nen_mo" (AI trả sai khổ hẳn nên ảnh được đặt vào khung trên nền mờ)}.
    Ném `gemini_web.GeminiWebError` khi không AI nào tạo được ảnh (người gọi quyết định; KHÔNG có đường làm tại máy)."""
    prompt = soan_prompt(tieu_de, kieu)                      # `kieu="ghep"`: `anh_nen` là ảnh ghép nhân vật, không được vẽ lại nhân vật
    gui = Path(anh_nen)
    tam = None
    if khung:
        co_dem = False
        try:
            from PIL import Image
            with Image.open(gui) as a:
                anh = a.convert("RGB")
            if do_lech_kho(anh.width, anh.height, *khung) > LECH_BO_QUA:
                import tempfile
                fd, ten = tempfile.mkstemp(prefix="anhbia-khung-", suffix=".jpg")
                os.close(fd)
                tam = Path(ten)
                _dat_tren_nen_mo(anh, *khung).save(tam, "JPEG", quality=92)    # đặt trọn, không cắt: AI dựng tiếp phần đệm
                gui, co_dem = tam, True
        except Exception:                                    # không đọc được ảnh nền: gửi nguyên như cũ, vẫn dặn khổ cần ra
            gui = Path(anh_nen)
        prompt = them_loi_dan_khung(prompt, *khung, co_dem)
    try:
        nguon, loi_gemini = None, None
        if gemini_web.enabled():
            try:
                gemini_web.generate_cover(gui, Path(dst), prompt=prompt, key=key)
                nguon = "gemini"
            except gemini_web.GeminiWebError as e:
                if not meta_san_sang():
                    raise
                loi_gemini = str(e)
        if nguon is None:
            if not meta_san_sang():
                raise gemini_web.GeminiWebError(LY_DO_KHONG_CO_AI)
            try:
                meta_web.generate_cover(gui, Path(dst), prompt, key)
                nguon = "meta"
            except meta_web.MetaWebError as e:
                raise gemini_web.GeminiWebError((f"Gemini: {loi_gemini}. " if loi_gemini else "") + f"Meta AI: {e}") from None
    finally:
        if tam is not None:
            tam.unlink(missing_ok=True)
    khung_chinh = None
    if khung:
        try:
            khung_chinh = ep_kho(Path(dst), *khung)
        except Exception:                                    # ảnh AI hỏng thì bước sau (đọc ảnh) tự báo lỗi
            pass
    khac = do_khac_anh(Path(anh_goc or anh_nen), Path(dst))
    return {"khac": khac, "con_giong": khac is not None and khac < KHAC_TOI_THIEU, "nguon": nguon, "ly_do_doi": loi_gemini if nguon == "meta" else None,
            "khung_chinh": khung_chinh}
