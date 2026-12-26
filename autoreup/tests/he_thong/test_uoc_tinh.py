"""Ước tính thời gian xử lý (he_thong/services/uoc_tinh.py): học từ lần chạy thật, hệ số khởi điểm khi chưa có mẫu."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.routes import kho as routes
from backend.kho_video.models.kho import LibraryEstimate
from backend.he_thong.services import uoc_tinh
from backend.kho_video.services import kho as lib


class CaUocTinh(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._patches = [mock.patch.object(uoc_tinh, "FILE_THOI_GIAN", self.root / "timings.json"),
                         mock.patch.object(lib, "LIBRARY_DIR", self.root / "kho"),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "kho" / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        (self.root / "kho").mkdir()
        lib._save_index([
            {"id": "a", "key": "k:a", "url": "", "title": "A", "rel": "B/a.mp4", "ext": "mp4", "size": 1, "duration": 100,
             "platform": "Bilibili", "added_at": "2026-10-01T10:00:00"},
            {"id": "y", "key": "k:y", "url": "https://youtu.be/x", "title": "Y", "rel": "Y/y.mp4", "ext": "mp4", "size": 1, "duration": 200,
             "platform": "YouTube", "added_at": "2026-10-01T10:00:01"},
        ])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class GhiNhanTest(CaUocTinh):
    def test_dung_he_so_mac_dinh_khi_chua_co_mau(self):
        self.assertEqual(uoc_tinh.ti_le_trung_binh("job"), (uoc_tinh.HE_SO_MAC_DINH["job"], 0))

    def test_ti_le_trung_vi_tinh_tren_giay_video_moi_ngon_ngu(self):
        uoc_tinh.ghi_lan_chay("job", 100, 100)
        uoc_tinh.ghi_lan_chay("job", 100, 400, so_ngon_ngu=2)
        uoc_tinh.ghi_lan_chay("job", 100, 300)
        self.assertEqual(uoc_tinh.ti_le_trung_binh("job"), (2.0, 3))
        self.assertEqual(uoc_tinh.ti_le_trung_binh("asr")[1], 0)

    def test_bo_qua_mau_khong_hop_ly(self):
        uoc_tinh.ghi_lan_chay("job", 2, 10)
        uoc_tinh.ghi_lan_chay("job", 100, 0)
        uoc_tinh.ghi_lan_chay("job", None, 50)
        uoc_tinh.ghi_lan_chay("job", 100, 100 * (uoc_tinh.TI_LE_TOI_DA + 1))
        uoc_tinh.ghi_lan_chay("khac", 100, 50)
        self.assertEqual(uoc_tinh.ti_le_trung_binh("job")[1], 0)

    def test_chi_giu_so_mau_moi_nhat(self):
        for so in range(uoc_tinh.SO_MAU_TOI_DA + 7):
            uoc_tinh.ghi_lan_chay("asr", 100, 50 + so)
        self.assertEqual(uoc_tinh.ti_le_trung_binh("asr")[1], uoc_tinh.SO_MAU_TOI_DA)

    def test_file_hong_duoc_dung_he_so_va_ghi_lai(self):
        (self.root / "timings.json").write_text("{không phải json", encoding="utf-8")
        self.assertEqual(uoc_tinh.ti_le_trung_binh("job"), (uoc_tinh.HE_SO_MAC_DINH["job"], 0))
        uoc_tinh.ghi_lan_chay("job", 100, 100)
        self.assertEqual(uoc_tinh.ti_le_trung_binh("job"), (1.0, 1))


class DuDoanTest(CaUocTinh):
    def test_chi_uoc_tinh_nhan_dang_khi_thieu_loi_goc_va_khong_phai_youtube(self):
        ket_qua = uoc_tinh.uoc_tinh(["a", "y"], 1)
        theo_ma = {muc["id"]: muc for muc in ket_qua["items"]}
        self.assertTrue(theo_ma["a"]["asr"])
        self.assertFalse(theo_ma["y"]["asr"])
        self.assertEqual(theo_ma["a"]["sec"], round(100 * 0.5 + 100 * 1.0))
        self.assertEqual(theo_ma["y"]["sec"], round(200 * 1.0))
        self.assertEqual(ket_qua["total"], theo_ma["a"]["sec"] + theo_ma["y"]["sec"])
        self.assertFalse(ket_qua["learned"])

    def test_loi_goc_da_luu_thi_khong_can_nhan_dang(self):
        with mock.patch.object(lib, "get_cues", return_value=("zh", [{"s": 0}])):
            self.assertFalse(uoc_tinh.uoc_tinh(["a"], 1)["items"][0]["asr"])

    def test_nhieu_ngon_ngu_tang_thoi_gian_va_dung_mau_da_hoc(self):
        uoc_tinh.ghi_lan_chay("job", 100, 50)
        mot, ba = uoc_tinh.uoc_tinh(["y"], 1), uoc_tinh.uoc_tinh(["y"], 3)
        self.assertEqual((mot["job"], ba["job"]), (100, 300))
        self.assertTrue(mot["learned"])
        self.assertEqual(mot["samples"]["job"], 1)

    def test_bo_qua_ma_muc_kho_khong_ton_tai(self):
        self.assertEqual(uoc_tinh.uoc_tinh(["khong-co"], 1)["items"], [])

    def test_route_tra_ve_ket_qua_uoc_tinh(self):
        ket_qua = asyncio.run(routes.uoc_tinh_thoi_gian_muc_kho(LibraryEstimate(item_ids=["a"], langs=2)))
        self.assertEqual(ket_qua["items"][0]["id"], "a")
        self.assertGreater(ket_qua["total"], 0)


if __name__ == "__main__":
    unittest.main()
