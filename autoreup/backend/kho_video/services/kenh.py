"""Lưu kênh/tác giả vào file JSON cục bộ và lấy danh sách video của kênh."""

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlencode, urlparse

from fastapi import HTTPException
import yt_dlp

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.tai_ve.services.nen_tang import tuy_chon_ytdlp, nhan_dien_nen_tang
from backend.database.luu_tru import doc_json, ghi_json


# ---------------------------------------------------------------------------
# Profile: lưu kênh/tác giả để theo dõi. Lưu vào file JSON cục bộ.
# last_checked_at và seen_ids là trường dành sẵn cho luồng theo dõi video mới sau này.
# ---------------------------------------------------------------------------
PROFILES_FILE = Path(
    os.environ.get("PROFILES_FILE")
    or THU_MUC_DU_LIEU / "profiles.json"
)

PROFILES_MAX = 200

PROFILE_VIDEOS_MAX = 24
PROFILE_OFFSET_MAX = 5000   # trần con trỏ khi "Xem thêm" (mỗi lô tối đa PROFILE_VIDEOS_MAX); chỉ để chặn giá trị vô lý

# Cách sắp xếp danh sách video của kênh: mới nhất, nhiều lượt xem, nhiều lượt lưu (chỉ Bilibili)
PROFILE_SORTS = ("new", "popular", "saved")
YEAR_SCAN_ROUNDS = 4       # số lần lấy danh sách thô tối đa trong MỘT yêu cầu khi đang lọc theo năm (giao diện gọi tiếp)
YEAR_SCAN_CHUNK = 30       # số video thô mỗi lần lấy khi lọc theo năm
MEMBERS_SCAN_ROUNDS = 3    # không lọc năm: số lần lấy tối đa trong MỘT yêu cầu để bù cho video hội viên trả phí bị bỏ qua (chưa đủ lô thì lấy tiếp)
YEAR_OLDER_STOP = 5        # thứ tự mới → cũ: gặp liền ngần này video cũ hơn năm cần tìm thì coi như đã qua (video ghim có thể lệch ngày)

PROFILE_LIST_UNSUPPORTED = {
    "Douyin": "Douyin chưa hỗ trợ xem video của kênh: yt-dlp không có extractor trang cá nhân Douyin.",
    "Facebook": "Facebook chưa hỗ trợ xem video của trang: yt-dlp không lấy được danh sách video.",
}

BILIBILI_PS = 30   # số video mỗi lần gọi API danh sách kênh Bilibili: chỉ cỡ này đã chạy được (ps lớn hơn và pn bị 412)

_profiles_lock = threading.Lock()

# TikTok thỉnh thoảng không trả được "secondary user ID" (lỗi chập chờn của trang hồ sơ). ID này
# cố định theo kênh nên nhớ lại sau lần thành công và dùng "tiktokuser:<id>" cho các lần sau.
_tiktok_sec_uids: dict = {}
_SEC_UID_RE = re.compile(r"^[\w.-]{20,200}$")
_LIST_ATTEMPTS = 3   # số lần thử cho TikTok khi trang hồ sơ không lấy được

# YouTube không có tham số sắp xếp theo lượt xem cho yt-dlp, nhưng mỗi kênh có sẵn playlist "Phổ biến" `UULP` + mã kênh
# bỏ hai chữ `UC` (đã đo 28/10/2026: xếp lượt xem giảm dần). Nhớ mã kênh theo link để khỏi hỏi lại.
_youtube_channel_ids: dict = {}
_CHANNEL_ID_RE = re.compile(r"^UC[\w-]{22}$")


def _load_profiles() -> list:
    data = doc_json(PROFILES_FILE, "file lưu trữ profile")
    return data if isinstance(data, list) else []


def _save_profiles(profiles: list) -> None:
    ghi_json(PROFILES_FILE, profiles, "file lưu trữ profile")


def normalize_profile_url(url: str) -> tuple:
    """Kiểm tra link là kênh/trang cá nhân của nền tảng hỗ trợ; trả (nền tảng, link chuẩn hoá)."""
    platform = nhan_dien_nen_tang(url)
    if not platform:
        raise HTTPException(400, "Link không thuộc nền tảng được hỗ trợ")
    path = urlparse(url).path.rstrip("/")
    host = (urlparse(url).hostname or "").lower()
    segs = [s for s in path.split("/") if s]
    canon = None
    if platform == "YouTube":
        if segs and segs[0].startswith("@"):
            canon = "https://www.youtube.com/" + segs[0]
        elif len(segs) >= 2 and segs[0] in ("channel", "c", "user"):
            canon = f"https://www.youtube.com/{segs[0]}/{segs[1]}"
    elif platform == "TikTok":
        if segs and segs[0].startswith("@") and "video" not in segs:
            canon = "https://www.tiktok.com/" + segs[0]
    elif platform == "Douyin":
        if len(segs) >= 2 and segs[0] == "user":
            canon = f"https://www.douyin.com/user/{segs[1]}"
    elif platform == "Bilibili":
        if host == "space.bilibili.com" and segs and segs[0].isdigit():
            canon = "https://space.bilibili.com/" + segs[0]
    elif platform == "Facebook":
        bad = ("videos", "reel", "watch", "share", "posts", "permalink.php")
        if segs and not any(s in bad for s in segs):
            canon = "https://www.facebook.com/" + "/".join(segs)
    if not canon:
        raise HTTPException(400, "Hãy dán link kênh/trang cá nhân, không phải link một video")
    return platform, canon


def resolve_video_channel(platform: str, url: str) -> dict:
    """Từ link MỘT video, tìm kênh/tác giả của nó. Trả {"name", "url" (link kênh đã chuẩn hoá), "title", "thumbnail"}.
    Link video đã qua detect_platform ở nơi gọi (whitelist); link kênh dựng ra cũng phải qua normalize_profile_url."""
    opts = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "cachedir": False,
        "ignore_no_formats_error": True,        # chỉ cần siêu dữ liệu, không cần file tải được
        **tuy_chon_ytdlp(platform),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        raise HTTPException(422, f"Không lấy được thông tin video để tìm kênh: {e}")
    if not isinstance(info, dict):
        raise HTTPException(422, "Không lấy được thông tin video để tìm kênh")

    uid = str(info.get("uploader_id") or "").strip()
    handle = str(info.get("uploader") or "").strip()
    candidates = [info.get("channel_url"), info.get("uploader_url")]
    if platform == "Bilibili" and uid.isdigit():
        candidates.append("https://space.bilibili.com/" + uid)
    elif platform == "TikTok" and handle and re.fullmatch(r"[\w.]{1,50}", handle):
        candidates.append("https://www.tiktok.com/@" + handle)
    elif platform == "Douyin" and uid:
        candidates.append("https://www.douyin.com/user/" + uid)
    for c in candidates:
        if not isinstance(c, str) or not c.startswith("http"):
            continue
        try:
            plat, canon = normalize_profile_url(c)
        except HTTPException:
            continue
        if plat != platform:
            continue
        name = (info.get("channel") or info.get("uploader") or info.get("creator") or "").strip()[:100]
        return {"name": name, "url": canon, "title": info.get("title"), "thumbnail": info.get("thumbnail")}
    raise HTTPException(422, "Không xác định được kênh của video này (nền tảng không cho biết người đăng).")


def _bilibili_profile_info(url: str) -> dict:
    """Tên và avatar của kênh Bilibili qua API công khai `web-interface/card` (nhẹ, không cần ký wbi). Dùng chung lớp
    bảo vệ 412 và bộ nhớ với Khám phá/danh sách kênh; avatar ít đổi nên nhớ 1 ngày. Lỗi thì trả dict rỗng."""
    from backend.tai_ve.services.kham_pha import _bilibili_json, bilibili_cached, bilibili_cookie

    mid = urlparse(url).path.strip("/").split("/")[0]
    if not mid.isdigit():
        return {}

    def fetch() -> dict:
        opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
        with yt_dlp.YoutubeDL(opts) as ydl:
            return _bilibili_json(
                ydl, "https://api.bilibili.com/x/web-interface/card?" + urlencode({"mid": mid, "photo": "false"}),
                bilibili_cookie(ydl, opts),
            )

    try:
        card = (bilibili_cached(("card", mid), fetch, ttl=86400).get("card") or {})
    except Exception:
        return {}
    face = str(card.get("face") or "")
    if face.startswith("http://"):
        face = "https://" + face[len("http://"):]
    return {"name": card.get("name"), "avatar": face if face.startswith("https://") else None}


def fetch_profile_info(platform: str, url: str) -> dict:
    """Lấy tên và ảnh đại diện của kênh nếu nền tảng cho phép; lỗi thì trả dict rỗng."""
    if platform == "Bilibili":
        return _bilibili_profile_info(url)
    if platform not in ("YouTube", "TikTok"):
        return {}
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "playlistend": 1,
        "cachedir": False,
        **tuy_chon_ytdlp(platform),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url + "/videos" if platform == "YouTube" else url, download=False)
    except Exception:
        return {}
    avatar = next(
        (t.get("url") for t in info.get("thumbnails") or [] if t.get("id") == "avatar_uncropped"),
        None,
    )
    return {
        "name": info.get("channel") or info.get("uploader") or info.get("title"),
        "avatar": avatar,
    }


def _list_bilibili_videos(profile: dict, limit: int, offset: int) -> list:
    """Video mới nhất của một kênh Bilibili qua API công khai `recArchivesByKeywords` (không cần ký wbi).

    API `space/arc/search` bị chặn 412 nếu không đăng nhập; endpoint này trả danh sách không cần cookie,
    chỉ cần `buvid` ẩn danh như bên Khám phá. Thử thực tế: `pn` (trang 2 trở đi) và `ps` lớn hơn 30 đều bị
    412 nên chỉ lấy đúng một lần BILIBILI_PS video mới nhất rồi cắt đoạn cần dùng (offset từ 30 trở đi trả
    rỗng). Gọi dồn dập sẽ bị Bilibili tạm chặn vài chục phút.
    """
    # nhập muộn: dùng chung cách gọi, bộ nhớ đệm và chế độ nghỉ sau 412 với Khám phá
    from backend.tai_ve.services.kham_pha import BILIBILI_LIST_TTL, _bilibili_json, bilibili_cached, bilibili_cookie, bilibili_take_stale

    mid = urlparse(profile["url"]).path.strip("/").split("/")[0]
    if not mid.isdigit():
        raise RuntimeError("Link kênh Bilibili không hợp lệ")

    def fetch() -> dict:
        opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
        query = urlencode({"mid": mid, "keywords": "", "ps": BILIBILI_PS})
        with yt_dlp.YoutubeDL(opts) as ydl:
            return _bilibili_json(
                ydl, "https://api.bilibili.com/x/series/recArchivesByKeywords?" + query, bilibili_cookie(ydl, opts)
            )

    # Một lần gọi lấy trọn 30 video mới nhất: mở lại kênh, "Xem thêm" và crawl chỉ cắt từ bản đã nhớ
    data = bilibili_cached(("archives", mid), fetch, ttl=BILIBILI_LIST_TTL)
    stale_at = bilibili_take_stale()   # Bilibili đang chặn: đây là bản nhớ cũ, giao diện báo cho người dùng
    items = []
    for a in (data.get("archives") or [])[offset:offset + limit]:
        bvid = a.get("bvid")
        if not bvid:
            continue
        pic = str(a.get("pic") or "")
        items.append({
            "id": bvid,
            "title": a.get("title"),
            "thumbnail": ("https://" + pic[len("http://"):]) if pic.startswith("http://") else (pic or None),
            "duration": a.get("duration") if isinstance(a.get("duration"), int) else None,
            "view_count": (a.get("stat") or {}).get("view"),
            "published": a.get("pubdate") if isinstance(a.get("pubdate"), int) else None,
            "channel": profile["name"],
            "channel_url": profile["url"],
            "url": f"https://www.bilibili.com/video/{bvid}",
            **({"stale_at": stale_at} if stale_at else {}),
        })
    return items


def _published(e: dict) -> int | None:
    """Thời điểm đăng (epoch) của một mục yt-dlp nếu nền tảng cho biết; YouTube không cho ở danh sách phẳng."""
    ts = e.get("timestamp")
    if isinstance(ts, (int, float)) and not isinstance(ts, bool):
        return int(ts)
    day = str(e.get("upload_date") or "")
    if re.fullmatch(r"\d{8}", day):
        try:
            return int(datetime.strptime(day, "%Y%m%d").replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            return None
    return None


def _youtube_popular_target(url: str, opts: dict) -> str:
    """Link playlist "Phổ biến" của kênh YouTube. Link `/channel/UC...` có sẵn mã; link `@tên` thì hỏi yt-dlp một lần."""
    cid = _youtube_channel_ids.get(url)
    if not cid:
        found = re.search(r"/channel/(UC[\w-]{22})(?:/|$)", url)
        cid = found.group(1) if found else ""
    if not cid:
        with yt_dlp.YoutubeDL({**opts, "playlist_items": "1"}) as ydl:
            cid = str((ydl.extract_info(url + "/videos", download=False) or {}).get("channel_id") or "")
    if not _CHANNEL_ID_RE.match(cid):
        raise RuntimeError("Không xác định được mã kênh YouTube")
    _youtube_channel_ids[url] = cid
    return "https://www.youtube.com/playlist?list=UULP" + cid[2:]


def _list_ytdlp(profile: dict, limit: int, offset: int, popular: bool = False) -> tuple:
    """Video của kênh YouTube/TikTok bằng yt-dlp. Trả `(items, đúng_cách_xếp)`: mặc định mới nhất trước; `popular` thì
    dùng playlist "Phổ biến" của YouTube. `đúng_cách_xếp` là False khi xin `popular` mà không làm được (TikTok không
    có thứ tự theo lượt xem; kênh YouTube không có playlist Phổ biến): khi đó danh sách vẫn là mới nhất trước."""
    platform = profile["platform"]
    url = profile["url"]
    opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True,
        "playlist_items": f"{offset + 1}-{offset + limit}",   # đánh số từ 1
        "cachedir": False,
        **tuy_chon_ytdlp(platform),
    }
    target = url + "/videos" if platform == "YouTube" else url
    sec_uid = _tiktok_sec_uids.get(url) if platform == "TikTok" else None
    if sec_uid:
        target = "tiktokuser:" + sec_uid
    popular_target = None
    if popular and platform == "YouTube":
        try:
            popular_target = target = _youtube_popular_target(url, opts)
        except Exception:
            pass                       # không dựng được thì rơi về mới nhất
    ordered = not popular or popular_target is not None
    attempts = _LIST_ATTEMPTS if platform == "TikTok" else (2 if popular_target else 1)
    for n in range(attempts):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(target, download=False)
            break
        except yt_dlp.utils.DownloadError:
            if popular_target:         # playlist Phổ biến không dùng được (kênh nhỏ...): rơi về mới nhất
                popular_target, target, ordered = None, url + "/videos", False
                continue
            if sec_uid:   # ID đã nhớ không dùng được nữa: bỏ đi, thử lại bằng link kênh
                _tiktok_sec_uids.pop(url, None)
                sec_uid, target = None, url
            if n == attempts - 1:
                raise
            time.sleep(1.5)

    handle = ""
    if platform == "TikTok":
        found = str(info.get("id") or "")
        if _SEC_UID_RE.match(found):   # id của danh sách chính là secUid
            _tiktok_sec_uids[url] = found
            handle = urlparse(url).path.strip("/").lstrip("@")

    items = []
    for e in info.get("entries") or []:
        vid, link = e.get("id"), e.get("url") or e.get("webpage_url")
        if not vid or not link:
            continue
        if handle and sec_uid:   # tiktokuser:<secUid> dựng link theo secUid; đổi lại thành tên kênh
            link = link.replace("/@" + sec_uid + "/", "/@" + handle + "/")
        if platform == "YouTube":
            thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        else:
            thumb = next((t.get("url") for t in e.get("thumbnails") or [] if t.get("url")), None)
        items.append({
            "id": vid,
            "title": e.get("title"),
            "thumbnail": thumb,
            "duration": e.get("duration"),
            "view_count": e.get("view_count"),
            "published": _published(e),
            "channel": profile["name"],
            "channel_url": url,
            "url": link,
            # yt-dlp tự đánh dấu video chỉ dành cho hội viên trả phí của kênh ngay trong danh sách phẳng; chỉ thêm khoá khi đúng để giữ nguyên dạng mục cũ
            **({"members_only": True} if e.get("availability") == "subscriber_only" else {}),
        })
    return items, ordered


def video_theo_con_tro(profile: dict, limit: int, con_tro: int = 0) -> tuple:
    """Video của kênh từ MỚI tới CŨ bắt đầu ở `con_tro`, đi được HẾT kênh (Bilibili qua API wbi `space/wbi/arc/search` như giao diện
    Kênh đã lưu, không bị giới hạn 30 video mới nhất như `list_profile_videos`). Dùng cho việc lấy thêm video CŨ của tầng Lưu trữ
    (người dùng chọn dùng API wbi 20/11/2026). Trả `([(video, con_tro_sau_no)], het)`; con trỏ cùng nghĩa với `browse_profile_videos`
    (Bilibili: trang * 30 + vị trí; YouTube/TikTok: số video đã đi qua)."""
    ghi = {"stale": None, "total": None, "xep_dung": True}
    lay = _lay_bilibili(profile, "new", ghi) if profile["platform"] == "Bilibili" else _lay_ytdlp(profile, "new", ghi)
    return lay(max(0, int(con_tro)), max(1, int(limit)))


def list_profile_videos(profile: dict, limit: int, offset: int = 0) -> list:
    """Video MỚI NHẤT của kênh (crawl và Lịch dùng). Giao diện Kênh đã lưu dùng `browse_profile_videos`."""
    if profile["platform"] == "Bilibili":
        return _list_bilibili_videos(profile, limit, offset)
    return _list_ytdlp(profile, limit, offset)[0]


def _lay_bilibili(profile: dict, sort: str, ghi: dict):
    """Hàm lấy video thô cho Bilibili: `lay(con_tro, n)` trả `([(video, con_tro_sau_no)], het)`. Con trỏ là
    `trang * PAGE_SIZE + vị trí trong trang` (không phải số video đã có, vì API có thể bỏ bớt mục không phải video)."""
    from backend.tai_ve.services.video_kenh_bilibili import PAGE_SIZE, trang_video   # nhập muộn như `_list_bilibili_videos`

    mid = urlparse(profile["url"]).path.strip("/").split("/")[0]
    if not mid.isdigit():
        raise RuntimeError("Link kênh Bilibili không hợp lệ")

    def lay(con_tro: int, n: int) -> tuple:
        out = []
        while len(out) < n:
            so_trang, le = divmod(con_tro, PAGE_SIZE)
            trang, cu = trang_video(mid, sort, so_trang + 1)
            if cu:
                ghi["stale"] = min(ghi["stale"] or cu, cu)
            ghi["total"] = trang["total"]
            muc = trang["items"]
            # Không có tổng số thì chỉ biết hết khi gặp trang thiếu
            het_trang = (so_trang + 1) * PAGE_SIZE >= trang["total"] if trang["total"] else len(muc) < PAGE_SIZE
            if le >= len(muc):                       # trang này đã đọc hết (hoặc rỗng): sang trang kế
                if het_trang or not muc:
                    return out, True
                con_tro = (so_trang + 1) * PAGE_SIZE
                continue
            for i in range(le, min(len(muc), le + n - len(out))):
                con_tro = (so_trang + 1) * PAGE_SIZE if i == len(muc) - 1 else so_trang * PAGE_SIZE + i + 1
                out.append(({**muc[i], "channel": profile["name"], "channel_url": profile["url"]}, con_tro))
            if con_tro >= (so_trang + 1) * PAGE_SIZE and het_trang:
                return out, True
        return out, False

    return lay


def _lay_ytdlp(profile: dict, sort: str, ghi: dict):
    """Hàm lấy video thô cho YouTube/TikTok: cùng dạng với `_lay_bilibili`, con trỏ là số video đã đi qua."""
    def lay(con_tro: int, n: int) -> tuple:
        items, ordered = _list_ytdlp(profile, n, con_tro, popular=sort == "popular")
        ghi["xep_dung"] = ordered
        return [(item, con_tro + i + 1) for i, item in enumerate(items)], len(items) < n

    return lay


def _nam(ts) -> int:
    """Năm (giờ máy) của một thời điểm epoch; 0 nếu không có."""
    try:
        return datetime.fromtimestamp(ts).year
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


def browse_profile_videos(profile: dict, limit: int, offset: int = 0, sort: str = "new", year: int = 0) -> dict:
    """Một lô video của kênh theo cách sắp xếp (`PROFILE_SORTS`) và năm đăng (0 = mọi năm). `offset` là CON TRỎ do lần
    trước trả về (`next_offset`), không phải số video. Lọc theo năm thì quét tới `YEAR_SCAN_ROUNDS` lần lấy thô trong
    một yêu cầu; chưa đủ `limit` mà còn video thì trả những gì có kèm `has_more` để giao diện gọi tiếp.

    Trả `{items, next_offset, has_more, total, server_sort, can_year, stale_at}`: `server_sort` False khi nền tảng không
    sắp xếp theo cách đó được (giao diện tự xếp các video đã tải); `can_year` False khi nền tảng không cho biết ngày đăng."""
    platform = profile["platform"]
    sort = sort if sort in PROFILE_SORTS else "new"
    if sort == "saved" and platform != "Bilibili":
        raise HTTPException(400, "Sắp xếp theo lượt lưu chỉ có ở Bilibili")
    ghi = {"stale": None, "total": None, "xep_dung": True}
    lay = _lay_bilibili(profile, sort, ghi) if platform == "Bilibili" else _lay_ytdlp(profile, sort, ghi)

    items, con_tro, het = [], offset, False
    co_ngay = platform == "Bilibili"
    cu_lien = 0                                      # số video liền nhau cũ hơn năm cần tìm (thứ tự mới → cũ)
    hoi_vien = 0                                     # video chỉ dành cho hội viên trả phí đã bỏ qua trong yêu cầu này
    for _ in range(YEAR_SCAN_ROUNDS if year else MEMBERS_SCAN_ROUNDS):
        chunk, het = lay(con_tro, YEAR_SCAN_CHUNK if year else limit - len(items))
        if not chunk:
            het = True
        co_ngay = co_ngay or any(item.get("published") for item, _ in chunk)
        if year and chunk and not co_ngay:
            raise HTTPException(400, "Nền tảng này không cho biết ngày đăng video nên chưa lọc theo năm được")
        for i, (item, sau) in enumerate(chunk):
            con_tro = sau                            # con trỏ vẫn đi qua video bị bỏ qua: bỏ hẳn khỏi danh sách thô sẽ làm lệch phân trang
            if item.get("members_only"):
                hoi_vien += 1
                continue
            if year:
                y = _nam(item.get("published"))
                cu_lien = cu_lien + 1 if sort == "new" and y and y < year else 0
                if cu_lien >= YEAR_OLDER_STOP:
                    het = True
                    break
                if y != year:
                    continue
            items.append(item)
            if len(items) >= limit:
                if i < len(chunk) - 1:
                    het = False                      # còn video trong lô này chưa duyệt tới
                break
        if het or len(items) >= limit:
            break
    return {
        "items": items,
        "next_offset": con_tro,
        "has_more": not het,
        "total": ghi["total"],
        "server_sort": ghi["xep_dung"],
        "can_year": co_ngay,
        "stale_at": ghi["stale"],
        "skipped_members": hoi_vien,
    }
