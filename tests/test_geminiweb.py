"""Ảnh bìa tiếng Việt bằng Gemini web (services/geminiweb.py) và việc chọn cách làm trong thumbvi.localize_item.
Không mở trình duyệt thật: mọi lời gọi tới trang đều được giả."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.services import geminiweb, thumbvi


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(geminiweb, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_off_by_default_and_needs_login_first(self):
        self.assertFalse(geminiweb.enabled())
        with self.assertRaises(HTTPException) as cm:
            geminiweb.set_enabled(True)
        self.assertEqual(cm.exception.status_code, 409)
        self.assertFalse(geminiweb.enabled())

    def test_enable_after_login(self):
        geminiweb._update_config(logged_in_at="2026-10-14T10:00:00")
        self.assertTrue(geminiweb.set_enabled(True)["enabled"])
        self.assertTrue(geminiweb.enabled())
        self.assertFalse(geminiweb.set_enabled(False)["enabled"])


class FetchResultTest(unittest.TestCase):
    SRC = "https://lh3.googleusercontent.com/gg/AAA=s1024-rj"

    def test_prefers_full_size_url(self):
        calls = []

        def load(cdp, sid, url):
            calls.append(url)
            return b"x" * 6000

        with mock.patch.object(geminiweb, "load_resource", side_effect=load):
            data = geminiweb._fetch_result(None, "s", self.SRC)
        self.assertEqual(len(data), 6000)
        self.assertEqual(calls, ["https://lh3.googleusercontent.com/gg/AAA=s0"])

    def test_falls_back_to_preview_then_screenshot(self):
        seen = []

        def load(cdp, sid, url):
            seen.append(url)
            return None

        with mock.patch.object(geminiweb, "load_resource", side_effect=load), \
                mock.patch.object(geminiweb, "_screenshot_image", return_value=b"png-bytes"):
            self.assertEqual(geminiweb._fetch_result(None, "s", self.SRC), b"png-bytes")
        self.assertEqual(seen, ["https://lh3.googleusercontent.com/gg/AAA=s0", self.SRC])

    def test_blob_image_is_read_from_canvas_first(self):
        with mock.patch.object(geminiweb, "_canvas_image", return_value=b"p" * 6000) as canvas, \
                mock.patch.object(geminiweb, "load_resource") as load:
            data = geminiweb._fetch_result(None, "s", "blob:https://gemini.google.com/1234-abcd")
        self.assertEqual(len(data), 6000)
        canvas.assert_called_once()
        load.assert_not_called()

    def test_blob_url_never_gets_a_size_suffix(self):
        seen = []

        def load(cdp, sid, url):
            seen.append(url)
            return None

        with mock.patch.object(geminiweb, "_canvas_image", return_value=None), \
                mock.patch.object(geminiweb, "load_resource", side_effect=load), \
                mock.patch.object(geminiweb, "_screenshot_image", return_value=None):
            with self.assertRaises(geminiweb.GeminiWebError):
                geminiweb._fetch_result(None, "s", "blob:https://gemini.google.com/1234-abcd")
        self.assertEqual(seen, ["blob:https://gemini.google.com/1234-abcd"])

    def test_nothing_works_is_a_clear_error(self):
        with mock.patch.object(geminiweb, "load_resource", return_value=None), \
                mock.patch.object(geminiweb, "_screenshot_image", return_value=None):
            with self.assertRaises(geminiweb.GeminiWebError):
                geminiweb._fetch_result(None, "s", self.SRC)


class ImageIoTest(unittest.TestCase):
    def test_prepare_and_save_roundtrip(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "c.jpg"
            Image.new("RGB", (3000, 1500), (200, 30, 30)).save(src, "JPEG")
            b64 = geminiweb._prepare_image(src)
            self.assertTrue(b64)
            buf = io.BytesIO()
            Image.new("RGBA", (40, 20), (0, 0, 0, 128)).save(buf, "PNG")
            dst = Path(d) / "out" / "c.vi.jpg"
            geminiweb._save_jpeg(buf.getvalue(), dst)
            with Image.open(dst) as out:
                self.assertEqual(out.format, "JPEG")

    def test_garbage_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(geminiweb.GeminiWebError):
                geminiweb._save_jpeg(b"not an image", Path(d) / "x.jpg")


class LocalizeEngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib_dir = Path(self.tmp.name)
        self.src = self.lib_dir / "a.jpg"
        self.src.write_bytes(b"\xff\xd8\xff")
        self.stack = [
            mock.patch.object(thumbvi.lib, "get_item", return_value={"id": "a"}),
            mock.patch.object(thumbvi.lib, "_thumb_path", return_value=self.src),
            mock.patch.object(thumbvi.lib, "LIBRARY_DIR", self.lib_dir),
            mock.patch.object(thumbvi.lib, "set_thumb_vi"),
        ]
        self.set_vi = None
        for p in self.stack:
            m = p.start()
            if p.attribute == "set_thumb_vi":
                self.set_vi = m

    def tearDown(self):
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def test_gemini_on_uses_gemini_only(self):
        with mock.patch.object(thumbvi.geminiweb, "enabled", return_value=True), \
                mock.patch.object(thumbvi.geminiweb, "generate_cover") as gen, \
                mock.patch.object(thumbvi.thumbtext, "localize") as ocr:
            r = thumbvi.localize_item("a")
        gen.assert_called_once()
        self.assertEqual(gen.call_args.args[0], self.src)
        self.assertEqual(gen.call_args.args[1].name, "a.vi.jpg")
        ocr.assert_not_called()
        self.assertEqual(r["engine"], "gemini")
        self.assertTrue(r["has_thumb_vi"])
        self.set_vi.assert_called_once_with("a", "a.vi.jpg")

    def test_gemini_error_is_reported_without_falling_back(self):
        with mock.patch.object(thumbvi.geminiweb, "enabled", return_value=True), \
                mock.patch.object(thumbvi.geminiweb, "generate_cover",
                                  side_effect=geminiweb.GeminiWebError("Gemini hết lượt")), \
                mock.patch.object(thumbvi.thumbtext, "localize") as ocr:
            with self.assertRaises(thumbvi.ThumbViError) as cm:
                thumbvi.localize_item("a")
        self.assertEqual(cm.exception.status, 502)
        self.assertIn("hết lượt", str(cm.exception))
        ocr.assert_not_called()
        self.set_vi.assert_not_called()

    def test_gemini_off_uses_ocr(self):
        with mock.patch.object(thumbvi.geminiweb, "enabled", return_value=False), \
                mock.patch.object(thumbvi.geminiweb, "generate_cover") as gen, \
                mock.patch.object(thumbvi.thumbtext, "available", return_value=(True, "")), \
                mock.patch.object(thumbvi.thumbtext, "localize", return_value={"phrases": [], "skipped": 0}) as ocr:
            r = thumbvi.localize_item("a")
        gen.assert_not_called()
        ocr.assert_called_once()
        self.assertEqual(r["engine"], "ocr")


if __name__ == "__main__":
    unittest.main()
