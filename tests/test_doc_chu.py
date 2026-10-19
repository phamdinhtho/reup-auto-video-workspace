"""OCR phụ đề cứng qua DeepSeek (services/phu_de/doc_chu.py): chọn khung, gộp dòng phụ đề, chạy thật với ffmpeg và DeepSeek giả."""

import asyncio
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from backend.routes.kho_video import kho as routes
from backend.mo_hinh import LibraryOcr
from backend.services.phu_de import doc_chu
from backend.services.ai import chat_web

from tests.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase


def strip(path: Path, kind: str) -> Path:
    """Dải giả: 'blank' (một màu), 'a'/'b' (hai nội dung chữ khác nhau)."""
    img = Image.new("RGB", (64, 16), (20, 20, 20))
    d = ImageDraw.Draw(img)
    if kind == "a":
        d.rectangle((4, 4, 40, 10), fill=(255, 255, 255))
    elif kind == "b":
        d.rectangle((20, 2, 60, 14), fill=(255, 220, 0))
    img.save(path, "JPEG", quality=95)
    return path


class BuildCuesTest(unittest.TestCase):
    def test_consecutive_frames_with_the_same_text_become_one_cue(self):
        cues = doc_chu.build_cues(["", "你好", "你好", "你好吗", "", "再见", ""], 1.0)
        self.assertEqual([c[2] for c in cues], ["你好", "再见"])         # "你好" và "你好吗" đủ giống: cùng một dòng, giữ bản xuất hiện nhiều nhất
        self.assertEqual(cues[0][:2], [1.0, 3.0])
        self.assertEqual(cues[1][:2], [5.0, 1.0] if 1.0 >= doc_chu.MIN_CUE else [5.0, doc_chu.MIN_CUE])

    def test_different_lines_split_and_never_overlap(self):
        cues = doc_chu.build_cues(["第一句话很长", "第二句完全不同", "第二句完全不同"], 1.0)
        self.assertEqual([(c[0], c[1], c[2]) for c in cues], [(0.0, 1.0, "第一句话很长"), (1.0, 2.0, "第二句完全不同")])

    def test_lines_joined_by_the_ai_become_one_line_and_junk_is_dropped(self):
        cues = doc_chu.build_cues(["大家好 / 欢迎来到我的频道", "…", "♪", ""], 1.0)
        self.assertEqual([c[2] for c in cues], ["大家好 欢迎来到我的频道"])

    def test_minimum_duration_and_step(self):
        cues = doc_chu.build_cues(["a", "", "b"], 0.25)
        self.assertEqual([c[1] for c in cues], [doc_chu.MIN_CUE, doc_chu.MIN_CUE])
        self.assertEqual([c[0] for c in cues], [0.0, 0.5])


class PlanFramesTest(unittest.TestCase):
    def test_blank_frames_are_skipped_and_repeats_share_one_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            kinds = ["blank", "a", "a", "b", "blank", "b"]
            paths = [strip(root / f"f{i}.jpg", k) for i, k in enumerate(kinds)]
            rep, unique = doc_chu.plan_frames(paths)
        self.assertEqual(rep, [None, 1, 1, 3, None, 5])                  # khung trống không có đại diện; sau khung trống đọc lại từ đầu
        self.assertEqual(unique, [1, 3, 5])

    def test_nothing_unique_when_everything_is_blank(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [strip(Path(d) / f"f{i}.jpg", "blank") for i in range(3)]
            self.assertEqual(doc_chu.plan_frames(paths), ([None, None, None], []))


class BandFilterTest(unittest.TestCase):
    def test_position_changes_the_crop_offset(self):
        self.assertIn("crop=iw:ih*0.3:0:ih*0.7000", doc_chu.band_filter("bottom", 1.0))
        self.assertIn("crop=iw:ih*0.3:0:0,", doc_chu.band_filter("top", 1.0))
        self.assertIn("ih*0.3500", doc_chu.band_filter("middle", 1.0))
        self.assertTrue(doc_chu.band_filter("bottom", 2.0).startswith("fps=1/2,"))


def jpeg(n: int) -> bytes:
    import io
    buf = io.BytesIO()
    Image.new("RGB", (64, 16), (n * 5 % 256, 40, 40)).save(buf, "JPEG")
    return buf.getvalue()


class StackTest(unittest.TestCase):
    def test_strips_are_stacked_top_to_bottom_with_red_separators(self):
        import io
        out = Image.open(io.BytesIO(doc_chu.stack_strips([jpeg(1), jpeg(2), jpeg(3)]))).convert("RGB")
        self.assertEqual(out.size, (64, 16 * 3 + 6 * 2))
        self.assertGreater(out.getpixel((5, 17))[0], 200)               # đường kẻ đỏ giữa dải 1 và 2
        self.assertLess(out.getpixel((5, 5))[0], 120)                   # dải thật không đỏ chói


class ReadBatchesTest(unittest.TestCase):
    def test_strips_are_stacked_batched_retried_once_and_kept_in_order(self):
        calls, seq = [], iter(range(1000))

        def fake(images, names, counts=None):
            calls.append(list(counts))
            if len(calls) == 2:                                      # lần thử đầu của lần hỏi 2 sai định dạng
                raise chat_web.WebChatError("sai định dạng")
            return [f"s{next(seq)}" for _ in range(sum(counts))]
        strips = [jpeg(i) for i in range(40)]
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", fake):
            out = doc_chu._read_batches(strips, "zh", job, 10.0, 95.0)
        self.assertEqual(out, [f"s{i}" for i in range(40)])
        # 40 dải = 10 ảnh x 4 dải: lần hỏi 1 đính 8 ảnh (32 dải), lần hỏi 2 đính 2 ảnh (8 dải) và thử hai lần
        self.assertEqual(calls, [[4] * 8, [4, 4], [4, 4]])
        self.assertEqual(job["percent"], 95.0)

    def test_last_stack_may_be_smaller_and_a_single_strip_is_sent_as_is(self):
        seen = {}

        def fake(images, names, counts=None):
            seen.update(images=images, counts=counts)
            return ["a"] * sum(counts)
        with mock.patch.object(chat_web, "ocr_images", fake):
            doc_chu._read_batches([jpeg(i) for i in range(5)], None, {"stage": "", "percent": 0.0}, 0.0, 100.0)
        self.assertEqual(seen["counts"], [4, 1])
        self.assertEqual(seen["images"][1], jpeg(4))                      # dải lẻ gửi nguyên, không dựng lại ảnh

    def test_second_failure_is_raised_and_cancel_is_respected(self):
        with mock.patch.object(chat_web, "ocr_images", side_effect=chat_web.WebChatError("hết lượt")):
            with self.assertRaises(chat_web.WebChatError):
                doc_chu._read_batches([jpeg(1)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0)
        with self.assertRaises(RuntimeError):
            doc_chu._read_batches([jpeg(1)], "zh", {"cancel": True}, 0.0, 100.0)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class OcrEndToEndTest(DubEnvCase):
    """Video 6 giây thật (testsrc: mỗi khung khác nhau, có nét), DeepSeek giả trả chữ theo thứ tự khung."""

    def setUp(self):
        super().setUp()
        self.asked: list = []

        def fake_ocr(images, languages="Chinese", counts=None):
            self.asked.append((len(images), languages, list(counts or [])))
            return [f"第{self.seen(i)}句" for i in range(sum(counts or [1] * len(images)))]
        self.count = 0

        def seen(i):
            return i
        self.seen = seen
        self._p = [mock.patch.object(chat_web, "ocr_images", fake_ocr), mock.patch.object(chat_web, "enabled", lambda: True),
                   mock.patch.object(doc_chu, "THU_MUC_BIEN_TAP", self.base / "edit"), mock.patch.object(doc_chu, "SAME_DIFF", 0.0)]   # SAME_DIFF 0: mọi khung khác nhau
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        super().tearDown()

    def wait(self, jid):
        return self.wait_job(jid)

    def test_job_returns_timed_cues_in_order_with_language(self):
        out = doc_chu.start_ocr_job("a1", "bottom", "zh")
        job = self.wait(out["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        res = job["result"]
        self.assertEqual((res["lang"], res["by"]), ("zh", "ocr"))
        self.assertEqual(res["requests"], 1)                          # 6 khung <= 32 khung mỗi lần hỏi
        self.assertEqual(self.asked, [(2, "Chinese", [4, 2])])      # 6 dải = 2 ảnh (4 + 2 dải)
        # 6 khung ở giây 0..5; chữ "第0句".."第5句" khác nhau nên 6 dòng, mỗi dòng 1 giây
        self.assertEqual([(c[0], c[2]) for c in res["cues"]], [(float(i), f"第{i}句") for i in range(6)])
        self.assertTrue(all(abs(c[1] - 1.0) < 1e-6 for c in res["cues"]))
        self.assertFalse(list((self.base / "edit" / "tmp").glob("*")), "phải dọn thư mục tạm")

    def test_requires_deepseek_enabled(self):
        from fastapi import HTTPException
        with mock.patch.object(chat_web, "enabled", lambda: False):
            with self.assertRaises(HTTPException) as cm:
                doc_chu.start_ocr_job("a1")
        self.assertEqual(cm.exception.status_code, 409)
        self.assertIn("DeepSeek", cm.exception.detail)

    def test_unknown_item_is_404_and_bad_position_falls_back(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as cm:
            doc_chu.start_ocr_job("khong-co")
        self.assertEqual(cm.exception.status_code, 404)
        job = self.wait(doc_chu.start_ocr_job("a1", "sideways", None)["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertIsNone(job["result"]["lang"])                      # không biết ngôn ngữ thì không đoán
        self.assertEqual(self.asked[-1][1], "any-language")

    def test_deepseek_error_becomes_a_job_error(self):
        with mock.patch.object(chat_web, "ocr_images", side_effect=chat_web.WebChatError("DeepSeek không phản hồi")):
            job = self.wait(doc_chu.start_ocr_job("a1")["id"])
        self.assertEqual(job["status"], "error")
        self.assertIn("DeepSeek", job["error"])

    def test_route_starts_the_job(self):
        out = asyncio.run(routes.api_library_ocr("a1", LibraryOcr(position="top", lang="zh")))
        job = self.wait(out["id"])
        self.assertEqual(job["status"], "done", job.get("error"))


if __name__ == "__main__":
    unittest.main()
