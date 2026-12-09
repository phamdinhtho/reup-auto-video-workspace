"""Bước LÀM MỚI THUMBNAIL bằng AI, dùng chung cho mọi quy trình có ảnh bìa (reup nguyên bản, lồng tiếng Việt hoá, nút ở Kho).

Hai phần, luôn đi cùng nhau:
1. `lay_anh_bia_goc`: lấy ảnh bìa GỐC của video gốc (ảnh Kho đã tải kèm lúc lưu video) làm nền để làm mới.
2. `soan_prompt` + `lam_moi`: MỘT prompt chuẩn duy nhất cho MỌI thumbnail (người dùng chốt 04/11/2026: "chỉ cần tạo 1 prompt chuẩn sử dụng cho toàn bộ thumbnail"):
   làm ảnh trông KHÁC ảnh gốc (đổi nhân vật, trang phục, tư thế, bối cảnh, khung cắt, góc nhìn, màu sắc, ánh sáng, kiểu poster phim) nhưng giữ nguyên chủ đề, thể loại và tinh thần câu chuyện,
   xử lý chữ trên ảnh (có tiêu đề mới thì chữ duy nhất là tiêu đề đó, chữ vàng viền đen trên dải đỏ ở đáy khung; không thì viết lại chữ có sẵn thành tiếng Việt với câu chữ khác bản gốc,
   ảnh không có chữ thì không thêm chữ), và bỏ logo, tên kênh, watermark. Không còn bước máy in tên lên ảnh: mọi thứ do AI làm.

AI chính là Gemini; hết hạn mức, chưa bật hoặc lỗi thì chuyển sang Meta AI (phụ) nếu đã đăng nhập. Chỉ có LỜI NHỜ, việc chọn ảnh nền và việc chọn AI nằm ở đây; tạo ảnh vẫn do
`gemini_web.generate_cover` / `meta_web.generate_cover` (cửa sổ trình duyệt, khoá).

Claude KIỂM ảnh vừa vẽ (09/12/2026, `kiem_anh_bia`): đã bật Claude và công tắc kiểm thì `lam_moi` nhờ Claude xem ảnh; chưa đạt thì nhờ AI vẽ lại MỘT lần với lời dặn
sửa của Claude (`them_loi_sua`), rồi kiểm lại. Vẫn chưa đạt: quy trình (`khi_chua_dat="chan"`) ném `AnhBiaChuaDat` (công đoạn lỗi, cổng Studio chặn, bù ảnh bìa tự làm
lại sau); nút ở Kho (`"giu"`) giữ ảnh và báo lỗi Claude thấy. Claude nghỉ / lỗi thì bỏ qua bước kiểm, không chặn ảnh.
Dấu lấp lánh AI (logo ngôi sao Gemini) Claude thấy thì MÁY gỡ (`kiem_va_go` → `xoa_logo_gemini.xoa(rong=True)`) rồi kiểm lại, không bao giờ là lý do vẽ lại: AI tạo
ảnh luôn thêm lại dấu này. Máy không gỡ được mà không còn lỗi nào khác thì không vẽ lại, `"chan"` ném `AnhBiaChuaDat` luôn.
"""

import os
import re
import time
from pathlib import Path

from backend.ai.services import gemini_web, kiem_anh_bia, meta_web
from backend.ai.services.dich import TY_GIA_TE_VND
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
# RÚT GỌN 06/12/2026 (người dùng: "làm ảnh bìa AI hay bị lỗi, cần xem lại prompt"): lời nhờ cũ dài 4.000 đến 5.100 ký tự (riêng quy tắc đổi tệ của bản dịch đã ~1.400),
# lặp ý và chất nhiều con số mà AI bỏ qua; Meta AI từng treo 240 giây không trả lời với lời nhờ ghép 4.200 ký tự. Bản này giữ nguyên MỌI quyết định đã chốt (hai việc ngang
# nhau, chữ trước ảnh, kiểu chữ học từ page khác, một khoảnh khắc tối đa hai nhân vật, bỏ logo) nhưng nói một lần, ngắn; thêm: bỏ hậu tố " | <chuyên mục>" khỏi chữ trên ảnh,
# số dòng và vùng an toàn theo HƯỚNG khung (khung dọc bị ứng dụng cắt về 3:4 và che đáy), món ăn / sản phẩm làm nhân vật chính, ảnh ghép có hai mảnh cùng một người thì giữ một.
_MO_DAU = "Edit the attached image. It is the thumbnail of a video. Do TWO jobs of EQUAL importance in ONE edited image: job 1 is the TEXT, job 2 is the PICTURE. "
_CHU = (
    "JOB 1, THE TEXT: rewrite every piece of text and caption on the picture into short, catchy VIETNAMESE (keep numbers and product brand names). "
    "Keep the meaning but do NOT copy the original wording: foreign text is translated, text that is already Vietnamese is rephrased in other words. "
    "Draw the new text bold and readable with an outline, in about the same place and size. Never leave a sign or caption empty and never just delete text. "
    "If the picture has no text at all, add no text. Do not add any other new text, logo or watermark. "
)
# Quy tắc đổi tệ RIÊNG cho ảnh (biển giá "3元" thành "11k", không "3 tệ"): bản đầy đủ `dich.quy_tac_tien_te` dài ~1.400 ký tự, viết cho lời thoại, quá dài cho một lời nhờ vẽ ảnh.
_GIA = (f"Prices in Chinese money (元, 块, ¥) become Vietnamese đồng at 1 yuan = {TY_GIA_TE_VND:,} VND, rounded and written the Vietnamese way like '11k' or '2 triệu'; "
        "NEVER write 'tệ'. ")
# Chế độ CÓ TIÊU ĐỀ MỚI (người dùng chốt 04/11/2026: tiêu đề mới đi thẳng vào thumbnail, chữ duy nhất trên ảnh). Mọi chữ cũ trên ảnh bị bỏ hết, không dùng lại câu chữ cũ. Chữ vẫn do AI vẽ
# (máy không in), nên tiêu đề phải ngắn (`dich.compose_meta` nhắm 40 đến 70 ký tự). AI tự ngắt dòng: đã cân nhắc tách dòng bằng code (06/12/2026) nhưng không tách được từ ghép tiếng Việt
# ("Tổng / Tài"), ngắt dở còn xấu hơn để AI ngắt; code chỉ chọn SỐ dòng.
# KIỂU CHỮ học từ thumbnail của page khác mà người dùng khen (14/11/2026: "ảnh của page khác làm thực sự đẹp hơn, cần học hỏi"): 2 dòng chữ to, nghiêng nhẹ, viền đen dày, chữ vàng nhấn
# trắng trên dải đỏ nghiêng, xếp ở ĐÁY khung, không đè mặt người. Bản cũ ("2 đến 4 dòng, HUGE, 3D extruded, đổ bóng, đặt ở chỗ hài hoà") làm AI vẽ chữ 4 dòng ở giữa/trên, hiệu ứng 3D rẻ tiền
# và đè lên nền rối. Chữ 3D, phát sáng, nhiều màu đã bỏ có chủ đích; đừng thêm lại.
TIEU_DE_TOI_DA = 120               # ký tự; dài hơn thì cắt ở ranh giới từ (AI vẽ chữ dài rất dễ sai dấu)
DONG_THU_BA_TREN = 55              # khung ngang: tiêu đề dài hơn chừng này ký tự thì chia 3 dòng (2 dòng ở các tiêu đề ngắn hơn; mỗi dòng nên ≤ ~26 ký tự để còn chữ to)
# Khung VUÔNG và DỌC hẹp hơn nên mỗi dòng ít chữ hơn: (ký tự tối đa cho 2 dòng, cho 3 dòng), dài hơn nữa thì 4 dòng. Phần chiều cao dành cho chữ theo số dòng.
_DONG_THEO_HUONG = {"vuong": (40, 60), "doc": (32, 48)}
_PHAN_CAO_CHU = {None: {2: 30, 3: 38}, "ngang": {2: 30, 3: 38}, "vuong": {2: 30, 3: 36, 4: 42}, "doc": {2: 20, 3: 24, 4: 28}}
# Khung DỌC: TikTok xếp ảnh bìa thành lưới 3:4 (đã thấy 04/11/2026, xem docs/memory) và Shorts/TikTok che đáy khung bằng chữ của ứng dụng, nên chữ và nhãn phải nằm trong lề trên/dưới 13%.
LE_DOC = 13
_LE = {
    "doc": f"Keep every letter inside a safe margin of 5% from the sides and {LE_DOC}% from the top and bottom, because apps crop vertical covers to 3:4 and cover their bottom. ",
    None: "Keep every letter inside a safe margin of 4% from all edges and keep the bottom-right corner free because YouTube draws a duration badge there. ",
}
# Bỏ phần chuyên mục / tên kênh ngăn bằng "|" khỏi chữ trên ảnh (đã gặp 06/12/2026: ảnh in cả "| TRIẾT LÝ CUỘC SỐNG"); tên đăng vẫn giữ nguyên.
_NGAN_HAU_TO = re.compile(r"\s*[|｜]\s*")
NHAN_NGAN_TU = 3                   # đoạn đầu ít từ hơn chừng này là nhãn chuyên mục ("REVIEW", "TIN NÓNG"), không phải tên video


def _kieu_chu(so_dong: int, tren: int, huong: str | None) -> str:
    """Kiểu chữ của tiêu đề (dùng chung cho chế độ tiêu đề và chế độ có nhãn số phần)."""
    cho = (f"stack the lines at the BOTTOM of the frame, within the bottom {tren}% of the image height" if huong != "doc" else
           f"stack the lines at the BOTTOM of the safe area (the last line about {LE_DOC}% above the bottom edge), taking at most {tren}% of the image height")
    dong = "on ONE line" if so_dong == 1 else f"split into exactly {so_dong} balanced lines by yourself, breaking only between words at natural phrase boundaries"
    return (f"STYLE, like the headline of a top story-channel thumbnail: the title is {dong}; {cho}. "
            "BIG, heavy, slightly italic sans-serif letters, bright yellow with white for the one to three strongest words, a thick black outline and a soft shadow, "
            "on a solid slanted red banner behind the lines like a movie-trailer caption. Flat lettering only: no 3D, glow, gradient or other colors. "
            "The title never covers a face or the story prop. " + _LE.get(huong, _LE[None]) + "It must stay clearly readable on a phone screen. ")


def _chu_tieu_de(tieu_de: str, kieu_chu: str) -> str:
    return ("JOB 1, THE TEXT: the thumbnail shows this Vietnamese title and NOTHING else. Copy it character by character, keeping every diacritic exactly as written, "
            f"with no spelling change and no missing or extra word: \"{tieu_de}\". Delete ALL the original text, captions and signs from the picture and never reuse any wording of them. "
            + kieu_chu + "Do not add any other text, logo or watermark. ")


# Tiêu đề của video thuộc series ("Phần N - <tên series>", xem kho_video/services/chuoi_phan.py): số phần KHÔNG nằm lẫn trong dòng chữ tiêu đề mà là một NHÃN riêng, chữ in hoa "PHẦN N", cùng kiểu và
# cùng vị trí (góc trên bên trái) ở mọi phần của series để các thumbnail trong một danh sách phát nhìn ra ngay là một bộ. Vẫn do AI vẽ (máy không in chữ lên ảnh, quyết định 04/11/2026), nên nhãn ngắn và
# dặn rõ phải giữ đúng dấu của chữ "PHẦN".
def _chu_tieu_de_phan(tieu_de: str, so: int, kieu_chu: str) -> str:
    return ("JOB 1, THE TEXT: the thumbnail shows exactly TWO pieces of text and NOTHING else. "
            f"(1) The title. Copy it character by character, keeping every diacritic exactly as written, with no spelling change and no missing or extra word: \"{tieu_de}\". "
            + kieu_chu +
            f"(2) A separate PART BADGE that reads exactly \"PHẦN {so}\" in capital letters (keep the diacritics of PHẦN and write the number {so} exactly): a small, flat, "
            "rectangular label (straight, not rotated, not a ribbon), solid red with bold white letters, in the TOP-LEFT corner inside the safe margin, about 14% of the image width, "
            "never covering a face, the same badge on every part of the series. Do not put the part number anywhere else and do not merge the badge into the title lines. "
            "Delete ALL the original text, captions and signs from the picture and never reuse any wording of them. Do not add any other text, logo or watermark. ")


_TIEP = "JOB 2, THE PICTURE: "
# Người dùng chốt 04/11/2026: "đổi nhân vật, trang phục, bối cảnh nên làm vậy cho khác ảnh gốc". Nên AI được vẽ lại cả nhân vật, trang phục, tư thế, biểu cảm, bối cảnh, góc máy; chỉ giữ
# chủ đề, thể loại, bối cảnh chung và tinh thần câu chuyện để ảnh vẫn nói về cùng một nội dung. (Hệ quả đã biết: AI vẽ lại cả mặt người thật nên cần xem ảnh trước khi đăng công khai.)
_LAM_MOI_DAU = (
    "Redesign THIS picture into a new, professional cinematic movie-poster style thumbnail of the same story: keep the same topic, genre, general setting and spirit, "
    "but make it look clearly different from the original. Change at least three of: the design of the characters (their look, hairstyle, outfit and accessories), "
    "their pose and facial expression, the background and the location details, the framing, the camera angle, the colors and lighting. "
    "Keeping the same design, pose, framing and colors as the original is WRONG. "
)
# BỐ CỤC học từ thumbnail đẹp của page khác (14/11/2026, người dùng gửi ảnh "Thợ Sửa Xe Cứu Nữ Tổng Tài Khỏi Âm Mưu Cắt Phanh" và nói "cần học hỏi"): MỘT khoảnh khắc kịch tính ở MỘT nơi, tối đa HAI
# nhân vật chính cận cảnh choán khung, nhìn nhau hoặc cùng nhìn một vật của truyện, cảm xúc rõ, ánh sáng điện ảnh. Bản cũ chỉ bảo "đổi ít nhất ba thứ, poster phim" nên AI dựng hàng chân dung rời rạc.
# Món ăn / sản phẩm (06/12/2026): ảnh của vlog ẩm thực một người dẫn bị mất món ăn, chỉ còn mặt người.
_AS_MAU = (
    "LIGHT AND COLOR: cinematic and high-contrast, a dark cool background against warm light on the faces, a thin rim light, bokeh, "
    "and an atmosphere that fits the scene (rain, mist, sparks, steam, dust), with natural skin tones. "
)
_BO_CUC = (
    "COMPOSITION: ONE dramatic moment in ONE single place, never a collage and never a line-up of portraits. "
    "ONE or TWO main subjects only: the hero, plus at most one person who reacts to or opposes the hero, as big, tight close-ups that fill the frame "
    "(faces about half the image height), sharp eyes looking at each other or at the same story object, with a strong, readable emotion that fits the story. "
    "Never add a third face, a row of heads or small inset portraits; anyone else is only a dark, blurred silhouette far behind. "
    "Include ONE clear story prop in sharp focus that explains the title at a glance. "
    "If the video is about food, cooking or a product, that dish or product is the hero: big, sharp and appetizing in the foreground, with at most one person reacting to it. "
    "If the story has no people, use ONE hero subject such as an animal or an object. "
    + _AS_MAU +
    "MEDIUM: keep the same look as the original (photo-real stays photo-real, anime stays anime, 3D animation stays 3D animation) at premium quality, "
    "with natural, detailed faces, never plastic. "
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
# 14/11/2026 (người dùng: thumbnail ghép ra "quá tệ"): bố cục ảnh ghép chỉ là bản nháp; chỉ GIỮ DANH TÍNH từng người (mặt, tóc, trang phục), được đổi tư thế, cỡ, chồng lên nhau, đổi thứ tự,
# dựng lại ánh sáng; hai người quan trọng nhất cận cảnh choán khung, người thứ ba nhỏ hơn đứng sau. Vẫn CẤM thêm người và đổi mặt/trang phục.
# 06/12/2026: vlog một người dẫn ra ảnh ghép cùng một người hai lần (bộ lọc trùng người SFace không nhận ra khi khác góc / ánh sáng) và mất món ăn: thêm hai câu cuối của đoạn nhân vật.
_LAM_MOI_GHEP = (
    "Turn this rough composite into ONE polished, professional cinematic movie-poster style thumbnail that tells ONE dramatic moment in ONE single place. "
    "KEEP each character's IDENTITY exactly (the same face, hairstyle, outfit and accessories): do NOT give anyone a different face or a different outfit. "
    "Do NOT add any extra person. If two cut-outs show the same person, keep only ONE of them. "
    "The line-up in the composite is only a rough draft that you must NOT copy: you may re-pose, re-scale, overlap, re-order and re-light the characters. "
    "Make the two most important characters big, tight close-ups that fill the frame (faces about half the image height), overlapping naturally, "
    "looking at each other or at the same story object, with a strong, readable emotion; a third character, if any, much smaller and partly hidden behind them, "
    "never in a row of equally sized faces. "
    "If the video is about food, cooking or a product, also show that dish or product big, sharp and appetizing in the foreground. "
    "Clean the cut-out edges (no halos or leftover background) and blend everyone into the scene with matching light, shadows and colors. "
    "Rebuild the blurred background into ONE detailed place that fits the story and what the background suggests (not an unrelated scene), with depth of field. "
    + _AS_MAU +
    "Keep the characters sharp and expressive at premium quality, never plastic. Keep the exact aspect ratio. "
)


def chuan_hoa_tieu_de(tieu_de: str | None) -> str:
    """Tiêu đề sạch để đưa vào lời nhờ: một dòng, bỏ dấu nháy kép (khỏi vỡ chuỗi trích trong lời nhờ), cắt ở ranh giới từ nếu quá `TIEU_DE_TOI_DA`. Rỗng nếu không có chữ."""
    t = " ".join(str(tieu_de or "").replace('"', "'").split())
    if len(t) > TIEU_DE_TOI_DA:
        cat = t[:TIEU_DE_TOI_DA]
        dau_cach = cat.rfind(" ")
        t = (cat[:dau_cach] if dau_cach >= TIEU_DE_TOI_DA * 0.6 else cat).rstrip(" ,;:-")
    return t


def bo_hau_to(tieu_de: str) -> str:
    """Chữ đưa lên ảnh bỏ phần chuyên mục / tên kênh ngăn bằng "|" ("Sống Chậm Lại | TRIẾT LÝ CUỘC SỐNG" -> "Sống Chậm Lại"): giữ đoạn ĐẦU (tên video thường đứng
    trước), trừ khi đoạn đầu chỉ là nhãn ngắn dưới `NHAN_NGAN_TU` từ ("REVIEW | <tên>") thì giữ đoạn dài nhất. Không có "|" thì trả nguyên."""
    doan = [d.strip(" -–—:·,") for d in _NGAN_HAU_TO.split(tieu_de)]
    doan = [d for d in doan if d]
    if len(doan) < 2:
        return doan[0] if doan else tieu_de
    return doan[0] if len(doan[0].split()) >= NHAN_NGAN_TU else max(doan, key=len)


def so_dong_chu(tieu_de: str, huong: str | None = None) -> tuple:
    """(số dòng chữ, phần chiều cao ảnh tối đa dành cho chữ) theo độ dài tiêu đề và HƯỚNG khung (`huong`: ngang | vuong | doc, None = không biết, coi như ngang).
    Khung ngang: 2 dòng (30% đáy khung), dài hơn `DONG_THU_BA_TREN` ký tự thì 3 dòng (38%); ảnh mẫu của page khác dùng 2 dòng ~25 ký tự mỗi dòng. Khung vuông / dọc hẹp
    hơn nên nhiều dòng hơn (tối đa 4). Tiêu đề chỉ có một từ thì một dòng."""
    if huong in _DONG_THEO_HUONG:
        hai, ba = _DONG_THEO_HUONG[huong]
        dong = 2 if len(tieu_de) <= hai else 3 if len(tieu_de) <= ba else 4
    else:
        dong = 2 if len(tieu_de) <= DONG_THU_BA_TREN else 3
    cao = _PHAN_CAO_CHU.get(huong, _PHAN_CAO_CHU[None])[dong]
    return min(dong, max(1, len(tieu_de.split()))), f"{cao}%"


def chu_tren_anh(tieu_de: str | None) -> tuple:
    """(dòng tiêu đề, số phần hoặc None) mà lời nhờ dặn AI vẽ lên ảnh cho `tieu_de`: tiêu đề có số phần ("Phần 2 - ...") thì dòng tiêu đề chỉ còn tên chung và số phần
    thành nhãn riêng "PHẦN N"; bỏ hậu tố " | <chuyên mục>". ("", None) khi không có tiêu đề. Dùng chung cho lời nhờ vẽ và lời nhờ kiểm."""
    t = chuan_hoa_tieu_de(tieu_de)
    if not t:
        return "", None
    ten, so_phan = chuoi_phan.tach_phan(t)
    co_phan = so_phan is not None and ten != t                # không có số phần, hoặc tiêu đề chỉ gồm "Tập 5" (bỏ số thì hết chữ): giữ cách cũ
    return bo_hau_to(chuan_hoa_tieu_de(ten) if co_phan else t), (so_phan if co_phan else None)


def soan_prompt(tieu_de: str | None = None, kieu: str | None = None, khung: tuple | None = None) -> str:
    """MỘT lời nhờ chuẩn cho mọi thumbnail, hai việc ngang nhau: chữ trên ảnh và ảnh khác ảnh gốc (cho đổi cả nhân vật, trang phục, bối cảnh).
    Không có `tieu_de`: AI viết lại mọi chữ trên ảnh thành tiếng Việt với câu chữ khác bản gốc (ảnh không chữ thì không thêm chữ), kèm quy tắc đổi tệ sang đồng
    (biển giá "3元" thành "11k", không "3 tệ"). Có `tieu_de` (tên tiếng Việt MỚI của video): bỏ hết chữ cũ, chữ duy nhất trên ảnh là tiêu đề đó (bỏ hậu tố " | ..."),
    kiểu chữ học từ page khác, AI tự ngắt dòng. `khung` = (rộng, cao) của ảnh cần ra: chỉ dùng để biết HƯỚNG khung (số dòng chữ, lề an toàn); không truyền thì như khung ngang."""
    ten, so_phan = chu_tren_anh(tieu_de)
    co_phan = so_phan is not None                             # tiêu đề có số phần ("Phần 2 - ..."): dòng tiêu đề chỉ còn tên chung, số phần thành nhãn riêng
    huong = _huong(*khung) if khung and all(khung) else None
    if ten:
        dong, tren = so_dong_chu(ten, huong)
        so_tren = int(tren.rstrip("%"))
        kieu_chu = _kieu_chu(dong, so_tren, huong)
        chu = _chu_tieu_de_phan(ten, so_phan, kieu_chu) if co_phan else _chu_tieu_de(ten, kieu_chu)
        # Chỗ dành cho chữ: CHỈ khi có tiêu đề (chữ do AI vẽ ở đáy khung). Không tiêu đề thì chữ cũ được viết lại ở gần chỗ cũ nên không ép vùng trống.
        mat = 100 - so_tren - (LE_DOC if huong == "doc" else 0)
        cho_chu = f"SAFE AREAS: keep every face in the upper {mat}% of the frame and keep the title area below calmer and darker, with no faces. "
    else:
        chu, cho_chu = _CHU + _GIA, ""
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


def dang_nghi() -> bool:
    """Gemini đang nghỉ vì hết hạn mức tạo ảnh (`gemini_web.con_nghi`) mà không có Meta AI dự phòng: lượt làm mới thumbnail nào lúc này cũng CHẮC CHẮN lỗi cho tới
    khi hết nghỉ. Việc tự động (bù ảnh bìa của quy trình) dùng để đợi thay vì thử rồi tính một lần lỗi; lỗi tạm thời này không phải lỗi của video."""
    return gemini_web.enabled() and gemini_web.con_nghi() > 0 and not meta_san_sang()


def ly_do_doi() -> tuple | None:
    """Vì sao lúc này chưa làm mới thumbnail được (cho "Cần chú ý" nói thành phẩm đang ĐỢI AI, không phải bị bỏ quên): (lý do, lúc hết nghỉ) khi Gemini nghỉ vì
    hết hạn mức (tự hết), (lý do, None) khi chưa có AI nào dùng được (phải có người bật / đăng nhập), None khi dùng được. Chỉ đọc cấu hình."""
    if dang_nghi():
        return "Gemini đang nghỉ vì hết hạn mức tạo ảnh và chưa có Meta AI dự phòng", time.time() + gemini_web.con_nghi()
    if not san_sang():
        return "chưa có AI tạo ảnh nào dùng được (bật Gemini hoặc đăng nhập Meta AI ở trang AI)", None
    return None


# Lỗi TẠM THỜI phía AI tạo ảnh, không phải của video: AI tự báo lỗi máy chủ của nó (Meta "Đã xảy ra lỗi. Vui lòng thử lại.", Gemini "encountering an error"), AI đang
# bận với lượt khác, đang mở cửa sổ đăng nhập (cùng các câu `loi_ai_web._BO_QUA_CAU` dùng để không ghi bảng lỗi AI web), và Meta nhận tin mà không trả lời gì kể cả
# ở đoạn chat mới (`meta_web.MetaKhongPhanHoi`, lỗi #121; câu này VẪN được ghi bảng lỗi). Cố ý KHÔNG gồm "chưa đăng nhập" (phải có người đăng nhập lại) và hết hạn
# mức (đã có `dang_nghi`).
LOI_TAM_THOI = ("lỗi phía máy chủ", "đang bận", "đang mở cửa sổ đăng nhập", "không phản hồi lời nhờ tạo ảnh")


def loi_tam_thoi(thong_bao: str) -> bool:
    """Lỗi làm mới thumbnail `thong_bao` là lỗi tạm thời phía AI (lần sau thử lại thường được). Chỉ xét AI THỬ SAU CÙNG: lỗi ghép "Gemini: ... Meta AI: ..." của
    `lam_moi` thì chỉ xét phần của Meta AI (Gemini bận mà Meta AI lỗi thật thì không phải tạm thời)."""
    phan = str(thong_bao or "").rsplit("Meta AI: ", 1)[-1].lower()
    return any(cau in phan for cau in LOI_TAM_THOI)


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


def loi_khac(kiem: dict) -> list:
    """Các lỗi Claude thấy mà AI vẽ lại có thể sửa: bỏ lỗi "còn dấu lấp lánh AI" (máy gỡ dấu đó, AI tạo ảnh luôn thêm lại)."""
    return [x for x in kiem.get("loi") or [] if x not in (kiem_anh_bia.LOI_CON_LAP_LANH, kiem_anh_bia.LOI_XOA_CHUA_SACH)]


def them_loi_sua(prompt: str, kiem: dict) -> str:
    """Chèn lời dặn sửa của Claude (`kiem_anh_bia.kiem` chưa đạt) vào lời nhờ, ngay trước câu kết, để AI vẽ lại tránh đúng lỗi đó."""
    sua = kiem.get("sua") or "; ".join(loi_khac(kiem))
    dan = (f"CORRECTION: a reviewer rejected your previous attempt at this thumbnail. Fix this in the new image while still following every instruction above: {sua} ")
    return prompt[: -len(_CUOI)] + dan + _CUOI if prompt.endswith(_CUOI) else prompt + dan


class AnhBiaChuaDat(gemini_web.GeminiWebError):
    """Claude kiểm ảnh bìa vẫn thấy chưa đạt sau khi đã nhờ AI vẽ lại (chỉ khi `lam_moi(khi_chua_dat="chan")`). Cùng họ lỗi AI tạo ảnh nên mọi chỗ đang bắt lỗi
    `lam_moi` (công đoạn ảnh bìa lỗi, bù ảnh bìa sau) xử lý như cũ. `kiem`: kết quả kiểm lần cuối."""

    def __init__(self, thong_bao: str, kiem: dict | None = None):
        super().__init__(thong_bao)
        self.kiem = kiem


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


def go_lap_lanh(dst: Path) -> dict:
    """Máy gỡ dấu lấp lánh AI (logo ngôi sao Gemini) mà Claude đã THẤY trên ảnh `dst`: `xoa_logo_gemini.xoa(rong=True)` (ngưỡng nới và dò rộng vì đã biết có
    logo), gỡ được thì ghi đè `dst`. Trả thông tin của `xoa` ({"xoa": bool, ...}); không bao giờ ném lỗi."""
    try:
        from PIL import Image
        from backend.ai.services import xoa_logo_gemini
        with Image.open(dst) as a:
            anh = a.convert("RGB")
        ra, tt = xoa_logo_gemini.xoa(anh, rong=True)
        if tt.get("xoa"):
            ra.save(dst, "JPEG", quality=92)
        return tt
    except Exception as e:
        return {"xoa": False, "ly_do": f"lỗi khi gỡ ({type(e).__name__})"}


def kiem_va_go(dst: Path, ten: str | None, so_phan: int | None) -> dict:
    """Claude kiểm ảnh (`kiem_anh_bia.kiem`); thấy dấu lấp lánh AI thì MÁY gỡ (`go_lap_lanh`) rồi nhờ Claude kiểm lại MỘT lần, KHÔNG nhờ AI vẽ lại vì dấu
    này (09/12/2026, người dùng: "ảnh lấp lánh thì dùng kỹ thuật xoá chứ Gemini không xoá được"). Kiểm lại bị bỏ qua (Claude nghỉ / lỗi) thì giữ kết luận lần
    đầu về các lỗi khác. Vẫn còn dấu (máy không tìm thấy, hoặc gỡ rồi Claude vẫn thấy) thì chưa đạt với lỗi riêng `LOI_CON_LAP_LANH` / `LOI_XOA_CHUA_SACH`.
    Gỡ được thì kết quả có `da_go_lap_lanh` = True."""
    kq = kiem_anh_bia.kiem(dst, ten, so_phan)
    if not kq.get("lap_lanh"):
        return kq
    if not go_lap_lanh(dst).get("xoa"):
        return dict(kq, trang_thai="chua_dat", loi=[*kq["loi"], kiem_anh_bia.LOI_CON_LAP_LANH])
    lai = kiem_anh_bia.kiem(dst, ten, so_phan)
    kq = dict(kq, lap_lanh=False) if lai["trang_thai"] == "bo_qua" else lai
    kq["da_go_lap_lanh"] = True
    if kq.get("lap_lanh"):
        return dict(kq, trang_thai="chua_dat", loi=[*kq["loi"], kiem_anh_bia.LOI_XOA_CHUA_SACH])
    return kq


def _tao(gui: Path, dst: Path, prompt: str, key: str | None) -> tuple:
    """Nhờ AI vẽ: Gemini trước, Meta AI dự phòng. Trả (nguồn "gemini" | "meta", lỗi Gemini khi đã thử Gemini mà phải dùng Meta, hoặc None)."""
    loi_gemini = None
    if gemini_web.enabled():
        try:
            gemini_web.generate_cover(gui, Path(dst), prompt=prompt, key=key)
            return "gemini", None
        except gemini_web.GeminiWebError as e:
            if not meta_san_sang():
                raise
            loi_gemini = str(e)
    if not meta_san_sang():
        raise gemini_web.GeminiWebError(LY_DO_KHONG_CO_AI)
    try:
        meta_web.generate_cover(gui, Path(dst), prompt, key)
    except meta_web.MetaWebError as e:
        raise gemini_web.GeminiWebError((f"Gemini: {loi_gemini}. " if loi_gemini else "") + f"Meta AI: {e}") from None
    return "meta", loi_gemini


def lam_moi(anh_nen: Path, dst: Path, key: str | None = None, anh_goc: Path | None = None, tieu_de: str | None = None, kieu: str | None = None,
            khung: tuple | None = None, khi_chua_dat: str | None = "chan") -> dict:
    """Nhờ AI làm mới `anh_nen` rồi lưu ra `dst` (JPEG) bằng CÙNG MỘT lời nhờ (`soan_prompt`; `tieu_de` = tên tiếng Việt mới của video thì chữ duy nhất trên ảnh là tiêu đề đó). Thử Gemini trước; Gemini chưa bật, hết hạn mức hoặc lỗi thì chuyển sang
    Meta AI (phụ) nếu đã đăng nhập. `anh_goc`: ảnh bìa gốc để đo độ khác (mặc định chính `anh_nen`). `key` (mã mục Kho): lần sau còn lấy được ảnh Gemini bằng
    `gemini_web.check_result` khi lượt treo (Meta AI không có). `khung` = (rộng, cao) của khung hình thành phẩm: AI DỰNG ảnh theo đúng khổ đó, hệ thống không cắt: ảnh nền
    lệch khổ được đặt TRỌN vào khung đúng khổ (nền mờ đệm), lời nhờ thêm `loi_dan_khung` (khổ phải ra, dựng tiếp cảnh cho kín phần đệm); ảnh AI trả về chỉ được kiểm
    (`ep_kho`). Trả {"khac", "con_giong", "nguon": "gemini" | "meta", "ly_do_doi": vì sao không dùng Gemini (khi `nguon` = "meta" mà Gemini đã thử và lỗi), hoặc None,
    "khung_chinh": None | "nen_mo" (AI trả sai khổ hẳn nên ảnh được đặt vào khung trên nền mờ), "kiem": kết quả Claude kiểm lần cuối (`kiem_anh_bia.kiem`) hoặc None khi
    không kiểm, "kiem_lan_dau": kết quả lần đầu khi ảnh đã được vẽ lại theo lời dặn của Claude, hoặc None}.
    `khi_chua_dat`: Claude kiểm thấy chưa đạt cả sau khi vẽ lại thì "chan" ném `AnhBiaChuaDat` (quy trình), "giu" giữ ảnh và báo trong "kiem" (nút ở Kho),
    None = không nhờ Claude kiểm. Claude chưa bật / tắt công tắc kiểm thì không kiểm.
    Ném `gemini_web.GeminiWebError` khi không AI nào tạo được ảnh (người gọi quyết định; KHÔNG có đường làm tại máy)."""
    prompt = soan_prompt(tieu_de, kieu, khung)               # `kieu="ghep"`: `anh_nen` là ảnh ghép nhân vật, không được vẽ lại nhân vật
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
    kiem = lan_dau = None
    try:
        nguon, loi_gemini = _tao(gui, Path(dst), prompt, key)
        if khi_chua_dat and kiem_anh_bia.dang_bat():         # Claude xem ảnh AI vừa vẽ (trước khi ép khổ: nền mờ do máy đặt không phải lỗi của AI)
            ten, so_phan = chu_tren_anh(tieu_de)
            kiem = kiem_va_go(Path(dst), ten or None, so_phan)    # dấu lấp lánh AI: máy gỡ ngay ở đây
            if kiem["trang_thai"] == "chua_dat" and loi_khac(kiem):   # chỉ vẽ lại vì lỗi AI sửa được: còn mỗi dấu lấp lánh thì vẽ lại AI lại thêm dấu
                lan_dau = kiem
                try:
                    nguon, loi_gemini = _tao(gui, Path(dst), them_loi_sua(prompt, kiem), key)
                except gemini_web.GeminiWebError as e:      # vẽ lại lỗi: ảnh lần đầu còn nguyên ở `dst`
                    if khi_chua_dat == "chan":
                        raise AnhBiaChuaDat(f"Claude kiểm ảnh bìa thấy chưa đạt ({'; '.join(kiem['loi'])}) và vẽ lại lỗi: {e}", kiem) from None
                    lan_dau = None
                else:
                    kiem = kiem_va_go(Path(dst), ten or None, so_phan)
            if kiem["trang_thai"] == "chua_dat" and khi_chua_dat == "chan":
                if lan_dau:
                    raise AnhBiaChuaDat(f"Claude kiểm ảnh bìa vẫn thấy chưa đạt sau khi vẽ lại: {'; '.join(kiem['loi'])}", kiem)
                raise AnhBiaChuaDat(f"Claude kiểm ảnh bìa thấy chưa đạt: {'; '.join(kiem['loi'])} (không nhờ AI vẽ lại: AI tạo ảnh luôn thêm dấu này, "
                                    "chỉ máy xoá được)", kiem)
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
            "khung_chinh": khung_chinh, "kiem": kiem, "kiem_lan_dau": lan_dau}
