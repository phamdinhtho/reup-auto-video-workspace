"""Bản xem H.264 cho video HEVC/AV1 (kho_video/services/ban_xem_h264.py)."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from backend.kho_video.services import ban_xem_h264 as ban_xem

PROBE = """Input #0, mov,mp4, from 'x.mp4':
  Stream #0:0[0x1](und): Video: {codec} (Main) (hvc1 / 0x31637668), yuv420p, 1440x1080, 260 kb/s
  Stream #0:1[0x2](und): Audio: aac (LC), 44100 Hz, stereo
"""


class BanXemH264Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "dub.mp4"
        self.src.write_bytes(b"fake")
        self.patches = [
            mock.patch.object(ban_xem, "FFMPEG", "ffmpeg"),
            mock.patch.object(ban_xem, "THU_MUC_BAN_XEM", self.dir / "web"),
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

    def test_doc_duoc_ma_codec(self):
        run, _ = self._run("hevc")
        with mock.patch.object(ban_xem.subprocess, "run", run):
            self.assertEqual(ban_xem.ma_codec_hinh(self.src), "hevc")

    def test_h264_duoc_tra_nguyen_ban(self):
        run, calls = self._run("h264")
        with mock.patch.object(ban_xem.subprocess, "run", run):
            self.assertEqual(ban_xem.tao_ban_xem_h264(self.src), self.src)
        self.assertEqual(len(calls), 1)    # chỉ dò codec, không dựng gì

    def test_hevc_chi_chuyen_ma_mot_lan_va_luu_bo_nho(self):
        run, calls = self._run("hevc")
        with mock.patch.object(ban_xem.subprocess, "run", run):
            first = ban_xem.tao_ban_xem_h264(self.src)
            second = ban_xem.tao_ban_xem_h264(self.src)
        self.assertNotEqual(first, self.src)
        self.assertTrue(first.is_file())
        self.assertEqual(first, second)
        build = [c for c in calls if c[-1].endswith(".part.mp4")]
        self.assertEqual(len(build), 1)
        self.assertIn("libx264", build[0])
        self.assertEqual(self.src.read_bytes(), b"fake")   # file gốc không bị đổi

    def test_chuyen_ma_that_bai_thi_dung_file_goc(self):
        run, _ = self._run("av1", produce=False)
        with mock.patch.object(ban_xem.subprocess, "run", run):
            self.assertEqual(ban_xem.tao_ban_xem_h264(self.src), self.src)
        self.assertFalse(list((self.dir / "web").glob("*.part.mp4")))

    def test_khong_co_ffmpeg_thi_tra_file_goc(self):
        with mock.patch.object(ban_xem, "FFMPEG", None):
            self.assertEqual(ban_xem.tao_ban_xem_h264(self.src), self.src)

    def test_bo_nho_dem_duoc_gioi_han(self):
        web = self.dir / "web"
        web.mkdir()
        for so in range(ban_xem.SO_BAN_XEM_TOI_DA + 5):
            (web / f"{so:02d}.mp4").write_bytes(b"x")
        ban_xem._don_bo_nho_ban_xem()
        self.assertLessEqual(len(list(web.glob("*.mp4"))), ban_xem.SO_BAN_XEM_TOI_DA)


if __name__ == "__main__":
    unittest.main()
