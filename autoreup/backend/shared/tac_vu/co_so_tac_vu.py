"""Hạ tầng dùng chung cho các tác vụ nền chạy ffmpeg (chỉnh sửa, nhận dạng giọng nói, lồng tiếng)."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from typing import Callable, Protocol

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import CHUOI_DAI_DIEN_BILIBILI, CO_BIEN_TAP, FFMPEG, FFPROBE, THU_MUC_BIEN_TAP
from backend.database.luu_tru import tao_ma_moi
from backend.shared.tac_vu import thung_rac


# ---------------------------------------------------------------------------
# Đăng ký từ domain. `shared` không import domain: thứ chỉ domain biết (mục Kho, mã tải, tác vụ nào còn là kết quả hiện tại của một
# mục Kho) được domain ĐĂNG KÝ vào đây khi module của nó được nạp, hạ tầng này gọi lại qua các hàm bên dưới. Chưa ai đăng ký thì
# loại nguồn đó báo lỗi rõ ràng / không có gì để giữ.
# ---------------------------------------------------------------------------
class NguonXuLy(Protocol):
    """Nguồn của một tác vụ xử lý (mô hình `EditSource` của dung_video thoả giao thức này): `kind` là token | upload | library,
    `ref` là mã/URL đã đăng ký, mã tải lên hoặc mã mục Kho, `track` là video | audio (chỉ có nghĩa với library)."""
    kind: str
    ref: str
    track: str


_cac_bo_giai_nguon: dict[str, Callable] = {}
_cac_ham_giu_tac_vu: list[Callable] = []
_ham_header_cho_url: Callable | None = None


def dang_ky_bo_giai_nguon(loai: str, ham: Callable) -> None:
    """Đăng ký hàm giải một loại nguồn (`token`, `library`): nhận `NguonXuLy`, trả (đường dẫn hoặc URL, đuôi file, None), lỗi thì HTTPException."""
    _cac_bo_giai_nguon[loai] = ham


_cac_ham_tac_vu_da_xong: list = []


def dang_ky_nguon_tac_vu_da_xong(ham: Callable) -> None:
    """Đăng ký hàm trả tập mã tác vụ lồng tiếng của video đã XONG hẳn: chỉ giữ `THOI_HAN_TAC_VU_DA_XONG` thay vì `THOI_HAN_TAC_VU_LONG_TIENG`."""
    if ham not in _cac_ham_tac_vu_da_xong:
        _cac_ham_tac_vu_da_xong.append(ham)


def _tac_vu_cua_video_da_xong() -> set:
    ra: set = set()
    for ham in _cac_ham_tac_vu_da_xong:
        try:
            ra |= set(ham())
        except Exception:
            continue
    return ra


def dang_ky_nguon_giu_tac_vu(ham: Callable) -> None:
    """Đăng ký hàm trả tập mã tác vụ lồng tiếng cần giữ file sau hạn (những tác vụ đang là kết quả hiện tại của một mục Kho)."""
    if ham not in _cac_ham_giu_tac_vu:
        _cac_ham_giu_tac_vu.append(ham)


def dang_ky_header_cho_url(ham: Callable) -> None:
    """Đăng ký hàm trả header (Referer/Cookie của phiên phân tích) cần gửi kèm khi ffmpeg/ffprobe đọc một URL CDN."""
    global _ham_header_cho_url
    _ham_header_cho_url = ham


def header_cho_url(url: str) -> dict:
    return _ham_header_cho_url(url) if _ham_header_cho_url else {}


# ---------------------------------------------------------------------------
# Chỉnh sửa video bằng ffmpeg (chỉ chạy trên máy cá nhân đã cài ffmpeg): cắt đoạn, ghép hình + tiếng,
# trích âm thanh, gắn phụ đề. Nguồn là video vừa phân tích (tham chiếu bằng mã tải, không nhận URL tuỳ ý)
# hoặc file người dùng tải lên. Đặt EDITOR=0 để tắt.
# ---------------------------------------------------------------------------
THOI_HAN_TAC_VU = 3600

THOI_HAN_TAI_LEN = 6 * 3600

THOI_HAN_TAC_VU_LONG_TIENG = 7 * 24 * 3600                 # tác vụ lồng tiếng giữ 7 ngày để xem lại trong Lịch sử (xoá tay ở Cài đặt)
THOI_HAN_TAM = 48 * 3600                                    # thư mục tạm (`tmp/<mã>`) không có gì mới hơn chừng này: của lần chạy đã bị cắt ngang
THOI_HAN_TAC_VU_DA_XONG = 2 * 24 * 3600                     # ...trừ tác vụ của video đã XONG hẳn (domain đăng ký, `dang_ky_nguon_tac_vu_da_xong`): 2 ngày (27/11/2026)

SO_DONG_BIEN_TAP_TOI_DA = 10000

_cac_tac_vu: dict = {}

_cac_tep_tai_len: dict = {}

_khoa_bien_tap = threading.Lock()

_khe_bien_tap = threading.Semaphore(2)

_bo_nho_bo_loc: set | None = None


def _yeu_cau_bien_tap():
    if not CO_BIEN_TAP:
        raise HTTPException(
            503, "Chỉnh sửa video cần cài ffmpeg (và không đặt EDITOR=0)."
        )


def _lay_bo_loc_ffmpeg() -> set:
    global _bo_nho_bo_loc
    if _bo_nho_bo_loc is None:
        try:
            ket_qua = subprocess.run([FFMPEG, "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20).stdout
            _bo_nho_bo_loc = {dong.split()[1] for dong in ket_qua.splitlines() if len(dong.split()) > 2}
        except Exception:
            _bo_nho_bo_loc = set()
    return _bo_nho_bo_loc


def _do_file(nguon: str) -> dict:
    """Đọc thông tin file bằng ffprobe: thời lượng, có hình/tiếng, tên codec. Nguồn là link CDN thì gửi cùng header như ffmpeg
    (CDN Bilibili/TikTok từ chối ffprobe trần: ghép nhiều clip Bilibili từng báo "Không đọc được file")."""
    ket_qua = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", *_tuy_chon_dau_vao_ffmpeg(nguon), nguon],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    if ket_qua.returncode != 0:
        raise ValueError("Không đọc được file (không phải video/âm thanh hợp lệ?)")
    thong_tin = json.loads(ket_qua.stdout)
    cac_luong = thong_tin.get("streams") or []
    v = next((s for s in cac_luong if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((s for s in cac_luong if s.get("codec_type") == "audio"), None)
    try:
        thoi_luong = float((thong_tin.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        thoi_luong = None
    return {
        "duration": thoi_luong, "has_video": bool(v), "has_audio": bool(a),
        "vcodec": v and v.get("codec_name"), "acodec": a and a.get("codec_name"),
        "width": v and v.get("width"), "height": v and v.get("height"),
    }


def _tac_vu_dang_la_thanh_pham() -> set:
    """Mã tác vụ lồng tiếng đang là kết quả HIỆN TẠI của một mục Kho (dấu `flow` = xong). Giữ nguyên file của chúng để chạy lại cùng yêu cầu
    thì lấy ra dùng luôn (`long_tieng.reusable_job`) thay vì làm lại; mất khi đặt lại dấu của mục hoặc xoá mục khỏi Kho.
    Danh sách do các domain đăng ký (`dang_ky_nguon_giu_tac_vu`); một nơi lỗi thì bỏ qua nơi đó."""
    giu: set = set()
    for ham in _cac_ham_giu_tac_vu:
        try:
            giu |= set(ham())
        except Exception:
            continue
    return giu


def _sua_gan_nhat(p: Path) -> float:
    """Lúc sửa gần nhất của một thư mục tác vụ (thư mục hoặc `job.json`, cái nào mới hơn); không đọc được thì coi như vừa sửa (không xoá)."""
    try:
        moc = p.stat().st_mtime
        tep = p / "job.json"
        return max(moc, tep.stat().st_mtime) if tep.exists() else moc
    except OSError:
        return time.time()


def _moi_nhat_trong(d: Path) -> float:
    """Lúc sửa gần nhất của mọi thứ trong một thư mục tạm; không đọc được thì coi như đang dùng (không xoá)."""
    try:
        return max([d.stat().st_mtime, *(p.stat().st_mtime for p in d.rglob("*"))])
    except OSError:
        return time.time()


def _don_dep_tac_vu() -> None:
    """Xoá tác vụ quá hạn (lồng tiếng 7 ngày trừ tác vụ Kho còn cần, `_tac_vu_dang_la_thanh_pham`; loại khác 1 giờ), file tải lên quá hạn (6 giờ), và
    (27/11/2026) cả thứ KHÔNG có trong bộ nhớ: thư mục tác vụ không nạp được (thiếu hoặc hỏng `job.json`) và file tải lên còn sót lại sau khi server khởi
    động lại, chỉ khi đã quá hạn theo giờ sửa file và không phải tác vụ Kho còn giữ. File tải lên là hard link (`_dang_ky_tep_ket_qua`: link tới video
    kết quả, giờ sửa là giờ của file gốc) thì bỏ qua: xoá cũng không lấy lại chỗ. Chọn việc trong khoá, xoá file NGOÀI khoá: lần dọn đầu trên máy
    người dùng xoá ~85 GB, không được chặn các route chỉnh sửa suốt lúc đó."""
    bay_gio = time.time()
    giu = da_xong = None
    xoa_thu_muc: list = []
    xoa_tep: list = []
    with _khoa_bien_tap:
        tac_vu_trong_bo_nho = set(_cac_tac_vu)          # chụp TRƯỚC khi gỡ: thứ vừa chọn xoá không bị lượt quét đĩa bên dưới chọn lần nữa
        tep_trong_bo_nho = set(_cac_tep_tai_len)
        for jid, tac_vu in list(_cac_tac_vu.items()):
            if tac_vu["status"] not in ("done", "error"):
                continue
            tuoi = bay_gio - tac_vu["created"]
            if tac_vu.get("kind") != "dub":
                if tuoi <= THOI_HAN_TAC_VU:
                    continue
            elif tac_vu["status"] != "done":
                if tuoi <= THOI_HAN_TAC_VU_LONG_TIENG:
                    continue
            else:
                if tuoi <= min(THOI_HAN_TAC_VU_DA_XONG, THOI_HAN_TAC_VU_LONG_TIENG):
                    continue
                giu = _tac_vu_dang_la_thanh_pham() if giu is None else giu
                if jid in giu:
                    continue
                if tuoi <= THOI_HAN_TAC_VU_LONG_TIENG:       # chưa tới hạn 7 ngày: chỉ xoá sớm khi là tác vụ của video đã XONG hẳn (hạn 2 ngày)
                    da_xong = _tac_vu_cua_video_da_xong() if da_xong is None else da_xong
                    if jid not in da_xong:
                        continue
            xoa_thu_muc.append(THU_MUC_BIEN_TAP / "jobs" / jid)
            del _cac_tac_vu[jid]
        for uid, tep in list(_cac_tep_tai_len.items()):
            if bay_gio - tep["created"] > THOI_HAN_TAI_LEN:
                xoa_tep.append(Path(tep["path"]))
                del _cac_tep_tai_len[uid]
    goc = THU_MUC_BIEN_TAP / "jobs"
    if goc.is_dir():
        for d in goc.iterdir():
            if (d.is_dir() and _DINH_DANG_MA.match(d.name) and d.name not in tac_vu_trong_bo_nho
                    and bay_gio - _sua_gan_nhat(d) > THOI_HAN_TAC_VU_LONG_TIENG):
                giu = _tac_vu_dang_la_thanh_pham() if giu is None else giu
                if d.name not in giu:
                    xoa_thu_muc.append(d)
    tai_len = THU_MUC_BIEN_TAP / "uploads"
    if tai_len.is_dir():
        for f in tai_len.iterdir():
            try:
                tt = f.stat()
                if (f.is_file() and _DINH_DANG_MA.match(f.stem) and f.stem not in tep_trong_bo_nho and tt.st_nlink <= 1
                        and bay_gio - tt.st_mtime > THOI_HAN_TAI_LEN):
                    xoa_tep.append(f)
            except OSError:
                continue
    tam = THU_MUC_BIEN_TAP / "tmp"                       # thư mục làm việc của đọc chữ / che phụ đề: tiến trình bị cắt ngang thì không ai xoá (14/12/2026: 30 thư mục từ tháng 10)
    if tam.is_dir():
        xoa_thu_muc += [d for d in tam.iterdir() if d.is_dir() and _DINH_DANG_MA.match(d.name) and bay_gio - _moi_nhat_trong(d) > THOI_HAN_TAM]
    so_byte = 0
    for d in xoa_thu_muc:
        so_byte += _tong_dung_luong(d)
        if not thung_rac.bo(d):
            shutil.rmtree(d, ignore_errors=True)
    for f in xoa_tep:
        try:
            so_byte += f.stat().st_size if f.exists() else 0
            if not thung_rac.bo(f):
                f.unlink(missing_ok=True)
        except OSError:
            pass
    thung_rac.do()
    _lan_don_gan_nhat.update(luc=bay_gio, tac_vu=len(xoa_thu_muc), tep=len(xoa_tep), byte=so_byte)


def _tong_dung_luong(p: Path) -> int:
    tong = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                tong += f.stat().st_size
        except OSError:
            continue
    return tong


_lan_don_gan_nhat: dict = {}


def lan_don_gan_nhat() -> dict:
    """Kết quả lần dọn gần nhất: {luc, tac_vu, tep, byte} (rỗng nếu chưa dọn từ lúc server khởi động)."""
    return dict(_lan_don_gan_nhat)


_dung_luong_da_do: dict = {}


def do_dung_luong() -> dict:
    """Đo dung lượng thư mục kết quả tác vụ và file tải lên (duyệt cả cây, vài giây với hàng trăm GB) rồi nhớ lại cho `dung_luong_da_do`."""
    _dung_luong_da_do.update(luc=time.time(), tac_vu=_tong_dung_luong(THU_MUC_BIEN_TAP / "jobs"), tai_len=_tong_dung_luong(THU_MUC_BIEN_TAP / "uploads"),
                             so_tac_vu=len(_cac_tac_vu))
    return dict(_dung_luong_da_do)


def dung_luong_da_do() -> dict:
    """Lần đo gần nhất của luồng dọn định kỳ: {luc, tac_vu, tai_len, so_tac_vu} (byte); rỗng nếu chưa đo. Đọc nhanh, không duyệt thư mục."""
    return dict(_dung_luong_da_do)


DON_DEP_NHIP = 3600            # giây giữa hai lần tự dọn tác vụ / file tải lên quá hạn
DON_DEP_LAN_DAU = 120          # lần đầu sau khi server khởi động (không tranh việc với lúc khởi động)


def start_don_dep_dinh_ky() -> None:
    """Luồng nền tự dọn tác vụ và file tải lên quá hạn (`_don_dep_tac_vu`) mỗi `DON_DEP_NHIP` giây. Trước 27/11/2026 việc dọn chỉ chạy khi có người dùng
    tab Chỉnh sửa, nên máy chạy dây chuyền tự động không bao giờ dọn (151 GB tác vụ trên máy người dùng). Tắt bằng `DON_TAC_VU=0`."""
    if not CO_BIEN_TAP or os.environ.get("DON_TAC_VU", "1") == "0":
        return

    def vong() -> None:
        time.sleep(DON_DEP_LAN_DAU)
        while True:
            try:
                _don_dep_tac_vu()
                do_dung_luong()                          # cho Tổng quan biết ổ đang dùng vào đâu (không đo lúc trang hỏi vì mất vài giây)
            except Exception:                            # một lần lỗi không được làm chết luồng
                pass
            time.sleep(DON_DEP_NHIP)

    threading.Thread(target=vong, name="don-tac-vu", daemon=True).start()


_DINH_DANG_MA = re.compile(r"^[0-9a-f]{12}$")           # đúng dạng tao_ma_moi(): chặn mã có ký tự đường dẫn


def _khoi_phuc_tep_tai_len(uid: str) -> dict | None:
    """Mã tải lên đã mất khỏi bộ nhớ (server khởi động lại, kể cả khi --reload nạp lại vì sửa mã) nhưng file còn trên đĩa:
    dựng lại mục để phiên chỉnh sửa đang mở dùng tiếp, thay vì báo hết hạn. File quá hạn thì coi như đã hết."""
    if not isinstance(uid, str) or not _DINH_DANG_MA.match(uid):
        return None
    for p in (THU_MUC_BIEN_TAP / "uploads").glob(f"{uid}.*"):
        try:
            if time.time() - p.stat().st_mtime > THOI_HAN_TAI_LEN:
                return None
            thong_tin = _do_file(str(p))
        except Exception:
            return None
        tep = {"path": str(p), "created": time.time(), **thong_tin}
        with _khoa_bien_tap:
            _cac_tep_tai_len[uid] = tep
        return tep
    return None


def _dang_ky_tep_ket_qua(duong_dan_nguon: str, ten_hien_thi: str) -> dict:
    """Đăng ký một file kết quả (mp4) làm nguồn chỉnh sửa như file tải lên; trả thông tin cho frontend."""
    _don_dep_tac_vu()
    uid = tao_ma_moi()
    dich = THU_MUC_BIEN_TAP / "uploads" / f"{uid}.mp4"
    dich.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(duong_dan_nguon, dich)                      # cùng ổ đĩa thì không tốn thêm dung lượng
    except OSError:
        shutil.copyfile(duong_dan_nguon, dich)
    try:
        thong_tin = _do_file(str(dich))
    except Exception:
        dich.unlink(missing_ok=True)
        raise
    with _khoa_bien_tap:
        _cac_tep_tai_len[uid] = {"path": str(dich), "created": time.time(), **thong_tin}
    return {"id": uid, "name": ten_hien_thi, "size": dich.stat().st_size, **thong_tin}


def _giai_nguon(nguon: NguonXuLy | None):
    """Trả (đường dẫn hoặc URL, đuôi file, thông tin probe hoặc None); lỗi nếu mã không hợp lệ. Nguồn tải lên giải ở đây,
    nguồn mục Kho (`library`) và mã tải (`token`) do domain của chúng đăng ký (`dang_ky_bo_giai_nguon`)."""
    if nguon is None:
        return None
    if nguon.kind == "upload":
        with _khoa_bien_tap:
            tep = _cac_tep_tai_len.get(nguon.ref)
        if not tep:
            tep = _khoi_phuc_tep_tai_len(nguon.ref)
        if not tep or not Path(tep["path"]).exists():
            raise HTTPException(404, "File tải lên đã hết hạn, hãy tải lại.")
        return tep["path"], Path(tep["path"]).suffix.lstrip("."), tep
    giai = _cac_bo_giai_nguon.get(nguon.kind)
    if giai is None:
        raise HTTPException(500, f"Chưa có bộ giải nguồn loại '{nguon.kind}'.")
    return giai(nguon)


def _thoi_gian_srt(giay: float) -> str:
    ms = round(giay * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def _ghi_srt(duong_dan: Path, cac_dong: list, bat_dau: float, do_dai: float | None) -> int:
    """Ghi SRT, dời mốc thời gian theo điểm bắt đầu cắt và bỏ dòng nằm ngoài đoạn."""
    cac_dong_ghi, n = [], 0
    for cue in cac_dong[:SO_DONG_BIEN_TAP_TOI_DA]:
        try:
            s, d, van_ban = float(cue[0]) - bat_dau, max(float(cue[1]), 1.0), str(cue[2])
        except (TypeError, ValueError, IndexError):
            continue
        e = s + d
        if e <= 0 or (do_dai is not None and s >= do_dai):
            continue
        s = max(s, 0)
        if do_dai is not None:
            e = min(e, do_dai)
        van_ban = re.sub(r"[\x00-\x08\x0b-\x1f]", "", van_ban).strip()[:300]
        if van_ban and e > s:
            n += 1
            cac_dong_ghi.append(f"{n}\n{_thoi_gian_srt(s)} --> {_thoi_gian_srt(e)}\n{van_ban}\n")
    duong_dan.write_text("\n".join(cac_dong_ghi), encoding="utf-8")
    return n


def _thong_tin_tac_vu_cong_khai(tac_vu: dict) -> dict:
    return {**{k: tac_vu[k] for k in ("id", "status", "percent", "error", "name", "size")},
            "srt_name": tac_vu.get("srt_name"), "stage": tac_vu.get("stage"),
            "marked": bool(tac_vu.get("marked")), "note": tac_vu.get("note"),
            "parts": [{k: x[k] for k in ("n", "name", "size", "start", "end", "duration")} for x in tac_vu.get("parts_info") or []] or None,
            "result": tac_vu.get("result"), "files": tac_vu.get("files_public"), "meta": tac_vu.get("meta"),
            "video": tac_vu.get("video"),
            "can_resume": _co_the_tiep_tuc(tac_vu)}


# Chữ tiến độ của tác vụ lồng tiếng bị server khởi động lại cắt ngang (`_nap_cac_tac_vu`): nhờ nó mà quy trình theo lịch phân biệt "bị cắt ngang" (tự làm tiếp,
# người dùng chốt 27/11/2026) với tạm dừng do người dùng bấm (giữ nguyên chờ người dùng).
DUNG_KHI_KHOI_DONG = "Server đã khởi động lại, có thể chạy tiếp"


def bi_cat_khi_khoi_dong(tac_vu: dict | None) -> bool:
    """Tác vụ đang tạm dừng VÌ server khởi động lại giữa chừng (không phải người dùng bấm tạm dừng)."""
    return bool(tac_vu) and tac_vu.get("status") == "paused" and tac_vu.get("stage") == DUNG_KHI_KHOI_DONG


def _co_the_tiep_tuc(tac_vu: dict) -> bool:
    """Tác vụ lồng tiếng dừng giữa chừng (tạm dừng, huỷ, lỗi) mà đã có lời gốc thì chạy tiếp được."""
    r = tac_vu.get("resume") or {}
    return tac_vu.get("kind") == "dub" and tac_vu.get("status") in ("paused", "error") and bool(r.get("cues")) and Path(tac_vu["dir"]).exists()


def _tac_vu_moi(loai: str, ten: str = "") -> dict:
    jid = tao_ma_moi()
    thu_muc_tac_vu = THU_MUC_BIEN_TAP / "jobs" / jid
    thu_muc_tac_vu.mkdir(parents=True, exist_ok=True)
    tac_vu = {"id": jid, "kind": loai, "status": "queued", "percent": 0.0, "error": None, "created": time.time(),
              "name": ten, "size": None, "filename": None, "srt_name": None, "stage": "Đang chờ đến lượt...", "dir": thu_muc_tac_vu}
    with _khoa_bien_tap:
        _cac_tac_vu[jid] = tac_vu
    _luu_tac_vu(tac_vu)
    return tac_vu


# Trạng thái tác vụ lưu ở data/edit/jobs/<id>/job.json (thư mục data đóng vai trò cơ sở dữ liệu cục bộ):
# tải lại trang hay khởi động lại server vẫn thấy tác vụ và các file đã xong.
_CAC_TRUONG_LUU = ("id", "kind", "status", "percent", "error", "created", "name", "size", "filename", "srt_name",
                   "stage", "result", "files_public", "meta", "resume", "done_langs")


def _luu_tac_vu(tac_vu: dict) -> None:
    try:
        du_lieu = {k: tac_vu.get(k) for k in _CAC_TRUONG_LUU}
        du_lieu["files"] = {k: [str(p), nm] for k, (p, nm) in (tac_vu.get("files") or {}).items()}
        duong_dan = Path(tac_vu["dir"]) / "job.json"
        tam = duong_dan.with_suffix(".tmp")
        tam.write_text(json.dumps(du_lieu, ensure_ascii=False), encoding="utf-8")
        os.replace(tam, duong_dan)
    except Exception:
        pass                                    # không lưu được thì tác vụ vẫn chạy bình thường


def _doi_goc_duong_dan(p, thu_muc_tac_vu: Path) -> Path:
    """Đường dẫn file của tác vụ đã lưu (tuyệt đối). Thư mục dự án/dữ liệu đã đổi chỗ thì file cũ không còn ở đường
    dẫn đó: lấy phần nằm sau thư mục tác vụ (data/edit/jobs/<mã>/...) rồi nối vào thư mục tác vụ hiện tại."""
    duong_dan = Path(p)
    if duong_dan.exists():
        return duong_dan
    cac_phan = duong_dan.parts
    if thu_muc_tac_vu.name in cac_phan:
        i = len(cac_phan) - 1 - cac_phan[::-1].index(thu_muc_tac_vu.name)
        return thu_muc_tac_vu.joinpath(*cac_phan[i + 1:])
    return duong_dan


def _nap_cac_tac_vu() -> None:
    """Nạp lại các tác vụ đã lưu khi server khởi động; tác vụ đang chạy dở được đánh dấu lỗi nhưng giữ các file đã xong."""
    goc = THU_MUC_BIEN_TAP / "jobs"
    if not goc.is_dir():
        return
    for f in goc.glob("*/job.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            tac_vu = {k: d.get(k) for k in _CAC_TRUONG_LUU}
            tac_vu["files"] = {k: (_doi_goc_duong_dan(p, f.parent), nm) for k, (p, nm) in (d.get("files") or {}).items()}
            tac_vu["dir"] = f.parent
            if tac_vu["id"] != f.parent.name:
                continue
            if tac_vu["status"] in ("queued", "running"):
                if (tac_vu.get("resume") or {}).get("cues"):
                    tac_vu.update(status="paused", error=None, stage=DUNG_KHI_KHOI_DONG)
                else:
                    tac_vu.update(status="error", error="Server đã khởi động lại khi tác vụ đang chạy. Các ngôn ngữ đã xong vẫn tải được.")
                _luu_tac_vu(tac_vu)
            _cac_tac_vu[tac_vu["id"]] = tac_vu
        except Exception:
            continue


def _xoa_tac_vu(tac_vu: dict) -> None:
    """Xoá tác vụ và toàn bộ file của nó (thư mục job, gồm job.json)."""
    with _khoa_bien_tap:
        _cac_tac_vu.pop(tac_vu["id"], None)
    if not thung_rac.bo(Path(tac_vu["dir"])):
        shutil.rmtree(tac_vu["dir"], ignore_errors=True)
    thung_rac.do()


def _kiem_tra_huy(tac_vu: dict) -> None:
    if tac_vu.get("cancel"):
        raise RuntimeError("Đã huỷ")


def _tuy_chon_dau_vao_ffmpeg(nguon: str) -> list:
    """Tuỳ chọn đầu vào cho ffmpeg; nguồn là link thì thêm User-Agent và tự nối lại khi đứt."""
    if str(nguon).startswith("http"):
        cac_opt = ["-user_agent", CHUOI_DAI_DIEN_BILIBILI, "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
        bo_sung = {k: v for k, v in header_cho_url(str(nguon)).items() if k.lower() != "user-agent"}
        if bo_sung:   # Referer/Cookie của phiên phân tích (CDN TikTok từ chối nếu thiếu)
            cac_opt += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in bo_sung.items())]
        return cac_opt
    return []


def _chay_tien_trinh(tac_vu: dict, lenh: list, **kw):
    """Chạy tiến trình con, cho phép huỷ qua tac_vu['proc']."""
    tien_trinh = subprocess.Popen(lenh, **kw)
    tac_vu["proc"] = tien_trinh
    return tien_trinh


# Không có "unknown" trần: dòng mô tả luồng cũng có (`gray(pc, gbr/unknown/unknown)`)
_DONG_LOI_FFMPEG = re.compile(r"invalid|error|failed|no such|not found|unable|cannot|could not|unknown (?:encoder|decoder|format|filter|option)"
                              r"|unrecognized|does not|too big|too small|mismatch", re.I)
# Dòng HỆ QUẢ ffmpeg in ra sau lỗi thật (không nói nguyên nhân), và dòng tiến độ
_DONG_HE_QUA_FFMPEG = re.compile(r"conversion failed|nothing was written|task finished with error|terminating thread|error reinitializing filters"
                                 r"|error while filtering|error while processing the decoded data|^\s*frame=", re.I)
_DIA_CHI_FFMPEG = re.compile(r" @ (?:0x)?[0-9a-fA-F]+\]")
# ffmpeg không xin được bộ nhớ (ENOMEM, mã -12): trên Windows là hết bộ nhớ ẢO của cả máy (RAM + pagefile), không phải lỗi của lệnh. Đã gặp
# 20/12/2026 khi dựng phim ~3 giờ 1080p: đo lại cùng đồ thị lọc thì ffmpeg đứng yên ~670 MB, còn máy lúc rảnh đã dùng ~20/28,6 GB bộ nhớ ảo.
_HET_BO_NHO_FFMPEG = re.compile(r"cannot allocate memory|error code: -12\b|out of memory", re.I)
LOI_HET_BO_NHO = ("Máy hết bộ nhớ (RAM + bộ nhớ ảo) khi chạy ffmpeg (Cannot allocate memory): đóng bớt ứng dụng / tab trình duyệt "
                  "hoặc tăng pagefile của Windows rồi chạy lại.")


def tom_tat_loi_ffmpeg(stderr: str | None, toi_da: int = 200) -> str:
    """Rút gọn stderr của ffmpeg để ghi vào lỗi của tác vụ: ưu tiên các dòng nêu NGUYÊN NHÂN (tối đa 3 dòng khác nhau, bỏ địa chỉ bộ nhớ `@ 000001fc...`),
    không có thì giữ đuôi stderr như trước. ffmpeg 7+ kết thúc bằng các dòng hệ quả ("Nothing was written into output file ... received no packets",
    "Conversion failed!") dài hơn 200 ký tự nên lấy đuôi làm mất dòng lỗi thật (đã gặp 15/11/2026: lỗi boxblur bị che hoàn toàn)."""
    van_ban = stderr or ""
    if _HET_BO_NHO_FFMPEG.search(van_ban):
        return LOI_HET_BO_NHO
    nguyen_nhan: list = []
    for dong in van_ban.splitlines():
        dong = _DIA_CHI_FFMPEG.sub("]", dong.strip())
        if dong and _DONG_LOI_FFMPEG.search(dong) and not _DONG_HE_QUA_FFMPEG.search(dong) and dong not in nguyen_nhan:
            nguyen_nhan.append(dong)
    if not nguyen_nhan:
        return _DIA_CHI_FFMPEG.sub("]", van_ban.strip())[-toi_da:]
    ket_qua = " | ".join(nguyen_nhan[:3])
    return ket_qua if len(ket_qua) <= toi_da else ket_qua[:toi_da - 1] + "…"


if CO_BIEN_TAP:
    _nap_cac_tac_vu()
