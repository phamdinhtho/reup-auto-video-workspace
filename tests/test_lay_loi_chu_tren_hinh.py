"""Video có phụ đề in trên hình: lời gốc tự lấy từ chữ đó (DeepSeek OCR) trong `gather_cues`, dùng chung cho quy trình theo lịch
và nút chạy tay; lỗi thì rơi xuống nguồn nghe, huỷ thì dừng hẳn."""

import unittest
from unittest import mock

from backend.mo_hinh import WorkflowOptions
from backend.services.tu_dong_hoa import quy_trinh
from backend.services.dung_video import quy_trinh_chuan

ITEM = {"id": "a1", "platform": "Bilibili", "url": "https://www.bilibili.com/video/BV1xx"}
HARD = {"pos": "bottom", "lang": "zh"}
OCR = ("zh", [[0.0, 1.0, "你好"], [2.0, 1.0, "再见"]])


class GatherHardSubsTest(unittest.TestCase):
    def setUp(self):
        self.saved = None                  # (lang, cues) hoặc None
        self.saved_by = None
        self.asr_calls: list = []
        self.stt = False
        self.ocr_calls: list = []
        self.ocr_result = OCR
        self.enabled = True

        def fake_ocr(item, hard, run, job=None):
            self.ocr_calls.append(hard)
            if isinstance(self.ocr_result, Exception):
                raise self.ocr_result
            return self.ocr_result

        def fake_asr(item_id, audio, lang, run, job=None):
            self.asr_calls.append(item_id)
            return "zh", [[0.0, 1.0, "nghe"]]

        for p in (
            mock.patch.object(quy_trinh.lib, "get_cues", lambda i: self.saved),
            mock.patch.object(quy_trinh.lib, "cues_by", lambda i: self.saved_by),
            mock.patch.object(quy_trinh, "_read_hard_subs", fake_ocr),
            mock.patch.object(quy_trinh, "_transcribe_item", fake_asr),
            mock.patch.object(quy_trinh, "_audio_path_of", lambda item: "x.m4a"),
            mock.patch.object(quy_trinh, "_stt_ready", lambda: self.stt),
            mock.patch.object(quy_trinh.chat_web, "enabled", lambda: self.enabled),
            mock.patch.object(quy_trinh.meta_web, "status", lambda: {"logged_in_at": ""}),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_hard_subs_read_text_on_screen(self):
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh", hard=HARD), (OCR[1], "zh", "ocr"))
        self.assertEqual(self.ocr_calls, [HARD])
        self.assertEqual(self.asr_calls, [])

    def test_without_hard_subs_ocr_is_never_used(self):
        self.stt = True
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh")[2], "asr")
        self.assertEqual(self.ocr_calls, [])

    def test_cues_heard_before_are_not_reused_for_a_hard_sub_video(self):
        self.saved, self.saved_by = ("zh", [[0.0, 1.0, "nghe"]]), "asr"
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh", hard=HARD)[2], "ocr")

    def test_ocr_cues_saved_at_the_same_position_are_reused_but_not_at_another(self):
        self.saved, self.saved_by = OCR, "ocr:bottom"
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh", hard=HARD)[2], "saved")
        self.assertEqual(self.ocr_calls, [])
        out = quy_trinh.gather_cues(ITEM, "zh", hard={"pos": "top", "lang": "zh"})
        self.assertEqual(out[2], "ocr")
        self.assertEqual(self.ocr_calls, [{"pos": "top", "lang": "zh"}])

    def test_ocr_failure_falls_back_to_listening(self):
        self.ocr_result, self.stt = RuntimeError("DeepSeek không đọc được chữ nào trên hình."), True
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh", hard=HARD)[2], "asr")

    def test_ocr_failure_with_no_way_to_listen_reports_the_ocr_error(self):
        self.ocr_result = RuntimeError("Không thấy chữ nào trên hình ở vị trí đã chọn")
        with self.assertRaises(RuntimeError) as cm:
            quy_trinh.gather_cues(ITEM, "zh", hard=HARD)
        self.assertIn("Không thấy chữ nào trên hình", str(cm.exception))

    def test_cancel_stops_instead_of_falling_back(self):
        self.ocr_result, self.stt = RuntimeError("Đã huỷ"), True
        with self.assertRaises(RuntimeError):
            quy_trinh.gather_cues(ITEM, "zh", run={"cancel": True}, hard=HARD)
        self.assertEqual(self.asr_calls, [])

    def test_deepseek_off_skips_ocr(self):
        self.enabled, self.stt = False, True
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh", hard=HARD)[2], "asr")
        self.assertEqual(self.ocr_calls, [])

    def test_forcing_asr_never_reads_the_screen(self):
        self.stt = True
        self.assertEqual(quy_trinh.gather_cues(ITEM, "zh", force_asr=True, hard=HARD)[2], "asr")
        self.assertEqual(self.ocr_calls, [])


class BuildRequestHardTest(unittest.TestCase):
    def _hard_passed(self, item, **opts):
        seen = {}

        def fake_gather(item, hint, run=None, job=None, force_asr=False, hard=None):
            seen.update(hint=hint, hard=hard)
            raise RuntimeError("dừng sau khi bắt tham số")
        with mock.patch.object(quy_trinh, "gather_cues", fake_gather), mock.patch.object(quy_trinh, "_audio_path_of", lambda i: "x.m4a"):
            with self.assertRaises(RuntimeError):
                quy_trinh._build_request(item, WorkflowOptions(langs=["vi"], **opts))
        return seen

    def test_form_option_sets_position_from_the_video_and_language_from_the_form(self):
        seen = self._hard_passed({**ITEM, "hard_sub_pos": "middle"}, hard_subs=True, hard_sub_lang="ja")
        self.assertEqual(seen["hard"], {"pos": "middle", "lang": "ja"})

    def test_video_param_alone_is_enough_and_language_defaults_to_the_platform(self):
        seen = self._hard_passed({**ITEM, "hard_subs": True})
        self.assertEqual(seen["hard"], {"pos": "bottom", "lang": "zh"})          # Bilibili: mặc định nói tiếng Trung

    def test_no_hard_subs_means_no_ocr_request(self):
        self.assertIsNone(self._hard_passed(ITEM)["hard"])


class TranscriptStageTest(unittest.TestCase):
    def test_toggling_hard_subs_makes_the_transcript_stage_stale(self):
        opts = quy_trinh_chuan.BY_KEY["transcript"].options
        self.assertIn("hard_subs", opts)
        self.assertIn("hard_sub_lang", opts)


if __name__ == "__main__":
    unittest.main()
