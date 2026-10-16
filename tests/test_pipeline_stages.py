"""Quy trình chuẩn (services/pipeline.py): đồ thị công đoạn, chữ ký, trạng thái "cần làm lại", ghi nhận từ quy trình
theo lịch và bộ nhớ đệm bản dịch."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.schemas import AutoEdit, StudioSend, WorkflowOptions
from backend.services import dub, pipeline, workflows
from backend.services import library as lib


def _opts(**kw) -> dict:
    return WorkflowOptions(langs=["vi"], **kw).model_dump()


ITEM = {"id": "a1", "size": 1000}


class GraphTest(unittest.TestCase):
    def test_declared_order_is_topological_and_unique(self):
        seen = set()
        for s in pipeline.STAGES:
            self.assertNotIn(s.key, seen)
            self.assertTrue(set(s.needs) <= seen, s.key)
            seen.add(s.key)

    def test_bad_declaration_is_rejected_at_import_time(self):
        bad = (pipeline.Stage("a", "A", ("b",)), pipeline.Stage("b", "B"))
        with mock.patch.object(pipeline, "STAGES", bad):
            with self.assertRaises(ValueError):
                pipeline._check_graph()

    def test_enabled_follows_options(self):
        keys = lambda o: [s.key for s in pipeline.enabled(o)]   # noqa: E731
        self.assertEqual(keys(_opts()), ["download", "transcript", "translate", "voice", "render", "qc"])
        full = _opts(auto_edit=AutoEdit(trim_start=3), thumb_vi=True, studio=StudioSend(page="reup", targets=["facebook"]))
        self.assertEqual(keys(full), [s.key for s in pipeline.STAGES])
        self.assertEqual(keys(_opts(render=False)), ["download", "transcript", "translate", "voice"])
        self.assertEqual(keys(_opts(mode="original", auto_edit=AutoEdit(trim_start=3))), ["download", "edit"])

    def test_disabled_stage_is_skipped_when_resolving_dependencies(self):
        self.assertEqual(pipeline.deps("qc", _opts()), ["render"])                        # edit tắt: qc nối thẳng render
        self.assertEqual(pipeline.deps("qc", _opts(auto_edit=AutoEdit(trim_start=3))), ["edit"])   # edit đã sau render
        studio = StudioSend(page="reup", targets=["facebook"])
        self.assertEqual(pipeline.deps("publish", _opts(studio=studio)), ["qc"])
        self.assertEqual(pipeline.deps("publish", _opts(studio=studio, mode="original")), ["download"])

    def test_descendants_use_the_full_graph(self):
        self.assertEqual(pipeline.descendants("render"), ["render", "edit", "qc", "publish"])
        self.assertEqual(pipeline.descendants("cover"), ["cover", "publish"])
        self.assertEqual(pipeline.descendants("transcript")[:3], ["transcript", "translate", "voice"])
        self.assertNotIn("cover", pipeline.descendants("transcript"))


class SignatureTest(unittest.TestCase):
    def _changed(self, **kw) -> set:
        base = pipeline.signatures(ITEM, _full())
        other = pipeline.signatures(ITEM, {**_full(), **kw})
        return {k for k in base if base[k] != other.get(k)}

    def test_same_options_same_signatures(self):
        self.assertEqual(pipeline.signatures(ITEM, _full()), pipeline.signatures(ITEM, _full()))

    def test_changing_voice_option_invalidates_from_voice_onward_only(self):
        self.assertEqual(self._changed(gender="Male"), {"voice", "render", "edit", "qc", "publish"})

    def test_changing_translation_style_invalidates_from_translate(self):
        self.assertEqual(self._changed(genre="movie"), {"translate", "voice", "render", "edit", "qc", "publish"})

    def test_changing_source_language_invalidates_everything_after_download(self):
        self.assertEqual(self._changed(src_lang="zh"), {"transcript", "translate", "voice", "render", "edit", "qc", "publish"})

    def test_changing_cover_option_touches_only_cover_and_publish(self):
        self.assertEqual(self._changed(thumb_vi=False), {"cover", "publish"})

    def test_changing_edit_keeps_render(self):
        got = self._changed(auto_edit={"trim_start": 5, "trim_end": 0, "logo": None, "watermark": None, "regions": [],
                                       "format": "original", "fit": "blur"})
        self.assertEqual(got, {"edit", "qc", "publish"})

    def test_download_signature_follows_the_file(self):
        a = pipeline.signatures({"id": "a1", "size": 1}, _full())["download"]
        b = pipeline.signatures({"id": "a1", "size": 2}, _full())["download"]
        self.assertNotEqual(a, b)


def _full() -> dict:
    return _opts(auto_edit=AutoEdit(trim_start=3), thumb_vi=True, studio=StudioSend(page="reup", targets=["facebook"]))


class LibraryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(b"x")
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "V", "rel": "Bilibili/K/v.mp4", "ext": "mp4",
                          "size": 1000, "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def item(self) -> dict:
        return lib.get_item("a1")

    def state(self, options) -> dict:
        return {d["key"]: d["state"] for d in pipeline.describe(self.item(), options)}


class DescribeTest(LibraryCase):
    def test_fresh_item_is_pending_with_download_done(self):
        st = self.state(_opts())
        self.assertEqual(st["download"], "done")
        self.assertEqual(st["transcript"], "pending")
        self.assertEqual(st["edit"], "off")
        self.assertEqual(pipeline.next_runs(self.item(), _opts()), ["transcript", "translate", "voice", "render", "qc"])

    def test_recorded_success_is_done_until_options_change(self):
        o = _opts()
        sigs = pipeline.signatures(self.item(), o)
        pipeline.record("a1", {k: pipeline.make_record("success", sigs[k]) for k in sigs if k != "download"})
        self.assertEqual(set(self.state(o).values()), {"done", "off"})
        self.assertEqual(pipeline.next_runs(self.item(), o), [])
        st = self.state(_opts(gender="Male"))
        self.assertEqual((st["transcript"], st["translate"], st["voice"], st["render"], st["qc"]),
                         ("done", "done", "stale", "stale", "stale"))
        self.assertEqual(pipeline.next_runs(self.item(), _opts(gender="Male")), ["voice", "render", "qc"])

    def test_failed_and_running_states(self):
        o = _opts()
        sigs = pipeline.signatures(self.item(), o)
        pipeline.record("a1", {"transcript": pipeline.make_record("success", sigs["transcript"]),
                               "translate": pipeline.make_record("failed", sigs["translate"], error="hết hạn mức"),
                               "voice": pipeline.make_record("running", sigs["voice"])})
        st = self.state(o)
        self.assertEqual((st["transcript"], st["translate"], st["voice"]), ("done", "failed", "running"))
        failed = next(d for d in pipeline.describe(self.item(), o) if d["key"] == "translate")
        self.assertEqual(failed["error"], "hết hạn mức")

    def test_without_options_reports_only_recorded_state(self):
        pipeline.record("a1", {"voice": pipeline.make_record("success", "x")})
        st = self.state(None)
        self.assertEqual((st["voice"], st["render"]), ("done", "pending"))

    def test_finished_item_without_options_treats_unrecorded_optional_stages_as_off(self):
        # Chạy tay xong (không biết cấu hình): chỉnh sửa/ảnh bìa/Studio chưa từng ghi thì là "không dùng", không kẹt 6/9
        done = {"success": pipeline.make_record("success", "x")}
        pipeline.record("a1", {k: done["success"] for k in ("transcript", "translate", "voice", "render", "qc")})
        item = {**self.item(), "flow": {"status": "done"}}
        st = {d["key"]: d["state"] for d in pipeline.describe(item, None)}
        self.assertEqual((st["edit"], st["cover"], st["publish"]), ("off", "off", "off"))
        self.assertEqual(sum(1 for v in st.values() if v == "done"), 6)
        self.assertNotIn("pending", st.values())
        # Công đoạn tuỳ chọn đã ghi nhận thì vẫn là done; video chưa xong thì vẫn là pending
        pipeline.record("a1", {"publish": done["success"]})
        self.assertEqual({d["key"]: d["state"] for d in pipeline.describe({**self.item(), "flow": {"status": "done"}}, None)}["publish"], "done")
        self.assertEqual({d["key"]: d["state"] for d in pipeline.describe(self.item(), None)}["edit"], "pending")

    def test_library_summary_counts_present_items_and_bytes(self):
        self.assertEqual(lib.summary(), {"count": 1, "bytes": 1000})
        (self.root / "Bilibili/K/v.mp4").unlink()
        self.assertEqual(lib.summary(), {"count": 0, "bytes": 1000})

    def test_unknown_stage_key_is_rejected(self):
        with self.assertRaises(KeyError):
            pipeline.record("a1", {"khong-co": pipeline.make_record("success", "x")})
        with self.assertRaises(KeyError):
            pipeline.invalidate("a1", "khong-co")


class InvalidateTest(LibraryCase):
    def test_drops_stage_and_descendants_and_their_saved_results(self):
        o = _opts()
        sigs = pipeline.signatures(self.item(), o)
        pipeline.record("a1", {k: pipeline.make_record("success", sigs[k]) for k in sigs})
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        dropped = pipeline.invalidate("a1", "voice")
        self.assertEqual(dropped, ["voice", "render", "edit", "qc", "publish"])
        st = self.state(o)
        self.assertEqual((st["transcript"], st["translate"], st["voice"], st["render"]), ("done", "done", "pending", "pending"))
        self.assertIsNotNone(lib.get_cues("a1"))                 # công đoạn trước giữ kết quả
        self.assertIsNotNone(lib.get_translation("a1", "vi", "k", 1))

    def test_invalidating_transcript_also_clears_cues_and_translations(self):
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        pipeline.invalidate("a1", "transcript")
        self.assertIsNone(lib.get_cues("a1"))
        self.assertIsNone(lib.get_translation("a1", "vi", "k", 1))

    def test_invalidating_translate_clears_translations_but_keeps_cues(self):
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        pipeline.invalidate("a1", "translate")
        self.assertIsNotNone(lib.get_cues("a1"))
        self.assertIsNone(lib.get_translation("a1", "vi", "k", 1))


class TranslationCacheTest(LibraryCase):
    def test_roundtrip_per_language_and_file_beside_video(self):
        self.assertTrue(lib.save_translation("a1", "vi", "k1", ["a", "b"]))
        self.assertTrue(lib.save_translation("a1", "en", "k2", ["c", "d"]))
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())
        self.assertEqual(lib.get_translation("a1", "vi", "k1", 2), ["a", "b"])
        self.assertEqual(lib.get_translation("a1", "en", "k2", 2), ["c", "d"])

    def test_key_or_length_mismatch_is_a_miss(self):
        lib.save_translation("a1", "vi", "k1", ["a", "b"])
        self.assertIsNone(lib.get_translation("a1", "vi", "k-khac", 2))
        self.assertIsNone(lib.get_translation("a1", "vi", "k1", 3))
        self.assertIsNone(lib.get_translation("a1", "fr", "k1", 2))

    def test_delete_item_removes_the_file(self):
        lib.save_translation("a1", "vi", "k1", ["a"])
        self.assertTrue(lib.delete_item("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.tr.json").exists())

    def test_key_changes_with_text_language_and_style(self):
        base = dub._translation_key(["a", "b"], "vi", None, None)
        self.assertEqual(base, dub._translation_key(["a", "b"], "vi", None, "  "))
        for other in (dub._translation_key(["a", "c"], "vi", None, None), dub._translation_key(["a", "b"], "en", None, None),
                      dub._translation_key(["a", "b"], "vi", "movie", None), dub._translation_key(["a", "b"], "vi", None, "ngắn gọn")):
            self.assertNotEqual(base, other)


class VoiceCacheTest(LibraryCase):
    def _files(self, with_m4a=True):
        d = Path(self._tmp.name)
        (d / "x.mp3").write_bytes(b"mp3")
        if with_m4a:
            (d / "x.m4a").write_bytes(b"m4a")
        return d / "x.mp3", (d / "x.m4a" if with_m4a else None)

    def test_roundtrip_next_to_the_video(self):
        mp3, m4a = self._files()
        self.assertIsNone(lib.get_voice("a1", "vi", "k"))
        self.assertTrue(lib.save_voice("a1", "vi", "k", mp3, m4a))
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.mp3").is_file())
        got = lib.get_voice("a1", "vi", "k", need_m4a=True)
        self.assertEqual((got["mp3"].read_bytes(), got["m4a"].read_bytes()), (b"mp3", b"m4a"))

    def test_wrong_key_or_missing_m4a_is_a_miss(self):
        mp3, _ = self._files(with_m4a=False)
        lib.save_voice("a1", "vi", "k", mp3, None)
        self.assertIsNone(lib.get_voice("a1", "vi", "k-khac"))
        self.assertIsNotNone(lib.get_voice("a1", "vi", "k", need_m4a=False))
        self.assertIsNone(lib.get_voice("a1", "vi", "k", need_m4a=True))
        self.assertIsNone(lib.get_voice("a1", "en", "k"))

    def test_bad_language_code_is_rejected(self):
        mp3, m4a = self._files()
        self.assertFalse(lib.save_voice("a1", "../x", "k", mp3, m4a))
        self.assertIsNone(lib.get_voice("a1", "../x", "k"))

    def test_resave_without_m4a_drops_the_old_m4a(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k1", mp3, m4a)
        lib.save_voice("a1", "vi", "k2", mp3, None)
        self.assertFalse((self.root / "Bilibili/K/v.voice/vi.m4a").exists())

    def test_clear_delete_and_invalidate_remove_the_directory(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        self.assertTrue(lib.clear_voice("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.voice").exists())
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        pipeline.invalidate("a1", "voice")
        self.assertFalse((self.root / "Bilibili/K/v.voice").exists())
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        self.assertTrue(lib.delete_item("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.voice").exists())

    def test_invalidating_render_keeps_the_voice(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        pipeline.invalidate("a1", "render")
        self.assertIsNotNone(lib.get_voice("a1", "vi", "k", need_m4a=True))

    def test_voice_key_follows_every_input_that_changes_the_sound(self):
        base = dub._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None)
        self.assertEqual(base, dub._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None))
        for other in (dub._voice_key(["b"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None),
                      dub._voice_key(["a"], "vi-VN-NamMinhNeural", 0, 6.0, 0.0, True, None),
                      dub._voice_key(["a"], "vi-VN-HoaiMyNeural", 10, 6.0, 0.0, True, None),
                      dub._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 7.0, 0.0, True, None),
                      dub._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.2, True, None),
                      dub._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, False, None)):
            self.assertNotEqual(base, other)


class MarkJobResultTest(LibraryCase):
    def _result(self, job: dict, **opt) -> dict:
        opts = WorkflowOptions(langs=["vi"], **opt)
        workflows._mark("a1", opts, "success", ("transcript",))     # như _process_item: lời gốc xong trước khi tạo tác vụ
        workflows._mark_job_result("a1", opts, {"id": "j1", **job})
        return {d["key"]: d for d in pipeline.describe(self.item(), opts.model_dump())}

    def test_done_marks_all_applicable_stages(self):
        st = self._result({"status": "done", "result": {}})
        self.assertEqual([st[k]["state"] for k in ("translate", "voice", "render", "qc")], ["done"] * 4)
        self.assertEqual(st["edit"]["state"], "off")

    def test_soft_edit_failure_is_recorded(self):
        st = self._result({"status": "done", "result": {"edit_error": "logo chưa lưu"}}, auto_edit=AutoEdit(trim_start=3))
        self.assertEqual(st["edit"]["state"], "failed")
        self.assertEqual(st["edit"]["error"], "logo chưa lưu")
        self.assertEqual(st["render"]["state"], "done")

    def test_error_in_render_keeps_translate_and_fails_render(self):
        st = self._result({"status": "error", "error": "ffmpeg lỗi", "phase": "render"})
        self.assertEqual((st["translate"]["state"], st["render"]["state"], st["voice"]["state"]), ("done", "failed", "pending"))

    def test_error_in_voice_only_fails_voice(self):
        st = self._result({"status": "error", "error": "TTS lỗi", "phase": "voice"})
        self.assertEqual((st["translate"]["state"], st["voice"]["state"]), ("pending", "failed"))

    def test_cancelled_job_records_nothing(self):
        st = self._result({"status": "error", "error": "Đã huỷ", "phase": "voice"})
        self.assertEqual([st[k]["state"] for k in ("translate", "voice", "render", "qc")], ["pending"] * 4)


class StagesRouteTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self._wf_dir = tempfile.TemporaryDirectory()
        self._wf = mock.patch.object(workflows, "WORKFLOWS_FILE", Path(self._wf_dir.name) / "wf.json")
        self._wf.start()
        self.wf_id = workflows.create("Quy trình A", WorkflowOptions(langs=["vi"]), [], 5, None)["workflows"][0]["id"]

    def tearDown(self):
        self._wf.stop()
        self._wf_dir.cleanup()
        super().tearDown()

    def _get(self, **kw):
        import asyncio
        from backend.routes import library as routes
        return asyncio.run(routes.api_library_stages("a1", **{"workflow": None, **kw}))

    def test_lookup_by_id_and_by_name(self):
        by_id = workflows.lookup(wf_id=self.wf_id)
        by_name = workflows.lookup(name="Quy trình A")
        self.assertEqual(by_id, by_name)
        self.assertEqual(by_id["options"], WorkflowOptions(langs=["vi"]).model_dump())
        self.assertIsNone(workflows.lookup(name="Không có"))
        self.assertIsNone(workflows.lookup(wf_id="khong-co"))

    def test_route_uses_the_workflow_that_processed_the_item(self):
        lib.set_flow("a1", "done", job_id="j1", by="Quy trình A")
        d = self._get()
        self.assertEqual((d["workflow"], d["workflow_name"]), (self.wf_id, "Quy trình A"))
        self.assertIn("transcript", d["next"])
        self.assertEqual({s["key"]: s["state"] for s in d["stages"]}["edit"], "off")

    def test_route_without_any_workflow_reports_only_recorded(self):
        d = self._get()
        self.assertEqual((d["workflow"], d["next"]), (None, None))
        self.assertNotIn("off", {s["state"] for s in d["stages"]})

    def test_route_explicit_workflow_and_unknown_workflow(self):
        from fastapi import HTTPException
        self.assertEqual(self._get(workflow=self.wf_id)["workflow"], self.wf_id)
        with self.assertRaises(HTTPException) as cm:
            self._get(workflow="khong-co")
        self.assertEqual(cm.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
