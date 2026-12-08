"""Gom dòng chữ OCR thành cụm (`tim_chu_can_che.nhom_dong`, chuyển từ `ai/services/chu_anh_bia.py` khi gỡ đường thay chữ Trung trên ảnh bìa tại máy, 09/12/2026)."""

import unittest

from backend.dung_video.services.tim_chu_can_che import nhom_dong


def line(text, x, y, w, h):
    return {"text": text, "x": x, "y": y, "w": w, "h": h}


class GroupLinesTest(unittest.TestCase):
    def test_same_line_pieces_become_one_phrase(self):
        # "老一" + "辈美食谣言": hai mảnh của cùng một tiêu đề, sát nhau trên một dòng
        out = nhom_dong([line("辈美食谣言", 809, 0, 1450, 267), line("老一", 300, 0, 650, 259)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["text"], "老一辈美食谣言")   # đọc theo thứ tự trái sang phải
        self.assertEqual((out[0]["x"], out[0]["w"]), (300, 1959))

    def test_stacked_lines_become_one_paragraph(self):
        out = nhom_dong([line("你得这么吃", 873, 430, 367, 88), line("你听我的，", 870, 348, 318, 93)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["text"], "你听我的，你得这么吃")
        self.assertEqual(out[0]["lines"], 2)

    def test_far_apart_or_different_size_stay_separate(self):
        out = nhom_dong([
            line("标题", 100, 100, 400, 120),
            line("远处的字", 1800, 100, 300, 120),     # cùng hàng nhưng cách xa
            line("小字", 120, 700, 100, 40),           # cỡ chữ khác hẳn
        ])
        self.assertEqual(len(out), 3)

    def test_reading_order_top_to_bottom(self):
        out = nhom_dong([line("下", 100, 800, 300, 100), line("上", 100, 100, 300, 100)])
        self.assertEqual([p["text"] for p in out], ["上", "下"])


if __name__ == "__main__":
    unittest.main()
