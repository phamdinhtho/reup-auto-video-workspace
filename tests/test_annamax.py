"""Dịch bằng Annamax (services/ai/annamax.py + nối vào services/ai/dich.py). Không dùng mạng: urlopen được giả lập."""

import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.services.ai import annamax, chat_web, chatgpt_web
from backend.services.ai import dich as tr

EMAIL = "nguoi.dung@example.com"


class _Resp:
    """Phản hồi giả của urlopen (dùng được trong `with`)."""

    def __init__(self, data):
        self._raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")

    def read(self, n=-1):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _reply(text):
    return _Resp({"reply": text})


def _json_block(items):
    return "```json\n" + json.dumps(items, ensure_ascii=False) + "\n```"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [
            mock.patch.object(annamax, "CONFIG_FILE", root / "annamax.json"),      # không đụng data/annamax.json thật
            mock.patch.object(chat_web, "CONFIG_FILE", root / "webchat.json"),
            mock.patch.object(tr, "AI_FILE", root / "translate.json"),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in self.patches:
            p.start()
        for name in ("TRANSLATE_API_KEY", "TRANSLATE_MODEL", "TRANSLATE_API_BASE"):
            os.environ.pop(name, None)
        tr._ai_error = None
        tr._translate_cache.clear()
        annamax._last.update(ok=None, message="", at=0.0)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()
        tr._ai_error = None
        tr._translate_cache.clear()


class CauHinhTest(Base):
    def test_default_is_off_and_anonymous(self):
        s = annamax.status()
        self.assertFalse(s["enabled"])
        self.assertEqual(s["email"], "")
        self.assertFalse(annamax.enabled())

    def test_switch_and_email_are_independent(self):
        annamax.update(enabled=True)
        self.assertTrue(annamax.enabled())
        annamax.update(email=EMAIL)
        self.assertTrue(annamax.enabled())                       # đổi email không đổi công tắc
        self.assertEqual(annamax.status()["email"], EMAIL)
        annamax.update(enabled=False)
        self.assertEqual(annamax.status()["email"], EMAIL)       # đổi công tắc không mất email
        annamax.update(email="")
        self.assertEqual(annamax.status()["email"], "")

    def test_bad_email_is_rejected_and_nothing_is_saved(self):
        for bad in ("khong-co-a-cong", "a@b", "a b@c.com", "x" * 200 + "@c.com"):
            with self.assertRaises(HTTPException) as cm:
                annamax.update(email=bad)
            self.assertEqual(cm.exception.status_code, 400)
        self.assertEqual(annamax.status()["email"], "")

    def test_broken_file_counts_as_off(self):
        annamax.CONFIG_FILE.write_text("{khong phai json", encoding="utf-8")
        self.assertFalse(annamax.enabled())


class GoiTrangTest(Base):
    def test_request_shape_and_anonymous_by_default(self):
        with mock.patch.object(annamax.urllib.request, "urlopen", return_value=_reply("xin chào")) as op:
            self.assertEqual(annamax.ask("Dịch: hi"), "xin chào")
        req = op.call_args.args[0]
        self.assertEqual(req.full_url, "https://annamax.ai/v1/chat")           # địa chỉ cố định
        self.assertEqual(req.get_method(), "POST")
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body, {"message": "Dịch: hi", "history": [], "email": ""})
        self.assertTrue(annamax.status()["last"]["ok"])

    def test_saved_email_is_sent_only_in_the_body(self):
        annamax.update(email=EMAIL)
        with mock.patch.object(annamax.urllib.request, "urlopen", return_value=_reply("ok")) as op:
            annamax.ask("hi")
        req = op.call_args.args[0]
        self.assertEqual(json.loads(req.data.decode("utf-8"))["email"], EMAIL)
        self.assertNotIn(EMAIL, req.full_url)
        self.assertNotIn(EMAIL, str(req.header_items()))

    def test_limit_error_in_http_body_is_explained_without_email(self):
        annamax.update(email=EMAIL)
        err = urllib.error.HTTPError(annamax.URL, 429, "Too Many", {}, io.BytesIO(b'{"error":"Daily chat limit reached"}'))
        self.addCleanup(err.close)
        with mock.patch.object(annamax.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(annamax.AnnamaxError) as cm:
                annamax.ask("hi")
        msg = str(cm.exception)
        self.assertIn("hết lượt", msg)
        self.assertNotIn(EMAIL, msg)
        self.assertFalse(annamax.status()["last"]["ok"])

    def test_real_402_daily_quota_message(self):
        err = urllib.error.HTTPError(annamax.URL, 402, "Payment Required", {}, io.BytesIO(
            b'{"error":"Free plan: 5 Annam Chat messages per day. Upgrade for more."}'))
        self.addCleanup(err.close)
        with mock.patch.object(annamax.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(annamax.AnnamaxError) as cm:
                annamax.ask("hi")
        msg = str(cm.exception)
        self.assertIn("hết lượt chat trong ngày", msg)
        self.assertIn("5 Annam Chat messages per day", msg)
        self.assertNotIn("..", msg)                                            # không để hai dấu chấm liền nhau

    def test_error_field_with_http_200_is_an_error(self):
        with mock.patch.object(annamax.urllib.request, "urlopen", return_value=_Resp({"error": {"message": "Boom"}})):
            with self.assertRaises(annamax.AnnamaxError) as cm:
                annamax.ask("hi")
        self.assertIn("Boom", str(cm.exception))

    def test_network_failure_and_empty_reply(self):
        with mock.patch.object(annamax.urllib.request, "urlopen", side_effect=OSError("down")):
            with self.assertRaises(annamax.AnnamaxError) as cm:
                annamax.ask("hi")
        self.assertIn("kết nối", str(cm.exception))
        for payload in ({"reply": ""}, {"reply": None}, {}, b"<html>not json</html>"):
            with mock.patch.object(annamax.urllib.request, "urlopen", return_value=_Resp(payload)):
                with self.assertRaises(annamax.AnnamaxError):
                    annamax.ask("hi")


class DichTest(Base):
    def test_switch_makes_annamax_first_and_chatgpt_yields(self):
        annamax.update(enabled=True)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True):
            c = tr.translator_chain()
        by = {i["id"]: i for i in c["chain"]}
        self.assertEqual(c["current"], "annamax")
        self.assertEqual(by["annamax"]["state"], "active")
        self.assertEqual(by["chatgpt"]["state"], "ready")                      # ChatGPT nhường nhưng vẫn sẵn sàng
        self.assertEqual(by["annamax"]["switch"], {"on": True, "can": True})
        self.assertEqual(tr.current_engine(), "annamax")
        self.assertEqual(tr.translate_status()["mode"], "annamax")
        self.assertEqual(tr.translate_status()["current_name"], "Annamax AI")

    def test_switch_off_returns_to_chatgpt(self):
        annamax.update(enabled=True)
        annamax.update(enabled=False)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True):
            self.assertEqual(tr.current_engine(), "chatgpt")
            self.assertEqual(tr.translator_chain()["current"], "chatgpt")

    def test_translate_texts_uses_annamax_instead_of_chatgpt(self):
        annamax.update(enabled=True)
        answer = _json_block([{"text": "Xin chào", "src": "en"}, {"text": "Tạm biệt", "src": "en"}])
        rep: dict = {}
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(annamax, "ask", return_value=answer) as ask, \
                mock.patch.object(tr, "_translate_chatgpt") as cgpt, \
                mock.patch.object(tr, "_translate_one") as google:
            out = tr.translate_texts(["Hello", "Goodbye"], "vi", report=rep)
        self.assertEqual([o["text"] for o in out], ["Xin chào", "Tạm biệt"])
        self.assertEqual(rep["engine"], "annamax")
        self.assertNotIn("fallback", rep)
        cgpt.assert_not_called()
        google.assert_not_called()
        ask.assert_called_once()
        prompt = ask.call_args.args[0]
        self.assertIn("Vietnamese", prompt)
        self.assertIn('"Hello"', prompt)                                       # mảng JSON của chính lô này
        self.assertIn("```json", prompt)                                       # ép khối mã như web chat

    def test_use_web_false_skips_annamax(self):
        annamax.update(enabled=True)
        with mock.patch.object(annamax, "ask") as ask, \
                mock.patch.object(tr, "_translate_one", return_value={"text": "Google", "src": "en"}):
            out = tr.translate_texts(["Hello skip"], "vi", use_web=False)
        ask.assert_not_called()
        self.assertEqual(out[0]["text"], "Google")

    def test_failure_falls_back_to_google_with_warning(self):
        annamax.update(enabled=True)
        rep: dict = {}
        with mock.patch.object(annamax, "ask", side_effect=annamax.AnnamaxError("Annamax báo hết lượt chat.")), \
                mock.patch.object(tr, "_translate_one", return_value={"text": "Google", "src": "en"}):
            out = tr.translate_texts(["Hello fail"], "vi", report=rep)
        self.assertEqual(out[0]["text"], "Google")
        self.assertEqual(rep["engine"], "annamax")                             # trình dịch đã THỬ
        self.assertTrue(rep["fallback"])
        self.assertIn("hết lượt", rep["error"])
        self.assertIn("Google Translate", tr.translate_status()["warning"])
        by = {i["id"]: i for i in tr.translator_chain()["chain"]}
        self.assertIn("hết lượt", by["annamax"]["error"])                      # lỗi gắn vào hàng đang dùng
        self.assertNotIn("error", by["google"])

    def test_wrong_length_is_retried_once_then_reported(self):
        annamax.update(enabled=True)
        bad = _json_block([{"text": "chỉ một", "src": "en"}])                  # hỏi 2 dòng mà trả 1
        with mock.patch.object(annamax, "ask", return_value=bad) as ask:
            with self.assertRaises(annamax.AnnamaxError) as cm:
                tr._translate_annamax(["a", "b"], "vi")
        self.assertEqual(ask.call_count, annamax.ATTEMPTS)
        self.assertIn("sai định dạng", str(cm.exception))

    def test_first_bad_answer_then_good_answer(self):
        good = _json_block([{"text": "Một", "src": "en"}, {"text": "Hai", "src": "en"}])
        with mock.patch.object(annamax, "ask", side_effect=["Xin lỗi, tôi không hiểu.", good]) as ask:
            out = tr._translate_annamax(["one", "two"], "vi")
        self.assertEqual([o["text"] for o in out], ["Một", "Hai"])
        self.assertEqual(ask.call_count, 2)

    def test_test_endpoint_function(self):
        with mock.patch.object(annamax, "ask", return_value=_json_block([{"text": "Chào bạn hôm nay thế nào?", "src": "en"}])):
            d = tr.test_annamax()
        self.assertTrue(d["ok"])
        self.assertEqual(d["model"], "Annamax")
        with mock.patch.object(annamax, "ask", side_effect=annamax.AnnamaxError("hỏng")):
            with self.assertRaises(HTTPException) as cm:
                tr.test_annamax()
        self.assertEqual(cm.exception.status_code, 502)

    def test_every_message_fits_the_word_limit_and_order_is_kept(self):
        head = tr._annamax_instruction("vi")
        sent: list = []

        def echo(prompt):
            sent.append(prompt)
            arr = json.loads(prompt[len(head):])
            return _json_block([{"text": "V:" + x, "src": "en"} for x in arr])

        lines = [f"line {i} " + "word " * 7 for i in range(40)]                # 40 dòng, mỗi dòng 9 từ: không thể vừa một tin
        with mock.patch.object(annamax, "ask", side_effect=echo):
            out = tr._translate_annamax(lines, "vi")
        self.assertEqual([o["text"] for o in out], ["V:" + x for x in lines])  # đủ dòng, đúng thứ tự
        self.assertGreater(len(sent), 4)                                       # phải chia thành nhiều tin
        for p in sent:
            self.assertLessEqual(annamax.count_words(p), annamax.DEFAULT_MAX_WORDS, p)   # tin nào cũng ≤ 100 từ

    def test_instruction_is_short_and_keeps_the_yuan_rule_for_vietnamese(self):
        vi, en = tr._annamax_instruction("vi"), tr._annamax_instruction("en")
        self.assertLess(annamax.count_words(vi), 70)
        self.assertIn("yuan", vi)
        self.assertNotIn("yuan", en)                                           # tệ chỉ đổi khi dịch sang tiếng Việt

    def test_chinese_without_spaces_packs_many_lines_per_message(self):
        lines = ["今天花五十五块钱就吃光了一整桌菜"] * 12                              # từ đếm theo dấu cách: mỗi dòng ~1 từ
        with mock.patch.object(annamax, "ask", side_effect=lambda p: _json_block([{"text": "x", "src": "zh"}] * 12)) as ask:
            tr._translate_annamax(lines, "vi")
        self.assertEqual(ask.call_count, 1)

    def test_words_setting_is_validated_and_changes_chunking(self):
        for bad in (10, 6000):
            with self.assertRaises(HTTPException):
                annamax.update(words=bad)
        self.assertEqual(annamax.max_words(), annamax.DEFAULT_MAX_WORDS)
        annamax.update(words=400)
        self.assertEqual(annamax.status()["max_words"], 400)
        lines = [f"line {i} " + "word " * 7 for i in range(40)]
        head = tr._annamax_instruction("vi")
        with mock.patch.object(annamax, "ask", side_effect=lambda p: _json_block(
                [{"text": "x", "src": "en"} for _ in json.loads(p[len(head):])])) as ask:
            tr._translate_annamax(lines, "vi")
        self.assertLessEqual(ask.call_count, 2)                                # giới hạn lớn hơn thì ít tin hơn nhiều

    def test_server_reported_lower_limit_is_learned(self):
        annamax.update(words=300)
        err = urllib.error.HTTPError(annamax.URL, 400, "Bad", {}, io.BytesIO(
            b'{"error":"Chat maximum is 100 words per message for your plan. Please shorten."}'))
        self.addCleanup(err.close)
        with mock.patch.object(annamax.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(annamax.AnnamaxError):
                annamax.ask("x")
        self.assertEqual(annamax.max_words(), 100)                             # lần sau chia nhỏ theo mức server nói

    def test_engine_name(self):
        self.assertEqual(tr.engine_name("annamax"), "Annamax AI")


class TenMoTaTest(Base):
    """Công tắc "tên và mô tả video" của Annamax (dich.compose_meta_annamax + quy_trinh._translate_meta)."""

    def test_meta_switch_is_independent_of_the_translation_switch(self):
        self.assertFalse(annamax.meta_enabled())
        annamax.update(meta=True)
        self.assertTrue(annamax.meta_enabled())
        self.assertFalse(annamax.enabled())                                    # công tắc dịch không đổi
        annamax.update(enabled=True)
        annamax.update(meta=False)
        self.assertTrue(annamax.enabled())
        self.assertEqual({k: annamax.status()[k] for k in ("enabled", "meta")}, {"enabled": True, "meta": False})

    def test_message_fits_the_word_limit_even_with_a_long_english_description(self):
        sent: list = []
        reply = _json_block(["Tên mới hấp dẫn", "Mô tả mới.", ["a", "b"]])

        def fake(prompt):
            sent.append(prompt)
            return reply

        with mock.patch.object(annamax, "ask", side_effect=fake):
            t, d, tags = tr.compose_meta_annamax("A very long original title " * 3, "This is a long description of the video. " * 60)
        self.assertEqual((t, d, tags), ("Tên mới hấp dẫn", "Mô tả mới.", ["a", "b"]))
        self.assertLessEqual(annamax.count_words(sent[0]), annamax.DEFAULT_MAX_WORDS)
        self.assertIn("original title", sent[0].lower())                       # tên gốc được giữ, mô tả bị cắt bớt

    def test_chinese_title_and_description_pass_whole(self):
        with mock.patch.object(annamax, "ask", return_value=_json_block(["Tên", "Mô tả"])) as ask:
            tr.compose_meta_annamax("三十岁的我穿越成了小饭馆老板", "他从零开始经营一家小饭馆，没想到越做越大，最后成了全城最有名的店。")
        prompt = ask.call_args.args[0]
        self.assertIn("全城最有名的店", prompt)                                  # chữ Hán không dấu cách chỉ tính vài từ: không bị cắt
        self.assertLessEqual(annamax.count_words(prompt), annamax.DEFAULT_MAX_WORDS)

    def test_title_is_clipped_and_bad_format_is_reported(self):
        with mock.patch.object(annamax, "ask", return_value=_json_block(["x" * 300, "mô tả"])):
            t, _, tags = tr.compose_meta_annamax("t", "d")
        self.assertLessEqual(len(t), tr.META_TITLE_MAX)
        self.assertEqual(tags, [])                                             # mảng 2 mục: không có hashtag vẫn hợp lệ
        with mock.patch.object(annamax, "ask", return_value="không phải JSON") as ask:
            with self.assertRaises(annamax.AnnamaxError):
                tr.compose_meta_annamax("t", "d")
        self.assertEqual(ask.call_count, annamax.ATTEMPTS)

    def _meta(self, **flags):
        from backend.services.tu_dong_hoa import quy_trinh
        return quy_trinh._translate_meta("标题", "说明", None, None, ["你好"])

    def test_workflow_uses_annamax_and_never_calls_chatgpt_when_it_works(self):
        annamax.update(meta=True)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(annamax, "ask", return_value=_json_block(["Tên từ Annamax", "Mô tả.", ["tag"]])), \
                mock.patch("backend.services.tu_dong_hoa.quy_trinh.compose_meta_chatgpt") as cgpt:
            out = self._meta()
        self.assertEqual(out, ("Tên từ Annamax", "Mô tả.", ["tag"]))
        cgpt.assert_not_called()

    def test_workflow_falls_back_to_chatgpt_when_annamax_is_out_of_quota(self):
        annamax.update(meta=True)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(annamax, "ask", side_effect=annamax.AnnamaxError("hết lượt")), \
                mock.patch("backend.services.tu_dong_hoa.quy_trinh.compose_meta_chatgpt", return_value=("Tên ChatGPT", "Mô tả.", [])) as cgpt:
            out = self._meta()
        self.assertEqual(out[0], "Tên ChatGPT")
        cgpt.assert_called_once()

    def test_switch_off_keeps_chatgpt_as_before(self):
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(annamax, "ask") as ask, \
                mock.patch("backend.services.tu_dong_hoa.quy_trinh.compose_meta_chatgpt", return_value=("Tên ChatGPT", "Mô tả.", [])):
            out = self._meta()
        self.assertEqual(out[0], "Tên ChatGPT")
        ask.assert_not_called()

    def test_annamax_meta_works_without_chatgpt_at_all(self):
        annamax.update(meta=True)
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False), \
                mock.patch.object(annamax, "ask", return_value=_json_block(["Chỉ Annamax", "Mô tả.", []])):
            self.assertEqual(self._meta()[0], "Chỉ Annamax")


if __name__ == "__main__":
    unittest.main()
