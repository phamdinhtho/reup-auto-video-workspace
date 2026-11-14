"""Thay chữ Trung trên ảnh bìa bằng tiếng Việt (ai/services/chu_anh_bia.py)."""

import tempfile
import unittest
from pathlib import Path

from backend.ai.services import chu_anh_bia


def line(text, x, y, w, h):
    return {"text": text, "x": x, "y": y, "w": w, "h": h}


class GroupLinesTest(unittest.TestCase):
    def test_same_line_pieces_become_one_phrase(self):
        # "老一" + "辈美食谣言": hai mảnh của cùng một tiêu đề, sát nhau trên một dòng
        out = chu_anh_bia.nhom_dong([line("辈美食谣言", 809, 0, 1450, 267), line("老一", 300, 0, 650, 259)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["text"], "老一辈美食谣言")   # đọc theo thứ tự trái sang phải
        self.assertEqual((out[0]["x"], out[0]["w"]), (300, 1959))

    def test_stacked_lines_become_one_paragraph(self):
        out = chu_anh_bia.nhom_dong([line("你得这么吃", 873, 430, 367, 88), line("你听我的，", 870, 348, 318, 93)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["text"], "你听我的，你得这么吃")
        self.assertEqual(out[0]["lines"], 2)

    def test_far_apart_or_different_size_stay_separate(self):
        out = chu_anh_bia.nhom_dong([
            line("标题", 100, 100, 400, 120),
            line("远处的字", 1800, 100, 300, 120),     # cùng hàng nhưng cách xa
            line("小字", 120, 700, 100, 40),           # cỡ chữ khác hẳn
        ])
        self.assertEqual(len(out), 3)

    def test_reading_order_top_to_bottom(self):
        out = chu_anh_bia.nhom_dong([line("下", 100, 800, 300, 100), line("上", 100, 100, 300, 100)])
        self.assertEqual([p["text"] for p in out], ["上", "下"])


def _cjk_font():
    for name in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf", "simsun.ttc", "NotoSansCJK-Bold.ttc", "NotoSansCJKsc-Bold.otf"):
        for d in (r"C:\Windows\Fonts", "/System/Library/Fonts", "/usr/share/fonts/opentype/noto", "/usr/share/fonts/truetype"):
            p = Path(d) / name
            if p.is_file():
                return str(p)
    return None


class LocalizeEndToEndTest(unittest.TestCase):
    @unittest.skipUnless(chu_anh_bia.san_sang()[0], "chưa cài thư viện đọc chữ")
    @unittest.skipUnless(_cjk_font(), "máy không có font chữ Hán để dựng ảnh thử")
    def test_white_outlined_title_is_replaced(self):
        from PIL import Image, ImageDraw, ImageFont

        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "bìa 标题.jpg", Path(tmp) / "bìa 标题.vi.jpg"   # đường dẫn có chữ Hán (Windows)
            img = Image.new("RGB", (1280, 720), (70, 130, 200))
            d = ImageDraw.Draw(img)
            d.text((140, 250), "食物实力排行", font=ImageFont.truetype(_cjk_font(), 140), fill="white", stroke_width=10, stroke_fill="black")
            img.save(src, quality=95)
            seen = []

            def fake_translate(texts):
                seen.extend(texts)
                return [{"text": "Xếp hạng đồ ăn", "src": "zh"} for _ in texts]

            out = chu_anh_bia.viet_hoa(src, dst, fake_translate)
            self.assertTrue(dst.is_file())
            self.assertEqual(len(out["phrases"]), 1)
            self.assertEqual(out["phrases"][0]["vi"], "Xếp hạng đồ ăn")
            self.assertIn("食物", seen[0])
            self.assertNotEqual(src.read_bytes(), dst.read_bytes())
            self.assertTrue(src.is_file())   # không ghi đè ảnh gốc

    @unittest.skipUnless(chu_anh_bia.san_sang()[0], "chưa cài thư viện đọc chữ")
    def test_image_without_chinese_text_is_refused(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "trơn.jpg"
            Image.new("RGB", (640, 360), (20, 80, 20)).save(src)
            with self.assertRaises(ValueError):
                chu_anh_bia.viet_hoa(src, Path(tmp) / "out.jpg", lambda t: [])
            self.assertFalse((Path(tmp) / "out.jpg").exists())


if __name__ == "__main__":
    unittest.main()
