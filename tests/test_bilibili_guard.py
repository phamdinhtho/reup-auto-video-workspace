"""Lớp bảo vệ gọi Bilibili: nhớ kết quả, dùng lại mã thiết bị, nghỉ lâu dần sau 412, dùng bản cũ khi bị chặn,
nhớ qua lần khởi động lại, trình duyệt thật làm đường dẫn dự phòng (services/discover.py)."""

import json
from pathlib import Path
import tempfile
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


def _reset():
    discover._bili_state.update({"buvid": "", "buvid_at": 0.0, "blocked_until": 0.0, "block_count": 0,
                                 "browser_at": 0.0, "last_call": 0.0})
    discover._bili_cache.clear()


class BilibiliGuardTest(unittest.TestCase):
    def setUp(self):
        _reset()
        self._patches = [
            mock.patch.object(discover, "BILIBILI_PERSIST", False),
            mock.patch.object(discover, "_bili_loaded", True),
            mock.patch.object(discover, "BILIBILI_MIN_GAP", 0),
            mock.patch.object(discover, "_bilibili_via_browser", return_value=None),   # không mở trình duyệt thật
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        _reset()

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

    def test_pause_grows_when_blocked_repeatedly_and_resets_on_success(self):
        base = discover.BILIBILI_BLOCK_PAUSE
        ydl = FakeYdl([Exception("HTTP Error 412"), Exception("HTTP Error 412"), {"code": 0, "data": {}}])
        now = 5000.0
        with mock.patch.object(discover.time, "time", return_value=now):
            with self.assertRaises(RuntimeError):
                discover._bilibili_json(ydl, "https://api.bilibili.com/a")
            self.assertEqual(discover._bili_state["blocked_until"], now + base)
        now += base + 1                                      # hết nghỉ, bị chặn lần nữa: nghỉ gấp đôi
        with mock.patch.object(discover.time, "time", return_value=now):
            with self.assertRaises(RuntimeError):
                discover._bilibili_json(ydl, "https://api.bilibili.com/a")
            self.assertEqual(discover._bili_state["blocked_until"], now + 2 * base)
            self.assertEqual(discover._bili_state["block_count"], 2)
        now += 2 * base + 1                                  # gọi được: đếm lại từ đầu
        with mock.patch.object(discover.time, "time", return_value=now):
            discover._bilibili_json(ydl, "https://api.bilibili.com/a")
        self.assertEqual(discover._bili_state["block_count"], 0)

    def test_pause_is_capped(self):
        discover._bili_state["block_count"] = 20
        with mock.patch.object(discover.time, "time", return_value=0.0):
            discover._bilibili_block()
        self.assertEqual(discover._bili_state["blocked_until"], discover.BILIBILI_BLOCK_MAX)

    def test_other_errors_do_not_pause(self):
        ydl = FakeYdl([{"code": -400, "message": "lỗi khác"}])
        with self.assertRaises(RuntimeError):
            discover._bilibili_json(ydl, "https://api.bilibili.com/a")
        self.assertEqual(discover._bili_state["blocked_until"], 0.0)

    def test_browser_fallback_rescues_a_412(self):
        ydl = FakeYdl([Exception("HTTP Error 412: Precondition Failed")])
        with mock.patch.object(discover, "_bilibili_via_browser", return_value={"archives": [1]}):
            self.assertEqual(discover._bilibili_json(ydl, "https://api.bilibili.com/a"), {"archives": [1]})
        self.assertEqual(discover._bili_state["blocked_until"], 0.0)   # qua được thì không nghỉ

    def test_buvid_is_reused(self):
        ydl = FakeYdl([{"code": 0, "data": {"b_3": "AAA", "b_4": "BBB"}}])
        self.assertEqual(discover.bilibili_cookie(ydl, {}), "buvid3=AAA; buvid4=BBB")
        self.assertEqual(discover.bilibili_cookie(ydl, {}), "buvid3=AAA; buvid4=BBB")
        self.assertEqual(len(ydl.calls), 1)

    def test_login_cookie_skips_buvid(self):
        ydl = FakeYdl([])
        self.assertEqual(discover.bilibili_cookie(ydl, {"cookiefile": "x"}), "")
        self.assertEqual(ydl.calls, [])

    def test_calls_are_spaced_out(self):
        slept = []
        discover._bili_state["last_call"] = 100.0
        with mock.patch.object(discover, "BILIBILI_MIN_GAP", 1.5), \
                mock.patch.object(discover.time, "time", return_value=100.5), \
                mock.patch.object(discover.time, "sleep", side_effect=slept.append):
            discover._bili_space_out()
        self.assertEqual(slept, [1.0])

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

    def test_custom_ttl_keeps_entry_longer(self):
        with mock.patch.object(discover.time, "time", return_value=100.0):
            discover.bilibili_cached("k", lambda: 1, ttl=1800)
        with mock.patch.object(discover.time, "time", return_value=100.0 + 1000):
            self.assertEqual(discover.bilibili_cached("k", lambda: 2, ttl=1800), 1)

    def test_stale_copy_is_served_while_blocked(self):
        with mock.patch.object(discover.time, "time", return_value=100.0):
            discover.bilibili_cached("k", lambda: {"v": 1}, ttl=60)

        def blocked():
            raise discover.BilibiliBlocked("412")

        with mock.patch.object(discover.time, "time", return_value=100.0 + 3600):
            self.assertEqual(discover.bilibili_cached("k", blocked, ttl=60), {"v": 1})
            self.assertEqual(discover.bilibili_take_stale(), 100.0)
            self.assertIsNone(discover.bilibili_take_stale())          # lấy xong thì xoá
        with self.assertRaises(discover.BilibiliBlocked):               # chưa từng có bản nhớ: vẫn báo lỗi
            discover.bilibili_cached("khac", blocked)

    def test_too_old_copy_is_not_served(self):
        with mock.patch.object(discover.time, "time", return_value=100.0):
            discover.bilibili_cached("k", lambda: 1, ttl=60)

        def blocked():
            raise discover.BilibiliBlocked("412")

        with mock.patch.object(discover.time, "time", return_value=100.0 + discover.BILIBILI_STALE_MAX + 1):
            with self.assertRaises(discover.BilibiliBlocked):
                discover.bilibili_cached("k", blocked, ttl=60)

    def test_cache_is_bounded(self):
        for i in range(discover.BILIBILI_CACHE_MAX + 10):
            discover.bilibili_cached(i, lambda: i)
        self.assertLessEqual(len(discover._bili_cache), discover.BILIBILI_CACHE_MAX)


class BilibiliPersistTest(unittest.TestCase):
    """Trạng thái (mã thiết bị, thời hạn chặn, bộ nhớ) sống sót qua lần khởi động lại."""

    def setUp(self):
        _reset()
        self._tmp = tempfile.TemporaryDirectory()
        self.file = Path(self._tmp.name) / "bilibili.json"
        self._patches = [mock.patch.object(discover, "BILIBILI_STATE_FILE", self.file),
                         mock.patch.object(discover, "BILIBILI_PERSIST", True),
                         mock.patch.object(discover, "_bili_loaded", True),
                         mock.patch.object(discover, "BILIBILI_MIN_GAP", 0)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()
        _reset()

    def test_state_round_trip(self):
        discover.bilibili_cached(("archives", "31220044"), lambda: {"archives": [{"bvid": "BV1"}]}, ttl=1800)
        discover._bili_state.update(buvid="buvid3=A; buvid4=B", buvid_at=123.0, blocked_until=999.0, block_count=2)
        discover._bili_save()
        saved = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(saved["blocked_until"], 999.0)

        _reset()                                              # như vừa khởi động lại
        discover._bili_loaded = False
        discover._bili_ensure_loaded()
        self.assertEqual(discover._bili_state["buvid"], "buvid3=A; buvid4=B")
        self.assertEqual(discover._bili_state["block_count"], 2)
        key = ("archives", "31220044")
        self.assertIn(key, discover._bili_cache)
        self.assertEqual(discover._bili_cache[key][1], {"archives": [{"bvid": "BV1"}]})

    def test_corrupt_file_is_ignored(self):
        self.file.write_text("không phải json", encoding="utf-8")
        discover._bili_loaded = False
        discover._bili_ensure_loaded()
        self.assertEqual(discover._bili_state["blocked_until"], 0.0)


if __name__ == "__main__":
    unittest.main()
