"""Lượt xem sau khi đăng, theo từng quy trình (28/11/2026, người dùng đồng ý mục 4 của kế hoạch nâng cấp: "đã có 244 bài đăng nhưng chưa biết quy trình
nào kéo được lượt xem").

SỔ BÀI ĐÃ ĐĂNG: thành phẩm bị dọn sau 1 ngày Hoàn thành (`kho.clean_completed` xoá luôn hồ sơ thành phẩm và link bài), nên `ghi_so` chép (mã thành phẩm,
tiêu đề, quy trình, link / nơi đăng từng nền tảng) vào `FILE` mỗi `NHIP_SO` giây, từ dấu `publish.dang` (nền tảng có mặt ở đó = đã đăng thành công;
Facebook có thể không có link). Bài được theo dõi `GIU_NGAY` ngày kể từ lúc vào sổ.

ĐO (mỗi ngày từ `GIO_MAC_DINH`, trước bản tin 07:30; hoặc bấm tay), CHỈ ĐỌC, không bấm hay gõ gì:
- YouTube: trang xem công khai `youtube.com/watch?v=<mã>` (địa chỉ dựng từ mã đã kiểm dạng), số `videoDetails.viewCount` (đã thử 28/11/2026: 0,8 giây/video).
- TikTok: TikTok Studio, bản sao danh sách bài mà chính trang tự tải (`kiem_bai_dang._doc_tiktok`, như kiểm bài đăng); bài khớp theo tiêu đề; số lượt xem
  tìm theo tên trường (`so_luot_xem`: chưa đo trên dữ liệu thật lúc viết, nên không thấy trường nào thì lưu tên các trường vào `chan_doan` để sửa).
- Facebook: bảng bài đã đăng của Business Suite / bảng điều khiển cá nhân (`kiem_bai_dang._doc_bang(..., co_cot=True)`), cột có tên lượt xem / lượt phát
  (không có thì lượt tiếp cận); không thấy cột thì lưu tên các cột vào `chan_doan`.
Mỗi lần đo thêm một điểm (giờ, số) cho từng bài / nền tảng (giữ `DIEM_TOI_DA` điểm), nên tính được lượt xem TĂNG trong 24 giờ.
Kết quả theo quy trình (`tong_hop`) hiện ở Tổng quan và bản tin sáng. `LUOT_XEM=0` tắt luồng nền (vẫn cập nhật tay được)."""

import logging
import os
import re
import threading
import time
import urllib.request
from datetime import datetime

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "luot_xem.json"
NOI_DUNG = "lượt xem sau khi đăng"
TEN_NEN_TANG = {"youtube": "YouTube", "facebook": "Facebook", "tiktok": "TikTok"}
GIU_NGAY = 30                 # theo dõi bài trong 30 ngày kể từ lúc vào sổ
DIEM_TOI_DA = 40              # số lần đo giữ cho mỗi bài / nền tảng
GIO_MAC_DINH = "07:00"        # đo mỗi ngày trước bản tin sáng (07:30)
NHIP_SO = 1800                # giây giữa hai lần chép thành phẩm đã đăng vào sổ (trước khi bị dọn)
NHIP = 300                    # giây giữa hai lần xem đã tới giờ đo chưa
LAN_DAU = 150                 # giây sau khi server khởi động
YT_TOI_DA = 200               # số video YouTube đo mỗi lần (mới vào sổ trước)
YT_NGHI = 0.5                 # giây nghỉ giữa hai video YouTube
TOP_MOI_QUY_TRINH = 3
DOC_HAN_CHE = os.environ.get("LUOT_XEM_HAN_CHE", "1") != "0"   # cùng lượt đo: đọc hạn chế bài YouTube trên Studio (`suc_khoe_bai`, chuyển kênh)
YT_MA = re.compile(r"^[A-Za-z0-9_-]{11}$")
KHOA_TIKTOK = ("play_count", "playCount", "view_count", "viewCount", "video_view_count", "vv_count", "vv")
COT_XEM = re.compile(r"lượt xem|lượt phát|\bviews?\b|\bplays?\b", re.I)
COT_TIEP_CAN = re.compile(r"tiếp cận|reach", re.I)

_lock = threading.Lock()
_chay = {"dang_chay": False, "bat_dau": None}
_da_bat_luong = False


# ---------------------------------------------------------------- hàm thuần
def so_tu_chu(chu) -> int | None:
    """Số lượt từ chữ hiển thị: "1.234", "1,2 N" / "1,2K" (nghìn), "3,4 Tr" / "3.4M" (triệu), "--" -> None."""
    s = str(chu or "").replace("​", "").replace(" ", " ").strip()      # Business Suite chèn khoảng trắng vô hình (U+200B) sau chữ
    m = re.match(r"^([\d.,]+)\s*(k|n|nghìn|tr|triệu|m|b|tỷ)?\b", s, re.I)
    if not m:
        return None
    so, don_vi = m.group(1), (m.group(2) or "").lower()
    if don_vi:
        try:
            gia_tri = float(so.replace(",", "."))
        except ValueError:
            return None
        return int(round(gia_tri * {"k": 1e3, "n": 1e3, "nghìn": 1e3, "tr": 1e6, "triệu": 1e6, "m": 1e6, "b": 1e9, "tỷ": 1e9}[don_vi]))
    chu_so = re.sub(r"[.,]", "", so)
    return int(chu_so) if chu_so.isdigit() else None


def so_luot_xem(b, sau: int = 0):
    """Số lượt xem trong một bài TikTok Studio (dict lồng nhau): tìm theo `KHOA_TIKTOK`, ưu tiên cấp nông. None nếu không thấy."""
    if not isinstance(b, dict) or sau > 3:
        return None
    for k in KHOA_TIKTOK:
        v = b.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(v)
        if isinstance(v, str) and v.strip().isdigit():
            return int(v.strip())
    for v in b.values():
        if isinstance(v, dict):
            x = so_luot_xem(v, sau + 1)
            if x is not None:
                return x
    return None


def so_dem(b, sau: int = 0, tien_to: str = "") -> dict:
    """{đường dẫn trường: số} của mọi trường đếm (tên có "count") trong một bài, để kiểm đã đọc đúng trường lượt xem."""
    ra = {}
    if not isinstance(b, dict) or sau > 2:
        return ra
    for k, v in b.items():
        if isinstance(v, dict):
            ra.update(so_dem(v, sau + 1, f"{tien_to}{k}."))
        elif "count" in str(k).lower() and isinstance(v, (int, float, str)) and not isinstance(v, bool):
            ra[f"{tien_to}{k}"] = v
    return dict(list(ra.items())[:30])


def ten_truong(b, sau: int = 0) -> list:
    """Tên các trường (không có giá trị) của một bài, để chẩn đoán khi không tìm được số lượt xem."""
    if not isinstance(b, dict) or sau > 2:
        return []
    ra = []
    for k, v in b.items():
        ra.append(k)
        ra += [f"{k}.{x}" for x in ten_truong(v, sau + 1)]
    return ra[:120]


def cot_luot_xem(cot: list) -> int | None:
    """Vị trí cột lượt xem / lượt phát trong bảng Facebook; không có thì cột lượt tiếp cận; không có nữa thì None."""
    for mau in (COT_XEM, COT_TIEP_CAN):
        for i, ten in enumerate(cot or []):
            if ten and mau.search(ten):
                return i
    return None


def o_trong_hang(o: list, cot: list, i: int) -> str | None:
    """Chữ ở ô cột `i` của một hàng; hàng có ít ô hơn số cột (ô chọn / ảnh không có tiêu đề) thì canh theo bên phải."""
    if i is None or not o:
        return None
    j = i if len(o) == len(cot) else i - (len(cot) - len(o))
    return str(o[j]) if 0 <= j < len(o) else None


def so_trong_hang(o: list, cot: list, i: int) -> int | None:
    return so_tu_chu(o_trong_hang(o, cot, i))


def chua_co_so(chu) -> bool:
    """Ô chỉ có gạch ngang ("‑‑", "--", "—"): nền tảng chưa có số liệu cho bài (đã gặp ở bài Facebook mới đăng vài giờ)."""
    return bool(re.fullmatch(r"[\-‐-―−\s]+", str(chu or ""))) and bool(str(chu or "").strip())


def ma_youtube(link) -> str | None:
    from backend.tu_dong_hoa.services import kiem_bai_dang
    return kiem_bai_dang.ma_youtube(link)


def ghi_so(st: dict, items: list, bay_gio: float) -> int:
    """Chép các thành phẩm đã đăng (có mặt trong `publish.dang`) vào sổ `st["bai"]`; bỏ bài quá `GIU_NGAY` ngày. Trả số (bài, nền tảng) mới."""
    bai = st.setdefault("bai", {})
    moi = 0
    for m in items or []:
        pub = m.get("publish") if isinstance(m.get("publish"), dict) else {}
        dang = pub.get("dang") if isinstance(pub.get("dang"), dict) else {}
        if not m.get("product") or not dang:
            continue
        x = bai.setdefault(m["id"], {"thay_luc": bay_gio, "nen_tang": {}})
        x.update(title=m.get("title") or x.get("title") or "", quy_trinh=(m.get("product") or {}).get("workflow") or x.get("quy_trinh") or "")
        for nt, d in dang.items():
            if nt not in TEN_NEN_TANG or not isinstance(d, dict):
                continue
            if nt not in x["nen_tang"]:
                x["nen_tang"][nt] = {"diem": []}
                moi += 1
            n = x["nen_tang"][nt]
            n["link"] = d.get("link") or n.get("link")
            n["dich"] = (pub.get("muc_tieu") or {}).get(nt) or n.get("dich")
            if d.get("hien_thi") == "rieng_tu":                  # YouTube để Riêng tư (người dùng chọn): không có lượt xem công khai để đo
                n["rieng_tu"] = True
                n.pop("loi", None)
            else:
                n.pop("rieng_tu", None)
    for k in [k for k, x in bai.items() if bay_gio - float(x.get("thay_luc") or bay_gio) > GIU_NGAY * 86400]:
        del bai[k]
    return moi


def them_diem(n: dict, bay_gio: float, so: int) -> None:
    n.setdefault("diem", []).append([bay_gio, int(so)])
    n["diem"] = n["diem"][-DIEM_TOI_DA:]
    n.pop("loi", None)


def _xem_luc(diem: list, moc: float) -> int | None:
    """Số lượt xem ở lần đo cuối cùng không muộn hơn `moc` (None nếu chưa đo trước đó)."""
    truoc = [d for d in diem or [] if d[0] <= moc]
    return truoc[-1][1] if truoc else None


def tong_hop(st: dict, bay_gio: float) -> list:
    """[{ten, so_bai, xem, tang_24h, tb, nen_tang: {nt: xem}, top: [{id, title, nen_tang, xem}]}] theo quy trình, nhiều lượt xem trước.
    `tang_24h` = lần đo mới nhất trừ lần đo gần nhất cách đó ≥ 24 giờ (bài mới vào sổ: tính từ 0)."""
    theo: dict = {}
    for ma, x in (st.get("bai") or {}).items():
        g = theo.setdefault(x.get("quy_trinh") or "Chưa rõ quy trình", {"ten": x.get("quy_trinh") or "Chưa rõ quy trình", "so_bai": 0, "xem": 0, "tang_24h": 0,
                                                                     "nen_tang": {}, "top": []})
        da_do = False
        for nt, n in (x.get("nen_tang") or {}).items():
            diem = n.get("diem") or []
            if not diem:
                continue
            da_do = True
            cuoi = diem[-1][1]
            cu = _xem_luc(diem, bay_gio - 86400)
            g["xem"] += cuoi
            g["tang_24h"] += max(0, cuoi - (cu if cu is not None else 0))
            g["nen_tang"][nt] = g["nen_tang"].get(nt, 0) + cuoi
            g["top"].append({"id": ma, "title": x.get("title") or "", "nen_tang": TEN_NEN_TANG.get(nt, nt), "xem": cuoi})
        g["so_bai"] += 1 if da_do else 0
    ra = []
    for g in theo.values():
        if not g["so_bai"]:
            continue
        g["top"] = sorted(g["top"], key=lambda t: -t["xem"])[:TOP_MOI_QUY_TRINH]
        g["tb"] = round(g["xem"] / g["so_bai"])
        ra.append(g)
    return sorted(ra, key=lambda g: (-g["xem"], g["ten"]))


# ---------------------------------------------------------------- đo trên nền tảng
def _xem_youtube(ma: str) -> int | None:
    """Lượt xem công khai của video YouTube `ma` (đã kiểm dạng); None nếu không đọc được."""
    url = f"https://www.youtube.com/watch?v={ma}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "vi"})
    with urllib.request.urlopen(req, timeout=20) as r:
        html = r.read().decode("utf-8", "replace")
    m = re.search(r'"videoDetails":\{.*?"viewCount":"(\d+)"', html)
    return int(m.group(1)) if m else None


def _do_youtube(st: dict, bay_gio: float, kq: dict) -> None:
    ds = [(x, x["nen_tang"]["youtube"]) for x in st["bai"].values() if "youtube" in (x.get("nen_tang") or {}) and not x["nen_tang"]["youtube"].get("rieng_tu")]
    ds.sort(key=lambda t: -float(t[0].get("thay_luc") or 0))
    for x, n in ds[:YT_TOI_DA]:
        ma = ma_youtube(n.get("link"))
        if not ma:
            n["loi"] = "không có link YouTube của bài"
            kq["loi"] += 1
            continue
        try:
            so = _xem_youtube(ma)
        except Exception as e:
            so, n["loi"] = None, f"không mở được trang YouTube ({type(e).__name__})"
        if so is None:
            n.setdefault("loi", "không đọc được lượt xem trên trang YouTube")
            kq["loi"] += 1
        else:
            them_diem(n, bay_gio, so)
            kq["do"] += 1
        time.sleep(YT_NGHI)


def _do_tiktok(st: dict, bay_gio: float, kq: dict) -> None:
    from backend.tu_dong_hoa.services import kiem_bai_dang
    ds = [x for x in st["bai"].values() if "tiktok" in (x.get("nen_tang") or {})]
    if not ds:
        return
    try:
        cac_bai = kiem_bai_dang._doc_tiktok()
    except Exception as e:
        kq["nen_tang_loi"]["tiktok"] = str(e)[:200]
        return
    if cac_bai and so_luot_xem(cac_bai[0]) is None:
        kq["chan_doan"]["tiktok"] = ten_truong(cac_bai[0])
    elif cac_bai:                                   # để kiểm đọc đúng trường: các trường đếm (chỉ số, không có chữ của bài) của bài đầu
        kq.setdefault("mau_bang", {})["tiktok"] = {"truong": [t for t in ten_truong(cac_bai[0]) if "count" in t.lower() or t.lower().endswith("vv")][:30],
                                                   "so": so_dem(cac_bai[0])}
    for x in ds:
        n = x["nen_tang"]["tiktok"]
        khoa = kiem_bai_dang.khoa_tieu_de(x.get("title"))
        trung = [b for b in cac_bai if khoa and khoa in kiem_bai_dang.chuan(b.get("desc"))]
        so = max((v for v in (so_luot_xem(b) for b in trung) if v is not None), default=None)
        if so is None:
            n["loi"] = "không thấy bài trên TikTok Studio" if not trung else "không đọc được lượt xem trong dữ liệu TikTok Studio"
            kq["loi"] += 1
        else:
            them_diem(n, bay_gio, so)
            kq["do"] += 1


def _do_facebook(st: dict, bay_gio: float, kq: dict) -> None:
    from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
    from backend.tu_dong_hoa.services import kiem_bai_dang
    ds = [x for x in st["bai"].values() if "facebook" in (x.get("nen_tang") or {})]
    if not ds:
        return
    dich_ds = {d["id"]: d for d in dang.danh_sach_dich()}
    fb = [d for d in dich_ds.values() if d.get("nen_tang") == "facebook"]
    nhom: dict = {}
    for x in ds:
        n = x["nen_tang"]["facebook"]
        dich = dich_ds.get(n.get("dich")) or (fb[0] if len(fb) == 1 else None)   # không ghi nơi đăng mà chỉ có MỘT nơi Facebook thì là nơi đó
        if not dich:
            n["loi"] = "không biết bài Facebook đăng ở Page / tài khoản nào"
            kq["loi"] += 1
            continue
        asset = kiem_bai_dang._asset_page(dich) if dich.get("loai") == "page" else None
        url = kiem_bai_dang.FB_URL_PAGE.format(asset=asset) if asset else (kiem_bai_dang.FB_URL_CA_NHAN if dich.get("loai") != "page" else None)
        if not url:
            n["loi"] = "link Page đã lưu không có asset_id"
            kq["loi"] += 1
            continue
        nhom.setdefault(url, []).append(x)
    for url, cac in nhom.items():
        try:
            bang = kiem_bai_dang._doc_bang(url, {kiem_bai_dang.khoa_tieu_de(x.get("title")) for x in cac}, co_cot=True)
        except Exception as e:
            kq["nen_tang_loi"]["facebook"] = str(e)[:200]
            continue
        cot, hang = bang.get("cot") or [], bang.get("hang") or []
        i = cot_luot_xem(cot)
        if i is None:
            kq["chan_doan"]["facebook"] = {"cot": cot[:20], "o_dau": (hang[1]["o"] if len(hang) > 1 else [])[:20]}
        else:
            kq.setdefault("cot_dung", {})["facebook"] = cot[i].replace("​", "").strip()   # biết số Facebook là lượt xem hay lượt tiếp cận
            kq.setdefault("mau_bang", {})["facebook"] = {"cot": cot[:20], "o_dau": (hang[1]["o"] if len(hang) > 1 else [])[:20]}   # để kiểm đọc đúng cột
        for x in cac:
            n = x["nen_tang"]["facebook"]
            khoa = kiem_bai_dang.khoa_tieu_de(x.get("title"))
            h = next((h for h in hang if khoa and khoa in kiem_bai_dang.chuan(h.get("chu"))), None)
            chu = o_trong_hang(h.get("o") or [], cot, i) if h else None
            so = so_tu_chu(chu)
            if so is None:
                n["loi"] = ("không thấy bài trong mục «Đã đăng»" if not h else "Facebook chưa có số liệu cho bài này (bài mới đăng)" if chua_co_so(chu)
                            else "ô lượt xem của Facebook trống (bảng chưa vẽ cột này)" if not (chu or "").strip() else f"không đọc được số «{chu[:20]}» ở cột lượt xem")
                kq["loi"] += 1
            else:
                them_diem(n, bay_gio, so)
                kq["do"] += 1


# ---------------------------------------------------------------- lưu, chạy
def _doc() -> dict:
    st = doc_json(FILE, NOI_DUNG) or {}
    st.setdefault("bai", {})
    return st


def _ghi(st: dict) -> None:
    ghi_json(FILE, {**st, "version": 1}, NOI_DUNG)


def cap_nhat_so(bay_gio: float | None = None, items: list | None = None) -> int:
    """Chép thành phẩm đã đăng vào sổ (nhẹ, không mở trang nào)."""
    from backend.kho_video.services import kho
    bay_gio = time.time() if bay_gio is None else bay_gio
    items = kho.list_items() if items is None else items
    with _lock:
        st = _doc()
        moi = ghi_so(st, items, bay_gio)
        st["so_luc"] = bay_gio
        _ghi(st)
    return moi


def do(bay_gio: float | None = None) -> dict:
    """Ghi sổ rồi đo lượt xem trên cả ba nền tảng, lưu, trả kết quả lần đo {luc, do, loi, nen_tang_loi, chan_doan, giay}."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    cap_nhat_so(bay_gio)
    with _lock:
        st = _doc()
    kq = {"luc": bay_gio, "do": 0, "loi": 0, "nen_tang_loi": {}, "chan_doan": {}}
    for ham in (_do_youtube, _do_tiktok, _do_facebook):            # đo trên bản sao `st`, ghi một lần ở cuối
        try:
            ham(st, bay_gio, kq)
        except Exception as e:
            kq["nen_tang_loi"][ham.__name__.replace("_do_", "")] = f"{type(e).__name__}: {str(e)[:160]}"
            log.exception("Lượt xem: lỗi khi đo")
    kq["giay"] = round(time.time() - bay_gio, 1)
    with _lock:
        moi = _doc()                                                 # gộp: sổ có thể vừa được ghi thêm bài trong lúc đo
        for ma, x in st["bai"].items():
            if ma in moi["bai"]:
                for nt, n in (x.get("nen_tang") or {}).items():
                    if nt in moi["bai"][ma]["nen_tang"]:
                        moi["bai"][ma]["nen_tang"][nt].update({k: v for k, v in n.items() if k in ("diem", "loi")})
                        if "loi" not in n:
                            moi["bai"][ma]["nen_tang"][nt].pop("loi", None)
        moi["lan_cuoi"] = kq
        _ghi(moi)
    if DOC_HAN_CHE and any("youtube" in (x.get("nen_tang") or {}) for x in st["bai"].values()):
        try:                                                     # cùng lượt: hạn chế / chế độ hiển thị của bài YouTube trên Studio (suc_khoe_bai)
            from backend.tu_dong_hoa.services import suc_khoe_bai
            suc_khoe_bai.kiem(suc_khoe_bai.bai_youtube_trong_so(st))
        except Exception:
            log.exception("Lượt xem: không đọc được hạn chế của bài YouTube")
    return kq


def _gio_hen(bay_gio: float) -> float:
    h, m = (int(x) for x in GIO_MAC_DINH.split(":"))
    return datetime.fromtimestamp(bay_gio).replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def den_han(st: dict, bay_gio: float) -> bool:
    """Đã tới giờ đo hôm nay mà chưa đo từ giờ đó."""
    moc = _gio_hen(bay_gio)
    return bay_gio >= moc and float((st.get("lan_cuoi") or {}).get("luc") or 0) < moc


def ke_tiep(st: dict, bay_gio: float) -> float:
    moc = _gio_hen(bay_gio)
    return bay_gio if den_han(st, bay_gio) else (moc if moc > bay_gio else moc + 86400)


def trang_thai(bay_gio: float | None = None) -> dict:
    bay_gio = time.time() if bay_gio is None else bay_gio
    with _lock:
        st = _doc()
        chay = dict(_chay)
    bai = st.get("bai") or {}
    try:
        from backend.tu_dong_hoa.services import suc_khoe_bai
        han_che = suc_khoe_bai.da_luu()
    except Exception:
        han_che = None
    return {"quy_trinh": tong_hop(st, bay_gio), "so_bai": len(bai), "so_luc": st.get("so_luc"), "lan_cuoi": st.get("lan_cuoi"),
            "loi_ds": loi_ds(st), "ke_tiep": ke_tiep(st, bay_gio), "gio": GIO_MAC_DINH, "giu_ngay": GIU_NGAY, "han_che": han_che, **chay}


def loi_ds(st: dict, toi_da: int = 20) -> list:
    """[{id, title, quy_trinh, nen_tang, loi}] các bài / nền tảng lần đo gần nhất không đo được (mới vào sổ trước)."""
    ra = []
    for ma, x in sorted((st.get("bai") or {}).items(), key=lambda t: -float(t[1].get("thay_luc") or 0)):
        for nt, n in (x.get("nen_tang") or {}).items():
            if n.get("loi"):
                ra.append({"id": ma, "title": x.get("title") or "", "quy_trinh": x.get("quy_trinh") or "", "nen_tang": TEN_NEN_TANG.get(nt, nt), "loi": n["loi"]})
    return ra[:toi_da]


def chay_nen() -> dict:
    """Bấm tay "Cập nhật lượt xem": đo ở luồng nền; đang đo thì không đo thêm."""
    with _lock:
        if _chay["dang_chay"]:
            return dict(_chay)
        _chay.update(dang_chay=True, bat_dau=time.time())

    def chay():
        try:
            do()
        except Exception:
            log.exception("Lượt xem: lỗi")
        finally:
            with _lock:
                _chay.update(dang_chay=False)
    threading.Thread(target=chay, name="luot-xem-tay", daemon=True).start()
    return dict(_chay)


def _vong() -> None:
    time.sleep(LAN_DAU)
    so_cuoi = 0.0
    while True:
        bay_gio = time.time()
        try:
            if bay_gio - so_cuoi >= NHIP_SO:
                cap_nhat_so(bay_gio)
                so_cuoi = bay_gio
            with _lock:
                st = _doc()
                ban = _chay["dang_chay"]
            if not ban and den_han(st, bay_gio):
                with _lock:
                    _chay.update(dang_chay=True, bat_dau=bay_gio)
                try:
                    do(bay_gio)
                finally:
                    with _lock:
                        _chay.update(dang_chay=False)
        except Exception:
            log.exception("Lượt xem: lỗi vòng nền")
        time.sleep(NHIP)


def start() -> None:
    """Gọi trong `lifespan`. `LUOT_XEM=0` thì không bật luồng (vẫn cập nhật tay được)."""
    global _da_bat_luong
    if _da_bat_luong or os.environ.get("LUOT_XEM", "1") == "0":
        return
    _da_bat_luong = True
    threading.Thread(target=_vong, name="luot-xem", daemon=True).start()
