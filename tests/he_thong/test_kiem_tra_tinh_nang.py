"""Trang Kiểm tra tính năng: danh sách kiểm tra hợp lệ, lỗi của một kiểm tra không làm sập cả lần chạy, chọn video mẫu đúng thứ tự.
Không dùng mạng: phân tích video và Kho được thay giả."""

import unittest
from unittest import mock

from fastapi import HTTPException

from backend.he_thong.services import kiem_tra_tinh_nang as kt


class DanhSachTest(unittest.TestCase):
    def test_ma_khong_trung_va_nhom_hop_le(self):
        ma = [m["id"] for m in kt._cac_kiem_tra]
        self.assertEqual(len(ma), len(set(ma)))
        nhom = {n for n, _ in kt.NHOM}
        self.assertTrue(all(m["group"] in nhom for m in kt._cac_kiem_tra))

    def test_danh_sach_khong_lo_ham(self):
        for muc in kt.danh_sach()["checks"]:
            self.assertEqual(set(muc), {"id", "group", "name", "deep", "platform"})


class ChayTest(unittest.TestCase):
    def test_ngoai_le_thanh_trang_thai_loi(self):
        with mock.patch.dict(kt._theo_ma, {"hong": {"ham": mock.Mock(side_effect=RuntimeError("boom"))}}):
            kq = kt.chay("hong")
        self.assertEqual((kq["id"], kq["status"], kq["detail"]), ("hong", "fail", "boom"))

    def test_http_exception_lay_detail_tieng_viet(self):
        with mock.patch.dict(kt._theo_ma, {"hong": {"ham": mock.Mock(side_effect=HTTPException(422, "Không lấy được"))}}):
            self.assertEqual(kt.chay("hong")["detail"], "Không lấy được")

    def test_goi_y_va_do_dai_chi_tiet(self):
        ham = mock.Mock(return_value=(kt.CANH_BAO, "x" * 5000, "sửa đi"))
        with mock.patch.dict(kt._theo_ma, {"a": {"ham": ham}}):
            kq = kt.chay("a", {"sau": True})
        ham.assert_called_once_with({"sau": True})
        self.assertEqual((kq["status"], kq["hint"], len(kq["detail"])), ("warn", "sửa đi", kt.CHI_TIET_TOI_DA))


class PhanTichTest(unittest.TestCase):
    def _kho(self, muc):
        return mock.patch.object(kt.kho, "list_items", return_value=muc)

    def test_link_sai_nen_tang_bi_tu_choi_truoc_khi_goi_mang(self):
        with mock.patch.object(kt, "phan_tich_hoac_bao_loi") as pt:
            kq = kt.chay("phan_tich_tiktok", {"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"})
        self.assertEqual(kq["status"], "fail")
        pt.assert_not_called()

    def test_khong_co_video_mau_thi_bo_qua(self):
        with self._kho([]), mock.patch.object(kt, "phan_tich_hoac_bao_loi") as pt:
            kq = kt.chay("phan_tich_douyin")
        self.assertEqual(kq["status"], "skip")
        pt.assert_not_called()

    def test_thu_video_ke_tiep_khi_video_dau_loi(self):
        kho = [{"platform": "TikTok", "url": f"https://www.tiktok.com/@a/video/{i}"} for i in (1, 2, 3)]
        du_lieu = {"title": "Tên", "max_height": 1080, "direct_url": "https://cdn/x.mp4"}
        goi = mock.Mock(side_effect=[HTTPException(422, "hỏng"), ("TikTok", du_lieu)])
        with self._kho(kho), mock.patch.object(kt, "phan_tich_hoac_bao_loi", goi):
            kq = kt.chay("phan_tich_tiktok")
        self.assertEqual(kq["status"], "ok")
        self.assertEqual(goi.call_count, 2)
        self.assertIn("đã bỏ qua 1 video mẫu lỗi", kq["detail"])

    def test_het_ung_vien_van_loi_thi_bao_loi(self):
        kho = [{"platform": "TikTok", "url": f"https://www.tiktok.com/@a/video/{i}"} for i in (1, 2, 3)]
        goi = mock.Mock(side_effect=HTTPException(422, "hỏng"))
        with self._kho(kho), mock.patch.object(kt, "phan_tich_hoac_bao_loi", goi):
            kq = kt.chay("phan_tich_tiktok")
        self.assertEqual(kq["status"], "fail")
        self.assertEqual(goi.call_count, kt.SO_MAU_TRONG_KHO)   # chỉ thử đến giới hạn, không quét cả Kho

    def test_bilibili_dang_bi_chan_thi_khong_goi_them(self):
        with mock.patch.object(kt.kham_pha, "bilibili_trang_thai_chan", return_value=(300.0, 2)), \
                mock.patch.object(kt, "phan_tich_hoac_bao_loi") as pt:
            kq = kt.chay("phan_tich_bilibili")
        self.assertEqual(kq["status"], "warn")
        pt.assert_not_called()


if __name__ == "__main__":
    unittest.main()
