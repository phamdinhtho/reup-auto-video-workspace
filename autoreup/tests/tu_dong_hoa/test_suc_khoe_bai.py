"""Hạn chế và chế độ hiển thị của bài YouTube đã đăng (`tu_dong_hoa/services/suc_khoe_bai.py`, 28/11/2026). Mẫu hàng theo đúng bảng YouTube Studio >
Nội dung đã dò thật 28/11/2026; không mở trình duyệt (`_doc_youtube` và danh sách nơi đăng được giả lập)."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from backend.he_thong.services import chu_y
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from backend.tu_dong_hoa.services import luot_xem, suc_khoe_bai as skb


def hang(video, tb="—", che_do="Công khai", xem="0"):
    return [["tablecell-selection", ""], ["tablecell-video", video], ["tablecell-restrictions", tb], ["tablecell-visibility", che_do],
            ["tablecell-date", "28 thg 11, 2026 / Đã xuất bản"], ["tablecell-views", xem], ["tablecell-comments", "0"]]


class TachHangTest(unittest.TestCase):
    def test_hang_that(self):
        h = skb.tach_hang(hang("4:37 / Bỏ 167 tệ đi ăn một bữa ở Thành Đô / Đến Thành Đô mà chưa ă"))
        self.assertEqual(h, {"tieu_de": "Bỏ 167 tệ đi ăn một bữa ở Thành Đô", "thong_bao": "", "che_do": "Công khai", "xem": 0})
        h = skb.tach_hang(hang("1:30:01 / Phần 1 Toàn Dân Đối Đầu / Quá trình xử lý video mất nhiều", "Quá trình kiểm tra sắp bắt đầu", "Đang chờ xử lý", ""))
        self.assertEqual((h["tieu_de"], h["thong_bao"], h["che_do"], h["xem"]), ("Phần 1 Toàn Dân Đối Đầu", "Quá trình kiểm tra sắp bắt đầu", "Đang chờ xử lý", None))
        self.assertEqual(skb.tach_hang(hang("0:28 / nắng ấm xa dần / #coverguitar", xem="1,2 N"))["xem"], 1200)

    def test_van_de(self):
        self.assertIsNone(skb.van_de({"thong_bao": "", "che_do": "Công khai"}))
        self.assertIsNone(skb.van_de({"thong_bao": "Quá trình kiểm tra sắp bắt đầu", "che_do": "Đang chờ xử lý"}), "đang kiểm / đang xử lý là tạm thời")
        self.assertEqual(skb.van_de({"thong_bao": "Bị chặn một phần", "che_do": "Bản nháp"}), "bị hạn chế: Bị chặn một phần")
        self.assertEqual(skb.van_de({"thong_bao": "", "che_do": "Riêng tư"}), "chưa công khai (Riêng tư)")
        self.assertIsNone(skb.van_de({"thong_bao": "", "che_do": "Đã lên lịch"}))

    def test_chu_nfd_cua_youtube_studio(self):
        """Lượt chạy thật đầu tiên: YouTube Studio trả chữ NFD (dấu tách rời), "Quá trình kiểm tra sắp bắt đầu" từng bị báo là hạn chế."""
        import unicodedata
        nfd = lambda s: unicodedata.normalize("NFD", s)
        tb = nfd("Quá trình kiểm tra sắp bắt đầu")
        self.assertNotIn("kiểm tra", tb, "mẫu thật không khớp chữ NFC")
        h = skb.tach_hang(hang(nfd("10:00 / Bà và cháu thi tài nấu ăn / x"), tb, nfd("Công khai")))
        self.assertEqual((h["tieu_de"], h["che_do"]), ("Bà và cháu thi tài nấu ăn", "Công khai"))
        self.assertIsNone(skb.van_de(h))
        self.assertIsNone(skb.van_de({"thong_bao": tb, "che_do": nfd("Công khai")}), "dữ liệu đã lưu trước bản sửa")
        self.assertEqual(skb.van_de({"thong_bao": nfd("Bị chặn một phần"), "che_do": ""}), "bị hạn chế: Bị chặn một phần")

    def test_tong_hop_chi_tinh_bai_autoreup(self):
        kenh = [{"ten": "CHILL MUSIC", "hang": [skb.tach_hang(hang("1:02:06 / Nhạc remix tập gym / x", "Bị chặn một phần", "Bản nháp"))]},
                {"ten": "Thơ Phạm Review", "hang": [skb.tach_hang(hang("1:03:09 / Phần 1 - Bé gái 6 tuổi lạc vào game kinh dị / y", xem="5")),
                                                    skb.tach_hang(hang("50:00 / Phần 2 - Bị khiếu nại / z", "Bản quyền"))]}]
        tt = skb.tong_hop(kenh, ["Phần 1 - Bé gái 6 tuổi lạc vào game kinh dị", "Phần 2 - Bị khiếu nại"])
        self.assertEqual((tt["so_kenh"], tt["so_bai"], tt["xem"]), (2, 2, 5), "bản nháp cũ của kênh khác không phải bài AutoReup: không tính")
        self.assertEqual(tt["han_che"], [{"kenh": "Thơ Phạm Review", "tieu_de": "Phần 2 - Bị khiếu nại", "van_de": "bị hạn chế: Bản quyền"}])


# Mẫu hàng "Chế độ nâng cao" của Analytics, dò thật 28/11/2026 trên "Sân Khấu Vui Nhộn" (dạng `_JS_BANG` trả về)
TONG = {"tong": True, "ma": None, "dong": ["Tổng", "1.444", "964", "2,9%", "0:27"], "so": ["1.444", "964", "2,9%", "0:27"]}
ZYGARDE = {"tong": False, "ma": "TsLIJ_je_RM", "dong": ["1:31", "Phim tài liệu về thế giới Pokémon - Zygarde", "10", "0,7%", "215", "2,8%", "0:28"],
           "so": ["10", "215", "2,8%", "0:28"]}
NGUON = [{"tong": True, "ma": None, "dong": ["Tổng", "1.444"], "so": ["1.444"]},
         {"tong": False, "ma": None, "dong": ["Trang video ngắn", "1.341", "92,9%", "—"], "so": ["1.341"]},
         {"tong": False, "ma": None, "dong": ["YouTube Tìm kiếm", "90", "6,2%", "888"], "so": ["90"]},
         {"tong": False, "ma": None, "dong": ["Các tính năng duyệt xem", "3", "0,2%", "6"], "so": ["3"]}]


def video(ma, ten, tl, xem, ht, ctr, avd):
    return {"ma": ma, "ten": ten, "thoi_luong": tl, "xem": xem, "hien_thi": ht, "ctr": ctr, "avd": avd}


class HieuSuatTest(unittest.TestCase):
    def test_tach_bang_that(self):
        b = skb.tach_bang({"rows": [TONG, ZYGARDE]}, skb.COT_VIDEO)
        self.assertEqual(b["tong"], {"xem": 1444, "hien_thi": 964, "ctr": 2.9, "avd": 27})
        self.assertEqual(b["hang"], [video("TsLIJ_je_RM", "Phim tài liệu về thế giới Pokémon - Zygarde", 91, 10, 215, 2.8, 28)])
        self.assertFalse(b["du"])
        n = skb.tach_bang({"rows": NGUON}, skb.COT_NGUON)
        self.assertEqual([(x["ten"], x["xem"]) for x in n["hang"]], [("Trang video ngắn", 1341), ("YouTube Tìm kiếm", 90), ("Các tính năng duyệt xem", 3)])

    def test_tach_bang_chu_nfd(self):
        import unicodedata
        r = dict(ZYGARDE, dong=[unicodedata.normalize("NFD", x) for x in ZYGARDE["dong"]])
        self.assertEqual(skb.tach_bang({"rows": [r]}, skb.COT_VIDEO)["hang"][0]["ten"], "Phim tài liệu về thế giới Pokémon - Zygarde")

    def test_chan_doan_theo_thu_tu_pheu(self):
        self.assertEqual(skb.chan_doan(None, 1.0)[0], "moi")
        self.assertEqual(skb.chan_doan(None, 5.0)[0], "khong_ro")
        self.assertEqual(skb.chan_doan(video("a", "x", 1383, 11, 72, 6.9, 305), 5.0),
                         ("it_hien_thi", "YouTube hầu như chưa hiển thị (72 lần trong 28 ngày)"))
        self.assertEqual(skb.chan_doan(video("a", "x", 91, 10, 215, 1.5, 28), 5.0)[0], "ctr_thap")
        self.assertIn("CTR 1,5%", skb.chan_doan(video("a", "x", 91, 10, 215, 1.5, 28), 5.0)[1])
        self.assertEqual(skb.chan_doan(video("a", "x", 3600, 50, 900, 5.0, 120), 5.0),
                         ("giu_chan_thap", "người xem bỏ sớm (xem trung bình 2:00 / 1:00:00)"))
        self.assertEqual(skb.chan_doan(video("a", "x", 91, 10, 215, 2.8, 28), None), ("on", "215 lần hiển thị, CTR 2,8%"))

    def test_hieu_suat(self):
        bay_gio = time.time()
        kenh = [{"dich": "y1", "ten": "Sân Khấu Vui Nhộn", "hang": [skb.tach_hang(hang("23:03 / Thử Thách 100 Tầng / x"))],
                 "phan_tich": {"tong": {"xem": 1444, "hien_thi": 964, "ctr": 2.9, "avd": 27}, "du": False, "dang_ky": 10, "loi": None,
                               "video": [video("AAAAAAAAAAA", "Thử Thách 100 Tầng", 1383, 11, 72, 6.9, 305),
                                         video("BBBBBBBBBBB", "Bài có hiển thị", 600, 3, 400, 0.8, 40)],
                               "nguon": skb.tach_bang({"rows": NGUON}, skb.COT_NGUON)["hang"]}},
                {"dich": "y2", "ten": "Kênh lỗi", "hang": [], "phan_tich": {"tong": None, "video": [], "nguon": [], "dang_ky": None, "loi": "bảng video: hết giờ"}}]
        bai = [{"title": "Thử Thách 100 Tầng", "link": "https://youtu.be/AAAAAAAAAAA", "dich": "y1", "luc": bay_gio - 5 * 86400},
               {"title": "Bài có hiển thị", "link": None, "dich": "y1", "luc": bay_gio - 5 * 86400},
               {"title": "Bài không có số liệu", "link": "https://youtu.be/CCCCCCCCCCC", "dich": "y1", "luc": bay_gio - 5 * 86400},
               {"title": "Bài mới", "link": "https://youtu.be/DDDDDDDDDDD", "dich": "y1", "luc": bay_gio - 3600},
               {"title": "Bài của kênh lỗi", "link": "https://youtu.be/EEEEEEEEEEE", "dich": "y2", "luc": bay_gio - 5 * 86400}]
        hs = skb.hieu_suat(kenh, bai, bay_gio)
        self.assertEqual([(b["tieu_de"], b["chan_doan"]) for b in hs["bai"]],
                         [("Thử Thách 100 Tầng", "it_hien_thi"), ("Bài có hiển thị", "ctr_thap"), ("Bài không có số liệu", "it_hien_thi"), ("Bài mới", "moi")],
                         "khớp theo mã, không mã thì theo tiêu đề; không có hàng = 0 lần hiển thị; kênh lỗi không có số liệu thì bỏ qua bài")
        self.assertEqual(hs["bai"][2]["hien_thi"], 0)
        self.assertEqual(hs["dem"], {"it_hien_thi": 2, "ctr_thap": 1, "moi": 1})
        self.assertTrue(hs["ket_luan"].startswith("2/3 bài YouTube: YouTube hầu như chưa hiển thị"))
        self.assertEqual(hs["shorts"], 93.5, "1341 / (1341 + 90 + 3)")
        self.assertEqual(hs["kenh"][0]["nguon"][0], {"ten": "Trang video ngắn", "xem": 1341, "ty_le": 93.5})
        self.assertEqual((hs["kenh"][0]["dang_ky"], hs["kenh"][1]["loi"]), (10, "bảng video: hết giờ"))
        self.assertEqual((hs["tim_kiem"], hs["de_xuat"]), (6.3, 0.2))

    def test_chua_co_bai_du_tuoi_thi_ket_luan_theo_nguon_cua_kenh(self):
        """Lượt chạy thật 28/11/2026: mọi bài mới vào sổ (< 2 ngày) nên không xét được bài nào; nguồn của kênh vẫn trả lời được câu hỏi chính."""
        bay_gio = time.time()
        kenh = [{"dich": "y1", "ten": "Sân Khấu Vui Nhộn", "hang": [],
                 "phan_tich": {"tong": None, "video": [], "du": False, "dang_ky": 10, "loi": None, "nguon": skb.tach_bang({"rows": NGUON}, skb.COT_NGUON)["hang"]}}]
        hs = skb.hieu_suat(kenh, [{"title": "Bài mới", "link": "https://youtu.be/DDDDDDDDDDD", "dich": "y1", "luc": bay_gio - 3600}], bay_gio)
        self.assertEqual(hs["dem"], {"moi": 1})
        self.assertEqual(hs["ket_luan"], "Lượt xem 28 ngày của 1 kênh: Shorts 93,5%, Tìm kiếm 6,3%, đề xuất (trang chủ + video đề xuất) chỉ 0,2%: "
                                         "YouTube gần như chưa đề xuất video của các kênh.")

    def test_bai_youtube_trong_so(self):
        so = {"bai": {"p1": {"title": "A", "thay_luc": 5.0, "nen_tang": {"youtube": {"link": "https://youtu.be/x", "dich": "y1", "diem": []}, "facebook": {}}},
                      "p2": {"title": "B", "nen_tang": {"facebook": {"diem": []}}}}}
        self.assertEqual(skb.bai_youtube_trong_so(so), [{"title": "A", "link": "https://youtu.be/x", "dich": "y1", "luc": 5.0}])


class KiemTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(skb, "FILE", Path(self.tmp.name) / "suc_khoe_bai.json"),
                  mock.patch.object(dang, "danh_sach_dich", return_value=[{"id": "y1", "nen_tang": "youtube", "ten": "Kênh A", "url": "https://studio.youtube.com/channel/UC" + "x" * 22},
                                                                          {"id": "y2", "nen_tang": "youtube", "ten": "Kênh B", "url": "https://studio.youtube.com/channel/UC" + "y" * 22},
                                                                          {"id": "f1", "nen_tang": "facebook", "ten": "Page"}])):
            p.start()
            self.addCleanup(p.stop)

    def test_doc_moi_kenh_youtube_loi_mot_kenh_khong_hong_ca_luot(self):
        def doc(d):
            if d["id"] == "y2":
                raise RuntimeError("không mở được Studio")
            return {"hang": [skb.tach_hang(hang("10:00 / Bài A / x", "Bản quyền"))],
                    "phan_tich": {"tong": None, "video": [], "du": False, "nguon": [], "dang_ky": 3, "loi": None}}
        with mock.patch.object(skb, "_doc_youtube", side_effect=doc) as goi:
            kq = skb.kiem(["Bài A"])
        self.assertEqual(goi.call_count, 2, "chỉ nơi đăng YouTube")
        self.assertIn("không mở được Studio", kq["loi"]["Kênh B"])
        luu = skb.da_luu()
        self.assertEqual(luu["tom_tat"]["han_che"][0]["van_de"], "bị hạn chế: Bản quyền")
        hs = luu["tom_tat"]["hieu_suat"]
        self.assertEqual(([k["ten"] for k in hs["kenh"]], [b["chan_doan"] for b in hs["bai"]]), (["Kênh A"], ["it_hien_thi"]),
                         "tiêu đề trơn (cách gọi cũ): khớp theo tiêu đề trong bảng Nội dung; bảng Analytics trống = 0 lần hiển thị")
        muc = chu_y.gom_chu_y([], {}, [], None, hien_tai=luu["luc"] + 60, han_che_yt=luu)
        self.assertEqual([m["level"] for m in muc], [chu_y.CANH_BAO])
        self.assertIn("«Bài A» bị hạn chế: Bản quyền", muc[0]["title"])
        self.assertEqual(chu_y.gom_chu_y([], {}, [], None, hien_tai=luu["luc"] + 4 * 86400, han_che_yt=luu), [], "lần đọc quá cũ thì không báo")

    def test_luot_xem_do_goi_doc_han_che_khi_co_bai_youtube(self):
        st = {"bai": {"p1": {"title": "Bài A", "quy_trinh": "QT", "nen_tang": {"youtube": {"diem": [], "link": None}}}}}
        with mock.patch.object(luot_xem, "DOC_HAN_CHE", True), mock.patch.object(luot_xem, "cap_nhat_so"), mock.patch.object(luot_xem, "_doc", return_value=st), \
                mock.patch.object(luot_xem, "_ghi"), mock.patch.object(luot_xem, "_do_youtube"), mock.patch.object(luot_xem, "_do_tiktok"), \
                mock.patch.object(luot_xem, "_do_facebook"), mock.patch.object(skb, "kiem") as kiem:
            luot_xem.do(time.time())
        kiem.assert_called_once_with([{"title": "Bài A", "link": None, "dich": None, "luc": None}])


if __name__ == "__main__":
    unittest.main()
