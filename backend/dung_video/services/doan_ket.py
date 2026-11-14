"""Tự dò và cắt đoạn kết gắn thêm vào cuối video: Bilibili luôn thêm một thẻ kênh (nền đen, ảnh đại diện, tên kênh, nút theo dõi) dài
khoảng 1 đến 3 giây, vô nghĩa với video đăng lại. Dấu hiệu: từ một lúc nào đó tới HẾT video, khung hình gần như đen toàn bộ (chỉ còn
ảnh đại diện và vài chữ nhỏ). Dò bằng độ đen của các khung ở những giây cuối (ffmpeg thu nhỏ, numpy), không cần mô hình.

Chỉ trả điểm cắt khi đoạn đen kéo dài tới tận cuối và dài trong khoảng hợp lý; video nền tối hay kết thúc bằng mờ dần rồi đen dài hơn
mức đó thì để nguyên (không đoán bừa).
"""

import subprocess

import numpy as np

CUA_SO_CUOI = 10.0             # chỉ xét chừng này giây cuối video
KHUNG_MOI_GIAY = 10            # số khung lấy mẫu mỗi giây (điểm cắt chính xác tới ~0,1 giây)
CANH_MAU = 64                  # cạnh rộng của khung thu nhỏ khi phân tích
DO_SANG_DEN = 24               # điểm ảnh sáng thấp hơn mức này (0..255) coi là đen
TY_LE_DEN_TOI_THIEU = 0.86     # khung có ít nhất tỉ lệ điểm đen này là khung "đoạn kết"
DAI_TOI_THIEU = 0.3            # đoạn đen cuối video ngắn hơn (giây) thì không đáng cắt (đã đo: thẻ kênh Bilibili dài 0,8 đến 1,5 giây)
DAI_TOI_DA = 6.0               # dài hơn (giây) thì cũng không cắt: có thể là cả đoạn tối của video
LE_AN_TOAN = 0.15              # cắt sớm hơn điểm bắt đầu đoạn đen chừng này (khung chuyển cảnh)
LAC_TOI_DA = 2                 # số khung "lạc" (không đen) được bỏ qua bên trong đoạn đen


def do_den(luong, rong: int, cao: int, tong_khung: int) -> list:
    """Tỉ lệ điểm đen của từng khung đọc từ `luong` (gray, rong x cao, 1 byte/điểm)."""
    kich = rong * cao
    out = []
    for _ in range(tong_khung):
        b = luong.read(kich)
        if len(b) < kich:
            break
        f = np.frombuffer(b, np.uint8)
        out.append(float((f < DO_SANG_DEN).mean()))
    return out


def diem_cat_tu_ty_le(ty_le: list, thoi_luong: float, bat_dau_cua_so: float) -> float | None:
    """Điểm cắt (giây) từ tỉ lệ đen của các khung lấy mẫu mỗi 1/KHUNG_MOI_GIAY giây từ `bat_dau_cua_so`; None nếu cuối video không có
    đoạn đen đủ dài (và đủ ngắn)."""
    if not ty_le:
        return None
    den = [t >= TY_LE_DEN_TOI_THIEU for t in ty_le]
    if not den[-1]:
        return None
    i, lac = len(den) - 1, 0
    while i > 0:                                                          # lùi về đầu đoạn đen cuối video
        if den[i - 1]:
            i -= 1
        elif lac < LAC_TOI_DA and i > 1 and den[i - 2]:                  # một khung lạc (nháy sáng) giữa hai khung đen thì bỏ qua
            i -= 2
            lac += 1
        else:
            break
    dau = i
    bat_dau = bat_dau_cua_so + dau / KHUNG_MOI_GIAY
    dai = thoi_luong - bat_dau
    if dai < DAI_TOI_THIEU or dai > DAI_TOI_DA or dau == 0:
        return None                                                       # dau == 0: đen suốt cả cửa sổ, không thấy chỗ bắt đầu
    return round(max(0.0, bat_dau - LE_AN_TOAN), 2)


def tim_diem_cat(video: str, thoi_luong: float) -> float | None:
    """Giây mà video nên dừng để bỏ đoạn kết (thẻ kênh nền đen) ở cuối; None nếu không thấy. Không ném lỗi: lỗi đọc video coi là
    không có đoạn kết."""
    from backend.shared.tac_vu.co_so_tac_vu import _tuy_chon_dau_vao_ffmpeg
    from backend.shared.constants.cau_hinh import FFMPEG

    if not thoi_luong or thoi_luong < 3 * DAI_TOI_DA:
        return None
    bat_dau = max(0.0, thoi_luong - CUA_SO_CUOI)
    cao = CANH_MAU * 16 // 9                                              # tỉ lệ khung không quan trọng: chỉ đếm điểm đen
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", *_tuy_chon_dau_vao_ffmpeg(video), "-ss", f"{bat_dau:.2f}",
           "-i", video, "-an", "-vf", f"fps={KHUNG_MOI_GIAY},scale={CANH_MAU}:{cao},format=gray", "-f", "rawvideo", "-"]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    try:
        ty_le = do_den(proc.stdout, CANH_MAU, cao, int(CUA_SO_CUOI * KHUNG_MOI_GIAY) + KHUNG_MOI_GIAY)
    except (OSError, ValueError):
        ty_le = []
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.wait()
    return diem_cat_tu_ty_le(ty_le, thoi_luong, bat_dau)
