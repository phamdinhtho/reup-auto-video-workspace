"""Kiểm bài đã đăng THẬT trên nền tảng trước khi dọn video Hoàn thành (`tu_dong_hoa/services/kiem_bai_dang.py`, 27/11/2026).

Không mở trình duyệt, không gọi mạng: các hàm đọc nền tảng (`_doc_tiktok`, `_doc_bang`, `_oembed_youtube`) và danh sách nơi đăng / việc đăng được giả lập.
Dữ liệu mẫu theo đúng cấu trúc đã dò thật 27/11/2026."""

import threading
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.services import kiem_bai_dang as kbd

DICH = {
    "yt1": {"id": "yt1", "nen_tang": "youtube", "ten": "Thơ Phạm Review", "url": "https://studio.youtube.com/channel/UCxxxxxxxxxxxxxxxxxxxxxx"},
    "tt1": {"id": "tt1", "nen_tang": "tiktok", "ten": "AI short film", "url": "https://www.tiktok.com/@ai.short.film88"},
    "fbp": {"id": "fbp", "nen_tang": "facebook", "loai": "page", "ten": "Cậu Vàng Review",
            "url": "https://business.facebook.com/latest/reels_composer?asset_id=662001610325359"},
    "fbc": {"id": "fbc", "nen_tang": "facebook", "loai": "ca_nhan", "ten": "Ăn Gì Hôm Nay", "url": "https://www.facebook.com/reels/create"},
}
TIEU_DE = "Cô Em Xinh Đẹp Nhận Việc Làm Theo Ngày, Ai Ngờ Đòi Đủ Thứ Trên Đời"


def bai_tt(desc, status=102, visibility=1, in_review=False, item_id="7712438907912064263"):
    return {"item_id": item_id, "desc": desc, "status": status, "visibility": visibility, "in_review": in_review}


def tp(ma="p1", tieu_de=TIEU_DE, muc_tieu=None, dang=None, workflow="QT A", kind=None, nguon=None, duration=None):
    pub = {"status": "published", "via": "browser", "targets": list((muc_tieu or {}).keys()), "muc_tieu": muc_tieu or {}, "dang": dang or {}}
    sp = {"source_id": nguon or "s" + ma, "workflow": workflow, **({"kind": kind} if kind else {})}
    return {"id": ma, "title": tieu_de, "product": sp, "publish": pub, "completed": True, **({"duration": duration} if duration else {})}


def luat_dang_that(fb_ngan=True):
    """Dùng LUẬT THẬT của bộ đăng (`tang_studio.loc_noi_dang`), chỉ giả lập danh sách nơi đăng và tuỳ chọn của quy trình "QT A"."""
    from backend.tu_dong_hoa.services import quy_trinh
    qt = {"id": "q1", "name": "QT A", "options": {"fb_ngan": fb_ngan, "fb_ngan_phut": 15, "save_product": True}}
    return [mock.patch.object(kbd.dang, "danh_sach_dich", return_value=list(DICH.values())),
            mock.patch.object(quy_trinh, "lookup", side_effect=lambda wf_id=None, name=None: qt if name == "QT A" else None)]


class SoKhopTest(unittest.TestCase):
    def test_chuan_bo_dau_cau_va_xuong_dong(self):
        self.assertEqual(kbd.chuan("Phần 2 - Cả Cảng Biển,\n\nXuyên Không!"), "phần 2 cả cảng biển xuyên không")

    def test_khoa_khop_chu_cua_bai_bat_dau_bang_tieu_de(self):
        """Bộ đăng ghép chữ của bài = tiêu đề + xuống dòng + mô tả + hashtag."""
        khoa = kbd.khoa_tieu_de(TIEU_DE)
        dong = ["Bản xem trước / Lượt xem", "06:01 / " + TIEU_DE + "\n\nMột nhóm cô em xinh đẹp nhận lời làm thuê... #haihuoc"]
        self.assertTrue(kbd.khop_dong(dong, khoa))
        self.assertFalse(kbd.khop_dong(["Phần 3 - Cả Cảng Biển Xuyên Không"], khoa))
        self.assertFalse(kbd.khop_dong(dong, ""), "khoá rỗng không bao giờ khớp")

    def test_cac_phan_cua_mot_series_khong_khop_nham(self):
        p2 = kbd.khoa_tieu_de("Phần 2 - Cả Cảng Biển Xuyên Không Vào Thế Giới Đại Tần, Hơn 2000 Người Tìm Đường Sống")
        self.assertFalse(kbd.khop_dong(["Phần 3 - Cả Cảng Biển Xuyên Không Vào Thế Giới Đại Tần, Hơn 2000 Người Tìm Đường Sống Ba vạn cân muối"], p2))

    def test_tiktok_chi_status_102_visibility_1_khong_xet_duyet_moi_la_da_len(self):
        khoa = kbd.khoa_tieu_de(TIEU_DE)
        kq, _, ma = kbd.ket_luan_tiktok([bai_tt(TIEU_DE + " Một nhóm...")], khoa)
        self.assertEqual((kq, ma), (kbd.CO, "7712438907912064263"))
        self.assertEqual(kbd.ket_luan_tiktok([bai_tt(TIEU_DE, in_review=True)], khoa)[0], kbd.CHUA_CONG_KHAI)
        self.assertEqual(kbd.ket_luan_tiktok([bai_tt(TIEU_DE, visibility=2)], khoa)[0], kbd.CHUA_CONG_KHAI)
        self.assertEqual(kbd.ket_luan_tiktok([bai_tt(TIEU_DE, status=144)], khoa)[0], kbd.CHUA_CONG_KHAI, "trạng thái lạ: không coi là đã lên")
        self.assertEqual(kbd.ket_luan_tiktok([bai_tt("Bài khác hẳn")], khoa)[0], kbd.KHONG_THAY)

    def test_tiktok_dang_lai_chi_can_mot_bai_da_len(self):
        ds = [bai_tt(TIEU_DE, in_review=True, item_id="1"), bai_tt(TIEU_DE, item_id="2")]
        self.assertEqual(kbd.ket_luan_tiktok(ds, kbd.khoa_tieu_de(TIEU_DE))[::2], (kbd.CO, "2"))

    def test_youtube_theo_ma_oembed(self):
        self.assertEqual(kbd.ket_luan_youtube(200)[0], kbd.CO)
        self.assertEqual(kbd.ket_luan_youtube(401)[0], kbd.CHUA_CONG_KHAI)
        self.assertEqual(kbd.ket_luan_youtube(404)[0], kbd.KHONG_THAY)
        self.assertEqual(kbd.ket_luan_youtube(None)[0], kbd.KHONG_KIEM)
        self.assertEqual(kbd.ket_luan_youtube(500)[0], kbd.KHONG_KIEM)

    def test_ma_youtube(self):
        self.assertEqual(kbd.ma_youtube("https://youtu.be/Ds7pUa_75ac"), "Ds7pUa_75ac")
        self.assertEqual(kbd.ma_youtube("https://www.youtube.com/watch?v=Ds7pUa_75ac&t=3"), "Ds7pUa_75ac")
        self.assertEqual(kbd.ma_youtube("https://www.youtube.com/shorts/Ds7pUa_75ac"), "Ds7pUa_75ac")
        for sai in (None, "", "https://evil.example/Ds7pUa_75ac", "https://youtu.be/ngan", "https://youtu.be/../../x"):
            self.assertIsNone(kbd.ma_youtube(sai), sai)


class NenTangCanTest(unittest.TestCase):
    def test_noi_da_nham_toi_cong_noi_cua_viec_dang_dang_bat_cho_quy_trinh(self):
        viec = [{"tham_so": {"quy_trinh": "QT A", "dich_ids": ["tt1", "fbp"]}},
                {"tham_so": {"quy_trinh": "QT khác", "dich_ids": ["fbc"]}},       # quy trình khác: bỏ qua
                {"tham_so": {"dich_ids": ["yt1"]}}]                                  # không giới hạn quy trình: áp cho mọi thành phẩm
        can = kbd.nen_tang_can(tp(muc_tieu={"youtube": "yt1"}), viec, DICH)
        self.assertEqual(can, {"youtube": "yt1", "tiktok": "tt1", "facebook": "fbp"})

    def test_noi_da_dang_giu_nguyen_khong_bi_viec_dang_ghi_de(self):
        viec = [{"tham_so": {"quy_trinh": "QT A", "dich_ids": ["fbp"]}}]
        self.assertEqual(kbd.nen_tang_can(tp(muc_tieu={"facebook": "fbc"}), viec, DICH), {"facebook": "fbc"})


class TheoLoaiBanTest(unittest.TestCase):
    """Lỗi thật 06/12/2026: việc đăng của quy trình nhắm YouTube + TikTok + Facebook nên bản Shorts bị đòi bài trên Facebook / TikTok, bản Facebook rút
    gọn bị đòi bài trên YouTube ("AutoReup chưa ghi nhận đã đăng lên YouTube"), video dài bị đòi bài trên Facebook dù Facebook nhận bản rút gọn: cụm
    không bao giờ "đủ", Kho báo "Thiếu" sai và việc dọn không dọn. Nơi cần kiểm phải theo CÙNG luật với bộ đăng."""

    VIEC = [{"tham_so": {"quy_trinh": "QT A", "dich_ids": ["yt1", "tt1", "fbp"]}}]

    def setUp(self):
        self.p = luat_dang_that()
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in reversed(self.p):
            x.stop()

    def can(self, muc):
        return kbd.nen_tang_can(muc, self.VIEC, DICH, loc=kbd._loc_noi_dang)

    def test_ban_shorts_chi_can_youtube(self):
        self.assertEqual(self.can(tp(kind="shorts", muc_tieu={"youtube": "yt1"}, duration=50)), {"youtube": "yt1"})

    def test_ban_facebook_rut_gon_chi_can_facebook(self):
        self.assertEqual(self.can(tp(kind="fb_ngan", muc_tieu={"facebook": "fbp"}, duration=896)), {"facebook": "fbp"})

    def test_video_dai_nhuong_facebook_cho_ban_rut_gon(self):
        dai = tp(muc_tieu={"youtube": "yt1"}, duration=4828)
        self.assertEqual(self.can(dai), {"youtube": "yt1", "tiktok": "tt1"})
        self.assertEqual(kbd.nen_tang_nhuong(dai, self.VIEC, DICH, kbd._loc_noi_dang), {"facebook": "fbp"})

    def test_video_dai_ngan_hon_moc_cat_van_dang_facebook(self):
        """Không đủ dài để cắt bản rút gọn thì bộ đăng đăng nguyên video lên Facebook: vẫn phải kiểm Facebook ở chính nó."""
        self.assertIn("facebook", self.can(tp(muc_tieu={"youtube": "yt1"}, duration=600)))

    def test_noi_lan_dang_da_nham_toi_van_kiem(self):
        """Video dài đã thật sự đăng Facebook (trước khi quy trình bật bản rút gọn): dấu `publish` vẫn được kiểm."""
        self.assertEqual(self.can(tp(muc_tieu={"youtube": "yt1", "facebook": "fbp"}, duration=1822))["facebook"], "fbp")

    def test_khong_doc_duoc_luat_thi_doi_du_noi(self):
        """Lỗi khi lọc: giữ nguyên danh sách (đòi thừa chỉ làm việc dọn giữ video lại, không bao giờ dọn nhầm)."""
        with mock.patch("backend.tang.services.tang_studio.loc_noi_dang", side_effect=RuntimeError("hỏng")):
            self.assertEqual(set(self.can(tp(kind="shorts", muc_tieu={"youtube": "yt1"}))), {"youtube", "tiktok", "facebook"})


class KiemCumTest(unittest.TestCase):
    """Cả cụm video dài + Shorts + bản Facebook qua `kiem`, với luật thật của bộ đăng."""

    VIEC = [{"tham_so": {"quy_trinh": "QT A", "dich_ids": ["yt1", "fbp"]}}]

    def setUp(self):
        self.p = [*luat_dang_that(), mock.patch.object(kbd, "_viec_dang_bat", return_value=self.VIEC), mock.patch.object(kbd, "_luu"),
                  mock.patch.object(kbd, "_video_kenh_youtube", return_value=[])]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in reversed(self.p):
            x.stop()

    def cum(self, co_ban_fb=True):
        yt = {"youtube": {"link": "https://youtu.be/Ds7pUa_75ac"}}
        ds = [tp("dai", muc_tieu={"youtube": "yt1"}, dang=yt, nguon="g1", duration=1822),
              tp("sho", muc_tieu={"youtube": "yt1"}, dang=yt, nguon="g1", kind="shorts", duration=50)]
        if co_ban_fb:
            ds.append(tp("fbn", muc_tieu={"facebook": "fbp"}, dang={"facebook": {"link": None}}, nguon="g1", kind="fb_ngan", duration=896))
        return ds

    def test_cum_du_khi_moi_ban_len_dung_noi_cua_no(self):
        with mock.patch.object(kbd, "_oembed_youtube", return_value=200), \
                mock.patch.object(kbd, "_doc_bang", return_value=["01:13 / " + TIEU_DE + " ... / Thước phim"]) as doc_fb:
            kq = kbd.kiem(self.cum())
        self.assertEqual({m: set(x["nen_tang"]) for m, x in kq.items()}, {"dai": {"youtube"}, "sho": {"youtube"}, "fbn": {"facebook"}})
        self.assertTrue(all(x["du"] for x in kq.values()), kq)
        doc_fb.assert_called_once()

    def test_chua_co_ban_rut_gon_thi_video_dai_van_thieu_facebook(self):
        """Video dài Hoàn thành ngay khi lên YouTube: thiếu chốt này thì cụm dài + Shorts thành "đủ" và bị dọn trước khi bản rút gọn được cắt."""
        with mock.patch.object(kbd, "_oembed_youtube", return_value=200), mock.patch.object(kbd, "_doc_bang") as doc_fb:
            kq = kbd.kiem(self.cum(co_ban_fb=False))
        self.assertTrue(kq["sho"]["du"])
        self.assertFalse(kq["dai"]["du"])
        self.assertEqual(kq["dai"]["nen_tang"]["facebook"]["kq"], kbd.KHONG_THAY)
        self.assertIn("chưa có bản rút gọn", kbd.mo_ta_thieu(kq["dai"]))
        doc_fb.assert_not_called()                           # không cần mở Facebook để biết chưa có bản rút gọn


class KiemTest(unittest.TestCase):
    """`kiem` gom theo nơi đăng, đọc mỗi nơi một lần, kết luận từng nền tảng; không mở trình duyệt thật."""

    def setUp(self):
        self.p = [mock.patch.object(kbd.dang, "danh_sach_dich", return_value=list(DICH.values())),
                  mock.patch.object(kbd, "_viec_dang_bat", return_value=[]),
                  mock.patch.object(kbd, "_luu"),
                  mock.patch.object(kbd, "_video_kenh_youtube", return_value=[])]      # không bao giờ gọi yt-dlp thật
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in reversed(self.p):
            x.stop()

    def test_du_ca_ba_nen_tang(self):
        muc = tp(muc_tieu={"youtube": "yt1", "tiktok": "tt1", "facebook": "fbp"},
                 dang={"youtube": {"link": "https://youtu.be/Ds7pUa_75ac"}, "tiktok": {"link": None}, "facebook": {"link": None}})
        with mock.patch.object(kbd, "_oembed_youtube", return_value=200) as yt, \
                mock.patch.object(kbd, "_doc_tiktok", return_value=[bai_tt(TIEU_DE + " ...")]) as doc_tt, \
                mock.patch.object(kbd, "_doc_bang", return_value=["01:13 / " + TIEU_DE + " ... / Thước phim"]) as doc_fb:
            kq = kbd.kiem([muc])["p1"]
        self.assertTrue(kq["du"])
        yt.assert_called_once_with("Ds7pUa_75ac")
        doc_tt.assert_called_once()
        self.assertEqual(doc_fb.call_args[0][0], kbd.FB_URL_PAGE.format(asset="662001610325359"))
        self.assertEqual(kq["nen_tang"]["tiktok"]["link"], "https://www.tiktok.com/@ai.short.film88/video/7712438907912064263")

    def test_trang_thai_ghi_da_dang_nhung_nen_tang_khong_co_bai(self):
        """Lý do người dùng yêu cầu kiểm trên nền tảng: dấu `publish` có thể nói đã đăng trong khi bài lỗi / chưa lên."""
        muc = tp(muc_tieu={"tiktok": "tt1", "facebook": "fbc"}, dang={"tiktok": {"link": None}, "facebook": {"link": None}})
        with mock.patch.object(kbd, "_doc_tiktok", return_value=[bai_tt("Bài khác")]), \
                mock.patch.object(kbd, "_doc_bang", return_value=["Bài khác"]) as doc_fb:
            kq = kbd.kiem([muc])["p1"]
        self.assertFalse(kq["du"])
        self.assertEqual(kq["nen_tang"]["tiktok"]["kq"], kbd.KHONG_THAY)
        self.assertEqual(kq["nen_tang"]["facebook"]["kq"], kbd.KHONG_THAY)
        self.assertEqual(doc_fb.call_args[0][0], kbd.FB_URL_CA_NHAN, "tài khoản cá nhân: bảng điều khiển nội dung")
        self.assertIn("TikTok", kbd.mo_ta_thieu(kq))

    def test_khong_kiem_duoc_thi_khong_du(self):
        muc = tp(muc_tieu={"tiktok": "tt1"}, dang={"tiktok": {"link": None}})
        with mock.patch.object(kbd, "_doc_tiktok", side_effect=kbd._KhongKiem("phiên đăng nhập TikTok đã hết hạn")):
            kq = kbd.kiem([muc])["p1"]
        self.assertEqual(kq["nen_tang"]["tiktok"]["kq"], kbd.KHONG_KIEM)
        self.assertFalse(kq["du"])
        self.assertIn("hết hạn", kbd.mo_ta_thieu(kq))

    def test_youtube_khong_co_link(self):
        muc = tp(muc_tieu={"youtube": "yt1"}, dang={"youtube": {"link": None}})
        with mock.patch.object(kbd, "_oembed_youtube") as yt:
            kq = kbd.kiem([muc])["p1"]
        yt.assert_not_called()
        self.assertEqual(kq["nen_tang"]["youtube"]["kq"], kbd.KHONG_KIEM)

    def test_youtube_khong_co_link_thi_tim_theo_tieu_de_tren_trang_kenh(self):
        """28/11/2026: bài đánh dấu tay "Đã lên rồi" (hoặc Shorts không có hộp thoại chia sẻ) không có link: tìm bài theo tiêu đề ở trang kênh, ghi link lại."""
        ds = [tp("p1", TIEU_DE, {"youtube": "yt1"}, {"youtube": {"link": None}}), tp("p2", "Tiêu đề không có trên kênh", {"youtube": "yt1"}, {"youtube": {"link": None}})]
        kenh = [("AAAAAAAAAAA", "Video khác hẳn"), ("Ds7pUa_75ac", TIEU_DE + " | Thơ Phạm Review")]
        with mock.patch.object(kbd, "_video_kenh_youtube", return_value=kenh) as doc_kenh, \
                mock.patch.object(kbd.dang, "danh_dau_da_dang") as ghi_link, mock.patch.object(kbd, "_oembed_youtube", return_value=200) as yt:
            kq = kbd.kiem(ds)
        doc_kenh.assert_called_once_with("UCxxxxxxxxxxxxxxxxxxxxxx")          # mỗi kênh đọc một lần cho cả lượt kiểm
        ghi_link.assert_called_once_with("p1", "youtube", "https://youtu.be/Ds7pUa_75ac")
        yt.assert_called_once_with("Ds7pUa_75ac")
        self.assertEqual((kq["p1"]["nen_tang"]["youtube"]["kq"], kq["p2"]["nen_tang"]["youtube"]["kq"]), (kbd.CO, kbd.KHONG_KIEM))
        self.assertIn("không tìm thấy bài cùng tiêu đề", kq["p2"]["nen_tang"]["youtube"]["chi_tiet"])

    def test_tim_trong_kenh(self):
        kenh = [("bad", TIEU_DE), ("AAAAAAAAAAA", "Phần 3 - " + TIEU_DE), ("Ds7pUa_75ac", TIEU_DE)]
        self.assertEqual(kbd.tim_trong_kenh(kenh, TIEU_DE), "AAAAAAAAAAA", "khoá nằm TRONG tiêu đề trên kênh (YouTube thêm chữ đầu/cuối vẫn khớp)")
        self.assertEqual(kbd.tim_trong_kenh([("Ds7pUa_75ac", TIEU_DE)], TIEU_DE), "Ds7pUa_75ac")
        self.assertIsNone(kbd.tim_trong_kenh(kenh, ""), "tiêu đề rỗng không bao giờ khớp")
        self.assertIsNone(kbd.tim_trong_kenh([("bad", TIEU_DE)], TIEU_DE), "mã video sai dạng bị bỏ")

    def test_khong_biet_dang_o_dau_thi_khong_du(self):
        kq = kbd.kiem([tp()])["p1"]
        self.assertFalse(kq["du"])
        self.assertIn("không biết", kbd.mo_ta_thieu(kq))

    def test_moi_noi_dang_chi_mo_mot_lan(self):
        ds = [tp("p1", "Tiêu đề một", {"tiktok": "tt1", "facebook": "fbp"}), tp("p2", "Tiêu đề hai", {"tiktok": "tt1", "facebook": "fbp"})]
        with mock.patch.object(kbd, "_doc_tiktok", return_value=[bai_tt("Tiêu đề một ..."), bai_tt("Tiêu đề hai ...", item_id="2")]) as doc_tt, \
                mock.patch.object(kbd, "_doc_bang", return_value=["Tiêu đề một", "Tiêu đề hai"]) as doc_fb:
            kq = kbd.kiem(ds)
        self.assertEqual((doc_tt.call_count, doc_fb.call_count), (1, 1))
        self.assertTrue(kq["p1"]["du"] and kq["p2"]["du"])


class ChuYTest(unittest.TestCase):
    def test_canh_bao_mo_video_de_dang_lai(self):
        from backend.he_thong.services import chu_y
        ra = chu_y._chua_dang_du([{"id": "p1", "title": "Video A", "chi_tiet": "TikTok: không thấy bài", "chi_khong_kiem": False},
                                  {"id": "p2", "title": "Video B", "chi_tiet": "Facebook: không kiểm được (chưa đăng nhập)", "chi_khong_kiem": True}])
        self.assertEqual(ra[0]["title"], "Chưa đăng đủ nền tảng: Video A")
        self.assertEqual(ra[0]["href"], "library.html?open=p1")
        self.assertEqual(ra[1]["title"], "Chưa kiểm được bài đã đăng: Video B")
        self.assertIn("KHÔNG được tự dọn", ra[0]["detail"])


class CumDaLenDuTest(unittest.TestCase):
    """Tab Chờ dọn của Kho (06/12/2026): cụm Hoàn thành mà lần kiểm gần nhất thấy MỌI thành phẩm lên đủ."""

    def muc(self):
        goc = lambda i, **k: {"id": i, "platform": "YouTube", "flow": {"status": "done"}, **k}
        tp = lambda i, nguon, **k: {"id": i, "platform": "AutoReup", "product": {"source_id": nguon}, "completed": True, **k}
        return [goc("g1"), tp("a", "g1"), tp("b", "g1"),           # hai bản, đủ cả hai
                goc("g2"), tp("c", "g2"), tp("d", "g2"),           # một bản thiếu
                goc("g3"), tp("e", "g3"),                          # bản chưa có kết quả kiểm
                goc("g4"), tp("f", "g4", completed=False),         # chưa Hoàn thành hết
                goc("g5", completed=True, archived={"reason": "Dọn"})]   # đã dọn, không còn thành phẩm

    def test_chi_cum_moi_thanh_pham_deu_du(self):
        kq = {"a": {"du": True}, "b": {"du": True}, "c": {"du": True}, "d": {"du": False}, "f": {"du": True}}
        self.assertEqual(kbd.cum_da_len_du(self.muc(), kq), {"g1"})

    def test_chua_kiem_gi_thi_rong(self):
        self.assertEqual(kbd.cum_da_len_du(self.muc(), {}), set())


class TachDaLenDuTest(unittest.TestCase):
    """Nút «Dọn» ở Kho (14/12/2026): video chưa thấy đủ bài thì giữ lại kèm lý do, không dọn."""

    def test_chi_don_video_da_thay_du_bai(self):
        muc = []
        for g in ("g1", "g2", "g3"):
            muc += [{"id": g, "title": "Phim " + g, "flow": {"status": "done"}}, {"id": "t" + g, "product": {"source_id": g}, "completed": True}]
        kq = {"tg1": {"du": True}, "tg2": {"du": False}}
        with mock.patch.object(kbd, "mo_ta_thieu", return_value="YouTube: không thấy bài"):
            duoc, chua = kbd.tach_da_len_du(["g1", "g2", "g3", "g1", "la"], muc, kq)
        self.assertEqual(duoc, ["g1", "la"], "mã lạ để kho.clean_completed tự bỏ qua")
        self.assertEqual([(c["id"], c["title"], c["ly_do"]) for c in chua],
                         [("g2", "Phim g2", "YouTube: không thấy bài"), ("g3", "Phim g3", "chưa kiểm bài đăng")])


class KiemRiengTungVideoTest(unittest.TestCase):
    """Nút "Kiểm tra bài đăng" ở từng thẻ của Kho (12/12/2026): chỉ kiểm video được bấm, kể cả video còn bản Shorts chưa đăng."""

    def setUp(self):
        tp = lambda i, nguon, xong=True: {"id": i, "platform": "AutoReup", "product": {"source_id": nguon}, "completed": xong}
        goc = lambda i: {"id": i, "platform": "Bilibili", "flow": {"status": "done"}}
        self.kho = [goc("g1"), tp("dai1", "g1"), tp("sho1", "g1", xong=False),       # Shorts còn chờ đăng: cụm chưa dọn được
                    goc("g2"), tp("dai2", "g2"), tp("sho2", "g2"),
                    goc("g3"), tp("dai3", "g3", xong=False),                         # chưa đăng bản nào
                    {"id": "le", "platform": "AutoReup", "product": {"workflow": "QT A"}, "completed": True}]
        self.luot = []
        self.p = [mock.patch.object(kbd.lib, "list_items", side_effect=lambda: list(self.kho)),
                  mock.patch.object(kbd, "kiem", side_effect=lambda ds: self.luot.append([x["id"] for x in ds])),
                  mock.patch.dict(kbd._trang_thai, {"dang_chay": False, "loi": None, "so_tp": 0, "muc": [], "cho": []})]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in reversed(self.p):
            x.stop()

    def cho_xong(self):
        for t in threading.enumerate():
            if t.name == "kiem-bai-dang":
                t.join(5)
        self.assertFalse(kbd._trang_thai["dang_chay"])

    def test_chon_thanh_pham_da_hoan_thanh_cua_video(self):
        ra = kbd.thanh_pham_cua_video(["g1", "g2", "g3", "la"])
        self.assertEqual({k: [x["id"] for x in v] for k, v in ra.items()}, {"g1": ["dai1"], "g2": ["dai2", "sho2"]})

    def test_thanh_pham_khong_co_video_goc(self):
        self.assertEqual(list(kbd.thanh_pham_cua_video(["le"])), ["le"])

    def test_video_con_shorts_chua_dang_nut_chung_bo_qua_nut_rieng_van_kiem(self):
        with mock.patch("backend.kho_video.services.don_kho.ung_vien_hoan_thanh", return_value={"items": [{"id": "g2"}]}):
            kbd.chay_nen()
            self.cho_xong()
        kbd.chay_nen(["g1"])
        self.cho_xong()
        self.assertEqual(self.luot, [["dai2", "sho2"], ["dai1"]])

    def test_khong_co_gi_de_kiem_thi_404(self):
        for ma in ("g3", "la"):
            with self.assertRaises(HTTPException) as e:
                kbd.chay_nen([ma])
            self.assertEqual(e.exception.status_code, 404)
        self.assertFalse(kbd._trang_thai["dang_chay"])

    def test_bam_them_luc_dang_kiem_thi_xep_vao_luot_ke_tiep(self):
        dang_kiem, di_tiep = threading.Event(), threading.Event()

        def kiem(ds):
            self.luot.append([x["id"] for x in ds])
            if len(self.luot) == 1:
                dang_kiem.set()
                di_tiep.wait(5)
        with mock.patch.object(kbd, "kiem", side_effect=kiem):
            self.assertEqual(kbd.chay_nen(["g1"])["muc"], ["g1"])
            self.assertTrue(dang_kiem.wait(5))
            self.assertEqual(kbd.chay_nen(["g1"])["cho"], [], "đang kiểm chính video đó thì không xếp thêm")
            kbd.chay_nen(["g2"])
            tt = kbd.chay_nen(["g2", "le"])
            self.assertEqual((tt["muc"], tt["cho"]), (["g1"], ["g2", "le"]))
            di_tiep.set()
            self.cho_xong()
        self.assertEqual(self.luot, [["dai1"], ["dai2", "sho2", "le"]])
        self.assertEqual((kbd._trang_thai["muc"], kbd._trang_thai["cho"]), ([], []))

    def test_luot_dau_loi_van_kiem_tiep_video_dang_cho(self):
        dang_kiem, di_tiep = threading.Event(), threading.Event()

        def kiem(ds):
            self.luot.append([x["id"] for x in ds])
            if len(self.luot) == 1:
                dang_kiem.set()
                di_tiep.wait(5)
                raise RuntimeError("hỏng")
        with mock.patch.object(kbd, "kiem", side_effect=kiem):
            kbd.chay_nen(["g1"])
            self.assertTrue(dang_kiem.wait(5))
            kbd.chay_nen(["g2"])
            di_tiep.set()
            self.cho_xong()
        self.assertEqual(self.luot, [["dai1"], ["dai2", "sho2"]])
        self.assertEqual(kbd._trang_thai["loi"], "hỏng")


if __name__ == "__main__":
    unittest.main()
