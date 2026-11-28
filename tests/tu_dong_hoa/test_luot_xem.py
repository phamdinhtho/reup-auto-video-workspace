"""Lượt xem sau khi đăng theo từng quy trình (tu_dong_hoa/services/luot_xem.py): đọc số, sổ bài đã đăng (giữ sau khi thành phẩm bị dọn), tổng hợp,
một lần đo với YouTube / TikTok Studio / Business Suite giả, và phần lượt xem của bản tin sáng. Không mở trình duyệt hay mạng thật."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.he_thong.services import ban_tin
from backend.kho_video.services import kho
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang
from backend.tu_dong_hoa.services import kiem_bai_dang, luot_xem as lx

T0 = 1_800_000_000.0


def tp(ma, title, qt, dang_=None, muc_tieu=None):
    return {"id": ma, "title": title, "product": {"workflow": qt, "source_id": "g" + ma},
            "publish": {"dang": dang_ or {}, "muc_tieu": muc_tieu or {}}}


class DocSoTest(unittest.TestCase):
    def test_so_tu_chu(self):
        for chu, so in (("1.234", 1234), ("1,234", 1234), ("12 lượt xem", 12), ("1,2K", 1200), ("1,2 N", 1200), ("3,4 Tr", 3_400_000),
                        ("2.5M", 2_500_000), ("0", 0), ("--", None), ("", None), ("12 người", 12)):
            self.assertEqual(lx.so_tu_chu(chu), so, chu)

    def test_so_luot_xem_tiktok(self):
        self.assertEqual(lx.so_luot_xem({"item_id": "1", "play_count": 345}), 345)
        self.assertEqual(lx.so_luot_xem({"item_id": "1", "statistics": {"digg_count": 3, "play_count": "678"}}), 678)
        self.assertEqual(lx.so_luot_xem({"stats": {"playCount": 9}}), 9)
        self.assertIsNone(lx.so_luot_xem({"item_id": "1", "desc": "x", "status": 102}))
        self.assertEqual(lx.ten_truong({"a": 1, "b": {"c": 2}}), ["a", "b", "b.c"])

    def test_cot_facebook_va_canh_phai(self):
        cot = ["Bài viết", "Ngày đăng", "Lượt tiếp cận", "Lượt xem", "Lượt thích"]
        self.assertEqual(lx.cot_luot_xem(cot), 3, "ưu tiên lượt xem hơn lượt tiếp cận")
        self.assertEqual(lx.cot_luot_xem(["Bài viết", "Lượt tiếp cận"]), 1)
        self.assertIsNone(lx.cot_luot_xem(["Bài viết", "Trạng thái"]))
        self.assertEqual(lx.so_trong_hang(["Phim A", "28/11", "50", "1,2 N", "7"], cot, 3), 1200)
        self.assertEqual(lx.so_trong_hang(["28/11", "50", "321", "7"], cot, 3), 321, "thiếu ô đầu (ảnh) thì canh theo bên phải")

    def test_o_that_cua_business_suite(self):
        """Đo 28/11/2026: tên cột có U+200B ở cuối ("Lượt xem \\u200b"), bài mới đăng thì ô là "‑‑" (gạch nối không ngắt U+2011)."""
        self.assertEqual(lx.cot_luot_xem(["", "Tiêu đề", "Ngày đăng", "Trạng thái", "Số người tiếp cận ​", "Lượt xem ​",
                                          "Lượt xem trong tối thiểu 3 giây ​"]), 5)
        self.assertEqual(lx.so_tu_chu("6.428​"), 6428)
        self.assertTrue(lx.chua_co_so("‑‑"))
        self.assertTrue(lx.chua_co_so("--"))
        self.assertFalse(lx.chua_co_so(""))
        self.assertFalse(lx.chua_co_so("12"))


class SoBaiTest(unittest.TestCase):
    def test_ghi_so_giu_bai_sau_khi_bi_don_va_bo_bai_qua_han(self):
        st = {}
        items = [tp("p1", "Phim A", "QT A", {"youtube": {"link": "https://youtu.be/AAAAAAAAAAA"}, "facebook": {"link": None}}, {"facebook": "fb1"}),
                 tp("p2", "Chưa đăng", "QT A"), {"id": "goc", "title": "Video gốc"}]
        self.assertEqual(lx.ghi_so(st, items, T0), 2)
        self.assertEqual(set(st["bai"]), {"p1"})
        self.assertEqual(st["bai"]["p1"]["nen_tang"]["facebook"], {"diem": [], "link": None, "dich": "fb1"})
        self.assertEqual(lx.ghi_so(st, [], T0 + 86400), 0)
        self.assertIn("p1", st["bai"], "thành phẩm đã bị dọn khỏi Kho vẫn còn trong sổ")
        lx.ghi_so(st, [], T0 + (lx.GIU_NGAY + 1) * 86400)
        self.assertEqual(st["bai"], {}, "quá hạn theo dõi thì bỏ")

    def test_tong_hop_theo_quy_trinh_va_tang_24h(self):
        st = {"bai": {
            "p1": {"title": "Phim A", "quy_trinh": "QT A", "nen_tang": {"youtube": {"diem": [[T0 - 90000, 100], [T0, 250]]},
                                                                         "tiktok": {"diem": [[T0, 40]]}}},
            "p2": {"title": "Phim B", "quy_trinh": "QT A", "nen_tang": {"youtube": {"diem": [[T0 - 3600, 5], [T0, 10]]}}},
            "p3": {"title": "Phim C", "quy_trinh": "QT B", "nen_tang": {"facebook": {"diem": [[T0, 900]]}}},
            "p4": {"title": "Chưa đo", "quy_trinh": "QT B", "nen_tang": {"youtube": {"diem": []}}}}}
        ds = lx.tong_hop(st, T0)
        self.assertEqual([(g["ten"], g["xem"], g["tang_24h"], g["so_bai"], g["tb"]) for g in ds],
                         [("QT B", 900, 900, 1, 900), ("QT A", 300, 200, 2, 150)])
        self.assertEqual(ds[1]["top"][0], {"id": "p1", "title": "Phim A", "nen_tang": "YouTube", "xem": 250})
        self.assertEqual(ds[1]["nen_tang"], {"youtube": 260, "tiktok": 40})


class DoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.items = [tp("p1", "Phim hay số một", "QT A", {"youtube": {"link": "https://youtu.be/AAAAAAAAAAA"}, "tiktok": {"link": None},
                                                            "facebook": {"link": None}}, {"facebook": "fb1"}),
                      tp("p2", "Phim hay số hai", "QT B", {"tiktok": {"link": None}})]
        self.tiktok = [{"item_id": "9", "desc": "Phim hay số một #phim", "statistics": {"play_count": 77}},
                       {"item_id": "8", "desc": "Phim hay số hai", "statistics": {"play_count": 5}}]
        self.bang = {"cot": ["Bài viết", "Ngày", "Lượt xem"], "hang": [{"chu": "Bài viết Ngày Lượt xem", "o": []},
                                                                        {"chu": "Phim hay số một xem thêm 28/11 1,5 N", "o": ["Phim hay số một", "28/11", "1,5 N"]}]}
        for p in (mock.patch.object(lx, "FILE", Path(self.tmp.name) / "luot_xem.json"), mock.patch.object(lx, "YT_NGHI", 0),
                  mock.patch.object(kho, "list_items", lambda *a, **k: list(self.items)),
                  mock.patch.object(lx, "_xem_youtube", return_value=1234),
                  mock.patch.object(kiem_bai_dang, "_doc_tiktok", lambda: list(self.tiktok)),
                  mock.patch.object(kiem_bai_dang, "_doc_bang", lambda url, khoa, co_cot=False: self.bang),
                  mock.patch.object(dang, "danh_sach_dich", return_value=[{"id": "fb1", "nen_tang": "facebook", "loai": "page",
                                                                            "url": "https://business.facebook.com/latest/home?asset_id=123"}])):
            p.start()
            self.addCleanup(p.stop)

    def test_do_ca_ba_nen_tang_va_giu_sau_khi_don(self):
        kq = lx.do(T0)
        self.assertEqual((kq["do"], kq["loi"], kq["nen_tang_loi"], kq["chan_doan"]), (4, 0, {}, {}))
        self.assertEqual(kq["mau_bang"]["tiktok"], {"truong": ["statistics.play_count"], "so": {"statistics.play_count": 77}})
        tt = lx.trang_thai(T0)
        self.assertEqual([(g["ten"], g["xem"]) for g in tt["quy_trinh"]], [("QT A", 1234 + 77 + 1500), ("QT B", 5)])
        self.items = []                                       # thành phẩm bị dọn: sổ vẫn đo tiếp
        self.tiktok[0]["statistics"]["play_count"] = 177
        lx.do(T0 + 86400)
        g = lx.trang_thai(T0 + 86400)["quy_trinh"][0]
        self.assertEqual((g["ten"], g["xem"], g["tang_24h"]), ("QT A", 1234 + 177 + 1500, 100))

    def test_khong_thay_truong_hay_cot_thi_luu_chan_doan(self):
        self.tiktok = [{"item_id": "9", "desc": "Phim hay số một", "status": 102}]
        self.bang = {"cot": ["Bài viết", "Trạng thái"], "hang": [{"chu": "h", "o": []}, {"chu": "Phim hay số một Đã đăng", "o": ["Phim hay số một", "Đã đăng"]}]}
        kq = lx.do(T0)
        self.assertEqual(kq["chan_doan"]["tiktok"], ["item_id", "desc", "status"])
        self.assertEqual(kq["chan_doan"]["facebook"]["cot"], ["Bài viết", "Trạng thái"])
        self.assertEqual(kq["do"], 1, "chỉ YouTube đo được")
        bai = lx._doc()["bai"]["p1"]["nen_tang"]
        self.assertEqual(bai["tiktok"]["loi"], "không đọc được lượt xem trong dữ liệu TikTok Studio")

    def test_nen_tang_loi_khong_lam_hong_ca_lan_do(self):
        with mock.patch.object(kiem_bai_dang, "_doc_tiktok", side_effect=RuntimeError("chưa đăng nhập TikTok")):
            kq = lx.do(T0)
        self.assertIn("chưa đăng nhập TikTok", kq["nen_tang_loi"]["tiktok"])
        self.assertEqual(kq["do"], 2, "YouTube và Facebook vẫn đo")

    def test_ghi_cot_facebook_da_dung_va_ds_bai_khong_do_duoc(self):
        self.tiktok = []                                      # TikTok Studio không còn bài nào: cả hai bài TikTok không đo được
        kq = lx.do(T0)
        self.assertEqual(kq["cot_dung"], {"facebook": "Lượt xem"})
        ds = lx.trang_thai(T0)["loi_ds"]
        self.assertEqual(sorted((x["id"], x["nen_tang"], x["loi"]) for x in ds),
                         [("p1", "TikTok", "không thấy bài trên TikTok Studio"), ("p2", "TikTok", "không thấy bài trên TikTok Studio")])

    def test_facebook_chua_co_so_lieu_hay_o_trong(self):
        for o, loi in (("‑‑", "Facebook chưa có số liệu cho bài này (bài mới đăng)"), ("", "ô lượt xem của Facebook trống (bảng chưa vẽ cột này)")):
            with self.subTest(o=o):
                self.bang["hang"][1]["o"] = ["Phim hay số một", "28/11", o]
                lx.do(T0)
                self.assertEqual(lx._doc()["bai"]["p1"]["nen_tang"]["facebook"]["loi"], loi)

    def test_den_han_moi_ngay(self):
        st = {"lan_cuoi": {"luc": T0}}
        moc = lx._gio_hen(T0 + 86400)
        self.assertTrue(lx.den_han(st, moc + 60))
        self.assertFalse(lx.den_han({"lan_cuoi": {"luc": moc + 60}}, moc + 120))


class BanTinLuotXemTest(unittest.TestCase):
    def test_chi_dua_vao_ban_tin_khi_vua_do(self):
        tt = {"lan_cuoi": {"luc": T0}, "quy_trinh": [{"ten": "QT A", "xem": 300, "tang_24h": 1200, "so_bai": 2, "top": []},
                                                    {"ten": "QT B", "xem": 9, "tang_24h": 3, "so_bai": 1, "top": []}]}
        x = ban_tin.tom_tat_luot_xem(tt, T0 + 1800)
        self.assertEqual((x["xem"], x["tang_24h"], x["so_bai"]), (309, 1203, 3))
        self.assertIsNone(ban_tin.tom_tat_luot_xem(tt, T0 + 7 * 3600), "số đo quá cũ thì không nói")
        bt = ban_tin.soan(T0 - 86400, T0, [], [], [], None, [], x)
        self.assertIn("+1.203 lượt xem trong 24 giờ", bt["tom_tat"])
        self.assertNotIn("lượt xem", ban_tin.soan(T0 - 86400, T0, [], [], [], None, [])["tom_tat"])


if __name__ == "__main__":
    unittest.main()
