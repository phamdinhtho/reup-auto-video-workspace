"""Đường dự phòng bằng trình duyệt thật cho Bilibili: các kiểm tra không cần mở trình duyệt."""

import unittest
from unittest import mock

from backend.services import bilibili_browser, discover


class BrowserHelpersTest(unittest.TestCase):
    def test_page_is_a_light_static_file(self):
        self.assertEqual(bilibili_browser.page_for("https://api.bilibili.com/x/series/recArchivesByKeywords?mid=1"),
                         "https://www.bilibili.com/robots.txt")

    def test_only_api_host_is_accepted(self):
        with mock.patch.object(bilibili_browser.subprocess, "Popen") as popen:
            with self.assertRaises(RuntimeError):
                bilibili_browser.fetch_json("https://evil.example/x")
            with self.assertRaises(RuntimeError):
                bilibili_browser.fetch_json("https://api.bilibili.com.evil.example/x")
        popen.assert_not_called()

    def test_disabled_by_env(self):
        with mock.patch.object(bilibili_browser, "BROWSER_ENABLED", False):
            self.assertFalse(bilibili_browser.available())
            with self.assertRaises(RuntimeError):
                bilibili_browser.fetch_json("https://api.bilibili.com/x")


class ViaBrowserTest(unittest.TestCase):
    def setUp(self):
        discover._bili_state.update({"browser_at": 0.0})

    def tearDown(self):
        discover._bili_state.update({"browser_at": 0.0})

    def test_returns_data_on_success_and_respects_cooldown(self):
        ok = {"code": 0, "data": {"archives": [1, 2]}}
        with mock.patch.object(bilibili_browser, "available", return_value=True), \
                mock.patch.object(bilibili_browser, "fetch_json", return_value=ok) as fetch:
            self.assertEqual(discover._bilibili_via_browser("https://api.bilibili.com/a"), {"archives": [1, 2]})
            self.assertIsNone(discover._bilibili_via_browser("https://api.bilibili.com/a"))   # đang nghỉ giữa hai lần thử
            self.assertEqual(fetch.call_count, 1)

    def test_failure_or_nonzero_code_is_none(self):
        with mock.patch.object(bilibili_browser, "available", return_value=True), \
                mock.patch.object(bilibili_browser, "fetch_json", side_effect=RuntimeError("hỏng")):
            self.assertIsNone(discover._bilibili_via_browser("https://api.bilibili.com/a"))
        discover._bili_state["browser_at"] = 0.0
        with mock.patch.object(bilibili_browser, "available", return_value=True), \
                mock.patch.object(bilibili_browser, "fetch_json", return_value={"code": -412}):
            self.assertIsNone(discover._bilibili_via_browser("https://api.bilibili.com/a"))

    def test_none_when_no_browser(self):
        with mock.patch.object(bilibili_browser, "available", return_value=False), \
                mock.patch.object(bilibili_browser, "fetch_json") as fetch:
            self.assertIsNone(discover._bilibili_via_browser("https://api.bilibili.com/a"))
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
