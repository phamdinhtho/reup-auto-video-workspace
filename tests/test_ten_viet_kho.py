"""Tên tiếng Việt của video đã xử lý: lưu vào dấu quy trình của Kho khi tác vụ xong và bù cho mục cũ lúc khởi động."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.services.giong_noi import long_tieng as dub
from backend.services.kho_video import kho as lib


def _item(i):
    return {"id": i, "key": f"bilibili:{i}", "url": f"https://www.bilibili.com/video/{i}", "title": f"原题 {i}", "rel": f"Bilibili/K/{i}.mp4",
            "ext": "mp4", "added_at": "2026-10-01T10:00:00"}


class TitleViFlowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name) / "kho"
        root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", root), mock.patch.object(lib, "INDEX_FILE", root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_finished_job_stores_its_vietnamese_title(self):
        lib._save_index([_item("a1")])
        lib.set_flow("a1", "running", job_id="j1")
        with mock.patch.object(dub, "_cac_tac_vu", {"j1": {"status": "done", "meta": {"title": "原题 a1", "titleVi": "Tên tiếng Việt"}}}):
            dub._sync_library_flow("a1", "j1", ["vi"])
        flow = lib.public_item(lib.get_item("a1"))["flow"]
        self.assertEqual((flow["status"], flow["title_vi"]), ("done", "Tên tiếng Việt"))

    def test_failed_or_cancelled_job_stores_no_title(self):
        lib._save_index([_item("a1")])
        lib.set_flow("a1", "running", job_id="j1")
        with mock.patch.object(dub, "_cac_tac_vu", {"j1": {"status": "error", "error": "lỗi", "meta": {"titleVi": "Không được lưu"}}}):
            dub._sync_library_flow("a1", "j1", ["vi"])
        self.assertIsNone(lib.public_item(lib.get_item("a1"))["flow"]["title_vi"])

    def test_job_without_meta_is_fine(self):
        lib._save_index([_item("a1")])
        lib.set_flow("a1", "running", job_id="j1")
        for meta in (None, {}, "x", {"titleVi": ""}, {"titleVi": 5}):
            with self.subTest(meta=meta), mock.patch.object(dub, "_cac_tac_vu", {"j1": {"status": "done", "meta": meta}}):
                lib.set_flow("a1", "running", job_id="j1")
                dub._sync_library_flow("a1", "j1", [])
                self.assertEqual(lib.get_item("a1")["flow"]["status"], "done")
                self.assertNotIn("title_vi", lib.get_item("a1")["flow"])

    def test_startup_fills_names_of_items_processed_before(self):
        lib._save_index([_item("a1"), _item("b2"), _item("c3")])
        lib.set_flow("a1", "done", job_id="j1")                         # xử lý từ trước: chưa có tên, tác vụ còn lưu
        lib.set_flow("b2", "done", job_id="j-het-han")                  # tác vụ đã hết hạn: không bù được
        lib.set_flow("c3", "done", job_id="j3", title_vi="Đã có tên")   # đã có tên: giữ
        jobs = {"j1": {"status": "done", "meta": {"titleVi": "Tên A"}}, "j3": {"status": "done", "meta": {"titleVi": "Tên khác"}}}
        with mock.patch.object(dub, "_cac_tac_vu", jobs):
            dub.reconcile_library_flow()
        self.assertEqual(lib.get_item("a1")["flow"]["title_vi"], "Tên A")
        self.assertNotIn("title_vi", lib.get_item("b2")["flow"])
        self.assertEqual(lib.get_item("c3")["flow"]["title_vi"], "Đã có tên")


if __name__ == "__main__":
    unittest.main()
