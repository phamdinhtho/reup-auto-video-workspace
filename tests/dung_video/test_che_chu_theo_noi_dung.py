"""Che chữ theo NỘI DUNG trong chỉnh sửa tự động (tim_chu_can_che + che_theo_cua_so): so khớp chữ, dựng đoạn che, mô hình dữ liệu và một lần chạy thật
(video tổng hợp có chữ nhảy vị trí, OCR thật, ffmpeg thật, đọc lại video kết quả bằng OCR)."""

import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from backend.dung_video.models.chinh_sua import EditJob, EditRegion, WatermarkText
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, CoverText
from backend.dung_video.services import che_theo_cua_so, tim_chu_can_che as tc


def _hop(x, y, w=0.3, h=0.03):
    return (x, y, w, h)


class SoKhopChuTest(unittest.TestCase):
    def test_chuan_hoa_bo_dau_viet_hoa_va_dau_cau(self):
        self.assertEqual(tc.chuan_hoa("YTB: Nâu ReviewPhim"), "YTBNAUREVIEWPHIM")
        self.assertEqual(tc.chuan_hoa("ytb : nau review phim"), "YTBNAUREVIEWPHIM")
        self.assertEqual(tc.chuan_hoa("Đỗ Đạt"), "DODAT")

    def test_khop_chinh_xac_va_doc_sai_nhe(self):
        can = tc.chuan_hoa("YTB: Nâu ReviewPhim")
        dong = [("YTB: Nau ReviewPhim", 100, 50, 300, 30, 0.9), ("Hello world", 10, 400, 200, 30, 0.9)]
        self.assertEqual(tc.tim_trong(dong, can), [(100, 50, 300, 30)])
        sai = [("YTB Nau RevlewPhim", 100, 50, 300, 30, 0.9)]                     # OCR đọc sai một ký tự
        self.assertEqual(len(tc.tim_trong(sai, can)), 1)
        self.assertEqual(tc.tim_trong([("Chữ khác hẳn không liên quan", 0, 0, 200, 30, 0.9)], can), [])

    def test_ocr_tach_hai_o_thi_gop_thanh_mot_cum(self):
        can = tc.chuan_hoa("YTB: Nâu ReviewPhim")
        dong = [("YTB:", 100, 50, 60, 30, 0.9), ("Nâu ReviewPhim", 168, 50, 230, 30, 0.9)]
        hop = tc.tim_trong(dong, can)
        self.assertEqual(len(hop), 1)
        self.assertAlmostEqual(hop[0][0], 100)
        self.assertAlmostEqual(hop[0][0] + hop[0][2], 398)

    def test_dong_con_chu_khac_thi_chi_lay_phan_cua_chu_can_che(self):
        can = tc.chuan_hoa("Nâu ReviewPhim")
        dong = [("Phần 2 - Nâu ReviewPhim", 0, 100, 460, 30, 0.9)]
        (x, y, w, h), = tc.tim_trong(dong, can)
        self.assertGreater(x, 100)                                                # phần "Phần 2 -" (5 trên 18 ký tự) không bị che
        self.assertLess(w, 340)

    def test_chu_ngan_doi_giong_hon(self):
        self.assertEqual(tc.tim_trong([("ABD", 0, 0, 50, 20, 0.9)], tc.chuan_hoa("ABC")), [])
        self.assertEqual(len(tc.tim_trong([("ABC", 0, 0, 50, 20, 0.9)], tc.chuan_hoa("ABC"))), 1)


class DungCuaSoTest(unittest.TestCase):
    def _mau(self, ds):
        return [(t, [[b] if b else []]) for t, b in ds]

    def test_chu_dung_yen_gop_thanh_mot_doan(self):
        mau = self._mau([(i * 0.5, _hop(0.1, 0.1)) for i in range(10)])
        cs = tc.dung_cua_so(mau, 0, 0.5)
        self.assertEqual(len(cs), 1)
        self.assertLessEqual(cs[0][0], 0.01)
        self.assertGreaterEqual(cs[0][1], 4.5)

    def test_chu_nhay_xa_thi_moi_cho_mot_doan_rieng_va_ca_hai_cho_deu_duoc_che_quanh_luc_nhay(self):
        mau = self._mau([(0.0, _hop(0.1, 0.1)), (0.5, _hop(0.1, 0.1)), (1.0, _hop(0.6, 0.8)), (1.5, _hop(0.6, 0.8))])
        cs = tc.dung_cua_so(mau, 0, 0.5)
        self.assertEqual(len(cs), 2)
        a, b = sorted(cs, key=lambda r: r[2])
        self.assertLess(a[2], 0.2)
        self.assertGreater(b[2], 0.5)
        self.assertGreater(a[1], 1.0 - 1e-6)                                      # chỗ cũ còn che tới lúc lấy mẫu sau cú nhảy
        self.assertLess(b[0], 0.6)                                                # chỗ mới che từ trước lúc thấy nó

    def test_chu_chay_gan_nhau_thi_che_ca_duong_di(self):
        mau = self._mau([(0.0, _hop(0.10, 0.5)), (0.5, _hop(0.22, 0.5))])
        cs = tc.dung_cua_so(mau, 0, 0.5)
        x_min = min(r[2] for r in cs)
        x_max = max(r[2] + r[4] for r in cs)
        self.assertLess(x_min, 0.11)
        self.assertGreater(x_max, 0.50)                                           # phủ tới cuối hộp thứ hai

    def test_khong_thay_lan_nao_thi_khong_co_doan(self):
        self.assertEqual(tc.dung_cua_so(self._mau([(0.0, None), (0.5, None)]), 0, 0.5), [])

    def test_cat_theo_doan_video(self):
        mau = self._mau([(i * 0.5, _hop(0.1, 0.1)) for i in range(20)])
        cs = tc.dung_cua_so(mau, 0, 0.5, t_dau=2.0, t_cuoi=6.0)
        self.assertGreaterEqual(cs[0][0], 2.0)
        self.assertLessEqual(cs[-1][1], 6.0)


class ChiaCumTest(unittest.TestCase):
    def test_chu_nhay_giua_vai_cho_thi_moi_cho_mot_cum_nho(self):
        rows = [[0, 1, .45, .08, .3, .03], [1, 2, .05, .55, .3, .03], [2, 3, .4, .88, .3, .03], [3, 4, .45, .08, .3, .03]]
        cum = tc.chia_cum(rows)
        self.assertEqual(len(cum), 3)
        self.assertEqual(sorted(len(r) for _, r in cum), [1, 1, 2])
        for (x, y, w, h), _ in cum:
            self.assertLess(w * h, 0.02)                                          # hộp bao nhỏ, không phủ cả khung

    def test_qua_nhieu_cho_thi_gop_con_toi_da(self):
        rows = [[i, i + 1, (i % 5) * 0.2, (i // 5) * 0.2, .1, .03] for i in range(12)]
        self.assertLessEqual(len(tc.chia_cum(rows)), tc.TOI_DA_CUM)
        self.assertEqual(sum(len(r) for _, r in tc.chia_cum(rows)), 12)           # không mất đoạn nào

    def test_chu_chay_ngang_thi_khong_tach_ra_hang_chuc_cum(self):
        rows = [[i * .5, i * .5 + 1, 0.05 + i * 0.05, .5, .2, .03] for i in range(15)]
        self.assertLessEqual(len(tc.chia_cum(rows)), tc.TOI_DA_CUM)


class MoHinhTest(unittest.TestCase):
    def test_du_lieu_cu_khong_doi_chu_ky(self):
        # Thêm trường mới KHÔNG được làm đổi bản dump của quy trình cũ (chữ ký công đoạn "edit" sẽ thành STALE hàng loạt)
        d = AutoEdit(regions=[EditRegion(x=.1, y=.1, w=.2, h=.1)]).model_dump()
        self.assertNotIn("cover_texts", d)
        self.assertNotIn("crop", d)
        self.assertNotIn("windows", d["regions"][0])
        self.assertNotIn("replace", d["regions"][0])

    def test_co_che_chu_thi_co_ghi(self):
        d = AutoEdit(cover_texts=[CoverText(text=" YTB:  Nâu ReviewPhim ", replace=WatermarkText(text="KENH MOI"))]).model_dump()
        self.assertEqual(d["cover_texts"][0]["text"], "YTB: Nâu ReviewPhim")
        self.assertEqual(d["cover_texts"][0]["replace"]["text"], "KENH MOI")
        self.assertEqual(AutoEdit.model_validate(json.loads(json.dumps(d))).cover_texts[0].mode, "blur")

    def test_vung_theo_lich_khong_dung_voi_cach_che_cham(self):
        with self.assertRaises(Exception):
            EditRegion(x=.1, y=.1, w=.2, h=.1, mode="inpaint", windows=[[0, 1, .1, .1, .2, .1]])
        with self.assertRaises(Exception):
            EditRegion(x=.1, y=.1, w=.2, h=.1, mode="delogo", replace=WatermarkText(text="x"))
        with self.assertRaises(Exception):
            EditRegion(x=.1, y=.1, w=.2, h=.1, windows=[[2, 1, .1, .1, .2, .1]])
        with self.assertRaises(Exception):
            CoverText(text="a")


class CheTheoCuaSoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_ghi_mat_na_va_bo_loc(self):
        r = EditRegion(x=.1, y=.1, w=.3, h=.05, mode="blur", windows=[[0, 2, .1, .1, .3, .05], [2, 4, .5, .7, .3, .05]])
        lop = che_theo_cua_so.chuan_bi(r, 720, 1280, 0.0, 10.0, self.tmp)
        self.assertIsNotNone(lop)
        self.assertEqual(lop["x"] % 2, 0)
        self.assertEqual(lop["w"] % 2, 0)
        self.assertGreaterEqual(lop["w"], int(.7 * 720) - 4)                      # vùng bao phủ cả hai hộp
        txt = Path(lop["mat_na"]).read_text(encoding="utf-8")
        self.assertEqual(txt.count("duration"), 2)
        lop["i_mat_na"] = 1
        loc = ";".join(che_theo_cua_so.bo_loc(lop, "[0:v:0]", "[r0]", "z0"))
        self.assertIn("alphamerge", loc)
        self.assertTrue(loc.endswith("[r0]"))

    def test_tru_diem_cat_dau_va_bo_doan_nam_ngoai(self):
        r = EditRegion(x=.1, y=.1, w=.3, h=.05, windows=[[0, 1, .1, .1, .3, .05], [5, 7, .1, .1, .3, .05]])
        doan = che_theo_cua_so.cac_doan(r, 720, 1280, 4.0, 10.0)
        self.assertEqual(len(doan), 1)
        self.assertAlmostEqual(doan[0][0], 1.0)
        self.assertAlmostEqual(doan[0][1], 3.0)
        self.assertIsNone(che_theo_cua_so.chuan_bi(r, 720, 1280, 8.0, 10.0, self.tmp / "x"))

    def test_chu_de_tao_them_chuoi_anh_chu(self):
        r = EditRegion(x=.1, y=.1, w=.3, h=.05, windows=[[0, 2, .1, .1, .3, .05]], replace=WatermarkText(text="KENH MOI"))
        lop = che_theo_cua_so.chuan_bi(r, 720, 1280, 0.0, 10.0, self.tmp)
        self.assertIsNotNone(lop["chu"])
        lop["i_mat_na"], lop["i_chu"] = 1, 2
        loc = ";".join(che_theo_cua_so.bo_loc(lop, "[0:v:0]", "[r0]", "z0"))
        self.assertIn("[2:v]overlay", loc)


# ---------------------------------------------------------------- chạy thật: video tổng hợp + OCR + ffmpeg
def _san_sang_that() -> bool:
    from backend.shared.constants.cau_hinh import FFMPEG
    try:
        subprocess.run([FFMPEG, "-version"], capture_output=True, timeout=10, check=True)
    except Exception:
        return False
    return tc.san_sang()[0]


def tao_video(duong_dan: Path, giay: int = 12, w: int = 720, h: int = 1280, fps: int = 25, lich=None) -> None:
    """Video có chữ "YTB: Nâu ReviewPhim" nhảy vị trí theo `lich` [(từ giây, đến giây, (x, y) hoặc None)], một dòng phụ đề nền cố định không được che."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    from backend.shared.constants.cau_hinh import FFMPEG
    from backend.phu_de.services import dot_phu_de

    lich = lich if lich is not None else [(0, 2, (0.45, 0.10)), (2, 4, (0.05, 0.55)), (4, 6, (0.40, 0.85)), (6, 8, None), (8, giay + 1, (0.45, 0.10))]
    font_path, _ = dot_phu_de.font_path_cho_chu("Arial", True, "Nâu ReviewPhim")
    font = ImageFont.truetype(font_path, 34)
    nen = np.zeros((h, w, 3), np.uint8)
    for c in range(3):
        nen[:, :, c] = np.linspace(70 + c * 25, 180 - c * 15, h, dtype=np.uint8)[:, None]
    nen = np.clip(nen.astype(np.int16) + np.random.default_rng(3).integers(-10, 10, nen.shape), 0, 255).astype(np.uint8)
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
                d.text((int(vt[0] * w), int(vt[1] * h)), "YTB: Nâu ReviewPhim", font=font, fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
            cache[vt] = np.array(img).tobytes()
        p.stdin.write(cache[vt])
    p.stdin.close()
    p.wait()


def doc_khung(video: Path, giay: float) -> list:
    """OCR một khung của video: [chữ]."""
    import cv2
    import numpy as np
    from backend.shared.constants.cau_hinh import FFMPEG

    ra = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{giay}", "-i", str(video), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "bmp", "-"], capture_output=True).stdout
    anh = cv2.imdecode(np.frombuffer(ra, np.uint8), cv2.IMREAD_COLOR)
    return [d[0] for d in tc._doc_chu(anh)]


@unittest.skipUnless(_san_sang_that(), "Cần ffmpeg và RapidOCR")
class ChayThatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.video = cls.tmp / "nguon.mp4"
        tao_video(cls.video)
        cls._cache_cu = tc.THU_MUC_CACHE
        tc.THU_MUC_CACHE = cls.tmp / "cache"                                      # không ghi vào data/ thật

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

    def test_che_chu_nhay_vi_tri_va_giu_phu_de_khac(self):
        vung, ghi_chu = tc.dung_vung(str(self.video), 0.0, None, 12.0, [CoverText(text="YTB: Nâu ReviewPhim", mode="box")])
        self.assertEqual(ghi_chu, [])
        self.assertGreaterEqual(len(vung), 3)                                      # ba chỗ khác nhau = ba vùng bao nhỏ (không phải một vùng phủ cả màn hình)
        self.assertTrue(all(r.w < 0.6 and r.h < 0.2 for r in vung), [(r.w, r.h) for r in vung])
        out, _ = self._render(vung, "che")
        for giay in (1.0, 3.0, 5.0, 9.0):                                          # lúc chữ ở từng chỗ
            chu = " ".join(doc_khung(out, giay))
            self.assertNotIn("REVIEW", tc.chuan_hoa(chu), f"giây {giay}: chữ vẫn còn: {chu}")
            self.assertIn("DECOY", tc.chuan_hoa(chu), f"giây {giay}: dòng khác bị che nhầm: {chu}")

    def test_chu_khong_co_thi_khong_che_gi(self):
        vung, ghi_chu = tc.dung_vung(str(self.video), 0.0, None, 12.0, [CoverText(text="Một chuỗi chữ không bao giờ xuất hiện")])
        self.assertEqual(vung, [])
        self.assertEqual(len(ghi_chu), 1)

    def test_de_chu_khac_len_vung_che(self):
        vung, _ = tc.dung_vung(str(self.video), 0.0, None, 12.0, [CoverText(text="YTB: Nâu ReviewPhim", mode="box", replace=WatermarkText(text="KENH MOI", color="#FFFF00"))])
        out, _ = self._render(vung, "de")
        for giay in (1.0, 3.0, 5.0):
            chu = tc.chuan_hoa(" ".join(doc_khung(out, giay)))
            self.assertIn("KENHMOI", chu, f"giây {giay}: chưa thấy chữ đè: {chu}")
            self.assertNotIn("REVIEW", chu)

    def test_toc_do_render_ngang_voi_mot_vung_che_co_dinh(self):
        # Mốc so sánh công bằng: cũng mã hoá lại, chỉ khác là che MỘT vùng cố định bằng bộ lọc ffmpeg thường (không có che chữ theo lịch)
        vung, _ = tc.dung_vung(str(self.video), 0.0, None, 12.0, [CoverText(text="YTB: Nâu ReviewPhim")])
        _, co = self._render(vung, "do1")
        _, mau = self._render([EditRegion(x=.1, y=.1, w=.3, h=.05)], "do2")
        print(f"\n[tốc độ] render có che chữ theo lịch {co:.2f}s, che một vùng cố định {mau:.2f}s")
        self.assertLess(co, mau * 1.8 + 1.0)


if __name__ == "__main__":
    unittest.main()
