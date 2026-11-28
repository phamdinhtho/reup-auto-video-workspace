"""Bình luận link YouTube vào bài Facebook (Page) của bản rút gọn (`tu_dong_hoa/services/binh_luan_fb.py`, 28/11/2026). Không mở trình duyệt: cửa sổ giả mô
phỏng đúng các phần tử đã dò thật (ô "Bình luận dưới tên <tên>", hộp "Trang & trang cá nhân của bạn", nút "Đăng bình luận")."""

import contextlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.he_thong.services import chu_y
from backend.tu_dong_hoa.services import binh_luan_fb as bl
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from backend.tu_dong_hoa.services import kiem_bai_dang

PAGE = {"id": "434375d69916", "nen_tang": "facebook", "loai": "page", "ten": "Cậu Vàng Review",
        "url": "https://business.facebook.com/latest/reels_composer?asset_id=662001610325359"}


class CuaSoGia:
    def __init__(self, ten="Ăn Gì Hôm Nay", khong_ve=False, co_san=False):
        self.ten, self.goc, self.khong_ve, self.hop, self.o, self.binh_luan = ten, ten, khong_ve, False, "", (["https://youtu.be/AAAAAAAAAAA"] if co_san else [])
        self.di, self.sid = [], "s"
        cs = self

        class Cdp:
            def call(self, ham, tham_so, session=None):
                if ham == "Input.insertText":
                    cs.o += tham_so["text"]
                if ham == "Input.dispatchKeyEvent" and tham_so["key"] == "Backspace" and tham_so["type"] == "keyDown":
                    cs.o = ""                                         # Ctrl+A rồi Backspace (ô Lexical không nhận execCommand('delete'): đã thử thật)
        self.cdp = Cdp()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def di_den(self, url):
        self.di.append(url)

    def js(self, bt):
        if bt == bl.JS_O:
            return f"Bình luận dưới tên {self.ten}"
        if bt.startswith(bl.JS_DA_CO.split("%s")[0]):
            ma = json.loads(bt[len(bl.JS_DA_CO.split("%s")[0]):].split(";")[0])
            return any(ma in c for c in self.binh_luan)
        if bt == bl.JS_MO_CHON:
            self.hop = True
            return True
        if bt.startswith(bl.JS_CHON_TEN.split("%s")[0]):
            t = json.loads(bt[len(bl.JS_CHON_TEN.split("%s")[0]):].split(";")[0])
            if not self.hop:
                return "khong_hop"
            self.hop = False
            if not (self.khong_ve and t == self.goc):
                self.ten = t
            return "ok"
        if bt == bl.JS_DONG_HOP:
            self.hop = False
            return True
        if bt == bl.JS_GO:
            return True
        if bt == bl.JS_CHU_O:
            return self.o
        if bt == bl.JS_BAM_DANG:
            self.binh_luan.append(self.o)
            self.o = ""
            return True
        return None


class TrenTrangTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(bl, "FILE", Path(tmp.name) / "binh_luan_fb.json"), mock.patch.object(bl.time, "sleep"),
                  mock.patch.object(dang, "_can_dang_nhap"), mock.patch.object(kiem_bai_dang, "_khoa_nen_tang", lambda nt: contextlib.nullcontext()),
                  mock.patch.object(bl, "CHO_TU_CACH", 0), mock.patch.object(bl, "CHO_O", 0), mock.patch.object(bl, "CHO_HIEN", 0)):
            p.start()
            self.addCleanup(p.stop)

    def chay(self, cs, **kw):
        with mock.patch.object(dang, "_CuaSo", return_value=cs):
            return bl.binh_luan_tren_trang(PAGE, "122208246236876908", "Xem full ở YouTube nè các đồng đạo: https://youtu.be/AAAAAAAAAAA", "AAAAAAAAAAA", **kw)

    def test_binh_luan_duoi_ten_page_roi_chuyen_ve(self):
        cs, bam = CuaSoGia(), []
        kq = self.chay(cs, khi_bam=lambda: bam.append(cs.ten))
        self.assertEqual(kq["ket_qua"], "xong")
        self.assertEqual(cs.di[0], "https://www.facebook.com/662001610325359_122208246236876908")
        self.assertEqual(bam, ["Cậu Vàng Review"], "ghi 'đã bấm' NGAY TRƯỚC khi bấm, lúc đang ở tư cách Page")
        self.assertEqual(cs.binh_luan, ["Xem full ở YouTube nè các đồng đạo: https://youtu.be/AAAAAAAAAAA"])
        self.assertEqual(cs.ten, "Ăn Gì Hôm Nay", "luôn chuyển về tư cách ban đầu")
        self.assertIsNone(bl.lech_tu_cach())

    def test_chay_thu_khong_bam_dang_va_xoa_chu(self):
        cs = CuaSoGia()
        kq = self.chay(cs, chay_thu=True)
        self.assertEqual((kq["ket_qua"], cs.binh_luan, cs.o, cs.ten), ("chay_thu", [], "", "Ăn Gì Hôm Nay"))

    def test_da_co_binh_luan_thi_khong_binh_luan_nua(self):
        cs = CuaSoGia(co_san=True)
        self.assertEqual(self.chay(cs)["ket_qua"], "da_co")
        self.assertEqual(len(cs.binh_luan), 1)

    def test_khong_chuyen_ve_duoc_thi_chan_dang_tai_khoan_ca_nhan(self):
        cs = CuaSoGia(khong_ve=True)
        self.chay(cs)
        self.assertEqual(bl.lech_tu_cach()["can"], "Ăn Gì Hôm Nay")
        with self.assertRaises(dang.DangLoi):
            bl.kiem_tu_cach_ca_nhan()
        bl.bo_lech_tu_cach()
        bl.kiem_tu_cach_ca_nhan()                                     # đã sửa: không chặn nữa
        muc = chu_y.gom_chu_y([], {}, [], None, binh_luan_fb={"lech_tu_cach": {"luc": 1.0, "can": "Ăn Gì Hôm Nay", "dang": "Cậu Vàng Review"}, "bai": []})
        self.assertEqual([m["level"] for m in muc], [chu_y.LOI])

    def test_sua_tu_cach_sau_lan_chuyen_ve_hong(self):
        cs = CuaSoGia(khong_ve=True)
        self.chay(cs)
        self.assertEqual(bl.lech_tu_cach()["url"], "https://www.facebook.com/662001610325359_122208246236876908")
        cs.khong_ve = False
        with mock.patch.object(dang, "_CuaSo", return_value=cs):
            kq = bl.sua_tu_cach()
        self.assertTrue(kq["ok"])
        self.assertEqual(cs.ten, "Ăn Gì Hôm Nay")
        self.assertIsNone(bl.lech_tu_cach())

    def test_chua_co_o_binh_luan_la_chua_duoc(self):
        cs = CuaSoGia()
        cs.js = lambda bt: "" if bt == bl.JS_O else None
        with self.assertRaises(bl.ChuaDuoc):
            self.chay(cs)


class HamThuanTest(unittest.TestCase):
    def test_mau_va_tu_cach(self):
        self.assertEqual(bl.ten_tu_cach("Bình luận dưới tên Cậu Vàng Review"), "Cậu Vàng Review")
        mau = ["A {link}", "B {link}", "C {link}"]
        self.assertEqual(bl.chon_mau(mau, "x"), bl.chon_mau(mau, "x"), "ổn định theo mã")
        self.assertEqual(len({bl.chon_mau(mau, str(i)) for i in range(30)}), 3, "xoay vòng đủ các mẫu")
        self.assertEqual(bl.soan("Xem {link} {không phải biến}", "https://youtu.be/X"), "Xem https://youtu.be/X {không phải biến}")

    def test_tim_ma_bai(self):
        rows = [{"id": "1", "chu": "01:30:01 | Phần 3 - Toàn Dân Đối Đầu Trò Chơi Kinh Dị"}, {"id": "2", "chu": "15:11 | Phần 1 - Bé gái 6 tuổi Lục Tiểu Mãn lạc vào game kinh dị, người ta chạy trốn thục mạng, cô bé lại bi | Thước phim | Cậu Vàng Review"}]
        self.assertEqual(bl.tim_ma_bai(rows, "Phần 1 - Bé gái 6 tuổi Lục Tiểu Mãn lạc vào game kinh dị"), "2")
        self.assertIsNone(bl.tim_ma_bai(rows, "Bài khác hẳn"))

    def test_ung_vien_cho_du_thoi_gian(self):
        fb = {"id": "fb1", "title": "T", "product": {"kind": "fb_ngan", "cha": "dai"}, "publish": {"dang": {"facebook": {"link": None}}}}
        chua_dang = {"id": "fb2", "product": {"kind": "fb_ngan"}, "publish": {"dang": {}}}
        st = {}
        self.assertEqual(bl.ung_vien([fb, chua_dang], st, 1000.0, lambda m: 15), [], "vừa thấy: chưa tới 15 phút")
        self.assertEqual(st["bai"]["fb1"]["thay_luc"], 1000.0)
        self.assertNotIn("fb2", st["bai"], "chưa đăng Facebook thì chưa tính")
        self.assertEqual([m["id"] for m, _ in bl.ung_vien([fb], st, 1000.0 + 15 * 60, lambda m: 15)], ["fb1"])
        st["bai"]["fb1"]["trang_thai"] = "da_bam"
        self.assertEqual(bl.ung_vien([fb], st, 1000.0 + 3600, lambda m: 15), [], "đã bấm: không bao giờ tự bình luận lại")


class XuLyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(bl, "FILE", Path(tmp.name) / "binh_luan_fb.json"),
                  mock.patch.object(dang, "danh_sach_dich", return_value=[PAGE]),
                  mock.patch.object(bl, "_tuy_chon", return_value={"fb_binh_luan": ["Xem full: {link}"], "fb_binh_luan_cho": 15})):
            p.start()
            self.addCleanup(p.stop)
        self.muc = {"id": "fb1", "title": "Phần 1 - Tên", "product": {"kind": "fb_ngan", "cha": "dai"},
                    "publish": {"dang": {"facebook": {"link": None}}, "muc_tieu": {"facebook": PAGE["id"]}}}

    def test_xong(self):
        x = {"trang_thai": "cho", "thay_luc": 0.0}
        with mock.patch.object(dang, "video_dai_cua_shorts", return_value={"da_dang": True, "link": "https://youtu.be/AAAAAAAAAAA"}), \
                mock.patch.object(bl, "_tim_ma_bai", return_value="123456789"), \
                mock.patch.object(bl, "binh_luan_tren_trang", return_value={"ket_qua": "xong", "nhat_ky": []}) as goi:
            bl._xu_ly(self.muc, x, 1000.0)
        self.assertEqual(goi.call_args[0][1:4], ("123456789", "Xem full: https://youtu.be/AAAAAAAAAAA", "AAAAAAAAAAA"))
        self.assertEqual((x["trang_thai"], x["ma_bai"]), ("xong", "123456789"))

    def test_chua_co_link_youtube_thi_cho(self):
        x = {"trang_thai": "cho", "thay_luc": 1.0}
        with mock.patch.object(dang, "video_dai_cua_shorts", return_value={"da_dang": True, "link": None}), mock.patch.object(bl, "binh_luan_tren_trang") as goi:
            bl._xu_ly(self.muc, x, 1000.0)
        goi.assert_not_called()
        self.assertEqual(x["trang_thai"], "cho")
        self.assertIn("chưa có link YouTube", x["loi"])
        with mock.patch.object(dang, "video_dai_cua_shorts", return_value={"da_dang": True, "link": None}):
            bl._xu_ly(self.muc, x, bl.HET_HAN + 10.0)
        self.assertEqual(x["trang_thai"], "loi", "quá hạn thì thôi, báo Cần chú ý")

    def test_page_khac_khong_phai_page_thi_bo_qua(self):
        x = {"trang_thai": "cho", "thay_luc": 0.0}
        with mock.patch.object(dang, "danh_sach_dich", return_value=[{**PAGE, "loai": "ca_nhan"}]):
            bl._xu_ly(self.muc, x, 1000.0)
        self.assertEqual(x["trang_thai"], "bo_qua")

    def test_dat_lai(self):
        bl._ghi({"bai": {"fb1": {"trang_thai": "da_bam", "thay_luc": 5.0}}})
        self.assertEqual(bl.dat_lai("fb1", True)["trang_thai"], "xong")
        self.assertEqual(bl.dat_lai("fb1", False)["trang_thai"], "cho")


if __name__ == "__main__":
    unittest.main()
