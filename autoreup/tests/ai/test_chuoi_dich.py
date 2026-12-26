"""Thứ tự ưu tiên các trình dịch và công tắc bật/tắt dịch bằng API key (ai/services/dich.py: translator_chain)."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.ai.services import dich as tr
from backend.ai.services import chatgpt_web, chat_web, claude_code

SECRET = "AIzaSyFAKE-SECRET-VALUE-1234567890"


class ChainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [
            mock.patch.object(tr, "AI_FILE", root / "translate.json"),
            mock.patch.object(chatgpt_web, "CONFIG_FILE", root / "chatgptweb.json"),
            mock.patch.object(claude_code, "CONFIG_FILE", root / "claude_code.json"),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in self.patches:
            p.start()
        for name in ("TRANSLATE_API_KEY", "TRANSLATE_MODEL", "TRANSLATE_API_BASE"):
            os.environ.pop(name, None)
        tr._ai_error = None
        tr._translate_cache.clear()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()
        tr._ai_error = None

    def states(self):
        c = tr.translator_chain()
        return c["current"], {i["id"]: i for i in c["chain"]}

    def test_order_is_claude_chatgpt_webchat_meta_grok_qwen_api_and_google_is_gone(self):
        # 16/11/2026 (người dùng: "loại bỏ Google translate luôn tôi chỉ có 1 đường làm việc qua AI thôi"); 20/11/2026 thêm Meta AI, Grok, Qwen trước API key;
        # 26/11/2026 Claude (Claude Code CLI, hạn mức gói) đứng đầu
        c = tr.translator_chain()
        self.assertEqual([i["id"] for i in c["chain"]], ["claude", "chatgpt", "webchat", "meta", "grok", "qwen", "api"])
        self.assertFalse(hasattr(tr, "_translate_one"))
        self.assertFalse(hasattr(tr, "_google_json"))

    def test_nothing_configured_translates_nothing_and_says_why(self):
        current, by = self.states()
        self.assertEqual(current, "none")
        self.assertEqual(by["api"]["state"], "off")
        self.assertEqual(tr.translate_status()["warning"], tr.KHONG_CO_AI)
        rep: dict = {}
        out = tr.translate_texts(["Hello nothing"], "vi", report=rep)
        self.assertEqual(out, [{"text": "Hello nothing", "src": None, "error": True}])      # giữ nguyên văn, đánh dấu lỗi
        self.assertEqual((rep["engine"], rep["error"]), ("none", tr.KHONG_CO_AI))
        self.assertIn("Chưa có key", by["api"]["note"])
        self.assertEqual(by["chatgpt"]["state"], "off")
        self.assertIn("Chưa đăng nhập", by["chatgpt"]["note"])

    def test_gemini_key_is_the_active_translator(self):
        tr.add_ai_key("gemini", SECRET, "gemini-2.5-flash", None, None)
        current, by = self.states()
        self.assertEqual(current, "api")
        self.assertEqual(by["api"]["state"], "active")
        self.assertIn("Google AI Studio (Gemini)", by["api"]["label"])
        self.assertIn("gemini-2.5-flash", by["api"]["label"])
        self.assertEqual(by["api"]["switch"], {"on": True, "can": True})

    def test_switch_off_keeps_key_but_stops_using_it(self):
        tr.add_ai_key("gemini", SECRET, "gemini-2.5-flash", None, None)
        status = tr.set_api_enabled(False)
        self.assertFalse(status["enabled"])
        self.assertEqual(len(status["keys"]), 1)           # key vẫn còn
        self.assertIsNone(tr._ai_config())
        current, by = self.states()
        self.assertEqual(current, "none")
        self.assertEqual(by["api"]["state"], "off")
        self.assertIn("Đã tắt", by["api"]["note"])
        self.assertEqual(by["api"]["switch"], {"on": False, "can": True})

        # dịch thật: không gọi API và không có trình dịch nào khác: giữ nguyên văn
        with mock.patch.object(tr, "_translate_ai") as ai:
            out = tr.translate_texts(["Hello"], "vi")
        ai.assert_not_called()
        self.assertEqual(out[0], {"text": "Hello", "src": None, "error": True})

    def test_switch_back_on(self):
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        tr.set_api_enabled(False)
        tr.set_api_enabled(True)
        self.assertEqual(tr.translator_chain()["current"], "api")
        with mock.patch.object(tr, "_translate_ai", return_value=[{"text": "Từ Gemini", "src": "en"}]) as ai:
            out = tr.translate_texts(["Hello"], "vi")
        ai.assert_called_once()
        self.assertEqual(out[0]["text"], "Từ Gemini")

    def test_report_names_the_translator_actually_used(self):
        tr.add_ai_key("gemini", SECRET, "gemini-2.5-flash", None, None)
        tr._translate_cache.clear()
        self.assertIn("gemini-2.5-flash", tr.translate_status()["current_name"])
        rep: dict = {}
        with mock.patch.object(tr, "_translate_ai", return_value=[{"text": "Từ Gemini", "src": "en"}]):
            tr.translate_texts(["Hello report"], "vi", report=rep)
        self.assertEqual(rep["engine"], "api")
        self.assertNotIn("fallback", rep)
        again: dict = {}
        tr.translate_texts(["Hello report"], "vi", report=again)         # đã nhớ trong bộ nhớ: không gọi trình dịch nào
        self.assertEqual(again["engine"], "cache")

    def test_ai_failure_keeps_the_original_text_marked_as_error(self):
        tr.add_ai_key("gemini", SECRET, "gemini-2.5-flash", None, None)
        tr._translate_cache.clear()
        rep: dict = {}
        with mock.patch.object(tr, "_translate_ai", side_effect=RuntimeError("boom")):
            out = tr.translate_texts(["Hello fallback", ""], "vi", report=rep)
        self.assertEqual(out[0], {"text": "Hello fallback", "src": None, "error": True})   # không có dịch dự phòng
        self.assertEqual(out[1], {"text": "", "src": None})                               # dòng rỗng không phải lỗi
        self.assertEqual(rep["engine"], "api")                           # trình dịch đã THỬ
        self.assertNotIn("fallback", rep)
        self.assertTrue(rep["error"])
        self.assertIn("không còn dịch bằng Google Translate", tr.translate_status()["warning"])

    def test_switch_survives_adding_and_activating_keys(self):
        a = tr.add_ai_key("gemini", SECRET, "m", None, None)["keys"][0]["id"]
        tr.set_api_enabled(False)
        s = tr.add_ai_key("openai", "sk-x", "gpt-4o-mini", None, None)
        self.assertFalse(s["enabled"])
        self.assertFalse(tr.activate_ai_key(a)["enabled"])
        self.assertFalse(json.loads(tr.AI_FILE.read_text(encoding="utf-8"))["enabled"])

    def test_old_file_without_flag_is_enabled(self):
        tr.AI_FILE.write_text(json.dumps({"provider": "gemini", "api_key": SECRET, "model": "m", "base": ""}))
        self.assertTrue(tr.ai_keys_status()["enabled"])
        self.assertEqual(tr.translator_chain()["current"], "api")

    def test_cannot_switch_without_any_key(self):
        with self.assertRaises(HTTPException) as cm:
            tr.set_api_enabled(False)
        self.assertEqual(cm.exception.status_code, 409)

    def test_switch_applies_to_env_key_too(self):
        os.environ["TRANSLATE_API_KEY"] = "sk-env"
        os.environ["TRANSLATE_MODEL"] = "gpt-4o-mini"
        self.assertEqual(tr.translator_chain()["current"], "api")
        tr.set_api_enabled(False)
        self.assertEqual(tr.translator_chain()["current"], "none")

    def test_chatgpt_outranks_api_key(self):
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True):
            current, by = self.states()
        self.assertEqual(current, "chatgpt")
        self.assertEqual(by["chatgpt"]["state"], "active")
        self.assertEqual(by["api"]["state"], "ready")     # sẵn sàng nhưng đang nhường

    def test_claude_is_first_but_off_until_the_user_turns_it_on(self):
        # Claude CLI bị bỏ 16/10/2026 rồi thêm lại 26/11/2026 theo yêu cầu mới (đứng đầu, hạn mức gói): mặc định TẮT, nên chưa bật thì không bao giờ gọi CLI
        self.assertNotIn("claude-cli", [i["id"] for i in tr.translator_chain()["chain"]])
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        current, by = self.states()
        self.assertEqual(current, "api")
        self.assertEqual((by["claude"]["state"], by["claude"]["switch"]["on"]), ("off", False))
        self.assertTrue(by["claude"]["note"], "dòng Claude luôn có ghi chú (vì sao chưa dùng / hạn mức đã dùng)")

    def test_deepseek_is_in_the_chain_and_can_be_active(self):
        """DeepSeek thay dịch và viết nội dung khi được bật (sau ChatGPT, trước API key)."""
        self.assertIn("webchat", [i["id"] for i in tr.translator_chain()["chain"]])
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False), \
                mock.patch.object(chat_web, "enabled", return_value=True), \
                mock.patch.object(chat_web, "status", return_value={"logged_in_at": "2026-11-13T09:00:00", "label": "DeepSeek", "login": {"state": "done"}}):
            current, by = self.states()
        self.assertEqual(current, "webchat")
        self.assertEqual(by["webchat"]["state"], "active")
        self.assertEqual(by["api"]["state"], "ready")     # sẵn sàng nhưng nhường DeepSeek

    def test_last_error_is_attached_to_the_active_translator_only(self):
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        tr._ai_error = "Đã hết hạn mức hoặc gọi quá nhanh, thử lại sau."
        _, by = self.states()
        self.assertIn("hạn mức", by["api"]["error"])
        self.assertNotIn("error", by["webchat"])

    def test_status_endpoint_payload_has_chain_and_no_secret(self):
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        text = json.dumps(tr.translate_status(), ensure_ascii=False)
        self.assertIn('"current": "api"', text)
        self.assertNotIn(SECRET, text)


if __name__ == "__main__":
    unittest.main()
