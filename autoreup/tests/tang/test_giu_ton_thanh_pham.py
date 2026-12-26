"""Tầng Xử lý giữ tồn thành phẩm (21/11/2026, người dùng: "Xử lý video ban đêm hoặc luôn đảm bảo trong kho có video thành phẩm"):
`tang_xu_ly._kiem_tra` nhận `giu_thanh_pham`, `_ngoai_khung` cho chạy ngoài khung giờ khi thành phẩm chờ đăng ít hơn số đó."""
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tang.services import tang_xu_ly


class GiuTonThanhPhamTest(unittest.TestCase):
    def kiem(self, **ts):
        with mock.patch("backend.tu_dong_hoa.services.quy_trinh.lookup", return_value={"id": "wf", "name": "Quy trình A"}):
            return tang_xu_ly._kiem_tra({"workflow_id": "wf", **ts})

    def test_mac_dinh_0_la_chi_theo_khung_gio(self):
        self.assertEqual(self.kiem(), {"workflow_id": "wf", "giu_thanh_pham": 0})
        self.assertIsNone(tang_xu_ly._ngoai_khung({"workflow_id": "wf", "giu_thanh_pham": 0}))

    def test_so_sai_thi_bao_loi(self):
        for sai in (-1, 21, "abc"):
            with self.assertRaises(HTTPException) as c:
                self.kiem(giu_thanh_pham=sai)
            self.assertEqual(c.exception.status_code, 422, sai)

    def test_chay_khi_thanh_pham_cho_dang_it_hon_so_can_giu(self):
        with mock.patch.object(tang_xu_ly, "dem_thanh_pham_cho_dang", return_value=1):
            ly_do = tang_xu_ly._ngoai_khung({"workflow_id": "wf", "giu_thanh_pham": 2})
        self.assertIn("chỉ còn 1 thành phẩm chờ đăng", ly_do)
        with mock.patch.object(tang_xu_ly, "dem_thanh_pham_cho_dang", return_value=2):
            self.assertIsNone(tang_xu_ly._ngoai_khung({"workflow_id": "wf", "giu_thanh_pham": 2}))

    def test_dem_dung_thanh_pham_cua_quy_trinh_va_chi_loai_cho_dang(self):
        muc = [{"id": "p1", "product": {"workflow": "Quy trình A"}}, {"id": "p2", "product": {"workflow": "Quy trình A"}, "completed": True},
               {"id": "p3", "product": {"workflow": "Quy trình B"}}, {"id": "p4", "product": {"workflow": "Quy trình A"}}]
        thay = {}

        def phan_loai(tp):
            thay["tp"] = [m["id"] for m in tp]
            return {"cho_dang": tp[:1], "dang_dang": [], "loi_dang": [], "chua_du": []}
        with mock.patch("backend.tu_dong_hoa.services.quy_trinh.lookup", return_value={"name": "Quy trình A"}), \
                mock.patch("backend.kho_video.services.kho.list_items", return_value=muc), \
                mock.patch("backend.tang.services.dieu_phoi._phan_loai_thanh_pham", phan_loai):
            self.assertEqual(tang_xu_ly.dem_thanh_pham_cho_dang("wf"), 1)
        self.assertEqual(thay["tp"], ["p1", "p4"], "chỉ thành phẩm chưa Hoàn thành của đúng quy trình")


if __name__ == "__main__":
    unittest.main()
