"""Thí điểm SQLModel trên `data/lich_tang.db` (14/11/2026): mô hình bảng phải sinh ĐÚNG lược đồ viết tay cũ, đọc được file DB do code cũ tạo,
ghi ra cùng định dạng, giữ khoá ngoại / giao dịch / nhiều luồng, và mọi kết nối vẫn do `database.py` mở."""

import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from backend.database import csdl_lich_tang, database
from backend.database.models.lich_tang import LanChay, Meta, Viec
from backend.he_thong.services import lich_tang

# Lược đồ viết tay TRƯỚC khi dùng SQLModel (giữ nguyên để so): file lich_tang.db của người dùng đã được tạo bằng chính đoạn này.
LUOC_DO_CU = """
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
# Lược đồ HIỆN TẠI = lược đồ cũ + các cột thêm sau (`csdl_lich_tang.COT_THEM`, thêm bằng ALTER TABLE khi mở DB cũ): khung giờ của việc lịch (21/11/2026).
LUOC_DO_HIEN_TAI = LUOC_DO_CU + "".join(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu};\n" for bang, cot, kieu in csdl_lich_tang.COT_THEM)


def doc_luoc_do(duong_dan) -> dict:
    """Lược đồ của một file SQLite dưới dạng dữ liệu so sánh được: cột, khoá ngoại, chỉ mục."""
    db = sqlite3.connect(str(duong_dan))
    try:
        ket_qua = {}
        for (ten,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
            cot = [(r[1], r[2], r[3] if not r[5] else 0, r[4], r[5]) for r in db.execute(f"PRAGMA table_info({ten})")]   # (tên, kiểu, notnull, mặc định, pk)
            fk = [tuple(r[2:]) for r in db.execute(f"PRAGMA foreign_key_list({ten})")]
            chi_muc = {}
            for r in db.execute(f"PRAGMA index_list({ten})").fetchall():
                if r[3] == "c":                                                   # chỉ mục do người tạo ra, bỏ chỉ mục tự sinh của khoá chính
                    chi_muc[r[1]] = [(x[2], x[3]) for x in db.execute(f"PRAGMA index_xinfo({r[1]})") if x[5] == 1]
            ket_qua[ten] = {"cot": cot, "fk": fk, "chi_muc": chi_muc}
        return ket_qua
    finally:
        db.close()


class CaDb(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self.db_file = Path(self._tam.name) / "lich_tang.db"
        self._ban_va = [mock.patch.object(csdl_lich_tang, "DB_FILE", self.db_file), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                        mock.patch.dict(lich_tang._dang_ky, {}, clear=True)]
        for b in self._ban_va:
            b.start()
        for t in lich_tang.TANG:
            lich_tang.dang_ky(t, "viec_mau", lambda ts: {"ok": True}, "mẫu")

    def tearDown(self):
        for b in reversed(self._ban_va):
            b.stop()
        self._tam.cleanup()

    def doc_tho(self, sql, *tham):
        db = sqlite3.connect(str(self.db_file))
        try:
            return db.execute(sql, tham).fetchall()
        finally:
            db.close()


class LuocDoTest(CaDb):
    def test_sqlmodel_sinh_dung_luoc_do_cu(self):
        with csdl_lich_tang.phien():
            pass
        moi = doc_luoc_do(self.db_file)
        cu_file = Path(self._tam.name) / "cu.db"
        db = sqlite3.connect(str(cu_file))
        db.executescript(LUOC_DO_HIEN_TAI)
        db.close()
        self.assertEqual(moi, doc_luoc_do(cu_file))

    def test_thu_tu_truong_trung_thu_tu_cot(self):
        cu_file = Path(self._tam.name) / "cu.db"
        db = sqlite3.connect(str(cu_file))
        db.executescript(LUOC_DO_HIEN_TAI)
        db.close()
        cu = doc_luoc_do(cu_file)
        for lop, bang in ((Viec, "viec"), (LanChay, "lan_chay"), (Meta, "meta")):
            self.assertEqual(list(lop.model_fields), [c[0] for c in cu[bang]["cot"]], bang)


class TuongThichFileCuTest(CaDb):
    def test_doc_duoc_file_do_code_cu_tao(self):
        db = sqlite3.connect(str(self.db_file))
        db.executescript(LUOC_DO_CU)
        db.execute("INSERT INTO viec (id, tang, loai, ten, bat, che_do, moi_gio, luc, tham_so, lan_toi, tao_luc, sua_luc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("v1", "luu_tru", "viec_mau", "Việc cũ", 1, "hang_ngay", 2.5, "09:30", json.dumps({"ten": "Tiếng Việt"}, ensure_ascii=False), 1000.0, 10.0, 20.0))
        db.execute("INSERT INTO viec (id, tang, loai, ten, tham_so, tao_luc, sua_luc) VALUES ('v2', 'luu_tru', 'viec_mau', 'Hỏng', 'không phải json', 30, 30)")
        db.execute("INSERT INTO lan_chay (id, viec_id, tang, kieu, bat_dau, ket_thuc, trang_thai, ket_qua) VALUES ('l1', 'v1', 'luu_tru', 'auto', 100.0, 101.0, 'xong', 'ok')")
        db.execute("INSERT INTO meta VALUES ('dau', '2026-11-01T00:00:00')")
        db.commit()
        db.close()
        truoc = doc_luoc_do(self.db_file)
        ds = lich_tang.danh_sach("luu_tru")
        self.assertEqual([v["id"] for v in ds], ["v1", "v2"])                      # theo thứ tự tạo (tao_luc 10 rồi 30)
        v1, v2 = ds
        self.assertIs(v1["bat"], True)
        self.assertEqual((v1["che_do"], v1["moi_gio"], v1["luc"], v1["lan_toi"]), ("hang_ngay", 2.5, "09:30", 1000.0))
        self.assertEqual(v1["tham_so"], {"ten": "Tiếng Việt"})
        self.assertEqual(v1["lan_cuoi"]["id"], "l1")
        self.assertIs(v2["bat"], False)
        self.assertEqual(v2["tham_so"], {})                                        # chữ hỏng đọc ra {} như trước
        self.assertIsNone(v2["lan_cuoi"])
        self.assertEqual(lich_tang.lich_su("luu_tru", "v1")[0]["ten"], "Việc cũ")
        self.assertEqual(lich_tang.lay_meta("dau"), "2026-11-01T00:00:00")
        hien_tai_file = Path(self._tam.name) / "hien_tai.db"
        db = sqlite3.connect(str(hien_tai_file))
        db.executescript(LUOC_DO_HIEN_TAI)
        db.close()
        sau = doc_luoc_do(self.db_file)
        self.assertEqual(sau, doc_luoc_do(hien_tai_file))                          # mở file cũ: chỉ THÊM các cột mới, không đổi gì khác
        self.assertEqual({k: v for k, v in sau.items() if k != "viec"}, {k: v for k, v in truoc.items() if k != "viec"})
        self.assertEqual((v1["khung_bat"], v1["khung_tu"], v1["khung_den"]), (False, "07:00", "22:00"))   # việc cũ: không giới hạn khung giờ

    def test_ghi_ra_cung_dinh_dang_voi_code_cu(self):
        v = lich_tang.tao("luu_tru", "viec_mau", "Việc mới", bat=True, moi_gio=3, tham_so={"ten": "Tiếng Việt có dấu", "n": 5})
        bat, tham_so, moi_gio, lan_toi = self.doc_tho("SELECT bat, tham_so, moi_gio, lan_toi FROM viec WHERE id = ?", v["id"])[0]
        self.assertEqual(bat, 1)
        self.assertIsInstance(bat, int)
        self.assertEqual(tham_so, json.dumps({"ten": "Tiếng Việt có dấu", "n": 5}, ensure_ascii=False))     # không thoát thành \uXXXX
        self.assertIsInstance(moi_gio, float)
        self.assertIsNotNone(lan_toi)
        lich_tang.sua("luu_tru", v["id"], bat=False)
        self.assertEqual(self.doc_tho("SELECT bat, lan_toi FROM viec WHERE id = ?", v["id"])[0], (0, None))

    def test_dat_meta_la_upsert(self):
        lich_tang.dat_meta("k", "1")
        lich_tang.dat_meta("k", "2")
        self.assertEqual(lich_tang.lay_meta("k"), "2")
        self.assertEqual(self.doc_tho("SELECT COUNT(*) FROM meta")[0][0], 1)
        self.assertIsNone(lich_tang.lay_meta("khong_co"))


class KhoaNgoaiVaGiaoDichTest(CaDb):
    def test_xoa_viec_xoa_ca_lan_chay(self):
        v = lich_tang.tao("studio", "viec_mau", "x", bat=True)
        lich_tang._chay_viec(lich_tang.lay("studio", v["id"]), "tay")
        lich_tang._chay_viec(lich_tang.lay("studio", v["id"]), "tay")
        self.assertEqual(self.doc_tho("SELECT COUNT(*) FROM lan_chay")[0][0], 2)
        lich_tang.xoa("studio", v["id"])
        self.assertEqual(self.doc_tho("SELECT COUNT(*) FROM lan_chay")[0][0], 0)

    def test_khoa_ngoai_bat_tren_moi_ket_noi(self):
        with csdl_lich_tang.phien() as s:
            self.assertEqual(s.connection().exec_driver_sql("PRAGMA foreign_keys").scalar(), 1)
        with self.assertRaises(IntegrityError):                                     # lần chạy mồ côi (không có việc cha) bị từ chối
            with csdl_lich_tang.phien() as s:
                s.add(LanChay(id="mo_coi", viec_id="khong_co", tang="luu_tru", kieu="tay", bat_dau=1.0))

    def test_loi_trong_khoi_with_thi_rollback(self):
        with self.assertRaises(RuntimeError):
            with csdl_lich_tang.phien() as s:
                s.add(Viec(id="a", tang="luu_tru", loai="x", ten="x", tao_luc=1.0, sua_luc=1.0))
                s.flush()
                raise RuntimeError("giữa chừng")
        self.assertEqual(self.doc_tho("SELECT COUNT(*) FROM viec")[0][0], 0)

    def test_vuot_gioi_han_viec_khong_de_lai_ban_ghi(self):
        for i in range(lich_tang.VIEC_TOI_DA_MOI_TANG):
            lich_tang.tao("xu_ly", "viec_mau", f"v{i}")
        with self.assertRaises(HTTPException) as ctx:
            lich_tang.tao("xu_ly", "viec_mau", "thừa")
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(self.doc_tho("SELECT COUNT(*) FROM viec")[0][0], lich_tang.VIEC_TOI_DA_MOI_TANG)

    def test_lich_su_chi_giu_so_lan_toi_da(self):
        v = lich_tang.tao("luu_tru", "viec_mau", "x")
        with mock.patch.object(lich_tang, "LICH_SU_TOI_DA", 3):
            for _ in range(5):
                lich_tang._chay_viec(lich_tang.lay("luu_tru", v["id"]), "tay")
                time.sleep(0.002)                                                  # bat_dau khác nhau để xếp thứ tự được
        ls = lich_tang.lich_su("luu_tru", v["id"])
        self.assertEqual(len(ls), 3)
        self.assertEqual(ls, sorted(ls, key=lambda x: -x["bat_dau"]))


class KetNoiQuaDatabasePyTest(CaDb):
    def test_moi_ket_noi_that_deu_do_database_py_mo(self):
        mo = mock.Mock(wraps=database.mo_sqlite)
        with mock.patch.object(database, "mo_sqlite", mo):
            lich_tang.tao("luu_tru", "viec_mau", "x")
            lich_tang.danh_sach("luu_tru")
        self.assertGreaterEqual(mo.call_count, 3)                                  # một lần khởi tạo + mỗi phiên một kết nối ngắn
        for goi in mo.call_args_list:
            self.assertEqual(goi.args[0], str(self.db_file))

    def test_khong_giu_ket_noi_sau_khi_phien_dong(self):
        lich_tang.tao("luu_tru", "viec_mau", "x")
        lich_tang.danh_sach("luu_tru")
        doi_ten = self.db_file.with_name("doi_ten.db")
        self.db_file.rename(doi_ten)                                               # Windows không cho đổi tên file còn kết nối mở
        doi_ten.rename(self.db_file)
        self.assertEqual(len(lich_tang.danh_sach("luu_tru")), 1)

    def test_khong_mo_duoc_thi_bao_503(self):
        file_chan = Path(self._tam.name) / "la_mot_file"
        file_chan.write_text("x", encoding="utf-8")
        with mock.patch.object(csdl_lich_tang, "DB_FILE", file_chan / "con.db"):
            with self.assertRaises(HTTPException) as ctx:
                lich_tang.danh_sach("luu_tru")
        self.assertEqual(ctx.exception.status_code, 503)


class NhieuLuongTest(CaDb):
    def test_nhieu_luong_ghi_cung_luc_khong_loi_khoa(self):
        loi = []

        def lam(tang, so):
            try:
                for i in range(so):
                    lich_tang.tao(tang, "viec_mau", f"{tang}-{i}")
                    lich_tang.danh_sach(tang)
            except Exception as e:                                                  # noqa: BLE001
                loi.append(repr(e))

        luong = [threading.Thread(target=lam, args=(t, 8)) for t in lich_tang.TANG for _ in range(2)]
        for t in luong:
            t.start()
        for t in luong:
            t.join(60)
        self.assertEqual(loi, [])
        with csdl_lich_tang.phien() as s:
            self.assertEqual(len(s.exec(select(Viec)).all()), 3 * 2 * 8)


if __name__ == "__main__":
    unittest.main()
