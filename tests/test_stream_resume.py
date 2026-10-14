"""Tải luồng CDN bị cắt giữa chừng vẫn đủ file: nối tiếp bằng Range (server giả hay ngắt kết nối, không dùng mạng thật)."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.services import library_save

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


class StreamResumeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self._tmp.name) / "v.part"
        self.job = {"cancel": False, "percent": 0}
        self._sleep = mock.patch.object(library_save, "_sleep_cancellable")   # không chờ thật giữa các lần thử lại
        self._sleep.start()

    def tearDown(self):
        self._sleep.stop()
        self._tmp.cleanup()

    def _run(self, mode, connections=1, **kw):
        srv, state = _make_server(mode, **kw)
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
            size = library_save._download_stream(url, None, self.dest, self.job, 0, 100, connections)
        finally:
            srv.shutdown()
            srv.server_close()
        return size, state

    def test_clean_download_in_chunks(self):
        with mock.patch.object(library_save, "STREAM_CHUNK", 1024 * 1024), \
                mock.patch.object(library_save, "STREAM_CHUNK_MAX", 1024 * 1024):   # không tăng đoạn: đếm đúng số yêu cầu
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)
        self.assertGreaterEqual(state["requests"], 4)          # 3 MB / 1 MB
        self.assertEqual(self.job["percent"], 99)

    def test_one_session_is_reused_for_every_chunk(self):
        sessions = []
        real = library_save.yt_dlp.YoutubeDL

        def counting(*a, **kw):
            sessions.append(1)
            return real(*a, **kw)

        with mock.patch.object(library_save, "STREAM_CHUNK", 512 * 1024), \
                mock.patch.object(library_save, "STREAM_CHUNK_MAX", 512 * 1024), \
                mock.patch.object(library_save.yt_dlp, "YoutubeDL", counting):
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        self.assertGreaterEqual(state["requests"], 6)          # nhiều đoạn...
        self.assertEqual(len(sessions), 1)                     # ...nhưng chỉ một phiên/kết nối

    def test_chunk_grows_when_cdn_does_not_cut_and_resets_after_a_cut(self):
        with mock.patch.object(library_save, "STREAM_CHUNK", 256 * 1024), \
                mock.patch.object(library_save, "STREAM_CHUNK_MAX", 1024 * 1024):
            size, state = self._run("clean")
        self.assertEqual(size, len(DATA))
        widths = [int(b) - int(a) + 1 for a, b in (re.match(r"bytes=(\d+)-(\d+)", r).groups() for r in state["ranges"])]
        self.assertEqual(widths[:3], [256 * 1024, 512 * 1024, 1024 * 1024])    # gấp đôi dần tới trần
        self.assertLess(state["requests"], 12)                 # ít hơn 3 MB / 256 KB nếu giữ nguyên cỡ đoạn

        with mock.patch.object(library_save, "STREAM_CHUNK", 256 * 1024), \
                mock.patch.object(library_save, "STREAM_CHUNK_MAX", 1024 * 1024):
            size, state = self._run("flaky", cut=100_000, cuts_left=3)
        self.assertEqual((size, self.dest.read_bytes()), (len(DATA), DATA))
        after_cut = [int(b) - int(a) + 1 for a, b in (re.match(r"bytes=(\d+)-(\d+)", r).groups() for r in state["ranges"])]
        self.assertEqual(after_cut[1], 256 * 1024)             # lỗi thì về cỡ đoạn nhỏ, đúng cho CDN hay cắt như Bilibili

    def test_connection_cut_mid_body_is_resumed(self):
        with mock.patch.object(library_save, "STREAM_CHUNK", 1024 * 1024):
            size, state = self._run("flaky", cut=300_000, cuts_left=6)
        self.assertEqual(size, len(DATA))
        self.assertEqual(self.dest.read_bytes(), DATA)         # đúng từng byte, không lặp hay thiếu
        self.assertTrue(any(r and not r.startswith("bytes=0-") for r in state["ranges"]))

    def test_cuts_shorter_than_one_read_still_make_progress(self):
        # CDN chỉ trả ~70 KB mỗi kết nối rồi cắt: đọc khối lớn từng làm mất cả đoạn đệm dở nên đứng yên mãi một vị trí
        with mock.patch.object(library_save, "STREAM_CHUNK", 1024 * 1024):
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
        with mock.patch.object(library_save, "STREAM_CHUNK", 1024 * 1024):
            with self.assertRaises(Exception):
                self._run("flaky", cut=0, cuts_left=999)

    def _parallel_patches(self):
        return (mock.patch.object(library_save, "STREAM_CHUNK", 256 * 1024),
                mock.patch.object(library_save, "STREAM_CHUNK_MAX", 512 * 1024),
                mock.patch.object(library_save, "PARALLEL_MIN_BYTES", 512 * 1024))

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
        with mock.patch.object(library_save, "STREAM_CHUNK", 1024 * 1024):
            with self.assertRaises(Exception):
                srv, state = _make_server("flaky", cut=0, cuts_left=999)
                try:
                    url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
                    library_save._download_stream(url, None, self.dest, self.job, 0, 100, 1, 2)
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertLess(state["requests"], 8)                  # ~3 lần thử thay vì 30
        self.assertLess(time.time() - t0, 10)

    def test_too_slow_stream_is_dropped_when_budget_says_whole_file_cannot_make_it(self):
        with mock.patch.object(library_save, "BUDGET_CHECK_AFTER", 0.3), mock.patch.object(library_save, "STREAM_CHUNK", 8 * 1024 * 1024):
            t0 = time.time()
            with self.assertRaises(library_save._TooSlow):
                srv, state = _make_server("slow")
                try:
                    url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
                    library_save._download_stream(url, None, self.dest, self.job, 0, 100, 1, None, 0.5)
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertLess(time.time() - t0, 5)                   # bỏ sớm, không tải hết cả file ở tốc độ nhỏ giọt

    def test_budget_does_not_trigger_when_download_is_fast_enough(self):
        with mock.patch.object(library_save, "BUDGET_CHECK_AFTER", 0.0):
            size, state = self._run("clean")                   # tải bình thường
            self.assertEqual(size, len(DATA))
        srv, state = _make_server("clean")
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
            with mock.patch.object(library_save, "BUDGET_CHECK_AFTER", 0.0):
                size = library_save._download_stream(url, None, self.dest, self.job, 0, 100, 1, None, 60)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(size, len(DATA))

    def test_deadline_stops_the_attempt_even_if_stream_keeps_trickling(self):
        with mock.patch.object(library_save, "STREAM_CHUNK", 8 * 1024 * 1024):
            t0 = time.time()
            with self.assertRaises(library_save._TooSlow):
                srv, state = _make_server("slow")
                try:
                    url = f"http://127.0.0.1:{srv.server_address[1]}/v.mp4"
                    library_save._download_stream(url, None, self.dest, self.job, 0, 100, 1, None, None, time.time() + 0.4)
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertLess(time.time() - t0, 4)

    def test_cancel_is_honoured(self):
        self.job["cancel"] = True
        with self.assertRaises(library_save._Cancelled):
            self._run("clean")


if __name__ == "__main__":
    unittest.main()
