"""Dán ảnh vào DeepSeek web chat và đọc chữ trên ảnh (ai/services/chat_web.py): cdp giả, không mở trình duyệt."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import chat_web as wc

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 50


class IsolatedConfigCase(unittest.TestCase):
    """Cấu hình web chat (last_session_url) nằm ở thư mục tạm, không đụng data/webchat.json thật của người dùng."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(wc, "CONFIG_FILE", Path(tmp.name) / "webchat.json")
        patch.start()
        self.addCleanup(patch.stop)
        wc.set_last_session_url(wc.PROVIDERS["deepseek"]["url"])      # bắt đầu từ trang gốc: không quét thanh bên


class FakePage:
    """Ghi lại các script gửi vào trang; trả giá trị dựng sẵn cho từng loại script."""

    def __init__(self, states=None, paste_ok=True):
        self.scripts, self.paste_ok = [], paste_ok
        self.states = list(states or [{"attached": 0, "loading": 0}])
        self.state_reads = 0                                   # số lần đọc trạng thái ảnh
        self.clicked: list = []                                # chỉ số các ảnh được đưa vào tầm nhìn để nhấn tải lại
        self.events: list = []                                 # thứ tự: "paste" / "state"

    def eval(self, cdp, sid, expression, timeout=20):
        self.scripts.append(expression)
        if "new ClipboardEvent('paste'" in expression:
            self.events.append("paste")
            return self.paste_ok
        if "scrollIntoView" in expression:                     # script đưa ảnh vào tầm nhìn và trả toạ độ để nhấn
            self.clicked.append(int(expression.split("[")[-1].split("]")[0]) if "[" in expression else -1)
            return json.dumps({"x": 123.5, "y": 45.5})
        self.state_reads += 1
        self.events.append("state")
        st = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return json.dumps(st)


class AttachImagesTest(unittest.TestCase):
    def run_attach(self, images, page, **patches):
        with mock.patch.object(wc, "_eval", page.eval), mock.patch.object(wc.time, "sleep", lambda s: None):
            wc._attach_images(object(), "sid", images)

    def test_pastes_every_image_with_its_mime_type_then_waits_until_uploaded(self):
        page = FakePage(states=[{"attached": 1, "loading": 1}, {"attached": 2, "loading": 1}, {"attached": 2, "loading": 0}])
        self.run_attach([PNG, JPG], page)
        pastes = [s for s in page.scripts if "ClipboardEvent('paste'" in s]
        self.assertEqual(len(pastes), 2)
        self.assertIn('"image/png"', pastes[0])
        self.assertIn('"image/jpeg"', pastes[1])
        self.assertIn('"khung-2.png"', pastes[1])
        self.assertEqual(page.states[0], {"attached": 2, "loading": 0})            # đã đọc tới trạng thái xong

    def test_each_image_waits_for_the_previous_upload_before_the_next_is_pasted(self):
        """Dán dồn thì trang báo "Server busy": ảnh sau chỉ được dán khi ảnh trước đã tải xong."""
        page = FakePage(states=[{"attached": 1, "loading": 1}, {"attached": 1, "loading": 1}, {"attached": 1, "loading": 0},
                                {"attached": 2, "loading": 0}])
        self.run_attach([PNG, JPG], page)
        ev = page.events
        self.assertEqual(ev[0], "paste")
        giua = ev[1:ev.index("paste", 1)]
        self.assertEqual(giua, ["state"] * 3)                      # đọc 3 lần (đang tải, đang tải, xong) rồi mới dán ảnh thứ hai
        self.assertEqual(ev.count("paste"), 2)

    def _cdp(self):
        cdp = mock.Mock()
        cdp.call.return_value = {}
        return cdp

    def test_busy_thumbnail_is_clicked_to_retry_and_the_flow_continues(self):
        """Thẻ báo "Server busy": nhấn chuột thật vào ảnh để tải lại, rồi chờ tải xong và đi tiếp."""
        page = FakePage(states=[{"attached": 1, "loading": 0, "busy": [0]}, {"attached": 1, "loading": 1, "busy": []},
                                {"attached": 1, "loading": 0, "busy": []}, {"attached": 2, "loading": 0, "busy": []}])
        cdp = self._cdp()
        with mock.patch.object(wc, "_eval", page.eval), mock.patch.object(wc.time, "sleep", lambda s: None):
            wc._attach_images(cdp, "sid", [PNG, JPG])
        self.assertEqual(page.clicked, [0])                                          # đưa ảnh thứ nhất vào tầm nhìn
        mouse = [c.args[1] for c in cdp.call.call_args_list if c.args[0] == "Input.dispatchMouseEvent"]
        self.assertEqual([m["type"] for m in mouse], ["mouseMoved", "mousePressed", "mouseReleased"])
        self.assertTrue(all((m["x"], m["y"]) == (123.5, 45.5) for m in mouse))      # nhấn đúng giữa ảnh
        self.assertEqual(page.events.count("paste"), 2)                              # sau khi tải lại được thì vẫn dán ảnh thứ hai

    def test_busy_that_never_clears_is_reported_after_a_few_clicks(self):
        page = FakePage(states=[{"attached": 1, "loading": 0, "busy": [0]}])
        cdp = self._cdp()
        pauses: list = []
        with mock.patch.object(wc, "_eval", page.eval), mock.patch.object(wc.time, "sleep", lambda s: pauses.append(s)):
            with self.assertRaises(wc.WebChatError) as cm:
                wc._attach_images(cdp, "sid", [PNG])
        self.assertIn("Máy chủ bận", str(cm.exception))
        self.assertIn("Ảnh thứ 1", str(cm.exception))
        self.assertEqual(len(page.clicked), wc.IMAGE_BUSY_RETRIES)                   # đúng số lần nhấn tải lại cho phép, không lặp vô hạn
        nghi = [p for p in pauses if p >= wc.IMAGE_BUSY_PAUSE]
        self.assertEqual(nghi, [wc.IMAGE_BUSY_PAUSE * k for k in range(1, wc.IMAGE_BUSY_RETRIES + 1)])   # nghỉ lâu dần giữa các lần

    def test_each_busy_image_has_its_own_retry_budget(self):
        page = FakePage(states=[{"attached": 2, "loading": 0, "busy": [0, 1]}, {"attached": 2, "loading": 0, "busy": []}])
        cdp = self._cdp()
        with mock.patch.object(wc, "_eval", page.eval), mock.patch.object(wc.time, "sleep", lambda s: None):
            wc._attach_images(cdp, "sid", [PNG])
        self.assertEqual(sorted(page.clicked), [0, 1])

    def test_a_click_that_cannot_find_the_image_is_not_fatal(self):
        cdp = self._cdp()
        with mock.patch.object(wc, "_eval", lambda *a, **k: None):
            self.assertFalse(wc._click_image(cdp, "sid", 3))
        cdp.call.assert_not_called()

    def test_not_attached_in_time_is_a_clear_error(self):
        page = FakePage(states=[{"attached": 0, "loading": 0}])
        clock = iter(range(0, 1000, 5))
        with mock.patch.object(wc, "_eval", page.eval), mock.patch.object(wc.time, "sleep", lambda s: None), mock.patch.object(wc.time, "time", lambda: next(clock)):
            with self.assertRaises(wc.WebChatError) as cm:
                wc._attach_images(object(), "sid", [PNG])
        self.assertIn("chưa tải xong ảnh", str(cm.exception))

    def test_paste_refused_empty_oversized_and_too_many(self):
        with self.assertRaises(wc.WebChatError):
            self.run_attach([PNG], FakePage(paste_ok=False))
        with self.assertRaises(wc.WebChatError):
            self.run_attach([b""], FakePage())
        with self.assertRaises(wc.WebChatError):
            self.run_attach([b"x" * (wc.MAX_IMAGE_BYTES + 1)], FakePage())
        with self.assertRaises(wc.WebChatError):
            self.run_attach([PNG] * (wc.IMAGES_MAX + 1), FakePage())


class OcrImagesTest(unittest.TestCase):
    ANSWER = '```json\n[{"n": 1, "text": "这是测试 / 第二行"}]\n```'

    def test_returns_one_string_per_strip_in_order_and_sends_images(self):
        captured = {}

        def fake_ask(prompt, done, timeout=240, images=None):
            captured.update(prompt=prompt, images=images, done_ok=done(self.ANSWER), done_bad=done('[{"n": 9, "text": "a"}]'))
            return self.ANSWER
        with mock.patch.object(wc, "ask", fake_ask):
            out = wc.ocr_images([PNG, JPG])
        self.assertEqual(out, ["这是测试 / 第二行", ""])                      # dải không được nhắc tới là không có chữ
        self.assertEqual(captured["images"], [PNG, JPG])
        self.assertIn("numbered 1 to 2", captured["prompt"])
        self.assertIn('{"n": <strip number>', captured["prompt"])
        self.assertIn("Do NOT translate", captured["prompt"])
        self.assertIn("```json", captured["prompt"])                              # vẫn ép khối mã để giao diện không biến đổi ký tự
        self.assertTrue(captured["done_ok"])
        self.assertFalse(captured["done_bad"])                                    # số dải ngoài 1..n thì chưa xong

    def test_no_images_no_call(self):
        with mock.patch.object(wc, "ask") as ask:
            self.assertEqual(wc.ocr_images([]), [])
        ask.assert_not_called()

    def test_wrong_shape_is_a_webchat_error(self):
        with mock.patch.object(wc, "ask", lambda *a, **k: '["chỉ một"]'):
            with self.assertRaises(wc.WebChatError):
                wc.ocr_images([PNG, JPG])


class SendStuckTest(IsolatedConfigCase):
    """Tin kèm ảnh không đi được (ảnh tải lên lỗi, nút Gửi khoá): báo lỗi sớm chứ không chờ hết ASK_TIMEOUT."""

    def run_ask(self, images, typed, stuck_after=0.0, timeout=0.2):
        cdp = mock.Mock()
        cdp.call.return_value = {}
        state = {"input": True, "path": "/", "n": 1, "typed": typed, "text": ""}           # không có khối trả lời mới (n không tăng)
        with mock.patch.object(wc, "_page", return_value=(cdp, "sid")), mock.patch.object(wc, "_state", lambda *a, **k: state), \
                mock.patch.object(wc, "_eval", return_value=True), mock.patch.object(wc, "_press_enter"), \
                mock.patch.object(wc, "_attach_images", lambda c, s, imgs: None), mock.patch.object(wc.time, "sleep", lambda s: None), \
                mock.patch.object(wc, "SEND_STUCK_AFTER", stuck_after):
            return wc._ask_locked(wc.PROVIDERS["deepseek"], "hỏi", lambda t: True, timeout, images)

    def test_text_left_in_the_box_with_images_is_reported_quickly(self):
        with self.assertRaises(wc.WebChatError) as cm:
            self.run_ask([PNG], typed=500)
        self.assertIn("không gửi được tin kèm ảnh", str(cm.exception))

    def test_without_images_the_old_behaviour_is_kept(self):
        with self.assertRaises(wc.WebChatError) as cm:
            self.run_ask(None, typed=500)
        self.assertIn("không phản hồi", str(cm.exception))             # chờ tới hết hạn như trước

    def test_empty_box_means_the_message_was_sent_so_no_early_error(self):
        with self.assertRaises(wc.WebChatError) as cm:
            self.run_ask([PNG], typed=0)
        self.assertIn("không phản hồi", str(cm.exception))

    def test_not_reported_before_the_grace_period(self):
        with self.assertRaises(wc.WebChatError) as cm:
            self.run_ask([PNG], typed=500, stuck_after=3600)
        self.assertIn("không phản hồi", str(cm.exception))

    def test_default_ceiling_and_grace(self):
        self.assertEqual(wc.IMAGES_MAX, 32)
        self.assertGreaterEqual(wc.SEND_STUCK_AFTER, 20)               # đủ dài để không ngắt tin đang gửi chậm


class AskPassesImagesTest(IsolatedConfigCase):
    def test_images_reach_the_page_before_the_prompt_is_typed(self):
        order = []
        cdp = mock.Mock()
        cdp.call.side_effect = lambda method, *a, **k: order.append(method) or ({"targetInfos": []} if method.startswith("Target.get") else {})
        calls = {"n": 0}

        def fake_state(*a, **k):
            calls["n"] += 1
            return {"input": True, "path": "/", "n": 0 if calls["n"] == 1 else 1, "typed": 0, "text": "[1]"}
        with mock.patch.object(wc, "_page", return_value=(cdp, "sid")), mock.patch.object(wc, "_state", fake_state), \
                mock.patch.object(wc, "_eval", return_value=True), mock.patch.object(wc, "_press_enter"), mock.patch.object(wc, "SETTLE", 0), \
                mock.patch.object(wc, "_attach_images", lambda c, s, imgs: order.append("attach")), mock.patch.object(wc.time, "sleep", lambda s: None):
            wc._ask_locked(wc.PROVIDERS["deepseek"], "hỏi", lambda t: True, 30, [PNG])
        self.assertLess(order.index("attach"), order.index("Input.insertText"))


if __name__ == "__main__":
    unittest.main()


class OcrStripsTest(unittest.TestCase):
    def ocr(self, answer, counts=(4, 1)):
        with mock.patch.object(wc, "ask", lambda *a, **k: answer):
            return wc.ocr_images([PNG] * len(counts), "Chinese", list(counts))

    def test_stacked_strips_are_numbered_across_all_images(self):
        cap = {}

        def fake_ask(prompt, done, timeout=240, images=None):
            cap.update(prompt=prompt)
            return '[{"n": 1, "text": "a"}, {"n": 5, "text": "e"}]'
        with mock.patch.object(wc, "ask", fake_ask):
            out = wc.ocr_images([PNG, JPG], "Chinese", [4, 1])
        self.assertEqual(out, ["a", "", "", "", "e"])
        self.assertIn("4, 1 strips", cap["prompt"])
        self.assertIn("numbered 1 to 5", cap["prompt"])
        self.assertIn("red lines", cap["prompt"])

    def test_answer_with_empty_strips_never_needs_the_right_length(self):
        # lỗi thật (20/10/2026): mảng dài toàn "" bị mô hình đếm lệch, nên dạng chuẩn không còn đòi đúng n phần tử
        long_empty = '[{"n": 2, "text": "外面的皮焦焦的"}, {"n": 11, "text": "里面糯糯的"}]'
        out = self.ocr(long_empty, [4, 4, 4])
        self.assertEqual((out[1], out[10], sum(1 for t in out if t)), ("外面的皮焦焦的", "里面糯糯的", 2))

    def test_nothing_to_read_is_an_empty_list(self):
        self.assertEqual(self.ocr("```json\n[]\n```"), [""] * 5)

    def test_digit_strings_and_repeated_numbers_are_tolerated(self):
        self.assertEqual(self.ocr('[{"n": "2", "text": "a"}, {"n": 2, "text": "b"}]'), ["", "a b", "", "", ""])

    def test_old_array_of_strings_is_still_accepted_only_with_the_right_length(self):
        self.assertEqual(self.ocr('["a","b","c","d","e"]'), ["a", "b", "c", "d", "e"])
        with self.assertRaises(wc.WebChatError):
            self.ocr('["a","", "", ""]')                                       # sai độ dài: không đoán dải nào

    def test_bad_shapes_are_rejected(self):
        for bad in ('[{"n": 0, "text": "a"}]', '[{"n": 6, "text": "a"}]', '[{"n": true, "text": "a"}]', '[{"n": 1}]',
                    '[{"n": 1, "text": 5}]', '[{"n": 1, "text": "a"}, "b"]', '{"n": 1}'):
            with self.subTest(bad=bad), self.assertRaises(wc.WebChatError):
                self.ocr(bad)

    def test_counts_must_match_the_images(self):
        with self.assertRaises(wc.WebChatError):
            wc.ocr_images([PNG], "Chinese", [4, 1])
