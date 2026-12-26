"""Kho: lưu file video thật vào một thư mục trên máy chạy ClipNest (mặc định data/library/).

Đây là phần lõi: chỉ mục, đường dẫn, các mục, dấu quy trình/đăng, sổ tác vụ. Việc tải về nằm ở library_save.py
(một link, một lô) và library_crawl.py (cả kênh).

Chỉ nguồn do chính server phân tích ra (qua detect_platform + analyze_video) được tải về kho; không nhận
URL CDN hay đường dẫn tuỳ ý từ trình duyệt. File xếp trong thư mục dễ đọc: <Nền tảng>/<Kênh>/<tiêu đề>.mp4
(ảnh xem trước cùng tên .jpg); đường dẫn tương đối nằm trong index.json (`rel`), tên do server tự dựng từ
dữ liệu phân tích. Video chỉ có hình và tiếng tách riêng (Bilibili, YouTube chất lượng cao) được lưu thành
hai file `<tiêu đề> (hình).mp4` + `<tiêu đề> (tiếng).m4a`, không ghép: bước xử lý sau này tự ghép/lồng tiếng.
Đặt LIBRARY=0 để tắt, LIBRARY_DIR để đổi thư mục.
"""

import copy
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.shared.tac_vu import co_so_tac_vu, thung_rac
from backend.kho_video.services import rac_kho
from backend.tai_ve.services.phan_tich_video import MO_TA_TOI_DA
from backend.database.luu_tru import chu_ky_file, doc_json, ghi_json, tao_ma_moi


LIBRARY_ENABLED = os.environ.get("LIBRARY", "1") != "0"
LIBRARY_DIR = Path(os.environ.get("LIBRARY_DIR") or THU_MUC_DU_LIEU / "library")


def _gb_moi_truong(ten: str, mac_dinh: int) -> int:
    """Ngưỡng tính bằng GB từ biến môi trường (0 = tắt; bỏ trống hoặc sai thì `mac_dinh`), trả về số byte."""
    try:
        v = os.environ.get(ten)
        return max(0, int(v) if v not in (None, "") else mac_dinh) * 1024 ** 3
    except ValueError:
        return mac_dinh * 1024 ** 3


# Ổ chứa Kho còn dưới các mức này thì việc TỰ ĐỘNG dừng (27/11/2026, ổ máy người dùng còn ~21 GB trong khi quét kênh nay tự lấy đủ mọi phần của
# video Bilibili nhiều phần, mỗi phần có thể vài GB): tự lấy video (việc lịch tầng Lưu trữ, mỗi video của một lượt quét kênh) dừng dưới
# `O_DIA_LAY_TOI_THIEU`; lần tự chạy của quy trình không xử lý video nào dưới `O_DIA_XU_LY_TOI_THIEU` (dựng video cần chỗ cho file tạm). Trước đó chỉ có
# kiểm "file này còn vừa ổ không" lúc tải (chừa 512 MB), nên ổ có thể đầy tới mức dựng video và ghi cơ sở dữ liệu hỏng. Thao tác tay không bị chặn.
O_DIA_LAY_TOI_THIEU = _gb_moi_truong("KHO_O_DIA_LAY_GB", 10)
O_DIA_XU_LY_TOI_THIEU = _gb_moi_truong("KHO_O_DIA_XU_LY_GB", 5)


def con_trong() -> int | None:
    """Số byte còn trống trên ổ chứa Kho (thư mục Kho chưa có thì đo thư mục cha gần nhất); None nếu không đo được."""
    d = LIBRARY_DIR
    while not d.exists() and d.parent != d:
        d = d.parent
    try:
        return shutil.disk_usage(d).free
    except OSError:
        return None


def _so_gb(n: int) -> str:
    return f"{n / 1024 ** 3:.1f}".replace(".", ",") + " GB"


def thieu_cho(toi_thieu: int) -> str | None:
    """Câu báo khi ổ chứa Kho còn ít hơn `toi_thieu` byte ("Ổ chứa Kho chỉ còn 8,2 GB (dưới 10 GB)"); None nếu còn đủ, ngưỡng tắt (0) hoặc không đo được."""
    if toi_thieu <= 0:
        return None
    con = con_trong()
    if con is None or con >= toi_thieu:
        return None
    return f"Ổ chứa Kho chỉ còn {_so_gb(con)} (dưới {_so_gb(toi_thieu)})"
LEGACY_FILES_DIR = LIBRARY_DIR / "files"   # bản cũ: files/<mã>.<đuôi>, tự chuyển sang cấu trúc mới
INDEX_FILE = LIBRARY_DIR / "index.json"

CHECK_MAX_URLS = 100
ACTIVE_STATUSES = ("queued", "analyzing", "downloading", "processing")   # tác vụ còn chạy (processing: chia/nối video)
PUBLISH_STATUSES = ("sent", "partial", "published", "error")   # dấu gửi sang Studio của một thành phẩm; không có = chưa gửi
FLOW_STATUSES = ("running", "paused", "done", "error")   # dấu quy trình lồng tiếng của một mục; không có dấu = chưa xử lý

_index_lock = threading.Lock()
_index_cache: tuple | None = None   # (chữ ký file, các mục, theo mã, theo khoá): bản chụp CHỈ ĐỌC cho hàm tra cứu
_jobs: dict = {}              # job_id -> {status, percent, url, key, title, item, error, cancel}; library_save và mediatools ghi vào
_jobs_lock = threading.Lock()


def require_library() -> None:
    if not LIBRARY_ENABLED:
        raise HTTPException(503, "Kho đang tắt (LIBRARY=0).")


# ---------------------------------------------------------------- khoá video
# Link tải trực tiếp (file mp4/flv đã ký) của CDN Bilibili: người dùng dán thẳng, không qua trang video. Chỉ nhận đúng các host
# của Bilibili (không nhận host tuỳ ý: tránh biến server thành proxy mở/SSRF).
CDN_HOST = re.compile(r"^(?:[a-z0-9-]+\.)+bilivideo\.(?:com|cn)$|^upos-[a-z0-9-]+\.akamaized\.net$")
CDN_PATH = re.compile(r"^/upgcxcode/.+/(\d{5,})-\d+-\d+\.(?:mp4|flv)$", re.I)


def cdn_video_id(url: str) -> str | None:
    """Mã số video trong một link tải trực tiếp của CDN Bilibili (https, host và đường dẫn đúng dạng); None nếu không phải."""
    try:
        u = urlparse((url or "").strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443) or not CDN_HOST.match(host):
        return None
    m = CDN_PATH.match(u.path)
    return m.group(1) if m else None


def video_key(url: str) -> str:
    """Khoá ổn định của một video: các dạng link khác nhau của cùng video ra cùng khoá."""
    cdn = cdn_video_id(url)
    if cdn:
        return f"bilibili:cdn:{cdn}"                  # cùng video ở chất lượng khác có cùng mã số
    u = urlparse(url)
    host = re.sub(r"^(www|m)\.", "", (u.hostname or "").lower())
    qs = parse_qs(u.query)
    yt = host == "youtu.be" or host.endswith("youtube.com")
    vid = ""
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif yt:
        m = re.match(r"^/(?:shorts|embed|live)/([\w-]+)", u.path)
        vid = (qs.get("v") or [""])[0] or (m.group(1) if m else "")
    elif host.endswith("tiktok.com"):
        m = re.search(r"/video/(\d+)", u.path)
        vid = m.group(1) if m else ""
    if vid:
        return f"{'youtube' if yt else 'tiktok'}:{vid}"
    v = (qs.get("v") or [""])[0]                      # Facebook watch/?v=...
    if host.endswith("bilibili.com") and u.path.startswith("/video/"):
        # Video Bilibili nhiều phần (分P): mỗi phần `?p=N` là một video riêng. Phần 1 giữ khoá cũ (không có `?p=`) để video đã lưu trước đây
        # (luôn là phần 1) vẫn khớp; chỉ phần từ 2 trở đi mới có hậu tố. Tham số khác (vd_source, spm...) không vào khoá.
        p = (qs.get("p") or [""])[-1]
        return host + u.path.rstrip("/") + (f"?p={int(p)}" if p.isdigit() and int(p) >= 2 else "")
    return host + u.path.rstrip("/") + (f"?v={v}" if v else "")


def _slug(text: str, max_len: int = 100, default: str = "video") -> str:
    text = unicodedata.normalize("NFD", text or "").replace("đ", "d").replace("Đ", "D")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:max_len].strip("_") or default


# ---------------------------------------------------------------- chỉ mục
def _load_index() -> list:
    data = doc_json(INDEX_FILE, "chỉ mục kho")
    items = data if isinstance(data, list) else []
    if any(i.get("filename") and not i.get("rel") for i in items):
        _migrate_legacy(items)
        _save_index(items)
    return items


def _index_sig() -> tuple | None:
    return chu_ky_file(INDEX_FILE)   # (mtime, size) của file, hoặc (phiên bản, độ dài) khi chỉ mục do Firebase giữ


def _snapshot() -> tuple:
    """(các mục, theo mã, theo khoá) của chỉ mục, dùng lại tới khi file đổi (kể cả sửa tay bên ngoài). Gọi khi đang
    giữ _index_lock. Dict trong đó dùng chung giữa các lần gọi nên chỉ đọc; muốn sửa thì dùng _load_index() (bản mới)."""
    global _index_cache
    sig = _index_sig()
    if _index_cache and sig is not None and _index_cache[0] == sig:
        return _index_cache[1:]
    items = _load_index()
    by_id: dict = {}
    by_key: dict = {}
    for i in items:
        by_id.setdefault(i.get("id"), i)                  # trùng mã thì lấy mục đầu, như tra tuần tự trước đây
        by_key.setdefault(i.get("key"), []).append(i)
    sig = _index_sig()                                    # sau _load_index vì nó có thể di chuyển file và ghi lại chỉ mục
    _index_cache = (sig, items, by_id, by_key) if sig is not None else None
    return items, by_id, by_key


# ---------------------------------------------------------------- tên thư mục / file
def _safe_name(text: str, fallback: str, max_len: int = 80) -> str:
    """Tên thư mục/file đọc được (giữ chữ có dấu), bỏ ký tự cấm và emoji; không bao giờ rỗng hay chứa '/'."""
    text = unicodedata.normalize("NFC", text or "")
    text = re.sub(r"[^\w\s\-.,()#&!']", "", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text).strip(" .-_")
    return text[:max_len].strip(" .-_") or fallback


def _rel_for(platform: str, channel: str, title: str, ext: str, item_id: str) -> str:
    """Đường dẫn tương đối <Nền tảng>/<Kênh>/<tiêu đề>.<đuôi>; trùng tên thì thêm mã ngắn."""
    folder = f"{_safe_name(platform, 'Khác', 30)}/{_safe_name(channel, 'Không rõ kênh', 60)}"
    base = _safe_name(title, "video")
    rel = f"{folder}/{base}.{ext}"
    if (LIBRARY_DIR / rel).exists() or (LIBRARY_DIR / rel).with_suffix(".jpg").exists():
        rel = f"{folder}/{base} [{item_id[:6]}].{ext}"
    return rel


def _inside(path: Path) -> bool:
    try:
        path.resolve().relative_to(LIBRARY_DIR.resolve())
        return True
    except (ValueError, OSError):
        return False


def _migrate_legacy(items: list) -> None:
    """Chuyển file từ files/<mã>.<đuôi> sang <Nền tảng>/<Kênh>/<tiêu đề>.<đuôi> và sửa chỉ mục tại chỗ."""
    for item in items:
        old = LEGACY_FILES_DIR / item.get("filename", "")
        if item.get("rel") or not item.get("filename"):
            continue
        rel = _rel_for(item.get("platform") or "", item.get("channel") or "", item.get("title") or "", item.get("ext") or "mp4", item["id"])
        new = LIBRARY_DIR / rel
        try:
            if old.is_file():
                new.parent.mkdir(parents=True, exist_ok=True)
                os.replace(old, new)
            old_thumb = LEGACY_FILES_DIR / (item.get("thumb") or "")
            if item.get("thumb") and old_thumb.is_file():
                os.replace(old_thumb, new.with_suffix(".jpg"))
        except OSError:
            continue                                   # để nguyên, thử lại lần sau
        item["rel"] = rel
        item["thumb_rel"] = new.with_suffix(".jpg").relative_to(LIBRARY_DIR).as_posix() if item.get("thumb") else None
        item.pop("filename", None)
        item.pop("thumb", None)
    try:
        LEGACY_FILES_DIR.rmdir()                       # chỉ xoá khi đã rỗng
    except OSError:
        pass


def _save_index(items: list) -> None:
    global _index_cache
    _index_cache = None                                   # bỏ bản chụp cũ, kể cả khi ghi dở
    ghi_json(INDEX_FILE, items, "chỉ mục kho", "thư mục kho")


def probe_size(path: Path) -> tuple:
    """(rộng, cao) thật của luồng hình trong file; (None, None) khi không có ffprobe hoặc không đọc được."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None, None
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=True)
        w, h = out.stdout.strip().split(",")[:2]
        return int(w), int(h)
    except Exception:
        return None, None


def probe_duration(path: Path) -> float | None:
    """Thời lượng THẬT của file (giây, ffprobe `format=duration`); None khi không có ffprobe hoặc không đọc được."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=True)
        giay = float(out.stdout.strip().splitlines()[0])
        return giay if giay > 0 else None
    except Exception:
        return None


def lech_thoi_luong(ghi: float | None, thuc: float | None) -> bool:
    """Thời lượng ghi trong Kho (số của nền tảng lúc phân tích) lệch hẳn thời lượng thật của file: quá max(10 giây, 3%)."""
    if not thuc:
        return False
    return not ghi or abs(float(ghi) - thuc) > max(10.0, 0.03 * thuc)


TI_LE_FILE_CUT = 0.9            # file ngắn hơn chừng này lần thời lượng nền tảng báo (và hụt quá 10 giây) là file CỤT


def file_bi_cut(ghi, thuc: float | None) -> bool:
    """File (hoặc luồng) dài `thuc` giây là bản CỤT của video dài `ghi` giây theo nền tảng. Đã gặp 27/11/2026: Bilibili phát bản mp4 gộp sẵn chỉ
    có 55 phút đầu của video 2 giờ 45 (đủ từng byte theo dung lượng nền tảng báo, nên tải "thành công"); trước đó Kho không kiểm và lưu luôn."""
    try:
        ghi = float(ghi or 0)
    except (TypeError, ValueError):
        return False
    return bool(thuc and ghi and thuc < ghi * TI_LE_FILE_CUT and ghi - thuc > 10)


def thoi_luong_dung(path: Path, ghi: float | None) -> float | None:
    """Thời lượng nên ghi cho file vừa lưu (đã qua kiểm file cụt): số đo được từ CHÍNH file khi nó lệch hẳn số của nền tảng (nền tảng không báo,
    báo ngắn hơn file...), không đo được thì giữ số của nền tảng. File ngắn hơn hẳn số của nền tảng là file CỤT (`file_bi_cut`), không phải số sai:
    nơi lưu phải từ chối nó trước khi tới đây."""
    thuc = probe_duration(path)
    return round(thuc, 3) if lech_thoi_luong(ghi, thuc) else ghi


def set_nhieu_phan(item_id: str, thong_tin: dict) -> bool:
    """Ghi `nhieu_phan` = {bvid, p, tong} cho một mục là một phần của video Bilibili nhiều phần (`tong` = 1: đã hỏi, không phải nhiều phần)."""
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        item["nhieu_phan"] = dict(thong_tin)
        _save_index(items)
    return True


def set_duration(item_id: str, giay: float) -> bool:
    """Sửa thời lượng đã ghi của một mục (đo lại từ file thật khi số cũ sai)."""
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        item["duration"] = round(float(giay), 3)
        _save_index(items)
    return True


def backfill_sizes() -> int:
    """Mục lưu từ bản cũ chưa có `width` (còn `height` chỉ là độ cao lúc phân tích): đọc kích thước thật của file một lần.
    Chạy ở luồng nền lúc khởi động, probe ngoài khoá và ghi một lần cho cả lô. Trả số mục đã cập nhật."""
    if not LIBRARY_ENABLED:
        return 0
    try:
        with _index_lock:
            todo = [(i["id"], _file_path(i)) for i in _snapshot()[0]
                    if i.get("id") and not i.get("width") and not i.get("size_probed")]
        found, unreadable = {}, set()
        for item_id, path in todo:
            if path.is_file():
                w, h = probe_size(path)
                if w and h:
                    found[item_id] = (w, h)
                else:
                    unreadable.add(item_id)            # không có hình/ffprobe không đọc được: đừng thử lại mỗi lần khởi động
        if not found and not unreadable:
            return 0
        with _index_lock:
            items = _load_index()
            n = 0
            for i in items:
                if i.get("id") in found and not i.get("width"):
                    i["width"], i["height"] = found[i["id"]]
                    n += 1
                elif i.get("id") in unreadable:
                    i["size_probed"] = True
            _save_index(items)
        return n
    except Exception:
        return 0                                          # chỉ là thông tin hiển thị, không được làm hỏng khởi động


def _file_path(item: dict) -> Path:
    p = LIBRARY_DIR / (item.get("rel") or "__none__")
    return p if _inside(p) else LIBRARY_DIR / "__invalid__"        # chỉ mục bị sửa tay trỏ ra ngoài kho thì coi như mất file


def _audio_path(item: dict) -> Path | None:
    """File tiếng của mục lưu tách riêng (None nếu mục là file gộp sẵn)."""
    rel = item.get("audio_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) else LIBRARY_DIR / "__invalid__"


def _thumb_path(item: dict) -> Path | None:
    rel = item.get("thumb_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def chep_anh_bia_goc(nguon: dict | None, dich: Path) -> bool:
    """Chép ảnh bìa gốc của mục `nguon` ra `dich` (ảnh bìa của một PHẦN cắt từ nó). False nếu `nguon` không có ảnh hoặc chép lỗi: người gọi tự lấy khung hình.
    Ghi qua file tạm rồi đổi tên (không để lại ảnh dở) và KHÔNG giữ giờ của file nguồn: bản JPEG để đăng (`dang_trinh_duyet.anh_bia_goc_dang`) so giờ để biết
    ảnh đã đổi."""
    goc = _thumb_path(nguon) if nguon else None
    if goc is None:
        return False
    tam = dich.with_name(dich.name + ".part")
    try:
        shutil.copyfile(goc, tam)
        os.replace(tam, dich)
        return True
    except OSError:
        tam.unlink(missing_ok=True)
        return False


def _thumb_vi_path(item: dict) -> Path | None:
    """Ảnh bìa tiếng Việt / ảnh bìa mới do AI làm (`.vi.jpg`, `ai/services/anh_bia_viet.py`, `quy_trinh.tao_anh_bia_moi`), nằm cạnh ảnh gốc."""
    rel = item.get("thumb_vi_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def set_thumb_vi(item_id: str, rel: str | None) -> bool:
    """Ghi (hoặc xoá, rel None) đường dẫn ảnh bìa tiếng Việt của một mục. rel là đường dẫn tương đối trong kho."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if rel is None:
            item.pop("thumb_vi_rel", None)
        else:
            item["thumb_vi_rel"] = rel
        _save_index(items)
    return True


def _public_edit(item: dict) -> dict | None:
    """Dấu "đã chỉnh sửa" của một mục (không kèm thông số đầy đủ: lấy bằng get_edit khi mở trình chỉnh sửa)."""
    e = item.get("edit")
    if not isinstance(e, dict):
        return None
    return {"at": e.get("at"), "format": e.get("format") or "original", "fit": e.get("fit"), "output": e.get("output"),
            "name": e.get("name"), "product_id": e.get("product_id"), "product_ids": e.get("product_ids") or [],
            "count": e.get("count") or 1}


def get_edit(item_id: str) -> dict | None:
    """Dấu và thông số lần chỉnh sửa gần nhất của một mục (None nếu chưa chỉnh sửa)."""
    item = get_item(item_id)
    e = (item or {}).get("edit")
    if not isinstance(e, dict):
        return None
    return {**(_public_edit(item) or {}), "params": e.get("params") if isinstance(e.get("params"), dict) else {}}


def set_edit(item_id: str, data: dict | None) -> bool:
    """Ghi (hoặc xoá, data None) dấu đã chỉnh sửa và thông số của một mục. Số lần xuất cộng dồn."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if data is None:
            item.pop("edit", None)
        else:
            prev = item.get("edit") if isinstance(item.get("edit"), dict) else {}
            item["edit"] = {
                "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
                "format": str(data.get("format") or "original")[:12], "fit": str(data.get("fit") or "")[:8] or None,
                "output": str(data.get("output") or "")[:6] or None, "name": str(data.get("name") or "")[:150] or None,
                "product_id": data.get("product_id") or None, "product_ids": [str(x) for x in (data.get("product_ids") or [])][:50],
                "count": int(prev.get("count") or 0) + 1,
                "params": data.get("params") if isinstance(data.get("params"), dict) else {},
            }
        _save_index(items)
    return True


def save_edit_products(item_id: str, files: list) -> list:
    """Lưu các bản xuất [(file, tiêu đề, thời lượng)] vào Kho (ClipNest / Thành phẩm: Chỉnh sửa), thay các bản của lần
    chỉnh sửa trước của cùng mục. Trả danh sách mã mục mới theo thứ tự."""
    e = (get_item(item_id) or {}).get("edit") or {}
    old = list(e.get("product_ids") or ([e["product_id"]] if e.get("product_id") else []))
    ids = [add_product(src, title, "Chỉnh sửa", item_id, duration, None, thay_ban_cu=False)["id"] for src, title, duration in files]   # nhiều phần cùng lúc: tự thay bản cũ ở dưới
    for oid in old:
        if oid not in ids:
            delete_item(oid)
    return ids


def _srt_path(item: dict) -> Path | None:
    rel = item.get("srt_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


# Số dòng lời gốc tối đa lưu cạnh một video: bằng `long_tieng.DUB_MAX_CUES`. Trước 25/11/2026 là 3000 và CẮT IM LẶNG phần sau: video 3607 dòng (bbbc57fa92cd)
# chỉ lưu 3000 dòng, lồng tiếng lần đầu đủ (dùng danh sách trong bộ nhớ) nhưng chạy lại từ lời gốc đã lưu thì mất đoạn cuối video.
CUES_MAX = 12000           # 15/12/2026 nâng từ 6000 cùng `DUB_MAX_CUES` (video 5 giờ)


def _cues_path(item: dict, khoa: str = "cues_rel") -> Path | None:
    """File lời gốc lưu cạnh video: `<tiêu đề>.cues.json` (lời gốc DÙNG cho các bước sau: nhận dạng giọng nói, hoặc chữ trên hình đã hiệu đính) hoặc, với khoá
    `cues_tho_rel`, `<tiêu đề>.cues-tho.json` (chữ đọc từ hình CHƯA hiệu đính, xem `save_cues_tho`)."""
    rel = item.get(khoa)
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def get_cues(item_id: str) -> tuple | None:
    """(mã ngôn ngữ hoặc None, các dòng [bắt đầu, độ dài, chữ]) đã nhận dạng trước đó của một mục; None nếu chưa có.
    Dùng lại khi chạy lại một video lỗi hoặc dựng lại với tuỳ chọn khác, khỏi nhận dạng giọng nói lần nữa."""
    return _doc_cues(item_id, "cues_rel")


def get_cues_tho(item_id: str) -> tuple | None:
    """Như `get_cues` nhưng là bản chữ đọc từ hình CHƯA hiệu đính (kết quả OCR thô), giữ riêng để hiệu đính lại hay chạy lại không phải đọc lại hình (mất cả chục phút)."""
    return _doc_cues(item_id, "cues_tho_rel")


def _doc_cues(item_id: str, khoa: str) -> tuple | None:
    item = get_item(item_id)
    path = _cues_path(item, khoa) if item else None
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        cues = [[float(c[0]), float(c[1]), str(c[2])] for c in data["cues"]]
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None
    if not cues:
        return None
    lang = data.get("lang")
    return (str(lang)[:12] if lang else None), cues


def cues_by(item_id: str) -> str | None:
    """Nguồn của lời gốc đã lưu ("asr", "meta", "ocr", "ocr:<vị trí>"), None nếu chưa lưu hoặc bản cũ không ghi nguồn.
    Meta AI/OCR chỉ dùng lại bản đã lưu khi đúng nguồn của chúng (không lấy lời whisper thay cho lựa chọn của người dùng)."""
    return _by_cues(item_id, "cues_rel")


def cues_tho_by(item_id: str) -> str | None:
    """Nguồn của bản chữ OCR thô đã lưu (`ocr:<vị trí>`), None nếu chưa có."""
    return _by_cues(item_id, "cues_tho_rel")


def _by_cues(item_id: str, khoa: str) -> str | None:
    item = get_item(item_id)
    path = _cues_path(item, khoa) if item else None
    if path is None:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("by") or None
    except (OSError, ValueError, AttributeError):
        return None


def save_cues(item_id: str, lang: str | None, cues: list, by: str | None = None) -> bool:
    """Lưu lời gốc của một mục cạnh file video (ghi đè bản cũ). `by` là nguồn của lời (không truyền thì giữ nguồn đã ghi).
    Lỗi ghi file chỉ trả False, không làm hỏng việc đang chạy."""
    return _luu_cues(item_id, lang, cues, by, ".cues.json", "cues_rel")


def save_cues_tho(item_id: str, lang: str | None, cues: list, by: str | None = None) -> bool:
    """Lưu chữ đọc từ hình CHƯA hiệu đính (kết quả OCR thô) thành một file RIÊNG (`.cues-tho.json`), không đụng `.cues.json`. Lý do: hiệu đính (sửa lỗi
    nhận dạng) ghi đè `.cues.json`, nên nếu chỉ có một file thì bản thô mất; và hiệu đính bị cắt ngang (lỗi, huỷ, khởi động lại) sẽ để bản thô nằm ở
    `.cues.json` như thể đã hiệu đính. Có bản thô thì chạy lại chỉ hiệu đính lại (vài phút), không đọc lại hình (cả chục phút)."""
    return _luu_cues(item_id, lang, cues, by, ".cues-tho.json", "cues_tho_rel")


def _luu_cues(item_id: str, lang: str | None, cues: list, by: str | None, hau_to: str, khoa: str) -> bool:
    if not LIBRARY_ENABLED or not cues:
        return False
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if not item or not item.get("rel"):
                return False
            path = _file_path(item).with_suffix(hau_to)
            if not _inside(path):
                return False
            try:
                cu = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cu = {}
            if not isinstance(cu, dict):
                cu = {}
            if by is None:
                by = cu.get("by")
            data = {"lang": lang, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
                    "cues": [[round(float(c[0]), 2), round(float(c[1]), 2), str(c[2])] for c in cues[:CUES_MAX]]}
            if by:
                data["by"] = by
            if hau_to == ".cues.json" and cu.get("nhan") and by == cu.get("by"):
                data["nhan"] = cu["nhan"]            # nhãn cảm xúc nghe được đi cùng lời gốc CÙNG NGUỒN (lưu lại sau khi duyệt sửa giờ); nguồn khác ghi đè thì nhãn không còn hợp lệ
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
            item[khoa] = path.relative_to(LIBRARY_DIR).as_posix()
            _save_index(items)
        return True
    except (OSError, ValueError, TypeError, IndexError):
        return False


def bam_cues(cues: list) -> str:
    """Băm nội dung các dòng lời gốc, làm tròn như lúc lưu (`_luu_cues`): đọc lại file đã lưu ra cùng băm."""
    try:
        k = [[round(float(c[0]), 2), round(float(c[1]), 2), str(c[2])] for c in (cues or [])[:CUES_MAX]]
    except (TypeError, ValueError, IndexError):
        return ""
    return hashlib.sha1(json.dumps(k, ensure_ascii=False).encode("utf-8")).hexdigest()


def danh_dau_chuan_hoa(item_id: str, cues: list, info: dict) -> bool:
    """Ghi vào `.cues.json` rằng lời gốc ĐANG LƯU đã được chuẩn hoá (khoá `chuan_hoa`: `info` + băm của đúng các dòng đó), để lần lấy lời gốc sau không gọi AI
    chuẩn hoá lại (`quy_trinh.gather_cues`). Phải gọi SAU `save_cues` của chính các dòng đó; lưu lời gốc khác (sửa tay, làm lại) thì dấu tự mất vì `_luu_cues`
    ghi file mới. Lỗi ghi chỉ trả False (lần sau chuẩn hoá lại, các lô đã làm vẫn còn ở điểm dừng)."""
    if not LIBRARY_ENABLED or not cues:
        return False
    try:
        with _index_lock:
            item = next((i for i in _load_index() if i.get("id") == item_id), None)
            path = _cues_path(item, "cues_rel") if item else None
            if path is None:
                return False
            data = json.loads(path.read_text(encoding="utf-8"))
            data["chuan_hoa"] = {**{k: v for k, v in (info or {}).items() if isinstance(v, (str, int, float, bool))}, "bam": bam_cues(cues)}
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        return True
    except (OSError, ValueError, TypeError, IndexError, AttributeError):
        return False


def get_chuan_hoa(item_id: str) -> dict | None:
    """Dấu chuẩn hoá của lời gốc đang lưu (`danh_dau_chuan_hoa`), None nếu chưa có."""
    item = get_item(item_id)
    path = _cues_path(item, "cues_rel") if item else None
    if path is None:
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8")).get("chuan_hoa")
    except (OSError, ValueError, AttributeError):
        return None
    return d if isinstance(d, dict) else None


NHAN_MAC_DINH = "binh_thuong"    # nhãn cảm xúc của dòng không tìm lại được nhãn đã lưu (cùng mã với `cam_xuc.MAC_DINH`; Kho không import giong_noi)
NHAN_KHOP_TOI_THIEU = 0.9        # tỉ lệ dòng hiện tại tìm lại được nhãn đã lưu tối thiểu để dùng nhãn (cắt đoạn kết, sửa vài dòng vẫn dùng được; chữ đổi nhiều thì không)


def _bam_chu(chu) -> str:
    return hashlib.sha1(str(chu).strip().encode("utf-8")).hexdigest()[:8]


def save_nhan_cues(item_id: str, cues: list, nhan: list) -> bool:
    """Lưu nhãn cảm xúc từng dòng của lời gốc đã lưu (nghe được từ giọng nói, xem `phu_de_grok`) NGAY TRONG file `.cues.json` (khoá `nhan`: [[băm chữ, nhãn], ...] theo thứ tự dòng).
    Khớp lại theo băm CHỮ chứ không theo vị trí, nên cắt đoạn kết hay chỉnh giờ ở bước duyệt vẫn dùng được (`get_nhan_cues`). Phải gọi SAU `save_cues` của chính bản lời đó.
    Lỗi ghi chỉ trả False (bước "Gắn nhãn cảm xúc" sẽ nhờ DeepSeek đoán như khi không có nhãn)."""
    if not LIBRARY_ENABLED or not cues or len(cues) != len(nhan):
        return False
    try:
        with _index_lock:
            item = next((i for i in _load_index() if i.get("id") == item_id), None)
            path = _cues_path(item, "cues_rel") if item else None
            if path is None:
                return False
            data = json.loads(path.read_text(encoding="utf-8"))
            data["nhan"] = [[_bam_chu(c[2]), str(n)[:20]] for c, n in zip(cues[:CUES_MAX], nhan)]
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        return True
    except (OSError, ValueError, TypeError, IndexError, AttributeError):
        return False


def get_nhan_cues(item_id: str, cues: list) -> list | None:
    """Nhãn cảm xúc (mã) cho từng dòng của `cues`, lấy từ nhãn đã lưu cạnh lời gốc (`save_nhan_cues`); None nếu chưa có hoặc chữ đã đổi quá nhiều (ít hơn `NHAN_KHOP_TOI_THIEU`
    số dòng tìm lại được nhãn). Khớp theo băm chữ, chữ trùng nhau lấy nhãn theo thứ tự; dòng không tìm thấy nhãn là `NHAN_MAC_DINH`."""
    item = get_item(item_id)
    path = _cues_path(item) if item else None
    if path is None or not cues:
        return None
    try:
        cho: dict = {}
        for h, n in json.loads(path.read_text(encoding="utf-8"))["nhan"]:
            cho.setdefault(str(h), []).append(str(n))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    out, khop = [], 0
    for c in cues:
        hang = cho.get(_bam_chu(c[2]))
        if hang:
            out.append(hang.pop(0))
            khop += 1
        else:
            out.append(NHAN_MAC_DINH)
    return out if khop >= NHAN_KHOP_TOI_THIEU * len(cues) else None


def get_meta_vi(item_id: str, key: str) -> tuple | None:
    """(tên, mô tả) tiếng Việt đã dịch của một mục nếu đúng `key` (băm của tên, mô tả, thể loại và ghi chú dịch), không thì None.
    Dùng lại khi chạy lại video, khỏi dịch tên và mô tả lần nữa (cũng không tốn lượt DeepSeek)."""
    item = get_item(item_id)
    mv = (item or {}).get("meta_vi")
    if isinstance(mv, dict) and mv.get("key") == key and isinstance(mv.get("title"), str):
        return mv["title"], str(mv.get("desc") or "")
    return None


def get_meta_tags(item_id: str, key: str) -> list | None:
    """Hashtag đã gợi ý cùng lúc với tên/mô tả (cùng `key`); None nếu chưa có (bản lưu từ trước khi có hashtag) để người gọi tự gợi ý khi cần."""
    mv = (get_item(item_id) or {}).get("meta_vi")
    if isinstance(mv, dict) and mv.get("key") == key and isinstance(mv.get("tags"), list):
        return [str(t) for t in mv["tags"]]
    return None


def bu_buoc_tang(item_id: str, khoa: str, them: int = 1) -> int:
    """Tăng số lần quy trình đã TỰ bù công đoạn `khoa` cho video gốc này (`bu_buoc` = {khoa: số lần}); trả số lần sau khi tăng, 0 nếu không có mục.
    Dùng để chặn vòng lặp: công đoạn bù hoài vẫn thiếu thì dừng, để người xử lý (mục "Cần chú ý" nêu). `them` = -1 trả lại một lượt (lỗi tạm thời
    không phải của video, như AI tạo ảnh vừa hết hạn mức); không xuống dưới 0."""
    if not LIBRARY_ENABLED:
        return 0
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return 0
        dem = dict(item.get("bu_buoc") or {})
        dem[khoa] = max(0, int(dem.get(khoa) or 0) + them)
        item["bu_buoc"] = dem
        _save_index(items)
        return dem[khoa]


def bu_buoc_xoa(item_id: str, cac_khoa: list | tuple | None = None) -> bool:
    """Xoá bộ đếm bù của các công đoạn `cac_khoa` (không truyền = xoá hết): gọi khi video đã đủ công đoạn, để lần thiếu sau (đổi tuỳ chọn quy trình)
    được bù lại từ đầu. Khoá phụ "<công đoạn>~<tên>" (như "newcover~tam": số lần đã trả lại lượt vì lỗi tạm thời của AI) đi theo công đoạn của nó.
    Trả True nếu có gì bị xoá."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or not item.get("bu_buoc"):
            return False
        dem = {k: v for k, v in item["bu_buoc"].items() if cac_khoa is not None and k.split("~", 1)[0] not in cac_khoa}
        if dem:
            item["bu_buoc"] = dem
        else:
            item.pop("bu_buoc", None)
        _save_index(items)
        return True


def set_anh_bia_dang(item_id: str, trang_thai: dict | None) -> bool:
    """Ghi (hoặc bỏ, khi `trang_thai` None) kết quả lần CHUẨN BỊ ẢNH BÌA gần nhất của tầng Studio cho thành phẩm này (`anh_bia_dang` = {kieu, so_lan, loi, at},
    xem `tu_dong_hoa/services/anh_bia_dang.py`). True nếu có mục."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if trang_thai:
            item["anh_bia_dang"] = dict(trang_thai)
        elif "anh_bia_dang" in item:
            item.pop("anh_bia_dang", None)
        else:
            return True
        _save_index(items)
        return True


def clear_meta_vi(item_id: str) -> bool:
    """Bỏ tên / mô tả / hashtag đã viết lại của một mục (bấm làm lại bước "Viết lại tên và mô tả": lần chạy sau AI viết mới). True nếu có gì bị bỏ."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or "meta_vi" not in item:
            return False
        item.pop("meta_vi", None)
        _save_index(items)
    return True


def save_meta_vi(item_id: str, key: str, title: str, desc: str, tags: list | None = None) -> bool:
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        item["meta_vi"] = {"key": key, "title": title, "desc": desc}
        if tags is not None:
            item["meta_vi"]["tags"] = [str(t)[:40] for t in tags][:12]
        _save_index(items)
        return True


def get_gender(item_id: str, key: str) -> dict | None:
    """Kết quả nhận dạng giọng nam/nữ của người nói trong video gốc nếu đúng `key` (băm của lời gốc), không thì None.
    Dùng lại khi chạy lại video, khỏi đọc âm thanh lần nữa."""
    g = (get_item(item_id) or {}).get("gender_detect")
    if isinstance(g, dict) and g.get("key") == key:
        return {k: g.get(k) for k in ("gender", "f0", "frames", "sure")}
    return None


def save_gender(item_id: str, key: str, result: dict) -> bool:
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        item["gender_detect"] = {"key": key, **{k: result.get(k) for k in ("gender", "f0", "frames", "sure")}}
        _save_index(items)
        return True


def get_speakers(item_id: str, key: str) -> dict | None:
    """Giới tính của người nói ở từng dòng lời gốc (`nhan_dien_gioi_tinh.gan_nguoi_noi`: {"genders", "split", "counts"}) nếu đúng `key`
    (băm của kích thước file và mốc các dòng), không thì None. Dùng lại khi chạy lại video, khỏi đọc âm thanh lần nữa."""
    g = (get_item(item_id) or {}).get("speaker_detect")
    if isinstance(g, dict) and g.get("key") == key and isinstance(g.get("genders"), list):
        return {k: g.get(k) for k in ("genders", "split", "counts")}
    return None


def save_speakers(item_id: str, key: str, result: dict) -> bool:
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        item["speaker_detect"] = {"key": key, **{k: result.get(k) for k in ("genders", "split", "counts")}}
        _save_index(items)
        return True


def clear_speakers(item_id: str) -> bool:
    """Xoá giới tính từng dòng đã lưu của một mục (lần sau đo lại)."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or "speaker_detect" not in item:
            return False
        item.pop("speaker_detect")
        _save_index(items)
        return True


def clear_gender(item_id: str) -> bool:
    """Xoá kết quả nhận dạng giọng nam/nữ đã lưu của một mục (lần sau đo lại)."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or "gender_detect" not in item:
            return False
        item.pop("gender_detect")
        _save_index(items)
        return True


def clear_cues(item_id: str, ca_ban_tho: bool = False) -> bool:
    """Xoá lời gốc đang dùng của một mục (để lần sau lấy lại từ đầu). Mặc định GIỮ bản chữ OCR thô (`save_cues_tho`): lấy lại lời gốc thì chỉ hiệu đính lại,
    không đọc lại hình; `ca_ban_tho=True` (làm lại hẳn từ bước Lời gốc) thì xoá luôn bản thô."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        da_xoa = False
        for khoa in ("cues_rel", "cues_tho_rel") if ca_ban_tho else ("cues_rel",):
            if not item.get(khoa):
                continue
            path = _cues_path(item, khoa)
            if path is not None:
                try:
                    path.unlink()
                except OSError:
                    pass
            item.pop(khoa, None)
            da_xoa = True
        if da_xoa:
            _save_index(items)
    return da_xoa


def _scan_path(item: dict) -> Path | None:
    """File kết quả dò vị trí phụ đề cứng lưu cạnh video: <tiêu đề>.chu.json."""
    rel = item.get("scan_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def get_scan(item_id: str, key: str) -> dict | None:
    """Kết quả dò vị trí chữ trên hình (`phu_de/vi_tri_chu.quet`: {"buoc", "khung"}) đã lưu của một mục, nếu còn đúng `key`
    (kích thước file + bước lấy mẫu). Dùng lại cho bước che phụ đề và lần đọc chữ sau, khỏi quét lại cả video."""
    item = get_item(item_id)
    path = _scan_path(item) if item else None
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("key") != key or not isinstance(data.get("khung"), list):
        return None
    return data


def save_scan(item_id: str, key: str, buoc: float, khung: list) -> bool:
    """Lưu kết quả dò vị trí chữ trên hình cạnh video (ghi đè). Lỗi ghi file chỉ trả False."""
    if not LIBRARY_ENABLED or not khung:
        return False
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if not item or not item.get("rel"):
                return False
            path = _file_path(item).with_suffix(".chu.json")
            if not _inside(path):
                return False
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps({"key": key, "buoc": buoc, "khung": khung}), encoding="utf-8")
            os.replace(tmp, path)
            item["scan_rel"] = path.relative_to(LIBRARY_DIR).as_posix()
            _save_index(items)
        return True
    except (OSError, ValueError, TypeError):
        return False


def update_stages(item_id: str, fn) -> bool:
    """Sửa trạng thái các công đoạn của một mục (dung_video/services/quy_trinh_chuan.py): fn(stages) sửa dict tại chỗ, một lần ghi chỉ mục."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        stages = dict(item["stages"]) if isinstance(item.get("stages"), dict) else {}
        fn(stages)
        if stages:
            item["stages"] = stages
        else:
            item.pop("stages", None)
        _save_index(items)
    return True


def _tr_path(item: dict) -> Path | None:
    rel = item.get("tr_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_file() else None


def _read_tr_data(item: dict) -> dict:
    """Cả nội dung file `.tr.json` của mục: {"langs": bản dịch đã xong theo ngôn ngữ, "partial": bản dịch DỞ theo ngôn ngữ}; thiếu/hỏng thì {}."""
    path = _tr_path(item)
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_translations(item: dict) -> dict:
    langs = _read_tr_data(item).get("langs")
    return langs if isinstance(langs, dict) else {}


def _read_partial(item: dict) -> dict:
    partial = _read_tr_data(item).get("partial")
    return partial if isinstance(partial, dict) else {}


def get_translation(item_id: str, lang: str, key: str, count: int) -> list | None:
    """Bản dịch đã lưu của một ngôn ngữ nếu đúng `key` (băm của lời gốc + thể loại + ghi chú dịch) và đủ `count` dòng.
    Đổi lời gốc hay cách dịch thì key đổi nên tự không khớp; không bao giờ dùng bản dịch của nội dung khác."""
    item = get_item(item_id)
    entry = _read_translations(item).get(lang) if item else None
    if not isinstance(entry, dict) or entry.get("key") != key:
        return None
    texts = entry.get("texts")
    if not isinstance(texts, list) or len(texts) != count or not all(isinstance(t, str) for t in texts):
        return None
    return texts


def translation_by(item_id: str, lang: str, key: str) -> str | None:
    """AI đã dịch bản dịch đã lưu (đúng `key`), để lần dùng lại vẫn ghi được "Claude (bản đã lưu)" thay vì chỉ "bản dịch đã nhớ"; bản lưu trước 28/11/2026 không có."""
    item = get_item(item_id)
    entry = _read_translations(item).get(lang) if item else None
    if not isinstance(entry, dict) or entry.get("key") != key:
        return None
    by = entry.get("by")
    return by if isinstance(by, str) and by.strip() else None


def save_translation(item_id: str, lang: str, key: str, texts: list, by: str | None = None) -> bool:
    """Lưu bản dịch một ngôn ngữ cạnh video (<tiêu đề>.tr.json). Chỉ gọi khi MỌI dòng đã dịch được (không dính dòng
    rơi về nguyên văn do lỗi dịch), nếu không bản lỗi sẽ bị dùng lại mãi. `by`: AI đã dịch (không truyền thì giữ tên cũ khi cùng `key`,
    ví dụ lúc lưu lại bản đã rút gọn dòng)."""
    if not LIBRARY_ENABLED or not texts:
        return False
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if not item or not item.get("rel"):
                return False
            path = _file_path(item).with_suffix(".tr.json")
            if not _inside(path):
                return False
            langs = _read_translations(item)
            cu = langs.get(lang) if isinstance(langs.get(lang), dict) else {}
            if by is None and cu.get("key") == key and isinstance(cu.get("by"), str):
                by = cu["by"]
            langs[lang] = {"key": key, "texts": [str(t) for t in texts], **({"by": str(by)[:200]} if by else {})}
            partial = _read_partial(item)
            partial.pop(lang, None)                              # đã dịch xong: bản dở của ngôn ngữ này hết cần
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps({"langs": langs, **({"partial": partial} if partial else {})}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
            item["tr_rel"] = path.relative_to(LIBRARY_DIR).as_posix()
            _save_index(items)
        return True
    except (OSError, ValueError, TypeError):
        return False


def get_partial_translation(item_id: str, lang: str, key: str, count: int) -> dict | None:
    """Bản dịch DỞ của một ngôn ngữ nếu đúng `key` (xem `get_translation`) và không dài hơn `count` dòng: {"drafts": các dòng đã dịch nháp từ đầu,
    "polish": trạng thái bước rà lại hoặc None}. Để lần chạy lại (hoặc sau khi server khởi động lại giữa chừng) tiếp tục từ chỗ đã làm chứ không dịch lại từ đầu."""
    item = get_item(item_id)
    entry = _read_partial(item).get(lang) if item else None
    if not isinstance(entry, dict) or entry.get("key") != key:
        return None
    drafts = entry.get("drafts")
    if not isinstance(drafts, list) or len(drafts) > count or not all(isinstance(t, str) for t in drafts):
        return None
    polish = entry.get("polish")
    return {"drafts": drafts, "polish": polish if isinstance(polish, dict) else None}


def save_partial_translation(item_id: str, lang: str, key: str, drafts: list, polish: dict | None = None) -> bool:
    """Lưu bản dịch DỞ (các dòng đã dịch nháp từ đầu, kèm trạng thái rà lại) cạnh bản dịch đã xong trong `<tiêu đề>.tr.json`, gọi sau MỖI lô để mất điện,
    khởi động lại hay huỷ giữa chừng không mất phần đã dịch. KHÔNG bao giờ được dùng như bản dịch xong (`get_translation` không đọc nó); `save_translation`
    xoá nó khi dịch xong."""
    if not LIBRARY_ENABLED or not drafts:
        return False
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if not item or not item.get("rel"):
                return False
            path = _file_path(item).with_suffix(".tr.json")
            if not _inside(path):
                return False
            partial = _read_partial(item)
            partial[lang] = {"key": key, "drafts": [str(t) for t in drafts], "polish": polish}
            data = {"langs": _read_translations(item), "partial": partial}
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
            rel = path.relative_to(LIBRARY_DIR).as_posix()
            if item.get("tr_rel") != rel:                        # chỉ ghi lại chỉ mục khi cần: hàm này chạy sau mỗi lô nên không làm nặng
                item["tr_rel"] = rel
                _save_index(items)
        return True
    except (OSError, ValueError, TypeError):
        return False


def clear_translations(item_id: str) -> bool:
    """Xoá mọi bản dịch đã lưu của một mục (bắt dịch lại từ đầu)."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or not item.get("tr_rel"):
            return False
        path = _tr_path(item)
        if path is not None:
            try:
                path.unlink()
            except OSError:
                pass
        item.pop("tr_rel", None)
        _save_index(items)
    return True


_LANG_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$")


def _voice_dir(item: dict) -> Path | None:
    """Thư mục bản tiếng đã đọc và mix của một mục (<tiêu đề>.voice/), nằm cạnh video."""
    rel = item.get("voice_rel")
    if not rel:
        return None
    p = LIBRARY_DIR / rel
    return p if _inside(p) and p.is_dir() else None


def get_voice(item_id: str, lang: str, key: str, need_m4a: bool = False) -> dict | None:
    """Bản tiếng đã đọc và mix của một ngôn ngữ nếu đúng `key` (băm của lời dịch, giọng, tốc độ, trộn tiếng gốc...):
    {"mp3": Path, "m4a": Path | None}. Thiếu file, sai key, hay cần m4a mà chưa có thì None. Không bao giờ dùng bản của
    nội dung khác vì key đổi theo mọi đầu vào làm đổi tiếng."""
    if not _LANG_RE.match(lang or ""):
        return None
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return None
    try:
        meta = json.loads((d / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    mp3, m4a = d / f"{lang}.mp3", d / f"{lang}.m4a"
    if not isinstance(meta, dict) or meta.get("key") != key or not mp3.is_file() or (need_m4a and not m4a.is_file()):
        return None
    moc = meta.get("moc")
    return {"mp3": mp3, "m4a": m4a if m4a.is_file() else None, "moc": moc if isinstance(moc, list) else None}


def _ensure_voice_dir(item_id: str) -> Path | None:
    """Thư mục `<tiêu đề>.voice/` của mục (tạo và ghi `voice_rel` vào chỉ mục nếu chưa có); None khi mục không có file hợp lệ.
    Chứa các kết quả trung gian lồng tiếng: từng dòng đã đọc, bản tiếng đã trộn, video đã dựng. Xoá cùng `clear_voice`/`delete_item`."""
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is not None:
        return d
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or not item.get("rel"):
            return None
        d = _file_path(item).with_suffix(".voice")
        if not _inside(d):
            return None
        d.mkdir(parents=True, exist_ok=True)
        if item.get("voice_rel") != d.relative_to(LIBRARY_DIR).as_posix():
            item["voice_rel"] = d.relative_to(LIBRARY_DIR).as_posix()
            _save_index(items)
    return d


LINE_KEY_RE = re.compile(r"^[0-9a-f]{40}$")
LINE_EXTS = (".mp3", ".flac")


def get_line(item_id: str, key: str) -> Path | None:
    """File tiếng của MỘT dòng đã đọc (khoá = băm của giọng, tốc độ, chữ; xem long_tieng._khoa_dong) hoặc None. Nằm trong
    `<tiêu đề>.voice/lines/` nên xoá cùng bản tiếng (`clear_voice`, `delete_item`, `archive_item`)."""
    if not LINE_KEY_RE.match(key or ""):
        return None
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return None
    for ext in LINE_EXTS:
        p = d / "lines" / f"{key}{ext}"
        try:
            if p.is_file() and p.stat().st_size > 0:
                return p
        except OSError:
            return None
    return None


def save_line(item_id: str, key: str, src: Path) -> bool:
    """Lưu tiếng của một dòng đã đọc (chép file, vì thư mục tác vụ sẽ bị dọn). Chỉ nhận .mp3/.flac. Lỗi ghi file chỉ trả False.
    Không ghi chỉ mục mỗi dòng: chỉ lần đầu của mục (chưa có thư mục `.voice`) mới ghi `voice_rel`."""
    if not LIBRARY_ENABLED or not LINE_KEY_RE.match(key or "") or Path(src).suffix.lower() not in LINE_EXTS:
        return False
    try:
        d = _ensure_voice_dir(item_id)
        if d is None:
            return False
        (d / "lines").mkdir(exist_ok=True)
        dst = d / "lines" / f"{key}{Path(src).suffix.lower()}"
        tmp = dst.with_name(dst.name + f".{threading.get_ident()}.tmp")      # nhiều ngôn ngữ cùng ghi: tên tạm riêng từng luồng
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        return True
    except (OSError, ValueError):
        return False


CK_TEN_RE = re.compile(r"^[a-z0-9_]{1,40}$")


def get_checkpoint(item_id: str, ten: str, khoa: str) -> dict:
    """Các đơn vị việc ĐÃ LÀM XONG của một việc dài còn dở (`ten`: "ocr", "hieu_dinh", "dich_vi"...): {mã đơn vị: kết quả JSON}, rỗng nếu chưa có hoặc `khoa`
    (băm của đầu vào làm đổi kết quả) không khớp: đổi đầu vào thì không bao giờ dùng lại bản của đầu vào khác. Dùng cho việc gọi AI nhiều lần (đọc chữ trên hình,
    hiệu đính, dịch từng lô): làm đến đâu lưu đến đó, lần chạy lại (hoặc sau khi server khởi động lại giữa chừng) làm TIẾP phần còn thiếu. Nằm trong
    `<tiêu đề>.voice/ck/` nên xoá cùng bản tiếng (`clear_voice`, `delete_item`, `archive_item`); việc xong thì người gọi `clear_checkpoint`."""
    if not CK_TEN_RE.match(ten or ""):
        return {}
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return {}
    try:
        data = json.loads((d / "ck" / f"{ten}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("khoa") != khoa or not isinstance(data.get("don_vi"), dict):
        return {}
    return data["don_vi"]


def save_checkpoint(item_id: str, ten: str, khoa: str, don_vi: dict) -> bool:
    """Ghi (thay hẳn) các đơn vị đã làm xong của việc `ten`. Gọi sau MỖI đơn vị nên chỉ ghi một file nhỏ, không đụng chỉ mục (trừ lần đầu của mục chưa có
    thư mục `.voice`). Lỗi ghi file chỉ trả False: việc dài vẫn chạy, chỉ là không lưu được giữa chừng."""
    if not LIBRARY_ENABLED or not CK_TEN_RE.match(ten or ""):
        return False
    try:
        d = _ensure_voice_dir(item_id)
        if d is None:
            return False
        (d / "ck").mkdir(exist_ok=True)
        dst = d / "ck" / f"{ten}.json"
        tmp = dst.with_name(dst.name + f".{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps({"khoa": khoa, "don_vi": don_vi}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, dst)
        return True
    except (OSError, ValueError, TypeError):
        return False


def clear_checkpoint(item_id: str, ten: str) -> None:
    """Bỏ các đơn vị đã lưu của việc `ten` (việc đã xong và kết quả cuối đã được lưu nơi khác)."""
    if not CK_TEN_RE.match(ten or ""):
        return
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is not None:
        try:
            (d / "ck" / f"{ten}.json").unlink(missing_ok=True)
        except OSError:
            pass


RENDER_KINDS = ("dub", "edit")      # dub: video đã ghép tiếng + phụ đề (bước Dựng video); edit: bản đã chỉnh sửa tự động


def get_render(item_id: str, kind: str, key: str | None = None) -> Path | None:
    """Video đã dựng của một bước (`dub` hoặc `edit`) lưu cạnh video. Có `key` thì chỉ trả khi đúng khoá (băm của mọi đầu vào làm đổi
    hình ảnh, xem long_tieng._render_key); không truyền `key` thì trả bản đang lưu để XEM."""
    if kind not in RENDER_KINDS:
        return None
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return None
    p = d / "render" / f"{kind}.mp4"
    try:
        meta = json.loads((d / "render" / f"{kind}.json").read_text(encoding="utf-8"))
        if (key is not None and meta.get("key") != key) or not p.is_file() or p.stat().st_size <= 0:
            return None
    except (OSError, ValueError, AttributeError):
        return None
    return p


def save_render(item_id: str, kind: str, key: str, src: Path) -> bool:
    """Lưu video đã dựng của một bước. Nối cứng với file nguồn khi cùng ổ đĩa (không tốn thêm dung lượng, file vẫn còn khi thư mục
    tác vụ bị dọn), không được thì chép. Mỗi bước giữ MỘT bản (bản mới thay bản cũ). Lỗi ghi file chỉ trả False."""
    if not LIBRARY_ENABLED or kind not in RENDER_KINDS or not re.fullmatch(r"[0-9a-f]{40}", key or ""):
        return False
    try:
        d = _ensure_voice_dir(item_id)
        if d is None:
            return False
        (d / "render").mkdir(exist_ok=True)
        dst = d / "render" / f"{kind}.mp4"
        tmp = dst.with_name(dst.name + f".{threading.get_ident()}.tmp")
        tmp.unlink(missing_ok=True)
        try:
            os.link(src, tmp)
        except OSError:
            shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        meta = d / "render" / f"{kind}.json"
        mtmp = meta.with_name(meta.name + ".tmp")
        mtmp.write_text(json.dumps({"key": key, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())}), encoding="utf-8")
        os.replace(mtmp, meta)
        return True
    except (OSError, ValueError):
        return False


def clear_render(item_id: str, kinds: tuple = RENDER_KINDS) -> bool:
    """Xoá video đã dựng của các bước `kinds` (bắt dựng lại). True nếu có file bị xoá."""
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return False
    hit = False
    for kind in kinds:
        for name in (f"{kind}.mp4", f"{kind}.json"):
            p = d / "render" / name
            if p.exists():
                hit = True
                p.unlink(missing_ok=True)
    return hit


def get_voice_file(item_id: str, lang: str) -> Path | None:
    """File mp3 của bản tiếng đã đọc và trộn của một ngôn ngữ (để nghe lại), bất kể khoá còn khớp hay không."""
    if not _LANG_RE.match(lang or ""):
        return None
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    p = d / f"{lang}.mp3" if d is not None else None
    return p if p is not None and p.is_file() else None


def list_voice_langs(item_id: str) -> list:
    """Mã các ngôn ngữ đã có bản tiếng lưu cạnh video."""
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return []
    return sorted(p.stem for p in d.glob("*.mp3") if _LANG_RE.match(p.stem))


def list_translations(item_id: str) -> dict:
    """{ngôn ngữ: [các dòng đã dịch]} của bản dịch đã lưu (để xem, không kiểm khoá)."""
    item = get_item(item_id)
    out = {}
    for lang, entry in (_read_translations(item) if item else {}).items():
        texts = entry.get("texts") if isinstance(entry, dict) else None
        if isinstance(texts, list) and all(isinstance(t, str) for t in texts):
            out[lang] = texts
    return out


def get_gender_info(item_id: str) -> dict:
    """Kết quả nhận dạng giọng nam/nữ đã lưu (để xem): {"gender": {...}|None, "speakers": {...}|None}."""
    item = get_item(item_id) or {}
    g, sp = item.get("gender_detect"), item.get("speaker_detect")
    return {"gender": {k: g.get(k) for k in ("gender", "f0", "frames", "sure")} if isinstance(g, dict) else None,
            "speakers": {k: sp.get(k) for k in ("split", "counts")} if isinstance(sp, dict) else None}


def get_voice_parts(item_id: str, lang: str) -> dict | None:
    """Các yếu tố (lời dịch, giọng, tốc độ, nhạc nền...) của bản tiếng đã lưu, bất kể khoá còn khớp hay không: để báo ĐÚNG yếu tố
    nào đã đổi khi phải đọc lại. None khi chưa có bản lưu hoặc bản cũ không ghi yếu tố."""
    if not _LANG_RE.match(lang or ""):
        return None
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return None
    try:
        parts = json.loads((d / f"{lang}.json").read_text(encoding="utf-8")).get("parts")
    except (OSError, ValueError, AttributeError):
        return None
    return parts if isinstance(parts, dict) else None


def save_voice(item_id: str, lang: str, key: str, mp3: Path, m4a: Path | None, parts: dict | None = None, moc: list | None = None) -> bool:
    """Lưu bản tiếng của một ngôn ngữ cạnh video (chép file, vì thư mục tác vụ sẽ bị dọn). Lỗi ghi file chỉ trả False.
    `parts`: các yếu tố làm ra khoá (xem long_tieng._voice_parts), chỉ để chẩn đoán. `moc`: [giây bắt đầu, giây kết thúc] thật của giọng từng dòng
    (long_tieng._compose_track, giọng có thể trễ sau lời gốc), để lần dùng lại bản tiếng này phụ đề vẫn khớp giọng; `get_voice` trả lại ở khoá "moc"."""
    if not LIBRARY_ENABLED or not _LANG_RE.match(lang or ""):
        return False
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if not item or not item.get("rel"):
                return False
            d = _file_path(item).with_suffix(".voice")
            if not _inside(d):
                return False
            d.mkdir(parents=True, exist_ok=True)
            for name, src in ((f"{lang}.mp3", mp3), (f"{lang}.m4a", m4a)):
                dst = d / name
                if src is None:
                    dst.unlink(missing_ok=True)                  # không có m4a thì bỏ bản cũ để khỏi nhầm với key mới
                    continue
                tmp = d / (name + ".tmp")
                shutil.copyfile(src, tmp)
                os.replace(tmp, dst)
            meta = d / f"{lang}.json"
            tmp = d / f"{lang}.json.tmp"
            tmp.write_text(json.dumps({"key": key, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()), "parts": parts, "moc": moc}), encoding="utf-8")
            os.replace(tmp, meta)
            item["voice_rel"] = d.relative_to(LIBRARY_DIR).as_posix()
            _save_index(items)
        return True
    except (OSError, ValueError):
        return False


# Ảnh bìa mới bằng AI của VIDEO GỐC (15/11/2026): nằm trong thư mục làm việc `<tiêu đề>.voice/` (xoá cùng mục, dọn, loại bỏ), kèm file thông tin
# {khoa, kieu, tay, at, mo_ta}. Mỗi thành phẩm mới nhận một BẢN CHÉP (`anh_bia_dang.chuan_bi` của tầng Studio, 11/12/2026), nên dựng lại video không phải tạo ảnh lại.
ANH_BIA_MOI = "anh-bia-moi.jpg"
ANH_BIA_MOI_GHI = "anh-bia-moi.json"
GIU_ANH_BIA_MOI = (ANH_BIA_MOI, ANH_BIA_MOI_GHI)
# Kết quả lưu theo NỘI DUNG trong `.voice/` không phụ thuộc bản dịch: giọng đọc từng dòng (khoá = giọng + tốc độ + chữ + nhãn) và nhãn cảm xúc (khoá = lời gốc)
GIU_KHI_LAM_LAI_TRUOC_GIONG = ("lines", "ck/cam_xuc.json")


def get_anh_bia_moi(item_id: str) -> tuple | None:
    """(đường dẫn ảnh, thông tin) của ảnh bìa mới đã lưu ở video gốc `item_id`, None nếu chưa có hay hỏng. Có còn dùng được không là việc của người gọi."""
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None or not (d / ANH_BIA_MOI).is_file():
        return None
    try:
        tt = json.loads((d / ANH_BIA_MOI_GHI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return (d / ANH_BIA_MOI, tt) if isinstance(tt, dict) else None


def save_anh_bia_moi(item_id: str, anh: Path, thong_tin: dict) -> bool:
    """Lưu (thay) ảnh bìa mới của video gốc `item_id` bằng bản chép của `anh`, kèm `thong_tin` (thêm `at`). Ghi qua file tạm nên không bao giờ để lại
    ảnh dở; lỗi ghi chỉ trả False (lần sau tạo lại ảnh như trước)."""
    if not LIBRARY_ENABLED or anh is None or not Path(anh).is_file():
        return False
    try:
        d = _ensure_voice_dir(item_id)
        if d is None:
            return False
        tam = d / f"{ANH_BIA_MOI}.{threading.get_ident()}.tmp"
        shutil.copyfile(anh, tam)
        os.replace(tam, d / ANH_BIA_MOI)
        tam = d / f"{ANH_BIA_MOI_GHI}.{threading.get_ident()}.tmp"
        tam.write_text(json.dumps({**thong_tin, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, ensure_ascii=False), encoding="utf-8")
        os.replace(tam, d / ANH_BIA_MOI_GHI)
        return True
    except OSError:
        return False


def clear_anh_bia_moi(item_id: str) -> bool:
    """Bỏ ảnh bìa mới đã lưu ở video gốc (bấm làm lại bước Ảnh bìa mới: lần chạy sau tạo ảnh khác bằng AI). True nếu có gì bị xoá."""
    item = get_item(item_id)
    d = _voice_dir(item) if item else None
    if d is None:
        return False
    hit = False
    for ten in GIU_ANH_BIA_MOI:
        try:
            (d / ten).unlink()
            hit = True
        except OSError:
            pass
    return hit


def xoa_thumb_vi(item_id: str) -> bool:
    """Xoá ảnh bìa tiếng Việt của một mục (file và ô `thumb_vi_rel`). True nếu mục có ảnh để xoá."""
    item = get_item(item_id)
    p = _thumb_vi_path(item) if item else None
    if p is not None:
        try:
            p.unlink()
        except OSError:
            pass
    return set_thumb_vi(item_id, None) and p is not None


def _xoa_tru(thu_muc: Path, giu: set, goc: Path) -> bool:
    """Xoá mọi thứ trong `thu_muc` trừ các đường dẫn `giu` (tương đối với `goc`, dạng posix). True nếu còn giữ lại thứ gì."""
    con = False
    for p in list(thu_muc.iterdir()):
        rel = p.relative_to(goc).as_posix()
        if rel in giu:
            con = True
        elif p.is_dir() and any(g.startswith(rel + "/") for g in giu):
            if _xoa_tru(p, giu, goc):
                con = True
            else:
                shutil.rmtree(p, ignore_errors=True)
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            try:
                p.unlink()
            except OSError:
                pass
    return con


def clear_voice(item_id: str, giu: tuple = ()) -> bool:
    """Xoá mọi bản tiếng đã lưu của một mục (bắt đọc giọng lại từ đầu), kèm video đã dựng và điểm lưu giữa chừng trong `.voice/`. `giu`: các đường dẫn
    (tương đối trong `.voice/`, file hoặc thư mục) được GIỮ LẠI vì là kết quả của việc không phải làm lại (xem `quy_trinh_chuan.invalidate`)."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or not item.get("voice_rel"):
            return False
        d = _voice_dir(item)
        if d is not None and giu and _xoa_tru(d, set(giu), d):
            return True                                   # còn giữ thứ gì đó: thư mục và `voice_rel` ở lại
        if d is not None:
            shutil.rmtree(d, ignore_errors=True)
        item.pop("voice_rel", None)
        _save_index(items)
    return True


def _public_publish(item: dict) -> dict | None:
    p = item.get("publish")
    if not isinstance(p, dict) or p.get("status") not in PUBLISH_STATUSES:
        return None
    return {"status": p["status"], "page": p.get("page"), "targets": p.get("targets") or [], "sent_at": p.get("sent_at"),
            "studio_status": p.get("studio_status"), "dang": p.get("dang") or {}, "error": p.get("error"),
            "attempts": p.get("attempts") or 0, "retry_at": p.get("retry_at"), "via": p.get("via"), "dang_do": p.get("dang_do") or {},
            "muc_tieu": p.get("muc_tieu") or {}, "yt_hien_thi": p.get("yt_hien_thi")}


def _public_marks(item: dict) -> list:
    """Nhãn các công đoạn người dùng làm bằng tay (quy_trinh_chuan.record_manual) của một mục, theo thứ tự công đoạn lưu."""
    stages = item.get("stages") if isinstance(item.get("stages"), dict) else {}
    return [str(r["label"])[:60] for r in stages.values()
            if isinstance(r, dict) and r.get("manual") and r.get("status") == "success" and r.get("label")]


YT_HIEN_THI = ("cong_khai", "rieng_tu")                    # chế độ hiển thị trên YouTube người dùng chọn được khi đăng (dang_trinh_duyet.YT_HIEN_THI_CHON)
MA_ANH_BIA_DANG = ("da_dat", "khong_cho", "chua_thay", "khong_co", "khong_ho_tro")


def set_publish(item_id: str, data: dict | None) -> bool:
    """Ghi (hoặc xoá, data None) dấu gửi sang Studio của một mục. Dấu nằm ở chỉ mục nên còn nguyên khi tác vụ hết hạn."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if data is None:
            item.pop("publish", None)
        else:
            item["publish"] = {
                "status": data["status"], "page": (data.get("page") or "")[:40] or None,
                "targets": [str(t)[:12] for t in (data.get("targets") or [])][:4],
                "sent_at": data.get("sent_at") or time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
                "studio_status": (data.get("studio_status") or "")[:20] or None,
                # `anh_bia`: kết quả ảnh bìa của lần đăng đó (dang_trinh_duyet.ket_qua_anh_bia), chỉ nhận đúng các mã đã định
                "dang": {str(k)[:12]: {"link": (v or {}).get("link"),
                                       **({"anh_bia": (v or {})["anh_bia"]} if (v or {}).get("anh_bia") in MA_ANH_BIA_DANG else {}),
                                       **({"hien_thi": "rieng_tu"} if (v or {}).get("hien_thi") == "rieng_tu" else {})}      # bài YouTube để Riêng tư
                         for k, v in (data.get("dang") or {}).items()},
                "error": (data.get("error") or "")[:700] or None,        # đủ chỗ cho đoạn "[Chẩn đoán: ...]" của bộ đăng (xem dang_trinh_duyet.LOI_TOI_DA)
                # Số lần tự gửi lại đã lỗi và mốc (giây epoch) được thử tiếp; không truyền thì về 0 (gửi thành công là hết nợ)
                "attempts": max(0, min(int(data.get("attempts") or 0), 99)),
                "retry_at": float(data["retry_at"]) if data.get("retry_at") else None,
                # "browser" = đăng bằng trình duyệt (tu_dong_hoa/services/dang_trinh_duyet.py): tự đồng bộ của Studio không được đụng tới
                "via": "browser" if data.get("via") == "browser" else None,
                # Tiến độ đăng bằng trình duyệt của từng nền tảng chưa có bài: `da_bam` = bộ đăng ĐÃ bấm nút Đăng cuối (từ đó bài có thể đã lên
                # dù báo lỗi, nên không tự đăng lại), `thu` = số lần đã bắt đầu đăng, `dich` = nơi đăng đang dùng. Bền qua khởi động lại.
                "dang_do": {str(k)[:12]: {"dich": str((v or {}).get("dich") or "")[:40] or None, "da_bam": bool((v or {}).get("da_bam")),
                                          "thu": max(0, min(int((v or {}).get("thu") or 0), 9))}
                            for k, v in (data.get("dang_do") or {}).items()},
                # Nơi đăng ĐÃ ĐỊNH của video, theo nền tảng ({"youtube": <mã nơi đăng>}): ghi ngay lúc xếp hàng đăng (quy trình hoặc đăng tay) để
                # "Đăng lại" luôn về đúng kênh đó, không đoán theo thứ tự danh sách Nơi đăng (đã gặp: đăng lại lên nhầm kênh YouTube khác).
                "muc_tieu": {str(k)[:12]: str(v)[:40] for k, v in list((data.get("muc_tieu") or {}).items())[:4] if k and v},
                # Chế độ hiển thị YouTube đã chọn lúc xếp hàng, để đăng lại giữ đúng chế độ
                **({"yt_hien_thi": data["yt_hien_thi"]} if data.get("yt_hien_thi") in YT_HIEN_THI else {}),
            }
        _save_index(items)
    return True


def _public_flow(item: dict) -> dict | None:
    f = item.get("flow")
    if not isinstance(f, dict) or f.get("status") not in FLOW_STATUSES:
        return None                              # không có dấu = chưa qua quy trình
    return {"status": f["status"], "job_id": f.get("job_id"), "langs": f.get("langs") or [],
            "error": f.get("error"), "at": f.get("at"), "by": f.get("by"), "attempts": f.get("attempts") or 0,
            "title_vi": f.get("title_vi"), "cat": bool(f.get("cat"))}


TITLE_VI_MAX = 300


def set_flow(item_id: str, status: str | None, job_id: str | None = None, langs: list | None = None,
             error: str | None = None, only_job: str | None = None, by: str | None = None, attempts: int | None = None,
             title_vi: str | None = None, cat: bool = False) -> bool:
    """Đánh dấu một mục đang/đã qua quy trình lồng tiếng (status None = xoá dấu, coi như chưa xử lý).
    only_job: chỉ ghi khi dấu hiện tại thuộc đúng tác vụ đó, để tác vụ cũ kết thúc không đè lên tác vụ mới hơn.
    by: tên quy trình theo lịch đã chạy video này (None = chạy tay; giữ nguyên khi chỉ đổi trạng thái của cùng tác vụ).
    attempts: số lần quy trình theo lịch đã thử video này (None = giữ số cũ; xoá dấu thì về 0).
    title_vi: tên tiếng Việt của video (do bước dịch tên tạo ra) để danh sách hiện thay tên gốc; None = giữ tên cũ của cùng tác vụ.
    cat: tác vụ bị server khởi động lại cắt ngang (`co_so_tac_vu.bi_cat_khi_khoi_dong`): quy trình theo lịch coi là việc cần làm tiếp.
    Dấu nằm trong chỉ mục nên còn nguyên sau khi tác vụ hết hạn; bước chạy tự động sau này chọn mục chưa có dấu."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        cur_job = (item.get("flow") or {}).get("job_id")
        if only_job is not None and cur_job != only_job:
            return False
        cleared = False
        if not item.get("product") and (status is None or (job_id and cur_job != job_id)):
            cleared = item.pop("completed", None) is not None      # video gốc được làm lại: dấu Hoàn thành của lần trước không còn đúng
            item.pop("completed_at", None)
        if status is None:
            if "flow" not in item:
                if cleared:
                    _save_index(items)
                return True
            del item["flow"]
        else:
            if by is None and job_id and cur_job == job_id:
                by = (item.get("flow") or {}).get("by")
            if attempts is None:
                attempts = (item.get("flow") or {}).get("attempts") or 0
            if title_vi is None and job_id and cur_job == job_id:
                title_vi = (item.get("flow") or {}).get("title_vi")
            item["flow"] = {
                "status": status, "job_id": job_id, "langs": [str(l)[:12] for l in (langs or [])][:20],
                "error": (error or "")[:300] or None, "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
                "by": (by or "")[:80] or None, "attempts": int(attempts or 0),
            }
            title = " ".join(str(title_vi or "").split())[:TITLE_VI_MAX]
            if title:
                item["flow"]["title_vi"] = title
            if cat:                              # tạm dừng vì server khởi động lại giữa chừng: quy trình theo lịch tự làm tiếp (quy_trinh._eligible)
                item["flow"]["cat"] = True
        _save_index(items)
    return True


def set_workflow(item_id: str, workflow_id: str | None) -> bool:
    """Gán tay video vào MỘT quy trình theo lịch (`workflow_id`), hoặc gỡ gán (None). Video đã gán chỉ do đúng quy trình đó chọn,
    bất kể nguồn của nó (dùng cho video tải lẻ ở kênh không nằm trong nguồn nào) và các quy trình khác không lấy nó nữa.
    Chỉ ghi mã quy trình (không ghi tên) để đổi tên quy trình không làm lệch. Không tìm thấy mục thì trả False."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if workflow_id:
            if item.get("workflow_id") == workflow_id:
                return True
            item["workflow_id"] = str(workflow_id)[:64]
            item["workflow_at"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
        elif "workflow_id" in item:
            item.pop("workflow_id", None)
            item.pop("workflow_at", None)
        else:
            return True
        _save_index(items)
    return True


TRACK_REGIONS_MAX = 6


def set_track_regions(item_id: str, regions: list | None) -> bool:
    """Lưu các vùng che theo vật thể (đã theo dõi ở tab Chỉnh sửa) làm param RIÊNG của video: `regions` là danh sách dict của `EditRegion` có `track`, tối đa
    `TRACK_REGIONS_MAX`; None hoặc rỗng = xoá. Chỉnh sửa tự động của quy trình (cả chạy tay lẫn theo lịch) ghép chúng vào vùng che của quy trình khi video này được
    chạy (`quy_trinh.effective_options`), nên đổi chúng thì chữ ký công đoạn "Chỉnh sửa tự động" của video đổi theo. Không tìm thấy mục thì trả False."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if regions:
            item["track_regions"] = list(regions)[:TRACK_REGIONS_MAX]
        elif "track_regions" in item:
            item.pop("track_regions", None)
        else:
            return True
        _save_index(items)
    return True


def bo_gan_quy_trinh(workflow_id: str) -> int:
    """Gỡ gán của mọi video đang gán vào quy trình `workflow_id` (gọi khi xoá quy trình để video không bị bỏ rơi, không quy trình nào lấy).
    Một lần ghi cho cả lô; trả số video đã gỡ."""
    if not LIBRARY_ENABLED or not workflow_id:
        return 0
    with _index_lock:
        items = _load_index()
        hit = [i for i in items if i.get("workflow_id") == workflow_id]
        for i in hit:
            i.pop("workflow_id", None)
            i.pop("workflow_at", None)
        if hit:
            _save_index(items)
    return len(hit)


def set_flow_titles(rows: list) -> int:
    """Bù tên tiếng Việt cho các mục đã xử lý: rows = [(mã mục, mã tác vụ, tên)]. Chỉ ghi khi dấu của mục thuộc đúng tác vụ đó và
    chưa có tên; một lần ghi cho cả lô. Trả số mục đã cập nhật."""
    if not LIBRARY_ENABLED or not rows:
        return 0
    try:
        with _index_lock:
            items = _load_index()
            by_id = {i.get("id"): i for i in items}
            n = 0
            for item_id, job_id, title in rows:
                f = (by_id.get(item_id) or {}).get("flow")
                text = " ".join(str(title or "").split())[:TITLE_VI_MAX]
                if isinstance(f, dict) and text and f.get("job_id") == job_id and not f.get("title_vi"):
                    f["title_vi"] = text
                    n += 1
            if n:
                _save_index(items)
        return n
    except Exception:
        return 0                                          # chỉ là tên hiển thị, không được làm hỏng khởi động


def tag_profile(item_id: str, profile_id: str) -> None:
    """Gắn kênh đã lưu vào một mục Kho (chỉ khi chưa có)."""
    try:
        with _index_lock:
            items = _load_index()
            item = next((i for i in items if i.get("id") == item_id), None)
            if item and not item.get("profile_id"):
                item["profile_id"] = profile_id
                _save_index(items)
    except Exception:
        pass                                              # chỉ là gợi ý lọc, không làm hỏng crawl


PRODUCT_PLATFORM = "AutoReup"   # đổi từ "ClipNest" (13/10/2026); he_thong/services/di_chuyen_du_lieu.py chuyển dữ liệu cũ khi khởi động
PRODUCT_GROUP = "Thành phẩm"
COMPLETED_GROUP = "Hoàn thành"  # bỏ qua quy trình gửi Studio; ẩn ở tab Quy trình


def thanh_pham_cu(items: list, workflow: str, source_id: str | None) -> list:
    """Thành phẩm ĐÃ CÓ của cùng video gốc và cùng quy trình: chạy lại thì bản mới thay các bản này (không để một video có hai thành phẩm
    giống nhau, mỗi lần chạy một bản). Bỏ qua thành phẩm đã Hoàn thành, đã dọn (`archived`) hoặc đã loại bỏ: đó là việc người dùng đã chốt,
    không bị một lần chạy lại xoá mất."""
    if not source_id:
        return []
    ten = workflow[:80]
    return [i for i in items if isinstance(i.get("product"), dict) and i["product"].get("workflow") == ten and i["product"].get("source_id") == source_id
            and not (i.get("completed") or i.get("archived") or i.get("excluded")) and not kieu_phu(i)]   # thành phẩm phụ tự thay ở `quy_trinh._make_shorts` / `_make_fb_ngan`


# THÀNH PHẨM PHỤ (28/11/2026): cắt ra từ thành phẩm chính (`product.cha`), cùng video gốc và quy trình, đăng riêng một nơi; không thay / không bị thay thành phẩm chính.
# "shorts" = bản Shorts dọc 9:16 cho YouTube; "fb_ngan" = N phút đầu cho Facebook (video dài khi đó chỉ lên YouTube, bài Facebook được bình luận link YouTube).
KIEU_PHU = ("shorts", "fb_ngan")


def kieu_phu(item: dict | None) -> str | None:
    """Loại thành phẩm phụ của mục (`KIEU_PHU`), None nếu là thành phẩm chính hay không phải thành phẩm."""
    sp = (item or {}).get("product")
    k = sp.get("kind") if isinstance(sp, dict) else None
    return k if k in KIEU_PHU else None


def la_shorts(item: dict | None) -> bool:
    """Thành phẩm là bản Shorts cắt từ thành phẩm dài (`danh_dau_shorts`, 28/11/2026): đăng riêng lên YouTube."""
    return kieu_phu(item) == "shorts"


def la_fb_ngan(item: dict | None) -> bool:
    """Thành phẩm là bản rút gọn cho Facebook (N phút đầu của thành phẩm dài, 28/11/2026): chỉ đăng Facebook, sau khi video dài đã lên YouTube."""
    return kieu_phu(item) == "fb_ngan"


def danh_dau_phu(item_id: str, kieu: str, cha_id: str, **thong_tin) -> bool:
    """Đánh dấu thành phẩm `item_id` là thành phẩm phụ loại `kieu` của thành phẩm chính `cha_id` (kèm `thong_tin` như `tu_giay`, `den_giay`)."""
    if not LIBRARY_ENABLED or kieu not in KIEU_PHU:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or not isinstance(item.get("product"), dict):
            return False
        item["product"].update(kind=kieu, cha=str(cha_id)[:40], **{k: round(float(v), 1) for k, v in thong_tin.items()})
        _save_index(items)
        return True


def danh_dau_shorts(item_id: str, cha_id: str, tu_giay: float) -> bool:
    """Đánh dấu thành phẩm `item_id` là bản Shorts của thành phẩm dài `cha_id`, cắt từ giây `tu_giay`."""
    return danh_dau_phu(item_id, "shorts", cha_id, tu_giay=tu_giay)


def phu_chua_dang(source_id: str, kieu: str) -> list:
    """Thành phẩm phụ loại `kieu` CHƯA đăng (không có dấu `publish`, chưa Hoàn thành / dọn / loại bỏ) của video gốc `source_id`: cắt lại thì xoá các bản này."""
    return [i for i in _load_index() if kieu_phu(i) == kieu and i["product"].get("source_id") == source_id
            and not (i.get("publish") or i.get("completed") or i.get("archived") or i.get("excluded"))]


def shorts_chua_dang(source_id: str) -> list:
    return phu_chua_dang(source_id, "shorts")


def add_product(src: Path, title: str, workflow: str, source_id: str, duration: float | None = None, job_id: str | None = None,
                srt: Path | None = None, description: str = "", hashtags: list | None = None, thay_ban_cu: bool = True) -> dict:
    """Lưu video thành phẩm của một quy trình vào Kho (ClipNest / Thành phẩm: <tên quy trình>). Mục mang dấu `flow` đã xong
    và `product` nên không bao giờ bị quy trình nào lấy xử lý lại.
    `thay_ban_cu` (mặc định bật): chạy lại cùng video bằng cùng quy trình thì thành phẩm mới ĐÈ LÊN các bản cũ (`thanh_pham_cu`): bản mới được ghi
    xong rồi mới xoá bản cũ (file và dữ liệu đi kèm), nên lỗi giữa chừng không làm mất thành phẩm cũ. Dấu đăng (`publish`) của bản cũ được giữ lại
    ở bản mới để không tự đăng trùng lên nơi đã có bài. Nơi lưu NHIỀU phần cùng lúc (chia phần của Chỉnh sửa) phải tắt cờ này và tự thay bản cũ."""
    require_library()
    item_id = tao_ma_moi()
    rel = _rel_for(PRODUCT_PLATFORM, f"{PRODUCT_GROUP}: {workflow}", title or "video", "mp4", item_id)
    dest = LIBRARY_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dest)                                # cùng ổ đĩa thì không tốn thêm dung lượng
    except OSError:
        shutil.copyfile(src, dest)
    thumb = dest.with_suffix(".jpg")
    ffmpeg = shutil.which("ffmpeg")
    has_thumb = bool(ffmpeg) and subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", "0.5", "-i", str(dest), "-frames:v", "1", "-vf", "scale=480:-2", str(thumb)],
        capture_output=True).returncode == 0 and thumb.is_file()
    srt_rel = None
    if srt is not None:                                   # phụ đề đi cạnh thành phẩm để còn gửi sang Studio sau khi tác vụ hết hạn
        try:
            shutil.copyfile(srt, dest.with_suffix(".srt"))
            srt_rel = dest.with_suffix(".srt").relative_to(LIBRARY_DIR).as_posix()
        except OSError:
            srt_rel = None
    now = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
    width, height = probe_size(dest)
    item = {
        "id": item_id, "key": f"local:{item_id}", "url": "", "platform": PRODUCT_PLATFORM, "title": (title or "video")[:300],
        "channel": f"{PRODUCT_GROUP}: {workflow}"[:120], "channel_url": None, "description": (description or "")[:MO_TA_TOI_DA], "duration": duration,
        "width": width, "height": height,
        "ext": "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
        "thumb_rel": thumb.relative_to(LIBRARY_DIR).as_posix() if has_thumb else None, "srt_rel": srt_rel,
        "size": dest.stat().st_size, "added_at": now,
        "flow": {"status": "done", "job_id": job_id, "langs": [], "error": None, "at": now, "by": workflow[:80], "attempts": 1},
        "product": {"workflow": workflow[:80], "source_id": source_id},
    }
    if hashtags is not None:                              # AI gợi ý ở bước viết tên/mô tả của quy trình; chưa có thì để trống (bước đăng không gọi AI, đăng không hashtag)
        item["hashtags"] = [str(t)[:40] for t in hashtags][:12]
    with _index_lock:
        items = _load_index()
        cu = thanh_pham_cu(items, workflow, source_id) if thay_ban_cu else []
        da_dang = next((c["publish"] for c in sorted(cu, key=lambda c: c.get("added_at") or "", reverse=True) if isinstance(c.get("publish"), dict) and c["publish"]), None)
        if da_dang:                                       # bản cũ đã gửi/đăng: giữ dấu để bộ đăng không đăng trùng lên nơi đã có bài (muốn đăng thêm thì "Đăng lại" có chủ ý)
            item["publish"] = copy.deepcopy(da_dang)
        items.append(item)
        _save_index(items)
    for c in cu:                                          # sau khi khoá nhả (`delete_item` tự lấy khoá) và sau khi bản mới đã nằm trong chỉ mục
        delete_item(c["id"])
    return public_item(item)


# Thông số xử lý đặt riêng cho video gốc mà các PHẦN của nó thừa hưởng (ngôn ngữ nói, phụ đề in trên hình, giới tính giọng, thể loại dịch)
_THONG_SO_THUA_HUONG = ("src_lang", "hard_subs", "hard_sub_lang", "hard_sub_pos", "gender", "genre")


def add_part(parent: dict, item_id: str, so_phan: int, tong: int, final: Path, rel: str, tu: float, den: float, cach_cat: str | None = None) -> dict:
    """Ghi một PHẦN của video dài đã chia (`dung_video/chia_video_dai.py`) vào chỉ mục như MỘT VIDEO GỐC MỚI: cùng nền tảng, kênh, quy trình đã gán và thông số
    xử lý riêng với video gốc (nên mọi quy trình lấy video theo nguồn đều thấy phần), tên "<tên> (k/n)", `part_of` ghi video gốc, số phần, tổng số phần và đoạn [tu, den]
    (giây) của video gốc. Khoá `<khoá video gốc>#p<k>` để không trùng khoá của video gốc; `added_at` bằng video gốc nên các phần xếp ngay chỗ video gốc và theo thứ tự phần.
    Ảnh bìa là BẢN CHÉP ảnh bìa gốc của video gốc (12/12/2026; trước đó là khung hình giây 0,5 của phần nên đăng "nguyên ảnh bìa gốc" ra ảnh phong cảnh), chép riêng để
    còn ảnh khi video gốc bị xoá; video gốc không có ảnh thì mới lấy khung hình."""
    thumb = final.with_suffix(".jpg")
    ffmpeg = shutil.which("ffmpeg")
    co_anh = chep_anh_bia_goc(parent, thumb) or bool(ffmpeg) and subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", "0.5", "-i", str(final), "-frames:v", "1", "-vf", "scale=480:-2", str(thumb)],
        capture_output=True).returncode == 0 and thumb.is_file()
    rong, cao = probe_size(final)
    item = {
        "id": item_id, "key": f"{parent['key']}#p{int(so_phan)}", "url": parent.get("url") or "", "platform": parent.get("platform"), "title": f"{parent.get('title') or 'video'} ({so_phan}/{tong})"[:300],
        "channel": parent.get("channel"), "channel_url": parent.get("channel_url"), "description": parent.get("description") or "", "duration": round(den - tu, 3),
        "width": rong, "height": cao, "fps": parent.get("fps"), "ext": final.suffix.lstrip(".").lower() or "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
        "thumb_rel": thumb.relative_to(LIBRARY_DIR).as_posix() if co_anh else None, "size": final.stat().st_size, "added_at": parent.get("added_at"),
        "part_of": {"source_id": parent["id"], "so_phan": int(so_phan), "tong": int(tong), "tu": round(tu, 1), "den": round(den, 1), "cach_cat": cach_cat},   # cach_cat: cách chọn điểm cắt ĐẦU phần này (im_lang, gan_im_lang, khung_khoa, chia_deu; None ở phần 1)
    }
    for k in ("workflow_id", "profile_id", *_THONG_SO_THUA_HUONG):
        if parent.get(k) not in (None, ""):
            item[k] = parent[k]
    with _index_lock:
        items = _load_index()
        items.append(item)
        _save_index(items)
    return public_item(item)


def mark_split(parent_id: str, part_ids: list) -> bool:
    """Đánh dấu video gốc ĐÃ CHIA thành các phần `part_ids` (theo thứ tự): quy trình không còn lấy nó làm nguồn, giao diện hiện nhãn "Đã chia N phần"."""
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == parent_id), None)
        if not item:
            return False
        item["split_into"] = list(part_ids)
        _save_index(items)
    return True


def toggle_completed(item_id: str, complete: bool = True) -> bool:
    """Đánh dấu (complete=True) hoặc bỏ đánh dấu (complete=False) trạng thái "Hoàn thành" cho một thành phẩm, hoặc cho một video gốc
    đã xử lý xong (flow done; không thì không có gì để "hoàn thành"). Với thành phẩm: bỏ qua bước gửi sang Studio và ẩn ở tab Quy trình.
    Mục khác chưa xử lý xong thì False; bỏ đánh dấu một mục đang có dấu thì luôn được."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        is_product = item.get("product") or item.get("platform") == PRODUCT_PLATFORM
        finished_source = (item.get("flow") or {}).get("status") == "done"
        if not (is_product or finished_source or (not complete and item.get("completed"))):
            return False
        if complete:
            item["completed"] = True
            item["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
        else:
            item.pop("completed", None)
            item.pop("completed_at", None)
        _save_index(items)
    return True


def doi_ten_quy_trinh(ten_cu: str, ten_moi: str) -> int:
    """Quy trình đổi tên thì đổi luôn tên ghi trên video đã xử lý (`flow.by`) và thành phẩm (`product.workflow`), nếu không video cũ mất liên kết với quy trình
    (không kiểm được đủ bước, không tìm được tuỳ chọn). Trả số mục đã đổi."""
    if not LIBRARY_ENABLED or not ten_cu or not ten_moi or ten_cu == ten_moi:
        return 0
    n = 0
    with _index_lock:
        items = _load_index()
        for item in items:
            doi = False
            if isinstance(item.get("flow"), dict) and item["flow"].get("by") == ten_cu:
                item["flow"]["by"], doi = ten_moi[:80], True
            if isinstance(item.get("product"), dict) and item["product"].get("workflow") == ten_cu:
                item["product"]["workflow"], doi = ten_moi[:80], True
            n += doi
        if n:
            _save_index(items)
    return n


def set_studio_duyet(item_id: str, bat: bool, ghi_chu: str = "") -> bool:
    """Ghi dấu (bat=True) hoặc bỏ dấu "duyệt thủ công vào hàng chờ Studio" cho một thành phẩm (tang/services/san_sang.py). Chỉ thành phẩm."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or not item.get("product"):
            return False
        if bat:
            item["studio_duyet"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()), "ghi_chu": (ghi_chu or "").strip()[:200]}
        else:
            item.pop("studio_duyet", None)
        _save_index(items)
    return True


# Ngôn ngữ nói mặc định theo nền tảng (người dùng chọn 17/10/2026); mỗi video đặt riêng được (item["src_lang"]).
# Nền tảng không có trong bảng (TikTok...) thì chưa biết: quy trình tự nhận diện.
PLATFORM_SRC_LANG = {"Douyin": "zh", "Bilibili": "zh", "YouTube": "vi", "Facebook": "vi"}


def src_lang_of(item: dict) -> tuple:
    """Ngôn ngữ nói của video gốc: (mã, nguồn). nguồn "set" = đặt riêng cho video này, "platform" = mặc định theo nền tảng,
    (None, None) = chưa biết. Quy trình dùng thẳng giá trị này, không phân tích lại."""
    own = (item.get("src_lang") or "").strip()
    if own:
        return own, "set"
    plat = PLATFORM_SRC_LANG.get(item.get("platform") or "")
    return (plat, "platform") if plat else (None, None)


def set_src_lang(item_id: str, lang: str | None) -> bool:
    """Đặt (hoặc xoá, lang rỗng/None = quay về mặc định theo nền tảng) ngôn ngữ nói của một mục Kho."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        if lang:
            item["src_lang"] = lang
        else:
            item.pop("src_lang", None)
        _save_index(items)
        return True


TIEU_DE_TOI_DA = 100      # khớp dich.META_TITLE_MAX (YouTube nhận tối đa 100 ký tự)

# Việc làm thêm khi Kho vừa có video gốc mới (lưu xong, hoặc vừa chia thành các phần). Kho không import tầng quy trình nên tầng trên tự đăng ký (ten_phim.py)
_nghe_muc_moi: list = []


def dang_ky_muc_moi(ham) -> None:
    """`ham(item_id)` được gọi sau mỗi lần lưu xong / chia xong một video gốc; phải trả về ngay (việc lâu thì tự chạy nền)."""
    if ham not in _nghe_muc_moi:
        _nghe_muc_moi.append(ham)


def bao_muc_moi(item_id: str) -> None:
    """Báo cho các bên đã đăng ký. Lỗi của họ không bao giờ làm hỏng việc lưu."""
    for ham in _nghe_muc_moi:
        try:
            ham(item_id)
        except Exception:                  # noqa: BLE001
            logging.getLogger("autoreup.kho").exception("Việc sau khi lưu video %s lỗi", item_id)


def dat_ten_phim(item_id: str, ten: str) -> bool:
    """Ghi tên phim ("<Tên Phim> | <tình tiết>") cho video gốc KHÔNG thuộc series nào (video có nhiều phần thì tên nằm ở `chuoi_phan`, dùng chung với danh sách phát). Quy trình lấy
    đúng tên này làm tên thành phẩm. Rỗng = bỏ tên. False nếu không có mục hoặc là thành phẩm."""
    ten = " ".join(re.sub(r"[\x00-\x1f\x7f<>]", " ", str(ten or "")).split())[:TIEU_DE_TOI_DA]
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or item.get("product"):
            return False
        if ten:
            item["ten_phim"] = ten
        else:
            item.pop("ten_phim", None)
        _save_index(items)
    return True


def doi_tieu_de(item_id: str, tieu_de: str) -> dict:
    """Đổi tiêu đề (tên sẽ đăng) của một THÀNH PHẨM chưa gửi đi đăng (08/12/2026, người dùng: "sửa lại tên" các thành phẩm mang tên dịch sát chữ
    "Phần 1 (2/2) - 【Mùa 1-4】..."). Ghi cả `flow.title_vi` của thành phẩm, và của video gốc khi nó đang mang đúng tên cũ (trang Quy trình / Kết quả hiện tên đó).
    Không đổi tên file, không đổi ảnh bìa. 404 không có mục; 400 không phải thành phẩm (tên video gốc là tên trên nền tảng nguồn) hoặc tên rỗng;
    409 thành phẩm đã Hoàn thành / đã gửi đi đăng (đổi ở Kho không đổi được bài đã lên). Trả {cu, moi, source_id, phu}."""
    require_library()
    moi = " ".join(re.sub(r"[\x00-\x1f\x7f<>]", " ", str(tieu_de or "")).split())
    if not moi:
        raise HTTPException(400, "Tên không được để trống.")
    if len(moi) > TIEU_DE_TOI_DA:
        raise HTTPException(400, f"Tên dài {len(moi)} ký tự, tối đa {TIEU_DE_TOI_DA}.")
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            raise HTTPException(404, "Không tìm thấy mục trong kho")
        sp = item.get("product") if isinstance(item.get("product"), dict) else None
        if not sp:
            raise HTTPException(400, "Chỉ đổi tên được thành phẩm; tên video gốc là tên trên nền tảng nguồn.")
        if item.get("completed") or item.get("archived"):
            raise HTTPException(409, "Thành phẩm đã Hoàn thành: đổi tên ở Kho không đổi được bài đã đăng.")
        if item.get("publish"):
            raise HTTPException(409, "Thành phẩm đã được gửi đi đăng: đổi tên ở Kho không đổi được bài đã lên (sửa tiêu đề trên nền tảng).")
        cu = item.get("title") or ""
        item["title"] = moi
        if isinstance(item.get("flow"), dict) and item["flow"].get("title_vi"):
            item["flow"]["title_vi"] = moi[:TITLE_VI_MAX]
        nguon = next((i for i in items if i.get("id") == sp.get("source_id")), None) if sp.get("source_id") else None
        f = (nguon or {}).get("flow")
        if isinstance(f, dict) and f.get("title_vi") and f["title_vi"] == cu:
            f["title_vi"] = moi[:TITLE_VI_MAX]
        _save_index(items)
    return {"cu": cu, "moi": moi, "source_id": sp.get("source_id"), "phu": kieu_phu(item)}


# Thông số mô tả chính video gốc (4 cái đầu) và param xử lý riêng của video (`gender`, `genre`: ghi đè form, xem quy_trinh.effective_options)
VIDEO_PARAMS = ("src_lang", "hard_subs", "hard_sub_lang", "hard_sub_pos", "gender", "genre")


def set_video_params(item_id: str, patch: dict) -> bool:
    """Đặt các thông số mô tả video gốc (VIDEO_PARAMS); giá trị rỗng/None/False = xoá, quay về mặc định. Quy trình dùng luôn
    các thông số này nên không phải hỏi hay phân tích lại ở tab Quy trình."""
    if not LIBRARY_ENABLED:
        return False
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        for k, v in patch.items():
            if k not in VIDEO_PARAMS:
                continue
            if v in (None, "", False):
                item.pop(k, None)
            else:
                item[k] = v
        if not item.get("hard_subs"):                    # không có phụ đề in trên hình thì bỏ luôn ngôn ngữ/vị trí của nó
            item.pop("hard_sub_lang", None)
            item.pop("hard_sub_pos", None)
        _save_index(items)
        return True


def mat_file(item: dict) -> bool:
    """File hình (và file tiếng nếu lưu riêng) của mục không còn trên đĩa. Chỉ 1-2 lần đọc ổ đĩa: nơi chỉ cần biết điều này
    (số liệu ba tầng) dùng hàm này thay cho cả `public_item` (~5 lần đọc mỗi mục)."""
    ap = _audio_path(item)
    return not _file_path(item).is_file() or (ap is not None and not ap.is_file())


def public_item(item: dict) -> dict:
    """Mục gửi về trình duyệt: không lộ đường dẫn trên đĩa."""
    src_lang, src_lang_by = src_lang_of(item)
    return {
        "id": item["id"], "key": item["key"], "url": item["url"], "title": item.get("title"),
        "platform": item.get("platform"), "channel": item.get("channel"), "channel_url": item.get("channel_url"),
        "duration": item.get("duration"), "width": item.get("width"), "height": item.get("height"), "fps": item.get("fps"), "ext": item.get("ext"),
        "size": item.get("size") or 0, "added_at": item.get("added_at"), "has_thumb": bool(item.get("thumb_rel")),
        "has_thumb_vi": bool(_thumb_vi_path(item)),
        "edited": _public_edit(item),
        "folder": Path(item["rel"]).parent.as_posix() if item.get("rel") else "",
        "split": bool(item.get("audio_rel")), "audio_ext": item.get("audio_ext"),
        "missing": mat_file(item),
        "archived": bool(item.get("archived")),          # đã dọn file gốc để lấy lại dung lượng, còn hồ sơ (cũng là missing)
        "src_lang": src_lang, "src_lang_by": src_lang_by,      # ngôn ngữ nói của video (đặt riêng hoặc theo nền tảng)
        "hard_subs": bool(item.get("hard_subs")), "hard_sub_lang": item.get("hard_sub_lang"),   # phụ đề in trên hình của video gốc
        "hard_sub_pos": item.get("hard_sub_pos") or "auto",
        "gender": item.get("gender") or None, "genre": item.get("genre") or None,   # param xử lý riêng (None = theo form)
        "flow": _public_flow(item),
        "marks": _public_marks(item),                    # các dấu làm bằng tay ở Các bước xử lý (đã gửi Studio, đã chỉnh sửa...)
        "publish": _public_publish(item),
        "has_srt": bool(_srt_path(item)),
        "profile_id": item.get("profile_id"),
        "workflow_id": item.get("workflow_id") or None,   # đã gán tay vào một quy trình theo lịch (chỉ quy trình đó lấy video này)
        "track_regions": len(item.get("track_regions") or []),   # số vùng che theo vật thể đã lưu cho video (nội dung lấy bằng GET /api/library/{id}/track-regions)
        "product": (item.get("product") or {}).get("workflow") or None,   # thành phẩm của một quy trình theo lịch (tên quy trình)
        "shorts": la_shorts(item),                                         # bản Shorts cắt từ thành phẩm dài (đăng riêng lên YouTube)
        "phu": kieu_phu(item),                                             # loại thành phẩm phụ: shorts | fb_ngan | None
        "source_id": (item.get("product") or {}).get("source_id") or None,   # mã video gốc của thành phẩm (để xem so sánh)
        "part_of": item.get("part_of") or None,     # là một PHẦN của video dài đã chia: {source_id, so_phan, tong, tu, den}
        # một phần của video Bilibili NHIỀU PHẦN (分P) trên chính nền tảng: {bvid, p, tong}; tong = 1 là đã hỏi mà không phải nhiều phần
        "nhieu_phan": item.get("nhieu_phan") if (item.get("nhieu_phan") or {}).get("tong", 0) > 1 else None,
        "split_into": list(item.get("split_into") or []),   # video gốc đã chia thành các phần này (mã theo thứ tự phần); không còn là nguồn xử lý
        "completed": bool(item.get("completed")),   # đã đánh dấu hoàn thành: bỏ qua gửi Studio, ẩn ở Quy trình
        "completed_at": item.get("completed_at") or None,
        "excluded": bool(item.get("excluded")),     # người dùng đã LOẠI BỎ: không xử lý, lịch/quét kênh không lưu lại (cũng là archived + missing)
        "excluded_at": (item.get("excluded") or {}).get("at") if isinstance(item.get("excluded"), dict) else None,
        # máy tự loại bỏ (phần Bilibili TRÙNG nội dung với phần đã có, xem luu_vao_kho._ban_da_co_trung): lý do và mã mục đã có
        "excluded_ly_do": (item.get("excluded") or {}).get("ly_do") if isinstance(item.get("excluded"), dict) else None,
        "trung_voi": (item.get("trung_noi_dung") or {}).get("id") or None,
    }


def summary() -> dict:
    """Số video (không tính mục mất file) và tổng dung lượng, cho thanh bên: nhẹ hơn nhiều so với cả danh sách."""
    items = list_items()
    present = 0
    for i in items:
        ap = _audio_path(i)
        if _file_path(i).is_file() and (ap is None or ap.is_file()):
            present += 1
    return {"count": present, "bytes": sum(i.get("size") or 0 for i in items)}


def item_detail(item_id: str) -> dict | None:
    """Một mục kèm mô tả (không đưa mô tả vào danh sách để /api/library gọn)."""
    item = get_item(item_id)
    if not item:
        return None
    from backend.kho_video.services import chuoi_phan        # nhập muộn: chuoi_phan nhập ngược lại Kho
    ten_phim = chuoi_phan.ten_cua_cac_muc([item_id]).get(item_id) or item.get("ten_phim") or None
    return {**public_item(item), "description": item.get("description") or "", "ten_phim": ten_phim}


def source_path(item_id: str, track: str = "video") -> tuple:
    """(đường dẫn file, đuôi) của một mục trong kho dùng làm nguồn xử lý. Chỉ tra theo mã mục trong chỉ mục;
    đường dẫn luôn qua _inside, không nhận đường dẫn từ trình duyệt."""
    require_library()
    item = get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho, hãy chọn lại.")
    if track == "audio":
        path = _audio_path(item)
        ext = item.get("audio_ext") or "m4a"
        if path is None:
            raise HTTPException(400, "Mục này không có file tiếng riêng.")
    else:
        path, ext = _file_path(item), item.get("ext") or "mp4"
    if not path.is_file():
        raise HTTPException(404, "File không còn trong thư mục kho, hãy xoá mục này và lưu lại.")
    return str(path), ext


def list_items() -> list:
    """Các mục, mới nhất trước. Dict dùng chung với bản chụp chỉ mục nên người gọi không được sửa."""
    with _index_lock:
        items, _, _ = _snapshot()
    return sorted(items, key=lambda i: i.get("added_at") or "", reverse=True)


def get_item(item_id: str) -> dict | None:
    """Một mục theo mã (dict dùng chung, chỉ đọc); muốn sửa thì đi qua hàm ghi của kho như set_flow."""
    with _index_lock:
        return _snapshot()[1].get(item_id)


def find_by_key(key: str) -> dict | None:
    """Mục đã có trong Kho theo khoá video: còn file, hoặc đã được dọn file gốc (`archived`, vẫn giữ hồ sơ để các lần quét
    kênh sau không tải lại và xử lý trùng video đã đăng)."""
    with _index_lock:
        return next((i for i in _snapshot()[2].get(key, ()) if i.get("archived") or _file_path(i).is_file()), None)


def check_urls(urls: list) -> dict:
    """{url: id} cho các link đã có file trong kho."""
    out = {}
    with _index_lock:
        by_key = _snapshot()[2]
        for url in urls[:CHECK_MAX_URLS]:
            if not isinstance(url, str):
                continue
            # nhiều mục cùng khoá thì lấy mục sau cùng còn file, như trước đây
            found = next((i for i in reversed(by_key.get(video_key(url), ())) if i.get("archived") or _file_path(i).is_file()), None)
            if found:
                out[url] = found["id"]
    return out


def delete_item(item_id: str) -> bool:
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return False
        for p in (_file_path(item), _audio_path(item), _thumb_path(item), _thumb_vi_path(item), _srt_path(item), _cues_path(item), _cues_path(item, "cues_tho_rel"), _tr_path(item), _scan_path(item)):
            rac_kho.xoa_tep(LIBRARY_DIR, p)               # file đang mở thì ghi sổ xoá lại, không nuốt lỗi (`rac_kho`)
        rac_kho.xoa_cay(LIBRARY_DIR, _voice_dir(item))
        _prune_empty_dirs(_file_path(item).parent)
        _save_index([i for i in items if i.get("id") != item_id])
    thung_rac.do()
    return True


def _tree_size(path: Path) -> int:
    """Tổng dung lượng file trong cây thư mục. Dùng `os.scandir` chứ không `rglob` + `stat` từng file (16/12/2026): trên Windows `DirEntry` có sẵn
    dung lượng từ lần liệt kê thư mục nên không tốn thêm lời gọi hệ thống; thư mục bản tiếng có hàng trăm file làm "dọn Hoàn thành" chậm cả giây.
    Không đi theo liên kết tượng trưng (như `rglob`); thư mục không đọc được thì bỏ qua phần đó."""
    total, ngan_xep = 0, [path]
    while ngan_xep:
        try:
            with os.scandir(ngan_xep.pop()) as cac_muc:
                for e in cac_muc:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            ngan_xep.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


def archive_item(item_id: str, reason: str = "") -> int | None:
    """Dọn file video (và file tiếng riêng, bản tiếng đã đọc) của một mục để lấy lại dung lượng nhưng GIỮ hồ sơ trong chỉ mục
    (khoá video, tiêu đề, kênh, ảnh bìa, dấu quy trình/đăng) đánh dấu `archived`. Nhờ vậy `find_by_key` vẫn thấy video, các
    lần quét kênh sau không tải lại và xử lý trùng. Trả số byte đã giải phóng; None nếu không có mục hoặc đã dọn rồi."""
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item or item.get("archived"):
            return None
        freed = _unlink_all([_file_path(item), _audio_path(item)], _voice_dir(item))
        item.pop("voice_rel", None)
        item["size"] = 0                                  # không còn tính vào dung lượng Kho
        item["archived"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()), "freed": freed, "reason": reason[:80]}
        _prune_empty_dirs(_file_path(item).parent)
        _save_index(items)
    thung_rac.do()
    return freed


# Thời lượng file ghép được lệch so với file hình tối đa bao nhiêu (giây, hoặc tỉ lệ khi video dài) mới được dùng thay cặp hình / tiếng
GHEP_LECH_GIAY = 2.0
GHEP_LECH_TI_LE = 0.005


def dung_ban_ghep(item_id: str, ghep: Path, rel_cu: str | None, audio_rel_cu: str | None) -> Path | None:
    """Video gốc lưu TÁCH hình / tiếng (Bilibili...) vừa được ghép thành MỘT file `ghep` (chép luồng, không mã hoá lại, nằm CÙNG thư mục với file hình):
    mục chuyển sang dùng chính file đó (`rel` mới, bỏ `audio_rel` / `audio_ext`) và cặp (hình) / (tiếng) cũ bị xoá. Thành phẩm giữ video gốc sau đó nối
    cứng vào file này nên Kho chỉ giữ MỘT bản (16/12/2026, người dùng hỏi vì sao quy trình không chỉnh sửa mà Kho tốn gấp đôi dung lượng: trước đó file
    ghép là bản thứ hai bên cạnh cặp hình / tiếng, video 7 giờ tốn thêm ~6 GB tới khi được dọn).
    `rel_cu` / `audio_rel_cu`: đường dẫn lúc bắt đầu ghép; mục đã đổi file từ đó (tải lại, đã dọn...) thì không đụng. Trả đường dẫn mới, hoặc None khi
    không dùng được (file ghép sai thời lượng, không có ffprobe, không đổi tên được): khi đó `ghep` để nguyên, nơi gọi dùng nó như trước."""
    if not LIBRARY_ENABLED or not rel_cu or not audio_rel_cu:
        return None
    ghep, cu = Path(ghep), LIBRARY_DIR / rel_cu
    try:
        if not (_inside(ghep) and _inside(cu) and ghep.is_file() and ghep.parent.resolve() == cu.parent.resolve()):
            return None
    except OSError:
        return None
    d_ghep, d_cu = probe_duration(ghep), probe_duration(cu)       # ngoài khoá: ffprobe đọc file lớn
    if not d_ghep or not d_cu or abs(d_ghep - d_cu) > max(GHEP_LECH_GIAY, d_cu * GHEP_LECH_TI_LE):
        return None
    with _index_lock:
        items = _load_index()
        item = next((i for i in items if i.get("id") == item_id), None)
        if (not item or item.get("archived") or item.get("excluded") or item.get("product")
                or item.get("rel") != rel_cu or item.get("audio_rel") != audio_rel_cu):
            return None
        hinh, tieng = _file_path(item), _audio_path(item)
        thu_muc = Path(rel_cu).parent.as_posix()
        ten = re.sub(r"\s+", " ", re.sub(r"\s*\(hình\)", "", Path(rel_cu).stem)).strip(" .-_") or "video"
        rel = f"{thu_muc}/{ten}.mp4"
        if (LIBRARY_DIR / rel).exists():
            rel = f"{thu_muc}/{ten} [{item_id[:6]}].mp4"
        moi = LIBRARY_DIR / rel
        if moi.exists() or not _inside(moi):
            return None
        try:
            os.replace(ghep, moi)
        except OSError:
            return None
        cu_item = {k: item.get(k) for k in ("rel", "ext", "audio_rel", "audio_ext", "size")}
        item.update({"rel": rel, "ext": "mp4", "audio_rel": None, "audio_ext": None})
        try:
            item["size"] = moi.stat().st_size
        except OSError:
            pass
        try:
            _save_index(items)
        except Exception:
            item.update(cu_item)                                  # chỉ mục chưa ghi được: trả file ghép về chỗ cũ, cặp hình / tiếng còn nguyên
            try:
                os.replace(moi, ghep)
            except OSError:
                pass
            return None
        _unlink_all([hinh, tieng], None)
    thung_rac.do()
    return moi


def bo_tep_tam(p: Path | None) -> None:
    """Xoá một file tạm nằm trong Kho (file ghép không dùng làm video gốc được, sau khi thành phẩm đã nối cứng vào nó). File đang mở thì vào sổ xoá lại."""
    if p is None or not _inside(Path(p)) or not Path(p).is_file():
        return
    rac_kho.xoa_tep(LIBRARY_DIR, Path(p))
    thung_rac.do()


# Dữ liệu suy ra từ video gốc mà "dọn Hoàn thành" bỏ khỏi chỉ mục (file của chúng bị xoá cùng lúc)
_DERIVED_KEYS = ("cues_rel", "cues_tho_rel", "tr_rel", "scan_rel", "srt_rel", "thumb_vi_rel", "voice_rel", "stages", "edit", "gender_detect", "speaker_detect")


def _item_files(item: dict, keep_thumb: bool) -> tuple:
    """(các file riêng lẻ, thư mục bản tiếng/bản dựng) của một mục. `keep_thumb`: giữ ảnh bìa gốc."""
    paths = [_file_path(item), _audio_path(item), _srt_path(item), _cues_path(item), _cues_path(item, "cues_tho_rel"), _tr_path(item), _scan_path(item), _thumb_vi_path(item)]
    if not keep_thumb:
        paths.append(_thumb_path(item))
    return paths, _voice_dir(item)


def _unlink_all(paths: list, voice_dir) -> int:
    """Xoá các file (bỏ qua None/không có) và thư mục bản tiếng; trả số byte THẬT đã giải phóng. File đang mở thì vào sổ xoá lại của `rac_kho`
    (trước 14/12/2026 lỗi bị nuốt trong khi hồ sơ vẫn bị gỡ: file nằm lại mãi, ~30 GB trên máy người dùng)."""
    return sum(rac_kho.xoa_tep(LIBRARY_DIR, p) for p in paths if p is not None and p.is_file()) + rac_kho.xoa_cay(LIBRARY_DIR, voice_dir)


def _la_cum_hoan_thanh(source: dict, products: list) -> bool:
    """Điều kiện "dọn Hoàn thành" của một cụm: video gốc đã xử lý xong (flow done), MỌI thành phẩm đều đã Hoàn thành, và có dấu Hoàn thành ở chính
    video gốc hoặc ít nhất một thành phẩm. Dùng chung cho `completed_unit` và `completed_units`."""
    if source.get("product") or source.get("platform") == PRODUCT_PLATFORM:
        return False
    if (source.get("flow") or {}).get("status") != "done":
        return False
    if any(not p.get("completed") for p in products):
        return False
    return bool(products) or bool(source.get("completed"))


def completed_unit(items: list, source_id: str):
    """(video gốc, các thành phẩm của nó) nếu đủ điều kiện "dọn Hoàn thành" (`_la_cum_hoan_thanh`), không thì None. Duyệt cả Kho mỗi lần gọi: xét
    nhiều video thì dùng `completed_units` (một lượt cho cả Kho)."""
    source = next((i for i in items if i.get("id") == source_id), None)
    if not source:
        return None
    products = [p for p in items if (p.get("product") or {}).get("source_id") == source_id]
    return (source, products) if _la_cum_hoan_thanh(source, products) else None


def completed_units(items: list) -> dict:
    """{mã video gốc: (video gốc, các thành phẩm)} của MỌI cụm đủ điều kiện "dọn Hoàn thành", trong MỘT lượt qua Kho: kết quả từng mã giống hệt
    `completed_unit` (16/12/2026: trước đó mọi chỗ liệt kê cụm gọi `completed_unit` cho từng video gốc, tức duyệt cả Kho n lần)."""
    tp_theo_goc: dict = {}
    for p in items:
        sid = (p.get("product") or {}).get("source_id")
        if sid:
            tp_theo_goc.setdefault(sid, []).append(p)
    ra, da_gap = {}, set()
    for source in items:
        ma = source.get("id")
        if ma in da_gap:                                   # trùng mã: `completed_unit` chỉ xét mục ĐẦU TIÊN
            continue
        da_gap.add(ma)
        products = tp_theo_goc.get(ma, [])
        if _la_cum_hoan_thanh(source, products):
            ra[ma] = (source, products)
    return ra


def clean_completed(source_ids: list) -> dict:
    """Dọn các video đã Hoàn thành: XOÁ thành phẩm (file và hồ sơ) cùng mọi dữ liệu của video gốc (video, tiếng, lời gốc, bản dịch,
    phụ đề, kết quả quét chữ, bản tiếng đã đọc, bản dựng), GIỮ hồ sơ video gốc (link, khoá, tiêu đề, kênh, ảnh bìa gốc, dấu quy trình)
    đánh dấu `archived` + `completed`. Nhờ `find_by_key` thấy `archived`, quét kênh và lưu link sau này bỏ qua video, không tải
    và xử lý lại. Máy chủ tự kiểm lại điều kiện từng mã (`completed_unit`), không tin danh sách của trình duyệt.
    Trả {cleaned, products, freed, skipped}."""
    if not LIBRARY_ENABLED:
        return {"cleaned": 0, "products": 0, "freed": 0, "skipped": list(source_ids)}
    cleaned, n_products, freed, skipped = 0, 0, 0, []
    with _index_lock:
        items = _load_index()
        for sid in dict.fromkeys(source_ids):
            unit = completed_unit(items, sid)
            if unit is None:
                skipped.append(sid)
                continue
            source, products = unit
            if source.get("archived") and not products:
                skipped.append(sid)                          # đã dọn rồi, không còn gì để dọn
                continue
            got = 0
            for p in products:
                paths, vdir = _item_files(p, keep_thumb=False)
                got += _unlink_all(paths, vdir)
                _prune_empty_dirs(_file_path(p).parent)
                n_products += 1
            gone = {id(p) for p in products}
            items[:] = [i for i in items if id(i) not in gone]
            paths, vdir = _item_files(source, keep_thumb=True)
            got += _unlink_all(paths, vdir)
            for key in _DERIVED_KEYS:
                source.pop(key, None)
            now = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
            source["size"] = 0
            source["completed"] = True
            source.setdefault("completed_at", now)
            source["archived"] = {"at": now, "freed": got + int((source.get("archived") or {}).get("freed") or 0), "reason": "Hoàn thành"}
            freed += got
            cleaned += 1
        if cleaned:
            _save_index(items)
    thung_rac.do()                                        # hết đợt thì đổ thùng rác, NGOÀI khoá chỉ mục
    return {"cleaned": cleaned, "products": n_products, "freed": freed, "skipped": skipped}


def exclude_items(item_ids: list) -> dict:
    """LOẠI BỎ các video gốc người dùng không muốn xử lý: XOÁ file video/tiếng và mọi dữ liệu suy ra (lời gốc, bản dịch, bản tiếng, phụ đề...),
    GIỮ hồ sơ (link, khoá, tiêu đề, kênh, ảnh bìa gốc) đánh dấu `excluded` + `archived`. Nhờ `find_by_key` thấy `archived`, quét kênh / quy trình
    theo lịch / lưu link sau này bỏ qua video, không tải lại và không xử lý. Máy chủ tự kiểm từng mã, không tin trình duyệt: chỉ video GỐC,
    không đang xử lý, chưa có thành phẩm (đã có thì dùng "Hoàn thành"). Trả {excluded, freed, skipped: [{id, reason}]}."""
    if not LIBRARY_ENABLED:
        return {"excluded": 0, "freed": 0, "skipped": [{"id": i, "reason": "Kho đang tắt."} for i in item_ids]}
    n, freed, skipped = 0, 0, []
    with _index_lock:
        items = _load_index()
        for iid in dict.fromkeys(item_ids):
            item = next((i for i in items if i.get("id") == iid), None)
            ly_do = None
            if item is None:
                ly_do = "Không thấy video trong Kho."
            elif item.get("product") or item.get("platform") == PRODUCT_PLATFORM:
                ly_do = "Thành phẩm không loại bỏ được."
            elif item.get("excluded"):
                ly_do = "Đã loại bỏ rồi."
            elif (item.get("flow") or {}).get("status") == "running":
                ly_do = "Video đang được xử lý."
            elif any((p.get("product") or {}).get("source_id") == iid for p in items):
                ly_do = "Video đã có thành phẩm: hãy chuyển sang Hoàn thành rồi dọn dẹp."
            if ly_do:
                skipped.append({"id": iid, "reason": ly_do})
                continue
            paths, vdir = _item_files(item, keep_thumb=True)
            got = _unlink_all(paths, vdir)
            for key in _DERIVED_KEYS:
                item.pop(key, None)
            for key in ("flow", "marks", "publish", "completed", "completed_at"):
                item.pop(key, None)                             # chưa/đang không còn xử lý: không để dấu cũ gây hiểu nhầm
            now = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
            item["size"] = 0
            item["excluded"] = {"at": now}
            item["archived"] = {"at": now, "freed": got + int((item.get("archived") or {}).get("freed") or 0), "reason": "Loại bỏ"}
            _prune_empty_dirs(_file_path(item).parent)
            freed += got
            n += 1
        if n:
            _save_index(items)
    thung_rac.do()
    return {"excluded": n, "freed": freed, "skipped": skipped}


def restore_excluded(item_ids: list) -> dict:
    """KHÔI PHỤC video đã loại bỏ: xoá hồ sơ giữ chỗ để lịch / quét kênh / lưu link có thể lưu lại video này (lần quét hoặc lần lưu kế tiếp).
    File video đã xoá lúc loại bỏ nên không có gì để phục hồi tại chỗ. Chỉ nhận mục đang `excluded`. Trả {restored, skipped: [{id, reason}]}."""
    n, skipped = 0, []
    for iid in dict.fromkeys(item_ids):
        item = get_item(iid)
        if item is None:
            skipped.append({"id": iid, "reason": "Không thấy video trong Kho."})
        elif not item.get("excluded"):
            skipped.append({"id": iid, "reason": "Video này không nằm trong mục Loại bỏ."})
        elif delete_item(iid):
            n += 1
    return {"restored": n, "skipped": skipped}


def _prune_empty_dirs(folder: Path) -> None:
    """Xoá thư mục kênh/nền tảng khi đã hết file (không bao giờ xoá chính thư mục kho)."""
    lib_root = LIBRARY_DIR.resolve()
    try:
        folder = folder.resolve()
        while folder != lib_root and lib_root in folder.parents:
            folder.rmdir()
            folder = folder.parent
    except OSError:
        pass


def usage() -> dict:
    items = list_items()
    return {"count": len(items), "bytes": sum(i.get("size") or 0 for i in items)}


def _so_lieu_tai(j: dict) -> dict:
    """Số liệu để giao diện hiện: byte đã tải/tổng của luồng đang tải, tốc độ (B/s, 0 khi đứng yên), ghi chú và nhật ký gần nhất."""
    dang_nhan = time.time() - (j.get("toc_do_luc") or 0) < 4
    return {
        "downloaded": j.get("da_tai"), "total_bytes": j.get("tong_byte"), "stream": j.get("stream"),
        "speed": round(j.get("toc_do") or 0) if dang_nhan else 0,
        "note": j.get("note"), "log": (j.get("log") or [])[-12:],
    }


def job_state(job_id: str) -> dict | None:
    j = _jobs.get(job_id)
    if not j:
        return None
    return {**{k: j[k] for k in ("status", "percent", "url", "platform", "title", "item", "error")}, **_so_lieu_tai(j)}


def cancel_job(job_id: str) -> bool:
    j = _jobs.get(job_id)
    if not j:
        return False
    j["cancel"] = True
    return True


def active_jobs() -> list:
    return [
        {"id": jid, **{k: j[k] for k in ("status", "percent", "url", "platform", "title")}, **_so_lieu_tai(j)}
        for jid, j in _jobs.items() if j["status"] in ACTIVE_STATUSES
    ]


def recent_jobs(limit: int = 30) -> list:
    """Các tác vụ lưu vào Kho GẦN ĐÂY (đang chạy, xong, lỗi, huỷ), mới nhất trước, cho khối "Lưu vào Kho gần đây" của giao diện (27/11/2026: lỗi như
    "file tải về bị cụt", "chỉ dành cho người ủng hộ" trước đây chỉ nằm trong nhật ký, và lô tự xếp hàng các phần của video nhiều phần không có
    chỗ nào theo dõi). Chỉ trong bộ nhớ (tối đa 100 tác vụ, mất khi khởi động lại). `item` = mã mục Kho khi đã lưu; `luc` = lần ghi gần nhất."""
    ra = []
    for jid, j in _jobs.items():
        nhat_ky = j.get("log") or []
        ra.append({
            "id": jid, **{k: j.get(k) for k in ("status", "percent", "url", "platform", "error", "note")},
            "title": j.get("title") or j.get("title_hint") or None,
            "item": (j.get("item") or {}).get("id"), "created": j.get("created"),
            "luc": nhat_ky[-1]["at"] if nhat_ky else j.get("created"),
            "dang_chay": j["status"] in ACTIVE_STATUSES,
        })
    ra.sort(key=lambda x: x["created"] or 0, reverse=True)
    return ra[:max(1, min(int(limit), 100))]


def display_name(item: dict, name: str = "", audio: bool = False) -> str:
    base = _slug(name or item.get("title") or "")
    base = re.sub(r"[.](mp4|m4a|webm|mp3|mkv)$", "", base)
    if audio:
        return f"{base}.{item.get('audio_ext') or 'm4a'}"
    return f"{base}{'_hinh' if item.get('audio_rel') else ''}.{item.get('ext') or 'mp4'}"


def giai_nguon_kho(nguon) -> tuple:
    """Giải nguồn loại `library` của tác vụ xử lý: `ref` là mã mục Kho, `track` chọn file hình hay file tiếng. Trả (đường dẫn, đuôi, None)."""
    duong_dan, duoi = source_path(nguon.ref, nguon.track)
    return duong_dan, duoi, None


def _phan_loai_tac_vu() -> tuple:
    """(giữ, đã xong): mã tác vụ lồng tiếng hiện tại (`flow` = xong) của video gốc còn CẦN nó / của video gốc đã XONG HẲN. Xem `ma_tac_vu_dang_giu`,
    `ma_tac_vu_cua_video_da_xong`. Tác vụ không phải kết quả hiện tại của video nào thì không nằm trong tập nào (hạn thường)."""
    cac_muc = list_items()
    tp_theo_goc: dict = {}
    for p in cac_muc:
        ma_goc = (p.get("product") or {}).get("source_id")
        if ma_goc:
            tp_theo_goc.setdefault(ma_goc, []).append(p)
    giu, da_xong = set(), set()
    for i in cac_muc:
        flow = i.get("flow") or {}
        if flow.get("status") != "done" or not flow.get("job_id") or i.get("product"):
            continue
        tp = tp_theo_goc.get(i.get("id")) or []
        if i.get("excluded") or i.get("archived") or i.get("completed"):
            da_xong.add(flow["job_id"])
        elif not tp or any(not (p.get("completed") or p.get("archived") or p.get("excluded") or p.get("publish")) for p in tp):
            giu.add(flow["job_id"])
        else:
            da_xong.add(flow["job_id"])
    return giu, da_xong


def ma_tac_vu_cua_video_da_xong() -> set:
    """Mã tác vụ lồng tiếng của video gốc đã XONG HẲN (Hoàn thành, đã dọn, đã loại bỏ, hoặc mọi thành phẩm đã đăng / Hoàn thành): `co_so_tac_vu` chỉ giữ
    `THOI_HAN_TAC_VU_DA_XONG` (2 ngày) thay vì 7 ngày (27/11/2026, người dùng: "rút còn 2 ngày", sau khi lần dọn đầu còn 66 GB tác vụ phần lớn là loại này)."""
    return _phan_loai_tac_vu()[1]


def ma_tac_vu_dang_giu() -> set:
    """Mã tác vụ lồng tiếng `co_so_tac_vu` giữ file sau hạn: kết quả HIỆN TẠI (`flow` = xong) của một video gốc CÒN CẦN nó, tức chưa có thành phẩm
    (lưu thành phẩm từ tác vụ, `quy_trinh._ke_hoach_lam_not`) hoặc còn thành phẩm CHƯA đăng (làm lại cùng yêu cầu thì dùng lại tác vụ,
    `long_tieng.reusable_job`). Video gốc đã Hoàn thành, đã dọn, đã loại bỏ, hoặc mọi thành phẩm đã đăng / Hoàn thành thì không giữ: tác vụ hết hạn
    sau `THOI_HAN_TAC_VU_LONG_TIENG` như mọi tác vụ. Trước 27/11/2026 chỉ xét `flow` = xong nên giữ MÃI cả tác vụ của video đã đăng và dọn xong
    (đo trên máy người dùng: 125 tác vụ quá hạn, 62 GB, trong khi ổ còn 21 GB)."""
    return _phan_loai_tac_vu()[0]


# hạ tầng tác vụ (shared) không import domain: Kho đăng ký vào đó khi được nạp
co_so_tac_vu.dang_ky_bo_giai_nguon("library", giai_nguon_kho)
co_so_tac_vu.dang_ky_nguon_giu_tac_vu(ma_tac_vu_dang_giu)
co_so_tac_vu.dang_ky_nguon_tac_vu_da_xong(ma_tac_vu_cua_video_da_xong)
