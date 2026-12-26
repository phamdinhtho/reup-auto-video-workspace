"""Quy ước tên việc lịch "<quy trình> · <chi tiết>" và việc lịch đổi theo khi quy trình đổi tên (tang/services/ten_viec.py)."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.database import csdl_lich_tang
from backend.he_thong.services import lich_tang
from backend.tang.services import ten_viec


class TenViecTest(unittest.TestCase):
    def test_ghep_va_cat(self):
        self.assertEqual(ten_viec.ten_viec("Trẻ em", "YouTube Sân Khấu Vui Nhộn"), "Trẻ em · YouTube Sân Khấu Vui Nhộn")
        self.assertEqual(ten_viec.ten_viec(" Trẻ em ", ""), "Trẻ em")
        self.assertEqual(ten_viec.ten_viec("", "Bilibili Kênh A"), "Bilibili Kênh A")
        self.assertEqual(ten_viec.ten_viec(ten_viec.HE_THONG, "Kiểm đăng nhập AI web"), "Hệ thống · Kiểm đăng nhập AI web")
        self.assertEqual(len(ten_viec.ten_viec("x" * 70, "y" * 30)), ten_viec.TEN_TOI_DA)


class DoiTenQuyTrinhTest(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.hong = set()                   # mã nơi đăng coi như đã xoá: kiểm tham số việc đăng báo 404
        def kiem_dang(ts):
            if set(ts.get("dich_ids") or []) & self.hong:
                raise HTTPException(404, "Không thấy nơi đăng")
            return dict(ts)
        for b in (mock.patch.object(csdl_lich_tang, "DB_FILE", Path(tam.name) / "lich_tang.db"),
                  mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                  mock.patch.dict(lich_tang._dang_ky, {}, clear=True)):
            b.start()
            self.addCleanup(b.stop)
        lich_tang.dang_ky("luu_tru", "crawl_mot_kenh", lambda ts: {}, "lấy video")
        lich_tang.dang_ky("xu_ly", "chay_quy_trinh", lambda ts: {}, "chạy quy trình")
        lich_tang.dang_ky("studio", "dang_thanh_pham", lambda ts: {}, "đăng", kiem_tra=kiem_dang)

    def tao(self, tang, loai, ten, **ts):
        return lich_tang.tao(tang, loai, ten, tham_so=ts)["id"]

    def ten(self, tang, ma):
        v = lich_tang.lay(tang, ma)
        return v["ten"], v["tham_so"].get("quy_trinh")

    def test_viec_dang_doi_tham_so_va_ten_theo_quy_uoc_doi_theo(self):
        lay = self.tao("luu_tru", "crawl_mot_kenh", "Trẻ em · Bilibili Rạp Vui Chơi", profile_id="p1")
        xl = self.tao("xu_ly", "chay_quy_trinh", "Trẻ em · Dịch & lồng tiếng", workflow_id="w1")
        dang = self.tao("studio", "dang_thanh_pham", "Trẻ em · YouTube Sân Khấu Vui Nhộn", quy_trinh="Trẻ em", dich_ids=["d1"])
        dang_trong = self.tao("studio", "dang_thanh_pham", "Trẻ em", quy_trinh="Trẻ em", dich_ids=[])      # tên đúng bằng tên quy trình
        tu_dat = self.tao("studio", "dang_thanh_pham", "Kênh chính", quy_trinh="Trẻ em", dich_ids=["d2"])   # người dùng tự đặt tên: chỉ đổi tham số
        khac = self.tao("studio", "dang_thanh_pham", "Trẻ em 2 · YouTube", quy_trinh="Trẻ em 2", dich_ids=["d3"])
        moi_qt = self.tao("studio", "dang_thanh_pham", "Mọi quy trình", dich_ids=["d4"])                    # không lọc quy trình

        self.assertEqual(ten_viec.doi_ten_quy_trinh("Trẻ em", "Thiếu nhi"), 5)

        self.assertEqual(self.ten("luu_tru", lay), ("Thiếu nhi · Bilibili Rạp Vui Chơi", None))
        self.assertEqual(self.ten("xu_ly", xl), ("Thiếu nhi · Dịch & lồng tiếng", None))
        self.assertEqual(self.ten("studio", dang), ("Thiếu nhi · YouTube Sân Khấu Vui Nhộn", "Thiếu nhi"))
        self.assertEqual(self.ten("studio", dang_trong), ("Thiếu nhi", "Thiếu nhi"))
        self.assertEqual(self.ten("studio", tu_dat), ("Kênh chính", "Thiếu nhi"))
        self.assertEqual(self.ten("studio", khac), ("Trẻ em 2 · YouTube", "Trẻ em 2"))           # "Trẻ em 2" không phải "Trẻ em"
        self.assertEqual(self.ten("studio", moi_qt), ("Mọi quy trình", None))
        self.assertEqual(lich_tang.lay("studio", dang)["tham_so"]["dich_ids"], ["d1"])           # phần còn lại của tham số giữ nguyên

    def test_khong_doi_gi_khi_ten_khong_doi_hoac_rong(self):
        ma = self.tao("studio", "dang_thanh_pham", "A · YouTube", quy_trinh="A", dich_ids=[])
        self.assertEqual(ten_viec.doi_ten_quy_trinh("A", "A"), 0)
        self.assertEqual(ten_viec.doi_ten_quy_trinh("", "B"), 0)
        self.assertEqual(ten_viec.doi_ten_quy_trinh("A", "  "), 0)
        self.assertEqual(self.ten("studio", ma), ("A · YouTube", "A"))

    def test_mot_viec_loi_thi_bo_qua_viec_do_khong_nem(self):
        hong = self.tao("studio", "dang_thanh_pham", "A · YouTube", quy_trinh="A", dich_ids=["xoa"])
        tot = self.tao("studio", "dang_thanh_pham", "A · TikTok", quy_trinh="A", dich_ids=["d1"])
        self.hong.add("xoa")
        self.assertEqual(ten_viec.doi_ten_quy_trinh("A", "B"), 1)
        self.assertEqual(self.ten("studio", hong), ("A · YouTube", "A"))
        self.assertEqual(self.ten("studio", tot), ("B · TikTok", "B"))

    def test_loi_bat_ngo_chi_ghi_log(self):
        with mock.patch.object(lich_tang, "danh_sach", side_effect=RuntimeError("hỏng DB")), self.assertLogs("autoreup.tang", "ERROR"):
            self.assertEqual(ten_viec.doi_ten_quy_trinh("A", "B"), 0)


if __name__ == "__main__":
    unittest.main()
