"""Chạy thật một tác vụ lồng tiếng (ffmpeg thật, giọng đọc và dịch giả) trên một mục Kho tạm: kiểm tra cả chuỗi gói 1, 2
và bộ nhớ đệm (lời dịch, bản tiếng) hoạt động cùng nhau, và lần chạy thứ hai không đọc/dịch lại."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from backend.schemas import AutoEdit, DubJob, EditSource
from backend.services import dub, jobs
from backend.services import library as lib

FFMPEG = shutil.which("ffmpeg")


def _ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], check=True, capture_output=True)


@unittest.skipUnless(FFMPEG and shutil.which("ffprobe"), "cần ffmpeg và ffprobe")
class DubEndToEndTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        _ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=6", "-f", "lavfi", "-i", "sine=frequency=220:duration=6",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(self.root / "Bilibili/K/v.mp4"))
        self.tts_calls: list = []
        self.translate_calls: list = []

        async def fake_voices():
            return [{"ShortName": "vi-VN-HoaiMyNeural", "Locale": "vi-VN", "Gender": "Female"}]

        async def fake_tts(items, voice, job, on_progress, rate=0):
            self.tts_calls.append(len(items))
            out = []
            for _text, path in items:
                _ff("-f", "lavfi", "-i", "sine=frequency=440:duration=1.2", "-ac", "1", "-ar", "24000", str(path))
                out.append(str(path))
            on_progress(1.0)
            return out

        def fake_translate(batch, target, genre=None, note=None):
            self.translate_calls.append(len(batch))
            return [{"text": "Xin chào " + t, "src": "zh"} for t in batch]

        self._patches = [
            mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
            mock.patch.object(lib, "_index_cache", None), mock.patch.object(jobs, "EDIT_DIR", base / "edit"),
            mock.patch.object(dub, "EDIT_DIR", base / "edit"), mock.patch.object(dub, "_list_voices", fake_voices),
            mock.patch.object(dub, "_tts_all", fake_tts), mock.patch.object(dub, "translate_texts", fake_translate),
        ]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "V", "rel": "Bilibili/K/v.mp4", "ext": "mp4",
                          "duration": 6, "size": 1, "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _run(self, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=True, name="thu", duration=6, **kw)
        jid = dub.create_dub_job(req)
        deadline = time.time() + 180
        while time.time() < deadline:
            job = jobs._edit_jobs[jid]
            if job["status"] in ("done", "error"):
                return job
            time.sleep(0.3)
        self.fail("tác vụ không kết thúc trong 180 giây")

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
        # bản dịch và bản tiếng đã lưu cạnh video
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.mp3").is_file())
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.m4a").is_file())

        # chạy lại với tuỳ chọn dựng khác: không dịch và không đọc giọng lại
        again = self._run(auto_edit=AutoEdit(format="square"), burn_subs=False)
        self.assertEqual(again["status"], "done", again.get("error"))
        self.assertEqual(self.tts_calls, [2], "không được đọc giọng lại")
        self.assertEqual(self.translate_calls, [2], "không được dịch lại")
        info2 = jobs._probe(str(Path(again["files"]["video-edited"][0])))
        self.assertEqual((info2["width"], info2["height"]), (1080, 1080))

    def test_changing_the_voice_rate_rereads_but_does_not_retranslate(self):
        self.assertEqual(self._run()["status"], "done")
        self.assertEqual(self.tts_calls, [2])
        job = self._run(rate=10)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [2, 2])
        self.assertEqual(self.translate_calls, [2])


if __name__ == "__main__":
    unittest.main()
