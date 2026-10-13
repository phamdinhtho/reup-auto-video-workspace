"""Chuyển nhóm Kho "ClipNest" sang "AutoReup": thư mục, đường dẫn trong chỉ mục, nền tảng và nguồn của quy trình theo lịch."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.services import library as lib
from backend.services import migrate, workflows


class MigratePlatformTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "kho"
        self.root.mkdir()
        self.wf_file = base / "workflows.json"
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "LIBRARY_ENABLED", True),
                         mock.patch.object(lib, "_index_cache", None),
                         mock.patch.object(workflows, "WORKFLOWS_FILE", self.wf_file)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _touch(self, rel, data=b"x"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def _items(self):
        return json.loads((self.root / "index.json").read_text(encoding="utf-8"))

    def test_moves_dir_and_rewrites_index_and_sources(self):
        self._touch("ClipNest/Đã xử lý/a.mp4")
        self._touch("ClipNest/Đã xử lý/a.jpg")
        self._touch("ClipNest/Đã xử lý/a.cues.json")
        self._touch("YouTube/K/v.mp4")
        lib._save_index([
            {"id": "p1", "key": "local:p1", "platform": "ClipNest", "title": "A", "rel": "ClipNest/Đã xử lý/a.mp4",
             "thumb_rel": "ClipNest/Đã xử lý/a.jpg", "cues_rel": "ClipNest/Đã xử lý/a.cues.json", "audio_rel": None},
            {"id": "v1", "key": "youtube:v", "platform": "YouTube", "title": "V", "rel": "YouTube/K/v.mp4"},
        ])
        self.wf_file.write_text(json.dumps([
            {"id": "w1", "name": "Q", "sources": ["ClipNest", "ClipNest/Thành phẩm", "YouTube"]},
        ]), encoding="utf-8")

        out = migrate.rename_product_platform("ClipNest", "AutoReup")

        self.assertTrue(out["moved_dir"])
        self.assertEqual((out["items"], out["sources"]), (1, 1))
        self.assertFalse((self.root / "ClipNest").exists())
        self.assertTrue((self.root / "AutoReup/Đã xử lý/a.mp4").is_file())
        items = {i["id"]: i for i in self._items()}
        self.assertEqual(items["p1"]["platform"], "AutoReup")
        self.assertEqual(items["p1"]["rel"], "AutoReup/Đã xử lý/a.mp4")
        self.assertEqual(items["p1"]["thumb_rel"], "AutoReup/Đã xử lý/a.jpg")
        self.assertEqual(items["p1"]["cues_rel"], "AutoReup/Đã xử lý/a.cues.json")
        self.assertIsNone(items["p1"]["audio_rel"])
        self.assertEqual(items["v1"]["rel"], "YouTube/K/v.mp4")             # mục khác không bị đụng
        wfs = json.loads(self.wf_file.read_text(encoding="utf-8"))
        self.assertEqual(wfs[0]["sources"], ["AutoReup", "AutoReup/Thành phẩm", "YouTube"])

    def test_is_idempotent(self):
        self._touch("ClipNest/Đã xử lý/a.mp4")
        lib._save_index([{"id": "p1", "key": "local:p1", "platform": "ClipNest", "rel": "ClipNest/Đã xử lý/a.mp4"}])
        migrate.rename_product_platform("ClipNest", "AutoReup")
        before = (self.root / "index.json").read_bytes()
        out = migrate.rename_product_platform("ClipNest", "AutoReup")
        self.assertEqual(out, {"moved_dir": False, "items": 0, "sources": 0})
        self.assertEqual((self.root / "index.json").read_bytes(), before)

    def test_merges_into_existing_dir_without_overwriting(self):
        self._touch("ClipNest/Đã xử lý/a.mp4", b"cu")
        self._touch("ClipNest/Đã xử lý/b.mp4", b"cu-b")
        self._touch("AutoReup/Đã xử lý/a.mp4", b"moi")                       # trùng tên: không được ghi đè
        lib._save_index([
            {"id": "p1", "key": "local:p1", "platform": "ClipNest", "rel": "ClipNest/Đã xử lý/a.mp4"},
            {"id": "p2", "key": "local:p2", "platform": "ClipNest", "rel": "ClipNest/Đã xử lý/b.mp4"},
        ])
        migrate.rename_product_platform("ClipNest", "AutoReup")
        self.assertEqual((self.root / "AutoReup/Đã xử lý/a.mp4").read_bytes(), b"moi")
        self.assertEqual((self.root / "ClipNest/Đã xử lý/a.mp4").read_bytes(), b"cu")   # còn nguyên chỗ cũ
        self.assertEqual((self.root / "AutoReup/Đã xử lý/b.mp4").read_bytes(), b"cu-b")
        items = {i["id"]: i for i in self._items()}
        self.assertEqual(items["p1"]["rel"], "AutoReup/Đã xử lý/a.mp4")       # file mới đã nằm ở đó nên đường dẫn đổi
        self.assertEqual(items["p2"]["rel"], "AutoReup/Đã xử lý/b.mp4")

    def test_nothing_to_do_without_old_data(self):
        lib._save_index([{"id": "v1", "key": "youtube:v", "platform": "YouTube", "rel": "YouTube/K/v.mp4"}])
        out = migrate.rename_product_platform("ClipNest", "AutoReup")
        self.assertEqual(out, {"moved_dir": False, "items": 0, "sources": 0})


if __name__ == "__main__":
    unittest.main()
