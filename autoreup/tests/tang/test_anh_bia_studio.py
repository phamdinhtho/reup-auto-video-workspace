"""Ảnh bìa để đăng do tầng Studio quản lý (11/12/2026, người dùng: "cần chuyển luôn phần ảnh bìa sang studio luôn quản lý chung", chọn "Studio chuẩn bị
trước"): kiểu ảnh bìa của việc «Đăng thành phẩm» (`tu_dong_hoa/services/anh_bia_dang.py`), việc «Chuẩn bị ảnh bìa» tạo ảnh AI TRƯỚC giờ đăng
(`tang/services/tang_studio_anh_bia.py`), việc đăng bỏ qua thành phẩm còn đợi ảnh, chuyển cấu hình ảnh bìa cũ của quy trình sang việc đăng
(`tang/services/chuyen_anh_bia_studio.py`) và mục "Cần chú ý". AI tạo ảnh là hàm giả, Kho và lịch tạm: không gọi Gemini/Meta AI, không đụng dữ liệu thật."""

import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException
from PIL import Image

from backend.database import csdl_lich_tang
from backend.he_thong.services import chu_y, lich_tang
from backend.kho_video.services import kho as lib
from backend.tang.services import tang_studio, tang_studio_anh_bia as cb
from backend.tu_dong_hoa.services import anh_bia_dang as abd, quy_trinh
from tests.dung_video.test_buoc_doc_lap import KhoTamBase


def _tp(ma, kind=None, cha=None):
    sp = {"workflow": "W", "source_id": "g" + ma}
    if kind:
        sp.update(kind=kind, cha=cha)
    return {"id": ma, "title": "Video " + ma, "product": sp, "added_at": "2026-12-0" + ma[-1]}


class KieuAnhBiaTest(unittest.TestCase):
    def test_chuan_hoa_kieu(self):
        self.assertEqual(abd.chuan_hoa_kieu({"anh_bia": "nhan_vat"}), "nhan_vat")
        self.assertEqual(abd.chuan_hoa_kieu({"anh_bia_goc": True}), "goc")             # việc cũ (trước 11/12/2026)
        self.assertEqual(abd.chuan_hoa_kieu({"anh_bia": "ai", "anh_bia_goc": True}), "ai")
        for ts in (None, {}, {"anh_bia": "la"}, {"anh_bia_goc": False}):
            self.assertEqual(abd.chuan_hoa_kieu(ts), "co_san")

    def test_cho_anh_bia_chi_khi_kieu_ai_va_chua_co_anh(self):
        co_anh = {"b"}
        with mock.patch.object(abd.lib, "_thumb_vi_path", side_effect=lambda m: Path("x.jpg") if m.get("id") in co_anh else None):
            self.assertTrue(abd.cho_anh_bia(_tp("a"), "ai"))
            self.assertTrue(abd.cho_anh_bia(_tp("a"), "nhan_vat"))
            self.assertFalse(abd.cho_anh_bia(_tp("b"), "ai"))                         # đã có ảnh riêng
            self.assertFalse(abd.cho_anh_bia(_tp("a"), "goc"))
            self.assertFalse(abd.cho_anh_bia(_tp("a"), "co_san"))
            self.assertFalse(abd.cho_anh_bia(_tp("s", "shorts", "a"), "ai"))           # Shorts không đặt ảnh bìa riêng
            self.assertFalse(abd.cho_anh_bia({"id": "g"}, "ai"))                       # không phải thành phẩm

    def test_het_luot_theo_dung_kieu_va_ly_do(self):
        m = {**_tp("a"), "anh_bia_dang": {"kieu": "ai", "so_lan": abd.LOI_TOI_DA, "loi": "Gemini hỏng"}}
        self.assertTrue(abd.het_luot(m, "ai"))
        self.assertFalse(abd.het_luot(m, "nhan_vat"))                                  # đổi kiểu thì đếm lại
        self.assertIn("lỗi 3 lần: Gemini hỏng", abd.ly_do_cho(m, "ai"))
        self.assertIn("Tạo ảnh tay ở Kho", abd.ly_do_cho(m, "ai"))
        self.assertIn("Chờ việc «Chuẩn bị ảnh bìa»", abd.ly_do_cho(_tp("a"), "ai"))


class ChuanBiTest(KhoTamBase):
    """`anh_bia_dang.chuan_bi` trên Kho tạm: tạo bằng AI (giả), dùng lại ảnh đã lưu ở video gốc, chép ảnh của video dài cho bản rút gọn, đếm lỗi."""

    def setUp(self):
        super().setUp()
        self.goi, self.loi = [], None

        def tao_gia(muc_id, tieu_de=None, nguon_id=None, kieu=None, **kw):
            self.goi.append((muc_id, tieu_de, kieu))
            if self.loi:
                raise RuntimeError(self.loi)
            video = Path(lib.source_path(muc_id)[0])
            dich = video.with_name(video.stem + ".vi.jpg")
            Image.new("RGB", (320, 180), (200, 60, 30)).save(dich, "JPEG")
            lib.set_thumb_vi(muc_id, dich.relative_to(lib.LIBRARY_DIR).as_posix())
            return {"ai_khac": 0.4, "ai_nen": "anh_goc", "ai_nguon": "gemini"}
        for p in (mock.patch.object(quy_trinh, "tao_anh_bia_moi", side_effect=tao_gia),
                  mock.patch.object(quy_trinh.lam_moi_thumbnail, "dang_nghi", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def test_tao_roi_thanh_pham_dung_lai_khong_goi_ai(self):
        p1 = self.thanh_pham("Tên mới")
        kq = abd.chuan_bi(p1["id"], "ai")
        self.assertEqual(kq["cach"], "tao")
        self.assertEqual(self.goi, [(p1["id"], "Tên mới", None)])                      # tên đã viết lại thì in lên ảnh
        self.assertTrue(abd.da_co(lib.get_item(p1["id"])))
        self.assertIsNotNone(lib.get_anh_bia_moi("a"))                                  # bản chép ở video gốc cho lần sau
        p2 = self.thanh_pham("Tên mới")                                                 # dựng lại: thành phẩm mới cùng tên
        self.assertEqual(abd.chuan_bi(p2["id"], "ai")["cach"], "dung_lai")
        self.assertEqual(len(self.goi), 1)
        self.assertTrue(abd.da_co(lib.get_item(p2["id"])))

    def test_ten_hay_kieu_khac_thi_tao_moi(self):
        abd.chuan_bi(self.thanh_pham("Tên A")["id"], "ai")
        abd.chuan_bi(self.thanh_pham("Tên B")["id"], "ai")
        p3 = self.thanh_pham("Tên B")
        abd.chuan_bi(p3["id"], "nhan_vat")
        self.assertEqual([g[1:] for g in self.goi], [("Tên A", None), ("Tên B", None), ("Tên B", "nhan_vat")])

    def test_anh_tao_tay_o_video_goc_duoc_dung_lai(self):
        lib.save_anh_bia_moi("a", self.anh("tay.jpg", b"\xff\xd8\xff-anh-tay"), {"khoa": None, "tay": True})
        p = self.thanh_pham("Tên bất kỳ")
        self.assertEqual(abd.chuan_bi(p["id"], "nhan_vat")["cach"], "dung_lai")
        self.assertEqual(self.goi, [])

    def test_ban_rut_gon_facebook_chep_anh_cua_video_dai(self):
        dai = self.thanh_pham("Tên dài")
        abd.chuan_bi(dai["id"], "ai")
        ngan = self.thanh_pham("Tên dài (bản ngắn)", thay_ban_cu=False)
        lib.danh_dau_phu(ngan["id"], "fb_ngan", dai["id"])
        self.assertEqual(abd.chuan_bi(ngan["id"], "ai")["cach"], "chep_ban_dai")
        self.assertEqual(len(self.goi), 1)
        self.assertTrue(abd.da_co(lib.get_item(ngan["id"])))

    def test_shorts_va_kieu_khong_phai_ai_bi_tu_choi(self):
        dai = self.thanh_pham()
        s = self.thanh_pham("Shorts", thay_ban_cu=False)
        lib.danh_dau_phu(s["id"], "shorts", dai["id"])
        with self.assertRaises(ValueError):
            abd.chuan_bi(s["id"], "ai")
        with self.assertRaises(ValueError):
            abd.chuan_bi(dai["id"], "goc")
        self.assertEqual(self.goi, [])

    def test_loi_dem_lan_tru_loi_tam_thoi_thanh_cong_thi_xoa(self):
        p = self.thanh_pham()
        self.loi = "Gemini: hỏng"
        for n in range(1, abd.LOI_TOI_DA + 1):
            with self.assertRaises(RuntimeError):
                abd.chuan_bi(p["id"], "ai")
            self.assertEqual(abd.trang_thai(lib.get_item(p["id"]))["so_lan"], n)
        self.assertTrue(abd.het_luot(lib.get_item(p["id"]), "ai"))
        with mock.patch.object(quy_trinh.lam_moi_thumbnail, "loi_tam_thoi", return_value=True), self.assertRaises(RuntimeError):
            abd.chuan_bi(p["id"], "ai")
        tt = abd.trang_thai(lib.get_item(p["id"]))
        self.assertEqual((tt["so_lan"], tt["tam_thoi"]), (abd.LOI_TOI_DA, True))     # lỗi tạm thời phía AI không tính lần
        with self.assertRaises(RuntimeError):
            abd.chuan_bi(p["id"], "nhan_vat")
        self.assertEqual(abd.trang_thai(lib.get_item(p["id"]))["so_lan"], 1)           # kiểu khác: đếm lại
        self.loi = None
        abd.chuan_bi(p["id"], "nhan_vat")
        self.assertEqual(abd.trang_thai(lib.get_item(p["id"])), {})


class CanChuanBiTest(unittest.TestCase):
    """Thành phẩm sắp đăng còn đợi ảnh: theo việc đăng chạy sớm nhất trước, mỗi việc xét `limit` x `HE_SO_TRUOC` thành phẩm đăng được đầu hàng."""

    def _chay(self, viec, ds, co_anh=(), chua_du=()):
        with mock.patch.object(cb.lich_tang, "danh_sach", return_value=viec), \
                mock.patch.object(cb.tang_studio, "ung_vien_dang", return_value=list(ds)), \
                mock.patch.object(cb.tang_studio, "thu_tu_cua", return_value=[]), \
                mock.patch.object(cb.tang_studio, "loc_noi_dang", side_effect=lambda m, d: list(d)), \
                mock.patch.object(cb.san_sang, "kiem_tra", side_effect=lambda ma: (ma not in chua_du, [])), \
                mock.patch.object(abd.lib, "_thumb_vi_path", side_effect=lambda m: Path("x.jpg") if m.get("id") in co_anh else None):
            return [(m["id"], k, t) for m, k, t in cb.can_chuan_bi()]

    def test_theo_viec_som_nhat_gioi_han_va_khong_trung(self):
        ds = [_tp("p1"), _tp("p2"), _tp("p3"), _tp("p4")]
        viec = [{"id": "v1", "ten": "Đăng AI", "loai": "dang_thanh_pham", "bat": True, "lan_toi": 200.0,
                 "tham_so": {"dich_ids": ["d"], "limit": 1, "anh_bia": "ai"}},
                {"id": "v2", "ten": "Đăng gốc", "loai": "dang_thanh_pham", "bat": True, "lan_toi": 50.0, "tham_so": {"dich_ids": ["d"], "limit": 5, "anh_bia": "goc"}},
                {"id": "v3", "ten": "Đăng nhân vật", "loai": "dang_thanh_pham", "bat": True, "lan_toi": 100.0,
                 "tham_so": {"dich_ids": ["d"], "limit": 1, "anh_bia": "nhan_vat"}},
                {"id": "v4", "ten": "Tắt", "loai": "dang_thanh_pham", "bat": False, "lan_toi": 1.0, "tham_so": {"dich_ids": ["d"], "limit": 5, "anh_bia": "ai"}}]
        # v3 chạy trước: xét 2 thành phẩm đăng được đầu hàng (p1 có ảnh rồi, p2 chưa đủ cổng nên không tính, p3); p4 ngoài cửa sổ
        self.assertEqual(self._chay(viec, ds, co_anh={"p1"}, chua_du={"p2"}), [("p3", "nhan_vat", "Đăng nhân vật")])
        viec[0]["tham_so"]["limit"] = 2                                                # v1 xét 4 thành phẩm: p3 đã thuộc v3, thêm p4
        self.assertEqual(self._chay(viec, ds, co_anh={"p1"}, chua_du={"p2"}), [("p3", "nhan_vat", "Đăng nhân vật"), ("p4", "ai", "Đăng AI")])

    def test_khong_co_viec_dang_kieu_ai_thi_rong(self):
        viec = [{"id": "v", "ten": "Đăng", "loai": "dang_thanh_pham", "bat": True, "lan_toi": 1.0, "tham_so": {"dich_ids": ["d"], "limit": 5}}]
        self.assertEqual(self._chay(viec, [_tp("p1")]), [])


class ViecChuanBiTest(unittest.TestCase):
    def _chay(self, can, so_toi_da=2, ly_do_doi=None, loi=()):
        da_goi = []

        def chuan_bi(ma, kieu):
            da_goi.append((ma, kieu))
            if ma in loi:
                raise RuntimeError("Gemini hỏng")
            return {"cach": "dung_lai" if ma == "p2" else "tao", "mo_ta": ""}
        with mock.patch.object(cb, "can_chuan_bi", return_value=can), mock.patch("backend.kho_video.services.kho.require_library"), \
                mock.patch("backend.ai.services.lam_moi_thumbnail.ly_do_doi", return_value=ly_do_doi), \
                mock.patch("backend.ai.services.lam_moi_thumbnail.dang_nghi", return_value=False), \
                mock.patch.object(abd, "chuan_bi", side_effect=chuan_bi):
            return cb._chuan_bi_anh_bia(cb._kiem_tra({"so_toi_da": so_toi_da})), da_goi

    def test_lam_toi_da_so_anh_bo_qua_het_luot_va_mot_loi_khong_chan(self):
        het = {**_tp("p0"), "anh_bia_dang": {"kieu": "ai", "so_lan": 3}}
        can = [(het, "ai", "V"), (_tp("p1"), "ai", "V"), (_tp("p2"), "ai", "V"), (_tp("p3"), "nhan_vat", "V"), (_tp("p4"), "ai", "V")]
        kq, goi = self._chay(can, so_toi_da=3, loi={"p1"})
        self.assertEqual(goi, [("p1", "ai"), ("p2", "ai"), ("p3", "nhan_vat")])
        self.assertEqual((kq["tao"], kq["dung_lai"], kq["het_luot"], kq["con"]), (1, 1, 1, 1))
        self.assertEqual(len(kq["loi"]), 1)
        self.assertIn("Gemini hỏng", kq["loi"][0])

    def test_ai_chua_dung_duoc_thi_doi_khong_thu(self):
        kq, goi = self._chay([(_tp("p1"), "ai", "V")], ly_do_doi=("Gemini đang nghỉ vì hết hạn mức", 123.0))
        self.assertEqual((kq["trang_thai"], kq["ly_do"], kq["con"]), ("doi_ai", "Gemini đang nghỉ vì hết hạn mức", 1))
        self.assertEqual(goi, [])

    def test_khong_co_gi_thi_khong_hoi_ai(self):
        kq, goi = self._chay([], ly_do_doi=("x", 1.0))
        self.assertEqual(kq, {"tao": 0, "dung_lai": 0, "loi": [], "het_luot": 0, "con": 0})

    def test_kiem_tra_so_anh(self):
        self.assertEqual(cb._kiem_tra({}), {"so_toi_da": cb.SO_MAC_DINH})
        for sai in (0, cb.SO_TOI_DA + 1, "abc"):
            with self.assertRaises(HTTPException):
                cb._kiem_tra({"so_toi_da": sai})


class DangTheoKieuAnhBiaTest(unittest.TestCase):
    """Việc đăng kiểu AI bỏ qua thành phẩm chưa có ảnh (không tính vào giới hạn); đăng thẳng một thành phẩm như vậy thì 409, chạy thử thì được."""

    def test_viec_dang_bo_qua_thanh_pham_cho_anh_va_dang_cai_khac(self):
        ds = [_tp("p1"), _tp("p2"), _tp("p3"), _tp("p4")]
        with mock.patch("backend.kho_video.services.kho.require_library"), \
                mock.patch.object(tang_studio, "ung_vien_dang", return_value=ds), mock.patch.object(tang_studio, "thu_tu_cua", return_value=[]), \
                mock.patch.object(tang_studio.san_sang, "kiem_tra", return_value=(True, [])), \
                mock.patch.object(abd.lib, "_thumb_vi_path", side_effect=lambda m: Path("x.jpg") if m.get("id") in ("p2", "p4") else None), \
                mock.patch.object(tang_studio, "dang_mot_thanh_pham", side_effect=lambda ma, d, ai, **kw: [{"id": ma}]) as xep:
            kq = tang_studio._dang_thanh_pham({"dich_ids": ["a"], "limit": 2, "nhan_ai": False, "anh_bia": "ai"})
        self.assertEqual([c.args[0] for c in xep.call_args_list], ["p2", "p4"])
        self.assertEqual({c.kwargs["anh_bia"] for c in xep.call_args_list}, {"ai"})
        self.assertEqual((kq["xep"], kq["cho_anh_bia"]), (2, 2))

    def test_dang_mot_thanh_pham_cho_anh_thi_409_chay_thu_van_duoc(self):
        with mock.patch("backend.kho_video.services.kho.get_item", return_value=_tp("p1")), mock.patch.object(tang_studio.san_sang, "yeu_cau"), \
                mock.patch.object(abd.lib, "_thumb_vi_path", return_value=None), \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.co_anh_bia", return_value=False), \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.xep_hang", return_value=[{"id": "v"}]) as xep:
            with self.assertRaises(HTTPException) as e:
                tang_studio.dang_mot_thanh_pham("p1", ["d"], False, anh_bia="nhan_vat")
            self.assertEqual(e.exception.status_code, 409)
            self.assertIn("đang chờ ảnh bìa", e.exception.detail)
            xep.assert_not_called()
            tang_studio.dang_mot_thanh_pham("p1", ["d"], False, chay_thu=True, anh_bia="nhan_vat")
            xep.assert_called_once()
            tang_studio.dang_mot_thanh_pham("p1", ["d"], False, anh_bia="co_san")      # kiểu không cần ảnh AI: đăng như cũ
            self.assertEqual(xep.call_count, 2)

    def test_kiem_tra_tham_so_kieu_anh_bia(self):
        with mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet._tim_dich", side_effect=lambda i: {"id": i, "nen_tang": i}):
            for k in abd.KIEU:
                self.assertEqual(tang_studio._kiem_tra_dang({"dich_ids": ["a"], "anh_bia": k})["anh_bia"], k)
            self.assertEqual(tang_studio._kiem_tra_dang({"dich_ids": ["a"], "anh_bia": ""})["anh_bia"], "co_san")
            with self.assertRaises(HTTPException):
                tang_studio._kiem_tra_dang({"dich_ids": ["a"], "anh_bia": "khac"})


class LichTamBase(unittest.TestCase):
    """Lịch 3 tầng trên file SQLite tạm, mọi loại việc đã đăng ký."""

    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        for b in (mock.patch.object(csdl_lich_tang, "DB_FILE", Path(tam.name) / "lich_tang.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                  mock.patch.dict(lich_tang._dang_ky, {}, clear=True),
                  mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet._tim_dich", side_effect=lambda i: {"id": i, "nen_tang": i})):
            b.start()
            self.addCleanup(b.stop)
        from backend.tang import dang_ky_tat_ca
        dang_ky_tat_ca()

    def viec_dang_cu(self, ten, **ts):
        """Việc đăng lưu từ trước 11/12/2026: tham số thô, chưa có `anh_bia` (không qua bước kiểm hiện tại)."""
        with mock.patch.object(lich_tang, "_tham_so_sach", side_effect=lambda tang, loai, t: dict(t)):
            return lich_tang.tao("studio", "dang_thanh_pham", ten, tham_so={"dich_ids": ["d1"], "limit": 2, "nhan_ai": False, **ts})


class ChuyenAnhBiaTest(LichTamBase):
    WFS = [{"id": "w1", "name": "Dịch A", "options": {"langs": ["vi"], "save_product": True, "new_cover": True, "cover_style": "nhan_vat"}},
           {"id": "w2", "name": "Gốc B", "options": {"mode": "original", "save_product": True, "thumb_vi": True}},
           {"id": "w3", "name": "C", "options": {"langs": ["vi"]}},
           {"id": "w4", "name": "D", "options": {"langs": ["vi"], "save_product": False, "new_cover": True}}]

    def _chay(self, wfs=None):
        from backend.tang.services import chuyen_anh_bia_studio
        with mock.patch.object(quy_trinh, "_load", side_effect=lambda: json.loads(json.dumps(wfs or self.WFS))):
            return chuyen_anh_bia_studio.chuyen()

    def kieu(self):
        return {v["ten"]: v["tham_so"].get("anh_bia") for v in lich_tang.danh_sach("studio") if v["loai"] == "dang_thanh_pham"}

    def test_moi_viec_dang_nhan_kieu_cua_quy_trinh_va_tao_viec_chuan_bi_bat(self):
        for ten, qt in (("A", "Dịch A"), ("B", "Gốc B"), ("C", "C"), ("D", "D"), ("X", "Không còn")):
            self.viec_dang_cu(ten, quy_trinh=qt)
        self.viec_dang_cu("Gốc", quy_trinh="Dịch A", anh_bia_goc=True)
        self.viec_dang_cu("Mọi quy trình", quy_trinh="")
        kq = self._chay()
        self.assertEqual(self.kieu(), {"A": "nhan_vat", "B": "ai", "C": "co_san", "D": "co_san", "X": "co_san", "Gốc": "goc", "Mọi quy trình": "co_san"})
        self.assertTrue(all("anh_bia_goc" not in v["tham_so"] for v in lich_tang.danh_sach("studio")))
        self.assertEqual(len(kq["ghi_chu"]), 1)                                        # việc đăng mọi quy trình mà các quy trình khác kiểu: người dùng tự chọn
        chuan_bi = [v for v in lich_tang.danh_sach("studio") if v["loai"] == cb.LOAI]
        self.assertEqual([(v["ten"], v["bat"], v["tham_so"]) for v in chuan_bi], [("Hệ thống · Chuẩn bị ảnh bìa", True, {"so_toi_da": cb.SO_MAC_DINH})])
        self.assertEqual(self._chay(), {})                                             # chỉ chạy một lần
        self.assertEqual(len([v for v in lich_tang.danh_sach("studio") if v["loai"] == cb.LOAI]), 1)

    def test_moi_quy_trinh_cung_kieu_thi_viec_dang_chung_theo_kieu_do(self):
        self.viec_dang_cu("Mọi quy trình", quy_trinh="")
        self._chay(wfs=[self.WFS[1]])
        self.assertEqual(self.kieu(), {"Mọi quy trình": "ai"})

    def test_khong_co_kieu_ai_thi_khong_tao_viec_chuan_bi(self):
        self.viec_dang_cu("C", quy_trinh="C")
        kq = self._chay()
        self.assertEqual(kq["tao"], [])
        self.assertFalse(any(v["loai"] == cb.LOAI for v in lich_tang.danh_sach("studio")))

    def test_da_co_viec_chuan_bi_tat_thi_khong_tao_them(self):
        self.viec_dang_cu("A", quy_trinh="Dịch A")
        lich_tang.tao("studio", cb.LOAI, "Ảnh bìa của tôi", tham_so={"so_toi_da": 2})
        self._chay()
        self.assertEqual([v["ten"] for v in lich_tang.danh_sach("studio") if v["loai"] == cb.LOAI], ["Ảnh bìa của tôi"])

    def test_viec_loi_thi_giu_nguyen_va_lan_khoi_dong_sau_thu_lai(self):
        self.viec_dang_cu("A", quy_trinh="Dịch A")
        with mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet._tim_dich", side_effect=HTTPException(404, "Không thấy nơi đăng")):
            kq = self._chay()
        self.assertIn("chưa đặt được kiểu ảnh bìa", kq["ghi_chu"][0])
        self.assertEqual(self.kieu(), {"A": None})
        self._chay()
        self.assertEqual(self.kieu(), {"A": "nhan_vat"})

    def test_kieu_cua_quy_trinh(self):
        from backend.tang.services.chuyen_anh_bia_studio import kieu_cua_quy_trinh
        self.assertEqual([kieu_cua_quy_trinh(w["options"]) for w in self.WFS], ["nhan_vat", "ai", "co_san", "co_san"])
        self.assertEqual(kieu_cua_quy_trinh({"new_cover": True, "thumb_vi": True}), "ai")
        self.assertEqual(kieu_cua_quy_trinh(None), "co_san")


class CanChuYTest(unittest.TestCase):
    def test_thieu_viec_chuan_bi_het_luot_va_doi_ai(self):
        het = {**_tp("p1"), "anh_bia_dang": {"kieu": "ai", "so_lan": 3, "loi": "Gemini hỏng"}}
        viec = [({"id": "v", "ten": "Đăng AI"}, "ai")]
        with mock.patch.object(cb, "viec_dang_can_anh", return_value=viec), mock.patch.object(cb, "co_viec_chuan_bi", return_value=False), \
                mock.patch.object(cb, "can_chuan_bi", return_value=[(het, "ai", "Đăng AI"), (_tp("p2"), "ai", "Đăng AI")]), \
                mock.patch("backend.ai.services.lam_moi_thumbnail.ly_do_doi", return_value=("Gemini đang nghỉ", 1.0)):
            x = chu_y._thu_thap_anh_bia_studio()
        self.assertEqual(x["thieu_viec"], ["Đăng AI"])
        self.assertEqual([(m["id"], m["so_lan"], m["loi"]) for m in x["het_luot"]], [("p1", 3, "Gemini hỏng")])
        self.assertEqual(x["doi_ai"], {"so": 1, "ly_do": "Gemini đang nghỉ"})
        muc = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, 1000.0, anh_bia_studio=x)
        self.assertEqual([m["key"] for m in muc], ["anh-bia-studio:thieu-viec", "anh-bia-studio:p1", "anh-bia-studio:doi-ai"])
        self.assertTrue(all(m["level"] == chu_y.CANH_BAO for m in muc))
        self.assertEqual(muc[0]["href"], "lich.html?tang=studio")
        self.assertIn("Gemini hỏng", muc[1]["detail"])

    def test_khong_co_viec_dang_kieu_ai_thi_khong_co_gi(self):
        with mock.patch.object(cb, "viec_dang_can_anh", return_value=[]):
            self.assertIsNone(chu_y._thu_thap_anh_bia_studio())
        self.assertEqual(chu_y._anh_bia_studio(None), [])
        self.assertEqual(chu_y._anh_bia_studio({"het_luot": []}), [])


class AnhBiaKhiDangTest(unittest.TestCase):
    """12/12/2026, người dùng: "hiển thị thumbnail studio vào /ket-qua?id= luôn": trang Kết quả video cho xem đúng ảnh mà việc đăng sẽ đặt."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tep = {}                                          # (mã mục, "goc" | "vi") -> file ảnh
        for khoa in (("gp1", "goc"), ("p1", "goc"), ("p1", "vi")):
            self.tep[khoa] = Path(tmp.name) / f"{khoa[0]}-{khoa[1]}.jpg"
            self.tep[khoa].write_bytes(b"x")
        self.viec = [self._viec("v", "goc")]
        nguon = {"gp1": {"id": "gp1", "title": "Gốc"}}
        for p in (mock.patch.object(tang_studio.lich_tang, "danh_sach", side_effect=lambda _t: self.viec),
                  mock.patch.object(tang_studio, "loc_noi_dang", side_effect=lambda _m, d: list(d)),
                  mock.patch.object(lib, "get_item", side_effect=nguon.get),
                  mock.patch.object(lib, "_thumb_path", side_effect=lambda m: self.tep.get((m["id"], "goc"))),
                  mock.patch.object(lib, "_thumb_vi_path", side_effect=lambda m: self.tep.get((m["id"], "vi")))):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def _viec(ma, kieu, bat=True, quy_trinh="W", dich=("yt",), loai="dang_thanh_pham"):
        return {"id": ma, "ten": "Việc " + ma, "loai": loai, "bat": bat, "tham_so": {"quy_trinh": quy_trinh, "anh_bia": kieu, "dich_ids": list(dich)}}

    def test_kieu_goc_lay_anh_cua_video_goc_ke_ca_khi_thanh_pham_co_anh_rieng(self):
        a = tang_studio.anh_bia_khi_dang(_tp("p1"))
        self.assertEqual((a["anh"], a["kieu"], a["ly_do"]), ({"ma": "gp1", "vi": False}, "goc", None))
        self.assertEqual(a["viec"], {"id": "v", "ten": "Việc v", "bat": True})
        del self.tep[("gp1", "goc")]
        a = tang_studio.anh_bia_khi_dang(_tp("p1"))
        self.assertIsNone(a["anh"])
        self.assertIn("không có ảnh bìa", a["ly_do"])
        self.assertIn("Không còn video gốc", tang_studio.anh_bia_khi_dang(_tp("p9"))["ly_do"])

    def test_kieu_khac_lay_anh_rieng_chua_co_thi_noi_dang_cho_gi(self):
        self.viec = [self._viec("v", "ai")]
        self.assertEqual(tang_studio.anh_bia_khi_dang(_tp("p1"))["anh"], {"ma": "p1", "vi": True})
        del self.tep[("p1", "vi")]
        a = tang_studio.anh_bia_khi_dang(_tp("p1"))
        self.assertIsNone(a["anh"])
        self.assertIn("Chuẩn bị ảnh bìa", a["ly_do"])
        da_dang = tang_studio.anh_bia_khi_dang({**_tp("p1"), "completed": True})      # đăng tay không đợi ảnh AI: bài đã lên thì không còn chờ gì
        self.assertIn("nền tảng tự chọn", da_dang["ly_do"])
        self.viec = []                                                                  # không việc đăng nào nhận: như đăng tay, dùng ảnh đang có
        a = tang_studio.anh_bia_khi_dang(_tp("p1"))
        self.assertEqual((a["kieu"], a["viec"], a["anh"]), ("co_san", None, None))

    def test_ban_shorts_khong_dat_anh_rieng(self):
        a = tang_studio.anh_bia_khi_dang(_tp("p1", "shorts", "p0"))
        self.assertIsNone(a["anh"])
        self.assertIn("Shorts", a["ly_do"])

    def test_chon_dung_viec_dang(self):
        self.viec = [self._viec("khac", "ai", quy_trinh="X"), self._viec("quet", "ai", loai="quet_noi_dung"), self._viec("khong-noi", "ai", dich=()),
                     self._viec("tat", "ai", bat=False), self._viec("chung", "co_san", quy_trinh=""), self._viec("dung", "goc")]
        self.assertEqual(tang_studio.anh_bia_khi_dang(_tp("p1"))["viec"]["id"], "dung")
        self.viec = self.viec[:5]
        self.assertEqual(tang_studio.anh_bia_khi_dang(_tp("p1"))["viec"]["id"], "chung")  # việc đang bật cho mọi quy trình đứng trước việc đang tắt
        self.viec = self.viec[:4]
        self.assertEqual(tang_studio.anh_bia_khi_dang(_tp("p1"))["viec"], {"id": "tat", "ten": "Việc tat", "bat": False})

    def test_bao_khi_anh_doi_sau_luc_dang(self):
        """Phần của video dài đã đăng bằng khung hình rồi mới được bù ảnh bìa gốc: ảnh đang hiện không phải ảnh trên nền tảng."""
        os.utime(self.tep[("gp1", "goc")], (1_000_000_000, 1_000_000_000))
        sp = {**_tp("p1"), "completed": True, "completed_at": "2026-12-12T15:00:00",
              "publish": {"dang": {"youtube": {"link": "x", "anh_bia": "da_dat"}, "facebook": {"link": None}}}}
        a = tang_studio.anh_bia_khi_dang(sp)
        self.assertEqual((a["ket_qua"], a["doi_sau_dang"]), ({"youtube": "da_dat"}, False))
        moi = time.mktime(time.strptime("2026-12-12T16:00:00", "%Y-%m-%dT%H:%M:%S"))
        os.utime(self.tep[("gp1", "goc")], (moi, moi))
        self.assertTrue(tang_studio.anh_bia_khi_dang(sp)["doi_sau_dang"])
        sp["publish"]["dang"]["youtube"]["anh_bia"] = "khong_cho"                      # nền tảng không nhận ảnh nào: không có gì để lệch
        self.assertFalse(tang_studio.anh_bia_khi_dang(sp)["doi_sau_dang"])


if __name__ == "__main__":
    unittest.main()
