"""Lời gốc lưu HAI bản riêng (người dùng: "tại sao dịch xong lại mất lời gốc, có phải bị ghi đè không, chẳng lẽ phải lấy lại lời gốc?"):
- `.cues.json`: lời gốc DÙNG cho các bước sau (nhận dạng giọng nói, hoặc chữ trên hình đã hiệu đính);
- `.cues-tho.json`: chữ đọc từ hình CHƯA hiệu đính (OCR thô), giữ riêng để hiệu đính lại không phải đọc lại hình (cả chục phút).
Trước đây hiệu đính ghi đè bản thô trong cùng một file, hiệu đính bị cắt ngang để bản thô nằm đó như thể đã hiệu đính, và "Đặt lại" xoá lời gốc."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.routes import kho as route_kho
from backend.dung_video.services import quy_trinh_chuan
from backend.kho_video.services import kho as lib
from backend.phu_de.services import doc_chu
from backend.tu_dong_hoa.services import quy_trinh

THO = [[0.0, 2.0, "你好吗"], [3.0, 1.5, "再见了"]]
DA_SUA = [[0.0, 2.0, "你好"], [3.0, 1.5, "再见"]]
ITEM = {"id": "a1", "key": "k:a1", "url": "", "title": "V", "rel": "Bilibili/K/v.mp4", "ext": "mp4", "added_at": "2026-10-01T10:00:00", "size": 1, "duration": 600}


class KhoTamCase(unittest.TestCase):
    """Kho tạm có một mục `a1` (chưa có lời gốc nào)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(b"x")
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([dict(ITEM)])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class KhoCuesTest(KhoTamCase):
    def test_the_two_copies_are_separate_files_and_do_not_overwrite_each_other(self):
        self.assertIsNone(lib.get_cues_tho("a1"))
        self.assertTrue(lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom"))
        self.assertTrue((self.root / "Bilibili/K/v.cues-tho.json").is_file())
        self.assertFalse((self.root / "Bilibili/K/v.cues.json").exists(), "lưu bản thô không được tạo hay ghi vào lời gốc dùng được")
        self.assertIsNone(lib.get_cues("a1"))
        self.assertTrue(lib.save_cues("a1", "zh", DA_SUA, by="ocr:bottom"))               # hiệu đính xong ghi bản dùng được
        self.assertEqual(lib.get_cues("a1"), ("zh", DA_SUA))
        self.assertEqual(lib.get_cues_tho("a1"), ("zh", THO), "bản thô còn nguyên, không bị bản đã sửa ghi đè")
        self.assertEqual((lib.cues_by("a1"), lib.cues_tho_by("a1")), ("ocr:bottom", "ocr:bottom"))

    def test_clearing_the_usable_cues_keeps_the_raw_copy_unless_asked(self):
        lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom")
        lib.save_cues("a1", "zh", DA_SUA, by="ocr:bottom")
        self.assertTrue(lib.clear_cues("a1"))
        self.assertIsNone(lib.get_cues("a1"))
        self.assertEqual(lib.get_cues_tho("a1"), ("zh", THO))
        self.assertFalse(lib.clear_cues("a1"), "không còn gì để xoá ở bản dùng được")
        self.assertTrue(lib.clear_cues("a1", ca_ban_tho=True))
        self.assertIsNone(lib.get_cues_tho("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.cues-tho.json").exists())

    def test_deleting_the_video_removes_both_files(self):
        lib.save_cues_tho("a1", "zh", THO)
        lib.save_cues("a1", "zh", DA_SUA)
        self.assertTrue(lib.delete_item("a1"))
        for ten in ("v.mp4", "v.cues.json", "v.cues-tho.json"):
            self.assertFalse((self.root / "Bilibili/K" / ten).exists(), ten)

    def test_a_raw_path_pointing_outside_the_library_is_ignored(self):
        items = lib._load_index()
        items[0]["cues_tho_rel"] = "../ngoai.json"
        lib._save_index(items)
        (Path(self._tmp.name) / "ngoai.json").write_text(json.dumps({"lang": "zh", "cues": THO}), encoding="utf-8")
        self.assertIsNone(lib.get_cues_tho("a1"))

    def test_raw_copy_is_derived_data_cleaned_with_the_rest(self):
        self.assertIn("cues_tho_rel", lib._DERIVED_KEYS)
        lib.save_cues_tho("a1", "zh", THO)
        paths, _ = lib._item_files(lib.get_item("a1"), keep_thumb=True)
        self.assertIn(self.root / "Bilibili/K/v.cues-tho.json", [p for p in paths if p is not None])


class LamLaiGiuLoiGocTest(KhoTamCase):
    """Chạy lại không được bắt lấy lại lời gốc: "Đặt lại" giữ cả hai bản; làm lại bước sau bước Lời gốc cũng giữ; chỉ làm lại hẳn bước Lời gốc mới xoá."""

    def _luu_ca_hai(self):
        lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom")
        lib.save_cues("a1", "zh", DA_SUA, by="ocr:bottom")

    def test_reset_flow_keeps_the_saved_source_text(self):
        self._luu_ca_hai()
        lib.set_flow("a1", "done")
        with mock.patch.object(lib, "require_library", lambda: None):
            self.assertEqual(asyncio.run(route_kho.api_library_flow_reset("a1")), {"ok": True})
        self.assertIsNone(lib.get_item("a1").get("flow"), "dấu quy trình đã đặt lại")
        self.assertEqual(lib.get_cues("a1"), ("zh", DA_SUA))
        self.assertEqual(lib.get_cues_tho("a1"), ("zh", THO))

    def test_redoing_a_later_stage_keeps_the_source_text(self):
        self._luu_ca_hai()
        quy_trinh_chuan.invalidate("a1", "translate")
        self.assertEqual(lib.get_cues("a1"), ("zh", DA_SUA))
        self.assertEqual(lib.get_cues_tho("a1"), ("zh", THO))

    def test_redoing_the_source_text_stage_removes_both_on_purpose(self):
        self._luu_ca_hai()
        quy_trinh_chuan.invalidate("a1", "transcript")
        self.assertIsNone(lib.get_cues("a1"))
        self.assertIsNone(lib.get_cues_tho("a1"), "bước Lời gốc làm lại hẳn: đọc lại từ hình")


class DocLaiTuBanThoTest(KhoTamCase):
    """`doc_chu.run_ocr` không đọc lại hình khi đã có bản thô; `_read_hard_subs` ghi bản đã sửa SAU khi hiệu đính xong và giữ nguyên bản thô."""

    def _khong_duoc_doc_hinh(self):
        def boom(*a, **k):
            raise AssertionError("không được đọc lại hình khi đã có chữ đã đọc")
        return [mock.patch.object(lib, "source_path", boom), mock.patch.object(doc_chu, "_do_file", boom)]

    def _chay(self, vi_tri="bottom"):
        job = {"stage": "", "percent": 0.0}
        for p in self._khong_duoc_doc_hinh():
            p.start()
            self.addCleanup(p.stop)
        return doc_chu.run_ocr(job, lib.get_item("a1"), vi_tri, "zh"), job

    def test_the_usable_copy_wins_and_is_reported_as_saved(self):
        lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom")
        lib.save_cues("a1", "zh", DA_SUA, by="ocr:bottom")
        res, _ = self._chay()
        self.assertEqual((res["by"], res["cues"]), ("saved", DA_SUA))

    def test_only_the_raw_copy_is_reused_and_still_needs_proofreading(self):
        lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom")
        res, job = self._chay()
        self.assertEqual(res["cues"], THO)
        self.assertEqual(res["by"], "ocr", "khác 'saved' để người gọi vẫn hiệu đính (quy_trinh._read_hard_subs chỉ bỏ qua hiệu đính khi by == 'saved')")
        self.assertFalse(res["failed"])
        self.assertIn("chưa hiệu đính", job["stage"])

    def test_a_raw_copy_read_at_another_position_is_not_reused(self):
        lib.save_cues_tho("a1", "zh", THO, by="ocr:top")
        with self.assertRaises(AssertionError):                    # đi tới bước đọc hình: bản thô ở vị trí khác không dùng được
            self._chay("bottom")

    def test_proofreading_writes_the_fixed_copy_and_leaves_the_raw_one_alone(self):
        lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom")
        with mock.patch.object(quy_trinh.hieu_dinh, "proofread", lambda cues, lang, huy, stage, **kw: (DA_SUA, 2)), \
                mock.patch.object(quy_trinh.doc_chu, "run_ocr", lambda job, item, pos, lang: {"lang": "zh", "cues": THO, "by": "ocr", "failed": 0}):
            lang, cues = quy_trinh._read_hard_subs(lib.get_item("a1"), {"pos": "bottom", "lang": "zh"}, None)
        self.assertEqual((lang, cues), ("zh", DA_SUA))
        self.assertEqual(lib.get_cues("a1"), ("zh", DA_SUA))
        self.assertEqual(lib.get_cues_tho("a1"), ("zh", THO))

    def test_proofreading_cut_short_does_not_leave_raw_text_marked_as_proofread(self):
        """Lỗi cũ: OCR lưu ngay vào `.cues.json`; hiệu đính hỏng giữa chừng thì lần sau thấy 'bản đã lưu' và BỎ QUA hiệu đính. Giờ bản dùng được chỉ ghi sau hiệu đính."""
        def hong(cues, lang, huy, stage, **kw):
            raise RuntimeError("DeepSeek bận")
        lib.save_cues_tho("a1", "zh", THO, by="ocr:bottom")
        with mock.patch.object(quy_trinh.hieu_dinh, "proofread", hong), \
                mock.patch.object(quy_trinh.doc_chu, "run_ocr", lambda job, item, pos, lang: {"lang": "zh", "cues": THO, "by": "ocr", "failed": 0}):
            with self.assertRaises(RuntimeError):
                quy_trinh._read_hard_subs(lib.get_item("a1"), {"pos": "bottom", "lang": "zh"}, None)
        self.assertIsNone(lib.get_cues("a1"), "chưa hiệu đính xong thì chưa có lời gốc dùng được")
        res, _ = self._chay()
        self.assertEqual(res["by"], "ocr", "lần sau dùng bản thô và hiệu đính lại, không đọc lại hình và không bỏ qua hiệu đính")


if __name__ == "__main__":
    unittest.main()
