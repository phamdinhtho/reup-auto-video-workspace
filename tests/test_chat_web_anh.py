"""Dán ảnh vào DeepSeek web chat và đọc chữ trên ảnh (services/ai/chat_web.py): cdp giả, không mở trình duyệt."""

import json
import unittest
from unittest import mock

from backend.services.ai import chat_web as wc

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 50


class FakePage:
    """Ghi lại các script gửi vào trang; trả giá trị dựng sẵn cho từng loại script."""

    def __init__(self, states=None, paste_ok=True):
        self.scripts, self.paste_ok = [], paste_ok
        self.states = list(states or [{"attached": 0, "loading": 0}])

    def eval(self, cdp, sid, expression, timeout=20):
        self.scripts.append(expression)
        if "new ClipboardEvent('paste'" in expression:
            return self.paste_ok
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
    def test_returns_one_string_per_image_in_order_and_sends_images(self):
        captured = {}

        def fake_ask(prompt, done, timeout=240, images=None):
            captured.update(prompt=prompt, images=images, done_ok=done('```json\n["这是测试 / 第二行", ""]\n```'), done_short=done('["a"]'))
            return '```json\n["这是测试 / 第二行", ""]\n```'
        with mock.patch.object(wc, "ask", fake_ask):
            out = wc.ocr_images([PNG, JPG])
        self.assertEqual(out, ["这是测试 / 第二行", ""])
        self.assertEqual(captured["images"], [PNG, JPG])
        self.assertIn("exactly 2 strings", captured["prompt"])
        self.assertIn("Do NOT translate", captured["prompt"])
        self.assertTrue(captured["done_ok"])
        self.assertFalse(captured["done_short"])                                  # sai số phần tử thì chưa xong

    def test_no_images_no_call(self):
        with mock.patch.object(wc, "ask") as ask:
            self.assertEqual(wc.ocr_images([]), [])
        ask.assert_not_called()

    def test_wrong_shape_is_a_webchat_error(self):
        with mock.patch.object(wc, "ask", lambda *a, **k: '["chỉ một"]'):
            with self.assertRaises(wc.WebChatError):
                wc.ocr_images([PNG, JPG])


class AskPassesImagesTest(unittest.TestCase):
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
    def test_stacked_strips_ask_for_one_string_per_strip(self):
        cap = {}

        def fake_ask(prompt, done, timeout=240, images=None):
            cap.update(prompt=prompt, ok=done('["a","b","c","d","e"]'), short=done('["a","b"]'))
            return '["a","b","c","d","e"]'
        with mock.patch.object(wc, "ask", fake_ask):
            out = wc.ocr_images([PNG, JPG], "Chinese", [4, 1])
        self.assertEqual(out, ["a", "b", "c", "d", "e"])
        self.assertIn("exactly 5 strings", cap["prompt"])
        self.assertIn("4, 1 strips", cap["prompt"])
        self.assertIn("red lines", cap["prompt"])
        self.assertTrue(cap["ok"])
        self.assertFalse(cap["short"])

    def test_counts_must_match_the_images(self):
        with self.assertRaises(wc.WebChatError):
            wc.ocr_images([PNG], "Chinese", [4, 1])
