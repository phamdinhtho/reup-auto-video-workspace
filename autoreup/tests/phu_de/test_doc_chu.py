"""OCR phụ đề cứng qua DeepSeek (phu_de/services/doc_chu.py): chọn khung, gộp dòng phụ đề, chạy thật với ffmpeg và DeepSeek giả."""

import asyncio
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from backend.kho_video.routes import kho as routes
from backend.kho_video.models.kho import LibraryOcr
from backend.phu_de.services import doc_chu
from backend.ai.services import chat_web

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase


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


class DefaultsTest(unittest.TestCase):
    def test_measured_limits_for_long_videos(self):
        self.assertEqual(chat_web.IMAGES_MAX, 32)                      # đã đo 20/10/2026: 8..45 ảnh ổn, 48 lỗi; chọn 32 để còn đệm
        self.assertEqual(doc_chu.MAX_FRAMES, 7200)                     # video 2 giờ vẫn lấy mẫu mỗi giây
        # 2 giờ ở 1 khung/giây phải đọc được trong trần số lần hỏi
        self.assertLessEqual(doc_chu.MAX_FRAMES, doc_chu.MAX_BATCHES * chat_web.IMAGES_MAX * doc_chu.STACK)


class StripRepeatedTest(unittest.TestCase):
    def test_watermark_on_most_frames_is_dropped_and_speech_kept(self):
        speech = [f"第{i}句话" for i in range(10)]
        texts = [f"{s} / @小贝饿了" for s in speech] + ["", "@小贝饿了"]
        out = doc_chu.strip_repeated(texts)
        self.assertEqual(out[:10], speech)                           # chỉ còn lời thoại
        self.assertEqual(out[10:], ["", ""])                         # khung chỉ có watermark thành rỗng

    def test_watermark_is_matched_ignoring_case_spaces_and_punctuation(self):
        texts = [f"句{i} / Bilibili @ User" if i % 2 else f"句{i} / bilibili@user!" for i in range(8)]
        self.assertEqual(doc_chu.strip_repeated(texts), [f"句{i}" for i in range(8)])

    def test_a_line_that_repeats_only_sometimes_is_real_speech(self):
        texts = [f"句{i}" for i in range(20)]
        for i in (0, 5, 11):
            texts[i] = "好的 / " + texts[i]                           # 3/20 khung: dưới REPEAT_MIN và dưới tỉ lệ
        self.assertEqual(doc_chu.strip_repeated(texts), texts)

    def test_too_few_frames_means_no_evidence(self):
        texts = ["@台标"] * (doc_chu.REPEAT_MIN - 1)
        self.assertEqual(doc_chu.strip_repeated(texts), texts)

    def test_empty_and_noise_frames_are_ignored_in_the_share(self):
        self.assertEqual(doc_chu.strip_repeated(["", "", ""]), ["", "", ""])


class StackTest(unittest.TestCase):
    def test_strips_are_stacked_top_to_bottom_with_red_separators_and_a_number_column(self):
        import io
        out = Image.open(io.BytesIO(doc_chu.stack_strips([jpeg(1), jpeg(2), jpeg(3)]))).convert("RGB")
        g = doc_chu.GUTTER
        self.assertEqual(out.size, (64 + g, 16 * 3 + 6 * 2))
        self.assertGreater(out.getpixel((5, 17))[0], 200)               # đường kẻ đỏ giữa dải 1 và 2
        self.assertLess(out.getpixel((g + 5, 5))[0], 120)               # dải thật không đỏ chói
        self.assertLess(sum(out.getpixel((2, 2))), 60)                  # cột số bên trái là nền đen
        # có số thật được vẽ trong cột (không chỉ nền đen)
        self.assertTrue(any(sum(out.getpixel((x, y))) > 400 for x in range(g) for y in range(16)))

    def test_numbering_starts_at_the_given_strip_number(self):
        a = doc_chu.stack_strips([jpeg(1), jpeg(2)], 1)
        b = doc_chu.stack_strips([jpeg(1), jpeg(2)], 5)
        self.assertNotEqual(a, b)                                       # số khác nhau thì ảnh khác nhau


class ReadBatchesTest(unittest.TestCase):
    def setUp(self):
        # Các test cấu trúc dưới đây giả định 8 ảnh mỗi lượt cho gọn số liệu; mặc định thật là 32 (xem DefaultsTest và test chia đôi).
        p = mock.patch.object(chat_web, "IMAGES_MAX", 8)
        p.start()
        self.addCleanup(p.stop)
        for q in (mock.patch.object(doc_chu, "OCR_META_DU_PHONG", False),        # không gọi Meta AI / Grok thật trên máy đã đăng nhập (chuỗi nhà cung cấp có test riêng ở NhaCungCapTest, test_meta_ocr.py)
                  mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", False), mock.patch.object(doc_chu, "OCR_QWEN_THAY_GROK", False)):
            q.start()
            self.addCleanup(q.stop)

    def test_last_attempt_asks_again_with_half_the_images_and_a_fresh_window(self):
        sizes, firsts = [], []
        real = doc_chu.stack_strips

        def fake(images, names, counts=None):
            sizes.append(len(images))
            if len(sizes) <= 2:                                      # hai lần thử đầu cả lượt 8 ảnh đều lỗi (ví dụ: ảnh tải lên báo bận)
                raise chat_web.WebChatError("không gửi được tin kèm ảnh")
            return ["x"] * sum(counts)
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", fake), mock.patch.object(chat_web, "reset_session") as reset, \
                mock.patch.object(doc_chu, "stack_strips", lambda s, first=1: firsts.append(first) or real(s, first)):
            out = doc_chu._read_batches([jpeg(i) for i in range(32)], "zh", job, 0.0, 100.0)    # 32 dải = 8 ảnh = đúng một lượt
        self.assertEqual(out, ["x"] * 32)
        self.assertEqual(sizes, [8, 8, 4, 4])                        # lần cuối chia làm hai nửa 4 ảnh
        self.assertEqual(job["read_failed"], 0)
        reset.assert_called_once()
        self.assertEqual(firsts[-8:], [1, 5, 9, 13, 1, 5, 9, 13])    # mỗi nửa đánh số lại từ 1 (mỗi lần hỏi là một cuộc trò chuyện riêng)

    def test_a_single_image_cannot_be_halved(self):
        sizes = []

        def fake(images, names, counts=None):
            sizes.append(len(images))
            raise chat_web.WebChatError("lỗi")
        with mock.patch.object(chat_web, "ocr_images", fake), mock.patch.object(chat_web, "reset_session"):
            with self.assertRaises(chat_web.WebChatError):
                doc_chu._read_batches([jpeg(i) for i in range(4)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0)
        self.assertEqual(sizes, [1, 1, 1])                           # một ảnh: cả ba lần đều hỏi lại đúng ảnh đó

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

    def test_last_stack_may_be_smaller_and_every_strip_is_numbered(self):
        import io
        seen = {}

        def fake(images, names, counts=None):
            seen.update(images=images, counts=counts)
            return ["a"] * sum(counts)
        with mock.patch.object(chat_web, "ocr_images", fake):
            doc_chu._read_batches([jpeg(i) for i in range(5)], None, {"stage": "", "percent": 0.0}, 0.0, 100.0)
        self.assertEqual(seen["counts"], [4, 1])
        # dải lẻ cũng được dựng lại kèm cột số (số 5), nên rộng hơn dải gốc
        self.assertEqual(Image.open(io.BytesIO(seen["images"][1])).width, 64 + doc_chu.GUTTER)
        self.assertEqual(seen["images"][1], doc_chu.stack_strips([jpeg(4)], 5))

    def test_numbers_continue_across_the_images_of_one_question(self):
        seen = []
        real = doc_chu.stack_strips
        with mock.patch.object(doc_chu, "stack_strips", lambda s, first=1: seen.append((len(s), first)) or real(s, first)), \
                mock.patch.object(chat_web, "ocr_images", lambda images, names, counts=None: [""] * sum(counts)):
            doc_chu._read_batches([jpeg(i) for i in range(40)], None, {"stage": "", "percent": 0.0}, 0.0, 100.0)
        # lần hỏi 1: 8 ảnh x 4 dải đánh số 1, 5, 9...; lần hỏi 2 đánh số lại từ 1
        self.assertEqual(seen[:3], [(4, 1), (4, 5), (4, 9)])
        self.assertEqual(seen[8:], [(4, 1), (4, 5)])

    def test_every_question_is_saved_as_it_finishes_and_a_rerun_asks_only_the_rest(self):
        """Làm đến đâu lưu đến đó: mỗi lần hỏi DeepSeek xong là lưu (theo mã của chính các ảnh); bị cắt ngang thì lần sau chỉ hỏi phần chưa đọc."""
        store: dict = {}
        saves: list = []

        def nho_moi():
            return {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d), saves.append(len(d)))}
        strips = [jpeg(i) for i in range(40)]                                # 10 ảnh: lần hỏi 1 = 8 ảnh (32 dải), lần hỏi 2 = 2 ảnh (8 dải)
        calls = []

        def fake(images, names, counts=None):
            calls.append(list(counts))
            if len(calls) >= 2:                                              # lần hỏi 2 chết hẳn (cả ba lần thử): giả lập bị cắt ngang
                raise chat_web.WebChatError("hết lượt")
            return [f"s{len(calls)}_{i}" for i in range(sum(counts))]
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", fake), mock.patch.object(chat_web, "reset_session"):
            with self.assertRaises(chat_web.WebChatError):
                doc_chu._read_batches(strips, "zh", job, 0.0, 100.0, nho=nho_moi())
        self.assertEqual(saves, [1])                                         # chỉ lần hỏi 1 (thành công) được lưu; lần hỏng thì không
        asked_again = []

        def fake2(images, names, counts=None):
            asked_again.append(list(counts))
            return ["m"] * sum(counts)
        job2 = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", fake2):
            out = doc_chu._read_batches(strips, "zh", job2, 0.0, 100.0, nho=nho_moi())
        self.assertEqual(asked_again, [[4, 4]])                              # chỉ hỏi lại 8 dải của lần hỏi 2, không hỏi lại 32 dải đã đọc
        self.assertEqual(out[:32], [f"s1_{i}" for i in range(32)])           # phần đã đọc đứng đúng chỗ, đúng thứ tự
        self.assertEqual(out[32:], ["m"] * 8)
        self.assertEqual(saves[-1], 2)

    def test_saved_reading_is_ignored_when_the_images_differ(self):
        store: dict = {}
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d))}
        with mock.patch.object(chat_web, "ocr_images", lambda images, names, counts=None: ["a"] * sum(counts)):
            doc_chu._read_batches([jpeg(i) for i in range(4)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0, nho=nho)
        asked = []

        def fake(images, names, counts=None):
            asked.append(1)
            return ["b"] * sum(counts)
        with mock.patch.object(chat_web, "ocr_images", fake):
            out = doc_chu._read_batches([jpeg(i + 100) for i in range(4)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0, nho=nho)
        self.assertEqual((out, len(asked)), (["b"] * 4, 1))                  # ảnh khác thì phải hỏi lại, không dùng nhầm chữ của ảnh cũ

    def test_second_failure_is_raised_and_cancel_is_respected(self):
        with mock.patch.object(chat_web, "ocr_images", side_effect=chat_web.WebChatError("hết lượt")):
            with self.assertRaises(chat_web.WebChatError):
                doc_chu._read_batches([jpeg(1)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0)
        with self.assertRaises(RuntimeError):
            doc_chu._read_batches([jpeg(1)], "zh", {"cancel": True}, 0.0, 100.0)

    def test_one_bad_question_leaves_a_gap_instead_of_cancelling_the_whole_video(self):
        asked = []

        def fake(images, names, counts=None):
            asked.append(sum(counts))
            if len(asked) in (3, 4, 5):                               # lần hỏi thứ 3 hỏng cả 3 lần thử
                raise chat_web.WebChatError("sai định dạng")
            return ["x"] * sum(counts)
        job = {"stage": "", "percent": 0.0}
        strips = [jpeg(i) for i in range(160)]                         # 5 lần hỏi x 32 dải
        with mock.patch.object(chat_web, "ocr_images", fake), mock.patch.object(chat_web, "reset_session") as reset:
            out = doc_chu._read_batches(strips, "zh", job, 0.0, 100.0)
        self.assertEqual(len(out), 160)
        self.assertEqual(out[64:96], [""] * 32)                        # đúng phần của lần hỏi 3 bị bỏ trống
        self.assertEqual(out[:64] + out[96:], ["x"] * 128)
        self.assertEqual(job["read_failed"], 1)
        self.assertEqual(asked, [32, 32, 32, 32, 16, 32, 32])          # lần hỏi 3 thử đủ 3 lần (lần cuối chỉ nửa đầu, 16 dải) rồi đi tiếp
        reset.assert_called_once()                                     # chỉ lần thử cuối mới mở cửa sổ mới

    def test_a_bad_answer_is_retried_up_to_three_times_before_giving_up(self):
        for ok_on, expect_gap in ((2, False), (3, False), (4, True)):
            with self.subTest(ok_on=ok_on):
                calls = []

                def fake(images, names, counts=None):
                    calls.append(1)
                    if len(calls) < ok_on:
                        raise chat_web.WebChatError("sai định dạng")
                    return ["x"] * sum(counts)
                job = {"stage": "", "percent": 0.0}
                strips = [jpeg(i) for i in range(160)]                 # nhiều lần hỏi: một lần hỏng không vượt ngưỡng
                with mock.patch.object(chat_web, "ocr_images", fake), mock.patch.object(chat_web, "reset_session"):
                    out = doc_chu._read_batches(strips, "zh", job, 0.0, 100.0)
                self.assertEqual(job["read_failed"], 1 if expect_gap else 0)
                self.assertEqual(out[:32] == [""] * 32, expect_gap)    # lần thử thứ 4 không có: chỉ 3 lần cho mỗi lần hỏi

    def test_two_bad_questions_in_a_row_stop_the_reading(self):
        def fake(images, names, counts=None):
            if fake.n >= 2:
                raise chat_web.WebChatError("hết lượt")
            fake.n += 1
            return ["x"] * sum(counts)
        fake.n = 0
        with mock.patch.object(chat_web, "ocr_images", fake):
            with self.assertRaises(chat_web.WebChatError):
                doc_chu._read_batches([jpeg(i) for i in range(160)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0)

    def test_too_many_gaps_make_the_result_unusable(self):
        def fake(images, names, counts=None):
            if fake.n >= 1:                                          # lần hỏi 1 tốt, lần hỏi 2 hỏng cả hai lần thử (không liên tiếp 2 lần hỏi)
                raise chat_web.WebChatError("sai định dạng")
            fake.n += 1
            return ["x"] * sum(counts)
        fake.n = 0
        # 2 lần hỏi (40 dải): hỏng 1/2 > 1/3 tổng số lần hỏi
        with mock.patch.object(chat_web, "ocr_images", fake):
            with self.assertRaises(chat_web.WebChatError) as cm:
                doc_chu._read_batches([jpeg(i) for i in range(40)], "zh", {"stage": "", "percent": 0.0}, 0.0, 100.0)
        self.assertIn("1/2", str(cm.exception))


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
                   mock.patch.object(doc_chu, "OCR_META_DU_PHONG", False), mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", False), mock.patch.object(doc_chu, "OCR_QWEN_THAY_GROK", False),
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

    def test_incomplete_reading_is_reported_and_not_saved_as_complete(self):
        from backend.kho_video.services import kho as lib

        def partial(strips, lang, job, lo, hi, nho=None):
            job["read_failed"] = 1
            return [f"第{i}句" for i in range(len(strips))]
        with mock.patch.object(doc_chu, "_read_batches", partial):
            job = self.wait(doc_chu.start_ocr_job("a1", "bottom", "zh")["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(job["result"]["failed"], 1)
        self.assertIsNone(lib.get_cues_tho("a1"))                      # lần sau không dùng lại bản thiếu đoạn
        complete = self.wait(doc_chu.start_ocr_job("a1", "bottom", "zh")["id"])
        self.assertEqual(complete["result"]["failed"], 0)
        # đọc đủ thì lưu bản THÔ riêng; `.cues.json` (lời gốc dùng được) chỉ có sau khi hiệu đính hoặc người dùng duyệt xong (xem tests/kho_video/test_cues_tho.py)
        self.assertIsNotNone(lib.get_cues_tho("a1"))
        self.assertIsNone(lib.get_cues("a1"))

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
