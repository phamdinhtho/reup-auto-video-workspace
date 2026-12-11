"""Ảnh bìa tiếng Việt khi gửi sang Studio (ai/services/anh_bia_viet.py, studio.py) và `mark_cover`. Bước ảnh bìa tiếng Việt của quy trình (`thumb_vi`,
`_make_thumb_vi`) đã gỡ 11/12/2026 cùng các test của nó: ảnh bìa để đăng do tầng Studio chuẩn bị (`tests/tang/test_anh_bia_studio.py`)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import anh_bia_viet
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh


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
        found = {"id": "w1", "name": "Reup", "options": WorkflowOptions(langs=["vi"], save_product=True).model_dump()}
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
