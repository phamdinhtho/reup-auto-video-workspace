"""Bản Shorts cắt từ thành phẩm dài (28/11/2026, mục 6 của kế hoạch tăng độ phủ YouTube): công đoạn `shorts` của quy trình, đánh dấu ở Kho, đăng riêng lên
YouTube sau video dài, gắn "Video có liên quan". Không mở trình duyệt, không chạy ffmpeg (phần cắt thật ở tests/dung_video/test_cat_shorts.py)."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import kho as lib
from backend.tang.services import tang_studio
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from backend.tu_dong_hoa.services import quy_trinh


def tp(ma, **kw):
    return {"id": ma, "key": f"local:{ma}", "url": "", "rel": f"AutoReup/{ma}.mp4", "ext": "mp4", "title": ma, "added_at": "2026-11-28T00:00:00",
            "product": {"workflow": "QT", "source_id": "g1"}, **kw}


class KhoShortsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        goc = Path(tmp.name)
        for p in (mock.patch.object(lib, "LIBRARY_DIR", goc), mock.patch.object(lib, "INDEX_FILE", goc / "index.json"),
                  mock.patch.object(lib, "_index_cache", None), mock.patch.object(lib, "LIBRARY_ENABLED", True)):
            p.start()
            self.addCleanup(p.stop)
        lib._save_index([tp("dai"), tp("s_cu"), tp("s_da_dang", publish={"status": "published"})])

    def test_danh_dau_va_tim_ban_shorts(self):
        self.assertTrue(lib.danh_dau_shorts("s_cu", "dai", 120.04))
        lib.danh_dau_shorts("s_da_dang", "dai", 10)
        self.assertEqual(lib.get_item("s_cu")["product"], {"workflow": "QT", "source_id": "g1", "kind": "shorts", "cha": "dai", "tu_giay": 120.0})
        self.assertTrue(lib.la_shorts(lib.get_item("s_cu")))
        self.assertFalse(lib.la_shorts(lib.get_item("dai")))
        self.assertEqual([x["id"] for x in lib.shorts_chua_dang("g1")], ["s_cu"], "bản đã đăng thì giữ")
        self.assertEqual([x["id"] for x in lib.thanh_pham_cu(lib._load_index(), "QT", "g1")], ["dai"],
                         "dựng lại video dài không xoá bản Shorts và không lấy dấu đăng của nó")


class MakeShortsTest(unittest.TestCase):
    def chay(self, thoi_luong=3600.0, loi=None):
        opts = WorkflowOptions(langs=["vi"], shorts=True, shorts_giay=50)
        st, mark = {}, []

        def cat(src, dst, giay, tl, rong, cao):
            if loi:
                raise RuntimeError(loi)
            Path(dst).write_bytes(b"x" * 2000)
            return {"tu": 120.0, "giay": giay, "cach": "am_luong"}
        dai = tp("dai", duration=thoi_luong, width=1920, height=1080, description="Mô tả", hashtags=["phim"])
        with mock.patch.object(lib, "get_item", return_value=dai), mock.patch.object(lib, "source_path", return_value=("D:/kho/dai.mp4", "mp4")), \
                mock.patch.object(quy_trinh.cat_shorts, "cat", side_effect=cat) as goi_cat, \
                mock.patch.object(lib, "shorts_chua_dang", return_value=[{"id": "s_cu"}]), mock.patch.object(lib, "delete_item") as xoa, \
                mock.patch.object(lib, "add_product", return_value={"id": "s_moi"}) as them, mock.patch.object(lib, "danh_dau_shorts") as dau, \
                mock.patch.object(quy_trinh, "_tieu_de_shorts", return_value=("Tên Shorts | Phần 2", "ai")),                 mock.patch.object(quy_trinh, "_mark", side_effect=lambda *a, **k: mark.append((a, k))):
            quy_trinh._make_shorts("dai", "g1", "Tên video", opts, st)
        return st, mark, goi_cat, xoa, them, dau

    def test_cat_va_luu_thanh_pham_phu(self):
        st, mark, goi_cat, xoa, them, dau = self.chay()
        self.assertEqual(goi_cat.call_args[0][2:], (50, 3600.0, 1920, 1080))
        xoa.assert_called_once_with("s_cu")
        a, k = them.call_args
        self.assertEqual((a[1], a[2], a[3], a[4], k["thay_ban_cu"], k["hashtags"]), ("Tên Shorts | Phần 2", "QT", "g1", 50.0, False, ["phim"]),
                         "thành phẩm PHỤ: không thay thành phẩm chính; tiêu đề riêng của Shorts")
        dau.assert_called_once_with("s_moi", "dai", 120.0)
        (args, kw), = mark
        self.assertEqual((args[2], args[3]), ("success", ("shorts",)))
        self.assertEqual(kw["steps_by"]["shorts"][0]["detail"], "Đoạn 2:00–2:50 (50 giây, đoạn ồn nhất), khung dọc 9:16 · tiêu đề AI viết: «Tên Shorts | Phần 2»")
        self.assertEqual((st["shorts"], st["shorts_id"]), ("done", "s_moi"))

    def test_thanh_pham_ngan_thi_khong_cat(self):
        st, mark, goi_cat, *_ = self.chay(thoi_luong=120.0)
        goi_cat.assert_not_called()
        self.assertEqual(mark[0][0][2], "success")
        self.assertIn("đăng thẳng đã là Shorts", mark[0][1]["steps_by"]["shorts"][0]["detail"])

    def test_loi_chi_ghi_vao_cong_doan(self):
        st, mark, *_ , them, _dau = self.chay(loi="ffmpeg hỏng")
        them.assert_not_called()
        self.assertEqual((mark[0][0][2], st["shorts"]), ("failed", "error"))
        self.assertIn("ffmpeg hỏng", st["shorts_error"])

    def test_tat_thi_khong_lam_gi(self):
        with mock.patch.object(quy_trinh, "_mark") as m:
            quy_trinh._make_shorts("dai", "g1", "T", WorkflowOptions(langs=["vi"]), {})
        m.assert_not_called()

    def test_ban_shorts_khong_tinh_la_thanh_pham_chua_dang_cua_video(self):
        self.assertEqual([p["id"] for p in quy_trinh._thanh_pham_chua_dang([tp("dai"), tp("s", product={"kind": "shorts", "source_id": "g1"})])], ["dai"])


class DangShortsTest(unittest.TestCase):
    DICH = [{"id": "y" * 12, "nen_tang": "youtube"}, {"id": "f" * 12, "nen_tang": "facebook"}]

    def chay(self, video_dai, chay_thu=False):
        shorts = tp("s", product={"workflow": "QT", "source_id": "g1", "kind": "shorts", "cha": "dai"})
        with mock.patch.object(lib, "get_item", return_value=shorts), mock.patch.object(tang_studio.san_sang, "yeu_cau"), \
                mock.patch.object(dang, "danh_sach_dich", return_value=self.DICH), mock.patch.object(dang, "video_dai_cua_shorts", return_value=video_dai), \
                mock.patch.object(dang, "co_anh_bia", return_value=False), mock.patch.object(dang, "xep_hang", return_value=[{"id": "v"}]) as xep:
            viec = tang_studio.dang_mot_thanh_pham("s", ["y" * 12, "f" * 12], chay_thu=chay_thu)
        return viec, xep

    def test_chi_dang_youtube_sau_video_dai(self):
        viec, xep = self.chay({"da_dang": True, "link": "https://youtu.be/AAAAAAAAAAA"})
        self.assertEqual(viec, [{"id": "v"}])
        self.assertEqual(xep.call_args[0][1], ["y" * 12], "bản Shorts không lên Facebook")

    def test_video_dai_chua_len_youtube_thi_cho(self):
        viec, xep = self.chay({"da_dang": False, "link": None})
        self.assertEqual(viec, [])
        xep.assert_not_called()
        viec, xep = self.chay({"da_dang": False, "link": None}, chay_thu=True)
        self.assertEqual(xep.call_args[0][1], ["y" * 12], "chạy thử không phải chờ")

    def test_video_dai_tu_so_luot_xem_khi_da_bi_don(self):
        with mock.patch.object(lib, "get_item", return_value=None), \
                mock.patch("backend.tu_dong_hoa.services.luot_xem._doc", return_value={"bai": {"dai": {"nen_tang": {"youtube": {"link": "https://youtu.be/X"}}}}}):
            self.assertEqual(dang.video_dai_cua_shorts({"product": {"kind": "shorts", "cha": "dai"}}), {"da_dang": True, "link": "https://youtu.be/X"})
        with mock.patch.object(lib, "get_item", return_value={"publish": {"dang": {"facebook": {"link": None}}}}), \
                mock.patch("backend.tu_dong_hoa.services.luot_xem._doc", return_value={"bai": {}}):
            self.assertFalse(dang.video_dai_cua_shorts({"product": {"cha": "dai"}})["da_dang"])


class GanVideoLienQuanTest(unittest.TestCase):
    class Cs:
        def __init__(self, co_o=True, chan=True):
            self.co_o, self.chan, self.js_ds = co_o, chan, []

        def js(self, bt, timeout=20):
            self.js_ds.append(bt)
            if bt == dang.YT_JS_CO_O_LIEN_QUAN:
                return self.co_o
            if bt == dang.YT_JS_BAM_O_LIEN_QUAN:
                return self.co_o
            if bt == dang.YT_JS_CHAN_LIEN_QUAN:
                return self.chan
            if bt == dang.YT_JS_DONG_CHAN_LIEN_QUAN:
                return True
            return None

    def test_kenh_chua_duoc_dung_tinh_nang(self):
        """Đã dò thật 28/11/2026: kênh của tài khoản quản lý chưa xác minh thì YouTube mở hộp "Chỉ chủ sở hữu kênh..." thay vì hộp chọn video."""
        cs, buoc = self.Cs(), []
        with mock.patch.object(dang.time, "sleep"):
            self.assertEqual(dang._yt_gan_video_lien_quan(cs, "AAAAAAAAAAA", buoc.append), "khong_cho")
        self.assertIn(dang.YT_JS_DONG_CHAN_LIEN_QUAN, cs.js_ds, "đóng hộp thông báo để các bước sau bấm được")
        self.assertEqual(buoc[-1], dang.LUU_Y_LIEN_QUAN_KHONG_CHO)

    def test_khong_thay_o_thi_ghi_luu_y_va_khong_nem(self):
        cs, buoc = self.Cs(co_o=False), []
        with mock.patch.object(dang.time, "sleep"), mock.patch.object(dang, "YT_LIEN_QUAN_CHO", 0):
            self.assertEqual(dang._yt_gan_video_lien_quan(cs, "AAAAAAAAAAA", buoc.append), "loi")
        self.assertTrue(buoc[-1].startswith("Lưu ý: chưa gắn được \"Video có liên quan\""))
        self.assertIn(dang.YT_JS_HUY_HOP_LIEN_QUAN, cs.js_ds)


if __name__ == "__main__":
    unittest.main()


class BanFacebookTest(unittest.TestCase):
    """Bản rút gọn cho Facebook (28/11/2026, người dùng chọn cho Thơ Phạm Review): video dài chỉ lên YouTube, Facebook nhận N phút đầu."""
    DICH = [{"id": "y" * 12, "nen_tang": "youtube"}, {"id": "f" * 12, "nen_tang": "facebook"}, {"id": "t" * 12, "nen_tang": "tiktok"}]
    TAT_CA = ["y" * 12, "f" * 12, "t" * 12]

    def loc(self, muc, fb_ngan=True):
        qt = {"options": {"fb_ngan": fb_ngan, "fb_ngan_phut": 15, "save_product": True}}
        with mock.patch.object(dang, "danh_sach_dich", return_value=self.DICH), mock.patch.object(quy_trinh, "lookup", return_value=qt):
            return tang_studio.loc_noi_dang(muc, self.TAT_CA)

    def test_loc_noi_dang(self):
        self.assertEqual(self.loc(tp("dai", duration=3600.0)), ["y" * 12, "t" * 12], "video dài của quy trình bật fb_ngan: bỏ Facebook")
        self.assertEqual(self.loc(tp("dai", duration=900.0)), self.TAT_CA, "video không dài hơn mốc đủ nhiều: không có bản rút gọn, đăng nguyên video")
        self.assertEqual(self.loc(tp("dai", duration=3600.0), fb_ngan=False), self.TAT_CA)
        fb = tp("fb", duration=905.0, product={"workflow": "QT", "source_id": "g1", "kind": "fb_ngan", "cha": "dai"})
        self.assertEqual(self.loc(fb), ["f" * 12], "bản rút gọn chỉ lên Facebook")
        sh = tp("s", product={"workflow": "QT", "source_id": "g1", "kind": "shorts", "cha": "dai"})
        self.assertEqual(self.loc(sh), ["y" * 12])

    def test_khong_con_noi_nao_thi_khong_danh_dau_hoan_thanh(self):
        fb = tp("fb", product={"workflow": "QT", "source_id": "g1", "kind": "fb_ngan", "cha": "dai"})
        with mock.patch.object(lib, "get_item", return_value=fb), mock.patch.object(tang_studio.san_sang, "yeu_cau"), \
                mock.patch.object(dang, "danh_sach_dich", return_value=self.DICH), mock.patch.object(dang, "xep_hang") as xep, \
                mock.patch.object(lib, "toggle_completed") as ht:
            self.assertEqual(tang_studio.dang_mot_thanh_pham("fb", ["y" * 12]), [])
        xep.assert_not_called()
        ht.assert_not_called()

    def test_ban_rut_gon_cho_video_dai_len_youtube(self):
        fb = tp("fb", product={"workflow": "QT", "source_id": "g1", "kind": "fb_ngan", "cha": "dai"})
        for da_dang, so_viec in ((False, 0), (True, 1)):
            with mock.patch.object(lib, "get_item", return_value=fb), mock.patch.object(tang_studio.san_sang, "yeu_cau"), \
                    mock.patch.object(dang, "danh_sach_dich", return_value=self.DICH), mock.patch.object(dang, "co_anh_bia", return_value=True), \
                    mock.patch.object(dang, "video_dai_cua_shorts", return_value={"da_dang": da_dang, "link": None}), \
                    mock.patch.object(dang, "xep_hang", return_value=[{"id": "v"}]) as xep:
                self.assertEqual(len(tang_studio.dang_mot_thanh_pham("fb", self.TAT_CA)), so_viec)
            if so_viec:
                self.assertEqual(xep.call_args[0][1], ["f" * 12])

    def test_make_fb_ngan(self):
        opts = WorkflowOptions(langs=["vi"], fb_ngan=True, fb_ngan_phut=15)
        st, mark = {}, []

        def cat_dau(src, dst, phut, tl):
            Path(dst).write_bytes(b"x" * 2000)
            return {"den": 911.0, "moc": 900.0, "cach": "cho_lang"}
        dai = tp("dai", duration=3600.0, description="Mô tả", hashtags=["phim"], thumb_vi_rel="AutoReup/dai.vi.jpg")
        with mock.patch.object(lib, "get_item", return_value=dai), mock.patch.object(lib, "source_path", return_value=("D:/kho/dai.mp4", "mp4")), \
                mock.patch.object(quy_trinh.cat_shorts, "cat_dau", side_effect=cat_dau), mock.patch.object(lib, "phu_chua_dang", return_value=[{"id": "fb_cu"}]), \
                mock.patch.object(lib, "delete_item") as xoa, mock.patch.object(lib, "add_product", return_value={"id": "fb_moi"}) as them, \
                mock.patch.object(lib, "danh_dau_phu") as dau, mock.patch.object(lib, "_thumb_vi_path", return_value=Path("D:/kho/dai.vi.jpg")), \
                mock.patch.object(quy_trinh, "_chep_anh_vao_thanh_pham") as chep, \
                mock.patch.object(quy_trinh, "_mark", side_effect=lambda *a, **k: mark.append((a, k))):
            quy_trinh._make_fb_ngan("dai", "g1", "Phần 1 - Tên", opts, st)
        xoa.assert_called_once_with("fb_cu")
        self.assertEqual((them.call_args[0][4], them.call_args[1]["thay_ban_cu"]), (911.0, False))
        dau.assert_called_once_with("fb_moi", "fb_ngan", "dai", den_giay=911.0)
        chep.assert_called_once_with(Path("D:/kho/dai.vi.jpg"), "fb_moi")
        self.assertEqual(mark[0][1]["steps_by"]["fbngan"][0]["detail"], "0:00–15:11 (chỗ lặng gần mốc, mốc 15:00), chép luồng không mã hoá lại")
        with mock.patch.object(lib, "get_item", return_value=tp("dai", duration=920.0)), mock.patch.object(quy_trinh.cat_shorts, "cat_dau") as c, \
                mock.patch.object(quy_trinh, "_mark") as m:
            quy_trinh._make_fb_ngan("dai", "g1", "T", opts, {})
        c.assert_not_called()
        self.assertEqual(m.call_args[0][2], "success", "quá ngắn: bỏ qua, Facebook đăng nguyên video")


class BuPhuKhiDaDangTest(unittest.TestCase):
    """Bật `fb_ngan` khi video dài đã lên YouTube (28/11/2026): vẫn cắt bản Facebook; đã lên Facebook thì KHÔNG (đăng trùng)."""
    def ke_hoach(self, products, thieu):
        opts = WorkflowOptions(langs=["vi"], fb_ngan=True)
        with mock.patch.object(quy_trinh, "_buoc_thieu", return_value=thieu), \
                mock.patch.object(lib, "public_item", side_effect=lambda p: {"missing": False}):
            return quy_trinh._ke_hoach_lam_not({"id": "g1"}, products, opts)

    def test_da_len_youtube_chua_len_facebook_thi_cat(self):
        dai = tp("dai", publish={"dang": {"youtube": {"link": "https://youtu.be/A"}}})
        self.assertEqual(self.ke_hoach([dai], ["fbngan"]), "bu_bia")

    def test_da_len_facebook_thi_khong_cat(self):
        dai = tp("dai", publish={"dang": {"youtube": {"link": "x"}, "facebook": {"link": None}}})
        self.assertIsNone(self.ke_hoach([dai], ["fbngan"]))

    def test_da_dang_thi_khong_lam_lai_anh_bia(self):
        dai = tp("dai", publish={"dang": {"youtube": {"link": "x"}}})
        self.assertIsNone(self.ke_hoach([dai], ["newcover"]), "thành phẩm đã đăng: chỉ công đoạn phụ được bù")

    def test_video_goc_cho_ban_facebook_moi_hoan_thanh(self):
        dai = tp("dai", duration=3600.0)
        qt = {"options": {"fb_ngan": True, "fb_ngan_phut": 15, "save_product": True}}
        dich = [{"id": "y" * 12, "nen_tang": "youtube"}, {"id": "f" * 12, "nen_tang": "facebook"}]
        with mock.patch.object(dang, "danh_sach_dich", return_value=dich), mock.patch.object(quy_trinh, "lookup", return_value=qt):
            self.assertTrue(tang_studio.cho_ban_facebook(dai))
            self.assertFalse(tang_studio.cho_ban_facebook(tp("dai", duration=600.0)))
        with mock.patch.object(dang, "danh_sach_dich", return_value=dich), mock.patch.object(quy_trinh, "lookup", return_value={"options": {}}):
            self.assertFalse(tang_studio.cho_ban_facebook(dai))


class KhongCatLaiPhuDaDangTest(unittest.TestCase):
    """Lỗi thật 28/11/2026: đổi tuỳ chọn dựng làm "Dựng video" STALE, cả chuỗi phía sau (Lưu thành phẩm → Shorts / bản Facebook) STALE theo, và lần làm nốt cắt
    LẠI Shorts + bản Facebook của video đã đăng đủ (giống từng byte, suýt đăng trùng). Bản phụ cùng loại đã đăng / Hoàn thành / dọn thì STALE không còn là thiếu."""
    S, P = quy_trinh.quy_trinh_chuan.STALE, quy_trinh.quy_trinh_chuan.PENDING
    OPTS = WorkflowOptions(langs=["vi"], shorts=True, fb_ngan=True)

    def thieu(self, trang_thai, products=None):
        mo_ta = [{"key": k, "state": s} for k, s in trang_thai.items()]
        with mock.patch.object(quy_trinh.quy_trinh_chuan, "describe", return_value=mo_ta), \
                mock.patch.object(quy_trinh, "signature_options", return_value={}):
            return quy_trinh._buoc_thieu({"id": "g1"}, self.OPTS, products)

    def phu(self, ma, kieu, **kw):
        return tp(ma, product={"workflow": "QT", "source_id": "g1", "kind": kieu, "cha": "dai"}, **kw)

    def test_phu_da_dang_chi_stale_thi_khong_tinh_la_thieu(self):
        ds = [tp("dai", publish={"dang": {"youtube": {"link": "x"}}}, completed=True),
              self.phu("s", "shorts", publish={"dang": {"youtube": {"link": "y"}}}), self.phu("f", "fb_ngan", completed=True)]
        trang_thai = {"render": self.S, "product": self.S, "shorts": self.S, "fbngan": self.S}
        self.assertEqual(self.thieu(trang_thai, ds), ["render", "product"])
        self.assertEqual(self.thieu(trang_thai), ["render", "product", "shorts", "fbngan"], "không truyền thành phẩm: như cũ")

    def test_bam_lam_lai_buoc_phu_van_cat_moi(self):
        ds = [self.phu("s", "shorts", publish={"dang": {"youtube": {"link": "y"}}})]
        self.assertEqual(self.thieu({"shorts": self.P}, ds), ["shorts"], "PENDING = người dùng bấm Làm lại: vẫn cắt")

    def test_ban_phu_chua_dang_hoac_chua_co_thi_van_cat(self):
        self.assertEqual(self.thieu({"shorts": self.S}, [self.phu("s", "shorts")]), ["shorts"], "bản chưa đăng: cắt lại để thay")
        self.assertEqual(self.thieu({"fbngan": self.S}, [self.phu("s", "shorts", completed=True)]), ["fbngan"], "đã đăng Shorts không chặn bản Facebook")

    def test_lam_not_khong_cat_lai_cum_da_dang_du(self):
        ds = [tp("dai", publish={"dang": {"youtube": {"link": "x"}}}, completed=True),
              self.phu("s", "shorts", completed=True), self.phu("f", "fb_ngan", completed=True)]
        mo_ta = [{"key": k, "state": self.S} for k in ("render", "edit", "product", "shorts", "fbngan")]
        with mock.patch.object(quy_trinh.quy_trinh_chuan, "describe", return_value=mo_ta), \
                mock.patch.object(quy_trinh, "signature_options", return_value={}), \
                mock.patch.object(lib, "public_item", side_effect=lambda p: {"missing": False}):
            self.assertIsNone(quy_trinh._ke_hoach_lam_not({"id": "g1"}, ds, self.OPTS))
            self.assertEqual(quy_trinh._ke_hoach_lam_not({"id": "g1"}, ds[:1], self.OPTS), "bu_bia", "chưa có bản phụ nào: vẫn cắt bù")
            with mock.patch.object(quy_trinh, "_make_shorts") as cat_s, mock.patch.object(quy_trinh, "_make_fb_ngan") as cat_f, \
                    mock.patch.object(lib, "bu_buoc_tang"), mock.patch.object(lib, "bu_buoc_xoa"):
                quy_trinh._bu_bia({"id": "g1"}, ds[:1], self.OPTS, {}, chi_phu=True, products=ds)
            cat_s.assert_not_called()
            cat_f.assert_not_called()


class BuPhuNgoaiGioiHanTest(unittest.TestCase):
    def test_chi_bu_phu_va_thu_tu(self):
        opts = WorkflowOptions(langs=["vi"], fb_ngan=True, shorts=True)
        da_dang = tp("a", publish={"dang": {"youtube": {"link": "x"}}})
        chua_dang = tp("b")
        loi_chua_len = tp("c", publish={"status": "error", "dang": {}})
        with mock.patch.object(lib, "public_item", side_effect=lambda p: {"missing": False}):
            with mock.patch.object(quy_trinh, "_buoc_thieu", return_value=["shorts", "fbngan"]):
                self.assertTrue(quy_trinh._chi_bu_phu({"id": "g"}, [da_dang], opts))
                self.assertTrue(quy_trinh._chi_bu_phu({"id": "g"}, [chua_dang], opts))
            with mock.patch.object(quy_trinh, "_buoc_thieu", return_value=["newcover", "fbngan"]):
                self.assertFalse(quy_trinh._chi_bu_phu({"id": "g"}, [chua_dang], opts), "còn ảnh bìa: là làm nốt thường, tính giới hạn")
        self.assertEqual((quy_trinh._da_dang_dau_do([da_dang]), quy_trinh._da_dang_dau_do([loi_chua_len])), (1, 0),
                         "video chưa lên nơi nào (kể cả dấu lỗi) được cắt trước")


class TieuDeShortsTest(unittest.TestCase):
    """Tiêu đề riêng cho Shorts (28/11/2026, cách A): AI viết câu gây tò mò về ĐÚNG đoạn được cắt + nhãn phần; AI lỗi thì công thức dự phòng."""
    CUES = ("zh", [[1800.0, 4.0, "原文一"], [1805.0, 5.0, "原文二"], [1900.0, 3.0, "原文三"]])
    TEN = "Toàn Dân Đối Đầu Trò Chơi Kinh Dị, Cao Thủ Đại Hạ Dùng Dị Đàm Trấn Áp Chư Quốc (Phần 2)"
    TEN_CU = "Phần 2 - Toàn Dân Đối Đầu Trò Chơi Kinh Dị, Cao Thủ Đại Hạ Dùng Dị Đàm Trấn Áp Chư Quốc"          # kiểu 20/11–08/12/2026

    def setUp(self):
        for p in (mock.patch.object(lib, "get_cues", return_value=self.CUES), mock.patch.object(lib, "get_item", return_value={"id": "g1"}),
                  mock.patch.object(lib, "_read_translations", return_value={"vi": {"texts": ["Câu một", "Câu hai", "Câu ba"]}})):
            p.start()
            self.addCleanup(p.stop)

    def test_loi_thoai_dung_doan(self):
        self.assertEqual(quy_trinh._loi_thoai_doan("g1", 1802.0, 50.0), ["Câu một", "Câu hai"], "bản dịch tiếng Việt, chỉ dòng chồng lên đoạn cắt")

    def test_ai_viet_roi_noi_nhan_phan(self):
        from backend.ai.services import dich
        with mock.patch.object(dich, "viet_tieu_de_shorts", return_value="Cao thủ ra tay, cả thế giới câm lặng") as viet:
            ten, cach = quy_trinh._tieu_de_shorts(self.TEN, "g1", 1802.0, 50.0)
            ten_cu = quy_trinh._tieu_de_shorts(self.TEN_CU, "g1", 1802.0, 50.0)
        self.assertEqual((ten, cach), ("Cao thủ ra tay, cả thế giới câm lặng (Phần 2)", "ai"))       # nhãn ở CUỐI như video dài (08/12/2026)
        self.assertEqual(ten_cu, (ten, cach), "tên video dài kiểu cũ cũng ra nhãn ở cuối")
        self.assertEqual(viet.call_args[0], ("Toàn Dân Đối Đầu Trò Chơi Kinh Dị, Cao Thủ Đại Hạ Dùng Dị Đàm Trấn Áp Chư Quốc", ["Câu một", "Câu hai"]))

    def test_ai_loi_thi_du_phong(self):
        from backend.ai.services import dich
        with mock.patch.object(dich, "viet_tieu_de_shorts", side_effect=RuntimeError("hết lượt")):
            self.assertEqual(quy_trinh._tieu_de_shorts(self.TEN, "g1", 1802.0, 50.0), ("Toàn Dân Đối Đầu Trò Chơi Kinh Dị (trích Phần 2)", "du_phong"))
            self.assertEqual(quy_trinh._tieu_de_shorts("【第1-4季】Cáp treo sinh tồn, lên cấp (Phần 1 - 2/2)", "g1", 1802.0, 50.0),
                             ("Cáp treo sinh tồn (trích Phần 1 - 2/2)", "du_phong"), "bỏ nhãn ngoặc 【】 của người đăng")
        self.assertEqual(quy_trinh._tieu_de_shorts("Bỏ 167 tệ đi ăn một bữa ở Thành Đô", "g1", 0.0, 10.0),
                         ("Bỏ 167 tệ đi ăn một bữa ở Thành Đô (trích đoạn)", "du_phong"), "không có lời thoại trong đoạn: khỏi hỏi AI")


class LamLaiBuocPhuTest(unittest.TestCase):
    def test_lam_lai_shorts_khi_video_dai_da_dang(self):
        dai = tp("dai", publish={"dang": {"youtube": {"link": "x"}}}, completed=True)
        with mock.patch.object(lib, "get_item", return_value={"id": "g1", "flow": {"status": "done"}}), \
                mock.patch.object(quy_trinh, "_product_map", return_value={"g1": [dai]}), mock.patch.object(lib, "public_item", side_effect=lambda p: {"missing": False}), \
                mock.patch.object(quy_trinh, "_nang_chu_ky_cua_muc"), mock.patch.object(quy_trinh.quy_trinh_chuan, "invalidate", return_value=["shorts"]) as inv, \
                mock.patch.object(lib, "bu_buoc_xoa"), mock.patch.object(lib, "set_flow") as flow:
            kq = quy_trinh.lam_lai_tu_buoc("g1", "shorts")
        self.assertEqual(kq, {"dropped": ["shorts"], "tai_cho": True})
        inv.assert_called_once_with("g1", "shorts")
        flow.assert_not_called()                                      # không đặt video về "chưa xử lý": chỉ cắt lại tại chỗ


class LamLaiBuocPhuKhongConVideoDaiTest(unittest.TestCase):
    def test_khong_con_video_dai_thi_409_va_khong_dat_lai_video(self):
        """Lỗi thật 28/11/2026: bấm làm lại Shorts của video đã dọn khỏi Kho thì rơi xuống nhánh chung, dấu quy trình của video gốc bị xoá."""
        from fastapi import HTTPException
        with mock.patch.object(lib, "get_item", return_value={"id": "g1", "flow": None, "archived": True}), \
                mock.patch.object(quy_trinh, "_product_map", return_value={}), mock.patch.object(quy_trinh, "_nang_chu_ky_cua_muc"), \
                mock.patch.object(quy_trinh.quy_trinh_chuan, "invalidate") as inv, mock.patch.object(lib, "set_flow") as flow:
            with self.assertRaises(HTTPException) as cm:
                quy_trinh.lam_lai_tu_buoc("g1", "fbngan")
        self.assertEqual(cm.exception.status_code, 409)
        inv.assert_not_called()
        flow.assert_not_called()
