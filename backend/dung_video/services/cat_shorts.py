"""Cắt MỘT bản Shorts (dọc 9:16, 15–60 giây) từ thành phẩm dài (28/11/2026, mục 6 của kế hoạch tăng độ phủ YouTube). Lý do: Analytics 28 ngày của 4 kênh
cho thấy 78,7% lượt xem đến từ Shorts ("Trang video ngắn"), đề xuất (trang chủ + video đề xuất) chỉ 1,7%: video dài gần như không được đẩy, Shorts thì có.

CHỌN ĐOẠN theo âm lượng: đo độ ồn (RMS, dB) từng giây của tiếng (`_lenh_do`: tiếng hạ về 8 kHz, mỗi khung 8000 mẫu = 1 giây, `astats` đặt lại mỗi khung), lấy
cửa sổ `giay` giây có độ ồn trung bình cao nhất trong khoảng [`BO_DAU`, `BO_CUOI`] của thời lượng (bỏ mở đầu và kết thúc: giới thiệu, kêu gọi đăng ký). Đoạn
đông lời thoại hay hành động thường ồn hơn đoạn chuyển cảnh, nhạc nền nhỏ. Không đo được tiếng thì lấy đoạn ở `MAC_DINH` thời lượng.

KHUNG 1080x1920: video ngang đặt giữa (rộng 1080), nền là CHÍNH video đó phóng cho kín khung rồi làm mờ, nên không cắt mất hình; video dọc / vuông thì co cho
vừa rồi đệm đen. Mã hoá libx264 crf 20 (như các công cụ khác, người dùng chốt giữ crf 20), tiếng AAC. Chỉ dựng lệnh bằng danh sách đối số, không qua shell."""

import re
import subprocess
from pathlib import Path

from backend.shared.constants.cau_hinh import FFMPEG

RONG, CAO = 1080, 1920
DAI_TOI_THIEU = 180            # thành phẩm ngắn hơn (≤ 3 phút) đăng thẳng đã là Shorts: không cắt
BO_DAU, BO_CUOI = 0.05, 0.92   # chỉ chọn đoạn nằm trong khoảng này của thời lượng
MAC_DINH = 0.30                # không đo được tiếng: bắt đầu ở 30% thời lượng
DO_TOI_DA = 4 * 3600           # chỉ đo tiếng 4 giờ đầu (video dài hơn thì đoạn chọn nằm trong 4 giờ đầu)
IM_LANG = -90.0                # dB của giây im lặng (ffmpeg in "-inf")
CAT_TOI_DA = 600               # giây chờ ffmpeg cắt một đoạn
_RMS = re.compile(r"lavfi\.astats\.Overall\.RMS_level=(\S+)")


def _lenh_do(src: Path, toi_da: float) -> list:
    return [FFMPEG, "-hide_banner", "-nostdin", "-t", f"{toi_da:.0f}", "-i", str(src), "-vn", "-map", "0:a:0?",
            "-af", "aresample=8000,asetnsamples=n=8000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
            "-f", "null", "-"]


def doc_do_on(chu: str) -> list:
    """Độ ồn (dB) từng giây từ chữ `ametadata=print` của ffmpeg; "-inf" (im lặng) = `IM_LANG`. Hàm thuần."""
    ra = []
    for m in _RMS.finditer(chu or ""):
        try:
            v = float(m.group(1))
        except ValueError:
            v = IM_LANG
        ra.append(max(IM_LANG, v) if v == v else IM_LANG)           # NaN -> im lặng
    return ra


def chon_doan(do_on: list, thoi_luong: float, giay: int) -> float:
    """Giây bắt đầu của cửa sổ `giay` giây ồn nhất (trung bình dB) trong khoảng [BO_DAU, BO_CUOI] của `thoi_luong`. Không đủ số liệu thì `MAC_DINH`. Hàm thuần."""
    tu = int(thoi_luong * BO_DAU)
    den = int(min(thoi_luong * BO_CUOI, len(do_on))) - giay          # bắt đầu muộn nhất
    mac_dinh = max(0.0, min(thoi_luong * MAC_DINH, thoi_luong - giay))
    if den <= tu or len(do_on) < giay:
        return round(mac_dinh, 1)
    tong = sum(do_on[tu:tu + giay])
    tot, tot_tu = tong, tu
    for s in range(tu + 1, den + 1):
        tong += do_on[s + giay - 1] - do_on[s - 1]
        if tong > tot:
            tot, tot_tu = tong, s
    return float(tot_tu)


def lenh_cat(src: Path, dst: Path, tu: float, giay: int, rong: int | None, cao: int | None) -> list:
    """Lệnh ffmpeg cắt [tu, tu + giay) của `src` thành video dọc 1080x1920 ở `dst`. Không biết khổ thì coi là ngang."""
    if not rong or not cao or rong > cao:
        loc = (f"[0:v]split=2[n][t];[n]scale={RONG}:{CAO}:force_original_aspect_ratio=increase,crop={RONG}:{CAO},boxblur=luma_radius=30:luma_power=2[nen];"
               f"[t]scale={RONG}:-2[tren];[nen][tren]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")
    else:
        loc = f"[0:v]scale={RONG}:{CAO}:force_original_aspect_ratio=decrease,pad={RONG}:{CAO}:(ow-iw)/2:(oh-ih)/2,setsar=1[v]"
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{tu:.3f}", "-i", str(src), "-t", f"{giay:.3f}",
            "-filter_complex", loc, "-map", "[v]", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(dst)]


# ---------------------------------------------------------------- bản rút gọn cho Facebook (28/11/2026)
# Người dùng: "trên facebook cắt ra đoạn đầu 15 phút thôi ... trong comment để Xem full ở youtube", chọn cắt ở CHỖ LẶNG gần mốc (không đứt giữa câu). Đo độ ồn
# từng giây trong `LANG_QUANH` giây quanh mốc, lấy 2 giây liền nhau lặng nhất (gần mốc hơn được ưu tiên nhẹ), cắt [0, điểm đó) bằng CHÉP LUỒNG (không mã hoá
# lại: nhanh, giữ nguyên chất lượng; điểm cuối rơi vào gói gần nhất).
LANG_QUANH = 30                # giây tìm chỗ lặng trước / sau mốc
LANG_UU_TIEN_GAN = 0.05        # dB cộng thêm cho mỗi giây cách xa mốc (cùng độ lặng thì chọn chỗ gần mốc)
DU_DAI_TOI_THIEU = 60          # thành phẩm phải dài hơn mốc ít nhất chừng này giây mới cắt (ngắn hơn thì đăng nguyên video)


def _lenh_do_doan(src: Path, tu: float, giay: float) -> list:
    return [FFMPEG, "-hide_banner", "-nostdin", "-ss", f"{tu:.3f}", "-t", f"{giay:.3f}", "-i", str(src), "-vn", "-map", "0:a:0?",
            "-af", "aresample=8000,asetnsamples=n=8000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
            "-f", "null", "-"]


def diem_lang(do_on: list, tu: float, moc: float) -> float | None:
    """Mốc cắt (giây tuyệt đối) ở giữa 2 giây liền nhau lặng nhất của `do_on` (độ ồn từng giây, bắt đầu từ giây `tu`), ưu tiên gần `moc`. None nếu không đủ số liệu.
    Hàm thuần."""
    if len(do_on) < 2:
        return None
    tot, tot_i = None, None
    for i in range(len(do_on) - 1):
        diem = tu + i + 1
        gia = (do_on[i] + do_on[i + 1]) / 2 + abs(diem - moc) * LANG_UU_TIEN_GAN
        if tot is None or gia < tot:
            tot, tot_i = gia, i
    return float(tu + tot_i + 1)


def lenh_cat_dau(src: Path, dst: Path, den: float) -> list:
    """Lệnh ffmpeg lấy [0, den) của `src` bằng chép luồng (hình đầu tiên + tiếng đầu tiên)."""
    return [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), "-t", f"{den:.3f}", "-map", "0:v:0", "-map", "0:a:0?",
            "-c", "copy", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", str(dst)]


def cat_dau(src: Path, dst: Path, phut: int, thoi_luong: float) -> dict:
    """Cắt `phut` phút đầu của `src`, kết thúc ở chỗ lặng gần mốc nhất. Trả {den, moc, cach} (cach: "cho_lang" | "dung_moc"). Thành phẩm không dài hơn mốc
    `DU_DAI_TOI_THIEU` giây thì ValueError (người gọi bỏ qua bước này). Lỗi ffmpeg thì RuntimeError."""
    if not FFMPEG:
        raise RuntimeError("Chưa cài ffmpeg nên không cắt được bản rút gọn.")
    moc = float(phut) * 60
    if thoi_luong < moc + DU_DAI_TOI_THIEU:
        raise ValueError(f"Thành phẩm chỉ dài {int(thoi_luong // 60)} phút, không dài hơn {phut} phút đủ để cắt.")
    tu = max(1.0, moc - LANG_QUANH)
    try:
        r = subprocess.run(_lenh_do_doan(src, tu, 2 * LANG_QUANH), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=CAT_TOI_DA)
        den = diem_lang(doc_do_on(r.stdout), tu, moc)
    except (OSError, subprocess.TimeoutExpired):
        den = None
    cach = "cho_lang" if den is not None else "dung_moc"
    den = den if den is not None else moc
    r = subprocess.run(lenh_cat_dau(src, dst, den), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=CAT_TOI_DA)
    if r.returncode != 0 or not dst.is_file() or dst.stat().st_size < 1000:
        raise RuntimeError("ffmpeg không cắt được bản rút gọn: " + ((r.stderr or "").strip().splitlines() or ["không rõ lỗi"])[-1][:200])
    return {"den": den, "moc": moc, "cach": cach}


def cat(src: Path, dst: Path, giay: int, thoi_luong: float, rong: int | None = None, cao: int | None = None) -> dict:
    """Cắt bản Shorts. Trả {tu, giay, cach} (cach: "am_luong" | "mac_dinh"). Lỗi ffmpeg thì RuntimeError kèm dòng lỗi."""
    if not FFMPEG:
        raise RuntimeError("Chưa cài ffmpeg nên không cắt được Shorts.")
    giay = int(max(5, min(giay, thoi_luong)))
    try:
        r = subprocess.run(_lenh_do(src, min(thoi_luong, DO_TOI_DA)), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=CAT_TOI_DA)
        do_on = doc_do_on(r.stdout)
    except (OSError, subprocess.TimeoutExpired):
        do_on = []
    tu = chon_doan(do_on, thoi_luong, giay)
    cach = "am_luong" if len(do_on) >= giay * 2 else "mac_dinh"     # đủ số liệu độ ồn để chọn (ít hơn thì `chon_doan` đã lấy vị trí mặc định)
    r = subprocess.run(lenh_cat(src, dst, tu, giay, rong, cao), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=CAT_TOI_DA)
    if r.returncode != 0 or not dst.is_file() or dst.stat().st_size < 1000:
        raise RuntimeError("ffmpeg không cắt được Shorts: " + ((r.stderr or "").strip().splitlines() or ["không rõ lỗi"])[-1][:200])
    return {"tu": tu, "giay": giay, "cach": cach}
