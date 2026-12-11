"""Kho: crawl, lưu lần lượt các video của một kênh đã lưu vào kho (dùng lại cơ chế lưu của library_save.py).

Chỉ nhận hồ sơ kênh đã lưu (do routes/workflows/schedule truyền vào sau khi kiểm tra), không nhận URL. Mỗi kênh một lần
chạy; lưu tuần tự từng video, nghỉ CRAWL_PAUSE giữa các video, dừng sau CRAWL_STOP_AFTER lỗi liên tiếp.
"""

import threading
import time

from fastapi import HTTPException

from backend.kho_video.services import kho as _kho
from backend.kho_video.services.kho import ACTIVE_STATUSES, _jobs, cancel_job, find_by_key, list_items, require_library, tag_profile
from backend.kho_video.services.luu_vao_kho import CRAWL_PAUSE, LOI_TRUNG_NOI_DUNG, Lookahead, _check_link, _new_job, _run_job, phan_con_thieu
from backend.tai_ve.services.phan_tich_video import LOI_CHI_NGUOI_UNG_HO, LOI_CHI_THANH_VIEN
from backend.database.luu_tru import tao_ma_moi


CRAWL_MAX = 200               # tối đa video mỗi lần crawl
CRAWL_OFFSET_MAX = 5000       # vị trí bắt đầu tối đa khi "lấy thêm" video cũ hơn
CRAWL_STOP_AFTER = 5          # dừng khi có từng này video lỗi liên tiếp (thường là nền tảng chặn hoặc không có file gộp)
_crawls: dict = {}            # crawl_id -> trạng thái
_crawls_lock = threading.Lock()
_CRAWL_ACTIVE = ("listing", "running")


def _crawl_public(c: dict) -> dict:
    keys = ("id", "profile_id", "name", "platform", "limit", "offset", "status", "total", "done", "saved", "skipped",
            "failed", "current", "error", "errors", "log", "created")
    out = {k: c[k] for k in keys if k != "log"}
    out["cu"], out["het"] = bool(c.get("cu")), bool(c.get("het"))    # lấy video cũ (tầng Lưu trữ "tự lấy thêm"); đã quét tới cuối kênh
    out["log"] = c.get("log") or []        # trạng thái dựng bởi mã cũ/test có thể chưa có nhật ký
    out["finished_at"] = c.get("finished_at")   # None khi còn chạy
    return out


LOG_MAX = 200


def _log(c: dict, title: str, status: str, error: str | None = None) -> None:
    """Thêm một dòng vào nhật ký kết quả của lần crawl (saved | skipped | failed), giữ tối đa LOG_MAX dòng gần nhất."""
    c.setdefault("log", []).append({"title": (title or "")[:200], "status": status, "error": (error or "")[:300] or None, "at": time.time()})
    if len(c["log"]) > LOG_MAX:
        del c["log"][: len(c["log"]) - LOG_MAX]


def _next_to_save(videos: list, after: int) -> str | None:
    """Link của video kế tiếp thật sự sẽ được lưu (hợp lệ và chưa có trong Kho) để phân tích trước; None nếu hết."""
    for v in videos[after + 1:]:
        url = v.get("url") or ""
        if v.get("members_only"):                    # sẽ bị bỏ qua nên không phân tích trước
            continue
        try:
            _, key = _check_link(url)
        except HTTPException:
            continue
        if not find_by_key(key):
            return url
    return None


def _phan_thieu_cua_kenh(profile: dict) -> list:
    """Các phần còn thiếu (dạng mục danh sách, `_phan`) của mọi video Bilibili nhiều phần đã có trong Kho của kênh này, theo thứ tự lưu. Lỗi khi hỏi
    danh sách phần thì bỏ qua video đó (lượt sau thử lại)."""
    if profile.get("platform") != "Bilibili":
        return []
    ra, da_co = [], set()
    for m in sorted((m for m in list_items() if m.get("profile_id") == profile["id"]), key=lambda m: m.get("added_at") or ""):
        try:
            for p in phan_con_thieu(m, hoi_bilibili=True):
                if p["url"] not in da_co:
                    da_co.add(p["url"])
                    ra.append({"url": p["url"], "title": p["title"], "_phan": True})
        except Exception:
            continue
    return ra


def _run_crawl(crawl_id: str, profile: dict) -> None:
    from backend.kho_video.services.kenh import list_profile_videos, video_theo_con_tro   # nhập muộn: tránh phụ thuộc vòng

    c = _crawls[crawl_id]
    videos = None
    con_tro: list = []                                    # đường lấy video cũ: con trỏ ngay sau từng video (mốc "đã quét tới")
    try:
        if c.get("cu"):                                   # đi từ con trỏ xuống video cũ hơn, hết kênh thì `het`
            cap, c["het"] = video_theo_con_tro(profile, c["limit"], c["offset"])
            videos, con_tro = [v for v, _ in cap], [ct for _, ct in cap]
        else:
            videos = list_profile_videos(profile, c["limit"], c["offset"])
        if c["cancel"]:
            c["status"] = "cancelled"
            return
        c["total"] = len(videos)
        c["status"] = "running"
        # Hàng lưu = phần còn thiếu của các video Bilibili nhiều phần của kênh (lượt trước chưa lưu hết, hoặc lưu trước khi có tính năng này) rồi tới
        # danh sách kênh; lưu xong một phần thì chèn các phần còn thiếu ngay sau nó. `videos` vẫn là danh sách kênh (mốc "đã quét tới" chỉ tính nó).
        hang = _phan_thieu_cua_kenh(profile) + list(videos)
        da_xep = {v.get("url") for v in hang}

        def them_phan(i: int, phan: list | None) -> None:
            moi = [{"url": p["url"], "title": p["title"], "_phan": True} for p in phan or [] if p["url"] not in da_xep]
            da_xep.update(p["url"] for p in moi)
            hang[i + 1:i + 1] = moi

        if not hang:
            c["status"] = "done"
            return
        streak = 0
        ahead = Lookahead()
        for i, v in enumerate(hang):
            la_phan = bool(v.get("_phan"))                  # phần thêm, không phải một mục của danh sách kênh: không cộng vào `done`
            if c["cancel"]:
                c["status"] = "cancelled"
                return
            url, title = v.get("url") or "", v.get("title") or ""
            if la_phan and not c.get("toi_da_luu") and c.get("phan_luu", 0) >= c["limit"]:
                continue                                  # không có giới hạn tồn Kho: mỗi lượt lưu thêm tối đa `limit` phần, lượt sau bù tiếp
            c["current"] = title or url
            if v.get("members_only"):                       # chỉ dành cho hội viên trả phí của kênh: bỏ qua, không gọi yt-dlp và không phải lỗi
                c["skipped"] += 1
                _log(c, title, "skipped", LOI_CHI_THANH_VIEN)
                c["done"] += int(not la_phan)
                continue
            try:
                platform, key = _check_link(url)
            except HTTPException as e:
                c["failed"] += 1
                c["errors"].append({"title": title, "error": str(e.detail)})
                _log(c, title, "failed", str(e.detail))
                c["done"] += int(not la_phan)
                continue
            existing = find_by_key(key)
            if existing:
                if not existing.get("profile_id"):
                    tag_profile(existing["id"], profile["id"])   # video đã có từ trước: gắn thêm kênh để quy trình theo lịch lọc theo kênh
                c["skipped"] += 1
                _log(c, title, "skipped", "Trùng nội dung với phần đã có trong Kho, không lưu" if existing.get("trung_noi_dung")
                     else "Đã loại bỏ, không lưu lại" if existing.get("excluded") else None)   # video người dùng loại bỏ: lịch không bao giờ lưu lại
                c["done"] += int(not la_phan)
                if not la_phan:
                    them_phan(i, phan_con_thieu(existing, hoi_bilibili=True))   # video nhiều phần đã có phần này: lưu tiếp các phần còn thiếu
                continue
            het = _kho.thieu_cho(_kho.O_DIA_LAY_TOI_THIEU)
            if het:                                         # ổ gần đầy: dừng trước video kế tiếp (video đã lưu giữ nguyên), không tính là lỗi
                c["o_dia_day"] = f"{het}: dừng lấy video để không làm đầy ổ."
                _log(c, title, "skipped", c["o_dia_day"])
                break
            job_id, reused = _new_job(url, platform, key)
            c["job_id"] = job_id
            if not reused:
                nxt = _next_to_save(hang, i)
                _run_job(job_id, url, platform, key, profile["id"],   # chạy ngay trong luồng crawl: lần lượt từng video
                         prefetch=ahead.take(url), on_analyzed=lambda nxt=nxt: ahead.start(nxt))
            else:                                           # đang được lưu ở nơi khác: chờ xong
                while _jobs.get(job_id, {}).get("status") in ACTIVE_STATUSES and not c["cancel"]:
                    time.sleep(1)
            st = _jobs.get(job_id, {})
            c["done"] += int(not la_phan)
            if st.get("status") == "done":
                c["saved"] += 1
                if la_phan:
                    c["phan_luu"] = c.get("phan_luu", 0) + 1
                _log(c, title, "saved")
                streak = 0
                them_phan(i, st.get("phan_khac"))           # video Bilibili nhiều phần: các phần còn thiếu lưu ngay sau, cùng giới hạn của lượt
                if c.get("toi_da_luu") and c["saved"] >= c["toi_da_luu"]:
                    break                                 # đã lưu đủ số video cần (lấy thêm video cũ): không tải thêm
            elif st.get("status") == "cancelled":
                c["status"] = "cancelled"
                return
            else:
                err = st.get("error")
                if (err or "").startswith((LOI_CHI_THANH_VIEN, LOI_CHI_NGUOI_UNG_HO, LOI_TRUNG_NOI_DUNG)):   # hội viên YouTube / người ủng hộ Bilibili / phần
                    c["skipped"] += 1                                                                     # trùng nội dung: phân tích mới biết; bỏ qua, không tính lỗi
                    _log(c, title, "skipped", err)
                    them_phan(i, st.get("phan_khac"))     # phần trùng của video tổng hợp đăng lại: các phần MỚI của nó vẫn lưu ngay sau
                else:
                    c["failed"] += 1
                    streak += 1
                    _log(c, title, "failed", err or "Không lưu được")
                    if len(c["errors"]) < 20:
                        c["errors"].append({"title": title, "error": err or "Không lưu được"})
                    if streak >= CRAWL_STOP_AFTER:
                        c["error"] = (
                            f"Dừng sau {CRAWL_STOP_AFTER} video lỗi liên tiếp. Lỗi gần nhất: "
                            f"{(err or '')[:200]}"
                        )
                        c["status"] = "error"
                        return
            time.sleep(CRAWL_PAUSE)
        c["status"] = "done"
    except HTTPException as e:
        c["status"], c["error"] = "error", str(e.detail)
    except Exception as e:
        c["status"], c["error"] = "error", f"Không lấy được danh sách video của kênh: {str(e)[:200]}"
    finally:
        c["current"] = None
        c["job_id"] = None
        c["finished_at"] = time.time()
        listed = len(videos) if videos is not None else None
        if c.get("cu"):                                   # mốc theo con trỏ của danh sách đi hết kênh
            if listed is not None:
                _remember_crawl_progress(profile["id"], c["offset"], con_tro[c["done"] - 1] if c["done"] else c["offset"],
                                         exhausted=bool(c.get("het")) and c["done"] == listed and c["status"] == "done")
        else:
            _remember_crawl_progress(
                profile["id"], c["offset"], c["offset"] + c["done"] if listed else 0,
                exhausted=listed is not None and listed < c["limit"] and c["status"] == "done",
            )


def _remember_crawl_progress(profile_id: str, offset: int, reached: int, exhausted: bool) -> None:
    """Ghi vào kênh đã lưu đã quét đến video thứ mấy (`crawled_to`) để "Lấy thêm" tiếp từ đó.
    `crawl_complete` chỉ bật khi quét liền mạch từ mốc cũ mà danh sách hết (không phải nhảy cóc tới vị trí quá cuối)."""
    from backend.kho_video.services.kenh import _load_profiles, _profiles_lock, _save_profiles   # nhập muộn: tránh phụ thuộc vòng

    try:
        with _profiles_lock:
            profiles = _load_profiles()
            p = next((x for x in profiles if x.get("id") == profile_id), None)
            if not p:
                return
            prev = int(p.get("crawled_to") or 0)
            contiguous = offset <= prev
            p["crawled_to"] = max(prev, reached)
            p["crawled_at"] = time.time()                 # lần lấy video gần nhất, hiện ở danh sách Kênh đã lưu
            if exhausted and contiguous:
                p["crawl_complete"] = True
            elif not exhausted and reached > prev:
                p["crawl_complete"] = False             # còn video cũ hơn chưa quét
            _save_profiles(profiles)
    except Exception:
        pass                                              # chỉ là gợi ý cho giao diện, không làm hỏng tác vụ


def start_crawl(profile: dict, limit: int, offset: int = 0, cu: bool = False, toi_da_luu: int = 0) -> dict:
    """Lưu các video mới nhất của một kênh đã lưu vào kho (tuần tự, bỏ qua video đã có). Mỗi kênh một lần chạy.
    `cu`: đi từ con trỏ `offset` xuống video CŨ hơn bằng danh sách đi hết kênh (`kenh.video_theo_con_tro`, Bilibili qua API wbi);
    `toi_da_luu` > 0: dừng ngay khi đã lưu đủ chừng ấy video (không tải hết `limit` video)."""
    require_library()
    limit = max(1, min(int(limit), CRAWL_MAX))
    offset = max(0, min(int(offset), CRAWL_OFFSET_MAX))
    with _crawls_lock:
        for c in _crawls.values():
            if c["profile_id"] == profile["id"] and c["status"] in _CRAWL_ACTIVE:
                return _crawl_public(c)
        crawl_id = tao_ma_moi()
        _crawls[crawl_id] = c = {
            "id": crawl_id, "profile_id": profile["id"], "name": profile.get("name") or "", "platform": profile["platform"],
            "limit": limit, "offset": offset, "status": "listing", "total": 0, "done": 0, "saved": 0, "skipped": 0, "failed": 0,
            "current": None, "error": None, "errors": [], "log": [], "cancel": False, "job_id": None, "created": time.time(),
            "cu": bool(cu), "toi_da_luu": max(0, int(toi_da_luu or 0)), "het": False,
        }
        while len(_crawls) > 20:
            old = next((k for k, v in _crawls.items() if v["status"] not in _CRAWL_ACTIVE), None)
            if old is None:
                break
            del _crawls[old]
    threading.Thread(target=_run_crawl, args=(crawl_id, dict(profile)), daemon=True).start()
    return _crawl_public(c)


def crawl_state(crawl_id: str) -> dict | None:
    c = _crawls.get(crawl_id)
    return _crawl_public(c) if c else None


def list_crawls() -> list:
    return sorted((_crawl_public(c) for c in _crawls.values()), key=lambda c: c["created"], reverse=True)


def cancel_crawl(crawl_id: str) -> bool:
    c = _crawls.get(crawl_id)
    if not c:
        return False
    c["cancel"] = True
    if c.get("job_id"):
        cancel_job(c["job_id"])                             # dừng cả video đang tải dở
    return True
