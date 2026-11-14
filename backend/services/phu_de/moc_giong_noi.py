"""Ghim mốc giờ lời thoại vào điểm tiếng nói BẮT ĐẦU thật trong sóng âm (13/11/2026, người dùng: Grok nghe được lời nhưng "không trích xuất đúng thời gian nói, cần chính xác đến mili giây").

Vì sao cần: Grok (và mọi mô hình ngôn ngữ nghe âm thanh) chỉ ước lượng giờ, không có độ phân giải mili giây. Đã đo: lời nhờ cũ khiến Grok làm tròn về số nguyên giây (lệch tới 0,28 giây); sau khi
ép định dạng `giây.mmm` thì Grok trả số lẻ nhưng vẫn lệch 0,08 đến 0,18 giây. Nên mốc Grok báo chỉ dùng làm ƯỚC LƯỢNG THÔ, còn mốc cuối là điểm tiếng nói bắt đầu đo trực tiếp từ sóng âm tại máy
(khung 10 ms): cho mỗi câu, lấy điểm "tiếng nói bắt đầu sau một khoảng lặng" gần mốc Grok nhất trong `CUA_SO_GHIM` giây.

Chỉ dùng numpy + ffmpeg, không mô hình, không mạng. Không thấy cấu trúc lặng/nói rõ ràng (nhạc nền liên tục, tiếng ồn đều) hoặc không có điểm nào gần mốc Grok thì GIỮ NGUYÊN mốc Grok, nên
không bao giờ làm kém hơn trước. Chỉ dịch điểm BẮT ĐẦU; độ dài cue vẫn tính tới câu sau như cũ (không đổi thời gian dành cho giọng đọc)."""

import bisect
import subprocess
import time

import numpy as np

from backend.services.he_thong.co_so_tac_vu import FFMPEG

SR = 16000
BUOC = 0.010                  # khung đo năng lượng 10 ms
CUA_SO_DO = 0.025             # mỗi khung tính trên 25 ms âm thanh
CUA_SO_GHIM = 1.1             # chỉ ghim khi có điểm bắt đầu cách mốc Grok không quá chừng này giây. Đã đo: file nghe càng dài Grok càng thô (20 phút lệch tối đa 0,64 giây; 60 phút quay về trả SỐ NGUYÊN giây nên lệch tới 0,97 giây,
#                               luôn dưới 1 giây vì chỉ là làm tròn); cửa sổ 0,8 giây từng bỏ sót 19/147 câu ở file 60 phút
LANG_TOI_THIEU = 0.15         # một điểm bắt đầu phải đứng sau ít nhất chừng này giây lặng (đầu file được tính là lặng)
NOI_KHE = 0.12                # hai đoạn nói cách nhau dưới chừng này thì coi là một (chỗ ngắt hơi giữa các âm tiết)
NOI_NGAN_TOI_THIEU = 0.06     # đoạn nói ngắn hơn chừng này là tiếng động, bỏ
CHENH_DB_TOI_THIEU = 12.0     # chênh giữa mức nói (phân vị 95) và mức nền (phân vị 15) nhỏ hơn thế là không có cấu trúc lặng/nói rõ ràng
NGUONG_TOI_THIEU_DB = -50.0   # mức âm thấp nhất còn tính là tiếng nói (RMS 25 ms), bất kể nền yên tĩnh đến đâu
NGUONG_THAP_TOI_THIEU_DB = -60.0
LUI_TOI_DA = 0.10            # tìm lùi về phía trước điểm vượt ngưỡng để bắt đúng chỗ bắt đầu lên


def doc_pcm(nguon: str, bat_dau: float = 0.0, do_dai: float | None = None):
    """Mảng float32 (mono, 16 kHz) của một đoạn âm thanh, hoặc None khi ffmpeg không đọc được (video không tiếng, file hỏng...). Không ném lỗi."""
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{max(0.0, bat_dau):.3f}"]
    if do_dai:
        lenh += ["-t", f"{do_dai:.3f}"]
    lenh += ["-i", str(nguon), "-vn", "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    try:
        r = subprocess.run(lenh, capture_output=True, timeout=900)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0 or len(r.stdout) < SR // 5:
        return None
    return np.frombuffer(r.stdout[:len(r.stdout) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0


def _muc_db(pcm) -> np.ndarray:
    """Mức âm (dB) của từng khung `BUOC` giây, tính trên cửa sổ `CUA_SO_DO`."""
    return _muc_db_khoi(pcm)[0]


def _muc_db_khoi(pcm) -> tuple:
    """(mức dB của các khung đủ cửa sổ, phần mẫu thừa chưa đủ một khung): để đọc dòng chảy từng khối mà các khung liền mạch qua ranh giới khối."""
    cua = int(SR * CUA_SO_DO)
    buoc = int(SR * BUOC)
    if len(pcm) < cua:
        return np.zeros(0, dtype=np.float32), pcm
    n = 1 + (len(pcm) - cua) // buoc
    binh_phuong = np.square(pcm, dtype=np.float32)
    tong = np.concatenate(([0.0], np.cumsum(binh_phuong, dtype=np.float64)))
    dau = np.arange(n) * buoc
    rms = np.sqrt(np.maximum((tong[dau + cua] - tong[dau]) / cua, 1e-12))
    return (20.0 * np.log10(rms)).astype(np.float32), pcm[n * buoc:]


KHOI_DOC = SR * 30            # đọc ffmpeg từng khối 30 giây âm thanh
HAN_DOC_DB = 1800             # giây tối đa cho một lần đọc mức âm (đoạn 3 giờ giải mã cỡ một phút)


def doc_muc_db(nguon: str, bat_dau: float = 0.0, do_dai: float | None = None):
    """Mức âm (dB) mỗi `BUOC` giây của một đoạn âm thanh, đọc DÒNG CHẢY từng khối 30 giây nên đoạn dài 3 giờ vẫn chỉ tốn vài MB bộ nhớ (cả đoạn nạp một lần là gần 700 MB). Trả None khi ffmpeg
    không đọc được. Không ném lỗi."""
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{max(0.0, bat_dau):.3f}"]
    if do_dai:
        lenh += ["-t", f"{do_dai:.3f}"]
    lenh += ["-i", str(nguon), "-vn", "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    try:
        p = subprocess.Popen(lenh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    ra, du, le = [], np.zeros(0, dtype=np.float32), b""
    han = time.time() + HAN_DOC_DB
    try:
        while True:
            khoi = p.stdout.read(KHOI_DOC * 2)
            if not khoi:
                break
            if time.time() > han:
                p.kill()
                return None
            khoi = le + khoi
            le = khoi[len(khoi) // 2 * 2:]
            moi = np.frombuffer(khoi[:len(khoi) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0
            db, du = _muc_db_khoi(np.concatenate((du, moi)))
            ra.append(db)
    finally:
        try:
            p.stdout.close()
            p.wait(timeout=30)
        except Exception:
            p.kill()
    if p.returncode != 0 or not ra:
        return None
    db = np.concatenate(ra)
    return db if len(db) >= SR // 5 // int(SR * BUOC) else None


def _dong_chay(mask: np.ndarray) -> list:
    """[(chỉ số bắt đầu, chỉ số kết thúc (không gồm), giá trị)] các đoạn liên tiếp cùng giá trị của mảng bool."""
    if len(mask) == 0:
        return []
    doi = np.flatnonzero(mask[1:] != mask[:-1]) + 1
    moc = [0, *doi.tolist(), len(mask)]
    return [(moc[i], moc[i + 1], bool(mask[moc[i]])) for i in range(len(moc) - 1)]


def diem_bat_dau(pcm) -> list:
    """Các giây (đã sắp) mà tiếng nói bắt đầu sau một khoảng lặng. Trả [] khi âm thanh không có cấu trúc lặng/nói đủ rõ để tin."""
    return diem_tu_db(_muc_db(pcm))


def _mat_na_noi(db):
    """(mặt nạ bool mỗi khung `BUOC` giây: đang có tiếng nói, ngưỡng thấp dB) hoặc None khi âm thanh không có cấu trúc lặng/nói đủ rõ để tin. Dùng chung cho `diem_tu_db` và `doan_noi`."""
    if len(db) < 10:
        return None
    nen, to = float(np.percentile(db, 15)), float(np.percentile(db, 95))
    if to - nen < CHENH_DB_TOI_THIEU:
        return None
    # Sàn tuyệt đối: âm thanh tổng hợp có im lặng số tuyệt đối (-120 dB) kèm nhiễu -95 dB không nghe được; ngưỡng chỉ tính tương đối sẽ rơi xuống -107 dB và bắt nhầm nhiễu đó là tiếng nói
    # (đã đo với edge-tts: bắt ở 0,08 giây trong khi giọng thật bật lên ở ~0,18 giây).
    nguong = max(nen + 0.30 * (to - nen), nen + 8.0, NGUONG_TOI_THIEU_DB)
    nguong_thap = max(nen + 0.12 * (to - nen), NGUONG_THAP_TOI_THIEU_DB)   # ngưỡng thấp để lùi về chỗ âm bắt đầu nhô lên
    mask = db > nguong
    # Bít khe ngắn giữa các đoạn nói (ngắt hơi), rồi bỏ đoạn nói quá ngắn (tiếng động).
    nk, nt = max(1, round(NOI_KHE / BUOC)), max(1, round(NOI_NGAN_TOI_THIEU / BUOC))
    for bd, kt, dang_noi in _dong_chay(mask):
        if not dang_noi and kt - bd < nk and bd > 0 and kt < len(mask):
            mask[bd:kt] = True
    for bd, kt, dang_noi in _dong_chay(mask):
        if dang_noi and kt - bd < nt:
            mask[bd:kt] = False
    return mask, nguong_thap


def doan_noi(db) -> list:
    """[(bắt đầu, kết thúc)] giây của các đoạn CÓ TIẾNG NÓI (ngắt hơi ngắn đã được nối), từ mức âm `db` của `doc_muc_db`. Trả [] khi âm thanh không đủ cấu trúc lặng/nói để tin
    (nhạc nền liên tục, tiếng ồn đều). Dùng để biết tiếng nói còn kéo dài tới giây thứ mấy, so với dòng cuối của lời gốc (`do_phu_loi`)."""
    kq = _mat_na_noi(db)
    if kq is None:
        return []
    return [(round(bd * BUOC, 3), round(kt * BUOC, 3)) for bd, kt, dang_noi in _dong_chay(kq[0]) if dang_noi]


def diem_tu_db(db) -> list:
    """Như `diem_bat_dau` nhưng nhận sẵn mức âm (dB) mỗi `BUOC` giây (từ `doc_muc_db`)."""
    kq = _mat_na_noi(db)
    if kq is None:
        return []
    mask, nguong_thap = kq
    lang_min = max(1, round(LANG_TOI_THIEU / BUOC))
    ra, lang_truoc = [], lang_min                      # đầu file coi như đã lặng đủ lâu
    lui = round(LUI_TOI_DA / BUOC)
    for bd, kt, dang_noi in _dong_chay(mask):
        if not dang_noi:
            lang_truoc = kt - bd if bd > 0 else max(lang_min, kt - bd)
            continue
        if lang_truoc >= lang_min:
            i = bd
            while i > 0 and bd - i < lui and db[i - 1] > nguong_thap:
                i -= 1
            ra.append(round(i * BUOC, 3))
    return ra


def ghim(moc: list, diem: list, cua_so: float = CUA_SO_GHIM) -> list:
    """Mốc cuối cho từng câu: điểm bắt đầu gần mốc ước lượng nhất trong `cua_so` giây, mỗi điểm dùng một lần và luôn tăng dần; không có thì giữ mốc ước lượng. Trả [(mốc, đã_ghim)]."""
    ra, truoc = [], -1.0
    for t in moc:
        tot = None
        i = bisect.bisect_left(diem, max(t - cua_so, truoc + 0.02))
        while i < len(diem) and diem[i] <= t + cua_so:
            if tot is None or abs(diem[i] - t) < abs(tot - t):
                tot = diem[i]
            i += 1
        if tot is None:
            ra.append((t, False))
            truoc = max(truoc, t)
        else:
            ra.append((tot, True))
            truoc = tot
    return ra


def ghim_dong(dong: list, pcm=None, db=None) -> tuple:
    """`dong` = [(giây, nhãn, chữ)] với giây tính trong đoạn âm thanh (`pcm` mẫu thô, hoặc `db` mức âm đã tính sẵn bằng `doc_muc_db`, ưu tiên khi đoạn dài). Trả (dòng đã ghim, số dòng được ghim).
    Mọi lỗi hay âm thanh không đủ rõ thì trả nguyên dòng cũ và 0."""
    if (pcm is None and db is None) or not dong:
        return dong, 0
    try:
        diem = diem_tu_db(db) if db is not None else diem_bat_dau(pcm)
        if not diem:
            return dong, 0
        moi = ghim([g for g, _n, _c in dong], diem)
    except Exception:
        return dong, 0
    return [(round(m, 3), n, c) for (m, _gh), (_g, n, c) in zip(moi, dong)], sum(1 for _m, gh in moi if gh)
