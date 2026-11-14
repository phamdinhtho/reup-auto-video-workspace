"""Truy vấn và ghi dữ liệu của tab Nội dung (Page, kế hoạch, bài, phiên bản, ảnh, mẫu prompt, lần chạy). Chỉ SQL, không gọi AI."""

from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.database.luu_tru import tao_ma_moi
from backend.noi_dung.services import anh_phu_de, prompt as pr
from backend.database import csdl_noi_dung as csdl

ANH_DIR = Path(os.environ.get("NOI_DUNG_ANH") or THU_MUC_DU_LIEU / "noi_dung" / "anh")
MAU_GIO = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
GIO_MAC_DINH = ["07:00", "09:30", "12:00", "15:00", "19:00", "21:00"]

_TRUONG_TRANG = ("ten", "chu_de", "doi_tuong", "giong_van", "nen_tang", "ngon_ngu", "so_ngay", "so_bai_ngay", "khung_gio",
                 "tu_dong_ke_hoach", "gio_lap_ke_hoach", "tu_dong_viet", "viet_truoc_phut", "tao_anh", "ghi_chu", "luu_tru",
                 "tu_dang", "tu_dang_khong_duyet", "kieu_bai", "nhan_vat", "phu_de_do", "phong_cach", "phien_rieng")
_TRUONG_BAI_SUA = ("chu_de", "tieu_de_du_kien", "goc_trien_khai", "dang_bai", "muc_tieu", "gio_du_kien", "ghi_chu", "tieu_de", "hashtags", "phu_de", "canh_anh")


def khong_thay(ten: str):
    return HTTPException(404, f"Không tìm thấy {ten}.")


# ---------------------------------------------------------------- giờ đăng

def chuan_khung_gio(van_ban: str | list | None, so_bai: int) -> str:
    """Danh sách giờ HH:MM, đúng `so_bai` giờ, tăng dần. Thiếu thì bù đều trong 07:00 đến 21:00; thừa thì cắt; sai định dạng là 400."""
    if isinstance(van_ban, str):
        van_ban = [x.strip() for x in van_ban.replace(";", ",").split(",") if x.strip()]
    gio = list(van_ban or [])
    for g in gio:
        if not MAU_GIO.match(g):
            raise HTTPException(400, f"Giờ đăng \"{g}\" sai định dạng (cần HH:MM, ví dụ 09:30).")
    gio = sorted(set(gio))[:so_bai]
    if not gio and so_bai == len(GIO_MAC_DINH):
        return ",".join(GIO_MAC_DINH)
    if len(gio) < so_bai:
        if so_bai == 1:
            gio = gio or ["09:00"]
        else:
            dat = {int(g[:2]) * 60 + int(g[3:]) for g in gio}
            for i in range(so_bai):
                p = 7 * 60 + round(i * 14 * 60 / (so_bai - 1))
                while p in dat and p < 24 * 60 - 1:
                    p += 1
                dat.add(p)
                if len(dat) >= so_bai:
                    break
            gio = [f"{p // 60:02d}:{p % 60:02d}" for p in sorted(dat)[:so_bai]]
    return ",".join(gio)


# ---------------------------------------------------------------- Page

def _kiem_tra_trang(d: dict) -> dict:
    d = dict(d)
    if "nen_tang" in d and d["nen_tang"] not in csdl.NEN_TANG:
        raise HTTPException(400, "Nền tảng không hợp lệ.")
    for k in ("ten", "chu_de"):
        if k in d:
            d[k] = " ".join(str(d[k]).split())
            if not d[k]:
                raise HTTPException(400, "Tên Page và chủ đề không được để trống.")
    if "kieu_bai" in d and d["kieu_bai"] not in csdl.KIEU_BAI:
        raise HTTPException(400, "Kiểu bài không hợp lệ.")
    if "phu_de_do" in d and d["phu_de_do"] not in csdl.PHU_DE_DO:
        raise HTTPException(400, "Chế độ vẽ phụ đề không hợp lệ.")
    if "nhan_vat" in d:
        d["nhan_vat"] = " ".join(str(d["nhan_vat"]).split())[:600]
    if "phong_cach" in d:
        d["phong_cach"] = " ".join(str(d["phong_cach"]).split())[:400]
    for k in ("tu_dong_ke_hoach", "tu_dong_viet", "tao_anh", "luu_tru", "tu_dang", "tu_dang_khong_duyet", "phien_rieng"):
        if k in d:
            d[k] = 1 if d[k] else 0
    return d


def tao_trang(d: dict) -> dict:
    d = _kiem_tra_trang(d)
    d.setdefault("so_ngay", 3)
    d.setdefault("so_bai_ngay", 6)
    d["khung_gio"] = chuan_khung_gio(d.get("khung_gio"), d["so_bai_ngay"])
    ma, luc = tao_ma_moi(), csdl.bay_gio()
    cot = [k for k in _TRUONG_TRANG if k in d]
    with csdl.ket_noi() as db:
        db.execute(f"INSERT INTO trang (id, {', '.join(cot)}, tao_luc, sua_luc) VALUES (?, {', '.join('?' * len(cot))}, ?, ?)",
                   (ma, *[d[k] for k in cot], luc, luc))
    return lay_trang(ma)


def sua_trang(ma: str, d: dict) -> dict:
    d = _kiem_tra_trang({k: v for k, v in d.items() if k in _TRUONG_TRANG and v is not None})
    cu = lay_trang(ma)
    if "so_bai_ngay" in d or "khung_gio" in d:
        d["khung_gio"] = chuan_khung_gio(d.get("khung_gio", cu["khung_gio"]), d.get("so_bai_ngay", cu["so_bai_ngay"]))
    if "tu_dang" in d or "tu_dang_khong_duyet" in d:
        # TỰ ĐĂNG là đăng công khai không có người nhìn: chỉ bật được khi Page đã liên kết Facebook và đã chạy thử ít nhất một bài; "cả bài chưa duyệt" chỉ khi Tự đăng đang bật
        tu_dang = d.get("tu_dang", cu["tu_dang"])
        if tu_dang and not cu["tu_dang"]:
            if not cu["dich_dang_id"]:
                raise HTTPException(409, "Page chưa liên kết với Nơi đăng Facebook: hãy nhập Page Facebook từ Nơi đăng trước (tab Page → Nhập Page Facebook).")
            if not cu["chay_thu_luc"]:
                raise HTTPException(409, "Hãy chạy thử đăng ít nhất một bài của Page này (nút Chạy thử đăng ở khung bài) trước khi bật tự đăng.")
        if not tu_dang:
            if d.get("tu_dang_khong_duyet"):
                raise HTTPException(409, "Chỉ bật được \"cả bài chưa duyệt\" khi \"Tự đăng\" đang bật.")
            d["tu_dang_khong_duyet"] = 0
    if any(k in d for k in ("chu_de", "doi_tuong", "giong_van")):
        d["de_xuat_ai"] = 0                                  # người dùng đã xem và lưu lại: không còn là đề xuất chưa kiểm
    if d:
        with csdl.ket_noi() as db:
            db.execute(f"UPDATE trang SET {', '.join(k + ' = ?' for k in d)}, sua_luc = ? WHERE id = ?", (*d.values(), csdl.bay_gio(), ma))
    return lay_trang(ma)


def lay_trang(ma: str) -> dict:
    with csdl.ket_noi() as db:
        r = csdl.dong(db.execute("SELECT * FROM trang WHERE id = ?", (ma,)).fetchone())
    if r is None:
        raise khong_thay("Page")
    return r


def ds_trang(ca_luu_tru: bool = False) -> list[dict]:
    """Page kèm số liệu: tổng bài, số bài theo trạng thái, số bài đã có ảnh, ngày cuối của kế hoạch."""
    with csdl.ket_noi() as db:
        trang = csdl.cac_dong(db.execute("SELECT * FROM trang" + ("" if ca_luu_tru else " WHERE luu_tru = 0") + " ORDER BY ten COLLATE NOCASE"))
        dem = {}
        for r in db.execute("SELECT trang_id, trang_thai, COUNT(*) n, SUM(anh_trang_thai = 'xong') anh FROM bai GROUP BY trang_id, trang_thai"):
            d = dem.setdefault(r["trang_id"], {"tong": 0, "anh": 0, "theo_trang_thai": {}})
            d["tong"] += r["n"]
            d["anh"] += r["anh"] or 0
            d["theo_trang_thai"][r["trang_thai"]] = r["n"]
        cuoi = {r["trang_id"]: r["d"] for r in db.execute(
            "SELECT b.trang_id, MAX(substr(b.gio_du_kien, 1, 10)) d FROM bai b JOIN ke_hoach k ON k.id = b.ke_hoach_id WHERE k.trang_thai = 'xong' GROUP BY b.trang_id")}
        phien = {}
        for r in db.execute("SELECT trang_id, ai, url, so_luot, dung_luc FROM phien_chat ORDER BY ai"):
            phien.setdefault(r["trang_id"], []).append({k: r[k] for k in ("ai", "url", "so_luot", "dung_luc")})
    for t in trang:
        t.update(dem.get(t["id"], {"tong": 0, "anh": 0, "theo_trang_thai": {}}))
        t["ngay_cuoi_ke_hoach"] = cuoi.get(t["id"], "")
        t["phien_chat"] = phien.get(t["id"], [])
    return trang


def tao_trang_tu_noi_dang(dich_id: str, ten: str, goi_y: str = "", nen_tang: str = "facebook") -> dict:
    """Page Nội dung mới từ một "Nơi đăng" (mục Lịch). Chủ đề để TRỐNG chờ AI đề xuất (hoặc người dùng nhập); `goi_y` vào ô Ghi chú.
    Mỗi nơi đăng chỉ liên kết với MỘT Page (chỉ mục duy nhất): trùng thì 409."""
    ten = " ".join(str(ten or "").split())[:80] or "Page Facebook"
    ma, luc = tao_ma_moi(), csdl.bay_gio()
    with csdl.ket_noi() as db:
        if db.execute("SELECT 1 FROM trang WHERE dich_dang_id = ?", (dich_id,)).fetchone():
            raise HTTPException(409, "Nơi đăng này đã có Page Nội dung.")
        db.execute("INSERT INTO trang (id, ten, chu_de, nen_tang, khung_gio, ghi_chu, dich_dang_id, tao_luc, sua_luc) VALUES (?, ?, '', ?, ?, ?, ?, ?, ?)",
                   (ma, ten, nen_tang, ",".join(GIO_MAC_DINH), " ".join(str(goi_y or "").split())[:1000], dich_id, luc, luc))
    return lay_trang(ma)


def dich_da_lien_ket() -> dict:
    """{mã nơi đăng: mã Page Nội dung} của mọi Page đã liên kết (kể cả đã lưu trữ)."""
    with csdl.ket_noi() as db:
        return {r["dich_dang_id"]: r["id"] for r in db.execute("SELECT id, dich_dang_id FROM trang WHERE dich_dang_id <> ''")}


def dich_da_bo() -> set:
    """Nơi đăng mà người dùng đã XOÁ Page Nội dung của nó: tự nhập (lịch) không tạo lại; nhập tay vẫn chọn được."""
    with csdl.ket_noi() as db:
        raw = csdl.doc_cai_dat(db, "fb_da_bo", "[]")
    try:
        v = json.loads(raw)
    except ValueError:
        return set()
    return {x for x in v if isinstance(x, str)} if isinstance(v, list) else set()


def dat_cho_de_xuat(ma: str) -> None:
    """Đánh dấu Page đang chờ AI đề xuất (409 nếu đang chờ hoặc đang chạy)."""
    with csdl.ket_noi() as db:
        t = csdl.dong(db.execute("SELECT de_xuat_trang_thai FROM trang WHERE id = ?", (ma,)).fetchone())
        if t is None:
            raise khong_thay("Page")
        if t["de_xuat_trang_thai"] in ("cho", "dang"):
            raise HTTPException(409, "AI đang đề xuất chủ đề cho Page này.")
        db.execute("UPDATE trang SET de_xuat_trang_thai = 'cho', de_xuat_loi = '' WHERE id = ?", (ma,))


def dat_de_xuat(ma: str, trang_thai: str, loi: str = "") -> None:
    with csdl.ket_noi() as db:
        db.execute("UPDATE trang SET de_xuat_trang_thai = ?, de_xuat_loi = ? WHERE id = ?", (trang_thai, loi[:1500], ma))


def luu_de_xuat(ma: str, kq: dict) -> None:
    """Lưu đề xuất của AI vào Page và gắn cờ `de_xuat_ai` (chưa kiểm) cho tới khi người dùng xác nhận hoặc sửa."""
    with csdl.ket_noi() as db:
        db.execute("UPDATE trang SET chu_de = ?, doi_tuong = ?, giong_van = ?, de_xuat_ai = 1, de_xuat_trang_thai = 'xong', de_xuat_loi = '', sua_luc = ? WHERE id = ?",
                   (kq["chu_de"], kq["doi_tuong"], kq["giong_van"], csdl.bay_gio(), ma))


def xac_nhan_de_xuat(ma: str) -> dict:
    lay_trang(ma)
    with csdl.ket_noi() as db:
        db.execute("UPDATE trang SET de_xuat_ai = 0, sua_luc = ? WHERE id = ?", (csdl.bay_gio(), ma))
    return lay_trang(ma)


def xoa_trang(ma: str) -> None:
    t = lay_trang(ma)
    with csdl.ket_noi() as db:
        if t["dich_dang_id"]:                                       # nhớ để tự nhập không tạo lại Page vừa xoá
            bo = dich_da_bo() | {t["dich_dang_id"]}
            csdl.ghi_cai_dat(db, "fb_da_bo", json.dumps(sorted(bo)))
        mo = db.execute("SELECT 1 FROM lan_chay WHERE trang_id = ? AND trang_thai IN ('cho', 'chay') LIMIT 1", (ma,)).fetchone()
        if mo:
            raise HTTPException(409, "Page đang có việc chạy, hãy chờ xong hoặc huỷ trước khi xoá.")
        bai = [r["id"] for r in db.execute("SELECT id FROM bai WHERE trang_id = ?", (ma,))]
        db.execute("DELETE FROM trang WHERE id = ?", (ma,))           # ON DELETE CASCADE: kế hoạch, bài, phiên bản, ảnh
        db.execute("DELETE FROM lan_chay WHERE trang_id = ?", (ma,))
    for b in bai:
        shutil.rmtree(_thu_muc_anh_bai(b), ignore_errors=True)
    _tep_anh_mau(ma).unlink(missing_ok=True)


# ---------------------------------------------------------------- nhóm cuộc trò chuyện riêng của Page

# Mỗi Page có MỘT cuộc trò chuyện riêng cho mỗi AI (claude, chatgpt, gemini), dùng lại qua nhiều lượt: AI nhớ ngữ cảnh của Page và AutoReup không tạo cuộc mới mỗi lần gọi
# (tạo cuộc dồn dập dễ bị nhà cung cấp coi là spam). Cuộc quá dài làm AI lẫn và chậm nên tới giới hạn lượt thì tự mở cuộc mới thay thế.
AI_PHIEN = ("claude", "chatgpt", "gemini")
LUOT_TOI_DA = {"claude": 40, "chatgpt": 40, "gemini": 20}      # ảnh tốn nặng hơn chữ nên cuộc ảnh ngắn hơn


def phien_chat_dang_dung(trang_id: str, ai: str) -> str:
    """Link cuộc trò chuyện riêng của Page với `ai` để tiếp tục, hoặc "" (Page tắt chế độ này, chưa có, hoặc đã đủ lượt: lần gọi tới mở cuộc mới)."""
    with csdl.ket_noi() as db:
        r = db.execute("SELECT p.url, p.so_luot FROM phien_chat p JOIN trang t ON t.id = p.trang_id WHERE p.trang_id = ? AND p.ai = ? AND t.phien_rieng = 1", (trang_id, ai)).fetchone()
    return r["url"] if r and r["so_luot"] < LUOT_TOI_DA.get(ai, 30) else ""


def ghi_phien_chat(trang_id: str, ai: str, url: str) -> None:
    """Sau một lượt thành công: cùng link thì cộng lượt, link khác (cuộc mới) thì thay và đếm lại từ 1. Page tắt chế độ này hoặc không có link thì không ghi."""
    if not url or ai not in AI_PHIEN:
        return
    luc = csdl.bay_gio()
    try:
        with csdl.ket_noi() as db:
            if not db.execute("SELECT 1 FROM trang WHERE id = ? AND phien_rieng = 1", (trang_id,)).fetchone():
                return
            db.execute("INSERT INTO phien_chat (trang_id, ai, url, so_luot, tao_luc, dung_luc) VALUES (?, ?, ?, 1, ?, ?) ON CONFLICT(trang_id, ai) DO UPDATE SET "
                       "so_luot = CASE WHEN url = excluded.url THEN so_luot + 1 ELSE 1 END, tao_luc = CASE WHEN url = excluded.url THEN tao_luc ELSE excluded.tao_luc END, "
                       "url = excluded.url, dung_luc = excluded.dung_luc", (trang_id, ai, url, luc, luc))
    except sqlite3.IntegrityError:
        pass                                                    # Page vừa bị xoá giữa chừng


def cac_link_phien_chat(ai: str) -> list[str]:
    """Mọi link cuộc trò chuyện riêng đã nhớ của mọi Page với `ai` (để bộ dọn chat cũ không xoá chúng)."""
    with csdl.ket_noi() as db:
        return [r["url"] for r in db.execute("SELECT url FROM phien_chat WHERE ai = ? AND url != ''", (ai,))]


def ds_phien_chat(trang_id: str) -> list[dict]:
    lay_trang(trang_id)
    with csdl.ket_noi() as db:
        return csdl.cac_dong(db.execute("SELECT ai, url, so_luot, tao_luc, dung_luc FROM phien_chat WHERE trang_id = ? ORDER BY ai", (trang_id,)))


def xoa_phien_chat(trang_id: str, ai: str = "") -> list[dict]:
    """Bỏ cuộc trò chuyện riêng đã nhớ (lượt sau mở cuộc mới). `ai` rỗng: bỏ hết. Không xoá cuộc trên claude.ai / chatgpt.com / gemini."""
    lay_trang(trang_id)
    if ai and ai not in AI_PHIEN:
        raise HTTPException(400, "AI không hợp lệ.")
    with csdl.ket_noi() as db:
        if ai:
            db.execute("DELETE FROM phien_chat WHERE trang_id = ? AND ai = ?", (trang_id, ai))
        else:
            db.execute("DELETE FROM phien_chat WHERE trang_id = ?", (trang_id,))
    return ds_phien_chat(trang_id)


# ---------------------------------------------------------------- ảnh mẫu nhân vật (riêng từng Page)

ANH_MAU_TOI_DA_BYTE = 8 * 1024 * 1024
ANH_MAU_CANH_TOI_DA = 1280


def _tep_anh_mau(ma: str) -> Path:
    return ANH_DIR.parent / "anh_mau" / (re.sub(r"[^0-9a-zA-Z_-]", "", ma) + ".jpg")


def duong_dan_anh_mau(ma: str) -> Path | None:
    """Tệp ảnh mẫu nhân vật của Page, hoặc None khi chưa đặt."""
    t = lay_trang(ma)
    f = _tep_anh_mau(ma)
    return f if t["anh_mau"] and f.is_file() else None


def luu_anh_mau(ma: str, du_lieu: bytes) -> dict:
    """Đặt ảnh mẫu nhân vật của Page: kiểm là ảnh thật, đổi sang JPEG, thu nhỏ cạnh dài còn 1280 px (đính kèm cho AI tạo ảnh nên không cần lớn)."""
    lay_trang(ma)
    if not du_lieu:
        raise HTTPException(400, "Tệp rỗng.")
    if len(du_lieu) > ANH_MAU_TOI_DA_BYTE:
        raise HTTPException(413, "Ảnh quá lớn (tối đa 8 MB).")
    from io import BytesIO
    from PIL import Image
    try:
        with Image.open(BytesIO(du_lieu)) as im:
            im.load()
            im = im.convert("RGBA")
            nen = Image.new("RGB", im.size, (255, 255, 255))      # ảnh PNG trong suốt: đặt lên nền trắng
            nen.paste(im, mask=im.getchannel("A"))
            nen.thumbnail((ANH_MAU_CANH_TOI_DA, ANH_MAU_CANH_TOI_DA))
            f = _tep_anh_mau(ma)
            f.parent.mkdir(parents=True, exist_ok=True)
            nen.save(f, "JPEG", quality=90)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Tệp không phải ảnh hợp lệ (dùng JPG, PNG hoặc WEBP).") from None
    with csdl.ket_noi() as db:
        db.execute("UPDATE trang SET anh_mau = ?, sua_luc = ? WHERE id = ?", (csdl.bay_gio(), csdl.bay_gio(), ma))
    return lay_trang(ma)


def xoa_anh_mau(ma: str) -> dict:
    lay_trang(ma)
    _tep_anh_mau(ma).unlink(missing_ok=True)
    with csdl.ket_noi() as db:
        db.execute("UPDATE trang SET anh_mau = '', sua_luc = ? WHERE id = ?", (csdl.bay_gio(), ma))
    return lay_trang(ma)


# ---------------------------------------------------------------- kế hoạch

def ngay_cuoi(db, trang_id: str) -> str:
    r = db.execute("SELECT MAX(substr(b.gio_du_kien, 1, 10)) d FROM bai b JOIN ke_hoach k ON k.id = b.ke_hoach_id "
                   "WHERE b.trang_id = ? AND k.trang_thai = 'xong'", (trang_id,)).fetchone()
    return r["d"] or ""


def goi_y_bat_dau(trang_id: str, bay_gio: datetime | None = None) -> str:
    """Ngày bắt đầu hợp lý của kế hoạch kế tiếp: ngay sau kế hoạch cuối; chưa có thì hôm nay (hoặc ngày mai nếu đã quá giờ đăng cuối)."""
    bg = bay_gio or datetime.now()
    t = lay_trang(trang_id)
    with csdl.ket_noi() as db:
        cuoi = ngay_cuoi(db, trang_id)
    hom_nay = bg.date()
    if cuoi:
        return max(hom_nay, date.fromisoformat(cuoi) + timedelta(days=1)).isoformat()
    gio_cuoi = t["khung_gio"].split(",")[-1]
    return (hom_nay if bg.strftime("%H:%M") < gio_cuoi else hom_nay + timedelta(days=1)).isoformat()


def tao_ke_hoach(trang_id: str, bat_dau: str, nguon: str = "tay") -> dict:
    t = lay_trang(trang_id)
    try:
        date.fromisoformat(bat_dau)
    except ValueError:
        raise HTTPException(400, "Ngày bắt đầu sai định dạng (cần YYYY-MM-DD).") from None
    ma = tao_ma_moi()
    with csdl.ket_noi() as db:
        if db.execute("SELECT 1 FROM ke_hoach WHERE trang_id = ? AND trang_thai = 'dang_lap'", (trang_id,)).fetchone():
            raise HTTPException(409, "Page này đang lập một kế hoạch, hãy chờ xong.")
        db.execute("INSERT INTO ke_hoach (id, trang_id, bat_dau, so_ngay, so_bai_ngay, nguon, kieu_bai, tao_luc) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (ma, trang_id, bat_dau, t["so_ngay"], t["so_bai_ngay"], nguon, t["kieu_bai"], csdl.bay_gio()))
    return lay_ke_hoach(ma, voi_bai=False)


def luu_ke_hoach(ke_hoach_id: str, bai: list[dict], canh_bao: str, chat_url: str, ai: str = "") -> None:
    """Ghi các bài của kế hoạch (đã đọc từ câu trả lời) và đánh dấu xong. Giờ dự kiến theo `khung_gio` của Page tại lúc lập."""
    with csdl.ket_noi() as db:
        k = csdl.dong(db.execute("SELECT * FROM ke_hoach WHERE id = ?", (ke_hoach_id,)).fetchone())
        if k is None:
            raise khong_thay("kế hoạch")
        gio = csdl.dong(db.execute("SELECT khung_gio FROM trang WHERE id = ?", (k["trang_id"],)).fetchone())["khung_gio"].split(",")
        bat_dau, luc = date.fromisoformat(k["bat_dau"]), csdl.bay_gio()
        for b in bai:
            ngay = (bat_dau + timedelta(days=b["ngay"] - 1)).isoformat()
            g = gio[min(b["stt"] - 1, len(gio) - 1)]
            db.execute("INSERT INTO bai (id, ke_hoach_id, trang_id, ma, ngay, stt, gio_du_kien, chu_de, tieu_de_du_kien, goc_trien_khai, "
                       "dang_bai, muc_tieu, tao_luc, sua_luc) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (tao_ma_moi(), ke_hoach_id, k["trang_id"], b["ma"], b["ngay"], b["stt"], f"{ngay}T{g}", b["chu_de"], b["tieu_de"],
                        b["goc_trien_khai"], b["dang_bai"], b["muc_tieu"], luc, luc))
        db.execute("UPDATE ke_hoach SET trang_thai = 'xong', canh_bao = ?, chat_url = ?, ai = ?, loi = '', xong_luc = ? WHERE id = ?",
                   (canh_bao, chat_url, ai, luc, ke_hoach_id))


def loi_ke_hoach(ke_hoach_id: str, thong_bao: str) -> None:
    with csdl.ket_noi() as db:
        db.execute("UPDATE ke_hoach SET trang_thai = 'loi', loi = ?, xong_luc = ? WHERE id = ?", (thong_bao[:1500], csdl.bay_gio(), ke_hoach_id))


def lay_ke_hoach(ma: str, voi_bai: bool = True) -> dict:
    with csdl.ket_noi() as db:
        k = csdl.dong(db.execute("SELECT * FROM ke_hoach WHERE id = ?", (ma,)).fetchone())
        if k is None:
            raise khong_thay("kế hoạch")
        if voi_bai:
            k["bai"] = csdl.cac_dong(db.execute(_SELECT_BAI + " WHERE b.ke_hoach_id = ? ORDER BY b.ngay, b.stt", (ma,)))
    return k


def ds_ke_hoach(trang_id: str | None = None) -> list[dict]:
    sql = ("SELECT k.*, t.ten AS ten_trang, COUNT(b.id) AS tong, SUM(b.trang_thai IN ('da_viet', 'da_duyet', 'da_dang')) AS da_viet, "
           "SUM(b.anh_trang_thai = 'xong') AS co_anh, SUM(b.trang_thai = 'da_dang') AS da_dang "
           "FROM ke_hoach k JOIN trang t ON t.id = k.trang_id LEFT JOIN bai b ON b.ke_hoach_id = k.id")
    tham = ()
    if trang_id:
        sql += " WHERE k.trang_id = ?"
        tham = (trang_id,)
    with csdl.ket_noi() as db:
        return csdl.cac_dong(db.execute(sql + " GROUP BY k.id ORDER BY k.bat_dau DESC, k.tao_luc DESC", tham))


def xoa_ke_hoach(ma: str) -> None:
    k = lay_ke_hoach(ma, voi_bai=False)
    if k["trang_thai"] == "dang_lap":
        raise HTTPException(409, "Kế hoạch đang được lập, hãy chờ xong.")
    with csdl.ket_noi() as db:
        if db.execute("SELECT 1 FROM bai WHERE ke_hoach_id = ? AND trang_thai = 'dang_viet' LIMIT 1", (ma,)).fetchone():
            raise HTTPException(409, "Kế hoạch đang có bài được viết, hãy chờ xong hoặc huỷ trước.")
        bai = [r["id"] for r in db.execute("SELECT id FROM bai WHERE ke_hoach_id = ?", (ma,))]
        db.execute("DELETE FROM ke_hoach WHERE id = ?", (ma,))
    for b in bai:
        shutil.rmtree(_thu_muc_anh_bai(b), ignore_errors=True)


# ---------------------------------------------------------------- bài

_SELECT_BAI = ("SELECT b.*, t.ten AS ten_trang, t.nen_tang, k.bat_dau AS ke_hoach_bat_dau, "
               "(SELECT id FROM anh_bai a WHERE a.bai_id = b.id AND a.chon = 1) AS anh_id, t.dich_dang_id, t.tu_dang AS trang_tu_dang, k.kieu_bai AS kieu_bai, t.phu_de_do AS trang_phu_de_do "
               "FROM bai b JOIN trang t ON t.id = b.trang_id JOIN ke_hoach k ON k.id = b.ke_hoach_id")


def ds_bai(trang_id: str = "", ke_hoach_id: str = "", trang_thai: str = "", ngay: str = "", tu_khoa: str = "",
           anh: str = "", gioi_han: int = 200, bo_qua: int = 0) -> dict:
    """Danh sách bài đã lọc. `ngay`: YYYY-MM-DD theo giờ đăng dự kiến. `anh`: trạng thái ảnh. Trả {tong, bai}."""
    dk, tham = [], []
    for cot, v in (("b.trang_id", trang_id), ("b.ke_hoach_id", ke_hoach_id), ("b.trang_thai", trang_thai), ("b.anh_trang_thai", anh)):
        if v:
            dk.append(f"{cot} = ?")
            tham.append(v)
    if ngay:
        dk.append("substr(b.gio_du_kien, 1, 10) = ?")
        tham.append(ngay)
    if tu_khoa.strip():
        like = "%" + tu_khoa.strip().replace("%", r"\%").replace("_", r"\_") + "%"
        dk.append("(b.chu_de LIKE ? ESCAPE '\\' OR b.tieu_de LIKE ? ESCAPE '\\' OR b.noi_dung LIKE ? ESCAPE '\\' OR b.ma LIKE ? ESCAPE '\\')")
        tham += [like] * 4
    where = (" WHERE " + " AND ".join(dk)) if dk else ""
    with csdl.ket_noi() as db:
        tong = db.execute("SELECT COUNT(*) n FROM bai b" + where, tham).fetchone()["n"]
        bai = csdl.cac_dong(db.execute(_SELECT_BAI + where + " ORDER BY b.gio_du_kien, b.ma LIMIT ? OFFSET ?",
                                       (*tham, max(1, min(gioi_han, 500)), max(0, bo_qua))))
    return {"tong": tong, "bai": bai}


def lay_bai(ma: str, day_du: bool = True) -> dict:
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute(_SELECT_BAI + " WHERE b.id = ?", (ma,)).fetchone())
        if b is None:
            raise khong_thay("bài viết")
        if day_du:
            b["phien_ban"] = csdl.cac_dong(db.execute("SELECT id, so, tieu_de, noi_dung, hashtags, nguon, tao_luc FROM phien_ban WHERE bai_id = ? ORDER BY so DESC", (ma,)))
            b["anh"] = csdl.cac_dong(db.execute("SELECT id, so, nguon, chon, tao_luc, tep FROM anh_bai WHERE bai_id = ? ORDER BY so DESC", (ma,)))
            for a in b["anh"]:                                # `co_goc`: còn bản gốc chưa có phụ đề (ảnh do AutoReup vẽ phụ đề) nên vẽ lại phụ đề được; không lộ đường dẫn
                a["co_goc"] = (ANH_DIR / anh_phu_de.ten_anh_goc(a.pop("tep"))).is_file()
    return b


def _them_phien_ban(db, bai_id: str, tieu_de: str, noi_dung: str, hashtags: str, nguon: str) -> int:
    so = (db.execute("SELECT COALESCE(MAX(so), 0) + 1 n FROM phien_ban WHERE bai_id = ?", (bai_id,)).fetchone()["n"])
    db.execute("INSERT INTO phien_ban (bai_id, so, tieu_de, noi_dung, hashtags, nguon, tao_luc) VALUES (?, ?, ?, ?, ?, ?, ?)",
               (bai_id, so, tieu_de, noi_dung, hashtags, nguon, csdl.bay_gio()))
    return so


def sua_bai(ma: str, d: dict) -> dict:
    """Sửa tay các trường của bài. Sửa `noi_dung` thì tạo một phiên bản 'tay' (và đưa bài chưa viết lên 'đã viết')."""
    cu = lay_bai(ma, day_du=False)
    ch = {k: (" ".join(str(v).split()) if k in ("chu_de", "tieu_de", "tieu_de_du_kien", "dang_bai", "muc_tieu", "phu_de", "canh_anh") else str(v).strip())
          for k, v in d.items() if k in _TRUONG_BAI_SUA and v is not None}
    if "gio_du_kien" in ch:
        try:
            datetime.strptime(ch["gio_du_kien"], "%Y-%m-%dT%H:%M")
        except ValueError:
            raise HTTPException(400, "Giờ đăng dự kiến sai định dạng (cần YYYY-MM-DDTHH:MM).") from None
    if "chu_de" in ch and not ch["chu_de"]:
        raise HTTPException(400, "Chủ đề không được để trống.")
    if len(ch.get("phu_de", "")) > anh_phu_de.CHU_TOI_DA:
        raise HTTPException(400, f"Phụ đề quá dài (tối đa {anh_phu_de.CHU_TOI_DA} ký tự): hãy rút gọn thành một câu chốt.")
    noi_dung = d.get("noi_dung")
    with csdl.ket_noi() as db:
        if cu["trang_thai"] == "dang_viet":
            raise HTTPException(409, "Bài đang được viết, hãy chờ xong rồi sửa.")
        if noi_dung is not None and noi_dung.strip() != cu["noi_dung"].strip():
            nd = noi_dung.strip()
            if not nd:
                raise HTTPException(400, "Nội dung bài không được để trống.")
            ch["noi_dung"] = nd
            if "tieu_de" not in ch:
                ch["tieu_de"] = cu["tieu_de"]
            _them_phien_ban(db, ma, ch["tieu_de"], nd, ch.get("hashtags", cu["hashtags"]), "tay")
            if cu["trang_thai"] in ("chua_viet", "loi"):
                ch["trang_thai"] = "da_viet"
                ch["viet_luc"] = csdl.bay_gio()
        if ch:
            db.execute(f"UPDATE bai SET {', '.join(k + ' = ?' for k in ch)}, sua_luc = ? WHERE id = ?", (*ch.values(), csdl.bay_gio(), ma))
    return lay_bai(ma)


def doi_trang_thai(ma: str, trang_thai: str) -> dict:
    if trang_thai not in csdl.TRANG_THAI_TU_DAT:
        raise HTTPException(400, "Trạng thái không hợp lệ.")
    cu = lay_bai(ma, day_du=False)
    if cu["trang_thai"] == "dang_viet":
        raise HTTPException(409, "Bài đang được viết, hãy chờ xong.")
    if trang_thai in ("da_viet", "da_duyet", "da_dang") and not cu["noi_dung"].strip():
        raise HTTPException(409, "Bài chưa có nội dung nên không thể đặt trạng thái này.")
    luc = csdl.bay_gio()
    cot = {"trang_thai": trang_thai, "loi": "", "so_lan_loi": 0, "thu_lai_luc": ""}
    if trang_thai == "da_duyet":
        cot["duyet_luc"] = luc
    if trang_thai == "da_dang":
        cot["dang_luc"] = luc
    if trang_thai in ("chua_viet", "da_viet"):
        cot.update(duyet_luc="", dang_luc="")
    with csdl.ket_noi() as db:
        db.execute(f"UPDATE bai SET {', '.join(k + ' = ?' for k in cot)}, sua_luc = ? WHERE id = ?", (*cot.values(), luc, ma))
    return lay_bai(ma)


def dat_dang_viet(ma: str) -> None:
    """Đánh dấu bài đang được viết (gọi lúc xếp hàng). 409 nếu bài đang viết hoặc đã duyệt/đăng (phải đổi trạng thái trước khi viết lại)."""
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT trang_thai FROM bai WHERE id = ?", (ma,)).fetchone())
        if b is None:
            raise khong_thay("bài viết")
        if b["trang_thai"] == "dang_viet":
            raise HTTPException(409, "Bài này đang được viết.")
        if b["trang_thai"] in ("da_duyet", "da_dang"):
            raise HTTPException(409, "Bài đã duyệt hoặc đã đăng: hãy đặt lại 'Đã viết' trước khi viết lại.")
        db.execute("UPDATE bai SET trang_thai = 'dang_viet', loi = '', sua_luc = ? WHERE id = ?", (csdl.bay_gio(), ma))


def luu_bai_viet(ma: str, kq: dict, chat_url: str, ai: str = "") -> None:
    luc = csdl.bay_gio()
    with csdl.ket_noi() as db:
        _them_phien_ban(db, ma, kq["tieu_de"], kq["noi_dung"], kq["hashtags"], "ai")
        db.execute("UPDATE bai SET trang_thai = 'da_viet', tieu_de = ?, noi_dung = ?, hashtags = ?, phu_de = ?, canh_anh = ?, so_lan_viet = so_lan_viet + 1, so_lan_loi = 0, "
                   "loi = '', thu_lai_luc = '', chat_url = ?, ai_viet = ?, viet_luc = ?, sua_luc = ?, duyet_luc = '', dang_luc = '' WHERE id = ?",
                   (kq["tieu_de"], kq["noi_dung"], kq["hashtags"], kq.get("phu_de", ""), kq.get("canh", ""), chat_url, ai, luc, luc, ma))


def loi_viet_bai(ma: str, thong_bao: str, tu_dong: bool, toi_da: int, nghi_phut: int = 0, dem: bool = True) -> None:
    """Viết lỗi. `tu_dong` (lịch chạy): bài về 'chưa viết' để thử lại sau `nghi_phut` phút, tới `toi_da` lần lỗi thì thành 'lỗi'; `dem` False (hết lượt
    của Claude) thì không tính lần lỗi. Bấm tay (`tu_dong` False): 'lỗi' ngay để người dùng thấy và tự thử lại (đã có bản cũ thì giữ 'đã viết')."""
    luc = datetime.now()
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT so_lan_loi, noi_dung FROM bai WHERE id = ?", (ma,)).fetchone())
        if b is None:
            return
        n = b["so_lan_loi"] + (1 if (tu_dong and dem) else 0)
        tt = "chua_viet" if (tu_dong and n < toi_da) else "loi"
        if tt == "loi" and b["noi_dung"].strip():
            tt = "da_viet"
        thu_lai = (luc + timedelta(minutes=nghi_phut)).strftime("%Y-%m-%dT%H:%M:%S") if (nghi_phut and tt == "chua_viet") else ""
        db.execute("UPDATE bai SET trang_thai = ?, loi = ?, so_lan_loi = ?, thu_lai_luc = ?, sua_luc = ? WHERE id = ?",
                   (tt, thong_bao[:1500], n, thu_lai, luc.strftime("%Y-%m-%dT%H:%M:%S"), ma))


def huy_viet_bai(ma: str) -> None:
    """Huỷ khi bài còn chờ viết: về 'chưa viết' (chưa từng có nội dung) hoặc 'đã viết' (đang viết lại), không ghi lỗi."""
    with csdl.ket_noi() as db:
        db.execute("UPDATE bai SET trang_thai = CASE WHEN noi_dung <> '' THEN 'da_viet' ELSE 'chua_viet' END, loi = '', sua_luc = ? "
                   "WHERE id = ? AND trang_thai = 'dang_viet'", (csdl.bay_gio(), ma))


def khoi_phuc_phien_ban(ma: str, so: int) -> dict:
    with csdl.ket_noi() as db:
        p = csdl.dong(db.execute("SELECT * FROM phien_ban WHERE bai_id = ? AND so = ?", (ma, so)).fetchone())
        if p is None:
            raise khong_thay("phiên bản")
        b = csdl.dong(db.execute("SELECT trang_thai FROM bai WHERE id = ?", (ma,)).fetchone())
        if b["trang_thai"] == "dang_viet":
            raise HTTPException(409, "Bài đang được viết, hãy chờ xong.")
        _them_phien_ban(db, ma, p["tieu_de"], p["noi_dung"], p["hashtags"], "tay")
        db.execute("UPDATE bai SET tieu_de = ?, noi_dung = ?, hashtags = ?, sua_luc = ? WHERE id = ?", (p["tieu_de"], p["noi_dung"], p["hashtags"], csdl.bay_gio(), ma))
    return lay_bai(ma)


# ---------------------------------------------------------------- ảnh

def _thu_muc_anh_bai(bai_id: str) -> Path:
    return ANH_DIR / re.sub(r"[^0-9a-zA-Z_-]", "", bai_id)


def duong_dan_anh(anh_id: int) -> Path:
    """Đường dẫn file ảnh theo mã ảnh; luôn nằm trong thư mục ảnh (đường dẫn lưu trong CSDL không được tin tuyệt đối)."""
    with csdl.ket_noi() as db:
        r = db.execute("SELECT bai_id, tep FROM anh_bai WHERE id = ?", (anh_id,)).fetchone()
    if r is None:
        raise khong_thay("ảnh")
    p = (ANH_DIR / r["tep"]).resolve()
    if ANH_DIR.resolve() not in p.parents or not p.is_file():
        raise khong_thay("file ảnh")
    return p


def duong_dan_anh_moi(bai_id: str) -> tuple[Path, str, int]:
    """(đường dẫn tuyệt đối, đường dẫn tương đối lưu CSDL, số thứ tự) cho ảnh mới của bài."""
    with csdl.ket_noi() as db:
        so = db.execute("SELECT COALESCE(MAX(so), 0) + 1 n FROM anh_bai WHERE bai_id = ?", (bai_id,)).fetchone()["n"]
    thu_muc = _thu_muc_anh_bai(bai_id)
    thu_muc.mkdir(parents=True, exist_ok=True)
    tuong_doi = f"{thu_muc.name}/{so}.jpg"
    return ANH_DIR / tuong_doi, tuong_doi, so


def duong_dan_anh_goc(anh_id: int) -> Path | None:
    """Bản gốc KHÔNG phụ đề của một ảnh do AutoReup vẽ phụ đề (xem `anh_phu_de`); None nếu ảnh không có bản gốc (AI vẽ luôn phụ đề, hoặc kiểu bài dài)."""
    with csdl.ket_noi() as db:
        r = db.execute("SELECT tep FROM anh_bai WHERE id = ?", (anh_id,)).fetchone()
    if r is None:
        return None
    p = (ANH_DIR / anh_phu_de.ten_anh_goc(r["tep"])).resolve()
    return p if ANH_DIR.resolve() in p.parents and p.is_file() else None


def dat_dang_tao_anh(bai_id: str) -> None:
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT trang_thai, anh_trang_thai, noi_dung FROM bai WHERE id = ?", (bai_id,)).fetchone())
        if b is None:
            raise khong_thay("bài viết")
        if not b["noi_dung"].strip():
            raise HTTPException(409, "Bài chưa có nội dung nên chưa tạo được ảnh.")
        if b["anh_trang_thai"] == "dang_tao":
            raise HTTPException(409, "Bài này đang được tạo ảnh.")
        db.execute("UPDATE bai SET anh_trang_thai = 'dang_tao', anh_loi = '', sua_luc = ? WHERE id = ?", (csdl.bay_gio(), bai_id))


def luu_anh(bai_id: str, tuong_doi: str, so: int, nguon: str) -> None:
    luc = csdl.bay_gio()
    with csdl.ket_noi() as db:
        db.execute("UPDATE anh_bai SET chon = 0 WHERE bai_id = ?", (bai_id,))
        db.execute("INSERT INTO anh_bai (bai_id, so, tep, nguon, chon, tao_luc) VALUES (?, ?, ?, ?, 1, ?)", (bai_id, so, tuong_doi, nguon, luc))
        db.execute("UPDATE bai SET anh_trang_thai = 'xong', anh_loi = '', anh_so_lan_loi = 0, anh_thu_lai_luc = '', sua_luc = ? WHERE id = ?", (luc, bai_id))


def loi_anh(bai_id: str, thong_bao: str, tu_dong: bool, toi_da: int, nghi_phut: int = 0, dem: bool = True) -> None:
    """Tạo ảnh lỗi. Đã có ảnh cũ thì giữ trạng thái 'xong' (chỉ ghi lỗi của lần tạo lại). Chưa có ảnh: lịch tự chạy (`tu_dong`) thì về 'chưa'
    để thử lại sau `nghi_phut` phút tới `toi_da` lần lỗi (`dem` False: không tính lần, ví dụ Gemini hết hạn mức); bấm tay thì 'lỗi' ngay."""
    luc = datetime.now()
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT anh_so_lan_loi, (SELECT COUNT(*) FROM anh_bai WHERE bai_id = bai.id) AS co_anh FROM bai WHERE id = ?", (bai_id,)).fetchone())
        if b is None:
            return
        n = b["anh_so_lan_loi"] + (1 if (tu_dong and dem) else 0)
        tt = "xong" if b["co_anh"] else ("chua" if (tu_dong and n < toi_da) else "loi")
        thu_lai = (luc + timedelta(minutes=nghi_phut)).strftime("%Y-%m-%dT%H:%M:%S") if (nghi_phut and tt == "chua") else ""
        db.execute("UPDATE bai SET anh_trang_thai = ?, anh_loi = ?, anh_so_lan_loi = ?, anh_thu_lai_luc = ?, sua_luc = ? WHERE id = ?",
                   (tt, thong_bao[:1500], n, thu_lai, luc.strftime("%Y-%m-%dT%H:%M:%S"), bai_id))


def huy_anh(bai_id: str) -> None:
    with csdl.ket_noi() as db:
        db.execute("UPDATE bai SET anh_trang_thai = CASE WHEN EXISTS (SELECT 1 FROM anh_bai a WHERE a.bai_id = bai.id) THEN 'xong' ELSE 'chua' END, "
                   "anh_loi = '', sua_luc = ? WHERE id = ? AND anh_trang_thai = 'dang_tao'", (csdl.bay_gio(), bai_id))


def chon_anh(bai_id: str, anh_id: int) -> dict:
    with csdl.ket_noi() as db:
        if not db.execute("SELECT 1 FROM anh_bai WHERE id = ? AND bai_id = ?", (anh_id, bai_id)).fetchone():
            raise khong_thay("ảnh")
        db.execute("UPDATE anh_bai SET chon = (id = ?) WHERE bai_id = ?", (anh_id, bai_id))
    return lay_bai(bai_id)


def xoa_anh(bai_id: str, anh_id: int) -> dict:
    with csdl.ket_noi() as db:
        a = csdl.dong(db.execute("SELECT * FROM anh_bai WHERE id = ? AND bai_id = ?", (anh_id, bai_id)).fetchone())
        if a is None:
            raise khong_thay("ảnh")
        db.execute("DELETE FROM anh_bai WHERE id = ?", (anh_id,))
        con = db.execute("SELECT id FROM anh_bai WHERE bai_id = ? ORDER BY so DESC LIMIT 1", (bai_id,)).fetchone()
        if con and a["chon"]:
            db.execute("UPDATE anh_bai SET chon = 1 WHERE id = ?", (con["id"],))
        if not con:
            db.execute("UPDATE bai SET anh_trang_thai = 'chua', anh_loi = '' WHERE id = ?", (bai_id,))
    for tep in (a["tep"], anh_phu_de.ten_anh_goc(a["tep"])):          # file ảnh và bản gốc không phụ đề (nếu có)
        try:
            (ANH_DIR / tep).unlink()
        except OSError:
            pass
    return lay_bai(bai_id)


def bo_qua_anh(bai_id: str, bo: bool) -> dict:
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT anh_trang_thai, (SELECT COUNT(*) FROM anh_bai WHERE bai_id = bai.id) co_anh FROM bai WHERE id = ?", (bai_id,)).fetchone())
        if b is None:
            raise khong_thay("bài viết")
        if b["anh_trang_thai"] == "dang_tao":
            raise HTTPException(409, "Bài đang được tạo ảnh, hãy chờ xong.")
        db.execute("UPDATE bai SET anh_trang_thai = ?, anh_loi = '', anh_so_lan_loi = 0, anh_thu_lai_luc = '' WHERE id = ?",
                   ("bo_qua" if bo else ("xong" if b["co_anh"] else "chua"), bai_id))
    return lay_bai(bai_id)


# ---------------------------------------------------------------- đăng bài lên Facebook

def duong_dan_chay_thu(bai_id: str) -> Path | None:
    """Ảnh chụp khung soạn bài của Facebook lúc chạy thử dừng trước nút Đăng; None nếu chưa có."""
    p = _thu_muc_anh_bai(bai_id) / "chay_thu.png"
    return p if p.is_file() else None


def duong_dan_chay_thu_moi(bai_id: str) -> Path:
    """Nơi ghi ảnh chụp lần chạy thử (tạo thư mục nếu cần; ghi đè lần trước)."""
    p = _thu_muc_anh_bai(bai_id) / "chay_thu.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def dat_cho_dang(bai_id: str, chay_thu: bool, cho_chua_duyet: bool = False, nguon: str = "tay") -> dict:
    """Kiểm điều kiện rồi đánh dấu bài đang chờ đăng (một giao dịch, nên hai lệnh cùng lúc không đăng hai lần). 409 kèm lý do khi chưa được.
    Đăng THẬT: bài phải ĐÃ DUYỆT (`cho_chua_duyet` chỉ do công tắc "cả bài chưa duyệt" của Page đặt, thì bài đã viết cũng được). Chạy thử: bài đã viết là đủ.
    Bài có dấu `da_bam` thì KHÔNG đăng lại (có thể đã lên): người dùng phải xác nhận bằng `xac_nhan_dang`. Trả thông tin bài, Page và ảnh."""
    with csdl.ket_noi() as db:
        r = csdl.dong(db.execute(
            "SELECT b.id, b.trang_id, b.trang_thai, b.noi_dung, b.dang_trang_thai, t.dich_dang_id, t.ten AS ten_trang, "
            "(SELECT id FROM anh_bai a WHERE a.bai_id = b.id AND a.chon = 1) AS anh_id FROM bai b JOIN trang t ON t.id = b.trang_id WHERE b.id = ?", (bai_id,)).fetchone())
        if r is None:
            raise khong_thay("bài viết")
        st = r["dang_trang_thai"]
        if st in ("cho", "dang"):
            raise HTTPException(409, "Bài này đang được đăng.")
        if st == "da_bam":
            raise HTTPException(409, "Lần trước đã bấm Đăng nhưng chưa rõ bài đã lên chưa: hãy kiểm tra Facebook rồi xác nhận \"Đã lên rồi\" hoặc \"Chưa lên\".")
        if st == "da_dang" or r["trang_thai"] == "da_dang":
            raise HTTPException(409, "Bài này đã được đăng.")
        if not r["dich_dang_id"]:
            raise HTTPException(409, "Page chưa liên kết với Nơi đăng Facebook: nhập Page Facebook từ Nơi đăng trước.")
        if not r["noi_dung"].strip():
            raise HTTPException(409, "Bài chưa có nội dung.")
        if "@@@" in r["noi_dung"]:
            raise HTTPException(409, "Chữ của bài còn dấu nội bộ \"@@@...@@@\" (AutoReup dùng nó để tách bài khỏi câu trả lời của AI): hãy xoá các dòng đó trong khung bài rồi đăng.")
        if not r["anh_id"]:
            raise HTTPException(409, "Bài chưa có ảnh: bộ đăng cần ít nhất một ảnh (tạo ảnh hoặc chọn ảnh trước).")
        if chay_thu:
            if r["trang_thai"] not in ("da_viet", "da_duyet"):
                raise HTTPException(409, "Chỉ chạy thử đăng được bài đã viết.")
        elif not (r["trang_thai"] == "da_duyet" or (cho_chua_duyet and r["trang_thai"] == "da_viet")):
            raise HTTPException(409, "Chỉ đăng bài ĐÃ DUYỆT: hãy đọc lại bài rồi bấm Duyệt.")
        db.execute("UPDATE bai SET dang_trang_thai = 'cho', dang_loi = '', dang_buoc = 'Đang chờ tới lượt...', dang_nguon = ?, dang_chay_thu = ?, sua_luc = ? WHERE id = ?",
                   (nguon, 1 if chay_thu else 0, csdl.bay_gio(), bai_id))
    return r


def dat_buoc_dang(bai_id: str, buoc: str, da_bam: bool = False) -> None:
    """Ghi tiến độ đăng. `da_bam` (vừa bấm nút Đăng cuối) được ghi bền NGAY và không bao giờ bị ghi đè về 'dang'."""
    with csdl.ket_noi() as db:
        db.execute("UPDATE bai SET dang_trang_thai = CASE WHEN ? = 1 OR dang_trang_thai = 'da_bam' THEN 'da_bam' ELSE 'dang' END, dang_buoc = ?, sua_luc = ? WHERE id = ?",
                   (1 if da_bam else 0, buoc[:300], csdl.bay_gio(), bai_id))


def ket_qua_dang(bai_id: str, kieu: str, thong_bao: str = "") -> None:
    """`kieu`: "da_dang" (bài lên rồi), "chay_thu" (dừng trước nút Đăng; ghi dấu đã chạy thử cho cả Page để mở khoá Tự đăng), "loi" (lỗi: đã bấm Đăng thì giữ 'da_bam')."""
    luc = csdl.bay_gio()
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT dang_trang_thai, trang_id FROM bai WHERE id = ?", (bai_id,)).fetchone())
        if b is None:
            return
        if kieu == "da_dang":
            db.execute("UPDATE bai SET trang_thai = 'da_dang', dang_trang_thai = 'da_dang', dang_loi = '', dang_buoc = 'Đã đăng', dang_luc = ?, sua_luc = ? WHERE id = ?", (luc, luc, bai_id))
        elif kieu == "chay_thu":
            db.execute("UPDATE bai SET dang_trang_thai = 'chay_thu', dang_loi = '', dang_buoc = ?, chay_thu_luc = ?, sua_luc = ? WHERE id = ?", (thong_bao[:300], luc, luc, bai_id))
            db.execute("UPDATE trang SET chay_thu_luc = ? WHERE id = ?", (luc, b["trang_id"]))
        else:
            tt = "da_bam" if b["dang_trang_thai"] == "da_bam" else "loi"
            db.execute("UPDATE bai SET dang_trang_thai = ?, dang_loi = ?, sua_luc = ? WHERE id = ?", (tt, thong_bao[:1500], luc, bai_id))


def xac_nhan_dang(bai_id: str, da_len: bool) -> dict:
    """Người dùng đã xem Facebook: bài lên rồi (`da_len`) thì đánh dấu đã đăng; chưa lên thì mở khoá cho đăng lại. Chỉ dùng khi bài đang ở dấu `da_bam`."""
    luc = csdl.bay_gio()
    with csdl.ket_noi() as db:
        b = csdl.dong(db.execute("SELECT dang_trang_thai FROM bai WHERE id = ?", (bai_id,)).fetchone())
        if b is None:
            raise khong_thay("bài viết")
        if b["dang_trang_thai"] != "da_bam":
            raise HTTPException(409, "Chỉ xác nhận được bài đang ở trạng thái \"cần kiểm tra Facebook\".")
        if da_len:
            db.execute("UPDATE bai SET trang_thai = 'da_dang', dang_trang_thai = 'da_dang', dang_loi = '', dang_buoc = 'Bạn đã xác nhận bài đã lên', dang_luc = ?, sua_luc = ? WHERE id = ?", (luc, luc, bai_id))
        else:
            db.execute("UPDATE bai SET dang_trang_thai = '', dang_loi = '', dang_buoc = '', sua_luc = ? WHERE id = ?", (luc, bai_id))
    return lay_bai(bai_id)


def huy_dang(bai_id: str) -> None:
    """Huỷ khi bài còn chờ tới lượt đăng (chưa mở trình duyệt)."""
    with csdl.ket_noi() as db:
        db.execute("UPDATE bai SET dang_trang_thai = '', dang_buoc = '', dang_loi = '', sua_luc = ? WHERE id = ? AND dang_trang_thai = 'cho'", (csdl.bay_gio(), bai_id))


# ---------------------------------------------------------------- mẫu prompt

# Mọi loại prompt đều có mẫu chung; trừ "đề xuất Page" (chưa có Page để gắn), các loại còn lại cho phép Page ghi đè bản riêng.
LOAI_RIENG_TRANG = tuple(x for x in pr.LOAI if x != "de_xuat_trang")


def _kiem_tra_pham_vi(loai: str, trang_id: str) -> None:
    if loai not in pr.LOAI:
        raise khong_thay("loại prompt")
    if trang_id:
        if loai not in LOAI_RIENG_TRANG:
            raise HTTPException(400, "Prompt đề xuất Page là mẫu chung, không có bản riêng theo Page.")
        lay_trang(trang_id)                                 # 404 khi Page không có


def lay_mau(loai: str, trang_id: str = "") -> dict:
    """Mẫu prompt. `trang_id` rỗng: mẫu CHUNG (bản đã sửa hoặc mặc định). Có `trang_id`: bản RIÊNG của Page nếu có, không thì rơi về mẫu chung;
    `tuy_chinh` luôn nói về phạm vi đang xem (Page có bản riêng chưa / mẫu chung đã sửa chưa), `chung_tuy_chinh` nói về mẫu chung."""
    _kiem_tra_pham_vi(loai, trang_id)
    with csdl.ket_noi() as db:
        chung = csdl.dong(db.execute("SELECT noi_dung, phien_ban, sua_luc FROM mau_prompt WHERE loai = ?", (loai,)).fetchone())
        rieng = csdl.dong(db.execute("SELECT noi_dung, phien_ban, sua_luc FROM mau_prompt_trang WHERE trang_id = ? AND loai = ?", (trang_id, loai)).fetchone()) if trang_id else None
    hien = rieng or chung
    return {"loai": loai, "trang_id": trang_id, "pham_vi": "trang" if trang_id else "chung",
            "noi_dung": hien["noi_dung"] if hien else pr.MAC_DINH[loai], "mac_dinh": pr.MAC_DINH[loai],
            "tuy_chinh": (rieng is not None) if trang_id else (chung is not None), "chung_tuy_chinh": chung is not None,
            "phien_ban": hien["phien_ban"] if hien else 0, "sua_luc": hien["sua_luc"] if hien else "",
            "bien": pr.BIEN[loai], "dinh_dang": pr.DINH_DANG[loai].strip()}


def mau_dang_dung(loai: str, trang_id: str = "") -> str | None:
    """Nội dung mẫu sẽ dùng: bản riêng của Page, không có thì mẫu chung người dùng đã sửa, không có nữa thì None (dùng mặc định)."""
    with csdl.ket_noi() as db:
        if trang_id:
            r = db.execute("SELECT noi_dung FROM mau_prompt_trang WHERE trang_id = ? AND loai = ?", (trang_id, loai)).fetchone()
            if r:
                return r["noi_dung"]
        r = db.execute("SELECT noi_dung FROM mau_prompt WHERE loai = ?", (loai,)).fetchone()
    return r["noi_dung"] if r else None


def luu_mau(loai: str, noi_dung: str, trang_id: str = "") -> dict:
    _kiem_tra_pham_vi(loai, trang_id)
    nd = noi_dung.strip()
    if len(nd) < 40:
        raise HTTPException(400, "Prompt quá ngắn.")
    la = pr.bien_la(loai, nd)
    if la:
        raise HTTPException(400, "Biến không có trong mẫu này: " + ", ".join("{{" + x + "}}" for x in la) + ".")
    with csdl.ket_noi() as db:
        if trang_id:
            db.execute("INSERT INTO mau_prompt_trang (trang_id, loai, noi_dung, phien_ban, sua_luc) VALUES (?, ?, ?, 1, ?) ON CONFLICT(trang_id, loai) DO UPDATE SET "
                       "noi_dung = excluded.noi_dung, phien_ban = phien_ban + 1, sua_luc = excluded.sua_luc", (trang_id, loai, nd, csdl.bay_gio()))
        else:
            db.execute("INSERT INTO mau_prompt (loai, noi_dung, phien_ban, sua_luc) VALUES (?, ?, 1, ?) ON CONFLICT(loai) DO UPDATE SET "
                       "noi_dung = excluded.noi_dung, phien_ban = phien_ban + 1, sua_luc = excluded.sua_luc", (loai, nd, csdl.bay_gio()))
    return lay_mau(loai, trang_id)


def dat_lai_mau(loai: str, trang_id: str = "") -> dict:
    """Mẫu chung: về mặc định. Có `trang_id`: bỏ bản riêng của Page (quay về dùng mẫu chung)."""
    _kiem_tra_pham_vi(loai, trang_id)
    with csdl.ket_noi() as db:
        if trang_id:
            db.execute("DELETE FROM mau_prompt_trang WHERE trang_id = ? AND loai = ?", (trang_id, loai))
        else:
            db.execute("DELETE FROM mau_prompt WHERE loai = ?", (loai,))
    return lay_mau(loai, trang_id)


def ds_mau_rieng(trang_id: str) -> list[str]:
    """Các loại prompt mà Page này đã có bản riêng."""
    lay_trang(trang_id)
    with csdl.ket_noi() as db:
        return [r["loai"] for r in db.execute("SELECT loai FROM mau_prompt_trang WHERE trang_id = ? ORDER BY loai", (trang_id,))]


# ---------------------------------------------------------------- lần chạy

def tao_lan_chay(loai: str, nguon: str, trang_id: str = "", ke_hoach_id: str = "", bai_id: str = "") -> dict:
    ma = tao_ma_moi()
    with csdl.ket_noi() as db:
        db.execute("INSERT INTO lan_chay (id, loai, trang_id, ke_hoach_id, bai_id, nguon, bat_dau) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (ma, loai, trang_id, ke_hoach_id, bai_id, nguon, csdl.bay_gio()))
    return lay_lan_chay(ma)


def cap_nhat_lan_chay(ma: str, trang_thai: str, thong_bao: str = "", thoi_gian_ms: int = 0) -> None:
    ket_thuc = csdl.bay_gio() if trang_thai in ("xong", "loi", "huy") else ""
    with csdl.ket_noi() as db:
        db.execute("UPDATE lan_chay SET trang_thai = ?, thong_bao = ?, ket_thuc = ?, thoi_gian_ms = ? WHERE id = ?",
                   (trang_thai, thong_bao[:1500], ket_thuc, thoi_gian_ms, ma))


def lay_lan_chay(ma: str) -> dict:
    with csdl.ket_noi() as db:
        r = csdl.dong(db.execute("SELECT * FROM lan_chay WHERE id = ?", (ma,)).fetchone())
    if r is None:
        raise khong_thay("lần chạy")
    return r


def ds_lan_chay(gioi_han: int = 50) -> list[dict]:
    with csdl.ket_noi() as db:
        return csdl.cac_dong(db.execute(
            "SELECT l.*, t.ten AS ten_trang, b.ma AS ma_bai FROM lan_chay l LEFT JOIN trang t ON t.id = l.trang_id LEFT JOIN bai b ON b.id = l.bai_id "
            "ORDER BY l.bat_dau DESC, l.rowid DESC LIMIT ?", (max(1, min(gioi_han, 200)),)))


def dem_viec_mo(db=None) -> int:
    with csdl.ket_noi() as d:
        return d.execute("SELECT COUNT(*) n FROM lan_chay WHERE trang_thai IN ('cho', 'chay')").fetchone()["n"]


def don_dep_khoi_dong() -> None:
    """Server vừa khởi động: mọi việc đang chờ / chạy dở đã mất (hàng đợi nằm trong bộ nhớ). Đánh dấu lỗi và trả bài về trạng thái thử lại được."""
    luc = csdl.bay_gio()
    with csdl.ket_noi() as db:
        db.execute("UPDATE lan_chay SET trang_thai = 'loi', thong_bao = 'Bị gián đoạn do khởi động lại AutoReup.', ket_thuc = ? WHERE trang_thai IN ('cho', 'chay')", (luc,))
        db.execute("UPDATE ke_hoach SET trang_thai = 'loi', loi = 'Bị gián đoạn do khởi động lại AutoReup.', xong_luc = ? WHERE trang_thai = 'dang_lap'", (luc,))
        db.execute("UPDATE trang SET de_xuat_trang_thai = 'loi', de_xuat_loi = 'Bị gián đoạn do khởi động lại AutoReup.' WHERE de_xuat_trang_thai IN ('cho', 'dang')")
        # Đăng: bài đang đăng THẬT mà server tắt giữa chừng thì không biết đã bấm Đăng chưa: coi là 'da_bam' (người dùng kiểm tra Facebook), KHÔNG BAO GIỜ tự đăng lại.
        # Chạy thử dở và bài chỉ mới chờ thì về trống.
        db.execute("UPDATE bai SET dang_trang_thai = 'da_bam', dang_loi = 'Bị gián đoạn khi đang đăng (khởi động lại AutoReup): hãy kiểm tra Facebook xem bài đã lên chưa rồi xác nhận.' "
                   "WHERE dang_trang_thai = 'dang' AND dang_chay_thu = 0")
        db.execute("UPDATE bai SET dang_trang_thai = '', dang_buoc = '' WHERE (dang_trang_thai = 'dang' AND dang_chay_thu = 1) OR dang_trang_thai = 'cho'")
        db.execute("UPDATE bai SET trang_thai = CASE WHEN noi_dung <> '' THEN 'da_viet' ELSE 'chua_viet' END, loi = 'Bị gián đoạn do khởi động lại AutoReup.' WHERE trang_thai = 'dang_viet'")
        db.execute("UPDATE bai SET anh_trang_thai = CASE WHEN EXISTS (SELECT 1 FROM anh_bai a WHERE a.bai_id = bai.id) THEN 'xong' ELSE 'chua' END, "
                   "anh_loi = 'Bị gián đoạn do khởi động lại AutoReup.' WHERE anh_trang_thai = 'dang_tao'")
