"""Tự chia video DÀI trong Kho thành nhiều phần để xử lý nhẹ hơn (dịch, lồng tiếng, dựng sub từng phần) rồi gửi từng phần sang Studio đăng.

Người dùng (11/11/2026): "video dài hơn 1 giờ 50 phút thì chia thành 2 phần; dài hơn nữa (5 giờ, 10 giờ) thì chia ra mỗi phần khoảng 1 giờ 20 phút".

- `so_phan`: dài hơn ngưỡng thì số phần = làm tròn(thời lượng / độ dài mong muốn mỗi phần), tối thiểu 2. Các phần CHIA ĐỀU (5 giờ 10 phút / 80 phút = 4 phần mỗi phần 77,5 phút).
- Cắt bằng CHÉP LUỒNG (`-c copy`, không mã hoá lại: video nhiều giờ mã hoá lại rất nặng, trái mục đích), mỗi điểm cắt được dời tới một KHUNG HÌNH KHOÁ nằm trong KHOẢNG LẶNG gần điểm chia đều
  (trong `BIEN_IM_LANG` giây; `chon_diem_cat`) để không cắt ngang câu thoại và phần nào cũng bắt đầu sạch hình, không lệch hình tiếng. Video lưu hình và tiếng riêng (YouTube, Bilibili) được ghép luôn thành một file mỗi phần.
- Mỗi phần là MỘT MỤC VIDEO GỐC MỚI trong Kho (cùng nền tảng, kênh, quy trình đã gán và thông số xử lý riêng với video gốc): `part_of = {source_id, so_phan, tong, tu, den}`,
  tên "<tên> (k/n)". Video gốc giữ `split_into = [mã các phần]` và không còn là nguồn xử lý của quy trình (các phần mới là nguồn); MẶC ĐỊNH gỡ file video gốc nhưng giữ hồ sơ link (`giu_goc=False`, người dùng chốt
  11/11/2026) để không tốn gấp đôi dung lượng mà quét kênh vẫn không tải lại; chỉ gỡ SAU KHI mọi phần đã cắt xong và độ dài thật của từng phần khớp với dự kiến.
- Tên thành phẩm của phần có nhãn "Phần k/n" (`quy_trinh._nhan_phan`) để người xem biết đây là phần mấy.
"""

import math
from pathlib import Path
import subprocess

from fastapi import HTTPException

from backend.shared.tac_vu.co_so_tac_vu import _do_file
from backend.shared.constants.cau_hinh import FFMPEG, FFPROBE
from backend.database.luu_tru import tao_ma_moi
from backend.kho_video.services import kho as lib

NGUONG_MAC_DINH = 110           # phút: dài hơn mức này thì chia
PHAN_MAC_DINH = 80              # phút: độ dài mong muốn mỗi phần
SO_PHAN_TOI_DA = 30
PHAN_NGAN_NHAT = 120.0          # giây: phần ngắn hơn mức này thì không chia
BIEN_KHUNG_KHOA = 20.0          # giây: tìm khung hình khoá gần điểm cắt trong khoảng ± chừng này
BIEN_IM_LANG = 180.0            # giây: tìm chỗ im lặng trong ± chừng này quanh điểm chia đều (các phần lệch tối đa chừng này so với chia đều)
CAC_NGUONG_IM_DB = (-32, -28, -24, -20)   # dB, thử từ NGHIÊM đến NỚI: video có lời kể kèm nhạc nền gần như không bao giờ im hẳn (đã đo trên video Bilibili thật: âm lượng trung vị -20 dB,
                                          # 5% khung nhỏ nhất cũng chỉ -28 dB, ở -32 dB không có khoảng lặng nào; ở -20 dB có ~1 chỗ ngắt câu mỗi 25 giây), nên dừng ở mức nghiêm nhất tìm được chỗ cắt
IM_LANG_TOI_THIEU = 0.3         # giây: khoảng lặng ngắn hơn mức này không tính là chỗ ngắt câu (hơi thở, ngừng giữa hai câu thường 0,3 đến 0,5 giây)
PHAT_NGUONG_NOI = 8.0           # giây: mỗi bậc ngưỡng im lặng nới thêm bị trừ điểm chừng này (ưu tiên chỗ lặng sâu hơn khi chỗ lặng nông chỉ nhỉnh hơn một chút về khoảng cách)
UU_TIEN_IM_LANG_DAI = 10.0      # mỗi giây của khoảng lặng (tối đa 3 giây) bù cho chừng này giây lệch khỏi điểm chia đều: lặng dài (đổi cảnh, hết đoạn) thắng lặng ngắn xa hơn một chút


def so_phan(thoi_luong: float, nguong_phut: float, phan_phut: float) -> int:
    """Số phần của video dài `thoi_luong` giây: 1 = không chia. Dài hơn `nguong_phut` thì chia đều thành `làm tròn(thời lượng / phan_phut)` phần, ít nhất 2."""
    if not nguong_phut or not thoi_luong or thoi_luong <= float(nguong_phut) * 60:
        return 1
    muc_tieu = max(float(phan_phut or PHAN_MAC_DINH), 1.0) * 60
    n = max(2, min(SO_PHAN_TOI_DA, int(math.floor(thoi_luong / muc_tieu + 0.5))))
    while n > 2 and thoi_luong / n < PHAN_NGAN_NHAT:
        n -= 1
    return n


def khung_khoa_trong(video: Path, tu: float, den: float) -> list:
    """Thời điểm mọi khung hình KHOÁ của luồng hình trong [tu, den] giây (đọc gói tin bằng ffprobe `-read_intervals`, không giải mã nên nhanh dù file hàng chục GB)."""
    if not FFPROBE:
        return []
    try:
        ra = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0",
                             "-read_intervals", f"{max(tu, 0):.3f}%+{max(den - tu, 1):.3f}", str(video)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180).stdout
    except (subprocess.TimeoutExpired, OSError):
        return []
    khoa = []
    for dong in ra.splitlines():
        phan = dong.strip().split(",")
        if len(phan) >= 2 and "K" in phan[1]:
            try:
                t = float(phan[0])
            except ValueError:
                continue
            # `-read_intervals` nhảy về khung khoá ĐỨNG TRƯỚC điểm bắt đầu (điểm bắt đầu quá cuối file thì về khung khoá cuối cùng), nên ffprobe có thể trả
            # khung khoá NGOÀI khoảng: đã gặp 27/11/2026 điểm cắt nhảy từ ~4947 về 3300 (cuối file) vì vậy. Chỉ nhận khung khoá trong [tu, den].
            if tu - 0.05 <= t <= den + 0.05:
                khoa.append(t)
    return sorted(khoa)


def khung_khoa_gan(video: Path, giay: float, bien: float = BIEN_KHUNG_KHOA) -> float:
    """Thời điểm khung hình KHOÁ gần `giay` nhất (trong ± `bien` giây). Không có khung khoá nào trong khoảng thì trả nguyên `giay`."""
    khoa = khung_khoa_trong(video, giay - bien, giay + bien)
    return min(khoa, key=lambda t: abs(t - giay)) if khoa else giay


def khoang_im_lang(nguon: Path, tu: float, den: float, nguong_db: float = CAC_NGUONG_IM_DB[0]) -> list:
    """[(bắt đầu, kết thúc)] các khoảng LẶNG (giây của file) trong [tu, den] ở ngưỡng `nguong_db`, bằng bộ lọc `silencedetect` của ffmpeg chỉ giải mã tiếng của đoạn đó (nhanh,
    khoảng 800 lần thời gian thực).
    Không có luồng tiếng hoặc ffmpeg lỗi thì trả rỗng. Khoảng lặng chưa kết thúc ở cuối đoạn được tính tới hết đoạn."""
    try:
        ra = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-ss", f"{max(tu, 0):.3f}", "-t", f"{max(den - tu, 1):.3f}", "-i", str(nguon), "-vn", "-map", "0:a:0?",
                             "-af", f"silencedetect=noise={nguong_db}dB:d={IM_LANG_TOI_THIEU}", "-f", "null", "-"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600).stderr
    except (subprocess.TimeoutExpired, OSError):
        return []
    goc = max(tu, 0)
    khoang, bat_dau = [], None
    for dong in ra.splitlines():
        if "silence_start:" in dong:
            try:
                bat_dau = float(dong.split("silence_start:")[1].strip().split()[0]) + goc
            except (ValueError, IndexError):
                bat_dau = None
        elif "silence_end:" in dong and bat_dau is not None:
            try:
                khoang.append((bat_dau, float(dong.split("silence_end:")[1].strip().split()[0]) + goc))
            except (ValueError, IndexError):
                pass
            bat_dau = None
    if bat_dau is not None:
        khoang.append((bat_dau, den))
    return khoang


def chon_diem_cat_chi_tiet(video: Path, audio, muc_tieu: float, bien: float = BIEN_IM_LANG, can_khung_khoa: bool = True) -> tuple:
    """(điểm cắt, cách chọn, ngưỡng dB đã dùng hoặc None) quanh `muc_tieu`, tốt nhất là ở GIỮA một khoảng lặng (không cắt ngang câu thoại).
    `can_khung_khoa` False (đầu ra mp4/m4v/mov: cắt đúng tại chỗ lặng được, hình tiếng vẫn khớp, đã đo): thử mọi ngưỡng im lặng (`CAC_NGUONG_IM_DB`, từ nghiêm đến nới) rồi chọn khoảng lặng có điểm
    thấp nhất = cách mục tiêu (giây) - `UU_TIEN_IM_LANG_DAI` x min(độ dài, 3 giây) + `PHAT_NGUONG_NOI` x bậc ngưỡng; cắt ở giữa khoảng lặng đó (cách chọn "im_lang"). Không có khoảng lặng nào: khung khoá
    gần mục tiêu ("khung_khoa") hoặc đúng điểm chia đều ("chia_deu").
    `can_khung_khoa` True (đầu ra mkv, không có danh sách chỉnh sửa nên điểm cắt phải là khung hình khoá): chỉ nhận khung khoá nằm TRONG khoảng lặng, thử ngưỡng từ nghiêm đến nới và dừng ở ngưỡng đầu tiên có,
    cách chọn "im_lang"; không có thì "gan_im_lang" (khung khoá sát giữa khoảng lặng gần nhất trong 1,5 giây), "khung_khoa" hoặc "chia_deu"."""
    tu, den = max(muc_tieu - bien, 0.0), muc_tieu + bien
    nguon_tieng = audio if audio is not None else video
    if not can_khung_khoa:
        tot = None
        for bac, db in enumerate(CAC_NGUONG_IM_DB):
            for s0, e0 in khoang_im_lang(nguon_tieng, tu, den, db):
                diem = abs((s0 + e0) / 2 - muc_tieu) - UU_TIEN_IM_LANG_DAI * min(e0 - s0, 3.0) + PHAT_NGUONG_NOI * bac
                if tot is None or diem < tot[0]:
                    tot = (diem, (s0 + e0) / 2, db)
        if tot is not None:
            return tot[1], "im_lang", tot[2]
    khoa = khung_khoa_trong(video, tu, den)
    lang = []
    if khoa:
        for db in CAC_NGUONG_IM_DB:
            lang = khoang_im_lang(nguon_tieng, tu, den, db)
            ung_vien = []
            for k in khoa:
                for s0, e0 in lang:
                    if s0 - 0.05 <= k <= e0 + 0.05:
                        ung_vien.append((abs(k - muc_tieu) - UU_TIEN_IM_LANG_DAI * min(e0 - s0, 3.0), k))
                        break
            if ung_vien:
                return min(ung_vien)[1], "im_lang", db
        if lang:                                                    # `lang` là của ngưỡng nới nhất
            s0, e0 = min(lang, key=lambda x: abs((x[0] + x[1]) / 2 - muc_tieu))
            k = min(khoa, key=lambda t: abs(t - (s0 + e0) / 2))
            if abs(k - (s0 + e0) / 2) <= 1.5:
                return k, "gan_im_lang", CAC_NGUONG_IM_DB[-1]
        return min(khoa, key=lambda t: abs(t - muc_tieu)), "khung_khoa", None
    return muc_tieu, "chia_deu", None


def chon_diem_cat(video: Path, audio, muc_tieu: float, bien: float = BIEN_IM_LANG, can_khung_khoa: bool = True) -> tuple:
    """(điểm cắt, cách chọn): như `chon_diem_cat_chi_tiet` nhưng không trả ngưỡng dB."""
    k, cach, _ = chon_diem_cat_chi_tiet(video, audio, muc_tieu, bien, can_khung_khoa)
    return k, cach


def diem_cat(video: Path, thoi_luong: float, n: int, audio=None, can_khung_khoa: bool = True) -> list:
    """Chỉ các điểm cắt của `diem_cat_chi_tiet`."""
    return diem_cat_chi_tiet(video, thoi_luong, n, audio, can_khung_khoa)[0]


def diem_cat_chi_tiet(video: Path, thoi_luong: float, n: int, audio=None, can_khung_khoa: bool = True) -> tuple:
    """([0, c1, ..., c(n-1), thoi_luong], [cách chọn của c1..c(n-1)]): điểm chia đều rồi dời tới chỗ cắt tốt nhất gần đó (`chon_diem_cat`). `audio` là file tiếng riêng nếu có.
    Điểm nào làm phần nào ngắn dưới `PHAN_NGAN_NHAT` thì giữ điểm chia đều (cách chọn "chia_deu")."""
    chon = [chon_diem_cat(video, audio, thoi_luong * k / n, can_khung_khoa=can_khung_khoa) for k in range(1, n)]
    cat = [0.0] + [c[0] for c in chon] + [float(thoi_luong)]
    cach = [c[1] for c in chon]
    for k in range(1, n):
        if cat[k] - cat[k - 1] < PHAN_NGAN_NHAT or cat[k + 1] - cat[k] < PHAN_NGAN_NHAT:
            cat[k] = thoi_luong * k / n
            cach[k - 1] = "chia_deu"
    return [round(t, 3) for t in cat], cach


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
    lenh += ["-t", f"{t1 - t0:.3f}", "-map", "0:v:0", "-map", "1:a:0" if audio is not None else "0:a:0?", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1"]
    if dst.suffix.lower() in (".mp4", ".m4v", ".mov"):
        # Cắt ở điểm KHÔNG phải khung khoá: ffmpeg bắt đầu từ khung khoá trước đó và mp4 giấu đoạn đệm bằng danh sách chỉnh sửa, nên hình và tiếng cùng bắt đầu đúng tại t0 (đã đo bằng
        # so khung hình: sai khác 0). KHÔNG dùng `-avoid_negative_ts make_zero` ở đây: nó dịch tiếng muộn 0,7 giây so với hình.
        lenh += ["-movflags", "+faststart"]
    else:
        lenh += ["-avoid_negative_ts", "make_zero"]                 # mkv không có danh sách chỉnh sửa: điểm cắt phải là khung khoá (xem `chon_diem_cat_chi_tiet(can_khung_khoa=True)`)
    _chay(lenh + [str(dst)], huy)


def loi_file_cut(ghi: float, thuc: float) -> str:
    return (f"File video trong Kho bị cụt: chỉ dài {round(thuc / 60)} phút trong khi video dài {round(ghi / 60)} phút "
            "(nền tảng chỉ phát một đoạn của video). Cần tải lại video này.")


def thoi_luong_that(item_id: str, muc: dict, video) -> float:
    """Thời lượng THẬT của file video gốc để tính số phần và điểm cắt (đo bằng ffprobe; không đo được thì dùng số đã ghi).
    File NGẮN hơn hẳn số ghi là file CỤT (`kho.file_bi_cut`): ném 409, KHÔNG hạ số ghi cho khớp file. Đã gặp 27/11/2026: Bilibili phát bản mp4 chỉ có
    55 phút đầu của video 2 giờ 45, bước chia đặt điểm cắt quá cuối file ("Phần 2 dài 0 giây"); bản sửa đầu tiên hạ số ghi theo file và thế là che mất
    file cụt. Số ghi nhỏ hơn hẳn file (nền tảng không báo / báo sai) thì sửa chỉ mục theo file."""
    ghi = float(muc.get("duration") or 0)
    thuc = lib.probe_duration(Path(video)) if video and Path(video).is_file() else None
    if lib.file_bi_cut(ghi, thuc):
        raise HTTPException(409, loi_file_cut(ghi, thuc))
    if lib.lech_thoi_luong(ghi, thuc):
        lib.set_duration(item_id, thuc)
        return float(thuc)
    return ghi or float(thuc or 0)


def ke_hoach(item_id: str, nguong_phut: float = NGUONG_MAC_DINH, phan_phut: float = PHAN_MAC_DINH) -> dict:
    """Xem trước (không cắt gì): {phan, moi_phan_phut, thoi_luong, da_chia}. `phan` = 1 nghĩa là không cần chia."""
    muc = lib.get_item(item_id)
    if not muc:
        raise HTTPException(404, "Không tìm thấy video trong Kho.")
    try:
        video = lib.source_path(item_id)[0] if not (muc.get("split_into") or muc.get("archived") or muc.get("product")) else None
    except HTTPException:
        video = None
    try:
        dai = thoi_luong_that(item_id, muc, video)
    except HTTPException as e:                                  # file cụt: xem trước vẫn trả lời được, kèm lý do
        return {"phan": 1, "moi_phan_phut": 0, "thoi_luong": float(muc.get("duration") or 0), "da_chia": False, "la_phan": bool(muc.get("part_of")),
                "file_cut": str(e.detail)}
    n = so_phan(dai, nguong_phut, phan_phut)
    return {"phan": n, "moi_phan_phut": round(dai / n / 60, 1) if n else 0, "thoi_luong": dai, "da_chia": bool(muc.get("split_into")), "la_phan": bool(muc.get("part_of"))}


def cac_phan(item_id: str) -> list:
    """Các mục phần (dạng công khai) của một video gốc đã chia, theo số phần; rỗng nếu chưa chia."""
    muc = lib.get_item(item_id) or {}
    theo_ma = {i["id"]: i for i in lib.list_items()}
    return [lib.public_item(theo_ma[m]) for m in (muc.get("split_into") or []) if m in theo_ma]


def chia_muc(item_id: str, nguong_phut: float = NGUONG_MAC_DINH, phan_phut: float = PHAN_MAC_DINH, giu_goc: bool = False, huy=None) -> list:
    """Chia video gốc `item_id` thành các phần nếu dài hơn `nguong_phut`. Trả danh sách mục phần (công khai); [] nếu không cần chia.
    Đã chia rồi thì trả lại các phần đã có (chạy lại không cắt lần nữa). Lỗi giữa chừng thì xoá các phần đã cắt dở và để video gốc nguyên vẹn.
    `giu_goc` False (mặc định): sau khi chia xong và kiểm tra, gỡ file video gốc (giữ hồ sơ link như "Dọn dẹp", nên quét kênh sau không tải lại) để không tốn gấp đôi dung lượng.
    Mỗi phần vừa cắt được đo lại bằng ffprobe: dài lệch dự kiến quá `max(10 giây, 3%)` (cắt cụt, file hỏng) thì huỷ cả việc chia và video gốc còn nguyên, vì sau đó file gốc có thể bị gỡ."""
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
    dai = thoi_luong_that(item_id, muc, video)
    n = so_phan(dai, nguong_phut, phan_phut)
    if n < 2:
        return []
    duoi_ra = "mp4" if str(duoi).lower() in ("mp4", "m4v", "mov") else "mkv"          # chép luồng vào mp4 không phải codec nào cũng nhận: mkv nhận hầu hết
    cat, cach_cat = diem_cat_chi_tiet(Path(video), dai, n, audio, can_khung_khoa=duoi_ra != "mp4")           # mp4 cắt được đúng chỗ lặng; mkv thì phải ở khung hình khoá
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
            du_kien = cat[k] - cat[k - 1]
            thuc = float((_do_file(str(dich)) or {}).get("duration") or 0)
            if abs(thuc - du_kien) > max(10.0, 0.03 * du_kien):
                raise RuntimeError(f"Phần {k} dài {thuc:.0f} giây thay vì khoảng {du_kien:.0f} giây (cắt bị cụt).")
            lib.add_part(muc, ma, k, n, dich, rel, cat[k - 1], cat[k], cach_cat[k - 2] if k >= 2 else None)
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
    lib.bao_muc_moi(da_tao[0][0])                                 # các phần vào series (danh sách phát) của phim ngay, nếu phim đã có tên
    return cac_phan(item_id)
