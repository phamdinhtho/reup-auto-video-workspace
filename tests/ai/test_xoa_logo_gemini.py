"""Gỡ logo ngôi sao Gemini ở góc phải dưới ảnh (`ai/services/xoa_logo_gemini.py`, 17/11/2026). Ảnh tự dựng (nền chuyển màu, nhiễu, chữ trắng viền đen),
logo trộn bằng chính bản đồ alpha của module, có cả đường qua JPEG như ảnh Gemini thật."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from backend.ai.services import gemini_web, xoa_logo_gemini as x


def nen(w: int, h: int, hat: int = 0) -> Image.Image:
    """Nền chuyển màu (kèm nhiễu cố định), có chữ trắng viền đen chạy qua góc phải dưới như tên in lên ảnh bìa."""
    yy, xx = np.mgrid[0:h, 0:w]
    a = np.stack([20 + 120 * xx / w, 30 + 60 * yy / h, 90 - 40 * xx / w], axis=2)
    if hat:
        a = a + np.random.default_rng(hat).normal(0, 6, a.shape)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    ImageDraw.Draw(im).text((w - 170, h - 115), "CON", fill="white", stroke_width=3, stroke_fill="black", font_size=40)
    return im


def tron_logo(im: Image.Image, k: float = 1.0, dx: int = 0) -> Image.Image:
    """Trộn logo như Gemini: điểm ảnh = alpha·255 + (1 − alpha)·gốc, tâm cách mép phải/dưới CACH_MEP·k (dời ngang `dx` điểm ảnh)."""
    alpha = x.ban_do_alpha() if k == 1.0 else x._phong(x.ban_do_alpha(), k)
    a = np.asarray(im, dtype=np.float32).copy()
    w, h = im.size
    r = alpha.shape[0] // 2
    cx, cy = int(round(w - x.CACH_MEP * k)) + dx, int(round(h - x.CACH_MEP * k))
    o = a[cy - r:cy + r + 1, cx - r:cx + r + 1]
    a[cy - r:cy + r + 1, cx - r:cx + r + 1] = alpha[..., None] * 255.0 + (1 - alpha[..., None]) * o
    return Image.fromarray(np.round(a).astype(np.uint8))


def qua_jpeg(im: Image.Image, q: int = 92) -> Image.Image:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return Image.open(io.BytesIO(b.getvalue())).convert("RGB")


def lech(a: Image.Image, b: Image.Image, w: int, h: int, r: int = 30) -> tuple:
    """(sai lệch trung bình, lớn nhất) trong ô quanh chỗ logo."""
    cx, cy = w - x.CACH_MEP, h - x.CACH_MEP
    d = np.abs(np.asarray(a, np.float32) - np.asarray(b, np.float32))[cy - r:cy + r, cx - r:cx + r]
    return float(d.mean()), float(d.max())


class XoaLogoTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "1"})
        p.start()
        self.addCleanup(p.stop)

    def test_go_lay_lai_dung_diem_anh_goc(self):
        for w, h in ((1024, 572), (572, 1024), (1024, 1024)):
            goc = nen(w, h)
            ra, tt = x.xoa(tron_logo(goc))
            self.assertTrue(tt["xoa"], (w, h, tt))
            tb, _ = lech(ra, goc, w, h)
            self.assertLess(tb, 1.5, f"{w}x{h}: gỡ xong phải gần như đúng ảnh gốc")
            self.assertGreater(lech(tron_logo(goc), goc, w, h)[0], 4 * tb, "trước khi gỡ thì khác rõ")

    def test_qua_jpeg_nhu_anh_gemini_that(self):
        for hat in (0, 3):
            goc = nen(1024, 572, hat=hat)
            ra, tt = x.xoa(qua_jpeg(tron_logo(goc)))
            self.assertTrue(tt["xoa"], tt)
            self.assertGreaterEqual(tt["khop"], x.NGUONG_KHOP)
            tb, _ = lech(ra, goc, 1024, 572)
            nen_jpeg = lech(qua_jpeg(goc), goc, 1024, 572)[0]           # riêng việc nén JPEG ảnh không logo đã lệch chừng này
            self.assertLess(tb, nen_jpeg + 1.5, f"hạt {hat}: gỡ xong chỉ còn sai số cỡ của nén JPEG")
            self.assertLess(tb, lech(qua_jpeg(tron_logo(goc)), goc, 1024, 572)[0] / 2)

    def test_chu_di_qua_logo_khong_bi_nhoe(self):
        """Vá viền chỉ ở nền trơn: chữ trắng viền đen đi qua logo giữ nguyên (trước khi giới hạn, vá làm nhoè chữ, sai lệch 194)."""
        goc = nen(1024, 572)
        ra, _ = x.xoa(tron_logo(goc))
        cx, cy, r = 1024 - x.CACH_MEP, 572 - x.CACH_MEP, 30
        d = np.abs(np.asarray(ra, np.float32) - np.asarray(goc, np.float32)).max(axis=2)[cy - r:cy + r, cx - r:cx + r]
        self.assertLessEqual(int((d > 40).sum()), 5)

    def test_anh_khong_co_logo_giu_nguyen_tung_diem_anh(self):
        for hat in (0, 5):
            goc = nen(1024, 572, hat=hat)
            ra, tt = x.xoa(goc)
            self.assertFalse(tt["xoa"], tt)
            self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(goc)), "không chắc có logo thì không đụng vào ảnh")

    def test_logo_lech_cho_khong_go(self):
        """Logo ở chỗ khác (Google đổi vị trí) thì không gỡ ở chỗ cũ, tránh vẽ ra ngôi sao tối."""
        a = tron_logo(nen(1024, 572), dx=6)
        ra, tt = x.xoa(a)
        self.assertFalse(tt["xoa"], tt)
        self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(a)))

    def test_anh_lon_hon_thu_logo_phong_theo_canh_dai(self):
        goc = nen(2048, 1144)
        ra, tt = x.xoa(tron_logo(goc, k=2.0))
        self.assertTrue(tt["xoa"], tt)
        cx, cy, r = 2048 - 180, 1144 - 180, 60
        d = np.abs(np.asarray(ra, np.float32) - np.asarray(goc, np.float32))[cy - r:cy + r, cx - r:cx + r].mean()
        self.assertLess(d, 2.0)

    def test_tat_bang_bien_moi_truong(self):
        a = tron_logo(nen(1024, 572))
        with mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "0"}):
            ra, tt = x.xoa(a)
        self.assertFalse(tt["xoa"])
        self.assertTrue(np.array_equal(np.asarray(ra), np.asarray(a)))

    def test_anh_qua_nho_khong_loi(self):
        ra, tt = x.xoa(Image.new("RGB", (100, 80), "gray"))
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
        goc = nen(1024, 572)
        with mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "1"}):
            ra = self._luu(tron_logo(goc))
        self.assertLess(lech(ra, goc, 1024, 572)[0], 3.0)

    def test_go_hong_van_luu_anh(self):
        goc = tron_logo(nen(1024, 572))
        with mock.patch.object(x, "xoa", side_effect=RuntimeError("hỏng")):
            ra = self._luu(goc)
        self.assertEqual(ra.size, (1024, 572))
        self.assertGreater(lech(ra, nen(1024, 572), 1024, 572)[0], 5.0, "gỡ hỏng thì lưu nguyên ảnh (còn logo)")


if __name__ == "__main__":
    unittest.main()
