"""Gỡ logo ngôi sao Gemini (✦) in ở góc phải dưới mọi ảnh do Gemini web tạo (17/11/2026).

Người dùng: "ảnh do Gemini tạo đều có logo này dưới góc phải phía dưới. có cách nào xoá bỏ không hoặc đè lên cái gì đó".

Logo là một ngôi sao 4 cánh màu TRẮNG phủ MỜ lên ảnh (trộn alpha: điểm ảnh = alpha·255 + (1 − alpha)·gốc), cùng cỡ và cùng chỗ ở mọi ảnh. Đã đo trên 6 ảnh bìa
thật (1024×572, 1024×575, 572×1024: cạnh dài 1024 là cỡ app tải về): tâm cách mép phải và mép dưới đúng `CACH_MEP` = 90 điểm ảnh, ngôi sao rộng 37 điểm ảnh,
alpha lớn nhất ~0,31. Biết alpha thì lấy lại ĐÚNG điểm ảnh gốc: gốc = (điểm ảnh − 255·alpha) / (1 − alpha). Không vẽ đè, không làm mờ, nên không để lại vết
(sai số nén JPEG ở đúng mép logo để lại nét viền mảnh, `_va_vien` vá dải đó). Bản đồ alpha (`_ALPHA_B64`) ước từ 3 ảnh nền tối trơn (nền = mặt phẳng khớp viền ô), lấy trung vị rồi trung bình 8 phép đối xứng
của ngôi sao.

Chỉ gỡ khi CHẮC có logo đúng chỗ (`kiem_tra`): gỡ trên ảnh KHÔNG có logo sẽ tự vẽ ra một ngôi sao tối. Hai điều kiện:
(1) độ sáng ở viền ngôi sao tăng đúng theo hướng hình ngôi sao: hệ số khớp ≥ `NGUONG_KHOP`. Có logo: 0,81 đến 1,05, kể cả khi logo nằm dưới chữ. Không
    có logo: đo 1188 ô khắp 6 ảnh, 99% dưới 0,36. Lệch vị trí 2-3 điểm ảnh: ≤ 0,3.
(2) gỡ xong viền không đậm lên quá `NANG_LUONG_TOI_DA` lần. Không có logo thì gỡ tạo viền mới: đo được gấp 2 đến 170 lần. Từ 09/12/2026 dò quanh chỗ dự
    kiến (xem dưới) nên tự gỡ đòi chặt hơn: viền phải phẳng đi, ≤ `NANG_LUONG_CHAC` lần.
Không chắc thì giữ nguyên ảnh. Google đổi cỡ hay chỗ logo thì chỉ là không gỡ, không làm hỏng ảnh.

LOGO PHÓNG THEO CĂN BẬC HAI DIỆN TÍCH ẢNH, KHÔNG THEO CẠNH DÀI (09/12/2026; ảnh bìa Thơ Phạm 08/12 còn logo, ngày 09/12 Claude kiểm thấy "dấu lấp lánh AI" và
chặn ảnh bìa; người dùng: "ảnh lấp lánh thì dùng kỹ thuật xoá chứ Gemini không xoá được"). Đo lại trên 9 ảnh Gemini thật cỡ 1024×572 (bản đo đầu), 825×1024
và 1280×720: tâm logo LUÔN cách mép phải và mép dưới bằng nhau, khoảng cách = 0,1164 đến 0,1198 × √(rộng·cao), ô logo = 0,0685 đến 0,0719 × √(rộng·cao);
`CACH_MEP` và bản đồ alpha là số đo ở ảnh `DIEN_TICH_CHUAN` (1024×572), ảnh cỡ khác nhân theo √(diện tích / DIEN_TICH_CHUAN). Bản cũ phóng theo cạnh
dài nên đoán sai ở mọi khổ khác 16:9 (825×1024: đoán 90, thật 107) và lệch 3 điểm ảnh ở 1280×720 (đoán 112, thật 115): quá ngưỡng lệch nên KHÔNG gỡ.
Vì tỉ lệ đo được dao động ±1,5%, `xoa` dò tâm CHỈ dọc đường chéo trong ± `DO_LECH_VI_TRI` · √(rộng·cao) điểm ảnh và vài cỡ `CO_THU`, lấy ô gỡ xong viền
phẳng nhất (`_do_chinh_xac`). Đo trên ảnh thật: có logo thì hệ số khớp 0,91 đến 1,24 và đúng đường chéo; tự gỡ được 9/10 logo thật, 0/7 ảnh không logo.
Độ đậm alpha GIỮ NGUYÊN: hệ số khớp > 1 không có nghĩa logo đậm hơn (gỡ với alpha nhân theo hệ số khớp để lại ngôi sao TỐI, đã xem bằng mắt).
`xoa(anh, rong=True)` (khi Claude kiểm ảnh bìa đã THẤY dấu lấp lánh mà cách trên không tìm ra, `lam_moi_thumbnail`): thêm một lượt dò RỘNG bằng khớp mẫu
(nhiều cỡ, vùng góc lớn), chỉ nhận khi tương quan ≥ `NGUONG_TUONG_QUAN` VÀ qua `kiem_tra`; dò rộng dễ bắt nhầm (một ảnh chữ đã đạt hệ số khớp 1,23 ở chỗ
không có logo) nên không dùng khi chưa có ai thấy logo.

Dấu ẩn SynthID của Google nằm rải trong điểm ảnh, không phải logo này, nên việc gỡ chỉ bỏ dấu NHÌN THẤY. Muốn khai báo nội dung do AI tạo khi đăng thì bật
nhãn AI của bộ đăng. Tắt việc gỡ bằng `GEMINI_XOA_LOGO=0`."""

import base64
import math
import os
import zlib

CACH_MEP = 90                 # tâm logo cách mép phải và mép dưới (điểm ảnh, ở ảnh có diện tích DIEN_TICH_CHUAN)
DIEN_TICH_CHUAN = 1024 * 572  # ảnh lúc đo bản đồ alpha; ảnh khác cỡ nhân logo theo √(diện tích / DIEN_TICH_CHUAN)
NUA = 27                      # bản đồ alpha là ô (2·NUA+1)² quanh tâm logo
NGUONG_KHOP = 0.6
NANG_LUONG_TOI_DA = 1.3       # gỡ xong viền không được đậm lên quá chừng này lần (dùng khi đã có người THẤY logo: `xoa(rong=True)`)
NANG_LUONG_CHAC = 0.8         # tự gỡ khi chưa ai thấy logo: viền phải PHẲNG đi rõ (logo thật 0,14 đến 0,67; ô không logo khớp nhất khi dò: 0,93 đến 1,08)
DO_LECH_VI_TRI = 0.004        # dò tâm logo dọc đường chéo trong ± tỉ lệ này của √(rộng·cao) điểm ảnh (tối thiểu DO_LECH_TOI_THIEU)
DO_LECH_TOI_THIEU = 3
CO_THU = (0.94, 0.96, 0.98, 1.0, 1.02)   # cỡ logo thử, nhân với cỡ dự kiến (đo thật: 0,95 đến 1,0)
NGANG_NHAU = 0.1              # hai ô có ti chênh dưới 10% coi như ngang nhau: lấy cỡ gần cỡ dự kiến hơn
NGUONG_TUONG_QUAN = 0.6       # dò rộng (`rong=True`): tương quan khớp mẫu tối thiểu (có logo: 0,63 đến 0,95 trên nền không quá rối; không logo: ≤ 0,55)
VIEN_VA = 0.25                # dải viền vá lại sau khi gỡ (xem `_va_vien`)
NEN_TRON = 20.0               # độ dốc độ sáng (mức/điểm ảnh) quanh dải viền dưới mức này là nền trơn: được vá
_ALPHA_B64 = ("eNrtlT0OgzAMhTvAgsTOCBlZkDhBJFjwT8T9T1M76Vi15KlThYVARPnk+Dm2H4/bbjPr5g7BwhkQbNUVoBoiauqxUVnHeiyycqwXhEWFa0VpdxYS3ts6bGG2QzIvVdR0KJMS6zFV"
              "UMOWpFjahstUHxOxiD+UYn/VV3RCLDJ/S7zmb9pS0UOKKmm7EF+7HIncE5krco+UjuVbHsLOlmUxHR2xV/nbP+W9GSO/InJKMlei5Di+v9ddWEmzeL4vb+X89bPaktIa3tTtfHp6lVTz1gzmHNgh"
              "fdXSf84/8wbGhiuJ5w29JfCdRCsArTe0utFegnYusE+iXRmdAeDEAecbOk3B2X3bH9oTOryGsA==")
_alpha = None


def bat() -> bool:
    return os.environ.get("GEMINI_XOA_LOGO", "1").strip() != "0"


def ban_do_alpha():
    """Bản đồ alpha của logo (numpy float32, (2·NUA+1)², giá trị 0..1), tâm ở giữa ô."""
    global _alpha
    if _alpha is None:
        import numpy as np
        c = 2 * NUA + 1
        _alpha = np.frombuffer(zlib.decompress(base64.b64decode(_ALPHA_B64)), np.uint8).reshape(c, c).astype(np.float32) / 255.0
    return _alpha


def _phong(alpha, ti_le: float):
    """Alpha của logo phóng theo cạnh dài của ảnh (ô cạnh lẻ, tâm ở giữa)."""
    import numpy as np
    from PIL import Image
    c = max(5, int(round(alpha.shape[0] * ti_le)) | 1)
    return np.asarray(Image.fromarray(alpha).resize((c, c), Image.BILINEAR), dtype=np.float32)


def _go(o, alpha):
    """Điểm ảnh gốc dưới logo: (điểm ảnh − 255·alpha) / (1 − alpha)."""
    import numpy as np
    a = alpha[..., None]
    return np.clip((o - 255.0 * a) / (1.0 - a), 0, 255)


def _va_vien(o, alpha):
    """Vá dải viền mảnh của ngôi sao sau khi gỡ: JPEG làm nhoè mép logo nên công thức không khớp tuyệt đối đúng ở mép, còn một nét viền 1-2 điểm ảnh
    (thấy rõ khi phóng to). Chỉ vá dải hẹp (độ dốc alpha ≥ `VIEN_VA` lần lớn nhất) và chỉ ở chỗ NỀN TRƠN quanh dải (độ dốc độ sáng ngoài dải dưới
    `NEN_TRON`): chữ hay cạnh sắc đi qua logo mà vá thì bị nhoè (đã đo trên ảnh tự dựng: sai lệch lớn nhất 194 so với 28 khi không vá), ở đó giữ kết quả gỡ.
    Không có OpenCV thì giữ nguyên (đã gỡ xong, chỉ thiếu bước làm mịn)."""
    import numpy as np
    try:
        import cv2
    except Exception:
        return o
    ay, ax = np.gradient(alpha)
    do_doc = np.hypot(ax, ay)
    dai = do_doc >= VIEN_VA * do_doc.max()
    ly, lx = np.gradient(o.mean(axis=2))
    sac = np.hypot(lx, ly)
    sac[cv2.dilate(dai.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 0      # bỏ chính dải viền (nét thừa cần vá) khi đo độ trơn của nền
    tron = cv2.dilate(sac.astype(np.float32), np.ones((7, 7), np.uint8)) < NEN_TRON
    mat_na = ((dai & tron) * 255).astype(np.uint8)
    if not mat_na.any():
        return o
    return cv2.inpaint(np.round(o).astype(np.uint8), mat_na, 2, cv2.INPAINT_TELEA).astype(np.float32)


def kiem_tra(o, alpha) -> tuple:
    """(có logo không, hệ số khớp, tỉ lệ năng lượng viền sau/trước khi gỡ) cho ô ảnh `o` (float32, RGB) cùng cỡ với `alpha`."""
    import numpy as np
    ay, ax = np.gradient(alpha)
    do_doc = np.hypot(ax, ay)
    vien = do_doc > 0.1 * do_doc.max()                         # dải viền ngôi sao (ở cỡ chuẩn: 252 điểm ảnh); tính theo tỉ lệ nên đúng cả khi phóng logo
    if vien.sum() < 20:
        return False, 0.0, 0.0
    goc = _go(o, alpha)
    L, Lg = o.mean(axis=2), goc.mean(axis=2)
    ly, lx = np.gradient(L)
    ey, ex = ay * (255.0 - Lg), ax * (255.0 - Lg)              # sườn sáng mà logo trắng phải gây ra ở viền
    khop = float((lx * ex + ly * ey)[vien].sum() / max(float((ex * ex + ey * ey)[vien].sum()), 1e-6))
    gy, gx = np.gradient(Lg)
    truoc = float((np.hypot(lx, ly)[vien] ** 2).mean())
    sau = float((np.hypot(gx, gy)[vien] ** 2).mean())
    ti = sau / max(truoc, 1e-6)
    return khop >= NGUONG_KHOP and ti <= NANG_LUONG_TOI_DA, khop, ti


def ti_le_logo(w: int, h: int) -> float:
    """Logo ở ảnh w×h lớn gấp bao nhiêu lần logo lúc đo (ảnh DIEN_TICH_CHUAN): theo căn bậc hai diện tích, không theo cạnh dài."""
    return math.sqrt(w * h / DIEN_TICH_CHUAN)


def _trong_anh(w: int, h: int, cx: int, cy: int, r: int) -> bool:
    return cx - r >= 0 and cy - r >= 0 and cx + r < w and cy + r < h


def _do_chinh_xac(arr, ti_toi_da: float):
    """Dò quanh chỗ logo dự kiến: CHỈ trên đường chéo (tâm cách hai mép đúng bằng nhau), vài cỡ `CO_THU`. Trong các ô khớp ≥ `NGUONG_KHOP` mà gỡ xong viền
    không đậm lên quá `ti_toi_da` lần, trả ô gỡ xong viền PHẲNG nhất (ngang nhau trong `NGANG_NHAU` thì ô cỡ gần dự kiến nhất): (khop, ti, cx, cy, alpha),
    hoặc None. Chọn theo viền phẳng nhất chứ không theo khớp nhất: khớp nhất hay rơi vào cỡ nhỏ hơn logo thật (ảnh tự dựng: cỡ 0,94 thay vì 1,0), gỡ xong
    còn sót nhiều hơn.
    Không dò lệch chéo: 10 logo thật đều nằm đúng đường chéo, còn khi cho lệch chéo 1 điểm ảnh thì 9/194 ô KHÔNG có logo (cắt ngẫu nhiên từ ảnh Gemini
    thật) bị nhận nhầm, cả 9 đều ở ô lệch chéo. Đo 1200 ô không logo (09/12/2026): `ti_toi_da` = 1,3 nhận nhầm 1,08%, 0,9 còn 0,17%,
    `NANG_LUONG_CHAC` = 0,8 không ô nào (bản cũ chỉ thử MỘT chỗ: 0,5%). Cái giá của 0,8: logo nằm dưới nét chữ hay trên nền sáng rối (viền trước và sau
    khi gỡ đều do chữ / vân nền quyết định, tỉ lệ ~1,0 đến 1,1, y như ô không logo; cả tương quan hình ngôi sao cũng không tách được) không tự gỡ: ca đó
    chờ Claude thấy rồi `rong=True` gỡ với 1,3."""
    h, w = arr.shape[:2]
    q = ti_le_logo(w, h)
    d0 = int(round(CACH_MEP * q))
    n = max(DO_LECH_TOI_THIEU, int(round(DO_LECH_VI_TRI * math.sqrt(w * h))))
    goc = ban_do_alpha()
    dat = []
    for s in CO_THU:
        alpha = goc if abs(q * s - 1.0) < 1e-3 else _phong(goc, q * s)
        r = alpha.shape[0] // 2
        for t in range(-n, n + 1):
            cx, cy = w - (d0 + t), h - (d0 + t)
            if not _trong_anh(w, h, cx, cy, r):
                continue
            _, khop, ti = kiem_tra(arr[cy - r:cy + r + 1, cx - r:cx + r + 1], alpha)
            if khop >= NGUONG_KHOP and ti <= ti_toi_da:
                dat.append((abs(s - 1.0), ti, (khop, ti, cx, cy, alpha)))
    if not dat:
        return None
    # ti chênh trong NGANG_NHAU coi như ngang nhau, khi đó lấy cỡ gần cỡ dự kiến nhất: logo dưới nét chữ, cỡ to hơn logo thật có ti thấp hơn một chút
    # (ảnh tự dựng: cỡ 1,02 ra 1,06, đúng cỡ 1,12) nhưng gỡ xong còn sót viền ngôi sao; ở ảnh thật lệch chỗ 1 điểm ảnh làm ti gấp 2-3 lần nên không lẫn.
    moc = min(d[1] for d in dat) * (1 + NGANG_NHAU) + 0.01
    return min((d for d in dat if d[1] <= moc), key=lambda d: (d[0], d[1]))[2]


def _do_rong(arr):
    """Dò RỘNG khi đã có người (Claude) thấy logo mà `_do_chinh_xac` không ra (Google đổi chỗ / cỡ logo): khớp mẫu phần sườn sáng của ngôi sao trên vùng
    góc phải dưới, cỡ 0,75 đến 1,5 lần và tâm cách mép 0,6 đến 1,6 lần chỗ dự kiến. Trả (khop, ti, cx, cy, alpha) của ô tương quan cao nhất khi tương quan ≥
    `NGUONG_TUONG_QUAN`, hoặc None. Cần OpenCV."""
    import numpy as np
    try:
        import cv2
    except Exception:
        return None
    h, w = arr.shape[:2]
    q = ti_le_logo(w, h)
    L = arr.mean(axis=2)
    goc = ban_do_alpha()
    tot = None
    for s in np.arange(0.75, 1.5 + 1e-6, 0.03):
        alpha = _phong(goc, q * s)
        c = alpha.shape[0]
        r = c // 2
        gan, xa = int(CACH_MEP * q * 0.6), int(CACH_MEP * q * 1.6)
        x0, y0 = w - xa - r, h - xa - r
        x1, y1 = w - gan + r + 1, h - gan + r + 1
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            continue
        do_mo = 3.0 * q * s
        vung = L[y0:y1, x0:x1]
        hp = (vung - cv2.GaussianBlur(vung, (0, 0), do_mo)).astype(np.float32)
        mau = (alpha - cv2.GaussianBlur(alpha, (0, 0), do_mo)).astype(np.float32)
        _, tq, _, vt = cv2.minMaxLoc(cv2.matchTemplate(hp, mau, cv2.TM_CCOEFF_NORMED))
        if tot is None or tq > tot[0]:
            tot = (tq, x0 + vt[0] + r, y0 + vt[1] + r, alpha)
    if tot is None or tot[0] < NGUONG_TUONG_QUAN:
        return None
    tq, cx, cy, alpha = tot
    r = alpha.shape[0] // 2
    if not _trong_anh(w, h, cx, cy, r):
        return None
    _, khop, ti = kiem_tra(arr[cy - r:cy + r + 1, cx - r:cx + r + 1], alpha)
    return (khop, ti, cx, cy, alpha) if ti <= NANG_LUONG_TOI_DA else None


def xoa(anh, rong: bool = False):
    """Gỡ logo Gemini khỏi ảnh PIL. Trả (ảnh RGB, thông tin {xoa, khop, ti, ly_do, cach, tam}); không chắc có logo thì trả nguyên ảnh (đã đổi RGB).
    `rong=True`: đã có người THẤY logo (Claude kiểm ảnh bìa) nên nới ngưỡng viền (`NANG_LUONG_TOI_DA` thay `NANG_LUONG_CHAC`), và chỗ dự kiến không ra thì
    dò rộng thêm (`_do_rong`); `cach` = "chinh_xac" | "do_rong", `tam` = (cách mép phải, cách mép dưới) của tâm logo đã gỡ."""
    import numpy as np
    from PIL import Image
    anh = anh.convert("RGB")
    if not bat():
        return anh, {"xoa": False, "ly_do": "tắt (GEMINI_XOA_LOGO=0)"}
    arr = np.asarray(anh, dtype=np.float32)
    tot, cach = _do_chinh_xac(arr, NANG_LUONG_TOI_DA if rong else NANG_LUONG_CHAC), "chinh_xac"
    if tot is None and rong:
        rong_ra = _do_rong(arr)
        if rong_ra is not None and rong_ra[0] >= NGUONG_KHOP:
            tot, cach = rong_ra, "do_rong"
    if tot is None:
        return anh, {"xoa": False, "ly_do": "không chắc có logo đúng chỗ"}
    khop, ti, cx, cy, alpha = tot
    r = alpha.shape[0] // 2
    ra = arr.copy()
    ra[cy - r:cy + r + 1, cx - r:cx + r + 1] = _va_vien(_go(arr[cy - r:cy + r + 1, cx - r:cx + r + 1], alpha), alpha)
    return (Image.fromarray(np.round(ra).astype(np.uint8)),
            {"xoa": True, "khop": round(khop, 2), "ti": round(ti, 2), "ly_do": "", "cach": cach, "tam": (anh.width - cx, anh.height - cy)})
