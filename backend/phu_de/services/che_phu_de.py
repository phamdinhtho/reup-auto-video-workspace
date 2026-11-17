"""Che phụ đề cứng của video gốc đúng chỗ và đúng lúc, kể cả khi phụ đề nhảy lên xuống.

Từ kết quả dò vị trí chữ ở từng khung (`vi_tri_chu`) dựng kế hoạch che: các đoạn [bắt đầu, kết thúc, trên, dưới] (giây, tỉ lệ chiều
cao khung). Khi dựng video, mỗi đoạn là một hình chữ nhật che ở đúng vị trí lúc đó. Làm bằng ảnh mặt nạ (như phụ đề in bằng Pillow):
một chuỗi ảnh trắng/đen ghép theo thời gian, ffmpeg dùng `alphamerge` để chỉ phần trắng của vùng làm mờ (hoặc hộp đen) được chồng lên
hình. Cách này không bị giới hạn số đoạn (biểu thức `enable=between(...)` dài quá giới hạn dòng lệnh khi có hàng trăm đoạn).
"""

import math
from pathlib import Path

from backend.phu_de.services import vi_tri_chu

# Khung mẫu i (bộ lọc fps=1/bước, làm tròn mặc định) là hình ở khoảng giây i*bước + bước/2, nên phụ đề thấy ở các khung i..j chắc chắn
# hiện từ giây i*bước + bước/2 đến j*bước + bước/2, và có thể bắt đầu sớm hơn nửa bước / kết thúc trễ hơn nửa bước. Đoạn che đi từ
# i*bước đến (j+1)*bước (ước lượng giữa), mở rộng thêm các lề này cho an toàn (che dư vài phần giây còn hơn lộ chữ).
LE_DAU = 0.4
LE_CUOI = 0.4
CUNG_VI_TRI = 0.02             # hai khung liền nhau coi là cùng một vị trí khi tâm dải lệch không quá tỉ lệ này của chiều cao...
CUNG_CAO = 0.03                # ...và chiều cao dải lệch không quá tỉ lệ này
LE_DAI = 0.004                 # che rộng thêm quanh dải dò được (tỉ lệ chiều cao)
CAO_TOI_THIEU = 0.03           # dải che không thấp hơn mức này (tỉ lệ chiều cao)


def _gan(a, b) -> bool:
    return abs(vi_tri_chu.tam(a) - vi_tri_chu.tam(b)) <= CUNG_VI_TRI and abs((a[1] - a[0]) - (b[1] - b[0])) <= CUNG_CAO


def ke_hoach(khung_dai: list, buoc: float, thoi_luong: float | None = None) -> list:
    """Các đoạn che [bắt đầu, kết thúc, trên, dưới] từ kết quả dò từng khung (khung i ứng với giây i*buoc). Chỉ tính dải nằm trong
    vùng phụ đề (loại đồng hồ, tiêu đề đoạn...). Rỗng khi bộ dò gần như không thấy chữ (người gọi dùng dải cố định)."""
    vung = vi_tri_chu.vung_phu_de(khung_dai)
    chon = vi_tri_chu.chon_dai(khung_dai, vung)
    if vi_tri_chu.do_phu(khung_dai, chon) < vi_tri_chu.DO_PHU_TOI_THIEU:
        return []
    n = len(khung_dai)
    dai = [tuple(khung_dai[i][chon[i]][:2]) if chon[i] is not None else None for i in range(n)]
    for i in range(1, n - 1):                  # một khung trống nằm giữa hai khung cùng vị trí: dò sót, nối liền
        if dai[i] is None and dai[i - 1] and dai[i + 1] and _gan(dai[i - 1], dai[i + 1]):
            dai[i] = (min(dai[i - 1][0], dai[i + 1][0]), max(dai[i - 1][1], dai[i + 1][1]))
    ket_qua, i = [], 0
    while i < n:
        if dai[i] is None:
            i += 1
            continue
        j, tren, duoi = i, dai[i][0], dai[i][1]
        while j + 1 < n and dai[j + 1] is not None and _gan((tren, duoi), dai[j + 1]):
            j += 1
            tren, duoi = min(tren, dai[j][0]), max(duoi, dai[j][1])
        bat_dau = max(0.0, i * buoc - LE_DAU)
        ket_thuc = (j + 1) * buoc + LE_CUOI
        if thoi_luong:
            ket_thuc = min(ket_thuc, float(thoi_luong))
        tren, duoi = max(0.0, tren - LE_DAI), min(1.0, duoi + LE_DAI)
        if duoi - tren < CAO_TOI_THIEU:
            tam = (tren + duoi) / 2
            tren, duoi = max(0.0, tam - CAO_TOI_THIEU / 2), min(1.0, tam + CAO_TOI_THIEU / 2)
        ket_qua.append([round(bat_dau, 2), round(ket_thuc, 2), round(tren, 4), round(duoi, 4)])
        i = j + 1
    return ket_qua


def dung_mat_na(cua_so: list, rong: int, cao: int, thu_muc: Path):
    """Ảnh mặt nạ cho ffmpeg. Trả (đường dẫn danh sách concat, y0, cao_vung): vùng hình cần xử lý là các hàng [y0, y0+cao_vung) toàn
    chiều rộng (bao mọi đoạn), mặt nạ trắng ở chỗ cần che. None nếu không có đoạn nào hợp lệ."""
    from PIL import Image, ImageDraw

    doan = []
    for c in cua_so:
        try:
            a, b, tren, duoi = (float(x) for x in c)
        except (TypeError, ValueError):
            continue
        if b > a and 0.0 <= tren < duoi <= 1.0:
            doan.append((a, b, tren, duoi))
    if not doan:
        return None
    y0 = max(0, int(math.floor(min(d[2] for d in doan) * cao)) // 2 * 2)
    y1 = min(cao, int(math.ceil(max(d[3] for d in doan) * cao) + 1) // 2 * 2)
    hh = y1 - y0
    if hh < 16:
        return None
    thu_muc.mkdir(parents=True, exist_ok=True)
    moc = sorted({0.0, *(d[0] for d in doan), *(d[1] for d in doan)})
    anh, dong = {}, ["ffconcat version 1.0"]
    cuoi = None
    for a, b in zip(moc, moc[1:]):
        if b - a < 0.001:
            continue
        hop = tuple(sorted({(max(0, math.floor(d[2] * cao) - y0), min(hh, math.ceil(d[3] * cao) - y0))
                            for d in doan if d[0] <= a + 1e-6 and d[1] >= b - 1e-6}))
        if hop not in anh:
            im = Image.new("L", (rong, hh), 0)
            dr = ImageDraw.Draw(im)
            for t, d in hop:
                dr.rectangle([0, t, rong - 1, max(t, d - 1)], fill=255)
            ten = f"m{len(anh):04d}.png"
            im.save(thu_muc / ten, compress_level=1)
            anh[hop] = ten
        dong += [f"file {anh[hop]}", f"duration {b - a:.3f}"]
        cuoi = anh[hop]
    if cuoi is None:
        return None
    dong.append(f"file {cuoi}")
    lst = thu_muc / "che.ffconcat"
    lst.write_text("\n".join(dong) + "\n", encoding="utf-8")
    return lst, y0, hh


def dai_dat_phu_de(cua_so: list | None, dai_co_dinh: tuple):
    """Hàm (bắt đầu, kết thúc) giây -> (trên, dưới) tỉ lệ chiều cao: dải mà phụ đề MỚI nên nằm vào để trùng chỗ phụ đề gốc bị che.
    Có đoạn che hợp lệ thì lấy đoạn trùng thời gian nhiều nhất với dòng (không trùng đoạn nào, ví dụ gốc ngừng nói, thì lấy đoạn gần
    nhất theo thời gian để chữ không nhảy khỏi chỗ cũ); không có thì dùng `dai_co_dinh`."""
    doan = []
    for c in cua_so or []:
        try:
            a, b, tren, duoi = (float(x) for x in c)
        except (TypeError, ValueError):
            continue
        if b > a and 0.0 <= tren < duoi <= 1.0:
            doan.append((a, b, tren, duoi))

    def tim(bat_dau: float, ket_thuc: float) -> tuple:
        if not doan:
            return dai_co_dinh
        tot = max(doan, key=lambda d: (min(d[1], ket_thuc) - max(d[0], bat_dau), -max(d[0] - ket_thuc, bat_dau - d[1], 0.0)))
        return tot[2], tot[3]
    return tim


def ban_kinh_lam_mo(cua_so: list, cao: int) -> int:
    """Bán kính làm mờ theo chiều cao dải che điển hình (không theo cả vùng xử lý, nếu không hình bị mờ thành một mảng màu phẳng):
    bằng 1/5 chiều cao một dải, như bộ lọc che chữ ở tab Chỉnh sửa."""
    cao_dai = sorted((c[3] - c[2]) * cao for c in cua_so)
    return max(2, round(cao_dai[len(cao_dai) // 2] / 5)) if cao_dai else 4


def bo_loc(che_do: str, y0: int, hh: int, chi_so_mat_na: int, nguon: str = "[0:v:0]", ra: str = "[r0]", ban_kinh: int = 8) -> list:
    """Các bước lọc ffmpeg che theo mặt nạ: cắt vùng [y0, y0+hh), làm mờ (hoặc hộp đen), chỉ phần trắng của mặt nạ (đầu vào số
    `chi_so_mat_na`) được chồng lại lên hình gốc. Kết quả mang nhãn `ra`."""
    hieu_ung = "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill" if che_do == "box" else f"boxblur=luma_radius={max(2, ban_kinh)}:luma_power=3"
    return [f"{nguon}split[cpa][cpb]",
            f"[cpb]crop=iw:{hh}:0:{y0},{hieu_ung}[cpc]",
            f"[{chi_so_mat_na}:v]format=gray[cpm]",
            "[cpc][cpm]alphamerge[cpd]",
            f"[cpa][cpd]overlay=0:{y0}:eof_action=pass{ra}"]


def cua_so_cho_muc(item: dict, job: dict | None = None, tien_do=None) -> list | None:
    """Các đoạn che cho một mục Kho: dùng kết quả dò đã lưu (lần đọc chữ trên hình) hoặc quét video ngay bây giờ rồi lưu lại.
    None khi không dò được (video không có chữ viền tối): người gọi che bằng dải cố định. `tien_do(0..1)`: báo tiến độ lúc phải quét
    (video 71 phút mất ~5 phút; trước 17/11/2026 không báo gì nên giao diện đứng yên ở chữ của bước trước)."""
    from backend.kho_video.services import kho as lib
    from backend.shared.tac_vu.co_so_tac_vu import _do_file
    from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP
    from backend.database.luu_tru import tao_ma_moi
    import shutil

    video, _ = lib.source_path(item["id"])
    info = _do_file(video)
    thoi_luong = float(info.get("duration") or item.get("duration") or 0)
    buoc = vi_tri_chu.buoc_quet(thoi_luong)
    key = vi_tri_chu.khoa_quet(item.get("size"), buoc)
    data = lib.get_scan(item["id"], key)
    if data is None:
        work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
        try:
            quet = vi_tri_chu.quet(video, int(info.get("width") or 0) or 720, int(info.get("height") or 0) or 1280, buoc,
                                   job if job is not None else {}, work, luu_anh=False,
                                   **({"tong_khung": max(1, int(thoi_luong / buoc)), "tien_do": tien_do} if tien_do and thoi_luong and buoc else {}))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        lib.save_scan(item["id"], key, buoc, quet["khung"])
        khung = quet["khung"]
    else:
        khung = data["khung"]
    return ke_hoach(khung, buoc, thoi_luong) or None
