"""Mã hoá mp3 và m4a của một ngôn ngữ CÙNG LÚC (11/12/2026, `long_tieng._ma_hoa_song_song`): mỗi bộ mã hoá chỉ dùng một luồng CPU nên chạy nối tiếp là
phí ~nửa thời gian của bước này (đo trên video 3 giờ: ~5 phút nối tiếp)."""

from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.giong_noi.services import long_tieng

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, ff


class MaHoaSongSongTest(unittest.TestCase):
    def test_hai_lenh_chay_chong_len_nhau(self):
        dang_chay, cung_luc = [], []
        khoa = threading.Lock()

        def run(lenh, check=False, capture_output=False):
            with khoa:
                dang_chay.append(lenh[0])
                cung_luc.append(len(dang_chay))
            time.sleep(0.3)
            with khoa:
                dang_chay.remove(lenh[0])
            return subprocess.CompletedProcess(lenh, 0, b"", b"")
        with mock.patch.object(long_tieng.subprocess, "run", run):
            bat_dau = time.time()
            long_tieng._ma_hoa_song_song([["mp3"], ["m4a"]])
        self.assertEqual(max(cung_luc), 2, "hai lệnh phải chạy cùng lúc")
        self.assertLess(time.time() - bat_dau, 0.55)

    def test_lenh_loi_thi_nem_loi_nhu_check_true(self):
        def run(lenh, check=False, capture_output=False):
            if lenh[0] == "m4a":
                raise subprocess.CalledProcessError(1, lenh, b"", b"aac hong")
            return subprocess.CompletedProcess(lenh, 0, b"", b"")
        with mock.patch.object(long_tieng.subprocess, "run", run):
            with self.assertRaises(subprocess.CalledProcessError):
                long_tieng._ma_hoa_song_song([["mp3"], ["m4a"]])

    def test_mot_lenh_thi_chay_thang(self):
        da_chay = []
        with mock.patch.object(long_tieng.subprocess, "run", lambda lenh, **kw: da_chay.append(lenh)):
            long_tieng._ma_hoa_song_song([["mp3"]])
        self.assertEqual(da_chay, [["mp3"]])

    @unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
    def test_ffmpeg_that_ra_du_hai_file(self):
        with tempfile.TemporaryDirectory() as d:
            wav, mp3, m4a = Path(d) / "vi.wav", Path(d) / "vi.mp3", Path(d) / "vi.m4a"
            ff("-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-ac", "1", "-ar", "24000", str(wav))
            goc = [long_tieng.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav)]
            long_tieng._ma_hoa_song_song([goc + ["-c:a", "libmp3lame", "-q:a", "3", str(mp3)], goc + ["-c:a", "aac", "-b:a", "128k", str(m4a)]])
            for f in (mp3, m4a):
                self.assertAlmostEqual(long_tieng._do_file(str(f))["duration"], 3.0, delta=0.15)


if __name__ == "__main__":
    unittest.main()
