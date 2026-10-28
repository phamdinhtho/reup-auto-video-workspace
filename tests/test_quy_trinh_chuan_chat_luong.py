"""Chất lượng đầu ra của pipeline lồng tiếng: dòng đọc lỗi, chuẩn hoá âm lượng, khung hình xuất của chỉnh sửa tự động,
và JS runtime cho yt-dlp."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.mo_hinh import AutoEdit
from backend.services.giong_noi import long_tieng
from backend.services.tai_ve import nen_tang


class TtsFailuresTest(unittest.TestCase):
    def test_lines_without_words_are_not_failures(self):
        texts = ["Xin chào", "♪", "…", "你好", "ok"]
        paths = ["a.mp3", None, None, None, "e.mp3"]
        self.assertEqual(long_tieng._tts_failures(texts, paths), (1, 3))   # chỉ "你好" là dòng có chữ mà không đọc được

    def test_all_read(self):
        self.assertEqual(long_tieng._tts_failures(["a", "b"], ["1", "2"]), (0, 2))

    def test_threshold_is_a_fraction_of_speakable_lines(self):
        failed, speakable = 1, 20
        self.assertFalse(failed > speakable * long_tieng.TTS_MAX_FAIL)     # 5% thì chấp nhận, ghi cảnh báo
        failed, speakable = 3, 20
        self.assertTrue(failed > speakable * long_tieng.TTS_MAX_FAIL)      # 15% thì lỗi
        failed, speakable = 1, 5
        self.assertTrue(failed > speakable * long_tieng.TTS_MAX_FAIL)      # video ngắn: thiếu 1/5 dòng cũng là lỗi


class LoudnessTargetTest(unittest.TestCase):
    def _with(self, value):
        with mock.patch.dict(os.environ, {"DUB_LOUDNESS": value}):
            return long_tieng._loudness_target()

    def test_default_and_off(self):
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop("DUB_LOUDNESS", None)
            self.assertEqual(long_tieng._loudness_target(), -16.0)
        self.assertEqual(self._with("0"), 0.0)

    def test_bad_value_falls_back_and_range_is_clamped(self):
        self.assertEqual(self._with("abc"), -16.0)
        self.assertEqual(self._with("-23"), -23.0)
        self.assertEqual(self._with("-100"), -40.0)
        self.assertEqual(self._with("5"), -8.0)


class NormalizeLoudnessTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.wav = Path(self._tmp.name) / "vi.wav"
        self.wav.write_bytes(b"original")

    def test_replaces_file_with_normalized_one(self):
        def fake_run(cmd, **kw):
            Path(cmd[-1]).write_bytes(b"normalized")
            return subprocess.CompletedProcess(cmd, 0)
        with mock.patch.object(long_tieng, "LOUDNESS_TARGET", -16.0), mock.patch.object(long_tieng.subprocess, "run", side_effect=fake_run) as run:
            long_tieng._normalize_loudness(self.wav)
        self.assertEqual(self.wav.read_bytes(), b"normalized")
        self.assertIn("loudnorm=I=-16:TP=-1.5:LRA=11", run.call_args.args[0])
        self.assertEqual([p.name for p in self.wav.parent.iterdir()], ["vi.wav"])

    def test_failure_keeps_original(self):
        def fake_run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1)
        with mock.patch.object(long_tieng, "LOUDNESS_TARGET", -16.0), mock.patch.object(long_tieng.subprocess, "run", side_effect=fake_run):
            long_tieng._normalize_loudness(self.wav)
        self.assertEqual(self.wav.read_bytes(), b"original")
        self.assertEqual([p.name for p in self.wav.parent.iterdir()], ["vi.wav"])

    def test_off_does_nothing(self):
        with mock.patch.object(long_tieng, "LOUDNESS_TARGET", 0.0), mock.patch.object(long_tieng.subprocess, "run") as run:
            long_tieng._normalize_loudness(self.wav)
        run.assert_not_called()


class AutoEditFrameTest(unittest.TestCase):
    def _run(self, cfg, width=1920, height=1080):
        with tempfile.TemporaryDirectory() as d:
            job_dir = Path(d)
            (job_dir / "out.mp4").write_bytes(b"x")
            seen = {}

            def fake_build(jd, req, v, a, length, w, h):
                seen["req"] = req
                return ["ffmpeg"]
            proc = mock.Mock(returncode=0)
            proc.communicate.return_value = (None, "")
            files: dict = {}
            with mock.patch.object(long_tieng, "_do_file", return_value={"duration": 20, "width": width, "height": height}), \
                 mock.patch.object(long_tieng, "_build_ffmpeg", side_effect=fake_build), \
                 mock.patch.object(long_tieng, "_chay_tien_trinh", return_value=proc):
                note = long_tieng._auto_edit({"cancel": False}, job_dir, cfg, job_dir / "dub.mp4", "base", files)
            return seen.get("req"), files, note

    def test_reels_reframes_landscape_video(self):
        req, files, note = self._run(AutoEdit(format="reels", fit="crop"))
        self.assertIsNone(note)
        self.assertEqual((req.format, req.fit), ("reels", "crop"))
        self.assertIn("video-edited", files)

    def test_already_right_size_is_not_reencoded(self):
        req, files, note = self._run(AutoEdit(format="reels"), width=1080, height=1920)
        self.assertIsNone(req)
        self.assertEqual(files, {})

    def test_original_with_nothing_else_does_nothing(self):
        req, files, _ = self._run(AutoEdit())
        self.assertIsNone(req)
        self.assertEqual(files, {})

    def test_default_is_original_and_blur(self):
        cfg = AutoEdit()
        self.assertEqual((cfg.format, cfg.fit), ("original", "blur"))


class JsRuntimeOptsTest(unittest.TestCase):
    def _opts(self, platform, have):
        with mock.patch.object(nen_tang.shutil, "which", side_effect=lambda n: f"/bin/{n}" if n in have else None), \
             mock.patch.object(nen_tang, "tuy_chon_pot", return_value={}), \
             mock.patch.object(nen_tang, "tuy_chon_cookie", return_value={}):
            return nen_tang.tuy_chon_ytdlp(platform)

    def test_youtube_enables_runtimes_found_on_machine(self):
        self.assertEqual(self._opts("YouTube", {"node"}), {"js_runtimes": {"node": {}}})
        self.assertEqual(self._opts("youtube", {"deno", "node"}), {"js_runtimes": {"deno": {}, "node": {}}})

    def test_no_runtime_leaves_ytdlp_default(self):
        self.assertEqual(self._opts("YouTube", set()), {})

    def test_other_platforms_untouched(self):
        self.assertEqual(self._opts("Bilibili", {"node"}), {})

    def test_cookie_opts_still_merged(self):
        with mock.patch.object(nen_tang.shutil, "which", return_value=None), \
             mock.patch.object(nen_tang, "tuy_chon_pot", return_value={}), \
             mock.patch.object(nen_tang, "tuy_chon_cookie", return_value={"cookiefile": "x"}):
            self.assertEqual(nen_tang.tuy_chon_ytdlp("YouTube"), {"cookiefile": "x"})


class PoTokenOptsTest(unittest.TestCase):
    """Bộ tạo PO token (bgutil) chỉ bật khi script đã build, chỉ cho YouTube (xem nen_tang.tuy_chon_pot)."""

    def _build(self, tmp, co_script=True):
        server = Path(tmp) / "server"
        (server / "build").mkdir(parents=True)
        if co_script:
            (server / "build" / "generate_once.js").write_text("// giả")
        return server

    def test_enabled_by_env_when_script_is_built(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = self._build(tmp)
            with mock.patch.dict(os.environ, {"BGUTIL_SERVER_HOME": str(server)}):
                self.assertEqual(nen_tang.tuy_chon_pot(), {"extractor_args": {"youtubepot-bgutilscript": {"server_home": [str(server)]},
                                                                               "youtube": {"fetch_pot": ["always"]}}})   # thiếu fetch_pot thì client tv vẫn 403

    def test_off_when_script_not_built(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = self._build(tmp, co_script=False)
            with mock.patch.dict(os.environ, {"BGUTIL_SERVER_HOME": str(server)}):
                self.assertEqual(nen_tang.tuy_chon_pot(), {})

    def test_default_location_is_tools_folder_on_the_project_drive(self):
        with tempfile.TemporaryDirectory() as tmp:
            goc = Path(tmp)
            server = goc / "Tools" / "bgutil-pot" / "server" / "build"
            server.mkdir(parents=True)
            (server / "generate_once.js").write_text("// giả")
            fake_root = mock.Mock(anchor=str(goc))
            with mock.patch.dict(os.environ, {"BGUTIL_SERVER_HOME": ""}), mock.patch.object(nen_tang, "THU_MUC_GOC", fake_root):
                self.assertIn("youtubepot-bgutilscript", nen_tang.tuy_chon_pot()["extractor_args"])

    def test_only_youtube_gets_it(self):
        with mock.patch.object(nen_tang, "tuy_chon_pot", return_value={"extractor_args": {"x": {}}}), \
             mock.patch.object(nen_tang, "tuy_chon_js_runtime", return_value={}), mock.patch.object(nen_tang, "tuy_chon_cookie", return_value={}):
            self.assertIn("extractor_args", nen_tang.tuy_chon_ytdlp("YouTube"))
            self.assertNotIn("extractor_args", nen_tang.tuy_chon_ytdlp("Bilibili"))


if __name__ == "__main__":
    unittest.main()
