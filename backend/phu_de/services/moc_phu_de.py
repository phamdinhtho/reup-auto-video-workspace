"""Lời gốc THEO MỐC PHỤ ĐỀ IN TRÊN HÌNH (16/11/2026).

Người dùng: "máy cắt sẵn các phụ đề trên video gốc ở các mili giây nào, rồi gửi kèm trong prompt để Meta AI trả về cho đúng; chỗ nào không nghe được thì bảo Meta AI để
(không xác định), sau đó phần mềm tự cắt khung hình OCR"; khi hỏi lại thì chọn "làm 2 cách, mặc định Meta điền theo mốc".

Vì sao: Meta AI nghe được chữ nhưng mốc giờ không tin được (video 71 phút: một lần trôi tới +6,5 phút, lần sau ghi kiểu phút+giây dính liền), còn lớp độ phủ đo bằng sóng
âm tính nhạc nền là lời. Video có phụ đề cứng thì chính phụ đề cho biết CHÍNH XÁC lúc nào có câu nói.

1. `tim_dai`: tìm dải phụ đề trên các khung then chốt (~10-20 giây cho video 71 phút). Điểm chữ = trắng có viền tối (`mat_na_chu`); điểm sáng ở hơn nửa số khung là chữ
   CỐ ĐỊNH (logo, "内容纯属虚构") nên bỏ; dải = các hàng có chữ thường xuyên nhất; bề ngang = vùng chữ liền quanh giữa khung (phụ đề canh giữa, logo ở góc). Quá ít khung
   có chữ trong dải thì video không có phụ đề cứng (None).
2. `cat_moc`: giải mã MỘT lượt chỉ dải đó, `FPS` khung/giây, đọc từng khung qua ống (không giữ cả video trong RAM). Có chữ khi đủ điểm chữ (trừ điểm cố định và điểm sáng
   liên tục quá `TINH_KHUNG` khung), đổi câu khi mặt nạ chữ đổi nhiều (`DOI_CAU`). Mỗi câu lưu MỘT ảnh (khung nhiều chữ nhất) để OCR khi cần. Đã đo bằng bản thử
   (video 1920x1080, 10 phút đầu, máy i3-10100): giải mã 22x thời gian thực, 247 câu, mốc 0,1 giây, 6 câu gộp nhầm hai câu, 1 cặp cắt thừa.
3. Lấy CHỮ theo mốc (`run`): mặc định Meta AI điền (`CACH_META`): gửi bản nhẹ (hình đen + giọng) cùng danh sách mốc, mỗi tin `LO_MOC` mốc, các lô sau gửi tiếp trong CÙNG
   đoạn chat; Meta trả `số | câu` hoặc `số | (không xác định)`. Số thiếu / không xác định thì OCR ảnh của câu đó. Mỗi lô OCR thử `SO_MAU` câu để đối chiếu: Meta điền lệch
   mốc (đa số mẫu khác hẳn chữ OCR) thì cả lô dùng OCR. Meta lỗi giữa chừng thì các lô còn lại dùng OCR. Cách 2 (`CACH_OCR`): OCR mọi câu tại máy, không cần AI.
   Làm đến đâu lưu đến đó (điểm dừng `DIEM_DUNG`): các mốc đã cắt, chữ từng lô."""

import difflib
import hashlib
import re
import shutil
import subprocess
import uuid
from pathlib import Path

import numpy as np

from backend.ai.services import meta_web
from backend.database.luu_tru import tao_ma_moi
from backend.kho_video.services import kho as lib
from backend.phu_de.services import chinh_gio_ocr
from backend.shared.constants.cau_hinh import FFMPEG, THU_MUC_BIEN_TAP
from backend.shared.tac_vu.co_so_tac_vu import _do_file, _kiem_tra_huy

CACH_META = "meta"
CACH_OCR = "ocr"
DIEM_DUNG = "moc_phu_de"
DIEM_DUNG_THO = "moc_meta_tho"  # câu trả lời thô của Meta từng lô: KHÔNG xoá khi xong (người dùng từng hỏi "Meta AI trả về đúng rồi, bạn có lưu câu trả lời không")
PHIEN_BAN = "v1"              # đổi khi cách cắt mốc đổi: mốc đã lưu theo cách cũ không dùng lại

FPS = 10                      # khung mỗi giây khi cắt mốc: mốc chính xác 0,1 giây
RONG_DO = 480                 # bề rộng khung khi tìm dải
RONG_DAI = 640                # bề rộng dải khi cắt mốc (và ảnh đem OCR)
SANG = 200                    # điểm chữ: cả ba kênh màu từ mức này (chữ trắng)...
TOI = 60                      # ...và có điểm tối (cả ba kênh tới mức này: viền chữ)...
VIEN = 2                      # ...trong vòng chừng này điểm ảnh
CO_DINH_TI_LE = 0.5           # điểm chữ có mặt ở hơn tỉ lệ này các khung then chốt là chữ CỐ ĐỊNH (logo, khẩu hiệu)
HANG_CO_CHU = 0.01            # một hàng có chữ khi số điểm chữ >= tỉ lệ này bề rộng khung
CAO_DAI_TOI_DA = 0.16         # dải phụ đề không cao hơn tỉ lệ này chiều cao khung (đủ cho hai dòng)
LE_DOC = 0.015                # chừa thêm trên dưới dải (tỉ lệ chiều cao)
LE_NGANG = 0.04               # chừa thêm hai bên dải (tỉ lệ bề rộng)
CO_CHU_TI_LE = 0.004          # một khung có chữ khi điểm chữ >= tỉ lệ này diện tích dải
CO_PHU_DE_TI_LE = 0.15        # ít hơn tỉ lệ này khung then chốt có chữ trong dải: video không có phụ đề cứng
DOI_CAU = 0.45                # mặt nạ chữ hai khung liền đổi hơn tỉ lệ này (XOR / OR) là sang câu khác
CAU_NGAN_NHAT = 0.3           # câu ngắn hơn chừng này giây là chớp nháy, bỏ
TINH_KHUNG = 150              # điểm chữ sáng liên tục hơn chừng này khung (15 giây) là chữ cố định xuất hiện giữa video (logo đổi), không tính
LO_MOC = 200                  # số mốc mỗi tin gửi Meta AI (câu trả lời quá dài dễ bị cụt)
SO_MAU = 8                    # số câu mỗi lô OCR thử để đối chiếu với chữ Meta điền
GIONG_MAU = 0.25              # chữ Meta và chữ OCR của cùng một câu giống dưới mức này là KHÁC HẲN (nghe nhầm thường vẫn trùng nửa câu)
LECH_MAU_TI_LE = 0.5          # từ tỉ lệ này số mẫu khác hẳn thì coi như Meta điền lệch mốc cả lô
LAP_TOI_DA = 5                # cùng một chữ OCR ở nhiều hơn chừng này câu (và > 5% số câu) là chữ cố định đọc nhầm, bỏ
KHONG_XAC_DINH = "(không xác định)"
_KXD_RE = re.compile(r"không\s*xác\s*định|unclear|inaudible|unknown|不确定|听不清|无法识别|不清楚|^[?？.…\s-]*$", re.IGNORECASE)
_DONG_RE = re.compile(r"^\s*[#＃]?\s*(\d{1,5})\s*[.)、]?\s*[|｜]\s*(.*?)\s*$")


class KhongCoPhuDe(RuntimeError):
    """Video không có phụ đề in trên hình (hoặc bộ dò không nhận ra kiểu chữ): không lấy lời theo mốc được, quy trình lấy lời cách khác."""


# ---------------------------------------------------------------- đọc khung qua ống


def _doc_du(luong, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        phan = luong.read(n - len(buf))
        if not phan:
            break
        buf += phan
    return bytes(buf)


def _cac_khung(lenh: list, rong: int, cao: int, dung=None):
    """Sinh từng khung RGB (cao x rộng x 3) mà ffmpeg ghi ra ống. `dung()` trả True thì thôi đọc (ffmpeg bị dừng)."""
    p = subprocess.Popen(lenh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    co = rong * cao * 3
    try:
        while True:
            if dung is not None and dung():
                break
            buf = _doc_du(p.stdout, co)
            if len(buf) < co:
                break
            yield np.frombuffer(buf, np.uint8).reshape(cao, rong, 3)
    finally:
        if p.poll() is None:
            p.kill()
        p.stdout.close()
        p.wait()


def _chan(x: float) -> int:
    return max(2, int(round(x / 2.0)) * 2)


def mat_na_chu(anh: np.ndarray) -> np.ndarray:
    """Điểm chữ của một khung RGB: TRẮNG (cả ba kênh >= `SANG`) và có điểm TỐI (viền, <= `TOI`) trong vòng `VIEN` điểm ảnh."""
    sang = (anh >= SANG).all(axis=2)
    toi = (anh <= TOI).all(axis=2)
    gan = toi.copy()
    for d in range(1, VIEN + 1):
        for truc in (0, 1):
            gan |= np.roll(toi, d, axis=truc)
            gan |= np.roll(toi, -d, axis=truc)
    return sang & gan


# ---------------------------------------------------------------- 1. tìm dải phụ đề


def tim_dai(video: str, rong: int, cao: int, tong: float | None = None, dung=None) -> dict | None:
    """{"x0", "x1", "y0", "y1" (tỉ lệ khung), "co_chu" (tỉ lệ khung then chốt có chữ), "co_dinh" (mặt nạ chữ cố định của dải, numpy)} hoặc None khi không có phụ đề cứng."""
    h = _chan(cao * RONG_DO / rong)
    khoang = max(1.0, float(tong or 0) / 300.0)              # tối đa ~300 khung: video dọc 1080x1920 thu về 480x854, 300 mặt nạ ~120 MB
    loc = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{khoang:g})',scale={RONG_DO}:{h},format=rgb24"
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-skip_frame", "nokey", "-i", str(video), "-vf", loc, "-fps_mode", "vfr", "-f", "rawvideo", "-"]
    mn = [mat_na_chu(k) for k in _cac_khung(lenh, RONG_DO, h, dung)]
    if len(mn) < 5:
        return None
    m = np.stack(mn)
    co_dinh = m.mean(axis=0) > CO_DINH_TI_LE
    m &= ~co_dinh
    dem_hang = (m.sum(axis=2) >= HANG_CO_CHU * RONG_DO).sum(axis=0).astype(np.float64)
    cua = max(4, int(CAO_DAI_TOI_DA * h))
    if dem_hang.max() <= 0 or len(dem_hang) < cua:
        return None
    a = int(np.convolve(dem_hang, np.ones(cua), "valid").argmax())
    trong = dem_hang[a:a + cua]
    giu = np.nonzero(trong >= 0.25 * trong.max())[0]
    y0, y1 = max(0.0, (a + giu[0]) / h - LE_DOC), min(1.0, (a + giu[-1] + 1) / h + LE_DOC)
    r0, r1 = int(y0 * h), int(np.ceil(y1 * h))
    dai = m[:, r0:r1, :]
    co_chu = dai.sum(axis=(1, 2)) >= CO_CHU_TI_LE * dai.shape[1] * dai.shape[2]
    if co_chu.mean() < CO_PHU_DE_TI_LE:
        return None
    cot = dai[co_chu].any(axis=1).sum(axis=0).astype(np.float64)        # mỗi cột: số khung có chữ ở cột đó
    nguong, giua = 0.03 * cot.max(), RONG_DO // 2
    tam = giua if cot[giua] >= nguong else int(cot.argmax())
    khe = max(2, int(0.02 * RONG_DO))
    c0 = c1 = tam
    while c0 > 0 and cot[max(0, c0 - khe):c0].max() >= nguong:
        c0 -= 1
    while c1 < RONG_DO - 1 and cot[c1 + 1:c1 + 1 + khe].max() >= nguong:
        c1 += 1
    x0, x1 = max(0.0, c0 / RONG_DO - LE_NGANG), min(1.0, (c1 + 1) / RONG_DO + LE_NGANG)
    return {"x0": round(float(x0), 4), "x1": round(float(x1), 4), "y0": round(float(y0), 4), "y1": round(float(y1), 4), "co_chu": round(float(co_chu.mean()), 3),
            "co_dinh": co_dinh[r0:r1, int(x0 * RONG_DO):int(np.ceil(x1 * RONG_DO))]}


def _kich_thuoc_dai(dai: dict, rong: int, cao: int) -> tuple:
    return RONG_DAI, _chan(RONG_DAI * cao * (dai["y1"] - dai["y0"]) / (rong * (dai["x1"] - dai["x0"])))


def _loc_dai(dai: dict, w: int, h: int) -> str:
    return (f"crop=iw*{dai['x1'] - dai['x0']:.4f}:ih*{dai['y1'] - dai['y0']:.4f}:iw*{dai['x0']:.4f}:ih*{dai['y0']:.4f},"
            f"scale={w}:{h},format=rgb24")


def _co_dinh_theo_dai(dai: dict, w: int, h: int) -> np.ndarray:
    """Mặt nạ chữ cố định (tìm ở `tim_dai`, cỡ `RONG_DO`) phóng về cỡ dải khi cắt mốc, nới thêm một điểm ảnh."""
    cd = dai.get("co_dinh")
    if cd is None or not getattr(cd, "size", 0):
        return np.zeros((h, w), bool)
    ys = np.minimum((np.arange(h) * cd.shape[0] / h).astype(int), cd.shape[0] - 1)
    xs = np.minimum((np.arange(w) * cd.shape[1] / w).astype(int), cd.shape[1] - 1)
    m = cd[ys][:, xs]
    return m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)


# ---------------------------------------------------------------- 2. cắt mốc từng câu


def cat_moc(video: str, rong: int, cao: int, dai: dict, thu_muc, tong: float | None = None, job: dict | None = None) -> list:
    """[{"tu", "den", "anh"}] các câu phụ đề theo thời gian (giây, 1/`FPS` giây một bước), `anh` = ảnh dải lúc câu hiện nhiều chữ nhất (jpg trong `thu_muc`)."""
    from PIL import Image
    w, h = _kich_thuoc_dai(dai, rong, cao)
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video), "-vf", f"fps={FPS}," + _loc_dai(dai, w, h), "-f", "rawvideo", "-"]
    co_dinh = _co_dinh_theo_dai(dai, w, h)
    nguong = CO_CHU_TI_LE * w * h
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    cau: list = []
    lien = np.zeros((h, w), np.uint16)
    truoc = None
    dang = None                                           # câu đang hiện: [khung đầu, khung cuối, số điểm chữ nhiều nhất, ảnh lúc đó]

    def dong_cau():
        bd, kt, _n, anh = dang
        if (kt - bd + 1) / FPS >= CAU_NGAN_NHAT:
            duong = thu_muc / f"moc-{len(cau):05d}.jpg"
            Image.fromarray(anh).save(duong, quality=92)
            cau.append({"tu": round(bd / FPS, 2), "den": round((kt + 1) / FPS, 2), "anh": str(duong)})
    tong_khung = int((tong or 0) * FPS)
    i = -1
    for i, k in enumerate(_cac_khung(lenh, w, h, dung=(lambda: bool(job and job.get("cancel"))))):
        m = mat_na_chu(k) & ~co_dinh
        lien = (lien + 1) * m
        m &= lien <= TINH_KHUNG
        n = int(m.sum())
        co = n >= nguong
        doi = 0.0
        if truoc is not None:
            hop = int((m | truoc).sum())
            doi = int((m ^ truoc).sum()) / hop if hop else 0.0
        if dang is not None and (not co or doi > DOI_CAU):
            dang[1] = i - 1
            dong_cau()
            dang = None
        if co:
            if dang is None:
                dang = [i, i, n, k.copy()]
            elif n > dang[2]:
                dang[2], dang[3] = n, k.copy()
        truoc = m
        if job is not None and i % 200 == 0:
            _kiem_tra_huy(job)
            if tong_khung:
                job["percent"] = round(5.0 + 40.0 * min(1.0, i / tong_khung), 1)
            job["stage"] = f"Đang cắt mốc phụ đề in trên hình: {_gio(i / FPS)} / {_gio(tong or 0)}, {len(cau)} câu"
    if job is not None:
        _kiem_tra_huy(job)
    if dang is not None:
        dang[1] = i
        dong_cau()
    return cau


def anh_moc(video: str, rong: int, cao: int, dai: dict, t: float, duong) -> str | None:
    """Cắt lại ảnh dải phụ đề ở giây `t` (khi ảnh lưu lúc cắt mốc đã mất, ví dụ chạy tiếp sau khi server khởi động lại)."""
    w, h = _kich_thuoc_dai(dai, rong, cao)
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", _loc_dai(dai, w, h).replace(",format=rgb24", ""), str(duong)], capture_output=True, timeout=120)
    return str(duong) if r.returncode == 0 and Path(duong).is_file() else None


def _gio(giay: float) -> str:
    g = int(giay)
    return f"{g // 3600}:{g % 3600 // 60:02d}:{g % 60:02d}" if g >= 3600 else f"{g // 60}:{g % 60:02d}"


# ---------------------------------------------------------------- OCR một câu


_RAC_DAU_CUOI = re.compile(r"^[A-Za-z0-9'\"`.,:;!?_\-]{1,2}(?=[一-鿿])|(?<=[一-鿿])(?:[0-9'\"`.,:;_\-]{1,2}|[A-Za-z]{1,3})$")
_DAU_THUA = re.compile(r"^[，、,。.：:；;\s]+|[，、,：:；;\s]+$")
_LUONG_TU = set("个只天年月日号万千百十块位次岁人件条张斤分秒届集部名层楼")
_CJK = re.compile(r"[一-鿿]")


def _sua_7(chu: str) -> str:
    """Phông phụ đề hay gặp làm RapidOCR đọc "了" thành "7" (video thật 16/11/2026: "为7取水", "吃饱7吧", "东西少7当然分的少", "怪7点"). Đổi "7" ĐỨNG MỘT MÌNH sau
    một chữ Hán (không phải "第") và trước chữ Hán không phải lượng từ, dấu câu hay hết câu; số thật ("17个人", "7个", "第7集") giữ nguyên."""
    ra = list(chu)
    for i, c in enumerate(chu):
        if c != "7":
            continue
        truoc, sau = chu[i - 1] if i else "", chu[i + 1] if i + 1 < len(chu) else ""
        if truoc and _CJK.match(truoc) and truoc != "第" and (not sau or sau in "，。？！、.…" or (_CJK.match(sau) and sau not in _LUONG_TU)):
            ra[i] = "了"
    return "".join(ra)


def lam_sach_ocr(chu: str) -> str:
    """Làm sạch chữ OCR của một câu phụ đề: "7" đọc nhầm thành "了" (`_sua_7`); 1-2 ký tự rác (số, dấu nháy) hay 1-3 chữ Latin dính ở ĐẦU hoặc CUỐI câu do nền
    sau phụ đề (đã gặp: "70而你们呢", "若晴妹做饭辛苦7", "M本就觅食不方便", "不要脸MAN"); dấu phẩy / chấm thừa ở đầu hay cuối câu. Số nằm giữa câu ("市价130万",
    "1/3", "T台") giữ nguyên."""
    s = _sua_7((chu or "").strip())
    for _ in range(2):
        s = _DAU_THUA.sub("", _RAC_DAU_CUOI.sub("", s)).strip()
    return s


def doc_anh(duong) -> str:
    """Chữ của ảnh dải phụ đề (RapidOCR tại máy, phóng gấp đôi cho chữ nhỏ); rỗng nếu không đọc được. Ô chữ không có chữ Hán nào và ngắn (<= 3 ký tự) là rác của nền, bỏ."""
    try:
        from PIL import Image
        with Image.open(duong) as anh:
            anh = anh.convert("RGB")
            anh = anh.resize((anh.width * 2, anh.height * 2))
            kq = chinh_gio_ocr._ocr()(np.asarray(anh))
        cac = [t.strip() for t, d in zip(kq.txts or [], kq.scores or []) if t and t.strip() and d >= chinh_gio_ocr.DIEM_TOI_THIEU]
        cac = [t for t in cac if chinh_gio_ocr.chu_han(t) or len(t) > 3]
        return lam_sach_ocr("".join(cac))
    except Exception:
        return ""


def _bo_chu_lap(chu: dict, so_cau: int) -> dict:
    """Bỏ chữ OCR giống hệt nhau ở quá nhiều câu (chữ cố định lọt vào dải, đọc nhầm thành phụ đề). Trần tính theo TỔNG số câu `so_cau` (không theo số câu đã OCR) để
    câu ngắn hay lặp như "嗯" không bị bỏ khi chỉ vài câu phải OCR."""
    dem: dict = {}
    for c in chu.values():
        if c:
            dem[c] = dem.get(c, 0) + 1
    tran = max(LAP_TOI_DA, int(0.05 * so_cau))
    return {k: ("" if c and dem.get(c, 0) > tran else c) for k, c in chu.items()}


# ---------------------------------------------------------------- 3. Meta AI điền chữ theo mốc


def prompt_moc(cac: list, lang: str | None, ma: str, dau: bool) -> str:
    """Lời nhờ Meta AI điền chữ cho các mốc `cac` = [(số, từ giây, tới giây)]. Không dòng nào của lời nhờ có dạng `số | ...` để trang lặp lại lời nhờ không bị đọc nhầm là câu
    trả lời (cả `_DONG_RE` lẫn `meta_web.parse_lines`); `ma` (ref-...) đánh dấu chỗ bắt đầu câu trả lời của đúng tin này."""
    where = {"zh": "simplified Chinese", "en": "English", "ja": "Japanese", "ko": "Korean"}.get((lang or "").split("-")[0], "the original language")
    if dau:
        mo = ("This video has burned-in subtitles. I already know exactly WHEN each subtitle sentence is on screen; I need WHAT is spoken. Below are numbered time ranges, "
              "in seconds from the very start of the video. ")
    else:
        mo = "Same video, same rules: here are the next numbered time ranges. "
    return (mo + f"For EACH number, write exactly what is spoken during that time range in {where}, exactly as heard; do NOT translate. Answer with ONLY one line per number, "
            f"in the same order, formatted as: number | sentence. If you cannot hear it clearly, write the number, a vertical bar, then {KHONG_XAC_DINH}. "
            f"Do not skip numbers, do not merge numbers, no other text. ({ma})\n" + "\n".join(f"#{n} {a:.1f}s-{b:.1f}s" for n, a, b in cac))


def doc_tra_loi(text: str, so: set) -> dict:
    """{số: chữ, hoặc None nếu Meta ghi không xác định} cho các dòng `số | câu` có số thuộc `so`; số Meta bỏ sót thì không có trong kết quả. Cột thứ ba (nếu Meta tự dịch) bị bỏ."""
    ra: dict = {}
    for ln in (text or "").splitlines():
        m = _DONG_RE.match(ln)
        if not m:
            continue
        n = int(m.group(1))
        if n not in so or n in ra:
            continue
        chu = re.split(r"\s*[|｜]\s*", m.group(2))[0].strip().strip("*`").strip()
        ra[n] = None if _KXD_RE.search(chu) else chu
    return ra


def _giong(a: str, b: str) -> float:
    a, b = chinh_gio_ocr.chu_han(a), chinh_gio_ocr.chu_han(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _meta_lech(meta: dict, ocr_mau: dict) -> bool:
    """Meta điền lệch mốc cả lô: đa số mẫu (OCR đọc được, Meta có chữ) khác hẳn chữ OCR."""
    cap = [(meta[n], c) for n, c in ocr_mau.items() if c and len(chinh_gio_ocr.chu_han(c)) >= 2 and meta.get(n)]
    if len(cap) < 3:
        return False
    khac = sum(1 for m, c in cap if _giong(m, c) < GIONG_MAU)
    return khac >= LECH_MAU_TI_LE * len(cap)


# ---------------------------------------------------------------- chạy


def _khoa(item: dict, tong: float) -> str:
    return f"{item.get('size')}|{round(float(tong or 0))}|{PHIEN_BAN}|{hashlib.sha1(prompt_moc([], 'x', '', True).encode()).hexdigest()[:8]}"


def run(job: dict, item: dict, lang: str | None, cach: str = CACH_META) -> dict:
    """Lời gốc theo mốc phụ đề in trên hình: {lang, cues, by ("moc:meta" | "moc:ocr"), ghi_chu}. LƯU lời gốc khi xong. Ném `KhongCoPhuDe` khi video không có phụ đề cứng."""
    ma = item["id"]
    video = str(lib.source_path(ma)[0])
    info = _do_file(video)
    rong, cao, tong = info.get("width"), info.get("height"), float(info.get("duration") or 0)
    if not (rong and cao and tong):
        raise KhongCoPhuDe("Không đọc được kích thước hay thời lượng video để tìm phụ đề in trên hình.")
    work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
    work.mkdir(parents=True, exist_ok=True)
    try:
        job["stage"], job["percent"] = "Đang tìm dải phụ đề in trên hình...", 2.0
        dai = tim_dai(video, rong, cao, tong, dung=lambda: bool(job.get("cancel")))
        _kiem_tra_huy(job)
        if dai is None:
            raise KhongCoPhuDe("Không thấy phụ đề in trên hình (chữ trắng viền tối) đủ thường xuyên")
        khoa = _khoa(item, tong) + f"|{dai['x0']}|{dai['x1']}|{dai['y0']}|{dai['y1']}"
        ck = lib.get_checkpoint(ma, DIEM_DUNG, khoa)
        if ck.get("moc"):
            cau = [{"tu": a, "den": b, "anh": None} for a, b in ck["moc"]]
            job["stage"] = f"Dùng {len(cau)} mốc phụ đề đã cắt ở lần chạy trước"
        else:
            cau = cat_moc(video, rong, cao, dai, work / "anh", tong, job)
            lib.save_checkpoint(ma, DIEM_DUNG, khoa, {"moc": [[c["tu"], c["den"]] for c in cau]})
        if not cau:
            raise KhongCoPhuDe("Có dải chữ nhưng không cắt được câu phụ đề nào")
        ocr_cache: dict = {}

        def ocr(i: int) -> str:
            if i not in ocr_cache:
                duong = cau[i].get("anh") or anh_moc(video, rong, cao, dai, (cau[i]["tu"] + cau[i]["den"]) / 2, work / f"lai-{i:05d}.jpg")
                ocr_cache[i] = doc_anh(duong) if duong else ""
            return ocr_cache[i]
        ghi_chu: list = []
        if cach == CACH_META:
            chu = _meta_dien(job, item, cau, lang, tong, ocr, ma, khoa, ck, work, ghi_chu)
        else:
            chu = {}
            for i in range(len(cau)):
                if i % 50 == 0:
                    _kiem_tra_huy(job)
                    job["stage"], job["percent"] = f"Đang đọc chữ phụ đề tại máy: {i}/{len(cau)} câu", round(45.0 + 50.0 * i / len(cau), 1)
                chu[i] = ocr(i)
            job["stage"] = f"Đang đọc chữ phụ đề tại máy: {len(cau)}/{len(cau)} câu"
        job["stage"] = "Đang bỏ chữ đọc nhầm lặp lại và lưu lời gốc..."
        chu = {**chu, **_bo_chu_lap({i: c for i, c in chu.items() if i in ocr_cache and c == ocr_cache[i]}, len(cau))}
        cues = [[c["tu"], round(max(0.3, c["den"] - c["tu"]), 3), chu[i]] for i, c in enumerate(cau) if chu.get(i)]
        if not cues:
            raise RuntimeError("Cắt được mốc phụ đề nhưng không lấy được chữ của câu nào.")
        by = f"moc:{cach}"
        lib.save_cues(ma, lang, cues, by=by)
        lib.clear_checkpoint(ma, DIEM_DUNG)
        bo = len(cau) - len(cues)
        ghi_chu.insert(0, f"{len(cau)} câu phụ đề" + (f", bỏ {bo} câu không có chữ" if bo else ""))
        job["ghi_chu_moc"] = "; ".join(ghi_chu)                   # đường chạy tay (`_run_transcript_job`) không ghi bước con: đưa ghi chú vào kết quả tác vụ
        return {"lang": lang, "cues": cues, "by": by, "ghi_chu": job["ghi_chu_moc"]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _chu_doi_chieu(k: int, so_lo: int, so_mau: int, co_chu: int, co_lo: int, so_lech: int) -> str:
    """Chữ tiến độ lúc máy kiểm câu trả lời của lô `k`. Phần thay đổi chỉ là SỐ nên mọi lô là MỘT giai đoạn ở trang Kết quả (xem `long_tieng._khoa_giai_doan`)."""
    return (f"Đối chiếu chữ Meta AI với {so_mau} câu mẫu máy tự đọc: lô {k + 1}/{so_lo} · Meta điền {co_chu}/{co_lo} câu · {so_lech} lô lệch mốc")


def _chu_doc_lai(dem: int, can: int) -> str:
    return f"Máy tự đọc chữ phụ đề cho câu Meta AI không điền được hoặc lô lệch mốc: {dem}/{can} câu"


def _meta_dien(job, item, cau, lang, tong, ocr, ma, khoa, ck, work, ghi_chu) -> dict:
    """{chỉ số câu: chữ} do Meta AI điền theo mốc (lô `LO_MOC`, cùng đoạn chat), chỗ không xác định / bỏ sót / lô lệch mốc / Meta lỗi thì OCR."""
    from backend.phu_de.services import phu_de_meta
    da = {int(k): v for k, v in (ck.get("meta") or {}).items()}     # {chỉ số câu: chữ Meta, hoặc None = không xác định}
    lo_ocr = set(ck.get("lo_ocr") or [])                             # các lô đã quyết định dùng OCR (Meta lệch mốc / lỗi)
    cac_lo = [list(range(s, min(s + LO_MOC, len(cau)))) for s in range(0, len(cau), LO_MOC)]
    nhe, da_gui, loi_meta, so_kxd, so_lech, so_meta = None, False, None, 0, 0, 0
    tho = (lib.get_checkpoint(ma, DIEM_DUNG_THO, khoa).get("lo") or {}) if ck.get("meta") else {}
    for k, lo in enumerate(cac_lo):
        _kiem_tra_huy(job)
        if k in lo_ocr or all(i in da for i in lo):
            continue
        if loi_meta:
            lo_ocr.add(k)
            continue
        nhan_lo = f"Meta AI đang điền chữ theo mốc: lô {k + 1}/{len(cac_lo)}"
        job["stage"], job["percent"] = nhan_lo, round(45.0 + 45.0 * k / len(cac_lo), 1)
        ma_ref = f"ref-{uuid.uuid4().hex[:10]}"
        loi_nho = prompt_moc([(i + 1, cau[i]["tu"], cau[i]["den"]) for i in lo], lang, ma_ref, dau=not da_gui)
        if not da_gui and nhe is None:
            try:
                nhe = phu_de_meta._prepare(item, work, job)
            except RuntimeError as e:                        # không tạo được bản nhẹ (video không có tiếng...): như Meta lỗi, phần còn lại OCR
                _kiem_tra_huy(job)
                loi_meta = f"không tạo được bản nhẹ để gửi: {e}"
                lo_ocr.add(k)
                continue
        try:
            if not da_gui:                                   # tin đầu của lần chạy này: gửi kèm video (chạy tiếp sau khi bị cắt ngang cũng phải gửi lại)
                text = meta_web.ask_video(nhe, loi_nho, job, do_dai=tong)
                da_gui = True
            else:                                            # lô sau: KHÔNG phải nhờ viết tiếp phần thiếu, nên ghi đúng việc đang chờ
                text = meta_web.hoi_tiep(loi_nho, job, do_dai=tong, nhan=nhan_lo)
        except meta_web.MetaWebError as e:
            loi_meta = str(e)
            lo_ocr.add(k)
            continue
        phan = text.rsplit(ma_ref, 1)[-1] if ma_ref in text else text
        tho[str(k)] = phan[:200000]                          # câu trả lời thô của Meta: GIỮ lại (không xoá khi xong) để xem Meta đã trả gì khi kết quả lạ
        lib.save_checkpoint(ma, DIEM_DUNG_THO, khoa, {"lo": tho})
        tl = doc_tra_loi(phan, {i + 1 for i in lo})
        meta = {i: tl[i + 1] for i in lo if (i + 1) in tl}
        co_chu = [i for i in lo if meta.get(i)]
        mau = co_chu[::max(1, len(co_chu) // SO_MAU)][:SO_MAU]
        # Phần máy tự làm sau mỗi câu trả lời (17/11/2026, người dùng: "chưa show phần xử lý hệ thống sau khi Meta trích xuất xong"): đọc vài câu mẫu tại
        # máy để biết Meta có điền đúng mốc không. Cùng một dòng chữ cho mọi lô (chỉ khác số) nên trang Kết quả gộp thành MỘT giai đoạn, kèm số lô lệch.
        job["stage"] = _chu_doi_chieu(k, len(cac_lo), len(mau), len(co_chu), len(lo), so_lech)
        if _meta_lech(meta, {i: ocr(i) for i in mau}):
            lo_ocr.add(k)
            so_lech += 1
        else:
            da.update({i: meta.get(i) for i in lo})       # số Meta bỏ sót = None: OCR như không xác định
        job["stage"] = _chu_doi_chieu(k, len(cac_lo), len(mau), len(co_chu), len(lo), so_lech)
        lib.save_checkpoint(ma, DIEM_DUNG, khoa, {**ck, "moc": [[c["tu"], c["den"]] for c in cau], "meta": {str(i): v for i, v in da.items()}, "lo_ocr": sorted(lo_ocr)})
    chu = {}
    can = sum(1 for k, lo in enumerate(cac_lo) for i in lo if k in lo_ocr or not _DAU_THUA.sub("", da.get(i) or "").strip())
    dem = 0
    for k, lo in enumerate(cac_lo):
        for i in lo:
            meta = _DAU_THUA.sub("", da.get(i) or "").strip() if k not in lo_ocr else ""
            if meta:
                chu[i] = meta
                so_meta += 1
            else:
                if k not in lo_ocr:
                    so_kxd += 1
                if dem % 25 == 0:                            # câu Meta không điền / lô lệch mốc: đọc tại máy (~0,4 giây mỗi câu, cả video có thể ~10 phút)
                    _kiem_tra_huy(job)                       # trước 17/11/2026 vòng này không báo tiến độ và bấm Huỷ cũng không dừng được
                    job["stage"], job["percent"] = _chu_doc_lai(dem, can), round(90.0 + 9.0 * dem / max(1, can), 1)
                dem += 1
                chu[i] = ocr(i)
    if can:
        job["stage"] = _chu_doc_lai(can, can)
    ghi_chu.append(f"Meta AI điền {so_meta}/{len(cau)} câu")
    if so_kxd:
        ghi_chu.append(f"{so_kxd} câu Meta không xác định / bỏ sót: đọc chữ tại máy")
    if so_lech:
        ghi_chu.append(f"{so_lech} lô Meta điền lệch mốc: đọc chữ tại máy")
    if loi_meta:
        ghi_chu.append(f"Meta AI lỗi giữa chừng ({loi_meta[:80]}): phần còn lại đọc chữ tại máy")
    return chu
