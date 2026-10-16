"""Tổng quan "Cần chú ý" (services/attention.py): gom việc cần người để mắt tới."""

import unittest
from unittest import mock

from backend.services import attention
from backend.services import library as lib

GB = 1024 ** 3


def _item(i, title="V", flow=None, publish=None, **kw):
    return {"id": i, "title": title, "missing": False, "product": None, "flow": flow, "publish": publish, **kw}


class CollectTest(unittest.TestCase):
    def collect(self, items=(), cookies=None, runs=(), free=50 * GB, now=1000.0):
        return attention.collect(list(items), cookies or {"platforms": []}, list(runs), free, now)

    def test_nothing_to_report(self):
        self.assertEqual(self.collect([_item("a", flow={"status": "done"})]), [])

    def test_failed_video_names_the_item_and_error(self):
        e = self.collect([_item("a", "Phim", flow={"status": "error", "error": "hết hạn mức", "attempts": 2})])[0]
        self.assertEqual((e["level"], e["href"]), ("error", "library.html?open=a"))
        self.assertIn("Phim", e["title"])
        self.assertIn("hết hạn mức", e["detail"])
        self.assertIn("2 lần", e["detail"])

    def test_many_failures_are_capped_with_a_summary_line(self):
        items = [_item(f"i{n}", flow={"status": "error", "error": "x"}) for n in range(8)]
        out = self.collect(items)
        self.assertEqual(len([e for e in out if e["key"].startswith("flow:i")]), attention.ITEMS_SHOWN)
        self.assertIn("3 video", next(e for e in out if e["key"] == "flow:more")["title"])

    def test_products_and_missing_files_are_ignored(self):
        bad = {"status": "error", "error": "x"}
        self.assertEqual(self.collect([_item("p", flow=bad, product="Quy trình A"), _item("m", flow=bad, missing=True)]), [])

    def test_paused_is_a_warning_and_errors_sort_first(self):
        out = self.collect([_item("p", flow={"status": "paused"}), _item("e", flow={"status": "error", "error": "x"})])
        self.assertEqual([e["level"] for e in out], ["error", "warn"])

    def test_studio_error_is_a_warning_until_auto_retries_run_out(self):
        some = self.collect([_item("a", publish={"status": "error", "error": "Studio tắt", "attempts": 1})])[0]
        self.assertEqual(some["level"], "warn")
        self.assertIn("Còn 2 lần", some["detail"])
        out = self.collect([_item("a", publish={"status": "error", "error": "Studio tắt", "attempts": 3})])[0]
        self.assertEqual(out["level"], "error")
        self.assertIn("gửi tay", out["detail"])
        self.assertEqual(self.collect([_item("a", publish={"status": "published"})]), [])

    def test_cookies_expired_and_expiring(self):
        st = {"platforms": [{"platform": "Bilibili", "expired": True}, {"platform": "Douyin", "expiring_soon": True, "expires_at": "2026-10-20T00:00:00+00:00"},
                            {"platform": "TikTok"}]}
        out = self.collect(cookies=st)
        self.assertEqual([(e["level"], e["do"]) for e in out], [("error", "settings"), ("warn", "settings")])
        self.assertIn("2026-10-20", out[1]["detail"])

    def test_disk_thresholds(self):
        self.assertEqual(self.collect(free=20 * GB), [])
        self.assertEqual(self.collect(free=None), [])
        self.assertEqual(self.collect(free=8 * GB)[0]["level"], "warn")
        e = self.collect(free=2 * GB)[0]
        self.assertEqual(e["level"], "error")
        self.assertIn("2.0 GB", e["title"])

    def test_run_error_only_when_recent_and_finished(self):
        run = {"id": "r", "workflow_id": "w", "name": "A", "status": "error", "error": "ffmpeg thiếu", "finished_at": 900.0}
        self.assertEqual(self.collect(runs=[run])[0]["href"], "schedule.html")
        self.assertEqual(self.collect(runs=[{**run, "finished_at": 900.0}], now=900.0 + attention.RUN_RECENT + 1), [])
        self.assertEqual(self.collect(runs=[{**run, "status": "running"}]), [])

    def test_total_is_capped(self):
        items = [_item(f"i{n}", flow={"status": "paused"}) for n in range(30)]
        st = {"platforms": [{"platform": p, "expired": True} for p in "ABCDEFGHIJKLMN"]}
        self.assertEqual(len(self.collect(items, st)), attention.ENTRIES_MAX)


class SnapshotTest(unittest.TestCase):
    def test_snapshot_counts_errors(self):
        with mock.patch.object(lib, "list_items", return_value=[]), \
                mock.patch.object(lib, "public_item", side_effect=lambda i: i), \
                mock.patch.object(attention.cookies, "status", return_value={"platforms": [{"platform": "Bilibili", "expired": True}]}), \
                mock.patch.object(attention.workflows, "public_runs", return_value=[]), \
                mock.patch.object(attention, "_free_bytes", return_value=100 * GB):
            d = attention.snapshot()
        self.assertEqual((d["errors"], len(d["entries"])), (1, 1))


if __name__ == "__main__":
    unittest.main()
