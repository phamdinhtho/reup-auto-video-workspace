"""Bước "Viết lại tên và mô tả để đăng" của chế độ giữ video gốc (tu_dong_hoa/services/quy_trinh.py: _rewrite_meta, _process_original)."""

import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh


def _opts(**kw):
    base = {"mode": "original", "langs": ["vi"], "save_product": True, "rewrite_meta": True}
    base.update(kw)
    return WorkflowOptions(**base)


ITEM = {"id": "a1", "title": "Original title", "description": "Original description", "duration": 30}


class OptionsTest(unittest.TestCase):
    def test_needs_save_product(self):
        with self.assertRaises(HTTPException) as cm:
            quy_trinh._options_dict(_opts(save_product=False))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertTrue(quy_trinh._options_dict(_opts())["rewrite_meta"])

    def test_default_is_off(self):
        self.assertFalse(WorkflowOptions(langs=["vi"]).rewrite_meta)


class RewriteMetaTest(unittest.TestCase):
    def test_rewritten_and_saved(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), \
                mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tên mới", "Mô tả mới", ["mot", "hai"])) as tr, \
                mock.patch.object(quy_trinh.lib, "save_meta_vi") as save:
            out = quy_trinh._rewrite_meta(ITEM, _opts(), st)
        self.assertEqual(out, ("Tên mới", "Mô tả mới", ["mot", "hai"]))
        self.assertEqual(st["meta"], "done")
        self.assertEqual(st["meta_title"], "Tên mới")
        tr.assert_called_once()
        save.assert_called_once()
        self.assertEqual(save.call_args.args[2:5], ("Tên mới", "Mô tả mới", ["mot", "hai"]))

    def test_unchanged_is_not_cached(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), \
                mock.patch.object(quy_trinh, "_translate_meta", return_value=("Original title", "Original description", [])), \
                mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=None), \
                mock.patch.object(quy_trinh.lib, "save_meta_vi") as save:
            out = quy_trinh._rewrite_meta(ITEM, _opts(), st)
        self.assertEqual(st["meta"], "same")
        self.assertEqual(out, ("Original title", "Original description", None))   # AI không gợi ý được hashtag: đăng không có hashtag
        save.assert_not_called()

    def test_missing_hashtags_are_suggested_here_not_at_posting(self):
        """20/11/2026: bước đăng không gọi AI nên hashtag thiếu phải được gợi ý bù ngay trong bước viết tên, và lưu kèm bản tên/mô tả đã viết."""
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", side_effect=[None, ("Tên mới", "Mô tả mới")]), \
                mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tên mới", "Mô tả mới", [])), \
                mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=["goi", "y"]) as gy, \
                mock.patch.object(quy_trinh.lib, "save_meta_vi") as save:
            out = quy_trinh._rewrite_meta(ITEM, _opts(), st)
        self.assertEqual(out, ("Tên mới", "Mô tả mới", ["goi", "y"]))
        gy.assert_called_once_with("Tên mới", "Mô tả mới")
        self.assertEqual(save.call_args.args[2:5], ("Tên mới", "Mô tả mới", ["goi", "y"]))
        self.assertEqual(st["meta"], "done")

    def test_cached_without_hashtags_gets_them_once(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=("Tên cũ đã viết", "Mô tả cũ đã viết")), \
                mock.patch.object(quy_trinh.lib, "get_meta_tags", return_value=None), \
                mock.patch.object(quy_trinh, "_translate_meta") as tr, \
                mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=["moi"]), \
                mock.patch.object(quy_trinh.lib, "save_meta_vi") as save:
            out = quy_trinh._rewrite_meta(ITEM, _opts(), st)
        tr.assert_not_called()
        self.assertEqual(out, ("Tên cũ đã viết", "Mô tả cũ đã viết", ["moi"]))
        self.assertEqual(save.call_args.args[2:5], ("Tên cũ đã viết", "Mô tả cũ đã viết", ["moi"]))   # lần chạy lại khỏi hỏi AI

    def test_goi_y_hashtag_never_raises(self):
        with mock.patch.object(quy_trinh, "suggest_hashtags", side_effect=RuntimeError("ChatGPT lỗi")):
            self.assertIsNone(quy_trinh._goi_y_hashtag("T", "D"))
        with mock.patch.object(quy_trinh, "suggest_hashtags", return_value=[]):
            self.assertIsNone(quy_trinh._goi_y_hashtag("T", "D"))
        with mock.patch.object(quy_trinh, "suggest_hashtags", return_value=["a"]):
            self.assertEqual(quy_trinh._goi_y_hashtag("T", "D"), ["a"])

    def test_cached_skips_the_writer(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=("Tên cũ đã viết", "Mô tả cũ đã viết")), \
                mock.patch.object(quy_trinh.lib, "get_meta_tags", return_value=["a"]), \
                mock.patch.object(quy_trinh, "_translate_meta") as tr:
            out = quy_trinh._rewrite_meta(ITEM, _opts(), st)
        tr.assert_not_called()
        self.assertEqual(out, ("Tên cũ đã viết", "Mô tả cũ đã viết", ["a"]))
        self.assertEqual(st["meta"], "done")

    def test_error_keeps_original_and_does_not_raise(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), \
                mock.patch.object(quy_trinh, "_translate_meta", side_effect=RuntimeError("DeepSeek hết giờ")):
            out = quy_trinh._rewrite_meta(ITEM, _opts(), st)
        self.assertEqual(out, ("Original title", "Original description", None))
        self.assertEqual(st["meta"], "error")
        self.assertIn("DeepSeek hết giờ", st["meta_error"])


class ProcessOriginalTest(unittest.TestCase):
    def _run(self, opts):
        st, calls = {}, {}
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", side_effect=lambda *a, **k: calls.update(args=a, kwargs=k) or {"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "set_flow"), \
                mock.patch.object(quy_trinh, "_rewrite_meta", side_effect=lambda item, o, s: s.update(meta="done") or ("Tên mới", "Mô tả mới", ["tag"])) as rw:
            quy_trinh._process_original(dict(ITEM), opts, "Quy trình thử", st, {"cancel": False})
        return st, calls, rw

    def test_product_gets_rewritten_text(self):
        st, calls, rw = self._run(_opts())
        rw.assert_called_once()
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["product_id"], "p1")
        self.assertEqual(calls["args"][1], "Tên mới")
        self.assertEqual(calls["kwargs"]["description"], "Mô tả mới")
        self.assertEqual(calls["kwargs"]["hashtags"], ["tag"])

    def test_off_keeps_original_text(self):
        st, calls, rw = self._run(_opts(rewrite_meta=False))
        rw.assert_not_called()
        self.assertEqual(calls["args"][1], "Original title")
        self.assertEqual(calls["kwargs"]["description"], "Original description")
        self.assertIsNone(calls["kwargs"]["hashtags"])
        self.assertNotIn("meta", st)


if __name__ == "__main__":
    unittest.main()
