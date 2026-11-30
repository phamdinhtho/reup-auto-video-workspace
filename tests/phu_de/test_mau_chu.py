"""Học cặp (màu chữ, màu viền) của phụ đề in trên hình (`phu_de/services/mau_chu.py`, 30/11/2026). Người dùng: "nếu phụ đề khác dạng, ví dụ màu khác hoặc font chữ
khác thì máy không cut được dẫn đến thiếu phụ đề"; video thật: lời cô gái chữ trắng viền HỒNG bị bỏ sót gần 1/3 lời thoại. Khung tự vẽ bằng Pillow, numpy thật."""
import unittest

import numpy as np

from backend.phu_de.services import mau_chu

W, H = 480, 270
TRANG, DEN, HONG, VANG, DA = (255, 255, 255), (0, 0, 0), (235, 100, 150), (255, 230, 0), (215, 180, 150)
KIEU = {"trang_den": (TRANG, DEN), "trang_hong": (TRANG, HONG), "vang_den": (VANG, DEN)}


def _font(co: int):
    from PIL import ImageFont
    for ten in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(ten, co)
        except OSError:
            continue
    return ImageFont.load_default(size=co)


def o(rgb) -> int:
    return int(mau_chu.o_mau(np.array([[rgb]], np.uint8))[0, 0])


def khung(chu: str | None = None, kieu: str = "trang_den", y: int = 225, da: bool = True, seed: int = 0) -> np.ndarray:
    """Khung 480x270: nền tầm trung có nhiễu, một "mặt người" (mảng da lớn, tóc tối phía trên) ở hàng NGẪU NHIÊN, và một dòng chữ có viền ở hàng `y`."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(seed)
    anh = Image.fromarray(rng.integers(70, 140, (H, W, 3)).astype(np.uint8))
    ve = ImageDraw.Draw(anh)
    if da:
        x, yy = int(rng.integers(20, W - 160)), int(rng.integers(0, H - 130))
        ve.ellipse([x, yy, x + 130, yy + 130], fill=DA)
        ve.rectangle([x + 10, yy, x + 120, yy + 25], fill=(20, 15, 10))
    if chu:
        fill, vien = KIEU[kieu]
        ve.text((W // 2, y), chu, font=_font(24), fill=fill, stroke_width=3, stroke_fill=vien, anchor="mm")
    return np.asarray(anh)


class DoSangTest(unittest.TestCase):
    def test_diem_trang_khong_tran_so(self):
        """int16 tràn số với điểm trắng (255 x 150 > 32767): điểm trắng thành "tối" (đã dính khi đo thử)."""
        self.assertEqual(int(mau_chu.do_sang(np.array([[TRANG]], np.uint8))[0, 0]), 255)
        self.assertEqual(int(mau_chu.do_sang(np.array([[DEN]], np.uint8))[0, 0]), 0)


class MatNaTest(unittest.TestCase):
    def test_quy_tac_cu_khong_nhan_chu_trang_vien_hong_cap_hoc_duoc_thi_nhan(self):
        anh = khung("PINK OUTLINE", "trang_hong", da=False)
        nguong = 0.004 * W * 40                                                          # ngưỡng "có chữ" của một dải cao ~40 điểm ảnh
        self.assertLess(int(mau_chu.mat_na_mac_dinh(anh).sum()), nguong, "lỗi cũ: chữ trắng viền hồng không có viền tối")
        self.assertGreater(int(mau_chu.mat_na(anh, [(o(TRANG), o(HONG))]).sum()), 5 * nguong)

    def test_khong_co_cap_thi_y_nhu_quy_tac_cu(self):
        anh = khung("WHITE BLACK", "trang_den")
        self.assertTrue(np.array_equal(mau_chu.mat_na(anh, ()), mau_chu.mat_na_mac_dinh(anh)))
        self.assertGreater(int(mau_chu.mat_na_mac_dinh(anh).sum()), 200, "chữ trắng viền đen: quy tắc cũ vẫn nhận")


class HocCapTest(unittest.TestCase):
    """Phụ đề trắng viền đen (đa số), trắng viền hồng, vàng viền đen ở CÙNG một dải; mặt người ở hàng ngẫu nhiên mọi khung."""

    @classmethod
    def setUpClass(cls):
        cls.hoc = mau_chu.HocCap(H, W)
        cac = ["trang_den"] * 20 + ["trang_hong"] * 10 + ["vang_den"] * 6 + [None] * 8
        for i, kieu in enumerate(cac):
            cls.hoc.them(khung(f"LINE NUMBER {i}" if kieu else None, kieu or "trang_den", seed=i))
        cls.uv = cls.hoc.ung_vien()
        cls.dai = cls.hoc.dai_chinh(())
        cls.cap = cls.hoc.loc(cls.uv, *cls.dai)

    def test_dai_phu_de_dung_cho(self):
        r0, r1 = self.dai
        self.assertLessEqual(r0, 225)
        self.assertGreaterEqual(r1, 225)
        self.assertLess(r1 - r0, mau_chu.CAO_CUA_SO * H + 1)

    def test_hoc_ra_cap_trang_hong_va_vang_den(self):
        self.assertIn((o(TRANG), o(HONG)), self.cap)
        self.assertIn((o(VANG), o(DEN)), self.cap)

    def test_khong_hoc_mep_mang_da_va_cap_trang_den_da_co(self):
        self.assertFalse([c for c in self.uv if c[0] == o(DA)], "mép mặt người (da cạnh tóc) rải nhiều hàng: không phải phụ đề")
        self.assertNotIn((o(TRANG), o(DEN)), self.uv, "trắng viền đen là quy tắc cũ, không học lại")
        self.assertLessEqual(len(self.cap), mau_chu.CAP_TOI_DA)

    def test_mat_na_khung_luu_gon_dung_bang_tinh_lai(self):
        anh = khung("LINE NUMBER 25", "trang_hong", seed=25)
        self.assertTrue(np.array_equal(self.hoc.mat_na(25, self.cap), mau_chu.mat_na(anh, self.cap)))

    def test_cap_tap_trung_o_cho_khac_dai_phu_de_bi_loc(self):
        """Chú thích vàng viền đen luôn ở TRÊN khung (như "*主动" của video thật): có dáng phụ đề nhưng không thuộc dải phụ đề dưới."""
        hoc = mau_chu.HocCap(H, W)
        for i in range(30):
            from PIL import Image, ImageDraw
            anh = Image.fromarray(khung(f"LINE {i}", "trang_den", seed=i))
            if i % 3 == 0:
                ImageDraw.Draw(anh).text((W // 2, 40), "*NOTE", font=_font(24), fill=VANG, stroke_width=3, stroke_fill=DEN, anchor="mm")
            hoc.them(np.asarray(anh))
        uv = hoc.ung_vien()
        self.assertIn((o(VANG), o(DEN)), uv, "chú thích lặp lại ở một chỗ cố định: có dáng phụ đề")
        self.assertNotIn((o(VANG), o(DEN)), hoc.loc(uv, *hoc.dai_chinh(())), "nhưng nằm ngoài dải phụ đề nên bị lọc")

    def test_tuong_ca_ro_o_day_khung_khong_phai_phu_de(self):
        """Video trẻ em thật KHÔNG có phụ đề: tường ca-rô xanh dương/trắng luôn ở đáy khung, cặp trắng/xanh tập trung một dải như phụ đề nhưng là ô lớn (không mảnh)."""
        hoc = mau_chu.HocCap(H, W)
        for i in range(30):
            anh = khung(None, seed=i).copy()
            lech = (i * 7) % 40                                          # máy quay lắc nhẹ: ô ca-rô dời ngang
            for r in range(195, H, 25):
                for c in range(-40, W, 40):
                    x = c + lech + (20 if (r // 25) % 2 else 0)
                    anh[r:r + 25, max(0, x):max(0, x + 20)] = (255, 255, 255)
                    anh[r:r + 25, max(0, x + 20):max(0, x + 40)] = (30, 60, 220)
            hoc.them(anh)
        self.assertEqual(hoc.ung_vien(), [], "ô ca-rô: không học cặp nào")

    def test_khong_co_phu_de_thi_khong_co_dai(self):
        hoc = mau_chu.HocCap(H, W)
        for i in range(20):
            hoc.them(khung(None, seed=i))
        self.assertEqual(hoc.ung_vien(), [])
        self.assertIsNone(hoc.dai_chinh(()))


if __name__ == "__main__":
    unittest.main()
