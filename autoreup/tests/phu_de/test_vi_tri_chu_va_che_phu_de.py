"""Dò vị trí phụ đề cứng (`vi_tri_chu`) và che theo từng đoạn thời gian (`che_phu_de`)."""

import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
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
            tren, duoi, _, trai, phai = dai[0]
            self.assertLessEqual(tren, tam)
            self.assertGreaterEqual(duoi, tam)
            self.assertLess(duoi - tren, 0.12)               # dải sát chữ, không phủ cả khung
            self.assertLessEqual(trai, 40 / 360)             # bề ngang ôm cả dòng: nét đầu ở x=40, nét cuối hết ở x=302
            self.assertGreaterEqual(phai, 302 / 360)
            self.assertGreater(trai, 0.05)                   # nhưng không kéo ra tới mép khung
            self.assertLess(phai, 0.95)

    def test_be_ngang_vua_cau_ngan_va_bo_diem_le_o_xa(self):
        """30/11/2026, người dùng: che hết ngang khung làm mất thẩm mỹ. Câu ngắn giữa khung thì bề ngang chỉ quanh câu; một vệt sáng viền tối lẻ
        ở mép khung cùng hàng (cảnh nền) không kéo rộng hộp che."""
        f = khung_co_chu(so_net=4)                           # 4 nét: x = 37..133 (kể cả viền)
        y = int(0.72 * 640)
        f[y - 6:y + 6, 335:345] = 0
        f[y - 3:y + 3, 338:342] = 255                        # điểm lẻ ở mép phải
        tren, duoi, _, trai, phai = vi_tri_chu.phat_hien(f)[0]
        self.assertLessEqual(trai, 40 / 360)
        self.assertGreaterEqual(phai, 134 / 360)
        self.assertLess(phai, 0.5)

    def test_be_ngang_noi_cac_tu_cach_nhau_khoang_trang(self):
        m = np.zeros((20, 400), bool)
        m[:, 50:120] = True                                  # từ 1
        m[:, 140:200] = True                                 # từ 2, cách khoảng trắng 20 điểm (< 1,5 lần chiều cao dải)
        m[:, 380:385] = True                                 # cụm nhỏ ở xa: bỏ
        trai, phai = vi_tri_chu.be_ngang(m)
        self.assertAlmostEqual(trai, 50 / 400, delta=0.015)              # làm mượt theo cột nới mép vài điểm
        self.assertAlmostEqual(phai, 200 / 400, delta=0.015)
        self.assertEqual(vi_tri_chu.be_ngang(np.zeros((20, 400), bool)), (0.0, 1.0))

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


class CapMauHocDuoc(unittest.TestCase):
    """30/11/2026: phụ đề chữ trắng viền HỒNG (lời cô gái ở video thật) không được che vì bộ dò chỉ nhận viền tối; `quet` học cặp màu của video trước rồi dò thêm."""

    def test_do_hang_nhan_chu_trang_vien_hong_khi_co_cap(self):
        from backend.phu_de.services import mau_chu
        f = khung_co_chu()
        f[(f == 0).all(axis=2)] = (235, 100, 150)                # viền hồng thay viền đen
        self.assertEqual(vi_tri_chu.phat_hien(f), [], "bộ dò cũ không thấy")
        o = lambda rgb: int(mau_chu.o_mau(np.array([[rgb]], np.uint8))[0, 0])
        dai = vi_tri_chu.phat_hien(f, [(o((255, 255, 255)), o((235, 100, 150)))])
        self.assertTrue(dai)
        self.assertAlmostEqual(vi_tri_chu.tam(dai[0]), 0.72, delta=0.03)

    @unittest.skipUnless(FFMPEG, "cần ffmpeg")
    def test_quet_tu_hoc_cap_mau_va_thay_ca_cau_khac_mau(self):
        from tests.phu_de.test_moc_phu_de import CAU_KIEU, tao_video_kieu
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "kieu.mp4"
            tao_video_kieu(video)
            kq = vi_tri_chu.quet(str(video), 640, 360, 0.5, {}, Path(td) / "q", luu_anh=False)
            cu = vi_tri_chu.quet(str(video), 640, 360, 0.5, {}, Path(td) / "c", luu_anh=False, cap=[])
        self.assertTrue(kq["cap"], "học được cặp màu ngoài trắng viền đen")
        for a, b, _chu, kieu in CAU_KIEU:
            i = int((a + b) / 2 / 0.5)                           # khung i của fps=1/bước là hình ở giây (i + 0,5) x bước
            self.assertTrue(kq["khung"][i], f"thấy câu {kieu} để che")
            if kieu == "trang_hong":                             # bộ dò cũ của bước che vốn nhận chữ trắng VÀ vàng viền tối, chỉ thiếu viền màu
                self.assertEqual(cu["khung"][i], [], f"lỗi cũ: không thấy câu {kieu}")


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

    def test_ket_qua_do_cu_khong_co_be_ngang_thi_ca_be_rong(self):
        cs = che_phu_de.ke_hoach([[[0.70, 0.75, 0.1]]] * 10, 1.0)
        self.assertEqual(cs[0][4:], [0.0, 1.0])

    def test_hop_che_vua_tung_cau_va_phu_ca_hai_cau_luc_chuyen(self):
        """Cùng vị trí nhưng câu ngắn rồi câu dài: hai đoạn che, mỗi đoạn vừa câu của nó (cộng LE_NGANG); mép đoạn gồm cả khung liền kề nên lúc
        chuyển câu hộp phủ cả câu dài."""
        ngan, dai = [0.70, 0.75, 0.1, 0.40, 0.60], [0.70, 0.75, 0.1, 0.20, 0.80]
        cs = che_phu_de.ke_hoach([[ngan]] * 5 + [[dai]] * 5, 1.0, 10.0)
        self.assertEqual(len(cs), 2)
        le = che_phu_de.LE_NGANG
        self.assertAlmostEqual(cs[0][4], 0.20 - le, places=3)        # đoạn câu ngắn mở rộng theo khung câu dài liền sau
        self.assertAlmostEqual(cs[1][4], 0.20 - le, places=3)
        self.assertAlmostEqual(cs[1][5], 0.80 + le, places=3)
        cs = che_phu_de.ke_hoach([[ngan]] * 5 + [[]] * 3 + [[dai]] * 5, 1.0, 13.0)   # có khoảng lặng giữa hai câu: không kéo theo nhau
        self.assertAlmostEqual(cs[0][4], 0.40 - le, places=3)
        self.assertAlmostEqual(cs[0][5], 0.60 + le, places=3)

    def test_hop_che_khong_qua_hep(self):
        cs = che_phu_de.ke_hoach([[[0.70, 0.75, 0.1, 0.50, 0.505]]] * 10, 1.0)
        self.assertGreaterEqual(cs[0][5] - cs[0][4], che_phu_de.RONG_TOI_THIEU - 1e-9)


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

    def test_mat_na_chi_trang_o_hop_co_chu_mep_mo_dan(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            lst, y0, hh = che_phu_de.dung_mat_na([[0.0, 2.0, 0.70, 0.76, 0.40, 0.60]], 400, 640, Path(d))
            m = np.array(Image.open(Path(d) / "m0000.png")).astype(int)
        hang = m[int(0.73 * 640) - y0]
        self.assertTrue((hang[160:240] == 255).all())              # trong hộp (0,40..0,60 x 400): che kín
        self.assertTrue((hang[:150] == 0).all())                   # ngoài hộp và ngoài phần mờ mép (8 điểm): giữ nguyên hình
        self.assertTrue((hang[250:] == 0).all())
        self.assertTrue(0 < hang[156] < 255)                       # mép mờ dần
        self.assertTrue(hang[156] < hang[158])

    def test_mat_na_doan_cu_bon_so_la_ca_be_rong(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            lst, y0, hh = che_phu_de.dung_mat_na([[0.0, 2.0, 0.70, 0.76]], 400, 640, Path(d))
            m = np.array(Image.open(Path(d) / "m0000.png"))
        self.assertTrue((m[int(0.73 * 640) - y0] == 255).all())

    def test_bo_loc_xoa_chi_trong_be_ngang_cua_hop(self):
        cs = [[0.0, 2.0, 0.70, 0.76, 0.40, 0.60]]
        with tempfile.TemporaryDirectory() as d:
            _, y0, hh = che_phu_de.dung_mat_na(cs, 400, 640, Path(d))
        loc = ";".join(che_phu_de.bo_loc("blur", y0, hh, 1, "[0:v:0]", "[r0]", rong=400, cao=640, cua_so=cs))
        self.assertIn("delogo=x=152:", loc)                        # 160 - 8 điểm mép mờ, số chẵn
        self.assertIn("crop=96:", loc)                             # tới 240 + 8
        self.assertIn(f"overlay=152:{y0}:", loc)

    def test_dai_con_gop_doan_chong_nhau_tach_doan_xa(self):
        """Phụ đề ở đáy (2 vị trí sát nhau) và có lúc nhảy lên trên: hai dải con rời nhau, không một dải bao cao gần cả khung."""
        cs = [[0, 1, 0.70, 0.76], [1, 2, 0.72, 0.78], [2, 3, 0.10, 0.15]]
        dai = che_phu_de.cac_dai_con(cs, 1000)
        self.assertEqual(len(dai), 2)
        y0 = 100                                                   # vùng xử lý bắt đầu ở 0.10 * 1000
        (t1, d1), (t2, d2) = dai
        self.assertLessEqual(t1 + y0, 100)
        self.assertGreaterEqual(d1 + y0, 150)
        self.assertLessEqual(t2 + y0, 700)
        self.assertGreaterEqual(d2 + y0, 780)
        self.assertTrue(all(v % 2 == 0 for v in (t1, d1, t2, d2)))
        self.assertEqual(che_phu_de.cac_dai_con([], 1000), [])

    def test_dai_con_qua_nhieu_thi_gop_khe_nho_nhat(self):
        cs = [[k, k + 1, 0.05 + 0.1 * k, 0.08 + 0.1 * k] for k in range(9)]
        self.assertEqual(len(che_phu_de.cac_dai_con(cs, 1000)), che_phu_de.DAI_CON_TOI_DA)

    def test_bo_loc_xoa_bang_delogo_tung_dai_con(self):
        cs = [[0, 1, 0.70, 0.76], [2, 3, 0.10, 0.15]]
        y0, hh = 100, 662
        steps = che_phu_de.bo_loc("blur", y0, hh, 2, "[0:v:0]", "[r0]", rong=1920, cao=1000, cua_so=cs)
        loc = ";".join(steps)
        self.assertNotIn("boxblur=luma_radius=9", loc)
        self.assertEqual(loc.count("delogo="), 2)                  # mỗi dải con một lần xoá, không xoá cả vùng bao
        self.assertIn("[2:v]format=gray,split=2", loc)
        self.assertIn("delogo=x=1:y=100:w=1918:", loc)             # delogo cách mép trái/phải 1 điểm
        self.assertTrue(steps[-1].endswith("[r0]"))
        self.assertIn("drawbox", ";".join(che_phu_de.bo_loc("box", 0, 100, 1)))
        with self.assertRaises(ValueError):
            che_phu_de.bo_loc("blur", 0, 100, 1)                   # xoá cần cỡ hình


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

    def test_xoa_bang_delogo_khong_con_net_chu(self):
        """Chế độ `blur` (giao diện "Xoá", 20/11/2026): nét chữ trắng trong dải mất hẳn (không còn điểm sáng như làm mờ), ngoài dải và ngoài đoạn giữ nguyên.
        Có thêm một đoạn che ở trên cao để kiểm nhánh nhiều dải con."""
        w, h = 360, 640
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = d / "src.mp4"
            net = ",".join(f"drawbox=x={40 + 28 * k}:y={int(0.72 * h)}:w=10:h={int(0.04 * h)}:color=white:t=fill:enable='between(t,1,2)'" for k in range(10))
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=gray:s={w}x{h}:r=25:d=3,drawgrid=w=12:h=12:t=1:c=0x404040,{net}",
                            "-pix_fmt", "yuv420p", str(src)], check=True)
            cs = [[1.0, 2.0, 0.70, 0.78], [2.2, 2.8, 0.10, 0.15]]
            lst, y0, hh = che_phu_de.dung_mat_na(cs, w, h, d / "m")
            steps = che_phu_de.bo_loc("blur", y0, hh, 1, "[0:v:0]", "[r0]", rong=w, cao=h, cua_so=cs)
            out = d / "out.mp4"
            r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-f", "concat", "-safe", "0", "-i", str(lst),
                                "-filter_complex", ";".join(steps), "-map", "[r0]", "-c:v", "libx264", "-crf", "12", "-t", "3", str(out)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])

            def xam(path, t):
                raw = subprocess.run([FFMPEG, "-loglevel", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                                      "-pix_fmt", "gray", "-"], capture_output=True).stdout
                return np.frombuffer(raw, np.uint8).reshape(h, w).astype(int)
            goc, ra = xam(src, 1.5), xam(out, 1.5)
            dai = slice(int(0.72 * h), int(0.76 * h))
            self.assertGreater((goc[dai] > 230).sum(), 500)                          # gốc: có nét chữ trắng
            self.assertEqual((ra[dai] > 200).sum(), 0)                                # đã xoá: không còn điểm sáng nào
            self.assertLess(np.abs(ra[: int(0.60 * h)] - goc[: int(0.60 * h)]).mean(), 4)   # ngoài dải: giữ nguyên
            self.assertLess(np.abs(xam(out, 0.4) - xam(src, 0.4)).mean(), 4)        # ngoài đoạn che: giữ nguyên

    def test_chi_xoa_doan_co_chu_hai_ben_giu_nguyen(self):
        """30/11/2026: chỉ che đoạn phụ đề, không che hết ngang khung. Câu ở giữa (x 140..250) bị xoá cả ở chế độ Xoá lẫn hộp đen; khối sáng cùng
        hàng nằm ngoài hộp (x 20..40, cảnh nền) và phần khung hai bên hộp giữ nguyên."""
        w, h = 360, 640
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = d / "src.mp4"
            y_chu, cao_chu = int(0.72 * h), int(0.04 * h)
            net = ",".join(f"drawbox=x={140 + 22 * k}:y={y_chu}:w=10:h={cao_chu}:color=white:t=fill" for k in range(5))
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi",
                            "-i", f"color=c=gray:s={w}x{h}:r=25:d=2,drawgrid=w=12:h=12:t=1:c=0x404040,{net},"
                                  f"drawbox=x=20:y={y_chu}:w=20:h={cao_chu}:color=white:t=fill",
                            "-pix_fmt", "yuv420p", str(src)], check=True)
            cs = [[0.0, 2.0, 0.70, 0.78, 0.35, 0.72]]

            def xam(path, t):
                raw = subprocess.run([FFMPEG, "-loglevel", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                                      "-pix_fmt", "gray", "-"], capture_output=True).stdout
                return np.frombuffer(raw, np.uint8).reshape(h, w).astype(int)
            goc = xam(src, 1.0)
            dai = slice(y_chu, y_chu + cao_chu)
            for che_do in ("blur", "box"):
                lst, y0, hh = che_phu_de.dung_mat_na(cs, w, h, d / f"m_{che_do}")
                steps = che_phu_de.bo_loc(che_do, y0, hh, 1, "[0:v:0]", "[r0]", rong=w, cao=h, cua_so=cs)
                out = d / f"out_{che_do}.mp4"
                r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-f", "concat", "-safe", "0", "-i", str(lst),
                                    "-filter_complex", ";".join(steps), "-map", "[r0]", "-c:v", "libx264", "-crf", "12", "-t", "2", str(out)],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr[-400:])
                ra = xam(out, 1.0)
                self.assertEqual((ra[dai, 130:260] > 200).sum(), 0, f"{che_do}: còn nét chữ trong hộp")
                self.assertGreater((ra[dai, 20:40] > 200).sum(), 0.8 * 20 * cao_chu, f"{che_do}: khối sáng ngoài hộp bị che")
                self.assertLess(np.abs(ra[dai, :110] - goc[dai, :110]).mean(), 4, f"{che_do}: bên trái hộp bị đổi")
                self.assertLess(np.abs(ra[dai, 280:] - goc[dai, 280:]).mean(), 4, f"{che_do}: bên phải hộp bị đổi")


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
        # Tác vụ tự dò khi chưa có đoạn che (14/12/2026); ở đây dò mà không ra chỗ nào
        with mock.patch.object(long_tieng.che_phu_de, "cua_so_cho_muc", return_value=None):
            job = self.chay(CoverSubs(mode="box", auto=True, windows=None, position="bottom", height=0.2))
        self.assertEqual(job["status"], "done", job.get("error"))
        video = Path(job["files"]["video"][0])
        self.assertLess(self.dai(video, 0.3, 0.85, 0.95), 25)         # che suốt video, dải cố định phủ 79..99% phía dưới
        self.assertLess(self.dai(video, 3.0, 0.85, 0.95), 25)
        self.assertGreater(self.dai(video, 0.3, 0.30, 0.40), 25)      # phần còn lại của hình giữ nguyên


if __name__ == "__main__":
    unittest.main()
