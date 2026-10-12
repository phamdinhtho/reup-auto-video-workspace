"""Quản lý nhiều key AI dịch và liệt kê model (services/translate.py)."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.services import translate as tr

SECRET = "AIzaSyFAKE-SECRET-VALUE-1234567890"


class AiKeysTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "translate.json"
        self.patches = [
            mock.patch.object(tr, "AI_FILE", self.file),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in self.patches:
            p.start()
        for name in ("TRANSLATE_API_KEY", "TRANSLATE_MODEL", "TRANSLATE_API_BASE"):
            os.environ.pop(name, None)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_status_never_contains_key_value(self):
        tr.add_ai_key("gemini", SECRET, "gemini-2.5-flash", None, "Cá nhân")
        text = json.dumps(tr.ai_keys_status(), ensure_ascii=False)
        self.assertNotIn(SECRET, text)
        self.assertNotIn("api_key", text)

    def test_first_key_becomes_active_second_does_not(self):
        s = tr.add_ai_key("gemini", SECRET, "gemini-2.5-flash", None, "A")
        first = s["keys"][0]["id"]
        self.assertEqual(s["active"], first)
        s = tr.add_ai_key("openai", "sk-test-123", "gpt-4o-mini", None, "B")
        self.assertEqual(s["active"], first)
        self.assertEqual(len(s["keys"]), 2)
        second = [k for k in s["keys"] if k["id"] != first][0]["id"]
        self.assertEqual(tr.activate_ai_key(second)["active"], second)
        cfg = tr._ai_config()
        self.assertEqual((cfg["key"], cfg["model"], cfg["base"]), ("sk-test-123", "gpt-4o-mini", "https://api.openai.com/v1"))

    def test_legacy_single_key_file_is_read(self):
        self.file.write_text(json.dumps({"provider": "gemini", "api_key": SECRET, "model": "gemini-2.5-flash", "base": ""}))
        s = tr.ai_keys_status()
        self.assertEqual(len(s["keys"]), 1)
        self.assertTrue(s["keys"][0]["active"])
        self.assertEqual(tr._ai_config()["key"], SECRET)

    def test_delete_active_moves_active_and_last_removes_file(self):
        a = tr.add_ai_key("gemini", SECRET, "m1", None, "A")["keys"][0]["id"]
        s = tr.add_ai_key("openai", "sk-x", "m2", None, "B")
        b = [k for k in s["keys"] if k["id"] != a][0]["id"]
        self.assertEqual(tr.delete_ai_key(a)["active"], b)
        self.assertEqual(tr.delete_ai_key(b)["keys"], [])
        self.assertFalse(self.file.exists())
        self.assertIsNone(tr._ai_config())

    def test_update_model_and_keep_key_when_blank(self):
        kid = tr.add_ai_key("gemini", SECRET, "old-model", None, None)["keys"][0]["id"]
        tr.update_ai_key(kid, None, "new-model", "", None)
        cfg = tr._ai_config()
        self.assertEqual((cfg["key"], cfg["model"]), (SECRET, "new-model"))

    def test_validation(self):
        with self.assertRaises(HTTPException):
            tr.add_ai_key("gemini", "bad key with spaces", "m", None, None)
        with self.assertRaises(HTTPException):
            tr.add_ai_key("nope", SECRET, "m", None, None)
        with self.assertRaises(HTTPException):
            tr.add_ai_key("custom", SECRET, "m", "ftp://x", None)
        with self.assertRaises(HTTPException):
            tr.add_ai_key("gemini", SECRET, "model with space", None, None)

    def test_base_defaults_to_preset_and_strips_chat_suffix(self):
        s = tr.add_ai_key("gemini", SECRET, "m", None, None)
        self.assertEqual(s["keys"][0]["base"], tr.AI_PROVIDERS["gemini"][1])
        s = tr.add_ai_key("custom", "sk-c", "m", "https://example.com/v1/chat/completions", None)
        self.assertEqual(s["keys"][1]["base"], "https://example.com/v1")
        with self.assertRaises(HTTPException):
            tr.add_ai_key("custom", "sk-d", "m", "", None)   # "Khác" bắt buộc nhập địa chỉ

    def test_edit_base_resets_nothing_secret_and_keeps_key(self):
        kid = tr.add_ai_key("gemini", SECRET, "m", None, None)["keys"][0]["id"]
        tr.update_ai_key(kid, None, None, "", "https://proxy.example.com/v1/")
        cfg = tr._ai_config()
        self.assertEqual((cfg["key"], cfg["base"]), (SECRET, "https://proxy.example.com/v1"))

    def test_preview_uses_saved_key_for_edit_and_given_base(self):
        kid = tr.add_ai_key("gemini", SECRET, "saved-model", None, None)["keys"][0]["id"]
        with mock.patch.object(tr, "_models_response", return_value={"models": ["a"]}) as m:
            tr.preview_ai_models("gemini", "", "https://alt.example.com/v1", kid)
        self.assertEqual(m.call_args.args, ("gemini", SECRET, "https://alt.example.com/v1", "saved-model"))

    def test_key_limit(self):
        for i in range(tr.AI_KEYS_MAX):
            tr.add_ai_key("openai", f"sk-{i}", "m", None, None)
        with self.assertRaises(HTTPException):
            tr.add_ai_key("openai", "sk-extra", "m", None, None)

    def test_env_overrides_file(self):
        tr.add_ai_key("gemini", SECRET, "m", None, None)
        with mock.patch.dict(os.environ, {"TRANSLATE_API_KEY": "env-key", "TRANSLATE_MODEL": "env-model"}):
            cfg = tr._ai_config()
            self.assertEqual((cfg["key"], cfg["source"]), ("env-key", "env"))
            self.assertTrue(tr.ai_keys_status()["env"])


class ConnectionTest(AiKeysTest):
    """Kiểm tra kết nối bằng giá trị đang nhập (chưa lưu) hoặc key đã lưu."""

    def test_form_values_without_saving(self):
        with mock.patch.object(tr, "_translate_ai", return_value=[{"text": "Xin chào", "src": "en"}]) as m:
            out = tr.test_ai_connection("gemini", SECRET, "https://alt.example.com/v1/chat/completions", "gemini-x")
        cfg = m.call_args.args[1]
        self.assertEqual((cfg["key"], cfg["model"], cfg["base"]), (SECRET, "gemini-x", "https://alt.example.com/v1"))
        self.assertEqual((out["ok"], out["sample"], out["model"]), (True, "Xin chào", "gemini-x"))
        self.assertIn("ms", out)
        self.assertFalse(self.file.exists())   # không tự lưu

    def test_blank_key_uses_saved_key(self):
        kid = tr.add_ai_key("gemini", SECRET, "m", None, None)["keys"][0]["id"]
        with mock.patch.object(tr, "_translate_ai", return_value=[{"text": "ok", "src": "en"}]) as m:
            tr.test_ai_connection("gemini", "", None, "other-model", kid)
        self.assertEqual(m.call_args.args[1]["key"], SECRET)
        self.assertEqual(m.call_args.args[1]["model"], "other-model")

    def test_failure_becomes_readable_502(self):
        err = OSError("HTTP Error 429: Too Many Requests")
        with mock.patch.object(tr, "_translate_ai", side_effect=err):
            with self.assertRaises(HTTPException) as ctx:
                tr.test_ai_connection("gemini", SECRET, None, "m")
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("hạn mức", ctx.exception.detail)

    def test_requires_model_and_key(self):
        with self.assertRaises(HTTPException):
            tr.test_ai_connection("gemini", SECRET, None, "")
        with self.assertRaises(HTTPException):
            tr.test_ai_connection("gemini", "", None, "m")


class ErrorMessageTest(unittest.TestCase):
    def _http_error(self, code, text):
        import io
        import urllib.error
        return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(text.encode()))

    def test_model_no_longer_available(self):
        e = self._http_error(404, '{"error":{"message":"This model models/x is no longer available to new users."}}')
        self.assertIn("chọn model khác", tr._ai_error_message(e))

    def test_project_denied(self):
        e = self._http_error(403, '{"error":{"message":"Your project has been denied access.","status":"PERMISSION_DENIED"}}')
        msg = tr._ai_error_message(e)
        self.assertIn("project", msg)
        self.assertNotIn("denied access", msg)   # không đưa nguyên văn phản hồi

    def test_plain_statuses_still_mapped(self):
        self.assertIn("hạn mức", tr._ai_error_message(self._http_error(429, "{}")))
        self.assertIn("không có quyền", tr._ai_error_message(self._http_error(401, "{}")))


class FetchModelsTest(unittest.TestCase):
    def _fetch(self, provider, rows):
        with mock.patch.object(tr, "_http_json", return_value={"data": rows}):
            return tr._fetch_models(mock.Mock(), provider, "k", "https://x/v1")

    def test_gemini_filters_and_strips_prefix(self):
        rows = [{"id": f"models/{n}"} for n in (
            "gemini-2.5-flash", "gemini-2.5-pro", "text-embedding-004", "gemini-2.0-flash-live-001",
            "imagen-3.0-generate", "aqa", "gemini-2.5-flash-preview-tts",
        )]
        self.assertEqual(self._fetch("gemini", rows), ["gemini-2.5-pro", "gemini-2.5-flash"])

    def test_openai_keeps_chat_models_only(self):
        rows = [{"id": n} for n in ("gpt-4o-mini", "text-embedding-3-small", "whisper-1", "dall-e-3", "o3-mini", "tts-1")]
        self.assertEqual(self._fetch("openai", rows), ["o3-mini", "gpt-4o-mini"])

    def test_custom_keeps_everything_but_non_text(self):
        rows = [{"id": "llama-3.1-70b"}, {"id": "my-embedding"}, {"name": "models/qwen2.5"}]
        self.assertEqual(self._fetch("custom", rows), ["qwen2.5", "llama-3.1-70b"])

    def test_models_response_reports_provider_errors(self):
        err = mock.Mock(side_effect=OSError("HTTP Error 401: Unauthorized"))
        with mock.patch.object(tr, "_fetch_models", err):
            with self.assertRaises(HTTPException) as ctx:
                tr._models_response("gemini", "k", "https://x/v1", "")
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("API key", ctx.exception.detail)


if __name__ == "__main__":
    unittest.main()
