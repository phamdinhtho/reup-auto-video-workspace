"""Việc lịch của tầng Lưu trữ và Xử lý ghi KẾT QUẢ THẬT: chờ việc nền (quy trình, lấy video) xong rồi mới ghi, lỗi nền thì lần chạy ghi "lỗi". Trước đây chúng
chỉ KHỞI ĐỘNG việc nền rồi trả ngay nên lần chạy luôn ghi "xong" (Điều phối hiện dấu thành công giả). Lấy video xong còn báo quy trình `after_crawl`; lần chạy bị
cắt ngang lúc server khởi động lại được đóng bằng lỗi (backend/tang/services/{cho_xong,tang_xu_ly,tang_luu_tru}.py, he_thong/services/lich_tang.py)."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.database import csdl_lich_tang
from backend.he_thong.services import lich_tang
from backend.kho_video.services import crawl_kenh, kho as lib
from backend.tang.services import cho_xong, tang_luu_tru, tang_xu_ly
from backend.tu_dong_hoa.services import lich, quy_trinh


class ChoXongTest(unittest.TestCase):
    def test_tra_ve_khi_da_xong_va_hoi_dung_so_lan(self):
        ds = [{"x": 0}, {"x": 0}, {"x": 1}]
        goi = []
        kq = cho_xong.cho(lambda: goi.append(1) or ds[len(goi) - 1], lambda t: t["x"] == 1, han=10, nhip=0)
        self.assertEqual(kq, {"x": 1})
        self.assertEqual(len(goi), 3)

    def test_xong_ngay_thi_khong_cho(self):
        goi = []
        cho_xong.cho(lambda: goi.append(1) or {"x": 1}, lambda t: True, han=10, nhip=10)
        self.assertEqual(len(goi), 1)

    def test_het_han_thi_tra_trang_thai_cuoi(self):
        kq = cho_xong.cho(lambda: {"x": 0}, lambda t: False, han=0.05, nhip=0.01)
        self.assertEqual(kq, {"x": 0})


def _lan(status="done", items=None, **them):
    return {"id": "r1", "status": status, "trigger": "auto", "finished_at": 100.0 if status != "running" else None, "ranh": True,
            "items": items or [], "error": None, **them}


class TongKetQuyTrinhTest(unittest.TestCase):
    def test_xong_tinh_tu_trang_thai_tung_video(self):
        kq = tang_xu_ly._tong_ket(_lan(items=[{"status": "done"}, {"status": "done"}, {"status": "error", "title": "V", "error": "hỏng"}, {"status": "skipped"}]))
        self.assertEqual((kq["trang_thai"], kq["xong"], kq["loi"], kq["bo_qua"]), ("xong", 2, 1, 1))
        self.assertIn("hỏng", kq["loi_chi_tiet"][0])

    def test_khong_co_video_nao_van_la_xong(self):
        self.assertEqual(tang_xu_ly._tong_ket(_lan())["xong"], 0)

    def test_moi_video_deu_loi_thi_nem_loi(self):
        with self.assertRaises(HTTPException) as ctx:
            tang_xu_ly._tong_ket(_lan(items=[{"status": "error", "title": "A", "error": "không có lời"}, {"status": "error", "title": "B", "error": "hết hạn mức"}]))
        self.assertIn("Cả 2 video", ctx.exception.detail)
        self.assertIn("hết hạn mức", ctx.exception.detail)

    def test_ca_lan_dung_vi_loi_thi_nem_loi(self):
        with self.assertRaises(HTTPException) as ctx:
            tang_xu_ly._tong_ket(_lan("error", error="Hết ổ đĩa"))
        self.assertIn("Hết ổ đĩa", ctx.exception.detail)

    def test_da_huy_khong_phai_loi(self):
        self.assertEqual(tang_xu_ly._tong_ket(_lan("cancelled"))["trang_thai"], "da_huy")

    def test_het_han_cho_thi_ghi_van_chay(self):
        self.assertEqual(tang_xu_ly._tong_ket(_lan("running"))["trang_thai"], "van_chay")

    def test_lan_chay_bi_thay_thi_ghi_khong_ro(self):
        self.assertEqual(tang_xu_ly._tong_ket(_lan("khong_ro"))["trang_thai"], "khong_ro")

    def test_ghi_chu_cua_lan_chay_duoc_giu(self):
        self.assertIn("đặt lại", tang_xu_ly._tong_ket(_lan(note="Đã đặt lại 2 video"))["ghi_chu"])


class ChayQuyTrinhTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(cho_xong, "NHIP", 0)
        p.start()
        self.addCleanup(p.stop)

    def test_cho_den_khi_quy_trinh_xong_roi_ghi_ket_qua_that(self):
        trang_thai = [_lan("running"), _lan("running"), _lan(items=[{"status": "done"}])]
        with mock.patch.object(quy_trinh, "run_now", return_value=_lan("running")) as chay, mock.patch.object(quy_trinh, "lan_chay", side_effect=trang_thai) as doc:
            kq = tang_xu_ly._chay_quy_trinh({"workflow_id": "wf"})
        chay.assert_called_once_with("wf", "auto")
        self.assertEqual(doc.call_count, 3)
        self.assertEqual((kq["trang_thai"], kq["xong"]), ("xong", 1))

    def test_chua_nha_may_thi_van_cho(self):
        """`finished_at` có rồi nhưng máy chưa nhả quy trình (`ranh` sai): chờ tiếp, kẻo việc kế tiếp gặp 409."""
        trang_thai = [_lan(ranh=False), _lan(ranh=True)]
        with mock.patch.object(quy_trinh, "run_now", return_value=_lan("running")), mock.patch.object(quy_trinh, "lan_chay", side_effect=trang_thai) as doc:
            tang_xu_ly._chay_quy_trinh({"workflow_id": "wf"})
        self.assertEqual(doc.call_count, 2)

    def test_bi_lan_khac_thay_thi_khong_cho_mai(self):
        with mock.patch.object(quy_trinh, "run_now", return_value=_lan("running")), mock.patch.object(quy_trinh, "lan_chay", return_value=None):
            kq = tang_xu_ly._chay_quy_trinh({"workflow_id": "wf"})
        self.assertEqual(kq["trang_thai"], "khong_ro")

    def test_may_ban_thi_loi_409_van_ra_ngoai(self):
        with mock.patch.object(quy_trinh, "run_now", side_effect=HTTPException(409, "Đang chạy quy trình «X»")):
            with self.assertRaises(HTTPException) as ctx:
                tang_xu_ly._chay_quy_trinh({"workflow_id": "wf"})
        self.assertEqual(ctx.exception.status_code, 409)


class CrawlMotKenhTest(unittest.TestCase):
    KENH = {"id": "k1", "name": "Kênh A", "platform": "YouTube"}

    def _chay(self, trang_thai):
        trang_thai = list(trang_thai)
        with mock.patch.object(cho_xong, "NHIP", 0), mock.patch("backend.kho_video.services.kenh._load_profiles", return_value=[self.KENH]), \
                mock.patch.object(crawl_kenh, "start_crawl", return_value={"id": "c1", "status": "listing"}), \
                mock.patch.object(crawl_kenh, "crawl_state", side_effect=trang_thai), mock.patch.object(quy_trinh, "notify_crawl_done") as bao:
            try:
                return tang_luu_tru._crawl_mot_kenh({"profile_id": "k1", "limit": 5}), bao
            except HTTPException as e:
                return e, bao

    def test_xong_thi_ghi_ket_qua_that_va_bao_quy_trinh_after_crawl(self):
        kq, bao = self._chay([{"status": "running"}, {"status": "done", "total": 5, "saved": 3, "skipped": 1, "failed": 1}])
        self.assertEqual((kq["trang_thai"], kq["luu"], kq["bo_qua"], kq["loi"], kq["tong"]), ("xong", 3, 1, 1, 5))
        bao.assert_called_once_with()

    def test_loi_thi_nem_loi_va_khong_bao_quy_trinh(self):
        kq, bao = self._chay([{"status": "error", "error": "Bilibili đang chặn (412)"}])
        self.assertIsInstance(kq, HTTPException)
        self.assertIn("412", kq.detail)
        bao.assert_not_called()

    def test_huy_thi_khong_bao_quy_trinh(self):
        kq, bao = self._chay([{"status": "cancelled", "total": 5, "saved": 0, "skipped": 0, "failed": 0}])
        self.assertEqual(kq["trang_thai"], "da_huy")
        bao.assert_not_called()

    def test_bi_day_khoi_bo_nho_thi_khong_cho_mai(self):
        kq, bao = self._chay([None])
        self.assertEqual(kq["trang_thai"], "khong_ro")
        bao.assert_not_called()


class QuetKenhTest(unittest.TestCase):
    def _chay(self, lan_cuoi):
        with mock.patch.object(cho_xong, "NHIP", 0), mock.patch.object(lich, "run_now", return_value={"id": "l1", "status": "running", "finished_at": None, "items": []}), \
                mock.patch.object(lich, "lan_chay", side_effect=[{"id": "l1", "status": "running", "finished_at": None, "items": []}, lan_cuoi]):
            try:
                return tang_luu_tru._quet_kenh({})
            except HTTPException as e:
                return e

    def test_cong_so_luong_cac_kenh(self):
        kq = self._chay({"status": "done", "finished_at": 5.0, "items": [{"name": "A", "status": "done", "saved": 2, "skipped": 0, "failed": 0},
                                                                         {"name": "B", "status": "done", "saved": 1, "skipped": 4, "failed": 1}]})
        self.assertEqual((kq["trang_thai"], kq["kenh"], kq["luu"], kq["bo_qua"], kq["loi"]), ("xong", 2, 3, 4, 1))

    def test_moi_kenh_deu_loi_thi_nem_loi(self):
        e = self._chay({"status": "done", "finished_at": 5.0, "items": [{"name": "A", "status": "error", "error": "412"}]})
        self.assertIsInstance(e, HTTPException)
        self.assertIn("Mọi kênh đều lỗi", e.detail)

    def test_mot_phan_kenh_loi_van_xong_nhung_nhac_kenh_loi(self):
        kq = self._chay({"status": "done", "finished_at": 5.0, "items": [{"name": "A", "status": "done", "saved": 1}, {"name": "B", "status": "error", "error": "412"}]})
        self.assertEqual(kq["trang_thai"], "xong")
        self.assertIn("412", kq["kenh_loi"][0])


class TrangThaiLanChayTest(unittest.TestCase):
    def test_quy_trinh_lan_chay_theo_ma_va_ranh(self):
        run = {"id": "r1", "status": "done", "trigger": "auto", "started_at": 1.0, "finished_at": 2.0, "items": [], "ok": 0, "failed": 0, "skipped": 0, "error": None}
        with mock.patch.dict(quy_trinh._runs, {"wf": run}, clear=True), mock.patch.object(quy_trinh, "_active", "wf"):
            self.assertFalse(quy_trinh.lan_chay("wf", "r1")["ranh"])               # còn giữ máy
            self.assertIsNone(quy_trinh.lan_chay("wf", "r_khac"))                  # đã có lần khác thay
            self.assertIsNone(quy_trinh.lan_chay("khong_co"))
        with mock.patch.dict(quy_trinh._runs, {"wf": run}, clear=True), mock.patch.object(quy_trinh, "_active", None):
            self.assertTrue(quy_trinh.lan_chay("wf")["ranh"])

    def test_lich_lan_chay_theo_ma(self):
        routine = {"id": "l1", "status": "done", "trigger": "auto", "started_at": 1.0, "finished_at": 2.0, "items": [], "saved": 0, "skipped": 0, "failed": 0, "error": None}
        with mock.patch.object(lich, "_current", routine):
            self.assertEqual(lich.lan_chay("l1")["status"], "done")
            self.assertIsNone(lich.lan_chay("l_khac"))
        with mock.patch.object(lich, "_current", None):
            self.assertIsNone(lich.lan_chay("l1"))


class CaDb(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self._ban_va = [mock.patch.object(csdl_lich_tang, "DB_FILE", Path(self._tam.name) / "lich_tang.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                        mock.patch.dict(lich_tang._dang_ky, {}, clear=True), mock.patch.object(cho_xong, "NHIP", 0)]
        for b in self._ban_va:
            b.start()
        tang_luu_tru.dang_ky_viec()
        tang_xu_ly.dang_ky_viec()

    def tearDown(self):
        for b in reversed(self._ban_va):
            b.stop()
        self._tam.cleanup()


class LanChayVietThatTest(CaDb):
    """Từ đầu đến cuối qua lich_tang: lần chạy của việc lịch phản ánh đúng kết quả của quy trình."""

    def _chay(self, lan_cuoi):
        with mock.patch.object(quy_trinh, "lookup", return_value={"id": "wf"}):
            viec = lich_tang.tao("xu_ly", "chay_quy_trinh", "Xử lý A", tham_so={"workflow_id": "wf"})
        with mock.patch.object(quy_trinh, "run_now", return_value=_lan("running")), mock.patch.object(quy_trinh, "lan_chay", side_effect=[_lan("running"), lan_cuoi]):
            lich_tang._chay_viec(lich_tang.lay("xu_ly", viec["id"]), "tay")
        return lich_tang.lich_su("xu_ly", viec["id"])[0]

    def test_quy_trinh_xong_thi_lan_chay_xong_kem_so_lieu(self):
        ls = self._chay(_lan(items=[{"status": "done"}]))
        self.assertEqual(ls["trang_thai"], "xong")
        self.assertIn('"xong": 1', ls["ket_qua"])

    def test_quy_trinh_loi_thi_lan_chay_ghi_loi_khong_con_dau_thanh_cong_gia(self):
        ls = self._chay(_lan(items=[{"status": "error", "title": "V", "error": "Meta AI chưa đăng nhập"}]))
        self.assertEqual(ls["trang_thai"], "loi")
        self.assertIn("Meta AI chưa đăng nhập", ls["loi"])


class DonDepKhoiDongTest(CaDb):
    def test_dong_lai_lan_chay_bi_cat_ngang_va_giu_nguyen_lan_da_xong(self):
        viec = lich_tang.tao("luu_tru", "quet_kenh", "Quét")
        with csdl_lich_tang.phien() as s:
            from backend.database.models.lich_tang import LanChay
            s.add(LanChay(id="dang", viec_id=viec["id"], tang="luu_tru", kieu="auto", bat_dau=time.time()))
            s.add(LanChay(id="xong", viec_id=viec["id"], tang="luu_tru", kieu="auto", bat_dau=time.time() - 9, ket_thuc=time.time() - 8, trang_thai="xong"))
        self.assertEqual(lich_tang.don_dep_khoi_dong(), 1)
        ls = {x["id"]: x for x in lich_tang.lich_su("luu_tru", viec["id"])}
        self.assertEqual(ls["dang"]["trang_thai"], "loi")
        self.assertIn("khởi động lại", ls["dang"]["loi"])
        self.assertIsNotNone(ls["dang"]["ket_thuc"])
        self.assertEqual(ls["xong"]["trang_thai"], "xong")
        self.assertEqual(lich_tang.don_dep_khoi_dong(), 0)

    def test_start_scheduler_don_dep_truoc_khi_bat_luong(self):
        with mock.patch.dict("os.environ", {"LICH_TANG": "1"}), mock.patch.object(lich_tang, "don_dep_khoi_dong") as don, \
                mock.patch.object(lich_tang.threading, "Thread") as luong, mock.patch.object(lich_tang, "_da_bat", set()):
            lich_tang.start_scheduler()
        don.assert_called_once_with()
        self.assertEqual(luong.call_count, len(lich_tang.TANG))

    def test_tat_lich_thi_khong_dong_toi_co_so_du_lieu(self):
        with mock.patch.dict("os.environ", {"LICH_TANG": "0"}), mock.patch.object(lich_tang, "don_dep_khoi_dong") as don:
            lich_tang.start_scheduler()
        don.assert_not_called()

    def test_loi_khi_don_dep_khong_chan_viec_bat_lich(self):
        with mock.patch.dict("os.environ", {"LICH_TANG": "1"}), mock.patch.object(lich_tang, "don_dep_khoi_dong", side_effect=RuntimeError("khoá")), \
                mock.patch.object(lich_tang.threading, "Thread") as luong, mock.patch.object(lich_tang, "_da_bat", set()):
            lich_tang.start_scheduler()
        self.assertEqual(luong.call_count, len(lich_tang.TANG))


class ViecLoiGanDayTest(CaDb):
    BAY_GIO = 1_000_000.0

    def setUp(self):
        super().setUp()
        lich_tang.dang_ky("studio", "viec_mau", lambda ts: None, "mẫu")

    def _them_lan(self, viec, bat_dau, trang_thai, loi=""):
        from backend.database.models.lich_tang import LanChay
        with csdl_lich_tang.phien() as s:
            s.add(LanChay(id=f"{viec['id']}-{bat_dau}", viec_id=viec["id"], tang=viec["tang"], kieu="auto", bat_dau=bat_dau, ket_thuc=bat_dau + 1, trang_thai=trang_thai, loi=loi))

    def _loi(self, trong_giay=24 * 3600):
        return lich_tang.viec_loi_gan_day(trong_giay, self.BAY_GIO)

    def test_chi_lay_viec_ma_lan_chay_gan_nhat_loi_trong_han(self):
        viec = lich_tang.tao("luu_tru", "quet_kenh", "Lấy video")
        self._them_lan(viec, self.BAY_GIO - 3600, "loi", "Bilibili chặn 412")
        self.assertEqual([(v["tang"], v["ten"], v["loi"], v["bat"]) for v in self._loi()], [("luu_tru", "Lấy video", "Bilibili chặn 412", False)])
        self.assertEqual(self._loi(1800), [])                                      # lỗi đã quá hạn nhắc
        self._them_lan(viec, self.BAY_GIO - 60, "xong")                           # chạy lại thành công: lỗi đã qua
        self.assertEqual(self._loi(), [])

    def test_gom_nhieu_tang_bo_qua_viec_chua_chay_va_viec_chay_xong(self):
        a = lich_tang.tao("luu_tru", "quet_kenh", "A")
        b = lich_tang.tao("studio", "viec_mau", "B")
        lich_tang.tao("luu_tru", "quet_kenh", "Chưa chạy bao giờ")
        tot = lich_tang.tao("studio", "viec_mau", "Chạy tốt")
        self._them_lan(a, self.BAY_GIO - 10, "loi", "x")
        self._them_lan(b, self.BAY_GIO - 20, "loi", "y")
        self._them_lan(tot, self.BAY_GIO - 30, "xong")
        self.assertEqual(sorted(v["ten"] for v in self._loi()), ["A", "B"])

    def test_lan_chay_dang_chay_hoac_chua_ket_thuc_khong_tinh_la_loi(self):
        viec = lich_tang.tao("luu_tru", "quet_kenh", "A")
        self._them_lan(viec, self.BAY_GIO - 10, "chay")
        self.assertEqual(self._loi(), [])


class BoDemBuBuocTest(unittest.TestCase):
    def setUp(self):
        self.ds = [{"id": "a"}, {"id": "b", "bu_buoc": {"cover": 1, "edit": 2}}]
        for p in (mock.patch.object(lib, "_load_index", side_effect=lambda: self.ds), mock.patch.object(lib, "_save_index")):
            p.start()
            self.addCleanup(p.stop)

    def test_tang_theo_tung_cong_doan(self):
        self.assertEqual(lib.bu_buoc_tang("a", "cover"), 1)
        self.assertEqual(lib.bu_buoc_tang("a", "cover"), 2)
        self.assertEqual(lib.bu_buoc_tang("a", "edit"), 1)
        self.assertEqual(self.ds[0]["bu_buoc"], {"cover": 2, "edit": 1})
        self.assertEqual(lib.bu_buoc_tang("khong_co", "cover"), 0)

    def test_xoa_mot_so_cong_doan_hoac_het(self):
        self.assertTrue(lib.bu_buoc_xoa("b", ["cover"]))
        self.assertEqual(self.ds[1]["bu_buoc"], {"edit": 2})
        self.assertTrue(lib.bu_buoc_xoa("b"))
        self.assertNotIn("bu_buoc", self.ds[1])
        self.assertFalse(lib.bu_buoc_xoa("b"))
        self.assertFalse(lib.bu_buoc_xoa("a"))

    def test_xoa_cong_doan_thi_xoa_ca_khoa_phu_cua_no(self):
        """Khoá phụ "<công đoạn>~tam" (số lần đã trả lại lượt vì lỗi tạm thời của AI) đi theo công đoạn: bù xong hay bấm Làm lại thì đếm lại từ đầu."""
        self.ds[1]["bu_buoc"] = {"newcover": 1, "newcover~tam": 2, "cover~tam": 1, "edit": 2}
        self.assertTrue(lib.bu_buoc_xoa("b", ["newcover"]))
        self.assertEqual(self.ds[1]["bu_buoc"], {"cover~tam": 1, "edit": 2})


if __name__ == "__main__":
    unittest.main()
