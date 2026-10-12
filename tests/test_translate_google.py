"""Dịch dự phòng bằng Google Translate: gọi bằng urllib thường, chỉ nhờ yt-dlp khi lỗi kết nối."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from backend.services import translate


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def payload(text="thế hệ cũ", src="zh-CN"):
    return FakeResp(json.dumps([[[text, "老一辈", None, None, 1]], None, src]).encode())


class GoogleFallbackTest(unittest.TestCase):
    def setUp(self):
        translate._translate_cache.clear()

    def test_uses_plain_urllib(self):
        ydl = mock.Mock()
        with mock.patch.object(translate.urllib.request, "urlopen", return_value=payload()):
            out = translate._translate_one(ydl, "老一辈", "vi")
        self.assertEqual(out, {"text": "thế hệ cũ", "src": "zh-CN"})
        ydl.urlopen.assert_not_called()

    def test_http_error_is_not_retried_through_ytdlp(self):
        ydl = mock.Mock()
        err = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        with mock.patch.object(translate.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError):
                translate._translate_one(ydl, "老一辈", "vi")
        ydl.urlopen.assert_not_called()

    def test_connection_error_falls_back_to_ytdlp(self):
        ydl = mock.Mock()
        ydl.urlopen.return_value = payload("thế hệ cũ")
        with mock.patch.object(translate.urllib.request, "urlopen", side_effect=OSError("ssl")):
            out = translate._translate_one(ydl, "老一辈", "vi")
        self.assertEqual(out["text"], "thế hệ cũ")
        ydl.urlopen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
