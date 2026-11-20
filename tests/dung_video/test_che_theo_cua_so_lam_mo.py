"""Che theo lịch, chế độ `blur` (giao diện ghi "Xoá"; từ 20/11/2026 xoá bằng delogo thay cho làm mờ): hộp chữ ĐỨNG YÊN (chữ ở góc) không được làm
ffmpeg từ chối cả lệnh, chữ phải bị xoá thật (không còn dáng chữ như làm mờ).

Lỗi thật 15/11/2026 (khi còn làm mờ) (video 1:14:42, che chữ 3 góc + logo + watermark): `bo_loc` thu vùng bao về ~3 điểm rồi `boxblur=1:1`, ffmpeg báo
"Invalid chroma_param radius value 1" rồi "Nothing was written into output file ... received no packets"; trang Kết quả chỉ thấy đuôi stderr
nên không biết nguyên nhân. Kiểm cả bộ rút gọn lỗi ffmpeg (`tom_tat_loi_ffmpeg`)."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from backend.dung_video.models.chinh_sua import EditJob, EditRegion
from backend.dung_video.services import bien_tap, che_theo_cua_so as ctcs, xoa_delogo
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

    def test_xoa_bang_delogo_tren_hinh_day_du_roi_moi_cat(self):
        for cao_px in (20, 26, 32, 40, 60):
            lop = self._lop(_vung_dung_yen(cao_px))
            x, y, w, h = lop["x"], lop["y"], lop["w"], lop["h"]
            loc = ";".join(ctcs.bo_loc(lop, "[0:v:0]", "[r0]", "z0"))
            self.assertIn(f"[z0b]delogo=x={x}:y={y}:w={w}:h={h},crop={w}:{h}:{x}:{y}", loc, f"hộp {cao_px}px")
            self.assertNotIn("scale=" + str(max(2, w // 4)), loc)                # không còn thu nhỏ rồi phóng lại (cách làm mờ cũ)
            if w >= xoa_delogo.TI_LE_LAM_MIN * h and h >= xoa_delogo.CAO_TOI_THIEU_LAM_MIN:
                r = int(loc.split("boxblur=luma_radius=")[1].split(":")[0])     # dòng chữ dài: làm mịn vệt sọc, bán kính an toàn cho kênh màu
                self.assertLess(r, h / 4)

    def test_vung_sat_mep_khung_delogo_lui_vao_mot_diem(self):
        """delogo cần một hàng điểm ảnh bên ngoài vùng để nội suy: vùng chạm mép khung thì thu vào trong."""
        vung = EditRegion(x=0.0, y=0.0, w=0.2, h=40 / CAO, mode="blur", windows=[[0.0, 2.0, 0.0, 0.0, 0.2, 40 / CAO]])
        lop = self._lop(vung)
        loc = ";".join(ctcs.bo_loc(lop, "[0:v:0]", "[r0]", "z0"))
        self.assertIn(f"delogo=x=1:y=1:w={lop['w'] - 1}:h={lop['h'] - 1},crop={lop['w']}:{lop['h']}:0:0", loc)

    def test_hop_den_giu_nguyen(self):
        vung = EditRegion(x=0.02, y=0.03, w=0.2, h=30 / CAO, mode="box", windows=[[0.0, 2.0, 0.02, 0.03, 0.2, 30 / CAO]])
        loc = ";".join(ctcs.bo_loc(self._lop(vung), "[0:v:0]", "[r0]", "z0"))
        self.assertIn("drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill", loc)
        self.assertNotIn("delogo", loc)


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
        for cao_px in (20, 32, 60, 120):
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
                # Trong hộp: chi tiết (độ lệch chuẩn theo chiều ngang) giảm rõ rệt, tức lưới (chữ) đã bị xoá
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
