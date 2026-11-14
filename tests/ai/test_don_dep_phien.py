"""Kiểm tra việc dùng lại session chat cũ, mở session mới khi lỗi, và dọn dẹp session cũ (chừa lại 2 đoạn)."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import chat_web, gemini_web, meta_web, don_dep_phien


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
                raise chat_web.SessionUnusable("Hết hạn mức phiên.")
            return "kết quả mới", "https://chat.deepseek.com/a/chat/s/new"

        with mock.patch.object(chat_web, "_page", return_value=(FakeCdp(), "s1")), \
                mock.patch.object(chat_web, "_ask_one_try", side_effect=fake_ask_one):
            res = chat_web._ask_locked(prov, "hello", lambda x: True, 10)

        self.assertEqual(res, "kết quả mới")
        # Phải thử URL cũ trước, bị lỗi thì mở URL gốc để tạo phiên mới
        self.assertEqual(calls, ["https://chat.deepseek.com/a/chat/s/old", prov["url"]])
        self.assertEqual(chat_web.get_last_session_url(), "https://chat.deepseek.com/a/chat/s/new")

    def test_deepseek_keeps_session_on_errors_that_are_not_the_sessions_fault(self):
        """Timeout, sai định dạng, chưa đăng nhập hay trình duyệt hỏng không phải lỗi của session: giữ URL, không mở chat mới."""
        old = "https://chat.deepseek.com/a/chat/s/old"
        prov = chat_web.PROVIDERS["deepseek"]
        for err in (chat_web.WebChatError("không phản hồi sau 240 giây"),
                    chat_web.WebChatError("trả về kết quả sai định dạng"),
                    chat_web.WebChatError("Chưa đăng nhập DeepSeek"),
                    ConnectionError("DevTools đã đóng")):
            with self.subTest(err=str(err)):
                chat_web.set_last_session_url(old)
                calls = []

                def fake_ask_one(p, prompt, done, timeout, images, target_url, _err=err):
                    calls.append(target_url)
                    raise _err

                with mock.patch.object(chat_web, "_page", return_value=(FakeCdp(), "s1")), \
                        mock.patch.object(chat_web, "_ask_one_try", side_effect=fake_ask_one):
                    with self.assertRaises(type(err)):
                        chat_web._ask_locked(prov, "hello", lambda x: True, 10)

                self.assertEqual(calls, [old])                         # không thử lại bằng chat mới
                self.assertEqual(chat_web.get_last_session_url(), old)  # URL vẫn còn

    def _ask_one(self, target_url, states):
        """Chạy `_ask_one_try` với trạng thái trang giả; trả (danh sách mã gửi cho _state, lệnh CDP, số lần hỏi trạng thái trước khi gõ)."""
        prov = chat_web.PROVIDERS["deepseek"]
        cdp, nonces, calls_at_type = FakeCdp(eval_return=True), [], []

        def fake_state(_cdp, _sid, _prov, nonce=""):
            nonces.append(nonce)
            return states(len(nonces), bool(calls_at_type))        # (lần hỏi thứ k, tin đã được gõ chưa)

        real_call = cdp.call

        def call(method, params=None, session=None, timeout=30):
            if method == "Input.insertText":
                calls_at_type.append(len(nonces))
            return real_call(method, params, session, timeout)
        cdp.call = call
        with mock.patch.object(chat_web, "_page", return_value=(cdp, "s1")), mock.patch.object(chat_web, "_state", fake_state), \
                mock.patch.object(chat_web.time, "sleep", lambda s: None), mock.patch.object(chat_web, "SETTLE", 0), \
                mock.patch.object(chat_web, "HISTORY_SETTLE", 0.05):
            chat_web._ask_one_try(prov, "PROMPT", lambda x: True, 5, None, target_url)
        return nonces, cdp.calls, calls_at_type

    def test_reply_is_matched_to_this_request_by_a_marker_not_by_counting_blocks(self):
        """DeepSeek chỉ vẽ vài khối gần nhất của cuộc trò chuyện dài nên số khối không tăng; câu trả lời được nhận ra nhờ mã riêng."""
        def states(k, sent):
            return {"input": True, "path": "/", "n": 1 if sent else 0, "total": 2, "typed": 0, "text": "TRẢ LỜI"}
        nonces, calls, _ = self._ask_one(chat_web.PROVIDERS["deepseek"]["url"], states)
        marker = nonces[0]
        self.assertRegex(marker, r"^ref-[0-9a-f]{10}$")
        self.assertEqual(set(nonces), {marker})                               # mọi lần hỏi trạng thái dùng cùng một mã
        typed = [p["text"] for m, p in calls if m == "Input.insertText"]
        self.assertEqual(typed, [f"({marker})\nPROMPT"])

    def test_waits_for_old_conversation_history_before_typing(self):
        """Mở cuộc trò chuyện cũ: ô chat hiện trước khi lịch sử tải xong (số khối nhảy 2 → 1 → 2); gõ lúc đó thì chữ bị trang xoá."""
        totals = [2, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2]

        def states(k, sent):
            return {"input": True, "path": "/a/chat/s/x", "n": 1 if sent else 0, "total": totals[min(k - 1, len(totals) - 1)],
                    "typed": 0, "text": "TRẢ LỜI"}
        _, _, calls_at_type = self._ask_one("https://chat.deepseek.com/a/chat/s/x", states)
        self.assertGreaterEqual(calls_at_type[0], 3)                          # đã thấy số khối đổi rồi đứng yên mới gõ

    def test_non_deepseek_urls_are_never_saved_as_the_session(self):
        for bad in ("True", "", None, "about:blank", "https://evil.example/a/chat/s/1"):
            chat_web.set_last_session_url("https://chat.deepseek.com/a/chat/s/ok")
            chat_web.set_last_session_url(bad)
            self.assertEqual(chat_web.get_last_session_url(), "", bad)

    def test_deepseek_picks_most_recent_session_from_sidebar_when_none_saved(self):
        recent = "https://chat.deepseek.com/a/chat/s/recent"
        prov = chat_web.PROVIDERS["deepseek"]
        calls = []

        def fake_ask_one(p, prompt, done, timeout, images, target_url):
            calls.append(target_url)
            return "xong", target_url

        fake = FakeCdp(eval_return=lambda expr: recent)
        with mock.patch.object(chat_web, "_page", return_value=(fake, "s1")), \
                mock.patch.object(chat_web, "_ask_one_try", side_effect=fake_ask_one):
            chat_web._ask_locked(prov, "hello", lambda x: True, 10)

        self.assertEqual(calls, [recent])
        self.assertEqual(chat_web.get_last_session_url(), recent)


class CleanDeepseekTest(unittest.TestCase):
    """`chat_web.clean_old_sessions`: phần Python quanh script xoá (script JS đã kiểm riêng bằng Node với fetch giả)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p_cfg = mock.patch.object(chat_web, "CONFIG_FILE", Path(self.tmp.name) / "webchat.json")
        self.p_cfg.start()
        chat_web.set_last_session_url("https://chat.deepseek.com/a/chat/s/old")

    def tearDown(self):
        self.p_cfg.stop()
        self.tmp.cleanup()

    def _run(self, script_result: dict, **kw):
        def ev(expr):
            if "chat_session" in expr:
                return json.dumps(script_result)
            return "https://chat.deepseek.com/a/chat/s/newest"         # _FIRST_SESSION_SCRIPT
        with mock.patch.object(chat_web, "_page", return_value=(FakeCdp(eval_return=ev), "s1")), \
                mock.patch.object(chat_web, "_state", return_value={"input": True, "path": "/"}):
            return chat_web.clean_old_sessions(**kw)

    def test_success_reports_counts_and_points_to_newest_session(self):
        out = self._run({"ok": True, "deleted": 17, "would_delete": 0, "total": 19}, keep=2)
        self.assertEqual((out["deleted"], out["kept"], out["total"]), (17, 2, 19))
        self.assertEqual(chat_web.get_last_session_url(), "https://chat.deepseek.com/a/chat/s/newest")

    def test_dry_run_changes_nothing(self):
        out = self._run({"ok": True, "deleted": 0, "would_delete": 17, "total": 19}, keep=2, dry_run=True)
        self.assertEqual((out["dry_run"], out["would_delete"], out["deleted"]), (True, 17, 0))
        self.assertEqual(chat_web.get_last_session_url(), "https://chat.deepseek.com/a/chat/s/old")

    def test_failure_is_an_error_not_a_fake_success(self):
        with self.assertRaises(chat_web.WebChatError) as cm:
            self._run({"ok": False, "deleted": 0, "error": "Xoá session lỗi (HTTP 403)."}, keep=2)
        self.assertIn("HTTP 403", str(cm.exception))
        self.assertEqual(chat_web.get_last_session_url(), "https://chat.deepseek.com/a/chat/s/old")

    def test_signed_out_is_an_error(self):
        with mock.patch.object(chat_web, "_page", return_value=(FakeCdp(), "s1")), \
                mock.patch.object(chat_web, "_state", return_value={"input": False, "path": "/sign_in"}):
            with self.assertRaises(chat_web.WebChatError):
                chat_web.clean_old_sessions()


class CleanDomSessionsTest(unittest.TestCase):
    """Gemini và Meta xoá bằng cách bấm giao diện: không xoá được đoạn nào thì phải báo lỗi, không giả vờ "dọn xong"
    (trước đây luôn trả ok với deleted = 0, 26/10/2026 Gemini có 28 đoạn mà xoá 0)."""

    CASES = (
        (gemini_web, gemini_web.GeminiWebError, "_open_chat"),
        (meta_web, meta_web.MetaWebError, "_open_chat"),
    )

    def _run(self, mod, script_result: dict):
        def ev(expr):
            return json.dumps(script_result) if "keep" in expr else ""
        with mock.patch.object(mod, "_page", return_value=(FakeCdp(eval_return=ev), "s1")), \
                mock.patch.object(mod, "_open_chat"), \
                mock.patch.object(mod, "set_last_session_url"), \
                mock.patch.object(mod.chat_web, "_eval", return_value=""), \
                mock.patch.object(mod.time, "sleep"):
            return mod.clean_old_sessions(keep=2)

    def test_nothing_deleted_is_an_error(self):
        for mod, err, _ in self.CASES:
            with self.subTest(mod=mod.__name__):
                with self.assertRaises(err) as cm:
                    self._run(mod, {"ok": False, "error": "menu của đoạn chat không có mục Xoá", "deleted": 0, "total": 28, "kept": 2})
                self.assertIn("không có mục Xoá", str(cm.exception))

    def test_no_sessions_found_is_an_error(self):
        for mod, err, _ in self.CASES:
            with self.subTest(mod=mod.__name__):
                with self.assertRaises(err):
                    self._run(mod, {"ok": True, "deleted": 0, "total": 0, "kept": 0})

    def test_meta_signed_out_is_reported_as_not_logged_in(self):
        with self.assertRaises(meta_web.MetaWebError) as cm:
            self._run(meta_web, {"ok": True, "deleted": 0, "total": 0, "kept": 0, "signed_out": True, "shapes": ["/"]})
        self.assertIn("Chưa đăng nhập", str(cm.exception))

    def test_partial_progress_is_reported_with_a_note(self):
        for mod, _, _ in self.CASES:
            with self.subTest(mod=mod.__name__):
                out = self._run(mod, {"ok": False, "error": "không thấy nút xác nhận xoá", "deleted": 5, "total": 28, "kept": 2})
                self.assertEqual((out["ok"], out["deleted"], out["total"]), (True, 5, 28))
                self.assertIn("xác nhận", out["note"])

    def test_success(self):
        for mod, _, _ in self.CASES:
            with self.subTest(mod=mod.__name__):
                out = self._run(mod, {"ok": True, "error": "", "deleted": 26, "total": 28, "kept": 2})
                self.assertEqual((out["deleted"], out["note"]), (26, ""))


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

        # Máy thật đã đăng nhập ChatGPT / Grok: 'all' sẽ mở trình duyệt thật và XOÁ chat thật nếu không cô lập hai nơi này.
        with mock.patch.object(chat_web, "clean_old_sessions", return_value=ret_ds) as m_ds, \
                mock.patch.object(gemini_web, "clean_old_sessions", return_value=ret_gm) as m_gm, \
                mock.patch.object(meta_web, "clean_old_sessions", return_value=ret_mt) as m_mt, \
                mock.patch.object(don_dep_phien.chatgpt_web, "da_dang_nhap", return_value=False), \
                mock.patch.object(don_dep_phien.grok_web, "da_dang_nhap", return_value=False):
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
