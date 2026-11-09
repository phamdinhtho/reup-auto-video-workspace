"""Tên tiếng Việt (tối đa 100 ký tự) và mô tả do ChatGPT viết cho mỗi video (09/11/2026: thay DeepSeek, xem backend/CLAUDE.md)."""
import unittest
from unittest import mock

from backend.services.ai import annamax, chatgpt_web, dich
from backend.services.tu_dong_hoa import quy_trinh

CUES = [[0.0, 2.0, "大家好"], [2.0, 2.0, "今天吃自助"]]


class ClipTest(unittest.TestCase):
    def test_short_text_is_untouched(self):
        self.assertEqual(dich.clip_text("Xin chào  các bạn", 100), "Xin chào các bạn")

    def test_long_title_is_cut_at_a_word_boundary_within_the_limit(self):
        out = dich.clip_text("Buffet dim sum 139 tệ ăn thả ga " * 10, 100)
        self.assertLessEqual(len(out), 100)
        self.assertFalse(out.endswith(" "))
        self.assertTrue(out.startswith("Buffet dim sum"))

    def test_description_keeps_line_breaks(self):
        self.assertEqual(dich.clip_text("Dòng 1\n\n  Dòng   2 ", 100, keep_lines=True), "Dòng 1\n\nDòng 2")


def _ask(text):
    """Giả `chatgpt_web.ask`: trả (chữ, link cuộc trò chuyện)."""
    return (text, "https://chatgpt.com/c/x")


class ComposeMetaChatGptTest(unittest.TestCase):
    """compose_meta_chatgpt (dùng chung lõi _compose_meta_via, trước đây cũng dùng cho compose_meta của DeepSeek)."""

    def test_needs_switch_on_logged_in_and_not_resting(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=False):
            with self.assertRaises(RuntimeError):
                dich.compose_meta_chatgpt("标题", "说明", ["你好"])

    def test_title_is_clipped_to_100_and_prompt_has_the_inputs(self):
        long_title = "Tên rất dài " * 20
        answer = '```json\n[%s, "Mô tả ngắn."]\n```' % ('"' + long_title.strip() + '"')
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask(answer)) as ask:
            title, desc, tags = dich.compose_meta_chatgpt("标题", "说明", ["大家好", "今天吃自助"], genre="vlog", note="giọng vui")
        self.assertLessEqual(len(title), dich.META_TITLE_MAX)
        self.assertEqual(desc, "Mô tả ngắn.")
        self.assertEqual(tags, [])                       # AI không trả hashtag (mảng 2 mục): tên và mô tả vẫn dùng được
        prompt = ask.call_args.args[0]
        for needle in ("标题", "说明", "大家好", "AT MOST 100 characters", "vlog", "giọng vui", "hashtags"):
            self.assertIn(needle, prompt)

    def test_title_prompt_asks_for_the_audio_story_style_with_guard_rails(self):
        """Người dùng chốt 04/11/2026: văn phong tiêu đề truyện audio áp dụng cho MỌI video (không phụ thuộc thể loại đã chọn)."""
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask('["Tên mới", "Mô tả."]')) as ask:
            dich.compose_meta_chatgpt("标题", "说明", ["c"])                    # không truyền genre/note
        p = ask.call_args.args[0]
        for needle in ("Chinese audio-story channels", "tiên hiệp", "xuyên không", "trọng sinh", "nghịch tập", "sảng văn", "thăng cấp", "vả mặt",
                       "do NOT copy the original title", "ONLY when that content is really in the input", "never invent plot",
                       "40 to 70 characters", "printed on the thumbnail", "no emoji"):
            self.assertIn(needle, p)

    def test_a_title_still_equal_to_the_original_is_asked_again_once(self):
        goc = "Bữa tối nhà tôi"
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", side_effect=[
                 _ask('["Bữa tối nhà tôi!", "Mô tả."]'), _ask('["Cả nhà sum vầy bên mâm cơm", "Mô tả 2."]')]) as ask:
            title, desc, _ = dich.compose_meta_chatgpt(goc, "", ["c"])
        self.assertEqual(ask.call_count, 2)
        self.assertIn("too close to the original title", ask.call_args_list[1].args[0])
        self.assertEqual((title, desc), ("Cả nhà sum vầy bên mâm cơm", "Mô tả 2."))

    def test_asking_again_happens_only_once_and_failure_keeps_the_first_answer(self):
        goc = "Bữa tối nhà tôi"
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", side_effect=[
                 _ask('["Bữa tối nhà tôi", "Mô tả."]'), _ask('["Bữa tối nhà tôi", "Mô tả 2."]')]) as ask:
            title, desc, _ = dich.compose_meta_chatgpt(goc, "", ["c"])
        self.assertEqual(ask.call_count, 2)                      # không lặp vô hạn
        self.assertEqual((title, desc), ("Bữa tối nhà tôi", "Mô tả."))        # vẫn giống: giữ bản đầu
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", side_effect=[
                 _ask('["Bữa tối nhà tôi", "Mô tả."]'), dich.chatgpt_web.ChatGPTWebError("lỗi")]):
            self.assertEqual(dich.compose_meta_chatgpt(goc, "", ["c"])[0], "Bữa tối nhà tôi")      # hỏi lại lỗi: không làm hỏng kết quả đã có

    def test_a_different_title_is_not_asked_again(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask('["Xuyên không thành chủ quán", "Mô tả."]')) as ask:
            dich.compose_meta_chatgpt("标题", "", ["c"])
            dich.compose_meta_chatgpt("Bữa tối nhà tôi", "", ["c"])
        self.assertEqual(ask.call_count, 2)                      # mỗi lần gọi đúng một lượt

    def test_similarity_helper(self):
        self.assertTrue(dich.giong_ten_goc("Bữa tối nhà tôi!", "bữa tối nhà tôi"))
        self.assertFalse(dich.giong_ten_goc("Trọng sinh về năm 1990", "Bữa tối nhà tôi"))
        self.assertFalse(dich.giong_ten_goc("Tên mới", ""))                  # không có tên gốc thì không có gì để so
        self.assertFalse(dich.giong_ten_goc("", "Tên gốc"))
        self.assertFalse(dich.giong_ten_goc("Tên Việt", "标题"))               # gốc tiếng Trung luôn khác

    def test_hashtags_come_back_in_the_same_answer_and_are_cleaned(self):
        answer = '["Tên", "Mô tả.", ["#Pokemon", "char mander", "pokemon", "123", "cơm_hộp!", "", "#xuhuong"]]'
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask(answer)):
            _, _, tags = dich.compose_meta_chatgpt("a", "b", ["c"])
        self.assertEqual(tags, ["Pokemon", "charmander", "cơm_hộp", "xuhuong"])       # bỏ #, khoảng trắng, ký tự lạ, trùng, thẻ chỉ có số

    def test_hashtags_are_limited_in_count_and_length(self):
        tags = dich.clean_hashtags([f"tag{i}" for i in range(20)] + ["x" * 80])
        self.assertEqual(len(tags), dich.HASHTAG_MAX)
        self.assertTrue(all(len(t) <= dich.HASHTAG_LEN for t in dich.clean_hashtags(["x" * 80])))
        self.assertEqual(dich.clean_hashtags("a, b;c  #d"), ["a", "b", "c", "d"])
        self.assertEqual(dich.clean_hashtags(None), [])

    def test_suggest_hashtags_alone(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask('["pokemon", "#charmander"]')) as ask:
            self.assertEqual(dich.suggest_hashtags("Tên", "Mô tả"), ["pokemon", "charmander"])
        self.assertIn("Tên", ask.call_args.args[0])
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=False):
            self.assertEqual(dich.suggest_hashtags("Tên"), [])

    def test_wrong_shape_is_an_error(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask('["chỉ một chuỗi"]')):
            with self.assertRaises(dich.chat_web.WebChatError) as cm:
                dich.compose_meta_chatgpt("a", "b", ["c"])
        self.assertIn("ChatGPT", str(cm.exception))


class WorkflowMetaChatGptTest(unittest.TestCase):
    """Chuỗi quy_trinh._translate_meta (09/11/2026): Annamax (nếu bật) -> ChatGPT (nếu bật) -> dịch thường. KHÔNG còn bước DeepSeek."""

    def setUp(self):
        self.p_ann = mock.patch.object(annamax, "meta_enabled", return_value=False)
        self.p_cgpt = mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False)
        self.p_ann.start()
        self.p_cgpt.start()
        self.addCleanup(self.p_ann.stop)
        self.addCleanup(self.p_cgpt.stop)

    def test_switch_off_goes_straight_to_plain_translation(self):
        with mock.patch.object(quy_trinh, "compose_meta_chatgpt", side_effect=AssertionError("không được gọi")), \
                mock.patch.object(quy_trinh, "_translate_meta_plain", return_value=("Tên", "Mô tả")):
            self.assertEqual(quy_trinh._translate_meta("标题", "说明", None, None, CUES), ("Tên", "Mô tả", []))

    def test_switch_on_uses_chatgpt_with_the_transcript(self):
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(quy_trinh, "compose_meta_chatgpt", return_value=("Tên ChatGPT", "Mô tả.", ["tag"])) as cgpt:
            out = quy_trinh._translate_meta("标题", "说明", None, None, CUES)
        self.assertEqual(out, ("Tên ChatGPT", "Mô tả.", ["tag"]))
        self.assertEqual(cgpt.call_args.args[2], ["大家好", "今天吃自助"])          # lời thoại được đưa vào, khác Annamax

    def test_chatgpt_failure_falls_back_to_plain_translation_and_still_caps_the_title(self):
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(quy_trinh, "compose_meta_chatgpt", side_effect=RuntimeError("ChatGPT lỗi")), \
                mock.patch.object(quy_trinh, "_translate_meta_plain", return_value=("Tên dịch " * 30, "Mô tả dịch")):
            t, d, tags = quy_trinh._translate_meta("标题", "说明", None, None, CUES)
        self.assertLessEqual(len(t), 100)
        self.assertEqual((d, tags), ("Mô tả dịch", []))      # dịch thường không có hashtag: lúc đăng sẽ gợi ý bù

    def test_annamax_still_tried_first_even_when_chatgpt_is_also_on(self):
        with mock.patch.object(annamax, "meta_enabled", return_value=True), \
                mock.patch.object(quy_trinh, "compose_meta_annamax", return_value=("Tên Annamax", "Mô tả.", [])), \
                mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(quy_trinh, "compose_meta_chatgpt", side_effect=AssertionError("không được gọi")):
            out = quy_trinh._translate_meta("标题", "说明", None, None, CUES)
        self.assertEqual(out[0], "Tên Annamax")

    def test_annamax_failure_falls_through_to_chatgpt(self):
        with mock.patch.object(annamax, "meta_enabled", return_value=True), \
                mock.patch.object(quy_trinh, "compose_meta_annamax", side_effect=RuntimeError("Annamax lỗi")), \
                mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(quy_trinh, "compose_meta_chatgpt", return_value=("Tên ChatGPT", "Mô tả.", [])):
            out = quy_trinh._translate_meta("标题", "说明", None, None, CUES)
        self.assertEqual(out[0], "Tên ChatGPT")

    def test_everything_off_goes_straight_to_plain_translation(self):
        with mock.patch.object(quy_trinh, "_translate_meta_plain", return_value=("Tên", "Mô tả")):
            self.assertEqual(quy_trinh._translate_meta("标题", "说明", None, None), ("Tên", "Mô tả", []))


if __name__ == "__main__":
    unittest.main()
