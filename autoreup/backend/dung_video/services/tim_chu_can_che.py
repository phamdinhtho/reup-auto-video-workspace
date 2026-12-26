"""Tìm một đoạn chữ CỤ THỂ trên hình (OCR) để che nó, dù chữ nhảy lung tung trên màn hình.

Thuật toán (người dùng mô tả): đọc chữ trên hình -> đưa mọi chữ về dạng so sánh (bỏ dấu, viết hoa, bỏ khoảng trắng và dấu câu) -> so khớp với chữ cần che
(chấp nhận đọc sai vài ký tự) -> lấy hộp của chỗ khớp ở từng lúc -> dựng các đoạn che [bắt đầu, kết thúc, hộp] mà `che_theo_cua_so` che bằng ffmpeg.

Giữ cho việc dò NHANH (nó chạy trước lượt render ffmpeg chính):
 - bộ OCR riêng giới hạn cạnh dài 960 (đo: ~0,5 giây cho cả khung 1080x1920, ~0,09 giây cho vùng cắt nhỏ);
 - chưa thấy chữ thì chỉ đọc 1 khung/giây; đã thấy thì kiểm tra nhanh đúng chỗ cũ (vùng cắt nhỏ) 2 lần/giây và chỉ đọc cả khung khi chỗ cũ không còn chữ (chữ vừa nhảy);
 - khung gần như giống hệt khung trước thì dùng lại kết quả; định kỳ vẫn đọc cả khung để bắt thêm chỗ xuất hiện mới;
 - không có chữ nào để che thì không tốn gì (người gọi bỏ qua bước này).
Chữ nhảy giữa hai lần lấy mẫu: mỗi hộp được che trước và sau lần thấy nó thêm một khoảng lấy mẫu, nên lúc chuyển chỗ cả hai chỗ đều được che.
"""

import difflib
import hashlib
import json
import os
import threading
import unicodedata

from backend.dung_video.models.chinh_sua import EditRegion
from backend.dung_video.models.tu_dong_chinh_sua import CoverText
from backend.dung_video.services.theo_vat_the import kich_thuoc_khung, mo_giai_ma
from backend.shared.constants.cau_hinh import THU_MUC_BIEN_TAP


CANH_DAI_QUET = 960            # cạnh dài của khung đưa cho OCR (video lớn hơn thì thu nhỏ)
FPS_GIAI_MA = 2.0              # lấy mẫu tối đa 2 khung/giây; khi chưa thấy chữ thì chỉ đọc cách một khung (1 khung/giây)
DIEM_TOI_THIEU = 0.5           # độ tin cậy tối thiểu của một dòng chữ OCR
NGUONG_GIONG = 0.80            # tỉ lệ giống tối thiểu giữa chữ đọc được và chữ cần che (SequenceMatcher)
NGUONG_GIONG_NGAN = 0.9        # chữ cần che ngắn dưới 6 ký tự thì đòi giống hơn (đọc sai một ký tự đã lệch nhiều)
CHU_NGAN = 6
DOC_CA_KHUNG_MOI = 8           # đang theo dõi vẫn đọc cả khung mỗi chừng này lần lấy mẫu để thấy thêm chỗ xuất hiện mới
LE_VUNG_KIEM_TRA = (0.5, 1.2)  # vùng cắt kiểm tra chỗ cũ: nới thêm 50% chiều rộng và 120% chiều cao hộp mỗi phía
KHUNG_GIONG_NHAU = (0.3, 10)   # (chênh lệch trung bình, chênh lệch lớn nhất) dưới mức này thì coi khung giống hệt khung trước
SO_KHUNG_TOI_DA = 2400         # video quá dài thì giảm tần suất lấy mẫu để không quá chừng này khung
TOI_DA_DOAN = 20000            # khớp EditRegion.windows (max_length)
TOI_DA_CUM = 4                 # chữ nhảy khắp màn hình: tách thành tối đa chừng này cụm vị trí, mỗi cụm một vùng bao nhỏ (ffmpeg chỉ làm mờ/ghép phần vùng bao)
PHIEN_BAN_CACHE = 1            # tăng khi đổi cách quét để kết quả đã lưu không còn dùng
TOI_DA_CACHE = 200             # số file kết quả quét giữ lại (xoá cái cũ nhất)
THU_MUC_CACHE = THU_MUC_BIEN_TAP / "che_chu"

_may_ocr = None
_khoa_tao = threading.Lock()
_khoa_doc = threading.Lock()


def san_sang() -> tuple:
    """(dùng được không, lý do nếu không): cần RapidOCR + OpenCV + numpy."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        import rapidocr  # noqa: F401
    except ImportError:
        return False, "Chưa cài thư viện đọc chữ trên hình. Chạy: pip install -r requirements-local.txt (rapidocr, onnxruntime, opencv-python-headless)."
    return True, ""


def _doc_chu(anh) -> list:
    """OCR một ảnh bgr: [(chữ, x, y, w, h, điểm)] theo pixel của ảnh. Bộ OCR giới hạn cạnh dài (không phóng vùng nhỏ lên như cấu hình mặc định)."""
    global _may_ocr
    import cv2
    import numpy as np

    with _khoa_tao:
        if _may_ocr is None:
            from rapidocr import RapidOCR   # nhập muộn: nặng, và là thư viện tuỳ chọn
            _may_ocr = RapidOCR(params={"Det.limit_type": "max", "Det.limit_side_len": CANH_DAI_QUET, "Global.log_level": "error"})
    with _khoa_doc:                          # một lượt đọc tại một thời điểm (phiên onnx dùng chung)
        kq = _may_ocr(anh)
    ra = []
    if kq is not None and kq.boxes is not None and kq.txts is not None:
        for hop, chu, diem in zip(kq.boxes, kq.txts, kq.scores):
            if diem < DIEM_TOI_THIEU or not str(chu).strip():
                continue
            x, y, w, h = cv2.boundingRect(np.array(hop, dtype=np.int32))
            ra.append((str(chu), int(x), int(y), int(w), int(h), float(diem)))
    return ra


# ---------------------------------------------------------------- so khớp chữ
def chuan_hoa(chu: str) -> str:
    """Dạng để so sánh: bỏ dấu tiếng Việt (đ -> d), viết HOA, chỉ giữ chữ và số (bỏ khoảng trắng, dấu câu)."""
    chu = unicodedata.normalize("NFD", str(chu).replace("đ", "d").replace("Đ", "D"))
    chu = "".join(c for c in chu if not unicodedata.combining(c))
    return "".join(c for c in chu.upper() if c.isalnum())


def _giong(doc: str, can: str) -> tuple:
    """(khớp không, vị trí bắt đầu của `can` trong `doc` hoặc -1). `doc`, `can` đã `chuan_hoa`."""
    if not doc or not can:
        return False, -1
    k = doc.find(can)
    if k >= 0:
        return True, k
    if not (0.6 * len(can) <= len(doc) <= 1.6 * len(can)):
        return False, -1
    nguong = NGUONG_GIONG_NGAN if len(can) < CHU_NGAN else NGUONG_GIONG
    return difflib.SequenceMatcher(None, doc, can).ratio() >= nguong, -1


def _co_the_gop(a: dict, b: dict) -> bool:
    """Hai dòng chữ OCR là một cụm: cùng cỡ chữ và nằm cạnh nhau trên một hàng, hoặc chồng lên nhau theo chiều dọc với khoảng cách nhỏ."""
    ax0, ay0, ax1, ay1 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
    bx0, by0, bx1, by1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    hmin, hmax = min(a["h"], b["h"]), max(a["h"], b["h"])
    if hmax > 1.6 * hmin:
        return False
    chenh_doc = min(ay1, by1) - max(ay0, by0)
    khoang_ngang = max(bx0 - ax1, ax0 - bx1, 0)
    if chenh_doc >= 0.5 * hmin and khoang_ngang <= 0.6 * hmax:
        return True
    chenh_ngang = min(ax1, bx1) - max(ax0, bx0)
    khoang_doc = max(by0 - ay1, ay0 - by1, 0)
    return chenh_ngang >= 0.4 * min(a["w"], b["w"]) and khoang_doc <= 0.5 * hmin


def nhom_dong(cac_dong: list) -> list:
    """cac_dong: [{text, x, y, w, h}] -> các cụm [{text, x, y, w, h, lines}], đọc theo thứ tự trên xuống, trái sang phải. (Chuyển từ `ai/services/chu_anh_bia.py`
    khi gỡ đường thay chữ Trung trên ảnh bìa tại máy, 09/12/2026.) Không dùng `g` trong `key=` của `g.sort` (danh sách tạm rỗng lúc sort)."""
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


def _giao(a, b) -> float:
    ix = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    iy = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0.0, ix) * max(0.0, iy)


def tim_trong(dong: list, can: str) -> list:
    """Các hộp (x, y, w, h) trong `dong` ([(chữ, x, y, w, h, điểm)]) khớp chữ cần che `can` (đã chuan_hoa). Thứ tự ưu tiên (hộp nào đè lên hộp đã nhận thì bỏ):
    1) dòng chứa TRỌN chữ cần che (thu hẹp theo vị trí ký tự khi dòng còn chữ khác), 2) cụm nhiều dòng sát nhau (OCR hay tách "YTB:" và tên kênh thành hai ô),
    3) một dòng giống gần đúng (đọc sai vài ký tự)."""
    ra: list = []

    def them(box):
        if not any(_giao(box, r) > 0 for r in ra):
            ra.append(box)

    for chu, x, y, w, h, _ in dong:
        doc = chuan_hoa(chu)
        k = doc.find(can) if can else -1
        if k < 0:
            continue
        if len(doc) > len(can) * 1.25 and w >= h:                  # dòng còn chữ khác: chỉ lấy phần của chữ cần che, tính theo tỉ lệ ký tự
            them((x + w * k / len(doc), y, w * len(can) / len(doc), h))
        else:
            them((x, y, w, h))
    if len(dong) > 1:
        for p in nhom_dong([{"text": c, "x": x, "y": y, "w": w, "h": h} for c, x, y, w, h, _ in dong]):
            if p["lines"] >= 2 and _giong(chuan_hoa(p["text"]), can)[0]:
                them((p["x"], p["y"], p["w"], p["h"]))
    for chu, x, y, w, h, _ in dong:
        ok, k = _giong(chuan_hoa(chu), can)
        if ok and k < 0:
            them((x, y, w, h))
    return ra


# ---------------------------------------------------------------- quét video
def _khung_giong_nhau(a, b) -> bool:
    import cv2

    d = cv2.absdiff(a, b)
    return float(d.mean()) < KHUNG_GIONG_NHAU[0] and int(d.max()) < KHUNG_GIONG_NHAU[1]


def _nho(anh):
    import cv2

    gray = cv2.cvtColor(anh, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (192, max(8, int(192 * gray.shape[0] / gray.shape[1]))), interpolation=cv2.INTER_AREA)


def _kiem_tra_cho_cu(anh, hop_cu: tuple, can: str, doc) -> list:
    """Đọc chỉ vùng quanh hộp cũ (pixel của `anh`): còn chữ cần che thì trả hộp mới (đã đổi về toạ độ của `anh`), không thì []."""
    H, W = anh.shape[:2]
    x, y, w, h = hop_cu
    le_x, le_y = max(24, w * LE_VUNG_KIEM_TRA[0]), max(16, h * LE_VUNG_KIEM_TRA[1])
    x0, y0 = max(0, int(x - le_x)), max(0, int(y - le_y))
    x1, y1 = min(W, int(x + w + le_x)), min(H, int(y + h + le_y))
    if x1 - x0 < 16 or y1 - y0 < 12:
        return []
    cat = anh[y0:y1, x0:x1].copy()
    return [(a + x0, b + y0, c, d) for a, b, c, d in tim_trong(doc(cat), can)]


def quet(nguon: str, bat_dau: float, do_dai: float | None, tong_giay: float | None, cac_chu: list, tien_do=None, huy=None, doc=None) -> dict:
    """Quét video tìm các chữ cần che. `cac_chu`: danh sách chuỗi. Trả {"mau": [(giây, [[hộp 0..1 của chữ 0], ...])], "dt": giây giữa hai mẫu, "so_khung": n, "so_lan_doc": n}.
    Giây tính theo video nguồn. tien_do(phần trăm), huy() -> bool; `doc` thay bộ OCR (để thử)."""
    import numpy as np

    doc = doc or _doc_chu
    can = [chuan_hoa(c) for c in cac_chu]
    thoi_gian = do_dai or ((tong_giay - bat_dau) if tong_giay else None)
    fps = FPS_GIAI_MA
    if thoi_gian and thoi_gian * fps > SO_KHUNG_TOI_DA:
        fps = max(0.2, SO_KHUNG_TOI_DA / thoi_gian)
    rong, cao = kich_thuoc_khung(nguon, bat_dau)
    ti_le = min(1.0, CANH_DAI_QUET / max(rong, cao))
    sw, sh = max(2, int(rong * ti_le) // 2 * 2), max(2, int(cao * ti_le) // 2 * 2)
    kich = sw * sh * 3
    tong_khung = max(1, int(thoi_gian * fps)) if thoi_gian else None
    giai_ma = mo_giai_ma(nguon, bat_dau, do_dai, f"fps={fps:.4f},scale={sw}:{sh}")
    mau, so_doc = [], 0
    truoc_nho, truoc_hop = None, [[] for _ in can]       # khung nhỏ và hộp (pixel) ở lần đọc trước
    lan_thay_cuoi, lan_doc_ca = -10**9, -10**9
    try:
        i = 0
        while True:
            if huy and huy():
                raise RuntimeError("Đã huỷ")
            buf = b""
            while len(buf) < kich:
                k = giai_ma.stdout.read(kich - len(buf))
                if not k:
                    break
                buf += k
            if len(buf) < kich:
                break
            t = bat_dau + i / fps
            anh = np.frombuffer(buf, np.uint8).reshape(sh, sw, 3)
            dang_theo = i - lan_thay_cuoi <= 3
            nho = _nho(anh)
            if truoc_nho is not None and _khung_giong_nhau(nho, truoc_nho):
                hop = truoc_hop                                      # khung y hệt khung trước: dùng lại kết quả
            elif not dang_theo and i % 2 == 1:
                hop = [[] for _ in can]                              # chưa thấy chữ: chỉ đọc 1 khung/giây (bỏ qua khung lẻ, không lấy mẫu)
                i += 1
                if tien_do and tong_khung and i % 6 == 0:
                    tien_do(min(99.0, i / tong_khung * 100))
                continue
            else:
                hop, du = None, i - lan_doc_ca < DOC_CA_KHUNG_MOI
                if dang_theo and du and any(truoc_hop):
                    hop = []
                    for j, cu in enumerate(truoc_hop):               # kiểm tra nhanh đúng chỗ cũ; mỗi chữ có đủ chỗ cũ còn nguyên mới bỏ qua việc đọc cả khung
                        moi = []
                        for b in cu:
                            moi += _kiem_tra_cho_cu(anh, b, can[j], doc)[:1]
                        so_doc += len(cu)
                        if len(moi) < len(cu):
                            hop = None
                            break
                        hop.append(moi)
                if hop is None:                                      # chữ vừa nhảy / chưa thấy / đến lúc đọc cả khung
                    dong = doc(anh)
                    so_doc += 1
                    lan_doc_ca = i
                    hop = [tim_trong(dong, c) if c else [] for c in can]
                truoc_nho, truoc_hop = nho, hop
            if any(hop):
                lan_thay_cuoi = i
            mau.append((t, [[(x / sw, y / sh, w / sw, h / sh) for x, y, w, h in hs] for hs in hop]))
            i += 1
            if tien_do and tong_khung and i % 6 == 0:
                tien_do(min(99.0, i / tong_khung * 100))
    finally:
        if giai_ma.poll() is None:
            giai_ma.terminate()
        try:
            giai_ma.wait(5)
        except Exception:
            giai_ma.kill()
        if giai_ma.stdout:
            giai_ma.stdout.close()
    if tien_do:
        tien_do(100.0)
    return {"mau": mau, "dt": 1.0 / fps, "so_khung": i, "so_lan_doc": so_doc}


# ---------------------------------------------------------------- từ các lần thấy chữ sang các đoạn che
def _hop_hop(a, b) -> tuple:
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return x0, y0, x1 - x0, y1 - y0


def _iou(a, b) -> float:
    giao = _giao(a, b)
    return giao / max(1e-9, a[2] * a[3] + b[2] * b[3] - giao)


def _them_le(b) -> tuple:
    """Nới hộp OCR (sát chữ) để che trọn nét chữ và viền, rồi kẹp vào khung hình."""
    px, py = 0.06 * b[2] + 0.004, 0.22 * b[3] + 0.004
    x0, y0 = max(0.0, b[0] - px), max(0.0, b[1] - py)
    x1, y1 = min(1.0, b[0] + b[2] + px), min(1.0, b[1] + b[3] + py)
    return x0, y0, x1 - x0, y1 - y0


def dung_cua_so(mau: list, j: int, dt: float, t_dau: float = 0.0, t_cuoi: float | None = None) -> list:
    """Các đoạn che [[bắt đầu, kết thúc, x, y, w, h], ...] cho chữ thứ `j` từ kết quả `quet`.
    Mỗi lần thấy chữ che hộp đó trong [t - dt, t + dt] (chữ có thể đã nhảy ở bất kỳ lúc nào giữa hai mẫu nên cả chỗ cũ lẫn chỗ mới đều được che quanh lúc nhảy);
    hai lần thấy liên tiếp ở gần nhau (chữ đang chạy, không nhảy xa) thì che cả đường đi giữa chúng."""
    dong, truoc = [], []                                   # truoc: [(giây, hộp)] của lần có chữ liền trước
    for t, theo_chu in mau:
        hs = theo_chu[j] if j < len(theo_chu) else []
        for b in hs:
            box = b
            for tp, bp in truoc:
                gan = (abs((b[0] + b[2] / 2) - (bp[0] + bp[2] / 2)) <= 1.2 * max(b[2], bp[2])          # chạy ngang tối đa ~một bề rộng chữ giữa hai mẫu
                       and abs((b[1] + b[3] / 2) - (bp[1] + bp[3] / 2)) <= 1.5 * max(b[3], bp[3]) + 0.01)
                u = _hop_hop(b, bp)
                if t - tp <= 1.6 * dt and gan and _iou(b, bp) < 0.5 and u[2] * u[3] <= 4 * max(b[2] * b[3], bp[2] * bp[3]):
                    box = u
                    break
            dong.append([t - dt, t + dt, _them_le(box)])
        if hs:
            truoc = [(t, b) for b in hs]
    gop: list = []
    for t0, t1, box in sorted(dong, key=lambda d: d[0]):
        for a in reversed(gop[-12:]):
            if t0 <= a[1] + 1e-6 and _iou(box, a[2]) >= 0.85:
                a[1] = max(a[1], t1)
                a[2] = _hop_hop(a[2], box)
                break
        else:
            gop.append([t0, t1, box])
    ra = []
    for t0, t1, (x, y, w, h) in gop:
        t0 = max(t_dau, t0)
        if t_cuoi is not None:
            t1 = min(t_cuoi, t1)
        if t1 - t0 > 0.02 and w > 0 and h > 0:
            ra.append([round(t0, 3), round(t1, 3), round(x, 4), round(y, 4), round(w, 4), round(h, 4)])
    return ra[:TOI_DA_DOAN]


def chia_cum(cua_so: list, toi_da: int = TOI_DA_CUM) -> list:
    """Chia các đoạn che theo VỊ TRÍ thành tối đa `toi_da` cụm: [(hộp bao, [đoạn...])]. Chữ nhảy giữa vài chỗ cố định thì mỗi chỗ một cụm với vùng bao nhỏ
    (làm một vùng bao phủ cả màn hình khiến ffmpeg xử lý gần cả khung hình ở mọi khung, chậm hơn rõ rệt); quá `toi_da` chỗ thì gộp hai cụm gần nhất."""
    cum: list = []
    for r in sorted(cua_so, key=lambda r: r[0]):
        box = (r[2], r[3], r[4], r[5])
        for c in cum:
            u = _hop_hop(c[0], box)
            if u[2] * u[3] <= 2.0 * max(c[0][2] * c[0][3], box[2] * box[3]):
                c[0] = u
                c[1].append(r)
                break
        else:
            cum.append([box, [r]])
    while len(cum) > toi_da:
        tot = min(((_hop_hop(cum[i][0], cum[j][0])[2] * _hop_hop(cum[i][0], cum[j][0])[3], i, j) for i in range(len(cum)) for j in range(i + 1, len(cum))))
        _, i, j = tot
        cum[i][0] = _hop_hop(cum[i][0], cum[j][0])
        cum[i][1] += cum[j][1]
        del cum[j]
    return [(tuple(c[0]), c[1]) for c in cum]


def _khoa_cache(nguon: str, bat_dau: float, do_dai: float | None, tong_giay: float | None, cac_chu: list, them: str = "") -> str | None:
    try:
        kich = os.stat(nguon).st_size
    except OSError:
        return None
    phan = [str(PHIEN_BAN_CACHE), str(kich), f"{bat_dau:.2f}", f"{do_dai or 0:.2f}", f"{tong_giay or 0:.1f}", str(FPS_GIAI_MA), str(CANH_DAI_QUET), them, *[chuan_hoa(c) for c in cac_chu]]
    return hashlib.sha1("|".join(phan).encode("utf-8")).hexdigest()[:24]


def _doc_cache(khoa: str | None):
    if not khoa:
        return None
    try:
        d = json.loads((THU_MUC_CACHE / f"{khoa}.json").read_text(encoding="utf-8"))
        return d if isinstance(d.get("mau"), list) and "dt" in d else None
    except (OSError, ValueError, AttributeError):
        return None


def _ghi_cache(khoa: str | None, kq: dict) -> None:
    """Lưu kết quả quét để chạy lại cùng video (đổi cách che, chữ đè, chạy lại quy trình) khỏi quét lại. Lỗi ghi file chỉ bỏ qua."""
    if not khoa:
        return
    try:
        THU_MUC_CACHE.mkdir(parents=True, exist_ok=True)
        (THU_MUC_CACHE / f"{khoa}.json").write_text(json.dumps({"mau": kq["mau"], "dt": kq["dt"], "so_khung": kq["so_khung"], "so_lan_doc": kq["so_lan_doc"]}), encoding="utf-8")
        cu = sorted(THU_MUC_CACHE.glob("*.json"), key=lambda f: f.stat().st_mtime)
        for f in cu[:-TOI_DA_CACHE]:
            f.unlink(missing_ok=True)
    except OSError:
        pass


def dung_vung(nguon: str, bat_dau: float, do_dai: float | None, tong_giay: float | None, cac_chu: list, tien_do=None, huy=None, doc=None) -> tuple:
    """Quét `nguon` rồi dựng các vùng che theo lịch. `cac_chu`: [CoverText]. Trả ([EditRegion], [ghi chú]); mỗi chữ có một vùng cho mỗi cụm vị trí (tối đa
    `TOI_DA_CUM`); chữ không thấy lần nào thì không có vùng và có một ghi chú. Kết quả quét được lưu theo (video, chữ cần che) để lần sau dùng lại."""
    khoa = _khoa_cache(nguon, bat_dau, do_dai, tong_giay, [c.text for c in cac_chu]) if doc is None else None
    kq = _doc_cache(khoa)
    if kq is None:
        kq = quet(nguon, bat_dau, do_dai, tong_giay, [c.text for c in cac_chu], tien_do, huy, doc)
        _ghi_cache(khoa, kq)
    t_cuoi = (bat_dau + do_dai) if do_dai else None
    vung, ghi_chu = [], []
    for j, c in enumerate(cac_chu):
        cua_so = dung_cua_so(kq["mau"], j, kq["dt"], bat_dau, t_cuoi)
        if not cua_so:
            ghi_chu.append(f"Không thấy chữ \"{c.text}\" trên hình nên không che gì.")
            continue
        for (x, y, w, h), rows in chia_cum(cua_so):
            vung.append(EditRegion.model_construct(x=x, y=y, w=w, h=h, mode=c.mode, start=0.0, end=None, track=None, windows=rows, replace=c.replace))
    return vung, ghi_chu


# ---------------------------------------------------------------- che MỌI chữ ở các góc chỉ định
CANH_DAI_QUET_GOC = 1280       # chỉ đọc các ô góc nhỏ nên giải mã khung lớn hơn (chữ nhỏ vẫn rõ) mà OCR vẫn nhanh
KHE_GIUA_CAC_O = 16            # khoảng đen giữa các ô góc khi ghép thành một ảnh để đọc MỘT lần
SO_KY_TU_TOI_THIEU = 2         # dòng chữ có ít hơn chừng này chữ/số (sau chuan_hoa) coi là nhiễu, không che


def hop_goc(goc, rong: int, cao: int) -> list:
    """Các ô góc [(tên góc, x, y, w, h)] tính bằng pixel của khung `rong` x `cao`, theo thứ tự trái trên, phải trên, trái dưới, phải dưới."""
    w, h = max(32, int(goc.w * rong)), max(24, int(goc.h * cao))
    vi_tri = {"tl": (0, 0), "tr": (rong - w, 0), "bl": (0, cao - h), "br": (rong - w, cao - h)}
    return [(k, *vi_tri[k], w, h) for k in ("tl", "tr", "bl", "br") if k in goc.corners]


def doc_cac_goc(anh, cac_o: list, doc) -> list:
    """Đọc chữ trong các ô góc của `anh` (bgr): ghép các ô thành MỘT ảnh (xếp dọc, cách nhau một khe đen) rồi đọc một lần, thay vì đọc cả khung hoặc từng ô.
    Trả các hộp (x, y, w, h) theo pixel của `anh`: mỗi cụm dòng chữ sát nhau trong cùng một ô là một hộp, đã kẹp trong ô."""
    import numpy as np

    rong = max(o[3] for o in cac_o)
    cao = sum(o[4] for o in cac_o) + KHE_GIUA_CAC_O * (len(cac_o) - 1)
    tam = np.zeros((cao, rong, 3), np.uint8)
    cho, y_dat = [], 0
    for ten, x, y, w, h in cac_o:
        tam[y_dat:y_dat + h, 0:w] = anh[y:y + h, x:x + w]
        cho.append((x, y, w, h, y_dat))
        y_dat += h + KHE_GIUA_CAC_O
    dong_theo_o: list = [[] for _ in cac_o]
    for chu, x, y, w, h, _ in doc(tam):
        if len(chuan_hoa(chu)) < SO_KY_TU_TOI_THIEU:
            continue
        tam_y = y + h / 2
        for k, (ox, oy, ow, oh, yd) in enumerate(cho):
            if yd <= tam_y < yd + oh:
                dong_theo_o[k].append({"text": chu, "x": x + ox, "y": y - yd + oy, "w": w, "h": h})
                break
    ra = []
    for k, dong in enumerate(dong_theo_o):
        ox, oy, ow, oh, _ = cho[k]
        for p in nhom_dong(dong):
            x0, y0 = max(ox, p["x"]), max(oy, p["y"])
            x1, y1 = min(ox + ow, p["x"] + p["w"]), min(oy + oh, p["y"] + p["h"])
            if x1 - x0 >= 4 and y1 - y0 >= 4:
                ra.append((x0, y0, x1 - x0, y1 - y0))
    return ra


def quet_goc(nguon: str, bat_dau: float, do_dai: float | None, tong_giay: float | None, goc, tien_do=None, huy=None, doc=None) -> dict:
    """Quét video tìm MỌI chữ trong các ô góc. Trả {"mau": [(giây, [[hộp 0..1 ...]])], "dt", "so_khung", "so_lan_doc"} cùng dạng với `quet` (một "chữ" duy nhất) để
    dùng lại `dung_cua_so`. Khung giống hệt khung trước thì dùng lại kết quả."""
    import numpy as np

    doc = doc or _doc_chu
    thoi_gian = do_dai or ((tong_giay - bat_dau) if tong_giay else None)
    fps = FPS_GIAI_MA
    if thoi_gian and thoi_gian * fps > SO_KHUNG_TOI_DA:
        fps = max(0.2, SO_KHUNG_TOI_DA / thoi_gian)
    rong, cao = kich_thuoc_khung(nguon, bat_dau)
    ti_le = min(1.0, CANH_DAI_QUET_GOC / max(rong, cao))
    sw, sh = max(2, int(rong * ti_le) // 2 * 2), max(2, int(cao * ti_le) // 2 * 2)
    cac_o = hop_goc(goc, sw, sh)
    kich = sw * sh * 3
    tong_khung = max(1, int(thoi_gian * fps)) if thoi_gian else None
    giai_ma = mo_giai_ma(nguon, bat_dau, do_dai, f"fps={fps:.4f},scale={sw}:{sh}")
    mau, so_doc, truoc_nho, truoc_hop, i = [], 0, None, [], 0
    try:
        while True:
            if huy and huy():
                raise RuntimeError("Đã huỷ")
            buf = b""
            while len(buf) < kich:
                k = giai_ma.stdout.read(kich - len(buf))
                if not k:
                    break
                buf += k
            if len(buf) < kich:
                break
            anh = np.frombuffer(buf, np.uint8).reshape(sh, sw, 3)
            nho = _nho(anh)
            if truoc_nho is None or not _khung_giong_nhau(nho, truoc_nho):
                truoc_hop = doc_cac_goc(anh, cac_o, doc)
                truoc_nho = nho
                so_doc += 1
            mau.append((bat_dau + i / fps, [[(x / sw, y / sh, w / sw, h / sh) for x, y, w, h in truoc_hop]]))
            i += 1
            if tien_do and tong_khung and i % 6 == 0:
                tien_do(min(99.0, i / tong_khung * 100))
    finally:
        if giai_ma.poll() is None:
            giai_ma.terminate()
        try:
            giai_ma.wait(5)
        except Exception:
            giai_ma.kill()
        if giai_ma.stdout:
            giai_ma.stdout.close()
    if tien_do:
        tien_do(100.0)
    return {"mau": mau, "dt": 1.0 / fps, "so_khung": i, "so_lan_doc": so_doc}


def dung_vung_goc(nguon: str, bat_dau: float, do_dai: float | None, tong_giay: float | None, goc, tien_do=None, huy=None, doc=None) -> tuple:
    """Quét các góc rồi dựng vùng che theo lịch (cùng cách che và cùng cache với `dung_vung`). Trả ([EditRegion], [ghi chú]); không thấy chữ nào thì không che gì."""
    them = f"GOC|{','.join(sorted(goc.corners))}|{goc.w:.3f}|{goc.h:.3f}"
    khoa = _khoa_cache(nguon, bat_dau, do_dai, tong_giay, [], them) if doc is None else None
    kq = _doc_cache(khoa)
    if kq is None:
        kq = quet_goc(nguon, bat_dau, do_dai, tong_giay, goc, tien_do, huy, doc)
        _ghi_cache(khoa, kq)
    t_cuoi = (bat_dau + do_dai) if do_dai else None
    cua_so = dung_cua_so(kq["mau"], 0, kq["dt"], bat_dau, t_cuoi)
    if not cua_so:
        return [], ["Không thấy chữ nào ở các góc đã chọn nên không che gì."]
    vung = [EditRegion.model_construct(x=x, y=y, w=w, h=h, mode=goc.mode, start=0.0, end=None, track=None, windows=rows, replace=None)
            for (x, y, w, h), rows in chia_cum(cua_so)]
    return vung, []
