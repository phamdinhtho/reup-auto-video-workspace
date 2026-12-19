"""Chất lượng đầu ra của pipeline lồng tiếng: dòng đọc lỗi, chuẩn hoá âm lượng, khung hình xuất của chỉnh sửa tự động,
và JS runtime cho yt-dlp."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.giong_noi.services import long_tieng
from backend.tai_ve.services import nen_tang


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


class LocChuanHoaTest(unittest.TestCase):
    """Chuẩn hoá âm lượng (B3 của docs/memory/toi-uu-quy-trinh.md): đo bằng `ebur128` rồi áp MỘT mức tăng cố định ngay trong lệnh mã hoá mp3/m4a,
    không còn lượt `loudnorm` ghi lại cả file wav."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.wav = Path(self._tmp.name) / "vi.wav"
        self.wav.write_bytes(b"original")

    @staticmethod
    def _kq(do, rc=0):
        """Kết quả của ffmpeg giả: bản tóm tắt `ebur128` ghi ở stderr."""
        loi = f"[Parsed_ebur128_0 @ 0x1] Summary:\n\n  Integrated loudness:\n    I:         {do} LUFS\n    Threshold: -44.0 LUFS\n\n  Loudness range:\n    LRA:         0.5 LU\n"
        return subprocess.CompletedProcess([], rc, stdout="", stderr=loi)

    def _loc(self, kq, target=-16.0):
        with mock.patch.object(long_tieng, "LOUDNESS_TARGET", target), mock.patch.object(long_tieng.subprocess, "run", return_value=kq) as run:
            return long_tieng._loc_chuan_hoa(self.wav), run

    def test_gain_is_target_minus_measured_and_limiter_does_not_auto_level(self):
        loc, run = self._loc(self._kq("-26.0"))
        self.assertEqual(loc, ["-af", "volume=10.00dB,alimiter=limit=0.84:level=0"])
        self.assertIn("ebur128=framelog=quiet", run.call_args.args[0])            # chỉ đo, không ghi file nào
        self.assertEqual(self.wav.read_bytes(), b"original")
        # `level=0` là bắt buộc: alimiter mặc định tự nâng mức lên 0 dB (đã đo -33,3 → -31,8 LUFS), làm lệch độ to đích đúng 1/limit
        self.assertIn("level=0", loc[1])
        self.assertEqual(self._loc(self._kq("-10.5"))[0][1].split(",")[0], "volume=-5.50dB")      # to quá thì giảm

    def test_gain_is_clamped(self):
        self.assertTrue(self._loc(self._kq("-55.0"))[0][1].startswith("volume=24.00dB"))            # quá nhỏ: tối đa +24 dB
        self.assertTrue(self._loc(self._kq("20.0"))[0][1].startswith("volume=-24.00dB"))            # quá to: tối đa -24 dB

    def test_silent_unmeasurable_or_already_right_keeps_the_level(self):
        self.assertEqual(self._loc(self._kq("-70.0"))[0], [])                     # im lặng (ebur128 chặn ở -70): đừng khuếch đại tiếng ồn nền
        self.assertEqual(self._loc(self._kq("-16.02"))[0], [])                    # đã đúng mức: khỏi thêm bộ lọc
        self.assertEqual(self._loc(self._kq("-26.0", rc=1))[0], [])               # ffmpeg lỗi
        self.assertEqual(self._loc(subprocess.CompletedProcess([], 0, stdout="", stderr="Summary:\n    I:         -inf LUFS\n"))[0], [])   # im lặng hoàn toàn
        self.assertEqual(self._loc(subprocess.CompletedProcess([], 0, stdout="", stderr="không có dòng kết quả"))[0], [])
        with mock.patch.object(long_tieng, "LOUDNESS_TARGET", -16.0), mock.patch.object(long_tieng.subprocess, "run", side_effect=OSError("không chạy được")):
            self.assertEqual(long_tieng._loc_chuan_hoa(self.wav), [])

    def test_target_follows_the_setting_and_off_does_not_even_measure(self):
        self.assertTrue(self._loc(self._kq("-26.0"), target=-23.0)[0][1].startswith("volume=3.00dB"))
        loc, run = self._loc(self._kq("-26.0"), target=0.0)
        self.assertEqual(loc, [])
        run.assert_not_called()

    @unittest.skipUnless(long_tieng.FFMPEG, "cần ffmpeg")
    def test_real_ffmpeg_lands_within_one_lu_of_the_target_after_the_mp3_encode(self):
        """Chạy ffmpeg thật như `_run_dub_job`: đo, áp mức tăng trong lệnh mã hoá mp3, rồi ĐO LẠI file mp3 (cả khi cần tăng lẫn khi cần giảm)."""
        for bien_do in ("0.05", "0.9"):                                          # ~ -33 LUFS (cần tăng) và ~ -9 LUFS (cần giảm)
            with self.subTest(bien_do=bien_do):
                wav = Path(self._tmp.name) / f"mau{bien_do}.wav"
                mp3 = Path(self._tmp.name) / f"mau{bien_do}.mp3"
                subprocess.run([long_tieng.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                                f"aevalsrc='{bien_do}*sin(2*PI*220*t)*(0.5+0.5*sin(2*PI*0.7*t))':s=44100:d=30", "-ac", "2", "-ar", "44100", str(wav)],
                               check=True, capture_output=True)
                with mock.patch.object(long_tieng, "LOUDNESS_TARGET", -16.0):
                    goc = long_tieng._do_do_to(wav)
                    loc = long_tieng._loc_chuan_hoa(wav)
                self.assertTrue(loc, f"phải có mức tăng khi gốc là {goc} LUFS")
                subprocess.run([long_tieng.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav), *loc,
                                "-c:a", "libmp3lame", "-q:a", "3", str(mp3)], check=True, capture_output=True)
                sau = long_tieng._do_do_to(mp3)
                self.assertIsNotNone(sau)
                self.assertAlmostEqual(sau, -16.0, delta=1.0, msg=f"gốc {goc} LUFS → sau chuẩn hoá {sau} LUFS")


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

    def test_bat_pot_thi_noi_thoi_gian_cho_cua_plugin(self):
        """Lần chạy nguội của `generate_once.js --version` từng vượt 15 giây mặc định làm hỏng cả lần phân tích (19/12/2026)."""
        from yt_dlp.extractor.youtube.pot._registry import _pot_providers
        with tempfile.TemporaryDirectory() as tmp:
            server = self._build(tmp)
            with mock.patch.dict(os.environ, {"BGUTIL_SERVER_HOME": str(server)}), \
                 mock.patch.object(nen_tang, "_da_noi_thoi_gian_pot", False):
                nen_tang.tuy_chon_pot()
        script = [c for c in _pot_providers.value.values() if hasattr(c, "_GET_SCRIPT_VSN_TIMEOUT")]
        if not script:
            self.skipTest("chưa cài plugin bgutil")
        for lop in script:
            self.assertGreaterEqual(lop._GET_SCRIPT_VSN_TIMEOUT, nen_tang.POT_CHO_KIEM_PHIEN_BAN)
            self.assertGreaterEqual(lop._GETPOT_TIMEOUT, nen_tang.POT_CHO_SINH_TOKEN)

    def test_only_youtube_gets_it(self):
        with mock.patch.object(nen_tang, "tuy_chon_pot", return_value={"extractor_args": {"x": {}}}), \
             mock.patch.object(nen_tang, "tuy_chon_js_runtime", return_value={}), mock.patch.object(nen_tang, "tuy_chon_cookie", return_value={}):
            self.assertIn("extractor_args", nen_tang.tuy_chon_ytdlp("YouTube"))
            self.assertNotIn("extractor_args", nen_tang.tuy_chon_ytdlp("Bilibili"))


if __name__ == "__main__":
    unittest.main()
