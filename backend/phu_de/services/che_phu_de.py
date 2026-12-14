"""Che phụ đề cứng của video gốc đúng chỗ và đúng lúc, kể cả khi phụ đề nhảy lên xuống.

Từ kết quả dò vị trí chữ ở từng khung (`vi_tri_chu`) dựng kế hoạch che: các đoạn [bắt đầu, kết thúc, trên, dưới] (giây, tỉ lệ chiều
cao khung). Khi dựng video, mỗi đoạn là một hình chữ nhật che ở đúng vị trí lúc đó. Làm bằng ảnh mặt nạ (như phụ đề in bằng Pillow):
một chuỗi ảnh trắng/đen ghép theo thời gian, ffmpeg dùng `alphamerge` để chỉ phần trắng của vùng đã xoá chữ (hoặc hộp đen) được chồng lên
hình. Cách này không bị giới hạn số đoạn (biểu thức `enable=between(...)` dài quá giới hạn dòng lệnh khi có hàng trăm đoạn).

Chế độ `blur` (giao diện ghi "Xoá"): từ 20/11/2026 xoá bằng delogo thay cho làm mờ (người dùng: làm mờ "vẫn còn chữ mờ mờ"), xem `xoa_delogo`. delogo lấp vùng
bằng điểm ảnh ngay ngoài vùng nên mỗi DẢI CON mà phụ đề từng chiếm được xoá riêng (`cac_dai_con`), không xoá cả vùng bao của mọi đoạn (phụ đề có lúc nhảy
lên cao thì vùng bao cao gần nửa khung, phần lấp sẽ lấy từ những hàng rất xa).

Chỉ che ĐÚNG đoạn có chữ (30/11/2026, người dùng: "che phụ đề gốc hiện tại đang che hết ngang của khung hình luôn làm mất thẩm mỹ, tôi chỉ muốn che đoạn
phụ đề gốc thôi"): bộ dò đo thêm bề ngang dòng chữ (`vi_tri_chu.be_ngang`), mỗi đoạn che thành [bắt đầu, kết thúc, trên, dưới, trái, phải] và câu dài / ngắn
khác nhau được tách thành đoạn riêng, nên mặt nạ là hộp vừa câu đang hiện, hai mép trái / phải mờ dần (`DOC_MEP`) cho khỏi thành vệt cắt cứng. Đoạn che cũ chỉ
có 4 số (kết quả dò trước bản v3) thì vẫn là cả bề ngang.
"""

import math
from pathlib import Path

from backend.dung_video.services import xoa_delogo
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
DAI_CON_TOI_DA = 6             # số dải con xoá riêng tối đa (mỗi dải thêm một nhánh lọc); nhiều hơn thì gộp hai dải gần nhau nhất
KHE_GOP_DAI = 6                # hai dải con cách nhau không quá chừng này điểm ảnh thì gộp làm một
CUNG_NGANG = 0.06              # hai khung là cùng một câu khi mép trái và mép phải dòng chữ lệch không quá tỉ lệ này của bề rộng; lệch hơn (câu
                               # dài / ngắn khác) thì tách đoạn che để hộp vừa từng câu
LE_NGANG = 0.025               # che rộng thêm mỗi bên dòng chữ (tỉ lệ bề rộng): nét mảnh ở hai đầu câu, viền chữ
RONG_TOI_THIEU = 0.06          # hộp che không hẹp hơn mức này (tỉ lệ bề rộng)
DOC_MEP = 0.02                 # mép trái / phải của hộp che mờ dần trong bề rộng này (tỉ lệ bề rộng), nằm NGOÀI hộp nên chữ vẫn bị che kín


def _gan(a, b) -> bool:
    return abs(vi_tri_chu.tam(a) - vi_tri_chu.tam(b)) <= CUNG_VI_TRI and abs((a[1] - a[0]) - (b[1] - b[0])) <= CUNG_CAO


def _ngang(d) -> tuple:
    """(trái, phải) của một dải đã dò; kết quả dò cũ (trước v3, chỉ [trên, dưới, điểm]) thì cả bề rộng."""
    return (float(d[3]), float(d[4])) if len(d) >= 5 else (0.0, 1.0)


def _cung_cau(a: tuple, b: tuple) -> bool:
    return abs(a[0] - b[0]) <= CUNG_NGANG and abs(a[1] - b[1]) <= CUNG_NGANG


def ke_hoach(khung_dai: list, buoc: float, thoi_luong: float | None = None) -> list:
    """Các đoạn che [bắt đầu, kết thúc, trên, dưới, trái, phải] từ kết quả dò từng khung (khung i ứng với giây i*buoc; trên/dưới theo tỉ lệ
    chiều cao, trái/phải theo tỉ lệ bề rộng). Chỉ tính dải nằm trong vùng phụ đề (loại đồng hồ, tiêu đề đoạn...). Các khung liền nhau cùng vị
    trí và cùng bề ngang (cùng một câu) gộp làm một đoạn; bề ngang của đoạn gồm cả khung liền trước / sau cùng chỗ, để lúc chuyển câu (giữa hai
    lần lấy mẫu) hộp che phủ cả câu cũ lẫn câu mới. Rỗng khi bộ dò gần như không thấy chữ (người gọi dùng dải cố định)."""
    vung = vi_tri_chu.vung_phu_de(khung_dai)
    chon = vi_tri_chu.chon_dai(khung_dai, vung)
    if vi_tri_chu.do_phu(khung_dai, chon) < vi_tri_chu.DO_PHU_TOI_THIEU:
        return []
    n = len(khung_dai)
    dai = [tuple(khung_dai[i][chon[i]][:2]) if chon[i] is not None else None for i in range(n)]
    ngang = [_ngang(khung_dai[i][chon[i]]) if chon[i] is not None else None for i in range(n)]
    for i in range(1, n - 1):                  # một khung trống nằm giữa hai khung cùng vị trí: dò sót, nối liền
        if dai[i] is None and dai[i - 1] and dai[i + 1] and _gan(dai[i - 1], dai[i + 1]):
            dai[i] = (min(dai[i - 1][0], dai[i + 1][0]), max(dai[i - 1][1], dai[i + 1][1]))
            ngang[i] = (min(ngang[i - 1][0], ngang[i + 1][0]), max(ngang[i - 1][1], ngang[i + 1][1]))
    ket_qua, i = [], 0
    while i < n:
        if dai[i] is None:
            i += 1
            continue
        j, tren, duoi = i, dai[i][0], dai[i][1]
        while j + 1 < n and dai[j + 1] is not None and _gan((tren, duoi), dai[j + 1]) and _cung_cau(ngang[i], ngang[j + 1]):
            j += 1
            tren, duoi = min(tren, dai[j][0]), max(duoi, dai[j][1])
        trai, phai = min(ngang[k][0] for k in range(i, j + 1)), max(ngang[k][1] for k in range(i, j + 1))
        for k in (i - 1, j + 1):
            if 0 <= k < n and dai[k] is not None and _gan((tren, duoi), dai[k]):
                trai, phai = min(trai, ngang[k][0]), max(phai, ngang[k][1])
        bat_dau = max(0.0, i * buoc - LE_DAU)
        ket_thuc = (j + 1) * buoc + LE_CUOI
        if thoi_luong:
            ket_thuc = min(ket_thuc, float(thoi_luong))
        tren, duoi = max(0.0, tren - LE_DAI), min(1.0, duoi + LE_DAI)
        if duoi - tren < CAO_TOI_THIEU:
            tam = (tren + duoi) / 2
            tren, duoi = max(0.0, tam - CAO_TOI_THIEU / 2), min(1.0, tam + CAO_TOI_THIEU / 2)
        trai, phai = max(0.0, trai - LE_NGANG), min(1.0, phai + LE_NGANG)
        if phai - trai < RONG_TOI_THIEU:
            tam = (trai + phai) / 2
            trai, phai = max(0.0, tam - RONG_TOI_THIEU / 2), min(1.0, tam + RONG_TOI_THIEU / 2)
        ket_qua.append([round(bat_dau, 2), round(ket_thuc, 2), round(tren, 4), round(duoi, 4), round(trai, 4), round(phai, 4)])
        i = j + 1
    return ket_qua


def _mep_px(rong: int) -> int:
    return max(1, round(DOC_MEP * rong))


def _hop_px(d: tuple, rong: int, cao: int, y0: int, hh: int) -> tuple:
    """Hộp che của một đoạn theo điểm ảnh của ảnh mặt nạ (rong x hh, hàng tính từ y0): (trái, phải, trên, dưới), phải/dưới không tính."""
    return (max(0, math.floor(d[4] * rong)), min(rong, math.ceil(d[5] * rong)),
            max(0, math.floor(d[2] * cao) - y0), min(hh, math.ceil(d[3] * cao) - y0))


def dung_mat_na(cua_so: list, rong: int, cao: int, thu_muc: Path):
    """Ảnh mặt nạ cho ffmpeg. Trả (đường dẫn danh sách concat, y0, cao_vung): vùng hình cần xử lý là các hàng [y0, y0+cao_vung) toàn
    chiều rộng (bao mọi đoạn), mặt nạ trắng ở hộp cần che (chỉ đoạn có chữ, hai mép trái / phải mờ dần ra ngoài trong `DOC_MEP`). None nếu không
    có đoạn nào hợp lệ."""
    import numpy as np
    from PIL import Image

    doan = _doan_hop_le(cua_so)
    if not doan:
        return None
    y0, hh = _vung_xu_ly(doan, cao)
    if hh < 16:
        return None
    thu_muc.mkdir(parents=True, exist_ok=True)
    mep = _mep_px(rong)
    cot = np.arange(rong, dtype=np.float32)
    moc = sorted({0.0, *(d[0] for d in doan), *(d[1] for d in doan)})
    anh, dong = {}, ["ffconcat version 1.0"]
    cuoi = None
    for a, b in zip(moc, moc[1:]):
        if b - a < 0.001:
            continue
        hop = tuple(sorted({_hop_px(d, rong, cao, y0, hh) for d in doan if d[0] <= a + 1e-6 and d[1] >= b - 1e-6}))
        if hop not in anh:
            m = np.zeros((hh, rong), np.float32)
            for x0, x1, t, d in hop:
                doc = np.clip(np.minimum(cot - x0, x1 - 1 - cot) / mep + 1.0, 0.0, 1.0)    # 1 trong hộp, giảm dần về 0 trong `mep` điểm ngoài hộp
                m[t:max(t + 1, d)] = np.maximum(m[t:max(t + 1, d)], doc)
            im = Image.fromarray(np.round(m * 255).astype(np.uint8), "L")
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


def _doan_hop_le(cua_so: list | None) -> list:
    """Các đoạn che hợp lệ [(bắt đầu, kết thúc, trên, dưới, trái, phải)] (bỏ dòng hỏng, đoạn ngược, dải ra ngoài khung). Đoạn 4 số (trước khi
    có bề ngang) là cả bề rộng."""
    doan = []
    for c in cua_so or []:
        try:
            so = [float(x) for x in c]
        except (TypeError, ValueError):
            continue
        if len(so) == 4:
            so += [0.0, 1.0]
        if len(so) != 6:
            continue
        a, b, tren, duoi, trai, phai = so
        if b > a and 0.0 <= tren < duoi <= 1.0 and 0.0 <= trai < phai <= 1.0:
            doan.append((a, b, tren, duoi, trai, phai))
    return doan


def _vung_xu_ly(doan: list, cao: int) -> tuple:
    """(y0, chiều cao) của vùng bao mọi đoạn, pixel chẵn."""
    y0 = max(0, int(math.floor(min(d[2] for d in doan) * cao)) // 2 * 2)
    y1 = min(cao, int(math.ceil(max(d[3] for d in doan) * cao) + 1) // 2 * 2)
    return y0, y1 - y0


def cac_dai_con(cua_so: list | None, cao: int) -> list:
    """Các khoảng hàng [trên, dưới) RỜI NHAU (tính từ y0 của vùng xử lý, pixel chẵn, nằm trong [0, cao vùng)) mà phụ đề từng chiếm: gộp các đoạn che
    chồng hoặc sát nhau (cách nhau không quá KHE_GOP_DAI điểm). Quá DAI_CON_TOI_DA dải thì gộp hai dải có khe nhỏ nhất. Rỗng nếu không có đoạn hợp lệ."""
    doan = _doan_hop_le(cua_so)
    if not doan:
        return []
    y0, hh = _vung_xu_ly(doan, cao)
    khoang = sorted({(max(0, math.floor(d[2] * cao) - y0) // 2 * 2, min(hh, (math.ceil(d[3] * cao) - y0 + 1) // 2 * 2)) for d in doan})
    gop: list = []
    for t, d in khoang:
        if gop and t <= gop[-1][1] + KHE_GOP_DAI:
            gop[-1][1] = max(gop[-1][1], d)
        else:
            gop.append([t, d])
    while len(gop) > DAI_CON_TOI_DA:
        i = min(range(len(gop) - 1), key=lambda k: gop[k + 1][0] - gop[k][1])
        gop[i][1] = gop[i + 1][1]
        del gop[i + 1]
    return [(t, d) for t, d in gop if d - t >= 2]


def dai_dat_phu_de(cua_so: list | None, dai_co_dinh: tuple):
    """Hàm (bắt đầu, kết thúc) giây -> (trên, dưới) tỉ lệ chiều cao: dải mà phụ đề MỚI nên nằm vào để trùng chỗ phụ đề gốc bị che.
    Có đoạn che hợp lệ thì lấy đoạn trùng thời gian nhiều nhất với dòng (không trùng đoạn nào, ví dụ gốc ngừng nói, thì lấy đoạn gần
    nhất theo thời gian để chữ không nhảy khỏi chỗ cũ); không có thì dùng `dai_co_dinh`."""
    doan = _doan_hop_le(cua_so)

    def tim(bat_dau: float, ket_thuc: float) -> tuple:
        if not doan:
            return dai_co_dinh
        tot = max(doan, key=lambda d: (min(d[1], ket_thuc) - max(d[0], bat_dau), -max(d[0] - ket_thuc, bat_dau - d[1], 0.0)))
        return tot[2], tot[3]
    return tim


def bo_loc(che_do: str, y0: int, hh: int, chi_so_mat_na: int, nguon: str = "[0:v:0]", ra: str = "[r0]", rong: int | None = None,
           cao: int | None = None, cua_so: list | None = None) -> list:
    """Các bước lọc ffmpeg che theo mặt nạ (đầu vào số `chi_so_mat_na`, cỡ rong x hh; vùng xử lý là các hàng [y0, y0+hh)); kết quả mang nhãn `ra`.
    `box`: phủ đen cả vùng xử lý, chỉ phần trắng của mặt nạ được chồng lên. Chế độ khác (`blur`, giao diện "Xoá"): mỗi dải con của `cua_so`
    (`cac_dai_con`) xoá bằng delogo trên hình đầy đủ, chỉ trong bề ngang bao các hộp che của dải đó (`_ngang_dai_con`), rồi cắt ra, ghép với đúng
    phần tương ứng của mặt nạ, chồng lần lượt lên hình; cần `rong`, `cao` (cỡ hình) để đặt delogo."""
    if che_do == "box":
        return [f"{nguon}split[cpa][cpb]",
                f"[cpb]crop=iw:{hh}:0:{y0},drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill[cpc]",
                f"[{chi_so_mat_na}:v]format=gray[cpm]",
                "[cpc][cpm]alphamerge[cpd]",
                f"[cpa][cpd]overlay=0:{y0}:eof_action=pass{ra}"]
    if not rong or not cao:
        raise ValueError("Xoá phụ đề bằng delogo cần cỡ hình (rong, cao)")
    dai = [(t, d) for t, d in (cac_dai_con(cua_so, cao) if cua_so else [(0, hh)]) if d <= hh] or [(0, hh)]
    n = len(dai)
    buoc = [f"{nguon}split={n + 1}[cpa]" + "".join(f"[cpx{k}]" for k in range(n)),
            f"[{chi_so_mat_na}:v]format=gray" + (f",split={n}" if n > 1 else "") + "".join(f"[cpm{k}]" for k in range(n))]
    hien = "[cpa]"
    for k, (t, d) in enumerate(dai):
        y, h = y0 + t, d - t
        x, w = _ngang_dai_con(cua_so, t, d, rong, cao)
        nhan_ra = ra if k == n - 1 else f"[cpo{k}]"
        buoc += [xoa_delogo.bo_loc_vung(f"[cpx{k}]", f"[cpc{k}]", x, y, w, h, rong, cao, min_ngang=True),
                 f"[cpm{k}]crop={w}:{h}:{x}:{t}[cpn{k}]",
                 f"[cpc{k}][cpn{k}]alphamerge[cpd{k}]",
                 f"{hien}[cpd{k}]overlay={x}:{y}:eof_action=pass{nhan_ra}"]
        hien = nhan_ra
    return buoc


def _ngang_dai_con(cua_so: list | None, t: int, d: int, rong: int, cao: int) -> tuple:
    """(x, rộng) điểm ảnh chẵn: bề ngang bao mọi hộp che (cả phần mép mờ) của các đoạn nằm trong dải con [t, d) (`cac_dai_con`, tính từ y0 của
    vùng xử lý). Chỉ xoá trong bề ngang này: phần lấp của delogo lấy cả điểm ảnh hai bên câu, không kéo vệt ra cả chiều ngang khung. Không có
    đoạn nào thì cả bề rộng."""
    doan = _doan_hop_le(cua_so)
    if not doan:
        return 0, rong
    y0, _ = _vung_xu_ly(doan, cao)
    mep = _mep_px(rong)
    xs = [(math.floor(c[4] * rong) - mep, math.ceil(c[5] * rong) + mep) for c in doan
          if math.floor(c[2] * cao) - y0 < d and math.ceil(c[3] * cao) - y0 > t]
    if not xs:
        return 0, rong
    x0 = max(0, min(a for a, _ in xs)) // 2 * 2
    x1 = min(rong, (max(b for _, b in xs) + 1) // 2 * 2)
    return x0, x1 - x0


def _thong_so_do(item: dict) -> tuple:
    """(đường dẫn video, thông tin ffprobe, thời lượng, nhịp quét, khoá kết quả dò đã lưu) của một mục Kho."""
    from backend.kho_video.services import kho as lib
    from backend.shared.tac_vu.co_so_tac_vu import _do_file
    video, _ = lib.source_path(item["id"])
    info = _do_file(video)
    thoi_luong = float(info.get("duration") or item.get("duration") or 0)
    buoc = vi_tri_chu.buoc_quet(thoi_luong)
    return video, info, thoi_luong, buoc, vi_tri_chu.khoa_quet(item.get("size"), buoc)


def da_do(item: dict) -> bool:
    """Video này đã có kết quả dò lưu sẵn chưa: có thì `cua_so_cho_muc` trả ngay (~0,2 giây), chưa thì nó phải quét cả video (3,5 đến 8 phút với phim ~3 giờ)."""
    from backend.kho_video.services import kho as lib
    try:
        return lib.get_scan(item["id"], _thong_so_do(item)[4]) is not None
    except Exception:
        return False


def cua_so_cho_muc(item: dict, job: dict | None = None, tien_do=None) -> list | None:
    """Các đoạn che cho một mục Kho: dùng kết quả dò đã lưu (lần đọc chữ trên hình) hoặc quét video ngay bây giờ rồi lưu lại.
    None khi không dò được (video không có chữ viền tối): người gọi che bằng dải cố định. `tien_do(0..1)`: báo tiến độ lúc phải quét
    (video 71 phút mất ~5 phút; trước 17/11/2026 không báo gì nên giao diện đứng yên ở chữ của bước trước)."""
    from backend.kho_video.services import kho as lib
    from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP
    from backend.database.luu_tru import tao_ma_moi
    import shutil

    video, info, thoi_luong, buoc, key = _thong_so_do(item)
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
