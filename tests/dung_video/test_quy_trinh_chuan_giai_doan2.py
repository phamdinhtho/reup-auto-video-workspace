"""Gói 2 của pipeline: lời gốc lưu theo mục Kho, cờ whisper.cpp, ghép tiếng bằng numpy, kiểm tra thành phẩm."""

import array
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.giong_noi.services import long_tieng, nhan_dang_giong
from backend.tu_dong_hoa.services import quy_trinh
from backend.kho_video.services import kho as lib


CUES = [[0.0, 2.5, "你好"], [3.0, 1.5, "再见"]]


class CuesStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(b"x")
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "V", "rel": "Bilibili/K/v.mp4", "ext": "mp4",
                          "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_save_then_get_roundtrip_next_to_the_video(self):
        self.assertIsNone(lib.get_cues("a1"))
        self.assertTrue(lib.save_cues("a1", "zh", CUES))
        self.assertTrue((self.root / "Bilibili/K/v.cues.json").is_file())
        self.assertEqual(lib.get_cues("a1"), ("zh", CUES))

    def test_unknown_item_or_empty_cues_are_not_saved(self):
        self.assertFalse(lib.save_cues("khong-co", "zh", CUES))
        self.assertFalse(lib.save_cues("a1", "zh", []))
        self.assertIsNone(lib.get_cues("a1"))

    def test_corrupt_file_is_treated_as_missing(self):
        lib.save_cues("a1", "zh", CUES)
        (self.root / "Bilibili/K/v.cues.json").write_text("{khong phai json", encoding="utf-8")
        self.assertIsNone(lib.get_cues("a1"))

    def test_clear_removes_file_and_mark(self):
        lib.save_cues("a1", "zh", CUES)
        self.assertTrue(lib.clear_cues("a1"))
        self.assertIsNone(lib.get_cues("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.cues.json").exists())
        self.assertFalse(lib.clear_cues("a1"))

    def test_delete_item_removes_cues_file(self):
        lib.save_cues("a1", "zh", CUES)
        self.assertTrue(lib.delete_item("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.cues.json").exists())

    def test_index_path_pointing_outside_library_is_ignored(self):
        items = lib._load_index()
        items[0]["cues_rel"] = "../ngoai.json"
        lib._save_index(items)
        (Path(self._tmp.name) / "ngoai.json").write_text(json.dumps({"lang": "zh", "cues": CUES}), encoding="utf-8")
        self.assertIsNone(lib.get_cues("a1"))


class WhisperCmdTest(unittest.TestCase):
    def _cmd(self, lang=None, vad_exists=False, env=None):
        with tempfile.TemporaryDirectory() as d:
            vad = Path(d) / "vad.bin"
            if vad_exists:
                vad.write_bytes(b"x")
            with mock.patch.dict(os.environ, {"WHISPER_VAD_MODEL": str(vad), **(env or {})}):
                return nhan_dang_giong._whisper_cmd(Path("a.wav"), Path("a"), lang)

    def test_known_language_is_passed_and_unknown_is_auto(self):
        c = self._cmd("zh-CN")
        self.assertEqual(c[c.index("-l") + 1], "zh")
        c = self._cmd("yue")
        self.assertEqual(c[c.index("-l") + 1], "auto")
        c = self._cmd(None)
        self.assertEqual(c[c.index("-l") + 1], "auto")

    def test_fast_flags_and_vad_only_when_model_exists(self):
        c = self._cmd()
        self.assertEqual(c[c.index("-bs") + 1], "1")
        self.assertIn("-sns", c)
        self.assertNotIn("--vad", c)
        c = self._cmd(vad_exists=True)
        self.assertIn("--vad", c)
        self.assertTrue(c[c.index("-vm") + 1].endswith("vad.bin"))

    def test_fast_off_restores_whisper_defaults(self):
        c = self._cmd(vad_exists=True, env={"WHISPER_FAST": "0"})
        for flag in ("-bs", "-bo", "-sns", "--vad"):
            self.assertNotIn(flag, c)


class ComposeTrackTest(unittest.TestCase):
    SR = long_tieng.SAMPLE_RATE

    def _tone(self, seconds, value):
        return array.array("h", [value] * int(self.SR * seconds))

    def _decode(self, tones):
        calls = []

        def fake(path, tempo=None):
            calls.append((path, tempo))
            pcm = tones[path]
            if tempo:                                   # tăng tốc: ngắn đi đúng theo tempo
                pcm = pcm[: int(len(pcm) / tempo)]
            return pcm
        return fake, calls

    def test_numpy_matches_pure_python(self):
        import numpy as np  # noqa: F401
        tones = {"a": self._tone(1.0, 1000), "b": self._tone(2.0, -2000), "c": self._tone(0.5, 30000)}
        cues = [[0.0, 1.0, "a"], [1.0, 0.5, "b"], [1.2, 1.0, "c"]]          # b dài hơn khoảng cho phép; c chồng lên b
        paths = ["a", "b", "c"]
        fake, _ = self._decode(tones)
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=fake):
            fast = long_tieng._compose_track(cues, paths, 4.0)
            slow = long_tieng._compose_track_py(cues, paths, 4.0)
        self.assertEqual(len(fast), len(slow))
        self.assertEqual(list(fast), list(slow))

    def test_two_lines_on_the_same_cue_are_never_read_on_top_of_each_other(self):
        # Trước 17/11/2026 hai dòng cùng mốc bị cộng tín hiệu (đọc chồng); nay dòng sau lùi tới khi dòng trước đọc xong (xem `_xep_giong`).
        tones = {"a": self._tone(1.0, 3000), "b": self._tone(1.0, 3000)}
        fake, _ = self._decode(tones)
        lich: list = []
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=fake):
            out = long_tieng._compose_track([[0.0, 1.0, "a"], [0.0, 1.0, "b"]], ["a", "b"], 4.0, lich=lich)
        self.assertEqual(int(out[100]), 3000)
        self.assertGreaterEqual(lich[1][0], lich[0][1] + long_tieng.KHE_GIONG - 1e-3)

    def test_failed_lines_stay_silent_and_too_long_last_line_is_sped_up(self):
        tones = {"b": self._tone(3.0, 500)}
        fake, calls = self._decode(tones)
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=fake):
            out = long_tieng._compose_track([[0.0, 1.0, "a"], [2.0, 1.0, "b"]], [None, "b"], 4.0)
        self.assertEqual(int(out[0]), 0)                                      # dòng lỗi (None) để trống
        self.assertTrue(any(t for _, t in calls))                             # dòng cuối dài 3s mà video còn chưa tới 2,5s: phải tăng tốc
        self.assertLessEqual(max(t for _, t in calls if t), 1.8)


class QcVideoTest(unittest.TestCase):
    def _qc(self, info, vol, expect=60.0, strict=True):
        with mock.patch.object(long_tieng, "_do_file", return_value=info), mock.patch.object(long_tieng, "_max_volume", return_value=vol):
            return long_tieng._qc_video(Path("x.mp4"), expect, strict_audio=strict)

    def test_good_video_passes(self):
        errors, warns, qc = self._qc({"duration": 60.2, "has_video": True, "has_audio": True}, -3.0)
        self.assertEqual((errors, warns), ([], []))
        self.assertEqual(qc["max_volume"], -3.0)

    def test_output_resolution_is_reported(self):
        info = {"duration": 60, "has_video": True, "has_audio": True, "width": 1080, "height": 1920}
        _, _, qc = self._qc(info, -3.0)
        self.assertEqual((qc["width"], qc["height"]), (1080, 1920))

    def test_missing_streams_are_errors(self):
        errors, _, _ = self._qc({"duration": 60, "has_video": True, "has_audio": False}, None)
        self.assertEqual(errors, ["không có tiếng"])
        errors, _, _ = self._qc({"duration": 60, "has_video": False, "has_audio": True}, -3.0)
        self.assertEqual(errors, ["không có hình"])

    def test_duration_far_off_is_error_slightly_off_is_warning(self):
        errors, warns, _ = self._qc({"duration": 20, "has_video": True, "has_audio": True}, -3.0)
        self.assertEqual(len(errors), 1)
        errors, warns, _ = self._qc({"duration": 56, "has_video": True, "has_audio": True}, -3.0)
        self.assertEqual((errors, len(warns)), ([], 1))

    def test_silent_dub_is_error_but_silent_original_is_only_warning(self):
        info = {"duration": 60, "has_video": True, "has_audio": True}
        errors, _, _ = self._qc(info, -80.0, strict=True)
        self.assertEqual(errors, ["tiếng gần như im lặng"])
        errors, warns, _ = self._qc(info, -80.0, strict=False)
        self.assertEqual((errors, len(warns)), ([], 1))

    def test_unreadable_file_is_error(self):
        with mock.patch.object(long_tieng, "_do_file", side_effect=ValueError("hỏng")):
            errors, warns, qc = long_tieng._qc_video(Path("x.mp4"), 60.0)
        self.assertEqual(len(errors), 1)
        self.assertIsNone(qc)

    def test_max_volume_parses_ffmpeg_output(self):
        out = "[Parsed_volumedetect_0] mean_volume: -20.5 dB\n[Parsed_volumedetect_0] max_volume: -4.2 dB\n"
        with mock.patch.object(long_tieng.subprocess, "run", return_value=mock.Mock(stderr=out)):
            self.assertEqual(long_tieng._max_volume(Path("x.mp4")), -4.2)
        with mock.patch.object(long_tieng.subprocess, "run", return_value=mock.Mock(stderr="max_volume: -inf dB")):
            self.assertEqual(long_tieng._max_volume(Path("x.mp4")), -100.0)
        with mock.patch.object(long_tieng.subprocess, "run", return_value=mock.Mock(stderr="khong co")):
            self.assertIsNone(long_tieng._max_volume(Path("x.mp4")))


class BuildRequestTranscriptTest(unittest.TestCase):
    ITEM = {"id": "a1", "platform": "Bilibili", "title": "标题", "description": "说明", "url": "https://www.bilibili.com/video/BV1",
            "duration": 30}

    def _build(self, saved, asr=None, opts=None, run=None):
        opts = opts or WorkflowOptions(langs=["vi"])
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
             mock.patch.object(quy_trinh.lib, "get_cues", return_value=saved), \
             mock.patch.object(quy_trinh, "_stt_ready", return_value=True), \
             mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tiêu đề", "Mô tả", [])), \
             mock.patch.object(quy_trinh, "_transcribe_item", return_value=asr or (None, None)) as tr, \
             mock.patch.object(quy_trinh, "_detect_language", side_effect=AssertionError("không được nhận ngôn ngữ riêng")):
            req, info = quy_trinh._build_request(dict(self.ITEM), opts, run)
        return req, info, tr

    def test_saved_cues_skip_transcription_and_language_detection(self):
        req, info, tr = self._build(("zh", CUES))
        tr.assert_not_called()
        self.assertEqual(req.cues, CUES)
        self.assertEqual(info["det"]["lang"], "zh")
        self.assertTrue(info["dropOrig"])                          # tiếng Trung: bỏ tiếng gốc như trước

    def test_without_saved_cues_transcribes_once_here(self):
        req, info, tr = self._build(None, asr=("zh", CUES))
        tr.assert_called_once()
        self.assertEqual(tr.call_args.args[0], "a1")
        self.assertEqual(tr.call_args.args[2], "zh")                 # không chỉ rõ: gợi ý theo nền tảng (Bilibili = tiếng Trung)
        self.assertEqual(req.cues, CUES)
        self.assertEqual(req.src_lang, "zh")

    def test_user_chosen_language_is_the_whisper_hint(self):
        opts = WorkflowOptions(langs=["vi"], src_lang="zh")
        _, info, tr = self._build(None, asr=("zh", CUES), opts=opts)
        self.assertEqual(tr.call_args.args[2], "zh")
        self.assertEqual(info["det"]["by"], "bạn chọn")


class TranscribeItemTest(unittest.TestCase):
    def test_saves_cues_registers_cancel_handle_and_cleans_up(self):
        run = {"cancel": False}
        seen = {}

        def fake_transcribe(job, src, lo, hi, lang):
            seen["pre"] = run.get("pre_job")
            seen["lang"] = lang
            return "zh", CUES
        with mock.patch.object(quy_trinh, "_transcribe", side_effect=fake_transcribe), \
             mock.patch.object(quy_trinh.lib, "save_cues") as save:
            out = quy_trinh._transcribe_item("a1", "/x/a.m4a", "zh", run)
        self.assertEqual(out, ("zh", CUES))
        self.assertIsNotNone(seen["pre"])                          # có tay nắm để huỷ trong lúc nhận dạng
        self.assertNotIn("pre_job", run)
        self.assertEqual(seen["lang"], "zh")
        save.assert_called_once_with("a1", "zh", CUES, by="asr")

    def test_cancel_run_marks_the_pre_job(self):
        pre = {"cancel": False}
        run = {"cancel": False, "pre_job": pre}
        with mock.patch.dict(quy_trinh._runs, {"w1": run}), mock.patch.object(quy_trinh, "_active", "w1"):
            self.assertTrue(quy_trinh.cancel_run("w1"))
        self.assertTrue(run["cancel"])
        self.assertTrue(pre["cancel"])


if __name__ == "__main__":
    unittest.main()
