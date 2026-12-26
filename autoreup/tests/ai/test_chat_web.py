"""Trang web chat DeepSeek (ai/services/chat_web.py): CHỈ còn dùng để trích xuất/hiệu đính sub gốc, 09/11/2026 (xem
backend/AGENTS.md) — không còn dịch/viết nội dung, nên các test ở đây chỉ phủ cơ chế chung (phân tích JSON, điều khiển
trình duyệt, đăng nhập, cấu hình). Test dịch/viết bằng ChatGPT nằm ở test_dich_dai.py, test_chuoi_dich.py, test_ghep_meta.py;
test đọc chữ trên ảnh nằm ở test_doc_chu.py.

Không mở trình duyệt thật: kết nối DevTools và trạng thái trang được giả lập."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.ai.services import chat_web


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

    def test_trailing_comma_before_closing_bracket_is_tolerated(self):
        # Lỗi AI web #46 (18/11/2026): đủ 125/125 dòng, kết thúc bằng `], ]`; trước đây cả mảng hỏng nên đọc ra mảng con đầu tiên [1, "(Nhạc)"] = "2/125 phần tử"
        raw = 'JSON\n[\n  [1, "(Nhạc)"],\n  [2, "Hừm, bắt đầu!"],\n  [3, "Hỏng rồi, ống hút rỗng không!"],\n]'
        self.assertEqual(chat_web.extract_json_array(raw), [[1, "(Nhạc)"], [2, "Hừm, bắt đầu!"], [3, "Hỏng rồi, ống hút rỗng không!"]])
        self.assertEqual(chat_web.extract_json_array('[{"text": "a",}, {"text": "b, ]"},]'), [{"text": "a"}, {"text": "b, ]"}], "dấu phẩy trong chuỗi giữ nguyên")
        self.assertIsNone(chat_web.extract_json_array('[{"text": "a"}, {"text": "b"},'), "đang viết dở vẫn là chưa có mảng")

    def test_summary_points_at_where_the_json_breaks(self):
        # Lỗi AI web #47 (19/11/2026): 18.977 ký tự, 492 dòng mà chỉ biết "mảng JSON: 2/492 phần tử"; nay ghi chỗ hỏng và số dòng đọc được theo số
        dong = [f'  [{i}, "câu {i}"],' for i in range(1, 40)]
        dong[19] = '  [20, "Cậu gọi đó là "món ăn" à?"],'
        raw = "JSON\n[\n" + "\n".join(dong)[:-1] + "\n]\nCode"
        tom = chat_web.tom_tat_tra_loi(raw, 39, lambda t: 39)
        self.assertIn("mảng JSON: 2/39 phần tử", tom)
        self.assertIn("đọc theo số dòng: 39/39", tom)
        self.assertIn("JSON hỏng ở ký tự", tom)
        self.assertIn("món ăn", tom, "chữ quanh chỗ hỏng")
        self.assertLess(len("ChatGPT trả về kết quả sai định dạng (" + tom), 400)
        self.assertNotIn("JSON hỏng", chat_web.tom_tat_tra_loi('[[1, "a"]]'), "mảng đọc được thì không ghi chỗ hỏng")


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
                mock.patch.object(chat_web.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="msedge.exe"), \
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
                mock.patch.object(chat_web.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="msedge.exe"), \
                mock.patch.object(chat_web.dieu_khien_trinh_duyet, "_doc_cong_dieu_khien", return_value=(1, "/x")), \
                mock.patch.object(chat_web.dieu_khien_trinh_duyet, "_KhachDevTools"), \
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


class HetLuotTest(unittest.TestCase):
    """Tài khoản DeepSeek hết lượt (21/11/2026, ảnh của người dùng: "Usage limit reached ... Your limit will reset on Nov 22, 2026 at 00:00"): không mở cuộc mới,
    giữ cuộc đang dùng, nghỉ tới giờ reset, trong lúc nghỉ báo lỗi ngay không mở trình duyệt."""
    CU = "https://chat.deepseek.com/a/chat/s/cuoc-cu"
    THONG_BAO = "Server is busy. Usage limit reached. Your limit will reset on Nov 22, 2026 at 00:00."
    ANSWER = '```json\n["ok"]\n```'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(chat_web, "CONFIG_FILE", Path(self.tmp.name) / "webchat.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def chay(self, states, phien=CU):
        """`_ask_locked` dùng lại cuộc `phien` với trạng thái trang theo kịch bản; trả (kết quả hoặc lỗi, lệnh CDP)."""
        cdp, seq = FakeCdp(), iter(states)

        def fake_state(_cdp, _sid, _prov, _nonce=""):
            try:
                return next(seq)
            except StopIteration:
                return states[-1]
        with mock.patch.object(chat_web, "_page", return_value=(cdp, "s1")), mock.patch.object(chat_web, "_state", fake_state), \
                mock.patch.object(chat_web, "_eval", return_value=True), mock.patch.object(chat_web.time, "sleep", lambda s: None), \
                mock.patch.object(chat_web, "SETTLE", 0), mock.patch.object(chat_web, "RESEND_AFTER", 0), \
                mock.patch.object(chat_web, "HISTORY_SETTLE", 0), mock.patch.object(chat_web, "READY_TIMEOUT", 0.2):
            chat_web.set_last_session_url(phien)
            try:
                return chat_web._ask_locked(chat_web.PROVIDERS["deepseek"], "P", lambda t: chat_web.extract_json_array(t) is not None, 5), cdp.calls
            except chat_web.WebChatError as e:
                return e, cdp.calls

    def test_het_luot_khong_mo_cuoc_moi_giu_cuoc_cu_va_bat_dau_nghi(self):
        out, calls = self.chay([{"input": True, "n": 0, "typed": 0},
                                {"input": True, "n": 0, "limit": True, "mark": True, "quota": True, "quota_after": True, "quota_text": self.THONG_BAO}])
        self.assertIsInstance(out, chat_web.DeepSeekHetLuot)
        self.assertNotIsInstance(out, chat_web.SessionUnusable)
        self.assertTrue(out.het_luot)
        self.assertEqual(len(keys(calls, "Input.insertText")), 1, "chỉ gửi MỘT tin, không mở cuộc mới rồi gửi lại")
        self.assertEqual(chat_web.get_last_session_url(), self.CU)
        self.assertTrue(chat_web.dang_het_luot())
        self.assertGreater(chat_web.status()["het_luot_con"], 0)

    def test_thong_bao_cu_trong_lich_su_khong_bi_nhan_la_het_luot(self):
        # Chữ "Usage limit reached" của lần trước còn trong cuộc dùng lại (đứng TRƯỚC tin vừa gửi): chỉ là lỗi của cuộc đó (`limit`), mở cuộc mới như cũ
        out, calls = self.chay([{"input": True, "n": 0, "typed": 0},
                                {"input": True, "n": 0, "limit": True, "mark": True, "quota": True, "quota_after": False},
                                {"input": True, "n": 0, "typed": 0},
                                {"input": True, "n": 1, "text": self.ANSWER}, {"input": True, "n": 1, "text": self.ANSWER}])
        self.assertEqual(out, self.ANSWER)
        self.assertFalse(chat_web.dang_het_luot())

    def test_trang_khong_cho_gui_chi_hien_thong_bao_het_luot(self):
        with mock.patch.object(chat_web, "CHO_THONG_BAO_KHONG_GUI", 0):
            out, _ = self.chay([{"input": True, "n": 0, "typed": 0},
                                {"input": True, "n": 0, "typed": 5, "mark": False, "quota": True, "quota_text": "Usage limit reached."}],
                               phien=chat_web.PROVIDERS["deepseek"]["url"])
        self.assertIsInstance(out, chat_web.DeepSeekHetLuot)

    def test_dang_nghi_thi_bao_ngay_khong_mo_trinh_duyet(self):
        chat_web._update_config(het_luot_den=chat_web.time.time() + 600)
        with mock.patch.object(chat_web, "_ask_locked", side_effect=AssertionError("không được mở trình duyệt")):
            with self.assertRaises(chat_web.DeepSeekHetLuot) as cm:
                chat_web.ask("x", lambda t: True)
        self.assertIn("hết lượt", str(cm.exception))

    def test_hoi_duoc_thi_bo_dau_nghi_da_het_han(self):
        chat_web._update_config(het_luot_den=chat_web.time.time() - 5)
        with mock.patch.object(chat_web, "_ask_locked", return_value="ok"), mock.patch.object(chat_web, "_browser_lock"):
            self.assertEqual(chat_web.ask("x", lambda t: True), "ok")
        self.assertIsNone(chat_web._read_config().get("het_luot_den"))

    def test_doc_gio_reset(self):
        import datetime as dt
        now = dt.datetime(2026, 11, 21, 19, 0).timestamp()
        self.assertEqual(chat_web.doc_gio_reset(self.THONG_BAO, now), dt.datetime(2026, 11, 22, 0, 0).timestamp())
        self.assertEqual(chat_web.doc_gio_reset("Your limit will reset on December 1 2026", dt.datetime(2026, 11, 30).timestamp()),
                         dt.datetime(2026, 12, 1).timestamp())
        self.assertIsNone(chat_web.doc_gio_reset("Your limit will reset on Nov 20, 2026 at 00:00.", now), "đã qua")
        self.assertIsNone(chat_web.doc_gio_reset("Your limit will reset on Dec 22, 2026 at 00:00.", now), "xa vô lý")
        self.assertIsNone(chat_web.doc_gio_reset("Usage limit reached.", now))
        self.assertIsNone(chat_web.doc_gio_reset("reset on Foo 22, 2026", now))

    def test_khong_doc_duoc_gio_reset_thi_nghi_mac_dinh(self):
        loi = chat_web._het_luot("Usage limit reached.")
        self.assertIsInstance(loi, chat_web.DeepSeekHetLuot)
        self.assertAlmostEqual(chat_web.con_lai_het_luot(), chat_web.NGHI_SAU_HET_LUOT, delta=5)

    def test_chuoi_dich_bo_qua_deepseek_khi_dang_nghi(self):
        from backend.ai.services import dich
        chat_web._update_config(enabled=True, logged_in_at="2026-11-21T10:00:00")
        self.assertTrue(dich.trinh_san_sang("webchat"))
        chat_web._update_config(het_luot_den=chat_web.time.time() + 1800)
        self.assertFalse(dich.trinh_san_sang("webchat"))
        dong = next(r for r in dich.translator_chain()["chain"] if r["id"] == "webchat")
        self.assertIn("hết lượt", dong["note"])
        self.assertTrue(dong["switch"]["on"], "công tắc vẫn bật trong lúc nghỉ")


if __name__ == "__main__":
    unittest.main()
