"""Tự lấy thêm video CŨ cho việc "Lấy video một kênh" (người dùng 20/11/2026: "thêm công tắc tự động thêm nếu trong kho video gốc của kênh đã chọn
ít hơn 2"; đếm video CHƯA XỬ LÝ, đi xuống video cũ bằng API wbi): đường crawl video cũ (dừng khi đã lưu đủ, ghi mốc theo con trỏ), đếm video chưa
xử lý của kênh, công tắc + ngưỡng của việc lịch, và gợi ý ở trang Điều phối. Danh sách kênh, tải video và Kho đều giả / thư mục tạm."""

import json
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.services import crawl_kenh as crawl
from backend.kho_video.services import kenh
from backend.kho_video.services import kho as lib
from backend.tang.services import cho_xong, dieu_phoi, tang_luu_tru
from backend.tu_dong_hoa.services import quy_trinh
from tests.kho_video.test_luu_kho_crawl import _LibraryCase


class CrawlVideoCuTest(_LibraryCase):
    PROFILE = {"id": "p1", "name": "Kênh thử", "platform": "Bilibili", "url": "https://space.bilibili.com/123"}

    def _run(self, cap, het, toi_da_luu=0, offset=30, saved_ids=()):
        c = {"id": "c1", "profile_id": "p1", "name": "", "platform": "Bilibili", "limit": 30, "offset": offset, "status": "listing",
             "total": 0, "done": 0, "saved": 0, "skipped": 0, "failed": 0, "current": None, "error": None, "errors": [],
             "cancel": False, "job_id": None, "created": 0, "cu": True, "toi_da_luu": toi_da_luu, "het": False}
        crawl._crawls["c1"] = c

        def run_job(job_id, url, platform, key, profile_id=None, **_):
            lib._jobs[job_id].update(status="done")

        with mock.patch.object(kenh, "video_theo_con_tro", return_value=(cap, het)) as ds, \
                mock.patch.object(kenh, "list_profile_videos", side_effect=AssertionError("đường video cũ không dùng danh sách 30 video mới nhất")), \
                mock.patch.object(crawl, "_run_job", side_effect=run_job) as tai, \
                mock.patch.object(crawl, "_remember_crawl_progress") as ghi, mock.patch.object(crawl.time, "sleep"):
            crawl._run_crawl("c1", dict(self.PROFILE))
        return c, ds, tai, ghi

    def _cap(self, n, tu=30):
        return [({"url": f"https://www.bilibili.com/video/BV1aa4y1x7{i:02d}", "title": f"Cũ {i}"}, tu + i + 1) for i in range(n)]

    def test_dung_khi_da_luu_du_va_ghi_moc_theo_con_tro(self):
        c, ds, tai, ghi = self._run(self._cap(5), het=False, toi_da_luu=2)
        ds.assert_called_once_with(dict(self.PROFILE), 30, 30)
        self.assertEqual((c["status"], c["saved"], c["done"], tai.call_count), ("done", 2, 2, 2))
        ghi.assert_called_once_with("p1", 30, 32, exhausted=False)

    def test_bo_qua_video_da_co_va_het_kenh_thi_bao_het(self):
        cap = self._cap(3)
        self._save_item("co", lib.video_key(cap[0][0]["url"]), rel="Bilibili/K/co.mp4")
        c, _, tai, ghi = self._run(cap, het=True, toi_da_luu=5)
        self.assertEqual((c["saved"], c["skipped"], c["done"], c["het"], tai.call_count), (2, 1, 3, True, 2))
        ghi.assert_called_once_with("p1", 30, 33, exhausted=True)
        self.assertTrue(crawl._crawl_public(c)["het"])

    def test_danh_sach_rong_o_cuoi_kenh(self):
        c, _, tai, ghi = self._run([], het=True, toi_da_luu=2, offset=525)
        self.assertEqual((c["status"], c["saved"], tai.call_count), ("done", 0, 0))
        ghi.assert_called_once_with("p1", 525, 525, exhausted=True)


class DemChuaXuLyTest(_LibraryCase):
    KENH = {"id": "p1", "name": "Kênh A", "platform": "Bilibili"}

    def test_chi_dem_video_goc_con_file_ma_tang_xu_ly_con_lay_duoc(self):
        moc = dict(platform="Bilibili", channel="Kênh A")
        self._save_item("a", "k:a", rel="B/a.mp4", profile_id="p1")                                  # chưa xử lý: tính
        self._save_item("b", "k:b", rel="B/b.mp4", **moc)                                             # cùng tên kênh, chưa gắn kênh: tính
        self._save_item("c", "k:c", rel="B/c.mp4", profile_id="p1", flow={"status": "error", "attempts": 1})   # lỗi còn lượt: tính
        self._save_item("d", "k:d", rel="B/d.mp4", profile_id="p1", flow={"status": "error", "attempts": 3})   # hết lượt: không
        self._save_item("e", "k:e", rel="B/e.mp4", profile_id="p1", flow={"status": "done"})          # đã xử lý: không
        self._save_item("f", "k:f", rel="B/f.mp4", profile_id="p1", product={"source_id": "a"})       # thành phẩm: không
        self._save_item("g", "k:g", rel="B/g.mp4", profile_id="p1", split_into=["x"])                 # đã chia: không
        self._save_item("h", "k:h", rel="B/h.mp4", profile_id="kenh-khac")                            # kênh khác: không
        items = lib._load_index()
        items.append({"id": "m", "key": "k:m", "url": "u", "title": "T", "rel": "B/khong-co.mp4", "ext": "mp4", "profile_id": "p1"})   # mất file
        lib._save_index(items)
        self.assertEqual(tang_luu_tru.dem_chua_xu_ly(self.KENH), 3)


class KiemTraThamSoTest(unittest.TestCase):
    def _kiem(self, **tham):
        with mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=[{"id": "p1", "platform": "Bilibili"}]):
            return tang_luu_tru._kiem_tra_crawl({"profile_id": "p1", **tham})

    def test_mac_dinh_tat_nguong_2_va_gioi_han(self):
        self.assertEqual(self._kiem(limit=5), {"profile_id": "p1", "limit": 5, "tu_bo_sung": False, "nguong": 2, "bo_qua_khi_du": True})
        self.assertIs(self._kiem(limit=5, bo_qua_khi_du=False)["bo_qua_khi_du"], False)
        self.assertEqual(self._kiem(limit=5, tu_bo_sung=True, nguong=4)["nguong"], 4)
        for sai in (0, 21, "abc"):
            with self.assertRaises(HTTPException):
                self._kiem(limit=5, tu_bo_sung=True, nguong=sai)


class CrawlMotKenhLayThemTest(unittest.TestCase):
    KENH = {"id": "p1", "name": "Kênh A", "platform": "Bilibili", "crawled_to": 40}

    def _chay(self, tham, con, trang_thai_cu, trang_thai_moi=({"status": "done", "total": 10, "saved": 0, "skipped": 10, "failed": 0},)):
        trang_thai = list(trang_thai_moi) + list(trang_thai_cu)
        with mock.patch.object(cho_xong, "NHIP", 0), mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=[self.KENH]), \
                mock.patch.object(crawl, "start_crawl", side_effect=lambda *a, **k: {"id": f"c{len(goi.call_args_list)}", "status": "listing"}) as goi, \
                mock.patch.object(crawl, "crawl_state", side_effect=trang_thai), mock.patch.object(quy_trinh, "notify_crawl_done") as bao, \
                mock.patch.object(tang_luu_tru, "dem_chua_xu_ly", return_value=con):
            kq = tang_luu_tru._crawl_mot_kenh({"profile_id": "p1", "limit": 10, **tham})
        return kq, goi, bao

    def test_mac_dinh_con_du_video_thi_khong_lay_gi(self):
        """21/11/2026: "thêm công tắc mặc định bật, nếu video trong kho của kênh hiện tại còn 2 video thì không cần lấy thêm"."""
        kq, goi, bao = self._chay({"nguong": 2}, con=2, trang_thai_cu=[], trang_thai_moi=())
        self.assertEqual(goi.call_count, 0, "không gọi lấy video nào")
        self.assertEqual((kq["trang_thai"], kq["con"], kq["nguong"]), ("du_video", 2, 2))
        bao.assert_not_called()

    def test_mac_dinh_con_thieu_thi_van_lay_nhu_cu(self):
        kq, goi, _ = self._chay({"nguong": 2}, con=1, trang_thai_cu=[])
        self.assertEqual(goi.call_count, 1)
        self.assertEqual(kq["trang_thai"], "xong")

    def test_tat_cong_tac_thi_khong_lay_them(self):
        kq, goi, _ = self._chay({}, con=0, trang_thai_cu=[])
        self.assertNotIn("bo_sung", kq)
        self.assertEqual(goi.call_count, 1)

    def test_du_nguong_thi_khong_lay_them(self):
        kq, goi, _ = self._chay({"tu_bo_sung": True, "nguong": 2, "bo_qua_khi_du": False}, con=2, trang_thai_cu=[])
        self.assertEqual((kq["bo_sung"]["can"], kq["bo_sung"]["luu"], goi.call_count), (0, 0, 1))

    def test_thieu_thi_lay_video_cu_tu_moc_da_quet_cho_du(self):
        kq, goi, bao = self._chay({"tu_bo_sung": True, "nguong": 2}, con=0,
                                  trang_thai_cu=[{"status": "done", "total": 30, "saved": 2, "het": False}])
        self.assertEqual(goi.call_args_list[1].args[1:3], (tang_luu_tru.LO_VIDEO_CU, 40))           # từ crawled_to, không từ đầu
        self.assertEqual(goi.call_args_list[1].kwargs, {"cu": True, "toi_da_luu": 2})
        self.assertEqual((kq["bo_sung"]["luu"], kq["bo_sung"]["het"], kq["bo_sung"]["tu"]), (2, False, 40))
        bao.assert_called_once_with()

    def test_chua_du_thi_di_tiep_toi_da_so_vong_het_kenh_thi_dung(self):
        moi_vong = {"status": "done", "total": 30, "saved": 0, "het": False}
        kq, goi, _ = self._chay({"tu_bo_sung": True, "nguong": 2}, con=1, trang_thai_cu=[moi_vong] * tang_luu_tru.VONG_VIDEO_CU)
        self.assertEqual(goi.call_count, 1 + tang_luu_tru.VONG_VIDEO_CU)
        kq, goi, _ = self._chay({"tu_bo_sung": True, "nguong": 2}, con=1, trang_thai_cu=[{"status": "done", "total": 4, "saved": 0, "het": True}])
        self.assertEqual((goi.call_count, kq["bo_sung"]["het"]), (2, True))

    def test_loi_khi_lay_video_cu_ghi_vao_ket_qua_khong_nem(self):
        kq, _, _ = self._chay({"tu_bo_sung": True}, con=0, trang_thai_cu=[{"status": "error", "error": "Bilibili đang chặn (412)", "saved": 0}])
        self.assertEqual(kq["trang_thai"], "xong")
        self.assertIn("412", kq["bo_sung"]["loi"])


class DieuPhoiGoiYTest(unittest.TestCase):
    """Kênh cạn video: gợi ý bật công tắc (việc chưa bật), báo hết kênh (đã bật mà quét hết), và đếm cả video cũ đã lấy thêm."""

    def _khau(self, tham, ket_qua):
        w = {"id": "w1", "name": "QT", "sources": ["Bilibili/Kênh A"], "crawl": {"profiles": []}, "stats": {"pending": 0}, "schedule": {}, "history": []}
        v = {"id": "c1", "ten": "Lấy video: Kênh A", "loai": "crawl_mot_kenh", "bat": True, "tham_so": {"profile_id": "pa", **tham},
             "lan_cuoi": {"trang_thai": "xong", "bat_dau": 1, "ket_qua": json.dumps(ket_qua)}}
        kenh_ = [{"nguon": "Bilibili/Kênh A", "profile": {"id": "pa", "platform": "Bilibili", "name": "Kênh A"}}]
        return dieu_phoi._khau_lay(w, kenh_, [v])

    def test_chua_bat_cong_tac_thi_goi_y_sua_dung_viec(self):
        k = self._khau({}, {"luu": 0, "bo_qua": 10})
        self.assertEqual(k["trang_thai"], "cho")
        self.assertIn("Tự lấy thêm video cũ", k["ly_do"][0])
        self.assertEqual(k["hanh_dong"][0], {"kieu": "sua_viec", "tang": "luu_tru", "id": "c1", "nhan": "Bật tự lấy thêm video cũ"})

    def test_da_bat_ma_het_kenh_thi_bao_het(self):
        k = self._khau({"tu_bo_sung": True}, {"luu": 0, "bo_qua": 10, "bo_sung": {"luu": 0, "het": True}})
        self.assertIn("đã quét hết kênh", k["ly_do"][0])

    def test_lay_them_duoc_thi_khong_con_can(self):
        k = self._khau({"tu_bo_sung": True}, {"luu": 0, "bo_qua": 10, "bo_sung": {"luu": 2, "het": False}})
        self.assertEqual((k["trang_thai"], k["so"]["luu_gan"]), ("tot", 2))

    def test_loi_lay_them_thi_loi(self):
        k = self._khau({"tu_bo_sung": True}, {"luu": 0, "bo_qua": 10, "bo_sung": {"luu": 0, "loi": "412"}})
        self.assertEqual(k["trang_thai"], "loi")


if __name__ == "__main__":
    unittest.main()
