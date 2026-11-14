"""Dọn video đã Hoàn thành: xoá thành phẩm và mọi dữ liệu, giữ hồ sơ link để quét kênh/lưu link sau không tải lại.

Chạy trên thư mục Kho tạm, không đụng dữ liệu thật."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import don_kho
from backend.kho_video.services import kho as lib

URL = "https://youtu.be/abc12345678"


class CleanCompletedTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _file(self, rel, data=b"x" * 100):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return rel

    def _source(self, i="s1", url=URL, **extra):
        item = {"id": i, "key": lib.video_key(url), "url": url, "title": f"Gốc {i}", "channel": "Kênh A", "platform": "YouTube",
                "rel": self._file(f"YouTube/Kenh/{i}.mp4"), "ext": "mp4", "added_at": "2026-10-01T10:00:00", "size": 100,
                "audio_rel": self._file(f"YouTube/Kenh/{i}.m4a"), "audio_ext": "m4a",
                "thumb_rel": self._file(f"YouTube/Kenh/{i}.jpg"), "thumb_vi_rel": self._file(f"YouTube/Kenh/{i}.vi.jpg"),
                "srt_rel": self._file(f"YouTube/Kenh/{i}.srt"), "cues_rel": self._file(f"YouTube/Kenh/{i}.cues.json"),
                "tr_rel": self._file(f"YouTube/Kenh/{i}.tr.json"), "scan_rel": self._file(f"YouTube/Kenh/{i}.chu.json"),
                "voice_rel": f"YouTube/Kenh/{i}.voice", "stages": {"download": {"status": "success"}}, "edit": {"count": 1},
                "flow": {"status": "done", "job_id": "j1", "title_vi": "Tên Việt"}}
        self._file(f"YouTube/Kenh/{i}.voice/vi.mp3")
        self._file(f"YouTube/Kenh/{i}.voice/render/dub.mp4")
        item.update(extra)
        return item

    def _product(self, i, source_id="s1", completed=True):
        item = {"id": i, "key": f"local:{i}", "url": "", "title": f"Thành phẩm {i}", "platform": "AutoReup", "ext": "mp4",
                "rel": self._file(f"AutoReup/Thanh pham/{i}.mp4"), "thumb_rel": self._file(f"AutoReup/Thanh pham/{i}.jpg"),
                "added_at": "2026-10-02T10:00:00", "size": 100, "product": {"workflow": "W", "source_id": source_id}}
        if completed:
            item["completed"] = True
        return item

    def _exists(self, rel):
        return (self.root / rel).exists()

    def test_removes_products_and_all_source_data_but_keeps_the_link_record(self):
        lib._save_index([self._source(), self._product("p1"), self._product("p2")])
        out = lib.clean_completed(["s1"])
        self.assertEqual((out["cleaned"], out["products"], out["skipped"]), (1, 2, []))
        self.assertGreater(out["freed"], 0)
        # thành phẩm: file và hồ sơ đều mất
        self.assertIsNone(lib.get_item("p1"))
        self.assertIsNone(lib.get_item("p2"))
        for rel in ("AutoReup/Thanh pham/p1.mp4", "AutoReup/Thanh pham/p1.jpg", "AutoReup/Thanh pham/p2.mp4"):
            self.assertFalse(self._exists(rel), rel)
        # video gốc: mọi file mất, trừ ảnh bìa gốc
        for rel in ("s1.mp4", "s1.m4a", "s1.vi.jpg", "s1.srt", "s1.cues.json", "s1.tr.json", "s1.chu.json", "s1.voice/vi.mp3", "s1.voice/render/dub.mp4"):
            self.assertFalse(self._exists("YouTube/Kenh/" + rel), rel)
        self.assertTrue(self._exists("YouTube/Kenh/s1.jpg"))
        # hồ sơ giữ link, tên, kênh, ảnh bìa, dấu quy trình và đánh dấu đã dọn + hoàn thành
        s = lib.get_item("s1")
        self.assertEqual((s["url"], s["key"], s["title"], s["channel"]), (URL, lib.video_key(URL), "Gốc s1", "Kênh A"))
        self.assertEqual(s["thumb_rel"], "YouTube/Kenh/s1.jpg")
        self.assertEqual((s["flow"]["status"], s["flow"]["title_vi"]), ("done", "Tên Việt"))
        self.assertTrue(s["completed"])
        self.assertEqual(s["archived"]["reason"], "Hoàn thành")
        self.assertEqual(s["size"], 0)
        for key in lib._DERIVED_KEYS:
            self.assertNotIn(key, s)

    def test_crawl_and_save_still_see_the_video_so_it_is_not_downloaded_again(self):
        lib._save_index([self._source(), self._product("p1")])
        lib.clean_completed(["s1"])
        self.assertEqual(lib.find_by_key(lib.video_key(URL))["id"], "s1")           # luu_vao_kho/crawl bỏ qua video đã có
        self.assertEqual(lib.check_urls([URL]), {URL: "s1"})
        self.assertTrue(lib.public_item(lib.get_item("s1"))["archived"])

    def test_source_completed_without_products_is_cleaned_too(self):
        lib._save_index([self._source(completed=True)])
        out = lib.clean_completed(["s1"])
        self.assertEqual((out["cleaned"], out["products"]), (1, 0))
        self.assertFalse(self._exists("YouTube/Kenh/s1.mp4"))

    def test_not_eligible_items_are_left_alone(self):
        lib._save_index([
            self._source("a1"), self._product("pa", "a1", completed=False),                 # thành phẩm chưa Hoàn thành
            self._source("b2"),                                                              # video gốc chưa đánh dấu, không có thành phẩm
            self._source("c3", url="https://youtu.be/ccc12345678", flow={"status": "running", "job_id": "j"}, completed=True),   # chưa xử lý xong
            self._source("d4", url="https://youtu.be/ddd12345678"), self._product("pd1", "d4"), self._product("pd2", "d4", completed=False),  # còn thành phẩm chưa xong
        ])
        out = lib.clean_completed(["a1", "b2", "c3", "d4", "khong-co", "pa"])
        self.assertEqual(out["cleaned"], 0)
        self.assertEqual(sorted(out["skipped"]), sorted(["a1", "b2", "c3", "d4", "khong-co", "pa"]))
        for rel in ("a1.mp4", "b2.mp4", "c3.mp4", "d4.mp4"):
            self.assertTrue(self._exists("YouTube/Kenh/" + rel), rel)
        self.assertIsNotNone(lib.get_item("pa"))
        self.assertIsNotNone(lib.get_item("pd1"))
        self.assertTrue(self._exists("AutoReup/Thanh pham/pd1.mp4"))

    def test_second_run_has_nothing_left_to_clean(self):
        lib._save_index([self._source(), self._product("p1")])
        self.assertEqual(lib.clean_completed(["s1"])["cleaned"], 1)
        again = lib.clean_completed(["s1"])
        self.assertEqual((again["cleaned"], again["skipped"]), (0, ["s1"]))

    def test_a_product_of_another_video_is_not_touched(self):
        lib._save_index([self._source("s1"), self._product("p1", "s1"), self._source("s2", url="https://youtu.be/zzz12345678"), self._product("p2", "s2")])
        lib.clean_completed(["s1"])
        self.assertIsNotNone(lib.get_item("p2"))
        self.assertTrue(self._exists("AutoReup/Thanh pham/p2.mp4"))
        self.assertTrue(self._exists("YouTube/Kenh/s2.mp4"))

    def test_candidates_list_matches_what_gets_cleaned(self):
        lib._save_index([self._source("s1"), self._product("p1", "s1"), self._source("s2", url="https://youtu.be/zzz12345678"),
                         self._product("p2", "s2", completed=False)])
        found = don_kho.ung_vien_hoan_thanh(lib.list_items())
        self.assertEqual([c["id"] for c in found["items"]], ["s1"])
        self.assertEqual((found["count"], found["products"]), (1, 1))
        self.assertEqual(found["items"][0]["title"], "Tên Việt")                       # ưu tiên tên tiếng Việt
        self.assertGreater(found["bytes"], 400)                                         # video + tiếng + bản tiếng + thành phẩm
        lib.clean_completed(["s1"])
        self.assertEqual(don_kho.ung_vien_hoan_thanh(lib.list_items())["count"], 0)

    def test_disabled_library_does_nothing(self):
        lib._save_index([self._source(completed=True)])
        with mock.patch.object(lib, "LIBRARY_ENABLED", False):
            self.assertEqual(lib.clean_completed(["s1"])["cleaned"], 0)
        self.assertTrue(self._exists("YouTube/Kenh/s1.mp4"))


if __name__ == "__main__":
    unittest.main()
