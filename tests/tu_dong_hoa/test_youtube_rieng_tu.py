"""Chọn Riêng tư / Công khai khi đăng YouTube (12/12/2026, người dùng: "youtube có chọn Riêng tư và công khai, còn facebook là mặc định công khai không
cần sửa"). Điều quan trọng nhất: đã chọn Riêng tư thì KHÔNG đường nào làm video lên công khai (chọn hụt nút, đăng lại, đăng qua việc lịch cũ).

Không mở trình duyệt, không gọi mạng: cửa sổ giả, Kho tạm."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.kho_video.services import kho as lib
from backend.tang.services import tang_studio
from backend.tu_dong_hoa.services import binh_luan_fb as bl
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from backend.tu_dong_hoa.services import kiem_bai_dang as kbd
from backend.tu_dong_hoa.services import luot_xem as lx
from backend.tu_dong_hoa.services import suc_khoe_bai as skb
from tests.tu_dong_hoa.test_dang_trinh_duyet import LINK, CuaSoGia

YT = {"id": "yt0000000001", "nen_tang": "youtube", "ten": "Kênh", "url": LINK}
FB = {"id": "fb0000000001", "nen_tang": "facebook", "ten": "Page", "url": LINK, "loai": "page"}
TT = {"id": "tt0000000001", "nen_tang": "tiktok", "ten": "@tk", "url": LINK}
DICH = {d["id"]: d for d in (YT, FB, TT)}
NUT_RIENG_TU = "tp-yt-paper-radio-button[name='PRIVATE']"


class ChonTrenTrangTest(unittest.TestCase):
    """Bước chọn chế độ hiển thị trên YouTube Studio."""

    def setUp(self):
        for p in (mock.patch.object(dang, "YT_CHO_THONG_BAO", 0), mock.patch.object(dang, "YT_CHO_RIENG_TU", 0), mock.patch.object(dang.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)

    def dang_len(self, cs, hien_thi, chay_thu=False):
        buoc = []
        link = dang._dang_youtube(cs, YT, Path("v.mp4"), "T", "M", hien_thi, buoc.append, chay_thu)
        return link, buoc, [o[1] for o in cs.nhat_ky if o[0] == "bam"]

    def test_chon_rieng_tu_roi_moi_bam_dang(self):
        link, buoc, bam = self.dang_len(CuaSoGia(), "PRIVATE")
        self.assertEqual(link, "https://youtu.be/abc123")
        self.assertEqual(bam[-2:], [NUT_RIENG_TU, "#done-button"])
        self.assertNotIn("tp-yt-paper-radio-button[name='PUBLIC']", bam)
        self.assertIn("Đã chọn chế độ hiển thị: Riêng tư.", buoc)

    def test_youtube_khong_ghi_nhan_rieng_tu_thi_dung_khong_bam_dang(self):
        class ChonHut(CuaSoGia):
            def js(self, bieu_thuc, timeout=20):
                return False if "aria-checked" in bieu_thuc and "PRIVATE" in bieu_thuc else super().js(bieu_thuc, timeout)

        cs = ChonHut()
        with self.assertRaises(dang.DangLoi) as cm:
            self.dang_len(cs, "PRIVATE")
        self.assertIn("KHÔNG bấm Đăng", str(cm.exception))
        self.assertNotIn(("bam", "#done-button"), cs.nhat_ky, "chọn hụt mà vẫn bấm thì video lên theo chế độ mặc định của kênh (có thể công khai)")

    def test_cong_khai_khong_doi_cach_lam(self):
        _, buoc, bam = self.dang_len(CuaSoGia(), "PUBLIC")
        self.assertEqual(bam[-2:], ["tp-yt-paper-radio-button[name='PUBLIC']", "#done-button"])
        self.assertFalse([b for b in buoc if "Riêng tư" in b])


class HangDangTest(unittest.TestCase):
    """xep_hang / _chay_viec / dấu `publish` trên Kho tạm."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        goc = Path(tmp.name)
        (goc / "kho").mkdir()
        tep = goc / "m1.mp4"
        tep.write_bytes(b"x")
        for p in (
            mock.patch.object(lib, "LIBRARY_DIR", goc / "kho"),
            mock.patch.object(lib, "INDEX_FILE", goc / "kho" / "index.json"),
            mock.patch.object(lib, "_index_cache", None),
            mock.patch.object(lib, "LIBRARY_ENABLED", True),
            mock.patch.object(lib, "source_path", side_effect=lambda i, t=None: (str(tep), "mp4")),
            mock.patch.object(dang, "_tim_dich", side_effect=lambda i: DICH[i]),
            mock.patch.object(dang, "_can_dang_nhap"),
            mock.patch.object(dang, "_bat_luong_nen"),
            mock.patch.object(dang, "_CuaSo"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.don_hang_doi)
        self.don_hang_doi()
        # hashtags rỗng: bộ đăng không gợi ý bù (không gọi AI thật)
        lib._save_index([{"id": "m1", "key": "k:m1", "url": "", "rel": "A/m1.mp4", "ext": "mp4", "title": "Video", "hashtags": [], "added_at": "2026-10-01T00:00:00"}])

    @staticmethod
    def don_hang_doi():
        dang._viec.clear()
        while not dang._hang.empty():
            dang._hang.get_nowait()

    def pub(self):
        return lib.public_item(lib.get_item("m1"))["publish"]

    def chay_het(self, loi=None):
        """Chạy mọi việc đang chờ với hàm đăng giả. Trả {nền tảng: chế độ hiển thị đã truyền cho hàm đăng}."""
        ra = {}

        def gia(nt):
            def f(cs, dich, tep, tieu_de, mo_ta, hien_thi, buoc, *a, **kw):
                ra[nt] = hien_thi
                if loi:
                    raise dang.DangLoi(loi)
                return f"https://example.invalid/{nt}" if nt != "youtube" else "https://youtu.be/AAAAAAAAAAA"
            return f

        with mock.patch.dict(dang._DANG, {nt: gia(nt) for nt in ("youtube", "facebook", "tiktok")}):
            while not dang._hang.empty():
                dang._chay_viec(dang._hang.get_nowait())
        return ra

    def test_chi_youtube_rieng_tu_facebook_tiktok_van_cong_khai(self):
        viec = dang.xep_hang("m1", list(DICH), yt_hien_thi="rieng_tu")
        self.assertEqual(len(viec), 3)
        self.assertEqual(self.chay_het(), {"tiktok": "PUBLIC", "youtube": "PRIVATE", "facebook": "PUBLIC"})
        d = self.pub()["dang"]
        self.assertEqual(d["youtube"]["hien_thi"], "rieng_tu")
        self.assertNotIn("hien_thi", d["facebook"])
        self.assertNotIn("hien_thi", d["tiktok"])
        yt = next(v for v in dang._viec if v["nen_tang"] == "youtube")
        self.assertEqual((yt["trang_thai"], yt["buoc"]), ("done", "Đã đăng (Riêng tư)"))

    def test_mac_dinh_cong_khai_khong_ghi_dau_rieng_tu(self):
        dang.xep_hang("m1", [YT["id"]])
        self.assertEqual(self.chay_het(), {"youtube": "PUBLIC"})
        self.assertNotIn("hien_thi", self.pub()["dang"]["youtube"])

    def test_dang_lai_sau_loi_khong_lang_le_thanh_cong_khai(self):
        dang.xep_hang("m1", [YT["id"]], yt_hien_thi="rieng_tu")
        self.assertEqual(self.chay_het(loi="mạng lỗi"), {"youtube": "PRIVATE"})
        self.assertEqual((self.pub()["status"], self.pub()["yt_hien_thi"]), ("error", "rieng_tu"))
        dang.xep_hang("m1", [YT["id"]])                       # «Đăng lại» / tự thử lại không gửi chế độ
        self.assertEqual(self.chay_het(), {"youtube": "PRIVATE"})
        self.assertEqual(self.pub()["dang"]["youtube"]["hien_thi"], "rieng_tu")

    def test_chon_lai_cong_khai_thi_theo_lua_chon_moi(self):
        dang.xep_hang("m1", [YT["id"]], yt_hien_thi="rieng_tu")
        self.chay_het()
        dang.xep_hang("m1", [YT["id"]], force=True, yt_hien_thi="cong_khai")
        self.assertEqual(self.chay_het(), {"youtube": "PUBLIC"})
        self.assertNotIn("hien_thi", self.pub()["dang"]["youtube"])

    def test_dau_rieng_tu_giu_khi_nen_tang_khac_xong_va_khi_them_link(self):
        dang.xep_hang("m1", [YT["id"], FB["id"]], yt_hien_thi="rieng_tu")
        self.chay_het()
        dang._ghi_dau("m1", ["facebook"], FB["id"], "facebook", link="https://www.facebook.com/x/videos/2")
        dang._ghi_dau("m1", ["youtube"], YT["id"], "youtube", link="https://youtu.be/BBBBBBBBBBB")      # «Thêm link»: không truyền chế độ
        self.assertEqual(self.pub()["dang"]["youtube"], {"link": "https://youtu.be/BBBBBBBBBBB", "hien_thi": "rieng_tu"})

    def test_doi_sang_cong_khai_tren_youtube_thi_bo_dau(self):
        dang.xep_hang("m1", [YT["id"], FB["id"]], yt_hien_thi="rieng_tu")
        self.chay_het()
        truoc = self.pub()
        dang.yt_da_cong_khai("m1")
        sau = self.pub()
        self.assertEqual(sau["dang"]["youtube"], {"link": "https://youtu.be/AAAAAAAAAAA"})
        self.assertEqual((sau["status"], sau["muc_tieu"], sau["dang"]["facebook"]), (truoc["status"], truoc["muc_tieu"], truoc["dang"]["facebook"]))
        dang.yt_da_cong_khai("khong-co")                      # mục đã bị dọn: không ném lỗi

    def test_chay_thu_khong_ghi_lua_chon_vao_kho(self):
        dang.xep_hang("m1", [YT["id"]], chay_thu=True, yt_hien_thi="rieng_tu")
        self.assertEqual(self.chay_het(), {"youtube": "PRIVATE"})
        self.assertIsNone(self.pub())

    def test_gia_tri_la_bi_bo(self):
        lib.set_publish("m1", {"status": "published", "via": "browser", "yt_hien_thi": "PRIVATE", "dang": {"youtube": {"link": None, "hien_thi": "an"}}})
        self.assertIsNone(self.pub()["yt_hien_thi"])
        self.assertNotIn("hien_thi", self.pub()["dang"]["youtube"])


class ViecLichTest(unittest.TestCase):
    """Lựa chọn của việc lịch và của trang Reels tới được bộ đăng."""

    def chay(self, **kw):
        muc = {"id": "p1", "product": {"workflow": "QT", "source_id": "g1"}}
        with mock.patch.object(lib, "get_item", return_value=muc), mock.patch.object(tang_studio.san_sang, "yeu_cau"), \
                mock.patch.object(dang, "danh_sach_dich", return_value=list(DICH.values())), mock.patch.object(dang, "co_anh_bia", return_value=False), \
                mock.patch.object(lib, "require_library"), mock.patch.object(dang, "xep_hang", return_value=[{"id": "v"}]) as xep:
            tang_studio.dang_tay(["p1"], [YT["id"]], **kw)
        return xep.call_args.kwargs

    def test_truyen_che_do(self):
        self.assertEqual(self.chay(yt_hien_thi="rieng_tu")["yt_hien_thi"], "rieng_tu")

    def test_viec_cu_khong_co_tham_so_thi_khong_truyen(self):
        self.assertNotIn("yt_hien_thi", self.chay(), "để xep_hang giữ chế độ đã chọn lần trước của video")


class SauKhiDangTest(unittest.TestCase):
    """Bài Riêng tư là ĐÚNG ý người dùng: kiểm bài, bình luận, đo lượt xem không coi nó là lỗi."""

    def test_kiem_bai(self):
        self.assertEqual(kbd.ket_luan_youtube(401, True)[0], kbd.CO)
        self.assertEqual(kbd.ket_luan_youtube(403, True)[0], kbd.CO)
        self.assertEqual(kbd.ket_luan_youtube(404, True)[0], kbd.KHONG_THAY, "video đã bị xoá thì vẫn là thiếu bài")
        self.assertEqual(kbd.ket_luan_youtube(401)[0], kbd.CHUA_CONG_KHAI, "bài chọn Công khai mà không xem được thì vẫn báo")

    def test_kiem_ca_luot_va_tu_bo_dau_khi_da_cong_khai(self):
        muc = {"id": "p1", "title": "Tên", "product": {"source_id": "g1", "workflow": "QT"}, "completed": True,
               "publish": {"status": "published", "via": "browser", "targets": ["youtube"], "muc_tieu": {"youtube": YT["id"]},
                           "dang": {"youtube": {"link": "https://youtu.be/Ds7pUa_75ac", "hien_thi": "rieng_tu"}}}}
        for ma_http, doi in ((401, 0), (200, 1)):
            with self.subTest(ma_http=ma_http), mock.patch.object(kbd.dang, "danh_sach_dich", return_value=[YT]), mock.patch.object(kbd, "_viec_dang_bat", return_value=[]), \
                    mock.patch.object(kbd, "_luu"), mock.patch.object(kbd, "_oembed_youtube", return_value=ma_http), \
                    mock.patch.object(kbd.dang, "yt_da_cong_khai") as bo_dau:
                kq = kbd.kiem([muc])["p1"]
                self.assertTrue(kq["du"], kq)
                self.assertEqual(bo_dau.call_count, doi)

    def test_khong_binh_luan_link_rieng_tu_len_facebook(self):
        muc = {"id": "p1", "title": "Tên", "product": {"workflow": "QT"},
               "publish": {"muc_tieu": {"facebook": FB["id"]}, "dang": {"facebook": {"link": None}, "youtube": {"link": "https://youtu.be/AAAAAAAAAAA", "hien_thi": "rieng_tu"}}}}
        x = {"trang_thai": "cho", "thay_luc": 0.0}
        with mock.patch.object(dang, "danh_sach_dich", return_value=[FB]), mock.patch.object(bl, "_tuy_chon", return_value={}), \
                mock.patch.object(bl, "_tim_ma_bai") as tim, mock.patch.object(bl, "binh_luan_tren_trang") as goi:
            bl._xu_ly(muc, x, 1000.0)
        tim.assert_not_called()
        goi.assert_not_called()
        self.assertEqual(x["trang_thai"], "bo_qua")
        self.assertIn("Riêng tư", x["loi"])

    def test_ban_rut_gon_theo_video_dai(self):
        with mock.patch.object(dang, "video_dai_cua_shorts", return_value={"da_dang": True, "link": "https://youtu.be/A", "rieng_tu": True}):
            self.assertTrue(bl.youtube_rieng_tu({"product": {"cha": "dai"}}))
        with mock.patch.object(dang, "video_dai_cua_shorts", return_value={"da_dang": True, "link": "https://youtu.be/A"}):
            self.assertFalse(bl.youtube_rieng_tu({"product": {"cha": "dai"}}))

    def test_video_dai_rieng_tu_nhan_tu_kho_va_tu_so_bai(self):
        shorts = {"product": {"kind": "shorts", "cha": "dai"}}
        with mock.patch.object(lib, "get_item", return_value={"publish": {"dang": {"youtube": {"link": "https://youtu.be/X", "hien_thi": "rieng_tu"}}}}):
            self.assertTrue(dang.video_dai_cua_shorts(shorts)["rieng_tu"])
        with mock.patch.object(lib, "get_item", return_value=None), \
                mock.patch.object(lx, "_doc", return_value={"bai": {"dai": {"nen_tang": {"youtube": {"link": "https://youtu.be/X", "rieng_tu": True}}}}}):
            self.assertTrue(dang.video_dai_cua_shorts(shorts)["rieng_tu"])

    def test_khong_do_luot_xem_bai_rieng_tu(self):
        def tp(hien_thi):
            return {"id": "p1", "title": "T", "product": {"workflow": "QT"},
                    "publish": {"status": "published", "via": "browser", "muc_tieu": {"youtube": YT["id"]},
                                "dang": {"youtube": {"link": "https://youtu.be/AAAAAAAAAAA", **({"hien_thi": hien_thi} if hien_thi else {})}}}}
        st = {}
        lx.ghi_so(st, [tp("rieng_tu")], 1000.0)
        self.assertTrue(st["bai"]["p1"]["nen_tang"]["youtube"]["rieng_tu"])
        with mock.patch.object(lx, "_xem_youtube") as xem:
            lx._do_youtube(st, 1000.0, {})
        xem.assert_not_called()
        lx.ghi_so(st, [tp(None)], 2000.0)                     # đã đổi sang công khai: đo lại bình thường
        self.assertNotIn("rieng_tu", st["bai"]["p1"]["nen_tang"]["youtube"])

    def test_suc_khoe_bai_khong_bao_chua_cong_khai(self):
        ten = ["Phần 1 - Tên video rất dài để khớp tiêu đề"]
        kenh = lambda thong_bao: [{"ten": "Kênh", "hang": [{"tieu_de": ten[0], "thong_bao": thong_bao, "che_do": "Riêng tư", "xem": 0}]}]
        self.assertEqual(len(skb.tong_hop(kenh(""), ten)["han_che"]), 1, "bài chọn Công khai mà YouTube ghi Riêng tư thì vẫn báo")
        self.assertEqual(skb.tong_hop(kenh(""), ten, ten)["han_che"], [])
        self.assertEqual(len(skb.tong_hop(kenh("Bản quyền"), ten, ten)["han_che"]), 1, "hạn chế thật thì vẫn báo")


if __name__ == "__main__":
    unittest.main()
