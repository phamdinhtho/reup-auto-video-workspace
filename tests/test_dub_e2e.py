"""Chạy thật một tác vụ lồng tiếng (ffmpeg thật, giọng đọc và dịch giả) trên một mục Kho tạm: kiểm tra cả chuỗi gói 1, 2
và bộ nhớ đệm (lời dịch, bản tiếng) hoạt động cùng nhau, và lần chạy thứ hai không đọc/dịch lại."""

from pathlib import Path
import unittest

from backend.schemas import AutoEdit, DubJob, EditSource
from backend.services import dub, jobs

from tests.dub_env import HAVE_FFMPEG, DubEnvCase


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DubEndToEndTest(DubEnvCase):
    def _run(self, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=True, name="thu", duration=6, **kw)
        return self.wait_job(dub.create_dub_job(req))

    def test_full_run_then_rerun_reuses_translation_and_voice(self):
        job = self._run(auto_edit=AutoEdit(format="reels"))
        self.assertEqual(job["status"], "done", job.get("error"))
        res = job["result"]
        self.assertTrue(res["has_video"])
        self.assertTrue(res["has_edited"])
        self.assertIsNotNone(res["qc"])
        self.assertGreater(res["qc"]["max_volume"], -50)
        edited = Path(job["files"]["video-edited"][0])
        info = jobs._probe(str(edited))
        self.assertEqual((info["width"], info["height"]), (1080, 1920))     # đổi khung 9:16 thật
        self.assertEqual(self.tts_calls, [2])
        self.assertEqual(self.translate_calls, [2])
        # kết quả ghi trình dịch thật sự đã dùng (bản giả của test báo "google")
        self.assertEqual([(t["code"], t["by"], t["fallback"]) for t in res["translate"]], [("vi", "Google Translate", False)])
        # bản dịch và bản tiếng đã lưu cạnh video
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.mp3").is_file())
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.m4a").is_file())

        # chạy lại với tuỳ chọn dựng khác: không dịch và không đọc giọng lại
        again = self._run(auto_edit=AutoEdit(format="square"), burn_subs=False)
        self.assertEqual(again["status"], "done", again.get("error"))
        self.assertEqual(self.tts_calls, [2], "không được đọc giọng lại")
        self.assertEqual(self.translate_calls, [2], "không được dịch lại")
        self.assertEqual([t["by"] for t in again["result"]["translate"]], ["bản dịch đã nhớ"])
        info2 = jobs._probe(str(Path(again["files"]["video-edited"][0])))
        self.assertEqual((info2["width"], info2["height"]), (1080, 1080))

    def test_changing_the_voice_rate_rereads_but_does_not_retranslate(self):
        self.assertEqual(self._run()["status"], "done")
        self.assertEqual(self.tts_calls, [2])
        job = self._run(rate=10)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [2, 2])
        self.assertEqual(self.translate_calls, [2])


    def test_too_many_cues_is_an_explicit_error_not_a_silent_cut(self):
        cues = [[float(i), 0.5, "你好"] for i in range(dub.DUB_MAX_CUES + 1)]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False,
                     render=False, name="dai", duration=6)
        job = self.wait_job(dub.create_dub_job(req))
        self.assertEqual(job["status"], "error")
        self.assertIn(str(dub.DUB_MAX_CUES), job["error"])
        self.assertEqual(self.tts_calls, [], "không được đọc một phần rồi bỏ phần còn lại")


if __name__ == "__main__":
    unittest.main()
