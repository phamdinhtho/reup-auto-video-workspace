"""Chuyển nhóm Kho "ClipNest" sang "AutoReup" qua he_thong/services/di_chuyen_du_lieu.py."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import kho as lib
from backend.he_thong.services import di_chuyen_du_lieu as chuyen_du_lieu
from backend.tu_dong_hoa.services import quy_trinh


class ChuyenNhomKhoTest(unittest.TestCase):
    def setUp(self):
        self._thu_muc_tam = tempfile.TemporaryDirectory()
        thu_muc_goc = Path(self._thu_muc_tam.name)
        self.root = thu_muc_goc / "kho"
        self.root.mkdir()
        self.file_quy_trinh = thu_muc_goc / "workflows.json"
        self._ban_va = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "LIBRARY_ENABLED", True),
                         mock.patch.object(lib, "_index_cache", None),
                         mock.patch.object(quy_trinh, "WORKFLOWS_FILE", self.file_quy_trinh)]
        for ban_va in self._ban_va:
            ban_va.start()

    def tearDown(self):
        for ban_va in reversed(self._ban_va):
            ban_va.stop()
        self._thu_muc_tam.cleanup()

    def _tao_file(self, duong_dan_tuong_doi, du_lieu=b"x"):
        duong_dan = self.root / duong_dan_tuong_doi
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        duong_dan.write_bytes(du_lieu)

    def _cac_muc(self):
        return json.loads((self.root / "index.json").read_text(encoding="utf-8"))

    def test_chuyen_thu_muc_sua_chi_muc_va_nguon_quy_trinh(self):
        self._tao_file("ClipNest/Đã xử lý/a.mp4")
        self._tao_file("ClipNest/Đã xử lý/a.jpg")
        self._tao_file("ClipNest/Đã xử lý/a.cues.json")
        self._tao_file("YouTube/K/v.mp4")
        lib._save_index([
            {"id": "p1", "key": "local:p1", "platform": "ClipNest", "title": "A", "rel": "ClipNest/Đã xử lý/a.mp4",
             "thumb_rel": "ClipNest/Đã xử lý/a.jpg", "cues_rel": "ClipNest/Đã xử lý/a.cues.json", "audio_rel": None},
            {"id": "v1", "key": "youtube:v", "platform": "YouTube", "title": "V", "rel": "YouTube/K/v.mp4"},
        ])
        self.file_quy_trinh.write_text(json.dumps([
            {"id": "w1", "name": "Q", "sources": ["ClipNest", "ClipNest/Thành phẩm", "YouTube"]},
        ]), encoding="utf-8")

        ket_qua = chuyen_du_lieu.doi_ten_nhom_thanh_pham("ClipNest", "AutoReup")

        self.assertTrue(ket_qua["moved_dir"])
        self.assertEqual((ket_qua["items"], ket_qua["sources"]), (1, 1))
        self.assertFalse((self.root / "ClipNest").exists())
        self.assertTrue((self.root / "AutoReup/Đã xử lý/a.mp4").is_file())
        cac_muc = {muc["id"]: muc for muc in self._cac_muc()}
        self.assertEqual(cac_muc["p1"]["platform"], "AutoReup")
        self.assertEqual(cac_muc["p1"]["rel"], "AutoReup/Đã xử lý/a.mp4")
        self.assertEqual(cac_muc["p1"]["thumb_rel"], "AutoReup/Đã xử lý/a.jpg")
        self.assertEqual(cac_muc["p1"]["cues_rel"], "AutoReup/Đã xử lý/a.cues.json")
        self.assertIsNone(cac_muc["p1"]["audio_rel"])
        self.assertEqual(cac_muc["v1"]["rel"], "YouTube/K/v.mp4")
        cac_quy_trinh = json.loads(self.file_quy_trinh.read_text(encoding="utf-8"))
        self.assertEqual(cac_quy_trinh[0]["sources"], ["AutoReup", "AutoReup/Thành phẩm", "YouTube"])

    def test_chay_lap_khong_lam_thay_doi_du_lieu(self):
        self._tao_file("ClipNest/Đã xử lý/a.mp4")
        lib._save_index([{"id": "p1", "key": "local:p1", "platform": "ClipNest", "rel": "ClipNest/Đã xử lý/a.mp4"}])
        chuyen_du_lieu.doi_ten_nhom_thanh_pham("ClipNest", "AutoReup")
        before = (self.root / "index.json").read_bytes()
        ket_qua = chuyen_du_lieu.doi_ten_nhom_thanh_pham("ClipNest", "AutoReup")
        self.assertEqual(ket_qua, {"moved_dir": False, "items": 0, "sources": 0})
        self.assertEqual((self.root / "index.json").read_bytes(), before)

    def test_gop_vao_thu_muc_co_san_ma_khong_ghi_de(self):
        self._tao_file("ClipNest/Đã xử lý/a.mp4", b"cu")
        self._tao_file("ClipNest/Đã xử lý/b.mp4", b"cu-b")
        self._tao_file("AutoReup/Đã xử lý/a.mp4", b"moi")
        lib._save_index([
            {"id": "p1", "key": "local:p1", "platform": "ClipNest", "rel": "ClipNest/Đã xử lý/a.mp4"},
            {"id": "p2", "key": "local:p2", "platform": "ClipNest", "rel": "ClipNest/Đã xử lý/b.mp4"},
        ])
        chuyen_du_lieu.doi_ten_nhom_thanh_pham("ClipNest", "AutoReup")
        self.assertEqual((self.root / "AutoReup/Đã xử lý/a.mp4").read_bytes(), b"moi")
        self.assertEqual((self.root / "ClipNest/Đã xử lý/a.mp4").read_bytes(), b"cu")   # còn nguyên chỗ cũ
        self.assertEqual((self.root / "AutoReup/Đã xử lý/b.mp4").read_bytes(), b"cu-b")
        cac_muc = {muc["id"]: muc for muc in self._cac_muc()}
        self.assertEqual(cac_muc["p1"]["rel"], "AutoReup/Đã xử lý/a.mp4")
        self.assertEqual(cac_muc["p2"]["rel"], "AutoReup/Đã xử lý/b.mp4")

    def test_khong_co_du_lieu_cu_thi_khong_lam_gi(self):
        lib._save_index([{"id": "v1", "key": "youtube:v", "platform": "YouTube", "rel": "YouTube/K/v.mp4"}])
        ket_qua = chuyen_du_lieu.doi_ten_nhom_thanh_pham("ClipNest", "AutoReup")
        self.assertEqual(ket_qua, {"moved_dir": False, "items": 0, "sources": 0})


if __name__ == "__main__":
    unittest.main()
