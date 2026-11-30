"""Dò VỊ TRÍ phụ đề cứng (chữ in sẵn trên hình) ở từng khung hình, để che và đọc chữ đúng chỗ dù phụ đề nhảy lên xuống.

Phụ đề cứng kiểu phổ biến (Bilibili, Douyin, TikTok...) là chữ trắng hoặc vàng có viền đen. Nét chữ sáng nằm sát viền tối là dấu
hiệu rất đặc trưng: ở mỗi khung đếm số điểm "sáng cạnh tối" theo từng hàng, hàng nào dày đặc thì là một dòng chữ. Làm tại máy bằng
numpy (không mô hình, không mạng), đo trên video thật: đúng vị trí ở cả ba chỗ phụ đề nhảy tới (72%, 78%, 85% chiều cao).

Không nhận ra: chữ không có viền tối (chữ trên nền hộp, chữ màu đậm), nên khi một video có quá ít khung dò được thì người gọi phải
quay về dải cố định do người dùng chọn (`phu_hop`). Vị trí luôn là tỉ lệ 0..1 theo chiều cao khung hình.

Cặp màu học được (30/11/2026, `mau_chu`): `quet` học trước các cặp (màu chữ, màu viền) của chính video trên khung then chốt (chữ trắng viền HỒNG, chữ hồng viền
đen...) và dò thêm theo các cặp đó, nên câu phụ đề khác màu cũng được che (trước đó video thật còn nguyên các câu chữ trắng viền hồng sau khi che).
"""

import numpy as np

from backend.phu_de.services import mau_chu

CHIEU_RONG_DO = 480            # bề rộng khung dùng để dò (ảnh nhỏ cho nhanh, đủ rõ viền chữ)
SANG_TOI_THIEU = 215           # điểm "sáng": cả ba kênh màu từ mức này (trắng), hoặc vàng (xem _sang)
TOI_TOI_DA = 45                # điểm "tối": cả ba kênh màu không quá mức này (viền chữ)
DIEM_TOI_THIEU = 0.02          # độ dày chữ trung bình mỗi hàng (tỉ lệ bề rộng khung) từ mức này mới coi là có chữ
CUA_SO_LAM_MIN = 0.023         # cửa sổ làm mượt theo chiều cao khung (~ chiều cao một dòng chữ)
NGUONG_DAI = 0.25              # hàng thuộc dải chữ khi độ dày >= tỉ lệ này của hàng dày nhất
KHE_TOI_DA = 0.008             # hai hàng chữ cách nhau tới mức này (tỉ lệ chiều cao) vẫn là một dải (khe giữa các nét chữ)
GIAN_TOI_DA = 0.09             # một dải chữ không cao quá mức này (tỉ lệ chiều cao): phụ đề hai dòng vẫn lọt
LE_DAI = 0.006                 # chừa thêm quanh dải (tỉ lệ chiều cao)
TACH_DAI = 0.03                # hai dải gần nhau dưới mức này (tỉ lệ chiều cao) thì gộp thành một (phụ đề nhiều dòng)
DAI_PHU_TOI_DA = 1             # ngoài dải mạnh nhất, thêm tối đa bấy nhiêu dải phụ (ví dụ chú thích ở trên cùng)
DAI_PHU_TY_LE = 0.5            # dải phụ phải dày ít nhất tỉ lệ này của dải mạnh nhất
NGANG_LAM_MIN = 0.5            # bề ngang dòng chữ: cửa sổ làm mượt theo cột (lần chiều cao dải)...
NGANG_NGUONG = 0.15            # ...cột thuộc chữ khi độ dày đã làm mượt >= tỉ lệ này của cột dày nhất...
NGANG_KHE = 1.5                # ...hai cụm chữ cách nhau tới mức này (lần chiều cao dải) vẫn là một dòng


def _gian(m: np.ndarray, r: int) -> np.ndarray:
    """Giãn mặt nạ nhị phân r điểm theo bốn hướng (hình chữ thập), không đổi kích thước."""
    out = m.copy()
    for k in range(1, r + 1):
        out[:, k:] |= m[:, :-k]
        out[:, :-k] |= m[:, k:]
        out[k:, :] |= m[:-k, :]
        out[:-k, :] |= m[k:, :]
    return out


def mat_na_chu(khung: np.ndarray, cap=()) -> np.ndarray:
    """Mặt nạ (H, W) các điểm "sáng cạnh tối" của khung (H, W, 3, uint8): nét chữ có viền đen. `cap`: các cặp (màu chữ, màu viền) học được của video
    (`mau_chu`), điểm chữ theo các cặp đó cũng được tính."""
    r = khung[..., 0].astype(np.int16)
    g = khung[..., 1].astype(np.int16)
    b = khung[..., 2].astype(np.int16)
    thap, cao = np.minimum(np.minimum(r, g), b), np.maximum(np.maximum(r, g), b)
    sang = (thap >= SANG_TOI_THIEU) | ((r >= SANG_TOI_THIEU) & (g >= 190) & (b <= 150))       # trắng hoặc vàng
    toi = cao <= TOI_TOI_DA
    ban_kinh = max(1, round(khung.shape[1] / 180))
    m = sang & _gian(toi, ban_kinh)
    if cap:
        m |= mau_chu.mat_na_cap(mau_chu.o_mau(khung), cap, ban_kinh)
    return m


def do_hang(khung: np.ndarray, cap=()) -> np.ndarray:
    """Số điểm "sáng cạnh tối" ở từng hàng của khung, chia cho bề rộng: 0..1, hàng có chữ viền đen thì cao (`mat_na_chu`)."""
    return mat_na_chu(khung, cap).sum(axis=1) / float(khung.shape[1])


def be_ngang(m_dai: np.ndarray) -> tuple:
    """(trái, phải) theo tỉ lệ bề rộng của dòng chữ trong một dải: `m_dai` là mặt nạ chữ (`mat_na_chu`) của các hàng thuộc dải. Lấy cụm cột có chữ nặng
    nhất, các cụm cách nhau không quá NGANG_KHE lần chiều cao dải (khoảng trắng giữa các từ) là cùng một dòng; điểm lẻ của cảnh nền ở xa không kéo
    rộng dải. Không có điểm chữ nào thì trả cả bề rộng (0, 1)."""
    cao_dai, rong = m_dai.shape
    cot = m_dai.sum(axis=0).astype(np.float64)
    if rong == 0 or cot.max() <= 0:
        return 0.0, 1.0
    k = max(3, round(NGANG_LAM_MIN * cao_dai))
    mem = np.convolve(cot, np.ones(k) / k, mode="same")
    co = np.flatnonzero(mem >= NGANG_NGUONG * mem.max())
    khe = max(2, round(NGANG_KHE * cao_dai))
    cum: list = []
    for x in co:
        if cum and x - cum[-1][1] <= khe:
            cum[-1][1] = x
        else:
            cum.append([x, x])
    trai, phai = max(cum, key=lambda c: cot[c[0]:c[1] + 1].sum())
    return trai / rong, (phai + 1) / rong


def _lam_min(p: np.ndarray, cua_so: int) -> np.ndarray:
    return np.convolve(p, np.ones(cua_so) / cua_so, mode="same")


def _mo_rong(p: np.ndarray, dinh: int, nguong: float, khe: int, gian: int) -> tuple:
    """(đầu, cuối) của dải hàng quanh `dinh` mà độ dày >= `nguong`, cho phép khe hở tối đa `khe` hàng, mỗi bên giãn tối đa `gian` hàng."""
    cao = p >= nguong
    dau = cuoi = dinh
    trong = 0
    for y in range(dinh - 1, max(-1, dinh - gian - 1), -1):
        if cao[y]:
            dau, trong = y, 0
        else:
            trong += 1
            if trong > khe:
                break
    trong = 0
    for y in range(dinh + 1, min(len(p), dinh + gian + 1)):
        if cao[y]:
            cuoi, trong = y, 0
        else:
            trong += 1
            if trong > khe:
                break
    return dau, cuoi


def phat_hien(khung: np.ndarray, cap=()) -> list:
    """Các dải chữ của một khung hình: [(trên, dưới, điểm, trái, phải)], trên/dưới là tỉ lệ 0..1 theo chiều cao, điểm là độ dày chữ lớn nhất
    (mạnh nhất đứng đầu), trái/phải là bề ngang dòng chữ theo tỉ lệ bề rộng (`be_ngang`, để chỉ che đúng đoạn có chữ). Rỗng khi khung không có
    chữ viền tối."""
    cao = khung.shape[0]
    mat_na = mat_na_chu(khung, cap)
    p = mat_na.sum(axis=1) / float(khung.shape[1])
    mem = _lam_min(p, max(3, round(CUA_SO_LAM_MIN * cao)))
    khe, gian = max(1, round(KHE_TOI_DA * cao)), round(GIAN_TOI_DA * cao)
    che = np.zeros(cao, bool)                    # hàng đã thuộc một dải
    dai = []
    for _ in range(1 + DAI_PHU_TOI_DA):
        m = np.where(che, 0.0, mem)
        dinh = int(m.argmax())
        diem = float(m[dinh])
        if diem < DIEM_TOI_THIEU or (dai and diem < DAI_PHU_TY_LE * dai[0][2]):
            break
        # độ dày của hàng quanh đỉnh: lấy theo hàng gốc (không làm mượt) để biên dải sát chữ
        dau, cuoi = _mo_rong(p, dinh, max(NGUONG_DAI * float(p[max(0, dinh - gian):dinh + gian + 1].max()), 0.004), khe, gian)
        trai, phai = be_ngang(mat_na[dau:cuoi + 1])
        le = round(LE_DAI * cao)
        dau, cuoi = max(0, dau - le), min(cao - 1, cuoi + le)
        dai.append((dau / cao, (cuoi + 1) / cao, diem, trai, phai))
        gop = round(TACH_DAI * cao)
        che[max(0, dau - gop):cuoi + gop + 1] = True
    return dai


# ---------------------------------------------------------------- vùng phụ đề
VUNG_RONG = 0.24               # bề rộng cửa sổ tìm nơi phụ đề tập trung nhiều nhất (tỉ lệ chiều cao)
VUNG_LE = 0.08                 # mở rộng vùng thêm bấy nhiêu mỗi bên: phụ đề thỉnh thoảng nhảy ra xa hơn chỗ thường nằm
VUNG_PHU_TY_LE = 0.3           # vùng thứ hai (phụ đề nằm hai chỗ, ví dụ lời thoại dưới và lời dẫn trên) phải có số dải >= tỉ lệ này của vùng đầu
VUNG_TOI_DA = 2


def tam(dai) -> float:
    return (dai[0] + dai[1]) / 2


def vung_phu_de(khung_dai: list) -> list:
    """Vùng hay có phụ đề: [(trên, dưới)] theo tỉ lệ chiều cao. `khung_dai[i]` là danh sách dải của khung i (như `phat_hien`).
    Chữ KHÔNG phải phụ đề (đồng hồ thể thao, tiêu đề đoạn, số liệu) đứng riêng lẻ ở chỗ khác nên nằm ngoài vùng; vùng là cửa sổ
    VUNG_RONG chứa nhiều tâm dải nhất, mở rộng VUNG_LE. Không có dải nào thì trả rỗng."""
    tam_dai = sorted(tam(d) for dai in khung_dai for d in dai)
    if not tam_dai:
        return []
    cac_vung, con_lai = [], list(tam_dai)
    tong = None
    for _ in range(VUNG_TOI_DA):
        if not con_lai:
            break
        best, dau = 0, 0
        j = 0
        for i in range(len(con_lai)):
            while con_lai[i] - con_lai[j] > VUNG_RONG:
                j += 1
            if i - j + 1 > best:
                best, dau = i - j + 1, j
        if tong is None:
            tong = best
        elif best < VUNG_PHU_TY_LE * tong:
            break
        lo, hi = con_lai[dau], con_lai[dau + best - 1]
        cac_vung.append((max(0.0, lo - VUNG_LE), min(1.0, hi + VUNG_LE)))
        con_lai = [c for c in con_lai if not (lo - VUNG_LE <= c <= hi + VUNG_LE)]
    cac_vung.sort()
    gop = []
    for v in cac_vung:                                       # hai vùng chạm nhau thì gộp
        if gop and v[0] <= gop[-1][1]:
            gop[-1] = (gop[-1][0], max(gop[-1][1], v[1]))
        else:
            gop.append(v)
    return gop


def chon_dai(khung_dai: list, vung: list) -> list:
    """Với mỗi khung, chỉ số dải (trong `khung_dai[i]`) nằm trong vùng phụ đề và mạnh nhất; None nếu khung không có phụ đề."""
    out = []
    for dai in khung_dai:
        chon = None
        for k, d in enumerate(dai):                          # dải đã xếp mạnh nhất trước
            if any(lo <= tam(d) <= hi for lo, hi in vung):
                chon = k
                break
        out.append(chon)
    return out


# ---------------------------------------------------------------- quét cả video
CANH_NGAN_QUET = 720           # cạnh ngắn của khung quét (không phóng to quá video gốc); cũng là độ phân giải ảnh gửi đi đọc chữ
LE_ANH = 0.025                 # chừa thêm quanh dải khi cắt ảnh gửi đi đọc chữ (tỉ lệ chiều cao)
CAO_ANH_TOI_THIEU = 0.09       # ảnh cắt không thấp hơn mức này (tỉ lệ chiều cao): chừa ngữ cảnh quanh dòng chữ
DO_PHU_TOI_THIEU = 0.05        # tỉ lệ khung dò được dải trong vùng phụ đề thấp hơn mức này thì coi là bộ dò không nhận ra kiểu chữ
QUET_QUY_DINH = "v3"           # đổi khi thuật toán dò đổi (khoá kết quả lưu; v2, 30/11/2026: thêm cặp màu học được; v3, cùng ngày: thêm bề ngang dòng chữ)


def kich_thuoc_quet(rong: int, cao: int) -> tuple:
    """(rộng, cao) khung quét: cạnh ngắn CANH_NGAN_QUET (không phóng to), số chẵn."""
    k = min(1.0, CANH_NGAN_QUET / float(min(rong, cao)))
    return max(16, round(rong * k) // 2 * 2), max(16, round(cao * k) // 2 * 2)


def _doc_du(luong, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        phan = luong.read(n - len(buf))
        if not phan:
            break
        buf += phan
    return buf


def hoc_cap(video: str, rong: int, cao: int, job: dict | None = None, tong: float | None = None) -> list:
    """Các cặp (màu chữ, màu viền) của phụ đề video này ngoài trắng/đen (`mau_chu.hoc_video`, khung then chốt). Lỗi thì rỗng: chỉ dò theo quy tắc cũ."""
    try:
        return mau_chu.hoc_video(video, rong, cao, tong, dung=(lambda: bool(job and job.get("cancel"))))
    except Exception:
        return []


def quet(video: str, rong: int, cao: int, buoc: float, job: dict, thu_muc, tong_khung: int = 0, tien_do=None, luu_anh: bool = True, cap=None) -> dict:
    """Quét video MỘT lượt giải mã: mỗi `buoc` giây lấy một khung (cạnh ngắn CANH_NGAN_QUET), dò dải chữ (`phat_hien` trên bản thu
    nhỏ một nửa) và lưu ảnh cắt quanh từng dải (tối đa 2 dải mỗi khung) để gửi đi đọc chữ. Trả
    {"khung": [dải của từng khung], "anh": {(khung, dải): đường dẫn JPEG}, "cap": các cặp màu đã dùng} (`luu_anh` = False thì không cắt ảnh, chỉ dò vị trí).
    `cap` None thì tự học cặp màu của video trước (`hoc_cap`). Huỷ qua job["cancel"]."""
    import subprocess
    from PIL import Image

    from backend.shared.tac_vu.co_so_tac_vu import _chay_tien_trinh, _kiem_tra_huy
    from backend.shared.constants.cau_hinh import FFMPEG

    if cap is None:
        cap = hoc_cap(video, rong, cao, job, tong_khung * buoc if tong_khung else None)
        _kiem_tra_huy(job)
    w, h = kich_thuoc_quet(rong, cao)
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", video, "-an",
           "-vf", f"fps=1/{buoc:g},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    thu_muc.mkdir(parents=True, exist_ok=True)
    loi = open(thu_muc / "quet.err", "wb")
    proc = _chay_tien_trinh(job, cmd, stdout=subprocess.PIPE, stderr=loi)
    kich = w * h * 3
    khung_dai, anh = [], {}
    try:
        while True:
            _kiem_tra_huy(job)
            b = _doc_du(proc.stdout, kich)
            if len(b) < kich:
                break
            f = np.frombuffer(b, np.uint8).reshape(h, w, 3)
            g = f.reshape(h // 2, 2, w // 2, 2, 3)               # thu nhỏ một nửa bằng trung bình 4 điểm (nhanh gấp ~9 lần .mean() kiểu số thực)
            nho = ((g[:, 0, :, 0].astype(np.uint16) + g[:, 0, :, 1] + g[:, 1, :, 0] + g[:, 1, :, 1]) >> 2).astype(np.uint8)
            dai = phat_hien(nho, cap)
            i = len(khung_dai)
            khung_dai.append([[round(x, 4) for x in d] for d in dai])
            for k, (tren, duoi, *_) in enumerate(dai if luu_anh else ()):
                tam_ = (tren + duoi) / 2
                nua = max((duoi - tren) / 2 + LE_ANH, CAO_ANH_TOI_THIEU / 2)
                y0, y1 = max(0, round((tam_ - nua) * h)), min(h, round((tam_ + nua) * h))
                p = thu_muc / f"d{i:05d}_{k}.jpg"
                Image.fromarray(f[y0:y1]).save(p, "JPEG", quality=85)
                anh[(i, k)] = p
            if tien_do and tong_khung and i % 25 == 0:
                tien_do(min(1.0, (i + 1) / tong_khung))
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        loi.close()
        job.pop("proc", None)
    _kiem_tra_huy(job)
    if not khung_dai:
        err = (thu_muc / "quet.err").read_text(encoding="utf-8", errors="replace")[-200:]
        raise RuntimeError("Không lấy được khung hình từ video: " + err)
    return {"khung": khung_dai, "anh": anh, "cap": [[int(a), int(b)] for a, b in cap]}


def do_phu(khung_dai: list, chon: list) -> float:
    """Tỉ lệ khung có dải chữ nằm trong vùng phụ đề."""
    return sum(c is not None for c in chon) / float(len(chon)) if chon else 0.0


def buoc_quet(thoi_luong: float, toi_da_khung: int = 7200) -> float:
    """Bước lấy mẫu (giây): mỗi giây một khung, video dài thì giãn ra để không quá `toi_da_khung` khung."""
    return max(1.0, (thoi_luong or 0) / toi_da_khung)


def khoa_quet(kich_thuoc, buoc: float) -> str:
    """Khoá kết quả dò đã lưu cạnh video: đổi file, bước lấy mẫu hay thuật toán dò thì quét lại."""
    return f"{QUET_QUY_DINH}:{kich_thuoc or 0}:{buoc:g}"
