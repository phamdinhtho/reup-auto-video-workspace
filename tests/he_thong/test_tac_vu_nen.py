"""/api/activity: dữ liệu gọn cho khung hoạt động nổi (lưu kênh, lưu video, quy trình theo lịch)."""

import asyncio
import time
import unittest
from unittest import mock

from backend.he_thong.routes import tac_vu_nen
from backend.kho_video.services import kho
from backend.kho_video.services import crawl_kenh as luu_kenh
from backend.tu_dong_hoa.services import quy_trinh


def _tao_luot_luu_kenh(ma, trang_thai="running", nhat_ky=None, **tuy_chon):
    luot = {"id": ma, "profile_id": "p1", "name": "小贝饿了", "platform": "Bilibili", "limit": 20, "offset": 0, "status": trang_thai,
         "total": 20, "done": 3, "saved": 1, "skipped": 1, "failed": 1, "current": "Video đang xử lý", "error": None,
         "errors": [{"title": "x", "error": "y"}], "log": nhat_ky if nhat_ky is not None else [], "cancel": False, "job_id": "j1",
         "created": time.time()}
    luot.update(tuy_chon)
    return luot


class TacVuNenTest(unittest.TestCase):
    def setUp(self):
        self._ban_sao = dict(luu_kenh._crawls)
        luu_kenh._crawls.clear()

    def tearDown(self):
        luu_kenh._crawls.clear()
        luu_kenh._crawls.update(self._ban_sao)

    def _lay_du_lieu(self, cac_luot=None):
        with mock.patch.object(quy_trinh, "public_runs", return_value=cac_luot or []), \
                mock.patch.object(kho, "active_jobs", return_value=[{"id": "j", "status": "downloading", "percent": 40,
                                                                      "url": "u", "platform": "Bilibili", "title": "T"}]):
            return asyncio.run(tac_vu_nen.lay_tac_vu_nen())

    def test_luot_luu_kenh_gon_va_nhat_ky_bi_cat(self):
        nhat_ky = [{"title": f"v{i}", "status": "saved", "error": None, "at": float(i)} for i in range(100)]
        luu_kenh._crawls["c1"] = _tao_luot_luu_kenh("c1", nhat_ky=nhat_ky)
        du_lieu = self._lay_du_lieu()
        luot = du_lieu["crawls"][0]
        self.assertEqual((luot["id"], luot["status"], luot["done"], luot["total"]), ("c1", "running", 3, 20))
        self.assertEqual(len(luot["log"]), tac_vu_nen.NHAT_KY_LUU_KENH_TOI_DA)
        self.assertEqual(luot["log"][-1]["title"], "v99")
        for truong_rieng_tu in ("cancel", "job_id", "profile_id", "errors"):
            self.assertNotIn(truong_rieng_tu, luot)

    def test_luot_luu_kenh_da_xong_co_thoi_diem_ket_thuc(self):
        luu_kenh._crawls["c2"] = _tao_luot_luu_kenh("c2", trang_thai="done", finished_at=1234.5)
        luot = self._lay_du_lieu()["crawls"][0]
        self.assertEqual((luot["status"], luot["finished_at"]), ("done", 1234.5))

    def test_tac_vu_va_quy_trinh_duoc_tra_ve(self):
        luot = {"id": "r1", "workflow_id": "w1", "name": "Quy trình A", "status": "running", "stage": "Dịch", "trigger": "manual",
               "started_at": 1.0, "finished_at": None, "ok": 1, "failed": 0, "skipped": 0, "error": None,
               "items": [{"id": "i1", "title": "V1", "status": "running", "stage": "Dịch", "platform": "Bilibili", "job_id": "j9"},
                         {"id": "i2", "title": "V2", "status": "running", "stage": "Nhận dạng giọng nói", "platform": "Bilibili", "job_id": None}]}
        du_lieu = self._lay_du_lieu(cac_luot=[luot])
        self.assertEqual(du_lieu["jobs"][0]["percent"], 40)
        ket_qua = du_lieu["runs"][0]
        self.assertEqual((ket_qua["name"], ket_qua["total"]), ("Quy trình A", 2))
        # `id` (mã mục Kho) và `job_id` phải có để khung hoạt động mở đúng video ở tab Quy trình; chưa có tác vụ thì job_id là None
        self.assertEqual(ket_qua["items"], [
            {"id": "i1", "title": "V1", "status": "running", "stage": "Dịch", "job_id": "j9"},
            {"id": "i2", "title": "V2", "status": "running", "stage": "Nhận dạng giọng nói", "job_id": None},
        ])

    def test_trang_quy_trinh_3_nhan_du_truong_de_ve_bang_tien_trinh(self):
        """Lỗi thật (phát hiện khi chạy thử Quy trình 3 ngày 04/11/2026): route cắt mỗi video còn năm trường nên bảng tiến trình của trang Quy trình 3 không thấy thành phẩm,
        bước viết lại tên, lấy ảnh bìa gốc, làm mới ảnh bìa, và cả `crawl` của lần chạy."""
        muc = {"id": "i1", "title": "V1", "status": "running", "stage": "Đang tạo ảnh bìa mới", "job_id": None, "platform": "YouTube", "percent": None,
               "product_id": "p1", "meta": "same", "meta_title": "V1", "cover_goc": "done", "cover_goc_note": "", "cover": "running", "dang": "ok",
               "error": None, "ban_nhap_noi_bo": "không được lộ"}
        luot = {"id": "r1", "workflow_id": "w1", "name": "Q3", "status": "running", "items": [muc], "crawl": [{"id": "k1", "name": "Kênh", "status": "done", "saved": 1}]}
        ket_qua = self._lay_du_lieu(cac_luot=[luot])["runs"][0]
        it = ket_qua["items"][0]
        for khoa in ("product_id", "meta", "meta_title", "cover_goc", "cover_goc_note", "cover", "dang", "error"):
            self.assertEqual(it[khoa], muc[khoa], khoa)
        self.assertNotIn("ban_nhap_noi_bo", it)                     # vẫn là danh sách trắng: trường lạ không lọt ra
        self.assertNotIn("platform", it)
        self.assertEqual(ket_qua["crawl"][0]["name"], "Kênh")

    def test_muc_chua_co_truong_quy_trinh_3_van_chi_co_nam_truong(self):
        luot = {"id": "r1", "workflow_id": "w1", "name": "Q1", "status": "running", "items": [{"id": "i1", "title": "V", "status": "queued"}]}
        it = self._lay_du_lieu(cac_luot=[luot])["runs"][0]["items"][0]
        self.assertEqual(sorted(it), ["id", "job_id", "stage", "status", "title"])

    def test_kho_tat_thi_tra_du_lieu_rong(self):
        with mock.patch.object(kho, "LIBRARY_ENABLED", False):
            du_lieu = asyncio.run(tac_vu_nen.lay_tac_vu_nen())
        self.assertEqual((du_lieu["crawls"], du_lieu["jobs"], du_lieu["runs"]), ([], [], []))


class LuotQuyTrinhCongKhaiTest(unittest.TestCase):
    def test_bo_sung_ten_va_ma_quy_trinh(self):
        luot = {"id": "r1", "status": "done", "items": [], "ok": 0, "failed": 0, "skipped": 0, "cancel": False}
        with mock.patch.object(quy_trinh, "_runs", {"w1": luot}), \
                mock.patch.object(quy_trinh, "_load", return_value=[{"id": "w1", "name": "Quy trình A"}]):
            ket_qua = quy_trinh.public_runs()
        self.assertEqual((ket_qua[0]["workflow_id"], ket_qua[0]["name"]), ("w1", "Quy trình A"))


if __name__ == "__main__":
    unittest.main()
