"""Bộ lịch việc của 3 tầng (he_thong/services/lich_tang.py): CRUD, kiểm tra tham số, chạy tới hạn riêng từng tầng, ghi lỗi, khoá tầng."""

from datetime import datetime
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.he_thong.services import lich_tang
from backend.database import csdl_lich_tang
from backend.tang.services import tang_studio


class CaLichTang(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self._ban_va = [mock.patch.object(csdl_lich_tang, "DB_FILE", Path(self._tam.name) / "lich_tang.db"),
                        mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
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

    def _cho_tang_ranh(self, tang):
        for _ in range(200):
            if not lich_tang.so_dang_cho(tang) and lich_tang._khoa_tang[tang].acquire(blocking=False):
                lich_tang._khoa_tang[tang].release()
                return
            time.sleep(0.05)
        self.fail(f"tầng {tang} không rảnh")

    def test_chay_tay_khong_doi_lich_va_tang_ban_thi_xep_hang(self):
        """20/11/2026: tầng đang bận thì bấm Chạy là XẾP HÀNG (trước đây 409); tới lượt thì chạy, trước lượt hẹn giờ."""
        cho, dung = threading.Event(), threading.Event()
        lich_tang.dang_ky("studio", "cham", lambda ts: (dung.set(), cho.wait(5)) and None, "chậm")
        v = lich_tang.tao("studio", "cham", "cham", bat=True)
        sau = lich_tang.tao("studio", "viec_mau", "việc bấm sau")
        lan_toi = v["lan_toi"]
        with mock.patch.object(lich_tang, "NHIP_CHO", 0.02):
            self.assertIsNone(lich_tang.chay_ngay("studio", v["id"])["cho"])         # tầng rảnh: chạy luôn
            self.assertTrue(dung.wait(5))
            self.assertEqual(lich_tang.chay_ngay("studio", sau["id"])["cho"], 1)     # tầng đang bận: xếp hàng, không báo lỗi
            self.assertEqual(lich_tang.chay_ngay("studio", sau["id"])["cho"], 1)     # bấm lại không xếp trùng
            self.assertEqual({x["id"]: x["cho"] for x in lich_tang.danh_sach("studio")}, {v["id"]: None, sau["id"]: 1})
            self.assertEqual(lich_tang.quet_den_han("studio", time.time() + 99999), 0)  # hẹn giờ nhường (tầng bận, còn việc chờ)
            self.assertEqual(self.goi["studio"], [])
            cho.set()
            self._cho_tang_ranh("studio")
        self.assertEqual(len(self.goi["studio"]), 1)                                  # việc chờ đã chạy khi tầng rảnh
        ls = lich_tang.lich_su("studio", v["id"])
        self.assertEqual((ls[0]["kieu"], ls[0]["trang_thai"]), ("tay", "xong"))
        self.assertEqual(lich_tang.lich_su("studio", sau["id"])[0]["kieu"], "tay")
        self.assertEqual(lich_tang.lay("studio", v["id"])["lan_toi"], lan_toi)       # chạy tay không dời lịch

    def test_bo_cho_va_xoa_viec_dang_cho_thi_khong_chay(self):
        cho, dung = threading.Event(), threading.Event()
        lich_tang.dang_ky("xu_ly", "cham", lambda ts: (dung.set(), cho.wait(5)) and None, "chậm")
        v = lich_tang.tao("xu_ly", "cham", "cham")
        a, b, c = (lich_tang.tao("xu_ly", "viec_mau", ten) for ten in ("a", "b", "c"))
        with mock.patch.object(lich_tang, "NHIP_CHO", 0.02):
            lich_tang.chay_ngay("xu_ly", v["id"])
            self.assertTrue(dung.wait(5))
            self.assertEqual([lich_tang.chay_ngay("xu_ly", x["id"])["cho"] for x in (a, b, c)], [1, 2, 3])
            self.assertTrue(lich_tang.bo_cho("xu_ly", a["id"]))
            self.assertFalse(lich_tang.bo_cho("xu_ly", a["id"]))                     # không còn chờ
            lich_tang.xoa("xu_ly", b["id"])                                           # xoá việc thì bỏ luôn khỏi hàng
            self.assertEqual(lich_tang.so_dang_cho("xu_ly"), 1)
            cho.set()
            self._cho_tang_ranh("xu_ly")
        self.assertEqual(len(self.goi["xu_ly"]), 1)                                   # chỉ c chạy
        self.assertEqual(lich_tang.lich_su("xu_ly", a["id"]), [])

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
        with mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet._tim_dich", side_effect=lambda i: {"id": i, "nen_tang": i}):
            with self.assertRaises(HTTPException):                                    # quá giới hạn mỗi lần
                tang_studio._kiem_tra_dang({"dich_ids": ["a"], "limit": 99})
            self.assertEqual(tang_studio._kiem_tra_dang({"dich_ids": ["a", "b", "a"]}), {"dich_ids": ["a", "b"], "limit": 2, "nhan_ai": False, "quy_trinh": ""})

    def test_dang_thanh_pham_chi_xep_toi_gioi_han(self):
        muc = [{"id": f"p{i}", "product": {"source_id": "s"}, "added_at": f"2026-01-0{i}"} for i in range(1, 5)]
        with mock.patch("backend.kho_video.services.kho.require_library"), \
                mock.patch("backend.kho_video.services.kho.list_items", return_value=muc), \
                mock.patch("backend.kho_video.services.kho.public_item", return_value={"missing": False}), \
                mock.patch.object(tang_studio, "_can_dang", return_value=True), mock.patch.object(tang_studio.san_sang, "kiem_tra", return_value=(True, [])), \
                mock.patch.object(tang_studio, "dang_mot_thanh_pham", side_effect=lambda ma, d, ai: [{"id": ma}]) as xep:
            kq = tang_studio._dang_thanh_pham({"dich_ids": ["a"], "limit": 2, "nhan_ai": False})
        self.assertEqual(kq["xep"], 2)
        self.assertEqual([c.args[0] for c in xep.call_args_list], ["p1", "p2"])      # cũ nhất trước

    def test_mot_video_loi_khong_chan_video_khac(self):
        muc = [{"id": "p1", "product": {"source_id": "s"}, "added_at": "1"}, {"id": "p2", "product": {"source_id": "s"}, "added_at": "2"}]

        def xep(ma, d, ai):
            if ma == "p1":
                raise HTTPException(400, "Chỉ đăng được mp4")
            return [{"id": ma}]
        with mock.patch("backend.kho_video.services.kho.require_library"), \
                mock.patch("backend.kho_video.services.kho.list_items", return_value=muc), \
                mock.patch("backend.kho_video.services.kho.public_item", return_value={"missing": False}), \
                mock.patch.object(tang_studio, "_can_dang", return_value=True), mock.patch.object(tang_studio.san_sang, "kiem_tra", return_value=(True, [])), \
                mock.patch.object(tang_studio, "dang_mot_thanh_pham", side_effect=xep):
            kq = tang_studio._dang_thanh_pham({"dich_ids": ["a"], "limit": 2, "nhan_ai": False})
        self.assertEqual((kq["xep"], len(kq["loi"])), (1, 1))


class CaDangMotThanhPham(unittest.TestCase):
    """Tầng Studio tự chuyển thành phẩm (và video gốc) sang Hoàn thành khi đăng ĐỦ mọi nơi: việc trước đây quy trình làm (quy trình không còn đăng)."""

    def _dang(self, xep_hang_tra, ket_qua):
        """Xếp hàng `xep_hang_tra` việc rồi báo `ket_qua` (True = đăng xong); trả (mã được đánh dấu Hoàn thành, tham số gửi cho bộ đăng)."""
        cb, tham_so = {}, {}

        def xep_hang(ma, dich, **kw):
            cb["f"] = kw["khi_xong"]
            tham_so.update(kw)
            return [{"id": str(n)} for n in range(xep_hang_tra)]

        with mock.patch("backend.kho_video.services.kho.get_item", return_value={"id": "p1", "product": {"source_id": "a1"}}), \
                mock.patch.object(tang_studio.san_sang, "yeu_cau"), \
                mock.patch("backend.kho_video.services.kho.toggle_completed") as xong, \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.co_anh_bia", return_value=True), \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.xep_hang", side_effect=xep_hang):
            tang_studio.dang_mot_thanh_pham("p1", ["d1", "d2"], True)
            for ok in ket_qua:
                cb["f"](ok, None if ok else "lỗi")
        return [c.args[0] for c in xong.call_args_list], tham_so

    def test_hoan_thanh_sau_khi_dang_du_moi_noi(self):
        ma, _ = self._dang(2, [True, True])
        self.assertEqual(ma, ["p1", "a1"])

    def test_chua_hoan_thanh_khi_con_noi_dang_cho_hoac_loi(self):
        self.assertEqual(self._dang(2, [True])[0], [])
        self.assertEqual(self._dang(2, [True, False])[0], [])
        self.assertEqual(self._dang(2, [False, True])[0], [])

    def test_moi_noi_da_co_bai_thi_hoan_thanh_luon(self):
        ma, _ = self._dang(0, [])
        self.assertEqual(ma, ["p1", "a1"])

    def test_chuyen_anh_bia_va_nhan_ai_cho_bo_dang(self):
        _, tham_so = self._dang(1, [])
        self.assertEqual((tham_so["anh_bia"], tham_so["nhan_ai"]), (True, True))

    def test_loc_theo_quy_trinh(self):
        muc = [{"id": "p1", "product": {"workflow": "A", "source_id": "s"}, "added_at": "1"},
               {"id": "p2", "product": {"workflow": "B", "source_id": "s"}, "added_at": "2"}]
        with mock.patch("backend.kho_video.services.kho.require_library"), \
                mock.patch("backend.kho_video.services.kho.list_items", return_value=muc), \
                mock.patch("backend.kho_video.services.kho.public_item", return_value={"missing": False}), \
                mock.patch.object(tang_studio, "_can_dang", return_value=True), mock.patch.object(tang_studio.san_sang, "kiem_tra", return_value=(True, [])), \
                mock.patch.object(tang_studio, "dang_mot_thanh_pham", side_effect=lambda ma, d, ai: [{"id": ma}]) as xep:
            tang_studio._dang_thanh_pham({"dich_ids": ["a"], "limit": 5, "nhan_ai": False, "quy_trinh": "B"})
        self.assertEqual([c.args[0] for c in xep.call_args_list], ["p2"])


class CaDangTay(unittest.TestCase):
    """Trang Reels: đăng tay các thành phẩm đã chọn (tang_studio.dang_tay)."""

    def test_chay_thu_khong_danh_dau_hoan_thanh_va_khong_nhan_khi_xong(self):
        tham_so = {}

        def xep_hang(ma, dich, **kw):
            tham_so.update(kw)
            return [{"id": "v"}]
        with mock.patch("backend.kho_video.services.kho.get_item", return_value={"id": "p1", "product": {"source_id": "a1"}}), \
                mock.patch("backend.kho_video.services.kho.toggle_completed") as xong, \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.co_anh_bia", return_value=False), \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.xep_hang", side_effect=xep_hang):
            tang_studio.dang_mot_thanh_pham("p1", ["d1"], False, chay_thu=True)
        self.assertTrue(tham_so["chay_thu"])
        self.assertNotIn("khi_xong", tham_so)                  # chạy thử không báo "xong" nên không thể làm thành phẩm thành Hoàn thành
        xong.assert_not_called()

    def test_gom_ket_qua_va_mot_video_loi_khong_chan_video_khac(self):
        def dang(ma, dich, ai, chay_thu):
            if ma == "p1":
                raise HTTPException(400, "Chỉ đăng được mp4")
            return [{"id": ma}] if ma == "p2" else []
        with mock.patch("backend.kho_video.services.kho.require_library"), mock.patch.object(tang_studio, "dang_mot_thanh_pham", side_effect=dang):
            kq = tang_studio.dang_tay(["p1", "p2", "p3", "p2"], ["d"], False, False)
        self.assertEqual((kq["xep"], kq["bo_qua"]), (1, 1))                       # p2 trùng chỉ tính một lần
        self.assertEqual(kq["loi"], [{"ma": "p1", "loi": "Chỉ đăng được mp4"}])


class CaChuyenQuyTrinhCu(unittest.TestCase):
    """Cấu hình lấy video / đăng cũ của quy trình thành việc lịch TẮT ở tầng 1 / tầng 3 (tang/services/chuyen_quy_trinh.py)."""

    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self._ban_va = [mock.patch.object(csdl_lich_tang, "DB_FILE", Path(self._tam.name) / "lich_tang.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                        mock.patch.dict(lich_tang._dang_ky, {}, clear=True)]
        for b in self._ban_va:
            b.start()
        from backend.tang import dang_ky_tat_ca
        dang_ky_tat_ca()
        self.wfs = [
            {"id": "w1", "name": "Dịch A", "options": {"langs": ["vi"], "dang": {"dich": ["d1", "d2"], "nhan_ai": True}}, "crawl": {"profiles": ["k1", "k2"], "limit": 7}},
            {"id": "w2", "name": "Gốc B", "options": {"langs": ["vi"], "dang": None}, "crawl": {"profiles": [], "limit": 20}},
        ]

    def tearDown(self):
        for b in reversed(self._ban_va):
            b.stop()
        self._tam.cleanup()

    def _chay(self, kenh=("k1", "k2"), dich_hop_le=True):
        from backend.tang.services import chuyen_quy_trinh
        from backend.tu_dong_hoa.services import quy_trinh
        profiles = [{"id": k, "name": f"Kênh {k}", "platform": "Bilibili"} for k in kenh]
        tim = (lambda d: {"id": d, "nen_tang": d}) if dich_hop_le else mock.Mock(side_effect=HTTPException(404, "Không thấy nơi đăng"))
        with mock.patch.object(quy_trinh, "_load", side_effect=lambda: json.loads(json.dumps(self.wfs))), \
                mock.patch.object(quy_trinh, "_save", side_effect=lambda w: setattr(self, "wfs", w)), \
                mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=profiles), \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet._tim_dich", side_effect=tim), \
                mock.patch.object(chuyen_quy_trinh.csdl_chinh, "nut_cua", return_value=None):
            return chuyen_quy_trinh.chuyen()

    def test_tao_viec_tat_o_dung_tang_va_go_cau_hinh_dang_cu(self):
        kq = self._chay()
        self.assertEqual((kq["kenh"], kq["dang"], kq["ghi_chu"]), (2, 1, []))
        crawl = lich_tang.danh_sach("luu_tru")
        self.assertEqual([(v["loai"], v["tham_so"], v["bat"]) for v in crawl],
                         [("crawl_mot_kenh", {"profile_id": "k1", "limit": 7, "tu_bo_sung": False, "nguong": 2}, False),
                          ("crawl_mot_kenh", {"profile_id": "k2", "limit": 7, "tu_bo_sung": False, "nguong": 2}, False)])   # tự lấy thêm video cũ: mặc định tắt
        dang = lich_tang.danh_sach("studio")
        self.assertEqual([(v["loai"], v["bat"], v["tham_so"]) for v in dang],
                         [("dang_thanh_pham", False, {"dich_ids": ["d1", "d2"], "limit": 2, "nhan_ai": True, "quy_trinh": "Dịch A"})])   # chỉ thành phẩm của quy trình đó
        self.assertIsNone(self.wfs[0]["options"]["dang"])                                  # đã gỡ khỏi quy trình
        self.assertEqual(self.wfs[0]["crawl"]["profiles"], ["k1", "k2"])                    # danh sách kênh ở lại làm NGUỒN

    def test_chi_chay_mot_lan(self):
        self._chay()
        so_viec = len(lich_tang.danh_sach("luu_tru")) + len(lich_tang.danh_sach("studio"))
        self.assertEqual(self._chay(), {})
        self.assertEqual(len(lich_tang.danh_sach("luu_tru")) + len(lich_tang.danh_sach("studio")), so_viec)

    def test_nguoi_dung_xoa_viec_roi_khong_bi_tao_lai(self):
        self._chay()
        for v in lich_tang.danh_sach("luu_tru"):
            lich_tang.xoa("luu_tru", v["id"])
        self.wfs[1]["crawl"] = {"profiles": ["k1"], "limit": 20}                           # sửa quy trình sau đó
        self._chay()
        self.assertEqual(lich_tang.danh_sach("luu_tru"), [])

    def test_loi_thi_giu_cau_hinh_cu_va_thu_lai_lan_sau(self):
        kq = self._chay(dich_hop_le=False)
        self.assertEqual(kq["dang"], 0)
        self.assertTrue(any("việc đăng" in g for g in kq["ghi_chu"]))
        self.assertEqual(self.wfs[0]["options"]["dang"]["dich"], ["d1", "d2"])             # chưa gỡ vì chưa có việc mới
        self.assertIsNone(lich_tang.lay_meta("da_chuyen_cau_hinh_quy_trinh_cu"))
        self.assertEqual(self._chay()["dang"], 1)                                          # lần sau nơi đăng hợp lệ thì chuyển được

    def test_kenh_da_xoa_thi_bo_qua_va_ghi_chu(self):
        kq = self._chay(kenh=("k1",))
        self.assertEqual(kq["kenh"], 1)
        self.assertTrue(any("k2" in g for g in kq["ghi_chu"]))

    def test_khong_co_gi_de_chuyen_thi_dat_dau_va_thoi(self):
        self.wfs = [self.wfs[1]]
        self.assertEqual(self._chay(), {})
        self.assertIsNotNone(lich_tang.lay_meta("da_chuyen_cau_hinh_quy_trinh_cu"))


class CaThongKeTang(unittest.TestCase):
    def test_thong_ke_dem_dung_tung_tang(self):
        from backend import tang
        muc = [
            {"id": "a"}, {"id": "b", "flow": {"status": "done"}}, {"id": "c", "flow": {"status": "running"}}, {"id": "d"},   # video gốc
            {"id": "p1", "product": {"source_id": "a"}}, {"id": "p2", "product": {"source_id": "b"}, "completed": True},
            {"id": "p3", "product": {"source_id": "c"}},                                         # thành phẩm mất file
        ]
        mat = {"d", "p3"}
        with mock.patch("backend.kho_video.services.kho.list_items", return_value=muc), \
                mock.patch("backend.kho_video.services.kho.mat_file", side_effect=lambda m: m["id"] in mat), \
                mock.patch("backend.kho_video.services.kho.public_item", side_effect=AssertionError("thanh bên không được gọi public_item cho mọi mục")):
            kq = tang.thong_ke()
        self.assertEqual(kq["luu_tru"], {"video_goc": 3, "chua_xu_ly": 1})      # d mất file nên không tính
        self.assertEqual(kq["xu_ly"], {"dang_xu_ly": 1, "da_xong": 1, "loi": 0, "thanh_pham": 2})   # p1 và p2; p3 mất file
        self.assertEqual(kq["studio"], {"cho_dang": 1, "hoan_thanh": 1})        # p3 mất file nên không tính

    def test_kho_loi_thi_tra_rong_khong_ném_loi(self):
        from backend import tang
        with mock.patch("backend.kho_video.services.kho.list_items", side_effect=HTTPException(503, "Firebase mất mạng")):
            self.assertEqual(tang.thong_ke(), {})


if __name__ == "__main__":
    unittest.main()
