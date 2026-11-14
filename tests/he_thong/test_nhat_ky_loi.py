"""Nhật ký lỗi tập trung (he_thong/services/nhat_ky_loi.py): gom, sắp xếp, bỏ trùng và khối chẩn đoán."""

import asyncio
from datetime import datetime
import unittest
from unittest import mock

from backend.he_thong.routes import nhat_ky_loi as cac_tuyen
from backend.he_thong.services import nhat_ky_loi as nhat_ky
from backend.kho_video.services import kho as lib


def moc_gio(gio, phut=0, ngay=15):
    return datetime(2026, 10, ngay, gio, phut).timestamp()


def gio_iso(gio, phut=0, ngay=15):
    return datetime(2026, 10, ngay, gio, phut).strftime("%Y-%m-%dT%H:%M:%S")


def muc(ma, tieu_de="V", quy_trinh=None, gui_studio=None, thanh_pham=None, **tuy_chon):
    return {"id": ma, "title": tieu_de, "missing": False, "product": thanh_pham, "flow": quy_trinh, "publish": gui_studio, **tuy_chon}


class GomSuKienTest(unittest.TestCase):
    def gom(self, cac_muc=(), cac_quy_trinh=(), cac_lich=(), cac_luot_luu_kenh=()):
        return nhat_ky.gom_su_kien(list(cac_muc), list(cac_quy_trinh), list(cac_lich), list(cac_luot_luu_kenh))

    def test_loi_video_va_studio_co_thoi_gian_ly_do_va_lien_ket(self):
        ket_qua = self.gom([muc("a", "Phim A", quy_trinh={"status": "error", "error": "hết hạn mức", "at": gio_iso(10), "by": "Quy trình A"}),
                            muc("b", "Phim B", gui_studio={"status": "error", "error": "Studio tắt", "sent_at": gio_iso(11), "page": "reup"})])
        self.assertEqual([su_kien["kind"] for su_kien in ket_qua], ["studio", "video"])
        su_kien = ket_qua[1]
        self.assertEqual((su_kien["title"], su_kien["detail"], su_kien["by"], su_kien["href"], su_kien["at"]), ("Phim A", "hết hạn mức", "Quy trình A", "library.html?open=a", moc_gio(10)))
        self.assertEqual(ket_qua[0]["by"], "reup")

    def test_bo_qua_muc_thieu_thanh_pham_va_khong_co_loi(self):
        trang_thai_loi = {"status": "error", "error": "x", "at": gio_iso(9)}
        ket_qua = self.gom([muc("a", quy_trinh=trang_thai_loi, missing=True), muc("b", quy_trinh=trang_thai_loi, thanh_pham="Quy trình A"),
                            muc("c", quy_trinh={"status": "done"}), muc("d", gui_studio={"status": "published"})])
        self.assertEqual(ket_qua, [])

    def test_loi_luot_chay_va_muc_trong_quy_trinh(self):
        cac_luot = [{"finished_at": moc_gio(8), "error": "ffmpeg thiếu", "items": []},
                    {"finished_at": moc_gio(9), "error": None, "items": [{"title": "Clip 1", "status": "error", "error": "TTS lỗi"}, {"title": "Clip 2", "status": "done"}]}]
        ket_qua = self.gom(cac_quy_trinh=[("Quy trình A", cac_luot)])
        self.assertEqual([(su_kien["title"], su_kien["detail"], su_kien["by"]) for su_kien in ket_qua], [("Clip 1", "TTS lỗi", "Quy trình A"), ("Quy trình Quy trình A dừng vì lỗi", "ffmpeg thiếu", "Quy trình A")])

    def test_loi_lich_va_luu_kenh(self):
        cac_luot_lich = [{"finished_at": moc_gio(7), "error": None, "items": [{"name": "东方", "status": "error", "error": "Bilibili 412"}, {"name": "ok", "status": "done"}]}]
        cac_luot_luu_kenh = [{"id": "c", "name": "小贝", "finished_at": moc_gio(12), "errors": [{"title": "Video lỗi", "error": "link hết hạn"}]}]
        ket_qua = self.gom(cac_lich=cac_luot_lich, cac_luot_luu_kenh=cac_luot_luu_kenh)
        self.assertEqual([(su_kien["kind"], su_kien["title"], su_kien["detail"]) for su_kien in ket_qua], [("lưu kênh", "Video lỗi", "link hết hạn"), ("lịch", "Lấy video từ kênh 东方", "Bilibili 412")])

    def test_trung_loi_tu_nhieu_nguon_chi_hien_mot_lan(self):
        muc_loi = muc("a", "Phim A", quy_trinh={"status": "error", "error": "hết hạn mức", "at": gio_iso(10), "by": "Quy trình A"})
        cac_luot = [{"finished_at": moc_gio(10, 5), "items": [{"title": "Phim A", "status": "error", "error": "hết hạn mức"}]}]
        ket_qua = self.gom([muc_loi], cac_quy_trinh=[("Quy trình A", cac_luot)])
        self.assertEqual(len(ket_qua), 1)
        self.assertEqual(ket_qua[0]["at"], moc_gio(10, 5))

    def test_thoi_gian_khong_doc_duoc_xuong_cuoi_va_gioi_han_so_su_kien(self):
        ket_qua = self.gom([muc("a", "Không giờ", quy_trinh={"status": "error", "error": "x", "at": "không phải giờ"}),
                            muc("b", "Có giờ", quy_trinh={"status": "error", "error": "y", "at": gio_iso(9)})])
        self.assertEqual([su_kien["title"] for su_kien in ket_qua], ["Có giờ", "Không giờ"])
        nhieu_muc = [muc(f"i{so}", f"V{so}", quy_trinh={"status": "error", "error": "z", "at": gio_iso(9)}) for so in range(nhat_ky.SO_SU_KIEN_TOI_DA + 20)]
        self.assertEqual(len(self.gom(nhieu_muc)), nhat_ky.SO_SU_KIEN_TOI_DA)


class ChanDoanTest(unittest.TestCase):
    def cac_su_kien(self):
        return [{"kind": "video", "at": moc_gio(10), "title": "Phim A", "detail": "hết hạn mức", "by": "Quy trình A", "href": None}]

    def test_chan_doan_co_thong_tin_may_va_loi_gan_day_nhung_khong_co_duong_dan(self):
        van_ban = nhat_ky.tao_chan_doan(self.cac_su_kien(), hien_tai=moc_gio(12))
        self.assertIn("AutoReup · chẩn đoán", van_ban)
        self.assertIn("Python ", van_ban)
        self.assertIn("Video [Quy trình A]: Phim A -> hết hạn mức", van_ban)
        self.assertIn("1 lỗi gần nhất (trên tổng 1)", van_ban)
        for chuoi_cam in ("D:\\", "C:\\", "Users", "cookie", "token"):
            self.assertNotIn(chuoi_cam, van_ban)

    def test_thong_bao_khi_khong_co_loi(self):
        self.assertIn("Không có lỗi nào", nhat_ky.tao_chan_doan([], hien_tai=moc_gio(12)))


class RouteTest(unittest.TestCase):
    def test_route_tra_nhat_ky_va_chan_doan(self):
        with mock.patch.object(nhat_ky, "chup_nhat_ky_loi", return_value={"events": [], "diagnostics": "x", "kinds": nhat_ky.LOAI_SU_KIEN}):
            ket_qua = asyncio.run(cac_tuyen.lay_nhat_ky_loi())
        self.assertEqual(ket_qua["diagnostics"], "x")

    def test_tat_kho_thi_tra_danh_sach_rong(self):
        with mock.patch.object(lib, "LIBRARY_ENABLED", False):
            self.assertEqual(asyncio.run(cac_tuyen.lay_nhat_ky_loi())["events"], [])


if __name__ == "__main__":
    unittest.main()
