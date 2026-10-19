"""Link tải trực tiếp của CDN Bilibili (người dùng dán thẳng): nhận diện chặt, chống SSRF, hạn link, lưu vào Kho."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.services.kho_video import kho as lib
from backend.services.kho_video import luu_vao_kho as save
from backend.services.tai_ve import snap_wc

GOOD = ("https://upos-sz-mirrorcos.bilivideo.com/upgcxcode/37/94/39208749437/39208749437-1-192.mp4"
        "?e=abc&og=hw&mid=0&gen=playurlv3&deadline={deadline}&platform=html5&upsig=xyz&uparams=e,og,mid,gen,deadline,platform")


def good(deadline=None):
    return GOOD.format(deadline=deadline if deadline is not None else int(time.time()) + 7200)


class CdnVideoIdTest(unittest.TestCase):
    def test_accepts_bilibili_cdn_mp4_and_returns_numeric_id(self):
        self.assertEqual(lib.cdn_video_id(good()), "39208749437")
        self.assertEqual(lib.cdn_video_id("https://upos-hz-mirrorakam.akamaized.net/upgcxcode/1/2/123456789/123456789-1-64.mp4?a=b"), "123456789")
        self.assertEqual(lib.video_key(good()), "bilibili:cdn:39208749437")

    def test_rejects_other_hosts_schemes_and_shapes(self):
        base = "/upgcxcode/37/94/39208749437/39208749437-1-192.mp4"
        bad = [
            "http://upos-sz-mirrorcos.bilivideo.com" + base,                       # không https
            "https://evil.com" + base,
            "https://bilivideo.com.evil.com" + base,                               # tên miền đánh lừa
            "https://evil.com/bilivideo.com" + base,
            "https://127.0.0.1" + base, "https://localhost" + base, "https://10.0.0.5" + base,
            "https://user:pw@upos-sz-mirrorcos.bilivideo.com" + base,
            "https://upos-sz-mirrorcos.bilivideo.com:8443" + base,
            "https://upos-sz-mirrorcos.bilivideo.com/other/path.mp4",              # không phải /upgcxcode/...
            "https://upos-sz-mirrorcos.bilivideo.com/upgcxcode/1/2/3/3-1-192.m4s", # luồng DASH không có tiếng
            "https://www.akamaized.net" + base,                                    # akamaized chung chung
            "", "không phải link",
        ]
        for u in bad:
            self.assertIsNone(lib.cdn_video_id(u), u)
        self.assertNotEqual(lib.video_key("https://www.bilibili.com/video/BV1tmwRzdExn"), "bilibili:cdn:None")


class CheckCdnLinkTest(unittest.TestCase):
    def _addr(self, ip):
        return [(2, 1, 6, "", (ip, 443))]

    def test_valid_link_passes_and_gets_platform_and_key(self):
        with mock.patch.object(save.socket, "getaddrinfo", return_value=self._addr("203.0.113.9")), \
                mock.patch("ipaddress.IPv4Address.is_global", True):
            self.assertEqual(save._check_link(good()), ("Bilibili", "bilibili:cdn:39208749437"))

    def test_expired_link_is_rejected_with_a_clear_message(self):
        with mock.patch.object(save.socket, "getaddrinfo", return_value=self._addr("8.8.8.8")):
            with self.assertRaises(HTTPException) as cm:
                save._check_link(good(deadline=int(time.time()) - 5))
        self.assertEqual(cm.exception.status_code, 422)
        self.assertIn("hết hạn", cm.exception.detail)

    def test_private_resolution_is_rejected_as_ssrf(self):
        for ip in ("127.0.0.1", "10.1.2.3", "192.168.1.9", "169.254.169.254"):
            with mock.patch.object(save.socket, "getaddrinfo", return_value=self._addr(ip)):
                with self.assertRaises(HTTPException, msg=ip) as cm:
                    save._check_link(good())
            self.assertEqual(cm.exception.status_code, 400)

    def test_mixed_public_and_private_answers_are_rejected(self):
        both = self._addr("8.8.8.8") + self._addr("127.0.0.1")
        with mock.patch.object(save.socket, "getaddrinfo", return_value=both):
            with self.assertRaises(HTTPException):
                save._check_link(good())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "cần ffmpeg/ffprobe")
class RunCdnJobTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self.mp4 = Path(self._tmp.name) / "src.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=10:duration=2",
                        "-f", "lavfi", "-i", "sine=duration=2", "-shortest", "-pix_fmt", "yuv420p", str(self.mp4)], check=True)
        patches = [mock.patch.object(snap_wc, "available", return_value=False), mock.patch.object(lib, "LIBRARY_DIR", self.root),
                   mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"), mock.patch.object(lib, "_index_cache", None),
                   mock.patch.dict(lib._jobs, clear=True),
                   mock.patch.object(save.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", 443))])]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)

    def _run(self, url, title="", content=None):
        platform, key = save._check_link(url)
        job_id, _ = save._new_job(url, platform, key, title)

        def fake(url_, headers, dest, job, lo, hi, **kw):
            self.assertEqual(headers, {"Referer": "https://www.bilibili.com/"})      # Referer do server đặt, không lấy từ người dùng
            Path(dest).write_bytes(content if content is not None else self.mp4.read_bytes())
            return Path(dest).stat().st_size

        with mock.patch.object(save, "_download_stream", side_effect=fake):
            save._run_job(job_id, url, platform, key)
        return lib._jobs[job_id], key

    def test_saves_valid_video_with_title_hint_and_real_size(self):
        job, key = self._run(good(), "Món ăn đêm Tây An")
        self.assertEqual(job["status"], "done", job.get("error"))
        item = lib.find_by_key(key)
        self.assertEqual((item["title"], item["platform"], item["channel"]), ("Món ăn đêm Tây An", "Bilibili", "Link tải trực tiếp"))
        self.assertEqual((item["width"], item["height"], item["ext"], item["audio_rel"]), (360, 640, "mp4", None))
        self.assertAlmostEqual(item["duration"], 2.0, delta=0.5)
        self.assertEqual(item["url"], "")                     # link đã ký có hạn, không lưu vào chỉ mục
        self.assertTrue((self.root / item["rel"]).is_file() and item["has_thumb" if False else "thumb_rel"])

    def test_default_title_uses_numeric_id_and_duplicate_is_detected(self):
        job, key = self._run(good())
        self.assertEqual(lib.find_by_key(key)["title"], "Bilibili 39208749437")
        self.assertIsNotNone(lib.find_by_key(save.video_key(good())))   # cùng mã số: lần dán lại báo "đã có"

    def test_non_video_content_is_rejected_and_leaves_no_file(self):
        job, key = self._run(good(), content=b"<html>link het han</html>")
        self.assertEqual(job["status"], "error")
        self.assertIn("không phải video hợp lệ", job["error"])
        self.assertIsNone(lib.find_by_key(key))
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file() and p.suffix in (".mp4", ".part")], [])

    def test_batch_line_with_title_passes_title_to_the_job(self):
        with mock.patch.object(save.threading, "Thread") as thread:
            res = save.start_batch([f"{good()} Tiêu đề do người dùng đặt", "https://evil.com/x.mp4"])
        self.assertEqual([r["status"] for r in res], ["started", "error"])
        job = lib._jobs[res[0]["job_id"]]
        self.assertEqual(job["title_hint"], "Tiêu đề do người dùng đặt")
        self.assertEqual(thread.call_count, 1)


if __name__ == "__main__":
    unittest.main()
