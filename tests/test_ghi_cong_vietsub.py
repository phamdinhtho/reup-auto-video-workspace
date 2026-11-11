"""Ghi công người vietsub ("Phim được vietsub bởi <tên>"): `dot_phu_de.chen_ghi_cong`, trường `sub_credit` của quy trình và tác vụ lồng tiếng,
file .srt thật do `long_tieng` ghi (chỉ phụ đề TIẾNG VIỆT có dòng này), và chữ ký công đoạn dựng.

Phần chạy thật dùng môi trường lồng tiếng chung (ffmpeg thật, giọng đọc và dịch giả), không đụng dữ liệu thật."""

from pathlib import Path
import tempfile
import unittest

from backend.mo_hinh import DubJob, EditSource, WorkflowOptions
from backend.services.dung_video import quy_trinh_chuan
from backend.services.giong_noi import long_tieng
from backend.services.phu_de import dot_phu_de

from tests.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

TEN = "Thơ Phạm Review"
DONG = f"Phim được vietsub bởi {TEN}"


class ChenGhiCongTest(unittest.TestCase):
    def test_empty_name_or_no_lines_returns_the_input_untouched(self):
        cues, texts = [[1.0, 2.0]], ["a"]
        self.assertEqual(dot_phu_de.chen_ghi_cong(cues, texts, ""), (cues, texts))
        self.assertEqual(dot_phu_de.chen_ghi_cong(cues, texts, "   "), (cues, texts))
        self.assertEqual(dot_phu_de.chen_ghi_cong([], [], TEN), ([], []))
        self.assertEqual(dot_phu_de.dong_ghi_cong(f"  {TEN}  "), DONG)

    def test_gap_at_the_start_gets_its_own_cue_that_ends_before_the_dialogue(self):
        cues, texts = dot_phu_de.chen_ghi_cong([[6.0, 2.0], [9.0, 1.5]], ["một", "hai"], TEN)
        self.assertEqual(texts, [DONG, "một", "hai"])
        self.assertEqual(cues[0][0], 0.2)
        self.assertAlmostEqual(cues[0][0] + cues[0][1], 4.2)                      # hiện 4 giây
        self.assertLess(cues[0][0] + cues[0][1], cues[1][0], "không chồng lên lời thoại")
        self.assertEqual(cues[1:], [[6.0, 2.0], [9.0, 1.5]])

    def test_short_gap_ends_the_credit_just_before_the_first_line(self):
        cues, texts = dot_phu_de.chen_ghi_cong([[2.6, 1.0]], ["một"], TEN)
        self.assertEqual(texts[0], DONG)
        self.assertAlmostEqual(cues[0][0] + cues[0][1], 2.5)

    def test_dialogue_right_at_the_start_prepends_the_credit_to_the_first_line_and_extends_it(self):
        cues, texts = dot_phu_de.chen_ghi_cong([[0.0, 1.5], [6.0, 2.0]], ["một", "hai"], TEN)
        self.assertEqual(texts, [f"({DONG}) một", "hai"])
        self.assertEqual(cues[0], [0.0, 4.0])                                      # kéo dài tới 4 giây vì dòng kế tiếp còn xa
        self.assertEqual(cues[1], [6.0, 2.0])

    def test_extension_never_runs_into_the_next_line(self):
        cues, texts = dot_phu_de.chen_ghi_cong([[0.0, 1.0], [2.0, 2.0]], ["một", "hai"], TEN)
        self.assertLessEqual(cues[0][0] + cues[0][1], 2.0 - 0.05 + 1e-6)
        self.assertGreaterEqual(cues[0][1], 1.0)                                    # không bao giờ ngắn hơn dòng gốc
        self.assertEqual(texts[1], "hai")

    def test_unsorted_cues_use_the_earliest_one(self):
        cues, texts = dot_phu_de.chen_ghi_cong([[8.0, 1.0], [0.0, 1.0]], ["sau", "đầu"], TEN)
        self.assertEqual(texts, ["sau", f"({DONG}) đầu"])

    def test_burned_overlay_reads_the_credit_back_from_the_srt(self):
        """Bản in lên hình đọc lại đúng file .srt bằng `parse_srt`; dòng ghi công không bị `render_overlay` cắt cụt vì không chồng lên lời thoại."""
        cues, texts = dot_phu_de.chen_ghi_cong([[6.0, 2.0]], ["một"], TEN)
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "vi.srt"
            f.write_text("\n".join(f"{i + 1}\n{long_tieng._thoi_gian_srt(c[0])} --> {long_tieng._thoi_gian_srt(c[0] + c[1])}\n{x}\n"
                                   for i, (c, x) in enumerate(zip(cues, texts))), encoding="utf-8")
            doc = dot_phu_de.parse_srt(f)
        self.assertEqual([x[2] for x in doc], [DONG, "một"])
        self.assertAlmostEqual(doc[0][1], 4.0, places=2)


class TuyChonTest(unittest.TestCase):
    def test_name_is_cleaned_and_limited(self):
        self.assertEqual(WorkflowOptions(langs=["vi"], sub_credit=f"  Thơ   Phạm \n Review ").sub_credit, "Thơ Phạm Review")
        self.assertIsNone(WorkflowOptions(langs=["vi"], sub_credit="   ").sub_credit)
        self.assertIsNone(WorkflowOptions(langs=["vi"]).sub_credit)
        self.assertNotIn("<", WorkflowOptions(langs=["vi"], sub_credit="A<b>B").sub_credit)          # chữ này được vẽ lên hình và ghi vào .srt
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], sub_credit="x" * 61)

    def test_signature_of_old_workflows_is_unchanged_and_changes_with_the_credit(self):
        item = {"id": "a1", "size": 1}
        goc = {"mode": "dub", "langs": ["vi"], "render": True, "save_product": True}
        s0 = quy_trinh_chuan.signatures(item, goc)["render"]
        self.assertEqual(quy_trinh_chuan.signatures(item, {**goc, "sub_credit": None})["render"], s0, "quy trình cũ không được thành STALE")
        self.assertEqual(quy_trinh_chuan.signatures(item, {**goc, "sub_credit": ""})["render"], s0)
        self.assertNotEqual(quy_trinh_chuan.signatures(item, {**goc, "sub_credit": TEN})["render"], s0, "đổi tên người vietsub thì phải dựng lại")


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class GhiCongTrongTacVuTest(DubEnvCase):
    def _chay(self, cues, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=kw.pop("langs", ["vi"]), keep_original=False,
                     render=False, name="thu", duration=6, **kw)
        job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        return job

    @staticmethod
    def _srt(job, lang) -> str:
        return Path(job["files"][f"srt-{lang}"][0]).read_text(encoding="utf-8")

    def test_vietnamese_srt_gets_the_credit_and_other_languages_do_not(self):
        job = self._chay([[3.0, 1.5, "你好"], [5.0, 1.0, "再见"]], langs=["vi", "en"], sub_credit=TEN)
        vi, en = self._srt(job, "vi"), self._srt(job, "en")
        self.assertIn(DONG, vi)
        self.assertLess(vi.index(DONG), vi.index("Xin chào"), "dòng ghi công đứng đầu phụ đề")
        self.assertNotIn(DONG, en, "ghi công người VIETSUB chỉ ở phụ đề tiếng Việt")
        self.assertEqual(vi.count("-->"), 3)                                         # 2 dòng thoại + 1 dòng ghi công

    def test_dialogue_at_zero_prepends_the_credit_to_the_first_line(self):
        job = self._chay([[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], sub_credit=TEN)
        vi = self._srt(job, "vi")
        self.assertIn(f"({DONG}) Xin chào 你好", vi)
        self.assertEqual(vi.count("-->"), 2)                                         # không thêm cue chồng lên lời thoại

    def test_without_the_credit_the_srt_is_exactly_as_before(self):
        job = self._chay([[3.0, 1.5, "你好"]])
        vi = self._srt(job, "vi")
        self.assertNotIn("vietsub", vi)
        self.assertEqual(vi.count("-->"), 1)


if __name__ == "__main__":
    unittest.main()
