"""Thay chữ Trung trên ảnh bìa bằng tiếng Việt: OCR tại máy (RapidOCR) -> gom thành cụm -> dịch -> xoá chữ cũ -> vẽ chữ Việt.

Chạy tại máy, không gửi ảnh đi đâu (chỉ gửi đoạn chữ đã đọc được tới bộ dịch). Chỉ thay chữ lớn (tiêu đề, nhãn):
chữ nhỏ trên bao bì, số, ký hiệu giữ nguyên. Chữ cách điệu trên nền phức tạp không xoá sạch được nên **bỏ qua**
thay vì làm xấu ảnh; kết quả báo số cụm đã bỏ qua để người dùng duyệt.
"""

import threading
from pathlib import Path

from backend.services.phu_de import dot_phu_de

DIEM_TOI_THIEU = 0.9        # độ tin cậy tối thiểu của OCR cho một dòng chữ
CHIEU_CAO_TOI_THIEU = 0.045 # chữ cao tối thiểu (tỉ lệ chiều cao ảnh): bỏ chữ nhỏ trên bao bì, nhãn phụ
SO_CUM_TOI_DA = 12          # số cụm chữ tối đa mỗi ảnh (chặn ảnh nhiễu làm gọi dịch nhiều)
TI_LE_CHU_TOI_THIEU = 0.06  # phần chữ trắng viền tối thiểu trong khung để coi là chữ trắng viền đen
DO_LECH_NEN_PHANG = 22      # độ lệch chuẩn màu của nền quanh khung nhỏ hơn mức này thì coi là nền phẳng

_may_ocr_instance = None
_khoa_may_ocr = threading.Lock()
_THONG_BAO_THIEU = "Chưa cài thư viện đọc chữ trên ảnh. Chạy: pip install -r requirements-local.txt (rapidocr, onnxruntime, opencv-python-headless)."


def san_sang() -> tuple:
    """(có dùng được không, lý do nếu không)."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        import rapidocr  # noqa: F401
    except ImportError:
        return False, _THONG_BAO_THIEU
    if not dot_phu_de.available():
        return False, "Không tìm thấy font để vẽ chữ (Arial hoặc DejaVu)."
    return True, ""


def _co_chu_han(van_ban: str) -> bool:
    return any("㐀" <= c <= "鿿" for c in van_ban)


def _lay_may_ocr():
    global _may_ocr_instance
    with _khoa_may_ocr:
        if _may_ocr_instance is None:
            from rapidocr import RapidOCR   # nhập muộn: nặng, và là thư viện tuỳ chọn
            _may_ocr_instance = RapidOCR()
        return _may_ocr_instance


def _co_the_gop(a: dict, b: dict) -> bool:
    ax0, ay0, ax1, ay1 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
    bx0, by0, bx1, by1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    hmin, hmax = min(a["h"], b["h"]), max(a["h"], b["h"])
    if hmax > 1.6 * hmin:                      # khác cỡ chữ nhiều: không phải cùng một câu
        return False
    chenh_doc = min(ay1, by1) - max(ay0, by0)
    khoang_ngang = max(bx0 - ax1, ax0 - bx1, 0)
    if chenh_doc >= 0.5 * hmin and khoang_ngang <= 0.6 * hmax:    # cùng một dòng, sát nhau
        return True
    chenh_ngang = min(ax1, bx1) - max(ax0, bx0)
    khoang_doc = max(by0 - ay1, ay0 - by1, 0)
    return chenh_ngang >= 0.4 * min(a["w"], b["w"]) and khoang_doc <= 0.5 * hmin   # hai dòng xếp chồng


def nhom_dong(cac_dong: list) -> list:
    """cac_dong: [{text, x, y, w, h}] -> các cụm [{text, x, y, w, h, lines}], đọc theo thứ tự trên xuống, trái sang phải."""
    cha = list(range(len(cac_dong)))

    def tim_goc(i):
        while cha[i] != i:
            cha[i] = cha[cha[i]]
            i = cha[i]
        return i

    for i in range(len(cac_dong)):
        for j in range(i + 1, len(cac_dong)):
            if _co_the_gop(cac_dong[i], cac_dong[j]):
                cha[tim_goc(i)] = tim_goc(j)
    nhom: dict = {}
    for i, dong in enumerate(cac_dong):
        nhom.setdefault(tim_goc(i), []).append(dong)
    ket_qua = []
    for g in nhom.values():
        chieu_cao_dong = max(1, min(x["h"] for x in g))
        g.sort(key=lambda b: (round(b["y"] / chieu_cao_dong), b["x"]))
        x0, y0 = min(b["x"] for b in g), min(b["y"] for b in g)
        x1, y1 = max(b["x"] + b["w"] for b in g), max(b["y"] + b["h"] for b in g)
        ket_qua.append({"text": "".join(b["text"] for b in g), "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "lines": len(g)})
    ket_qua.sort(key=lambda p: (p["y"], p["x"]))
    return ket_qua


def _mat_na_vien(vung, cv2, np):
    """Các mảng trắng nằm gọn trong khung (không chạm mép) = phần ruột chữ trắng viền đen.
    Trả (mặt nạ ruột chữ 0/1, tỉ lệ ruột chữ trong khung); người gọi giãn mặt nạ đúng độ dày viền."""
    rh, rw = vung.shape[:2]
    trang = (vung.min(axis=2) > 235).astype(np.uint8)
    n, nhan, thong_ke, _ = cv2.connectedComponentsWithStats(trang, connectivity=8)
    mat_na = np.zeros_like(trang)
    for k in range(1, n):
        x, y, w, h, dien_tich = thong_ke[k]
        cham_mep = x == 0 or y == 0 or x + w >= rw or y + h >= rh
        if not cham_mep and 40 < dien_tich < 0.5 * rh * rw:
            mat_na[nhan == k] = 1
    ti_le = float(mat_na.sum()) / max(1, rh * rw)
    return mat_na, ti_le


def _mau_nen_phang(anh, x0, y0, x1, y1, np):
    """Màu nền nếu vành đai quanh khung gần như một màu (nền phẳng), không thì None."""
    H, W = anh.shape[:2]
    bien = max(4, int((y1 - y0) * 0.08))
    ax0, ay0, ax1, ay1 = max(0, x0 - bien), max(0, y0 - bien), min(W, x1 + bien), min(H, y1 + bien)
    vung_ngoai = anh[ay0:ay1, ax0:ax1]
    vong = np.ones(vung_ngoai.shape[:2], bool)
    vong[y0 - ay0:y1 - ay0, x0 - ax0:x1 - ax0] = False
    diem_anh = vung_ngoai[vong]
    if len(diem_anh) < 50 or float(diem_anh.std(axis=0).max()) > DO_LECH_NEN_PHANG:
        return None
    return tuple(int(c) for c in np.median(diem_anh, axis=0))


def _vua_khuon(ve, van_ban, lay_font, w, h):
    """Chọn cỡ chữ lớn nhất sao cho chữ Việt (xuống tối đa 3 dòng) nằm gọn trong w x h; trả (font, dòng, cỡ)."""
    tu = van_ban.split()
    co = max(16, int(h * 0.95))
    while True:
        font = lay_font(co)
        vien = max(2, co // 10)
        cac_dong, hien_tai = [], ""
        for t in tu:
            thu = (hien_tai + " " + t).strip()
            if hien_tai and ve.textlength(thu, font=font) + 2 * vien > w:
                cac_dong.append(hien_tai)
                hien_tai = t
            else:
                hien_tai = thu
        if hien_tai:
            cac_dong.append(hien_tai)
        rong_nhat = max((ve.textlength(d, font=font) for d in cac_dong), default=0) + 2 * vien
        if (len(cac_dong) <= 3 and rong_nhat <= w * 1.05 and len(cac_dong) * co * 1.15 <= h * 1.35) or co <= 16:
            return font, cac_dong, co, vien
        co -= 3


def viet_hoa(nguon: Path, dich: Path, dich_van_ban) -> dict:
    """Đọc ảnh nguon, thay chữ Trung lớn bằng tiếng Việt, ghi ra dich (JPEG).
    dich_van_ban(list[str]) -> list[{"text", "src", "error"?}]. Trả {"phrases": [{zh, vi, mode}], "skipped": n}.
    Ném ValueError (thông báo tiếng Việt cho người dùng) khi không có chữ để thay."""
    co_san, ly_do = san_sang()
    if not co_san:
        raise RuntimeError(ly_do)
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    # Đường dẫn Windows có chữ Hán: cv2.imread không đọc được, nên đọc bằng numpy
    anh = cv2.imdecode(np.fromfile(str(nguon), np.uint8), cv2.IMREAD_COLOR)
    if anh is None:
        raise ValueError("Không đọc được ảnh bìa này.")
    H, W = anh.shape[:2]

    ket_qua_ocr = _lay_may_ocr()(anh)
    cac_dong = []
    if ket_qua_ocr is not None and ket_qua_ocr.boxes is not None:
        for hop, chu, diem in zip(ket_qua_ocr.boxes, ket_qua_ocr.txts, ket_qua_ocr.scores):
            x, y, w, h = cv2.boundingRect(np.array(hop, dtype=np.int32))
            if diem >= DIEM_TOI_THIEU and h >= H * CHIEU_CAO_TOI_THIEU and _co_chu_han(chu):
                cac_dong.append({"text": chu, "x": x, "y": y, "w": w, "h": h})
    cum = nhom_dong(cac_dong)[:SO_CUM_TOI_DA]
    if not cum:
        raise ValueError("Không thấy chữ Trung đủ lớn trên ảnh bìa này để thay.")

    ban_dich = dich_van_ban([p["text"] for p in cum])
    if any(t.get("error") for t in ban_dich):
        raise RuntimeError("Dịch chữ trên ảnh bị lỗi, hãy kiểm tra trang AI dịch rồi thử lại.")

    mat_na = np.zeros((H, W), np.uint8)
    bang_hieu, viec_lam, bao_cao = [], [], []
    for p, t in zip(cum, ban_dich):
        dem = 8
        x0, y0 = max(0, p["x"] - dem), max(0, p["y"] - dem)
        x1, y1 = min(W, p["x"] + p["w"] + dem), min(H, p["y"] + p["h"] + dem)
        mat_na_vien, ti_le = _mat_na_vien(anh[y0:y1, x0:x1], cv2, np)
        if ti_le >= TI_LE_CHU_TOI_THIEU:                  # chữ trắng viền đen: xoá bằng inpaint đúng nét chữ
            r = max(4, int(p["h"] / p["lines"] * 0.09))
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
            m = cv2.dilate(mat_na_vien * 255, k)
            mat_na[y0:y1, x0:x1] = np.maximum(mat_na[y0:y1, x0:x1], m)
            viec_lam.append((p, t["text"], "outline", None))
            bao_cao.append({"zh": p["text"], "vi": t["text"], "mode": "outline"})
            continue
        mau_nen = _mau_nen_phang(anh, x0, y0, x1, y1, np)
        if mau_nen is not None:                            # nền phẳng (ví dụ nhãn xếp hạng): phủ màu nền rồi vẽ chữ
            bang_hieu.append((x0, y0, x1, y1, mau_nen))
            viec_lam.append((p, t["text"], "flat", mau_nen))
            bao_cao.append({"zh": p["text"], "vi": t["text"], "mode": "flat"})
    bo_qua = len(cum) - len(viec_lam)
    if not viec_lam:
        raise ValueError("Chữ trên ảnh này là chữ cách điệu trên nền phức tạp, chưa thay sạch được nên giữ nguyên.")

    sach = cv2.inpaint(anh, mat_na, 7, cv2.INPAINT_TELEA) if mat_na.any() else anh.copy()
    for x0, y0, x1, y1, mau in bang_hieu:
        cv2.rectangle(sach, (x0, y0), (x1, y1), mau, -1)

    pil = Image.fromarray(cv2.cvtColor(sach, cv2.COLOR_BGR2RGB))
    ve = ImageDraw.Draw(pil)
    duong_dan_font, _ = dot_phu_de.font_path("Arial", True)

    def lay_font(co):
        return ImageFont.truetype(duong_dan_font, co)

    for p, van_ban, kieu, mau in viec_lam:
        font, hang, co, vien = _vua_khuon(ve, van_ban, lay_font, p["w"], p["h"])
        if kieu == "outline":
            mau_chu, mau_vien = "white", "black"
        else:
            do_sang = 0.299 * mau[2] + 0.587 * mau[1] + 0.114 * mau[0]   # mau là BGR
            mau_chu, mau_vien = ("black", "white") if do_sang > 150 else ("white", "black")
            vien = max(1, vien // 2)
        chieu_cao_dong = co * 1.15
        y = p["y"] + (p["h"] - len(hang) * chieu_cao_dong) / 2
        for dong in hang:
            chieu_rong = ve.textlength(dong, font=font)
            ve.text((p["x"] + (p["w"] - chieu_rong) / 2, y), dong, font=font, fill=mau_chu, stroke_width=vien, stroke_fill=mau_vien)
            y += chieu_cao_dong
    dich.parent.mkdir(parents=True, exist_ok=True)
    pil.save(dich, "JPEG", quality=92)
    return {"phrases": bao_cao, "skipped": bo_qua}


# Tên tương thích chuyển tiếp
MIN_SCORE = DIEM_TOI_THIEU
MIN_HEIGHT = CHIEU_CAO_TOI_THIEU
MAX_PHRASES = SO_CUM_TOI_DA
MIN_INK = TI_LE_CHU_TOI_THIEU
FLAT_STD = DO_LECH_NEN_PHANG
available = san_sang
group_lines = nhom_dong
localize = viet_hoa
