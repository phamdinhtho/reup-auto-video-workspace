"""Khung hình xuất theo nền tảng (YouTube / Reels) và dấu "đã chỉnh sửa" của mục Kho."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.schemas import EditJob
from backend.services import editor
from backend.services import library as lib

VIDEO = ("/tmp/v.mp4", "mp4", {"has_video": True, "vcodec": "h264", "acodec": "aac"})


def _fc(cmd):
    return cmd[cmd.index("-filter_complex") + 1]


class ReframeStepsTest(unittest.TestCase):
    def test_same_aspect_only_scales(self):
        out = editor._reframe_steps("[0:v:0]", 1920, 1080, 1280 * 1, 720, "blur")
        self.assertEqual(len(out), 1)
        self.assertIn("scale=1280:720", out[0])
        self.assertTrue(out[0].endswith("[rf]"))

    def test_blur_keeps_whole_picture_on_blurred_background(self):
        out = ";".join(editor._reframe_steps("[0:v:0]", 1920, 1080, 1080, 1920, "blur"))
        self.assertIn("boxblur", out)
        self.assertIn("force_original_aspect_ratio=decrease", out)
        self.assertIn("overlay=(W-w)/2:(H-h)/2", out)
        self.assertTrue(out.endswith("[rf]"))

    def test_crop_and_pad(self):
        crop = editor._reframe_steps("[0:v:0]", 1920, 1080, 1080, 1920, "crop")[0]
        self.assertIn("crop=1080:1920", crop)
        pad = editor._reframe_steps("[0:v:0]", 1920, 1080, 1080, 1920, "pad")[0]
        self.assertIn("pad=1080:1920", pad)


class BuildFfmpegFrameTest(unittest.TestCase):
    def _build(self, **kw):
        req = EditJob(name="x", output="mp4", **kw)
        with tempfile.TemporaryDirectory() as d:
            return editor._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080)

    def test_reels_is_vertical_1080x1920(self):
        cmd = self._build(format="reels", fit="crop")
        self.assertIn("scale=1080:1920", _fc(cmd))
        self.assertIn("[vout]", _fc(cmd))
        self.assertIn("libx264", cmd)              # đổi khung thì phải mã hoá lại

    def test_youtube_from_vertical_source(self):
        req = EditJob(name="x", output="mp4", format="youtube", fit="pad")
        with tempfile.TemporaryDirectory() as d:
            cmd = editor._build_ffmpeg(Path(d), req, VIDEO, None, None, 1080, 1920)
        self.assertIn("pad=1920:1080", _fc(cmd))

    def test_original_does_not_reframe(self):
        cmd = self._build(format="original")
        self.assertNotIn("-filter_complex", cmd)
        self.assertIn("copy", cmd)

    def test_unknown_size_is_refused(self):
        req = EditJob(name="x", output="mp4", format="reels")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(HTTPException):
                editor._build_ffmpeg(Path(d), req, VIDEO, None, None, None, None)

    def test_audio_output_ignores_frame(self):
        req = EditJob(name="x", output="mp3", format="reels")
        with tempfile.TemporaryDirectory() as d:
            cmd = editor._build_ffmpeg(Path(d), req, VIDEO, VIDEO, None, None, None)
        self.assertNotIn("-filter_complex", cmd)

    def test_regions_run_before_reframe(self):
        req = EditJob(name="x", output="mp4", format="reels",
                      regions=[{"x": 0.1, "y": 0.8, "w": 0.5, "h": 0.1, "mode": "blur"}])
        with tempfile.TemporaryDirectory() as d:
            fc = _fc(editor._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080))
        # nhãn cuối của bước đổi khung được thay bằng [vout]; vùng che (toạ độ nguồn) phải đứng trước bước đổi khung
        self.assertLess(fc.index("[r0]"), fc.index("scale=1080:1920"))
        self.assertTrue(fc.rstrip().endswith("[vout]"))


class EditParamsTest(unittest.TestCase):
    def test_params_drop_sources_and_keep_settings(self):
        req = EditJob(name="Ten", start=3, end=40, mute=True, format="reels", fit="blur",
                      video={"kind": "library", "ref": "abc"})
        p = editor.edit_params(req)
        self.assertNotIn("video", p)
        self.assertNotIn("audio", p)
        self.assertEqual((p["start"], p["end"], p["mute"], p["format"], p["fit"]), (3, 40, True, "reels", "blur"))


class LibraryEditMarkTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "youtube:a", "url": "https://youtu.be/a1", "title": "V", "rel": "YouTube/K/a1.mp4",
                          "ext": "mp4", "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_mark_and_read_back_old_params(self):
        self.assertIsNone(lib.public_item(lib.get_item("a1"))["edited"])
        params = {"start": 2.5, "format": "reels", "regions": [{"x": 0.1}]}
        self.assertTrue(lib.set_edit("a1", {"format": "reels", "fit": "blur", "output": "mp4", "name": "bản 1", "params": params}))
        pub = lib.public_item(lib.get_item("a1"))["edited"]
        self.assertEqual((pub["format"], pub["count"], pub["name"]), ("reels", 1, "bản 1"))
        self.assertNotIn("params", pub)                      # danh sách Kho không mang cả thông số
        got = lib.get_edit("a1")
        self.assertEqual(got["params"], params)

    def test_count_accumulates_and_reset_clears(self):
        lib.set_edit("a1", {"format": "youtube", "params": {}})
        lib.set_edit("a1", {"format": "reels", "params": {}})
        self.assertEqual(lib.get_edit("a1")["count"], 2)
        self.assertEqual(lib.get_edit("a1")["format"], "reels")
        lib.set_edit("a1", None)
        self.assertIsNone(lib.get_edit("a1"))

    def test_unknown_item(self):
        self.assertFalse(lib.set_edit("khong-co", {"format": "reels"}))


class MarkAfterExportTest(unittest.TestCase):
    def test_marks_item_with_params_and_replaces_product(self):
        job = {"name": "bản.mp4", "lib_edit": {"item_id": "a1", "save": True, "duration": 30.0,
                                               "params": {"format": "reels", "fit": "crop", "output": "mp4", "name": "bản"}}}
        with mock.patch("backend.services.library.save_edit_product", return_value="p9") as save, \
                mock.patch("backend.services.library.set_edit", return_value=True) as setter:
            editor._mark_library_edit(job, Path("out.mp4"))
        save.assert_called_once_with("a1", Path("out.mp4"), "bản", 30.0)
        sent = setter.call_args.args[1]
        self.assertEqual((sent["format"], sent["product_id"]), ("reels", "p9"))
        self.assertTrue(job["marked"])

    def test_failure_only_adds_a_note(self):
        job = {"name": "x.mp4", "lib_edit": {"item_id": "a1", "save": False, "params": {"format": "youtube"}}}
        with mock.patch("backend.services.library.set_edit", side_effect=RuntimeError("hỏng")):
            editor._mark_library_edit(job, Path("out.mp4"))      # không được ném lỗi
        self.assertIn("hỏng", job["note"])
        self.assertNotIn("marked", job)

    def test_non_library_jobs_are_untouched(self):
        job = {"name": "x.mp4"}
        editor._mark_library_edit(job, Path("out.mp4"))
        self.assertEqual(job, {"name": "x.mp4"})


if __name__ == "__main__":
    unittest.main()
