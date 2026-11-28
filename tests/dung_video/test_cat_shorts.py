"""Cắt bản Shorts từ thành phẩm dài (`dung_video/services/cat_shorts.py`, 28/11/2026)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.dung_video.services import cat_shorts as cs


class HamThuanTest(unittest.TestCase):
    def test_doc_do_on(self):
        chu = ("frame:0    pts:0       pts_time:0\nlavfi.astats.Overall.RMS_level=-23.5\n"
               "frame:1    pts:8000    pts_time:1\nlavfi.astats.Overall.RMS_level=-inf\n"
               "frame:2    pts:16000   pts_time:2\nlavfi.astats.Overall.RMS_level=-12.25\n")
        self.assertEqual(cs.doc_do_on(chu), [-23.5, cs.IM_LANG, -12.25])

    def test_chon_cua_so_on_nhat_trong_khoang_cho_phep(self):
        do_on = [-40.0] * 100
        for s in range(60, 70):
            do_on[s] = -10.0
        self.assertEqual(cs.chon_doan(do_on, 100, 10), 60.0)
        do_on[1:11] = [0.0] * 10                                     # đoạn ồn nhất nằm trong 5% đầu (giới thiệu): không được chọn
        self.assertEqual(cs.chon_doan(do_on, 100, 10), 60.0)

    def test_khong_du_so_lieu_thi_lay_mac_dinh(self):
        self.assertEqual(cs.chon_doan([], 1000, 50), 300.0)
        self.assertEqual(cs.chon_doan([-20.0] * 30, 1000, 50), 300.0, "ít hơn một cửa sổ")

    def test_lenh_cat_theo_kho_video(self):
        ngang = " ".join(cs.lenh_cat(Path("a.mp4"), Path("b.mp4"), 12.5, 50, 1920, 1080))
        self.assertIn("boxblur", ngang, "video ngang: nền mờ, không cắt mất hình")
        self.assertIn("-ss 12.500", ngang)
        self.assertIn("-crf 20", ngang)
        doc = " ".join(cs.lenh_cat(Path("a.mp4"), Path("b.mp4"), 0, 50, 720, 1280))
        self.assertIn("pad=1080:1920", doc)
        self.assertNotIn("boxblur", doc)


class BanFacebookTest(unittest.TestCase):
    def test_diem_lang_gan_moc(self):
        do_on = [-20.0] * 60                                         # 60 giây quanh mốc, bắt đầu ở giây 870 (mốc 900 = 15 phút)
        do_on[40:42] = [-60.0, -60.0]                                # lặng ở giây 910–912
        self.assertEqual(cs.diem_lang(do_on, 870, 900), 911.0)
        do_on[20:22] = [-60.0, -60.0]                                # cùng độ lặng ở giây 890–892 (cách mốc 9 giây, chỗ kia 11 giây): chọn chỗ gần mốc hơn
        self.assertEqual(cs.diem_lang(do_on, 870, 900), 891.0)
        do_on[28:30] = [-60.0, -60.0]                                # lặng ngay cạnh mốc: được ưu tiên
        self.assertEqual(cs.diem_lang(do_on, 870, 900), 899.0)
        self.assertIsNone(cs.diem_lang([-20.0], 870, 900))

    def test_lenh_cat_dau_chep_luong(self):
        lenh = " ".join(cs.lenh_cat_dau(Path("a.mp4"), Path("b.mp4"), 911.0))
        self.assertIn("-c copy", lenh)
        self.assertIn("-t 911.000", lenh)
        self.assertNotIn("-ss", lenh, "luôn từ đầu video")

    def test_thanh_pham_ngan_thi_khong_cat(self):
        with self.assertRaises(ValueError):
            cs.cat_dau(Path("a.mp4"), Path("b.mp4"), 15, 15 * 60 + 30)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "cần ffmpeg")
class CatThatTest(unittest.TestCase):
    def test_cat_dau_ket_thuc_o_cho_lang(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "dai.mp4", Path(tmp) / "fb.mp4"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=180",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=180", "-filter_complex",
                            "[1:a]volume='if(between(t,70,72),0,1)':eval=frame[a]", "-map", "0:v", "-map", "[a]",
                            "-c:v", "libx264", "-preset", "ultrafast", "-g", "25", "-c:a", "aac", str(src)], check=True)
            kq = cs.cat_dau(src, dst, 1, 180.0)
            self.assertEqual(kq["cach"], "cho_lang")
            self.assertTrue(70 <= kq["den"] <= 72, kq)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dst)],
                                       capture_output=True, text=True, check=True).stdout)
            self.assertAlmostEqual(dur, kq["den"], delta=1.5)

    def test_cat_video_ngang_thanh_doc_9_16_dung_doan_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "dai.mp4", Path(tmp) / "shorts.mp4"
            # 60 giây, tiếng nhỏ, riêng giây 40–50 to hơn hẳn
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=60",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=60", "-filter_complex",
                            "[1:a]volume='if(between(t,40,50),1,0.02)':eval=frame[a]", "-map", "0:v", "-map", "[a]",
                            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(src)], check=True)
            kq = cs.cat(src, dst, 10, 60.0, 640, 360)
            self.assertEqual((kq["giay"], kq["cach"]), (10, "am_luong"))
            self.assertTrue(39 <= kq["tu"] <= 41, kq)
            p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_type:format=duration", "-of", "json", str(dst)],
                                          capture_output=True, text=True, check=True).stdout)
            v = next(s for s in p["streams"] if s["codec_type"] == "video")
            self.assertEqual((v["width"], v["height"]), (1080, 1920))
            self.assertTrue(any(s["codec_type"] == "audio" for s in p["streams"]))
            self.assertAlmostEqual(float(p["format"]["duration"]), 10, delta=0.5)


if __name__ == "__main__":
    unittest.main()
