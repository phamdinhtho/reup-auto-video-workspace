"""Kiểm tra backend/services/store.py. Chạy: python -m unittest discover -s tests -t ."""

from pathlib import Path
import tempfile
import unittest

from fastapi import HTTPException

from backend.services.store import new_id, read_json, write_json, write_private


class StoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_missing_file_returns_none(self):
        self.assertIsNone(read_json(self.dir / "khong-co.json", "file thử"))

    def test_roundtrip_keeps_vietnamese_and_leaves_no_tmp(self):
        path = self.dir / "con" / "du-lieu.json"             # thư mục cha chưa có: write_json tự tạo
        data = [{"id": "a1", "title": "Kênh nấu ăn: Phở bò"}]
        write_json(path, data, "file thử")
        self.assertEqual(read_json(path, "file thử"), data)
        self.assertIn("Phở bò", path.read_text(encoding="utf-8"))   # ensure_ascii=False
        self.assertEqual([p.name for p in path.parent.iterdir()], ["du-lieu.json"])

    def test_corrupt_file_raises_500_and_is_not_overwritten(self):
        path = self.dir / "hong.json"
        path.write_text("{ không phải json", encoding="utf-8")
        with self.assertRaises(HTTPException) as ctx:
            read_json(path, "file thử")
        self.assertEqual(ctx.exception.status_code, 500)
        self.assertIn("hong.json", ctx.exception.detail)
        self.assertEqual(path.read_text(encoding="utf-8"), "{ không phải json")

    def test_unwritable_location_raises_503(self):
        blocker = self.dir / "la-file"
        blocker.write_text("x", encoding="utf-8")
        with self.assertRaises(HTTPException) as ctx:
            write_json(blocker / "con.json", {}, "file thử", "thư mục kho")   # cha là file, không tạo được
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn("thư mục kho", ctx.exception.detail)

    def test_write_private_overwrites_and_returns_path(self):
        path = self.dir / "bi-mat.txt"
        self.assertEqual(write_private(path, "dài hơn bản sau"), str(path))
        write_private(path, "ngắn")
        self.assertEqual(path.read_text(encoding="utf-8"), "ngắn")      # O_TRUNC: không sót phần cũ

    def test_new_id_is_12_hex_and_unique(self):
        ids = {new_id() for _ in range(500)}
        self.assertEqual(len(ids), 500)
        self.assertTrue(all(len(i) == 12 and int(i, 16) >= 0 for i in ids))


if __name__ == "__main__":
    unittest.main()
