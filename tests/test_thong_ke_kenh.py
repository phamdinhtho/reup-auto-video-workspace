"""Thống kê kênh đã lưu (services/kho_video/thong_ke_kenh.py): đếm video trong Kho, mốc quét và trạng thái Lịch."""

import unittest

from backend.services.kho_video import thong_ke_kenh

KENH_BILIBILI = {"id": "p1", "name": "东方", "platform": "Bilibili", "url": "https://space.bilibili.com/1", "crawled_to": 30, "crawl_complete": False,
                 "crawled_at": 1700000000.0}
KENH_DOUYIN = {"id": "p2", "name": "抖", "platform": "Douyin", "url": "https://www.douyin.com/user/x"}
KENH_TIKTOK = {"id": "p3", "name": "tt", "platform": "TikTok", "url": "https://www.tiktok.com/@tt"}


def _muc(ma, ma_kenh, quy_trinh=None, thanh_pham=None, luc_them="2026-10-10T10:00:00"):
    return {"id": ma, "profile_id": ma_kenh, "flow": quy_trinh, "product": thanh_pham, "added_at": luc_them}


class GomThongKeTest(unittest.TestCase):
    def gom(self, cac_muc, cac_kenh=(KENH_BILIBILI, KENH_DOUYIN, KENH_TIKTOK), trang_thai=None, dang_quet=()):
        return thong_ke_kenh.gom_thong_ke(list(cac_kenh), cac_muc, trang_thai or {"channels": {}, "auto": {}}, set(dang_quet))

    def test_dem_video_theo_kenh_va_trang_thai_quy_trinh(self):
        ket_qua = self.gom([
            _muc("a", "p1"), _muc("b", "p1", {"status": "done"}), _muc("c", "p1", {"status": "error"}),
            _muc("d", "p1", {"status": "running"}, luc_them="2026-10-12T08:00:00"), _muc("e", "p3"),
        ])
        thong_ke = ket_qua["p1"]
        self.assertEqual((thong_ke["in_library"], thong_ke["unprocessed"], thong_ke["errors"]), (4, 1, 1))
        self.assertEqual(thong_ke["last_added_at"], "2026-10-12T08:00:00")
        self.assertEqual(ket_qua["p3"]["in_library"], 1)
        self.assertEqual(ket_qua["p2"]["in_library"], 0)
        self.assertIsNone(ket_qua["p2"]["last_added_at"])

    def test_bo_qua_thanh_pham_va_muc_chua_gan_kenh(self):
        ket_qua = self.gom([_muc("a", "p1", thanh_pham="Quy trình A"), _muc("b", None), {"id": "c"}])
        self.assertEqual(ket_qua["p1"]["in_library"], 0)

    def test_moc_quet_lay_tu_ho_so_kenh(self):
        thong_ke = self.gom([])["p1"]
        self.assertEqual((thong_ke["crawled_to"], thong_ke["crawl_complete"], thong_ke["crawled_at"]), (30, False, 1700000000.0))
        self.assertEqual(self.gom([])["p3"]["crawled_to"], 0)

    def test_kha_nang_lay_danh_sach_theo_nen_tang(self):
        ket_qua = self.gom([])
        self.assertTrue(ket_qua["p1"]["listable"])
        self.assertFalse(ket_qua["p2"]["listable"])            # Douyin chưa lấy được danh sách kênh
        self.assertFalse(ket_qua["p2"]["scheduled"])

    def test_lich_theo_cau_hinh_kenh_hoac_mac_dinh_nen_tang(self):
        mac_dinh = self.gom([])
        self.assertFalse(mac_dinh["p1"]["scheduled"])        # Bilibili mặc định tắt trong Lịch
        self.assertTrue(mac_dinh["p3"]["scheduled"])         # TikTok mặc định bật
        bat_lich = self.gom([], trang_thai={"channels": {"p1": {"enabled": True, "limit": 5}, "p3": {"enabled": False}}, "auto": {}})
        self.assertTrue(bat_lich["p1"]["scheduled"])
        self.assertFalse(bat_lich["p3"]["scheduled"])

    def test_danh_dau_kenh_dang_quet(self):
        ket_qua = self.gom([], dang_quet={"p3"})
        self.assertEqual((ket_qua["p1"]["crawling"], ket_qua["p3"]["crawling"]), (False, True))


if __name__ == "__main__":
    unittest.main()
