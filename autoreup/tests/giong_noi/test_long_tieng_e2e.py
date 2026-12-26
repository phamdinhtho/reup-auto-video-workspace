"""Chạy thật một tác vụ lồng tiếng (ffmpeg thật, giọng đọc và dịch giả) trên một mục Kho tạm: kiểm tra cả chuỗi gói 1, 2
và bộ nhớ đệm (lời dịch, bản tiếng) hoạt động cùng nhau, và lần chạy thứ hai không đọc/dịch lại."""

from pathlib import Path
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditRegion, EditSource
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng
from backend.shared.tac_vu import co_so_tac_vu
from backend.kho_video.services import kho as lib

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase


def _hai_luot(**kw) -> AutoEdit:
    """Chỉnh sửa tự động vẫn đi đường HAI LƯỢT (dựng `dub.mp4` rồi chỉnh sửa): một vùng tái tạo (`inpaint`) làm bước OpenCV riêng nên không gộp được. Từ 14/11/2026 đổi khung
    đơn thuần đã gộp một lần mã hoá (không có `dub.mp4` riêng để lưu và dùng lại), nên các test về bộ nhớ đệm của bản dựng dùng cấu hình này."""
    return AutoEdit(regions=[EditRegion(x=0.7, y=0.0, w=0.3, h=0.2, mode="inpaint")], **kw)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DubEndToEndTest(DubEnvCase):
    def _run(self, **kw) -> dict:
        kw.setdefault("keep_original", False)
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], render=True, name="thu", duration=6, **kw)
        return self.wait_job(long_tieng.create_dub_job(req))

    def test_full_run_then_rerun_reuses_translation_and_voice(self):
        job = self._run(auto_edit=AutoEdit(format="reels"))
        self.assertEqual(job["status"], "done", job.get("error"))
        res = job["result"]
        self.assertTrue(res["has_video"])
        self.assertTrue(res["has_edited"])
        self.assertIsNotNone(res["qc"])
        self.assertGreater(res["qc"]["max_volume"], -50)
        edited = Path(job["files"]["video-edited"][0])
        info = co_so_tac_vu._do_file(str(edited))
        self.assertEqual((info["width"], info["height"]), (720, 1280))      # đổi khung 9:16 thật (khung 720 vì video mẫu nhỏ, `bien_tap.khung_xuat`)
        self.assertEqual(self.tts_calls, [2])
        self.assertEqual(self.translate_calls, [2])
        # kết quả ghi trình dịch thật sự đã dùng (bản giả của test báo "api")
        self.assertEqual([(t["code"], t["by"], t["fallback"]) for t in res["translate"]], [("vi", "AI (API key)", False)])
        # bản dịch và bản tiếng đã lưu cạnh video
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.mp3").is_file())
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.m4a").is_file())

        # chạy lại với tuỳ chọn dựng khác: không dịch và không đọc giọng lại
        again = self._run(auto_edit=AutoEdit(format="square"), burn_subs=False)
        self.assertEqual(again["status"], "done", again.get("error"))
        self.assertEqual(self.tts_calls, [2], "không được đọc giọng lại")
        self.assertEqual(self.translate_calls, [2], "không được dịch lại")
        self.assertEqual([t["by"] for t in again["result"]["translate"]], ["AI (API key) (bản đã lưu)"])   # 28/11/2026: nhớ AI đã dịch
        info2 = co_so_tac_vu._do_file(str(Path(again["files"]["video-edited"][0])))
        self.assertEqual((info2["width"], info2["height"]), (720, 720))

    def test_changing_the_voice_rate_rereads_but_does_not_retranslate(self):
        self.assertEqual(self._run()["status"], "done")
        self.assertEqual(self.tts_calls, [2])
        job = self._run(rate=10)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [2, 2])
        self.assertEqual(self.translate_calls, [2])


    def _run_with_music(self, music_file: Path, **kw) -> dict:
        """Chạy với nhạc nền là một file bất kỳ (mã tải lên giả, trỏ thẳng tới `music_file`)."""
        real = long_tieng._giai_nguon

        def giai_nguon(src):
            if src is not None and src.kind == "upload" and src.ref == "nhac":
                return str(music_file), ".mp3", None
            return real(src)
        with mock.patch.object(long_tieng, "_giai_nguon", giai_nguon):
            return self._run(music=EditSource(kind="upload", ref="nhac"), music_volume=0.3, **kw)

    def _make_music(self, name: str, freq: int) -> Path:
        from tests.ho_tro.moi_truong_long_tieng import ff
        path = self.base / name
        ff("-f", "lavfi", "-i", f"sine=frequency={freq}:duration=3", "-c:a", "libmp3lame", str(path))
        return path

    def test_voice_is_reused_even_with_background_music(self):
        nhac = self._make_music("nhac.mp3", 330)
        first = self._run_with_music(nhac)
        self.assertEqual(first["status"], "done", first.get("error"))
        self.assertEqual(self.tts_calls, [2])
        again = self._run_with_music(nhac, burn_subs=False)         # chỉ đổi tuỳ chọn dựng
        self.assertEqual(again["status"], "done", again.get("error"))
        self.assertEqual(self.tts_calls, [2], "có nhạc nền nhưng không được đọc giọng lại")
        self.assertFalse([w for w in again["result"].get("warnings", []) if "đọc giọng lại" in w])

    def test_other_music_remixes_but_does_not_reread_the_lines(self):
        self.assertEqual(self._run_with_music(self._make_music("a.mp3", 330))["status"], "done")
        job = self._run_with_music(self._make_music("b.mp3", 550))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [2], "đổi nhạc chỉ phải trộn lại, các dòng đã đọc được dùng lại")
        self.assertTrue(any("làm lại bản tiếng vì nhạc nền" in w for w in job["result"]["warnings"]), job["result"]["warnings"])

    def test_rate_change_says_which_input_changed(self):
        self._run()
        job = self._run(rate=10)
        self.assertEqual(self.tts_calls, [2, 2])            # tốc độ đổi thì tiếng từng dòng đổi: đọc lại
        self.assertTrue(any("làm lại bản tiếng vì tốc độ đọc" in w for w in job["result"]["warnings"]), job["result"]["warnings"])

    def test_changing_mix_volume_reuses_every_read_line(self):
        self.assertEqual(self._run(orig_volume=0.0)["status"], "done")
        job = self._run(orig_volume=0.3)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [2])
        self.assertTrue((self.root / "Bilibili/K/v.voice/lines").is_dir())

    def test_only_the_changed_line_is_read_again(self):
        self.assertEqual(self._run()["status"], "done")
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "谢谢"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=True, name="thu", duration=6)
        job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.tts_calls, [2, 1], "dòng đầu giữ nguyên nên dùng lại, chỉ dòng mới được đọc")

    def _spy_encodes(self):
        """Ghi lại các lệnh ffmpeg dựng `dub.mp4` (bước Dựng video) và `out.mp4` (chỉnh sửa tự động) của các tác vụ trong khối with."""
        real = long_tieng._chay_tien_trinh
        seen: list = []

        def spy(job, cmd, *a, **kw):
            seen.append(Path(str(cmd[-1])).name)
            return real(job, cmd, *a, **kw)
        return mock.patch.object(long_tieng, "_chay_tien_trinh", spy), seen

    def test_unchanged_render_is_reused_and_only_the_new_edit_is_made(self):
        patch, seen = self._spy_encodes()
        with patch:
            self.assertEqual(self._run(auto_edit=_hai_luot(format="reels"))["status"], "done")
            self.assertEqual(seen.count("dub.mp4"), 1)
            before = len(seen)
            job = self._run(auto_edit=_hai_luot(format="square"))          # chỉ đổi bước chỉnh sửa tự động
            self.assertEqual(job["status"], "done", job.get("error"))
            self.assertEqual(seen[before:].count("dub.mp4"), 0, "video đã dựng phải được dùng lại")
            self.assertIn("video-edited", job["files"])
            info = co_so_tac_vu._do_file(str(Path(job["files"]["video-edited"][0])))
            self.assertEqual((info["width"], info["height"]), (720, 720))
            before = len(seen)
            job = self._run(auto_edit=_hai_luot(format="square"))          # y hệt lần trước: không mã hoá gì cả
            self.assertEqual(job["status"], "done", job.get("error"))
            self.assertEqual([n for n in seen[before:] if n in ("dub.mp4", "out.mp4")], [], "cả video dựng lẫn bản chỉnh sửa đều dùng lại")
            self.assertTrue(job["result"]["has_edited"])
            self.assertEqual(co_so_tac_vu._do_file(str(Path(job["files"]["video-edited"][0])))["width"], 720)

    def test_hai_luong_tieng_khong_dung_shortest(self):
        """Lồng tiếng + giữ tiếng gốc (2 luồng tiếng): ffmpeg 9 kẹt hàng đợi của -shortest ở giây ~10 và phình bộ nhớ tới hết RAM (phim 3 giờ,
        20/12/2026), nên lệnh dựng cắt bằng -t <độ dài hình>; một luồng tiếng vẫn dùng -shortest."""
        real = long_tieng._chay_tien_trinh
        lenh: list = []

        def spy(job, cmd, *a, **kw):
            if Path(str(cmd[-1])).name == "dub.mp4":
                lenh.append(list(cmd))
            return real(job, cmd, *a, **kw)
        with mock.patch.object(long_tieng, "_chay_tien_trinh", spy):
            job = self._run(keep_original=True, burn_subs=False)
            self.assertEqual(job["status"], "done", job.get("error"))
            hai = lenh[-1]
            self.assertEqual(hai.count("-map"), 3, hai)                  # hình + tiếng Việt + tiếng gốc
            self.assertNotIn("-shortest", hai)
            self.assertIn("-t", hai)
            info = co_so_tac_vu._do_file(str(Path(job["files"]["video"][0])))
            self.assertLess(info["duration"], 6.5)                       # không dài hơn hình (video mẫu 6 giây)
            job = self._run(burn_subs=False)                             # chỉ tiếng Việt
            self.assertEqual(job["status"], "done", job.get("error"))
            self.assertIn("-shortest", lenh[-1])

    def test_changing_a_render_option_rebuilds_the_video(self):
        patch, seen = self._spy_encodes()
        with patch:
            self.assertEqual(self._run(burn_subs=False)["status"], "done")
            self.assertEqual(seen.count("dub.mp4"), 1)
            job = self._run(burn_subs=True)                               # in phụ đề lên hình: hình khác nên phải dựng lại
            self.assertEqual(job["status"], "done", job.get("error"))
            self.assertEqual(seen.count("dub.mp4"), 2)
            self.assertEqual(self.tts_calls, [2], "giọng vẫn được dùng lại")

    def test_rerunning_from_render_clears_the_saved_video(self):
        from backend.dung_video.services import quy_trinh_chuan
        self.assertEqual(self._run(auto_edit=_hai_luot(format="reels"))["status"], "done")
        self.assertIsNotNone(lib.get_render("a1", "dub"))
        self.assertIsNotNone(lib.get_render("a1", "edit"))
        quy_trinh_chuan.invalidate("a1", "edit")                           # chỉ làm lại chỉnh sửa
        self.assertIsNotNone(lib.get_render("a1", "dub"))
        self.assertIsNone(lib.get_render("a1", "edit"))
        quy_trinh_chuan.invalidate("a1", "render")
        self.assertIsNone(lib.get_render("a1", "dub"))

    def _run_long_with_series(self, series_result: dict) -> tuple:
        """40 dòng (hơn một lô) với ChatGPT web 'đang dùng': bộ dịch dài được thay bằng bản giả trả `series_result`."""
        seen: dict = {}

        def fake_series(texts, target, genre=None, note=None, check=None, progress=None, video=None, nho=None, on_stable=None):
            seen.update(n=len(texts), target=target)
            check()
            progress("đang dịch nháp", 0.5)
            return {"texts": ["VI " + t for t in texts], "failed": [], "degraded": 0, "error": None, "polish": None, **series_result}
        cues = [[i * 0.1, 0.1, f"句{i}"] for i in range(40)]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False,
                     name="thu", duration=6)
        with mock.patch.object(long_tieng, "current_engine", return_value="chatgpt"), \
                mock.patch.object(long_tieng, "translate_series", fake_series):
            job = self.wait_job(long_tieng.create_dub_job(req))
        return job, seen

    def test_long_dialogue_with_chatgpt_goes_through_the_series_translator(self):
        job, seen = self._run_long_with_series({"polish": {"chunks": 1, "failed": 0, "changed": 3, "terms": 2, "stopped": False}})
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((seen["n"], seen["target"]), (40, "vi"))
        self.assertEqual(self.translate_calls, [])                              # không đi đường dịch từng lô cũ
        self.assertEqual(self.tts_calls, [40])
        by = job["result"]["translate"][0]
        self.assertTrue(by["by"].startswith("ChatGPT") and "rà lại" in by["by"], by)
        self.assertFalse(by["fallback"])
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())          # đủ tin cậy nên lưu cạnh video

    def test_long_dialogue_with_deepseek_goes_through_the_series_translator_without_polish(self):
        # 16/11/2026: đường dịch từng lô đẩy CẢ lô 500 dòng sang Google khi DeepSeek trả cụt; đường dịch dài chia đôi lô lỗi. Không rà lại để khỏi gửi gấp đôi số tin.
        seen: dict = {}

        def fake_series(texts, target, genre=None, note=None, check=None, progress=None, video=None, nho=None, on_stable=None, ra_soat=True):
            seen.update(n=len(texts), ra_soat=ra_soat)
            return {"texts": ["VI " + t for t in texts], "failed": [], "degraded": 0, "error": None, "polish": None}
        cues = [[i * 0.1, 0.1, f"句{i}"] for i in range(40)]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=6)
        with mock.patch.object(long_tieng, "current_engine", return_value="webchat"), mock.patch.object(long_tieng, "translate_series", fake_series):
            job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(seen, {"n": 40, "ra_soat": False})
        self.assertEqual(self.translate_calls, [])                              # không đi đường dịch từng lô cũ
        self.assertEqual(lib.list_translations("a1")["vi"], ["VI 句" + str(i) for i in range(40)])

    def test_series_with_untranslatable_lines_stops_the_translate_step(self):
        # Chỉ dịch bằng AI (16/11/2026, đã gỡ Google Translate): còn dòng AI không dịch được thì bước Dịch báo lỗi, KHÔNG đọc chữ gốc bằng giọng Việt
        job, _ = self._run_long_with_series({"failed": [0, 1], "degraded": 5, "error": "lỗi giả"})
        self.assertEqual(job["status"], "error")
        self.assertIn("AI dịch lỗi (lỗi giả), còn 2/40 dòng chưa dịch được", job["error"])
        self.assertEqual(self.tts_calls, [])                                     # không đọc gì
        self.assertFalse((self.root / "Bilibili/K/v.tr.json").exists())

    def test_series_with_lines_done_by_the_api_key_warns_and_saves(self):
        job, _ = self._run_long_with_series({"degraded": 5, "error": "lỗi giả"})
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(job["result"]["translate"][0]["fallback"])
        self.assertTrue(any("lỗi giả" in w and "5 dòng" in w and "API key" in w for w in job["result"].get("warnings", [])), job["result"].get("warnings"))
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())

    def test_batch_path_with_untranslated_lines_stops_the_translate_step(self):
        def dich(batch, target, genre=None, note=None, report=None, **kw):
            if report is not None:
                report.update(engine="api", error="hết hạn mức")
            return [{"text": b, "src": None, "error": True} if i == 1 else {"text": "VI " + b, "src": "zh"} for i, b in enumerate(batch)]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 1.0, "你好"], [1.5, 1.0, "再见"], [3.0, 1.0, ""]], src_lang="zh",
                     langs=["vi"], keep_original=False, name="thu", duration=6)
        with mock.patch.object(long_tieng, "current_engine", return_value="api"), mock.patch.object(long_tieng, "translate_texts", dich):
            job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "error")
        self.assertIn("AI dịch lỗi (hết hạn mức), còn 1/3 dòng chưa dịch được", job["error"])    # dòng rỗng không tính là lỗi
        self.assertEqual(self.tts_calls, [])

    def _chay_dai(self, fake_series) -> dict:
        cues = [[i * 0.1, 0.1, f"句{i}"] for i in range(40)]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=6)
        with mock.patch.object(long_tieng, "current_engine", return_value="chatgpt"), mock.patch.object(long_tieng, "translate_series", fake_series):
            return self.wait_job(long_tieng.create_dub_job(req))

    @mock.patch.object(long_tieng, "TRANSLATE_BATCH", 30)                              # cỡ lô thật là 500 (14/11/2026); test này tính theo 30 dòng
    def test_batch_translation_with_another_engine_keeps_finished_batches_and_resumes(self):
        """Nhánh dịch từng lô 30 dòng (không phải ChatGPT): lô nào dịch tốt xong là lưu ngay; lần chạy sau chỉ dịch các lô chưa xong; dịch đủ thì dọn."""
        cues = [[i * 0.1, 0.1, f"句{i}"] for i in range(70)]                       # 3 lô: 30 + 30 + 10
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=8)
        goi: list = []
        con_chet = {"lan_dau": True}

        def dich(batch, target, genre=None, note=None, report=None, **kw):
            goi.append(batch[0])
            if batch[0] == "句30" and con_chet["lan_dau"]:                         # lần đầu lô 2 chết (giả lập bị cắt ngang), các lô khác tốt
                con_chet["lan_dau"] = False
                raise RuntimeError("bị cắt ngang")
            return [{"text": "VI " + t, "src": "zh"} for t in batch]
        with mock.patch.object(long_tieng, "current_engine", return_value="google"), mock.patch.object(long_tieng, "translate_texts", dich):
            job1 = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job1["status"], "error")
        tr = self.root / "Bilibili/K/v.voice/ck/dich_vi.json"
        luu = __import__("json").loads(tr.read_text(encoding="utf-8"))["don_vi"]
        self.assertIn("0", luu)                                                      # lô 1 và 3 đã xong thì còn đó, dù lô 2 chết
        self.assertNotIn("1", luu)
        goi.clear()
        with mock.patch.object(long_tieng, "current_engine", return_value="google"), mock.patch.object(long_tieng, "translate_texts", dich):
            job2 = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job2["status"], "done", job2.get("error"))
        self.assertEqual(goi, ["句30"])                                              # chỉ dịch lại đúng lô 2
        self.assertFalse(tr.exists())                                                # dịch đủ và đã lưu bản dịch xong: bản dở được dọn
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())

    def test_translation_is_saved_as_it_goes_so_a_killed_run_is_not_lost(self):
        """Người dùng: "làm đến đâu lưu đến đó": bộ dịch dài nhận chỗ lưu (`nho`); chạy bị cắt ngang thì phần đã dịch còn ở Kho, chạy lại dịch tiếp, dịch xong
        thì bản dở được dọn và bản dịch đủ được lưu."""
        tr_file = self.root / "Bilibili/K/v.tr.json"

        def bi_cat(texts, target, genre=None, note=None, check=None, progress=None, video=None, nho=None, on_stable=None):
            self.assertIsNone(nho["doc"]())                                       # lần đầu chưa có gì
            nho["ghi"](["VI " + t for t in texts[:30]], None)                       # xong một lô thì lưu
            raise RuntimeError("bị cắt ngang")
        self.assertEqual(self._chay_dai(bi_cat)["status"], "error")
        data = __import__("json").loads(tr_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data["partial"]["vi"]["drafts"]), 30)                  # còn nguyên sau khi lần chạy chết
        self.assertNotIn("vi", data.get("langs", {}))                               # nhưng chưa phải bản dịch xong

        thay = {}

        def chay_lai(texts, target, genre=None, note=None, check=None, progress=None, video=None, nho=None, on_stable=None):
            thay["da_co"] = nho["doc"]()
            return {"texts": ["VI " + t for t in texts], "failed": [], "degraded": 0, "error": None, "polish": None}
        self.assertEqual(self._chay_dai(chay_lai)["status"], "done")
        self.assertEqual(len(thay["da_co"]["drafts"]), 30)                          # lần sau nhận lại phần đã dịch
        data = __import__("json").loads(tr_file.read_text(encoding="utf-8"))
        self.assertEqual(len(data["langs"]["vi"]["texts"]), 40)                     # dịch xong: lưu bản đủ
        self.assertNotIn("partial", data)                                           # và bản dở được dọn

    def test_too_many_cues_is_an_explicit_error_not_a_silent_cut(self):
        cues = [[float(i), 0.5, "你好"] for i in range(long_tieng.DUB_MAX_CUES + 1)]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], keep_original=False,
                     render=False, name="dai", duration=6)
        job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "error")
        self.assertIn(str(long_tieng.DUB_MAX_CUES), job["error"])
        self.assertEqual(self.tts_calls, [], "không được đọc một phần rồi bỏ phần còn lại")


if __name__ == "__main__":
    unittest.main()
