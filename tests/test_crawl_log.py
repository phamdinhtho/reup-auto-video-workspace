"""Nhật ký kết quả từng video của lần lưu kênh (dòng thời gian ở trang Kênh đã lưu)."""

import unittest

from backend.services import library_crawl


def _crawl():
    return {"id": "c1", "profile_id": "p1", "name": "K", "platform": "Bilibili", "limit": 20, "offset": 0, "status": "running",
            "total": 20, "done": 0, "saved": 0, "skipped": 0, "failed": 0, "current": None, "error": None, "errors": [],
            "log": [], "created": 1.0}


class CrawlLogTest(unittest.TestCase):
    def test_entries_have_status_title_and_time(self):
        c = _crawl()
        library_crawl._log(c, "Video A", "saved")
        library_crawl._log(c, "Video B", "skipped")
        library_crawl._log(c, "Video C", "failed", "491011 bytes read, 27673878 more expected")
        self.assertEqual([e["status"] for e in c["log"]], ["saved", "skipped", "failed"])
        self.assertIsNone(c["log"][0]["error"])
        self.assertIn("491011", c["log"][2]["error"])
        self.assertTrue(all(isinstance(e["at"], float) for e in c["log"]))

    def test_log_is_bounded_and_keeps_the_latest(self):
        c = _crawl()
        for i in range(library_crawl.LOG_MAX + 5):
            library_crawl._log(c, f"v{i}", "saved")
        self.assertEqual(len(c["log"]), library_crawl.LOG_MAX)
        self.assertEqual(c["log"][0]["title"], "v5")

    def test_long_text_is_truncated(self):
        c = _crawl()
        library_crawl._log(c, "t" * 500, "failed", "e" * 900)
        self.assertEqual(len(c["log"][0]["title"]), 200)
        self.assertEqual(len(c["log"][0]["error"]), 300)

    def test_log_is_part_of_public_state(self):
        c = _crawl()
        library_crawl._log(c, "A", "saved")
        self.assertEqual(library_crawl._crawl_public(c)["log"][0]["title"], "A")


if __name__ == "__main__":
    unittest.main()
