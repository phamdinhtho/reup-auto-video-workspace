"""Dịch theo ngân sách thời lượng và co giãn thời gian giọng đọc: chọn dòng quá dài, rút gọn bằng AI, đọc lại, bộ lọc rubberband."""

import array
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
        n = long_tieng.FIT_MAX_LINES + 20                       # nhiều dòng hơn trần
        cues = [[float(i) * 3, 1.0, "t"] for i in range(n)]
        texts = ["một câu khá dài để đọc" for _ in cues]
        durs = [9.0] * n
        out = long_tieng._fit_candidates(cues, texts, durs, n * 3 + 10.0)
        self.assertEqual(len(out), long_tieng.FIT_MAX_LINES)
        self.assertTrue(all(b >= 6 for _, b in out))

    def test_cap_covers_a_long_video_not_just_the_60_worst_lines(self):
        """Người dùng: giọng lúc nhanh lúc chậm. Trần cũ 60 dòng bỏ sót phần lớn dòng bị nén của video dài; 100 dòng quá dài đều phải được xét."""
        n = 100
        cues = [[float(i) * 3, 1.0, "t"] for i in range(n)]
        texts = ["một câu khá dài để đọc" for _ in cues]
        out = long_tieng._fit_candidates(cues, texts, [9.0] * n, n * 3 + 10.0)
        self.assertEqual(len(out), n)
        self.assertGreaterEqual(long_tieng.FIT_MAX_LINES, 100)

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


class DoDeuToCDoTest(unittest.TestCase):
    """Thống kê và mức sàn tốc độ của `_compose_track` (14/11/2026, giọng lúc nhanh lúc chậm)."""
    SR = long_tieng.SAMPLE_RATE
    # khoảng cho phép (limit): a = 1,6 | b = 1,6 | c = 1,6 (dòng cuối, hết video còn nhiều chỗ nhưng chỉ được tràn 1,6 lần khoảng của dòng)
    CUES = [[0.0, 1.0, "a"], [2.0, 1.0, "b"], [4.0, 1.0, "c"]]
    DUR = {"a": 0.5, "b": 2.0, "c": 3.0}                   # cần: a 0,31 lần | b 1,25 lần | c 1,875 lần (bị chặn 1,8)

    def _fake(self, calls):
        def fake(path, tempo=None):
            calls.append((path, tempo))
            pcm = array.array("h", [1000] * int(self.SR * self.DUR[path]))
            return pcm[: int(len(pcm) / tempo)] if tempo else pcm
        return fake

    def _chay(self, env=None):
        calls, tk = [], {}
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=self._fake(calls)), mock.patch.dict(os.environ, env or {}, clear=False):
            if not env:
                os.environ.pop("DUB_TOC_DO_SAN", None)
            out = long_tieng._compose_track(self.CUES, ["a", "b", "c"], 8.0, thong_ke=tk)
        return out, calls, tk

    def test_thong_ke_dem_dong_bi_tang_toc_va_dong_bi_nen_qua_nguong(self):
        _, _, tk = self._chay()
        self.assertEqual(tk["so_dong"], 3)
        self.assertEqual(tk["tang_toc"], 2, "b (1,25 lần) và c (chặn ở 1,8 lần) bị tăng tốc, a đọc đúng tốc độ tự nhiên")
        self.assertEqual(tk["nhanh"], 1, "chỉ c cần quá FIT_ABOVE (1,3 lần)")
        self.assertAlmostEqual(tk["toi_da"], 1.8)

    def test_khong_truyen_thong_ke_thi_van_chay_nhu_cu(self):
        calls = []
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=self._fake(calls)):
            out = long_tieng._compose_track(self.CUES, ["a", "b", "c"], 8.0)
        self.assertGreater(len(out), 0)

    def test_mac_dinh_dong_ngan_khong_bi_doi_toc_do(self):
        _, calls, _ = self._chay()
        self.assertEqual([t for p, t in calls if p == "a"], [None], "mức sàn mặc định tắt: dòng a chỉ giải mã một lần, không qua rubberband")
        self.assertIn(("b", 1.25), [(p, round(t, 2)) for p, t in calls if t])

    def test_muc_san_dua_ca_dong_ngan_len_toc_do_san_nhung_khong_ha_dong_dang_nhanh(self):
        _, calls, tk = self._chay({"DUB_TOC_DO_SAN": "1.1"})
        toc_do = {p: t for p, t in calls if t}
        self.assertAlmostEqual(toc_do["a"], 1.1, msg="dòng ngắn đọc nhanh nhẹ bằng mức sàn")
        self.assertAlmostEqual(toc_do["b"], 1.25, msg="dòng cần nhanh hơn mức sàn thì giữ tốc độ cần")
        self.assertAlmostEqual(toc_do["c"], 1.8)
        self.assertEqual(tk["nhanh"], 1, "`nhanh` đếm theo tốc độ CẦN của bản dịch, mức sàn không làm nó tăng")

    def test_muc_san_bi_chan_trong_khoang_1_den_1_4_va_gia_tri_hong_thi_tat(self):
        for gia_tri, mong_doi in (("1.1", 1.1), ("9", 1.4), ("0.5", 1.0), ("abc", 1.0), ("", 1.0)):
            with mock.patch.dict(os.environ, {"DUB_TOC_DO_SAN": gia_tri}):
                self.assertAlmostEqual(long_tieng._toc_do_san(), mong_doi, msg=gia_tri)

    def test_ban_khong_numpy_ra_ket_qua_giong_ban_numpy_ca_khi_co_muc_san(self):
        import numpy as np  # noqa: F401
        calls = []
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=self._fake(calls)), mock.patch.dict(os.environ, {"DUB_TOC_DO_SAN": "1.1"}):
            fast = long_tieng._compose_track(self.CUES, ["a", "b", "c"], 8.0)
            slow = long_tieng._compose_track_py(self.CUES, ["a", "b", "c"], 8.0)
        self.assertEqual(list(fast), list(slow))


class KhoaBoNhoTheoTuyChonTest(unittest.TestCase):
    """Đổi `DUB_CAM_XUC_CUONG_DO` hay `DUB_TOC_DO_SAN` thì bộ nhớ đệm phải không khớp (14/11/2026): trước đó video đã đọc rồi dùng lại bản cũ nên thử tuỳ chọn mới không thấy gì đổi,
    mà kiểm giọng lại tốn cả lần lồng tiếng. Khoá của mọi thứ đã lưu với giá trị MẶC ĐỊNH thì không đổi."""

    def _voice_key(self):
        return long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None)

    def test_khoa_dong_mac_dinh_giu_nguyen_nhu_truoc_khi_co_cuong_do(self):
        import hashlib
        import json
        cu = hashlib.sha1(json.dumps([1, "v", 0, "x"], ensure_ascii=False).encode("utf-8")).hexdigest()
        cu_vui = hashlib.sha1(json.dumps([1, "v", 0, "x", "vui"], ensure_ascii=False).encode("utf-8")).hexdigest()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_CAM_XUC_CUONG_DO", None)
            self.assertEqual(long_tieng._khoa_dong("v", 0, "x"), cu)
            self.assertEqual(long_tieng._khoa_dong("v", 0, "x", "vui"), cu_vui, "cường độ mặc định không vào khoá: dòng đã đọc kiểu cũ vẫn dùng lại")

    def test_doi_cuong_do_cam_xuc_thi_dong_co_nhan_phai_doc_lai_con_dong_binh_thuong_thi_khong(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_CAM_XUC_CUONG_DO", None)
            vui_1, thuong_1 = long_tieng._khoa_dong("v", 0, "x", "vui"), long_tieng._khoa_dong("v", 0, "x", "binh_thuong")
        with mock.patch.dict(os.environ, {"DUB_CAM_XUC_CUONG_DO": "1.5"}):
            vui_15, thuong_15 = long_tieng._khoa_dong("v", 0, "x", "vui"), long_tieng._khoa_dong("v", 0, "x", None)
        with mock.patch.dict(os.environ, {"DUB_CAM_XUC_CUONG_DO": "2"}):
            vui_2 = long_tieng._khoa_dong("v", 0, "x", "vui")
        self.assertNotEqual(vui_1, vui_15)
        self.assertNotEqual(vui_15, vui_2)
        self.assertEqual(thuong_1, thuong_15, "dòng bình thường không có thay đổi cảm xúc nên không phụ thuộc cường độ")

    def test_khoa_ban_tieng_doi_theo_muc_san_toc_do_va_giu_nguyen_khi_mac_dinh(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_TOC_DO_SAN", None)
            mac_dinh, parts_mac_dinh = self._voice_key(), long_tieng._voice_parts(["a"], "v", 0, 6.0, 0.0, True, None)
        with mock.patch.dict(os.environ, {"DUB_TOC_DO_SAN": "1"}):
            self.assertEqual(self._voice_key(), mac_dinh, "đặt đúng giá trị mặc định thì khoá không đổi")
        with mock.patch.dict(os.environ, {"DUB_TOC_DO_SAN": "1.1"}):
            self.assertNotEqual(self._voice_key(), mac_dinh)
            parts_san = long_tieng._voice_parts(["a"], "v", 0, 6.0, 0.0, True, None)
        self.assertIsNone(parts_mac_dinh["tốc độ sàn"])
        self.assertEqual(parts_san["tốc độ sàn"], 1.1, "lần đọc lại sau đó nói rõ vì tốc độ sàn khác")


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
