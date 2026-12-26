"""Cắt đoạn kết thẻ kênh của Bilibili: dò điểm cắt (`doan_ket`), loại lời của đoạn kết và dừng video ở điểm cắt khi dựng."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.dung_video.services import doan_ket
from backend.giong_noi.services import long_tieng
from backend.shared.tac_vu import co_so_tac_vu

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

FFMPEG = shutil.which("ffmpeg")
HZ = doan_ket.KHUNG_MOI_GIAY


def ty_le(co_chu: int, den: int) -> list:
    """Tỉ lệ đen của các khung: `co_chu` khung hình thường rồi `den` khung gần đen."""
    return [0.1] * co_chu + [0.97] * den


class DiemCatTuTyLe(unittest.TestCase):
    def test_thay_the_ket_o_cuoi(self):
        # 100 khung hình thường (10 giây) rồi 12 khung đen (1,2 giây) tới hết video dài 11,2 giây tính từ đầu cửa sổ
        cat = doan_ket.diem_cat_tu_ty_le(ty_le(100, 12), 111.2, 100.0)
        self.assertAlmostEqual(cat, 110.0 - doan_ket.LE_AN_TOAN, places=2)

    def test_khong_co_doan_den_o_cuoi(self):
        self.assertIsNone(doan_ket.diem_cat_tu_ty_le(ty_le(100, 0), 110.0, 100.0))
        self.assertIsNone(doan_ket.diem_cat_tu_ty_le([], 110.0, 100.0))

    def test_den_qua_ngan_hoac_qua_dai_thi_de_nguyen(self):
        self.assertIsNone(doan_ket.diem_cat_tu_ty_le(ty_le(100, 2), 110.2, 100.0))                # 0,2 giây: chỉ là khung đen cuối
        self.assertIsNone(doan_ket.diem_cat_tu_ty_le(ty_le(20, 80), 110.0, 100.0))                # 8 giây: có thể là cả đoạn tối của video
        self.assertIsNone(doan_ket.diem_cat_tu_ty_le(ty_le(0, 100), 110.0, 100.0))                # đen suốt cửa sổ: không thấy chỗ bắt đầu

    def test_mot_khung_lac_giua_doan_den_khong_cat_dut(self):
        t = ty_le(100, 12)
        t[106] = 0.3                                                                               # nháy sáng một khung giữa đoạn đen
        self.assertAlmostEqual(doan_ket.diem_cat_tu_ty_le(t, 111.2, 100.0), 110.0 - doan_ket.LE_AN_TOAN, places=2)


@unittest.skipUnless(FFMPEG, "máy không có ffmpeg")
class TimDiemCatBangFfmpeg(unittest.TestCase):
    def video(self, d: Path, giay_den: float, giay_chinh: float = 24.0) -> Path:
        out = d / f"v_{giay_den}.mp4"
        loc = "[0:v][1:v]concat=n=2:v=1:a=0[o]" if giay_den else "[0:v]null[o]"
        cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size=360x640:rate=25:duration={giay_chinh}"]
        if giay_den:        # thẻ kết giả: nền đen, một chấm sáng nhỏ ở giữa như ảnh đại diện
            cmd += ["-f", "lavfi", "-i", f"color=black:size=360x640:rate=25:duration={giay_den}"]
        cmd += ["-filter_complex", loc + (";[o]drawbox=x=160:y=280:w=40:h=40:color=white:t=fill:enable='gte(t,%s)'[o2]" % giay_chinh if giay_den else ""),
                "-map", "[o2]" if giay_den else "[o]", "-pix_fmt", "yuv420p", str(out)]
        subprocess.run(cmd, check=True)
        return out

    def test_tim_dung_diem_cat(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(Path(d), 1.2)
            cat = doan_ket.tim_diem_cat(str(v), 24.0 + 1.2)
            self.assertIsNotNone(cat)
            self.assertAlmostEqual(cat, 24.0 - doan_ket.LE_AN_TOAN, delta=0.2)

    def test_video_khong_co_thẻ_ket_thi_khong_cat(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(Path(d), 0.0)
            self.assertIsNone(doan_ket.tim_diem_cat(str(v), 24.0))

    def test_video_qua_ngan_hoac_file_hong(self):
        self.assertIsNone(doan_ket.tim_diem_cat("khong_co_file.mp4", 120.0))
        self.assertIsNone(doan_ket.tim_diem_cat("x.mp4", 5.0))


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class CatKhiDung(DubEnvCase):
    def chay(self, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh", langs=["vi"],
                     keep_original=False, render=True, name="thu", duration=6, **kw)
        return self.wait_job(long_tieng.create_dub_job(req))

    def test_video_dung_o_diem_cat(self):
        job = self.chay(cut_end=4.0)
        self.assertEqual(job["status"], "done", job.get("error"))
        info = co_so_tac_vu._do_file(str(job["files"]["video"][0]))
        self.assertAlmostEqual(info["duration"], 4.0, delta=0.2)
        self.assertLess(job["result"]["qc"]["duration"], 4.3)

    def test_khong_cat_thi_giu_nguyen_do_dai(self):
        job = self.chay()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertAlmostEqual(co_so_tac_vu._do_file(str(job["files"]["video"][0]))["duration"], 6.0, delta=0.3)


if __name__ == "__main__":
    unittest.main()
