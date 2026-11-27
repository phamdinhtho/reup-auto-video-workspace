"""Nút Tạm dừng / Chạy tiếp của quy trình (27/11/2026, người dùng: "thêm nút tạm dừng cho quy trình"): tạm dừng thì video đang lồng tiếng được TẠM DỪNG
(không huỷ), lịch tự chạy dừng; chạy tiếp thì video dở chạy tiếp bằng chính tác vụ cũ. Kho, lịch và tác vụ đều giả."""

import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.giong_noi.services import long_tieng
from backend.shared.tac_vu import co_so_tac_vu as cs
from backend.tang.services import tang_xu_ly
from backend.he_thong.services import chu_y
from backend.tu_dong_hoa.services import quy_trinh


class _Nen(unittest.TestCase):
    def setUp(self):
        self.wfs = [{"id": "w1", "name": "QT", "options": {"langs": ["vi"]}, "sources": [], "limit": 1,
                     "schedule": {"enabled": True, "mode": "interval", "every_hours": 3, "next_run": 1.0}}]
        self.hang = [{"id": "c1", "wf_id": "w1"}, {"id": "c2", "wf_id": "w2"}]
        self.ket_thuc = []
        for p in (mock.patch.object(quy_trinh, "_load", lambda: self.wfs), mock.patch.object(quy_trinh, "_save", lambda wfs: None),
                  mock.patch.object(quy_trinh, "_doc_hang_cho", lambda: list(self.hang)),
                  mock.patch.object(quy_trinh, "_ghi_hang_cho", lambda ds: setattr(self, "hang", ds)),
                  mock.patch.object(quy_trinh, "_ket_thuc_cho", lambda m, st, ghi: self.ket_thuc.append((m["id"], st)))):
            p.start()
            self.addCleanup(p.stop)


class TamDungTest(_Nen):
    def test_khi_ranh_chi_danh_dau_va_bo_lan_cho(self):
        kq = quy_trinh.tam_dung("w1")
        self.assertEqual(kq, {"tam_dung": True, "dang_chay": False})
        self.assertTrue(self.wfs[0]["tam_dung"]["luc"])
        self.assertTrue(quy_trinh.dang_tam_dung("w1"))
        self.assertEqual([m["id"] for m in self.hang], ["c2"], "lần chờ của quy trình khác giữ nguyên")
        self.assertEqual(self.ket_thuc, [("c1", "cancelled")])

    def test_dang_chay_thi_danh_dau_lan_chay(self):
        run = {"cancel": False, "pre_job": None}
        with mock.patch.object(quy_trinh, "_active", "w1"), mock.patch.dict(quy_trinh._runs, {"w1": run}):
            self.assertTrue(quy_trinh.tam_dung("w1")["dang_chay"])
        self.assertTrue(run["tam_dung"] and run["cancel"], "không nhận video kế tiếp")

    def test_tac_vu_dang_chay_duoc_tam_dung_chu_khong_huy(self):
        job = {"status": "running"}
        self.assertTrue(quy_trinh._dung_tac_vu_theo_lan_chay(job, {"tam_dung": True, "cancel": True}))
        self.assertTrue(job["pause"] and job["cancel"])
        huy = {"status": "running"}
        self.assertTrue(quy_trinh._dung_tac_vu_theo_lan_chay(huy, {"cancel": True}))
        self.assertNotIn("pause", huy, "huỷ thì không tạm dừng")
        self.assertFalse(quy_trinh._dung_tac_vu_theo_lan_chay({"status": "running"}, {"cancel": False}))

    def test_lan_tu_chay_bi_chan_nhung_khong_tinh_la_loi_o_tang_xu_ly(self):
        self.wfs[0]["tam_dung"] = {"luc": 1}
        with mock.patch.object(quy_trinh.lib, "require_library"):
            with self.assertRaises(HTTPException) as cm:
                quy_trinh.run_now("w1", "auto")
        self.assertEqual(cm.exception.status_code, 409)
        with mock.patch.object(quy_trinh, "run_now") as chay:
            kq = tang_xu_ly._chay_quy_trinh({"workflow_id": "w1"})
        chay.assert_not_called()
        self.assertEqual(kq["trang_thai"], "tam_dung")

    def test_tong_ket_lan_chay_tam_dung(self):
        self.assertEqual(tang_xu_ly._tong_ket({"status": "paused", "finished_at": 5, "items": [{"status": "paused"}]})["trang_thai"], "tam_dung")


class ChayTiepTest(_Nen):
    def test_bo_dau_tam_dung_va_chay_tiep_video_do(self):
        self.wfs[0]["tam_dung"] = {"luc": 1}
        snap = [({"id": "v1", "flow": {"status": "paused", "job_id": "j1", "by": "QT", "attempts": 2, "langs": ["vi"]}}, {}),
                ({"id": "v2", "flow": {"status": "paused", "job_id": "j2", "by": "QT khác", "attempts": 1}}, {}),
                ({"id": "v3", "flow": {"status": "paused", "job_id": "j3", "by": "QT", "cat": True}}, {}),         # server cắt ngang: đã tự làm tiếp
                ({"id": "v4", "flow": None}, {})]
        with mock.patch.object(quy_trinh, "_snapshot", return_value=snap), mock.patch.object(quy_trinh, "_matches", return_value=True), \
                mock.patch.object(quy_trinh.lib, "set_flow") as ghi, mock.patch.object(quy_trinh, "run_now", return_value={"id": "r"}) as chay:
            self.assertEqual(quy_trinh.chay_tiep("w1"), {"id": "r"})
        self.assertNotIn("tam_dung", self.wfs[0])
        ghi.assert_called_once_with("v1", "paused", job_id="j1", langs=["vi"], by="QT", attempts=1, cat=True)
        chay.assert_called_once_with("w1", "manual", ["v1"])

    def test_khong_co_video_do_thi_chay_nhu_thuong(self):
        with mock.patch.object(quy_trinh, "_snapshot", return_value=[]), mock.patch.object(quy_trinh, "run_now", return_value={}) as chay:
            quy_trinh.chay_tiep("w1")
        chay.assert_called_once_with("w1", "manual", None)


class TacVuNguoiDungTamDungTest(unittest.TestCase):
    def test_chi_dung_lai_khi_duoc_phep(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        req = long_tieng.DubJob(langs=["vi"], cues=[[0.0, 1.5, "你好"]], video={"kind": "library", "ref": "x"})
        luu = req.model_dump(exclude={"video", "audio", "cues", "meta"})
        job = {"id": "j1", "kind": "dub", "status": "paused", "stage": "Đã tạm dừng", "dir": tam.name,
               "resume": {"req": {**luu, "emotion": True}, "cues": long_tieng._cues_chuan(req.cues)}}
        with mock.patch.dict(long_tieng._cac_tac_vu, {"j1": job}), mock.patch.object(long_tieng, "chay_tiep_tac_vu", return_value="j1") as tiep:
            self.assertIsNone(long_tieng.chay_tiep_neu_bi_cat("j1", req), "mặc định: video người dùng tạm dừng thì không tự lấy")
            self.assertEqual(long_tieng.chay_tiep_neu_bi_cat("j1", req, ca_tam_dung=True), "j1")
        tiep.assert_called_once()


class CanChuYTest(unittest.TestCase):
    def test_noi_ro_quy_trinh_dang_tam_dung(self):
        tp = {"id": "p", "title": "TP", "quy_trinh": "QT", "san_sang": False, "ly_do": ["x"], "tuoi_gio": 1, "co_viec_dang_bat": True,
              "chan": {"nguon": "g", "buoc": [{"key": "translate", "label": "Dịch", "state": "pending", "error": None, "at": None}]},
              "tu_lam": {"wf": "QT", "vi_tri": 0, "limit": 1, "lich": False, "tam_dung": True, "next_run": None}}
        with mock.patch.object(chu_y, "_nguyen_nhan_da_het", return_value=""):
            muc = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, 1000.0, viec_loi=[], cac_tp=[tp])[0]
        self.assertIn("quy trình «QT» đang tạm dừng", muc["detail"])
        self.assertEqual(muc["level"], chu_y.CANH_BAO)


if __name__ == "__main__":
    unittest.main()
