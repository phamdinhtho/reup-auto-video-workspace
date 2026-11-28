"""Hạn chế và chế độ hiển thị của bài YouTube đã đăng (28/11/2026, người dùng đồng ý mục 2 của kế hoạch nâng cấp: Facebook có hàng nghìn lượt xem trong
khi YouTube và TikTok đều 0, cần biết có bị chặn không). CHỈ ĐỌC, không bấm hay gõ gì trên nền tảng.

Đọc bảng YouTube Studio > Nội dung của từng kênh nơi đăng (cột "Thông báo" = hạn chế, "Chế độ hiển thị", "Lượt xem"). Phiên YouTube chỉ có MỘT kênh đang
hoạt động nên phải chuyển kênh như bộ đăng (`dang_trinh_duyet._yt_mo_kenh`): chạy TRONG server, giữ khoá trình duyệt YouTube
(`kiem_bai_dang._khoa_nen_tang`) để không giẫm lên việc đăng. Chạy cùng lần đo lượt xem mỗi sáng (`luot_xem.do`) hoặc bấm tay.

Đã dò thật 28/11/2026 (5 kênh): cột là `tablecell-video` ("thời lượng / tiêu đề / mô tả"), `tablecell-restrictions` ("—" = không có; "Bị chặn một phần",
"Quá trình kiểm tra sắp bắt đầu"...), `tablecell-visibility` ("Công khai", "Bản nháp", "Đang chờ xử lý"...), `tablecell-views`. Mọi bài AutoReup đăng lúc đó
đều "—" + "Công khai" + 0 lượt xem: không bị chặn, chỉ là chưa được đề xuất. TikTok Studio KHÔNG có trường hạn chế nào trong danh sách bài (chỉ `status`,
`visibility`, `in_review` mà `kiem_bai_dang` đã dùng) nên không đọc ở đây.

BẪY (lượt chạy thật đầu tiên 28/11/2026): chữ YouTube Studio trả về ở dạng NFD (dấu tách rời: "a" + U+0301), nên "kiểm tra" viết NFC không bao giờ khớp và
"Quá trình kiểm tra sắp bắt đầu" bị báo thành hạn chế. Mọi chữ đọc từ trang đi qua `_nfc` trước khi so."""

import json
import logging
import re
import threading
import time
import unicodedata
from urllib.parse import urlparse

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "suc_khoe_bai.json"
NOI_DUNG = "hạn chế của bài YouTube đã đăng"
TRANG_CHO = 45                 # giây chờ bảng Nội dung có hàng sau khi đã mở đúng kênh
HANG_TOI_DA = 30               # số hàng đầu (mới nhất) đọc ở mỗi kênh
URL_NOI_DUNG = ("https://studio.youtube.com/channel/{kenh}/videos/upload?filter=%5B%5D"
                "&sort=%7B%22columnType%22%3A%22date%22%2C%22sortOrder%22%3A%22DESCENDING%22%7D")
YT_JS_CO_BANG = ("!!document.querySelector('ytcp-video-row') || /Không có nội dung|No content|chưa tải video/i.test((document.body && document.body.innerText) || '')")
_JS_DOC = r"""(() => {
  const gon = e => (e.innerText || '').replace(/​/g, '').trim();
  const rows = [...document.querySelectorAll('ytcp-video-row')].slice(0, %d).map(r =>
    [...r.querySelectorAll('[class*=tablecell-]')].map(c => [((c.className + '').match(/tablecell-[a-z-]+/) || [''])[0], gon(c).replace(/\n+/g, ' / ').slice(0, 200)]));
  return JSON.stringify({ rows, url: location.host + location.pathname });
})()""" % HANG_TOI_DA
KHONG_CO = ("", "—", "-", "–", "không có", "none")
TB_DANG_KIEM = re.compile(r"kiểm tra|checking|check", re.I)                 # "Quá trình kiểm tra sắp bắt đầu", "Đang kiểm tra": chưa phải hạn chế
CHE_DO_CONG_KHAI = ("công khai", "public")
CHE_DO_TAM = re.compile(r"đang chờ xử lý|đang xử lý|đã lên lịch|processing|scheduled", re.I)   # sẽ tự công khai: chưa báo

_lock = threading.Lock()
_chay = {"dang_chay": False, "bat_dau": None}


# ---------------------------------------------------------------- hàm thuần
def _nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s or "")).strip()


def tach_hang(o: list) -> dict:
    """Một hàng của bảng Nội dung ([[lớp ô, chữ], ...]) thành {tieu_de, thong_bao, che_do, xem}; `thong_bao` rỗng = không có hạn chế."""
    from backend.tu_dong_hoa.services.luot_xem import so_tu_chu
    m = {c: _nfc(t) for c, t in o or [] if c}
    phan = [p.strip() for p in (m.get("tablecell-video") or "").split(" / ")]
    tieu_de = phan[1] if len(phan) > 1 and re.match(r"^\d+(:\d{2})+$", phan[0]) else phan[0]
    tb = (m.get("tablecell-restrictions") or "").strip()
    return {"tieu_de": tieu_de, "thong_bao": "" if tb.lower() in KHONG_CO else tb, "che_do": (m.get("tablecell-visibility") or "").strip(),
            "xem": so_tu_chu(m.get("tablecell-views"))}


def van_de(h: dict) -> str | None:
    """Câu nói vấn đề của một hàng (đã `tach_hang`), None nếu ổn: có hạn chế thật, hoặc chế độ hiển thị không công khai mà cũng không phải trạng thái tạm."""
    tb = _nfc(h.get("thong_bao"))
    if tb and not TB_DANG_KIEM.search(tb):
        return f"bị hạn chế: {tb}"
    cd = _nfc(h.get("che_do"))
    if cd and cd.lower() not in CHE_DO_CONG_KHAI and not CHE_DO_TAM.search(cd):
        return f"chưa công khai ({cd})"
    return None


def tong_hop(kenh: list, tieu_de_autoreup: list) -> dict:
    """{so_kenh, so_bai, han_che: [{kenh, tieu_de, van_de}], xem}: chỉ xét hàng của bài DO AUTOREUP đăng (khớp tiêu đề như kiểm bài đăng), bài cũ của kênh
    không tính. Hàm thuần."""
    from backend.tu_dong_hoa.services import kiem_bai_dang
    khoa = [k for k in (kiem_bai_dang.khoa_tieu_de(t) for t in tieu_de_autoreup) if k]
    so_bai, ds, xem = 0, [], 0
    for k in kenh:
        for h in k.get("hang") or []:
            c = kiem_bai_dang.chuan(h.get("tieu_de"))
            if not any(x in c or (c and c in x) for x in khoa):
                continue
            so_bai += 1
            xem += int(h.get("xem") or 0)
            v = van_de(h)
            if v:
                ds.append({"kenh": k.get("ten") or "", "tieu_de": h.get("tieu_de") or "", "van_de": v})
    return {"so_kenh": len(kenh), "so_bai": so_bai, "han_che": ds, "xem": xem}


# ---------------------------------------------------------------- đọc trên YouTube Studio
def _doc_youtube(dich: dict) -> list:
    """Các hàng (đã `tach_hang`) của bảng Nội dung của một kênh YouTube nơi đăng."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    m = dang.YT_KENH.match(urlparse(dich.get("url") or "").path)
    if not m:
        raise kiem_bai_dang._KhongKiem("link kênh YouTube đã lưu không hợp lệ")
    dang._can_dang_nhap("youtube")
    with kiem_bai_dang._khoa_nen_tang("youtube"):
        with dang._CuaSo("youtube") as cs:
            dang._yt_mo_kenh(cs, dich, URL_NOI_DUNG.format(kenh=m.group(1)), YT_JS_CO_BANG,
                             "Không mở được trang Nội dung của YouTube Studio (mạng chậm hoặc giao diện đã đổi).")
            han, tt = time.time() + TRANG_CHO, {}
            while time.time() < han:
                tt = json.loads(cs.js(_JS_DOC) or "{}")
                if tt.get("rows"):
                    time.sleep(2.0)                              # các cột số liệu điền sau hàng
                    tt = json.loads(cs.js(_JS_DOC) or "{}")
                    break
                time.sleep(1.5)
    return [tach_hang(o) for o in tt.get("rows") or []]


def kiem(tieu_de_autoreup: list | None = None) -> dict:
    """Đọc mọi kênh YouTube nơi đăng, lưu và trả {luc, kenh: [{ten, hang}], loi, tom_tat}. Lỗi của một kênh không làm hỏng kênh khác.
    `tieu_de_autoreup`: tiêu đề các bài AutoReup đã đăng YouTube (mặc định lấy từ sổ bài của `luot_xem`)."""
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    if tieu_de_autoreup is None:
        tieu_de_autoreup = _tieu_de_tu_so()
    kq = {"luc": time.time(), "kenh": [], "loi": {}}
    for d in dang.danh_sach_dich():
        if d.get("nen_tang") != "youtube":
            continue
        try:
            kq["kenh"].append({"dich": d.get("id"), "ten": d.get("ten") or "", "hang": _doc_youtube(d)})
        except Exception as e:
            kq["loi"][d.get("ten") or d.get("id") or "?"] = f"{type(e).__name__}: {str(e)[:200]}"
    kq["tom_tat"] = tong_hop(kq["kenh"], tieu_de_autoreup)
    with _lock:
        ghi_json(FILE, {"version": 1, **kq}, NOI_DUNG)
    return kq


def _tieu_de_tu_so() -> list:
    try:
        from backend.tu_dong_hoa.services import luot_xem
        return [x.get("title") or "" for x in (luot_xem._doc().get("bai") or {}).values() if "youtube" in (x.get("nen_tang") or {})]
    except Exception:
        return []


def da_luu() -> dict:
    """Lần đọc gần nhất đã lưu ({} nếu chưa có), kèm trạng thái đang chạy."""
    with _lock:
        d = doc_json(FILE, NOI_DUNG) or {}
        return {**{k: d.get(k) for k in ("luc", "loi", "tom_tat")}, **_chay}


def chay_nen() -> dict:
    """Bấm tay: đọc ở luồng nền; đang đọc thì không chạy thêm."""
    with _lock:
        if _chay["dang_chay"]:
            return dict(_chay)
        _chay.update(dang_chay=True, bat_dau=time.time())

    def chay():
        try:
            kiem()
        except Exception:
            log.exception("Hạn chế bài YouTube: lỗi")
        finally:
            with _lock:
                _chay["dang_chay"] = False
    threading.Thread(target=chay, name="suc-khoe-bai", daemon=True).start()
    return dict(_chay)
