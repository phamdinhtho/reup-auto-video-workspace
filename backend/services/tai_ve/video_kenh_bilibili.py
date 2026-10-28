"""Danh sách video của một kênh Bilibili qua API `space/wbi/arc/search` (có ký wbi): sắp xếp theo mới nhất, lượt xem
hoặc lượt lưu và phân trang tới hết kênh. `recArchivesByKeywords` (dùng cho crawl) chỉ cho 30 video mới nhất.

Đã đo (28/10/2026, không đăng nhập): trang 1 và 2 của `order=click` đều qua, `page.count` = tổng số video của kênh
(525 với kênh thử). Mọi lời gọi đi qua `_bilibili_json` nên có giãn cách, nghỉ sau 412 và (nếu có) cookie đăng nhập.
Tự ký wbi thay vì gọi hàm nội bộ của yt-dlp vì repo tự nâng cấp yt-dlp mỗi ngày."""

import base64
import hashlib
import math
import random
import string
import time
from urllib.parse import urlencode

import yt_dlp

from backend.services.tai_ve.kham_pha import (
    BILIBILI_LIST_TTL, BILIBILI_STALE_MAX, BilibiliBlocked, _bilibili_json, _duration_seconds, bilibili_cookie,
)
from backend.services.tai_ve.nen_tang import tuy_chon_ytdlp

PAGE_SIZE = 30                                   # API chỉ nhận ps = 30 (đã dùng ổn định)
ORDERS = {"new": "pubdate", "popular": "click", "saved": "stow"}   # cách sắp xếp của giao diện -> tham số `order`
WBI_TTL = 3600                                   # giây: khoá ký wbi đổi theo ngày, nhớ 1 giờ cho đỡ gọi `nav`
PAGE_CACHE_MAX = 160                             # số trang nhớ trong bộ nhớ (kênh 525 video có 18 trang mỗi cách xếp)

# Bảng trộn khoá của web Bilibili (getMixinKey), trùng với bảng trong yt-dlp
_MIXIN_TAB = (
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41,
    13, 37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34,
    44, 52,
)

_wbi_key = {"key": "", "at": 0.0}
_pages: dict = {}   # (mid, order, pn) -> (thời điểm nhớ, trang); chỉ trong bộ nhớ, không ghi ra đĩa


def khoa_tron(img_key: str, sub_key: str) -> str:
    """Khoá ký 32 ký tự từ hai đoạn tên file trong `wbi_img` của API `nav`."""
    lookup = img_key + sub_key
    return "".join(lookup[i] for i in _MIXIN_TAB)[:32]


def ky_wbi(params: dict, khoa: str, now: int | None = None) -> dict:
    """Thêm `wts` và `w_rid` (md5 của chuỗi truy vấn đã sắp xếp nối với khoá trộn) vào tham số của một lời gọi."""
    chung = {**params, "wts": int(time.time() if now is None else now)}
    chung = {k: "".join(c for c in str(v) if c not in "!'()*") for k, v in sorted(chung.items())}
    chung["w_rid"] = hashlib.md5((urlencode(chung) + khoa).encode()).hexdigest()
    return chung


def _dm_params() -> dict:
    """Các tham số `dm_img_*` mà API này đòi (trang web gửi kèm dữ liệu thiết bị rỗng); thiếu thì có lúc bị từ chối."""
    def chuoi(a: int, b: int) -> str:
        return base64.b64encode("".join(random.choices(string.printable, k=random.randint(a, b))).encode())[:-2].decode()

    rong, cao = random.choice(((1920, 1080), (1366, 768), (1536, 864), (1280, 720), (2560, 1440)))
    r1, r2 = math.floor(114 * random.random()), math.floor(514 * random.random())
    cuon = random.randint(0, 100)
    return {
        "dm_img_list": "[]",
        "dm_img_str": chuoi(16, 64),
        "dm_cover_img_str": chuoi(32, 128),
        "dm_img_inter": '{"ds":[],"wh":[%d,%d,%d],"of":[%d,%d,%d]}' % (
            2 * rong + 2 * cao + 3 * r1, 4 * rong - cao + r1, r1, 3 * cuon + r2, 4 * cuon + 2 * r2, r2),
    }


def _khoa_wbi(ydl, cookie: str) -> str:
    if _wbi_key["key"] and time.time() - _wbi_key["at"] < WBI_TTL:
        return _wbi_key["key"]
    d = _bilibili_json(ydl, "https://api.bilibili.com/x/web-interface/nav", cookie, chap_nhan=(0, -101))
    anh = d.get("wbi_img") or {}
    phan = [str(anh.get(k) or "").rpartition("/")[2].partition(".")[0] for k in ("img_url", "sub_url")]
    if not all(phan):
        raise RuntimeError("Bilibili không trả khoá ký wbi")
    _wbi_key.update(key=khoa_tron(*phan), at=time.time())
    return _wbi_key["key"]


def _https(url) -> str | None:
    url = str(url or "")
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("http://"):
        return "https://" + url[len("http://"):]
    return url or None


def _muc(v: dict) -> dict | None:
    bvid = v.get("bvid")
    if not bvid:
        return None                                  # mục không phải video (hợp tập ẩn...)
    play = v.get("play")
    return {
        "id": bvid,
        "title": v.get("title"),
        "thumbnail": _https(v.get("pic")),
        "duration": _duration_seconds(v.get("length")),
        "view_count": play if isinstance(play, int) else None,   # kênh ẩn lượt xem thì API trả "--"
        "published": v.get("created") if isinstance(v.get("created"), int) else None,
        "url": f"https://www.bilibili.com/video/{bvid}",
    }


def _lay_trang(mid: str, order: str, pn: int) -> dict:
    opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
    with yt_dlp.YoutubeDL(opts) as ydl:
        cookie = bilibili_cookie(ydl, opts)
        query = {
            "keyword": "", "mid": mid, "order": order, "order_avoided": "true", "platform": "web", "pn": pn,
            "ps": PAGE_SIZE, "tid": 0, "web_location": "333.1387", "special_type": "", "index": 0, **_dm_params(),
        }
        signed = ky_wbi(query, _khoa_wbi(ydl, cookie))
        data = _bilibili_json(ydl, "https://api.bilibili.com/x/space/wbi/arc/search?" + urlencode(signed), cookie)
    items = [m for m in ((_muc(v) for v in ((data.get("list") or {}).get("vlist") or []))) if m]
    return {"items": items, "total": int((data.get("page") or {}).get("count") or 0)}


def trang_video(mid: str, sap_xep: str, so_trang: int) -> tuple:
    """Trang `so_trang` (từ 1, ≤ PAGE_SIZE video) của kênh `mid`. Trả `(trang, stale_at)`: trang = `{"items", "total"}`;
    `stale_at` là thời điểm của bản nhớ cũ khi Bilibili đang chặn (None nếu dữ liệu mới). Nhớ BILIBILI_LIST_TTL."""
    order = ORDERS[sap_xep]
    key = (mid, order, so_trang)
    now = time.time()
    hit = _pages.get(key)
    if hit and now - hit[0] < BILIBILI_LIST_TTL:
        return hit[1], None
    try:
        trang = _lay_trang(mid, order, so_trang)
    except BilibiliBlocked:
        if hit and now - hit[0] < BILIBILI_STALE_MAX:
            return hit[1], hit[0]                    # đang bị chặn: dùng bản cũ thay vì báo lỗi
        raise
    if key not in _pages and len(_pages) >= PAGE_CACHE_MAX:
        _pages.pop(next(iter(_pages)), None)         # bỏ trang nhớ lâu nhất
    _pages[key] = (now, trang)
    return trang, None
