"""Kiểm bài đã đăng THẬT trên từng nền tảng trước khi dọn video Hoàn thành (27/11/2026).

Người dùng: "Dọn video Hoàn thành sau 7 ngày giảm xuống còn 1 ngày, nhưng ... cần check đủ đăng đủ các nền tảng thì mới được dọn dẹp, nếu chưa đăng đủ
thì hiển thị cảnh báo để tôi tự đăng lại", rồi "kiểm tra đăng đủ tức là phải mở nền tảng đó lên kiểm tra các bài đăng chứ không phải là kiểm tra trạng
thái hiện tại vì có xảy ra trường hợp đăng lỗi hoặc chưa lên bài". Đã chốt: không kiểm được (chưa đăng nhập, Cloudflare, giao diện đổi) thì KHÔNG dọn
và cảnh báo.

Nền tảng cần có bài của một thành phẩm = nơi lần đăng của nó đã nhắm tới (`publish.muc_tieu`, `publish.targets`) CỘNG nơi của các việc đăng ĐANG BẬT
cho quy trình đã làm ra nó (`dang_thanh_pham` có `quy_trinh` trùng tên, hoặc không giới hạn quy trình), lọc theo CÙNG luật với bộ đăng (06/12/2026,
`_loc_noi_dang`: bản Shorts chỉ YouTube, bản Facebook rút gọn chỉ Facebook, video dài bỏ Facebook khi quy trình đăng bản rút gọn; video dài nhường
Facebook mà cụm chưa có bản rút gọn thì vẫn là thiếu, xem `kiem`). Dấu `publish` chỉ dùng để biết NƠI cần kiểm
và link YouTube; kết luận "đã lên" luôn lấy từ chính nền tảng (đã dò thật 27/11/2026, chỉ ĐỌC, không bấm hay gõ gì):
- YouTube: link công khai của bài qua oEmbed (`www.youtube.com/oembed`): 200 = có bài xem được; 401/403 = riêng tư hoặc bị chặn; 400/404 = không có.
  Không có link (bộ đăng chưa lấy được) thì không kiểm được.
- TikTok: TikTok Studio `tiktokstudio/content`. KHÔNG tự gọi API của TikTok (yêu cầu được ký bằng JS riêng, giả chữ ký là né lớp chống bot): gắn
  script ghi BẢN SAO phản hồi `tiktok/creator/manage/item_list` mà chính trang tự tải. Mỗi bài có `item_id`, `desc`, `status`, `visibility`,
  `in_review`; đo được: bài đang hiện "Mọi người" có `status=102, visibility=1, in_review=false` (28/28 bài). Chỉ bộ đó mới là "đã lên".
- Facebook Page: Meta Business Suite `latest/posts/published_posts?asset_id=` (tab "Đã đăng"), bảng `[role=grid]`, mỗi bài một `[role=row]`.
- Facebook cá nhân (chế độ chuyên nghiệp): `professional_dashboard/content/content_library/` (tab "Đã đăng"), cũng là các `[role=row]`.
  (Tab thước phim của trang cá nhân chỉ có ảnh + lượt xem, không có chữ nên không dùng được.)
Khớp bài theo TIÊU ĐỀ: bộ đăng ghép chữ của bài = tiêu đề + (xuống dòng) + mô tả, nên chữ của bài luôn chứa tiêu đề thành phẩm (`khoa_tieu_de`).

Mỗi lần kiểm mở MỘT cửa sổ mới cho mỗi nơi đăng (một TikTok, mỗi Page một lần, cá nhân một lần), giữ `dang_trinh_duyet._khoa_trinh_duyet[nền tảng]`
nên không giẫm lên việc đăng đang chạy (bận quá `CHO_KHOA` giây thì "không kiểm được"), xong thì đóng cửa sổ. Kết quả lưu ở `KET_QUA_FILE`.
"""

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import parse_qs, quote, urlparse

from fastapi import HTTPException

from backend.database.luu_tru import doc_json, ghi_json
from backend.kho_video.services import kho as lib
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang

KET_QUA_FILE = THU_MUC_DU_LIEU / "kiem_bai_dang.json"

CO = "co"                          # thấy bài và bài đang công khai
KHONG_THAY = "khong_thay"          # nền tảng không có bài (đăng lỗi, chưa lên, đã bị gỡ)
CHUA_CONG_KHAI = "chua_cong_khai"  # có bài nhưng chưa công khai (đang xét duyệt, riêng tư, bị chặn)
KHONG_KIEM = "khong_kiem"          # không kiểm được (chưa đăng nhập, lỗi mở trang, giao diện đổi, đang bận đăng)
NHAN = {CO: "đã lên", KHONG_THAY: "không thấy bài", CHUA_CONG_KHAI: "chưa công khai", KHONG_KIEM: "không kiểm được"}
TEN_NEN_TANG = {"youtube": "YouTube", "facebook": "Facebook", "tiktok": "TikTok"}

CHO_KHOA = 600                     # giây chờ khoá trình duyệt của nền tảng khi đang có việc đăng
CHO_TRANG = 45                     # giây chờ trang danh sách bài tải xong
CUON_TOI_DA = 8                    # số lần cuộn bảng để tải thêm bài cũ hơn
KHOA_TOI_DA = 60                   # ký tự đầu của tiêu đề (đã chuẩn hoá) dùng để khớp bài
YT_MA = re.compile(r"^[A-Za-z0-9_-]{11}$")
TT_DA_LEN = {"status": 102, "visibility": 1}
TT_URL_DS = "https://www.tiktok.com/tiktokstudio/content"
TT_API_DS = "/tiktok/creator/manage/item_list/"
FB_URL_PAGE = "https://business.facebook.com/latest/posts/published_posts?asset_id={asset}"
FB_URL_CA_NHAN = "https://www.facebook.com/professional_dashboard/content/content_library/"

_luu_lock = threading.Lock()
# `muc`: mã cụm (video gốc) của lượt đang kiểm; `cho`: mã cụm bấm kiểm riêng trong lúc đang kiểm, gom thành lượt kế tiếp
_trang_thai = {"dang_chay": False, "bat_dau": None, "xong_luc": None, "loi": None, "so_tp": 0, "muc": [], "cho": []}
_chay_lock = threading.Lock()


# ---------------------------------------------------------------- hàm thuần (so khớp, kết luận)
def chuan(chu: str) -> str:
    """Chữ để so: NFC, chữ thường, bỏ mọi thứ không phải chữ hay số (dấu câu, emoji, xuống dòng), gộp khoảng trắng."""
    s = unicodedata.normalize("NFC", str(chu or "")).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", s)).strip()


def khoa_tieu_de(tieu_de: str) -> str:
    """Khoá khớp bài: phần đầu tiêu đề đã chuẩn hoá (chữ của bài trên nền tảng bắt đầu bằng tiêu đề, đuôi có thể bị cắt)."""
    return chuan(re.sub(r"[<>]", "", tieu_de or ""))[:KHOA_TOI_DA].strip()


def khop_dong(cac_dong: list, khoa: str) -> bool:
    """Có dòng nào (chữ một hàng của bảng bài đăng) chứa khoá tiêu đề không."""
    return bool(khoa) and any(khoa in chuan(d) for d in cac_dong)


def ket_luan_tiktok(cac_bai: list, khoa: str) -> tuple:
    """(kết quả, chi tiết, mã bài) từ danh sách bài TikTok Studio. Nhiều bài trùng tiêu đề (đăng lại) thì chỉ cần một bài đã lên."""
    trung = [b for b in cac_bai if khoa and khoa in chuan(b.get("desc"))]
    if not trung:
        return KHONG_THAY, "không thấy bài trong TikTok Studio", None
    for b in trung:
        if b.get("status") == TT_DA_LEN["status"] and b.get("visibility") == TT_DA_LEN["visibility"] and not b.get("in_review"):
            return CO, "đang hiện «Mọi người» trên TikTok Studio", str(b.get("item_id") or "") or None
    b = trung[0]
    ly_do = "đang xét duyệt" if b.get("in_review") else f"trạng thái lạ (status={b.get('status')}, visibility={b.get('visibility')})"
    return CHUA_CONG_KHAI, f"có bài nhưng {ly_do}", str(b.get("item_id") or "") or None


def ket_luan_youtube(ma_http: int | None, rieng_tu: bool = False) -> tuple:
    """(kết quả, chi tiết) từ mã HTTP của oEmbed YouTube; None = không gọi được. `rieng_tu`: người dùng chọn đăng Riêng tư, nên không xem được công khai là ĐÚNG."""
    if ma_http == 200:
        return CO, "video xem được công khai"
    if ma_http in (401, 403) and rieng_tu:
        return CO, "đã lên ở chế độ Riêng tư (theo lựa chọn lúc đăng)"
    if ma_http in (401, 403):
        return CHUA_CONG_KHAI, "video riêng tư hoặc bị chặn"
    if ma_http in (400, 404):
        return KHONG_THAY, "không có video này trên YouTube (chưa lên hoặc đã bị gỡ)"
    return KHONG_KIEM, f"YouTube trả mã {ma_http}" if ma_http else "không kết nối được YouTube"


def ma_youtube(link: str | None) -> str | None:
    """Mã video từ link YouTube (youtu.be/<mã>, watch?v=<mã>, shorts/<mã>); không đúng dạng thì None."""
    if not link:
        return None
    u = urlparse(str(link))
    host = (u.hostname or "").lower()
    if host == "youtu.be":
        ma = u.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        ma = (parse_qs(u.query).get("v") or [""])[0] or (u.path.split("/shorts/")[1].split("/")[0] if "/shorts/" in u.path else "")
    else:
        return None
    return ma if YT_MA.match(ma or "") else None


def noi_cua_viec(tp: dict, viec_dang: list) -> list:
    """Mã các nơi đăng (không trùng, giữ thứ tự) của những việc đăng đang bật áp cho quy trình đã làm ra thành phẩm (việc không giới hạn quy trình áp cho mọi thành phẩm)."""
    quy_trinh = (tp.get("product") or {}).get("workflow")
    ra: list = []
    for v in viec_dang:
        ts = v.get("tham_so") or {}
        if ts.get("quy_trinh") and ts["quy_trinh"] != quy_trinh:
            continue
        ra += [ma for ma in ts.get("dich_ids") or [] if ma not in ra]
    return ra


def nen_tang_can(tp: dict, viec_dang: list, dich_ds: dict, loc=None) -> dict:
    """{nền tảng: mã nơi đăng hoặc None} mà thành phẩm PHẢI có bài: nơi lần đăng của nó đã nhắm tới + nơi của việc đăng đang bật cho quy trình của nó.
    `loc(tp, [mã nơi đăng]) -> [mã nơi đăng]` (06/12/2026, `_loc_noi_dang`): chỉ giữ nơi mà bộ đăng THẬT SỰ đăng thành phẩm này. Thiếu bước lọc này thì bản
    Shorts bị đòi bài trên Facebook / TikTok, bản Facebook rút gọn bị đòi bài trên YouTube, nên cụm không bao giờ "đủ" và Kho cảnh báo sai."""
    pub = tp.get("publish") if isinstance(tp.get("publish"), dict) else {}
    can: dict = {}
    for nt, ma in (pub.get("muc_tieu") or {}).items():
        can[nt] = ma
    for nt in pub.get("targets") or []:
        can.setdefault(nt, None)
    noi = noi_cua_viec(tp, viec_dang)
    if loc and noi:
        noi = loc(tp, noi)
    for ma in noi:
        nt = (dich_ds.get(ma) or {}).get("nen_tang")
        if nt and not can.get(nt):
            can[nt] = ma
    return can


def nen_tang_nhuong(tp: dict, viec_dang: list, dich_ds: dict, loc) -> dict:
    """{nền tảng: mã nơi đăng} mà việc đăng nhắm tới nhưng `loc` bỏ khỏi thành phẩm CHÍNH vì một bản phụ đăng thay (video dài của quy trình bật
    "Facebook chỉ đăng bản rút gọn": Facebook nhận bản rút gọn). Thành phẩm phụ không nhường gì."""
    if lib.kieu_phu(tp):
        return {}
    noi = noi_cua_viec(tp, viec_dang)
    con = set(loc(tp, noi)) if noi else set()
    ra: dict = {}
    for ma in noi:
        nt = (dich_ds.get(ma) or {}).get("nen_tang")
        if ma not in con and nt and nt not in ra:
            ra[nt] = ma
    return ra


def du(ket_qua_tp: dict) -> bool:
    """Thành phẩm đã lên ĐỦ: có ít nhất một nền tảng cần kiểm và mọi nền tảng đều `CO`."""
    nt = ket_qua_tp.get("nen_tang") or {}
    return bool(nt) and all(x.get("kq") == CO for x in nt.values())


def mo_ta_thieu(ket_qua_tp: dict, dich_ds: dict | None = None) -> str:
    """Câu ngắn kể các nền tảng chưa ổn, ví dụ "TikTok: không thấy bài · Facebook (Cậu Vàng Review): không kiểm được (chưa đăng nhập)"."""
    if not (ket_qua_tp.get("nen_tang") or {}):
        return ket_qua_tp.get("ghi_chu") or "không biết thành phẩm này phải đăng ở đâu"
    phan = []
    for nt, x in (ket_qua_tp.get("nen_tang") or {}).items():
        if x.get("kq") == CO:
            continue
        ten_noi = ((dich_ds or {}).get(x.get("dich")) or {}).get("ten") or x.get("ten_noi")
        ten = TEN_NEN_TANG.get(nt, nt) + (f" ({ten_noi})" if ten_noi else "")
        if x.get("kq") == KHONG_THAY and x.get("chi_tiet"):              # chi tiết đã nói rõ vì sao không có bài (chưa ghi nhận đăng, chưa có bản rút gọn...)
            phan.append(f"{ten}: {x['chi_tiet']}")
            continue
        phan.append(f"{ten}: {NHAN.get(x.get('kq'), x.get('kq'))}" + (f" ({x['chi_tiet']})" if x.get("chi_tiet") else ""))
    return " · ".join(phan)


# ---------------------------------------------------------------- đọc trên nền tảng
_JS_BANG = """(() => {
  const gon = e => (e.innerText || '').replace(/\\s+/g, ' ').trim();
  const cot = [...document.querySelectorAll('[role="columnheader"]')].map(gon);
  const hdr = cot.filter(Boolean);
  const hang = [...document.querySelectorAll('[role="row"]')].map(r => ({ chu: gon(r), o: [...r.querySelectorAll('[role="gridcell"],[role="cell"]')].map(gon) }))
    .filter(h => h.chu);
  const rows = hang.map(h => h.chu);
  const body = document.body ? (document.body.innerText || '') : '';
  const login = /\\/login/.test(location.pathname) || !!document.querySelector('input[name="pass"]');
  const loi = /Trang này không hiển thị|This content isn't available|Bạn hiện không xem được nội dung này/i.test(body);
  return JSON.stringify({ ready: hdr.length > 0, rows, cot, hang, login, loi, url: location.host + location.pathname });
})()"""
_JS_CUON = ("document.querySelectorAll('*').forEach(e => { if (e.scrollHeight > e.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(e).overflowY)) "
            "e.scrollTop = e.scrollHeight; }); window.scrollTo(0, document.body.scrollHeight); 1")
# Bảng Business Suite chỉ vẽ ô của các cột đang nằm trong khung nhìn (đã đo 28/11/2026: từ cột "Lượt xem" trở sang phải ô rỗng): cuộn NGANG tới cột lượt xem
# trước khi đọc số (đầu tiên theo thứ tự DOM, nên không lấy nhầm "Lượt xem trong tối thiểu 3 giây").
_JS_CUON_COT_XEM = """(() => {
  const h = [...document.querySelectorAll('[role="columnheader"]')]
    .find(c => /^\\s*(lượt xem|lượt phát|views?|plays?)(\\s|$)/i.test((c.innerText || '').replace(/\\u200b/g, '')));
  if (!h) return 0;
  h.scrollIntoView({ block: 'nearest', inline: 'center' });
  return 1;
})()"""
# Ghi BẢN SAO phản hồi danh sách bài mà chính trang TikTok Studio tự tải (fetch hoặc XHR); không gửi yêu cầu nào mới
_JS_TT_GHI = """(() => { if (window.__arKiem) return; window.__arKiem = []; const LOC = '%s';
  const giu = (u, t) => { try { if (String(u).includes(LOC)) window.__arKiem.push(t); } catch (e) {} };
  const f = window.fetch; if (f) window.fetch = async function (...a) { const r = await f.apply(this, a);
    try { const u = (a[0] && a[0].url) || a[0]; if (String(u).includes(LOC)) r.clone().text().then(t => giu(u, t)).catch(() => {}); } catch (e) {} return r; };
  const o = XMLHttpRequest.prototype.open; XMLHttpRequest.prototype.open = function (m, u, ...x) { this.__arU = u; return o.call(this, m, u, ...x); };
  const s = XMLHttpRequest.prototype.send; XMLHttpRequest.prototype.send = function (...a) {
    this.addEventListener('load', () => { try { giu(this.__arU, this.responseText); } catch (e) {} }); return s.apply(this, a); };
})()""" % TT_API_DS
_JS_TT_DOC = ("JSON.stringify({ n: (window.__arKiem || []).length, ds: window.__arKiem || [], "
              "login: /\\/login/.test(location.pathname), url: location.host + location.pathname })")


class _KhongKiem(Exception):
    """Không đọc được danh sách bài của một nơi đăng; thông báo là lý do hiện cho người dùng."""


def _khoa_nen_tang(nt: str):
    """Khoá trình duyệt của nền tảng (cùng khoá với bộ đăng); bận quá `CHO_KHOA` giây thì không kiểm được."""
    class _K:
        def __enter__(self):
            if not dang._khoa_trinh_duyet[nt].acquire(timeout=CHO_KHOA):
                raise _KhongKiem(f"đang bận đăng bài {TEN_NEN_TANG[nt]} quá {CHO_KHOA // 60} phút")
            return self

        def __exit__(self, *_):
            dang._khoa_trinh_duyet[nt].release()
            return False
    return _K()


def _doc_bang(url: str, cac_khoa: set, co_cot: bool = False):
    """Mở trang bảng bài đăng của Facebook (Business Suite hoặc bảng điều khiển cá nhân), cuộn tới khi thấy đủ các khoá hoặc hết bài; trả chữ các hàng.
    `co_cot` (lượt xem, 28/11/2026): trả {"cot": [tiêu đề cột], "hang": [{"chu", "o": [chữ từng ô]}]} để đọc số theo cột."""
    dang._can_dang_nhap("facebook")
    with _khoa_nen_tang("facebook"):
        with dang._CuaSo("facebook") as cs:
            cs.di_den(url)
            han, tt = time.time() + CHO_TRANG, {}
            while time.time() < han:
                try:
                    tt = json.loads(cs.js(_JS_BANG) or "{}")
                except Exception:
                    tt = {}
                if tt.get("login"):
                    raise _KhongKiem("phiên đăng nhập Facebook đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng")
                if tt.get("loi"):
                    raise _KhongKiem(f"Facebook báo không xem được trang ({tt.get('url')})")
                if tt.get("ready") and len(tt.get("rows") or []) > 1:
                    break
                time.sleep(1.0)
            if not tt.get("ready"):
                raise _KhongKiem(f"không thấy bảng bài đăng (giao diện Facebook đã đổi hoặc mạng chậm; trang {tt.get('url') or url})")
            if co_cot:                                       # cuộn ngang tới cột lượt xem cho các ô số được vẽ, rồi đọc lại
                try:
                    if cs.js(_JS_CUON_COT_XEM):
                        time.sleep(2.0)
                        tt = json.loads(cs.js(_JS_BANG) or "{}") or tt
                except Exception:
                    pass
            dong = list(tt.get("rows") or [])
            hang = {h["chu"]: h for h in tt.get("hang") or [] if isinstance(h, dict) and h.get("chu")}
            cot = list(tt.get("cot") or [])
            for _ in range(CUON_TOI_DA):
                if all(khop_dong(dong, k) for k in cac_khoa):
                    break
                cs.js(_JS_CUON)
                time.sleep(2.5)
                try:
                    tt_moi = json.loads(cs.js(_JS_BANG) or "{}")
                except Exception:
                    tt_moi = {}
                moi = tt_moi.get("rows") or []
                for h in tt_moi.get("hang") or []:
                    if isinstance(h, dict) and h.get("chu"):
                        hang.setdefault(h["chu"], h)
                truoc = len(set(dong))
                dong = list(dict.fromkeys([*dong, *moi]))
                if len(set(dong)) == truoc:
                    break                                    # cuộn không ra thêm bài nào: đã hết
            if co_cot:
                return {"cot": cot, "hang": list(hang.values())}
            return dong


def _doc_tiktok() -> list:
    """Danh sách bài của tài khoản TikTok đang đăng nhập (từ phản hồi mà TikTok Studio tự tải)."""
    dang._can_dang_nhap("tiktok")
    with _khoa_nen_tang("tiktok"):
        with dang._CuaSo("tiktok") as cs:
            ma_script = cs.cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": _JS_TT_GHI}, session=cs.sid).get("identifier")
            try:
                cs.di_den(TT_URL_DS)
                han, tt = time.time() + CHO_TRANG, {}
                while time.time() < han:
                    try:
                        tt = json.loads(cs.js(_JS_TT_DOC) or "{}")
                    except Exception:
                        tt = {}
                    if tt.get("login"):
                        raise _KhongKiem("phiên đăng nhập TikTok đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng")
                    if tt.get("n"):
                        time.sleep(2.0)                      # trang có thể tải thêm một trang danh sách ngay sau trang đầu
                        tt = json.loads(cs.js(_JS_TT_DOC) or "{}")
                        break
                    time.sleep(1.0)
            finally:
                try:
                    cs.cdp.call("Page.removeScriptToEvaluateOnNewDocument", {"identifier": ma_script}, session=cs.sid)
                except Exception:
                    pass
    bai, ok = {}, False
    for tho in tt.get("ds") or []:
        try:
            d = json.loads(tho)
        except Exception:
            continue
        if d.get("status_code") not in (0, None):
            continue
        ok = True
        for b in d.get("item_list") or []:
            bai[str(b.get("item_id"))] = b
    if not ok:
        raise _KhongKiem(f"TikTok Studio không trả danh sách bài (giao diện đã đổi hoặc mạng chậm; trang {tt.get('url') or TT_URL_DS})")
    return list(bai.values())


def _oembed_youtube(ma: str) -> int | None:
    """Mã HTTP của oEmbed YouTube cho video `ma` (địa chỉ do server dựng từ mã đã kiểm dạng, không nhận URL tuỳ ý)."""
    url = "https://www.youtube.com/oembed?format=json&url=" + quote(f"https://www.youtube.com/watch?v={ma}", safe="")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "AutoReup"}), timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


YT_TAB_KENH = ("videos", "shorts")     # tab của trang kênh công khai để tìm bài chưa có link
YT_TIM_TOI_DA = 60                     # số video mới nhất xem ở mỗi tab


def tim_trong_kenh(cac_video: list, tieu_de: str) -> str | None:
    """Mã video có tiêu đề khớp `tieu_de` (cùng khoá như kiểm bài đăng: chữ của bài bắt đầu bằng tiêu đề) trong [(mã, tiêu đề)] của trang kênh. Hàm thuần."""
    khoa = khoa_tieu_de(tieu_de)
    if not khoa:
        return None
    return next((ma for ma, ten in cac_video if YT_MA.match(ma or "") and khoa in chuan(ten)), None)


def _video_kenh_youtube(kenh_uc: str) -> list:
    """[(mã video, tiêu đề)] các video mới nhất ở tab Video và Shorts của trang kênh CÔNG KHAI (yt-dlp danh sách phẳng, không tải gì, không đăng nhập
    vào gì). Địa chỉ dựng từ mã kênh `UC...` đã kiểm dạng. Tab lỗi thì bỏ qua tab đó."""
    import yt_dlp
    from backend.tai_ve.services.nen_tang import tuy_chon_ytdlp
    ra = []
    for tab in YT_TAB_KENH:
        opts = {"quiet": True, "skip_download": True, "extract_flat": True, "playlistend": YT_TIM_TOI_DA, "cachedir": False, **tuy_chon_ytdlp("YouTube")}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/channel/{kenh_uc}/{tab}", download=False)
        except Exception:
            continue
        ra += [(str(e.get("id") or ""), e.get("title") or "") for e in (info or {}).get("entries") or [] if e]
    return ra


def _tim_link_youtube(dich: dict | None, tieu_de: str, nho: dict) -> str | None:
    """Mã video của bài đã đăng mà AutoReup không có link (đánh dấu tay "Đã lên rồi", Shorts không hiện hộp thoại chia sẻ), tìm theo TIÊU ĐỀ trên trang
    kênh công khai của nơi đăng (28/11/2026). `nho`: {mã kênh: danh sách} để mỗi kênh chỉ đọc một lần mỗi lượt kiểm."""
    m = dang.YT_KENH.match(urlparse((dich or {}).get("url") or "").path)
    if not m:
        return None
    if m.group(1) not in nho:
        nho[m.group(1)] = _video_kenh_youtube(m.group(1))
    return tim_trong_kenh(nho[m.group(1)], tieu_de)


def _asset_page(dich: dict) -> str | None:
    """asset_id của Page từ link Business Suite đã lưu (chỉ số)."""
    ma = (parse_qs(urlparse(dich.get("url") or "").query).get("asset_id") or [""])[0]
    return ma if ma.isdigit() else None


def _handle_tiktok(dich: dict) -> str | None:
    m = dang.TT_HANDLE.match(urlparse(dich.get("url") or "").path)
    return m.group(1) if m else None


# ---------------------------------------------------------------- kiểm
def _viec_dang_bat() -> list:
    from backend.he_thong.services import lich_tang      # nhập muộn: lich_tang không cần nạp khi chỉ đọc kết quả đã lưu
    return [v for v in lich_tang.danh_sach("studio") if v["loai"] == "dang_thanh_pham" and v["bat"]]


def _loc_noi_dang(tp: dict, dich_ids: list) -> list:
    """Nơi mà việc đăng THẬT SỰ đăng thành phẩm `tp` trong `dich_ids`: CÙNG luật với bộ đăng (`tang_studio.loc_noi_dang`: bản Shorts chỉ YouTube, bản
    Facebook rút gọn chỉ Facebook, video dài bỏ Facebook khi quy trình đăng bản rút gọn). Lỗi thì giữ nguyên danh sách: đòi thừa bài chỉ làm việc dọn
    giữ video lại, không bao giờ dọn nhầm."""
    try:
        from backend.tang.services import tang_studio    # nhập muộn: chỉ cần khi kiểm thật
        return tang_studio.loc_noi_dang(tp, list(dich_ids))
    except Exception:
        return list(dich_ids)


def kiem(cac_tp: list) -> dict:
    """Kiểm các thành phẩm trên nền tảng thật. Trả {mã thành phẩm: {"luc", "title", "du", "nen_tang": {nt: {"kq", "chi_tiet", "dich", "link"}}}}
    và lưu vào `KET_QUA_FILE` (gộp với kết quả cũ). Mỗi nơi đăng chỉ mở trang một lần cho mọi thành phẩm."""
    dich_ds = {d["id"]: d for d in dang.danh_sach_dich()}
    viec_dang = _viec_dang_bat()
    luc = time.time()
    ke_hoach = {}                                            # mã tp -> {nt: mã nơi đăng}
    nhuong = {}                                              # mã tp -> {nt: mã nơi đăng} video dài nhường cho bản phụ (`nen_tang_nhuong`)
    for tp in cac_tp:
        can = nen_tang_can(tp, viec_dang, dich_ds, loc=_loc_noi_dang)
        for nt, ma in list(can.items()):
            if not ma:                                       # biết nền tảng mà chưa biết nơi: nền tảng đó chỉ có MỘT nơi đăng thì là nơi đó
                cung = [d["id"] for d in dich_ds.values() if d.get("nen_tang") == nt]
                can[nt] = cung[0] if len(cung) == 1 else None
        ke_hoach[tp["id"]] = can
        nh = {nt: ma for nt, ma in nen_tang_nhuong(tp, viec_dang, dich_ds, _loc_noi_dang).items() if nt not in can}
        if nh:
            nhuong[tp["id"]] = nh
    kq = {tp["id"]: {"luc": luc, "title": tp.get("title") or "", "nguon": (tp.get("product") or {}).get("source_id"), "nen_tang": {}} for tp in cac_tp}
    tp_theo_ma = {tp["id"]: tp for tp in cac_tp}

    def ghi(ma_tp, nt, ket, chi_tiet, dich=None, link=None):
        kq[ma_tp]["nen_tang"][nt] = {"kq": ket, "chi_tiet": chi_tiet, "dich": dich, "link": link,
                                    "ten_noi": (dich_ds.get(dich) or {}).get("ten")}

    # Video dài nhường nền tảng cho bản phụ (Facebook nhận bản rút gọn): bản phụ có trong cụm thì chính nó được kiểm ở nền tảng đó. CHƯA có thì vẫn tính
    # là thiếu, vì video dài được Hoàn thành ngay khi lên YouTube (`tang_studio.cho_ban_facebook`) nên cụm đã vào diện dọn, và dọn lúc này là xoá
    # video gốc trước khi bản rút gọn kịp cắt và đăng.
    for m, nh in nhuong.items():
        nguon = kq[m]["nguon"]
        cac_phu = [p for p in cac_tp if p["id"] != m and lib.kieu_phu(p) and nguon and (p.get("product") or {}).get("source_id") == nguon]
        for nt, ma in nh.items():
            if not any(_loc_noi_dang(p, [ma]) for p in cac_phu):
                ten = TEN_NEN_TANG.get(nt, nt)
                ghi(m, nt, KHONG_THAY, f"{ten} nhận bản rút gọn thay video dài nhưng chưa có bản rút gọn nào đăng xong: chờ bản đó được cắt và đăng", ma)

    # YouTube: theo link của từng bài; đã đăng mà không có link thì tìm bài theo tiêu đề trên trang kênh rồi ghi link lại
    yt_kenh: dict = {}
    for ma_tp, can in ke_hoach.items():
        if "youtube" not in can:
            continue
        pub = tp_theo_ma[ma_tp].get("publish") or {}
        yt = (pub.get("dang") or {}).get("youtube") or {}
        link, rieng_tu = yt.get("link"), yt.get("hien_thi") == "rieng_tu"
        ma = ma_youtube(link)
        if not ma and "youtube" in (pub.get("dang") or {}):
            try:
                ma = _tim_link_youtube(dich_ds.get(can["youtube"]), tp_theo_ma[ma_tp].get("title"), yt_kenh)
            except Exception:
                ma = None
            if ma:
                try:                                             # ghi link tìm được để lần kiểm sau và việc đo lượt xem dùng thẳng
                    dang.danh_dau_da_dang(ma_tp, "youtube", f"https://youtu.be/{ma}")
                except Exception:
                    pass
        if not ma:
            ghi(ma_tp, "youtube", KHONG_KIEM if "youtube" in (pub.get("dang") or {}) else KHONG_THAY,
                "video để Riêng tư nên không tìm được link trên trang kênh: bấm «Thêm link» để dán link của nó" if rieng_tu
                else "AutoReup không có link YouTube của bài và không tìm thấy bài cùng tiêu đề trên trang kênh" if "youtube" in (pub.get("dang") or {})
                else "AutoReup chưa ghi nhận đã đăng lên YouTube", can["youtube"])
            continue
        ma_http = _oembed_youtube(ma)
        ket, chi_tiet = ket_luan_youtube(ma_http, rieng_tu)
        if rieng_tu and ma_http == 200:
            try:                                                 # người dùng đã đổi sang công khai trên YouTube
                dang.yt_da_cong_khai(ma_tp)
            except Exception:
                pass
        ghi(ma_tp, "youtube", ket, chi_tiet, can["youtube"], f"https://youtu.be/{ma}")

    # TikTok: một lần đọc cho mọi thành phẩm cần TikTok
    can_tt = [m for m, c in ke_hoach.items() if "tiktok" in c]
    if can_tt:
        try:
            bai = _doc_tiktok()
            loi = None
        except _KhongKiem as e:
            bai, loi = [], str(e)
        except dang.DangLoi as e:
            bai, loi = [], str(e)
        except Exception as e:
            bai, loi = [], f"lỗi khi mở TikTok Studio: {e}"[:200]
        for m in can_tt:
            dich = ke_hoach[m]["tiktok"]
            if loi:
                ghi(m, "tiktok", KHONG_KIEM, loi, dich)
                continue
            ket, chi_tiet, ma_bai = ket_luan_tiktok(bai, khoa_tieu_de(tp_theo_ma[m].get("title")))
            handle = _handle_tiktok(dich_ds.get(dich) or {})
            ghi(m, "tiktok", ket, chi_tiet, dich, f"https://www.tiktok.com/@{handle}/video/{ma_bai}" if (ma_bai and handle) else None)

    # Facebook: gom theo trang cần mở (mỗi Page một lần, tài khoản cá nhân một lần)
    nhom: dict = {}
    for m, can in ke_hoach.items():
        if "facebook" not in can:
            continue
        dich = dich_ds.get(can["facebook"]) if can["facebook"] else None
        if not dich:
            ghi(m, "facebook", KHONG_KIEM, "không biết bài Facebook đăng ở Page / tài khoản nào", can["facebook"])
            continue
        if dich.get("loai") == "page":
            asset = _asset_page(dich)
            url = FB_URL_PAGE.format(asset=asset) if asset else None
        else:
            url = FB_URL_CA_NHAN
        if not url:
            ghi(m, "facebook", KHONG_KIEM, "link Page đã lưu không có asset_id", dich["id"])
            continue
        nhom.setdefault(url, []).append((m, dich["id"]))
    for url, ds in nhom.items():
        cac_khoa = {khoa_tieu_de(tp_theo_ma[m].get("title")) for m, _ in ds}
        try:
            dong, loi = _doc_bang(url, cac_khoa), None
        except (_KhongKiem, dang.DangLoi) as e:
            dong, loi = [], str(e)
        except Exception as e:
            dong, loi = [], f"lỗi khi mở trang Facebook: {e}"[:200]
        for m, dich in ds:
            if loi:
                ghi(m, "facebook", KHONG_KIEM, loi, dich)
            elif khop_dong(dong, khoa_tieu_de(tp_theo_ma[m].get("title"))):
                ghi(m, "facebook", CO, "có trong mục «Đã đăng»", dich)
            else:
                ghi(m, "facebook", KHONG_THAY, "không thấy bài trong mục «Đã đăng»", dich)

    for m, x in kq.items():
        if not ke_hoach.get(m) and not x["nen_tang"]:
            x["ghi_chu"] = "không biết thành phẩm này phải đăng ở đâu (chưa từng đăng và quy trình không có việc đăng nào đang bật)"
        x["du"] = du(x)
    _luu(kq)
    return kq


# ---------------------------------------------------------------- lưu, đọc, chạy nền
def _luu(moi: dict) -> None:
    """Gộp kết quả mới vào file, bỏ kết quả của thành phẩm không còn trong Kho."""
    with _luu_lock:
        cu = doc_json(KET_QUA_FILE, "kết quả kiểm bài đã đăng") or {}
        con = {m["id"] for m in lib.list_items()}
        ds = {k: v for k, v in {**(cu.get("thanh_pham") or {}), **moi}.items() if k in con}
        ghi_json(KET_QUA_FILE, {"version": 1, "thanh_pham": ds}, "kết quả kiểm bài đã đăng")


def ket_qua_da_luu() -> dict:
    """{mã thành phẩm: kết quả lần kiểm gần nhất}."""
    return (doc_json(KET_QUA_FILE, "kết quả kiểm bài đã đăng") or {}).get("thanh_pham") or {}


def thanh_pham_hoan_thanh(cac_muc: list | None = None) -> dict:
    """{mã video gốc: [thành phẩm]} của mọi cụm Hoàn thành còn dọn được (cùng điều kiện với "Dọn Hoàn thành")."""
    from backend.kho_video.services import don_kho
    cac_muc = lib.list_items() if cac_muc is None else cac_muc
    ra = {}
    for u in don_kho.ung_vien_hoan_thanh(cac_muc)["items"]:
        don_vi = lib.completed_unit(cac_muc, u["id"])
        if don_vi is not None:
            ra[u["id"]] = list(don_vi[1])
    return ra


def thanh_pham_cua_video(cac_ma: list, cac_muc: list | None = None) -> dict:
    """{mã cụm: [thành phẩm đã Hoàn thành]} của các video bấm kiểm RIÊNG ở Kho (12/12/2026). Khác `thanh_pham_hoan_thanh`: KHÔNG đòi cả cụm dọn được, vì
    video dài đã đăng xong mà bản Shorts còn chờ đăng thì cụm chưa dọn được, nút kiểm chung bỏ qua nó. Bản chưa Hoàn thành không kiểm (chưa đăng thì đương
    nhiên chưa có bài, ghi "thiếu" chỉ tạo cảnh báo sai khi nó đăng xong). Mã là video gốc, hoặc chính thành phẩm không có video gốc; mã lạ thì bỏ."""
    cac_muc = lib.list_items() if cac_muc is None else cac_muc
    ra: dict = {ma: [] for ma in cac_ma}
    for m in cac_muc:
        if not m.get("product") or not m.get("completed"):
            continue
        ma = (m["product"] or {}).get("source_id") or m["id"]
        if ma in ra:
            ra[ma].append(m)
    return {ma: ds for ma, ds in ra.items() if ds}


def cum_da_len_du(cac_muc: list | None = None, ket_qua: dict | None = None) -> set:
    """Mã video gốc của các cụm Hoàn thành còn dọn được (cùng điều kiện với `thanh_pham_hoan_thanh`, không đo dung lượng) mà lần kiểm gần nhất đã
    thấy MỌI thành phẩm lên đủ nền tảng: tab «Chờ dọn» của Kho (06/12/2026), hàng đợi của việc lịch "Dọn video Hoàn thành" (việc đó vẫn kiểm LẠI
    trước khi dọn). Thành phẩm chưa có kết quả kiểm (mới làm lại, chưa kiểm) thì cụm chưa đủ."""
    ket_qua = ket_qua_da_luu() if ket_qua is None else ket_qua
    if not ket_qua:
        return set()
    cac_muc = lib.list_items() if cac_muc is None else cac_muc
    ra = set()
    for m in cac_muc:
        if m.get("product") or m.get("platform") in (lib.PRODUCT_PLATFORM, "ClipNest"):
            continue
        don_vi = lib.completed_unit(cac_muc, m["id"])
        if don_vi is None or not don_vi[1]:
            continue
        if all((ket_qua.get(tp["id"]) or {}).get("du") for tp in don_vi[1]):
            ra.add(m["id"])
    return ra


def tach_da_len_du(cac_ma: list, cac_muc: list | None = None, ket_qua: dict | None = None) -> tuple:
    """(mã được dọn, [{"id", "title", "ly_do"}] chưa được dọn) của các video bấm «Dọn» ở Kho (14/12/2026, người dùng: "không dọn video chưa thấy bài đăng
    thật"). Trước đó nút này chỉ cảnh báo rồi vẫn dọn, khác việc lịch `don_hoan_thanh`: 2 phim dài không thấy trên kênh đã bị dọn. Dùng kết quả kiểm đã lưu,
    KHÔNG mở trình duyệt (mất vài phút). Mã không phải cụm Hoàn thành thì để `kho.clean_completed` tự bỏ qua."""
    ket_qua = ket_qua_da_luu() if ket_qua is None else ket_qua
    cac_muc = lib.list_items() if cac_muc is None else cac_muc
    du_bai = cum_da_len_du(cac_muc, ket_qua)
    duoc, chua = [], []
    for ma in dict.fromkeys(cac_ma):
        don_vi = lib.completed_unit(cac_muc, ma)
        if don_vi is None or ma in du_bai or (don_vi[0].get("archived") and not don_vi[1]):   # dòng cuối: đã dọn rồi
            duoc.append(ma)
            continue
        nguon, cac_tp = don_vi
        ly_do = []
        for tp in cac_tp:
            kq = ket_qua.get(tp["id"])
            if not kq:
                ly_do.append("chưa kiểm bài đăng")
            elif not kq.get("du"):
                ly_do.append(mo_ta_thieu(kq))
        chua.append({"id": ma, "title": nguon.get("title") or "", "ly_do": " · ".join(dict.fromkeys(ly_do))[:400] or "không có thành phẩm nào để kiểm bài đăng"})
    return duoc, chua


def trang_thai() -> dict:
    """Trạng thái lần kiểm bấm tay + kết quả đã lưu (cho giao diện)."""
    with _chay_lock:
        tt = _ban_sao_trang_thai()
    return {**tt, "ket_qua": ket_qua_da_luu()}


def _ban_sao_trang_thai() -> dict:
    """Bản sao trạng thái để trả ra ngoài (gọi khi đang giữ `_chay_lock`)."""
    return {**_trang_thai, "muc": list(_trang_thai["muc"]), "cho": list(_trang_thai["cho"])}


def _chay_cac_luot(cac_ma: list | None) -> None:
    """Luồng nền: kiểm một lượt (`None` = mọi cụm Hoàn thành), rồi kiểm tiếp các video được bấm riêng trong lúc đó, gom thành một lượt để mỗi nơi
    đăng chỉ mở trang một lần."""
    while True:
        try:
            nhom = thanh_pham_hoan_thanh() if cac_ma is None else thanh_pham_cua_video(cac_ma)
            tp = [x for ds in nhom.values() for x in ds]
            with _chay_lock:
                _trang_thai.update(so_tp=len(tp), muc=list(nhom))
            if tp:
                kiem(tp)
        except Exception as e:
            with _chay_lock:
                _trang_thai["loi"] = str(e)[:300]
        with _chay_lock:
            cac_ma = _trang_thai["cho"]
            if not cac_ma:
                _trang_thai.update(dang_chay=False, xong_luc=time.time(), muc=[])
                return
            _trang_thai.update(muc=list(cac_ma), cho=[])


def chay_nen(cac_ma: list | None = None) -> dict:
    """Bấm tay kiểm bài ở luồng nền (chỉ xem, không dọn gì). Không có `cac_ma`: nút "Kiểm tra bài trên nền tảng", kiểm mọi thành phẩm của các video
    Hoàn thành; đang chạy thì không chạy thêm. Có `cac_ma` (mã video gốc): nút riêng ở từng thẻ, chỉ kiểm các video đó (`thanh_pham_cua_video`); đang
    có lượt khác thì xếp vào `cho` để kiểm ngay sau. 404 khi không video nào có thành phẩm Hoàn thành để kiểm."""
    if cac_ma is not None:
        cac_ma = list(thanh_pham_cua_video(cac_ma))
        if not cac_ma:
            raise HTTPException(404, "Video này không có thành phẩm Hoàn thành nào để kiểm bài đăng.")
    with _chay_lock:
        if _trang_thai["dang_chay"]:
            _trang_thai["cho"] += [ma for ma in cac_ma or [] if ma not in _trang_thai["muc"] and ma not in _trang_thai["cho"]]
            return _ban_sao_trang_thai()
        _trang_thai.update(dang_chay=True, bat_dau=time.time(), loi=None, so_tp=0, muc=list(cac_ma or []), cho=[])
        tt = _ban_sao_trang_thai()
    threading.Thread(target=_chay_cac_luot, args=(cac_ma,), daemon=True, name="kiem-bai-dang").start()
    return tt
