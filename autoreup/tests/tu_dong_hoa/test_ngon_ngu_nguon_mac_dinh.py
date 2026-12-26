"""Ngôn ngữ nói: mặc định theo nền tảng và đoán ngôn ngữ bằng ChatGPT khi nền tảng không có trong bảng."""
import unittest
from unittest import mock

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.ai.services import dich
from backend.tu_dong_hoa.services import quy_trinh

CUES = [[0.0, 1.0, "Hello everyone"], [1.0, 1.0, "Welcome back"]]


def build(platform, opts=None, cues=None, cues_lang=None, cues_by=None, guess=None, src_lang=None):
    item = {"id": "a1", "platform": platform, "title": "T", "description": "D", "url": "https://x/", "duration": 30}
    if src_lang:
        item["src_lang"] = src_lang
    opts = opts or WorkflowOptions(langs=["vi"])
    with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
         mock.patch.object(quy_trinh.lib, "get_cues", return_value=None), \
         mock.patch.object(quy_trinh, "_stt_ready", return_value=False), \
         mock.patch.object(quy_trinh.chatgpt_web, "van_ban_san_sang", return_value=guess is not None), \
         mock.patch.object(quy_trinh, "guess_language", return_value=guess) as g, \
         mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tiêu đề", "Mô tả", [])), \
         mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=None):
        req, info = quy_trinh._build_request(item, opts, cues=cues, cues_lang=cues_lang, cues_by=cues_by)
    return req, info, g


class PlatformDefaultTest(unittest.TestCase):
    def test_platform_table(self):
        self.assertEqual(quy_trinh.PLATFORM_SRC_LANG, {"Douyin": "zh", "Bilibili": "zh", "YouTube": "vi", "Facebook": "vi"})

    def test_douyin_without_choice_is_chinese(self):
        _, info, g = build("Douyin", cues=CUES, cues_by="subtitles")
        self.assertEqual(info["det"], {"lang": "zh", "by": "mặc định theo nền tảng"})
        self.assertTrue(info["dropOrig"])
        g.assert_not_called()                                      # đã biết theo nền tảng: không hỏi AI

    def test_youtube_without_choice_is_vietnamese(self):
        _, info, _ = build("YouTube", cues=CUES, cues_by="subtitles")
        self.assertEqual(info["det"]["lang"], "vi")
        self.assertTrue(info["isVi"])

    def test_user_choice_beats_platform(self):
        _, info, _ = build("YouTube", opts=WorkflowOptions(langs=["vi"], src_lang="en"), cues=CUES, cues_by="subtitles")
        self.assertEqual(info["det"], {"lang": "en", "by": "bạn chọn"})

    def test_known_language_of_the_cues_beats_platform(self):
        _, info, _ = build("Bilibili", cues=CUES, cues_lang="vi", cues_by="asr")
        self.assertEqual(info["det"]["lang"], "vi")                # nghe được là tiếng Việt thì tin âm thanh, không tin bảng


class VideoParamTest(unittest.TestCase):
    """Ngôn ngữ nói gắn với từng video trong Kho (library.src_lang_of): quy trình dùng luôn, không phân tích lại."""

    def test_src_lang_of(self):
        self.assertEqual(quy_trinh.lib.src_lang_of({"platform": "Bilibili"}), ("zh", "platform"))
        self.assertEqual(quy_trinh.lib.src_lang_of({"platform": "TikTok"}), (None, None))
        self.assertEqual(quy_trinh.lib.src_lang_of({"platform": "YouTube", "src_lang": "ja"}), ("ja", "set"))

    def test_video_setting_beats_platform_and_cues(self):
        _, info, g = build("YouTube", cues=CUES, cues_lang="en", cues_by="asr", src_lang="ja")
        self.assertEqual(info["det"], {"lang": "ja", "by": "thông số của video"})
        g.assert_not_called()

    def test_user_choice_in_the_form_beats_video_setting(self):
        _, info, _ = build("YouTube", opts=WorkflowOptions(langs=["vi"], src_lang="en"), cues=CUES, cues_by="subtitles", src_lang="ja")
        self.assertEqual(info["det"], {"lang": "en", "by": "bạn chọn"})


class HardSubParamTest(unittest.TestCase):
    """Phụ đề in trên hình là thông số của video: quy trình dùng luôn dù form chưa tick."""

    def _info(self, **item_extra):
        item = {"id": "a1", "platform": "Bilibili", "title": "T", "description": "D", "url": "https://x/", "duration": 30, **item_extra}
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
             mock.patch.object(quy_trinh.lib, "get_cues", return_value=None), \
             mock.patch.object(quy_trinh, "_stt_ready", return_value=False), \
             mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tiêu đề", "Mô tả", [])):
            return quy_trinh._build_request(item, WorkflowOptions(langs=["vi"]), cues=CUES, cues_lang="zh", cues_by="asr")[1]

    def test_video_without_param_has_no_hard_subs(self):
        info = self._info()
        self.assertFalse(info["hardSubs"])

    def test_video_param_applies_without_the_form(self):
        info = self._info(hard_subs=True, hard_sub_lang="zh")
        self.assertTrue(info["hardSubs"])
        self.assertEqual(info["hardSubLang"], "zh")

    def test_params_are_stored_and_cleared(self):
        from backend.kho_video.services import kho as lib
        item = {"id": "p1", "platform": "Douyin"}
        with mock.patch.object(lib, "LIBRARY_ENABLED", True), mock.patch.object(lib, "_load_index", return_value=[item]), \
             mock.patch.object(lib, "_save_index") as save:
            self.assertTrue(lib.set_video_params("p1", {"hard_subs": True, "hard_sub_lang": "zh", "hard_sub_pos": "top", "bogus": 1}))
            self.assertEqual((item["hard_subs"], item["hard_sub_lang"], item["hard_sub_pos"]), (True, "zh", "top"))
            self.assertNotIn("bogus", item)                       # chỉ nhận các thông số đã khai báo
            self.assertTrue(lib.set_video_params("p1", {"hard_subs": False}))
            self.assertNotIn("hard_sub_lang", item)               # bỏ phụ đề in trên hình thì bỏ luôn ngôn ngữ/vị trí của nó
            self.assertNotIn("hard_sub_pos", item)
            self.assertEqual(save.call_count, 2)


class GuessLanguageTest(unittest.TestCase):
    def test_unknown_platform_asks_chatgpt(self):
        _, info, g = build("TikTok", cues=CUES, cues_by="subtitles", guess="en")
        g.assert_called_once()
        self.assertEqual(info["det"], {"lang": "en", "by": "ChatGPT (đọc lời)"})

    def test_guess_language_off_when_chatgpt_disabled(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=False):
            self.assertIsNone(dich.guess_language(["Hello"]))

    def test_guess_language_reads_the_code_from_the_answer(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=("ja", "")) as ask:
            self.assertEqual(dich.guess_language(["こんにちは", "", "ありがとう"]), "ja")
        self.assertIn("こんにちは", ask.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
