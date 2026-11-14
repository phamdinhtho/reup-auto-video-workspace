"""B2 của docs/memory/toi-uu-quy-trinh.md: đọc giọng SỚM các dòng dịch đã ổn định, trong lúc phần còn lại còn đang dịch (`long_tieng._DocSom`).
Bộ đọc là luồng nền dùng bộ nhớ đệm từng dòng; lượt đọc chính sau khi dịch xong chỉ đọc phần còn thiếu."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase


class DocSomDonViTest(unittest.TestCase):
    """Bộ đọc riêng lẻ, với hàm đọc giả (không ffmpeg)."""

    def _chay(self, job, fake, giong=10):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(long_tieng, "_tts_co_nho", fake)
        p.start()
        self.addCleanup(p.stop)
        return long_tieng._DocSom("a1", job, ["v"] * giong, 0, Path(tmp.name) / "som")

    @staticmethod
    def _cho(dieu_kien, giay=10.0) -> bool:
        han = time.time() + giay
        while time.time() < han:
            if dieu_kien():
                return True
            time.sleep(0.02)
        return False

    def test_each_line_is_read_once_even_when_reported_twice(self):
        da_doc: list = []

        async def doc(lib_item, items, giong, job, on_progress, rate=0):
            da_doc.extend(int(p.stem) for _, p in items)
            return [str(p) for _, p in items]
        som = self._chay({"status": "running"}, doc)
        som.them(0, ["a", "b", "c", "d"])
        som.them(2, ["c", "d", "e", "♪"])           # 2 và 3 báo trùng; dòng chỉ có ♪ không có gì để đọc
        som.them(8, ["x", "y", "z"])                # chỉ số 10 nằm ngoài danh sách: bỏ
        self.assertTrue(self._cho(lambda: len(da_doc) >= 7), da_doc)
        n = som.ket_thuc()
        self.assertEqual(sorted(da_doc), [0, 1, 2, 3, 4, 8, 9])
        self.assertEqual(n, 7)

    def test_stops_when_the_job_is_no_longer_running_and_ignores_later_lines(self):
        da_doc: list = []

        async def doc(lib_item, items, giong, job, on_progress, rate=0):
            da_doc.extend(int(p.stem) for _, p in items)
            return [str(p) for _, p in items]
        job = {"status": "running"}
        som = self._chay(job, doc)
        som.them(0, ["a", "b"])
        self.assertTrue(self._cho(lambda: len(da_doc) >= 2))
        job["status"] = "error"                      # tác vụ hỏng giữa chừng: không còn ai báo cho luồng nền, nó phải tự dừng
        self.assertTrue(self._cho(lambda: not som._luong.is_alive()), "luồng đọc sớm phải dừng khi tác vụ không còn chạy")
        som.them(2, ["c", "d"])
        som.ket_thuc()
        self.assertEqual(sorted(da_doc), [0, 1])

    def test_a_cancelled_job_stops_the_reader(self):
        async def doc(lib_item, items, giong, job, on_progress, rate=0):
            return [str(p) for _, p in items]
        job = {"status": "running"}
        som = self._chay(job, doc)
        job["cancel"] = True
        self.assertTrue(self._cho(lambda: not som._luong.is_alive()))
        som.ket_thuc()

    def test_a_reading_error_stops_the_reader_quietly(self):
        async def hong(lib_item, items, giong, job, on_progress, rate=0):
            raise RuntimeError("giọng đọc lỗi")
        som = self._chay({"status": "running"}, hong)
        som.them(0, ["a", "b"])
        self.assertTrue(self._cho(lambda: not som._luong.is_alive()), "lỗi đọc chỉ làm bộ đọc dừng, không lan ra ngoài")
        self.assertEqual(som.ket_thuc(), 0)          # không ném lỗi

    def test_ket_thuc_removes_the_temp_folder(self):
        async def doc(lib_item, items, giong, job, on_progress, rate=0):
            for _, p in items:
                Path(p).write_bytes(b"x")
            return [str(p) for _, p in items]
        som = self._chay({"status": "running"}, doc)
        som.them(0, ["a"])
        self.assertTrue(self._cho(lambda: som.so_dong_doc >= 1))
        som.ket_thuc()
        self.assertFalse(som.thu_muc.exists())


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DocSomE2ETest(DubEnvCase):
    """Tác vụ lồng tiếng thật (ffmpeg thật, giọng và dịch giả)."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(long_tieng, "TRANSLATE_BATCH", 30)     # cỡ lô thật là 500 (14/11/2026); các test này tính theo lô 30 dòng ("句30" mở đầu lô 2)
        p.start()
        self.addCleanup(p.stop)

    def _yeu_cau(self, n=40, **kw) -> DubJob:
        cues = [[i * 0.1, 0.1, f"句{i}"] for i in range(n)]
        return DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=8, **kw)

    def test_series_translation_reads_stable_lines_while_the_rest_is_still_translating(self):
        thay: dict = {}

        def fake_series(texts, target, genre=None, note=None, check=None, progress=None, video=None, nho=None, on_stable=None):
            vi = ["VI " + t for t in texts]
            on_stable(0, vi[:20])                                          # 20 dòng đầu ổn định, 20 dòng sau "chưa dịch xong"
            thay["doc_trong_luc_dich"] = self.wait_until(lambda: bool(self.tts_calls), timeout=20)
            thay["so_dong_luc_do"] = sum(self.tts_calls)
            return {"texts": vi, "failed": [], "degraded": 0, "error": None, "polish": None}
        with mock.patch.object(long_tieng, "current_engine", return_value="chatgpt"), mock.patch.object(long_tieng, "translate_series", fake_series):
            job = self.wait_job(long_tieng.create_dub_job(self._yeu_cau()))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(thay["doc_trong_luc_dich"], "phải có dòng được đọc TRONG LÚC bộ dịch còn đang chạy")
        self.assertLessEqual(thay["so_dong_luc_do"], 20)
        self.assertEqual(sum(self.tts_calls), 40, f"mỗi dòng đọc đúng MỘT lần (không đọc trùng): {self.tts_calls}")
        self.assertGreaterEqual(len(self.tts_calls), 2, "một lượt sớm rồi một lượt chính")
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.mp3").is_file())
        self.assertTrue(job["result"]["translate"][0]["by"])
        gd = [p["text"] for b in job["steps"] if b["key"] == "lang:vi" for p in b.get("phases", [])]
        self.assertTrue(any("đã đọc sớm" in t for t in gd), gd)

    def test_batch_translation_reads_clean_batches_while_another_is_still_translating(self):
        thay: dict = {}

        def dich(batch, target, genre=None, note=None, report=None, **kw):
            if batch[0] == "句30":                                          # lô 2 chờ tới khi đã có dòng được đọc sớm (các lô khác dịch ngay, chạy song song)
                thay["doc_trong_luc_dich"] = self.wait_until(lambda: bool(self.tts_calls), timeout=20)
            if report is not None:
                report["engine"] = "google"
            return [{"text": "VI " + t, "src": "zh"} for t in batch]
        with mock.patch.object(long_tieng, "current_engine", return_value="google"), mock.patch.object(long_tieng, "translate_texts", dich):
            job = self.wait_job(long_tieng.create_dub_job(self._yeu_cau(70)))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(thay["doc_trong_luc_dich"])
        self.assertEqual(sum(self.tts_calls), 70, f"mỗi dòng đọc đúng một lần: {self.tts_calls}")

    def test_a_batch_that_fell_back_is_left_to_the_main_pass_and_still_read_once(self):
        def dich(batch, target, genre=None, note=None, report=None, **kw):
            if report is not None:
                report["engine"] = "google"
                report["fallback"] = batch[0] == "句30"                    # lô 2 rơi về trình dịch dự phòng
            return [{"text": "VI " + t, "src": "zh"} for t in batch]
        with mock.patch.object(long_tieng, "current_engine", return_value="google"), mock.patch.object(long_tieng, "translate_texts", dich):
            job = self.wait_job(long_tieng.create_dub_job(self._yeu_cau(70)))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(sum(self.tts_calls), 70)

    def test_switch_off_reads_everything_in_one_pass_after_translating(self):
        def fake_series(texts, target, genre=None, note=None, check=None, progress=None, video=None, nho=None, on_stable=None):
            assert on_stable is None, "tắt công tắc thì không được truyền bộ đọc sớm"
            return {"texts": ["VI " + t for t in texts], "failed": [], "degraded": 0, "error": None, "polish": None}
        with mock.patch.object(long_tieng, "DOC_SOM", False), mock.patch.object(long_tieng, "current_engine", return_value="chatgpt"), \
                mock.patch.object(long_tieng, "translate_series", fake_series):
            job = self.wait_job(long_tieng.create_dub_job(self._yeu_cau()))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [40])

    def test_a_rerun_with_the_translation_saved_does_not_start_an_early_reader(self):
        with mock.patch.object(long_tieng, "current_engine", return_value="google"):
            self.assertEqual(self.wait_job(long_tieng.create_dub_job(self._yeu_cau(10)))["status"], "done")
            n_luong = sum(1 for t in __import__("threading").enumerate() if t.name == "clipnest-doc-som")
            self.assertEqual(n_luong, 0, "luồng đọc sớm phải được dọn sau khi dịch xong")
            before = list(self.tts_calls)
            job = self.wait_job(long_tieng.create_dub_job(self._yeu_cau(10, rate=0)))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, before, "giọng và bản dịch đã lưu: không đọc lại gì")

    def test_a_failing_translation_does_not_leave_the_reader_running(self):
        def dich(batch, target, genre=None, note=None, report=None, **kw):
            if batch[0] == "句30":
                time.sleep(0.3)
                raise RuntimeError("bộ dịch chết")
            return [{"text": "VI " + t, "src": "zh"} for t in batch]
        with mock.patch.object(long_tieng, "current_engine", return_value="google"), mock.patch.object(long_tieng, "translate_texts", dich):
            job = self.wait_job(long_tieng.create_dub_job(self._yeu_cau(70)))
        self.assertEqual(job["status"], "error")
        self.assertTrue(self.wait_until(lambda: not any(t.name == "clipnest-doc-som" and t.is_alive() for t in __import__("threading").enumerate()), timeout=15),
                        "luồng đọc sớm phải dừng khi tác vụ lỗi")


if __name__ == "__main__":
    unittest.main()
