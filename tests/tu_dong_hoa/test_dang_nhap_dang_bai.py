"""Câu báo lỗi bất ngờ khi đăng nhập để đăng bài (dang_trinh_duyet._chay_dang_nhap, 25/11/2026): nói đúng bước hỏng và kèm nội dung lỗi.

Dùng chung chat_web.loi_dang_nhap với các AI web chat. Bước kiểm tra phiên chạy trong cửa sổ của trình duyệt chung, nơi lệnh DevTools
ném RuntimeError trần; trước đây mọi lỗi bất ngờ đều thành "Không mở được cửa sổ đăng nhập (<loại lỗi>)". Không mở trình duyệt thật."""

import unittest
from unittest import mock

from backend.tu_dong_hoa.services import dang_trinh_duyet as dang


class DangNhapDangBaiLoiTest(unittest.TestCase):
    def _chay(self, nen_tang: str, launch=None, kiem_tra=None) -> dict:
        proc = mock.Mock()
        proc.poll.return_value = 0                        # người dùng đã đóng cửa sổ đăng nhập
        cu = dict(dang._dang_nhap[nen_tang])
        self.addCleanup(lambda: (dang._dang_nhap[nen_tang].clear(), dang._dang_nhap[nen_tang].update(cu)))
        dang._khoa_trinh_duyet[nen_tang].acquire()        # dang_nhap_bat_dau giữ khoá, _chay_dang_nhap nhả
        with mock.patch.object(dang.chat_web, "_launch_plain", side_effect=launch, return_value=proc), \
                mock.patch.object(dang, "_CuaSoGiu", side_effect=kiem_tra), \
                mock.patch.object(dang, "lay_thong_tin_nen") as lay, mock.patch.object(dang, "_ghi") as ghi:
            dang._chay_dang_nhap(nen_tang)
        self.assertFalse(dang._khoa_trinh_duyet[nen_tang].locked())
        lay.assert_not_called()                           # lỗi thì không ghi là đã đăng nhập, không đi lấy tên và logo
        ghi.assert_not_called()
        return dict(dang._dang_nhap[nen_tang])

    def test_loi_khi_kiem_tra_phien_sau_khi_dong_cua_so(self):
        for nt in dang.NEN_TANG:
            with self.subTest(nt):
                dn = self._chay(nt, kiem_tra=RuntimeError("Cửa sổ trình duyệt đã đóng"))
                self.assertEqual(dn["state"], "failed")
                self.assertEqual(dn["message"], "Không kiểm tra được phiên đăng nhập sau khi đóng cửa sổ "
                                                "(RuntimeError: Cửa sổ trình duyệt đã đóng). Bấm nút để thử lại.")

    def test_loi_khi_mo_cua_so(self):
        for nt in dang.NEN_TANG:
            with self.subTest(nt):
                dn = self._chay(nt, launch=OSError("Access is denied"))
                self.assertEqual((dn["state"], dn["message"]),
                                 ("failed", "Không mở được cửa sổ đăng nhập (OSError: Access is denied). Bấm nút để thử lại."))

    def test_loi_co_chu_dich_van_giu_nguyen_cau(self):
        for nt in dang.NEN_TANG:
            with self.subTest(nt):
                dn = self._chay(nt, kiem_tra=dang.DangLoi("Trình duyệt chung đang đăng nhập ở cửa sổ khác."))
                self.assertEqual((dn["state"], dn["message"]), ("failed", "Trình duyệt chung đang đăng nhập ở cửa sổ khác."))


if __name__ == "__main__":
    unittest.main()
