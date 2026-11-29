"""Gộp lịch riêng của quy trình vào việc lịch «Chạy quy trình» của tầng Xử lý (tang/services/chuyen_lich_quy_trinh.py, 29/11/2026): lịch đang bật thành một
việc BẬT cùng giờ, giữ đúng lần chạy kế tiếp đã hẹn, rồi lịch riêng tắt; chỉ chạy một lần; lỗi thì giữ lịch riêng để chuyển lần sau."""

from datetime import datetime
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from backend.database import csdl_lich_tang
from backend.he_thong.services import lich_tang
from backend.tang.services import chuyen_lich_quy_trinh

SAU = time.time() + 5 * 3600                                     # mốc lịch riêng đã hẹn, còn ở tương lai


class ChuyenLichTest(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self._ban_va = [mock.patch.object(csdl_lich_tang, "DB_FILE", Path(self._tam.name) / "lich_tang.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                        mock.patch.dict(lich_tang._dang_ky, {}, clear=True)]
        for b in self._ban_va:
            b.start()
        from backend.tang import dang_ky_tat_ca
        dang_ky_tat_ca()
        o = {"langs": ["vi"]}
        self.wfs = [
            {"id": "w1", "name": "Trẻ em", "options": o, "schedule": {"enabled": True, "mode": "daily", "at": "03:00", "every_hours": 4, "next_run": SAU}},
            {"id": "w2", "name": "Thơ Phạm", "options": o, "schedule": {"enabled": True, "mode": "interval", "every_hours": 5, "at": "01:00", "next_run": SAU,
                                                                        "window_on": True, "window_from": "22:00", "window_to": "06:00"}},
            {"id": "w3", "name": "Sau lấy video", "options": o, "schedule": {"enabled": True, "mode": "after_crawl", "every_hours": 8, "next_run": None}},
            {"id": "w4", "name": "Đang tắt", "options": o, "schedule": {"enabled": False, "mode": "daily", "at": "09:00"}},
        ]

    def tearDown(self):
        for b in reversed(self._ban_va):
            b.stop()
        self._tam.cleanup()

    def _gia(self):
        """Danh sách quy trình giả (đọc / ghi vào self.wfs)."""
        from contextlib import ExitStack
        from backend.tu_dong_hoa.services import quy_trinh
        st = ExitStack()
        st.enter_context(mock.patch.object(quy_trinh, "_load", side_effect=lambda: json.loads(json.dumps(self.wfs))))
        st.enter_context(mock.patch.object(quy_trinh, "_save", side_effect=lambda w: setattr(self, "wfs", w)))
        return st

    def _chay(self):
        with self._gia():
            return chuyen_lich_quy_trinh.chuyen()

    def _viec(self):
        return {v["tham_so"]["workflow_id"]: v for v in lich_tang.danh_sach("xu_ly")}

    def test_lich_dang_bat_thanh_viec_bat_cung_gio_roi_lich_rieng_tat(self):
        kq = self._chay()
        self.assertEqual((kq["tao"], kq["ghi_chu"]), (["Xử lý: Trẻ em", "Xử lý: Thơ Phạm", "Xử lý: Sau lấy video"], []))
        v = self._viec()
        self.assertEqual(set(v), {"w1", "w2", "w3"})                                       # lịch đang tắt: không tạo việc
        a, b, c = v["w1"], v["w2"], v["w3"]
        self.assertTrue(all(x["bat"] and x["loai"] == "chay_quy_trinh" and x["tham_so"]["giu_thanh_pham"] == 0 for x in (a, b, c)))
        self.assertEqual((a["ten"], a["che_do"], a["luc"], a["khung_bat"]), ("Xử lý: Trẻ em", "hang_ngay", "03:00", False))
        self.assertEqual((b["che_do"], b["moi_gio"], b["khung_bat"], b["khung_tu"], b["khung_den"]), ("khoang", 5.0, True, "22:00", "06:00"))
        self.assertEqual((c["che_do"], c["moi_gio"]), ("khoang", 8.0))                    # "sau khi lấy video" không có ở tầng: mỗi every_hours giờ
        self.assertAlmostEqual(a["lan_toi"], SAU, delta=1)                                   # giữ đúng lần chạy kế tiếp đã hẹn
        b_luc = datetime.fromtimestamp(b["lan_toi"])
        self.assertTrue(b["lan_toi"] >= SAU - 1 and (b_luc.hour >= 22 or b_luc.hour < 6))   # mốc rơi ngoài khung thì dời vào khung
        self.assertEqual([w["schedule"]["enabled"] for w in self.wfs], [False, False, False, False])
        self.assertEqual(self.wfs[0]["schedule"]["at"], "03:00")                             # các trường khác của lịch riêng giữ nguyên

    def test_da_co_viec_bat_thi_khong_tao_them(self):
        with self._gia():
            lich_tang.tao("xu_ly", "chay_quy_trinh", "Việc có sẵn", bat=True, tham_so={"workflow_id": "w1"})
        kq = self._chay()
        self.assertEqual(kq["trung"], ["Trẻ em"])
        self.assertEqual([v["ten"] for v in lich_tang.danh_sach("xu_ly") if v["tham_so"]["workflow_id"] == "w1"], ["Việc có sẵn"])
        self.assertFalse(self.wfs[0]["schedule"]["enabled"])                                 # hai lịch trùng: việc lịch thắng

    def test_chi_chay_mot_lan_va_viec_da_xoa_khong_bi_tao_lai(self):
        self._chay()
        for v in lich_tang.danh_sach("xu_ly"):
            lich_tang.xoa("xu_ly", v["id"])
        self.wfs[3]["schedule"]["enabled"] = True                                            # dữ liệu lạ bật lại lịch riêng sau đó
        self.assertEqual(self._chay(), {})
        self.assertEqual(lich_tang.danh_sach("xu_ly"), [])

    def test_moc_da_qua_thi_tinh_lai_tu_lich(self):
        self.wfs = [{**self.wfs[0], "schedule": {**self.wfs[0]["schedule"], "next_run": time.time() - 3600}}]
        self._chay()
        v = self._viec()["w1"]
        self.assertGreater(v["lan_toi"], time.time())
        self.assertEqual(datetime.fromtimestamp(v["lan_toi"]).strftime("%H:%M"), "03:00")

    def test_loi_thi_giu_lich_rieng_va_thu_lai_lan_sau(self):
        self.wfs.append({"id": "w9", "name": "Hỏng", "options": {"langs": ["vi"]}, "schedule": {"enabled": True, "mode": "daily", "at": "99:99"}})
        kq = self._chay()
        self.assertEqual(len(kq["ghi_chu"]), 1)
        self.assertIn("«Hỏng»", kq["ghi_chu"][0])
        self.assertTrue(self.wfs[4]["schedule"]["enabled"])                                  # chưa có việc thay: lịch riêng giữ để chuyển lần sau
        self.assertFalse(self.wfs[0]["schedule"]["enabled"])                                 # quy trình khác vẫn chuyển xong
        self.wfs[4]["schedule"]["at"] = "04:00"                                              # sửa xong dữ liệu
        kq = self._chay()
        self.assertEqual((kq["tao"], kq["ghi_chu"]), (["Xử lý: Hỏng"], []))
        self.assertEqual(self._chay(), {})


if __name__ == "__main__":
    unittest.main()
