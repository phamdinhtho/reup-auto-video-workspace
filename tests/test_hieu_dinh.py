"""Hiệu đính lời gốc OCR: chỉ sửa lỗi nhận dạng, không viết lại; sai định dạng thì thử lại, hỏng thì giữ chữ OCR và đi tiếp."""

import json
import unittest
from unittest import mock

from backend.services.ai import chat_web, dich_dai
from backend.services.phu_de import hieu_dinh
from backend.services.tu_dong_hoa import quy_trinh


def cues(texts):
    return [[float(i), 1.0, t] for i, t in enumerate(texts)]


class AcceptTest(unittest.TestCase):
    def test_small_fixes_are_accepted(self):
        self.assertEqual(hieu_dinh.accept("我要5O只", "我要50只"), "我要50只")
        self.assertEqual(hieu_dinh.accept("里面精糯的", "里面糯糯的"), "里面糯糯的")

    def test_rewrites_are_rejected(self):
        self.assertIsNone(hieu_dinh.accept("外面的皮焦焦的", "这家店的味道非常好吃"))             # quá khác
        self.assertIsNone(hieu_dinh.accept("好吃", "好吃好吃好吃好吃好吃"))                         # quá dài
        self.assertIsNone(hieu_dinh.accept("这个真的很好吃啊", "好"))                              # quá ngắn

    def test_unchanged_empty_or_non_string_keep_the_original(self):
        self.assertIsNone(hieu_dinh.accept("好吃", "好吃"))
        self.assertIsNone(hieu_dinh.accept("好吃", None))
        self.assertIsNone(hieu_dinh.accept("好吃", 5))

    def test_empty_text_means_remove(self):
        self.assertEqual(hieu_dinh.accept("ǁ ǁ ¦", ""), "")
        self.assertEqual(hieu_dinh.accept("ǁ ǁ ¦", "   "), "")


class ProofreadTest(unittest.TestCase):
    def run_proofread(self, lines, answers, lang="zh"):
        """answers: danh sách (hoặc hàm) trả lời theo từng lần hỏi; Exception thì ném."""
        asked = []

        def fake_ask(prompt, done, timeout=240, images=None):
            asked.append(prompt)
            a = answers(len(asked), prompt) if callable(answers) else answers[min(len(asked) - 1, len(answers) - 1)]
            if isinstance(a, Exception):
                raise a
            return "```json\n" + json.dumps(a, ensure_ascii=False) + "\n```"
        patches = [mock.patch.object(chat_web, "ask", fake_ask), mock.patch.object(chat_web, "reset_session"),
                   mock.patch.object(dich_dai, "RETRY_PAUSE", 0)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        out, stats = hieu_dinh.proofread(cues(lines), lang)
        return out, stats, asked

    def test_every_chunk_is_saved_as_it_finishes_and_a_rerun_skips_finished_chunks(self):
        """Làm đến đâu lưu đến đó: lô nào đã hiệu đính (cùng nội dung gửi đi) thì lần chạy lại không hỏi trang chat nữa."""
        lines = [f"第{i}句" for i in range(hieu_dinh.CHUNK * 2 + 5)]
        store: dict = {}
        saves: list = []
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d), saves.append(len(d)))}
        answers = [[{"i": 0, "text": "第0句。"}], chat_web.WebChatError("hết lượt"), chat_web.WebChatError("hết lượt"), chat_web.WebChatError("hết lượt")]
        asked: list = []

        def fake_ask(prompt, done, timeout=240, images=None):
            asked.append(prompt)
            a = answers[len(asked) - 1] if len(asked) <= len(answers) else chat_web.WebChatError("hết lượt")   # sau lô 1 trang chat chết hẳn
            if isinstance(a, Exception):
                raise a
            return "```json\n" + json.dumps(a, ensure_ascii=False) + "\n```"
        with mock.patch.object(chat_web, "ask", fake_ask), mock.patch.object(chat_web, "reset_session"), mock.patch.object(dich_dai, "RETRY_PAUSE", 0):
            out1, stats1 = hieu_dinh.proofread(cues(lines), "zh", nho=nho)
        self.assertEqual(saves, [1])                                       # chỉ lô 1 thành công được lưu, lô hỏng thì không
        self.assertEqual((stats1["failed"], stats1["stopped"]), (2, True))  # lô 2 và 3 hỏng liên tiếp thì dừng
        asked2: list = []

        def fake_ask2(prompt, done, timeout=240, images=None):
            asked2.append(prompt)
            return "```json\n[]\n```"
        with mock.patch.object(chat_web, "ask", fake_ask2), mock.patch.object(chat_web, "reset_session"):
            out2, stats2 = hieu_dinh.proofread(cues(lines), "zh", nho=nho)
        self.assertEqual(len(asked2), 2)                                    # 3 lô, lô 1 dùng lại bản đã lưu nên chỉ hỏi 2 lô
        self.assertEqual(out2[0][2], "第0句。")                              # chỗ sửa đã lưu vẫn được áp dụng
        self.assertEqual(stats2["fixed"], 1)

    def test_only_the_changed_lines_are_applied_by_line_number(self):
        lines = ["我要5O只", "好吃", "里面精糯的"]
        out, stats, asked = self.run_proofread(lines, [[{"i": 0, "text": "我要50只"}, {"i": 2, "text": "里面糯糯的"}]])
        self.assertEqual([c[2] for c in out], ["我要50只", "好吃", "里面糯糯的"])
        self.assertEqual((stats["fixed"], stats["removed"], stats["failed"]), (2, 0, 0))
        self.assertEqual([c[:2] for c in out], [[0.0, 1.0], [1.0, 1.0], [2.0, 1.0]])           # mốc thời gian giữ nguyên
        self.assertIn("Do NOT rewrite", asked[0])
        self.assertIn("```json", asked[0])

    def test_nothing_to_fix_is_an_empty_list(self):
        lines = ["你好", "再见"]
        out, stats, _ = self.run_proofread(lines, [[]])
        self.assertEqual(out, cues(lines))
        self.assertEqual(stats["fixed"], 0)

    def test_rewrites_and_out_of_range_numbers_never_change_the_text(self):
        lines = ["外面的皮焦焦的", "里面糯糯的"]
        # dòng 0 bị viết lại hoàn toàn (bị bỏ); số dòng 7 ngoài đoạn nên cả câu trả lời sai định dạng, giữ nguyên chữ OCR
        out, stats, _ = self.run_proofread(lines, [[{"i": 0, "text": "这家店的味道非常好吃"}]])
        self.assertEqual([c[2] for c in out], lines)
        out, stats, _ = self.run_proofread(lines, [[{"i": 7, "text": "好"}]])
        self.assertEqual([c[2] for c in out], lines)

    def test_noise_lines_can_be_removed_but_only_a_small_share(self):
        lines = [f"第{i}句话很好吃" for i in range(20)]
        lines[3], lines[4], lines[5], lines[6] = "ǁ ¦", "¦ ǁ", "ǁǁ", "¦¦"
        ans = [[{"i": k, "text": ""} for k in (3, 4, 5, 6)]]
        out, stats, _ = self.run_proofread(lines, ans)
        self.assertEqual(stats["removed"], 3)                          # 15% của 20 dòng = 3
        self.assertEqual(len(out), 17)

    def test_wrong_format_is_retried_and_then_succeeds(self):
        lines = ["我要5O只"]

        def answers(n, prompt):
            return chat_web.WebChatError("sai định dạng") if n < 3 else [{"i": 0, "text": "我要50只"}]
        out, stats, asked = self.run_proofread(lines, answers)
        self.assertEqual(out[0][2], "我要50只")
        self.assertEqual(len(asked), 3)
        self.assertEqual(chat_web.reset_session.call_count, 2)          # mỗi lần thử lại mở cửa sổ mới

    def test_failed_chunks_keep_ocr_text_and_stop_after_two_in_a_row(self):
        lines = [f"第{i}句" for i in range(hieu_dinh.CHUNK * 4)]
        out, stats, asked = self.run_proofread(lines, [chat_web.WebChatError("hết lượt")])
        self.assertEqual([c[2] for c in out], lines)                    # không mất dòng nào
        self.assertEqual((stats["failed"], stats["stopped"]), (2, True))
        self.assertEqual(len(asked), 6)                                 # 2 đoạn x 3 lần thử, rồi dừng

    def test_context_and_chunking(self):
        lines = [f"第{i}句" for i in range(hieu_dinh.CHUNK + 10)]
        _, _, asked = self.run_proofread(lines, [[]])
        self.assertEqual(len(asked), 2)
        first = json.loads(asked[0].split("JSON:\n", 1)[1])
        second = json.loads(asked[1].split("JSON:\n", 1)[1])
        self.assertEqual((first["context_before"], len(first["lines"]), len(first["context_after"])), ([], hieu_dinh.CHUNK, hieu_dinh.CONTEXT_AFTER))
        self.assertEqual(len(second["context_before"]), hieu_dinh.CONTEXT_BEFORE)
        self.assertEqual(second["lines"][0]["i"], hieu_dinh.CHUNK)

    def test_cancel_propagates(self):
        class Cancelled(Exception):
            pass

        def check():
            raise Cancelled()
        with mock.patch.object(chat_web, "ask") as ask:
            with self.assertRaises(Cancelled):
                hieu_dinh.proofread(cues(["好"]), "zh", check)
        ask.assert_not_called()


class WiredIntoGatherTest(unittest.TestCase):
    ITEM = {"id": "a1", "platform": "Bilibili", "duration": 600}

    def run_read(self, ocr_result):
        saved = []
        with mock.patch.object(quy_trinh.doc_chu, "run_ocr", return_value=ocr_result), \
                mock.patch.object(quy_trinh.hieu_dinh, "proofread", lambda c, lang, check, stage, nho=None: ([[c[0][0], c[0][1], "已修正"]], {})), \
                mock.patch.object(quy_trinh.lib, "save_cues", lambda *a, **k: saved.append((a, k))):
            out = quy_trinh._read_hard_subs(self.ITEM, {"pos": "top", "lang": "zh"}, None, {"stage": "", "percent": 0.0})
        return out, saved

    def test_fresh_ocr_is_proofread_and_the_corrected_text_is_saved(self):
        out, saved = self.run_read({"lang": "zh", "cues": [[0.0, 2.0, "错字"]], "by": "ocr"})
        self.assertEqual(out, ("zh", [[0.0, 2.0, "已修正"]]))
        self.assertEqual(saved[0][1], {"by": "ocr:top"})

    def test_saved_ocr_is_not_proofread_again(self):
        out, saved = self.run_read({"lang": "zh", "cues": [[0.0, 2.0, "旧"]], "by": "saved"})
        self.assertEqual(out, ("zh", [[0.0, 2.0, "旧"]]))
        self.assertEqual(saved, [])

    def test_incomplete_reading_is_not_saved(self):
        out, saved = self.run_read({"lang": "zh", "cues": [[0.0, 2.0, "错字"]], "by": "ocr", "failed": 1})
        self.assertEqual(out[1][0][2], "已修正")
        self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main()
