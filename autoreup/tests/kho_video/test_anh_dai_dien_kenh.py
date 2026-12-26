"""Avatar của kênh Bilibili: lấy qua API thẻ người dùng và bổ sung cho kênh đã lưu còn thiếu (không gọi mạng thật)."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.routes.kenh import api_profiles_refresh
from backend.tai_ve.services import kham_pha
from backend.kho_video.services import kenh


def _card(face="http://i1.hdslb.com/bfs/face/abc.jpg", name="小贝饿了"):
    return {"card": {"mid": "31220044", "name": name, "face": face}}


class BilibiliProfileInfoTest(unittest.TestCase):
    def setUp(self):
        kham_pha._bili_cache.clear()
        self._p = [mock.patch.object(kham_pha, "BILIBILI_PERSIST", False), mock.patch.object(kham_pha, "_bili_loaded", True),
                   mock.patch.object(kham_pha, "BILIBILI_MIN_GAP", 0)]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        kham_pha._bili_cache.clear()

    def test_face_is_upgraded_to_https_and_name_returned(self):
        with mock.patch.object(kham_pha, "_bilibili_json", return_value=_card()) as call, \
                mock.patch.object(kham_pha, "bilibili_cookie", return_value="buvid3=A"):
            info = kenh.fetch_profile_info("Bilibili", "https://space.bilibili.com/31220044")
        self.assertEqual(info, {"name": "小贝饿了", "avatar": "https://i1.hdslb.com/bfs/face/abc.jpg"})
        self.assertIn("web-interface/card?mid=31220044", call.call_args.args[1])

    def test_second_call_uses_the_cache(self):
        with mock.patch.object(kham_pha, "_bilibili_json", return_value=_card()) as call, \
                mock.patch.object(kham_pha, "bilibili_cookie", return_value=""):
            kenh.fetch_profile_info("Bilibili", "https://space.bilibili.com/31220044")
            kenh.fetch_profile_info("Bilibili", "https://space.bilibili.com/31220044")
        self.assertEqual(call.call_count, 1)

    def test_blocked_gives_empty_info_not_an_error(self):
        with mock.patch.object(kham_pha, "_bilibili_json", side_effect=kham_pha.BilibiliBlocked("412")), \
                mock.patch.object(kham_pha, "bilibili_cookie", return_value=""):
            self.assertEqual(kenh.fetch_profile_info("Bilibili", "https://space.bilibili.com/31220044"), {})

    def test_bad_link_gives_empty_info(self):
        self.assertEqual(kenh.fetch_profile_info("Bilibili", "https://space.bilibili.com/abc"), {})


class RefreshRouteTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.file = Path(self._tmp.name) / "profiles.json"
        self._p = mock.patch.object(kenh, "PROFILES_FILE", self.file)
        self._p.start()

    def tearDown(self):
        self._p.stop()
        self._tmp.cleanup()

    def _save(self, rows):
        self.file.write_text(json.dumps(rows), encoding="utf-8")

    def _saved(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_fills_avatar_and_replaces_placeholder_name(self):
        self._save([{"id": "p1", "platform": "Bilibili", "name": "31220044", "url": "https://space.bilibili.com/31220044", "avatar": None}])
        with mock.patch("backend.kho_video.routes.kenh.fetch_profile_info",
                        return_value={"name": "小贝饿了", "avatar": "https://i1.hdslb.com/bfs/face/abc.jpg"}):
            out = asyncio.run(api_profiles_refresh("p1"))
        self.assertEqual(out["avatar"], "https://i1.hdslb.com/bfs/face/abc.jpg")
        self.assertEqual(out["name"], "小贝饿了")
        self.assertEqual(self._saved()[0]["avatar"], "https://i1.hdslb.com/bfs/face/abc.jpg")

    def test_keeps_a_name_the_user_already_has(self):
        self._save([{"id": "p1", "platform": "Bilibili", "name": "Tên tôi đặt", "url": "https://space.bilibili.com/31220044", "avatar": None}])
        with mock.patch("backend.kho_video.routes.kenh.fetch_profile_info",
                        return_value={"name": "小贝饿了", "avatar": "https://i1.hdslb.com/x.jpg"}):
            out = asyncio.run(api_profiles_refresh("p1"))
        self.assertEqual(out["name"], "Tên tôi đặt")

    def test_nothing_changes_when_info_is_empty_or_not_https(self):
        self._save([{"id": "p1", "platform": "Bilibili", "name": "N", "url": "https://space.bilibili.com/31220044", "avatar": None}])
        for info in ({}, {"avatar": "http://insecure.example/a.jpg"}):
            with mock.patch("backend.kho_video.routes.kenh.fetch_profile_info", return_value=info):
                out = asyncio.run(api_profiles_refresh("p1"))
            self.assertIsNone(out["avatar"])

    def test_existing_avatar_skips_network(self):
        self._save([{"id": "p1", "platform": "Bilibili", "name": "N", "url": "https://space.bilibili.com/31220044",
                     "avatar": "https://i1.hdslb.com/old.jpg"}])
        with mock.patch("backend.kho_video.routes.kenh.fetch_profile_info") as f:
            out = asyncio.run(api_profiles_refresh("p1"))
        f.assert_not_called()
        self.assertEqual(out["avatar"], "https://i1.hdslb.com/old.jpg")

    def test_unknown_profile_is_404(self):
        self._save([])
        with self.assertRaises(HTTPException) as cm:
            asyncio.run(api_profiles_refresh("khong-co"))
        self.assertEqual(cm.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
