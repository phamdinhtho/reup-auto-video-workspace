"""Đăng nhập bằng cửa sổ riêng (Bilibili, Douyin, TikTok): đổi cookie DevTools sang Netscape, phát hiện đã đăng nhập,
vòng hỏi cookie, kiểm tra yêu cầu (không mở trình duyệt thật)."""

import itertools
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tai_ve.services import dang_nhap_nen_tang as pl


def _c(name, value="v", domain=".bilibili.com", **kw):
    return {"name": name, "value": value, "domain": domain, "path": "/", "expires": 1893456000, "httpOnly": False, "secure": True, **kw}


class NetscapeTest(unittest.TestCase):
    def test_only_that_platforms_cookies_are_kept(self):
        cookies = [_c("buvid3", "AAA"), _c("NID", "G", domain=".google.com"), _c("x", "y", domain="evil-bilibili.com"),
                   _c("sessionid", "D", domain=".douyin.com")]
        bili = [l for l in pl.to_netscape(cookies, "Bilibili").splitlines() if not l.startswith("# ")]
        self.assertEqual(len(bili), 1)
        self.assertTrue(bili[0].startswith(".bilibili.com\tTRUE\t/\tTRUE\t1893456000\tbuvid3\tAAA"))
        douyin = [l for l in pl.to_netscape(cookies, "Douyin").splitlines() if not l.startswith("# ")]
        self.assertEqual(len(douyin), 1)
        self.assertIn("sessionid", douyin[0])

    def test_httponly_and_session_cookies(self):
        text = pl.to_netscape([_c("SESSDATA", "S", httpOnly=True, expires=-1)], "Bilibili")
        line = [l for l in text.splitlines() if "SESSDATA" in l][0]
        self.assertTrue(line.startswith("#HttpOnly_.bilibili.com\t"))
        self.assertEqual(line.split("\t")[4], "0")                 # cookie phiên

    def test_empty_when_nothing_matches(self):
        self.assertEqual(pl.to_netscape([_c("a", domain=".example.com")], "Bilibili"), "")
        self.assertEqual(pl.to_netscape(None, "Bilibili"), "")

    def test_output_is_accepted_by_the_cookie_importer(self):
        from backend.tai_ve.services import cookie_nen_tang as ck
        text = pl.to_netscape([_c("SESSDATA", "S", httpOnly=True), _c("buvid3", "B")], "Bilibili")
        self.assertEqual(len([p for p in (ck._phan_tich_dong(l) for l in text.splitlines()) if p]), 2)


class LoginDetectionTest(unittest.TestCase):
    def test_bilibili_needs_a_non_empty_sessdata(self):
        self.assertFalse(pl.has_login([_c("buvid3")], "Bilibili"))
        self.assertFalse(pl.has_login([_c("SESSDATA", "")], "Bilibili"))
        self.assertFalse(pl.has_login([_c("SESSDATA", "x", domain=".example.com")], "Bilibili"))
        self.assertTrue(pl.has_login([_c("buvid3"), _c("SESSDATA", "x", httpOnly=True)], "Bilibili"))

    def test_douyin_and_tiktok_use_sessionid_of_their_own_domain(self):
        self.assertTrue(pl.has_login([_c("sessionid", "x", domain=".douyin.com")], "Douyin"))
        self.assertFalse(pl.has_login([_c("sessionid", "x", domain=".tiktok.com")], "Douyin"))
        self.assertTrue(pl.has_login([_c("sessionid", "x", domain=".tiktok.com")], "TikTok"))
        self.assertFalse(pl.has_login([_c("SESSDATA", "x")], "Douyin"))


class YouTubeLoginTest(unittest.TestCase):
    """YouTube: đăng nhập ở cửa sổ THƯỜNG (không cổng gỡ lỗi, vì Google chặn) rồi đọc cookie bằng trình duyệt ẩn."""

    def setUp(self):
        pl._set("idle")
        pl._cancel.clear()

    def tearDown(self):
        pl._set("idle")
        pl._cancel.clear()

    def test_login_is_the_google_session_cookie_on_google_or_youtube_domain(self):
        self.assertTrue(pl.has_login([_c("__Secure-3PSID", "x", domain=".google.com")], "YouTube"))
        self.assertTrue(pl.has_login([_c("__Secure-3PSID", "x", domain=".youtube.com")], "YouTube"))
        self.assertFalse(pl.has_login([_c("NID", "x", domain=".google.com")], "YouTube"))
        self.assertFalse(pl.has_login([_c("__Secure-3PSID", "", domain=".google.com")], "YouTube"))

    def test_google_cookies_are_kept_for_youtube(self):
        text = pl.to_netscape([_c("__Secure-3PSID", "x", domain=".google.com"), _c("VISITOR", "v", domain=".youtube.com"),
                               _c("sessionid", "d", domain=".douyin.com")], "YouTube")
        self.assertEqual(len([l for l in text.splitlines() if not l.startswith("# ")]), 2)

    def _chay(self, poll_values, doc_lai):
        proc = mock.Mock()
        proc.poll.side_effect = itertools.chain(poll_values, itertools.repeat(poll_values[-1]))   # giá trị cuối lặp mãi (khối finally cũng hỏi)
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), \
                mock.patch.object(pl.subprocess, "Popen", return_value=proc) as popen, \
                mock.patch.object(pl.time, "sleep"), \
                mock.patch.object(pl, "_doc_lai", return_value=doc_lai) as doc, \
                mock.patch.object(pl, "LOGIN_ROOT", pl.Path(__import__("tempfile").mkdtemp())):
            pl._run_thuong("YouTube")
        return popen, doc, proc

    def test_window_has_no_debugging_port_and_cookies_are_read_after_it_is_closed(self):
        popen, doc, _ = self._chay([None, None, 0, 0], {"refreshed": True, "count": 31, "message": "ok"})
        flags = popen.call_args.args[0]
        self.assertFalse(any("remote-debugging" in f for f in flags), "Google chặn đăng nhập khi có cổng gỡ lỗi")
        self.assertFalse(any("headless" in f for f in flags))
        doc.assert_called_once()
        s = pl.status()
        self.assertEqual((s["state"], s["count"]), ("done", 31))

    def test_closing_before_logging_in_is_reported_and_nothing_is_saved(self):
        self._chay([0, 0], {"refreshed": False, "message": "Phiên đăng nhập YouTube đã hết hạn."})
        s = pl.status()
        self.assertEqual(s["state"], "failed")
        self.assertIn("YouTube", s["message"])

    def test_cancel_closes_the_window_and_does_not_read_cookies(self):
        pl._cancel.set()
        popen, doc, proc = self._chay([None, None, None], {"refreshed": True, "count": 1, "message": ""})
        doc.assert_not_called()
        proc.terminate.assert_called()
        self.assertEqual(pl.status()["state"], "failed")


class PollTest(unittest.TestCase):
    def _poll(self, results, platform="Bilibili", alive=lambda: True, cancelled=lambda: False, timeout=100, interval=1):
        it = iter(results)
        t = {"now": 0.0}

        def get():
            r = next(it, [])
            if isinstance(r, Exception):
                raise r
            return r

        def sleep(s):
            t["now"] += s

        return pl.poll_until_logged_in(get, alive, cancelled, platform, timeout=timeout, interval=interval,
                                       sleep=sleep, clock=lambda: t["now"])

    def test_returns_cookies_as_soon_as_login_appears(self):
        logged = [_c("SESSDATA", "x")]
        self.assertEqual(self._poll([[], [_c("buvid3")], logged]), logged)

    def test_errors_while_polling_are_tolerated(self):
        logged = [_c("SESSDATA", "x")]
        self.assertEqual(self._poll([RuntimeError("tạm thời"), logged]), logged)

    def test_stops_when_browser_closed_cancelled_or_timeout(self):
        self.assertIsNone(self._poll([[]], alive=lambda: False))
        self.assertIsNone(self._poll([[]], cancelled=lambda: True))
        self.assertIsNone(self._poll([], timeout=5, interval=1))      # không bao giờ đăng nhập


class FreshLoginTest(unittest.TestCase):
    def test_old_session_is_cleared_and_login_page_reloaded(self):
        cdp = mock.Mock()
        cdp.call.side_effect = lambda method, params=None, session=None, timeout=30: (
            {"targetInfos": [{"type": "page", "targetId": "t1"}]} if method == "Target.getTargets"
            else {"sessionId": "s1"} if method == "Target.attachToTarget" else {})
        pl._xoa_phien_cu(cdp, "Douyin")
        methods = [c.args[0] for c in cdp.call.call_args_list]
        self.assertEqual(methods[0], "Storage.clearCookies")        # xoá trước, để không thấy ngay cookie đăng nhập cũ
        nav = [c for c in cdp.call.call_args_list if c.args[0] == "Page.navigate"]
        self.assertEqual(nav[0].args[1]["url"], pl.LOGINS["Douyin"]["url"])

    def test_browser_errors_do_not_break_the_login_flow(self):
        cdp = mock.Mock()
        cdp.call.side_effect = RuntimeError("Trình duyệt không trả lời")
        pl._xoa_phien_cu(cdp, "Douyin")                             # không ném lỗi


class StartTest(unittest.TestCase):
    def setUp(self):
        pl._set("idle")

    def tearDown(self):
        pl._set("idle")
        pl._cancel.clear()

    def test_unsupported_platform_is_404(self):
        with self.assertRaises(HTTPException) as cm:
            pl.start("Facebook")
        self.assertEqual(cm.exception.status_code, 404)

    def test_youtube_uses_the_two_phase_runner_and_the_others_keep_devtools_login(self):
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), \
                mock.patch.object(pl.threading, "Thread") as th:
            pl.start("youtube")
            self.assertIs(th.call_args.kwargs["target"], pl._run_thuong)
            pl._set("idle")
            pl.start("Douyin")
            self.assertIs(th.call_args.kwargs["target"], pl._run)

    def test_no_browser_is_503(self):
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value=None):
            with self.assertRaises(HTTPException) as cm:
                pl.start("douyin")
        self.assertEqual(cm.exception.status_code, 503)

    def test_platform_name_is_case_insensitive_and_second_start_reuses_the_running_one(self):
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), \
                mock.patch.object(pl.threading, "Thread") as th:
            first = pl.start("douyin")
            self.assertEqual((first["platform"], first["state"]), ("Douyin", "waiting"))
            second = pl.start("Bilibili")                       # đã có một cửa sổ đang chờ: không mở thêm
            self.assertEqual(second["platform"], "Douyin")
            self.assertEqual(th.call_count, 1)

    def test_status_has_no_cookie_values(self):
        pl._set("done", "Đã lưu 5 cookie Bilibili.", 5)
        s = pl.status()
        self.assertEqual((s["state"], s["count"]), ("done", 5))
        self.assertEqual(set(s), {"platform", "state", "message", "count", "started_at"})


if __name__ == "__main__":
    unittest.main()
