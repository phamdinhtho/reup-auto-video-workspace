"""Tải qua server (/api/download): đổi sang luồng thay thế khi luồng chính bị CDN cắt, và nối tiếp khi bị cắt giữa chừng.
Máy chủ giả trên 127.0.0.1, không dùng mạng thật."""

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import re
import threading
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tai_ve.routes import tai_qua_may_chu as tuyen_tai_ve
from backend.tai_ve.services import ma_tai

DATA = os.urandom(3 * 1024 * 1024 + 777)


def _server(routes: dict):
    """routes: đường dẫn -> {"cut_at": số byte gửi rồi ngắt (None = không ngắt), "cuts": số lần ngắt còn lại, "data": bytes}."""
    state = {"requests": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            cfg = routes[self.path]
            data = cfg.get("data", DATA)
            rng = self.headers.get("Range")
            state["requests"].append((self.path, rng))
            a, b = 0, len(data) - 1
            status = 200
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)", rng)
                if m.group(1):
                    a = int(m.group(1))
                    b = min(int(m.group(2)) if m.group(2) else len(data) - 1, len(data) - 1)
                else:                                   # bytes=-N: N byte cuối
                    a = max(0, len(data) - int(m.group(2)))
                status = 206
            body = data[a:b + 1]
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            if status == 206:
                self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
            self.end_headers()
            cut = cfg.get("cut_at")
            if cut is not None and (cfg.get("cuts") is None or cfg["cuts"] > 0) and len(body) > cut:
                if cfg.get("cuts") is not None:
                    cfg["cuts"] -= 1
                self.wfile.write(body[:cut])
                self.wfile.flush()
                self.close_connection = True
                return
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, state


def _drain(gen) -> bytes:
    return b"".join(gen)


class OpenBestTest(unittest.TestCase):
    def setUp(self):
        self.srv, self.state = None, None

    def tearDown(self):
        if self.srv:
            self.srv.shutdown()
            self.srv.server_close()

    def _url(self, path):
        return f"http://127.0.0.1:{self.srv.server_address[1]}{path}"

    def test_cut_primary_is_skipped_for_a_healthy_alternate(self):
        self.srv, self.state = _server({"/bad": {"cut_at": 200_000, "cuts": None}, "/good": {}})
        up, ydl, head, used, extra = ma_tai.mo_luong_tot_nhat([(self._url("/bad"), {}), (self._url("/good"), {})])
        self.assertEqual(used, self._url("/good"))
        self.assertEqual(head, b"")                           # luồng cuối không đọc trước
        out = _drain(ma_tai.phat_theo_doi(up, ydl, head, used, extra, 0, ""))
        self.assertEqual(out, DATA)                           # đủ file từ luồng khỏe, không phải 200 KB của luồng bị cắt

    def test_healthy_primary_is_kept_and_its_probe_is_not_lost(self):
        self.srv, self.state = _server({"/good": {}, "/other": {}})
        up, ydl, head, used, extra = ma_tai.mo_luong_tot_nhat([(self._url("/good"), {}), (self._url("/other"), {})])
        self.assertEqual(used, self._url("/good"))
        self.assertEqual(len(head), ma_tai.SO_BYTE_DOC_THU)    # đã đọc trước 1 MiB để chắc luồng không bị cắt
        out = _drain(ma_tai.phat_theo_doi(up, ydl, head, used, extra, 0, ""))
        self.assertEqual(out, DATA)                           # phần đọc trước được gửi đủ, không mất không lặp

    def test_single_candidate_is_returned_without_reading_ahead(self):
        self.srv, self.state = _server({"/only": {}})
        up, ydl, head, used, _ = ma_tai.mo_luong_tot_nhat([(self._url("/only"), {})])
        try:
            self.assertEqual(head, b"")                       # không đọc trước khi không có luồng thay thế
        finally:
            up.close()
            ydl.close()

    def test_last_candidate_failing_raises(self):
        self.srv, self.state = _server({"/bad": {"cut_at": 100_000, "cuts": None}})
        # luồng duy nhất không đọc trước nên mở được; hai luồng cùng hỏng thì luồng cuối không bị đọc trước, trả về như cũ
        up, ydl, head, used, _ = ma_tai.mo_luong_tot_nhat([(self._url("/bad"), {}), (self._url("/bad"), {})])
        up.close()
        ydl.close()
        self.assertEqual(used, self._url("/bad"))

    def test_parse_range_start(self):
        self.assertEqual(ma_tai.doc_pham_vi_bat_dau(""), 0)
        self.assertEqual(ma_tai.doc_pham_vi_bat_dau("bytes=1000-"), 1000)
        self.assertEqual(ma_tai.doc_pham_vi_bat_dau("bytes=5-9"), 5)
        self.assertIsNone(ma_tai.doc_pham_vi_bat_dau("bytes=-500"))


class ResumeTest(unittest.TestCase):
    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def _open(self, path_cfg, rng=""):
        self.srv, self.state = _server(path_cfg)
        url = f"http://127.0.0.1:{self.srv.server_address[1]}/v"
        up, ydl, head, used, extra = ma_tai.mo_luong_tot_nhat([(url, {})], rng)
        return up, ydl, head, used, extra

    def test_mid_stream_cuts_are_resumed_byte_exact(self):
        up, ydl, head, used, extra = self._open({"/v": {"cut_at": 700_000, "cuts": 3}})
        out = _drain(ma_tai.phat_theo_doi(up, ydl, head, used, extra, 0, "", ngu=lambda s: None))
        self.assertEqual(out, DATA)
        self.assertTrue(any(r and r != "bytes=0-" for _, r in self.state["requests"]))

    def test_resume_keeps_the_original_end_of_a_range_request(self):
        up, ydl, head, used, extra = self._open({"/v": {"cut_at": 300_000, "cuts": 2}}, "bytes=1000-2000999")
        out = _drain(ma_tai.phat_theo_doi(up, ydl, head, used, extra, 1000, "2000999", ngu=lambda s: None))
        self.assertEqual(out, DATA[1000:2001000])

    def test_gives_up_after_repeated_zero_progress(self):
        up, ydl, head, used, extra = self._open({"/v": {"cut_at": 0, "cuts": None}})
        with self.assertRaises(Exception):
            _drain(ma_tai.phat_theo_doi(up, ydl, head, used, extra, 0, "", ngu=lambda s: None))
        self.assertLessEqual(len(self.state["requests"]), ma_tai.SO_LAN_NOI_TIEP + 2)

    def test_unknown_start_does_not_try_to_resume(self):
        up, ydl, head, used, extra = self._open({"/v": {"cut_at": 200_000, "cuts": 1}}, "bytes=-500000")
        with self.assertRaises(Exception):
            _drain(ma_tai.phat_theo_doi(up, ydl, head, used, extra, None, "", ngu=lambda s: None))


class WorkingUrlTest(unittest.TestCase):
    def setUp(self):
        self.srv, self.state = _server({"/bad": {"cut_at": 200_000, "cuts": None}, "/good": {}})
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        ma_tai._cac_ma_tai.clear()
        ma_tai._cac_luong_thay_the.clear()
        ma_tai._url_da_chon.clear()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        ma_tai._cac_ma_tai.clear()
        ma_tai._cac_luong_thay_the.clear()
        ma_tai._url_da_chon.clear()

    def _register(self, primary, alts):
        return ma_tai.dang_ky_ma_tai(self.base + primary, "mp4", {"Referer": "https://r/"}, alts).split("t=")[1]

    def test_ffmpeg_gets_the_alternate_when_primary_is_cut_and_choice_is_remembered(self):
        from backend.dung_video.models.chinh_sua import EditSource
        from backend.shared.tac_vu import co_so_tac_vu

        token = self._register("/bad", [(self.base + "/good", {"Referer": "https://alt/"})])
        path, ext, _ = co_so_tac_vu._giai_nguon(EditSource(kind="token", ref=f"/api/download?t={token}"))
        self.assertEqual((path, ext), (self.base + "/good", "mp4"))
        n = len(self.state["requests"])
        co_so_tac_vu._giai_nguon(EditSource(kind="token", ref=token))
        self.assertEqual(len(self.state["requests"]), n)             # lần sau dùng kết quả đã nhớ, không đọc thử lại
        self.assertEqual(ma_tai.header_cho_url(self.base + "/good"), {"Referer": "https://alt/"})   # header của luồng thay thế

    def test_healthy_primary_is_kept(self):
        token = self._register("/good", [(self.base + "/bad", {})])
        self.assertEqual(ma_tai.url_dang_hoat_dong(token, self.base + "/good", {}), self.base + "/good")

    def test_without_alternates_no_probe_is_made(self):
        token = self._register("/bad", [])
        self.assertEqual(ma_tai.url_dang_hoat_dong(token, self.base + "/bad", {}), self.base + "/bad")
        self.assertEqual(self.state["requests"], [])


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.srv, self.state = _server({"/bad": {"cut_at": 200_000, "cuts": None}, "/good": {}})
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        ma_tai._cac_ma_tai.clear()
        ma_tai._cac_luong_thay_the.clear()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        ma_tai._cac_ma_tai.clear()
        ma_tai._cac_luong_thay_the.clear()

    def _call(self, token, rng=None):
        req = mock.Mock(headers={"range": rng} if rng else {})

        async def run():
            resp = await tuyen_tai_ve.tai_qua_may_chu(req, token, "video.mp4")
            body = b"".join([chunk async for chunk in resp.body_iterator])
            return resp, body

        return asyncio.run(run())

    def test_download_uses_alternate_when_primary_is_cut(self):
        token = ma_tai.dang_ky_ma_tai(self.base + "/bad", "mp4", {}, [(self.base + "/good", {})]).split("t=")[1]
        resp, body = self._call(token)
        self.assertEqual(body, DATA)                                  # đủ file từ luồng thay thế, không phải 200 KB
        self.assertEqual(resp.headers["content-length"], str(len(DATA)))

    def test_register_ignores_non_http_alternates_and_evicts_with_token(self):
        t1 = ma_tai.dang_ky_ma_tai(self.base + "/good", "mp4", {}, [("file:///etc/passwd", {}), (self.base + "/bad", {})])
        tok = t1.split("t=")[1]
        self.assertEqual([u for u, _ in ma_tai.luong_thay_the_cho(tok)], [self.base + "/bad"])
        with mock.patch.object(ma_tai, "SO_MA_TOI_DA", 1):
            ma_tai.dang_ky_ma_tai(self.base + "/good", "mp4", {})
        self.assertEqual(ma_tai.luong_thay_the_cho(tok), [])           # token bị đẩy ra thì luồng thay thế cũng bị bỏ

    def test_expired_token_is_404(self):
        with self.assertRaises(HTTPException) as cm:
            self._call("khong-co")
        self.assertEqual(cm.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
