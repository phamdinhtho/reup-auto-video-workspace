"""Dịch lời thoại dài: dịch nháp có ngữ cảnh, mở lại cửa sổ khi lỗi, rơi sang trình dịch khác khi lỗi liên tiếp, rà lại cho nhất quán."""

import unittest
from unittest import mock

from backend.services.ai import chat_web, dich_dai


def lines(n: int) -> list:
    return [f"nguon{i}" for i in range(n)]


class FakeChat:
    """Thay `_translate_web` và `chat_web.ask`: ghi lại từng lần hỏi, lỗi theo kịch bản."""

    def __init__(self, fail_calls=(), polish=None, terms=None):
        self.calls: list = []                  # (system, items) của mọi lần dịch/rà lại
        self.fail_calls = set(fail_calls)      # số thứ tự lần gọi (từ 1) bị lỗi
        self.polish = polish or (lambda it: None)   # item -> chữ rà lại, None = giữ nguyên bản nháp
        self.terms = terms or []
        self.term_prompts: list = []
        self.n = 0

    def web(self, items, target, genre=None, note=None, system=None):
        self.n += 1
        self.calls.append((system, items))
        if self.n in self.fail_calls:
            raise chat_web.WebChatError("lỗi giả")
        if items and isinstance(items[0], dict):                    # bước rà lại
            return [{"text": self.polish(it) or it["draft"], "src": "vi"} for it in items]
        return [{"text": "vi:" + t, "src": "zh"} for t in items]    # bước dịch nháp

    def ask(self, prompt, done, timeout=240, images=None):
        self.term_prompts.append(prompt)
        return "```json\n" + __import__("json").dumps(self.terms) + "\n```"


class SeriesCase(unittest.TestCase):
    def run_series(self, texts, chat, polish=True, translate=None, enabled=True):
        patches = [
            mock.patch.object(dich_dai, "_translate_web", chat.web),
            mock.patch.object(chat_web, "ask", chat.ask),
            mock.patch.object(chat_web, "enabled", return_value=enabled),
            mock.patch.object(chat_web, "reset_session"),
            mock.patch.object(dich_dai, "RETRY_PAUSE", 0),
            mock.patch.object(dich_dai, "POLISH_ENABLED", polish),
        ]
        if translate:
            patches.append(mock.patch.object(dich_dai, "translate_texts", translate))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.reset = chat_web.reset_session
        return dich_dai.translate_series(texts, "vi")


class DraftTest(SeriesCase):
    def test_each_batch_gets_the_last_translated_lines_as_context(self):
        chat = FakeChat()
        res = self.run_series(lines(70), chat, polish=False)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(70)])
        self.assertEqual(len(chat.calls), 3)                       # 30 + 30 + 10
        self.assertNotIn("CONTEXT ONLY", chat.calls[0][0])
        second = chat.calls[1][0]
        self.assertIn("CONTEXT ONLY", second)
        self.assertIn("vi:nguon29", second)                        # dòng cuối lô trước cùng bản dịch của nó
        self.assertIn("nguon22", second)
        self.assertNotIn("nguon21", second)                        # chỉ CONTEXT_LINES = 8 dòng gần nhất
        self.assertEqual((res["failed"], res["degraded"], res["error"], res["polish"]), ([], 0, None, None))

    def test_failed_batch_reopens_the_window_and_resends_with_the_same_context(self):
        chat = FakeChat(fail_calls={2})                            # lô 2 lỗi lần đầu, lần gửi lại thành công
        res = self.run_series(lines(70), chat, polish=False)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(70)])
        chat_web.reset_session.assert_called_once()
        self.assertEqual(len(chat.calls), 4)
        self.assertEqual(chat.calls[1][0], chat.calls[2][0])       # lần gửi lại mang đúng ngữ cảnh lô trước
        self.assertEqual(res["degraded"], 0)

    def test_two_failed_batches_in_a_row_hand_the_rest_to_another_translator(self):
        chat = FakeChat(fail_calls={2, 3, 4, 5, 6, 7})             # lô 2 và 3 hỏng cả ba lần thử
        asked: list = []

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            asked.append((len(batch), use_web))
            return [{"text": "g:" + t, "src": "zh"} for t in batch]
        res = self.run_series(lines(130), chat, translate=other)
        self.assertEqual(res["texts"][:30], ["vi:" + t for t in lines(30)])
        self.assertEqual(res["texts"][30:], ["g:" + t for t in lines(130)[30:]])
        self.assertEqual(asked, [(30, False), (30, False), (30, False), (10, False)])      # không đụng DeepSeek thêm lượt nào
        self.assertEqual((res["degraded"], res["failed"]), (100, []))
        self.assertIn("lỗi giả", res["error"])
        self.assertIsNone(res["polish"])                           # DeepSeek đã bỏ: không thử rà lại

    def test_lines_no_translator_could_translate_are_reported(self):
        chat = FakeChat(fail_calls={1, 2, 3, 4, 5, 6})

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            return [{"text": b, "src": None, "error": True} if i == 0 else {"text": "g:" + b, "src": "zh"} for i, b in enumerate(batch)]
        res = self.run_series(lines(40), chat, polish=False, translate=other)
        self.assertEqual(res["failed"], [0, 30])
        self.assertEqual(res["texts"][0], "nguon0")                # giữ nguyên văn


class PolishTest(SeriesCase):
    def test_short_lists_are_not_polished(self):
        chat = FakeChat()
        res = self.run_series(lines(30), chat)
        self.assertIsNone(res["polish"])
        self.assertEqual(chat.term_prompts, [])

    def test_disabled_by_switch(self):
        chat = FakeChat()
        self.assertIsNone(self.run_series(lines(70), chat, polish=False)["polish"])
        self.assertEqual(chat.term_prompts, [])

    def test_polished_lines_replace_drafts_and_glossary_reaches_every_chunk(self):
        chat = FakeChat(polish=lambda it: it["draft"].replace("vi:", "") if it["src"] == "nguon5" else None,
                        terms=[{"term": "Tần Thủy Hoàng", "use": "Tần Thuỷ Hoàng"}])
        res = self.run_series(lines(130), chat)
        self.assertEqual(res["texts"][5], "nguon5")                 # đã rà lại
        self.assertEqual(res["texts"][6], "vi:nguon6")             # chưa đổi thì giữ bản nháp
        self.assertEqual(res["polish"]["terms"], 1)
        self.assertEqual(res["polish"]["changed"], 1)
        self.assertEqual(res["polish"]["chunks"], 3)               # 130 dòng / 60
        polish_calls = [c for c in chat.calls if isinstance(c[1][0], dict)]
        self.assertEqual(len(polish_calls), 3)
        self.assertTrue(all("Tần Thuỷ Hoàng" in s for s, _ in polish_calls))
        self.assertNotIn("already final", polish_calls[0][0])      # đoạn đầu chưa có dòng đã rà trước nó
        self.assertIn("nguon59", polish_calls[1][0])               # đoạn sau mang dòng đã rà của đoạn trước làm ngữ cảnh

    def test_existing_glossary_is_sent_back_so_earlier_choices_win(self):
        chat = FakeChat(terms=[{"term": "A", "use": "một"}])
        self.run_series(lines(300), chat)                          # hai cửa sổ thuật ngữ (250 dòng)
        self.assertEqual(len(chat.term_prompts), 2)
        self.assertIn('"A": "một"', chat.term_prompts[1])

    def test_unsafe_rewrites_keep_the_draft(self):
        def bad(it):
            return {"nguon1": "vi:nguon1 " + "rất dài " * 10,        # dài hơn nhiều
                    "nguon2": "",                                   # rỗng
                    "nguon3": "vi:nguon3 thêm 99",                  # đổi con số
                    "nguon4": "viết lại 4"}.get(it["src"])          # hợp lệ: ngắn hơn bản nháp và giữ con số
        chat = FakeChat(polish=bad)
        res = self.run_series([f"nguon{i}" for i in range(40)] + lines(30), chat)
        t = res["texts"]
        self.assertEqual(t[1:4], ["vi:nguon1", "vi:nguon2", "vi:nguon3"])
        self.assertEqual(t[4], "viết lại 4")

    def test_digits_must_be_kept_and_longer_rewrites_are_dropped(self):
        self.assertEqual(dich_dai._accept("có 3 người", "có ba người"), "có 3 người")
        self.assertEqual(dich_dai._accept("có 3 người", "có 3 bạn"), "có 3 bạn")
        self.assertEqual(dich_dai._accept("có 3 người", "tổng cộng có 3 người"), "có 3 người")

    def test_failed_chunks_keep_drafts_and_stop_after_two_in_a_row(self):
        # 100 dòng: 4 lô nháp (lần gọi 1-4), rồi 2 đoạn rà lại; mỗi đoạn hỏng cả ba lần thử (5-7, 8-10)
        chat = FakeChat(fail_calls={5, 6, 7, 8, 9, 10})
        res = self.run_series(lines(100), chat)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(100)])
        self.assertEqual((res["polish"]["failed"], res["polish"]["stopped"]), (2, True))

    def test_cancel_stops_between_requests(self):
        chat = FakeChat()

        class Cancelled(Exception):
            pass

        def check():
            if chat.n >= 1:
                raise Cancelled()
        with mock.patch.object(dich_dai, "_translate_web", chat.web), mock.patch.object(chat_web, "reset_session"):
            with self.assertRaises(Cancelled):
                dich_dai.translate_series(lines(70), "vi", check=check)
        self.assertEqual(chat.n, 1)


if __name__ == "__main__":
    unittest.main()


class VideoContextTest(SeriesCase):
    """Phần giới thiệu video (tên, mô tả gốc) đi kèm MỌI lượt dịch, vì mỗi lượt là một cuộc trò chuyện mới của DeepSeek."""

    def run_with_video(self, texts, chat, video, polish=True):
        # giống run_series nhưng truyền `video`
        self.run_series([], chat, polish=polish)          # dựng các patch
        return dich_dai.translate_series(texts, "vi", video=video)

    def test_every_draft_and_polish_request_carries_the_video_background(self):
        from backend.services.ai.dich import video_context
        chat = FakeChat()
        video = video_context("兰州马拉松", "1500米海拔，雨中完赛")
        res = self.run_with_video(lines(70), chat, video)
        self.assertIsNone(res["error"])
        self.assertGreaterEqual(len(chat.calls), 3)                                 # hai lô nháp + ít nhất một đoạn rà lại
        for system, _items in chat.calls:
            self.assertIn("兰州马拉松", system)

    def test_without_video_nothing_is_added(self):
        chat = FakeChat()
        self.run_series(lines(40), chat, polish=False)
        self.assertTrue(all("Background of the video" not in s for s, _ in chat.calls))

    def test_video_context_is_trimmed_and_empty_gives_none(self):
        from backend.services.ai.dich import VIDEO_CONTEXT_MAX, video_context
        self.assertIsNone(video_context("", None))
        long = video_context("T", "x" * 5000)
        self.assertLessEqual(len(long), VIDEO_CONTEXT_MAX + 40)
        self.assertIn("title: T.", long)

    def test_instruction_includes_background_for_the_short_path_too(self):
        from backend.services.ai import dich
        self.assertIn("Background of the video", dich._ai_instruction("vi", None, None, "title: abc"))
        self.assertNotIn("Background of the video", dich._ai_instruction("vi", None, None))
