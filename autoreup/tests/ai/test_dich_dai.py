"""Dịch lời thoại dài bằng ChatGPT (09/11/2026, thay DeepSeek): dịch nháp có ngữ cảnh, thử lại khi lỗi, rơi sang trình dịch khác khi lỗi
liên tiếp, rà lại cho nhất quán."""

import unittest
from unittest import mock

from backend.ai.services import chat_web, chatgpt_web, dich, dich_dai


def lines(n: int) -> list:
    return [f"nguon{i}" for i in range(n)]


class FakeChat:
    """Thay `_translate_chatgpt` và `chatgpt_web.ask`: ghi lại từng lần hỏi, lỗi theo kịch bản."""

    def __init__(self, fail_calls=(), polish=None, terms=None):
        self.calls: list = []                  # (system, items) của mọi lần dịch/rà lại
        self.fail_calls = set(fail_calls)      # số thứ tự lần gọi (từ 1) bị lỗi
        self.polish = polish or (lambda it: None)   # item -> chữ rà lại, None = giữ nguyên bản nháp
        self.terms = terms or []
        self.term_prompts: list = []
        self.timeouts: list = []               # `timeout` của từng lần dịch/rà lại (None = dịch nháp, dùng mặc định)
        self.ask_timeouts: list = []           # `timeout` của từng lần gom thuật ngữ
        self.n = 0

    def web(self, items, target, genre=None, note=None, system=None, timeout=None, danh_so=False, bo_sung=True):
        self.timeouts.append(timeout)
        self.n += 1
        self.calls.append((system, items))
        if self.n in self.fail_calls:
            raise chatgpt_web.ChatGPTWebError("lỗi giả")
        if items and isinstance(items[0], dict):                    # bước rà lại
            return [{"text": self.polish(it) or it["draft"], "src": "vi"} for it in items]
        return [{"text": "vi:" + t, "src": "zh"} for t in items]    # bước dịch nháp

    def ask(self, prompt, done, timeout=240, url=""):
        """Thay `chatgpt_web.ask` (dùng cho bước gom thuật ngữ): trả (chữ, link), như hàm thật."""
        self.term_prompts.append(prompt)
        self.ask_timeouts.append(timeout)
        return "```json\n" + __import__("json").dumps(self.terms) + "\n```", ""


class SeriesCase(unittest.TestCase):
    BATCH = 30      # các test cũ tính theo lô 30 dòng; cỡ lô thật (500, 14/11/2026) được kiểm riêng ở BigBatchTest

    def run_series(self, texts, chat, polish=True, translate=None, enabled=True, nho=None, check=None, on_stable=None, deepseek=None):
        """`deepseek`: hàm thay `_translate_web` (DeepSeek bật); không truyền thì DeepSeek tắt."""
        self.quen = mock.Mock()                # bỏ cuộc trò chuyện đang dùng lại (không ghi vào data/ thật)
        patches = [
            mock.patch.object(dich_dai, "BATCH", self.BATCH),
            mock.patch.object(chatgpt_web, "quen_cuoc_van_ban", self.quen),
            mock.patch.object(dich_dai, "_translate_chatgpt", chat.web),
            mock.patch.object(chatgpt_web, "ask", chat.ask),
            mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=enabled),
            mock.patch.object(chat_web, "enabled", return_value=deepseek is not None),     # mặc định không để DeepSeek thật trên máy chen vào
            mock.patch.object(dich_dai, "RETRY_PAUSE", 0),
            mock.patch.object(dich_dai, "POLISH_ENABLED", polish),
        ]
        if deepseek is not None:
            patches.append(mock.patch.object(dich_dai, "_translate_web", deepseek))
        if translate:
            patches.append(mock.patch.object(dich_dai, "translate_texts", translate))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return dich_dai.translate_series(texts, "vi", nho=nho, **({"check": check} if check else {}), **({"on_stable": on_stable} if on_stable else {}))


class OnDinhTest(SeriesCase):
    """B2 của docs/memory/toi-uu-quy-trinh.md: `on_stable(dòng đầu, các dòng)` chỉ báo các dòng CHẮC CHẮN là bản cuối, để đọc giọng sớm mà không phí."""

    def _thu(self, texts, chat, **kw):
        co = []
        res = self.run_series(texts, chat, on_stable=lambda lo, dong: co.append((lo, list(dong), len(chat.calls))), **kw)
        return res, co

    def test_without_polish_every_draft_batch_is_stable_as_soon_as_it_is_translated(self):
        chat = FakeChat()
        res, co = self._thu(lines(70), chat, polish=False)
        self.assertEqual([(lo, len(d)) for lo, d, _ in co], [(0, 30), (30, 30), (60, 10)])
        self.assertEqual([t for _, d, _ in co for t in d], res["texts"])
        self.assertEqual([n for _, _, n in co], [1, 2, 3], "mỗi lô được báo NGAY sau khi dịch, không đợi cả danh sách")

    def test_with_polish_drafts_are_not_stable_only_polished_chunks_are(self):
        chat = FakeChat(polish=lambda it: it["draft"].replace("vi:", "") if it["src"] == "nguon5" else None)
        res, co = self._thu(lines(130), chat)
        self.assertEqual([(lo, len(d)) for lo, d, _ in co], [(0, 60), (60, 60), (120, 10)])          # theo đoạn rà lại 60 dòng, không theo lô dịch nháp 30 dòng
        self.assertEqual(co[0][1][5], "nguon5", "báo bản ĐÃ RÀ LẠI chứ không phải bản nháp (nháp là 'vi:nguon5')")
        self.assertEqual([t for _, d, _ in co for t in d], res["texts"])
        self.assertTrue(all(n >= 5 for _, _, n in co), "không báo gì trước khi dịch nháp xong và bắt đầu rà lại (5 lô nháp)")

    def test_a_short_list_that_is_never_polished_reports_drafts(self):
        res, co = self._thu(lines(30), FakeChat())
        self.assertEqual([(lo, len(d)) for lo, d, _ in co], [(0, 30)])

    def test_when_the_chat_page_is_not_ready_nothing_will_be_polished_so_drafts_are_stable(self):
        chat = FakeChat()

        def api_key(batch, target, genre=None, note=None, report=None, use_web=True):      # trang chat chưa sẵn sàng: AI qua API key dịch thay
            return [{"text": "k:" + t, "src": "zh"} for t in batch]
        res, co = self._thu(lines(70), chat, enabled=False, translate=api_key)
        self.assertEqual([(lo, len(d)) for lo, d, _ in co], [(0, 30), (30, 30), (60, 10)])

    def test_a_chunk_whose_polish_failed_keeps_its_draft_and_is_reported(self):
        chat = FakeChat(fail_calls={6, 7})                           # 130 dòng = 5 lô nháp (gọi 1 đến 5); gọi 6 là đoạn rà lại ĐẦU TIÊN, gọi 7 là lần thử lại DUY NHẤT của nó: hỏng cả hai nên đoạn đó lỗi
        res, co = self._thu(lines(130), chat)
        self.assertEqual(res["polish"]["failed"], 1)
        self.assertEqual([(lo, len(d)) for lo, d, _ in co], [(0, 60), (60, 60), (120, 10)], "đoạn lỗi vẫn được báo (giữ bản nháp), các đoạn sau vẫn báo bản đã rà")
        self.assertEqual(co[0][1], ["vi:" + t for t in lines(60)], "đoạn rà lại lỗi giữ bản nháp, tức bản nháp là bản cuối")
        self.assertEqual([t for _, d, _ in co for t in d], res["texts"])

    def test_batches_with_untranslatable_lines_are_not_reported(self):
        chat = FakeChat(fail_calls={1, 2, 3, 4, 5, 6})

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            return [{"text": b, "src": None, "error": True} if i == 0 else {"text": "g:" + b, "src": "zh"} for i, b in enumerate(batch)]
        res, co = self._thu(lines(40), chat, polish=False, translate=other)
        self.assertEqual(res["failed"], [0, 30])
        self.assertEqual(co, [], "lô có dòng giữ nguyên văn thì không đọc giọng chữ gốc")

    def test_a_resumed_draft_reports_the_lines_already_translated(self):
        luu = KhoLuuTam({"drafts": ["vi:" + t for t in lines(30)], "polish": None})
        chat = FakeChat()
        res, co = self._thu(lines(70), chat, polish=False, nho=luu.nho)
        self.assertEqual(co[0][:2], (0, ["vi:" + t for t in lines(30)]))
        self.assertEqual([(lo, len(d)) for lo, d, _ in co], [(0, 30), (30, 30), (60, 10)])

    def test_a_failing_receiver_never_breaks_the_translation(self):
        def hong(lo, dong):
            raise RuntimeError("bộ đọc hỏng")
        res = self.run_series(lines(70), FakeChat(), polish=False, on_stable=hong)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(70)])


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

    def test_failed_batch_is_retried_with_the_same_context(self):
        # ChatGPT dùng lại cuộc trò chuyện gần nhất; lô lỗi KHÔNG bỏ cuộc (13/11/2026: trước đây bỏ cuộc nên mỗi lần thử lại đẻ ra một chat mới, bị coi là spam)
        chat = FakeChat(fail_calls={2})                            # lô 2 lỗi lần đầu, lần gửi lại thành công
        res = self.run_series(lines(70), chat, polish=False)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(70)])
        self.assertEqual(len(chat.calls), 4)
        self.quen.assert_not_called()                              # gửi lại vẫn vào cuộc cũ: không bỏ cuộc, không mở chat mới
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
        self.assertEqual(asked, [(30, False), (30, False), (30, False), (10, False)])      # không đụng ChatGPT thêm lượt nào
        self.assertEqual((res["degraded"], res["failed"]), (100, []))
        self.assertIn("lỗi giả", res["error"])
        self.assertIsNone(res["polish"])                           # ChatGPT đã bỏ: không thử rà lại

    def test_lines_no_translator_could_translate_are_reported(self):
        chat = FakeChat(fail_calls={1, 2, 3, 4, 5, 6})

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            return [{"text": b, "src": None, "error": True} if i == 0 else {"text": "g:" + b, "src": "zh"} for i, b in enumerate(batch)]
        res = self.run_series(lines(40), chat, polish=False, translate=other)
        self.assertEqual(res["failed"], [0, 30])
        self.assertEqual(res["texts"][0], "nguon0")                # giữ nguyên văn


class BigBatchTest(SeriesCase):
    """14/11/2026 (người dùng: gửi nhiều lượt cùng kiểu quá thì bị coi là spam): mỗi lô dịch nháp 500 dòng; lô to lỗi thì chia đôi chứ không bỏ sang Google."""
    BATCH = 500

    def test_default_batch_is_500_lines(self):
        self.assertEqual(dich_dai.TRANSLATE_BATCH, 500)

    def test_1200_lines_take_three_requests(self):
        chat = FakeChat()
        res = self.run_series(lines(1200), chat, polish=False)
        self.assertEqual([len(items) for _, items in chat.calls], [500, 500, 200])
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(1200)])
        self.assertIn("CONTEXT ONLY", chat.calls[1][0])            # lô sau vẫn mang ngữ cảnh 8 dòng cuối của lô trước

    def test_a_failed_big_batch_is_halved_instead_of_going_to_another_translator(self):
        def qua_to(items):
            return len(items) > 150                                # giả lập trang chat cụt câu trả lời khi lô quá to
        chat = FakeChat()
        goc = chat.web

        def web(items, target, genre=None, note=None, system=None, timeout=None, danh_so=False, bo_sung=True):
            if qua_to(items):
                chat.calls.append((system, items))
                raise chatgpt_web.ChatGPTWebError("kết quả sai định dạng")
            return goc(items, target, genre, note, system, timeout)
        chat.web = web
        asked: list = []

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            asked.append(len(batch))
            return [{"text": "g:" + t, "src": "zh"} for t in batch]
        res = self.run_series(lines(600), chat, polish=False, translate=other)
        self.assertEqual(asked, [], "lô to lỗi thì thu nhỏ lô, không đẩy sang Google")
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(600)])
        self.assertEqual((res["failed"], res["degraded"], res["error"]), ([], 0, None))
        sizes = [len(items) for _, items in chat.calls]
        self.assertEqual(sizes[:3], [500, 250, 125], "mỗi lần lỗi chỉ hỏi MỘT lần rồi chia đôi, không hỏi lại nguyên cỡ")
        self.assertTrue(all(s <= 125 for s in sizes[3:]), "đã thu nhỏ thì giữ cỡ nhỏ cho phần còn lại")
        self.assertEqual(sum(sizes[2:]), 600, "mọi dòng được dịch đúng một lần sau lần chia đôi")

    def test_draft_prompt_asks_for_numbered_translations_not_objects(self):
        # 17/11/2026: lô 500 dòng kiểu {text, src} dài ~27.700 ký tự, cả ChatGPT lẫn DeepSeek đều hỏng; dịch nháp chỉ dùng `text`.
        # Cùng ngày (lỗi AI web #32 đến #37): mảng chuỗi khớp theo vị trí vẫn lệch 1 dòng ở cả lô 60 dòng, nên mỗi dòng mang số và đọc lại theo số.
        s = dich_dai._draft_system("vi", None, None, [])
        self.assertIn("[line number, translation] pairs", s)
        self.assertNotIn('"src"', s)
        self.assertIn("Never merge two lines", s)
        self.assertEqual(dich._parse_ai('["một", "hai"]', ["a", "b"]), [{"text": "một", "src": None}, {"text": "hai", "src": None}])
        self.assertIn('"src"', dich._ai_instruction("vi"), "các đường dịch khác vẫn đòi {text, src}")
        self.assertNotIn("line number", dich._ai_instruction("vi", phu_de=True), "chỉ dịch dài mới đánh số")

    def test_a_failed_big_chatgpt_batch_is_halved_without_sending_it_whole_to_deepseek(self):
        chat = FakeChat()
        goc = chat.web

        def web(items, target, genre=None, note=None, system=None, timeout=None, danh_so=False, bo_sung=True):
            if len(items) > 150:
                chat.calls.append((system, items))
                raise chatgpt_web.ChatGPTWebError("ChatGPT trả về kết quả sai định dạng (mảng JSON: 498/500 phần tử)")
            return goc(items, target, genre, note, system, timeout)
        chat.web = web
        ds: list = []

        def deepseek(items, target, genre=None, note=None, system=None, video=None, timeout=None, danh_so=False, bo_sung=True):
            ds.append(len(items))
            return [{"text": "ds:" + t, "src": None} for t in items]
        res = self.run_series(lines(600), chat, polish=False, deepseek=deepseek)
        self.assertEqual(ds, [], "lô 500/250 hỏng ở ChatGPT thì chia đôi luôn, không tốn thêm một lượt DeepSeek cho cả lô to")
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(600)])

    def test_deepseek_still_backs_up_chatgpt_once_batches_are_small(self):
        chat = FakeChat(fail_calls=set(range(1, 60)))             # ChatGPT hỏng hoàn toàn
        ds: list = []

        def deepseek(items, target, genre=None, note=None, system=None, video=None, timeout=None, danh_so=False, bo_sung=True):
            ds.append(len(items))
            return [{"text": "ds:" + t, "src": None} for t in items]
        res = self.run_series(lines(300), chat, polish=False, deepseek=deepseek)
        self.assertTrue(ds and all(s <= dich_dai.BATCH_TOI_THIEU for s in ds), ds)
        self.assertEqual(res["texts"], ["ds:" + t for t in lines(300)])
        self.assertEqual(res["degraded"], 0)

    def test_halving_stops_at_the_minimum_size_then_the_old_rules_apply(self):
        chat = FakeChat(fail_calls=set(range(1, 40)))              # trang chat hỏng hoàn toàn
        asked: list = []

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            asked.append(len(batch))
            return [{"text": "g:" + t, "src": "zh"} for t in batch]
        res = self.run_series(lines(300), chat, polish=False, translate=other)
        sizes = [len(items) for _, items in chat.calls]
        self.assertEqual(sizes[:3], [300, 150, 75], "chia đôi cho tới sát mức tối thiểu")
        self.assertEqual(min(sizes), 60)
        self.assertEqual(res["texts"], ["g:" + t for t in lines(300)], "hỏng mãi thì cuối cùng vẫn có bản dịch của trình dịch khác")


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
        # 100 dòng: 4 lô nháp (lần gọi 1-4), rồi 2 đoạn rà lại; rà lại là bước tuỳ chọn nên KHÔNG thử lại (mỗi đoạn hỏng ngay lần đầu: 5, 6)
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
        with mock.patch.object(dich_dai, "_translate_chatgpt", chat.web), mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(dich_dai, "BATCH", 30):
            with self.assertRaises(Cancelled):
                dich_dai.translate_series(lines(70), "vi", check=check)
        self.assertEqual(chat.n, 1)


class KhoLuuTam:
    """Thay chỗ lưu của Kho: ghi lại mọi lần `ghi`, `doc` trả bản lưu mới nhất (giống `kho.get/save_partial_translation`)."""

    def __init__(self, luu=None):
        self.luu = luu                                   # {"drafts": [...], "polish": {...} | None} hoặc None
        self.lan_ghi: list = []                          # (số dòng nháp, polish) của mỗi lần ghi

    def doc(self):
        return self.luu

    def ghi(self, drafts, polish=None):
        self.luu = {"drafts": list(drafts), "polish": polish}
        self.lan_ghi.append((len(drafts), polish))

    @property
    def nho(self) -> dict:
        return {"doc": self.doc, "ghi": self.ghi}


class LamDenDauLuuDenDoTest(SeriesCase):
    """Làm đến đâu lưu đến đó: bản dịch nháp lưu sau MỖI lô, rà lại lưu sau bảng thuật ngữ và MỖI đoạn; chạy lại thì dịch tiếp, không làm lại từ đầu."""

    def test_draft_is_saved_after_every_batch_and_a_rerun_continues_from_there(self):
        kho = KhoLuuTam()
        chat = FakeChat()
        daily = {"n": 0}

        class Stop(Exception):
            pass

        def check():                                     # giả lập bị cắt ngang (khởi động lại, huỷ) sau khi 2 lô đã xong
            daily["n"] += 1
            if chat.n >= 2 and daily["n"] > 2:
                raise Stop()
        with self.assertRaises(Stop):
            self.run_series(lines(70), chat, polish=False, nho=kho.nho, check=check)
        self.assertEqual([n for n, _ in kho.lan_ghi], [30, 60])                              # mỗi lô xong là lưu ngay
        self.assertEqual(kho.luu["drafts"], ["vi:" + t for t in lines(60)])
        chat2 = FakeChat()
        res = self.run_series(lines(70), chat2, polish=False, nho=kho.nho)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(70)])                      # đủ và đúng thứ tự
        self.assertEqual(len(chat2.calls), 1)                                                # chỉ dịch tiếp 10 dòng cuối, không dịch lại 60 dòng
        self.assertEqual(chat2.calls[0][1], lines(70)[60:])
        self.assertIn("vi:nguon59", chat2.calls[0][0])                                       # ngữ cảnh lấy từ phần đã lưu
        self.assertEqual(kho.lan_ghi[-1][0], 70)

    def test_a_batch_that_fell_back_to_another_translator_is_never_saved(self):
        kho = KhoLuuTam()
        chat = FakeChat(fail_calls={2, 3, 4, 5, 6, 7})                                       # lô 2 và 3 hỏng, phần còn lại rơi sang trình dịch khác

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            return [{"text": "g:" + t, "src": "zh"} for t in batch]
        self.run_series(lines(130), chat, translate=other, nho=kho.nho)
        self.assertEqual([n for n, _ in kho.lan_ghi], [30])                                  # chỉ lô 1 (do ChatGPT) được lưu; bản kém của Google thì không
        self.assertEqual(kho.luu["drafts"], ["vi:" + t for t in lines(30)])

    def test_polish_progress_is_saved_and_a_rerun_does_not_ask_chatgpt_again(self):
        kho = KhoLuuTam()
        chat = FakeChat(terms=[{"term": "A", "use": "một"}], polish=lambda it: "R:" + it["draft"])
        res = self.run_series(lines(130), chat, nho=kho.nho)
        self.assertEqual(res["polish"]["chunks"], 3)
        polish_luu = [p for _, p in kho.lan_ghi if p]
        self.assertEqual([bool(p["glossary_done"]) for p in polish_luu], [True, True, True, True])       # xong bảng thuật ngữ rồi 3 đoạn: bốn lần lưu
        self.assertEqual(sorted(kho.luu["polish"]["chunks"]), ["0", "120", "60"])
        # chạy lại với bản đã lưu (cắt ngang sau đoạn đầu): chỉ rà tiếp hai đoạn còn lại, không gom thuật ngữ lần nữa
        con_lai = {"drafts": kho.luu["drafts"], "polish": {**kho.luu["polish"], "chunks": {"0": kho.luu["polish"]["chunks"]["0"]}}}
        chat2 = FakeChat(terms=[{"term": "A", "use": "một"}], polish=lambda it: "R:" + it["draft"])
        res2 = self.run_series(lines(130), chat2, nho=KhoLuuTam(con_lai).nho)
        self.assertEqual(chat2.term_prompts, [])                                             # bảng thuật ngữ dùng lại
        self.assertEqual(len([c for c in chat2.calls if isinstance(c[1][0], dict)]), 2)      # chỉ hai đoạn chưa rà
        self.assertEqual(len(chat2.calls), 2)                                                # và không dịch nháp lại dòng nào
        self.assertEqual(res2["texts"], res["texts"])
        self.assertEqual(res2["polish"]["changed"], res["polish"]["changed"])

    def test_polish_state_is_not_saved_when_the_draft_was_not_clean(self):
        kho = KhoLuuTam()
        chat = FakeChat(fail_calls={2})                                                      # một lô ChatGPT lỗi lần đầu rồi thành công: bản nháp vẫn sạch
        self.run_series(lines(70), chat, nho=kho.nho)
        self.assertTrue(any(p for _, p in kho.lan_ghi))                                      # bản nháp sạch thì có lưu trạng thái rà lại
        kho2 = KhoLuuTam()
        chat2 = FakeChat(fail_calls={2, 3, 4})                                               # lô 2 hỏng cả ba lần: rơi sang trình dịch khác, bản nháp KHÔNG sạch

        def other(batch, target, genre=None, note=None, report=None, use_web=True):
            return [{"text": "g:" + t, "src": "zh"} for t in batch]
        self.run_series(lines(70), chat2, translate=other, nho=kho2.nho)
        self.assertFalse(any(p for _, p in kho2.lan_ghi))

    def test_polish_waits_a_bounded_time_and_retries_only_once(self):
        chat = FakeChat(fail_calls={5, 6})                                                   # đoạn rà lại đầu hỏng cả lần đầu lẫn lần thử lại (13/11/2026: pending không bị bỏ qua ngay)
        self.run_series(lines(100), chat)
        self.assertEqual(chat.ask_timeouts, [dich_dai.POLISH_ASK_TIMEOUT])                  # gom thuật ngữ chờ tối đa POLISH_ASK_TIMEOUT giây
        polish_timeouts = chat.timeouts[4:]
        self.assertEqual(dich_dai.POLISH_RETRIES, 1)
        self.assertEqual(polish_timeouts, [dich_dai.POLISH_ASK_TIMEOUT] * 3)                 # đoạn 1: lần đầu + MỘT lần thử lại, đoạn 2: một lần; cùng giới hạn chờ
        self.assertTrue(all(t is None for t in chat.timeouts[:4]))                           # dịch nháp (bắt buộc) vẫn dùng thời gian chờ mặc định

    def test_polish_gives_up_when_it_runs_past_its_budget(self):
        chat = FakeChat()
        with mock.patch.object(dich_dai, "POLISH_BUDGET", -1):
            res = self.run_series(lines(100), chat)
        self.assertTrue(res["polish"]["stopped"])
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(100)])                      # giữ nguyên bản nháp
        self.assertEqual(chat.term_prompts, [])

    def test_retry_is_shown_on_the_progress_line(self):
        chat = FakeChat(fail_calls={1})
        shown: list = []
        with mock.patch.object(chatgpt_web, "quen_cuoc_van_ban"), mock.patch.object(dich_dai, "_translate_chatgpt", chat.web), \
                mock.patch.object(dich_dai, "RETRY_PAUSE", 0), mock.patch.object(dich_dai, "POLISH_ENABLED", False), \
                mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True):
            dich_dai.translate_series(lines(40), "vi", progress=lambda t, f: shown.append(t))
        self.assertTrue(any("đang thử lại lần 2/3" in t for t in shown), shown)
        self.assertFalse(any("đã chờ" in t for t in shown), "lần hỏng ngay lập tức thì không ghi số giây chờ")

    def test_retry_line_says_how_long_the_failed_attempt_waited(self):
        """C1: một lần chờ dài không nói được là trang chat treo hay chỉ chậm; ghi số giây của lần hỏng để lần chạy sau còn có số liệu mà quyết định thời hạn chờ."""
        dong_ho = iter([100.0, 100.0 + 136.4, 500.0, 500.2, 700.0, 700.0])           # monotonic: bắt đầu/kết thúc từng lần hỏi
        shown: list = []

        def loi():
            raise chat_web.WebChatError("không phản hồi")
        with mock.patch.object(dich_dai.time, "monotonic", lambda: next(dong_ho)), mock.patch.object(dich_dai.time, "sleep"), \
                mock.patch.object(dich_dai, "RETRY_PAUSE", 0):
            with self.assertRaises(chat_web.WebChatError):
                dich_dai._retrying(loi, lambda: None, reset=lambda: None, tien_do=shown.append, retries=2)
        self.assertEqual(shown, ["trang chat chưa phản hồi (đã chờ 136 giây), đang thử lại lần 2/3...",
                                 "trang chat chưa phản hồi, đang thử lại lần 3/3..."])      # lần 2 chỉ chờ 0,2 giây: không ghi


class RetryingTest(unittest.TestCase):
    """`_retrying` dùng chung với `hieu_dinh.py` (vẫn ở DeepSeek): mặc định `reset` đóng cửa sổ DeepSeek; đường ChatGPT trong file này
    tự truyền `reset=lambda: None` (không có phiên nào để đóng) qua `_retrying_chatgpt`."""

    def test_default_reset_closes_the_deepseek_window_for_callers_like_hieu_dinh(self):
        calls = []
        with mock.patch.object(chat_web, "reset_session", lambda: calls.append(1)), \
                mock.patch.object(dich_dai, "RETRY_PAUSE", 0):
            n = {"i": 0}

            def call():
                n["i"] += 1
                if n["i"] == 1:
                    raise chat_web.WebChatError("lỗi")
                return "ok"
            self.assertEqual(dich_dai._retrying(call, lambda: None), "ok")
        self.assertEqual(calls, [1])

    def test_chatgpt_path_never_calls_deepseek_reset(self):
        with mock.patch.object(chat_web, "reset_session") as reset, \
                mock.patch.object(dich_dai, "RETRY_PAUSE", 0):
            n = {"i": 0}

            def call():
                n["i"] += 1
                if n["i"] == 1:
                    raise chatgpt_web.ChatGPTWebError("lỗi")
                return "ok"
            self.assertEqual(dich_dai._retrying_chatgpt(call, lambda: None), "ok")
        reset.assert_not_called()


class QuyTacPhuDeTest(SeriesCase):
    """16/11/2026 (người dùng gửi prompt biên tập phụ đề kèm hai bản dịch: "bản sau khi đã biên tập lại hay hơn"): mọi lời nhờ dịch LỜI THOẠI sang tiếng Việt
    mang quy tắc biên tập phụ đề; dịch tên/mô tả hay ngôn ngữ khác thì không."""

    def test_every_draft_and_polish_request_carries_the_subtitle_rules(self):
        from backend.ai.services.dich import QUY_TAC_PHU_DE_VI
        chat = FakeChat()
        self.run_series(lines(70), chat)                       # không có ngữ cảnh video: vẫn là lời thoại
        self.assertGreaterEqual(len(chat.calls), 3)            # hai lô nháp + ít nhất một đoạn rà lại
        for system, _items in chat.calls:
            self.assertIn(QUY_TAC_PHU_DE_VI, system)
            self.assertIn("đại từ xưng hô", system)
            self.assertIn("tệ", system)                         # quy tắc đổi tiền vẫn còn

    def test_short_path_uses_the_rules_only_for_subtitle_lines_in_vietnamese(self):
        from backend.ai.services import dich
        self.assertIn(dich.QUY_TAC_PHU_DE_VI, dich._ai_instruction("vi", None, None, "title: abc"))      # dịch từng lô có ngữ cảnh video = lời thoại
        self.assertIn(dich.QUY_TAC_PHU_DE_VI, dich._ai_instruction("vi", None, None, phu_de=True))
        self.assertNotIn(dich.QUY_TAC_PHU_DE_VI, dich._ai_instruction("vi", None, None))               # tên kênh, tiêu đề: giữ lời dặn cũ
        self.assertIn("social media", dich._ai_instruction("vi", None, None))
        self.assertNotIn(dich.QUY_TAC_PHU_DE_VI, dich._ai_instruction("en", None, None, "title: abc"))
        self.assertIn("same length as the input", dich._ai_instruction("vi", None, None, phu_de=True))  # định dạng trả lời do code giữ

    def test_without_ra_soat_only_draft_requests_are_sent(self):
        chat = FakeChat()
        self.run_series([], chat)                               # dựng các patch (rà lại BẬT)
        res = dich_dai.translate_series(lines(130), "vi", ra_soat=False)
        self.assertIsNone(res["polish"])
        self.assertEqual(chat.term_prompts, [])                 # không gom thuật ngữ
        self.assertTrue(all(not isinstance(items[0], dict) for _, items in chat.calls))      # không có lượt rà lại
        self.assertEqual(sum(len(items) for _, items in chat.calls), 130)
        stable: list = []
        dich_dai.translate_series(lines(70), "vi", ra_soat=False, on_stable=lambda lo, ds: stable.append(lo))
        self.assertEqual(stable, [0, 30, 60])                   # không rà lại thì bản nháp là bản cuối: báo ổn định ngay từng lô


class ChatGPTDanhSo:
    """Thay `chatgpt_web.ask` ở mức TRANG CHAT (không thay `_translate_chatgpt`): đọc lời nhờ đánh số thật, trả [số, bản dịch]. `bo(lần hỏi, dòng gửi đi)` = dòng AI bỏ
    sót (gộp chữ vào dòng trước, như phụ đề cắt giữa câu). Như hàm thật: câu trả lời mà `done` chưa nhận thì lỗi "sai định dạng". Gom thuật ngữ trả bảng rỗng."""

    def __init__(self, bo=lambda lan, dong: False):
        self.bo = bo
        self.hoi: list = []                    # (lời dặn, các dòng đã gửi) của từng lần hỏi dịch / rà lại
        self.urls: list = []
        self.thuat_ngu: list = []              # lời nhờ gom thuật ngữ

    def ask(self, prompt, done, timeout=300, url=""):
        self.urls.append(url)
        if "\n\nJSON array to translate:\n" not in prompt:
            self.thuat_ngu.append(prompt)
            return "```json\n[]\n```", "https://chatgpt.com/c/x"
        system, payload = prompt.split("\n\nJSON array to translate:\n", 1)
        dong = __import__("json").loads(payload)
        lan = len(self.hoi) + 1
        self.hoi.append((system, dong))
        out: list = []
        for d in dong:
            if self.bo(lan, d):
                if out:
                    out[-1][1] += " + " + d[1]
                continue
            out.append([d[0], d[2].replace("vi:", "ra:") if len(d) == 3 else "vi:" + d[1]])
        answer = "JSON\n" + __import__("json").dumps(out, ensure_ascii=False)
        if not done(answer):
            raise chatgpt_web.ChatGPTWebError("ChatGPT trả về kết quả sai định dạng (giả)")
        return answer, "https://chatgpt.com/c/x"


class DanhSoDongTest(unittest.TestCase):
    """Lỗi AI web #32 đến #37 (17/11/2026): lô dịch nháp gửi mảng chuỗi khớp theo vị trí, ChatGPT gộp/tách dòng (249/250, 61/60, 59/60) nên cả lô bị vứt sau 60 giây chờ
    và chia đôi tới 60 dòng vẫn hỏng. Nay mỗi dòng mang số, đọc lại theo số; dòng sót được hỏi lại riêng."""

    def chay(self, texts, chat, polish=False):
        for p in (mock.patch.object(dich_dai, "BATCH", 30), mock.patch.object(chatgpt_web, "ask", chat.ask),
                  mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(chatgpt_web, "quen_cuoc_van_ban"),
                  mock.patch.object(chat_web, "enabled", return_value=False), mock.patch.object(dich_dai, "RETRY_PAUSE", 0),
                  mock.patch.object(dich_dai, "POLISH_ENABLED", polish)):
            p.start()
            self.addCleanup(p.stop)
        return dich_dai.translate_series(texts, "vi")

    def test_draft_lines_are_sent_with_numbers_and_read_back_by_number(self):
        chat = ChatGPTDanhSo()
        res = self.chay(lines(40), chat)
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(40)])
        self.assertEqual(chat.hoi[0][1][:2], [[1, "nguon0"], [2, "nguon1"]])
        self.assertEqual(chat.hoi[1][1][0], [1, "nguon30"], "mỗi lô đánh số lại từ 1")
        self.assertIn("[line number, translation] pairs", chat.hoi[0][0])
        self.assertTrue(all(u == chatgpt_web.CUOC_VAN_BAN for u in chat.urls), "vẫn dùng lại cuộc trò chuyện văn bản")

    def test_a_line_merged_into_its_neighbour_is_asked_again_alone_not_the_whole_batch(self):
        chat = ChatGPTDanhSo(bo=lambda lan, d: lan == 1 and d[0] == 7)
        res = self.chay(lines(30), chat)
        self.assertEqual(len(chat.hoi), 2, "một lần hỏi cả lô + một lần hỏi riêng dòng bị sót, không gửi lại cả lô")
        self.assertEqual(chat.hoi[1][1], [[7, "nguon6"]], "chỉ hỏi lại đúng dòng sót, giữ đúng số của nó")
        self.assertIn("vi:nguon5 + nguon6", chat.hoi[1][0], "kèm bản dịch dòng liền trước làm ngữ cảnh")
        self.assertEqual(res["texts"][6], "vi:nguon6")
        self.assertEqual(res["texts"][5], "vi:nguon5 + nguon6")
        self.assertEqual((res["failed"], res["degraded"], res["error"]), ([], 0, None))

    def test_a_line_still_missing_after_asking_again_fails_the_batch_which_is_retried(self):
        chat = ChatGPTDanhSo(bo=lambda lan, d: lan in (1, 2) and d[0] == 7)
        res = self.chay(lines(30), chat)
        self.assertEqual(len(chat.hoi), 3, "hỏi lô, hỏi lại dòng sót (vẫn sót) rồi lô bị tính lỗi và gửi lại nguyên lô")
        self.assertEqual(res["texts"], ["vi:" + t for t in lines(30)])

    def test_polish_keeps_the_draft_of_a_line_it_left_out_without_asking_again(self):
        chat = ChatGPTDanhSo(bo=lambda lan, d: len(d) == 3 and d[0] == 4)
        res = self.chay(lines(70), chat, polish=True)
        ra = [h for h in chat.hoi if len(h[1][0]) == 3]
        self.assertEqual(len(ra), 2, "hai đoạn rà lại (60 + 10 dòng), không hỏi lại dòng sót")
        self.assertEqual(ra[0][1][0], [1, "nguon0", "vi:nguon0"], "rà lại gửi [số, nguồn, bản nháp]")
        self.assertEqual(res["texts"][3], "vi:nguon3", "dòng AI bỏ sót khi rà lại giữ bản nháp")
        self.assertEqual(res["texts"][2], "vi:nguon2", "dòng bị gộp thêm chữ của dòng sau dài hơn bản nháp nên `_accept` cũng giữ bản nháp")
        self.assertEqual(res["texts"][1], "ra:nguon1")
        self.assertEqual(res["polish"]["failed"], 0)

    def test_glossary_payload_is_compact_pairs(self):
        # Lỗi AI web #38: lời nhờ gom thuật ngữ 17.215 ký tự thành thẻ "Văn bản đã dán" và nút Gửi tắt 60 giây; cặp [nguồn, bản nháp] ngắn hơn {"src", "draft"}
        chat = ChatGPTDanhSo()
        self.chay(lines(70), chat, polish=True)
        self.assertIn('[["nguon0", "vi:nguon0"], ["nguon1", "vi:nguon1"]', chat.thuat_ngu[0])
        self.assertNotIn('"draft"', chat.thuat_ngu[0])


class DocDanhSoTest(unittest.TestCase):
    def test_reads_pairs_objects_and_falls_back_to_position(self):
        so = [1, 2, 3]
        self.assertEqual(dich.doc_danh_so([[1, "a"], [2, "b"], [3, "c"]], so), {1: "a", 2: "b", 3: "c"})
        self.assertEqual(dich.doc_danh_so([["2", "b"], [1, "a"]], so), {1: "a", 2: "b"}, "số dạng chuỗi, thứ tự lộn vẫn đọc theo số")
        self.assertEqual(dich.doc_danh_so([[1, "nguồn", "a"]], so), {1: "a"}, "AI chép lại cả dòng nguồn: lấy phần tử cuối")
        self.assertEqual(dich.doc_danh_so([{"n": 1, "text": "a"}, {"2": "b"}], so), {1: "a", 2: "b"})
        self.assertEqual(dich.doc_danh_so(["a", "b", "c"], so), {1: "a", 2: "b", 3: "c"}, "bỏ đánh số mà đủ dòng thì nhận theo vị trí")
        self.assertEqual(dich.doc_danh_so(["a", "b"], so), {}, "bỏ đánh số mà thiếu dòng thì không đoán")
        self.assertEqual(dich.doc_danh_so([[1, "a"], [1, "x"], [9, "y"], [True, "z"]], so), {1: "a"}, "số trùng lấy lần đầu, số không hỏi bị bỏ")
        self.assertEqual(dich.doc_danh_so(None, so), {})

    def test_threshold_and_streaming(self):
        self.assertEqual([dich.du_de_nhan(n) for n in (1, 5, 60, 500)], [1, 4, 54, 450])
        thay: list = []
        dich._hoi_danh_so(lambda p, done: thay.append((done('[[1, "a"], [2, "b"], [3, "c'), done('[[1, "a"]]'), done('[[1, "a"], [2, "b"]]'),
                                                       done('[[1, "a"], [2, "b"], [3, "c"]]'))) or '[[1, "a"], [2, "b"], [3, "c"]]', ["x", "y", "z"], [1, 2, 3], "S")
        self.assertEqual(thay, [(False, False, True, True)], "đang viết dở (mảng chưa đóng) thì chưa nhận; sót 1/3 dòng thì nhận (dòng sót hỏi lại), sót 2/3 thì không")

    def test_broken_json_is_read_pair_by_pair(self):
        """Lỗi AI web #46, #47 (18-19/11/2026): câu trả lời đủ dòng nhưng mảng JSON hỏng (dấu phẩy thừa trước `]`, chuỗi có dấu nháy kép chưa thoát) nên cả lô
        bị coi là "2/125 phần tử", chờ 60 giây rồi vứt. Nay đọc từng cặp [số, chữ]."""
        so = [1, 2, 3, 4, 5]
        a47 = ('JSON\n[\n  [1, "Xong rồi!"],\n  [2, "Cậu gọi đó là "món ăn" à?"],\n  [3, "a\\"b"],\n  [4, "x"]\n  [5, "Đây là một chiếc xe..."]\n]\nCode')
        self.assertEqual(dich.doc_tra_loi_danh_so(a47, so),
                         {1: "Xong rồi!", 2: 'Cậu gọi đó là "món ăn" à?', 3: 'a"b', 4: "x", 5: "Đây là một chiếc xe..."})
        a46 = 'JSON\n[\n  [1, "(Nhạc)"],\n  [2, "b"],\n  [3, "c"],\n  [4, "d"],\n  [5, "Hỏng rồi!"],\n]'
        self.assertEqual(len(dich.doc_tra_loi_danh_so(a46, so)), 5)
        mot_dong = '[[1, "a"], [2, "x "y" z"], [3, "c"], [4, "d"], [5, "e"]]'
        self.assertEqual(sorted(dich.doc_tra_loi_danh_so(mot_dong, so)), [1, 3, 4, 5], "cặp hỏng trên mảng một dòng thì bỏ cặp đó (hỏi lại riêng), không đoán")
        self.assertEqual(dich.doc_tra_loi_danh_so('[\n  [1, "nguồn "x"", "a"],\n  [2, "b"]\n]', [1, 2]), {2: "b"}, "cặp [số, nguồn, chữ] hỏng thì không đoán chữ nào là bản dịch")

    def test_broken_json_still_waits_for_the_array_to_close(self):
        so = [1, 2, 3]
        self.assertEqual(dich.doc_cap_tung_dong('JSON\n[\n  [1, "a"],\n  [2, "x "y" z"],\n  [3, "c"]', so), {}, "chưa có dấu ] đóng mảng: đang viết dở")
        self.assertEqual(dich.doc_cap_tung_dong('[\n  [1, "a"],\n  [2, "b"],\n  [3, "c', so), {})
        self.assertEqual(len(dich.doc_cap_tung_dong('[\n  [1, "a"],\n  [2, "x "y" z"],\n  [3, "c"]\n]', so)), 3)
        self.assertEqual(len(dich.doc_cap_tung_dong('[\n  [1, "a"],\n  [2, "b"],\n  [3, "x "y" z"]]', so)), 3, "dấu ] đóng mảng nằm cuối dòng cuối")
        thay: list = []
        hong = '[\n  [1, "a"],\n  [2, "x "y" z"],\n  [3, "c"],\n]'
        kq = dich._hoi_danh_so(lambda p, done: thay.append((done(hong[:-2]), done(hong), done.dem(hong))) or hong, ["x", "y", "z"], so, "S")
        self.assertEqual(thay, [(False, True, 3)])
        self.assertEqual(kq, {1: "a", 2: 'x "y" z', 3: "c"})

    def test_khoi_ma_da_dong_ma_thieu_dau_dong_mang_van_doc_du(self):
        """Lỗi AI web #76 (24/11/2026, lô 500 dòng đọc qua API của trang): `[500,"... vậy." ]` rồi dấu đóng khối mã mà thiếu `]` của mảng ngoài cùng; từng bị báo
        "mảng JSON: 2/500 phần tử, đọc theo số dòng: 0/500" (coi là đang viết dở, mảng đọc được chỉ là cặp đầu)."""
        so = list(range(1, 501))
        cau = [f'[{k},"Câu {k} của nha hoàn hầu hạ Lục Yến Bắc vậy."]' for k in so]
        tra_loi = "```json\n[\n" + ",\n".join(cau) + " \n```"
        self.assertEqual(len(dich.doc_tra_loi_danh_so(tra_loi, so)), 500)
        self.assertEqual(len(dich.chat_web.extract_json_array(tra_loi)), 500, "không còn rơi về cặp đầu [1, ...] (2 phần tử)")
        self.assertEqual(dich.doc_cap_tung_dong("```json\n[\n" + ",\n".join(cau[:3]) + ",\n", [1, 2, 3]), {}, "chưa đóng khối mã: vẫn là đang viết dở")
        self.assertNotEqual(len(dich.chat_web.extract_json_array("[\n" + ",\n".join(cau[:5]))), 5, "đang viết dở (chưa có dấu đóng khối) thì không tự thêm `]`")

    def test_still_missing_after_asking_again_raises_the_given_error(self):
        def hoi(prompt, done):
            dong = __import__("json").loads(prompt.split("JSON array to translate:\n", 1)[1])
            return __import__("json").dumps([[d[0], "v"] for d in dong if d[0] != 3])
        with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
            dich._dich_danh_so(hoi, ["a", "b", "c", "d", "e"], "S", True, chatgpt_web.ChatGPTWebError, "ChatGPT")
        self.assertIn("bỏ sót 1/5 dòng", str(cm.exception))
        self.assertEqual(dich._dich_danh_so(hoi, ["a", "b", "c", "d", "e"], "S", False, chatgpt_web.ChatGPTWebError, "ChatGPT")[2], {"text": None, "src": None})


class VideoContextTest(SeriesCase):
    """Phần giới thiệu video (tên, mô tả gốc) đi kèm MỌI lượt dịch, vì mỗi lượt là một cuộc trò chuyện mới của ChatGPT."""

    def run_with_video(self, texts, chat, video, polish=True):
        # giống run_series nhưng truyền `video`
        self.run_series([], chat, polish=polish)          # dựng các patch
        return dich_dai.translate_series(texts, "vi", video=video)

    def test_every_draft_and_polish_request_carries_the_video_background(self):
        from backend.ai.services.dich import video_context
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
        from backend.ai.services.dich import VIDEO_CONTEXT_MAX, video_context
        self.assertIsNone(video_context("", None))
        long = video_context("T", "x" * 5000)
        self.assertLessEqual(len(long), VIDEO_CONTEXT_MAX + 40)
        self.assertIn("title: T.", long)

    def test_instruction_includes_background_for_the_short_path_too(self):
        from backend.ai.services import dich
        self.assertIn("Background of the video", dich._ai_instruction("vi", None, None, "title: abc"))
        self.assertNotIn("Background of the video", dich._ai_instruction("vi", None, None))


if __name__ == "__main__":
    unittest.main()
