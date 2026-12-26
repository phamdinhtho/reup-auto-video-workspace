"""Video đang xử lý mà server khởi động lại (27/11/2026, người dùng: trạng thái ghi "Đang xử lý 1" mà không có gì xoay; chốt "quy trình tự làm tiếp").

Tác vụ lồng tiếng bị cắt ngang được nạp lại ở trạng thái tạm dừng với chữ `DUNG_KHI_KHOI_DONG`; dấu `flow` của video có `cat`. Quy trình theo lịch coi video đó là
việc cần làm (`_eligible`) và chạy tiếp ĐÚNG tác vụ cũ khi yêu cầu không đổi (`long_tieng.chay_tiep_neu_bi_cat`). Video tạm dừng do người dùng bấm thì giữ nguyên.
Không chạy lồng tiếng thật: phần chạy tiếp được thay bằng hàm giả."""

import tempfile
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng
from backend.shared.tac_vu import co_so_tac_vu as cs
from backend.tu_dong_hoa.services import quy_trinh

CUES = [[0.0, 1.5, "你好"], [2.0, 1.0, "再见"]]


def yeu_cau(**them) -> DubJob:
    return DubJob(**{"video": EditSource(kind="library", ref="m1"), "cues": CUES, "langs": ["vi"], **them})


class EligibleTest(unittest.TestCase):
    def test_bi_cat_con_luot_thi_lam_tiep(self):
        self.assertTrue(quy_trinh._eligible({"status": "paused", "cat": True, "attempts": 1}))

    def test_tam_dung_do_nguoi_dung_thi_giu_nguyen(self):
        self.assertFalse(quy_trinh._eligible({"status": "paused", "attempts": 0}))
        self.assertFalse(quy_trinh._eligible({"status": "paused", "cat": False, "attempts": 0}))

    def test_bi_cat_het_luot_thi_thoi(self):
        self.assertFalse(quy_trinh._eligible({"status": "paused", "cat": True, "attempts": quy_trinh.MAX_ATTEMPTS}))

    def test_cac_truong_hop_cu_khong_doi(self):
        self.assertTrue(quy_trinh._eligible(None))
        self.assertTrue(quy_trinh._eligible({"status": "error", "attempts": 2}))
        self.assertFalse(quy_trinh._eligible({"status": "error", "attempts": 3}))
        self.assertFalse(quy_trinh._eligible({"status": "running", "cat": True, "attempts": 0}))
        self.assertFalse(quy_trinh._eligible({"status": "done", "attempts": 0}))


class NhanDienBiCatTest(unittest.TestCase):
    def test_chi_tam_dung_vi_khoi_dong_lai(self):
        self.assertTrue(cs.bi_cat_khi_khoi_dong({"status": "paused", "stage": cs.DUNG_KHI_KHOI_DONG}))
        self.assertFalse(cs.bi_cat_khi_khoi_dong({"status": "paused", "stage": "Chờ duyệt phụ đề"}))
        self.assertFalse(cs.bi_cat_khi_khoi_dong({"status": "running", "stage": cs.DUNG_KHI_KHOI_DONG}))
        self.assertFalse(cs.bi_cat_khi_khoi_dong(None))


class ChayTiepNeuBiCatTest(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self.addCleanup(self._tam.cleanup)
        luu = yeu_cau().model_dump(exclude={"video", "audio", "cues", "meta"})
        self.job = {"id": "j1", "kind": "dub", "status": "paused", "stage": cs.DUNG_KHI_KHOI_DONG, "dir": self._tam.name,
                    "resume": {"req": luu, "cues": long_tieng._cues_chuan(CUES)}}
        p = mock.patch.dict(long_tieng._cac_tac_vu, {"j1": self.job})
        p.start()
        self.addCleanup(p.stop)

    def test_yeu_cau_khong_doi_thi_chay_tiep_tac_vu_cu(self):
        with mock.patch.object(long_tieng, "chay_tiep_tac_vu", return_value="j1") as tiep:
            self.assertEqual(long_tieng.chay_tiep_neu_bi_cat("j1", yeu_cau(), by="QT"), "j1")
        tiep.assert_called_once()
        self.assertEqual(tiep.call_args[0][0], "j1")
        self.assertEqual(tiep.call_args[0][3], "QT", "ghi đúng tên quy trình vào dấu của video")

    def test_doi_tuy_chon_hoac_loi_goc_thi_tao_tac_vu_moi(self):
        with mock.patch.object(long_tieng, "chay_tiep_tac_vu") as tiep:
            self.assertIsNone(long_tieng.chay_tiep_neu_bi_cat("j1", yeu_cau(rate=10)))
            self.assertIsNone(long_tieng.chay_tiep_neu_bi_cat("j1", yeu_cau(cues=[[0.0, 1.5, "khác"]])))
        tiep.assert_not_called()

    def test_tam_dung_do_nguoi_dung_hoac_khong_co_tac_vu_thi_khong_dung(self):
        self.job["stage"] = "Đã tạm dừng"
        with mock.patch.object(long_tieng, "chay_tiep_tac_vu") as tiep:
            self.assertIsNone(long_tieng.chay_tiep_neu_bi_cat("j1", yeu_cau()))
            self.assertIsNone(long_tieng.chay_tiep_neu_bi_cat("khong_co", yeu_cau()))
            self.assertIsNone(long_tieng.chay_tiep_neu_bi_cat(None, yeu_cau()))
        tiep.assert_not_called()


class DongBoDauTest(unittest.TestCase):
    """`_sync_library_flow` gắn cờ `cat` vào dấu của video khi tác vụ bị cắt ngang lúc khởi động lại."""

    def test_gan_co_cat(self):
        job = {"id": "j1", "status": "paused", "stage": cs.DUNG_KHI_KHOI_DONG}
        with mock.patch.dict(long_tieng._cac_tac_vu, {"j1": job}), mock.patch.object(long_tieng.kho, "set_flow") as ghi:
            long_tieng._sync_library_flow("m1", "j1", ["vi"])
        self.assertEqual(ghi.call_args[0][1], "paused")
        self.assertTrue(ghi.call_args[1]["cat"])

    def test_tam_dung_thuong_khong_co_co(self):
        job = {"id": "j1", "status": "paused", "stage": "Đã tạm dừng"}
        with mock.patch.dict(long_tieng._cac_tac_vu, {"j1": job}), mock.patch.object(long_tieng.kho, "set_flow") as ghi:
            long_tieng._sync_library_flow("m1", "j1", ["vi"])
        self.assertFalse(ghi.call_args[1]["cat"])


class _ThreadDongBo:
    """Thay threading.Thread: chạy ngay hàm đích (không chờ luồng nền trong test)."""

    def __init__(self, target=None, args=(), **_):
        self._t, self._a = target, args

    def start(self):
        self._t(*self._a)


class GhiCongDoanKhiChayTiepTest(unittest.TestCase):
    """Tác vụ chạy tiếp bằng tay xong mà không quy trình nào ghi công đoạn: trang Kết quả ghi Dịch "Chờ" dù đã lồng tiếng (27/11/2026)."""

    JOB = {"id": "j1", "status": "done", "steps": []}

    def test_lam_not_ghi_cong_doan_truoc_khi_luu_thanh_pham(self):
        item = {"id": "m1", "stages": {"transcript": {"status": "success"}}}
        thu_tu = []
        opts = quy_trinh.WorkflowOptions(langs=["vi"])
        with mock.patch.object(quy_trinh.lib, "get_item", return_value=item), mock.patch.object(quy_trinh.lib, "list_items", return_value=[]), \
                mock.patch.object(quy_trinh, "_ke_hoach_lam_not", return_value="luu"), mock.patch.object(quy_trinh, "_job_con_video", return_value=self.JOB), \
                mock.patch.object(quy_trinh, "_mark_job_result", side_effect=lambda *a, **k: thu_tu.append(("ghi", k.get("giu_loi_goc")))), \
                mock.patch.object(quy_trinh, "_save_product", side_effect=lambda job, it, name, st, o: (thu_tu.append(("luu", job["id"])), st.update(product_id="p1"))):
            st = {}
            quy_trinh._lam_not({"id": "m1"}, opts, "QT", st)
        self.assertEqual(thu_tu, [("ghi", True), ("luu", "j1")], "ghi công đoạn TRƯỚC khi lưu, giữ bản ghi Lời gốc đã có")
        self.assertEqual(st["status"], "done")

    def test_da_ghi_dung_tac_vu_thi_khong_ghi_lai(self):
        item = {"id": "m1", "stages": {"voice": {"status": "success", "job_id": "j1"}}}
        with mock.patch.object(quy_trinh, "_mark_job_result") as ghi:
            quy_trinh._ghi_cong_doan_tu_tac_vu(item, quy_trinh.WorkflowOptions(langs=["vi"]), self.JOB)
        ghi.assert_not_called()

    def test_cong_doan_cua_tac_vu_khac_thi_ghi(self):
        item = {"id": "m1", "stages": {"voice": {"status": "success", "job_id": "cu"}}}
        with mock.patch.object(quy_trinh, "_mark_job_result") as ghi:
            quy_trinh._ghi_cong_doan_tu_tac_vu(item, quy_trinh.WorkflowOptions(langs=["vi"]), self.JOB)
        ghi.assert_called_once()
        self.assertFalse(ghi.call_args[1]["giu_loi_goc"], "chưa có Lời gốc thì ghi luôn từ tác vụ")

    def test_chay_tiep_tay_ghi_cong_doan_theo_quy_trinh_tren_video(self):
        from backend.tang.services import san_sang
        item = {"id": "m1", "flow": {"status": "running", "job_id": "j1", "by": "QT"}}
        wf = {"id": "w1", "name": "QT", "options": quy_trinh.WorkflowOptions(langs=["vi"]).model_dump()}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value=item), mock.patch.object(san_sang, "_tim_quy_trinh", return_value=wf) as tim, \
                mock.patch.dict(quy_trinh._cac_tac_vu, {"j1": self.JOB}), mock.patch.object(quy_trinh.threading, "Thread", _ThreadDongBo), \
                mock.patch.object(quy_trinh, "_ghi_cong_doan_tu_tac_vu") as ghi:
            self.assertTrue(quy_trinh.theo_doi_chay_tiep("m1", "j1"))
        tim.assert_called_once_with("QT")
        ghi.assert_called_once()
        self.assertIs(ghi.call_args[0][2], self.JOB)

    def test_chay_tay_khong_co_quy_trinh_thi_thoi(self):
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "m1", "flow": {"status": "running"}}), \
                mock.patch.object(quy_trinh, "_ghi_cong_doan_tu_tac_vu") as ghi:
            self.assertFalse(quy_trinh.theo_doi_chay_tiep("m1", "j1"))
        ghi.assert_not_called()


if __name__ == "__main__":
    unittest.main()
