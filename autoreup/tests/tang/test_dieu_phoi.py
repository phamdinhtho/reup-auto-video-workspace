"""Bảng điều phối theo quy trình lớn (tang/services/dieu_phoi.py, GET /api/tang/dieu-phoi): ghép quy trình với việc lấy video / việc đăng,
trạng thái từng khâu (Lỗi / Đang chờ / Nghỉ / Tốt), lý do và gợi ý. Dữ liệu giả hoàn toàn, không đụng Kho hay lịch thật."""

import json
import unittest
from unittest import mock

from backend.tang.services import dieu_phoi as dp

KENH_A = {"id": "pa", "platform": "Bilibili", "name": "Kênh A"}
KENH_B = {"id": "pb", "platform": "Bilibili", "name": "Kênh B mới"}         # đã đổi tên so với tên trong Kho
KENH_Y = {"id": "py", "platform": "YouTube", "name": "Kênh Y"}


def qt(**k):
    w = {"id": "w1", "name": "QT 1", "sources": ["Bilibili/Kênh A"], "crawl": {"profiles": []},
         "schedule": {"enabled": True, "every_hours": 4, "next_run": 2_000_000_000},
         "stats": {"pending": 3, "failed": 0, "retry": 0, "done": 2},
         "history": [{"id": "r1", "status": "done", "started_at": 1_900_000_000, "ok": 1, "failed": 0, "items": []}], "run": None}
    w.update(k)
    return w


def viec(id_, loai, tham, bat=True, lan=None, ten=None):
    return {"id": id_, "ten": ten or id_, "loai": loai, "tham_so": tham, "bat": bat, "che_do": "khoang", "moi_gio": 6, "luc": "08:00",
            "lan_toi": 2_000_000_100 if bat else None, "lan_cuoi": lan}


def lan(trang_thai="xong", ket_qua=None, loi=""):
    return {"trang_thai": trang_thai, "bat_dau": 1_900_000_000, "ket_qua": json.dumps(ket_qua or {}), "loi": loi}


TP_RONG = {"loi_dang": [], "dang_dang": [], "cho_dang": [], "chua_du": []}


class Nen(unittest.TestCase):
    def setUp(self):
        self.tp = dict(TP_RONG)
        p = mock.patch.object(dp, "_phan_loai_thanh_pham", side_effect=lambda ds: self.tp)
        p.start()
        self.addCleanup(p.stop)

    def danh_gia(self, w, luu_tru=(), xu_ly=(), studio=(), profiles=(KENH_A, KENH_B, KENH_Y), items=(), active=None):
        return dp.danh_gia_quy_trinh(w, active, list(profiles), list(items), {"luu_tru": list(luu_tru), "xu_ly": list(xu_ly), "studio": list(studio)})

    def du(self):
        """Đủ ba khâu tự động và đang có việc: lấy video bật, việc «Chạy quy trình» bật (lịch tự chạy duy nhất của quy trình từ 29/11/2026), việc đăng bật
        và có thành phẩm chờ."""
        self.tp = {**TP_RONG, "cho_dang": [{"id": "t1"}]}
        return dict(luu_tru=[viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, lan=lan(ket_qua={"luu": 2, "bo_qua": 0}))],
                    xu_ly=[viec("x1", "chay_quy_trinh", {"workflow_id": "w1"})],
                    studio=[viec("d1", "dang_thanh_pham", {"quy_trinh": "QT 1", "dich_ids": ["x"]}, lan=lan(ket_qua={"xep": 1, "loi": []}))])


class KenhNguonTest(Nen):
    def test_khop_ten_doi_ten_theo_kho_ca_nen_tang_va_danh_sach_cu(self):
        w = qt(sources=["Bilibili/Kênh A", "Bilibili/Kênh B", "YouTube", "Bilibili/Chưa lưu"], crawl={"profiles": [{"id": "pa"}, {"id": "da-xoa", "name": "(đã xoá)"}]})
        items = [{"id": "v1", "platform": "Bilibili", "channel": "Kênh B", "profile_id": "pb"}]
        ra = dp.kenh_nguon(w, [KENH_A, KENH_B, KENH_Y], items)
        self.assertEqual([(k["nguon"], k["profile"] and k["profile"]["id"]) for k in ra],
                         [("Bilibili/Kênh A", "pa"), ("Bilibili/Kênh B", "pb"), ("YouTube/Kênh Y", "py"), ("Bilibili/Chưa lưu", None)])


class KhauLayVideoTest(Nen):
    def khau(self, w=None, **k):
        return self.danh_gia(w or qt(), **{**self.du(), **k})["khau"][0]

    def test_chua_co_viec_thi_cho_va_goi_y_tao_viec_dien_san_kenh(self):
        k = self.khau(luu_tru=[])
        self.assertEqual(k["trang_thai"], "cho")
        self.assertIn("Chưa có việc lấy video cho kênh Kênh A", k["ly_do"][0])
        tao = [h for h in k["hanh_dong"] if h["kieu"] == "tao_viec"][0]
        self.assertEqual((tao["tang"], tao["loai"], tao["tham_so"]["profile_id"]), ("luu_tru", "crawl_mot_kenh", "pa"))
        self.assertEqual(tao["ten"], "QT 1 · Bilibili Kênh A")          # quy ước tên "<quy trình> · <chi tiết>" (tang/services/ten_viec.py)
        self.assertFalse(k["tu_dong"])

    def test_viec_tat_thi_cho_kenh_chua_luu_thi_cho_va_khong_tu_dong(self):
        k = self.khau(luu_tru=[viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, bat=False)])
        self.assertEqual((k["trang_thai"], k["tu_dong"]), ("cho", False))
        self.assertIn("đang tắt", k["ly_do"][0])
        k = self.khau(w=qt(sources=["Bilibili/Chưa lưu"]))
        self.assertIn("chưa có trong Kênh đã lưu", k["ly_do"][0])
        self.assertFalse(k["tu_dong"])

    def test_kenh_nguon_cu_chua_luu_ma_kenh_khac_van_tu_lay_thi_chi_ghi_chu(self):
        """Đã gặp 09/12/2026 («Thơ Phạm Review»): kênh nguồn cũ đã xoá khỏi Kênh đã lưu (video của nó xử lý và dọn hết), kênh mới vẫn tự lấy video, mà
        khâu Lấy video vẫn "Đang chờ" và quy trình "Thiếu 1 khâu"."""
        w = qt(sources=["Bilibili/Kênh A", "Bilibili/Kênh cũ"])
        k = self.khau(w=w)
        self.assertEqual((k["trang_thai"], k["tu_dong"], k["hanh_dong"]), ("tot", True, []))
        self.assertIn("Bilibili/Kênh cũ không có trong Kênh đã lưu", k["ly_do"][0])
        k = self.khau(w=w, luu_tru=[viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, bat=False)])     # không còn kênh nào tự lấy: Đang chờ như cũ
        self.assertEqual((k["trang_thai"], k["tu_dong"]), ("cho", False))
        self.assertTrue(any("Kênh Bilibili/Kênh cũ chưa có trong Kênh đã lưu" in x for x in k["ly_do"]))
        self.assertEqual([h["nhan"] for h in k["hanh_dong"]].count("Mở Kênh đã lưu"), 1)

    def test_lan_chay_loi_thi_loi(self):
        k = self.khau(luu_tru=[viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, lan=lan("loi", loi="412 Bilibili chặn"))])
        self.assertEqual(k["trang_thai"], "loi")
        self.assertIn("412 Bilibili chặn", k["ly_do"][0])

    def test_kenh_het_video_moi_va_kho_het_video_thi_cho(self):
        can = [viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, lan=lan(ket_qua={"luu": 0, "bo_qua": 10}))]
        k = self.khau(w=qt(stats={"pending": 0, "failed": 0}), luu_tru=can)
        self.assertEqual(k["trang_thai"], "cho")
        self.assertIn("Kênh không có video mới", k["ly_do"][0])
        self.assertEqual(self.khau(luu_tru=can)["trang_thai"], "tot")       # vẫn còn 3 video chờ: chưa phải lo

    def test_bi_gioi_han_ton_hay_o_day_chan_thi_noi_dung_ly_do(self):
        """Đã gặp 28/11/2026: việc lấy video bị giới hạn tồn chặn (lưu 0) mà Điều phối ghi "Kênh không có video mới", làm người xem tưởng kênh cạn."""
        for tt, chu in (("du_video_kho", "giới hạn tồn Kho"), ("o_dia_day", "ổ chứa Kho gần đầy")):
            can = [viec("c1", "crawl_mot_kenh", {"profile_id": "pa", "tu_bo_sung": True},
                        lan=lan(ket_qua={"trang_thai": tt, "ghi_chu": "Quy trình «QT 2» còn 5 video chưa xử lý."}))]
            k = self.khau(w=qt(stats={"pending": 0, "failed": 0}), luu_tru=can)
            self.assertEqual(k["trang_thai"], "cho")
            self.assertIn(chu, k["ly_do"][0])
            self.assertIn("QT 2", k["ly_do"][0])
            self.assertNotIn("Kênh không có video mới", " ".join(k["ly_do"]))

    def test_du_viec_va_con_video_thi_tot(self):
        k = self.khau()
        self.assertEqual((k["trang_thai"], k["tu_dong"], k["ly_do"]), ("tot", True, []))


class KhauXuLyTest(Nen):
    def khau(self, w, active=None):
        return self.danh_gia(w, active=active, **self.du())["khau"][1]

    def test_video_het_luot_va_lan_chay_loi_thi_loi(self):
        self.assertEqual(self.khau(qt(stats={"pending": 1, "failed": 2}))["trang_thai"], "loi")
        h = [{"id": "r", "status": "done", "started_at": 1, "ok": 0, "failed": 1, "items": [{"status": "error", "error": "AI dịch lỗi"}]}]
        k = self.khau(qt(history=h))
        self.assertEqual(k["trang_thai"], "loi")
        self.assertIn("AI dịch lỗi", k["ly_do"][0])

    def test_viec_lich_tat_hoac_chua_co_thi_cho_het_video_thi_nghi(self):
        d = self.du()
        d["xu_ly"] = [viec("x1", "chay_quy_trinh", {"workflow_id": "w1"}, bat=False)]
        k = self.danh_gia(qt(), **d)["khau"][1]
        self.assertEqual(k["trang_thai"], "cho")
        self.assertTrue(any("đang tắt" in x for x in k["ly_do"]))
        self.assertEqual((k["hanh_dong"][0]["kieu"], k["hanh_dong"][0]["id"]), ("sua_viec", "x1"))         # bật đúng việc lịch đó
        d["xu_ly"] = []
        k = self.danh_gia(qt(), **d)["khau"][1]
        self.assertEqual(k["trang_thai"], "cho")
        self.assertTrue(any("chưa có việc lịch" in x for x in k["ly_do"]))
        k = self.khau(qt(stats={"pending": 0, "failed": 0}))
        self.assertEqual(k["trang_thai"], "nghi")
        self.assertIn("đang chờ khâu Lấy video", k["ly_do"][0])

    def test_dang_chay_thi_tot_va_ghi_video_dang_lam(self):
        run = {"items": [{"status": "running", "title": "Video X", "stage": "Đang dịch"}]}
        k = self.khau(qt(run=run, stats={"pending": 0}), active="w1")
        self.assertEqual(k["trang_thai"], "tot")
        self.assertIn("Video X", k["tom_tat"])

    def test_lan_chay_da_xong_khong_tinh_la_dang_chay(self):
        # Lỗi thật 26/11/2026: lần chạy tự động kết thúc ngay ("đủ thành phẩm chờ đăng") vẫn hiện "Đang xử lý" vì chỉ xét có `run` hay không
        for st in ("done", "cancelled", "queued"):
            k = self.khau(qt(run={"status": st, "items": []}))
            self.assertFalse(k["so"]["dang_chay"], st)
        k = self.khau(qt(run={"status": "running", "items": []}))
        self.assertTrue(k["so"]["dang_chay"])

    def test_chi_viec_chay_quy_trinh_moi_tinh_la_tu_chay(self):
        # Lịch riêng của quy trình không còn chạy (29/11/2026, `quy_trinh._tick`): còn bật mà không có việc lịch thì vẫn là KHÔNG tự chạy
        d = self.du()
        k = self.danh_gia(qt(schedule={"enabled": True, "every_hours": 4, "next_run": 2_000_000_000}), **{**d, "xu_ly": []})["khau"][1]
        self.assertEqual((k["trang_thai"], k["tu_dong"]), ("cho", False))
        k = self.danh_gia(qt(schedule={"enabled": False}), **d)["khau"][1]
        self.assertEqual((k["trang_thai"], k["tu_dong"]), ("tot", True))
        self.assertIn("chạy kế tiếp", k["tom_tat"])                                             # giờ chạy kế tiếp lấy từ việc lịch
        self.assertEqual([v["id"] for v in k["viec"]], ["x1"])                                   # không còn dòng "lịch riêng của quy trình"

    def test_tam_dung_ghi_tu_luc_nao_khong_ghi_chay_ke_tiep(self):
        # Trước 09/12/2026 quy trình tạm dừng vẫn ghi "chạy kế tiếp 11:57" dù tới giờ việc lịch không xử lý gì
        k = self.khau(qt(tam_dung={"luc": 1_900_000_000}))
        self.assertEqual(k["trang_thai"], "cho")
        self.assertTrue(k["so"]["tam_dung"])
        self.assertIn("tạm dừng từ", k["tom_tat"])
        self.assertNotIn("chạy kế tiếp", k["tom_tat"])
        self.assertFalse(self.khau(qt())["so"]["tam_dung"])


class KhauDangTest(Nen):
    def khau(self, studio, tp=None):
        d = self.du()
        self.tp = {**TP_RONG, **(tp or {})}
        return self.danh_gia(qt(), luu_tru=d["luu_tru"], studio=studio)["khau"][2]

    def test_chua_co_viec_dang_thi_cho_va_goi_y_khong_tu_bat(self):
        k = self.khau([], {"cho_dang": [{"id": "t1"}]})
        self.assertEqual(k["trang_thai"], "cho")
        self.assertIn("1 thành phẩm đang chờ mà không ai đăng", k["ly_do"][0])
        tao = k["hanh_dong"][0]
        self.assertEqual((tao["tang"], tao["loai"], tao["tham_so"]["quy_trinh"], tao["tham_so"]["dich_ids"]), ("studio", "dang_thanh_pham", "QT 1", []))
        self.assertEqual(tao["ten"], "QT 1")

    def test_viec_loc_quy_trinh_khac_khong_tinh_viec_khong_loc_thi_tinh(self):
        khac = viec("d1", "dang_thanh_pham", {"quy_trinh": "QT khác"})
        self.assertEqual(self.khau([khac], {"cho_dang": [{"id": "t"}]})["trang_thai"], "cho")
        moi = viec("d2", "dang_thanh_pham", {"quy_trinh": ""})
        self.assertEqual(self.khau([moi], {"cho_dang": [{"id": "t"}]})["trang_thai"], "tot")

    def test_loi_dang_va_lan_chay_loi_thi_loi(self):
        ok = viec("d1", "dang_thanh_pham", {"quy_trinh": "QT 1"}, lan=lan(ket_qua={"xep": 0, "loi": ["t1: hết phiên"]}))
        self.assertIn("hết phiên", self.khau([ok], {"cho_dang": [{"id": "t"}]})["ly_do"][0])
        k = self.khau([viec("d1", "dang_thanh_pham", {"quy_trinh": "QT 1"})], {"loi_dang": [{"id": "t9", "title": "Video lỗi"}]})
        self.assertEqual(k["trang_thai"], "loi")
        self.assertIn("library.html?open=t9", k["hanh_dong"][0]["href"])

    def test_chua_du_dieu_kien_thi_cho_khong_co_thanh_pham_thi_nghi(self):
        d1 = [viec("d1", "dang_thanh_pham", {"quy_trinh": "QT 1"})]
        k = self.khau(d1, {"chua_du": [({"id": "t2"}, ["Thiếu bước Ảnh bìa"])]})
        self.assertEqual(k["trang_thai"], "cho")
        self.assertIn("Thiếu bước Ảnh bìa", k["ly_do"][0])
        k = self.khau(d1)
        self.assertEqual(k["trang_thai"], "nghi")
        self.assertIn("Không có thành phẩm chờ đăng", k["ly_do"][0])


class QuyTrinhLonTest(Nen):
    def test_nghi_khong_keo_ca_quy_trinh_va_khau_te_nhat_thang(self):
        d = self.du()
        self.tp = dict(TP_RONG)                        # khâu Đăng nghỉ vì chưa có thành phẩm, nhưng khâu Xử lý còn 3 video
        q = self.danh_gia(qt(), luu_tru=d["luu_tru"], xu_ly=d["xu_ly"], studio=d["studio"])
        self.assertEqual([k["trang_thai"] for k in q["khau"]], ["tot", "tot", "nghi"])
        self.assertEqual(q["trang_thai"], "tot")
        self.assertTrue(q["ly_do"].startswith("Đang chạy tốt"))
        self.assertEqual(q["tu_dong"], {"du": True, "thieu": []})
        q = self.danh_gia(qt(), xu_ly=d["xu_ly"], studio=d["studio"])  # không có việc lấy video
        self.assertEqual(q["trang_thai"], "cho")
        self.assertTrue(q["ly_do"].startswith("Lấy video vào Kho: Chưa có việc lấy video"))
        self.assertEqual(q["tu_dong"]["thieu"], ["Lấy video vào Kho"])

    def test_khau_nghen_gan_dau_ra_truoc_loi_truoc_cho_bo_khau_dang_chay(self):
        """Đã gặp 09/12/2026: «Thơ Phạm Review» tạm dừng (9 video chờ, 0 chờ đăng) mà nhãn "Điểm nghẽn" và lý do của quy trình nằm ở khâu Lấy video."""
        d = self.du()
        q = self.danh_gia(qt(sources=["Bilibili/Chưa lưu"], tam_dung={"luc": 1_900_000_000}), **d)   # Lấy video và Xử lý cùng Đang chờ
        self.assertEqual([k["trang_thai"] for k in q["khau"]], ["cho", "cho", "tot"])
        self.assertEqual(q["nghen"], "xu_ly")
        self.assertTrue(q["ly_do"].startswith("Xử lý video: Quy trình đang tạm dừng"))
        loi = {**d, "luu_tru": [viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, lan=lan("loi", loi="412"))]}
        q = self.danh_gia(qt(tam_dung={"luc": 1}), **loi)                                       # Lỗi thắng Đang chờ dù ở khâu trước
        self.assertEqual((q["trang_thai"], q["nghen"]), ("loi", "lay_video"))
        q = self.danh_gia(qt(tam_dung={"luc": 1}, run={"status": "running", "items": []}), **d)
        self.assertEqual((q["trang_thai"], q["nghen"]), ("cho", None))                          # khâu đang chạy không là điểm nghẽn
        self.assertTrue(q["ly_do"].startswith("Xử lý video: Quy trình đang tạm dừng"))           # nhưng vẫn là lý do của cả quy trình
        self.assertEqual(self.danh_gia(qt(), **d)["nghen"], None)

    def test_bang_xep_loi_truoc_dem_va_viec_le(self):
        w_loi = qt(id="w2", name="B lỗi", stats={"pending": 1, "failed": 1})
        w_tot = qt(id="w1", name="A tốt")
        tat_ca = {"luu_tru": [viec("c1", "crawl_mot_kenh", {"profile_id": "pa"}, lan=lan(ket_qua={"luu": 1})),
                              viec("c9", "crawl_mot_kenh", {"profile_id": "py"})],         # kênh Y không thuộc quy trình nào
                  "xu_ly": [viec("x1", "chay_quy_trinh", {"workflow_id": "w1"})], "studio": [viec("d1", "dang_thanh_pham", {"quy_trinh": ""})]}
        self.tp = {**TP_RONG, "cho_dang": [{"id": "t"}]}
        with mock.patch("backend.tu_dong_hoa.services.quy_trinh.get_overview", return_value={"workflows": [w_tot, w_loi], "active": None}), \
                mock.patch.object(dp.lich_tang, "danh_sach", side_effect=lambda t: [dict(v) for v in tat_ca[t]]), \
                mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=[KENH_A, KENH_Y]), \
                mock.patch("backend.kho_video.services.kho.list_items", return_value=[]):
            b = dp.bang()
        self.assertEqual([q["ten"] for q in b["quy_trinh"]], ["B lỗi", "A tốt"])
        self.assertEqual(b["dem"], {"tot": 1, "cho": 0, "loi": 1})
        self.assertEqual([v["id"] for v in b["viec_le"]], ["c9"])
        self.assertEqual(b["viec_le"][0]["tang"], "luu_tru")


if __name__ == "__main__":
    unittest.main()
