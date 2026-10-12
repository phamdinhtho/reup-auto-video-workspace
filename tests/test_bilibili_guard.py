"""Lớp bảo vệ gọi Bilibili: nhớ kết quả, dùng lại mã thiết bị, nghỉ sau 412 (services/discover.py)."""

import json
import unittest
from unittest import mock

from backend.services import discover


class FakeResp:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode()

    def read(self):
        return self._raw


class FakeYdl:
    """Giả `YoutubeDL`: `urlopen` trả lần lượt các phần tử của `script` (ngoại lệ thì ném)."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def urlopen(self, request):
        self.calls.append(request.url)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeResp(item)


class BilibiliGuardTest(unittest.TestCase):
    def setUp(self):
        discover._bili_state.update({"buvid": "", "buvid_at": 0.0, "blocked_until": 0.0})
        discover._bili_cache.clear()

    def test_412_pauses_further_calls(self):
        ydl = FakeYdl([Exception("HTTP Error 412: Precondition Failed")])
        with self.assertRaises(RuntimeError) as first:
            discover._bilibili_json(ydl, "https://api.bilibili.com/a")
        self.assertIn("412", str(first.exception))
        # đang nghỉ: không gọi Bilibili lần nữa (script đã hết, gọi sẽ lỗi IndexError)
        with self.assertRaises(RuntimeError) as second:
            discover._bilibili_json(ydl, "https://api.bilibili.com/b")
        self.assertIn("412", str(second.exception))
        self.assertEqual(len(ydl.calls), 1)

    def test_412_in_body_pauses_too(self):
        ydl = FakeYdl([{"code": -412, "message": "请求被拦截"}])
        with self.assertRaises(RuntimeError):
            discover._bilibili_json(ydl, "https://api.bilibili.com/a")
        self.assertGreater(discover._bili_state["blocked_until"], 0)

    def test_pause_expires(self):
        discover._bili_state["blocked_until"] = 1000.0
        ydl = FakeYdl([{"code": 0, "data": {"ok": 1}}])
        with mock.patch.object(discover.time, "time", return_value=1000.5):
            self.assertEqual(discover._bilibili_json(ydl, "https://api.bilibili.com/a"), {"ok": 1})

    def test_other_errors_do_not_pause(self):
        ydl = FakeYdl([{"code": -400, "message": "lỗi khác"}])
        with self.assertRaises(RuntimeError):
            discover._bilibili_json(ydl, "https://api.bilibili.com/a")
        self.assertEqual(discover._bili_state["blocked_until"], 0.0)

    def test_buvid_is_reused(self):
        ydl = FakeYdl([{"code": 0, "data": {"b_3": "AAA", "b_4": "BBB"}}])
        self.assertEqual(discover.bilibili_cookie(ydl, {}), "buvid3=AAA; buvid4=BBB")
        self.assertEqual(discover.bilibili_cookie(ydl, {}), "buvid3=AAA; buvid4=BBB")
        self.assertEqual(len(ydl.calls), 1)

    def test_login_cookie_skips_buvid(self):
        ydl = FakeYdl([])
        self.assertEqual(discover.bilibili_cookie(ydl, {"cookiefile": "x"}), "")
        self.assertEqual(ydl.calls, [])

    def test_cache_hits_and_errors_are_not_cached(self):
        calls = []

        def ok():
            calls.append(1)
            return {"v": len(calls)}

        self.assertEqual(discover.bilibili_cached("k", ok), {"v": 1})
        self.assertEqual(discover.bilibili_cached("k", ok), {"v": 1})
        self.assertEqual(len(calls), 1)

        def boom():
            raise RuntimeError("hỏng")

        with self.assertRaises(RuntimeError):
            discover.bilibili_cached("e", boom)
        self.assertNotIn("e", discover._bili_cache)

    def test_cache_expires(self):
        with mock.patch.object(discover.time, "time", return_value=100.0):
            discover.bilibili_cached("k", lambda: 1)
        later = 100.0 + discover.BILIBILI_CACHE_TTL + 1
        with mock.patch.object(discover.time, "time", return_value=later):
            self.assertEqual(discover.bilibili_cached("k", lambda: 2), 2)

    def test_cache_is_bounded(self):
        for i in range(discover.BILIBILI_CACHE_MAX + 10):
            discover.bilibili_cached(i, lambda: i)
        self.assertLessEqual(len(discover._bili_cache), discover.BILIBILI_CACHE_MAX)


if __name__ == "__main__":
    unittest.main()
