"""Kiểm tra backend/shared/constants/cau_hinh.py."""

import unittest
from pathlib import Path

from backend.shared.constants.cau_hinh import (
    THU_MUC_GOC,
    THU_MUC_DU_LIEU,
    GIOI_HAN_CHIEU_CAO_TOI_DA,
    NEN_TANG,
    _so_nguyen_moi_truong,
)


class CauHinhTest(unittest.TestCase):
    def test_thu_muc_goc_ton_tai(self):
        self.assertTrue(isinstance(THU_MUC_GOC, Path))
        self.assertTrue(THU_MUC_GOC.is_dir())

    def test_thu_muc_du_lieu_hop_le(self):
        self.assertTrue(isinstance(THU_MUC_DU_LIEU, Path))

    def test_gioi_han_chieu_cao(self):
        self.assertEqual(GIOI_HAN_CHIEU_CAO_TOI_DA, 1080)

    def test_nen_tang_co_cac_kenh_chinh(self):
        cac_kenh = ["YouTube", "TikTok", "Facebook", "Douyin", "Bilibili", "Kuaishou"]
        for kenh in cac_kenh:
            self.assertIn(kenh, NEN_TANG)
            self.assertTrue(len(NEN_TANG[kenh]) > 0)

    def test_so_nguyen_moi_truong(self):
        self.assertEqual(_so_nguyen_moi_truong("BIEN_KHONG_CO_12345"), 0)


if __name__ == "__main__":
    unittest.main()
