"""Cơ sở dữ liệu `data/lich_tang.db` của bộ lịch việc 3 tầng: đường dẫn, lược đồ, khởi tạo một lần và kết nối ngắn.
Engine (đăng ký loại việc, luồng hẹn giờ, chạy việc) ở `he_thong/services/lich_tang.py`, chỉ gọi `ket_noi()` của module này."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import threading

from fastapi import HTTPException

from backend.database import database
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

DB_FILE = Path(os.environ.get("LICH_TANG_DB") or THU_MUC_DU_LIEU / "lich_tang.db")

_khoi_tao_lock = threading.Lock()
_da_khoi_tao: set[str] = set()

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
                db0 = database.mo_sqlite(khoa, timeout=5)
                try:
                    db0.execute("PRAGMA journal_mode=WAL")
                    db0.executescript(_LUOC_DO)
                    db0.commit()
                finally:
                    db0.close()
            except (OSError, sqlite3.Error) as loi:
                raise HTTPException(503, f"Không mở được cơ sở dữ liệu lịch ({DB_FILE.name}): {loi}") from None
            _da_khoi_tao.add(khoa)
    db = database.mo_ket_noi(khoa, timeout=5)
    try:
        yield db
    finally:
        db.close()
