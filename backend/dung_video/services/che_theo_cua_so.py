"""Che (và đè chữ lên) các vùng THEO LỊCH bằng ffmpeg thuần, không đọc từng khung qua Python.

Một vùng theo lịch (`EditRegion.windows`: nhiều hộp, mỗi hộp có một đoạn thời gian; hoặc một vùng cố định có `replace`) được đổi thành:
 - một chuỗi ảnh MẶT NẠ (ffconcat, mỗi đoạn một ảnh xám độ phân giải thấp, trắng ở chỗ cần che),
 - nếu có chữ đè: một chuỗi ảnh chữ (RGBA, cùng cỡ vùng bao) vẽ sẵn chữ mới vừa khít từng hộp.
Bộ lọc ffmpeg (`bo_loc`) cắt VÙNG BAO của mọi hộp, làm mờ (thu nhỏ rồi phóng lại cho nhanh) hoặc phủ đen, chỉ phần trắng của mặt nạ được chồng lại lên hình, rồi đặt chữ đè lên trên.
Cả video vẫn chỉ mã hoá MỘT lần trong lệnh ffmpeg chính (cùng kỹ thuật `phu_de/che_phu_de`), nên thời gian render gần như không đổi; không dùng cách OpenCV từng khung
(`che_vung_dong`, mã hoá hai lần) vì chậm hơn nhiều.
"""

import math
from pathlib import Path
import statistics

from fastapi import HTTPException

from backend.phu_de.services import dot_phu_de


HE_SO_MAT_NA = 4            # mặt nạ vẽ nhỏ đi chừng này lần rồi ffmpeg phóng lại (viền mềm, ghi ảnh nhanh)
LE_MAT_NA = 1               # ô mặt nạ nới thêm mỗi cạnh để không hở viền sau khi phóng lại
THOI_GIAN_MAC_DINH = 36000.0   # video không biết thời lượng: đoạn cuối kéo dài chừng này (ffmpeg dừng theo luồng hình chính)
# `boxblur=1:1` cần mỗi cạnh của hình đã thu nhỏ từ chừng này điểm trở lên (kênh màu 4:2:0 chỉ còn một nửa); nhỏ hơn thì ffmpeg từ chối CẢ lệnh
# ("Invalid chroma_param radius value 1", rồi "Nothing was written into output file ... received no packets"). Đã đo với ffmpeg 9.0.2 (15/11/2026):
# 5 điểm lỗi, 6 điểm trở lên chạy được ở yuv420p, yuva420p, yuv420p10le. Hộp chữ đứng yên (chữ ở góc) luôn thu về 2 đến 3 điểm nên trước đây luôn lỗi.
BOXBLUR_CANH_TOI_THIEU = 6


def _chan(n: float) -> int:
    return int(n) // 2 * 2


def cac_doan(r, rong: int, cao: int, offset: float, tong: float) -> list:
    """Các đoạn [(t0, t1, x0, y0, x1, y1)] của MỘT vùng: thời gian đã trừ điểm cắt đầu `offset` và cắt vào [0, tong], toạ độ pixel nằm trong khung."""
    hang = r.windows or [[r.start, (r.end if r.end is not None else 1e9), r.x, r.y, r.w, r.h]]
    ra = []
    for t0, t1, x, y, w, h in hang:
        a, b = max(0.0, t0 - offset), min(t1 - offset, tong)
        if b - a < 0.02:
            continue
        x0, y0 = max(0, math.floor(x * rong)), max(0, math.floor(y * cao))
        x1, y1 = min(rong, math.ceil((x + w) * rong)), min(cao, math.ceil((y + h) * cao))
        if x1 - x0 >= 4 and y1 - y0 >= 4:
            ra.append((a, b, x0, y0, x1, y1))
    return ra


def _hinh_chu_de(replace, thu_muc: Path):
    """Ảnh RGBA của chữ đè (vẽ một lần, sau đó thu về vừa từng hộp)."""
    from PIL import Image

    if not dot_phu_de.available():
        raise HTTPException(400, "Chữ đè lên vùng che cần Pillow (pip install -r requirements-local.txt).")
    try:
        png = dot_phu_de.render_text_image(replace.text, replace.font, replace.color, replace.outline_color, replace.outline, replace.bold,
                                           thu_muc / "chu_de.png")
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    with Image.open(png) as im:
        return im.convert("RGBA")


def chuan_bi(r, rong: int, cao: int, offset: float, tong: float, thu_muc: Path):
    """Ghi các ảnh mặt nạ (và ảnh chữ đè) cho vùng `r`. Trả dict {mat_na, chu, x, y, w, h, mode, he_so} hoặc None khi không có đoạn hợp lệ.
    `mat_na`/`chu` là đường dẫn danh sách ffconcat; (x, y, w, h) là vùng bao tính bằng pixel chẵn."""
    from PIL import Image, ImageDraw

    doan = cac_doan(r, rong, cao, offset, tong)
    if not doan:
        return None
    bx0, by0 = _chan(min(d[2] for d in doan)), _chan(min(d[3] for d in doan))
    bx1, by1 = min(rong, _chan(max(d[4] for d in doan) + 1) + 2), min(cao, _chan(max(d[5] for d in doan) + 1) + 2)
    bx1, by1 = bx1 // 2 * 2, by1 // 2 * 2
    bw, bh = bx1 - bx0, by1 - by0
    if bw < 16 or bh < 16:
        return None
    thu_muc.mkdir(parents=True, exist_ok=True)
    k = HE_SO_MAT_NA
    mw, mh = max(2, math.ceil(bw / k)), max(2, math.ceil(bh / k))
    chu_anh = _hinh_chu_de(r.replace, thu_muc) if r.replace else None

    moc = sorted({0.0, *(d[0] for d in doan), *(d[1] for d in doan)})
    anh_mat_na, anh_chu = {}, {}
    dong_m, dong_c = ["ffconcat version 1.0"], ["ffconcat version 1.0"]
    cuoi_m = cuoi_c = None
    cache_chu: dict = {}
    for a, b in zip(moc, moc[1:]):
        if b - a < 0.001:
            continue
        hop = tuple(sorted({(d[2] - bx0, d[3] - by0, d[4] - bx0, d[5] - by0) for d in doan if d[0] <= a + 1e-6 and d[1] >= b - 1e-6}))
        if hop not in anh_mat_na:
            im = Image.new("L", (mw, mh), 0)
            dr = ImageDraw.Draw(im)
            for x0, y0, x1, y1 in hop:
                dr.rectangle([max(0, x0 // k - LE_MAT_NA), max(0, y0 // k - LE_MAT_NA), min(mw - 1, x1 // k + LE_MAT_NA), min(mh - 1, y1 // k + LE_MAT_NA)], fill=255)
            ten = f"m{len(anh_mat_na):04d}.png"
            im.save(thu_muc / ten, compress_level=1)
            anh_mat_na[hop] = ten
            if chu_anh is not None:
                canvas = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                for x0, y0, x1, y1 in hop:
                    w, h = x1 - x0, y1 - y0
                    tl = min(w * 0.94 / chu_anh.width, h * 0.84 / chu_anh.height)
                    nw, nh = max(2, int(chu_anh.width * tl)), max(2, int(chu_anh.height * tl))
                    nho = cache_chu.get((nw, nh))
                    if nho is None:
                        nho = cache_chu[(nw, nh)] = chu_anh.resize((nw, nh), Image.LANCZOS)
                    canvas.alpha_composite(nho, (x0 + (w - nw) // 2, y0 + (h - nh) // 2))
                tc = f"c{len(anh_chu):04d}.png"
                canvas.save(thu_muc / tc, compress_level=1)
                anh_chu[hop] = tc
        dong_m += [f"file {anh_mat_na[hop]}", f"duration {b - a:.3f}"]
        cuoi_m = anh_mat_na[hop]
        if chu_anh is not None:
            dong_c += [f"file {anh_chu[hop]}", f"duration {b - a:.3f}"]
            cuoi_c = anh_chu[hop]
    if cuoi_m is None:
        return None
    dong_m.append(f"file {cuoi_m}")
    lst_m = thu_muc / "mat_na.ffconcat"
    lst_m.write_text("\n".join(dong_m) + "\n", encoding="utf-8")
    lst_c = None
    if chu_anh is not None and cuoi_c is not None:
        dong_c.append(f"file {cuoi_c}")
        lst_c = thu_muc / "chu.ffconcat"
        lst_c.write_text("\n".join(dong_c) + "\n", encoding="utf-8")
    nho_nhat = statistics.median(min(d[4] - d[2], d[5] - d[3]) for d in doan)         # cạnh ngắn điển hình của hộp (≈ chiều cao dòng chữ)
    he_so = max(2, min(12, round(nho_nhat / 3)))                                        # làm mờ bằng thu nhỏ: chữ cao ~3 điểm ảnh thì không đọc được
    return {"mat_na": lst_m, "chu": lst_c, "x": bx0, "y": by0, "w": bw, "h": bh, "mode": r.mode, "he_so": he_so}


def bo_loc(lop: dict, nguon: str, ra: str, nhan: str) -> list:
    """Các bước lọc ffmpeg che theo mặt nạ rồi đặt chữ đè. `lop` đã có thêm `i_mat_na` (và `i_chu` nếu có chữ đè): số thứ tự đầu vào ffmpeg."""
    x, y, w, h = lop["x"], lop["y"], lop["w"], lop["h"]
    if lop["mode"] == "box":
        hieu_ung = "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill"
    else:
        f = lop["he_so"]
        nw, nh = max(2, w // f), max(2, h // f)
        # Thu nhỏ tới mức chữ chỉ còn vài điểm đã đủ để không đọc được; boxblur chỉ làm mịn thêm và chỉ thêm khi hình đủ lớn cho nó (xem BOXBLUR_CANH_TOI_THIEU)
        lam_min = ",boxblur=1:1" if min(nw, nh) >= BOXBLUR_CANH_TOI_THIEU else ""
        hieu_ung = f"scale={nw}:{nh}{lam_min},scale={w}:{h}:flags=bilinear"
    sau_che = f"[{nhan}d]" if lop.get("i_chu") is not None else ra
    buoc = [f"{nguon}split[{nhan}a][{nhan}b]",
            f"[{nhan}b]crop={w}:{h}:{x}:{y},{hieu_ung}[{nhan}c]",
            f"[{lop['i_mat_na']}:v]scale={w}:{h}:flags=bilinear,format=gray[{nhan}m]",
            f"[{nhan}c][{nhan}m]alphamerge[{nhan}e]",
            f"[{nhan}a][{nhan}e]overlay={x}:{y}:eof_action=pass{sau_che}"]
    if lop.get("i_chu") is not None:
        buoc.append(f"{sau_che}[{lop['i_chu']}:v]overlay={x}:{y}:eof_action=pass{ra}")
    return buoc
