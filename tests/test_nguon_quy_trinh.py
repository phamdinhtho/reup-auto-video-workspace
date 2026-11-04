"""Nguồn "Nền tảng/Kênh" của quy trình theo lịch phải khớp cả khi tên kênh trong Kho có khoảng trắng thừa (services/tu_dong_hoa/quy_trinh.py: `_ten_kenh`, `_matches`)."""

import unittest

from backend.services.tu_dong_hoa import quy_trinh


def _muc(kenh, nen_tang="YouTube", **kw):
    return {"id": "m1", "platform": nen_tang, "channel": kenh, **kw}


class KhopNguonTest(unittest.TestCase):
    def test_kenh_co_dau_cach_thua_o_cuoi_van_khop_nguon_da_luu(self):
        """Lỗi thật 04/11/2026: kênh "Cà phê Thời sự " (dấu cách thừa) không bao giờ khớp nguồn "YouTube/Cà phê Thời sự" vì nguồn đã bị `_clean_sources` cắt dấu cách."""
        nguon = quy_trinh._clean_sources(["YouTube/Cà phê Thời sự "])
        self.assertEqual(nguon, ["YouTube/Cà phê Thời sự"])
        self.assertTrue(quy_trinh._matches(_muc("Cà phê Thời sự "), nguon))

    def test_khoang_trang_lien_tiep_va_dau_cuoi(self):
        nguon = quy_trinh._clean_sources(["YouTube/Cà  phê   Thời sự"])
        for ten in ("Cà phê Thời sự", " Cà  phê Thời sự ", "Cà\tphê Thời sự\n"):
            with self.subTest(ten=ten):
                self.assertTrue(quy_trinh._matches(_muc(ten), nguon))

    def test_kenh_khac_van_khong_khop(self):
        nguon = quy_trinh._clean_sources(["YouTube/Cà phê Thời sự"])
        self.assertFalse(quy_trinh._matches(_muc("Nâu Review Phim"), nguon))
        self.assertFalse(quy_trinh._matches(_muc("Cà phê Thời sự", nen_tang="Bilibili"), nguon))

    def test_ca_nen_tang_va_ca_kho_khong_doi(self):
        self.assertTrue(quy_trinh._matches(_muc("Bất kỳ "), ["YouTube"]))
        self.assertTrue(quy_trinh._matches(_muc("Bất kỳ "), []))
        self.assertFalse(quy_trinh._matches(_muc("Bất kỳ"), ["Bilibili"]))

    def test_kenh_rong_la_khong_ro_kenh(self):
        self.assertEqual(quy_trinh._ten_kenh({"channel": "  "}), "Không rõ kênh")
        self.assertEqual(quy_trinh._ten_kenh({}), "Không rõ kênh")
        self.assertTrue(quy_trinh._matches(_muc(None), ["YouTube/Không rõ kênh"]))

    def test_theo_kenh_da_luu_van_khop_bang_ma(self):
        self.assertTrue(quy_trinh._matches(_muc("Tên khác", profile_id="p1"), ["YouTube/Kênh không liên quan"], ["p1"]))


if __name__ == "__main__":
    unittest.main()
