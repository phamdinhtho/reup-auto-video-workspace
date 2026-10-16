"""Gợi ý dọn Kho (services/cleanup.py) và dọn file gốc giữ hồ sơ (library.archive_item)."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.routes import library as routes
from backend.schemas import LibraryCleanup
from backend.services import cleanup
from backend.services import library as lib

DONE = {"status": "done", "job_id": None, "langs": [], "error": None, "at": "2026-10-10T10:00:00", "by": "A", "attempts": 1}


class CleanupCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        self.root.mkdir(parents=True)
        items = []
        # s1: xong + thành phẩm đã đăng -> ứng viên chính; có file tiếng riêng và thư mục tiếng đã đọc
        items.append(self.src("s1", "Bilibili/K/s1.mp4", 1000, audio="Bilibili/K/s1.m4a", audio_size=200, voice=True))
        items.append(self.prod("p1", "s1", {"status": "published"}))
        # s2: xong + thành phẩm chưa đăng -> chỉ khi chọn gồm cả chưa đăng
        items.append(self.src("s2", "Bilibili/K/s2.mp4", 500))
        items.append(self.prod("p2", "s2", None))
        # s3: chưa xử lý, s4: xong nhưng không có thành phẩm, s5: thành phẩm đã mất file
        items.append(self.src("s3", "Bilibili/K/s3.mp4", 300, flow=None))
        items.append(self.src("s4", "Bilibili/K/s4.mp4", 300))
        items.append(self.src("s5", "Bilibili/K/s5.mp4", 300))
        items.append(self.prod("p5", "s5", {"status": "published"}, with_file=False))
        # s6: một thành phẩm đã đăng, một chưa -> chưa phải "đã đăng xong"
        items.append(self.src("s6", "Bilibili/K/s6.mp4", 400))
        items.append(self.prod("p6a", "s6", {"status": "published"}))
        items.append(self.prod("p6b", "s6", {"status": "sent"}))
        lib._save_index(items)

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _write(self, rel, size):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)

    def src(self, iid, rel, size, flow=DONE, audio=None, audio_size=0, voice=False):
        self._write(rel, size)
        url = f"https://www.bilibili.com/video/BV{iid}"
        item = {"id": iid, "key": lib.video_key(url), "url": url, "title": f"Video {iid}", "platform": "Bilibili",
                "channel": "K", "rel": rel, "ext": "mp4", "size": size, "added_at": "2026-10-01T10:00:00", "flow": flow}
        if audio:
            self._write(audio, audio_size)
            item.update(audio_rel=audio, audio_ext="m4a")
        if voice:
            self._write("Bilibili/K/s1.voice/vi.mp3", 50)
            item["voice_rel"] = "Bilibili/K/s1.voice"
        return item

    def prod(self, pid, source_id, publish, with_file=True):
        rel = f"AutoReup/Thanh pham A/{pid}.mp4"
        if with_file:
            self._write(rel, 100)
        item = {"id": pid, "key": f"local:{pid}", "url": "", "title": f"Thành phẩm {pid}", "platform": lib.PRODUCT_PLATFORM, "rel": rel, "ext": "mp4",
                "size": 100, "added_at": "2026-10-02T10:00:00", "flow": DONE, "product": {"workflow": "A", "source_id": source_id}}
        if publish:
            item["publish"] = {"status": publish["status"]}
        return item

    def ids(self, **kw):
        return [c["id"] for c in cleanup.candidates(lib.list_items(), **kw)["items"]]


class CandidatesTest(CleanupCase):
    def test_default_only_fully_published_sources(self):
        self.assertEqual(self.ids(), ["s1"])

    def test_unposted_adds_sources_with_unpublished_products(self):
        self.assertEqual(sorted(self.ids(include_unposted=True)), ["s1", "s2", "s6"])
        out = {c["id"]: c for c in cleanup.candidates(lib.list_items(), True)["items"]}
        self.assertTrue(out["s1"]["posted"])
        self.assertFalse(out["s2"]["posted"])
        self.assertEqual(out["s6"]["reason"], cleanup.REASON_UNPOSTED)

    def test_size_counts_video_and_separate_audio_file(self):
        c = cleanup.candidates(lib.list_items())
        self.assertEqual(c["items"][0]["size"], 1200)
        self.assertEqual((c["count"], c["bytes"]), (1, 1200))

    def test_products_never_candidates(self):
        self.assertFalse({"p1", "p2", "p6a"} & set(self.ids(include_unposted=True)))


class ArchiveTest(CleanupCase):
    def test_archive_frees_files_but_keeps_the_record_for_dedupe(self):
        freed = lib.archive_item("s1", "Đã đăng xong")
        self.assertEqual(freed, 1000 + 200 + 50)
        item = lib.get_item("s1")
        self.assertTrue(item["archived"]["freed"] and item["archived"]["reason"] == "Đã đăng xong")
        self.assertEqual(item["size"], 0)
        self.assertFalse((self.root / "Bilibili/K/s1.mp4").exists())
        self.assertFalse((self.root / "Bilibili/K/s1.voice").exists())
        pub = lib.public_item(item)
        self.assertTrue(pub["archived"] and pub["missing"])
        # Quét kênh sau vẫn thấy video này: không tải lại, không xử lý trùng
        self.assertEqual(lib.find_by_key(lib.video_key("https://www.bilibili.com/video/BVs1"))["id"], "s1")
        self.assertEqual(lib.check_urls(["https://www.bilibili.com/video/BVs1"]), {"https://www.bilibili.com/video/BVs1": "s1"})
        self.assertIsNone(lib.archive_item("s1"))                                     # dọn lần hai không làm gì
        self.assertEqual(lib.usage()["bytes"], sum(i.get("size") or 0 for i in lib.list_items()))

    def test_archived_item_is_not_a_candidate_again(self):
        lib.archive_item("s1")
        self.assertEqual(self.ids(), [])

    def test_products_survive_archiving_the_source(self):
        lib.archive_item("s1")
        self.assertTrue((self.root / "AutoReup/Thanh pham A/p1.mp4").is_file())

    def test_service_archive_rechecks_candidates_on_the_server(self):
        out = cleanup.archive(["s1", "s3", "s4", "khong-co", "s1"])        # s3 chưa xử lý, s4 không có thành phẩm
        self.assertEqual((out["archived"], out["freed"]), (1, 1250))
        self.assertEqual(sorted(out["skipped"]), ["khong-co", "s3", "s4"])
        self.assertTrue((self.root / "Bilibili/K/s3.mp4").is_file())
        self.assertTrue((self.root / "Bilibili/K/s4.mp4").is_file())
        nope = cleanup.archive(["s2"])                                       # chưa đăng và không chọn "gồm cả chưa đăng"
        self.assertEqual((nope["archived"], nope["skipped"]), (0, ["s2"]))
        ok = cleanup.archive(["s2"], include_unposted=True)
        self.assertEqual(ok["archived"], 1)


class RouteTest(CleanupCase):
    def test_list_and_archive_routes(self):
        listed = asyncio.run(routes.api_library_cleanup_list(False))
        self.assertEqual([c["id"] for c in listed["items"]], ["s1"])
        done = asyncio.run(routes.api_library_cleanup(LibraryCleanup(item_ids=["s1"])))
        self.assertEqual(done["archived"], 1)
        self.assertEqual(asyncio.run(routes.api_library_cleanup_list(False))["count"], 0)


if __name__ == "__main__":
    unittest.main()
