"""Đoán vị trí logo / phụ đề cứng trong video bằng cách lấy mẫu vài khung hình (ffmpeg + numpy).

Chỉ là gợi ý để người dùng chỉnh lại, không phải OCR: không đọc được chữ, chỉ tìm vùng có nét chữ/logo.
"""

from concurrent.futures import ThreadPoolExecutor
import subprocess

from fastapi import HTTPException

from backend.services.jobs import FFMPEG, _ffmpeg_in


SAMPLES = 16
FRAME_W = 320
CELL = 8                      # ô lưới dùng để gom vùng logo (pixel của khung nhỏ)


def _grab(src: str, t: float, w: int, h: int):
    out = subprocess.run(
        [FFMPEG, "-v", "error", "-nostdin", *_ffmpeg_in(src), "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1",
         "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, timeout=30,
    )
    return out.stdout if len(out.stdout) == w * h else None


def _components(grid):
    """Gom các ô bật liền kề (8 hướng) thành vùng; trả danh sách (hàng nhỏ, cột nhỏ, hàng lớn, cột lớn, số ô)."""
    rows, cols = len(grid), len(grid[0])
    seen = [[False] * cols for _ in range(rows)]
    found = []
    for r in range(rows):
        for c in range(cols):
            if not grid[r][c] or seen[r][c]:
                continue
            stack, cells = [(r, c)], 0
            seen[r][c] = True
            r0, c0, r1, c1 = r, c, r, c
            while stack:
                y, x = stack.pop()
                cells += 1
                r0, c0, r1, c1 = min(r0, y), min(c0, x), max(r1, y), max(c1, x)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < rows and 0 <= nx < cols and grid[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            stack.append((ny, nx))
            found.append((r0, c0, r1, c1, cells))
    return found


def detect_regions(src: str, duration: float, width: int, height: int) -> list[dict]:
    """Trả các vùng gợi ý {x, y, w, h, mode, label} (toạ độ 0..1)."""
    import numpy as np                                      # import lười: chỉ có trong requirements-local.txt

    if not duration or not width or not height:
        raise HTTPException(422, "Không đọc được thông tin video để tìm chữ/logo")
    w = FRAME_W
    h = max(16, round(height * w / width / 2) * 2)
    times = [duration * (i + 0.5) / SAMPLES for i in range(SAMPLES)]
    with ThreadPoolExecutor(4) as pool:
        raw = [f for f in pool.map(lambda t: _grab(src, t, w, h), times) if f]
    if len(raw) < 6:
        raise HTTPException(422, "Không lấy đủ khung hình mẫu để phân tích")
    F = np.stack([np.frombuffer(f, np.uint8).reshape(h, w) for f in raw]).astype(np.float32)

    gx = np.abs(np.diff(F, axis=2, prepend=F[:, :, :1]))
    gy = np.abs(np.diff(F, axis=1, prepend=F[:, :1, :]))
    edge = (gx + gy) > 60                                   # cạnh sắc (nét chữ, viền logo)
    out = []

    # --- Logo / watermark: cạnh sắc xuất hiện gần như mọi khung hình ở cùng một chỗ ---
    static = (edge.mean(0) > 0.8) & (F.std(0) < 14)
    ch, cw = h // CELL, w // CELL
    cells = static[:ch * CELL, :cw * CELL].reshape(ch, CELL, cw, CELL).sum(axis=(1, 3)) >= 5
    grid = cells.copy()                                     # nối các nét rời của cùng một logo
    grid[1:, :] |= cells[:-1, :]; grid[:-1, :] |= cells[1:, :]
    grid[:, 1:] |= cells[:, :-1]; grid[:, :-1] |= cells[:, 1:]
    logos = []
    for r0, c0, r1, c1, n in _components(grid.tolist()):
        ys, xs = np.nonzero(cells[r0:r1 + 1, c0:c1 + 1])          # khung bao lấy theo ô thật, không tính phần nở thêm
        if ys.size == 0:
            continue
        r0, r1, c0, c1 = r0 + ys.min(), r0 + ys.max(), c0 + xs.min(), c0 + xs.max()
        bw, bh = (c1 - c0 + 1) / cw, (r1 - r0 + 1) / ch
        cx, cy = (c0 + c1 + 1) / 2 / cw, (r0 + r1 + 1) / 2 / ch
        near_edge = cx < 0.3 or cx > 0.7 or cy < 0.22 or cy > 0.78      # logo thường nằm ở rìa khung
        if 0.02 <= bw <= 0.5 and 0.02 <= bh <= 0.25 and near_edge and n >= 3:
            logos.append((n, r0, c0, r1, c1))
    for n, r0, c0, r1, c1 in sorted(logos, reverse=True)[:3]:
        x, y = max(0, c0 * CELL - 3) / w, max(0, r0 * CELL - 3) / h
        x2, y2 = min(w, (c1 + 1) * CELL + 3) / w, min(h, (r1 + 1) * CELL + 3) / h
        small = (x2 - x) < 0.3 and (y2 - y) <= 0.2
        out.append({"x": x, "y": y, "w": x2 - x, "h": y2 - y, "mode": "delogo" if small else "blur", "label": "logo"})

    # --- Phụ đề cứng: nét trắng có viền tối, tập trung thành một dải ngang ở nửa dưới (hoặc đầu) khung ---
    bright = F > 170
    near_dark = np.zeros_like(bright)
    dark = F < 70
    for dx in (-3, -2, 2, 3):                               # có điểm tối cạnh điểm sáng = nét chữ có viền
        near_dark |= np.roll(dark, dx, axis=2)
    text = edge & bright & near_dark & ~static[None]
    rows = text.mean(axis=(0, 2))                           # mật độ nét chữ theo hàng, trung bình các khung
    lo = int(h * 0.35)
    prof = rows[lo:]
    if prof.size and prof.max() >= 0.012:
        thr = max(0.006, prof.max() * 0.3)
        ys = np.where(prof >= thr)[0]
        # lấy dải liền nhau quanh đỉnh (cho phép khe hở nhỏ giữa các dòng)
        peak = int(prof.argmax())
        top = bot = peak
        gap = max(2, h // 40)
        for i in ys[ys < peak][::-1]:
            if top - i <= gap: top = i
            else: break
        for i in ys[ys > peak]:
            if i - bot <= gap: bot = i
            else: break
        band = text[:, lo + top:lo + bot + 1, :].mean(axis=(0, 1))
        xs = np.where(band >= max(0.004, band.max() * 0.15))[0]
        if xs.size:
            x0, x1 = int(np.percentile(xs, 1)), int(np.percentile(xs, 99))
            padx, pady = w * 0.03, h * 0.025
            x, x2 = max(0, x0 - padx) / w, min(w, x1 + padx) / w
            y, y2 = max(0, lo + top - pady) / h, min(h, lo + bot + 1 + pady) / h
            if x2 - x >= 0.12 and y2 - y >= 0.02:
                out.insert(0, {"x": x, "y": y, "w": x2 - x, "h": y2 - y, "mode": "blur", "label": "phụ đề"})

    return [{**r, **{k: round(float(r[k]), 4) for k in ("x", "y", "w", "h")}} for r in out]
