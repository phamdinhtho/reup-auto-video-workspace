"""Kiểm tra backend/shared/constants/cau_hinh.py."""

import unittest
from pathlib import Path

from backend.shared.constants.cau_hinh import (
    THU_MUC_GOC,
    THU_MUC_DU_LIEU,
    so_nguyen_moi_truong,
)


class CauHinhTest(unittest.TestCase):
    def test_thu_muc_goc_ton_tai(self):
        self.assertTrue(isinstance(THU_MUC_GOC, Path))
        self.assertTrue(THU_MUC_GOC.is_dir())

    def test_thu_muc_du_lieu_hop_le(self):
        self.assertTrue(isinstance(THU_MUC_DU_LIEU, Path))

    def test_so_nguyen_moi_truong(self):
        self.assertEqual(so_nguyen_moi_truong("BIEN_KHONG_CO_12345"), 0)

    def test_chi_giu_hang_so_cap_he_thong(self):
        """Hằng số chỉ một domain dùng nằm ở service của domain đó (xem backend/AGENTS.md), không quay lại cau_hinh."""
        from backend.shared.constants import cau_hinh
        for ten in ("NEN_TANG", "FPS_TOI_DA", "GIOI_HAN_CHIEU_CAO_TOI_DA", "KHO_FPS_TOI_DA", "KHO_SO_KET_NOI", "KHO_UU_TIEN_1080",
                    "KHO_CHO_TRUC_TIEP", "KHO_BILIBILI_MAY_CHU"):
            self.assertFalse(hasattr(cau_hinh, ten), ten)


if __name__ == "__main__":
    unittest.main()
