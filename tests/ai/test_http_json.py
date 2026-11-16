"""`dich._http_json` (gọi API của nhà cung cấp AI qua API key): urllib thường trước, chỉ nhờ yt-dlp khi lỗi kết nối.
Trước 16/11/2026 kiểm qua hàm dịch Google Translate (`_translate_one`), đã gỡ cùng Google Translate."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from backend.ai.services import dich


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def payload(data=None):
    return FakeResp(json.dumps(data if data is not None else {"data": [{"id": "gemini-2.5-flash"}]}).encode())


class HttpJsonTest(unittest.TestCase):
    URL = "https://example.invalid/v1/models"

    def test_uses_plain_urllib(self):
        ydl = mock.Mock()
        with mock.patch.object(dich.urllib.request, "urlopen", return_value=payload()):
            out = dich._http_json(ydl, self.URL)
        self.assertEqual(out, {"data": [{"id": "gemini-2.5-flash"}]})
        ydl.urlopen.assert_not_called()

    def test_http_error_is_not_retried_through_ytdlp(self):
        ydl = mock.Mock()
        err = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        with mock.patch.object(dich.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError):
                dich._http_json(ydl, self.URL)
        ydl.urlopen.assert_not_called()

    def test_connection_error_falls_back_to_ytdlp(self):
        ydl = mock.Mock()
        ydl.urlopen.return_value = payload({"ok": True})
        with mock.patch.object(dich.urllib.request, "urlopen", side_effect=OSError("ssl")):
            out = dich._http_json(ydl, self.URL)
        self.assertEqual(out, {"ok": True})
        ydl.urlopen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
