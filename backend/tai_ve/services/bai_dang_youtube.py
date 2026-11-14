"""Lấy bài đăng cộng đồng (tab "Bài đăng") của MỘT kênh YouTube: chữ và ảnh.

yt-dlp chỉ rút được VIDEO gắn trong bài đăng (đã đo 02/11/2026 với `<kênh>/community`: chỉ trả các link watch?v=, không có chữ và ảnh), nên ở đây
tự đọc trang `<kênh>/posts`: dữ liệu nằm trong biến `ytInitialData` của trang (không cần đăng nhập), các trang kế lấy qua `youtubei/v1/browse`
bằng mã tiếp tục. Cấu trúc đã đo trên hai kênh thật: `backstagePostThreadRenderer.post.backstagePostRenderer` có `postId`, `contentText.runs`,
`backstageAttachment` (`backstageImageRenderer` một ảnh, `postMultiImageRenderer` nhiều ảnh, `videoRenderer`, `pollRenderer`...),
`publishedTimeText` (chữ tương đối như "2 ngày trước", không có mốc tuyệt đối) và `voteCount`. YouTube đổi cấu trúc thì chỉ sửa ở file này;
nơi khác chỉ dùng dict kết quả của `lay_bai_dang`.

An toàn: địa chỉ trang luôn do server dựng từ link kênh đã kiểm (`chuan_hoa_kenh`), ảnh chỉ tải từ máy chủ ảnh của Google (`chuan_hoa_url_anh`, kiểm cả
khi bị chuyển hướng) và tên miền phải phân giải ra địa chỉ công khai (chống SSRF). Chữ của bài là dữ liệu không tin cậy: giao diện chỉ được gán bằng
textContent.
"""

import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
HOST_KENH = ("www.youtube.com", "youtube.com", "m.youtube.com")
HOST_CHO_PHEP_TRANG = HOST_KENH + ("consent.youtube.com",)       # trang có thể bị chuyển hướng qua trang đồng ý cookie
HOST_ANH = (".ggpht.com", ".googleusercontent.com")              # ảnh bài đăng nằm ở yt3.ggpht.com / yt3.googleusercontent.com
KENH_DUONG_DAN = re.compile(r"^/(@[\w.\-%]{1,120}|channel/UC[\w-]{22}|c/[\w.\-%]{1,120}|user/[\w.\-%]{1,120})$")
KHOA_API = re.compile(r"^[\w-]{20,80}$")
PHIEN_BAN = re.compile(r"^[\w.\-]{3,40}$")
MA_BAI = re.compile(r"^[\w-]{10,80}$")
MA_VIDEO = re.compile(r"^[\w-]{11}$")

HAN_MANG = 30                       # giây chờ một lời gọi mạng
HTML_TOI_DA = 12 * 1024 * 1024      # trang /posts nặng ~1 MB
JSON_TOI_DA = 8 * 1024 * 1024
TRANG_TOI_DA = 6                    # số trang tối đa (mỗi trang ~10 bài)
BAI_TOI_DA = 50
ANH_TOI_DA_BYTE = 15 * 1024 * 1024
ANH_MOI_BAI_TOI_DA = 10             # Facebook cho nhiều ảnh trong một bài; quá ngần này thì chỉ lấy phần đầu

# Loại bài đăng (`loai`): chỉ "anh" (có ít nhất một ảnh) đi tiếp được trong quy trình reup bài đăng; các loại khác bị bỏ qua kèm lý do
LY_DO_BO_QUA = {
    "chu": "Bài chỉ có chữ, không có ảnh",
    "video": "Bài gắn video, không phải bài ảnh",
    "khao_sat": "Bài thăm dò ý kiến",
    "cau_do": "Bài câu đố",
    "khac": "Bài có nội dung đính kèm chưa hỗ trợ",
}


class LoiBaiDang(RuntimeError):
    """Lỗi lấy bài đăng hoặc tải ảnh; thông báo là tiếng Việt, không chứa dữ liệu đăng nhập."""


# ---------------------------------------------------------------- địa chỉ
def chuan_hoa_kenh(url: str) -> str:
    """Link kênh YouTube (`@tên`, `/channel/UC...`, `/c/...`, `/user/...`) → dạng chuẩn `https://www.youtube.com<đường dẫn>`; lỗi nếu không phải link kênh."""
    u = urlparse((url or "").strip())
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or host not in HOST_KENH or u.username or u.password:
        raise LoiBaiDang("Chỉ lấy bài đăng từ link kênh YouTube (dạng youtube.com/@tênkênh).")
    duong_dan = u.path.rstrip("/")
    for hau_to in ("/posts", "/community", "/featured", "/videos"):       # người dùng có thể dán link thẳng vào một tab của kênh
        if duong_dan.endswith(hau_to):
            duong_dan = duong_dan[: -len(hau_to)]
            break
    if not KENH_DUONG_DAN.match(duong_dan):
        raise LoiBaiDang("Hãy dùng link kênh YouTube (youtube.com/@tênkênh), không phải link video.")
    return "https://www.youtube.com" + duong_dan


def chuan_hoa_url_anh(url: str) -> str:
    """Địa chỉ ảnh bài đăng hợp lệ (https, máy chủ ảnh của Google, không tài khoản/cổng lạ) hoặc "" nếu không dùng được."""
    s = (url or "").strip()
    if s.startswith("//"):
        s = "https:" + s
    u = urlparse(s)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host or u.username or u.password or u.port not in (None, 443):
        return ""
    if not any(host.endswith(h) for h in HOST_ANH):
        return ""
    return s


def _la_cong_khai(host: str) -> bool:
    """Tên miền phân giải ra toàn địa chỉ công khai (không phải mạng nội bộ / loopback)."""
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        return False
    return bool(addrs) and all(ipaddress.ip_address(a).is_global for a in addrs)


def _bo_mo(hop_le):
    """Opener cho phép chuyển hướng CHỈ tới địa chỉ mà `hop_le(url)` chấp nhận (mặc định của urllib theo mọi chuyển hướng)."""
    class _ChuyenHuong(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            dich = urljoin(req.full_url, newurl)
            if not hop_le(dich):
                raise LoiBaiDang("YouTube chuyển hướng tới địa chỉ không được phép nên bị từ chối.")
            return super().redirect_request(req, fp, code, msg, headers, dich)
    return urllib.request.build_opener(_ChuyenHuong)


def _hop_le_trang(url: str) -> bool:
    u = urlparse(url)
    return u.scheme == "https" and (u.hostname or "").lower() in HOST_CHO_PHEP_TRANG


def _hop_le_anh(url: str) -> bool:
    s = chuan_hoa_url_anh(url)
    return bool(s) and _la_cong_khai(urlparse(s).hostname or "")


def _doc(req: urllib.request.Request, hop_le, toi_da: int) -> bytes:
    try:
        with _bo_mo(hop_le).open(req, timeout=HAN_MANG) as r:
            du_lieu = r.read(toi_da + 1)
    except LoiBaiDang:
        raise
    except urllib.error.HTTPError as e:
        raise LoiBaiDang(f"YouTube trả lỗi {e.code} khi lấy dữ liệu.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LoiBaiDang("Không kết nối được YouTube (kiểm tra mạng rồi thử lại).") from None
    if len(du_lieu) > toi_da:
        raise LoiBaiDang("Dữ liệu YouTube trả về lớn bất thường nên bị từ chối.")
    return du_lieu


# ---------------------------------------------------------------- phân tích dữ liệu trang
def _moi_dict(goc):
    """Mọi dict lồng nhau của `goc`, đúng thứ tự xuất hiện trong tài liệu (thứ tự bài đăng quan trọng: mới nhất trước)."""
    pile = [goc]
    while pile:
        x = pile.pop()
        if isinstance(x, dict):
            yield x
            pile.extend(reversed(list(x.values())))
        elif isinstance(x, list):
            pile.extend(reversed(x))


def _du_lieu_ban_dau(html: str) -> dict:
    m = re.search(r"""ytInitialData["']?\]?\s*=\s*(?=\{)""", html)
    if not m:
        raise LoiBaiDang("Không đọc được trang bài đăng của kênh (YouTube có thể đã đổi giao diện).")
    try:
        obj, _ = json.JSONDecoder().raw_decode(html, m.end())
    except ValueError:
        raise LoiBaiDang("Dữ liệu trang bài đăng của YouTube bị hỏng.") from None
    return obj if isinstance(obj, dict) else {}


def _tab_dang_chon(data: dict) -> dict:
    """Nội dung tab đang mở (trang /posts mở sẵn tab Bài đăng; nhận theo `selected`, không theo tên vì tên đổi theo ngôn ngữ)."""
    tabs = ((data.get("contents") or {}).get("twoColumnBrowseResultsRenderer") or {}).get("tabs") or []
    for t in tabs:
        tr = (t or {}).get("tabRenderer") or {}
        if tr.get("selected"):
            return tr.get("content") or {}
    return {}


def _so(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _url_that(run: dict) -> str:
    """Địa chỉ THẬT của một đoạn chữ có liên kết: chữ hiển thị bị YouTube rút gọn ("https://youtu.be/abc?si=xyz..."), địa chỉ đầy đủ nằm ở
    navigationEndpoint (link ngoài đi qua youtube.com/redirect?q=<đích>). "" nếu đoạn này không phải liên kết."""
    ne = (run or {}).get("navigationEndpoint") or {}
    u = (ne.get("urlEndpoint") or {}).get("url")
    if isinstance(u, str) and u:
        p = urlparse(urljoin("https://www.youtube.com/", u))
        if p.path == "/redirect":
            q = (parse_qs(p.query).get("q") or [""])[0]
            return q if q.startswith(("http://", "https://")) else ""
        return p.geturl() if p.scheme in ("http", "https") else ""
    vid = (ne.get("watchEndpoint") or {}).get("videoId")
    if isinstance(vid, str) and MA_VIDEO.match(vid):
        return f"https://www.youtube.com/watch?v={vid}"
    return ""


def _chu_tu_runs(runs) -> str:
    """Ghép các đoạn chữ của bài đăng thành văn bản, thay chữ rút gọn của liên kết bằng địa chỉ đầy đủ."""
    out = []
    for r in runs or []:
        if not isinstance(r, dict):
            continue
        out.append(_url_that(r) or str(r.get("text") or ""))
    return "".join(out).replace("\r\n", "\n").replace("\r", "\n").strip()


def _anh_dinh_kem(att: dict) -> list:
    """Các ảnh của bài (mỗi ảnh lấy bản lớn nhất): [{url, rong, cao}]. Một ảnh là `backstageImageRenderer`, nhiều ảnh là `postMultiImageRenderer`."""
    khung = []
    if isinstance(att.get("backstageImageRenderer"), dict):
        khung.append(att["backstageImageRenderer"])
    nhieu = att.get("postMultiImageRenderer")
    if isinstance(nhieu, dict):
        for x in nhieu.get("images") or []:
            r = x.get("backstageImageRenderer") if isinstance(x, dict) else None
            if isinstance(r, dict):
                khung.append(r)
    out = []
    for r in khung:
        ds = [t for t in ((r.get("image") or {}).get("thumbnails") or []) if isinstance(t, dict) and isinstance(t.get("url"), str)]
        ds = [(t, chuan_hoa_url_anh(t["url"])) for t in ds]
        ds = [(t, u) for t, u in ds if u]
        if not ds:
            continue
        t, u = max(ds, key=lambda x: _so(x[0].get("width")) * _so(x[0].get("height")))
        out.append({"url": u, "rong": _so(t.get("width")), "cao": _so(t.get("height"))})
    return out[:ANH_MOI_BAI_TOI_DA]


def _bai_tu_renderer(r: dict) -> dict | None:
    ma = r.get("postId")
    if not isinstance(ma, str) or not MA_BAI.match(ma):
        return None
    att = r.get("backstageAttachment") or {}
    anh = _anh_dinh_kem(att) if isinstance(att, dict) else []
    if anh:
        loai = "anh"
    elif not att:
        loai = "chu"
    elif "videoRenderer" in att:
        loai = "video"
    elif "pollRenderer" in att:
        loai = "khao_sat"
    elif "quizRenderer" in att:
        loai = "cau_do"
    else:
        loai = "khac"
    runs_tg = ((r.get("publishedTimeText") or {}).get("runs") or [{}])
    thoi_gian = str((runs_tg[0] or {}).get("text") or "")
    tac_gia = str((((r.get("authorText") or {}).get("runs")) or [{}])[0].get("text") or "")
    return {
        "id": ma,
        "url": f"https://www.youtube.com/post/{ma}",
        "tac_gia": tac_gia,
        "noi_dung": _chu_tu_runs((r.get("contentText") or {}).get("runs")),
        "anh": anh,
        "loai": loai,
        "ly_do_bo_qua": "" if loai == "anh" else LY_DO_BO_QUA.get(loai, LY_DO_BO_QUA["khac"]),
        "thoi_gian": thoi_gian,
        "luot_thich": str((r.get("voteCount") or {}).get("simpleText") or ""),
        "ghim": "pinnedText" in r,
        "da_sua": "chỉnh sửa" in thoi_gian.lower() or "edited" in thoi_gian.lower(),
    }


def _cac_bai(goc) -> list:
    out = []
    for d in _moi_dict(goc):
        luong = d.get("backstagePostThreadRenderer")
        if not isinstance(luong, dict):
            continue
        r = (luong.get("post") or {}).get("backstagePostRenderer")
        bai = _bai_tu_renderer(r) if isinstance(r, dict) else None
        if bai:
            out.append(bai)
    return out


def _the_tiep_tuc(goc) -> str:
    for d in _moi_dict(goc):
        c = d.get("continuationItemRenderer")
        if isinstance(c, dict):
            tok = (((c.get("continuationEndpoint") or {}).get("continuationCommand")) or {}).get("token")
            if isinstance(tok, str) and tok:
                return tok
    return ""


def _trang_tiep(khoa_api: str, phien_ban: str, token: str) -> dict:
    than = json.dumps({"context": {"client": {"clientName": "WEB", "clientVersion": phien_ban, "hl": "vi", "gl": "VN"}}, "continuation": token}).encode()
    req = urllib.request.Request(
        f"https://www.youtube.com/youtubei/v1/browse?key={khoa_api}&prettyPrint=false", data=than, method="POST",
        headers={"User-Agent": UA, "Content-Type": "application/json", "Origin": "https://www.youtube.com", "Accept-Language": "vi,en;q=0.8"})
    try:
        d = json.loads(_doc(req, _hop_le_trang, JSON_TOI_DA).decode("utf-8", "replace"))
    except ValueError:
        raise LoiBaiDang("Trang kế của bài đăng bị hỏng.") from None
    return d if isinstance(d, dict) else {}


# ---------------------------------------------------------------- lấy bài đăng
def lay_bai_dang(kenh_url: str, toi_da: int = 10) -> dict:
    """Bài đăng mới nhất của một kênh YouTube, mới → cũ: {"kenh": {"ten", "url"}, "bai": [{id, url, tac_gia, noi_dung, anh: [{url, rong, cao}], loai,
    ly_do_bo_qua, thoi_gian, luot_thich, ghim, da_sua}]}. `toi_da` là số bài QUÉT (kể cả bài không có ảnh). Ném LoiBaiDang khi không lấy được."""
    toi_da = max(1, min(int(toi_da), BAI_TOI_DA))
    kenh = chuan_hoa_kenh(kenh_url)
    req = urllib.request.Request(kenh + "/posts", headers={
        "User-Agent": UA, "Accept-Language": "vi,en;q=0.8", "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    html = _doc(req, _hop_le_trang, HTML_TOI_DA).decode("utf-8", "replace")
    data = _du_lieu_ban_dau(html)
    tab = _tab_dang_chon(data)
    bai, da_co = [], set()

    def them(goc) -> None:
        for b in _cac_bai(goc):
            if b["id"] not in da_co:
                da_co.add(b["id"])
                bai.append(b)

    them(tab)
    token = _the_tiep_tuc(tab)
    khoa = re.search(r'"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"', html)
    pb = re.search(r'"INNERTUBE_CLIENT_VERSION"\s*:\s*"([^"]+)"', html)
    khoa_api, phien_ban = (khoa.group(1) if khoa else ""), (pb.group(1) if pb else "")
    trang = 1
    while len(bai) < toi_da and token and trang < TRANG_TOI_DA and KHOA_API.match(khoa_api) and PHIEN_BAN.match(phien_ban):
        d = _trang_tiep(khoa_api, phien_ban, token)
        truoc = len(bai)
        them(d.get("onResponseReceivedEndpoints") or [])
        token = _the_tiep_tuc(d.get("onResponseReceivedEndpoints") or [])
        trang += 1
        if len(bai) == truoc:
            break
    meta = ((data.get("metadata") or {}).get("channelMetadataRenderer")) or {}
    ten = str(meta.get("title") or (bai[0]["tac_gia"] if bai else ""))
    return {"kenh": {"ten": ten, "url": kenh}, "bai": bai[:toi_da]}


# ---------------------------------------------------------------- tải ảnh
def _duoi_anh(du_lieu: bytes) -> str:
    """Đuôi file theo NỘI DUNG (không tin Content-Type): "" nếu không phải ảnh jpg/png/webp/gif."""
    if du_lieu[:3] == b"\xff\xd8\xff":
        return "jpg"
    if du_lieu[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if du_lieu[:4] == b"RIFF" and du_lieu[8:12] == b"WEBP":
        return "webp"
    if du_lieu[:4] == b"GIF8":
        return "gif"
    return ""


def _webp_sang_jpg(du_lieu: bytes) -> bytes | None:
    """YouTube trả ảnh bài đăng dạng WebP (đã đo: 1254x1254, ~200 KB) mà trình soạn bài của Facebook có thể không nhận WebP, nên đổi sang JPEG.
    Không có Pillow hoặc ảnh lỗi thì trả None (giữ nguyên bản WebP)."""
    try:
        import io

        from PIL import Image
        with Image.open(io.BytesIO(du_lieu)) as im:
            im.load()
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                nen = Image.new("RGB", im.size, (255, 255, 255))
                nen.paste(im, mask=im.split()[-1])
                im = nen
            else:
                im = im.convert("RGB")
            ra = io.BytesIO()
            im.save(ra, "JPEG", quality=92, optimize=True)
            return ra.getvalue()
    except Exception:
        return None


def tai_anh(url: str, thu_muc: Path, ten: str) -> Path:
    """Tải một ảnh bài đăng về `thu_muc/<ten>.<đuôi>` (WebP được đổi sang JPEG). Chỉ nhận ảnh từ máy chủ ảnh của Google (kể cả sau chuyển hướng),
    IP công khai, kiểm nội dung thật sự là ảnh, giới hạn dung lượng. `ten` do server đặt (không lấy từ dữ liệu bài)."""
    u = chuan_hoa_url_anh(url)
    if not u or not _la_cong_khai(urlparse(u).hostname or ""):
        raise LoiBaiDang("Địa chỉ ảnh của bài không hợp lệ.")
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": "https://www.youtube.com/"})
    du_lieu = _doc(req, _hop_le_anh, ANH_TOI_DA_BYTE)
    duoi = _duoi_anh(du_lieu)
    if not duoi:
        raise LoiBaiDang("Tệp tải về không phải ảnh.")
    if duoi == "webp":
        jpg = _webp_sang_jpg(du_lieu)
        if jpg:
            du_lieu, duoi = jpg, "jpg"
    thu_muc.mkdir(parents=True, exist_ok=True)
    dich = thu_muc / f"{ten}.{duoi}"
    tam = dich.with_name(dich.name + ".part")
    tam.write_bytes(du_lieu)
    os.replace(tam, dich)
    return dich
