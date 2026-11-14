"""Form Quy trình gửi `voices_by.Male = null` khi chưa chọn giọng nam (bật "tự nhận dạng giọng"): từng bị 422 và giao diện chỉ báo
"Không tạo được tác vụ lồng tiếng". Server phải nhận và bỏ giới tính chưa có giọng; `cues_by` phải nhận mọi nguồn lời gốc."""
import unittest

from backend.kho_video.models.kho import LibraryProcess
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh

FEMALE = {"vi": "vieneu:Trúc Ly"}


def opts(**kw):
    return WorkflowOptions(langs=["vi"], gender="Female", auto_gender=True, **kw)


class VoicesByNullTest(unittest.TestCase):
    def test_null_gender_is_dropped(self):
        o = opts(voices_by={"Female": FEMALE, "Male": None})
        self.assertEqual(o.voices_by, {"Female": FEMALE})

    def test_all_null_becomes_none(self):
        self.assertIsNone(opts(voices_by={"Female": None, "Male": None}).voices_by)
        self.assertIsNone(opts(voices_by={"Female": {}, "Male": None}).voices_by)

    def test_full_and_missing_are_untouched(self):
        both = {"Female": FEMALE, "Male": {"vi": "vieneu:Adam bựa"}}
        self.assertEqual(opts(voices_by=both).voices_by, both)
        self.assertIsNone(opts().voices_by)

    def test_voice_of_the_missing_gender_is_left_to_the_server(self):
        """Nghe ra giọng nam mà form chưa chọn giọng nam: không có giọng riêng (None) để server chọn mặc định, không lỗi."""
        o = opts(voices={"vi": "x"}, voices_by={"Female": FEMALE, "Male": None})
        used = "Male"
        voices = o.voices if used == o.gender and not o.voices_by else (o.voices_by or {}).get(used)
        self.assertIsNone(voices)

    def test_effective_options_with_a_null_gender(self):
        o = opts(voices_by={"Female": FEMALE, "Male": None})
        e = quy_trinh.effective_options({"id": "a", "gender": "Male"}, o)
        self.assertIsNone(e.voices)

    def test_workflow_language_check_survives_null_gender(self):
        o = opts(voices_by={"Female": FEMALE, "Male": None})
        self.assertTrue(all(k in ("vi",) for v in (o.voices_by or {}).values() for k in v))


class CuesByTest(unittest.TestCase):
    def test_every_cue_source_is_accepted(self):
        for by in ("saved", "subtitles", "asr", "ocr", "meta", None):
            body = LibraryProcess(options=opts(), cues_by=by)
            self.assertEqual(body.cues_by, by)

    def test_unknown_source_is_still_rejected(self):
        with self.assertRaises(ValueError):
            LibraryProcess(options=opts(), cues_by="khac")


if __name__ == "__main__":
    unittest.main()
