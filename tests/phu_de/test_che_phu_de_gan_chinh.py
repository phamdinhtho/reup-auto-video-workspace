"""Dải che phụ đề gốc: vị trí theo mẫu (trên/giữa/dưới) và vị trí canh tay (`top`)."""

import tempfile
import unittest
from pathlib import Path

from backend.dung_video.models.chinh_sua import SubStyle
from backend.dung_video.models.tu_dong_chinh_sua import CoverSubs
from backend.giong_noi.services import long_tieng as dub
from backend.phu_de.services import che_phu_de, dot_phu_de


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


class DaiDatPhuDe(unittest.TestCase):
    """Phụ đề mới nằm đúng dải đã che phụ đề gốc."""

    CUA_SO = [[0.0, 10.0, 0.70, 0.76], [10.0, 20.0, 0.82, 0.88]]

    def test_picks_the_window_overlapping_the_cue_most(self):
        tim = che_phu_de.dai_dat_phu_de(self.CUA_SO, (0.8, 0.96))
        self.assertEqual(tim(2.0, 4.0), (0.70, 0.76))
        self.assertEqual(tim(12.0, 15.0), (0.82, 0.88))
        self.assertEqual(tim(8.0, 13.0), (0.82, 0.88))        # trùm hai đoạn: đoạn nào trùm nhiều hơn thì thắng

    def test_cue_outside_every_window_follows_the_nearest_one(self):
        tim = che_phu_de.dai_dat_phu_de([[0.0, 5.0, 0.70, 0.76], [30.0, 40.0, 0.82, 0.88]], (0.8, 0.96))
        self.assertEqual(tim(6.0, 8.0), (0.70, 0.76))
        self.assertEqual(tim(27.0, 29.0), (0.82, 0.88))

    def test_without_windows_uses_the_fixed_band(self):
        self.assertEqual(che_phu_de.dai_dat_phu_de(None, (0.8, 0.96))(1.0, 2.0), (0.8, 0.96))
        self.assertEqual(che_phu_de.dai_dat_phu_de([["x"], [5, 1, 0.2, 0.3]], (0.8, 0.96))(1.0, 2.0), (0.8, 0.96))   # đoạn hỏng bị bỏ


@unittest.skipUnless(dot_phu_de.available(), "chưa có Pillow hoặc font")
class PhuDeMoiTrungDaiChe(unittest.TestCase):
    W, H = 360, 640

    def _hang_co_chu(self, dai):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            lst, count = dot_phu_de.render_overlay([[0.0, 2.0, "Xin chào các bạn"]], SubStyle(), self.W, self.H, out, dai=dai)
            self.assertEqual(count, 1)
            alpha = Image.open(out / "c0000.png").getchannel("A")
        hang = [y for y in range(self.H) if alpha.crop((0, y, self.W, y + 1)).getbbox()]
        return min(hang) / self.H, (max(hang) + 1) / self.H

    def test_text_sits_inside_the_cover_band(self):
        tren, duoi = self._hang_co_chu(che_phu_de.dai_dat_phu_de([[0.0, 5.0, 0.60, 0.70]], (0.8, 0.96)))
        self.assertGreaterEqual(tren, 0.58)
        self.assertLessEqual(duoi, 0.72)

    def test_without_band_keeps_the_style_position(self):
        tren, duoi = self._hang_co_chu(None)
        self.assertGreater(tren, 0.85)             # mặc định: sát đáy khung


if __name__ == "__main__":
    unittest.main()
