"""Hạ tầng tác vụ nền (`shared/tac_vu/co_so_tac_vu.py`) không import domain: thứ chỉ domain biết được domain ĐĂNG KÝ vào đó khi module của
nó được nạp. Kiểm tra cả hai chiều: domain đã đăng ký, và hạ tầng gọi đúng hàm đã đăng ký."""

import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.models.chinh_sua import EditSource
from backend.kho_video.services import kho
from backend.shared.tac_vu import co_so_tac_vu
from backend.tai_ve.services import ma_tai


class DaDangKyTest(unittest.TestCase):
    def test_nap_domain_la_da_dang_ky(self):
        self.assertIs(co_so_tac_vu._cac_bo_giai_nguon["library"], kho.giai_nguon_kho)
        self.assertIs(co_so_tac_vu._cac_bo_giai_nguon["token"], ma_tai.giai_nguon_ma_tai)
        self.assertIn(kho.ma_tac_vu_dang_giu, co_so_tac_vu._cac_ham_giu_tac_vu)


class GiaiNguonTest(unittest.TestCase):
    def test_muc_kho_goi_source_path_voi_ma_va_track(self):
        with mock.patch.object(kho, "source_path", return_value=("D:/kho/a.m4a", "m4a")) as sp:
            ket_qua = co_so_tac_vu._giai_nguon(EditSource(kind="library", ref="abc123", track="audio"))
        self.assertEqual(ket_qua, ("D:/kho/a.m4a", "m4a", None))
        sp.assert_called_once_with("abc123", "audio")

    def test_ma_tai_chap_nhan_ca_duong_dan_download(self):
        with mock.patch.dict(ma_tai._cac_ma_tai, {"ma1": ("https://cdn.example/x.mp4", "mp4", time.time(), {})}), \
                mock.patch.object(ma_tai, "url_dang_hoat_dong", return_value="https://cdn.example/dang-chay.mp4") as dang:
            ket_qua = co_so_tac_vu._giai_nguon(EditSource(kind="token", ref="/api/download?t=ma1&name=x"))
        self.assertEqual(ket_qua, ("https://cdn.example/dang-chay.mp4", "mp4", None))
        dang.assert_called_once_with("ma1", "https://cdn.example/x.mp4", {})

    def test_ma_tai_het_han_bao_404(self):
        cu = time.time() - ma_tai.THOI_HAN_MA_TAI - 5
        with mock.patch.dict(ma_tai._cac_ma_tai, {"ma2": ("https://cdn.example/x.mp4", "mp4", cu, {})}):
            with self.assertRaises(HTTPException) as ctx:
                co_so_tac_vu._giai_nguon(EditSource(kind="token", ref="ma2"))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_loai_chua_dang_ky_bao_loi_ro_rang(self):
        with mock.patch.dict(co_so_tac_vu._cac_bo_giai_nguon, {}, clear=True):
            with self.assertRaises(HTTPException) as ctx:
                co_so_tac_vu._giai_nguon(EditSource(kind="library", ref="abc"))
        self.assertEqual(ctx.exception.status_code, 500)
        self.assertIn("library", ctx.exception.detail)

    def test_khong_co_nguon_tra_none(self):
        self.assertIsNone(co_so_tac_vu._giai_nguon(None))


class GiuTacVuTest(unittest.TestCase):
    def test_gop_cac_noi_dang_ky(self):
        with mock.patch.object(co_so_tac_vu, "_cac_ham_giu_tac_vu", [lambda: {"a"}, lambda: ["b", "c"]]):
            self.assertEqual(co_so_tac_vu._tac_vu_dang_la_thanh_pham(), {"a", "b", "c"})

    def test_mot_noi_loi_thi_bo_qua_noi_do(self):
        def hong():
            raise RuntimeError("Kho chưa sẵn sàng")
        with mock.patch.object(co_so_tac_vu, "_cac_ham_giu_tac_vu", [lambda: {"a"}, hong, lambda: {"b"}]):
            self.assertEqual(co_so_tac_vu._tac_vu_dang_la_thanh_pham(), {"a", "b"})

    def test_chua_ai_dang_ky_thi_khong_giu_gi(self):
        with mock.patch.object(co_so_tac_vu, "_cac_ham_giu_tac_vu", []):
            self.assertEqual(co_so_tac_vu._tac_vu_dang_la_thanh_pham(), set())

    def test_kho_giu_tac_vu_cua_muc_da_xong(self):
        muc = [{"flow": {"status": "done", "job_id": "j1"}}, {"flow": {"status": "running", "job_id": "j2"}},
               {"flow": {"status": "done"}}, {}]
        with mock.patch.object(kho, "list_items", return_value=muc):
            self.assertEqual(kho.ma_tac_vu_dang_giu(), {"j1"})


class HeaderChoUrlTest(unittest.TestCase):
    def test_goi_ham_da_dang_ky(self):
        with mock.patch.object(co_so_tac_vu, "_ham_header_cho_url", lambda url: {"Referer": url}):
            self.assertEqual(co_so_tac_vu.header_cho_url("https://cdn.example/x"), {"Referer": "https://cdn.example/x"})

    def test_chua_dang_ky_thi_khong_co_header(self):
        with mock.patch.object(co_so_tac_vu, "_ham_header_cho_url", None):
            self.assertEqual(co_so_tac_vu.header_cho_url("https://cdn.example/x"), {})

    def test_ma_tai_tra_header_tai_thoi_diem_goi(self):
        # hàm đăng ký là lớp bọc tra tên lúc gọi: thay `ma_tai.header_cho_url` (như các test khác vẫn làm) thì hạ tầng thấy ngay
        with mock.patch.object(ma_tai, "header_cho_url", return_value={"Cookie": "x=1"}):
            self.assertEqual(co_so_tac_vu.header_cho_url("https://cdn.example/x"), {"Cookie": "x=1"})


if __name__ == "__main__":
    unittest.main()
