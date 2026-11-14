"""Lưu vào Kho bằng link tải xuống do người dùng dán (start_save(url, download_url, meta)): kiểm tra link, không phân tích video,
ghi mục như video thường (có url trang video) để quy trình phía sau chạy như cũ."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.models.kho import LibrarySave
from backend.kho_video.services import kho as lib
from backend.kho_video.services import luu_vao_kho as save
from backend.tai_ve.services import snap_wc

PAGE = "https://www.youtube.com/watch?v=abc123DEFgh"
LINK = "https://rr3---sn-abc.googlevideo.com/videoplayback?expire=%d&id=o-AB&itag=18&mime=video%%2Fmp4"
META = {"title": "Phở bò Hà Nội", "channel": "Bếp nhà Lan", "channel_url": "https://www.youtube.com/@bepnhalan",
        "description": "mô tả", "duration": 61}


def _addr(ip):
    return [(2, 1, 6, "", (ip, 443))]


class CheckDownloadLinkTest(unittest.TestCase):
    def _check(self, url, ip="8.8.8.8"):
        with mock.patch.object(save.socket, "getaddrinfo", return_value=_addr(ip)):
            return save._check_download_link(url)

    def test_allowed_hosts_pass(self):
        for u in (LINK % (time.time() + 3600),
                  "https://upos-sz-mirrorcos.bilivideo.com/upgcxcode/1/2/3/12345678-1-192.mp4?deadline=%d" % (time.time() + 99),
                  "https://video.xx.fbcdn.net/o1/v/t2/f2/m69/abc.mp4", "https://dl.snapwc.com/file/abc.mp4"):
            self.assertEqual(self._check(u), u)

    def test_rejects_http_userinfo_port_and_unknown_host_with_hint(self):
        base = "/videoplayback?x=1"
        cases = {
            "http://rr3.googlevideo.com" + base: "https",
            "https://user:pw@rr3.googlevideo.com" + base: "https",
            "https://rr3.googlevideo.com:8443" + base: "https",
            "https://evil.com" + base: "LIBRARY_LINK_HOSTS",
            "https://googlevideo.com.evil.com" + base: "LIBRARY_LINK_HOSTS",
            "": "https",
        }
        for u, hint in cases.items():
            with self.assertRaises(HTTPException, msg=u) as cm:
                self._check(u)
            self.assertIn(hint, cm.exception.detail)

    def test_private_dns_and_expired_links_are_rejected(self):
        with self.assertRaises(HTTPException) as cm:
            self._check(LINK % (time.time() + 3600), ip="10.0.0.9")
        self.assertEqual(cm.exception.status_code, 400)
        with self.assertRaises(HTTPException) as cm:
            self._check(LINK % (time.time() - 60))
        self.assertIn("hết hạn", cm.exception.detail)

    def test_extra_hosts_come_from_environment_list(self):
        with mock.patch.object(save, "LINK_HOSTS", (*save.LINK_HOSTS, "cdn.example.org")):
            self.assertEqual(self._check("https://a.cdn.example.org/v.mp4"), "https://a.cdn.example.org/v.mp4")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "cần ffmpeg/ffprobe")
class SaveWithLinkTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self.mp4 = Path(self._tmp.name) / "src.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=2",
                        "-f", "lavfi", "-i", "sine=duration=2", "-shortest", "-pix_fmt", "yuv420p", str(self.mp4)], check=True)
        patches = [mock.patch.object(snap_wc, "available", return_value=False), mock.patch.object(lib, "LIBRARY_DIR", self.root),
                   mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"), mock.patch.object(lib, "_index_cache", None),
                   mock.patch.dict(lib._jobs, clear=True),
                   mock.patch.object(save.socket, "getaddrinfo", return_value=_addr("8.8.8.8"))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)

    def _start(self, link=None, meta=None):
        link = link or (LINK % (time.time() + 3600))
        with mock.patch.object(save.threading, "Thread") as thread:
            res = save.start_save(PAGE, link, META if meta is None else meta)
        return res, thread

    def _run(self, res, content=None):
        job_id = res["job_id"]
        calls = []

        def fake(url, headers, dest, job, lo, hi, **kw):
            calls.append((url, headers))
            Path(dest).write_bytes(content if content is not None else self.mp4.read_bytes())
            return Path(dest).stat().st_size

        with mock.patch.object(save, "_download_stream", side_effect=fake), \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=AssertionError("không được phân tích video")):
            save._run_job(job_id, PAGE, "YouTube", save.video_key(PAGE))
        return lib._jobs[job_id], calls

    def test_saves_like_a_normal_item_without_analysing_the_video(self):
        res, thread = self._start()
        self.assertEqual(res["status"], "started")
        self.assertEqual(thread.call_count, 1)
        job, calls = self._run(res)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(calls[0][0].startswith("https://rr3---sn-abc.googlevideo.com/"))
        self.assertEqual(calls[0][1], {})                              # YouTube: không gửi Referer của Bilibili
        item = lib.find_by_key(save.video_key(PAGE))
        self.assertEqual((item["title"], item["channel"], item["platform"]), ("Phở bò Hà Nội", "Bếp nhà Lan", "YouTube"))
        self.assertEqual(item["url"], PAGE)                            # có link trang video để mở lại và chống trùng
        self.assertEqual((item["width"], item["height"], item["ext"], item["audio_rel"]), (640, 360, "mp4", None))
        self.assertAlmostEqual(item["duration"], 2.0, delta=0.5)        # thời lượng thật của file, không phải số gửi lên
        self.assertTrue(item["thumb_rel"] and (self.root / item["thumb_rel"]).is_file())
        self.assertTrue((self.root / item["rel"]).is_file())
        # nằm trong nhóm Kho đúng như video lưu tự động: <Nền tảng>/<Kênh>/
        self.assertTrue(item["rel"].startswith("YouTube/Bếp nhà Lan/"), item["rel"])

    def test_without_any_info_title_falls_back_to_platform_and_video_id(self):
        res, _ = self._start(meta={})                                  # Tổng quan: chỉ có link, không có thông tin video
        job, _ = self._run(res)
        self.assertEqual(job["status"], "done", job.get("error"))
        item = lib.find_by_key(save.video_key(PAGE))
        self.assertEqual(item["title"], "YouTube abc123DEFgh")
        self.assertEqual(item["channel"], "")

    def test_saved_again_reports_exists_and_bilibili_gets_referer(self):
        res, _ = self._start()
        self._run(res)
        self.assertEqual(save.start_save(PAGE, LINK % (time.time() + 3600), META)["status"], "exists")
        bpage = "https://www.bilibili.com/video/BV1tmwRzdExn"
        link = "https://upos-sz-mirrorcos.bilivideo.com/upgcxcode/1/2/3/12345678-1-192.mp4?deadline=%d" % (time.time() + 600)
        with mock.patch.object(save.threading, "Thread"):
            res2 = save.start_save(bpage, link, {"title": "B"})
        seen = []

        def fake(url, headers, dest, job, lo, hi, **kw):
            seen.append(headers)
            Path(dest).write_bytes(self.mp4.read_bytes())
            return Path(dest).stat().st_size

        with mock.patch.object(save, "_download_stream", side_effect=fake):
            save._run_job(res2["job_id"], bpage, "Bilibili", save.video_key(bpage))
        self.assertEqual(seen, [{"Referer": "https://www.bilibili.com/"}])

    def test_html_instead_of_video_is_rejected_and_leaves_nothing(self):
        res, _ = self._start()
        job, _ = self._run(res, content=b"<html>het han</html>")
        self.assertEqual(job["status"], "error")
        self.assertIn("không phải video hợp lệ", job["error"])
        self.assertIsNone(lib.find_by_key(save.video_key(PAGE)))
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file() and p.suffix in (".mp4", ".part", ".jpg")], [])

    def test_bad_link_or_page_is_rejected_before_any_job_is_created(self):
        with self.assertRaises(HTTPException):
            save.start_save(PAGE, "https://evil.com/v.mp4", META)
        with self.assertRaises(HTTPException):
            save.start_save("https://evil.com/watch?v=1", LINK % (time.time() + 600), META)
        self.assertEqual(lib._jobs, {})

    def test_schema_accepts_optional_fields_and_old_body_still_works(self):
        self.assertIsNone(LibrarySave(url=PAGE).download_url)
        m = LibrarySave(url=PAGE, download_url="https://x/y.mp4", title="T", duration=12.5)
        self.assertEqual((m.download_url, m.title, m.duration), ("https://x/y.mp4", "T", 12.5))


if __name__ == "__main__":
    unittest.main()
