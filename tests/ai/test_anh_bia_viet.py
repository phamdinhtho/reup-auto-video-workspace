"""Ảnh bìa tiếng Việt trong quy trình theo lịch và khi gửi sang Studio (ai/services/anh_bia_viet.py, workflows.py, studio.py)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.ai.services import anh_bia_viet
from backend.tu_dong_hoa.services import quy_trinh


def _opts(**kw):
    base = {"langs": ["vi"], "save_product": True, "thumb_vi": True}
    base.update(kw)
    return WorkflowOptions(**base)


class CoverForStudioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _img(self, name, size):
        p = self.dir / name
        p.write_bytes(b"\xff\xd8\xff" + b"0" * (size - 3))
        return p

    def test_item_cover_wins_then_origin(self):
        own, src = self._img("own.vi.jpg", 100), self._img("src.vi.jpg", 100)
        paths = {"item": own, "origin": src}
        with mock.patch.object(anh_bia_viet.kho, "_thumb_vi_path", side_effect=lambda i: paths.get(i["k"])):
            self.assertEqual(anh_bia_viet.anh_bia_cho_studio({"k": "item"}, {"k": "origin"}), own)
            self.assertEqual(anh_bia_viet.anh_bia_cho_studio({"k": "none"}, {"k": "origin"}), src)
            self.assertIsNone(anh_bia_viet.anh_bia_cho_studio({"k": "none"}, {"k": "none"}))

    def test_oversize_cover_is_skipped(self):
        big = self._img("big.vi.jpg", anh_bia_viet.GIOI_HAN_ANH_BIA_STUDIO + 1)
        with mock.patch.object(anh_bia_viet.kho, "_thumb_vi_path", return_value=big):
            self.assertIsNone(anh_bia_viet.anh_bia_cho_studio({"k": "x"}, None))


class WorkflowThumbViTest(unittest.TestCase):
    def test_option_requires_saved_product(self):
        with self.assertRaises(HTTPException):
            quy_trinh._options_dict(_opts(save_product=False))
        self.assertTrue(quy_trinh._options_dict(_opts())["thumb_vi"])

    def test_disabled_does_nothing(self):
        st = {}
        with mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc") as m:
            quy_trinh._make_thumb_vi("a", _opts(thumb_vi=False), st)
        m.assert_not_called()
        self.assertEqual(st, {})

    def test_creates_once_and_reuses_existing(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", return_value={}) as m:
            quy_trinh._make_thumb_vi("a", _opts(), st)
        m.assert_called_once_with("a")
        self.assertEqual(st["thumb_vi"], "ok")
        st2 = {}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=Path("x.vi.jpg")), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc") as m2:
            quy_trinh._make_thumb_vi("a", _opts(), st2)
        m2.assert_not_called()
        self.assertEqual(st2["thumb_vi"], "ok")

    def test_new_title_is_passed_on_only_when_given(self):
        """Quy trình lồng tiếng: tên đã được viết lại thì chữ trên ảnh là tên mới; không có thì gọi y như trước."""
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", return_value={}) as m:
            quy_trinh._make_thumb_vi("a", _opts(), st, tieu_de="Trọng Sinh Về Năm 1990")
        m.assert_called_once_with("a", tieu_de="Trọng Sinh Về Năm 1990")

    def test_ai_result_still_close_to_the_original_is_noted_but_kept(self):
        """Quy tắc làm mới thumbnail luôn áp dụng ở quy trình lồng tiếng (không có công tắc): ảnh còn giống ảnh gốc thì vẫn dùng và ghi chú cho người dùng."""
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", return_value={"engine": "gemini", "khac": 0.03, "con_giong": True}):
            quy_trinh._make_thumb_vi("a", _opts(), st)
        self.assertEqual(st["thumb_vi"], "ok")
        self.assertIn("còn giống ảnh gốc (khác 3%)", st["note"])

    def test_ai_result_clearly_different_adds_no_note(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", return_value={"engine": "gemini", "khac": 0.25, "con_giong": False}):
            quy_trinh._make_thumb_vi("a", _opts(), st)
        self.assertEqual(st["thumb_vi"], "ok")
        self.assertNotIn("note", st)

    def test_failure_is_only_a_note(self):
        st = {}
        err = anh_bia_viet.LoiAnhBiaViet(502, "Dịch chữ trên ảnh bị lỗi")
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", side_effect=err):
            quy_trinh._make_thumb_vi("a", _opts(), st)   # không được ném lỗi ra ngoài
        self.assertEqual(st["thumb_vi"], "error")
        self.assertIn("Ảnh bìa tiếng Việt", st["note"])
        self.assertIn("Dịch chữ trên ảnh bị lỗi", st["note"])
        self.assertFalse(st["thumb_vi_tam_thoi"])                                          # lỗi thường: việc tự bù tính lượt

    def test_transient_ai_failure_is_flagged(self):
        """AI đang bận / báo lỗi máy chủ: cờ `thumb_vi_tam_thoi` để `quy_trinh._bu_bia` trả lại lượt tự bù."""
        st = {}
        err = anh_bia_viet.LoiAnhBiaViet(502, "Meta AI: Meta AI đang bận với lượt khác, hãy thử lại sau.")
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", side_effect=err), \
                mock.patch.object(quy_trinh, "_mark"):
            quy_trinh._make_thumb_vi("a", _opts(), st)
        self.assertEqual(st["thumb_vi"], "error")
        self.assertTrue(st["thumb_vi_tam_thoi"])

    def test_claude_kiem_dat_thi_ghi_buoc_con(self):
        """09/12/2026: Claude kiểm ảnh vừa vẽ; kết quả là một bước con của công đoạn `cover` (trang Kết quả video)."""
        st = {}
        kq = {"engine": "gemini", "khac": 0.3, "con_giong": False, "kiem_lan_dau": None,
              "kiem": {"trang_thai": "dat", "loi": [], "sua": "", "ly_do": "", "giay": 9.0}}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", return_value=kq), \
                mock.patch.object(quy_trinh, "_mark") as mark:
            quy_trinh._make_thumb_vi("a", _opts(), st)
        self.assertEqual(st["thumb_vi"], "ok")
        self.assertEqual(mark.call_args.args[2:4], ("success", ("cover",)))
        buoc = mark.call_args.kwargs["steps_by"]["cover"]
        self.assertEqual([(b["name"], b["status"]) for b in buoc], [("Claude kiểm ảnh bìa", "done")])

    def test_claude_kiem_van_chua_dat_la_loi_va_ghi_buoc_con(self):
        """Claude vẫn thấy chưa đạt sau khi AI vẽ lại: công đoạn lỗi (cổng Studio chặn, bù ảnh bìa tính lượt), bước con nêu lỗi Claude thấy."""
        st = {}
        kiem = {"trang_thai": "chua_dat", "loi": ["Sai dấu chữ Phần"], "sua": "", "ly_do": "", "giay": 8.0}
        try:
            raise anh_bia_viet.lam_moi_thumbnail.AnhBiaChuaDat("Claude kiểm ảnh bìa vẫn thấy chưa đạt sau khi vẽ lại: Sai dấu chữ Phần", kiem)
        except Exception as goc:
            err = anh_bia_viet.LoiAnhBiaViet(502, str(goc))
            err.__cause__ = goc
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_viet, "viet_hoa_muc", side_effect=err), \
                mock.patch.object(quy_trinh, "_mark") as mark:
            quy_trinh._make_thumb_vi("a", _opts(), st)
        self.assertEqual(st["thumb_vi"], "error")
        self.assertFalse(st["thumb_vi_tam_thoi"])
        self.assertEqual(mark.call_args.args[2:4], ("failed", ("cover",)))
        buoc = mark.call_args.kwargs["steps_by"]["cover"]
        self.assertEqual(buoc[0]["status"], "error")
        self.assertIn("Sai dấu chữ Phần", buoc[0]["detail"])

    def test_source_without_cover_is_noted(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"thumb_rel": None}):
            quy_trinh._make_thumb_vi("a", _opts(), st)
        self.assertIn("không có ảnh bìa", st["note"])


class MarkCoverTest(unittest.TestCase):
    """Tạo/xoá ảnh bìa bằng tay (nút ở Kho, bước cuối tab Quy trình) phải hiện ở công đoạn "Ảnh bìa"."""

    def test_manual_item_is_recorded_without_signature(self):
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "a", "flow": {"status": "done"}}), \
                mock.patch.object(quy_trinh.quy_trinh_chuan, "record") as rec:
            quy_trinh.mark_cover("a")
        entries = rec.call_args.args[1]
        self.assertEqual(rec.call_args.args[0], "a")
        self.assertEqual(entries["cover"]["status"], "success")
        self.assertIsNone(entries["cover"]["sig"])

    def test_item_of_a_workflow_uses_its_signature(self):
        item = {"id": "a", "flow": {"status": "done", "by": "Reup"}}
        found = {"id": "w1", "name": "Reup", "options": _opts().model_dump()}
        with mock.patch.object(quy_trinh.lib, "get_item", return_value=item), \
                mock.patch.object(quy_trinh, "lookup", return_value=found), \
                mock.patch.object(quy_trinh, "_mark") as mark:
            quy_trinh.mark_cover("a")
        self.assertEqual(mark.call_args.args[0], "a")
        self.assertEqual(mark.call_args.args[2:], ("success", ("cover",)))

    def test_deleting_cover_clears_the_record(self):
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "a"}), \
                mock.patch.object(quy_trinh.quy_trinh_chuan, "record") as rec:
            quy_trinh.mark_cover("a", done=False)
        rec.assert_called_once_with("a", {"cover": None})

    def test_never_raises(self):
        with mock.patch.object(quy_trinh.lib, "get_item", side_effect=RuntimeError("hỏng chỉ mục")):
            quy_trinh.mark_cover("a")


if __name__ == "__main__":
    unittest.main()
