"""Đăng thành phẩm lên YouTube bằng trình duyệt (tu_dong_hoa/services/dang_trinh_duyet.py).

Không mở trình duyệt thật: cửa sổ điều khiển và Kho được giả lập, kiểm tra thứ tự thao tác, dấu đăng và các chốt an toàn."""

import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

from fastapi import HTTPException

from backend.tu_dong_hoa.models.dang_bai import DangTrinhDuyet
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from backend.tu_dong_hoa.services import gui_studio

KENH = "UCwqt8imb3VnHOijVX1SJ4Nw"
LINK = f"https://studio.youtube.com/channel/{KENH}"


_CHO_THONG_BAO_GOC = dang.YT_CHO_THONG_BAO


def setUpModule():
    dang.YT_CHO_THONG_BAO = 0         # bộ đăng chờ tối đa vài giây cho thông báo của YouTube hiện ra; test không chờ thật


def tearDownModule():
    dang.YT_CHO_THONG_BAO = _CHO_THONG_BAO_GOC


class ChuanHoaUrlTest(unittest.TestCase):
    def test_link_kenh_youtube_dung_dang(self):
        self.assertEqual(dang.chuan_hoa_url("youtube", LINK), LINK)
        self.assertEqual(dang.chuan_hoa_url("youtube", f"{LINK}/videos/upload?d=ud&x=1"), LINK)      # bỏ phần đuôi và tham số

    def test_tu_choi_link_sai(self):
        for url in (
            f"http://studio.youtube.com/channel/{KENH}",                  # không phải https
            f"https://www.youtube.com/channel/{KENH}",                    # sai host
            f"https://studio.youtube.com.evil.com/channel/{KENH}",        # host giả
            f"https://user:pw@studio.youtube.com/channel/{KENH}",         # có tài khoản
            f"https://studio.youtube.com:8443/channel/{KENH}",            # cổng lạ
            "https://studio.youtube.com/channel/abc",                     # không phải mã kênh UC...
            "https://studio.youtube.com/",
            "javascript:alert(1)",
            "",
        ):
            with self.subTest(url=url), self.assertRaises(HTTPException) as cm:
                dang.chuan_hoa_url("youtube", url)
            self.assertEqual(cm.exception.status_code, 400)

    def test_facebook_page_can_link_business_suite_co_asset_id(self):
        self.assertEqual(dang.chuan_hoa_url("facebook", "https://business.facebook.com/latest/home?asset_id=1234567890&x=1", "page"),
                         "https://business.facebook.com/latest/reels_composer?asset_id=1234567890")      # luôn dựng lại thành link trình soạn Reels
        for url in (
            "https://www.facebook.com/trang.cua.toi",                       # thiếu asset_id
            "https://facebook.com.evil.com/latest/home?asset_id=1234567890",
            "https://business.facebook.com/latest/home?asset_id=abc",
            "http://business.facebook.com/latest/home?asset_id=1234567890",
            "https://u:p@business.facebook.com/latest/home?asset_id=1234567890",
            "",
        ):
            with self.subTest(url=url), self.assertRaises(HTTPException):
                dang.chuan_hoa_url("facebook", url, "page")

    def test_tiktok_chi_nhan_trang_ca_nhan_dung_dang(self):
        self.assertEqual(dang.chuan_hoa_url("tiktok", "https://www.tiktok.com/@ten.tai_khoan/?lang=vi"), "https://www.tiktok.com/@ten.tai_khoan")
        self.assertEqual(dang.chuan_hoa_url("tiktok", "https://tiktok.com/@abc"), "https://www.tiktok.com/@abc")
        for url in (
            "http://www.tiktok.com/@abc",
            "https://www.tiktok.com.evil.com/@abc",
            "https://www.tiktok.com/video/123",
            "https://www.tiktok.com/@a",                  # tên quá ngắn
            "https://u:p@www.tiktok.com/@abc",
            "https://www.tiktok.com:8443/@abc",
            "",
        ):
            with self.subTest(url=url), self.assertRaises(HTTPException):
                dang.chuan_hoa_url("tiktok", url)

    def test_facebook_ca_nhan_khong_can_link(self):
        self.assertEqual(dang.chuan_hoa_url("facebook", "", "ca_nhan"), dang.FB_CA_NHAN_URL)
        self.assertEqual(dang.chuan_hoa_url("facebook", "https://evil.example/x", "ca_nhan"), dang.FB_CA_NHAN_URL)     # link bị bỏ qua, không bao giờ dùng để điều hướng

    def test_facebook_phai_chon_loai(self):
        with self.assertRaises(HTTPException):
            dang.chuan_hoa_url("facebook", "https://business.facebook.com/latest/home?asset_id=1234567890")


class NoiDangTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(dang, "DICH_FILE", Path(self.tmp.name) / "dich_dang.json")
        p.start()
        self.addCleanup(p.stop)

    def test_them_xoa_va_chong_trung(self):
        muc = dang.them_dich("youtube", "  Kênh  chính ", f"{LINK}/videos")
        self.assertEqual((muc["ten"], muc["url"]), ("Kênh chính", LINK))
        self.assertEqual(len(muc["id"]), 12)
        self.assertEqual(len(dang.danh_sach_dich()), 1)
        with self.assertRaises(HTTPException) as cm:
            dang.them_dich("youtube", "Trùng", LINK)
        self.assertEqual(cm.exception.status_code, 409)
        dang.xoa_dich(muc["id"])
        self.assertEqual(dang.danh_sach_dich(), [])
        with self.assertRaises(HTTPException) as cm:
            dang.xoa_dich(muc["id"])
        self.assertEqual(cm.exception.status_code, 404)

    def test_them_facebook_page_va_ca_nhan(self):
        page = dang.them_dich("facebook", "Fan Club", "https://business.facebook.com/latest/home?asset_id=651462614719549", "page")
        self.assertEqual((page["loai"], page["url"]), ("page", "https://business.facebook.com/latest/reels_composer?asset_id=651462614719549"))
        ca_nhan = dang.them_dich("facebook", "", "", "ca_nhan")
        self.assertEqual((ca_nhan["loai"], ca_nhan["ten"], ca_nhan["url"]), ("ca_nhan", "Tài khoản cá nhân", dang.FB_CA_NHAN_URL))
        with self.assertRaises(HTTPException) as cm:                       # chỉ một tài khoản cá nhân (một hồ sơ trình duyệt = một tài khoản)
            dang.them_dich("facebook", "", "", "ca_nhan")
        self.assertEqual(cm.exception.status_code, 409)
        self.assertEqual([x["loai"] for x in dang.danh_sach_dich()], ["page", "ca_nhan"])

    def test_cai_dat_tre_em_chi_cho_youtube(self):
        yt = dang.them_dich("youtube", "Kênh trẻ em", LINK)
        fb = dang.them_dich("facebook", "", "", "ca_nhan")
        self.assertTrue(dang.sua_cai_dat_dich(yt["id"], {"tre_em": True})["tre_em"])
        self.assertTrue(dang.danh_sach_dich()[0]["tre_em"], "lưu bền")
        self.assertTrue(dang.sua_cai_dat_dich(yt["id"], {"tre_em": None})["tre_em"], "None = giữ nguyên")
        self.assertFalse(dang.sua_cai_dat_dich(yt["id"], {"tre_em": False})["tre_em"])
        with self.assertRaises(HTTPException) as cm:
            dang.sua_cai_dat_dich(fb["id"], {"tre_em": True})
        self.assertEqual(cm.exception.status_code, 400)
        with self.assertRaises(HTTPException) as cm:
            dang.sua_cai_dat_dich("000000000000", {"tre_em": True})
        self.assertEqual(cm.exception.status_code, 404)

    def test_anh_bia_gan_nhat_cua_noi_dang_va_can_chu_y(self):
        from backend.he_thong.services import chu_y
        yt = dang.them_dich("youtube", "Kênh dài", LINK)
        ngan = dang.them_dich("youtube", "Kênh Shorts", "https://studio.youtube.com/channel/UC" + "z" * 22)
        dang._ghi_anh_bia_dich(yt["id"], "khong_cho", 1800.0)
        dang._ghi_anh_bia_dich(ngan["id"], "khong_cho", 45.0)
        ds = dang.danh_sach_dich()
        self.assertEqual((ds[0]["anh_bia"]["kq"], ds[0]["anh_bia"]["giay"]), ("khong_cho", 1800.0))
        bay_gio = ds[0]["anh_bia"]["luc"]
        muc = chu_y.gom_chu_y([], {}, [], None, hien_tai=bay_gio + 60, noi_dang=ds)
        self.assertEqual([m["title"] for m in muc], ["Kênh YouTube «Kênh dài» không cho đặt ảnh bìa riêng"], "video ngắn (Shorts) thì YouTube vốn không cho: không báo")
        self.assertEqual((muc[0]["level"], muc[0]["href"]), (chu_y.CANH_BAO, "https://www.youtube.com/verify"))
        self.assertEqual(chu_y.gom_chu_y([], {}, [], None, hien_tai=bay_gio + 15 * 86400, noi_dang=ds), [], "lần đăng quá cũ thì không báo")
        dang._ghi_anh_bia_dich(yt["id"], "da_dat", 1800.0)
        self.assertEqual(chu_y.gom_chu_y([], {}, [], None, hien_tai=bay_gio + 60, noi_dang=dang.danh_sach_dich()), [], "đã xác minh kênh: hết báo")

    def test_bo_dang_youtube_chon_doi_tuong_theo_noi_dang(self):
        class Cs:
            def __init__(self):
                self.bam_ds = []

            def bam(self, bo_chon, mo_ta):
                self.bam_ds.append(bo_chon)
        buoc = []
        cs = Cs()
        dang._yt_chon_doi_tuong(cs, {"tre_em": True}, buoc.append)
        dang._yt_chon_doi_tuong(cs, {}, buoc.append)
        self.assertEqual(cs.bam_ds, ["[name='VIDEO_MADE_FOR_KIDS_MFK']", "[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']"], "nơi đăng cũ chưa có cài đặt: như trước, \"Không\"")
        self.assertEqual(buoc, ["Đã chọn: video dành cho trẻ em (theo cài đặt của nơi đăng)."])

    def test_ma_noi_dang_trong_quy_trinh_phai_la_hex12(self):
        self.assertEqual(DangTrinhDuyet(dich=["0123456789ab", "0123456789ab"]).dich, ["0123456789ab"])
        with self.assertRaises(ValueError):
            DangTrinhDuyet(dich=["../../etc"])


ANH_GIA = b"PNG-gia" + b"x" * 2000        # đủ lớn để không bị coi là ảnh trắng chưa tải xong


class CuaSoThongTin:
    """Thay `_CuaSo` khi lấy tên và logo: trang đã hiện tên và ảnh đại diện, `chup` ghi lại vùng được chụp."""
    ten_tren_trang = "Mặt trời mọc ở phía đông"
    hang_nhat_ky: list = []

    def __init__(self, nen_tang, kich_thuoc="1280,900"):
        self.nen_tang = nen_tang

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def di_den(self, url):
        CuaSoThongTin.hang_nhat_ky.append(("di_den", url))

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == "location.hostname":
            return "studio.youtube.com"
        if bieu_thuc == "location.pathname":
            return "/channel/x"
        return json.dumps({"ten": f"  {self.ten_tren_trang}  ", "r": [64, 87, 112, 112], "sx": 0, "sy": 10})

    def chup(self, x, y, rong, cao):
        CuaSoThongTin.hang_nhat_ky.append(("chup", x, y, rong, cao))
        return ANH_GIA


class ThongTinNoiDangTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        CuaSoThongTin.hang_nhat_ky = []
        for p in (
            mock.patch.object(dang, "DICH_FILE", Path(self.tmp.name) / "dich_dang.json"),
            mock.patch.object(dang, "ANH_DIR", Path(self.tmp.name) / "anh"),
            mock.patch.object(dang, "_CuaSo", CuaSoThongTin),
            mock.patch.object(dang, "_can_dang_nhap"),
            mock.patch.object(dang.time, "sleep"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_anh_trang_chua_tai_xong_thi_chup_lai_roi_bao_loi(self):
        muc = dang.them_dich("youtube", "K", LINK)
        with mock.patch.object(CuaSoThongTin, "chup", lambda self, *a: b"x" * 300):
            with self.assertRaises(dang.DangLoi) as cm:
                dang.lay_thong_tin(muc["id"])
        self.assertIn("chưa tải xong", str(cm.exception))
        self.assertIsNone(dang.duong_dan_anh(muc["id"]))

    def test_lay_ten_va_logo_thay_ten_khi_nguoi_dung_khong_tu_dat(self):
        muc = dang.them_dich("youtube", "", LINK)                                   # không đặt tên: tên là link
        self.assertFalse(muc["ten_tu_dat"])
        out = dang.lay_thong_tin(muc["id"])
        self.assertEqual((out["ten"], out["ten_kenh"]), ("Mặt trời mọc ở phía đông", "Mặt trời mọc ở phía đông"))     # đã bỏ khoảng trắng thừa
        self.assertTrue(out["anh_luc"])
        self.assertEqual(CuaSoThongTin.hang_nhat_ky[0], ("di_den", LINK))
        self.assertEqual(CuaSoThongTin.hang_nhat_ky[1], ("chup", 64, 97, 112, 112))                                     # toạ độ cộng độ cuộn trang
        anh = dang.duong_dan_anh(muc["id"])
        self.assertEqual(anh.read_bytes(), ANH_GIA)
        self.assertEqual(dang.danh_sach_dich()[0]["ten"], "Mặt trời mọc ở phía đông")

    def test_ten_do_nguoi_dung_dat_duoc_giu_nhung_van_ghi_ten_kenh(self):
        muc = dang.them_dich("youtube", "Kênh chính", LINK)
        out = dang.lay_thong_tin(muc["id"])
        self.assertEqual((out["ten"], out["ten_kenh"]), ("Kênh chính", "Mặt trời mọc ở phía đông"))

    def test_facebook_ca_nhan_vao_trang_ca_nhan_va_page_vao_trang_page(self):
        cn = dang.them_dich("facebook", "", "", "ca_nhan")
        pg = dang.them_dich("facebook", "", "https://business.facebook.com/latest/home?asset_id=651462614719549", "page")
        self.assertEqual(dang._url_thong_tin(cn), "https://www.facebook.com/me")
        self.assertEqual(dang._url_thong_tin(pg), "https://www.facebook.com/profile.php?id=651462614719549")

    def test_khong_doc_duoc_thi_bao_loi_va_khong_ghi_gi(self):
        muc = dang.them_dich("youtube", "K", LINK)
        with mock.patch.object(CuaSoThongTin, "js", lambda self, b, timeout=20: "" if b not in ("location.hostname", "location.pathname") else "x"),                 mock.patch.object(dang, "TRANG_TOI_DA", 0.2), mock.patch.object(dang.time, "sleep"):
            with self.assertRaises(dang.DangLoi):
                dang.lay_thong_tin(muc["id"])
        self.assertIsNone(dang.duong_dan_anh(muc["id"]))

    def test_loi_khong_doc_duoc_youtube_kem_chan_doan_de_biet_vi_sao(self):
        """Studio mở được (có #entity-name) nhưng không dò ra ảnh đại diện: lỗi phải nêu viewport và cỡ các ảnh yt3 (lỗi 11/11/2026: thanh bên thu gọn,
        avatar 32 px, bộ dò cũ đòi ≥ 60 px và báo lỗi chung chung nên không biết nguyên nhân)."""
        muc = dang.them_dich("youtube", "K", LINK)
        chan_doan = json.dumps({"vw": 1256, "vh": 808, "ten": "K", "anh_yt3": ["32px/176"]})

        def js(self, bieu_thuc, timeout=20):
            return {"location.hostname": "studio.youtube.com", "location.pathname": f"/channel/{KENH}", dang.YT_JS_STUDIO_KENH: True,
                    dang._JS_CHAN_DOAN["youtube"]: chan_doan}.get(bieu_thuc, "")

        with mock.patch.object(CuaSoThongTin, "js", js), mock.patch.object(dang, "TRANG_TOI_DA", 0.2):
            with self.assertRaises(dang.DangLoi) as cm:
                dang.lay_thong_tin(muc["id"])
        self.assertIn("Chẩn đoán", str(cm.exception))
        self.assertIn("1256", str(cm.exception))
        self.assertIsNone(dang.duong_dan_anh(muc["id"]))

    def test_js_youtube_khong_dong_avatar_to_vi_thanh_ben_thu_gon_con_32px(self):
        js = dang._JS_THONG_TIN["youtube"]
        self.assertNotIn("width>=60", js)
        self.assertIn("width>=24", js)

    def test_youtube_mo_cua_so_rong_hon_de_thanh_ben_mo_san(self):
        self.assertEqual(dang.CUA_SO_THONG_TIN.get("youtube"), "1440,900")
        self.assertNotIn("facebook", dang.CUA_SO_THONG_TIN)

    def test_duong_dan_anh_chi_nhan_ma_dung_dang_va_xoa_noi_dang_xoa_ca_anh(self):
        for bad in ("../x", "", "ZZZZ", "0123456789abc", None):
            self.assertIsNone(dang.duong_dan_anh(bad))
        muc = dang.them_dich("youtube", "K", LINK)
        dang.lay_thong_tin(muc["id"])
        anh = dang.duong_dan_anh(muc["id"])
        self.assertTrue(anh.is_file())
        dang.xoa_dich(muc["id"])
        self.assertFalse(anh.exists())


class ChupAnhTest(unittest.TestCase):
    """`_CuaSo.chup` thật (không mở trình duyệt): chỉ kiểm tham số gửi cho DevTools."""

    def clip(self, rong, cao):
        goi = []
        cs = dang._CuaSo.__new__(dang._CuaSo)
        cs.sid = "s"
        cs.cdp = mock.Mock()
        cs.cdp.call.side_effect = lambda ten, tham_so=None, session=None, timeout=30: goi.append(tham_so) or {"data": "cG5n"}   # "png"
        self.assertEqual(cs.chup(10, 20, rong, cao), b"png")
        return goi[0]["clip"]

    def test_avatar_nho_chup_phong_to_de_logo_van_net(self):
        clip = self.clip(32, 32)
        self.assertAlmostEqual(clip["scale"], 3.5)
        self.assertEqual((clip["x"], clip["y"], clip["width"], clip["height"]), (10, 20, 32, 32))

    def test_vung_du_lon_giu_nguyen_ti_le(self):
        self.assertEqual(self.clip(112, 112)["scale"], 1)
        self.assertEqual(self.clip(64, 200)["scale"], 1)


class CuaSoGia:
    """Thay `_CuaSo`: ghi lại thao tác. `next_truoc_khi_thay` = số lần bấm Tiếp trước khi bước chế độ hiển thị hiện ra."""

    def __init__(self, next_truoc_khi_thay=3, host="studio.youtube.com"):
        self.nhat_ky, self.next_da_bam, self.next_truoc = [], 0, next_truoc_khi_thay
        self.host = host
        self.nen_tang = "youtube"
        self.xac_nhan = "https://youtu.be/abc123"      # giá trị biểu thức xác nhận: link, hoặc "__dong__" khi hộp thoại tải lên đã đóng

    def di_den(self, url):
        self.nhat_ky.append(("di_den", url))

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == "location.hostname":
            return self.host
        if bieu_thuc == "location.pathname":
            return f"/channel/{KENH}/videos/upload"      # Studio của kênh đã chọn (`LINK`), như YouTube thật mở hộp thoại tải lên
        if "Filedata" in bieu_thuc:
            return True
        if "offsetParent" in bieu_thuc:
            return self.next_da_bam >= self.next_truoc
        return True

    def cho(self, bieu_thuc, timeout, mo_ta, tien_do=False):
        self.nhat_ky.append(("cho", mo_ta))
        if "xác nhận đã đăng" in mo_ta:
            return self.xac_nhan
        return True

    def bam(self, bo_chon, mo_ta):
        if bo_chon == "#next-button":
            self.next_da_bam += 1
        self.nhat_ky.append(("bam", bo_chon))

    def nhap(self, bo_chon, chu, mo_ta):
        self.nhat_ky.append(("nhap", bo_chon, chu))

    def dat_tep(self, bo_chon, duong_dan, mo_ta):
        self.nhat_ky.append(("dat_tep", str(duong_dan)))


class DangYoutubeTest(unittest.TestCase):
    dich = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "Kênh", "url": LINK}

    def chay(self, cs, **kw):
        buoc = []
        with mock.patch.object(dang.time, "sleep"):
            link = dang._dang_youtube(cs, self.dich, Path("v.mp4"), kw.get("tieu_de", "Tiêu đề"), kw.get("mo_ta", "Mô tả"), kw.get("hien_thi", "PUBLIC"), buoc.append)
        return link, buoc

    def test_thu_tu_thao_tac_va_tra_link(self):
        cs = CuaSoGia(next_truoc_khi_thay=3)
        link, _ = self.chay(cs)
        self.assertEqual(link, "https://youtu.be/abc123")
        ops = [o[:2] for o in cs.nhat_ky if o[0] in ("di_den", "dat_tep", "bam", "nhap")]
        self.assertEqual(ops[0], ("di_den", f"{LINK}/videos/upload?d=ud"))
        self.assertEqual(ops[1], ("dat_tep", "v.mp4"))
        self.assertEqual([o for o in ops if o[0] == "nhap"], [("nhap", "#title-textarea #textbox"), ("nhap", "#description-textarea #textbox")])
        bam = [o[1] for o in ops if o[0] == "bam"]
        self.assertEqual(bam[0], "[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']")           # khai báo không dành cho trẻ em trước khi sang bước sau
        self.assertEqual(bam.count("#next-button"), 3)
        self.assertEqual(bam[-2:], ["tp-yt-paper-radio-button[name='PUBLIC']", "#done-button"])   # chọn công khai rồi mới bấm Đăng

    def test_noi_dang_tre_em_thi_chon_co(self):
        cs = CuaSoGia(next_truoc_khi_thay=0)
        buoc = []
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_youtube(cs, {**self.dich, "tre_em": True}, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append)
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam"]
        self.assertEqual(bam[0], "[name='VIDEO_MADE_FOR_KIDS_MFK']")
        self.assertNotIn("[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']", bam)
        self.assertIn("Đã chọn: video dành cho trẻ em (theo cài đặt của nơi đăng).", buoc)

    def test_dat_ngon_ngu_video(self):
        class NgonNgu(CuaSoGia):
            """Trang Chi tiết giả: mục Ngôn ngữ video ẩn sau "Hiện thêm"; bấm ô mở danh sách, chọn mục `test-id="vi"` thì ô đổi chữ."""
            def __init__(self, co_vi=True, **kw):
                super().__init__(**kw)
                self.hien, self.mo, self.chu, self.co_vi, self.phim_ds = False, False, "Ngôn ngữ video\nChọn", co_vi, []

            def bam(self, bo_chon, mo_ta):
                super().bam(bo_chon, mo_ta)
                if bo_chon == "#toggle-button":
                    self.hien = True

            def phim(self, ten):
                self.phim_ds.append(ten)

            def js(self, bieu_thuc, timeout=20):
                if bieu_thuc == dang.YT_JS_CHU_NGON_NGU:
                    return self.chu if self.hien else None
                if bieu_thuc == dang.YT_JS_MO_NGON_NGU:
                    self.mo = self.hien
                    return self.hien
                if bieu_thuc == dang.YT_JS_CHON_NGON_NGU % "vi":
                    if self.mo and self.co_vi:
                        self.chu, self.mo = "Ngôn ngữ video\nTiếng Việt", False
                        return True
                    return False
                if bieu_thuc == dang.YT_JS_MENU_MO:
                    return self.mo
                if dang.YT_JS_CHU_NGON_NGU in bieu_thuc:            # chờ YouTube ghi nhận
                    return "Tiếng Việt" in self.chu
                return super().js(bieu_thuc, timeout)
        buoc = []
        cs = NgonNgu(next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"):
            self.assertTrue(dang._yt_dat_ngon_ngu(cs, "vi", buoc.append))
        self.assertEqual(buoc[-1], "Đã đặt ngôn ngữ video: Tiếng Việt.")
        self.assertIn(("bam", "#toggle-button"), [o[:2] for o in cs.nhat_ky])
        hong = NgonNgu(co_vi=False, next_truoc_khi_thay=0)
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_NGON_NGU_CHO", 0):
            self.assertFalse(dang._yt_dat_ngon_ngu(hong, "vi", buoc.append), "không đặt được thì không ném lỗi: không chặn việc đăng")
        self.assertTrue(buoc[-1].startswith("Lưu ý: không đặt được ngôn ngữ video trên YouTube (không thấy Tiếng Việt trong danh sách)"))
        self.assertEqual(hong.phim_ds, ["Escape"], "danh sách còn mở thì đóng bằng Escape")

    def test_ngon_ngu_cua_thanh_pham(self):
        with tempfile.TemporaryDirectory() as tmp:
            vi, zh = Path(tmp) / "vi.srt", Path(tmp) / "zh.srt"
            vi.write_text("1\n00:00:01,000 --> 00:00:02,000\nCô bé bước vào trò chơi kinh dị, mọi người đều sợ hãi.\n", encoding="utf-8")
            zh.write_text("1\n00:00:01,000 --> 00:00:02,000\n小女孩走进了恐怖游戏\n", encoding="utf-8")
            goc = {"vi1": {"id": "vi1", "platform": "YouTube"}, "zh1": {"id": "zh1", "platform": "Douyin"}}
            with mock.patch.object(dang.lib, "_srt_path", side_effect=lambda m: {"a.srt": vi, "b.srt": zh}.get(m.get("srt_rel"))), \
                    mock.patch.object(dang.lib, "get_item", side_effect=lambda i: goc.get(i)):
                self.assertEqual(dang.ngon_ngu_video({"srt_rel": "a.srt", "product": {"source_id": "zh1"}}), "vi", "phụ đề lồng tiếng tiếng Việt")
                self.assertIsNone(dang.ngon_ngu_video({"srt_rel": "b.srt", "product": {"source_id": "vi1"}}), "phụ đề không phải tiếng Việt: không đặt")
                self.assertEqual(dang.ngon_ngu_video({"product": {"source_id": "vi1"}}), "vi", "giữ video gốc nói tiếng Việt")
                self.assertIsNone(dang.ngon_ngu_video({"product": {"source_id": "zh1"}}), "giữ video gốc tiếng Trung: không đặt")
                self.assertIsNone(dang.ngon_ngu_video({}), "không rõ nguồn")

    def test_ket_qua_anh_bia_tu_cau_bao(self):
        kq = dang.ket_qua_anh_bia
        self.assertEqual(kq(dang.BUOC_DA_DAT_ANH_BIA.format(ten="YouTube")), "da_dat")
        self.assertEqual(kq(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA), "khong_cho")
        self.assertEqual(kq(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB), "khong_cho")
        self.assertEqual(kq(f"{dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT} [Chi tiết: x]"), "khong_cho")
        self.assertEqual(kq(dang.LUU_Y_CHUA_THAY_ANH_BIA), "chua_thay")
        self.assertEqual(kq(dang.LUU_Y_CHUA_THAY_ANH_BIA_TT), "chua_thay")
        self.assertEqual(kq(dang.LUU_Y_KHONG_CO_ANH_BIA), "khong_co")
        self.assertEqual(kq(dang.LUU_Y_CHUA_DAT_ANH_BIA.format(ten="Facebook cá nhân")), "khong_ho_tro")
        self.assertIsNone(kq("Đang đặt ảnh bìa mới (YouTube)..."))
        self.assertIsNone(kq("Lưu ý: không thêm được vào danh sách phát"))

    def test_dat_anh_bia_youtube_bao_da_dat(self):
        class Bia(CuaSoGia):
            def js(self, bieu_thuc, timeout=20):
                if bieu_thuc == dang.YT_JS_ANH_BIA_DA_NHAN or "file-loader" in bieu_thuc:
                    return True
                return super().js(bieu_thuc, timeout)
        buoc = []
        with mock.patch.object(dang.time, "sleep"):
            self.assertTrue(dang._dat_anh_bia_youtube(Bia(next_truoc_khi_thay=0), Path("b.jpg"), buoc.append))
        self.assertEqual(dang.ket_qua_anh_bia(buoc[-1]), "da_dat")

    def test_hop_thoai_tai_len_dong_ma_khong_co_link_van_la_da_dang(self):       # video Shorts: YouTube không hiện hộp thoại chia sẻ
        cs = CuaSoGia(next_truoc_khi_thay=0)
        cs.xac_nhan = "__dong__"
        link, _ = self.chay(cs)
        self.assertEqual(link, "")

    def test_chay_thu_dung_truoc_nut_dang(self):
        cs = CuaSoGia(next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True)
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky)
        self.assertFalse(getattr(cs, "cho_tai_xong", False))       # chưa bấm Đăng: cửa sổ không cần giữ tới khi tải xong

    def test_yt_chi_tiet_sai(self):
        """Lỗi thật 28/11/2026: mô tả bị chèn vào ĐẦU ô Tiêu đề (523/100 ký tự), ô Mô tả trống."""
        td = "Phần 1 - Toàn Dân Đối Đầu Trò Chơi Kinh Dị, Cao Thủ Đại Hạ Dùng Dị Đàm Trấn Áp Chư Quốc"
        mt = "Thế giới bị cuốn vào những trò chơi kinh dị sinh tử, mỗi quốc gia phải cử người tham gia để bảo vệ vận mệnh của mình.\n\n#phim #kinhdi"
        sai = dang.yt_chi_tiet_sai
        self.assertIsNone(sai(td, mt.replace("\n", " \n "), td, mt), "đúng (khoảng trắng / xuống dòng khác vẫn là đúng)")
        self.assertIn("mô tả bị gõ vào ô Tiêu đề", sai(mt + td, "", td, mt))
        self.assertIn("ô Mô tả trống", sai(td, "", td, mt))
        self.assertIn("quá 100", sai(td + " " + "x" * 30, mt, td, mt))
        self.assertEqual(sai("", mt, td, mt), "ô Tiêu đề trống")
        self.assertIsNone(sai(None, None, td, mt), "không đọc được ô: không chặn")
        self.assertIsNone(sai("A b", "", "A <b>", ""), "YouTube tự bỏ < >")
        self.assertIsNone(sai(td, td + " " + mt, td, td + "\n" + mt), "mô tả mở đầu bằng tiêu đề không bị coi là lọt vào ô Tiêu đề")

    def test_go_nham_o_thi_dien_lai_roi_moi_dang(self):
        class GoNham(CuaSoGia):
            """Lần điền đầu: YouTube kéo con trỏ về đầu ô Tiêu đề nên mô tả chèn vào trước tiêu đề; các lần sau đúng ô."""
            def __init__(self, nham=1, **kw):
                super().__init__(**kw)
                self.o, self.nham = {"t": "", "d": ""}, nham

            def nhap(self, bo_chon, chu, mo_ta):
                super().nhap(bo_chon, chu, mo_ta)
                if "title" in bo_chon:
                    self.o["t"] = chu
                elif self.nham > 0:
                    self.nham -= 1
                    self.o["t"] = chu + self.o["t"]
                else:
                    self.o["d"] = chu

            def js(self, bieu_thuc, timeout=20):
                if bieu_thuc == dang.YT_JS_DOC_CHI_TIET:
                    return json.dumps(self.o)
                return super().js(bieu_thuc, timeout)

        mt = "Mô tả dài của video, đủ hơn ba mươi chữ để nhận ra khi lọt sang ô khác."
        cs = GoNham(nham=1, next_truoc_khi_thay=0)
        link, buoc = self.chay(cs, mo_ta=mt)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertEqual(cs.o, {"t": "Tiêu đề", "d": mt})
        self.assertEqual([o[1] for o in cs.nhat_ky if o[0] == "nhap"], ["#title-textarea #textbox", "#description-textarea #textbox"] * 2)
        self.assertTrue(any("điền lại tiêu đề và mô tả (lần 2/3)" in b for b in buoc))

        cs = GoNham(nham=99, next_truoc_khi_thay=0)
        with self.assertRaisesRegex(dang.DangLoi, "không nhận đúng tiêu đề / mô tả sau 3 lần điền: mô tả bị gõ vào ô Tiêu đề"):
            self.chay(cs, mo_ta=mt)
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky, "sai ô thì không bao giờ tới nút Đăng")

    def test_danh_dau_giu_cua_so_truoc_khi_bam_dang(self):
        """YouTube tải tiếp video NGẦM sau khi bấm Đăng: cửa sổ phải được đánh dấu trước cú bấm để `_CuaSoGiu` không đóng nó (25/11/2026)."""
        class GhiLucBam(CuaSoGia):
            def bam(self, bo_chon, mo_ta):
                if bo_chon == "#done-button":
                    self.co_luc_bam = getattr(self, "cho_tai_xong", False)
                super().bam(bo_chon, mo_ta)
        cs = GhiLucBam(next_truoc_khi_thay=0)
        self.chay(cs)
        self.assertTrue(cs.co_luc_bam)

    def chay_anh_bia(self, cs, anh=Path("bia.jpg")):
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_ANH_BIA_CHO", 0):
            link = dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, False, False, anh)
        return link, buoc

    def test_anh_bia_duoc_dat_ngay_sau_video_va_truoc_khi_bam_tiep(self):
        cs = CuaSoGia(next_truoc_khi_thay=3)
        link, buoc = self.chay_anh_bia(cs)
        self.assertEqual(link, "https://youtu.be/abc123")
        tep = [o for o in cs.nhat_ky if o[0] == "dat_tep"]
        self.assertEqual([t[1] for t in tep], ["v.mp4", "bia.jpg"])                          # video trước, ảnh bìa sau
        self.assertLess(cs.nhat_ky.index(tep[1]), cs.nhat_ky.index(("bam", "#next-button")))   # đặt xong mới sang bước kế
        self.assertIn("Đang đặt ảnh bìa mới (YouTube)...", buoc)
        self.assertFalse([b for b in buoc if b.startswith("Lưu ý")])

    def test_khong_truyen_anh_bia_thi_khong_dung_den_o_anh_bia(self):
        cs = CuaSoGia(next_truoc_khi_thay=3)
        self.chay(cs)
        self.assertEqual([o[1] for o in cs.nhat_ky if o[0] == "dat_tep"], ["v.mp4"])

    def test_khong_thay_o_anh_bia_thi_ghi_luu_y_va_van_dang(self):
        class KhongCoO(CuaSoGia):
            def js(self, bieu_thuc, timeout=20):
                return False if "ytcp-thumbnail-uploader" in bieu_thuc else super().js(bieu_thuc, timeout)       # biểu thức tìm ô chọn ảnh bìa

        cs = KhongCoO(next_truoc_khi_thay=3)
        link, buoc = self.chay_anh_bia(cs)
        self.assertEqual(link, "https://youtu.be/abc123")                                   # ảnh bìa là phần phụ: bài vẫn lên
        self.assertIn(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA, buoc)
        self.assertEqual([o[1] for o in cs.nhat_ky if o[0] == "dat_tep"], ["v.mp4"])

    def test_dat_tep_anh_bia_loi_thi_van_dang(self):
        class DatTepHong(CuaSoGia):
            def dat_tep(self, bo_chon, duong_dan, mo_ta):
                if str(duong_dan) == "bia.jpg":
                    raise dang.DangLoi("không đặt được")
                super().dat_tep(bo_chon, duong_dan, mo_ta)

        link, buoc = self.chay_anh_bia(DatTepHong(next_truoc_khi_thay=3))
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertIn(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA, buoc)

    def test_chua_thay_youtube_hien_anh_thi_ghi_luu_y_nhung_van_dang(self):
        class KhongNhan(CuaSoGia):
            def js(self, bieu_thuc, timeout=20):
                return False if "custom-still-editor" in bieu_thuc else super().js(bieu_thuc, timeout)

        cs = KhongNhan(next_truoc_khi_thay=3)
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_ANH_BIA_CHO_NHAN", 0):
            link = dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, False, False, Path("bia.jpg"))
        self.assertEqual(link, "https://youtu.be/abc123")                                   # chưa chắc đã nhận ảnh nhưng bài vẫn đăng
        self.assertIn(dang.LUU_Y_CHUA_THAY_ANH_BIA, buoc)
        self.assertIn(("dat_tep", "bia.jpg"), cs.nhat_ky)

    def test_bo_chon_va_dau_hieu_khop_cau_truc_da_do_tren_youtube_that(self):
        self.assertIn("#file-loader", dang.YT_O_ANH_BIA)
        self.assertIn("ytcp-thumbnail-uploader", dang.YT_O_ANH_BIA)                         # tên thẻ thật (không phải ytcp-thumbnails-compact-editor-uploader)
        self.assertIn("ytcp-video-custom-still-editor", dang.YT_JS_ANH_BIA_DA_NHAN)

    def test_chay_thu_van_dat_anh_bia_roi_dung_truoc_nut_dang(self):
        cs = CuaSoGia(next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_ANH_BIA_CHO", 0), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True, False, Path("bia.jpg"))
        self.assertIn(("dat_tep", "bia.jpg"), cs.nhat_ky)                                    # chạy thử kiểm được cả bước ảnh bìa
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky)

    def test_chi_dang_sau_khi_chon_che_do_hien_thi(self):
        cs = CuaSoGia(next_truoc_khi_thay=0)
        self.chay(cs, hien_thi="UNLISTED")
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam"]
        self.assertNotIn("#next-button", bam)
        self.assertIn("tp-yt-paper-radio-button[name='UNLISTED']", bam)

    def test_tieu_de_va_mo_ta_duoc_cat_dung_gioi_han(self):
        cs = CuaSoGia(0)
        self.chay(cs, tieu_de="a" * 300, mo_ta="b" * 9000)
        nhap = {o[1]: o[2] for o in cs.nhat_ky if o[0] == "nhap"}
        self.assertEqual(len(nhap["#title-textarea #textbox"]), dang.TIEU_DE_TOI_DA)
        self.assertEqual(len(nhap["#description-textarea #textbox"]), dang.MO_TA_TOI_DA)

    def test_khong_toi_duoc_buoc_hien_thi_thi_bao_loi(self):
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(CuaSoGia(next_truoc_khi_thay=99))
        self.assertIn("chế độ hiển thị", str(cm.exception))

    def test_phien_het_han_thi_bao_dang_nhap_lai(self):
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(CuaSoGia(host="accounts.google.com"))
        self.assertIn("Đăng nhập lại", str(cm.exception))


    def test_nhan_ai_mo_hien_them_chon_co_roi_moi_bam_tiep(self):
        cs = CuaSoGia(next_truoc_khi_thay=3)
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, False, True)
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam"]
        i_kids, i_them, i_co, i_tiep = (bam.index(x) for x in ("[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']", "#toggle-button",
                                        "tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES']", "#next-button"))
        self.assertLess(i_kids, i_them)
        self.assertLess(i_them, i_co)
        self.assertLess(i_co, i_tiep)                                        # khai báo xong mới sang bước sau

    def test_mac_dinh_khong_khai_bao_ai(self):
        cs = CuaSoGia(next_truoc_khi_thay=3)
        self.chay(cs)
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam"]
        self.assertNotIn("#toggle-button", bam)
        self.assertFalse(any("ALTERED" in b for b in bam))

    def test_khong_ghi_nhan_duoc_khai_bao_ai_thi_khong_dang(self):
        cs = CuaSoGia(next_truoc_khi_thay=3)
        goc = cs.cho

        def cho(bieu_thuc, timeout, mo_ta, tien_do=False):
            if "khai báo nội dung do AI" in mo_ta:
                raise dang.DangLoi("Hết thời gian chờ YouTube ghi nhận khai báo nội dung do AI tạo.")
            return goc(bieu_thuc, timeout, mo_ta)

        cs.cho = cho
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi):
            dang._dang_youtube(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, False, True)
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky)


MA_KENH = ["UC" + c * 22 for c in "abcd"]
TEN_KENH = ["AI Short Film", "Mặt trời mọc ở phía đông", "CHILL MUSIC", "Trí Tuệ Người Xưa"]
JS_TAI_LEN = "!!document.querySelector('input[type=file][name=Filedata]')"


class CuaSoDoiKenh:
    """Thay `_CuaSo` cho một tài khoản YouTube có nhiều kênh (đã đo 28/10/2026): Studio của kênh KHÁC kênh đang hoạt động hiện trang "không có
    quyền" có liên kết channel_switcher; channel_switcher đưa sang danh sách "Tất cả các kênh", bấm một dòng thì kênh đó thành kênh hoạt động và
    YouTube về Studio của kênh đích. `co_quyen` = chỉ số các kênh mà tài khoản quản lý (cũng là các dòng của danh sách)."""
    ban_cuoi = None

    def __init__(self, nen_tang="youtube", kich_thuoc="1280,900", hoat_dong=1, co_quyen=(0, 1, 2)):
        self.nen_tang, self.hoat_dong, self.co_quyen = nen_tang, hoat_dong, co_quyen
        self.url, self.next_url, self.nhat_ky, self.da_bam = "about:blank", "", [], []
        CuaSoDoiKenh.ban_cuoi = self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def di_den(self, url):
        self.nhat_ky.append(url)
        if "channel_switcher" in url:
            self.next_url = url.split("next=", 1)[1]
            url = "https://www.youtube.com/account"
        self.url = url

    def _studio_mo_duoc(self):
        kenh = next((i for i, ma in enumerate(MA_KENH) if f"/channel/{ma}" in self.url), None)
        return kenh is not None and kenh == self.hoat_dong and kenh in self.co_quyen

    def js(self, bieu_thuc, timeout=20):
        host = urlparse(self.url).hostname
        if bieu_thuc == "location.hostname":
            return host
        if bieu_thuc == "location.pathname":
            return urlparse(self.url).path
        if host == "studio.youtube.com":
            mo = self._studio_mo_duoc()
            if bieu_thuc == dang.YT_JS_SAI_KENH:
                return not mo
            if bieu_thuc in (dang.YT_JS_STUDIO_KENH, JS_TAI_LEN):
                return mo
            if bieu_thuc == dang._JS_THONG_TIN["youtube"]:
                return json.dumps({"ten": TEN_KENH[self.hoat_dong], "r": [64, 87, 112, 112], "sx": 0, "sy": 0}) if mo else ""
        if host == "www.youtube.com":
            if bieu_thuc == dang.YT_JS_DS_KENH:
                return json.dumps([TEN_KENH[c] for c in self.co_quyen])
            if bieu_thuc == dang.YT_JS_DONG_HOAT_DONG:                          # dòng có vòng quanh avatar (enable-ring-for-active-account)
                return self.co_quyen.index(self.hoat_dong) if self.hoat_dong in self.co_quyen else -1
            for dong in range(len(self.co_quyen)):
                if bieu_thuc == dang.YT_JS_TOA_DO_KENH % dong:
                    return json.dumps({"x": 100 * dong, "y": 10})
        return ""

    def cho(self, bieu_thuc, timeout, mo_ta, tien_do=False):
        v = self.js(bieu_thuc)
        if not v:
            raise dang.DangLoi(f"Hết thời gian chờ {mo_ta}.")
        return v

    def chuot(self, x, y):
        kenh = self.co_quyen[round(x / 100)]
        self.da_bam.append(kenh)
        self.hoat_dong, self.url = kenh, self.next_url

    def chup(self, x, y, rong, cao):
        return ANH_GIA


class DoiKenhYoutubeTest(unittest.TestCase):
    """Cùng một tài khoản có nhiều kênh: phiên chỉ dùng được kênh đang hoạt động, nên bộ đăng phải tự chuyển sang kênh đã lưu."""

    @staticmethod
    def dich(i, ten_kenh=""):
        return {"id": "0123456789ab", "nen_tang": "youtube", "ten": "K", "url": f"https://studio.youtube.com/channel/{MA_KENH[i]}", "ten_kenh": ten_kenh}

    def mo(self, cs, dich, url=None, ok_js=dang.YT_JS_STUDIO_KENH):
        with mock.patch.object(dang.time, "sleep"):
            dang._yt_mo_kenh(cs, dich, url or dich["url"], ok_js, "hết giờ")

    def test_kenh_dang_hoat_dong_thi_khong_chuyen(self):
        cs = CuaSoDoiKenh(hoat_dong=1)
        self.mo(cs, self.dich(1))
        self.assertEqual(cs.da_bam, [])
        self.assertFalse(any("channel_switcher" in u for u in cs.nhat_ky))

    def test_kenh_khac_thi_chuyen_roi_mo_lai_dung_trang(self):
        cs = CuaSoDoiKenh(hoat_dong=1)
        d = self.dich(0, "AI Short Film")
        url = d["url"] + "/videos/upload?d=ud"
        self.mo(cs, d, url, JS_TAI_LEN)
        self.assertEqual((cs.da_bam, cs.hoat_dong), ([0], 0))
        self.assertEqual(cs.nhat_ky[-1], url)                                    # chuyển xong thì mở lại đúng trang cần (hộp thoại tải lên)

    def test_biet_ten_kenh_thi_chi_bam_dung_dong(self):
        cs = CuaSoDoiKenh(hoat_dong=0)
        self.mo(cs, self.dich(2, "chill   music"))                                # không phân biệt hoa thường và khoảng trắng
        self.assertEqual(cs.da_bam, [2])

    def test_khong_biet_ten_hoac_ten_da_doi_thi_thu_lan_luot(self):
        for ten in ("", "Tên cũ của kênh"):
            with self.subTest(ten=ten):
                cs = CuaSoDoiKenh(hoat_dong=0)
                self.mo(cs, self.dich(2, ten))
                self.assertEqual((cs.da_bam, cs.hoat_dong), ([0, 1, 2], 2))

    def test_tai_khoan_khong_quan_ly_kenh_thi_bao_loi_ro(self):
        cs = CuaSoDoiKenh(hoat_dong=0, co_quyen=(0, 1))                           # kênh 2 không nằm trong danh sách của tài khoản
        with self.assertRaises(dang.DangLoi) as cm:
            self.mo(cs, self.dich(2))
        self.assertIn("không có quyền", str(cm.exception))
        self.assertEqual(cs.da_bam, [0, 1])                                       # thử hết các dòng rồi dừng, không lặp mãi
        loi = str(cm.exception)                                                   # lỗi tự chẩn đoán: ngoài đời mới biết YouTube đổi gì, nên phải nói rõ
        self.assertIn("[Chẩn đoán: lý do chuyển = YouTube hiện trang không có quyền xem", loi)
        self.assertIn("kênh thấy được = AI Short Film | Mặt trời mọc ở phía đông", loi)
        self.assertIn("đã bấm dòng [0, 1]", loi)
        self.assertIn(f"trang cuối = studio.youtube.com/channel/{MA_KENH[2]}", loi)

    def test_phien_het_han_khi_chuyen_kenh_thi_bao_dang_nhap_lai(self):
        cs = CuaSoDoiKenh(hoat_dong=1)
        cs.js = lambda b, timeout=20: "accounts.google.com" if b == "location.hostname" else ""
        with self.assertRaises(dang.DangLoi) as cm:
            self.mo(cs, self.dich(0))
        self.assertIn("Đăng nhập lại", str(cm.exception))

    def test_het_gio_thi_bao_loi_cua_nguoi_goi(self):
        cs = CuaSoDoiKenh(hoat_dong=1)
        cs.js = lambda b, timeout=20: "studio.youtube.com" if b == "location.hostname" else ""
        with mock.patch.object(dang, "TRANG_TOI_DA", 0.2), self.assertRaises(dang.DangLoi) as cm:
            self.mo(cs, self.dich(1))
        self.assertEqual(str(cm.exception), "hết giờ")


class CuaSoTuChoiChuyenKenh(CuaSoDoiKenh):
    """Kênh CÓ trong danh sách nhưng cú bấm chuyển kênh lúc được lúc không (lỗi thật 07/12/2026, kênh "AI Short Videos"): YouTube vẫn về Studio của kênh
    đích mà báo không có quyền. `hong` = số cú bấm đầu bị từ chối; `tab_hong` = mọi cú bấm trong tab ban đầu đều bị từ chối, chỉ tab mới mới được."""

    def __init__(self, hong=0, tab_hong=False, **kw):
        super().__init__(**kw)
        self.hong, self.tab_hong, self.so_tab_moi = hong, tab_hong, 0

    def chuot(self, x, y):
        if self.hong > 0 or self.tab_hong:
            self.hong -= 1
            self.da_bam.append(self.co_quyen[round(x / 100)])
            self.url = self.next_url                                               # YouTube về Studio nhưng kênh hoạt động không đổi
            return
        super().chuot(x, y)

    def tab_moi(self):
        self.so_tab_moi += 1
        self.tab_hong, self.url = False, "about:blank"


class ChuyenKenhLaiYoutubeTest(unittest.TestCase):
    """YouTube từ chối sau khi chuyển kênh: chuyển lại, mỗi lần đi vòng qua một kênh trung gian (ở đây dòng 2: bỏ kênh đích 0 và kênh đang hoạt động 1),
    lần cuối trong tab mới, thay vì bỏ cuộc ngay như trước."""

    def mo(self, cs, buoc=None):
        d = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "K", "url": f"https://studio.youtube.com/channel/{MA_KENH[0]}", "ten_kenh": TEN_KENH[0]}
        with mock.patch.object(dang.time, "sleep"):
            dang._yt_mo_kenh(cs, d, d["url"] + "/videos/upload?d=ud", JS_TAI_LEN, "hết giờ", buoc)

    def test_bi_tu_choi_mot_lan_thi_chuyen_lai_trong_tab_cu(self):
        cs, buoc = CuaSoTuChoiChuyenKenh(hong=1, hoat_dong=1), []
        self.mo(cs, buoc.append)
        self.assertEqual((cs.da_bam, cs.hoat_dong, cs.so_tab_moi), ([0, 2, 0], 0, 0))  # đích, trung gian, đích
        self.assertTrue(cs.nhat_ky[-1].endswith("/videos/upload?d=ud"))           # chuyển được thì mở lại đúng trang tải lên
        self.assertIn('Lưu ý: chuyển thẳng sang kênh YouTube này bị báo không có quyền xem kênh, chuyển lại lần 2 qua kênh "CHILL MUSIC" thì được.', buoc)

    def test_tab_hong_thi_lan_cuoi_chuyen_trong_tab_moi(self):
        cs, buoc = CuaSoTuChoiChuyenKenh(tab_hong=True, hoat_dong=1), []
        self.mo(cs, buoc.append)
        self.assertEqual((cs.da_bam, cs.hoat_dong, cs.so_tab_moi), ([0, 2, 0, 2, 0], 0, 1))   # chỉ có một kênh trung gian: lần cuối đi vòng lại qua nó
        self.assertIn('Lưu ý: chuyển thẳng sang kênh YouTube này bị báo không có quyền xem kênh, chuyển lại lần 3 qua kênh "CHILL MUSIC" trong tab mới '
                      "thì được.", buoc)

    def test_van_bi_tu_choi_thi_bao_loi_tam_thoi_kem_dien_bien(self):
        cs = CuaSoTuChoiChuyenKenh(hong=99, hoat_dong=1)
        with self.assertRaises(dang.DangLoi) as cm:
            self.mo(cs)
        loi = str(cm.exception)
        self.assertEqual((cs.da_bam, cs.so_tab_moi), ([0, 2, 0, 2, 0], 1))          # 1 lần + YT_CHUYEN_LAI lần (mỗi lần qua kênh trung gian), rồi dừng
        self.assertIn("dù kênh có trong danh sách của tài khoản (đã chuyển sang nó 3 lần, cả qua kênh khác và trong tab mới)", loi)
        self.assertIn("Bấm Đăng lại sau ít phút", loi)
        self.assertNotIn("đăng nhập lại bằng tài khoản quản lý kênh", loi)        # không đổ cho thiếu quyền khi kênh nằm ngay trong danh sách
        self.assertIn("kênh đang hoạt động = [1] Mặt trời mọc ở phía đông;", loi)
        self.assertIn("diễn biến = lần 1: tự về Studio sau 0s | qua [2] | lần 2: tự về Studio sau 0s | tab mới | qua [2] | lần 3: tự về Studio sau 0s;", loi)
        self.assertIn(f"trang cuối = studio.youtube.com/channel/{MA_KENH[0]}]", loi)

    def test_loi_dai_nhat_van_giu_du_chan_doan_trong_gioi_han(self):
        # diễn biến dài nhất có thể của mỗi lần bấm (YouTube không tự về Studio và phải bấm "Tôi hiểu"); Kho ghi lỗi kèm "YouTube: " ở đầu, cắt ở 700 ký tự
        cs = CuaSoTuChoiChuyenKenh(hong=99, hoat_dong=1)
        nay = [0.0]

        def gio():                                                                 # mỗi lần hỏi giờ trôi 5 giây: vòng chờ đi tới mốc 12 giây rồi tự mở lại Studio
            nay[0] += 5
            return nay[0]

        def chuot(x, y):                                                           # bấm xong YouTube đứng yên ở trang danh sách, không tự về Studio
            cs.da_bam.append(cs.co_quyen[round(x / 100)])

        cs.chuot = chuot
        with mock.patch.object(dang.time, "time", gio), mock.patch.object(dang, "_yt_tat_thong_bao", return_value=True), \
                self.assertRaises(dang.DangLoi) as cm:
            self.mo(cs)
        self.assertIn("lần 1: không tự về Studio, mở lại sau 12s, bấm Tôi hiểu | qua [2] | lần 2: ", str(cm.exception))
        self.assertIn("| lần 3: ", str(cm.exception))
        loi = "YouTube: " + str(cm.exception)
        self.assertLessEqual(len(loi), dang.LOI_TOI_DA, loi)
        self.assertTrue(loi.endswith(f"trang cuối = studio.youtube.com/channel/{MA_KENH[0]}]"))

    def test_khong_mo_duoc_tab_moi_thi_van_thu_lai_trong_tab_cu(self):
        cs = CuaSoTuChoiChuyenKenh(hong=4, hoat_dong=1)
        cs.tab_moi = mock.Mock(side_effect=RuntimeError("hỏng"))
        buoc = []
        self.mo(cs, buoc.append)                                                   # lần 3 vẫn đi vòng và bấm (trong tab cũ) và được
        self.assertEqual((cs.da_bam, cs.hoat_dong), ([0, 2, 0, 2, 0], 0))
        self.assertIn('Lưu ý: chuyển thẳng sang kênh YouTube này bị báo không có quyền xem kênh, chuyển lại lần 3 qua kênh "CHILL MUSIC" thì được.', buoc)

    def test_khong_biet_ten_kenh_thi_khong_chuyen_lai(self):
        cs = CuaSoTuChoiChuyenKenh(hong=99, hoat_dong=1)
        d = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "K", "url": f"https://studio.youtube.com/channel/{MA_KENH[0]}", "ten_kenh": ""}
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi) as cm:
            dang._yt_mo_kenh(cs, d, d["url"], dang.YT_JS_STUDIO_KENH, "hết giờ")
        self.assertEqual((cs.da_bam, cs.so_tab_moi), ([0, 1, 2], 0))              # thử mỗi dòng một lần như cũ, không lặp
        self.assertIn("đăng nhập lại bằng tài khoản quản lý kênh", str(cm.exception))


class CuaSoChanTheoCap(CuaSoDoiKenh):
    """Lỗi thật 07/12/2026, lặp lại được: YouTube từ chối chuyển THẲNG từ một số kênh sang kênh đích (`chan` = các cặp (kênh đang hoạt động, kênh bấm)), vẫn
    về Studio của kênh đích mà báo không có quyền; đứng ở kênh khác thì chuyển được. Bấm lại từ cùng kênh đứng trước thì vẫn hỏng, kể cả trong tab mới."""

    def __init__(self, chan=(), **kw):
        super().__init__(**kw)
        self.chan, self.so_tab_moi = set(chan), 0

    def chuot(self, x, y):
        kenh = self.co_quyen[round(x / 100)]
        if (self.hoat_dong, kenh) in self.chan:
            self.da_bam.append(kenh)
            self.url = self.next_url                                               # YouTube về Studio của kênh đích nhưng kênh hoạt động không đổi
            return
        super().chuot(x, y)

    def tab_moi(self):
        self.so_tab_moi += 1
        self.url = "about:blank"


class DiVongQuaKenhTrungGianTest(unittest.TestCase):
    """Đứng ở "Ẩm thực và Đời sống" thì không sang thẳng "AI Short Videos" được (4/4 lần), đi qua "Sân Khấu Vui Nhộn" hay "Thơ Phạm Review" thì được."""

    def mo(self, cs, dich_i=0, buoc=None):
        d = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "K", "url": f"https://studio.youtube.com/channel/{MA_KENH[dich_i]}",
             "ten_kenh": TEN_KENH[dich_i]}
        with mock.patch.object(dang.time, "sleep"):
            dang._yt_mo_kenh(cs, d, d["url"] + "/videos/upload?d=ud", JS_TAI_LEN, "hết giờ", buoc)

    def test_chuyen_thang_bi_chan_thi_di_vong_qua_kenh_dau_danh_sach(self):
        cs, buoc = CuaSoChanTheoCap(chan={(1, 3)}, hoat_dong=1, co_quyen=(0, 1, 2, 3)), []
        self.mo(cs, 3, buoc.append)
        self.assertEqual((cs.da_bam, cs.hoat_dong, cs.so_tab_moi), ([3, 0, 3], 3, 0))  # thẳng (hỏng), qua dòng 0, rồi kênh đích
        self.assertTrue(cs.nhat_ky[-1].endswith(f"{MA_KENH[3]}/videos/upload?d=ud"))
        self.assertIn('Lưu ý: chuyển thẳng sang kênh YouTube này bị báo không có quyền xem kênh, chuyển lại lần 2 qua kênh "AI Short Film" thì được.', buoc)

    def test_khong_di_vong_qua_kenh_dang_hoat_dong(self):
        cs = CuaSoChanTheoCap(chan={(0, 3)}, hoat_dong=0, co_quyen=(0, 1, 2, 3))   # kênh đang hoạt động ở dòng đầu: bấm nó không đổi gì nên bỏ qua
        self.mo(cs, 3)
        self.assertEqual((cs.da_bam, cs.hoat_dong), ([3, 1, 3], 3))

    def test_kenh_trung_gian_dau_cung_bi_chan_thi_lan_cuoi_qua_kenh_cuoi_danh_sach(self):
        # đứng ở 1, sang 3 hỏng; qua 0 rồi sang 3 cũng hỏng; qua 2 (dòng cuối còn lại) rồi sang 3 thì được, trong tab mới
        cs, buoc = CuaSoChanTheoCap(chan={(1, 3), (0, 3)}, hoat_dong=1, co_quyen=(0, 1, 2, 3)), []
        self.mo(cs, 3, buoc.append)
        self.assertEqual((cs.da_bam, cs.hoat_dong, cs.so_tab_moi), ([3, 0, 3, 2, 3], 3, 1))
        self.assertIn('Lưu ý: chuyển thẳng sang kênh YouTube này bị báo không có quyền xem kênh, chuyển lại lần 3 qua kênh "CHILL MUSIC" trong tab mới '
                      "thì được.", buoc)

    def test_vao_duoc_ngay_khi_bam_kenh_trung_gian_thi_dung(self):
        cs = CuaSoChanTheoCap(chan={(1, 3)}, hoat_dong=1, co_quyen=(0, 1, 2, 3))
        cs._studio_mo_duoc = lambda: f"/channel/{MA_KENH[3]}" in cs.url and cs.hoat_dong in (0, 3)    # kênh trung gian cũng mở được Studio của kênh đích
        self.mo(cs, 3)
        self.assertEqual(cs.da_bam, [3, 0])                                         # không bấm kênh đích lần nữa

    def test_khong_doc_duoc_kenh_dang_hoat_dong_thi_van_di_vong(self):
        cs = CuaSoChanTheoCap(chan={(1, 3)}, hoat_dong=1, co_quyen=(0, 1, 2, 3))
        goc = cs.js
        cs.js = lambda b, timeout=20: "" if b == dang.YT_JS_DONG_HOAT_DONG else goc(b, timeout)   # YouTube bỏ dấu kênh đang hoạt động
        self.mo(cs, 3)
        self.assertEqual((cs.da_bam, cs.hoat_dong), ([3, 0, 3], 3))

    def test_chon_kenh_trung_gian(self):
        self.assertEqual(dang._yt_trung_gian(6, [3], 1), [0, 5])                 # đứng ở dòng 1, đích dòng 3: dòng đầu và dòng cuối còn lại
        self.assertEqual(dang._yt_trung_gian(6, [3], 0), [1, 5])
        self.assertEqual(dang._yt_trung_gian(6, [5], 4), [0, 3])
        self.assertEqual(dang._yt_trung_gian(3, [0], 1), [2])                    # chỉ còn một kênh: không lặp
        self.assertEqual(dang._yt_trung_gian(2, [0], 1), [])                     # không còn kênh nào khác
        self.assertEqual(dang._yt_trung_gian(4, [3], None), [0, 2])              # không biết kênh đang hoạt động


class CdpTabGia:
    """DevTools giả cho `_CuaSo.tab_moi`: ghi lại các lệnh."""

    def __init__(self, dong_loi=False):
        self.lenh, self.dong_loi = [], dong_loi

    def call(self, method, params=None, session=None, timeout=30):
        self.lenh.append((method, params, session))
        if method == "Target.createTarget":
            return {"targetId": "moi"}
        if method == "Target.attachToTarget":
            return {"sessionId": "phien-moi"}
        if method == "Target.closeTarget" and self.dong_loi:
            raise RuntimeError("trang hỏi Rời khỏi trang?")
        return {}


class TabMoiTest(unittest.TestCase):
    def test_mo_tab_moi_cung_co_roi_dong_tab_cu(self):
        cs = dang._CuaSo("youtube", "1280,900")
        cs.cdp, cs.sid, cs.target = CdpTabGia(), "phien-cu", "cu"
        cs.tab_moi()
        self.assertEqual((cs.sid, cs.target), ("phien-moi", "moi"))
        ten = [m for m, _, _ in cs.cdp.lenh]
        self.assertEqual(ten, ["Target.createTarget", "Target.attachToTarget", "Page.enable", "Target.closeTarget"])
        self.assertEqual(cs.cdp.lenh[0][1], {"url": "about:blank", "newWindow": True, "width": 1280, "height": 900})
        self.assertEqual(cs.cdp.lenh[2][2], "phien-moi")                           # bật Page trên tab MỚI
        self.assertEqual(cs.cdp.lenh[3][1], {"targetId": "cu"})

    def test_khong_dong_duoc_tab_cu_thi_van_dung_tab_moi(self):
        cs = dang._CuaSo("youtube", "1280,900")
        cs.cdp, cs.sid, cs.target = CdpTabGia(dong_loi=True), "phien-cu", "cu"
        cs.tab_moi()
        self.assertEqual((cs.sid, cs.target), ("phien-moi", "moi"))


class CdpCuaSoGia:
    """DevTools giả: `Target.getTargets` trả các cửa sổ trong `con`; `Runtime.evaluate` chỉ chạy được khi cửa sổ "w" còn. `loi`: mọi lệnh ném lỗi này."""

    def __init__(self, con=("w",), loi=None, gia_tri=None):
        self.con, self.loi, self.gia_tri, self.so_lan_js = list(con), loi, gia_tri, 0

    def call(self, method, params=None, session=None, timeout=30):
        if method == "Runtime.evaluate":
            self.so_lan_js += 1
        if self.loi:
            raise self.loi
        if method == "Target.getTargets":
            return {"targetInfos": [{"targetId": t} for t in self.con]}
        if "w" not in self.con:
            raise RuntimeError("Session with given id not found.")
        return {"result": {"value": self.gia_tri}}


class MatCuaSoTest(unittest.TestCase):
    """Cửa sổ đăng bài bị đóng giữa lúc chờ tải lên (12/12/2026): phải báo lỗi ngay, không treo cả hàng đăng tới hết hạn."""

    def cua_so(self, cdp, poll=None):
        cs = dang._CuaSo("youtube")
        cs.proc, cs.cdp, cs.sid, cs.target = mock.Mock(poll=lambda: poll), cdp, "s", "w"
        return cs

    def cho(self, cs, han=900, tien_do=True):
        """Chạy `cho` với đồng hồ giả (mỗi lần ngủ là trôi đúng ngần ấy giây); trả (lỗi, số giây đã chờ)."""
        dong_ho = [1000.0]
        with mock.patch.object(dang.time, "time", side_effect=lambda: dong_ho[0]), \
                mock.patch.object(dang.time, "sleep", side_effect=lambda s: dong_ho.__setitem__(0, dong_ho[0] + s)):
            with self.assertRaises(dang.DangLoi) as e:
                cs.cho("x", han, "YouTube tải xong video", tien_do=tien_do)
        return str(e.exception), dong_ho[0] - 1000.0

    def test_cua_so_bi_dong_thi_bao_loi_ngay(self):
        for tien_do in (True, False):
            loi, giay = self.cho(self.cua_so(CdpCuaSoGia(con=["cua-so-khac"])), tien_do=tien_do)
            self.assertIn("Cửa sổ YouTube đã bị đóng khi đang chờ YouTube tải xong video", loi)
            self.assertLess(giay, 5)

    def test_bam_dung_hoac_trinh_duyet_tat_thi_thoat_vong_cho(self):
        loi, giay = self.cho(self.cua_so(CdpCuaSoGia(loi=RuntimeError("Cửa sổ trình duyệt đã đóng")), poll=0))
        self.assertIn("đã bị đóng", loi)
        self.assertLess(giay, 5)

    def test_trinh_duyet_chi_dang_ban_thi_cho_tiep_toi_het_han(self):
        # poll=0: ở trình duyệt chung, `poll` cũng hỏi DevTools nên máy quá tải thì nó báo "đã thoát" nhầm
        loi, giay = self.cho(self.cua_so(CdpCuaSoGia(loi=RuntimeError("Trình duyệt không trả lời (Runtime.evaluate)")), poll=0), han=60)
        self.assertIn("Hết thời gian chờ", loi)
        self.assertGreaterEqual(giay, 60)

    def test_trang_loi_nhat_thoi_ma_cua_so_con_thi_cho_tiep(self):
        cdp = CdpCuaSoGia(gia_tri="ok")
        goc, lan = cdp.call, []

        def call(method, params=None, session=None, timeout=30):
            if method == "Runtime.evaluate" and len(lan) < 10:
                lan.append(1)
                raise RuntimeError("Execution context was destroyed.")
            return goc(method, params, session, timeout)
        cdp.call = call
        with mock.patch.object(dang.time, "sleep"):
            self.assertEqual(self.cua_so(cdp).cho("x", 60, "trang"), "ok")


class CuaSoTuDoiKenh(CuaSoDoiKenh):
    """YouTube KHÔNG hiện trang "không có quyền" mà tự mở Studio của kênh ĐANG HOẠT ĐỘNG dù địa chỉ yêu cầu kênh khác (giả thuyết xấu nhất, chưa
    đo ngoài đời; ngược với ghi chú 28/10/2026): địa chỉ hiện ra mang mã kênh hoạt động và trang tải lên vẫn mở được như bình thường."""

    def di_den(self, url):
        if url.startswith("https://studio.youtube.com/channel/"):
            url = re.sub(r"/channel/UC[A-Za-z0-9_-]{22}", f"/channel/{MA_KENH[self.hoat_dong]}", url, count=1)
        super().di_den(url)

    def _studio_mo_duoc(self):
        return True


class CuaSoKetKenh(CuaSoTuDoiKenh):
    """Như trên, và bấm chuyển kênh KHÔNG có tác dụng: phiên vẫn ở kênh cũ nên mọi lần mở Studio đều ra kênh sai."""

    def chuot(self, x, y):
        self.da_bam.append(self.co_quyen[round(x / 100)])
        self.url = self.next_url


class CuaSoDoiTrangGiua(CuaSoGia):
    """Địa chỉ Studio đúng lúc mở, rồi YouTube đổi sang kênh khác SAU khi tệp video được chọn (đổi kênh giữa chừng)."""

    def __init__(self, ma_luc_mo, ma_sau_khi_chon_tep, **kw):
        super().__init__(**kw)
        self.ma_luc_mo, self.ma_sau, self.da_chon_tep = ma_luc_mo, ma_sau_khi_chon_tep, False

    def dat_tep(self, bo_chon, duong_dan, mo_ta):
        super().dat_tep(bo_chon, duong_dan, mo_ta)
        self.da_chon_tep = True

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == "location.pathname":
            return f"/channel/{self.ma_sau if self.da_chon_tep else self.ma_luc_mo}/videos/upload"
        return super().js(bieu_thuc, timeout)


class ChanDangNhamKenhYoutubeTest(unittest.TestCase):
    """Chốt chặn chống đăng nhầm kênh: Studio mang mã kênh KHÁC kênh đã chọn thì chuyển kênh một lần, vẫn sai thì dừng, không đăng công khai."""

    @staticmethod
    def dich(i):
        return {"id": "0123456789ab", "nen_tang": "youtube", "ten": "K", "url": f"https://studio.youtube.com/channel/{MA_KENH[i]}", "ten_kenh": TEN_KENH[i]}

    def mo(self, cs, dich, buoc=None):
        with mock.patch.object(dang.time, "sleep"):
            dang._yt_mo_kenh(cs, dich, dich["url"] + "/videos/upload?d=ud", JS_TAI_LEN, "hết giờ", buoc)

    def test_studio_tu_mo_kenh_khac_thi_chuyen_kenh_roi_moi_di_tiep(self):
        cs, buoc = CuaSoTuDoiKenh(hoat_dong=1), []
        self.mo(cs, self.dich(0), buoc.append)
        self.assertEqual((cs.da_bam, cs.hoat_dong), ([0], 0))
        self.assertIn(MA_KENH[0], cs.url)                                          # kết thúc ở trang tải lên của ĐÚNG kênh đã chọn
        self.assertEqual([b for b in buoc if b.startswith("Lưu ý")], ["Lưu ý: YouTube đã mở Studio của kênh khác kênh đã chọn, bộ đăng tự chuyển kênh."])

    def test_chuyen_roi_van_sai_kenh_thi_dung_va_chi_chuyen_mot_lan(self):
        cs = CuaSoKetKenh(hoat_dong=1)
        with self.assertRaises(dang.DangLoi) as cm:
            self.mo(cs, self.dich(0))
        loi = str(cm.exception)
        self.assertIn("không đăng nhầm kênh", loi)
        self.assertIn(MA_KENH[1], loi)                                            # kênh đang mở
        self.assertIn(MA_KENH[0], loi)                                            # kênh phải đăng
        self.assertIn("AI Short Film", loi)
        self.assertEqual(cs.da_bam, [0])                                          # chuyển đúng MỘT lần, không lặp mãi

    def test_dang_youtube_khong_tai_len_khi_van_sai_kenh(self):
        cs = CuaSoKetKenh(hoat_dong=1)                                            # không có dat_tep/bam/nhap: cố tải lên sẽ nổ AttributeError
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_youtube(cs, self.dich(0), Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        self.assertIn("không đăng nhầm kênh", str(cm.exception))

    def test_doi_kenh_giua_chung_thi_khong_bam_nut_dang(self):
        cs = CuaSoDoiTrangGiua(KENH, MA_KENH[1], next_truoc_khi_thay=2)
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        self.assertIn("không đăng nhầm kênh", str(cm.exception))
        self.assertIn(("dat_tep", "v.mp4"), cs.nhat_ky)                           # đã tải lên (chỉ là bản nháp)...
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky)                     # ...nhưng KHÔNG bấm Đăng công khai

    def test_chay_thu_cung_bi_chan_khi_sai_kenh(self):
        cs = CuaSoDoiTrangGiua(KENH, MA_KENH[1], next_truoc_khi_thay=2)
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True)
        self.assertNotIsInstance(cm.exception, dang.DangChayThu)                  # chạy thử báo sai kênh chứ không báo "đã tới nút Đăng"

    def test_dung_kenh_thi_dang_binh_thuong(self):
        cs = CuaSoDoiTrangGiua(KENH, KENH, next_truoc_khi_thay=2)                 # địa chỉ luôn là kênh đã chọn
        with mock.patch.object(dang.time, "sleep"):
            link = dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertIn(("bam", "#done-button"), cs.nhat_ky)

    def test_chay_thu_xac_nhan_duoc_kenh_thi_noi_ro(self):
        cs = CuaSoDoiTrangGiua(KENH, KENH, next_truoc_khi_thay=2)
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangChayThu) as cm:
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True)
        self.assertIn(f"Đã xác nhận Studio đang ở đúng kênh {KENH}", str(cm.exception))

    def test_khong_doc_duoc_ma_kenh_luc_dang_thi_van_dang_nhung_ghi_luu_y(self):
        class KhongCoMa(CuaSoGia):
            def js(self, bieu_thuc, timeout=20):
                return "/video/abc123/edit" if bieu_thuc == "location.pathname" else super().js(bieu_thuc, timeout)     # địa chỉ không mang mã kênh

        cs, buoc = KhongCoMa(next_truoc_khi_thay=2), []
        with mock.patch.object(dang.time, "sleep"):
            link = dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append)
        self.assertEqual(link, "https://youtu.be/abc123")                          # không có bằng chứng sai kênh thì không chặn
        self.assertTrue([b for b in buoc if b.startswith("Lưu ý: không đọc được mã kênh")])

    def test_khong_co_bang_chung_sai_kenh_thi_khong_chan(self):
        class Gia:
            def __init__(self, host, duong):
                self.host, self.duong = host, duong

            def js(self, bieu_thuc, timeout=20):
                return {"location.hostname": self.host, "location.pathname": self.duong}.get(bieu_thuc)

        ma = MA_KENH[0]
        for host, duong in (("studio.youtube.com", "/videos/upload"), ("studio.youtube.com", "/video/abc123/edit"), ("studio.youtube.com", None),
                            ("studio.youtube.com", True), ("www.youtube.com", f"/channel/{MA_KENH[1]}"), ("accounts.google.com", "/")):
            with self.subTest(host=host, duong=duong):
                dang._yt_phai_dung_kenh(Gia(host, duong), self.dich(0), ma)       # không đọc được mã kênh Studio thì cho qua
        dang._yt_phai_dung_kenh(Gia("studio.youtube.com", f"/channel/{ma}/videos/upload"), self.dich(0), ma)    # đúng kênh
        with self.assertRaises(dang.DangLoi):
            dang._yt_phai_dung_kenh(Gia("studio.youtube.com", f"/channel/{MA_KENH[1]}/videos/upload"), self.dich(0), ma)


class CuaSoHopThoai(CuaSoGia):
    """Sau khi chọn tệp, YouTube hiện hộp thoại "Bạn đã hoàn tất... hãy thử làm mới trang" đè lên bước Chọn tệp và chặn trang nhập chi tiết cho tới khi trang
    được làm mới (ảnh chụp 02/11/2026). `so_lan_hien`: hiện sau bao nhiêu lần chọn tệp đầu (sau đó trang chạy bình thường)."""
    CHU = "Bạn đã hoàn tất Bạn đã có quyền sử dụng tính năng này rồi. Hãy thử làm mới trang. Đã hiểu"

    def __init__(self, so_lan_hien=1, co_nut=True, **kw):
        super().__init__(**kw)
        self.so_lan_hien, self.co_nut, self.da_chon, self.dang_chan = so_lan_hien, co_nut, 0, False

    def dat_tep(self, bo_chon, duong_dan, mo_ta):
        super().dat_tep(bo_chon, duong_dan, mo_ta)
        self.da_chon += 1
        self.dang_chan = self.da_chon <= self.so_lan_hien

    def di_den(self, url):
        super().di_den(url)
        self.dang_chan = False                                                    # làm mới trang thì hộp thoại biến mất

    def chuot(self, x, y):
        self.nhat_ky.append(("chuot", x, y))

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == dang.YT_JS_CHI_TIET:
            return not self.dang_chan
        if bieu_thuc == dang.YT_JS_HOP_THOAI_LAM_MOI:
            return json.dumps({"chu": self.CHU, "nut": {"x": 640, "y": 427} if self.co_nut else None}) if self.dang_chan else ""
        return super().js(bieu_thuc, timeout)


class HopThoaiLamMoiYoutubeTest(unittest.TestCase):
    """Hộp thoại "Bạn đã hoàn tất" chặn bộ đăng (người dùng báo "nhấn đăng lại nó hiện hộp thoại nên hệ thống không tiếp tục thao tác được")."""
    UPLOAD = f"{LINK}/videos/upload?d=ud"

    def chay(self, cs, chay_thu=False):
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TRANG_TOI_DA", 0.2):
            link = dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, chay_thu)
        return link, buoc

    def test_hien_mot_lan_thi_bam_da_hieu_lam_moi_va_chon_lai_tep(self):
        cs = CuaSoHopThoai(so_lan_hien=1, next_truoc_khi_thay=0)
        link, buoc = self.chay(cs)
        self.assertEqual(link, "https://youtu.be/abc123")                          # sau khi làm mới thì đăng bình thường
        ops = [o for o in cs.nhat_ky if o[0] in ("di_den", "dat_tep", "chuot")]
        self.assertEqual([o[0] for o in ops], ["di_den", "dat_tep", "chuot", "di_den", "dat_tep"])    # chọn tệp, bấm Đã hiểu, mở lại trang tải lên, chọn lại tệp
        self.assertEqual(ops[2], ("chuot", 640, 427))                              # bấm bằng chuột thật vào nút "Đã hiểu"
        self.assertEqual((ops[0][1], ops[3][1]), (self.UPLOAD, self.UPLOAD))       # mở lại ĐÚNG trang tải lên của kênh đã chọn
        self.assertTrue([b for b in buoc if b.startswith("Lưu ý: YouTube hiện hộp thoại «Bạn đã hoàn tất")])

    def test_khong_thay_nut_bam_duoc_thi_van_lam_moi_trang(self):
        cs = CuaSoHopThoai(so_lan_hien=1, co_nut=False, next_truoc_khi_thay=0)
        link, _ = self.chay(cs)
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertFalse([o for o in cs.nhat_ky if o[0] == "chuot"])               # không có nút "Đã hiểu" nhận ra được thì không bấm bừa
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "dat_tep"]), 2)

    def test_hien_mai_thi_dung_sau_hai_lan_lam_moi_va_khong_bam_dang(self):
        cs = CuaSoHopThoai(so_lan_hien=99, next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TRANG_TOI_DA", 0.2), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        loi = str(cm.exception)
        self.assertIn("YouTube cứ hiện hộp thoại «Bạn đã hoàn tất", loi)
        self.assertIn(f"làm mới trang {dang.YT_LAM_MOI_TOI_DA} lần", loi)
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "dat_tep"]), dang.YT_LAM_MOI_TOI_DA + 1)    # chọn tệp 3 lần rồi bỏ cuộc, không lặp mãi
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky)

    def test_chay_thu_cung_xu_ly_hop_thoai(self):
        cs = CuaSoHopThoai(so_lan_hien=1, next_truoc_khi_thay=0)
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TRANG_TOI_DA", 0.2), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True)
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "dat_tep"]), 2)

    def test_hop_thoai_nhan_ra_theo_chu_khong_nham_trang_binh_thuong(self):
        class Gia:
            def __init__(self, v):
                self.v = v

            def js(self, bieu_thuc, timeout=20):
                return self.v

        d = dang._yt_hop_thoai_lam_moi(Gia(json.dumps({"chu": "x", "nut": None})))
        self.assertEqual(d, {"chu": "x", "nut": None})
        for v in ("", None, True, "không phải JSON", "[1]"):
            self.assertIsNone(dang._yt_hop_thoai_lam_moi(Gia(v)), v)


class ChanDoanHopThoaiYoutubeTest(unittest.TestCase):
    """Lỗi của bộ đăng YouTube tự nói trang và hộp thoại đang hiện lúc đó (người dùng báo "YouTube hay hiển thị hộp thoại" mà chưa biết hộp thoại gì)."""

    class CuaSoKetChiTiet(CuaSoGia):
        """Sau khi chọn tệp, trang nhập chi tiết không bao giờ hiện (có hộp thoại chặn)."""

        def __init__(self, chan_doan, **kw):
            super().__init__(**kw)
            self.chan_doan = chan_doan

        def js(self, bieu_thuc, timeout=20):
            if bieu_thuc == dang.YT_JS_CHI_TIET:
                return False
            return self.chan_doan if bieu_thuc == dang.YT_JS_CHAN_DOAN else super().js(bieu_thuc, timeout)

    def chay(self, cs):
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TRANG_TOI_DA", 0.2), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        return str(cm.exception)

    def test_loi_kem_trang_va_hop_thoai_dang_hien(self):
        d = json.dumps({"h": "studio.youtube.com", "p": f"/channel/{KENH}/videos/upload", "u": "Tải lên bị gián đoạn",
                        "d": ["Xác minh để tải lên video dài hơn 15 phút", "Rời khỏi trang web này?"]})
        loi = self.chay(self.CuaSoKetChiTiet(d))
        self.assertTrue(loi.startswith("Hết thời gian chờ trang nhập chi tiết video."))                      # lỗi gốc vẫn ở đầu
        self.assertIn(f"[Trang lúc lỗi: trang = studio.youtube.com/channel/{KENH}/videos/upload;", loi)
        self.assertIn("hộp thoại đang hiện = «Xác minh để tải lên video dài hơn 15 phút» | «Rời khỏi trang web này?»", loi)
        self.assertIn("hộp thoại tải lên = «Tải lên bị gián đoạn»", loi)

    def test_khong_doc_duoc_chan_doan_thi_giu_nguyen_loi_goc(self):
        for v in (True, None, "", "không phải JSON", "[1, 2]"):
            with self.subTest(v=v):
                loi = self.chay(self.CuaSoKetChiTiet(v))
                self.assertEqual(loi, "Hết thời gian chờ trang nhập chi tiết video.")

    def test_loi_chay_thu_va_loi_sai_kenh_khong_bi_noi_them(self):
        cs = CuaSoKetKenh(hoat_dong=1)                                          # lỗi "không đăng nhầm kênh" đã tự đủ thông tin
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_youtube(cs, ChanDangNhamKenhYoutubeTest.dich(0), Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None)
        self.assertNotIn("[Trang lúc lỗi:", str(cm.exception))
        cs2 = CuaSoGia(next_truoc_khi_thay=0)                                   # DangChayThu đi qua nguyên vẹn
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangChayThu):
            dang._dang_youtube(cs2, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, True)

    def test_loi_dai_khong_bi_cat_o_300_ky_tu(self):
        self.assertGreaterEqual(dang.LOI_TOI_DA, 700)                           # đoạn "[Chẩn đoán: ...]" của chuyển kênh dài ~600 ký tự


class CuaSoThongBaoCaNhan(CuaSoDoiKenh):
    """Trang "Tất cả các kênh" hiện thông báo "Hoạt động cá nhân của bạn... sẽ được ghi nhận vào tài khoản cá nhân" (kênh được chia sẻ quyền, ảnh chụp 02/11/2026) đè lên
    danh sách: cú bấm vào dòng kênh bị hộp thoại nuốt cho tới khi bấm "Tôi hiểu"."""
    NUT = (500, 440)

    def __init__(self, co_nut=True, **kw):
        super().__init__(**kw)
        self.co_thong_bao, self.da_bam_tb, self.bi_chan, self.co_nut = False, 0, 0, co_nut

    def di_den(self, url):
        super().di_den(url)
        self.co_thong_bao = "channel_switcher" in url                              # mỗi lần mở danh sách kênh lại hiện thông báo

    def chuot(self, x, y):
        if self.co_thong_bao and (x, y) == self.NUT:
            self.co_thong_bao, self.da_bam_tb = False, self.da_bam_tb + 1
        elif self.co_thong_bao:
            self.bi_chan += 1                                                      # cú bấm rơi vào hộp thoại, danh sách không nhận được
        else:
            super().chuot(x, y)

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == dang.YT_JS_THONG_BAO_CA_NHAN:
            if not self.co_thong_bao:
                return ""
            return json.dumps({"chu": "Hoạt động cá nhân của bạn, chẳng hạn như tìm kiếm và xem video...", "nut": {"x": self.NUT[0], "y": self.NUT[1]} if self.co_nut else None})
        return super().js(bieu_thuc, timeout)


class ThongBaoCaNhanYoutubeTest(unittest.TestCase):
    """Chuyển kênh khi YouTube hiện thông báo "Hoạt động cá nhân của bạn..." (người dùng báo "chỉ cần nhấn Tôi hiểu là tiếp tục được nhưng hệ thống bị đơ")."""

    def mo(self, cs):
        d = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "K", "url": f"https://studio.youtube.com/channel/{MA_KENH[0]}", "ten_kenh": TEN_KENH[0]}
        with mock.patch.object(dang.time, "sleep"):
            dang._yt_mo_kenh(cs, d, d["url"] + "/videos/upload?d=ud", JS_TAI_LEN, "hết giờ")

    def test_bam_toi_hieu_truoc_khi_chon_kenh_thi_chuyen_duoc(self):
        cs = CuaSoThongBaoCaNhan(hoat_dong=1)
        self.mo(cs)
        self.assertEqual(cs.da_bam_tb, 1)                                          # đã bấm "Tôi hiểu"
        self.assertEqual(cs.bi_chan, 0)                                            # và không cú bấm nào bị hộp thoại nuốt
        self.assertEqual((cs.da_bam, cs.hoat_dong), ([0], 0))                      # chuyển kênh được

    def test_khong_co_thong_bao_thi_khong_bam_them_gi(self):
        cs = CuaSoDoiKenh(hoat_dong=1)
        self.mo(cs)
        self.assertEqual(cs.da_bam, [0])

    def test_co_thong_bao_ma_khong_co_nut_an_toan_thi_khong_bam_bua(self):
        cs = CuaSoThongBaoCaNhan(hoat_dong=1, co_nut=False)
        self.assertFalse(dang._yt_tat_thong_bao(cs))                               # không thấy nhãn "Tôi hiểu"... thì không bấm
        self.assertEqual((cs.da_bam_tb, cs.bi_chan), (0, 0))

    def test_tat_thong_bao_tra_true_khi_da_bam_va_false_khi_khong_co(self):
        cs = CuaSoThongBaoCaNhan(hoat_dong=1)
        cs.co_thong_bao = True
        self.assertTrue(dang._yt_tat_thong_bao(cs))
        self.assertFalse(dang._yt_tat_thong_bao(cs))


class ThongTinKenhKhacTest(unittest.TestCase):
    """Nút làm mới tên và logo của kênh không phải kênh đang hoạt động: trước đây báo "sai kênh, không có quyền" dù cùng tài khoản."""

    def test_lay_ten_va_logo_cua_kenh_khac_thi_tu_chuyen_kenh(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(dang, "DICH_FILE", Path(tmp) / "dich_dang.json"), \
                mock.patch.object(dang, "ANH_DIR", Path(tmp) / "anh"), mock.patch.object(dang, "_can_dang_nhap"), \
                mock.patch.object(dang.time, "sleep"), \
                mock.patch.object(dang, "_CuaSo", lambda nt, kt="1280,900": CuaSoDoiKenh(nt, kt, hoat_dong=1)):
            muc = dang.them_dich("youtube", "", f"https://studio.youtube.com/channel/{MA_KENH[0]}")
            out = dang.lay_thong_tin(muc["id"])
        self.assertEqual(out["ten_kenh"], "AI Short Film")
        self.assertEqual(CuaSoDoiKenh.ban_cuoi.da_bam, [0])


class HashtagTest(unittest.TestCase):
    def test_voi_hashtag_noi_o_doan_cuoi(self):
        self.assertEqual(dang._voi_hashtag("Mô tả", ["pokemon", "xuhuong"]), "Mô tả\n\n#pokemon #xuhuong")
        self.assertEqual(dang._voi_hashtag("Mô tả", []), "Mô tả")
        self.assertEqual(dang._voi_hashtag("", ["a"]), "#a")

    def test_cat_giu_hashtag_khi_mo_ta_qua_dai(self):
        chu = "m" * 500 + "\n\n#pokemon #xuhuong"
        out = dang._cat(chu, 100)
        self.assertEqual(len(out), 100)
        self.assertTrue(out.endswith("\n\n#pokemon #xuhuong"))                 # cắt phần mô tả, không cắt hashtag
        self.assertEqual(dang._cat("ngắn\n\n#a", 100), "ngắn\n\n#a")
        self.assertEqual(dang._cat("x" * 300, 100), "x" * 100)                 # không có hashtag: cắt như cũ
        self.assertEqual(dang._cat("mô tả dài\n\nhết, không phải hashtag " * 20, 50), (("mô tả dài\n\nhết, không phải hashtag " * 20)[:50]))

    def test_dung_hashtag_ai_da_goi_y_o_buoc_viet_ten(self):
        with mock.patch.object(dang.dich, "suggest_hashtags", side_effect=AssertionError("bước đăng không gọi AI")):
            self.assertEqual(dang._hashtag_cua({"id": "m1", "hashtags": ["pokemon", "#xuhuong"]}), ["pokemon", "xuhuong"])
            self.assertEqual(dang._hashtag_cua({"id": "m1", "hashtags": []}), [])          # đã gợi ý mà rỗng

    def test_chua_co_hashtag_thi_dang_khong_hashtag_khong_goi_ai(self):
        # 20/11/2026: mọi việc AI nằm ở quy trình; bước đăng KHÔNG gợi ý bù dù AI đang bật
        with mock.patch.object(dang.dich, "suggest_hashtags", side_effect=AssertionError("bước đăng không gọi AI")):
            self.assertEqual(dang._hashtag_cua({"id": "m1"}), [])
            self.assertEqual(dang._hashtag_cua({"id": "m1", "hashtags": None}), [])

    def test_buoc_dang_khong_goi_ai(self):
        """Quy ước của người dùng (20/11/2026): tầng Studio chỉ đăng video, không làm gì liên quan đến AI. Quét mã nguồn ba module đăng thành
        phẩm: không được gọi hàm AI nào (viết tên/mô tả, hashtag, dịch, ảnh bìa, AI web). `chat_web._launch`/`_shutdown` chỉ là mở trình duyệt."""
        from pathlib import Path
        goc = Path(__file__).resolve().parents[2] / "backend"
        cam = ("suggest_hashtags", "compose_meta", "translate_texts", "_translate_meta", "chatgpt_web", "gemini_web", "grok_web", "meta_web",
               "qwen_web", "claude_web", "lam_moi_thumbnail", "kiem_anh_bia", "chat_web.ask", "chat_web.enabled", "viet_hoa_muc", "dich_som",
               "dich_dai", "hieu_dinh", "chinh_sua_bai_dang")
        for tep in ("tu_dong_hoa/services/dang_trinh_duyet.py", "tu_dong_hoa/services/gui_studio.py", "tang/services/tang_studio.py"):
            ma = (goc / tep).read_text(encoding="utf-8")
            for ten in cam:
                self.assertNotIn(ten, ma, f"{tep} gọi AI ({ten}): việc AI phải làm ở quy trình")


class CuaSoTt:
    """Thay `_CuaSo` cho TikTok Studio. `hop_thoai`: sau khi bấm Đăng hiện hộp thoại hỏi "Đăng ngay" (TikTok chưa kiểm tra xong)."""

    def __init__(self, het_han=False, hop_thoai=False, quyen="Người có thể nhìn thấy bài đăng này\nMọi người", o_mo_ta=lambda x: x):
        self.nhat_ky, self.het_han, self.hop_thoai, self.da_dang = [], het_han, hop_thoai, False
        self.nen_tang, self.quyen, self.o_mo_ta, self.da_nhap = "tiktok", quyen, o_mo_ta, ""

    def di_den(self, url):
        self.nhat_ky.append(("di_den", url))

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == "location.pathname":
            if self.het_han:
                return "/login"
            return "/tiktokstudio/content" if self.da_dang and not self.hop_thoai else "/tiktokstudio/upload"
        if "innerText" in bieu_thuc and "video_visibility_container" in bieu_thuc:
            return self.quyen
        if "innerText" in bieu_thuc and "DraftEditor" in bieu_thuc:
            return self.o_mo_ta(self.da_nhap)                 # nội dung ô mô tả đọc lại
        return True

    def dat_tep(self, bo_chon, duong_dan, mo_ta):
        self.nhat_ky.append(("dat_tep", bo_chon, str(duong_dan)))

    def cho(self, bieu_thuc, timeout, mo_ta, tien_do=False):
        self.nhat_ky.append(("cho", mo_ta))
        return True

    def nhap(self, bo_chon, chu, mo_ta):
        self.nhat_ky.append(("nhap", bo_chon, chu))
        self.da_nhap = chu

    go_tung_dong = nhap                                       # ô mô tả TikTok gõ từng dòng (`_CuaSo.go_tung_dong`); ghi nhật ký như `nhap`

    def roi_o_soan(self):
        self.nhat_ky.append(("roi_o_soan",))

    def bam(self, bo_chon, mo_ta):
        self.nhat_ky.append(("bam", bo_chon))
        self.da_dang = True

    def trang_thai_nut(self, chu, o_duoi=False):
        return "enabled" if self.hop_thoai and self.da_dang and chu == dang.TT_XAC_NHAN else "none"

    def bam_nut(self, chu, mo_ta, o_duoi=False):
        self.nhat_ky.append(("bam_nut", chu))
        self.hop_thoai = False


class DangTiktokTest(unittest.TestCase):
    dich = {"id": "0123456789ab", "nen_tang": "tiktok", "ten": "TT", "url": "https://www.tiktok.com/@ten.tai_khoan"}

    def chay(self, cs, chay_thu=False, tieu_de="Tiêu đề", mo_ta="Mô tả"):
        with mock.patch.object(dang.time, "sleep"):
            return dang._dang_tiktok(cs, self.dich, Path("v.mp4"), tieu_de, mo_ta, "PUBLIC", lambda s: None, chay_thu)

    def test_mo_studio_dat_file_thay_mo_ta_roi_bam_dang(self):
        cs = CuaSoTt()
        self.assertEqual(self.chay(cs), "")
        self.assertEqual(cs.nhat_ky[0], ("di_den", dang.TT_UPLOAD_URL))
        self.assertEqual(cs.nhat_ky[1], ("dat_tep", "input[type=file]", "v.mp4"))
        self.assertIn(("nhap", ".public-DraftEditor-content", "Tiêu đề\nMô tả"), cs.nhat_ky)
        self.assertEqual([o for o in cs.nhat_ky if o[0] == "bam"], [("bam", 'button[data-e2e="post_video_button"]')])

    def test_chay_thu_dung_truoc_nut_dang(self):
        cs = CuaSoTt()
        with self.assertRaises(dang.DangChayThu):
            self.chay(cs, chay_thu=True)
        self.assertFalse(any(o[0] == "bam" for o in cs.nhat_ky))

    def test_hop_thoai_dang_ngay_duoc_bam_roi_moi_xong(self):
        cs = CuaSoTt(hop_thoai=True)
        self.assertEqual(self.chay(cs), "")
        self.assertIn(("bam_nut", dang.TT_XAC_NHAN), cs.nhat_ky)

    def test_mo_ta_dien_sau_khi_tai_xong_va_doc_lai(self):
        cs = CuaSoTt()
        self.chay(cs)
        thu_tu = [o[1] if o[0] == "cho" else o[0] for o in cs.nhat_ky]
        self.assertLess(thu_tu.index("TikTok tải xong video và bật nút Đăng"), thu_tu.index("nhap"))   # điền sau khi tải xong, tránh bị TikTok ghi đè

    def test_mo_ta_bi_ghi_de_thi_thu_lai_roi_bao_loi_va_khong_dang(self):
        cs = CuaSoTt(o_mo_ta=lambda x: "chỉ còn mô tả")                  # TikTok luôn ghi đè mất dòng tiêu đề
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs)
        self.assertIn("không đăng", str(cm.exception))
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "nhap"]), 3)
        self.assertFalse(any(o[0] == "bam" for o in cs.nhat_ky))

    def test_quyen_rieng_tu_khong_phai_moi_nguoi_thi_khong_dang(self):
        cs = CuaSoTt(quyen="Người có thể nhìn thấy bài đăng này\nChỉ mình tôi")
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs)
        self.assertIn("Mọi người", str(cm.exception))
        self.assertFalse(any(o[0] == "bam" for o in cs.nhat_ky))

    def test_phien_het_han(self):
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(CuaSoTt(het_han=True))
        self.assertIn("Đăng nhập lại", str(cm.exception))

    def test_mo_ta_cat_dung_gioi_han(self):
        cs = CuaSoTt()
        self.chay(cs, mo_ta="m" * 9000)
        chu = next(o[2] for o in cs.nhat_ky if o[0] == "nhap")
        self.assertEqual(len(chu), dang.TT_MO_TA_TOI_DA)

    # Lỗi thật 04 và 05/12/2026: bài lên với caption "-" (mất dòng tiêu đề) dù ô hiện đủ chữ: đọc TRẠNG THÁI trình soạn, gõ lại, đọc lại ngay trước nút Đăng
    @staticmethod
    def lan_doc(*ket_qua):
        """o_mo_ta đọc lần lượt theo `ket_qua` (None = đúng chữ đã gõ), hết danh sách thì đúng chữ đã gõ."""
        it = iter(ket_qua)
        return lambda x: (lambda r: x if r is None else r)(next(it, None))

    def test_ga_xong_cho_o_mat_focus_roi_moi_doc_lai(self):
        cs = CuaSoTt()
        self.chay(cs)
        ten = [o[0] for o in cs.nhat_ky]
        self.assertLess(ten.index("nhap"), ten.index("roi_o_soan"))

    def test_trinh_soan_mat_dong_tieu_de_thi_go_lai(self):
        cs = CuaSoTt(o_mo_ta=self.lan_doc("Mô tả"))                     # lần đầu trình soạn chỉ còn dòng mô tả
        self.chay(cs)
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "nhap"]), 2)
        self.assertTrue(cs.da_dang)

    def test_mat_mo_ta_sau_khi_dien_thi_dien_lai_truoc_khi_bam_dang(self):
        buoc = []
        cs = CuaSoTt(o_mo_ta=self.lan_doc(None, "-"))                     # điền xong đọc đúng, tới trước nút Đăng thì chỉ còn "-"
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_tiktok(cs, self.dich, Path("v.mp4"), "Tiêu đề", "-x", "PUBLIC", buoc.append)
        ten = [o[0] for o in cs.nhat_ky]
        self.assertEqual(ten.count("nhap"), 2)
        self.assertLess(len(ten) - 1 - ten[::-1].index("nhap"), ten.index("bam"))   # lần gõ lại đứng trước nút Đăng
        self.assertIn("TikTok làm mất mô tả đã điền, đang điền lại...", buoc)

    def test_mat_mo_ta_truoc_nut_dang_ma_go_lai_khong_duoc_thi_khong_dang(self):
        cs = CuaSoTt(o_mo_ta=self.lan_doc(None, "-", "-", "-", "-"))
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs)
        self.assertIn("không đăng", str(cm.exception))
        self.assertFalse(any(o[0] == "bam" for o in cs.nhat_ky))

    def test_chay_thu_cung_doc_lai_truoc_nut_dang(self):
        cs = CuaSoTt(o_mo_ta=self.lan_doc(None, "-"))
        with self.assertRaises(dang.DangChayThu):
            self.chay(cs, chay_thu=True)
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "nhap"]), 2)


class MoTaRacTest(unittest.TestCase):
    """Mô tả không có chữ cái / chữ số nào là rác, không đăng (thành phẩm "AI Short Videos" có mô tả "-")."""

    def test_bo_mo_ta_chi_co_dau(self):
        for rac in ("-", " - ", "...", "—", "-\n-", "#"):
            self.assertEqual(dang._noi_dung({"title": "Tên", "description": rac}), ("Tên", ""), rac)

    def test_giu_mo_ta_co_chu(self):
        self.assertEqual(dang._noi_dung({"title": "Tên", "description": "- Phần 2 -"}), ("Tên", "- Phần 2 -"))
        self.assertEqual(dang._noi_dung({"title": "Tên", "description": "2026"}), ("Tên", "2026"))

    def test_tiktok_chi_dang_tieu_de_khi_mo_ta_la_rac(self):
        tieu_de, mo_ta = dang._noi_dung({"title": "A Phúc bắt nạt Đậu Đậu", "description": "-"})
        cs = CuaSoTt()
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_tiktok(cs, DangTiktokTest.dich, Path("v.mp4"), tieu_de, mo_ta, "PUBLIC", lambda s: None)
        self.assertIn(("nhap", dang.TT_O_MO_TA, "A Phúc bắt nạt Đậu Đậu"), cs.nhat_ky)


class GoTungDongTest(unittest.TestCase):
    """`_CuaSo.go_tung_dong` thật: chọn hết ô, gõ từng dòng, phím Enter thật giữa các dòng (dòng trống = chỉ Enter)."""

    def test_go_tung_dong_va_enter_giua_cac_dong(self):
        cs, goi = dang._CuaSo("tiktok"), []
        cs.sid, cs.cdp = "s", mock.Mock()
        cs.cdp.call.side_effect = lambda ten, tham_so=None, **k: goi.append(
            (ten, tham_so.get("text") if ten == "Input.insertText" else (tham_so["type"], tham_so["key"], tham_so.get("text"))))
        with mock.patch.object(cs, "js", return_value=True) as js:
            cs.go_tung_dong(dang.TT_O_MO_TA, "Tiêu đề\nMô tả\n\n#a #b", "ô mô tả")
        self.assertIn("selectAll", js.call_args[0][0])
        enter = [("Input.dispatchKeyEvent", ("keyDown", "Enter", "\r")), ("Input.dispatchKeyEvent", ("keyUp", "Enter", None))]
        self.assertEqual(goi, [("Input.insertText", "Tiêu đề"), *enter, ("Input.insertText", "Mô tả"), *enter, *enter, ("Input.insertText", "#a #b")])

    def test_khong_thay_o_thi_bao_loi_va_khong_go(self):
        cs = dang._CuaSo("tiktok")
        cs.sid, cs.cdp = "s", mock.Mock()
        with mock.patch.object(cs, "js", return_value=False), self.assertRaises(dang.DangLoi):
            cs.go_tung_dong(dang.TT_O_MO_TA, "a\nb", "ô mô tả")
        cs.cdp.call.assert_not_called()


class JsMoTaTiktokTest(unittest.TestCase):
    """Chạy NGUYÊN VĂN `TT_JS_MO_TA` bằng Node trên ô soạn giả: đọc `editorState` của Draft.js qua cây fiber React, không có thì `innerText`."""

    TRANG = r"""
const ed = t => ({getCurrentContent: () => ({getPlainText: () => t})});
const kieu = process.argv[3];
const draft = {memoizedProps: {editorState: ed('Tiêu đề\n-')}, return: null};
const boc = {memoizedProps: {className: 'x'}, return: draft};
const o = {innerText: 'chữ trong ô'};
if (kieu !== 'khong_fiber') o['__reactFiber$abc'] = {memoizedProps: {children: []}, return: kieu === 'khong_state' ? null : boc};
globalThis.document = {querySelector: s => kieu === 'khong_o' ? null : o};
console.log(JSON.stringify(eval(require('fs').readFileSync(process.argv[2], 'utf8'))));
"""

    def node(self, kieu):
        import shutil, subprocess, tempfile
        node = shutil.which("node")
        if not node:
            self.skipTest("không có Node")
        with tempfile.TemporaryDirectory() as d:
            js, trang = Path(d) / "bt.js", Path(d) / "trang.js"
            js.write_text(dang.TT_JS_MO_TA, encoding="utf-8")
            trang.write_text(self.TRANG, encoding="utf-8")
            r = subprocess.run([node, str(trang), str(js), kieu], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_doc_trang_thai_trinh_soan(self):
        self.assertEqual(self.node("co_state"), "Tiêu đề\n-")

    def test_khong_doc_duoc_trang_thai_thi_dung_chu_trong_o(self):
        self.assertEqual(self.node("khong_state"), "chữ trong ô")
        self.assertEqual(self.node("khong_fiber"), "chữ trong ô")

    def test_khong_co_o(self):
        self.assertEqual(self.node("khong_o"), "")


class CuaSoTtBia(CuaSoTt):
    """CuaSoTt có mục "Ảnh bìa" như TikTok Studio thật (dò 04/11/2026): `div.edit-container` mở hộp thoại, hộp thoại có ô chọn tệp và nút Hủy/Lưu, Lưu thì hộp thoại đóng
    và `src` của ảnh trong khung ảnh bìa đổi. `co_nut_sua`/`co_o_anh`/`o_anh_loi`/`luu_khong_doi_anh`/`luu_khong_dong` mô phỏng giao diện đổi hoặc TikTok không nhận ảnh."""

    def __init__(self, co_nut_sua=True, co_o_anh=True, o_anh_loi=False, luu_khong_doi_anh=False, luu_khong_dong=False, **kw):
        super().__init__(**kw)
        self.co_nut_sua, self.co_o_anh, self.o_anh_loi = co_nut_sua, co_o_anh, o_anh_loi
        self.luu_khong_doi_anh, self.luu_khong_dong = luu_khong_doi_anh, luu_khong_dong
        self.src, self.hop_mo, self.da_dat_anh, self.so_lan_luu, self.so_lan_huy = "blob:khung-hinh-goc", False, False, 0, 0

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == dang.TT_JS_ANH_BIA_SRC:
            return self.src
        if bieu_thuc == dang.TT_JS_MO_ANH_BIA:
            if not self.co_nut_sua:
                return False
            self.hop_mo = True
            self.nhat_ky.append(("mo_hop_anh_bia",))
            return True
        if bieu_thuc == dang.TT_JS_HOP_ANH_BIA_MO:
            return self.hop_mo
        if bieu_thuc == dang.TT_JS_NUT_HOP_ANH_BIA % (json.dumps(list(dang.TT_LUU_ANH_BIA)), "hb.length-1"):
            if not self.hop_mo or not self.da_dat_anh:                # chưa có ảnh thì nút Lưu chưa bấm được
                return False
            self.so_lan_luu += 1
            self.nhat_ky.append(("luu_anh_bia",))
            if not self.luu_khong_doi_anh:
                self.src = "blob:anh-bia-moi"
            if not self.luu_khong_dong:
                self.hop_mo = False
            return True
        if bieu_thuc == dang.TT_JS_NUT_HOP_ANH_BIA % (json.dumps(list(dang.TT_HUY_ANH_BIA)), "0"):
            if not self.hop_mo:
                return False
            self.so_lan_huy += 1
            self.hop_mo = False
            return True
        return super().js(bieu_thuc, timeout)

    def cho(self, bieu_thuc, timeout, mo_ta, tien_do=False):
        if bieu_thuc == dang.TT_JS_HOP_ANH_BIA_MO or bieu_thuc.startswith("(()=>{const vis") and "header-right" in bieu_thuc:
            ket_qua = self.js(bieu_thuc)                              # các biểu thức này có tác dụng phụ (bấm Lưu), phải chạy thật như `_CuaSo.cho`
            if not ket_qua:
                raise dang.DangLoi(f"Hết thời gian chờ {mo_ta}.")
            return ket_qua
        return super().cho(bieu_thuc, timeout, mo_ta, tien_do)

    def dat_tep(self, bo_chon, duong_dan, mo_ta):
        if bo_chon == dang.TT_O_ANH_BIA:
            if not self.co_o_anh or not self.hop_mo:
                raise dang.DangLoi(f"Không thấy {mo_ta}.")
            if self.o_anh_loi:
                raise dang.DangLoi("DevTools từ chối đặt tệp.")
            self.nhat_ky.append(("anh_bia", str(duong_dan)))
            self.da_dat_anh = True
            return
        super().dat_tep(bo_chon, duong_dan, mo_ta)


class AnhBiaTiktokTest(unittest.TestCase):
    """Ảnh bìa riêng của TikTok: mở hộp thoại "Chỉnh sửa ảnh bìa", đặt tệp, Lưu, xác nhận ảnh đổi. KHÔNG BAO GIỜ chặn việc đăng."""

    def chay(self, cs, anh=Path("bia.jpg"), chay_thu=False):
        buoc = []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TT_ANH_BIA_CHO", 0.05), mock.patch.object(dang, "TT_ANH_BIA_CHO_NHAN", 0.05):
            try:
                dang._dang_tiktok(cs, DangTiktokTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append, chay_thu, False, anh)
            except dang.DangChayThu:
                if not chay_thu:
                    raise
        return buoc

    def lan_dang(self, cs):
        return [o for o in cs.nhat_ky if o[0] == "bam"]

    def test_dat_anh_bia_roi_luu_va_xac_nhan_anh_doi_khong_co_luu_y(self):
        cs = CuaSoTtBia()
        buoc = self.chay(cs)
        self.assertIn(("anh_bia", "bia.jpg"), cs.nhat_ky)
        self.assertEqual((cs.so_lan_luu, cs.so_lan_huy, cs.hop_mo, cs.src), (1, 0, False, "blob:anh-bia-moi"))
        self.assertFalse(any(b.startswith("Lưu ý") for b in buoc))
        self.assertEqual(len(self.lan_dang(cs)), 1)                       # vẫn đăng

    def test_anh_bia_dat_sau_khi_tai_xong_va_truoc_khi_dien_mo_ta(self):
        cs = CuaSoTtBia()
        self.chay(cs)
        ten = [o[1] if o[0] == "cho" else o[0] for o in cs.nhat_ky]
        self.assertLess(ten.index("TikTok tải xong video và bật nút Đăng"), ten.index("mo_hop_anh_bia"))
        self.assertLess(ten.index("luu_anh_bia"), ten.index("nhap"))      # mô tả điền và đọc lại SAU hộp thoại, bắt mọi xáo trộn do nó gây ra
        self.assertLess(ten.index("luu_anh_bia"), ten.index("bam"))

    def test_khong_truyen_anh_bia_thi_khong_dung_den_muc_anh_bia(self):
        cs = CuaSoTtBia()
        buoc = self.chay(cs, anh=None)
        self.assertNotIn("mo_hop_anh_bia", [o[0] for o in cs.nhat_ky])
        self.assertFalse(any("ảnh bìa" in b for b in buoc))

    def test_khong_thay_nut_sua_anh_bia_thi_luu_y_va_van_dang(self):
        cs = CuaSoTtBia(co_nut_sua=False)
        buoc = self.chay(cs)
        self.assertTrue(any(b.startswith(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT) for b in buoc), buoc)
        self.assertEqual(len(self.lan_dang(cs)), 1)

    def test_khong_thay_o_chon_anh_thi_dong_hop_thoai_luu_y_va_van_dang(self):
        cs = CuaSoTtBia(co_o_anh=False)
        buoc = self.chay(cs)
        self.assertTrue(any(b.startswith(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT) for b in buoc), buoc)
        self.assertEqual((cs.so_lan_huy, cs.hop_mo), (1, False))          # không để hộp thoại che ô mô tả và nút Đăng
        self.assertEqual(len(self.lan_dang(cs)), 1)

    def test_dat_tep_loi_thi_van_dang(self):
        cs = CuaSoTtBia(o_anh_loi=True)
        buoc = self.chay(cs)
        self.assertTrue(any(b.startswith(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_TT) for b in buoc), buoc)
        self.assertEqual((cs.so_lan_luu, cs.so_lan_huy), (0, 1))
        self.assertEqual(len(self.lan_dang(cs)), 1)

    def test_luu_xong_ma_anh_khong_doi_thi_ghi_luu_y_khong_bao_la_thanh_cong(self):
        cs = CuaSoTtBia(luu_khong_doi_anh=True)
        buoc = self.chay(cs)
        self.assertIn(dang.LUU_Y_CHUA_THAY_ANH_BIA_TT, buoc)
        self.assertEqual(len(self.lan_dang(cs)), 1)

    def test_luu_ma_hop_thoai_khong_dong_thi_huy_roi_luu_y(self):
        cs = CuaSoTtBia(luu_khong_dong=True)
        buoc = self.chay(cs)
        self.assertIn(dang.LUU_Y_CHUA_THAY_ANH_BIA_TT, buoc)
        self.assertEqual((cs.so_lan_huy, cs.hop_mo), (1, False))
        self.assertEqual(len(self.lan_dang(cs)), 1)

    def test_chay_thu_van_dat_anh_bia_roi_dung_truoc_nut_dang(self):
        cs = CuaSoTtBia()
        self.chay(cs, chay_thu=True)
        self.assertEqual(cs.so_lan_luu, 1)
        self.assertEqual(self.lan_dang(cs), [])

    def test_ham_dat_anh_bia_tra_true_khi_da_nhan_va_false_khi_khong(self):
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TT_ANH_BIA_CHO", 0.05), mock.patch.object(dang, "TT_ANH_BIA_CHO_NHAN", 0.05):
            self.assertTrue(dang._dat_anh_bia_tiktok(CuaSoTtBia(), Path("bia.jpg"), lambda s: None))
            self.assertFalse(dang._dat_anh_bia_tiktok(CuaSoTtBia(co_nut_sua=False), Path("bia.jpg"), lambda s: None))

    def test_nhan_hop_thoai_khong_chi_dua_vao_o_chon_tep(self):
        """Lỗi thật ở lần chạy thử đầu tiên (04/11/2026): sau khi đặt ảnh, TikTok thay ô tải lên bằng ảnh xem trước nên `input[type=file]` biến mất; hộp thoại chỉ nhận
        bằng ô chọn tệp thì mất dấu đúng lúc cần bấm Lưu/Hủy. Cả ba biểu thức phải nhận được hộp thoại bằng dấu hiệu còn nguyên sau khi đặt ảnh."""
        for js in (dang.TT_JS_HOP_ANH_BIA_MO, dang.TT_JS_NUT_HOP_ANH_BIA):
            self.assertIn(".cover-editor-container", js)
            self.assertIn(".CoverPicker__root", js)
        self.assertEqual(dang.TT_CSS_HOP_ANH_BIA, "input[type=file],.cover-editor-container,.CoverPicker__root")

    def test_bam_nut_theo_chu_roi_theo_vi_tri(self):
        """Mẫu JS phải có cả hai đường: khớp chữ (Lưu/Hủy) và dự phòng theo vị trí trong `.header-right` khi chữ đổi theo ngôn ngữ."""
        js = dang.TT_JS_NUT_HOP_ANH_BIA % (json.dumps(list(dang.TT_LUU_ANH_BIA)), "hb.length-1")
        self.assertIn(json.dumps(list(dang.TT_LUU_ANH_BIA)), js)
        self.assertIn(".header-right", js)
        self.assertIn("hb[hb.length-1]", js)
        self.assertIn("hb[0]", dang.TT_JS_NUT_HOP_ANH_BIA % (json.dumps(list(dang.TT_HUY_ANH_BIA)), "0"))


class CuaSoTtAi(CuaSoTt):
    """CuaSoTt có công tắc "Nội dung do AI tạo". `hop_thoai_ai`: bấm công tắc thì TikTok hiện hộp thoại "Gắn nhãn..." (nút Bật), phải bấm Bật
    công tắc mới bật; không có thì bấm là bật luôn (đo thật 27/10/2026: hộp thoại chỉ hiện lúc đầu). `co_cong_tac`/`bam_duoc` mô phỏng giao diện đổi."""

    def __init__(self, hop_thoai_ai=False, co_cong_tac=True, bam_duoc=True, **kw):
        super().__init__(**kw)
        self.bat, self.hop, self.hop_thoai_ai, self.co_cong_tac, self.bam_duoc = False, False, hop_thoai_ai, co_cong_tac, bam_duoc
        self.so_lan_bam_cong_tac = 0

    def js(self, bieu_thuc, timeout=20):
        if bieu_thuc == dang.TT_JS_NUT_BAT_AI:
            if self.hop:
                self.bat, self.hop = True, False
                return True
            return False
        if "aigc_container" in bieu_thuc and ".checked" in bieu_thuc:
            return self.bat
        if "aigc_container" in bieu_thuc and "i.click()" in bieu_thuc:
            if not self.co_cong_tac:
                return False
            self.so_lan_bam_cong_tac += 1
            if self.bam_duoc:
                if self.hop_thoai_ai:
                    self.hop = True
                else:
                    self.bat = True
            return True
        return super().js(bieu_thuc, timeout)


class NhanAiTiktokTest(unittest.TestCase):
    dich = DangTiktokTest.dich

    def chay(self, cs, chay_thu=False, nhan_ai=True):
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TRANG_TOI_DA", 0.05):
            return dang._dang_tiktok(cs, self.dich, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: None, chay_thu, nhan_ai)

    def test_mac_dinh_khong_dung_cong_tac(self):
        cs = CuaSoTtAi()
        self.chay(cs, nhan_ai=False)
        self.assertEqual((cs.so_lan_bam_cong_tac, cs.bat), (0, False))

    def test_bam_la_bat_luon_roi_moi_dang(self):
        cs = CuaSoTtAi()
        self.chay(cs)
        self.assertTrue(cs.bat)
        self.assertTrue(cs.da_dang)                                         # đã bấm Đăng sau khi bật nhãn

    def test_co_hop_thoai_thi_bam_bat(self):
        cs = CuaSoTtAi(hop_thoai_ai=True)
        self.chay(cs)
        self.assertTrue(cs.bat)

    def test_chay_thu_bat_nhan_roi_dung_truoc_nut_dang(self):
        cs = CuaSoTtAi()
        with self.assertRaises(dang.DangChayThu):
            self.chay(cs, chay_thu=True)
        self.assertTrue(cs.bat)
        self.assertFalse(any(o[0] == "bam" for o in cs.nhat_ky))

    def test_khong_co_cong_tac_thi_khong_dang(self):
        cs = CuaSoTtAi(co_cong_tac=False)
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs)
        self.assertIn("khỏi đăng thiếu nhãn", str(cm.exception))
        self.assertFalse(cs.da_dang)

    def test_cong_tac_khong_doi_thi_khong_dang(self):
        cs = CuaSoTtAi(bam_duoc=False)
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs)
        self.assertIn("khỏi đăng thiếu nhãn", str(cm.exception))
        self.assertFalse(cs.da_dang)


class CuaSoFb:
    """Thay `_CuaSo` cho Facebook: mô phỏng trình soạn Reels (video tải xong thì bấm Tiếp `tiep_so` lần rồi tới nút đăng cuối)."""

    def __init__(self, tiep_so=2, het_han=False, hop_thoai_xong=False, nut_bia_sau=0, bia_loi=False, mat_chu=0, bai_thieu=0, bai_doc="co"):
        self.nhat_ky, self.tiep_so, self.tiep_da_bam = [], tiep_so, 0
        self.mat_chu = mat_chu                         # số lần đọc lại ô mô tả ở bước Tạo mà thấy mất chữ (lỗi đăng Facebook 21/11/2026)
        # Bước Chia sẻ: số lần `mo_ta_bai` thấy bài CHƯA có mô tả dù ô Mô tả có chữ (lỗi thật 22/11/2026), sau đó trả `bai_doc` ('co' | 'khong_thay')
        self.bai_thieu, self.bai_doc = bai_thieu, bai_doc
        self.da_tai, self.cuoi_da_bam, self.het_han = False, False, het_han
        self.hop_thoai_xong = hop_thoai_xong          # Business Suite: sau khi đăng hiện hộp thoại "Đang xử lý thước phim", trình soạn không tự đóng
        self.nut_bia_sau, self.bia_loi, self.hoi_nut_bia = nut_bia_sau, bia_loi, 0   # mục "Hình thu nhỏ": hiện sau `nut_bia_sau` lần hỏi (None = không bao giờ hiện)
        self.nen_tang = "facebook"

    def di_den(self, url):
        self.nhat_ky.append(("di_den", url))

    def js(self, bieu_thuc, timeout=20):
        if "input[name=" in bieu_thuc:
            return '{"p":"/login/","f":true}' if self.het_han else '{"p":"/latest/reels_composer","f":false}'
        if bieu_thuc == dang.FB_TRINH_SOAN_DONG:
            return self.cuoi_da_bam and not self.hop_thoai_xong
        if bieu_thuc == dang.FB_JS_ANH_BIA_DA_NHAN:
            return not getattr(self, "bia_chua_nhan", False)
        return True                                  # "có input[type=file]"

    def trang_thai_nut(self, chu, o_duoi=False):
        if chu == ("thêm video", "add video"):
            return "enabled"
        if chu == dang.FB_BUOC_TIEP:
            return "disabled" if not self.da_tai else ("enabled" if self.tiep_da_bam < self.tiep_so else "none")
        if chu == dang.FB_BUOC_CUOI:
            return "enabled" if self.da_tai and self.tiep_da_bam >= self.tiep_so else "none"
        if chu == dang.FB_XONG:
            return "enabled" if self.cuoi_da_bam and self.hop_thoai_xong else "none"
        if chu == dang.FB_TAI_ANH_BIA:
            self.hoi_nut_bia += 1
            hien = self.nut_bia_sau is not None and self.da_tai and self.tiep_da_bam == 0 and self.hoi_nut_bia > self.nut_bia_sau
            return "enabled" if hien else "none"
        raise AssertionError(chu)

    def bam_nut(self, chu, mo_ta, o_duoi=False):
        self.nhat_ky.append(("bam_nut", chu))
        if chu == dang.FB_BUOC_TIEP:
            self.tiep_da_bam += 1
        elif chu == dang.FB_QUAY_LAI:
            assert self.tiep_da_bam > 0, "đang ở bước Tạo thì không có nút Quay lại"
            self.tiep_da_bam -= 1
            if self.tiep_da_bam == 0:
                self.mat_chu += 1                      # về bước Tạo: ô Mô tả hiện chữ của BÀI, mà bài đang rỗng (đo thật 22/11/2026)
        elif chu == dang.FB_XONG:
            pass
        else:
            self.cuoi_da_bam = True

    def roi_o_soan(self):
        self.nhat_ky.append(("roi_o_soan",))

    def mo_ta_bai(self, chu):
        self.nhat_ky.append(("mo_ta_bai",))
        assert self.tiep_da_bam >= self.tiep_so, "chỉ kiểm bài ở bước Chia sẻ"
        if self.bai_thieu > 0:
            self.bai_thieu -= 1
            return "thieu"
        return self.bai_doc

    def dat_tep_khi_bam(self, chu, duong_dan, mo_ta, bam_truoc=None, ca_lien_ket=False):
        if chu == dang.FB_TAI_ANH_BIA:
            if self.bia_loi:
                raise dang.DangLoi("Không bấm được nút Tải hình ảnh lên")
            self.nhat_ky.append(("anh_bia", str(duong_dan), bam_truoc))      # bam_truoc: thẻ phải bấm trước để hiện nút thật
            self.bia_lien_ket = ca_lien_ket                                   # nút thật là liên kết <a> (đo thật 21/11/2026)
            return
        self.nhat_ky.append(("dat_tep_khi_bam", str(duong_dan)))
        self.da_tai = True

    def dat_tep(self, bo_chon, duong_dan, mo_ta):
        self.nhat_ky.append(("dat_tep", bo_chon, str(duong_dan)))
        self.da_tai = True

    def dien_o_trong(self, chu):
        self.nhat_ky.append(("dien", chu))
        return True

    def o_mo_ta(self, chu):
        if self.tiep_da_bam > 0:                       # các bước sau bước Tạo của Business Suite không còn ô soạn (đã đo thật)
            return "khong_thay"
        if self.mat_chu > 0:
            self.mat_chu -= 1
            return "thieu"
        return "co"


class DangFacebookTest(unittest.TestCase):
    page = {"id": "0123456789ab", "nen_tang": "facebook", "ten": "Fan Club", "loai": "page",
            "url": "https://business.facebook.com/latest/reels_composer?asset_id=651462614719549"}
    ca_nhan = {"id": "ba98765432ab", "nen_tang": "facebook", "ten": "Tôi", "loai": "ca_nhan", "url": dang.FB_CA_NHAN_URL}

    def chay(self, cs, dich, chay_thu=False):
        with mock.patch.object(dang.time, "sleep"):
            return dang._dang_facebook(cs, dich, Path("v.mp4"), "Tiêu đề", "Mô tả", "PUBLIC", lambda s: None, chay_thu)

    def test_page_mo_business_suite_tai_file_bam_tiep_roi_dang(self):
        cs = CuaSoFb(tiep_so=2)
        self.assertEqual(self.chay(cs, self.page), "")
        self.assertEqual(cs.nhat_ky[0], ("di_den", "https://business.facebook.com/latest/reels_composer?asset_id=651462614719549"))
        self.assertEqual(cs.nhat_ky[1], ("dat_tep_khi_bam", "v.mp4"))                 # page: ô tệp sinh ra khi bấm Thêm video
        self.assertEqual([o for o in cs.nhat_ky if o[0] == "dien"], [("dien", "Tiêu đề\n\nMô tả")])
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam_nut"]
        self.assertEqual(bam, [dang.FB_BUOC_TIEP, dang.FB_BUOC_TIEP, dang.FB_BUOC_CUOI])   # hết Tiếp rồi mới bấm nút cuối, đúng một lần

    def test_page_hop_thoai_dang_xu_ly_thi_bam_xong_roi_coi_la_da_dang(self):
        cs = CuaSoFb(tiep_so=2, hop_thoai_xong=True)
        self.assertEqual(self.chay(cs, self.page), "")                     # không treo chờ trình soạn đóng
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam_nut"]
        self.assertEqual(bam, [dang.FB_BUOC_TIEP, dang.FB_BUOC_TIEP, dang.FB_BUOC_CUOI, dang.FB_XONG])

    def test_ca_nhan_mo_reels_create_va_dat_file_thang_vao_o_tep(self):
        cs = CuaSoFb(tiep_so=1)
        self.chay(cs, self.ca_nhan)
        self.assertEqual(cs.nhat_ky[0], ("di_den", dang.FB_CA_NHAN_URL))
        self.assertEqual(cs.nhat_ky[1], ("dat_tep", "input[type=file]", "v.mp4"))

    def test_chay_thu_dung_truoc_nut_cuoi(self):
        cs = CuaSoFb(tiep_so=1)
        with self.assertRaises(dang.DangChayThu):
            self.chay(cs, self.page, chay_thu=True)
        self.assertFalse(cs.cuoi_da_bam)
        self.assertEqual([o[1] for o in cs.nhat_ky if o[0] == "bam_nut"], [dang.FB_BUOC_TIEP])

    def test_phien_het_han(self):
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(CuaSoFb(het_han=True), self.page)
        self.assertIn("Đăng nhập lại", str(cm.exception))

    def test_link_page_da_luu_hong_thi_bao_loi(self):
        with self.assertRaises(dang.DangLoi):
            self.chay(CuaSoFb(), {**self.page, "url": "https://business.facebook.com/latest/home"})

    def test_o_mo_ta_mat_chu_thi_dien_lai_roi_moi_bam_tiep(self):
        """Page từng lên bài tên "Thước phim của bạn" (không tiêu đề) mà bộ đăng báo xong (21/11/2026): đọc lại ô mô tả trước khi rời bước Tạo."""
        cs, buoc = CuaSoFb(tiep_so=2, mat_chu=1), []
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_facebook(cs, self.page, Path("v.mp4"), "Tiêu đề", "Mô tả", "PUBLIC", buoc.append)
        thao_tac = [o[0] for o in cs.nhat_ky if o[0] in ("dien", "bam_nut")]
        self.assertEqual(thao_tac, ["dien", "dien", "bam_nut", "bam_nut", "bam_nut"], "điền lại TRƯỚC lần bấm Tiếp đầu tiên")
        self.assertTrue(cs.cuoi_da_bam)
        self.assertTrue(any(x.startswith("Lưu ý: ô mô tả") for x in buoc), "người dùng thấy được là đã phải điền lại")

    def test_o_mo_ta_mat_chu_mai_thi_dung_khong_dang(self):
        cs = CuaSoFb(tiep_so=2, mat_chu=99)
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs, self.page)
        self.assertIn("không đăng bài thiếu tiêu đề", str(cm.exception))
        self.assertFalse(cs.cuoi_da_bam)
        self.assertEqual([o for o in cs.nhat_ky if o[0] == "bam_nut"], [], "dừng ở bước Tạo, chưa bấm gì")
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "dien"]), 1 + dang.FB_DIEN_LAI_TOI_DA)

    def test_chay_thu_cung_doc_lai_o_mo_ta(self):
        cs = CuaSoFb(tiep_so=1, mat_chu=99)
        with self.assertRaises(dang.DangLoi):
            self.chay(cs, self.page, chay_thu=True)


class MoTaVaoBaiFacebookTest(unittest.TestCase):
    """Lỗi thật 22/11/2026 (Page Cậu Vàng Review, Trí Tuệ Người Xưa): ô Mô tả hiện đủ chữ mà bài lên tên "Thước phim của bạn". Trình soạn chỉ chép
    chữ vào bài khi ô MẤT FOCUS, bấm Tiếp bằng `click()` của JS thì không. Bộ đăng làm ô mất focus trước khi rời bước Tạo và kiểm bài ở bước Chia sẻ."""
    page, ca_nhan = DangFacebookTest.page, DangFacebookTest.ca_nhan

    def chay(self, cs, dich=None, chay_thu=False, buoc=None):
        with mock.patch.object(dang.time, "sleep"):
            return dang._dang_facebook(cs, dich or self.page, Path("v.mp4"), "Tiêu đề", "Mô tả", "PUBLIC", (buoc.append if buoc is not None else lambda s: None), chay_thu)

    def test_lam_o_mat_focus_truoc_moi_lan_bam_tiep(self):
        cs = CuaSoFb(tiep_so=2)
        self.chay(cs)
        tt = [o[0] if o[0] != "bam_nut" else o[1] for o in cs.nhat_ky if o[0] in ("roi_o_soan", "bam_nut")]
        self.assertEqual(tt[:2], ["roi_o_soan", dang.FB_BUOC_TIEP], "ô Mô tả mất focus TRƯỚC lần bấm Tiếp đầu tiên")
        self.assertTrue(cs.cuoi_da_bam)

    def test_bai_co_mo_ta_thi_kiem_mot_lan_roi_dang(self):
        cs = CuaSoFb(tiep_so=2)
        self.chay(cs)
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam_nut"]
        self.assertEqual(bam, [dang.FB_BUOC_TIEP, dang.FB_BUOC_TIEP, dang.FB_BUOC_CUOI])
        i_kiem = cs.nhat_ky.index(("mo_ta_bai",))
        self.assertLess(i_kiem, cs.nhat_ky.index(("bam_nut", dang.FB_BUOC_CUOI)), "kiểm bài TRƯỚC khi bấm nút đăng")

    def test_bai_chua_co_mo_ta_thi_quay_lai_dien_lai_roi_moi_dang(self):
        cs, buoc = CuaSoFb(tiep_so=2, bai_thieu=1), []
        self.chay(cs, buoc=buoc)
        bam = [o[1] for o in cs.nhat_ky if o[0] == "bam_nut"]
        self.assertEqual(bam, [dang.FB_BUOC_TIEP, dang.FB_BUOC_TIEP, dang.FB_QUAY_LAI, dang.FB_QUAY_LAI,
                               dang.FB_BUOC_TIEP, dang.FB_BUOC_TIEP, dang.FB_BUOC_CUOI])
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "dien"]), 2, "về bước Tạo thì điền lại")
        self.assertTrue(cs.cuoi_da_bam)
        self.assertTrue(any("chưa có tiêu đề và mô tả" in x for x in buoc), "người dùng thấy được là đã phải quay lại điền lại")

    def test_bai_mai_khong_co_mo_ta_thi_dung_khong_dang(self):
        cs = CuaSoFb(tiep_so=2, bai_thieu=99)
        buoc = []
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs, buoc=buoc)
        self.assertIn("không đăng bài thiếu tiêu đề", str(cm.exception))
        self.assertFalse(cs.cuoi_da_bam)
        self.assertNotIn(dang.FB_BUOC_CUOI, [o[1] for o in cs.nhat_ky if o[0] == "bam_nut"])
        self.assertFalse(any(b.startswith(dang.BUOC_DA_BAM) for b in buoc), "dừng TRƯỚC điểm không quay lại")
        self.assertEqual(len([o for o in cs.nhat_ky if o[0] == "mo_ta_bai"]), dang.FB_DIEN_LAI_TOI_DA + 1)

    def test_khong_doc_duoc_bai_thi_van_dang_kem_luu_y(self):
        cs, buoc = CuaSoFb(tiep_so=2, bai_doc="khong_thay"), []
        self.chay(cs, buoc=buoc)
        self.assertTrue(cs.cuoi_da_bam)
        self.assertIn(dang.FB_LUU_Y_KHONG_KIEM_MO_TA, buoc)

    def test_chay_thu_bao_da_xac_nhan_mo_ta(self):
        cs = CuaSoFb(tiep_so=2)
        with self.assertRaises(dang.DangChayThu) as cm:
            self.chay(cs, chay_thu=True)
        self.assertIn("Đã xác nhận bài có tiêu đề và mô tả", str(cm.exception))
        self.assertFalse(cs.cuoi_da_bam)

    def test_chay_thu_cung_quay_lai_khi_bai_thieu_mo_ta(self):
        cs = CuaSoFb(tiep_so=2, bai_thieu=1)
        with self.assertRaises(dang.DangChayThu) as cm:
            self.chay(cs, chay_thu=True)
        self.assertIn("Đã xác nhận", str(cm.exception))
        self.assertIn(dang.FB_QUAY_LAI, [o[1] for o in cs.nhat_ky if o[0] == "bam_nut"])

    def test_tai_khoan_ca_nhan_khong_kiem_bai(self):
        cs = CuaSoFb(tiep_so=1, bai_thieu=99)          # trình soạn của trang cá nhân khác Business Suite: chưa đo được chỗ đọc bài
        self.chay(cs, dich=self.ca_nhan)
        self.assertTrue(cs.cuoi_da_bam)
        self.assertNotIn(("mo_ta_bai",), cs.nhat_ky)

    def test_dien_o_trong_that_lam_o_mat_focus_sau_khi_go(self):
        cs, thu_tu = dang._CuaSo("facebook"), []
        cs.sid = "s"
        cs.cdp = mock.Mock()
        cs.cdp.call.side_effect = lambda ten, *a, **k: thu_tu.append(ten)
        with mock.patch.object(cs, "js", side_effect=lambda bt, *a: thu_tu.append("blur" if ".blur()" in bt else "chon") or True):
            self.assertTrue(cs.dien_o_trong("Tiêu đề"))
        self.assertEqual(thu_tu, ["chon", "Input.insertText", "blur"])


class JsMoTaFacebookTest(unittest.TestCase):
    """Chạy NGUYÊN VĂN JS của `_CuaSo.mo_ta_bai` và `_CuaSo.roi_o_soan` bằng Node trên trang giả (cây fiber React giả như đã đo 22/11/2026)."""

    TRANG = r"""
const ed = t => ({getCurrentContent: () => ({getPlainText: () => t})});
const kieu = process.argv[3];
let la = {memoizedProps: kieu === 'khong_prop' ? {children: 'x'} : {videoDescription: ed(process.argv[4] || '')}, child: null, sibling: null};
const giua = {memoizedProps: 'chu', child: la, sibling: {memoizedProps: {videoDescription: null}, child: null, sibling: null}};
const goc = {memoizedProps: null, child: giua, sibling: null, return: null};
la.return = giua; giua.return = goc;
const the = kieu === 'khong_fiber' ? {} : {'__reactFiber$abc': la};
let mat_focus = 0;
const dang_go = {isContentEditable: true, tagName: 'DIV', blur: () => { mat_focus++; }};
globalThis.document = {querySelectorAll: () => [{}, the], activeElement: dang_go};
const kq = eval(require('fs').readFileSync(process.argv[2], 'utf8'));
console.log(JSON.stringify({kq, mat_focus}));
"""

    def node(self, bieu_thuc, *doi):
        import shutil, subprocess, tempfile
        node = shutil.which("node")
        if not node:
            self.skipTest("không có Node")
        with tempfile.TemporaryDirectory() as d:
            trang, js = Path(d) / "trang.js", Path(d) / "bt.js"
            trang.write_text(self.TRANG, encoding="utf-8")
            js.write_text(bieu_thuc, encoding="utf-8")
            p = subprocess.run([node, str(trang), str(js), *doi], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def bieu_thuc_kiem(self, chu):
        cs, bt = dang._CuaSo("facebook"), []
        with mock.patch.object(cs, "js", side_effect=lambda x, *a: bt.append(x) or "co"):
            cs.mo_ta_bai(chu)
        return bt[0]

    def test_bai_co_tieu_de(self):
        bt = self.bieu_thuc_kiem("Phần 2 - Trọng Sinh Báo Thù: Đích Nữ\n\nMô tả")
        self.assertEqual(self.node(bt, "co_prop", "Phần 2 - Trọng Sinh Báo Thù: Đích Nữ Vạch Trần\n\nTiếp nối...")["kq"], "co")

    def test_bai_rong_la_thieu(self):
        bt = self.bieu_thuc_kiem("Phần 2 - Trọng Sinh Báo Thù")
        self.assertEqual(self.node(bt, "co_prop", "")["kq"], "thieu")

    def test_chu_to_hop_nfd_van_khop(self):
        import unicodedata
        bt = self.bieu_thuc_kiem("Trọng Sinh Báo Thù")
        self.assertEqual(self.node(bt, "co_prop", unicodedata.normalize("NFD", "Trọng Sinh Báo Thù"))["kq"], "co")

    def test_khong_co_prop_hoac_khong_co_react_la_khong_thay(self):
        bt = self.bieu_thuc_kiem("Trọng Sinh")
        self.assertEqual(self.node(bt, "khong_prop")["kq"], "khong_thay")
        self.assertEqual(self.node(bt, "khong_fiber")["kq"], "khong_thay")

    def test_roi_o_soan_goi_blur_cua_o_dang_go(self):
        cs, bt = dang._CuaSo("facebook"), []
        with mock.patch.object(cs, "js", side_effect=lambda x, *a: bt.append(x)):
            cs.roi_o_soan()
        self.assertEqual(self.node(bt[0], "co_prop"), {"kq": True, "mat_focus": 1})


class AnhBiaFacebookTest(unittest.TestCase):
    """Facebook Page: đặt ảnh bìa riêng ở mục "Hình thu nhỏ" của bước Tạo, TRƯỚC khi bấm Tiếp (qua bước sau thì mục biến mất); không đặt được thì ghi "Lưu ý" và vẫn đăng."""
    page = DangFacebookTest.page
    ca_nhan = DangFacebookTest.ca_nhan

    def chay(self, cs, dich=None, anh=Path("bia.jpg"), chay_thu=False):
        buoc = []
        with mock.patch.object(dang.time, "sleep"):
            link = dang._dang_facebook(cs, dich or self.page, Path("v.mp4"), "Tiêu đề", "Mô tả", "PUBLIC", buoc.append, chay_thu, False, anh)
        return link, buoc

    def test_anh_bia_duoc_dat_sau_video_va_truoc_nut_tiep_dau_tien(self):
        cs = CuaSoFb(tiep_so=2)
        self.chay(cs)
        ten = [o[0] for o in cs.nhat_ky]
        self.assertIn(("anh_bia", "bia.jpg", dang.FB_TAI_ANH_BIA), cs.nhat_ky)
        self.assertLess(ten.index("dat_tep_khi_bam"), ten.index("anh_bia"))
        self.assertLess(ten.index("anh_bia"), ten.index("bam_nut"))

    def test_muc_hinh_thu_nho_hien_cham_thi_cho_roi_moi_bam_tiep(self):
        cs = CuaSoFb(tiep_so=2, nut_bia_sau=5)          # mục chỉ hiện sau 5 lần hỏi: không được bấm Tiếp trong lúc chờ
        self.chay(cs)
        ten = [o[0] for o in cs.nhat_ky]
        self.assertLess(ten.index("anh_bia"), ten.index("bam_nut"))
        self.assertEqual([o[1] for o in cs.nhat_ky if o[0] == "bam_nut"], [dang.FB_BUOC_TIEP, dang.FB_BUOC_TIEP, dang.FB_BUOC_CUOI])

    def test_khong_truyen_anh_bia_thi_khong_dung_den_muc_hinh_thu_nho(self):
        cs = CuaSoFb(tiep_so=1)
        self.chay(cs, anh=None)
        self.assertEqual(cs.hoi_nut_bia, 0)
        self.assertNotIn("anh_bia", [o[0] for o in cs.nhat_ky])

    def test_khong_thay_muc_thi_ghi_luu_y_va_van_dang(self):
        cs = CuaSoFb(tiep_so=1, nut_bia_sau=None)
        with mock.patch.object(dang, "FB_ANH_BIA_CHO", 0):       # hết giờ chờ ngay vòng đầu
            link, buoc = self.chay(cs)
        self.assertIn(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB, buoc)
        self.assertNotIn("anh_bia", [o[0] for o in cs.nhat_ky])
        self.assertTrue(cs.cuoi_da_bam)                          # vẫn bấm nút đăng cuối

    def test_dat_tep_loi_thi_ghi_luu_y_va_van_dang(self):
        cs = CuaSoFb(tiep_so=1, bia_loi=True)
        link, buoc = self.chay(cs)
        self.assertIn(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB, buoc)
        self.assertTrue(cs.cuoi_da_bam)

    def test_chay_thu_van_dat_anh_bia_roi_dung_truoc_nut_cuoi(self):
        cs = CuaSoFb(tiep_so=1)
        with self.assertRaises(dang.DangChayThu):
            self.chay(cs, chay_thu=True)
        self.assertIn(("anh_bia", "bia.jpg", dang.FB_TAI_ANH_BIA), cs.nhat_ky)
        self.assertFalse(cs.cuoi_da_bam)

    def test_nut_tai_anh_that_la_lien_ket(self):
        """21/11/2026: bấm thẻ "Tải hình ảnh lên" xong, nút thật bên dưới là liên kết <a role=link>; chỉ xét nút thì bấm lại thẻ và không bao giờ có ô chọn tệp."""
        cs = CuaSoFb(tiep_so=1)
        _, buoc = self.chay(cs)
        self.assertTrue(cs.bia_lien_ket)
        self.assertNotIn(dang.LUU_Y_KHONG_DAT_DUOC_ANH_BIA_FB, buoc)
        self.assertNotIn(dang.LUU_Y_CHUA_THAY_ANH_BIA_FB, buoc)

    def test_facebook_chua_hien_anh_thi_ghi_luu_y_va_van_dang(self):
        cs = CuaSoFb(tiep_so=1)
        cs.bia_chua_nhan = True
        with mock.patch.object(dang, "FB_ANH_BIA_CHO_NHAN", 0):
            _, buoc = self.chay(cs)
        self.assertIn(dang.LUU_Y_CHUA_THAY_ANH_BIA_FB, buoc)
        self.assertTrue(cs.cuoi_da_bam)

    def test_chi_xet_lien_ket_khi_duoc_bat(self):
        class Ghi:
            _JS_NUT, _NUT, _NUT_VA_LIEN_KET = dang._CuaSo._JS_NUT, dang._CuaSo._NUT, dang._CuaSo._NUT_VA_LIEN_KET

            def js(self, bt, timeout=20):
                self.bt = bt
                return "enabled"
        g = Ghi()
        dang._CuaSo.trang_thai_nut(g, dang.FB_TAI_ANH_BIA)
        self.assertIn('"[role=button],button"', g.bt)
        self.assertNotIn("role=link", g.bt)
        dang._CuaSo.trang_thai_nut(g, dang.FB_TAI_ANH_BIA, ca_lien_ket=True)
        self.assertIn("a,[role=link]", g.bt)

    def test_tai_khoan_ca_nhan_chua_dat_duoc_nen_ghi_luu_y(self):
        cs = CuaSoFb(tiep_so=1)
        link, buoc = self.chay(cs, self.ca_nhan)
        self.assertIn(dang.LUU_Y_CHUA_DAT_ANH_BIA.format(ten="Facebook cá nhân"), buoc)
        self.assertEqual(cs.hoi_nut_bia, 0)
        self.assertTrue(cs.cuoi_da_bam)


class CuaSoFbAi(CuaSoFb):
    """CuaSoFb có công tắc "Thêm nhãn AI" (chỉ hiện ở trang cài đặt, tức khi đã bấm hết Tiếp). `co_cong_tac`/`bam_duoc` mô phỏng giao diện đổi."""

    def __init__(self, co_cong_tac=True, bam_duoc=True, **kw):
        super().__init__(**kw)
        self.bat, self.co_cong_tac, self.bam_duoc, self.so_lan_chuot = False, co_cong_tac, bam_duoc, 0

    def js(self, bieu_thuc, timeout=20):
        if "getAttribute('aria-checked')" in bieu_thuc:
            if not self.co_cong_tac or not (self.da_tai and self.tiep_da_bam >= self.tiep_so):
                return None
            return "true" if self.bat else "false"
        if "getBoundingClientRect" in bieu_thuc:
            return [10.0, 20.0]
        return super().js(bieu_thuc, timeout)

    def chuot(self, x, y):
        self.so_lan_chuot += 1
        self.nhat_ky.append(("chuot", x, y))
        if self.bam_duoc:
            self.bat = True

    def bam_nut(self, chu, mo_ta, o_duoi=False):
        if chu == dang.FB_BUOC_CUOI:
            self.nhat_ky.append(("bat_luc_bam_cuoi", self.bat))
        super().bam_nut(chu, mo_ta, o_duoi)


class NhanAiFacebookTest(unittest.TestCase):
    page, ca_nhan = DangFacebookTest.page, DangFacebookTest.ca_nhan

    def chay(self, cs, dich, nhan_ai=True, chay_thu=False, buoc=None, han=None):
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "TAI_LEN_TOI_DA", han or 3600):
            return dang._dang_facebook(cs, dich, Path("v.mp4"), "T", "M", "PUBLIC", (buoc or (lambda s: None)), chay_thu, nhan_ai)

    def test_ca_nhan_bat_nhan_ai_truoc_khi_bam_nut_cuoi(self):
        cs = CuaSoFbAi(tiep_so=1)
        self.chay(cs, self.ca_nhan)
        self.assertEqual(cs.so_lan_chuot, 1)
        self.assertIn(("bat_luc_bam_cuoi", True), cs.nhat_ky)               # lúc bấm nút đăng cuối nhãn đã bật
        self.assertNotIn(("bat_luc_bam_cuoi", False), cs.nhat_ky)

    def test_mac_dinh_khong_dung_cong_tac(self):
        cs = CuaSoFbAi(tiep_so=1)
        self.chay(cs, self.ca_nhan, nhan_ai=False)
        self.assertEqual((cs.so_lan_chuot, cs.bat), (0, False))

    def test_chay_thu_ca_nhan_dung_truoc_nut_cuoi_voi_nhan_da_bat(self):
        cs = CuaSoFbAi(tiep_so=1)
        with self.assertRaises(dang.DangChayThu):
            self.chay(cs, self.ca_nhan, chay_thu=True)
        self.assertTrue(cs.bat)
        self.assertFalse(cs.cuoi_da_bam)

    def test_page_khong_co_cong_tac_thi_ghi_luu_y_va_van_dang(self):
        cs = CuaSoFbAi(tiep_so=1)
        buoc = []
        self.chay(cs, self.page, buoc=buoc.append)
        self.assertEqual(cs.so_lan_chuot, 0)                                 # Business Suite không có công tắc: không bấm gì
        self.assertIn(dang.FB_LUU_Y_PAGE_KHONG_NHAN_AI, buoc)
        self.assertTrue(cs.cuoi_da_bam)

    def test_ca_nhan_khong_thay_cong_tac_thi_khong_dang(self):
        cs = CuaSoFbAi(tiep_so=1, co_cong_tac=False)
        with self.assertRaises(dang.DangLoi) as cm:
            self.chay(cs, self.ca_nhan, han=0.05)
        self.assertIn("khỏi đăng thiếu nhãn", str(cm.exception))
        self.assertFalse(cs.cuoi_da_bam)

    def test_ca_nhan_cong_tac_khong_doi_thi_khong_dang(self):
        cs = CuaSoFbAi(tiep_so=1, bam_duoc=False)
        with self.assertRaises(dang.DangLoi):
            self.chay(cs, self.ca_nhan, han=0.05)
        self.assertFalse(cs.cuoi_da_bam)


class MoHinhNhanAiTest(unittest.TestCase):
    def test_mac_dinh_tat_va_nhan_gia_tri_tu_cau_hinh_quy_trinh(self):
        from backend.tu_dong_hoa.models.dang_bai import DangTrinhDuyet, YeuCauDang
        self.assertFalse(DangTrinhDuyet(dich=["0123456789ab"]).nhan_ai)       # quy trình cũ không có trường này: giữ hành vi cũ
        self.assertTrue(DangTrinhDuyet(dich=["0123456789ab"], nhan_ai=True).nhan_ai)
        self.assertFalse(YeuCauDang(dich=["0123456789ab"]).nhan_ai)
        self.assertTrue(YeuCauDang(dich=["0123456789ab"], nhan_ai=True).nhan_ai)


class NutDangTayAnhBiaTest(unittest.TestCase):
    """Nút Đăng/Đăng lại ở Kho (POST /api/library/{id}/dang) phải đặt ảnh bìa riêng của thành phẩm nếu có: trước đây route không truyền
    `anh_bia` nên đăng lại bằng tay không có thumbnail dù ảnh đã tạo."""

    def goi(self, co_bia, **body):
        import asyncio
        from backend.tu_dong_hoa.models.dang_bai import YeuCauDang
        from backend.tu_dong_hoa.routes import dang_trinh_duyet as route
        with mock.patch.object(dang, "xep_hang", return_value=[]) as xh, mock.patch.object(dang, "co_anh_bia", return_value=co_bia), \
                mock.patch.object(route.san_sang, "yeu_cau"):                    # cổng vào hàng chờ Studio có test riêng (tests/tang/test_san_sang.py)
            asyncio.run(route.dang_thanh_pham("m1", YeuCauDang(dich=["0123456789ab"], **body)))
        return xh.call_args.args[-1]                      # tham số cuối của xep_hang là anh_bia

    def test_co_anh_thi_dat_anh_bia(self):
        self.assertIs(self.goi(True), True)

    def test_chua_co_anh_thi_khong_dat_va_khong_ghi_luu_y_thua(self):
        self.assertIs(self.goi(False), False)

    def test_tat_ro_rang_thi_khong_dat_du_co_anh(self):
        self.assertIs(self.goi(True, anh_bia=False), False)

    def test_chon_anh_bia_goc_thi_chuyen_cho_xep_hang(self):
        from backend.tu_dong_hoa.models.dang_bai import YeuCauDang
        from backend.tu_dong_hoa.routes import dang_trinh_duyet as route
        import asyncio
        for chon in (False, True):
            with mock.patch.object(dang, "xep_hang", return_value=[]) as xh, mock.patch.object(dang, "co_anh_bia", return_value=True), \
                    mock.patch.object(route.san_sang, "yeu_cau"):
                asyncio.run(route.dang_thanh_pham("m1", YeuCauDang(dich=["0123456789ab"], anh_bia_goc=chon)))
            self.assertIs(xh.call_args.kwargs["anh_bia_goc"], chon)

    def test_co_anh_bia_theo_file_trong_kho(self):
        with mock.patch.object(dang.lib, "get_item", return_value={"id": "m1"}), mock.patch.object(dang.lib, "_thumb_vi_path", return_value=Path("m1.vi.jpg")):
            self.assertTrue(dang.co_anh_bia("m1"))
        with mock.patch.object(dang.lib, "get_item", return_value={"id": "m1"}), mock.patch.object(dang.lib, "_thumb_vi_path", return_value=None):
            self.assertFalse(dang.co_anh_bia("m1"))
        with mock.patch.object(dang.lib, "get_item", return_value=None):
            self.assertFalse(dang.co_anh_bia("m1"))


class HangDoiTest(unittest.TestCase):
    """_chay_viec / xep_hang với Kho và trình duyệt giả."""

    def setUp(self):
        self.dau = {}                         # dấu publish cuối cùng ghi vào Kho
        # hashtags rỗng = AI đã gợi ý mà không có gì: bộ đăng không gợi ý bù, nên test không gọi AI thật (không mở cửa sổ DeepSeek)
        self.item = {"id": "m1", "title": "Tên <b>Việt</b>", "description": "Mô tả", "publish": None, "hashtags": []}
        self.dich = {"id": "0123456789ab", "nen_tang": "youtube", "ten": "Kênh", "url": LINK}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tep = Path(tmp.name) / "m1.mp4"
        self.tep.write_bytes(b"x")
        self.addCleanup(self.don_hang_doi)
        self.don_hang_doi()                   # `_viec` và `_hang` là trạng thái cấp module: việc "đang chờ" của test trước sẽ chặn xếp hàng trùng của test này
        for p in (
            mock.patch.object(dang.lib, "require_library"),
            mock.patch.object(dang.lib, "get_item", side_effect=lambda i: self.item if i == "m1" else None),
            mock.patch.object(dang.lib, "source_path", side_effect=lambda i, t=None: (str(self.tep), "mp4")),
            mock.patch.object(dang.lib, "set_publish", side_effect=self.ghi_dau),
            mock.patch.object(dang, "_tim_dich", return_value=self.dich),
            mock.patch.object(dang, "_can_dang_nhap"),
            mock.patch.object(dang, "_bat_luong_nen"),
        ):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def don_hang_doi():
        dang._viec.clear()
        while not dang._hang.empty():
            dang._hang.get_nowait()

    def ghi_dau(self, ma, d):
        self.dau = d
        self.item["publish"] = {**d} if d else None
        return True

    def lay_viec(self):
        return dang._hang.get_nowait()

    def _ba_noi_dang(self):
        ds = {"fb0000000001": {"id": "fb0000000001", "nen_tang": "facebook", "ten": "Page", "url": LINK, "loai": "ca_nhan"},
              "yt0000000001": {"id": "yt0000000001", "nen_tang": "youtube", "ten": "Kênh", "url": LINK},
              "tt0000000001": {"id": "tt0000000001", "nen_tang": "tiktok", "ten": "@tk", "url": LINK}}
        return ds, mock.patch.object(dang, "_tim_dich", side_effect=lambda i: ds[i])

    def test_thu_tu_dang_tiktok_roi_youtube_roi_facebook_du_chon_thu_tu_nao(self):
        ds, p = self._ba_noi_dang()
        with p:
            viec = dang.xep_hang("m1", ["fb0000000001", "yt0000000001", "tt0000000001"])       # tick ngược thứ tự ưu tiên
        self.assertEqual([v["nen_tang"] for v in viec], ["tiktok", "youtube", "facebook"])
        self.assertEqual([self.lay_viec()["dich"]["nen_tang"] for _ in range(3)], ["tiktok", "youtube", "facebook"], "hàng đợi phải chạy đúng thứ tự ưu tiên")
        self.assertEqual(self.dau["targets"], ["tiktok", "youtube", "facebook"])               # dấu và huy hiệu ở Kho cũng theo thứ tự đó

    def test_thu_tu_dang_chi_gom_nen_tang_duoc_chon(self):
        ds, p = self._ba_noi_dang()
        with p:
            viec = dang.xep_hang("m1", ["fb0000000001", "yt0000000001"])                        # không có TikTok: YouTube trước Facebook
        self.assertEqual([v["nen_tang"] for v in viec], ["youtube", "facebook"])
        self.assertEqual(dang.thu_tu_dang("khac"), len(dang.THU_TU_DANG))                       # nền tảng lạ đăng sau cùng

    def test_dang_thanh_cong_ghi_dau_published_via_browser(self):
        goi = []
        viec = dang.xep_hang("m1", [self.dich["id"]], khi_xong=lambda ok, loi: goi.append((ok, loi)))
        self.assertEqual(len(viec), 1)
        self.assertEqual(self.dau["status"], "sent")                  # vừa xếp hàng: chưa đăng
        job = self.lay_viec()

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai):
            self.assertFalse(chay_thu)
            self.assertFalse(nhan_ai)                                  # mặc định không gắn nhãn AI
            self.assertEqual((tieu_de, mo_ta, hien_thi), ("Tên bViệt/b", "Mô tả", "PUBLIC"))     # bỏ < > vì YouTube không cho; mặc định công khai
            buoc("giữa chừng")
            return "https://youtu.be/xyz"

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo") as cua_so:
            cua_so.return_value.__enter__.return_value = object()
            dang._chay_viec(job)
        self.assertEqual(self.dau["status"], "published")
        self.assertEqual(self.dau["via"], "browser")
        self.assertEqual(self.dau["dang"], {"youtube": {"link": "https://youtu.be/xyz"}})
        self.assertEqual(goi, [(True, None)])
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_nhan_ai_di_tu_xep_hang_toi_bo_dang_va_luu_y_hien_kem_ket_qua(self):
        dang.xep_hang("m1", [self.dich["id"]], nhan_ai=True)
        job = self.lay_viec()
        self.assertTrue(job["nhan_ai"])
        da_nhan = []

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai):
            da_nhan.append(nhan_ai)
            buoc("Lưu ý: nền tảng này không có nhãn AI.")
            buoc("Đang bấm đăng...")                                     # bước sau không được làm mất lưu ý
            return "https://youtu.be/xyz"

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job)
        self.assertEqual(da_nhan, [True])
        self.assertEqual(job["viec"]["buoc"], "Đã đăng. Lưu ý: nền tảng này không có nhãn AI.")

    def test_mac_dinh_xep_hang_khong_nhan_ai(self):
        dang.xep_hang("m1", [self.dich["id"]])
        self.assertFalse(self.lay_viec()["nhan_ai"])

    def chay_voi_anh_bia(self, bat: bool, anh):
        """Xếp hàng với `anh_bia=bat`, cho Kho trả `anh` làm ảnh bìa riêng của thành phẩm; trả (các lần gọi hàm đăng, việc)."""
        dang.xep_hang("m1", [self.dich["id"]], anh_bia=bat)
        job = self.lay_viec()
        self.assertEqual(job["anh_bia"], bat)
        goi = []

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai, **kw):
            goi.append(kw)
            return "https://youtu.be/xyz"

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"), \
                mock.patch.object(dang.lib, "_thumb_vi_path", return_value=anh):
            dang._chay_viec(job)
        return goi, job["viec"]

    def test_anh_bia_di_tu_xep_hang_toi_ham_dang_khi_co_anh(self):
        goi, viec = self.chay_voi_anh_bia(True, Path("m1.vi.jpg"))
        self.assertEqual(goi, [{"anh_bia": Path("m1.vi.jpg")}])
        self.assertEqual(viec["trang_thai"], "done")

    def test_bat_anh_bia_ma_thanh_pham_chua_co_anh_thi_luu_y_va_van_dang(self):
        goi, viec = self.chay_voi_anh_bia(True, None)
        self.assertEqual(goi, [{}])                                                     # không truyền gì: hàm đăng dùng ảnh bìa mặc định
        self.assertEqual(viec["trang_thai"], "done")
        self.assertIn(dang.LUU_Y_KHONG_CO_ANH_BIA, viec["buoc"])

    def test_khong_bat_anh_bia_thi_khong_truyen_du_co_anh(self):
        goi, _ = self.chay_voi_anh_bia(False, Path("m1.vi.jpg"))
        self.assertEqual(goi, [{}])                                                     # quy trình cũ (không bật) không đổi hành vi

    def chay_voi_anh_bia_goc(self, kq_goc):
        """Xếp hàng với `anh_bia_goc` (kèm cả `anh_bia`), ảnh bìa AI của thành phẩm CÓ; `kq_goc` là kết quả giả của `anh_bia_goc_dang`."""
        dang.xep_hang("m1", [self.dich["id"]], anh_bia=True, anh_bia_goc=True)
        job = self.lay_viec()
        self.assertTrue(job["anh_bia_goc"])
        goi = []

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai, **kw):
            goi.append(kw)
            return "https://youtu.be/xyz"

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"), \
                mock.patch.object(dang.lib, "_thumb_vi_path", return_value=Path("m1.vi.jpg")), \
                mock.patch.object(dang, "anh_bia_goc_dang", return_value=kq_goc) as goc:
            dang._chay_viec(job)
        goc.assert_called_once_with(self.item)
        return goi, job["viec"]

    def test_anh_bia_goc_de_anh_bia_rieng_cua_thanh_pham(self):
        goi, viec = self.chay_voi_anh_bia_goc((Path("goc.jpg"), ""))
        self.assertEqual(goi, [{"anh_bia": Path("goc.jpg")}])                          # không dùng ảnh AI dù thành phẩm có
        self.assertEqual(viec["trang_thai"], "done")

    def test_anh_bia_goc_khong_dung_duoc_thi_luu_y_va_van_dang(self):
        goi, viec = self.chay_voi_anh_bia_goc((None, "video gốc không có ảnh bìa trong Kho"))
        self.assertEqual(goi, [{}])                                                     # không rơi về ảnh AI: người dùng đã chọn ảnh gốc
        self.assertEqual(viec["trang_thai"], "done")
        luu_y = dang.LUU_Y_KHONG_CO_ANH_BIA_GOC.format(ly_do="video gốc không có ảnh bìa trong Kho")
        self.assertIn(luu_y, viec["buoc"])
        self.assertEqual(dang.ket_qua_anh_bia(luu_y), "khong_co")

    def test_mac_dinh_xep_hang_khong_dung_anh_bia_goc(self):
        dang.xep_hang("m1", [self.dich["id"]], anh_bia=True)
        self.assertFalse(self.lay_viec()["anh_bia_goc"])


    def test_loi_dang_ghi_dau_error_va_bao_cho_quy_trinh(self):
        goi = []
        dang.xep_hang("m1", [self.dich["id"]], khi_xong=lambda ok, loi: goi.append((ok, loi)))
        job = self.lay_viec()

        def hong(*a):
            raise dang.DangLoi("YouTube từ chối")

        with mock.patch.dict(dang._DANG, {"youtube": hong}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job)
        self.assertEqual((self.dau["status"], self.dau["error"], self.dau["via"]), ("error", "YouTube: YouTube từ chối", "browser"))
        self.assertEqual(goi, [(False, "YouTube từ chối")])
        self.assertEqual(job["viec"]["trang_thai"], "error")

    def test_chay_thu_khong_ghi_dau_dang_va_khong_bao_quy_trinh(self):
        goi = []
        viec = dang.xep_hang("m1", [self.dich["id"]], khi_xong=lambda ok, loi: goi.append(ok), chay_thu=True)
        self.assertEqual(len(viec), 1)
        self.assertEqual(self.dau, {})                                  # chưa ghi dấu nào ngay cả lúc xếp hàng
        job = self.lay_viec()
        self.assertTrue(job["chay_thu"])

        def gia(*a):
            self.assertTrue(a[7])                                       # chay_thu (tham số thứ 8)
            raise dang.DangChayThu("tới nút cuối")

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job)
        self.assertEqual(self.dau, {})
        self.assertEqual(goi, [])
        self.assertEqual(job["viec"]["trang_thai"], "done")

    def test_chay_thu_xong_van_hien_luu_y(self):                         # dò ngoài đời cần thấy "Lưu ý" (vd. đã tự chuyển kênh) ngay ở kết quả chạy thử
        dang.xep_hang("m1", [self.dich["id"]], chay_thu=True)
        job = self.lay_viec()

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai):
            buoc("Lưu ý: đã tự chuyển kênh.")
            raise dang.DangChayThu("tới nút cuối")

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job)
        self.assertEqual(job["viec"]["buoc"], "Chạy thử xong, CHƯA đăng. tới nút cuối Lưu ý: đã tự chuyển kênh.")
        self.assertIn("CHƯA đăng", job["viec"]["buoc"])

    def test_mot_nen_tang_loi_khong_chan_nen_tang_kia_va_loi_duoc_giu(self):
        fb = {**self.dich, "id": "ba98765432ab", "nen_tang": "facebook", "ten": "FB", "loai": "ca_nhan"}
        tim = lambda i: fb if i == fb["id"] else self.dich
        with mock.patch.object(dang, "_tim_dich", side_effect=tim):
            viec = dang.xep_hang("m1", [fb["id"], self.dich["id"]])
        self.assertEqual([v["nen_tang"] for v in viec], ["youtube", "facebook"])           # lần lượt theo thứ tự ưu tiên (TikTok, YouTube, Facebook), không theo thứ tự tick
        job_yt, job_fb = self.lay_viec(), self.lay_viec()

        def hong(*a):
            raise dang.DangLoi("YouTube từ chối")

        with mock.patch.dict(dang._DANG, {"youtube": hong, "facebook": lambda *a: ""}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job_yt)
            self.assertEqual((job_yt["viec"]["trang_thai"], self.dau["status"]), ("error", "error"))
            dang._chay_viec(job_fb)                                                          # nền tảng đầu lỗi vẫn đăng nền tảng sau
        self.assertEqual(job_fb["viec"]["trang_thai"], "done")
        self.assertIn("facebook", self.dau["dang"])
        self.assertNotIn("youtube", self.dau["dang"])
        self.assertEqual(self.dau["status"], "error")                                       # còn YouTube chưa đăng: vẫn là lỗi, Kho còn nút thử lại
        self.assertEqual(self.dau["error"], "YouTube: YouTube từ chối")                       # lỗi không bị xoá khi Facebook xong
        # Thử lại: chỉ đăng nền tảng chưa có link, không đăng trùng Facebook (kể cả khi không dùng force)
        with mock.patch.object(dang, "_tim_dich", side_effect=tim):
            lai = dang.xep_hang("m1", [fb["id"], self.dich["id"]])
        self.assertEqual([v["nen_tang"] for v in lai], ["youtube"])
        self.assertIsNone(self.dau["error"])                                                # xếp hàng đăng lại thì bỏ lỗi cũ
        job = self.lay_viec()
        with mock.patch.dict(dang._DANG, {"youtube": lambda *a: "https://youtu.be/ok"}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job)
        self.assertEqual((self.dau["status"], self.dau["error"]), ("published", None))

    def test_chay_thu_van_chay_du_da_dang_roi(self):
        self.item["publish"] = {"status": "published", "via": "browser", "targets": ["youtube"], "dang": {"youtube": {"link": "https://youtu.be/cu"}}}
        self.assertEqual(len(dang.xep_hang("m1", [self.dich["id"]], chay_thu=True)), 1)
        self.lay_viec()

    def test_danh_dau_da_dang_sua_dau_loi_ma_khong_dang_lai(self):
        self.item["publish"] = {"status": "error", "via": "browser", "page": "abc", "targets": ["facebook", "youtube"], "error": "x", "dang": {"facebook": {"link": None}}}
        with mock.patch.object(dang.lib, "public_item", side_effect=lambda i: {"publish": i["publish"]}):
            dang.danh_dau_da_dang("m1", "youtube", "https://youtube.com/shorts/Bq4U57RPF90")
        self.assertEqual(self.dau["status"], "published")
        self.assertEqual(self.dau["dang"], {"facebook": {"link": None}, "youtube": {"link": "https://youtu.be/Bq4U57RPF90"}}, "link YouTube đưa về youtu.be/<mã>")
        self.assertIsNone(self.dau["error"])
        self.assertEqual(self.dau["via"], "browser")
        self.assertTrue(dang._hang.empty())                            # không xếp hàng, không mở trình duyệt

    def test_danh_dau_da_dang_chan_link_la(self):
        for nt, url in (("youtube", "https://evil.example/x"), ("youtube", "http://youtube.com/x"), ("facebook", "https://youtube.com/x"),
                        ("youtube", "https://www.youtube.com/@ThoPhamReview"), ("tiktok", "https://www.facebook.com/x"), ("tiktok", "https://u@www.tiktok.com/@a")):
            with self.subTest(nt=nt, url=url), self.assertRaises(HTTPException):
                dang.danh_dau_da_dang("m1", nt, url)

    def test_chuan_hoa_link_bai(self):
        """28/11/2026: link TikTok từng bị so với host của Facebook nên luôn bị từ chối; link YouTube đưa về youtu.be/<mã> để kiểm bài và đo lượt xem."""
        self.assertEqual(dang.chuan_hoa_link_bai("youtube", " https://www.youtube.com/watch?v=Bq4U57RPF90&t=3 "), "https://youtu.be/Bq4U57RPF90")
        self.assertEqual(dang.chuan_hoa_link_bai("tiktok", "https://www.tiktok.com/@ai.short.film88/video/7712438907912064263"),
                         "https://www.tiktok.com/@ai.short.film88/video/7712438907912064263")
        self.assertEqual(dang.chuan_hoa_link_bai("tiktok", "https://vt.tiktok.com/ZSabc123/"), "https://vt.tiktok.com/ZSabc123/")
        self.assertEqual(dang.chuan_hoa_link_bai("facebook", "https://www.facebook.com/reel/123"), "https://www.facebook.com/reel/123")
        self.assertEqual(dang.chuan_hoa_link_bai("youtube", ""), "")

    def test_da_dang_roi_thi_khong_dang_trung_tru_khi_force(self):
        self.item["publish"] = {"status": "published", "via": "browser", "targets": ["youtube"], "dang": {"youtube": {"link": "https://youtu.be/cu"}}}
        self.assertEqual(dang.xep_hang("m1", [self.dich["id"]]), [])
        self.assertTrue(dang._hang.empty())
        self.assertEqual(len(dang.xep_hang("m1", [self.dich["id"]], force=True)), 1)
        self.lay_viec()

    def test_video_da_gui_studio_thi_khong_ghi_de(self):
        self.item["publish"] = {"status": "sent", "page": "abc", "targets": ["youtube"]}
        with self.assertRaises(HTTPException) as cm:
            dang.xep_hang("m1", [self.dich["id"]])
        self.assertEqual(cm.exception.status_code, 409)

    def test_mot_nen_tang_chi_mot_noi_dang(self):
        with mock.patch.object(dang, "_tim_dich", side_effect=[self.dich, {**self.dich, "id": "ba98765432ab"}]):
            with self.assertRaises(HTTPException) as cm:
                dang.xep_hang("m1", [self.dich["id"], "ba98765432ab"])
        self.assertEqual(cm.exception.status_code, 400)

    def test_dinh_dang_khong_ho_tro(self):
        with mock.patch.object(dang.lib, "source_path", return_value=(str(self.tep), "webm")):
            with self.assertRaises(HTTPException) as cm:
                dang.xep_hang("m1", [self.dich["id"]])
        self.assertEqual(cm.exception.status_code, 400)

    def test_chua_dang_nhap_thi_bao_409(self):
        with mock.patch.object(dang, "_can_dang_nhap", side_effect=dang.DangLoi("Chưa đăng nhập YouTube")):
            with self.assertRaises(HTTPException) as cm:
                dang.xep_hang("m1", [self.dich["id"]])
        self.assertEqual(cm.exception.status_code, 409)

    # ---- kẹt và xử lý tay: điểm không quay lại, lượt thử, đồng hồ canh, nút Dừng/Huỷ
    def chay_job(self, gia, **kw):
        dang.xep_hang("m1", [self.dich["id"]], **kw)
        job = self.lay_viec()
        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo"):
            dang._chay_viec(job)
        return job

    def test_khong_xep_trung_nen_tang_dang_co_viec_cho_hoac_chay(self):
        self.assertEqual(len(dang.xep_hang("m1", [self.dich["id"]])), 1)
        self.assertEqual(dang.xep_hang("m1", [self.dich["id"]]), [])                       # việc đầu còn chờ: xếp thêm là đăng trùng
        self.assertEqual(dang.xep_hang("m1", [self.dich["id"]], force=True), [])           # force cũng không vượt được việc đang chờ
        self.assertEqual(len(dang.xep_hang("m1", [self.dich["id"]], chay_thu=True)), 1)    # chạy thử thì được

    def test_loi_truoc_khi_bam_dang_la_loi_an_toan_va_dem_luot(self):
        def hong(*a):
            raise dang.DangLoi("Không thấy nút Tiếp")
        job = self.chay_job(hong)
        self.assertEqual(self.dau["dang_do"]["youtube"], {"dich": self.dich["id"], "da_bam": False, "thu": 1})
        self.assertTrue(dang.loi_an_toan(self.item["publish"]))                            # chưa bấm Đăng: chắc chắn chưa có bài, tự đăng lại được
        self.assertNotIn("chưa chắc", job["viec"]["loi"])

    def test_loi_sau_khi_bam_dang_khong_an_toan_va_noi_ro(self):
        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai):
            buoc(f"{dang.BUOC_DA_BAM}, đang chờ YouTube xác nhận...")
            raise dang.DangLoi("Hết thời gian chờ YouTube xác nhận đã đăng.")
        job = self.chay_job(gia)
        self.assertTrue(self.dau["dang_do"]["youtube"]["da_bam"])
        self.assertFalse(dang.loi_an_toan(self.item["publish"]))                           # bài có thể đã lên: không tự đăng lại
        self.assertIn("chưa chắc bài đã lên YouTube", job["viec"]["loi"])
        self.assertIn("chưa chắc bài đã lên YouTube", self.dau["error"])

    def test_het_luot_thu_lai_tu_dong_thi_khong_con_an_toan(self):
        def hong(*a):
            raise dang.DangLoi("x")
        for _ in range(dang.THU_LAI_TOI_DA + 1):
            self.chay_job(hong)
        self.assertEqual(self.dau["dang_do"]["youtube"]["thu"], dang.THU_LAI_TOI_DA + 1)
        self.assertFalse(dang.loi_an_toan(self.item["publish"]))

    def test_dang_xong_thi_bo_tien_do_cua_nen_tang(self):
        self.chay_job(lambda *a: "https://youtu.be/x")
        self.assertEqual(self.dau["dang_do"], {})
        self.assertEqual(self.dau["status"], "published")

    def test_chay_thu_khong_ghi_tien_do(self):
        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai):
            buoc(f"{dang.BUOC_DA_BAM}, thử")
            raise dang.DangChayThu("dừng")
        self.chay_job(gia, chay_thu=True)
        self.assertEqual(self.dau, {})                                                     # chạy thử không ghi dấu nào

    def test_nguoi_dung_dung_viec_dang_chay_thi_bao_ly_do_thay_vi_loi_ket_noi(self):
        dang.xep_hang("m1", [self.dich["id"]])
        job = self.lay_viec()
        cua_so = mock.MagicMock()

        def gia(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, chay_thu, nhan_ai):
            buoc("Đang chuyển bước (3)...")
            dang.dung_viec(job["viec"]["id"])                                             # như bấm Dừng từ luồng khác
            raise RuntimeError("no close frame received or sent")                         # trình duyệt bị đóng: lỗi kết nối chỉ là hệ quả

        with mock.patch.dict(dang._DANG, {"youtube": gia}), mock.patch.object(dang, "_CuaSo") as cs_cls:
            cs_cls.return_value.__enter__.return_value = cua_so
            dang._chay_viec(job)
        cua_so.dong_cuong_buc.assert_called_once()
        self.assertEqual(job["viec"]["trang_thai"], "error")
        self.assertEqual(job["viec"]["loi"], "Bạn đã dừng việc này khi nó đang ở bước: Đang chuyển bước (3)....")
        self.assertNotIn("close frame", self.dau["error"])

    def test_dung_viec_da_xong_hoac_khong_co_thi_bao_loi(self):
        self.chay_job(lambda *a: "https://youtu.be/x")
        with dang._viec_lock:
            xong = dang._viec[-1]["id"]
        with self.assertRaises(HTTPException) as cm:
            dang.dung_viec(xong)
        self.assertEqual(cm.exception.status_code, 409)
        with self.assertRaises(HTTPException) as cm:
            dang.dung_viec("khongco")
        self.assertEqual(cm.exception.status_code, 404)

    def test_huy_viec_cho_toi_luot_thi_gan_loi_da_huy_va_luong_nen_bo_qua(self):
        viec = dang.xep_hang("m1", [self.dich["id"]])
        kq = dang.dung_viec(viec[0]["id"])
        self.assertEqual((kq["trang_thai"], kq["buoc"]), ("error", "Đã huỷ"))
        self.assertEqual(self.dau["status"], "error")
        self.assertIn("huỷ", self.dau["error"])
        self.assertFalse(dang.dang_cho_muc("m1"))                                          # không còn tính là đang chờ: đăng lại được ngay
        self.assertTrue(self.lay_viec()["viec"]["huy"])                                    # luồng nền gặp việc này sẽ bỏ qua

    def test_het_gio_thi_dong_trinh_duyet_va_noi_ro_buoc_ket(self):
        v = {"buoc": "Đang chuyển bước (3)...", "bat_dau": time.time() - 25 * 60}
        cs = mock.MagicMock()
        dang._dung_cuong_buc(v, {"cs": cs}, "het_gio")
        cs.dong_cuong_buc.assert_called_once()
        self.assertIn("25 phút", dang._loi_khi_dung(v))
        self.assertIn("Đang chuyển bước (3)...", dang._loi_khi_dung(v))

    def test_dong_ho_canh_theo_dung_luong_va_huy_khi_xong(self):
        with mock.patch.object(dang.threading, "Timer") as timer:
            self.chay_job(lambda *a: "https://youtu.be/x")
        self.assertEqual(timer.call_args.args[0], dang.TAI_LEN_TOI_THIEU + dang.TOI_DA_THEM)   # tệp 1 byte: hạn tối thiểu
        timer.return_value.cancel.assert_called_once()

class AnhBiaGocDangTest(unittest.TestCase):
    """`anh_bia_goc_dang`: ảnh bìa gốc trong Kho (đuôi .jpg nhưng có thể là WebP, hoặc khung hình 480px) thành JPEG thật đủ lớn cho YouTube, lấy từ VIDEO GỐC."""

    def setUp(self):
        from PIL import Image
        self.Image = Image
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.thu_muc = Path(tmp.name)
        self.anh_goc = self.thu_muc / "goc.jpg"
        Image.new("RGB", (480, 270), (200, 30, 30)).save(self.anh_goc, "WEBP")       # như ảnh YouTube trả WebP nhưng Kho đặt đuôi .jpg
        self.muc = {"a1": {"id": "a1", "thumb_rel": "goc.jpg"}, "p1": {"id": "p1", "product": {"source_id": "a1"}, "thumb_rel": "p1.jpg"}}
        for p in (
            mock.patch.object(dang, "ANH_BIA_GOC_DIR", self.thu_muc / "dang"),
            mock.patch.object(dang.lib, "get_item", side_effect=lambda i: self.muc.get(i)),
            mock.patch.object(dang.lib, "_thumb_path", side_effect=lambda m: self.anh_goc if m.get("thumb_rel") == "goc.jpg" and self.anh_goc.is_file() else None),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_doi_webp_thanh_jpeg_phong_len_va_lay_tu_video_goc(self):
        duong_dan, ly_do = dang.anh_bia_goc_dang(self.muc["p1"])
        self.assertEqual((duong_dan, ly_do), (self.thu_muc / "dang" / "a1.jpg", ""))      # theo mã VIDEO GỐC, không theo thành phẩm
        with self.Image.open(duong_dan) as a:
            self.assertEqual((a.format, a.size), ("JPEG", (1280, 720)))                  # YouTube đòi rộng ≥ 640px
        self.assertLessEqual(duong_dan.stat().st_size, dang.ANH_BIA_GOC_TOI_DA)

    def test_dung_lai_ban_da_doi_khi_anh_goc_khong_doi(self):
        dau, _ = dang.anh_bia_goc_dang(self.muc["p1"])
        luc = dau.stat().st_mtime_ns
        time.sleep(0.02)
        lai, _ = dang.anh_bia_goc_dang(self.muc["p1"])
        self.assertEqual((lai, lai.stat().st_mtime_ns), (dau, luc))                   # không ghi lại tệp mà cửa sổ YouTube có thể còn giữ

    def test_video_goc_khong_con_hoac_khong_co_anh(self):
        self.assertEqual(dang.anh_bia_goc_dang({"id": "p2", "product": {"source_id": "mat"}}), (None, "không còn video gốc trong Kho"))
        self.anh_goc.unlink()
        self.assertEqual(dang.anh_bia_goc_dang(self.muc["p1"]), (None, "video gốc không có ảnh bìa trong Kho"))

    def test_anh_hong_thi_bao_ly_do_khong_nem_loi(self):
        self.anh_goc.write_bytes(b"khong phai anh")
        duong_dan, ly_do = dang.anh_bia_goc_dang(self.muc["p1"])
        self.assertIsNone(duong_dan)
        self.assertTrue(ly_do.startswith("không đọc được ảnh bìa gốc"))



class HanTaiLenTest(unittest.TestCase):
    @staticmethod
    def tep_co(mb):
        """Đường dẫn giả chỉ biết dung lượng (không tạo tệp thật: tệp GB tốn nhiều giây trên Windows)."""
        return mock.Mock(stat=lambda: mock.Mock(st_size=int(mb * 1_000_000)))

    def test_nho_cho_toi_thieu_lon_cho_theo_dung_luong_co_tran(self):
        self.assertEqual(dang._han_tai_len(self.tep_co(0.001)), dang.TAI_LEN_TOI_THIEU)
        self.assertEqual(dang._han_tai_len(self.tep_co(300)), 300 * dang.TAI_LEN_GIAY_MOI_MB)
        self.assertEqual(dang._han_tai_len(self.tep_co(5000)), dang.TAI_LEN_TOI_DA)               # có trần
        self.assertEqual(dang._han_tai_len(Path("khong-co.mp4")), dang.TAI_LEN_TOI_DA)           # không đọc được dung lượng: chờ tối đa như cũ


class CuaSoFbKet(CuaSoFb):
    """Facebook để nút Tiếp bật mãi: bấm không sang bước mới (ca đã gặp 28/10/2026, từng treo cả giờ)."""

    def trang_thai_nut(self, chu, o_duoi=False):
        if chu == dang.FB_BUOC_TIEP and self.da_tai:
            return "enabled"
        return super().trang_thai_nut(chu, o_duoi)


class FacebookKetTiepTest(unittest.TestCase):
    def test_bam_tiep_qua_so_lan_ma_chua_toi_nut_dang_thi_bao_loi_ngay(self):
        cs = CuaSoFbKet()
        buoc = []
        with mock.patch.object(dang.time, "sleep"), self.assertRaises(dang.DangLoi) as cm:
            dang._dang_facebook(cs, DangFacebookTest.page, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append)
        self.assertIn("'Tiếp'", str(cm.exception))
        self.assertEqual(cs.tiep_da_bam, dang.FB_TIEP_TOI_DA)
        self.assertFalse(cs.cuoi_da_bam)                                                  # không bao giờ bấm nút đăng
        self.assertFalse(any(b.startswith(dang.BUOC_DA_BAM) for b in buoc))


class BuocDaBamTest(unittest.TestCase):
    """Cả ba bộ đăng báo `BUOC_DA_BAM` ngay SAU khi bấm nút đăng cuối (và không báo sớm hơn): đó là điểm không quay lại."""

    def test_facebook_bao_sau_khi_bam_nut_cuoi(self):
        cs, buoc = CuaSoFb(tiep_so=1), []
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_facebook(cs, DangFacebookTest.ca_nhan, Path("v.mp4"), "T", "M", "PUBLIC", lambda s: buoc.append((s, cs.cuoi_da_bam)))
        self.assertEqual([da for s, da in buoc if s.startswith(dang.BUOC_DA_BAM)], [True])      # lúc báo "đã bấm", nút cuối đã được bấm
        self.assertEqual([da for s, da in buoc if s == "Đang bấm đăng..."], [False])            # còn lúc báo "đang bấm" thì chưa

    def test_youtube_bao_sau_khi_bam_nut_dang(self):
        cs, buoc = CuaSoGia(), []
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_youtube(cs, DangYoutubeTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append)
        i = next(n for n, s in enumerate(buoc) if s.startswith(dang.BUOC_DA_BAM))
        self.assertEqual(buoc[i - 1], "Đang bấm Đăng...")                                 # ngay sau bước bấm, trước bước chờ xác nhận

    def test_tiktok_bao_sau_khi_bam_nut_dang(self):
        cs, buoc = CuaSoTt(), []
        with mock.patch.object(dang.time, "sleep"):
            dang._dang_tiktok(cs, DangTiktokTest.dich, Path("v.mp4"), "T", "M", "PUBLIC", buoc.append)
        i = next(n for n, s in enumerate(buoc) if s.startswith(dang.BUOC_DA_BAM))
        self.assertEqual(buoc[i - 1], "Đang bấm Đăng...")


class LoiAnToanTest(unittest.TestCase):
    def pub(self, **kw):
        return {"via": "browser", "status": "error", "targets": ["youtube", "facebook"], "dang": {"youtube": {"link": "u"}},
                "dang_do": {"facebook": {"da_bam": False, "thu": 1}}, **kw}

    def test_chi_an_toan_khi_moi_noi_thieu_chua_bam_dang_va_con_luot(self):
        self.assertTrue(dang.loi_an_toan(self.pub()))
        self.assertFalse(dang.loi_an_toan(self.pub(dang_do={"facebook": {"da_bam": True, "thu": 1}})))
        self.assertFalse(dang.loi_an_toan(self.pub(dang_do={"facebook": {"da_bam": False, "thu": dang.THU_LAI_TOI_DA + 1}})))
        self.assertTrue(dang.loi_an_toan(self.pub(dang_do={"facebook": {"da_bam": False, "thu": dang.THU_LAI_TOI_DA}})))

    def test_dau_cu_khong_co_tien_do_thi_khong_an_toan(self):
        self.assertFalse(dang.loi_an_toan(self.pub(dang_do={})))                           # dấu từ trước khi có `dang_do`: giữ cách cũ (để người dùng xem)
        self.assertFalse(dang.loi_an_toan(None))
        self.assertFalse(dang.loi_an_toan(self.pub(via=None)))                             # dấu của Studio không áp dụng
        self.assertFalse(dang.loi_an_toan(self.pub(dang={"youtube": {}, "facebook": {}})))  # không còn nơi nào thiếu

    def test_moi_nen_tang_thieu_deu_phai_an_toan(self):
        p = self.pub(targets=["youtube", "facebook", "tiktok"], dang_do={"facebook": {"da_bam": False, "thu": 1}, "tiktok": {"da_bam": True, "thu": 1}})
        self.assertFalse(dang.loi_an_toan(p))


class ThucDayTest(unittest.TestCase):
    """Việc đăng bị mất khi AutoReup khởi động lại: dấu còn "đang đăng" mà không còn việc nào chạy."""

    def setUp(self):
        self.items = {}

        def ghi(ma, d):
            self.items[ma]["publish"] = {**d} if d else None
            return True

        for p in (
            mock.patch.object(dang.lib, "list_items", side_effect=lambda: list(self.items.values())),
            mock.patch.object(dang.lib, "get_item", side_effect=lambda i: self.items.get(i)),
            mock.patch.object(dang.lib, "set_publish", side_effect=ghi),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(HangDoiTest.don_hang_doi)
        HangDoiTest.don_hang_doi()

    def them(self, ma="m1", **publish):
        self.items[ma] = {"id": ma, "publish": {
            "via": "browser", "status": "partial", "targets": ["youtube", "facebook"], "dang": {"youtube": {"link": "https://youtu.be/a"}},
            "error": None, "page": "p1", "sent_at": "2026-10-28T03:00:00", "dang_do": {"facebook": {"da_bam": False, "thu": 1}}, **publish}}

    def test_viec_mat_truoc_khi_bam_dang_ghi_loi_an_toan_va_bao_quy_trinh(self):
        self.them()
        with mock.patch.object(dang, "khi_mo_coi") as bao:
            self.assertEqual(dang.thuc_day(), ["m1"])
        pub = self.items["m1"]["publish"]
        self.assertEqual(pub["status"], "error")
        self.assertTrue(pub["error"].startswith("Facebook: Việc đăng bị mất giữa chừng"))
        self.assertEqual(pub["dang"], {"youtube": {"link": "https://youtu.be/a"}})         # nơi đã đăng giữ nguyên
        self.assertTrue(dang.loi_an_toan(pub))                                             # quy trình được phép tự đăng lại
        bao.assert_called_once_with("m1", pub["error"])

    def test_viec_mat_sau_khi_bam_dang_noi_chua_chac_va_khong_tu_dang_lai(self):
        self.them(dang_do={"facebook": {"da_bam": True, "thu": 1}})
        dang.thuc_day()
        pub = self.items["m1"]["publish"]
        self.assertIn("chưa chắc bài đã lên", pub["error"])
        self.assertFalse(dang.loi_an_toan(pub))

    def test_con_viec_dang_cho_hoac_chay_thi_khong_dung_vao(self):
        self.them()
        before = dict(self.items["m1"]["publish"])
        dang._viec_moi("m1", {"id": "0123456789ab", "nen_tang": "facebook", "ten": "Kênh"})   # trạng thái queued
        self.assertEqual(dang.thuc_day(), [])
        self.assertEqual(self.items["m1"]["publish"], before)

    def test_bo_qua_dau_da_xong_da_loi_da_hoan_thanh_hoac_cua_studio(self):
        self.them("a", status="published")
        self.them("b", status="error", error="Facebook: x")
        self.them("c")
        self.items["c"]["completed"] = True
        self.them("d", via=None)
        self.assertEqual(dang.thuc_day(), [])

    def test_dau_cu_khong_co_tien_do_van_xu_ly_nhung_khong_cho_tu_dang_lai(self):
        self.them(dang_do={})
        dang.thuc_day()
        pub = self.items["m1"]["publish"]
        self.assertEqual(pub["status"], "error")
        self.assertFalse(dang.loi_an_toan(pub))


class DonTrinhDuyetMoCoiTest(unittest.TestCase):
    def test_khong_phai_windows_hoac_tat_thi_bo_qua(self):
        with mock.patch.object(dang.os, "name", "posix"), mock.patch.object(dang.subprocess, "run") as run:
            self.assertEqual(dang._don_trinh_duyet_mo_coi(), 0)
        run.assert_not_called()
        with mock.patch.object(dang.os, "name", "nt"), mock.patch.dict(dang.os.environ, {"DANG_DON_MO_COI": "0"}), \
                mock.patch.object(dang.subprocess, "run") as run:
            self.assertEqual(dang._don_trinh_duyet_mo_coi(), 0)
        run.assert_not_called()

    def test_chi_dong_trinh_duyet_co_cong_go_loi_cua_ho_so_dang(self):
        kq = mock.Mock(stdout="2\r\n")
        with mock.patch.object(dang.os, "name", "nt"), mock.patch.dict(dang.os.environ, {"DANG_DON_MO_COI": "1"}), \
                mock.patch.object(dang.subprocess, "run", return_value=kq) as run:
            self.assertEqual(dang._don_trinh_duyet_mo_coi(), 2)
        lenh = run.call_args.args[0]
        self.assertEqual(lenh[0], "powershell")
        self.assertIn("--remote-debugging-port", lenh[-1])                                 # cửa sổ đăng nhập (không có cổng gỡ lỗi) không bị đụng
        goc = run.call_args.kwargs["env"]["AR_DANG_HO_SO"]
        self.assertTrue(goc.startswith(str(dang.PROFILE_ROOT)) and goc.endswith("dang-"))  # chỉ hồ sơ `login/dang-*`, không phải trình duyệt của người dùng

    def test_dau_ra_la_khong_hoac_hong_thi_tra_khong(self):
        with mock.patch.object(dang.os, "name", "nt"), mock.patch.dict(dang.os.environ, {"DANG_DON_MO_COI": "1"}), \
                mock.patch.object(dang.subprocess, "run", return_value=mock.Mock(stdout="")):
            self.assertEqual(dang._don_trinh_duyet_mo_coi(), 0)


class StudioBoQuaMucTrinhDuyetTest(unittest.TestCase):
    def test_tu_dong_bo_cua_studio_khong_dong_toi_muc_dang_bang_trinh_duyet(self):
        items = [
            {"id": "a", "publish": {"status": "error", "page": "p", "targets": ["youtube"], "via": "browser"}},
            {"id": "b", "publish": {"status": "error", "page": "p", "targets": ["youtube"]}},
            {"id": "c", "publish": None},
        ]
        with mock.patch.object(gui_studio.lib, "list_items", return_value=items):
            self.assertEqual([i["id"] for i in gui_studio._muc_cua_studio()], ["b"])


if __name__ == "__main__":
    unittest.main()


class ThucDayChuaBatDauTest(unittest.TestCase):
    """Việc đăng mất khi khởi động lại mà một nền tảng CHƯA KỊP BẮT ĐẦU (28/11/2026, lỗi thật: Phần 2 - Toàn Dân Đối Đầu, YouTube có tiến độ, Facebook chưa):
    chắc chắn chưa có bài nên phải được tự đăng lại; trước đó `loi_an_toan` từ chối vì Facebook không có ghi nhận tiến độ."""
    def setUp(self):
        self.items = {}
        for p in (mock.patch.object(dang.lib, "list_items", side_effect=lambda: list(self.items.values())),
                  mock.patch.object(dang.lib, "get_item", side_effect=lambda i: self.items.get(i)),
                  mock.patch.object(dang.lib, "set_publish", side_effect=lambda i, d: self.items[i].__setitem__("publish", d)),
                  mock.patch.object(dang, "dang_cho_muc", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def test_nen_tang_chua_bat_dau_thi_cho_tu_dang_lai(self):
        self.items["m1"] = {"id": "m1", "publish": {"status": "sent", "via": "browser", "targets": ["youtube", "facebook"], "dang": {}, "page": "p",
                                                    "dang_do": {"youtube": {"dich": "p", "da_bam": False, "thu": 1}}}}
        dang.thuc_day()
        pub = self.items["m1"]["publish"]
        self.assertEqual(pub["dang_do"]["facebook"]["da_bam"], False)
        self.assertTrue(dang.loi_an_toan(pub))

    def test_dau_loi_cu_cung_loai_duoc_bu_tien_do(self):
        self.items["m1"] = {"id": "m1", "publish": {"status": "error", "via": "browser", "targets": ["youtube", "facebook"], "dang": {}, "page": "p",
                                                    "error": f"Facebook: {dang.LOI_MAT_TRUOC_BAM}", "dang_do": {"youtube": {"dich": "p", "da_bam": False, "thu": 1}}}}
        self.assertFalse(dang.loi_an_toan(self.items["m1"]["publish"]))
        dang.thuc_day()
        self.assertTrue(dang.loi_an_toan(self.items["m1"]["publish"]))
