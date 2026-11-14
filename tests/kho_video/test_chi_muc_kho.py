"""Kiểm tra bản chụp chỉ đọc của chỉ mục Kho (cache theo chữ ký file) và các hàm tra cứu dùng nó."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import kho as lib


def _item(i, key="youtube:a", rel=None, added="2026-10-01T10:00:00"):
    return {"id": i, "key": key, "url": f"https://youtu.be/{i}", "title": f"Video {i}", "rel": rel or f"YouTube/K/{i}.mp4",
            "ext": "mp4", "added_at": added}


class LibraryIndexTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _touch(self, rel):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")

    def test_get_item_by_id_and_missing(self):
        lib._save_index([_item("a1"), _item("b2")])
        self.assertEqual(lib.get_item("b2")["title"], "Video b2")
        self.assertIsNone(lib.get_item("khong-co"))

    def test_backfill_sizes_fills_old_items_once(self):
        self._touch("YouTube/K/a1.mp4")
        self._touch("YouTube/K/b2.mp4")
        lib._save_index([_item("a1"), {**_item("b2"), "width": 1920, "height": 1080}, _item("mat-file")])
        with mock.patch.object(lib, "probe_size", return_value=(854, 480)) as probe:
            self.assertEqual(lib.backfill_sizes(), 1)           # chỉ a1: b2 đã có, mat-file không còn file
            probe.assert_called_once()
            self.assertEqual(lib.backfill_sizes(), 0)           # lần sau không probe lại mục đã có
        self.assertEqual((lib.get_item("a1")["width"], lib.get_item("a1")["height"]), (854, 480))
        self.assertEqual(lib.get_item("b2")["width"], 1920)
        self.assertIsNone(lib.get_item("mat-file").get("width"))

    def test_backfill_marks_unreadable_items_and_does_not_probe_them_again(self):
        self._touch("YouTube/K/a1.mp4")
        lib._save_index([_item("a1")])
        with mock.patch.object(lib, "probe_size", return_value=(None, None)) as probe:
            self.assertEqual(lib.backfill_sizes(), 0)
            self.assertEqual(lib.backfill_sizes(), 0)
            probe.assert_called_once()                          # lần khởi động sau không probe lại
        self.assertTrue(lib.get_item("a1")["size_probed"])

    def test_probe_size_without_ffprobe_returns_none(self):
        with mock.patch.object(lib.shutil, "which", return_value=None):
            self.assertEqual(lib.probe_size(self.root / "x.mp4"), (None, None))

    def test_second_lookup_does_not_reparse_the_index(self):
        lib._save_index([_item("a1")])
        lib.get_item("a1")
        with mock.patch.object(lib, "_load_index", side_effect=AssertionError("không được đọc lại")):
            self.assertEqual(lib.get_item("a1")["id"], "a1")
            self.assertEqual(len(lib.list_items()), 1)

    def test_writer_changes_are_visible_to_readers(self):
        lib._save_index([_item("a1")])
        self.assertIsNone(lib.get_item("a1").get("flow"))          # nạp bản chụp
        self.assertTrue(lib.set_flow("a1", "done", job_id="j1"))
        self.assertEqual(lib.get_item("a1")["flow"]["status"], "done")

    def test_flow_keeps_vietnamese_title_for_the_same_job_only(self):
        lib._save_index([_item("a1")])
        lib.set_flow("a1", "done", job_id="j1", title_vi="  Tên   tiếng Việt ")
        self.assertEqual(lib.public_item(lib.get_item("a1"))["flow"]["title_vi"], "Tên tiếng Việt")      # gọn khoảng trắng
        lib.set_flow("a1", "done", job_id="j1")                         # đổi trạng thái của cùng tác vụ: giữ tên
        self.assertEqual(lib.get_item("a1")["flow"]["title_vi"], "Tên tiếng Việt")
        lib.set_flow("a1", "done", job_id="j2")                         # tác vụ mới: tên cũ không còn đúng
        self.assertNotIn("title_vi", lib.get_item("a1")["flow"])
        self.assertIsNone(lib.public_item(lib.get_item("a1"))["flow"]["title_vi"])

    def test_set_flow_titles_fills_only_missing_names_of_the_matching_job(self):
        lib._save_index([_item("a1"), _item("b2"), _item("c3"), _item("d4")])
        lib.set_flow("a1", "done", job_id="j1")
        lib.set_flow("b2", "done", job_id="j2", title_vi="Đã có")
        lib.set_flow("c3", "done", job_id="j3")
        n = lib.set_flow_titles([("a1", "j1", "Tên A"), ("b2", "j2", "Tên khác"), ("c3", "j-khac", "Sai tác vụ"), ("d4", "j4", "Chưa xử lý"),
                                 ("khong-co", "j9", "Không có mục")])
        self.assertEqual(n, 1)
        self.assertEqual(lib.get_item("a1")["flow"]["title_vi"], "Tên A")
        self.assertEqual(lib.get_item("b2")["flow"]["title_vi"], "Đã có")      # không đè tên đã có
        self.assertNotIn("title_vi", lib.get_item("c3")["flow"])
        self.assertIsNone(lib.get_item("d4").get("flow"))
        self.assertEqual(lib.set_flow_titles([]), 0)

    def test_finished_source_can_be_completed_but_unprocessed_one_cannot(self):
        lib._save_index([_item("a1"), _item("b2"), {**_item("p1"), "platform": "AutoReup", "product": {"workflow": "W", "source_id": "a1"}}])
        lib.set_flow("a1", "done", job_id="j1")
        self.assertTrue(lib.toggle_completed("a1", True))
        self.assertTrue(lib.get_item("a1")["completed"])
        self.assertFalse(lib.toggle_completed("b2", True))              # chưa xử lý: không có gì để hoàn thành
        self.assertFalse(lib.toggle_completed("khong-co", True))
        self.assertTrue(lib.toggle_completed("p1", True))               # thành phẩm vẫn như cũ
        self.assertTrue(lib.toggle_completed("a1", False))
        self.assertNotIn("completed", lib.get_item("a1"))
        self.assertFalse(lib.toggle_completed("b2", False))             # không có dấu để bỏ

    def test_redoing_a_source_clears_its_completed_mark_but_not_a_products(self):
        lib._save_index([_item("a1"), {**_item("p1"), "platform": "AutoReup", "product": {"workflow": "W", "source_id": "a1"}}])
        lib.set_flow("a1", "done", job_id="j1")
        lib.toggle_completed("a1", True)
        lib.toggle_completed("p1", True)
        lib.set_flow("a1", "done", job_id="j1")                         # cùng tác vụ đổi trạng thái: giữ dấu
        self.assertTrue(lib.get_item("a1")["completed"])
        lib.set_flow("a1", "running", job_id="j2")                      # chạy lại bằng tác vụ mới: dấu cũ hết đúng
        self.assertNotIn("completed", lib.get_item("a1"))
        lib.set_flow("a1", None)
        self.assertTrue(lib.get_item("p1")["completed"])                # thành phẩm giữ nguyên

    def test_resetting_a_completed_source_clears_the_mark(self):
        lib._save_index([_item("a1")])
        lib.set_flow("a1", "done", job_id="j1")
        lib.toggle_completed("a1", True)
        lib.set_flow("a1", None)                                        # "Đặt lại"
        self.assertNotIn("completed", lib.get_item("a1"))
        self.assertNotIn("flow", lib.get_item("a1"))

    def test_external_edit_of_index_file_is_picked_up(self):
        lib._save_index([_item("a1")])
        lib.get_item("a1")
        (self.root / "index.json").write_text(json.dumps([_item("a1"), _item("moi-them-tay")], indent=2), encoding="utf-8")
        self.assertEqual(lib.get_item("moi-them-tay")["id"], "moi-them-tay")

    def test_duplicate_id_returns_first(self):
        first, second = _item("trung"), _item("trung")
        second["title"] = "Bản thứ hai"
        lib._save_index([first, second])
        self.assertEqual(lib.get_item("trung")["title"], "Video trung")

    def test_find_by_key_takes_first_item_that_still_has_a_file(self):
        lib._save_index([_item("a1", "youtube:k", "YouTube/K/mat.mp4"), _item("b2", "youtube:k"), _item("c3", "youtube:k")])
        self._touch("YouTube/K/b2.mp4")
        self._touch("YouTube/K/c3.mp4")
        self.assertEqual(lib.find_by_key("youtube:k")["id"], "b2")
        self.assertIsNone(lib.find_by_key("youtube:khac"))

    def test_check_urls_takes_last_item_with_file_and_skips_junk(self):
        lib._save_index([_item("a1", "youtube:k"), _item("b2", "youtube:k"), _item("c3", "youtube:z", "YouTube/K/mat.mp4")])
        self._touch("YouTube/K/a1.mp4")
        self._touch("YouTube/K/b2.mp4")
        found = lib.check_urls(["https://youtu.be/k", "https://youtu.be/z", "https://youtu.be/khong-co", 123, None])
        self.assertEqual(found, {"https://youtu.be/k": "b2"})        # z mất file; mục không hợp lệ bị bỏ

    def test_list_items_newest_first(self):
        lib._save_index([_item("cu", added="2026-01-01T00:00:00"), _item("moi", added="2026-10-01T00:00:00")])
        self.assertEqual([i["id"] for i in lib.list_items()], ["moi", "cu"])

    def test_delete_item_removes_it_from_lookups(self):
        lib._save_index([_item("a1"), _item("b2")])
        self._touch("YouTube/K/a1.mp4")
        lib.get_item("a1")
        self.assertTrue(lib.delete_item("a1"))
        self.assertIsNone(lib.get_item("a1"))
        self.assertIsNotNone(lib.get_item("b2"))


if __name__ == "__main__":
    unittest.main()
