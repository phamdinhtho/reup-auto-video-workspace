"""Thống kê kênh đã lưu (services/profile_stats.py): đếm video của kênh trong Kho, mốc quét, trạng thái Lịch."""

import unittest

from backend.services import profile_stats

BILI = {"id": "p1", "name": "东方", "platform": "Bilibili", "url": "https://space.bilibili.com/1", "crawled_to": 30, "crawl_complete": False,
        "crawled_at": 1700000000.0}
DOUYIN = {"id": "p2", "name": "抖", "platform": "Douyin", "url": "https://www.douyin.com/user/x"}
TIKTOK = {"id": "p3", "name": "tt", "platform": "TikTok", "url": "https://www.tiktok.com/@tt"}


def _item(i, pid, flow=None, product=None, added="2026-10-10T10:00:00"):
    return {"id": i, "profile_id": pid, "flow": flow, "product": product, "added_at": added}


class CollectTest(unittest.TestCase):
    def collect(self, items, profiles=(BILI, DOUYIN, TIKTOK), state=None, crawling=()):
        return profile_stats.collect(list(profiles), items, state or {"channels": {}, "auto": {}}, set(crawling))

    def test_counts_per_channel_and_flow_state(self):
        out = self.collect([
            _item("a", "p1"), _item("b", "p1", {"status": "done"}), _item("c", "p1", {"status": "error"}),
            _item("d", "p1", {"status": "running"}, added="2026-10-12T08:00:00"), _item("e", "p3"),
        ])
        s = out["p1"]
        self.assertEqual((s["in_library"], s["unprocessed"], s["errors"]), (4, 1, 1))
        self.assertEqual(s["last_added_at"], "2026-10-12T08:00:00")
        self.assertEqual(out["p3"]["in_library"], 1)
        self.assertEqual(out["p2"]["in_library"], 0)
        self.assertIsNone(out["p2"]["last_added_at"])

    def test_products_and_untagged_items_are_not_counted(self):
        out = self.collect([_item("a", "p1", product="Quy trình A"), _item("b", None), {"id": "c"}])
        self.assertEqual(out["p1"]["in_library"], 0)

    def test_crawl_progress_fields_come_from_the_profile(self):
        s = self.collect([])["p1"]
        self.assertEqual((s["crawled_to"], s["crawl_complete"], s["crawled_at"]), (30, False, 1700000000.0))
        self.assertEqual(self.collect([])["p3"]["crawled_to"], 0)

    def test_listable_follows_platform_support(self):
        out = self.collect([])
        self.assertTrue(out["p1"]["listable"])
        self.assertFalse(out["p2"]["listable"])            # Douyin chưa lấy được danh sách kênh
        self.assertFalse(out["p2"]["scheduled"])

    def test_schedule_flag_uses_channel_config_or_platform_default(self):
        default = self.collect([])
        self.assertFalse(default["p1"]["scheduled"])        # Bilibili mặc định tắt trong Lịch
        self.assertTrue(default["p3"]["scheduled"])         # TikTok mặc định bật
        on = self.collect([], state={"channels": {"p1": {"enabled": True, "limit": 5}, "p3": {"enabled": False}}, "auto": {}})
        self.assertTrue(on["p1"]["scheduled"])
        self.assertFalse(on["p3"]["scheduled"])

    def test_crawling_flag(self):
        out = self.collect([], crawling={"p3"})
        self.assertEqual((out["p1"]["crawling"], out["p3"]["crawling"]), (False, True))


if __name__ == "__main__":
    unittest.main()
