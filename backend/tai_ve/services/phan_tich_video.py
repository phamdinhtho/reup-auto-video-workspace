"""Phân tích một link video bằng yt-dlp: độ phân giải, link tải, luồng hình/tiếng tách riêng, luồng tiếng lồng."""

from fastapi import HTTPException
import yt_dlp

from backend.shared.constants.cau_hinh import so_nguyen_moi_truong
from backend.tai_ve.services.nen_tang import nhan_dien_nen_tang, tuy_chon_ytdlp
from backend.tai_ve.services.bilibili_nhieu_phan import phan_tu_id


# Trần độ phân giải (tính theo cạnh ngắn của khung hình) khi chọn bản để tải
GIOI_HAN_CHIEU_CAO_TOI_DA = 1080
# Tốc độ khung hình tối đa (fps) khi chọn bản để tải ở tab Tải video (biến môi trường MAX_FPS; 0 = không giới hạn)
FPS_TOI_DA = so_nguyen_moi_truong("MAX_FPS")
MO_TA_TOI_DA = 4000
SO_LUONG_THAY_THE = 4          # số luồng thay thế giữ lại cho mỗi loại (hình, tiếng) của video tách riêng


def _bo_chon_format(fps_toi_da: int = 0) -> str:
    """Format gộp sẵn hình+tiếng, cao nhất nhưng không quá 1080p. Có `fps_toi_da` thì thử bản ≤ mức đó trước, không có thì
    rơi về bản tốt nhất. '<=?' cho qua format không rõ chiều cao/fps (Facebook sd/hd không khai báo)."""
    h = f"[height<=?{GIOI_HAN_CHIEU_CAO_TOI_DA}]"
    cac_buoc = [f"b{h}[ext=mp4]", f"b{h}"]
    if fps_toi_da:
        f = f"[fps<=?{fps_toi_da}]"
        cac_buoc = [f"b{h}{f}[ext=mp4]", f"b{h}{f}", *cac_buoc]
    # Bước cuối "b" không lọc: bộ chọn của yt-dlp không so được cạnh ngắn, nên chiều cao > 1080 (video dọc 1080×1920) sẽ
    # làm hỏng cả lần chọn; bản thật sự dùng do _chon_truc_tiep chọn lại từ danh sách format
    return "/".join([*cac_buoc, "b"])


def _canh_ngan(f: dict) -> int | None:
    """Cạnh NGẮN của một luồng hình (video dọc 1080×1920 là 1080); chỉ biết chiều cao thì dùng nó. Giới hạn 1080p của app
    tính theo cạnh này: so với chiều cao thì video dọc 1080×1920 (cao 1920) bị loại và rơi xuống 852p."""
    w, h = f.get("width"), f.get("height")
    if w and h:
        return min(int(w), int(h))
    return int(h) if h else None


def _fps(gia_tri) -> int | None:
    """fps làm tròn (29.97 → 30); None khi không rõ."""
    try:
        return round(float(gia_tri)) or None
    except (TypeError, ValueError):
        return None


def _chon_luong_tach(info: dict, fps_toi_da: int = 0):
    """Chọn luồng hình (≤ 1080p, ưu tiên mp4, ≤ fps_toi_da nếu có bản như vậy) và luồng tiếng (ưu tiên m4a) tải trực tiếp qua https."""
    def la_https(f):
        return f.get("url") and (f.get("protocol") or "").startswith("https")

    luong_hinh = [
        f for f in info.get("formats") or []
        if la_https(f) and f.get("vcodec") not in (None, "none") and f.get("acodec") in (None, "none")
        and _canh_ngan(f) and _canh_ngan(f) <= GIOI_HAN_CHIEU_CAO_TOI_DA
    ]
    luong_tieng = [
        f for f in info.get("formats") or []
        if la_https(f) and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if not luong_hinh or not luong_tieng:
        return None
    if fps_toi_da:   # ưu tiên bản không vượt mức; không bản nào đủ thấp thì giữ nguyên danh sách
        luong_hinh = [f for f in luong_hinh if not _fps(f.get("fps")) or _fps(f["fps"]) <= fps_toi_da] or luong_hinh
    khoa_hinh = lambda f: (_canh_ngan(f), f.get("height") or 0, f.get("ext") == "mp4", f.get("tbr") or 0)       # noqa: E731
    khoa_tieng = lambda f: (f.get("ext") == "m4a", f.get("abr") or 0)                    # noqa: E731
    h = max(luong_hinh, key=khoa_hinh)
    a = max(luong_tieng, key=khoa_tieng)
    # Luồng thay thế (tốt nhất trước, không gồm luồng đã chọn): CDN có lúc cắt hẳn MỘT luồng (đã gặp ở Bilibili: bản 852p
    # H.264 bị cắt ở 208 KiB mọi lần trong khi bản HEVC cùng độ phân giải tải 2 MB/s), nên Kho cần luồng khác để đổi sang
    # Cùng đuôi với luồng chính: Kho đặt tên file theo luồng chính, nên webm không được đội lốt .mp4
    h_thay_the = [x for x in sorted(luong_hinh, key=khoa_hinh, reverse=True)
                  if x["url"] != h["url"] and x.get("ext") == h.get("ext")][:SO_LUONG_THAY_THE]
    a_thay_the = [x for x in sorted(luong_tieng, key=khoa_tieng, reverse=True)
                  if x["url"] != a["url"] and x.get("ext") == a.get("ext")][:SO_LUONG_THAY_THE]
    return {
        "video": {"url": h["url"], "width": h.get("width"), "height": h["height"], "short": _canh_ngan(h), "fps": _fps(h.get("fps")),
                  "ext": h.get("ext") or "mp4"},
        "audio": {"url": a["url"], "ext": a.get("ext") or "m4a"},
        "alternates": {
            "video": [{"url": x["url"], "width": x.get("width"), "height": x["height"], "short": _canh_ngan(x), "fps": _fps(x.get("fps")),
                       "ext": x.get("ext") or "mp4"} for x in h_thay_the],
            "audio": [{"url": x["url"], "ext": x.get("ext") or "m4a"} for x in a_thay_the],
        },
    }


def _chon_truc_tiep(info: dict, fps_toi_da: int = 0) -> dict | None:
    """Format gộp sẵn hình+tiếng tốt nhất (https, không phải m3u8/dash) có cạnh ngắn ≤ 1080 (ưu tiên mp4, ≤ fps_toi_da nếu có
    bản như vậy). Chọn ở đây chứ không dựa vào bộ chọn của yt-dlp vì nó không so được cạnh ngắn."""
    cac_ung_vien = []
    for f in info.get("formats") or []:
        if not (f.get("url") and (f.get("protocol") or "").startswith("https")):
            continue
        if f.get("vcodec") in (None, "none") or f.get("acodec") in (None, "none"):
            continue
        if _canh_ngan(f) and _canh_ngan(f) > GIOI_HAN_CHIEU_CAO_TOI_DA:
            continue
        cac_ung_vien.append(f)
    if fps_toi_da:
        cac_ung_vien = [f for f in cac_ung_vien if not _fps(f.get("fps")) or _fps(f["fps"]) <= fps_toi_da] or cac_ung_vien
    if not cac_ung_vien:
        return None
    return max(cac_ung_vien, key=lambda f: (_canh_ngan(f) or 0, f.get("height") or 0, f.get("ext") == "mp4", f.get("tbr") or 0))


def _cac_luong_thay_the(info: dict, url_da_chon: str | None, fps_toi_da: int = 0, duoi: str | None = None) -> list:
    """Các file gộp sẵn hình+tiếng khác của video (cùng đuôi với bản đã chọn, https, không phải m3u8/dash), tốt nhất trước,
    để Kho đổi sang khi bản đã chọn bị CDN cắt. Rỗng khi không có."""
    if not url_da_chon:
        return []
    duoi = duoi or info.get("ext")
    dau_ra = []
    for f in info.get("formats") or []:
        if not (f.get("url") and f["url"] != url_da_chon and (f.get("protocol") or "").startswith("https")):
            continue
        if f.get("vcodec") in (None, "none") or f.get("acodec") in (None, "none") or f.get("ext") != duoi:
            continue
        if _canh_ngan(f) and _canh_ngan(f) > GIOI_HAN_CHIEU_CAO_TOI_DA:
            continue
        dau_ra.append(f)
    if fps_toi_da:
        dau_ra = [f for f in dau_ra if not _fps(f.get("fps")) or _fps(f["fps"]) <= fps_toi_da] or dau_ra
    dau_ra.sort(key=lambda f: (_canh_ngan(f) or 0, f.get("height") or 0, f.get("tbr") or 0), reverse=True)
    return [{"url": f["url"], "width": f.get("width"), "height": f.get("height"), "short": _canh_ngan(f), "fps": _fps(f.get("fps")),
             "ext": f.get("ext") or "mp4"} for f in dau_ra[:SO_LUONG_THAY_THE]]


def _cac_luong_tieng(info: dict) -> list:
    """Các luồng tiếng riêng theo ngôn ngữ (video lồng tiếng): mỗi ngôn ngữ một luồng tốt nhất.
    Chỉ tính luồng có khai báo ngôn ngữ; trả rỗng nếu video chỉ có một ngôn ngữ."""
    tot_nhat = {}
    for f in info.get("formats") or []:
        ngon_ngu = f.get("language")
        if not (ngon_ngu and f.get("url") and (f.get("protocol") or "").startswith("https")):
            continue
        if f.get("vcodec") not in (None, "none") or f.get("acodec") in (None, "none"):
            continue
        khoa = (f.get("ext") == "m4a", f.get("abr") or 0)
        if ngon_ngu not in tot_nhat or khoa > tot_nhat[ngon_ngu][0]:
            tot_nhat[ngon_ngu] = (khoa, f)
    if len(tot_nhat) < 2:
        return []
    cac_luong = [{
        "lang": ngon_ngu,
        "ext": f.get("ext") or "m4a",
        "abr": round(f["abr"]) if f.get("abr") else None,
        "default": "default" in (f.get("format_note") or "").lower(),
        "url": f["url"],
    } for ngon_ngu, (_, f) in tot_nhat.items()]
    return sorted(cac_luong, key=lambda t: (not t["default"], t["lang"]))


_KHOA_HEADER_TAI = ("User-Agent", "Referer", "Origin")


def _header_tai(jar, goc: dict, url: str) -> dict:
    """Header để tải một URL CDN: User-Agent/Referer của yt-dlp và cookie của phiên phân tích (TikTok từ chối nếu thiếu).
    Chỉ dùng phía server, không bao giờ trả về trình duyệt."""
    h = {k: v for k, v in (goc or {}).items() if k in _KHOA_HEADER_TAI}
    try:
        cookie = jar.get_cookie_header(url)
    except Exception:
        cookie = ""
    if cookie:
        h["Cookie"] = cookie
    return h


class _GhiCanhBao:
    """Logger cho yt-dlp: chỉ giữ các cảnh báo. Video Bilibili chỉ dành cho người ủng hộ kênh (充电专属) không ném lỗi mà chỉ CẢNH BÁO
    "This is a supporter-only video, only the preview will be extracted" rồi trả các định dạng của đoạn xem thử (đã gặp 27/11/2026: bản mp4 55 phút
    của video 2 giờ 45, Kho lưu như video đầy đủ)."""

    def __init__(self):
        self.canh_bao: list = []

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        self.canh_bao.append(str(msg))

    def error(self, msg):
        pass


def phan_tich_video(url: str, nen_tang: str, fps_toi_da: int = 0, uu_tien_hd: bool = False) -> dict:
    # Chỉ lấy format đã gộp sẵn video+audio, cao nhất nhưng không quá 1080p (và ưu tiên ≤ fps_toi_da nếu đặt)
    ghi = _GhiCanhBao()
    tuy_chon = {
        "quiet": True,
        "skip_download": True,
        "noplaylist": True,
        "format": _bo_chon_format(fps_toi_da),
        "cachedir": False,          # không để yt-dlp ghi cache ra đĩa
        "logger": ghi,
        **tuy_chon_ytdlp(nen_tang),
    }
    tach_rieng = None
    try:
        with yt_dlp.YoutubeDL(tuy_chon) as ydl:
            thong_tin = ydl.extract_info(url, download=False)
            jar = ydl.cookiejar
    except yt_dlp.utils.DownloadError as e:
        # YouTube và Bilibili thường không có file gộp sẵn: trả link hình và tiếng riêng để người dùng tự ghép
        if nen_tang not in ("YouTube", "Bilibili") or "Requested format is not available" not in str(e):
            raise
        with yt_dlp.YoutubeDL({**tuy_chon, "format": "bv*", "ignore_no_formats_error": True}) as ydl:
            thong_tin = ydl.extract_info(url, download=False)
            jar = ydl.cookiejar
        tach_rieng = _chon_luong_tach(thong_tin, fps_toi_da)
        if not tach_rieng:
            raise

    # Độ phân giải và tốc độ khung hình tối đa của video (tính trên mọi format có hình)
    cac_format_hinh = [f for f in thong_tin.get("formats", []) if f.get("vcodec") not in (None, "none")]
    cac_canh_ngan = [x for x in (_canh_ngan(f) for f in cac_format_hinh) if x]
    chieu_cao_toi_da = max(cac_canh_ngan) if cac_canh_ngan else None      # cạnh ngắn: video dọc 1080×1920 là 1080p
    cac_fps = [x for x in (_fps(f.get("fps")) for f in cac_format_hinh) if x]
    fps_toi_da_thay = max(cac_fps) if cac_fps else None

    # Format thực tế được chọn để tải trực tiếp
    giao_thuc = (thong_tin.get("protocol") or "")
    url_truc_tiep = thong_tin.get("url")
    duoi_truc_tiep = thong_tin.get("ext")
    chieu_cao_tai = thong_tin.get("height")
    fps_tai = _fps(thong_tin.get("fps"))
    if "m3u8" in giao_thuc or "dash" in giao_thuc or tach_rieng:
        url_truc_tiep = None           # luồng phân mảnh/tách riêng, không tải trực tiếp được
    if tach_rieng:
        chieu_cao_tai, fps_tai = tach_rieng["video"].get("short") or tach_rieng["video"]["height"], tach_rieng["video"]["fps"]
    else:
        da_chon = _chon_truc_tiep(thong_tin, fps_toi_da)
        if da_chon:                  # bản có cạnh ngắn cao nhất ≤ 1080 (yt-dlp không so được cạnh ngắn nên có thể chọn bản thấp)
            url_truc_tiep, duoi_truc_tiep = da_chon["url"], da_chon.get("ext")
            chieu_cao_tai, fps_tai = _canh_ngan(da_chon) or da_chon.get("height"), _fps(da_chon.get("fps"))
        elif url_truc_tiep and (_canh_ngan(thong_tin) or 0) > GIOI_HAN_CHIEU_CAO_TOI_DA:
            url_truc_tiep = None       # bản yt-dlp chọn vượt giới hạn và không có bản nào thấp hơn: coi như không có file gộp sẵn

    # YouTube chỉ có file gộp sẵn tới 360p (itag 18); 720p/1080p luôn là luồng hình và tiếng tách riêng. Nơi cần chất lượng (Kho, quy trình
    # reup) bật `uu_tien_hd` thì lấy cặp tách riêng khi nó cao hơn hẳn; tab Tải video giữ file gộp để người dùng khỏi phải tự ghép.
    if uu_tien_hd and nen_tang == "YouTube" and not tach_rieng:
        tach = _chon_luong_tach(thong_tin, fps_toi_da)
        if tach and (tach["video"].get("short") or tach["video"]["height"] or 0) > (chieu_cao_tai or 0):
            tach_rieng, url_truc_tiep = tach, None
            chieu_cao_tai, fps_tai = tach["video"].get("short") or tach["video"]["height"], tach["video"]["fps"]

    cac_luong = _cac_luong_tieng(thong_tin)
    thay_the = (tach_rieng or {}).get("alternates") or {}
    thay_the_truc_tiep = _cac_luong_thay_the(thong_tin, url_truc_tiep, fps_toi_da, duoi_truc_tiep)
    cac_url_tai = [url_truc_tiep, *(tach_rieng[k]["url"] for k in ("video", "audio") if tach_rieng),
                   *(a["url"] for k in ("video", "audio") for a in thay_the.get(k) or []),
                   *(a["url"] for a in thay_the_truc_tiep), *(t["url"] for t in cac_luong)]
    return {
        "_dl": {u: _header_tai(jar, thong_tin.get("http_headers"), u) for u in cac_url_tai if u},   # header tải theo URL (nội bộ)
        "title": thong_tin.get("title"),
        "thumbnail": thong_tin.get("thumbnail"),
        "duration": thong_tin.get("duration"),
        "max_height": chieu_cao_toi_da,
        "download_height": chieu_cao_tai,
        "max_fps": fps_toi_da_thay,
        "download_fps": fps_tai,
        "fps_limit": fps_toi_da or None,
        "fps_over": bool(fps_toi_da and fps_tai and fps_tai > fps_toi_da),   # không có bản nào ≤ mức đặt nên lấy bản cao hơn
        "split": tach_rieng,
        "direct_alternates": thay_the_truc_tiep,       # chỉ dùng phía server (route /api/analyze bỏ trước khi trả)
        "audio_tracks": cac_luong,
        "capped": bool(chieu_cao_toi_da and chieu_cao_toi_da > GIOI_HAN_CHIEU_CAO_TOI_DA),
        "ext": duoi_truc_tiep,
        "description": (thong_tin.get("description") or "")[:MO_TA_TOI_DA],
        "channel": thong_tin.get("channel") or thong_tin.get("uploader"),
        "channel_url": thong_tin.get("channel_url") or thong_tin.get("uploader_url"),
        "direct_url": url_truc_tiep,
        # video Bilibili NHIỀU PHẦN: số phần vừa phân tích (yt-dlp đặt id `<BV>_p<N>`), None nếu không phải
        "phan_bilibili": phan_tu_id(thong_tin.get("id")) if nen_tang == "Bilibili" else None,
        # chỉ là ĐOẠN XEM THỬ (video Bilibili chỉ dành cho người ủng hộ kênh): các định dạng ở trên không phải video đầy đủ
        "chi_xem_thu": nen_tang == "Bilibili" and any("supporter-only" in w and "preview" in w for w in ghi.canh_bao),
    }


# Video YouTube chỉ dành cho thành viên trả phí của kênh: yt-dlp báo "Join this channel to get access to members-only content..." (bản mới
# còn có "available to this channel's members on level ..."). Không phải lỗi tải hay bị chặn: không có tài khoản thành viên thì không xem được.
LOI_CHI_THANH_VIEN = "Video chỉ dành cho thành viên trả phí của kênh (members-only)"
# Bilibili 充电专属: chỉ người ủng hộ (充电) kênh mới xem hết, người khác chỉ có đoạn xem thử (`chi_xem_thu` của phan_tich_video). Kho không lưu,
# quét kênh coi là BỎ QUA như video hội viên YouTube (không tính lỗi, không làm dừng lượt quét).
LOI_CHI_NGUOI_UNG_HO = "Video chỉ dành cho người ủng hộ kênh trên Bilibili (充电专属)"
_DAU_HIEU_THANH_VIEN = ("members-only", "join this channel", "this channel's members")


def la_loi_thanh_vien(loi) -> bool:
    chu = str(loi).lower()
    return any(k in chu for k in _DAU_HIEU_THANH_VIEN)


def phan_tich_hoac_bao_loi(url: str, fps_toi_da: int | None = None, uu_tien_hd: bool = False) -> tuple:
    """Kiểm tra link (whitelist nền tảng), phân tích và đổi lỗi yt-dlp thành HTTPException dễ hiểu.
    Trả (nền tảng, dữ liệu phân tích); dùng chung cho /api/analyze và kho. `fps_toi_da` None là dùng FPS_TOI_DA, 0 là không giới hạn.
    `uu_tien_hd`: xem `phan_tich_video` (Kho bật, /api/analyze không)."""
    url = url.strip()
    nen_tang = nhan_dien_nen_tang(url)
    if not nen_tang:
        raise HTTPException(400, "Link không thuộc YouTube, TikTok, Facebook, Douyin hoặc Bilibili")
    try:
        du_lieu = phan_tich_video(url, nen_tang, FPS_TOI_DA if fps_toi_da is None else fps_toi_da, uu_tien_hd)
    except Exception as e:
        if nen_tang == "YouTube" and la_loi_thanh_vien(e):
            raise HTTPException(
                422,
                f"{LOI_CHI_THANH_VIEN} nên không tải được. Nếu tài khoản phụ của bạn đã là thành viên của kênh, "
                "nhập cookie YouTube của tài khoản đó ở Cài đặt, mục Cookie; không thì bỏ qua video này.",
            )
        if "Sign in to confirm" in str(e):
            raise HTTPException(
                422,
                "YouTube đang chặn yêu cầu từ máy chủ (yêu cầu xác minh không phải bot). "
                "Hãy thử video khác hoặc cấu hình cookie YouTube (xem docs/cai-dat.md, mục Cookie).",
            )
        if nen_tang == "Bilibili":
            raise HTTPException(
                422,
                "Bilibili chỉ cung cấp luồng hình và tiếng tách riêng (hoặc chặn yêu cầu "
                "từ máy chủ) nên chưa tải trực tiếp được. Hãy mở video trên Bilibili.",
            )
        if "cookies" in str(e).lower() and nen_tang == "Douyin":
            raise HTTPException(
                422,
                "Douyin cần cookie để lấy thông tin video. Hãy cấu hình cookie Douyin (xem docs/cai-dat.md, mục Cookie).",
            )
        raise HTTPException(422, f"Không lấy được thông tin video: {e}")
    if not du_lieu["direct_url"] and not du_lieu["split"]:
        raise HTTPException(
            422,
            "Video này không có file mp4 gộp sẵn để tải trực tiếp "
            "(thường gặp ở YouTube/Facebook chất lượng cao).",
        )
    du_lieu["platform"] = nen_tang
    return nen_tang, du_lieu
