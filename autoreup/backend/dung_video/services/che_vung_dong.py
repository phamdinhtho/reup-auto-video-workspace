"""Che các vùng DI ĐỘNG (theo một vật thể đã theo dõi) và các vùng "tái tạo" (inpaint) bằng OpenCV, từng khung hình.

ffmpeg không tái tạo được vùng bị xoá và khó làm vùng di chuyển theo hàng nghìn điểm (dòng lệnh Windows có giới hạn độ dài), nên các vùng này đi một bước riêng TRƯỚC khi
`bien_tap._build_ffmpeg` chạy: đọc video thô qua ống, sửa vùng cần che ngay trên mảng ảnh, ghi lại bằng libx264 (crf 14 để mất chất lượng không đáng kể) ra file trung gian
cùng mốc thời gian đã cắt. Các bước còn lại (vùng che cố định bằng ffmpeg, đổi khung hình, phụ đề, logo) nhận file trung gian làm nguồn như cũ.
"""

from pathlib import Path
import subprocess

from backend.shared.tac_vu.co_so_tac_vu import _tuy_chon_dau_vao_ffmpeg
from backend.shared.constants.cau_hinh import FFMPEG, FFPROBE
from backend.dung_video.services import xoa_delogo
from backend.dung_video.services.theo_vat_the import kich_thuoc_khung, mo_giai_ma


LE_THEO_DOI = 0.06             # nới hộp theo dõi thêm 6% mỗi cạnh: hộp rung vài pixel giữa các khung, nới ra để vật thể không lọt ra ngoài vùng che
DT_PHAN_CUNG = 1 / 15 + 0.02   # vùng theo dõi còn hiệu lực thêm chừng này sau điểm cuối (một bước theo dõi) để khung hình sát mốc cuối không bị hở
INPAINT_TOI_DA = 90000         # vùng tái tạo rộng hơn (pixel) thì thu nhỏ trước khi tái tạo rồi phóng lại cho nhanh
BAN_KINH_INPAINT = 3


def doc_fps(nguon: str) -> float:
    """Tốc độ khung hình trung bình của luồng hình (không đọc được thì 30)."""
    try:
        ra = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate,r_frame_rate", "-of", "csv=p=0",
                             *_tuy_chon_dau_vao_ffmpeg(nguon), nguon], capture_output=True, text=True, timeout=60).stdout
        for gia_tri in ra.replace("\n", ",").split(","):
            if "/" in gia_tri:
                tu, mau = gia_tri.split("/", 1)
                f = float(tu) / float(mau)
                if 1.0 <= f <= 120.0:
                    return f
    except (ValueError, ZeroDivisionError, OSError, subprocess.TimeoutExpired):
        pass
    return 30.0


def _chuan_bi(vung: list) -> list:
    """Với mỗi vùng: (vùng, mảng thời gian, các cột x/y/w/h) đã đổi sang numpy một lần cho cả video."""
    import numpy as np

    ra = []
    for r in vung:
        if r.track:
            m = np.asarray(r.track, dtype=np.float64)
            ra.append((r, m[:, 0], m[:, 1], m[:, 2], m[:, 3], m[:, 4]))
        else:
            ra.append((r, None, None, None, None, None))
    return ra


def _hop_tai(muc: tuple, t: float):
    """(x, y, w, h) 0..1 của vùng tại giây `t` của video nguồn; None khi vùng không có hiệu lực lúc đó."""
    import numpy as np

    r, ts, xs, ys, ws, hs = muc
    if t < r.start - 1e-6 or (r.end is not None and t >= r.end):
        return None
    if ts is None:
        return r.x, r.y, r.w, r.h
    if t < ts[0] - 1e-6 or t > ts[-1] + DT_PHAN_CUNG:                  # hết dấu vết: không che bừa chỗ cũ
        return None
    x, y, w, h = (float(np.interp(t, ts, c)) for c in (xs, ys, ws, hs))
    le_x, le_y = w * LE_THEO_DOI, h * LE_THEO_DOI
    return x - le_x, y - le_y, w + 2 * le_x, h + 2 * le_y


def _che(khung, mode: str, hop: tuple, rong: int, cao: int) -> None:
    """Sửa tại chỗ vùng `hop` (0..1) của `khung` (mảng bgr cao x rộng x 3)."""
    import cv2
    import numpy as np

    x1, y1 = max(0, int(round(hop[0] * rong))), max(0, int(round(hop[1] * cao)))
    x2, y2 = min(rong, int(round((hop[0] + hop[2]) * rong))), min(cao, int(round((hop[1] + hop[3]) * cao)))
    w, h = x2 - x1, y2 - y1
    if w < 4 or h < 4:
        return
    if mode == "box":
        khung[y1:y2, x1:x2] = 0
    elif mode == "blur":                                                # giao diện "Xoá chữ": từ 20/11/2026 lấp từ viền như delogo, thay cho làm mờ
        xoa_delogo.lap_tu_vien(khung, x1, y1, x2, y2)
    else:                                                               # inpaint (và delogo của vùng di động): tái tạo từ nền quanh vùng
        le = max(6, min(w, h) // 4)
        a1, b1, a2, b2 = max(0, x1 - le), max(0, y1 - le), min(rong, x2 + le), min(cao, y2 + le)
        cat = np.ascontiguousarray(khung[b1:b2, a1:a2])
        mat_na = np.zeros(cat.shape[:2], np.uint8)
        mat_na[y1 - b1:y2 - b1, x1 - a1:x2 - a1] = 255
        if w * h > INPAINT_TOI_DA:
            tl = (INPAINT_TOI_DA / (w * h)) ** 0.5
            nho = (max(8, int(cat.shape[1] * tl)), max(8, int(cat.shape[0] * tl)))
            cat_nho = cv2.resize(cat, nho, interpolation=cv2.INTER_AREA)
            mat_nho = (cv2.resize(mat_na, nho, interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8) * 255
            xong = cv2.resize(cv2.inpaint(cat_nho, mat_nho, BAN_KINH_INPAINT, cv2.INPAINT_TELEA), (cat.shape[1], cat.shape[0]), interpolation=cv2.INTER_LINEAR)
        else:
            xong = cv2.inpaint(cat, mat_na, BAN_KINH_INPAINT, cv2.INPAINT_TELEA)
        khung[y1:y2, x1:x2] = xong[y1 - b1:y2 - b1, x1 - a1:x2 - a1]


def ap_dung(nguon: str, ra: Path, vung: list, bat_dau: float, do_dai: float | None, tong_giay: float | None, tieng: str | None,
            tien_do=None, huy=None, dang_ky=None, nhat_ky: Path | None = None) -> dict:
    """Ghi `ra` (mp4) = đoạn [bat_dau, bat_dau + do_dai] của `nguon` đã che các `vung` (EditRegion có `track` hoặc mode inpaint).

    tieng: None (bỏ tiếng) | "copy" | "aac" (đưa tiếng của chính nguồn sang). tong_giay: để tính phần trăm khi `do_dai` là None.
    tien_do(phần trăm 0..100), huy() -> bool, dang_ky(tiến_trình_mã_hoá) để huỷ từ ngoài. Trả {"frames", "fps", "width", "height"}."""
    import numpy as np

    rong, cao = kich_thuoc_khung(nguon, bat_dau)
    fps = doc_fps(nguon)
    kich = rong * cao * 3
    thoi_gian = do_dai or ((tong_giay - bat_dau) if tong_giay else None)
    tong_khung = max(1, int(thoi_gian * fps)) if thoi_gian else None
    cac_vung = _chuan_bi(vung)

    giai_ma = mo_giai_ma(nguon, bat_dau, do_dai, f"fps={fps:.4f}")
    lenh = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{rong}x{cao}", "-r", f"{fps:.4f}", "-i", "-"]
    if tieng:
        lenh += [*_tuy_chon_dau_vao_ffmpeg(nguon), "-ss", f"{max(0.0, bat_dau):.3f}"] + (["-t", f"{do_dai:.3f}"] if do_dai else []) + ["-i", nguon]
    lenh += ["-map", "0:v:0"] + (["-map", "1:a:0?"] if tieng else ["-an"])
    lenh += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p"]
    if tieng:
        lenh += ["-c:a", "copy"] if tieng == "copy" else ["-c:a", "aac", "-b:a", "256k"]
    lenh += ["-movflags", "+faststart", str(ra)]
    log = open(nhat_ky, "w") if nhat_ky else subprocess.DEVNULL
    ma_hoa = subprocess.Popen(lenh, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
    if dang_ky:
        dang_ky(ma_hoa)
    dem = 0
    try:
        buf = bytearray(kich)
        mv = memoryview(buf)
        khung = np.frombuffer(buf, np.uint8).reshape(cao, rong, 3)       # nhìn thẳng vào bộ đệm: sửa mảng là sửa luôn dữ liệu sắp ghi
        while True:
            if huy and huy():
                raise RuntimeError("Đã huỷ")
            n = 0
            while n < kich:
                k = giai_ma.stdout.readinto(mv[n:])
                if not k:
                    break
                n += k
            if n < kich:
                break
            t = bat_dau + dem / fps
            for muc in cac_vung:
                hop = _hop_tai(muc, t)
                if hop is not None:
                    _che(khung, "inpaint" if muc[0].mode == "delogo" else muc[0].mode, hop, rong, cao)
            try:
                ma_hoa.stdin.write(buf)
            except (BrokenPipeError, OSError):
                if huy and huy():
                    raise RuntimeError("Đã huỷ")
                raise RuntimeError("ffmpeg dừng giữa chừng khi ghi video trung gian")
            dem += 1
            if tien_do and tong_khung and dem % 10 == 0:
                tien_do(min(99.0, dem / tong_khung * 100))
        try:
            ma_hoa.stdin.close()
        except OSError:
            pass
        ma_hoa.wait(timeout=300)
        if huy and huy():
            raise RuntimeError("Đã huỷ")
        if dem == 0 or ma_hoa.returncode != 0 or not ra.exists():
            raise RuntimeError("Không dựng được video đã che vùng di động" + (" (không đọc được khung hình nào)" if dem == 0 else ""))
    finally:
        try:
            if ma_hoa.stdin and not ma_hoa.stdin.closed:
                ma_hoa.stdin.close()                                    # huỷ / lỗi giữa chừng: đóng ống ghi để không rò tay cầm file
        except OSError:
            pass
        for p in (giai_ma, ma_hoa):
            if p.poll() is None:
                p.terminate()
        for p in (giai_ma, ma_hoa):
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        if giai_ma.stdout:
            giai_ma.stdout.close()
        if log is not subprocess.DEVNULL:
            log.close()
    if tien_do:
        tien_do(100.0)
    return {"frames": dem, "fps": fps, "width": rong, "height": cao}
