"""Nút Xoá thành phẩm ở Kho: route `DELETE /api/library/{id}` (backend/kho_video/routes/kho.py) chặn xoá khi thành phẩm đang chờ hoặc đang được đăng,
còn lại xoá file và dữ liệu đi kèm, video gốc giữ nguyên. Chạy trên Kho tạm, không đụng dữ liệu thật."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import dang_trinh_duyet


class XoaThanhPhamTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self.work = Path(self._tmp.name) / "work"
        self.work.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None)):
            p.start()
            self.addCleanup(p.stop)
        nguon = self.root / "YouTube" / "K" / "goc.mp4"
        nguon.parent.mkdir(parents=True)
        nguon.write_bytes(b"goc")
        lib._save_index([{"id": "src1", "key": "k:src1", "url": "", "title": "Gốc", "rel": "YouTube/K/goc.mp4", "ext": "mp4", "size": 3,
                          "flow": {"status": "done"}}])
        self.nguon = nguon

    def thanh_pham(self, ten="Xuyên Không") -> dict:
        f = self.work / f"{ten}.mp4"
        f.write_bytes(b"thanh pham")
        return lib.add_product(f, ten, "Xử lý - Thử", "src1", 60.0, None, thay_ban_cu=False)

    def xoa(self, ma):
        return asyncio.run(route.api_library_delete(ma))

    def test_deletes_the_product_file_and_keeps_the_source_video(self):
        tp = self.thanh_pham()
        file_tp = lib._file_path(lib.get_item(tp["id"]))
        self.assertTrue(file_tp.is_file())
        with mock.patch.object(dang_trinh_duyet, "dang_cho_muc", return_value=False):
            self.assertEqual(self.xoa(tp["id"]), {"ok": True})
        self.assertIsNone(lib.get_item(tp["id"]))
        self.assertFalse(file_tp.exists())
        self.assertTrue(self.nguon.is_file(), "video gốc phải còn nguyên")
        self.assertIsNotNone(lib.get_item("src1"))

    def test_refuses_to_delete_while_the_product_is_queued_or_being_published(self):
        tp = self.thanh_pham()
        with mock.patch.object(dang_trinh_duyet, "dang_cho_muc", return_value=True) as hoi:
            with self.assertRaises(HTTPException) as e:
                self.xoa(tp["id"])
        hoi.assert_called_once_with(tp["id"])
        self.assertEqual(e.exception.status_code, 409)
        self.assertIn("đang chờ hoặc đang được đăng", e.exception.detail)
        self.assertIsNotNone(lib.get_item(tp["id"]), "bị chặn thì mục và file phải còn nguyên")
        self.assertTrue(lib._file_path(lib.get_item(tp["id"])).is_file())

    def test_unknown_id_is_404_and_deleting_one_of_two_duplicates_leaves_the_other(self):
        a, b = self.thanh_pham("A"), self.thanh_pham("B")             # hai thành phẩm cùng video (tình huống chạy hai lần)
        with mock.patch.object(dang_trinh_duyet, "dang_cho_muc", return_value=False):
            with self.assertRaises(HTTPException) as e:
                self.xoa("khong-co")
            self.assertEqual(e.exception.status_code, 404)
            self.xoa(a["id"])
        self.assertIsNone(lib.get_item(a["id"]))
        self.assertIsNotNone(lib.get_item(b["id"]))


if __name__ == "__main__":
    unittest.main()
