"""Tổng quan "Cần chú ý" (he_thong/services/chu_y.py): gom việc cần người để mắt tới."""

import time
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
                mock.patch.object(chu_y.lich_tang, "viec_loi_gan_day", return_value=[]), mock.patch.object(chu_y, "_thu_thap_thanh_pham", return_value=[]), \
                mock.patch.object(chu_y, "_dung_luong_con_lai", return_value=100 * GIB):
            du_lieu = chu_y.chup_trang_thai()
        self.assertEqual((du_lieu["errors"], len(du_lieu["entries"])), (1, 1))

    def _chup(self, **patch):
        with mock.patch.object(kho, "list_items", return_value=[]), mock.patch.object(kho, "public_item", side_effect=lambda muc: muc), \
                mock.patch.object(chu_y.cookie, "trang_thai", return_value={"platforms": []}), mock.patch.object(chu_y.quy_trinh, "public_runs", return_value=[]), \
                mock.patch.object(chu_y, "_dung_luong_con_lai", return_value=100 * GIB), \
                mock.patch.object(chu_y.lich_tang, "viec_loi_gan_day", **patch.get("viec", {"return_value": []})), \
                mock.patch.object(chu_y, "_thu_thap_thanh_pham", **patch.get("tp", {"return_value": []})):
            return chu_y.chup_trang_thai()

    def test_viec_lich_loi_vao_muc_can_chu_y(self):
        du_lieu = self._chup(viec={"return_value": [{"tang": "xu_ly", "ten": "Xử lý A", "loi": "Meta AI chưa đăng nhập", "luc": 1.0, "bat": True}]})
        self.assertEqual((du_lieu["errors"], du_lieu["entries"][0]["href"]), (1, "tang.html"))

    def test_nguon_phu_loi_thi_bo_qua_phan_do_chu_khong_hong_ca_trang(self):
        du_lieu = self._chup(viec={"side_effect": RuntimeError("DB khoá")}, tp={"side_effect": RuntimeError("không kiểm được")})
        self.assertEqual(du_lieu["entries"], [])


def _tp(ma="p", san_sang=True, tuoi_gio=30, co_viec=False, ly_do=(), **them):
    return {"id": ma, "title": f"TP {ma}", "quy_trinh": "QT", "san_sang": san_sang, "ly_do": list(ly_do), "tuoi_gio": tuoi_gio, "co_viec_dang_bat": co_viec, **them}


class ThanhPhamCanChuYTest(unittest.TestCase):
    def gom(self, cac_tp=(), viec_loi=()):
        return chu_y.gom_chu_y([], {"platforms": []}, [], 50 * GIB, 1000.0, viec_loi=list(viec_loi), cac_tp=list(cac_tp))

    def test_thanh_pham_ket_o_cong_studio_nhac_kem_ly_do_va_lien_ket(self):
        muc = self.gom([_tp(san_sang=False, ly_do=["Bước «Ảnh bìa tiếng Việt»: chưa làm", "khác"])])[0]
        self.assertEqual((muc["level"], muc["href"], muc["key"]), ("warn", "ket-qua.html", "tp-ket:p"))
        self.assertIn("Ảnh bìa tiếng Việt", muc["detail"])
        self.assertIn("duyệt thủ công", muc["detail"])

    def test_cho_dang_qua_24_gio_ma_khong_co_viec_dang_bat_thi_nhac(self):
        muc = self.gom([_tp(tuoi_gio=30)])[0]
        self.assertEqual((muc["level"], muc["href"], muc["key"]), ("warn", "tang.html", "tp-cho:p"))
        self.assertIn("30 giờ", muc["detail"])

    def test_khong_nhac_khi_moi_lam_xong_hoac_da_co_viec_dang_bat(self):
        self.assertEqual(self.gom([_tp(tuoi_gio=3)]), [])
        self.assertEqual(self.gom([_tp(tuoi_gio=99, co_viec=True)]), [])

    def test_khong_nhac_hai_lan_cho_mot_thanh_pham_ket(self):
        self.assertEqual([m["key"] for m in self.gom([_tp(san_sang=False, tuoi_gio=99, ly_do=["x"])])], ["tp-ket:p"])

    def test_nhieu_thanh_pham_duoc_gom_thanh_mot_dong(self):
        cac_tp = [_tp(f"p{so}", san_sang=False, ly_do=["x"]) for so in range(8)]
        ket_qua = self.gom(cac_tp)
        self.assertEqual(len([m for m in ket_qua if m["key"].startswith("tp-ket:p")]), chu_y.MUC_HIEN_RIENG)
        self.assertIn("3 thành phẩm", next(m for m in ket_qua if m["key"] == "tp-ket:more")["title"])

    def test_viec_lich_loi_o_tren_va_gom_dong_thua(self):
        viec = [{"tang": "luu_tru", "ten": f"V{so}", "loi": "412", "luc": 1.0, "bat": True} for so in range(7)]
        ket_qua = self.gom([_tp(san_sang=False, ly_do=["x"])], viec)
        self.assertEqual(ket_qua[0]["level"], "error")
        self.assertIn("Lưu trữ", ket_qua[0]["title"])
        self.assertIn("2 việc lịch", next(m for m in ket_qua if m["key"] == "tang:more")["title"])
        self.assertEqual(ket_qua[-1]["level"], "warn")


class ThuThapThanhPhamTest(unittest.TestCase):
    def _chay(self, cac_muc, kiem_tra, viec_dang, hien_tai=None):
        with mock.patch.object(kho, "list_items", return_value=cac_muc), mock.patch.object(chu_y.lich_tang, "danh_sach", return_value=viec_dang), \
                mock.patch("backend.tang.services.san_sang.kiem_tra", side_effect=lambda ma: kiem_tra[ma]):
            return chu_y._thu_thap_thanh_pham(time.time() if hien_tai is None else hien_tai)

    def test_chi_xet_thanh_pham_chua_dang_va_tinh_tuoi_theo_gio(self):
        def tp(ma, **k):
            return {"id": ma, "title": ma, "product": {"workflow": "QT", "source_id": "g"}, "added_at": "2020-01-01T00:00:00", **k}
        cac_muc = [tp("a"), tp("b", completed=True), tp("c", publish={"status": "sent"}), tp("d", archived=True), {"id": "g", "title": "gốc"}]
        ket = self._chay(cac_muc, {"a": (False, ["thiếu bước"])}, [])
        self.assertEqual([k["id"] for k in ket], ["a"])
        self.assertFalse(ket[0]["san_sang"])
        self.assertEqual(ket[0]["ly_do"], ["thiếu bước"])
        self.assertGreater(ket[0]["tuoi_gio"], 1000)

    def test_co_viec_dang_bat_phu_quy_trinh_cua_thanh_pham(self):
        tp = {"id": "a", "title": "a", "product": {"workflow": "QT", "source_id": "g"}, "added_at": "2020-01-01T00:00:00"}

        def dang(qt, bat=True, loai="dang_thanh_pham"):
            return {"loai": loai, "bat": bat, "ten": "x", "tham_so": {"quy_trinh": qt}}
        self.assertTrue(self._chay([tp], {"a": (True, [])}, [dang("QT")])[0]["co_viec_dang_bat"])
        self.assertTrue(self._chay([tp], {"a": (True, [])}, [dang(None)])[0]["co_viec_dang_bat"])              # không lọc quy trình: đăng mọi quy trình
        self.assertFalse(self._chay([tp], {"a": (True, [])}, [dang("QT_KHAC")])[0]["co_viec_dang_bat"])
        self.assertFalse(self._chay([tp], {"a": (True, [])}, [dang("QT", bat=False)])[0]["co_viec_dang_bat"])   # việc đang tắt không tính
        self.assertFalse(self._chay([tp], {"a": (True, [])}, [dang("QT", loai="quet_noi_dung")])[0]["co_viec_dang_bat"])

    def test_added_at_hong_thi_tuoi_bang_0(self):
        tp = {"id": "a", "title": "a", "product": {"workflow": "QT", "source_id": "g"}, "added_at": "không phải ngày"}
        self.assertEqual(self._chay([tp], {"a": (True, [])}, [])[0]["tuoi_gio"], 0.0)


if __name__ == "__main__":
    unittest.main()
