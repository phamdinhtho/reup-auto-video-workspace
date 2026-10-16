"""Ước tính thời gian xử lý (services/estimate.py): học từ lần chạy thật, hệ số khởi điểm khi chưa có mẫu."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.routes import library as routes
from backend.schemas import LibraryEstimate
from backend.services import estimate
from backend.services import library as lib


class EstimateCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._patches = [mock.patch.object(estimate, "TIMINGS_FILE", self.root / "timings.json"),
                         mock.patch.object(lib, "LIBRARY_DIR", self.root / "kho"),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "kho" / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        (self.root / "kho").mkdir()
        lib._save_index([
            {"id": "a", "key": "k:a", "url": "", "title": "A", "rel": "B/a.mp4", "ext": "mp4", "size": 1, "duration": 100,
             "platform": "Bilibili", "added_at": "2026-10-01T10:00:00"},
            {"id": "y", "key": "k:y", "url": "https://youtu.be/x", "title": "Y", "rel": "Y/y.mp4", "ext": "mp4", "size": 1, "duration": 200,
             "platform": "YouTube", "added_at": "2026-10-01T10:00:01"},
        ])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class RecordTest(EstimateCase):
    def test_defaults_until_samples_exist(self):
        self.assertEqual(estimate.ratio("job"), (estimate.DEFAULT_RATIO["job"], 0))

    def test_ratio_is_the_median_per_video_second_per_language(self):
        estimate.record("job", 100, 100)             # 1,0
        estimate.record("job", 100, 400, langs=2)    # 2,0 mỗi ngôn ngữ
        estimate.record("job", 100, 300)             # 3,0
        self.assertEqual(estimate.ratio("job"), (2.0, 3))
        self.assertEqual(estimate.ratio("asr")[1], 0)         # loại khác không lẫn vào

    def test_nonsense_samples_are_ignored(self):
        estimate.record("job", 2, 10)                 # video quá ngắn
        estimate.record("job", 100, 0)                # không có thời gian
        estimate.record("job", None, 50)
        estimate.record("job", 100, 100 * (estimate.MAX_RATIO + 1))   # tạm dừng hàng giờ rồi chạy tiếp
        estimate.record("khac", 100, 50)
        self.assertEqual(estimate.ratio("job")[1], 0)

    def test_keeps_only_the_latest_samples(self):
        for n in range(estimate.SAMPLES_MAX + 7):
            estimate.record("asr", 100, 50 + n)
        self.assertEqual(estimate.ratio("asr")[1], estimate.SAMPLES_MAX)

    def test_broken_file_never_raises_and_heals(self):
        (self.root / "timings.json").write_text("{không phải json", encoding="utf-8")
        self.assertEqual(estimate.ratio("job"), (estimate.DEFAULT_RATIO["job"], 0))   # đọc hỏng thì dùng khởi điểm
        estimate.record("job", 100, 100)                       # không ném lỗi; thống kê không quan trọng nên ghi lại từ đầu
        self.assertEqual(estimate.ratio("job"), (1.0, 1))


class PredictTest(EstimateCase):
    def test_asr_only_for_items_without_saved_lines_and_not_youtube(self):
        out = estimate.predict(["a", "y"], 1)
        by = {i["id"]: i for i in out["items"]}
        self.assertTrue(by["a"]["asr"])
        self.assertFalse(by["y"]["asr"])                      # YouTube lấy phụ đề có sẵn
        self.assertEqual(by["a"]["sec"], round(100 * 0.6 + 100 * 1.0))
        self.assertEqual(by["y"]["sec"], round(200 * 1.0))
        self.assertEqual(out["total"], by["a"]["sec"] + by["y"]["sec"])
        self.assertFalse(out["learned"])

    def test_saved_lines_skip_asr(self):
        with mock.patch.object(lib, "get_cues", return_value=("zh", [{"s": 0}])):
            self.assertFalse(estimate.predict(["a"], 1)["items"][0]["asr"])

    def test_more_languages_cost_more_and_learned_numbers_are_used(self):
        estimate.record("job", 100, 50)                        # 0,5 mỗi giây video mỗi ngôn ngữ
        one, three = estimate.predict(["y"], 1), estimate.predict(["y"], 3)
        self.assertEqual((one["job"], three["job"]), (100, 300))
        self.assertTrue(one["learned"])
        self.assertEqual(one["samples"]["job"], 1)

    def test_unknown_ids_are_skipped(self):
        self.assertEqual(estimate.predict(["khong-co"], 1)["items"], [])

    def test_route_returns_the_prediction(self):
        out = asyncio.run(routes.api_library_estimate(LibraryEstimate(item_ids=["a"], langs=2)))
        self.assertEqual(out["items"][0]["id"], "a")
        self.assertGreater(out["total"], 0)


if __name__ == "__main__":
    unittest.main()
