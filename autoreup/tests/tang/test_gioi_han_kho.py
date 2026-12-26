"""Giới hạn tồn Kho (26/11/2026, người dùng: "nếu trong kho chưa xử lý đã có 2 video rồi thì không cần lấy thêm nữa, vì hiện tại ổ cứng đang ít
dung lượng", rồi "tương tự cho ... tầng xử lý"): cấu hình (mặc định tắt), tầng Lưu trữ không lấy / chỉ lấy cho vừa (đếm THEO QUY TRÌNH của kênh từ
28/11/2026), lần chạy tự động của quy trình chỉ xử lý video mới cho vừa số thành phẩm chờ đăng. Kho, danh sách kênh và việc tải đều giả."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.services import crawl_kenh as crawl
from backend.kho_video.services import kho
from backend.tang.services import cho_xong, dieu_phoi, gioi_han_kho, tang_luu_tru, tang_xu_ly
from backend.tu_dong_hoa.services import quy_trinh


class _CauHinhTam(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(gioi_han_kho, "FILE", Path(self.tmp.name) / "gioi_han_kho.json")
        p.start()
        self.addCleanup(p.stop)

    def dat(self, **cfg):
        gioi_han_kho.FILE.write_text(json.dumps(cfg), encoding="utf-8")


class CauHinhTest(_CauHinhTam):
    def test_mac_dinh_tat(self):
        self.assertEqual(gioi_han_kho.doc(), {"chua_xu_ly": 0, "cho_dang": 0})
        self.assertIsNone(gioi_han_kho.con_duoc_lay({"id": "p1"}))
        self.assertIsNone(gioi_han_kho.con_duoc_xu_ly())
        self.assertIsNone(gioi_han_kho.chan_lay_video())
        self.assertIsNone(gioi_han_kho.chan_lay_video({"id": "p1"}))

    def test_ghi_va_kiem(self):
        self.assertEqual(gioi_han_kho.ghi({"chua_xu_ly": 2}), {"chua_xu_ly": 2, "cho_dang": 0})
        self.assertEqual(gioi_han_kho.ghi({"cho_dang": "3"}), {"chua_xu_ly": 2, "cho_dang": 3}, "thiếu khoá thì giữ giá trị cũ")
        for sai in (-1, 51, "x"):
            with self.assertRaises(HTTPException):
                gioi_han_kho.ghi({"chua_xu_ly": sai})
        self.assertEqual(gioi_han_kho.doc()["chua_xu_ly"], 2)

    def test_file_hong_thi_coi_nhu_tat(self):
        gioi_han_kho.FILE.write_text("{hỏng", encoding="utf-8")
        self.assertEqual(gioi_han_kho.doc(), {"chua_xu_ly": 0, "cho_dang": 0})


class DemCaKhoTest(unittest.TestCase):
    def test_dem_chua_xu_ly_moi_kenh(self):
        muc = [{"id": "a", "cxl": True, "channel": "K1"}, {"id": "b", "cxl": True, "channel": "K2"}, {"id": "c", "cxl": False}]
        with mock.patch.object(kho, "list_items", return_value=muc), mock.patch.object(tang_luu_tru, "la_chua_xu_ly", side_effect=lambda m: m["cxl"]):
            self.assertEqual(gioi_han_kho.dem_chua_xu_ly(), 2)

    def test_dem_cho_dang_moi_quy_trinh(self):
        muc = [{"id": "p1", "product": {"workflow": "A"}}, {"id": "p2", "product": {"workflow": "B"}}, {"id": "p3", "product": {"workflow": "A"}, "completed": True},
               {"id": "goc"}]
        with mock.patch.object(kho, "list_items", return_value=muc), \
                mock.patch.object(dieu_phoi, "_phan_loai_thanh_pham", side_effect=lambda tp: {"cho_dang": tp}):
            self.assertEqual(tang_xu_ly.dem_thanh_pham_cho_dang(None), 2, "mọi quy trình, bỏ thành phẩm đã Hoàn thành và video gốc")


class LuuTruTest(_CauHinhTam):
    KENH = {"id": "p1", "name": "Kênh A", "platform": "Bilibili", "crawled_to": 40}

    def chay(self, tham, ca_kho, kenh=0, trang_thai=({"status": "done", "total": 5, "saved": 1, "skipped": 4, "failed": 0},)):
        with mock.patch.object(cho_xong, "NHIP", 0), mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=[self.KENH]), \
                mock.patch.object(crawl, "start_crawl", return_value={"id": "c1", "status": "listing"}) as goi, \
                mock.patch.object(crawl, "crawl_state", side_effect=list(trang_thai)), mock.patch.object(quy_trinh, "notify_crawl_done"), \
                mock.patch.object(tang_luu_tru, "dem_chua_xu_ly", return_value=kenh), \
                mock.patch.object(gioi_han_kho, "dem_cho_kenh", return_value=(ca_kho, [{"ten": "QT A", "so": ca_kho}])):
            kq = tang_luu_tru._crawl_mot_kenh({"profile_id": "p1", "limit": 10, **tham})
        return kq, goi

    def test_ca_kho_du_thi_khong_lay(self):
        self.dat(chua_xu_ly=2)
        kq, goi = self.chay({"nguong": 2}, ca_kho=2)
        self.assertEqual(goi.call_count, 0)
        self.assertEqual((kq["trang_thai"], kq["con"], kq["gioi_han"]), ("du_video_kho", 2, 2))
        self.assertIn("Quy trình «QT A» còn 2 video chưa xử lý", kq["ghi_chu"])

    def test_ca_kho_con_thieu_thi_chi_lay_cho_vua(self):
        self.dat(chua_xu_ly=2)
        kq, goi = self.chay({"nguong": 2}, ca_kho=1)
        self.assertEqual(kq["trang_thai"], "xong")
        self.assertEqual(goi.call_args.kwargs.get("toi_da_luu"), 1, "chỉ lưu thêm 1 video cho đủ 2")

    def test_tat_thi_nhu_cu(self):
        kq, goi = self.chay({"nguong": 2}, ca_kho=9)
        self.assertEqual(kq["trang_thai"], "xong")
        self.assertNotIn("toi_da_luu", goi.call_args.kwargs)

    def test_lay_video_cu_bi_gioi_han_ca_kho(self):
        self.dat(chua_xu_ly=3)
        with mock.patch.object(tang_luu_tru, "dem_chua_xu_ly", return_value=0), mock.patch.object(gioi_han_kho, "dem_cho_kenh", return_value=(3, [])):
            ra = tang_luu_tru._lay_them_video_cu(self.KENH, {"nguong": 2, "limit": 10})
        self.assertEqual((ra["can"], ra.get("gioi_han_kho")), (0, True), "kênh thiếu 2 nhưng quy trình của kênh đã đủ: không lấy video cũ")


class TheoQuyTrinhLayVideoTest(_CauHinhTam):
    """28/11/2026, gặp trên máy thật: giới hạn 5 video chưa xử lý đếm CẢ Kho (13 video của quy trình A và B) làm việc lấy video của quy trình C lưu 0
    video mãi trong khi C hết video. Nay đếm theo quy trình lấy kênh làm nguồn; video không thuộc quy trình nào không chặn ai."""

    KA = {"id": "pa", "platform": "Bilibili", "name": "Kênh A"}
    KC = {"id": "pc", "platform": "Bilibili", "name": "Kênh C"}
    KL = {"id": "pl", "platform": "Bilibili", "name": "Kênh lẻ"}            # không thuộc quy trình nào
    WFS = [{"id": "wa", "name": "QT A", "sources": ["Bilibili/Kênh A"]}, {"id": "wc", "name": "QT C", "sources": ["Bilibili/Kênh C"]},
           {"id": "wac", "name": "QT A+C", "sources": ["Bilibili/Kênh A", "Bilibili/Kênh C"]}]

    def setUp(self):
        super().setUp()
        self.kho = ([{"id": f"a{i}", "platform": "Bilibili", "channel": "Kênh A"} for i in range(6)]
                    + [{"id": f"l{i}", "platform": "Bilibili", "channel": "Kênh lẻ"} for i in range(4)]
                    + [{"id": "c-xong", "platform": "Bilibili", "channel": "Kênh C", "xong": True}])
        for p in (mock.patch.object(kho, "list_items", lambda *a, **k: list(self.kho)),
                  mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=[self.KA, self.KC, self.KL]),
                  mock.patch.object(quy_trinh, "_load", lambda: [dict(w) for w in self.WFS]),
                  mock.patch.object(tang_luu_tru, "la_chua_xu_ly", side_effect=lambda m: not m.get("xong")),
                  mock.patch.object(kho, "thieu_cho", return_value=None)):
            p.start()
            self.addCleanup(p.stop)

    def test_dem_theo_tung_quy_trinh_va_video_ngoai(self):
        theo, ngoai = gioi_han_kho.chua_xu_ly_theo_quy_trinh()
        self.assertEqual({x["ten"]: x["so"] for x in theo}, {"QT A": 6, "QT C": 0, "QT A+C": 6})
        self.assertEqual(ngoai, 4, "4 video của kênh lẻ không thuộc quy trình nào")

    def test_quy_trinh_het_video_van_lay_duoc_du_quy_trinh_khac_day(self):
        self.dat(chua_xu_ly=5)
        self.assertEqual(gioi_han_kho.dem_cho_kenh(self.KC), (0, [{"ten": "QT A+C", "so": 6}, {"ten": "QT C", "so": 0}]))
        self.assertIsNone(gioi_han_kho.chan_lay_video(self.KC), "QT C hết video: kênh C được lấy dù QT A+C đã đủ")
        self.assertEqual(gioi_han_kho.con_duoc_lay(self.KC), 5)
        chan = gioi_han_kho.chan_lay_video(self.KA)
        self.assertEqual((chan["trang_thai"], chan["con"]), ("du_video_kho", 6))
        self.assertIn("«QT A» (6), «QT A+C» (6)", chan["ghi_chu"])

    def test_kenh_khong_thuoc_quy_trinh_thi_dem_chinh_kenh(self):
        self.dat(chua_xu_ly=5)
        with mock.patch.object(tang_luu_tru, "dem_chua_xu_ly", return_value=4) as dem:
            self.assertEqual(gioi_han_kho.dem_cho_kenh(self.KL), (4, []))
            self.assertEqual(gioi_han_kho.con_duoc_lay(self.KL), 1)
        self.assertEqual(dem.call_args.args[0]["id"], "pl")

    def test_trang_thai_co_so_theo_quy_trinh(self):
        self.dat(chua_xu_ly=5)
        with mock.patch.object(gioi_han_kho, "cho_dang_theo_quy_trinh", return_value=[]):
            tt = gioi_han_kho.trang_thai()
        self.assertEqual((tt["dang_chua_xu_ly"], tt["chua_xu_ly_theo"], tt["chua_xu_ly_ngoai_quy_trinh"]), (10, "quy_trinh", 4))
        self.assertEqual(tt["chua_xu_ly_theo_quy_trinh"][0], {"id": "wa", "ten": "QT A", "so": 6})

    def test_quet_kenh_chi_dung_khi_moi_kenh_deu_du(self):
        from backend.tu_dong_hoa.services import lich
        self.dat(chua_xu_ly=5)
        with mock.patch.object(lich, "kenh_dang_bat", return_value=[self.KA]):
            kq = tang_luu_tru._quet_kenh({})
        self.assertEqual(kq["trang_thai"], "du_video_kho")
        self.assertIn("Mọi kênh bật ở tab Lịch", kq["ghi_chu"])
        with mock.patch.object(lich, "kenh_dang_bat", return_value=[self.KA, self.KC]), \
                mock.patch.object(lich, "run_now", side_effect=RuntimeError("đã chạy lấy video")):
            with self.assertRaisesRegex(RuntimeError, "đã chạy lấy video"):
                tang_luu_tru._quet_kenh({})


class XuLyTest(_CauHinhTam):
    TODO = [{"id": "v1"}, {"id": "v2"}, {"id": "v3"}]

    def cat(self, cho_dang):
        run = {}
        with mock.patch.object(gioi_han_kho, "dem_cho_dang", return_value=cho_dang):
            return quy_trinh._cat_theo_gioi_han_kho(list(self.TODO), run), run

    def test_tat_thi_giu_nguyen(self):
        todo, run = self.cat(5)
        self.assertEqual((len(todo), run), (3, {}))

    def test_du_thanh_pham_thi_khong_xu_ly_video_moi(self):
        self.dat(cho_dang=2)
        todo, run = self.cat(2)
        self.assertEqual(todo, [])
        self.assertTrue(run["gioi_han"], "được ghi vào lịch sử để biết vì sao không chạy")
        self.assertIn("thành phẩm chờ đăng", run["note"])

    def test_chi_xu_ly_cho_vua(self):
        self.dat(cho_dang=2)
        todo, run = self.cat(1)
        self.assertEqual([m["id"] for m in todo], ["v1"])
        self.assertIn("Chỉ xử lý 1 video", run["note"])

    def test_loi_khi_dem_thi_bo_qua_gioi_han(self):
        self.dat(cho_dang=2)
        with mock.patch.object(gioi_han_kho, "dem_cho_dang", side_effect=RuntimeError("hỏng")):
            self.assertEqual(len(quy_trinh._cat_theo_gioi_han_kho(list(self.TODO), {})), 3)


class ODiaTest(_CauHinhTam):
    """Ổ chứa Kho gần đầy (27/11/2026): việc TỰ ĐỘNG dừng theo chỗ trống thật, không chỉ theo số video."""
    GB = 1024 ** 3

    def vá(self, con_gb, lay=10, xu_ly=5):
        for p in (mock.patch.object(kho, "con_trong", lambda: None if con_gb is None else con_gb * self.GB),
                  mock.patch.object(kho, "O_DIA_LAY_TOI_THIEU", lay * self.GB), mock.patch.object(kho, "O_DIA_XU_LY_TOI_THIEU", xu_ly * self.GB)):
            p.start()
            self.addCleanup(p.stop)

    def test_thieu_cho(self):
        self.vá(8.25)
        self.assertEqual(kho.thieu_cho(10 * self.GB), "Ổ chứa Kho chỉ còn 8,2 GB (dưới 10,0 GB)")
        self.assertIsNone(kho.thieu_cho(5 * self.GB), "còn đủ")
        self.assertIsNone(kho.thieu_cho(0), "ngưỡng 0 = tắt")

    def test_khong_do_duoc_thi_khong_chan(self):
        self.vá(None)
        self.assertIsNone(gioi_han_kho.chan_lay_video())

    def test_tang_luu_tru_khong_lay_khi_o_gan_day(self):
        self.vá(8)
        kq = gioi_han_kho.chan_lay_video()                       # chặn cả khi giới hạn số video đang tắt
        self.assertEqual(kq["trang_thai"], "o_dia_day")
        self.assertIn("không lấy video mới", kq["ghi_chu"])

    def test_quy_trinh_tu_chay_khong_xu_ly_khi_o_rat_day(self):
        self.vá(4)
        run = {}
        self.assertEqual(quy_trinh._cat_theo_gioi_han_kho([{"id": "v1"}], run), [])
        self.assertTrue(run["gioi_han"])
        self.assertIn("Ổ chứa Kho chỉ còn 4,0 GB (dưới 5,0 GB)", run["note"])

    def test_du_cho_xu_ly_thi_nhu_cu(self):
        self.vá(8)                                               # dưới ngưỡng lấy video nhưng còn trên ngưỡng xử lý
        self.assertEqual(quy_trinh._cat_theo_gioi_han_kho([{"id": "v1"}], {}), [{"id": "v1"}])


class TheoQuyTrinhTest(_CauHinhTam):
    """27/11/2026: giới hạn chờ đăng tính theo TỪNG quy trình: quy trình A dồn hàng không chặn quy trình B."""

    def test_dem_theo_dung_quy_trinh(self):
        self.dat(cho_dang=5)
        dem = {"A": 5, "B": 1}
        with mock.patch.object(tang_xu_ly, "dem_thanh_pham_cho_dang", side_effect=lambda ma: dem[ma]):
            self.assertEqual(gioi_han_kho.con_duoc_xu_ly("A"), 0)
            self.assertEqual(gioi_han_kho.con_duoc_xu_ly("B"), 4)
            run = {}
            self.assertEqual(quy_trinh._cat_theo_gioi_han_kho([{"id": "v1"}, {"id": "v2"}], run, "A"), [])
            self.assertIn("Quy trình này đã có từ 5 thành phẩm chờ đăng", run["note"])
            self.assertEqual(len(quy_trinh._cat_theo_gioi_han_kho([{"id": "v1"}, {"id": "v2"}], {}, "B")), 2)

    def test_trang_thai_co_so_cua_tung_quy_trinh(self):
        self.dat(cho_dang=5)
        wfs = [{"id": "w1", "name": "A"}, {"id": "w2", "name": "B"}]
        muc = [{"id": "p1", "product": {"workflow": "A"}}, {"id": "p2", "product": {"workflow": "A"}}, {"id": "p3", "product": {"workflow": "B"}},
               {"id": "p4", "product": {"workflow": "B"}, "completed": True}]
        with mock.patch.object(quy_trinh, "_load", return_value=wfs), mock.patch.object(kho, "list_items", return_value=muc), \
                mock.patch.object(dieu_phoi, "_phan_loai_thanh_pham", side_effect=lambda tp: {"cho_dang": tp}), \
                mock.patch.object(gioi_han_kho, "dem_chua_xu_ly", return_value=0):
            tt = gioi_han_kho.trang_thai()
        self.assertEqual(tt["cho_dang_theo_quy_trinh"], [{"id": "w1", "ten": "A", "so": 2}, {"id": "w2", "ten": "B", "so": 1}])
        self.assertEqual((tt["dang_cho_dang"], tt["cho_dang_theo"]), (3, "quy_trinh"))


class LamLaiKhongBiChanTest(_CauHinhTam):
    """Vòng kẹt đã gặp 27/11/2026: 5 thành phẩm chưa đăng bị đặt lại để làm lại công đoạn thiếu, chính chúng làm đầy giới hạn "chờ đăng", rồi giới hạn
    lại chặn lần làm lại (coi như video mới) nên không bao giờ thoát. Video làm lại thay thành phẩm cũ, không thêm, nên không bị giới hạn chặn và chạy trước."""

    KHO = [{"id": "moi1"}, {"id": "lai1"}, {"id": "moi2"}, {"id": "lai2"},
           {"id": "tp1", "product": {"source_id": "lai1"}}, {"id": "tp2", "product": {"source_id": "lai2"}},
           {"id": "tp-da-dang", "product": {"source_id": "moi2"}, "completed": True}]     # thành phẩm đã Hoàn thành không biến video gốc thành "làm lại"

    def setUp(self):
        super().setUp()
        p = mock.patch.object(quy_trinh.lib, "list_items", lambda *a, **k: list(self.KHO))
        p.start()
        self.addCleanup(p.stop)

    def todo(self):
        return [m for m in self.KHO if not m.get("product")]

    def test_uu_tien_video_lam_lai(self):
        self.assertEqual([m["id"] for m in quy_trinh._uu_tien_lam_lai(self.todo())], ["lai1", "lai2", "moi1", "moi2"])

    def test_du_gioi_han_van_lam_lai(self):
        self.dat(cho_dang=2)
        run = {}
        with mock.patch.object(gioi_han_kho, "dem_cho_dang", return_value=5):
            todo = quy_trinh._cat_theo_gioi_han_kho(quy_trinh._uu_tien_lam_lai(self.todo()), run)
        self.assertEqual([m["id"] for m in todo], ["lai1", "lai2"], "video mới bị chặn, video làm lại vẫn chạy")
        self.assertIn("Vẫn làm lại 2 video", run["note"])

    def test_con_cho_thi_lay_them_video_moi_sau_video_lam_lai(self):
        self.dat(cho_dang=2)
        with mock.patch.object(gioi_han_kho, "dem_cho_dang", return_value=1):
            todo = quy_trinh._cat_theo_gioi_han_kho(quy_trinh._uu_tien_lam_lai(self.todo()), {})
        self.assertEqual([m["id"] for m in todo], ["lai1", "lai2", "moi1"])

    def test_chi_co_video_lam_lai_thi_khong_ghi_chu_gioi_han(self):
        self.dat(cho_dang=2)
        run = {}
        with mock.patch.object(gioi_han_kho, "dem_cho_dang", return_value=5):
            todo = quy_trinh._cat_theo_gioi_han_kho([{"id": "lai1"}], run)
        self.assertEqual(([m["id"] for m in todo], run), (["lai1"], {}))


if __name__ == "__main__":
    unittest.main()
