"""Lưu kết quả từng bước để chạy lại khỏi làm lại từ đầu: nguồn của lời gốc, dùng lại lời Meta AI/OCR, bản dịch tên và mô tả."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.kho_video.services import kho as lib
from backend.phu_de.services import phu_de_meta, doc_chu
from backend.tu_dong_hoa.services import quy_trinh

CUES = [[0.0, 2.5, "你好"], [3.0, 1.5, "再见"]]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(b"x")
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "标题", "description": "说明", "platform": "Bilibili",
                          "rel": "Bilibili/K/v.mp4", "ext": "mp4", "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class CuesSourceTest(Base):
    def test_source_is_stored_and_kept_when_not_given(self):
        self.assertTrue(lib.save_cues("a1", "zh", CUES, by="meta"))
        self.assertEqual(lib.cues_by("a1"), "meta")
        self.assertTrue(lib.save_cues("a1", "zh", CUES + [[5.0, 1.0, "x"]]))     # lưu lại sau khi duyệt: không ghi nguồn
        self.assertEqual(lib.cues_by("a1"), "meta")

    def test_old_files_without_source(self):
        lib.save_cues("a1", "zh", CUES)
        self.assertIsNone(lib.cues_by("a1"))


class ReuseTest(Base):
    def test_meta_reuses_its_own_saved_cues_without_asking_again(self):
        lib.save_cues("a1", "zh", CUES, by="meta")
        job = {}
        with mock.patch.object(phu_de_meta.meta_web, "ask_video", side_effect=AssertionError("không được hỏi Meta lại")):
            out = phu_de_meta.run(job, lib.get_item("a1"), "zh")
        self.assertEqual(out["by"], "saved")
        self.assertEqual(out["cues"], CUES)

    def test_meta_does_not_reuse_whisper_cues(self):
        lib.save_cues("a1", "zh", CUES, by="asr")                  # người dùng chọn Meta: không lấy lời whisper thay thế
        with mock.patch.object(phu_de_meta, "_prepare", side_effect=RuntimeError("đã chạy Meta")):
            with self.assertRaises(RuntimeError) as cm:
                phu_de_meta.run({}, lib.get_item("a1"), "zh")
        self.assertIn("đã chạy Meta", str(cm.exception))

    def test_ocr_reuses_saved_cues_for_the_same_position_only(self):
        lib.save_cues("a1", "zh", CUES, by="ocr:bottom")
        out = doc_chu.run_ocr({}, lib.get_item("a1"), "bottom", "zh")
        self.assertEqual((out["by"], out["cues"]), ("saved", CUES))
        with mock.patch.object(doc_chu, "_do_file", side_effect=RuntimeError("đã đọc lại")):
            with self.assertRaises(RuntimeError):
                doc_chu.run_ocr({}, lib.get_item("a1"), "top", "zh")      # đổi vị trí chữ: phải đọc lại


class MetaViTest(Base):
    def _build(self, translated):
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
             mock.patch.object(quy_trinh, "_stt_ready", return_value=False), \
             mock.patch.object(quy_trinh, "_translate_meta", return_value=translated) as tm:
            req, info = quy_trinh._build_request(lib.get_item("a1"), WorkflowOptions(langs=["vi"]), cues=CUES, cues_lang="zh", cues_by="asr")
        return info, tm

    def test_translated_title_is_saved_and_reused(self):
        info, tm = self._build(("Tiêu đề", "Mô tả", []))
        tm.assert_called_once()
        self.assertFalse(info["metaCached"])
        info, tm = self._build(("KHÁC", "KHÁC", []))                   # lần chạy lại: dùng bản đã lưu, không dịch lại
        tm.assert_not_called()
        self.assertTrue(info["metaCached"])
        self.assertEqual(info["titleVi"], "Tiêu đề")

    def test_failed_translation_is_not_cached(self):
        info, tm = self._build(("标题", "说明", []))                     # dịch lỗi nên rơi về nguyên văn: không lưu
        self.assertFalse(info["metaCached"])
        info, tm = self._build(("Tiêu đề", "Mô tả", []))
        tm.assert_called_once()                                    # lần sau vẫn dịch lại
        self.assertEqual(info["titleVi"], "Tiêu đề")

    def test_changing_the_style_note_invalidates_the_saved_translation(self):
        self._build(("Tiêu đề", "Mô tả", []))
        opts = WorkflowOptions(langs=["vi"], style_note="giọng vui")
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
             mock.patch.object(quy_trinh, "_stt_ready", return_value=False), \
             mock.patch.object(quy_trinh, "_translate_meta", return_value=("Mới", "Mới", [])) as tm:
            _, info = quy_trinh._build_request(lib.get_item("a1"), opts, cues=CUES, cues_lang="zh", cues_by="asr")
        tm.assert_called_once()
        self.assertEqual(info["titleVi"], "Mới")


if __name__ == "__main__":
    unittest.main()
