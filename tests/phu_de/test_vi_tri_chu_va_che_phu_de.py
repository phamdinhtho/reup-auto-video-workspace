"""Dò vị trí phụ đề cứng (`vi_tri_chu`) và che theo từng đoạn thời gian (`che_phu_de`)."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from backend.phu_de.services import che_phu_de, vi_tri_chu

FFMPEG = shutil.which("ffmpeg")


def khung_co_chu(cao=640, rong=360, tam=0.72, so_net=10):
    """Khung nền xám có một dòng 'chữ' giả: các nét trắng cao ~4% khung, mỗi nét có viền đen (giống phụ đề trắng viền đen)."""
    f = np.full((cao, rong, 3), 120, np.uint8)
    y0, y1 = int((tam - 0.02) * cao), int((tam + 0.02) * cao)
    for k in range(so_net):
        x = 40 + k * 28
        f[y0 - 3:y1 + 3, x - 3:x + 13] = 0                   # viền đen
        f[y0:y1, x:x + 10] = 255                             # nét trắng
    return f


class PhatHien(unittest.TestCase):
    def test_khung_trong_khong_co_dai(self):
        self.assertEqual(vi_tri_chu.phat_hien(np.full((640, 360, 3), 120, np.uint8)), [])

    def test_tim_dung_vi_tri_chu(self):
        for tam in (0.30, 0.72, 0.85):
            dai = vi_tri_chu.phat_hien(khung_co_chu(tam=tam))
            self.assertTrue(dai, f"không thấy dải ở {tam}")
            tren, duoi, _ = dai[0]
            self.assertLessEqual(tren, tam)
            self.assertGreaterEqual(duoi, tam)
            self.assertLess(duoi - tren, 0.12)               # dải sát chữ, không phủ cả khung

    def test_nen_sang_khong_viền_den_khong_tinh(self):
        f = np.full((640, 360, 3), 255, np.uint8)            # trời trắng, không có viền đen
        self.assertEqual(vi_tri_chu.phat_hien(f), [])

    def test_hai_dai_o_hai_noi(self):
        f = khung_co_chu(tam=0.78)
        f2 = khung_co_chu(tam=0.12)
        f[:int(0.3 * 640)] = f2[:int(0.3 * 640)]
        dai = vi_tri_chu.phat_hien(f)
        self.assertEqual(len(dai), 2)
        self.assertLess(vi_tri_chu.tam(dai[1]) if vi_tri_chu.tam(dai[0]) > 0.5 else vi_tri_chu.tam(dai[0]), 0.3)


class VungPhuDe(unittest.TestCase):
    def test_vung_la_noi_phu_de_tap_trung_va_loai_chu_le(self):
        phu_de = [[[0.68 + (i % 5) * 0.02, 0.73 + (i % 5) * 0.02, 0.1]] for i in range(100)]      # nhảy trong 68..80%
        le = [[[0.10, 0.14, 0.1]], [[0.45, 0.49, 0.1]]]                                            # chữ lẻ ở chỗ khác (tiêu đề, đồng hồ)
        vung = vi_tri_chu.vung_phu_de(phu_de + le)
        self.assertEqual(len(vung), 1)
        lo, hi = vung[0]
        self.assertLessEqual(lo, 0.70)
        self.assertGreaterEqual(hi, 0.80)
        chon = vi_tri_chu.chon_dai(phu_de + le, vung)
        self.assertTrue(all(c == 0 for c in chon[:100]))
        self.assertEqual(chon[100:], [None, None])           # chữ lẻ bị loại

    def test_khong_co_dai_nao(self):
        self.assertEqual(vi_tri_chu.vung_phu_de([[], []]), [])
        self.assertEqual(vi_tri_chu.do_phu([[], []], [None, None]), 0.0)

    def test_hai_vung_khi_phu_de_nam_hai_noi(self):
        duoi = [[[0.80, 0.85, 0.1]] for _ in range(60)]
        tren = [[[0.08, 0.13, 0.1]] for _ in range(40)]
        vung = vi_tri_chu.vung_phu_de(duoi + tren)
        self.assertEqual(len(vung), 2)


class KeHoachChe(unittest.TestCase):
    def test_gop_khung_cung_vi_tri_va_tach_khi_nhay(self):
        a, b = [0.70, 0.75, 0.1], [0.80, 0.85, 0.1]
        khung = [[a]] * 6 + [[]] * 3 + [[b]] * 4 + [[a]] * 10
        khung = [k for k in khung]
        cs = che_phu_de.ke_hoach(khung, 1.0, 30.0)
        self.assertEqual(len(cs), 3)
        self.assertAlmostEqual(cs[0][2], 0.70 - che_phu_de.LE_DAI, places=3)
        self.assertAlmostEqual(cs[1][2], 0.80 - che_phu_de.LE_DAI, places=3)
        self.assertLess(cs[0][0], 0.01)                      # đoạn đầu bắt đầu từ giây 0 (kẹp, không âm)
        self.assertGreater(cs[0][1], 6.0)                    # kéo dài tới hết khung cuối của đoạn

    def test_khung_trong_le_giua_hai_khung_cung_vi_tri_duoc_noi(self):
        a = [0.70, 0.75, 0.1]
        cs = che_phu_de.ke_hoach([[a]] * 5 + [[]] + [[a]] * 5, 1.0)
        self.assertEqual(len(cs), 1)

    def test_khong_nhan_ra_chu_thi_rong(self):
        self.assertEqual(che_phu_de.ke_hoach([[]] * 50, 1.0), [])

    def test_dai_che_khong_qua_thap(self):
        cs = che_phu_de.ke_hoach([[[0.70, 0.71, 0.1]]] * 10, 1.0)
        self.assertGreaterEqual(cs[0][3] - cs[0][2], che_phu_de.CAO_TOI_THIEU - 1e-9)

    def test_gioi_han_theo_thoi_luong(self):
        cs = che_phu_de.ke_hoach([[[0.70, 0.75, 0.1]]] * 10, 1.0, thoi_luong=8.0)
        self.assertLessEqual(cs[-1][1], 8.0)


class MatNa(unittest.TestCase):
    def test_khong_co_doan_hop_le(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(che_phu_de.dung_mat_na([[2, 1, 0.5, 0.6], [0, 1, 0.9, 0.5]], 360, 640, Path(d)))

    def test_danh_sach_concat_va_vung_xu_ly(self):
        with tempfile.TemporaryDirectory() as d:
            lst, y0, hh = che_phu_de.dung_mat_na([[0.0, 2.0, 0.70, 0.76], [1.5, 4.0, 0.80, 0.86]], 360, 640, Path(d))
            self.assertEqual(y0 % 2, 0)
            self.assertEqual(hh % 2, 0)
            self.assertLessEqual(y0, int(0.70 * 640))
            self.assertGreaterEqual(y0 + hh, int(0.86 * 640))
            text = lst.read_text(encoding="utf-8")
            self.assertIn("ffconcat version 1.0", text)
            self.assertEqual(text.count("duration"), 3)       # 0-1,5 | 1,5-2 (hai dải) | 2-4
            self.assertEqual(len(list(Path(d).glob("m*.png"))), 3)

    def test_ban_kinh_lam_mo_theo_dai_chu_khong_theo_ca_vung(self):
        self.assertEqual(che_phu_de.ban_kinh_lam_mo([[0, 1, 0.70, 0.76]], 1920), round(0.06 * 1920 / 5))
        self.assertGreaterEqual(che_phu_de.ban_kinh_lam_mo([], 1920), 2)

    def test_bo_loc(self):
        steps = che_phu_de.bo_loc("blur", 800, 200, 2, "[0:v:0]", "[r0]", 9)
        self.assertIn("boxblur=luma_radius=9", ";".join(steps))
        self.assertIn("[2:v]format=gray", ";".join(steps))
        self.assertTrue(steps[-1].endswith("[r0]"))
        self.assertIn("drawbox", ";".join(che_phu_de.bo_loc("box", 0, 100, 1)))


@unittest.skipUnless(FFMPEG, "máy không có ffmpeg")
class CheBangFfmpeg(unittest.TestCase):
    def test_che_dung_cho_dung_luc(self):
        """Che hộp đen 1..2 giây ở dải 70..78%: ngoài đoạn đó hình giữ nguyên, trong đoạn đó chỉ dải đó đen."""
        w, h = 360, 640
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = d / "src.mp4"
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size={w}x{h}:rate=25:duration=3",
                            "-pix_fmt", "yuv420p", str(src)], check=True)
            lst, y0, hh = che_phu_de.dung_mat_na([[1.0, 2.0, 0.70, 0.78]], w, h, d / "m")
            steps = che_phu_de.bo_loc("box", y0, hh, 1, "[0:v:0]", "[r0]")
            out = d / "out.mp4"
            r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-f", "concat", "-safe", "0", "-i", str(lst),
                                "-filter_complex", ";".join(steps), "-map", "[r0]", "-c:v", "libx264", "-crf", "12", "-t", "3", str(out)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-300:])

            def frame(path, t):
                raw = subprocess.run([FFMPEG, "-loglevel", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                                      "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
                return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(int)
            truoc, trong, ngoai_dai = frame(out, 0.4), frame(out, 1.5), frame(out, 1.5)
            goc_truoc, goc_trong = frame(src, 0.4), frame(src, 1.5)
            self.assertLess(np.abs(truoc - goc_truoc).mean(), 6)                      # ngoài đoạn che: giữ nguyên
            dai = trong[int(0.72 * h):int(0.76 * h)]
            self.assertLess(dai.mean(), 25)                                           # trong đoạn: dải đã đen
            tren_dai = trong[int(0.30 * h):int(0.40 * h)]
            self.assertLess(np.abs(tren_dai - goc_trong[int(0.30 * h):int(0.40 * h)]).mean(), 6)   # ngoài dải: giữ nguyên
            self.assertLess(np.abs(ngoai_dai[:int(0.60 * h)] - goc_trong[:int(0.60 * h)]).mean(), 6)


from backend.dung_video.models.chinh_sua import EditSource
from backend.dung_video.models.tu_dong_chinh_sua import CoverSubs
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng
from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class CheTrongTacVuLongTieng(DubEnvCase):
    """Dựng video thật qua tác vụ lồng tiếng với đoạn che theo thời gian (`CoverSubs.windows`)."""

    def chay(self, cover) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh", langs=["vi"],
                     keep_original=False, render=True, name="thu", duration=6, cover_subs=cover)
        return self.wait_job(long_tieng.create_dub_job(req))

    @staticmethod
    def dai(path, t, tu=0.72, den=0.78, w=640, h=360):
        raw = subprocess.run([FFMPEG, "-loglevel", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        f = np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(int)
        return f[int(tu * h):int(den * h)].mean()

    def test_che_theo_cua_so_thoi_gian(self):
        job = self.chay(CoverSubs(mode="box", auto=True, windows=[[1.0, 2.0, 0.70, 0.80]]))
        self.assertEqual(job["status"], "done", job.get("error"))
        video = Path(job["files"]["video"][0])
        trong, ngoai = self.dai(video, 1.5), self.dai(video, 0.3)
        self.assertLess(trong, 25)                                    # trong đoạn che: dải đen
        self.assertGreater(ngoai - trong, 30)                         # ngoài đoạn che: hình nguyên

    def test_khong_co_cua_so_thi_che_dai_co_dinh_nhu_cu(self):
        job = self.chay(CoverSubs(mode="box", auto=True, windows=None, position="bottom", height=0.2))
        self.assertEqual(job["status"], "done", job.get("error"))
        video = Path(job["files"]["video"][0])
        self.assertLess(self.dai(video, 0.3, 0.85, 0.95), 25)         # che suốt video, dải cố định phủ 79..99% phía dưới
        self.assertLess(self.dai(video, 3.0, 0.85, 0.95), 25)
        self.assertGreater(self.dai(video, 0.3, 0.30, 0.40), 25)      # phần còn lại của hình giữ nguyên


if __name__ == "__main__":
    unittest.main()
