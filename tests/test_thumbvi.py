"""Ảnh bìa tiếng Việt trong quy trình theo lịch và khi gửi sang Studio (services/thumbvi.py, workflows.py, studio.py)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.schemas import WorkflowOptions
from backend.services import thumbvi, workflows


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
        with mock.patch.object(thumbvi.lib, "_thumb_vi_path", side_effect=lambda i: paths.get(i["k"])):
            self.assertEqual(thumbvi.cover_for_studio({"k": "item"}, {"k": "origin"}), own)
            self.assertEqual(thumbvi.cover_for_studio({"k": "none"}, {"k": "origin"}), src)
            self.assertIsNone(thumbvi.cover_for_studio({"k": "none"}, {"k": "none"}))

    def test_oversize_cover_is_skipped(self):
        big = self._img("big.vi.jpg", thumbvi.STUDIO_COVER_MAX + 1)
        with mock.patch.object(thumbvi.lib, "_thumb_vi_path", return_value=big):
            self.assertIsNone(thumbvi.cover_for_studio({"k": "x"}, None))


class WorkflowThumbViTest(unittest.TestCase):
    def test_option_requires_saved_product(self):
        with self.assertRaises(HTTPException):
            workflows._options_dict(_opts(save_product=False))
        self.assertTrue(workflows._options_dict(_opts())["thumb_vi"])

    def test_disabled_does_nothing(self):
        st = {}
        with mock.patch.object(workflows.thumbvi, "localize_item") as m:
            workflows._make_thumb_vi("a", _opts(thumb_vi=False), st)
        m.assert_not_called()
        self.assertEqual(st, {})

    def test_creates_once_and_reuses_existing(self):
        st = {}
        with mock.patch.object(workflows.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(workflows.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(workflows.thumbvi, "localize_item", return_value={}) as m:
            workflows._make_thumb_vi("a", _opts(), st)
        m.assert_called_once_with("a")
        self.assertEqual(st["thumb_vi"], "ok")
        st2 = {}
        with mock.patch.object(workflows.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(workflows.lib, "_thumb_vi_path", return_value=Path("x.vi.jpg")), \
                mock.patch.object(workflows.thumbvi, "localize_item") as m2:
            workflows._make_thumb_vi("a", _opts(), st2)
        m2.assert_not_called()
        self.assertEqual(st2["thumb_vi"], "ok")

    def test_failure_is_only_a_note(self):
        st = {}
        err = thumbvi.ThumbViError(422, "Không thấy chữ Trung đủ lớn")
        with mock.patch.object(workflows.lib, "get_item", return_value={"thumb_rel": "x.jpg"}), \
                mock.patch.object(workflows.lib, "_thumb_vi_path", return_value=None), \
                mock.patch.object(workflows.thumbvi, "localize_item", side_effect=err):
            workflows._make_thumb_vi("a", _opts(), st)   # không được ném lỗi ra ngoài
        self.assertEqual(st["thumb_vi"], "error")
        self.assertIn("Ảnh bìa tiếng Việt", st["note"])
        self.assertIn("Không thấy chữ Trung", st["note"])

    def test_source_without_cover_is_noted(self):
        st = {}
        with mock.patch.object(workflows.lib, "get_item", return_value={"thumb_rel": None}):
            workflows._make_thumb_vi("a", _opts(), st)
        self.assertIn("không có ảnh bìa", st["note"])


class MarkCoverTest(unittest.TestCase):
    """Tạo/xoá ảnh bìa bằng tay (nút ở Kho, bước cuối tab Quy trình) phải hiện ở công đoạn "Ảnh bìa"."""

    def test_manual_item_is_recorded_without_signature(self):
        with mock.patch.object(workflows.lib, "get_item", return_value={"id": "a", "flow": {"status": "done"}}), \
                mock.patch.object(workflows.pipeline, "record") as rec:
            workflows.mark_cover("a")
        entries = rec.call_args.args[1]
        self.assertEqual(rec.call_args.args[0], "a")
        self.assertEqual(entries["cover"]["status"], "success")
        self.assertIsNone(entries["cover"]["sig"])

    def test_item_of_a_workflow_uses_its_signature(self):
        item = {"id": "a", "flow": {"status": "done", "by": "Reup"}}
        found = {"id": "w1", "name": "Reup", "options": _opts().model_dump()}
        with mock.patch.object(workflows.lib, "get_item", return_value=item), \
                mock.patch.object(workflows, "lookup", return_value=found), \
                mock.patch.object(workflows, "_mark") as mark:
            workflows.mark_cover("a")
        self.assertEqual(mark.call_args.args[0], "a")
        self.assertEqual(mark.call_args.args[2:], ("success", ("cover",)))

    def test_deleting_cover_clears_the_record(self):
        with mock.patch.object(workflows.lib, "get_item", return_value={"id": "a"}), \
                mock.patch.object(workflows.pipeline, "record") as rec:
            workflows.mark_cover("a", done=False)
        rec.assert_called_once_with("a", {"cover": None})

    def test_never_raises(self):
        with mock.patch.object(workflows.lib, "get_item", side_effect=RuntimeError("hỏng chỉ mục")):
            workflows.mark_cover("a")


if __name__ == "__main__":
    unittest.main()
