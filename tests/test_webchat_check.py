"""Kiểm tra kết nối nhanh của DeepSeek web chat: không treo khi cửa sổ bận, và biết phiên DevTools đã đứt."""
import time
import unittest
from unittest import mock

from backend.services import webchat


class CheckTest(unittest.TestCase):
    def test_busy_window_fails_fast_instead_of_waiting_for_the_queue(self):
        with mock.patch.object(webchat, "CHECK_QUEUE_TIMEOUT", 0.2), mock.patch.object(webchat, "_login", {"state": "idle", "message": "", "started_at": 0.0}):
            webchat._browser_lock.acquire()          # một lượt dịch khác (hoặc lượt treo) đang giữ cửa sổ
            try:
                t0 = time.time()
                with self.assertRaises(webchat.WebChatError) as cm:
                    webchat.check()
                self.assertLess(time.time() - t0, 3)
                self.assertIn("đang bận", str(cm.exception))
            finally:
                webchat._browser_lock.release()

    def test_waiting_login_window_is_reported(self):
        with mock.patch.object(webchat, "_login", {"state": "waiting", "message": "", "started_at": 0.0}):
            with self.assertRaises(webchat.WebChatError):
                webchat.check()

    def test_alive_probe(self):
        good = mock.Mock()
        self.assertTrue(webchat._alive({"cdp": good, "sid": "s"}))
        good.call.assert_called_once()
        bad = mock.Mock()
        bad.call.side_effect = TimeoutError("websocket đã đứt")
        self.assertFalse(webchat._alive({"cdp": bad, "sid": "s"}))     # websocket đứt: phải mở lại cửa sổ


if __name__ == "__main__":
    unittest.main()
