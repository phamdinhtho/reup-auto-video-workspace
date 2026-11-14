"""Font của phụ đề cứng và watermark: Arial Black, Georgia, Trebuchet MS thiếu dấu tiếng Việt (đã đo 28/10/2026: thiếu 92/146 chữ) nên
bộ vẽ phải tự thay font đủ chữ, không để ra ô vuông. Tên font vẫn hợp lệ để cấu hình đã lưu không bị từ chối."""

import tempfile
import unittest
from pathlib import Path

from backend.dung_video.models.chinh_sua import SubStyle, WatermarkText
from backend.phu_de.services import dot_phu_de

CHU = "Phần 6 | Ai Nói Công Tử Ăn Chơi Không Thể Làm Trạng Nguyên? ẦỬƠỂẠ ắằẵặ ịỵ đĐ"
FONT_THIEU = ("Arial Black", "Georgia", "Trebuchet MS")
FONT_DU = ("Arial", "Verdana", "Tahoma", "Times New Roman")


def _co_font(ten: str) -> bool:
    return bool(dot_phu_de._find(dot_phu_de.FONT_FILES[ten][0]))


@unittest.skipUnless(dot_phu_de.available(), "chưa có Pillow hoặc font")
class FontCoChuTest(unittest.TestCase):
    def test_every_font_in_the_list_resolves_to_a_font_with_all_vietnamese_letters(self):
        for ten in FONT_THIEU + FONT_DU:
            if not _co_font(ten):
                continue
            for dam in (True, False):
                with self.subTest(font=ten, dam=dam):
                    duong_dan, _ = dot_phu_de.font_path_cho_chu(ten, dam, CHU)
                    self.assertEqual(dot_phu_de.glyph_thieu(duong_dan, CHU), [])

    def test_a_complete_font_is_kept(self):
        for ten in FONT_DU:
            if _co_font(ten):
                self.assertEqual(dot_phu_de.font_path_cho_chu(ten, True, CHU), dot_phu_de.font_path(ten, True))

    def test_latin_text_keeps_the_chosen_font_even_if_it_lacks_vietnamese(self):
        for ten in FONT_THIEU:
            if _co_font(ten):
                self.assertEqual(dot_phu_de.font_path_cho_chu(ten, True, "Hello world 123"), dot_phu_de.font_path(ten, True))

    def test_the_old_font_really_was_missing_letters(self):
        # chứng minh phép đo bắt đúng lỗi cũ (máy không có font đó thì bỏ qua)
        for ten in FONT_THIEU:
            if _co_font(ten):
                duong_dan, _ = dot_phu_de.font_path(ten, True)
                self.assertTrue(dot_phu_de.glyph_thieu(duong_dan, CHU), ten)

    def test_unavoidable_missing_letters_never_raise(self):
        duong_dan, _ = dot_phu_de.font_path_cho_chu("Georgia", True, "Tiêu đề 漢字")
        self.assertTrue(Path(duong_dan).is_file())

    def test_blank_text_returns_the_chosen_font(self):
        self.assertEqual(dot_phu_de.font_path_cho_chu("Georgia", True, "   "), dot_phu_de.font_path("Georgia", True))

    def test_font_thieu_dau_lists_only_incomplete_fonts(self):
        thieu = set(dot_phu_de.font_thieu_dau())
        self.assertLessEqual(thieu, set(FONT_THIEU))
        for ten in FONT_DU:
            self.assertNotIn(ten, thieu)
        for ten in FONT_THIEU:
            if _co_font(ten):
                self.assertIn(ten, thieu)


@unittest.skipUnless(dot_phu_de.available(), "chưa có Pillow hoặc font")
class VeKhongOVuongTest(unittest.TestCase):
    """Vẽ thật rồi đo: ảnh vẽ bằng font đã chọn phải GIỐNG ảnh vẽ bằng font đủ chữ, không phải ô vuông."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_watermark_with_incomplete_font_draws_the_same_as_the_fallback(self):
        from PIL import Image, ImageChops
        for ten in FONT_THIEU:
            if not _co_font(ten):
                continue
            with self.subTest(font=ten):
                chon = dot_phu_de.render_text_image(CHU, ten, "#FFFFFF", "#000000", 1, True, self.dir / f"{ten}.png")
                duong_dan, _ = dot_phu_de.font_path_cho_chu(ten, True, CHU)
                ten_du = next(t for t in FONT_DU if dot_phu_de.font_path(t, True)[0] == duong_dan)
                mau = dot_phu_de.render_text_image(CHU, ten_du, "#FFFFFF", "#000000", 1, True, self.dir / "mau.png")
                a, b = Image.open(chon), Image.open(mau)
                self.assertEqual(a.size, b.size)
                self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_subtitle_overlay_uses_one_complete_font_for_every_line(self):
        for ten in FONT_THIEU:
            if not _co_font(ten):
                continue
            with self.subTest(font=ten):
                out = self.dir / ten.replace(" ", "_")
                cues = [[0.0, 2.0, "Hello"], [2.0, 2.0, "Xin chào các bạn, tôi là Ơ"]]
                lst, so = dot_phu_de.render_overlay(cues, SubStyle(font=ten), 1280, 720, out)
                self.assertEqual(so, 2)
                self.assertTrue(Path(lst).is_file())
                self.assertTrue((out / "c0000.png").is_file() and (out / "c0001.png").is_file())


class MoHinhFontTest(unittest.TestCase):
    def test_every_font_name_stays_valid_for_saved_settings(self):
        for ten in FONT_THIEU + FONT_DU:
            self.assertEqual(SubStyle(font=ten).font, ten)
            self.assertEqual(WatermarkText(text="x", font=ten).font, ten)


if __name__ == "__main__":
    unittest.main()
