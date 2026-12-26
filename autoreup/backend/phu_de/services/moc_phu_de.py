"""Lời gốc THEO MỐC PHỤ ĐỀ IN TRÊN HÌNH (16/11/2026).

Người dùng: "máy cắt sẵn các phụ đề trên video gốc ở các mili giây nào, rồi gửi kèm trong prompt để Meta AI trả về cho đúng; chỗ nào không nghe được thì bảo Meta AI để
(không xác định), sau đó phần mềm tự cắt khung hình OCR"; khi hỏi lại thì chọn "làm 2 cách, mặc định Meta điền theo mốc".

Vì sao: Meta AI nghe được chữ nhưng mốc giờ không tin được (video 71 phút: một lần trôi tới +6,5 phút, lần sau ghi kiểu phút+giây dính liền), còn lớp độ phủ đo bằng sóng
âm tính nhạc nền là lời. Video có phụ đề cứng thì chính phụ đề cho biết CHÍNH XÁC lúc nào có câu nói.

1. `tim_dai`: tìm dải phụ đề trên các khung then chốt (~10-20 giây cho video 71 phút, học cặp màu thêm ~0,1 giây mỗi khung, tối đa 300 khung). Điểm chữ = trắng có viền tối, CỘNG các cặp (màu chữ, màu viền) học được của
   chính video (`mau_chu`, 30/11/2026: chữ trắng viền hồng, chữ vàng viền đen...; trước đó câu khác màu bị bỏ sót, video thật thiếu 68/282 câu); điểm sáng ở hơn nửa
   số khung là chữ CỐ ĐỊNH (logo, "内容纯属虚构") nên bỏ; dải = các hàng có chữ thường xuyên nhất (theo quy tắc cũ trước, để video bộ dò cũ đã nhận giữ đúng dải đó);
   bề ngang = vùng chữ liền quanh giữa khung (phụ đề canh giữa, logo ở góc). Quá ít khung có chữ trong dải thì video không có phụ đề cứng (None).
2. `cat_moc`: giải mã MỘT lượt chỉ dải đó, `FPS` khung/giây, đọc từng khung qua ống (không giữ cả video trong RAM). Có chữ khi đủ điểm chữ (trừ điểm cố định và điểm sáng
   liên tục quá `TINH_KHUNG` khung), đổi câu khi mặt nạ chữ đổi nhiều (`DOI_CAU`). Mỗi câu lưu MỘT ảnh (khung nhiều chữ nhất) để OCR khi cần. Đã đo bằng bản thử
   (video 1920x1080, 10 phút đầu, máy i3-10100): giải mã 22x thời gian thực, 247 câu, mốc 0,1 giây, 6 câu gộp nhầm hai câu, 1 cặp cắt thừa.
   KIỂM CHỖ TRỐNG (`bu_cho_trong`, 30/11/2026): lúc không có câu nào, cứ `BUOC_BU` khung lấy một mẫu dải (bỏ mẫu không có nét tương phản mạnh nào); chỗ trống từ
   `KHOANG_TRONG` giây trở lên thì đọc mẫu bằng OCR đầy đủ (dò vùng chữ + nhận dạng, KHÔNG phụ thuộc màu hay kiểu chữ), thấy chữ thì bù câu. Lưới an toàn cho kiểu chữ
   mà cả quy tắc cũ lẫn cặp học được đều không nhận (chữ không viền, cặp màu quá hiếm để học), mốc chính xác tới `BUOC_BU` / `FPS` giây. Chỉ nhận chữ canh giữa
   khung, video tiếng Trung phải có chữ Hán, chi phí có trần (`MAU_MOI_GIAY`). Đo 30/11/2026: video chữ vàng viền mờ bù 12 câu thật; video đồ ăn bù 1 câu rác
   (biển hiệu) trong 22 giây; video trẻ em không có phụ đề 24 giây, bù 0.
3. Lấy CHỮ theo mốc (`run`), hai cách. `CACH_OCR` (MẶC ĐỊNH từ 20/11/2026, công tắc `moc_ocr` ở `nguon_loi_goc`): máy tự đọc chữ mọi câu, không cần AI. `doc_nhieu`
   cắt dòng chữ bằng mặt nạ chữ rồi chỉ chạy bộ nhận dạng theo lô, khoảng 0,08 giây/câu. `CACH_META`: Meta AI điền. Gửi bản nhẹ (hình đen + giọng) cùng danh sách
   mốc, mỗi tin `LO_MOC` mốc, các lô sau gửi tiếp trong CÙNG đoạn chat; Meta trả `số | câu` hoặc `số | (không xác định)`. Số thiếu / không xác định thì OCR ảnh của câu
   đó. Mỗi lô OCR thử `SO_MAU` câu để đối chiếu: Meta điền lệch mốc (đa số mẫu khác hẳn chữ OCR) thì cả lô dùng OCR. Meta lỗi giữa chừng thì các lô còn lại dùng OCR.
   Hai lần chạy thật Meta điền 0/1476 câu (17/11/2026) và 0/1704 câu (20/11/2026, lệch mốc 8/9 lô): mốc giờ Meta ghi lệch ±1-3 giây, trong khi mỗi câu chỉ dài ~2
   giây, nên mặc định chuyển sang OCR. Làm đến đâu lưu đến đó (điểm dừng `DIEM_DUNG`): các mốc đã cắt, chữ từng lô."""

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
from backend.phu_de.services import chinh_gio_ocr, mau_chu
from backend.shared.constants.cau_hinh import FFMPEG, THU_MUC_BIEN_TAP
from backend.shared.tac_vu.co_so_tac_vu import _do_file, _kiem_tra_huy

CACH_META = "meta"
CACH_OCR = "ocr"
DIEM_DUNG = "moc_phu_de"
DIEM_DUNG_THO = "moc_meta_tho"  # câu trả lời thô của Meta từng lô: KHÔNG xoá khi xong (người dùng từng hỏi "Meta AI trả về đúng rồi, bạn có lưu câu trả lời không")
PHIEN_BAN = "v2"              # đổi khi cách cắt mốc đổi: mốc đã lưu theo cách cũ không dùng lại (v2, 30/11/2026: cặp màu học được + kiểm chỗ trống)

FPS = 10                      # khung mỗi giây khi cắt mốc: mốc chính xác 0,1 giây
RONG_DO = 480                 # bề rộng khung khi tìm dải
RONG_DAI = 640                # bề rộng dải khi cắt mốc (và ảnh đem OCR)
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
KHE_DONG = 3                  # hai hàng có điểm chữ cách nhau hơn chừng này điểm ảnh là hai dòng chữ khác nhau (phụ đề hai dòng)
CAO_DONG_MIN = 6              # cụm hàng thấp hơn chừng này điểm ảnh là vệt mỏng, không phải dòng chữ
LO_DOC = 50                   # số câu mỗi lần gom ảnh đem nhận dạng (giữa hai lần báo tiến độ / kiểm nút Huỷ)
KHOANG_TRONG = 1.5            # kiểm chỗ trống: chỗ không có câu nào dài từ chừng này giây mới đem mẫu đi đọc
BUOC_BU = 5                   # kiểm chỗ trống: cứ chừng này khung (0,5 giây) lấy một mẫu dải lúc không có câu
CACH_CAU = 0.3                # kiểm chỗ trống: chỉ đọc mẫu cách câu đã cắt ít nhất chừng này giây (mép câu chữ còn mờ dần)
NET_MANH = 80                 # mẫu có "nét": hai điểm cách nhau 2 điểm ảnh chênh độ sáng từ mức này (chữ kiểu gì cũng có); mẫu không đủ nét thì khỏi đọc
GIONG_KE = 0.6                # câu bù giống câu liền kề từ mức này là cùng câu (mép câu), bỏ; hai mẫu liền nhau giống nhau từ mức này là cùng một câu
CO_DINH_O_CHU = 0.03          # ô chữ OCR có điểm chữ cố định chiếm hơn tỉ lệ này là logo trong dải, bỏ
LECH_GIUA = 0.12              # kiểm chỗ trống: tâm ô chữ lệch khỏi tâm khung hình quá tỉ lệ này bề rộng khung thì không phải phụ đề (phụ đề canh giữa)
GIONG_HET = 4.0               # kiểm chỗ trống: hai mẫu liền nhau chênh trung bình dưới mức này (thang xám 0..255, ảnh thu nhỏ) là cùng một hình, dùng lại kết quả đọc
MAU_MOI_GIAY = 0.4            # kiểm chỗ trống: đọc tối đa chừng này mẫu mỗi giây video (~0,1 giây một mẫu: tối đa ~4% thời lượng); nhiều hơn thì giãn bước lấy mẫu
MAU_TOI_THIEU = 120           # ...nhưng luôn được đọc ít nhất chừng này mẫu (đo: video trẻ em 12 phút KHÔNG có phụ đề có 1013 mẫu, đọc hết mất 126 giây)
KHONG_XAC_DINH = "(không xác định)"
_KXD_RE = re.compile(r"không\s*xác\s*định|unclear|inaudible|unknown|不确定|听不清|无法识别|不清楚|^[?？.…\s-]*$", re.IGNORECASE)
_DONG_RE = re.compile(r"^\s*[#＃]?\s*(\d{1,5})\s*[.)、]?\s*[|｜]\s*(.*?)\s*$")
# chú thích trên hình mở đầu bằng dấu sao (video thật 30/11/2026: chữ vàng "*被女生拒绝了", "*主动", "*抢" tả hành động, không ai nói): câu bù ở chỗ trống bỏ qua
_CHU_THICH = re.compile(r"^\s*[*＊※]")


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


def mat_na_chu(anh: np.ndarray, cap=()) -> np.ndarray:
    """Điểm chữ của một khung RGB: TRẮNG có viền TỐI (quy tắc cũ), cộng các cặp (màu chữ, màu viền) đã học của video `cap` (`mau_chu`)."""
    return mau_chu.mat_na(anh, cap)


# ---------------------------------------------------------------- 1. tìm dải phụ đề


def _tim_hang(m: np.ndarray, h: int) -> tuple | None:
    """(y0, y1, r0, r1, co_chu): dải hàng có chữ thường xuyên nhất của chồng mặt nạ `m` (đã bỏ chữ cố định), theo tỉ lệ (y) và theo hàng (r), kèm cờ từng khung có
    chữ trong dải; None khi không có hoặc dải có chữ ở quá ít khung (không phải phụ đề)."""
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
    return y0, y1, r0, r1, co_chu


def tim_dai(video: str, rong: int, cao: int, tong: float | None = None, dung=None) -> dict | None:
    """{"x0", "x1", "y0", "y1" (tỉ lệ khung), "co_chu" (tỉ lệ khung then chốt có chữ), "co_dinh" (mặt nạ chữ cố định của dải, numpy), "cap" (các cặp màu học được
    của dải phụ đề: [[ô chữ, ô viền]], `mau_chu`)} hoặc None khi không có phụ đề cứng."""
    h = _chan(cao * RONG_DO / rong)
    hoc = mau_chu.HocCap(h, RONG_DO)                         # tối đa ~300 khung (`mau_chu.KHUNG_TOI_DA`): video dọc 1080x1920 thu về 480x854, ~130 MB
    for k in mau_chu.khung_then_chot(video, RONG_DO, h, tong, dung):
        hoc.them(k)
    if len(hoc) < 5:
        return None
    uv = hoc.ung_vien()

    def chong(cap) -> np.ndarray:
        return np.stack([hoc.mat_na(i, cap) for i in range(len(hoc))])
    m = chong(uv)
    co_dinh = m.mean(axis=0) > CO_DINH_TI_LE
    # Dải theo quy tắc cũ TRƯỚC: video bộ dò cũ đã nhận thì giữ đúng dải đó (cặp lạ tập trung ở chỗ khác như chú thích giữa khung không kéo lệch dải). Không có thì
    # dải theo mọi cặp ứng viên (video không có chữ trắng viền tối nào).
    kq = (_tim_hang(chong(()) & ~co_dinh, h) if uv else None) or _tim_hang(m & ~co_dinh, h)
    if kq is None:
        return None
    cap = hoc.loc(uv, kq[2], kq[3])                           # chỉ giữ cặp màu của dải phụ đề
    m = chong(cap) & ~co_dinh
    y0, y1, r0, r1, co_chu = _tim_hang(m, h) or kq            # dải theo quy tắc cũ cộng cặp đã lọc (câu khác màu có thể lệch dải cũ một chút)
    dai = m[:, r0:r1, :]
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
            "co_dinh": co_dinh[r0:r1, int(x0 * RONG_DO):int(np.ceil(x1 * RONG_DO))], "cap": [[int(a), int(b)] for a, b in cap]}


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


def _co_net(anh: np.ndarray, nguong: float) -> bool:
    """Ảnh dải có đủ nét tương phản mạnh (hai điểm cách nhau 2 điểm ảnh chênh độ sáng >= `NET_MANH`) để có thể có chữ, kiểu chữ gì cũng vậy."""
    L = mau_chu.do_sang(anh)
    return int((np.abs(L[:, 2:] - L[:, :-2]) >= NET_MANH).sum() + (np.abs(L[2:] - L[:-2]) >= NET_MANH).sum()) >= nguong


def cat_moc(video: str, rong: int, cao: int, dai: dict, thu_muc, tong: float | None = None, job: dict | None = None, mau_trong: list | None = None) -> list:
    """[{"tu", "den", "anh"}] các câu phụ đề theo thời gian (giây, 1/`FPS` giây một bước), `anh` = ảnh dải lúc câu hiện nhiều chữ nhất (jpg trong `thu_muc`).
    `mau_trong` (danh sách): thêm (giây, ảnh dải) mỗi `BUOC_BU` khung lúc KHÔNG có câu nào và dải có nét, cho bước kiểm chỗ trống (`bu_cho_trong`)."""
    from PIL import Image
    w, h = _kich_thuoc_dai(dai, rong, cao)
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video), "-vf", f"fps={FPS}," + _loc_dai(dai, w, h), "-f", "rawvideo", "-"]
    cap = dai.get("cap") or ()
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
        m = mat_na_chu(k, cap) & ~co_dinh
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
        elif mau_trong is not None and i % BUOC_BU == 0 and _co_net(k, nguong):
            duong = thu_muc / f"trong-{i:06d}.jpg"
            Image.fromarray(k).save(duong, quality=92)
            mau_trong.append((round(i / FPS, 2), str(duong)))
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
_RAC_SAU_DAU = re.compile(r"(?<=[！？。!?…])\s*(?:[一丨丶丿亅]{1,2}|[A-Za-z0-9'\"`.,:;_\-]{1,2})$")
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
    sau phụ đề (đã gặp: "70而你们呢", "若晴妹做饭辛苦7", "M本就觅食不方便", "不要脸MAN"); 1-2 nét rác ("一") hay ký tự rác SAU dấu câu cuối (20/11/2026: "足矣！一",
    "饱饭哩！V", "分金！7"); dấu phẩy / chấm thừa ở đầu hay cuối câu. Số nằm giữa câu ("市价130万", "1/3", "T台") giữ nguyên."""
    s = _sua_7((chu or "").strip())
    for _ in range(2):
        s = _DAU_THUA.sub("", _RAC_SAU_DAU.sub("", _RAC_DAU_CUOI.sub("", s))).strip()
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


def cat_dong(anh: np.ndarray, co_dinh: np.ndarray | None = None, cap=()) -> list:
    """Ảnh từng DÒNG chữ (RGB, trên xuống dưới) trong một ảnh dải phụ đề. Các hàng có điểm chữ (`mat_na_chu` với các cặp màu `cap` của video, trừ chữ cố định
    `co_dinh` cùng cỡ) gom thành cụm, khe hơn `KHE_DONG` hàng thì sang dòng khác; cụm thấp hơn `CAO_DONG_MIN` là vệt mỏng nên bỏ. Mỗi dòng cắt sát các cột có chữ,
    chừa lề để bộ nhận dạng thấy đủ nét."""
    hh, ww = anh.shape[:2]
    m = mat_na_chu(anh, cap)
    if co_dinh is not None and co_dinh.shape == m.shape:
        m &= ~co_dinh
    co = np.nonzero(m.sum(axis=1) >= 2)[0]
    if co.size == 0:
        return []
    tach = np.nonzero(np.diff(co) > KHE_DONG)[0]
    ra = []
    for y0, y1 in zip(np.r_[co[0], co[tach + 1]], np.r_[co[tach], co[-1]]):
        if y1 - y0 + 1 < CAO_DONG_MIN:
            continue
        cot = np.nonzero(m[y0:y1 + 1].any(axis=0))[0]
        le_y, le_x = max(3, int(y1 - y0) // 4), max(6, int(y1 - y0) // 2)
        ra.append(np.ascontiguousarray(anh[max(0, y0 - le_y):min(hh, y1 + 1 + le_y), max(0, cot[0] - le_x):min(ww, cot[-1] + 1 + le_x)]))
    return ra


def doc_nhieu(cac_duong: list, co_dinh: np.ndarray | None = None, cap=()) -> list:
    """Chữ của nhiều ảnh dải phụ đề, cùng thứ tự (rỗng nếu không đọc được; đường dẫn None thì rỗng). Cách nhanh (20/11/2026): cắt dòng chữ bằng mặt nạ chữ
    (`cat_dong`), rồi CHỈ chạy bộ nhận dạng của RapidOCR theo lô, bỏ bước dò vùng chữ và xoay của `doc_anh`. Đo trên video thật (219 câu, máy đang bận việc khác):
    0,08 giây/câu, `doc_anh` mất 0,81. Chữ khớp `doc_anh` ở 203/219 câu; phần khác phần lớn cách này đúng hơn (`doc_anh` bỏ sót câu ngắn như "走！", đọc "饿死鬼" thành
    "俄死鬼"). Ảnh không cắt được dòng nào hoặc đọc ra rỗng thì đọc lại bằng `doc_anh`: chữ một nét như "一" bị coi là vệt mỏng, hay kiểu chữ không phải trắng viền tối."""
    from PIL import Image
    dong, cua = [], []
    for k, duong in enumerate(cac_duong):
        if not duong:
            continue
        try:
            with Image.open(duong) as anh:
                arr = np.asarray(anh.convert("RGB"))
        except Exception:
            continue
        for d in cat_dong(arr, co_dinh, cap):
            dong.append(d)
            cua.append(k)
    chu = [""] * len(cac_duong)
    if dong:
        try:
            kq = chinh_gio_ocr._ocr().recognize_txt(dong)    # bộ nhận dạng của chính máy OCR dùng chung (nạp một lần), tự chia lô theo tỉ lệ ngang/dọc
            for k, t, d in zip(cua, kq.txts or [], kq.scores or []):
                t = (t or "").strip()
                if t and d >= chinh_gio_ocr.DIEM_TOI_THIEU and (chinh_gio_ocr.chu_han(t) or len(t) > 3):
                    chu[k] += t
        except Exception:
            pass                                             # bộ nhận dạng lỗi: mọi ảnh rơi xuống `doc_anh` bên dưới
    ra = []
    for k, duong in enumerate(cac_duong):
        c = lam_sach_ocr(chu[k])
        ra.append(c if c or not duong else doc_anh(duong))
    return ra


# ---------------------------------------------------------------- kiểm chỗ trống (30/11/2026)


def cho_trong(cau: list, tong: float) -> list:
    """[(từ giây, tới giây)] các khoảng không có câu nào, dài từ `KHOANG_TRONG` giây (kể cả đầu và cuối video)."""
    ra, moc = [], 0.0
    for c in sorted(cau, key=lambda c: c["tu"]):
        if c["tu"] - moc >= KHOANG_TRONG:
            ra.append((moc, float(c["tu"])))
        moc = max(moc, float(c["den"]))
    if tong and float(tong) - moc >= KHOANG_TRONG:
        ra.append((moc, float(tong)))
    return ra


def _doc_mau(duong, co_dinh: np.ndarray | None = None, giua: tuple | None = None) -> str:
    """Chữ của một ảnh dải bằng OCR ĐẦY ĐỦ: dò vùng chữ + nhận dạng, bỏ bước xoay (~80 ms ảnh 640x96, đo trên video thật), KHÔNG phụ thuộc màu hay kiểu chữ. Ô chữ
    có độ tin thấp, ô chữ ngắn không có chữ Hán (rác của nền), ô chữ nằm trên chữ cố định (`co_dinh` cùng cỡ ảnh: logo trong dải) và, khi có `giua` = (cột tâm
    khung hình, độ lệch tối đa) theo điểm ảnh của ảnh dải, ô chữ có tâm lệch khỏi tâm khung hơn mức đó (phụ đề canh giữa; chữ biển hiệu, chữ cảnh nền thì ở đâu
    cũng có, đo trên video đồ ăn thật 30/11/2026) bị bỏ."""
    from PIL import Image
    try:
        with Image.open(duong) as anh:
            arr = np.asarray(anh.convert("RGB"))
        kq = chinh_gio_ocr._ocr()(arr, use_cls=False)
    except Exception:
        return ""
    cac = []
    hop_ds = kq.boxes if getattr(kq, "boxes", None) is not None else [None] * len(kq.txts or ())
    for hop, t, d in zip(hop_ds, kq.txts or (), kq.scores or ()):
        t = (t or "").strip()
        if not t or d < chinh_gio_ocr.DIEM_TOI_THIEU or not (chinh_gio_ocr.chu_han(t) or len(t) > 3):
            continue
        if hop is not None:
            xs, ys = np.asarray(hop)[:, 0], np.asarray(hop)[:, 1]
            if giua is not None and abs(float(xs.mean()) - giua[0]) > giua[1]:
                continue
            x0, x1 = max(0, int(xs.min())), min(arr.shape[1], int(np.ceil(xs.max())))
            y0, y1 = max(0, int(ys.min())), min(arr.shape[0], int(np.ceil(ys.max())))
            if co_dinh is not None and co_dinh.shape == arr.shape[:2] and x1 > x0 and y1 > y0 and co_dinh[y0:y1, x0:x1].mean() > CO_DINH_O_CHU:
                continue
        cac.append(t)
    return lam_sach_ocr("".join(cac))


def _giua_dai(dai: dict, w: int) -> tuple:
    """(cột tâm khung hình, độ lệch tối đa) theo điểm ảnh của ảnh dải rộng `w` (dải cắt từ x0 tới x1 của khung), cho `_doc_mau`."""
    rong = max(1e-6, float(dai["x1"]) - float(dai["x0"]))
    return (0.5 - float(dai["x0"])) / rong * w, LECH_GIUA / rong * w


def _anh_nho(duong):
    """Ảnh thu nhỏ xám của một mẫu (so hai mẫu liền nhau có giống hệt không); None nếu không đọc được."""
    from PIL import Image
    try:
        with Image.open(duong) as anh:
            return np.asarray(anh.convert("L").resize((64, 12)), np.int16)
    except Exception:
        return None


def _giong_chu(a: str, b: str) -> float:
    """Độ giống của hai câu: theo chữ Hán (`_giong`); câu không có chữ Hán thì so cả chuỗi."""
    if chinh_gio_ocr.chu_han(a) or chinh_gio_ocr.chu_han(b):
        return _giong(a, b)
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def bu_cho_trong(cau: list, mau: list, tong: float, co_dinh: np.ndarray | None = None, job: dict | None = None, giua: tuple | None = None,
                 can_chu_han: bool = False) -> list:
    """Câu BÙ ở chỗ trống: [{"tu", "den", "chu"}]. `mau` = [(giây, ảnh dải)] lấy lúc không có câu (`cat_moc(mau_trong=)`). Chỉ đọc (`_doc_mau`, chữ canh giữa theo
    `giua`) mẫu nằm trong chỗ trống dài từ `KHOANG_TRONG` giây và cách câu đã cắt ít nhất `CACH_CAU` giây; mẫu gần như giống hệt mẫu liền trước thì dùng lại kết quả
    đọc (cảnh tĩnh); `can_chu_han` (video tiếng Trung) thì câu không có chữ Hán nào là chữ cảnh nền ("EASY TO BUILD", đồng hồ đếm ngược), bỏ. Các mẫu liền nhau cùng
    chữ gộp thành một câu (lấy lần đọc dài nhất), mốc lệch tối đa nửa bước lấy mẫu và không vượt ra ngoài chỗ trống."""
    khoang = cho_trong(cau, tong)
    buoc = BUOC_BU / FPS
    chon = []
    for t, duong in mau:
        o = next(((a, b) for a, b in khoang if a + CACH_CAU <= t <= b - CACH_CAU), None)
        if o:
            chon.append((t, duong, o))
    toi_da = max(MAU_TOI_THIEU, int(MAU_MOI_GIAY * float(tong or 0)))
    if len(chon) > toi_da:                                # quá nhiều mẫu (video không có phụ đề, cảnh nhiều màu): giãn bước lấy mẫu cho chi phí có trần
        gian = -(-len(chon) // toi_da)
        chon, buoc = chon[::gian], buoc * gian
    ra: list = []
    nhom = None                                           # {"o": chỗ trống, "t0", "t1", "cac": các lần đọc}

    def dong_nhom():
        if nhom:
            a, b = nhom["o"]
            ra.append({"tu": round(max(a, nhom["t0"] - buoc / 2), 2), "den": round(min(b, nhom["t1"] + buoc / 2), 2), "chu": max(nhom["cac"], key=len)})
    truoc = None                                          # (giây, ảnh thu nhỏ, chữ) của mẫu vừa đọc
    for k, (t, duong, o) in enumerate(chon):
        if job is not None and k % 20 == 0:
            _kiem_tra_huy(job)
            job["stage"] = f"Đang kiểm chỗ trống giữa các câu (phụ đề kiểu chữ khác): {k}/{len(chon)} khung"
        nho = _anh_nho(duong)
        if truoc is not None and nho is not None and truoc[1] is not None and t - truoc[0] <= buoc + 0.05 and float(np.abs(nho - truoc[1]).mean()) < GIONG_HET:
            chu = truoc[2]                                # cảnh tĩnh, mẫu giống hệt mẫu trước: khỏi đọc lại
        else:
            chu = _doc_mau(duong, co_dinh, giua)
            if _CHU_THICH.match(chu) or (can_chu_han and not chinh_gio_ocr.chu_han(chu)):
                chu = ""                                  # chú thích trên hình ("*抢", "*主动") / chữ cảnh nền không có chữ Hán: không phải lời nói
        truoc = (t, nho, chu)
        if chu and nhom and nhom["o"] == o and t - nhom["t1"] <= buoc + 0.05 and _giong_chu(chu, nhom["cac"][-1]) >= GIONG_KE:
            nhom["t1"] = t
            nhom["cac"].append(chu)
            continue
        dong_nhom()
        nhom = {"o": o, "t0": t, "t1": t, "cac": [chu]} if chu else None
    dong_nhom()
    if job is not None and chon:
        _kiem_tra_huy(job)
        job["stage"] = f"Đang kiểm chỗ trống giữa các câu (phụ đề kiểu chữ khác): {len(chon)}/{len(chon)} khung, bù {len(ra)} câu"
    return ra


# Chữ phồn thể hay gặp trong lời thoại → giản thể. Bộ nhận dạng đôi khi trả chữ phồn thể cho phụ đề giản thể (video thật 20/11/2026: "四海之內皆兄弟", "不曉得").
# Chỉ gồm chữ KHÔNG dùng trong văn bản giản thể chuẩn; bỏ các chữ hai nghĩa như 乾 (乾隆), 著 (著名), 於 (họ).
_PHON_GIAN = ("們们這这個个來来會会說说時时爲为為为過过還还對对沒没麼么嗎吗裡里裏里後后從从讓让給给開开關关見见現现點点實实進进動动長长問问間间頭头東东"
              "車车門门機机電电話话語语謝谢請请認认識识讀读寫写聽听覺觉學学當当樣样種种經经幾几發发髮发邊边氣气錢钱買买賣卖號号歲岁愛爱親亲媽妈爺爷孫孙"
              "兒儿歡欢樂乐難难興兴隊队傳传帶带張张將将夠够劍剑戰战殺杀險险齊齐處处國国華华漢汉內内兩两萬万與与無无師师曉晓別别鐵铁銀银飯饭餓饿魚鱼雞鸡"
              "鳥鸟馬马龍龙書书條条雙双輕轻歸归應应該该誰谁變变舊旧熱热燈灯風风飛飞業业員员聲声隨随陽阳醫医藥药顏颜願愿題题傷伤價价盡尽圍围團团園园圖图"
              "壞坏場场塊块報报夢梦寶宝擔担斷断換换極极樓楼決决況况淚泪滿满爭争獨独環环產产確确禮礼穩稳窮穷節节紅红級级紙纸線线組组終终結结絕绝綠绿網网"
              "緊紧總总腦脑腳脚舉举蟲虫術术衝冲裝装規规視视觀观計计記记許许論论設设試试課课講讲證证議议負负責责貴贵費费資资賊贼趕赶輸输轉转辦办連连運运"
              "遠远選选錯错閉闭閒闲陣阵陳陈隱隐雖虽離离靜静響响頂顶順顺領领顯显養养驚惊體体鬧闹黃黄吶呐喫吃嘆叹")
_DOI_GIAN = str.maketrans(_PHON_GIAN[0::2], _PHON_GIAN[1::2])
_PHON, _GIAN = set(_PHON_GIAN[0::2]), set(_PHON_GIAN[1::2])


def _ve_gian_the(chu: dict) -> dict:
    """Đổi chữ phồn thể trong bảng `_PHON_GIAN` về giản thể, chỉ khi CẢ VIDEO chủ yếu là giản thể (đếm chữ của bảng ở cả hai dạng). Video phụ đề phồn thể giữ nguyên."""
    phon = sum(1 for c in chu.values() for x in (c or "") if x in _PHON)
    if not phon or phon > sum(1 for c in chu.values() for x in (c or "") if x in _GIAN):
        return chu
    return {k: (c.translate(_DOI_GIAN) if c else c) for k, c in chu.items()}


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


def _khoa_dai(item: dict, tong: float, dai: dict) -> str:
    """Khoá điểm dừng của một lần cắt mốc: video, phiên bản cách cắt, dải phụ đề và các cặp màu học được (đổi một thứ là mốc cũ không dùng lại)."""
    cap = ",".join(f"{a}:{b}" for a, b in dai.get("cap") or ())
    return _khoa(item, tong) + f"|{dai['x0']}|{dai['x1']}|{dai['y0']}|{dai['y1']}|{cap}"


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
            raise KhongCoPhuDe("Không thấy phụ đề in trên hình (chữ có viền) đủ thường xuyên")
        khoa = _khoa_dai(item, tong, dai)
        ck = lib.get_checkpoint(ma, DIEM_DUNG, khoa)
        co_dinh = _co_dinh_theo_dai(dai, *_kich_thuoc_dai(dai, rong, cao))       # cùng cỡ ảnh dải lưu lúc cắt mốc (và ảnh cắt lại bằng `anh_moc`)
        cap = dai.get("cap") or []
        if ck.get("moc") and "bu" in ck:
            cau = [{"tu": a, "den": b, "anh": None} for a, b in ck["moc"]]
            bu = [{"tu": a, "den": b, "chu": c} for a, b, c in ck["bu"]]
            job["stage"] = f"Dùng {len(cau)} mốc phụ đề đã cắt ở lần chạy trước"
        else:
            mau: list = []
            cau = cat_moc(video, rong, cao, dai, work / "anh", tong, job, mau_trong=mau)
            bu = (bu_cho_trong(cau, mau, tong, co_dinh, job, _giua_dai(dai, _kich_thuoc_dai(dai, rong, cao)[0]),
                               can_chu_han=(lang or "").split("-")[0] in ("zh", "yue")) if cau else [])   # cắt mốc + kiểm chỗ trống là MỘT đơn vị lưu (ảnh mẫu không giữ)
            ck = {"moc": [[c["tu"], c["den"]] for c in cau], "bu": [[c["tu"], c["den"], c["chu"]] for c in bu]}
            lib.save_checkpoint(ma, DIEM_DUNG, khoa, ck)
        if not cau:
            raise KhongCoPhuDe("Có dải chữ nhưng không cắt được câu phụ đề nào")
        ocr_cache: dict = {}

        def ocr_lo(cac: list) -> dict:
            """{chỉ số câu: chữ máy tự đọc} cho các câu `cac`, đọc MỘT lượt theo lô (`doc_nhieu`) những câu chưa đọc."""
            moi = [i for i in dict.fromkeys(cac) if i not in ocr_cache]
            if moi:
                duong = [cau[i].get("anh") or anh_moc(video, rong, cao, dai, (cau[i]["tu"] + cau[i]["den"]) / 2, work / f"lai-{i:05d}.jpg") for i in moi]
                ocr_cache.update(zip(moi, doc_nhieu(duong, co_dinh, cap)))
            return {i: ocr_cache[i] for i in cac}
        ghi_chu: list = []
        if cach == CACH_META:
            chu = _meta_dien(job, item, cau, lang, tong, ocr_lo, ma, khoa, ck, work, ghi_chu)
        else:
            chu = {}
            for s in range(0, len(cau), LO_DOC):
                _kiem_tra_huy(job)
                job["stage"], job["percent"] = f"Đang đọc chữ phụ đề tại máy: {s}/{len(cau)} câu", round(45.0 + 50.0 * s / len(cau), 1)
                chu.update(ocr_lo(list(range(s, min(s + LO_DOC, len(cau))))))
            _kiem_tra_huy(job)
            job["stage"] = f"Đang đọc chữ phụ đề tại máy: {len(cau)}/{len(cau)} câu"
        job["stage"] = "Đang bỏ chữ đọc nhầm lặp lại và lưu lời gốc..."
        chu_bu = {("bu", k): c["chu"] for k, c in enumerate(bu)}             # câu bù ở chỗ trống cũng là chữ máy đọc: cùng lọc chữ lặp / phồn thể
        chu = {**chu, **chu_bu}
        chu = {**chu, **_bo_chu_lap({**{i: c for i, c in chu.items() if i in ocr_cache and c == ocr_cache[i]}, **chu_bu}, len(cau) + len(bu))}
        chu = _ve_gian_the(chu)
        cues = [[c["tu"], round(max(0.3, c["den"] - c["tu"]), 3), chu[i]] for i, c in enumerate(cau) if chu.get(i)]
        so_chinh, chinh = len(cues), list(cues)
        for k, c in enumerate(bu):
            t = chu.get(("bu", k))
            if not t or any(_giong_chu(t, x[2]) >= GIONG_KE for x in chinh if x[0] + x[1] >= c["tu"] - 1.0 and x[0] <= c["den"] + 1.0):
                continue                                                      # mép của câu liền kề (chữ còn mờ dần) chứ không phải câu mới
            cues.append([c["tu"], round(max(0.3, c["den"] - c["tu"]), 3), t])
        cues.sort(key=lambda x: x[0])
        if not cues:
            raise RuntimeError("Cắt được mốc phụ đề nhưng không lấy được chữ của câu nào.")
        by = f"moc:{cach}"
        lib.save_cues(ma, lang, cues, by=by)
        lib.clear_checkpoint(ma, DIEM_DUNG)
        bo, them = len(cau) - so_chinh, len(cues) - so_chinh
        ghi_chu.insert(0, f"{len(cau)} câu phụ đề" + (f", bỏ {bo} câu không có chữ" if bo else ""))
        if cap:
            ghi_chu.append(f"nhận thêm {len(cap)} cặp màu chữ/viền ngoài chữ trắng viền đen")
        if them:
            ghi_chu.append(f"bù {them} câu ở chỗ trống giữa các câu (phụ đề kiểu chữ khác, máy tự đọc)")
        job["ghi_chu_moc"] = "; ".join(ghi_chu)                   # đường chạy tay (`_run_transcript_job`) không ghi bước con: đưa ghi chú vào kết quả tác vụ
        return {"lang": lang, "cues": cues, "by": by, "ghi_chu": job["ghi_chu_moc"]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _chu_doi_chieu(k: int, so_lo: int, so_mau: int, co_chu: int, co_lo: int, so_lech: int) -> str:
    """Chữ tiến độ lúc máy kiểm câu trả lời của lô `k`. Phần thay đổi chỉ là SỐ nên mọi lô là MỘT giai đoạn ở trang Kết quả (xem `long_tieng._khoa_giai_doan`)."""
    return (f"Đối chiếu chữ Meta AI với {so_mau} câu mẫu máy tự đọc: lô {k + 1}/{so_lo} · Meta điền {co_chu}/{co_lo} câu · {so_lech} lô lệch mốc")


def _chu_doc_lai(dem: int, can: int) -> str:
    return f"Máy tự đọc chữ phụ đề cho câu Meta AI không điền được hoặc lô lệch mốc: {dem}/{can} câu"


def _meta_dien(job, item, cau, lang, tong, ocr_lo, ma, khoa, ck, work, ghi_chu) -> dict:
    """{chỉ số câu: chữ} do Meta AI điền theo mốc (lô `LO_MOC`, cùng đoạn chat), chỗ không xác định / bỏ sót / lô lệch mốc / Meta lỗi thì OCR (`ocr_lo`: đọc theo lô)."""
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
        if _meta_lech(meta, ocr_lo(mau)):
            lo_ocr.add(k)
            so_lech += 1
        else:
            da.update({i: meta.get(i) for i in lo})       # số Meta bỏ sót = None: OCR như không xác định
        job["stage"] = _chu_doi_chieu(k, len(cac_lo), len(mau), len(co_chu), len(lo), so_lech)
        lib.save_checkpoint(ma, DIEM_DUNG, khoa, {**ck, "moc": [[c["tu"], c["den"]] for c in cau], "meta": {str(i): v for i, v in da.items()}, "lo_ocr": sorted(lo_ocr)})
    chu, doc_lai = {}, []
    for k, lo in enumerate(cac_lo):
        for i in lo:
            meta = _DAU_THUA.sub("", da.get(i) or "").strip() if k not in lo_ocr else ""
            if meta:
                chu[i] = meta
                so_meta += 1
            else:
                if k not in lo_ocr:
                    so_kxd += 1
                doc_lai.append(i)
    can = len(doc_lai)
    for s in range(0, can, LO_DOC):                          # câu Meta không điền / lô lệch mốc: máy tự đọc theo lô (~0,08 giây mỗi câu)
        _kiem_tra_huy(job)                                   # trước 17/11/2026 vòng này không báo tiến độ và bấm Huỷ cũng không dừng được
        job["stage"], job["percent"] = _chu_doc_lai(s, can), round(90.0 + 9.0 * s / can, 1)
        chu.update(ocr_lo(doc_lai[s:s + LO_DOC]))
    if can:
        _kiem_tra_huy(job)
        job["stage"] = _chu_doc_lai(can, can)
    ghi_chu.append(f"Meta AI điền {so_meta}/{len(cau)} câu")
    if so_kxd:
        ghi_chu.append(f"{so_kxd} câu Meta không xác định / bỏ sót: đọc chữ tại máy")
    if so_lech:
        ghi_chu.append(f"{so_lech} lô Meta điền lệch mốc: đọc chữ tại máy")
    if loi_meta:
        ghi_chu.append(f"Meta AI lỗi giữa chừng ({loi_meta[:80]}): phần còn lại đọc chữ tại máy")
    return chu
