"""Khung hình xuất theo nền tảng (YouTube / Reels) và dấu "đã chỉnh sửa" của mục Kho."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.models.chinh_sua import EditJob
from backend.dung_video.services import bien_tap
from backend.kho_video.services import kho as lib

VIDEO = ("/tmp/v.mp4", "mp4", {"has_video": True, "vcodec": "h264", "acodec": "aac"})


def _fc(cmd):
    return cmd[cmd.index("-filter_complex") + 1]


class ReframeStepsTest(unittest.TestCase):
    def test_same_aspect_only_scales(self):
        out = bien_tap._reframe_steps("[0:v:0]", 1920, 1080, 1280 * 1, 720, "blur")
        self.assertEqual(len(out), 1)
        self.assertIn("scale=1280:720", out[0])
        self.assertTrue(out[0].endswith("[rf]"))

    def test_blur_keeps_whole_picture_on_blurred_background(self):
        out = ";".join(bien_tap._reframe_steps("[0:v:0]", 1920, 1080, 1080, 1920, "blur"))
        self.assertIn("boxblur", out)
        self.assertIn("force_original_aspect_ratio=decrease", out)
        self.assertIn("overlay=(W-w)/2:(H-h)/2", out)
        self.assertTrue(out.endswith("[rf]"))

    def test_crop_and_pad(self):
        crop = bien_tap._reframe_steps("[0:v:0]", 1920, 1080, 1080, 1920, "crop")[0]
        self.assertIn("crop=1080:1920", crop)
        pad = bien_tap._reframe_steps("[0:v:0]", 1920, 1080, 1080, 1920, "pad")[0]
        self.assertIn("pad=1080:1920", pad)


class BuildFfmpegFrameTest(unittest.TestCase):
    def _build(self, **kw):
        req = EditJob(name="x", output="mp4", **kw)
        with tempfile.TemporaryDirectory() as d:
            return bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080)

    def test_reels_is_vertical_1080x1920(self):
        cmd = self._build(format="reels", fit="crop")
        self.assertIn("scale=1080:1920", _fc(cmd))
        self.assertIn("[vout]", _fc(cmd))
        self.assertIn("libx264", cmd)              # đổi khung thì phải mã hoá lại

    def test_youtube_from_vertical_source(self):
        req = EditJob(name="x", output="mp4", format="youtube", fit="pad")
        with tempfile.TemporaryDirectory() as d:
            cmd = bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1080, 1920)
        self.assertIn("pad=1920:1080", _fc(cmd))

    def test_original_does_not_reframe(self):
        cmd = self._build(format="original")
        self.assertNotIn("-filter_complex", cmd)
        self.assertIn("copy", cmd)

    def test_unknown_size_is_refused(self):
        req = EditJob(name="x", output="mp4", format="reels")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(HTTPException):
                bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, None, None)

    def test_audio_output_ignores_frame(self):
        req = EditJob(name="x", output="mp3", format="reels")
        with tempfile.TemporaryDirectory() as d:
            cmd = bien_tap._build_ffmpeg(Path(d), req, VIDEO, VIDEO, None, None, None)
        self.assertNotIn("-filter_complex", cmd)

    def test_regions_run_before_reframe(self):
        req = EditJob(name="x", output="mp4", format="reels",
                      regions=[{"x": 0.1, "y": 0.8, "w": 0.5, "h": 0.1, "mode": "blur"}])
        with tempfile.TemporaryDirectory() as d:
            fc = _fc(bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080))
        # nhãn cuối của bước đổi khung được thay bằng [vout]; vùng che (toạ độ nguồn) phải đứng trước bước đổi khung
        self.assertLess(fc.index("[r0]"), fc.index("scale=1080:1920"))
        self.assertTrue(fc.rstrip().endswith("[vout]"))


class KhungTheoNguonTest(unittest.TestCase):
    """Nguồn 720p trở xuống ra khung 720 thay cho khung 1080 (`bien_tap.khung_xuat`, 11/12/2026): phóng 720p lên 1080p không thêm chi tiết mà tốn ~40% CPU."""

    def test_nguon_720p_ra_khung_720(self):
        self.assertEqual(bien_tap.khung_xuat("youtube", 1280, 720), (1280, 720))
        self.assertEqual(bien_tap.khung_xuat("reels", 1280, 720), (720, 1280))
        self.assertEqual(bien_tap.khung_xuat("square", 1280, 720), (720, 720))
        self.assertEqual(bien_tap.khung_xuat("reels", 720, 1280), (720, 1280))          # video dọc 720p: cạnh ngắn là chiều rộng
        self.assertEqual(bien_tap.khung_xuat("youtube", 854, 480), (1280, 720))         # dưới 720p vẫn phóng lên 720, không giữ 480

    def test_nguon_tren_720p_giu_khung_1080(self):
        self.assertEqual(bien_tap.khung_xuat("youtube", 1920, 1080), (1920, 1080))
        self.assertEqual(bien_tap.khung_xuat("reels", 1920, 1080), (1080, 1920))
        self.assertEqual(bien_tap.khung_xuat("youtube", 1600, 900), (1920, 1080))       # 900p: thu về 720 sẽ mất chi tiết, giữ khung 1080
        self.assertEqual(bien_tap.khung_xuat("reels", 1080, 1920), (1080, 1920))

    def test_khong_doi_khung_va_khong_biet_co(self):
        self.assertIsNone(bien_tap.khung_xuat("original", 1280, 720))
        self.assertEqual(bien_tap.khung_xuat("reels", None, None), (1080, 1920))        # chưa biết cỡ: như cũ (hinh_hoc_dau_ra báo lỗi riêng)

    def test_tat_bang_bien_moi_truong(self):
        with mock.patch.object(bien_tap, "KHUNG_THEO_NGUON", False):
            self.assertEqual(bien_tap.khung_xuat("youtube", 1280, 720), (1920, 1080))

    def test_lenh_ffmpeg_dung_khung_720_va_phu_de_logo_tinh_theo_khung_do(self):
        req = EditJob(name="x", output="mp4", format="reels", fit="blur")
        with tempfile.TemporaryDirectory() as d:
            fc = _fc(bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1280, 720))
        self.assertIn("scale=720:1280", fc)
        self.assertNotIn("1080", fc)
        g = bien_tap.hinh_hoc_dau_ra(req, 1280, 720)
        self.assertEqual((g["out_w"], g["out_h"]), (720, 1280))

    def test_cat_khung_van_tinh_theo_co_nguon_that(self):
        """Khung chọn theo cỡ video THẬT (trước khi cắt khung): nguồn 1080p cắt còn nửa vẫn ra khung 1080."""
        from backend.dung_video.models.chinh_sua import EditCrop
        req = EditJob(name="x", output="mp4", format="youtube", crop=EditCrop(x=0.0, y=0.0, w=0.5, h=0.5))
        g = bien_tap.hinh_hoc_dau_ra(req, 1920, 1080)
        self.assertEqual((g["out_w"], g["out_h"]), (1920, 1080))


class SplitExportTest(unittest.TestCase):
    def test_split_uses_segment_muxer_and_reencodes(self):
        req = EditJob(name="x", output="mp4", split_seconds=60)
        with tempfile.TemporaryDirectory() as d:
            cmd = bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080)
        self.assertIn("segment", cmd)
        self.assertEqual(cmd[cmd.index("-segment_time") + 1], "60")
        self.assertIn("libx264", cmd)                       # cắt đúng mốc nên phải mã hoá lại
        self.assertTrue(cmd[-1].endswith("part_%03d.mp4"))
        self.assertIn("expr:gte(t,n_forced*60)", cmd)
        self.assertEqual(cmd[cmd.index("-segment_time_delta") + 1], "0.05")   # thiếu thì phần đầu dài hơn mốc

    def test_split_with_reels_format(self):
        req = EditJob(name="x", output="mp4", split_seconds=90, format="reels")
        with tempfile.TemporaryDirectory() as d:
            cmd = bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080)
        self.assertIn("scale=1080:1920", _fc(cmd))
        self.assertIn("segment", cmd)

    def test_split_refused_with_soft_subtitles(self):
        req = EditJob(name="x", output="mp4", split_seconds=60,
                      subtitles={"mode": "soft", "lang": "vi", "cues": [[0, 2, "xin chào"]]})
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(HTTPException):
                bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, 1920, 1080)

    def test_split_range_validation(self):
        with self.assertRaises(Exception):
            EditJob(name="x", split_seconds=3)
        with self.assertRaises(Exception):
            EditJob(name="x", split_seconds=100000)

    def test_finalize_many_parts_makes_zip_and_info(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            job_dir = Path(d)
            for n in (1, 2, 3):
                (job_dir / f"part_{n:03d}.mp4").write_bytes(b"x" * n)
            job = {"name": "bản.mp4"}
            with mock.patch.object(bien_tap, "_do_file", return_value={"duration": 60.0}):
                bien_tap._finalize_parts(job, job_dir)
            self.assertEqual(job["name"], "bản.zip")
            self.assertEqual([x["name"] for x in job["parts_info"]], ["bản-p1.mp4", "bản-p2.mp4", "bản-p3.mp4"])
            self.assertEqual((job["parts_info"][1]["start"], job["parts_info"][1]["end"]), (60.0, 120.0))
            with zipfile.ZipFile(job_dir / "out.zip") as z:
                self.assertEqual(sorted(z.namelist()), ["bản-p1.mp4", "bản-p2.mp4", "bản-p3.mp4"])

    def test_finalize_single_part_is_plain_mp4(self):
        with tempfile.TemporaryDirectory() as d:
            job_dir = Path(d)
            (job_dir / "part_000.mp4").write_bytes(b"x")
            job = {"name": "a.mp4"}
            bien_tap._finalize_parts(job, job_dir)
            self.assertTrue((job_dir / "out.mp4").is_file())
            self.assertNotIn("parts_info", job)
            self.assertEqual(job["name"], "a.mp4")


class EditParamsTest(unittest.TestCase):
    def test_params_drop_sources_and_keep_settings(self):
        req = EditJob(name="Ten", start=3, end=40, mute=True, format="reels", fit="blur",
                      video={"kind": "library", "ref": "abc"})
        p = bien_tap.edit_params(req)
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

    def test_save_products_replaces_previous_parts(self):
        lib.set_edit("a1", {"format": "reels", "product_ids": ["old1", "old2"], "product_id": "old1", "params": {}})
        made = iter(["n1", "n2", "n3"])
        with mock.patch.object(lib, "add_product", side_effect=lambda *a, **k: {"id": next(made)}) as add, \
                mock.patch.object(lib, "delete_item") as delete:
            ids = lib.save_edit_products("a1", [(Path("p1.mp4"), "T · phần 1/3", 60.0), (Path("p2.mp4"), "T · phần 2/3", 60.0),
                                                (Path("p3.mp4"), "T · phần 3/3", 20.0)])
        self.assertEqual(ids, ["n1", "n2", "n3"])
        self.assertEqual(add.call_count, 3)
        self.assertEqual(sorted(c.args[0] for c in delete.call_args_list), ["old1", "old2"])
        lib.set_edit("a1", {"format": "reels", "product_ids": ids, "product_id": ids[0], "params": {}})
        self.assertEqual(lib.get_edit("a1")["product_ids"], ["n1", "n2", "n3"])


class MarkAfterExportTest(unittest.TestCase):
    def test_marks_item_with_params_and_replaces_product(self):
        job = {"name": "bản.mp4", "lib_edit": {"item_id": "a1", "save": True, "duration": 30.0,
                                               "params": {"format": "reels", "fit": "crop", "output": "mp4", "name": "bản"}}}
        with mock.patch("backend.kho_video.services.kho.save_edit_products", return_value=["p9"]) as save, \
                mock.patch("backend.kho_video.services.kho.set_edit", return_value=True) as setter:
            bien_tap._mark_library_edit(job, Path("out.mp4"))
        save.assert_called_once_with("a1", [(Path("out.mp4"), "bản", 30.0)])
        sent = setter.call_args.args[1]
        self.assertEqual((sent["format"], sent["product_id"], sent["product_ids"]), ("reels", "p9", ["p9"]))
        self.assertTrue(job["marked"])

    def test_split_job_saves_every_part(self):
        job = {"name": "bản.zip", "parts_info": [{"n": 1, "file": "part_001.mp4", "duration": 60.0},
                                                 {"n": 2, "file": "part_002.mp4", "duration": 25.0}],
               "lib_edit": {"item_id": "a1", "save": True, "params": {"format": "reels", "split_seconds": 60}}}
        with mock.patch("backend.kho_video.services.kho.save_edit_products", return_value=["p1", "p2"]) as save, \
                mock.patch("backend.kho_video.services.kho.set_edit", return_value=True) as setter:
            bien_tap._mark_library_edit(job, Path("job") / "out.zip")
        files = save.call_args.args[1]
        self.assertEqual([(f[0].name, f[1], f[2]) for f in files],
                         [("part_001.mp4", "bản · phần 1/2", 60.0), ("part_002.mp4", "bản · phần 2/2", 25.0)])
        self.assertEqual(setter.call_args.args[1]["product_ids"], ["p1", "p2"])

    def test_failure_only_adds_a_note(self):
        job = {"name": "x.mp4", "lib_edit": {"item_id": "a1", "save": False, "params": {"format": "youtube"}}}
        with mock.patch("backend.kho_video.services.kho.set_edit", side_effect=RuntimeError("hỏng")):
            bien_tap._mark_library_edit(job, Path("out.mp4"))      # không được ném lỗi
        self.assertIn("hỏng", job["note"])
        self.assertNotIn("marked", job)

    def test_non_library_jobs_are_untouched(self):
        job = {"name": "x.mp4"}
        bien_tap._mark_library_edit(job, Path("out.mp4"))
        self.assertEqual(job, {"name": "x.mp4"})


if __name__ == "__main__":
    unittest.main()
