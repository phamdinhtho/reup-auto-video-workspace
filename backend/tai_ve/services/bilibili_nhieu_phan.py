"""Video Bilibili NHIỀU PHẦN (分P, yt-dlp gọi là "anthology"): một mã BV gồm nhiều phần, mỗi phần là một video riêng ở `?p=N`.

Người dùng (27/11/2026): "có, làm thêm tự lấy đủ mọi phần", sau khi thấy AutoReup chỉ lấy được phần p01 (link kênh và link dán tay là `/video/<BV>`
không có `?p=`, yt-dlp với `noplaylist` chỉ trả phần 1; tiêu đề có đuôi " p01 <tên phần>", id `<BV>_p1`, còn `duration` là TỔNG mọi phần).

- `danh_sach_phan`: các phần của một BV qua API `x/player/pagelist` (chính API yt-dlp dùng để nhận ra video nhiều phần), đi qua `_bilibili_json`
  (giãn cách, nghỉ sau 412, cookie) và `bilibili_cached` nên không gọi dồn; chỉ gọi cho video đã biết là nhiều phần.
- Mỗi phần là MỘT MỤC VIDEO GỐC riêng trong Kho (khoá `bilibili.com/video/<BV>?p=N`, `kho.video_key`); phần 1 giữ khoá cũ không có `?p=` nên
  video đã lưu từ trước không bị coi là video mới.
"""

import re
from urllib.parse import parse_qs, urlencode, urlparse

import yt_dlp

from backend.tai_ve.services.kham_pha import _bilibili_json, bilibili_cached, bilibili_cookie
from backend.tai_ve.services.nen_tang import tuy_chon_ytdlp

TTL_DANH_SACH = 6 * 3600         # danh sách phần ít khi đổi (kênh thêm phần mới thì lần quét sau, quá hạn nhớ, mới thấy)
PHAN_TOI_DA = 100                # an toàn: một BV "nhiều phần" lạ (hàng trăm phần) không được đổ cả vào Kho
_BV = re.compile(r"/video/(BV[0-9A-Za-z]{10})(?:/|$)")
# Đuôi tiêu đề yt-dlp thêm cho video nhiều phần: f" p{số phần:02d} {tên phần}" (yt_dlp/extractor/bilibili.py). Chỉ dùng để nhận ra MỤC CŨ
# (lưu trước khi Kho ghi `nhieu_phan`) đáng hỏi danh sách phần; mục mới biết qua id `<BV>_pN` của bước phân tích.
DUOI_TIEU_DE = re.compile(r"\sp(\d{2,})(?:\s.*)?$")


def bv_va_phan(url: str) -> tuple:
    """(mã BV, số phần trong `?p=` hoặc None) của link video Bilibili; (None, None) nếu không phải link video Bilibili có mã BV."""
    u = urlparse(url or "")
    host = (u.hostname or "").lower()
    if not (host == "bilibili.com" or host.endswith(".bilibili.com")):
        return None, None
    m = _BV.search(u.path)
    if not m:
        return None, None
    p = (parse_qs(u.query).get("p") or [""])[-1]
    return m.group(1), (int(p) if p.isdigit() and int(p) >= 1 else None)


def link_phan(bvid: str, p: int) -> str:
    """Link trang của phần `p`: phần 1 là link gốc không có `?p=` (khớp khoá của video đã lưu trước đây)."""
    return f"https://www.bilibili.com/video/{bvid}" + (f"?p={int(p)}" if int(p) > 1 else "")


def phan_tu_id(info_id: str | None) -> int | None:
    """Số phần từ id yt-dlp trả cho video nhiều phần (`<BV>_p<N>`); None nếu không phải."""
    m = re.search(r"_p(\d+)$", str(info_id or ""))
    return int(m.group(1)) if m else None


def bo_duoi_tieu_de(title: str) -> str:
    """Tiêu đề chung của cả video (bỏ đuôi " pNN <tên phần>" yt-dlp thêm)."""
    return DUOI_TIEU_DE.sub("", title or "").strip() or (title or "")


def ten_phan_tu_tieu_de(title: str, p: int) -> str:
    """Tên phần (vd "1-4季") trong đuôi " pNN <tên phần>" yt-dlp thêm vào tiêu đề của phần `p`; "" nếu tiêu đề không có đuôi đó. Tìm đúng đuôi
    của phần `p` từ CUỐI tiêu đề (tiêu đề chung có thể chứa chữ giống " p05 ")."""
    dau = f" p{int(p):02d} "
    i = (title or "").rfind(dau)
    return title[i + len(dau):].strip() if i >= 0 else ""


def chi_cho_nguoi_ung_ho(bvid: str) -> bool:
    """Video chỉ dành cho người ủng hộ kênh (充电专属) mà tài khoản đang dùng không xem hết được: Bilibili chỉ phát ĐOẠN XEM THỬ (đã gặp 27/11/2026:
    bản mp4 55 phút của video 2 giờ 45). Hỏi API `x/web-interface/view` (`is_upower_exclusive` và không `is_upower_play`); yt-dlp chỉ cảnh báo khi
    danh sách chất lượng có chữ 试看, video này thì không. Chỉ gọi khi đã thấy luồng bị cụt (hiếm), nhớ 6 giờ. Lỗi mạng / 412 thì ném lỗi."""
    def lay():
        opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
        with yt_dlp.YoutubeDL(opts) as ydl:
            cookie = bilibili_cookie(ydl, opts)
            d = _bilibili_json(ydl, "https://api.bilibili.com/x/web-interface/view?" + urlencode({"bvid": bvid}), cookie)
        return {"ung_ho": bool(d.get("is_upower_exclusive")), "xem_duoc": bool(d.get("is_upower_play"))}
    tt = bilibili_cached(("view-upower", bvid), lay, ttl=TTL_DANH_SACH)
    return tt["ung_ho"] and not tt["xem_duoc"]


def danh_sach_phan(bvid: str) -> list:
    """[{p, ten, giay}] các phần của BV theo thứ tự; [] nếu Bilibili không trả gì. Lỗi mạng / đang bị chặn 412 thì ném lỗi (người gọi tự bỏ qua)."""
    def lay():
        opts = {"quiet": True, "cachedir": False, **tuy_chon_ytdlp("bilibili")}
        with yt_dlp.YoutubeDL(opts) as ydl:
            cookie = bilibili_cookie(ydl, opts)
            data = _bilibili_json(ydl, "https://api.bilibili.com/x/player/pagelist?" + urlencode({"bvid": bvid}), cookie)
        ra = []
        for d in data if isinstance(data, list) else []:
            try:
                p = int(d.get("page"))
            except (TypeError, ValueError):
                continue
            giay = d.get("duration")
            ra.append({"p": p, "ten": str(d.get("part") or "")[:200], "giay": float(giay) if isinstance(giay, (int, float)) and giay > 0 else None})
        return sorted(ra, key=lambda x: x["p"])
    return bilibili_cached(("pagelist", bvid), lay, ttl=TTL_DANH_SACH)
