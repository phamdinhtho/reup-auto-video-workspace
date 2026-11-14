"""Hạ tầng dùng chung cho các tác vụ nền chạy ffmpeg (chỉnh sửa, nhận dạng giọng nói, lồng tiếng)."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

from fastapi import HTTPException

from backend.shared.cau_hinh import CHUOI_DAI_DIEN_BILIBILI, THU_MUC_DU_LIEU
from backend.shared.mo_hinh import EditSource
from backend.tai_ve.services.ma_tai import THOI_HAN_MA_TAI, _khoa_ma_tai, _cac_ma_tai, header_cho_url, url_dang_hoat_dong
from backend.shared.du_lieu.luu_tru import tao_ma_moi


# ---------------------------------------------------------------------------
# Chỉnh sửa video bằng ffmpeg (chỉ chạy trên máy cá nhân đã cài ffmpeg): cắt đoạn, ghép hình + tiếng,
# trích âm thanh, gắn phụ đề. Nguồn là video vừa phân tích (tham chiếu bằng mã tải, không nhận URL tuỳ ý)
# hoặc file người dùng tải lên. Đặt EDITOR=0 để tắt.
# ---------------------------------------------------------------------------
FFMPEG = shutil.which("ffmpeg")

FFPROBE = shutil.which("ffprobe")

CO_BIEN_TAP = bool(FFMPEG and FFPROBE) and os.environ.get("EDITOR", "1") == "1"

THU_MUC_BIEN_TAP = Path(os.environ.get("EDIT_DIR") or THU_MUC_DU_LIEU / "edit")

THOI_HAN_TAC_VU = 3600

THOI_HAN_TAI_LEN = 6 * 3600

THOI_HAN_TAC_VU_LONG_TIENG = 7 * 24 * 3600                 # tác vụ lồng tiếng giữ 7 ngày để xem lại trong Lịch sử (xoá tay ở Cài đặt)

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


def _co_the_dot_phu_de() -> bool:
    """Đốt phụ đề cứng được: tự vẽ bằng Pillow (không cần libass) hoặc ffmpeg có libass."""
    from backend.phu_de.services import dot_phu_de
    return dot_phu_de.available() or "subtitles" in _lay_bo_loc_ffmpeg()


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
    thì lấy ra dùng luôn (`long_tieng.reusable_job`) thay vì làm lại; mất khi đặt lại dấu của mục hoặc xoá mục khỏi Kho."""
    try:
        from backend.kho_video.services import kho as lib
        return {(i.get("flow") or {}).get("job_id") for i in lib.list_items() if (i.get("flow") or {}).get("status") == "done"} - {None}
    except Exception:
        return set()


def _don_dep_tac_vu() -> None:
    bay_gio = time.time()
    giu = None
    with _khoa_bien_tap:
        for jid, tac_vu in list(_cac_tac_vu.items()):
            if tac_vu["status"] in ("done", "error") and bay_gio - tac_vu["created"] > (THOI_HAN_TAC_VU_LONG_TIENG if tac_vu.get("kind") == "dub" else THOI_HAN_TAC_VU):
                if tac_vu.get("kind") == "dub" and tac_vu["status"] == "done":
                    giu = _tac_vu_dang_la_thanh_pham() if giu is None else giu
                    if jid in giu:
                        continue
                shutil.rmtree(THU_MUC_BIEN_TAP / "jobs" / jid, ignore_errors=True)
                del _cac_tac_vu[jid]
        for uid, tep in list(_cac_tep_tai_len.items()):
            if bay_gio - tep["created"] > THOI_HAN_TAI_LEN:
                Path(tep["path"]).unlink(missing_ok=True)
                del _cac_tep_tai_len[uid]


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


def _giai_nguon(nguon: EditSource | None):
    """Trả (đường dẫn hoặc URL, đuôi file, thông tin probe hoặc None); lỗi nếu mã không hợp lệ."""
    if nguon is None:
        return None
    if nguon.kind == "library":
        from backend.kho_video.services import kho as lib
        duong_dan, duoi = lib.source_path(nguon.ref, nguon.track)
        return duong_dan, duoi, None
    if nguon.kind == "upload":
        with _khoa_bien_tap:
            tep = _cac_tep_tai_len.get(nguon.ref)
        if not tep:
            tep = _khoi_phuc_tep_tai_len(nguon.ref)
        if not tep or not Path(tep["path"]).exists():
            raise HTTPException(404, "File tải lên đã hết hạn, hãy tải lại.")
        return tep["path"], Path(tep["path"]).suffix.lstrip("."), tep
    ma = nguon.ref.split("t=")[-1].split("&")[0]            # chấp nhận cả /api/download?t=<mã>
    with _khoa_ma_tai:
        muc = _cac_ma_tai.get(ma)
    if not muc or time.time() - muc[2] > THOI_HAN_MA_TAI:
        raise HTTPException(404, "Link nguồn đã hết hạn, hãy bấm Lấy thông tin lại.")
    return url_dang_hoat_dong(ma, muc[0], muc[3]), muc[1], None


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
                    tac_vu.update(status="paused", error=None, stage="Server đã khởi động lại, có thể chạy tiếp")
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
    shutil.rmtree(tac_vu["dir"], ignore_errors=True)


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


if CO_BIEN_TAP:
    _nap_cac_tac_vu()
