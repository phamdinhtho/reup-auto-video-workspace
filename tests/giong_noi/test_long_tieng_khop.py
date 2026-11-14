"""Dịch theo ngân sách thời lượng và co giãn thời gian giọng đọc: chọn dòng quá dài, rút gọn bằng AI, đọc lại, bộ lọc rubberband."""

import os
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng
from backend.ai.services import dich, chatgpt_web

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase, ff


class TempoFilterTest(unittest.TestCase):
    def test_rubberband_when_available_else_atempo(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"rubberband", "atempo"}), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_STRETCH", None)
            self.assertEqual(long_tieng._tempo_filter(1.5), "rubberband=tempo=1.500:formant=preserved")
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"atempo"}):
            self.assertEqual(long_tieng._tempo_filter(1.5), "atempo=1.500")

    def test_env_switch_forces_atempo(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"rubberband", "atempo"}), mock.patch.dict(os.environ, {"DUB_STRETCH": "atempo"}):
            self.assertEqual(long_tieng._tempo_filter(1.25), "atempo=1.250")


class CandidatesTest(unittest.TestCase):
    CUES = [[0.0, 2.0, "a"], [2.5, 2.0, "b"], [5.0, 2.0, "c"], [7.0, 2.0, "d"]]

    def test_only_lines_needing_much_more_than_the_slot_are_picked_worst_first(self):
        texts = ["x" * 40, "y" * 40, "z" * 40, "w" * 40]
        # giới hạn từng dòng: 2,5 | 2,5 | 2,0 (còn 2 giây đến dòng sau) | 2,0 (dòng cuối, hết video)
        durs = [2.6, 5.0, 6.0, None]          # dòng 0 chỉ vượt chút (<1,3), dòng 1 gấp 2 lần, dòng 2 gấp 3 lần, dòng 3 không có tiếng
        out = long_tieng._fit_candidates(self.CUES, texts, durs, 9.0)
        self.assertEqual([i for i, _ in out], [2, 1])                   # dòng quá nhất (gấp 3 lần khoảng) đứng trước
        by = dict(out)
        self.assertEqual(by[1], int(40 * 2.5 * long_tieng.FIT_TARGET / 5.0))
        self.assertLess(by[1], 40)

    def test_budget_never_below_six_chars_and_capped_in_number(self):
        cues = [[float(i) * 3, 1.0, "t"] for i in range(80)]
        texts = ["một câu khá dài để đọc" for _ in cues]
        durs = [9.0] * 80
        out = long_tieng._fit_candidates(cues, texts, durs, 300.0)
        self.assertEqual(len(out), long_tieng.FIT_MAX_LINES)
        self.assertTrue(all(b >= 6 for _, b in out))

    def test_short_text_with_no_room_to_shorten_is_skipped(self):
        self.assertEqual(long_tieng._fit_candidates([[0.0, 1.0, "a"]], ["ok"], [9.0], 5.0), [])


class FitToSlotsTest(unittest.TestCase):
    def setUp(self):
        self.cues = [[0.0, 2.0, "a"], [3.0, 2.0, "b"]]
        self.lengths = {"p0": 6.0, "p1": 1.0, "n0": 2.0}

        def fake_decode(path, tempo=None):
            return [0] * int(self.lengths[path] * long_tieng.SAMPLE_RATE)
        self._p = mock.patch.object(long_tieng, "_decode_pcm", fake_decode)
        self._p.start()

    def tearDown(self):
        self._p.stop()

    def test_shortened_line_replaces_text_and_audio_when_really_shorter(self):
        texts, paths = ["một câu rất rất dài cần rút gọn", "ok"], ["p0", "p1"]
        asked = []
        n = long_tieng._fit_to_slots(self.cues, texts, paths, 8.0, lambda items: asked.append(items) or ["ngắn hơn"], lambda pairs: ["n0"])
        self.assertEqual(n, 1)
        self.assertEqual((texts, paths), (["ngắn hơn", "ok"], ["n0", "p1"]))
        self.assertEqual(asked[0][0]["max_chars"], int(len("một câu rất rất dài cần rút gọn") * 3.0 * long_tieng.FIT_TARGET / 6.0))

    def test_reread_that_is_not_shorter_is_discarded(self):
        self.lengths["n0"] = 6.5
        texts, paths = ["một câu rất rất dài cần rút gọn", "ok"], ["p0", "p1"]
        n = long_tieng._fit_to_slots(self.cues, texts, paths, 8.0, lambda items: ["ngắn hơn"], lambda pairs: ["n0"])
        self.assertEqual((n, texts[0], paths[0]), (0, "một câu rất rất dài cần rút gọn", "p0"))

    def test_nothing_to_do_never_calls_the_ai(self):
        self.lengths["p0"] = 2.0
        shorten = mock.Mock()
        self.assertEqual(long_tieng._fit_to_slots(self.cues, ["a b c d", "ok"], ["p0", "p1"], 8.0, shorten, mock.Mock()), 0)
        shorten.assert_not_called()

    def test_unchanged_answer_skips_the_reread(self):
        redo = mock.Mock()
        texts = ["một câu rất rất dài cần rút gọn", "ok"]
        self.assertEqual(long_tieng._fit_to_slots(self.cues, texts, ["p0", "p1"], 8.0, lambda items: [texts[0]], redo), 0)
        redo.assert_not_called()


class ShortenTextsTest(unittest.TestCase):
    def test_uses_the_active_ai_with_the_shorten_instruction_and_keeps_longer_answers_out(self):
        seen = {}

        def fake_chatgpt(items, target, genre=None, note=None, system=None):
            seen.update(items=items, system=system)
            return [{"text": "gọn"}, {"text": "dài hơn bản gốc rất nhiều"}, {"text": "  "}]
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(dich, "_translate_chatgpt", fake_chatgpt):
            out = dich.shorten_texts([{"text": "một dòng rất dài", "max_chars": 8}, {"text": "ngắn", "max_chars": 3}, {"text": "trống", "max_chars": 3}], "vi")
        self.assertEqual(out, ["gọn", "ngắn", "trống"])                  # dài hơn hoặc rỗng thì giữ bản gốc
        self.assertIn("max_chars", seen["system"])
        self.assertEqual(seen["items"][0], {"text": "một dòng rất dài", "max_chars": 8})

    def test_only_chatgpt_is_used_never_the_other_translators(self):
        # Quy ước dự án (09/11/2026): AI viết/dịch văn bản là ChatGPT. Có API key cũng không rơi sang đó.
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False), \
                mock.patch.object(dich, "_ai_config", return_value={"model": "m", "base": "b", "key": "k"}), \
                mock.patch.object(dich, "_translate_ai") as api:
            with self.assertRaises(RuntimeError) as cm:
                dich.shorten_texts([{"text": "a", "max_chars": 3}], "vi")
        self.assertIn("ChatGPT", str(cm.exception))
        api.assert_not_called()


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DubFitEndToEndTest(DubEnvCase):
    """Chạy thật: giọng giả dài 0,45 giây mỗi ký tự, nên dòng dịch dài vượt khoảng 2 giây và phải được rút gọn."""

    def setUp(self):
        super().setUp()
        self.shorten_calls: list = []

        async def tts(items, voice, job, on_progress, rate=0, nhan_dong=None):
            self.tts_calls.append(len(items))
            out = []
            for text, path in items:
                ff("-f", "lavfi", "-i", f"sine=frequency=440:duration={max(0.3, 0.45 * len(text)):.2f}", "-ac", "1", "-ar", "24000", str(path))
                out.append(str(path))
            on_progress(1.0)
            return out
        self._more = [mock.patch.object(long_tieng, "_tts_all", tts), mock.patch.object(chatgpt_web, "van_ban_san_sang", lambda: True)]
        for p in self._more:
            p.start()

    def tearDown(self):
        for p in reversed(self._more):
            p.stop()
        super().tearDown()

    def _run(self):
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=False, name="thu", duration=6)
        return self.wait_job(long_tieng.create_dub_job(req))

    def shorten(self, items, gcode):
        self.shorten_calls.append(items)
        return ["Chào" for _ in items]

    def test_long_lines_are_shortened_reread_cached_and_reused(self):
        with mock.patch.object(long_tieng, "shorten_texts", self.shorten):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(len(self.shorten_calls), 1)
        self.assertEqual([i["text"] for i in self.shorten_calls[0]], ["Xin chào 你好", "Xin chào 再见"])
        self.assertEqual(self.tts_calls, [2, 2])                                   # đọc cả hai dòng, rồi đọc lại hai dòng đã rút gọn
        self.assertTrue(any("rút gọn 2 dòng" in w for w in job["result"]["warnings"]))
        self.assertIn("Chào", (self.root / "Bilibili/K/v.tr.json").read_text(encoding="utf-8"))
        # Chạy lại: lấy bản dịch đã rút gọn và bản tiếng đã lưu, không rút gọn hay đọc lại
        with mock.patch.object(long_tieng, "shorten_texts", self.shorten):
            again = self._run()
        self.assertEqual(again["status"], "done", again.get("error"))
        self.assertEqual(len(self.shorten_calls), 1)
        self.assertEqual(self.tts_calls, [2, 2])

    def test_ai_failure_keeps_the_original_lines_and_warns(self):
        def boom(items, gcode):
            raise RuntimeError("hết lượt AI")
        with mock.patch.object(long_tieng, "shorten_texts", boom):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(any("không rút gọn được" in w and "hết lượt AI" in w for w in job["result"]["warnings"]))
        self.assertEqual(self.tts_calls, [2])

    def test_without_chatgpt_the_fit_step_is_skipped_silently(self):
        shorten = mock.Mock()
        with mock.patch.object(long_tieng, "shorten_texts", shorten), mock.patch.object(chatgpt_web, "van_ban_san_sang", lambda: False):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        shorten.assert_not_called()

    def test_fit_can_be_switched_off(self):
        shorten = mock.Mock()
        with mock.patch.object(long_tieng, "shorten_texts", shorten), mock.patch.object(long_tieng, "FIT_ENABLED", False):
            self.assertEqual(self._run()["status"], "done")
        shorten.assert_not_called()


if __name__ == "__main__":
    unittest.main()
