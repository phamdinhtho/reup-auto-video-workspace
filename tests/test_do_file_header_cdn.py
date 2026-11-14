"""`_do_file` (ffprobe) với link CDN: phải gửi cùng header như ffmpeg, nếu không CDN Bilibili từ chối và Quy trình 2 báo
"Không đọc được file" khi ghép clip Bilibili (đã gặp 26/10/2026)."""

import json
import subprocess
import unittest
from unittest import mock

from backend.he_thong.services import co_so_tac_vu

FAKE_PROBE = json.dumps({"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920}],
                         "format": {"duration": "10.0"}})
CDN = "https://upos-sz-mirror08c.bilivideo.com/upgcxcode/x/1-1-30080.m4s?deadline=1"


def _run(nguon, header=None):
    chay = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=FAKE_PROBE, stderr=""))
    with mock.patch.object(co_so_tac_vu.subprocess, "run", chay), \
         mock.patch.object(co_so_tac_vu, "header_cho_url", return_value=header or {}):
        co_so_tac_vu._do_file(nguon)
    return [str(x) for x in chay.call_args.args[0]]


class DoFileHeaderTest(unittest.TestCase):
    def test_link_gets_user_agent_reconnect_and_registered_headers(self):
        cmd = _run(CDN, {"Referer": "https://www.bilibili.com/", "User-Agent": "bo-qua"})
        self.assertIn("-user_agent", cmd)
        self.assertIn("-reconnect", cmd)
        headers = cmd[cmd.index("-headers") + 1]
        self.assertIn("Referer: https://www.bilibili.com/\r\n", headers)
        self.assertNotIn("bo-qua", headers)                   # User-Agent đã đi qua -user_agent
        self.assertEqual(cmd[-1], CDN)                        # tuỳ chọn đầu vào đứng trước nguồn

    def test_local_file_has_no_network_options(self):
        cmd = _run(r"D:\data\clip.mp4")
        self.assertNotIn("-user_agent", cmd)
        self.assertNotIn("-headers", cmd)
        self.assertEqual(cmd[-1], r"D:\data\clip.mp4")


if __name__ == "__main__":
    unittest.main()
