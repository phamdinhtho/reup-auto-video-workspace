"""Tìm kênh từ link video: dựng link kênh từ siêu dữ liệu yt-dlp (không gọi mạng, yt-dlp được thay bằng bản giả)."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException
from backend.kho_video.routes.kenh import api_profiles_resolve
from backend.kho_video.models.kho import ProfileCreate
from backend.kho_video.services import kenh


class _FakeYDL:
    info: dict = {}

    def __init__(self, opts=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        return dict(self.info)


def _resolve(platform, url, info):
    fake = type("Fake", (_FakeYDL,), {"info": info})
    with mock.patch.object(kenh.yt_dlp, "YoutubeDL", fake):
        return kenh.resolve_video_channel(platform, url)


class ResolveVideoChannelTest(unittest.TestCase):
    def test_bilibili_builds_space_link_from_uploader_id(self):
        r = _resolve("Bilibili", "https://www.bilibili.com/video/BV12buGzWEZ8/",
                     {"title": "T", "uploader": "小贝饿了", "uploader_id": "31220044", "uploader_url": None})
        self.assertEqual(r["url"], "https://space.bilibili.com/31220044")
        self.assertEqual(r["name"], "小贝饿了")

    def test_youtube_uses_channel_url(self):
        r = _resolve("YouTube", "https://youtu.be/abc", {"channel": "Kênh A", "channel_url": "https://www.youtube.com/channel/UC123"})
        self.assertEqual(r["url"], "https://www.youtube.com/channel/UC123")
        self.assertEqual(r["name"], "Kênh A")

    def test_tiktok_falls_back_to_handle(self):
        r = _resolve("TikTok", "https://www.tiktok.com/@a/video/1", {"uploader": "nguoidung", "channel": "Người Dùng"})
        self.assertEqual(r["url"], "https://www.tiktok.com/@nguoidung")

    def test_unknown_uploader_is_a_clear_error(self):
        with self.assertRaises(HTTPException) as cm:
            _resolve("Bilibili", "https://www.bilibili.com/video/BV1/", {"title": "T", "uploader": "x"})
        self.assertEqual(cm.exception.status_code, 422)

    def test_foreign_channel_link_is_rejected(self):
        with self.assertRaises(HTTPException):
            _resolve("YouTube", "https://youtu.be/abc", {"channel_url": "https://evil.example/channel/x"})


class ResolveRouteTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.file = Path(self._tmp.name) / "profiles.json"
        self._p = mock.patch.object(kenh, "PROFILES_FILE", self.file)
        self._p.start()

    def tearDown(self):
        self._p.stop()
        self._tmp.cleanup()

    def _post(self, url):
        return asyncio.run(api_profiles_resolve(ProfileCreate(url=url)))

    def test_channel_link_needs_no_network(self):
        with mock.patch("backend.kho_video.routes.kenh.resolve_video_channel") as m:
            d = self._post("https://space.bilibili.com/31220044/")
        self.assertEqual((d["kind"], d["url"], d["saved"]), ("channel", "https://space.bilibili.com/31220044", None))
        m.assert_not_called()

    def test_video_link_returns_channel_and_saved_flag(self):
        self.file.write_text(json.dumps([{"id": "p1", "platform": "Bilibili", "name": "小贝饿了", "url": "https://space.bilibili.com/31220044"}]),
                             encoding="utf-8")
        found = {"name": "小贝饿了", "url": "https://space.bilibili.com/31220044", "title": "T", "thumbnail": None}
        with mock.patch("backend.kho_video.routes.kenh.resolve_video_channel", return_value=found):
            d = self._post("https://www.bilibili.com/video/BV12buGzWEZ8/?spm_id_from=1")
        self.assertEqual((d["kind"], d["url"]), ("video", "https://space.bilibili.com/31220044"))
        self.assertEqual(d["saved"]["id"], "p1")
        self.assertEqual(d["video"]["title"], "T")

    def test_unsupported_domain_is_400(self):
        with self.assertRaises(HTTPException) as cm:
            self._post("https://example.com/video/1")
        self.assertEqual(cm.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
