"""Theo dõi một vật thể do người dùng khoanh ở MỘT khung hình, qua các khung hình sau đó (OpenCV + ffmpeg).

Kết quả là các điểm `[giây, x, y, w, h]` (toạ độ 0..1 của khung hình) để `che_vung_dong` che đúng chỗ vật thể đang ở. Không nhận ra "vật thể là gì": chỉ bám theo
hình dạng/màu sắc của vùng được khoanh. Bộ theo dõi chính là ViT (`TrackerVit`, cần file mô hình ONNX ~0,7 MB ở `<ổ dự án>\\Tools\\tracker\\vittrack.onnx`
hoặc thư mục `TRACKER_MODEL_DIR`); thiếu file thì dùng `TrackerMIL` có sẵn trong OpenCV (kém chính xác hơn, báo rõ cho người dùng).

Dừng (và nói rõ lý do) khi: mất vật thể vài khung liền, vật thể ra khỏi khung hình, hoặc video đổi cảnh (vật thể cũ không còn ý nghĩa, người dùng khoanh lại ở cảnh mới).
"""

import os
from pathlib import Path
import subprocess

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import FFMPEG, THU_MUC_GOC
from backend.shared.tac_vu.co_so_tac_vu import _tuy_chon_dau_vao_ffmpeg


THU_MUC_MO_HINH = Path(os.environ.get("TRACKER_MODEL_DIR") or Path(THU_MUC_GOC.anchor) / "Tools" / "tracker")
TEN_MO_HINH = "vittrack.onnx"

KICH_THUOC_TOI_DA = 640         # cạnh dài của khung hình dùng để theo dõi (thu nhỏ cho nhanh; kết quả vẫn là toạ độ 0..1)
FPS_TOI_DA = 15.0               # số điểm theo dõi mỗi giây; vùng che nội suy tuyến tính giữa các điểm
TOI_DA_DIEM = 18000             # khớp `EditRegion.track` (max_length)
NGUONG_DOI_CANH = 30.0          # chênh lệch xám trung bình (thang 0..255) giữa hai khung liền nhau coi là đổi cảnh
SO_KHUNG_MAT_TOI_DA = 4         # mất vật thể liên tiếp chừng này khung thì dừng (ngắn hơn thế thì cho bộ theo dõi tìm lại)
NGUONG_VIDEO_YEU = 0.5          # điểm tin cậy của ViT thấp hơn mức này thì ghi là "kém chắc chắn" để người dùng kiểm tra
TI_LE_THAY_TOI_THIEU = 0.35     # phần hộp còn nằm trong khung hình, thấp hơn thì coi là đã ra khỏi khung


def tim_mo_hinh() -> Path | None:
    p = THU_MUC_MO_HINH / TEN_MO_HINH
    return p if p.is_file() else None


def trang_thai() -> dict:
    """Cho giao diện biết bộ theo dõi nào dùng được."""
    return {"vit": tim_mo_hinh() is not None, "thu_muc_mo_hinh": str(THU_MUC_MO_HINH), "ten_mo_hinh": TEN_MO_HINH}


def _chan(n: float) -> int:
    return max(2, int(round(n / 2)) * 2)


def kich_thuoc_khung(nguon: str, giay: float, bo_loc: str | None = None) -> tuple:
    """(rộng, cao) THẬT của khung hình sau khi ffmpeg tự xoay theo siêu dữ liệu (ffprobe báo kích thước chưa xoay nên video quay bằng điện thoại sẽ sai)."""
    import cv2
    import numpy as np

    lenh = [FFMPEG, "-v", "error", "-nostdin", *_tuy_chon_dau_vao_ffmpeg(nguon), "-ss", f"{giay:.3f}", "-i", nguon, "-frames:v", "1"]
    if bo_loc:
        lenh += ["-vf", bo_loc]
    lenh += ["-f", "image2pipe", "-vcodec", "bmp", "-"]
    try:
        ra = subprocess.run(lenh, capture_output=True, timeout=60).stdout
    except (subprocess.TimeoutExpired, OSError):
        ra = b""
    anh = cv2.imdecode(np.frombuffer(ra, np.uint8), cv2.IMREAD_COLOR) if ra else None
    if anh is None:
        raise HTTPException(422, "Không đọc được khung hình của video nguồn")
    return int(anh.shape[1]), int(anh.shape[0])


def mo_giai_ma(nguon: str, bat_dau: float, do_dai: float | None, bo_loc: str):
    """Tiến trình ffmpeg đọc video ra khung hình thô bgr24 (stdout). Người gọi đọc đúng `rộng*cao*3` byte mỗi khung và nhớ kết thúc tiến trình."""
    lenh = [FFMPEG, "-v", "error", "-nostdin", *_tuy_chon_dau_vao_ffmpeg(nguon), "-ss", f"{max(0.0, bat_dau):.3f}"]
    if do_dai:
        lenh += ["-t", f"{do_dai:.3f}"]
    lenh += ["-i", nguon, "-map", "0:v:0", "-an", "-vf", bo_loc, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    return subprocess.Popen(lenh, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def _tao_bo_theo_doi():
    """(bộ theo dõi, tên, ghi chú). ViT nếu có mô hình, không thì MIL."""
    import cv2

    mo_hinh = tim_mo_hinh()
    if mo_hinh is not None and hasattr(cv2, "TrackerVit_create"):
        try:
            tham_so = cv2.TrackerVit_Params()
            tham_so.net = str(mo_hinh)
            tham_so.tracking_score_threshold = 0.25
            return cv2.TrackerVit_create(tham_so), "vit", None
        except Exception as e:                               # file mô hình hỏng / OpenCV không đọc được
            ghi_chu = f"Không nạp được mô hình theo dõi ({str(e)[:80]}), đang dùng bộ theo dõi dự phòng (kém chính xác)."
            return cv2.TrackerMIL_create(), "mil", ghi_chu
    return cv2.TrackerMIL_create(), "mil", (
        f"Chưa có mô hình theo dõi chính xác ({TEN_MO_HINH} trong {THU_MUC_MO_HINH}), đang dùng bộ theo dõi dự phòng (kém chính xác hơn): "
        "kiểm tra kỹ kết quả.")


def dinh_dang_giay(t: float) -> str:
    t = max(0.0, float(t))
    return f"{int(t // 60)}:{t % 60:04.1f}"


def _gop_doan_yeu(diem_yeu: list, khoang: float) -> list:
    """Gộp các mốc thời gian kém tin cậy sát nhau thành đoạn [từ, đến]."""
    doan = []
    for t in diem_yeu:
        if doan and t - doan[-1][1] <= khoang:
            doan[-1][1] = t
        else:
            doan.append([t, t])
    return [[round(a, 2), round(b, 2)] for a, b in doan]


def theo_doi(nguon: str, giay_dau: float, hop: tuple, thoi_luong: float | None, giay_cuoi: float | None = None,
             tien_do=None, huy=None, dang_ky=None) -> dict:
    """Theo dõi hộp `hop` = (x, y, w, h) (0..1) khoanh ở giây `giay_dau` tới `giay_cuoi` (None = hết video).

    tien_do(phần_trăm), huy() -> bool (True thì dừng, ném RuntimeError), dang_ky(tiến_trình) để huỷ được từ bên ngoài.
    Trả {"keyframes", "tracker", "start", "end", "stopped": {"reason", "t", "text"} | None, "weak": [[từ, đến]], "warnings": [...], "fps"}."""
    import cv2
    import numpy as np

    cuoi = min(x for x in (giay_cuoi, thoi_luong) if x) if (giay_cuoi or thoi_luong) else None
    if cuoi is None:
        raise HTTPException(422, "Không biết thời lượng video nên không theo dõi được")
    do_dai = cuoi - giay_dau
    if do_dai < 0.3:
        raise HTTPException(400, "Sau vị trí đã chọn không còn đoạn video nào để theo dõi. Hãy tua về trước rồi khoanh vật thể.")

    fps = min(FPS_TOI_DA, max(2.0, TOI_DA_DIEM / do_dai))
    bo_loc = f"fps={fps:.4f},scale=w={KICH_THUOC_TOI_DA}:h={KICH_THUOC_TOI_DA}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    rong, cao = kich_thuoc_khung(nguon, giay_dau, bo_loc.split(",", 1)[1])
    kich_khung = rong * cao * 3
    x0, y0, w0, h0 = hop[0] * rong, hop[1] * cao, hop[2] * rong, hop[3] * cao
    if w0 < 10 or h0 < 10:
        raise HTTPException(400, "Khung khoanh quanh vật thể quá nhỏ để theo dõi, hãy khoanh to hơn.")

    bo_theo, ten, ghi_chu = _tao_bo_theo_doi()
    canh_bao = [ghi_chu] if ghi_chu else []
    tien_trinh = mo_giai_ma(nguon, giay_dau, do_dai, bo_loc)
    if dang_ky:
        dang_ky(tien_trinh)

    def doc():
        buf = tien_trinh.stdout.read(kich_khung)
        return np.frombuffer(buf, np.uint8).reshape(cao, rong, 3).copy() if len(buf) == kich_khung else None

    diem, yeu, dung = [], [], None
    try:
        khung = doc()
        if khung is None:
            raise HTTPException(422, "Không đọc được video nguồn để theo dõi")
        bo_theo.init(khung, (int(x0), int(y0), int(w0), int(h0)))
        muot = [x0 + w0 / 2, y0 + h0 / 2, w0, h0]                       # tâm x, tâm y, rộng, cao (pixel khung nhỏ)
        diem.append((giay_dau, list(muot)))
        truoc = cv2.resize(cv2.cvtColor(khung, cv2.COLOR_BGR2GRAY), (32, 18), interpolation=cv2.INTER_AREA).astype(np.float32)
        mat, mat_tu, i, tong = 0, None, 0, max(1, int(do_dai * fps))
        while True:
            if huy and huy():
                raise RuntimeError("Đã huỷ")
            khung = doc()
            if khung is None:
                break
            i += 1
            t = giay_dau + i / fps
            if t > cuoi + 1e-6:
                break
            if tien_do and i % 8 == 0:
                tien_do(min(99.0, i / tong * 100))
            nho = cv2.resize(cv2.cvtColor(khung, cv2.COLOR_BGR2GRAY), (32, 18), interpolation=cv2.INTER_AREA).astype(np.float32)
            if float(np.mean(np.abs(nho - truoc))) > NGUONG_DOI_CANH:
                dung = ("doi_canh", t)
                break
            truoc = nho
            ok, hop_moi = bo_theo.update(khung)
            diem_tin = float(bo_theo.getTrackingScore()) if ten == "vit" else (1.0 if ok else 0.0)
            if not ok:
                if mat == 0:
                    mat_tu = t
                mat += 1
                if mat >= SO_KHUNG_MAT_TOI_DA:
                    dung = ("mat_vat_the", mat_tu)
                    break
                continue
            mat = 0
            bx, by, bw, bh = (float(v) for v in hop_moi)
            vao_khung = max(0.0, min(bx + bw, rong) - max(bx, 0.0)) * max(0.0, min(by + bh, cao) - max(by, 0.0))
            if bw <= 0 or bh <= 0 or vao_khung / (bw * bh) < TI_LE_THAY_TOI_THIEU:
                dung = ("ra_khoi_khung", t)
                break
            moi = [bx + bw / 2, by + bh / 2, bw, bh]
            muot = [0.35 * c + 0.65 * m for c, m in zip(muot, moi)]       # làm mượt: hộp theo dõi rung vài pixel giữa các khung
            diem.append((t, list(muot)))
            if diem_tin < NGUONG_VIDEO_YEU:
                yeu.append(t)
    finally:
        if tien_trinh.poll() is None:
            tien_trinh.terminate()
        try:
            tien_trinh.wait(5)
        except subprocess.TimeoutExpired:
            tien_trinh.kill()
        if tien_trinh.stdout:
            tien_trinh.stdout.close()

    if len(diem) < 2:
        ly_do = {"doi_canh": "ngay sau đó video đổi cảnh", "mat_vat_the": "bộ theo dõi mất vật thể ngay", "ra_khoi_khung": "vật thể ra khỏi khung hình ngay"}
        raise HTTPException(422, "Không theo dõi được: " + (ly_do.get(dung[0], "không đọc thêm được khung hình nào") if dung else "không đọc thêm được khung hình nào")
                            + ". Hãy khoanh vật thể ở khung hình khác, rõ hơn.")

    def chuan(c):                                                       # pixel khung nhỏ -> 0..1, nằm gọn trong khung
        cx, cy, w, h = c
        x1, y1 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
        x2, y2 = min(float(rong), cx + w / 2), min(float(cao), cy + h / 2)
        return [round(x1 / rong, 4), round(y1 / cao, 4), round(max(0.004, x2 - x1) / rong, 4), round(max(0.004, y2 - y1) / cao, 4)]

    khoa = [[round(t, 3), *chuan(c)] for t, c in diem]
    cuoi_thuc = khoa[-1][0]
    doan_yeu = _gop_doan_yeu(yeu, 2 / fps + 0.05)
    ket_thuc = None
    if dung:
        van_ban = {"mat_vat_the": "Không còn thấy vật thể từ", "doi_canh": "Video đổi cảnh ở", "ra_khoi_khung": "Vật thể ra khỏi khung hình ở"}[dung[0]]
        ket_thuc = {"reason": dung[0], "t": round(dung[1], 2), "text": f"{van_ban} {dinh_dang_giay(dung[1])}"}
        canh_bao.append(ket_thuc["text"] + ". Phần sau đó chưa được che: khoanh lại vật thể ở khung hình đó rồi theo dõi tiếp.")
    if doan_yeu:
        canh_bao.append("Theo dõi kém chắc chắn ở: " + ", ".join(f"{dinh_dang_giay(a)} đến {dinh_dang_giay(b)}" for a, b in doan_yeu[:6]) + ". Hãy tua tới đó kiểm tra.")
    if tien_do:
        tien_do(100.0)
    return {"keyframes": khoa, "tracker": ten, "start": round(giay_dau, 3), "end": cuoi_thuc, "stopped": ket_thuc,
            "weak": doan_yeu, "warnings": canh_bao, "fps": round(fps, 2)}


def chay_tac_vu(tac_vu: dict, nguon: str, hop: tuple, giay_dau: float, giay_cuoi: float | None, thoi_luong: float | None) -> None:
    """Chạy `theo_doi` trong luồng nền cho một tác vụ của `co_so_tac_vu._cac_tac_vu` (kind "track"): tiến độ ở `percent`, kết quả ở `result`.
    Dùng chung khe xử lý với chỉnh sửa/lồng tiếng nên không giành CPU với hai việc đang xuất."""
    from backend.shared.tac_vu.co_so_tac_vu import _khe_bien_tap

    with _khe_bien_tap:
        if tac_vu.get("cancel"):
            tac_vu["status"], tac_vu["error"] = "error", "Đã huỷ"
            return
        tac_vu["status"] = "running"
        try:
            ket_qua = theo_doi(nguon, giay_dau, hop, thoi_luong, giay_cuoi,
                               tien_do=lambda p: tac_vu.__setitem__("percent", round(p, 1)),
                               huy=lambda: bool(tac_vu.get("cancel")),
                               dang_ky=lambda tt: tac_vu.__setitem__("proc", tt))
            tac_vu["result"] = ket_qua
            tac_vu.update(status="done", percent=100.0)
        except HTTPException as e:
            tac_vu["status"], tac_vu["error"] = "error", str(e.detail)[:300]
        except RuntimeError as e:
            tac_vu["status"], tac_vu["error"] = "error", str(e)[:300]
        except ImportError:
            tac_vu["status"], tac_vu["error"] = "error", "Thiếu thư viện opencv hoặc numpy, hãy chạy: pip install -r requirements-local.txt"
        except Exception as e:
            tac_vu["status"], tac_vu["error"] = "error", f"Lỗi theo dõi vật thể: {str(e)[:200]}"
        finally:
            tac_vu.pop("proc", None)
