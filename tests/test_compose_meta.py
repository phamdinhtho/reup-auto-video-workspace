"""Tên tiếng Việt (tối đa 100 ký tự) và mô tả do DeepSeek viết cho mỗi video."""
import unittest
from unittest import mock

from backend.services import translate, workflows

CUES = [[0.0, 2.0, "大家好"], [2.0, 2.0, "今天吃自助"]]


class ClipTest(unittest.TestCase):
    def test_short_text_is_untouched(self):
        self.assertEqual(translate.clip_text("Xin chào  các bạn", 100), "Xin chào các bạn")

    def test_long_title_is_cut_at_a_word_boundary_within_the_limit(self):
        out = translate.clip_text("Buffet dim sum 139 tệ ăn thả ga " * 10, 100)
        self.assertLessEqual(len(out), 100)
        self.assertFalse(out.endswith(" "))
        self.assertTrue(out.startswith("Buffet dim sum"))

    def test_description_keeps_line_breaks(self):
        self.assertEqual(translate.clip_text("Dòng 1\n\n  Dòng   2 ", 100, keep_lines=True), "Dòng 1\n\nDòng 2")


class ComposeTest(unittest.TestCase):
    def test_needs_deepseek(self):
        with mock.patch.object(translate.webchat, "enabled", return_value=False):
            with self.assertRaises(RuntimeError):
                translate.compose_meta("标题", "说明", ["你好"])

    def test_title_is_clipped_to_100_and_prompt_has_the_inputs(self):
        long_title = "Tên rất dài " * 20
        answer = '```json\n[%s, "Mô tả ngắn."]\n```' % ('"' + long_title.strip() + '"')
        with mock.patch.object(translate.webchat, "enabled", return_value=True), \
             mock.patch.object(translate.webchat, "ask", return_value=answer) as ask:
            title, desc = translate.compose_meta("标题", "说明", ["大家好", "今天吃自助"], genre="vlog", note="giọng vui")
        self.assertLessEqual(len(title), translate.META_TITLE_MAX)
        self.assertEqual(desc, "Mô tả ngắn.")
        prompt = ask.call_args.args[0]
        for needle in ("标题", "说明", "大家好", "AT MOST 100 characters", "vlog", "giọng vui"):
            self.assertIn(needle, prompt)

    def test_wrong_shape_is_an_error(self):
        with mock.patch.object(translate.webchat, "enabled", return_value=True), \
             mock.patch.object(translate.webchat, "ask", return_value='["chỉ một chuỗi"]'):
            with self.assertRaises(translate.webchat.WebChatError):
                translate.compose_meta("a", "b", ["c"])


class WorkflowMetaTest(unittest.TestCase):
    def test_uses_deepseek_when_enabled(self):
        with mock.patch.object(workflows.webchat, "enabled", return_value=True), \
             mock.patch.object(workflows, "compose_meta", return_value=("Tên mới", "Mô tả mới")) as cm, \
             mock.patch.object(workflows, "_translate_meta_plain", side_effect=AssertionError("không được dịch thường")):
            self.assertEqual(workflows._translate_meta("标题", "说明", None, None, CUES), ("Tên mới", "Mô tả mới"))
        self.assertEqual(cm.call_args.args[2], ["大家好", "今天吃自助"])          # lời thoại được đưa vào để viết mô tả

    def test_falls_back_to_plain_translation_and_still_caps_the_title(self):
        with mock.patch.object(workflows.webchat, "enabled", return_value=True), \
             mock.patch.object(workflows, "compose_meta", side_effect=RuntimeError("DeepSeek lỗi")), \
             mock.patch.object(workflows, "_translate_meta_plain", return_value=("Tên dịch " * 30, "Mô tả dịch")):
            t, d = workflows._translate_meta("标题", "说明", None, None, CUES)
        self.assertLessEqual(len(t), 100)
        self.assertEqual(d, "Mô tả dịch")

    def test_without_deepseek_goes_straight_to_plain_translation(self):
        with mock.patch.object(workflows.webchat, "enabled", return_value=False), \
             mock.patch.object(workflows, "compose_meta", side_effect=AssertionError("không được gọi")), \
             mock.patch.object(workflows, "_translate_meta_plain", return_value=("Tên", "Mô tả")):
            self.assertEqual(workflows._translate_meta("标题", "说明", None, None), ("Tên", "Mô tả"))


if __name__ == "__main__":
    unittest.main()
