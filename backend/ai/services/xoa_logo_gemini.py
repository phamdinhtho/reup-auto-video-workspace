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
(2) gỡ xong viền không đậm lên quá `NANG_LUONG_TOI_DA` lần. Không có logo thì gỡ tạo viền mới: đo được gấp 2 đến 170 lần.
Không chắc thì giữ nguyên ảnh. Ảnh cỡ khác 1024 thử thêm logo phóng theo cạnh dài; Google đổi cỡ hay chỗ logo thì chỉ là không gỡ, không làm hỏng ảnh.

Dấu ẩn SynthID của Google nằm rải trong điểm ảnh, không phải logo này, nên việc gỡ chỉ bỏ dấu NHÌN THẤY. Muốn khai báo nội dung do AI tạo khi đăng thì bật
nhãn AI của bộ đăng. Tắt việc gỡ bằng `GEMINI_XOA_LOGO=0`."""

import base64
import os
import zlib

CACH_MEP = 90                 # tâm logo cách mép phải và mép dưới (điểm ảnh, ở ảnh cạnh dài CANH_CHUAN)
CANH_CHUAN = 1024             # cạnh dài của ảnh lúc đo
NUA = 27                      # bản đồ alpha là ô (2·NUA+1)² quanh tâm logo
NGUONG_KHOP = 0.6
NANG_LUONG_TOI_DA = 1.3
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


def xoa(anh):
    """Gỡ logo Gemini khỏi ảnh PIL. Trả (ảnh RGB, thông tin {xoa, khop, ti, ly_do}); không chắc có logo thì trả nguyên ảnh (đã đổi RGB)."""
    import numpy as np
    from PIL import Image
    anh = anh.convert("RGB")
    if not bat():
        return anh, {"xoa": False, "ly_do": "tắt (GEMINI_XOA_LOGO=0)"}
    w, h = anh.size
    goc_alpha = ban_do_alpha()
    ung_vien = [(1.0, goc_alpha)]
    ti_le = max(w, h) / CANH_CHUAN
    if abs(ti_le - 1.0) > 0.02:                                  # ảnh cỡ khác: thử thêm logo phóng theo cạnh dài
        ung_vien.append((ti_le, _phong(goc_alpha, ti_le)))
    arr = np.asarray(anh, dtype=np.float32)
    tot = None
    for k, alpha in ung_vien:
        r = alpha.shape[0] // 2
        cx, cy = int(round(w - CACH_MEP * k)), int(round(h - CACH_MEP * k))
        if cx - r < 0 or cy - r < 0 or cx + r >= w or cy + r >= h:
            continue
        o = arr[cy - r:cy + r + 1, cx - r:cx + r + 1]
        co, khop, ti = kiem_tra(o, alpha)
        if tot is None or khop > tot[1]:
            tot = (co, khop, ti, cx, cy, r, alpha)
    if tot is None:
        return anh, {"xoa": False, "ly_do": "ảnh quá nhỏ"}
    co, khop, ti, cx, cy, r, alpha = tot
    if not co:
        return anh, {"xoa": False, "khop": round(khop, 2), "ti": round(ti, 2), "ly_do": "không chắc có logo đúng chỗ"}
    ra = arr.copy()
    ra[cy - r:cy + r + 1, cx - r:cx + r + 1] = _va_vien(_go(arr[cy - r:cy + r + 1, cx - r:cx + r + 1], alpha), alpha)
    return Image.fromarray(np.round(ra).astype(np.uint8)), {"xoa": True, "khop": round(khop, 2), "ti": round(ti, 2), "ly_do": ""}
