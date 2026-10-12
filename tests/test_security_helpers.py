"""Kiểm tra các hàm thuần liên quan an ninh và chống trùng: whitelist domain, đường dẫn trong Kho, tên file, khoá video."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.services import library
from backend.services.platforms import detect_platform


class DetectPlatformTest(unittest.TestCase):
    def test_supported_hosts(self):
        cases = {
            "https://www.youtube.com/watch?v=abc": "YouTube",
            "https://youtu.be/abc": "YouTube",
            "https://m.youtube.com/shorts/abc": "YouTube",
            "https://vm.tiktok.com/xyz": "TikTok",
            "https://fb.watch/x": "Facebook",
            "https://www.douyin.com/video/1": "Douyin",
            "https://b23.tv/abc": "Bilibili",
            "HTTPS://WWW.YOUTUBE.COM/": "YouTube",            # scheme/host không phân biệt hoa thường
        }
        for url, platform in cases.items():
            self.assertEqual(detect_platform(url), platform, url)

    def test_lookalike_and_internal_hosts_rejected(self):
        for url in (
            "https://evil.com/youtube.com",                    # domain nằm trong path
            "https://youtube.com.evil.com/",                   # domain hỗ trợ làm tiền tố
            "https://notyoutube.com/",                         # trùng đuôi nhưng không phải subdomain
            "https://youtube.com@evil.com/",                   # userinfo đánh lừa
            "http://127.0.0.1/",
            "http://localhost:8000/api/library",
            "http://169.254.169.254/latest/meta-data/",
        ):
            self.assertIsNone(detect_platform(url), url)

    def test_non_http_schemes_and_junk_rejected(self):
        for url in ("ftp://youtube.com/", "file:///etc/passwd", "javascript:alert(1)", "youtube.com/watch?v=abc", ""):
            self.assertIsNone(detect_platform(url), url)


class VideoKeyTest(unittest.TestCase):
    def test_different_youtube_forms_share_one_key(self):
        forms = ("https://www.youtube.com/watch?v=abc123", "https://youtu.be/abc123",
                 "https://m.youtube.com/watch?v=abc123&t=30s", "https://www.youtube.com/shorts/abc123")
        self.assertEqual({library.video_key(u) for u in forms}, {"youtube:abc123"})

    def test_tiktok_ignores_query_and_user(self):
        self.assertEqual(library.video_key("https://www.tiktok.com/@nguoidung/video/7311?lang=vi"), "tiktok:7311")

    def test_facebook_watch_keeps_v_param(self):
        self.assertEqual(library.video_key("https://www.facebook.com/watch/?v=999"), "facebook.com/watch?v=999")

    def test_different_videos_get_different_keys(self):
        self.assertNotEqual(library.video_key("https://youtu.be/aaa"), library.video_key("https://youtu.be/bbb"))


class SafeNameTest(unittest.TestCase):
    def test_removes_separators_and_traversal(self):
        for text in ("a/b\\c:d", "../../etc/passwd", "///", "con?*<>|"):
            name = library._safe_name(text, "du-phong")
            for bad in ("/", "\\", ":", "?", "*", "<", ">", "|"):
                self.assertNotIn(bad, name, text)
            self.assertFalse(name.startswith("."), text)       # không ra tên kiểu ".." hay ".hidden"

    def test_keeps_vietnamese_and_drops_emoji(self):
        self.assertEqual(library._safe_name("Phở bò Hà Nội", "x"), "Phở bò Hà Nội")
        self.assertEqual(library._safe_name("Hay 😀 quá", "x"), "Hay quá")

    def test_never_empty_and_respects_max_len(self):
        self.assertEqual(library._safe_name("", "du-phong"), "du-phong")
        self.assertEqual(library._safe_name("😀😀", "du-phong"), "du-phong")
        self.assertLessEqual(len(library._safe_name("a" * 500, "x", 30)), 30)


class InsideLibraryTest(unittest.TestCase):
    def test_only_paths_under_library_dir_are_inside(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "kho"
            root.mkdir()
            with mock.patch.object(library, "LIBRARY_DIR", root):
                self.assertTrue(library._inside(root / "YouTube" / "Kenh" / "v.mp4"))
                self.assertFalse(library._inside(root / ".." / "ngoai.mp4"))
                self.assertFalse(library._inside(Path(tmp) / "kho-khac" / "v.mp4"))   # chung tiền tố tên nhưng khác thư mục

    def test_file_path_of_item_pointing_outside_is_treated_as_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "kho"
            root.mkdir()
            (Path(tmp) / "bi-mat.txt").write_text("x", encoding="utf-8")
            with mock.patch.object(library, "LIBRARY_DIR", root):
                self.assertFalse(library._file_path({"rel": "../bi-mat.txt"}).is_file())


if __name__ == "__main__":
    unittest.main()
