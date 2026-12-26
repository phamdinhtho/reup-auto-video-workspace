"""Chỉnh mốc giờ lời gốc Meta AI theo PHỤ ĐỀ CỨNG đọc tại máy bằng RapidOCR (15/11/2026).

Vì sao (người dùng, video Bilibili "落魄维修大神 ... (2/2)" dài 1:14:42): Meta AI chép ĐÚNG chữ nhưng mốc giờ trôi dần, dòng cuối ghi 1:20:36 dù
video chỉ dài 1:14:42, nên lớp đánh giá độ phủ (`do_phu_loi`) bác bỏ cả câu trả lời và lồng tiếng sẽ lệch cả phút ở nửa sau. Đã đo bằng chính file này
(126 mốc neo phụ đề / dòng Meta): lệch ~0 (±3 giây) tới giây thật ~1864 rồi tăng theo BẬC +21, +55, +78, +100, +170, +200, +240, +340, +397 giây, mỗi
bậc nằm ở chỗ Meta để trống lâu hoặc có thoại tiếng Anh dài; trong một cảnh tiếng Trung độ lệch gần như không đổi. Ghim theo sóng âm
(`moc_giong_noi`, cửa sổ ±1,1 giây) không sửa nổi lệch cỡ phút, và video có nhạc nền liên tục thì sóng âm không phân biệt được lời với nhạc.

Cách làm (chỉ dùng được khi video có phụ đề cứng; không có thì không đổi gì):
1. `doc_khung` (chạy NỀN bằng `bat_dau_doc` trong lúc chờ Meta AI trả lời nên gần như không thêm thời gian): ffmpeg chỉ giải mã khung THEN CHỐT
   (`-skip_frame nokey`) cách nhau ít nhất `KHOANG_LAY_MAU` giây, cắt dải đáy `DAI_DUOI`, RapidOCR từng dải. Đã đo trên video 1:14:42 (1920x1078,
   khung then chốt mỗi 10 giây): 448 khung lấy ra trong 9,5 giây, OCR 269 giây (~0,6 giây mỗi dải 1920x215).
2. `ghep_neo`: chữ Hán của từng dải so với chữ Hán của từng dòng Meta (chuỗi chung dài nhất), rồi quy hoạch động chọn dãy cặp (giờ thật, mốc Meta) có mốc
   Meta không giảm và độ lệch đổi êm. Thoại tiếng Anh (phụ đề là bản dịch tiếng Trung) không ghép được, phần đó nội suy từ hai mốc neo hai bên.
3. `chinh_moc`: độ lệch của từng mốc neo = trung vị trượt + `BU_GIUA_CAU` (khung lấy mẫu rơi vào GIỮA câu nên mốc neo luôn sớm hơn lúc câu bắt đầu); giữa
   hai mốc neo, lệch đổi ít thì nội suy theo mốc Meta, đổi nhiều thì dồn vào các KHOẢNG TRỐNG dài giữa các dòng Meta (nơi bậc nhảy thật sự nằm).
Chỉ áp cho câu trả lời ĐẦU của Meta AI (`phu_de_meta.run`); dòng viết tiếp do `do_phu_loi` hỏi theo khoảng giờ thật nên không chỉnh.
Tắt bằng `META_CHINH_GIO_OCR=0`. Không có RapidOCR/ffmpeg hay lỗi bất kỳ thì giữ nguyên mốc Meta (không bao giờ làm hỏng nguồn Meta AI)."""

import difflib
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from backend.shared.constants.cau_hinh import FFMPEG

KHOANG_LAY_MAU = 7.0         # giây tối thiểu giữa hai khung then chốt được lấy (video Bilibili đo được khung then chốt mỗi 10 giây nên thực tế là 10)
SO_KHUNG_TOI_DA = 900        # video rất dài thì giãn khoảng lấy mẫu cho khỏi quá ~9 phút OCR
DAI_DUOI = 0.2               # dải đáy khung hình được OCR (phụ đề của video đã đo nằm ở 90 đến 96% chiều cao)
DIEM_TOI_THIEU = 0.55        # độ tin của RapidOCR tối thiểu cho một dòng chữ
CAO_CHU_TI_LE = 0.11         # chữ thấp hơn chừng này phần chiều cao dải là chữ nhỏ (logo, biển hiệu), không phải phụ đề
CHU_TOI_THIEU = 4            # dòng phụ đề / dòng Meta phải có ít nhất chừng này chữ Hán mới đem ghép
NEO_TOI_THIEU = 8            # ít mốc neo hơn chừng này thì coi như video không có phụ đề cứng: không chỉnh
BU_GIUA_CAU = 2.0            # khung lấy mẫu rơi vào giữa câu: trung vị lệch đo được ở đoạn Meta đúng giờ là -2 giây
LECH_NHO = 3.0               # độ lệch (và thay đổi độ lệch) dưới chừng này giây coi là 0: mốc Meta vốn chỉ chính xác ~1 giây, để bước ghim sóng âm lo
KHE_GIU = 2.0                # khi dồn bậc nhảy vào khoảng trống, mỗi khoảng trống giữ lại ít nhất chừng này giây
PHAT_DOI_LECH = 0.25         # điểm phạt mỗi giây độ lệch thay đổi giữa hai mốc neo (quy hoạch động)
LECH_TANG_TOI_DA = 900.0     # độ lệch tăng quá chừng này giữa hai mốc neo liền nhau là ghép nhầm
CHO_DOC_TOI_DA = 1800        # giây tối đa chờ đọc khung xong sau khi Meta AI đã trả lời
CJK = re.compile(r"[一-鿿]")


def bat() -> bool:
    return os.environ.get("META_CHINH_GIO_OCR", "1") != "0"


def co_the() -> bool:
    try:
        import rapidocr  # noqa: F401
    except Exception:
        return False
    return bool(FFMPEG)


def chu_han(s: str) -> str:
    return "".join(CJK.findall(s or ""))


_may = None
_khoa_may = threading.Lock()


def _ocr():
    global _may
    with _khoa_may:
        if _may is None:
            from rapidocr import RapidOCR   # nhập muộn: nặng, và là thư viện tuỳ chọn
            _may = RapidOCR(params={"Det.limit_type": "max", "Det.limit_side_len": 1920, "Global.log_level": "error"})
        return _may


def doc_khung(video: str, tong: float | None = None, dung: threading.Event | None = None) -> list:
    """[(giây thật, [chữ Hán của từng dòng phụ đề])] của các khung then chốt có chữ ở dải đáy. Lỗi hay bị dừng thì trả những gì đã đọc (có thể rỗng)."""
    khoang = max(KHOANG_LAY_MAU, (float(tong or 0) / SO_KHUNG_TOI_DA) if tong else 0.0)
    tam = Path(tempfile.mkdtemp(prefix="chinh-gio-"))
    try:
        loc = (f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{khoang:g})',"
               f"crop=iw:ih*{DAI_DUOI:g}:0:ih*{1 - DAI_DUOI:g},showinfo")
        lenh = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-skip_frame", "nokey", "-i", str(video), "-vf", loc,
                "-fps_mode", "vfr", "-q:v", "2", str(tam / "%05d.jpg")]
        r = subprocess.run(lenh, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
        gio = [float(x) for x in re.findall(r"pts_time:([0-9.]+)", r.stderr or "")]
        tep = sorted(tam.glob("*.jpg"))
        if r.returncode != 0 or not tep or len(gio) != len(tep):
            return []
        from PIL import Image
        with Image.open(tep[0]) as anh:
            cao_dai = float(anh.size[1])                      # mọi dải cùng cỡ
        may = _ocr()
        ra = []
        for t, f in zip(gio, tep):
            if dung is not None and dung.is_set():
                break
            kq = may(str(f))
            if kq is None or kq.boxes is None or kq.txts is None:
                continue
            cac = []
            for hop, chu, diem in zip(kq.boxes, kq.txts, kq.scores):
                ys = [p[1] for p in hop]
                if diem < DIEM_TOI_THIEU or (max(ys) - min(ys)) < CAO_CHU_TI_LE * cao_dai:
                    continue
                c = chu_han(chu)
                if len(c) >= CHU_TOI_THIEU:
                    cac.append(c)
            if cac:
                ra.append((t, cac))
        return ra
    except Exception:
        return []
    finally:
        shutil.rmtree(tam, ignore_errors=True)


class DocNen:
    """Đọc khung ở một luồng nền (bắt đầu ngay khi gửi video cho Meta AI). `ket_qua` chờ xong; `dung` báo luồng dừng sớm (lỗi, huỷ)."""

    def __init__(self, video: str, tong: float | None = None):
        self._dung = threading.Event()
        self._xong = threading.Event()
        self._kq: list = []

        def chay():
            try:
                self._kq = doc_khung(video, tong, self._dung)
            finally:
                self._xong.set()
        threading.Thread(target=chay, name="chinh-gio-ocr", daemon=True).start()

    def ket_qua(self, cho: float = CHO_DOC_TOI_DA, kiem_tra_huy=None) -> list:
        het = cho
        while not self._xong.wait(1.0):
            if kiem_tra_huy:
                kiem_tra_huy()
            het -= 1.0
            if het <= 0:
                return []
        return self._kq

    def dung(self) -> None:
        self._dung.set()


def bat_dau_doc(video: str, tong: float | None = None) -> DocNen | None:
    return DocNen(video, tong) if bat() and co_the() else None


def ghep_neo(khung: list, dong: list, vi_tri_chu: int = 1) -> list:
    """[(giây thật, mốc Meta)] từ `khung` của `doc_khung` và `dong` (tuple có giây ở [0], chữ ở [vi_tri_chu]): mỗi dòng phụ đề ghép với dòng Meta có chuỗi
    chữ Hán chung dài nhất (đủ dài), rồi chọn dãy nhất quán (mốc Meta không giảm, độ lệch đổi êm) bằng quy hoạch động."""
    meta = [(float(d[0]), chu_han(d[vi_tri_chu])) for d in dong]
    meta = [(s, c) for s, c in meta if len(c) >= CHU_TOI_THIEU]
    ung = []
    for t, cac in khung:
        for S in cac:
            for s, C in meta:
                m = difflib.SequenceMatcher(None, S, C, autojunk=False).find_longest_match(0, len(S), 0, len(C))
                if m.size >= min(5, len(S)) and m.size >= 0.6 * min(len(S), 12):
                    ung.append((float(t), s, m.size))
    if not ung:
        return []
    ung.sort()
    n = len(ung)
    tot, truoc = [0.0] * n, [-1] * n
    for b in range(n):
        tb, sb, kb = ung[b]
        tot[b] = float(kb)
        for a in range(b):
            ta, sa, _ka = ung[a]
            if tb - ta < 3.0 or sb < sa - 1.0:
                continue
            dd = (sb - tb) - (sa - ta)
            # Lệch TĂNG = Meta để trống thêm: bao nhiêu cũng có thể (đã đo bậc +38 giây trong 20 giây thật), chỉ bị phạt điểm. Lệch GIẢM = Meta nén thời gian: hiếm và nhỏ.
            if dd > LECH_TANG_TOI_DA or -dd > 30.0 + 0.5 * (tb - ta):
                continue
            v = tot[a] + kb - PHAT_DOI_LECH * abs(dd)
            if v > tot[b]:
                tot[b], truoc[b] = v, a
    k = max(range(n), key=lambda i: tot[i])
    chuoi = []
    while k != -1:
        chuoi.append(ung[k][:2])
        k = truoc[k]
    return chuoi[::-1]


def _do_lech(neo: list) -> list:
    """Độ lệch (mốc Meta - giờ thật) đã làm mượt cho từng mốc neo: trung vị của 3 mốc liền nhau (bỏ một mốc lạc; cửa sổ 5 mốc từng kéo mốc ĐẦU của
    một bậc nhảy về mức cũ làm 3 chỗ chuyển bậc trễ 5 đến 9 giây trên video đã đo)."""
    d = [s - t for t, s in neo]
    ra = []
    for k in range(len(d)):
        cua = sorted(d[max(0, k - 1):k + 2])
        v = cua[len(cua) // 2] + BU_GIUA_CAU
        ra.append(0.0 if abs(v) < LECH_NHO else round(v, 3))
    return ra


def _lech_giua(stamps: list, sa: float, sb: float, da: float, db: float) -> list:
    """Độ lệch cho các mốc Meta `stamps` (đã sắp, nằm trong [sa, sb)) khi độ lệch đổi từ `da` (tại sa) sang `db` (tại sb)."""
    dd = db - da
    if not stamps:
        return []
    if abs(dd) < LECH_NHO or sb <= sa:
        return [da + dd * ((s - sa) / (sb - sa) if sb > sa else 0.0) for s in stamps]
    diem = [sa, *stamps, sb]
    khe = [diem[i + 1] - diem[i] for i in range(len(diem) - 1)]
    cho = [max(0.0, g - KHE_GIU) for g in khe]            # mỗi khoảng trống co được tối đa chừng này (khi độ lệch TĂNG thì khoảng trống thật ngắn lại)
    if sum(cho) <= 0 or (dd > 0 and dd > sum(cho)):
        phan = [abs(dd) * g / (sum(khe) or 1.0) for g in khe]          # không đủ khoảng trống để dồn: chia đều theo mốc Meta
    else:
        phan = _chia_vao_khe(abs(dd), cho, gioi_han=dd > 0)
    ra, cong = [], 0.0
    for i in range(len(stamps)):
        cong += phan[i]                                   # phần bậc nhảy nằm ở khoảng trống ĐỨNG TRƯỚC dòng i
        ra.append(da + (cong if dd > 0 else -cong))
    return ra


def _chia_vao_khe(x: float, cho: list, gioi_han: bool) -> list:
    """Chia `x` giây cho các khoảng trống theo trọng số BÌNH PHƯƠNG độ dài (bậc nhảy gần như luôn nằm ở khoảng trống dài nhất; chia tuyến tính thì dòng
    đứng trước một khoảng 70 giây vẫn bị dời ~6 giây). `gioi_han`: mỗi khoảng không nhận quá `cho[i]`, phần dư chia tiếp cho các khoảng còn chỗ."""
    phan = [0.0] * len(cho)
    con = x
    mo = [i for i, c in enumerate(cho) if c > 0]
    for _ in range(len(cho) + 1):
        if con <= 1e-9 or not mo:
            break
        tong_w = sum(cho[i] ** 2 for i in mo)
        da_chia = 0.0
        for i in mo:
            a = con * cho[i] ** 2 / tong_w
            if gioi_han:
                a = min(a, cho[i] - phan[i])
            phan[i] += a
            da_chia += a
        con -= da_chia
        if gioi_han:
            mo = [i for i in mo if cho[i] - phan[i] > 1e-9]
    return phan


def chinh_moc(dong: list, neo: list, tong: float | None = None) -> tuple:
    """(dòng với mốc giờ đã chỉnh, đã sắp theo giờ; thông tin). `dong` = tuple có giây ở [0] (giữ nguyên các phần tử khác). Ít hơn `NEO_TOI_THIEU`
    mốc neo thì trả nguyên `dong`."""
    if len(neo) < NEO_TOI_THIEU or not dong:
        return list(dong), {"neo": len(neo), "chinh": False}
    lech = _do_lech(neo)
    moc = [s for _t, s in neo]
    thu_tu = sorted(range(len(dong)), key=lambda i: float(dong[i][0]))
    lech_dong = {}
    i = 0
    while i < len(thu_tu) and float(dong[thu_tu[i]][0]) < moc[0]:
        lech_dong[thu_tu[i]] = lech[0]
        i += 1
    for k in range(len(moc) - 1):
        nhom = []
        while i < len(thu_tu) and float(dong[thu_tu[i]][0]) < moc[k + 1]:
            nhom.append(thu_tu[i])
            i += 1
        for j, v in zip(nhom, _lech_giua([float(dong[j][0]) for j in nhom], moc[k], moc[k + 1], lech[k], lech[k + 1])):
            lech_dong[j] = v
    while i < len(thu_tu):
        lech_dong[thu_tu[i]] = lech[-1]
        i += 1
    ra, truoc = [], -1.0
    for j in thu_tu:
        g = max(0.0, float(dong[j][0]) - lech_dong[j])
        g = max(g, truoc + 0.2) if truoc >= 0 else g      # luôn tăng dần
        if tong:
            g = min(g, float(tong))                       # và không bao giờ nằm sau cuối video
        truoc = g
        ra.append((round(g, 3), *tuple(dong[j])[1:]))
    return ra, {"neo": len(neo), "chinh": True, "lech_cuoi": lech[-1], "lech_lon_nhat": max((abs(x) for x in lech), default=0.0)}
