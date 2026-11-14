"""Nhận dạng giọng nam hay nữ của người nói trong video gốc, để chọn giọng lồng tiếng cùng giới.

Cách làm: đo cao độ cơ bản (F0) của các đoạn có lời thoại bằng tự tương quan (numpy, không cần mô hình hay thư viện thêm,
chạy nhanh trên máy cũ). Giọng nam thường quanh 85-155 Hz, giọng nữ quanh 165-255 Hz; vùng 150-170 Hz (giọng nam cao, nữ
trầm, trẻ em) không đủ chắc nên trả None để người gọi dùng lựa chọn mặc định của người dùng. Một video chỉ có MỘT kết quả
(giọng chiếm ưu thế); chưa tách từng người nói.
"""

import subprocess

import numpy as np

from backend.shared.tac_vu.co_so_tac_vu import _tuy_chon_dau_vao_ffmpeg
from backend.shared.constants.cau_hinh import FFMPEG

TAN_SO = 16000                      # Hz, lấy mẫu khi phân tích
KHUNG = 640                         # mẫu mỗi khung (40 ms)
BUOC = 320                          # bước giữa hai khung (20 ms)
F0_MIN, F0_MAX = 70.0, 400.0        # dải cao độ tìm kiếm (Hz)
NGUONG_TUONG_QUAN = 0.5             # khung có tự tương quan chuẩn hoá thấp hơn mức này coi là không có thanh
NGUONG_NAM_NU = 160.0               # F0 trung vị trên mức này là nữ, dưới là nam
DO_LECH_CHAC = 8.0                  # cách ngưỡng chưa đủ xa thì không kết luận
SO_KHUNG_TOI_THIEU = 60             # ít hơn (≈1,2 giây có thanh) thì không đủ căn cứ
SO_DOAN_TOI_DA = 24                 # số dòng lời thoại lấy mẫu, rải đều theo thời gian
DO_DAI_DOAN_TOI_DA = 6.0            # giây lấy từ mỗi dòng
DO_DAI_DOAN_TOI_THIEU = 1.0         # dòng ngắn hơn thì bỏ (thường là tiếng đệm)

GIOI_TINH_VI = {"Female": "nữ", "Male": "nam"}


def uoc_luong_f0(pcm: np.ndarray, tan_so: int = TAN_SO) -> np.ndarray:
    """F0 (Hz) của từng khung có thanh trong `pcm` (float, mono). Khung im lặng hoặc không có thanh bị bỏ."""
    if pcm.size < KHUNG * 2:
        return np.empty(0)
    pcm = pcm.astype(np.float32)
    pcm = pcm - float(pcm.mean())
    dem = 1 + (pcm.size - KHUNG) // BUOC
    chi_so = np.arange(KHUNG)[None, :] + BUOC * np.arange(dem)[:, None]
    khung = pcm[chi_so] * np.hanning(KHUNG).astype(np.float32)
    nang_luong = np.sqrt((khung ** 2).mean(axis=1))
    co_tieng = nang_luong > max(0.25 * float(np.median(nang_luong)), 1e-4)     # bỏ khung im lặng và tiếng ồn nền
    if not co_tieng.any():
        return np.empty(0)
    khung, nang_luong = khung[co_tieng], nang_luong[co_tieng]
    # tự tương quan qua FFT (đệm 0 gấp đôi để không bị vòng), chuẩn hoá theo giá trị tại độ trễ 0
    pho = np.fft.rfft(khung, n=KHUNG * 2, axis=1)
    tu_tuong_quan = np.fft.irfft(pho * np.conj(pho), axis=1)[:, :KHUNG]
    tu_tuong_quan = tu_tuong_quan / np.maximum(tu_tuong_quan[:, :1], 1e-9)
    lo, hi = int(tan_so / F0_MAX), int(tan_so / F0_MIN)
    vung = tu_tuong_quan[:, lo:hi + 1]
    do_tre = vung.argmax(axis=1) + lo
    dinh = vung.max(axis=1)
    f0 = []
    for i in np.flatnonzero(dinh >= NGUONG_TUONG_QUAN):
        d = int(do_tre[i])
        # lỗi nhảy quãng tám: nếu nửa độ trễ cũng có đỉnh gần bằng thì cao độ thật là tần số cao hơn
        nua = d // 2
        if nua >= lo:
            dau = max(lo, nua - 2)
            cua_so = tu_tuong_quan[i, dau:nua + 3]
            if float(cua_so.max()) >= 0.9 * float(dinh[i]):
                d = dau + int(cua_so.argmax())
        f0.append(tan_so / d)
    return np.asarray(f0, dtype=np.float64)


def phan_loai(f0_trung_vi: float) -> tuple:
    """(giới tính hoặc None, chắc chắn): None khi F0 nằm quá gần ngưỡng nam/nữ."""
    gioi_tinh = "Female" if f0_trung_vi >= NGUONG_NAM_NU else "Male"
    return gioi_tinh, abs(f0_trung_vi - NGUONG_NAM_NU) >= DO_LECH_CHAC


def chon_doan(cues: list, tong_giay: float | None = None) -> list:
    """Các (bắt đầu, độ dài) lấy mẫu từ lời thoại, rải đều theo thời gian."""
    dai = [(float(c[0]), min(float(c[1]), DO_DAI_DOAN_TOI_DA)) for c in cues if len(c) > 1 and float(c[1]) >= DO_DAI_DOAN_TOI_THIEU]
    if len(dai) > SO_DOAN_TOI_DA:
        buoc = len(dai) / SO_DOAN_TOI_DA
        dai = [dai[int(i * buoc)] for i in range(SO_DOAN_TOI_DA)]
    return [(bd, dd) for bd, dd in dai if tong_giay is None or bd < tong_giay]


def _doc_doan(nguon: str, bat_dau: float, do_dai: float) -> np.ndarray:
    ra = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", *_tuy_chon_dau_vao_ffmpeg(nguon),
                         "-ss", f"{bat_dau:.2f}", "-t", f"{do_dai:.2f}", "-i", nguon, "-vn", "-ac", "1", "-ar", str(TAN_SO),
                         "-f", "s16le", "-"], capture_output=True, timeout=120)
    if ra.returncode != 0 or not ra.stdout:
        return np.empty(0, dtype=np.float32)
    return np.frombuffer(ra.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def nhan_dien(nguon: str, cues: list, tong_giay: float | None = None) -> dict:
    """Đoán giới tính người nói của `nguon` (đường dẫn file âm thanh hoặc video) theo các dòng lời thoại `cues`.
    Trả {"gender": "Female"|"Male"|None, "f0": Hz hoặc None, "frames": số khung có thanh, "sure": bool}. Không đủ căn cứ
    (không có lời, toàn nhạc/tiếng ồn, F0 sát ngưỡng) thì gender = None. Lỗi đọc âm thanh không ném ra: coi là không đoán được."""
    f0_tat_ca = []
    for bat_dau, do_dai in chon_doan(cues, tong_giay):
        try:
            f0_tat_ca.append(uoc_luong_f0(_doc_doan(nguon, bat_dau, do_dai)))
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
    f0 = np.concatenate(f0_tat_ca) if f0_tat_ca else np.empty(0)
    if f0.size < SO_KHUNG_TOI_THIEU:
        return {"gender": None, "f0": None, "frames": int(f0.size), "sure": False}
    trung_vi = float(np.median(f0))
    gioi_tinh, chac = phan_loai(trung_vi)
    return {"gender": gioi_tinh if chac else None, "f0": round(trung_vi, 1), "frames": int(f0.size), "sure": chac}


# ---------------------------------------------------------------- từng dòng lời thoại
SO_KHUNG_DONG_TOI_THIEU = 25        # dòng có ít hơn (≈0,5 giây có thanh) thì không đủ căn cứ, theo dòng bên cạnh
TY_LE_GIOI_IT = 0.25                # giới chiếm dưới tỉ lệ này số dòng đo chắc là "giới ít" (vlog một host, thỉnh thoảng người khác nói)
DO_LECH_GIOI_IT = 15.0              # dòng của giới ít phải cách ngưỡng nam/nữ ít nhất chừng này Hz (chắc hơn DO_LECH_CHAC): lẻ tẻ mà sát ngưỡng thì
SO_KHUNG_GIOI_IT = 30               # ...thường là đo sai; và phải có ít nhất bấy nhiêu khung có thanh (≈0,6 giây)
DONG_NGAN = 2.0                     # dòng ngắn hơn (giây) khác cả hai dòng bên cạnh (giống nhau) mà đo không mạnh thì thường là đo sai, theo hai bên


def doc_toan_bo(nguon: str) -> np.ndarray:
    """Cả âm thanh của `nguon` (file âm thanh hoặc video) về mono 16 kHz, kiểu int16; rỗng nếu không đọc được."""
    try:
        ra = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", *_tuy_chon_dau_vao_ffmpeg(nguon), "-i", nguon,
                             "-vn", "-ac", "1", "-ar", str(TAN_SO), "-f", "s16le", "-"], capture_output=True, timeout=1800)
    except (OSError, subprocess.SubprocessError):
        return np.empty(0, dtype=np.int16)
    if ra.returncode != 0 or not ra.stdout:
        return np.empty(0, dtype=np.int16)
    return np.frombuffer(ra.stdout[: len(ra.stdout) // 2 * 2], dtype=np.int16)


def f0_tung_dong(nguon: str, cues: list) -> list:
    """Cao độ giọng của TỪNG dòng lời thoại: [{"f0": trung vị Hz hoặc None, "frames": số khung có thanh}]. Đọc âm thanh MỘT lần rồi cắt
    theo mốc của từng dòng (mỗi dòng lấy tối đa DO_DAI_DOAN_TOI_DA giây đầu). Lỗi đọc âm thanh thì mọi dòng là None."""
    pcm = doc_toan_bo(nguon)
    out = []
    for c in cues:
        try:
            bd, dd = float(c[0]), min(float(c[1]), DO_DAI_DOAN_TOI_DA)
        except (TypeError, ValueError, IndexError):
            out.append({"f0": None, "frames": 0})
            continue
        a, b = int(bd * TAN_SO), int((bd + dd) * TAN_SO)
        if pcm.size == 0 or a >= pcm.size or b - a < KHUNG * 2:
            out.append({"f0": None, "frames": 0})
            continue
        f0 = uoc_luong_f0(pcm[a:b].astype(np.float32) / 32768.0)
        out.append({"f0": round(float(np.median(f0)), 1) if f0.size else None, "frames": int(f0.size)})
    return out


def gan_nguoi_noi(f0s: list, cues: list) -> dict:
    """Giới tính của người nói ở từng dòng, theo cao độ giọng. Trả {"genders": [Female|Male|None mỗi dòng], "split": bool, "counts"}.
    Dòng đo không chắc (quá ngắn, nhạc, F0 sát ngưỡng) lấy giới của dòng trước (rồi dòng sau): cùng một người nói liên tục thì cùng
    một giọng. Vlog một host thỉnh thoảng có người khác nói (đã đo trên 8 video Bilibili: host nữ 210 đến 300 Hz, vài dòng 117 đến
    131 Hz là giọng nam): giới ít chỉ cần một dòng nhưng dòng đó phải đo rõ (xa ngưỡng, đủ khung); đo yếu thì bỏ. Dòng ngắn đo yếu
    đứng lẻ giữa hai dòng cùng giới kia thì theo hai bên. Không có dòng nào của giới ít đủ rõ thì `split` = False và mọi dòng là None
    để người gọi dùng một giọng cho cả video."""
    n = len(f0s)
    chac, manh = [], []                                  # giới đo được của từng dòng và dòng đó có đo rõ không
    for d in f0s:
        g, rõ = None, False
        if d.get("f0") is not None and d.get("frames", 0) >= SO_KHUNG_DONG_TOI_THIEU:
            gioi, ok = phan_loai(d["f0"])
            if ok:
                g = gioi
                rõ = abs(d["f0"] - NGUONG_NAM_NU) >= DO_LECH_GIOI_IT and d.get("frames", 0) >= SO_KHUNG_GIOI_IT
        chac.append(g)
        manh.append(rõ)
    dem = {"Female": chac.count("Female"), "Male": chac.count("Male")}
    tong = dem["Female"] + dem["Male"]
    if tong == 0 or min(dem.values()) == 0 and max(dem.values()) == 0:
        return {"genders": [None] * n, "split": False, "counts": dem}
    nhieu = max(dem, key=dem.get)
    it = "Male" if nhieu == "Female" else "Female"
    if dem[it] < TY_LE_GIOI_IT * tong:                   # giới ít: chỉ giữ các dòng đo rõ
        for i in range(n):
            if chac[i] == it and not manh[i]:
                chac[i], manh[i] = None, False
    if chac.count("Female") == 0 or chac.count("Male") == 0:
        return {"genders": [None] * n, "split": False, "counts": dem}
    gt = list(chac)
    truoc = None
    for i in range(n):                                   # lấp dòng không chắc bằng dòng trước
        if gt[i] is None:
            gt[i] = truoc
        else:
            truoc = gt[i]
    sau = None
    for i in range(n - 1, -1, -1):                       # đầu danh sách chưa có dòng trước: lấy dòng sau
        if gt[i] is None:
            gt[i] = sau
        else:
            sau = gt[i]
    for i in range(1, n - 1):                            # chống lật lẻ ở dòng ngắn đo yếu
        try:
            dai = float(cues[i][1])
        except (TypeError, ValueError, IndexError):
            continue
        if dai < DONG_NGAN and chac[i] is not None and not manh[i] and gt[i - 1] == gt[i + 1] and gt[i] != gt[i - 1]:
            gt[i] = gt[i - 1]
    return {"genders": gt, "split": True, "counts": dem}
