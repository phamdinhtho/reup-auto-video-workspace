"""Câu lặp LIỀN NHAU trong lời thoại (25/11/2026, người dùng: "vài video có vài đoạn các câu lặp lại khá nhiều", rồi "ngoại trừ các biểu cảm như
ha ha ha ha, thì các câu bình thường không được lặp lại cạnh nhau, giống như biên tập bị lỗi").

Đã đo trên 17 video đã dịch (qua API, không đọc `data/`): 121 cặp dòng lời gốc liền nhau giống hệt, 116 cặp do "lời theo mốc phụ đề in trên hình" (`moc_phu_de`
cắt CÙNG một câu phụ đề thành 2, 3 dòng khi mặt nạ chữ chập chờn), 115 cặp cách nhau không quá 0,7 giây. Bản dịch lặp theo, và AI dịch gặp hai dòng giống nhau
còn dễ dịch LỆCH DÒNG (dòng trước nhận bản dịch của dòng sau, rồi lặp một câu để khớp lại số dòng: video 8d1d0d0f2c75 từ dòng 419).

Module thuần (không import gì của dự án): `gop_cau_lap` gộp lời gốc, `nghi_lech_dong` cho bước dịch biết dòng nào có thể bị lệch."""
import difflib
import re
import unicodedata

GOP_KHE = 2.0        # giây: hai dòng giống nhau cách nhau không quá ngần này là MỘT câu bị cắt đôi, gộp thành một dòng phủ cả hai
BO_KHE = 10.0        # giây: cách nhau tới ngần này vẫn là "cạnh nhau", bỏ dòng sau (gộp thì phụ đề nằm trên màn hình cả lúc không ai nói); xa hơn thì giữ cả hai
GIONG_TOI_THIEU = 0.85   # hai câu từ 4 chữ trở lên giống nhau từ ngần này (difflib) là một câu bị đọc sai vài chữ
CHUA_TOI_THIEU = 0.6     # câu này nằm trọn trong câu kia và dài ít nhất ngần này phần câu kia (OCR rơi mất một, hai chữ: 列阵让 / 列阵让道)
CUA_SO_LECH = 6          # dòng nghi lệch: dòng có bản dịch trùng dòng sau cùng ngần này dòng đứng trước nó (AI dịch lệch rồi mới lặp để khớp lại)

# Tiếng cảm thán: lặp liền nhau là BÌNH THƯỜNG (người dùng: "ngoại trừ các biểu cảm như ha ha ha ha")
_CAM_THAN_HAN = set("哈呵嘿嘻啊呀哎唉嗯哦呃噢喔喂哼呜嗷哇呸嘶咦哟呦嘛啦嗨嘤哈嚯咯呐吖额")
_CAM_THAN_LATIN = re.compile(
    r"(?:ha|he|hi|ho|hu|hê|hô|hơ|hì|hí|hè|hà|há|hừ|hứ|hử|hự|hả|hở|hừm|ừm|ưm|ừ|ư|ờ|ơ|ơi|ôi|ối|ồ|ô|ui|úi|ái|oái|oa|a|á|à|ạ|ê|ầy|ây|"
    r"ah|oh|uh|um|hm+|wow|ow|ouch|yay|eh|ehe)+")


def chuan(chu) -> str:
    """Chữ để so: dựng sẵn dấu (NFC), chữ thường, bỏ dấu câu và khoảng trắng."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", str(chu or "")).lower())


def la_cam_than(chu) -> bool:
    """Cả dòng chỉ là tiếng cảm thán (哈哈哈, 嗯, "Ha ha ha!", "Ừm...", "Ôi!"): được lặp liền nhau."""
    n = chuan(chu)
    if not n:
        return False
    return all(c in _CAM_THAN_HAN for c in n) or bool(_CAM_THAN_LATIN.fullmatch(n))


def giong_nhau(a, b) -> bool:
    """Hai dòng là CÙNG MỘT câu (giống hệt sau khi bỏ dấu câu, hoặc chỉ khác vài chữ do đọc sai / rơi chữ)."""
    x, y = chuan(a), chuan(b)
    if not x or not y:
        return False
    if x == y:
        return True
    ngan, dai = sorted((x, y), key=len)
    if len(ngan) >= 2 and ngan in dai and len(ngan) >= CHUA_TOI_THIEU * len(dai):
        return True
    return len(ngan) >= 4 and difflib.SequenceMatcher(None, x, y).ratio() >= GIONG_TOI_THIEU


def lap_khong_duoc_phep(a, b) -> bool:
    """Hai dòng liền nhau là một câu bình thường bị lặp (cảm thán thì được lặp)."""
    return giong_nhau(a, b) and not (la_cam_than(a) and la_cam_than(b))


def _chon_chu(a: list, b: list) -> str:
    """Chữ giữ lại khi gộp: câu đầy đủ hơn (OCR rơi chữ ở một lần cắt), bằng nhau thì dòng hiện lâu hơn (đọc từ nhiều khung hơn), rồi dòng trước."""
    la, lb = len(chuan(a[2])), len(chuan(b[2]))
    if la != lb:
        return a[2] if la > lb else b[2]
    return b[2] if float(b[1]) > float(a[1]) else a[2]


def gop_cau_lap(cues: list) -> tuple:
    """Lời gốc [[bắt đầu, độ dài, chữ], ...] -> (lời đã gộp, số dòng đã bỏ). Xếp theo mốc giờ (ổn định, như `long_tieng` xếp trước khi dịch) rồi:
    dòng giống dòng ngay trước nó (`lap_khong_duoc_phep`) và cách không quá `GOP_KHE` thì GỘP vào dòng trước (phủ tới hết dòng sau); cách tới `BO_KHE` thì BỎ
    dòng sau; xa hơn thì giữ. Không có gì để gộp thì trả lại đúng các dòng đã xếp.

    Gộp lặp lại tới khi không còn gì để gộp: dòng vừa gộp dài ra / đổi chữ nên có thể lại giống dòng kế. Trước 14/12/2026 chỉ đi một lượt, lần chạy sau gộp
    thêm vài dòng trên lời đã lưu (2631 → 2629), quy trình tưởng lời gốc đã đổi nên bỏ tác vụ đang tạm dừng và dịch lại từ đầu."""
    tong = 0
    while True:
        cues, bo = _gop_mot_luot(cues)
        tong += bo
        if not bo:
            return cues, tong


def _gop_mot_luot(cues: list) -> tuple:
    ds = sorted((list(c) for c in (cues or []) if isinstance(c, (list, tuple)) and len(c) >= 3), key=lambda c: float(c[0]))
    out: list = []
    bo = 0
    for c in ds:
        if out and lap_khong_duoc_phep(out[-1][2], c[2]):
            truoc = out[-1]
            het_truoc = float(truoc[0]) + float(truoc[1])
            khe = float(c[0]) - het_truoc
            if khe <= GOP_KHE:
                het = max(het_truoc, float(c[0]) + float(c[1]))
                truoc[2] = _chon_chu(truoc, c)
                truoc[1] = round(het - float(truoc[0]), 3)
                bo += 1
                continue
            if khe <= BO_KHE:
                bo += 1
                continue
        out.append(c)
    return out, bo


def nghi_lech_dong(nguon: dict, dich: dict, cua_so: int = CUA_SO_LECH) -> set:
    """Các số dòng có thể bị AI dịch LỆCH: {số: câu nguồn}, {số: bản dịch} -> tập số. Dấu hiệu: hai dòng liền nhau có bản dịch giống hệt (không phải cảm thán)
    trong khi câu nguồn KHÁC nhau. AI gộp hay bỏ một dòng rồi đẩy các bản dịch sau lên một số, tới khi lặp một câu để khớp lại (đã gặp ở video 8d1d0d0f2c75 và
    bbbc57fa92cd), nên nghi cả `cua_so` dòng đứng trước chỗ lặp, không chỉ hai dòng lặp."""
    nghi: set = set()
    for s in sorted(dich):
        t = s - 1
        if t not in dich or not dich[s] or not dich[t]:
            continue
        if chuan(dich[s]) != chuan(dich[t]) or la_cam_than(dich[s]):
            continue
        if giong_nhau(nguon.get(s, ""), nguon.get(t, "")):
            continue                                   # nguồn cũng là một câu: bản dịch giống nhau là đúng
        nghi.update(k for k in range(s - cua_so, s + 1) if k in dich)
    return nghi
