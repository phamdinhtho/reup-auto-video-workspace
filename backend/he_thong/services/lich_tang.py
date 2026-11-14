"""Bộ lịch việc DÙNG CHUNG cho 3 tầng của AutoReup: `luu_tru` (kho video), `xu_ly` (dựng video), `studio` (đăng thành phẩm).

Mỗi tầng có danh sách việc lịch RIÊNG và một luồng hẹn giờ RIÊNG (tầng này chậm/lỗi không chặn tầng kia). Một "việc" = một loại việc đã
đăng ký (`dang_ky`) + tham số + lịch (mỗi N giờ hoặc hằng ngày lúc HH:MM). Việc và lịch sử chạy là bản ghi có quan hệ, cần lọc theo tầng /
giờ chạy kế tiếp nên lưu bằng SQLite (`data/lich_tang.db`, đổi bằng LICH_TANG_DB), không đồng bộ Firebase (file này không có bí mật; sao
lưu bằng cách chép file). Mỗi lời gọi mở một kết nối ngắn như `noi_dung/csdl.py`.

Quy ước: hàm xử lý `ham(tham_so) -> dict | str | None` chạy trong luồng của tầng; ném `HTTPException`/`Exception` thì lần chạy ghi lỗi. Hàm
chỉ KHỞI ĐỘNG việc nền (quy trình, crawl) thì trả ngay và lần chạy ghi "đã bắt đầu"; kết quả thật xem ở chỗ của chính việc đó.
Mỗi tầng một lúc chỉ chạy một việc (khoá theo tầng). Việc đăng công khai KHÔNG có sẵn: người dùng phải tự tạo việc và chọn nơi đăng."""

from contextlib import contextmanager
from datetime import datetime, timedelta
import json
import logging
import os
from pathlib import Path
import sqlite3
import threading
import time

from fastapi import HTTPException

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.shared.du_lieu.luu_tru import tao_ma_moi

log = logging.getLogger("autoreup.tang")

DB_FILE = Path(os.environ.get("LICH_TANG_DB") or THU_MUC_DU_LIEU / "lich_tang.db")
TANG = ("luu_tru", "xu_ly", "studio")
CHE_DO = ("khoang", "hang_ngay")
TICK_GIAY = 20
LICH_SU_TOI_DA = 50          # số lần chạy giữ lại cho mỗi việc
VIEC_TOI_DA_MOI_TANG = 30

_dang_ky: dict[tuple[str, str], dict] = {}
_khoa_tang = {t: threading.Lock() for t in TANG}      # mỗi tầng một lúc một việc
_khoi_tao_lock = threading.Lock()
_da_khoi_tao: set[str] = set()
_da_bat: set[str] = set()
_bat_lock = threading.Lock()

_LUOC_DO = """
CREATE TABLE IF NOT EXISTS viec (
    id TEXT PRIMARY KEY,
    tang TEXT NOT NULL,
    loai TEXT NOT NULL,
    ten TEXT NOT NULL,
    bat INTEGER NOT NULL DEFAULT 0,
    che_do TEXT NOT NULL DEFAULT 'khoang',
    moi_gio REAL NOT NULL DEFAULT 6,
    luc TEXT NOT NULL DEFAULT '08:00',
    tham_so TEXT NOT NULL DEFAULT '{}',
    lan_toi REAL,
    tao_luc REAL NOT NULL,
    sua_luc REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_viec_tang ON viec(tang, bat, lan_toi);
CREATE TABLE IF NOT EXISTS lan_chay (
    id TEXT PRIMARY KEY,
    viec_id TEXT NOT NULL REFERENCES viec(id) ON DELETE CASCADE,
    tang TEXT NOT NULL,
    kieu TEXT NOT NULL,
    bat_dau REAL NOT NULL,
    ket_thuc REAL,
    trang_thai TEXT NOT NULL DEFAULT 'chay',
    ket_qua TEXT NOT NULL DEFAULT '',
    loi TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_lan_chay ON lan_chay(viec_id, bat_dau DESC);
CREATE TABLE IF NOT EXISTS meta (khoa TEXT PRIMARY KEY, gia_tri TEXT NOT NULL);
"""


# ---------------------------------------------------------------- cơ sở dữ liệu
@contextmanager
def ket_noi():
    khoa = str(DB_FILE)
    with _khoi_tao_lock:
        if khoa not in _da_khoi_tao:
            try:
                DB_FILE.parent.mkdir(parents=True, exist_ok=True)
                db0 = sqlite3.connect(khoa, timeout=5)
                try:
                    db0.execute("PRAGMA journal_mode=WAL")
                    db0.executescript(_LUOC_DO)
                    db0.commit()
                finally:
                    db0.close()
            except (OSError, sqlite3.Error) as loi:
                raise HTTPException(503, f"Không mở được cơ sở dữ liệu lịch ({DB_FILE.name}): {loi}") from None
            _da_khoi_tao.add(khoa)
    db = sqlite3.connect(khoa, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
    finally:
        db.close()


def _viec_ra(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["bat"] = bool(d["bat"])
    try:
        d["tham_so"] = json.loads(d["tham_so"] or "{}")
    except ValueError:
        d["tham_so"] = {}
    return d


# ---------------------------------------------------------------- đăng ký loại việc
def dang_ky(tang: str, loai: str, ham, mo_ta: str, kiem_tra=None, tham_so_mau: dict | None = None) -> None:
    """Đăng ký một loại việc cho tầng. `kiem_tra(tham_so) -> tham_so sạch` ném HTTPException 422 khi tham số sai (gọi lúc tạo/sửa việc)."""
    if tang not in TANG:
        raise ValueError(f"tầng không có: {tang}")
    _dang_ky[(tang, loai)] = {"ham": ham, "mo_ta": mo_ta, "kiem_tra": kiem_tra, "tham_so_mau": tham_so_mau or {}}


def cac_loai(tang: str) -> list[dict]:
    return [{"loai": loai, "mo_ta": v["mo_ta"], "tham_so_mau": v["tham_so_mau"]} for (t, loai), v in _dang_ky.items() if t == tang]


def _kiem_tang(tang: str) -> None:
    if tang not in TANG:
        raise HTTPException(404, f"Không có tầng «{tang}» (chỉ có: {', '.join(TANG)}).")


# ---------------------------------------------------------------- lịch
def tinh_lan_toi(che_do: str, moi_gio: float, luc: str, bay_gio: float) -> float:
    if che_do == "hang_ngay":
        gio, phut = (int(x) for x in luc.split(":"))
        t = datetime.fromtimestamp(bay_gio).replace(hour=gio, minute=phut, second=0, microsecond=0)
        if t.timestamp() <= bay_gio:
            t += timedelta(days=1)
        return t.timestamp()
    return bay_gio + max(0.05, float(moi_gio)) * 3600


def _sach_lich(che_do: str, moi_gio, luc) -> tuple[str, float, str]:
    if che_do not in CHE_DO:
        raise HTTPException(422, f"Chế độ lịch phải là một trong: {', '.join(CHE_DO)}.")
    try:
        moi_gio = float(moi_gio)
    except (TypeError, ValueError):
        raise HTTPException(422, "Số giờ giữa hai lần chạy phải là số.") from None
    if not 0.05 <= moi_gio <= 24 * 30:
        raise HTTPException(422, "Số giờ giữa hai lần chạy phải từ 0,05 đến 720.")
    luc = str(luc or "08:00")
    try:
        gio, phut = (int(x) for x in luc.split(":"))
        if not (0 <= gio < 24 and 0 <= phut < 60):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Giờ chạy phải dạng HH:MM (00:00 đến 23:59).") from None
    return che_do, moi_gio, f"{gio:02d}:{phut:02d}"


def _tham_so_sach(tang: str, loai: str, tham_so) -> dict:
    dk = _dang_ky.get((tang, loai))
    if not dk:
        raise HTTPException(422, f"Tầng «{tang}» không có loại việc «{loai}».")
    if tham_so is None:
        tham_so = {}
    if not isinstance(tham_so, dict):
        raise HTTPException(422, "Tham số phải là một đối tượng JSON.")
    if dk["kiem_tra"]:
        tham_so = dk["kiem_tra"](dict(tham_so))
    if len(json.dumps(tham_so, ensure_ascii=False)) > 20000:
        raise HTTPException(422, "Tham số quá dài.")
    return tham_so


# ---------------------------------------------------------------- dấu một lần (vd. đã chuyển cấu hình cũ của quy trình)
def lay_meta(khoa: str) -> str | None:
    with ket_noi() as db:
        r = db.execute("SELECT gia_tri FROM meta WHERE khoa = ?", (khoa,)).fetchone()
    return r["gia_tri"] if r else None


def dat_meta(khoa: str, gia_tri: str) -> None:
    with ket_noi() as db:
        db.execute("INSERT INTO meta (khoa, gia_tri) VALUES (?, ?) ON CONFLICT(khoa) DO UPDATE SET gia_tri = excluded.gia_tri", (khoa, gia_tri))


# ---------------------------------------------------------------- CRUD
def danh_sach(tang: str) -> list[dict]:
    _kiem_tang(tang)
    with ket_noi() as db:
        ds = [_viec_ra(r) for r in db.execute("SELECT * FROM viec WHERE tang = ? ORDER BY tao_luc", (tang,))]
        for v in ds:
            gan = db.execute("SELECT * FROM lan_chay WHERE viec_id = ? ORDER BY bat_dau DESC LIMIT 1", (v["id"],)).fetchone()
            v["lan_cuoi"] = dict(gan) if gan else None
    return ds


def lay(tang: str, viec_id: str) -> dict:
    _kiem_tang(tang)
    with ket_noi() as db:
        r = db.execute("SELECT * FROM viec WHERE id = ? AND tang = ?", (viec_id, tang)).fetchone()
    if not r:
        raise HTTPException(404, "Không tìm thấy việc này trong tầng.")
    return _viec_ra(r)


def tao(tang: str, loai: str, ten: str, bat: bool = False, che_do: str = "khoang", moi_gio: float = 6, luc: str = "08:00", tham_so: dict | None = None) -> dict:
    _kiem_tang(tang)
    ten = (ten or "").strip()[:80]
    if not ten:
        raise HTTPException(422, "Việc cần có tên.")
    che_do, moi_gio, luc = _sach_lich(che_do, moi_gio, luc)
    tham_so = _tham_so_sach(tang, loai, tham_so)
    bay_gio = time.time()
    with ket_noi() as db:
        if db.execute("SELECT COUNT(*) n FROM viec WHERE tang = ?", (tang,)).fetchone()["n"] >= VIEC_TOI_DA_MOI_TANG:
            raise HTTPException(422, f"Mỗi tầng tối đa {VIEC_TOI_DA_MOI_TANG} việc lịch.")
        ma = tao_ma_moi()
        db.execute("INSERT INTO viec (id, tang, loai, ten, bat, che_do, moi_gio, luc, tham_so, lan_toi, tao_luc, sua_luc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (ma, tang, loai, ten, int(bool(bat)), che_do, moi_gio, luc, json.dumps(tham_so, ensure_ascii=False),
                    tinh_lan_toi(che_do, moi_gio, luc, bay_gio) if bat else None, bay_gio, bay_gio))
    return lay(tang, ma)


def sua(tang: str, viec_id: str, **thay: object) -> dict:
    """Sửa một phần (ten, bat, che_do, moi_gio, luc, tham_so); chỉ trường khác None mới đổi. Đổi lịch hoặc bật lại thì tính lại giờ chạy kế tiếp."""
    cu = lay(tang, viec_id)
    moi = {k: v for k, v in thay.items() if v is not None}
    ten = (str(moi.get("ten", cu["ten"])) or "").strip()[:80]
    if not ten:
        raise HTTPException(422, "Việc cần có tên.")
    che_do, moi_gio, luc = _sach_lich(moi.get("che_do", cu["che_do"]), moi.get("moi_gio", cu["moi_gio"]), moi.get("luc", cu["luc"]))
    tham_so = _tham_so_sach(tang, cu["loai"], moi["tham_so"]) if "tham_so" in moi else cu["tham_so"]
    bat = bool(moi.get("bat", cu["bat"]))
    doi_lich = (che_do, moi_gio, luc) != (cu["che_do"], cu["moi_gio"], cu["luc"])
    bay_gio = time.time()
    lan_toi = None if not bat else (tinh_lan_toi(che_do, moi_gio, luc, bay_gio) if (doi_lich or not cu["bat"] or cu["lan_toi"] is None) else cu["lan_toi"])
    with ket_noi() as db:
        db.execute("UPDATE viec SET ten=?, bat=?, che_do=?, moi_gio=?, luc=?, tham_so=?, lan_toi=?, sua_luc=? WHERE id=? AND tang=?",
                   (ten, int(bat), che_do, moi_gio, luc, json.dumps(tham_so, ensure_ascii=False), lan_toi, bay_gio, viec_id, tang))
    return lay(tang, viec_id)


def xoa(tang: str, viec_id: str) -> dict:
    lay(tang, viec_id)
    with ket_noi() as db:
        db.execute("DELETE FROM viec WHERE id = ? AND tang = ?", (viec_id, tang))
    return {"ok": True}


def lich_su(tang: str, viec_id: str | None = None, gioi_han: int = 30) -> list[dict]:
    _kiem_tang(tang)
    gioi_han = max(1, min(200, int(gioi_han)))
    with ket_noi() as db:
        if viec_id:
            rs = db.execute("SELECT l.*, v.ten, v.loai FROM lan_chay l JOIN viec v ON v.id = l.viec_id WHERE l.tang = ? AND l.viec_id = ? ORDER BY l.bat_dau DESC LIMIT ?",
                            (tang, viec_id, gioi_han))
        else:
            rs = db.execute("SELECT l.*, v.ten, v.loai FROM lan_chay l JOIN viec v ON v.id = l.viec_id WHERE l.tang = ? ORDER BY l.bat_dau DESC LIMIT ?", (tang, gioi_han))
        return [dict(r) for r in rs]


# ---------------------------------------------------------------- chạy
def _chay_viec(viec: dict, kieu: str) -> None:
    """Chạy MỘT việc (đã giữ khoá tầng) và ghi lần chạy. Không bao giờ ném lỗi ra ngoài."""
    tang, ma_lan = viec["tang"], tao_ma_moi()
    bat_dau = time.time()
    with ket_noi() as db:
        db.execute("INSERT INTO lan_chay (id, viec_id, tang, kieu, bat_dau) VALUES (?,?,?,?,?)", (ma_lan, viec["id"], tang, kieu, bat_dau))
    trang_thai, ket_qua, loi = "xong", "", ""
    try:
        kq = _dang_ky[(tang, viec["loai"])]["ham"](dict(viec["tham_so"]))
        ket_qua = kq if isinstance(kq, str) else json.dumps(kq, ensure_ascii=False, default=str) if kq is not None else ""
    except HTTPException as e:
        trang_thai, loi = "loi", str(e.detail)
    except Exception as e:                                  # một việc lỗi không được làm chết luồng của tầng
        log.exception("Việc lịch %s/%s bị lỗi", tang, viec["ten"])
        trang_thai, loi = "loi", f"{type(e).__name__}: {e}"
    ket = time.time()
    with ket_noi() as db:
        db.execute("UPDATE lan_chay SET ket_thuc=?, trang_thai=?, ket_qua=?, loi=? WHERE id=?", (ket, trang_thai, ket_qua[:2000], loi[:500], ma_lan))
        db.execute("DELETE FROM lan_chay WHERE viec_id = ? AND id NOT IN (SELECT id FROM lan_chay WHERE viec_id = ? ORDER BY bat_dau DESC LIMIT ?)",
                   (viec["id"], viec["id"], LICH_SU_TOI_DA))
        if kieu == "auto":                                  # chạy tự động thì tính giờ kế tiếp; chạy tay không đổi lịch
            row = db.execute("SELECT bat, che_do, moi_gio, luc FROM viec WHERE id = ?", (viec["id"],)).fetchone()
            if row and row["bat"]:
                db.execute("UPDATE viec SET lan_toi = ? WHERE id = ?", (tinh_lan_toi(row["che_do"], row["moi_gio"], row["luc"], ket), viec["id"]))


def dang_chay(tang: str) -> bool:
    """Tầng đang chạy một việc (tay hoặc hẹn giờ)?"""
    return _khoa_tang[tang].locked()


def chay_ngay(tang: str, viec_id: str) -> dict:
    """Chạy tay ngay (luồng nền). Tầng đang bận việc khác thì 409."""
    viec = lay(tang, viec_id)
    if not _khoa_tang[tang].acquire(blocking=False):
        raise HTTPException(409, f"Tầng «{tang}» đang chạy một việc khác, hãy chờ xong.")

    def chay():
        try:
            _chay_viec(viec, "tay")
        finally:
            _khoa_tang[tang].release()

    threading.Thread(target=chay, name=f"tang-{tang}-tay", daemon=True).start()
    return {"ok": True, "viec_id": viec_id}


def quet_den_han(tang: str, bay_gio: float | None = None) -> int:
    """Một lượt hẹn giờ của tầng: chạy các việc bật và đã tới giờ (lần lượt). Trả số việc đã chạy."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    with ket_noi() as db:
        den = [_viec_ra(r) for r in db.execute("SELECT * FROM viec WHERE tang = ? AND bat = 1 AND lan_toi IS NOT NULL AND lan_toi <= ? ORDER BY lan_toi", (tang, bay_gio))]
    da_chay = 0
    for viec in den:
        if not _khoa_tang[tang].acquire(blocking=False):
            break                                           # tầng đang bận (chạy tay): lượt sau
        try:
            _chay_viec(viec, "auto")
            da_chay += 1
        finally:
            _khoa_tang[tang].release()
    return da_chay


def _vong_lap(tang: str) -> None:
    time.sleep(10)                                          # để server khởi động xong rồi mới quét
    while True:
        try:
            quet_den_han(tang)
        except Exception:
            log.exception("Lịch tầng %s bị lỗi ngoài dự kiến", tang)
        time.sleep(TICK_GIAY)


def start_scheduler() -> None:
    """Bật ba luồng hẹn giờ (mỗi tầng một luồng); gọi một lần trong lifespan. LICH_TANG=0 để tắt."""
    if os.environ.get("LICH_TANG") == "0":
        return
    for tang in TANG:
        with _bat_lock:
            if tang in _da_bat:
                continue
            _da_bat.add(tang)
        threading.Thread(target=_vong_lap, args=(tang,), name=f"tang-{tang}", daemon=True).start()
