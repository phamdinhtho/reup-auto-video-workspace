"""Đăng thành phẩm lên YouTube / Facebook bằng một cửa sổ Edge/Chrome THẬT (hồ sơ riêng, đăng nhập một lần).

Khác `gui_studio` (đẩy file sang Social Content Studio để người duyệt rồi đăng), ở đây AutoReup tự mở trình duyệt, vào
đúng kênh/page đã lưu và thao tác upload + đăng như người dùng, bằng DevTools, giống cách `ai/chat_web` điều khiển DeepSeek.

- **Nơi đăng** (`data/dich_dang.json`): kênh YouTube (`https://studio.youtube.com/channel/UC...`) hoặc page Facebook do người dùng
  lưu trước. Link được chuẩn hoá chặt ở `chuan_hoa_url` (đúng host, đúng dạng) và địa chỉ dùng để điều hướng luôn do server dựng
  lại từ mã kênh đã kiểm tra, không bao giờ đi tới URL tuỳ ý.
- **Đăng nhập**: mỗi nền tảng một hồ sơ riêng `data/login/dang-<nền tảng>/`; cửa sổ đăng nhập mở KHÔNG có cổng gỡ lỗi (có cổng thì
  Google báo "trình duyệt không an toàn", đã đo ở chat_web), người dùng tự đóng cửa sổ khi xong rồi ta mở lại bằng DevTools để
  kiểm tra phiên. Cookie/token nằm trong hồ sơ trình duyệt, không đọc, không log.
- **Hàng đợi nền**: việc đăng mất vài phút mỗi video nên chạy ở một luồng riêng, mỗi lần một video (cùng hồ sơ trình duyệt);
  quy trình theo lịch chỉ xếp hàng rồi đi tiếp. Kết quả ghi vào dấu `publish` của mục Kho với `via = "browser"` để tự đồng bộ
  của Studio không đụng tới. Một video không đăng hai lần lên cùng nơi đăng (có link rồi thì bỏ qua, trừ khi `force`).

Giao diện YouTube Studio đổi thì chỉnh các bộ chọn ở đầu phần "YouTube"; mọi bước dừng bằng thông báo tiếng Việt nêu rõ đang kẹt ở đâu.
Hiện cửa sổ khi chạy: mặc định thấy được; đặt DANG_AN_CUA_SO=1 để đặt ngoài màn hình.
"""

import base64
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import parse_qs, quote, urlparse

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.ai.services import chat_web, dich, loc_nhay_cam
from backend.shared.trinh_duyet import trinh_duyet_chung
from backend.database.luu_tru import doc_json, ghi_json, tao_ma_moi
from backend.kho_video.services import kho as lib
from backend.kho_video.services import chuoi_phan
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet


DICH_FILE = Path(os.environ.get("DANG_DICH_FILE") or THU_MUC_DU_LIEU / "dich_dang.json")
PROFILE_ROOT = chat_web.PROFILE_ROOT
ANH_DIR = Path(os.environ.get("DANG_ANH_DIR") or THU_MUC_DU_LIEU / "dich_dang")      # logo của từng nơi đăng: <mã>.png
AN_CUA_SO = os.environ.get("DANG_AN_CUA_SO", "0") == "1"
NEN_TANG = {
    "youtube": {"ten": "YouTube", "ho_so": "dang-youtube", "trang_chu": "https://studio.youtube.com/"},
    "facebook": {"ten": "Facebook", "ho_so": "dang-facebook", "trang_chu": "https://www.facebook.com/"},
    "tiktok": {"ten": "TikTok", "ho_so": "dang-tiktok", "trang_chu": "https://www.tiktok.com/tiktokstudio"},
}
TT_HOSTS = ("tiktok.com", "www.tiktok.com")
TT_HANDLE = re.compile(r"^/@([A-Za-z0-9._]{2,24})/?$")
TT_UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload"
TT_MO_TA_TOI_DA = 2000
FB_HOSTS = ("facebook.com", "www.facebook.com", "web.facebook.com", "business.facebook.com")
SAN_SANG = ("youtube", "facebook", "tiktok")      # nền tảng đã có bộ đăng
# Thứ tự ĐĂNG của một thành phẩm khi chọn nhiều nơi (người dùng chốt 11/11/2026: "studio đăng ưu tiên TikTok, YouTube, Facebook nếu có"): `xep_hang` sắp lại nơi đăng theo thứ tự này
# bất kể thứ tự tick hay thứ tự trong cấu hình quy trình. Nền tảng không được chọn thì bỏ qua; nền tảng mới chưa có trong danh sách thì đăng sau cùng.
THU_TU_DANG = ("tiktok", "youtube", "facebook")


def thu_tu_dang(nen_tang: str) -> int:
    return THU_TU_DANG.index(nen_tang) if nen_tang in THU_TU_DANG else len(THU_TU_DANG)
FB_LOAI = ("page", "ca_nhan")           # Facebook: page (Meta Business Suite, cần asset_id) hoặc tài khoản cá nhân đang đăng nhập
FB_PAGE_URL = "https://business.facebook.com/latest/reels_composer?asset_id={}"
FB_CA_NHAN_URL = "https://www.facebook.com/reels/create"
FB_BUOC_TIEP = ("tiếp", "tiếp tục", "next", "continue")                      # nút sang bước kế (chữ đã chuẩn hoá; giao diện tiếng Việt hoặc Anh)
FB_XONG = ("xong", "done")                                                         # nút đóng hộp thoại "Đang xử lý thước phim" của Business Suite sau khi đăng
FB_BUOC_CUOI = ("chia sẻ", "đăng", "share", "post", "publish", "tải lên", "upload")   # nút cuối: bấm là đăng
FB_QUAY_LAI = ("quay lại", "back")                                                  # nút về bước trước ở chân trình soạn thước phim của Business Suite
# Mô tả đã vào BÀI chưa, đọc ở bước Chia sẻ của trình soạn thước phim (Page, Business Suite). Đo thật 22/11/2026: ô Mô tả (Draft.js) chỉ chép chữ vào bài
# khi ô MẤT FOCUS; ở bước Chia sẻ, thành phần `ReelComposerBYOABottomSheet` nhận bài qua prop `videoDescription` (EditorState của Draft.js), và khung xem
# trước KHÔNG hiện chữ mô tả trên trang nên không đọc được bằng DOM. Trả 'co' | 'thieu' | 'khong_thay' (không thấy prop này: Facebook đã đổi bên trong).
FB_JS_MO_TA_BAI = """(() => {
    const n = s => (s || '').normalize('NFC').replace(/[^\\p{L}\\p{N}]/gu, '');
    const goc = [...document.querySelectorAll('div')].find(e => Object.keys(e).some(k => k.startsWith('__reactFiber')));
    if (!goc) return 'khong_thay';
    let f = goc[Object.keys(goc).find(k => k.startsWith('__reactFiber'))];
    while (f.return) f = f.return;
    const ds = [], st = [f];
    let dem = 0;
    while (st.length && dem < 200000) {
        const x = st.pop(); dem++;
        const p = x.memoizedProps, v = (p && typeof p === 'object') ? p.videoDescription : null;
        if (v && typeof v.getCurrentContent === 'function') { try { ds.push(n(v.getCurrentContent().getPlainText())); } catch (e) {} }
        if (x.sibling) st.push(x.sibling);
        if (x.child) st.push(x.child);
    }
    if (!ds.length) return 'khong_thay';
    return ds.some(s => s.includes(__CAN__)) ? 'co' : 'thieu';
})()"""
YT_KENH = re.compile(r"^/channel/(UC[A-Za-z0-9_-]{22})(?:/|$)")
MAX_DICH = 20
MAX_TEN = 60
TIEU_DE_TOI_DA = 100            # giới hạn của YouTube
MO_TA_TOI_DA = 4900             # YouTube cho 5000, chừa chỗ
FB_MO_TA_TOI_DA = 2000          # mô tả Reels (tiêu đề + mô tả)
DUOI_CHAP_NHAN = ("mp4", "mov", "m4v")
HIEN_THI = {"cong_khai": "PUBLIC", "khong_cong_khai": "UNLISTED", "rieng_tu": "PRIVATE"}
HIEN_THI_MAC_DINH = os.environ.get("DANG_HIEN_THI") or "cong_khai"
# Chế độ hiển thị người dùng CHỌN được khi đăng YouTube (12/12/2026: "youtube có chọn Riêng tư và công khai, còn facebook là mặc định công khai không cần sửa").
# Lưu ở `publish.yt_hien_thi` lúc xếp hàng (đăng lại giữ đúng chế độ, không lặng lẽ thành công khai) và `publish.dang.youtube.hien_thi` khi bài lên Riêng tư.
YT_HIEN_THI_CHON = lib.YT_HIEN_THI

TAI_LEN_TOI_DA = 3600           # giây chờ upload xong tối đa (video rất lớn, mạng chậm)
TAI_LEN_TOI_THIEU = 900         # video nhỏ (Reels, Shorts) cũng chờ ngần này: kẹt thì không giữ hàng đợi cả giờ
TAI_LEN_GIAY_MOI_MB = 6         # mỗi MB cộng thêm ngần này giây (tức chịu được khoảng 1,3 Mbps)
TAI_LEN_DUNG_YEN = 600          # quá hạn danh nghĩa mà trang vẫn còn dấu hiệu tải lên đang tiến triển (phần trăm, thanh tiến độ, dung lượng đổi) trong ngần này giây thì CHƯA coi là kẹt
TAI_LEN_TUYET_DOI = 24 * 3600   # trần tuyệt đối cho một lần tải lên kể cả khi còn tiến triển
# Chữ ký tiến độ của trang: mọi phần trăm / thanh tiến độ / dung lượng đang hiện. Đổi giữa hai lần hỏi tức là còn đang tải; không đổi (hoặc trang không hiện gì) thì là đứng yên.
JS_TIEN_DO = ("(()=>{const t=(document.body&&document.body.innerText)||'';"
              "const pc=(t.match(/\\d{1,3}(?:[.,]\\d+)?\\s*%/g)||[]).slice(0,8).join('|');"
              "const pb=Array.from(document.querySelectorAll('[role=\"progressbar\"],progress')).map(e=>(e.getAttribute('aria-valuenow')||e.value||'')+'').join(',');"
              "const sz=(t.match(/\\d+(?:[.,]\\d+)?\\s*(?:KB|MB|GB)/gi)||[]).slice(0,4).join('|');return pc+'#'+pb+'#'+sz;})()")
TOI_DA_THEM = 600               # đồng hồ canh việc: quá hạn tải lên + ngần này giây thì đóng trình duyệt (phòng lời gọi nào đó treo hẳn)
FB_TIEP_TOI_DA = 12             # Facebook chỉ cần vài lần "Tiếp"; bấm hơn ngần này mà chưa tới nút đăng là đang kẹt
FB_DIEN_LAI_TOI_DA = 3          # ô mô tả mất chữ đã điền quá ngần này lần (hoặc bước Chia sẻ thấy bài chưa có mô tả quá ngần này lần) thì dừng, không đăng bài thiếu tiêu đề (xem `_dang_facebook`)
THU_LAI_TOI_DA = 2              # số lần đăng lại TỰ ĐỘNG sau lỗi chắc chắn chưa có bài (ngoài lần đầu)
THUC_DAY_NHIP = 300             # giây giữa hai lần quét việc đăng bị mất (thuc_day)
BUOC_DA_BAM = "Đã bấm Đăng"     # bộ đăng gọi buoc() với chữ mở đầu này NGAY SAU khi bấm nút đăng cuối: từ đó bài có thể đã lên dù báo lỗi
TRANG_TOI_DA = 60               # giây chờ một trang/hộp thoại hiện ra
BUOC_NGHI = 0.5
MAT_CUA_SO_LAN = 3              # số lần LIỀN NHAU thấy cửa sổ không còn thì `_CuaSo.cho` báo lỗi ngay, không chờ hết hạn tải lên
LOI_TOI_DA = 700                # ký tự của lỗi một việc đăng được giữ (đủ chỗ cho đoạn "[Chẩn đoán: ...]"); trước đây cắt ở 300 làm mất đoạn đó
DANG_NHAP_TOI_DA = 600
DANG_NHAP_NHIP = 2.0
LICH_SU_TOI_DA = 40
ANH_TOI_THIEU = 1500            # byte: logo thật lớn hơn nhiều, ảnh trắng/chưa tải chỉ vài trăm byte

_dich_lock = threading.Lock()
_khoa_trinh_duyet = {k: threading.Lock() for k in NEN_TANG}     # một cửa sổ mỗi hồ sơ: đăng hoặc đăng nhập, không cùng lúc
_dang_nhap_lock = threading.Lock()
_dang_nhap_huy = {k: threading.Event() for k in NEN_TANG}
_dang_nhap = {k: {"state": "idle", "message": ""} for k in NEN_TANG}
_hang: "queue.Queue[dict]" = queue.Queue()
_viec: list = []                                                # lịch sử các việc đăng, mới nhất ở cuối (chỉ thông tin hiển thị)
_viec_lock = threading.Lock()
_luong_nen: threading.Thread | None = None
_dau_lock = threading.RLock()                                   # sửa dấu `publish` và xếp hàng/quét việc mất phải đi lần lượt (xem xep_hang, thuc_day)
_cua_so_viec: dict = {}                                         # mã việc đang chạy -> {"cs": cửa sổ trình duyệt}: để nút Dừng và đồng hồ canh đóng được
khi_mo_coi = None                                               # hàm(ma_muc, lỗi) do quy trình đặt: báo việc đăng bị mất để công đoạn "publish" khỏi treo ở Lịch


class DangLoi(RuntimeError):
    """Lỗi đăng bằng trình duyệt; thông báo là tiếng Việt, không chứa dữ liệu đăng nhập."""


class DangChayThu(Exception):
    """Chạy thử đã tới bước bấm đăng cuối cùng và dừng lại: CHƯA đăng gì (không phải lỗi)."""


# ---------------------------------------------------------------- nơi đăng đã lưu
def _doc() -> dict:
    try:
        d = doc_json(DICH_FILE, "file nơi đăng")
    except HTTPException:
        raise
    d = d if isinstance(d, dict) else {}
    dich = [x for x in (d.get("dich") or []) if isinstance(x, dict) and x.get("id") and x.get("nen_tang") in NEN_TANG and x.get("url")]
    return {"dich": dich, "dang_nhap": {k: str(v) for k, v in (d.get("dang_nhap") or {}).items() if k in NEN_TANG}}


def _ghi(d: dict) -> None:
    ghi_json(DICH_FILE, {"version": 1, **d}, "file nơi đăng")


def _chuan_hoa_facebook(url: str, loai: str | None) -> str:
    """Facebook: `page` cần link Meta Business Suite có asset_id (mở Business Suite, chọn page, sao chép địa chỉ); `ca_nhan` là tài khoản
    đang đăng nhập ở hồ sơ trình duyệt nên không cần link (mọi tài khoản cá nhân dùng chung một đường dẫn)."""
    if loai not in FB_LOAI:
        raise HTTPException(400, "Chọn loại nơi đăng Facebook: page hoặc tài khoản cá nhân.")
    if loai == "ca_nhan":
        return FB_CA_NHAN_URL
    u = urlparse((url or "").strip())
    try:
        port = u.port
    except ValueError:
        port = -1
    asset = (parse_qs(u.query).get("asset_id") or [""])[0]
    if u.scheme != "https" or u.username or u.password or port not in (None, 443) or (u.hostname or "").lower() not in FB_HOSTS \
            or not re.fullmatch(r"\d{5,25}", asset):
        raise HTTPException(400, "Link page Facebook phải là địa chỉ Meta Business Suite có asset_id "
                                 "(mở business.facebook.com, chọn page rồi sao chép địa chỉ, dạng .../latest/...?asset_id=123456789).")
    return FB_PAGE_URL.format(asset)


def chuan_hoa_url(nen_tang: str, url: str, loai: str | None = None) -> str:
    """Link nơi đăng đã kiểm tra và đưa về dạng gọn. Chỉ nhận https, đúng host của nền tảng, đúng dạng link kênh/page.
    Facebook: `loai` = "page" hoặc "ca_nhan" (xem _chuan_hoa_facebook)."""
    if nen_tang not in NEN_TANG:
        raise HTTPException(400, "Nền tảng không được hỗ trợ.")
    if nen_tang == "facebook":
        return _chuan_hoa_facebook(url, loai)
    u = urlparse((url or "").strip())
    host = (u.hostname or "").lower()
    if nen_tang == "tiktok":
        m = TT_HANDLE.match(u.path or "")
        try:
            cong = u.port
        except ValueError:
            cong = -1
        if u.scheme != "https" or host not in TT_HOSTS or u.username or u.password or cong not in (None, 443) or not m:
            raise HTTPException(400, "Link TikTok phải là trang cá nhân dạng https://www.tiktok.com/@ten_tai_khoan.")
        return f"https://www.tiktok.com/@{m.group(1)}"
    try:
        port = u.port
    except ValueError:
        port = -1
    if u.scheme != "https" or u.username or u.password or port not in (None, 443):
        raise HTTPException(400, "Link phải dạng https:// và không kèm tài khoản hay cổng lạ.")
    if nen_tang == "youtube":
        m = YT_KENH.match(u.path or "")
        if host != "studio.youtube.com" or not m:
            raise HTTPException(400, "Link kênh YouTube phải dạng https://studio.youtube.com/channel/UC... (mở YouTube Studio rồi sao chép địa chỉ).")
        return f"https://studio.youtube.com/channel/{m.group(1)}"
    raise HTTPException(400, "Nền tảng không được hỗ trợ.")


def duong_dan_anh(dich_id: str) -> Path | None:
    """File logo đã lấy của một nơi đăng (chỉ nhận mã đúng dạng nên không thoát khỏi thư mục logo); None nếu chưa có."""
    if not re.fullmatch(r"[0-9a-f]{12}", dich_id or ""):
        return None
    p = ANH_DIR / f"{dich_id}.png"
    return p if p.is_file() else None


def _can_san_sang(nen_tang: str) -> None:
    if nen_tang not in SAN_SANG:
        raise HTTPException(400, f"Đăng {NEN_TANG[nen_tang]['ten']} bằng trình duyệt chưa được cài đặt.")


def danh_sach_dich() -> list:
    return _doc()["dich"]


def them_dich(nen_tang: str, ten: str, url: str, loai: str | None = None) -> dict:
    """Lưu một nơi đăng. `loai` chỉ dùng cho Facebook: "page" hoặc "ca_nhan"."""
    ten = re.sub(r"\s+", " ", (ten or "")).strip()[:MAX_TEN]
    _can_san_sang(nen_tang)
    link = chuan_hoa_url(nen_tang, url, loai)
    with _dich_lock:
        d = _doc()
        if any(x["nen_tang"] == nen_tang and x["url"] == link for x in d["dich"]):
            raise HTTPException(409, "Nơi đăng này đã được lưu.")
        if len(d["dich"]) >= MAX_DICH:
            raise HTTPException(400, f"Tối đa {MAX_DICH} nơi đăng, hãy xoá bớt.")
        muc = {"id": tao_ma_moi(), "nen_tang": nen_tang, "ten": ten or ("Tài khoản cá nhân" if loai == "ca_nhan" else link), "url": link,
               "ten_tu_dat": bool(ten)}                      # người dùng tự đặt tên thì giữ, không thì lấy tên kênh thật (lay_thong_tin)
        if nen_tang == "facebook":
            muc["loai"] = loai
        d["dich"].append(muc)
        _ghi(d)
        da_dang_nhap = bool(d["dang_nhap"].get(nen_tang))
    if da_dang_nhap:
        lay_thong_tin_nen(nen_tang)                       # đã đăng nhập sẵn: tự lấy tên và logo ở luồng nền
    return muc


def sua_cai_dat_dich(dich_id: str, cai_dat: dict) -> dict:
    """Đổi cài đặt riêng của một nơi đăng (`CaiDatNoiDang`; trường None giữ nguyên). Trả nơi đăng sau khi sửa."""
    with _dich_lock:
        d = _doc()
        muc = next((x for x in d["dich"] if x["id"] == dich_id), None)
        if muc is None:
            raise HTTPException(404, "Không tìm thấy nơi đăng.")
        if cai_dat.get("tre_em") is not None:
            if muc["nen_tang"] != "youtube":
                raise HTTPException(400, "Chỉ nơi đăng YouTube có tuỳ chọn \"dành cho trẻ em\".")
            muc["tre_em"] = bool(cai_dat["tre_em"])
        _ghi(d)
        return dict(muc)


def _ghi_anh_bia_dich(dich_id: str, kq: str, giay=None) -> None:
    """Kết quả ảnh bìa của lần đăng thành công GẦN NHẤT lên nơi đăng này: `anh_bia` = {kq, luc, giay (thời lượng video)}. Cần chú ý dựa vào đây để báo kênh
    không cho đặt ảnh bìa riêng (`chu_y._anh_bia_noi_dang`); thời lượng để không báo nhầm video ngắn (YouTube không cho đặt ảnh bìa riêng cho Shorts)."""
    with _dich_lock:
        d = _doc()
        muc = next((x for x in d["dich"] if x["id"] == dich_id), None)
        if muc is None:
            return
        muc["anh_bia"] = {"kq": kq, "luc": time.time(), "giay": float(giay) if isinstance(giay, (int, float)) else None}
        _ghi(d)


def xoa_dich(dich_id: str) -> None:
    with _dich_lock:
        d = _doc()
        con = [x for x in d["dich"] if x["id"] != dich_id]
        if len(con) == len(d["dich"]):
            raise HTTPException(404, "Không tìm thấy nơi đăng.")
        d["dich"] = con
        _ghi(d)
    anh = duong_dan_anh(dich_id)
    if anh is not None:
        try:
            anh.unlink()
        except OSError:
            pass


def _tim_dich(dich_id: str) -> dict:
    muc = next((x for x in _doc()["dich"] if x["id"] == dich_id), None)
    if not muc:
        raise HTTPException(404, "Không tìm thấy nơi đăng (có thể đã bị xoá).")
    return muc


# ---------------------------------------------------------------- trạng thái
def _thu_muc_ho_so(nen_tang: str) -> Path:
    return PROFILE_ROOT / NEN_TANG[nen_tang]["ho_so"]


def trang_thai() -> dict:
    d = _doc()
    with _dang_nhap_lock:
        dn = {k: dict(v) for k, v in _dang_nhap.items()}
    with _viec_lock:
        viec = [dict(v) for v in _viec[-15:]]
    return {
        "trinh_duyet": dieu_khien_trinh_duyet.tim_trinh_duyet() is not None,
        "dich": d["dich"],
        "nen_tang": {k: {"ten": v["ten"], "dang_nhap_luc": d["dang_nhap"].get(k, ""), "dang_nhap": dn[k]} for k, v in NEN_TANG.items()},
        "viec": viec,
    }


_cua_so_giu: dict = {}                                  # nền tảng -> _CuaSo giữ lại giữa các việc (chỉ khi bật trình duyệt chung)
_khoa_cua_so_giu = threading.Lock()
# Nền tảng mà cửa sổ đã giữ lại CHỈ để người dùng xem kết quả, KHÔNG dùng lại cho việc kế tiếp: việc mới đóng nó rồi mở cửa sổ MỚI. YouTube: đo ngoài
# đời 02/11/2026, trong cửa sổ đã dùng rồi, chuyển kênh (dấu ✓ ở "Tất cả các kênh" đổi thật) mà Studio vẫn hiện "không có quyền xem trang này",
# 0/6 lần chuyển sang AI Short Film hoặc Ẩm thực thành công; dùng cửa sổ mới mỗi lần thì 7/7 lần thành công (nhờ vậy chốt chặn đăng nhầm kênh không biến
# thành "không đăng được kênh nào"). Chưa biết vì sao cửa sổ cũ hỏng (đã thử tải lại, xoá sessionStorage, chờ trang ổn định: đều không sửa được).
# Facebook (21/11/2026): thêm vào đây vì nghĩ bài Page không tiêu đề ("Thước phim của bạn") là do dùng lại cửa sổ. ĐO LẠI 22/11/2026 thì SAI: bài đầu tiên
# trong cửa sổ mới của một trình duyệt vừa mở vẫn mất tiêu đề; nguyên nhân thật là ô Mô tả chỉ chép chữ vào bài khi mất focus (xem `_CuaSo.roi_o_soan`).
# Vẫn giữ cửa sổ mới mỗi lần cho Facebook vì vô hại (trình soạn sạch, cửa sổ cũ vẫn được giữ tới việc sau để xem kết quả).
NEN_TANG_KHONG_DUNG_LAI_CUA_SO = ("youtube", "facebook")
# Nền tảng mà cửa sổ ĐÃ BẤM ĐĂNG (`_CuaSo.cho_tai_xong`) được giữ tới khi video TẢI LÊN XONG, việc sau KHÔNG đóng nó mà mở cửa sổ mới bên cạnh.
# YouTube (25/11/2026, người dùng: "YouTube đăng kênh cần mở cửa sổ mới, tránh dùng lại cửa sổ hiện tại, vì 2 việc đăng thành phẩm chạy cùng lúc thì video
# trước chưa tải lên xong đã bị ngắt"): Studio cho bấm Đăng khi video CÒN ĐANG tải lên rồi tải tiếp ngầm trong chính cửa sổ đó, nên việc đăng xong (đã có
# link) mà việc kế tiếp đóng cửa sổ của nó (quy tắc NEN_TANG_KHONG_DUNG_LAI_CUA_SO ở trên) là cắt ngang lần tải lên. Cửa sổ như vậy vào `_cua_so_cho_tai`
# chứ không vào ô "giữ để xem" `_cua_so_giu`, và chỉ bị đóng khi trang không còn dấu hiệu tải lên (`_cho_tai_con_can`).
NEN_TANG_GIU_DEN_KHI_TAI_XONG = ("youtube",)
_cua_so_cho_tai: dict = {}                              # nền tảng -> [cửa sổ đã bấm Đăng, video có thể còn đang tải lên]; sửa trong `_khoa_cua_so_giu`
# Trang còn báo đang tải video lên? (chữ đang hiện, cả tiếng Việt lẫn tiếng Anh của Studio, hoặc "đã tải lên 45%"). Chỉ là một trong hai dấu hiệu:
# chưa kiểm với chữ thật của Studio khi tải ngầm, nên `_cho_tai_con_can` còn dựa vào chữ ký tiến độ đổi gần đây.
YT_JS_DANG_TAI_LEN = ("(()=>{const t=((document.body&&document.body.innerText)||'').normalize('NFC').toLowerCase();"
                      "return /(đang tải lên|vẫn đang (được )?tải|uploading|keep this (page|tab|window) open|giữ (trang|thẻ|cửa sổ) này|đừng đóng (trang|thẻ|cửa sổ))/.test(t)"
                      "||/(đã tải lên|tải lên được|uploaded)\\s*\\d{1,2}(?:[.,]\\d+)?\\s*%/.test(t);})()")


def _dong_an_toan(cs) -> None:
    try:
        cs.__exit__(None, None, None)
    except Exception:
        pass


def _cho_tai_con_can(cs, bay_gio: float) -> bool:
    """Cửa sổ đã bấm Đăng còn phải giữ không: còn sống VÀ (trang còn báo đang tải lên, HOẶC chữ ký tiến độ `JS_TIEN_DO` đổi trong `TAI_LEN_DUNG_YEN`
    giây gần đây), chưa quá `TAI_LEN_TUYET_DOI` từ lúc giữ. Không chắc thì GIỮ: cửa sổ thừa chỉ tốn bộ nhớ, còn đóng nhầm là mất lần tải lên."""
    if bay_gio - getattr(cs, "giu_tu", bay_gio) > TAI_LEN_TUYET_DOI:
        return False
    try:
        if not cs.con_song():
            return False                                  # người dùng đóng tay, trình duyệt chung đã tắt (đăng nhập kiểu thường...)
    except Exception:
        return False
    try:
        dau = cs.js(JS_TIEN_DO, 10)
    except Exception:
        dau = None
    if dau and dau != getattr(cs, "dau_tien_do", None):
        cs.dau_tien_do, cs.doi_luc = dau, bay_gio
    try:
        if cs.js(YT_JS_DANG_TAI_LEN, 10):
            return True
    except Exception:
        pass
    return bay_gio - getattr(cs, "doi_luc", 0) < TAI_LEN_DUNG_YEN


def _don_cua_so_cho_tai(nen_tang: str) -> None:
    """Đóng các cửa sổ đã bấm Đăng của nền tảng mà video đã tải lên xong; cửa sổ còn đang tải thì để nguyên. Gọi trong `_khoa_trinh_duyet[nền tảng]`
    (lúc việc mới của nền tảng đó mở cửa sổ), nên không đụng cửa sổ của nền tảng khác."""
    with _khoa_cua_so_giu:
        ds = list(_cua_so_cho_tai.get(nen_tang, []))
    if not ds:
        return
    bay_gio = time.time()
    xong = [cs for cs in ds if not _cho_tai_con_can(cs, bay_gio)]
    if not xong:
        return
    with _khoa_cua_so_giu:
        _cua_so_cho_tai[nen_tang] = [c for c in _cua_so_cho_tai.get(nen_tang, []) if not any(c is x for x in xong)]
    for cs in xong:
        _dong_an_toan(cs)


class _CuaSoGiu:
    """Như `_CuaSo`, nhưng khi bật trình duyệt chung thì cửa sổ KHÔNG đóng khi việc xong: nó ở lại (người dùng xem tiến độ, kết quả) và được dùng
    lại cho việc kế tiếp của cùng nền tảng, mỗi nền tảng một cửa sổ. Việc gặp lỗi kết nối / cửa sổ chết thì đóng và lần sau mở lại. Không bật trình
    duyệt chung thì giống hệt `_CuaSo` (mở rồi đóng). Gọi trong `_khoa_trinh_duyet[nền tảng]` nên mỗi nền tảng chỉ một việc dùng cửa sổ này.
    YouTube: cửa sổ đã bấm Đăng không vào ô giữ mà vào `_cua_so_cho_tai` (giữ tới khi tải lên xong), việc sau luôn mở cửa sổ mới."""

    def __init__(self, nen_tang: str, kich_thuoc: str = "1280,900"):
        self.nen_tang, self.kich_thuoc, self.cs, self.giu = nen_tang, kich_thuoc, None, False

    def __enter__(self):
        self.giu = trinh_duyet_chung.bat()
        if self.giu:
            with _khoa_cua_so_giu:
                cu = _cua_so_giu.pop(self.nen_tang, None)
            if cu is not None:
                if self.nen_tang not in NEN_TANG_KHONG_DUNG_LAI_CUA_SO:
                    try:
                        if cu.con_song():
                            cu.dat_lai()
                            self.cs = cu
                            return cu
                    except Exception:
                        pass
                _dong_an_toan(cu)                  # hỏng, hoặc nền tảng này luôn dùng cửa sổ mới (xem NEN_TANG_KHONG_DUNG_LAI_CUA_SO)
            if self.nen_tang in NEN_TANG_GIU_DEN_KHI_TAI_XONG:
                _don_cua_so_cho_tai(self.nen_tang)   # chỉ đóng cửa sổ đã tải xong; cửa sổ còn đang tải video trước lên thì để nguyên, việc này mở cửa sổ MỚI
        self.cs = _CuaSo(self.nen_tang, self.kich_thuoc)
        return self.cs.__enter__()

    def __exit__(self, kieu, loi, vet):
        cs, self.cs = self.cs, None
        if cs is None:
            return False
        if not self.giu:
            return cs.__exit__(kieu, loi, vet)
        cs.khi_co_tien_do = None
        cho_tai = bool(getattr(cs, "cho_tai_xong", False)) and self.nen_tang in NEN_TANG_GIU_DEN_KHI_TAI_XONG
        # Lỗi do giao diện / nghiệp vụ (DangLoi, DangChayThu) thì cửa sổ vẫn dùng được; lỗi kết nối hay lỗi lạ thì cửa sổ có thể đã hỏng.
        # Cửa sổ đã bấm Đăng thì chỉ xét còn sống không: lỗi gì cũng không đóng nó khi nó còn đó, vì video có thể đang tải lên ngầm trong nó.
        hong = loi is not None and not isinstance(loi, (DangLoi, DangChayThu)) and not cho_tai
        try:
            song = (not hong) and cs.con_song()
        except Exception:
            song = False
        if not song:
            _dong_an_toan(cs)
            return False
        if cho_tai:
            cs.giu_tu = cs.doi_luc = time.time()
            with _khoa_cua_so_giu:
                _cua_so_cho_tai.setdefault(self.nen_tang, []).append(cs)
            return False
        with _khoa_cua_so_giu:
            truoc = _cua_so_giu.get(self.nen_tang)
            _cua_so_giu[self.nen_tang] = cs
        if truoc is not None and truoc is not cs:
            _dong_an_toan(truoc)
        return False


def _han_tai_len(tep: Path) -> float:
    """Giây chờ nền tảng tải xong và xử lý video: theo dung lượng (video nhỏ chờ `TAI_LEN_TOI_THIEU`, mỗi MB thêm `TAI_LEN_GIAY_MOI_MB` giây),
    không quá `TAI_LEN_TOI_DA`. Trước đây mọi video đều chờ tới `TAI_LEN_TOI_DA` nên một việc kẹt giữ cả hàng đợi một giờ."""
    try:
        mb = tep.stat().st_size / 1e6
    except OSError:
        return TAI_LEN_TOI_DA
    return min(TAI_LEN_TOI_DA, max(TAI_LEN_TOI_THIEU, mb * TAI_LEN_GIAY_MOI_MB))


def _can_dang_nhap(nen_tang: str) -> None:
    if not _doc()["dang_nhap"].get(nen_tang):
        raise DangLoi(f"Chưa đăng nhập {NEN_TANG[nen_tang]['ten']}: bấm Đăng nhập ở mục Nơi đăng rồi thử lại.")


class _GiaHan:
    """Hạn chờ tải lên CÓ GIA HẠN: tới hạn danh nghĩa (theo dung lượng) mà trang vẫn còn dấu hiệu tiến triển thì chờ tiếp, chỉ coi là
    kẹt khi dấu hiệu đứng yên quá `TAI_LEN_DUNG_YEN` giây (hoặc quá `TAI_LEN_TUYET_DOI`). Video dài vài GB upload nhiều giờ không bị cắt giữa chừng,
    còn việc kẹt thật vẫn nhả hàng đợi."""

    NHIP = 5.0   # giây giữa hai lần hỏi chữ ký tiến độ

    def __init__(self, cs, han_danh_nghia: float):
        self.cs = cs
        self.bat_dau = time.time()
        self.han = self.bat_dau + han_danh_nghia
        self.cuoi_doi = None                  # lần cuối THẤY trang đổi (None = chưa thấy lần nào: trang không hiện tiến độ thì không gia hạn)
        self.dau = None
        self._hoi_luc = 0.0

    def _hoi(self, bay_gio: float) -> None:
        if bay_gio - self._hoi_luc < self.NHIP:
            return
        self._hoi_luc = bay_gio
        try:
            dau = self.cs.js(JS_TIEN_DO, 10)
        except Exception:
            return
        if not dau:
            return
        if self.dau is not None and dau != self.dau:
            self.cuoi_doi = bay_gio
            khi = getattr(self.cs, "khi_co_tien_do", None)
            if callable(khi):
                khi()                          # đồng hồ canh của việc cũng được gia hạn theo
        self.dau = dau

    def het_gio(self) -> bool:
        bay_gio = time.time()
        self._hoi(bay_gio)
        if bay_gio < self.han:
            return False
        if self.cuoi_doi is None:
            return True                       # tới hạn danh nghĩa mà chưa từng thấy tiến triển: kẹt như cũ
        return not (bay_gio - self.cuoi_doi <= TAI_LEN_DUNG_YEN and bay_gio - self.bat_dau <= TAI_LEN_TUYET_DOI)


# ---------------------------------------------------------------- cửa sổ trình duyệt
def _ds_tep(duong_dan) -> list:
    """Danh sách đường dẫn cho DOM.setFileInputFiles: nhận một file (video) hoặc nhiều file (bài đăng nhiều ảnh)."""
    return [str(p) for p in (duong_dan if isinstance(duong_dan, (list, tuple)) else [duong_dan])]


class _CuaSo:
    """Một cửa sổ trình duyệt (hồ sơ riêng của nền tảng) + một tab điều khiển bằng DevTools. Dùng bằng `with`."""

    def __init__(self, nen_tang: str, kich_thuoc: str = "1280,900"):
        self.nen_tang, self.kich_thuoc = nen_tang, kich_thuoc
        self.proc = self.cdp = self.sid = self.target = None
        self.khi_co_tien_do = None             # việc đang chạy đặt vào đây để đồng hồ canh được gia hạn khi còn tiến triển
        self.cho_tai_xong = False              # bộ đăng đặt True ngay trước khi bấm Đăng: video có thể còn tải lên ngầm, giữ cửa sổ tới khi xong (NEN_TANG_GIU_DEN_KHI_TAI_XONG)

    def __enter__(self):
        try:
            self.proc, self.cdp = chat_web._launch("about:blank", size=self.kich_thuoc, offscreen=AN_CUA_SO, profile=_thu_muc_ho_so(self.nen_tang))
            self.target = self.cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.sid = self.cdp.call("Target.attachToTarget", {"targetId": self.target, "flatten": True})["sessionId"]
            self.cdp.call("Page.enable", session=self.sid)
        except chat_web.WebChatError as e:
            raise DangLoi(str(e))
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_):
        if self.proc is not None:
            chat_web._shutdown(self.proc, self.cdp)
            self.proc = self.cdp = None
        return False

    def dong_cuong_buc(self) -> None:
        """Giết tiến trình trình duyệt từ luồng khác (đồng hồ canh, nút Dừng): mọi lời gọi DevTools đang chờ sẽ lỗi ngay thay vì treo."""
        proc = self.proc
        if proc is not None:
            try:
                proc.kill()
            except Exception:
                pass

    def di_den(self, url: str) -> None:
        """Mở địa chỉ. Trang đang dở (hộp thoại tải lên của YouTube...) có thể hỏi "Rời khỏi trang?" làm lệnh điều hướng treo: nếu quá hạn thì
        đồng ý hộp thoại đó rồi điều hướng lại."""
        for lan in range(3):
            try:
                self.cdp.call("Page.navigate", {"url": url}, session=self.sid, timeout=chat_web.PAGE_TIMEOUT if lan == 2 else 5)
                return
            except Exception:
                if lan == 2:
                    raise
                try:
                    self.cdp.call("Page.handleJavaScriptDialog", {"accept": True}, session=self.sid, timeout=3)
                except Exception:
                    pass

    def tab_moi(self) -> None:
        """Thay tab đang điều khiển bằng một tab MỚI (ở trình duyệt chung là một cửa sổ mới, cùng cỡ) rồi đóng tab cũ. Cho lỗi mà chỉ tab mới chữa
        được: YouTube đã chuyển kênh mà Studio trong tab cũ vẫn báo không có quyền (xem `_yt_chuyen_kenh`). Tab cũ không đóng được (trang dở hỏi
        "Rời khỏi trang?"...) thì để nó lại, không làm hỏng việc."""
        cu = self.target
        rong, cao = (self.kich_thuoc.split(",") + ["", ""])[:2]
        p = {"url": "about:blank", "newWindow": True}     # DevTools chỉ nhận cỡ cho cửa sổ mới; trình duyệt chung vốn luôn mở cửa sổ mới
        if rong.strip().isdigit() and cao.strip().isdigit():
            p.update(width=int(rong), height=int(cao))   # cùng cỡ cửa sổ cũ: Studio thu gọn thanh bên khi cửa sổ hẹp
        target = self.cdp.call("Target.createTarget", p)["targetId"]
        self.sid = self.cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.target = target
        self.cdp.call("Page.enable", session=self.sid)
        if cu:
            try:
                self.cdp.call("Target.closeTarget", {"targetId": cu}, timeout=5)
            except Exception:
                pass

    def con_song(self) -> bool:
        """Cửa sổ còn đó và trang còn trả lời lệnh?"""
        if self.proc is None or self.proc.poll() is not None:
            return False
        try:
            return self.js("1", 5) == 1
        except Exception:
            return False

    def da_mat(self) -> bool:
        """Cửa sổ đang điều khiển CHẮC CHẮN không còn (người dùng bấm X, trình duyệt tắt, nút Dừng / đồng hồ canh đã đóng)? Khác `con_song`: trang hay
        trình duyệt chỉ đang BẬN (không trả lời kịp) thì chưa phải là mất, nên trả False để việc tải lên được chờ tiếp."""
        if self.proc is None:
            return False
        try:
            ds = self.cdp.call("Target.getTargets", timeout=5).get("targetInfos") or []
        except Exception as e:
            return "không trả lời" not in str(e) and self.proc.poll() is not None
        return self.target not in {t.get("targetId") for t in ds}

    def dat_lai(self) -> None:
        """Đưa cửa sổ GIỮ LẠI từ việc trước về trang trống để việc sau bắt đầu sạch (trang dở có thể đang treo hộp thoại "Rời khỏi trang?")."""
        self.khi_co_tien_do = None
        self.di_den("about:blank")

    def js(self, bieu_thuc: str, timeout: float = 20):
        return chat_web._eval(self.cdp, self.sid, bieu_thuc, timeout)

    def cho(self, bieu_thuc: str, timeout: float, mo_ta: str, tien_do: bool = False):
        """Chờ biểu thức JS cho giá trị thật (khác false/null/0/chuỗi rỗng); hết giờ thì DangLoi nêu đang chờ gì.
        `tien_do`: đang chờ một lần TẢI LÊN, gia hạn khi trang còn dấu hiệu tiến triển (xem `_GiaHan`).
        Lỗi JS thì chờ tiếp (trang đang chuyển), TRỪ khi cửa sổ đã mất hẳn (`da_mat`): báo ngay, nếu không việc treo tới hết hạn tải lên và giữ cả hàng
        đăng (12/12/2026: cửa sổ YouTube bị đóng, hai việc liền treo 24 và 15 phút; nút Dừng và đồng hồ canh cũng chỉ đóng cửa sổ nên không cắt được)."""
        gia_han = _GiaHan(self, timeout) if tien_do else None
        han = time.time() + timeout
        mat = 0
        while (not gia_han.het_gio()) if gia_han else time.time() < han:
            try:
                v = self.js(bieu_thuc)
                mat = 0
            except Exception:
                v = None
                mat = mat + 1 if self.da_mat() else 0
                if mat >= MAT_CUA_SO_LAN:
                    raise DangLoi(f"Cửa sổ {NEN_TANG[self.nen_tang]['ten']} đã bị đóng khi đang chờ {mo_ta}. Hãy đăng lại và đừng đóng cửa sổ đăng bài "
                                  "cho tới khi việc xong.") from None
            if v:
                return v
            time.sleep(BUOC_NGHI)
        raise DangLoi(f"Hết thời gian chờ {mo_ta}. Giao diện {NEN_TANG[self.nen_tang]['ten']} có thể đã đổi hoặc mạng chậm.")

    def bam(self, bo_chon: str, mo_ta: str) -> None:
        ok = self.js(f"(()=>{{const e=document.querySelector({json.dumps(bo_chon)}); if(!e) return false; e.scrollIntoView({{block:'center'}}); e.click(); return true;}})()")
        if not ok:
            raise DangLoi(f"Không thấy {mo_ta} trên trang {NEN_TANG[self.nen_tang]['ten']}.")

    def _chon_het(self, bo_chon: str, mo_ta: str) -> None:
        """Đưa focus vào ô và chọn toàn bộ nội dung của nó, để lần gõ kế tiếp thay hết."""
        ok = self.js(f"(()=>{{const e=document.querySelector({json.dumps(bo_chon)}); if(!e) return false; e.scrollIntoView({{block:'center'}}); e.focus();"
                     "if(e.select){e.select();}else{document.execCommand('selectAll');} return true;})()")
        if not ok:
            raise DangLoi(f"Không thấy ô {mo_ta} trên trang {NEN_TANG[self.nen_tang]['ten']}.")

    def nhap(self, bo_chon: str, chu: str, mo_ta: str) -> None:
        """Thay toàn bộ nội dung ô (contenteditable hoặc input) bằng `chu`."""
        self._chon_het(bo_chon, mo_ta)
        self.cdp.call("Input.insertText", {"text": chu}, session=self.sid)

    def go_tung_dong(self, bo_chon: str, chu: str, mo_ta: str) -> None:
        """Thay toàn bộ nội dung ô soạn kiểu Draft.js bằng `chu`, gõ TỪNG DÒNG và bấm phím Enter thật giữa các dòng như người gõ. Đưa cả đoạn có xuống
        dòng vào bằng MỘT lần `Input.insertText` thì trình duyệt tự dựng dòng mới trong DOM mà Draft.js có thể không ghi nhận đủ: ô vẫn hiện đủ chữ nhưng
        trạng thái của trình soạn (thứ trang đăng lên) thiếu dòng (lỗi thật 04 và 05/12/2026: hai bài TikTok lên với caption "-", mất dòng tiêu đề)."""
        self._chon_het(bo_chon, mo_ta)
        for i, dong in enumerate(chu.split("\n")):
            if i:
                self.phim("Enter")
            if dong:
                self.cdp.call("Input.insertText", {"text": dong}, session=self.sid)

    # --- nút theo chữ (Facebook không có id ổn định, giao diện đổi chữ theo ngôn ngữ tài khoản nên so khớp theo danh sách chữ)
    _JS_NUT = ("(()=>{const W=%s;const clean=s=>(s||'').replace(/[\\u200b\\n\\r]/g,' ').replace(/\\s+/g,' ').trim().toLowerCase();"
               "const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
               "const c=[...document.querySelectorAll(%s)].filter(vis).filter(b=>W.includes(clean(b.innerText)||clean(b.getAttribute('aria-label'))))"
               ".map(b=>({b,top:b.getBoundingClientRect().top,off:b.getAttribute('aria-disabled')==='true'||!!b.disabled})).filter(x=>!%s||x.top>innerHeight*0.55);"
               # Facebook bọc nút trong hai phần tử cùng chữ (lớp ngoài aria-label + aria-disabled, lớp trong mới bấm được; đã gặp ở nút "Đăng" của
               # Reels cá nhân): xét nút thấp nhất, trong các nút cùng hàng (lệch dưới 8px) ưu tiên cái đang bật
               "if(!c.length)return 'none';c.sort((x,y)=>y.top-x.top);const row=c.filter(x=>c[0].top-x.top<8);const t=row.find(x=>!x.off)||row[0];%s})()")

    _NUT = "[role=button],button"
    _NUT_VA_LIEN_KET = "[role=button],button,a,[role=link]"     # Facebook Page 21/11/2026: nút "Tải hình ảnh lên" thật của mục Hình thu nhỏ là thẻ <a role=link>

    def trang_thai_nut(self, chu: tuple, o_duoi: bool = False, ca_lien_ket: bool = False) -> str:
        """'none' (không thấy), 'disabled' hoặc 'enabled' của nút có chữ thuộc `chu`; có nhiều nút thì lấy nút thấp nhất trên màn hình.
        `o_duoi`: chỉ xét nút ở nửa dưới màn hình (nút ở chân hộp thoại, không nhầm với tên bước ở đầu trang). `ca_lien_ket`: xét cả liên kết (`a`,
        `[role=link]`), chỉ bật cho chỗ đã dò thật là liên kết, kẻo bấm nhầm liên kết cùng chữ ở chỗ khác."""
        chon = self._NUT_VA_LIEN_KET if ca_lien_ket else self._NUT
        return self.js(self._JS_NUT % (json.dumps(list(chu)), json.dumps(chon), "true" if o_duoi else "false", "return t.off?'disabled':'enabled';")) or "none"

    def bam_nut(self, chu: tuple, mo_ta: str, o_duoi: bool = False, ca_lien_ket: bool = False) -> None:
        chon = self._NUT_VA_LIEN_KET if ca_lien_ket else self._NUT
        r = self.js(self._JS_NUT % (json.dumps(list(chu)), json.dumps(chon), "true" if o_duoi else "false",
                                    "if(t.off)return 'disabled';t.b.scrollIntoView({block:'center'});t.b.click();return 'clicked';"))
        if r != "clicked":
            raise DangLoi(f"Không bấm được {mo_ta} trên trang {NEN_TANG[self.nen_tang]['ten']} ({'nút chưa sẵn sàng' if r == 'disabled' else 'không thấy nút'}).")

    def dat_tep_khi_bam(self, chu: tuple, duong_dan: Path, mo_ta: str, bam_truoc: tuple | None = None, ca_lien_ket: bool = False) -> None:
        """Facebook tạo ô chọn tệp RỜI khỏi trang mỗi lần bấm "Thêm video" rồi mở hộp thoại chọn file của hệ điều hành. Ta chặn lần
        `click()` đó (không có hộp thoại), lấy ô vừa tạo rồi đặt file vào bằng DOM.setFileInputFiles (phát sự kiện change như người chọn).
        `bam_truoc`: nút cần bấm TRƯỚC để nút thật hiện ra (mục Hình thu nhỏ: "Tải hình ảnh lên" là thẻ chọn, bấm xong mới hiện dòng có nút "Tải hình ảnh
        lên" thứ hai, nằm thấp hơn). Bấm sau khi đã cài chặn nên lỡ thẻ đã chọn sẵn thì lần bấm này cũng không mở hộp thoại của hệ điều hành.
        `ca_lien_ket`: nút thật có thể là liên kết (`bam_nut(..., ca_lien_ket=True)`: phần tử thấp nhất có chữ đó, kể cả `a`)."""
        self.js("(()=>{window.__arFile=null;if(!window.__arClick){window.__arClick=HTMLInputElement.prototype.click;}"
                "HTMLInputElement.prototype.click=function(){if(this.type==='file'){window.__arFile=this;return;}return window.__arClick.apply(this,arguments);};return true;})()")
        try:
            if bam_truoc:
                self.bam_nut(bam_truoc, f"thẻ {mo_ta}")
                time.sleep(1.5)
                self.js("window.__arFile=null;true")             # lần bấm thẻ có thể đã bắt được ô tệp (thẻ chọn sẵn): bỏ, bấm nút thật bên dưới
            self.bam_nut(chu, mo_ta, ca_lien_ket=ca_lien_ket)
            self.cho("!!window.__arFile", TRANG_TOI_DA, f"ô chọn tệp sau khi bấm {mo_ta}")
            r = self.cdp.call("Runtime.evaluate", {"expression": "window.__arFile"}, session=self.sid)
            oid = (r.get("result") or {}).get("objectId")
            if not oid:
                raise DangLoi(f"Không lấy được ô chọn tệp của {NEN_TANG[self.nen_tang]['ten']}.")
            self.cdp.call("DOM.setFileInputFiles", {"objectId": oid, "files": _ds_tep(duong_dan)}, session=self.sid)
        finally:
            try:
                self.js("(()=>{if(window.__arClick){HTMLInputElement.prototype.click=window.__arClick;}return true;})()")
            except Exception:
                pass

    def chuot(self, x: float, y: float) -> None:
        """Bấm chuột thật (di chuột, nhấn, thả) tại toạ độ trang: cho các công tắc mà `click()` của JS không kích hoạt được."""
        for kieu in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.cdp.call("Input.dispatchMouseEvent", {"type": kieu, "x": x, "y": y, "button": "left", "clickCount": 1,
                                                       "buttons": 1 if kieu == "mousePressed" else 0}, session=self.sid)
            time.sleep(0.15)

    def phim(self, ten: str) -> None:
        """Bấm một phím điều khiển (Escape, Enter) bằng sự kiện bàn phím thật của DevTools. Enter kèm ký tự "\\r" như phím thật: trình soạn tự xử lý
        phím (Draft.js tách dòng ở keydown và chặn mặc định) thì không sinh thêm ký tự, ô thường thì nhận dòng mới từ ký tự đó."""
        ma = {"Escape": 27, "Enter": 13}[ten]
        for kieu in ("keyDown", "keyUp"):
            su_kien = {"type": kieu, "key": ten, "code": ten, "windowsVirtualKeyCode": ma, "nativeVirtualKeyCode": ma}
            if ten == "Enter" and kieu == "keyDown":
                su_kien.update(text="\r", unmodifiedText="\r")
            self.cdp.call("Input.dispatchKeyEvent", su_kien, session=self.sid)

    def dien_o_trong(self, chu: str) -> bool:
        """Điền `chu` vào ô soạn văn bản còn trống đầu tiên (hộp thoại đang mở nếu có, không thì cả trang chỉ ở Business Suite hoặc trang Reels).
        Tránh điền nhầm vào ô bình luận của bài viết phía sau hộp thoại. Trả False nếu chưa thấy ô nào."""
        ok = self.js("""(() => {
            const vis = e => !!(e.offsetParent || e.getClientRects().length);
            const clean = s => (s || '').replace(/[\s\u200b\ufeff]/g, '');
            const S = '[contenteditable=true], [role=textbox], textarea';
            const d = document.querySelector('[role=dialog]');
            let root = (d && d.querySelector(S)) ? d : ((location.hostname.startsWith('business.') || location.pathname.includes('reel')) ? document : null);
            if (!root) return false;
            const all = [...root.querySelectorAll(S)].filter(vis);
            // Ưu tiên 1: ô có aria-label hoặc placeholder chứa từ khoá mô tả / caption
            const re = /(mô tả|chú thích|describe|caption|nhập|viết)/i;
            let target = all.find(e => re.test(e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.getAttribute('data-placeholder') || ''));
            // Ưu tiên 2: ô trống đầu tiên (hoặc chỉ có khoảng trắng / ký tự ẩn)
            if (!target) {
                target = all.find(e => !clean(e.innerText || e.value));
            }
            if (!target) return false;
            target.scrollIntoView({block: 'center'});
            target.focus();
            if (target.click) target.click();
            if (target.select) { target.select(); } else { document.execCommand('selectAll'); }
            return true;
        })()""")
        if not ok:
            return False
        self.cdp.call("Input.insertText", {"text": chu}, session=self.sid)
        self.roi_o_soan()
        return True

    def roi_o_soan(self) -> None:
        """Cho ô soạn đang có focus MẤT focus, như người dùng bấm ra ngoài ô. Trình soạn thước phim của Business Suite chỉ chép chữ từ ô Mô tả (Draft.js)
        vào bài khi ô mất focus; bấm Tiếp bằng `click()` của JS không lấy focus, nên ô vẫn hiện đủ chữ mà bài đăng lên tên "Thước phim của bạn", không
        tiêu đề, không mô tả (đo thật 22/11/2026 trên Page Cậu Vàng Review: gõ rồi bấm Tiếp thì `videoDescription` của bài ở bước Chia sẻ rỗng; gõ rồi
        `blur()`, hoặc bấm chuột thật ra ngoài ô hay vào nút Tiếp, thì có chữ). Lỗi chỉ bỏ qua: bước Chia sẻ còn kiểm lại (`mo_ta_bai`)."""
        try:
            self.js("(()=>{const a=document.activeElement;if(a&&(a.isContentEditable||/^(TEXTAREA|INPUT)$/.test(a.tagName))){a.blur();return true;}return false;})()", 5)
        except Exception:
            pass

    def mo_ta_bai(self, chu: str) -> str:
        """Ở bước Chia sẻ của trình soạn thước phim (Page): bài đã có `chu` (so 20 chữ cái/chữ số đầu như `o_mo_ta`) chưa: 'co' | 'thieu' | 'khong_thay'
        (không đọc được: Facebook đã đổi bên trong trình soạn). Xem `FB_JS_MO_TA_BAI`."""
        can = re.sub(r"[\W_]", "", unicodedata.normalize("NFC", chu))[:20]
        if not can:
            return "co"
        return self.js(FB_JS_MO_TA_BAI.replace("__CAN__", json.dumps(can))) or "khong_thay"

    def o_mo_ta(self, chu: str) -> str:
        """Ô soạn còn giữ `chu` đã điền không: 'co' | 'thieu' (có ô soạn mà ô mô tả không còn đầu `chu`) | 'khong_thay' (bước này không có ô soạn).
        Cùng cách chọn vùng và ô như `dien_o_trong`: có ô mang nhãn mô tả thì xét ĐÚNG ô đó, không thì ô nào còn chữ cũng được. So 20 chữ cái/chữ số
        đầu, bỏ khoảng trắng, dấu câu, emoji, để trang có tự đổi dấu cách hay biểu tượng cũng không bị coi là mất chữ."""
        can = re.sub(r"[\W_]", "", unicodedata.normalize("NFC", chu))[:20]
        if not can:
            return "co"
        return self.js("""(() => {
            const vis = e => !!(e.offsetParent || e.getClientRects().length);
            const n = s => (s || '').normalize('NFC').replace(/[^\\p{L}\\p{N}]/gu, '');
            const S = '[contenteditable=true], [role=textbox], textarea';
            const d = document.querySelector('[role=dialog]');
            const root = (d && d.querySelector(S)) ? d : ((location.hostname.startsWith('business.') || location.pathname.includes('reel')) ? document : null);
            if (!root) return 'khong_thay';
            const all = [...root.querySelectorAll(S)].filter(vis);
            if (!all.length) return 'khong_thay';
            const re = /(mô tả|chú thích|describe|caption|nhập|viết)/i;
            const t = all.find(e => re.test(e.getAttribute('aria-label') || e.getAttribute('placeholder') || e.getAttribute('data-placeholder') || ''));
            const co = e => n(e.innerText || e.value).includes(__CAN__);
            return (t ? co(t) : all.some(co)) ? 'co' : 'thieu';
        })()""".replace("__CAN__", json.dumps(can))) or "khong_thay"

    def chup(self, x: float, y: float, rong: float, cao: float) -> bytes:
        """Chụp một vùng của trang (toạ độ theo tài liệu, px CSS) thành PNG: lấy logo đúng như đang hiển thị, không phải tải ảnh từ CDN
        (link ảnh Facebook có chữ ký và hết hạn). Vùng nhỏ (< 64 px, ví dụ avatar YouTube khi Studio thu gọn thanh bên) chụp phóng lên cho
        logo vẫn nét: ảnh nguồn của avatar lớn hơn nhiều so với cỡ hiển thị."""
        canh = min(rong, cao)
        escala = 112.0 / canh if 0 < canh < 64 else 1
        r = self.cdp.call("Page.captureScreenshot", {"format": "png", "clip": {"x": x, "y": y, "width": rong, "height": cao, "scale": escala}},
                          session=self.sid, timeout=30)
        return base64.b64decode(r["data"])

    def chup_man_hinh(self) -> bytes:
        """Ảnh PNG của phần trang đang hiện (chạy thử: để thấy trình soạn bài lúc dừng trông thế nào)."""
        r = self.cdp.call("Page.captureScreenshot", {"format": "png"}, session=self.sid, timeout=30)
        return base64.b64decode(r["data"])

    def dat_tep(self, bo_chon: str, duong_dan: Path, mo_ta: str) -> None:
        """Đặt file vào ô chọn tệp (DOM.setFileInputFiles): không cần hộp thoại chọn file của hệ điều hành."""
        r = self.cdp.call("Runtime.evaluate", {"expression": f"document.querySelector({json.dumps(bo_chon)})"}, session=self.sid)
        oid = (r.get("result") or {}).get("objectId")
        if not oid:
            raise DangLoi(f"Không thấy {mo_ta} trên trang {NEN_TANG[self.nen_tang]['ten']}.")
        self.cdp.call("DOM.setFileInputFiles", {"objectId": oid, "files": _ds_tep(duong_dan)}, session=self.sid)


# ---------------------------------------------------------------- đăng nhập
def _dat_dang_nhap(nen_tang: str, state: str, message: str = "") -> None:
    with _dang_nhap_lock:
        _dang_nhap[nen_tang].update(state=state, message=message)


def _da_dang_nhap(cua_so: _CuaSo) -> bool:
    """Mở trang chủ và xem có bị đẩy về trang đăng nhập không (chỉ hỏi đúng/sai, không đọc cookie hay token)."""
    nt = cua_so.nen_tang
    cua_so.di_den(NEN_TANG[nt]["trang_chu"])
    han = time.time() + chat_web.READY_TIMEOUT
    while time.time() < han:
        try:
            if nt == "youtube":
                st = json.loads(cua_so.js("JSON.stringify({h:location.hostname,p:location.pathname,r:document.readyState})") or "{}")
                if "accounts.google" in st.get("h", ""):
                    return False
                if st.get("h") == "studio.youtube.com" and st.get("r") == "complete" and st.get("p", "").startswith("/channel/"):
                    return True
            elif nt == "tiktok":
                st = json.loads(cua_so.js("JSON.stringify({p:location.pathname,r:document.readyState})") or "{}")
                if "/login" in st.get("p", ""):
                    return False
                if st.get("r") == "complete" and st.get("p", "").startswith("/tiktokstudio"):
                    return True
            else:
                st = json.loads(cua_so.js("JSON.stringify({p:location.pathname,r:document.readyState,f:!!document.querySelector('input[name=\"pass\"]')})") or "{}")
                if st.get("r") == "complete":
                    return not (st.get("f") or "/login" in st.get("p", ""))
        except Exception:
            pass
        time.sleep(BUOC_NGHI)
    return False


def _chay_dang_nhap(nen_tang: str) -> None:
    ten = NEN_TANG[nen_tang]["ten"]
    proc = None
    da_dong_cua_so = False            # lỗi sau khi người dùng đã đóng cửa sổ là lỗi KIỂM TRA phiên, không phải lỗi mở cửa sổ
    try:
        proc = chat_web._launch_plain(NEN_TANG[nen_tang]["trang_chu"], profile=_thu_muc_ho_so(nen_tang))
        _dat_dang_nhap(nen_tang, "waiting", f"Hãy đăng nhập {ten} trong cửa sổ vừa mở (nên dùng tài khoản phụ), xong thì ĐÓNG cửa sổ đó để hoàn tất.")
        han = time.time() + DANG_NHAP_TOI_DA
        while proc.poll() is None and time.time() < han and not _dang_nhap_huy[nen_tang].is_set():
            time.sleep(DANG_NHAP_NHIP)
        if proc.poll() is None:
            chat_web._shutdown(proc, None)
            _dat_dang_nhap(nen_tang, "failed", "Đã huỷ." if _dang_nhap_huy[nen_tang].is_set() else "Hết thời gian chờ (10 phút) mà cửa sổ chưa đóng. Bấm nút để thử lại.")
            return
        da_dong_cua_so = True
        _dat_dang_nhap(nen_tang, "waiting", "Đang kiểm tra phiên đăng nhập...")
        with _CuaSoGiu(nen_tang) as cs:
            ok = _da_dang_nhap(cs)
        if not ok:
            _dat_dang_nhap(nen_tang, "failed", f"Chưa thấy phiên đăng nhập {ten}: có thể bạn đóng cửa sổ trước khi đăng nhập xong. Bấm nút để thử lại.")
            return
        with _dich_lock:
            d = _doc()
            d["dang_nhap"][nen_tang] = time.strftime("%Y-%m-%dT%H:%M:%S")
            _ghi(d)
        _dat_dang_nhap(nen_tang, "done", f"Đã đăng nhập {ten}.")
        lay_thong_tin_nen(nen_tang)               # luồng khác, chờ khoá hồ sơ này được nhả ở finally rồi mới mở cửa sổ lấy tên và logo
    except (DangLoi, chat_web.WebChatError) as e:
        _dat_dang_nhap(nen_tang, "failed", str(e))
    except Exception as e:
        _dat_dang_nhap(nen_tang, "failed", chat_web.loi_dang_nhap(e, da_dong_cua_so))
    finally:
        if proc is not None and proc.poll() is None:
            try:
                chat_web._shutdown(proc, None)
            except Exception:
                pass
        _khoa_trinh_duyet[nen_tang].release()


def dang_nhap_bat_dau(nen_tang: str) -> dict:
    if nen_tang not in NEN_TANG:
        raise HTTPException(404, "Nền tảng không được hỗ trợ.")
    _can_san_sang(nen_tang)
    if not dieu_khien_trinh_duyet.tim_trinh_duyet():
        raise HTTPException(503, "Không tìm thấy Edge hoặc Chrome trên máy (đặt CHROME_PATH nếu cài ở chỗ khác).")
    with _dang_nhap_lock:
        if _dang_nhap[nen_tang]["state"] == "waiting":
            return trang_thai()
    if not _khoa_trinh_duyet[nen_tang].acquire(blocking=False):
        raise HTTPException(409, f"Đang đăng {NEN_TANG[nen_tang]['ten']} bằng trình duyệt, hãy thử lại khi xong.")
    _dang_nhap_huy[nen_tang].clear()
    _dat_dang_nhap(nen_tang, "waiting", "Đang mở cửa sổ đăng nhập...")
    threading.Thread(target=_chay_dang_nhap, args=(nen_tang,), daemon=True, name=f"dang-nhap-{nen_tang}").start()
    return trang_thai()


def dang_nhap_huy(nen_tang: str) -> dict:
    if nen_tang not in NEN_TANG:
        raise HTTPException(404, "Nền tảng không được hỗ trợ.")
    _dang_nhap_huy[nen_tang].set()
    return trang_thai()


# ---------------------------------------------------------------- tên và logo của nơi đăng
# Trả JSON {ten, r: [trái, trên, rộng, cao], sx, sy} khi đã thấy cả tên lẫn ảnh đại diện, rỗng nếu chưa. YouTube Studio: tên ở #entity-name, ảnh
# đại diện là ảnh yt3.ggpht.com lớn ở thanh bên. Facebook: ảnh đại diện là `svg image` lớn nhất đầu trang, tên là chữ cỡ lớn nhất bên phải nó
# (trang cá nhân và page cùng bố cục; không có thẻ h1 nên phải dò theo cỡ chữ). Cửa sổ hẹp thì Facebook xếp tên DƯỚI avatar chứ không bên phải
# (đã gặp khi mở cửa sổ 1280px), nên chỉ đòi tên nằm quanh avatar và không chồng lên nó.
_JS_THONG_TIN = {
    # YouTube: Studio THU GỌN thanh bên khi viewport hẹp (đã đo 11/11/2026: rộng ≥ 1280 thì avatar thanh bên 112 px, cửa sổ app mở "1280,900" chỉ còn
    # viewport 1256 nên avatar thu còn 32 px và bộ dò cũ đòi ≥ 60 px không bao giờ khớp). Nên KHÔNG đòi cỡ avatar: lấy ảnh yt3 gần #entity-name nhất
    # (avatar của kênh đang xem ở thanh bên, không phải avatar tài khoản ở góc trên phải).
    "youtube": ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);const n=document.querySelector('#entity-name');"
                "if(!n||!(n.innerText||'').trim())return '';const a=n.getBoundingClientRect();"
                "const d=x=>{const b=x.getBoundingClientRect();return Math.hypot(b.left+b.width/2-(a.left+a.width/2),b.top+b.height/2-(a.top+a.height/2));};"
                "const i=[...document.querySelectorAll('img')].filter(x=>/yt3\\.(ggpht|googleusercontent)\\.com/.test(x.src)&&x.getBoundingClientRect().width>=24&&x.complete&&x.naturalWidth>=48&&vis(x)).sort((p,q)=>d(p)-d(q))[0];"
                "if(!i)return '';const b=i.getBoundingClientRect();"
                "return JSON.stringify({ten:n.innerText.trim(),r:[b.left,b.top,b.width,b.height],sx:scrollX,sy:scrollY});})()"),
    # TikTok: trang cá nhân @tên: tên hiển thị là một trong [data-e2e=user-title]/[user-subtitle] (hai thẻ đổi vai nhau giữa các bố cục, nên lấy cái KHÁC
    # @handle trong link), ảnh đại diện trong [data-e2e=user-avatar]
    "tiktok": ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
               "const h=decodeURIComponent(location.pathname.replace('/@','').split('/')[0]).toLowerCase();"
               "const c=['user-title','user-subtitle'].map(k=>document.querySelector('[data-e2e=\"'+k+'\"]')).filter(e=>e&&(e.innerText||'').trim());"
               "const n=c.find(e=>e.innerText.trim().toLowerCase()!==h)||c[0];"
               "const i=document.querySelector('[data-e2e=\"user-avatar\"] img');"
               "if(!n||!(n.innerText||'').trim()||!i||!i.complete||i.naturalWidth<50||!vis(i))return '';const b=i.getBoundingClientRect();"
               "return JSON.stringify({ten:n.innerText.trim(),r:[b.left,b.top,b.width,b.height],sx:scrollX,sy:scrollY});})()"),
    "facebook": ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
                 "const av=[...document.querySelectorAll('svg image')].find(i=>{const b=i.getBoundingClientRect();return b.width>=100&&b.width<=260&&b.top<500&&vis(i.closest('svg')||i);});"
                 "if(!av)return '';const a=av.getBoundingClientRect();"
                 "const c=[...document.querySelectorAll('span,div,h1,h2')].filter(e=>{const b=e.getBoundingClientRect();"
                 "return (e.innerText||'').trim()&&e.children.length<=3&&b.top>=a.top-60&&b.top<=a.bottom+140&&!(b.left<a.right&&b.right>a.left&&b.top<a.bottom&&b.bottom>a.top)&&parseFloat(getComputedStyle(e).fontSize)>=24&&vis(e);})"
                 ".sort((x,y)=>parseFloat(getComputedStyle(y).fontSize)-parseFloat(getComputedStyle(x).fontSize));"
                 "if(!c.length)return '';return JSON.stringify({ten:c[0].innerText.trim().split('\\n')[0],r:[a.left,a.top,a.width,a.height],sx:scrollX,sy:scrollY});})()"),
}


# Chẩn đoán khi không đọc được tên/logo (chỉ YouTube): lỗi này chỉ xảy ra với giao diện thật nên không có đoạn này thì không biết do viewport
# hẹp, do đổi giao diện hay do chưa tải xong.
_JS_CHAN_DOAN = {
    "youtube": ("(()=>{const n=document.querySelector('#entity-name');"
                "const im=[...document.querySelectorAll('img')].filter(x=>/yt3\\./.test(x.src)).map(x=>Math.round(x.getBoundingClientRect().width)+'px/'+x.naturalWidth+(x.complete?'':' dang tai'));"
                "return JSON.stringify({vw:innerWidth,vh:innerHeight,ten:n?(n.innerText||'').trim().slice(0,40):null,anh_yt3:im.slice(0,6)});})()"),
}
CUA_SO_THONG_TIN = {"youtube": "1440,900"}      # YouTube Studio chỉ mở thanh bên (avatar to) khi viewport rộng đủ; nền tảng khác giữ 1280,900


def _url_thong_tin(dich: dict) -> str:
    """Trang để đọc tên và logo: link do server dựng lại từ mã đã kiểm tra, như các đường điều hướng khác."""
    if dich["nen_tang"] == "tiktok":
        m = TT_HANDLE.match(urlparse(dich["url"]).path)
        if not m:
            raise DangLoi("Link TikTok đã lưu không hợp lệ.")
        return f"https://www.tiktok.com/@{m.group(1)}"
    if dich["nen_tang"] == "youtube":
        m = YT_KENH.match(urlparse(dich["url"]).path)
        if not m:
            raise DangLoi("Link kênh YouTube đã lưu không hợp lệ.")
        return f"https://studio.youtube.com/channel/{m.group(1)}"
    if (dich.get("loai") or "page") == "ca_nhan":
        return "https://www.facebook.com/me"
    m = re.search(r"asset_id=(\d{5,25})$", dich["url"])
    if not m:
        raise DangLoi("Link page Facebook đã lưu không hợp lệ.")
    return f"https://www.facebook.com/profile.php?id={m.group(1)}"


def lay_thong_tin(dich_id: str) -> dict:
    """Mở trình duyệt (đã đăng nhập) tới trang của nơi đăng, đọc TÊN kênh/page và chụp LOGO, lưu vào `data/dich_dang/<mã>.png`. Tên chỉ thay
    `ten` khi người dùng không tự đặt tên. Mở một cửa sổ trong vài giây. Lỗi thì DangLoi (thông báo tiếng Việt)."""
    dich = _tim_dich(dich_id)
    nt = dich["nen_tang"]
    _can_dang_nhap(nt)
    with _khoa_trinh_duyet[nt]:
        with _CuaSoGiu(nt, CUA_SO_THONG_TIN.get(nt, "1280,900")) as cs:
            if nt == "youtube":                     # kênh khác kênh đang hoạt động của phiên: tự chuyển kênh trước khi đọc tên và logo
                _yt_mo_kenh(cs, dich, _url_thong_tin(dich), YT_JS_STUDIO_KENH,
                            "Không đọc được tên và logo trên trang YouTube (mạng chậm hoặc giao diện đã đổi).")
            else:
                cs.di_den(_url_thong_tin(dich))
            han = time.time() + TRANG_TOI_DA
            tt = None
            while time.time() < han:
                h = cs.js("location.hostname") or ""
                if "accounts.google" in h or "/login" in (cs.js("location.pathname") or ""):
                    raise DangLoi(f"Phiên đăng nhập {NEN_TANG[nt]['ten']} đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng.")
                try:
                    tt = json.loads(cs.js(_JS_THONG_TIN[nt]) or "null")
                except Exception:
                    tt = None
                if tt:
                    break
                time.sleep(BUOC_NGHI)
            if not tt:
                chan_doan = ""
                if nt in _JS_CHAN_DOAN:
                    try:
                        chan_doan = str(cs.js(_JS_CHAN_DOAN[nt]) or "")[:300]
                    except Exception:
                        pass
                raise DangLoi(f"Không đọc được tên và logo trên trang {NEN_TANG[nt]['ten']} (sai kênh, không có quyền hoặc giao diện đã đổi)."
                              + (f" [Chẩn đoán: {chan_doan}]" if chan_doan else ""))
            png = b""
            for _ in range(4):                      # ảnh đại diện tải trễ: chụp ra ảnh trắng/rất nhỏ thì đợi rồi chụp lại
                time.sleep(1.0)
                x, y, w, h = tt["r"]
                png = cs.chup(x + tt.get("sx", 0), y + tt.get("sy", 0), w, h)
                if len(png) >= ANH_TOI_THIEU:
                    break
                try:
                    tt = json.loads(cs.js(_JS_THONG_TIN[nt]) or "null") or tt
                except Exception:
                    pass
            if len(png) < ANH_TOI_THIEU:
                raise DangLoi(f"Logo trên trang {NEN_TANG[nt]['ten']} chưa tải xong, hãy thử lại.")
    ten = re.sub(r"\s+", " ", str(tt.get("ten") or "")).strip()[:MAX_TEN]
    ANH_DIR.mkdir(parents=True, exist_ok=True)
    (ANH_DIR / f"{dich['id']}.png").write_bytes(png)
    with _dich_lock:
        d = _doc()
        for x in d["dich"]:
            if x["id"] == dich["id"]:
                x["ten_kenh"] = ten
                x["anh_luc"] = int(time.time())
                if not x.get("ten_tu_dat") and ten:
                    x["ten"] = ten
                dich = x
        _ghi(d)
    return dich


def lay_thong_tin_nen(nen_tang: str, chi_thieu: bool = True) -> None:
    """Lấy tên và logo cho các nơi đăng của một nền tảng ở luồng nền (sau khi đăng nhập xong hoặc vừa lưu nơi đăng mới). Lỗi chỉ bỏ qua:
    đây là thông tin hiển thị, không được làm hỏng việc đăng nhập."""
    def chay():
        for x in danh_sach_dich():
            if x["nen_tang"] != nen_tang or (chi_thieu and x.get("anh_luc")):
                continue
            try:
                lay_thong_tin(x["id"])
            except Exception:
                pass
    threading.Thread(target=chay, daemon=True, name=f"dang-thong-tin-{nen_tang}").start()


# ---------------------------------------------------------------- YouTube
# Phiên YouTube chỉ có MỘT kênh đang hoạt động. Mở Studio của kênh KHÁC cùng tài khoản thì YouTube không tự chuyển mà hiện trang "Rất tiếc, bạn
# không có quyền xem trang này" kèm liên kết `channel_switcher` (đã đo 28/10/2026), nên bộ đăng tự chuyển: mở `channel_switcher` (YouTube đưa
# sang youtube.com/account, mục "Tất cả các kênh") rồi bấm đúng dòng kênh, YouTube tự về Studio của kênh đó. Nhận ra trang không có quyền bằng
# chính liên kết này, không dựa vào chữ (chữ đổi theo ngôn ngữ tài khoản).
YT_JS_SAI_KENH = ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
                  "const f=r=>{for(const a of r.querySelectorAll('a[href*=\"channel_switcher\"]'))if(vis(a))return true;"
                  "for(const e of r.querySelectorAll('*'))if(e.shadowRoot&&f(e.shadowRoot))return true;return false;};return f(document);})()")
YT_JS_STUDIO_KENH = "!!document.querySelector('#entity-name')"                  # Studio của kênh đã mở: tên kênh ở đầu thanh bên
YT_JS_DS_KENH = ("(()=>{const n=[...document.querySelectorAll('ytd-account-item-renderer #channel-title')].map(e=>(e.innerText||'').trim());"
                 "return n.length?JSON.stringify(n):'';})()")                       # tên các kênh của tài khoản, theo thứ tự trên trang
YT_JS_TOA_DO_KENH = ("(()=>{const e=document.querySelectorAll('ytd-account-item-renderer')[%d];if(!e)return '';e.scrollIntoView({block:'center'});"
                     "const b=e.getBoundingClientRect();return JSON.stringify({x:b.left+b.width/2,y:b.top+b.height/2});})()")
YT_JS_DONG_HOAT_DONG = ("(()=>{const d=[...document.querySelectorAll('ytd-account-item-renderer')];"
                        "return d.findIndex(e=>e.hasAttribute('enable-ring-for-active-account'));})()")   # dòng của kênh đang hoạt động (vòng quanh avatar), -1 nếu không thấy
YT_CHUYEN_TOI_DA = 30           # giây chờ YouTube về Studio sau khi bấm một dòng kênh
# Kênh CÓ trong danh sách của tài khoản (khớp tên) mà bấm chuyển xong YouTube vẫn báo không có quyền: thử thêm ngần này lần trước khi báo lỗi, mỗi lần ĐI VÒNG
# qua một kênh trung gian (`_yt_trung_gian`) rồi mới bấm kênh đích, lần cuối trong một tab MỚI. Lỗi thật 07/12/2026, kênh "AI Short Videos": đo bằng cách
# chuyển sang từng kênh rồi sang nó (chỉ đọc tên/logo), lỗi đi theo CẶP kênh và lặp lại được: đứng ở "Ẩm thực và Đời sống" (4/4 lần) hay "CHILL MUSIC" thì
# không sang được, đứng ở "Sân Khấu Vui Nhộn" hay "Thơ Phạm Review" thì sang ngay; bấm lại từ cùng kênh đứng trước thì vẫn hỏng. Trang "Tất cả các kênh"
# ghi "Bạn là người quản lý" ở các kênh được chia sẻ quyền (AI Short Videos, Thơ Phạm Review, Trí Tuệ Người Xưa); chưa biết vì sao YouTube từ chối nên không
# đoán theo nhóm. Tab mới: đo 02/11/2026, trong tab đã dùng chuyển kênh 0/6 lần được, tab mới 7/7.
YT_CHUYEN_LAI = 2
YT_NGHI_TRUOC_THU_LAI = 3       # giây nghỉ trước mỗi lần chuyển lại


def _thu(cs: _CuaSo, bieu_thuc: str):
    """Chạy JS; trang đang chuyển (lỗi) thì coi như chưa có kết quả."""
    try:
        return cs.js(bieu_thuc)
    except Exception:
        return None


def _yt_cho_studio(cs: _CuaSo, goc: str) -> tuple:
    """Sau khi bấm một dòng kênh: chờ Studio của kênh đích mở được hoặc vẫn báo không có quyền. YouTube thường tự về `next`; quá 12 giây vẫn ở
    youtube.com thì tự mở Studio. Trả (mở được?, diễn biến): diễn biến (rỗng khi mở được; ngắn vì lỗi chỉ giữ `LOI_TOI_DA` ký tự) cho đoạn chẩn đoán,
    để biết YouTube có nhận cú bấm không (tự về Studio rồi mới báo không có quyền) hay bộ đăng phải tự mở lại Studio, và đã phải bấm "Tôi hiểu" chưa."""
    bat_dau, da_mo, tb = time.time(), False, ""
    while time.time() < bat_dau + YT_CHUYEN_TOI_DA:
        if "studio.youtube.com" in (_thu(cs, "location.hostname") or ""):
            if _thu(cs, YT_JS_STUDIO_KENH):
                return True, ""
            if _thu(cs, YT_JS_SAI_KENH):
                cach = "không tự về Studio, mở lại sau 12s" if da_mo else f"tự về Studio sau {int(time.time() - bat_dau)}s"
                return False, cach + tb
        else:
            if _yt_tat_thong_bao(cs):                       # thông báo "Hoạt động cá nhân..." có thể hiện sau khi bấm kênh, chặn YouTube chuyển tiếp về Studio
                tb = ", bấm Tôi hiểu"
            if not da_mo and time.time() > bat_dau + 12:
                cs.di_den(goc)
                da_mo = True
        time.sleep(BUOC_NGHI)
    return False, f"quá {YT_CHUYEN_TOI_DA}s chưa vào Studio{tb}"


def _yt_trung_gian(so_dong: int, khop: list, hoat_dong: int | None) -> list:
    """Các dòng kênh trung gian để ĐI VÒNG khi chuyển thẳng sang kênh đích bị từ chối (xem `YT_CHUYEN_LAI`): bỏ kênh đích và kênh đang hoạt động (bấm nó không
    đổi gì), lấy dòng ĐẦU rồi dòng CUỐI còn lại. Trang đã đo xếp kênh của chính tài khoản trước, kênh "Bạn là người quản lý" sau, nên hai dòng này thường khác
    nhóm. Hàm thuần."""
    con = [i for i in range(so_dong) if i not in khop and i != hoat_dong]
    return list(dict.fromkeys(con[:1] + con[-1:]))


def _yt_chuyen_kenh(cs: _CuaSo, ma_kenh: str, ten_kenh: str, buoc, ly_do: str = "") -> None:
    """Chuyển kênh đang hoạt động của phiên YouTube sang kênh `ma_kenh`. Biết tên kênh (`ten_kenh`) thì bấm đúng dòng trùng tên; không biết
    hoặc không khớp (kênh vừa đổi tên) thì thử lần lượt từng kênh, mỗi lần kiểm tra Studio của kênh đích đã mở được chưa. Bấm bằng chuột thật.
    Kênh CÓ trong danh sách (khớp tên) mà bấm xong YouTube vẫn báo không có quyền thì chuyển lại thêm `YT_CHUYEN_LAI` lần, mỗi lần đi vòng qua một kênh
    trung gian (`_yt_trung_gian`) trước, lần cuối trong tab mới; được ở lần thử lại thì ghi "Lưu ý" (kèm kênh trung gian) để biết lỗi này xảy ra bao lâu
    một lần và đi vòng qua kênh nào thì được. Không chuyển được thì DangLoi kèm đoạn chẩn đoán (`ly_do` phải chuyển, các kênh YouTube thấy được hoặc kênh
    đang hoạt động, dòng đã bấm, diễn biến từng lần bấm, trang cuối) vì lỗi này chỉ xảy ra ngoài đời và không có chẩn đoán thì không biết YouTube đã đổi
    giao diện hay tài khoản thiếu quyền."""
    buoc("Đang chuyển sang kênh YouTube đã chọn...")
    goc = f"https://studio.youtube.com/channel/{ma_kenh}"

    def mo_danh_sach() -> list:
        cs.di_den(f"https://www.youtube.com/channel_switcher?next={goc}")
        ds = json.loads(cs.cho(YT_JS_DS_KENH, TRANG_TOI_DA, "danh sách các kênh của tài khoản YouTube"))
        _yt_tat_thong_bao(cs, YT_CHO_THONG_BAO)             # kênh được chia sẻ quyền: YouTube hiện "Hoạt động cá nhân của bạn..." đè lên danh sách, phải bấm "Tôi hiểu" trước
        return ds

    def chuan(s: str) -> str:
        return re.sub(r"\s+", " ", s or "").strip().casefold()

    def bam(i: int):
        """Bấm dòng `i` của danh sách đang mở; trả (Studio của kênh đích mở được?, diễn biến) của `_yt_cho_studio`, None khi không thấy dòng."""
        vi_tri = json.loads(_thu(cs, YT_JS_TOA_DO_KENH % i) or "null")
        if not vi_tri:
            return None
        cs.chuot(vi_tri["x"], vi_tri["y"])
        return _yt_cho_studio(cs, goc)

    da_bam, dien_bien = [], []

    def thu(cac_dong, mo_lai: bool) -> bool:
        """Bấm lần lượt các dòng (mở lại danh sách trước mỗi dòng, trừ dòng đầu khi danh sách vừa mở); True khi Studio của kênh đích mở được."""
        for lan, i in enumerate(cac_dong):
            if lan or mo_lai:
                mo_danh_sach()                              # lần trước bấm nhầm kênh hoặc YouTube vẫn từ chối: quay lại danh sách
            kq = bam(i)
            if kq is None:
                continue
            da_bam.append(i)
            if kq[0]:
                return True
            dien_bien.append(f"lần {len(da_bam)}: {kq[1]}")  # chỉ in ra khi kênh khớp tên (xem cuối hàm)
        return False

    ds = mo_danh_sach()
    try:
        hoat_dong = int(_thu(cs, YT_JS_DONG_HOAT_DONG))
    except (TypeError, ValueError):
        hoat_dong = -1
    hoat_dong = hoat_dong if 0 <= hoat_dong < len(ds) else None     # YouTube bỏ dấu kênh đang hoạt động: vẫn đi vòng, chỉ không loại được nó
    khop = [i for i, t in enumerate(ds) if ten_kenh and chuan(t) == chuan(ten_kenh)]
    if thu(khop or range(len(ds)), False):
        return
    trung_gian = _yt_trung_gian(len(ds), khop, hoat_dong) if khop else []
    tab_moi = False
    for lan in range(YT_CHUYEN_LAI if khop else 0):
        tab_moi = lan == YT_CHUYEN_LAI - 1
        qua = trung_gian[min(lan, len(trung_gian) - 1)] if trung_gian else None   # hết kênh trung gian khác thì đi vòng lại qua kênh cuối
        cach = (f" qua kênh \"{ds[qua]}\"" if qua is not None else "") + (" trong tab mới" if tab_moi else "")
        buoc(f"YouTube vẫn báo không có quyền xem kênh sau khi chuyển, đang chuyển lại{cach} (lần {lan + 2}/{YT_CHUYEN_LAI + 1})...")
        time.sleep(YT_NGHI_TRUOC_THU_LAI)
        if tab_moi:
            try:
                cs.tab_moi()
                dien_bien.append("tab mới")
            except Exception as e:                          # không mở được tab mới: vẫn thử lại trong tab cũ
                tab_moi = False
                cach = cach.replace(" trong tab mới", "")
                dien_bien.append(f"không mở được tab mới ({type(e).__name__})")
        duoc = False
        if qua is not None:                                 # đổi kênh đang hoạt động sang kênh trung gian trước; YouTube rồi về Studio của kênh đích (thường vẫn báo không có quyền)
            mo_danh_sach()
            kq = bam(qua)
            duoc = bool(kq and kq[0])
            dien_bien.append(f"qua [{qua}]" + ("" if kq else ": không thấy dòng"))   # kết quả riêng của bước này không quan trọng: thường vẫn bị báo không có quyền
        if duoc or thu(khop, True):
            buoc(f"Lưu ý: chuyển thẳng sang kênh YouTube này bị báo không có quyền xem kênh, chuyển lại lần {lan + 2}{cach} thì được.")
            return
    trang_cuoi = f"{_thu(cs, 'location.hostname') or '?'}{_thu(cs, 'location.pathname') or ''}"
    # Giữ cả câu dưới `LOI_TOI_DA` (Kho còn thêm "YouTube: " ở đầu) để đoạn diễn biến và trang cuối không bị cắt: khi khớp tên thì không kể lại cả danh sách kênh.
    if khop and da_bam:                                     # kênh nằm trong danh sách của tài khoản, đã bấm được: không phải thiếu quyền mà YouTube từ chối
        da_thu = [x for x, co in (("qua kênh khác", trung_gian), ("trong tab mới", tab_moi)) if co]
        raise DangLoi(f"YouTube vẫn báo không có quyền xem kênh dù kênh có trong danh sách của tài khoản (đã chuyển sang nó {len(da_bam)} lần"
                      f"{', cả ' + ' và '.join(da_thu) if da_thu else ''}). Bấm Đăng lại sau ít phút; lặp lại thì mở Studio bằng tay kiểm tra. "
                      f"[Chẩn đoán: lý do chuyển = {ly_do or 'không rõ'}; kênh đang hoạt động = "
                      f"{'[%d] %s' % (hoat_dong, ds[hoat_dong]) if hoat_dong is not None else 'không rõ'}; khớp tên ở dòng {khop} trong {len(ds)} kênh; "
                      f"diễn biến = {' | '.join(dien_bien) or 'không có'}; trang cuối = {trang_cuoi}]")
    raise DangLoi("Đã thử chuyển kênh nhưng YouTube vẫn không cho mở kênh này: tài khoản đang đăng nhập không có quyền với kênh đó "
                  "(đăng nhập lại bằng tài khoản quản lý kênh) hoặc giao diện chuyển kênh của YouTube đã đổi. "
                  f"[Chẩn đoán: lý do chuyển = {ly_do or 'không rõ'}; kênh thấy được = {' | '.join(map(str, ds)) or 'không có'}; "
                  f"tên kênh đã lưu = {ten_kenh or 'chưa có'}; khớp tên ở dòng {khop or 'không'}; đã bấm dòng {da_bam or 'không dòng nào'}; "
                  f"trang cuối = {trang_cuoi}]")


def _yt_kenh_dang_mo(cs: _CuaSo) -> str | None:
    """Mã kênh (UC...) trong địa chỉ Studio đang mở. None khi không đọc được hoặc địa chỉ không mang mã kênh (không phải Studio, đang chuyển
    trang, trang không có `/channel/UC...`): không có bằng chứng thì KHÔNG coi là sai kênh, để không chặn nhầm việc đăng đúng."""
    if _thu(cs, "location.hostname") != "studio.youtube.com":
        return None
    duong = _thu(cs, "location.pathname")
    m = YT_KENH.match(duong) if isinstance(duong, str) else None
    return m.group(1) if m else None


def _yt_phai_dung_kenh(cs: _CuaSo, dich: dict, ma_kenh: str) -> bool:
    """Chốt chặn chống đăng nhầm kênh: Studio đang mở mà mang mã kênh KHÁC kênh đã chọn thì DangLoi (chưa bấm Đăng nên chưa có bài công khai).
    Chỉ chặn khi thấy mã kênh khác rõ ràng; không đọc được thì cho qua (xem `_yt_kenh_dang_mo`). Gọi lúc mở Studio (`_yt_mo_kenh`) và ngay
    trước nút Đăng cuối (`_dang_youtube`), vì YouTube có thể đổi kênh giữa chừng (kênh đang hoạt động của phiên là kênh khác).
    Trả True khi ĐÃ xác nhận Studio đang ở đúng kênh, False khi không đọc được mã kênh (cho qua nhưng chưa xác nhận)."""
    dang_mo = _yt_kenh_dang_mo(cs)
    if dang_mo and dang_mo != ma_kenh:
        ten = str(dich.get("ten_kenh") or dich.get("ten") or "đã chọn")
        raise DangLoi(f"Đã dừng để không đăng nhầm kênh: YouTube đang mở Studio của một kênh khác (mã {dang_mo}) trong khi video này phải đăng lên "
                      f"\"{ten}\" (mã {ma_kenh}). Chưa bấm Đăng nên chưa có bài công khai nào; nếu video đã tải lên thì chỉ là bản nháp ở kênh kia, "
                      "xoá ở YouTube Studio. Bấm Đăng lại để thử lại (bộ đăng sẽ chuyển kênh).")
    return dang_mo == ma_kenh


def _yt_mo_kenh(cs: _CuaSo, dich: dict, url: str, ok_js: str, loi_het_gio: str, buoc=None) -> None:
    """Mở `url` (trang Studio của kênh `dich`) và chờ tới khi `ok_js` đúng. YouTube báo không có quyền xem vì phiên đang ở kênh KHÁC của cùng
    tài khoản thì chuyển kênh (`_yt_chuyen_kenh`) một lần rồi mở lại. Trang mở được nhưng địa chỉ Studio mang mã kênh KHÁC (YouTube tự đổi
    sang kênh đang hoạt động) thì cũng chuyển kênh một lần; chuyển rồi mà vẫn sai thì DangLoi (`_yt_phai_dung_kenh`), không đăng. Phiên hết
    hạn hoặc quá giờ thì DangLoi."""
    buoc = buoc or (lambda _m: None)
    m = YT_KENH.match(urlparse(dich["url"]).path)
    if not m:
        raise DangLoi("Link kênh YouTube đã lưu không hợp lệ.")
    cs.di_den(url)
    da_chuyen = False
    han = time.time() + TRANG_TOI_DA
    while time.time() < han:
        if "accounts.google" in (_thu(cs, "location.hostname") or ""):
            raise DangLoi("Phiên đăng nhập YouTube đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng.")
        if _thu(cs, ok_js):
            khac = _yt_kenh_dang_mo(cs)
            if khac in (None, m.group(1)):
                return                                       # đúng kênh đã chọn (hoặc không có bằng chứng sai kênh)
            if da_chuyen:
                _yt_phai_dung_kenh(cs, dich, m.group(1))     # đã chuyển kênh rồi mà Studio vẫn ở kênh khác: dừng, tuyệt đối không đăng
            buoc("Lưu ý: YouTube đã mở Studio của kênh khác kênh đã chọn, bộ đăng tự chuyển kênh.")
            _yt_chuyen_kenh(cs, m.group(1), str(dich.get("ten_kenh") or ""), buoc, f"Studio tự mở ra kênh khác (mã {khac})")
            da_chuyen = True
            cs.di_den(url)
            han = time.time() + TRANG_TOI_DA
            continue
        if not da_chuyen and _thu(cs, YT_JS_SAI_KENH):
            _yt_chuyen_kenh(cs, m.group(1), str(dich.get("ten_kenh") or ""), buoc, "YouTube hiện trang không có quyền xem (kênh đang hoạt động là kênh khác)")
            da_chuyen = True
            cs.di_den(url)
            han = time.time() + TRANG_TOI_DA
            continue
        time.sleep(BUOC_NGHI)
    raise DangLoi(loi_het_gio)


YT_JS_AI_CO ="document.querySelector(\"tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES']\")"
# Mục "Đối tượng người xem" của trang Chi tiết: hai nút chọn có `name` cố định (ô "Không" đã chạy thật từ lâu; ô "Có" cùng nhóm `ytkc-made-for-kids-select`)
YT_TRE_EM = "VIDEO_MADE_FOR_KIDS_MFK"
YT_KHONG_TRE_EM = "VIDEO_MADE_FOR_KIDS_NOT_MFK"


# "Ngôn ngữ video" (28/11/2026, mục 5 của kế hoạch tăng độ phủ YouTube): nằm sau "Hiện thêm" (`#toggle-button`) của trang Chi tiết, ô
# `ytcp-form-language-input#language-input` (chữ "Ngôn ngữ video / Chọn" khi chưa đặt) có `#trigger` mở `ytcp-text-menu` > `tp-yt-paper-listbox#paper-list` >
# `tp-yt-paper-item[test-id=<mã>]` (Tiếng Việt = `test-id="vi"`, role=option). Đã dò thật trên trang Chi tiết của video đã đăng (Thơ Phạm Review, chỉ đọc, không
# chọn): video AutoReup đã đăng đều để trống ô này. Đặt đúng ngôn ngữ thì YouTube tạo phụ đề tự động đúng tiếng (tìm kiếm hiểu được nội dung).
YT_O_NGON_NGU = "ytcp-form-language-input#language-input"
YT_JS_CHU_NGON_NGU = ("(()=>{const o=document.querySelector('" + YT_O_NGON_NGU + "');"
                      "return (o&&(o.offsetParent||o.getClientRects().length))?(o.innerText||'').normalize('NFC'):null;})()")
YT_JS_MO_NGON_NGU = ("(()=>{const t=document.querySelector('" + YT_O_NGON_NGU + " #trigger, " + YT_O_NGON_NGU + " ytcp-text-dropdown-trigger');"
                     "if(!t)return false;t.scrollIntoView({block:'center'});t.click();return true;})()")
YT_JS_CHON_NGON_NGU = ("(()=>{const vis=e=>!!(e&&(e.offsetParent||e.getClientRects().length));"
                       "const m=[...document.querySelectorAll('ytcp-text-menu tp-yt-paper-item[test-id=\"%s\"]')].find(vis);"
                       "if(!m)return false;m.scrollIntoView({block:'center'});m.click();return true;})()")
YT_JS_MENU_MO = ("(()=>[...document.querySelectorAll('ytcp-text-menu tp-yt-paper-dialog, ytcp-text-menu tp-yt-paper-listbox')]"
                 ".some(e=>!!(e.offsetParent||e.getClientRects().length)))()")
TEN_NGON_NGU = {"vi": "Tiếng Việt"}
YT_NGON_NGU_CHO = 8            # giây chờ mỗi bước (mục hiện ra, danh sách mở, YouTube ghi nhận)
LUU_Y_KHONG_DAT_NGON_NGU = "Lưu ý: không đặt được ngôn ngữ video trên YouTube ({ly_do}), bài để YouTube tự nhận ngôn ngữ."
_SO_THU_TU_SRT = re.compile(r"(?m)^\s*\d+\s*$|^\s*[\d:,.]+\s*-->.*$")


def ngon_ngu_video(muc: dict) -> str | None:
    """Mã ngôn ngữ NÓI của thành phẩm khi biết chắc (hiện chỉ "vi"): có phụ đề lồng tiếng (`srt_rel`) viết bằng tiếng Việt, hoặc không có phụ đề mà video
    gốc (`product.source_id`) nói tiếng Việt (`kho.src_lang_of`). Không chắc thì None: thà để YouTube tự nhận còn hơn đặt sai (phụ đề tự động sai tiếng)."""
    from backend.tu_dong_hoa.services.bai_dang import la_tieng_viet
    srt = lib._srt_path(muc) if muc.get("srt_rel") else None
    if srt is not None:
        try:
            chu = srt.read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            return None
        return "vi" if la_tieng_viet(_SO_THU_TU_SRT.sub(" ", chu)) else None
    sp = muc.get("product") if isinstance(muc.get("product"), dict) else {}
    goc = lib.get_item(str(sp.get("source_id") or "")) if sp.get("source_id") else None
    return "vi" if goc and lib.src_lang_of(goc)[0] == "vi" else None


def _yt_dat_ngon_ngu(cs: _CuaSo, ma: str, buoc) -> bool:
    """Đặt "Ngôn ngữ video" = `ma` ở trang Chi tiết. KHÔNG BAO GIỜ làm hỏng việc đăng: không đặt được thì đóng danh sách, ghi "Lưu ý" và trả False."""
    ten = TEN_NGON_NGU.get(ma, ma)
    buoc(f"Đang đặt ngôn ngữ video: {ten}...")

    def doi(bieu_thuc, han_giay=YT_NGON_NGU_CHO):
        han = time.time() + han_giay
        while True:
            kq = cs.js(bieu_thuc)
            if kq or time.time() >= han:
                return kq
            time.sleep(BUOC_NGHI)
    try:
        chu = cs.js(YT_JS_CHU_NGON_NGU)
        if chu is None:                                   # mục còn ẩn sau "Hiện thêm" (bước nhãn AI có thể đã mở nó)
            cs.bam("#toggle-button", "nút Hiện thêm")
            chu = doi(YT_JS_CHU_NGON_NGU)
            if chu is None:
                raise DangLoi("không thấy ô Ngôn ngữ video")
        if ten in chu:
            buoc(f"Ngôn ngữ video đã là {ten}.")
            return True
        if not cs.js(YT_JS_MO_NGON_NGU):
            raise DangLoi("không mở được ô Ngôn ngữ video")
        if not doi(YT_JS_CHON_NGON_NGU % ma):
            raise DangLoi(f"không thấy {ten} trong danh sách")
        if not doi(f"(()=>{{const c={YT_JS_CHU_NGON_NGU};return !!(c&&c.includes({json.dumps(ten)}));}})()"):
            raise DangLoi("YouTube chưa ghi nhận ngôn ngữ đã chọn")
        buoc(f"Đã đặt ngôn ngữ video: {ten}.")
        return True
    except Exception as e:
        try:                                              # đóng danh sách nếu CÒN MỞ; Escape lúc không có danh sách có thể đóng cả hộp thoại tải lên
            if cs.js(YT_JS_MENU_MO):
                cs.phim("Escape")
        except Exception:
            pass
        buoc(LUU_Y_KHONG_DAT_NGON_NGU.format(ly_do=str(e)[:120]))
        return False


# "Video có liên quan" của Shorts (28/11/2026, mục 6 của kế hoạch tăng độ phủ YouTube): ô `ytcp-shorts-content-links-picker` > `ytcp-text-dropdown-trigger
# #linked-video-editor-link` (chữ "Video có liên quan / Không có") ở cột bên của trang Chi tiết, CHỈ có khi YouTube coi video là Shorts. Đã dò thật trên trang Chi
# tiết của một Shorts đã đăng (Sân Khấu Vui Nhộn): bấm ô KHÔNG mở hộp chọn video mà mở `yt-trust-tiers-wizard-dialog` ("Chỉ chủ sở hữu kênh mới lấy được quyền
# sử dụng... đề nghị chủ sở hữu chính của kênh hoàn tất quy trình xác minh"), nút đóng `#close-button` ("Đã hiểu"): tài khoản quản lý kênh chưa dùng được tính
# năng này cho tới khi chủ kênh xác minh. Hộp chọn video khi ĐƯỢC dùng CHƯA dò được: `_yt_gan_video_lien_quan` tìm dòng có ảnh của video dài
# (`ytimg.com/vi/<mã>/`) trong hộp mới mở rồi bấm nút xác nhận, không được thì đóng hộp và vẫn đăng.
YT_O_LIEN_QUAN = "ytcp-shorts-content-links-picker #linked-video-editor-link"
_YT_JS_HIEN = "const vis=e=>!!(e&&(e.offsetParent||e.getClientRects().length));"
YT_JS_CO_O_LIEN_QUAN = "(()=>{" + _YT_JS_HIEN + "return vis(document.querySelector('" + YT_O_LIEN_QUAN + "'));})()"
YT_JS_BAM_O_LIEN_QUAN = ("(()=>{const t=document.querySelector('" + YT_O_LIEN_QUAN + "');if(!t)return false;t.scrollIntoView({block:'center'});"
                         "t.click();return true;})()")
YT_JS_CHAN_LIEN_QUAN = "(()=>{" + _YT_JS_HIEN + "return [...document.querySelectorAll('yt-trust-tiers-wizard-dialog tp-yt-paper-dialog')].some(vis);})()"
YT_JS_DONG_CHAN_LIEN_QUAN = ("(()=>{" + _YT_JS_HIEN + "const b=[...document.querySelectorAll('yt-trust-tiers-wizard-dialog #close-button')].find(vis);"
                             "if(!b)return false;b.click();return true;})()")
# hộp chọn video (chưa dò được): dòng có ảnh của video `%s`, rồi nút xác nhận của chính hộp đó
YT_JS_CHON_LIEN_QUAN = ("(()=>{" + _YT_JS_HIEN + "const hs=[...document.querySelectorAll('tp-yt-paper-dialog,[role=dialog]')].filter(vis)"
                        ".filter(h=>!h.closest('ytcp-uploads-dialog')||h.querySelector('img[src*=\"/vi/\"]'));"
                        "for(const h of hs){const a=[...h.querySelectorAll('img[src*=\"/vi/%s/\"]')].find(vis);if(!a)continue;"
                        "const d=a.closest('[role=option],[role=row],[role=button],tp-yt-paper-item,ytcp-entity-card,li,button')||a;d.click();"
                        "const ok=[...h.querySelectorAll('ytcp-button,button')].filter(vis).find(b=>/^(Xong|Lưu|Chọn|Done|Save|Select)$/i.test((b.innerText||'').trim()));"
                        "if(ok)ok.click();return ok?'ok':'chua_xac_nhan';}return 'khong_thay';})()")
YT_JS_HUY_HOP_LIEN_QUAN = ("(()=>{" + _YT_JS_HIEN + "const hs=[...document.querySelectorAll('tp-yt-paper-dialog,[role=dialog]')].filter(vis).filter(h=>!h.closest('ytcp-uploads-dialog'));"
                           "for(const h of hs){const b=[...h.querySelectorAll('ytcp-button,button')].filter(vis).find(b=>/^(Huỷ|Hủy|Đóng|Cancel|Close)$/i.test((b.innerText||'').trim()));"
                           "if(b){b.click();return true;}}return false;})()")
YT_JS_DA_GAN_LIEN_QUAN = "(()=>{const t=document.querySelector('" + YT_O_LIEN_QUAN + "');return !!t&&!/Không có|None/i.test((t.innerText||'').normalize('NFC'));})()"
YT_LIEN_QUAN_CHO = 20          # giây chờ ô "Video có liên quan" hiện ra (YouTube nhận ra Shorts sau khi đọc được video)
LUU_Y_LIEN_QUAN_KHONG_CHO = ("Lưu ý: YouTube chưa cho kênh này dùng \"Video có liên quan\" (chỉ chủ sở hữu kênh đã xác minh mới dùng được) nên bản Shorts chưa gắn "
                             "link về video dài. Chủ kênh xác minh ở youtube.com/verify thì các lần đăng sau tự gắn.")
LUU_Y_LIEN_QUAN_KHONG_GAN = "Lưu ý: chưa gắn được \"Video có liên quan\" cho bản Shorts ({ly_do}), bài vẫn đăng."
BUOC_DA_GAN_LIEN_QUAN = "Đã gắn \"Video có liên quan\" về video dài."


def _yt_gan_video_lien_quan(cs: _CuaSo, ma_video: str, buoc) -> str:
    """Gắn "Video có liên quan" (video dài `ma_video`) cho bản Shorts đang tải lên. Trả da_gan | khong_cho | loi. KHÔNG BAO GIỜ làm hỏng việc đăng."""
    buoc("Đang gắn \"Video có liên quan\" về video dài...")

    def doi(bieu_thuc, han_giay):
        han = time.time() + han_giay
        while True:
            kq = cs.js(bieu_thuc)
            if kq or time.time() >= han:
                return kq
            time.sleep(BUOC_NGHI)
    try:
        if not doi(YT_JS_CO_O_LIEN_QUAN, YT_LIEN_QUAN_CHO):
            raise DangLoi("không thấy ô Video có liên quan: YouTube chưa coi video là Shorts")
        if not cs.js(YT_JS_BAM_O_LIEN_QUAN):
            raise DangLoi("không bấm được ô Video có liên quan")
        time.sleep(2.5)
        if cs.js(YT_JS_CHAN_LIEN_QUAN):
            cs.js(YT_JS_DONG_CHAN_LIEN_QUAN)
            buoc(LUU_Y_LIEN_QUAN_KHONG_CHO)
            return "khong_cho"
        kq = doi(YT_JS_CHON_LIEN_QUAN % ma_video, 8)
        if kq != "ok" or not doi(YT_JS_DA_GAN_LIEN_QUAN, 6):
            raise DangLoi("không chọn được video dài trong hộp chọn" if kq != "ok" else "YouTube chưa ghi nhận video đã chọn")
        buoc(BUOC_DA_GAN_LIEN_QUAN)
        return "da_gan"
    except Exception as e:
        try:
            cs.js(YT_JS_HUY_HOP_LIEN_QUAN)                 # hộp chọn còn mở thì đóng bằng nút Huỷ của chính nó (KHÔNG dùng Escape: có thể đóng cả hộp tải lên)
        except Exception:
            pass
        buoc(LUU_Y_LIEN_QUAN_KHONG_GAN.format(ly_do=str(e)[:120]))
        return "loi"


def video_dai_cua_shorts(muc: dict) -> dict:
    """{da_dang, link[, rieng_tu: True khi video dài để Riêng tư]} của video dài mà bản Shorts `muc` cắt ra (`product.cha`): đã đăng YouTube chưa (dấu `publish.dang.youtube`), và link bài nếu có. Thành phẩm
    dài đã bị dọn khỏi Kho thì tra sổ bài của `luot_xem` (giữ 30 ngày)."""
    cha_id = str(((muc or {}).get("product") or {}).get("cha") or "")
    cha = lib.get_item(cha_id) if cha_id else None
    dang = (((cha or {}).get("publish") or {}).get("dang") or {}) if isinstance((cha or {}).get("publish"), dict) else {}
    if "youtube" in dang:
        yt = dang.get("youtube") or {}
        return {"da_dang": True, "link": yt.get("link"), **({"rieng_tu": True} if yt.get("hien_thi") == "rieng_tu" else {})}
    try:
        from backend.tu_dong_hoa.services import luot_xem
        n = (((luot_xem._doc().get("bai") or {}).get(cha_id) or {}).get("nen_tang") or {}).get("youtube")
        if isinstance(n, dict):
            return {"da_dang": True, "link": n.get("link"), **({"rieng_tu": True} if n.get("rieng_tu") else {})}
    except Exception:
        pass
    return {"da_dang": False, "link": None}


def _yt_chon_doi_tuong(cs: _CuaSo, dich: dict, buoc) -> None:
    """Mục "Đối tượng người xem": theo cài đặt `tre_em` của nơi đăng (`sua_cai_dat_dich`, 28/11/2026; trước đó luôn chọn "Không", kể cả kênh nội dung trẻ em).
    YouTube và luật COPPA bắt buộc khai đúng; khai sai thì YouTube có thể tự đổi và phạt kênh."""
    if dich.get("tre_em"):
        cs.bam(f"[name='{YT_TRE_EM}']", "lựa chọn \"Có, video này dành cho trẻ em\"")
        buoc("Đã chọn: video dành cho trẻ em (theo cài đặt của nơi đăng).")
    else:
        cs.bam(f"[name='{YT_KHONG_TRE_EM}']", "lựa chọn \"Không, video này không dành cho trẻ em\"")


def _bat_nhan_ai_youtube(cs: _CuaSo, buoc) -> None:
    """Khai báo "Sử dụng AI" (nội dung bị thay đổi hoặc tổng hợp) của YouTube: chọn "Có". Mục này nằm sau nút "Hiện thêm" (`#toggle-button`) ở
    trang Chi tiết (đã đo 27/10/2026, radio `VIDEO_HAS_ALTERED_CONTENT_YES/NO`). Không chọn được thì DangLoi: người dùng đã yêu cầu nhãn
    nên không đăng thiếu nhãn."""
    buoc("Đang khai báo nội dung do AI tạo (YouTube)...")
    thay = f"(()=>{{const e={YT_JS_AI_CO}; return !!(e&&(e.offsetParent||e.getClientRects().length));}})()"
    if not cs.js(thay):
        cs.bam("#toggle-button", "nút Hiện thêm")
        cs.cho(thay, TRANG_TOI_DA, "mục 'Sử dụng AI' của YouTube")
    cs.bam("tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES']", "lựa chọn \"Có\" ở mục Sử dụng AI")
    cs.cho(f"(({YT_JS_AI_CO}).getAttribute('aria-checked')==='true')", TRANG_TOI_DA, "YouTube ghi nhận khai báo nội dung do AI tạo")


# Ảnh bìa riêng ở trang Chi tiết của hộp thoại tải lên (đã dò thật 28/10/2026 trên kênh AI Short Film, video ngang 16:9 dài 10 giây): mục "Hình thu nhỏ" có ô chọn
# tệp ẩn `input#file-loader` (`accept="image/jpeg,image/png"`) trong `ytcp-thumbnail-uploader` > `ytcp-video-custom-still-editor`. Lúc chưa có ảnh vùng đó hiện
# nút "Tải tệp lên" và một `img` rộng 0; đặt tệp xong thì nút mất và `img` thành ảnh thật (data:image/jpeg, 320x180) trong vòng vài giây: đó là dấu hiệu YouTube
# đã nhận ảnh. Video ngắn/Shorts hoặc kênh chưa xác minh số điện thoại có thể không có ô này (chưa thử).
YT_O_ANH_BIA = "ytcp-thumbnail-uploader input[type=file], #file-loader"
YT_JS_ANH_BIA_DA_NHAN = ("(()=>{const f=document.querySelector('#file-loader');const s=f&&f.closest('ytcp-video-custom-still-editor');"
                         "return !!(s&&[...s.querySelectorAll('img')].some(i=>i.naturalWidth>0));})()")
YT_ANH_BIA_CHO = 10            # giây chờ ô chọn ảnh bìa hiện ra sau trang Chi tiết
YT_ANH_BIA_CHO_NHAN = 15       # giây chờ YouTube nhận ảnh (hiện ảnh trong ô) sau khi đặt tệp
LUU_Y_KHONG_DAT_DUOC_ANH_BIA = ("Lưu ý: không đặt được ảnh bìa riêng lên YouTube (không thấy ô chọn ảnh bìa: video ngắn/Shorts hoặc kênh chưa xác minh số điện thoại "
                                "thì YouTube không cho) nên bài dùng ảnh bìa YouTube tự chọn.")
LUU_Y_CHUA_THAY_ANH_BIA = "Lưu ý: đã đặt ảnh bìa nhưng chưa thấy YouTube hiện ảnh trong ô (có thể chưa nhận), hãy kiểm tra ảnh bìa của bài trên YouTube Studio."
LUU_Y_KHONG_CO_ANH_BIA = "Lưu ý: video này chưa có ảnh bìa mới nên bài dùng ảnh bìa mặc định của nền tảng."
LUU_Y_KHONG_CO_ANH_BIA_GOC = "Lưu ý: không dùng được ảnh bìa gốc ({ly_do}) nên bài dùng ảnh bìa mặc định của nền tảng."
LUU_Y_CHUA_DAT_ANH_BIA = "Lưu ý: ảnh bìa mới chưa tự đặt được lên {ten} (hiện YouTube, TikTok và Facebook Page đặt được) nên bài dùng ảnh bìa mặc định của nền tảng."
BUOC_DA_DAT_ANH_BIA = "Đã đặt ảnh bìa mới ({ten})."         # nền tảng đã nhận ảnh (thấy ảnh trong ô): `ket_qua_anh_bia` đọc câu này
# Facebook Page (Meta Business Suite): bước "Tạo" của trình soạn Reels có mục "Hình thu nhỏ" (Chọn hình thu nhỏ gợi ý | Chọn khung | Tải hình ảnh lên); đã dò 29/10/2026:
# mục này hiện sau khi Facebook nhận video, nút "Tải hình ảnh lên" tạo ô chọn tệp rời như nút "Thêm video" (không có ô input sẵn trong trang)
# Dò lại 21/11/2026 (ảnh bìa không đặt được ở mọi bài, bộ đăng ghi "Lưu ý" rồi dùng ảnh Facebook tự chọn): thẻ "Tải hình ảnh lên" vẫn là `[role=button]`, bấm thẻ thì
# hiện hàng "Tải hình ảnh lên" (tiêu đề) mà nút thật ở bên phải nay là LIÊN KẾT `<a role=link>` cùng chữ, nên `bam_nut` chỉ xét nút cứ bấm lại thẻ. Bấm liên kết thì
# có ô chọn tệp (`accept="image/*"`); đặt ảnh xong ảnh hiện trong mục (viền xanh, dấu tick) và liên kết đổi thành "Thay đổi hình ảnh", không có hộp thoại cắt ảnh.
FB_TAI_ANH_BIA = ("tải hình ảnh lên", "tải ảnh lên", "upload image", "upload photo")
FB_ANH_BIA_CHO = 90            # giây chờ mục Hình thu nhỏ hiện ra (tính từ lúc bắt đầu tải video) trước khi bỏ qua ảnh bìa
FB_ANH_BIA_CHO_NHAN = 15       # giây chờ Facebook nhận ảnh (liên kết đổi thành "Thay đổi hình ảnh") trước khi bấm Tiếp
FB_JS_ANH_BIA_DA_NHAN = "(()=>{const t=(document.body.innerText||'').toLowerCase();return t.includes('thay đổi hình ảnh')||t.includes('change image');})()"
LUU_Y_CHUA_THAY_ANH_BIA_FB = "Lưu ý: đã đặt ảnh bìa nhưng chưa thấy Facebook hiện ảnh trong mục Hình thu nhỏ (có thể chưa nhận), hãy kiểm tra ảnh bìa của bài trên Facebook."
LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB = ("Lưu ý: không đặt được ảnh bìa riêng lên Facebook (không thấy nút 'Tải hình ảnh lên' ở mục Hình thu nhỏ) "
                                   "nên bài dùng ảnh bìa Facebook tự chọn.")


def _dat_anh_bia_youtube(cs: _CuaSo, anh: Path, buoc) -> bool:
    """Đặt ảnh bìa riêng cho video đang tải lên (trang Chi tiết). Trả True nếu đã đặt tệp vào ô chọn ảnh bìa; không thấy ô thì ghi "Lưu ý" và trả False.
    KHÔNG BAO GIỜ làm hỏng việc đăng: ảnh bìa là phần phụ, bài vẫn đăng với ảnh bìa YouTube tự chọn."""
    buoc("Đang đặt ảnh bìa mới (YouTube)...")
    thay = f"!!document.querySelector({json.dumps(YT_O_ANH_BIA)})"
    han = time.time() + YT_ANH_BIA_CHO
    while time.time() < han and not cs.js(thay):
        time.sleep(BUOC_NGHI)
    if not cs.js(thay):
        buoc(LUU_Y_KHONG_DAT_DUOC_ANH_BIA)
        return False
    try:
        cs.dat_tep(YT_O_ANH_BIA, anh, "ô chọn ảnh bìa")
    except DangLoi:
        buoc(LUU_Y_KHONG_DAT_DUOC_ANH_BIA)
        return False
    han = time.time() + YT_ANH_BIA_CHO_NHAN
    while time.time() < han:                                   # chờ YouTube hiện ảnh trong ô: đó là dấu hiệu đã nhận (không chỉ chờ cho qua)
        if cs.js(YT_JS_ANH_BIA_DA_NHAN):
            buoc(BUOC_DA_DAT_ANH_BIA.format(ten="YouTube"))
            return True
        time.sleep(BUOC_NGHI)
    buoc(LUU_Y_CHUA_THAY_ANH_BIA)
    return False


# Danh sách phát (series nhiều phần, xem kho_video/services/chuoi_phan.py) ở trang Chi tiết của hộp thoại tải lên. **Đã dò thật 11/11/2026** trên YouTube Studio (kênh AI Short Film,
# chạy thử, giao diện tiếng Việt, kênh chưa có danh sách phát nào): mục `ytcp-video-metadata-playlists` (nút `ytcp-text-dropdown-trigger` chữ "Chọn") mở hộp
# `ytcp-playlist-dialog` có nút "Tạo danh sách phát" (`.new-playlist-button`) và "Xong" (`.done-button`). Bấm "Tạo danh sách phát" mở MENU (`ytcp-text-menu#action-menu` >
# `tp-yt-paper-item`: "Danh sách phát mới", "Podcast mới"); chọn "Danh sách phát mới" mở MỘT HỘP THOẠI RIÊNG `ytcp-playlist-creation-dialog` (nằm NGOÀI hộp danh sách phát) có ô tên
# `#title-textarea #textbox` (gõ được bằng `cs.nhap`), mô tả, "Chế độ hiển thị" mặc định "Công khai" và nút `ytcp-button#create-button` chữ "Tạo" (`aria-disabled="true"` cho tới khi gõ
# tên). Hộp tạo KHÔNG có nút Huỷ. **Chưa thử thật (cần tạo một danh sách phát thật):** bấm "Tạo" thì hộp tạo đóng và danh sách phát mới có tự được tick trong hộp không, và cấu trúc
# DÒNG của danh sách phát có sẵn (`ytcp-checkbox-lit`... vẫn là bản đoán), nên tính năng vẫn TẮT mặc định (`DANH_SACH_PHAT_YOUTUBE=1` để bật; chạy thử luôn kiểm bước này).
# **Chạy thật 27/11/2026 (người dùng cho phép tạo danh sách phát thật của series trên kênh Thơ Phạm Review):** bấm Tạo thì YouTube TẠO thật và hộp tạo đóng; dòng
# danh sách phát là `#playlists-list` > `tp-yt-iron-list` > `div[role=listitem]` > `ytcp-ve` > `label#checkbox-item-N` gồm `ytcp-checkbox-lit` (ô tick
# `div[role=checkbox][aria-checked]`) và `span.checkbox-label` (TÊN nằm ở đây, KHÔNG nằm trong `ytcp-checkbox-lit`: bản đoán cũ đọc chữ trong đó nên không bao giờ khớp).
# Hộp hiện TRƯỚC, danh sách tải SAU vài giây: bản cũ đọc ngay nên tưởng chưa có và TẠO TRÙNG (đã gặp: 2 danh sách cùng tên). Nay chờ danh sách tải (`YT_DS_TAI_CHO`),
# kênh nhiều danh sách thì lọc bằng ô tìm của hộp (`tp-yt-iron-list` chỉ vẽ các dòng đang thấy), và không tạo lại khi bảng `chuoi_phan_ds_phat` đã ghi series này có
# danh sách phát trên nơi đăng này (`da_tao`). Bật mặc định từ 27/11/2026 (người dùng: "nếu video thuộc danh sách phát trong hệ thống thì cần áp dụng vào youtube").
# **Dò thật 29/11/2026 (người dùng: "danh sách phát chưa được"; dò KHÔNG lưu ở trang Chỉnh sửa một Shorts đã đăng, kênh Thơ Phạm Review):** bấm "Xong" thì
# hộp bên trong (`tp-yt-paper-dialog`) ẩn (`display:none`, `aria-hidden`) nhưng thẻ vỏ `ytcp-playlist-dialog` VẪN có `getClientRects`, nên `hop()` cũ (xét vỏ)
# coi hộp là đang mở mãi sau lần mở đầu: sau khi Tạo, hộp chọn đóng mà không bao giờ được mở lại để tick, và mỗi lần đóng chờ thừa 5 giây. Nay `hop()` xét hộp
# BÊN TRONG. Đường tạo (nút "Danh sách phát mới" -> menu "Danh sách phát mới / Podcast mới" -> hộp tạo có `#title-textarea #textbox`) vẫn đúng bộ chọn cũ.
YT_DS_PHAT_BAT = os.environ.get("DANH_SACH_PHAT_YOUTUBE", "1") == "1"
# Video là YouTube Shorts thì KHÔNG gắn danh sách phát, video dài vẫn gắn như cũ (03/12/2026, người dùng: "nếu video là youtube short thì không cần gắn danh
# sách phát, còn video dài vẫn gắn danh sách phát bình thường"). Bản Shorts cắt từ thành phẩm dài vẫn thuộc series của video gốc (`chuoi_cua_muc` theo
# `product.source_id`) nên trước đây cũng bị gắn vào danh sách phát của series. `DANH_SACH_PHAT_YOUTUBE_SHORTS=1` để gắn cả Shorts như trước.
YT_DS_PHAT_SHORTS = os.environ.get("DANH_SACH_PHAT_YOUTUBE_SHORTS", "0") == "1"
YT_SHORTS_GIAY = 180           # YouTube coi video DỌC hoặc VUÔNG dài tới 3 phút là Shorts (cùng mốc `chu_y.SHORTS_GIAY`)
YT_DS_PHAT_CHO = 10            # giây chờ hộp danh sách phát / ô tên hiện ra
YT_DS_TAO_CHO = 25             # giây chờ hộp TẠO danh sách phát hiện ra sau khi chọn "Danh sách phát mới" (lần đăng thật 28/11/2026 hết 10 giây mà chưa thấy ô tên, máy đang bận)
YT_DS_TAI_CHO = 10             # giây chờ các dòng danh sách phát tải xong sau khi hộp hiện (kênh chưa có danh sách nào thì hết giờ này mới coi là trống)
YT_DS_SAU_TAO_CHO = 30         # giây chờ danh sách phát vừa tạo hiện trong hộp
YT_DS_DONG_LOC = 10            # từ chừng này dòng trở lên mà chưa thấy tên thì lọc bằng ô tìm của hộp
YT_DS_O_TIM = "ytcp-playlist-dialog ytcp-search-bar input"
LUU_Y_KHONG_THEM_DS_PHAT = ("Lưu ý: không thêm được video vào danh sách phát \"{ten}\" của YouTube ({ly_do}) nên bài đăng KHÔNG nằm trong danh sách phát; "
                            "hãy thêm bằng tay ở YouTube Studio.")
YT_DS_O_TEN = "ytcp-playlist-creation-dialog #title-textarea #textbox"            # đã dò thật: gõ được, nút Tạo bật sau khi gõ
_YT_DS_JS = ("const vis=e=>!!(e&&(e.offsetParent||e.getClientRects().length));"
             "const norm=s=>(s||'').normalize('NFC').replace(/[\\u200b\\n\\r]/g,' ').replace(/\\s+/g,' ').trim().toLowerCase();"
             # hộp đang MỞ = hộp bên trong hiện (vỏ `ytcp-playlist-dialog` vẫn "hiện" sau khi đóng, đã dò thật 29/11/2026)
             "const hop=()=>[...document.querySelectorAll('ytcp-playlist-dialog')].find(h=>vis(h.querySelector('tp-yt-paper-dialog')||h));"
             "const theo_chu=(goc,sel,W)=>goc&&[...goc.querySelectorAll(sel)].filter(vis).find(b=>W.includes(norm(b.innerText)||norm(b.getAttribute('aria-label'))));"
             "const bam=e=>{e.scrollIntoView({block:'center'});e.click();return true;};"
             # dòng danh sách phát (đã dò thật 27/11/2026): label#checkbox-item-N trong #playlists-list; tên ở .checkbox-label; ô tick div[role=checkbox]
             "const dongs=h=>{let r=[...h.querySelectorAll('#playlists-list label[id^=\"checkbox-item\"]')].filter(vis);"
             "if(!r.length)r=[...h.querySelectorAll('[role=listitem]')].filter(vis);return r;};"
             "const tenDong=d=>norm((d.querySelector('.checkbox-label .label-text')||d.querySelector('.checkbox-label')||d).innerText);"
             "const oTick=d=>d.querySelector('[role=checkbox]')||d.querySelector('ytcp-checkbox-lit')||d;")


def _yt_ds_js(than: str) -> str:
    return "(()=>{" + _YT_DS_JS + than + "})()"


def _yt_ds_js_dong(ten: str, hanh_dong: str) -> str:
    """Tìm dòng danh sách phát tên `ten` trong hộp. 'doc' trả khong_hop | khong_co | chua_chon | da_chon; 'chon' thì bấm ô tick nếu chưa chọn rồi trả như 'doc'.
    Nhiều dòng trùng tên (đã có danh sách trùng do bản cũ tạo) thì lấy dòng đầu."""
    return _yt_ds_js(
        f"const h=hop();if(!h)return 'khong_hop';const want=norm({json.dumps(ten)});"
        "const d=dongs(h).find(x=>tenDong(x)===want);if(!d)return 'khong_co';const o=oTick(d);"
        "const tick=()=>o.getAttribute('aria-checked')==='true'||d.getAttribute('aria-checked')==='true';"
        + ("if(!tick())bam(o);" if hanh_dong == "chon" else "") + "return tick()?'da_chon':'chua_chon';")


YT_DS_JS_SO_DONG = _yt_ds_js("const h=hop();return h?dongs(h).length:-1;")      # số dòng danh sách phát đang vẽ trong hộp (-1: hộp chưa hiện)


YT_DS_JS_MO = _yt_ds_js("const t=document.querySelector('ytcp-video-metadata-playlists ytcp-dropdown-trigger, ytcp-video-metadata-playlists ytcp-text-dropdown-trigger, "
                        "ytcp-video-metadata-playlists #trigger');if(!t)return 'khong_thay_muc';bam(t);return 'ok';")
YT_DS_JS_HIEN = _yt_ds_js("return !!hop();")
YT_DS_JS_NUT_MOI = _yt_ds_js("const h=hop();const b=h&&(h.querySelector('.new-playlist-button')||theo_chu(h,'ytcp-button,button,[role=button]',"
                             "['tạo danh sách phát','danh sách phát mới','new playlist','create playlist']));return (b&&vis(b))?bam(b):false;")
YT_DS_JS_MUC_MOI = _yt_ds_js("const m=theo_chu(document,'tp-yt-paper-item,ytcp-text-menu-item,[role=menuitem],ytcp-menu-service-item-renderer',"
                             "['danh sách phát mới','new playlist']);return m?bam(m):false;")
# Hộp thoại TẠO danh sách phát (nằm ngoài ytcp-playlist-dialog). Phần tử gốc `ytcp-playlist-creation-dialog` ở lại trang sau lần mở đầu (đã dò thật), nên "đang mở" phải xét theo ô tên bên
# trong có HIỂN THỊ thật không (hộp đóng thì ô tên không còn khung hiển thị), không xét phần tử gốc.
_YT_DS_HOP_TAO = (f"(()=>{{const o=[...document.querySelectorAll({json.dumps(YT_DS_O_TEN)})].find(vis);return o&&o.closest('ytcp-playlist-creation-dialog');}})()")
YT_DS_JS_CO_O_TEN = _yt_ds_js(f"return !!({_YT_DS_HOP_TAO});")
YT_DS_JS_HOP_TAO_MO = _yt_ds_js(f"return !!({_YT_DS_HOP_TAO});")
YT_DS_JS_TAO_SAN_SANG = _yt_ds_js(f"const g={_YT_DS_HOP_TAO};const b=g&&g.querySelector('#create-button');return !!(b&&vis(b)&&b.getAttribute('aria-disabled')!=='true');")
YT_DS_JS_TAO = _yt_ds_js(f"const g={_YT_DS_HOP_TAO};const b=g&&g.querySelector('#create-button');"
                         "return (b&&vis(b)&&b.getAttribute('aria-disabled')!=='true')?bam(b):false;")
YT_DS_JS_XONG = _yt_ds_js("const h=hop();const b=h&&(h.querySelector('.done-button')||theo_chu(h,'ytcp-button,button',['xong','done']));return b?bam(b):false;")


YT_JS_DS_CHAN_DOAN = (
    "(()=>{const vis=e=>!!(e&&(e.offsetParent||e.getClientRects().length));const tg=e=>e.tagName.toLowerCase();"
    "const mo=e=>({t:tg(e),id:e.id||'',c:(typeof e.className==='string'?e.className:'').split(/\\s+/).filter(Boolean).slice(0,3).join('.'),"
    "x:(e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,40)});"
    "const muc=document.querySelector('ytcp-video-metadata-playlists');const h=[...document.querySelectorAll('ytcp-playlist-dialog')].find(x=>vis(x.querySelector('tp-yt-paper-dialog')||x));"
    "const r={muc:muc?{...mo(muc),con:[...muc.querySelectorAll('*')].filter(vis).filter(e=>e.id||/trigger|dropdown|button/.test(tg(e))).slice(0,8).map(mo)}:null,"
    "hop:h?{nut:[...h.querySelectorAll('ytcp-button,button,[role=button],tp-yt-paper-item')].filter(vis).slice(0,12).map(mo),"
    "dong:[...h.querySelectorAll('ytcp-checkbox-lit,[role=checkbox]')].filter(vis).slice(0,6).map(e=>({...mo(e),ck:e.getAttribute('aria-checked')})),"
    "o:[...h.querySelectorAll('input,textarea,#textbox')].filter(vis).slice(0,4).map(mo)}:"
    "{khac:[...document.querySelectorAll('[role=dialog],tp-yt-paper-dialog,ytcp-dialog')].filter(vis).slice(0,4).map(mo)}};"
    "const g=[...document.querySelectorAll('ytcp-playlist-creation-dialog')].find(vis);"
    "r.tao=g?{o:[...g.querySelectorAll('#title-textarea #textbox')].filter(vis).map(e=>({...mo(e),ck:(e.getAttribute('aria-label')||'')})),"
    "nut:[...g.querySelectorAll('ytcp-button')].filter(vis).map(e=>({...mo(e),dis:e.getAttribute('aria-disabled')}))}:null;return JSON.stringify(r);})()")


def _yt_ds_chan_doan(cs: _CuaSo) -> str:
    """Cấu trúc giao diện danh sách phát đang thấy (thẻ, id, lớp, chữ ngắn), gọn để đưa vào kết quả chạy thử và sửa bộ chọn theo giao diện thật. Không bao giờ ném lỗi."""
    try:
        return str(cs.js(YT_JS_DS_CHAN_DOAN))[:1200]
    except Exception as e:                                # noqa: BLE001
        return f"(không đọc được: {type(e).__name__})"


YT_DS_JS_DONG_TAO_NUT = _yt_ds_js(f"const g={_YT_DS_HOP_TAO};if(!g)return false;const b=[...g.querySelectorAll('ytcp-icon-button,button,[role=button]')].filter(vis)"
                                  ".find(x=>/(đóng|close|hủy|huỷ|cancel)/.test(norm(x.getAttribute('aria-label')||x.innerText)));return b?bam(b):false;")
YT_DS_JS_DONG_TAO_HAM = _yt_ds_js(f"const g={_YT_DS_HOP_TAO};const d=g&&g.querySelector('ytcp-dialog');if(!d||typeof d.close!=='function')return false;d.close();return true;")


def _yt_ds_dong_hop_tao(cs: _CuaSo) -> None:
    """Đóng hộp thoại TẠO danh sách phát mà không tạo gì. Hộp này KHÔNG có nút Huỷ (đã dò thật, và phím Escape của DevTools không đóng được), nên thử lần lượt: Escape, một
    nút đóng/huỷ nếu có, rồi hàm `close()` của hộp thoại; dừng khi đã đóng. Lỗi hoặc không đóng được thì bỏ qua (chỉ là dọn dẹp)."""
    try:
        phim = getattr(cs, "phim", None)
        cach = [(lambda: phim("Escape")) if callable(phim) else None, lambda: cs.js(YT_DS_JS_DONG_TAO_NUT), lambda: cs.js(YT_DS_JS_DONG_TAO_HAM)]
        for lam in cach:
            if not cs.js(YT_DS_JS_HOP_TAO_MO):
                return
            if lam is None:
                continue
            lam()
            han = time.time() + 2
            while time.time() < han and cs.js(YT_DS_JS_HOP_TAO_MO):
                time.sleep(BUOC_NGHI)
    except Exception:
        pass


def _yt_ds_dong_hop(cs: _CuaSo) -> None:
    """Đóng hộp danh sách phát (bấm Xong) để các bước sau không bị lớp phủ chặn. Lỗi thì bỏ qua: việc đóng chỉ là dọn dẹp."""
    try:
        _yt_ds_dong_hop_tao(cs)                           # hộp tạo còn mở (lỗi giữa chừng, hoặc chạy thử) thì đóng trước
        if cs.js(YT_DS_JS_HIEN):
            cs.js(YT_DS_JS_XONG)
            han = time.time() + 5
            while time.time() < han and cs.js(YT_DS_JS_HIEN):
                time.sleep(BUOC_NGHI)
    except Exception:
        pass


def _yt_ds_tim(cs: _CuaSo, ten: str) -> str:
    """Trạng thái dòng danh sách phát `ten` (như `_yt_ds_js_dong` 'doc'). Không thấy mà hộp đang vẽ nhiều dòng thì gõ tên vào ô tìm của hộp để lọc
    (`tp-yt-iron-list` chỉ vẽ các dòng đang thấy, kênh nhiều danh sách có thể chưa vẽ dòng cần tìm) rồi đọc lại."""
    tt = cs.js(_yt_ds_js_dong(ten, "doc"))
    if tt != "khong_co" or (cs.js(YT_DS_JS_SO_DONG) or 0) < YT_DS_DONG_LOC:
        return tt
    try:
        cs.nhap(YT_DS_O_TIM, ten, "ô tìm danh sách phát")
    except DangLoi:
        return tt
    han = time.time() + YT_DS_PHAT_CHO
    while True:
        tt = cs.js(_yt_ds_js_dong(ten, "doc"))
        if tt != "khong_co" or time.time() >= han:
            return tt
        time.sleep(BUOC_NGHI)


def _yt_ds_phat(cs: _CuaSo, ten: str, chay_thu: bool, ghi=None, da_tao: bool = False) -> str:
    """Chọn danh sách phát tên `ten` ở trang Chi tiết, tạo mới nếu chưa có. Trả 'co' (đã có sẵn, đã chọn), 'moi' (đã tạo và chọn) hoặc 'se_tao' (chạy
    thử: chưa có, KHÔNG tạo). Lỗi thì DangLoi (người gọi biến thành Lưu ý); luôn đóng hộp ở cuối. `ghi(nhãn)`: chỉ truyền khi chạy thử, để lưu
    cấu trúc giao diện thấy được ở từng bước (`_yt_ds_chan_doan`). `da_tao`: series này đã từng có danh sách phát trên nơi đăng này (bảng
    `chuoi_phan_ds_phat`): không thấy thì KHÔNG tạo nữa (tránh trùng), báo lỗi để thành Lưu ý."""
    ghi = ghi or (lambda nhan: None)
    try:
        if cs.js(YT_DS_JS_MO) != "ok":
            ghi("khong_thay_muc")
            raise DangLoi("không thấy mục Danh sách phát ở trang Chi tiết")
        try:
            cs.cho(YT_DS_JS_HIEN, YT_DS_PHAT_CHO, "hộp chọn danh sách phát")
        except DangLoi:
            ghi("hop_khong_hien")
            raise
        ghi("sau_khi_mo")
        han = time.time() + YT_DS_TAI_CHO                 # hộp hiện trước, danh sách tải sau: đọc ngay thì tưởng chưa có và tạo trùng (đã gặp 27/11/2026)
        while (cs.js(YT_DS_JS_SO_DONG) or 0) <= 0 and time.time() < han:
            time.sleep(BUOC_NGHI)
        ghi("da_tai_danh_sach")
        da_loc = (cs.js(YT_DS_JS_SO_DONG) or 0) >= YT_DS_DONG_LOC          # danh sách dài: không thấy tên thì `_yt_ds_tim` GÕ vào ô tìm của hộp
        tt = _yt_ds_tim(cs, ten)
        if tt in ("da_chon", "chua_chon"):
            if tt == "chua_chon":
                cs.js(_yt_ds_js_dong(ten, "chon"))
                cs.cho(f"({_yt_ds_js_dong(ten, 'doc')})==='da_chon'", YT_DS_PHAT_CHO, "YouTube ghi nhận đã chọn danh sách phát")
            return "co"
        if da_tao:
            ghi("khong_thay_ds_da_tao")
            raise DangLoi("không thấy danh sách phát đã tạo từ lần trước trong hộp chọn (không tạo thêm để khỏi trùng)")
        if da_loc:
            # Đã dò thật 29/11/2026: đã gõ vào ô tìm thì trong lần mở hộp đó nút "Danh sách phát mới" KHÔNG mở menu nữa (xoá chữ tìm hay bấm chuột thật cũng
            # không được), nên kênh nhiều danh sách phát luôn hỏng ở bước tạo: lỗi thật 28/11/2026 "không thấy ô nhập tên danh sách phát mới". Đóng hộp rồi mở
            # lại (ô tìm trống) thì được.
            _yt_ds_dong_hop(cs)
            if cs.js(YT_DS_JS_MO) != "ok":
                raise DangLoi("không mở lại được hộp chọn danh sách phát để tạo danh sách mới")
            cs.cho(YT_DS_JS_HIEN, YT_DS_PHAT_CHO, "hộp chọn danh sách phát (mở lại để tạo danh sách mới)")
            ghi("mo_lai_de_tao")
        if not cs.js(YT_DS_JS_NUT_MOI):
            ghi("khong_thay_nut_moi")
            raise DangLoi("không thấy nút Danh sách phát mới")
        han, bam_nut, da_chon_muc = time.time() + YT_DS_TAO_CHO, time.time(), False
        while not cs.js(YT_DS_JS_CO_O_TEN):                           # bấm "Tạo danh sách phát" mở MENU: chọn mục "Danh sách phát mới" (luôn thử ít nhất một lần) để mở hộp thoại tạo
            if cs.js(YT_DS_JS_MUC_MOI):
                da_chon_muc = True
            elif not da_chon_muc and time.time() - bam_nut >= 3:
                cs.js(YT_DS_JS_NUT_MOI)                                # menu chưa từng mở (bấm lúc hộp còn đang dựng): bấm lại nút; đã chọn mục rồi thì KHÔNG (tránh mở hộp tạo thứ hai)
                bam_nut = time.time()
            if cs.js(YT_DS_JS_CO_O_TEN) or time.time() >= han:
                break
            time.sleep(BUOC_NGHI)
        if not cs.js(YT_DS_JS_CO_O_TEN):
            ghi("khong_thay_o_ten")
            raise DangLoi("không thấy ô nhập tên danh sách phát mới")
        ghi("form_tao_moi")
        cs.nhap(YT_DS_O_TEN, ten, "ô tên danh sách phát mới")
        try:
            cs.cho(YT_DS_JS_TAO_SAN_SANG, YT_DS_PHAT_CHO, "nút Tạo danh sách phát bật (sau khi gõ tên)")   # nút Tạo tắt cho tới khi ô tên có chữ
        except DangLoi:
            ghi("nut_tao_khong_bat")
            raise
        if chay_thu:
            ghi("nut_tao_san_sang")
            return "se_tao"                                # hộp tạo được đóng ở `finally` (Escape), KHÔNG bấm Tạo
        if not cs.js(YT_DS_JS_TAO):
            raise DangLoi("không thấy nút Tạo danh sách phát")
        cs.cho(f"!({YT_DS_JS_HOP_TAO_MO})", YT_DS_PHAT_CHO, "hộp tạo danh sách phát đóng sau khi bấm Tạo")
        ghi("sau_khi_tao")
        han = time.time() + YT_DS_SAU_TAO_CHO             # danh sách vừa tạo hiện trong hộp sau vài giây; hộp chọn đóng theo thì mở lại
        while True:
            if not cs.js(YT_DS_JS_HIEN):
                cs.js(YT_DS_JS_MO)
            tt = cs.js(_yt_ds_js_dong(ten, "doc"))
            if tt in ("chua_chon", "da_chon") or time.time() >= han:
                break
            time.sleep(BUOC_NGHI)
        if tt not in ("chua_chon", "da_chon"):
            tt = _yt_ds_tim(cs, ten)
        if tt not in ("chua_chon", "da_chon"):
            ghi("khong_thay_ds_moi")
            raise DangLoi("đã tạo danh sách phát nhưng không thấy nó trong hộp chọn để tick")
        if cs.js(_yt_ds_js_dong(ten, "doc")) == "chua_chon":
            cs.js(_yt_ds_js_dong(ten, "chon"))
        cs.cho(f"({_yt_ds_js_dong(ten, 'doc')})==='da_chon'", YT_DS_PHAT_CHO, "YouTube ghi nhận đã chọn danh sách phát mới")
        return "moi"
    except DangLoi as e:
        e.chan_doan = _yt_ds_chan_doan(cs)                # giao diện lúc hỏng, chụp TRƯỚC khi đóng hộp (cả lần đăng thật: lỗi 28/11/2026 không còn gì để đối chiếu)
        raise
    finally:
        _yt_ds_dong_hop(cs)


def la_youtube_shorts(muc: dict | None) -> bool:
    """Thành phẩm `muc` lên YouTube sẽ là Shorts: bản Shorts cắt từ thành phẩm dài (`lib.la_shorts`), hoặc video DỌC/VUÔNG dài không quá `YT_SHORTS_GIAY`
    (YouTube tự xếp vào Shorts). Thiếu kích thước hay thời lượng thì coi là video thường (vẫn gắn danh sách phát như cũ)."""
    if lib.la_shorts(muc):
        return True
    m = muc or {}
    try:
        rong, cao, giay = float(m.get("width") or 0), float(m.get("height") or 0), float(m.get("duration") or 0)
    except (TypeError, ValueError):
        return False
    return rong > 0 and cao >= rong and 0 < giay <= YT_SHORTS_GIAY


def _chon_danh_sach_phat_youtube(cs: _CuaSo, ds: dict, buoc, chay_thu: bool = False) -> None:
    """Đưa video đang tải lên vào danh sách phát `ds["ten"]` (tạo nếu chưa có). Ghi kết quả vào `ds["ket_qua"]` ('co' | 'moi' | 'se_tao') để người gọi nhớ vào
    cơ sở dữ liệu. KHÔNG BAO GIỜ làm hỏng việc đăng: lỗi chỉ thành "Lưu ý" và bài vẫn đăng (không nằm trong danh sách phát)."""
    ten = ds["ten"]
    buoc(f"Đang thêm video vào danh sách phát \"{ten}\" (YouTube)...")
    if chay_thu:
        ds["chan_doan"] = []                              # chạy thử thì ghi lại giao diện thấy được ở từng bước, để dò bộ chọn thật
    ghi = (lambda nhan: ds["chan_doan"].append(f"[{nhan}] {_yt_ds_chan_doan(cs)}")) if chay_thu else None
    try:
        ds["ket_qua"] = _yt_ds_phat(cs, ten, chay_thu, ghi, da_tao=bool(ds.get("da_tao")))
    except DangLoi as e:
        ds["loi"] = str(e)[:160]                          # người gọi lưu vào dấu đăng (`dang.youtube.ds_phat`) cùng chẩn đoán: Lưu ý chỉ nằm trong bộ nhớ
        ds["chan_doan_loi"] = str(getattr(e, "chan_doan", "") or "")[:600]
        buoc(LUU_Y_KHONG_THEM_DS_PHAT.format(ten=ten, ly_do=str(e)[:120]))
        return
    if ds["ket_qua"] == "se_tao":
        buoc(f"Chạy thử: danh sách phát \"{ten}\" chưa có trên kênh, khi đăng thật sẽ được tạo (lần này CHƯA tạo).")


# Hộp thoại đang hiện trên trang YouTube (lỗi, xác minh, "Rời khỏi trang?", chào mừng...), để lỗi của bộ đăng tự nói YouTube đang chặn bằng gì. Chỉ
# lấy các hộp thoại chung; hộp thoại tải lên `ytcp-uploads-dialog` là trang làm việc nên chỉ lấy khúc đầu chữ của nó (thông báo lỗi tải lên nằm ở đó).
YT_JS_CHAN_DOAN = ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);const t=e=>(e.innerText||'').replace(/\\s+/g,' ').trim().slice(0,160);"
                   "const d=[];for(const e of document.querySelectorAll('[role=dialog],[role=alertdialog],tp-yt-paper-dialog,ytcp-dialog'))"
                   "if(vis(e)&&!e.closest('ytcp-uploads-dialog')&&t(e)&&!d.includes(t(e)))d.push(t(e));"
                   "const u=document.querySelector('ytcp-uploads-dialog');"
                   "return JSON.stringify({h:location.hostname,p:location.pathname.slice(0,80),d:d.slice(0,3),u:u&&vis(u)?t(u):''});})()")


def _yt_chan_doan(cs) -> str:
    """Đoạn " [Trang lúc lỗi: ...; hộp thoại đang hiện: ...]" nối vào lỗi của bộ đăng YouTube; rỗng khi không đọc được (trình duyệt đã đóng...)."""
    try:
        v = cs.js(YT_JS_CHAN_DOAN, 8)
        d = json.loads(v) if isinstance(v, str) and v else None
    except Exception:
        return ""
    if not isinstance(d, dict):
        return ""
    phan = [f"trang = {d.get('h') or '?'}{d.get('p') or ''}"]
    if d.get("d"):
        phan.append("hộp thoại đang hiện = " + " | ".join(f"«{x}»" for x in d["d"]))
    if d.get("u"):
        phan.append(f"hộp thoại tải lên = «{d['u']}»")
    return " [Trang lúc lỗi: " + "; ".join(phan) + "]"


YT_JS_O_TEP = "!!document.querySelector('input[type=file][name=Filedata]')"          # ô chọn tệp của hộp thoại tải lên
YT_JS_CHI_TIET = "!!document.querySelector('#title-textarea #textbox')"             # trang nhập chi tiết video (sau khi YouTube nhận tệp)
# Điền tiêu đề / mô tả rồi ĐỌC LẠI (28/11/2026, lỗi thật trên kênh Thơ Phạm Review: hộp thoại tải lên mới, có nút "Dùng lại thông tin", tự đặt con trỏ vào
# ô Tiêu đề hơi TRỄ sau khi hiện; bộ đăng gõ tiêu đề xong, chuyển sang ô Mô tả đúng lúc YouTube kéo con trỏ về đầu ô Tiêu đề, nên MÔ TẢ bị chèn vào trước
# tiêu đề (523/100 ký tự, "Tiêu đề quá dài"), ô Mô tả trống, nút Tiếp khoá và việc đăng chỉ báo lỗi ở bước "chế độ hiển thị"). DOM hai ô không đổi.
YT_JS_DOC_CHI_TIET = ("JSON.stringify({t:(document.querySelector('#title-textarea #textbox')||{}).innerText??null,"
                      "d:(document.querySelector('#description-textarea #textbox')||{}).innerText??null})")
YT_DIEN_CHO = 1.5               # giây chờ hộp thoại ổn định trước khi điền, và sau khi điền rồi mới đọc lại hai ô
YT_DIEN_LAI_TOI_DA = 3          # số lần điền tiêu đề + mô tả khi đọc lại thấy sai ô; hết lượt thì DangLoi (chưa bấm Đăng nên an toàn để thử lại)
YT_KHOA_SO = 30                 # số chữ đầu (đã gộp khoảng trắng) dùng để nhận ra tiêu đề / mô tả trong ô
YT_LAM_MOI_TOI_DA = 2           # số lần làm mới trang và chọn lại tệp khi YouTube hiện hộp thoại "Bạn đã hoàn tất... hãy thử làm mới trang"
# Hộp thoại thông báo của YouTube Studio mà người dùng gặp (ảnh chụp 02/11/2026): "Bạn đã hoàn tất — Bạn đã có quyền sử dụng tính năng này rồi. Hãy thử làm mới
# trang." nút "Đã hiểu", nằm đè lên bước "Chọn tệp". Nó hiện sau khi chọn tệp (video dài, YouTube kiểm tra quyền "tính năng nâng cao" bằng trạng thái cũ của trang)
# và chặn trang nhập chi tiết, nên bộ đăng đứng chờ rồi báo "Hết thời gian chờ trang nhập chi tiết video". Nhận ra bằng CHỮ của hộp thoại (không dựa vào
# cấu trúc DOM vì chưa đo được), kể cả khi nằm trong shadow root; trả JSON {chu, nut: {x, y} | null} hoặc chuỗi rỗng. `nut` chỉ lấy nút có nhãn vô hại
# ("Đã hiểu", "Got it", "OK", "Đóng", "Close"), không bao giờ bấm nút điều khoản/chấp nhận.
_JS_HOP_THOAI = (
    "(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);const norm=s=>(s||'').replace(/\\s+/g,' ').trim();"
    "const KHOP=/__KHOP__/i;"
    "const NUT=['đã hiểu','tôi hiểu','got it','i understand','ok','đóng','close'];const tat=[];const walk=r=>{for(const e of r.querySelectorAll('*')){tat.push(e);if(e.shadowRoot)walk(e.shadowRoot);}};walk(document);"
    "const LA_NUT=e=>/^(ytcp-button|button|tp-yt-paper-button)$/i.test(e.tagName);"
    "for(const d of tat){if(!(/^(tp-yt-paper-dialog|ytcp-dialog|ytcp-confirmation-dialog|ytcp-popup|yt-confirm-dialog-renderer)$/i.test(d.tagName)||/dialog/.test((d.getAttribute&&d.getAttribute('role'))||'')))continue;"
    "if(!vis(d))continue;const t=norm(d.innerText||d.textContent);if(!KHOP.test(t)||t.length>700)continue;let nut=null;"
    "for(const b of tat){if(!LA_NUT(b)||!vis(b)||!(d.contains(b)||(b.getRootNode().host&&d.contains(b.getRootNode().host))))continue;"
    "if(NUT.includes(norm(b.innerText||b.textContent).toLowerCase())){b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();nut={x:r.left+r.width/2,y:r.top+r.height/2};break;}}"
    "return JSON.stringify({chu:t.slice(0,160),nut});}return '';})()")
YT_JS_HOP_THOAI_LAM_MOI = _JS_HOP_THOAI.replace("__KHOP__", "đã có quyền sử dụng tính năng này|hãy thử làm mới trang|already have access to this feature|try refreshing")
# Thông báo thứ hai (ảnh chụp 02/11/2026) hiện trên trang "Tất cả các kênh" lúc chuyển sang kênh mà tài khoản chỉ được CHIA SẺ QUYỀN (người quản lý): "Hoạt động cá nhân
# của bạn, chẳng hạn như tìm kiếm và xem video, sẽ được ghi nhận vào tài khoản cá nhân của bạn (email)." nút "Tôi hiểu". Nó đè lên danh sách kênh nên cú bấm chọn kênh rơi
# vào hộp thoại và việc chuyển kênh đơ. Chỉ cần bấm "Tôi hiểu" là tiếp tục, không cần làm mới trang.
YT_JS_THONG_BAO_CA_NHAN = _JS_HOP_THOAI.replace("__KHOP__", "hoạt động cá nhân của bạn|your personal activity|personal activity, such as")
YT_CHO_THONG_BAO = 2.0          # giây chờ thông báo trên đây hiện ra sau khi mở danh sách kênh (hiện trễ một chút; không hiện thì chỉ mất ngần này giây)


def _yt_doc_hop_thoai(cs, js: str) -> dict | None:
    """Chạy một chuỗi JS nhận hộp thoại (xem _JS_HOP_THOAI) -> {chu, nut}; None nếu không có hoặc không đọc được."""
    v = _thu(cs, js)
    try:
        d = json.loads(v) if isinstance(v, str) and v else None
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _yt_hop_thoai_lam_moi(cs) -> dict | None:
    """Hộp thoại "hãy thử làm mới trang" đang hiện (xem YT_JS_HOP_THOAI_LAM_MOI) -> {chu, nut}; None nếu không có hoặc không đọc được."""
    return _yt_doc_hop_thoai(cs, YT_JS_HOP_THOAI_LAM_MOI)


def _yt_tat_thong_bao(cs, cho: float = 0.0) -> bool:
    """Bấm "Tôi hiểu" nếu YouTube đang hiện thông báo "hoạt động cá nhân của bạn sẽ được ghi nhận vào tài khoản cá nhân" (kênh được chia sẻ quyền). Chờ tối đa
    `cho` giây cho nó hiện. True khi đã bấm. Chỉ bấm nút có nhãn vô hại (Tôi hiểu, Đã hiểu, OK...), không có nút như vậy thì không bấm gì."""
    han = time.time() + cho
    while True:
        d = _yt_doc_hop_thoai(cs, YT_JS_THONG_BAO_CA_NHAN)
        if d:
            nut = d.get("nut")
            if isinstance(nut, dict) and "x" in nut and "y" in nut:
                try:
                    cs.chuot(nut["x"], nut["y"])
                    time.sleep(0.5)
                    return True
                except Exception:
                    return False
            return False
        if time.time() >= han:
            return False
        time.sleep(BUOC_NGHI)


def _yt_chon_tep_cho_chi_tiet(cs, dich: dict, url_tai_len: str, tep: Path, buoc) -> None:
    """Chọn tệp video rồi chờ trang nhập chi tiết. YouTube hiện hộp thoại "Bạn đã hoàn tất... hãy thử làm mới trang" thì bấm "Đã hiểu" (nếu thấy nút),
    mở lại trang tải lên của ĐÚNG kênh (`_yt_mo_kenh`, nên vẫn có chốt chặn sai kênh) và chọn lại tệp, tối đa `YT_LAM_MOI_TOI_DA` lần. Hết giờ mà không
    có hộp thoại nào thì lỗi như cũ ("Hết thời gian chờ trang nhập chi tiết video")."""
    for lan in range(YT_LAM_MOI_TOI_DA + 1):
        cs.dat_tep("input[type=file][name=Filedata]", tep, "ô chọn tệp của YouTube")
        han, hop = time.time() + TRANG_TOI_DA, None
        while time.time() < han:
            if _thu(cs, YT_JS_CHI_TIET):
                return
            hop = _yt_hop_thoai_lam_moi(cs)
            if hop:
                break
            time.sleep(BUOC_NGHI)
        if not hop:
            raise DangLoi("Hết thời gian chờ trang nhập chi tiết video.")
        if lan >= YT_LAM_MOI_TOI_DA:
            raise DangLoi(f"YouTube cứ hiện hộp thoại «{hop.get('chu') or '?'}» dù đã bấm Đã hiểu và làm mới trang {YT_LAM_MOI_TOI_DA} lần, nên không "
                          "tiếp tục được. Thử mở YouTube Studio bằng tay để xem kênh có cần xác minh (video dài hơn 15 phút) rồi bấm Đăng lại.")
        buoc(f"Lưu ý: YouTube hiện hộp thoại «{(hop.get('chu') or '')[:60]}»: đã bấm Đã hiểu, làm mới trang và chọn lại tệp (lần {lan + 1}).")
        nut = hop.get("nut")
        if isinstance(nut, dict) and "x" in nut and "y" in nut:
            try:
                cs.chuot(nut["x"], nut["y"])
                time.sleep(0.5)
            except Exception:
                pass                                          # không bấm được thì làm mới trang cũng đủ để hộp thoại biến mất
        _yt_mo_kenh(cs, dich, url_tai_len, YT_JS_O_TEP, "Không mở lại được hộp thoại tải lên của YouTube Studio sau khi làm mới trang.", buoc)


def _dang_youtube(cs: _CuaSo, dich: dict, tep: Path, tieu_de: str, mo_ta: str, hien_thi: str, buoc, chay_thu: bool = False, nhan_ai: bool = False,
                  anh_bia: Path | None = None, danh_sach_phat: dict | None = None, ngon_ngu: str | None = None, video_lien_quan: str | None = None) -> str:
    """Như `_dang_youtube_chay`; lỗi (DangLoi) được nối thêm trang và hộp thoại đang hiện lúc đó (`_yt_chan_doan`), trừ lỗi đã tự mang chẩn đoán
    (đăng nhầm kênh, chuyển kênh). `DangChayThu` đi qua nguyên vẹn."""
    try:
        return _dang_youtube_chay(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai, anh_bia, danh_sach_phat, ngon_ngu, video_lien_quan)
    except DangLoi as e:
        goc = str(e)
        if "[Chẩn đoán:" in goc or "không đăng nhầm kênh" in goc:
            raise
        raise DangLoi(goc + _yt_chan_doan(cs)) from e


def yt_chi_tiet_sai(o_tieu_de, o_mo_ta, tieu_de: str, mo_ta: str) -> str | None:
    """Lý do hai ô Tiêu đề / Mô tả ĐỌC LẠI không đúng chữ đã điền; None nếu đúng. Ô Tiêu đề không đọc được (YouTube đổi giao diện) thì None: không chặn
    việc đăng vì một chốt kiểm. Không so từng ký tự (YouTube có thể tự bỏ `<` `>`), chỉ bắt các lỗi làm hỏng bài: mô tả lọt vào ô Tiêu đề, tiêu đề quá dài,
    ô Tiêu đề không có tiêu đề, ô Mô tả trống / khác. Hàm thuần."""
    if not isinstance(o_tieu_de, str):
        return None
    bo = lambda s: _gon(re.sub(r"[<>]", "", str(s or "")))       # YouTube không nhận < > trong tiêu đề / mô tả
    t, d, td, mt = bo(o_tieu_de), bo(o_mo_ta), bo(tieu_de), bo(mo_ta)
    rieng = mt[len(td):].strip() if td and mt.startswith(td) else mt        # phần mô tả KHÔNG trùng tiêu đề (mô tả có thể mở đầu bằng tiêu đề)
    if rieng and rieng[:YT_KHOA_SO] in t:
        return f"mô tả bị gõ vào ô Tiêu đề (ô Tiêu đề có {len(t)} ký tự)"
    if len(t) > TIEU_DE_TOI_DA:
        return f"ô Tiêu đề có {len(t)} ký tự, quá {TIEU_DE_TOI_DA}"
    if td and td[:YT_KHOA_SO] not in t:
        return "ô Tiêu đề không có tiêu đề đã điền" if t else "ô Tiêu đề trống"
    if mt and mt[:YT_KHOA_SO] not in d:
        return "ô Mô tả trống" if not d else "ô Mô tả không có mô tả đã điền"
    return None


def _yt_dien_chi_tiet(cs: _CuaSo, tieu_de: str, mo_ta: str, buoc) -> None:
    """Điền tiêu đề và mô tả rồi đọc lại hai ô; sai (YouTube giành con trỏ giữa chừng) thì điền lại, tối đa `YT_DIEN_LAI_TOI_DA` lần, vẫn sai thì DangLoi
    (trước điểm không quay lại: YouTube chỉ giữ bản nháp)."""
    tieu_de = tieu_de[:TIEU_DE_TOI_DA]
    mo_ta = _cat(mo_ta, MO_TA_TOI_DA) if mo_ta else ""
    time.sleep(YT_DIEN_CHO)                              # để YouTube tự đặt con trỏ vào ô Tiêu đề XONG trước khi bộ đăng gõ
    ly_do = None
    for lan in range(YT_DIEN_LAI_TOI_DA):
        if lan:
            buoc(f"YouTube điền sai ô ({ly_do}): điền lại tiêu đề và mô tả (lần {lan + 1}/{YT_DIEN_LAI_TOI_DA})...")
        cs.nhap("#title-textarea #textbox", tieu_de, "tiêu đề")
        if mo_ta:
            cs.nhap("#description-textarea #textbox", mo_ta, "mô tả")
        time.sleep(YT_DIEN_CHO)
        try:
            o = json.loads(cs.js(YT_JS_DOC_CHI_TIET) or "null")
        except Exception:
            o = None
        if not isinstance(o, dict):                      # không đọc được hai ô: không chặn (như các chốt kiểm khác)
            return
        ly_do = yt_chi_tiet_sai(o.get("t"), o.get("d"), tieu_de, mo_ta)
        if not ly_do:
            return
    raise DangLoi(f"YouTube không nhận đúng tiêu đề / mô tả sau {YT_DIEN_LAI_TOI_DA} lần điền: {ly_do}. Chưa bấm Đăng nên chưa có bài; "
                  "YouTube giữ một bản nháp riêng tư (xoá ở YouTube Studio, mục Nội dung).")


def _yt_chac_rieng_tu(cs: _CuaSo, chon: str) -> None:
    """Chờ YouTube ghi nhận đã chọn "Riêng tư" (nút radio `chon`); không thấy thì DangLoi TRƯỚC khi bấm Đăng, không bao giờ đăng thành công khai."""
    da_chon = (f"(()=>{{const e=document.querySelector({json.dumps(chon)});"
               "return !!(e&&(e.checked===true||e.getAttribute('aria-checked')==='true'||e.hasAttribute('checked')));})()")
    han = time.time() + YT_CHO_RIENG_TU
    while not cs.js(da_chon):
        if time.time() >= han:
            raise DangLoi("YouTube chưa ghi nhận chế độ Riêng tư đã chọn nên đã dừng, KHÔNG bấm Đăng (để video không lên công khai ngoài ý muốn).")
        time.sleep(BUOC_NGHI)


YT_CHO_RIENG_TU = 8            # giây


def _dang_youtube_chay(cs: _CuaSo, dich: dict, tep: Path, tieu_de: str, mo_ta: str, hien_thi: str, buoc, chay_thu: bool = False, nhan_ai: bool = False,
                       anh_bia: Path | None = None, danh_sach_phat: dict | None = None, ngon_ngu: str | None = None,
                       video_lien_quan: str | None = None) -> str:
    """Upload và đăng một video lên kênh YouTube qua YouTube Studio; trả link video (rỗng nếu không đọc được link).
    `chay_thu`: làm hết các bước tới khi nút Đăng sẵn sàng rồi dừng (DangChayThu), KHÔNG bấm Đăng. YouTube vẫn giữ một bản nháp
    của video vừa tải lên ở kênh (xoá ở YouTube Studio, mục Nội dung). `anh_bia`: ảnh JPEG làm ảnh bìa riêng (`_dat_anh_bia_youtube`)."""
    m = YT_KENH.match(urlparse(dich["url"]).path)
    if not m:
        raise DangLoi("Link kênh YouTube đã lưu không hợp lệ.")
    buoc("Đang mở YouTube Studio...")
    url_tai_len = f"https://studio.youtube.com/channel/{m.group(1)}/videos/upload?d=ud"       # `d=ud` mở thẳng hộp thoại tải lên
    _yt_mo_kenh(cs, dich, url_tai_len, YT_JS_O_TEP,
                "Không mở được hộp thoại tải lên của YouTube Studio (mạng chậm, giao diện đã đổi hoặc tài khoản không có quyền với kênh).", buoc)
    buoc("Đang tải video lên YouTube...")
    _yt_chon_tep_cho_chi_tiet(cs, dich, url_tai_len, tep, buoc)
    buoc("Đang điền tiêu đề và mô tả...")
    _yt_dien_chi_tiet(cs, tieu_de, mo_ta, buoc)
    _yt_chon_doi_tuong(cs, dich, buoc)
    if nhan_ai:
        _bat_nhan_ai_youtube(cs, buoc)
    if ngon_ngu:
        _yt_dat_ngon_ngu(cs, ngon_ngu, buoc)
    if video_lien_quan:
        _yt_gan_video_lien_quan(cs, video_lien_quan, buoc)
    if anh_bia:
        _dat_anh_bia_youtube(cs, anh_bia, buoc)
    if danh_sach_phat:                                   # `{"ten": ..., "ket_qua": None}`: hàm ghi kết quả vào đây; không bao giờ chặn việc đăng
        _chon_danh_sach_phat_youtube(cs, danh_sach_phat, buoc, chay_thu)
    # Bấm Tiếp qua các bước (chi tiết, thành phần, kiểm tra) tới bước Chế độ hiển thị
    chon = f"tp-yt-paper-radio-button[name='{hien_thi}']"
    thay = f"(()=>{{const e=document.querySelector({json.dumps(chon)}); return !!(e && e.offsetParent);}})()"
    for _ in range(6):
        if cs.js(thay):
            break
        cs.bam("#next-button", "nút Tiếp")
        time.sleep(1.5)
    else:
        raise DangLoi("Không tới được bước chọn chế độ hiển thị của YouTube (có thể video bị chặn bản quyền hoặc YouTube hỏi thêm).")
    cs.bam(chon, "lựa chọn chế độ hiển thị")
    if hien_thi == HIEN_THI["rieng_tu"]:                  # phải thấy nút đã được chọn rồi mới đi tiếp: chọn hụt thì nút Đăng dùng chế độ mặc định của kênh (có thể công khai)
        _yt_chac_rieng_tu(cs, chon)
        buoc("Đã chọn chế độ hiển thị: Riêng tư.")
    buoc("Đang chờ YouTube tải xong video...")
    cs.cho("(()=>{const b=document.querySelector('#done-button'); return !!(b && b.getAttribute('aria-disabled')!=='true' && !b.disabled);})()",
           _han_tai_len(tep), "YouTube tải xong video", tien_do=True)
    # Chốt chặn cuối trước khi đăng CÔNG KHAI (cả chạy thử): Studio vẫn phải là kênh đã chọn. Không đọc được mã kênh thì cho qua nhưng nói rõ.
    xac_nhan = _yt_phai_dung_kenh(cs, dich, m.group(1))
    if not xac_nhan:
        buoc("Lưu ý: không đọc được mã kênh ở địa chỉ Studio nên chưa xác nhận được video lên đúng kênh đã chọn.")
    if chay_thu:
        chan_doan = (" Danh sách phát (" + str((danh_sach_phat or {}).get("ket_qua")) + "): " + " ".join(danh_sach_phat["chan_doan"])) if danh_sach_phat and danh_sach_phat.get("chan_doan") else ""
        raise DangChayThu("Đã tới nút Đăng của YouTube, chưa bấm." + (f" Đã xác nhận Studio đang ở đúng kênh {m.group(1)}." if xac_nhan else "") + chan_doan)
    buoc("Đang bấm Đăng...")
    cs.cho_tai_xong = True          # YouTube cho bấm Đăng khi video còn đang tải lên và tải tiếp NGẦM trong cửa sổ này: giữ nó tới khi xong, đừng đóng (`_CuaSoGiu`)
    cs.bam("#done-button", "nút Đăng")
    buoc(f"{BUOC_DA_BAM}, đang chờ YouTube xác nhận...")
    # Xác nhận đã đăng: hộp thoại chia sẻ có link, HOẶC hộp thoại tải lên đã đóng (video dọc ngắn thành Shorts nên YouTube có thể không hiện
    # hộp thoại chia sẻ; đã gặp 27/10/2026: video đăng được công khai mà không thấy hộp thoại, từng bị báo lỗi nhầm)
    link = cs.cho("(()=>{const a=document.querySelector('ytcp-video-share-dialog a[href*=\"youtu\"], .video-url-fadeable a, a[href*=\"youtu.be/\"], a[href*=\"/shorts/\"]');"
                  "if(a)return a.href;const d=document.querySelector('ytcp-uploads-dialog');return (!d||!(d.offsetParent||d.getClientRects().length))?'__dong__':'';})()",
                  TRANG_TOI_DA, "YouTube xác nhận đã đăng")
    return "" if link == "__dong__" else str(link)


# ---------------------------------------------------------------- Facebook
FB_TRINH_SOAN_DONG = ("(()=>{const t=(document.body.innerText||'').toLowerCase();"
                      "return !location.pathname.includes('reels_composer')&&!(t.includes('tạo thước phim')||t.includes('create reel'));})()")
FB_JS_CONG_TAC_AI = "[...document.querySelectorAll('[role=switch]')].find(e=>/(thêm nhãn ai|add ai label)/i.test(e.getAttribute('aria-label')||''))"
FB_LUU_Y_PAGE_KHONG_NHAN_AI = "Lưu ý: Facebook Page (Meta Business Suite) không có công tắc nhãn AI nên bài này đăng KHÔNG kèm nhãn."
FB_LUU_Y_KHONG_KIEM_MO_TA = ("Lưu ý: không kiểm được tiêu đề và mô tả đã vào bài ở bước Chia sẻ (Facebook có thể đã đổi trình soạn): "
                             "xem lại bài trên Page, nếu tên là \"Thước phim của bạn\" thì bài đã mất tiêu đề.")


def _fb_ve_buoc_tao(cs: "_CuaSo", chu: str) -> None:
    """Bấm "Quay lại" ở chân trình soạn thước phim tới khi về bước Tạo (bước duy nhất có ô Mô tả): Chia sẻ → Chỉnh sửa → Tạo, tối đa 3 lần.
    Không về được thì DangLoi (vẫn TRƯỚC điểm không quay lại)."""
    for _ in range(3):
        if cs.o_mo_ta(chu) != "khong_thay":
            return
        cs.bam_nut(FB_QUAY_LAI, "nút Quay lại", o_duoi=True)
        time.sleep(2)
    if cs.o_mo_ta(chu) == "khong_thay":
        raise DangLoi("Không quay lại được bước Tạo của trình soạn thước phim để điền lại tiêu đề và mô tả: dừng, không đăng bài thiếu tiêu đề.")


def _bat_nhan_ai_facebook(cs: _CuaSo) -> bool:
    """Bật công tắc "Thêm nhãn AI" ở trang cài đặt thước phim của TÀI KHOẢN CÁ NHÂN (đã đo 27/10/2026: `input[role=switch]` có `aria-label`;
    `aria-checked` đổi khi bấm chuột thật, không có hộp thoại). Trả True khi công tắc đã bật; False khi chưa thấy công tắc (chưa tới trang đó)
    hoặc vừa bấm (vòng sau xác nhận lại). Facebook Page qua Business Suite không có công tắc này nên không gọi hàm này."""
    st = cs.js(f"(()=>{{const l={FB_JS_CONG_TAC_AI}; return l?l.getAttribute('aria-checked'):null;}})()")
    if st == "true":
        return True
    if st is not None:
        rect = cs.js(f"(()=>{{const l={FB_JS_CONG_TAC_AI}; if(!l) return null; l.scrollIntoView({{block:'center'}}); const r=l.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2];}})()")
        if rect:
            cs.chuot(rect[0], rect[1])
    return False


def _dat_anh_bia_facebook(cs: _CuaSo, anh: Path, buoc, han_bia: float) -> bool:
    """Đặt ảnh bìa riêng ở mục "Hình thu nhỏ" của bước Tạo (Facebook Page). Trả True khi đã xong (đặt được, hoặc không đặt được và đã ghi "Lưu ý":
    không bao giờ chặn việc đăng), False khi mục chưa hiện và còn thời gian chờ (gọi lại ở vòng sau)."""
    if cs.trang_thai_nut(FB_TAI_ANH_BIA) == "enabled":
        buoc("Đang đặt ảnh bìa mới (Facebook)...")
        try:
            cs.dat_tep_khi_bam(FB_TAI_ANH_BIA, anh, "nút Tải hình ảnh lên", bam_truoc=FB_TAI_ANH_BIA, ca_lien_ket=True)   # nút thật là liên kết (21/11/2026)
        except DangLoi:
            buoc(LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB)
            return True
        han = time.time() + FB_ANH_BIA_CHO_NHAN
        while not cs.js(FB_JS_ANH_BIA_DA_NHAN):
            if time.time() >= han:
                buoc(LUU_Y_CHUA_THAY_ANH_BIA_FB)
                break
            time.sleep(1)
        else:
            buoc(BUOC_DA_DAT_ANH_BIA.format(ten="Facebook"))
        return True
    if time.time() > han_bia:
        buoc(LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB)
        return True
    return False


def _dang_facebook(cs: _CuaSo, dich: dict, tep: Path, tieu_de: str, mo_ta: str, hien_thi: str, buoc, chay_thu: bool = False, nhan_ai: bool = False,
                   anh_bia: Path | None = None) -> str:
    """Upload và đăng một Reels lên Facebook: page qua Meta Business Suite (`reels_composer?asset_id=`) hoặc tài khoản cá nhân đang đăng
    nhập qua `facebook.com/reels/create`. Facebook không có id ổn định và đổi giao diện thường xuyên nên thao tác theo CHỮ của nút
    (tiếng Việt hoặc Anh): bấm Tiếp tới khi hết, rồi bấm nút cuối (Chia sẻ/Đăng) khi nó sẵn sàng. Trả "" (Facebook không cho đọc link
    Reels ngay lúc đăng). `chay_thu`: dừng ở nút cuối, KHÔNG bấm (DangChayThu)."""
    loai = dich.get("loai") or "page"
    if loai != "page":                   # bình luận link YouTube (binh_luan_fb) chuyển tư cách sang Page rồi chuyển về: chuyển về hỏng thì KHÔNG đăng lên tài khoản cá nhân
        from backend.tu_dong_hoa.services import binh_luan_fb
        binh_luan_fb.kiem_tu_cach_ca_nhan()
    if loai == "page":
        m = re.search(r"asset_id=(\d{5,25})$", dich["url"])
        if not m:
            raise DangLoi("Link page Facebook đã lưu không hợp lệ.")
        url, them_video = FB_PAGE_URL.format(m.group(1)), ("thêm video", "add video")
    else:
        url, them_video = FB_CA_NHAN_URL, None
    if anh_bia and loai != "page":       # tài khoản cá nhân (facebook.com/reels/create) chưa dò được mục ảnh bìa: nói rõ để người dùng biết, không chặn việc đăng
        buoc(LUU_Y_CHUA_DAT_ANH_BIA.format(ten="Facebook cá nhân"))
    buoc("Đang mở Facebook...")
    cs.di_den(url)
    han = time.time() + TRANG_TOI_DA
    while time.time() < han:
        try:
            st = json.loads(cs.js("JSON.stringify({p:location.pathname,f:!!document.querySelector('input[name=\"pass\"]')})") or "{}")
        except Exception:
            st = {}
        if st.get("f") or "/login" in st.get("p", ""):
            raise DangLoi("Phiên đăng nhập Facebook đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng.")
        if (cs.trang_thai_nut(them_video) != "none") if them_video else cs.js("!!document.querySelector('input[type=file]')"):
            break
        time.sleep(BUOC_NGHI)
    else:
        raise DangLoi("Không mở được trình soạn thước phim của Facebook (sai page, tài khoản không có quyền hoặc Facebook đã đổi giao diện).")
    buoc("Đang tải video lên Facebook...")
    if them_video:
        cs.dat_tep_khi_bam(them_video, tep, "nút Thêm video")
    else:
        cs.dat_tep("input[type=file]", tep, "ô chọn tệp của Facebook")
    chu = _cat("\n\n".join(x for x in (tieu_de, mo_ta) if x), FB_MO_TA_TOI_DA)
    da_dien = not chu
    da_bam_cuoi = False
    # Nhãn AI: chỉ trang cá nhân có công tắc; Page (Business Suite) không có nên bỏ qua và ghi lưu ý (không chặn việc đăng)
    if nhan_ai and loai == "page":
        buoc(FB_LUU_Y_PAGE_KHONG_NHAN_AI)
    da_ai = not (nhan_ai and loai != "page")
    da_bia = not (anh_bia and loai == "page")        # chỉ Page có mục ảnh bìa đã dò; mục này chỉ ở bước Tạo nên phải đặt TRƯỚC khi bấm Tiếp
    han_bia = time.time() + FB_ANH_BIA_CHO
    gia_han = _GiaHan(cs, _han_tai_len(tep))
    so_tiep = dien_lai = ve_lai = 0
    da_kiem_bai = False                              # bước Chia sẻ đã xác nhận bài có tiêu đề và mô tả (chỉ Page, xem `bai_co_mo_ta`)

    def con_mo_ta() -> bool:
        """Đọc lại ô mô tả ngay trước khi rời bước đang có nó (bấm Tiếp, bấm nút cuối). Còn chữ thì làm ô mất focus (`roi_o_soan`: trình soạn chỉ chép
        chữ vào bài lúc đó) rồi trả True; mất chữ thì điền lại và trả False (vòng sau xét lại); quá `FB_DIEN_LAI_TOI_DA` lần thì DangLoi TRƯỚC điểm
        không quay lại. Ô còn chữ CHƯA chắc bài có chữ: bước Chia sẻ kiểm lại bằng `bai_co_mo_ta`."""
        nonlocal dien_lai
        if not chu:
            return True
        if cs.o_mo_ta(chu) != "thieu":
            cs.roi_o_soan()
            return True
        dien_lai += 1
        if dien_lai > FB_DIEN_LAI_TOI_DA:
            raise DangLoi(f"Ô mô tả của Facebook mất tiêu đề và mô tả đã điền ({FB_DIEN_LAI_TOI_DA} lần điền lại vẫn trống): dừng, không đăng bài thiếu tiêu đề.")
        buoc(f"Lưu ý: ô mô tả của Facebook bị mất chữ trước khi sang bước sau, đã điền lại tiêu đề và mô tả (lần {dien_lai}).")
        cs.dien_o_trong(chu)
        time.sleep(1)
        return False

    def bai_co_mo_ta() -> bool:
        """Ở bước Chia sẻ (ngay trước nút cuối, cả chạy thử) của Page: tiêu đề và mô tả đã vào BÀI chưa (`_CuaSo.mo_ta_bai`). Ô Mô tả hiện đủ chữ mà bài
        vẫn rỗng là lỗi thật đã gặp (22/11/2026, bài lên tên "Thước phim của bạn"). Thiếu thì quay về bước Tạo, điền lại NGAY (gõ mới rồi mất focus:
        ô có thể vẫn hiện chữ cũ, chỉ bỏ focus thì chưa chắc bài nhận) và trả False để vòng sau bấm Tiếp lại; quá `FB_DIEN_LAI_TOI_DA` lần thì DangLoi,
        không đăng bài thiếu tiêu đề. Không đọc được thì ghi "Lưu ý" và cho đăng."""
        nonlocal ve_lai, da_kiem_bai
        if not chu or loai != "page":
            return True
        kq = cs.mo_ta_bai(chu)
        if kq == "co":
            da_kiem_bai = True
            return True
        if kq != "thieu":
            buoc(FB_LUU_Y_KHONG_KIEM_MO_TA)
            return True
        ve_lai += 1
        if ve_lai > FB_DIEN_LAI_TOI_DA:
            raise DangLoi(f"Bài ở bước Chia sẻ của Facebook vẫn chưa có tiêu đề và mô tả dù ô Mô tả đã điền ({FB_DIEN_LAI_TOI_DA} lần quay lại điền lại): "
                          "dừng, không đăng bài thiếu tiêu đề.")
        buoc(f"Lưu ý: bài ở bước Chia sẻ của Facebook chưa có tiêu đề và mô tả, đã quay lại bước Tạo để điền lại (lần {ve_lai}).")
        _fb_ve_buoc_tao(cs, chu)
        cs.dien_o_trong(chu)
        time.sleep(1)
        return False

    while not gia_han.het_gio():
        if not da_dien:
            da_dien = cs.dien_o_trong(chu)
        if not da_ai:
            da_ai = _bat_nhan_ai_facebook(cs)
        if not da_bia:
            da_bia = _dat_anh_bia_facebook(cs, anh_bia, buoc, han_bia)
        if da_bam_cuoi:
            # Business Suite: sau khi bấm Chia sẻ hiện hộp thoại "Đang xử lý thước phim" (Facebook tự đăng khi xử lý xong); bài đã được gửi đi,
            # bấm Xong để đóng rồi coi là đã đăng (đã gặp 27/10/2026: không bấm thì trình soạn không bao giờ đóng và việc treo tới hết giờ)
            if cs.trang_thai_nut(FB_XONG) == "enabled":
                cs.bam_nut(FB_XONG, "nút Xong")
                time.sleep(1)
                return ""
            if cs.js(FB_TRINH_SOAN_DONG):
                return ""
        tiep = cs.trang_thai_nut(FB_BUOC_TIEP, o_duoi=True)
        if tiep == "enabled" and not da_bia:           # chưa đặt xong ảnh bìa: chưa sang bước sau (mục Hình thu nhỏ sẽ biến mất)
            time.sleep(1)
            continue
        if tiep == "enabled":
            if not con_mo_ta():
                continue
            so_tiep += 1
            if so_tiep > FB_TIEP_TOI_DA:          # đã gặp 28/10/2026: vòng này lặp tới hết hạn tải lên (cả giờ) khi Facebook không cho sang bước cuối
                raise DangLoi(f"Facebook bắt bấm 'Tiếp' hơn {FB_TIEP_TOI_DA} lần mà vẫn chưa tới nút đăng (có thể đang chờ bạn chọn gì đó hoặc giao diện đã đổi).")
            buoc(f"Đang chuyển bước ({so_tiep})...")
            cs.bam_nut(FB_BUOC_TIEP, "nút Tiếp", o_duoi=True)
            time.sleep(1.5)
            continue
        if tiep == "none" and not da_bam_cuoi and da_dien and da_ai and cs.trang_thai_nut(FB_BUOC_CUOI, o_duoi=True) == "enabled":
            if not con_mo_ta():
                continue
            if not bai_co_mo_ta():
                continue
            if chay_thu:
                raise DangChayThu("Đã tới nút đăng cuối của Facebook, chưa bấm." + (" Đã xác nhận bài có tiêu đề và mô tả." if da_kiem_bai else ""))
            buoc("Đang bấm đăng...")
            cs.bam_nut(FB_BUOC_CUOI, "nút đăng", o_duoi=True)
            da_bam_cuoi = True
            buoc(f"{BUOC_DA_BAM}, đang chờ Facebook đăng xong...")
        time.sleep(1)
    if not da_ai:
        raise DangLoi("Không bật được nhãn 'Thêm nhãn AI' trên Facebook (không thấy công tắc, giao diện có thể đã đổi): không đăng để khỏi đăng thiếu nhãn.")
    raise DangLoi("Hết thời gian chờ Facebook tải video và đăng. Giao diện có thể đã đổi hoặc mạng chậm.")


# ---------------------------------------------------------------- TikTok
TT_JS_NUT_DANG_SAN_SANG = ("(()=>{const b=document.querySelector('button[data-e2e=\"post_video_button\"]');"
                           "return !!(b&&b.getAttribute('aria-disabled')!=='true'&&b.getAttribute('data-disabled')!=='true'&&!b.disabled);})()")
TT_XAC_NHAN = ("đăng ngay", "post now")            # hộp thoại hỏi có đăng ngay khi TikTok chưa kiểm tra xong (bản quyền, nội dung)


def _gon(chu: str) -> str:
    """Chữ đã gộp khoảng trắng và xuống dòng, để so mô tả đã điền với mô tả đọc lại từ ô soạn (Draft.js thêm/bớt dòng trống)."""
    return " ".join(unicodedata.normalize("NFC", str(chu)).split())


TT_O_MO_TA = ".public-DraftEditor-content"
# Ô mô tả của TikTok Studio là Draft.js: thứ TikTok đăng lên là TRẠNG THÁI của trình soạn (`editorState`), không phải chữ đang hiện trong ô. Lỗi thật 04 và 05/12/2026:
# hai bài lên với caption "-" (mất dòng tiêu đề, chỉ còn dòng mô tả "-") dù bước đọc lại `innerText` của ô thấy đủ chữ. Đọc chữ của `editorState` bằng cây fiber
# React (đi lên từ ô soạn tới component giữ prop `editorState`, cùng cách với FB_JS_MO_TA_BAI); không đọc được (TikTok đổi bên trong) thì mới dùng `innerText`.
TT_JS_MO_TA = """(() => {
    const o = document.querySelector('.public-DraftEditor-content');
    if (!o) return '';
    const k = Object.keys(o).find(x => x.startsWith('__reactFiber'));
    let f = k ? o[k] : null;
    for (let i = 0; f && i < 60; i++, f = f.return) {
        const p = f.memoizedProps, s = (p && typeof p === 'object') ? p.editorState : null;
        if (s && typeof s.getCurrentContent === 'function') {
            try { return s.getCurrentContent().getPlainText(); } catch (e) { break; }
        }
    }
    return o.innerText || '';
})()"""
TT_DIEN_MO_TA_TOI_DA = 3       # số lần gõ lại mô tả khi TikTok không giữ, rồi mới báo lỗi (trước nút Đăng nên chưa có bài)


def _mo_ta_tiktok_khop(cs, chu: str) -> bool:
    """Trình soạn mô tả của TikTok đang giữ đúng `chu` không (so sau khi gộp khoảng trắng và xuống dòng)."""
    return _gon(cs.js(TT_JS_MO_TA) or "") == _gon(chu)


def _dien_mo_ta_tiktok(cs, chu: str) -> None:
    """Gõ mô tả vào ô của TikTok (từng dòng, `_CuaSo.go_tung_dong`), cho ô mất focus như người bấm ra ngoài rồi đọc lại TRẠNG THÁI trình soạn; TikTok không giữ
    thì gõ lại, quá `TT_DIEN_MO_TA_TOI_DA` lần thì DangLoi (chưa bấm Đăng nên chắc chắn chưa có bài)."""
    for _ in range(TT_DIEN_MO_TA_TOI_DA):
        cs.go_tung_dong(TT_O_MO_TA, chu, "ô mô tả")
        time.sleep(1.5)
        cs.roi_o_soan()
        time.sleep(0.5)
        if _mo_ta_tiktok_khop(cs, chu):
            return
    raise DangLoi("TikTok không giữ mô tả đã điền (giao diện có thể đã đổi): không đăng để khỏi đăng sai mô tả.")


TT_JS_CONG_TAC_AI = "document.querySelector('[data-e2e=\"aigc_container\"] input[role=\"switch\"]')"
TT_JS_NUT_BAT_AI = ("(()=>{const dl=[...document.querySelectorAll('[role=dialog]')].filter(e=>e.offsetParent||e.getClientRects().length);"
                    "for(const e of dl){const b=[...e.querySelectorAll('button')].find(x=>/^(bật|turn on)$/i.test((x.innerText||'').trim()));"
                    "if(b){b.click();return true;}}return false;})()")


def _bat_nhan_ai_tiktok(cs: _CuaSo, buoc) -> None:
    """Bật công tắc "Nội dung do AI tạo" của TikTok Studio. Đã đo (27/10/2026): bấm vỏ công tắc (`.Switch__root`) không đổi gì; phải bấm `input`
    thì TikTok hiện hộp thoại "Gắn nhãn nội dung do AI tạo" với hai nút "Để sau" và "Bật", bấm "Bật" công tắc mới gạt sang bật (hộp thoại nói
    TikTok có thể gỡ nội dung AI có cảnh thật mà không khai báo). Không bật được thì DangLoi: người dùng đã yêu cầu nhãn nên không đăng thiếu nhãn."""
    buoc("Đang bật nhãn 'Nội dung do AI tạo'...")
    if cs.js(f"!!(({TT_JS_CONG_TAC_AI})||{{}}).checked"):
        return
    if not cs.js(f"(()=>{{const i={TT_JS_CONG_TAC_AI}; if(!i) return false; i.scrollIntoView({{block:'center'}}); i.click(); return true;}})()"):
        raise DangLoi("TikTok không có công tắc 'Nội dung do AI tạo' (giao diện có thể đã đổi): không đăng để khỏi đăng thiếu nhãn.")
    # Hộp thoại giải thích chỉ hiện lúc đầu (đo lại cùng ngày: các lần sau bấm là công tắc bật luôn), nên mỗi nhịp xét công tắc trước,
    # chưa bật thì bấm "Bật" nếu đang có hộp thoại
    han = time.time() + TRANG_TOI_DA
    while time.time() < han:
        if cs.js(f"!!(({TT_JS_CONG_TAC_AI})||{{}}).checked"):
            return
        cs.js(TT_JS_NUT_BAT_AI)
        time.sleep(BUOC_NGHI)
    raise DangLoi("Không bật được nhãn 'Nội dung do AI tạo' trên TikTok (không thấy hộp thoại xác nhận hoặc công tắc không đổi): không đăng để khỏi đăng thiếu nhãn.")


# Ảnh bìa riêng (đã dò thật 04/11/2026 trên TikTok Studio, tài khoản giao diện tiếng Việt, video 1080x1920 dài 10 giây): sau khi video tải xong, mục "Ảnh bìa" là
# `[data-e2e="cover_container"]` có `img` (blob) và một `div.edit-container` chữ "Sửa ảnh bìa" (KHÔNG phải `button`; `click()` của JS mở được). Nó mở hộp thoại
# `[role="dialog"]` "Chỉnh sửa ảnh bìa" (nhãn dán, văn bản, dải khung hình của video) có sẵn `input[type=file]` (`accept="image/jpeg, image/png, image/jpg"`, trong
# `.ImageUpload__uploadArea`, nút "Tải ảnh bìa lên") và hai nút ở `.header-right`: "Hủy" rồi "Lưu". Đặt tệp bằng DevTools thì ảnh hiện ở khung xem trước, bấm "Lưu" thì hộp
# thoại đóng và `src` của `img` trong khung ảnh bìa đổi sang một blob mới (486x648): đó là dấu hiệu TikTok đã nhận ảnh. Nhận bằng cấu trúc (data-e2e, role, vị trí nút
# trong `.header-right`) chứ không chỉ chữ vì chữ đổi theo ngôn ngữ tài khoản. TikTok cắt ảnh về 3:4 ở lưới hồ sơ, chữ sát mép trên/dưới của ảnh dọc có thể bị cắt.
TT_JS_ANH_BIA_SRC = "(()=>{const i=document.querySelector('[data-e2e=\"cover_container\"] img');return i?i.src:'';})()"
TT_JS_MO_ANH_BIA = ("(()=>{const e=document.querySelector('[data-e2e=\"cover_container\"] .edit-container');"
                    "if(!e)return false;e.scrollIntoView({block:'center'});e.click();return true;})()")
# Nhận hộp thoại ảnh bìa bằng `.cover-editor-container` / `.CoverPicker__root` HOẶC ô chọn tệp: sau khi đặt ảnh TikTok thay ô tải lên bằng ảnh xem trước nên `input[type=file]`
# BIẾN MẤT (đã gặp ở lần chạy thử thật đầu tiên 04/11/2026: chỉ nhận bằng ô chọn tệp thì mất dấu hộp thoại đúng lúc cần bấm Lưu/Hủy)
TT_CSS_HOP_ANH_BIA = "input[type=file],.cover-editor-container,.CoverPicker__root"
TT_JS_HOP_ANH_BIA_MO = ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
                        "return [...document.querySelectorAll('[role=\"dialog\"]')].some(e=>vis(e)&&!!e.querySelector('" + TT_CSS_HOP_ANH_BIA + "'));})()")
TT_O_ANH_BIA = "[role=\"dialog\"] input[type=file]"
TT_LUU_ANH_BIA = ("lưu", "save")
TT_HUY_ANH_BIA = ("hủy", "huỷ", "cancel")
# nút của hộp thoại ảnh bìa: theo chữ, không thấy thì theo vị trí trong `.header-right` (Hủy trước, Lưu sau); nút đang khoá thì trả false để vòng chờ thử lại
TT_JS_NUT_HOP_ANH_BIA = ("(()=>{const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
                         "const d=[...document.querySelectorAll('[role=\"dialog\"]')].filter(vis).filter(e=>e.querySelector('" + TT_CSS_HOP_ANH_BIA + "')).pop();"
                         "if(!d)return false;const W=%s;const bs=[...d.querySelectorAll('button')].filter(vis);"
                         "let b=bs.find(x=>W.includes((x.innerText||'').trim().toLowerCase()));"
                         "if(!b){const h=d.querySelector('.header-right');const hb=h?[...h.querySelectorAll('button')].filter(vis):[];b=hb[%s];}"
                         "if(!b||b.disabled||b.getAttribute('aria-disabled')==='true')return false;b.click();return true;})()")
TT_ANH_BIA_CHO = 15            # giây chờ hộp thoại / ô chọn ảnh bìa hiện ra và nút Lưu bật
TT_ANH_BIA_NGHI = 2            # giây chờ TikTok đọc xong ảnh vừa đặt trước khi bấm Lưu
TT_ANH_BIA_CHO_NHAN = 15       # giây chờ hộp thoại đóng và ảnh trong khung ảnh bìa đổi sau khi bấm Lưu
LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT = ("Lưu ý: không đặt được ảnh bìa riêng lên TikTok (không mở được hộp thoại 'Chỉnh sửa ảnh bìa' hoặc không thấy ô chọn ảnh, "
                                   "giao diện có thể đã đổi) nên bài dùng ảnh bìa TikTok tự chọn.")
LUU_Y_CHUA_THAY_ANH_BIA_TT = ("Lưu ý: đã đặt ảnh bìa nhưng chưa thấy TikTok đổi ảnh bìa của bài (có thể chưa nhận), "
                              "hãy kiểm tra ảnh bìa của bài trên TikTok Studio.")


def ket_qua_anh_bia(cau: str) -> str | None:
    """Mã kết quả ảnh bìa từ một câu báo của bộ đăng (28/11/2026, mục 3 của kế hoạch tăng độ phủ YouTube: trước đó kết quả chỉ nằm trong câu "Lưu ý" của việc
    đăng, bị câu sau đè và mất khi khởi động lại): da_dat | khong_cho (nền tảng không hiện ô chọn ảnh: YouTube = video ngắn/Shorts hoặc kênh chưa xác minh số
    điện thoại) | chua_thay (đã đặt mà chưa thấy nhận) | khong_co (thành phẩm không có ảnh bìa) | khong_ho_tro (nơi đăng chưa tự đặt được); None = câu khác."""
    c = str(cau or "")
    if c.startswith(BUOC_DA_DAT_ANH_BIA.split("{")[0]):
        return "da_dat"
    if c.startswith((LUU_Y_KHONG_DAT_DUOC_ANH_BIA, LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB, LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT)):
        return "khong_cho"
    if c.startswith((LUU_Y_CHUA_THAY_ANH_BIA, LUU_Y_CHUA_THAY_ANH_BIA_FB, LUU_Y_CHUA_THAY_ANH_BIA_TT)):
        return "chua_thay"
    if c == LUU_Y_KHONG_CO_ANH_BIA or c.startswith(LUU_Y_KHONG_CO_ANH_BIA_GOC.split("{")[0]):
        return "khong_co"
    if c.startswith(LUU_Y_CHUA_DAT_ANH_BIA.split("{")[0]):
        return "khong_ho_tro"
    return None


def _bam_nut_anh_bia_tiktok(cs: _CuaSo, chu: tuple, vi_tri: str) -> bool:
    """Bấm nút "Lưu"/"Hủy" của hộp thoại ảnh bìa; False nếu chưa thấy hộp thoại hoặc nút đang khoá. `vi_tri`: chỉ số trong `.header-right` khi không khớp chữ."""
    return bool(cs.js(TT_JS_NUT_HOP_ANH_BIA % (json.dumps(list(chu)), vi_tri)))


def _dong_hop_anh_bia_tiktok(cs: _CuaSo) -> None:
    """Đóng hộp thoại ảnh bìa bằng "Hủy" nếu còn mở (không để nó che ô mô tả và nút Đăng). Không bao giờ ném lỗi: chỉ là dọn dẹp."""
    try:
        if cs.js(TT_JS_HOP_ANH_BIA_MO):
            _bam_nut_anh_bia_tiktok(cs, TT_HUY_ANH_BIA, "0")
            time.sleep(1)
    except Exception:
        pass


def _dat_anh_bia_tiktok(cs: _CuaSo, anh: Path, buoc) -> bool:
    """Đặt ảnh bìa riêng cho video đang đăng (mục "Ảnh bìa" của TikTok Studio, gọi SAU khi video tải xong). Trả True khi TikTok đã nhận (hộp thoại đóng và ảnh
    trong khung ảnh bìa đổi). KHÔNG BAO GIỜ làm hỏng việc đăng: không đặt được thì đóng hộp thoại, ghi "Lưu ý" và trả False, bài vẫn đăng với ảnh bìa TikTok tự chọn."""
    buoc("Đang đặt ảnh bìa mới (TikTok)...")
    truoc = cs.js(TT_JS_ANH_BIA_SRC) or ""
    try:
        if not cs.js(TT_JS_MO_ANH_BIA):
            raise DangLoi("không thấy nút sửa ảnh bìa")
        cs.cho(TT_JS_HOP_ANH_BIA_MO, TT_ANH_BIA_CHO, "hộp thoại Chỉnh sửa ảnh bìa của TikTok")
        cs.dat_tep(TT_O_ANH_BIA, anh, "ô chọn ảnh bìa của TikTok")
        time.sleep(TT_ANH_BIA_NGHI)
        cs.cho(TT_JS_NUT_HOP_ANH_BIA % (json.dumps(list(TT_LUU_ANH_BIA)), "hb.length-1"), TT_ANH_BIA_CHO, "nút Lưu của hộp thoại ảnh bìa")
    except DangLoi as loi:
        _dong_hop_anh_bia_tiktok(cs)
        buoc(f"{LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT} [Chi tiết: {loi}]")       # nêu bước nào hỏng để biết TikTok đổi giao diện ở đâu
        return False
    han = time.time() + TT_ANH_BIA_CHO_NHAN
    while time.time() < han:                         # chờ hộp thoại đóng VÀ ảnh đổi: đó là dấu hiệu TikTok đã nhận (không chỉ chờ cho qua)
        moi = cs.js(TT_JS_ANH_BIA_SRC) or ""
        if not cs.js(TT_JS_HOP_ANH_BIA_MO) and moi and moi != truoc:
            buoc(BUOC_DA_DAT_ANH_BIA.format(ten="TikTok"))
            return True
        time.sleep(BUOC_NGHI)
    _dong_hop_anh_bia_tiktok(cs)
    buoc(LUU_Y_CHUA_THAY_ANH_BIA_TT)
    return False


def _dang_tiktok(cs: _CuaSo, dich: dict, tep: Path, tieu_de: str, mo_ta: str, hien_thi: str, buoc, chay_thu: bool = False, nhan_ai: bool = False,
                 anh_bia: Path | None = None) -> str:
    """Upload và đăng một video lên TikTok qua TikTok Studio (tài khoản đang đăng nhập ở hồ sơ trình duyệt; link nơi đăng chỉ để lấy tên
    và logo). TikTok điền sẵn tên file vào ô mô tả nên thay toàn bộ. Trả "" (TikTok không cho đọc link video ngay lúc đăng): đăng xong
    TikTok Studio chuyển sang danh sách bài đăng. `chay_thu`: dừng khi nút Đăng sẵn sàng, KHÔNG bấm (DangChayThu). `nhan_ai`: bật nhãn
    "Nội dung do AI tạo" trước khi đăng. `anh_bia`: ảnh JPEG làm ảnh bìa riêng (`_dat_anh_bia_tiktok`, không đặt được thì chỉ ghi "Lưu ý")."""
    buoc("Đang mở TikTok Studio...")
    cs.di_den(TT_UPLOAD_URL)
    han = time.time() + TRANG_TOI_DA
    while time.time() < han:
        if "/login" in (cs.js("location.pathname") or ""):
            raise DangLoi("Phiên đăng nhập TikTok đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng.")
        if cs.js("!!document.querySelector('input[type=file]')"):
            break
        time.sleep(BUOC_NGHI)
    else:
        raise DangLoi("Không mở được trang tải lên của TikTok Studio (tài khoản không có quyền hoặc TikTok yêu cầu xác minh).")
    buoc("Đang tải video lên TikTok...")
    cs.dat_tep("input[type=file]", tep, "ô chọn tệp của TikTok")
    cs.cho("!!document.querySelector('.public-DraftEditor-content')", TRANG_TOI_DA, "ô mô tả video của TikTok")
    buoc("Đang chờ TikTok tải xong video...")
    cs.cho(TT_JS_NUT_DANG_SAN_SANG, _han_tai_len(tep), "TikTok tải xong video và bật nút Đăng", tien_do=True)
    if anh_bia:                          # trước khi điền mô tả: bước đọc lại mô tả bên dưới bắt được mọi xáo trộn do hộp thoại ảnh bìa gây ra
        _dat_anh_bia_tiktok(cs, anh_bia, buoc)
    # Điền mô tả SAU khi tải xong và đọc lại: lần đăng thật đầu tiên (27/10/2026) điền sớm thì TikTok ghi đè (tự điền tên file) làm mất dòng tiêu đề
    buoc("Đang điền mô tả...")
    chu = _cat("\n".join(x for x in (tieu_de, mo_ta) if x), TT_MO_TA_TOI_DA)
    _dien_mo_ta_tiktok(cs, chu)
    # Không đăng nếu quyền riêng tư không phải "Mọi người" (tài khoản có thể đang để mặc định riêng tư): việc này là đăng CÔNG KHAI
    quyen = (cs.js("(document.querySelector('[data-e2e=\"video_visibility_container\"]')||{}).innerText||''") or "").lower()
    if not any(k in quyen for k in ("mọi người", "everyone")):
        raise DangLoi("Quyền riêng tư của video trên TikTok không phải 'Mọi người': hãy đặt mặc định công khai ở TikTok Studio rồi thử lại.")
    if nhan_ai:
        _bat_nhan_ai_tiktok(cs, buoc)
    # Đọc lại mô tả NGAY trước nút Đăng (cả chạy thử): hộp thoại nhãn AI, TikTok xử lý video xong... có thể làm trình soạn dựng lại từ trạng thái cũ
    if not _mo_ta_tiktok_khop(cs, chu):
        buoc("TikTok làm mất mô tả đã điền, đang điền lại...")
        _dien_mo_ta_tiktok(cs, chu)
    if chay_thu:
        raise DangChayThu("Đã tới nút Đăng của TikTok, chưa bấm.")
    buoc("Đang bấm Đăng...")
    cs.bam('button[data-e2e="post_video_button"]', "nút Đăng")
    buoc(f"{BUOC_DA_BAM}, đang chờ TikTok đăng xong...")
    han = time.time() + TRANG_TOI_DA * 3
    while time.time() < han:
        if "/content" in (cs.js("location.pathname") or ""):            # đăng xong: TikTok Studio chuyển sang danh sách bài đăng
            return ""
        if cs.trang_thai_nut(TT_XAC_NHAN) == "enabled":
            cs.bam_nut(TT_XAC_NHAN, "nút Đăng ngay")
        time.sleep(1)
    raise DangLoi("Hết thời gian chờ TikTok đăng xong. Giao diện có thể đã đổi hoặc TikTok yêu cầu xác minh.")


_DANG = {"youtube": _dang_youtube, "facebook": _dang_facebook, "tiktok": _dang_tiktok}


# ---------------------------------------------------------------- Facebook: bài đăng ẢNH + chữ (quy trình reup bài đăng, tu_dong_hoa/services/bai_dang.py)
# Khác `_dang_facebook` (Reels): không có video, không qua Kho và hàng đợi video; `dang_bai_anh` được gọi thẳng từ luồng của quy trình bài đăng, vẫn dùng
# CHUNG khoá trình duyệt `_khoa_trinh_duyet["facebook"]` và cửa sổ giữ lại với việc đăng video nên hai bên không dẫm lên nhau.
FB_BAI_PAGE_URL = "https://business.facebook.com/latest/composer?asset_id={}"     # Meta Business Suite: trình soạn bài viết của page
FB_BAI_CA_NHAN_URL = "https://www.facebook.com/"                                   # trang chủ: hộp "Bạn đang nghĩ gì?" mở trình soạn bài
FB_BAI_TOI_DA = 5000                      # ký tự chữ của một bài
BAI_HAN_TOI_DA = 300                      # giây cho một bài ảnh (ảnh nhỏ, vài bước); quá hạn + TOI_DA_THEM thì đóng cửa sổ
FB_O_ANH = 'input[type="file"][accept*="image"]'
FB_MO_TRINH_SOAN = ("đang nghĩ gì", "on your mind")
FB_THEM_ANH = ("ảnh/video", "thêm ảnh/video", "thêm ảnh", "photo/video", "add photo/video", "add photos/videos", "add photo")
# KHÔNG gồm "chia sẻ"/"share": trên trang chủ đó là nút chia sẻ bài của NGƯỜI KHÁC, bấm nhầm sẽ đăng công khai một bài không phải của mình
FB_NUT_DANG_BAI = ("đăng", "post", "publish")
FB_BAI_XONG = r"/(đã đăng|đã xuất bản|published|your post is (now )?(live|shared)|posted)/"
FB_JS_PHAM_VI = (r"const vis=e=>!!(e.offsetParent||e.getClientRects().length);"
                 r"const dl=[...document.querySelectorAll('[role=dialog]')].filter(vis);"
                 # hộp thoại trên cùng nếu có; Business Suite soạn bài ngay trên trang nên không cần hộp thoại; trang chủ không có hộp thoại thì không có gì để thao tác
                 r"const root=dl.length?dl[dl.length-1]:(location.hostname.startsWith('business.')?document:null);")
FB_JS_NUT_DANG = ("(()=>{" + FB_JS_PHAM_VI + r"if(!root)return 'none';const W=%s;"
                  r"const clean=s=>(s||'').replace(/[​\n\r]/g,' ').replace(/\s+/g,' ').trim().toLowerCase();"
                  r"const c=[...root.querySelectorAll('[role=button],button')].filter(vis).filter(b=>W.includes(clean(b.innerText)||clean(b.getAttribute('aria-label'))))"
                  r".map(b=>({b,top:b.getBoundingClientRect().top,off:b.getAttribute('aria-disabled')==='true'||!!b.disabled}));"
                  r"if(!c.length)return 'none';c.sort((x,y)=>y.top-x.top);const row=c.filter(x=>c[0].top-x.top<8);const t=row.find(x=>!x.off)||row[0];%s})()")
FB_JS_MO_TRINH_SOAN = ("(()=>{" + FB_JS_PHAM_VI + r"if(dl.length)return 'da_mo';const W=%s;"
                       r"const clean=s=>(s||'').replace(/\s+/g,' ').trim().toLowerCase();"
                       r"const b=[...document.querySelectorAll('[role=button]')].filter(vis).find(e=>W.some(w=>clean(e.innerText).includes(w)));"
                       r"if(!b)return 'none';b.scrollIntoView({block:'center'});b.click();return 'clicked';})()")
FB_JS_CO_O_CHU = "(()=>{" + FB_JS_PHAM_VI + r"return !!root&&[...root.querySelectorAll('[contenteditable=true],[role=textbox],textarea')].filter(vis).length>0;})()"
FB_JS_CHU_DA_DIEN = ("(()=>{" + FB_JS_PHAM_VI + r"if(!root)return false;const n=s=>(s||'').replace(/\s+/g,' ').trim();"
                     r"const t=[...root.querySelectorAll('[contenteditable=true],[role=textbox],textarea')].map(e=>n(e.innerText||e.value)).join(' ');"
                     r"return t.includes(%s);})()")
FB_JS_DA_DANG = ("(()=>{" + FB_JS_PHAM_VI + r"if(location.hostname.startsWith('business.'))"
                 r"return !location.pathname.includes('composer')||" + FB_BAI_XONG + r".test((document.body.innerText||'').toLowerCase());return dl.length===0;})()")
# Số ảnh LỚN (>= 60px, loại ảnh đại diện) đang hiện trong trình soạn: bằng chứng ảnh đã được gắn vào bài
FB_JS_SO_ANH = ("(()=>{" + FB_JS_PHAM_VI + r"const r=root||document;return [...r.querySelectorAll('img')].filter(vis)"
                r".filter(i=>{const b=i.getBoundingClientRect();return b.width>=60&&b.height>=60;}).length;})()")
FB_JS_CHUP_TRANG = ("(()=>{" + FB_JS_PHAM_VI + r"const t=e=>(e.innerText||e.getAttribute('aria-label')||'').replace(/\s+/g,' ').trim().slice(0,40);"
                    r"const r=root||document;return JSON.stringify({p:location.pathname.slice(0,60),hop_thoai:dl.length,"
                    r"nut:[...r.querySelectorAll('[role=button],button')].filter(vis).map(t).filter(Boolean).slice(0,25),"
                    r"o_chu:[...r.querySelectorAll('[contenteditable=true],[role=textbox],textarea')].filter(vis).map(e=>(e.getAttribute('aria-label')||e.getAttribute('placeholder')||'(không nhãn)').slice(0,30)).slice(0,6),"
                    r"o_tep:[...document.querySelectorAll('input[type=file]')].map(i=>(i.accept||'').slice(0,30)+(i.multiple?'+nhiều':'')).slice(0,6)});})()")


def _chup_trang(cs: _CuaSo) -> str:
    """Tóm tắt ngắn những gì Facebook đang hiện (đường dẫn, số hộp thoại, nút, ô chữ, ô chọn tệp) để đính vào thông báo lỗi: biết ngay giao diện đã đổi ở đâu."""
    try:
        d = json.loads(cs.js(FB_JS_CHUP_TRANG, 10) or "{}")
    except Exception:
        return ""
    if not isinstance(d, dict):
        return ""
    return (f" Trang đang hiện: {d.get('p')}, {d.get('hop_thoai')} hộp thoại, nút {d.get('nut')}, ô chữ {d.get('o_chu')}, ô chọn tệp {d.get('o_tep')}.")[:900]


def _trang_thai_nut_dang(cs: _CuaSo) -> str:
    return cs.js(FB_JS_NUT_DANG % (json.dumps(list(FB_NUT_DANG_BAI)), "return t.off?'disabled':'enabled';")) or "none"


def _bam_nut_dang(cs: _CuaSo) -> None:
    r = cs.js(FB_JS_NUT_DANG % (json.dumps(list(FB_NUT_DANG_BAI)), "if(t.off)return 'disabled';t.b.scrollIntoView({block:'center'});t.b.click();return 'clicked';"))
    if r != "clicked":
        raise DangLoi("Không bấm được nút Đăng của Facebook (" + ("nút chưa sẵn sàng" if r == "disabled" else "không thấy nút") + ")." + _chup_trang(cs))


def _dang_bai_facebook(cs: _CuaSo, dich: dict, anh: list, chu: str, buoc, chay_thu: bool = False, chup_thu: Path | None = None) -> str:
    """Đăng một bài ẢNH + chữ lên Facebook: page qua Meta Business Suite (`latest/composer?asset_id=`) hoặc tài khoản cá nhân (hộp "Bạn đang nghĩ gì?"
    ở trang chủ). Thao tác theo CHỮ của nút (giao diện đổi chữ theo ngôn ngữ tài khoản). Trả "" (Facebook không cho đọc link bài ngay lúc đăng).
    `chay_thu`: dừng ngay trước nút Đăng, KHÔNG bấm (DangChayThu). Gọi `buoc(BUOC_DA_BAM...)` ngay sau khi bấm Đăng: từ đó bài có thể đã lên."""
    loai = dich.get("loai") or "page"
    if loai == "page":
        m = re.search(r"asset_id=(\d{5,25})$", dich["url"])
        if not m:
            raise DangLoi("Link page Facebook đã lưu không hợp lệ.")
        url = FB_BAI_PAGE_URL.format(m.group(1))
    else:
        url = FB_BAI_CA_NHAN_URL
    chu = _cat(chu, FB_BAI_TOI_DA)
    buoc("Đang mở Facebook...")
    cs.di_den(url)
    han = time.time() + TRANG_TOI_DA
    while time.time() < han:                              # chờ trình soạn bài (trang cá nhân: tự bấm hộp "Bạn đang nghĩ gì?" để mở)
        try:
            st = json.loads(cs.js("JSON.stringify({p:location.pathname,f:!!document.querySelector('input[name=\"pass\"]')})") or "{}")
        except Exception:
            st = {}
        if st.get("f") or "/login" in st.get("p", ""):
            raise DangLoi("Phiên đăng nhập Facebook đã hết hạn: bấm Đăng nhập lại ở mục Nơi đăng.")
        if loai != "page":
            cs.js(FB_JS_MO_TRINH_SOAN % json.dumps(list(FB_MO_TRINH_SOAN)))
        if cs.js(FB_JS_CO_O_CHU):
            break
        time.sleep(BUOC_NGHI)
    else:
        raise DangLoi("Không mở được trình soạn bài của Facebook (sai page, tài khoản không có quyền hoặc Facebook đã đổi giao diện)." + _chup_trang(cs))
    buoc(f"Đang tải {len(anh)} ảnh lên Facebook...")
    if cs.js(f"!!document.querySelector({json.dumps(FB_O_ANH)})"):
        cs.dat_tep(FB_O_ANH, anh, "ô chọn ảnh của Facebook")
    else:
        try:
            cs.dat_tep_khi_bam(FB_THEM_ANH, anh, "nút Thêm ảnh/video")
        except DangLoi as e:
            raise DangLoi(str(e) + _chup_trang(cs)) from None
    time.sleep(2)
    if chu:
        buoc("Đang điền chữ của bài...")
        han = time.time() + 30
        while not cs.dien_o_trong(chu):
            if time.time() > han:
                raise DangLoi("Không thấy ô soạn chữ của Facebook." + _chup_trang(cs))
            time.sleep(BUOC_NGHI)
    buoc("Đang chờ Facebook nhận ảnh...")
    dau_chu = " ".join(chu.split())[:20]
    han = time.time() + BAI_HAN_TOI_DA
    san_sang = 0
    while time.time() < han:
        # Nút Đăng chỉ bật khi ảnh đã nhận xong; phải thấy nó bật ổn định vài nhịp liên tiếp, và chữ của bài phải đã nằm trong ô soạn (không đăng ảnh trơ trọi)
        if _trang_thai_nut_dang(cs) == "enabled" and (not dau_chu or cs.js(FB_JS_CHU_DA_DIEN % json.dumps(dau_chu))):
            san_sang += 1
        else:
            san_sang = 0
        if san_sang >= 3:
            break
        time.sleep(1)
    else:
        raise DangLoi("Hết thời gian chờ Facebook nhận ảnh và bật nút Đăng. Giao diện có thể đã đổi hoặc mạng chậm." + _chup_trang(cs))
    if chay_thu:
        if chup_thu is not None:                          # ảnh chụp trình soạn lúc dừng: người dùng xem được bài sẽ trông thế nào mà không cần tìm cửa sổ
            try:
                chup_thu.parent.mkdir(parents=True, exist_ok=True)
                chup_thu.write_bytes(cs.chup_man_hinh())
            except Exception:
                pass
        raise DangChayThu(f"Đã tới nút Đăng của Facebook, chưa bấm (trình soạn đang hiện {cs.js(FB_JS_SO_ANH)} ảnh lớn).")
    buoc("Đang bấm đăng...")
    _bam_nut_dang(cs)
    buoc(f"{BUOC_DA_BAM}, đang chờ Facebook đăng xong...")
    han = time.time() + 120
    while time.time() < han:
        if cs.js(FB_JS_DA_DANG):
            time.sleep(1)
            return ""
        time.sleep(1)
    raise DangLoi("Đã bấm Đăng nhưng chưa thấy Facebook xác nhận bài đã lên." + _chup_trang(cs))


def dang_bai_anh(dich_id: str, anh: list, noi_dung: str, chay_thu: bool = False, buoc=None, giu: dict | None = None, chup_thu: Path | None = None) -> str:
    """Đăng một bài ảnh + chữ lên một nơi đăng Facebook đã lưu (page hoặc cá nhân). Chạy ĐỒNG BỘ trong luồng gọi, chờ tới lượt dùng trình duyệt Facebook.
    `anh`: đường dẫn các file ảnh trên máy; `buoc(chữ)`: báo tiến độ (có `BUOC_DA_BAM` ngay sau khi bấm Đăng); `giu`: dict được điền {"cs": cửa sổ} để người
    gọi đóng cưỡng bức khi huỷ; `chup_thu`: (chỉ khi chạy thử) file PNG ghi ảnh chụp trình soạn lúc dừng. Ném DangLoi / DangChayThu như các bộ đăng khác."""
    d = _tim_dich(dich_id)
    if d["nen_tang"] != "facebook":
        raise DangLoi("Đăng bài ảnh hiện chỉ hỗ trợ Facebook.")
    tep = [Path(p) for p in anh]
    if not tep or not all(p.is_file() for p in tep):
        raise DangLoi("Không còn file ảnh của bài trên máy (có thể đã bị xoá).")
    buoc = buoc or (lambda _s: None)
    giu = giu if giu is not None else {}
    canh = None
    try:
        with _khoa_trinh_duyet["facebook"]:
            _can_dang_nhap("facebook")
            with _CuaSoGiu("facebook") as cs:
                giu["cs"] = cs

                def het_gio() -> None:
                    giu["het_gio"] = True
                    cs.dong_cuong_buc()

                canh = threading.Timer(BAI_HAN_TOI_DA + TOI_DA_THEM, het_gio)       # phòng một lời gọi nào đó treo hẳn
                canh.daemon = True
                canh.start()
                return _dang_bai_facebook(cs, d, tep, noi_dung, buoc, chay_thu, chup_thu)
    except (DangLoi, DangChayThu):
        raise
    except Exception as e:
        if giu.get("het_gio"):
            raise DangLoi(f"Quá thời gian chờ ({(BAI_HAN_TOI_DA + TOI_DA_THEM) // 60} phút), đã đóng cửa sổ trình duyệt.") from e
        raise
    finally:
        if canh is not None:
            canh.cancel()


# ---------------------------------------------------------------- nội dung và dấu đăng
def _cat(chu: str, gioi_han: int) -> str:
    """Cắt `chu` về `gioi_han` ký tự nhưng GIỮ đoạn hashtag ở cuối (đoạn cuối chỉ gồm các từ bắt đầu bằng #): cắt phần mô tả trước."""
    if len(chu) <= gioi_han:
        return chu
    phan = chu.rsplit("\n\n", 1)
    if len(phan) == 2 and phan[1].split() and all(w.startswith("#") for w in phan[1].split()):
        con = gioi_han - len(phan[1]) - 2
        if con > 0:
            return phan[0][:con].rstrip() + "\n\n" + phan[1]
    return chu[:gioi_han]


def _voi_hashtag(mo_ta: str, tags: list) -> str:
    """Mô tả kèm hashtag ở đoạn cuối (`#a #b`); không có hashtag thì giữ nguyên."""
    dong = " ".join("#" + t for t in tags)
    return f"{mo_ta}\n\n{dong}".strip() if dong else mo_ta


def _hashtag_cua(muc: dict) -> list:
    """Hashtag đã lưu ở thành phẩm (AI gợi ý ở bước "Viết lại tên, mô tả và hashtag" của quy trình). Bước đăng KHÔNG gọi AI (20/11/2026, người dùng:
    "bước đăng thành phẩm chỉ có đăng video thôi, không làm gì liên quan đến AI"): chưa có hashtag thì đăng không có hashtag."""
    tags = muc.get("hashtags")
    return dich.clean_hashtags(tags) if isinstance(tags, list) else []


def _noi_dung(muc: dict) -> tuple:
    """(tiêu đề, mô tả) của thành phẩm; mô tả ưu tiên bản đã dịch của thành phẩm, không có thì của video gốc."""
    goc = (muc.get("product") or {}).get("source_id")
    nguon = (lib.get_item(goc) if goc else None) or muc
    tieu_de = re.sub(r"[<>]", "", (muc.get("title") or nguon.get("title") or "Video")).strip() or "Video"
    mo_ta = re.sub(r"[<>]", "", (muc.get("description") or nguon.get("description") or "")).strip()
    if not re.search(r"[^\W_]", mo_ta):              # mô tả không có chữ cái / chữ số nào ("-", "...") là rác: thành phẩm của quy trình "AI Short Videos"
        mo_ta = ""                                  # có mô tả "-" nên bài lên "<tiêu đề> -" (TikTok còn mất tiêu đề, chỉ còn "-"; 04 và 05/12/2026)
    # Chốt chặn cuối (16/12/2026): tên / mô tả còn từ nhạy cảm với người xem dưới 18 tuổi (thành phẩm làm trước khi có lọc, dịch thường dự phòng)
    # thì máy thay bằng từ nhẹ hơn hoặc bỏ; KHÔNG gọi AI ở bước đăng.
    tieu_de = loc_nhay_cam.lam_sach(tieu_de) or tieu_de
    return tieu_de, loc_nhay_cam.lam_sach(mo_ta, giu_dong=True)


def _ghi_dau(ma_muc: str, nen_tang_yc: list, dich_id: str, nen_tang: str, link: str | None = None, loi: str | None = None,
             giu_loi: bool = True, muc_tieu: dict | None = None, anh_bia: str | None = None, ds_phat: dict | None = None, yt_hien_thi: str | None = None) -> None:
    """Gộp kết quả một nơi đăng vào dấu `publish` của mục: published khi mọi nền tảng đã yêu cầu có link, partial khi mới một phần.
    Các nền tảng đăng ĐỘC LẬP: một nền tảng lỗi không ảnh hưởng nền tảng kia. Lỗi của nền tảng chưa đăng được (ghi kèm tên nền tảng) được
    GIỮ khi nền tảng khác đăng xong sau đó, nên dấu vẫn là `error` (để Kho hiện nút thử lại) cho tới khi mọi nền tảng đã có link.
    `giu_loi=False` (xếp hàng đăng lại) bỏ lỗi cũ. `dang_do` (tiến độ từng nền tảng, xem _ghi_dang_do) được giữ; nền tảng đã có link thì bỏ.
    `muc_tieu` ({nền tảng: mã nơi đăng}) là nơi đăng ĐÃ ĐỊNH của video: truyền thì ghi đè từng nền tảng được nêu, không truyền thì giữ nguyên
    bản cũ (mọi lần ghi dấu sau đó, kể cả khi lỗi, không được làm mất nó vì nút "Đăng lại" dựa vào đây để về đúng kênh).
    `anh_bia`: mã kết quả ảnh bìa của lần đăng thành công này (`ket_qua_anh_bia`), lưu ở `dang[nền tảng].anh_bia`.
    `ds_phat`: kết quả bước danh sách phát YouTube của lần đăng thành công này (`_ket_qua_ds_phat`), lưu ở `dang[nền tảng].ds_phat` (29/11/2026: Lưu ý
    của việc đăng chỉ nằm trong bộ nhớ, server nạp lại là mất, nên lỗi danh sách phát 28/11/2026 không còn gì để đối chiếu).
    `yt_hien_thi`: chế độ hiển thị YouTube đã chọn ("cong_khai" | "rieng_tu"), giữ ở `publish.yt_hien_thi` cho lần đăng lại; không truyền thì giữ bản cũ. Bài
    YouTube lên Riêng tư mang `dang.youtube.hien_thi` = "rieng_tu" (bài công khai không có khoá này)."""
    with _dau_lock:
        muc = lib.get_item(ma_muc)
        if not muc:
            return
        cu = muc.get("publish") if isinstance(muc.get("publish"), dict) and muc["publish"].get("via") == "browser" else {}
        dang = {k: {x: (v or {}).get(x) for x in ("link", "anh_bia", "ds_phat", "hien_thi") if (v or {}).get(x) or x == "link"} for k, v in ((cu or {}).get("dang") or {}).items()}
        if link is not None:
            # người dùng thêm link cho bài đã có (không truyền chế độ): giữ chế độ của bài đó; bài mới ghi nhận thì theo chế độ đã chọn lúc xếp hàng
            kieu_yt = yt_hien_thi or (dang["youtube"].get("hien_thi") if "youtube" in dang else (cu or {}).get("yt_hien_thi"))
            dang[nen_tang] = {"link": link or None, **({"anh_bia": anh_bia} if anh_bia else {}), **({"ds_phat": ds_phat} if ds_phat else {}),
                              **({"hien_thi": "rieng_tu"} if nen_tang == "youtube" and kieu_yt == "rieng_tu" else {})}
        dang_do = {k: dict(v) for k, v in ((cu or {}).get("dang_do") or {}).items() if k not in dang}     # có bài rồi thì hết chuyện "chưa chắc"
        targets = list(dict.fromkeys([*((cu or {}).get("targets") or []), *nen_tang_yc]))
        chua_dang = [t for t in targets if t not in dang]
        if loi:
            loi_ghi = f"{NEN_TANG[nen_tang]['ten']}: {loi}"
        else:
            loi_ghi = ((cu or {}).get("error") or None) if (giu_loi and chua_dang) else None
        if loi_ghi:
            trang = "error"
        elif not chua_dang:
            trang = "published"
        else:
            trang = "partial" if dang else "sent"
        lib.set_publish(ma_muc, {"status": trang, "page": dich_id, "targets": targets, "dang": dang, "error": loi_ghi, "via": "browser",
                                 "sent_at": (cu or {}).get("sent_at"), "dang_do": dang_do, "yt_hien_thi": yt_hien_thi or (cu or {}).get("yt_hien_thi"),
                                 "muc_tieu": {**((cu or {}).get("muc_tieu") or {}), **(muc_tieu or {})}})


def yt_da_cong_khai(ma_muc: str) -> None:
    """Bài YouTube đăng Riêng tư nay xem được công khai (người dùng đổi trên YouTube, `kiem_bai_dang` thấy): bỏ dấu Riêng tư để các bước sau (bình luận link,
    đo lượt xem, "Video có liên quan") coi nó như bài công khai."""
    with _dau_lock:
        cu = (lib.get_item(ma_muc) or {}).get("publish")
        yt = ((cu or {}).get("dang") or {}).get("youtube") if isinstance(cu, dict) else None
        if isinstance(yt, dict) and yt.get("hien_thi"):
            lib.set_publish(ma_muc, {**cu, "dang": {**cu["dang"], "youtube": {k: v for k, v in yt.items() if k != "hien_thi"}}})


def _ket_qua_ds_phat(ds: dict | None) -> dict | None:
    """Phần đáng lưu của bước danh sách phát YouTube (`_chon_danh_sach_phat_youtube`): tên và kết quả ('co' đã có sẵn, 'moi' vừa tạo), hoặc lỗi kèm chẩn đoán
    giao diện lúc hỏng. None khi video không thuộc series nào (không có bước này)."""
    if not ds:
        return None
    ra = {"ten": ds.get("ten"), "ket_qua": ds.get("ket_qua")}
    if ds.get("loi"):
        ra.update(loi=ds["loi"], chan_doan=ds.get("chan_doan_loi") or "")
    return ra


def _dang_do_cua(ma_muc: str, nen_tang: str) -> dict:
    """Tiến độ đã ghi của một nền tảng ({dich, da_bam, thu}); rỗng nếu chưa có."""
    cu = (lib.get_item(ma_muc) or {}).get("publish")
    if not isinstance(cu, dict) or cu.get("via") != "browser":
        return {}
    return dict((cu.get("dang_do") or {}).get(nen_tang) or {})


def _ghi_dang_do(ma_muc: str, nen_tang: str, **cap_nhat) -> None:
    """Ghi tiến độ đăng của MỘT nền tảng vào dấu `publish` (bền qua khởi động lại): `da_bam` (đã bấm nút Đăng cuối), `thu` (số lần đã bắt đầu
    đăng), `dich` (nơi đăng đang dùng). Chỉ ghi khi mục đã có dấu đăng bằng trình duyệt (xep_hang ghi dấu trước khi xếp việc)."""
    with _dau_lock:
        cu = (lib.get_item(ma_muc) or {}).get("publish")
        if not isinstance(cu, dict) or cu.get("via") != "browser":
            return
        do = {k: dict(v) for k, v in (cu.get("dang_do") or {}).items()}
        do[nen_tang] = {**do.get(nen_tang, {}), **cap_nhat}
        lib.set_publish(ma_muc, {**cu, "dang_do": do})


def _ghi_dang_do_khong_khoa(ma_muc: str, nen_tang: str, **cap_nhat) -> None:
    """Như `_ghi_dang_do` nhưng cho người gọi ĐANG giữ `_dau_lock` (thuc_day)."""
    cu = (lib.get_item(ma_muc) or {}).get("publish")
    if not isinstance(cu, dict) or cu.get("via") != "browser":
        return
    do = {k: dict(v) for k, v in (cu.get("dang_do") or {}).items()}
    do[nen_tang] = {**do.get(nen_tang, {}), **cap_nhat}
    lib.set_publish(ma_muc, {**cu, "dang_do": do})


def loi_an_toan(pub: dict | None) -> bool:
    """Dấu đăng bằng trình duyệt đang lỗi nhưng CHẮC CHẮN chưa có bài ở mọi nơi còn thiếu (bộ đăng chưa bấm nút Đăng cuối) và còn lượt thử:
    đăng lại tự động không thể đăng trùng. Nơi chưa có ghi nhận tiến độ (dấu cũ) hoặc đã bấm Đăng thì KHÔNG an toàn: bộ đăng có lúc báo lỗi
    dù bài đã lên, người dùng phải kiểm tra (Kho: "Đã lên rồi" hoặc "Đăng lại")."""
    if not isinstance(pub, dict) or pub.get("via") != "browser":
        return False
    thieu = [t for t in (pub.get("targets") or []) if t not in (pub.get("dang") or {})]
    do = pub.get("dang_do") or {}
    return bool(thieu) and all(t in do and not do[t].get("da_bam") and (do[t].get("thu") or 0) <= THU_LAI_TOI_DA for t in thieu)


# ---------------------------------------------------------------- hàng đợi
def _viec_moi(ma_muc: str, dich: dict) -> dict:
    v = {"id": tao_ma_moi(), "ma_muc": ma_muc, "dich_id": dich["id"], "nen_tang": dich["nen_tang"], "ten": dich["ten"],
         "trang_thai": "queued", "buoc": "Đang chờ tới lượt", "link": None, "loi": None, "luc": time.time()}
    with _viec_lock:
        _viec.append(v)
        del _viec[:-LICH_SU_TOI_DA]
    return v


def _dung_cuong_buc(v: dict, giu: dict, ly_do: str) -> None:
    """Dừng một việc đang chạy từ luồng khác (đồng hồ canh hết hạn, hoặc người dùng bấm Dừng): ghi lý do rồi đóng trình duyệt của việc.
    Bộ đăng gặp lỗi kết nối và dừng; `_chay_viec` thay lỗi kết nối đó bằng thông báo đúng lý do. `ly_do`: "het_gio" | "thu_cong"."""
    v["dung"] = ly_do
    dong = getattr(giu.get("cs"), "dong_cuong_buc", None)
    if dong is not None:
        dong()


def _canh_het_gio(v: dict, giu: dict) -> None:
    """Đồng hồ canh hết hạn danh nghĩa: nếu trang còn tiến triển (`han_canh_den` được đẩy lên) thì canh tiếp tới mốc mới, nếu không mới đóng trình duyệt."""
    con = (v.get("han_canh_den") or 0) - time.time()
    if con > 0 and not v.get("dung"):
        t = threading.Timer(con, _canh_het_gio, args=(v, giu))
        t.daemon = True
        giu["canh"] = t
        t.start()
        return
    _dung_cuong_buc(v, giu, "het_gio")


def _loi_khi_dung(v: dict) -> str:
    buoc = v.get("buoc") or "?"
    if v.get("dung") == "thu_cong":
        return f"Bạn đã dừng việc này khi nó đang ở bước: {buoc}."
    phut = int((time.time() - (v.get("bat_dau") or time.time())) / 60)
    return f"Quá thời gian chờ (đã chạy {phut} phút), đã đóng trình duyệt. Việc kẹt ở bước: {buoc}."


def _chay_viec(job: dict) -> None:
    v, ma_muc, dich = job["viec"], job["ma_muc"], job["dich"]
    nt = dich["nen_tang"]
    chay_thu = bool(job.get("chay_thu"))
    v.update(trang_thai="running", buoc="Đang mở trình duyệt...", bat_dau=time.time(), cap_nhat=time.time())
    giu: dict = {}                                            # cửa sổ trình duyệt của việc này, để đồng hồ canh và nút Dừng đóng được
    _cua_so_viec[v["id"]] = giu
    canh = None
    link, loi, muc = None, None, None
    try:
        muc = lib.get_item(ma_muc)
        if not muc:
            raise DangLoi("Không tìm thấy video trong Kho (có thể đã bị xoá).")
        duong_dan, duoi = lib.source_path(ma_muc)
        tep = Path(duong_dan)
        if not tep.is_file():
            raise DangLoi("Không còn file video trong Kho.")
        tieu_de, mo_ta = _noi_dung(muc)
        mo_ta = _voi_hashtag(mo_ta, _hashtag_cua(muc))
        kieu_yt = job.get("yt_hien_thi") if nt == "youtube" else None
        hien_thi = HIEN_THI.get(kieu_yt or HIEN_THI_MAC_DINH, "PUBLIC")
        def buoc(s: str) -> None:
            v.update(buoc=s, cap_nhat=time.time())
            kq_bia = ket_qua_anh_bia(s)
            if kq_bia:
                v["anh_bia"] = kq_bia                              # kết quả ảnh bìa: ghi vào dấu đăng và nơi đăng khi xong (`_ghi_dau`, `_ghi_anh_bia_dich`)
            if s.startswith("Lưu ý"):                              # điều người dùng cần biết dù việc đăng thành công (vd. nền tảng không có nhãn AI)
                # GIỮ mọi câu (28/11/2026: câu về "Video có liên quan" của Shorts bị câu về danh sách phát đè mất, người dùng không biết bước đó ra sao)
                v["luu_y"] = s if not v.get("luu_y") else (v["luu_y"] if s in v["luu_y"] else f"{v['luu_y']} {s}")
            elif s.startswith(BUOC_DA_BAM) and not chay_thu and not v.get("da_bam"):
                v["da_bam"] = True                                 # điểm không quay lại: từ đây bài có thể đã lên dù việc báo lỗi, ghi bền để biết cả sau khi khởi động lại
                try:
                    _ghi_dang_do(ma_muc, nt, da_bam=True)
                except Exception:
                    pass

        la_shorts = lib.la_shorts(muc)                             # bản Shorts cắt từ thành phẩm dài: YouTube không cho ảnh bìa riêng, gắn "Video có liên quan"
        bia = None
        if job.get("anh_bia_goc") and not la_shorts:              # việc đăng chọn ảnh bìa GỐC của video gốc (đè ảnh bìa riêng của thành phẩm)
            bia, ly_do = anh_bia_goc_dang(muc)
            if not bia:
                buoc(LUU_Y_KHONG_CO_ANH_BIA_GOC.format(ly_do=ly_do))
        elif job.get("anh_bia") and not la_shorts:
            bia = lib._thumb_vi_path(muc)                          # ảnh bìa riêng của thành phẩm (chỉ khi quy trình bật và ảnh còn file)
            if not bia:
                buoc(LUU_Y_KHONG_CO_ANH_BIA)
        lien_quan = None
        if la_shorts and nt == "youtube":
            try:
                from backend.tu_dong_hoa.services import kiem_bai_dang     # nhập muộn: kiem_bai_dang nhập lại module này
                dai = video_dai_cua_shorts(muc)
                lien_quan = None if dai.get("rieng_tu") else kiem_bai_dang.ma_youtube(dai.get("link"))      # video dài Riêng tư: người xem Shorts bấm vào không xem được
            except Exception:
                lien_quan = None

        nn = None                                                  # ngôn ngữ nói của thành phẩm (chỉ YouTube, khi biết chắc): "Ngôn ngữ video" ở trang Chi tiết
        if nt == "youtube":
            try:
                nn = ngon_ngu_video(muc)
            except Exception:
                nn = None
        ds_phat = None                                             # danh sách phát YouTube theo series (chỉ khi bật `DANH_SACH_PHAT_YOUTUBE` và video thuộc series)
        # chạy thử luôn kiểm bước này (không tạo gì) để người dùng thấy trước khi bật thật; Shorts thì bỏ qua (video dài vẫn gắn), trừ khi `YT_DS_PHAT_SHORTS`
        if nt == "youtube" and (YT_DS_PHAT_BAT or chay_thu) and (YT_DS_PHAT_SHORTS or not la_youtube_shorts(muc)):
            try:
                cd = chuoi_phan.ten_danh_sach_phat(muc)
            except Exception:                                      # bảng series hỏng không được chặn việc đăng
                cd = None
            if cd:
                try:                                               # series đã từng có danh sách phát trên nơi đăng này: không thấy thì không tạo lại (chống trùng),
                    ten_da_co = chuoi_phan.ten_ds_phat(cd["chuoi_id"], dich["id"])     # và tìm ĐÚNG tên đã tạo dù series đổi tên sau đó (08/12/2026)
                except Exception:
                    ten_da_co = None
                ds_phat = {"ten": ten_da_co or cd["ten"], "chuoi_id": cd["chuoi_id"], "ket_qua": None, "da_tao": ten_da_co is not None}

        if not chay_thu:                                           # đếm lượt thử và nhớ nơi đăng; đặt lại cờ "đã bấm Đăng" của lần trước
            try:
                _ghi_dang_do(ma_muc, nt, dich=dich["id"], da_bam=False, thu=(_dang_do_cua(ma_muc, nt).get("thu") or 0) + 1)
            except Exception:
                pass
        with _khoa_trinh_duyet[nt]:
            _can_dang_nhap(nt)
            with _CuaSoGiu(nt) as cs:
                giu["cs"] = cs
                # Còn tiến triển (upload video dài) thì đồng hồ canh được gia hạn, xem _canh_het_gio / _GiaHan
                try:                                               # chi tiết phụ: không để nó làm hỏng việc đăng (cửa sổ giả trong test không gán được)
                    cs.khi_co_tien_do = lambda: v.__setitem__("han_canh_den", time.time() + TAI_LEN_DUNG_YEN + TOI_DA_THEM)
                except AttributeError:
                    pass
                canh = threading.Timer(_han_tai_len(tep) + TOI_DA_THEM, _canh_het_gio, args=(v, giu))
                canh.daemon = True
                canh.start()
                giu["canh"] = canh
                if v.get("dung"):                                  # đã bấm Dừng trong lúc trình duyệt đang mở
                    raise DangLoi("Việc đã bị dừng.")
                # `anh_bia` và `danh_sach_phat` chỉ truyền khi có: hàm đăng cũ (và hàm giả trong test) không cần biết các tham số này
                them = {**({"anh_bia": bia} if bia else {}), **({"danh_sach_phat": ds_phat} if ds_phat else {}), **({"ngon_ngu": nn} if nn else {}),
                        **({"video_lien_quan": lien_quan} if lien_quan else {})}
                link = _DANG[nt](cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, bool(job.get("nhan_ai")), **them)
    except DangChayThu as e:
        v.update(trang_thai="done", buoc=f"Chạy thử xong, CHƯA đăng. {e}" + (f" {v['luu_y']}" if v.get("luu_y") else ""))
        return                                                # chạy thử không ghi dấu đăng và không báo công đoạn của quy trình
    except (DangLoi, chat_web.WebChatError) as e:
        loi = str(e)[:LOI_TOI_DA]
    except Exception as e:
        ten_loi = type(e).__name__
        if "ConnectionClosed" in ten_loi:
            buoc_hien_tai = v.get("buoc") or "chưa rõ"
            loi = f"Trình duyệt bị đóng giữa chừng (mất kết nối ở bước: {buoc_hien_tai}). Hãy bấm 'Đăng lại' và giữ cửa sổ trình duyệt."
        else:
            loi = f"Lỗi khi đăng ({ten_loi}): {str(e)[:200]}"
    finally:
        if canh is not None:
            (giu.get("canh") or canh).cancel()
        _cua_so_viec.pop(v["id"], None)
    if v.get("dung") and loi:                                 # bị đóng trình duyệt giữa chừng: lỗi kết nối chỉ là hệ quả, nêu đúng lý do
        loi = _loi_khi_dung(v)
    if loi and v.get("da_bam") and not chay_thu:
        ten = NEN_TANG[nt]["ten"]
        loi = loi[:170] + f" Lúc đó đã bấm Đăng nên chưa chắc bài đã lên {ten}: kiểm tra trên {ten} trước khi đăng lại."
    if chay_thu:
        if loi:
            v.update(trang_thai="error", buoc="Lỗi", loi=loi)
        else:
            v.update(trang_thai="done", buoc="Đã đăng", link=link or None)
        return
    if ds_phat and (ds_phat.get("ket_qua") == "moi" or (ds_phat.get("ket_qua") == "co" and not loi)):
        try:                                                  # nhớ series này đã có danh sách phát trên nơi đăng này: hiển thị, và chặn tạo trùng lần sau (đã tạo thì ghi cả khi đăng lỗi)
            chuoi_phan.ghi_ds_phat(ds_phat["chuoi_id"], dich["id"], ds_phat["ten"])
        except Exception:
            pass
    try:
        _ghi_dau(ma_muc, job["nen_tang_yc"], dich["id"], nt, link=link if not loi else None, loi=loi, anh_bia=v.get("anh_bia"),
                 ds_phat=_ket_qua_ds_phat(ds_phat), yt_hien_thi=job.get("yt_hien_thi") if nt == "youtube" else None)
    except Exception:
        pass                                                  # dấu chỉ để hiển thị, không được làm chết luồng đăng
    if not loi and v.get("anh_bia") and not lib.la_shorts(muc or {}):
        try:
            _ghi_anh_bia_dich(dich["id"], v["anh_bia"], (muc or {}).get("duration"))
        except Exception:
            pass
    # Trạng thái cuối đặt SAU khi ghi dấu: việc còn "chạy" tới lúc đó nên thuc_day không nhầm dấu chưa kịp ghi là việc bị mất
    if loi:
        v.update(trang_thai="error", buoc="Lỗi", loi=loi)
    else:
        v.update(trang_thai="done", buoc=("Đã đăng (Riêng tư)" if nt == "youtube" and job.get("yt_hien_thi") == "rieng_tu" else "Đã đăng") + (f". {v['luu_y']}" if v.get("luu_y") else ""),
                 link=link or None)
    cb = job.get("khi_xong")
    if cb:
        try:
            cb(not loi, loi)
        except Exception:
            pass


def _vong_lap() -> None:
    while True:
        job = _hang.get()
        if job["viec"].get("huy"):                            # đã huỷ khi còn chờ tới lượt (dung_viec)
            continue
        try:
            _chay_viec(job)
        except Exception:
            pass                                              # luồng nền không được chết vì một lỗi bất ngờ


def _bat_luong_nen() -> None:
    global _luong_nen
    with _viec_lock:
        if _luong_nen is not None and _luong_nen.is_alive():
            return
        _luong_nen = threading.Thread(target=_vong_lap, daemon=True, name="dang-trinh-duyet")
        _luong_nen.start()


def dang_cho_muc(ma_muc: str) -> bool:
    """Thành phẩm này còn việc đăng đang chờ tới lượt hoặc đang chạy không (`xep_hang` chỉ chống đăng trùng khi nền tảng đã có link,
    chưa chống việc đang xếp hàng, nên bên gọi lại phải hỏi trước)."""
    with _viec_lock:
        return any(v["ma_muc"] == ma_muc and v["trang_thai"] in ("queued", "running") for v in _viec)


def co_anh_bia(ma_muc: str) -> bool:
    """Thành phẩm có ảnh bìa riêng còn file (ô `thumb_vi`)? Nút đăng tay dùng để quyết định có đặt ảnh bìa không, khỏi ghi "Lưu ý" thừa với video chưa có ảnh."""
    muc = lib.get_item(ma_muc)
    return bool(muc and lib._thumb_vi_path(muc))


# Ảnh bìa GỐC khi đăng (11/12/2026, người dùng: "thêm mode dùng nguyên ảnh bìa gốc, nhưng chuyển phần này sang phần đăng"): đúng ảnh nền tảng nguồn đã đăng, lưu
# lúc lấy video vào Kho (`thumb_rel` của video gốc), KHÔNG qua AI. File trong Kho đặt đuôi .jpg nhưng nội dung là bytes gốc của nền tảng (YouTube hay trả WebP), và
# video không lấy được ảnh bìa thì là khung hình rộng 480px; YouTube chỉ nhận JPEG/PNG, rộng tối thiểu 640px, dưới 2 MB: nên luôn đổi thành một bản JPEG để đăng.
ANH_BIA_GOC_DIR = THU_MUC_DU_LIEU / "dang" / "anh-bia-goc"
ANH_BIA_GOC_CANH_DAI = 1280            # ảnh có cạnh dài nhỏ hơn mức này được phóng lên (ảnh dọc 720x1280 vẫn rộng hơn 640px)
ANH_BIA_GOC_TOI_DA = 1_900_000         # byte, dưới giới hạn 2 MB của YouTube (cùng mức với `anh_bia_moi.DUNG_LUONG_TOI_DA`)
ANH_BIA_GOC_GIU = 7 * 86400            # giây: bản đăng cũ hơn từng này thì xoá khi chuẩn bị bản mới


def anh_bia_goc_dang(muc: dict) -> tuple:
    """(đường dẫn JPEG để đặt làm ảnh bìa, "") hoặc (None, lý do). Ảnh lấy từ VIDEO GỐC của thành phẩm (`product.source_id`; mục không phải thành phẩm thì chính
    nó), bản JPEG để đăng nằm ở `ANH_BIA_GOC_DIR/<mã video gốc>.jpg` và được dùng lại khi mới hơn ảnh gốc (đăng nhiều nơi không đổi lại, và không ghi đè tệp mà
    cửa sổ YouTube còn giữ trong lúc tải lên). Không bao giờ ném lỗi: ảnh bìa là phần phụ, bài vẫn đăng."""
    ma_goc = (muc.get("product") or {}).get("source_id") or muc.get("id")
    nguon = lib.get_item(ma_goc) if ma_goc and ma_goc != muc.get("id") else muc
    if not nguon:
        return None, "không còn video gốc trong Kho"
    goc = lib._thumb_path(nguon)
    if goc is None:
        return None, "video gốc không có ảnh bìa trong Kho"
    dich = ANH_BIA_GOC_DIR / f"{re.sub(r'[^0-9A-Za-z_-]', '_', str(ma_goc))}.jpg"
    try:
        if dich.is_file() and dich.stat().st_mtime >= goc.stat().st_mtime and dich.stat().st_size <= ANH_BIA_GOC_TOI_DA:
            return dich, ""
        from PIL import Image, ImageOps
        with Image.open(goc) as a:
            img = ImageOps.exif_transpose(a).convert("RGB")
        if max(img.size) < ANH_BIA_GOC_CANH_DAI:
            k = ANH_BIA_GOC_CANH_DAI / max(img.size)
            img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
        ANH_BIA_GOC_DIR.mkdir(parents=True, exist_ok=True)
        han = time.time() - ANH_BIA_GOC_GIU
        for cu in ANH_BIA_GOC_DIR.glob("*.jpg"):
            try:
                if cu != dich and cu.stat().st_mtime < han:
                    cu.unlink()
            except OSError:
                pass
        for canh in (None, 1920, 1280):                            # giảm chất lượng trước, vẫn quá thì thu nhỏ rồi giảm tiếp
            if canh:
                img.thumbnail((canh, canh))
            for chat_luong in (92, 85, 78, 70, 60):
                img.save(dich, "JPEG", quality=chat_luong, optimize=True)
                if dich.stat().st_size <= ANH_BIA_GOC_TOI_DA:
                    return dich, ""
        dich.unlink(missing_ok=True)
        return None, "ảnh bìa gốc vẫn lớn hơn 2 MB dù đã giảm chất lượng"
    except Exception as e:
        return None, f"không đọc được ảnh bìa gốc: {str(e)[:80]}"


def xep_hang(ma_muc: str, dich_ids: list, force: bool = False, khi_xong=None, chay_thu: bool = False, nhan_ai: bool = False, anh_bia: bool = False,
             anh_bia_goc: bool = False, yt_hien_thi: str | None = None) -> list:
    """Xếp hàng đăng một thành phẩm lên các nơi đăng đã lưu. Trả danh sách việc đã xếp (bỏ qua nơi đã có link, trừ `force`).
    `khi_xong(ok, loi)` được gọi sau mỗi việc (quy trình dùng để ghi công đoạn).
    `nhan_ai`: khai báo video là nội dung do AI tạo bằng nhãn của từng nền tảng; không bật được nhãn thì việc đăng báo lỗi, KHÔNG đăng thiếu nhãn.
    `anh_bia`: đặt ảnh bìa riêng của thành phẩm (`thumb_vi_rel`) khi đăng; hiện YouTube, TikTok và Facebook Page đặt được (Facebook cá nhân chưa), không đặt được thì ghi "Lưu ý" và VẪN đăng.
    `anh_bia_goc`: đặt nguyên ảnh bìa GỐC của video gốc thay cho ảnh bìa riêng (`anh_bia_goc_dang`); đè `anh_bia`. Bản Shorts không đặt ảnh bìa nào.
    `yt_hien_thi`: chế độ hiển thị trên YouTube (`YT_HIEN_THI_CHON`); không truyền thì theo chế độ đã chọn ở lần xếp hàng trước của video này (đăng lại không đổi
    Riêng tư thành công khai), chưa có thì công khai. Facebook và TikTok luôn công khai.
    `chay_thu`: làm mọi bước tới nút đăng cuối rồi dừng, KHÔNG đăng và KHÔNG ghi dấu đăng (để kiểm tra đăng nhập, bộ chọn, mô tả...)."""
    lib.require_library()
    muc = lib.get_item(ma_muc)
    if not muc:
        raise HTTPException(404, "Không tìm thấy video trong Kho.")
    if muc.get("audio_rel"):
        raise HTTPException(400, "Mục này lưu hình và tiếng riêng, chưa ghép. Chạy quy trình để có video hoàn chỉnh rồi đăng.")
    try:
        _, duoi = lib.source_path(ma_muc)
    except Exception:
        raise HTTPException(404, "Không còn file video trong Kho.")
    if duoi.lower() not in DUOI_CHAP_NHAN:
        raise HTTPException(400, f"Chỉ đăng được mp4, mov, m4v (video này là .{duoi}).")
    dich = [_tim_dich(i) for i in dict.fromkeys(dich_ids or [])]
    if not dich:
        raise HTTPException(400, "Chưa chọn nơi đăng.")
    if len({d["nen_tang"] for d in dich}) != len(dich):
        raise HTTPException(400, "Mỗi nền tảng chỉ chọn một nơi đăng cho mỗi video.")
    dich.sort(key=lambda d: thu_tu_dang(d["nen_tang"]))      # TikTok trước, rồi YouTube, rồi Facebook (sắp ổn định); hàng đợi chạy đúng thứ tự này, dấu `targets` cũng ghi theo thứ tự này
    for d in dich:
        _can_dang_nhap_http(d["nen_tang"])
    cu = muc.get("publish") if isinstance(muc.get("publish"), dict) else None
    if not chay_thu and cu and cu.get("via") != "browser" and cu.get("status") in ("sent", "partial", "published") and not force:
        raise HTTPException(409, "Video này đã gửi sang Studio. Đăng lại bằng trình duyệt sẽ ghi đè dấu đó (gửi với force nếu vẫn muốn).")
    da_co = ((cu or {}).get("dang") or {}) if cu and cu.get("via") == "browser" else {}
    kieu_yt = next((k for k in (yt_hien_thi, (cu or {}).get("yt_hien_thi"), HIEN_THI_MAC_DINH) if k in YT_HIEN_THI_CHON), None)
    with _dau_lock:                                           # ghi dấu và xếp việc là một bước, để thuc_day không thấy dấu "đang đăng" mà chưa có việc
        with _viec_lock:                                      # nền tảng đã có việc thật đang chờ/chạy thì không xếp thêm (sẽ đăng trùng)
            dang_chay = {v["nen_tang"] for v in _viec if v["ma_muc"] == ma_muc and v["trang_thai"] in ("queued", "running") and not v.get("chay_thu")}
        dang_cho = [d for d in dich if chay_thu or ((force or d["nen_tang"] not in da_co) and d["nen_tang"] not in dang_chay)]   # đã đăng lên nền tảng đó rồi thì không đăng trùng
        if not dang_cho:
            return []
        nen_tang_yc = list(dict.fromkeys(d["nen_tang"] for d in dich))
        if not chay_thu:                                      # ghi nơi đăng ĐÃ ĐỊNH của từng nền tảng ngay từ lúc xếp hàng (cả nơi đã có bài: không hại gì)
            _ghi_dau(ma_muc, nen_tang_yc, dang_cho[0]["id"], dang_cho[0]["nen_tang"], giu_loi=False,
                     muc_tieu={d["nen_tang"]: d["id"] for d in dich}, yt_hien_thi=kieu_yt if "youtube" in nen_tang_yc else None)
        _bat_luong_nen()
        viec = []
        for d in dang_cho:
            v = _viec_moi(ma_muc, d)
            v["chay_thu"] = bool(chay_thu)
            if chay_thu:
                v["buoc"] = "Chạy thử: đang chờ tới lượt"
            _hang.put({"viec": v, "ma_muc": ma_muc, "dich": d, "nen_tang_yc": nen_tang_yc, "khi_xong": khi_xong, "chay_thu": chay_thu, "nhan_ai": nhan_ai, "anh_bia": anh_bia,
                       "anh_bia_goc": anh_bia_goc, "yt_hien_thi": kieu_yt if d["nen_tang"] == "youtube" else None})
            viec.append(dict(v))
        return viec


TT_HOSTS_BAI = (*TT_HOSTS, "m.tiktok.com", "vm.tiktok.com", "vt.tiktok.com")       # link bài TikTok người dùng dán (cả link rút gọn của ứng dụng)


def chuan_hoa_link_bai(nen_tang: str, link: str) -> str:
    """Link bài đã đăng người dùng dán ("Đã lên rồi"): rỗng thì rỗng; https, đúng host của nền tảng, không userinfo; YouTube phải là link MỘT video và được
    đưa về `https://youtu.be/<mã>` (để kiểm bài đăng và đo lượt xem dùng được). Sai thì 400. Hàm thuần (28/11/2026: trước đó TikTok bị so với host của
    Facebook nên link TikTok luôn bị từ chối)."""
    link = (link or "").strip()
    if not link:
        return ""
    if nen_tang == "youtube":
        ma = ma_video_youtube(link)
        if not ma:
            raise HTTPException(400, "Link YouTube phải là link của MỘT video (youtu.be/..., youtube.com/watch?v=..., /shorts/...).")
        return f"https://youtu.be/{ma}"
    try:
        u = urlparse(link)
    except ValueError:
        u = None
    hosts = TT_HOSTS_BAI if nen_tang == "tiktok" else FB_HOSTS
    if not u or u.scheme != "https" or (u.hostname or "").lower() not in hosts or u.username or u.password:
        raise HTTPException(400, f"Link không phải của {NEN_TANG[nen_tang]['ten']}.")
    return link[:300]


def danh_dau_da_dang(ma_muc: str, nen_tang: str, link: str = "") -> dict:
    """Đánh dấu thủ công thành phẩm ĐÃ đăng lên một nền tảng (sửa dấu khi bộ đăng báo lỗi nhưng video thực ra đã lên, để lần sau không đăng
    trùng). `link` tuỳ chọn, chỉ nhận link đúng host của nền tảng. Không mở trình duyệt, không đăng gì."""
    lib.require_library()
    if nen_tang not in NEN_TANG:
        raise HTTPException(400, "Nền tảng không được hỗ trợ.")
    if not lib.get_item(ma_muc):
        raise HTTPException(404, "Không tìm thấy video trong Kho.")
    link = chuan_hoa_link_bai(nen_tang, link)
    cu = (lib.get_item(ma_muc) or {}).get("publish")
    yc = list(dict.fromkeys([*((cu or {}).get("targets") or []), nen_tang])) if isinstance(cu, dict) and cu.get("via") == "browser" else [nen_tang]
    _ghi_dau(ma_muc, yc, (cu or {}).get("page") or "", nen_tang, link=link)
    return lib.public_item(lib.get_item(ma_muc))["publish"]


# Kênh THẬT của một bài YouTube đã đăng, hỏi chính YouTube (oEmbed công khai, chỉ đọc, không cần đăng nhập). Dùng cho bài đăng TRƯỚC khi AutoReup ghi nơi đăng
# (`publish.muc_tieu`): chỉ có link bài, không biết đã lên kênh nào, mà người dùng cần xem để biết có đăng nhầm kênh không. Mã video lấy từ link bằng mẫu chặt rồi
# địa chỉ hỏi luôn dựng lại với host cố định, nên link do người dùng/dữ liệu đưa vào không bao giờ làm server gọi tới nơi khác.
_YT_MA_VIDEO = re.compile(r"^[A-Za-z0-9_-]{11}$")
_kenh_bai_nho: dict = {}                    # mã video -> (giây lưu, kết quả); bài đã đăng thì kênh không đổi nên nhớ lâu
KENH_BAI_NHO_GIAY = 24 * 3600


def ma_video_youtube(link: str) -> str | None:
    """Mã video 11 ký tự trong link bài YouTube (youtu.be/ID, /shorts/ID, watch?v=ID, studio.youtube.com/video/ID/...); None nếu không phải."""
    try:
        u = urlparse((link or "").strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if u.scheme != "https" or host not in ("youtu.be", "youtube.com", "www.youtube.com", "m.youtube.com", "studio.youtube.com"):
        return None
    if host == "youtu.be":
        ma = u.path.strip("/").split("/")[0]
    else:
        m = re.match(r"^/(?:shorts|video|embed|live)/([^/?#]+)", u.path)
        ma = m.group(1) if m else (parse_qs(u.query).get("v") or [""])[0]
    return ma if _YT_MA_VIDEO.match(ma or "") else None


def kenh_cua_bai_youtube(link: str) -> dict:
    """{ten, url} của kênh đã đăng bài `link`. 400 nếu không phải link bài YouTube, 404 nếu YouTube không cho xem (bài riêng tư, đã xoá, chưa xử lý xong),
    502 nếu không hỏi được (mạng)."""
    ma = ma_video_youtube(link)
    if not ma:
        raise HTTPException(400, "Không đọc được mã video từ link bài YouTube này.")
    cu = _kenh_bai_nho.get(ma)
    if cu and time.time() - cu[0] < KENH_BAI_NHO_GIAY:
        return dict(cu[1])
    url = "https://www.youtube.com/oembed?format=json&url=" + quote(f"https://www.youtube.com/watch?v={ma}", safe="")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AutoReup"}), timeout=8) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise HTTPException(404 if e.code in (400, 401, 403, 404) else 502, "YouTube không cho xem thông tin bài này (bài riêng tư, đã xoá hoặc chưa xử lý xong).")
    except Exception:
        raise HTTPException(502, "Không hỏi được YouTube (kiểm tra mạng).")
    ten = str((d or {}).get("author_name") or "").strip()[:120]
    kenh = str((d or {}).get("author_url") or "")
    ket_qua = {"ten": ten, "url": kenh[:200] if kenh.startswith("https://www.youtube.com/") else ""}
    if ten:
        _kenh_bai_nho[ma] = (time.time(), ket_qua)
    return dict(ket_qua)


def _can_dang_nhap_http(nen_tang: str) -> None:
    try:
        _can_dang_nhap(nen_tang)
    except DangLoi as e:
        raise HTTPException(409, str(e))


# ---------------------------------------------------------------- xử lý tay và đánh thức khi kẹt
def dung_viec(viec_id: str) -> dict:
    """Xử lý tay khi một việc đăng bị kẹt (nút Dừng/Huỷ ở Kho). Việc ĐANG CHẠY: đóng trình duyệt của nó, việc báo lỗi đúng lý do và hàng đợi chạy
    tiếp (đã bấm Đăng rồi thì dấu ghi "chưa chắc bài đã lên", không tự đăng lại). Việc còn CHỜ tới lượt: gỡ khỏi hàng, đánh dấu lỗi "đã huỷ"."""
    with _viec_lock:
        v = next((x for x in _viec if x["id"] == viec_id), None)
    if v is None:
        raise HTTPException(404, "Không tìm thấy việc đăng (danh sách chỉ giữ các việc gần đây, hoặc AutoReup đã khởi động lại).")
    if v["trang_thai"] == "running":
        _dung_cuong_buc(v, _cua_so_viec.get(viec_id) or {}, "thu_cong")
    elif v["trang_thai"] == "queued":
        loi = "Bạn đã huỷ việc này khi còn chờ tới lượt."
        v.update(huy=True, trang_thai="error", buoc="Đã huỷ", loi=loi)
        if not v.get("chay_thu"):
            _ghi_dau(v["ma_muc"], [v["nen_tang"]], v["dich_id"], v["nen_tang"], loi=loi)
    else:
        raise HTTPException(409, "Việc này đã kết thúc, không còn gì để dừng.")
    return dict(v)


LOI_MAT_TRUOC_BAM = "Việc đăng bị mất giữa chừng (AutoReup khởi động lại hoặc việc bị dừng) trước khi bấm Đăng, nên chưa có bài."


def thuc_day() -> list:
    """Quét thành phẩm đăng bằng trình duyệt còn dấu "đang đăng" (sent/partial) mà KHÔNG còn việc nào chạy: việc đã mất khi AutoReup khởi động
    lại (hàng đợi chỉ nằm trong bộ nhớ). Mỗi nền tảng còn thiếu được ghi lỗi rõ ràng thay vì treo mãi ở "đang đăng":
    - đã bấm Đăng trước khi mất: "chưa chắc bài đã lên" (người dùng kiểm tra, rồi "Đã lên rồi" hoặc "Đăng lại"; không tự đăng lại);
    - chưa bấm Đăng: chắc chắn chưa có bài, `loi_an_toan` cho phép quy trình tự đăng lại ở lần làm nốt kế tiếp.
    `khi_mo_coi` (quy trình đặt) được báo để công đoạn "publish" của video gốc khỏi treo ở `running`. Trả danh sách mã mục đã xử lý."""
    xong = []
    with _dau_lock:
        for muc in lib.list_items():
            cu = muc.get("publish")
            if (not isinstance(cu, dict) or cu.get("via") != "browser" or cu.get("status") not in ("sent", "partial")
                    or muc.get("completed") or dang_cho_muc(muc["id"])):
                continue
            targets = cu.get("targets") or []
            loi_cuoi = None
            for nt in [t for t in targets if t not in (cu.get("dang") or {}) and t in NEN_TANG]:
                ten = NEN_TANG[nt]["ten"]
                if ((cu.get("dang_do") or {}).get(nt) or {}).get("da_bam"):
                    loi = f"AutoReup bị dừng sau khi đã bấm Đăng nên chưa chắc bài đã lên: kiểm tra trên {ten}, lên rồi thì bấm Đã lên rồi, chưa thì bấm Đăng lại."
                else:
                    loi = LOI_MAT_TRUOC_BAM
                _ghi_dau(muc["id"], targets, cu.get("page") or "", nt, loi=loi)
                if loi == LOI_MAT_TRUOC_BAM and (cu.get("dang_do") or {}) and nt not in (cu.get("dang_do") or {}):
                    # dấu CÓ theo dõi tiến độ (nền tảng khác đã được ghi) mà nền tảng này chưa có ghi nhận: việc của nó chưa từng bắt đầu (bộ đăng ghi ngay khi bắt
                    # đầu), chắc chắn chưa có bài: ghi "chưa bấm Đăng" để `loi_an_toan` cho tự đăng lại (28/11/2026). Dấu cũ KHÔNG có tiến độ nào thì vẫn không.
                    _ghi_dang_do_khong_khoa(muc["id"], nt, da_bam=False)
                loi_cuoi = f"{ten}: {loi}"
            if loi_cuoi:
                xong.append(muc["id"])
                if khi_mo_coi:
                    try:
                        khi_mo_coi(muc["id"], loi_cuoi)
                    except Exception:
                        pass
    # Dấu lỗi CŨ của đúng loại này (trước 28/11/2026 chưa ghi tiến độ cho nền tảng chưa kịp bắt đầu nên quy trình không tự đăng lại): bù tiến độ một lần
    with _dau_lock:
        for muc in lib.list_items():
            cu = muc.get("publish")
            if not (isinstance(cu, dict) and cu.get("via") == "browser" and cu.get("status") == "error" and not muc.get("completed")
                    and LOI_MAT_TRUOC_BAM in str(cu.get("error") or "")):
                continue
            if not (cu.get("dang_do") or {}):                    # dấu cũ không theo dõi tiến độ: không biết đã bấm Đăng chưa, giữ nguyên (không tự đăng lại)
                continue
            for nt in [t for t in cu.get("targets") or [] if t not in (cu.get("dang") or {}) and t not in (cu.get("dang_do") or {}) and t in NEN_TANG]:
                if f"{NEN_TANG[nt]['ten']}: {LOI_MAT_TRUOC_BAM}" in str(cu.get("error") or ""):
                    _ghi_dang_do_khong_khoa(muc["id"], nt, da_bam=False)
    return xong


def _don_trinh_duyet_mo_coi() -> int:
    """Windows: đóng các cửa sổ Edge/Chrome do bộ đăng mở (có cổng gỡ lỗi, hồ sơ `login/dang-*`) còn sót sau khi AutoReup bị tắt hoặc khởi động lại
    giữa việc đăng (server `--reload` làm vậy mỗi lần sửa file Python). Chúng giữ khoá hồ sơ nên lần đăng sau báo "Trình duyệt thoát ngay khi mở".
    Chỉ gọi lúc khởi động, khi chắc chắn chưa có việc nào chạy. Không đụng cửa sổ đăng nhập (không có cổng gỡ lỗi) hay trình duyệt của người dùng.
    Trả số tiến trình đã đóng. Hệ khác Windows: bỏ qua (chưa kiểm chứng)."""
    if os.name != "nt" or os.environ.get("DANG_DON_MO_COI", "1") == "0":
        return 0
    ps = ("$g=$env:AR_DANG_HO_SO; $n=0;"
          "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') -and $_.CommandLine"
          " -and $_.CommandLine.Contains('--remote-debugging-port') -and $_.CommandLine.Contains($g) } |"
          " ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; Write-Output $n")
    goc_ho_so = str(PROFILE_ROOT).rstrip("\\") + "\\dang-"                  # đầu đường dẫn mọi hồ sơ đăng, khớp `--user-data-dir=` lúc mở
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True, timeout=30,
                       env={**os.environ, "AR_DANG_HO_SO": goc_ho_so}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        return int((r.stdout or "0").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return 0


def start_thuc_day() -> None:
    """Luồng nền (khởi động trong `lifespan`): lúc khởi động đóng trình duyệt đăng bị sót rồi quét việc đăng bị mất, sau đó quét lại mỗi
    `THUC_DAY_NHIP` giây. Tắt bằng DANG_THUC_DAY=0."""
    if os.environ.get("DANG_THUC_DAY", "1") == "0":
        return

    def vong() -> None:
        time.sleep(3)                                         # để lifespan khởi động xong; quy trình chưa kịp xếp việc đăng nào
        try:
            _don_trinh_duyet_mo_coi()
        except Exception:
            pass
        while True:
            try:
                thuc_day()
            except Exception:
                pass                                          # luồng nền không được chết vì một lỗi bất ngờ
            time.sleep(THUC_DAY_NHIP)

    threading.Thread(target=vong, daemon=True, name="dang-thuc-day").start()
