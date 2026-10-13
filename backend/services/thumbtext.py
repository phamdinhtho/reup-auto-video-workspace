"""Thay chữ Trung trên ảnh bìa bằng tiếng Việt: OCR tại máy (RapidOCR) -> gom thành cụm -> dịch -> xoá chữ cũ -> vẽ chữ Việt.

Chạy tại máy, không gửi ảnh đi đâu (chỉ gửi đoạn chữ đã đọc được tới bộ dịch). Chỉ thay chữ lớn (tiêu đề, nhãn):
chữ nhỏ trên bao bì, số, ký hiệu giữ nguyên. Chữ cách điệu trên nền phức tạp không xoá sạch được nên **bỏ qua**
thay vì làm xấu ảnh; kết quả báo số cụm đã bỏ qua để người dùng duyệt.
"""

import threading
from pathlib import Path

from backend.services import burnsub

MIN_SCORE = 0.9           # độ tin cậy tối thiểu của OCR cho một dòng chữ
MIN_HEIGHT = 0.045        # chữ cao tối thiểu (tỉ lệ chiều cao ảnh): bỏ chữ nhỏ trên bao bì, nhãn phụ
MAX_PHRASES = 12          # số cụm chữ tối đa mỗi ảnh (chặn ảnh nhiễu làm gọi dịch nhiều)
MIN_INK = 0.06            # phần chữ trắng viền tối thiểu trong khung để coi là chữ trắng viền đen
FLAT_STD = 22             # độ lệch chuẩn màu của nền quanh khung nhỏ hơn mức này thì coi là nền phẳng

_engine = None
_engine_lock = threading.Lock()
_NEED = "Chưa cài thư viện đọc chữ trên ảnh. Chạy: pip install -r requirements-local.txt (rapidocr, onnxruntime, opencv-python-headless)."


def available() -> tuple:
    """(có dùng được không, lý do nếu không)."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        import rapidocr  # noqa: F401
    except ImportError:
        return False, _NEED
    if not burnsub.available():
        return False, "Không tìm thấy font để vẽ chữ (Arial hoặc DejaVu)."
    return True, ""


def _has_cjk(text: str) -> bool:
    return any("㐀" <= c <= "鿿" for c in text)


def _ocr():
    global _engine
    with _engine_lock:
        if _engine is None:
            from rapidocr import RapidOCR   # nhập muộn: nặng, và là thư viện tuỳ chọn
            _engine = RapidOCR()
        return _engine


# ---------------------------------------------------------------------------
# Gom các dòng OCR thành cụm (câu): "老一" + "辈美食谣言" cùng một tiêu đề, hai dòng bong bóng thoại cùng một câu
# ---------------------------------------------------------------------------
def _mergeable(a: dict, b: dict) -> bool:
    ax0, ay0, ax1, ay1 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
    bx0, by0, bx1, by1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    hmin, hmax = min(a["h"], b["h"]), max(a["h"], b["h"])
    if hmax > 1.6 * hmin:                      # khác cỡ chữ nhiều: không phải cùng một câu
        return False
    v_overlap = min(ay1, by1) - max(ay0, by0)
    h_gap = max(bx0 - ax1, ax0 - bx1, 0)
    if v_overlap >= 0.5 * hmin and h_gap <= 0.6 * hmax:    # cùng một dòng, sát nhau
        return True
    h_overlap = min(ax1, bx1) - max(ax0, bx0)
    v_gap = max(by0 - ay1, ay0 - by1, 0)
    return h_overlap >= 0.4 * min(a["w"], b["w"]) and v_gap <= 0.5 * hmin   # hai dòng xếp chồng


def group_lines(lines: list) -> list:
    """lines: [{text, x, y, w, h}] -> các cụm [{text, x, y, w, h, lines}], đọc theo thứ tự trên xuống, trái sang phải."""
    parent = list(range(len(lines)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            if _mergeable(lines[i], lines[j]):
                parent[find(i)] = find(j)
    groups: dict = {}
    for i, ln in enumerate(lines):
        groups.setdefault(find(i), []).append(ln)
    out = []
    for g in groups.values():
        row = max(1, min(x["h"] for x in g))   # tính trước: trong lúc sort, g tạm thời rỗng
        g.sort(key=lambda b: (round(b["y"] / row), b["x"]))
        x0, y0 = min(b["x"] for b in g), min(b["y"] for b in g)
        x1, y1 = max(b["x"] + b["w"] for b in g), max(b["y"] + b["h"] for b in g)
        out.append({"text": "".join(b["text"] for b in g), "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "lines": len(g)})
    out.sort(key=lambda p: (p["y"], p["x"]))
    return out


# ---------------------------------------------------------------------------
# Xoá chữ cũ và vẽ chữ Việt
# ---------------------------------------------------------------------------
def _outline_mask(roi, cv2, np):
    """Các mảng trắng nằm gọn trong khung (không chạm mép) = phần ruột chữ trắng viền đen.
    Trả (mặt nạ ruột chữ 0/1, tỉ lệ ruột chữ trong khung); người gọi giãn mặt nạ đúng độ dày viền."""
    rh, rw = roi.shape[:2]
    white = (roi.min(axis=2) > 235).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(white, connectivity=8)
    fill = np.zeros_like(white)
    for k in range(1, n):
        x, y, w, h, area = stats[k]
        touches = x == 0 or y == 0 or x + w >= rw or y + h >= rh
        if not touches and 40 < area < 0.5 * rh * rw:
            fill[lab == k] = 1
    ink = float(fill.sum()) / max(1, rh * rw)
    return fill, ink


def _flat_color(img, x0, y0, x1, y1, np):
    """Màu nền nếu vành đai quanh khung gần như một màu (nền phẳng), không thì None."""
    H, W = img.shape[:2]
    m = max(4, int((y1 - y0) * 0.08))
    ax0, ay0, ax1, ay1 = max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m)
    outer = img[ay0:ay1, ax0:ax1]
    ring = np.ones(outer.shape[:2], bool)
    ring[y0 - ay0:y1 - ay0, x0 - ax0:x1 - ax0] = False
    px = outer[ring]
    if len(px) < 50 or float(px.std(axis=0).max()) > FLAT_STD:
        return None
    return tuple(int(c) for c in np.median(px, axis=0))


def _wrap_fit(draw, text, font_for, w, h):
    """Chọn cỡ chữ lớn nhất sao cho chữ Việt (xuống tối đa 3 dòng) nằm gọn trong w x h; trả (font, dòng, cỡ)."""
    words = text.split()
    size = max(16, int(h * 0.95))
    while True:
        font = font_for(size)
        stroke = max(2, size // 10)
        lines, cur = [], ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if cur and draw.textlength(trial, font=font) + 2 * stroke > w:
                lines.append(cur)
                cur = wd
            else:
                cur = trial
        if cur:
            lines.append(cur)
        widest = max((draw.textlength(l, font=font) for l in lines), default=0) + 2 * stroke
        if (len(lines) <= 3 and widest <= w * 1.05 and len(lines) * size * 1.15 <= h * 1.35) or size <= 16:
            return font, lines, size, stroke
        size -= 3


def localize(src: Path, dst: Path, translate) -> dict:
    """Đọc ảnh src, thay chữ Trung lớn bằng tiếng Việt, ghi ra dst (JPEG).
    translate(list[str]) -> list[{"text", "src", "error"?}]. Trả {"phrases": [{zh, vi, mode}], "skipped": n}.
    Ném ValueError (thông báo tiếng Việt cho người dùng) khi không có chữ để thay."""
    ok, why = available()
    if not ok:
        raise RuntimeError(why)
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    # Đường dẫn Windows có chữ Hán: cv2.imread không đọc được, nên đọc bằng numpy
    img = cv2.imdecode(np.fromfile(str(src), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Không đọc được ảnh bìa này.")
    H, W = img.shape[:2]

    res = _ocr()(img)
    lines = []
    if res is not None and res.boxes is not None:
        for b, t, s in zip(res.boxes, res.txts, res.scores):
            x, y, w, h = cv2.boundingRect(np.array(b, dtype=np.int32))
            if s >= MIN_SCORE and h >= H * MIN_HEIGHT and _has_cjk(t):
                lines.append({"text": t, "x": x, "y": y, "w": w, "h": h})
    phrases = group_lines(lines)[:MAX_PHRASES]
    if not phrases:
        raise ValueError("Không thấy chữ Trung đủ lớn trên ảnh bìa này để thay.")

    tr = translate([p["text"] for p in phrases])
    if any(t.get("error") for t in tr):
        raise RuntimeError("Dịch chữ trên ảnh bị lỗi, hãy kiểm tra trang AI dịch rồi thử lại.")

    mask = np.zeros((H, W), np.uint8)
    banners, todo, report = [], [], []
    for p, t in zip(phrases, tr):
        pad = 8
        x0, y0 = max(0, p["x"] - pad), max(0, p["y"] - pad)
        x1, y1 = min(W, p["x"] + p["w"] + pad), min(H, p["y"] + p["h"] + pad)
        fill, ink = _outline_mask(img[y0:y1, x0:x1], cv2, np)
        if ink >= MIN_INK:                       # chữ trắng viền đen: xoá bằng inpaint đúng nét chữ
            r = max(4, int(p["h"] / p["lines"] * 0.09))
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
            m = cv2.dilate(fill * 255, k)
            mask[y0:y1, x0:x1] = np.maximum(mask[y0:y1, x0:x1], m)
            todo.append((p, t["text"], "outline", None))
            report.append({"zh": p["text"], "vi": t["text"], "mode": "outline"})
            continue
        color = _flat_color(img, x0, y0, x1, y1, np)
        if color is not None:                    # nền phẳng (ví dụ nhãn xếp hạng): phủ màu nền rồi vẽ chữ
            banners.append((x0, y0, x1, y1, color))
            todo.append((p, t["text"], "flat", color))
            report.append({"zh": p["text"], "vi": t["text"], "mode": "flat"})
    skipped = len(phrases) - len(todo)
    if not todo:
        raise ValueError("Chữ trên ảnh này là chữ cách điệu trên nền phức tạp, chưa thay sạch được nên giữ nguyên.")

    clean = cv2.inpaint(img, mask, 7, cv2.INPAINT_TELEA) if mask.any() else img.copy()
    for x0, y0, x1, y1, color in banners:
        cv2.rectangle(clean, (x0, y0), (x1, y1), color, -1)

    pil = Image.fromarray(cv2.cvtColor(clean, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil)
    fpath, _ = burnsub.font_path("Arial", True)

    def font_for(size):
        return ImageFont.truetype(fpath, size)

    for p, text, mode, color in todo:
        font, rows, size, stroke = _wrap_fit(draw, text, font_for, p["w"], p["h"])
        if mode == "outline":
            fill_c, stroke_c = "white", "black"
        else:
            lum = 0.299 * color[2] + 0.587 * color[1] + 0.114 * color[0]   # color là BGR
            fill_c, stroke_c = ("black", "white") if lum > 150 else ("white", "black")
            stroke = max(1, stroke // 2)
        line_h = size * 1.15
        y = p["y"] + (p["h"] - len(rows) * line_h) / 2
        for row in rows:
            tw = draw.textlength(row, font=font)
            draw.text((p["x"] + (p["w"] - tw) / 2, y), row, font=font, fill=fill_c, stroke_width=stroke, stroke_fill=stroke_c)
            y += line_h
    dst.parent.mkdir(parents=True, exist_ok=True)
    pil.save(dst, "JPEG", quality=92)
    return {"phrases": report, "skipped": skipped}
