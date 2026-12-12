"""Bình luận link YouTube vào bài Facebook (Page) của BẢN RÚT GỌN (28/11/2026). Người dùng (Thơ Phạm Review): "trên facebook cắt ra đoạn đầu 15 phút thôi ...
sau đó trong comment để Xem full ở youtube nè các đồng đạo: [link youtube], lưu ý đăng youtube trước ... cần chờ 15 hoặc 20 hoặc 30 phút ... có job chạy liên
tục sau 15 phút sao cho gắn được comment", rồi chốt: bình luận dưới tên PAGE, Facebook chỉ đăng bản rút gọn, cắt ở chỗ lặng, làm bằng trình duyệt.

ĐÃ DÒ THẬT (28/11/2026, Page "Cậu Vàng Review"): bảng "Đã đăng" của Business Suite (`kiem_bai_dang.FB_URL_PAGE`) có mã từng bài ở aria-label "Chọn mục có ID <số>";
`https://www.facebook.com/<asset_id>_<mã bài>` tự chuyển tới `facebook.com/reel/<mã video>`. Business Suite KHÔNG có ô bình luận (bấm bài chỉ mở trang thống kê).
Trên facebook.com ô bình luận là `[role=textbox][contenteditable=true]` aria-label "Bình luận dưới tên <tên>" (lúc dò: tài khoản cá nhân "Ăn Gì Hôm Nay"); nút
"Chuyển sang Trang hoặc trang cá nhân khác" cạnh ô mở hộp "Trang & trang cá nhân của bạn" liệt kê tài khoản cá nhân và các Page. Chuyển tư cách là đổi cho CẢ
phiên Facebook, nên: làm trong khoá Facebook của bộ đăng, luôn chuyển VỀ tư cách ban đầu và đọc lại; chuyển về không được thì ghi `lech_tu_cach` và bộ đăng
tài khoản cá nhân từ chối đăng (`kiem_tu_cach_ca_nhan`) cho tới khi tư cách đúng lại.

CÔNG TẮC RIÊNG (29/11/2026, người dùng: "Bình luận link youtube tách ra thành chức năng riêng", chọn áp dụng cho MỌI bài Facebook): trước đó chỉ bản rút gọn
được bình luận và chỉ khi bật `fb_ngan`. Nay theo `fb_binh_luan_bat` của quy trình (`binh_luan_bat`; quy trình cũ chưa đặt thì theo `fb_ngan`), cho mọi thành
phẩm đã lên Facebook: bản rút gọn / bản cắt (`product.cha`) → link video dài, video đầy đủ → link YouTube của chính nó (`link_youtube`). CHỈ bình luận bài
lên Facebook trong lúc công tắc BẬT: lần quét đầu sau khi tách, mọi thành phẩm đã có trên Facebook (trừ bản rút gọn, vốn đã được theo dõi) bị ghi `bo_qua`
(mốc `moc_tach`); bài thấy lúc công tắc tắt ghi `tat` rồi thành `bo_qua` khi bật lại, KHÔNG bình luận lên bài cũ. Bản ghi ẩn (`an`) không hiện ở danh sách.

LUỒNG: thành phẩm đã đăng Facebook (dấu `publish.dang.facebook`) → lần đầu thấy thì ghi `thay_luc` → sau `fb_binh_luan_cho` phút (tuỳ
chọn của quy trình) mỗi `NHIP` giây thử một lần: cần link YouTube (`link_youtube`), tìm mã bài theo tiêu đề ở bảng
Business Suite, mở bài (chưa có ô bình luận = Facebook còn duyệt / xử lý: thử lại sau), đã có bình luận chứa mã video YouTube thì coi là xong, không thì chuyển
tư cách sang Page, gõ mẫu bình luận (xoay vòng theo mã thành phẩm), ghi `da_bam` NGAY TRƯỚC khi bấm "Đăng bình luận" (từ đó KHÔNG BAO GIỜ tự bình luận lại:
người dùng xác nhận ở `dat_lai`), đọc lại thấy bình luận thì `xong`. Quá `HET_HAN` giây từ `thay_luc` mà chưa xong thì `loi` (Cần chú ý).
`BINH_LUAN_FB=0` tắt luồng nền (test đặt sẵn 0)."""

import hashlib
import json
import logging
import os
import re
import threading
import time
from urllib.parse import parse_qs, urlparse

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "binh_luan_fb.json"
NOI_DUNG = "bình luận link YouTube trên Facebook"
NHIP = 300                     # giây giữa hai lần quét / hai lần thử cùng một bài
LAN_DAU = 200                  # giây sau khi server khởi động
HET_HAN = 4 * 3600             # thử tối đa 4 giờ kể từ lúc thấy bài đã đăng
GIU_NGAY = 30
CHO_O = 40                     # giây chờ ô bình luận hiện ra trên trang bài
CHO_TU_CACH = 25               # giây chờ Facebook đổi tư cách
CHO_HIEN = 30                  # giây chờ bình luận vừa đăng hiện ra
MAC_DINH_CHO = 15              # phút chờ nếu không đọc được tuỳ chọn của quy trình
BAT = os.environ.get("BINH_LUAN_FB", "1") != "0"

_lock = threading.Lock()
_chay = {"dang_chay": False, "bat_dau": None}
_da_bat_luong = False

# ---------------------------------------------------------------- JS (đã dò thật, xem docstring)
_VIS = "const vis=e=>!!(e&&(e.offsetParent||e.getClientRects().length));const gon=e=>((e&&e.innerText)||'').normalize('NFC').replace(/\\u200b/g,'').trim();"
JS_HANG_ID = ("(()=>{" + _VIS + "const login=!!document.querySelector('input[name=email]')||/login/.test(location.pathname);"
              "const r=[...document.querySelectorAll('[role=row]')].map(x=>{const o=x.querySelector('[aria-label^=\"Chọn mục có ID\"]');"
              "const m=o&&(o.getAttribute('aria-label')||'').match(/(\\d{6,})/);return {id:m?m[1]:null,chu:gon(x).replace(/\\n+/g,' | ').slice(0,400)};})"
              ".filter(x=>x.id);return JSON.stringify({login,rows:r});})()")
JS_O = ("(()=>{" + _VIS + "const o=[...document.querySelectorAll('[role=textbox][contenteditable=true]')].filter(e=>vis(e)&&!e.closest('[role=dialog]'))"
        ".find(e=>/^Bình luận dưới tên |^Comment as /.test((e.getAttribute('aria-label')||'').normalize('NFC')));"
        "return o?(o.getAttribute('aria-label')||'').normalize('NFC'):'';})()")
JS_DA_CO = ("(()=>{" + _VIS + "const m=%s;return [...document.querySelectorAll('[role=article], div[aria-label^=\"Bình luận\"], ul li')].filter(vis)"
            ".some(e=>!e.querySelector('[contenteditable=true]')&&(gon(e).includes(m)||[...e.querySelectorAll('a[href]')].some(a=>(a.getAttribute('href')||'').includes(m))));})()")
JS_DA_CO_O_DAU = ("(()=>{" + _VIS + "const m=%s;const e=[...document.querySelectorAll('[role=article], div[aria-label^=\"Bình luận\"], ul li')].filter(vis)"
                  ".find(e=>!e.querySelector('[contenteditable=true]')&&(gon(e).includes(m)||[...e.querySelectorAll('a[href]')].some(a=>(a.getAttribute('href')||'').includes(m))));"
                  "return JSON.stringify({url:location.href.slice(0,120),tag:e?e.tagName+'|'+(e.getAttribute('role')||'')+'|'+(e.getAttribute('aria-label')||'').slice(0,60):null,"
                  "chu:e?gon(e).slice(0,160):null});})()")
JS_MO_CHON = ("(()=>{" + _VIS + "const b=[...document.querySelectorAll('[aria-label=\"Chuyển sang Trang hoặc trang cá nhân khác\"]')].find(vis);"
              "if(!b)return false;b.click();return true;})()")
JS_CHON_TEN = ("(()=>{" + _VIS + "const t=%s;const h=[...document.querySelectorAll('[role=dialog]')].filter(vis).find(x=>/Trang & trang cá nhân của bạn|Your Pages and profiles/.test(gon(x)));"
               "if(!h)return 'khong_hop';const la=[...h.querySelectorAll('span,div')].find(e=>!e.children.length&&gon(e)===t);if(!la)return 'khong_ten';"
               "const c=la.closest('[role=button],[role=link],[role=radio],a,[tabindex]')||la;c.scrollIntoView({block:'center'});c.click();return 'ok';})()")
JS_DONG_HOP = ("(()=>{" + _VIS + "const h=[...document.querySelectorAll('[role=dialog]')].filter(vis).find(x=>/Trang & trang cá nhân của bạn|Your Pages and profiles/.test(gon(x)));"
               "if(!h)return false;const b=[...h.querySelectorAll('[aria-label=\"Đóng\"],[aria-label=\"Close\"]')].find(vis);if(b){b.click();return true;}return false;})()")
JS_GO = ("(()=>{" + _VIS + "const o=[...document.querySelectorAll('[role=textbox][contenteditable=true]')].filter(e=>vis(e)&&!e.closest('[role=dialog]'))"
         ".find(e=>/^Bình luận dưới tên |^Comment as /.test((e.getAttribute('aria-label')||'').normalize('NFC')));if(!o)return false;"
         "o.scrollIntoView({block:'center'});o.focus();document.execCommand('selectAll');return true;})()")
JS_CHU_O = ("(()=>{" + _VIS + "const o=[...document.querySelectorAll('[role=textbox][contenteditable=true]')].filter(e=>vis(e)&&!e.closest('[role=dialog]'))"
            ".find(e=>/^Bình luận dưới tên |^Comment as /.test((e.getAttribute('aria-label')||'').normalize('NFC')));return o?gon(o):null;})()")
JS_BAM_DANG = ("(()=>{" + _VIS + "const b=[...document.querySelectorAll('[aria-label=\"Đăng bình luận\"],[aria-label=\"Comment\"]')].filter(vis)"
               ".find(x=>x.getAttribute('aria-disabled')!=='true');if(!b)return false;b.click();return true;})()")


class ChuaDuoc(Exception):
    """Chưa bình luận được LẦN NÀY (bài chưa hiện, chưa có link YouTube...): thử lại lần sau, chưa phải lỗi."""


class LoiBinhLuan(Exception):
    """Lỗi thật (giao diện đổi, không chuyển được tư cách...): vẫn thử lại tới hạn `HET_HAN`, kèm chẩn đoán."""


# ---------------------------------------------------------------- hàm thuần
def ten_tu_cach(aria: str) -> str:
    """"Bình luận dưới tên Cậu Vàng Review" -> "Cậu Vàng Review"."""
    return re.sub(r"^(Bình luận dưới tên|Comment as)\s+", "", str(aria or "")).strip()


def chon_mau(mau: list, ma: str) -> str:
    """Mẫu bình luận cho thành phẩm `ma`: xoay vòng ổn định theo mã (mỗi bài một mẫu, đỡ lặp y hệt giữa các bài). Hàm thuần."""
    ds = [m for m in mau or [] if "{link}" in str(m)]
    if not ds:
        from backend.tu_dong_hoa.models.quy_trinh import MAU_BINH_LUAN_FB
        ds = [MAU_BINH_LUAN_FB]
    return ds[int(hashlib.sha1(str(ma).encode()).hexdigest(), 16) % len(ds)]


def soan(mau: str, link: str) -> str:
    """Chữ bình luận: thay `{link}` (KHÔNG dùng str.format: mẫu do người dùng gõ có thể có ngoặc nhọn khác). Hàm thuần."""
    return str(mau).replace("{link}", str(link)).strip()


def tim_ma_bai(rows: list, tieu_de: str) -> str | None:
    """Mã bài của bản rút gọn trong các hàng bảng "Đã đăng" của Business Suite ({id, chu}), khớp tiêu đề như kiểm bài đăng; hàng trên cùng (mới nhất) trước.
    Hàm thuần."""
    from backend.tu_dong_hoa.services import kiem_bai_dang
    khoa = kiem_bai_dang.khoa_tieu_de(tieu_de)
    if not khoa:
        return None
    for r in rows or []:
        if khoa in kiem_bai_dang.chuan(r.get("chu")):
            return r.get("id")
    return None


def asset_cua(dich: dict) -> str | None:
    ma = (parse_qs(urlparse((dich or {}).get("url") or "").query).get("asset_id") or [""])[0]
    return ma if ma.isdigit() else None


def binh_luan_bat(opts: dict | None) -> bool:
    """Công tắc «Bình luận link YouTube dưới bài Facebook» của quy trình (`fb_binh_luan_bat`, 29/11/2026). Quy trình chưa đặt (None): theo `fb_ngan` như trước
    khi tách thành công tắc riêng."""
    o = opts or {}
    v = o.get("fb_binh_luan_bat")
    return bool(o.get("fb_ngan")) if v is None else bool(v)


def link_youtube(muc: dict) -> str | None:
    """Link YouTube để bình luận: bản rút gọn / bản cắt từ video dài (`product.cha`) → link của video dài; video đầy đủ → link YouTube của chính nó."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    if ((muc or {}).get("product") or {}).get("cha"):
        return dang.video_dai_cua_shorts(muc).get("link")
    pub = muc.get("publish") if isinstance(muc.get("publish"), dict) else {}
    yt = (pub.get("dang") or {}).get("youtube")
    return yt.get("link") if isinstance(yt, dict) else None


def youtube_rieng_tu(muc: dict) -> bool:
    """Video YouTube sẽ được dẫn link tới (xem `link_youtube`) đang để Riêng tư: bình luận link của nó chỉ đưa người xem tới trang không mở được."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    if ((muc or {}).get("product") or {}).get("cha"):
        return bool(dang.video_dai_cua_shorts(muc).get("rieng_tu"))
    pub = muc.get("publish") if isinstance(muc.get("publish"), dict) else {}
    return ((pub.get("dang") or {}).get("youtube") or {}).get("hien_thi") == "rieng_tu"


def ung_vien(items: list, st: dict, bay_gio: float, cho_phut, bat=lambda m: True) -> list:
    """[(mục, bản ghi)] các thành phẩm đã đăng Facebook cần bình luận LÚC NÀY. Ghi `thay_luc` cho bài mới thấy vào `st` (người gọi lưu). `cho_phut(mục)` = số
    phút chờ sau khi đăng, `bat(mục)` = công tắc bình luận của quy trình (`binh_luan_bat`). Bỏ bài đã xong / đã bấm / lỗi hẳn, bài vừa thử chưa đủ `NHIP` giây,
    và bài KHÔNG lên Facebook trong lúc công tắc bật (xem docstring đầu file: mốc `moc_tach`, trạng thái `tat`). Hàm thuần (trừ ghi vào `st`)."""
    from backend.kho_video.services import kho
    bai = st.setdefault("bai", {})
    moc = st.get("moc_tach")
    ra = []
    for m in items or []:
        pub = m.get("publish") if isinstance(m.get("publish"), dict) else {}
        if not (m.get("product") or kho.la_fb_ngan(m)) or "facebook" not in (pub.get("dang") or {}):
            continue
        on = bool(bat(m))
        x = bai.get(m["id"])
        if x is None:
            goc = {"thay_luc": bay_gio, "lan_thu": 0, "tieu_de": m.get("title") or ""}
            if not moc and not kho.la_fb_ngan(m):
                bai[m["id"]] = {**goc, "trang_thai": "bo_qua", "an": True,
                                "loi": "đã lên Facebook trước khi bình luận link YouTube thành công tắc riêng (29/11/2026)"}
                continue
            if not on:
                bai[m["id"]] = {**goc, "trang_thai": "tat", "an": True}
                continue
            x = bai[m["id"]] = {**goc, "trang_thai": "cho"}
        if x.get("trang_thai") == "tat":
            if on:                                       # bài đã lên lúc công tắc tắt: không bình luận lên bài cũ khi bật lại
                x.update(trang_thai="bo_qua", loi="bài lên Facebook lúc công tắc bình luận của quy trình đang tắt")
            continue
        if x.get("trang_thai") == "cho" and not on:      # tắt công tắc khi bài còn chờ: thôi, bật lại sau cũng không bình luận bài này
            x.update(trang_thai="tat", an=True)
            continue
        if x.get("trang_thai") in ("xong", "da_bam", "loi", "bo_qua"):
            continue
        if bay_gio - float(x.get("thay_luc") or bay_gio) < float(cho_phut(m)) * 60:
            continue
        if x.get("lan_cuoi") and bay_gio - float(x["lan_cuoi"]) < NHIP - 5:
            continue
        ra.append((m, x))
    st.setdefault("moc_tach", bay_gio)
    return ra


# ---------------------------------------------------------------- trạng thái
def _doc() -> dict:
    d = doc_json(FILE, NOI_DUNG) or {}
    d.setdefault("bai", {})
    return d


def _ghi(d: dict) -> None:
    ghi_json(FILE, {"version": 1, **d}, NOI_DUNG)


def lech_tu_cach() -> dict | None:
    """{luc, can, dang} khi lần bình luận trước KHÔNG chuyển được phiên Facebook về tư cách ban đầu (None = bình thường)."""
    with _lock:
        return _doc().get("lech_tu_cach")


def kiem_tu_cach_ca_nhan() -> None:
    """Bộ đăng tài khoản Facebook cá nhân gọi trước khi đăng: phiên còn đang ở tư cách Page (chuyển về thất bại) thì DỪNG, không đăng nhầm dưới tên Page."""
    x = lech_tu_cach()
    if x:
        from backend.tu_dong_hoa.services.dang_trinh_duyet import DangLoi
        raise DangLoi(f"Phiên Facebook có thể vẫn đang ở tư cách «{x.get('dang') or 'Page'}» (lần bình luận link YouTube trước không chuyển về «{x.get('can')}» được): "
                      "mở Facebook trong trình duyệt của AutoReup, chuyển về tài khoản cá nhân, rồi bấm «Đã chuyển về» ở trang Đăng & nơi đăng.")


def sua_tu_cach(url_bai: str | None = None) -> dict:
    """Đưa phiên Facebook về tư cách cá nhân đã ghi (`ten_ca_nhan`) sau một lần chuyển về hỏng: mở một bài (mặc định bài của lần lệch), đọc ô bình luận, khác thì
    chuyển. Được thì bỏ cờ `lech_tu_cach`. Trả {ok, nhat_ky}."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    with _lock:
        d = _doc()
    lech, can = d.get("lech_tu_cach") or {}, (d.get("lech_tu_cach") or {}).get("can") or d.get("ten_ca_nhan")
    url = url_bai or lech.get("url")
    nhat_ky: list = []
    if not can or not url:
        return {"ok": False, "nhat_ky": ["không biết tư cách cần chuyển về hoặc bài để mở"]}
    dang._can_dang_nhap("facebook")
    with kiem_bai_dang._khoa_nen_tang("facebook"):
        with dang._CuaSo("facebook") as cs:
            cs.di_den(url)
            dang_la = ten_tu_cach(_doi(cs, JS_O, CHO_O))
            nhat_ky.append(f"tư cách hiện tại: «{dang_la or 'không đọc được'}»")
            ok = dang_la == can or (bool(dang_la) and _chuyen_tu_cach(cs, can, url, nhat_ky))
    if ok:
        bo_lech_tu_cach()
    return {"ok": ok, "nhat_ky": nhat_ky}


def bo_lech_tu_cach() -> None:
    with _lock:
        d = _doc()
        d.pop("lech_tu_cach", None)
        _ghi(d)


# ---------------------------------------------------------------- trên trình duyệt
def _doi(cs, bieu_thuc, han_giay, buoc_nghi=1.0):
    han = time.time() + han_giay
    while True:
        kq = cs.js(bieu_thuc)
        if kq or time.time() >= han:
            return kq
        time.sleep(buoc_nghi)


def _phim(cs, key: str, code: str, ma: int, modifiers: int = 0) -> None:
    for kieu in ("keyDown", "keyUp"):
        cs.cdp.call("Input.dispatchKeyEvent", {"type": kieu, "key": key, "code": code, "windowsVirtualKeyCode": ma, "nativeVirtualKeyCode": ma,
                                               "modifiers": modifiers}, session=cs.sid)


def _xoa_o(cs) -> bool:
    """Xoá sạch chữ trong ô bình luận bằng phím THẬT (Ctrl+A rồi Backspace): ô của Facebook (Lexical) không nhận `execCommand('delete')` (đã thử thật
    28/11/2026: ô còn nguyên 64 ký tự, rồi lúc chuyển tư cách trang hỏi "Rời khỏi trang?" làm hỏng bước chuyển về). True nếu ô đã trống."""
    for _ in range(3):
        if not cs.js(JS_GO):
            return False
        _phim(cs, "a", "KeyA", 65, 2)                            # 2 = Ctrl
        _phim(cs, "Backspace", "Backspace", 8)
        time.sleep(0.8)
        if not (cs.js(JS_CHU_O) or ""):
            return True
    return False


def _bo_hoi_roi_trang(cs) -> None:
    """Hộp "Rời khỏi trang?" (ô còn chữ chưa gửi) chặn điều hướng / đổi tư cách: đồng ý nếu đang mở."""
    try:
        cs.cdp.call("Page.handleJavaScriptDialog", {"accept": True}, session=cs.sid, timeout=3)
    except Exception:
        pass


def _chuyen_tu_cach(cs, ten: str, url_bai: str, nhat_ky: list) -> bool:
    """Chuyển phiên sang tư cách `ten` qua hộp "Trang & trang cá nhân của bạn" cạnh ô bình luận, mở lại bài và đọc lại ô. True nếu ô đã là "Bình luận dưới tên <ten>"."""
    if ten_tu_cach(cs.js(JS_O)) == ten:
        return True
    if not cs.js(JS_MO_CHON):
        nhat_ky.append("không thấy nút Chuyển sang Trang hoặc trang cá nhân khác")
        return False
    time.sleep(2.5)
    kq = cs.js(JS_CHON_TEN % json.dumps(ten))
    nhat_ky.append(f"chọn «{ten}» trong hộp tư cách: {kq}")
    if kq != "ok":
        cs.js(JS_DONG_HOP)
        return False
    time.sleep(6)                                                # Facebook tải lại theo tư cách mới (có thể đưa sang trang khác)
    _bo_hoi_roi_trang(cs)
    cs.di_den(url_bai)                                           # LUÔN mở lại đúng bài: các bước sau (kiểm đã có bình luận, gõ) phải ở trên bài này
    han = time.time() + max(CHO_TU_CACH, CHO_O)
    while True:
        dang_la = ten_tu_cach(cs.js(JS_O))
        if dang_la == ten or time.time() >= han:
            break
        time.sleep(1.5)
    nhat_ky.append(f"sau khi mở lại bài, ô bình luận là: «{cs.js(JS_O) or 'không thấy'}»")
    return dang_la == ten


def binh_luan_tren_trang(dich: dict, ma_bai: str, chu: str, ma_yt: str, chay_thu: bool = False, khi_bam=None) -> dict:
    """Mở bài `ma_bai` của Page `dich`, bình luận `chu` dưới tên Page. Trả {ket_qua: xong | da_co | chay_thu, nhat_ky}. `khi_bam()` được gọi NGAY TRƯỚC khi bấm
    "Đăng bình luận" (điểm không quay lại). Bài chưa hiện thì ChuaDuoc; lỗi giao diện thì LoiBinhLuan (kèm nhật ký). Luôn chuyển về tư cách ban đầu."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    asset = asset_cua(dich)
    if not asset or not str(ma_bai).isdigit():
        raise LoiBinhLuan("nơi đăng không phải Page có asset_id, hoặc mã bài không hợp lệ")
    ten_page = str(dich.get("ten_kenh") or dich.get("ten") or "").strip()
    url_bai = f"https://www.facebook.com/{asset}_{ma_bai}"
    nhat_ky: list = []
    dang._can_dang_nhap("facebook")
    with kiem_bai_dang._khoa_nen_tang("facebook"):
        with dang._CuaSo("facebook") as cs:
            cs.di_den(url_bai)
            aria = _doi(cs, JS_O, CHO_O)
            if not aria:
                raise ChuaDuoc("bài chưa có ô bình luận (Facebook còn duyệt / xử lý video, hoặc bài chưa hiện)")
            ten_dau = ten_tu_cach(aria)
            nhat_ky.append(f"tư cách ban đầu: «{ten_dau}»")
            if cs.js(JS_DA_CO % json.dumps(ma_yt)):
                nhat_ky.append(f"thấy bình luận có sẵn: {cs.js(JS_DA_CO_O_DAU % json.dumps(ma_yt))}")
                return {"ket_qua": "da_co", "nhat_ky": nhat_ky}
            da_chuyen = False
            try:
                if ten_dau != ten_page:
                    if not _chuyen_tu_cach(cs, ten_page, url_bai, nhat_ky):
                        raise LoiBinhLuan(f"không chuyển được sang tư cách Page «{ten_page}»")
                    da_chuyen = True
                    if cs.js(JS_DA_CO % json.dumps(ma_yt)):
                        nhat_ky.append(f"thấy bình luận có sẵn: {cs.js(JS_DA_CO_O_DAU % json.dumps(ma_yt))}")
                        return {"ket_qua": "da_co", "nhat_ky": nhat_ky}
                if not cs.js(JS_GO):
                    raise LoiBinhLuan("không bấm được vào ô bình luận")
                cs.cdp.call("Input.insertText", {"text": chu}, session=cs.sid)
                time.sleep(1.5)
                trong_o = cs.js(JS_CHU_O) or ""
                nhat_ky.append(f"ô bình luận sau khi gõ: {len(trong_o)} ký tự")
                if ma_yt not in trong_o:
                    raise LoiBinhLuan("chữ không vào ô bình luận")
                if chay_thu:
                    nhat_ky.append("đã xoá chữ thử" if _xoa_o(cs) else f"CHƯA xoá được chữ thử (ô còn {len(cs.js(JS_CHU_O) or '')} ký tự)")
                    return {"ket_qua": "chay_thu", "nhat_ky": nhat_ky}
                if khi_bam:
                    khi_bam()
                if not cs.js(JS_BAM_DANG):
                    raise LoiBinhLuan("không thấy nút Đăng bình luận (đã ghi là đã bấm: kiểm tra trên Facebook)")
                if not _doi(cs, JS_DA_CO % json.dumps(ma_yt), CHO_HIEN, 1.5):
                    raise LoiBinhLuan("đã bấm Đăng bình luận nhưng chưa thấy bình luận hiện ra (kiểm tra trên Facebook)")
                return {"ket_qua": "xong", "nhat_ky": nhat_ky}
            finally:
                if da_chuyen:
                    ve = False
                    try:
                        if cs.js(JS_CHU_O):                      # còn chữ (lỗi giữa chừng): xoá để trang không hỏi "Rời khỏi trang?"
                            _xoa_o(cs)
                        _bo_hoi_roi_trang(cs)
                        ve = _chuyen_tu_cach(cs, ten_dau, url_bai, nhat_ky)
                    except Exception as e:
                        nhat_ky.append(f"lỗi khi chuyển về: {type(e).__name__}")
                    with _lock:
                        d = _doc()
                        if ve:
                            d.pop("lech_tu_cach", None)
                            d["ten_ca_nhan"] = ten_dau
                        else:
                            d["lech_tu_cach"] = {"luc": time.time(), "can": ten_dau, "dang": ten_page, "url": url_bai}
                        _ghi(d)
                    nhat_ky.append("đã chuyển về tư cách ban đầu" if ve else "KHÔNG chuyển về được tư cách ban đầu")


def _tim_ma_bai(dich: dict, tieu_de: str) -> str | None:
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    asset = asset_cua(dich)
    if not asset:
        return None
    with kiem_bai_dang._khoa_nen_tang("facebook"):
        with dang._CuaSo("facebook") as cs:
            cs.di_den(kiem_bai_dang.FB_URL_PAGE.format(asset=asset))
            han, tt = time.time() + 45, {}
            while time.time() < han:
                tt = json.loads(cs.js(JS_HANG_ID) or "{}")
                if tt.get("login"):
                    raise LoiBinhLuan("phiên đăng nhập Facebook đã hết hạn")
                if tt.get("rows"):
                    time.sleep(2)
                    tt = json.loads(cs.js(JS_HANG_ID) or "{}") or tt
                    break
                time.sleep(1.5)
    return tim_ma_bai(tt.get("rows") or [], tieu_de)


# ---------------------------------------------------------------- một lượt
def _tuy_chon(muc: dict) -> dict:
    try:
        from backend.tu_dong_hoa.services import quy_trinh
        return (quy_trinh.lookup(name=(muc.get("product") or {}).get("workflow") or "") or {}).get("options") or {}
    except Exception:
        return {}


def _xu_ly(muc: dict, x: dict, bay_gio: float) -> None:
    """Thử bình luận cho MỘT bản rút gọn; cập nhật bản ghi `x` (người gọi lưu)."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    x["lan_cuoi"] = bay_gio
    x["lan_thu"] = int(x.get("lan_thu") or 0) + 1
    pub = muc.get("publish") or {}
    dich_id = (pub.get("muc_tieu") or {}).get("facebook") or ((pub.get("dang_do") or {}).get("facebook") or {}).get("dich") or pub.get("page")
    dich = next((d for d in dang.danh_sach_dich() if d.get("id") == dich_id), None)
    try:
        if not dich or dich.get("nen_tang") != "facebook" or dich.get("loai") != "page":
            x.update(trang_thai="bo_qua", loi="bài không đăng lên Page Facebook (chỉ bình luận được dưới tên Page)")
            return
        if youtube_rieng_tu(muc):
            x.update(trang_thai="bo_qua", loi="video trên YouTube để Riêng tư nên không bình luận link (người xem bấm vào không mở được)")
            return
        ma_yt = kiem_bai_dang.ma_youtube(link_youtube(muc))
        if not ma_yt:
            raise ChuaDuoc(("video dài" if (muc.get("product") or {}).get("cha") else "video") + " chưa có link YouTube (kiểm bài đăng sẽ tự tìm theo tiêu đề)")
        if not x.get("ma_bai"):
            x["ma_bai"] = _tim_ma_bai(dich, muc.get("title") or x.get("tieu_de") or "")
            if not x["ma_bai"]:
                raise ChuaDuoc("chưa thấy bài trong bảng Đã đăng của Business Suite")
        chu = soan(chon_mau(_tuy_chon(muc).get("fb_binh_luan"), muc["id"]), f"https://youtu.be/{ma_yt}")
        x.update(noi_dung=chu, link_yt=f"https://youtu.be/{ma_yt}")

        def khi_bam():
            x.update(trang_thai="da_bam", da_bam_luc=time.time())
            with _lock:
                d = _doc()
                d["bai"][muc["id"]] = {**d["bai"].get(muc["id"], {}), **x}
                _ghi(d)
        kq = binh_luan_tren_trang(dich, x["ma_bai"], chu, ma_yt, khi_bam=khi_bam)
        x.update(trang_thai="xong", xong_luc=time.time(), loi=None, nhat_ky=kq["nhat_ky"][-8:], da_co=kq["ket_qua"] == "da_co")
    except ChuaDuoc as e:
        x.update(loi=str(e)[:300], cho_vi=str(e)[:300])
    except Exception as e:
        x["loi"] = f"{type(e).__name__}: {str(e)[:400]}"
    if x.get("trang_thai") == "cho" and bay_gio - float(x.get("thay_luc") or bay_gio) > HET_HAN:
        x["trang_thai"] = "loi"


def quet(bay_gio: float | None = None) -> dict:
    """Một lượt: thử bình luận cho mọi bản rút gọn tới hạn. Trả {xong, cho, loi}."""
    from backend.kho_video.services import kho
    bay_gio = time.time() if bay_gio is None else bay_gio
    if lech_tu_cach():                                           # lần trước chuyển về hỏng: sửa trước; chưa sửa được thì KHÔNG bình luận thêm (chuyển tiếp chỉ làm rối)
        try:
            if not sua_tu_cach()["ok"]:
                return {"lech_tu_cach": 1}
        except Exception:
            return {"lech_tu_cach": 1}
    with _lock:
        st = _doc()
    nho: dict = {}                                               # tuỳ chọn theo tên quy trình, đọc một lần mỗi lượt

    def tuy_chon(m: dict) -> dict:
        ten = (m.get("product") or {}).get("workflow") or ""
        if ten not in nho:
            nho[ten] = _tuy_chon(m)
        return nho[ten]
    cho_phut = lambda m: int(tuy_chon(m).get("fb_binh_luan_cho") or MAC_DINH_CHO)   # noqa: E731
    items = kho.list_items()
    ds = ung_vien(items, st, bay_gio, cho_phut, bat=lambda m: binh_luan_bat(tuy_chon(m)))
    for m, x in ds:
        if x.get("trang_thai") != "cho":
            continue
        _xu_ly(m, x, bay_gio)
    # Chỉ dọn bản ghi cũ khi thành phẩm KHÔNG còn trong Kho: dọn cả bản ghi của bài còn đó thì lần quét sau thấy nó như bài mới và bình luận lên bài cũ
    con = {i.get("id") for i in items}
    xoa = [k for k, x in st["bai"].items() if bay_gio - float(x.get("thay_luc") or bay_gio) > GIU_NGAY * 86400 and k not in con]
    for k in xoa:
        del st["bai"][k]
    with _lock:
        moi = _doc()
        for k, x in st["bai"].items():
            if k in moi["bai"] and moi["bai"][k].get("trang_thai") == "da_bam" and x.get("trang_thai") == "cho":
                continue                                         # khi_bam đã ghi "da_bam" giữa chừng: không ghi đè bằng bản cũ
            moi["bai"][k] = {**moi["bai"].get(k, {}), **x}
        for k in xoa:                                            # trước 29/11/2026 chỉ xoá ở bản `st` nên bản ghi cũ không bao giờ bị dọn
            moi["bai"].pop(k, None)
        moi["moc_tach"] = moi.get("moc_tach") or st.get("moc_tach")
        _ghi(moi)
    dem = {}
    for x in st["bai"].values():
        dem[x.get("trang_thai")] = dem.get(x.get("trang_thai"), 0) + 1
    return dem


# ---------------------------------------------------------------- API
def trang_thai() -> dict:
    with _lock:
        d = _doc()
        chay = dict(_chay)
    ds = sorted(({"ma": k, **v} for k, v in d["bai"].items() if not v.get("an")), key=lambda x: -float(x.get("thay_luc") or 0))
    return {"bai": ds[:50], "lech_tu_cach": d.get("lech_tu_cach"), "ten_ca_nhan": d.get("ten_ca_nhan"), "bat": BAT, "nhip": NHIP, **chay}


def dat_lai(ma: str, da_len: bool) -> dict:
    """Người dùng xem Facebook rồi xác nhận bài "đã bấm" (`da_bam`) hay lỗi: da_len = True thì `xong`, False thì về `cho` để thử lại (bản ghi lỗi cũng vậy)."""
    with _lock:
        d = _doc()
        x = d["bai"].get(ma)
        if not x:
            from fastapi import HTTPException
            raise HTTPException(404, "Không có bài này trong danh sách bình luận.")
        if da_len:
            x.update(trang_thai="xong", xong_luc=time.time(), loi=None, xac_nhan_tay=True)
        else:
            x.update(trang_thai="cho", loi=None, lan_cuoi=None, thay_luc=time.time() - 24 * 3600)   # thử ngay lượt tới, đủ hạn chờ
        _ghi(d)
        return {"ma": ma, **x}


def chay_thu(dich_id: str, ma_bai: str, link: str) -> dict:
    """Chạy thử trên một bài có sẵn: chuyển sang tư cách Page, gõ bình luận, KHÔNG bấm Đăng, xoá chữ, chuyển về. Trả {ket_qua, nhat_ky} hoặc {loi, nhat_ky}."""
    from fastapi import HTTPException
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    dich = next((d for d in dang.danh_sach_dich() if d.get("id") == dich_id), None)
    if not dich or dich.get("nen_tang") != "facebook" or dich.get("loai") != "page":
        raise HTTPException(400, "Chỉ chạy thử được với nơi đăng là Page Facebook.")
    if not re.fullmatch(r"\d{6,25}", str(ma_bai or "")):
        raise HTTPException(400, "Mã bài không hợp lệ (dãy số trong Business Suite).")
    ma_yt = kiem_bai_dang.ma_youtube(link)
    if not ma_yt:
        raise HTTPException(400, "Link YouTube không hợp lệ.")
    chu = soan(chon_mau([], ma_bai), f"https://youtu.be/{ma_yt}")
    try:
        return binh_luan_tren_trang(dich, ma_bai, chu, ma_yt, chay_thu=True)
    except (ChuaDuoc, LoiBinhLuan) as e:
        return {"loi": str(e), "nhat_ky": []}


def chay_nen() -> dict:
    with _lock:
        if _chay["dang_chay"]:
            return dict(_chay)
        _chay.update(dang_chay=True, bat_dau=time.time())

    def chay():
        try:
            quet()
        except Exception:
            log.exception("Bình luận Facebook: lỗi")
        finally:
            with _lock:
                _chay["dang_chay"] = False
    threading.Thread(target=chay, name="binh-luan-fb-tay", daemon=True).start()
    return dict(_chay)


def _vong() -> None:
    time.sleep(LAN_DAU)
    while True:
        try:
            with _lock:
                ban = _chay["dang_chay"]
                if not ban:
                    _chay.update(dang_chay=True, bat_dau=time.time())
            if not ban:
                try:
                    quet()
                finally:
                    with _lock:
                        _chay["dang_chay"] = False
        except Exception:
            log.exception("Bình luận Facebook: lỗi vòng nền")
        time.sleep(NHIP)


def start() -> None:
    """Gọi trong `lifespan`. `BINH_LUAN_FB=0` thì không bật luồng nền."""
    global _da_bat_luong
    if _da_bat_luong or not BAT:
        return
    _da_bat_luong = True
    threading.Thread(target=_vong, name="binh-luan-fb", daemon=True).start()
