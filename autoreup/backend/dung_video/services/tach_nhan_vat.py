"""Ghép thumbnail từ các NHÂN VẬT cắt ra từ khung hình của video (kiểu ảnh bìa "nhiều nhân vật cận cảnh đứng cạnh nhau trên một nền cảnh").

Chỉ làm phần ghép TẠI MÁY; việc hài hoà ánh sáng, làm nền điện ảnh và vẽ chữ do AI làm sau đó (`ai/lam_moi_thumbnail.lam_moi(..., kieu="ghep")`), nên khớp
quyết định "chữ trên ảnh do AI vẽ, máy không in tên". Khác kiểu cũ (AI vẽ lại cả nhân vật) ở chỗ MẶT VÀ TRANG PHỤC LÀ CỦA CHÍNH VIDEO.

Các bước, đều bằng OpenCV + onnxruntime (không thêm thư viện Python), ba mô hình ONNX nhỏ ở `<ổ dự án>\\Tools\\tach-nhan-vat` hoặc thư mục `NHAN_VAT_MODEL_DIR`:
1. `lay_khung_mau`: ffmpeg lấy vài chục khung rải đều video (bỏ đầu/cuối).
2. Dò mặt bằng YuNet (`face_detection_yunet_2023mar.onnx`, ~0,2 MB); chỉ giữ mặt đủ to, rõ nét, nhìn gần chính diện, không sát mép khung.
3. `chon_nhan_vat`: xếp ứng viên theo chất lượng, loại trùng người bằng vector mặt SFace (`face_recognition_sface_2021dec.onnx`, ~37 MB), lấy tối đa 3 người KHÁC NHAU.
4. `cat_nguoi`: tách người trong vùng quanh mặt bằng u2net (`u2net_human_seg.onnx`, ~176 MB, ~0,8 giây một ảnh trên i3-10100), chỉ giữ thành phần dính liền chứa mặt.
5. `ghep`: nền = khung ít mặt nhất, làm mờ và tối; nhân vật đứng từ đáy ảnh lên, người rõ nhất ở giữa và đè lên hai người hai bên, mỗi người có viền sáng và bóng đổ.

Thiếu mô hình hoặc không thấy nhân vật rõ mặt thì ném `LoiAnhBia` (người gọi báo lỗi; KHÔNG có đường dự phòng làm ảnh khác tại máy).
"""

import importlib.util
import math
import os
from pathlib import Path
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

from backend.shared.constants.cau_hinh import THU_MUC_GOC
from backend.dung_video.services.anh_bia_moi import LoiAnhBia, _lay_khung


THU_MUC_MO_HINH = Path(os.environ.get("NHAN_VAT_MODEL_DIR") or Path(THU_MUC_GOC.anchor) / "Tools" / "tach-nhan-vat")
TEN_MO_HINH = {"mat": "face_detection_yunet_2023mar.onnx", "nhan_dang": "face_recognition_sface_2021dec.onnx", "tach": "u2net_human_seg.onnx"}

SO_KHUNG = 36                       # số khung mẫu rải đều video (bỏ `LE_DAU_CUOI` mỗi đầu: tiêu đề phim, màn kết)
LE_DAU_CUOI = 0.06
CANH_KHUNG = 1280                   # cạnh rộng tối đa của khung khi xử lý
SO_NHAN_VAT_TOI_DA = 3
DIEM_MAT_TOI_THIEU = 0.85           # độ tin cậy của YuNet
MAT_CAO_TOI_THIEU = 0.10            # chiều cao mặt / chiều cao khung: nhỏ hơn thì không phải cận cảnh (và phải phóng to nhiều nên mờ)
MAT_DAY_TOI_DA = 0.70               # chân cằm không thấp hơn mức này của khung: còn chỗ cho vai và ngực trên đường cắt phụ đề
CAT_DAY = 0.84                      # chỉ lấy phần người phía TRÊN mức này của khung: dải dưới thường có phụ đề cứng và logo kênh, đừng để chúng dính vào nhân vật
THAN_TOI_DA = 2.6                  # chỉ lấy thân người tới chừng này lần chiều cao mặt tính từ đỉnh mặt (đầu, vai, ngực): phần dưới hay dính người khác đứng trước/sau và tay chân vụn
PHONG_TO_TOI_DA = 1.4               # không phóng nhân vật quá chừng này lần so với khung gốc (phóng nhiều thì mờ; người nhỏ hơn cứ để nhỏ)
LECH_CHINH_DIEN_TOI_DA = 0.45       # |mũi - giữa hai mắt| / khoảng cách hai mắt: lớn hơn thì mặt nghiêng quá
NGUONG_CUNG_NGUOI = 0.30            # độ giống cosin của vector SFace từ mức này trở lên coi là cùng một người (ngưỡng gốc của SFace là 0,363; thấp hơn để chắc chắn khác người)
DIEN_TICH_NGUOI_TOI_THIEU = 0.10    # phần người trong vùng cắt; ít hơn thì tách hỏng, bỏ ứng viên
SO_UNG_VIEN_THU = 40                # xét tối đa chừng này ứng viên tốt nhất (mỗi ứng viên tốn một lần nhận dạng mặt, có thể một lần tách người)
CANH_TACH = 320                     # u2net nhận ảnh vuông 320x320

_khoa = threading.Lock()
_phien: dict = {}


def duong_dan_mo_hinh(khoa: str) -> Path:
    return THU_MUC_MO_HINH / TEN_MO_HINH[khoa]


def san_sang() -> tuple:
    """(dùng được không, lý do nếu không). Chỉ đọc cấu hình và kiểm tra file, không nạp mô hình."""
    for ten in ("cv2", "numpy", "onnxruntime", "PIL"):
        if importlib.util.find_spec(ten) is None:
            return False, f"Thiếu thư viện {ten} (pip install -r requirements-local.txt)."
    thieu = [t for k, t in TEN_MO_HINH.items() if not duong_dan_mo_hinh(k).is_file()]
    if thieu:
        return False, f"Thiếu mô hình ghép nhân vật ({', '.join(thieu)}) ở {THU_MUC_MO_HINH}. Cách tải: docs/cai-dat.md, mục \"Ghép nhân vật cho ảnh bìa\"."
    return True, ""


def trang_thai() -> dict:
    ok, ly_do = san_sang()
    return {"san_sang": ok, "ly_do": ly_do, "thu_muc_mo_hinh": str(THU_MUC_MO_HINH)}


# ---------------------------------------------------------------- mô hình (nạp lười, giữ lại)
def _bo_do_mat(rong: int, cao: int):
    import cv2
    with _khoa:
        bo = _phien.get("mat")
        if bo is None:
            bo = cv2.FaceDetectorYN.create(str(duong_dan_mo_hinh("mat")), "", (rong, cao), DIEM_MAT_TOI_THIEU - 0.1, 0.3, 30)
            _phien["mat"] = bo
        bo.setInputSize((rong, cao))
        return bo


def _bo_nhan_dang():
    import cv2
    with _khoa:
        bo = _phien.get("nhan_dang")
        if bo is None:
            bo = cv2.FaceRecognizerSF.create(str(duong_dan_mo_hinh("nhan_dang")), "")
            _phien["nhan_dang"] = bo
        return bo


def _phien_tach():
    import onnxruntime
    with _khoa:
        s = _phien.get("tach")
        if s is None:
            s = onnxruntime.InferenceSession(str(duong_dan_mo_hinh("tach")), providers=["CPUExecutionProvider"])
            _phien["tach"] = s
        return s


# ---------------------------------------------------------------- khung hình
def _doc_anh(duong_dan: Path):
    """Ảnh BGR, thu nhỏ về rộng tối đa `CANH_KHUNG`. Đọc bằng np.fromfile vì cv2.imread không đọc được đường dẫn Windows có chữ Hán."""
    import cv2
    import numpy as np
    anh = cv2.imdecode(np.fromfile(str(duong_dan), dtype=np.uint8), cv2.IMREAD_COLOR)
    if anh is None:
        return None
    h, w = anh.shape[:2]
    if w > CANH_KHUNG:
        anh = cv2.resize(anh, (CANH_KHUNG, max(2, round(h * CANH_KHUNG / w))), interpolation=cv2.INTER_AREA)
    return anh


def lay_khung_mau(video, thoi_luong, tmp: Path, so_khung: int = SO_KHUNG) -> list:
    """[(giây, đường dẫn ảnh)] của các khung rải đều video. Không biết thời lượng thì thử vài mốc giây đầu. Lấy song song 4 luồng (mỗi khung một lần ffmpeg tua tới)."""
    if thoi_luong and thoi_luong > 20:
        giays = [thoi_luong * (LE_DAU_CUOI + (1 - 2 * LE_DAU_CUOI) * i / (so_khung - 1)) for i in range(so_khung)]
    elif thoi_luong:
        n = max(4, min(so_khung, int(thoi_luong)))
        giays = [thoi_luong * (0.1 + 0.8 * i / (n - 1)) for i in range(n)]
    else:
        giays = [1, 3, 5, 8, 12, 16, 20, 25]

    def mot(i_giay):
        i, giay = i_giay
        f = tmp / f"m{i:02d}.jpg"
        return (round(giay, 2), f) if _lay_khung(Path(video), giay, f) else None
    with ThreadPoolExecutor(max_workers=4) as pool:
        return [r for r in pool.map(mot, enumerate(giays)) if r]


def _net(anh) -> float:
    """Độ nét: phương sai Laplace của bản xám (cạnh rộng 320 khi là cả khung)."""
    import cv2
    xam = cv2.cvtColor(anh, cv2.COLOR_BGR2GRAY) if anh.ndim == 3 else anh
    return float(cv2.Laplacian(xam, cv2.CV_32F).var())


# ---------------------------------------------------------------- dò mặt và chọn người
def mat_dung_duoc(mat, rong: int, cao: int) -> bool:
    """Một mặt do YuNet dò (hàng [x, y, w, h, 5 điểm mốc, độ tin cậy]) có dùng làm nhân vật cận cảnh được không."""
    x, y, w, h = (float(v) for v in mat[:4])
    if float(mat[14]) < DIEM_MAT_TOI_THIEU or h / cao < MAT_CAO_TOI_THIEU or w <= 0:
        return False
    if x < 0.01 * rong or x + w > 0.99 * rong or y - 0.4 * h < 0.01 * cao or y + h > MAT_DAY_TOI_DA * cao:
        return False                                          # mặt sát/vượt mép, hoặc đỉnh đầu (cao hơn hộp mặt chừng 0,4 chiều cao mặt; búi tóc cao hơn nữa thì `cat_nguoi` bắt bằng mặt nạ) ra khỏi khung: cắt người ra sẽ cụt đầu
    mat_phai, mat_trai, mui = (float(mat[4]), float(mat[5])), (float(mat[6]), float(mat[7])), (float(mat[8]), float(mat[9]))
    khoang = abs(mat_trai[0] - mat_phai[0])
    if khoang < 1e-3:
        return False
    return abs(mui[0] - (mat_trai[0] + mat_phai[0]) / 2) / khoang <= LECH_CHINH_DIEN_TOI_DA


def chat_luong_mat(anh, mat) -> float:
    """Điểm để xếp ứng viên: mặt càng to, càng nét, càng chắc càng cao."""
    import cv2
    cao, rong = anh.shape[:2]
    x, y, w, h = (int(max(0, v)) for v in mat[:4])
    vung = anh[y:min(cao, y + h), x:min(rong, x + w)]
    if vung.size == 0:
        return 0.0
    vung = cv2.resize(vung, (96, 96), interpolation=cv2.INTER_AREA)
    return (float(mat[3]) / cao) * math.log1p(_net(vung)) * float(mat[14])


def _do_mat(anh) -> list:
    cao, rong = anh.shape[:2]
    _, mats = _bo_do_mat(rong, cao).detect(anh)
    return [] if mats is None else [m for m in mats]


def _vec_mat(anh, mat):
    import numpy as np
    bo = _bo_nhan_dang()
    v = bo.feature(bo.alignCrop(anh, mat))[0].astype("float32")
    return v / (float(np.linalg.norm(v)) or 1.0)


def cung_nguoi(a, b) -> bool:
    import numpy as np
    return float(np.dot(a, b)) >= NGUONG_CUNG_NGUOI


# ---------------------------------------------------------------- tách người
def _mat_na_nguoi(vung):
    """Mặt nạ người (float 0..1, cùng cỡ `vung`) của u2net_human_seg. Tiền xử lý đúng như rembg: chia cho giá trị lớn nhất rồi chuẩn hoá ImageNet."""
    import cv2
    import numpy as np
    cao, rong = vung.shape[:2]
    rgb = cv2.cvtColor(cv2.resize(vung, (CANH_TACH, CANH_TACH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype("float32")
    rgb = rgb / max(float(rgb.max()), 1e-6)
    rgb = (rgb - np.array([0.485, 0.456, 0.406], dtype="float32")) / np.array([0.229, 0.224, 0.225], dtype="float32")
    phien = _phien_tach()
    ra = phien.run(None, {phien.get_inputs()[0].name: rgb.transpose(2, 0, 1)[None].astype("float32")})[0][0, 0]
    ra = (ra - ra.min()) / max(float(ra.max() - ra.min()), 1e-6)
    return cv2.resize(ra.astype("float32"), (rong, cao), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def cat_nguoi(anh, mat, mat_khac=()) -> dict | None:
    """Cắt người có `mat` ra khỏi khung `anh` (BGR): {"rgba": ảnh BGRA đã cắt sát, "mat_h": cao mặt, "mat_cx": hoành độ tâm mặt, "mat_cy": tung độ tâm mặt (trong ảnh cắt)};
    None khi tách hỏng (người quá bé so với vùng cắt, không có thành phần chứa mặt). Chỉ tách trong vùng quanh mặt (rộng ±2,4 bề rộng mặt, từ 1,7 chiều cao mặt phía trên đầu xuống đường cắt `CAT_DAY`)
    để mô hình 320x320 có đủ chi tiết, rồi chỉ giữ thành phần dính liền chứa mặt, cắt dải ngang quanh mặt, và XOÁ vùng quanh các khuôn mặt KHÁC trong khung (`mat_khac`):
    người đứng chồng lên nhau dính liền thành một khối nên không có cách nào khác để tách họ ra."""
    import cv2
    import numpy as np
    cao, rong = anh.shape[:2]
    x, y, w, h = (float(v) for v in mat[:4])
    cx = x + w / 2
    x0, x1 = int(max(0, cx - 2.4 * w)), int(min(rong, cx + 2.4 * w))
    y0, y1 = int(max(0, y - 1.7 * h)), int(min(CAT_DAY * cao, y + THAN_TOI_DA * h))
    vung = anh[y0:y1, x0:x1]
    if vung.size == 0:
        return None
    mn = _mat_na_nguoi(vung)
    nhi_phan = (mn > 0.5).astype("uint8")
    _, nhan = cv2.connectedComponents(nhi_phan)
    px, py = int(round(cx - x0)), int(round(y + 0.55 * h - y0))
    chon = int(nhan[py, px]) if 0 <= py < nhan.shape[0] and 0 <= px < nhan.shape[1] else 0
    if chon == 0:                                              # tâm mặt trượt mặt nạ: lấy nhãn nhiều nhất trong hộp mặt
        con = nhan[max(0, int(y - y0)):int(y + h - y0), max(0, int(x - x0)):int(x + w - x0)]
        con = con[con > 0]
        if con.size == 0:
            return None
        chon = int(np.bincount(con).argmax())
    thanh_phan = (nhan == chon)
    if thanh_phan.mean() < DIEN_TICH_NGUOI_TOI_THIEU:
        return None
    thanh_phan = cv2.dilate(thanh_phan.astype("uint8"), np.ones((3, 3), np.uint8), iterations=2).astype("float32")
    alpha = ((mn - 0.3) / 0.4).clip(0, 1) * thanh_phan
    cot = np.arange(vung.shape[1], dtype="float32")
    ngoai = np.abs(cot - (cx - x0)) / w                        # khoảng cách tới tâm mặt tính theo bề rộng mặt
    alpha = alpha * (1.0 - ((ngoai - 2.3) / 0.4).clip(0, 1))[None, :]
    for om in mat_khac:                                        # người khác lọt vào vùng cắt (đứng trước/sau, mặt bé hoặc bị khuất): xoá từ trên đầu tới ngực của họ
        ox, oy, ow, oh = (float(v) for v in om[:4])
        if x - 0.3 * w < ox + ow / 2 < x + 1.3 * w and y - 0.3 * h < oy + oh / 2 < y + 1.3 * h:
            continue                                           # chính là mặt này
        alpha[max(0, int(oy - 1.0 * oh - y0)):max(0, int(oy + 3.0 * oh - y0)), max(0, int(ox - 0.7 * ow - x0)):max(0, int(ox + 1.7 * ow - x0))] = 0.0
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    if y0 == 0 and bool((alpha[:2] > 0.1).any()):                # mặt nạ người chạm mép TRÊN của khung gốc: đầu (hoặc búi tóc) đã bị khung cắt cụt, ghép lên ảnh sẽ có đỉnh đầu phẳng
        return None
    cham_day = bool((alpha[-3:] > 0.05).any())                 # người có tràn tới đường cắt không (không thì đáy là chỗ người tự hết, không cần mờ)
    do_mo = max(4, int(0.3 * h))                               # đường cắt ngang ở mép dưới vùng: mờ dần để không lộ cạnh cứng; `ghep` đẩy đoạn mờ này xuống NGOÀI đáy ảnh
    alpha[-do_mo:] *= np.linspace(1.0, 0.0, do_mo, dtype="float32")[:, None]
    ys, xs = np.where(alpha > 0.05)
    if ys.size == 0:
        return None
    bx0, bx1, by0, by1 = max(0, xs.min() - 2), min(alpha.shape[1], xs.max() + 3), max(0, ys.min() - 2), min(alpha.shape[0], ys.max() + 3)
    rgba = np.dstack([vung, (alpha * 255).astype("uint8")])[by0:by1, bx0:bx1]
    day_mo = max(0, do_mo - (alpha.shape[0] - by1)) if cham_day else 0       # đoạn mờ còn lại trong ảnh cắt (đuôi alpha <= 0,05 đã bị gọn đi)
    return {"rgba": rgba, "mat_h": h, "mat_cx": (cx - x0) - bx0, "mat_cy": (y + h / 2 - y0) - by0, "day_mo": day_mo}


def chon_nhan_vat(khung: list, so_nhan_vat: int = SO_NHAN_VAT_TOI_DA) -> tuple:
    """Từ [(giây, đường dẫn ảnh)] chọn tối đa `so_nhan_vat` NGƯỜI KHÁC NHAU, rõ mặt, đã cắt. Trả (danh sách nhân vật theo thứ tự tốt nhất trước, danh sách khung đã đọc
    [{giay, anh, net, mat_tong}] để chọn nền). Mỗi nhân vật: {giay, anh_khung, mat, chat_luong, vec, rgba, mat_h, mat_cx, mat_cy}. Ném LoiAnhBia khi không có ai."""
    cac_khung, ung_vien = [], []
    for giay, duong in khung:
        anh = _doc_anh(duong)
        if anh is None:
            continue
        cao, rong = anh.shape[:2]
        mats = _do_mat(anh)
        k = {"giay": giay, "anh": anh, "net": _net(anh), "mat_tong": sum(float(m[2]) * float(m[3]) for m in mats) / (rong * cao)}
        cac_khung.append(k)
        for m in mats:
            if mat_dung_duoc(m, rong, cao):
                ung_vien.append({"giay": giay, "anh_khung": anh, "mat": m, "mat_khac": [o for o in mats if o is not m], "chat_luong": chat_luong_mat(anh, m)})
    if not cac_khung:
        raise LoiAnhBia("Không lấy được khung hình nào từ video để tìm nhân vật.")
    if not ung_vien:
        raise LoiAnhBia("Không thấy nhân vật nào rõ mặt, nhìn gần chính diện trong các khung hình của video (video không có người hoặc cảnh quá xa).")
    ung_vien.sort(key=lambda c: c["chat_luong"], reverse=True)
    chon: list = []
    for c in ung_vien[:SO_UNG_VIEN_THU]:
        if len(chon) >= so_nhan_vat:
            break
        c["vec"] = _vec_mat(c["anh_khung"], c["mat"])
        if any(cung_nguoi(c["vec"], o["vec"]) for o in chon):
            continue                                           # cùng một người đã chọn ở khung khác
        cat = cat_nguoi(c["anh_khung"], c["mat"], c["mat_khac"])
        if cat is None:
            continue
        chon.append({**c, **cat})
    if not chon:
        raise LoiAnhBia("Có mặt người nhưng không tách được nhân vật ra khỏi nền (người quá bé hoặc nền lẫn với người).")
    return chon, cac_khung


def chon_nen(cac_khung: list):
    """Khung làm nền: ít mặt nhất (cảnh), đủ nét, không quá tối hay cháy. Trả (ảnh BGR, giây)."""
    import cv2
    tot = []
    for k in cac_khung:
        sang = float(cv2.cvtColor(k["anh"], cv2.COLOR_BGR2GRAY).mean())
        if 25 <= sang <= 225:
            tot.append(k)
    tot = tot or cac_khung
    k = max(tot, key=lambda k: k["net"] * (1.0 - min(1.0, 8.0 * k["mat_tong"])))
    return k["anh"], k["giay"]


# ---------------------------------------------------------------- ghép bố cục
def bo_cuc(so: int, rong: int, cao: int) -> list:
    """[(chỉ số nhân vật, hoành độ tâm mặt theo tỉ lệ rộng, cỡ mặt theo tỉ lệ cạnh tham chiếu)] THEO THỨ TỰ VẼ (người vẽ sau đè lên người vẽ trước). Nhân vật 0 là người rõ nhất:
    luôn ở giữa/trước. Ảnh dọc chỉ ghép tối đa 2 người."""
    if rong < cao:
        so = min(so, 2)
    if so >= 3:
        return [(1, 0.20, 0.27), (2, 0.80, 0.27), (0, 0.50, 0.31)]
    if so == 2:
        return [(1, 0.30 if rong < cao else 0.32, 0.31), (0, 0.70 if rong < cao else 0.68, 0.34)]
    return [(0, 0.50, 0.38)]


def _nen_lam_mo(nen, rong: int, cao: int):
    """Khung nền phủ kín ảnh, làm mờ và tối để nhân vật nổi lên; không xoá hẳn cảnh vì AI còn dùng nó để dựng nền cho hợp truyện."""
    import cv2
    import numpy as np
    h, w = nen.shape[:2]
    k = max(rong / w, cao / h)
    nen = cv2.resize(nen, (max(rong, round(w * k)), max(cao, round(h * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    y0, x0 = (nen.shape[0] - cao) // 2, (nen.shape[1] - rong) // 2
    nen = nen[y0:y0 + cao, x0:x0 + rong]
    nen = cv2.GaussianBlur(nen, (0, 0), sigmaX=max(6.0, rong / 90)).astype("float32") * 0.72
    yy, xx = np.mgrid[0:cao, 0:rong].astype("float32")
    gan_mep = np.sqrt(((xx - rong / 2) / (rong / 2)) ** 2 + ((yy - cao / 2) / (cao / 2)) ** 2)
    return (nen * (1.0 - 0.35 * np.clip(gan_mep - 0.55, 0, 1))[..., None]).clip(0, 255).astype("uint8")


def ghep(nhan_vat: list, nen, kich_thuoc: tuple):
    """Ảnh PIL RGB `kich_thuoc` = (rộng, cao): nền mờ + các nhân vật (mỗi người có bóng đổ và viền sáng), đứng từ đáy ảnh lên, căn theo tâm mặt."""
    import cv2
    import numpy as np
    from PIL import Image
    rong, cao = kich_thuoc
    tham_chieu = cao if rong >= cao else rong * 1.15
    nen_bgr = _nen_lam_mo(nen, rong, cao)
    canvas = np.dstack([nen_bgr, np.full((cao, rong), 255, np.uint8)]).astype("float32")
    bo_day = max(3, round(rong / 250))                         # độ dày viền sáng (điểm ảnh)
    for i, tam_x, co_mat in bo_cuc(len(nhan_vat), rong, cao):
        nv = nhan_vat[i]
        rgba = nv["rgba"]
        h0, w0 = rgba.shape[:2]
        he_so = co_mat * tham_chieu / nv["mat_h"]
        he_so = min(he_so, PHONG_TO_TOI_DA, 0.97 * cao / h0, (0.5 if len(nhan_vat) >= 3 else 0.62) * rong / w0)       # không phóng quá nhiều, không cao hơn khung (chừa lề trên), không rộng quá phần của mình
        w1, h1 = max(2, round(w0 * he_so)), max(2, round(h0 * he_so))
        nho = cv2.resize(rgba, (w1, h1), interpolation=cv2.INTER_AREA if he_so < 1 else cv2.INTER_CUBIC)
        x = int(round(tam_x * rong - nv["mat_cx"] * he_so))
        y = int(round(cao - h1 + nv.get("day_mo", 0) * he_so + 0.02 * cao))   # người đứng từ đáy lên, đoạn mờ ở mép cắt nằm ngoài đáy ảnh
        a = nho[..., 3].astype("float32") / 255.0
        mau = nho[..., :3].astype("float32")
        net_vien = cv2.dilate((a > 0.4).astype("uint8"), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * bo_day + 1, 2 * bo_day + 1)))
        vien = cv2.GaussianBlur(net_vien.astype("float32"), (3, 3), 0)
        bong = cv2.GaussianBlur(a, (0, 0), sigmaX=max(4.0, rong / 100)) * 0.55
        lech_x, lech_y = round(rong / 160), round(rong / 200)    # bóng đổ lệch xuống phải; viền sáng và người thì khít nhau
        for lop_a, lop_mau, dx, dy in ((bong, np.zeros_like(mau), lech_x, lech_y), (vien, np.full_like(mau, 245.0), 0, 0), (a, mau, 0, 0)):    # bóng → viền sáng → người
            _dan(canvas, lop_a, lop_mau, x + dx, y + dy)
    return Image.fromarray(cv2.cvtColor(canvas[..., :3].clip(0, 255).astype("uint8"), cv2.COLOR_BGR2RGB))


def _dan(canvas, a, mau, x: int, y: int) -> None:
    """Dán lớp (alpha `a` 0..1, màu `mau` BGR) vào `canvas` tại (x, y); phần ra ngoài ảnh bị cắt."""
    ch, cr = canvas.shape[:2]
    h, w = a.shape
    sx0, sy0 = max(0, -x), max(0, -y)
    dx0, dy0 = max(0, x), max(0, y)
    dx1, dy1 = min(cr, x + w), min(ch, y + h)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    aa = a[sy0:sy0 + (dy1 - dy0), sx0:sx0 + (dx1 - dx0)][..., None]
    cu = canvas[dy0:dy1, dx0:dx1, :3]
    canvas[dy0:dy1, dx0:dx1, :3] = cu * (1.0 - aa) + mau[sy0:sy0 + (dy1 - dy0), sx0:sx0 + (dx1 - dx0)] * aa


def ghep_tu_video(video, thoi_luong, dst: Path, kich_thuoc: tuple | None = None, so_nhan_vat: int = SO_NHAN_VAT_TOI_DA) -> dict:
    """Làm ảnh ghép nhân vật của `video` vào `dst` (JPEG). `kich_thuoc` (rộng, cao) mặc định theo khung hình của video (ngang thì 16:9 rộng 1280). Trả
    {so_nhan_vat, giay (khung lấy từng người), nen_giay, kich_thuoc}; ném LoiAnhBia khi thiếu mô hình hoặc không có nhân vật dùng được."""
    ok, ly_do = san_sang()
    if not ok:
        raise LoiAnhBia(ly_do)
    tmp = Path(tempfile.mkdtemp(prefix="nhanvat-"))
    try:
        khung = lay_khung_mau(video, thoi_luong, tmp)
        if not khung:
            raise LoiAnhBia("Không lấy được khung hình nào từ video (file hỏng hoặc quá ngắn).")
        nhan_vat, cac_khung = chon_nhan_vat(khung, so_nhan_vat)
        nen, nen_giay = chon_nen(cac_khung)
        if kich_thuoc is None:
            h, w = nen.shape[:2]
            kich_thuoc = (w, h)
        anh = ghep(nhan_vat, nen, kich_thuoc)
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        anh.save(dst, "JPEG", quality=92)
        return {"so_nhan_vat": min(len(nhan_vat), 2 if kich_thuoc[0] < kich_thuoc[1] else 3), "giay": [round(n["giay"]) for n in nhan_vat],
                "nen_giay": round(nen_giay), "kich_thuoc": list(kich_thuoc)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
