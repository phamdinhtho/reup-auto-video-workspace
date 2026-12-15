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


# ---------------------------------------------------------------- chữ NỀN (watermark) lẫn vào phụ đề đọc từ hình (15/12/2026)
# Lỗi thật: video 1/3 "Thân Xác Tự Lành" (fa7329206a1b) có watermark "4K超清漫剧3473 bilibili" chạy ngang dải phụ đề; máy đọc dính nó vào 1640/2629 dòng, mỗi lần
# một kiểu ("…金丹4K超清漫剧3473 iliDili", "…金丹", "…草上473 Dilibili"), nên CÙNG một câu thành 2-3 dòng KHÁC chữ, `gop_cau_lap` không nhận ra (câu thật chỉ
# chiếm 45% dòng dài) và lồng tiếng đọc lặp 110 chỗ. `moc_phu_de._bo_chu_lap` chỉ bỏ dòng GIỐNG HỆT nhau nên không bắt được.
NEN_N = 4                 # độ dài cụm chữ Hán dùng để học chữ nền
NEN_TI_LE = 0.15          # cụm có mặt ở ít nhất ngần này phần số dòng (và `NEN_DONG_TOI_THIEU` dòng) mới là chữ nền; lời thoại thật không lặp một cụm 4 chữ dày như vậy
NEN_DONG_TOI_THIEU = 20
NEN_DAU = 2               # chữ Latin / số tối đa đứng trước lõi chữ nền ("4K")
NEN_DUOI_HAN = 2          # chữ Hán liền nhau tối đa của logo đọc sai ở đuôi chữ nền ("川山")
# SỐ của chữ nền ("3473" của "4K超清漫剧3473 bilibili"): học như chữ nền, rồi làm bằng chứng thứ hai cho mẩu chữ nền bị đọc nhầm tới mức lõi chữ Hán không còn đủ
# chữ nền ("刚有条消息浸剧3473 D", "师兄别告我娘行吗4超有2343", "第一层十年寿元3473 DD"). Dãy số đọc nhầm vẫn nhận nếu chung >= `len - 1` chữ số theo thứ tự.
NEN_SO_MIN = 3            # dãy số ngắn hơn không học (số trong lời thoại: "15", "200")
_DAY_SO = re.compile(r"[0-9]{3,}")
_HAN = re.compile(r"[㐀-鿿豈-﫿]")
_LATIN_SO = re.compile(r"[A-Za-z0-9]")
_RAC_KHAC = set(" \t.·•…,，:：;；!！?？-_~|｜/\\'\"`()（）[]【】<>《》")


def hoc_chu_nen(cac_chu: list) -> str | None:
    """Cụm `NEN_N` chữ Hán xuất hiện ở NHIỀU dòng nhất (mỗi dòng đếm một lần), nếu nó dày tới mức chỉ có thể là chữ in cố định của video (watermark, tên kênh);
    None nếu không có. Cụm toàn tiếng cảm thán ("哈哈哈哈") hay có ít hơn 3 chữ khác nhau thì không tính."""
    dem: dict = {}
    co_chu = 0
    for chu in cac_chu:
        han = "".join(_HAN.findall(str(chu or "")))
        if not han:
            continue
        co_chu += 1
        for k in {han[i:i + NEN_N] for i in range(len(han) - NEN_N + 1)}:
            if len(set(k)) >= 3 and not all(c in _CAM_THAN_HAN for c in k):
                dem[k] = dem.get(k, 0) + 1
    if not dem:
        return None
    cum, so = max(dem.items(), key=lambda kv: (kv[1], kv[0]))
    return cum if so >= max(NEN_DONG_TOI_THIEU, NEN_TI_LE * co_chu) else None


def hoc_so_nen(cac_chu: list) -> str | None:
    """Dãy số (từ `NEN_SO_MIN` chữ số) có mặt ở nhiều dòng nhất, nếu dày như chữ nền (cùng ngưỡng với `hoc_chu_nen`); None nếu không có."""
    dem: dict = {}
    co_chu = 0
    for chu in cac_chu:
        s = str(chu or "")
        if not s.strip():
            continue
        co_chu += 1
        for k in set(_DAY_SO.findall(s)):
            dem[k] = dem.get(k, 0) + 1
    if not dem:
        return None
    so, lan = max(dem.items(), key=lambda kv: (kv[1], kv[0]))
    return so if lan >= max(NEN_DONG_TOI_THIEU, NEN_TI_LE * co_chu) else None


def _chung_dai_nhat(a: str, b: str) -> int:
    """Độ dài dãy con chung dài nhất (giữ thứ tự, không cần liền nhau)."""
    t = [0] * (len(b) + 1)
    for x in a:
        truoc = 0
        for k, y in enumerate(b, 1):
            cu = t[k]
            t[k] = truoc + 1 if x == y else max(t[k], t[k - 1])
            truoc = cu
    return t[-1]


def giong_so_nen(day: str, so_nen: str | None) -> bool:
    """Dãy số `day` có phải số của chữ nền (kể cả đọc nhầm một chữ số, thêm / thiếu tối đa hai chữ số: "2343", "12473", "283474") không. Số trong lời thoại
    ("500", "3000", "1000") không chung đủ chữ số theo thứ tự nên không bị nhận."""
    if not so_nen or not day:
        return False
    if not (len(so_nen) - 1 <= len(day) <= len(so_nen) + 2):
        return False
    return _chung_dai_nhat(day, so_nen) >= max(NEN_SO_MIN, len(so_nen) - 1)


def _la_bien_rac(c: str, chu_nen: set) -> bool:
    """Ký tự ở RANH GIỚI giữa câu thật và mẩu chữ nền phải là chữ của chữ nền, chữ Latin / số hay dấu: nhờ vậy chữ thật đứng sát watermark không bị ăn mất
    ("…金手指4K超清漫剧" giữ "指")."""
    return c in chu_nen or bool(_LATIN_SO.match(c)) or c in _RAC_KHAC


def _la_rac_nen(doan: str, chu_nen: set, so_nen: str | None = None) -> bool:
    """Một đoạn ở ĐẦU hoặc CUỐI câu là mẩu chữ nền, theo đúng hình dạng của nó "4K超清漫剧3473 bilibili":
    - ĐẦU: tối đa `NEN_DAU` chữ Latin / số ("4K") rồi tới chữ Hán; nhiều hơn là có chữ thật lẫn vào ("…都值154K" giữ "15", "我要5颗4K" giữ "5颗");
    - LÕI: dãy chữ Hán liền nhau, mỗi chữ là chữ của chữ nền hoặc chữ máy đọc sai NẰM SÁT chữ nền (漫 → 浸: "超清浸剧"); cần từ 2 chữ nền, chữ đọc sai tối đa
      `max(1, số chữ nền // 2)`. Chữ thật đứng trước chữ nền không lọt vào lõi vì sau nó là "4K" chứ không phải chữ nền ("找个清静处4K超清…" giữ "清静处");
    - ĐUÔI: chữ Latin / số / dấu (phần "3473 bilibili"), lặp lại chữ nền, và cụm tối đa `NEN_DUOI_HAN` chữ Hán nằm sát chữ Latin / số hay chữ nền (logo đọc
      sai: "川D山", "3473川山"). Cụm chữ Hán đứng riêng là câu thật ("超清漫剧3473 bilibili 快走" giữ "快走").
    Không có chữ Hán nào thì là rác khi có từ 3 chữ cái Latin (phần "3473 bilibili" bị đọc rời; chỉ có số thì giữ: "价格是3000").
    Có SỐ của chữ nền (`so_nen`, `giong_so_nen`: kể cả đọc nhầm) là bằng chứng thứ hai, nên nới: đoạn không chữ Hán chứa số đó là rác ("3473 DD"); lõi chỉ cần 1
    chữ nền, chữ đọc sai được nhiều bằng số chữ nền, và được mở đầu bằng MỘT chữ đọc sai đứng ngay trước chữ nền ("消息浸剧3473" bỏ "浸剧", giữ "消息"). Có "4K"
    đứng đầu thì chữ đọc sai cũng được nhiều bằng số chữ nền ("4K超消漫展")."""
    if any(not (_HAN.match(c) or _LATIN_SO.match(c) or c in _RAC_KHAC) for c in doan):
        return False
    co_so = bool(so_nen) and any(giong_so_nen(x, so_nen) for x in _DAY_SO.findall(doan))
    if not _HAN.search(doan):
        return co_so or len(re.findall(r"[A-Za-z]", doan)) >= 3
    n = len(doan)

    def la_latin(c: str) -> bool:
        return c.isascii() and c.isalnum()

    j = 0
    while j < n and not _HAN.match(doan[j]):
        j += 1
    so_dau = sum(1 for c in doan[:j] if la_latin(c))
    if so_dau > NEN_DAU:
        return False
    trong = la = 0
    dau_loi = j
    while j < n and _HAN.match(doan[j]):
        if doan[j] in chu_nen:
            trong += 1
        elif j == dau_loi and not so_dau:
            break                                              # chữ lạ đứng đầu lõi mà trước nó không có "4K": chữ thật ("师兄饶...命清漫剧" giữ "命")
        elif (j > 0 and doan[j - 1] in chu_nen) or (j + 1 < n and doan[j + 1] in chu_nen):
            la += 1
        else:
            break
        j += 1
    if trong < (1 if co_so else 2) or la > (trong if (co_so or so_dau) else max(1, trong // 2)):
        return False
    if trong < 2:
        # Chỉ một chữ nền: chữ thật hay gặp ("清", "超") nên phải chắc hơn. Sau lõi không còn chữ nền nào (không thì chữ nền thật nằm sau, "清毒4K超清漫剧3473"
        # giữ "清毒"), và lõi có dấu đọc sai: "4K" đứng trước ("4超有2343"), một chữ đọc sai sát chữ nền ("清温283474"), hoặc lõi là chữ CUỐI của chữ nền đứng
        # ngay trước số ("…快的剧3473"); "钱货两清3473" giữ "清".
        if any(c in chu_nen for c in doan[j:]):
            return False
        if not (so_dau or la or (isinstance(chu_nen, str) and doan[j - 1] == chu_nen[-1])):
            return False

    def ben_trai(k: int) -> str:
        """Ký tự bên trái cụm chữ Hán; cách bằng khoảng trắng mà bên kia là chữ SỐ thì lấy chữ số ("3473 山山"). Chữ cái thì không: "bilibili 快走" là câu thật."""
        t = k
        while t >= 0 and doan[t] in " \t":
            t -= 1
        return doan[t] if t >= 0 and t != k and doan[t].isdigit() else (doan[k] if k >= 0 else "")
    while j < n:
        if not _HAN.match(doan[j]) or doan[j] in chu_nen:
            j += 1
            continue
        e = j
        while e < n and _HAN.match(doan[e]) and doan[e] not in chu_nen:
            e += 1
        ke = (ben_trai(j - 1), doan[e] if e < n else "")
        if e - j > NEN_DUOI_HAN or not any(la_latin(x) or x in chu_nen for x in ke if x):
            return False
        j = e
    return True


def bo_chu_nen_dong(chu: str, chu_nen: set, so_nen: str | None = None) -> str:
    """Bỏ mẩu chữ nền DÀI NHẤT dính ở cuối rồi ở đầu một dòng (chữ nền nằm giữa câu thì giữ: không chắc đâu là ranh giới). `chu_nen`: chuỗi chữ nền theo
    đúng thứ tự ("超清漫剧", tập chữ cũng được); `so_nen`: số của chữ nền (`hoc_so_nen`), bằng chứng thêm cho mẩu bị đọc nhầm nhiều (`_la_rac_nen`).
    Mẩu ở cuối không bao giờ bắt đầu bằng chữ Hán lạ: "…想死漫剧3473" giữ "死", "…消息浸剧3473" giữ cả "浸" (không phân biệt được với chữ thật)."""
    s = str(chu or "")
    for _ in range(2):
        cuoi = next((p for p in range(len(s)) if _la_bien_rac(s[p], chu_nen) and _la_rac_nen(s[p:], chu_nen, so_nen)), None)
        if cuoi is not None:
            s = s[:cuoi]
        dau = next((p for p in range(len(s), 0, -1) if _la_bien_rac(s[p - 1], chu_nen) and _la_rac_nen(s[:p], chu_nen, so_nen)), None)
        if dau is not None:
            s = s[dau:]
        s = s.strip(" \t,，:：;；|｜-_~")
    return s.strip()


def bo_chu_nen(cues: list) -> tuple:
    """Lời gốc đọc từ hình [[bắt đầu, độ dài, chữ], ...] -> (các dòng đã bỏ chữ nền, {"chu_nen", "sua", "bo"}). Học chữ nền (`hoc_chu_nen`) rồi bỏ mẩu của nó ở
    đầu / cuối từng dòng; dòng chỉ còn rác (không còn chữ Hán, hoặc chữ Latin / số ngắn hơn 4 ký tự) thì bỏ hẳn. Không học được chữ nền thì trả nguyên.
    Chạy lại trên kết quả của chính nó không đổi gì (chữ nền đã thưa đi, không còn học được), nên dùng được cho lời gốc đã lưu."""
    ds = [list(c) for c in (cues or []) if isinstance(c, (list, tuple)) and len(c) >= 3]
    cum = hoc_chu_nen([c[2] for c in ds])
    if not cum:
        return ds, {"chu_nen": None, "so_nen": None, "sua": 0, "bo": 0}
    so = hoc_so_nen([c[2] for c in ds])
    ra, sua, bo = [], 0, 0
    for c in ds:
        moi = bo_chu_nen_dong(c[2], cum, so)
        if moi != c[2] and not _HAN.search(moi) and len(_LATIN_SO.findall(moi)) < 4:
            bo += 1                                            # dòng chỉ là chữ nền (máy đọc watermark khi không có phụ đề): bỏ hẳn
            continue
        if moi != c[2]:
            sua += 1
            c = [c[0], c[1], moi]
        ra.append(c)
    return ra, {"chu_nen": cum, "so_nen": so, "sua": sua, "bo": bo}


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
