"""ffprobe đọc file có metadata tiếng Trung (tiêu đề video Bilibili): trên Windows bảng mã mặc định cp1252 từng làm hỏng
bước đọc thông tin (snapwc báo "file không đọc được bằng ffprobe", Meta AI báo lỗi thời lượng)."""

from pathlib import Path
import tempfile
import unittest

from backend.shared.tac_vu import co_so_tac_vu
from backend.tai_ve.services import snap_wc
from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, ff

TIEU_DE = "兰州马拉松！1500米海拔亚高原，高温、高原还碰上大雨"


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class MetadataTiengTrungTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.file = Path(self._tmp.name) / "v.mp4"
        ff("-f", "lavfi", "-i", "color=c=black:s=160x90:d=1", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1",
           "-c:v", "libx264", "-c:a", "aac", "-metadata", "title=" + TIEU_DE, "-metadata", "comment=" + TIEU_DE * 20, str(self.file))

    def test_snapwc_probe_reads_a_file_with_chinese_metadata(self):
        info = snap_wc.probe(self.file)
        self.assertTrue(info["has_video"] and info["has_audio"])
        self.assertAlmostEqual(info["duration"], 1.0, delta=0.3)

    def test_do_file_reads_a_file_with_chinese_metadata(self):
        info = co_so_tac_vu._do_file(str(self.file))
        self.assertTrue(info["has_video"] and info["has_audio"])
