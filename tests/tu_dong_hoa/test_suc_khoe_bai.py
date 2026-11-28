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
            return [skb.tach_hang(hang("10:00 / Bài A / x", "Bản quyền"))]
        with mock.patch.object(skb, "_doc_youtube", side_effect=doc) as goi:
            kq = skb.kiem(["Bài A"])
        self.assertEqual(goi.call_count, 2, "chỉ nơi đăng YouTube")
        self.assertIn("không mở được Studio", kq["loi"]["Kênh B"])
        luu = skb.da_luu()
        self.assertEqual(luu["tom_tat"]["han_che"][0]["van_de"], "bị hạn chế: Bản quyền")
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
        kiem.assert_called_once_with(["Bài A"])


if __name__ == "__main__":
    unittest.main()
