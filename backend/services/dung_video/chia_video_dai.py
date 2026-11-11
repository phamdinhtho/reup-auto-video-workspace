"""Tự chia video DÀI trong Kho thành nhiều phần để xử lý nhẹ hơn (dịch, lồng tiếng, dựng sub từng phần) rồi gửi từng phần sang Studio đăng.

Người dùng (11/11/2026): "video dài hơn 1 giờ 50 phút thì chia thành 2 phần; dài hơn nữa (5 giờ, 10 giờ) thì chia ra mỗi phần khoảng 1 giờ 20 phút".

- `so_phan`: dài hơn ngưỡng thì số phần = làm tròn(thời lượng / độ dài mong muốn mỗi phần), tối thiểu 2. Các phần CHIA ĐỀU (5 giờ 10 phút / 80 phút = 4 phần mỗi phần 77,5 phút).
- Cắt bằng CHÉP LUỒNG (`-c copy`, không mã hoá lại: video nhiều giờ mã hoá lại rất nặng, trái mục đích), mỗi điểm cắt được dời tới khung hình khoá gần nhất
  (trong `BIEN_KHUNG_KHOA` giây) để phần nào cũng bắt đầu sạch hình, không lệch hình tiếng. Video lưu hình và tiếng riêng (YouTube, Bilibili) được ghép luôn thành một file mỗi phần.
- Mỗi phần là MỘT MỤC VIDEO GỐC MỚI trong Kho (cùng nền tảng, kênh, quy trình đã gán và thông số xử lý riêng với video gốc): `part_of = {source_id, so_phan, tong, tu, den}`,
  tên "<tên> (k/n)". Video gốc giữ `split_into = [mã các phần]` và không còn là nguồn xử lý của quy trình (các phần mới là nguồn); xoá file gốc tuỳ chọn (`giu_goc`).
- Tên thành phẩm của phần có nhãn "Phần k/n" (`quy_trinh._nhan_phan`) để người xem biết đây là phần mấy.
"""

import math
from pathlib import Path
import subprocess

from fastapi import HTTPException

from backend.services.he_thong.co_so_tac_vu import FFMPEG, FFPROBE, _do_file
from backend.services.he_thong.luu_tru import tao_ma_moi
from backend.services.kho_video import kho as lib

NGUONG_MAC_DINH = 110           # phút: dài hơn mức này thì chia
PHAN_MAC_DINH = 80              # phút: độ dài mong muốn mỗi phần
SO_PHAN_TOI_DA = 30
PHAN_NGAN_NHAT = 120.0          # giây: phần ngắn hơn mức này thì không chia
BIEN_KHUNG_KHOA = 20.0          # giây: tìm khung hình khoá gần điểm cắt trong khoảng ± chừng này


def so_phan(thoi_luong: float, nguong_phut: float, phan_phut: float) -> int:
    """Số phần của video dài `thoi_luong` giây: 1 = không chia. Dài hơn `nguong_phut` thì chia đều thành `làm tròn(thời lượng / phan_phut)` phần, ít nhất 2."""
    if not nguong_phut or not thoi_luong or thoi_luong <= float(nguong_phut) * 60:
        return 1
    muc_tieu = max(float(phan_phut or PHAN_MAC_DINH), 1.0) * 60
    n = max(2, min(SO_PHAN_TOI_DA, int(math.floor(thoi_luong / muc_tieu + 0.5))))
    while n > 2 and thoi_luong / n < PHAN_NGAN_NHAT:
        n -= 1
    return n


def khung_khoa_gan(video: Path, giay: float, bien: float = BIEN_KHUNG_KHOA) -> float:
    """Thời điểm khung hình KHOÁ gần `giay` nhất của luồng hình (đọc gói tin trong khoảng ± `bien` giây, không giải mã nên nhanh dù file hàng chục GB).
    Không đọc được hoặc không có khung khoá nào trong khoảng thì trả nguyên `giay`."""
    if not FFPROBE:
        return giay
    try:
        ra = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0",
                             "-read_intervals", f"{max(giay - bien, 0):.3f}%+{2 * bien:.3f}", str(video)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180).stdout
    except (subprocess.TimeoutExpired, OSError):
        return giay
    khoa = []
    for dong in ra.splitlines():
        phan = dong.strip().split(",")
        if len(phan) >= 2 and "K" in phan[1]:
            try:
                khoa.append(float(phan[0]))
            except ValueError:
                pass
    return min(khoa, key=lambda t: abs(t - giay)) if khoa else giay


def diem_cat(video: Path, thoi_luong: float, n: int) -> list:
    """[0, c1, ..., c(n-1), thoi_luong]: điểm chia đều rồi dời tới khung hình khoá gần nhất. Điểm nào làm phần nào ngắn dưới `PHAN_NGAN_NHAT` thì giữ điểm chia đều."""
    cat = [0.0] + [khung_khoa_gan(video, thoi_luong * k / n) for k in range(1, n)] + [float(thoi_luong)]
    for k in range(1, n):
        if cat[k] - cat[k - 1] < PHAN_NGAN_NHAT or cat[k + 1] - cat[k] < PHAN_NGAN_NHAT:
            cat[k] = thoi_luong * k / n
    return [round(t, 3) for t in cat]


def _chay(lenh: list, huy=None) -> None:
    """Chạy ffmpeg, kiểm tra huỷ mỗi giây; lỗi thì ném RuntimeError kèm đuôi thông báo lỗi."""
    p = subprocess.Popen(lenh, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    while True:
        try:
            _, loi = p.communicate(timeout=1)
            break
        except subprocess.TimeoutExpired:
            if huy and huy():
                p.terminate()
                p.communicate()
                raise RuntimeError("Đã huỷ")
    if p.returncode != 0:
        raise RuntimeError("ffmpeg lỗi khi cắt: " + (loi or "")[-200:])


def _cat_phan(video: Path, audio, t0: float, t1: float, dst: Path, huy=None) -> None:
    """Cắt [t0, t1] bằng chép luồng; hình và tiếng riêng thì ghép vào cùng một file."""
    lenh = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{t0:.3f}", "-i", str(video)]
    if audio is not None:
        lenh += ["-ss", f"{t0:.3f}", "-i", str(audio)]
    lenh += ["-t", f"{t1 - t0:.3f}", "-map", "0:v:0", "-map", "1:a:0" if audio is not None else "0:a:0?",
             "-c", "copy", "-avoid_negative_ts", "make_zero", "-map_metadata", "-1", "-map_chapters", "-1"]
    if dst.suffix.lower() in (".mp4", ".m4v", ".mov"):
        lenh += ["-movflags", "+faststart"]
    _chay(lenh + [str(dst)], huy)


def ke_hoach(item_id: str, nguong_phut: float = NGUONG_MAC_DINH, phan_phut: float = PHAN_MAC_DINH) -> dict:
    """Xem trước (không cắt gì): {phan, moi_phan_phut, thoi_luong, da_chia}. `phan` = 1 nghĩa là không cần chia."""
    muc = lib.get_item(item_id)
    if not muc:
        raise HTTPException(404, "Không tìm thấy video trong Kho.")
    dai = float(muc.get("duration") or 0)
    n = so_phan(dai, nguong_phut, phan_phut)
    return {"phan": n, "moi_phan_phut": round(dai / n / 60, 1) if n else 0, "thoi_luong": dai, "da_chia": bool(muc.get("split_into")), "la_phan": bool(muc.get("part_of"))}


def cac_phan(item_id: str) -> list:
    """Các mục phần (dạng công khai) của một video gốc đã chia, theo số phần; rỗng nếu chưa chia."""
    muc = lib.get_item(item_id) or {}
    theo_ma = {i["id"]: i for i in lib.list_items()}
    return [lib.public_item(theo_ma[m]) for m in (muc.get("split_into") or []) if m in theo_ma]


def chia_muc(item_id: str, nguong_phut: float = NGUONG_MAC_DINH, phan_phut: float = PHAN_MAC_DINH, giu_goc: bool = True, huy=None) -> list:
    """Chia video gốc `item_id` thành các phần nếu dài hơn `nguong_phut`. Trả danh sách mục phần (công khai); [] nếu không cần chia.
    Đã chia rồi thì trả lại các phần đã có (chạy lại không cắt lần nữa). Lỗi giữa chừng thì xoá các phần đã cắt dở và để video gốc nguyên vẹn.
    `giu_goc` False: sau khi chia xong, gỡ file video gốc (giữ hồ sơ link như "Dọn dẹp") để không tốn gấp đôi dung lượng."""
    lib.require_library()
    if not FFMPEG:
        raise HTTPException(503, "Chưa cài ffmpeg.")
    muc = lib.get_item(item_id)
    if not muc:
        raise HTTPException(404, "Không tìm thấy video trong Kho.")
    if muc.get("split_into"):
        return cac_phan(item_id)
    if muc.get("product") or muc.get("part_of") or muc.get("archived"):
        raise HTTPException(400, "Chỉ chia được video gốc còn file (không phải thành phẩm, không phải một phần đã chia).")
    video, duoi = lib.source_path(item_id)
    audio = lib.source_path(item_id, "audio")[0] if muc.get("audio_rel") else None
    if not Path(video).is_file():
        raise HTTPException(404, "Không còn file video trong Kho.")
    dai = float(muc.get("duration") or 0) or float((_do_file(str(video)) or {}).get("duration") or 0)
    n = so_phan(dai, nguong_phut, phan_phut)
    if n < 2:
        return []
    cat = diem_cat(Path(video), dai, n)
    duoi_ra = "mp4" if str(duoi).lower() in ("mp4", "m4v", "mov") else "mkv"          # chép luồng vào mp4 không phải codec nào cũng nhận: mkv nhận hầu hết
    da_tao: list = []
    try:
        for k in range(1, n + 1):
            ten = f"{muc.get('title') or 'video'} ({k}/{n})"
            ma = tao_ma_moi()
            rel = lib._rel_for(muc.get("platform") or "Khác", muc.get("channel") or "Không rõ kênh", ten, duoi_ra, ma)
            dich = lib.LIBRARY_DIR / rel
            dich.parent.mkdir(parents=True, exist_ok=True)
            da_tao.append((ma, dich))
            _cat_phan(Path(video), audio, cat[k - 1], cat[k], dich, huy)
            if not dich.is_file() or dich.stat().st_size < 1024:
                raise RuntimeError(f"Phần {k} cắt ra rỗng.")
            lib.add_part(muc, ma, k, n, dich, rel, cat[k - 1], cat[k])
    except Exception as e:
        for ma, dich in da_tao:                                   # gỡ phần đã tạo dở: mục trong chỉ mục (nếu đã ghi) và file
            lib.delete_item(ma)
            dich.unlink(missing_ok=True)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(500, f"Không chia được video: {str(e)[:200]}")
    lib.mark_split(item_id, [ma for ma, _ in da_tao])
    if not giu_goc:
        lib.archive_item(item_id, "Đã chia phần")
    return cac_phan(item_id)
