"""Hằng số riêng của domain tai_ve (nền tảng được hỗ trợ, trần độ phân giải, fps): nằm ở service của domain, không ở shared/constants."""

import unittest

from backend.tai_ve.services import nen_tang, phan_tich_video


class NenTangTest(unittest.TestCase):
    def test_nen_tang_co_cac_kenh_chinh(self):
        for kenh in ("YouTube", "TikTok", "Facebook", "Douyin", "Bilibili", "Kuaishou"):
            self.assertIn(kenh, nen_tang.NEN_TANG)
            self.assertTrue(len(nen_tang.NEN_TANG[kenh]) > 0)

    def test_nhan_dien_theo_dung_bang_nen_tang(self):
        self.assertEqual(nen_tang.nhan_dien_nen_tang("https://www.youtube.com/watch?v=abc"), "YouTube")
        self.assertEqual(nen_tang.nhan_dien_nen_tang("https://b23.tv/xyz"), "Bilibili")
        self.assertIsNone(nen_tang.nhan_dien_nen_tang("https://evil.example/youtube.com"))

    def test_cookie_chia_theo_cung_bang(self):
        from backend.tai_ve.services import cookie_nen_tang
        self.assertIs(cookie_nen_tang.NEN_TANG, nen_tang.NEN_TANG)
        self.assertNotIn("Kuaishou", cookie_nen_tang.NEN_TANG_HO_TRO_COOKIE)


class GioiHanPhanGiaiTest(unittest.TestCase):
    def test_tran_do_phan_giai_la_1080(self):
        self.assertEqual(phan_tich_video.GIOI_HAN_CHIEU_CAO_TOI_DA, 1080)

    def test_fps_toi_da_la_so_khong_am(self):
        self.assertIsInstance(phan_tich_video.FPS_TOI_DA, int)
        self.assertGreaterEqual(phan_tich_video.FPS_TOI_DA, 0)


if __name__ == "__main__":
    unittest.main()
