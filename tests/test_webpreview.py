"""Bản xem thử H.264 cho video HEVC/AV1 (services/webpreview.py)."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from backend.services import webpreview

PROBE = """Input #0, mov,mp4, from 'x.mp4':
  Stream #0:0[0x1](und): Video: {codec} (Main) (hvc1 / 0x31637668), yuv420p, 1440x1080, 260 kb/s
  Stream #0:1[0x2](und): Audio: aac (LC), 44100 Hz, stereo
"""


class WebPreviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "dub.mp4"
        self.src.write_bytes(b"fake")
        self.patches = [
            mock.patch.object(webpreview, "FFMPEG", "ffmpeg"),
            mock.patch.object(webpreview, "WEB_DIR", self.dir / "web"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def _run(self, codec, produce=True):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if "-i" in cmd and cmd[-1].endswith(".part.mp4"):    # lệnh dựng bản xem thử
                if produce:
                    Path(cmd[-1]).write_bytes(b"h264")
                return SimpleNamespace(returncode=0 if produce else 1, stderr="", stdout="")
            return SimpleNamespace(returncode=1, stderr=PROBE.format(codec=codec), stdout="")   # lệnh dò codec
        return fake_run, calls

    def test_parses_codec(self):
        run, _ = self._run("hevc")
        with mock.patch.object(webpreview.subprocess, "run", run):
            self.assertEqual(webpreview.video_codec(self.src), "hevc")

    def test_h264_is_returned_as_is(self):
        run, calls = self._run("h264")
        with mock.patch.object(webpreview.subprocess, "run", run):
            self.assertEqual(webpreview.ensure(self.src), self.src)
        self.assertEqual(len(calls), 1)    # chỉ dò codec, không dựng gì

    def test_hevc_is_transcoded_once_and_cached(self):
        run, calls = self._run("hevc")
        with mock.patch.object(webpreview.subprocess, "run", run):
            first = webpreview.ensure(self.src)
            second = webpreview.ensure(self.src)
        self.assertNotEqual(first, self.src)
        self.assertTrue(first.is_file())
        self.assertEqual(first, second)
        build = [c for c in calls if c[-1].endswith(".part.mp4")]
        self.assertEqual(len(build), 1)
        self.assertIn("libx264", build[0])
        self.assertEqual(self.src.read_bytes(), b"fake")   # file gốc không bị đổi

    def test_failed_transcode_falls_back_to_original(self):
        run, _ = self._run("av1", produce=False)
        with mock.patch.object(webpreview.subprocess, "run", run):
            self.assertEqual(webpreview.ensure(self.src), self.src)
        self.assertFalse(list((self.dir / "web").glob("*.part.mp4")))

    def test_no_ffmpeg_returns_original(self):
        with mock.patch.object(webpreview, "FFMPEG", None):
            self.assertEqual(webpreview.ensure(self.src), self.src)

    def test_cache_is_pruned(self):
        web = self.dir / "web"
        web.mkdir()
        for i in range(webpreview.MAX_CACHE_FILES + 5):
            (web / f"{i:02d}.mp4").write_bytes(b"x")
        webpreview._prune()
        self.assertLessEqual(len(list(web.glob("*.mp4"))), webpreview.MAX_CACHE_FILES)


if __name__ == "__main__":
    unittest.main()
