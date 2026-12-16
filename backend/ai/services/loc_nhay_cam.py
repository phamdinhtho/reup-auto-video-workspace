"""Lọc từ nhạy cảm với người xem DƯỚI 18 TUỔI trong tiêu đề, mô tả và hashtag (16/12/2026, người dùng: "tạo tiêu đề mô tả và hashtag chú ý
không được có các từ nhạy cảm dưới 18 tuổi").

Hai lớp: lời dặn `QUY_TAC_DUOI_18` / `QUY_TAC_HASHTAG_DUOI_18` nối vào mọi lời nhờ AI viết tên, mô tả, hashtag (`ai/services/dich.py`), và lớp bằng MÃ
ở đây vì AI có lúc không nghe: `tim` tìm từ cấm, `lam_sach` thay bằng từ nhẹ hơn (hoặc bỏ), `hashtag_nhay_cam` cho `dich.clean_hashtags` loại thẻ.
Danh sách chỉ giữ từ RÕ RÀNG nhạy cảm (tình dục, bạo lực ghê rợn, tự tử, ma tuý, cờ bạc, chửi thề); từ phổ biến của phim truyện như "giết", "báo thù",
"ngoại tình" không chặn bằng mã (chặn sẽ cắt nát tiêu đề), chỉ dặn AI viết nhẹ đi.
"""
import re
import unicodedata

# Cụm tiếng Việt (viết thường, có dấu) -> chữ thay khi máy buộc phải sửa ("" = bỏ hẳn). Khớp theo ranh giới từ.
TU_CO_DAU = {
    # tình dục, khoả thân
    "tình dục": "", "quan hệ tình dục": "", "làm tình": "", "ân ái": "", "khiêu dâm": "", "dâm dục": "", "dâm đãng": "",
    "dâm loạn": "", "dâm ô": "", "dâm tặc": "", "bạo dâm": "", "ấu dâm": "", "loạn luân": "", "hiếp dâm": "hãm hại", "cưỡng hiếp": "hãm hại",
    "cưỡng dâm": "hãm hại", "khỏa thân": "", "khoả thân": "", "lõa thể": "", "loã thể": "", "trần truồng": "", "mại dâm": "", "gái gọi": "",
    "gái bán hoa": "", "nhà thổ": "", "lên giường": "", "phim người lớn": "", "phim cấp ba": "", "phim nóng": "", "cảnh nóng": "",
    "ảnh nóng": "", "clip nóng": "", "gợi dục": "", "kích dục": "",
    # bạo lực ghê rợn
    "máu me": "khốc liệt", "đẫm máu": "khốc liệt", "chặt đầu": "trừng trị", "chém đầu": "trừng trị", "phanh thây": "trừng trị",
    "moi ruột": "", "mổ bụng": "", "lột da": "", "ăn thịt người": "", "tra tấn": "hành hạ", "thảm sát": "tấn công",
    "giết người hàng loạt": "gây án liên hoàn",
    # tự tử, tự hại
    "tự tử": "buông xuôi", "tự sát": "buông xuôi", "tự vẫn": "buông xuôi", "quyên sinh": "buông xuôi", "rạch tay": "",
    # ma tuý
    "ma túy": "", "ma tuý": "", "thuốc phiện": "", "cần sa": "", "thuốc lắc": "", "bạch phiến": "",
    # cờ bạc
    "cờ bạc": "sa ngã", "đánh bạc": "sa ngã", "cá độ": "sa ngã", "sòng bạc": "chốn ăn chơi", "nhà cái": "",
    # chửi thề, tục tĩu
    "đụ": "", "địt": "", "đéo": "không", "lồn": "", "cặc": "", "buồi": "", "đĩ": "", "con đĩ": "", "vãi lồn": "", "đm": "", "đcm": "",
    "vcl": "", "vkl": "", "clm": "",
}

# Từ tiếng Anh / ký hiệu (viết thường). Khớp theo ranh giới từ, không phân biệt hoa thường.
TU_TIENG_ANH = ("sex", "sexy", "porn", "porno", "nude", "nudes", "naked", "nsfw", "xxx", "hentai", "fuck", "fucking", "shit", "bitch",
                "suicide", "cocaine", "casino", "gore", "onlyfans", "18+", "r18")

# Hashtag hay viết liền và có thể bỏ dấu: chỉ dò CHUỖI CON với dạng liền đủ dài (dạng ngắn dễ trùng từ thường: "lồn" nằm trong "lồngtiếng",
# "đĩ" trong "đĩa"); dạng ngắn hơn thì chỉ khi cả thẻ đúng bằng nó.
_CHUOI_CON_TOI_THIEU = 6
_TIENG_ANH_CHI_BANG = {"r18"}          # "r18" nằm trong "chapter18": chỉ khi cả thẻ đúng bằng nó


def bo_dau(s: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt (đ -> d)."""
    s = unicodedata.normalize("NFD", str(s or "").lower()).replace("đ", "d")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _chuan(s: str) -> str:
    return unicodedata.normalize("NFC", str(s or "").lower())


def _mau(cum: str) -> re.Pattern:
    return re.compile(r"(?<![\w+])" + re.escape(cum) + r"(?![\w+])", re.IGNORECASE)


# Cụm dài xếp trước để "quan hệ tình dục" được thay cả cụm trước khi "tình dục" khớp.
_MAU_CO_DAU = [(c, _mau(c), thay) for c, thay in sorted(TU_CO_DAU.items(), key=lambda x: -len(x[0]))]
_MAU_TIENG_ANH = [(c, _mau(c)) for c in TU_TIENG_ANH]
_LIEN_CO_DAU = {c.replace(" ", ""): c for c in TU_CO_DAU}
_LIEN_KHONG_DAU = {bo_dau(c).replace(" ", ""): c for c in TU_CO_DAU if " " in c}   # chỉ cụm nhiều từ: một từ bỏ dấu ("dam") trùng quá nhiều


def tim(chu: str) -> list:
    """Các từ nhạy cảm có trong `chu` (theo thứ tự trong danh sách, không trùng). Rỗng = an toàn."""
    s = _chuan(chu)
    if not s.strip():
        return []
    out = [c for c, mau, _ in _MAU_CO_DAU if mau.search(s)]
    out += [c for c, mau in _MAU_TIENG_ANH if mau.search(s)]
    return list(dict.fromkeys(out))


def lam_sach(chu: str, giu_dong: bool = False) -> str:
    """Thay từ nhạy cảm bằng từ nhẹ hơn (hoặc bỏ), rồi dọn khoảng trắng và dấu câu thừa. Chữ không có từ nào thì trả NGUYÊN VĂN."""
    chu = str(chu or "")
    if not tim(chu):
        return chu
    s = unicodedata.normalize("NFC", chu)
    for _c, mau, thay in _MAU_CO_DAU:
        s = mau.sub(thay, s)
    for _c, mau in _MAU_TIENG_ANH:
        s = mau.sub("", s)

    def gon(dong: str) -> str:
        dong = re.sub(r"[ \t]+", " ", dong)
        dong = re.sub(r"\s+([,.;:!?])", r"\1", dong)
        dong = re.sub(r"([,;:])(\s*[,;:])+", r"\1", dong)
        return dong.strip(" ,;:-–—|")
    s = "\n".join(gon(d) for d in s.split("\n")).strip() if giu_dong else gon(" ".join(s.split()))
    if chu.lstrip()[:1].isupper() and s[:1].islower():
        s = s[0].upper() + s[1:]                  # từ thay đứng đầu câu: giữ chữ hoa đầu như bản gốc
    return s


def hashtag_nhay_cam(the: str) -> bool:
    """Hashtag (không có #, có thể viết liền, có hoặc không dấu) có chứa từ nhạy cảm không."""
    t = _chuan(str(the or "").lstrip("#")).replace(" ", "").replace("_", "")
    if not t:
        return False
    k = bo_dau(t)
    for lien in _LIEN_CO_DAU:
        if t == lien or (len(lien) >= _CHUOI_CON_TOI_THIEU and lien in t):
            return True
    for lien in _LIEN_KHONG_DAU:
        if k == lien or (len(lien) >= _CHUOI_CON_TOI_THIEU and lien in k):
            return True
    for c in TU_TIENG_ANH:
        lien = c.replace("+", "")
        if k == lien or (len(lien) >= 3 and c not in _TIENG_ANH_CHI_BANG and lien in k):
            return True
    return False


QUY_TAC_DUOI_18 = (
    " AUDIENCE SAFETY (MANDATORY, overrides any other rule or note): everything you write must be safe for viewers UNDER 18 and must not cause age "
    "restriction on YouTube, Facebook or TikTok, even when the video itself shows such things. Never use sexual or suggestive words (tình dục, "
    "cảnh nóng, khiêu dâm, khỏa thân, lên giường, gợi cảm, 18+...), graphic violence or gore (máu me, đẫm máu, chặt đầu, phanh thây, tra tấn, "
    "thảm sát...), suicide or self-harm (tự tử, tự sát...), drugs (ma túy, cần sa...), gambling (cờ bạc, cá độ...), profanity or vulgar slang, "
    "nor their English equivalents. Mention such plot points only with mild, neutral wording (for example 'hãm hại', 'trừng trị', 'biến cố', "
    "'mối quan hệ', 'sa ngã') and keep the hook gripping without shocking details."
)

QUY_TAC_HASHTAG_DUOI_18 = (
    " Every hashtag must be safe for viewers under 18: no sexual, gore, suicide, drug, gambling or vulgar hashtag (Vietnamese or English)."
)
