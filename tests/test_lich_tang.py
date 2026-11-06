"""Bộ lịch việc của 3 tầng (services/he_thong/lich_tang.py): CRUD, kiểm tra tham số, chạy tới hạn riêng từng tầng, ghi lỗi, khoá tầng."""

from datetime import datetime
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.services.he_thong import lich_tang
from backend.services.tang import tang_studio


class CaLichTang(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self._ban_va = [mock.patch.object(lich_tang, "DB_FILE", Path(self._tam.name) / "lich_tang.db"),
                        mock.patch.object(lich_tang, "_da_khoi_tao", set()),
                        mock.patch.dict(lich_tang._dang_ky, {}, clear=True)]
        for b in self._ban_va:
            b.start()
        self.goi = {t: [] for t in lich_tang.TANG}
        for t in lich_tang.TANG:
            lich_tang.dang_ky(t, "viec_mau", lambda ts, t=t: self.goi[t].append(ts) or {"ok": True}, "mẫu")
        lich_tang.dang_ky("xu_ly", "viec_hong", lambda ts: (_ for _ in ()).throw(RuntimeError("hỏng thật")), "luôn lỗi")
        lich_tang.dang_ky("luu_tru", "kiem_tra", lambda ts: None, "có kiểm tra",
                          kiem_tra=lambda ts: {"n": int(ts["n"])} if str(ts.get("n", "")).isdigit() else (_ for _ in ()).throw(HTTPException(422, "n sai")))

    def tearDown(self):
        for b in reversed(self._ban_va):
            b.stop()
        self._tam.cleanup()

    def test_tao_sua_xoa(self):
        v = lich_tang.tao("luu_tru", "viec_mau", "Lấy kênh A", bat=True, moi_gio=2, tham_so={"a": 1})
        self.assertTrue(v["bat"])
        self.assertAlmostEqual(v["lan_toi"], time.time() + 2 * 3600, delta=5)
        self.assertEqual(v["tham_so"], {"a": 1})
        v2 = lich_tang.sua("luu_tru", v["id"], bat=False)
        self.assertFalse(v2["bat"])
        self.assertIsNone(v2["lan_toi"])
        v3 = lich_tang.sua("luu_tru", v["id"], bat=True, che_do="hang_ngay", luc="03:30")
        self.assertEqual(datetime.fromtimestamp(v3["lan_toi"]).strftime("%H:%M"), "03:30")
        lich_tang.xoa("luu_tru", v["id"])
        self.assertEqual(lich_tang.danh_sach("luu_tru"), [])

    def test_bat_mac_dinh_tat_va_khong_co_lan_toi(self):
        v = lich_tang.tao("studio", "viec_mau", "x")
        self.assertFalse(v["bat"])
        self.assertIsNone(v["lan_toi"])

    def test_kiem_tra_dau_vao(self):
        with self.assertRaises(HTTPException) as c:
            lich_tang.tao("khong_co", "viec_mau", "x")
        self.assertEqual(c.exception.status_code, 404)
        for loi in (dict(loai="khong_co"), dict(ten="  "), dict(che_do="la"), dict(moi_gio=0), dict(luc="25:00"), dict(luc="abc")):
            kw = dict(tang="luu_tru", loai="viec_mau", ten="x") | loi
            with self.assertRaises(HTTPException, msg=str(loi)) as c:
                lich_tang.tao(**kw)
            self.assertIn(c.exception.status_code, (422,), msg=str(loi))
        with self.assertRaises(HTTPException):
            lich_tang.tao("luu_tru", "kiem_tra", "x", tham_so={"n": "abc"})
        self.assertEqual(lich_tang.tao("luu_tru", "kiem_tra", "x", tham_so={"n": "5"})["tham_so"], {"n": 5})
        with self.assertRaises(HTTPException):          # loại việc của tầng khác không dùng được
            lich_tang.tao("studio", "viec_hong", "x")

    def test_viec_thuoc_tang_nao_chi_thay_o_tang_do(self):
        v = lich_tang.tao("xu_ly", "viec_mau", "x")
        self.assertEqual(lich_tang.danh_sach("luu_tru"), [])
        with self.assertRaises(HTTPException):
            lich_tang.lay("studio", v["id"])

    def test_chi_chay_viec_den_han_cua_dung_tang(self):
        a = lich_tang.tao("luu_tru", "viec_mau", "a", bat=True, tham_so={"t": "a"})
        b = lich_tang.tao("studio", "viec_mau", "b", bat=True, tham_so={"t": "b"})
        c = lich_tang.tao("luu_tru", "viec_mau", "c", bat=False)
        self.assertEqual(lich_tang.quet_den_han("luu_tru", time.time()), 0)          # chưa tới giờ
        bay_gio = time.time() + 7 * 3600
        self.assertEqual(lich_tang.quet_den_han("luu_tru", bay_gio), 1)             # chỉ a: b ở tầng khác, c đang tắt
        self.assertEqual(self.goi["luu_tru"], [{"t": "a"}])
        self.assertEqual(self.goi["studio"], [])
        moi = lich_tang.lay("luu_tru", a["id"])
        self.assertAlmostEqual(moi["lan_toi"], time.time() + 6 * 3600, delta=10)     # đã tính lần kế tiếp từ lúc chạy xong
        self.assertEqual(lich_tang.lich_su("luu_tru", a["id"])[0]["trang_thai"], "xong")
        self.assertEqual(lich_tang.quet_den_han("studio", bay_gio), 1)
        self.assertEqual(self.goi["studio"], [{"t": "b"}])
        self.assertEqual(lich_tang.lich_su("luu_tru", c["id"]), [])

    def test_viec_loi_duoc_ghi_va_khong_chan_viec_sau(self):
        hong = lich_tang.tao("xu_ly", "viec_hong", "hong", bat=True)
        tot = lich_tang.tao("xu_ly", "viec_mau", "tot", bat=True)
        self.assertEqual(lich_tang.quet_den_han("xu_ly", time.time() + 7 * 3600), 2)
        ls = lich_tang.lich_su("xu_ly", hong["id"])[0]
        self.assertEqual(ls["trang_thai"], "loi")
        self.assertIn("RuntimeError: hỏng thật", ls["loi"])
        self.assertEqual(lich_tang.lich_su("xu_ly", tot["id"])[0]["trang_thai"], "xong")
        self.assertIsNotNone(lich_tang.lay("xu_ly", hong["id"])["lan_toi"])          # lỗi vẫn hẹn lần sau

    def test_chay_tay_khong_doi_lich_va_khoa_tang(self):
        cho, dung = threading.Event(), threading.Event()
        lich_tang.dang_ky("studio", "cham", lambda ts: (dung.set(), cho.wait(5)) and None, "chậm")
        v = lich_tang.tao("studio", "cham", "cham", bat=True)
        lan_toi = v["lan_toi"]
        lich_tang.chay_ngay("studio", v["id"])
        self.assertTrue(dung.wait(5))
        with self.assertRaises(HTTPException) as c:                                   # tầng đang bận
            lich_tang.chay_ngay("studio", v["id"])
        self.assertEqual(c.exception.status_code, 409)
        self.assertEqual(lich_tang.quet_den_han("studio", time.time() + 99999), 0)  # hẹn giờ cũng nhường
        cho.set()
        for _ in range(100):
            if lich_tang._khoa_tang["studio"].acquire(blocking=False):
                lich_tang._khoa_tang["studio"].release()
                break
            time.sleep(0.05)
        ls = lich_tang.lich_su("studio", v["id"])
        self.assertEqual((ls[0]["kieu"], ls[0]["trang_thai"]), ("tay", "xong"))
        self.assertEqual(lich_tang.lay("studio", v["id"])["lan_toi"], lan_toi)       # chạy tay không dời lịch

    def test_lich_su_gioi_han(self):
        v = lich_tang.tao("luu_tru", "viec_mau", "x", bat=True)
        with mock.patch.object(lich_tang, "LICH_SU_TOI_DA", 3):
            for _ in range(5):
                lich_tang._chay_viec(lich_tang.lay("luu_tru", v["id"]), "tay")
        self.assertEqual(len(lich_tang.lich_su("luu_tru", v["id"])), 3)


class CaViecStudio(unittest.TestCase):
    def test_dang_thanh_pham_doi_hoi_noi_dang_va_gioi_han(self):
        with self.assertRaises(HTTPException):
            tang_studio._kiem_tra_dang({})
        with self.assertRaises(HTTPException):
            tang_studio._kiem_tra_dang({"dich_ids": []})
        with mock.patch("backend.services.tu_dong_hoa.dang_trinh_duyet._tim_dich", side_effect=lambda i: {"id": i, "nen_tang": i}):
            with self.assertRaises(HTTPException):                                    # quá giới hạn mỗi lần
                tang_studio._kiem_tra_dang({"dich_ids": ["a"], "limit": 99})
            self.assertEqual(tang_studio._kiem_tra_dang({"dich_ids": ["a", "b", "a"]}), {"dich_ids": ["a", "b"], "limit": 2, "nhan_ai": False})

    def test_dang_thanh_pham_chi_xep_toi_gioi_han(self):
        muc = [{"id": f"p{i}", "product": {"source_id": "s"}, "added_at": f"2026-01-0{i}"} for i in range(1, 5)]
        with mock.patch("backend.services.kho_video.kho.require_library"), \
                mock.patch("backend.services.kho_video.kho.list_items", return_value=muc), \
                mock.patch("backend.services.kho_video.kho.public_item", return_value={"missing": False}), \
                mock.patch.object(tang_studio, "_can_dang", return_value=True), \
                mock.patch("backend.services.tu_dong_hoa.dang_trinh_duyet.xep_hang", side_effect=lambda ma, d, **kw: [{"id": ma}]) as xep:
            kq = tang_studio._dang_thanh_pham({"dich_ids": ["a"], "limit": 2, "nhan_ai": False})
        self.assertEqual(kq["xep"], 2)
        self.assertEqual([c.args[0] for c in xep.call_args_list], ["p1", "p2"])      # cũ nhất trước

    def test_mot_video_loi_khong_chan_video_khac(self):
        muc = [{"id": "p1", "product": {"source_id": "s"}, "added_at": "1"}, {"id": "p2", "product": {"source_id": "s"}, "added_at": "2"}]

        def xep(ma, d, **kw):
            if ma == "p1":
                raise HTTPException(400, "Chỉ đăng được mp4")
            return [{"id": ma}]
        with mock.patch("backend.services.kho_video.kho.require_library"), \
                mock.patch("backend.services.kho_video.kho.list_items", return_value=muc), \
                mock.patch("backend.services.kho_video.kho.public_item", return_value={"missing": False}), \
                mock.patch.object(tang_studio, "_can_dang", return_value=True), \
                mock.patch("backend.services.tu_dong_hoa.dang_trinh_duyet.xep_hang", side_effect=xep):
            kq = tang_studio._dang_thanh_pham({"dich_ids": ["a"], "limit": 2, "nhan_ai": False})
        self.assertEqual((kq["xep"], len(kq["loi"])), (1, 1))


class CaThongKeTang(unittest.TestCase):
    def test_thong_ke_dem_dung_tung_tang(self):
        from backend.services import tang
        muc = [
            {"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"},                                   # video gốc
            {"id": "p1", "product": {"source_id": "a"}}, {"id": "p2", "product": {"source_id": "b"}, "completed": True},
            {"id": "p3", "product": {"source_id": "c"}},                                         # thành phẩm mất file
        ]
        pub = {"a": {"missing": False, "flow": None}, "b": {"missing": False, "flow": {"status": "done"}},
               "c": {"missing": False, "flow": {"status": "running"}}, "d": {"missing": True, "flow": None},
               "p1": {"missing": False, "flow": None}, "p2": {"missing": False, "flow": None}, "p3": {"missing": True, "flow": None}}
        with mock.patch("backend.services.kho_video.kho.list_items", return_value=muc),                 mock.patch("backend.services.kho_video.kho.public_item", side_effect=lambda m: pub[m["id"]]):
            kq = tang.thong_ke()
        self.assertEqual(kq["luu_tru"], {"video_goc": 3, "chua_xu_ly": 1})      # d mất file nên không tính
        self.assertEqual(kq["xu_ly"], {"dang_xu_ly": 1, "da_xong": 1, "loi": 0, "thanh_pham": 2})   # p1 và p2; p3 mất file
        self.assertEqual(kq["studio"], {"cho_dang": 1, "hoan_thanh": 1})        # p3 mất file nên không tính

    def test_kho_loi_thi_tra_rong_khong_ném_loi(self):
        from backend.services import tang
        with mock.patch("backend.services.kho_video.kho.list_items", side_effect=HTTPException(503, "Firebase mất mạng")):
            self.assertEqual(tang.thong_ke(), {})


if __name__ == "__main__":
    unittest.main()
