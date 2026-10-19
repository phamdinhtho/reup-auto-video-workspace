"""Ảnh bìa tiếng Việt bằng Gemini web (services/ai/gemini_web.py) và việc chọn cách làm trong anh_bia_viet.viet_hoa_muc.
Không mở trình duyệt thật: mọi lời gọi tới trang đều được giả."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.services.ai import gemini_web, anh_bia_viet


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_off_by_default_and_needs_login_first(self):
        self.assertFalse(gemini_web.enabled())
        with self.assertRaises(HTTPException) as cm:
            gemini_web.set_enabled(True)
        self.assertEqual(cm.exception.status_code, 409)
        self.assertFalse(gemini_web.enabled())

    def test_enable_after_login(self):
        gemini_web._update_config(logged_in_at="2026-10-14T10:00:00")
        self.assertTrue(gemini_web.set_enabled(True)["enabled"])
        self.assertTrue(gemini_web.enabled())
        self.assertFalse(gemini_web.set_enabled(False)["enabled"])


class FetchResultTest(unittest.TestCase):
    SRC = "https://lh3.googleusercontent.com/gg/AAA=s1024-rj"

    def test_prefers_full_size_url(self):
        calls = []

        def load(cdp, sid, url):
            calls.append(url)
            return b"x" * 6000

        with mock.patch.object(gemini_web, "load_resource", side_effect=load):
            data = gemini_web._fetch_result(None, "s", self.SRC)
        self.assertEqual(len(data), 6000)
        self.assertEqual(calls, ["https://lh3.googleusercontent.com/gg/AAA=s0"])

    def test_falls_back_to_preview_then_screenshot(self):
        seen = []

        def load(cdp, sid, url):
            seen.append(url)
            return None

        with mock.patch.object(gemini_web, "load_resource", side_effect=load), \
                mock.patch.object(gemini_web, "_screenshot_image", return_value=b"png-bytes"):
            self.assertEqual(gemini_web._fetch_result(None, "s", self.SRC), b"png-bytes")
        self.assertEqual(seen, ["https://lh3.googleusercontent.com/gg/AAA=s0", self.SRC])

    def test_blob_image_is_read_from_canvas_first(self):
        with mock.patch.object(gemini_web, "_canvas_image", return_value=b"p" * 6000) as canvas, \
                mock.patch.object(gemini_web, "load_resource") as load:
            data = gemini_web._fetch_result(None, "s", "blob:https://gemini.google.com/1234-abcd")
        self.assertEqual(len(data), 6000)
        canvas.assert_called_once()
        load.assert_not_called()

    def test_blob_url_never_gets_a_size_suffix(self):
        seen = []

        def load(cdp, sid, url):
            seen.append(url)
            return None

        with mock.patch.object(gemini_web, "_canvas_image", return_value=None), \
                mock.patch.object(gemini_web, "load_resource", side_effect=load), \
                mock.patch.object(gemini_web, "_screenshot_image", return_value=None):
            with self.assertRaises(gemini_web.GeminiWebError):
                gemini_web._fetch_result(None, "s", "blob:https://gemini.google.com/1234-abcd")
        self.assertEqual(seen, ["blob:https://gemini.google.com/1234-abcd"])

    def test_nothing_works_is_a_clear_error(self):
        with mock.patch.object(gemini_web, "load_resource", return_value=None), \
                mock.patch.object(gemini_web, "_screenshot_image", return_value=None):
            with self.assertRaises(gemini_web.GeminiWebError):
                gemini_web._fetch_result(None, "s", self.SRC)


class ImageIoTest(unittest.TestCase):
    def test_prepare_and_save_roundtrip(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "c.jpg"
            Image.new("RGB", (3000, 1500), (200, 30, 30)).save(src, "JPEG")
            b64 = gemini_web._prepare_image(src)
            self.assertTrue(b64)
            buf = io.BytesIO()
            Image.new("RGBA", (40, 20), (0, 0, 0, 128)).save(buf, "PNG")
            dst = Path(d) / "out" / "c.vi.jpg"
            gemini_web._save_jpeg(buf.getvalue(), dst)
            with Image.open(dst) as out:
                self.assertEqual(out.format, "JPEG")

    def test_garbage_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(gemini_web.GeminiWebError):
                gemini_web._save_jpeg(b"not an image", Path(d) / "x.jpg")


class LocalizeEngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib_dir = Path(self.tmp.name)
        self.src = self.lib_dir / "a.jpg"
        self.src.write_bytes(b"\xff\xd8\xff")
        self.stack = [
            mock.patch.object(anh_bia_viet.kho, "get_item", return_value={"id": "a"}),
            mock.patch.object(anh_bia_viet.kho, "_thumb_path", return_value=self.src),
            mock.patch.object(anh_bia_viet.kho, "LIBRARY_DIR", self.lib_dir),
            mock.patch.object(anh_bia_viet.kho, "set_thumb_vi"),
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
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen, \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa") as ocr:
            r = anh_bia_viet.viet_hoa_muc("a")
        gen.assert_called_once()
        self.assertEqual(gen.call_args.args[0], self.src)
        self.assertEqual(gen.call_args.args[1].name, "a.vi.jpg")
        ocr.assert_not_called()
        self.assertEqual(r["engine"], "gemini")
        self.assertTrue(r["has_thumb_vi"])
        self.set_vi.assert_called_once_with("a", "a.vi.jpg")

    def test_gemini_error_is_reported_without_falling_back(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover",
                                  side_effect=gemini_web.GeminiWebError("Gemini hết lượt")), \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa") as ocr:
            with self.assertRaises(anh_bia_viet.LoiAnhBiaViet) as cm:
                anh_bia_viet.viet_hoa_muc("a")
        self.assertEqual(cm.exception.status, 502)
        self.assertIn("hết lượt", str(cm.exception))
        ocr.assert_not_called()
        self.set_vi.assert_not_called()

    def test_gemini_off_uses_ocr(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=False), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen, \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "san_sang", return_value=(True, "")), \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa", return_value={"phrases": [], "skipped": 0}) as ocr:
            r = anh_bia_viet.viet_hoa_muc("a")
        gen.assert_not_called()
        ocr.assert_called_once()
        self.assertEqual(r["engine"], "ocr")


if __name__ == "__main__":
    unittest.main()
