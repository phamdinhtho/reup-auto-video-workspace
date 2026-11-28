"""Bản tin buổi sáng (28/11/2026, người dùng: "ok, làm theo thứ tự đề xuất", mục 4 của kế hoạch: thay cho việc nhắn "kiểm kết quả đêm qua" mỗi sáng).

Mỗi ngày từ giờ đã đặt (mặc định 07:30; máy tắt lúc đó thì ngay khi server lên lại) gom một lần những gì dây chuyền làm được TỪ BẢN TIN TRƯỚC (lần đầu:
24 giờ qua): video xử lý xong / lỗi theo từng quy trình, thành phẩm mới, bài mới lên nền tảng, thành phẩm còn chờ đăng, ổ trống, số mục Cần chú ý.
Bản tin lưu ở `data/ban_tin.json` (thẻ "Bản tin sáng" ở Tổng quan đọc nó) và, nếu thông báo của Windows đang bật, hiện một toast tóm tắt.

Bài mới lên: dấu `publish.dang` của thành phẩm chỉ có link, không có giờ (bộ đăng công khai cố ý không sửa cho việc này), nên bản tin chụp lại tập
(mã thành phẩm, nền tảng) đã có link mỗi lần tạo và đếm cặp MỚI so với lần trước; bản tin đầu tiên chưa có ảnh chụp nên không nói số bài đăng.
"""

import logging
import os
import threading
import time
from datetime import datetime

from backend.database.luu_tru import doc_json, ghi_json
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

log = logging.getLogger(__name__)

FILE = THU_MUC_DU_LIEU / "ban_tin.json"
NOI_DUNG = "bản tin buổi sáng"
GIO_MAC_DINH = "07:30"
NHIP = 300                    # giây giữa hai lần xem đã tới giờ bản tin chưa
LAN_DAU = 120                 # giây sau khi server khởi động
LOI_TOI_DA = 5                # số video lỗi nêu tên trong bản tin
LUOT_XEM_MOI = 6 * 3600       # chỉ đưa lượt xem vào bản tin khi lần đo (mặc định 07:00) cách giờ bản tin không quá chừng này
TEN_NEN_TANG = {"youtube": "YouTube", "facebook": "Facebook", "tiktok": "TikTok"}

_lock = threading.Lock()
_da_bat_luong = False


def _thoi_diem(chu) -> float | None:
    if isinstance(chu, (int, float)) and not isinstance(chu, bool):
        return float(chu)
    try:
        return datetime.fromisoformat(str(chu)[:19]).timestamp() if chu else None
    except ValueError:
        return None


def _gio_hop_le(gio) -> bool:
    try:
        h, m = (int(x) for x in str(gio).split(":"))
        return 0 <= h <= 23 and 0 <= m <= 59 and len(str(gio)) == 5
    except ValueError:
        return False


# ---------------------------------------------------------------- soạn (hàm thuần)
def cap_da_dang(items: list) -> list:
    """Các "mã thành phẩm|nền tảng" đã có link bài đăng (ảnh chụp để lần sau đếm bài mới)."""
    ra = set()
    for m in items or []:
        if not m.get("product"):
            continue
        dang = ((m.get("publish") or {}).get("dang") or {}) if isinstance(m.get("publish"), dict) else {}
        for nt, x in dang.items():
            if isinstance(x, dict) and x.get("link"):
                ra.add(f"{m['id']}|{nt}")
    return sorted(ra)


def soan(tu: float, den: float, items: list, moc_dang: list | None, cho_dang: list, o_dia: int | None, chu_y: list, luot_xem: dict | None = None) -> dict:
    """Bản tin của khoảng [tu, den]. `moc_dang` = `cap_da_dang` lúc `tu` (None: chưa có, không đếm bài đăng); `cho_dang` = [{ten, so}] theo quy trình;
    `chu_y` = các mục Cần chú ý hiện tại; `luot_xem` = `tom_tat_luot_xem` (None: chưa đo trong ngày, không nói)."""
    theo_qt: dict = {}
    loi = []
    tp_moi = 0
    ten_muc = {}
    for m in items or []:
        ten_muc[m.get("id")] = m.get("title") or "(không có tiêu đề)"
        if m.get("product"):
            t = _thoi_diem(m.get("added_at"))
            tp_moi += bool(t and tu <= t <= den)
            continue
        flow = m.get("flow") if isinstance(m.get("flow"), dict) else {}
        t = _thoi_diem(flow.get("at"))
        if not t or not tu <= t <= den or flow.get("status") not in ("done", "error"):
            continue
        g = theo_qt.setdefault(flow.get("by") or "Chưa rõ quy trình", {"ten": flow.get("by") or "Chưa rõ quy trình", "xong": 0, "loi": 0})
        if flow["status"] == "done":
            g["xong"] += 1
        else:
            g["loi"] += 1
            loi.append({"id": m.get("id"), "title": m.get("title") or "(không có tiêu đề)", "loi": " ".join(str(flow.get("error") or "").split())[:160]})
    dang = None
    if moc_dang is not None:
        cu = set(moc_dang)
        dang = [{"id": c.split("|", 1)[0], "title": ten_muc.get(c.split("|", 1)[0], ""), "nen_tang": TEN_NEN_TANG.get(c.split("|", 1)[1], c.split("|", 1)[1])}
                for c in cap_da_dang(items) if c not in cu]
    can = [m for m in chu_y or [] if m.get("level") in ("error", "warn")]
    xong = sum(g["xong"] for g in theo_qt.values())
    so_loi = sum(g["loi"] for g in theo_qt.values())
    cho = [x for x in cho_dang or [] if x.get("so")]
    bt = {"tu": tu, "den": den, "xu_ly": sorted(theo_qt.values(), key=lambda g: -(g["xong"] + g["loi"])), "xong": xong, "loi": so_loi,
          "loi_ds": loi[:LOI_TOI_DA], "thanh_pham_moi": tp_moi, "dang": dang, "cho_dang": cho, "tong_cho_dang": sum(x["so"] for x in cho),
          "o_dia": o_dia, "can_chu_y": {"loi": sum(1 for m in can if m["level"] == "error"), "canh_bao": sum(1 for m in can if m["level"] == "warn"),
                                        "tieu_de": [m.get("title") or "" for m in can[:3]]},
          "luot_xem": luot_xem}
    bt["tom_tat"] = tom_tat(bt)
    return bt


def tom_tat_luot_xem(tt: dict | None, bay_gio: float) -> dict | None:
    """Phần lượt xem của bản tin từ `luot_xem.trang_thai()`: chỉ khi có lần đo trong `LUOT_XEM_MOI` giây gần nhất (số cũ hơn thì không nói)."""
    luc = float(((tt or {}).get("lan_cuoi") or {}).get("luc") or 0)
    ds = (tt or {}).get("quy_trinh") or []
    if not ds or bay_gio - luc > LUOT_XEM_MOI:
        return None
    return {"luc": luc, "xem": sum(g["xem"] for g in ds), "tang_24h": sum(g["tang_24h"] for g in ds), "so_bai": sum(g["so_bai"] for g in ds),
            "quy_trinh": [{k: g[k] for k in ("ten", "xem", "tang_24h", "so_bai")} for g in ds[:6]]}


def tom_tat(bt: dict) -> str:
    phan = [f"Xử lý xong {bt['xong']} video" + (f", {bt['loi']} lỗi" if bt["loi"] else "")]
    phan.append(f"lên {len(bt['dang'])} bài" if bt["dang"] is not None else "chưa đếm được bài đăng (bản tin đầu tiên)")
    if bt.get("luot_xem"):
        phan.append(f"+{bt['luot_xem']['tang_24h']:,} lượt xem trong 24 giờ".replace(",", "."))
    phan.append(f"{bt['tong_cho_dang']} thành phẩm sẵn sàng đăng")      # chỉ thành phẩm ĐỦ điều kiện (thanh trên / Trạm 3 đếm cả thành phẩm còn kẹt)
    if bt.get("o_dia") is not None:
        phan.append(f"ổ trống {bt['o_dia'] / 1024 ** 3:.0f} GB")
    n = bt["can_chu_y"]["loi"] + bt["can_chu_y"]["canh_bao"]
    phan.append(f"{n} việc cần chú ý" + (f" ({bt['can_chu_y']['loi']} lỗi)" if bt["can_chu_y"]["loi"] else "") if n else "không có việc cần chú ý")
    return " · ".join(phan) + "."


# ---------------------------------------------------------------- lưu, lịch
def _doc() -> dict:
    st = doc_json(FILE, NOI_DUNG) or {}
    gio = st.get("gio") if _gio_hop_le(st.get("gio")) else GIO_MAC_DINH
    return {"bat": st.get("bat", True) is not False, "gio": gio, "gan_nhat": st.get("gan_nhat"), "moc_dang": st.get("moc_dang"), "moc_luc": st.get("moc_luc")}


def _ghi(st: dict) -> None:
    ghi_json(FILE, {"version": 1, **st}, NOI_DUNG)


def _moc_gio(gio: str, bay_gio: float) -> float:
    h, m = (int(x) for x in gio.split(":"))
    return datetime.fromtimestamp(bay_gio).replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def den_han(st: dict, bay_gio: float) -> bool:
    """Đã tới giờ hẹn hôm nay và chưa có bản tin nào tạo từ giờ đó (bản tạo tay trước giờ hẹn không làm mất bản tin sáng)."""
    moc = _moc_gio(st["gio"], bay_gio)
    if not st["bat"] or bay_gio < moc:
        return False
    gn = st.get("gan_nhat") or {}
    return not gn or float(gn.get("den") or 0) < moc


def ke_tiep(st: dict, bay_gio: float) -> float | None:
    if not st["bat"]:
        return None
    t = _moc_gio(st["gio"], bay_gio)
    if den_han(st, bay_gio):
        return bay_gio
    return t if t > bay_gio else t + 86400


def trang_thai(bay_gio: float | None = None) -> dict:
    bay_gio = time.time() if bay_gio is None else bay_gio
    st = _doc()
    return {"bat": st["bat"], "gio": st["gio"], "gan_nhat": st["gan_nhat"], "ke_tiep": ke_tiep(st, bay_gio)}


def cai_dat(bat: bool | None = None, gio: str | None = None) -> dict:
    from fastapi import HTTPException
    if gio is not None and not _gio_hop_le(gio):
        raise HTTPException(422, "Giờ bản tin phải dạng HH:MM, ví dụ 07:30.")
    with _lock:
        st = _doc()
        if bat is not None:
            st["bat"] = bool(bat)
        if gio is not None:
            st["gio"] = gio
        _ghi(st)
    return trang_thai()


def _thu_thap() -> tuple:
    """(items, cho_dang, o_dia, chu_y) từ dữ liệu thật; phần nào lỗi thì bỏ trống phần đó."""
    from backend.kho_video.services import kho
    items = kho.list_items()                                        # bản chụp chỉ đọc: `soan` không sửa gì
    try:
        from backend.tang.services import gioi_han_kho
        cho = gioi_han_kho.cho_dang_theo_quy_trinh()
    except Exception:
        cho = []
    try:
        o = kho.con_trong()
    except Exception:
        o = None
    try:
        from backend.he_thong.services import chu_y
        cy = chu_y.chup_trang_thai()["entries"]
    except Exception:
        cy = []
    return items, cho, o, cy


def tao(bay_gio: float | None = None, thu_thap=None) -> dict:
    """Tạo bản tin từ lần trước tới giờ (lần đầu: 24 giờ qua), lưu làm bản gần nhất và chụp lại tập bài đã đăng. `thu_thap` thay được để test."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    items, cho, o, cy = (thu_thap or _thu_thap)()
    lx = None
    if thu_thap is None:                                             # dữ liệu thật: kèm lượt xem nếu sáng nay đã đo
        try:
            from backend.tu_dong_hoa.services import luot_xem
            lx = tom_tat_luot_xem(luot_xem.trang_thai(bay_gio), bay_gio)
        except Exception:
            lx = None
    with _lock:
        st = _doc()
        tu = float(st["moc_luc"]) if st.get("moc_luc") else bay_gio - 86400
        bt = soan(tu, bay_gio, items, st.get("moc_dang"), cho, o, cy, lx)
        st.update(gan_nhat=bt, moc_dang=cap_da_dang(items), moc_luc=bay_gio)
        _ghi(st)
    return bt


def mot_vong(bay_gio: float | None = None, thu_thap=None, hien=None) -> dict | None:
    """Tới giờ thì tạo bản tin và hiện thông báo (nếu thông báo Windows đang bật). Trả bản tin vừa tạo hoặc None."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    if not den_han(_doc(), bay_gio):
        return None
    bt = tao(bay_gio, thu_thap)
    if hien is None:
        from backend.he_thong.services import thong_bao_windows
        hien = thong_bao_windows.hien_ngay
    ok, loi = hien(f"AutoReup · Bản tin sáng {time.strftime('%d/%m', time.localtime(bay_gio))}", bt["tom_tat"])
    with _lock:
        st = _doc()
        if st.get("gan_nhat") and st["gan_nhat"].get("den") == bt["den"]:
            st["gan_nhat"]["thong_bao"] = {"ok": ok, "loi": loi}
            _ghi(st)
    return bt


def _vong() -> None:
    time.sleep(LAN_DAU)
    while True:
        try:
            mot_vong()
        except Exception:
            log.exception("Bản tin buổi sáng: lỗi")
        time.sleep(NHIP)


def start() -> None:
    """Gọi trong `lifespan`. `BAN_TIN_SANG=0` thì không bật luồng (bản tin vẫn tạo tay được)."""
    global _da_bat_luong
    if _da_bat_luong or os.environ.get("BAN_TIN_SANG", "1") == "0":
        return
    _da_bat_luong = True
    threading.Thread(target=_vong, name="ban-tin-sang", daemon=True).start()
