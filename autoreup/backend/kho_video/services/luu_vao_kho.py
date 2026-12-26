"""Kho: lưu video vào thư mục kho từ một link hoặc một lô link (phần lõi của Kho ở kho_video/services/kho.py).

Chỉ nhận link trang video của nền tảng được hỗ trợ: server tự phân tích (analyze_or_raise) rồi tải `direct_url` hoặc
hai luồng hình/tiếng riêng; không nhận URL CDN hay đường dẫn từ trình duyệt. Crawl cả kênh nằm ở library_crawl.py,
dùng lại _check_link/_new_job/_run_job ở đây.
"""

import os
from pathlib import Path
import re
import ipaddress
import shutil
import socket
import subprocess
import threading
import time
import unicodedata
from urllib.parse import parse_qs, urlparse, urlunparse

from fastapi import HTTPException
import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import TransportError

from backend.shared.constants.cau_hinh import CHUOI_DAI_DIEN_BILIBILI, so_nguyen_moi_truong
from backend.kho_video.services import kho as lib
from backend.tai_ve.services.phan_tich_video import LOI_CHI_NGUOI_UNG_HO, MO_TA_TOI_DA, phan_tich_hoac_bao_loi
from backend.kho_video.services.kho import (
    ACTIVE_STATUSES, _index_lock, _jobs, _jobs_lock, _load_index, _prune_empty_dirs, _rel_for, _safe_name,
    _save_index, find_by_key, public_item, require_library, video_key,
)
from backend.tai_ve.services import snap_wc
from backend.tai_ve.services import bilibili_nhieu_phan as bnp
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang
from backend.database.luu_tru import tao_ma_moi


# Tốc độ khung hình tối đa (fps) khi chọn bản để lưu vào Kho (biến môi trường LIBRARY_MAX_FPS; 0 = không giới hạn)
KHO_FPS_TOI_DA = so_nguyen_moi_truong("LIBRARY_MAX_FPS")

# Số kết nối song song cho MỘT video khi lưu vào Kho
KHO_SO_KET_NOI = max(1, min(8, so_nguyen_moi_truong("LIBRARY_CONNECTIONS")))

# Video có luồng trực tiếp 1080: kiên nhẫn tải đúng luồng đó (có tải tiếp khi CDN cắt), snapwc (720p) chỉ là phương án cuối.
# Đặt LIBRARY_PREFER_1080=0 để quay về kiểu ưu tiên tốc độ: thử luồng trực tiếp KHO_CHO_TRUC_TIEP giây rồi chuyển sang snapwc.
KHO_UU_TIEN_1080 = os.environ.get("LIBRARY_PREFER_1080", "1") != "0"

# Giây tối đa dành cho lượt thử luồng trực tiếp chất lượng cao (1080)
KHO_CHO_TRUC_TIEP = max(20, so_nguyen_moi_truong("LIBRARY_DIRECT_WAIT") or 75)

# Máy chủ CDN thử trước khi tải luồng Bilibili (cùng luồng, chỉ đổi tên máy chủ trong link; BBDown cũng làm vậy). Đã đo
# 19/10/2026 từ Việt Nam: estgcos/mirrorcos 4-6 MB/s bền (mirrorali đã bỏ 19/10/2026: có IP treo, người dùng thấy chậm); akamai bị cắt sau vài MB; mirror hải ngoại (*ov) 0,2-0,4 MB/s.
# Đo lại 17/11/2026 (cùng luồng 1080p, 2 video, kết nối như app): mirror08c và mirrorhw (chỉ IPv4) lần nào cũng mở trong 0,3-1,4 giây,
# 1,8-16 MB/s; estgcos và mirrorcos mở mất 1,3-22 giây (IPv6 có lúc treo), 3/8 lần quá HAN_KET_NOI_MAY_CHU, nên xếp sau.
# Đặt BILIBILI_UPOS_HOSTS="a.bilivideo.com,b.bilivideo.com" để đổi danh sách, "0" để tắt (dùng nguyên link phân tích trả về).
_MAY_CHU_BILIBILI_MAC_DINH = ("upos-sz-mirror08c.bilivideo.com,upos-sz-mirrorhw.bilivideo.com,"
                              "upos-sz-estgcos.bilivideo.com,upos-sz-mirrorcos.bilivideo.com")
_may_chu_env = os.environ.get("BILIBILI_UPOS_HOSTS")
KHO_BILIBILI_MAY_CHU = [] if _may_chu_env == "0" else [
    h.strip().lower() for h in (_may_chu_env or _MAY_CHU_BILIBILI_MAC_DINH).split(",") if h.strip().lower().endswith(".bilivideo.com")]

LIBRARY_PARALLEL = 2          # số video lưu cùng lúc
THUMB_MAX_BYTES = 3 * 1024 * 1024
CRAWL_PAUSE = 1.5             # nghỉ giữa hai video (lô, crawl) để nền tảng không chặn
PREFETCH_TTL = 300            # giây: bản phân tích làm trước cũ hơn mức này thì bỏ, phân tích lại (link CDN trong đó có thể đã hết hạn)
LINK_HET_HAN = (401, 403, 410)   # mã HTTP cho biết link CDN đã hết hạn/không còn quyền: phân tích lại để lấy link mới
LAM_MOI_LINK_TOI_DA = 3          # số lần làm mới link giữa chừng cho MỘT luồng (tải tiếp từ chỗ đã tải)
# TẠM TẮT đường tự động tải qua snapwc (720p): tải trực tiếp qua mirror CDN đã nhanh (19/10/2026). Đặt False để bật lại; công tắc
# ở Cài đặt và /api/snapwc vẫn còn nhưng chỉ có tác dụng khi cờ này False.
TAT_SNAPWC_TAM = True
NHAT_KY_TAC_VU_TOI_DA = 40       # số dòng nhật ký giữ cho mỗi tác vụ lưu (hiện ở khung tác vụ nền)
_slots = threading.Semaphore(LIBRARY_PARALLEL)


class _Cancelled(Exception):
    pass


class _TooSlow(RuntimeError):
    """Tốc độ đo được cho thấy cả file sẽ vượt ngân sách thời gian (còn đường khác nhanh hơn để thử)."""


class _KhongPhanHoi(_TooSlow):
    """Máy chủ không trả header trong hạn cứng (_open_co_han): _download_with_fallback tạm bỏ qua máy chủ này."""


def _open_co_han(ydl, url: str, headers: dict | None, han: float):
    """Như _open nhưng bỏ sau `han` giây nếu chưa có phản hồi. `socket_timeout` của yt-dlp tính cho TỪNG địa chỉ IP của tên máy
    chủ nên một IP treo cộng dồn thành hàng trăm giây; ở đây có hạn cứng. Luồng mở dở bị bỏ lại và tự đóng khi xong."""
    ket_qua: dict = {}
    bo = threading.Event()

    def chay() -> None:
        try:
            up = _open(ydl, url, headers)
        except BaseException as e:
            ket_qua["loi"] = e
            return
        if bo.is_set():
            try:
                up.close()
            except Exception:
                pass
        else:
            ket_qua["up"] = up

    luong = threading.Thread(target=chay, daemon=True, name="clipnest-open")
    luong.start()
    luong.join(han)
    if "up" in ket_qua:
        return ket_qua["up"]
    if "loi" in ket_qua:
        raise ket_qua["loi"]
    bo.set()
    raise _KhongPhanHoi(f"Máy chủ không phản hồi sau {han:g} giây")


def _ghi_nhat_ky(job: dict, noi_dung: str) -> None:
    """Ghi một dòng vào nhật ký của tác vụ (khung tác vụ nền hiện ra) và đặt làm trạng thái hiện tại."""
    job["note"] = noi_dung
    nhat_ky = job.setdefault("log", [])
    if nhat_ky and nhat_ky[-1]["text"] == noi_dung:
        return
    nhat_ky.append({"at": time.time(), "text": noi_dung})
    del nhat_ky[:-NHAT_KY_TAC_VU_TOI_DA]


def _do_toc_do(job: dict, da_tai: int, tong: int) -> None:
    """Cập nhật số byte đã tải của luồng đang tải và tốc độ (B/s, trung bình trượt) để giao diện hiện ra."""
    bay_gio = time.time()
    moc = job.get("_moc_toc_do")
    if moc is None or da_tai < moc[1]:
        job["_moc_toc_do"] = (bay_gio, da_tai)
    elif bay_gio - moc[0] >= 1.0:
        tuc_thoi = (da_tai - moc[1]) / (bay_gio - moc[0])
        cu = job.get("toc_do")
        job["toc_do"] = tuc_thoi if not cu else 0.6 * cu + 0.4 * tuc_thoi
        job["toc_do_luc"] = bay_gio
        job["_moc_toc_do"] = (bay_gio, da_tai)
    job["da_tai"], job["tong_byte"] = da_tai, tong


def _ung_vien_may_chu(luong: dict, nen_tang: str, dl: dict) -> list:
    """Danh sách cùng MỘT luồng ở các máy chủ CDN khác nhau (máy chủ ưu tiên trước, link gốc cuối). Chỉ cho Bilibili; các
    ứng viên đều mang `kiem_toc_do` để _download_with_fallback bỏ máy chủ chậm. Header tải của link gốc dùng cho mọi biến thể."""
    goc = urlparse(luong["url"])
    if (nen_tang != "Bilibili" or not KHO_BILIBILI_MAY_CHU or not goc.path.startswith("/upgcxcode/")
            or not (goc.hostname or "").endswith(("bilivideo.com", "akamaized.net"))):
        return [luong]
    ra = []
    for may_chu in KHO_BILIBILI_MAY_CHU:
        if may_chu != goc.hostname:
            moi = urlunparse(goc._replace(netloc=may_chu))
            dl.setdefault(moi, dl.get(luong["url"]))
            ra.append({**luong, "url": moi, "kiem_toc_do": True})
    ra.append({**luong, "kiem_toc_do": True})
    return ra


def _ten_may_chu(cand: dict) -> str:
    """Tên luồng kèm máy chủ CDN để nhật ký biết máy chủ nào chậm/treo."""
    return f"Luồng {_ten_luong(cand)} ({urlparse(cand['url']).hostname})"


def _ten_luong(cand: dict) -> str:
    cao = cand.get("short") or cand.get("height")
    return f"hình {cao}p" if cao else "tiếng"


def _open(ydl, url: str, headers: dict | None = None):
    return ydl.urlopen(Request(url, headers={"User-Agent": CHUOI_DAI_DIEN_BILIBILI, **(headers or {})}))


def _fetch_thumb(url: str, dest: Path) -> bool:
    """Ảnh xem trước (tuỳ chọn): lỗi thì bỏ qua, kho vẫn dùng được."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return False
    ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 15})
    try:
        up = _open(ydl, url)
        data = up.read(THUMB_MAX_BYTES + 1)
        up.close()
        if not data or len(data) > THUMB_MAX_BYTES:
            return False
        dest.write_bytes(data)
        return True
    except Exception:
        return False
    finally:
        ydl.close()


STREAM_CHUNK = 4 * 1024 * 1024        # mỗi yêu cầu Range xin tối đa từng này byte: CDN hay cắt kết nối dài (Bilibili ~0,5 MB)
PARALLEL_MIN_BYTES = 8 * 1024 * 1024  # phần còn lại nhỏ hơn mức này thì một kết nối là đủ
PARALLEL_NEVER = {"Bilibili"}         # nền tảng đã ghi nhận phạt nặng khi mở nhiều kết nối: luôn một kết nối
TOC_DO_TOI_THIEU = 500_000          # B/s: luồng có `kiem_toc_do` chạy dưới mức này (sau TOC_DO_DO_SAU giây) thì bỏ, thử máy chủ kế
HAN_KET_NOI_MAY_CHU = 10             # giây: máy chủ ưu tiên chưa trả header sau từng này thì bỏ (một IP treo có thể chờ cả 160 giây)
BO_QUA_MAY_CHU_TREO = 300            # giây: máy chủ vừa không phản hồi thì các luồng sau của CÙNG tác vụ bỏ qua nó trong từng này
                                     # (đã gặp 17/11/2026: estgcos treo cả lúc tải hình lẫn lúc tải tiếng 18 phút sau)
TOC_DO_DO_SAU = 6                    # giây kể từ byte đầu tiên mới kiểm tốc độ (bỏ qua phần bùng nổ ở đầu)
BUDGET_CHECK_AFTER = 8               # giây: sau từng này mới đo tốc độ để so với ngân sách thời gian
SWITCH_TRIES = 3                     # khi còn đường khác (snapwc), chỉ thử tối đa từng này luồng trực tiếp trước khi chuyển
DIRECT_DEADLINE = KHO_CHO_TRUC_TIEP  # giây: hạn chót tổng cho lượt thử luồng trực tiếp khi còn đường khác (snapwc)
DIRECT_BUDGET_MIN = 120              # giây: ngân sách tối thiểu cho một lần tải trực tiếp khi còn đường khác để thử
DIRECT_BUDGET_FACTOR = 0.35          # ... hoặc từng này nhân thời lượng video, lấy số lớn hơn
STREAM_SWITCH_STALLS = 2             # luồng đứng yên từng này lần liền (~10 giây) mà còn luồng thay thế thì đổi luồng
STREAM_CHUNK_MAX = 32 * 1024 * 1024   # đoạn Range lớn dần tới mức này khi CDN không cắt (về STREAM_CHUNK sau mỗi lỗi)
STREAM_CHUNK_YOUTUBE = 10 * 1024 * 1024   # trần đoạn Range cho YouTube: googlevideo bóp còn ~0,6 MiB/s với đoạn từ 16 MiB trở lên (đã đo 28/10/2026: đoạn
                                          # ≤ 10 MiB đạt 45 đến 68 MiB/s, đoạn 16/32 MiB chỉ 0,62 MiB/s; bóp theo TỪNG yêu cầu chứ không theo IP). 10 MiB cũng là mức yt-dlp dùng
STREAM_STALL_RETRIES = 30           # số lần thử lại liên tiếp mà không tải thêm được byte nào thì bỏ cuộc (~25 phút kiên nhẫn)
STREAM_BACKOFF_MAX = 60               # giây: trần thời gian nghỉ giữa hai lần thử (CDN ẩn danh hay đóng kết nối mới hàng phút)
STREAM_FREE_MARGIN = 512 * 1024 * 1024   # chừa ngần này trống trên ổ khi tải một luồng lớn
STREAM_READ = 16 * 1024               # đọc theo khối nhỏ: khi kết nối bị cắt, thư viện mạng bỏ cả khối đang đệm dở, nên khối
                                      # lớn (256 KiB) làm mất hết tiến độ nếu CDN chỉ trả ~70 KB mỗi kết nối (đã gặp ở Bilibili)


def _span_toi_da(url: str) -> int:
    """Cỡ đoạn Range tối đa cho URL này: YouTube (googlevideo.com) chỉ `STREAM_CHUNK_YOUTUBE` để khỏi bị bóp băng thông, nơi khác tới `STREAM_CHUNK_MAX`."""
    may_chu = (urlparse(url).hostname or "").lower()
    if may_chu == "googlevideo.com" or may_chu.endswith(".googlevideo.com"):
        return min(STREAM_CHUNK_YOUTUBE, STREAM_CHUNK_MAX)
    return STREAM_CHUNK_MAX


def _sleep_cancellable(job: dict, seconds: float) -> None:
    """Nghỉ `seconds` giây nhưng kiểm tra huỷ mỗi giây (thời gian chờ dài không làm nút Huỷ mất tác dụng)."""
    end = time.time() + seconds
    while True:
        if job["cancel"]:
            raise _Cancelled()
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(1.0, left))


def _download_parallel(url: str, headers: dict | None, dest: Path, job: dict, lo: int, hi: int, start: int, total: int, n: int) -> None:
    """Tải phần còn lại [start, total) của `dest` bằng n kết nối cùng lúc: mỗi kết nối một dải liền nhau, ghi thẳng vào
    đúng vị trí. Kết nối bị cắt thì nối tiếp trong dải của nó; một dải hỏng hẳn thì dừng cả lượt và ném lỗi đó."""
    seg = -(-(total - start) // n)                                   # chia đều, làm tròn lên
    spans = [(start + i * seg, min(total, start + (i + 1) * seg) - 1) for i in range(n) if start + i * seg < total]
    lock = threading.Lock()
    state = {"done": start, "error": None}
    stop = threading.Event()

    def worker(a: int, b: int) -> None:
        pos, stalls, ydl = a, 0, None
        try:
            with open(dest, "r+b") as f:
                while pos <= b and not stop.is_set():
                    if job["cancel"]:
                        raise _Cancelled()
                    if ydl is None:
                        ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
                    hdrs = dict(headers or {})
                    hdrs["Range"] = f"bytes={pos}-{min(b, pos + _span_toi_da(url) - 1)}"
                    got = 0
                    try:
                        up = _open(ydl, url, hdrs)
                        if int(getattr(up, "status", None) or 200) != 206:
                            up.close()
                            raise RuntimeError("Nguồn không hỗ trợ tải theo dải (Range) nên không dùng được nhiều kết nối.")
                        f.seek(pos)
                        try:
                            while chunk := up.read(STREAM_READ):
                                if job["cancel"] or stop.is_set():
                                    raise _Cancelled()
                                f.write(chunk)
                                pos += len(chunk)
                                got += len(chunk)
                                with lock:
                                    state["done"] += len(chunk)
                                    job["percent"] = min(hi - 1, lo + round(state["done"] * (hi - lo) / total))
                        finally:
                            up.close()
                    except _Cancelled:
                        raise
                    except Exception as e:
                        if isinstance(e, RuntimeError) or getattr(e, "status", None) in (400, 401, 403, 404, 410):
                            raise
                        ydl.close()
                        ydl = None                                   # kết nối nghi hỏng: lần thử sau dùng phiên mới
                        stalls = 0 if got else stalls + 1
                        if stalls > STREAM_STALL_RETRIES:
                            raise
                        f.flush()
                        _sleep_cancellable(job, 0.5 if got else min(3 * stalls, STREAM_BACKOFF_MAX))
                        continue
                    stalls = 0 if got else stalls + 1
                    if stalls > STREAM_STALL_RETRIES:
                        raise RuntimeError("Nền tảng không trả thêm dữ liệu cho một dải tải.")
        except BaseException as e:
            with lock:
                state["error"] = state["error"] or e
            stop.set()                                               # các dải còn lại dừng ngay, không tải tiếp vô ích
        finally:
            if ydl is not None:
                ydl.close()

    threads = [threading.Thread(target=worker, args=span, daemon=True) for span in spans]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    if state["error"] is not None:
        raise state["error"]
    if state["done"] < total:
        raise RuntimeError(f"Tải chưa đủ: {state['done']} / {total} byte (nền tảng cắt kết nối).")


def _download_stream(url: str, headers: dict | None, dest: Path, job: dict, lo: int, hi: int, connections: int = 1,
                     max_stalls: int | None = None, time_budget: float | None = None, deadline: float | None = None,
                     lam_moi=None, toc_do_toi_thieu: float | None = None) -> int:
    """Tải một URL CDN về `dest` (file .part), cập nhật job[\"percent\"] trong khoảng lo..hi; trả số byte đã tải.

    Tải theo từng đoạn Range (STREAM_CHUNK) và nối tiếp từ chỗ đã tải khi kết nối bị cắt giữa chừng (IncompleteRead,
    ngắt kết nối...), nên một CDN hay ngắt không làm hỏng cả video. Nguồn không hỗ trợ Range (trả 200) thì đọc trọn
    một lượt; bị cắt giữa chừng thì thử lại và bắt đầu lại từ đầu. `connections` > 1: sau đoạn đầu (đã biết tổng dung
    lượng và nguồn có Range) phần còn lại đủ lớn được chia cho nhiều kết nối song song (_download_parallel).

    `lam_moi`: hàm không tham số trả (link mới, header mới) của CHÍNH luồng này, hoặc None. Link CDN hết hạn giữa chừng
    (401/403/410, hay gặp ở video dài) thì gọi nó rồi tải tiếp bằng Range từ byte đã tải, không bỏ phần đã có; link mới
    trỏ tới file khác dung lượng thì bỏ phần cũ, tải lại từ đầu bằng link mới."""
    done = 0
    job.pop("_moc_toc_do", None)
    for khoa in ("toc_do", "toc_do_luc"):          # tốc độ của luồng trước không tính cho luồng này
        job.pop(khoa, None)
    t_byte_dau = None
    so_lan_lam_moi = 0
    tong_truoc_khi_lam_moi = 0
    # Lượt thử trước (vd. luồng trực tiếp nhanh bị bỏ vì quá hạn) để lại phần dở của CHÍNH luồng này (cùng đường dẫn, cùng
    # dung lượng): tải tiếp từ đó thay vì xoá và tải lại từ đầu. Dung lượng được kiểm lại ở phản hồi đầu tiên.
    phan_cu = job.get("_phan_do") or {}
    if (dest.exists() and phan_cu.get("dest") == str(dest) and phan_cu.get("path") == urlparse(url).path
            and phan_cu.get("total") and 0 < dest.stat().st_size <= phan_cu["total"]):
        done = dest.stat().st_size
        tong_truoc_khi_lam_moi = phan_cu["total"]
        _ghi_nhat_ky(job, f"Tải tiếp luồng này từ {done // 1048576} MB (đã tải ở lượt trước)")
    parallel_from = None
    max_stalls = STREAM_STALL_RETRIES if max_stalls is None else max_stalls
    t_first, d_first = None, 0
    total = 0
    stalls = 0
    span = STREAM_CHUNK             # cỡ đoạn Range đang xin
    ydl = None                      # MỘT phiên cho cả file: giữ kết nối, không bắt tay TLS lại mỗi đoạn (đã đo: 3 lần nhanh hơn)
    fresh = True                    # phiên chưa phục vụ đoạn nào (lỗi ở phiên đã dùng có thể chỉ là kết nối cũ bị CDN đóng)
    with open(dest, "r+b" if done else "wb") as f:
        f.seek(done)
        while True:
            hdrs = dict(headers or {})
            hdrs["Range"] = f"bytes={done}-{done + span - 1}"
            if ydl is None:
                ydl = yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 30})
                fresh = True
            got = 0
            status = 200
            try:
                up = (_open_co_han(ydl, url, hdrs, HAN_KET_NOI_MAY_CHU) if toc_do_toi_thieu    # máy chủ ưu tiên: không chờ lâu
                      else _open(ydl, url, hdrs))   # TikTok cần cookie của phiên phân tích
                status = int(getattr(up, "status", None) or 200)
                if status == 200 and done:    # nguồn bỏ qua Range: ghi đè từ đầu, không nối vào dữ liệu cũ
                    f.seek(0)
                    f.truncate()
                    done = 0
                if status == 206:
                    m = re.match(r"bytes (\d+)-(\d+)/(\d+|\*)", up.headers.get("Content-Range") or "")
                    if m and m.group(3).isdigit():
                        total = int(m.group(3))
                else:
                    total = int(up.headers.get("Content-Length") or 0)
                if total:
                    job["_phan_do"] = {"dest": str(dest), "path": urlparse(url).path, "total": total}
                if tong_truoc_khi_lam_moi:
                    if total and total != tong_truoc_khi_lam_moi:   # link mới trỏ tới file khác: phần đã tải không dùng được
                        up.close()
                        f.seek(0)
                        f.truncate()
                        done = 0
                        tong_truoc_khi_lam_moi = 0
                        continue
                    tong_truoc_khi_lam_moi = 0
                if total and total - done > shutil.disk_usage(dest.parent).free - STREAM_FREE_MARGIN:
                    up.close()
                    raise RuntimeError(f"Ổ đĩa không đủ chỗ trống để lưu video này (cần khoảng {total // 1048576} MB).")
                try:
                    while chunk := up.read(STREAM_READ):
                        if job["cancel"]:
                            raise _Cancelled()
                        if deadline and time.time() > deadline:
                            raise _TooSlow("Hết thời gian dành cho luồng trực tiếp")
                        f.write(chunk)
                        done += len(chunk)
                        got += len(chunk)
                        _do_toc_do(job, done, total)
                        if toc_do_toi_thieu:      # máy chủ chậm kéo dài (không đứng yên hẳn): bỏ để thử máy chủ khác
                            now = time.time()
                            t_byte_dau = t_byte_dau or now
                            if (now - t_byte_dau >= TOC_DO_DO_SAU and job.get("toc_do_luc", 0) > t_byte_dau
                                    and (job.get("toc_do") or 0) < toc_do_toi_thieu):
                                raise _TooSlow(f"Máy chủ chỉ đạt {(job.get('toc_do') or 0) / 1e6:.2f} MB/s")
                        if total:
                            job["percent"] = min(hi - 1, lo + round(done * (hi - lo) / total))
                            if time_budget:       # còn đường khác: nếu cả file sẽ mất quá ngân sách thì bỏ luồng này
                                now = time.time()
                                if t_first is None:   # đo từ lúc có byte đầu tiên, không tính độ trễ kết nối
                                    t_first, d_first = now, done
                                elif now - t_first >= BUDGET_CHECK_AFTER and done > d_first:
                                    need = (total - d_first) * (now - t_first) / (done - d_first)
                                    if need > time_budget:
                                        raise _TooSlow(f"Tải quá chậm: {(done - d_first) / (now - t_first) / 1024:.0f} KB/s, cả file cần ~{need:.0f}s")
                finally:
                    up.close()
            except (_Cancelled, _TooSlow):
                ydl.close()
                raise
            except Exception as e:
                code = getattr(e, "status", None)
                reused_stale = not got and not fresh and isinstance(e, TransportError)   # kết nối dùng lại bị CDN đóng ngầm
                ydl.close()
                ydl = None                     # kết nối nghi hỏng: lần thử sau dùng phiên mới
                span = STREAM_CHUNK
                if code == 416 and done:       # đã xin vượt quá cuối file: coi như đã đủ
                    break
                if code in LINK_HET_HAN and lam_moi is not None and so_lan_lam_moi < LAM_MOI_LINK_TOI_DA:
                    so_lan_lam_moi += 1          # link hết hạn giữa chừng: lấy link mới của đúng luồng này rồi tải tiếp từ byte đã có
                    moi = lam_moi()
                    if moi:
                        url, headers = moi
                        tong_truoc_khi_lam_moi = total
                        print(f"Link CDN hết hạn ở {done} byte, đã lấy link mới, tải tiếp (lần {so_lan_lam_moi})")
                        _ghi_nhat_ky(job, f"Link hết hạn ở {done // 1048576} MB, đã lấy link mới, tải tiếp (lần {so_lan_lam_moi})")
                        continue
                if code in (400, 401, 403, 404, 410):   # lỗi hẳn (link hết hạn/không có quyền): thử lại vô ích
                    raise
                if reused_stale:               # mở phiên mới và thử ngay một lần, không tính vào số lần đứng yên
                    continue
                stalls = 0 if got else stalls + 1
                if stalls > max_stalls:
                    raise
                f.flush()
                wait = 0.5 if got else min(3 * stalls, STREAM_BACKOFF_MAX)   # còn nhận được dữ liệu thì nối ngay, chỉ nghỉ dài khi đứng yên
                if deadline and time.time() + wait > deadline:
                    raise _TooSlow("Hết thời gian dành cho luồng trực tiếp")
                print(f"Tải luồng bị ngắt ({type(e).__name__}) ở {done} byte, thử lại sau {wait}s (lần {stalls})")
                _ghi_nhat_ky(job, f"CDN ngắt kết nối ở {done // 1048576} MB ({type(e).__name__}), thử lại sau {wait:g}s (lần {stalls}/{max_stalls})")
                _sleep_cancellable(job, wait)
                continue
            fresh = False
            if status == 206 and got >= span:       # CDN không cắt: xin đoạn lớn hơn cho đỡ tốn lượt yêu cầu
                span = min(span * 2, _span_toi_da(url))
            if connections > 1 and status == 206 and total and total - done >= PARALLEL_MIN_BYTES:
                parallel_from = done                # chuyển sang nhiều kết nối cho phần còn lại
                break
            stalls = 0 if got else stalls + 1
            if status != 206:                  # đọc trọn một lượt (nguồn không hỗ trợ Range)
                break
            if total and done >= total:
                break
            if not got and stalls > max_stalls:
                break
    if ydl is not None:
        ydl.close()
    if parallel_from is not None:
        _download_parallel(url, headers, dest, job, lo, hi, parallel_from, total, connections)
        done = total
    if done == 0:
        raise RuntimeError("Nền tảng trả về file rỗng (link có thể gắn với IP/header).")
    if total and done < total:
        raise RuntimeError(f"Tải chưa đủ: {done} / {total} byte (nền tảng cắt kết nối).")
    return done

class Prefetch:
    """Phân tích trước một link ở luồng nền để tới lượt chỉ còn tải (đỡ vài giây chờ yt-dlp mỗi video)."""

    def __init__(self, url: str):
        self.url = url
        self.at = time.time()
        self._result = None
        self._error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            self._result = phan_tich_hoac_bao_loi(self.url, KHO_FPS_TOI_DA, uu_tien_hd=True)
        except BaseException as e:           # trả lại đúng lỗi ở luồng dùng nó (HTTPException có thông báo tiếng Việt)
            self._error = e

    def get(self) -> tuple:
        self._thread.join()
        if self._error is not None:
            raise self._error
        return self._result


class Lookahead:
    """Giữ tối đa MỘT bản phân tích trước cho video kế tiếp của lô/crawl; chỉ bắt đầu khi video hiện tại đã phân tích
    xong (không có hai lời gọi yt-dlp tới cùng nền tảng dồn vào nhau) và khi video hiện tại đang tải."""

    def __init__(self):
        self._pre: Prefetch | None = None

    def start(self, url: str | None) -> None:
        if url and self._pre is None:
            self._pre = Prefetch(url)

    def take(self, url: str) -> "Prefetch | None":
        pre, self._pre = self._pre, None
        if pre is None or pre.url != url:
            return None
        if time.time() - pre.at > PREFETCH_TTL:      # video trước tải lâu: link CDN của bản phân tích này có thể đã hết hạn
            return None
        return pre


def _download_with_fallback(primary: dict, alternates: list, dl: dict, dest: Path, job: dict, lo: int, hi: int, kw: dict,
                            last_patient: bool = True, budget: float | None = None, deadline: float | None = None,
                            lam_moi=None) -> tuple:
    """Tải luồng `primary`; đứng yên quá STREAM_SWITCH_STALLS lần thì thử lần lượt các luồng thay thế (CDN có lúc cắt hẳn
    một luồng nhưng luồng khác của cùng video vẫn nhanh). Luồng cuối cùng được kiên nhẫn đầy đủ như trước, trừ khi
    `last_patient` là False (còn đường khác để thử, ví dụ snapwc). Trả (số byte, luồng đã dùng).
    `lam_moi(cand)`: trả (link mới, header mới) của đúng luồng `cand` khi link hết hạn giữa chừng, để tải tiếp thay vì bỏ."""
    options = [primary, *alternates]
    if not last_patient:
        options = options[:SWITCH_TRIES]            # còn đường khác (snapwc): đừng mất cả phút thử hết các luồng
    treo = job.setdefault("_may_chu_treo", {})      # máy chủ (netloc) -> lúc vừa không phản hồi trong tác vụ này
    for i, cand in enumerate(options):
        last = i == len(options) - 1
        may_chu = urlparse(cand["url"]).netloc
        if not last and cand.get("kiem_toc_do") and time.time() - treo.get(may_chu, 0) < BO_QUA_MAY_CHU_TREO:
            continue                                # vừa treo với luồng trước: thử lại chỉ tốn thêm HAN_KET_NOI_MAY_CHU giây
        if deadline and time.time() >= deadline:
            raise _TooSlow("Hết thời gian dành cho luồng trực tiếp")
        job["stream"] = _ten_luong(cand)
        _ghi_nhat_ky(job, f"Đang tải luồng {_ten_luong(cand)}" + (f" (luồng thay thế {i}/{len(options) - 1})" if i else ""))
        extra = dict(kw) if (last and last_patient) else {**kw, "max_stalls": STREAM_SWITCH_STALLS}
        if budget and not (last and last_patient):
            extra["time_budget"] = budget
        if deadline and not (last and last_patient):
            extra["deadline"] = deadline
        if cand.get("kiem_toc_do") and not (last and last_patient):
            extra["toc_do_toi_thieu"] = TOC_DO_TOI_THIEU
        if lam_moi is not None:
            extra["lam_moi"] = lambda cand=cand: lam_moi(cand)
        try:
            return _download_stream(cand["url"], dl.get(cand["url"]), dest, job, lo, hi, **extra), cand
        except _Cancelled:
            raise
        except Exception as e:
            if isinstance(e, _KhongPhanHoi):
                treo[may_chu] = time.time()
            if last:
                raise
            print(f"Luồng {cand.get('short') or cand.get('height') or 'tiếng'} bị đứng yên ({type(e).__name__}), đổi sang luồng khác ({i + 1}/{len(options) - 1})")
            _ghi_nhat_ky(job, f"{_ten_may_chu(cand)} {('quá chậm: ' + str(e)) if isinstance(e, _TooSlow) else 'bị đứng yên'}, đổi sang luồng khác ({i + 1}/{len(options) - 1})")
            job["percent"] = lo
    raise RuntimeError("Không có luồng nào để tải.")


def _via_snapwc(url: str, data: dict, job: dict) -> Path | None:
    """ƯU TIÊN cho Bilibili: tải một file mp4 gộp sẵn qua snapwc.com (xem tai_ve/services/snap_wc.py). Trả đường dẫn file tạm
    đã kiểm tra, hoặc None khi dịch vụ không dùng được (captcha, đổi giao diện, file cụt...) để quay về tải trực tiếp."""
    job["status"] = "downloading"

    def progress(pct: float) -> None:
        job["percent"] = min(99, int(pct))

    try:
        return snap_wc.fetch(url, job, data.get("duration"), progress)
    except snap_wc.SnapError as e:
        if e.kind == "cancelled":
            raise _Cancelled() from e
        print(f"snapwc không dùng được ({e.kind}): {str(e)[:160]}, quay về tải trực tiếp")
        _ghi_nhat_ky(job, f"snapwc không dùng được ({e.kind}): {str(e)[:100]}")
        job["percent"] = 0
        return None


def _title_from_file(path: Path) -> str:
    """Tiêu đề từ tên file snapwc trả về ("<tiêu đề> - Original.mp4"), dùng khi bước phân tích không lấy được."""
    return re.sub(r"\s*-\s*Original(\s*\(\d+\))?$", "", path.stem).strip() or "video"


# ---------------------------------------------------------------- file cụt: nền tảng chỉ phát một đoạn của video
class _FileCut(RuntimeError):
    """Luồng / file tải về ngắn hơn hẳn thời lượng video (xem `kho.file_bi_cut`): thử cách tải khác, không lưu file cụt."""


def _thoi_luong_luong(url: str, headers: dict | None) -> float | None:
    """Thời lượng của một luồng trên CDN TRƯỚC khi tải (ffprobe chỉ đọc phần đầu / mục lục của file, gửi cùng header tải); None nếu không đọc được."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not url:
        return None
    h = headers or {}
    args = [ffprobe, "-v", "error"]
    if h.get("User-Agent"):
        args += ["-user_agent", h["User-Agent"]]
    them = "".join(f"{k}: {v}\r\n" for k, v in h.items() if k != "User-Agent" and v)
    if them:
        args += ["-headers", them]
    try:
        out = subprocess.run(args + ["-show_entries", "format=duration", "-of", "csv=p=0", url], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=45).stdout.strip()
        giay = float(out.splitlines()[0]) if out else 0.0
        return giay if giay > 0 else None
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None


def _ly_do_cut(thuc: float | None, ghi) -> str | None:
    """Câu báo lỗi khi `thuc` (giây của file / luồng) ngắn hơn hẳn `ghi` (thời lượng nền tảng báo); None nếu không cụt hoặc không biết."""
    if not lib.file_bi_cut(ghi, thuc):
        return None
    return (f"File tải về bị cụt: chỉ dài {round(thuc / 60)} phút trong khi video dài {round(float(ghi) / 60)} phút "
            "(nền tảng chỉ phát một đoạn của video)")


def _chi_cho_nguoi_ung_ho(url: str) -> bool:
    """Link Bilibili là video chỉ dành cho người ủng hộ kênh (chỉ có đoạn xem thử); không hỏi được thì False (vẫn báo "file cụt")."""
    bvid, _ = bnp.bv_va_phan(url)
    if not bvid:
        return False
    try:
        return bnp.chi_cho_nguoi_ung_ho(bvid)
    except Exception as e:
        print(f"Không hỏi được Bilibili video {bvid} có chỉ cho người ủng hộ không: {str(e)[:160]}")
        return False


# ---------------------------------------------------------------- video Bilibili nhiều phần (分P), xem tai_ve/services/bilibili_nhieu_phan.py
def _nhieu_phan_bilibili(url: str, data: dict) -> dict | None:
    """{bvid, p, tong, giay, ten, ten_phan, cac_phan} khi video vừa phân tích là MỘT phần của video Bilibili nhiều phần (yt-dlp đặt id `<BV>_p<N>`;
    `ten` = tiêu đề chung, `ten_phan` = tên phần này, `cac_phan` = danh sách phần của Bilibili), None nếu không phải hoặc không hỏi được danh sách
    phần (Bilibili đang chặn...: vẫn lưu phần này như video thường, lần quét sau sẽ thử lại)."""
    if not data.get("phan_bilibili"):
        return None
    bvid, p = bnp.bv_va_phan(url)
    if not bvid:
        return None
    p = p or int(data["phan_bilibili"])
    try:
        cac_phan = bnp.danh_sach_phan(bvid)
    except Exception as e:
        print(f"Không lấy được danh sách phần của {bvid}: {str(e)[:160]}")
        return None
    if len(cac_phan) < 2:
        return None
    phan = next((x for x in cac_phan if x["p"] == p), None)
    return {"bvid": bvid, "p": p, "tong": len(cac_phan), "giay": (phan or {}).get("giay"), "ten": bnp.bo_duoi_tieu_de(data.get("title") or ""),
            "ten_phan": (phan or {}).get("ten") or "", "cac_phan": cac_phan}


def phan_con_thieu(item: dict, hoi_bilibili: bool = False) -> list:
    """[{url, title}] các phần CHƯA có trong Kho (theo thứ tự phần) của video Bilibili nhiều phần mà `item` là một phần; [] nếu không phải.
    Mục lưu trước khi Kho ghi `nhieu_phan` chỉ được hỏi danh sách phần khi `hoi_bilibili` và tiêu đề có đuôi " pNN" của yt-dlp (dấu hiệu video
    nhiều phần), rồi ghi lại kết quả (kể cả "không phải nhiều phần") để không hỏi nữa. Phần người dùng đã loại bỏ thì không lấy các phần khác
    (hồ sơ giữ chỗ của phần TRÙNG nội dung thì vẫn lấy: đó là máy tự bỏ, các phần mới của BV vẫn cần); phần người dùng dán link `?p=N` để lấy
    riêng (`chi_phan`) cũng không kéo theo phần khác; phần đã có ở bất kỳ trạng thái nào (đã xử lý, đã dọn, đã loại bỏ) hay đang được lưu thì bỏ qua."""
    if (item.get("platform") != "Bilibili" or (item.get("excluded") and not item.get("trung_noi_dung")) or item.get("product")
            or item.get("part_of") or (item.get("nhieu_phan") or {}).get("chi_phan")):
        return []
    np_ = item.get("nhieu_phan")
    if not np_ and hoi_bilibili and bnp.DUOI_TIEU_DE.search(item.get("title") or ""):
        bvid, p = bnp.bv_va_phan(item.get("url") or "")
        if bvid:
            try:
                cac_phan = bnp.danh_sach_phan(bvid)
            except Exception as e:
                print(f"Không lấy được danh sách phần của {bvid}: {str(e)[:160]}")
                return []
            np_ = {"bvid": bvid, "p": p or 1, "tong": max(1, len(cac_phan))}
            lib.set_nhieu_phan(item["id"], np_)
    if not np_ or int(np_.get("tong") or 0) < 2 or not np_.get("bvid"):
        return []
    with _jobs_lock:
        dang_luu = {j["key"] for j in _jobs.values() if j["status"] in ACTIVE_STATUSES}
    ten = bnp.bo_duoi_tieu_de(item.get("title") or "")
    ra = []
    for k in range(1, min(int(np_["tong"]), bnp.PHAN_TOI_DA) + 1):
        if k == np_.get("p"):
            continue
        url = bnp.link_phan(np_["bvid"], k)
        key = video_key(url)
        if key in dang_luu or find_by_key(key):
            continue
        ra.append({"url": url, "title": f"{ten} (phần {k}/{np_['tong']})"})
    return ra


# Video tổng hợp ĐĂNG LẠI có thêm phần mới (người dùng 11/12/2026: kênh đăng 【1-10季】 rồi đăng 【1-11季】, hai BV chung các phần "1-4季", "5-7季"...;
# "tôi muốn chỉ lấy phần 11 thôi"). Phần của BV mới có CÙNG tên phần và thời lượng (lệch ≤ TRUNG_LECH_GIAY) với một phần đã có trong Kho của CÙNG
# kênh thì không tải: ghi một hồ sơ giữ chỗ (như video loại bỏ, `trung_noi_dung` trỏ về bản đã có) để quét kênh / lưu link sau này bỏ qua, còn các
# phần mới vẫn được lưu. Không đủ dữ liệu để so (thiếu tên phần, thời lượng, kênh) thì tải như cũ: thà tải trùng còn hơn bỏ sót.
TRUNG_LECH_GIAY = 3
LOI_TRUNG_NOI_DUNG = "Trùng nội dung với phần đã có trong Kho"


def _chuan_ten_phan(ten: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", ten or "").casefold().split())


def _ban_da_co_trung(channel: str, bvid: str, ten_phan: str, giay, items: list) -> dict | None:
    """Mục Kho (video gốc Bilibili của CÙNG kênh, KHÁC mã BV, kể cả đã dọn / Hoàn thành / loại bỏ vì vẫn còn hồ sơ) có cùng nội dung với phần
    `ten_phan` dài `giay` giây của `bvid`; None nếu không có hoặc không đủ dữ liệu để so."""
    ten, kenh = _chuan_ten_phan(ten_phan), (channel or "").strip()
    try:
        giay = float(giay or 0)
    except (TypeError, ValueError):
        giay = 0.0
    if not ten or giay <= 0 or not kenh:
        return None
    for m in items:
        if (m.get("platform") != "Bilibili" or m.get("product") or m.get("part_of") or m.get("trung_noi_dung")
                or (m.get("channel") or "").strip() != kenh):
            continue
        np_ = m.get("nhieu_phan") or {}
        bv_m, p_m = bnp.bv_va_phan(m.get("url") or "")
        bv_m, p_m = np_.get("bvid") or bv_m, np_.get("p") or p_m or 1
        if not bv_m or bv_m == bvid:
            continue
        if _chuan_ten_phan(np_.get("ten_phan") or bnp.ten_phan_tu_tieu_de(m.get("title") or "", p_m)) != ten:
            continue
        try:
            if abs(float(m.get("duration") or 0) - giay) <= TRUNG_LECH_GIAY:
                return m
        except (TypeError, ValueError):
            continue
    return None


def _ho_so_trung(nhieu_phan: dict, p: int, goc: dict, channel: str, channel_url: str | None, profile_id: str | None) -> dict:
    """Hồ sơ giữ chỗ cho phần `p` của BV trong `nhieu_phan` (không file, `excluded` + `archived` như video loại bỏ), trỏ về mục `goc` đã có."""
    phan = next((x for x in nhieu_phan.get("cac_phan") or [] if x["p"] == p), {})
    url = bnp.link_phan(nhieu_phan["bvid"], p)
    now = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
    np_goc = goc.get("nhieu_phan") or {}
    bv_goc, p_goc = bnp.bv_va_phan(goc.get("url") or "")
    bv_goc, p_goc = np_goc.get("bvid") or bv_goc, np_goc.get("p") or p_goc or 1
    ly_do = f"Trùng nội dung với phần {p_goc} của {bv_goc} đã có trong Kho (cùng kênh, cùng tên phần \"{phan.get('ten') or ''}\", cùng thời lượng)"
    item = {
        "id": tao_ma_moi(), "key": video_key(url), "url": url, "platform": "Bilibili",
        "title": f"{nhieu_phan.get('ten') or ''} p{p:02d} {phan.get('ten') or ''}".strip()[:300],
        "channel": (channel or "")[:120], "channel_url": (channel_url or "")[:300] or None, "description": "",
        "duration": phan.get("giay"), "size": 0, "added_at": now,
        "nhieu_phan": {"bvid": nhieu_phan["bvid"], "p": p, "tong": nhieu_phan["tong"], "ten_phan": phan.get("ten") or ""},
        "trung_noi_dung": {"id": goc.get("id"), "bvid": bv_goc, "p": p_goc},
        "excluded": {"at": now, "ly_do": ly_do},
        "archived": {"at": now, "freed": 0, "reason": "Trùng nội dung"},
    }
    if profile_id:
        item["profile_id"] = profile_id
    return item


def _ghi_ho_so_trung(cac_ho_so: list) -> None:
    """Ghi các hồ sơ giữ chỗ vào chỉ mục, bỏ hồ sơ mà khoá đã có mục (vừa được lưu ở nơi khác)."""
    moi = [h for h in cac_ho_so if not find_by_key(h["key"])]   # find_by_key tự giữ _index_lock (Lock thường): gọi NGOÀI khoá
    if not moi:
        return
    with _index_lock:
        items = _load_index()
        items.extend(moi)
        _save_index(items)


def _tach_phan_trung(nhieu_phan: dict, con_thieu: list, channel: str, channel_url: str | None, profile_id: str | None,
                     items: list | None = None) -> tuple[list, list]:
    """Chia các phần còn thiếu (`phan_con_thieu`) thành (hồ sơ giữ chỗ của phần TRÙNG nội dung với phần đã có trong Kho, phần cần lưu)."""
    items = lib.list_items() if items is None else items
    ho_so, can_luu = [], []
    for phan in con_thieu:
        p = bnp.bv_va_phan(phan["url"])[1] or 1
        info = next((x for x in nhieu_phan.get("cac_phan") or [] if x["p"] == p), {})
        goc = _ban_da_co_trung(channel, nhieu_phan["bvid"], info.get("ten"), info.get("giay"), items)
        if goc:
            ho_so.append(_ho_so_trung(nhieu_phan, p, goc, channel, channel_url, profile_id))
        else:
            can_luu.append(phan)
    return ho_so, can_luu


def _bo_qua_neu_trung(job: dict, nhieu_phan: dict, data: dict, profile_id: str | None) -> None:
    """Phần vừa phân tích TRÙNG nội dung với phần đã có trong Kho: ghi hồ sơ giữ chỗ cho nó và cho mọi phần trùng khác của cùng BV, xếp các phần
    MỚI vào `job["phan_khac"]` (người gọi lưu tiếp như mọi khi) rồi ném lỗi `LOI_TRUNG_NOI_DUNG`, không tải. Không trùng thì không làm gì."""
    channel, channel_url = data.get("channel") or "", data.get("channel_url")
    items = lib.list_items()
    goc = _ban_da_co_trung(channel, nhieu_phan["bvid"], nhieu_phan.get("ten_phan"), nhieu_phan.get("giay"), items)
    if not goc:
        return
    gia = {"platform": "Bilibili", "title": data.get("title") or "", "nhieu_phan": {k: nhieu_phan[k] for k in ("bvid", "p", "tong")}}
    ho_so, job["phan_khac"] = _tach_phan_trung(nhieu_phan, phan_con_thieu(gia), channel, channel_url, profile_id, items)
    cua_no = _ho_so_trung(nhieu_phan, nhieu_phan["p"], goc, channel, channel_url, profile_id)
    _ghi_ho_so_trung([cua_no] + ho_so)
    moi = len(job["phan_khac"])
    _ghi_nhat_ky(job, f"{cua_no['excluded']['ly_do']}: không tải" + (f"; còn {moi} phần mới cần lưu" if moi else ""))
    raise HTTPException(422, f"{LOI_TRUNG_NOI_DUNG}: phần \"{nhieu_phan.get('ten_phan')}\" giống phần {cua_no['trung_noi_dung']['p']} của "
                             f"{cua_no['trung_noi_dung']['bvid']} (cùng kênh, cùng thời lượng), không tải lại. "
                             + (f"Đã xếp lưu {moi} phần mới của video này. " if moi else "Video này không có phần mới. ")
                             + f"Vẫn muốn lấy phần này thì dán link https://www.bilibili.com/video/{nhieu_phan['bvid']}?p={nhieu_phan['p']}")


def _frame_thumb(video: Path, dest: Path) -> bool:
    """Ảnh xem trước từ khung hình đầu của file (khi không lấy được ảnh bìa từ nền tảng)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", "0.5", "-i", str(video),
                            "-frames:v", "1", "-vf", "scale=480:-2", str(dest)], capture_output=True, timeout=60)
        return r.returncode == 0 and dest.is_file()
    except Exception:
        return False


HIGH_QUALITY = 1080     # cạnh ngắn từ mức này (1080×1920 dọc, 1920×1080 ngang) là "chất lượng cao": thử luồng trực tiếp trước snapwc


def _video_short(split_or_main: dict | None) -> int:
    return int((split_or_main or {}).get("short") or (split_or_main or {}).get("height") or 0)


def _clean_text(value, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _run_link_job(job_id: str, url: str, platform: str, key: str, profile_id: str | None = None) -> None:
    """Lưu video bằng LINK TẢI XUỐNG do người dùng dán (mp4): tải đúng file đó, không phân tích, rồi ghi vào kho như video
    thường (có `url` trang video để dedupe/mở lại, kênh, tiêu đề lấy từ thẻ video đang xem) nên quy trình phía sau chạy như cũ."""
    job = _jobs[job_id]
    meta = job.get("meta") or {}
    parts = []
    try:
        with _slots:
            if job["cancel"]:
                raise _Cancelled()
            title = (_clean_text(meta.get("title"), 300) or job.get("title_hint")
                     or f"{platform} {re.split(r'[:/]', key)[-1] or 'video'}")[:300]       # không có thông tin: "<Nền tảng> <mã video>"
            channel = _clean_text(meta.get("channel"), 120)
            job["title"] = title
            job["status"] = "downloading"
            item_id = tao_ma_moi()
            rel = _rel_for(platform, channel, title, "mp4", item_id)
            final = lib.LIBRARY_DIR / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            part = final.with_name(final.name + ".part")
            parts.append(part)
            headers = {"Referer": "https://www.bilibili.com/"} if platform == "Bilibili" else {}
            size = _download_stream(job["download_url"], headers, part, job, 0, 100)
            if size > CDN_MAX_BYTES:
                raise RuntimeError("File quá lớn.")
            os.replace(part, final)
            parts.clear()
            width, height = lib.probe_size(final)
            if not (width and height):
                final.unlink(missing_ok=True)
                raise RuntimeError("File tải về không phải video hợp lệ (link có thể đã hết hạn hoặc gắn với IP khác).")
            try:
                real_duration = snap_wc.probe(final).get("duration")
            except Exception:
                real_duration = None
            thumb_path = final.with_suffix(".jpg")
            has_thumb = _frame_thumb(final, thumb_path)         # ảnh xem trước lấy từ chính file, không tải URL ảnh từ trình duyệt
            item = {
                "id": item_id, "key": key, "url": url, "platform": platform, "title": title,
                "channel": channel, "channel_url": _clean_text(meta.get("channel_url"), 300) or None,
                "description": str(meta.get("description") or "")[:MO_TA_TOI_DA],
                "duration": real_duration or meta.get("duration"), "width": width, "height": height, "fps": None,
                "ext": "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
                "thumb_rel": thumb_path.relative_to(lib.LIBRARY_DIR).as_posix() if has_thumb else None, "size": size,
                "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            }
            if profile_id:
                item["profile_id"] = profile_id
            _gan_quy_trinh_da_chon(item, job)
            with _index_lock:
                items = _load_index()
                items.append(item)
                _save_index(items)
            job["item"] = public_item(item)
            job["percent"] = 100
            _ghi_nhat_ky(job, "Đã lưu xong")
            job["status"] = "done"
            lib.bao_muc_moi(item["id"])
    except _Cancelled:
        job["status"] = "cancelled"
    except HTTPException as e:
        job["status"], job["error"] = "error", str(e.detail)
    except Exception as e:
        job["status"], job["error"] = "error", f"Không lưu được video vào kho: {str(e)[:200]}"
    finally:
        for part in parts:
            try:
                part.unlink()
            except OSError:
                pass
            _prune_empty_dirs(part.parent)


def _run_cdn_job(job_id: str, url: str, key: str, profile_id: str | None = None) -> None:
    """Lưu một link tải trực tiếp của CDN Bilibili (người dùng dán thẳng, thường lấy từ "Sao chép liên kết tải xuống" của
    snapwc.com): tải đúng file đó bằng _download_stream, không phân tích, không qua dịch vụ ngoài. Đã tải ~36 giây cho 63 MB."""
    job = _jobs[job_id]
    parts = []
    try:
        with _slots:
            if job["cancel"]:
                raise _Cancelled()
            vid = lib.cdn_video_id(url)
            title = job.get("title_hint") or f"Bilibili {vid}"
            job["title"] = title
            job["status"] = "downloading"
            item_id = tao_ma_moi()
            rel = _rel_for("Bilibili", CDN_CHANNEL, title, "mp4", item_id)
            final = lib.LIBRARY_DIR / rel
            final.parent.mkdir(parents=True, exist_ok=True)
            part = final.with_name(final.name + ".part")
            parts.append(part)
            size = _download_stream(url, {"Referer": "https://www.bilibili.com/"}, part, job, 0, 100)
            if size > CDN_MAX_BYTES:
                raise RuntimeError("File quá lớn.")
            os.replace(part, final)
            parts.clear()
            width, height = lib.probe_size(final)
            if not (width and height):                # không phải video hợp lệ (trang lỗi, link hết hạn trả HTML...)
                final.unlink(missing_ok=True)
                raise RuntimeError("File tải về không phải video hợp lệ (link có thể đã hết hạn hoặc gắn với IP khác).")
            try:
                duration = snap_wc.probe(final).get("duration")
            except Exception:
                duration = None
            thumb_path = final.with_suffix(".jpg")
            has_thumb = _frame_thumb(final, thumb_path)
            item = {
                "id": item_id, "key": key, "url": "", "platform": "Bilibili", "title": title[:300], "channel": CDN_CHANNEL,
                "channel_url": None, "description": "", "duration": duration, "width": width, "height": height, "fps": None,
                "ext": "mp4", "audio_rel": None, "audio_ext": None, "rel": rel,
                "thumb_rel": thumb_path.relative_to(lib.LIBRARY_DIR).as_posix() if has_thumb else None, "size": size,
                "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            }
            if profile_id:
                item["profile_id"] = profile_id
            _gan_quy_trinh_da_chon(item, job)
            with _index_lock:
                items = _load_index()
                items.append(item)
                _save_index(items)
            job["item"] = public_item(item)
            job["percent"] = 100
            _ghi_nhat_ky(job, "Đã lưu xong")
            job["status"] = "done"
            lib.bao_muc_moi(item["id"])
    except _Cancelled:
        job["status"] = "cancelled"
    except HTTPException as e:
        job["status"], job["error"] = "error", str(e.detail)
    except Exception as e:
        job["status"], job["error"] = "error", f"Không lưu được video vào kho: {str(e)[:200]}"
    finally:
        for part in parts:
            try:
                part.unlink()
            except OSError:
                pass
            _prune_empty_dirs(part.parent)


def _run_job(job_id: str, url: str, platform: str, key: str, profile_id: str | None = None,
             prefetch: "Prefetch | None" = None, on_analyzed=None) -> None:
    job = _jobs[job_id]
    if job.get("download_url"):
        return _run_link_job(job_id, url, platform, key, profile_id)
    if lib.cdn_video_id(url):
        return _run_cdn_job(job_id, url, key, profile_id)
    parts = []   # file .part đang ghi dở: xoá hết khi lỗi/huỷ
    try:
        with _slots:
            if job["cancel"]:
                raise _Cancelled()
            job["status"] = "analyzing"
            _ghi_nhat_ky(job, "Đang phân tích link video")
            use_snap = platform == "Bilibili" and not TAT_SNAPWC_TAM and snap_wc.available()
            analysis_error = None
            try:
                _, data = prefetch.get() if prefetch else phan_tich_hoac_bao_loi(url, KHO_FPS_TOI_DA, uu_tien_hd=True)
            except Exception as e:
                if not use_snap:
                    raise
                analysis_error, data = e, {}     # Bilibili hay chặn 412 ở bước phân tích; snapwc không cần bước này
            if on_analyzed:
                on_analyzed()                # video này sắp tải: phân tích trước video kế tiếp cho kịp lượt
            direct = data.get("direct_url")
            split = None if direct else data.get("split")
            has_direct = bool(direct or split)
            if not has_direct and not use_snap:
                raise HTTPException(422, "Video này không có luồng tải trực tiếp nên chưa lưu vào kho được.")
            job["title"] = data.get("title")
            if data.get("chi_xem_thu"):
                raise HTTPException(422, f"{LOI_CHI_NGUOI_UNG_HO}: không phải người ủng hộ thì Bilibili chỉ phát đoạn xem thử, nên không lưu "
                                         "(lưu vào sẽ là video thiếu phần lớn nội dung).")
            nhieu_phan = _nhieu_phan_bilibili(url, data) if platform == "Bilibili" else None
            if nhieu_phan and nhieu_phan.get("giay"):
                data["duration"] = nhieu_phan["giay"]       # yt-dlp báo TỔNG mọi phần; snapwc kiểm file theo số này nên phải là của đúng phần
            if nhieu_phan and not job.get("chi_phan"):      # người dùng dán `?p=N` để lấy riêng phần này thì không xét trùng
                _bo_qua_neu_trung(job, nhieu_phan, data, profile_id)
            phut = round(float(data.get("duration") or 0) / 60)
            _ghi_nhat_ky(job, "Đã phân tích: " + ("hình và tiếng tải riêng" if split else "một file gộp sẵn" if direct else "chỉ tải được qua snapwc")
                         + (f", {phut} phút" if phut else ""))
            dl = data.get("_dl") or {}
            item_id = tao_ma_moi()
            conns = 1 if platform in PARALLEL_NEVER else KHO_SO_KET_NOI
            kw = {"connections": conns} if conns > 1 else {}
            channel = data.get("channel") or ""

            def chi_gan_1080(luong_thay_the: list) -> list:
                """Chế độ ưu tiên 1080: chỉ đổi sang luồng thay thế cũng đạt 1080 (cùng chất lượng, khác codec/máy chủ), không tự
                hạ xuống 720p; hết luồng như vậy thì luồng cuối còn lại được kiên nhẫn đầy đủ."""
                if not (KHO_UU_TIEN_1080 and high):
                    return luong_thay_the
                return [a for a in luong_thay_the if (a.get("short") or 0) >= HIGH_QUALITY]

            def dau_vao(luong: dict, thay_the: list) -> tuple[dict, list]:
                """(luồng thử đầu, các luồng thử sau): luồng chính rồi từng luồng thay thế, MỖI luồng thử ở các máy chủ CDN ưu
                tiên trước, máy chủ gốc sau. Luồng thay thế cũng đi qua mirror: trước 17/11/2026 chúng chỉ có máy chủ gốc (akamai),
                nên hai mirror treo một lần là cả tác vụ kẹt ~0,2 MB/s tới hết."""
                ung_vien = [c for l in (luong, *thay_the) for c in _ung_vien_may_chu(l, platform, dl)]
                return ung_vien[0], ung_vien[1:]

            def attempt_direct(patient: bool) -> dict:
                """Tải luồng trực tiếp (hai file hình + tiếng, hoặc một file gộp sẵn). Ném lỗi nếu không tải được."""
                title = data.get("title") or "video"
                # file .part được giữ khi lỗi: lượt thử sau tải tiếp được; `finally` ngoài cùng dọn khi cả tác vụ hỏng/huỷ
                if split:   # hình và tiếng riêng: lưu thành hai file, không ghép
                    ext = re.sub(r"[^a-z0-9]", "", (split["video"].get("ext") or "mp4").lower())[:5] or "mp4"
                    audio_ext = re.sub(r"[^a-z0-9]", "", (split["audio"].get("ext") or "m4a").lower())[:5] or "m4a"
                    short = _safe_name(title, "video", 66)   # chừa chỗ cho hậu tố, để không bị cắt mất khi tiêu đề dài
                    rel = _rel_for(platform, channel, f"{short} (hình)", ext, item_id)
                    audio_rel = _rel_for(platform, channel, f"{short} (tiếng)", audio_ext, item_id)
                else:
                    ext = re.sub(r"[^a-z0-9]", "", (data.get("ext") or "mp4").lower())[:5] or "mp4"
                    audio_ext = audio_rel = None
                    rel = _rel_for(platform, channel, title, ext, item_id)
                final = lib.LIBRARY_DIR / rel
                final.parent.mkdir(parents=True, exist_ok=True)
                part = final.with_name(final.name + ".part")
                parts.append(part)
                job["status"] = "downloading"
                job["percent"] = 0
                _ghi_nhat_ky(job, "Tải trực tiếp" + (" (kiên nhẫn, chờ CDN)" if patient else " (thử nhanh)"))
                fps = data.get("download_fps")
                budget = None if patient else max(DIRECT_BUDGET_MIN, DIRECT_BUDGET_FACTOR * float(data.get("duration") or 0))
                deadline = None if patient else time.time() + DIRECT_DEADLINE
                if split:
                    alt = split.get("alternates") or {}
                    size, used = _download_with_fallback(*dau_vao(split["video"], chi_gan_1080(alt.get("video") or [])), dl, part, job, 0, 90, kw, patient, budget, deadline,
                                                         lam_moi=lambda c: luong_moi(c, "video"))
                    fps = used.get("fps") or fps
                    audio_final = lib.LIBRARY_DIR / audio_rel
                    audio_part = audio_final.with_name(audio_final.name + ".part")
                    parts.append(audio_part)
                    a_deadline = None if patient else time.time() + 30       # tiếng nhỏ và nhanh: cho riêng một hạn chót ngắn
                    size += _download_with_fallback(*dau_vao(split["audio"], alt.get("audio") or []), dl, audio_part, job, 90, 100, kw, patient, budget, a_deadline,
                                                    lam_moi=lambda c: luong_moi(c, "audio"))[0]
                    os.replace(audio_part, audio_final)
                else:
                    # Bilibili có video mà bản mp4 gộp sẵn chỉ chứa đoạn đầu (27/11/2026: 55 phút của video 2 giờ 45, đủ từng byte nên tải "thành công"):
                    # đo luồng trước khi tải, cụt thì khỏi tải hàng trăm MB rồi bỏ
                    ly_do = _ly_do_cut(_thoi_luong_luong(direct, dl.get(direct)), data.get("duration"))
                    if ly_do:
                        raise _FileCut(ly_do)
                    main = {"url": direct, "height": data.get("download_height"), "fps": fps}
                    size, used = _download_with_fallback(*dau_vao(main, chi_gan_1080(data.get("direct_alternates") or [])), dl, part, job, 0, 100, kw, patient, budget, deadline,
                                                     lam_moi=lambda c: luong_moi(c, "main"))
                    fps = used.get("fps") or fps
                os.replace(part, final)
                ly_do = _ly_do_cut(lib.probe_duration(final), data.get("duration"))      # chốt chặn sau khi tải (luồng không đo được trước, hình + tiếng riêng)
                if ly_do:
                    final.unlink(missing_ok=True)
                    if audio_rel:
                        (lib.LIBRARY_DIR / audio_rel).unlink(missing_ok=True)
                    raise _FileCut(ly_do)
                return {"rel": rel, "ext": ext, "audio_rel": audio_rel, "audio_ext": audio_ext, "size": size, "final": final, "fps": fps}

            def attempt_snap() -> dict | None:
                _ghi_nhat_ky(job, "Thử tải qua snapwc")
                for khoa in ("da_tai", "tong_byte", "toc_do", "stream"):      # số liệu của luồng trực tiếp trước đó không còn đúng
                    job.pop(khoa, None)
                f = _via_snapwc(url, data, job)
                if f is None:
                    return None
                data.setdefault("title", _title_from_file(f))
                job["title"] = data.get("title")
                rel = _rel_for(platform, channel, data["title"], "mp4", item_id)
                final = lib.LIBRARY_DIR / rel
                final.parent.mkdir(parents=True, exist_ok=True)
                part = final.with_name(final.name + ".part")
                parts.append(part)
                shutil.move(str(f), part)
                os.replace(part, final)
                return {"rel": rel, "ext": "mp4", "audio_rel": None, "audio_ext": None, "size": final.stat().st_size, "final": final,
                        "fps": data.get("download_fps")}

            def lam_moi_phan_tich() -> bool:
                """Phân tích lại link trang video để lấy link CDN mới (link cũ hết hạn giữa lúc tải). False nếu không lấy được."""
                nonlocal data, direct, split, dl
                try:
                    _, moi = phan_tich_hoac_bao_loi(url, KHO_FPS_TOI_DA, uu_tien_hd=True)
                except Exception:
                    return False
                if not (moi.get("direct_url") or moi.get("split")):
                    return False
                data, dl = moi, moi.get("_dl") or {}
                direct = data.get("direct_url")
                split = None if direct else data.get("split")
                return True

            def luong_moi(cand: dict, vai_tro: str):
                """(link mới, header mới) của đúng luồng `cand` sau khi phân tích lại (video dài: link cũ hết hạn giữa chừng),
                hoặc None khi không tìm được luồng giống (cùng độ phân giải/đuôi file)."""
                if not lam_moi_phan_tich():
                    return None
                if vai_tro == "main":
                    ung_vien, khoa = [{"url": direct, "height": data.get("download_height")}, *(data.get("direct_alternates") or [])], ("height",)
                elif split:
                    alt_moi = split.get("alternates") or {}
                    ung_vien = [split[vai_tro], *(alt_moi.get(vai_tro) or [])]
                    khoa = ("short", "height", "fps", "ext") if vai_tro == "video" else ("ext",)
                else:
                    return None
                for m in ung_vien:
                    if m.get("url") and all(m.get(k) == cand.get(k) for k in khoa):
                        url_moi = m["url"]
                        may_chu_cu = urlparse(cand["url"]).hostname
                        if may_chu_cu in KHO_BILIBILI_MAY_CHU and urlparse(url_moi).hostname != may_chu_cu:
                            url_moi = urlunparse(urlparse(url_moi)._replace(netloc=may_chu_cu))     # giữ máy chủ nhanh đã chọn
                            dl.setdefault(url_moi, dl.get(m["url"]))
                        return url_moi, dl.get(m["url"])
                return None

            # Thứ tự thử. Luồng trực tiếp đạt 1080 (cạnh ngắn) cao hơn bản snapwc ẩn danh (720p) nên thử trước, kèm các luồng thay
            # thế; hỏng thì snapwc; cuối cùng mới tới luồng trực tiếp với đầy đủ kiên nhẫn. Không đạt 1080 thì snapwc trước.
            best = (split or {}).get("video") if split else {"short": data.get("download_height")}
            high = has_direct and _video_short(best) >= HIGH_QUALITY
            order = []
            if has_direct and use_snap and high and KHO_UU_TIEN_1080:
                order = [("direct", True), ("snap", None)]        # 1080 là ưu tiên của người dùng: snapwc (720p) chỉ khi tải trực tiếp hỏng hẳn
            elif has_direct and use_snap and high:
                order = [("direct", False), ("snap", None), ("direct", True)]
            elif has_direct and use_snap:
                order = [("snap", None), ("direct", True)]
            elif use_snap:
                order = [("snap", None)]
            else:
                order = [("direct", True)]
            got = None
            last_error: BaseException | None = analysis_error
            tried_direct_patient = False
            luong_cut = False                                # luồng trực tiếp chỉ có một đoạn của video: tải lại kiểu nào cũng cụt, chỉ còn snapwc
            for kind, patient in order:
                if got:
                    break
                if kind == "snap":
                    got = attempt_snap()
                    continue
                if patient and tried_direct_patient:
                    break
                if luong_cut:
                    continue
                for lan_thu in (1, 2):
                    try:
                        got = attempt_direct(patient)
                        break
                    except _Cancelled:
                        raise
                    except _FileCut as e:
                        last_error, luong_cut = e, True
                        _ghi_nhat_ky(job, str(e)[:200])
                        if platform == "Bilibili" and _chi_cho_nguoi_ung_ho(url):     # snapwc cũng chỉ lấy được đoạn xem thử: khỏi thử
                            raise HTTPException(422, f"{LOI_CHI_NGUOI_UNG_HO}: không phải người ủng hộ thì Bilibili chỉ phát đoạn xem thử, nên không lưu "
                                                     "(lưu vào sẽ là video thiếu phần lớn nội dung).") from e
                        break
                    except Exception as e:
                        last_error = e
                        _ghi_nhat_ky(job, f"Tải trực tiếp không xong: {str(e)[:100]}")
                        # video dài: tải lâu hơn hạn của link CDN thì bị 403/410; phân tích lại để lấy link mới rồi tải lại một lần
                        if lan_thu == 1 and getattr(e, "status", None) in LINK_HET_HAN and lam_moi_phan_tich():
                            job["percent"] = 0
                            continue
                        break
                if patient:
                    tried_direct_patient = True
            if not got:
                if isinstance(last_error, HTTPException):
                    raise last_error
                raise last_error or RuntimeError("Không tải được video bằng cách nào.")
            for pf in parts:          # phần dở của lượt trực tiếp đã bỏ (snapwc xong trước) không còn dùng
                try:
                    pf.unlink()
                except OSError:
                    pass
            parts.clear()
            job.pop("_phan_do", None)

            final, rel, ext = got["final"], got["rel"], got["ext"]
            audio_rel, audio_ext, size = got["audio_rel"], got["audio_ext"], got["size"]
            thumb_path = final.with_suffix(".jpg")
            has_thumb = _fetch_thumb(data.get("thumbnail") or "", thumb_path) or _frame_thumb(final, thumb_path)
            width, height = lib.probe_size(final)          # kích thước thật của file, không phải độ cao lúc phân tích
            item = {
                "id": item_id, "key": key, "url": url, "platform": platform,
                "title": (data.get("title") or "")[:300], "channel": (data.get("channel") or "")[:120],
                "channel_url": (data.get("channel_url") or "")[:300] or None,
                "description": (data.get("description") or "")[:MO_TA_TOI_DA],
                # thời lượng của chính file đã tải (số của nền tảng có thể là tổng mọi phần của video Bilibili nhiều phần, xem lib.thoi_luong_dung)
                "duration": lib.thoi_luong_dung(final, (nhieu_phan or {}).get("giay") or data.get("duration")), "width": width, "height": height or data.get("download_height"),
                "fps": got["fps"],
                "ext": ext, "audio_rel": audio_rel, "audio_ext": audio_ext, "rel": rel, "thumb_rel": thumb_path.relative_to(lib.LIBRARY_DIR).as_posix() if has_thumb else None,
                "size": size,
                "added_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            }
            if profile_id:
                item["profile_id"] = profile_id            # kênh đã lưu mà video được lấy về từ đó (crawl)
            _gan_quy_trinh_da_chon(item, job)
            if nhieu_phan:
                item["nhieu_phan"] = {k: nhieu_phan[k] for k in ("bvid", "p", "tong")}
                if nhieu_phan.get("ten_phan"):
                    item["nhieu_phan"]["ten_phan"] = nhieu_phan["ten_phan"]   # để so trùng nội dung (tiêu đề có thể bị đổi sau này)
                if job.get("chi_phan"):
                    item["nhieu_phan"]["chi_phan"] = True    # người dùng chỉ lấy riêng phần này: không tự lấy / bù các phần khác từ mục này
            with _index_lock:
                items = _load_index()
                items.append(item)
                _save_index(items)
            job["item"] = public_item(item)
            if nhieu_phan:                                  # người gọi (crawl, lưu tay) lưu tiếp các phần còn thiếu theo giới hạn của nó
                ho_so, job["phan_khac"] = _tach_phan_trung(nhieu_phan, phan_con_thieu(item), channel, item.get("channel_url"), profile_id)
                _ghi_ho_so_trung(ho_so)
                if ho_so:
                    _ghi_nhat_ky(job, f"Bỏ qua {len(ho_so)} phần trùng nội dung với phần đã có trong Kho (video đăng lại)")
                if job["phan_khac"]:
                    _ghi_nhat_ky(job, f"Video có {nhieu_phan['tong']} phần: còn {len(job['phan_khac'])} phần chưa có trong Kho")
            job["percent"] = 100
            _ghi_nhat_ky(job, "Đã lưu xong")
            job["status"] = "done"
            lib.bao_muc_moi(item["id"])
    except _Cancelled:
        job["status"] = "cancelled"
    except HTTPException as e:
        job["status"], job["error"] = "error", str(e.detail)
    except Exception as e:
        job["status"], job["error"] = "error", f"Không lưu được video vào kho: {str(e)[:200]}"
    finally:
        for part in parts:
            try:
                part.unlink()
            except OSError:
                pass
            _prune_empty_dirs(part.parent)


# Máy chủ được phép cho link tải xuống do người dùng dán (https, hậu tố tên miền). Thêm máy chủ tin cậy khác bằng biến môi trường
# LIBRARY_LINK_HOSTS (cách nhau dấu phẩy). Mọi link còn phải phân giải ra địa chỉ công khai (chống SSRF).
LINK_HOSTS = (
    "bilivideo.com", "bilivideo.cn", "hdslb.com", "akamaized.net", "googlevideo.com", "fbcdn.net", "fbsbx.com",
    "tiktokcdn.com", "tiktokcdn-us.com", "byteoversea.com", "douyinvod.com", "snapwc.com",
    *(h.strip().lower().lstrip(".") for h in os.environ.get("LIBRARY_LINK_HOSTS", "").split(",") if h.strip()),
)
CDN_CHANNEL = "Link tải trực tiếp"
CDN_MAX_BYTES = 6 * 1024 ** 3        # từ chối file lớn hơn mức này (một video Bilibili thường vài chục đến vài trăm MB)


def _check_cdn_link(url: str) -> tuple:
    """(nền tảng, khoá video) của một link tải trực tiếp của CDN Bilibili; lỗi rõ ràng nếu link hết hạn, host không công khai
    hoặc không đúng dạng. Chỉ host/đường dẫn đúng dạng của Bilibili (xem library.cdn_video_id) mới tới được đây."""
    host = (urlparse(url).hostname or "").lower()
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        raise HTTPException(422, "Không phân giải được tên miền của link tải.") from None
    if not addrs or not all(ipaddress.ip_address(a).is_global for a in addrs):
        raise HTTPException(400, "Link tải trỏ tới địa chỉ không công khai nên bị từ chối.")   # chống SSRF
    deadline = (parse_qs(urlparse(url).query).get("deadline") or [""])[0]
    if deadline.isdigit() and int(deadline) < time.time():
        raise HTTPException(422, "Link tải đã hết hạn (tham số deadline). Hãy lấy link tải mới rồi dán lại.")
    return "Bilibili", video_key(url)


def _check_download_link(download_url: str) -> str:
    """Kiểm tra link tải xuống do người dùng dán (https, máy chủ trong LINK_HOSTS, DNS ra địa chỉ công khai, chưa hết hạn).
    Trả link đã cắt khoảng trắng; ném HTTPException với thông báo tiếng Việt nếu không dùng được."""
    link = (download_url or "").strip()
    u = urlparse(link)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host or u.username or u.password or u.port not in (None, 443):
        raise HTTPException(400, "Link tải xuống phải là link https:// của máy chủ video.")
    if not any(host == h or host.endswith("." + h) for h in LINK_HOSTS):
        raise HTTPException(
            400, f"Máy chủ \"{host}\" chưa nằm trong danh sách được phép. Nếu bạn tin cậy nó, thêm vào biến môi trường "
                 "LIBRARY_LINK_HOSTS rồi khởi động lại AutoReup.")
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        raise HTTPException(422, "Không phân giải được tên miền của link tải xuống.") from None
    if not addrs or not all(ipaddress.ip_address(a).is_global for a in addrs):
        raise HTTPException(400, "Link tải xuống trỏ tới địa chỉ không công khai nên bị từ chối.")   # chống SSRF
    q = parse_qs(u.query)
    deadline = next((q[k][0] for k in ("deadline", "expire", "expires") if q.get(k)), "")   # Bilibili: deadline, YouTube: expire
    if deadline.isdigit() and int(deadline) < time.time():
        raise HTTPException(422, "Link tải xuống đã hết hạn. Hãy lấy link mới rồi dán lại.")
    return link


def _check_link(url: str) -> tuple:
    """(nền tảng, khoá video) của một link trang video (hoặc link tải trực tiếp của CDN Bilibili); lỗi nếu không hỗ trợ."""
    if lib.cdn_video_id(url):
        return _check_cdn_link(url)
    platform = nhan_dien_nen_tang(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili")
    if platform == "Kuaishou":
        raise HTTPException(422, "Kuaishou (快手) sắp được hỗ trợ, hiện chưa lưu được link này.")
    return platform, video_key(url)


def _gan_quy_trinh_da_chon(item: dict, job: dict) -> None:
    """Video lưu bằng hộp "Thêm bằng link" có chọn quy trình (29/11/2026, người dùng: "chỗ này thêm chọn Quy trình"): ghi `workflow_id` NGAY lúc tạo mục
    (cùng trường với "Chuyển vào quy trình", `kho.set_workflow`), để không quy trình nào khác kịp nhặt video theo nguồn trước khi gán."""
    if job.get("gan_quy_trinh"):
        item["workflow_id"] = str(job["gan_quy_trinh"])[:64]


def _new_job(url: str, platform: str, key: str, title: str = "", extra: dict | None = None) -> tuple:
    """Đăng ký tác vụ lưu; trả (mã, đã_có_sẵn). Cùng video đang lưu thì dùng lại tác vụ đó. `title`: tiêu đề gợi ý
    (chỉ dùng cho link tải trực tiếp vì link đó không mang thông tin video)."""
    with _jobs_lock:
        for jid, j in _jobs.items():
            if j["key"] == key and j["status"] in ACTIVE_STATUSES:
                return jid, True
        job_id = tao_ma_moi()
        _jobs[job_id] = {
            "status": "queued", "percent": 0, "url": url, "key": key, "platform": platform,
            "title": None, "item": None, "error": None, "cancel": False, "created": time.time(),
            "title_hint": (title or "").strip()[:200],
            **(extra or {}),
        }
        while len(_jobs) > 100:                            # giữ bộ nhớ gọn: bỏ tác vụ xong cũ nhất
            old = next((k for k, v in _jobs.items() if v["status"] not in ACTIVE_STATUSES), None)
            if old is None:
                break
            del _jobs[old]
    return job_id, False


def start_save(url: str, download_url: str | None = None, meta: dict | None = None) -> dict:
    """Bắt đầu lưu một link vào kho. Trả {"status": "exists", item} hoặc {"status": "started", job_id}.
    `download_url`: link tải xuống (mp4) do người dùng dán: server tải đúng file đó và lưu vào kho với thông tin trong `meta`
    (title, channel, channel_url, description, duration), không phân tích video."""
    require_library()
    parts_ = (url or "").strip().split(None, 1)               # "<link> <tiêu đề tuỳ chọn>"
    url, title = (parts_[0] if parts_ else ""), (parts_[1] if len(parts_) > 1 else "")
    platform, key = _check_link(url)
    chi_phan = _chon_rieng_phan(url, platform)
    existing = find_by_key(key)
    if existing and chi_phan and existing.get("trung_noi_dung"):
        lib.delete_item(existing["id"])                    # phần máy đã bỏ vì trùng nội dung: người dùng dán `?p=N` = vẫn muốn lấy
        existing = None
    if existing:
        return {"status": "exists", "item": public_item(existing)}
    extra = {"chi_phan": True} if chi_phan else None
    if download_url:
        extra = {**(extra or {}), "download_url": _check_download_link(download_url), "meta": dict(meta or {})}
        title = title or str((meta or {}).get("title") or "")
    job_id, reused = _new_job(url, platform, key, title, extra)
    if not reused:
        threading.Thread(target=_luu_roi_xep_phan, args=(job_id, url, platform, key), daemon=True).start()
    return {"status": "started", "job_id": job_id}


def _chon_rieng_phan(url: str, platform: str) -> bool:
    """Link Bilibili người dùng DÁN TAY có `?p=N`: chỉ lấy đúng phần đó (người dùng 11/12/2026: "tôi muốn chỉ lấy phần 11 thôi"), không tự lấy
    các phần khác và không xét trùng nội dung. Link không có `?p=` vẫn lấy đủ mọi phần như cũ."""
    return platform == "Bilibili" and bnp.bv_va_phan(url)[1] is not None


def _luu_roi_xep_phan(job_id: str, url: str, platform: str, key: str) -> None:
    """Lưu một link dán tay; là một phần của video Bilibili nhiều phần thì xếp hàng lưu luôn các phần còn thiếu (người dùng 27/11/2026: "tự lấy
    đủ mọi phần"), lần lượt như dán nhiều link (cùng quy trình đã chọn, nếu có). Phần trùng nội dung bị bỏ qua vẫn xếp các phần mới."""
    _run_job(job_id, url, platform, key)
    j = _jobs.get(job_id) or {}
    phan = j.get("phan_khac") or []
    if phan:
        start_batch([p["url"] for p in phan], workflow_id=j.get("gan_quy_trinh"), tu_dong=True)

BATCH_MAX = 50                # tối đa link mỗi lần dán


def _run_batch(todo: list, workflow_id: str | None = None) -> None:
    """Lưu lần lượt từng video của một lô (không song song, nghỉ giữa các video) để nền tảng không chặn. `workflow_id`: quy trình đã chọn cho lô
    (các phần còn thiếu của video Bilibili nhiều phần cũng vào quy trình đó)."""
    ahead = Lookahead()
    phan: list = []
    for n, (job_id, url, platform, key) in enumerate(todo):
        if n:
            time.sleep(CRAWL_PAUSE)
        nxt = todo[n + 1][1] if n + 1 < len(todo) else None
        _run_job(job_id, url, platform, key, prefetch=ahead.take(url),   # tác vụ đã bị huỷ thì _run_job tự thoát ngay
                 on_analyzed=lambda nxt=nxt: ahead.start(nxt))
        phan += [p["url"] for p in (_jobs.get(job_id) or {}).get("phan_khac") or [] if p["url"] not in phan]
    if phan:                                              # phần còn thiếu của video Bilibili nhiều phần: lô kế tiếp (start_batch bỏ link đã có / đang lưu)
        time.sleep(CRAWL_PAUSE)
        start_batch(phan, workflow_id=workflow_id, tu_dong=True)


def start_batch(urls: list, workflow_id: str | None = None, tu_dong: bool = False) -> list:
    """Nhận nhiều link trang video, lưu vào kho. Trả kết quả từng link: exists / started / error.
    Link đã có trong kho hoặc đang lưu thì không tải lại; link lỗi không chặn các link còn lại.
    `workflow_id` (đã kiểm ở route): video lưu MỚI được gán vào quy trình đó (`_gan_quy_trinh_da_chon`); video đã có trong Kho giữ nguyên (có thể đã
    được xử lý hay gán quy trình khác: chuyển bằng "Chuyển vào quy trình" ở Kho, nơi có cảnh báo).
    `tu_dong`: lô do máy tự xếp (các phần còn thiếu của video nhiều phần, link `?p=N`), KHÔNG phải người dùng dán: không coi là chọn riêng phần."""
    require_library()
    results, todo, seen = [], [], set()
    for raw in urls[:BATCH_MAX]:
        parts_ = (raw or "").strip().split(None, 1)            # "<link> <tiêu đề tuỳ chọn>"; tiêu đề chỉ dùng cho link tải trực tiếp
        url = parts_[0] if parts_ else ""
        title = parts_[1].strip() if len(parts_) > 1 else ""
        if not url or url in seen:
            continue
        seen.add(url)
        if len(url) > 2000:
            results.append({"url": url[:200], "status": "error", "error": "Link quá dài"})
            continue
        try:
            platform, key = _check_link(url)
        except HTTPException as e:
            results.append({"url": url, "status": "error", "error": str(e.detail)})
            continue
        chi_phan = not tu_dong and _chon_rieng_phan(url, platform)
        existing = find_by_key(key)
        if existing and chi_phan and existing.get("trung_noi_dung"):
            lib.delete_item(existing["id"])                # phần máy đã bỏ vì trùng nội dung: người dùng dán `?p=N` = vẫn muốn lấy
            existing = None
        if existing:
            results.append({"url": url, "status": "exists", "title": existing.get("title"), "item_id": existing["id"], "excluded": bool(existing.get("excluded")),
                            "trung_noi_dung": bool(existing.get("trung_noi_dung"))})
            continue
        extra = {**({"gan_quy_trinh": workflow_id} if workflow_id else {}), **({"chi_phan": True} if chi_phan else {})}
        job_id, reused = _new_job(url, platform, key, title, extra or None)
        if reused and workflow_id:
            with _jobs_lock:                               # link đang lưu dở (tác vụ cũ): mục tạo ra khi xong cũng vào quy trình vừa chọn
                if job_id in _jobs:
                    _jobs[job_id]["gan_quy_trinh"] = workflow_id
        if not reused:
            todo.append((job_id, url, platform, key))
        results.append({"url": url, "status": "started", "job_id": job_id, "platform": platform})
    if todo:
        threading.Thread(target=_run_batch, args=(todo, workflow_id), daemon=True).start()
    return results
