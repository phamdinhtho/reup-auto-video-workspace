"""Danh sách phát YouTube theo series (đợt 2): bước chọn/tạo danh sách phát ở trang Chi tiết (cửa sổ giả mô phỏng hộp `ytcp-playlist-dialog`) và việc nối vào
`_chay_viec`. Cửa sổ giả mô phỏng cấu trúc đã dò thật trên YouTube Studio ngày 11/11/2026 (hộp tạo riêng, nút Tạo tắt tới khi gõ tên, không có nút Huỷ), nên test này kiểm LUỒNG
(thứ tự thao tác, không chặn việc đăng, chạy thử không tạo), không kiểm DOM thật; nhánh bấm Tạo và dòng danh sách phát có sẵn chưa thử thật."""

import json
import re
import unittest
from pathlib import Path
from unittest import mock

from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from tests.tu_dong_hoa import test_dang_trinh_duyet as td      # chỉ mượn cửa sổ giả và nền của hàng đợi; không import trực tiếp lớp TestCase (unittest sẽ chạy lặp)

CuaSoGia, LINK = td.CuaSoGia, td.LINK


class CuaSoDsPhat(CuaSoGia):
    """CuaSoGia + hộp danh sách phát mô phỏng: `ds` = {tên: đã tick}. Các biểu tượng JS của hộp nhận ra bằng chính hằng số trong module."""

    def __init__(self, ds=None, khong_co_muc=False, khong_nut_moi=False, tu_chon_khi_tao=True, nut_tao_khong_bat=False, tai_sau=0, an_den_khi_tim=(), **kw):
        super().__init__(**kw)
        self.ds = dict(ds or {})
        # Như YouTube thật (dò 27/11/2026): hộp hiện TRƯỚC, danh sách tải SAU (`tai_sau` lần hỏi số dòng đầu còn 0 dòng); danh sách dài chỉ vẽ các dòng đang thấy
        # (`an_den_khi_tim`: tên chỉ hiện sau khi gõ vào ô tìm của hộp)
        self.tai_con, self.an = tai_sau, set(an_den_khi_tim)
        self.tim = None
        self.da_tim = False                                  # đã gõ vào ô tìm trong lần mở hộp này: như YouTube thật (dò 29/11/2026), nút "Danh sách phát mới" không mở menu nữa
        self.mo, self.khong_co_muc, self.khong_nut_moi, self.tu_chon_khi_tao = False, khong_co_muc, khong_nut_moi, tu_chon_khi_tao
        self.da_bam_moi, self.ten_go = False, None
        self.tao_mo = False                                  # hộp thoại TẠO danh sách phát (ytcp-playlist-creation-dialog) đang mở
        self.nut_tao_khong_bat = nut_tao_khong_bat

    def cho(self, bieu_thuc, timeout, mo_ta, tien_do=False):
        if bieu_thuc == dang.YT_DS_JS_TAO_SAN_SANG and (self.nut_tao_khong_bat or not (self.tao_mo and self.ten_go)):
            raise dang.DangLoi(f"Hết thời gian chờ {mo_ta}.")   # như `_CuaSo.cho` khi biểu thức không bao giờ có giá trị
        return super().cho(bieu_thuc, timeout, mo_ta, tien_do)

    escape_dong_duoc = True                                   # False: như YouTube thật, Escape không đóng hộp tạo; phải dùng nút đóng hoặc close()
    nut_dong_dong_duoc = True

    def phim(self, ten):
        if ten == "Escape" and self.tao_mo and self.escape_dong_duoc:
            self.tao_mo = False
            self.nhat_ky.append(("ds", "dong_tao"))

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == dang.YT_DS_JS_CO_O_TEN:             # ô tên chỉ có khi hộp thoại tạo đã mở (sau khi chọn mục menu "Danh sách phát mới")
            return self.tao_mo
        if "const hop=" not in bieu_thuc:
            return super().js(bieu_thuc, timeout)
        if bieu_thuc == dang.YT_DS_JS_MO:
            if self.khong_co_muc:
                return "khong_thay_muc"
            self.mo, self.da_tim, self.tim = True, False, None   # mở lại hộp: ô tìm trống, nút tạo dùng lại được
            self.nhat_ky.append(("ds", "mo"))
            return "ok"
        if bieu_thuc == dang.YT_DS_JS_HIEN:
            return self.mo
        if bieu_thuc == dang.YT_DS_JS_SO_DONG:
            if not self.mo:
                return -1
            if self.tai_con > 0:
                self.tai_con -= 1
                return 0
            return len([t for t in self.ds if t not in self.an or self.tim == t])
        if bieu_thuc == dang.YT_DS_JS_NUT_MOI:
            self.nhat_ky.append(("ds", "nut_moi"))
            self.da_bam_moi = not self.khong_nut_moi
            return self.da_bam_moi
        if bieu_thuc == dang.YT_DS_JS_MUC_MOI:
            if self.da_tim:
                return False                                 # menu không mở (đã gõ ô tìm trong lần mở hộp này)
            self.tao_mo = True                               # chọn "Danh sách phát mới" ở menu mở hộp thoại tạo
            return True
        if bieu_thuc == dang.YT_DS_JS_HOP_TAO_MO:
            return self.tao_mo
        if bieu_thuc == dang.YT_DS_JS_DONG_TAO_NUT:
            if self.tao_mo and self.nut_dong_dong_duoc:
                self.tao_mo = False
                self.nhat_ky.append(("ds", "dong_tao_bang_nut"))
                return True
            return False
        if bieu_thuc == dang.YT_DS_JS_DONG_TAO_HAM:
            if self.tao_mo:
                self.tao_mo = False
                self.nhat_ky.append(("ds", "dong_tao_bang_close"))
                return True
            return False
        if bieu_thuc == dang.YT_DS_JS_TAO_SAN_SANG:         # nút Tạo chỉ bật sau khi ô tên có chữ
            return bool(self.tao_mo and self.ten_go and not self.nut_tao_khong_bat)
        if bieu_thuc == dang.YT_DS_JS_TAO:
            if not (self.tao_mo and self.ten_go):
                return False
            self.nhat_ky.append(("ds", "tao", self.ten_go))
            self.ds[self.ten_go] = self.tu_chon_khi_tao
            self.tao_mo = False                              # tạo xong thì hộp tạo tự đóng
            return True
        if bieu_thuc == dang.YT_DS_JS_XONG:
            self.nhat_ky.append(("ds", "xong"))
            self.mo = False
            return True
        m = re.search(r"norm\((\".*?\")\);", bieu_thuc)       # `_yt_ds_js_dong`: tên danh sách phát cần tìm
        if m:
            ten = json.loads(m.group(1)).strip().lower()
            if self.tai_con > 0:
                return "khong_co"                            # danh sách chưa tải: chưa có dòng nào
            khop = next((t for t in self.ds if t.strip().lower() == ten and (t not in self.an or self.tim == t)), None)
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
        if bo_chon == dang.YT_DS_O_TIM:
            self.tim, self.da_tim = chu, True


class DangYoutubeDsPhatTest(unittest.TestCase):
    dich = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "Kênh", "url": LINK}

    def chay(self, cs, ds, chay_thu=False, tai_cho=0):
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), mock.patch.object(dang, "YT_DS_TAO_CHO", 0), mock.patch.object(dang, "YT_DS_TAI_CHO", tai_cho), \
                mock.patch.object(dang, "YT_DS_SAU_TAO_CHO", 0):
            link = dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, chay_thu, False, None, ds)
        return link, buoc

    def test_danh_sach_tai_cham_thi_cho_roi_chon_khong_tao_trung(self):
        """Lỗi thật 27/11/2026: hộp hiện trước, danh sách tải sau vài giây; bản cũ đọc ngay, tưởng chưa có và tạo thêm một danh sách cùng tên."""
        cs = CuaSoDsPhat({"Hành trình X": False}, next_truoc_khi_thay=3, tai_sau=4)
        ds = self.ds_mau()
        self.chay(cs, ds, tai_cho=5)
        self.assertEqual(ds["ket_qua"], "co")
        self.assertNotIn("tao", [o[1] for o in cs.nhat_ky if o[0] == "ds"])
        self.assertTrue(cs.ds["Hành trình X"])

    def test_danh_sach_dai_thi_loc_bang_o_tim(self):
        khac = {f"Danh sách {i}": False for i in range(12)}
        cs = CuaSoDsPhat({**khac, "Hành trình X": False}, next_truoc_khi_thay=3, an_den_khi_tim={"Hành trình X"})
        ds = self.ds_mau()
        self.chay(cs, ds)
        self.assertEqual(ds["ket_qua"], "co")
        self.assertIn(("nhap", dang.YT_DS_O_TIM, "Hành trình X"), cs.nhat_ky)
        self.assertNotIn("tao", [o[1] for o in cs.nhat_ky if o[0] == "ds"])

    def test_da_tao_tu_truoc_ma_khong_thay_thi_khong_tao_lai(self):
        cs = CuaSoDsPhat({}, next_truoc_khi_thay=3)
        ds = {**self.ds_mau(), "da_tao": True}
        link, buoc = self.chay(cs, ds)
        self.assertEqual(link, "https://youtu.be/abc123", "không bao giờ chặn việc đăng")
        self.assertIsNone(ds["ket_qua"])
        self.assertNotIn("tao", [o[1] for o in cs.nhat_ky if o[0] == "ds"])
        self.assertTrue([b for b in buoc if b.startswith("Lưu ý") and "khỏi trùng" in b])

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

    def test_danh_sach_dai_chua_co_thi_mo_lai_hop_roi_moi_tao(self):
        """Lỗi thật 28/11/2026 "không thấy ô nhập tên danh sách phát mới", dò lại 29/11/2026: kênh ≥ `YT_DS_DONG_LOC` danh sách phát thì tên chưa có được tìm bằng ô tìm
        của hộp, và sau đó nút "Danh sách phát mới" không mở menu nữa. Phải đóng hộp, mở lại (ô tìm trống) rồi mới tạo."""
        khac = {f"Danh sách {i}": False for i in range(12)}
        cs = CuaSoDsPhat(khac, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        self.chay(cs, ds)
        self.assertEqual(ds["ket_qua"], "moi")
        self.assertIn(("nhap", dang.YT_DS_O_TIM, "Hành trình X"), cs.nhat_ky)
        self.assertEqual(self.ops(cs), [("mo",), ("xong",), ("mo",), ("nut_moi",), ("tao", "Hành trình X"), ("xong",)])
        self.assertTrue(cs.ds["Hành trình X"])
        self.assertNotIn("loi", ds)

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
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), mock.patch.object(dang, "YT_DS_TAO_CHO", 0), mock.patch.object(dang, "YT_DS_TAI_CHO", 0), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, True, False, None, ds)
        self.assertEqual(ds["ket_qua"], "se_tao")
        self.assertEqual(self.ops(cs), [("mo",), ("nut_moi",), ("dong_tao",), ("xong",)])        # gõ tên, thấy nút Tạo bật, đóng hộp tạo bằng Escape: KHÔNG có "tao"
        self.assertEqual(cs.ds, {})
        self.assertFalse(cs.tao_mo)
        self.assertTrue([b for b in buoc if "CHƯA tạo" in b])

    def test_escape_khong_dong_duoc_thi_thu_nut_dong_roi_close(self):
        class EscapeKhongDong(CuaSoDsPhat):
            escape_dong_duoc = False

        cs = EscapeKhongDong({}, next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), mock.patch.object(dang, "YT_DS_TAO_CHO", 0), mock.patch.object(dang, "YT_DS_TAI_CHO", 0), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True, False, None, self.ds_mau())
        self.assertIn(("ds", "dong_tao_bang_nut"), cs.nhat_ky)                                   # Escape không được thì dùng nút đóng
        self.assertFalse(cs.tao_mo)

        class ChiClose(EscapeKhongDong):
            nut_dong_dong_duoc = False

        cs = ChiClose({}, next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), mock.patch.object(dang, "YT_DS_TAO_CHO", 0), mock.patch.object(dang, "YT_DS_TAI_CHO", 0), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True, False, None, self.ds_mau())
        self.assertIn(("ds", "dong_tao_bang_close"), cs.nhat_ky)                                 # không có nút thì close() của hộp thoại
        self.assertFalse(cs.tao_mo)

    def test_chay_thu_ghi_lai_giao_dien_thay_duoc_vao_ket_qua(self):
        cs = CuaSoDsPhat({}, next_truoc_khi_thay=0)
        ds = self.ds_mau()
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), mock.patch.object(dang, "YT_DS_TAO_CHO", 0), mock.patch.object(dang, "YT_DS_TAI_CHO", 0), self.assertRaises(dang.DangChayThu) as ctx:
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True, False, None, ds)
        nhan = [c.split("]")[0].lstrip("[") for c in ds["chan_doan"]]
        self.assertEqual(nhan, ["sau_khi_mo", "da_tai_danh_sach", "form_tao_moi", "nut_tao_san_sang"])              # từng bước đều có ảnh chụp cấu trúc
        self.assertIn("Danh sách phát (se_tao)", str(ctx.exception))                             # và nằm trong thông báo chạy thử để đọc được ở giao diện

    def test_that_khong_ghi_giao_dien_vao_ket_qua(self):
        cs = CuaSoDsPhat({"Hành trình X": False}, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        self.chay(cs, ds)
        self.assertNotIn("chan_doan", ds)

    def test_nut_tao_khong_bat_thi_ghi_luu_y_va_van_dang(self):
        cs = CuaSoDsPhat({}, nut_tao_khong_bat=True, next_truoc_khi_thay=3)
        ds = self.ds_mau()
        link, buoc = self.chay(cs, ds)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertIsNone(ds["ket_qua"])
        self.assertNotIn("tao", [o[1] for o in cs.nhat_ky if o[0] == "ds"])                       # nút Tạo không bật thì không bấm
        self.assertFalse(cs.tao_mo)                                                              # hộp tạo không bị bỏ mở
        self.assertTrue([b for b in buoc if b.startswith("Lưu ý")])
        self.assertIn("nút Tạo", ds["loi"])                                                      # lỗi giữ lại cho người gọi lưu vào dấu đăng (29/11/2026)
        self.assertIn("chan_doan_loi", ds)

    def test_chay_thu_co_san_thi_van_chon_nhu_that(self):
        cs = CuaSoDsPhat({"Hành trình X": False}, next_truoc_khi_thay=0)
        ds = self.ds_mau()
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_DS_PHAT_CHO", 0), mock.patch.object(dang, "YT_DS_TAO_CHO", 0), mock.patch.object(dang, "YT_DS_TAI_CHO", 0), self.assertRaises(dang.DangChayThu):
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
        self.assertTrue(dang.YT_DS_PHAT_BAT)                                                    # bật mặc định từ 27/11/2026 (đã chạy thật bước Tạo và dò dòng có sẵn); tắt bằng DANH_SACH_PHAT_YOUTUBE=0
        for chu in ("tạo danh sách phát", "danh sách phát mới", "new playlist"):
            self.assertIn(chu, dang.YT_DS_JS_NUT_MOI)
        self.assertIn(".new-playlist-button", dang.YT_DS_JS_NUT_MOI)                            # lớp thật của nút (đã dò)
        self.assertIn("xong", dang.YT_DS_JS_XONG)
        self.assertIn("done", dang.YT_DS_JS_XONG)
        self.assertIn("ytcp-playlist-dialog", dang.YT_DS_JS_HIEN)

    def test_bo_chon_khop_cau_truc_da_do_tren_youtube_that_11_11_2026(self):
        self.assertEqual(dang.YT_DS_O_TEN, "ytcp-playlist-creation-dialog #title-textarea #textbox")   # ô tên nằm trong hộp thoại TẠO riêng, không phải trong hộp danh sách phát
        self.assertIn("ytcp-playlist-creation-dialog", dang.YT_DS_JS_TAO)
        self.assertIn("#create-button", dang.YT_DS_JS_TAO)
        self.assertIn("aria-disabled", dang.YT_DS_JS_TAO_SAN_SANG)                              # nút Tạo tắt cho tới khi gõ tên
        self.assertIn("ytcp-playlist-creation-dialog", dang.YT_DS_JS_HOP_TAO_MO)
        self.assertNotIn("create-playlist-form", dang.YT_DS_O_TEN)                              # bản đoán cũ, sai
        self.assertFalse(hasattr(dang, "YT_DS_JS_HUY_TAO"))                                     # hộp tạo không có nút Huỷ: đóng bằng Escape (`_CuaSo.phim`)


class DsPhatChayViecTest(unittest.TestCase):
    """`_chay_viec` quyết định có truyền `danh_sach_phat` cho bộ đăng YouTube không, và nhớ kết quả vào cơ sở dữ liệu sau khi đăng thành công."""
    setUp = td.HangDoiTest.setUp
    don_hang_doi = staticmethod(td.HangDoiTest.don_hang_doi)
    ghi_dau = td.HangDoiTest.ghi_dau
    lay_viec = td.HangDoiTest.lay_viec

    def chay(self, bat=True, tra_cd=None, loi_tra=None, ket_qua="moi", hong=False, chay_thu=False, loi_ds=None, shorts=False):
        """Xếp một việc YouTube rồi chạy với bộ đăng giả; trả (kwargs bộ đăng nhận được, mock ghi_ds_phat, mock ten_danh_sach_phat).
        `shorts`: giá trị của `YT_DS_PHAT_SHORTS` (gắn cả Shorts vào danh sách phát)."""
        dang.xep_hang("m1", [self.dich["id"]], chay_thu=chay_thu)
        job = self.lay_viec()
        goi = []

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai, **kw):
            goi.append(kw)
            if "danh_sach_phat" in kw:
                kw["danh_sach_phat"]["ket_qua"] = ket_qua
                if loi_ds:
                    kw["danh_sach_phat"].update(loi=loi_ds, chan_doan_loi='{"hop":"..."}')
            if hong:
                raise dang.DangLoi("YouTube từ chối")
            return "https://youtu.be/xyz"

        ten = mock.Mock(side_effect=loi_tra) if loi_tra else mock.Mock(return_value=tra_cd)
        ghi = mock.Mock()
        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"), mock.patch.object(dang, "YT_DS_PHAT_BAT", bat), \
                mock.patch.object(dang, "YT_DS_PHAT_SHORTS", shorts), \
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

    def test_chay_thu_luon_kiem_buoc_nay_ke_ca_khi_tinh_nang_tat_va_khong_ghi_nho(self):
        goi, ghi, ten, job = self.chay(bat=False, chay_thu=True, tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua="se_tao")
        self.assertEqual(goi[0]["danh_sach_phat"]["ten"], "Hành trình X")
        ghi.assert_not_called()                                                                 # chạy thử không ghi dấu hay nhớ gì
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_khong_thuoc_series_thi_khong_truyen(self):
        goi, ghi, _, _ = self.chay(tra_cd=None)
        self.assertEqual(goi, [{}])
        ghi.assert_not_called()

    def test_bang_series_loi_thi_van_dang_binh_thuong(self):
        goi, ghi, _, job = self.chay(loi_tra=RuntimeError("DB hỏng"))
        self.assertEqual(goi, [{}])
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_dang_loi_thi_khong_ghi_nho(self):
        _, ghi, _, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua="co", hong=True)
        ghi.assert_not_called()
        self.assertEqual(job["viec"]["trang_thai"], "error")

    def test_da_tao_danh_sach_ma_dang_loi_van_ghi_nho_de_khong_tao_trung(self):
        """Danh sách phát đã được TẠO thật trên YouTube dù việc đăng sau đó lỗi: phải nhớ, lần sau không thấy trong hộp thì không tạo thêm (27/11/2026)."""
        _, ghi, _, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua="moi", hong=True)
        ghi.assert_called_once_with("c1", self.dich["id"], "Hành trình X")
        self.assertEqual(job["viec"]["trang_thai"], "error")

    def test_series_da_co_danh_sach_tren_noi_dang_thi_bao_cho_bo_dang(self):
        with mock.patch.object(dang.chuoi_phan, "ten_ds_phat", return_value="Hành trình X") as co:
            goi, _, _, _ = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"})
        co.assert_called_once_with("c1", self.dich["id"])
        self.assertTrue(goi[0]["danh_sach_phat"]["da_tao"])

    def test_series_doi_ten_sau_khi_da_tao_danh_sach_thi_van_vao_danh_sach_cu(self):
        """08/12/2026: đổi tên series "【Mùa 1-4】..." đã có danh sách phát trên YouTube. Tìm theo tên mới thì không thấy và (đã từng tạo) không tạo lại,
        tức là các phần sau không vào danh sách nào; nay bộ đăng tìm đúng tên danh sách phát đã tạo."""
        with mock.patch.object(dang.chuoi_phan, "ten_ds_phat", return_value="【Mùa 1-4】Tên cũ"):
            goi, ghi, _, _ = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Tên series mới"}, ket_qua="co")
        self.assertEqual(goi[0]["danh_sach_phat"]["ten"], "【Mùa 1-4】Tên cũ")
        self.assertTrue(goi[0]["danh_sach_phat"]["da_tao"])
        ghi.assert_called_once_with("c1", self.dich["id"], "【Mùa 1-4】Tên cũ")

    def test_ket_qua_danh_sach_phat_luu_vao_dau_dang(self):
        """29/11/2026: Lưu ý của việc đăng chỉ nằm trong bộ nhớ (server nạp lại là mất), nên lỗi 28/11/2026 không còn gì để đối chiếu. Nay kết quả bước
        danh sách phát nằm ở `publish.dang.youtube.ds_phat`."""
        self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua="co")
        self.assertEqual(self.item["publish"]["dang"]["youtube"]["ds_phat"], {"ten": "Hành trình X", "ket_qua": "co"})

    def test_loi_danh_sach_phat_luu_kem_chan_doan_va_bai_van_dang(self):
        _, ghi, _, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua=None, loi_ds="không thấy ô nhập tên danh sách phát mới")
        ds = self.item["publish"]["dang"]["youtube"]["ds_phat"]
        self.assertEqual((ds["ten"], ds["ket_qua"], ds["loi"]), ("Hành trình X", None, "không thấy ô nhập tên danh sách phát mới"))
        self.assertIn("hop", ds["chan_doan"])
        self.assertEqual(self.item["publish"]["dang"]["youtube"]["link"], "https://youtu.be/xyz")
        ghi.assert_not_called()

    def test_khong_thuoc_series_thi_dau_dang_khong_co_ds_phat(self):
        self.chay(tra_cd=None)
        self.assertNotIn("ds_phat", self.item["publish"]["dang"]["youtube"])

    def test_khong_lam_duoc_danh_sach_phat_thi_khong_ghi_nho(self):
        _, ghi, _, job = self.chay(tra_cd={"chuoi_id": "c1", "ten": "Hành trình X"}, ket_qua=None)
        ghi.assert_not_called()
        self.assertEqual(job["viec"]["trang_thai"], "done")                                     # bài vẫn đăng

    # 03/12/2026, người dùng: "nếu video là youtube short thì không cần gắn danh sách phát, còn video dài vẫn gắn danh sách phát bình thường"
    CD = {"chuoi_id": "c1", "ten": "Hành trình X"}

    def test_ban_shorts_cat_tu_thanh_pham_dai_thi_khong_gan_danh_sach_phat(self):
        self.item["product"] = {"workflow": "W", "source_id": "goc1", "kind": "shorts", "cha": "tp1"}
        goi, ghi, ten, job = self.chay(tra_cd=self.CD)
        self.assertNotIn("danh_sach_phat", goi[0])
        ten.assert_not_called()                                                                  # không hỏi series, không mở hộp danh sách phát
        ghi.assert_not_called()
        self.assertNotIn("ds_phat", self.item["publish"]["dang"]["youtube"])
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_video_doc_ngan_youtube_tu_coi_la_shorts_thi_khong_gan(self):
        self.item.update(width=1080, height=1920, duration=59.5)
        goi, _, ten, _ = self.chay(tra_cd=self.CD)
        self.assertNotIn("danh_sach_phat", goi[0])
        ten.assert_not_called()

    def test_chay_thu_shorts_cung_khong_kiem_buoc_danh_sach_phat(self):
        self.item.update(width=1080, height=1920, duration=30)
        goi, _, ten, _ = self.chay(bat=False, chay_thu=True, tra_cd=self.CD)
        self.assertNotIn("danh_sach_phat", goi[0])
        ten.assert_not_called()

    def test_video_dai_van_gan_danh_sach_phat_binh_thuong(self):
        self.item.update(width=1920, height=1080, duration=4800)
        goi, ghi, _, _ = self.chay(tra_cd=self.CD)
        self.assertEqual(goi[0]["danh_sach_phat"]["ten"], "Hành trình X")
        ghi.assert_called_once_with("c1", self.dich["id"], "Hành trình X")

    def test_video_doc_dai_hon_3_phut_van_gan(self):
        self.item.update(width=1080, height=1920, duration=600)                                  # dọc nhưng dài: YouTube không coi là Shorts
        goi, _, _, _ = self.chay(tra_cd=self.CD)
        self.assertEqual(goi[0]["danh_sach_phat"]["ten"], "Hành trình X")

    def test_bat_gan_ca_shorts_thi_shorts_van_vao_danh_sach_phat(self):
        self.item["product"] = {"workflow": "W", "source_id": "goc1", "kind": "shorts", "cha": "tp1"}
        goi, ghi, _, _ = self.chay(tra_cd=self.CD, shorts=True)
        self.assertEqual(goi[0]["danh_sach_phat"]["ten"], "Hành trình X")
        ghi.assert_called_once_with("c1", self.dich["id"], "Hành trình X")


class LaYoutubeShortsTest(unittest.TestCase):
    """`la_youtube_shorts`: bản Shorts cắt từ thành phẩm dài, hoặc video dọc/vuông dài tới 3 phút; thiếu số liệu thì coi là video thường."""

    def test_cac_truong_hop(self):
        for muc, mong in [
            ({"product": {"kind": "shorts"}}, True),
            ({"product": {"kind": "shorts"}, "width": 1920, "height": 1080, "duration": 3000}, True),   # đánh dấu Shorts là đủ
            ({"width": 1080, "height": 1920, "duration": 59}, True),
            ({"width": 1080, "height": 1080, "duration": 180}, True),                                  # vuông, đúng 3 phút
            ({"width": 1080, "height": 1920, "duration": 181}, False),
            ({"width": 1920, "height": 1080, "duration": 30}, False),                                  # ngang: video thường
            ({"product": {"kind": "fb_ngan"}, "width": 1920, "height": 1080, "duration": 300}, False),
            ({"width": 1080, "height": 1920}, False),                                                  # thiếu thời lượng
            ({"duration": 30}, False),                                                                 # thiếu kích thước
            ({"width": "x", "height": 1920, "duration": 30}, False),
            ({}, False), (None, False),
        ]:
            with self.subTest(muc=muc):
                self.assertIs(dang.la_youtube_shorts(muc), mong)


if __name__ == "__main__":
    unittest.main()
