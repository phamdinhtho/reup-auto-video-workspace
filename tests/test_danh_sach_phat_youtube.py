"""Danh sách phát YouTube theo series (đợt 2): bước chọn/tạo danh sách phát ở trang Chi tiết (cửa sổ giả mô phỏng hộp `ytcp-playlist-dialog`) và việc nối vào
`_chay_viec`. Bộ chọn trong code CHƯA dò trên YouTube Studio thật, nên test này kiểm LUỒNG (thứ tự thao tác, không chặn việc đăng, chạy thử không tạo), không kiểm DOM thật."""

import json
import re
import unittest
from pathlib import Path
from unittest import mock

from backend.services.tu_dong_hoa import dang_trinh_duyet as dang
from tests import test_dang_trinh_duyet as td      # chỉ mượn cửa sổ giả và nền của hàng đợi; không import trực tiếp lớp TestCase (unittest sẽ chạy lặp)

CuaSoGia, LINK = td.CuaSoGia, td.LINK


class CuaSoDsPhat(CuaSoGia):
    """CuaSoGia + hộp danh sách phát mô phỏng: `ds` = {tên: đã tick}. Các biểu tượng JS của hộp nhận ra bằng chính hằng số trong module."""

    def __init__(self, ds=None, khong_co_muc=False, khong_nut_moi=False, tu_chon_khi_tao=True, **kw):
        super().__init__(**kw)
        self.ds = dict(ds or {})
        self.mo, self.khong_co_muc, self.khong_nut_moi, self.tu_chon_khi_tao = False, khong_co_muc, khong_nut_moi, tu_chon_khi_tao
        self.da_bam_moi, self.ten_go = False, None

    def js(self, bieu_thuc, timeout=20):
        if "const hop=" not in bieu_thuc:
            return super().js(bieu_thuc, timeout)
        if bieu_thuc == dang.YT_DS_JS_MO:
            if self.khong_co_muc:
                return "khong_thay_muc"
            self.mo = True
            self.nhat_ky.append(("ds", "mo"))
            return "ok"
        if bieu_thuc == dang.YT_DS_JS_HIEN:
            return self.mo
        if bieu_thuc == dang.YT_DS_JS_NUT_MOI:
            self.nhat_ky.append(("ds", "nut_moi"))
            self.da_bam_moi = not self.khong_nut_moi
            return self.da_bam_moi
        if bieu_thuc == dang.YT_DS_JS_MUC_MOI:
            return True
        if bieu_thuc == dang.YT_DS_JS_TAO:
            self.nhat_ky.append(("ds", "tao", self.ten_go))
            self.ds[self.ten_go] = self.tu_chon_khi_tao
            return True
        if bieu_thuc == dang.YT_DS_JS_HUY_TAO:
            self.nhat_ky.append(("ds", "huy_tao"))
            return True
        if bieu_thuc == dang.YT_DS_JS_XONG:
            self.nhat_ky.append(("ds", "xong"))
            self.mo = False
            return True
        m = re.search(r"norm\((\".*?\")\);", bieu_thuc)       # `_yt_ds_js_dong`: tên danh sách phát cần tìm
        if m:
            ten = json.loads(m.group(1)).strip().lower()
            khop = next((t for t in self.ds if t.strip().lower() == ten), None)
            if khop is None:
                return "khong_co"
            if "if(!tick())bam(o);" in bieu_thuc and not self.ds[khop]:
                self.ds[khop] = True
                self.nhat_ky.append(("ds", "chon", khop))
            return "da_chon" if self.ds[khop] else "chua_chon"
        raise AssertionError("biểu thức hộp danh sách phát lạ: " + bieu_thuc[-120:])

    def nhap(self, bo_chon, chu, mo_ta):
        super().nhap(bo_chon, chu, mo_ta)
        if bo_chon == dang.YT_DS_O_TEN:
            self.ten_go = chu


class DangYoutubeDsPhatTest(unittest.TestCase):
    dich = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "Kênh", "url": LINK}

    def chay(self, cs, ds, chay_thu=False):
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0):
            link = dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, chay_thu, False, None, ds)
        return link, buoc

    @staticmethod
    def ds_mau(ten="Hành trình X"):
        return {"ten": ten, "chuoi_id": "c1", "ket_qua": None}

    def ops(self, cs):
        return [o[1:] for o in cs.nhat_ky if o[0] == "ds"]

    def test_danh_sach_phat_co_san_thi_chon_khong_tao(self):
        cs = CuaSoDsPhat({"Hành trình X": False}, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        link, buoc = self.chay(cs, ds)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertEqual(ds["ket_qua"], "co")
        self.assertEqual(self.ops(cs), [("mo",), ("chon", "Hành trình X"), ("xong",)])          # không tạo gì, đóng hộp ở cuối
        self.assertTrue(cs.ds["Hành trình X"])
        self.assertLess(cs.nhat_ky.index(("ds", "mo")), cs.nhat_ky.index(("bam", "#next-button")))   # xong ở trang Chi tiết trước khi bấm Tiếp
        self.assertFalse([b for b in buoc if b.startswith("Lưu ý")])

    def test_da_tick_san_thi_khong_bam_them(self):
        cs = CuaSoDsPhat({"Hành trình X": True}, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        self.chay(cs, ds)
        self.assertEqual(ds["ket_qua"], "co")
        self.assertNotIn(("ds", "chon", "Hành trình X"), cs.nhat_ky)

    def test_so_khop_ten_khong_phan_biet_hoa_thuong_va_khoang_trang(self):
        cs = CuaSoDsPhat({"hành trình x": False}, next_truoc_khi_thay=3)
        ds = self.ds_mau("  Hành Trình X ")
        self.chay(cs, ds)
        self.assertEqual(ds["ket_qua"], "co")
        self.assertNotIn("tao", [o[1] for o in cs.nhat_ky if o[0] == "ds"])

    def test_chua_co_thi_tao_moi_dien_ten_va_chon(self):
        cs = CuaSoDsPhat({"Series khác": False}, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        link, _ = self.chay(cs, ds)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertEqual(ds["ket_qua"], "moi")
        self.assertEqual(self.ops(cs), [("mo",), ("nut_moi",), ("tao", "Hành trình X"), ("xong",)])
        self.assertIn(("nhap", dang.YT_DS_O_TEN, "Hành trình X"), cs.nhat_ky)
        self.assertTrue(cs.ds["Hành trình X"])
        self.assertFalse(cs.ds["Series khác"])                                                    # không đụng danh sách phát khác

    def test_tao_xong_ma_youtube_chua_tick_thi_tu_tick(self):
        cs = CuaSoDsPhat({}, next_truoc_khi_thay=3, tu_chon_khi_tao=False)
        ds = self.ds_mau()
        self.chay(cs, ds)
        self.assertEqual(ds["ket_qua"], "moi")
        self.assertIn(("ds", "chon", "Hành trình X"), cs.nhat_ky)
        self.assertTrue(cs.ds["Hành trình X"])

    def test_chay_thu_chua_co_thi_khong_tao(self):
        cs = CuaSoDsPhat({}, next_truoc_khi_thay=0)
        ds = self.ds_mau()
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, True, False, None, ds)
        self.assertEqual(ds["ket_qua"], "se_tao")
        self.assertEqual(self.ops(cs), [("mo",), ("nut_moi",), ("huy_tao",), ("xong",)])         # tới ô tên rồi huỷ: KHÔNG có "tao"
        self.assertEqual(cs.ds, {})
        self.assertTrue([b for b in buoc if "CHƯA tạo" in b])

    def test_chay_thu_co_san_thi_van_chon_nhu_that(self):
        cs = CuaSoDsPhat({"Hành trình X": False}, next_truoc_khi_thay=0)
        ds = self.ds_mau()
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True, False, None, ds)
        self.assertEqual(ds["ket_qua"], "co")

    def test_khong_thay_muc_danh_sach_phat_thi_ghi_luu_y_va_van_dang(self):
        cs = CuaSoDsPhat({}, khong_co_muc=True, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        link, buoc = self.chay(cs, ds)
        self.assertEqual(link, "https://youtu.be/abc123")                                       # danh sách phát là phần phụ: bài vẫn lên
        self.assertIsNone(ds["ket_qua"])
        luu_y = [b for b in buoc if b.startswith("Lưu ý")]
        self.assertEqual(len(luu_y), 1)
        self.assertIn("Hành trình X", luu_y[0])

    def test_loi_giua_chung_thi_van_dong_hop_va_van_dang(self):
        cs = CuaSoDsPhat({}, khong_nut_moi=True, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        link, buoc = self.chay(cs, ds)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertIsNone(ds["ket_qua"])
        self.assertFalse(cs.mo)                                                                  # hộp không bị bỏ mở làm lớp phủ chặn bước Tiếp
        self.assertTrue([b for b in buoc if b.startswith("Lưu ý")])

    def test_khong_truyen_danh_sach_phat_thi_khong_dung_den_hop(self):
        cs = CuaSoDsPhat({"Hành trình X": False}, next_truoc_khi_thay=3)
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        self.assertEqual(self.ops(cs), [])

    def test_bo_chon_mac_dinh_tat_va_co_chu_du_phong_tieng_viet_va_anh(self):
        self.assertFalse(dang.YT_DS_PHAT_BAT)                                                   # CHƯA dò thật: tắt cho tới khi bật bằng DANH_SACH_PHAT_YOUTUBE=1
        for chu in ("danh sách phát mới", "new playlist"):
            self.assertIn(chu, dang.YT_DS_JS_NUT_MOI)
        self.assertIn("xong", dang.YT_DS_JS_XONG)
        self.assertIn("done", dang.YT_DS_JS_XONG)
        self.assertIn("ytcp-playlist-dialog", dang.YT_DS_JS_HIEN)


class DsPhatChayViecTest(unittest.TestCase):
    """`_chay_viec` quyết định có truyền `danh_sach_phat` cho bộ đăng YouTube không, và nhớ kết quả vào cơ sở dữ liệu sau khi đăng thành công."""
    setUp = td.HangDoiTest.setUp
    don_hang_doi = staticmethod(td.HangDoiTest.don_hang_doi)
    ghi_dau = td.HangDoiTest.ghi_dau
    lay_viec = td.HangDoiTest.lay_viec

    def chay(self, bat=True, tra_cd=None, loi_tra=None, ket_qua="moi", hong=False):
        """Xếp một việc YouTube rồi chạy với bộ đăng giả; trả (kwargs bộ đăng nhận được, mock ghi_ds_phat, mock ten_danh_sach_phat)."""
        dang.xep_hang("m1", [self.dich["id"]])
        job = self.lay_viec()
        goi = []

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai, **kw):
            goi.append(kw)
            if "danh_sach_phat" in kw:
                kw["danh_sach_phat"]["ket_qua"] = ket_qua
            if hong:
                raise dang.DangLoi("YouTube từ chối")
            return "https://youtu.be/xyz"

        ten = mock.Mock(side_effect=loi_tra) if loi_tra else mock.Mock(return_value=tra_cd)
        ghi = mock.Mock()
        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"), mock.patch.object(dang, "YT_DS_PHAT_BAT", bat), \
                mock.patch.object(dang.chuoi_phan, "ten_danh_sach_phat", ten), mock.patch.object(dang.chuoi_phan, "ghi_ds_phat", ghi):
            dang._chay_viec(job)
        return goi, ghi, ten, job

    def test_bat_va_thuoc_series_thi_truyen_ten_va_nho_ket_qua(self):
        goi, ghi, ten, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"})
        self.assertEqual(goi[0]["danh_sach_phat"]["ten"], "Hành trình X")
        ghi.assert_called_once_with("c1", self.dich["id"], "Hành trình X")
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_tat_mac_dinh_thi_khong_hoi_series_va_khong_truyen(self):
        goi, ghi, ten, _ = self.chay(bat=False, tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"})
        self.assertEqual(goi, [{}])
        ten.assert_not_called()
        ghi.assert_not_called()

    def test_khong_thuoc_series_thi_khong_truyen(self):
        goi, ghi, _, _ = self.chay(tra_cd=None)
        self.assertEqual(goi, [{}])
        ghi.assert_not_called()

    def test_bang_series_loi_thi_van_dang_binh_thuong(self):
        goi, ghi, _, job = self.chay(loi_tra=RuntimeError("DB hỏng"))
        self.assertEqual(goi, [{}])
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_dang_loi_thi_khong_ghi_nho(self):
        _, ghi, _, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, hong=True)
        ghi.assert_not_called()
        self.assertEqual(job["viec"]["trang_thai"], "error")

    def test_khong_lam_duoc_danh_sach_phat_thi_khong_ghi_nho(self):
        _, ghi, _, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua=None)
        ghi.assert_not_called()
        self.assertEqual(job["viec"]["trang_thai"], "done")                                     # bài vẫn đăng


if __name__ == "__main__":
    unittest.main()
