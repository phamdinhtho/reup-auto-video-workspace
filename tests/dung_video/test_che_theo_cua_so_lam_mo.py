"""Che theo lịch, chế độ làm mờ: hộp chữ ĐỨNG YÊN (chữ ở góc) không được làm ffmpeg từ chối cả lệnh.

Lỗi thật 15/11/2026 (video 1:14:42, che chữ 3 góc + logo + watermark): `bo_loc` thu vùng bao về ~3 điểm rồi `boxblur=1:1`, ffmpeg báo
"Invalid chroma_param radius value 1" rồi "Nothing was written into output file ... received no packets"; trang Kết quả chỉ thấy đuôi stderr
nên không biết nguyên nhân. Kiểm cả bộ rút gọn lỗi ffmpeg (`tom_tat_loi_ffmpeg`)."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from backend.dung_video.models.chinh_sua import EditJob, EditRegion
from backend.dung_video.services import bien_tap, che_theo_cua_so as ctcs
from backend.shared.constants.cau_hinh import FFMPEG
from backend.shared.tac_vu.co_so_tac_vu import tom_tat_loi_ffmpeg

RONG, CAO = 1920, 1078          # đúng cỡ video lỗi (Bilibili 1920x1078)


def _vung_dung_yen(cao_px: int, giay: float = 2.0) -> EditRegion:
    h = cao_px / CAO
    return EditRegion(x=0.02, y=0.03, w=0.2, h=h, mode="blur", windows=[[0.0, giay, 0.02, 0.03, 0.2, h]])


class BoLocTest(unittest.TestCase):
    def _lop(self, vung):
        with tempfile.TemporaryDirectory() as d:
            lop = ctcs.chuan_bi(vung, RONG, CAO, 0.0, 2.0, Path(d))
        lop["i_mat_na"] = 3
        return lop

    def test_hop_dung_yen_nho_khong_dung_boxblur(self):
        for cao_px in (20, 26, 32, 40, 60):
            lop = self._lop(_vung_dung_yen(cao_px))
            loc = ";".join(ctcs.bo_loc(lop, "[0:v:0]", "[r0]", "z0"))
            f = lop["he_so"]
            nho = min(max(2, lop["w"] // f), max(2, lop["h"] // f))
            self.assertLess(nho, ctcs.BOXBLUR_CANH_TOI_THIEU, f"hộp {cao_px}px: trường hợp này phải là trường hợp từng lỗi")
            self.assertNotIn("boxblur", loc, f"hộp {cao_px}px")
            self.assertIn(f"crop={lop['w']}:{lop['h']}:{lop['x']}:{lop['y']},scale=", loc)

    def test_vung_bao_lon_giu_nguyen_chuoi_loc_cu(self):
        """Vùng bao cao hơn nhiều so với hộp chữ (chữ di chuyển, phần 1 của video lỗi vẫn chạy được) cho đúng chuỗi lọc như trước khi sửa."""
        h = 30 / CAO
        vung = EditRegion(x=0.02, y=0.03, w=0.2, h=0.3, mode="blur",
                          windows=[[0.0, 1.0, 0.02, 0.03, 0.2, h], [1.0, 2.0, 0.02, 0.25, 0.2, h]])
        lop = self._lop(vung)
        f, w, hh = lop["he_so"], lop["w"], lop["h"]
        cu = f"scale={max(2, w // f)}:{max(2, hh // f)},boxblur=1:1,scale={w}:{hh}:flags=bilinear"
        self.assertIn(cu, ";".join(ctcs.bo_loc(lop, "[0:v:0]", "[r0]", "z0")))


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class FfmpegThatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.src = cls.dir / "src.mp4"
        # Hình nhiều chi tiết ở MỌI chỗ (lưới dày, để thấy mờ hay không; góc trái trên của testsrc2 vốn là mảng phẳng) + tiếng, cùng cỡ với video lỗi
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={RONG}x{CAO}:d=2:r=10,drawgrid=w=6:h=6:t=2:c=white",
                        "-f", "lavfi", "-i", "sine=d=2",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(cls.src)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _xam(self, path: Path) -> np.ndarray:
        raw = subprocess.run([FFMPEG, "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(CAO, RONG).astype(np.float32)

    def test_hop_dung_yen_cac_co_deu_che_duoc(self):
        goc = self._xam(self.src)
        for cao_px in (20, 32, 60):
            with self.subTest(cao_px=cao_px):
                jd = self.dir / f"job{cao_px}"
                jd.mkdir()
                req = EditJob(regions=[_vung_dung_yen(cao_px)], name="t")
                nguon = (str(self.src), "mp4", {"has_video": True, "has_audio": True, "vcodec": "h264", "acodec": "aac",
                                               "width": RONG, "height": CAO, "duration": 2.0})
                cmd = bien_tap._build_ffmpeg(jd, req, nguon, None, None, RONG, CAO)
                p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=jd)
                self.assertEqual(p.returncode, 0, tom_tat_loi_ffmpeg(p.stderr))
                ra = self._xam(jd / "out.mp4")
                x0, y0 = int(0.02 * RONG) + 4, int(0.03 * CAO) + 2
                trong = (slice(y0, y0 + cao_px - 4), slice(x0, x0 + int(0.2 * RONG) - 8))
                # Trong hộp: chi tiết (độ lệch chuẩn theo chiều ngang) giảm rõ rệt, tức đã bị làm mờ
                self.assertLess(np.abs(np.diff(ra[trong], axis=1)).mean(), 0.5 * np.abs(np.diff(goc[trong], axis=1)).mean())
                # Ngoài vùng che (giữa khung): gần như không đổi (chỉ sai số mã hoá)
                giua = (slice(CAO // 2 - 100, CAO // 2 + 100), slice(RONG // 2 - 200, RONG // 2 + 200))
                self.assertLess(np.abs(ra[giua] - goc[giua]).mean(), 4.0)


class TomTatLoiFfmpegTest(unittest.TestCase):
    STDERR_THAT = (
        "Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'dub.mp4':\n"
        "  Duration: 01:14:42.42, start: 0.000000, bitrate: 2400 kb/s\n"
        "  Stream #3:0: Video: png, gray(pc, gbr/unknown/unknown), 97x6, 25 fps, 25 tbr, 25 tbn\n"
        "[Parsed_boxblur_3 @ 000001fc2a107080] Invalid chroma_param radius value 1, must be >= 0 and < 0\n"
        "[fc#0 @ 000001fc2a0f1c40] Error reinitializing filters!\n"
        "[fc#0 @ 000001fc2a0f1c40] Task finished with error code: -22 (Invalid argument)\n"
        "[fc#0 @ 000001fc2a0f1c40] Terminating thread with return code -22 (Invalid argument)\n"
        "[vost#0:0/libx264 @ 000001fc2a11a2c0] Task finished with error code: -22 (Invalid argument)\n"
        "[out#0/mp4 @ 000001b4440f8e00] Nothing was written into output file, because at least one of its streams received no packets.\n"
        "frame=    0 fps=0.0 q=0.0 Lsize=       0KiB time=00:00:00.30 bitrate=   0.0kbits/s speed=2.61x elapsed=0:00:00.11    \n"
        "Conversion failed!\n")

    def test_lay_dong_nguyen_nhan_bo_dong_he_qua(self):
        s = tom_tat_loi_ffmpeg(self.STDERR_THAT, 160)
        self.assertEqual(s, "[Parsed_boxblur_3] Invalid chroma_param radius value 1, must be >= 0 and < 0")

    def test_khong_co_dong_nguyen_nhan_thi_giu_duoi(self):
        self.assertEqual(tom_tat_loi_ffmpeg("abc\nxyz\nConversion failed!\n", 10), "on failed!")
        self.assertEqual(tom_tat_loi_ffmpeg(None), "")

    def test_cat_theo_do_dai_va_bo_trung(self):
        loi = "\n".join(["[h264 @ 0x1] Invalid NAL unit size", "[h264 @ 0x2] Invalid NAL unit size", "No such file or directory: x.png"])
        self.assertEqual(tom_tat_loi_ffmpeg(loi), "[h264] Invalid NAL unit size | No such file or directory: x.png")
        self.assertTrue(tom_tat_loi_ffmpeg("Invalid " + "x" * 400, 50).endswith("…"))
        self.assertEqual(len(tom_tat_loi_ffmpeg("Invalid " + "x" * 400, 50)), 50)


if __name__ == "__main__":
    unittest.main()
