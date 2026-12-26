"""Bộ hẹn giờ của tab Nội dung: tự lập kế hoạch 3 ngày, tự viết bài tới hạn, tự tạo ảnh còn thiếu. Chỉ chạy khi server đang mở.

Mỗi Page có công tắc riêng (`tu_dong_ke_hoach`, `tu_dong_viet`) và tất cả đều TẮT mặc định. Công tắc chung `tam_dung` (bảng `cai_dat`)
dừng mọi việc tự động mà vẫn cho bấm tay. Lịch chỉ ĐĂNG bài lên Facebook khi Page bật `tu_dang` (mặc định tắt, xem `dang_bai.py`: chỉ bài đã duyệt tới giờ, mỗi lần một bài, không tự đăng lại).

- Kế hoạch: sau giờ `gio_lap_ke_hoach` mỗi ngày, nếu ngày mai chưa có bài thì lập kế hoạch mới, bắt đầu ngay sau kế hoạch cuối.
  Hai kế hoạch tự động liên tiếp đều lỗi trong 6 giờ qua thì nghỉ (không dồn dập gọi Claude khi đang hỏng).
- Viết bài: bài `chua_viet` có giờ đăng dự kiến trong vòng `viet_truoc_phut` phút tới (hoặc đã qua) thì xếp hàng, theo thứ tự giờ đăng.
- Đăng: Page bật `tu_dang` thì đăng bài ĐÃ DUYỆT tới `gio_du_kien` (trễ không quá 6 giờ) lên Page Facebook đã liên kết; công tắc `tu_dang_khong_duyet` (nguy hiểm) cho cả bài chưa duyệt.
- Ảnh: bài đã có nội dung mà chưa có ảnh (Page bật `tao_anh`) thì xếp việc tạo ảnh; lỗi thì nghỉ rồi thử lại, tối đa `LOI_TOI_DA` lần.
"""

from datetime import datetime, timedelta
import logging
import threading
import time

from backend.noi_dung.services import dang_bai, du_lieu as dl, nhap_facebook, san_xuat as sx
from backend.database import csdl_noi_dung as csdl

log = logging.getLogger("autoreup")

TICK_GIAY = 30
MOI_LAN_TOI_DA = 2           # số việc chữ + việc ảnh xếp thêm mỗi lần quét (không đổ cả kho bài vào hàng đợi)
HANG_DOI_TOI_DA = 4          # đã có chừng này việc đang chờ/chạy thì không xếp thêm
NGHI_SAU_2_LOI_GIO = 6

_started = False
_start_lock = threading.Lock()


def tam_dung() -> bool:
    with csdl.ket_noi() as db:
        return csdl.doc_cai_dat(db, "tam_dung", "0") == "1"


def tu_nhap_facebook() -> bool:
    with csdl.ket_noi() as db:
        return csdl.doc_cai_dat(db, "tu_nhap_facebook", "0") == "1"


def dat_cai_dat(dung: bool | None = None, tu_nhap_fb: bool | None = None) -> dict:
    """Công tắc chung: `dung` = tạm dừng mọi việc tự động; `tu_nhap_fb` = tự nhập Page Facebook mới từ Nơi đăng (mặc định tắt)."""
    with csdl.ket_noi() as db:
        if dung is not None:
            csdl.ghi_cai_dat(db, "tam_dung", "1" if dung else "0")
        if tu_nhap_fb is not None:
            csdl.ghi_cai_dat(db, "tu_nhap_facebook", "1" if tu_nhap_fb else "0")
    return {"tam_dung": tam_dung(), "tu_nhap_facebook": tu_nhap_facebook()}


def dat_tam_dung(bat: bool) -> dict:
    return dat_cai_dat(dung=bat)


def _kho_ke_hoach(db, trang_id: str, bay_gio: datetime) -> bool:
    """Hai kế hoạch tự động gần nhất đều lỗi và cái mới nhất mới lỗi trong NGHI_SAU_2_LOI_GIO giờ qua."""
    rs = db.execute("SELECT trang_thai, tao_luc FROM ke_hoach WHERE trang_id = ? AND nguon = 'lich' ORDER BY tao_luc DESC LIMIT 2", (trang_id,)).fetchall()
    if len(rs) < 2 or any(r["trang_thai"] != "loi" for r in rs):
        return False
    return datetime.strptime(rs[0]["tao_luc"], "%Y-%m-%dT%H:%M:%S") > bay_gio - timedelta(hours=NGHI_SAU_2_LOI_GIO)


def quet(bay_gio: datetime | None = None) -> dict:
    """Một lần quét: xếp các việc tới hạn. Trả {ke_hoach, viet_bai, anh} là số việc đã xếp (để test và để giao diện hiện)."""
    bg = bay_gio or datetime.now()
    ra = {"ke_hoach": 0, "viet_bai": 0, "anh": 0, "trang_moi": 0, "dang": 0}
    if tam_dung():
        return ra
    try:
        ra["dang"] = dang_bai.quet_tu_dong(bg)          # đăng bài ĐÃ DUYỆT tới giờ của Page bật Tự đăng (không cần AI nên chạy trước phần AI)
    except Exception:
        log.exception("Lịch Nội dung: lỗi khi quét việc đăng bài")
    chu_ok = sx.ai_chu_san_sang()
    anh_ok = bool(sx.nguon_anh())
    ra["trang_moi"] = nhap_facebook.quet_tu_dong() if chu_ok else 0      # Page Facebook mới trong Nơi đăng (công tắc riêng, mặc định tắt)
    if not chu_ok and not anh_ok:
        return ra
    gio_hien, nho = bg.strftime("%H:%M"), bg.strftime("%Y-%m-%dT%H:%M:%S")
    ngay_mai = (bg.date() + timedelta(days=1)).isoformat()

    with csdl.ket_noi() as db:
        trang = csdl.cac_dong(db.execute("SELECT * FROM trang WHERE luu_tru = 0"))
        mo = db.execute("SELECT COUNT(*) n FROM lan_chay WHERE trang_thai IN ('cho', 'chay')").fetchone()["n"]
        ke_hoach_can = []
        if chu_ok:
            for t in trang:
                if not t["tu_dong_ke_hoach"] or gio_hien < t["gio_lap_ke_hoach"] or not t["chu_de"].strip() or t["de_xuat_trang_thai"] in ("cho", "dang"):
                    continue
                if db.execute("SELECT 1 FROM ke_hoach WHERE trang_id = ? AND trang_thai = 'dang_lap'", (t["id"],)).fetchone():
                    continue
                cuoi = dl.ngay_cuoi(db, t["id"])
                if cuoi and cuoi >= ngay_mai:
                    continue
                if _kho_ke_hoach(db, t["id"], bg):
                    continue
                ke_hoach_can.append((t, cuoi))
        viet = []
        if chu_ok:
            viet = csdl.cac_dong(db.execute(
                "SELECT b.id, b.gio_du_kien, t.viet_truoc_phut FROM bai b JOIN trang t ON t.id = b.trang_id "
                "WHERE t.luu_tru = 0 AND t.tu_dong_viet = 1 AND b.trang_thai = 'chua_viet' AND (b.thu_lai_luc = '' OR b.thu_lai_luc <= ?) "
                "ORDER BY b.gio_du_kien, b.ma LIMIT 40", (nho,)))
        anh = []
        if anh_ok:
            anh = csdl.cac_dong(db.execute(
                "SELECT b.id FROM bai b JOIN trang t ON t.id = b.trang_id "
                "WHERE t.luu_tru = 0 AND t.tao_anh = 1 AND b.trang_thai IN ('da_viet', 'da_duyet') AND b.noi_dung <> '' AND b.anh_trang_thai = 'chua' "
                "AND b.anh_so_lan_loi < ? AND (b.anh_thu_lai_luc = '' OR b.anh_thu_lai_luc <= ?) ORDER BY b.gio_du_kien LIMIT 40",
                (sx.LOI_TOI_DA, nho)))

    xep = 0
    for t, cuoi in ke_hoach_can:
        if xep >= MOI_LAN_TOI_DA or mo + xep >= HANG_DOI_TOI_DA:
            break
        bat_dau = (datetime.strptime(cuoi, "%Y-%m-%d").date() + timedelta(days=1)).isoformat() if cuoi else \
            (bg.date() if gio_hien < t["khung_gio"].split(",")[-1] else bg.date() + timedelta(days=1)).isoformat()
        try:
            sx.xep_ke_hoach(t["id"], bat_dau, "lich")
            ra["ke_hoach"] += 1
            xep += 1
        except Exception as e:
            log.warning("Lịch Nội dung: không xếp được kế hoạch cho Page %s (%s)", t["ten"], getattr(e, "detail", e))
    for b in viet:
        if xep >= MOI_LAN_TOI_DA or mo + xep >= HANG_DOI_TOI_DA:
            break
        han = datetime.strptime(b["gio_du_kien"], "%Y-%m-%dT%H:%M") - timedelta(minutes=b["viet_truoc_phut"])
        if han > bg:
            continue
        try:
            sx.xep_viet_bai(b["id"], "lich")
            ra["viet_bai"] += 1
            xep += 1
        except Exception as e:
            log.warning("Lịch Nội dung: không xếp được việc viết bài %s (%s)", b["id"], getattr(e, "detail", e))
    for b in anh:
        if xep >= MOI_LAN_TOI_DA + 1 or mo + xep >= HANG_DOI_TOI_DA + 2:
            break
        try:
            sx.xep_anh(b["id"], "lich")
            ra["anh"] += 1
            xep += 1
        except Exception as e:
            log.warning("Lịch Nội dung: không xếp được việc tạo ảnh %s (%s)", b["id"], getattr(e, "detail", e))
    return ra


def tong_quan_lich(bay_gio: datetime | None = None) -> dict:
    """Cho giao diện: lịch có đang tạm dừng không, việc tự động kế tiếp là gì."""
    bg = bay_gio or datetime.now()
    with csdl.ket_noi() as db:
        tiep = db.execute(
            "SELECT b.gio_du_kien, b.ma, t.ten FROM bai b JOIN trang t ON t.id = b.trang_id WHERE t.luu_tru = 0 AND t.tu_dong_viet = 1 "
            "AND b.trang_thai = 'chua_viet' ORDER BY b.gio_du_kien LIMIT 1").fetchone()
        n_ke_hoach = db.execute("SELECT COUNT(*) n FROM trang WHERE luu_tru = 0 AND tu_dong_ke_hoach = 1").fetchone()["n"]
        n_viet = db.execute("SELECT COUNT(*) n FROM trang WHERE luu_tru = 0 AND tu_dong_viet = 1").fetchone()["n"]
        n_dang = db.execute("SELECT COUNT(*) n FROM trang WHERE luu_tru = 0 AND tu_dang = 1").fetchone()["n"]
    return {"tam_dung": tam_dung(), "tu_nhap_facebook": tu_nhap_facebook(), "trang_tu_dang": n_dang, "trang_tu_dong_ke_hoach": n_ke_hoach, "trang_tu_dong_viet": n_viet,
            "bai_tiep_theo": csdl.dong(tiep), "bay_gio": bg.strftime("%Y-%m-%dT%H:%M:%S")}


def _vong_lap() -> None:
    time.sleep(15)                      # để server khởi động xong rồi mới quét
    while True:
        try:
            quet()
        except Exception:
            log.exception("Lịch Nội dung bị lỗi ngoài dự kiến")
        time.sleep(TICK_GIAY)


def start_scheduler() -> None:
    """Dọn việc dở của lần chạy trước rồi bật luồng hẹn giờ (gọi một lần trong lifespan)."""
    global _started
    with _start_lock:
        if _started:
            return
        _started = True
    try:
        dl.don_dep_khoi_dong()
    except Exception:
        log.exception("Không dọn được việc dở của tab Nội dung lúc khởi động")
    threading.Thread(target=_vong_lap, name="noi-dung-lich", daemon=True).start()
