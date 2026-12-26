"""Nhận dạng giọng nam/nữ của video gốc để chọn giọng lồng tiếng (giong_noi/services/nhan_dien_gioi_tinh.py) và cách
quy trình dùng kết quả (`quy_trinh._speaker_gender`, công đoạn "gender" của quy trình chuẩn)."""

import unittest
from unittest import mock

import numpy as np

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.dung_video.services import quy_trinh_chuan
from backend.giong_noi.services import long_tieng, nhan_dien_gioi_tinh as ngt
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

CUES = [[float(i * 6), 5.0, f"dòng {i}"] for i in range(4)]


def giong(f0: float, giay: float = 5.0) -> np.ndarray:
    """Tín hiệu có thanh kiểu giọng nói: nhiều hài âm, biên độ dao động, thêm chút nhiễu."""
    rng = np.random.default_rng(7)
    t = np.arange(int(ngt.TAN_SO * giay)) / ngt.TAN_SO
    x = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 12)) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
    return (0.2 * x / np.abs(x).max() + 0.01 * rng.standard_normal(t.size)).astype(np.float32)


class UocLuongF0Test(unittest.TestCase):
    def test_pitch_is_recovered(self):
        for f in (100, 130, 200, 250):
            med = float(np.median(ngt.uoc_luong_f0(giong(f))))
            self.assertAlmostEqual(med, f, delta=f * 0.03, msg=f"F0 {f}")

    def test_noise_and_silence_have_no_pitch(self):
        rng = np.random.default_rng(1)
        self.assertEqual(ngt.uoc_luong_f0(np.zeros(16000, dtype=np.float32)).size, 0)
        self.assertLess(ngt.uoc_luong_f0(0.1 * rng.standard_normal(16000).astype(np.float32)).size, 10)

    def test_too_short_input_is_ignored(self):
        self.assertEqual(ngt.uoc_luong_f0(np.zeros(100, dtype=np.float32)).size, 0)

    def test_classify_around_the_threshold(self):
        self.assertEqual(ngt.phan_loai(110.0), ("Male", True))
        self.assertEqual(ngt.phan_loai(210.0), ("Female", True))
        self.assertFalse(ngt.phan_loai(ngt.NGUONG_NAM_NU + 3)[1])       # sát ngưỡng: không kết luận
        self.assertFalse(ngt.phan_loai(ngt.NGUONG_NAM_NU - 3)[1])


class ChonDoanTest(unittest.TestCase):
    def test_short_lines_are_skipped_and_long_ones_clipped(self):
        got = ngt.chon_doan([[0, 0.4, "a"], [5, 30.0, "b"]])
        self.assertEqual(got, [(5.0, ngt.DO_DAI_DOAN_TOI_DA)])

    def test_samples_are_spread_across_the_video(self):
        cues = [[float(i * 3), 2.0, "x"] for i in range(200)]
        got = ngt.chon_doan(cues)
        self.assertEqual(len(got), ngt.SO_DOAN_TOI_DA)
        self.assertEqual(got[0][0], 0.0)
        self.assertGreater(got[-1][0], 500)

    def test_lines_past_the_end_are_dropped(self):
        self.assertEqual(ngt.chon_doan([[0, 2.0, "a"], [100, 2.0, "b"]], tong_giay=50), [(0.0, 2.0)])


class NhanDienTest(unittest.TestCase):
    def _run(self, f0=None, doan=None):
        sound = doan if doan is not None else giong(f0)
        with mock.patch.object(ngt, "_doc_doan", return_value=sound):
            return ngt.nhan_dien("/x/a.mp4", CUES)

    def test_male_voice(self):
        r = self._run(115)
        self.assertEqual((r["gender"], r["sure"]), ("Male", True))
        self.assertAlmostEqual(r["f0"], 115, delta=5)

    def test_female_voice(self):
        self.assertEqual(self._run(220)["gender"], "Female")

    def test_pitch_near_the_threshold_is_not_decided(self):
        r = self._run(ngt.NGUONG_NAM_NU + 2)
        self.assertEqual((r["gender"], r["sure"]), (None, False))
        self.assertIsNotNone(r["f0"])

    def test_no_speech_means_unknown(self):
        r = self._run(doan=np.zeros(16000 * 5, dtype=np.float32))
        self.assertEqual((r["gender"], r["f0"]), (None, None))

    def test_unreadable_audio_means_unknown(self):
        with mock.patch.object(ngt, "_doc_doan", side_effect=OSError("không mở được")):
            self.assertIsNone(ngt.nhan_dien("/x/a.mp4", CUES)["gender"])


ITEM = {"id": "a1", "size": 1000, "duration": 40}


class SpeakerGenderTest(unittest.TestCase):
    def _call(self, opts, found=None, cached=None):
        with mock.patch.object(quy_trinh.lib, "get_gender", return_value=cached), \
             mock.patch.object(quy_trinh.lib, "save_gender") as save, \
             mock.patch.object(quy_trinh.nhan_dien_gioi_tinh, "nhan_dien", return_value=found) as nd:
            return quy_trinh._speaker_gender(ITEM, "/x/a.mp4", CUES, opts), save, nd

    def test_off_keeps_the_user_choice_and_never_listens(self):
        opts = WorkflowOptions(langs=["vi"], gender="Male", voices={"vi": "vieneu:Adam bựa"})
        (gender, voices, info), save, nd = self._call(opts)
        self.assertEqual((gender, voices, info), ("Male", {"vi": "vieneu:Adam bựa"}, None))
        nd.assert_not_called()
        save.assert_not_called()

    def test_detected_gender_wins_and_uses_its_own_voices(self):
        opts = WorkflowOptions(langs=["vi"], gender="Male", auto_gender=True, voices={"vi": "nam"},
                               voices_by={"Female": {"vi": "nu"}, "Male": {"vi": "nam"}})
        (gender, voices, info), save, _ = self._call(opts, {"gender": "Female", "f0": 215.0, "frames": 300, "sure": True})
        self.assertEqual((gender, voices), ("Female", {"vi": "nu"}))
        self.assertEqual((info["detected"], info["used"], info["sure"], info["cached"]), ("Female", "Female", True, False))
        save.assert_called_once()

    def test_voices_of_the_other_gender_are_not_reused(self):
        opts = WorkflowOptions(langs=["vi"], gender="Male", auto_gender=True, voices={"vi": "giọng nam đã chọn"})
        (gender, voices, _), _, _ = self._call(opts, {"gender": "Female", "f0": 215.0, "frames": 300, "sure": True})
        self.assertEqual((gender, voices), ("Female", None))            # để server chọn giọng nữ mặc định

    def test_same_gender_keeps_the_chosen_voices(self):
        opts = WorkflowOptions(langs=["vi"], gender="Male", auto_gender=True, voices={"vi": "giọng nam đã chọn"})
        (gender, voices, _), _, _ = self._call(opts, {"gender": "Male", "f0": 110.0, "frames": 300, "sure": True})
        self.assertEqual((gender, voices), ("Male", {"vi": "giọng nam đã chọn"}))

    def test_unsure_result_falls_back_to_the_form_choice(self):
        opts = WorkflowOptions(langs=["vi"], gender="Female", auto_gender=True)
        (gender, _, info), _, _ = self._call(opts, {"gender": None, "f0": 161.0, "frames": 300, "sure": False})
        self.assertEqual(gender, "Female")
        self.assertEqual((info["detected"], info["used"]), (None, "Female"))

    def test_saved_result_is_reused_without_listening_again(self):
        opts = WorkflowOptions(langs=["vi"], gender="Female", auto_gender=True)
        saved = {"gender": "Male", "f0": 105.0, "frames": 300, "sure": True}
        (gender, _, info), save, nd = self._call(opts, found=None, cached=saved)
        self.assertEqual((gender, info["cached"]), ("Male", True))
        nd.assert_not_called()
        save.assert_not_called()


def _opts(**kw) -> dict:
    return WorkflowOptions(langs=["vi"], **kw).model_dump()


class StageTest(unittest.TestCase):
    def test_stage_exists_only_when_enabled_and_dubbing(self):
        keys = lambda o: [s.key for s in quy_trinh_chuan.enabled(o)]   # noqa: E731
        self.assertNotIn("gender", keys(_opts()))
        self.assertIn("gender", keys(_opts(auto_gender=True)))
        self.assertNotIn("gender", keys(_opts(auto_gender=True, mode="original")))

    def test_voice_waits_for_gender_and_changes_with_it(self):
        o = _opts(auto_gender=True)
        self.assertEqual(sorted(quy_trinh_chuan.deps("voice", o)), ["gender", "translate"])
        a = quy_trinh_chuan.signatures(ITEM, _opts())
        b = quy_trinh_chuan.signatures(ITEM, o)
        self.assertEqual(a["translate"], b["translate"])               # dịch không phụ thuộc giới tính
        self.assertNotEqual(a["voice"], b["voice"])
        self.assertNotEqual(a["render"], b["render"])

    def test_changing_the_transcript_drops_the_saved_gender(self):
        with mock.patch.object(quy_trinh_chuan.lib, "clear_cues"), mock.patch.object(quy_trinh_chuan.lib, "clear_translations"), \
             mock.patch.object(quy_trinh_chuan.lib, "clear_voice"), mock.patch.object(quy_trinh_chuan, "record"), \
             mock.patch.object(quy_trinh_chuan.lib, "clear_gender") as clear:
            quy_trinh_chuan.invalidate("a1", "transcript")
            clear.assert_called_once_with("a1")


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DubVoiceByGenderTest(DubEnvCase):
    """Chạy thật tác vụ lồng tiếng (ffmpeg thật, giọng đọc và dịch giả): giọng đọc đổi theo giới tính nghe được."""
    CUES = [[0.0, 2.0, "こんにちは"], [2.5, 2.0, "さようなら"]]

    def _voice_used(self, sound, form_gender="Female", auto=True, voices_by=None):
        used = []
        inner = long_tieng._tts_all

        async def spy(items, voice, job, on_progress, rate=0, nhan_dong=None):
            used.append(voice)
            return await inner(items, voice, job, on_progress, rate, nhan_dong)

        async def voices():
            return [{"ShortName": "en-US-JennyNeural", "Locale": "en-US", "Gender": "Female"},
                    {"ShortName": "en-US-GuyNeural", "Locale": "en-US", "Gender": "Male"},
                    {"ShortName": "en-US-AriaNeural", "Locale": "en-US", "Gender": "Female"},
                    {"ShortName": "en-US-DavisNeural", "Locale": "en-US", "Gender": "Male"}]
        opts = WorkflowOptions(langs=["en"], gender=form_gender, auto_gender=auto, voices_by=voices_by)
        with mock.patch.object(long_tieng, "_tts_all", spy), mock.patch.object(long_tieng, "_list_voices", voices),              mock.patch.object(ngt, "_doc_doan", return_value=sound):
            out = quy_trinh.process_now("a1", opts, cues=self.CUES, cues_lang="ja", cues_by="asr")
            job = self.wait_job(out["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        return used[0], out["info"]["gender"]

    def test_male_speaker_gets_a_male_voice_even_if_the_form_says_female(self):
        voice, info = self._voice_used(giong(115), "Female")
        self.assertEqual(voice, "en-US-GuyNeural")
        self.assertEqual((info["detected"], info["used"]), ("Male", "Male"))

    def test_female_speaker_gets_a_female_voice_even_if_the_form_says_male(self):
        voice, info = self._voice_used(giong(220), "Male")
        self.assertEqual(voice, "en-US-JennyNeural")
        self.assertEqual(info["used"], "Female")

    def test_chosen_voice_of_the_detected_gender_is_used(self):
        voice, _ = self._voice_used(giong(115), "Female", voices_by={"Female": {"en": "en-US-AriaNeural"}, "Male": {"en": "en-US-DavisNeural"}})
        self.assertEqual(voice, "en-US-DavisNeural")

    def test_no_speech_falls_back_to_the_form_gender(self):
        voice, info = self._voice_used(np.zeros(16000 * 3, dtype=np.float32), "Male")
        self.assertEqual(voice, "en-US-GuyNeural")
        self.assertIsNone(info["detected"])

    def test_off_never_listens(self):
        with mock.patch.object(ngt, "_doc_doan", side_effect=AssertionError("không được nghe")):
            used = []
            opts = WorkflowOptions(langs=["en"], gender="Female")
            out = quy_trinh.process_now("a1", opts, cues=self.CUES, cues_lang="ja", cues_by="asr")
            self.assertIsNone(out["info"]["gender"])
            self.assertEqual(self.wait_job(out["id"])["status"], "done")
            self.assertEqual(used, [])

    def test_result_is_saved_next_to_the_video_and_reused(self):
        self._voice_used(giong(115), "Female")
        saved = lib.get_item("a1")["gender_detect"]
        self.assertEqual(saved["gender"], "Male")
        with mock.patch.object(ngt, "_doc_doan", side_effect=AssertionError("phải dùng kết quả đã lưu")):
            opts = WorkflowOptions(langs=["en"], gender="Female", auto_gender=True)
            out = quy_trinh.process_now("a1", opts, cues=self.CUES, cues_lang="ja", cues_by="asr")
            self.assertTrue(out["info"]["gender"]["cached"])
            self.wait_job(out["id"])


if __name__ == "__main__":
    unittest.main()
