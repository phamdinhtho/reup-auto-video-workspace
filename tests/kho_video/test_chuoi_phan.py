"""Series nhiều phần (kho_video/services/chuoi_phan.py): nhận diện "Phần N", so khớp series theo kênh nguồn, bảng mới, lời nhắc AI và nối vào bước viết tên.
Mọi thứ trong thư mục tạm; AI được giả (không gọi chat web)."""

from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from backend.ai.services import dich
from backend.database import csdl_chinh
from backend.kho_video.services import chuoi_phan
from backend.tu_dong_hoa.services import quy_trinh


class TachPhanTest(unittest.TestCase):
    def test_nhan_ra_cac_dang_so_phan(self):
        ca = [
            ("Tên truyện - Phần 1", ("Tên truyện", 1)),
            ("[Phần 2] Tên truyện", ("Tên truyện", 2)),
            ("Tên truyện phan 3 hay lắm", ("Tên truyện hay lắm", 3)),
            ("Truyện Part 3/10", ("Truyện", 3)),
            ("Truyện EP04", ("Truyện", 4)),
            ("Truyện Tập 5: cao trào", ("Truyện cao trào", 5)),
            ("斗罗大陆 第2集", ("斗罗大陆", 2)),
            ("第十二集 重生之路", ("重生之路", 12)),
            ("第二十集 反击", ("反击", 20)),
            ("重生之路 P7", ("重生之路", 7)),
            ("Tên truyện (2)", ("Tên truyện", 2)),
            ("Tên truyện #6", ("Tên truyện", 6)),
        ]
        for tieu_de, mong_doi in ca:
            with self.subTest(tieu_de):
                self.assertEqual(chuoi_phan.tach_phan(tieu_de), mong_doi)

    def test_khong_nham_voi_so_khong_phai_so_phan(self):
        for tieu_de in ["Chuyện năm 2024", "Step 2 của tôi", "Upgrade P2P nhanh", "Phần 0", "Phần 1000", "Không có số", "", None, "Mã (2024)"]:
            with self.subTest(tieu_de):
                self.assertIsNone(chuoi_phan.tach_phan(tieu_de)[1])

    def test_ten_chi_co_so_phan_thi_giu_nguyen_ten(self):
        self.assertEqual(chuoi_phan.tach_phan("Tập 5"), ("Tập 5", 5))

    def test_ghep_ten_gioi_han_do_dai_va_giu_so_phan(self):
        self.assertEqual(chuoi_phan.ghep_ten("Đại chiến", 2), "Đại chiến (Phần 2)")              # nhãn phần ở CUỐI trong ngoặc (08/12/2026)
        self.assertEqual(chuoi_phan.ghep_ten("Đại chiến", 2, "Phần 2/3"), "Đại chiến (Phần 2/3)")
        dai = chuoi_phan.ghep_ten("x" * 300, 12)
        self.assertEqual(len(dai), chuoi_phan.TEN_TOI_DA)
        self.assertTrue(dai.endswith("x (Phần 12)"))
        self.assertEqual(chuoi_phan.ghep_ten("  - Đại chiến -  ", 3), "Đại chiến (Phần 3)")
        self.assertEqual(chuoi_phan.ghep_ten("", 3), "Phần 3")

    def test_ghep_ten_dai_cat_o_ranh_gioi_y(self):
        """Lỗi thật 08/12/2026: tên bị cắt cụt "..., bản thân và". Tên dài được cắt ở dấu ngắt câu, nhãn phần luôn còn nguyên ở cuối."""
        ten = "Cả thế giới xuyên không vào cáp treo sinh tồn, mỗi lần lên cấp, bản thân và cáp treo đều được chọn một trong ba cơ hội quyết định sống chết"
        kq = chuoi_phan.ghep_ten(ten, 1, "Phần 1 - 2/2")
        self.assertLessEqual(len(kq), chuoi_phan.TEN_TOI_DA)
        self.assertTrue(kq.endswith(" (Phần 1 - 2/2)"))
        self.assertFalse(kq[: -len(" (Phần 1 - 2/2)")].endswith((" và", ",", " của")))

    def test_cat_gon(self):
        c = chuoi_phan.cat_gon
        self.assertEqual(c("  ngắn   gọn ", 50), "ngắn gọn")
        self.assertEqual(c("Cả thế giới xuyên không vào cáp treo sinh tồn, mỗi lần lên cấp, bản thân", 60),
                         "Cả thế giới xuyên không vào cáp treo sinh tồn", "ưu tiên dấu phẩy khi còn giữ được từ 60% độ dài")
        self.assertEqual(c("Một câu dài với từ nối và", 20), "Một câu dài", "bỏ từ nối treo ở cuối")
        self.assertEqual(c("x" * 30, 20), "x" * 20, "không có chỗ ngắt thì cắt đúng độ dài")
        self.assertEqual(c(None, 10), "")

    def test_nhan_cuoi_va_tach_nhan(self):
        self.assertEqual(chuoi_phan.nhan_cuoi("Đại chiến (Phần 2)"), (2, "Phần 2"))
        self.assertEqual(chuoi_phan.nhan_cuoi("Tên (Phần 2/3)"), (2, "Phần 2/3"))
        self.assertEqual(chuoi_phan.nhan_cuoi("Cháu (Phần 1 - 2/2)"), (1, "Phần 1 - 2/2"))
        for khong in ["Tên phim", "Phần 2 - Đại chiến", "Mã (2024)", "", None]:
            self.assertIsNone(chuoi_phan.nhan_cuoi(khong))
        t = chuoi_phan.tach_nhan
        self.assertEqual(t("Đại chiến (Phần 2)"), ("Đại chiến", "Phần 2"))
        self.assertEqual(t("Cháu (Phần 1 - 2/2)"), ("Cháu", "Phần 1 - 2/2"))
        self.assertEqual(t("Phần 2 - Đại chiến"), ("Đại chiến", "Phần 2"), "kiểu 20/11–08/12/2026 vẫn đọc được")
        self.assertEqual(t("Phần 1 (2/2) - Cháu"), ("Cháu", "Phần 1 - 2/2"))
        self.assertEqual(t("Mã (2024)"), ("Mã (2024)", ""))
        self.assertEqual(t(""), ("", ""))

    def test_ten_series_toi_da_chua_cho_nhan(self):
        self.assertEqual(chuoi_phan.ten_series_toi_da("Phần 1"), chuoi_phan.TEN_NEN - len(" (Phần 1)"))
        self.assertEqual(chuoi_phan.ten_series_toi_da("x" * 80), 40, "không bao giờ dưới 40 ký tự")

    def test_ten_kieu_moi_van_tach_dung_so_phan(self):
        """Tên series có số phần RIÊNG của bộ phim: nhãn phần của video nằm trong ngoặc ở cuối nên `tach_phan` đọc đúng số của video, không nhầm số của phim."""
        self.assertEqual(chuoi_phan.tach_phan("Đại chiến (Phần 2)"), ("Đại chiến", 2))
        self.assertEqual(chuoi_phan.tach_phan("Đại chiến (Phần 2/3)"), ("Đại chiến", 2))
        self.assertEqual(chuoi_phan.tach_phan("Cháu (Phần 1 - 2/2)"), ("Cháu", 1))
        self.assertEqual(chuoi_phan.tach_phan("Phần 2 - Đại chiến"), ("Đại chiến", 2), "kiểu 20/11–08/12/2026 vẫn đọc được")
        self.assertEqual(chuoi_phan.tach_phan(chuoi_phan.ghep_ten("Tro Tàn Cửu Châu Phần 32", 1)), ("Tro Tàn Cửu Châu Phần 32", 1))

    def test_dua_phan_xuong_cuoi_doi_ten_kieu_cu(self):
        d = chuoi_phan.dua_phan_xuong_cuoi
        self.assertEqual(d("Đại chiến - Phần 2"), "Đại chiến (Phần 2)", "kiểu trước 20/11/2026")
        self.assertEqual(d("Phần 2 - Đại chiến"), "Đại chiến (Phần 2)", "kiểu 20/11–08/12/2026")
        self.assertEqual(d("Tro Tàn Cửu Châu Phần 32 - Phần 1"), "Tro Tàn Cửu Châu Phần 32 (Phần 1)")
        self.assertEqual(d("Phần 1 - Tro Tàn Cửu Châu Phần 32"), "Tro Tàn Cửu Châu Phần 32 (Phần 1)")
        self.assertEqual(d("Tên phim – Phần 2/3"), "Tên phim (Phần 2/3)")
        self.assertEqual(d("Phần 2/3 - Tên phim"), "Tên phim (Phần 2/3)")
        self.assertEqual(d("Phần 1 (2/2) - Cháu Hoàng Đế"), "Cháu Hoàng Đế (Phần 1 - 2/2)")
        for giu in ["Đại chiến (Phần 2)", "Tro Tàn Cửu Châu Phần 32", "Một video bình thường", "Chuyện năm 2024", "", "Phần 2"]:
            self.assertEqual(d(giu), giu)
        self.assertEqual(d(None), "")

    def test_do_giong(self):
        self.assertGreaterEqual(chuoi_phan.do_giong("Tên Truyện, Hay!", "tên truyện hay"), 0.99)
        self.assertGreaterEqual(chuoi_phan.do_giong("Đấu La Đại Lục", "Đấu La Đại Lục: Bản đặc biệt"), chuoi_phan.NGUONG_GIONG)
        self.assertLess(chuoi_phan.do_giong("Đấu La Đại Lục", "Hoàng đế trọng sinh"), chuoi_phan.NGUONG_GIONG)
        self.assertEqual(chuoi_phan.do_giong("", "abc"), 0.0)


class NenSeries(unittest.TestCase):
    def setUp(self):
        self.thu_muc = Path(tempfile.mkdtemp(prefix="series-"))
        self.ban_va = [mock.patch.object(csdl_chinh, "DB_FILE", self.thu_muc / "autoreup.db"), mock.patch.object(csdl_chinh, "THU_MUC_DU_LIEU", self.thu_muc),
                       mock.patch.object(csdl_chinh, "_da_khoi_tao", set()),
                       mock.patch.object(chuoi_phan, "_muc_con", lambda muc_id: muc_id not in self.da_mat)]
        self.da_mat: set = set()
        for b in self.ban_va:
            b.start()

    def tearDown(self):
        for b in reversed(self.ban_va):
            b.stop()

    @staticmethod
    def muc(ma, kenh="Kênh A", nen_tang="Bilibili"):
        return {"id": ma, "platform": nen_tang, "channel": kenh}

    def sql(self, cau, *tham):
        csdl_chinh.ket_noi().close()                          # bảo đảm DB tạm và các bảng đã được tạo, kể cả khi nhánh test chưa chạm tới DB
        db = sqlite3.connect(str(self.thu_muc / "autoreup.db"))
        try:
            return db.execute(cau, tham).fetchall()
        finally:
            db.close()


class BangSeriesTest(NenSeries):
    def phan1(self):
        return chuoi_phan.ghi_phan(self.muc("v1"), "Truyện X - Phần 1", 1, "Hành trình X", "Hành trình X - Phần 1")

    def test_phan_dau_tao_series_moi(self):
        c = self.phan1()
        self.assertEqual(c["ten_moi"], "Hành trình X")
        self.assertEqual(self.sql("SELECT ten_goc, ten_moi, nen_tang, ten_kenh FROM chuoi_phan"), [("Truyện X", "Hành trình X", "Bilibili", "Kênh A")])
        self.assertEqual(self.sql("SELECT so_phan, muc_id, ten_goc_day_du, ten_moi_day_du FROM chuoi_phan_muc"), [(1, "v1", "Truyện X - Phần 1", "Hành trình X - Phần 1")])

    def test_phan_sau_cung_kenh_va_ten_giong_thi_noi_tiep(self):
        c1 = self.phan1()
        tim = chuoi_phan.tim_chuoi(self.muc("v2"), "Truyện X", 2)
        self.assertEqual(tim["id"], c1["id"])
        self.assertEqual(tim["ten_moi"], "Hành trình X")             # tên series của phần 1 đã chỉnh sửa
        c2 = chuoi_phan.ghi_phan(self.muc("v2"), "Truyện X - Phần 2", 2, "KHÔNG DÙNG", "Hành trình X - Phần 2")
        self.assertEqual(c2["id"], c1["id"])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 1)
        self.assertEqual(self.sql("SELECT so_phan FROM chuoi_phan_muc ORDER BY so_phan"), [(1,), (2,)])

    def test_khac_kenh_hoac_ten_khong_giong_thi_khong_noi(self):
        self.phan1()
        self.assertIsNone(chuoi_phan.tim_chuoi(self.muc("v2", kenh="Kênh B"), "Truyện X", 2))
        self.assertIsNone(chuoi_phan.tim_chuoi(self.muc("v3", nen_tang="YouTube"), "Truyện X", 2))
        self.assertIsNone(chuoi_phan.tim_chuoi(self.muc("v4"), "Hoàng đế trọng sinh", 2))
        c = chuoi_phan.ghi_phan(self.muc("v4"), "Hoàng đế trọng sinh - Phần 2", 2, "Hoàng đế", "Hoàng đế - Phần 2")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 2)           # mở series riêng, vẫn nhớ để Phần 3 nối vào
        self.assertEqual(chuoi_phan.tim_chuoi(self.muc("v5"), "Hoàng đế trọng sinh", 3)["id"], c["id"])

    def test_cung_so_phan_da_co_video_khac_thi_la_series_khac(self):
        self.phan1()
        self.assertIsNone(chuoi_phan.tim_chuoi(self.muc("v9"), "Truyện X", 1))           # Phần 1 của series này là video v1 còn trong Kho
        self.da_mat.add("v1")
        self.assertIsNotNone(chuoi_phan.tim_chuoi(self.muc("v9"), "Truyện X", 1))        # v1 đã bị xoá khỏi Kho: nhường chỗ
        chuoi_phan.ghi_phan(self.muc("v9"), "Truyện X - Phần 1", 1, "Hành trình X", "Hành trình X - Phần 1")
        self.assertEqual(self.sql("SELECT muc_id FROM chuoi_phan_muc WHERE so_phan = 1"), [("v9",)])

    def test_ghi_lai_cung_video_khong_nhan_doi_va_giu_series_cu(self):
        c1 = self.phan1()
        c2 = chuoi_phan.ghi_phan(self.muc("v1"), "Truyện X - Phần 1", 1, "Tên khác hẳn", "Tên khác hẳn - Phần 1")
        self.assertEqual(c2["id"], c1["id"])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan_muc")[0][0], 1)
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan")[0][0], "Hành trình X")          # tên series không bị đổi theo lần chạy lại

    def test_dang_ky_tu_ban_luu(self):
        chuoi_phan.dang_ky_tu_ban_luu(self.muc("v1"), "Truyện X - Phần 1", "Hành trình X - Phần 1")
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan")[0][0], "Hành trình X")
        chuoi_phan.dang_ky_tu_ban_luu(self.muc("v7"), "Tên cũ - Phần 1", "Tên viết từ trước khi có tính năng")      # bản nhớ chưa có "Phần N"
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan WHERE ten_goc = 'Tên cũ'")[0][0], "Tên viết từ trước khi có tính năng")
        chuoi_phan.dang_ky_tu_ban_luu(self.muc("v8"), "Không có số phần", "Tên mới")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 2)

    def test_chuoi_cua_muc_theo_video_goc_hoac_thanh_pham_cua_no(self):
        c1 = self.phan1()
        chuoi_phan.ghi_phan(self.muc("v2"), "Truyện X - Phần 2", 2, "x", "Hành trình X - Phần 2")
        goc = chuoi_phan.chuoi_cua_muc({"id": "v2"})
        self.assertEqual((goc["id"], goc["ten_moi"], goc["so_phan"]), (c1["id"], "Hành trình X", 2))
        sp = chuoi_phan.chuoi_cua_muc({"id": "p9", "product": {"workflow": "QT", "source_id": "v1"}})     # series ghi theo video gốc, thành phẩm tra ngược
        self.assertEqual((sp["id"], sp["so_phan"]), (c1["id"], 1))
        self.assertIsNone(chuoi_phan.chuoi_cua_muc({"id": "khong-co"}))
        self.assertIsNone(chuoi_phan.chuoi_cua_muc({"id": "p8", "product": {"source_id": "khong-co"}}))
        self.assertIsNone(chuoi_phan.chuoi_cua_muc({}))

    def test_ten_danh_sach_phat_la_ten_series_va_bi_cat_150(self):
        c1 = self.phan1()
        self.assertEqual(chuoi_phan.ten_danh_sach_phat({"id": "v1"}), {"chuoi_id": c1["id"], "ten": "Hành trình X"})
        self.assertIsNone(chuoi_phan.ten_danh_sach_phat({"id": "khong-co"}))
        chuoi_phan.ghi_phan(self.muc("d1", kenh="Kênh D"), "Dài - Phần 1", 1, "y" * 300, "")
        db = sqlite3.connect(str(self.thu_muc / "autoreup.db"))
        db.execute("UPDATE chuoi_phan SET ten_moi = ? WHERE ten_goc = 'Dài'", ("y" * 300,))
        db.commit()
        db.close()
        self.assertEqual(len(chuoi_phan.ten_danh_sach_phat({"id": "d1"})["ten"]), chuoi_phan.TEN_DS_PHAT_TOI_DA)

    def test_ghi_nho_danh_sach_phat_theo_noi_dang_hien_o_api_va_xoa_theo_series(self):
        c1 = self.phan1()
        chuoi_phan.ghi_ds_phat(c1["id"], "dich1", "Hành trình X")
        chuoi_phan.ghi_ds_phat(c1["id"], "dich1", "Hành trình X (đổi)")           # cùng nơi đăng: cập nhật, không nhân đôi
        chuoi_phan.ghi_ds_phat(c1["id"], "dich2", "Hành trình X")
        self.assertEqual(self.sql("SELECT dich_id, ten FROM chuoi_phan_ds_phat ORDER BY dich_id"), [("dich1", "Hành trình X (đổi)"), ("dich2", "Hành trình X")])
        ds = chuoi_phan.danh_sach_phat()[0]["series"][0]["ds_phat"]
        self.assertEqual([(d["dich_id"], d["ten"]) for d in ds], [("dich1", "Hành trình X (đổi)"), ("dich2", "Hành trình X")])
        chuoi_phan.xoa(c1["id"])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan_ds_phat")[0][0], 0)       # xoá series xoá luôn ghi nhớ (ON DELETE CASCADE)

    def test_danh_sach_phat_theo_kenh_doi_ten_va_xoa(self):
        c1 = self.phan1()
        chuoi_phan.ghi_phan(self.muc("v2"), "Truyện X - Phần 2", 2, "x", "Hành trình X - Phần 2")
        chuoi_phan.ghi_phan(self.muc("b1", kenh="Kênh B"), "Chuyện Y - Phần 1", 1, "Chuyện Y mới", "Chuyện Y mới - Phần 1")
        self.da_mat.add("v2")
        ds = chuoi_phan.danh_sach_phat()
        self.assertEqual([k["ten_kenh"] for k in ds], ["Kênh A", "Kênh B"])
        phan = ds[0]["series"][0]["phan"]
        self.assertEqual([(p["so_phan"], p["con_trong_kho"]) for p in phan], [(1, True), (2, False)])
        self.assertEqual(len(chuoi_phan.danh_sach_phat(ds[1]["kenh"])), 1)
        self.assertTrue(chuoi_phan.doi_ten(c1["id"], "  Tên   mới  "))
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan WHERE id = ?", c1["id"])[0][0], "Tên mới")
        with self.assertRaises(ValueError):
            chuoi_phan.doi_ten(c1["id"], "   ")
        self.assertFalse(chuoi_phan.doi_ten("khong-co", "x"))
        self.assertTrue(chuoi_phan.xoa(c1["id"]))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan_muc WHERE chuoi_id = ?", c1["id"])[0][0], 0)       # xoá cả danh sách phần (ON DELETE CASCADE)
        self.assertFalse(chuoi_phan.xoa(c1["id"]))


class QuetKhoTest(NenSeries):
    """`quet_kho`: ghi vào series các video gốc có số phần trong tên gốc và đã viết lại tên; Kho là danh sách giả."""

    @staticmethod
    def video(ma, tieu_de, ten_moi=None, kenh="Kênh A", **them):
        m = {"id": ma, "platform": "Bilibili", "channel": kenh, "title": tieu_de, "added_at": f"2026-11-0{ma[-1]}T10:00:00"}
        if ten_moi:
            m["meta_vi"] = {"key": "k", "title": ten_moi, "desc": "d"}
        m.update(them)
        return m

    def quet(self, kho_gia, thu=False):
        with mock.patch("backend.kho_video.services.kho.list_items", return_value=kho_gia):
            return chuoi_phan.quet_kho(thu)

    def kho_mau(self):
        return [
            self.video("v3", "斗罗大陆 第3集", "Đấu La Tái Xuất - Phần 3"),        # cố ý để phần lớn đứng trước trong danh sách
            self.video("v1", "斗罗大陆 第1集", "Đấu La Tái Xuất - Phần 1"),
            self.video("v2", "斗罗大陆 第2集", "Tên lệch hẳn vì viết riêng từng video"),
            self.video("v4", "斗罗大陆 第4集"),                                      # có số phần nhưng chưa viết lại tên
            self.video("v5", "Video không có số phần", "Tên mới"),
            self.video("p1", "Thành phẩm Phần 1", "x", platform="AutoReup", product={"workflow": "QT"}),
            self.video("e1", "Truyện khác Phần 1", "Tên khác", excluded={"at": "2026-11-05"}),
        ]

    def test_thu_chi_dem_khong_ghi(self):
        tk = self.quet(self.kho_mau(), thu=True)
        self.assertEqual((tk["quet"], tk["thanh_pham"], tk["da_loai_bo"], tk["co_so_phan"], tk["chua_viet_ten"], tk["san_sang"]), (7, 1, 1, 4, 1, 3))
        self.assertEqual(tk["da_ghi"], 0)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 0)

    def test_quet_ghi_theo_thu_tu_phan_va_chay_lai_khong_nhan_doi(self):
        tk = self.quet(self.kho_mau())
        self.assertEqual((tk["da_ghi"], tk["loi"], tk["series_moi"], tk["phan_moi"]), (3, 0, 1, 3))
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan"), [("Đấu La Tái Xuất",)])           # phần 1 tạo series dù phần 3 đứng trước trong danh sách
        self.assertEqual(self.sql("SELECT so_phan, muc_id FROM chuoi_phan_muc ORDER BY so_phan"), [(1, "v1"), (2, "v2"), (3, "v3")])
        lai = self.quet(self.kho_mau())
        self.assertEqual((lai["series_moi"], lai["phan_moi"]), (0, 0))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan_muc")[0][0], 3)

    def test_mot_video_loi_khong_dung_ca_luot_quet(self):
        that = chuoi_phan.dang_ky_tu_ban_luu

        def hong_voi_v2(item, a, b):
            if item["id"] == "v2":
                raise sqlite3.OperationalError("hỏng")
            return that(item, a, b)

        with mock.patch.object(chuoi_phan, "dang_ky_tu_ban_luu", hong_voi_v2):
            tk = self.quet(self.kho_mau())
        self.assertEqual((tk["da_ghi"], tk["loi"]), (2, 1))


class LoiNhacTest(unittest.TestCase):
    def test_khong_co_so_phan_thi_khong_them_gi(self):
        self.assertEqual(dich._loi_nhac_chuoi(None), "")
        self.assertEqual(dich._loi_nhac_chuoi({"so_phan": 0}), "")

    def test_phan_dau_bao_ai_viet_ten_khong_mang_so_phan(self):
        s = dich._loi_nhac_chuoi({"so_phan": 1, "ten_series": None})
        self.assertIn("PART 1", s)
        self.assertIn("WITHOUT any part", s)

    def test_phan_noi_tiep_cho_ai_ten_series_co_dinh(self):
        s = dich._loi_nhac_chuoi({"so_phan": 2, "ten_series": "Hành trình X"})
        self.assertIn("PART 2", s)
        self.assertIn("Hành trình X", s)

    def hoi(self, chuoi):
        loi_nhac = []

        def ask_fn(prompt, done):
            loi_nhac.append(prompt)
            return '```json\n["Hành trình X", "Mô tả.", ["a"]]\n```'

        kq = dich._compose_meta_via(ask_fn, "AI giả", "Hành trình X", "mô tả", ["l"], chuoi=chuoi)
        return kq, loi_nhac

    def test_compose_meta_dua_loi_nhac_series_vao_prompt_va_khong_hoi_lai_khi_ten_co_dinh(self):
        kq, loi_nhac = self.hoi({"so_phan": 2, "ten_series": "Hành trình X"})
        self.assertEqual(kq[0], "Hành trình X")
        self.assertEqual(len(loi_nhac), 1)                         # tên giống tên gốc nhưng là tên series cố định: không hỏi lại
        self.assertIn("SERIES", loi_nhac[0])
        kq, loi_nhac = self.hoi(None)
        self.assertEqual(len(loi_nhac), 2)                         # không phải series: vẫn hỏi lại một lần khi tên còn y nguyên tên gốc như cũ
        self.assertNotIn("SERIES", loi_nhac[0])


class SuaTenPhanTest(NenSeries):
    """Thành phẩm được đổi tên tay (`kho.doi_tieu_de`, 08/12/2026) thì tên đầy đủ của phần đó ở bảng series đổi theo; tên series giữ nguyên."""

    def test_sua_dung_dong_khi_ten_cu_khop(self):
        chuoi_phan.ghi_phan(self.muc("v1"), "Truyện X - Phần 1", 1, "Hành trình X", "Phần 1 - Hành trình X")
        self.assertEqual(chuoi_phan.sua_ten_phan("v1", "Tên mới (Phần 1)", "tên khác"), 0, "tên cũ không khớp thì không sửa")
        self.assertEqual(chuoi_phan.sua_ten_phan("v1", "Tên mới (Phần 1)", "Phần 1 - Hành trình X"), 1)
        self.assertEqual(self.sql("SELECT ten_moi_day_du FROM chuoi_phan_muc"), [("Tên mới (Phần 1)",)])
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan"), [("Hành trình X",)])
        self.assertEqual(chuoi_phan.sua_ten_phan("khong-co", "x"), 0)

    def test_ten_danh_sach_phat_da_tao_giu_qua_lan_doi_ten_series(self):
        chuoi_phan.ghi_phan(self.muc("v1"), "Truyện X - Phần 1", 1, "Tên cũ", "Tên cũ (Phần 1)")
        cid = self.sql("SELECT id FROM chuoi_phan")[0][0]
        self.assertIsNone(chuoi_phan.ten_ds_phat(cid, "d1"))
        self.assertFalse(chuoi_phan.co_ds_phat(cid, "d1"))
        chuoi_phan.ghi_ds_phat(cid, "d1", "Tên cũ")
        self.assertTrue(chuoi_phan.doi_ten(cid, "Tên mới"))
        self.assertEqual(chuoi_phan.ten_ds_phat(cid, "d1"), "Tên cũ", "danh sách phát đã tạo trên YouTube giữ tên cũ")
        self.assertTrue(chuoi_phan.co_ds_phat(cid, "d1"))
        self.assertIsNone(chuoi_phan.ten_ds_phat(cid, "d2"))


class NoiVaoBuocVietTenTest(NenSeries):
    def chay(self, item, tieu_de, ai_tra):
        """Gọi `_ten_theo_chuoi` với AI giả; trả (kết quả, tham số `chuoi` đã đưa cho AI)."""
        da_nhan = {}

        def ai_gia(title, description, genre, note, cues=None, chuoi=None, ten_phim=False):
            da_nhan["chuoi"] = chuoi
            return ai_tra

        with mock.patch.object(quy_trinh, "_translate_meta", ai_gia):
            return quy_trinh._ten_theo_chuoi(item, tieu_de, "mô tả gốc", None, None), da_nhan.get("chuoi")

    def test_khong_co_so_phan_thi_y_nhu_cu(self):
        kq, chuoi = self.chay(self.muc("v1"), "Một video bình thường", ("Tên mới", "Mô tả", ["a"]))
        self.assertEqual(kq, ("Tên mới", "Mô tả", ["a"]))
        self.assertIsNone(chuoi)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 0)

    def test_phan_1_giu_so_phan_va_luu_bang_roi_phan_2_noi_tiep_ten(self):
        kq, chuoi = self.chay(self.muc("v1"), "斗罗大陆 第1集", ("Đấu La Tái Xuất", "Mô tả 1", ["dauLa"]))
        self.assertEqual(kq, ("Đấu La Tái Xuất (Phần 1)", "Mô tả 1", ["dauLa"]))
        self.assertEqual(chuoi, {"so_phan": 1, "ten_series": None, "nhan": "Phần 1"})
        self.assertEqual(self.sql("SELECT ten_goc, ten_moi FROM chuoi_phan"), [("斗罗大陆", "Đấu La Tái Xuất")])

        kq, chuoi = self.chay(self.muc("v2"), "斗罗大陆 第2集", ("Một tên AI tự bịa khác", "Mô tả 2", []))
        self.assertEqual(chuoi, {"so_phan": 2, "ten_series": "Đấu La Tái Xuất", "nhan": "Phần 2"})          # AI được báo tên series đã có
        self.assertEqual(kq[0], "Đấu La Tái Xuất (Phần 2)")                                # tên cuối cùng luôn là tên series + số phần của chính video này
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 1)
        self.assertEqual(self.sql("SELECT so_phan, ten_moi_day_du FROM chuoi_phan_muc ORDER BY so_phan"),
                         [(1, "Đấu La Tái Xuất (Phần 1)"), (2, "Đấu La Tái Xuất (Phần 2)")])

    def test_ai_lo_viet_phan_n_vao_ten_thi_bi_go_roi_ghep_lai(self):
        kq, _ = self.chay(self.muc("v1"), "Truyện X Phần 1", ("Hành trình X - Phần 1", "d", []))
        self.assertEqual(kq[0], "Hành trình X (Phần 1)")
        self.assertEqual(self.sql("SELECT ten_moi FROM chuoi_phan")[0][0], "Hành trình X")

    def test_khong_viet_lai_duoc_thi_giu_nguyen_va_khong_ghi_series(self):
        kq, _ = self.chay(self.muc("v1"), "Truyện X Phần 1", ("Truyện X Phần 1", "d", []))        # rơi về nguyên văn do lỗi dịch
        self.assertEqual(kq[0], "Truyện X Phần 1")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 0)

    def test_loi_bang_series_khong_lam_hong_viec_viet_ten(self):
        with mock.patch.object(chuoi_phan, "tim_chuoi", side_effect=sqlite3.OperationalError("hỏng")), \
                mock.patch.object(chuoi_phan, "ghi_phan", side_effect=sqlite3.OperationalError("hỏng")):
            kq, chuoi = self.chay(self.muc("v1"), "Truyện X Phần 2", ("Hành trình X", "d", []))
        self.assertEqual(kq[0], "Hành trình X (Phần 2)")
        self.assertEqual(chuoi, {"so_phan": 2, "ten_series": None, "nhan": "Phần 2"})


class SeriesCuaCacPhanTest(NenSeries):
    """Các phần của MỘT video dài đã chia tự động (`part_of`) thành một series riêng, tên "<tên series> (Phần k/n)" (danh sách phát YouTube lấy tên series)."""

    def setUp(self):
        super().setUp()
        self.kho: list = []
        self.ban_va.append(mock.patch.object(quy_trinh.lib, "list_items", lambda *a, **k: list(self.kho)))
        self.ban_va[-1].start()

    def phan(self, ma, so_phan, goc="a1", tong=3, kenh="Kênh A"):
        m = {"id": ma, "platform": "Bilibili", "channel": kenh, "part_of": {"source_id": goc, "so_phan": so_phan, "tong": tong}}
        self.kho.append(m)
        return m

    def chay(self, item, tieu_de, ai_tra):
        da_nhan = {}

        def ai_gia(title, description, genre, note, cues=None, chuoi=None, ten_phim=False):
            da_nhan["chuoi"] = chuoi
            return ai_tra

        with mock.patch.object(quy_trinh, "_translate_meta", ai_gia):
            return quy_trinh._ten_theo_chuoi(item, tieu_de, "mô tả", None, None), da_nhan.get("chuoi")

    def test_cac_phan_cung_mot_series_rieng_va_phan_sau_dung_lai_ten_cua_phan_dau(self):
        p1, p2, p3 = self.phan("p1", 1), self.phan("p2", 2), self.phan("p3", 3)
        kq, chuoi = self.chay(p1, "Phim dài tập trọn bộ", ("Hành trình báo thù", "Mô tả", ["a"]))
        self.assertEqual(kq[0], "Hành trình báo thù (Phần 1/3)")
        self.assertEqual(chuoi, {"so_phan": 1, "ten_series": None, "nhan": "Phần 1/3"})
        kq, chuoi = self.chay(p2, "Phim dài tập trọn bộ", ("Một tên khác AI bịa", "Mô tả", []))
        self.assertEqual(chuoi, {"so_phan": 2, "ten_series": "Hành trình báo thù", "nhan": "Phần 2/3"})
        self.assertEqual(kq[0], "Hành trình báo thù (Phần 2/3)")
        kq, _ = self.chay(p3, "Phim dài tập trọn bộ", ("Lại tên khác", "Mô tả", []))
        self.assertEqual(kq[0], "Hành trình báo thù (Phần 3/3)")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 1)
        self.assertEqual(self.sql("SELECT ten_goc FROM chuoi_phan"), [("chia:a1",)])
        self.assertEqual(self.sql("SELECT so_phan, muc_id FROM chuoi_phan_muc ORDER BY so_phan"), [(1, "p1"), (2, "p2"), (3, "p3")])

    def test_chay_lai_phan_dau_van_dung_series_cu_khong_tao_them(self):
        p1, p2 = self.phan("p1", 1, tong=2), self.phan("p2", 2, tong=2)
        self.chay(p1, "Phim", ("Tên series", "d", []))
        self.chay(p2, "Phim", ("x", "d", []))
        kq, chuoi = self.chay(p1, "Phim", ("Tên khác nữa", "d", []))
        self.assertEqual(chuoi, {"so_phan": 1, "ten_series": "Tên series", "nhan": "Phần 1/2"})
        self.assertEqual(kq[0], "Tên series (Phần 1/2)")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 1)

    def test_hai_video_dai_cung_kenh_cung_ten_gan_giong_van_la_hai_series(self):
        a1, a2 = self.phan("a-1", 1, goc="A", tong=2), self.phan("a-2", 2, goc="A", tong=2)
        b1 = self.phan("b-1", 1, goc="B", tong=2)
        self.chay(a1, "Phim dài", ("Phim Alpha", "d", []))
        self.chay(a2, "Phim dài", ("x", "d", []))
        kq, chuoi = self.chay(b1, "Phim dài 2", ("Phim Beta", "d", []))
        self.assertEqual(chuoi, {"so_phan": 1, "ten_series": None, "nhan": "Phần 1/2"}, "không nhập nhầm vào series của video dài khác")
        self.assertEqual(kq[0], "Phim Beta (Phần 1/2)")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 2)

    def test_tien_to_phan_cua_chinh_video_goc_duoc_giu_va_khong_nhap_vao_series_phim(self):
        """Video gốc tên "... Phần 32": nhãn phần chia "(Phần k/n)" ở CUỐI, số 32 của bộ phim vẫn giữ trong tên series."""
        self.chay(self.muc("v32", kenh="Kênh A", nen_tang="Bilibili"), "Cửu Châu Phần 32", ("Tro Tàn Cửu Châu - Phần 32", "d", []))       # series thường của bộ phim
        p1 = self.phan("p1", 1, tong=2)
        kq, chuoi = self.chay(p1, "Cửu Châu Phần 32", ("Tro Tàn Cửu Châu Phần 32", "d", []))
        self.assertEqual(chuoi, {"so_phan": 1, "ten_series": None, "nhan": "Phần 1/2"}, "series của phim không bị dùng cho các phần chia")
        self.assertEqual(kq[0], "Tro Tàn Cửu Châu Phần 32 (Phần 1/2)")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 2)

    def test_nhan_phan_khong_them_lan_nua_khi_ten_da_mang_phan_k(self):
        p = {"part_of": {"source_id": "a1", "so_phan": 2, "tong": 3}}
        self.assertEqual(quy_trinh._nhan_phan("Hành trình (Phần 2)", p), "Hành trình (Phần 2)")
        self.assertEqual(quy_trinh._nhan_phan("Hành trình (Phần 2 - 2/3)", p), "Hành trình (Phần 2 - 2/3)")
        self.assertEqual(quy_trinh._nhan_phan("Phần 2 - Hành trình", p), "Hành trình (Phần 2)", "tên kiểu 20/11–08/12/2026 được đưa nhãn xuống cuối")
        self.assertEqual(quy_trinh._nhan_phan("Hành trình - Phần 2", p), "Hành trình (Phần 2)", "tên kiểu trước 20/11/2026")
        self.assertEqual(quy_trinh._nhan_phan("Phần 12 - Hành trình", p), "Hành trình (Phần 12 - 2/3)", "Phần 12 không phải Phần 2: số phần riêng kèm phân số của việc chia")
        self.assertEqual(quy_trinh._nhan_phan("Hành trình (Phần 12)", p), "Hành trình (Phần 12 - 2/3)")
        self.assertEqual(quy_trinh._nhan_phan("Phần 1 - Hành trình", p), "Hành trình (Phần 1 - 2/3)", "chỉ bỏ qua khi đúng số phần của chính nó")

    def test_quet_kho_bo_qua_cac_phan_va_video_goc_da_chia(self):
        muc = [dict(self.muc("p2"), title="Phim Phần 2 (1/2)", meta_vi={"title": "Tên Phim Phần 2"}, part_of={"source_id": "a1", "so_phan": 1, "tong": 2}),
               dict(self.muc("a1"), title="Phim Phần 3", meta_vi={"title": "Tên Phim Phần 3"}, split_into=["p2"])]
        with mock.patch("backend.kho_video.services.kho.list_items", return_value=muc):
            tk = chuoi_phan.quet_kho()
        self.assertEqual((tk["co_so_phan"], tk["da_ghi"]), (0, 0), "phần chia và video gốc đã chia không bị quét theo số phần trong tên")
        chuoi_phan.dang_ky_tu_ban_luu(muc[0], muc[0]["title"], "Tên Phim - Phần 2")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan_muc")[0][0], 0, "bản nhớ của phần chia cũng không đăng ký theo số phần trong tên")


class SeriesBilibiliNhieuPhanTest(NenSeries):
    """Các phần (分P) của MỘT video Bilibili nhiều phần, kể cả mảnh đã chia của từng phần, thành MỘT series `bili:<BV>` (danh sách phát YouTube lấy tên series)."""

    BV = "BV1Cw1EzXEV8"

    def setUp(self):
        super().setUp()
        self.kho: dict = {}
        for b in (mock.patch.object(quy_trinh.lib, "list_items", lambda *a, **k: list(self.kho.values())),
                  mock.patch.object(quy_trinh.lib, "get_item", lambda ma: self.kho.get(ma))):
            self.ban_va.append(b)
            b.start()

    def p(self, ma, so, ten_phan="", moi=True, **them):
        url = f"https://www.bilibili.com/video/{self.BV}" + (f"?p={so}" if so > 1 else "")
        m = {"id": ma, "platform": "Bilibili", "channel": "Kênh A", "url": url, "title": f"穿越成皇帝外甥 p{so:02d} {ten_phan or so}"}
        if moi:
            m["nhieu_phan"] = {"bvid": self.BV, "p": so, "tong": 3}
        m.update(them)
        self.kho[ma] = m
        return m

    def manh(self, ma, goc, k, n):
        g = self.kho[goc]
        m = {"id": ma, "platform": "Bilibili", "channel": "Kênh A", "url": g["url"], "title": f"{g['title']} ({k}/{n})",
             "part_of": {"source_id": goc, "so_phan": k, "tong": n}}
        self.kho[ma] = m
        return m

    def chay(self, item, ai_tra):
        da_nhan = {}

        def ai_gia(title, description, genre, note, cues=None, chuoi=None, ten_phim=False):
            da_nhan.update(title=title, chuoi=chuoi)
            return ai_tra

        with mock.patch.object(quy_trinh, "_translate_meta", ai_gia):
            return quy_trinh._ten_theo_chuoi(item, item["title"], "mô tả", None, None), da_nhan

    def test_nhan_ra_phan_cua_video_nhieu_phan(self):
        self.assertEqual(chuoi_phan.phan_bilibili(self.p("a", 2)), (self.BV, 2))
        self.assertEqual(chuoi_phan.phan_bilibili(self.p("b", 1, moi=False)), (self.BV, 1), "mục cũ chưa có nhieu_phan: nhận ra bằng đuôi ' p01' của yt-dlp")
        self.assertEqual(chuoi_phan.phan_bilibili(self.p("c", 3, moi=False)), (self.BV, 3), "số phần lấy từ ?p= của link")
        self.assertIsNone(chuoi_phan.phan_bilibili(dict(self.p("d", 1), nhieu_phan={"bvid": self.BV, "p": 1, "tong": 1})), "đã hỏi: chỉ một phần")
        self.assertIsNone(chuoi_phan.phan_bilibili({"id": "x", "platform": "Bilibili", "url": f"https://www.bilibili.com/video/{self.BV}", "title": "Video thường"}))
        self.assertIsNone(chuoi_phan.phan_bilibili({"id": "x", "platform": "YouTube", "url": "https://youtu.be/abc", "title": "Vlog p01 1"}))
        self.assertIsNone(chuoi_phan.phan_bilibili(dict(self.p("e", 2), product={"source_id": "a"})), "thành phẩm không tính")

    def test_cac_phan_cung_mot_series_ten_phan_sau_dung_lai(self):
        p1, p2 = self.p("p1", 1), self.p("p2", 2, ten_phan="第二季")
        kq, da = self.chay(p1, ("Cháu Hoàng Đế Xuyên Không", "Mô tả", ["a"]))
        self.assertEqual(kq[0], "Cháu Hoàng Đế Xuyên Không (Phần 1/3)")
        self.assertEqual(da["title"], "穿越成皇帝外甥", "AI nhận tên chung đã bỏ đuôi ' p01 <tên phần>'")
        self.assertEqual(da["chuoi"], {"so_phan": 1, "ten_series": None, "nhan": "Phần 1/3"})
        kq, da = self.chay(p2, ("Tên khác AI bịa", "Mô tả", []))
        self.assertEqual(da["chuoi"]["ten_series"], "Cháu Hoàng Đế Xuyên Không")
        self.assertEqual(kq[0], "Cháu Hoàng Đế Xuyên Không (Phần 2/3)")
        self.assertEqual(self.sql("SELECT ten_goc FROM chuoi_phan"), [("bili:" + self.BV,)])
        self.assertEqual(self.sql("SELECT so_phan, muc_id FROM chuoi_phan_muc ORDER BY so_phan"), [(1, "p1"), (2, "p2")])

    def test_manh_da_chia_cua_phan_1_va_phan_2_cung_series(self):
        self.p("p1", 1, moi=False, split_into=["m1", "m2"], archived={"reason": "Đã chia"})
        m1, m2 = self.manh("m1", "p1", 1, 2), self.manh("m2", "p1", 2, 2)
        p2 = self.p("p2", 2, moi=False)
        kq, da = self.chay(m2, ("Cháu Hoàng Đế", "d", []))
        self.assertEqual(kq[0], "Cháu Hoàng Đế (Phần 1 - 2/2)")
        self.assertEqual(da["chuoi"]["nhan"], "Phần 1 - 2/2")
        self.assertEqual(da["title"], "穿越成皇帝外甥", "bỏ cả nhãn (k/n) của mảnh lẫn đuôi pNN")
        self.assertEqual(self.chay(m1, ("x", "d", []))[0][0], "Cháu Hoàng Đế (Phần 1 - 1/2)")
        self.assertEqual(self.chay(p2, ("y", "d", []))[0][0], "Cháu Hoàng Đế (Phần 2)")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 1)
        self.assertEqual(self.sql("SELECT so_phan, muc_id FROM chuoi_phan_muc ORDER BY so_phan"), [(2, "p2"), (1001, "m1"), (1002, "m2")])
        phan = chuoi_phan.danh_sach_phat()[0]["series"][0]["phan"]
        self.assertEqual([(x["nhan"], x["p"]) for x in phan], [("Phần 2", 2), ("Phần 1 - 1/2", 1), ("Phần 1 - 2/2", 1)])
        self.assertEqual(quy_trinh._nhan_phan("Cháu Hoàng Đế (Phần 1 - 2/2)", m2), "Cháu Hoàng Đế (Phần 1 - 2/2)", "lúc lưu thành phẩm không thêm nhãn lần nữa")
        self.assertEqual(chuoi_phan.nhan_cua_phan(1002, "Phần 1 (2/2) - Cháu Hoàng Đế"), "Phần 1 - 2/2", "tên kiểu cũ trong bảng vẫn ra nhãn đúng")
        self.assertEqual(chuoi_phan.ten_danh_sach_phat({"id": "tp", "product": {"source_id": "m1"}})["ten"], "Cháu Hoàng Đế", "thành phẩm của mảnh vào danh sách phát của series")

    def test_du_lieu_cu_manh_da_o_series_chia_thi_giu_cach_danh_so_cu(self):
        self.p("p1", 1, moi=False, split_into=["m1", "m2"])
        m1, m2 = self.manh("m1", "p1", 1, 2), self.manh("m2", "p1", 2, 2)
        chuoi_phan.ghi_phan(m2, "chia:p1", 2, "Tên cũ", "Phần 2 - Tên cũ", anh_em=["m1", "m2"])       # đã xử lý trước khi có series bili
        kq, _ = self.chay(m1, ("x", "d", []))
        self.assertEqual(kq[0], "Tên cũ (Phần 1/2)", "mảnh cùng phần giữ cách đánh số của series chia cũ")
        p2 = self.p("p2", 2, moi=False)
        kq, da = self.chay(p2, ("y", "d", []))
        self.assertEqual(da["chuoi"]["ten_series"], "Tên cũ", "phần khác mượn tên series cũ nên vào cùng danh sách phát")
        self.assertEqual(kq[0], "Tên cũ (Phần 2)")
        self.assertEqual(sorted(r[0] for r in self.sql("SELECT ten_goc FROM chuoi_phan")), ["bili:" + self.BV, "chia:p1"])

    def test_khong_viet_lai_duoc_thi_giu_nguyen_khong_ghi(self):
        p1 = self.p("p1", 1)
        kq, _ = self.chay(p1, ("穿越成皇帝外甥", "d", []))
        self.assertEqual(kq[0], "穿越成皇帝外甥")
        self.assertEqual(self.sql("SELECT COUNT(*) FROM chuoi_phan")[0][0], 0)

    def test_ten_nho_tu_truoc_duoc_ghep_nhan_va_ghi_series(self):
        p1, p2 = self.p("p1", 1), self.p("p2", 2)
        self.chay(p1, ("Tên series", "d", []))
        ten = quy_trinh._ten_nho_bilibili(p2, "Tên AI viết hồi trước")
        self.assertEqual(ten, "Tên series (Phần 2/3)", "tên nhớ cũ chưa có nhãn: dùng tên series để đồng nhất")
        quy_trinh._nho_chuoi(p2, p2["title"], ten)
        self.assertEqual(quy_trinh._ten_nho_bilibili({"id": "x", "platform": "Bilibili", "title": "Video thường"}, "Tên"), "Tên", "video khác giữ nguyên tên nhớ")
        self.assertEqual(self.sql("SELECT so_phan, muc_id FROM chuoi_phan_muc ORDER BY so_phan"), [(1, "p1"), (2, "p2")])

    def test_quet_kho_bo_qua_video_nhieu_phan(self):
        muc = [dict(self.p("p1", 1, moi=False, ten_phan="第1季"), meta_vi={"title": "Phần 1 - Tên"})]
        with mock.patch("backend.kho_video.services.kho.list_items", return_value=muc):
            tk = chuoi_phan.quet_kho()
        self.assertEqual((tk["co_so_phan"], tk["da_ghi"]), (0, 0), "'第1季' trong tên phần không được ghép series theo độ giống tên")


if __name__ == "__main__":
    unittest.main()
