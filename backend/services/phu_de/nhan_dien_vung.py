"""Đoán vị trí logo / phụ đề cứng trong video bằng cách lấy mẫu vài khung hình (ffmpeg + numpy).

Chỉ là gợi ý để người dùng chỉnh lại, không phải OCR: không đọc được chữ, chỉ tìm vùng có nét chữ/logo.
"""

from concurrent.futures import ThreadPoolExecutor
import subprocess

from fastapi import HTTPException

from backend.services.he_thong.co_so_tac_vu import FFMPEG, _ffmpeg_in


SO_MAU = 16
RONG_KHUNG = 320
O_LUOI = 8                      # ô lưới dùng để gom vùng logo (pixel của khung nhỏ)


def _lay_khung(nguon: str, thoi_diem: float, rong: int, cao: int):
    ket_qua = subprocess.run(
        [FFMPEG, "-v", "error", "-nostdin", *_ffmpeg_in(nguon), "-ss", f"{thoi_diem:.2f}", "-i", nguon,
         "-frames:v", "1", "-vf", f"scale={rong}:{cao},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, timeout=30,
    )
    return ket_qua.stdout if len(ket_qua.stdout) == rong * cao else None


def _gom_thanh_phan(luoi):
    """Gom các ô bật liền kề (8 hướng) thành vùng; trả danh sách (hàng nhỏ, cột nhỏ, hàng lớn, cột lớn, số ô)."""
    so_hang, so_cot = len(luoi), len(luoi[0])
    da_tham = [[False] * so_cot for _ in range(so_hang)]
    ket_qua = []
    for h in range(so_hang):
        for c in range(so_cot):
            if not luoi[h][c] or da_tham[h][c]:
                continue
            ngan_xep, so_o = [(h, c)], 0
            da_tham[h][c] = True
            h0, c0, h1, c1 = h, c, h, c
            while ngan_xep:
                y, x = ngan_xep.pop()
                so_o += 1
                h0, c0, h1, c1 = min(h0, y), min(c0, x), max(h1, y), max(c1, x)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < so_hang and 0 <= nx < so_cot and luoi[ny][nx] and not da_tham[ny][nx]:
                            da_tham[ny][nx] = True
                            ngan_xep.append((ny, nx))
            ket_qua.append((h0, c0, h1, c1, so_o))
    return ket_qua


def tim_vung_logo_phu_de(nguon: str, thoi_luong: float, rong: int, cao: int) -> list[dict]:
    """Trả các vùng gợi ý {x, y, w, h, mode, label} (toạ độ 0..1)."""
    import numpy as np                                      # import lười: chỉ có trong requirements-local.txt

    if not thoi_luong or not rong or not cao:
        raise HTTPException(422, "Không đọc được thông tin video để tìm chữ/logo")
    w = RONG_KHUNG
    h = max(16, round(cao * w / rong / 2) * 2)
    cac_moc = [thoi_luong * (i + 0.5) / SO_MAU for i in range(SO_MAU)]
    with ThreadPoolExecutor(4) as pool:
        du_lieu_tho = [f for f in pool.map(lambda t: _lay_khung(nguon, t, w, h), cac_moc) if f]
    if len(du_lieu_tho) < 6:
        raise HTTPException(422, "Không lấy đủ khung hình mẫu để nhận diện")
    F = np.stack([np.frombuffer(f, np.uint8).reshape(h, w) for f in du_lieu_tho]).astype(np.float32)

    gx = np.abs(np.diff(F, axis=2, prepend=F[:, :, :1]))
    gy = np.abs(np.diff(F, axis=1, prepend=F[:, :1, :]))
    canh = (gx + gy) > 60                                   # cạnh sắc (nét chữ, viền logo)
    dau_ra = []

    # --- Logo / watermark: cạnh sắc xuất hiện gần như mọi khung hình ở cùng một chỗ ---
    tinh = (canh.mean(0) > 0.8) & (F.std(0) < 14)
    sh, sw = h // O_LUOI, w // O_LUOI
    cac_o = tinh[:sh * O_LUOI, :sw * O_LUOI].reshape(sh, O_LUOI, sw, O_LUOI).sum(axis=(1, 3)) >= 5
    luoi = cac_o.copy()                                     # nối các nét rời của cùng một logo
    luoi[1:, :] |= cac_o[:-1, :]; luoi[:-1, :] |= cac_o[1:, :]
    luoi[:, 1:] |= cac_o[:, :-1]; luoi[:, :-1] |= cac_o[:, 1:]
    cac_logo = []
    for h0, c0, h1, c1, n in _gom_thanh_phan(luoi.tolist()):
        ys, xs = np.nonzero(cac_o[h0:h1 + 1, c0:c1 + 1])          # khung bao lấy theo ô thật, không tính phần nở thêm
        if ys.size == 0:
            continue
        h0, h1, c0, c1 = h0 + ys.min(), h0 + ys.max(), c0 + xs.min(), c0 + xs.max()
        bw, bh = (c1 - c0 + 1) / sw, (h1 - h0 + 1) / sh
        cx, cy = (c0 + c1 + 1) / 2 / sw, (h0 + h1 + 1) / 2 / sh
        gan_ria = cx < 0.3 or cx > 0.7 or cy < 0.22 or cy > 0.78      # logo thường nằm ở rìa khung
        if 0.02 <= bw <= 0.5 and 0.02 <= bh <= 0.25 and gan_ria and n >= 3:
            cac_logo.append((n, h0, c0, h1, c1))
    for n, h0, c0, h1, c1 in sorted(cac_logo, reverse=True)[:3]:
        x, y = max(0, c0 * O_LUOI - 3) / w, max(0, h0 * O_LUOI - 3) / h
        x2, y2 = min(w, (c1 + 1) * O_LUOI + 3) / w, min(h, (h1 + 1) * O_LUOI + 3) / h
        nho = (x2 - x) < 0.3 and (y2 - y) <= 0.2
        dau_ra.append({"x": x, "y": y, "w": x2 - x, "h": y2 - y, "mode": "delogo" if nho else "blur", "label": "logo"})

    # --- Phụ đề cứng: nét trắng có viền tối, tập trung thành một dải ngang ở nửa dưới (hoặc đầu) khung ---
    sang = F > 170
    gan_toi = np.zeros_like(sang)
    toi = F < 70
    for dx in (-3, -2, 2, 3):                               # có điểm tối cạnh điểm sáng = nét chữ có viền
        gan_toi |= np.roll(toi, dx, axis=2)
    chu = canh & sang & gan_toi & ~tinh[None]
    cac_hang = chu.mean(axis=(0, 2))                        # mật độ nét chữ theo hàng, trung bình các khung
    lo = int(h * 0.35)
    mat_do = cac_hang[lo:]
    if mat_do.size and mat_do.max() >= 0.012:
        nguong = max(0.006, mat_do.max() * 0.3)
        cac_y = np.where(mat_do >= nguong)[0]
        # lấy dải liền nhau quanh đỉnh (cho phép khe hở nhỏ giữa các dòng)
        dinh = int(mat_do.argmax())
        tren = duoi = dinh
        khe = max(2, h // 40)
        for i in cac_y[cac_y < dinh][::-1]:
            if tren - i <= khe: tren = i
            else: break
        for i in cac_y[cac_y > dinh]:
            if i - duoi <= khe: duoi = i
            else: break
        dai = chu[:, lo + tren:lo + duoi + 1, :].mean(axis=(0, 1))
        cac_x = np.where(dai >= max(0.004, dai.max() * 0.15))[0]
        if cac_x.size:
            x0, x1 = int(np.percentile(cac_x, 1)), int(np.percentile(cac_x, 99))
            dem_x, dem_y = w * 0.03, h * 0.025
            x, x2 = max(0, x0 - dem_x) / w, min(w, x1 + dem_x) / w
            y, y2 = max(0, lo + tren - dem_y) / h, min(h, lo + duoi + 1 + dem_y) / h
            if x2 - x >= 0.12 and y2 - y >= 0.02:
                dau_ra.insert(0, {"x": x, "y": y, "w": x2 - x, "h": y2 - y, "mode": "blur", "label": "phụ đề"})

    return [{**r, **{k: round(float(r[k]), 4) for k in ("x", "y", "w", "h")}} for r in dau_ra]


# Tên tương thích chuyển tiếp
SAMPLES = SO_MAU
FRAME_W = RONG_KHUNG
CELL = O_LUOI
detect_regions = tim_vung_logo_phu_de
