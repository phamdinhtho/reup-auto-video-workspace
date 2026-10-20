"""Dải che phụ đề gốc: vị trí theo mẫu (trên/giữa/dưới) và vị trí canh tay (`top`)."""

import unittest

from backend.mo_hinh import CoverSubs
from backend.services.giong_noi import long_tieng as dub


class MepTrenDaiChe(unittest.TestCase):
    def test_preset_positions(self):
        self.assertAlmostEqual(dub._mep_tren_dai_che(CoverSubs(position="top", height=0.2)), 0.01)
        self.assertAlmostEqual(dub._mep_tren_dai_che(CoverSubs(position="middle", height=0.2)), 0.4)
        self.assertAlmostEqual(dub._mep_tren_dai_che(CoverSubs(position="bottom", height=0.2)), 0.79)

    def test_manual_top_wins_over_position(self):
        c = CoverSubs(position="bottom", height=0.16, top=0.55)
        self.assertAlmostEqual(dub._mep_tren_dai_che(c), 0.55)

    def test_manual_top_is_kept_inside_the_frame(self):
        c = CoverSubs(height=0.4, top=0.9)
        self.assertAlmostEqual(dub._mep_tren_dai_che(c), 0.6)

    def test_old_payload_without_top_still_valid(self):
        c = CoverSubs(**{"mode": "blur", "position": "middle", "height": 0.18})
        self.assertIsNone(c.top)


if __name__ == "__main__":
    unittest.main()
