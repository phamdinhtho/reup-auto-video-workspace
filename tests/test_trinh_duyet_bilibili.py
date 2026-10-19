"""Đường dự phòng Bilibili qua trình duyệt thật, kiểm tra không cần mở trình duyệt."""

import unittest
from unittest import mock

from backend.services.tai_ve import trinh_duyet_bilibili, kham_pha


class TienIchTrinhDuyetTest(unittest.TestCase):
    def test_trang_goc_la_tep_tinh_nhe(self):
        self.assertEqual(trinh_duyet_bilibili.trang_goc_bilibili("https://api.bilibili.com/x/series/recArchivesByKeywords?mid=1"),
                         "https://www.bilibili.com/robots.txt")

    def test_chi_nhan_host_api_bilibili(self):
        with mock.patch.object(trinh_duyet_bilibili.subprocess, "Popen") as popen:
            with self.assertRaises(RuntimeError):
                trinh_duyet_bilibili.goi_api_trong_trinh_duyet("https://evil.example/x")
            with self.assertRaises(RuntimeError):
                trinh_duyet_bilibili.goi_api_trong_trinh_duyet("https://api.bilibili.com.evil.example/x")
        popen.assert_not_called()

    def test_tat_bang_bien_moi_truong(self):
        with mock.patch.object(trinh_duyet_bilibili, "BAT_TRINH_DUYET_BILIBILI", False):
            self.assertFalse(trinh_duyet_bilibili.co_trinh_duyet())
            with self.assertRaises(RuntimeError):
                trinh_duyet_bilibili.goi_api_trong_trinh_duyet("https://api.bilibili.com/x")


class DuPhongQuaTrinhDuyetTest(unittest.TestCase):
    def setUp(self):
        kham_pha._bili_state.update({"browser_at": 0.0})

    def tearDown(self):
        kham_pha._bili_state.update({"browser_at": 0.0})

    def test_thanh_cong_tra_du_lieu_va_ton_trong_thoi_gian_cho(self):
        ok = {"code": 0, "data": {"archives": [1, 2]}}
        with mock.patch.object(trinh_duyet_bilibili, "co_trinh_duyet", return_value=True), \
                mock.patch.object(trinh_duyet_bilibili, "goi_api_trong_trinh_duyet", return_value=ok) as fetch:
            self.assertEqual(kham_pha._bilibili_via_browser("https://api.bilibili.com/a"), {"archives": [1, 2]})
            self.assertIsNone(kham_pha._bilibili_via_browser("https://api.bilibili.com/a"))   # đang nghỉ giữa hai lần thử
            self.assertEqual(fetch.call_count, 1)

    def test_that_bai_hoac_ma_loi_thi_khong_co_du_lieu(self):
        with mock.patch.object(trinh_duyet_bilibili, "co_trinh_duyet", return_value=True), \
                mock.patch.object(trinh_duyet_bilibili, "goi_api_trong_trinh_duyet", side_effect=RuntimeError("hỏng")):
            self.assertIsNone(kham_pha._bilibili_via_browser("https://api.bilibili.com/a"))
        kham_pha._bili_state["browser_at"] = 0.0
        with mock.patch.object(trinh_duyet_bilibili, "co_trinh_duyet", return_value=True), \
            mock.patch.object(trinh_duyet_bilibili, "goi_api_trong_trinh_duyet", return_value={"code": -412}):
            self.assertIsNone(kham_pha._bilibili_via_browser("https://api.bilibili.com/a"))

    def test_khong_co_trinh_duyet_thi_bo_qua(self):
        with mock.patch.object(trinh_duyet_bilibili, "co_trinh_duyet", return_value=False), \
                mock.patch.object(trinh_duyet_bilibili, "goi_api_trong_trinh_duyet") as fetch:
            self.assertIsNone(kham_pha._bilibili_via_browser("https://api.bilibili.com/a"))
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
