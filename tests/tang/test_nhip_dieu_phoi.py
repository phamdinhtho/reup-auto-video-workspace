"""Nhịp xử lý / đăng tối đa theo lịch của từng quy trình (`dieu_phoi.nhip`, 27/11/2026), hiện ở trang Dây chuyền."""

import unittest

from backend.tang.services import dieu_phoi


def _dang(qt=None, moi=4.1, limit=1, bat=True, khung=True):
    return {"loai": "dang_thanh_pham", "bat": bat, "moi_gio": moi, "khung_bat": khung, "khung_tu": "06:00", "khung_den": "21:00",
            "tham_so": {"quy_trinh": qt, "limit": limit}}


class NhipTest(unittest.TestCase):
    def test_tho_pham_xu_ly_nhanh_hon_dang(self):
        w = {"id": "w1", "name": "Thơ Phạm", "limit": 1}
        xu_ly = [{"loai": "chay_quy_trinh", "bat": True, "che_do": "khoang", "moi_gio": 3, "tham_so": {"workflow_id": "w1"}}]
        n = dieu_phoi.nhip(w, xu_ly, [_dang("Thơ Phạm", moi=3.1), _dang("Quy trình khác")])
        self.assertEqual(n, {"xu_ly": 8.0, "dang": 4.8, "dang_chung": False})

    def test_lich_rieng_khong_tinh_viec_tang_xu_ly_va_viec_dang_chung(self):
        w = {"id": "w2", "name": "Ăn gì", "limit": 3, "schedule": {"enabled": True, "mode": "daily", "at": "22:00"}}
        xu_ly = [{"loai": "chay_quy_trinh", "bat": True, "che_do": "hang_ngay", "tham_so": {"workflow_id": "w2"}},
                 {"loai": "chay_quy_trinh", "bat": True, "che_do": "hang_ngay", "tham_so": {"workflow_id": "khac"}}]
        n = dieu_phoi.nhip(w, xu_ly, [_dang(None, moi=6, limit=2, khung=False), _dang("Ăn gì", bat=False)])
        self.assertEqual(n, {"xu_ly": 3.0, "dang": 8.0, "dang_chung": True})       # lịch riêng không còn chạy (29/11/2026): chỉ tính việc lịch

    def test_tam_dung_thi_khong_xu_ly_video_nao(self):
        # 09/12/2026: tạm dừng mà vẫn tính 10,7 video/ngày nên Dự trữ báo đỏ "0,8 ngày" dù không video nào bị dùng
        w = {"id": "w1", "name": "Thơ Phạm", "limit": 1, "tam_dung": {"luc": 1_900_000_000}}
        xu_ly = [{"loai": "chay_quy_trinh", "bat": True, "che_do": "khoang", "moi_gio": 3, "tham_so": {"workflow_id": "w1"}}]
        self.assertEqual(dieu_phoi.nhip(w, xu_ly, [_dang("Thơ Phạm", moi=3.1)]), {"xu_ly": 0, "dang": 4.8, "dang_chung": False})

    def test_lich_tat_va_khung_qua_nua_dem(self):
        w = {"id": "w3", "name": "X", "limit": 2, "schedule": {"enabled": False, "mode": "interval", "every_hours": 1}}
        self.assertEqual(dieu_phoi.nhip(w, [], [])["xu_ly"], 0)
        self.assertEqual(dieu_phoi._gio_khung(True, "22:00", "06:00"), 8.0)


if __name__ == "__main__":
    unittest.main()
