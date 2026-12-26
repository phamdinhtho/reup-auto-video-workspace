"""Chỉnh sửa tự động không có việc gì làm KHÔNG phải là lỗi (21/11/2026, người dùng hỏi "tại sao bị lỗi" ở video «Nữ cơ trưởng bảo vệ trai trẻ...» của quy trình
«Reup nguyên bản phim AI»): quy trình chỉ đặt khung Reels 9:16, video YouTube đã đúng 1080×1920 nên `_chuan_bi_chinh_sua` trả None. Trước đây
`_process_original` ghi công đoạn `edit` là "failed" không kèm lời, trang Kết quả báo Lỗi và cổng Studio chặn thành phẩm. Không chạy ffmpeg thật."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.giong_noi.services import long_tieng
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh


class AutoEditKhongCanTest(unittest.TestCase):
    def chay(self, cfg, info):
        job, files = {"steps": []}, {}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(long_tieng, "_do_file", return_value=info):
            note = long_tieng._auto_edit(job, Path(d), cfg, Path(d) / "goc.mp4", "x", files)
        return note, files, job["steps"]

    def test_video_da_dung_khung_reels_thi_khong_lam_gi_va_ghi_ly_do(self):
        note, files, steps = self.chay(AutoEdit(format="reels"), {"duration": 2747, "width": 1080, "height": 1920})
        self.assertIsNone(note, "không phải lỗi")
        self.assertEqual(files, {}, "không tạo bản sửa")
        buoc = [s for s in steps if s.get("key") == "edit"]
        self.assertEqual(len(buoc), 1)
        self.assertEqual(buoc[0]["status"], "done")
        self.assertIn("đã đúng khung Reels 9:16 (1080×1920)", buoc[0]["detail"])

    def test_video_720p_da_dung_khung_youtube_720_thi_khong_lam_gi(self):
        """Nguồn 720p ra khung 720 (`bien_tap.khung_xuat`), nên video 1280x720 với khung YouTube là đã đúng khung, khỏi mã hoá lại."""
        note, files, steps = self.chay(AutoEdit(format="youtube"), {"duration": 600, "width": 1280, "height": 720})
        self.assertIsNone(note)
        self.assertEqual(files, {})
        self.assertIn("đã đúng khung YouTube 16:9 (1280×720)", [s for s in steps if s.get("key") == "edit"][0]["detail"])

    def test_khong_co_viec_nao_ma_khong_phai_vi_khung(self):
        _, _, steps = self.chay(AutoEdit(format="original"), {"duration": 60, "width": 1920, "height": 1080})
        self.assertIn("Không có việc chỉnh sửa nào", [s for s in steps if s.get("key") == "edit"][0]["detail"])


class ProcessOriginalKhongCanTest(unittest.TestCase):
    """`_process_original` chỉ ghi `edit` là lỗi khi `_auto_edit` trả lời báo lỗi; không có bản sửa mà cũng không có lời = không có việc gì làm = xong."""
    ITEM = {"id": "v1", "title": "Nữ cơ trưởng", "description": "", "duration": 2747}

    def chay(self, ket_qua_sua):
        opts = WorkflowOptions(mode="original", langs=["vi"], save_product=False, auto_edit=AutoEdit(format="reels"))
        st, danh_dau = {}, []

        def mark(item_id, o, status, keys, error=None, **kw):
            danh_dau.append((status, tuple(keys), error))

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(quy_trinh.lib, "source_path", return_value=(str(Path(d) / "goc.mp4"), None)), \
                mock.patch.object(quy_trinh, "effective_options", return_value=opts), \
                mock.patch.object(quy_trinh, "THU_MUC_BIEN_TAP", Path(d)), mock.patch.object(quy_trinh, "_yeu_cau_bien_tap"), \
                mock.patch.object(quy_trinh.long_tieng, "_auto_edit", return_value=ket_qua_sua), \
                mock.patch.object(quy_trinh, "_mark", mark), mock.patch.object(quy_trinh.lib, "set_flow"):
            quy_trinh._process_original(dict(self.ITEM), opts, "Reup nguyên bản phim AI", st, {"cancel": False})
        return st, [x for x in danh_dau if x[1] == ("edit",) and x[0] != "running"]

    def test_khong_co_viec_gi_lam_thi_cong_doan_xong(self):
        st, edit = self.chay(None)
        self.assertEqual(st["status"], "done")
        self.assertEqual(edit, [("success", ("edit",), None)])

    def test_loi_that_van_ghi_loi(self):
        st, edit = self.chay("Chỉnh sửa tự động lỗi: ffmpeg hỏng")
        self.assertEqual(edit, [("failed", ("edit",), "Chỉnh sửa tự động lỗi: ffmpeg hỏng")])


if __name__ == "__main__":
    unittest.main()
