"""Dịch bằng trang web chat (services/ai/chat_web.py + nhánh webchat của services/ai/dich.py).

Không mở trình duyệt thật: kết nối DevTools và trạng thái trang được giả lập."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.services.ai import dich as tr
from backend.services.ai import chat_web


class ExtractJsonArrayTest(unittest.TestCase):
    def test_plain_array(self):
        self.assertEqual(chat_web.extract_json_array('[{"text": "a"}]'), [{"text": "a"}])

    def test_ignores_ui_chrome_around_code_block(self):
        raw = 'json\nCopy\n[\n  {"text": "Xin chào", "src": "en"}\n]\n'
        self.assertEqual(chat_web.extract_json_array(raw), [{"text": "Xin chào", "src": "en"}])

    def test_non_breaking_spaces_are_tolerated(self):
        raw = '[\xa0{"text":\xa0"a",\xa0"src":\xa0"vi"}\xa0]'
        self.assertEqual(chat_web.extract_json_array(raw), [{"text": "a", "src": "vi"}])

    def test_incomplete_answer_is_none(self):
        self.assertIsNone(chat_web.extract_json_array('[{"text": "a", "src": "vi"}, {"text": "b'))
        self.assertIsNone(chat_web.extract_json_array(""))
        self.assertIsNone(chat_web.extract_json_array("The server is busy. Please try again later."))

    def test_brackets_inside_titles_and_in_preamble(self):
        raw = 'Kết quả [mới]:\n[{"text": "[Review] Phim hay", "src": "zh"}]'
        self.assertEqual(chat_web.extract_json_array(raw), [{"text": "[Review] Phim hay", "src": "zh"}])


class FakeCdp:
    def __init__(self):
        self.calls = []

    def close(self):
        pass

    def call(self, method, params=None, session=None, timeout=30):
        self.calls.append((method, params))
        return {}


def run_ask(states, done, *, timeout=5, focus=True, patch_state_values=None):
    """Chạy webchat._ask_locked với trạng thái trang được kịch bản hoá; trả (kết quả hoặc lỗi, danh sách lệnh CDP)."""
    cdp = FakeCdp()
    seq = iter(states)

    def fake_state(_cdp, _sid, _prov, _nonce=""):
        try:
            return next(seq)
        except StopIteration:
            return states[-1]

    tmp = tempfile.TemporaryDirectory()                 # không đụng data/webchat.json thật (last_session_url của người dùng)
    with tmp, mock.patch.object(chat_web, "CONFIG_FILE", Path(tmp.name) / "webchat.json"), \
            mock.patch.object(chat_web, "_page", return_value=(cdp, "s1")), \
            mock.patch.object(chat_web, "_state", fake_state), \
            mock.patch.object(chat_web, "_eval", return_value=focus), \
            mock.patch.object(chat_web.time, "sleep", lambda s: None), \
            mock.patch.object(chat_web, "SETTLE", 0), mock.patch.object(chat_web, "RESEND_AFTER", 0), \
            mock.patch.object(chat_web, "READY_TIMEOUT", 0.2):
        prov = chat_web.PROVIDERS["deepseek"]
        chat_web.set_last_session_url(prov["url"])          # bắt đầu từ trang gốc: không quét thanh bên, không đợi lịch sử tải
        try:
            return chat_web._ask_locked(prov, "PROMPT", done, timeout), cdp.calls
        except chat_web.WebChatError as e:
            return e, cdp.calls


def keys(calls, method):
    return [p for m, p in calls if m == method]


class AskLoopTest(unittest.TestCase):
    ANSWER = '```json\n[{"text": "Xin chào", "src": "en"}]\n```'

    def done(self, text):
        return chat_web.extract_json_array(text) is not None

    def test_types_prompt_presses_enter_and_waits_for_stable_answer(self):
        ready = {"input": True, "n": 0, "typed": 0}
        states = [ready, {"input": True, "n": 1, "text": "[{"}, {"input": True, "n": 1, "text": self.ANSWER},
                  {"input": True, "n": 1, "text": self.ANSWER}]
        out, calls = run_ask(states, self.done)
        self.assertEqual(out, self.ANSWER)
        typed = [p["text"] for p in keys(calls, "Input.insertText")]
        self.assertEqual(len(typed), 1)
        self.assertRegex(typed[0], r"^\(ref-[0-9a-f]{10}\)\nPROMPT$")      # mã riêng của lượt để nhận ra câu trả lời nằm sau tin này
        downs = [p for p in keys(calls, "Input.dispatchKeyEvent") if p["type"] == "keyDown"]
        self.assertEqual(len(downs), 1)
        self.assertEqual(downs[0]["key"], "Enter")

    def test_presses_enter_again_when_text_stays_in_the_box(self):
        states = [{"input": True, "n": 0, "typed": 0}, {"input": True, "n": 0, "typed": 12},
                  {"input": True, "n": 1, "text": self.ANSWER}, {"input": True, "n": 1, "text": self.ANSWER}]
        out, calls = run_ask(states, self.done)
        self.assertEqual(out, self.ANSWER)
        downs = [p for p in keys(calls, "Input.dispatchKeyEvent") if p["type"] == "keyDown"]
        self.assertEqual(len(downs), 2)

    def test_no_input_box_reports_login_problem(self):
        out, calls = run_ask([{"input": False, "n": 0, "path": "/sign_in"}], self.done)
        self.assertIsInstance(out, chat_web.WebChatError)
        self.assertIn("đăng nhập", str(out))
        self.assertEqual(keys(calls, "Input.insertText"), [])

    def test_waits_for_a_new_answer_block_not_the_old_one(self):
        # đã có một khối trả lời sẵn (n=1) trước khi gửi: chỉ khối mới (n=2) mới được nhận
        states = [{"input": True, "n": 1, "text": "cũ", "typed": 0}, {"input": True, "n": 1, "text": "cũ"},
                  {"input": True, "n": 2, "text": self.ANSWER}, {"input": True, "n": 2, "text": self.ANSWER}]
        out, _ = run_ask(states, self.done)
        self.assertEqual(out, self.ANSWER)

    def test_times_out_without_answer(self):
        out, _ = run_ask([{"input": True, "n": 0, "typed": 0}], self.done, timeout=0.05)
        self.assertIsInstance(out, chat_web.WebChatError)
        self.assertIn("không phản hồi", str(out))

    def test_cannot_focus_input(self):
        out, calls = run_ask([{"input": True, "n": 0}], self.done, focus=False)
        self.assertIsInstance(out, chat_web.WebChatError)
        self.assertEqual(keys(calls, "Input.insertText"), [])


class FakeProc:
    def __init__(self):
        self.code = None

    def poll(self):
        return self.code

    def wait(self, timeout=None):
        return 0

    def terminate(self):
        self.code = -15

    def kill(self):
        self.code = -9


class SessionReuseTest(unittest.TestCase):
    def setUp(self):
        self.procs = []
        self.started = mock.patch.object(chat_web, "_reaper_started", True)   # không bật luồng dọn nền / atexit
        self.started.start()

        def launch(*a, **k):
            p = FakeProc()
            self.procs.append(p)
            return p, FakeCdpWithClose()

        self.launch = mock.patch.object(chat_web, "_launch", side_effect=launch)
        self.launch_mock = self.launch.start()

    def tearDown(self):
        chat_web._session = None
        self.launch.stop()
        self.started.stop()

    def test_window_is_reused_between_calls(self):
        a = chat_web._page()
        b = chat_web._page()
        self.assertIs(a[0], b[0])
        self.assertEqual(self.launch_mock.call_count, 1)

    def test_window_closed_by_user_is_reopened(self):
        first = chat_web._page()
        self.procs[0].code = 0   # người dùng đóng cửa sổ
        second = chat_web._page()
        self.assertIsNot(first[0], second[0])
        self.assertEqual(self.launch_mock.call_count, 2)

    def test_unexpected_error_closes_window_and_is_reported_in_vietnamese(self):
        chat_web._page()
        with mock.patch.object(chat_web, "_ask_locked", side_effect=KeyError("x")):
            with self.assertRaises(chat_web.WebChatError) as cm:
                chat_web.ask("p", lambda t: True)
        self.assertIsNone(chat_web._session)
        self.assertIn("trình duyệt", str(cm.exception))


class LaunchPlainTest(unittest.TestCase):
    def test_login_window_is_forced_on_screen_and_has_no_debug_port(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(chat_web, "PROFILE_ROOT", Path(tmp)), \
                mock.patch.object(chat_web.trinh_duyet_bilibili, "tim_trinh_duyet", return_value="msedge.exe"), \
                mock.patch.object(chat_web.subprocess, "Popen") as popen:
            chat_web._launch_plain("https://chat.deepseek.com/")
        argv = popen.call_args.args[0]
        pos = [a for a in argv if a.startswith("--window-position=")]
        self.assertEqual(len(pos), 1)
        x, y = (int(v) for v in pos[0].split("=")[1].split(","))
        self.assertTrue(0 <= x < 500 and 0 <= y < 300, "vị trí phải nằm trong màn hình, không dùng vị trí âm đã lưu của cửa sổ dịch")
        self.assertFalse([a for a in argv if "remote-debugging" in a])
        self.assertFalse([a for a in argv if "headless" in a])

    def test_translation_window_is_the_only_one_parked_off_screen(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(chat_web, "PROFILE_ROOT", Path(tmp)), \
                mock.patch.object(chat_web.trinh_duyet_bilibili, "tim_trinh_duyet", return_value="msedge.exe"), \
                mock.patch.object(chat_web.trinh_duyet_bilibili, "_doc_cong_dieu_khien", return_value=(1, "/x")), \
                mock.patch.object(chat_web.trinh_duyet_bilibili, "_KhachDevTools"), \
                mock.patch.object(chat_web, "SHOW", False), \
                mock.patch.object(chat_web.subprocess, "Popen") as popen:
            chat_web._launch(offscreen=True)
        argv = popen.call_args.args[0]
        self.assertIn("--window-position=-32000,-32000", argv)
        self.assertTrue([a for a in argv if a.startswith("--remote-debugging-port")])


class LoginFlowTest(unittest.TestCase):
    """_login_run: cửa sổ đăng nhập mở KHÔNG có cổng gỡ lỗi, người dùng đóng thì mới kiểm tra phiên."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patches = [
            mock.patch.object(chat_web, "CONFIG_FILE", Path(self.tmp.name) / "webchat.json"),
            mock.patch.object(chat_web.time, "sleep", lambda s: None),
            mock.patch.object(chat_web, "_reaper_started", True),
        ]
        self.patches = patches
        for p in patches:
            p.start()
        chat_web._login_cancel.clear()
        chat_web._browser_lock.acquire()      # login_start giữ khoá này rồi giao cho luồng đăng nhập

    def tearDown(self):
        for p in self.patches:
            p.stop()
        chat_web._session = None
        chat_web._login.update(state="idle", message="")
        self.tmp.cleanup()

    def run_login(self, proc, state):
        cdp = FakeCdpWithClose()
        with mock.patch.object(chat_web, "_launch_plain", return_value=proc) as plain, \
                mock.patch.object(chat_web, "_launch", side_effect=AssertionError("đăng nhập không được mở cổng gỡ lỗi")), \
                mock.patch.object(chat_web, "_page", return_value=(cdp, "s1")), \
                mock.patch.object(chat_web, "_state", return_value=state):
            chat_web._login_run()
        return plain, cdp

    def test_success_after_user_closes_window(self):
        class Closing(FakeProc):
            def __init__(self):
                super().__init__()
                self.n = 0

            def poll(self):
                self.n += 1
                return 0 if self.n > 3 else None

        plain, cdp = self.run_login(Closing(), {"input": True, "path": "/"})
        plain.assert_called_once()
        self.assertEqual(chat_web._login["state"], "done")
        self.assertTrue(chat_web._read_config().get("logged_in_at"))
        self.assertIn(("Page.navigate", {"url": "https://chat.deepseek.com/"}), cdp.calls)
        self.assertFalse(chat_web._browser_lock.locked())

    def test_still_on_sign_in_page_is_failure(self):
        proc = FakeProc()
        proc.code = 0   # cửa sổ đã đóng ngay
        self.run_login(proc, {"input": False, "path": "/sign_in"})
        self.assertEqual(chat_web._login["state"], "failed")
        self.assertFalse(chat_web._read_config().get("logged_in_at"))

    def test_cancel_closes_the_window(self):
        proc = FakeProc()
        chat_web._login_cancel.set()
        self.run_login(proc, {"input": False, "path": "/"})
        self.assertEqual(chat_web._login["state"], "failed")
        self.assertEqual(chat_web._login["message"], "Đã huỷ.")
        self.assertEqual(proc.code, -15)    # đã bị terminate


class FakeCdpWithClose(FakeCdp):
    def call(self, method, params=None, session=None, timeout=30):
        self.calls.append((method, params))
        if method == "Target.createTarget":
            return {"targetId": "t1"}
        if method == "Target.attachToTarget":
            return {"sessionId": "s1"}
        return {}

    def close(self):
        pass


class ConfigAndLoginGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(chat_web, "CONFIG_FILE", Path(self.tmp.name) / "webchat.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()
        chat_web._login.update(state="idle", message="")

    def test_cannot_enable_before_login(self):
        with self.assertRaises(HTTPException) as cm:
            chat_web.set_enabled(True)
        self.assertEqual(cm.exception.status_code, 409)
        self.assertFalse(chat_web.enabled())

    def test_enable_after_login_and_disable(self):
        chat_web._update_config(logged_in_at="2026-10-14T10:00:00")
        self.assertTrue(chat_web.set_enabled(True)["enabled"])
        self.assertTrue(chat_web.enabled())
        self.assertFalse(chat_web.set_enabled(False)["enabled"])

    def test_status_has_no_secrets_and_is_json_serialisable(self):
        chat_web._update_config(logged_in_at="2026-10-14T10:00:00")
        text = json.dumps(chat_web.status())
        for forbidden in ("token", "cookie", "Bearer"):
            self.assertNotIn(forbidden, text.replace("webchat", ""))

    def test_ask_refuses_while_login_window_is_open(self):
        chat_web._login.update(state="waiting", message="")
        with self.assertRaises(chat_web.WebChatError):
            chat_web.ask("x", lambda t: True)

    def test_corrupt_config_does_not_break_translation(self):
        (Path(self.tmp.name) / "webchat.json").write_text("{not json", encoding="utf-8")
        self.assertFalse(chat_web.enabled())


class TranslateRoutingTest(unittest.TestCase):
    ANSWER = '```json\n[{"text": "Xin chào", "src": "en"}, {"text": "Tạm biệt", "src": "en"}]\n```'

    def setUp(self):
        tr._translate_cache.clear()
        tr._ai_error = None

    def tearDown(self):
        tr._ai_error = None

    def test_enabled_web_chat_is_the_translation_mode(self):
        with mock.patch.object(chat_web, "enabled", return_value=True):
            self.assertEqual(tr.translate_status()["mode"], "webchat")

    def test_translates_through_web_chat(self):
        with mock.patch.object(chat_web, "enabled", return_value=True), \
                mock.patch.object(chat_web, "ask", return_value=self.ANSWER) as ask, \
                mock.patch.object(tr, "_translate_one") as google:
            out = tr.translate_texts(["Hello", "Bye"], "vi")
        self.assertEqual([o["text"] for o in out], ["Xin chào", "Tạm biệt"])
        google.assert_not_called()
        prompt = ask.call_args.args[0]
        self.assertIn("```json", prompt)
        self.assertIn('["Hello", "Bye"]', prompt)

    def test_web_chat_error_falls_back_to_google_with_warning(self):
        google = mock.Mock(return_value={"text": "từ Google", "src": "en"})
        err = chat_web.WebChatError("DeepSeek trả về kết quả sai định dạng.")
        with mock.patch.object(chat_web, "enabled", return_value=True), \
                mock.patch.object(chat_web, "ask", side_effect=err), \
                mock.patch.object(tr, "_translate_one", google):
            out = tr.translate_texts(["Hello", "Bye"], "vi")
        self.assertEqual([o["text"] for o in out], ["từ Google", "từ Google"])
        warning = tr.translate_status()["warning"]
        self.assertIn("sai định dạng", warning)
        self.assertIn("Google Translate", warning)

    def test_malformed_answer_raises_web_chat_error(self):
        with mock.patch.object(chat_web, "ask", return_value='[{"x": 1}, {"x": 2}]'):
            with self.assertRaises(chat_web.WebChatError):
                tr._translate_web(["a", "b"], "vi")

    def test_connection_test_reports_sample(self):
        with mock.patch.object(chat_web, "ask", return_value='[{"text": "Xin chào, hôm nay bạn thế nào?", "src": "en"}]'):
            r = tr.test_webchat()
        self.assertTrue(r["ok"])
        self.assertIn("Xin chào", r["sample"])

    def test_connection_test_failure_is_502(self):
        with mock.patch.object(chat_web, "ask", side_effect=chat_web.WebChatError("Chưa đăng nhập")):
            with self.assertRaises(HTTPException) as cm:
                tr.test_webchat()
        self.assertEqual(cm.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
