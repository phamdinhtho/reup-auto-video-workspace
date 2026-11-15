"""Nút Huỷ của quy trình theo lịch (tu_dong_hoa/services/quy_trinh.py: cancel_run, _process_original, _public_run).

Lỗi đã gặp 15/11/2026: quy trình giữ video gốc + chỉnh sửa tự động, bấm Huỷ giữa lúc chỉnh sửa thì lần chạy báo "Đã huỷ" nhưng video vẫn chỉnh sửa xong và
LƯU THÀNH PHẨM, vì tác vụ tạm của bước chỉnh sửa chỉ chụp cờ huỷ lúc bắt đầu và không được đăng ký vào run["pre_job"]."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh

WF = "wf_huy_thu"
ITEM = {"id": "a1", "title": "Video gốc", "description": "Mô tả", "duration": 30}


def _opts(**kw):
    base = {"mode": "original", "langs": ["vi"], "save_product": True}
    base.update(kw)
    return WorkflowOptions(**base)


class _CoLanChay(unittest.TestCase):
    """Đặt một lần chạy giả đang hoạt động để `cancel_run` thật tìm thấy nó."""

    def setUp(self):
        self.run = {"id": "r1", "status": "running", "cancel": False, "items": []}
        p_active = mock.patch.object(quy_trinh, "_active", WF)
        p_runs = mock.patch.dict(quy_trinh._runs, {WF: self.run})
        p_active.start()
        p_runs.start()
        self.addCleanup(p_active.stop)
        self.addCleanup(p_runs.stop)


class CancelRunTest(_CoLanChay):
    def test_dung_ngay_tien_trinh_dang_chay(self):
        proc = mock.Mock()
        proc.poll.return_value = None                            # ffmpeg còn đang chạy
        self.run["pre_job"] = {"cancel": False, "proc": proc}
        self.assertTrue(quy_trinh.cancel_run(WF))
        self.assertTrue(self.run["cancel"])
        self.assertTrue(self.run["pre_job"]["cancel"])
        proc.terminate.assert_called_once()

    def test_tien_trinh_da_xong_thi_khong_dung(self):
        proc = mock.Mock()
        proc.poll.return_value = 0
        self.run["pre_job"] = {"cancel": False, "proc": proc}
        self.assertTrue(quy_trinh.cancel_run(WF))
        proc.terminate.assert_not_called()

    def test_loi_khi_dung_tien_trinh_van_huy_duoc(self):
        proc = mock.Mock()
        proc.poll.side_effect = OSError("tiến trình đã mất")
        self.run["pre_job"] = {"cancel": False, "proc": proc}
        self.assertTrue(quy_trinh.cancel_run(WF))
        self.assertTrue(self.run["cancel"])

    def test_quy_trinh_khong_chay_thi_bao_khong_huy_duoc(self):
        self.assertFalse(quy_trinh.cancel_run("quy_trinh_khac"))

    def test_lan_chay_cong_khai_bao_dang_huy(self):
        self.assertFalse(quy_trinh._public_run(self.run)["cancel"])
        quy_trinh.cancel_run(WF)
        self.assertTrue(quy_trinh._public_run(self.run)["cancel"])


class HuyGiuVideoGocTest(_CoLanChay):
    def _chay(self, opts, auto_edit=None, rewrite=None):
        st, ghi_cd = {}, []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "p1"}) as add, \
                mock.patch.object(quy_trinh.lib, "set_flow") as set_flow, \
                mock.patch.object(quy_trinh, "THU_MUC_BIEN_TAP", Path(tmp.name)), \
                mock.patch.object(quy_trinh, "_yeu_cau_bien_tap"), \
                mock.patch.object(quy_trinh, "effective_options", return_value=SimpleNamespace(auto_edit={"logo": True} if auto_edit else None)), \
                mock.patch.object(quy_trinh.long_tieng, "_auto_edit", side_effect=auto_edit) as sua, \
                mock.patch.object(quy_trinh, "_rewrite_meta", side_effect=rewrite or (lambda item, o, s: s.update(meta="done") or ("Tên mới", "Mô tả", None))), \
                mock.patch.object(quy_trinh, "_mark", side_effect=lambda item_id, o, status, keys, **kw: ghi_cd.append((status, tuple(keys)))), \
                mock.patch.object(quy_trinh.quy_trinh_chuan, "record") as record, \
                mock.patch.object(quy_trinh, "_make_new_cover"), mock.patch.object(quy_trinh, "_make_thumb_vi"), \
                mock.patch.object(quy_trinh, "_giu_anh_bia_moi_cu"):
            quy_trinh._process_original(dict(ITEM), opts, "Quy trình thử", st, self.run)
        return st, add, set_flow, record, ghi_cd, sua

    def test_huy_giua_luc_chinh_sua_thi_khong_luu_thanh_pham(self):
        def chinh_sua(job, work, cfg, final, base, files):
            self.assertIs(self.run.get("pre_job"), job)          # đã đăng ký để nút Huỷ tới được
            quy_trinh.cancel_run(WF)                             # người dùng bấm Huỷ giữa lúc dò chữ / ffmpeg
            _kiem_tra_huy(job)                                   # như `_auto_edit` thật: thấy cờ huỷ thì ném "Đã huỷ"
            files["video-edited"] = (Path("out.mp4"), "out.mp4")
            return None

        st, add, set_flow, record, ghi_cd, _ = self._chay(_opts(), auto_edit=chinh_sua)
        add.assert_not_called()
        self.assertEqual(st["status"], "cancelled")
        set_flow.assert_called_with("a1", None)                  # về "chưa xử lý", không tính là một lần lỗi
        self.assertNotIn(mock.call("a1", "error", langs=[], error=mock.ANY, by=mock.ANY, attempts=mock.ANY), set_flow.call_args_list)
        record.assert_called_once_with("a1", {"edit": None})     # bỏ dấu "đang chạy" của bước chỉnh sửa
        self.assertNotIn("pre_job", self.run)
        self.assertNotIn(("failed", ("edit",)), ghi_cd)

    def test_huy_sau_khi_viet_lai_ten_thi_dung_truoc_chinh_sua(self):
        def viet_lai(item, o, s):
            self.run["cancel"] = True
            s.update(meta="done")
            return "Tên mới", "Mô tả", None

        st, add, set_flow, record, ghi_cd, sua = self._chay(_opts(rewrite_meta=True), auto_edit=lambda *a: None, rewrite=viet_lai)
        sua.assert_not_called()
        add.assert_not_called()
        self.assertEqual(st["status"], "cancelled")
        self.assertIn(("success", ("meta",)), ghi_cd)            # bước đã xong vẫn giữ kết quả
        record.assert_not_called()                               # không có bước nào dở dang để bỏ dấu
        set_flow.assert_called_with("a1", None)

    def test_huy_truoc_khi_bat_dau_thi_khong_lam_gi(self):
        self.run["cancel"] = True
        st, add, set_flow, record, ghi_cd, sua = self._chay(_opts(rewrite_meta=True), auto_edit=lambda *a: None)
        self.assertEqual(st["status"], "cancelled")
        add.assert_not_called()
        sua.assert_not_called()
        self.assertEqual(ghi_cd, [])

    def test_khong_huy_thi_van_luu_thanh_pham(self):
        def chinh_sua(job, work, cfg, final, base, files):
            self.assertIs(self.run.get("pre_job"), job)
            files["video-edited"] = (Path("out.mp4"), "out.mp4")
            return None

        st, add, set_flow, record, ghi_cd, _ = self._chay(_opts(), auto_edit=chinh_sua)
        add.assert_called_once()
        self.assertEqual(st["status"], "done")
        self.assertIn(("success", ("edit",)), ghi_cd)
        self.assertNotIn("pre_job", self.run)

    def test_loi_that_cua_chinh_sua_khong_bi_coi_la_huy(self):
        def chinh_sua(job, work, cfg, final, base, files):
            raise RuntimeError("ffmpeg hỏng")

        st, add, set_flow, record, ghi_cd, _ = self._chay(_opts(), auto_edit=chinh_sua)
        self.assertEqual(st["status"], "error")
        self.assertIn("ffmpeg hỏng", st["error"])
        self.assertIn(("failed", ("edit",)), ghi_cd)


if __name__ == "__main__":
    unittest.main()
