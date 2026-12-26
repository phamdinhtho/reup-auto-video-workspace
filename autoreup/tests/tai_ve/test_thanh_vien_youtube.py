"""Video YouTube chỉ dành cho hội viên trả phí (members-only): thông báo tiếng Việt thay cho lỗi nguyên văn của yt-dlp
(tai_ve/services/phan_tich_video.py: `phan_tich_hoac_bao_loi`, `la_loi_thanh_vien`)."""

import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tai_ve.services import phan_tich_video as pt

LOI_YT_DLP = ("ERROR: [youtube] lKHgUx1l8pg: Join this channel to get access to members-only content like this video, "
              "and other exclusive perks.")


class NhanDienLoiTest(unittest.TestCase):
    def test_cac_cach_yt_dlp_bao_video_hoi_vien(self):
        for chu in (LOI_YT_DLP, "This video is available to this channel's members on level: Fan (or any higher level)",
                    "Members-only content", "JOIN THIS CHANNEL to get access"):
            self.assertTrue(pt.la_loi_thanh_vien(chu), chu)

    def test_loi_khac_khong_bi_nhan_nham(self):
        for chu in ("Sign in to confirm you're not a bot", "Private video", "Video unavailable", "HTTP Error 429: Too Many Requests", ""):
            self.assertFalse(pt.la_loi_thanh_vien(chu), chu)


class BaoLoiTest(unittest.TestCase):
    def _loi(self, url, thong_bao):
        with mock.patch.object(pt, "phan_tich_video", side_effect=Exception(thong_bao)):
            with self.assertRaises(HTTPException) as cm:
                pt.phan_tich_hoac_bao_loi(url)
        return cm.exception

    def test_youtube_hoi_vien_co_thong_bao_tieng_viet_va_huong_xu_ly(self):
        e = self._loi("https://www.youtube.com/watch?v=lKHgUx1l8pg", LOI_YT_DLP)
        self.assertEqual(e.status_code, 422)
        self.assertTrue(e.detail.startswith(pt.LOI_CHI_THANH_VIEN))
        self.assertNotIn("ERROR:", e.detail)                                     # không lộ lỗi tiếng Anh nguyên văn
        self.assertIn("cookie", e.detail.lower())                                # nói rõ cách xử lý hợp lệ: tài khoản thành viên thật hoặc bỏ qua

    def test_loi_youtube_khac_van_giu_thong_bao_cu(self):
        e = self._loi("https://www.youtube.com/watch?v=abc", "Video unavailable")
        self.assertTrue(e.detail.startswith("Không lấy được thông tin video:"))
        self.assertFalse(e.detail.startswith(pt.LOI_CHI_THANH_VIEN))

    def test_nen_tang_khac_khong_dung_thong_bao_hoi_vien(self):
        e = self._loi("https://www.tiktok.com/@a/video/1", "members-only")
        self.assertFalse(e.detail.startswith(pt.LOI_CHI_THANH_VIEN))


if __name__ == "__main__":
    unittest.main()
