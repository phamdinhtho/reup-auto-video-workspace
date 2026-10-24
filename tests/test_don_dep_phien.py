"""Kiểm tra việc dùng lại session chat cũ, mở session mới khi lỗi, và dọn dẹp session cũ (chừa lại 2 đoạn)."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.services.ai import chat_web, gemini_web, meta_web, don_dep_phien


class FakeCdp:
    def __init__(self, eval_return=None):
        self.calls = []
        self.eval_return = eval_return

    def close(self):
        pass

    def call(self, method, params=None, session=None, timeout=30):
        self.calls.append((method, params))
        if method == "Target.createTarget":
            return {"targetId": "t1"}
        if method == "Target.attachToTarget":
            return {"sessionId": "s1"}
        if method == "Runtime.evaluate":
            if callable(self.eval_return):
                val = self.eval_return(params.get("expression", ""))
            else:
                val = self.eval_return
            return {"result": {"value": val}}
        return {}


class SessionReuseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p_chat = mock.patch.object(chat_web, "CONFIG_FILE", Path(self.tmp.name) / "webchat.json")
        self.p_gemini = mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json")
        self.p_meta = mock.patch.object(meta_web, "CONFIG_FILE", Path(self.tmp.name) / "metaweb.json")
        self.p_chat.start()
        self.p_gemini.start()
        self.p_meta.start()

    def tearDown(self):
        self.p_chat.stop()
        self.p_gemini.stop()
        self.p_meta.stop()
        self.tmp.cleanup()

    def test_session_helpers_read_and_clear(self):
        # DeepSeek
        self.assertEqual(chat_web.get_last_session_url(), "")
        chat_web.set_last_session_url("https://chat.deepseek.com/a/chat/s/123")
        self.assertEqual(chat_web.get_last_session_url(), "https://chat.deepseek.com/a/chat/s/123")
        self.assertEqual(chat_web.status()["last_session_url"], "https://chat.deepseek.com/a/chat/s/123")
        chat_web.clear_last_session_url()
        self.assertEqual(chat_web.get_last_session_url(), "")

        # Gemini
        self.assertEqual(gemini_web.get_last_session_url(), "")
        gemini_web.set_last_session_url("https://gemini.google.com/app/abcxyz")
        self.assertEqual(gemini_web.get_last_session_url(), "https://gemini.google.com/app/abcxyz")
        gemini_web.clear_last_session_url()
        self.assertEqual(gemini_web.get_last_session_url(), "")

        # Meta AI
        self.assertEqual(meta_web.get_last_session_url(), "")
        meta_web.set_last_session_url("https://www.meta.ai/c/999")
        self.assertEqual(meta_web.get_last_session_url(), "https://www.meta.ai/c/999")
        meta_web.clear_last_session_url()
        self.assertEqual(meta_web.get_last_session_url(), "")

    def test_deepseek_uses_last_session_and_fallbacks_on_error(self):
        chat_web.set_last_session_url("https://chat.deepseek.com/a/chat/s/old")
        prov = chat_web.PROVIDERS["deepseek"]

        calls = []

        def fake_ask_one(p, prompt, done, timeout, images, target_url):
            calls.append(target_url)
            if "old" in target_url:
                raise chat_web.WebChatError("Hết hạn mức phiên.")
            return "kết quả mới", "https://chat.deepseek.com/a/chat/s/new"

        with mock.patch.object(chat_web, "_page", return_value=(FakeCdp(), "s1")), \
                mock.patch.object(chat_web, "_ask_one_try", side_effect=fake_ask_one):
            res = chat_web._ask_locked(prov, "hello", lambda x: True, 10)

        self.assertEqual(res, "kết quả mới")
        # Phải thử URL cũ trước, bị lỗi thì mở URL gốc để tạo phiên mới
        self.assertEqual(calls, ["https://chat.deepseek.com/a/chat/s/old", prov["url"]])
        self.assertEqual(chat_web.get_last_session_url(), "https://chat.deepseek.com/a/chat/s/new")


class CleanOldSessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p_clean = mock.patch.object(don_dep_phien, "CLEANUP_FILE", Path(self.tmp.name) / "ai_cleanup.json")
        self.p_clean.start()

    def tearDown(self):
        self.p_clean.stop()
        self.tmp.cleanup()

    def test_next_8am_calculation(self):
        # Lúc 07:00 ngày 24/10 -> mốc tiếp theo là 08:00 cùng ngày
        t_7am = time.mktime(time.strptime("2026-10-24 07:00:00", "%Y-%m-%d %H:%M:%S"))
        next_run = don_dep_phien._calc_next_8am(t_7am)
        self.assertEqual(time.strftime("%H:%M:%S", time.localtime(next_run)), "08:00:00")
        self.assertEqual(time.strftime("%Y-%m-%d", time.localtime(next_run)), "2026-10-24")

        # Lúc 09:00 ngày 24/10 -> mốc tiếp theo là 08:00 ngày 25/10
        t_9am = time.mktime(time.strptime("2026-10-24 09:00:00", "%Y-%m-%d %H:%M:%S"))
        next_run = don_dep_phien._calc_next_8am(t_9am)
        self.assertEqual(time.strftime("%H:%M:%S", time.localtime(next_run)), "08:00:00")
        self.assertEqual(time.strftime("%Y-%m-%d", time.localtime(next_run)), "2026-10-25")

    def test_clean_ai_sessions_calls_providers_and_records_status(self):
        ret_ds = {"ok": True, "deleted": 4, "kept": 2, "provider": "deepseek"}
        ret_gm = {"ok": True, "deleted": 3, "kept": 2, "provider": "gemini"}
        ret_mt = {"ok": True, "deleted": 1, "kept": 2, "provider": "meta"}

        with mock.patch.object(chat_web, "clean_old_sessions", return_value=ret_ds) as m_ds, \
                mock.patch.object(gemini_web, "clean_old_sessions", return_value=ret_gm) as m_gm, \
                mock.patch.object(meta_web, "clean_old_sessions", return_value=ret_mt) as m_mt:
            out = don_dep_phien.clean_ai_sessions("all", keep=2)

        self.assertTrue(out["ok"])
        m_ds.assert_called_once_with(keep=2)
        m_gm.assert_called_once_with(keep=2)
        m_mt.assert_called_once_with(keep=2)

        st = don_dep_phien.get_cleanup_status()
        self.assertIsNotNone(st["last_run"])
        self.assertEqual(st["results"]["deepseek"]["deleted"], 4)
        self.assertEqual(st["results"]["gemini"]["deleted"], 3)
        self.assertEqual(st["results"]["meta"]["deleted"], 1)
