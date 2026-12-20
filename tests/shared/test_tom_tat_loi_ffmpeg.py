"""Rút gọn lỗi ffmpeg: hết bộ nhớ của máy (ENOMEM) phải báo rõ nguyên nhân và cách xử lý, không để địa chỉ bộ nhớ lọt vào lỗi."""

import unittest

from backend.shared.tac_vu.co_so_tac_vu import LOI_HET_BO_NHO, tom_tat_loi_ffmpeg

# stderr thật của lần dựng phim ~3 giờ lỗi ngày 20/12/2026 (phần đuôi)
HET_BO_NHO = ("[vf#0:0 @ 0000012edeb94a00] Error while filtering: Cannot allocate memory\n"
              "[fc#0 @ 0000012edeb93d00] Task finished with error code: -12 (Cannot allocate memory)\n"
              "[fc#0 @ 0000012edeb93d00] Terminating thread with return code -12 (Cannot allocate memory)\n")


class TomTatLoiFfmpegTest(unittest.TestCase):
    def test_het_bo_nho_bao_ro_nguyen_nhan(self):
        self.assertEqual(tom_tat_loi_ffmpeg(HET_BO_NHO), LOI_HET_BO_NHO)
        self.assertIn("bộ nhớ", LOI_HET_BO_NHO)

    def test_chi_co_dong_he_qua_van_bo_dia_chi(self):
        loi = tom_tat_loi_ffmpeg("[fc#0 @ 0000012edeb93d00] Task finished with error code: -22 (Invalid argument)\n")
        self.assertNotIn("0000012edeb93d00", loi)
        self.assertIn("Invalid argument", loi)

    def test_loi_thuong_giu_dong_nguyen_nhan(self):
        loi = tom_tat_loi_ffmpeg("[Parsed_boxblur_0 @ 000001fc] Invalid chroma_param radius value 12\nConversion failed!\n")
        self.assertEqual(loi, "[Parsed_boxblur_0] Invalid chroma_param radius value 12")


if __name__ == "__main__":
    unittest.main()
