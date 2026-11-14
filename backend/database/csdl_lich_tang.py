"""Cơ sở dữ liệu `data/lich_tang.db` của bộ lịch việc 3 tầng: đường dẫn, khởi tạo một lần và phiên làm việc ngắn.

THÍ ĐIỂM SQLModel (14/11/2026): đây là DB DUY NHẤT dùng SQLModel; ba DB còn lại vẫn viết SQL tay. Mô hình bảng ở
`database/models/lich_tang.py`, engine (đăng ký loại việc, luồng hẹn giờ, chạy việc) ở `he_thong/services/lich_tang.py` chỉ gọi `phien()`.

Mọi kết nối thật vẫn do `database.py` mở (engine nhận `creator`, nên chỉ nơi đó gọi `sqlite3.connect`) với khoá ngoại BẬT, và dùng
`NullPool`: mỗi phiên mở một kết nối NGẮN rồi đóng, đúng quy ước "không giữ kết nối dùng chung" của `database.py`."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import threading

from fastapi import HTTPException
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool
from sqlmodel import Session, SQLModel, create_engine

from backend.database import database
from backend.database.models.lich_tang import CAC_BANG
from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU

DB_FILE = Path(os.environ.get("LICH_TANG_DB") or THU_MUC_DU_LIEU / "lich_tang.db")

_khoi_tao_lock = threading.Lock()
_da_khoi_tao: set[str] = set()
_cac_engine: dict[str, Engine] = {}        # theo đường dẫn file, để test đổi DB_FILE thì có engine riêng


def _tao_engine(khoa: str) -> Engine:
    def mo_ket_noi_that():
        return database.thiet_lap(database.mo_sqlite(khoa, timeout=5), hang_ten=False, khoa_ngoai=True)
    return create_engine("sqlite://", creator=mo_ket_noi_that, poolclass=NullPool)


# ---------------------------------------------------------------- cơ sở dữ liệu
@contextmanager
def phien():
    """Một phiên làm việc (SQLModel `Session`) trên một kết nối ngắn: COMMIT khi khối `with` kết thúc không lỗi, lỗi thì ROLLBACK rồi ném lại.
    Đối tượng đọc ra vẫn dùng được sau khi phiên đóng (`expire_on_commit=False`), nhưng nên đổi sang dict ngay trong khối."""
    khoa = str(DB_FILE)
    with _khoi_tao_lock:
        engine = _cac_engine.get(khoa)
        if engine is None:
            engine = _cac_engine[khoa] = _tao_engine(khoa)
        if khoa not in _da_khoi_tao:
            try:
                DB_FILE.parent.mkdir(parents=True, exist_ok=True)
                db0 = database.mo_sqlite(khoa, timeout=5)
                try:
                    db0.execute("PRAGMA journal_mode=WAL")
                    db0.commit()
                finally:
                    db0.close()
                SQLModel.metadata.create_all(engine, tables=CAC_BANG)     # chỉ tạo bảng còn thiếu, không đụng bảng đã có
            except (OSError, sqlite3.Error, SQLAlchemyError) as loi:
                raise HTTPException(503, f"Không mở được cơ sở dữ liệu lịch ({DB_FILE.name}): {loi}") from None
            _da_khoi_tao.add(khoa)
    with Session(engine, expire_on_commit=False) as s:
        yield s
        s.commit()
