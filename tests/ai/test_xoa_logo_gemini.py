"""Gỡ logo ngôi sao Gemini ở góc phải dưới ảnh (`ai/services/xoa_logo_gemini.py`, 17/11/2026; hình học theo căn bậc hai diện tích từ 09/12/2026). Ảnh tự
dựng (nền chuyển màu, nhiễu, có / không có chữ trắng viền đen chạy qua góc phải dưới), logo trộn bằng chính bản đồ alpha của module, có cả đường qua JPEG
như ảnh Gemini thật."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from backend.ai.services import gemini_web, xoa_logo_gemini as x

try:
    import cv2  # noqa: F401
    CO_CV2 = True
except Exception:
    CO_CV2 = False


def nen(w: int, h: int, hat: int = 0, chu: bool = True) -> Image.Image:
    """Nền chuyển màu (kèm nhiễu cố định); `chu`: có chữ trắng viền đen chạy qua góc phải dưới (đè lên chỗ logo) như tên in lên ảnh bìa."""
    yy, xx = np.mgrid[0:h, 0:w]
    a = np.stack([20 + 120 * xx / w, 30 + 60 * yy / h, 90 - 40 * xx / w], axis=2)
    if hat:
        a = a + np.random.default_rng(hat).normal(0, 6, a.shape)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if chu:
        ImageDraw.Draw(im).text((w - 170, h - 115), "CON", fill="white", stroke_width=3, stroke_fill="black", font_size=40)
    return im


def tam(w: int, h: int, k: float | None = None) -> tuple:
    """Tâm logo dự kiến (x, y) ở ảnh w×h: cách hai mép CACH_MEP·k, k mặc định theo căn bậc hai diện tích (`ti_le_logo`)."""
    k = x.ti_le_logo(w, h) if k is None else k
    return int(round(w - x.CACH_MEP * k)), int(round(h - x.CACH_MEP * k))


def tron_logo(im: Image.Image, k: float | None = None, dx: int = 0, dd: int = 0, co: float = 1.0) -> Image.Image:
    """Trộn logo như Gemini: điểm ảnh = alpha·255 + (1 − alpha)·gốc, tâm ở `tam` (k mặc định theo diện tích), dời ngang `dx` điểm ảnh, dời dọc đường chéo
    `dd` (xa mép hơn), cỡ nhân thêm `co`."""
    w, h = im.size
    k = x.ti_le_logo(w, h) if k is None else k
    alpha = x.ban_do_alpha() if abs(k * co - 1.0) < 1e-3 else x._phong(x.ban_do_alpha(), k * co)
    a = np.asarray(im, dtype=np.float32).copy()
    r = alpha.shape[0] // 2
    cx, cy = tam(w, h, k)
    cx, cy = cx + dx - dd, cy - dd
    o = a[cy - r:cy + r + 1, cx - r:cx + r + 1]
    a[cy - r:cy + r + 1, cx - r:cx + r + 1] = alpha[..., None] * 255.0 + (1 - alpha[..., None]) * o
    return Image.fromarray(np.round(a).astype(np.uint8))


def qua_jpeg(im: Image.Image, q: int = 92) -> Image.Image:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return Image.open(io.BytesIO(b.getvalue())).convert("RGB")


def lech(a: Image.Image, b: Image.Image, w: int, h: int, r: int = 30, dd: int = 0) -> tuple:
    """(sai lệch trung bình, lớn nhất) trong ô quanh chỗ logo."""
    cx, cy = tam(w, h)
    cx, cy = cx - dd, cy - dd
    d = np.abs(np.asarray(a, np.float32) - np.asarray(b, np.float32))[cy - r:cy + r, cx - r:cx + r]
    return float(d.mean()), float(d.max())


class XoaLogoTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "1"})
        p.start()
        self.addCleanup(p.stop)

    def test_go_lay_lai_dung_diem_anh_goc_moi_kho(self):
        """Cỡ đo thật: 1024×572 (bản đo đầu), 825×1024 và 1280×720 (09/12/2026), cộng khổ dọc và vuông."""
        for w, h in ((1024, 572), (572, 1024), (1024, 1024), (825, 1024), (1280, 720)):
            goc = nen(w, h, chu=False)
            ra, tt = x.xoa(tron_logo(goc))
            self.assertTrue(tt["xoa"], (w, h, tt))
            tb, _ = lech(ra, goc, w, h)
            self.assertLess(tb, 1.5, f"{w}x{h}: gỡ xong phải gần như đúng ảnh gốc")
            self.assertGreater(lech(tron_logo(goc), goc, w, h)[0], 4 * tb, "trước khi gỡ thì khác rõ")

    def test_logo_phong_theo_dien_tich_khong_theo_canh_dai(self):
        """825×1024: logo thật cách mép 107 điểm ảnh (cạnh dài 1024 nên bản cũ đoán 90 và không gỡ)."""
        self.assertEqual(tam(825, 1024), (825 - 108, 1024 - 108))
        self.assertAlmostEqual(x.ti_le_logo(1024, 572), 1.0)
        goc = nen(825, 1024, chu=False)
        _, tt = x.xoa(tron_logo(goc))
        self.assertTrue(tt["xoa"], tt)
        self.assertIn(tt["tam"][0], range(105, 111))
        self.assertEqual(tt["tam"][0], tt["tam"][1], "tâm logo cách hai mép bằng nhau")

    def test_tam_lech_vai_diem_anh_doc_duong_cheo_van_go(self):
        """1280×720 thật: dự kiến 113, logo ở 115 (lệch 2); thử lệch tới 3 điểm ảnh mỗi phía."""
        for dd in (-3, 2, 3):
            goc = nen(1280, 720, chu=False)
            ra, tt = x.xoa(tron_logo(goc, dd=dd))
            self.assertTrue(tt["xoa"], (dd, tt))
            self.assertLess(lech(ra, goc, 1280, 720, dd=dd)[0], 1.5, dd)

    def test_qua_jpeg_nhu_anh_gemini_that(self):
        for hat in (0, 3):
            goc = nen(1024, 572, hat=hat, chu=False)
            ra, tt = x.xoa(qua_jpeg(tron_logo(goc)))
            self.assertTrue(tt["xoa"], tt)
            self.assertGreaterEqual(tt["khop"], x.NGUONG_KHOP)
            tb, _ = lech(ra, goc, 1024, 572)
            nen_jpeg = lech(qua_jpeg(goc), goc, 1024, 572)[0]           # riêng việc nén JPEG ảnh không logo đã lệch chừng này
            self.assertLess(tb, nen_jpeg + 1.5, f"hạt {hat}: gỡ xong chỉ còn sai số cỡ của nén JPEG")
            self.assertLess(tb, lech(qua_jpeg(tron_logo(goc)), goc, 1024, 572)[0] / 2)

    def test_logo_duoi_chu_chi_go_khi_da_co_nguoi_thay(self):
        """Logo nằm dưới nét chữ: viền trước / sau khi gỡ đều do chữ quyết định, giống ô không logo, nên tự gỡ KHÔNG đụng vào (đổi lấy việc không gỡ nhầm);
        Claude đã thấy dấu lấp lánh (`rong=True`) thì gỡ, và vá viền chỉ ở nền trơn: chữ đi qua logo giữ nguyên (trước khi giới hạn, vá làm nhoè chữ, sai lệch 194)."""
        goc = nen(1024, 572)
        co_logo = tron_logo(goc)
        ra, tt = x.xoa(co_logo)
        self.assertFalse(tt["xoa"], tt)
        self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(co_logo)))
        ra, tt = x.xoa(co_logo, rong=True)
        self.assertTrue(tt["xoa"], tt)
        self.assertEqual(tt["cach"], "chinh_xac")
        self.assertLess(lech(ra, goc, 1024, 572)[0], 1.5)
        cx, cy = tam(1024, 572)
        r = 30
        d = np.abs(np.asarray(ra, np.float32) - np.asarray(goc, np.float32)).max(axis=2)[cy - r:cy + r, cx - r:cx + r]
        self.assertLessEqual(int((d > 40).sum()), 5)

    def test_anh_khong_co_logo_giu_nguyen_tung_diem_anh(self):
        for hat in (0, 5):
            for chu in (True, False):
                goc = nen(1024, 572, hat=hat, chu=chu)
                for rong in (False, True):
                    ra, tt = x.xoa(goc, rong=rong)
                    self.assertFalse(tt["xoa"], (hat, chu, rong, tt))
                    self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(goc)), "không chắc có logo thì không đụng vào ảnh")

    def test_logo_lech_cheo_khong_tu_go(self):
        """Logo lệch khỏi đường chéo (Google đổi vị trí) thì tự gỡ không đụng vào chỗ cũ, tránh vẽ ra ngôi sao tối."""
        a = tron_logo(nen(1024, 572, chu=False), dx=6)
        ra, tt = x.xoa(a)
        self.assertFalse(tt["xoa"], tt)
        self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(a)))

    @unittest.skipUnless(CO_CV2, "dò rộng cần OpenCV")
    def test_logo_doi_cho_doi_co_thi_do_rong_tim_ra(self):
        """Claude đã thấy dấu lấp lánh mà chỗ dự kiến không có (logo xa mép hơn 25 điểm ảnh, to hơn 20%): dò rộng bằng khớp mẫu tìm ra và gỡ."""
        goc = nen(1024, 572, chu=False)
        a = tron_logo(goc, dd=25, co=1.2)
        self.assertFalse(x.xoa(a)[1]["xoa"])
        ra, tt = x.xoa(a, rong=True)
        self.assertTrue(tt["xoa"], tt)
        self.assertEqual(tt["cach"], "do_rong")
        self.assertLess(lech(ra, goc, 1024, 572, dd=25, r=40)[0], 2.0)

    def test_anh_lon_hon_thu_logo_phong_theo_dien_tich(self):
        goc = nen(2048, 1144, chu=False)
        ra, tt = x.xoa(tron_logo(goc))
        self.assertTrue(tt["xoa"], tt)
        cx, cy, r = 2048 - 180, 1144 - 180, 60
        d = np.abs(np.asarray(ra, np.float32) - np.asarray(goc, np.float32))[cy - r:cy + r, cx - r:cx + r].mean()
        self.assertLess(d, 2.0)

    def test_tat_bang_bien_moi_truong(self):
        a = tron_logo(nen(1024, 572, chu=False))
        with mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "0"}):
            for rong in (False, True):
                ra, tt = x.xoa(a, rong=rong)
                self.assertFalse(tt["xoa"])
                self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(a)))

    def test_anh_qua_nho_khong_loi(self):
        for rong in (False, True):
            ra, tt = x.xoa(Image.new("RGB", (100, 80), "gray"), rong=rong)
            self.assertFalse(tt["xoa"])
            self.assertEqual(ra.size, (100, 80))


class LuuAnhGeminiTest(unittest.TestCase):
    """`gemini_web._save_jpeg`: mọi ảnh Gemini (ảnh bìa, ảnh bài viết tab Nội dung) được gỡ logo trước khi lưu; gỡ hỏng thì vẫn lưu ảnh."""

    def _luu(self, im: Image.Image) -> Image.Image:
        b = io.BytesIO()
        im.save(b, "PNG")
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / "ra.jpg"
            gemini_web._save_jpeg(b.getvalue(), dst)
            return Image.open(dst).convert("RGB")

    def test_luu_anh_da_go_logo(self):
        goc = nen(1024, 572, chu=False)
        with mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "1"}):
            ra = self._luu(tron_logo(goc))
        self.assertLess(lech(ra, goc, 1024, 572)[0], 3.0)

    def test_go_hong_van_luu_anh(self):
        goc = tron_logo(nen(1024, 572, chu=False))
        with mock.patch.object(x, "xoa", side_effect=RuntimeError("hỏng")):
            ra = self._luu(goc)
        self.assertEqual(ra.size, (1024, 572))
        self.assertGreater(lech(ra, nen(1024, 572, chu=False), 1024, 572)[0], 5.0, "gỡ hỏng thì lưu nguyên ảnh (còn logo)")


if __name__ == "__main__":
    unittest.main()
