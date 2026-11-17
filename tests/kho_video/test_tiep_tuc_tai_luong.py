"""Tải luồng CDN bị cắt giữa chừng vẫn đủ file: nối tiếp bằng Range (server giả hay ngắt kết nối, không dùng mạng thật)."""

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.kho_video.services import luu_vao_kho

DATA = os.urandom(3 * 1024 * 1024 + 12345)   # ~3 MB, không chia hết cho cỡ đoạn


def _make_server(mode: str, cut: int = 400_000, cuts_left: int = 6, delay: float = 0.0):
    state = {"cuts_left": cuts_left, "requests": 0, "ranges": [], "active": 0, "max_active": 0}
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            with lock:
                state["requests"] += 1
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
                n = state["requests"]
            try:
                self._serve(n)
            finally:
                with lock:
                    state["active"] -= 1

        def _serve(self, n):
            rng = self.headers.get("Range")
            state["ranges"].append(rng)
            if delay:
                time.sleep(delay)                  # giữ yêu cầu đủ lâu để các kết nối song song chồng lên nhau
            if mode == "forbid-after-first" and n > 1:
                self.send_response(403)
                self.end_headers()
                return
            if mode == "no-range" or not rng:
                body, status, extra = DATA, 200, {}
            else:
                m = re.match(r"bytes=(\d+)-(\d*)", rng)
                a = int(m.group(1))
                b = min(int(m.group(2)) if m.group(2) else len(DATA) - 1, len(DATA) - 1)
                if a >= len(DATA):
                    self.send_response(416)
                    self.end_headers()
                    return
                body, status = DATA[a:b + 1], 206
                extra = {"Content-Range": f"bytes {a}-{b}/{len(DATA)}"}
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            for k, v in extra.items():
                self.send_header(k, v)
            self.end_headers()
            if mode == "slow":                       # nhỏ giọt: không đứng yên nhưng chậm
                try:
                    for i in range(0, len(body), 32 * 1024):
                        self.wfile.write(body[i:i + 32 * 1024])
                        self.wfile.flush()
                        time.sleep(0.05)
                except OSError:
                    pass
                return
            if mode != "clean" and state["cuts_left"] > 0 and len(body) > cut:
                state["cuts_left"] -= 1
                self.wfile.write(body[:cut])        # cắt giữa chừng: Content-Length hứa nhiều hơn số byte gửi
                self.wfile.flush()
                self.close_connection = True
                return
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, state


class SpanToiDaTest(unittest.TestCase):
    """Trần cỡ đoạn Range theo máy chủ: YouTube (googlevideo.com) 10 MiB, nơi khác STREAM_CHUNK_MAX."""

    def test_googlevideo_is_capped_at_10_mib(self):
        for host in ("rr1---sn-42u-q5q6.googlevideo.com", "redirector.googlevideo.com", "googlevideo.com", "RR2---SN-X.GOOGLEVIDEO.COM"):
            self.assertEqual(luu_vao_kho._span_toi_da(f"https://{host}/videoplayback?x=1"), 10 * 1024 * 1024, host)

    def test_other_hosts_keep_the_general_max(self):
        for url in ("https://upos-sz-mirror.bilivideo.com/x.m4s", "https://v16.tiktokcdn.com/v.mp4", "http://127.0.0.1:8000/v.mp4",
                    "https://evilgooglevideo.com/v", "https://googlevideo.com.evil.example/v", "not a url"):
            self.assertEqual(luu_vao_kho._span_toi_da(url), luu_vao_kho.STREAM_CHUNK_MAX, url)

    def test_never_above_the_general_max(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 2 * 1024 * 1024):          # trần chung nhỏ hơn thì trần YouTube không được vượt
            self.assertEqual(luu_vao_kho._span_toi_da("https://rr1---sn-a.googlevideo.com/videoplayback"), 2 * 1024 * 1024)


class StreamResumeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self._tmp.name) / "v.part"
        self.job = {"cancel": False, "percent": 0}
        self._sleep = mock.patch.object(luu_vao_kho, "_sleep_cancellable")   # không chờ thật giữa các lần thử lại
        self._sleep.start()

    def tearDown(self):
        self._sleep.stop()
        self._tmp.cleanup()

    def _run(self, mode, connections=1, **kw):
        srv, state = _make_server(mode, **kw)
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
            size = luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, connections)
        finally:
            srv.shutdown()
            srv.server_close()
        return size, state

    def _range_sizes(self, cap=None):
        """Cỡ (byte) của từng yêu cầu Range khi tải file thử với đoạn đầu 256 KiB; `cap` giả lập trần theo máy chủ (`_span_toi_da`)."""
        with contextlib.ExitStack() as st:
            st.enter_context(mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 256 * 1024))
            if cap:
                st.enter_context(mock.patch.object(luu_vao_kho, "_span_toi_da", return_value=cap))
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        out = []
        for r in state["ranges"]:
            if r:
                a, b = map(int, re.match(r"bytes=(\d+)-(\d+)", r).groups())
                out.append(b - a + 1)
        return out

    def test_range_span_stops_growing_at_the_per_host_cap(self):
        # YouTube bóp còn ~0,6 MiB/s khi đoạn Range từ 16 MiB (đã đo): đoạn lớn dần phải dừng ở trần của máy chủ thay vì tới STREAM_CHUNK_MAX
        self.assertGreater(max(self._range_sizes()), 1024 * 1024)                    # không trần: đoạn tăng gấp đôi vượt 1 MiB
        self.assertLessEqual(max(self._range_sizes(cap=1024 * 1024)), 1024 * 1024)   # có trần 1 MiB: không yêu cầu nào vượt

    def test_clean_download_in_chunks(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), \
                mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):   # không tăng đoạn: đếm đúng số yêu cầu
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)
        self.assertGreaterEqual(state["requests"], 4)          # 3 MB / 1 MB
        self.assertEqual(self.job["percent"], 99)

    def test_one_session_is_reused_for_every_chunk(self):
        sessions = []
        real = luu_vao_kho.yt_dlp.YoutubeDL

        def counting(*a, **kw):
            sessions.append(1)
            return real(*a, **kw)

        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 512 * 1024), \
                mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 512 * 1024), \
                mock.patch.object(luu_vao_kho.yt_dlp, "YoutubeDL", counting):
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        self.assertGreaterEqual(state["requests"], 6)          # nhiều đoạn...
        self.assertEqual(len(sessions), 1)                     # ...nhưng chỉ một phiên/kết nối

    def test_chunk_grows_when_cdn_does_not_cut_and_resets_after_a_cut(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 256 * 1024), \
                mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        widths = [int(b) - int(a) + 1 for a, b in (re.match(r"bytes=(\d+)-(\d+)", r).groups() for r in state["ranges"])]
        self.assertEqual(widths[:3], [256 * 1024, 512 * 1024, 1024 * 1024])    # gấp đôi dần tới trần
        self.assertLess(state["requests"], 12)                 # ít hơn 3 MB / 256 KB nếu giữ nguyên cỡ đoạn

        self.job.pop("_phan_do", None)                         # lần tải mới: không tính là tiếp tục file đã tải đủ ở trên
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 256 * 1024), \
                mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
            size, state = self._run("flaky", cut=100_000, cuts_left=3)
        self.assertEqual((size, self.dest.read_bytes()), (len(DATA), DATA))
        after_cut = [int(b) - int(a) + 1 for a, b in (re.match(r"bytes=(\d+)-(\d+)", r).groups() for r in state["ranges"])]
        self.assertEqual(after_cut[1], 256 * 1024)             # lỗi thì về cỡ đoạn nhỏ, đúng cho CDN hay cắt như Bilibili

    def test_connection_cut_mid_body_is_resumed(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024):
            size, state = self._run("flaky", cut=300_000, cuts_left=6)
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)         # đúng từng byte, không lặp hay thiếu
        self.assertTrue(any(r and not r.startswith("bytes=0-") for r in state["ranges"]))

    def test_cuts_shorter_than_one_read_still_make_progress(self):
        # CDN chỉ trả ~70 KB mỗi kết nối rồi cắt: đọc khối lớn từng làm mất cả đoạn đệm dở nên đứng yên mãi một vị trí
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024):
            size, state = self._run("flaky", cut=70_000, cuts_left=80)
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)

    def test_server_without_range_streams_whole_file(self):
        size, state = self._run("no-range", cuts_left=0)
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)
        self.assertEqual(state["requests"], 1)

    def test_server_without_range_restarts_from_start_when_cut(self):
        size, state = self._run("no-range", cut=300_000, cuts_left=2)
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)         # không nối vào dữ liệu dở của lần trước
        self.assertEqual(state["requests"], 3)

    def test_gives_up_when_nothing_ever_arrives(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024):
            with self.assertRaises(Exception):
                self._run("flaky", cut=0, cuts_left=999)

    def _parallel_patches(self):
        return (mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 256 * 1024),
                mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 512 * 1024),
                mock.patch.object(luu_vao_kho, "PARALLEL_MIN_BYTES", 512 * 1024))

    def test_parallel_download_is_byte_exact_and_really_uses_several_connections(self):
        a, b, c = self._parallel_patches()
        with a, b, c:
            size, state = self._run("clean", connections=4, delay=0.05)
        self.assertEqual((size, self.dest.read_bytes()), (len(DATA), DATA))
        self.assertGreaterEqual(state["max_active"], 3)        # bốn dải chạy chồng lên nhau
        self.assertEqual(self.job["percent"], 99)

    def test_parallel_download_resumes_each_segment_after_cuts(self):
        a, b, c = self._parallel_patches()
        with a, b, c:
            size, state = self._run("flaky", connections=4, cut=60_000, cuts_left=25)
        self.assertEqual((size, self.dest.read_bytes()), (len(DATA), DATA))

    def test_parallel_failure_of_one_segment_fails_the_download(self):
        a, b, c = self._parallel_patches()
        with a, b, c:
            with self.assertRaises(Exception):
                self._run("forbid-after-first", connections=4)

    def test_server_without_range_ignores_parallel_and_streams_whole_file(self):
        a, b, c = self._parallel_patches()
        with a, b, c:
            size, state = self._run("no-range", connections=4, cuts_left=0)
        self.assertEqual((size, self.dest.read_bytes()), (len(DATA), DATA))
        self.assertEqual(state["requests"], 1)

    def test_single_connection_by_default(self):
        a, b, c = self._parallel_patches()
        with a, b, c:
            size, state = self._run("clean", delay=0.02)
        self.assertEqual(state["max_active"], 1)

    def test_max_stalls_gives_up_early_so_caller_can_switch_stream(self):
        t0 = time.time()
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024):
            with self.assertRaises(Exception):
                srv, state = _make_server("flaky", cut=0, cuts_left=999)
                try:
                    url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
                    luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, 1, 2)
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertLess(state["requests"], 8)                  # ~3 lần thử thay vì 30
        self.assertLess(time.time() - t0, 10)

    def test_too_slow_stream_is_dropped_when_budget_says_whole_file_cannot_make_it(self):
        with mock.patch.object(luu_vao_kho, "BUDGET_CHECK_AFTER", 0.3), mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 8 * 1024 * 1024):
            t0 = time.time()
            with self.assertRaises(luu_vao_kho._TooSlow):
                srv, state = _make_server("slow")
                try:
                    url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
                    luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, 1, None, 0.5)
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertLess(time.time() - t0, 5)                   # bỏ sớm, không tải hết cả file ở tốc độ nhỏ giọt

    def test_budget_does_not_trigger_when_download_is_fast_enough(self):
        with mock.patch.object(luu_vao_kho, "BUDGET_CHECK_AFTER", 0.0):
            size, state = self._run("clean")                   # tải bình thường
            self.assertEqual(size, len(DATA))
        srv, state = _make_server("clean")
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
            with mock.patch.object(luu_vao_kho, "BUDGET_CHECK_AFTER", 0.0):
                size = luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, 1, None, 60)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(size, len(DATA))

    def test_deadline_stops_the_attempt_even_if_stream_keeps_trickling(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 8 * 1024 * 1024):
            t0 = time.time()
            with self.assertRaises(luu_vao_kho._TooSlow):
                srv, state = _make_server("slow")
                try:
                    url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
                    luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, 1, None, None, time.time() + 0.4)
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertLess(time.time() - t0, 4)

    def test_cancel_is_honoured(self):
        self.job["cancel"] = True
        with self.assertRaises(luu_vao_kho._Cancelled):
            self._run("clean")


if __name__ == "__main__":
    unittest.main()


def _make_expiring_server(files: dict, ok_requests: int = 1):
    """Server giả có nhiều đường dẫn; đường dẫn "/cu" chỉ phục vụ `ok_requests` yêu cầu đầu rồi trả 403 (link CDN hết hạn)."""
    state = {"count": {}, "ranges": []}
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            with lock:
                state["count"][self.path] = state["count"].get(self.path, 0) + 1
                n = state["count"][self.path]
            state["ranges"].append((self.path, self.headers.get("Range")))
            if self.path == "/cu" and n > ok_requests:
                self.send_response(403)
                self.end_headers()
                return
            data = files[self.path]
            m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            a = int(m.group(1)) if m else 0
            b = min(int(m.group(2)) if m and m.group(2) else len(data) - 1, len(data) - 1)
            if a >= len(data):
                self.send_response(416)
                self.end_headers()
                return
            body = data[a:b + 1]
            self.send_response(206)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, state


class ExpiredLinkResumeTest(unittest.TestCase):
    """Video dài: link CDN hết hạn giữa chừng thì lấy link mới và tải tiếp từ byte đã có (không tải lại từ đầu)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self._tmp.name) / "v.part"
        self.job = {"cancel": False, "percent": 0}
        self._patches = [mock.patch.object(luu_vao_kho, "_sleep_cancellable"),
                         mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024),
                         mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self._tmp.cleanup()

    def _run(self, files, lam_moi):
        srv, state = _make_expiring_server(files)
        try:
            goc = f"http://127.0.0.1:{srv.server_address[1]}"
            size = luu_vao_kho._download_stream(goc + "/cu", None, self.dest, self.job, 0, 100,
                                                lam_moi=(lambda: (goc + "/moi", None)) if lam_moi == "moi" else lam_moi)
        finally:
            srv.shutdown()
            srv.server_close()
        return size, state

    def test_resumes_from_downloaded_bytes_with_the_new_link(self):
        size, state = self._run({"/cu": DATA, "/moi": DATA}, "moi")
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)
        moi = [r for p, r in state["ranges"] if p == "/moi"]
        self.assertTrue(moi[0].startswith(f"bytes={1024 * 1024}-"))      # tiếp từ byte 1 MiB đã tải, không phải từ 0

    def test_new_link_with_different_size_restarts_from_zero(self):
        khac = os.urandom(len(DATA) // 2)
        size, state = self._run({"/cu": DATA, "/moi": khac}, "moi")
        self.assertEqual(size, len(khac))
        self.assertEqual(self.dest.read_bytes(), khac)                    # file mới đầy đủ, không lẫn dữ liệu của link cũ

    def test_without_a_new_link_the_expiry_is_still_an_error(self):
        with self.assertRaises(Exception) as ctx:
            self._run({"/cu": DATA}, lambda: None)
        self.assertEqual(getattr(ctx.exception, "status", None), 403)

    def test_refresh_is_capped(self):
        goi = []

        def moi():
            goi.append(1)
            return None

        with self.assertRaises(Exception):
            self._run({"/cu": DATA}, moi)
        self.assertEqual(len(goi), 1)                                      # lấy được None thì không thử đi thử lại vô ích


class TienDoHienThiTest(unittest.TestCase):
    """Số liệu tải (đã tải/tổng, tốc độ) và nhật ký để khung tác vụ nền hiện ra."""

    setUp = StreamResumeTest.setUp
    tearDown = StreamResumeTest.tearDown
    _run = StreamResumeTest._run

    def test_job_reports_downloaded_total_and_speed(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
            size, _ = self._run("slow")
        self.assertEqual((self.job["da_tai"], self.job["tong_byte"]), (len(DATA), len(DATA)))
        self.assertGreater(self.job.get("toc_do", 0), 0)               # server nhỏ giọt vẫn đo được tốc độ

    def test_cut_connection_is_written_to_the_log(self):
        with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
            self._run("cut", cut=300_000, cuts_left=2)
        chu = [r["text"] for r in self.job["log"]]
        self.assertTrue(any("ngắt kết nối" in c and "thử lại" in c for c in chu), chu)

    def test_log_is_capped_and_repeats_are_merged(self):
        job = {}
        for i in range(luu_vao_kho.NHAT_KY_TAC_VU_TOI_DA + 10):
            luu_vao_kho._ghi_nhat_ky(job, f"dòng {i}")
        luu_vao_kho._ghi_nhat_ky(job, f"dòng {luu_vao_kho.NHAT_KY_TAC_VU_TOI_DA + 9}")      # lặp lại dòng cuối: không thêm
        self.assertEqual(len(job["log"]), luu_vao_kho.NHAT_KY_TAC_VU_TOI_DA)
        self.assertEqual(job["note"], f"dòng {luu_vao_kho.NHAT_KY_TAC_VU_TOI_DA + 9}")


class TaiTiepPhanDoTest(unittest.TestCase):
    """Luồng trực tiếp thử nhanh bị bỏ (quá hạn) rồi lượt kiên nhẫn tải tiếp từ phần đã có, không tải lại từ đầu."""

    setUp = StreamResumeTest.setUp
    tearDown = StreamResumeTest.tearDown

    def test_second_attempt_resumes_the_same_stream_after_a_deadline_abort(self):
        srv, state = _make_server("slow")
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
            with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
                with self.assertRaises(luu_vao_kho._TooSlow):
                    luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, deadline=time.time() + 0.8)
                da_co = self.dest.stat().st_size
                self.assertTrue(0 < da_co < len(DATA))                       # lượt đầu bỏ dở, còn phần đã tải
                state["ranges"].clear()
                size = luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)                       # đủ và đúng từng byte
        self.assertTrue(state["ranges"][0].startswith(f"bytes={da_co}-"))   # tiếp từ chỗ đã tải, không phải từ 0
        self.assertTrue(any("Tải tiếp" in r["text"] for r in self.job["log"]))

    def test_different_stream_does_not_reuse_the_partial_file(self):
        srv, state = _make_server("clean")
        try:
            goc = f"http://127.0.0.1:{srv.server_address[1]}"
            self.dest.write_bytes(b"\x00" * 1000)
            self.job["_phan_do"] = {"dest": str(self.dest), "path": "/luong-khac.mp4", "total": len(DATA)}   # phần dở của luồng khác
            size = luu_vao_kho._download_stream(goc + "/v.mp4", None, self.dest, self.job, 0, 100)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)                       # không lẫn byte 0 của luồng khác
        self.assertTrue(state["ranges"][0].startswith("bytes=0-"))


class TaiTiepPhanDoTest(unittest.TestCase):
    """Lượt thử trực tiếp bị bỏ giữa chừng (quá hạn...) thì lượt sau tải tiếp từ phần đã có, không tải lại từ đầu."""

    setUp = StreamResumeTest.setUp
    tearDown = StreamResumeTest.tearDown

    def test_second_attempt_resumes_the_same_stream_after_a_deadline_abort(self):
        srv, state = _make_server("slow")
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
            with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
                with self.assertRaises(luu_vao_kho._TooSlow):
                    luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100, deadline=time.time() + 0.8)
                da_co = self.dest.stat().st_size
                self.assertTrue(0 < da_co < len(DATA))                       # lượt đầu bỏ dở, còn phần đã tải
                state["ranges"].clear()
                size = luu_vao_kho._download_stream(url, None, self.dest, self.job, 0, 100)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)                       # đủ và đúng từng byte
        self.assertTrue(state["ranges"][0].startswith(f"bytes={da_co}-"))   # tiếp từ chỗ đã tải, không phải từ 0
        self.assertTrue(any("Tải tiếp" in r["text"] for r in self.job["log"]))

    def test_different_stream_does_not_reuse_the_partial_file(self):
        srv, state = _make_server("clean")
        try:
            goc = f"http://127.0.0.1:{srv.server_address[1]}"
            self.dest.write_bytes(b"\x00" * 1000)
            self.job["_phan_do"] = {"dest": str(self.dest), "path": "/luong-khac.mp4", "total": len(DATA)}   # phần dở của luồng khác
            size = luu_vao_kho._download_stream(goc + "/v.mp4", None, self.dest, self.job, 0, 100)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)                       # không lẫn byte 0 của luồng khác
        self.assertTrue(state["ranges"][0].startswith("bytes=0-"))


class DoiMayChuTest(unittest.TestCase):
    """Bilibili: cùng một luồng ở nhiều máy chủ CDN; máy chủ chậm thì bỏ, máy chủ kế tải tiếp từ byte đã có (cùng đường dẫn)."""

    setUp = StreamResumeTest.setUp
    tearDown = StreamResumeTest.tearDown

    def test_slow_server_is_dropped_and_next_server_resumes_the_same_stream(self):
        cham, st_cham = _make_server("slow")
        nhanh, st_nhanh = _make_server("clean")
        try:
            a = {"url": f"http://127.0.0.1:{cham.server_address[1]}/upgcxcode/v.mp4", "kiem_toc_do": True}
            b = {"url": f"http://127.0.0.1:{nhanh.server_address[1]}/upgcxcode/v.mp4", "kiem_toc_do": True}
            with mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024), \
                    mock.patch.object(luu_vao_kho, "TOC_DO_DO_SAU", 1), mock.patch.object(luu_vao_kho, "TOC_DO_TOI_THIEU", 50_000_000):   # ngưỡng cao: server nhỏ giọt bị coi là chậm
                # server nhanh trả file khác tên host nhưng cùng đường dẫn (/upgcxcode/...) nên phần đã tải được dùng lại
                size, used = luu_vao_kho._download_with_fallback(a, [b], {}, self.dest, self.job, 0, 100, {}, True)
        finally:
            cham.shutdown(), nhanh.shutdown()
            cham.server_close(), nhanh.server_close()
        self.assertEqual(used["url"], b["url"])
        self.assertEqual((size, self.dest.read_bytes()), (len(DATA), DATA))
        self.assertTrue(st_nhanh["ranges"][0].startswith("bytes=") and not st_nhanh["ranges"][0].startswith("bytes=0-"))   # tiếp từ phần đã tải
        self.assertTrue(any("quá chậm" in r["text"] for r in self.job["log"]))

    def test_last_candidate_is_never_dropped_for_being_slow(self):
        cham, _ = _make_server("slow")
        try:
            a = {"url": f"http://127.0.0.1:{cham.server_address[1]}/upgcxcode/v.mp4", "kiem_toc_do": True}
            with mock.patch.object(luu_vao_kho, "TOC_DO_DO_SAU", 1), mock.patch.object(luu_vao_kho, "TOC_DO_TOI_THIEU", 50_000_000), \
                    mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024), mock.patch.object(luu_vao_kho, "STREAM_CHUNK_MAX", 1024 * 1024):
                size, _ = luu_vao_kho._download_with_fallback(a, [], {}, self.dest, self.job, 0, 100, {}, True)
        finally:
            cham.shutdown()
            cham.server_close()
        self.assertEqual(size, len(DATA))                    # luồng cuối kiên nhẫn: chậm vẫn tải cho xong


class UngVienMayChuTest(unittest.TestCase):
    URL = "https://upos-hz-mirrorakam.akamaized.net/upgcxcode/82/07/38646580782/x-1-30080.m4s?e=abc&uipk=5&os=akam"

    def test_bilibili_stream_gets_preferred_hosts_first_and_original_last_with_same_headers(self):
        dl = {self.URL: {"Referer": "https://www.bilibili.com"}}
        with mock.patch.object(luu_vao_kho, "KHO_BILIBILI_MAY_CHU", ["upos-sz-mirrorali.bilivideo.com", "upos-sz-mirrorcos.bilivideo.com"]):
            ra = luu_vao_kho._ung_vien_may_chu({"url": self.URL, "short": 1080}, "Bilibili", dl)
        self.assertEqual([r["url"].split("/")[2] for r in ra],
                         ["upos-sz-mirrorali.bilivideo.com", "upos-sz-mirrorcos.bilivideo.com", "upos-hz-mirrorakam.akamaized.net"])
        self.assertTrue(all(r["url"].endswith("?e=abc&uipk=5&os=akam") and r["short"] == 1080 and r["kiem_toc_do"] for r in ra))   # chữ ký giữ nguyên
        self.assertTrue(all(dl[r["url"]] == {"Referer": "https://www.bilibili.com"} for r in ra))

    def test_other_platforms_hosts_and_switch_off_are_left_alone(self):
        luong = {"url": self.URL}
        with mock.patch.object(luu_vao_kho, "KHO_BILIBILI_MAY_CHU", ["upos-sz-mirrorali.bilivideo.com"]):
            self.assertEqual(luu_vao_kho._ung_vien_may_chu(luong, "YouTube", {}), [luong])
            self.assertEqual(luu_vao_kho._ung_vien_may_chu({"url": "https://cdn.example/v.mp4"}, "Bilibili", {}), [{"url": "https://cdn.example/v.mp4"}])
        with mock.patch.object(luu_vao_kho, "KHO_BILIBILI_MAY_CHU", []):
            self.assertEqual(luu_vao_kho._ung_vien_may_chu(luong, "Bilibili", {}), [luong])


class MayChuTreoTest(unittest.TestCase):
    """Máy chủ ưu tiên nhận kết nối nhưng không trả lời (IP treo): bỏ sau hạn cứng, không chờ cả trăm giây."""

    setUp = StreamResumeTest.setUp
    tearDown = StreamResumeTest.tearDown

    def _treo(self):
        import socket
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(5)                       # nhận kết nối vào hàng đợi nhưng không bao giờ trả lời
        self.addCleanup(sock.close)
        return sock.getsockname()[1]

    def test_hanging_preferred_host_is_dropped_within_the_hard_limit(self):
        port = self._treo()
        t0 = time.time()
        with mock.patch.object(luu_vao_kho, "HAN_KET_NOI_MAY_CHU", 1):
            with self.assertRaises(luu_vao_kho._TooSlow):
                luu_vao_kho._download_stream(f"http://127.0.0.1:{port}/upgcxcode/v.mp4", None, self.dest, self.job, 0, 100, toc_do_toi_thieu=1)
        self.assertLess(time.time() - t0, 6)

    def test_next_host_takes_over_when_the_first_one_hangs(self):
        port = self._treo()
        srv, state = _make_server("clean")
        try:
            a = {"url": f"http://127.0.0.1:{port}/upgcxcode/v.mp4", "kiem_toc_do": True}
            b = {"url": f"http://127.0.0.1:{srv.server_address[1]}/upgcxcode/v.mp4", "kiem_toc_do": True}
            with mock.patch.object(luu_vao_kho, "HAN_KET_NOI_MAY_CHU", 1), mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024):
                size, used = luu_vao_kho._download_with_fallback(a, [b], {}, self.dest, self.job, 0, 100, {}, True)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual((used["url"], size), (b["url"], len(DATA)))
        self.assertTrue(any("không phản hồi" in r["text"] for r in self.job["log"]))

    def _hai_luong_cung_may_chu_treo(self, bo_qua: int):
        """Luồng chính và luồng thay thế cùng ở một máy chủ treo, rồi máy chủ tốt (cuối): trả (số lần treo, giây, đã dùng máy chủ tốt)."""
        port = self._treo()
        srv, _ = _make_server("clean")
        try:
            a = {"url": f"http://127.0.0.1:{port}/upgcxcode/v1.m4s", "kiem_toc_do": True}
            b = {"url": f"http://127.0.0.1:{port}/upgcxcode/v2.m4s", "kiem_toc_do": True}
            c = {"url": f"http://127.0.0.1:{srv.server_address[1]}/upgcxcode/v2.m4s", "kiem_toc_do": True}
            t0 = time.time()
            with mock.patch.object(luu_vao_kho, "HAN_KET_NOI_MAY_CHU", 1), mock.patch.object(luu_vao_kho, "BO_QUA_MAY_CHU_TREO", bo_qua), \
                    mock.patch.object(luu_vao_kho, "STREAM_CHUNK", 1024 * 1024):
                _, used = luu_vao_kho._download_with_fallback(a, [b, c], {}, self.dest, self.job, 0, 100, {}, True)
            giay = time.time() - t0
        finally:
            srv.shutdown()
            srv.server_close()
        return sum("không phản hồi" in r["text"] for r in self.job["log"]), giay, used["url"] == c["url"]

    def test_host_that_just_hung_is_skipped_for_the_next_stream(self):
        so_lan_treo, giay, dung_may_chu_tot = self._hai_luong_cung_may_chu_treo(300)
        self.assertEqual(so_lan_treo, 1)                  # luồng thay thế ở cùng máy chủ treo bị bỏ qua, không chờ thêm một hạn
        self.assertLess(giay, 2.5)
        self.assertTrue(dung_may_chu_tot)

    def test_hung_host_is_tried_again_once_the_skip_window_is_over(self):
        so_lan_treo, _, dung_may_chu_tot = self._hai_luong_cung_may_chu_treo(0)
        self.assertEqual(so_lan_treo, 2)
        self.assertTrue(dung_may_chu_tot)
