"""Quy trình theo lịch: nhiều quy trình có tên, mỗi quy trình có tuỳ chọn xử lý riêng (ngôn ngữ, giọng, xuất video...),
nguồn riêng (nền tảng/kênh trong Kho) và lịch riêng.

Mỗi lần chạy lấy các video đã có file trong Kho và CHƯA xử lý thành công (chưa có dấu `flow`, hoặc dấu lỗi mà chưa thử
quá MAX_ATTEMPTS lần; xem kho_video/services/kho.py) khớp nguồn, tối đa `limit` video, cũ nhất trước, rồi lần lượt từng video: nhận diện ngôn ngữ → dịch tên/mô tả → tạo tác vụ lồng tiếng (`dub.create_dub_job`).
Các bước giống Chạy thủ công kiểu tuỳ chọn riêng của giao diện (gọi /api/library/{id}/transcript rồi /process), chỉ khác là chạy ở server nên
không cần mở trình duyệt; không có bước duyệt phụ đề (cần người ngồi duyệt) và nhạc nền (file tải lên hết hạn).
Mỗi lần chỉ một quy trình chạy (ffmpeg và nhận dạng giọng nặng trên máy cá nhân); quy trình đến hạn mà máy đang bận thì
chờ tới lượt. Cấu hình lưu ở data/workflows.json (WORKFLOWS_FILE), không commit; bộ định giờ là luồng nền chạy cùng
server nên chỉ tự chạy khi server đang mở.
"""

from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import CO_BIEN_TAP, FFMPEG, THU_MUC_BIEN_TAP, THU_MUC_DU_LIEU
from backend.dung_video.models.chinh_sua import EditJob, EditRegion, EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.kho_video.services import kho as lib
from backend.kho_video.services import chuoi_phan
from backend.giong_noi.services import long_tieng, nhan_dien_gioi_tinh
from backend.he_thong.services import uoc_tinh
from backend.dung_video.services import quy_trinh_chuan
from backend.ai.services import anh_bia_viet, gemini_web, kiem_anh_bia, lam_moi_thumbnail
from backend.giong_noi.services.long_tieng import DUB_LANGS, _tts_installed, create_dub_job
from backend.shared.tac_vu.co_so_tac_vu import _cac_tac_vu, _kiem_tra_huy, _tac_vu_moi, _yeu_cau_bien_tap
from backend.kho_video.services.kenh import _load_profiles
from backend.giong_noi.services.nhan_dang_giong import WHISPER_BIN, _detect_language, _stt_api_configured, _transcribe, _whisper_model_path
from backend.database.luu_tru import doc_json, ghi_json, tao_ma_moi
from backend.phu_de.services.phu_de_youtube import lay_phu_de_youtube
from backend.dung_video.services import anh_bia_moi, bien_tap, cat_shorts, chia_video_dai, doan_ket, tach_nhan_vat
from backend.phu_de.services import cau_lap, che_phu_de, doc_chu, do_phu_loi, hieu_dinh, moc_phu_de, nguon_loi_goc, phu_de_grok, phu_de_meta, phu_de_qwen
from backend.ai.services import chatgpt_web, claude_code, dich_som, grok_web, meta_web, chat_web, qwen_web
from backend.ai.services.dich import (
    META_TITLE_MAX, clip_text, compose_meta_chatgpt, compose_meta_claude, compose_meta_deepseek, guess_language, suggest_hashtags, translate_texts,
    video_context,
)


WORKFLOWS_FILE = Path(os.environ.get("WORKFLOWS_FILE") or THU_MUC_DU_LIEU / "workflows.json")

MAX_WORKFLOWS = 20
MAX_ATTEMPTS = 3                      # video lỗi được quy trình theo lịch thử lại tới số lần này rồi để người dùng xem
BU_BUOC_TOI_DA = 2                    # số lần quy trình TỰ bù MỘT công đoạn còn thiếu của thành phẩm đã có; hết lượt thì để người xử lý (mục "Cần chú ý")
# Lần bù ảnh bìa hỏng vì lỗi TẠM THỜI phía AI (`lam_moi_thumbnail.loi_tam_thoi`: AI báo lỗi máy chủ, đang bận...) được trả lại lượt, tối đa chừng này lần mỗi
# công đoạn (đếm ở khoá phụ "<công đoạn>~tam" của `bu_buoc`): không để vài lần Meta AI trục trặc làm thành phẩm kẹt cổng Studio, mà cũng không thử mãi một ảnh
# AI luôn báo lỗi (mỗi lần bù chiếm một chỗ trong `limit` của lần chạy)
BU_TAM_THOI_TOI_DA = 3
BUOC_CUOI_BU_TAI_CHO = ("cover", "newcover", "shorts", "fbngan")   # công đoạn cuối, độc lập với phần còn lại: bù ngay tại chỗ được, không phải làm lại video
BUOC_PHU = ("shorts", "fbngan")            # công đoạn tạo THÀNH PHẨM PHỤ: cắt được cả khi thành phẩm chính đã đăng (không thay thành phẩm chính)
KIEU_CUA_BUOC_PHU = {"shorts": "shorts", "fbngan": "fb_ngan"}   # công đoạn phụ -> loại thành phẩm phụ nó tạo ra (`kho.kieu_phu`)
BU_PHU_MOI_LAN = 3                          # số video chỉ còn thiếu thành phẩm phụ được cắt bù mỗi lần chạy, NGOÀI giới hạn `limit` (cắt vài phút, không dựng lại)
NEXT_PREVIEW = 50
PICK_MAX = 50                         # số video chờ xử lý tối đa liệt kê để người dùng chọn chạy riêng (khớp ChayQuyTrinh.item_ids)
THU_TU_TOI_DA = 300                   # số mã video tối đa trong thứ tự xử lý do người dùng xếp (`wf["thu_tu"]`, khớp XepThuTuVideo.ids)
HISTORY_MAX = 10
TICK_SECONDS = 20
PLATFORM_SRC_LANG = lib.PLATFORM_SRC_LANG          # bảng ngôn ngữ nói theo nền tảng nằm ở kho_video/services/kho.py
CN_PLATFORMS = ("Douyin", "Bilibili", "Kuaishou")     # nền tảng Trung Quốc: không rõ ngôn ngữ thì coi là tiếng Trung

_lock = threading.Lock()
_runs: dict = {}                      # mã quy trình -> lần chạy gần nhất (đang chạy hoặc vừa xong), trong bộ nhớ
_active: str | None = None            # mã quy trình đang chạy (mỗi lần một quy trình)
# Hàng đợi (20/11/2026, người dùng: "nếu đang có quy trình chạy thì quy trình khác chạy thì cần thêm vào hàng đợi"): bấm chạy khi máy đang chạy quy trình
# khác thì lần đó chờ ở đây và tự chạy khi tới lượt, thay vì lỗi 409. Lưu ra file để server khởi động lại (`--reload` mỗi lần sửa code) không mất.
HANG_CHO_FILE = Path(os.environ.get("WORKFLOW_QUEUE_FILE") or THU_MUC_DU_LIEU / "hang_cho_quy_trinh.json")
HANG_CHO_TOI_DA = 20                  # số lần chạy chờ tối đa
_hang_cho_ket_thuc: dict = {}         # mã lần chờ -> lần chờ đã kết thúc mà KHÔNG chạy (bị bỏ, không bắt đầu được), để tầng Xử lý đọc qua `lan_chay`
_dang_bat_dau: dict | None = None     # lần chờ vừa lấy khỏi hàng mà chưa có trong `_runs` (đang bắt đầu): `lan_chay` vẫn thấy nó
_started = False


# ---------------------------------------------------------------- lưu cấu hình
def _load() -> list:
    data = doc_json(WORKFLOWS_FILE, "file quy trình theo lịch")
    return [w for w in data if isinstance(w, dict) and w.get("id")] if isinstance(data, list) else []


def _save(wfs: list) -> None:
    ghi_json(WORKFLOWS_FILE, wfs, "file quy trình theo lịch")


def _clean_sources(sources) -> list:
    out = []
    for s in sources or []:
        s = re.sub(r"\s+", " ", str(s)).strip()[:200]
        if s and s not in out:
            out.append(s)
    return out


def _options_dict(o: WorkflowOptions) -> dict:
    if any(l not in DUB_LANGS for l in o.langs):
        raise HTTPException(400, "Ngôn ngữ không được hỗ trợ")
    if any(k not in DUB_LANGS for k in (o.voices or {})) or any(k not in DUB_LANGS for v in (o.voices_by or {}).values() for k in v):
        raise HTTPException(400, "Ngôn ngữ của giọng đọc không được hỗ trợ")
    if o.thumb_vi and not o.save_product:
        raise HTTPException(400, "Ảnh bìa tiếng Việt cần bật lưu video thành phẩm vào Kho.")
    if o.rewrite_meta and not o.save_product:
        raise HTTPException(400, "Viết lại tên và mô tả cần bật lưu video thành phẩm vào Kho.")
    if o.new_cover and not o.save_product:
        raise HTTPException(400, "Ảnh bìa mới cần bật lưu video thành phẩm vào Kho.")
    d = o.model_dump()
    d["langs"] = list(dict.fromkeys(d["langs"]))
    d["dang"] = None            # đăng là việc của tầng Studio (việc lịch `dang_thanh_pham`), quy trình chỉ xử lý video và lưu thành phẩm
    wm = (d.get("auto_edit") or {}).get("watermark")
    if wm and wm.get("move_every_min") is None:
        wm.pop("move_every_min", None)      # chưa nói gì thì không ghi: chữ ký công đoạn "Chỉnh sửa tự động" của quy trình cũ (có watermark) không đổi, video đã xử lý không thành STALE
    return d


def _clean_crawl(c: dict | None) -> dict:
    ids = []
    for pid in (c or {}).get("profiles") or []:
        pid = str(pid)[:64]
        if pid and pid not in ids:
            ids.append(pid)
    return {"profiles": ids, "limit": max(1, min(50, int((c or {}).get("limit") or 20)))}


def _default_schedule() -> dict:
    return {"enabled": False, "mode": "daily", "every_hours": 6, "at": "08:00", "next_run": None,
            "window_on": False, "window_from": "22:00", "window_to": "06:00"}


# ---------------------------------------------------------------- khung giờ chạy tự động
def _minutes(hhmm: str) -> int:
    h, m = str(hhmm).split(":")
    return int(h) * 60 + int(m)


def window_bounds(s: dict) -> tuple | None:
    """(phút bắt đầu, phút kết thúc) của khung giờ trong ngày; None khi không giới hạn (tắt, giờ hỏng hoặc bắt đầu = kết thúc)."""
    if not (s or {}).get("window_on"):
        return None
    try:
        a, b = _minutes(s.get("window_from") or "22:00"), _minutes(s.get("window_to") or "06:00")
    except (ValueError, AttributeError):
        return None
    return None if a == b else (a, b)


def in_window(s: dict, ts: float) -> bool:
    """Lúc `ts` có nằm trong khung giờ chạy tự động không. Khung có thể qua nửa đêm (22:00 đến 06:00). Chỉ áp cho lần tự
    chạy theo lịch; bấm "Chạy ngay" thì luôn chạy."""
    bounds = window_bounds(s)
    if bounds is None:
        return True
    a, b = bounds
    t = datetime.fromtimestamp(ts)
    cur = t.hour * 60 + t.minute
    return a <= cur < b if a < b else (cur >= a or cur < b)


def next_window_open(s: dict, ts: float) -> float:
    """Lúc sớm nhất từ `ts` mà khung giờ đang mở (chính `ts` nếu đã mở)."""
    if in_window(s, ts):
        return ts
    a, _ = window_bounds(s)
    t = datetime.fromtimestamp(ts).replace(hour=a // 60, minute=a % 60, second=0, microsecond=0)
    if t.timestamp() <= ts:
        t += timedelta(days=1)
    return t.timestamp()


def _public_schedule(w: dict) -> dict:
    """Lịch gửi cho giao diện: `next_run` là lúc thật sự chạy (lần đến hạn nhưng ngoài khung giờ thì dời tới lúc khung mở),
    `in_window` cho biết bây giờ khung giờ có đang mở không."""
    s = {**_default_schedule(), **(w.get("schedule") or {})}
    now = time.time()
    s["in_window"] = in_window(s, now)
    if s.get("next_run") and window_bounds(s):
        s["next_run"] = next_window_open(s, max(s["next_run"], now))
    return s


def _apply_schedule(cur: dict, patch: dict | None) -> dict:
    """Lịch riêng luôn TẮT (29/11/2026): lịch tự chạy là việc «Chạy quy trình» của tầng Xử lý (xem `_tick`); các trường còn lại giữ để đọc dữ liệu cũ."""
    s = {**_default_schedule(), **(cur or {})}
    if patch:
        s.update({k: v for k, v in patch.items() if v is not None})
    s["enabled"], s["next_run"] = False, None
    return s


def _find(wfs: list, wf_id: str) -> dict:
    wf = next((w for w in wfs if w.get("id") == wf_id), None)
    if not wf:
        raise HTTPException(404, "Không tìm thấy quy trình")
    return wf


# ---------------------------------------------------------------- chọn video
def _ten_kenh(item: dict) -> str:
    """Tên kênh của mục Kho để so với nguồn "Nền tảng/Kênh": chuẩn hoá khoảng trắng GIỐNG `_clean_sources` (gộp khoảng trắng liên tiếp, bỏ khoảng trắng đầu/cuối). Kênh
    "Cà phê Thời sự " (có dấu cách thừa ở cuối, đã gặp ở kênh YouTube thật 04/11/2026) trước đây không bao giờ khớp nguồn đã lưu vì nguồn đã bị cắt dấu cách còn tên kênh thì không."""
    return re.sub(r"\s+", " ", str(item.get("channel") or "")).strip() or "Không rõ kênh"


def _matches(item: dict, sources: list, profiles: list | tuple = (), wf_id: str | None = None) -> bool:
    """Nguồn là "Nền tảng" (cả nền tảng) hoặc "Nền tảng/Kênh", cùng cách gọi tên với bộ lọc ở tab Kho, hoặc video lấy về từ
    một kênh đã lưu (profiles, do bước crawl của quy trình gắn vào mục Kho); cả hai rỗng = cả Kho.
    Video đã được GÁN TAY vào một quy trình (`workflow_id`, nút "Chuyển vào quy trình" ở Kho) chỉ thuộc quy trình đó, bất kể nguồn:
    `wf_id` trùng thì khớp, khác hoặc không truyền thì không khớp (nên các quy trình khác không lấy nó, kể cả quy trình nguồn "cả Kho")."""
    gan = item.get("workflow_id")
    if gan:
        return bool(wf_id) and gan == wf_id
    if not sources and not profiles:
        return True
    p = item.get("platform") or "Khác"
    return p in sources or f"{p}/{_ten_kenh(item)}" in sources or (bool(profiles) and item.get("profile_id") in profiles)


_NHAN_KN_DAU = re.compile(r"^\(\s*\d+\s*/\s*\d+\s*\)\s*")
_NHAN_KN_CUOI = re.compile(r"\s*\(\s*\d+\s*/\s*\d+\s*\)$")


def _bo_nhan_phan_cu(ten: str) -> str:
    """Bỏ nhãn "(k/n)" ở đầu hoặc cuối nếu có (tên phần do chia video dài đặt, hoặc AI giữ lại khi viết lại tên) để gắn nhãn Phần chuẩn một lần."""
    t = str(ten or "").strip()
    return _NHAN_KN_CUOI.sub("", _NHAN_KN_DAU.sub("", t))


def _nhan_phan(ten: str, item: dict) -> str:
    """Tên thành phẩm của một PHẦN của video dài đã chia: thêm nhãn "(Phần k/n)" ở CUỐI tên để người xem biết đây là phần mấy (`item["part_of"]`, xem
    chia_video_dai.py; người dùng chốt 08/12/2026 công thức "[tình tiết gây tò mò] + [năng lực/biến cố] + (Phần X/Y)", 20/11–08/12/2026 nhãn đứng đầu).
    Tên đã mang nhãn của chính phần này (series ghép) thì giữ; tên kết thúc bằng nhãn số phần KHÁC "(Phần 12)" thì gộp "(Phần 12 - k/n)"; tên có số phần riêng
    nằm trong chữ ("... Phần 32") thì chỉ thêm "(k/n)" cho khỏi hai chữ "Phần". Không phải một phần thì trả nguyên."""
    p = item.get("part_of") if isinstance(item, dict) else None
    if not isinstance(p, dict) or not p.get("so_phan"):
        return ten
    goc = chuoi_phan.dua_phan_xuong_cuoi(_bo_nhan_phan_cu(ten))     # tên kiểu cũ ("Phần k - <tên>", "<tên> - Phần k") thì đưa nhãn xuống cuối trước khi xét
    so, tong = int(p["so_phan"]), int(p["tong"])
    nhan = f"{so}/{tong}"
    if not goc:
        return f"Phần {nhan}"
    cuoi = chuoi_phan.nhan_cuoi(goc)
    if cuoi and (cuoi[0] == so or re.search(rf"[-–—]\s*{so}\s*/\s*{tong}$", cuoi[1])):
        return goc                                       # đã mang nhãn của phần này: series ghép "(Phần k/n)" (`_ten_theo_chuoi_phan`) hay mảnh Bilibili "(Phần p - k/n)"
    if cuoi and "/" not in cuoi[1]:
        return goc[:goc.rfind("(")].rstrip() + f" ({cuoi[1]} - {nhan})"        # "(Phần 12)" là số phần riêng của video gốc: "(Phần 12 - k/n)"
    if chuoi_phan.tach_phan(goc)[1] is not None:
        return f"{goc} ({nhan})"
    return chuoi_phan.ghep_ten(goc, so, nhan=f"Phần {nhan}")


def _chia_cac_video_dai(sources: list, profiles: list, wf_id: str, opts: WorkflowOptions, run: dict, chi_ma: list | None = None) -> list:
    """Chia các video DÀI đang chờ xử lý của quy trình (`opts.split_over_min`, xem chia_video_dai.py) thành các phần; các phần là video gốc mới nên được lấy ngay sau đó,
    và video gốc không còn là nguồn. `chi_ma`: chỉ xét các mã này (người dùng chỉ định video). Video không chia được (lỗi ffmpeg...) thì ghi chú vào lần chạy và
    để nguyên (vẫn được xử lý nguyên video). Trả [(mã video gốc, [mã các phần])]."""
    ra, loi = [], 0
    for i in _eligible_items(sources, profiles, wf_id):
        if run["cancel"]:
            break
        if (chi_ma is not None and i["id"] not in chi_ma) or i.get("part_of"):
            continue
        if chia_video_dai.so_phan(float(i.get("duration") or 0), opts.split_over_min, opts.split_part_min) < 2:
            continue
        run["note"] = f"Đang chia video dài: {i.get('title') or ''} (chép luồng, không mã hoá lại)..."
        try:
            phan = chia_video_dai.chia_muc(i["id"], opts.split_over_min, opts.split_part_min, giu_goc=opts.split_keep_original, huy=lambda: run["cancel"])
        except Exception as e:
            loi += 1
            run["note"] = f"Không chia được video dài «{i.get('title') or ''}»: {_error_text(e)[:120]}. Video này được xử lý nguyên."
            continue
        if phan:
            ra.append((i["id"], [p["id"] for p in phan]))
    if ra:
        run["note"] = f"Đã chia {len(ra)} video dài thành {sum(len(p) for _, p in ra)} phần." + (f" {loi} video không chia được." if loi else "")
    return ra


def _crawl_profiles(wf: dict) -> list:
    return list((wf.get("crawl") or {}).get("profiles") or [])


def _eligible(flow: dict | None) -> bool:
    """Video 'chưa xử lý thành công': chưa có dấu, hoặc dấu lỗi mà chưa thử quá MAX_ATTEMPTS lần, hoặc (27/11/2026, người dùng chốt "quy trình tự
    làm tiếp") tạm dừng VÌ server khởi động lại giữa chừng (`flow.cat`) mà chưa thử quá MAX_ATTEMPTS lần: `_process_item` chạy tiếp tác vụ cũ.
    Đang chạy, đã xong và tạm dừng do người dùng bấm thì không lấy."""
    if flow is None:
        return True
    con_luot = (flow.get("attempts") or 0) < MAX_ATTEMPTS
    return con_luot and (flow["status"] == "error" or (flow["status"] == "paused" and bool(flow.get("cat"))))


def _snapshot() -> list:
    """[(mục, mục dạng công khai)] cho mọi mục Kho còn file, cũ nhất trước."""
    out = []
    for i in lib.list_items():
        pub = lib.public_item(i)
        if not pub["missing"] and not pub["product"] and not pub["split_into"]:    # thành phẩm không phải nguồn xử lý; video gốc đã chia thì các PHẦN của nó là nguồn
            out.append((i, pub))
    out.sort(key=lambda t: t[0].get("added_at") or "")
    return out


def _eligible_items(sources: list, profiles: list = (), wf_id: str | None = None) -> list:
    """Video chờ xử lý của quy trình. Video gốc đã có bản dài đã đăng thì KHÔNG BAO GIỜ được chọn lại, kể cả khi dấu quy trình bị xoá (`_ban_dai_da_dang`)."""
    pm = _product_map()
    return [i for i, pub in _snapshot() if _eligible(pub["flow"]) and _matches(i, sources, profiles, wf_id) and not _ban_dai_da_dang(pm.get(i["id"]) or [])]


def _chon_theo_ma(ids: list, sources: list, profiles: list = (), wf_id: str | None = None) -> list:
    """Video người dùng CHỈ ĐỊNH chạy: giữ đúng thứ tự đã chọn, bỏ mã trùng và video không còn đủ điều kiện (đã chạy xong, đang chạy, đã quá số lần thử,
    mất file, hoặc không thuộc nguồn của quy trình này). Không bị giới hạn `limit`."""
    theo_ma = {i["id"]: i for i in _eligible_items(sources, profiles, wf_id)}
    return [theo_ma[m] for m in dict.fromkeys(ids) if m in theo_ma]


def _product_map() -> dict:
    """Mã video gốc -> các thành phẩm của nó (mục thô của Kho)."""
    pm: dict = {}
    for p in lib.list_items():
        sid = (p.get("product") or {}).get("source_id")
        if sid:
            pm.setdefault(sid, []).append(p)
    return pm


def _xong_xu_ly(pub: dict) -> bool:
    """Video gốc đã dựng xong (dấu quy trình `done`). Thành phẩm đã lưu vào Kho hay chưa xem `_ke_hoach_lam_not`; ĐĂNG không còn là việc của quy
    trình (tầng Studio lấy thành phẩm trong Kho để đăng), nên "xong" ở đây không phụ thuộc việc đã đăng hay chưa."""
    return (pub["flow"] or {}).get("status") == "done"


def _job_con_video(item: dict) -> dict | None:
    """Tác vụ lồng tiếng đã xong của video gốc còn nguyên file video (chưa hết hạn), để lưu thành phẩm mà không dựng lại."""
    job = _cac_tac_vu.get(((item.get("flow") or {}).get("job_id")) or "")
    files = (job or {}).get("files") or {}
    pick = files.get("video-edited") or files.get("video")
    return job if job and job.get("status") == "done" and pick and Path(pick[0]).is_file() else None


def _thanh_pham_chua_dang(products: list) -> list:
    """Thành phẩm CHƯA vào hàng đăng: chưa Hoàn thành, chưa bị dọn/loại bỏ, chưa có dấu đăng (`publish`). Chỉ những cái này được tự bù công đoạn thiếu:
    thành phẩm đã đăng hay đang đăng thì không được thay. Thành phẩm phụ (`kho.kieu_phu`: Shorts, bản Facebook) không tính."""
    return [p for p in products if not (p.get("completed") or p.get("archived") or p.get("excluded") or p.get("publish") or lib.kieu_phu(p))]


def _thanh_pham_goc_cho_phu(products: list) -> list:
    """Thành phẩm CHÍNH còn file (chưa dọn / loại bỏ), cũ trước: nguồn để cắt thành phẩm phụ (Shorts, bản Facebook) kể cả khi nó đã đăng (28/11/2026: bật
    `fb_ngan` sau khi video dài đã lên YouTube thì vẫn phải có bản Facebook)."""
    return sorted((p for p in products if not (p.get("archived") or p.get("excluded") or lib.kieu_phu(p)) and not lib.public_item(p)["missing"]),
                  key=lambda p: p.get("added_at") or "")


def _da_len_facebook(products: list) -> bool:
    """Một thành phẩm chính của video đã có bài Facebook (dấu `publish.dang.facebook`): khi đó KHÔNG cắt bản rút gọn cho Facebook (sẽ đăng trùng), kể cả khi
    quy trình mới bật `fb_ngan` sau này."""
    return any("facebook" in (((p.get("publish") or {}).get("dang") or {}) if isinstance(p.get("publish"), dict) else {}) for p in products if not lib.kieu_phu(p))


def _chi_bu_phu(item: dict, products: list, opts: WorkflowOptions) -> bool:
    """Việc làm nốt của video này CHỈ là cắt bù thành phẩm phụ (Shorts, bản Facebook): nhẹ, không dựng lại, nên không tính vào giới hạn của lần chạy."""
    try:
        if _ke_hoach_lam_not(item, products, opts) != "bu_bia":
            return False
        thieu = _buoc_thieu(item, opts, products)
    except Exception:
        return False
    return bool(thieu) and (not _thanh_pham_chua_dang(products) or all(k in BUOC_PHU for k in thieu))


def _da_dang_dau_do(products: list) -> int:
    """0 = chưa thành phẩm chính nào có bài ở đâu (sắp được đăng: cắt thành phẩm phụ trước), 1 = đã có bài."""
    return 1 if any((((p.get("publish") or {}).get("dang") or {}) if isinstance(p.get("publish"), dict) else {}) for p in products if not lib.kieu_phu(p)) else 0


def _la_lam_lai(item: dict, pm: dict) -> bool:
    """Video gốc chờ xử lý mà ĐÃ có thành phẩm chưa đăng: bị đặt lại để làm lại công đoạn thiếu (`_dat_lai_buoc_thieu`, nút "Làm lại từ bước này") hoặc
    lỗi giữa lần làm lại. Xử lý nó THAY thành phẩm cũ (`add_product(thay_ban_cu=True)`), không thêm thành phẩm mới."""
    return bool(_thanh_pham_chua_dang(pm.get(item["id"]) or []))


def _uu_tien_lam_lai(todo: list, pm: dict | None = None) -> list:
    """Video làm lại (`_la_lam_lai`) đứng TRƯỚC video mới, giữ thứ tự cũ trong từng nhóm: thành phẩm của nó đang kẹt ngoài hàng chờ Studio cho tới đúng lần
    xử lý này (27/11/2026: 5 thành phẩm của một quy trình `limit` 1 xếp sau 9 video mới, lại bị giới hạn tồn Kho chặn hẳn)."""
    pm = _product_map() if pm is None else pm
    lai = [i for i in todo if _la_lam_lai(i, pm)]
    ma_lai = {i["id"] for i in lai}
    return lai + [i for i in todo if i["id"] not in ma_lai]


def _xep_cho_xu_ly(wf: dict, todo: list, pm: dict | None = None) -> list:
    """Thứ tự xử lý video chờ của một quy trình (28/11/2026, người dùng: "video sẽ chạy lần tới ... có thể sắp xếp thứ tự video chạy"): video người dùng đã
    xếp (`wf["thu_tu"]`, PUT /api/workflows/{id}/thu-tu) đứng trước, đúng thứ tự đã xếp; video chưa được xếp (mới về sau lần xếp) đứng sau theo thứ tự mặc
    định (`_uu_tien_lam_lai`: làm lại trước, rồi cũ nhất trước). Dùng chung cho `_run`, khối "video sẽ chạy lần tới" (`_public`) và `hang_tu_chay`."""
    vi_tri = {m: k for k, m in enumerate(wf.get("thu_tu") or [])}
    da_xep = sorted((i for i in todo if i["id"] in vi_tri), key=lambda i: vi_tri[i["id"]])
    return da_xep + _uu_tien_lam_lai([i for i in todo if i["id"] not in vi_tri], pm)


def _phu_da_ra_ngoai(products: list, kieu: str) -> bool:
    """Video đã có thành phẩm phụ loại `kieu` (Shorts, bản Facebook) ra khỏi tay quy trình: đã đăng (có dấu `publish`), đã Hoàn thành hoặc đã dọn.
    Cắt thêm một bản nữa chỉ thành bài TRÙNG (tầng Studio có thể tự đăng nó)."""
    return any(lib.kieu_phu(p) == kieu and (p.get("publish") or p.get("completed") or p.get("archived")) for p in products)


def _co_bai_dang(p: dict) -> bool:
    """Thành phẩm đã có bài công khai ở ít nhất một nền tảng (link trong `publish.dang`) hoặc Studio báo đã đăng."""
    pub = p.get("publish")
    if not isinstance(pub, dict):
        return False
    return pub.get("status") in ("published", "partial") or any(isinstance(v, dict) and v.get("link") for v in (pub.get("dang") or {}).values())


def _ban_dai_da_dang(products: list) -> list:
    """Thành phẩm CHÍNH (bản dài, không phải Shorts / bản Facebook) đã ra ngoài: đã có bài đăng hoặc đã Hoàn thành, mới nhất trước.

    Quy tắc (29/11/2026, người dùng chốt sau lỗi thật): video gốc có bản dài đã đăng thì KHÔNG BAO GIỜ bị đặt lại hay dựng lại nữa. Đã gặp: đổi tuỳ chọn
    dựng (bỏ in phụ đề, che góc thành cắt khung) làm bước Dựng của video đã đăng hiện "Cần làm lại"; bấm "Làm lại" xoá các bước từ Dựng, đặt video về "chưa
    xử lý", lần chạy sau dựng ra bản dài THỨ HAI chưa có dấu đăng và việc đăng của Studio sẽ đăng nó thành bài trùng (5 video của quy trình Trẻ em)."""
    return sorted((p for p in products if not lib.kieu_phu(p) and (p.get("completed") or _co_bai_dang(p))),
                  key=lambda p: p.get("added_at") or "", reverse=True)


def ban_dai_da_dang(source_id: str, products: list | None = None) -> dict | None:
    """{id, link, nen_tang} của bản dài đã đăng mới nhất của video gốc `source_id` (None nếu chưa có). Dùng cho cổng Studio và trang Kết quả video."""
    if products is None:
        products = _product_map().get(source_id) or []
    ds = _ban_dai_da_dang(products)
    if not ds:
        return None
    dang = ((ds[0].get("publish") or {}).get("dang") or {}) if isinstance(ds[0].get("publish"), dict) else {}
    nen_tang, link = next(((k, v.get("link")) for k, v in dang.items() if isinstance(v, dict) and v.get("link")), (None, None))
    return {"id": ds[0]["id"], "link": link, "nen_tang": nen_tang, "da_hoan_thanh": bool(ds[0].get("completed"))}


def _loi_da_dang(products: list) -> str:
    """Câu 409 khi định đặt lại / dựng lại video gốc đã có bản dài đã đăng."""
    bd = ban_dai_da_dang("", products) or {}
    ten = {"youtube": "YouTube", "facebook": "Facebook", "tiktok": "TikTok"}.get(bd.get("nen_tang") or "", bd.get("nen_tang") or "")
    noi = f" lên {ten} ({bd['link']})" if bd.get("link") else ""
    return (f"Bản dài của video này đã đăng{noi}: làm lại sẽ dựng một bản dài MỚI và việc đăng có thể đăng nó thành bài TRÙNG, nên video đã đăng không làm lại "
            "nữa. Muốn đăng lại bản cũ thì dùng «Đăng lại» ở Kho; Shorts / bản Facebook vẫn làm lại được.")


def _buoc_thieu(item: dict, opts: WorkflowOptions, products: list | None = None) -> list:
    """Khoá các công đoạn ÁP DỤNG của quy trình mà video gốc chưa đạt (chưa làm, cần làm lại hoặc lỗi), theo thứ tự công đoạn. Bỏ `publish` (đăng là việc
    của tầng Studio). Cùng cách tính với cổng vào hàng chờ Studio (`tang/services/san_sang.py`), nên rỗng = cổng không còn chặn vì thiếu công đoạn.
    `products` (thành phẩm của video): công đoạn phụ chỉ "cần làm lại" (STALE, thường vì đổi tuỳ chọn dựng làm cả chuỗi phía sau STALE) mà bản phụ cùng loại
    đã ra ngoài (`_phu_da_ra_ngoai`) thì KHÔNG tính là thiếu (28/11/2026, lỗi thật: Shorts và bản Facebook của video đã đăng bị cắt lại, giống từng byte,
    suýt đăng trùng). Bấm "Làm lại" bước phụ thì công đoạn về PENDING nên vẫn cắt mới như trước."""
    mo_ta = quy_trinh_chuan.describe(item, signature_options(item, opts))
    return [b["key"] for b in mo_ta if b["key"] != "publish" and b["state"] in (quy_trinh_chuan.PENDING, quy_trinh_chuan.STALE, quy_trinh_chuan.FAILED)
            and not (products is not None and b["state"] == quy_trinh_chuan.STALE and b["key"] in KIEU_CUA_BUOC_PHU
                     and _phu_da_ra_ngoai(products, KIEU_CUA_BUOC_PHU[b["key"]]))]


def _buoc_doi_ai_anh(thieu) -> list:
    """Các công đoạn ảnh bìa trong `thieu` mà AI tạo ảnh lúc này CHẮC CHẮN không làm được, nên việc tự bù phải ĐỢI (không thử, không tốn lượt `bu_buoc`):
    Gemini đang nghỉ vì hết hạn mức mà không có Meta AI dự phòng, hoặc chưa có AI nào, thì cả `cover` lẫn `newcover` (ảnh bìa tiếng Việt cũng chỉ do AI làm:
    đường thay chữ Trung tại máy bằng OCR đã gỡ 09/12/2026). Trước 06/12/2026 hai lần bù thử trong lúc Gemini nghỉ là hết lượt, thành phẩm kẹt cổng Studio
    mãi dù hôm sau Gemini đã tạo ảnh lại được."""
    if not {"cover", "newcover"} & set(thieu):
        return []
    try:
        if lam_moi_thumbnail.dang_nghi() or not lam_moi_thumbnail.san_sang():
            return [k for k in thieu if k in ("cover", "newcover")]
        return []
    except Exception:                                            # không đọc được cấu hình AI: cứ thử như trước
        return []


def _ke_hoach_lam_not(item: dict, products: list, opts: WorkflowOptions, doi_ai: list | None = None) -> str | None:
    """Việc còn lại của video đã dựng xong, TRƯỚC khi lấy video mới. Trả:
    - "luu": CHƯA có thành phẩm trong Kho: lưu thành phẩm từ tác vụ lồng tiếng còn file, không dựng lại.
    - "bu_bia": ĐÃ có thành phẩm chưa đăng mà chỉ còn thiếu công đoạn ảnh bìa (`cover`/`newcover`, thường do tuỳ chọn quy trình bật SAU khi thành phẩm đã làm):
      bù tại chỗ, không làm lại video. Thiếu cả công đoạn trước đó thì do `_dat_lai_buoc_thieu` làm lại từ công đoạn đó.
    - None: không có gì để làm tự động. Đăng thành phẩm không còn ở đây: là việc của tầng Studio.
    `doi_ai` (danh sách, tuỳ chọn): trả None CHỈ vì mọi công đoạn còn thiếu đang đợi AI tạo ảnh (`_buoc_doi_ai_anh`, còn lượt bù) thì thêm các công đoạn đó vào, để
    `hang_tu_chay` nói "đang đợi AI" thay vì "không có lần tự chạy nào làm tiếp"."""
    if products:
        chua_dang = _thanh_pham_chua_dang(products)
        if not opts.save_product:
            return None
        if not chua_dang and not ((getattr(opts, "shorts", False) or getattr(opts, "fb_ngan", False)) and _thanh_pham_goc_cho_phu(products)):
            return None                                          # đã đăng hết và không có thành phẩm phụ để cắt: khỏi tính công đoạn (tốn đọc dữ liệu)
        try:
            thieu = _buoc_thieu(item, opts, products)
        except Exception:                                        # không tính được công đoạn của một video lạ thì bỏ qua video đó, không làm hỏng cả lần chạy
            return None
        if not chua_dang:                                        # thành phẩm chính đã đăng: chỉ còn cắt được thành phẩm phụ (không thay thành phẩm chính)
            thieu = [k for k in thieu if k in BUOC_PHU and not (k == "fbngan" and _da_len_facebook(products))]   # đã có bài Facebook: bản rút gọn sẽ là bài TRÙNG
            if not thieu or not _thanh_pham_goc_cho_phu(products):
                return None
        if not thieu or any(k not in BUOC_CUOI_BU_TAI_CHO for k in thieu):
            return None
        doi = _buoc_doi_ai_anh(thieu)                            # AI tạo ảnh đang nghỉ / chưa có: để lần chạy sau, không tốn lượt bù
        thieu = [k for k in thieu if k not in doi]
        dem = item.get("bu_buoc") or {}
        if not thieu:
            if doi_ai is not None and not any(int(dem.get(k) or 0) >= BU_BUOC_TOI_DA for k in doi):
                doi_ai.extend(doi)                               # hết lượt bù thì AI có lại cũng không tự làm: không nói "đang đợi AI"
            return None
        return None if any(int(dem.get(k) or 0) >= BU_BUOC_TOI_DA for k in thieu) else "bu_bia"
    if opts.mode != "original" and opts.save_product and _job_con_video(item):
        return "luu"
    return None


def lam_lai_tu_buoc(item_id: str, key: str) -> dict:
    """Nút "Làm lại" một công đoạn (trang Kết quả video, Kho): xoá kết quả của công đoạn `key` và các công đoạn phụ thuộc nó (`quy_trinh_chuan.invalidate`), rồi:
    - thành phẩm phụ (`shorts`, `fbngan`): cắt lại TẠI CHỖ từ bản dài còn file, kể cả khi bản dài đã đăng; KHÔNG BAO GIỜ đặt lại cả video (lỗi thật 28/11/2026).
    - ảnh bìa (`cover`/`newcover`, bước cuối độc lập) của video đã dựng xong và còn thành phẩm CHƯA đăng: GIỮ dấu quy trình, lần chạy tới bù ảnh TẠI CHỖ cho
      thành phẩm đó (`_bu_bia`: không dựng lại, không lưu lại thành phẩm); xoá bộ đếm bù của bước để bấm tay luôn được làm.
    - ảnh bìa của video mà mọi thành phẩm đã đăng / Hoàn thành: 409 (ảnh không còn tác dụng; chạy lại sẽ làm thêm một thành phẩm có thể bị đăng lần nữa).
    - video gốc có bản dài ĐÃ ĐĂNG (`_ban_dai_da_dang`, 29/11/2026): 409, không đặt lại (dựng lại = bản dài thứ hai, bị đăng thành bài trùng).
    - còn lại: đặt video về "chưa xử lý" để quy trình nhặt lại; các bước còn kết quả được dùng lại.
    Trả {"dropped": [...], "tai_cho": bool}."""
    item = lib.get_item(item_id) or {}
    products = _product_map().get(item_id) or []
    da_dang = _ban_dai_da_dang(products)
    xong = (item.get("flow") or {}).get("status") == "done"
    if key in BUOC_PHU:
        if not _thanh_pham_goc_cho_phu(products):
            raise HTTPException(409, "Video đã được dọn khỏi Kho (giữ link): không còn video dài để cắt lại." if item.get("archived") else
                                "Bản dài của video không còn file (đã xoá hoặc đã dọn): không còn gì để cắt lại. Không đặt lại cả video.")
        if not (xong or da_dang):
            raise HTTPException(409, "Video gốc đang chờ xử lý lại, chưa có bản dài mới để cắt: bản phụ sẽ được cắt ngay sau khi xử lý xong.")
        _nang_chu_ky_cua_muc(item)
        dropped = quy_trinh_chuan.invalidate(item_id, key)
        lib.bu_buoc_xoa(item_id, [key])
        return {"dropped": dropped, "tai_cho": True}
    if key in BUOC_CUOI_BU_TAI_CHO:
        chua_dang = _thanh_pham_chua_dang(products)
        if products and not chua_dang:
            raise HTTPException(409, "Mọi thành phẩm của video này đã đăng hoặc đã Hoàn thành nên làm lại ảnh bìa không còn tác dụng. Muốn ảnh khác cho một "
                                     "thành phẩm, dùng nút Tạo ảnh bìa mới ở Kho.")
        if chua_dang and xong:
            _nang_chu_ky_cua_muc(item)                           # TRƯỚC khi xoá bản ghi: ảnh bìa đã làm (chữ ký cũ) còn kiểm được để giữ lại
            dropped = quy_trinh_chuan.invalidate(item_id, key)
            lib.bu_buoc_xoa(item_id, [key])
            return {"dropped": dropped, "tai_cho": True}
    if da_dang:
        raise HTTPException(409, _loi_da_dang(products))
    _nang_chu_ky_cua_muc(item)
    dropped = quy_trinh_chuan.invalidate(item_id, key)
    lib.set_flow(item_id, None)
    return {"dropped": dropped, "tai_cho": False}


def _nang_chu_ky_cua_muc(item: dict, opts: WorkflowOptions | None = None) -> None:
    """`quy_trinh_chuan.nang_chu_ky` theo quy trình đã xử lý video (`flow.by`, không có thì `workflow_id`); không tìm ra quy trình thì thôi. Không bao giờ ném lỗi."""
    try:
        if opts is None:
            flow = item.get("flow") or {}
            found = (lookup(name=flow["by"]) if flow.get("by") else None) or (lookup(wf_id=item["workflow_id"]) if item.get("workflow_id") else None)
            if found is None:
                return
            opts = WorkflowOptions(**found["options"])
        quy_trinh_chuan.nang_chu_ky(item["id"], signature_options(item, opts))
    except Exception:
        pass


def _dat_lai_buoc_thieu(sources: list, profiles: list, opts: WorkflowOptions, wf_id: str | None, toi_da: int) -> list:
    """Video đã dựng xong, có thành phẩm CHƯA đăng, mà thiếu công đoạn đứng TRƯỚC khâu ảnh bìa (ví dụ chỉnh sửa tự động chưa ghi nhận, hoặc cần làm lại do
    đổi tuỳ chọn): bắt làm lại từ công đoạn thiếu ĐẦU TIÊN, đúng như nút "Làm lại từ bước này" (`invalidate` rồi đặt về "chưa xử lý"), để chính lần
    chạy này nhặt lại và thành phẩm mới thay bản cũ. Mỗi công đoạn tối đa `BU_BUOC_TOI_DA` lần; video đã đủ công đoạn thì xoá bộ đếm. Trả mã các video đã đặt lại."""
    da_dat: list = []
    if not opts.save_product:
        return da_dat
    for item, dau in _ung_vien_dat_lai(_snapshot(), _product_map(), sources, profiles, opts, wf_id, xoa_dem_khi_du=True):
        if len(da_dat) >= toi_da:
            break
        lib.bu_buoc_tang(item["id"], dau)
        _nang_chu_ky_cua_muc(item, opts)
        quy_trinh_chuan.invalidate(item["id"], dau)
        lib.set_flow(item["id"], None)
        da_dat.append(item["id"])
    return da_dat


def _ung_vien_dat_lai(snap: list, pm: dict, sources: list, profiles: list, opts: WorkflowOptions, wf_id: str | None, xoa_dem_khi_du: bool = False) -> list:
    """[(mục, công đoạn thiếu đầu tiên)] các video mà `_dat_lai_buoc_thieu` sẽ đặt lại để làm lại, cũ nhất trước (thứ tự `_snapshot`). Dùng chung cho
    bước đặt lại thật và cho `hang_tu_chay` (28/11/2026: thành phẩm "cần làm lại" vì đổi tuỳ chọn quy trình được lần tự chạy kế tiếp làm lại, nhưng
    `hang_tu_chay` không biết nên "Cần chú ý" báo nhầm "Không có lần tự chạy nào làm tiếp"). `xoa_dem_khi_du`: video đã đủ công đoạn thì xoá bộ đếm bù
    (chỉ bước đặt lại thật làm; dự báo không ghi gì)."""
    if not opts.save_product:
        return []
    ra = []
    for item, pub in snap:
        if not (_xong_xu_ly(pub) and _matches(item, sources, profiles, wf_id)):
            continue
        if not _thanh_pham_chua_dang(pm.get(item["id"]) or []) or _ban_dai_da_dang(pm.get(item["id"]) or []):
            continue                                             # bản dài đã đăng: không bao giờ dựng lại (bài trùng), xem `_ban_dai_da_dang`
        try:
            thieu = _buoc_thieu(item, opts, pm.get(item["id"]) or [])
        except Exception:
            continue
        if not thieu:
            if xoa_dem_khi_du:
                lib.bu_buoc_xoa(item["id"])                      # đã đủ: lần thiếu sau được bù lại từ đầu
            continue
        if all(k in BUOC_CUOI_BU_TAI_CHO for k in thieu):        # chỉ thiếu ảnh bìa: bù tại chỗ ở `_lam_not`
            continue
        dau = thieu[0]
        if int((item.get("bu_buoc") or {}).get(dau) or 0) >= BU_BUOC_TOI_DA:
            continue
        ra.append((item, dau))
    return ra


def khoi_phuc_video_da_dang() -> list:
    """Video gốc có bản dài ĐÃ ĐĂNG mà bị đặt về "chưa xử lý" (hoặc lỗi ở lần làm lại): đưa dấu quy trình về "xong" và ghi các công đoạn còn thiếu là xong,
    không dựng lại (29/11/2026, người dùng duyệt "khôi phục về đã xong"; quy tắc `_ban_dai_da_dang`). Bản ghi công đoạn còn kết quả (chỉ lệch chữ ký vì đổi
    tuỳ chọn) được giữ nguyên chi tiết và ký lại; công đoạn không còn bản ghi thì ghi một bước con "Khôi phục". Công đoạn phụ (Shorts, bản Facebook) chỉ được
    ghi khi đã có thành phẩm phụ loại đó. Thành phẩm phụ trỏ tới bản dài không còn trong Kho (`product.cha`) được trỏ lại bản dài đã đăng. Chạy lặp an toàn:
    lúc khởi động và đầu mỗi lần chạy quy trình. Trả mã các video gốc đã khôi phục."""
    pm = _product_map()
    ma_con = {p["id"] for ps in pm.values() for p in ps}
    da: list = []
    for item, pub in _snapshot():
        products = pm.get(item["id"]) or []
        dai = _ban_dai_da_dang(products)
        if not dai:
            continue
        for p in products:                                       # Shorts cắt từ bản dài dựng lại (đã xoá) thì trỏ về bản dài đã đăng
            cha = (p.get("product") or {}).get("cha")
            if lib.kieu_phu(p) and cha and cha not in ma_con:
                lib.danh_dau_phu(p["id"], lib.kieu_phu(p), dai[0]["id"])
        f = pub["flow"]
        if f is not None and f.get("status") != "error":
            continue
        ten = (dai[0].get("product") or {}).get("workflow")
        found = (lookup(name=ten) if ten else None) or (lookup(wf_id=item["workflow_id"]) if item.get("workflow_id") else None)
        if found is None:
            continue
        try:
            opts = WorkflowOptions(**found["options"])
            so = signature_options(item, opts)
            sigs = quy_trinh_chuan.signatures(item, so)
            mo_ta = quy_trinh_chuan.describe(item, so)
        except Exception:
            continue
        loai_phu = {lib.kieu_phu(p) for p in products if lib.kieu_phu(p)}
        cu = item.get("stages") if isinstance(item.get("stages"), dict) else {}
        ghi = {}
        for b in mo_ta:
            k = b["key"]
            if k == "publish" or k not in sigs or b["state"] not in (quy_trinh_chuan.PENDING, quy_trinh_chuan.STALE, quy_trinh_chuan.FAILED):
                continue
            if k in KIEU_CUA_BUOC_PHU and KIEU_CUA_BUOC_PHU[k] not in loai_phu:
                continue
            rec = cu.get(k) if isinstance(cu.get(k), dict) else {}
            if rec.get("status") == "success":
                ghi[k] = {**rec, "sig": sigs[k]}
            else:
                ghi[k] = quy_trinh_chuan.make_record("success", sigs[k], steps=[_buoc(
                    "Khôi phục", "done", f"Bản dài {dai[0]['id']} đã đăng: video không dựng lại, ghi nhận bước này là xong", 0)])
        lib.set_flow(item["id"], "done", by=found["name"])
        if ghi:
            quy_trinh_chuan.record(item["id"], ghi)
        lib.bu_buoc_xoa(item["id"])
        da.append(item["id"])
    return da


def _can_lam_not(sources: list, profiles: list, opts: WorkflowOptions, wf_id: str | None = None) -> list:
    """Video đã dựng xong mà chưa có thành phẩm và còn lưu được từ tác vụ cũ (xem `_ke_hoach_lam_not`), cũ nhất trước."""
    pm = _product_map()
    return [i for i, pub in _snapshot()
            if _xong_xu_ly(pub) and _matches(i, sources, profiles, wf_id) and _ke_hoach_lam_not(i, pm.get(i["id"]) or [], opts)]


# ---------------------------------------------------------------- chạy một video
def _stt_ready() -> bool:
    return bool(_stt_api_configured() or (WHISPER_BIN and _whisper_model_path().exists()))


NO_CUES_MESSAGE = ("Không lấy được lời gốc: video không có phụ đề và Meta AI chưa đăng nhập "
                   "(vào trang AI dịch, bấm Đăng nhập Meta AI). Nhận dạng giọng nói tại máy đang tắt (WHISPER_ENABLED=1 để bật).")


def _guess_lang(text: str) -> str | None:
    """Đoán ngôn ngữ theo chữ viết (dự phòng khi chưa có bộ nhận dạng giọng nói)."""
    if re.search(r"[぀-ヿ]", text):
        return "ja"
    if re.search(r"[가-힯]", text):
        return "ko"
    if re.search(r"[一-鿿]", text):
        return "zh"
    if re.search(r"[ăđơưạảẹẻẽịỉĩọỏõụủũỳỵỷỹầấậẩẫềếệểễồốộổỗờớợởỡừứựửữ]", text, re.I):
        return "vi"
    return None


def _split_for_translate(line: str, limit: int = 280) -> list:
    """Chia dòng dài thành các đoạn ≤ limit ký tự (bộ dịch cắt ở 300 ký tự)."""
    if len(line) <= limit:
        return [line]
    out, cur = [], ""
    for part in re.split(r"(?<=[.!?。！？])\s+", line):
        if cur and len(cur + " " + part) > limit:
            out.append(cur)
            cur = part
        else:
            cur = f"{cur} {part}" if cur else part
        while len(cur) > limit:
            out.append(cur[:limit])
            cur = cur[limit:]
    if cur:
        out.append(cur)
    return out


def _ten_theo_chuoi(item: dict, title: str, description: str, genre, note, cues: list | None = None) -> tuple:
    """`_translate_meta` có nhận diện series nhiều phần. Tên gốc không có số phần (Phần 1, Part 2, Tập 3, 第4集...) thì y như `_translate_meta`.
    Có số phần: tìm series đã có của CÙNG kênh nguồn mà tên gốc (bỏ số phần) đủ giống; có thì AI nhận tên series đó và máy ghép "<tên series> (Phần N)";
    chưa có thì AI viết tên chung không mang số phần, máy ghép số phần của chính video này rồi tạo series mới. Ghi video vào bảng `chuoi_phan`.
    Lỗi cơ sở dữ liệu của series không bao giờ làm hỏng việc viết tên (rơi về cách cũ, tên vẫn giữ số phần). Trả (tên, mô tả, hashtag)."""
    bili = _phan_bilibili(item)
    if bili:                                                                    # một phần (hoặc mảnh đã chia của một phần) của video Bilibili nhiều phần
        return _ten_theo_bilibili(item, title, description, genre, note, cues, *bili)
    p = item.get("part_of")
    if isinstance(p, dict) and p.get("so_phan") and p.get("source_id"):         # phần của video dài đã chia: series riêng của video gốc
        return _ten_theo_chuoi_phan(item, title, description, genre, note, cues, p)
    ten_goc, so_phan = chuoi_phan.tach_phan(title)
    if so_phan is None:
        return _translate_meta(title, description, genre, note, cues)
    try:
        chuoi = chuoi_phan.tim_chuoi(item, ten_goc, so_phan)
    except Exception:                      # noqa: BLE001 - chỉ là gợi ý nối series
        chuoi = None
    ten_series = (chuoi or {}).get("ten_moi") or None
    t, d, tags = _translate_meta(title, description, genre, note, cues, chuoi={"so_phan": so_phan, "ten_series": ten_series, "nhan": f"Phần {so_phan}"})
    ten_moi, _ = chuoi_phan.tach_phan(t)
    if not ten_series and chuoi_phan.do_giong(ten_moi, ten_goc) >= 1.0:
        return t, d, tags                  # không viết lại được (rơi về nguyên văn do lỗi): giữ nguyên để người gọi không lưu bản chưa dịch
    ten_series = ten_series or ten_moi or t
    tieu_de = chuoi_phan.ghep_ten(ten_series, so_phan)
    try:
        chuoi_phan.ghi_phan(item, title, so_phan, ten_series, tieu_de)
    except Exception:                      # noqa: BLE001
        pass
    return tieu_de, d, tags


def _ten_theo_chuoi_phan(item: dict, title: str, description: str, genre, note, cues, p: dict) -> tuple:
    """`_ten_theo_chuoi` cho một PHẦN của video dài đã chia (`dung_video/chia_video_dai.py`): các phần của MỘT video gốc thành MỘT series riêng, tên "<tên series> (Phần k/n)"; lúc đăng
    YouTube, bộ đăng lấy tên series làm tên DANH SÁCH PHÁT nên các phần tự vào một danh sách phát. Khác series thường: series tìm theo các mục anh em (cùng `part_of.source_id`),
    không theo độ giống tên (tên gốc của phần có thể là "Phần 32" của cả một bộ phim, sẽ khớp nhầm vào series của bộ phim); số phần là số phần của việc chia (k), tên series giữ nguyên
    số phần riêng của video gốc nếu có. Phần đầu được xử lý nhờ AI viết tên chung (không mang số phần), các phần sau dùng lại đúng tên đó. Lỗi series không làm hỏng việc viết tên."""
    so_phan = int(p["so_phan"])
    nhan = f"Phần {so_phan}/{int(p['tong'])}" if p.get("tong") else f"Phần {so_phan}"
    ten_goc = _bo_nhan_phan_cu(title)
    try:
        anh_em = [m["id"] for m in lib.list_items() if (m.get("part_of") or {}).get("source_id") == p["source_id"]]       # gồm cả chính phần này: chạy lại thì dùng lại series của nó
        chuoi = chuoi_phan.tim_chuoi(item, ten_goc, so_phan, anh_em=anh_em)
    except Exception:                      # noqa: BLE001 - chỉ là gợi ý nối series
        anh_em, chuoi = None, None
    ten_series = (chuoi or {}).get("ten_moi") or None
    t, d, tags = _translate_meta(ten_goc, description, genre, note, cues, chuoi={"so_phan": so_phan, "ten_series": ten_series, "nhan": nhan})
    if not ten_series:
        ten_moi, so = chuoi_phan.tach_phan(t)
        if chuoi_phan.do_giong(t, ten_goc) >= 1.0:
            return t, d, tags              # không viết lại được (rơi về nguyên văn do lỗi): giữ nguyên để người gọi không lưu bản chưa dịch
        ten_series = ten_moi if so == so_phan else t        # AI chèn đúng số phần của phần này thì bỏ; số phần riêng của video gốc (Phần 32) thì giữ
    tieu_de = chuoi_phan.ghep_ten(ten_series, so_phan, nhan)
    if anh_em is not None:
        try:
            chuoi_phan.ghi_phan(item, f"chia:{p['source_id']}", so_phan, ten_series, tieu_de, anh_em=anh_em)
        except Exception:                  # noqa: BLE001
            pass
    return tieu_de, d, tags


def _phan_bilibili(item: dict) -> tuple | None:
    """(mã BV, số phần) nếu mục là một phần của video Bilibili nhiều phần, kể cả mảnh đã chia của phần đó (xét thêm video gốc của mảnh, vì mảnh không
    chép `nhieu_phan`); None nếu không. Lỗi thì None (chỉ là gợi ý nối series)."""
    try:
        r = chuoi_phan.phan_bilibili(item)
        po = item.get("part_of")
        if r is None and isinstance(po, dict) and po.get("source_id"):
            r = chuoi_phan.phan_bilibili(lib.get_item(po["source_id"]) or {})
        return r
    except Exception:                      # noqa: BLE001
        return None


def _manh_cua(item: dict) -> dict | None:
    po = item.get("part_of")
    return po if isinstance(po, dict) and po.get("so_phan") and po.get("source_id") and po.get("tong") else None


def _nhan_bilibili(item: dict, p: int) -> tuple:
    """(số phần ghi trong bảng series, nhãn) của một phần video Bilibili nhiều phần: phần nguyên = (p, "Phần p/tổng số phần", không biết tổng thì "Phần p");
    mảnh k/n đã chia của phần p = (p * HE_SO_MANH + k, "Phần p - k/n"). Nhãn đứng CUỐI tiêu đề trong ngoặc (`chuoi_phan.ghep_ten`, 08/12/2026)."""
    po = _manh_cua(item)
    if not po:
        np_ = item.get("nhieu_phan") if isinstance(item, dict) else None
        try:
            tong = int((np_ or {}).get("tong") or 0) if isinstance(np_, dict) else 0
        except (TypeError, ValueError):
            tong = 0
        return int(p), f"Phần {int(p)}/{tong}" if tong >= max(2, int(p)) else f"Phần {int(p)}"
    k, n = int(po["so_phan"]), int(po["tong"])
    return int(p) * chuoi_phan.HE_SO_MANH + k, f"Phần {int(p)} - {k}/{n}"


def _ten_theo_bilibili(item: dict, title: str, description: str, genre, note, cues, bvid: str, p: int) -> tuple:
    """`_ten_theo_chuoi` cho một phần của video Bilibili NHIỀU PHẦN (分P, người dùng 27/11/2026: "gom các phần thành series / danh sách phát YouTube"):
    mọi phần của MỘT mã BV, kể cả các mảnh đã chia của từng phần (phần 1 dài gần 3 giờ thường bị chia), vào MỘT series khoá `bili:<BV>`, tên
    "<tên series> (Phần p/tổng)" hoặc "<tên series> (Phần p - k/n)" cho mảnh; lúc đăng YouTube bộ đăng lấy tên series làm tên danh sách phát nên chúng vào chung
    một danh sách. Phần xử lý đầu tiên nhờ AI viết tên chung (tên gốc đã bỏ đuôi " pNN <tên phần>"), các phần sau dùng lại đúng tên đó.
    Dữ liệu cũ: mảnh đã nằm trong series chia (`chia:<mã phần>`) trước ngày này thì giữ cách đánh số cũ của series đó (`_ten_theo_chuoi_phan`) cho các mảnh
    cùng phần khỏi lệch nhau; phần khác của cùng BV mở series `bili:` nhưng mượn TÊN của series cũ nên vẫn vào cùng danh sách phát (chọn theo tên)."""
    khoa = chuoi_phan.TIEN_TO_BILI + bvid
    so_phan, nhan = _nhan_bilibili(item, p)
    po = _manh_cua(item)
    try:
        chuoi = chuoi_phan.tim_chuoi(item, khoa, so_phan, anh_em=[])      # series của chính mục (chạy lại), không thì series chung của BV
        if po and (chuoi is None or str(chuoi.get("ten_goc") or "").startswith("chia:")) and chuoi_phan.tim_theo_khoa(f"chia:{po['source_id']}"):
            return _ten_theo_chuoi_phan(item, title, description, genre, note, cues, po)
        if chuoi is None:                  # chưa có series `bili:`: mượn tên series cũ (series chia của một phần khác) của cùng BV nếu có
            anh_em = [m["id"] for m in lib.list_items() if m.get("id") != item.get("id") and _phan_bilibili(m) and _phan_bilibili(m)[0] == bvid]
            cu = chuoi_phan.chuoi_cua_cac_muc(anh_em)
            ten_series = (cu[0].get("ten_moi") if cu else None) or None
        else:
            ten_series = chuoi.get("ten_moi") or None
        db_ok = True
    except Exception:                      # noqa: BLE001 - chỉ là gợi ý nối series
        ten_series, db_ok = None, False
    ten_goc = chuoi_phan.bnp.bo_duoi_tieu_de(_bo_nhan_phan_cu(title))
    t, d, tags = _translate_meta(ten_goc, description, genre, note, cues, chuoi={"so_phan": int(p), "ten_series": ten_series, "nhan": nhan})
    if not ten_series:
        ten_moi, so = chuoi_phan.tach_phan(t)
        if chuoi_phan.do_giong(t, ten_goc) >= 1.0:
            return t, d, tags              # không viết lại được (rơi về nguyên văn do lỗi): giữ nguyên để người gọi không lưu bản chưa dịch
        ten_series = ten_moi if so == int(p) else t         # AI chèn đúng số phần của phần này thì bỏ; số khác (tên gốc có "Phần 32") thì giữ
    tieu_de = chuoi_phan.ghep_ten(ten_series, so_phan, nhan)
    if db_ok:
        try:
            chuoi_phan.ghi_phan(item, khoa, so_phan, ten_series, tieu_de, anh_em=[])
        except Exception:                  # noqa: BLE001
            pass
    return tieu_de, d, tags


def _ten_nho_bilibili(item: dict, title_vi: str) -> str:
    """Tên nhớ từ lần chạy trước của một PHẦN NGUYÊN của video Bilibili nhiều phần: ghép lại nhãn "(Phần p/tổng)" (bản viết trước khi có series `bili:`
    27/11/2026 chưa có nhãn), và dùng tên series đã có (nếu có) để các phần đồng nhất. Mục khác (hoặc lỗi) trả nguyên tên nhớ."""
    try:
        bili = _phan_bilibili(item)
        if not bili or _manh_cua(item):
            return title_vi
        bvid, p = bili
        ten_series, so = chuoi_phan.tach_phan(title_vi)
        ten_series = ten_series if so == int(p) else title_vi
        chuoi = chuoi_phan.tim_chuoi(item, chuoi_phan.TIEN_TO_BILI + bvid, int(p), anh_em=[])
        if chuoi is not None and str(chuoi.get("ten_goc") or "").startswith(chuoi_phan.TIEN_TO_BILI):
            ten_series = chuoi.get("ten_moi") or ten_series
        return chuoi_phan.ghep_ten(ten_series, int(p), _nhan_bilibili(item, int(p))[1])
    except Exception:                      # noqa: BLE001
        return title_vi


def _nho_chuoi(item: dict, title: str, title_vi: str) -> None:
    """Tên đã viết từ lần chạy trước (dùng lại bản nhớ): bảo đảm video có trong bảng series để các phần sau nối tiếp được. Phần nguyên của video Bilibili
    nhiều phần ghi vào series `bili:<BV>` (`title_vi` đã qua `_ten_nho_bilibili`); mảnh chia không ghi (như trước). Lỗi thì bỏ qua."""
    try:
        bili = _phan_bilibili(item)
        if not bili:
            chuoi_phan.dang_ky_tu_ban_luu(item, title, title_vi)
        elif not _manh_cua(item):
            bvid, p = bili
            ten_series, so = chuoi_phan.tach_phan(title_vi)
            chuoi_phan.ghi_phan(item, chuoi_phan.TIEN_TO_BILI + bvid, int(p), ten_series if so == int(p) else title_vi, title_vi, anh_em=[])
    except Exception:                      # noqa: BLE001
        pass


def _translate_meta(title: str, description: str, genre, note, cues: list | None = None, chuoi: dict | None = None) -> tuple:
    """(Tên tối đa 100 ký tự, mô tả, hashtag) tiếng Việt của video. Ưu tiên nhờ AI VIẾT dựa trên tên, mô tả gốc và lời thoại (hashtag
    gợi ý trong cùng lần hỏi); AI chưa bật hoặc lỗi thì dịch từng đoạn bằng bộ dịch thường (giữ xuống dòng, lỗi dịch thì giữ nguyên văn)
    và hashtag rỗng (người gọi gợi ý bù bằng `_goi_y_hashtag`).
    Thứ tự thử (giống `dich.compose_meta`): Claude (Claude Code CLI, nếu sẵn sàng) → ChatGPT (nếu bật công tắc "Dùng để dịch và viết nội dung") → DeepSeek
    (nếu bật) → dịch thường. Lỗi/hết lượt thì rơi tiếp. Lỗi thật 08/12/2026: nhánh Claude bị thiếu nên máy chỉ bật Claude thì tên rơi thẳng xuống dịch thường
    (dịch sát chữ tên gốc, "【Mùa 1-4】..." rồi bị cắt cụt ở 100 ký tự)."""
    lines = [c[2] for c in (cues or []) if len(c) > 2][:80]
    for san_sang, viet in ((claude_code.san_sang, compose_meta_claude), (chatgpt_web.van_ban_san_sang, compose_meta_chatgpt),
                           (chat_web.enabled, compose_meta_deepseek)):
        try:
            if not san_sang():
                continue
            t, d, tags = viet(title, description, lines, genre, note, chuoi)
            if t:
                return t, d, tags
        except Exception:
            pass                                    # rơi sang AI sau hoặc dịch thường bên dưới
    goc = _bo_nhan_ngoac(title)
    t, d = _translate_meta_plain(goc, description, genre, note)
    if t == goc:
        t = title                                   # dịch lỗi (giữ nguyên văn): trả ĐÚNG tên gốc để người gọi nhận ra chưa viết lại được, không lưu bản chưa dịch
    return chuoi_phan.cat_gon(_bo_nhan_ngoac(t) if t != title else t, META_TITLE_MAX) or clip_text(t, META_TITLE_MAX), d, []


def _bo_nhan_ngoac(ten: str) -> str:
    """Bỏ các nhãn trong ngoặc 【...】 / 〖...〗 của tên kiểu Trung Quốc ("【第1-4季】", "【中字】"): là nhãn phân loại của người đăng, không phải tên, và tiêu đề
    tiếng Việt (cũng in lên ảnh bìa) không dùng ký hiệu này. Bỏ hết mà không còn chữ thì giữ nguyên."""
    gon = " ".join(re.sub(r"[【〖][^】〗]{0,30}[】〗]", " ", str(ten or "")).split())
    return gon or str(ten or "")


def _goi_y_hashtag(ten: str, mo_ta: str) -> list | None:
    """Gợi ý hashtag khi bước "Viết lại tên, mô tả và hashtag" chưa có (video tiếng Việt giữ tên gốc, bản lưu từ trước khi có hashtag, AI không trả
    hashtag, dịch thường dự phòng). Mọi việc AI nằm ở quy trình (20/11/2026): bước đăng chỉ dùng hashtag đã lưu ở thành phẩm, không gợi ý bù.
    AI chưa bật, lỗi hoặc không gợi ý được thì None (thành phẩm đăng không có hashtag)."""
    try:
        return suggest_hashtags(ten, mo_ta) or None
    except Exception:
        return None


def _translate_meta_plain(title: str, description: str, genre, note) -> tuple:
    """Dịch tên và mô tả sang tiếng Việt (giữ xuống dòng); lỗi dịch thì giữ nguyên văn."""
    pieces, mapping = [title or ""], []
    for ln in (description or "").split("\n"):
        parts = _split_for_translate(ln.strip()) if ln.strip() else []
        mapping.append((len(pieces), len(parts)))
        pieces.extend(parts)
        if len(pieces) > 220:                 # mô tả quá dài thì dịch phần đầu
            break
    out = []
    for i in range(0, len(pieces), 30):
        batch = pieces[i:i + 30]
        try:
            tr = translate_texts(batch, "vi", genre, note)
        except Exception:
            tr = []
        out.extend(((tr[k] or {}).get("text") if k < len(tr) else None) or b for k, b in enumerate(batch))
    desc = "\n".join(" ".join(out[at:at + n]) for at, n in mapping).strip()
    return out[0], desc


def _bao_chu(buoc_truoc: dict | None, chu: str) -> None:
    """Chữ tiến độ CHUNG của video trong lần chạy quy trình (`st["stage"]`) lúc đang chuẩn bị, trước khi có tác vụ lồng tiếng: `_process_item` đặt hàm
    `bao` vào `buoc_truoc`. Trước 17/11/2026 chữ này đứng yên ở "Đang nhận dạng giọng nói và dịch tên..." suốt lúc lấy lời gốc, dò vị trí phụ đề và viết
    lại tên (cả nửa giờ với video 71 phút), và trang Kết quả gắn nó vào thẻ "Viết lại tên" như thể thẻ đó đang treo. Chỉ là hiển thị: lỗi thì bỏ qua."""
    bao = (buoc_truoc or {}).get("bao")
    if bao is not None and chu:
        try:
            bao(str(chu)[:200])
        except Exception:
            pass


class _JobTheoDoi(dict):
    """Tác vụ tạm của MỘT nguồn lấy lời gốc (các hàm `_transcribe_item`, `_read_hard_subs`, `_transcribe_meta` tự dựng nó khi không có tác vụ nào được truyền
    vào): mỗi lần chúng ghi `job["stage"]` hoặc `job["percent"]` thì báo cho `ghi` (ghi vào bước con của nguồn đó: chữ tiến độ thành giai đoạn nhỏ cấp 3,
    phần trăm thành phần trăm của bước con). Không có `ghi` thì chỉ là dict thường."""

    def __init__(self, *args, ghi=None, **kw):
        super().__init__(*args, **kw)
        self._ghi = ghi

    def __setitem__(self, khoa, gia_tri):
        super().__setitem__(khoa, gia_tri)
        if self._ghi is not None and khoa in ("stage", "percent"):
            try:
                self._ghi(khoa, gia_tri)
            except Exception:
                pass                                             # chỉ là sổ ghi nhận cho giao diện, không được làm hỏng việc lấy lời gốc


def _transcribe_item(item_id: str, audio_path: str, lang: str | None, run: dict | None, job: dict | None = None, theo_doi=None) -> tuple:
    """Nhận dạng giọng nói của một mục Kho một lần, lưu lời gốc cạnh video (lần chạy lại dùng bản đã lưu) và trả
    (mã ngôn ngữ, các dòng). `lang` chỉ truyền khi người dùng đã chỉ rõ ngôn ngữ nói; không thì để whisper tự nhận.
    Quy trình theo lịch: đăng ký tác vụ tạm vào run["pre_job"] để nút Huỷ dừng được bước này. Chạy từ tác vụ nhận
    dạng của giao diện thì truyền `job` (tiến độ và nút huỷ của chính tác vụ đó). `theo_doi(khoá, giá trị)`: xem `_JobTheoDoi`."""
    own = job is None
    if own:
        work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
        work.mkdir(parents=True, exist_ok=True)
        job = _JobTheoDoi({"dir": work, "cancel": bool(run and run["cancel"]), "stage": None, "percent": 0.0}, ghi=theo_doi)
        if run is not None:
            run["pre_job"] = job
    t0 = time.time()
    try:
        found, cues = _transcribe(job, audio_path, 0.0, 100.0, lang)
        uoc_tinh.ghi_lan_chay("asr", (lib.get_item(item_id) or {}).get("duration"), time.time() - t0)
    finally:
        if own:
            if run is not None:
                run.pop("pre_job", None)
            shutil.rmtree(job["dir"], ignore_errors=True)
    lib.save_cues(item_id, found, cues, by="asr")
    return found, cues


def _audio_path_of(item: dict) -> str:
    """File dùng để nghe/nhận dạng: file tiếng riêng nếu mục lưu tách hình/tiếng, không thì chính video."""
    path, _ = lib.source_path(item["id"])                        # 404 nếu file đã mất
    return lib.source_path(item["id"], "audio")[0] if item.get("audio_rel") else path


def _transcribe_meta(item: dict, lang: str | None, run: dict | None, job: dict | None = None, theo_doi=None) -> tuple:
    """Lấy lời gốc bằng Meta AI nghe video (đã có bản Meta lưu từ lần trước thì dùng lại; lưu ngay khi xong). Trả (mã ngôn ngữ,
    các dòng, nguồn). Quy trình theo lịch: đăng ký tác vụ tạm vào run["pre_job"] để nút Huỷ dừng được bước này."""
    own = job is None
    if own:
        work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
        work.mkdir(parents=True, exist_ok=True)
        job = _JobTheoDoi({"dir": work, "cancel": bool(run and run["cancel"]), "stage": None, "percent": 0.0}, ghi=theo_doi)
        if run is not None:
            run["pre_job"] = job
    try:
        res = phu_de_meta.run(job, item, lang)
    finally:
        if own:
            if run is not None:
                run.pop("pre_job", None)
            shutil.rmtree(job["dir"], ignore_errors=True)
    return res.get("lang") or lang, res["cues"], res.get("by") or "meta"


def _lay_loi_theo_moc(item: dict, lang: str | None, cach: str, run: dict | None, job: dict | None = None, theo_doi=None) -> tuple:
    """Lời gốc theo mốc phụ đề in trên hình (`moc_phu_de.run`, lưu ngay khi xong): (mã ngôn ngữ, các dòng, nguồn "moc:meta" | "moc:ocr", ghi chú). Ném
    `moc_phu_de.KhongCoPhuDe` khi video không có phụ đề cứng. Quy trình theo lịch: đăng ký tác vụ tạm vào run["pre_job"] để nút Huỷ dừng được bước này."""
    own = job is None
    if own:
        job = _JobTheoDoi({"cancel": bool(run and run["cancel"]), "stage": None, "percent": 0.0}, ghi=theo_doi)
        if run is not None:
            run["pre_job"] = job
    try:
        res = moc_phu_de.run(job, item, lang, cach)
    finally:
        if own and run is not None:
            run.pop("pre_job", None)
    return res.get("lang") or lang, res["cues"], res.get("by") or f"moc:{cach}", res.get("ghi_chu") or ""


def _transcribe_grok(item: dict, lang: str | None, run: dict | None, job: dict | None = None, theo_doi=None) -> tuple:
    """Lấy lời gốc VÀ cảm xúc từng câu bằng cách gửi ÂM THANH cho Grok nghe (`phu_de_grok.run`; đã có bản Grok lưu từ lần trước thì dùng lại, mỗi đoạn nghe xong lưu ngay). Trả
    (mã ngôn ngữ, các dòng, nguồn). Quy trình theo lịch: đăng ký tác vụ tạm vào run["pre_job"] để nút Huỷ dừng được bước này."""
    own = job is None
    if own:
        job = _JobTheoDoi({"cancel": bool(run and run["cancel"]), "stage": None, "percent": 0.0}, ghi=theo_doi)
        if run is not None:
            run["pre_job"] = job
    try:
        res = phu_de_grok.run(job, item, lang)
    finally:
        if own and run is not None:
            run.pop("pre_job", None)
    return res.get("lang") or lang, res["cues"], res.get("by") or "grok"


def _transcribe_qwen(item: dict, lang: str | None, run: dict | None, job: dict | None = None, theo_doi=None) -> tuple:
    """Như `_transcribe_grok` nhưng nghe bằng Qwen (`phu_de_qwen.run`): nơi THAY Grok khi Grok báo hết lượt. Trả (mã ngôn ngữ, các dòng, nguồn)."""
    own = job is None
    if own:
        job = _JobTheoDoi({"cancel": bool(run and run["cancel"]), "stage": None, "percent": 0.0}, ghi=theo_doi)
        if run is not None:
            run["pre_job"] = job
    try:
        res = phu_de_qwen.run(job, item, lang)
    finally:
        if own and run is not None:
            run.pop("pre_job", None)
    return res.get("lang") or lang, res["cues"], res.get("by") or "qwen"


def _read_hard_subs(item: dict, hard: dict, run: dict | None, job: dict | None = None, theo_doi=None, dich_som_cfg: dict | None = None) -> tuple:
    """Lấy lời gốc từ chữ in trên hình bằng DeepSeek (`doc_chu.run_ocr`, lưu lại khi xong). Trả (mã ngôn ngữ, các dòng).
    Quy trình theo lịch: đăng ký tác vụ tạm vào run["pre_job"] để nút Huỷ dừng được bước này.
    `dich_som_cfg` ({"target", "genre", "note", "video"}, xem `dich_som`): có thì các dòng mà hiệu đính đã chốt được dịch nháp SỚM ở luồng nền, trong lúc các đoạn sau còn đang
    hiệu đính; hiệu đính xong thì chờ bộ dịch làm nốt rồi mới trả lời gốc, để tác vụ lồng tiếng dùng lại phần đã dịch. Tắt mặc định (`DUB_DICH_SOM`)."""
    own = job is None
    if own:
        job = _JobTheoDoi({"cancel": bool(run and run["cancel"]), "stage": None, "percent": 0.0}, ghi=theo_doi)
        if run is not None:
            run["pre_job"] = job
    try:
        res = doc_chu.run_ocr(job, item, hard["pos"], hard["lang"])
        lang, cues = res.get("lang") or hard["lang"], res["cues"]
        if res.get("by") != "saved" and cues:                    # bản đã lưu thì đã hiệu đính từ lần trước
            def stage(text: str, fraction: float) -> None:
                job["stage"], job["percent"] = text[:1].upper() + text[1:] + "...", 95.0 + 5.0 * fraction
            # Làm đến đâu lưu đến đó: mỗi lô hiệu đính xong là lưu ngay (theo mã của đúng thứ gửi đi), nên bị cắt ngang thì lần sau chỉ hiệu đính tiếp các lô còn lại
            ma_muc, khoa_hd = item.get("id"), f"{item.get('size')}|{hard['pos']}|{lang or ''}"
            nho = {"doc": lambda: lib.get_checkpoint(ma_muc, "hieu_dinh", khoa_hd),
                   "ghi": lambda d: lib.save_checkpoint(ma_muc, "hieu_dinh", khoa_hd, d)} if ma_muc else None
            som = None
            if dich_som_cfg and ma_muc:
                ten_ck = dich_som.ten_diem_dung(dich_som_cfg["target"])
                som = dich_som.bat_dau(dich_som_cfg, len(cues), {"doc": lambda khoa: lib.get_checkpoint(ma_muc, ten_ck, khoa),
                                                              "ghi": lambda khoa, d: lib.save_checkpoint(ma_muc, ten_ck, khoa, d)}, lambda: _kiem_tra_huy(job))
            try:
                cues, _ = hieu_dinh.proofread(cues, lang, lambda: _kiem_tra_huy(job), stage, **({"nho": nho} if nho else {}), **({"on_stable": som.them} if som else {}))
                if som is not None:                              # đủ lời: bộ dịch làm nốt phần còn lại (chờ có hạn) để bước dịch chính đọc được bản nháp đầy đủ
                    stage("đang dịch nháp nốt phần còn lại", 1.0)
                    som.xong([c[2] for c in cues])
                    som.cho()
            finally:
                if som is not None:
                    som.dung()                                   # lỗi hay huỷ giữa chừng: bộ dịch nền không được chạy tiếp
            if not res.get("failed"):                            # lưu bản đã sửa thay bản OCR thô (đọc thiếu thì run_ocr cũng không lưu)
                lib.save_cues(item["id"], lang, cues, by=f"ocr:{hard['pos']}")
                lib.clear_checkpoint(item["id"], "hieu_dinh")
    finally:
        if own and run is not None:
            run.pop("pre_job", None)
    return lang, cues


OUTRO_CUE_LE = 0.6              # dòng lời bắt đầu trong chừng này giây trước điểm cắt đoạn kết là chữ của thẻ kênh (OCR lệch tới nửa giây): bỏ

OCR_MIN_COVERAGE = 0.05         # chữ đọc được phủ ít hơn tỉ lệ này thời lượng thì coi là không đáng tin (sai vị trí, không có phụ đề cứng)
OCR_COVERAGE_FROM = 60          # video ngắn hơn (giây) thì không kiểm độ phủ


def hard_plan(item: dict, form_on: bool = False, form_pos: str | None = None, form_lang: str | None = None,
              lang_hint: str | None = None) -> dict | None:
    """Có đọc chữ in trên hình để lấy lời gốc không: {"pos", "lang"} nếu form tick "có phụ đề in trên hình" hoặc video có thông số
    đó trong Kho (nơi DUY NHẤT quyết định, nút chạy tay và quy trình theo lịch cùng dùng); None nếu không. Vị trí: thông số riêng
    của video, rồi form, rồi dưới. Ngôn ngữ chữ: form, rồi thông số của video, rồi gợi ý (ngôn ngữ nói)."""
    if not (form_on or item.get("hard_subs")):
        return None
    lang = (form_lang or item.get("hard_sub_lang") or lang_hint or "").split("-")[0]
    return {"pos": item.get("hard_sub_pos") or form_pos or "auto", "lang": lang or None}


def _ocr_covers_too_little(cues: list, item: dict) -> bool:
    dur = float(item.get("duration") or 0)
    return dur >= OCR_COVERAGE_FROM and sum(c[1] for c in cues) < dur * OCR_MIN_COVERAGE


def _cung_cac_dong(a: list, b: list) -> bool:
    """Hai danh sách lời gốc là một (so như khi lưu: mốc làm tròn 2 chữ số)."""
    def k(ds):
        return [(round(float(c[0]), 2), round(float(c[1]), 2), str(c[2])) for c in ds]
    try:
        return k(a) == k(b)
    except (TypeError, ValueError, IndexError):
        return False


def gather_cues(item: dict, lang_hint: str | None, run: dict | None = None, job: dict | None = None,
                force_asr: bool = False, hard: dict | None = None, ghi: dict | None = None, dich_som_cfg: dict | None = None) -> tuple:
    """Như `_gather_cues_goc` (thứ tự các nguồn xem ở đó), rồi GỘP câu lặp liền nhau (`cau_lap.gop_cau_lap`, 25/11/2026: "các câu bình thường không được
    lặp lại cạnh nhau", trừ cảm thán) cho MỌI nguồn, kể cả bản đã lưu từ trước. Có gộp thì lưu đè bản đã lưu (khi nó chính là các dòng vừa lấy) để lời
    gốc đã lưu, bản dịch và lồng tiếng cùng một danh sách dòng; ghi bước con `src:gop`."""
    cues, lang, by = _gather_cues_goc(item, lang_hint, run, job, force_asr, hard, ghi, dich_som_cfg)
    if not cues:
        return cues, lang, by
    gon, bo = cau_lap.gop_cau_lap(cues)
    if not bo:
        return cues, lang, by
    try:
        da_luu = lib.get_cues(item["id"])
        if da_luu and _cung_cac_dong(da_luu[1], cues):
            lib.save_cues(item["id"], da_luu[0], gon)          # giữ nguồn (`by`) và nhãn cảm xúc đã ghi
    except Exception:
        pass                                                   # lưu hỏng chỉ làm lần sau gộp lại, không làm hỏng việc đang chạy
    if ghi is not None:
        long_tieng._ghi_buoc(ghi, "src:gop", "Gộp câu lặp liền nhau", status="done",
                             detail=f"Gộp {bo} dòng lặp lại liền nhau (một câu bị cắt thành nhiều dòng): {len(cues)} → {len(gon)} dòng")
    return gon, lang, by


def _gather_cues_goc(item: dict, lang_hint: str | None, run: dict | None = None, job: dict | None = None,
                     force_asr: bool = False, hard: dict | None = None, ghi: dict | None = None, dich_som_cfg: dict | None = None) -> tuple:
    """Lời gốc của một mục Kho: (các dòng, mã ngôn ngữ, nguồn) hoặc (None, None, None) nếu không có cách nào.
    Thứ tự: bản đã lưu từ lần trước ("saved") → phụ đề YouTube ("subtitles") → chữ in trên hình ("ocr", chỉ khi người dùng BẬT đọc chữ bằng
    AI (`nguon_loi_goc.ocr_ai_bat`, MẶC ĐỊNH TẮT từ 13/11/2026) VÀ video có phụ đề cứng, `hard` = {"pos", "lang"}, qua Grok/DeepSeek) → NGHE, theo
    thứ tự (người dùng 14/11/2026): Meta AI nghe bản nhẹ hình đen + giọng ("meta", ĐỨNG ĐẦU, `meta_nghe_bat`, cần đăng nhập, không giới hạn thời lượng) → Grok
    ("grok", `grok_nghe_bat`, cần đăng nhập, trả cả cảm xúc từng câu: xem `phu_de_grok`) → Qwen ("qwen", công tắc RIÊNG `qwen_nghe_bat`) → nhận dạng giọng nói tại máy ("asr", chỉ khi
    bật WHISPER_ENABLED=1) → DeepSeek đọc chữ in trên hình như NGOẠI LỆ CUỐI ("ocr", `deepseek_cuoi_bat`, chỉ khi video có phụ đề cứng và DeepSeek đã bật).
    Nguồn nào lỗi hoặc không phản hồi thì rơi xuống nguồn sau; không nguồn nào có lời thì nêu lỗi của từng nguồn chứ không nói chung chung.
    force_asr: người dùng muốn luôn nghe lại từ âm thanh, bỏ qua hai nguồn đầu (và không đọc chữ trên hình).
    `ghi` (dict có `steps`, cùng dạng `job` của `long_tieng._ghi_buoc`): ghi MỖI NGUỒN đã thử thành một bước con `src:<nguồn>` (xong / bỏ qua kèm lý do / lỗi,
    kèm thời gian) và chữ tiến độ bên trong nguồn thành giai đoạn nhỏ, để trang Kết quả video thấy lời gốc lấy bằng cách nào và mất bao lâu."""
    def mo(khoa: str, ten: str):
        """Bắt đầu ghi một nguồn; trả hàm `theo_doi(khoá, giá trị)` cho `_JobTheoDoi` (None khi không ghi)."""
        if ghi is None:
            return None
        long_tieng._ghi_buoc(ghi, khoa, ten, status="running")
        _bao_chu(ghi, f"Lấy lời gốc: {ten}...")

        def theo_doi(k: str, v) -> None:
            if k == "stage" and v:
                long_tieng._ghi_buoc(ghi, khoa, detail=str(v))
                _bao_chu(ghi, str(v))
            elif k == "percent" and isinstance(v, (int, float)) and not isinstance(v, bool):
                long_tieng._ghi_buoc(ghi, khoa, percent=max(0, min(100, round(v))))
        return theo_doi

    def dong(khoa: str, trang_thai: str, chi_tiet: str = "") -> None:
        if ghi is not None:
            long_tieng._ghi_buoc(ghi, khoa, status=trang_thai, detail=chi_tiet[:200])

    def _theo(theo_doi) -> dict:
        """Chỉ truyền `theo_doi` khi có ghi nhận: các hàm nguồn (và hàm thay thế trong test) không có ghi nhận thì được gọi đúng như trước."""
        return {"theo_doi": theo_doi} if theo_doi is not None else {}

    if force_asr:
        hard = None
    ly_do_bo_qua = None
    ocr_bat = nguon_loi_goc.ocr_ai_bat()                         # đọc chữ in trên hình bằng AI: MẶC ĐỊNH TẮT (13/11/2026), video có phụ đề cứng cũng lấy lời từ âm thanh
    grok_dang_nhap = grok_web.da_dang_nhap()
    grok_nghi = grok_web.dang_het_luot()                         # Grok vừa báo hết lượt và đang nghỉ: đi thẳng sang Qwen, khỏi tải âm thanh lên Grok rồi mới biết
    grok_bat = nguon_loi_goc.grok_nghe_bat() and grok_dang_nhap and not grok_nghi  # Grok nghe âm thanh lấy lời và cảm xúc: mặc định BẬT, cần Grok đã đăng nhập
    meta_dang_nhap = bool(meta_web.status()["logged_in_at"])
    meta_bat = nguon_loi_goc.meta_nghe_bat() and meta_dang_nhap   # Meta AI nghe bản nhẹ: ĐỨNG ĐẦU các nguồn nghe, mặc định BẬT, nhận cả video dài hơn 1 giờ (người dùng 14/11/2026)
    qwen_bat = nguon_loi_goc.qwen_nghe_bat()                     # Qwen nghe âm thanh: công tắc RIÊNG với Grok (người dùng 14/11/2026: tắt Grok với Qwen để chạy thử Meta AI)
    chuyen_qwen = qwen_bat and qwen_web.san_sang()               # chỉ để GHI CHÚ "chuyển sang Qwen" cho đúng: Qwen tắt hoặc chưa dùng được thì không nói vậy
    sau_meta = "Grok" if nguon_loi_goc.grok_nghe_bat() else ("Qwen" if qwen_bat else None)   # nguồn nghe kế tiếp sau Meta AI, None = Grok và Qwen đều tắt
    if not force_asr:
        mo("src:saved", "Lời gốc đã lưu từ lần chạy trước")
    saved = None if force_asr else lib.get_cues(item["id"])      # lời gốc đã nhận dạng ở lần chạy trước: khỏi nhận dạng lại
    if saved and hard and ocr_bat and lib.cues_by(item["id"]) not in ("ocr", f"ocr:{hard['pos']}"):
        saved = None                                             # lời nghe từ âm thanh: video có phụ đề cứng thì đọc chữ trên hình
        ly_do_bo_qua = "Bản đã lưu là lời nghe từ âm thanh, video có phụ đề in trên hình nên đọc lại từ chữ trên hình"
    if saved:
        lang, cues = saved
        dong("src:saved", "done", f"Dùng bản đã lưu ({len(cues)} dòng, ngôn ngữ {lang or 'không rõ'})")
        return cues, lang, "saved"
    if not force_asr:
        dong("src:saved", "skip", ly_do_bo_qua or "Chưa có bản đã lưu")
    platform, url = item.get("platform") or "", item.get("url") or ""
    if platform == "YouTube" and url and not force_asr:          # phụ đề có sẵn chính xác hơn và nhanh hơn nhận dạng giọng nói
        mo("src:subtitles", "Phụ đề có sẵn của YouTube")
        try:
            src = (lay_phu_de_youtube(url) or {}).get("source") or {}
            if src.get("cues"):
                dong("src:subtitles", "done", f"{len(src['cues'])} dòng, ngôn ngữ {src.get('lang') or 'không rõ'}")
                return src["cues"], src.get("lang"), "subtitles"
            dong("src:subtitles", "skip", "Video không có phụ đề")
        except Exception as e:
            dong("src:subtitles", "skip", f"Không lấy được phụ đề: {_error_text(e)[:120]}")
    ocr_error = None
    doc_duoc_chu = doc_chu.co_the_doc_chu()           # Grok (chính) đã đăng nhập hoặc DeepSeek đã bật
    if hard and not ocr_bat:
        mo("src:ocr", "Đọc chữ in trên hình (Grok / DeepSeek)")
        dong("src:ocr", "skip", "Đọc chữ in trên hình bằng AI đang tắt (bật ở trang AI dịch, tab Lấy lời từ video), lấy lời từ âm thanh")
    elif hard and not doc_duoc_chu:
        mo("src:ocr", "Đọc chữ in trên hình (Grok / DeepSeek)")
        dong("src:ocr", "skip", "Grok chưa đăng nhập và DeepSeek (web chat) chưa bật nên không đọc được chữ trên hình")
    ocr_da_thu = False                                           # đã thử đọc chữ trước khi nghe: DeepSeek ngoại lệ cuối không đọc lại lần nữa
    if hard and ocr_bat and doc_duoc_chu:
        ocr_da_thu = True
        theo_doi = mo("src:ocr", "Đọc chữ in trên hình (Grok / DeepSeek)")
        try:
            lang, cues = _read_hard_subs(item, hard, run, job, **_theo(theo_doi), **({"dich_som_cfg": dich_som_cfg} if dich_som_cfg else {}))
            can_listen = meta_bat or grok_bat or _stt_ready()
            if not (can_listen and _ocr_covers_too_little(cues, item)):   # phủ quá ít: nhiều khả năng sai vị trí hoặc không có phụ đề cứng
                dong("src:ocr", "done", f"{len(cues)} dòng, ngôn ngữ {lang or 'không rõ'}")
                return cues, lang, "ocr"
            dong("src:ocr", "skip", "Chữ đọc được phủ quá ít thời lượng (có thể sai vị trí hoặc không có phụ đề cứng), chuyển sang nghe giọng")
        except Exception as e:
            if (run and run["cancel"]) or (job and job.get("cancel")):
                dong("src:ocr", "error", "Đã huỷ")
                raise                                            # người dùng huỷ: không rơi sang nguồn khác
            ocr_error = _error_text(e)
            dong("src:ocr", "error", ocr_error[:160])
    if nguon_loi_goc.moc_phu_de_bat():                            # 0. video có phụ đề in trên hình: lời theo MỐC của chính phụ đề (người dùng 16/11/2026), trước mọi nguồn nghe
        cach = moc_phu_de.CACH_OCR if (nguon_loi_goc.moc_ocr_bat() or not meta_bat) else moc_phu_de.CACH_META
        theo_doi = mo("src:moc", "Lời theo mốc phụ đề in trên hình (" + ("máy tự đọc chữ" if cach == moc_phu_de.CACH_OCR else "Meta AI điền chữ") + ")")
        try:
            lang_m, cues_m, by_m, ghi_chu = _lay_loi_theo_moc(item, lang_hint, cach, run, job, **_theo(theo_doi))
        except moc_phu_de.KhongCoPhuDe as e:
            dong("src:moc", "skip", f"{e}: lấy lời bằng các nguồn nghe")
        except BaseException as e:
            if (run and run["cancel"]) or (job and job.get("cancel")) or not isinstance(e, Exception):
                dong("src:moc", "error", "Đã huỷ" if isinstance(e, Exception) else _error_text(e)[:160])
                raise                                            # người dùng huỷ: không rơi sang nguồn khác
            dong("src:moc", "error", _error_text(e)[:130] + " → lấy lời bằng các nguồn nghe")
        else:
            dong("src:moc", "done", f"{len(cues_m)} câu ({ghi_chu})" if ghi_chu else f"{len(cues_m)} câu")
            return cues_m, lang_m, by_m
    meta_error = None
    meta_gan_du = None                                            # Meta AI chép GẦN ĐỦ (`phu_de_meta.MetaGanDu`): dự phòng khi các nguồn nghe sau không ra lời

    def dung_meta_gan_du(e, ly_do: str) -> tuple:
        """Lưu và dùng bản gần đủ của Meta AI (người dùng 16/11/2026: "đang chạy mà lỗi làm sao được?"): bước Meta AI đổi từ lỗi sang xong, kèm chỗ thiếu."""
        lang_md = e.lang or lang_hint
        lib.save_cues(item["id"], lang_md, e.cues, by="meta")
        dong("src:meta", "done", f"{len(e.cues)} dòng, gần đủ ({do_phu_loi.mo_ta_gan_du(e.dg)}); {ly_do} nên dùng bản này")
        return e.cues, lang_md, "meta"
    if nguon_loi_goc.meta_nghe_bat():                             # 1. Meta AI nghe bản nhẹ (hình đen + giọng): ĐỨNG ĐẦU
        if not meta_dang_nhap:
            mo("src:meta", "Meta AI nghe (bản nhẹ: hình đen + giọng)")
            dong("src:meta", "skip", "Meta AI chưa đăng nhập (đăng nhập ở trang AI dịch)" + (f", chuyển sang {sau_meta}" if sau_meta else ""))
        else:
            theo_doi = mo("src:meta", "Meta AI nghe (bản nhẹ: hình đen + giọng)")
            try:
                lang, cues, by = _transcribe_meta(item, lang_hint, run, job, **_theo(theo_doi))
            except BaseException as e:
                if (run and run["cancel"]) or (job and job.get("cancel")) or not isinstance(e, Exception):
                    dong("src:meta", "error", "Đã huỷ" if isinstance(e, Exception) else _error_text(e)[:160])
                    raise                                        # người dùng huỷ (hoặc ngắt tiến trình): không rơi sang nguồn khác
                meta_error = _error_text(e)
                if isinstance(e, phu_de_meta.MetaGanDu):
                    if not sau_meta:
                        return dung_meta_gan_du(e, "Grok và Qwen đang tắt")
                    meta_gan_du = e
                    dong("src:meta", "error", f"Gần đủ nhưng {do_phu_loi.mo_ta_gan_du(e.dg)[:100]} → thử {sau_meta} trước, không được thì dùng bản này")
                else:
                    dong("src:meta", "error", meta_error[:130] + (f" → chuyển sang {sau_meta}" if sau_meta else " (Grok và Qwen đang tắt nên không còn nguồn nghe nào khác)"))   # lỗi hoặc không phản hồi: Grok, rồi Qwen (nếu bật)
            else:
                dong("src:meta", "done", f"{len(cues)} dòng, ngôn ngữ {lang or 'không rõ'}" + (", dùng bản Meta AI đã nghe trước đó" if by == "saved" else ""))
                return cues, lang, by
    grok_error = None
    grok_het_luot = False                                         # Grok hết lượt (vừa báo, hoặc đang nghỉ từ lần trước): chỉ để ghi chú, Qwen thử bất kể lý do
    if grok_bat:                                                  # 2. Grok nghe ÂM THANH: lời gốc và cảm xúc từng câu (nhãn lưu cạnh lời, bước Gắn nhãn cảm xúc dùng thẳng)
        theo_doi = mo("src:grok", "Grok nghe âm thanh (lời gốc và cảm xúc)")
        try:
            lang, cues, by = _transcribe_grok(item, lang_hint, run, job, **_theo(theo_doi))
        except BaseException as e:
            if (run and run["cancel"]) or (job and job.get("cancel")) or not isinstance(e, Exception):
                dong("src:grok", "error", "Đã huỷ" if isinstance(e, Exception) else _error_text(e)[:160])
                raise                                            # người dùng huỷ (hoặc ngắt tiến trình): không rơi sang nguồn khác
            grok_error = _error_text(e)
            grok_het_luot = bool(getattr(e, "het_luot", False))
            dong("src:grok", "error", (grok_error[:130] + " → chuyển sang Qwen") if chuyen_qwen else grok_error[:160])   # Grok lỗi (hết lượt, không có lời...): rơi xuống các nguồn nghe sau
        else:
            dong("src:grok", "done", f"{len(cues)} dòng, ngôn ngữ {lang or 'không rõ'}" + (", dùng bản Grok đã nghe trước đó" if by == "saved" else ""))
            return cues, lang, by
    elif nguon_loi_goc.grok_nghe_bat() and not grok_dang_nhap:
        mo("src:grok", "Grok nghe âm thanh (lời gốc và cảm xúc)")
        dong("src:grok", "skip", "Grok chưa đăng nhập (đăng nhập ở trang AI dịch, tab Lấy lời từ video)" + (", chuyển sang Qwen" if chuyen_qwen else ""))
    elif nguon_loi_goc.grok_nghe_bat() and grok_nghi:
        mo("src:grok", "Grok nghe âm thanh (lời gốc và cảm xúc)")
        dong("src:grok", "skip", f"Grok đang hết lượt (nghỉ thêm khoảng {max(1, grok_web.con_lai_het_luot() // 60)} phút)" + (", chuyển sang Qwen" if chuyen_qwen else ""))
        grok_het_luot = True
    qwen_error = None
    if qwen_bat:                                                  # 3. Qwen nghe âm thanh, cùng lời nhờ và cùng cách lưu với Grok: thử khi Meta AI và Grok không cho ra lời (lỗi, chưa đăng nhập, hết lượt)
        theo_doi = mo("src:qwen", "Qwen nghe âm thanh (khi Meta AI và Grok không dùng được)")
        if not qwen_web.da_dang_nhap():
            dong("src:qwen", "skip", "Qwen chưa đăng nhập (đăng nhập ở trang AI dịch, tab Lấy lời từ video)")
        elif qwen_web.dang_het_luot():
            dong("src:qwen", "skip", f"Qwen đang hết lượt (nghỉ thêm khoảng {max(1, qwen_web.con_lai_het_luot() // 60)} phút)")
        elif qwen_web.dang_hong_tai_len():                        # lần tải file lên gần nhất bị Qwen từ chối ("Upload failed", lỗi AI web #55): khỏi chờ ~60 giây để hỏng lại
            dong("src:qwen", "skip", f"Qwen đang nghỉ gửi file vì lần tải lên gần nhất bị từ chối (nghỉ thêm khoảng {max(1, qwen_web.con_lai_tai_len_hong() // 60)} phút)")
        else:
            try:
                lang, cues, by = _transcribe_qwen(item, lang_hint, run, job, **_theo(theo_doi))
            except BaseException as e:
                if (run and run["cancel"]) or (job and job.get("cancel")) or not isinstance(e, Exception):
                    dong("src:qwen", "error", "Đã huỷ" if isinstance(e, Exception) else _error_text(e)[:160])
                    raise
                qwen_error = _error_text(e)
                dong("src:qwen", "error", qwen_error[:160])      # Qwen cũng lỗi: rơi xuống các nguồn sau
            else:
                dong("src:qwen", "done", f"{len(cues)} dòng, ngôn ngữ {lang or 'không rõ'}" + (", dùng bản AI đã nghe trước đó" if by == "saved" else ""))
                return cues, lang, by
    if meta_gan_du is not None:                                   # Grok / Qwen không ra lời: bản gần đủ của Meta AI tốt hơn báo lỗi (và hơn nhận dạng tại máy hay chỉ đọc chữ trên hình)
        return dung_meta_gan_du(meta_gan_du, "các nguồn nghe sau không ra lời")
    if _stt_ready():                                              # 4. nhận dạng giọng nói tại máy (chỉ khi bật)
        theo_doi = mo("src:asr", "Nhận dạng giọng nói tại máy")
        try:
            lang, cues = _transcribe_item(item["id"], _audio_path_of(item), lang_hint, run, job, **_theo(theo_doi))
        except BaseException as e:
            dong("src:asr", "error", _error_text(e)[:160])
            raise
        dong("src:asr", "done", f"{len(cues)} dòng, ngôn ngữ {lang or 'không rõ'}")
        return cues, lang, "asr"
    if hard and not ocr_da_thu and nguon_loi_goc.deepseek_cuoi_bat() and chat_web.enabled():   # 5. DeepSeek: NGOẠI LỆ cuối (không nghe được, chỉ đọc chữ in trên hình), mọi nguồn nghe đều không ra lời
        theo_doi = mo("src:deepseek", "DeepSeek đọc chữ in trên hình (ngoại lệ cuối)")
        try:
            lang, cues = _read_hard_subs(item, hard, run, job, **_theo(theo_doi), **({"dich_som_cfg": dich_som_cfg} if dich_som_cfg else {}))
        except BaseException as e:
            if (run and run["cancel"]) or (job and job.get("cancel")) or not isinstance(e, Exception):
                dong("src:deepseek", "error", "Đã huỷ" if isinstance(e, Exception) else _error_text(e)[:160])
                raise
            ocr_error = _error_text(e)
            dong("src:deepseek", "error", ocr_error[:160])
        else:
            dong("src:deepseek", "done", f"{len(cues)} dòng, ngôn ngữ {lang or 'không rõ'} (chữ in trên hình, vì mọi nguồn nghe đều không ra lời)")
            return cues, lang, "ocr"
    if meta_error or grok_error or qwen_error:
        phan = ([f"Meta AI không nghe được ({meta_error[:150]})"] if meta_error else []) \
            + ([f"Grok không nghe được âm thanh ({grok_error[:200]})"] if grok_error else []) \
            + ([f"Qwen cũng lỗi ({qwen_error[:120]})" if (meta_error or grok_error) else f"Qwen không nghe được ({qwen_error[:150]})"] if qwen_error else [])
        raise RuntimeError(", ".join(phan) + (f" và không đọc được chữ in trên hình ({ocr_error[:120]})" if ocr_error else "")
                           + " và không có cách nghe giọng thay thế.")
    if ocr_error:
        raise RuntimeError(f"Không đọc được chữ in trên hình ({ocr_error[:200]}) và không có cách nghe giọng thay thế.")
    return None, None, None


def _speaker_gender(item: dict, audio_path: str, cues: list, opts: WorkflowOptions) -> tuple:
    """(giới tính chọn giọng đọc, giọng riêng theo ngôn ngữ, thông tin cho giao diện). Không bật auto_gender thì giữ lựa chọn của
    người dùng. Bật thì nghe giọng người nói trong video gốc (`nhan_dien_gioi_tinh`, kết quả lưu cạnh mục Kho theo băm của lời gốc);
    không đoán được (nhạc, F0 sát ngưỡng) thì rơi về `opts.gender` và nói rõ lý do."""
    if not opts.auto_gender:
        return opts.gender, opts.voices, None
    key = hashlib.sha1(json.dumps([item.get("size"), [[c[0], c[1]] for c in cues]]).encode("utf-8")).hexdigest()
    found = lib.get_gender(item["id"], key)
    cached = found is not None
    if found is None:
        found = nhan_dien_gioi_tinh.nhan_dien(audio_path, cues, item.get("duration"))
        lib.save_gender(item["id"], key, found)
    used = found["gender"] or opts.gender
    # `voices` được chọn cho giới tính `opts.gender`; đổi giới tính thì dùng giọng riêng của giới tính mới (không có thì để server chọn mặc định)
    voices = opts.voices if used == opts.gender and not opts.voices_by else (opts.voices_by or {}).get(used)
    info = {"detected": found["gender"], "used": used, "f0": found["f0"], "sure": bool(found["sure"]), "cached": cached}
    return used, voices, info


def _cue_genders(item: dict, audio_path: str, cues: list, opts: WorkflowOptions) -> tuple:
    """(giới tính từng dòng lời gốc hoặc None, thông tin cho giao diện): mỗi dòng đọc bằng giọng đúng giới của người nói dòng đó
    (đo cao độ giọng từng dòng, `nhan_dien_gioi_tinh.gan_nguoi_noi`). Chỉ tách khi cả nam lẫn nữ đều có đủ dòng đo chắc; không thì
    (None, ...) và cả video dùng một giọng như trước. Kết quả lưu cạnh mục Kho theo băm của lời gốc. Không bật auto_gender hay
    multi_voice thì trả (None, None)."""
    if not (opts.auto_gender and opts.multi_voice):
        return None, None
    key = hashlib.sha1(json.dumps([item.get("size"), [[c[0], c[1]] for c in cues]]).encode("utf-8")).hexdigest()
    found = lib.get_speakers(item["id"], key)
    cached = found is not None
    if found is None:
        try:
            found = nhan_dien_gioi_tinh.gan_nguoi_noi(nhan_dien_gioi_tinh.f0_tung_dong(audio_path, cues), cues)
        except Exception:
            found = {"genders": [None] * len(cues), "split": False, "counts": {"Female": 0, "Male": 0}}
        lib.save_speakers(item["id"], key, found)
    genders = found["genders"] if found["split"] and len(found["genders"]) == len(cues) else None
    return genders, {"split": bool(genders), "counts": found["counts"], "cached": cached}


def effective_options(item: dict, opts: WorkflowOptions) -> WorkflowOptions:
    """Tuỳ chọn thật sự áp dụng cho MỘT video: tuỳ chọn của form / quy trình theo lịch, rồi param riêng của video trong Kho đè lên
    (giọng đọc `gender`, thể loại `genre`, phụ đề in trên hình). Param riêng không có thì giữ nguyên theo form. Mọi nơi tính chữ ký
    công đoạn hay dựng yêu cầu đều đi qua đây, nên trạng thái "cần làm lại" luôn khớp với thứ video thật sự được chạy."""
    patch: dict = {}
    pick = item.get("gender")
    if pick == "auto":
        patch["auto_gender"] = True
    elif pick in ("Female", "Male"):
        patch["auto_gender"] = False
        patch["gender"] = pick
        # `voices` là giọng của giới tính ở form; đổi giới tính thì lấy giọng riêng của giới tính mới (không có thì server chọn mặc định)
        patch["voices"] = opts.voices if pick == opts.gender else (opts.voices_by or {}).get(pick)
    if item.get("genre"):
        patch["genre"] = item["genre"]
    if item.get("hard_subs"):
        patch["hard_subs"] = True
        patch["hard_sub_lang"] = opts.hard_sub_lang or item.get("hard_sub_lang")
    if item.get("track_regions") and opts.auto_edit:
        # Vùng che theo vật thể đã lưu riêng cho video (tab Chỉnh sửa) ghép vào vùng che của chỉnh sửa tự động; chỉ khi quy trình BẬT chỉnh sửa tự động (không tự bật).
        # Vùng riêng của video đứng trước (quan trọng hơn), tổng tối đa AutoEdit.regions = 6. Vì đi qua đây nên chữ ký công đoạn và khoá bản chỉnh sửa đã lưu đổi theo.
        try:
            rieng = [EditRegion(**r) for r in item["track_regions"]]
        except Exception:                                        # dữ liệu cũ sai dạng: bỏ qua, không làm hỏng việc chạy
            rieng = []
        if rieng:
            patch["auto_edit"] = opts.auto_edit.model_copy(update={"regions": (rieng + list(opts.auto_edit.regions))[:6]})
    return opts.model_copy(update=patch) if patch else opts


def signature_options(item: dict, opts: WorkflowOptions) -> dict:
    """Tuỳ chọn dạng dict để tính chữ ký công đoạn: như `effective_options` và thêm ngôn ngữ nói đã đặt riêng cho video
    (nó đổi kết quả của bước lời gốc nhưng không đi qua `opts.src_lang`, để giao diện còn phân biệt "bạn chọn" với "thông số của video")."""
    out = effective_options(item, opts).model_dump()
    if not out.get("src_lang"):
        lang, by = lib.src_lang_of(item)
        out["src_lang"] = lang if by == "set" else None
    return out


def _build_request(item: dict, opts: WorkflowOptions, run: dict | None = None, cues: list | None = None,
                   cues_lang: str | None = None, cues_by: str | None = None, buoc_truoc: dict | None = None) -> tuple:
    """Dựng yêu cầu tác vụ lồng tiếng cho một mục Kho. Là NƠI DUY NHẤT quyết định ngôn ngữ nguồn, bỏ tiếng gốc, danh sách
    ngôn ngữ đích, tên/mô tả tiếng Việt; quy trình theo lịch và nút chạy tay ở tab Quy trình cùng dùng hàm này.
    `cues` (kèm cues_lang, cues_by = nguồn của chúng) là lời gốc người gọi đã có (ví dụ đã duyệt); không có thì tự lấy.
    `buoc_truoc` (dict có `steps`): nơi ghi các bước con của việc lấy lời gốc (xem `gather_cues`), vì việc đó chạy TRƯỚC khi tác vụ lồng tiếng được tạo."""
    opts = effective_options(item, opts)                         # param riêng của video đè lên form
    audio_path = _audio_path_of(item)
    split = bool(item.get("audio_rel"))
    platform, url = item.get("platform") or "", item.get("url") or ""
    title, desc = item.get("title") or "", item.get("description") or ""
    item_lang, item_by = lib.src_lang_of(item)                   # ngôn ngữ nói gắn với video trong Kho
    set_lang = item_lang if item_by == "set" else None           # đặt riêng cho video này
    plat_lang = item_lang if item_by == "platform" else None     # mặc định theo nền tảng (chỉ khi không có bằng chứng nào khác)
    pref = opts.src_lang or item_lang                            # gợi ý cho bước nhận dạng giọng nói

    hard = hard_plan(item, bool(opts.hard_subs), None, opts.hard_sub_lang, pref)   # có phụ đề in trên hình: lời gốc lấy từ chữ đó (DeepSeek)
    if cues:
        src_lang, by = cues_lang, cues_by
    else:
        # Dịch nháp sớm (N1): tham số PHẢI giống bước dịch chính trong `long_tieng._work` (ngôn ngữ đích tiếng Việt, thể loại, ghi chú, và phần giới thiệu video lấy từ tên + mô tả
        # gốc), nếu không khoá lô không khớp và phần dịch sớm bị bỏ phí (không sai, chỉ phí). Chỉ khi quy trình có dịch ra tiếng Việt.
        cfg_som = {"target": DUB_LANGS["vi"][0], "genre": opts.genre, "note": opts.style_note, "video": video_context(title, desc)} if (dich_som.DICH_SOM and "vi" in opts.langs) else None
        cues, src_lang, by = gather_cues(item, pref, run, hard=hard, **({"ghi": buoc_truoc} if buoc_truoc is not None else {}), **({"dich_som_cfg": cfg_som} if cfg_som else {}))
    asr_lang = src_lang if by in ("saved", "asr") else None      # ngôn ngữ nghe được từ chính âm thanh
    det = None
    if opts.src_lang:                                            # người dùng đã chỉ rõ ngôn ngữ nói của video gốc
        det = {"lang": opts.src_lang.split("-")[0], "by": "bạn chọn"}
    elif set_lang:                                               # ngôn ngữ đã đặt cho video trong Kho: dùng luôn, không phân tích lại
        det = {"lang": set_lang.split("-")[0], "by": "thông số của video"}
    elif asr_lang:
        det = {"lang": asr_lang.split("-")[0], "by": "âm thanh"}
    elif by in ("meta", "grok", "qwen") and src_lang:                    # lời do Meta AI / Grok nghe từ video: ngôn ngữ bạn chọn hoặc nền tảng, không nghe lại
        det = {"lang": src_lang.split("-")[0], "by": "Meta AI" if by == "meta" else "Grok nghe âm thanh"}
    elif (by == "ocr" or str(by).startswith("moc:")) and src_lang:   # lời lấy từ chữ in trên hình (hoặc theo mốc của nó): ngôn ngữ của chữ, không nghe âm thanh
        det = {"lang": src_lang.split("-")[0], "by": "chữ trên hình"}
    elif plat_lang:                                              # không có bằng chứng từ lời/âm thanh: theo nền tảng
        det = {"lang": plat_lang, "by": "mặc định theo nền tảng"}
    elif cues and (_stt_ready() or chatgpt_web.van_ban_san_sang() or chat_web.enabled()):   # có lời nhưng chưa biết ngôn ngữ nói
        try:
            g = guess_language([c[2] for c in cues if len(c) > 2])   # cue = [mốc, thời lượng, chữ]; AI chat đọc vài dòng đầu: nhanh
            if g:
                det = {"lang": g, "by": ("ChatGPT" if chatgpt_web.van_ban_san_sang() else "DeepSeek") + " (đọc lời)"}
        except Exception:
            pass
        if not det and _stt_ready():                             # DeepSeek không dùng được: nghe 30 giây đầu
            try:
                d = _detect_language(audio_path)
                if d.get("lang"):
                    det = {"lang": d["lang"].split("-")[0], "by": "âm thanh", "p": d.get("p")}
            except Exception:
                pass
    if not det and src_lang:
        det = {"lang": src_lang.split("-")[0], "by": "phụ đề"}
    cut_end = None
    if opts.cut_outro and platform == "Bilibili" and opts.render and cues:   # thẻ kênh cuối video Bilibili: cắt luôn video, tiếng và lời của nó
        _bao_chu(buoc_truoc, "Đang tìm thẻ kênh ở cuối video Bilibili để cắt bỏ...")
        try:
            cut_end = doan_ket.tim_diem_cat(lib.source_path(item["id"])[0], float(item.get("duration") or 0))
        except Exception:
            cut_end = None
        if cut_end:
            cues = [[c[0], min(float(c[1]), cut_end - float(c[0])), *c[2:]] for c in cues if float(c[0]) < cut_end - OUTRO_CUE_LE]
    hard_subs = bool(opts.hard_subs or item.get("hard_subs"))        # tuỳ chọn ở form hoặc thông số của video trong Kho
    hard_sub_lang = opts.hard_sub_lang or item.get("hard_sub_lang")
    cover = opts.cover if (hard_subs and opts.render) else None
    cover_auto = False
    if cover is not None and cover.auto:                         # dò vị trí phụ đề từng lúc (đã lưu từ lần đọc chữ, hoặc quét video ngay)
        job = {"cancel": bool(run and run["cancel"])}
        if run is not None:
            run["pre_job"] = job
        # Ghi thành MỘT bước con (công đoạn Lời gốc, xem `_buoc_theo_cong_doan`) kèm phần trăm: phải quét cả video nên video dài mất vài phút
        # (71 phút: ~5 phút), trước 17/11/2026 việc này chạy ngầm, giao diện đứng yên ở chữ của bước trước.
        ten_do = "Dò vị trí phụ đề gốc từng lúc (để che khi dựng video)"
        if buoc_truoc is not None:
            long_tieng._ghi_buoc(buoc_truoc, "phu-de-goc", ten_do, status="running", percent=0, detail="Đang quét video tìm chỗ có phụ đề in trên hình")
        _bao_chu(buoc_truoc, "Đang dò vị trí phụ đề gốc từng lúc để che khi dựng video...")

        def tien_do_do(f: float) -> None:
            phan_tram = max(0, min(100, round(f * 100)))
            if buoc_truoc is not None:
                long_tieng._ghi_buoc(buoc_truoc, "phu-de-goc", percent=phan_tram)
            _bao_chu(buoc_truoc, f"Đang dò vị trí phụ đề gốc từng lúc để che khi dựng video: {phan_tram}%")
        loi_do = None
        try:
            windows = che_phu_de.cua_so_cho_muc(item, job, tien_do=tien_do_do)
        except Exception as e:
            if (run and run["cancel"]) or job.get("cancel"):
                if buoc_truoc is not None:
                    long_tieng._ghi_buoc(buoc_truoc, "phu-de-goc", status="error", detail="Đã huỷ")
                raise
            windows, loi_do = None, _error_text(e)               # không dò được: che bằng dải cố định như trước
        finally:
            if run is not None:
                run.pop("pre_job", None)
        if buoc_truoc is not None:
            long_tieng._ghi_buoc(buoc_truoc, "phu-de-goc", status="done", percent=100, detail=(
                f"{len(windows)} đoạn che theo vị trí phụ đề từng lúc" if windows else
                "Không dò được vị trí phụ đề: che bằng dải cố định ở đáy khung" + (f" ({loi_do[:100]})" if loi_do else "")))
        cover = cover.model_copy(update={"windows": windows})
        cover_auto = bool(windows)
    if not det:
        g = _guess_lang(f"{title} {desc}")
        if g:
            det = {"lang": g, "by": "tiêu đề/mô tả (chỉ là ước đoán)"}
    if not cues:
        raise RuntimeError(NO_CUES_MESSAGE)

    known = det["lang"] if det else None
    is_vi = known == "vi"
    # Video tiếng Trung (hoặc không rõ nhưng đến từ nền tảng Trung Quốc): bỏ tiếng gốc, thay bằng tiếng Việt
    drop_orig = known in ("zh", "yue") if known else platform in CN_PLATFORMS
    meta_cached = False
    hashtags = None                                          # None = chưa gợi ý (video tiếng Việt không qua bước viết tên): gợi ý bù ngay trong bước này, bên dưới
    mkey = None                                              # khoá bộ nhớ đệm tên/mô tả (chỉ video không phải tiếng Việt)
    t_meta = time.time()
    buoc_meta = None                                         # bước con "meta" ghi RUNNING ngay (trang Kết quả thấy thẻ Viết lại tên đang chạy THẬT), xong thì cập nhật tại chỗ
    co_tag = opts.hashtags is not False                      # quy trình tắt hashtag: không gợi ý bù, thành phẩm đăng không kèm hashtag
    ten_buoc = "Viết lại tên, mô tả và hashtag" if co_tag else "Viết lại tên và mô tả"
    if buoc_truoc is not None:
        buoc_meta = {"key": "meta", "name": ten_buoc, "status": "running", "detail": "", "started": t_meta, "seconds": None}
        buoc_truoc.setdefault("steps", []).append(buoc_meta)
    if not is_vi:
        _bao_chu(buoc_truoc, f"Đang {ten_buoc[0].lower()}{ten_buoc[1:]}...")
    if is_vi:
        title_vi, desc_vi = title, desc
    else:
        said = [c[2] for c in cues if len(c) > 2][:80]       # lời thoại cũng là đầu vào của tên/mô tả nên nằm trong khoá lưu
        mkey = hashlib.sha1(json.dumps(["v5", title, desc, opts.genre, opts.style_note, said], ensure_ascii=False).encode("utf-8")).hexdigest()   # v5: công thức tên 08/12/2026 (v4: văn phong truyện audio)
        cached = lib.get_meta_vi(item["id"], mkey)           # đã dịch tên/mô tả ở lần chạy trước: dùng lại
        if cached:
            (title_vi, desc_vi), meta_cached = cached, True
            title_vi = chuoi_phan.dua_phan_xuong_cuoi(title_vi)   # bản lưu kiểu cũ ("Phần N - <tên>", "<tên> - Phần N"): đổi sang "<tên> (Phần N)"
            title_vi = _ten_nho_bilibili(item, title_vi)
            _nho_chuoi(item, title, title_vi)
            hashtags = lib.get_meta_tags(item["id"], mkey)   # bản lưu từ trước khi có hashtag thì None
        else:
            try:
                title_vi, desc_vi, hashtags = _ten_theo_chuoi(item, title, desc, opts.genre, opts.style_note, cues)
            except BaseException as e:
                if buoc_meta is not None:                    # không để bước con nằm "đang chạy" mãi
                    buoc_meta.update(status="error", detail=_error_text(e)[:200], seconds=round(time.time() - t_meta, 1))
                raise
            if title and title_vi and title_vi != title:     # dịch được thật (không rơi về nguyên văn do lỗi dịch) thì lưu
                lib.save_meta_vi(item["id"], mkey, title_vi, desc_vi, hashtags or None)
            hashtags = hashtags or None                      # rỗng = AI không trả hashtag: coi như chưa gợi ý, gợi ý bù ngay bên dưới
    if not co_tag:
        hashtags = None                                      # hashtag AI trả kèm tên vẫn nằm trong bộ nhớ đệm (`meta_vi`) cho lúc bật lại, nhưng không gắn vào thành phẩm
    elif not hashtags:                                       # bước đăng (tầng Studio) không gọi AI nên hashtag phải có từ đây
        _bao_chu(buoc_truoc, "Đang gợi ý hashtag...")
        hashtags = _goi_y_hashtag(title_vi, desc_vi)
        if hashtags and mkey and lib.get_meta_vi(item["id"], mkey):    # có bản lưu tên/mô tả: lưu kèm hashtag để lần chạy lại khỏi hỏi AI
            lib.save_meta_vi(item["id"], mkey, title_vi, desc_vi, hashtags)
    if buoc_meta is not None:                               # công đoạn `meta` (bước độc lập, 16/11/2026): trang Kết quả video thấy tên cũ → tên mới
        ct = ("Video đã là tiếng Việt: giữ tên và mô tả gốc" if is_vi else
              (f"Dùng lại bản đã viết · «{title_vi}»" if meta_cached else f"«{title}» → «{title_vi}»"))[:200]
        buoc_meta.update(status="done", detail=ct, seconds=round(time.time() - t_meta, 1))
    base = lib._slug(title_vi, 120, "") or lib._slug(title, 120, "") or "video"

    langs = list(dict.fromkeys(opts.langs))
    if is_vi:
        targets = list(langs)
    else:
        rest = [l for l in langs if l != "vi"]
        targets = ["vi", *rest] if drop_orig or "vi" in langs else rest
    def_lang = None
    if is_vi and not opts.vi_keep:       # video tiếng Việt mà không giữ tiếng gốc: một ngôn ngữ lồng làm tiếng mặc định
        def_lang = opts.vi_default or next((l for l in targets if l != "vi"), None)
        if def_lang and def_lang not in targets:
            targets.insert(0, def_lang)

    gender, voices, gender_info = _speaker_gender(item, audio_path, cues, opts)
    cue_genders, speakers_info = _cue_genders(item, audio_path, cues, opts)
    info = {"det": det, "dropOrig": drop_orig, "isVi": is_vi, "platform": platform, "title": title, "titleVi": title_vi,
            "descOrig": desc, "descVi": desc_vi, "hashtags": hashtags, "base": base, "url": url, "libId": item["id"], "libSplit": split,
            "defLang": def_lang, "hardSubs": hard_subs, "hardSubLang": hard_sub_lang,
            "coverSubs": bool(cover), "coverAuto": cover_auto, "cutOutro": round(float(item.get("duration") or 0) - cut_end, 2) if cut_end else None, "metaCached": meta_cached, "gender": gender_info, "speakers": speakers_info}
    v = EditSource(kind="library", ref=item["id"])
    req = DubJob(
        video=v, audio=EditSource(kind="library", ref=item["id"], track="audio") if split else None,
        cues=cues, src_lang=src_lang or known, langs=targets, gender=gender, voices=voices, rate=opts.rate,
        cue_genders=cue_genders, voices_by=opts.voices_by if cue_genders else None, cut_end=cut_end, emotion=True,
        keep_original=not drop_orig, make_zip=True, srt_facebook=opts.srt_facebook, render=opts.render,
        default_lang=def_lang, export_srt=opts.export_srt, burn_subs=opts.render and opts.burn_subs, sub_credit=opts.sub_credit if opts.render else None, cover_subs=cover,
        auto_edit=opts.auto_edit if opts.render else None,
        sub_style=opts.sub_style, genre=opts.genre, style_note=opts.style_note, orig_volume=opts.orig_volume,
        duck=opts.duck, duration=item.get("duration"), name=base, meta=info,
    )
    return req, info


def _error_text(e: Exception) -> str:
    return str(e.detail) if isinstance(e, HTTPException) else str(e)


def _rewrite_meta(item: dict, opts: WorkflowOptions, st: dict) -> tuple:
    """Bước "Viết lại tên và mô tả để đăng" của chế độ giữ video gốc: cùng hàm (`_translate_meta`) và cùng bộ nhớ đệm (`meta_vi`) với bước dịch
    tên/mô tả của quy trình lồng tiếng, nhưng không có lời thoại làm đầu vào. Trả (tên, mô tả, hashtag hoặc None). Ghi `st["meta"]`: done (đã
    viết lại), same (không đổi: DeepSeek chưa bật và văn bản đã là tiếng Việt) hoặc error (giữ tên và mô tả gốc, lý do ở `st["meta_error"]`).
    Lỗi không làm hỏng việc lưu video."""
    title, desc = item.get("title") or "video", item.get("description") or ""
    st.update(meta="running", stage="Đang viết lại tên và mô tả...")
    try:
        mkey = hashlib.sha1(json.dumps(["v5", title, desc, opts.genre, opts.style_note, []], ensure_ascii=False).encode("utf-8")).hexdigest()   # v5: công thức tên 08/12/2026 (v4: văn phong truyện audio)
        cached = lib.get_meta_vi(item["id"], mkey)           # đã viết lại ở lần chạy trước: dùng lại, không tốn lượt DeepSeek
        if cached:
            (new_title, new_desc), tags = cached, lib.get_meta_tags(item["id"], mkey)
            new_title = chuoi_phan.dua_phan_xuong_cuoi(new_title)   # bản lưu kiểu cũ ("Phần N - <tên>", "<tên> - Phần N"): đổi sang "<tên> (Phần N)"
            new_title = _ten_nho_bilibili(item, new_title)
            _nho_chuoi(item, title, new_title)
        else:
            new_title, new_desc, tags = _ten_theo_chuoi(item, title, desc, opts.genre, opts.style_note)
            if title and new_title and new_title != title:   # viết lại được thật (không rơi về nguyên văn do lỗi) thì lưu
                lib.save_meta_vi(item["id"], mkey, new_title, new_desc, tags or None)
    except Exception as e:
        st.update(meta="error", meta_error=_error_text(e)[:200] or "Không viết lại được")
        return title, desc, None
    new_title, new_desc = new_title or title, new_desc or desc
    if opts.hashtags is False:                               # quy trình tắt hashtag: không gợi ý bù, thành phẩm đăng không kèm hashtag
        tags = None
    elif not tags:                                           # AI không trả hashtag hoặc bản lưu cũ chưa có: gợi ý bù ở đây, bước đăng không gọi AI
        st["stage"] = "Đang gợi ý hashtag..."
        tags = _goi_y_hashtag(new_title, new_desc)
        if tags and lib.get_meta_vi(item["id"], mkey):
            lib.save_meta_vi(item["id"], mkey, new_title, new_desc, tags)
    st.update(meta="done" if (new_title, new_desc) != (title, desc) else "same", meta_title=new_title)
    return new_title, new_desc, tags or None


def lay_anh_bia_goc_cua_muc(muc_id: str, nguon_id: str | None = None) -> tuple:
    """Bước "lấy ảnh bìa gốc của video gốc" cho thành phẩm/mục `muc_id`: (đường dẫn ảnh hoặc None, lý do không dùng được). `nguon_id`: mục video gốc (mặc định:
    video nguồn của thành phẩm, mục thường thì chính nó). Ảnh khác hướng với video (ảnh ngang của video dọc) thì không dùng làm nền cho AI."""
    prod = lib.get_item(muc_id)
    if not prod:
        return None, "không tìm thấy mục trong Kho"
    if nguon_id is None and isinstance(prod.get("product"), dict):
        nguon_id = prod["product"].get("source_id")
    src = lib.get_item(nguon_id) if nguon_id else prod
    return lam_moi_thumbnail.lay_anh_bia_goc(src, prod.get("width"), prod.get("height"))


LY_DO_CHUA_BAT_GEMINI = lam_moi_thumbnail.LY_DO_KHONG_CO_AI       # tên cũ giữ lại; nay là "chưa có AI nào" (Gemini chính, Meta AI phụ)


def tao_anh_bia_moi(muc_id: str, ai: bool = True, tieu_de: str | None = None, nguon_id: str | None = None, anh_goc: tuple | None = None, kieu: str | None = None,
                    luu_vao: Path | None = None, khung_ra: tuple | None = None, khi_chua_dat: str = "chan") -> dict:
    """Tạo ảnh bìa MỚI cho mục Kho `muc_id` rồi lưu cạnh file thành `<tên>.vi.jpg` (ô `thumb_vi_rel`, thay ảnh bìa tiếng Việt đang có); chữ trên ảnh do AI viết lại,
    máy không in gì (`anh_bia_moi.tao`). Dùng chung cho quy trình (`_make_new_cover`) và nút "Tạo ảnh bìa mới" ở Kho.
    `nguon_id`: mục để lấy ảnh bìa GỐC làm mốc "khác ảnh cũ" (mặc định: video nguồn của thành phẩm, mục thường thì chính nó). `tieu_de`: tên tiếng Việt MỚI của video (người gọi chỉ truyền khi tên đã được viết lại, không bao giờ truyền
    tên gốc): có thì chữ duy nhất trên ảnh là tiêu đề đó (AI vẽ theo kiểu chữ của `lam_moi_thumbnail`, tự ngắt dòng); không có thì AI tự viết lại chữ sẵn có trên ảnh. Máy không in tên (từ 04/11/2026).
    `anh_goc`: kết quả `lay_anh_bia_goc_cua_muc` nếu người gọi đã làm bước đó (để báo tiến độ riêng); không truyền thì tự làm.
    MỌI thumbnail mới đều do AI tạo (người dùng chốt 04/11/2026: "không tự xử lý"): bước LÀM MỚI THUMBNAIL (`lam_moi_thumbnail`): Gemini làm mới ẢNH BÌA GỐC cho khác
    ảnh gốc và bỏ logo, chữ, tên kênh gốc (không có ảnh bìa gốc dùng được thì làm mới từ khung hình đã chọn) và VIẾT LẠI chữ trên ảnh, bằng MỘT prompt chuẩn (`soan_prompt`). Gemini chưa bật hoặc lỗi (hết hạn mức tạo ảnh,
    treo...) thì chuyển sang Meta AI (phụ, nếu đã đăng nhập); cả hai không được thì ném `LoiAnhBia` và KHÔNG ghi ảnh nào: không có đường dự phòng làm tại máy. Tham số `ai` chỉ còn để giữ chữ ký cũ, luôn coi là True.
    Trả {giay, khac, net, dung_luong, ai, ghi_chu, ai_nen, ai_khac, ai_nguon}; `ai_nguon` = "gemini" | "meta" (AI nào tạo ảnh; Meta AI khi Gemini hết hạn mức/lỗi); `ai_nen` = "anh_goc" | "khung_hinh" (ảnh AI làm mới từ đâu), `ai_khac` = độ khác ảnh gốc
    của ảnh AI so với ảnh gốc; ném `anh_bia_moi.LoiAnhBia` (hoặc HTTPException của Kho) khi không làm được.
    `kieu="nhan_vat"` (11/11/2026): thay vì nhờ AI làm mới ảnh bìa gốc (AI vẽ lại cả nhân vật), tự CẮT 2 đến 3 nhân vật KHÁC NHAU, rõ mặt từ chính video nguồn, ghép thành ảnh thô (`tach_nhan_vat`)
    rồi nhờ AI hài hoà và vẽ chữ nhưng GIỮ NGUYÊN mặt, trang phục (`lam_moi_thumbnail.soan_prompt(kieu="ghep")`). Thiếu mô hình hoặc không có nhân vật dùng được thì `LoiAnhBia`, KHÔNG tự đổi sang kiểu thường. Trả thêm
    `so_nhan_vat`, `giay_nhan_vat`.
    Claude kiểm ảnh (09/12/2026, `kiem_anh_bia`, khi đã bật Claude): `khi_chua_dat` = "chan" (quy trình) thì ảnh vẫn chưa đạt sau khi vẽ lại là LoiAnhBia, KHÔNG
    ghi ảnh; "giu" (nút ở Kho) thì giữ ảnh và nêu lỗi trong `ghi_chu`. Trả thêm `kiem` (kết quả kiểm lần cuối hoặc None), `kiem_lan_dau`, `kiem_mo_ta`."""
    prod = lib.get_item(muc_id)
    if not prod:
        raise anh_bia_moi.LoiAnhBia("Không tìm thấy mục trong Kho.")
    if nguon_id is None and isinstance(prod.get("product"), dict):
        nguon_id = prod["product"].get("source_id")
    src = lib.get_item(nguon_id) if nguon_id else prod
    goc_ai, _ = anh_goc if anh_goc is not None else lay_anh_bia_goc_cua_muc(muc_id, nguon_id)
    if not lam_moi_thumbnail.san_sang():                         # cần Gemini đã bật ở trang AI dịch hoặc Meta AI đã đăng nhập (phụ); không có thì không tạo, không làm tại máy
        raise anh_bia_moi.LoiAnhBia(LY_DO_CHUA_BAT_GEMINI)
    ghi_chu, kq_ai = None, {}

    def ai_fn(khung: Path, dst: Path) -> None:
        them = {"tieu_de": tieu_de} if tieu_de else {}
        # Khổ ảnh bìa = khổ khung hình của THÀNH PHẨM (15/11/2026): `khung` được lấy từ chính file của `muc_id` (đã cắt khung / đổi khung xuất nếu quy trình có),
        # không cắt gì thì là khung của video gốc. Ảnh gửi AI và ảnh AI trả về đều được đưa về đúng khổ này (`lam_moi(khung=...)`).
        from PIL import Image
        kich_thuoc = tuple(khung_ra) if khung_ra else None      # tạo SỚM từ video gốc (chưa có thành phẩm): khổ là khung thành phẩm dự kiến
        try:
            if kich_thuoc is None:
                with Image.open(khung) as k:
                    kich_thuoc = k.size
        except Exception:                                       # không đọc được khung: không dặn khổ (như trước), ảnh vẫn tạo được
            kich_thuoc = None
        if kieu == "nhan_vat":                                  # ảnh thô là ảnh ghép nhân vật cắt từ video NGUỒN (chưa gắn logo/cắt khung của ta), cùng khổ với khung hình đã chọn
            if kich_thuoc is None:
                with Image.open(khung) as k:                    # ghép nhân vật bắt buộc biết cỡ khung: để lỗi đọc ảnh bay ra như trước
                    kich_thuoc = k.size
            muc_nguon = src or prod
            with tempfile.TemporaryDirectory(prefix="ghep-") as t:
                ghep = Path(t) / "ghep.jpg"
                gh = tach_nhan_vat.ghep_tu_video(Path(lib.source_path(muc_nguon["id"])[0]), muc_nguon.get("duration"), ghep, kich_thuoc)
                kq_ai.update(lam_moi_thumbnail.lam_moi(ghep, dst, key=muc_id, anh_goc=goc_ai, kieu="ghep", khung=kich_thuoc, khi_chua_dat=khi_chua_dat, **them), nen="ghep",
                             so_nhan_vat=gh["so_nhan_vat"], giay_nhan_vat=gh["giay"], kho=lam_moi_thumbnail.ti_le_chu(*kich_thuoc))
            return
        nen = goc_ai or khung                                   # ưu tiên làm mới từ ảnh bìa gốc (cắt giữa về khung nếu lệch ít); không dùng được thì từ khung hình đã chọn
        kq_ai.update(lam_moi_thumbnail.lam_moi(nen, dst, key=muc_id, anh_goc=goc_ai, khung=kich_thuoc, khi_chua_dat=khi_chua_dat, **them),
                     nen="anh_goc" if goc_ai else "khung_hinh",
                     kho=lam_moi_thumbnail.ti_le_chu(*kich_thuoc) if kich_thuoc else None)
    video = Path(lib.source_path(muc_id)[0])
    goc = lib._thumb_path(src) if src else None                  # mốc "khác ảnh cũ" khi chọn khung hình (không phụ thuộc hướng ảnh)
    dich = luu_vao or video.with_name(video.stem + ".vi.jpg")    # `luu_vao`: chỉ ghi ảnh ra đó, KHÔNG gắn vào ô ảnh bìa của mục (ảnh tạo sớm ở video gốc)
    # Khung hình chỉ là ẢNH ĐẦU VÀO cho AI khi không có ảnh bìa gốc dùng được; có ảnh gốc (hay kiểu ghép nhân vật, ghép từ video nguồn) thì `ai_fn` chỉ đọc khổ của
    # nó, nên lấy một khung thay vì chọn trong 8 (mỗi khung một lần ffmpeg)
    mot_khung = kieu == "nhan_vat" or goc_ai is not None
    info = anh_bia_moi.tao(video, prod.get("duration"), "", goc, dich, ai=ai_fn, ai_bat_buoc=True, mot_khung=mot_khung)   # tên "" = KHÔNG in tên bằng máy: chữ trên ảnh do AI viết lại (04/11/2026)
    if luu_vao is None:
        lib.set_thumb_vi(muc_id, dich.relative_to(lib.LIBRARY_DIR).as_posix())
    if kq_ai.get("ly_do_doi"):
        ghi_chu = f"Gemini không tạo được ({kq_ai['ly_do_doi'][:140]}) nên dùng Meta AI"
    elif kq_ai.get("con_giong"):
        ghi_chu = f"AI làm mới nhưng ảnh còn giống ảnh gốc (khác {round((kq_ai.get('khac') or 0) * 100)}%)"
    if kq_ai.get("khung_chinh") == "nen_mo":                     # AI trả ảnh sai khổ hẳn: báo để người dùng xem lại ảnh (chữ không bị cắt nhưng có dải nền mờ)
        ghi_chu = (ghi_chu + "; " if ghi_chu else "") + f"AI trả ảnh sai khổ nên đã đặt vừa khung {kq_ai.get('kho') or 'video'} trên nền mờ"
    kiem = kq_ai.get("kiem")
    kiem_mo_ta = kiem_anh_bia.mo_ta(kiem, kq_ai.get("kiem_lan_dau"))
    if kiem and kiem["trang_thai"] != "dat":                     # chưa kiểm được / chưa đạt (chỉ khi giữ ảnh): là lưu ý; đạt thì nằm trong mô tả ảnh (`_mo_ta_anh_bia`)
        ghi_chu = (ghi_chu + "; " if ghi_chu else "") + kiem_mo_ta
    return {**info, "ghi_chu": ghi_chu, "ai_nen": kq_ai.get("nen"), "ai_khac": kq_ai.get("khac"), "ai_nguon": kq_ai.get("nguon"),
            "so_nhan_vat": kq_ai.get("so_nhan_vat"), "giay_nhan_vat": kq_ai.get("giay_nhan_vat"), "kho": kq_ai.get("kho"),
            "khung_chinh": kq_ai.get("khung_chinh"), "kiem": kiem, "kiem_lan_dau": kq_ai.get("kiem_lan_dau"), "kiem_mo_ta": kiem_mo_ta}


def _khoa_anh_bia_moi(tieu_de_anh: str | None, kieu: str | None) -> str:
    """Khoá của ảnh bìa mới do quy trình tạo: ảnh chỉ phụ thuộc video gốc (ảnh lưu ở chính video gốc), TÊN in lên ảnh và kiểu ảnh bìa."""
    return hashlib.sha1(json.dumps([1, tieu_de_anh or "", kieu or ""], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _newcover_xong(source_id: str, opts: WorkflowOptions) -> bool:
    """Công đoạn ảnh bìa mới của video gốc đang `done` theo cấu hình này (chưa bị bấm làm lại, tuỳ chọn ảnh bìa không đổi, tên đã dịch còn nguyên)."""
    item = lib.get_item(source_id)
    if not item:
        return False
    return any(d["key"] == "newcover" and d["state"] == quy_trinh_chuan.DONE
               for d in quy_trinh_chuan.describe(item, signature_options(item, opts)))


def _sai_kho(anh: Path, khung: tuple | None) -> bool:
    """Ảnh `anh` khác khổ khung hình `khung` = (rộng, cao) của thành phẩm (không biết khung hoặc không đọc được ảnh thì coi như đúng khổ)."""
    if not khung or not all(khung):
        return False
    try:
        from PIL import Image
        with Image.open(anh) as a:
            w, h = a.size
        return lam_moi_thumbnail.do_lech_kho(w, h, *khung) > KHO_DUNG_LAI_LECH_TOI_DA
    except Exception:
        return False


KHO_DUNG_LAI_LECH_TOI_DA = 1.03       # ảnh bìa mới đã lưu lệch khổ thành phẩm hơn chừng này lần thì tạo lại (quy trình vừa đổi cắt khung / khung xuất)


def _anh_bia_moi_dung_lai(source_id: str, opts: WorkflowOptions, tieu_de_anh: str | None, khung: tuple | None = None) -> tuple | None:
    """Ảnh bìa mới đã lưu ở video gốc còn dùng lại được không: (đường dẫn, thông tin) hoặc None. Ảnh quy trình tạo: đúng khoá (tên in lên ảnh + kiểu).
    Ảnh tạo bằng tay ở Kho (`tay`, không biết tên nào được in): dùng khi công đoạn ảnh bìa mới còn `done` (bấm làm lại hay đổi tuỳ chọn ảnh bìa thì thôi).
    `khung` = (rộng, cao) của thành phẩm: ảnh khác khổ (quy trình vừa đổi cắt khung hay khung xuất) thì KHÔNG dùng lại, tạo ảnh mới đúng khổ.
    Cố ý không đưa khổ vào khoá: đổi khoá làm MỌI ảnh đã tạo phải nhờ AI tạo lại, trong khi ảnh đúng khổ vẫn dùng được."""
    try:
        da_co = lib.get_anh_bia_moi(source_id)
        if da_co is None:
            return None
        if _sai_kho(da_co[0], khung):
            return None
        if da_co[1].get("tay"):
            return da_co if _newcover_xong(source_id, opts) else None
        return da_co if da_co[1].get("khoa") == _khoa_anh_bia_moi(tieu_de_anh, opts.cover_style) else None
    except Exception:                                            # đọc lỗi thì tạo ảnh mới như trước, không làm hỏng việc lưu thành phẩm
        return None


def _giu_anh_bia_moi_cu(source_id: str, opts: WorkflowOptions, tieu_de_anh: str | None, workflow: str) -> None:
    """Gọi NGAY TRƯỚC khi lưu thành phẩm mới (bản mới thay và XOÁ thành phẩm cũ cùng ảnh của nó). Video xử lý trước khi ảnh bìa mới thành bước riêng
    (15/11/2026) chỉ có ảnh ở thành phẩm cũ: công đoạn ảnh bìa mới còn `done` thì chép ảnh đó về video gốc, để thành phẩm mới dùng lại thay vì nhờ AI
    tạo ảnh khác. Lỗi chỉ bỏ qua (tệ nhất là tạo lại ảnh như trước)."""
    if not opts.new_cover:
        return
    try:
        if lib.get_anh_bia_moi(source_id) is not None or not _newcover_xong(source_id, opts):
            return
        cu = sorted(lib.thanh_pham_cu(lib.list_items(), workflow, source_id), key=lambda p: p.get("added_at") or "", reverse=True)
        anh = next((a for a in (lib._thumb_vi_path(p) for p in cu) if a is not None), None)
        if anh is not None:
            lib.save_anh_bia_moi(source_id, anh, {"khoa": _khoa_anh_bia_moi(tieu_de_anh, opts.cover_style), "kieu": opts.cover_style, "tay": False,
                                                  "mo_ta": "chép từ thành phẩm làm trước khi ảnh bìa thành bước riêng"})
    except Exception:
        pass


def ghi_anh_bia_moi_tay(muc_id: str, kieu: str | None) -> None:
    """Ảnh bìa mới vừa tạo BẰNG TAY ở Kho cho một thành phẩm: lưu bản chép ở video gốc của nó, để lần dựng lại sau không chép đè ảnh cũ lên lựa chọn của
    người dùng (xem `_anh_bia_moi_dung_lai`). Mục không phải thành phẩm (ảnh nằm ở chính video gốc, ô ảnh bìa tiếng Việt) thì không làm gì."""
    try:
        muc = lib.get_item(muc_id) or {}
        nguon = (muc.get("product") or {}).get("source_id") if isinstance(muc.get("product"), dict) else None
        if nguon:
            lib.save_anh_bia_moi(nguon, lib._thumb_vi_path(muc), {"khoa": None, "kieu": kieu, "tay": True, "mo_ta": "tạo bằng tay ở Kho"})
    except Exception:
        pass


def _mo_ta_anh_bia(info: dict) -> str:
    """Một dòng mô tả ảnh bìa mới vừa tạo (kết quả `tao_anh_bia_moi`) cho trang Kết quả video."""
    khac = info.get("ai_khac")
    if info.get("ai_nen") == "ghep":
        mo_mo_ta = f"AI hài hoà ảnh ghép {info.get('so_nhan_vat')} nhân vật cắt từ video"
    else:
        mo_mo_ta = "AI làm mới từ " + ("ảnh bìa gốc" if info.get("ai_nen") == "anh_goc" else "khung hình của video")
    return (mo_mo_ta + (f", khác ảnh gốc {round(khac * 100)}%" if khac is not None else "")
            + (f", khổ {info['kho']} theo khung video" if info.get("kho") else "")
            + (" (bằng Meta AI)" if info.get("ai_nguon") == "meta" else "")
            + (f" · {info['kiem_mo_ta']}" if (info.get("kiem") or {}).get("trang_thai") == "dat" else ""))


def _buoc_kiem_bia(kiem: dict | None, lan_dau: dict | None = None) -> list:
    """Bước con "Claude kiểm ảnh bìa" (09/12/2026) cho trang Kết quả video: [] khi không kiểm (Claude chưa bật / tắt công tắc kiểm)."""
    if not kiem:
        return []
    trang_thai = {"dat": "done", "bo_qua": "skip"}.get(kiem.get("trang_thai"), "error")
    giay = (kiem.get("giay") or 0) + ((lan_dau or {}).get("giay") or 0)
    return [_buoc("Claude kiểm ảnh bìa", trang_thai, kiem_anh_bia.mo_ta(kiem, lan_dau), giay)]


def _kiem_cua_loi(e: BaseException) -> dict | None:
    """Kết quả Claude kiểm ảnh mang theo lỗi `lam_moi_thumbnail.AnhBiaChuaDat` (có thể bị `anh_bia_moi.tao` bọc thành LoiAnhBia), hoặc None."""
    while e is not None:
        if isinstance(e, lam_moi_thumbnail.AnhBiaChuaDat):
            return e.kiem
        e = e.__cause__
    return None


def _ten_thanh_pham(meta: dict, item: dict) -> tuple:
    """(tên thành phẩm, tên đã viết lại thật hay None) từ `meta` của tác vụ lồng tiếng (= `info` của `_build_request`). Dùng chung cho lúc lưu thành phẩm và lúc tạo
    ảnh bìa sớm, để ảnh tạo sớm in ĐÚNG tên thành phẩm sẽ có (khoá ảnh khớp, lúc lưu thành phẩm chỉ việc chép)."""
    title = _nhan_phan(meta.get("titleVi") or meta.get("title") or item.get("title") or "video", item)      # phần của video dài: thêm nhãn "Phần k/n"
    moi = meta.get("titleVi") if (not meta.get("isVi") and meta.get("titleVi") and meta.get("titleVi") != meta.get("title")) else None   # chỉ khi tên đã được viết lại thật
    return title, moi


def _khung_thanh_pham_du_kien(item: dict, opts: WorkflowOptions) -> tuple | None:
    """(rộng, cao) khung hình thành phẩm SẼ có: khung video gốc qua cắt khung / đổi khung xuất của chỉnh sửa tự động, tính bằng đúng hàm hình học của bước dựng
    (`bien_tap.hinh_hoc_dau_ra`). Không biết cỡ video gốc thì None (ảnh lấy khổ khung hình của video). Đoán lệch (chỉnh sửa lỗi, thành phẩm là bản chưa chỉnh sửa)
    thì lúc lưu thành phẩm `_anh_bia_moi_dung_lai` thấy sai khổ và tạo lại."""
    w, h = item.get("width"), item.get("height")
    if not (w and h):
        return None
    ae = effective_options(item, opts).auto_edit
    if not ae:
        return int(w), int(h)
    try:
        hh = bien_tap.hinh_hoc_dau_ra(EditJob(format=ae.format, fit=ae.fit, crop=getattr(ae, "crop", None), name="anh-bia"), int(w), int(h))
        return (int(hh["out_w"]), int(hh["out_h"])) if hh.get("out_w") and hh.get("out_h") else (int(w), int(h))
    except Exception:
        return int(w), int(h)


ANH_BIA_SOM = os.environ.get("ANH_BIA_SOM", "1") != "0"   # tắt bằng ANH_BIA_SOM=0 (bộ test tắt: tests/__init__.py): ảnh bìa mới chỉ tạo lúc lưu thành phẩm như trước
_bia_som: dict = {}                    # mã video gốc -> luồng đang tạo ảnh bìa mới sớm
_bia_som_lock = threading.Lock()
BIA_SOM_CHO_TOI_DA = 900               # lúc lưu thành phẩm chờ ảnh đang tạo sớm tối đa chừng này giây (Gemini thường khoảng 1 phút; quá thì tự tạo như trước)


def _anh_bia_moi_som(item: dict, opts: WorkflowOptions, tieu_de_anh: str | None, huy) -> None:
    """Tạo ảnh bìa mới SỚM cho video gốc (15/11/2026, người dùng chọn "chạy sớm, hiện ở bước 1 Nhận video gốc"): ngay khi biết TÊN in lên ảnh (sau lời gốc và dịch
    tên), chạy song song với dịch lời / lồng tiếng / dựng video thay vì đợi lưu thành phẩm. Ảnh làm từ khung hình VIDEO GỐC theo khổ thành phẩm dự kiến, lưu ở video gốc
    (`kho.save_anh_bia_moi`); lúc lưu thành phẩm `_make_new_cover` chỉ chép sang. Đã có ảnh đúng (tên, kiểu, khổ) thì không làm gì. Lỗi chỉ ghi công đoạn lỗi:
    `_make_new_cover` thử lại lúc lưu thành phẩm như trước. Chạy trong luồng riêng nên không bao giờ ném lỗi."""
    sid = item["id"]
    try:
        khung = _khung_thanh_pham_du_kien(item, opts)
        if huy() or _anh_bia_moi_dung_lai(sid, opts, tieu_de_anh, khung) is not None:
            return
        _mark(sid, opts, "running", ("newcover",))
        t_goc = time.time()
        goc, ly_do = lam_moi_thumbnail.lay_anh_bia_goc(item, *(khung or (None, None)))
        buoc_goc = _buoc("Lấy ảnh bìa gốc của video gốc", "done" if goc else "skip", "" if goc else f"Không dùng được: {ly_do}", time.time() - t_goc)
        t_ai = time.time()
        try:
            with tempfile.TemporaryDirectory(prefix="anh-bia-som-") as t:
                tam = Path(t) / "anh-bia-moi.jpg"
                info = tao_anh_bia_moi(sid, tieu_de=tieu_de_anh, nguon_id=sid, anh_goc=(goc, ly_do), kieu=opts.cover_style, luu_vao=tam, khung_ra=khung)
                mo_ta = _mo_ta_anh_bia(info)
                if not lib.save_anh_bia_moi(sid, tam, {"khoa": _khoa_anh_bia_moi(tieu_de_anh, opts.cover_style), "kieu": opts.cover_style, "tay": False,
                                                       "mo_ta": mo_ta, "som": True}):
                    raise RuntimeError("Không lưu được ảnh bìa mới ở video gốc")
            chi_tiet = mo_ta + (f" · {info['ghi_chu']}" if info.get("ghi_chu") else "") + " · tạo sớm, song song lúc dịch / lồng tiếng / dựng video"
            _mark(sid, opts, "success", ("newcover",),
                  steps_by={"newcover": [buoc_goc, _buoc("Tạo ảnh bìa mới bằng AI", "done", chi_tiet, time.time() - t_ai),
                                         *_buoc_kiem_bia(info.get("kiem"), info.get("kiem_lan_dau"))]})
        except Exception as e:
            loi = _error_text(e)[:200] or "Không tạo được ảnh bìa mới"
            _mark(sid, opts, "failed", ("newcover",), error=loi + " (sẽ thử lại lúc lưu thành phẩm)",
                  steps_by={"newcover": [buoc_goc, _buoc("Tạo ảnh bìa mới bằng AI", "error", loi, time.time() - t_ai), *_buoc_kiem_bia(_kiem_cua_loi(e))]})
    except Exception:
        pass


def _bat_dau_anh_bia_som(item: dict, opts: WorkflowOptions, tieu_de_anh: str | None, run: dict) -> None:
    """Bắt đầu `_anh_bia_moi_som` ở luồng nền khi quy trình có tạo ảnh bìa mới (công đoạn `newcover` áp dụng); mỗi video gốc một luồng."""
    try:
        if (not ANH_BIA_SOM or not quy_trinh_chuan.BY_KEY["newcover"].when(signature_options(item, opts)) or not lam_moi_thumbnail.san_sang()
                or lam_moi_thumbnail.dang_nghi()):
            return                                                # AI tạo ảnh chưa sẵn sàng / đang nghỉ vì hết hạn mức: để lúc lưu thành phẩm tạo (và báo lỗi) như trước
    except Exception:
        return
    sid = item["id"]
    with _bia_som_lock:
        dang = _bia_som.get(sid)
        if dang is not None and dang.is_alive():
            return
        luong = threading.Thread(target=_anh_bia_moi_som, args=(item, opts, tieu_de_anh, lambda: bool(run.get("cancel"))),
                                 name=f"anh-bia-som-{sid}", daemon=True)
        _bia_som[sid] = luong
    luong.start()


def _cho_anh_bia_som(source_id: str) -> None:
    """Chờ luồng tạo ảnh bìa sớm của video gốc (nếu có) xong, tối đa `BIA_SOM_CHO_TOI_DA` giây."""
    with _bia_som_lock:
        luong = _bia_som.pop(source_id, None)
    if luong is not None:
        luong.join(BIA_SOM_CHO_TOI_DA)


def _make_new_cover(product_id: str, source_id: str, title: str, opts: WorkflowOptions, st: dict, co_ten_moi: bool | None = None) -> None:
    """Ảnh bìa MỚI của thành phẩm (chế độ giữ video gốc), hai bước ghi riêng vào `st` để giao diện hiện từng bước:
    1. LẤY ẢNH BÌA GỐC của video nguồn (`st["cover_goc"]`: done | skip, lý do không dùng được ở `cover_goc_note`).
    2. Làm ảnh bìa mới (`st["cover"]`: running | done | error) LUÔN bằng AI (bước LÀM MỚI THUMBNAIL, `lam_moi_thumbnail`): Gemini làm mới ảnh bìa gốc cho KHÁC ảnh gốc và
       viết lại chữ trên ảnh, bỏ logo, tên kênh gốc (một prompt chuẩn; máy không in tên nữa). Không còn công tắc `cover_ai` (giữ trường để đọc cấu hình cũ, bị bỏ qua) và không còn đường làm tại máy: Gemini (rồi Meta AI phụ) chưa bật hoặc
       lỗi (hết hạn mức tạo ảnh...) thì `cover` = error kèm lý do ở `cover_error`, KHÔNG có ảnh mới. Lưu cạnh thành phẩm thành `<tên>.vi.jpg` (ô `thumb_vi_rel` của THÀNH PHẨM,
       nên Kho và Studio dùng chung và bộ đăng lấy từ đó); `cover_info` nói ảnh lấy từ đâu và khác ảnh gốc bao nhiêu.
    Lỗi không ném ra (thành phẩm vẫn được lưu) nhưng công đoạn `newcover` ghi `failed`, nên cổng vào hàng chờ Studio (`tang/services/san_sang.py`) CHẶN thành phẩm
    cho tới khi ảnh được bù (`_bu_bia` ở lần chạy sau, hoặc bấm làm lại); không còn chuyện đăng với ảnh bìa mặc định của nền tảng.
    `co_ten_moi`: `title` có phải tên MỚI đã viết lại không (chỉ khi đúng thì tên được đưa lên ảnh). Không truyền thì suy từ `st["meta"] == "done"` (đường giữ video gốc);
    đường dịch/lồng tiếng (`_save_product`) không có `st["meta"]` nên tự truyền."""
    if not opts.new_cover:
        return
    # chỉ đưa tiêu đề lên ảnh khi nó thật sự là tên MỚI (`st["meta"] == "done"`); chưa viết lại thì title còn là tên gốc, không được in lên ảnh mới
    tieu_de_anh = title if (st.get("meta") == "done" if co_ten_moi is None else co_ten_moi) else None
    _cho_anh_bia_som(source_id)                                  # ảnh đang được tạo SỚM (song song lúc dịch / lồng tiếng / dựng): chờ nó xong rồi dùng lại
    t_goc = time.time()
    tp = lib.get_item(product_id) or {}
    khung = (tp.get("width"), tp.get("height")) if tp.get("width") and tp.get("height") else None
    # Ảnh bìa mới là bước RIÊNG (15/11/2026): đã tạo cho video gốc này (cùng tên in lên ảnh, cùng kiểu, cùng khổ khung hình) thì chép sang thành phẩm, không gọi AI lại
    da_co = _anh_bia_moi_dung_lai(source_id, opts, tieu_de_anh, khung)
    if da_co is not None:
        try:
            _chep_anh_vao_thanh_pham(da_co[0], product_id)
        except Exception:                                        # không chép được thì tạo ảnh mới như trước
            da_co = None
    if da_co is not None:
        tt = da_co[1]
        mo_ta = "Dùng lại ảnh bìa mới đã tạo" + (f" lúc {str(tt['at']).replace('T', ' ')}" if tt.get("at") else "") + ", không gọi AI lại"
        st.update(cover="done", cover_info=mo_ta)
        if not _newcover_xong(source_id, opts):                 # công đoạn đang xong (ảnh vừa tạo sớm, lần chạy trước) thì GIỮ chi tiết các bước đã ghi, chỉ chép ảnh
            _mark(source_id, opts, "success", ("newcover",),
                  steps_by={"newcover": [_buoc("Dùng lại ảnh bìa mới đã tạo", "done", mo_ta + (f" · {tt['mo_ta']}" if tt.get("mo_ta") else ""), time.time() - t_goc)]})
        return
    goc, ly_do = lay_anh_bia_goc_cua_muc(product_id, source_id)
    buoc_goc = _buoc("Lấy ảnh bìa gốc của video gốc", "done" if goc else "skip", "" if goc else f"Không dùng được: {ly_do}", time.time() - t_goc)
    st.update(cover_goc="done" if goc else "skip", cover_goc_note=ly_do)
    st.update(cover="running", stage="Đang tạo ảnh bìa mới bằng AI (khoảng 1 phút)...")
    t_ai = time.time()
    try:
        info = tao_anh_bia_moi(product_id, tieu_de=tieu_de_anh, nguon_id=source_id, anh_goc=(goc, ly_do), kieu=opts.cover_style)
        mo_ta = _mo_ta_anh_bia(info)
        st.update(cover="done", cover_info=mo_ta)
        if info.get("ghi_chu"):
            st["cover_note"] = info["ghi_chu"]
        chi_tiet = mo_ta + (f" · {info['ghi_chu']}" if info.get("ghi_chu") else "")
        # Lưu bản gốc ở video gốc để các thành phẩm sau (dựng lại video, lưu lại thành phẩm) dùng lại; lưu không được thì lần sau chỉ tạo lại ảnh như trước
        lib.save_anh_bia_moi(source_id, lib._thumb_vi_path(lib.get_item(product_id) or {}),
                             {"khoa": _khoa_anh_bia_moi(tieu_de_anh, opts.cover_style), "kieu": opts.cover_style, "tay": False, "mo_ta": mo_ta})
        _mark(source_id, opts, "success", ("newcover",),
              steps_by={"newcover": [buoc_goc, _buoc("Tạo ảnh bìa mới bằng AI", "done", chi_tiet, time.time() - t_ai),
                                     *_buoc_kiem_bia(info.get("kiem"), info.get("kiem_lan_dau"))]})
    except Exception as e:
        # `cover_tam_thoi`: xét trên thông báo ĐẦY ĐỦ (bản cắt 200 ký tự có thể mất phần lỗi của Meta AI), để `_bu_bia` không tính lượt cho lỗi tạm thời phía AI
        st.update(cover="error", cover_error=_error_text(e)[:200] or "Không tạo được ảnh bìa mới", cover_tam_thoi=lam_moi_thumbnail.loi_tam_thoi(_error_text(e)))
        _mark(source_id, opts, "failed", ("newcover",), error=st["cover_error"],
              steps_by={"newcover": [buoc_goc, _buoc("Tạo ảnh bìa mới bằng AI", "error", st["cover_error"], time.time() - t_ai),
                                     *_buoc_kiem_bia(_kiem_cua_loi(e))]})


def _process_original(fresh: dict, opts: WorkflowOptions, name: str, st: dict, run: dict) -> None:
    """Chế độ giữ video gốc: không dịch, không lồng tiếng, không render lại. Video gốc (mục lưu tách riêng hình/tiếng thì
    ghép lại bằng -c copy) được chỉnh sửa tự động nếu có cấu hình rồi lưu thành phẩm vào Kho, coi như chỉ tải video gốc về.
    `rewrite_meta` bật thì tên và mô tả được viết lại trước khi lưu (chỉ chữ, file video vẫn là bản gốc).
    Huỷ (nút Huỷ của quy trình): dừng được tới lúc LƯU THÀNH PHẨM (chỉnh sửa tự động nhận cờ huỷ qua `run["pre_job"]`, ffmpeg bị dừng ngay ở `cancel_run`);
    video về "chưa xử lý", không tính là một lần lỗi. Thành phẩm đã lưu thì làm nốt ảnh bìa như thường."""
    work = None
    dang_chay = None                                             # công đoạn đã ghi "running" mà chưa ghi kết quả: huỷ thì bỏ dấu "running" đó
    try:
        _kiem_tra_huy(run)
        path, _ = lib.source_path(fresh["id"])
        final = Path(path)
        title, desc, tags = fresh.get("title") or "video", fresh.get("description") or "", None
        buoc_dang_lam = "meta"                                   # công đoạn đang làm: lỗi bất ngờ thì ghi vào đúng công đoạn này
        if opts.rewrite_meta and opts.save_product:
            _mark(fresh["id"], opts, "running", ("meta",))
            dang_chay = "meta"
            t_meta = time.time()
            title, desc, tags = _rewrite_meta(fresh, opts, st)
            buoc_meta = {"meta": [_buoc_meta(st, time.time() - t_meta)]}
            if st.get("meta") == "error":                        # giữ tên gốc: công đoạn lỗi để người dùng biết và chạy lại (cổng Studio chặn)
                _mark(fresh["id"], opts, "failed", ("meta",), error=st.get("meta_error"), steps_by=buoc_meta)
            else:
                _mark(fresh["id"], opts, "success", ("meta",), steps_by=buoc_meta)
            dang_chay = None
            st["stage"] = "Đang lưu video gốc làm thành phẩm..."
        elif opts.rewrite_meta:
            title, desc, tags = _rewrite_meta(fresh, opts, st)
            st["stage"] = "Đang lưu video gốc làm thành phẩm..."
        _kiem_tra_huy(run)
        if opts.save_product:                                    # đã biết tên: ảnh bìa mới chạy song song với chỉnh sửa (mã hoá lại cả video) thay vì đợi lưu thành phẩm
            _bat_dau_anh_bia_som(fresh, opts, _nhan_phan(title, fresh) if st.get("meta") == "done" else None, run)
        buoc_dang_lam = "edit"
        auto_edit = effective_options(fresh, opts).auto_edit      # kèm vùng che theo vật thể đã lưu riêng cho video này (nếu có)
        if fresh.get("audio_rel") or auto_edit:
            work = THU_MUC_BIEN_TAP / "tmp" / tao_ma_moi()
            work.mkdir(parents=True, exist_ok=True)
            _yeu_cau_bien_tap()
        giay_ghep = None
        if fresh.get("audio_rel"):
            apath, _ = lib.source_path(fresh["id"], "audio")
            merged = work / "merged.mp4"
            t_ghep = time.time()
            r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", path, "-i", apath, "-map", "0:v:0",
                                "-map", "1:a:0", "-map_metadata", "-1", "-map_chapters", "-1", "-c", "copy", "-movflags", "+faststart",
                                str(merged)], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0 or not merged.is_file():
                raise RuntimeError("Không ghép được hình và tiếng của video gốc: " + (r.stderr or "")[-160:])
            giay_ghep = time.time() - t_ghep
            final = merged
        if auto_edit:
            st["stage"] = "Đang chỉnh sửa tự động..."
            _mark(fresh["id"], opts, "running", ("edit",))       # trang Kết quả video thấy bước đang chạy và biết nó mất bao lâu
            dang_chay = "edit"
            files: dict = {}
            fake = {"cancel": bool(run["cancel"]), "steps": st.setdefault("steps", [])}   # dùng chung danh sách với `st`: bước con hiện ngay trong lúc chạy
            # Đăng ký để nút Huỷ tới được: trước đây `fake` chỉ CHỤP cờ huỷ lúc bắt đầu nên bấm Huỷ giữa lúc dò chữ / ffmpeg (có thể hàng chục phút)
            # không dừng gì, video vẫn chỉnh sửa xong và LƯU THÀNH PHẨM (đã gặp 15/11/2026)
            run["pre_job"] = fake
            try:
                note = long_tieng._auto_edit(fake, work, auto_edit, final, lib._slug(title, 80), files)
            finally:
                run.pop("pre_job", None)
            canh_bao_sua = fake.get("edit_warnings") or []
            if note or canh_bao_sua:
                st["note"] = " ".join([n for n in (note, *canh_bao_sua) if n])
            buoc_sua = {"edit": fake.get("steps")}               # dò chữ, che theo vật thể, ffmpeg: do `_auto_edit` ghi vào `fake["steps"]`
            gio_sua = _thoi_gian_theo_cong_doan(buoc_sua)
            lam_sua = _giay_lam_theo_cong_doan(buoc_sua)
            if files.get("video-edited"):
                final = Path(files["video-edited"][0])
                _mark(fresh["id"], opts, "success", ("edit",), steps_by=buoc_sua, timing_by=gio_sua, work_by=lam_sua)
            elif note:
                _mark(fresh["id"], opts, "failed", ("edit",), error=note, steps_by=buoc_sua, timing_by=gio_sua, work_by=lam_sua)
            else:
                # Không có việc gì cần làm (`_auto_edit` trả None mà không có bản sửa): giữ bản gốc, công đoạn XONG. Trước 21/11/2026 nhánh này ghi "failed"
                # không kèm lời: video 1080×1920 ở quy trình chỉ đặt khung Reels bị báo Lỗi và cổng Studio chặn thành phẩm (đúng ra đã đúng khung, không cần chỉnh)
                _mark(fresh["id"], opts, "success", ("edit",), steps_by=buoc_sua, timing_by=gio_sua, work_by=lam_sua)
            dang_chay = None
        _kiem_tra_huy(run)                                       # điểm dừng cuối: từ đây thành phẩm mới thay bản cũ
        if opts.save_product:
            buoc_dang_lam = "product"
            _mark(fresh["id"], opts, "running", ("product",))
            dang_chay = "product"
            t_luu = time.time()
            title = _nhan_phan(title, fresh)                    # phần của video dài: thêm nhãn "Phần k/n" (cả ảnh bìa mới dùng tên này)
            _giu_anh_bia_moi_cu(fresh["id"], opts, title if st.get("meta") == "done" else None, name)   # TRƯỚC khi thành phẩm mới thay bản cũ
            out = lib.add_product(final, title, name, fresh["id"], fresh.get("duration"), None, description=desc, hashtags=tags)
            st["product_id"] = out["id"]
            buoc_luu = ([_buoc("Ghép hình và tiếng của video gốc", "done", "Chép luồng, không mã hoá lại", giay_ghep)] if giay_ghep is not None else []) \
                + [_buoc("Lưu thành phẩm vào Kho", "done", f"Đã lưu «{title}»"[:200], time.time() - t_luu)]
            _mark(fresh["id"], opts, "success", ("product",), steps_by={"product": buoc_luu})
            dang_chay = None
            buoc_dang_lam = "newcover"
            _make_new_cover(out["id"], fresh["id"], title, opts, st)
            buoc_dang_lam = "cover"
            _make_thumb_vi(fresh["id"], opts, st, tieu_de=title if st.get("meta") == "done" else None)
            buoc_dang_lam = "shorts"
            _make_shorts(out["id"], fresh["id"], title, opts, st)
            buoc_dang_lam = "fbngan"
            _make_fb_ngan(out["id"], fresh["id"], title, opts, st)
        lib.set_flow(fresh["id"], "done", langs=[], by=name, attempts=st.get("attempt"))
        st["status"] = "done"
    except Exception as e:
        if run.get("cancel") and not st.get("product_id"):       # huỷ trước khi có thành phẩm: như `_process_item`, video về "chưa xử lý", không tính lần lỗi
            if dang_chay:
                quy_trinh_chuan.record(fresh["id"], {dang_chay: None})
            lib.set_flow(fresh["id"], None)
            st.update(status="cancelled", stage="Đã huỷ")
            return
        msg = _error_text(e)[:300] or "Không lưu được video gốc"
        if locals().get("buoc_dang_lam") in ("meta", "edit", "product"):
            _mark(fresh["id"], opts, "failed", (buoc_dang_lam,), error=msg)
        lib.set_flow(fresh["id"], "error", langs=[], error=msg, by=name, attempts=st.get("attempt"))
        st.update(status="error", error=msg)
    finally:
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)


def _mark(item_id: str, opts: WorkflowOptions, status: str, keys, error: str | None = None, job_id: str | None = None,
          steps_by: dict | None = None, timing_by: dict | None = None, work_by: dict | None = None) -> None:
    """Ghi trạng thái các công đoạn của quy trình chuẩn (dung_video/services/quy_trinh_chuan.py) cho một mục Kho. Chỉ ghi công đoạn đang áp
    dụng với cấu hình này. `steps_by` = {mã công đoạn: danh sách bước con}: chi tiết từng bước con được lưu CÙNG bản ghi (xem `make_record`) để trang
    Kết quả video xem lại được sau này. `timing_by` = {mã công đoạn: (giờ bắt đầu ISO, số giây)} từ `_thoi_gian_theo_cong_doan`; công đoạn không có thì
    `quy_trinh_chuan.record` tự suy từ bản ghi `running` đứng trước. `work_by` = {mã công đoạn: (giây làm việc, giây chạy chồng)} từ `_giay_lam_theo_cong_doan`
    (thời gian thật của công đoạn, không tính lúc chờ trong khi bước khác chạy). Chỉ là sổ ghi nhận cho giao diện: lỗi ở đây không bao giờ làm hỏng việc xử lý video."""
    try:
        item = lib.get_item(item_id)
        if not item:
            return
        sigs = quy_trinh_chuan.signatures(item, signature_options(item, opts))
        gio = timing_by or {}
        lam = work_by or {}
        quy_trinh_chuan.record(item_id, {k: quy_trinh_chuan.make_record(status, sigs[k], error, job_id, (steps_by or {}).get(k),
                                                                         seconds=(gio.get(k) or (None, None))[1], started=(gio.get(k) or (None, None))[0],
                                                                         work=lam.get(k))
                                         for k in keys if k in sigs})
    except Exception:
        pass


def danh_dau_loi_goc_nhap(item_id: str, so_dong: int, by: str | None) -> dict:
    """Sau khi lời gốc được ghi TỪ BÊN NGOÀI (`PUT /api/library/{id}/cues`, 15/11/2026: người dùng dán lại câu trả lời Meta AI, đã chỉnh giờ): trang Kết quả
    vẫn hiện lỗi cũ của lần chạy trước ở công đoạn Lời gốc, và nút "Làm lại từ bước này" ở đó sẽ XOÁ chính lời gốc vừa lưu. Nên: (1) công đoạn `transcript`
    ghi `success` theo quy trình đã xử lý video (`flow.by`, như `GET /api/library/{id}/stages`), kèm một bước con nói rõ nguồn; (2) dấu `flow` đang LỖI thì
    đặt về "chưa xử lý" để quy trình nhặt lại (như "Làm lại từ bước này" nhưng GIỮ lời gốc). Trả {"cong_doan": True/False, "flow_dat_lai": True/False}."""
    item = lib.get_item(item_id) or {}
    flow = item.get("flow") or {}
    found = lookup(name=flow.get("by")) if flow.get("by") else None
    if found is None and item.get("workflow_id"):
        found = lookup(wf_id=item["workflow_id"])
    cong_doan = False
    if found is not None:
        buoc = [{"key": "src:nhap", "name": "Lời gốc nhập từ bên ngoài", "status": "done", "seconds": None,
                 "detail": f"{so_dong} dòng, nguồn {by or 'tay'} (thay kết quả của lần chạy trước)"}]
        _mark(item_id, WorkflowOptions(**found["options"]), "success", ("transcript",), steps_by={"transcript": buoc})
        cong_doan = ((lib.get_item(item_id) or {}).get("stages") or {}).get("transcript", {}).get("status") == "success"
    flow_dat_lai = flow.get("status") == "error"
    if flow_dat_lai:
        lib.set_flow(item_id, None)
    return {"cong_doan": cong_doan, "flow_dat_lai": flow_dat_lai}


def _khoang_cua_buoc(ds) -> list:
    """Các khoảng (bắt đầu, kết thúc) epoch của những bước con THÔ đủ số liệu (`started` và `seconds`)."""
    return [(b["started"], b["started"] + b["seconds"]) for b in (ds or [])
            if isinstance(b, dict) and isinstance(b.get("started"), (int, float)) and isinstance(b.get("seconds"), (int, float))]


def _thoi_gian_theo_cong_doan(buoc_theo_cd: dict) -> dict:
    """{mã công đoạn: (giờ bắt đầu ISO, số giây)} từ các bước con THÔ (`job["steps"]` đã chia bằng `_buoc_theo_cong_doan`, còn `started` epoch và `seconds`):
    thời gian của một công đoạn là từ lúc bước con đầu tiên bắt đầu tới lúc bước con cuối cùng xong (kể cả các ngôn ngữ chạy song song). Công đoạn không có
    bước nào đủ số liệu thì bỏ (không đoán). Đây là KHOẢNG thời gian (để cộng ra tổng thời gian thật, `san_sang._tong_giay`), nên có thể gồm cả lúc công đoạn
    chỉ nằm chờ; thời gian làm việc thật của công đoạn là `_giay_lam_theo_cong_doan`."""
    out: dict = {}
    for k, ds in (buoc_theo_cd or {}).items():
        khoang = _khoang_cua_buoc(ds)
        if khoang:
            dau = min(a for a, _ in khoang)
            out[k] = (quy_trinh_chuan.giay_sang_iso(dau), round(max(b for _, b in khoang) - dau, 1))
    return out


def _giay_lam_theo_cong_doan(buoc_theo_cd: dict) -> dict:
    """{mã công đoạn: (giây làm việc, giây chạy chồng với công đoạn khác)} từ cùng dữ liệu với `_thoi_gian_theo_cong_doan`. Ví dụ công đoạn chỉnh sửa có dò chữ
    chạy sớm (lúc dịch) rồi ffmpeg sau khi dựng xong: khoảng thời gian là 94 phút nhưng làm việc thật chỉ 31 phút (dò 8 + ffmpeg 23), phần còn lại là chờ trong lúc
    đọc giọng và dựng chạy."""
    return quy_trinh_chuan.giay_lam_va_chong({k: _khoang_cua_buoc(ds) for k, ds in (buoc_theo_cd or {}).items()})


def _buoc(ten: str, trang_thai: str = "done", chi_tiet: str = "", giay: float | None = None) -> dict:
    """Một bước con tự dựng (cùng dạng với `long_tieng._ghi_buoc`) cho các công đoạn không chạy qua tác vụ lồng tiếng (chế độ giữ video gốc)."""
    return {"name": ten, "status": trang_thai, "detail": chi_tiet, "seconds": None if giay is None else round(giay, 1)}


def _buoc_meta(st: dict, giay: float) -> dict:
    """Bước con của công đoạn `meta` dựng từ kết quả `_rewrite_meta` đã ghi vào `st` (done | same | error)."""
    tt = st.get("meta")
    if tt == "error":
        return _buoc("Viết lại tên và mô tả", "error", st.get("meta_error") or "Không viết lại được, giữ tên và mô tả gốc", giay)
    if tt == "same":
        return _buoc("Viết lại tên và mô tả", "done", "Không đổi (văn bản đã là tiếng Việt hoặc chưa bật AI dịch)", giay)
    return _buoc("Viết lại tên và mô tả", "done", f"Tên mới: {st.get('meta_title') or ''}", giay)


_GD_DOC_GIONG = re.compile(r"đọc bằng giọng|rút gọn|ghép vào mốc|trộn nhạc|chuẩn hoá|bản tiếng", re.I)


def _cong_doan_cua_giai_doan(chu: str, truoc: str | None) -> str:
    """Giai đoạn nhỏ của bước ngôn ngữ thuộc công đoạn nào: việc đọc giọng (đọc, rút gọn, ghép, trộn nhạc, chuẩn hoá) → voice; việc có chữ "dịch" → translate;
    chữ khác thì theo giai đoạn đứng trước (không có thì voice). Cùng cách phân loại với `wfDubIndex` ở giao diện Chạy thủ công."""
    if _GD_DOC_GIONG.search(chu or ""):
        return "voice"
    if "dịch" in (chu or "").lower():
        return "translate"
    return truoc or "voice"


def _chia_buoc_ngon_ngu(b: dict) -> list:
    """Bước `lang:<mã>` (dịch rồi đọc giọng một ngôn ngữ) thành các bước con theo công đoạn: [(mã công đoạn, bước con)]. Có giai đoạn nhỏ thì tách thành
    "Dịch: <ngôn ngữ>" (công đoạn translate) và "Đọc giọng: <ngôn ngữ>" (công đoạn voice), mỗi bước kèm giai đoạn của nó và thời gian riêng; nhờ vậy công
    đoạn Dịch cũng có thời gian. Không có giai đoạn nào (bản ghi cũ, hoặc chưa bắt đầu) thì giữ nguyên là MỘT bước của công đoạn voice; riêng bước ĐÃ XONG
    (tác vụ chạy tiếp sau khi bị cắt ngang: ngôn ngữ xong từ trước nên không còn giai đoạn) thì thêm bước "Dịch: <ngôn ngữ>" xong, không có thời gian, để trang
    Kết quả không ghi Dịch "Chờ" trong khi Lồng tiếng đã "Xong" (27/11/2026)."""
    gd = [p for p in (b.get("phases") or []) if isinstance(p, dict)]
    ngon_ngu = str(b.get("name") or "").split(": ", 1)[-1]
    if not gd:
        if b.get("status") != "done":
            return [("voice", b)]
        dich = {"key": f"{b.get('key')}:translate", "name": f"Dịch: {ngon_ngu}", "status": "done", "percent": 100,
                "detail": f"Đã dịch xong, gộp trong bước «{b.get('name') or ngon_ngu}»", "phases": [], "started": None, "seconds": None}
        return [("translate", dich), ("voice", b)]
    nhom: dict = {"translate": [], "voice": []}
    truoc = None
    for p in gd:
        truoc = _cong_doan_cua_giai_doan(p.get("text") or "", truoc)
        nhom[truoc].append(p)
    bay_gio = time.time()
    out = []
    for dich, tien_to in (("translate", "Dịch"), ("voice", "Đọc giọng")):
        g = nhom[dich]
        if not g:
            continue
        chay = any(p.get("status") == "running" for p in g)
        loi = any(p.get("status") == "error" for p in g)
        dau = min((p["t0"] for p in g if isinstance(p.get("t0"), (int, float))), default=None)
        cuoi = max(((bay_gio if p.get("status") == "running" else p.get("t1")) or 0 for p in g), default=0)
        out.append((dich, {"key": f"{b.get('key')}:{dich}", "name": f"{tien_to}: {ngon_ngu}", "status": "running" if chay else "error" if loi else "done",
                           "percent": b.get("percent") if chay else (None if loi else 100), "detail": str(g[-1].get("text") or ""), "phases": g,
                           "started": dau, "seconds": round(cuoi - dau, 1) if dau and cuoi >= dau else None}))
    return out


def _buoc_theo_cong_doan(steps) -> dict:
    """Chia `job["steps"]` của tác vụ lồng tiếng về từng công đoạn của quy trình chuẩn: `lang:*` (dịch rồi đọc từng ngôn ngữ) → translate và voice
    (xem `_chia_buoc_ngon_ngu`); dò chữ (`scan-*`), từng thao tác chỉnh sửa (`sua-*`: cắt, che, logo...), che theo vật thể (`track`) và `edit` → edit;
    từng việc của bước dựng (`dung-*`) → render; `transcript`, `render`, `qc` về đúng công đoạn cùng tên. Bước lạ thì bỏ."""
    out: dict = {}
    for b in list(steps or []):
        k = str((b or {}).get("key") or "")
        if k.startswith("lang:"):
            for dich, b2 in _chia_buoc_ngon_ngu(b):
                out.setdefault(dich, []).append(b2)
            continue
        elif k.startswith(("scan-", "sua-")) or k in ("track", "edit"):
            dich = "edit"
        elif k.startswith("dung-"):                          # từng việc của bước dựng (che phụ đề gốc, in phụ đề, ghép tiếng...: `long_tieng._thao_tac_dung`)
            dich = "render"
        elif k == "emotion":                                  # gắn nhãn cảm xúc chỉ để đọc giọng (xem giong_noi/services/cam_xuc.py)
            dich = "voice"
        elif k == "meta":                                     # viết lại tên, mô tả và hashtag (ghi ở `_build_request`)
            dich = "meta"
        elif k.startswith("src:") or k == "phu-de-goc" or k in ("transcript", "render", "qc"):   # `src:<nguồn>` = một nguồn lấy lời gốc (xem `gather_cues`)
            # `phu-de-goc` (dò vị trí phụ đề in trên hình để che, `_build_request`) chạy NGAY SAU lấy lời gốc, trước khi có tác vụ: để ở công đoạn Lời gốc chứ
            # không ở Dựng video, vì công đoạn Dựng video chỉ có bước con này thì trang Kết quả coi nó đã XONG trong lúc còn đang dịch
            dich = "transcript" if (k.startswith("src:") or k == "phu-de-goc") else k
        else:
            continue
        out.setdefault(dich, []).append(b)
    return out


def _gop_buoc_truoc(truoc, buoc_tac_vu) -> list:
    """Bước con của một video gồm các bước làm TRƯỚC khi có tác vụ lồng tiếng (các nguồn lấy lời gốc) rồi tới bước của tác vụ. Khi đã có các nguồn thì bỏ dòng
    "Dùng lời gốc có sẵn" mà tác vụ tự ghi (nó chỉ nhắc lại kết quả của các nguồn đó, không phải việc làm thêm)."""
    truoc = [b for b in (truoc or []) if isinstance(b, dict)]
    cua_tac_vu = [b for b in (buoc_tac_vu or []) if isinstance(b, dict)]
    if not truoc:
        return cua_tac_vu
    return truoc + [b for b in cua_tac_vu if not (b.get("key") == "transcript" and str(b.get("detail") or "").startswith("Dùng lời gốc có sẵn"))]


def tien_do_truc_tiep(item: dict) -> dict | None:
    """Tiến độ ĐANG chạy của một video gốc (dấu `flow` là running), cho trang Kết quả video: {stage: chữ tiến độ, percent, steps: {mã công đoạn: [bước con thô]}}.
    Có tác vụ lồng tiếng thì đọc thẳng từ nó (kể cả giai đoạn nhỏ của từng bước), đứng sau các bước lấy lời gốc đã làm trước đó (`steps_truoc` của mục trong
    lần chạy quy trình); chưa có (đang lấy lời gốc và dịch tên trước khi tạo tác vụ) hoặc chế độ giữ video gốc thì đọc từ mục của lần chạy quy trình.
    Video không chạy thì None. Chỉ đọc, bản sao nên không đụng vào dữ liệu đang ghi."""
    flow = item.get("flow") or {}
    if flow.get("status") != "running":
        return None
    with _lock:
        cac = [m for r in _runs.values() for m in (r.get("items") or []) if m.get("id") == item.get("id") and m.get("status") in ("preparing", "running")]
    muc = cac[0] if cac else {}
    job = _cac_tac_vu.get(flow.get("job_id") or "")
    if job is not None:
        nguon, steps = job, _gop_buoc_truoc(muc.get("steps_truoc"), job.get("steps"))
    else:
        nguon, steps = muc, list(muc.get("steps") or [])
    buoc = [dict(b, phases=[dict(p) for p in list(b.get("phases") or [])]) for b in steps if isinstance(b, dict)]
    return {"stage": nguon.get("stage"), "percent": nguon.get("percent"), "steps": _buoc_theo_cong_doan(buoc)}


# Công đoạn của tác vụ lồng tiếng đứng sau từng "phase" mà dub._run_dub_job đang chạy (job["phase"])
_AFTER_TRANSLATE = ("render", "edit", "qc")


def _mark_job_result(item_id: str, opts: WorkflowOptions, job: dict, truoc: list | None = None, giu_loi_goc: bool = False) -> None:
    """Ghi các công đoạn mà tác vụ lồng tiếng đã làm xong hay làm hỏng. `truoc` = các bước con đã ghi trước khi có tác vụ (lấy lời gốc).
    `giu_loi_goc`: công đoạn Lời gốc đã ghi xong từ trước (kèm các nguồn đã thử) thì không ghi lại bằng dòng "Dùng lời gốc có sẵn" của tác vụ."""
    jid = job.get("id")
    buoc = _buoc_theo_cong_doan(_gop_buoc_truoc(truoc, job.get("steps")))   # chi tiết từng bước con, lưu cùng bản ghi công đoạn (bền hơn tác vụ: tác vụ hết hạn sau 7 ngày)
    gio = _thoi_gian_theo_cong_doan(buoc)                        # thời gian từng công đoạn (trang Kết quả video cho biết công đoạn nào tốn thời gian)
    lam = _giay_lam_theo_cong_doan(buoc)                         # thời gian làm việc thật (không tính lúc chờ trong khi bước khác chạy)
    if job["status"] == "done":
        # Thời gian thật của tác vụ (dịch + đọc + dựng) để lần sau ước tính đúng
        uoc_tinh.ghi_lan_chay("job", (lib.get_item(item_id) or {}).get("duration"), time.time() - (job.get("created") or time.time()),
                      len(opts.langs or []) or 1)
        _mark(item_id, opts, "success", ("transcript", "translate", "voice", "render", "qc") if buoc.get("transcript") and not giu_loi_goc
              else ("translate", "voice", "render", "qc"), job_id=jid, steps_by=buoc, timing_by=gio, work_by=lam)
        edit_error = (job.get("result") or {}).get("edit_error")
        if edit_error:                                           # chỉnh sửa tự động lỗi: thành phẩm giữ bản chưa chỉnh sửa
            _mark(item_id, opts, "failed", ("edit",), error=edit_error, job_id=jid, steps_by=buoc, timing_by=gio, work_by=lam)
        else:
            _mark(item_id, opts, "success", ("edit",), job_id=jid, steps_by=buoc, timing_by=gio, work_by=lam)
    elif job["status"] == "error" and job.get("error") != "Đã huỷ":
        phase = job.get("phase")
        if phase in quy_trinh_chuan.BY_KEY:
            if phase in _AFTER_TRANSLATE:                        # đã qua bước dịch (bản dịch đã lưu cạnh video)
                _mark(item_id, opts, "success", ("translate",), job_id=jid)
            _mark(item_id, opts, "failed", (phase,), error=job.get("error"), job_id=jid, steps_by=buoc, timing_by=gio, work_by=lam)


def _loi_file_cut(item: dict) -> str | None:
    """Câu lỗi khi file video của mục ngắn hơn hẳn thời lượng nền tảng báo (`kho.file_bi_cut`), None nếu không cụt / không đo được."""
    try:
        video = lib.source_path(item["id"])[0]
    except Exception:
        return None
    thuc = lib.probe_duration(Path(video))
    ghi = item.get("duration")
    return chia_video_dai.loi_file_cut(float(ghi), thuc) if lib.file_bi_cut(ghi, thuc) else None


def _dung_tac_vu_theo_lan_chay(job: dict, run: dict) -> bool:
    """Lần chạy bị tạm dừng (`tam_dung`) thì TẠM DỪNG tác vụ lồng tiếng đang chạy (như nút Tạm dừng của tác vụ: giữ phần đã làm để chạy tiếp); bị huỷ thì
    huỷ tác vụ. Trả True khi đã gửi lệnh dừng (không gửi lại lần nữa)."""
    if run.get("tam_dung"):
        job["pause"] = True
    elif not run["cancel"]:
        return False
    job["cancel"] = True
    proc = job.get("proc")
    if proc and proc.poll() is None:
        proc.terminate()
    return True


def _process_item(item: dict, opts: WorkflowOptions, name: str, st: dict, run: dict) -> None:
    """Chạy một video và chờ xong; ghi kết quả vào st (status: done / error / paused / cancelled / skipped)."""
    fresh = lib.get_item(item["id"])
    flow = lib.public_item(fresh)["flow"] if fresh else None
    if not fresh or not _eligible(flow):                         # trong lúc chờ đã có người chạy tay video này
        st["status"] = "skipped"
        return
    st["attempt"] = (flow["attempts"] if flow else 0) + 1
    # Tác vụ cũ bị server khởi động lại cắt ngang: nhớ mã TRƯỚC khi ghi dấu "đang chạy" bên dưới (dấu mới không còn mã tác vụ) để chạy tiếp, giữ phần đã làm
    jid_bi_cat = flow["job_id"] if flow and flow["status"] == "paused" and flow.get("cat") else None
    # File CỤT (nền tảng chỉ phát một đoạn của video, 27/11/2026): xử lý nó là làm ra một thành phẩm thiếu phần lớn nội dung rồi đăng công khai.
    # Ghi lỗi rõ ràng và không chạy (dấu lỗi đếm lượt như mọi lỗi khác, quá MAX_ATTEMPTS thì thôi); cần tải lại video.
    cut = _loi_file_cut(fresh)
    if cut:
        lib.set_flow(item["id"], "error", error=cut, by=name, attempts=st["attempt"])
        st.update(status="error", error=cut)
        return
    if opts.mode == "original":
        lib.set_flow(item["id"], "running", langs=[], by=name, attempts=st["attempt"])
        st.update(status="running", stage="Đang lưu video gốc làm thành phẩm...")
        _process_original(fresh, opts, name, st, run)
        return
    # Đánh dấu ngay để chạy tay hay quy trình khác không lấy lại video này trong lúc chuẩn bị (nhận dạng, dịch có thể mất vài phút)
    lib.set_flow(item["id"], "running", langs=opts.langs, by=name, attempts=st["attempt"])
    st.update(status="preparing", stage="Đang lấy lời gốc...")
    # Việc lấy lời gốc chạy TRƯỚC khi có tác vụ lồng tiếng nên các bước con của nó ghi vào `pre` (cùng danh sách với st["steps"]: trang Kết quả video thấy ngay
    # trong lúc chạy) rồi mới gộp với bước của tác vụ; công đoạn `transcript` ghi "running" để biết nó mất bao lâu. `bao`: chữ tiến độ chung (xem `_bao_chu`).
    pre = {"steps": [], "bao": lambda chu: st.__setitem__("stage", chu)}
    st["steps"] = st["steps_truoc"] = pre["steps"]                # `steps_truoc` không ra API (`CAC_KHOA_MUC_QUY_TRINH_3` không có), chỉ để đọc tiến độ trực tiếp
    _mark(item["id"], opts, "running", ("transcript",))
    try:
        req, _ = _build_request(fresh, opts, run, buoc_truoc=pre)
        buoc_tt = _buoc_theo_cong_doan(pre["steps"])
        _mark(item["id"], opts, "success", ("transcript", "gender", "meta"), steps_by=buoc_tt, timing_by=_thoi_gian_theo_cong_doan(buoc_tt),
              work_by=_giay_lam_theo_cong_doan(buoc_tt))
        if run["cancel"]:
            lib.set_flow(item["id"], None)
            quy_trinh_chuan.record(item["id"], {"transcript": None})   # bỏ dấu "đang chạy" đã ghi ở trên (lời gốc đã lấy vẫn lưu cạnh video)
            st["status"] = "cancelled"
            return
        st["stage"] = "Đang bắt đầu lồng tiếng..."
        title_som, moi_som = _ten_thanh_pham(req.meta or {}, fresh)
        _bat_dau_anh_bia_som(fresh, opts, title_som if moi_som else None, run)    # đã biết tên: ảnh bìa mới chạy song song với dịch lời / lồng tiếng / dựng
        jid = long_tieng.chay_tiep_neu_bi_cat(jid_bi_cat, req, by=name, ca_tam_dung=True) if jid_bi_cat else None
        if jid:
            st["stage"] = "Đang chạy tiếp tác vụ bị cắt ngang khi server khởi động lại..."
        else:
            jid = create_dub_job(req, by=name)
    except Exception as e:
        if run["cancel"]:                                        # huỷ giữa lúc nhận dạng: không tính là lỗi của video
            lib.set_flow(item["id"], None)
            quy_trinh_chuan.record(item["id"], {"transcript": None})
            st["status"] = "cancelled"
            return
        msg = _error_text(e)[:300] or "Không chạy được"
        lib.set_flow(item["id"], "error", langs=opts.langs, error=msg, by=name)   # có dấu lỗi để không bị chạy lại mãi
        buoc_tt = _buoc_theo_cong_doan(pre["steps"])
        _mark(item["id"], opts, "failed", ("transcript",), error=msg, steps_by=buoc_tt, timing_by=_thoi_gian_theo_cong_doan(buoc_tt),
              work_by=_giay_lam_theo_cong_doan(buoc_tt))
        st.update(status="error", error=msg)
        return
    st.update(status="running", job_id=jid)
    stopped = False
    while True:
        job = _cac_tac_vu.get(jid)
        if job is None:
            st.update(status="error", error="Tác vụ đã bị xoá")
            return
        st["percent"], st["stage"] = job.get("percent"), job.get("stage")
        # từng bước của tác vụ (kể cả các bước chạy song song) để trang Quy trình hiện chi tiết; đứng sau các bước lấy lời gốc đã làm trước khi có tác vụ
        st["steps"] = [dict(b) for b in _gop_buoc_truoc(pre["steps"], job.get("steps"))]
        if job["status"] in ("done", "error", "paused"):
            break
        if not stopped:
            stopped = _dung_tac_vu_theo_lan_chay(job, run)
        time.sleep(2)
    st["steps"] = [dict(b) for b in _gop_buoc_truoc(pre["steps"], job.get("steps"))]
    _mark_job_result(item["id"], opts, job, truoc=pre["steps"])
    if job["status"] == "done":
        st["status"] = "done"
        res = job.get("result") or {}
        notes = [n for n in [res.get("edit_error"), *(res.get("warnings") or [])] if n]
        if notes:
            st["note"] = " ".join(notes)
        if opts.save_product:
            _save_product(job, fresh, name, st, opts)
    elif job["status"] == "paused":
        st["status"] = "paused"
    elif job.get("error") == "Đã huỷ":
        st["status"] = "cancelled"
    else:
        st.update(status="error", error=job.get("error"))


def _chep_anh_bia_sang_thanh_pham(source_id: str, product_id: str | None) -> None:
    """Chép ảnh bìa tiếng Việt của video nguồn sang cạnh thành phẩm (`<tên>.vi.jpg`, ô `thumb_vi_rel` của THÀNH PHẨM). Bộ đăng chỉ đọc ảnh của thành
    phẩm, và `delete_item` xoá file ảnh của mục nên hai mục không được dùng chung một file. Thành phẩm đã có ảnh (ảnh bìa mới) thì giữ nguyên.
    Ảnh quá giới hạn 2 MB của YouTube được nén lại ở bản của thành phẩm; ảnh của nguồn không đổi."""
    if not product_id:
        return
    prod, src = lib.get_item(product_id), lib.get_item(source_id)
    goc = lib._thumb_vi_path(src) if src else None
    if not prod or goc is None or lib._thumb_vi_path(prod) is not None:
        return
    _chep_anh_vao_thanh_pham(goc, product_id)


def _chep_anh_vao_thanh_pham(goc: Path, product_id: str) -> None:
    """Chép ảnh `goc` thành `<tên>.vi.jpg` cạnh thành phẩm (ô `thumb_vi_rel`, thay ảnh đang có); quá giới hạn 2 MB của YouTube thì nén ở bản chép."""
    video = Path(lib.source_path(product_id)[0])
    dich = video.with_name(video.stem + ".vi.jpg")
    if goc.stat().st_size <= anh_bia_moi.DUNG_LUONG_TOI_DA:
        shutil.copyfile(goc, dich)
    else:
        from PIL import Image
        with Image.open(goc) as a:
            img = a.convert("RGB")
        for canh_toi_da in (None, 1920, 1280):                   # giảm chất lượng trước, vẫn quá thì thu nhỏ rồi giảm tiếp
            if canh_toi_da:
                img.thumbnail((canh_toi_da, canh_toi_da))
            for chat_luong in (90, 84, 78, 70, 60):
                img.save(dich, "JPEG", quality=chat_luong, optimize=True)
                if dich.stat().st_size <= anh_bia_moi.DUNG_LUONG_TOI_DA:
                    break
            else:
                continue
            break
        else:
            dich.unlink(missing_ok=True)
            raise RuntimeError("Ảnh bìa vẫn lớn hơn 2 MB dù đã giảm chất lượng.")
    lib.set_thumb_vi(product_id, dich.relative_to(lib.LIBRARY_DIR).as_posix())


def _make_thumb_vi(source_id: str, opts: WorkflowOptions, st: dict, tieu_de: str | None = None) -> None:
    """Tạo ảnh bìa tiếng Việt cho video nguồn (đã có rồi thì dùng lại), rồi chép sang cạnh thành phẩm `st["product_id"]` để bộ đăng và Kho thấy ở cả hai
    (`tieu_de` = tên tiếng Việt MỚI của video, chỉ truyền khi đã được viết lại: chữ duy nhất trên ảnh là tiêu đề đó)
    (`_chep_anh_bia_sang_thanh_pham`). Ảnh luôn do AI làm (`anh_bia_viet.viet_hoa_muc` → `lam_moi_thumbnail.lam_moi`; đường thay chữ Trung tại máy bằng OCR đã gỡ
    09/12/2026) và được Claude kiểm nếu đã bật (bước con "Claude kiểm ảnh bìa"). Lỗi (chưa có AI tạo ảnh, AI lỗi, Claude thấy chưa đạt cả sau khi vẽ lại) ghi công đoạn
    `cover` là lỗi và ghi chú: không làm hỏng việc xử lý video; cổng Studio chặn thành phẩm cho tới khi ảnh được bù (`_bu_bia`)."""
    if not opts.thumb_vi:
        return
    src = lib.get_item(source_id)
    if not src or not src.get("thumb_rel"):
        st["thumb_vi"] = "skip"
        _mark(source_id, opts, "success", ("cover",))          # không có ảnh gốc để làm lại thì không phải lỗi: ghi "success" (để trống thì công đoạn kẹt "chưa làm" mãi và cổng Studio chặn)
        st["note"] = ((st.get("note") or "") + " Ảnh bìa tiếng Việt: video gốc không có ảnh bìa.").strip()
        return
    buoc_kiem = []
    try:
        if lib._thumb_vi_path(src) is None:
            kq = anh_bia_viet.viet_hoa_muc(source_id, tieu_de=tieu_de) if tieu_de else anh_bia_viet.viet_hoa_muc(source_id)
            if isinstance(kq, dict) and kq.get("con_giong") is True:       # Gemini trả ảnh còn giống ảnh gốc: vẫn dùng, nhưng nói cho người dùng biết
                st["note"] = ((st.get("note") or "") + f" Ảnh bìa tiếng Việt: AI làm mới nhưng ảnh còn giống ảnh gốc (khác {round((kq.get('khac') or 0) * 100)}%).").strip()
            if isinstance(kq, dict):
                buoc_kiem = _buoc_kiem_bia(kq.get("kiem"), kq.get("kiem_lan_dau"))
                if (kq.get("kiem") or {}).get("trang_thai") == "bo_qua":
                    st["note"] = ((st.get("note") or "") + f" Ảnh bìa tiếng Việt: {kiem_anh_bia.mo_ta(kq['kiem'])}.").strip()
    except Exception as e:
        st.update(thumb_vi="error", thumb_vi_tam_thoi=lam_moi_thumbnail.loi_tam_thoi(_error_text(e)))   # xem `cover_tam_thoi` ở `_make_new_cover`
        _mark(source_id, opts, "failed", ("cover",), error=_error_text(e), steps_by={"cover": _buoc_kiem_bia(_kiem_cua_loi(e))} if _kiem_cua_loi(e) else None)
        st["note"] = ((st.get("note") or "") + f" Ảnh bìa tiếng Việt: {_error_text(e)[:120]}").strip()
        return
    st["thumb_vi"] = "ok"
    _mark(source_id, opts, "success", ("cover",), steps_by={"cover": buoc_kiem} if buoc_kiem else None)
    try:
        _chep_anh_bia_sang_thanh_pham(source_id, st.get("product_id"))
    except Exception as e:                                       # ảnh đã tạo xong; chỉ là thành phẩm chưa có bản riêng nên bộ đăng dùng ảnh mặc định
        st["note"] = ((st.get("note") or "") + f" Ảnh bìa tiếng Việt đã tạo nhưng chưa chép sang thành phẩm: {_error_text(e)[:100]}").strip()


def mark_cover(item_id: str, done: bool = True) -> None:
    """Ghi (hoặc bỏ) công đoạn ảnh bìa khi người dùng tạo/xoá ảnh bìa tiếng Việt bằng tay (nút ở Kho hoặc bước cuối của tab
    Quy trình). Mục đã chạy qua một quy trình theo lịch thì ghi theo chữ ký của quy trình đó (công đoạn tắt thì bỏ qua);
    mục chạy tay thì ghi không chữ ký (giao diện không có tuỳ chọn để so). Chỉ là sổ ghi nhận: không bao giờ ném lỗi."""
    try:
        item = lib.get_item(item_id)
        if not item:
            return
        if not done:
            quy_trinh_chuan.record(item_id, {"cover": None})
            return
        by = (item.get("flow") or {}).get("by")
        found = lookup(name=by) if by else None
        if found:
            _mark(item_id, WorkflowOptions(**found["options"]), "success", ("cover",))
        else:
            quy_trinh_chuan.record(item_id, {"cover": quy_trinh_chuan.make_record("success")})
    except Exception:
        pass


def _save_product(job: dict, item: dict, workflow: str, st: dict, opts: WorkflowOptions | None = None) -> None:
    """Lưu video thành phẩm cuối (bản chỉnh sửa tự động nếu có, không thì bản lồng tiếng) vào Kho."""
    files = job.get("files") or {}
    pick = files.get("video-edited") or files.get("video")
    if not pick or not Path(pick[0]).is_file():
        st["note"] = (st.get("note") or "") + " Không có video để lưu thành phẩm (chưa bật xuất video)."
        return
    try:
        meta = job.get("meta") or {}
        title, moi = _ten_thanh_pham(meta, item)               # cùng cách tính với ảnh bìa tạo sớm (`_process_item`)
        if opts:
            _giu_anh_bia_moi_cu(item["id"], opts, title if moi else None, workflow)     # TRƯỚC khi thành phẩm mới thay (và xoá) bản cũ cùng ảnh bìa của nó
        out = lib.add_product(Path(pick[0]), title, workflow, item["id"], item.get("duration"), job["id"],
                              description=meta.get("descVi") or item.get("description") or "",   # mô tả đã dịch, dùng làm mô tả khi đăng
                              hashtags=meta.get("hashtags"))                                     # AI gợi ý ở bước viết tên/mô tả, gắn vào mô tả khi đăng
        st["product_id"] = out["id"]
        if opts:
            _mark(item["id"], opts, "success", ("product",))
        if opts:
            if opts.new_cover:                                   # ảnh bìa MỚI (làm mới bằng AI hoặc ghép nhân vật) thay luôn ảnh bìa tiếng Việt: một lượt tạo ảnh, không tạo hai lần
                try:
                    _make_new_cover(out["id"], item["id"], title, opts, st, co_ten_moi=bool(moi))
                except Exception as e:                           # lỗi trước khi vào được bước tạo ảnh (không lấy được ảnh bìa gốc...) không được làm thành phẩm bị ghi lỗi
                    st.update(cover="error", cover_error=_error_text(e)[:200] or "Không tạo được ảnh bìa mới")
                    _mark(item["id"], opts, "failed", ("newcover",), error=st["cover_error"])
            else:
                _make_thumb_vi(item["id"], opts, st, tieu_de=moi)
            _make_shorts(out["id"], item["id"], title, opts, st)
            _make_fb_ngan(out["id"], item["id"], title, opts, st)
    except Exception as e:
        st["note"] = f"Không lưu được thành phẩm vào Kho: {_error_text(e)[:120]}"
        if opts:
            _mark(item["id"], opts, "failed", ("product",), error=st["note"])


def _mm_ss(giay: float) -> str:
    g = int(giay)
    return f"{g // 3600}:{g % 3600 // 60:02d}:{g % 60:02d}" if g >= 3600 else f"{g // 60}:{g % 60:02d}"


def _loi_thoai_doan(source_id: str, tu: float, giay: float) -> list:
    """Lời thoại của đoạn [tu, tu + giay) theo mốc lời gốc của video gốc: bản dịch tiếng Việt đã lưu (đúng số dòng) nếu có, không thì lời gốc."""
    cues = (lib.get_cues(source_id) or (None, []))[1] or []
    goc = lib.get_item(source_id) or {}
    vi = (lib._read_translations(goc).get("vi") or {}).get("texts") if goc else None
    chu = vi if isinstance(vi, list) and len(vi) == len(cues) else [c[2] if len(c) > 2 else "" for c in cues]
    ra = []
    for c, t in zip(cues, chu):
        try:
            bd, dai = float(c[0]), float(c[1])
        except (TypeError, ValueError, IndexError):
            continue
        if bd < tu + giay and bd + dai > tu and str(t).strip():
            ra.append(str(t).strip())
    return ra


def _tieu_de_shorts(title: str, source_id: str, tu: float, giay: float) -> tuple:
    """(tiêu đề, cách) của bản Shorts (28/11/2026, người dùng chọn cách A): AI viết câu gây tò mò về đúng đoạn được cắt (`dich.viet_tieu_de_shorts`) rồi nối nhãn
    phần ở CUỐI như video dài ("<câu> (Phần 2)", 08/12/2026; trước đó "<câu> | Phần 2"); AI lỗi hoặc không có lời thoại thì dự phòng "<tên rút gọn> (trích Phần N)".
    `cách` = "ai" | "du_phong"."""
    goc, nhan = chuoi_phan.tach_nhan(title or "")
    goc = goc.strip(" -–—") or (title or "video")
    loi = _loi_thoai_doan(source_id, tu, giay)
    if loi:
        try:
            from backend.ai.services import dich              # nhập muộn: quy_trinh nhập từng tên của dich ở đầu file
            moc = dich.viet_tieu_de_shorts(goc, loi)
            if moc:
                return (chuoi_phan.ghep_ten(moc, 0, nhan) if nhan else moc[:100]), "ai"
        except Exception:
            pass
    ngan = re.split(r"[,:;.!?]", _bo_nhan_ngoac(goc))[0].strip() or goc
    ngan = ngan if len(ngan) <= 55 else ngan[:55].rsplit(" ", 1)[0]
    return (f"{ngan} (trích {nhan})" if nhan else f"{ngan} (trích đoạn)")[:100], "du_phong"


def _make_shorts(product_id: str, source_id: str, title: str, opts: WorkflowOptions, st: dict) -> None:
    """Công đoạn `shorts` (28/11/2026): cắt MỘT bản Shorts dọc 9:16 (`cat_shorts.cat`: đoạn ồn nhất, `opts.shorts_giay` giây) từ thành phẩm dài `product_id`
    rồi lưu thành THÀNH PHẨM PHỤ của cùng video gốc (`kho.danh_dau_shorts`: `product.kind = "shorts"`, `product.cha` = thành phẩm dài). Bản Shorts chưa đăng
    cũ của video gốc bị thay. Thành phẩm ≤ `cat_shorts.DAI_TOI_THIEU` giây thì bỏ qua (đăng thẳng đã là Shorts). Lỗi chỉ ghi vào công đoạn: thành phẩm dài
    vẫn đi đăng (cổng Studio không xét công đoạn này)."""
    if not opts.shorts:
        return
    t0 = time.time()
    tp = lib.get_item(product_id) or {}
    tl = float(tp.get("duration") or 0)
    if tl and tl <= cat_shorts.DAI_TOI_THIEU:
        _mark(source_id, opts, "success", ("shorts",), steps_by={"shorts": [
            _buoc("Cắt bản Shorts", "skip", f"Thành phẩm chỉ dài {int(tl)} giây: đăng thẳng đã là Shorts, không cắt thêm", 0)]})
        return
    st.update(shorts="running", stage="Đang cắt bản Shorts từ thành phẩm...")
    try:
        if not tl:
            raise RuntimeError("Không biết thời lượng của thành phẩm")
        src = Path(lib.source_path(product_id)[0])
        with tempfile.TemporaryDirectory(prefix="ar-shorts-") as tmp:
            dst = Path(tmp) / "shorts.mp4"
            kq = cat_shorts.cat(src, dst, opts.shorts_giay, tl, tp.get("width"), tp.get("height"))
            ten_shorts, cach_ten = _tieu_de_shorts(tp.get("title") or title, source_id, kq["tu"], kq["giay"])
            for cu in lib.shorts_chua_dang(source_id):
                lib.delete_item(cu["id"])
            out = lib.add_product(dst, ten_shorts, (tp.get("product") or {}).get("workflow") or "", source_id, float(kq["giay"]), None,
                                  description=tp.get("description") or "", hashtags=tp.get("hashtags"), thay_ban_cu=False)
        lib.danh_dau_shorts(out["id"], product_id, kq["tu"])
        cach = "đoạn ồn nhất" if kq["cach"] == "am_luong" else "không đo được tiếng, lấy đoạn ở 30% thời lượng"
        mo_ta = (f"Đoạn {_mm_ss(kq['tu'])}–{_mm_ss(kq['tu'] + kq['giay'])} ({kq['giay']} giây, {cach}), khung dọc 9:16 · tiêu đề "
                 + ("AI viết" if cach_ten == "ai" else "dự phòng (AI lỗi hoặc không có lời thoại)") + f": «{ten_shorts}»")
        st.update(shorts="done", shorts_id=out["id"], shorts_info=mo_ta)
        _mark(source_id, opts, "success", ("shorts",), steps_by={"shorts": [_buoc("Cắt bản Shorts", "done", mo_ta, time.time() - t0)]})
    except Exception as e:
        loi = _error_text(e)[:200] or "Không cắt được bản Shorts"
        st.update(shorts="error", shorts_error=loi)
        _mark(source_id, opts, "failed", ("shorts",), error=loi, steps_by={"shorts": [_buoc("Cắt bản Shorts", "error", loi, time.time() - t0)]})


def _make_fb_ngan(product_id: str, source_id: str, title: str, opts: WorkflowOptions, st: dict) -> None:
    """Công đoạn `fbngan` (28/11/2026): cắt `opts.fb_ngan_phut` phút đầu của thành phẩm dài `product_id` (kết thúc ở chỗ lặng gần mốc, `cat_shorts.cat_dau`) thành
    THÀNH PHẨM PHỤ loại "fb_ngan" để đăng Facebook (video dài khi đó chỉ lên YouTube, `tang_studio`). Bản chưa đăng cũ của video gốc bị thay. Thành phẩm không
    dài hơn mốc đủ nhiều thì bỏ qua (video dài vẫn đăng Facebook như cũ). Lỗi chỉ ghi vào công đoạn."""
    if not opts.fb_ngan:
        return
    t0 = time.time()
    tp = lib.get_item(product_id) or {}
    tl = float(tp.get("duration") or 0)
    if tl and tl < opts.fb_ngan_phut * 60 + cat_shorts.DU_DAI_TOI_THIEU:
        _mark(source_id, opts, "success", ("fbngan",), steps_by={"fbngan": [
            _buoc("Cắt bản rút gọn cho Facebook", "skip", f"Thành phẩm chỉ dài {_mm_ss(tl)}: Facebook đăng nguyên video", 0)]})
        return
    st.update(fb_ngan="running", stage=f"Đang cắt {opts.fb_ngan_phut} phút đầu cho Facebook...")
    try:
        if not tl:
            raise RuntimeError("Không biết thời lượng của thành phẩm")
        src = Path(lib.source_path(product_id)[0])
        with tempfile.TemporaryDirectory(prefix="ar-fbngan-") as tmp:
            dst = Path(tmp) / "fb.mp4"
            kq = cat_shorts.cat_dau(src, dst, opts.fb_ngan_phut, tl)
            for cu in lib.phu_chua_dang(source_id, "fb_ngan"):
                lib.delete_item(cu["id"])
            out = lib.add_product(dst, title, (tp.get("product") or {}).get("workflow") or "", source_id, float(kq["den"]), None,
                                  description=tp.get("description") or "", hashtags=tp.get("hashtags"), thay_ban_cu=False)
        lib.danh_dau_phu(out["id"], "fb_ngan", product_id, den_giay=kq["den"])
        if lib._thumb_vi_path(tp):                               # ảnh bìa riêng của thành phẩm dài dùng luôn cho bản rút gọn
            try:
                _chep_anh_vao_thanh_pham(lib._thumb_vi_path(tp), out["id"])
            except Exception:
                pass
        cach = "chỗ lặng gần mốc" if kq["cach"] == "cho_lang" else "đúng mốc (không đo được tiếng)"
        mo_ta = f"0:00–{_mm_ss(kq['den'])} ({cach}, mốc {_mm_ss(kq['moc'])}), chép luồng không mã hoá lại"
        st.update(fb_ngan="done", fb_ngan_id=out["id"], fb_ngan_info=mo_ta)
        _mark(source_id, opts, "success", ("fbngan",), steps_by={"fbngan": [_buoc("Cắt bản rút gọn cho Facebook", "done", mo_ta, time.time() - t0)]})
    except Exception as e:
        loi = _error_text(e)[:200] or "Không cắt được bản rút gọn cho Facebook"
        st.update(fb_ngan="error", fb_ngan_error=loi)
        _mark(source_id, opts, "failed", ("fbngan",), error=loi, steps_by={"fbngan": [_buoc("Cắt bản rút gọn cho Facebook", "error", loi, time.time() - t0)]})


def _bu_bia(item: dict, chua_dang: list, opts: WorkflowOptions, st: dict, chi_phu: bool = False, products: list | None = None) -> None:
    """Bù công đoạn ảnh bìa còn thiếu cho thành phẩm chưa đăng mới nhất của video gốc `item` (không dựng lại video). Mỗi lần thử tính vào bộ đếm
    `bu_buoc` TRƯỚC khi chạy, nên lỗi cũng hết lượt sau `BU_BUOC_TOI_DA` lần thay vì lặp mãi. Ngoại lệ: AI tạo ảnh đang nghỉ vì hết hạn mức (hoặc chưa có AI cho
    ảnh bìa mới) thì công đoạn ảnh bìa ĐỢI, không thử và không tốn lượt; lỗi làm AI chuyển sang nghỉ ngay trong lượt này thì trả lại lượt (`_buoc_doi_ai_anh`);
    lỗi tạm thời phía AI (báo lỗi máy chủ, đang bận) cũng trả lại lượt, tối đa `BU_TAM_THOI_TOI_DA` lần mỗi công đoạn (khoá phụ "<công đoạn>~tam").
    `products`: mọi thành phẩm của video (để không cắt lại bản phụ đã đăng, xem `_buoc_thieu`); không truyền thì tự đọc từ Kho."""
    thanh_pham = chua_dang[-1]
    st.update(status="running", stage="Đang bù ảnh bìa còn thiếu...", product_id=thanh_pham["id"])
    if products is None:
        products = [p for p in lib.list_items() if (p.get("product") or {}).get("source_id") == item["id"]]
    thieu = [k for k in _buoc_thieu(item, opts, products) if k in (BUOC_PHU if chi_phu else BUOC_CUOI_BU_TAI_CHO)]   # `chi_phu`: thành phẩm chính đã đăng, không làm lại ảnh bìa của nó
    doi = _buoc_doi_ai_anh(thieu)                                 # AI tạo ảnh vừa chuyển sang nghỉ sau lúc lập kế hoạch: đợi, không tốn lượt
    thieu = [k for k in thieu if k not in doi]
    if not thieu:
        st.update(status="skipped", stage="Chưa bù ảnh bìa: AI tạo ảnh đang nghỉ vì hết hạn mức hoặc chưa bật, sẽ bù ở lần chạy sau")
        return
    try:
        for khoa in thieu:
            lib.bu_buoc_tang(item["id"], khoa)
        tieu_de = thanh_pham.get("title") or item.get("title") or "video"
        co_ten_moi = bool(thanh_pham.get("title") and thanh_pham.get("title") != item.get("title"))
        if "newcover" in thieu:
            _make_new_cover(thanh_pham["id"], item["id"], tieu_de, opts, st, co_ten_moi=co_ten_moi)
        if "cover" in thieu:
            _make_thumb_vi(item["id"], opts, st, tieu_de=tieu_de if co_ten_moi else None)
        if "shorts" in thieu:
            _make_shorts(thanh_pham["id"], item["id"], tieu_de, opts, st)
        if "fbngan" in thieu:
            _make_fb_ngan(thanh_pham["id"], item["id"], tieu_de, opts, st)
        loi = st.get("cover_error") if st.get("cover") == "error" else (st.get("note") if st.get("thumb_vi") == "error" else
                                                                         (st.get("shorts_error") if st.get("shorts") == "error" else
                                                                          (st.get("fb_ngan_error") if st.get("fb_ngan") == "error" else None)))
        if loi:
            # Lỗi tạm thời của AI chứ không phải của video thì trả lại lượt đã tính: (1) lần ĐẦU gặp hết hạn mức chỉ biết sau khi thử (Gemini báo rồi mới nghỉ),
            # nên công đoạn ảnh bìa lỗi mà AI giờ đang nghỉ thì luôn trả; (2) AI báo lỗi máy chủ / đang bận (`*_tam_thoi`) thì trả tối đa `BU_TAM_THOI_TOI_DA` lần
            hong = [k for k, h in (("newcover", st.get("cover") == "error"), ("cover", st.get("thumb_vi") == "error")) if h and k in thieu]
            doi = _buoc_doi_ai_anh(hong)
            dem = item.get("bu_buoc") or {}
            tra_lai = False
            for khoa in hong:
                if khoa in doi:
                    lib.bu_buoc_tang(item["id"], khoa, -1)
                    tra_lai = True
                elif st.get("cover_tam_thoi" if khoa == "newcover" else "thumb_vi_tam_thoi") and int(dem.get(khoa + "~tam") or 0) < BU_TAM_THOI_TOI_DA:
                    lib.bu_buoc_tang(item["id"], khoa, -1)
                    lib.bu_buoc_tang(item["id"], khoa + "~tam")
                    tra_lai = True
            st.update(status="error", error=str(loi)[:300] + (" (lỗi tạm thời phía AI: không tính lượt tự bù, lần chạy sau thử lại)" if tra_lai else ""))
            return
        lib.bu_buoc_xoa(item["id"], thieu)
        st.update(status="done", stage="Đã bù ảnh bìa" if not {"shorts", "fbngan"} & set(thieu) else "Đã bù công đoạn còn thiếu")
    except Exception as e:                                       # một video lỗi không chặn các video còn lại
        st.update(status="error", error=_error_text(e)[:300] or "Không bù được ảnh bìa")


def _ghi_cong_doan_tu_tac_vu(item: dict, opts: WorkflowOptions, job: dict) -> None:
    """Ghi công đoạn (Dịch, Lồng tiếng, Dựng, Kiểm tra, Chỉnh sửa) từ tác vụ lồng tiếng đã xong khi CHƯA ghi theo đúng tác vụ đó. Tác vụ được chạy tiếp
    bằng tay (nút "Chạy tiếp", sau khi bị cắt ngang hay tạm dừng) không có quy trình nào chờ nó, nên trước đây xong rồi mà công đoạn vẫn "Chờ" (27/11/2026:
    trang Kết quả ghi Dịch "Chờ" trong khi đã lồng tiếng xong), cổng Studio chặn và `_dat_lai_buoc_thieu` có thể làm lại từ Dịch (dựng lại cả video).
    Chỉ là sổ ghi nhận: lỗi ở đây không được làm hỏng việc lưu thành phẩm đi sau."""
    try:
        da = item.get("stages") or {}
        giong = da.get("voice") or {}
        if giong.get("status") == "success" and giong.get("job_id") == job.get("id"):
            return
        _mark_job_result(item["id"], opts, job, giu_loi_goc=(da.get("transcript") or {}).get("status") == "success")
    except Exception:
        pass


def _lam_not(item: dict, opts: WorkflowOptions, name: str, st: dict) -> None:
    """Làm nốt việc còn lại của video đã dựng xong mà chưa có thành phẩm, TRƯỚC khi lấy video mới: lưu thành phẩm từ tác vụ lồng tiếng còn file
    (không dựng lại). Quy trình chỉ xử lý video và lưu thành phẩm; đăng là việc của tầng Studio."""
    fresh = lib.get_item(item["id"])
    products = [p for p in lib.list_items() if (p.get("product") or {}).get("source_id") == item["id"]]
    plan = _ke_hoach_lam_not(fresh, products, opts) if fresh else None
    if plan == "bu_bia":
        chua_dang = _thanh_pham_chua_dang(products)
        _bu_bia(fresh, chua_dang or _thanh_pham_goc_cho_phu(products), opts, st, chi_phu=not chua_dang, products=products)
        return
    if plan != "luu":                                            # trong lúc chờ đã có người lưu thành phẩm
        st.update(status="skipped", stage="Không còn gì để làm nốt")
        return
    st.update(status="running", stage="Đang lưu thành phẩm...")
    try:
        job = _job_con_video(fresh)
        _ghi_cong_doan_tu_tac_vu(fresh, opts, job)
        _save_product(job, fresh, name, st, opts)
        if not st.get("product_id"):
            st.update(status="error", error=(st.get("note") or "Không lưu được thành phẩm").strip())
            return
        st.update(status="done", stage="Đã lưu thành phẩm")
    except Exception as e:                                       # một video lỗi không chặn các video còn lại
        st.update(status="error", error=_error_text(e)[:300] or "Không làm nốt được")


def _public_run(r: dict) -> dict:
    out = {k: r.get(k) for k in ("id", "status", "trigger", "started_at", "finished_at", "items", "ok", "failed", "skipped", "error", "stage", "crawl", "note")}
    out["cancel"] = bool(r.get("cancel"))                        # đã bấm Huỷ, đang chờ bước hiện tại dừng: giao diện hiện "Đang huỷ..." thay vì như chưa bấm
    return out


def _cat_theo_gioi_han_kho(todo: list, run: dict, wf_id: str | None = None) -> list:
    """Lần chạy TỰ ĐỘNG chỉ xử lý video MỚI cho vừa giới hạn thành phẩm chờ đăng (`tang.services.gioi_han_kho`, 26/11/2026: người dùng muốn đỡ tốn
    ổ cứng), đếm theo CHÍNH quy trình `wf_id` từ 27/11/2026 (trước đó cả Kho: một quy trình dồn hàng chặn mọi quy trình khác). Đã đủ thì không xử lý video mới nào và ghi `note` + `gioi_han` (lần chạy được ghi vào lịch sử để biết vì sao
    không chạy). Video LÀM LẠI (`_la_lam_lai`) không bị cắt: nó thay thành phẩm đang chờ chứ không thêm, và chính thành phẩm kẹt đó đang làm đầy
    giới hạn (trước 27/11/2026 bị cắt như video mới nên kẹt vĩnh viễn). Lỗi khi đếm chỉ bỏ qua giới hạn, không chặn việc xử lý."""
    try:
        het = lib.thieu_cho(lib.O_DIA_XU_LY_TOI_THIEU)     # ổ gần đầy: dựng video cần chỗ cho file tạm, không xử lý video nào (kể cả làm lại)
        if het:
            run["gioi_han"] = True
            run["note"] = f"{het}: không xử lý video nào cho tới khi giải phóng chỗ (đăng rồi dọn video Hoàn thành, hoặc loại bỏ video không dùng)."
            return []
        from backend.tang.services import gioi_han_kho
        con = gioi_han_kho.con_duoc_xu_ly(wf_id)
        if con is None:
            return todo
        pm = _product_map()
        lai = {i["id"] for i in todo if _la_lam_lai(i, pm)}
        moi = [i for i in todo if i["id"] not in lai]
        if con >= len(moi):
            return todo
        n = gioi_han_kho.doc()["cho_dang"]
        run["gioi_han"] = True
        pham_vi = "Quy trình này" if wf_id else "Cả Kho"
        run["note"] = (f"{pham_vi} đã có từ {n} thành phẩm chờ đăng: không xử lý video mới cho tới khi đăng bớt (giới hạn tồn thành phẩm)." if con <= 0
                       else f"Chỉ xử lý {con} video mới cho vừa giới hạn {n} thành phẩm chờ đăng của {pham_vi.lower()}.")
        if lai:
            run["note"] += f" Vẫn làm lại {len(lai)} video để thay thành phẩm đang chờ (không làm tăng số thành phẩm)."
        giu = lai | {i["id"] for i in moi[:max(0, con)]}
        return [i for i in todo if i["id"] in giu]
    except Exception:
        return todo


def _run(wf: dict, run: dict) -> None:
    global _active
    try:
        opts = WorkflowOptions(**wf["options"])
        sources, profiles = wf.get("sources") or [], _crawl_profiles(wf)
        try:                                                     # video đã đăng mà bị đặt về "chưa xử lý": về "xong", không dựng lại (`khoi_phuc_video_da_dang`)
            kp = khoi_phuc_video_da_dang()
            if kp:
                run["note"] = f"Khôi phục {len(kp)} video đã đăng bị đặt về chưa xử lý (không dựng lại)."
        except Exception:
            pass
        # Quy trình CHỈ lấy video có sẵn trong Kho (lấy video từ kênh là việc của tầng Lưu trữ). Video đã dựng xong mà chưa có thành phẩm được lưu
        # thành phẩm TRƯỚC (không dựng lại), rồi mới tới video mới; cả hai chung một giới hạn `limit` video mỗi lần.
        limit = int(wf.get("limit") or 5)
        if run.get("only_ids"):                                  # người dùng chỉ định video: chạy đúng các video đó, không làm nốt video khác, không theo `limit`
            finishing = []
            ids = list(run["only_ids"])
            if opts.split_over_min and not run["cancel"]:        # video dài được chỉ định thì thay bằng các phần của nó (đúng thứ tự)
                for goc, phan in _chia_cac_video_dai(sources, profiles, wf["id"], opts, run, chi_ma=ids):
                    ids = [x for m in ids for x in (phan if m == goc else [m])]
            todo = [] if run["cancel"] else _chon_theo_ma(ids, sources, profiles, wf["id"])
        else:
            if opts.split_over_min and not run["cancel"]:
                _chia_cac_video_dai(sources, profiles, wf["id"], opts, run)
            if not run["cancel"] and (run["trigger"] != "auto" or in_window(wf.get("schedule") or {}, time.time())):
                try:
                    da_dat = _dat_lai_buoc_thieu(sources, profiles, opts, wf["id"], limit)
                    if da_dat:
                        run["note"] = " ".join(x for x in (run.get("note"), f"Đã đặt lại {len(da_dat)} video có thành phẩm chưa đăng mà thiếu công đoạn, "
                                                                            "sẽ làm lại từ công đoạn thiếu.") if x)
                except Exception as e:                           # chỉ là bù thêm: lỗi không được chặn việc xử lý video bình thường
                    run["note"] = f"Không kiểm được công đoạn thiếu của thành phẩm: {_error_text(e)[:100]}"
            tat_ca = [] if run["cancel"] else _can_lam_not(sources, profiles, opts, wf["id"])
            pm_lam_not = _product_map()
            phu = sorted((i for i in tat_ca if _chi_bu_phu(i, pm_lam_not.get(i["id"]) or [], opts)),
                         key=lambda i: _da_dang_dau_do(pm_lam_not.get(i["id"]) or []))[:BU_PHU_MOI_LAN]   # video chưa đăng ở đâu trước (sắp đến lượt đăng)
            ma_phu = {i["id"] for i in phu}
            khac = [i for i in tat_ca if i["id"] not in ma_phu and not _chi_bu_phu(i, pm_lam_not.get(i["id"]) or [], opts)][:limit]
            finishing = phu + khac
            todo = [] if run["cancel"] else _xep_cho_xu_ly(wf, _eligible_items(sources, profiles, wf["id"]))[: max(0, limit - len(khac))]
            if run["trigger"] == "auto" and todo:
                todo = _cat_theo_gioi_han_kho(todo, run, wf["id"])
        run["items"] = [{"id": i["id"], "title": i.get("title") or "", "platform": i.get("platform") or "", "status": "queued",
                         "job_id": None, "percent": None, "stage": None, "error": None, "finishing": n < len(finishing)}
                        for n, i in enumerate(finishing + todo)]
        sched = wf.get("schedule") or {}
        for item, st in zip(finishing + todo, run["items"]):
            if run["cancel"]:
                st["status"] = "cancelled"
                continue
            # Lần tự chạy: hết khung giờ thì không bắt đầu video mới (video đang dở vẫn chạy xong), phần còn lại chờ lần tới
            if run["trigger"] == "auto" and not in_window(sched, time.time()):
                st.update(status="skipped", stage="Hết khung giờ chạy")
                run["note"] = f"Dừng nhận video mới vì hết khung giờ chạy ({sched.get('window_from')} đến {sched.get('window_to')}); các video còn lại chờ lần tới."
                continue
            if st["finishing"]:
                _lam_not(item, opts, wf["name"], st)
            else:
                _process_item(item, opts, wf["name"], st, run)
        run["status"] = "paused" if run.get("tam_dung") else "cancelled" if run["cancel"] else "done"
    except Exception as e:                                       # không để luồng chết im lặng
        run["status"], run["error"] = "error", _error_text(e)[:200]
    finally:
        run["finished_at"] = time.time()
        counts = [i["status"] for i in run["items"]]
        run["ok"], run["failed"] = counts.count("done"), counts.count("error")
        run["skipped"] = len([c for c in counts if c in ("skipped", "paused")])
        try:
            with _lock:
                _active = None
                # Lần tự chạy mà không có video nào chờ thì không ghi lịch sử (tránh đầy lịch sử các lần chạy rỗng)
                if run["items"] or run["trigger"] != "auto" or run["error"] or run.get("crawl") or run.get("gioi_han"):
                    wfs = _load()
                    w = next((x for x in wfs if x.get("id") == wf["id"]), None)
                    if w is not None:
                        w["history"] = [_public_run(run), *(w.get("history") or [])][:HISTORY_MAX]
                        _save(wfs)
        except Exception:
            pass
        try:                                                     # máy rảnh: lần chờ đầu hàng chạy ngay, không đợi lượt của bộ định giờ
            with _lock:
                con_cho = bool(_doc_hang_cho())
            if con_cho:
                threading.Thread(target=_chay_hang_cho_nen, daemon=True, name="quy-trinh-hang-cho").start()
        except Exception:
            pass


# ---------------------------------------------------------------- hàng đợi quy trình
def _doc_hang_cho() -> list:
    """Hàng đợi (gọi khi đã giữ `_lock`): [{id, wf_id, trigger, only_ids, queued_at}], đầu danh sách chạy trước."""
    ds = doc_json(HANG_CHO_FILE, "hàng đợi quy trình")
    return [m for m in ds if isinstance(m, dict) and m.get("id") and m.get("wf_id")] if isinstance(ds, list) else []


def _ghi_hang_cho(ds: list) -> None:
    ghi_json(HANG_CHO_FILE, ds, "hàng đợi quy trình")


def _cong_khai_cho(m: dict, vi_tri: int) -> dict:
    """Lần chạy đang chờ, cùng dạng `_public_run` (trạng thái `queued`) để giao diện và tầng Xử lý đọc như một lần chạy."""
    return {"id": m["id"], "status": "queued", "trigger": m.get("trigger") or "manual", "started_at": None, "finished_at": None, "items": [],
            "ok": 0, "failed": 0, "skipped": 0, "error": None, "stage": None, "crawl": None, "note": None, "cancel": False,
            "queued_at": m.get("queued_at"), "vi_tri": vi_tri, "so_video": len(m["only_ids"]) if m.get("only_ids") else None}


def _vao_hang_cho(wf_id: str, trigger: str, chon: list | None, dau: dict | None = None) -> dict:
    """Thêm một lần chạy vào CUỐI hàng (gọi khi đã giữ `_lock`). Đã có lần chờ cùng quy trình và cùng lựa chọn video thì trả lần đó (không chạy trùng).
    `dau`: lần chờ vừa lấy ra mà máy lại bận trước khi kịp bắt đầu: trả về ĐẦU hàng để giữ thứ tự."""
    ds = _doc_hang_cho()
    if dau is not None:
        ds.insert(0, dau)
        _ghi_hang_cho(ds)
        return _cong_khai_cho(dau, 1)
    for n, m in enumerate(ds):
        if m["wf_id"] == wf_id and (m.get("only_ids") or None) == (chon or None):
            return _cong_khai_cho(m, n + 1)
    if len(ds) >= HANG_CHO_TOI_DA:
        raise HTTPException(409, f"Hàng đợi đã có {HANG_CHO_TOI_DA} lần chạy, hãy chờ bớt hoặc bỏ bớt lần chờ.")
    m = {"id": tao_ma_moi(), "wf_id": wf_id, "trigger": trigger, "only_ids": list(chon) if chon else None, "queued_at": time.time()}
    ds.append(m)
    _ghi_hang_cho(ds)
    return _cong_khai_cho(m, len(ds))


def _ket_thuc_cho(m: dict, status: str, loi: str | None) -> dict:
    """Ghi lại lần chờ kết thúc mà không chạy (`cancelled`: người dùng bỏ; `error`: không bắt đầu được), giữ 50 lần gần nhất."""
    bay_gio = time.time()
    pub = {**_cong_khai_cho(m, 0), "status": status, "error": loi, "started_at": bay_gio, "finished_at": bay_gio}
    _hang_cho_ket_thuc[m["id"]] = pub
    while len(_hang_cho_ket_thuc) > 50:
        _hang_cho_ket_thuc.pop(next(iter(_hang_cho_ket_thuc)))
    return pub


def _ghi_lich_su(wf_id: str, pub: dict) -> None:
    """Thêm một dòng vào lịch sử chạy của quy trình (lần chờ không bắt đầu được: người dùng thấy lý do ở đó). Lỗi ghi thì bỏ qua."""
    try:
        with _lock:
            wfs = _load()
            w = next((x for x in wfs if x.get("id") == wf_id), None)
            if w is not None:
                w["history"] = [pub, *(w.get("history") or [])][:HISTORY_MAX]
                _save(wfs)
    except Exception:
        pass


def chay_hang_cho() -> bool:
    """Máy rảnh thì bắt đầu lần chạy ĐẦU hàng đợi (gọi khi một lần chạy xong và ở mỗi lượt của bộ định giờ). Lần nào không bắt đầu được (quy trình đã
    xoá, video đã chọn không còn chờ, thiếu công cụ) thì bỏ, ghi lý do vào lịch sử của quy trình và thử lần kế. Trả True nếu đã bắt đầu một lần chạy."""
    global _dang_bat_dau
    while True:
        with _lock:
            if _active or _dang_bat_dau is not None:
                return False
            ds = _doc_hang_cho()
            if not ds:
                return False
            m = ds.pop(0)
            _ghi_hang_cho(ds)
            _dang_bat_dau = m
        try:
            pub = run_now(m["wf_id"], m.get("trigger") or "manual", m.get("only_ids"), _tu_hang_cho=m)
        except Exception as e:                                   # không bắt đầu được: bỏ lần này, sang lần kế
            with _lock:
                _dang_bat_dau = None
                ket = _ket_thuc_cho(m, "error", f"Không bắt đầu được từ hàng đợi: {_error_text(e)[:200]}")
            _ghi_lich_su(m["wf_id"], ket)
            continue
        with _lock:
            _dang_bat_dau = None
        return pub.get("status") != "queued"                     # máy vừa bận lại: lần này đã về đầu hàng


def _chay_hang_cho_nen() -> None:
    try:
        chay_hang_cho()
    except Exception:
        pass                                                     # đọc hàng đợi lỗi: bộ định giờ thử lại ở lượt sau


def run_now(wf_id: str, trigger: str = "manual", item_ids: list | None = None, _tu_hang_cho: dict | None = None) -> dict:
    """Bắt đầu một lần chạy. Máy đang chạy quy trình khác (hoặc còn lần chờ trước đó) thì lần này vào HÀNG ĐỢI và tự chạy khi tới lượt (20/11/2026;
    trước đây lỗi 409): trả lần chờ (`status: "queued"`, `vi_tri`). Bấm chạy lại đúng quy trình đang chạy (không chọn video) thì trả lại lần đó.
    `item_ids` (mã mục Kho) = chỉ xử lý đúng các video đã chọn; không video nào còn đủ điều kiện thì lỗi 422 (không bắt đầu lần chạy rỗng).
    `_tu_hang_cho`: lần chờ `chay_hang_cho` vừa lấy ra: lần chạy mang đúng mã của nó; máy lại bận thì nó về đầu hàng."""
    global _active
    lib.require_library()
    chon = None
    if item_ids:
        with _lock:
            wf0 = _find(_load(), wf_id)
        chon = [i["id"] for i in _chon_theo_ma(item_ids, wf0.get("sources") or [], _crawl_profiles(wf0), wf_id)]
        if not chon:
            raise HTTPException(422, "Các video đã chọn không còn chờ xử lý trong quy trình này (đã xong, đang chạy, hết số lần thử, mất file hoặc không thuộc nguồn của quy trình).")
    with _lock:
        wfs = _load()
        wf = _find(wfs, wf_id)
    if trigger == "auto" and wf.get("tam_dung"):
        raise HTTPException(409, f"Quy trình «{wf.get('name') or ''}» đang tạm dừng: bấm Chạy tiếp ở Việc lịch › Xử lý video.")
    wf_opts = wf.get("options") or {}
    if wf_opts.get("mode") != "original":                        # giữ video gốc thì không cần ffmpeg/giọng đọc (trừ khi chỉnh sửa tự động)
        _yeu_cau_bien_tap()
        if not _tts_installed():
            raise HTTPException(503, "Chưa cài edge-tts. Chạy: pip install -r requirements-local.txt")
    elif wf_opts.get("auto_edit"):
        _yeu_cau_bien_tap()
    cho = None
    with _lock:
        wfs = _load()
        wf = _find(wfs, wf_id)
        if _tu_hang_cho is None and chon is None and _active == wf_id and wf_id in _runs:
            return _public_run(_runs[wf_id])
        if _active or (_tu_hang_cho is None and (_dang_bat_dau is not None or _doc_hang_cho())):
            cho = _vao_hang_cho(wf_id, trigger, chon, dau=_tu_hang_cho)
            go_hang = not _active                                # máy rảnh mà còn lần chờ trước: lần này xếp sau chúng, đẩy hàng chạy ngay
        else:
            run = {"id": (_tu_hang_cho or {}).get("id") or tao_ma_moi(), "status": "running", "trigger": trigger, "started_at": time.time(),
                   "finished_at": None, "cancel": False, "items": [], "ok": 0, "failed": 0, "skipped": 0, "error": None,
                   "stage": None, "crawl": None, "only_ids": chon}
            _runs[wf_id] = run
            _active = wf_id
            wf = json.loads(json.dumps(wf))                      # bản sao: sửa cấu hình trong lúc chạy không ảnh hưởng lần này
    if cho is not None:
        if go_hang:
            threading.Thread(target=_chay_hang_cho_nen, daemon=True, name="quy-trinh-hang-cho").start()
        return cho
    threading.Thread(target=_run, args=(wf, run), daemon=True).start()
    return _public_run(run)


# ---------------------------------------------------------------- nút chạy tay ở tab Quy trình dùng chung các hàm trên
def _run_transcript_job(job: dict, item: dict, lang_hint: str | None, force_asr: bool = False, form_hard: dict | None = None) -> None:
    try:
        job["status"] = "running"
        lang_hint = lang_hint or lib.src_lang_of(item)[0]
        form = form_hard or {}
        hard = hard_plan(item, bool(form.get("on")), form.get("pos"), form.get("lang"), lang_hint)
        cues, lang, by = gather_cues(item, lang_hint, job=job, force_asr=force_asr, hard=hard)
        if not cues:
            raise RuntimeError(NO_CUES_MESSAGE)
        result = {"lang": lang, "cues": cues, "by": by}
        if job.get("ghi_chu_moc") and str(by).startswith("moc:"):
            result["ghi_chu"] = job["ghi_chu_moc"]                   # lời theo mốc phụ đề: bao nhiêu câu Meta điền / OCR, lô lệch mốc (`moc_phu_de.run`)
        if by == "ocr" and job.get("read_failed"):
            result["failed"] = int(job["read_failed"])               # số lần hỏi DeepSeek hỏng hẳn nên một đoạn chữ bị thiếu
        job.update(status="done", percent=100.0, stage="Hoàn tất", result=result)
    except Exception as e:
        job.update(status="error", error=_error_text(e)[:300] or "Lỗi không rõ")


def start_transcript_job(item_id: str, lang_hint: str | None, force_asr: bool = False, form_hard: dict | None = None) -> dict:
    """Tác vụ lấy lời gốc của một mục Kho (bản đã lưu → phụ đề YouTube → chữ in trên hình nếu video có phụ đề cứng → nhận dạng
    giọng nói / Meta AI) có tiến độ và huỷ được qua /api/edit/jobs/{id}; kết quả {lang, cues, by, failed}. Cùng hàm `gather_cues`
    với quy trình theo lịch. `form_hard` = {"on", "pos", "lang"}: ô "có phụ đề in trên hình" ở form (thông số của video đè lên)."""
    lib.require_library()
    _yeu_cau_bien_tap()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    _audio_path_of(item)                                         # 404 sớm nếu file đã mất
    job = _tac_vu_moi("stt", item.get("title") or "")
    threading.Thread(target=_run_transcript_job, args=(job, item, lang_hint, force_asr, form_hard), daemon=True).start()
    return {"id": job["id"]}


def _watch_job(item_id: str, opts: WorkflowOptions, jid: str) -> None:
    """Ghi trạng thái công đoạn khi tác vụ lồng tiếng chạy từ giao diện kết thúc (không có quy trình theo lịch theo dõi nó)."""
    job = None
    while True:
        job = _cac_tac_vu.get(jid)
        if job is None or job["status"] in ("done", "error", "paused"):
            break
        time.sleep(2)
    if job is not None:
        _mark_job_result(item_id, opts, job)


def theo_doi_chay_tiep(item_id: str, jid: str) -> bool:
    """Nút "Chạy tiếp" tác vụ lồng tiếng của một video Kho (`POST /api/dub/jobs/{mã}/resume`): không có quy trình nào chờ tác vụ đó, nên ghi công đoạn
    khi nó xong (`_ghi_cong_doan_tu_tac_vu`) theo quy trình ghi trên video (`flow.by`; tên đã lệch thì như trang Kết quả, `san_sang._tim_quy_trinh`).
    Không tìm được quy trình (chạy tay) thì thôi. Trả True khi đã bắt đầu theo dõi. Lỗi chỉ bỏ qua: chỉ là sổ ghi nhận."""
    try:
        from backend.tang.services import san_sang
        ten = ((lib.get_item(item_id) or {}).get("flow") or {}).get("by")
        wf = san_sang._tim_quy_trinh(ten) if ten else None
        if not wf:
            return False
        opts = WorkflowOptions(**wf["options"])
    except Exception:
        return False

    def cho() -> None:
        while True:
            job = _cac_tac_vu.get(jid)
            if job is None or job["status"] in ("done", "error", "paused"):
                break
            time.sleep(2)
        item = lib.get_item(item_id)
        if job is not None and item:
            _ghi_cong_doan_tu_tac_vu(item, opts, job)

    threading.Thread(target=cho, daemon=True, name=f"clipnest-watch-tiep-{jid}").start()
    return True


MANUAL_NAME = "Chạy tay"           # tên nhóm thành phẩm của video chạy tay (Kho: AutoReup / Thành phẩm: Chạy tay)


def process_now(item_id: str, opts: WorkflowOptions, cues: list | None = None, cues_lang: str | None = None,
                cues_by: str | None = None, music=None, music_volume: float = 0.25, make_zip: bool = True,
                mux_video: bool = False) -> dict:
    """Chạy ngay một mục Kho với bộ tuỳ chọn `opts` (nút chạy tay): dựng yêu cầu bằng `_build_request` (cùng quy tắc với quy
    trình theo lịch) rồi tạo tác vụ lồng tiếng. Trả {"id": mã tác vụ, "info": ngữ cảnh để hiện kết quả}."""
    lib.require_library()
    _yeu_cau_bien_tap()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    flow = lib.public_item(item)["flow"]
    if flow and flow["status"] == "running":
        raise HTTPException(409, "Video đang trong quy trình, hãy chờ xong hoặc huỷ trước.")
    req, info = _build_request(item, opts, None, cues, cues_lang, cues_by)
    if cues and cues_by != "subtitles":                          # lời đã duyệt hoặc đã nhận dạng: lưu cạnh video để chạy lại khỏi làm lại
        lib.save_cues(item_id, cues_lang, cues, by=cues_by if cues_by in ("meta", "ocr", "asr", "grok", "qwen") else None)
    if music is not None:
        req.music, req.music_volume = music, music_volume
    req.make_zip, req.mux_video = make_zip, mux_video
    done_job = long_tieng.reusable_job(item_id, req)
    if done_job:                                                 # đã xử lý xong đúng yêu cầu này: lấy thành phẩm cũ ra, không làm lại
        return {"id": done_job, "info": info, "reused": True}
    _mark(item_id, opts, "success", ("transcript", "gender"))
    jid = create_dub_job(req)
    threading.Thread(target=_watch_job, args=(item_id, opts, jid), daemon=True, name=f"clipnest-watch-{jid}").start()
    return {"id": jid, "info": info}


def lookup(wf_id: str | None = None, name: str | None = None) -> dict | None:
    """Quy trình theo lịch theo mã hoặc theo tên (trùng tên thì lấy cái đầu): {"id", "name", "options"} với options đủ mọi
    trường (cùng dạng với lúc ghi nhận công đoạn, để chữ ký của quy trình chuẩn so khớp được); None nếu không có."""
    with _lock:
        w = next((x for x in _load() if (wf_id and x.get("id") == wf_id) or (not wf_id and name and x.get("name") == name)), None)
    if w is None:
        return None
    try:
        options = WorkflowOptions(**(w.get("options") or {})).model_dump()
    except Exception:
        return None
    return {"id": w["id"], "name": w.get("name") or "", "options": options}


def lich_cac_quy_trinh() -> list:
    """[{id, name, schedule}] của mọi quy trình: chỉ đọc cấu hình (nhẹ, không kèm lịch sử chạy như `get_overview`). Dùng cho cảnh báo lịch trùng ở Cần chú ý."""
    with _lock:
        return [{"id": w["id"], "name": w.get("name") or "", "schedule": dict(w.get("schedule") or {})} for w in _load()]


# ---------------------------------------------------------------- gán tay video vào quy trình
_TRANG_THAI_FLOW = {"done": "đã xử lý xong", "error": "xử lý lỗi", "paused": "đang tạm dừng", "running": "đang xử lý"}


def quy_trinh_cua_muc(item: dict) -> dict | None:
    """Quy trình đang "có" video này, theo thứ tự: (1) đã gán tay (`assigned`), (2) đã/đang được một quy trình xử lý, dấu `flow` (`flow`; `id`/`name` là None
    khi chạy tay ở tab Quy trình), (3) nằm trong nguồn của một quy trình nên nó sẽ tự lấy (`source`). Không thuộc quy trình nào thì None.
    Mã quy trình gán tay mà quy trình đã bị xoá thì coi như chưa gán (xét tiếp theo nguồn)."""
    with _lock:
        wfs = _load()
    return _quy_trinh_cua_muc(item, wfs)


def _quy_trinh_cua_muc(item: dict, wfs: list) -> dict | None:
    """`quy_trinh_cua_muc` với danh sách quy trình đã đọc sẵn (dùng lặp cho cả Kho mà không đọc lại cấu hình mỗi mục)."""
    by_id = {w["id"]: w for w in wfs}
    gan = item.get("workflow_id")
    if gan and gan in by_id:
        return {"id": gan, "name": by_id[gan].get("name") or "", "reason": "assigned"}
    flow = item.get("flow") if isinstance(item.get("flow"), dict) else {}
    if flow.get("status"):
        ten = flow.get("by") or None
        w = next((x for x in wfs if ten and x.get("name") == ten), None)
        return {"id": w["id"] if w else None, "name": ten, "reason": "flow", "status": flow["status"]}
    thu = {k: v for k, v in item.items() if k != "workflow_id"}          # quy trình đã gán bị xoá: so nguồn như video chưa gán
    for w in wfs:
        if _matches(thu, w.get("sources") or [], _crawl_profiles(w), w["id"]):
            return {"id": w["id"], "name": w.get("name") or "", "reason": "source"}
    return None


LOC_KHAC = "khac"


def ma_muc_theo_quy_trinh(chon: str) -> set:
    """Mã các mục Kho thuộc quy trình `chon` (mã quy trình), hoặc KHÔNG thuộc quy trình nào đang có khi `chon` = `LOC_KHAC` (bộ lọc Quy trình ở trang Kho,
    29/11/2026, người dùng: "cho lọc theo quy trình", "cái nào không có trong quy trình thì ở mục khác"). Video gốc: theo `quy_trinh_cua_muc` (gán tay,
    quy trình đã xử lý nó theo tên, rồi nguồn; quy trình đã xoá thì coi như không có); thành phẩm: quy trình ghi trên thành phẩm (`product.workflow`), không
    có hoặc đã xoá thì theo video gốc của nó. Chỉ đọc; đọc cấu hình quy trình một lần cho cả Kho."""
    with _lock:
        wfs = _load()
    ten_ma = {w.get("name"): w["id"] for w in wfs if w.get("name")}
    items = lib.list_items()
    theo_ma = {i.get("id"): i for i in items}
    nho: dict = {}

    def cua(item: dict) -> str | None:
        ma = item.get("id")
        if ma in nho:
            return nho[ma]
        nho[ma] = None                                            # chặn vòng lặp dữ liệu lạ (thành phẩm trỏ về chính nó)
        sp = item.get("product") if isinstance(item.get("product"), dict) else None
        if sp:
            kq = ten_ma.get(sp.get("workflow") or "")
            if not kq and sp.get("source_id") in theo_ma:
                kq = cua(theo_ma[sp["source_id"]])
        else:
            kq = (_quy_trinh_cua_muc(item, wfs) or {}).get("id")
        nho[ma] = kq
        return kq

    if chon == LOC_KHAC:
        return {i["id"] for i in items if i.get("id") and not cua(i)}
    return {i["id"] for i in items if i.get("id") and cua(i) == chon}


def _canh_bao_da_co_quy_trinh(cur: dict, dich: str) -> str:
    ten = f"«{cur['name']}»" if cur.get("name") else None
    if cur["reason"] == "assigned":
        return f"Video này đã được gán vào quy trình {ten}. Chuyển sang «{dich}» thì {ten} sẽ không lấy video này nữa."
    if cur["reason"] == "flow":
        tt = _TRANG_THAI_FLOW.get(cur.get("status"), "đã qua quy trình")
        nguoi = f"quy trình {ten}" if ten else "tab Quy trình (chạy tay)"
        return (f"Video này {tt} bằng {nguoi}. Chuyển sang «{dich}» KHÔNG làm cho nó chạy lại: quy trình chỉ lấy video chưa xử lý hoặc xử lý lỗi. "
                "Muốn xử lý lại thì dùng «Đặt lại» ở tab Quy trình trước.")
    return f"Video này nằm trong nguồn của quy trình {ten} nên quy trình đó sẽ tự lấy nó. Chuyển sang «{dich}» thì {ten} sẽ không lấy video này nữa."


def thong_tin_gan(item_id: str) -> dict:
    """Cho hộp thoại "Chuyển vào quy trình": quy trình hiện có của video (hoặc None) và danh sách quy trình để chọn."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong Kho")
    with _lock:
        wfs = _load()
    return {"current": quy_trinh_cua_muc(item),
            "workflows": [{"id": w["id"], "name": w.get("name") or "", "mode": (w.get("options") or {}).get("mode") or "dub",
                           "sources": w.get("sources") or []} for w in wfs]}


def gan_vao_quy_trinh(item_id: str, wf_id: str, force: bool = False) -> dict:
    """Chuyển video vào quy trình `wf_id` (chỉ quy trình đó lấy nó từ đây, kể cả khi kênh của nó không nằm trong nguồn nào).
    Video ĐÃ có quy trình (đã gán, đã xử lý hoặc khớp nguồn của quy trình khác) thì KHÔNG đổi mà trả `ok: False` kèm `conflict` và `message`
    để giao diện cảnh báo; chỉ đổi khi `force`. Video đã thuộc đúng quy trình đích thì không làm gì (`changed: False`)."""
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong Kho")
    with _lock:
        wf = _find(_load(), wf_id)
    pub = lib.public_item(item)
    if pub["product"] or item.get("platform") in (lib.PRODUCT_PLATFORM, "ClipNest"):
        raise HTTPException(400, "Thành phẩm không chuyển vào quy trình được: quy trình chỉ xử lý video gốc.")
    if pub["excluded"]:
        raise HTTPException(400, "Video đã loại bỏ: khôi phục và lưu lại video trước khi chuyển vào quy trình.")
    if pub["missing"]:
        raise HTTPException(400, "File video không còn trong Kho, quy trình không xử lý được.")
    if (item.get("flow") or {}).get("status") == "running":
        raise HTTPException(409, "Video đang được xử lý, hãy chờ xong hoặc huỷ trước khi chuyển quy trình.")
    ten = wf.get("name") or ""
    dich = {"id": wf["id"], "name": ten}
    cur = quy_trinh_cua_muc(item)
    if cur and cur["id"] == wf["id"]:                                    # đã thuộc quy trình đích: không cần ghi gì
        return {"ok": True, "changed": False, "workflow": dich, "current": cur,
                "message": f"Video này đã thuộc quy trình «{ten}» rồi."}
    if cur and not force:
        return {"ok": False, "workflow": dich, "conflict": cur, "message": _canh_bao_da_co_quy_trinh(cur, ten)}
    lib.set_workflow(item_id, wf["id"])
    return {"ok": True, "changed": True, "workflow": dich, "replaced": cur}


def bo_gan_quy_trinh(item_id: str) -> dict:
    """Gỡ gán tay: video trở lại được chọn theo nguồn của các quy trình như trước."""
    lib.require_library()
    if not lib.get_item(item_id):
        raise HTTPException(404, "Không tìm thấy video trong Kho")
    lib.set_workflow(item_id, None)
    return {"ok": True}


def dang_tam_dung(wf_id: str) -> bool:
    """Quy trình đang tạm dừng (nút "Tạm dừng"): lịch riêng và việc lịch tầng Xử lý không tự chạy nó cho tới khi bấm "Chạy tiếp"."""
    with _lock:
        w = next((x for x in _load() if x.get("id") == wf_id), None)
    return bool(w and w.get("tam_dung"))


def tam_dung(wf_id: str) -> dict:
    """Nút "Tạm dừng" của một quy trình (27/11/2026, người dùng: "thêm nút tạm dừng cho quy trình"). Đánh dấu quy trình tạm dừng (bền, qua cả khởi động
    lại): bộ hẹn giờ và việc lịch tầng Xử lý không tự chạy nó. Đang chạy thì: video đang LỒNG TIẾNG được tạm dừng như nút Tạm dừng của tác vụ (giữ mọi phần
    đã làm, dấu `flow` = paused), video đang lấy lời gốc thì dừng như huỷ (lời đã lấy vẫn lưu cạnh video), không nhận video kế tiếp. Lần chờ trong hàng đợi
    bị bỏ. Chạy tay (chọn video ở Chạy thủ công) vẫn được: người dùng tự chọn. Trả {tam_dung, dang_chay}."""
    with _lock:
        wfs = _load()
        w = _find(wfs, wf_id)
        w["tam_dung"] = {"luc": time.time()}
        _save(wfs)
        dang_chay = _active == wf_id and wf_id in _runs
        if dang_chay:
            run = _runs[wf_id]
            run["tam_dung"] = True
            run["cancel"] = True                                 # không nhận video kế tiếp; video đang lồng tiếng được TẠM DỪNG ở vòng chờ (`_process_item`)
            pre = run.get("pre_job")
            if pre is not None:
                pre["cancel"] = True
                proc = pre.get("proc")
                try:
                    if proc is not None and proc.poll() is None:
                        proc.terminate()
                except Exception:
                    pass
        ds = _doc_hang_cho()
        bo = [m for m in ds if m["wf_id"] == wf_id]
        if bo:
            _ghi_hang_cho([m for m in ds if m["wf_id"] != wf_id])
            for m in bo:
                _ket_thuc_cho(m, "cancelled", "Quy trình đã tạm dừng")
    return {"tam_dung": True, "dang_chay": dang_chay}


def chay_tiep(wf_id: str) -> dict:
    """Nút "Chạy tiếp" của quy trình đang tạm dừng: bỏ dấu tạm dừng rồi chạy NGAY các video nó đã tạm dừng bằng CHÍNH tác vụ cũ (giữ phần đã dịch, đã đọc
    giọng; `chay_tiep_neu_bi_cat(..., ca_tam_dung=True)`), lần tạm dừng không tính là một lần thử. Không có video dở thì chạy như bấm Chạy. Trả lần chạy (hoặc
    lần chờ nếu máy đang bận)."""
    with _lock:
        wfs = _load()
        w = _find(wfs, wf_id)
        w.pop("tam_dung", None)
        _save(wfs)
        ten = w.get("name") or ""
        sources, profiles = w.get("sources") or [], _crawl_profiles(w)
    dung = []
    for i, pub in _snapshot():
        f = i.get("flow") or {}
        if (f.get("status") == "paused" and not f.get("cat") and f.get("job_id") and f.get("by") == ten
                and _matches(i, sources, profiles, wf_id)):
            lib.set_flow(i["id"], "paused", job_id=f["job_id"], langs=f.get("langs"), by=ten, attempts=max(0, int(f.get("attempts") or 1) - 1), cat=True)
            dung.append(i["id"])
    return run_now(wf_id, "manual", dung or None)


def cancel_run(wf_id: str) -> bool:
    with _lock:
        if _active == wf_id and wf_id in _runs:
            run = _runs[wf_id]
            run["cancel"] = True
            pre = run.get("pre_job")                             # việc đang chạy ngoài tác vụ lồng tiếng: lấy lời gốc, dò vị trí phụ đề, chỉnh sửa tự động (giữ video gốc)
            if pre is not None:
                pre["cancel"] = True
                proc = pre.get("proc")                           # ffmpeg / whisper đang chạy thì dừng NGAY: cờ huỷ chỉ được đọc khi tiến trình đã xong (có thể vài chục phút)
                try:
                    if proc is not None and proc.poll() is None:
                        proc.terminate()
                except Exception:
                    pass
            return True
        ds = _doc_hang_cho()                                     # chưa chạy mà đang chờ trong hàng: bỏ khỏi hàng
        bo = [m for m in ds if m["wf_id"] == wf_id]
        if bo:
            _ghi_hang_cho([m for m in ds if m["wf_id"] != wf_id])
            for m in bo:
                _ket_thuc_cho(m, "cancelled", "Đã bỏ khỏi hàng đợi")
            return True
    return False


# ---------------------------------------------------------------- quản lý
def _crawl_public(w: dict) -> dict:
    cfg = w.get("crawl") or {}
    by_id = {p.get("id"): p for p in _load_profiles()}
    return {"limit": int(cfg.get("limit") or 20),
            "profiles": [{"id": pid, "name": (by_id.get(pid) or {}).get("name") or "(đã xoá)", "platform": (by_id.get(pid) or {}).get("platform") or "",
                          "name_vi": (by_id.get(pid) or {}).get("name_vi") or None,       # tên tiếng Việt đã dịch và lưu ở kênh (nếu có)
                          "missing": pid not in by_id} for pid in cfg.get("profiles") or []]}


def _public(w: dict, snap: list) -> dict:
    """Quy trình kèm thông tin để người dùng biết nó sẽ lấy gì: số liệu, từng nguồn/kênh khớp và các video sẽ chạy ở lần tới."""
    run = _runs.get(w["id"])
    sources = w.get("sources") or []
    limit = int(w.get("limit") or 5)
    profiles = _crawl_profiles(w)
    matched = [(i, pub) for i, pub in snap if _matches(i, sources, profiles, w["id"])]
    states = [(pub["flow"] or {}).get("status") for _, pub in matched]
    pm = _product_map()
    eligible = [(i, pub) for i, pub in matched if _eligible(pub["flow"])]
    theo_ma = {i["id"]: (i, pub) for i, pub in eligible}               # cùng thứ tự với `_run`: thứ tự người dùng xếp, rồi làm lại, rồi video mới
    eligible = [theo_ma[i["id"]] for i in _xep_cho_xu_ly(w, [i for i, _ in eligible], pm)]
    da_xep = set(w.get("thu_tu") or [])
    # Dựng xong (flow done) mà chưa lưu được thành phẩm vào Kho: chưa tính là xong, gộp vào "đang xử lý"; lưu thành phẩm chạy trước video mới
    try:
        opts = WorkflowOptions(**(w.get("options") or {}))
        finishing = [(i, pub) for i, pub in matched if _xong_xu_ly(pub) and _ke_hoach_lam_not(i, pm.get(i["id"]) or [], opts)]
    except Exception:
        finishing = []
    chua_xong_ids = {i["id"] for i, _ in finishing}
    completed = [(i, pub) for i, pub in matched if _xong_xu_ly(pub) and i["id"] not in chua_xong_ids]
    stats = {
        "total": len(matched),
        "pending": len(eligible),
        "fresh": len([1 for _, pub in eligible if not pub["flow"]]),          # chưa chạy bao giờ
        "retry": len([1 for _, pub in eligible if pub["flow"]]),              # lỗi, sẽ thử lại
        "done": len(completed),                                              # video đã xử lý xong (đã có thành phẩm trong Kho)
        "active": states.count("running") + states.count("paused") + len(finishing),
        # tách riêng ba thứ gộp trong `active` (27/11/2026: giao diện ghi "2 đang làm" khi không có gì chạy, thực ra là 2 video chờ lưu thành phẩm)
        "running": states.count("running"),
        "paused": states.count("paused"),
        "finishing": len(finishing),                                         # trong số đang xử lý: sẽ được lưu thành phẩm ở lần chạy tới
        "failed": len([1 for _, pub in matched if pub["flow"] and pub["flow"]["status"] == "error" and not _eligible(pub["flow"])]),
    }
    chans: dict = {}
    for i, pub in matched:
        key = f"{i.get('platform') or 'Khác'}/{_ten_kenh(i)}"          # cùng cách chuẩn hoá với `_matches` để nguồn người dùng chọn từ danh sách này luôn khớp
        c = chans.setdefault(key, {"key": key, "platform": i.get("platform") or "Khác", "channel": _ten_kenh(i),
                                   "total": 0, "pending": 0, "done": 0})
        c["total"] += 1
        c["pending"] += 1 if _eligible(pub["flow"]) else 0
        c["done"] += 1 if _xong_xu_ly(pub) and i["id"] not in chua_xong_ids else 0
    source_info = []
    for s in sources:
        hit = [pub for i, pub in snap if _matches(i, [s])]
        source_info.append({"key": s, "total": len(hit), "pending": len([1 for p in hit if _eligible(p["flow"])])})
    return {
        "id": w["id"], "name": w.get("name") or "", "options": w.get("options") or {}, "sources": sources,
        "limit": limit, "schedule": _public_schedule(w), "tam_dung": w.get("tam_dung") or None,
        "created_at": w.get("created_at"), "pending": stats["pending"], "stats": stats, "source_info": source_info,
        "channels": sorted(chans.values(), key=lambda c: (-c["pending"], c["key"]))[:50],
        # Video chờ xử lý khớp nguồn theo ĐÚNG thứ tự sẽ chạy (thứ tự người dùng xếp trước), tối đa PICK_MAX, không bị giới hạn `limit`: nút "Chạy video này"
        # và danh sách kéo thả để xếp thứ tự. `anh` / `anh_vi`: có ảnh bìa (GET /api/library/{id}/thumb[?lang=vi]); `da_xep`: nằm trong thứ tự người dùng xếp
        "pick": [{"id": i["id"], "title": i.get("title") or "", "platform": i.get("platform") or "", "channel": i.get("channel") or "",
                  "duration": i.get("duration"), "retry": bool(pub["flow"]), "error": (pub["flow"] or {}).get("error"),
                  "attempts": (pub["flow"] or {}).get("attempts") or 0, "anh": bool(pub.get("has_thumb")), "anh_vi": bool(pub.get("has_thumb_vi")),
                  "da_xep": i["id"] in da_xep}
                 for i, pub in eligible[:PICK_MAX]],
        "thu_tu_rieng": any(i["id"] in da_xep for i, _ in eligible),    # đang có thứ tự người dùng xếp (nút "Về thứ tự mặc định")
        # Video đã dựng xong làm nốt trước, rồi tới video chờ xử lý; chung giới hạn `limit` như `_run`
        "next": [{"id": i["id"], "title": i.get("title") or "", "platform": i.get("platform") or "", "channel": i.get("channel") or "",
                  "duration": i.get("duration"), "error": (pub["flow"] or {}).get("error"),
                  "attempts": (pub["flow"] or {}).get("attempts") or 0, "retry": bool(pub["flow"]) and not fin, "finishing": fin,
                  "anh": bool(pub.get("has_thumb")), "anh_vi": bool(pub.get("has_thumb_vi")), "da_xep": i["id"] in da_xep and not fin}
                 for fin, (i, pub) in [*((True, t) for t in finishing), *((False, t) for t in eligible)][:min(limit, NEXT_PREVIEW)]],
        "crawl": _crawl_public(w), "max_attempts": MAX_ATTEMPTS,
        "run": _public_run(run) if run else None, "history": w.get("history") or [],
    }


def danh_sach_nhe() -> list:
    """[{id, name, mode, sources}] của mọi quy trình: chỉ đọc cấu hình (không thống kê Kho, không lịch sử như `get_overview` ~1,2 giây). Dùng cho ô chọn
    quy trình ở giao diện (hộp "Thêm video vào Kho bằng link", 29/11/2026)."""
    with _lock:
        return [{"id": w["id"], "name": w.get("name") or "", "mode": (w.get("options") or {}).get("mode") or "dub", "sources": list(w.get("sources") or [])}
                for w in _load()]


def lich_viec_tu_chay() -> dict:
    """{mã quy trình: lần chạy kế tiếp sớm nhất (None nếu chưa hẹn)} của các việc «Chạy quy trình» ĐANG BẬT ở tầng Xử lý: từ 29/11/2026 đó là lịch tự chạy
    DUY NHẤT của quy trình (lịch riêng `schedule` không còn chạy, xem `_tick`). Quy trình không có trong kết quả = không tự chạy. Lỗi đọc thì {} (chỉ để xem)."""
    from backend.he_thong.services import lich_tang
    out: dict = {}
    try:
        viec = lich_tang.danh_sach("xu_ly")
    except Exception:
        return out
    for v in viec:
        ma = (v.get("tham_so") or {}).get("workflow_id")
        if v.get("loai") != "chay_quy_trinh" or not v.get("bat") or not ma:
            continue
        cac = [x for x in (out.get(ma), v.get("lan_toi")) if x]
        out[ma] = min(cac) if cac else None
    return out


def hang_tu_chay() -> dict:
    """Video gốc nào sẽ được LẦN TỰ CHẠY của quy trình nào nhặt và đứng thứ mấy trong hàng: {mã video gốc: {wf_id, wf, vi_tri (0 = đầu hàng), limit, lich,
    kieu_lich, next_run}}. Cùng thứ tự với `_run`: làm nốt (`_ke_hoach_lam_not`) trước, rồi video chờ xử lý theo `_xep_cho_xu_ly` (thứ tự người dùng xếp,
    rồi video làm lại, rồi video mới).
    Không tính giới hạn tồn Kho và ổ đĩa (video làm lại không bị giới hạn chặn; ổ đầy có mục cảnh báo riêng). Video khớp nhiều quy trình thì lấy chỗ sớm nhất.
    Chỉ đọc; "Cần chú ý" dùng để nói thành phẩm đang kẹt sẽ TỰ được làm tiếp lúc nào (27/11/2026: 5 thành phẩm kẹt cả ngày chỉ ghi "chưa xong").
    Video chỉ còn thiếu ảnh bìa mà AI tạo ảnh chưa dùng được (lần chạy bỏ qua nó, `_buoc_doi_ai_anh`) KHÔNG có `vi_tri` mà có `doi_ai` (lý do) và `doi_den` (lúc
    Gemini hết nghỉ, None = phải có người bật / đăng nhập AI), để "Cần chú ý" nói đang đợi AI thay vì "không có lần tự chạy nào làm tiếp" (06/12/2026)."""
    with _lock:
        wfs = [dict(w) for w in _load()]
    snap, pm, out = _snapshot(), _product_map(), {}
    viec, ly_do_ai = lich_viec_tu_chay(), None
    for w in wfs:
        try:
            opts = WorkflowOptions(**(w.get("options") or {}))
        except Exception:
            continue
        sources, profiles = w.get("sources") or [], _crawl_profiles(w)
        matched = [(i, pub) for i, pub in snap if _matches(i, sources, profiles, w["id"])]
        hang, cho_ai = [], []
        for i, pub in matched:
            if not _xong_xu_ly(pub):
                continue
            doi: list = []
            if _ke_hoach_lam_not(i, pm.get(i["id"]) or [], opts, doi_ai=doi):
                hang.append(i)
            elif doi:
                cho_ai.append(i)                                 # chỉ còn ảnh bìa mà AI tạo ảnh chưa dùng được: lần chạy bỏ qua, AI có lại thì làm
        try:                                                     # video lần chạy sẽ ĐẶT LẠI để làm lại (`_dat_lai_buoc_thieu`): đứng cùng nhóm làm lại
            dat_lai = {i["id"] for i, _ in _ung_vien_dat_lai(matched, pm, sources, profiles, opts, w["id"])}
        except Exception:
            dat_lai = set()
        hang += _xep_cho_xu_ly(w, [i for i, pub in matched if _eligible(pub["flow"]) or i["id"] in dat_lai], pm)
        lich = w["id"] in viec and not w.get("tam_dung")        # lịch tự chạy = việc «Chạy quy trình» đang bật (lịch riêng không còn chạy)
        chung = {"wf_id": w["id"], "wf": w.get("name") or "", "limit": int(w.get("limit") or 5), "lich": lich, "tam_dung": bool(w.get("tam_dung")),
                 "kieu_lich": "viec_lich" if lich else None, "next_run": viec.get(w["id"]) if lich else None}
        for k, i in enumerate(hang):
            cu = out.get(i["id"])
            if cu and "vi_tri" in cu and cu["vi_tri"] <= k:
                continue
            out[i["id"]] = dict(chung, vi_tri=k)
        if cho_ai and ly_do_ai is None:
            ly_do_ai = _an_toan_ly_do_ai()
        for i in cho_ai:
            if i["id"] not in out and ly_do_ai:                  # đứng trong hàng của quy trình khác thì nói chỗ đó
                out[i["id"]] = dict(chung, doi_ai=ly_do_ai[0], doi_den=ly_do_ai[1])
    return out


def _an_toan_ly_do_ai() -> tuple:
    """`lam_moi_thumbnail.ly_do_doi()` cho `hang_tu_chay`; không đọc được thì () (không nói gì về AI)."""
    try:
        return lam_moi_thumbnail.ly_do_doi() or ()
    except Exception:
        return ()


def loi_lan_cuoi() -> dict:
    """{mã video: (lỗi, lúc)}: lỗi gần nhất của từng video trong lịch sử chạy của mọi quy trình (lỗi của video, hoặc lỗi ảnh bìa khi video vẫn xong). Chỉ đọc."""
    with _lock:
        wfs = _load()
    out: dict = {}
    for w in wfs:
        for h in w.get("history") or []:
            luc = h.get("finished_at") or h.get("started_at") or 0
            for it in h.get("items") or []:
                loi = it.get("error") or (it.get("cover_error") if it.get("cover") == "error" else None)
                if loi and it.get("id") and (it["id"] not in out or out[it["id"]][1] < luc):
                    out[it["id"]] = (str(loi), luc)
    return out


def public_runs() -> list:
    """Lần chạy gần nhất (đang chạy hoặc vừa xong) của từng quy trình, kèm tên; nhẹ (không tính thống kê Kho), dùng cho
    khung hoạt động nổi ở giao diện."""
    with _lock:
        names = {w.get("id"): w.get("name") for w in _load()}
        runs = [(wid, dict(r)) for wid, r in _runs.items()]
    out = []
    for wid, r in runs:
        pub = _public_run(r)
        pub["workflow_id"] = wid
        pub["name"] = names.get(wid) or "Quy trình"
        out.append(pub)
    return out


def lan_chay(wf_id: str, run_id: str | None = None) -> dict | None:
    """Lần chạy gần nhất của quy trình `wf_id` (đang chạy hoặc vừa xong), dạng công khai kèm `ranh`: máy đã nhả quy trình này (chạy tiếp quy trình khác được).
    Có `run_id` thì chỉ trả khi vẫn đúng lần đó (kể cả khi nó còn trong hàng đợi: `status: "queued"`, hoặc đã bị bỏ khỏi hàng / không bắt đầu được),
    None nếu đã có lần khác thay. Dùng cho việc lịch của tầng Xử lý chờ lần chạy xong."""
    with _lock:
        r = _runs.get(wf_id)
        if r is not None and (run_id is None or r.get("id") == run_id):
            return {**_public_run(r), "ranh": _active != wf_id}
        if run_id is None:
            return None
        if _dang_bat_dau is not None and _dang_bat_dau["id"] == run_id:
            return {**_cong_khai_cho(_dang_bat_dau, 1), "ranh": False}
        for n, m in enumerate(_doc_hang_cho()):                 # còn trong hàng đợi: chưa xong
            if m["id"] == run_id:
                return {**_cong_khai_cho(m, n + 1), "ranh": False}
        if run_id in _hang_cho_ket_thuc:                          # bị bỏ khỏi hàng hoặc không bắt đầu được
            return {**_hang_cho_ket_thuc[run_id], "ranh": True}
        return None


def get_overview() -> dict:
    lib.require_library()
    with _lock:
        wfs = _load()
        active = _active
        hang = _doc_hang_cho()
    snap = _snapshot()
    cho: dict = {}                                               # lần chờ SỚM NHẤT của mỗi quy trình, kèm số lần chờ của nó
    for n, m in enumerate(hang):
        if m["wf_id"] in cho:
            cho[m["wf_id"]]["so_lan"] += 1
        else:
            cho[m["wf_id"]] = {**_cong_khai_cho(m, n + 1), "so_lan": 1}
    return {
        "workflows": [{**_public(w, snap), "cho": cho.get(w["id"])} for w in wfs],
        "active": active, "hang_cho": len(hang), "now": time.time(),
        "ready": {"editor": CO_BIEN_TAP, "tts": _tts_installed(), "stt": _stt_ready()},
    }


def create(name: str, options: WorkflowOptions, sources: list, limit: int, schedule: dict | None, crawl: dict | None = None) -> dict:
    lib.require_library()
    opts = _options_dict(options)
    with _lock:
        wfs = _load()
        if len(wfs) >= MAX_WORKFLOWS:
            raise HTTPException(400, f"Tối đa {MAX_WORKFLOWS} quy trình theo lịch")
        wf = {"id": tao_ma_moi(), "name": name.strip()[:60], "options": opts, "sources": _clean_sources(sources),
              "limit": limit, "schedule": _apply_schedule({}, schedule), "crawl": _clean_crawl(crawl),
              "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()), "history": []}
        wfs.append(wf)
        _save(wfs)
    # `id` của quy trình vừa tạo: giao diện "Tạo và sửa tiếp" mở khung sửa theo mã này (27/11/2026: trước đó chỉ trả bảng tổng quan, giao diện
    # đọc `id` ra undefined nên khung sửa không bao giờ mở)
    return {**get_overview(), "id": wf["id"]}


def update(wf_id: str, patch: dict) -> dict:
    lib.require_library()
    with _lock:
        wfs = _load()
        wf = _find(wfs, wf_id)
        ten_cu = wf.get("name")
        if patch.get("name") is not None:
            wf["name"] = patch["name"].strip()[:60]
        if patch.get("options") is not None:
            new_opts = _options_dict(patch["options"])
            for key in ("auto_edit", "save_product", "mode", "thumb_vi", "rewrite_meta", "new_cover", "cover_ai"):   # lưu từ tab Quy trình không có các phần này: giữ bản cũ
                if key not in patch["options"].model_fields_set and key in (wf.get("options") or {}):
                    new_opts[key] = wf["options"][key]
            wf["options"] = new_opts
        if patch.get("sources") is not None:
            wf["sources"] = _clean_sources(patch["sources"])
        if patch.get("limit") is not None:
            wf["limit"] = patch["limit"]
        if patch.get("crawl") is not None:
            wf["crawl"] = _clean_crawl(patch["crawl"])
        if patch.get("schedule") is not None:
            wf["schedule"] = _apply_schedule(wf.get("schedule"), patch["schedule"])
        _save(wfs)
        doi_ten = (ten_cu, wf["name"]) if ten_cu and wf.get("name") != ten_cu else None
        if doi_ten:
            lib.doi_ten_quy_trinh(*doi_ten)                         # video và thành phẩm cũ vẫn trỏ đúng quy trình (cần cho trang Kết quả video và cổng Studio)
    if doi_ten:
        # Việc lịch của 3 tầng (ngoài `_lock`): việc đăng lọc thành phẩm theo TÊN quy trình, không đổi theo thì âm thầm hết thành phẩm để đăng;
        # tên việc đặt theo quy ước "<quy trình> · ..." cũng đổi theo. Không bao giờ ném lỗi.
        from backend.tang.services import ten_viec
        ten_viec.doi_ten_quy_trinh(*doi_ten)
    return get_overview()


def dat_thu_tu(wf_id: str, ids: list) -> dict:
    """Lưu thứ tự xử lý video chờ do người dùng xếp (kéo thả ở danh sách quy trình, Việc lịch › Xử lý video): `_xep_cho_xu_ly` dùng nó ở mọi lần chạy. Chỉ giữ mã video ĐANG chờ xử lý
    của chính quy trình này (máy chủ tự kiểm, không tin danh sách của trình duyệt); rỗng = về thứ tự mặc định. Nằm ở gốc quy trình, KHÔNG trong `options`,
    nên không đổi chữ ký công đoạn nào."""
    lib.require_library()
    with _lock:
        wf = dict(_find(_load(), wf_id))
    cho = {i["id"] for i in _eligible_items(wf.get("sources") or [], _crawl_profiles(wf), wf_id)}    # ngoài khoá: `_lock` không vào lại được
    thu_tu = [m for m in dict.fromkeys(ids) if m in cho][:THU_TU_TOI_DA]
    with _lock:
        wfs = _load()
        w = _find(wfs, wf_id)
        if thu_tu:
            w["thu_tu"] = thu_tu
        else:
            w.pop("thu_tu", None)
        _save(wfs)
    return get_overview()


def delete(wf_id: str) -> dict:
    lib.require_library()
    with _lock:
        if _active == wf_id:
            raise HTTPException(409, "Quy trình đang chạy, hãy huỷ trước khi xoá.")
        wfs = _load()
        _find(wfs, wf_id)
        _save([w for w in wfs if w.get("id") != wf_id])
        _runs.pop(wf_id, None)
        ds = _doc_hang_cho()
        if any(m["wf_id"] == wf_id for m in ds):
            _ghi_hang_cho([m for m in ds if m["wf_id"] != wf_id])
    lib.bo_gan_quy_trinh(wf_id)                 # video đã gán tay vào quy trình này trở lại chọn theo nguồn, không bị bỏ rơi
    from backend.tu_dong_hoa.services import nen_mau_quy_trinh
    nen_mau_quy_trinh.don_khi_xoa_quy_trinh(wf_id)      # ảnh nền mẫu của khung demo đi theo quy trình
    return get_overview()


# ---------------------------------------------------------------- bộ định giờ
def notify_crawl_done() -> None:
    """Tab Lịch vừa lấy video xong: các quy trình kiểu "sau khi Lịch lấy video" đến hạn ngay."""
    try:
        with _lock:
            wfs = _load()
            now, changed = time.time(), False
            for w in wfs:
                s = w.get("schedule") or {}
                if s.get("enabled") and s.get("mode") == "after_crawl":
                    s["next_run"], w["schedule"], changed = now, s, True
            if changed:
                _save(wfs)
    except Exception:
        pass                                                     # chỉ là gợi ý chạy sớm, không làm hỏng lần chạy của Lịch


def _tick() -> None:
    """Chỉ còn chạy HÀNG ĐỢI (lần người dùng bấm Chạy khi máy bận). Lịch tự chạy riêng của quy trình đã gộp vào việc lịch «Chạy quy trình» của tầng Xử lý
    (29/11/2026, người dùng: "chuyển auto run job ở quy trình vào bên màn hình [Việc lịch] luôn cho đồng bộ"; trước đó hai bộ hẹn giờ song song từng chạy
    "Trẻ em" gấp đôi, xem `tang/services/chuyen_lich_quy_trinh.py`), nên dấu `schedule.enabled` còn sót (khôi phục bản sao lưu cũ...) cũng không chạy gì."""
    with _lock:
        if _active:
            return                                               # máy đang bận: lần chờ đợi tới lượt
        con_cho = bool(_doc_hang_cho())
    if con_cho:
        chay_hang_cho()


def _loop() -> None:
    while True:
        try:
            if lib.LIBRARY_ENABLED:
                _tick()
        except Exception:
            pass
        time.sleep(TICK_SECONDS)


def start_scheduler() -> None:
    """Gọi một lần khi server khởi động."""
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, daemon=True, name="clipnest-workflows").start()
