"""Đăng bài: upload video dài không bị cắt khi còn tiến triển, và cửa sổ của mỗi nền tảng được GIỮ LẠI giữa các việc (khi bật trình duyệt chung)."""

import os
import threading
import unittest
from unittest import mock

from backend.tu_dong_hoa.services import dang_trinh_duyet as dang


class DongHo:
    """Đồng hồ giả cho `time.time()`; `sleep` đẩy đồng hồ tới."""

    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t

    def ngu(self, giay):
        self.t += giay


class CuaSoTienDo:
    """Cửa sổ giả: `js(JS_TIEN_DO)` trả chữ ký do kịch bản quyết định theo thời gian."""

    def __init__(self, dong_ho, chu_ky):
        self.dong_ho, self.chu_ky = dong_ho, chu_ky
        self.khi_co_tien_do = None
        self.so_lan_goi_cb = 0

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == dang.JS_TIEN_DO:
            return self.chu_ky(self.dong_ho.t)
        return False


class GiaHanTest(unittest.TestCase):
    def setUp(self):
        self.dh = DongHo()
        for p in (mock.patch.object(dang.time, "time", self.dh), mock.patch.object(dang.time, "sleep", self.dh.ngu), mock.patch.object(dang, "BUOC_NGHI", 5)):
            p.start()
            self.addCleanup(p.stop)

    def chay(self, cs, danh_nghia, toi_da_giay=10 * 3600):
        """Bước đồng hồ 5 giây cho tới khi hết giờ; trả số giây đã chờ."""
        gh = dang._GiaHan(cs, danh_nghia)
        bat_dau = self.dh.t
        while not gh.het_gio():
            self.dh.ngu(5)
            if self.dh.t - bat_dau > toi_da_giay:
                break
        return self.dh.t - bat_dau

    def test_trang_khong_hien_tien_do_thi_het_gio_dung_han_danh_nghia(self):
        cs = CuaSoTienDo(self.dh, lambda t: "##")         # chữ ký luôn như nhau
        cho = self.chay(cs, 900)
        self.assertGreaterEqual(cho, 900)
        self.assertLess(cho, 900 + 10)                      # không gia hạn: kẹt như cũ

    def test_con_tien_trien_thi_cho_tiep_qua_han_danh_nghia(self):
        cs = CuaSoTienDo(self.dh, lambda t: f"{int((t - 1_000_000) // 30)}%#")   # đổi mỗi 30 giây, mãi mãi
        cho = self.chay(cs, 900, toi_da_giay=3 * 3600)
        self.assertGreaterEqual(cho, 3 * 3600 - 10)         # vẫn đang tải: không bị cắt ở 900 giây

    def test_dung_yen_qua_nguong_sau_khi_tien_trien_thi_het_gio(self):
        cs = CuaSoTienDo(self.dh, lambda t: f"{int((t - 1_000_000) // 30)}%#" if t - 1_000_000 < 2000 else "99%#")   # đổi tới giây 2000 rồi đứng yên
        cho = self.chay(cs, 900)
        self.assertGreater(cho, 2000)                       # đã gia hạn qua 900
        self.assertLess(cho, 2000 + dang.TAI_LEN_DUNG_YEN + 60)   # nhưng đứng yên quá ngưỡng thì dừng

    def test_tran_tuyet_doi_ke_ca_khi_con_tien_trien(self):
        cs = CuaSoTienDo(self.dh, lambda t: f"{int((t - 1_000_000) // 30)}%#")
        with mock.patch.object(dang, "TAI_LEN_TUYET_DOI", 2 * 3600):
            cho = self.chay(cs, 900)
        self.assertGreaterEqual(cho, 2 * 3600)
        self.assertLess(cho, 2 * 3600 + 30)

    def test_goi_callback_gia_han_dong_ho_canh_khi_thay_doi(self):
        cs = CuaSoTienDo(self.dh, lambda t: f"{int((t - 1_000_000) // 30)}%#")
        so = []
        cs.khi_co_tien_do = lambda: so.append(self.dh.t)
        self.chay(cs, 300, toi_da_giay=600)
        self.assertGreater(len(so), 5)

    def test_loi_hoi_tien_do_khong_lam_hong_viec_cho(self):
        class Hong:
            khi_co_tien_do = None

            def js(self, *a, **k):
                raise RuntimeError("trang chưa sẵn sàng")
        cho = self.chay(Hong(), 120)
        self.assertGreaterEqual(cho, 120)                   # coi như không có tiến độ: hết giờ như thường

    def test_cho_voi_tien_do_tra_ve_khi_dieu_kien_dung_va_gia_han_khi_chua(self):
        dh = self.dh

        class Cs(CuaSoTienDo):
            def js(self, bieu_thuc, timeout=20):
                if bieu_thuc == "XONG":
                    return dh.t - 1_000_000 > 2400            # điều kiện chỉ đúng sau 40 phút, lâu hơn hạn danh nghĩa 15 phút
                return super().js(bieu_thuc, timeout)
        cs = Cs(self.dh, lambda t: f"{int((t - 1_000_000) // 30)}%#")
        dang.NEN_TANG["youtube"]
        cs.nen_tang = "youtube"
        self.assertTrue(dang._CuaSo.cho(cs, "XONG", 900, "tải xong", tien_do=True))
        # không có tiến độ thì cũng chờ đúng 900 giây rồi báo lỗi như cũ
        self.dh.t = 1_000_000.0
        cs2 = Cs(self.dh, lambda t: "##")
        cs2.nen_tang = "youtube"
        with self.assertRaises(dang.DangLoi):
            dang._CuaSo.cho(cs2, "XONG", 900, "tải xong", tien_do=True)


class DongHoCanhTest(unittest.TestCase):
    def test_con_tien_trien_thi_canh_tiep_khong_dong(self):
        v, giu = {"han_canh_den": 1_000_100.0}, {"cs": mock.MagicMock()}
        with mock.patch.object(dang.time, "time", return_value=1_000_000.0), mock.patch.object(dang.threading, "Timer") as timer:
            dang._canh_het_gio(v, giu)
        giu["cs"].dong_cuong_buc.assert_not_called()
        self.assertEqual(timer.call_args.args[0], 100.0)       # canh tới đúng mốc gia hạn
        timer.return_value.start.assert_called_once()
        self.assertIs(giu["canh"], timer.return_value)          # để `finally` huỷ đúng đồng hồ mới nhất
        self.assertNotIn("dung", v)

    def test_het_han_gia_han_thi_dong_trinh_duyet(self):
        v, giu = {"han_canh_den": 999_000.0, "buoc": "Đang tải"}, {"cs": mock.MagicMock()}
        with mock.patch.object(dang.time, "time", return_value=1_000_000.0):
            dang._canh_het_gio(v, giu)
        giu["cs"].dong_cuong_buc.assert_called_once()
        self.assertEqual(v["dung"], "het_gio")

    def test_chua_tung_co_tien_trien_thi_dong_ngay_nhu_cu(self):
        v, giu = {}, {"cs": mock.MagicMock()}
        dang._canh_het_gio(v, giu)
        giu["cs"].dong_cuong_buc.assert_called_once()

    def test_nguoi_dung_da_bam_dung_thi_khong_canh_tiep(self):
        v, giu = {"han_canh_den": 9e12, "dung": "thu_cong"}, {"cs": mock.MagicMock()}
        with mock.patch.object(dang.threading, "Timer") as timer:
            dang._canh_het_gio(v, giu)
        timer.assert_not_called()


class CuaSoGia:
    """Thay `_CuaSo` cho `_CuaSoGiu`: đếm số lần mở / đóng, biết còn sống không."""

    ds: list = []

    def __init__(self, nen_tang, kich_thuoc="1280,900"):
        self.nen_tang, self.song, self.so_dat_lai, self.da_dong = nen_tang, True, 0, False
        self.khi_co_tien_do = lambda: None
        CuaSoGia.ds.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.da_dong = True
        self.song = False
        return False

    def con_song(self):
        return self.song

    def dat_lai(self):
        self.so_dat_lai += 1


class CuaSoGiuTest(unittest.TestCase):
    def setUp(self):
        CuaSoGia.ds = []
        dang._cua_so_giu.clear()
        dang._cua_so_cho_tai.clear()
        self.addCleanup(dang._cua_so_giu.clear)
        self.addCleanup(dang._cua_so_cho_tai.clear)
        self.p = mock.patch.object(dang, "_CuaSo", CuaSoGia)
        self.p.start()
        self.addCleanup(self.p.stop)

    def dung(self, nt="youtube", loi=None):
        with dang._CuaSoGiu(nt) as cs:
            if loi:
                raise loi

    def test_tat_trinh_duyet_chung_thi_mo_roi_dong_nhu_cu(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=False):
            with dang._CuaSoGiu("youtube") as cs:
                pass
        self.assertTrue(cs.da_dong)
        self.assertEqual(dang._cua_so_giu, {})

    def test_bat_trinh_duyet_chung_thi_giu_cua_so_va_dung_lai_cho_viec_sau(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung("tiktok")
            self.assertEqual(len(CuaSoGia.ds), 1)
            self.assertFalse(CuaSoGia.ds[0].da_dong)               # KHÔNG đóng
            self.assertIs(dang._cua_so_giu["tiktok"], CuaSoGia.ds[0])
            self.dung("tiktok")
            self.assertEqual(len(CuaSoGia.ds), 1, "việc thứ hai phải dùng lại đúng cửa sổ, không mở thêm")
            self.assertEqual(CuaSoGia.ds[0].so_dat_lai, 1)         # được đưa về trạng thái sạch trước khi dùng lại
            self.assertFalse(CuaSoGia.ds[0].da_dong)

    def test_youtube_giu_cua_so_sau_viec_nhung_viec_sau_mo_cua_so_moi(self):
        """Cửa sổ YouTube đã dùng chuyển kênh hỏng (đo ngoài đời): vẫn GIỮ sau việc để người dùng xem, nhưng việc kế tiếp phải mở cửa sổ MỚI."""
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung("youtube")
            self.assertFalse(CuaSoGia.ds[0].da_dong)               # vẫn ở lại sau khi xong việc
            self.assertIs(dang._cua_so_giu["youtube"], CuaSoGia.ds[0])
            self.dung("youtube")
        self.assertEqual(len(CuaSoGia.ds), 2, "việc thứ hai phải mở cửa sổ mới")
        self.assertEqual(CuaSoGia.ds[0].so_dat_lai, 0)             # cửa sổ cũ KHÔNG được đưa về trang trống để dùng lại
        self.assertTrue(CuaSoGia.ds[0].da_dong)                    # mà bị đóng
        self.assertFalse(CuaSoGia.ds[1].da_dong)
        self.assertIs(dang._cua_so_giu["youtube"], CuaSoGia.ds[1])  # cửa sổ mới lại được giữ cho người dùng xem

    def test_moi_nen_tang_mot_cua_so_rieng(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung("youtube")
            self.dung("facebook")
            self.dung("tiktok")
            self.dung("tiktok")                                    # TikTok dùng lại cửa sổ của nó
        self.assertEqual(sorted(dang._cua_so_giu), ["facebook", "tiktok", "youtube"])
        self.assertEqual(len(CuaSoGia.ds), 3)

    def test_facebook_giu_cua_so_sau_viec_nhung_viec_sau_mo_cua_so_moi(self):
        """21/11/2026: bài đăng trong cửa sổ Facebook đã đăng thật một bài thì lên không có tiêu đề hoặc không lên; cửa sổ mới thì đúng."""
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung("facebook")
            self.assertFalse(CuaSoGia.ds[0].da_dong)               # vẫn ở lại sau khi xong việc
            self.dung("facebook")
        self.assertEqual(len(CuaSoGia.ds), 2, "việc thứ hai phải mở cửa sổ mới")
        self.assertEqual(CuaSoGia.ds[0].so_dat_lai, 0)
        self.assertTrue(CuaSoGia.ds[0].da_dong)
        self.assertIs(dang._cua_so_giu["facebook"], CuaSoGia.ds[1])

    def test_loi_nghiep_vu_van_giu_cua_so_vi_van_dung_duoc(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            with self.assertRaises(dang.DangLoi):
                self.dung("tiktok", loi=dang.DangLoi("Không thấy nút"))
            with self.assertRaises(dang.DangChayThu):
                self.dung("tiktok", loi=dang.DangChayThu("Đã tới nút Đăng"))
        self.assertFalse(CuaSoGia.ds[0].da_dong)
        self.assertIs(dang._cua_so_giu["tiktok"], CuaSoGia.ds[0])

    def test_loi_ket_noi_hay_loi_la_thi_dong_cua_so_va_lan_sau_mo_lai(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            with self.assertRaises(ConnectionError):
                self.dung(loi=ConnectionError("đứt"))
            self.assertTrue(CuaSoGia.ds[0].da_dong)
            self.assertEqual(dang._cua_so_giu, {})
            self.dung()
        self.assertEqual(len(CuaSoGia.ds), 2)

    def test_cua_so_da_chet_giua_hai_viec_thi_dong_roi_mo_moi(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung()
            CuaSoGia.ds[0].song = False                            # người dùng đóng tay / bị đồng hồ canh giết
            self.dung()
        self.assertEqual(len(CuaSoGia.ds), 2)
        self.assertTrue(CuaSoGia.ds[0].da_dong)
        self.assertIs(dang._cua_so_giu["youtube"], CuaSoGia.ds[1])

    def test_dat_lai_loi_thi_bo_cua_so_cu_va_mo_moi(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung("facebook")
            CuaSoGia.ds[0].dat_lai = mock.Mock(side_effect=RuntimeError("treo"))
            self.dung("facebook")
        self.assertEqual(len(CuaSoGia.ds), 2)
        self.assertTrue(CuaSoGia.ds[0].da_dong)

    def test_xoa_callback_tien_do_khi_tra_cua_so(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
            self.dung()
        self.assertIsNone(CuaSoGia.ds[0].khi_co_tien_do)           # việc kế tiếp không nhận nhầm đồng hồ canh của việc trước

    def test_chay_viec_xong_thi_cua_so_o_lai(self):
        """Đường thật của `_chay_viec`: sau một việc đăng, cửa sổ nền tảng vẫn mở."""
        from tests.tu_dong_hoa.test_dang_trinh_duyet import HangDoiTest
        # dùng lại bộ dựng của HangDoiTest: xếp hàng một việc rồi chạy với bộ đăng giả
        kiem = HangDoiTest("test_dang_thanh_cong_ghi_dau_published_via_browser")
        kiem.setUp()
        try:
            viec = dang.xep_hang("m1", [kiem.dich["id"]])
            job = kiem.lay_viec()
            with mock.patch.dict(dang._DANG, {"youtube": lambda *a, **k: "https://youtu.be/xyz"}), \
                    mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True):
                dang._chay_viec(job)
            self.assertEqual(len(viec), 1)
            self.assertEqual(len(CuaSoGia.ds), 1)
            self.assertFalse(CuaSoGia.ds[0].da_dong)
            self.assertIn("youtube", dang._cua_so_giu)
        finally:
            kiem.doCleanups()


class CuaSoTai(CuaSoGia):
    """Cửa sổ giả có trang: `dang_tai` = trang báo đang tải lên (`YT_JS_DANG_TAI_LEN`), `dau` = chữ ký tiến độ (`JS_TIEN_DO`)."""

    def __init__(self, nen_tang, kich_thuoc="1280,900"):
        super().__init__(nen_tang, kich_thuoc)
        self.dang_tai, self.dau = False, "##"

    def js(self, bieu_thuc, timeout=20):
        if not self.song:
            raise RuntimeError("cửa sổ đã đóng")
        if bieu_thuc == dang.YT_JS_DANG_TAI_LEN:
            return self.dang_tai
        if bieu_thuc == dang.JS_TIEN_DO:
            return self.dau
        return None


class GiuDenKhiTaiXongTest(unittest.TestCase):
    """25/11/2026: YouTube cho bấm Đăng khi video còn đang tải lên và tải tiếp ngầm trong cửa sổ đó. Việc đăng kế tiếp từng ĐÓNG cửa sổ của việc
    trước (YouTube không dùng lại cửa sổ) nên video trước bị cắt giữa chừng. Nay việc sau mở cửa sổ MỚI, cửa sổ cũ chỉ đóng khi đã tải xong."""

    def setUp(self):
        CuaSoGia.ds = []
        dang._cua_so_giu.clear()
        dang._cua_so_cho_tai.clear()
        self.addCleanup(dang._cua_so_giu.clear)
        self.addCleanup(dang._cua_so_cho_tai.clear)
        self.dh = DongHo()
        for p in (mock.patch.object(dang, "_CuaSo", CuaSoTai), mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=True),
                  mock.patch.object(dang.time, "time", self.dh)):
            p.start()
            self.addCleanup(p.stop)

    def dang_bai(self, nt="youtube", bam_dang=True, loi=None):
        """Một việc đăng: mở cửa sổ, (bấm Đăng như `_dang_youtube_chay`), xong. Trả cửa sổ đã dùng."""
        with dang._CuaSoGiu(nt) as cs:
            if bam_dang:
                cs.cho_tai_xong = True
            if loi:
                raise loi
        return cs

    def test_hai_viec_lien_tiep_viec_sau_mo_cua_so_moi_va_khong_dong_cua_so_dang_tai(self):
        cs1 = self.dang_bai()
        cs1.dang_tai = True                                        # YouTube còn đang tải video thứ nhất lên ngầm
        self.dh.ngu(5)
        cs2 = self.dang_bai()
        self.assertIsNot(cs1, cs2, "việc thứ hai phải mở cửa sổ mới")
        self.assertFalse(cs1.da_dong, "cửa sổ đang tải video trước lên KHÔNG được đóng")
        self.assertEqual(cs1.so_dat_lai, 0, "cũng không được đưa về trang trống (điều hướng đi là cắt lần tải lên)")
        self.assertEqual(dang._cua_so_cho_tai["youtube"], [cs1, cs2])
        self.assertNotIn("youtube", dang._cua_so_giu)              # cửa sổ đã bấm Đăng không vào ô "giữ để xem" (việc sau sẽ đóng ô đó)

    def test_tai_xong_thi_viec_sau_moi_dong_cua_so_cu(self):
        cs1 = self.dang_bai()
        cs1.dang_tai, cs1.dau = True, "45%##"
        self.dh.ngu(60)
        self.dang_bai()
        self.assertFalse(cs1.da_dong)
        cs1.dang_tai, cs1.dau = False, "100%##"                    # tải xong: không còn báo đang tải, chữ ký đứng yên từ đây
        self.dh.ngu(60)
        self.dang_bai()
        self.assertFalse(cs1.da_dong, "chữ ký vừa đổi: chưa chắc đã xong, giữ thêm")
        self.dh.ngu(dang.TAI_LEN_DUNG_YEN + 1)
        self.dang_bai()
        self.assertTrue(cs1.da_dong, "đứng yên quá TAI_LEN_DUNG_YEN và trang không báo đang tải: đóng")
        self.assertNotIn(cs1, dang._cua_so_cho_tai["youtube"])

    def test_trang_khong_bao_dang_tai_nhung_tien_do_con_doi_thi_van_giu(self):
        """Chữ của Studio khi tải ngầm chưa kiểm ngoài đời: dấu hiệu dự phòng là phần trăm / thanh tiến độ còn đổi."""
        cs1 = self.dang_bai()
        for i in range(1, 6):
            self.dh.ngu(dang.TAI_LEN_DUNG_YEN + 1)
            cs1.dau = f"{i * 10}%##"
            self.dang_bai()
            self.assertFalse(cs1.da_dong, f"lần {i}: tiến độ còn đổi thì phải giữ")

    def test_cua_so_bi_dong_tay_thi_bo_khoi_danh_sach(self):
        cs1 = self.dang_bai()
        cs1.song = False                                           # người dùng đóng, hoặc trình duyệt chung tắt để đăng nhập kiểu thường
        self.dang_bai()
        self.assertNotIn(cs1, dang._cua_so_cho_tai["youtube"])

    def test_qua_tran_tuyet_doi_thi_dong_du_trang_van_bao_dang_tai(self):
        cs1 = self.dang_bai()
        cs1.dang_tai = True
        self.dh.ngu(dang.TAI_LEN_TUYET_DOI + 1)
        self.dang_bai()
        self.assertTrue(cs1.da_dong)

    def test_loi_la_sau_khi_bam_dang_van_khong_dong_cua_so_con_song(self):
        """Trước đây lỗi kết nối / lỗi lạ thì đóng cửa sổ ngay; sau khi đã bấm Đăng thì việc đó có thể cắt lần tải lên."""
        with self.assertRaises(ConnectionError):
            self.dang_bai(loi=ConnectionError("đứt khi chờ hộp thoại xác nhận"))
        cs1 = CuaSoGia.ds[0]
        self.assertFalse(cs1.da_dong)
        self.assertEqual(dang._cua_so_cho_tai["youtube"], [cs1])

    def test_chua_bam_dang_thi_nhu_cu_viec_sau_dong_cua_so(self):
        """Chạy thử, lỗi trước nút Đăng, lấy tên và logo: chưa có video nào cần giữ, cửa sổ chỉ ở lại để xem rồi bị đóng như cũ."""
        cs1 = self.dang_bai(bam_dang=False)
        self.assertIs(dang._cua_so_giu["youtube"], cs1)
        self.dang_bai(bam_dang=False)
        self.assertTrue(cs1.da_dong)

    def test_chi_rieng_youtube(self):
        """Facebook không đổi: cửa sổ cũ vẫn bị đóng khi việc sau bắt đầu (bộ đăng Facebook đã chờ đăng xong trước khi trả)."""
        cs1 = self.dang_bai("facebook")
        self.assertIs(dang._cua_so_giu["facebook"], cs1)
        self.dang_bai("facebook")
        self.assertTrue(cs1.da_dong)
        self.assertEqual(dang._cua_so_cho_tai, {})

    def test_tat_trinh_duyet_chung_thi_mo_roi_dong_nhu_cu(self):
        with mock.patch.object(dang.trinh_duyet_chung, "bat", return_value=False):
            cs1 = self.dang_bai()
        self.assertTrue(cs1.da_dong)
        self.assertEqual(dang._cua_so_cho_tai, {})

    def test_chay_viec_that_hai_lan_lien_tiep(self):
        """Đường thật của `_chay_viec` với bộ đăng YouTube giả bấm Đăng rồi trả link trong lúc video còn tải lên."""
        from tests.tu_dong_hoa.test_dang_trinh_duyet import HangDoiTest
        kiem = HangDoiTest("test_dang_thanh_cong_ghi_dau_published_via_browser")
        kiem.setUp()
        try:
            def bam_dang(cs, *a, **k):
                cs.cho_tai_xong = True
                cs.dang_tai = True
                return "https://youtu.be/xyz"
            with mock.patch.dict(dang._DANG, {"youtube": bam_dang}):
                dang.xep_hang("m1", [kiem.dich["id"]])
                dang._chay_viec(kiem.lay_viec())
                dang.xep_hang("m1", [kiem.dich["id"]], force=True)    # video thứ hai (cùng mục giả cho gọn)
                dang._chay_viec(kiem.lay_viec())
            self.assertEqual([v["trang_thai"] for v in dang._viec], ["done", "done"])
            self.assertEqual(len(CuaSoGia.ds), 2)
            self.assertFalse(CuaSoGia.ds[0].da_dong, "video thứ nhất còn đang tải lên: cửa sổ của nó phải còn mở")
        finally:
            kiem.doCleanups()


class JsDangTaiLenTest(unittest.TestCase):
    """Chạy NGUYÊN VĂN `YT_JS_DANG_TAI_LEN` bằng Node trên trang giả chỉ có chữ."""

    TRANG = r"""
globalThis.document = {body: {innerText: process.argv[3]}};
console.log(JSON.stringify(eval(require('fs').readFileSync(process.argv[2], 'utf8'))));
"""

    def node(self, chu):
        import json, shutil, subprocess, tempfile
        from pathlib import Path
        node = shutil.which("node")
        if not node:
            self.skipTest("không có Node")
        with tempfile.TemporaryDirectory() as d:
            trang, js = Path(d) / "trang.js", Path(d) / "bt.js"
            trang.write_text(self.TRANG, encoding="utf-8")
            js.write_text(dang.YT_JS_DANG_TAI_LEN, encoding="utf-8")
            p = subprocess.run([node, str(trang), str(js), chu], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_dang_tai(self):
        import unicodedata
        for chu in ("Đang tải lên 45%\nCòn 3 phút", "Uploading 12% ... 5 minutes left", "Đã tải lên 45%", "Uploaded 7.5 %",
                    "Your video is still uploading. Please keep this page open until it's done.",
                    unicodedata.normalize("NFD", "Video vẫn đang tải lên, hãy giữ trang này mở")):
            self.assertTrue(self.node(chu), chu)

    def test_khong_dang_tai(self):
        for chu in ("Tải video lên", "Đã tải lên xong\nĐang xử lý video HD", "Đã tải lên 100%", "Upload complete ... Processing will begin shortly",
                    "Checks complete. No issues found.", "Nội dung của kênh\nVideo  Shorts  Sự kiện trực tiếp", ""):
            self.assertFalse(self.node(chu), chu)


class DiDenKhiTrangDangDoTest(unittest.TestCase):
    """Trang dở (hộp thoại tải lên của YouTube) hỏi "Rời khỏi trang?" làm lệnh điều hướng treo."""

    class Cdp:
        def __init__(self, treo_lan_dau=True):
            self.lenh, self.treo = [], treo_lan_dau

        def call(self, method, params=None, session=None, timeout=30):
            self.lenh.append(method)
            if method == "Page.navigate" and self.treo:
                self.treo = False
                raise RuntimeError("Trình duyệt không trả lời (Page.navigate)")
            return {}

    def test_dong_y_hop_thoai_roi_dieu_huong_lai(self):
        cs = dang._CuaSo.__new__(dang._CuaSo)
        cs.cdp, cs.sid, cs.nen_tang = self.Cdp(), "S1", "youtube"
        cs.di_den("https://studio.youtube.com/")
        self.assertEqual(cs.cdp.lenh, ["Page.navigate", "Page.handleJavaScriptDialog", "Page.navigate"])

    def test_dieu_huong_binh_thuong_thi_khong_dong_gi_them(self):
        cs = dang._CuaSo.__new__(dang._CuaSo)
        cs.cdp, cs.sid, cs.nen_tang = self.Cdp(treo_lan_dau=False), "S1", "youtube"
        cs.di_den("https://studio.youtube.com/")
        self.assertEqual(cs.cdp.lenh, ["Page.navigate"])

    def test_van_loi_sau_3_lan_thi_nem_loi(self):
        class Hong:
            def call(self, *a, **k):
                raise RuntimeError("chết")
        cs = dang._CuaSo.__new__(dang._CuaSo)
        cs.cdp, cs.sid, cs.nen_tang = Hong(), "S1", "youtube"
        with self.assertRaises(RuntimeError):
            cs.di_den("https://x/")

    def test_con_song_va_dat_lai(self):
        cs = dang._CuaSo.__new__(dang._CuaSo)
        cs.cdp, cs.sid, cs.nen_tang, cs.khi_co_tien_do = self.Cdp(treo_lan_dau=False), "S1", "youtube", lambda: None
        cs.proc = mock.Mock(poll=lambda: None)
        with mock.patch.object(dang._CuaSo, "js", return_value=1):
            self.assertTrue(cs.con_song())
        with mock.patch.object(dang._CuaSo, "js", side_effect=RuntimeError("x")):
            self.assertFalse(cs.con_song())
        cs.proc = mock.Mock(poll=lambda: 0)
        self.assertFalse(cs.con_song())
        cs.dat_lai()
        self.assertIsNone(cs.khi_co_tien_do)
        self.assertIn("Page.navigate", cs.cdp.lenh)


if __name__ == "__main__":
    unittest.main()
