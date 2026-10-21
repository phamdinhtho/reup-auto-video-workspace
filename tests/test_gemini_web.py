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


CONV = "https://gemini.google.com/app/abc123xyz"


class PendingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_remember_and_forget(self):
        self.assertFalse(gemini_web.has_pending("a"))
        self.assertTrue(gemini_web._remember("a", CONV))
        self.assertEqual(gemini_web.pending_of("a")["url"], CONV)
        gemini_web._forget("a")
        self.assertFalse(gemini_web.has_pending("a"))

    def test_nothing_to_remember_without_key_or_url(self):
        self.assertFalse(gemini_web._remember(None, CONV))
        self.assertFalse(gemini_web._remember("a", ""))
        self.assertEqual(gemini_web._pending_all(), {})

    def test_old_entries_expire_and_the_list_is_capped(self):
        gemini_web._remember("old", CONV)
        with mock.patch.object(gemini_web.time, "time", return_value=gemini_web.time.time() + gemini_web.PENDING_TTL + 5):
            self.assertFalse(gemini_web.has_pending("old"))
        for n in range(gemini_web.PENDING_MAX + 3):
            gemini_web._remember(f"k{n}", CONV)
        self.assertEqual(len(gemini_web._pending_all()), gemini_web.PENDING_MAX)
        self.assertTrue(gemini_web.has_pending(f"k{gemini_web.PENDING_MAX + 2}"))
        self.assertFalse(gemini_web.has_pending("k0"))

    def test_only_conversation_addresses_are_kept(self):
        ok = {"host": "gemini.google.com", "path": "/app/abc123xyz"}
        self.assertEqual(gemini_web._conv_url(ok), CONV)
        self.assertEqual(gemini_web._conv_url({**ok, "path": "/u/1/app/abc123xyz"}), "https://gemini.google.com/u/1/app/abc123xyz")
        self.assertEqual(gemini_web._conv_url({**ok, "path": "/app"}), "")
        self.assertEqual(gemini_web._conv_url({**ok, "host": "evil.example"}), "")


class GenerateKeepsConversationTest(unittest.TestCase):
    """Một lượt tạo ảnh lỗi (chỉ có chữ, hoặc bị dừng chờ) vẫn để lại cuộc trò chuyện cho nút Kiểm tra kết quả."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stack = [
            mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json"),
            mock.patch.object(gemini_web, "_page", return_value=(mock.Mock(), "s")),
            mock.patch.object(gemini_web, "_open_chat"),
            mock.patch.object(gemini_web, "_prepare_image", return_value="eA=="),
            mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 0),
            mock.patch.object(gemini_web.chat_web, "_eval", return_value=True),
            mock.patch.object(gemini_web.chat_web, "_press_enter"),
            mock.patch.object(gemini_web.time, "sleep"),
        ]
        for p in self.stack:
            p.start()
        gemini_web._stop_for["key"] = None

    def tearDown(self):
        gemini_web._stop_for["key"] = None
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def _state(self, on_call=None):
        calls = {"n": 0}

        def fake(cdp, sid):
            calls["n"] += 1
            if on_call:
                on_call(calls["n"])
            return {"users": 0 if calls["n"] == 1 else 1, "attached": 1, "uploading": False, "host": "gemini.google.com",
                    "path": "/app/abc123xyz", "imgs": [], "text": "Creating your image"}
        return mock.patch.object(gemini_web, "_state", side_effect=fake)

    def test_text_only_answer_is_remembered(self):
        with self._state():
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertIn("Creating your image", str(cm.exception))
        self.assertIn("Kiểm tra kết quả", str(cm.exception))
        self.assertEqual(gemini_web.pending_of("a")["url"], CONV)

    def test_no_key_means_nothing_is_remembered(self):
        with self._state():
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p")
        self.assertNotIn("Kiểm tra kết quả", str(cm.exception))
        self.assertEqual(gemini_web._pending_all(), {})

    def test_check_button_stops_the_wait_but_keeps_the_conversation(self):
        def stop_later(n):
            if n == 4:
                gemini_web._stop_for["key"] = "a"
        with mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6), self._state(stop_later):
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertIn("dừng chờ", str(cm.exception))
        self.assertNotIn("bấm Kiểm tra kết quả", str(cm.exception))
        self.assertTrue(gemini_web.has_pending("a"))


class CheckResultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dst = Path(self.tmp.name) / "a.vi.jpg"
        self.stack = [
            mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json"),
            mock.patch.object(gemini_web, "_page", return_value=(mock.Mock(), "s")),
        ]
        self.open_chat = None
        for p in self.stack:
            m = p.start()
            if p.attribute == "_page":
                self.page = m
        self.open_chat_patch = mock.patch.object(gemini_web, "_open_chat")
        self.open_chat = self.open_chat_patch.start()
        gemini_web._stop_for["key"] = None

    def tearDown(self):
        self.open_chat_patch.stop()
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def test_without_a_waiting_conversation_it_says_so(self):
        with self.assertRaises(gemini_web.GeminiWebError) as cm:
            gemini_web.check_result("a", self.dst)
        self.assertIn("Không có lượt tạo ảnh nào đang chờ", str(cm.exception))
        self.page.assert_not_called()

    def test_image_found_is_saved_and_forgotten(self):
        gemini_web._remember("a", CONV)
        st = {"replies": 1, "imgs": [{"src": "https://lh3.googleusercontent.com/gg/AAA=s1024-rj"}], "text": ""}
        with mock.patch.object(gemini_web, "_read_reply", return_value=st), \
                mock.patch.object(gemini_web, "_fetch_result", return_value=b"img") as fetch, \
                mock.patch.object(gemini_web, "_save_jpeg") as save:
            r = gemini_web.check_result("a", self.dst)
        self.assertEqual(r, {"found": True})
        self.assertEqual(self.open_chat.call_args.args[2], CONV)
        self.assertEqual(fetch.call_args.args[2], "https://lh3.googleusercontent.com/gg/AAA=s1024-rj")
        save.assert_called_once_with(b"img", self.dst)
        self.assertFalse(gemini_web.has_pending("a"))

    def test_still_creating_keeps_the_conversation_for_next_time(self):
        gemini_web._remember("a", CONV)
        st = {"replies": 1, "imgs": [], "text": "Creating your image"}
        with mock.patch.object(gemini_web, "_read_reply", return_value=st), \
                mock.patch.object(gemini_web, "_save_jpeg") as save:
            r = gemini_web.check_result("a", self.dst)
        self.assertFalse(r["found"])
        self.assertIn("Creating your image", r["note"])
        save.assert_not_called()
        self.assertTrue(gemini_web.has_pending("a"))

    def test_conversation_not_readable_yet(self):
        gemini_web._remember("a", CONV)
        with mock.patch.object(gemini_web, "_read_reply", return_value={"replies": 0, "imgs": []}):
            r = gemini_web.check_result("a", self.dst)
        self.assertFalse(r["found"])
        self.assertTrue(gemini_web.has_pending("a"))

    def test_busy_window_is_a_clear_error_and_the_stop_request_is_cleared(self):
        gemini_web._remember("a", CONV)
        self.assertTrue(gemini_web._browser_lock.acquire(timeout=1))
        try:
            with mock.patch.object(gemini_web, "CHECK_QUEUE", 0.2):
                with self.assertRaises(gemini_web.GeminiWebError) as cm:
                    gemini_web.check_result("a", self.dst)
        finally:
            gemini_web._browser_lock.release()
        self.assertIn("đang bận", str(cm.exception))
        self.assertIsNone(gemini_web._stop_for["key"])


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

    def test_gemini_run_passes_the_item_id_so_the_result_can_be_checked_later(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen:
            anh_bia_viet.viet_hoa_muc("a")
        self.assertEqual(gen.call_args.kwargs.get("key"), "a")

    def test_check_result_found_saves_the_cover(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "check_result", return_value={"found": True}) as chk:
            r = anh_bia_viet.kiem_tra_ket_qua("a")
        self.assertEqual(chk.call_args.args[0], "a")
        self.assertEqual(chk.call_args.args[1].name, "a.vi.jpg")
        self.assertTrue(r["found"])
        self.assertTrue(r["has_thumb_vi"])
        self.set_vi.assert_called_once_with("a", "a.vi.jpg")

    def test_check_result_not_ready_changes_nothing(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "check_result",
                               return_value={"found": False, "note": "Gemini chưa có ảnh"}):
            r = anh_bia_viet.kiem_tra_ket_qua("a")
        self.assertEqual(r, {"found": False, "note": "Gemini chưa có ảnh", "engine": "gemini"})
        self.set_vi.assert_not_called()

    def test_check_result_error_is_a_502(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "check_result",
                               side_effect=gemini_web.GeminiWebError("Chưa đăng nhập")):
            with self.assertRaises(anh_bia_viet.LoiAnhBiaViet) as cm:
                anh_bia_viet.kiem_tra_ket_qua("a")
        self.assertEqual(cm.exception.status, 502)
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
