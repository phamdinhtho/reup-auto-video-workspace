"""Che MỌI chữ ở các góc chỉ định (CoverCorners): có chữ ở góc thì che, không có thì không che; chữ ở giữa màn hình không bị đụng tới."""

import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

from backend.dung_video.models.chinh_sua import EditJob
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, CoverCorners
from backend.dung_video.services import tim_chu_can_che as tc
from tests.dung_video.test_che_chu_theo_noi_dung import _san_sang_that, doc_khung


class HopGocTest(unittest.TestCase):
    def test_vi_tri_bon_goc(self):
        g = CoverCorners(corners=["br", "tl", "tr", "bl"], w=0.4, h=0.1)
        o = {k: (x, y, w, h) for k, x, y, w, h in tc.hop_goc(g, 1000, 2000)}
        self.assertEqual(o["tl"], (0, 0, 400, 200))
        self.assertEqual(o["tr"], (600, 0, 400, 200))
        self.assertEqual(o["bl"], (0, 1800, 400, 200))
        self.assertEqual(o["br"], (600, 1800, 400, 200))

    def test_chi_lay_goc_da_chon_theo_thu_tu_co_dinh(self):
        g = CoverCorners(corners=["br", "tl"])
        self.assertEqual([k for k, *_ in tc.hop_goc(g, 720, 1280)], ["tl", "br"])


class DocCacGocTest(unittest.TestCase):
    def setUp(self):
        self.anh = np.zeros((400, 600, 3), np.uint8)
        self.cac_o = tc.hop_goc(CoverCorners(corners=["tl", "br"], w=0.5, h=0.25), 600, 400)      # ô 300x100 ở trái trên và phải dưới

    def _doc_gia(self, dong):
        """OCR giả: trả các dòng cố định theo toạ độ ẢNH GHÉP (ô 1 ở y 0..100, khe 16, ô 2 ở y 116..216)."""
        return lambda tam: [(*d, 0.9) for d in dong]

    def test_dong_o_tren_trai_va_phai_duoi_duoc_dua_ve_toa_do_khung(self):
        doc = self._doc_gia([("Kenh ABC", 20, 10, 120, 24), ("Phim hay", 40, 116 + 50, 100, 20)])
        hop = tc.doc_cac_goc(self.anh, self.cac_o, doc)
        self.assertEqual(len(hop), 2)
        a, b = sorted(hop, key=lambda h: h[1])
        self.assertEqual(a, (20, 10, 120, 24))                                              # ô trái trên bắt đầu ở (0, 0)
        self.assertEqual(b, (300 + 40, 300 + 50, 100, 20))                                  # ô phải dưới bắt đầu ở (300, 300)

    def test_bo_dong_nhieu_la_chu_qua_ngan(self):
        doc = self._doc_gia([("A", 20, 10, 12, 24), ("-", 50, 10, 8, 24), ("Kenh", 80, 10, 60, 24)])
        self.assertEqual(len(tc.doc_cac_goc(self.anh, self.cac_o, doc)), 1)

    def test_hai_dong_sat_nhau_trong_mot_o_thanh_mot_hop(self):
        doc = self._doc_gia([("YTB:", 20, 10, 50, 24), ("Nau Review", 78, 10, 150, 24)])
        (hop,) = tc.doc_cac_goc(self.anh, self.cac_o, doc)
        self.assertEqual(hop[0], 20)
        self.assertEqual(hop[0] + hop[2], 228)

    def test_hop_khong_vuot_ra_ngoai_o(self):
        doc = self._doc_gia([("Chu dai tran ra ngoai o", 240, 70, 100, 40)])                # ô tl chỉ rộng 300 và cao 100: hộp OCR tràn sang phải và xuống dưới
        (hop,) = tc.doc_cac_goc(self.anh, self.cac_o, doc)
        self.assertEqual(hop[0], 240)
        self.assertLessEqual(hop[0] + hop[2], 300)
        self.assertLessEqual(hop[1] + hop[3], 100)

    def test_khong_co_chu_thi_khong_co_hop(self):
        self.assertEqual(tc.doc_cac_goc(self.anh, self.cac_o, lambda tam: []), [])

    def test_anh_ghep_co_du_kich_thuoc_cac_o(self):
        thay = {}

        def doc(tam):
            thay["shape"] = tam.shape
            return []
        tc.doc_cac_goc(self.anh, self.cac_o, doc)
        self.assertEqual(thay["shape"][:2], (100 + tc.KHE_GIUA_CAC_O + 100, 300))


class DungVungGocTest(unittest.TestCase):
    def test_chia_vung_theo_goc_va_khong_thay_thi_khong_che(self):
        mau = [(i * 0.5, [[(0.03, 0.03, 0.3, 0.03)] if i < 6 else [(0.6, 0.9, 0.3, 0.03)] if i < 12 else []]) for i in range(16)]
        cs = tc.dung_cua_so(mau, 0, 0.5)
        cum = tc.chia_cum(cs)
        self.assertEqual(len(cum), 2)                                                        # hai góc = hai vùng bao nhỏ
        self.assertEqual(tc.dung_cua_so([(i * 0.5, [[]]) for i in range(6)], 0, 0.5), [])

    def test_mo_hinh_khong_doi_chu_ky_khi_khong_dung(self):
        self.assertNotIn("cover_corners", AutoEdit().model_dump())
        self.assertEqual(AutoEdit(cover_corners=CoverCorners(corners=["tl"])).model_dump()["cover_corners"]["corners"], ["tl"])


def tao_video_goc(duong_dan: Path, giay: int = 10, w: int = 720, h: int = 1280, fps: int = 25) -> None:
    """Video có chữ "Kênh Nâu ReviewPhim" ở góc trái trên (0-4 giây), rồi góc phải dưới (4-7 giây), rồi không có (7-giây cuối); luôn có một dòng phụ đề
    ở GIỮA màn hình không được che."""
    from PIL import Image, ImageDraw, ImageFont
    from backend.shared.constants.cau_hinh import FFMPEG
    from backend.phu_de.services import dot_phu_de

    font_path, _ = dot_phu_de.font_path_cho_chu("Arial", True, "Nâu ReviewPhim")
    nen = np.zeros((h, w, 3), np.uint8)
    for c in range(3):
        nen[:, :, c] = np.linspace(70 + c * 25, 180 - c * 15, h, dtype=np.uint8)[:, None]
    nen = np.clip(nen.astype(np.int16) + np.random.default_rng(5).integers(-10, 10, nen.shape), 0, 255).astype(np.uint8)
    lich = [(0, 4, (0.03, 0.03)), (4, 7, (0.50, 0.93)), (7, giay + 1, None)]
    cmd = [FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "18", "-pix_fmt", "yuv420p", str(duong_dan)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cache = {}
    for i in range(giay * fps):
        t = i / fps
        vt = next((v for a, b, v in lich if a <= t < b), None)
        if vt not in cache:
            img = Image.fromarray(nen)
            d = ImageDraw.Draw(img)
            d.text((40, int(h * 0.5)), "Hello world this is a decoy caption", font=ImageFont.truetype(font_path, 30), fill=(255, 255, 0), stroke_width=2, stroke_fill=(0, 0, 0))
            if vt:
                d.text((int(vt[0] * w), int(vt[1] * h)), "Kênh Nâu ReviewPhim", font=ImageFont.truetype(font_path, 34), fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
            cache[vt] = np.array(img).tobytes()
        p.stdin.write(cache[vt])
    p.stdin.close()
    p.wait()


@unittest.skipUnless(_san_sang_that(), "Cần ffmpeg và RapidOCR")
class ChayThatGocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.video = cls.tmp / "nguon.mp4"
        tao_video_goc(cls.video)
        cls._cache_cu = tc.THU_MUC_CACHE
        tc.THU_MUC_CACHE = cls.tmp / "cache"                                              # không ghi vào data/ thật

    @classmethod
    def tearDownClass(cls):
        tc.THU_MUC_CACHE = cls._cache_cu
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _render(self, vung, ten):
        from backend.dung_video.services.bien_tap import _build_ffmpeg
        from backend.shared.tac_vu.co_so_tac_vu import _do_file

        info = _do_file(str(self.video))
        thu_muc = self.tmp / ten
        thu_muc.mkdir()
        req = EditJob(start=0.0, end=None, regions=vung, name="t")
        cmd = _build_ffmpeg(thu_muc, req, (str(self.video), "mp4", info), None, None, info["width"], info["height"])
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=thu_muc)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        return thu_muc / "out.mp4", time.time() - t0

    def test_che_chu_o_hai_goc_va_giu_chu_o_giua(self):
        goc = CoverCorners(corners=["tl", "br"], w=0.55, h=0.12, mode="box")
        vung, ghi_chu = tc.dung_vung_goc(str(self.video), 0.0, None, 10.0, goc)
        self.assertEqual(ghi_chu, [])
        self.assertGreaterEqual(len(vung), 2)                                              # góc trái trên và góc phải dưới
        self.assertTrue(all(r.w < 0.6 and r.h < 0.1 for r in vung), [(r.w, r.h) for r in vung])
        out, _ = self._render(vung, "che")
        for giay in (1.0, 2.5, 5.0, 6.0):                                                  # chữ đang ở góc trái trên rồi phải dưới
            chu = tc.chuan_hoa(" ".join(doc_khung(out, giay)))
            self.assertNotIn("REVIEW", chu, f"giây {giay}: chữ ở góc vẫn còn: {chu}")
            self.assertIn("DECOY", chu, f"giây {giay}: chữ ở giữa bị che nhầm: {chu}")
        goc_chua_che = tc.chuan_hoa(" ".join(doc_khung(self.video, 1.0)))
        self.assertIn("REVIEW", goc_chua_che)                                              # đối chứng: video gốc có chữ

    def test_goc_khong_co_chu_thi_khong_che_gi(self):
        goc = CoverCorners(corners=["tr", "bl"], w=0.4, h=0.1)                             # chữ chỉ ở góc trái trên và phải dưới
        vung, ghi_chu = tc.dung_vung_goc(str(self.video), 0.0, None, 10.0, goc)
        self.assertEqual(vung, [])
        self.assertEqual(len(ghi_chu), 1)

    def test_chi_che_luc_co_chu(self):
        goc = CoverCorners(corners=["tl"], w=0.55, h=0.12, mode="box")
        vung, _ = tc.dung_vung_goc(str(self.video), 0.0, None, 10.0, goc)
        t_cuoi = max(row[1] for r in vung for row in r.windows)
        self.assertLess(t_cuoi, 5.5)                                                       # chữ rời góc trái trên lúc giây 4: không che tiếp tới hết video

    def test_toc_do_render_ngang_mot_vung_che_co_dinh(self):
        from backend.dung_video.models.chinh_sua import EditRegion
        goc = CoverCorners(corners=["tl", "br"], w=0.55, h=0.12)
        vung, _ = tc.dung_vung_goc(str(self.video), 0.0, None, 10.0, goc)
        _, co = self._render(vung, "do1")
        _, mau = self._render([EditRegion(x=.1, y=.1, w=.3, h=.05)], "do2")
        t0 = time.time()
        tc.dung_vung_goc(str(self.video), 0.0, None, 10.0, CoverCorners(corners=["tl", "br"], w=0.54, h=0.12))        # khác tham số: không dùng cache
        quet = time.time() - t0
        print(f"\n[tốc độ góc] render che góc {co:.2f}s, che một vùng cố định {mau:.2f}s; dò chữ ở góc {quet:.1f}s cho 10 giây video")
        self.assertLess(co, mau * 1.8 + 1.0)


if __name__ == "__main__":
    unittest.main()
