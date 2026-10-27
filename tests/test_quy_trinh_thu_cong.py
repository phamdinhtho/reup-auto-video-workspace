"""Nút chạy tay ở tab Quy trình dùng chung logic với quy trình theo lịch: lấy lời gốc (/transcript) rồi chạy ngay
(/process) bằng `_build_request`. Chạy thật tác vụ lồng tiếng với ffmpeg thật, giọng đọc và dịch giả."""

from pathlib import Path
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.mo_hinh import WorkflowOptions
from backend.services.he_thong import co_so_tac_vu
from backend.services.kho_video import kho as lib
from backend.services.dung_video import quy_trinh_chuan
from backend.services.tu_dong_hoa import quy_trinh

from tests.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

CUES = [[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]]


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class TranscriptJobTest(DubEnvCase):
    def _run(self, lang=None):
        jid = quy_trinh.start_transcript_job("a1", lang)["id"]
        return self.wait_job(jid)

    def test_saved_cues_are_returned_without_transcribing(self):
        lib.save_cues("a1", "zh", CUES)
        with mock.patch.object(quy_trinh, "_transcribe", side_effect=AssertionError("không được nhận dạng lại")):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(job["result"], {"lang": "zh", "cues": CUES, "by": "saved"})

    def test_transcribes_once_saves_and_reports_the_source(self):
        calls = []

        def fake(job, src, lo, hi, lang):
            calls.append(lang)
            job["percent"] = 50.0
            return "zh", CUES
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=True), mock.patch.object(quy_trinh, "_transcribe", side_effect=fake):
            job = self._run(lang="zh")
            self.assertEqual((job["status"], job["result"]["by"], job["result"]["lang"]), ("done", "asr", "zh"))
            self.assertEqual(calls, ["zh"])                      # ngôn ngữ người dùng chỉ rõ được truyền cho bộ nhận dạng
            again = self._run()                                  # lần sau đọc bản đã lưu
        self.assertEqual(again["result"]["by"], "saved")
        self.assertEqual(calls, ["zh"])

    def test_force_asr_ignores_saved_cues_and_replaces_them(self):
        lib.save_cues("a1", "zh", CUES)
        fresh = [[0.0, 3.0, "こんにちは"]]
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=True), \
             mock.patch.object(quy_trinh, "_transcribe", return_value=("ja", fresh)) as tr:
            jid = quy_trinh.start_transcript_job("a1", None, force_asr=True)["id"]
            job = self.wait_job(jid)
        tr.assert_called_once()
        self.assertEqual(job["result"], {"lang": "ja", "cues": fresh, "by": "asr"})
        self.assertEqual(lib.get_cues("a1"), ("ja", fresh))

    def test_no_subtitles_and_no_ai_login_is_a_clear_error(self):
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=False),              mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": None}):
            job = self._run()
        self.assertEqual(job["status"], "error")
        self.assertIn("Meta AI chưa đăng nhập", job["error"])             # whisper tắt: nói rõ phải đăng nhập Meta AI

    def test_without_whisper_meta_ai_listens_to_the_video(self):
        meta = {"lang": "zh", "cues": [[0.0, 2.0, "你好"]], "by": "meta"}
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=False),              mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": "2026-10-16T15:57:19"}),              mock.patch.object(quy_trinh.phu_de_meta, "run", return_value=meta) as run:
            job = self._run()
        run.assert_called_once()
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["result"]["by"], "meta")

    def test_missing_item_is_404(self):
        with self.assertRaises(HTTPException) as cm:
            quy_trinh.start_transcript_job("khong-co", None)
        self.assertEqual(cm.exception.status_code, 404)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class ProcessNowTest(DubEnvCase):
    OPTS = dict(langs=["vi", "en"], render=True)

    def _process(self, **kw):
        opts = WorkflowOptions(**{**self.OPTS, **kw.pop("opts", {})})
        return quy_trinh.process_now("a1", opts, **{"cues": CUES, "cues_lang": "zh", "cues_by": "asr", **kw})

    def test_uses_the_same_decisions_as_the_scheduled_flow(self):
        out = self._process()
        info = out["info"]
        self.assertEqual(info["det"], {"lang": "zh", "by": "âm thanh"})
        self.assertTrue(info["dropOrig"])                          # tiếng Trung: bỏ tiếng gốc như quy trình theo lịch
        self.assertEqual((info["libId"], info["platform"]), ("a1", "Bilibili"))
        self.assertEqual(info["titleVi"], "Xin chào V")             # tên được dịch bằng cùng hàm _translate_meta
        job = self.wait_job(out["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(job["meta"]["base"], info["base"])         # ngữ cảnh lưu cùng tác vụ để mở lại trang vẫn dựng được
        self.assertEqual([l["code"] for l in job["result"]["langs"]], ["vi", "en"])   # vi đứng đầu khi bỏ tiếng gốc

    def test_records_stages_and_saves_reviewed_cues(self):
        out = self._process(cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "đã sửa"]])
        self.wait_job(out["id"])
        opts = WorkflowOptions(**self.OPTS)
        self.assertTrue(self.wait_until(
            lambda: {d["key"]: d["state"] for d in quy_trinh_chuan.describe(lib.get_item("a1"), opts.model_dump())}.get("qc") == "done"),
            "công đoạn phải được ghi nhận sau khi tác vụ xong")
        states = {d["key"]: d["state"] for d in quy_trinh_chuan.describe(lib.get_item("a1"), opts.model_dump())}
        self.assertEqual([states[k] for k in ("transcript", "translate", "voice", "render", "qc")], ["done"] * 5)
        self.assertEqual(lib.get_cues("a1"), ("zh", [[0.0, 2.0, "你好"], [2.5, 2.0, "đã sửa"]]))   # lời đã duyệt được giữ

    def test_subtitle_cues_are_not_saved_over_the_source(self):
        out = self._process(cues_by="subtitles", cues_lang="zh")
        self.wait_job(out["id"])
        self.assertIsNone(lib.get_cues("a1"))

    def test_zip_and_mux_flags_reach_the_job(self):
        out = self._process(opts={"langs": ["vi"], "render": False}, make_zip=False, mux_video=True)
        job = self.wait_job(out["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        files = job["files"]
        self.assertNotIn("zip", files)                              # make_zip tắt
        self.assertIn("video", files)                               # mux_video: có mp4 ghép dù không dựng lại (render tắt)
        self.assertTrue(job["result"]["has_video"])
        again = self.wait_job(self._process(opts={"langs": ["vi"], "render": False})["id"])
        self.assertIn("zip", again["files"])                        # mặc định vẫn đóng gói
        self.assertNotIn("video", again["files"])                   # và không ghép mp4 khi chỉ xuất mp3

    # ------------------------------------------------------------ chạy lại video đã xử lý xong
    def _finished(self, **kw) -> dict:
        out = self._process(**kw)
        job = self.wait_job(out["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(self.wait_until(lambda: (lib.get_item("a1").get("flow") or {}).get("status") == "done"), "dấu quy trình phải là xong")
        return out

    def test_same_request_again_takes_the_finished_job_instead_of_running(self):
        first = self._finished()
        calls = (list(self.tts_calls), list(self.translate_calls))
        again = self._process()
        self.assertEqual((again["id"], again.get("reused")), (first["id"], True))
        self.assertEqual((self.tts_calls, self.translate_calls), calls, "không được đọc/dịch lại")
        self.assertEqual(self.wait_job(again["id"])["status"], "done")

    def test_changed_option_or_cues_run_a_new_job(self):
        first = self._finished()
        for kw in ({"opts": {"rate": 10}}, {"cues": [[0.0, 2.0, "你好"], [2.5, 2.0, "đã sửa"]]}, {"make_zip": False}):
            out = self._process(**kw)
            self.assertNotEqual(out["id"], first["id"], kw)
            self.assertFalse(out.get("reused"), kw)
            self.wait_job(out["id"])
            self.wait_until(lambda: (lib.get_item("a1").get("flow") or {}).get("status") == "done")
            first = out                                              # so với tác vụ mới nhất ở vòng sau

    def test_reset_flow_or_missing_files_run_a_new_job(self):
        first = self._finished()
        lib.set_flow("a1", None)                                     # "Đặt lại" / "Chạy lại từ bước này"
        second = self._process()
        self.assertNotEqual(second["id"], first["id"])
        self.wait_job(second["id"])
        self.assertTrue(self.wait_until(lambda: (lib.get_item("a1").get("flow") or {}).get("status") == "done"))
        for f in co_so_tac_vu._cac_tac_vu[second["id"]]["files"].values():     # file kết quả đã bị xoá tay
            Path(f[0]).unlink(missing_ok=True)
        third = self._process()
        self.assertNotEqual(third["id"], second["id"])
        self.wait_job(third["id"])

    def test_finished_product_is_kept_after_the_ttl_until_the_item_is_reset(self):
        out = self._finished()
        jdir = co_so_tac_vu._cac_tac_vu[out["id"]]["dir"]
        with mock.patch.object(co_so_tac_vu, "THOI_HAN_TAC_VU_LONG_TIENG", -1):      # coi như mọi tác vụ lồng tiếng đã quá hạn
            co_so_tac_vu._don_dep_tac_vu()
            self.assertIn(out["id"], co_so_tac_vu._cac_tac_vu)
            self.assertTrue(Path(jdir).is_dir())
            lib.set_flow("a1", None)
            co_so_tac_vu._don_dep_tac_vu()
        self.assertNotIn(out["id"], co_so_tac_vu._cac_tac_vu)
        self.assertFalse(Path(jdir).exists())

    def test_running_video_is_refused(self):
        lib.set_flow("a1", "running", job_id="j1")
        with self.assertRaises(HTTPException) as cm:
            self._process()
        self.assertEqual(cm.exception.status_code, 409)

    def test_a_language_without_a_voice_is_recorded_as_a_voice_failure(self):
        out = self._process(opts={"langs": ["vi", "de"]})            # giọng giả chỉ có tiếng Việt và tiếng Anh
        job = self.wait_job(out["id"])
        self.assertEqual(job["status"], "error")
        self.assertIn("Không có giọng đọc", job["error"])
        self.assertEqual(job["phase"], "voice")                      # không bị ngôn ngữ khác (đang dịch) ghi đè
        opts = WorkflowOptions(langs=["vi", "de"], render=True)
        self.assertTrue(self.wait_until(
            lambda: {d["key"]: d["state"] for d in quy_trinh_chuan.describe(lib.get_item("a1"), opts.model_dump())}.get("voice") == "failed"))
        states = {d["key"]: d["state"] for d in quy_trinh_chuan.describe(lib.get_item("a1"), opts.model_dump())}
        self.assertNotEqual(states["translate"], "failed")

    def test_vietnamese_source_is_kept_and_not_translated(self):
        out = self._process(cues_lang="vi", opts={"langs": ["vi"]})
        info = out["info"]
        self.assertTrue(info["isVi"])
        self.assertFalse(info["dropOrig"])
        self.assertEqual(info["titleVi"], "V")                      # video đã là tiếng Việt thì giữ nguyên tên
        self.assertEqual(self.wait_job(out["id"])["status"], "done")


class AfterManualTest(unittest.TestCase):
    """Chạy tay có bật đăng/gửi Studio: sau khi tác vụ lồng tiếng xong thì lưu thành phẩm rồi đăng, và công đoạn publish hiện được."""
    DANG = {"dich": ["0123456789ab"]}

    def _opts(self, **kw):
        return WorkflowOptions(langs=["vi"], **kw)

    def _watch(self, opts, status="done"):
        job = {"id": "j1", "status": status}
        with mock.patch.dict(quy_trinh._cac_tac_vu, {"j1": job}), \
             mock.patch.object(quy_trinh, "_mark_job_result"), \
             mock.patch.object(quy_trinh, "_after_manual") as after:
            quy_trinh._watch_job("a1", opts, "j1")
        return after

    def test_nothing_to_publish_means_no_product_is_saved(self):
        self._watch(self._opts()).assert_not_called()                 # chạy tay thuần: không tự thêm thành phẩm vào Kho

    def test_posting_runs_after_a_finished_job(self):
        self._watch(self._opts(dang=self.DANG)).assert_called_once()

    def test_posting_is_skipped_when_the_job_did_not_finish(self):
        self._watch(self._opts(dang=self.DANG), status="error").assert_not_called()

    def test_posting_needs_the_product_saved_in_the_library(self):
        self._watch(self._opts(dang=self.DANG, save_product=False)).assert_not_called()

    def test_publish_is_marked_running_then_failed_when_no_product(self):
        marks = []
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "a1"}), \
             mock.patch.object(quy_trinh, "_mark", side_effect=lambda *a, **k: marks.append((a[2], a[3], k.get("error")))), \
             mock.patch.object(quy_trinh, "_save_product", side_effect=lambda job, item, name, st, opts: st.update(note="Không có video")) as save:
            quy_trinh._after_manual("a1", self._opts(dang=self.DANG), {"id": "j1"})
        self.assertEqual(save.call_args.args[2], quy_trinh.MANUAL_NAME)
        self.assertEqual([m[:2] for m in marks], [("running", ("publish",)), ("failed", ("publish",))])
        self.assertEqual(marks[1][2], "Không có video")

    def test_publish_stays_running_once_the_product_is_saved(self):
        marks = []
        with mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "a1"}), \
             mock.patch.object(quy_trinh, "_mark", side_effect=lambda *a, **k: marks.append(a[2])), \
             mock.patch.object(quy_trinh, "_save_product", side_effect=lambda job, item, name, st, opts: st.update(product_id="p1")):
            quy_trinh._after_manual("a1", self._opts(dang=self.DANG), {"id": "j1"})
        self.assertEqual(marks, ["running"])                          # đăng xong hay lỗi do `xong` của hàng đợi đăng ghi

    def test_queueing_marks_running_before_the_queue_can_finish(self):
        order = []
        opts = self._opts(dang=self.DANG)
        with mock.patch.object(quy_trinh, "_mark", side_effect=lambda *a, **k: order.append(("mark", a[2]))), \
             mock.patch.object(quy_trinh.lib, "toggle_completed"), \
             mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", side_effect=lambda *a, **k: order.append(("xep_hang",)) or [{"id": "v"}]):
            quy_trinh._dang_trinh_duyet("p1", opts, {}, "a1")
        self.assertEqual(order, [("mark", "running"), ("xep_hang",)])

    def test_everything_already_posted_counts_as_published(self):
        order = []
        with mock.patch.object(quy_trinh, "_mark", side_effect=lambda *a, **k: order.append(a[2])), \
             mock.patch.object(quy_trinh.lib, "toggle_completed") as done, \
             mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", return_value=[]):
            quy_trinh._dang_trinh_duyet("p1", self._opts(dang=self.DANG), {}, "a1")
        self.assertEqual(order, ["running", "success"])
        self.assertEqual([c.args for c in done.call_args_list], [("p1", True), ("a1", True)])

    def _post(self, queued, results):
        """Xếp hàng `queued` nơi đăng rồi báo kết quả của `results` (True = đăng xong); trả về mã được đánh dấu Hoàn thành."""
        cb = {}

        def xep_hang(*a, **k):
            cb["f"] = k["khi_xong"]
            return [{"id": str(n)} for n in range(queued)]

        with mock.patch.object(quy_trinh, "_mark"), \
             mock.patch.object(quy_trinh.lib, "toggle_completed") as done, \
             mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", side_effect=xep_hang):
            quy_trinh._dang_trinh_duyet("p1", self._opts(dang={"dich": ["0123456789ab", "ba9876543210"]}), {}, "a1")
            for ok in results:
                cb["f"](ok, None if ok else "lỗi")
        return [c.args[0] for c in done.call_args_list]

    def test_completed_after_every_destination_posted(self):
        self.assertEqual(self._post(2, [True, True]), ["p1", "a1"])

    def test_not_completed_while_a_destination_is_pending(self):
        self.assertEqual(self._post(2, [True]), [])

    def test_not_completed_when_a_destination_fails(self):
        self.assertEqual(self._post(2, [True, False]), [])
        self.assertEqual(self._post(2, [False, True]), [])


if __name__ == "__main__":
    unittest.main()
