"""Kiểm tra luồng lưu video (library_save) và crawl kênh (library_crawl) với mạng/yt-dlp được thay bằng mock."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.services import kho as lib
from backend.kho_video.services import crawl_kenh as crawl
from backend.kho_video.services import luu_vao_kho as save
from backend.kho_video.services import kenh
from backend.tai_ve.services import snap_wc
from backend.tai_ve.services.phan_tich_video import LOI_CHI_THANH_VIEN


def _data(**kw):
    base = {"title": "Phở bò ngon", "channel": "Kênh A", "direct_url": "https://cdn.example/v.mp4", "ext": "mp4",
            "thumbnail": "", "duration": 12, "download_height": 720, "description": "mô tả", "_dl": {}}
    base.update(kw)
    return base


def _fake_download(url, headers, dest, job, lo, hi, **kw):
    Path(dest).write_bytes(b"x" * 100)
    job["percent"] = hi
    return 100


class _LibraryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        patches = [mock.patch.object(snap_wc, "available", return_value=False),     # không bao giờ mở trình duyệt thật khi chạy test
                   mock.patch.object(save, "_thoi_luong_luong", return_value=None),   # không ffprobe link CDN giả qua mạng (kiểm file cụt trước khi tải)
                   mock.patch.object(save, "TAT_SNAPWC_TAM", False),                 # các test snapwc kiểm tra đường đó như khi bật
                   mock.patch.object(lib, "LIBRARY_DIR", self.root),
                   mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                   mock.patch.object(lib, "_index_cache", None),
                   mock.patch.dict(lib._jobs, clear=True),
                   mock.patch.dict(crawl._crawls, clear=True)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)

    def _save_item(self, item_id, key, rel="YouTube/K/v.mp4", **extra):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
        items = lib._load_index()
        items.append({"id": item_id, "key": key, "url": "https://youtu.be/" + item_id, "title": "T", "rel": rel,
                      "ext": "mp4", "added_at": "2026-10-01T00:00:00", **extra})
        lib._save_index(items)


class RunJobTest(_LibraryCase):
    def _start(self, url="https://youtu.be/abc"):
        platform, key = save._check_link(url)
        job_id, reused = save._new_job(url, platform, key)
        self.assertFalse(reused)
        return job_id, url, platform, key

    def test_direct_download_saves_file_and_index_entry(self):
        job_id, url, platform, key = self._start()
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data())), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key, profile_id="p1")
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        item = lib.find_by_key("youtube:abc")
        self.assertIsNotNone(item)
        self.assertEqual((item["profile_id"], item["ext"], item["size"]), ("p1", "mp4", 100))
        self.assertTrue((self.root / item["rel"]).is_file())
        self.assertTrue(item["rel"].startswith("YouTube/Kênh A/"))
        self.assertEqual([p.name for p in self.root.rglob("*.part")], [])          # không còn file dở

    def test_real_file_size_is_stored_and_beats_analysis_height(self):
        job_id, url, platform, key = self._start()
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data(download_height=720))), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(lib, "probe_size", return_value=(854, 480)):
            save._run_job(job_id, url, platform, key)
        item = lib.find_by_key("youtube:abc")
        self.assertEqual((item["width"], item["height"]), (854, 480))
        self.assertEqual((lib.public_item(item)["width"], lib.public_item(item)["height"]), (854, 480))

    def test_library_uses_its_own_fps_limit_and_stores_fps(self):
        job_id, url, platform, key = self._start()
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data(download_fps=30))) as analyze, \
                mock.patch.object(save, "KHO_FPS_TOI_DA", 30), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        analyze.assert_called_once_with(url, 30, uu_tien_hd=True)       # mức riêng của Kho, không dùng MAX_FPS của tab Tải video
        self.assertEqual(lib.public_item(lib.find_by_key("youtube:abc"))["fps"], 30)

    def test_expired_link_during_long_download_reanalyzes_once_and_retries(self):
        job_id, url, platform, key = self._start()

        class LinkHetHan(Exception):
            status = 403

        goi = []

        def tai(u, headers, dest, job, lo, hi, **kw):
            goi.append(u)
            if u == "https://cdn.example/cu.mp4":
                raise LinkHetHan()
            return _fake_download(u, headers, dest, job, lo, hi)

        lan_phan_tich = [_data(direct_url="https://cdn.example/cu.mp4"), _data(direct_url="https://cdn.example/moi.mp4")]
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=[("YouTube", d) for d in lan_phan_tich]) as analyze, \
                mock.patch.object(save, "_download_stream", side_effect=tai), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        self.assertEqual(analyze.call_count, 2)
        self.assertEqual(goi, ["https://cdn.example/cu.mp4", "https://cdn.example/moi.mp4"])
        self.assertEqual([p.name for p in self.root.rglob("*.part")], [])

    def test_refresh_callback_returns_new_link_of_the_same_stream(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1xx")

        def split(video, audio, alternates=None):
            return _data(direct_url=None, split={"video": {"url": video, "width": 1080, "height": 1920, "short": 1080, "fps": 30, "ext": "mp4"},
                                                 "audio": {"url": audio, "ext": "m4a"}, "alternates": alternates or {}},
                         _dl={video: {"Referer": "r"}})

        cu = split("https://cdn/v-cu", "https://cdn/a-cu")
        moi = split("https://cdn/v-moi", "https://cdn/a-moi")
        nhan = {}

        def tai(u, headers, dest, job, lo, hi, **kw):
            if u in ("https://cdn/v-cu", "https://cdn/a-moi") and "lam_moi" in kw:
                nhan[u] = kw["lam_moi"]()                 # giả lập: link hết hạn giữa chừng, cơ chế tải xin link mới
            return _fake_download(u, headers, dest, job, lo, hi)

        with mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=[("Bilibili", cu), ("Bilibili", moi), ("Bilibili", moi), ("Bilibili", moi)]), \
                mock.patch.object(save, "_download_stream", side_effect=tai), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        self.assertEqual(nhan["https://cdn/v-cu"], ("https://cdn/v-moi", {"Referer": "r"}))     # đúng luồng hình giống (cùng 1080/30fps/mp4)
        # sau lần làm mới của luồng hình, luồng tiếng đã dùng link mới; làm mới lần nữa vẫn khớp theo đuôi file
        self.assertEqual(nhan["https://cdn/a-moi"], ("https://cdn/a-moi", None))

    def test_expired_link_is_reanalyzed_only_once(self):
        job_id, url, platform, key = self._start()

        class LinkHetHan(Exception):
            status = 410

        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data())) as analyze, \
                mock.patch.object(save, "_download_stream", side_effect=LinkHetHan()), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "error")
        self.assertEqual(analyze.call_count, 2)           # lần đầu + một lần làm mới, không lặp vô hạn

    def test_stale_prefetch_is_dropped_so_next_video_gets_fresh_links(self):
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data())):
            truoc = save.Lookahead()
            truoc.start("https://youtu.be/a")
            self.assertIsNotNone(truoc.take("https://youtu.be/a"))          # còn mới: dùng lại
            cu = save.Lookahead()
            cu.start("https://youtu.be/a")
            cu._pre.get()
            cu._pre.at -= save.PREFETCH_TTL + 1                              # video trước tải quá lâu
            self.assertIsNone(cu.take("https://youtu.be/a"))

    def test_stalled_stream_switches_to_alternate_and_last_one_keeps_full_patience(self):
        primary = {"url": "https://cdn/p", "height": 852, "fps": 30}
        alts = [{"url": "https://cdn/a1", "height": 852, "fps": 25}, {"url": "https://cdn/a2", "height": 640, "fps": 30}]
        calls = []

        def fake(url, headers, dest, job, lo, hi, **kw):
            calls.append((url, kw))
            if url != "https://cdn/a2":
                raise RuntimeError("đứng yên")
            return 777

        with mock.patch.object(save, "_download_stream", side_effect=fake):
            size, used = save._download_with_fallback(primary, alts, {}, Path("x.part"), {"percent": 50}, 0, 90, {})
        self.assertEqual((size, used["url"]), (777, "https://cdn/a2"))
        self.assertEqual([c[0] for c in calls], ["https://cdn/p", "https://cdn/a1", "https://cdn/a2"])
        self.assertEqual(calls[0][1], {"max_stalls": save.STREAM_SWITCH_STALLS})   # luồng đầu: chỉ chờ ngắn
        self.assertEqual(calls[2][1], {})                                          # luồng cuối: kiên nhẫn như cũ

    def test_all_streams_failing_raises_the_last_error_and_cancel_is_not_swallowed(self):
        with mock.patch.object(save, "_download_stream", side_effect=RuntimeError("hết")):
            with self.assertRaises(RuntimeError):
                save._download_with_fallback({"url": "u1"}, [{"url": "u2"}], {}, Path("x"), {"percent": 0}, 0, 100, {})
        with mock.patch.object(save, "_download_stream", side_effect=save._Cancelled()):
            with self.assertRaises(save._Cancelled):
                save._download_with_fallback({"url": "u1"}, [{"url": "u2"}], {}, Path("x"), {"percent": 0}, 0, 100, {})

    def test_split_video_falls_back_to_alternate_stream_and_records_its_fps(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1xx")
        split = {"video": {"url": "https://cdn/bad", "ext": "mp4", "height": 852, "fps": 30},
                 "audio": {"url": "https://cdn/a", "ext": "m4a"},
                 "alternates": {"video": [{"url": "https://cdn/good", "ext": "mp4", "height": 852, "fps": 24}], "audio": []}}
        tried = []

        def fake(url, headers, dest, job, lo, hi, **kw):
            tried.append(url)
            if url == "https://cdn/bad":
                raise RuntimeError("bị cắt ở 208 KiB")
            return _fake_download(url, headers, dest, job, lo, hi)

        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(direct_url=None, split=split, download_fps=30))), \
                mock.patch.object(save, "_download_stream", side_effect=fake), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        self.assertEqual(tried, ["https://cdn/bad", "https://cdn/good", "https://cdn/a"])
        self.assertEqual(lib.find_by_key(key)["fps"], 24)           # fps của luồng thật sự đã tải

    def test_direct_video_falls_back_to_alternate_combined_file(self):
        job_id, url, platform, key = self._start("https://www.tiktok.com/@u/video/123")
        alts = [{"url": "https://cdn/ok", "height": 720, "fps": 24, "ext": "mp4"}]
        tried = []

        def fake(url, headers, dest, job, lo, hi, **kw):
            tried.append(url)
            if url == "https://cdn.example/v.mp4":
                raise RuntimeError("bị cắt")
            return _fake_download(url, headers, dest, job, lo, hi)

        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("TikTok", _data(direct_alternates=alts, download_fps=30))), \
                mock.patch.object(save, "_download_stream", side_effect=fake), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual((lib._jobs[job_id]["status"], tried), ("done", ["https://cdn.example/v.mp4", "https://cdn/ok"]))
        self.assertEqual(lib.find_by_key(key)["fps"], 24)

    def test_bilibili_alternate_stream_also_tries_mirrors_before_the_origin_host(self):
        """17/11/2026: hai mirror treo một lần là luồng thay thế chỉ còn máy chủ gốc (akamai, ~0,2 MB/s) tới hết video."""
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        goc = "https://upos-hz-mirrorakam.akamaized.net/upgcxcode/1/2/{}.m4s?e=ky"
        split = {"video": {"url": goc.format("hinh-chinh"), "ext": "mp4", "height": 1920, "short": 1080, "fps": 30},
                 "audio": {"url": goc.format("tieng"), "ext": "m4a"},
                 "alternates": {"video": [{"url": goc.format("hinh-phu"), "ext": "mp4", "height": 1920, "short": 1080, "fps": 25}],
                                "audio": []}}
        tried = []

        def fake(url_, headers, dest, job, lo, hi, **kw):
            host, ten = url_.split("/")[2], url_.split("/")[-1].split(".")[0]
            tried.append((host, ten, "kiem_toc_do" if kw.get("toc_do_toi_thieu") else "kien_nhan"))
            if ten == "hinh-chinh" or (ten == "hinh-phu" and host != "m2.bilivideo.com"):
                raise RuntimeError("bị cắt")
            return _fake_download(url_, headers, dest, job, lo, hi)

        with mock.patch.object(save, "KHO_BILIBILI_MAY_CHU", ["m1.bilivideo.com", "m2.bilivideo.com"]), \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(direct_url=None, split=split))), \
                mock.patch.object(save, "_download_stream", side_effect=fake), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), mock.patch.object(save, "_frame_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        self.assertEqual(tried, [
            ("m1.bilivideo.com", "hinh-chinh", "kiem_toc_do"), ("m2.bilivideo.com", "hinh-chinh", "kiem_toc_do"),
            ("upos-hz-mirrorakam.akamaized.net", "hinh-chinh", "kiem_toc_do"),
            ("m1.bilivideo.com", "hinh-phu", "kiem_toc_do"), ("m2.bilivideo.com", "hinh-phu", "kiem_toc_do"),   # luồng thay thế cũng qua mirror
            ("m1.bilivideo.com", "tieng", "kiem_toc_do")])
        self.assertEqual(lib.find_by_key(key)["fps"], 25)

    def _fake_snap_file(self, name="Món ăn - Original.mp4"):
        src = self.root / "snaptmp"
        src.mkdir(exist_ok=True)
        f = src / name
        f.write_bytes(b"y" * 321)
        return f

    def test_bilibili_prefers_snapwc_and_saves_a_single_mp4(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        snap = self._fake_snap_file()
        with mock.patch.object(snap_wc, "available", return_value=True), \
                mock.patch.object(snap_wc, "fetch", return_value=snap) as fetch, \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(direct_url=None, split={
                    "video": {"url": "https://cdn/v", "ext": "mp4", "height": 852, "fps": 30},
                    "audio": {"url": "https://cdn/a", "ext": "m4a"}}, duration=476))), \
                mock.patch.object(save, "_download_stream", side_effect=AssertionError("không được tải trực tiếp")), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(save, "_frame_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        item = lib.find_by_key(key)
        self.assertEqual((item["ext"], item["audio_rel"], item["size"]), ("mp4", None, 321))   # một file gộp sẵn, không tách hình/tiếng
        self.assertTrue((self.root / item["rel"]).is_file())
        self.assertEqual(fetch.call_args.args[0], url)
        self.assertEqual(fetch.call_args.args[2], 476)                                      # thời lượng để kiểm tra file không cụt
        self.assertFalse(snap.exists())                                                     # file tạm đã được chuyển vào kho

    def test_bilibili_falls_back_to_direct_download_when_snapwc_fails(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        tried = []

        def fake(url_, headers, dest, job, lo, hi, **kw):
            tried.append(url_)
            return _fake_download(url_, headers, dest, job, lo, hi)

        with mock.patch.object(snap_wc, "available", return_value=True), \
                mock.patch.object(snap_wc, "fetch", side_effect=snap_wc.SnapError("captcha", "captcha")), \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(direct_url=None, split={
                    "video": {"url": "https://cdn/v", "ext": "mp4", "height": 852, "fps": 30},
                    "audio": {"url": "https://cdn/a", "ext": "m4a"}}))), \
                mock.patch.object(save, "_download_stream", side_effect=fake), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual((lib._jobs[job_id]["status"], tried), ("done", ["https://cdn/v", "https://cdn/a"]))
        self.assertTrue(lib.find_by_key(key)["audio_rel"])                                  # đường cũ: hai file hình + tiếng

    # --- thứ tự thử: luồng trực tiếp 1080 → snapwc → luồng trực tiếp kiên nhẫn
    def _split(self, short):
        return {"video": {"url": "https://cdn/v", "ext": "mp4", "height": short * 16 // 9, "short": short, "fps": 30},
                "audio": {"url": "https://cdn/a", "ext": "m4a"},
                "alternates": {"video": [{"url": "https://cdn/v2", "ext": "mp4", "height": 1280, "short": 720, "fps": 30}], "audio": []}}

    def _order_run(self, short, direct_fails, snap_result, uu_tien_1080=False):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        calls = []

        def fake(url_, headers, dest, job, lo, hi, **kw):
            calls.append(("direct", url_, "patient" if "max_stalls" not in kw else "short"))
            if direct_fails:
                raise RuntimeError("đứng yên")
            return _fake_download(url_, headers, dest, job, lo, hi)

        def fetch(*a, **k):
            calls.append(("snap",))
            if isinstance(snap_result, Exception):
                raise snap_result
            return snap_result

        with mock.patch.object(save, "KHO_UU_TIEN_1080", uu_tien_1080), mock.patch.object(snap_wc, "available", return_value=True), mock.patch.object(snap_wc, "fetch", side_effect=fetch),                 mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(direct_url=None, split=self._split(short)))),                 mock.patch.object(save, "_download_stream", side_effect=fake),                 mock.patch.object(save, "_fetch_thumb", return_value=False), mock.patch.object(save, "_frame_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        return lib._jobs[job_id], calls

    def test_1080_direct_stream_is_tried_before_snapwc(self):
        job, calls = self._order_run(1080, False, self._fake_snap_file())
        self.assertEqual(job["status"], "done")
        self.assertNotIn(("snap",), calls)                       # luồng 1080 tải được thì không cần snapwc
        self.assertEqual(calls[0][:2], ("direct", "https://cdn/v"))

    def test_failed_1080_direct_falls_to_snapwc_then_never_waits_patiently(self):
        job, calls = self._order_run(1080, True, self._fake_snap_file())
        self.assertEqual(job["status"], "done")
        kinds = [c[0] for c in calls]
        self.assertEqual(kinds[-1], "snap")                       # xong ở snapwc
        self.assertTrue(all(c[2] == "short" for c in calls if c[0] == "direct"))   # lần thử trực tiếp trước đó chỉ chờ ngắn

    def test_all_paths_fail_gives_last_direct_error_after_one_patient_attempt(self):
        job, calls = self._order_run(1080, True, snap_wc.SnapError("captcha", "captcha"))
        self.assertEqual(job["status"], "error")
        self.assertIn("đứng yên", job["error"])
        self.assertEqual(sum(1 for c in calls if c[0] == "direct" and c[2] == "patient"), 1)   # đúng một lần kiên nhẫn đầy đủ

    def test_prefer_1080_waits_patiently_on_direct_and_never_touches_snapwc_when_it_works(self):
        job, calls = self._order_run(1080, False, self._fake_snap_file(), uu_tien_1080=True)
        self.assertEqual(job["status"], "done")
        self.assertNotIn(("snap",), calls)
        self.assertTrue(all(c[2] == "patient" for c in calls if c[0] == "direct"))      # không có lượt thử nhanh bị bỏ sau 75 giây

    def test_prefer_1080_uses_snapwc_only_after_direct_fails_completely(self):
        job, calls = self._order_run(1080, True, self._fake_snap_file(), uu_tien_1080=True)
        self.assertEqual(job["status"], "done")
        kinds = [c[0] for c in calls]
        self.assertEqual(kinds[-1], "snap")
        self.assertTrue(kinds.index("snap") > 0 and all(c[2] == "patient" for c in calls if c[0] == "direct"))

    def test_prefer_1080_reports_the_direct_error_when_snapwc_fails_too(self):
        job, calls = self._order_run(1080, True, snap_wc.SnapError("captcha", "captcha"), uu_tien_1080=True)
        self.assertEqual(job["status"], "error")
        self.assertIn("đứng yên", job["error"])

    def test_below_1080_goes_to_snapwc_first_and_skips_direct_when_it_works(self):
        job, calls = self._order_run(480, False, self._fake_snap_file())
        self.assertEqual((job["status"], calls), ("done", [("snap",)]))

    def test_snapwc_still_works_when_analysis_is_blocked_with_412(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        snap = self._fake_snap_file("Tên từ file - Original.mp4")
        with mock.patch.object(snap_wc, "available", return_value=True), \
                mock.patch.object(snap_wc, "fetch", return_value=snap), \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=HTTPException(422, "Bilibili chặn 412")), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(save, "_frame_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        self.assertEqual(lib.find_by_key(key)["title"], "Tên từ file")

    def test_analysis_error_is_reported_when_snapwc_also_fails(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        with mock.patch.object(snap_wc, "available", return_value=True), \
                mock.patch.object(snap_wc, "fetch", side_effect=snap_wc.SnapError("hết thời gian", "timeout")), \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=HTTPException(422, "Bilibili chặn 412")):
            save._run_job(job_id, url, platform, key)
        self.assertEqual((lib._jobs[job_id]["status"], lib._jobs[job_id]["error"]), ("error", "Bilibili chặn 412"))

    def test_cancel_while_snapwc_downloads_cancels_the_job(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1tmwRzdExn")
        with mock.patch.object(snap_wc, "available", return_value=True), \
                mock.patch.object(snap_wc, "fetch", side_effect=snap_wc.SnapError("Đã huỷ", "cancelled")), \
                mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data())):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "cancelled")

    def test_connections_option_is_never_used_for_bilibili(self):
        calls = []

        def fake(url, headers, dest, job, lo, hi, **kw):
            calls.append({k: v for k, v in kw.items() if k != "lam_moi"})      # lam_moi là hàm: chỉ so các tuỳ chọn còn lại
            return _fake_download(url, headers, dest, job, lo, hi)

        for platform, link, want in (("YouTube", "https://youtu.be/abc", {"connections": 4}),
                                     ("Bilibili", "https://www.bilibili.com/video/BV1xx", {})):
            calls.clear()
            job_id, url, plat, key = self._start(link)
            with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=(platform, _data())),                     mock.patch.object(save, "KHO_SO_KET_NOI", 4),                     mock.patch.object(save, "_download_stream", side_effect=fake),                     mock.patch.object(save, "_fetch_thumb", return_value=False):
                save._run_job(job_id, url, plat, key)
            self.assertEqual(calls, [want], platform)

    def test_unreadable_file_falls_back_to_analysis_height(self):
        job_id, url, platform, key = self._start()
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data(download_height=720))), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(lib, "probe_size", return_value=(None, None)):
            save._run_job(job_id, url, platform, key)
        item = lib.find_by_key("youtube:abc")
        self.assertEqual((item["width"], item["height"]), (None, 720))

    def test_split_streams_are_saved_as_two_files(self):
        job_id, url, platform, key = self._start("https://www.bilibili.com/video/BV1xx")
        split = {"video": {"url": "https://cdn/v", "ext": "mp4"}, "audio": {"url": "https://cdn/a", "ext": "m4a"}}
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(direct_url=None, split=split))), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False):
            save._run_job(job_id, url, platform, key)
        item = lib.get_item(next(iter(lib._jobs.values()))["item"]["id"])
        self.assertTrue(item["rel"].endswith("(hình).mp4") and item["audio_rel"].endswith("(tiếng).m4a"))
        self.assertTrue((self.root / item["rel"]).is_file() and (self.root / item["audio_rel"]).is_file())

    def test_cancelled_job_writes_nothing(self):
        job_id, url, platform, key = self._start()
        lib._jobs[job_id]["cancel"] = True
        with mock.patch.object(save, "phan_tich_hoac_bao_loi") as analyze:
            save._run_job(job_id, url, platform, key)
        analyze.assert_not_called()
        self.assertEqual(lib._jobs[job_id]["status"], "cancelled")
        self.assertEqual(lib.list_items(), [])

    def test_analyze_error_is_reported_on_job(self):
        job_id, url, platform, key = self._start()
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=HTTPException(422, "Không phân tích được")):
            save._run_job(job_id, url, platform, key)
        self.assertEqual((lib._jobs[job_id]["status"], lib._jobs[job_id]["error"]), ("error", "Không phân tích được"))

    def test_failed_download_cleans_part_files(self):
        job_id, url, platform, key = self._start()

        def boom(url, headers, dest, job, lo, hi, **kw):
            Path(dest).write_bytes(b"do dang")
            raise RuntimeError("đứt mạng")

        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", _data())), \
                mock.patch.object(save, "_download_stream", side_effect=boom):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "error")
        self.assertIn("đứt mạng", lib._jobs[job_id]["error"])
        self.assertEqual(list(self.root.rglob("*.part")), [])


class StartSaveTest(_LibraryCase):
    def test_check_link_rejects_unsupported_and_kuaishou(self):
        with self.assertRaises(HTTPException) as ctx:
            save._check_link("https://evil.example/watch?v=1")
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            save._check_link("https://www.kuaishou.com/short-video/abc")
        self.assertEqual(ctx.exception.status_code, 422)

    def test_new_job_reuses_active_job_for_same_video(self):
        a, reused_a = save._new_job("https://youtu.be/abc", "YouTube", "youtube:abc")
        b, reused_b = save._new_job("https://youtu.be/abc", "YouTube", "youtube:abc")
        self.assertEqual((a, reused_a, b, reused_b), (a, False, a, True))

    def test_start_save_returns_exists_for_saved_video(self):
        self._save_item("i1", "youtube:abc")
        with mock.patch.object(save.threading, "Thread") as thread:
            res = save.start_save("https://youtu.be/abc")
        self.assertEqual((res["status"], res["item"]["id"]), ("exists", "i1"))
        thread.assert_not_called()

    def test_start_batch_mixes_error_exists_started_and_skips_duplicates(self):
        self._save_item("i1", "youtube:have")
        urls = ["https://evil.example/x", "https://youtu.be/have", "https://youtu.be/new", "https://youtu.be/new", "  ", "https://youtu.be/" + "a" * 2100]
        with mock.patch.object(save.threading, "Thread") as thread:
            res = save.start_batch(urls)
        self.assertEqual([r["status"] for r in res], ["error", "exists", "started", "error"])
        self.assertEqual(res[1]["item_id"], "i1")
        self.assertEqual(thread.call_count, 1)                     # một luồng nền cho cả lô


class LookaheadTest(unittest.TestCase):
    def test_take_returns_only_the_prefetch_of_the_same_link(self):
        ahead = save.Lookahead()
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("YouTube", {"title": "A"})) as analyze:
            ahead.start("https://youtu.be/a")
            ahead.start("https://youtu.be/b")                      # đã có một bản chờ: không phân tích thêm
            self.assertIsNone(ahead.take("https://youtu.be/khac"))
            self.assertIsNone(ahead.take("https://youtu.be/a"))    # bản không khớp đã bị bỏ khi take lần trước
            ahead.start("https://youtu.be/a")
            pre = ahead.take("https://youtu.be/a")
            self.assertEqual(pre.get(), ("YouTube", {"title": "A"}))
        self.assertEqual(analyze.call_count, 2)

    def test_prefetch_reraises_the_original_error_in_the_consumer(self):
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", side_effect=HTTPException(422, "Không phân tích được")):
            pre = save.Prefetch("https://youtu.be/a")
            with self.assertRaises(HTTPException) as cm:
                pre.get()
        self.assertEqual(cm.exception.detail, "Không phân tích được")

    def test_run_job_uses_prefetched_analysis_and_calls_hook_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "kho"
            root.mkdir()
            with mock.patch.object(lib, "LIBRARY_DIR", root), mock.patch.object(lib, "INDEX_FILE", root / "index.json"),                     mock.patch.object(lib, "_index_cache", None), mock.patch.dict(lib._jobs, clear=True):
                platform, key = save._check_link("https://youtu.be/abc")
                job_id, _ = save._new_job("https://youtu.be/abc", platform, key)
                pre = mock.Mock(get=mock.Mock(return_value=("YouTube", _data())))
                hook = mock.Mock()
                with mock.patch.object(save, "phan_tich_hoac_bao_loi") as analyze,                         mock.patch.object(save, "_download_stream", side_effect=_fake_download),                         mock.patch.object(save, "_fetch_thumb", return_value=False):
                    save._run_job(job_id, "https://youtu.be/abc", platform, key, prefetch=pre, on_analyzed=hook)
                analyze.assert_not_called()                        # dùng bản phân tích có sẵn, không gọi yt-dlp lại
                hook.assert_called_once()
                self.assertEqual(lib._jobs[job_id]["status"], "done")


class CrawlTest(_LibraryCase):
    PROFILE = {"id": "p1", "name": "Kênh thử", "platform": "YouTube", "url": "https://www.youtube.com/@k"}

    def _videos(self, n):
        return [{"url": f"https://youtu.be/v{i}", "title": f"Video {i}"} for i in range(n)]

    def _run(self, videos, run_job, limit=10):
        c = {"id": "c1", "profile_id": "p1", "name": "", "platform": "YouTube", "limit": limit, "offset": 0, "status": "listing",
             "total": 0, "done": 0, "saved": 0, "skipped": 0, "failed": 0, "current": None, "error": None, "errors": [],
             "cancel": False, "job_id": None, "created": 0}
        crawl._crawls["c1"] = c
        with mock.patch.object(kenh, "list_profile_videos", return_value=videos), \
                mock.patch.object(crawl, "_run_job", side_effect=run_job), \
                mock.patch.object(crawl, "_remember_crawl_progress") as remember, \
                mock.patch.object(crawl.time, "sleep"):
            crawl._run_crawl("c1", dict(self.PROFILE))
        return c, remember

    @staticmethod
    def _finish(status, error=None):
        def run_job(job_id, url, platform, key, profile_id=None, **_ahead):
            lib._jobs[job_id].update(status=status, error=error)
        return run_job

    def test_saves_new_skips_existing_and_tags_channel(self):
        self._save_item("old", "youtube:v1")                       # đã có từ trước, chưa gắn kênh
        c, remember = self._run(self._videos(3), self._finish("done"))
        self.assertEqual((c["status"], c["saved"], c["skipped"], c["failed"], c["done"]), ("done", 2, 1, 0, 3))
        self.assertEqual(lib.get_item("old")["profile_id"], "p1")
        remember.assert_called_once_with("p1", 0, 3, exhausted=True)

    def test_o_dia_gan_day_thi_dung_truoc_video_ke_tiep(self):
        """Ổ chứa Kho xuống dưới ngưỡng giữa lượt quét (27/11/2026): video đã lưu giữ nguyên, không tải video kế tiếp, không tính là lỗi."""
        gb = 1024 ** 3
        con = iter([50 * gb, 4 * gb])                               # đủ chỗ cho video đầu, video thứ hai thì ổ đã gần đầy
        with mock.patch.object(lib, "O_DIA_LAY_TOI_THIEU", 10 * gb), mock.patch.object(lib, "con_trong", lambda: next(con)):
            c, _ = self._run(self._videos(3), self._finish("done"))
        self.assertEqual((c["status"], c["saved"], c["failed"]), ("done", 1, 0))
        self.assertIn("Ổ chứa Kho chỉ còn 4,0 GB (dưới 10,0 GB)", c["o_dia_day"])
        self.assertEqual(c["log"][-1]["status"], "skipped")

    def test_next_unsaved_video_is_analysed_ahead(self):
        self._save_item("old", "youtube:v1")                       # v1 đã có: bản phân tích trước phải nhảy qua nó tới v2
        seen = []

        def run_job(job_id, url, platform, key, profile_id=None, prefetch=None, on_analyzed=None):
            seen.append((url, prefetch))
            on_analyzed()                                          # như _run_job thật: phân tích xong thì bắt đầu video kế
            lib._jobs[job_id].update(status="done", error=None)

        started = []
        with mock.patch.object(crawl.Lookahead, "start", lambda self, url: started.append(url)):
            c, _ = self._run(self._videos(4), run_job)
        self.assertEqual(c["saved"], 3)
        self.assertEqual(started, ["https://youtu.be/v2", "https://youtu.be/v3", None])    # v0 → v2 (bỏ v1) → v3 → hết

    def test_stops_after_consecutive_failures(self):
        c, remember = self._run(self._videos(8), self._finish("error", "bị chặn"))
        self.assertEqual(c["status"], "error")
        self.assertEqual(c["failed"], crawl.CRAWL_STOP_AFTER)
        self.assertIn("bị chặn", c["error"])
        self.assertFalse(remember.call_args.kwargs["exhausted"])

    def test_members_only_videos_are_skipped_without_analysis(self):
        videos = self._videos(4)
        videos[0]["members_only"] = True
        videos[2]["members_only"] = True
        goi = []

        def run_job(job_id, url, platform, key, profile_id=None, **_ahead):
            goi.append(url)
            lib._jobs[job_id].update(status="done", error=None)

        c, _ = self._run(videos, run_job)
        self.assertEqual((c["status"], c["saved"], c["skipped"], c["failed"], c["done"]), ("done", 2, 2, 0, 4))
        self.assertEqual(goi, ["https://youtu.be/v1", "https://youtu.be/v3"])    # video hội viên không bị đem đi phân tích hay tải
        bi_bo = [r for r in c["log"] if r["status"] == "skipped"]
        self.assertEqual([r["title"] for r in bi_bo], ["Video 0", "Video 2"])
        self.assertTrue(all(r["error"].startswith(LOI_CHI_THANH_VIEN) for r in bi_bo))

    def test_members_only_error_found_at_analysis_is_skipped_and_never_stops_the_crawl(self):
        loi = LOI_CHI_THANH_VIEN + " nên không tải được."
        c, _ = self._run(self._videos(8), self._finish("error", loi))             # nhiều hơn CRAWL_STOP_AFTER video liên tiếp
        self.assertEqual((c["status"], c["skipped"], c["failed"], c["done"]), ("done", 8, 0, 8))
        self.assertIsNone(c["error"])

    def test_members_only_does_not_reset_or_extend_the_failure_streak(self):
        trinh_tu = iter([("error", "bị chặn")] * (crawl.CRAWL_STOP_AFTER - 1) + [("error", LOI_CHI_THANH_VIEN)] + [("error", "bị chặn")])

        def run_job(job_id, url, platform, key, profile_id=None, **_ahead):
            st, err = next(trinh_tu)
            lib._jobs[job_id].update(status=st, error=err)

        c, _ = self._run(self._videos(crawl.CRAWL_STOP_AFTER + 1), run_job)
        self.assertEqual(c["status"], "error")                                    # video hội viên ở giữa không xoá chuỗi lỗi thật
        self.assertEqual((c["failed"], c["skipped"]), (crawl.CRAWL_STOP_AFTER, 1))

    def test_unsupported_link_counts_as_failed_not_fatal(self):
        videos = [{"url": "https://evil.example/x", "title": "Lạ"}, *self._videos(1)]
        c, _ = self._run(videos, self._finish("done"))
        self.assertEqual((c["status"], c["failed"], c["saved"]), ("done", 1, 1))

    def test_start_crawl_clamps_limit_and_reuses_active_crawl(self):
        with mock.patch.object(crawl.threading, "Thread") as thread:
            first = crawl.start_crawl(self.PROFILE, 99999, -5)
            again = crawl.start_crawl(self.PROFILE, 5, 0)
        self.assertEqual((first["limit"], first["offset"]), (crawl.CRAWL_MAX, 0))
        self.assertEqual(again["id"], first["id"])
        self.assertEqual(thread.call_count, 1)

    def test_cancel_crawl_also_cancels_running_job(self):
        with mock.patch.object(crawl.threading, "Thread"):
            c = crawl.start_crawl(self.PROFILE, 5, 0)
        crawl._crawls[c["id"]]["job_id"] = "j1"
        lib._jobs["j1"] = {"status": "downloading", "cancel": False}
        self.assertTrue(crawl.cancel_crawl(c["id"]))
        self.assertTrue(lib._jobs["j1"]["cancel"])
        self.assertFalse(crawl.cancel_crawl("khong-co"))


if __name__ == "__main__":
    unittest.main()


class SoLieuTaiTest(_LibraryCase):
    """GET /api/activity (kho.active_jobs) và job_state trả số liệu tải cho khung tác vụ nền."""

    def _job(self, **kw):
        job_id, _ = save._new_job("https://youtu.be/abc", "YouTube", "youtube:abc")
        lib._jobs[job_id].update(status="downloading", percent=20, **kw)
        return job_id

    def test_active_job_carries_speed_progress_note_and_log(self):
        job_id = self._job(da_tai=5_000_000, tong_byte=25_000_000, toc_do=1_500_000.4, toc_do_luc=time.time(), stream="hình 1080p")
        save._ghi_nhat_ky(lib._jobs[job_id], "CDN ngắt kết nối ở 4 MB")
        job = next(j for j in lib.active_jobs() if j["id"] == job_id)
        self.assertEqual((job["downloaded"], job["total_bytes"], job["speed"], job["stream"]), (5_000_000, 25_000_000, 1_500_000, "hình 1080p"))
        self.assertEqual(job["note"], "CDN ngắt kết nối ở 4 MB")
        self.assertEqual(job["log"][-1]["text"], "CDN ngắt kết nối ở 4 MB")
        self.assertEqual(lib.job_state(job_id)["speed"], 1_500_000)

    def test_stalled_download_reports_zero_speed(self):
        job_id = self._job(da_tai=5, tong_byte=10, toc_do=900_000, toc_do_luc=time.time() - 30)     # không nhận byte nào 30 giây
        self.assertEqual(lib.job_state(job_id)["speed"], 0)

    def test_job_without_download_numbers_still_serializes(self):
        job_id = self._job()
        st = lib.job_state(job_id)
        self.assertEqual((st["speed"], st["downloaded"], st["log"]), (0, None, []))
