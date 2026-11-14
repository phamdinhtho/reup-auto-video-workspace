"""backend/database/database.py: hàm mở kết nối SQLite dùng chung, và quy ước "chỉ backend/database/ được sqlite3.connect"."""
import subprocess
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.database import csdl_lich_tang, database


class MoKetNoiTest(unittest.TestCase):
    def setUp(self):
        self.tam = tempfile.TemporaryDirectory()
        self.addCleanup(self.tam.cleanup)
        self.db_file = Path(self.tam.name) / "t.db"

    def _dong(self, db):
        self.addCleanup(db.close)
        return db

    def test_ket_noi_lam_viec_tu_quan_ly_giao_dich_hang_ten_va_khoa_ngoai(self):
        db = self._dong(database.mo_ket_noi(self.db_file))
        self.assertIsNone(db.isolation_level)                 # isolation_level=None: tự BEGIN/COMMIT
        self.assertIs(db.row_factory, sqlite3.Row)            # truy cập dòng theo tên cột
        self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_tuy_chon_tat_hang_ten_va_khoa_ngoai(self):
        db = self._dong(database.mo_ket_noi(self.db_file, hang_ten=False, khoa_ngoai=False))
        self.assertIsNone(db.row_factory)
        self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 0)

    def test_busy_timeout_duoc_dat(self):
        db = self._dong(database.mo_ket_noi(self.db_file, busy_timeout_ms=5000))
        self.assertEqual(db.execute("PRAGMA busy_timeout").fetchone()[0], 5000)

    def test_mo_sqlite_tran_giu_mac_dinh_cua_sqlite3(self):
        db = self._dong(database.mo_sqlite(self.db_file))
        self.assertEqual(db.isolation_level, "")              # mặc định của sqlite3: giao dịch ngầm
        self.assertIsNone(db.row_factory)

    def test_mo_sqlite_tu_quan_ly_giao_dich(self):
        db = self._dong(database.mo_sqlite(self.db_file, tu_quan_ly_giao_dich=True))
        self.assertIsNone(db.isolation_level)

    def test_thiet_lap_tra_ve_chinh_ket_noi_do(self):
        db = self._dong(database.mo_sqlite(self.db_file))
        self.assertIs(database.thiet_lap(db), db)


class KetNoiCuaTungDbTest(unittest.TestCase):
    def test_lich_tang_ket_noi_qua_database_py(self):
        with tempfile.TemporaryDirectory() as tam:
            with mock.patch.object(csdl_lich_tang, "DB_FILE", Path(tam) / "l.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()):
                with csdl_lich_tang.ket_noi() as db:
                    self.assertIs(db.row_factory, sqlite3.Row)
                    self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                    ten = {r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertTrue({"viec", "lan_chay", "meta"} <= ten)


class QuyUocTest(unittest.TestCase):
    def test_chi_database_duoc_goi_sqlite3_connect(self):
        goc = Path(__file__).resolve().parent.parent
        ra = subprocess.check_output(["git", "ls-files", "backend"], cwd=goc, text=True, encoding="utf-8")
        vi_pham = []
        for f in ra.split("\n"):
            if not f.endswith(".py") or f.startswith("backend/database/"):
                continue
            duong_dan = goc / f
            if duong_dan.exists() and "sqlite3.connect" in duong_dan.read_text(encoding="utf-8"):
                vi_pham.append(f)
        self.assertEqual(vi_pham, [], "Mở kết nối SQLite phải qua backend/database/database.py (mo_ket_noi / mo_sqlite)")


if __name__ == "__main__":
    unittest.main()
