"""Tổng quan "Cần chú ý" (he_thong/services/chu_y.py): gom việc cần người để mắt tới."""

import unittest
from unittest import mock

from backend.he_thong.services import chu_y
from backend.kho_video.services import kho

GIB = 1024 ** 3


def _muc(ma, tieu_de="V", quy_trinh=None, gui_studio=None, **tuy_chon):
    return {"id": ma, "title": tieu_de, "missing": False, "product": None, "flow": quy_trinh, "publish": gui_studio, **tuy_chon}


class GomChuYTest(unittest.TestCase):
    def gom(self, cac_muc=(), cookie=None, cac_luot=(), dung_luong_con=50 * GIB, hien_tai=1000.0):
        return chu_y.gom_chu_y(list(cac_muc), cookie or {"platforms": []}, list(cac_luot), dung_luong_con, hien_tai)

    def test_khong_co_muc_can_chu_y(self):
        self.assertEqual(self.gom([_muc("a", quy_trinh={"status": "done"})]), [])

    def test_video_loi_hien_tieu_de_va_nguyen_nhan(self):
        muc = self.gom([_muc("a", "Phim", quy_trinh={"status": "error", "error": "hết hạn mức", "attempts": 2})])[0]
        self.assertEqual((muc["level"], muc["href"]), ("error", "library.html?open=a"))
        self.assertIn("Phim", muc["title"])
        self.assertIn("hết hạn mức", muc["detail"])
        self.assertIn("2 lần", muc["detail"])

    def test_nhieu_loi_duoc_gom_thanh_mot_dong(self):
        cac_muc = [_muc(f"i{so}", quy_trinh={"status": "error", "error": "x"}) for so in range(8)]
        ket_qua = self.gom(cac_muc)
        self.assertEqual(len([muc for muc in ket_qua if muc["key"].startswith("flow:i")]), chu_y.MUC_HIEN_RIENG)
        self.assertIn("3 video", next(muc for muc in ket_qua if muc["key"] == "flow:more")["title"])

    def test_bo_qua_thanh_pham_va_file_thieu(self):
        trang_thai_loi = {"status": "error", "error": "x"}
        self.assertEqual(self.gom([_muc("p", quy_trinh=trang_thai_loi, product="Quy trình A"), _muc("m", quy_trinh=trang_thai_loi, missing=True)]), [])

    def test_tam_dung_la_canh_bao_va_loi_dung_truoc(self):
        ket_qua = self.gom([_muc("p", quy_trinh={"status": "paused"}), _muc("e", quy_trinh={"status": "error", "error": "x"})])
        self.assertEqual([muc["level"] for muc in ket_qua], ["error", "warn"])

    def test_loi_studio_la_canh_bao_den_khi_het_luot_tu_gui_lai(self):
        muc = self.gom([_muc("a", gui_studio={"status": "error", "error": "Studio tắt", "attempts": 1})])[0]
        self.assertEqual(muc["level"], "warn")
        self.assertIn("Còn 2 lần", muc["detail"])
        ket_qua = self.gom([_muc("a", gui_studio={"status": "error", "error": "Studio tắt", "attempts": 3})])[0]
        self.assertEqual(ket_qua["level"], "error")
        self.assertIn("gửi tay", ket_qua["detail"])
        self.assertEqual(self.gom([_muc("a", gui_studio={"status": "published"})]), [])

    def test_cookie_het_han_va_sap_het_han(self):
        trang_thai = {"platforms": [{"platform": "Bilibili", "expired": True}, {"platform": "Douyin", "expiring_soon": True, "expires_at": "2026-10-20T00:00:00+00:00"},
                                     {"platform": "TikTok"}]}
        ket_qua = self.gom(cookie=trang_thai)
        self.assertEqual([(muc["level"], muc["do"]) for muc in ket_qua], [("error", "settings"), ("warn", "settings")])
        self.assertIn("2026-10-20", ket_qua[1]["detail"])

    def test_nguong_dung_luong_o_dia(self):
        self.assertEqual(self.gom(dung_luong_con=20 * GIB), [])
        self.assertEqual(self.gom(dung_luong_con=None), [])
        self.assertEqual(self.gom(dung_luong_con=8 * GIB)[0]["level"], "warn")
        muc = self.gom(dung_luong_con=2 * GIB)[0]
        self.assertEqual(muc["level"], "error")
        self.assertIn("2.0 GB", muc["title"])

    def test_loi_quy_trinh_chi_hien_khi_vua_xong(self):
        luot = {"id": "r", "workflow_id": "w", "name": "A", "status": "error", "error": "ffmpeg thiếu", "finished_at": 900.0}
        self.assertEqual(self.gom(cac_luot=[luot])[0]["href"], "schedule.html")
        self.assertEqual(self.gom(cac_luot=[{**luot, "finished_at": 900.0}], hien_tai=900.0 + chu_y.LOI_GAN_DAY + 1), [])
        self.assertEqual(self.gom(cac_luot=[{**luot, "status": "running"}]), [])

    def test_tong_so_muc_co_gioi_han(self):
        cac_muc = [_muc(f"i{so}", quy_trinh={"status": "paused"}) for so in range(30)]
        trang_thai = {"platforms": [{"platform": nen_tang, "expired": True} for nen_tang in "ABCDEFGHIJKLMN"]}
        self.assertEqual(len(self.gom(cac_muc, trang_thai)), chu_y.MUC_TOI_DA)


class ChupTrangThaiTest(unittest.TestCase):
    def test_chup_trang_thai_dem_so_loi(self):
        with mock.patch.object(kho, "list_items", return_value=[]), \
                mock.patch.object(kho, "public_item", side_effect=lambda muc: muc), \
                mock.patch.object(chu_y.cookie, "trang_thai", return_value={"platforms": [{"platform": "Bilibili", "expired": True}]}), \
                mock.patch.object(chu_y.quy_trinh, "public_runs", return_value=[]), \
                mock.patch.object(chu_y, "_dung_luong_con_lai", return_value=100 * GIB):
            du_lieu = chu_y.chup_trang_thai()
        self.assertEqual((du_lieu["errors"], len(du_lieu["entries"])), (1, 1))


if __name__ == "__main__":
    unittest.main()
