"""Quy tắc đổi tệ sang đồng (02/11/2026): bản tiếng Việt không được còn "tệ", áp dụng cả lời thoại lẫn tên và mô tả bên ngoài."""
import unittest
from unittest import mock

from backend.ai.services import dich, dich_dai
from backend.giong_noi.services import long_tieng

MARK = "NEVER write 'tệ'"


class QuyTacTest(unittest.TestCase):
    def test_vietnamese_instruction_converts_yuan_to_dong(self):
        s = dich._ai_instruction("vi")
        self.assertIn(MARK, s)
        self.assertIn("3,600 VND", s)
        self.assertIn("ăn sạch với 200k", s)                  # ví dụ của người dùng

    def test_amounts_are_rounded_to_whole_numbers_never_decimals(self):
        s = dich._ai_instruction("vi")
        self.assertIn("NEVER show a decimal or fraction", s)
        for sai in ("'1,2 triệu'", "'3.6 triệu'", "'3 triệu 6'", "'55,5k'"):      # các dạng số lẻ bị nêu rõ là SAI
            self.assertIn(sai, s)
        # ví dụ trong lời dặn đúng với tỷ giá và đều là số nguyên
        for tinh, ra in ((55, "200k"), (1, "4k"), (8, "30k"), (200, "720k"), (1000, "4 triệu")):
            self.assertIn(f"{ra}'", s)
            vnd = tinh * dich.TY_GIA_TE_VND
            if ra.endswith("k"):
                bc = 1000 if vnd < 20000 else 5000
                self.assertEqual(round(vnd / bc) * bc, int(ra[:-1]) * 1000, f"{tinh} tệ")
            else:
                self.assertEqual(round(vnd / 1_000_000), int(ra.split()[0]), f"{tinh} tệ")
        self.assertEqual(20 * 10_000 * dich.TY_GIA_TE_VND, 720_000_000)         # 20万 = 720 triệu
        self.assertIn("20万 becomes '720 triệu'", s)

    def test_other_languages_are_untouched(self):
        for lang in ("en", "ja", "ko", "zh-CN"):
            self.assertNotIn("Money:", dich._ai_instruction(lang))
        self.assertEqual(dich.quy_tac_tien_te("en"), "")

    def test_rule_sits_in_the_one_instruction_every_path_shares(self):
        # dịch thường (web chat / API key) và dịch nháp lời thoại dài đều đi qua _ai_instruction
        self.assertIn(MARK, dich_dai._draft_system("vi", None, None, []))

    def test_polish_step_keeps_the_rule_so_it_cannot_revert_to_te(self):
        self.assertIn(MARK, dich_dai._polish_system("vi", None, None, {}, []))
        self.assertNotIn("Money:", dich_dai._polish_system("en", None, None, {}, []))

    def test_shared_with_genre_and_note(self):
        s = dich._ai_instruction("vi", "vlog", "giọng vui", "title: ăn buffet")
        self.assertIn(MARK, s)
        self.assertIn("giọng vui", s)


class TenVaMoTaTest(unittest.TestCase):
    def test_title_and_description_prompt_has_the_rule(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=('["Tên", "Mô tả."]', "")) as ask:
            dich.compose_meta_chatgpt("花55块吃自助", "人均55元", ["今天花了55块"], genre="vlog", note="giọng vui")
        prompt = ask.call_args.args[0]
        self.assertIn(MARK, prompt)
        self.assertIn("vlog", prompt)                          # phần thể loại vẫn còn nguyên
        self.assertIn("giọng vui", prompt)
        self.assertIn("花55块吃自助", prompt)


class KhoaBoNhoDemTest(unittest.TestCase):
    def test_vietnamese_cache_key_changes_so_old_te_translations_are_redone(self):
        key_vi = long_tieng._translation_key(["a"], "vi", None, None)
        self.assertNotEqual(key_vi, long_tieng._translation_key(["a"], "vi", None, "x"))
        # khoá cũ (không có dấu vnd) không còn khớp
        import hashlib
        import json
        old = hashlib.sha1(json.dumps(["vi", "", "", ["a"]], ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertNotEqual(key_vi, old)

    def test_other_languages_keep_their_saved_translations(self):
        import hashlib
        import json
        old = hashlib.sha1(json.dumps(["en", "", "", ["a"]], ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertEqual(long_tieng._translation_key(["a"], "en", None, None), old)


if __name__ == "__main__":
    unittest.main()
