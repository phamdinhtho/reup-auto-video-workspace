"""Hạn dùng cookie đăng nhập và làm mới êm bằng hồ sơ trình duyệt riêng (không mở trình duyệt thật)."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tai_ve.services import cookie_nen_tang as ck
from backend.tai_ve.services import dang_nhap_nen_tang as pl

DAY = 86400


def _line(name, value, expiry, domain=".bilibili.com", httponly=False):
    return ("#HttpOnly_" if httponly else "") + "\t".join([domain, "TRUE", "/", "TRUE", str(expiry), name, value])


class Env(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.cookies = base / "cookies"
        self.cookies.mkdir()
        self.login = base / "login"
        self.login.mkdir()
        self._p = [mock.patch.object(ck, "THU_MUC_COOKIE", self.cookies), mock.patch.object(pl, "LOGIN_ROOT", self.login)]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        self._tmp.cleanup()

    def write_cookies(self, platform, lines):
        (self.cookies / f"{platform.lower()}.txt").write_text("# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n", encoding="utf-8")


class ExpiryTest(Env):
    def test_latest_login_cookie_expiry_is_used(self):
        t = int(time.time())
        self.write_cookies("Bilibili", [_line("buvid3", "B", t + 999 * DAY), _line("SESSDATA", "S", t + 30 * DAY, httponly=True)])
        self.assertEqual(ck.han_dung_dang_nhap("Bilibili"), float(t + 30 * DAY))   # chỉ tính cookie đăng nhập, không tính buvid3

    def test_session_cookie_or_missing_file_has_no_expiry(self):
        self.assertIsNone(ck.han_dung_dang_nhap("Bilibili"))
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", 0)])
        self.assertIsNone(ck.han_dung_dang_nhap("Bilibili"))

    def test_status_flags(self):
        t = int(time.time())
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", t - DAY)])
        st = ck.trang_thai_nen_tang("Bilibili")
        self.assertTrue(st["expired"])
        self.assertFalse(st["expiring_soon"])
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", t + 3 * DAY)])
        st = ck.trang_thai_nen_tang("Bilibili")
        self.assertFalse(st["expired"])
        self.assertTrue(st["expiring_soon"])
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", t + 90 * DAY)])
        st = ck.trang_thai_nen_tang("Bilibili")
        self.assertEqual((st["expired"], st["expiring_soon"]), (False, False))
        self.assertIsNotNone(st["expires_at"])


class NeedsRefreshTest(Env):
    def test_needs_profile_file_and_near_expiry(self):
        t = time.time()
        self.assertFalse(pl.needs_refresh("Bilibili", t))                       # chưa có gì
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", int(t + 3 * DAY))])
        self.assertFalse(pl.needs_refresh("Bilibili", t))                       # chưa đăng nhập bằng cửa sổ riêng
        (self.login / "bilibili").mkdir()
        self.assertTrue(pl.needs_refresh("Bilibili", t))                        # sắp hết hạn
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", int(t + 60 * DAY))])
        self.assertFalse(pl.needs_refresh("Bilibili", t))                       # còn lâu
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", 0)])
        self.assertTrue(pl.needs_refresh("Bilibili", t))                        # cookie phiên: không biết hạn, làm mới cho chắc


class _Proc:
    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class _CDP:
    def __init__(self, cookies):
        self._cookies = cookies
        self.closed = False

    def call(self, method, params=None, session=None, timeout=30):
        return {"cookies": self._cookies} if method == "Storage.getCookies" else {}

    def close(self):
        self.closed = True


class RefreshTest(Env):
    def _refresh(self, cookies, platform="Bilibili"):
        (self.login / platform.lower()).mkdir(exist_ok=True)
        cdp = _CDP(cookies)
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), \
                mock.patch.object(pl.subprocess, "Popen", return_value=_Proc()), \
                mock.patch.object(pl.dieu_khien_trinh_duyet, "_doc_cong_dieu_khien", return_value=(9222, "/devtools/browser/x")), \
                mock.patch.object(pl.dieu_khien_trinh_duyet, "_KhachDevTools", return_value=cdp), \
                mock.patch.object(pl.time, "sleep"):
            out = pl.refresh(platform)
        return out, cdp

    def test_refreshed_cookies_are_written(self):
        t = int(time.time())
        raw = [{"name": "SESSDATA", "value": "NEW", "domain": ".bilibili.com", "path": "/", "expires": t + 170 * DAY,
                "httpOnly": True, "secure": True}]
        out, cdp = self._refresh(raw)
        self.assertTrue(out["refreshed"])
        self.assertTrue(cdp.closed)
        self.assertEqual(ck.han_dung_dang_nhap("Bilibili"), float(t + 170 * DAY))
        self.assertNotIn("NEW", out["message"])                                   # không lộ giá trị cookie

    def test_expired_session_is_reported_and_files_untouched(self):
        self.write_cookies("Bilibili", [_line("SESSDATA", "OLD", 1)])
        before = (self.cookies / "bilibili.txt").read_text(encoding="utf-8")
        out, _ = self._refresh([{"name": "buvid3", "value": "B", "domain": ".bilibili.com", "path": "/", "expires": 9999999999}])
        self.assertFalse(out["refreshed"])
        self.assertIn("Đăng nhập", out["message"])
        self.assertEqual((self.cookies / "bilibili.txt").read_text(encoding="utf-8"), before)

    def test_without_profile_it_asks_to_log_in_first(self):
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"):
            with self.assertRaises(HTTPException) as cm:
                pl.refresh("Douyin")
        self.assertEqual(cm.exception.status_code, 409)

    def test_unsupported_platform_is_404(self):
        with self.assertRaises(HTTPException) as cm:
            pl.refresh("Facebook")
        self.assertEqual(cm.exception.status_code, 404)

    def test_auto_refresh_only_touches_platforms_that_need_it(self):
        t = int(time.time())
        (self.login / "bilibili").mkdir()
        (self.login / "douyin").mkdir()
        self.write_cookies("Bilibili", [_line("SESSDATA", "S", t + 2 * DAY)])                    # sắp hết hạn
        self.write_cookies("Douyin", [_line("sessionid", "S", t + 80 * DAY, domain=".douyin.com")])   # còn lâu
        with mock.patch.object(pl, "refresh", return_value={"refreshed": True, "message": "ok"}) as r:
            out = pl.auto_refresh_once()
        r.assert_called_once_with("Bilibili")
        self.assertEqual(list(out), ["Bilibili"])


class _PageCDP:
    """CDP giả có một tab; `token_after` = số lần hỏi localStorage trước khi refresh_token xuất hiện (None: không bao giờ)."""

    def __init__(self, token_after=None):
        self.token_after = token_after
        self.asked = 0
        self.navigated = []

    def call(self, method, params=None, session=None, timeout=30):
        if method == "Target.getTargets":
            return {"targetInfos": [{"type": "page", "targetId": "t1"}]}
        if method == "Target.attachToTarget":
            return {"sessionId": "s1"}
        if method == "Page.navigate":
            self.navigated.append(params["url"])
            return {}
        if method == "Runtime.evaluate":
            self.asked += 1
            ok = self.token_after is not None and self.asked > self.token_after
            return {"result": {"value": ok}}
        return {}


class SettleTest(unittest.TestCase):
    def test_waits_on_the_page_until_the_refresh_token_appears(self):
        cdp = _PageCDP(token_after=3)
        self.assertTrue(pl.settle(cdp, "Bilibili", sleep=lambda s: None))
        self.assertEqual(cdp.navigated, [])                    # chưa cần về trang chủ

    def test_goes_home_and_waits_again_if_it_does_not_show_up(self):
        cdp = _PageCDP(token_after=pl.SETTLE_SECONDS + 2)
        self.assertTrue(pl.settle(cdp, "Bilibili", sleep=lambda s: None))
        self.assertEqual(cdp.navigated, [pl.REFRESH_PAGES["Bilibili"]])

    def test_reports_missing_token(self):
        cdp = _PageCDP(token_after=None)
        self.assertFalse(pl.settle(cdp, "Bilibili", sleep=lambda s: None))

    def test_other_platforms_have_no_token_requirement(self):
        self.assertTrue(pl.settle(_PageCDP(), "Douyin", sleep=lambda s: None))


class RefreshMissingTokenTest(Env):
    def test_message_tells_user_to_log_in_again(self):
        (self.login / "bilibili").mkdir()
        cdp = _PageCDP(token_after=None)
        cookies = [{"name": "SESSDATA", "value": "S", "domain": ".bilibili.com", "path": "/", "expires": 9999999999}]
        orig = cdp.call

        def call(method, params=None, session=None, timeout=30):
            return {"cookies": cookies} if method == "Storage.getCookies" else orig(method, params, session, timeout)

        cdp.call = call
        cdp.close = lambda: None
        with mock.patch.object(pl.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), \
                mock.patch.object(pl.subprocess, "Popen", return_value=_Proc()), \
                mock.patch.object(pl.dieu_khien_trinh_duyet, "_doc_cong_dieu_khien", return_value=(9222, "/x")), \
                mock.patch.object(pl.dieu_khien_trinh_duyet, "_KhachDevTools", return_value=cdp), \
                mock.patch.object(pl.time, "sleep"):
            out = pl.refresh("Bilibili")
        self.assertTrue(out["refreshed"])
        self.assertIn("Đăng nhập lại", out["message"])

if __name__ == "__main__":
    unittest.main()
