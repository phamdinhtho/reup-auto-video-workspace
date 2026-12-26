"""Hằng số tải vào Kho (`KHO_*`) nằm ở `luu_vao_kho.py`, không ở shared/constants: giá trị mặc định và khoảng hợp lệ."""

import unittest

from backend.kho_video.services import luu_vao_kho


class HangSoKhoTest(unittest.TestCase):
    def test_so_ket_noi_trong_khoang_1_den_8(self):
        self.assertGreaterEqual(luu_vao_kho.KHO_SO_KET_NOI, 1)
        self.assertLessEqual(luu_vao_kho.KHO_SO_KET_NOI, 8)

    def test_cho_truc_tiep_it_nhat_20_giay(self):
        self.assertGreaterEqual(luu_vao_kho.KHO_CHO_TRUC_TIEP, 20)
        self.assertEqual(luu_vao_kho.DIRECT_DEADLINE, luu_vao_kho.KHO_CHO_TRUC_TIEP)

    def test_may_chu_bilibili_chi_nhan_ten_mien_bilivideo(self):
        for may_chu in luu_vao_kho.KHO_BILIBILI_MAY_CHU:
            self.assertTrue(may_chu.endswith(".bilivideo.com"), may_chu)

    def test_fps_va_uu_tien_1080_co_kieu_dung(self):
        self.assertIsInstance(luu_vao_kho.KHO_FPS_TOI_DA, int)
        self.assertGreaterEqual(luu_vao_kho.KHO_FPS_TOI_DA, 0)
        self.assertIsInstance(luu_vao_kho.KHO_UU_TIEN_1080, bool)


if __name__ == "__main__":
    unittest.main()
