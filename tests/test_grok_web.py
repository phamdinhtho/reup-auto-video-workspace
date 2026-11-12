"""Grok (services/ai/grok_web.py): đăng nhập bằng COOKIE dán vào. Cdp giả, không mở trình duyệt, không đụng data/ thật.
Điểm kiểm quan trọng nhất: GIÁ TRỊ cookie không bao giờ xuất hiện trong kết quả trả về, trạng thái, thông báo lỗi hay phản hồi của route."""

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.mo_hinh import NhapCookieGrok
from backend.routes.ai import quan_ly_ai as route
from backend.services.ai import grok_web as g

BI_MAT_SSO = "SSO_GIA_TRI_BI_MAT_123"
BI_MAT_CF = "CF_GIA_TRI_BI_MAT_456"
BI_MAT_KHAC = "KHONG_PHAI_GROK_789"


def json_cookie_editor() -> str:
    return json.dumps([
        {"domain": ".grok.com", "expirationDate": 4102444800.5, "hostOnly": False, "httpOnly": True, "name": "sso", "path": "/", "sameSite": "lax", "secure": True,
         "session": False, "value": BI_MAT_SSO},
        {"domain": ".grok.com", "expirationDate": 4102444900, "hostOnly": False, "httpOnly": True, "name": "cf_clearance", "path": "/", "sameSite": "no_restriction",
         "secure": True, "session": False, "value": BI_MAT_CF},
        {"domain": "grok.com", "hostOnly": True, "httpOnly": False, "name": "ten_phien", "path": "/", "sameSite": "unspecified", "secure": False, "session": True, "value": "x"},
        {"domain": ".google.com", "name": "SID", "path": "/", "secure": True, "value": BI_MAT_KHAC},
    ])


def netscape() -> str:
    return "\n".join([
        "# Netscape HTTP Cookie File",
        f".grok.com\tTRUE\t/\tTRUE\t4102444800\tsso\t{BI_MAT_SSO}",
        f"#HttpOnly_.grok.com\tTRUE\t/\tTRUE\t0\tcf_clearance\t{BI_MAT_CF}",
        f".facebook.com\tTRUE\t/\tTRUE\t4102444800\tc_user\t{BI_MAT_KHAC}",
    ])


class IsolatedCase(unittest.TestCase):
    """Cookie và cấu hình Grok nằm ở thư mục tạm; không có cửa sổ trình duyệt nào được mở."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        for p in (mock.patch.object(g, "COOKIE_FILE", d / "grok_cookies.json"), mock.patch.object(g, "CONFIG_FILE", d / "grokweb.json"),
                  mock.patch.object(g, "_close_session")):
            p.start()
            self.addCleanup(p.stop)
        self.dir = d

    def khong_ro_ri(self, *noi_dung):
        s = json.dumps(noi_dung, ensure_ascii=False, default=str)
        for bi_mat in (BI_MAT_SSO, BI_MAT_CF, BI_MAT_KHAC):
            self.assertNotIn(bi_mat, s)


class ParseTest(IsolatedCase):
    def test_cookie_editor_json_keeps_only_grok_cookies_and_maps_fields(self):
        cookies, bo = g.parse_cookies(json_cookie_editor())
        self.assertEqual((len(cookies), bo), (3, 1))                             # cookie google.com bị bỏ
        sso = next(c for c in cookies if c["name"] == "sso")
        self.assertEqual((sso["domain"], sso["secure"], sso["httpOnly"], sso["sameSite"], sso["expires"]), (".grok.com", True, True, "Lax", 4102444800.5))
        cf = next(c for c in cookies if c["name"] == "cf_clearance")
        self.assertEqual(cf["sameSite"], "None")                                   # no_restriction của tiện ích = None của DevTools
        phien = next(c for c in cookies if c["name"] == "ten_phien")
        self.assertIsNone(phien["expires"])                                        # cookie phiên không có hạn
        self.assertIsNone(phien["sameSite"])                                       # unspecified thì không đặt

    def test_json_object_with_cookies_key_and_netscape_with_httponly_prefix(self):
        cookies, _ = g.parse_cookies(json.dumps({"cookies": json.loads(json_cookie_editor())}))
        self.assertEqual(len(cookies), 3)
        cookies, bo = g.parse_cookies(netscape())
        self.assertEqual((len(cookies), bo), (2, 1))
        cf = next(c for c in cookies if c["name"] == "cf_clearance")
        self.assertTrue(cf["httpOnly"])                                             # tiền tố #HttpOnly_ được nhận
        self.assertIsNone(cf["expires"])                                            # hạn 0 = cookie phiên

    def test_subdomains_of_the_allowed_domains_are_kept_and_lookalikes_are_not(self):
        raw = [{"domain": d, "name": "a", "value": "v", "path": "/"} for d in ("accounts.x.ai", "x.com", "evilgrok.com", "grok.com.evil.io", "notx.ai")]
        cookies, bo = g.parse_cookies(json.dumps(raw))
        self.assertEqual(sorted(c["domain"] for c in cookies), ["accounts.x.ai", "x.com"])
        self.assertEqual(bo, 3)

    def test_errors_are_clear_and_never_echo_what_was_pasted(self):
        casos = ["", "   ", "{khong phai json " + BI_MAT_SSO, '{"cookies": "' + BI_MAT_SSO + '"}', "dong rac " + BI_MAT_SSO,
                 json.dumps([{"domain": ".google.com", "name": "SID", "value": BI_MAT_KHAC}])]
        for text in casos:
            with self.subTest(text=text[:20]), self.assertRaises(g.GrokWebError) as cm:
                g.parse_cookies(text)
            self.khong_ro_ri(str(cm.exception))

    def test_invalid_cookies_are_dropped_not_stored(self):
        raw = [{"domain": ".grok.com", "name": "tot", "value": "v"}, {"domain": ".grok.com", "name": "co dau cach", "value": "v"},
               {"domain": ".grok.com", "name": "gia_tri_xuong_dong", "value": "a\nb"}, {"domain": ".grok.com", "name": "rong", "value": 5},
               {"domain": ".grok.com", "name": "qua_dai", "value": "x" * (g.TOI_DA_GIA_TRI + 1)}, {"name": "khong_mien", "value": "v"}]
        cookies, bo = g.parse_cookies(json.dumps(raw))
        self.assertEqual([c["name"] for c in cookies], ["tot"])
        self.assertEqual(bo, 5)

    def test_too_many_cookies_are_refused(self):
        raw = [{"domain": ".grok.com", "name": f"c{i}", "value": "v"} for i in range(g.TOI_DA_COOKIE + 1)]
        with self.assertRaises(g.GrokWebError):
            g.parse_cookies(json.dumps(raw))


class LuuVaTrangThaiTest(IsolatedCase):
    def test_import_stores_privately_and_returns_only_safe_facts(self):
        info = g.import_cookies(json_cookie_editor())
        self.assertEqual((info["count"], info["dropped"], info["domains"], info["has_clearance"], info["has_session"]), (3, 1, ["grok.com"], True, True))
        self.assertTrue(info["earliest_expiry"])
        self.khong_ro_ri(info)
        saved = json.loads(g.COOKIE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(len(saved), 3)                                            # cookie google.com không được lưu
        self.assertNotIn(BI_MAT_KHAC, g.COOKIE_FILE.read_text(encoding="utf-8"))

    def test_status_never_contains_cookie_values_and_reports_missing_clearance(self):
        st0 = g.status()
        self.assertIsNone(st0["cookies"])
        g.import_cookies(json.dumps([{"domain": ".grok.com", "name": "sso", "value": BI_MAT_SSO, "path": "/", "secure": True}]))
        st = g.status()
        self.khong_ro_ri(st)
        self.assertEqual((st["cookies"]["count"], st["cookies"]["has_clearance"], st["cookies"]["has_session"]), (1, False, True))
        self.assertTrue(st["cookies_at"])

    def test_new_cookies_reset_the_logged_in_mark_and_a_successful_check_sets_it(self):
        g.import_cookies(json_cookie_editor())
        self.assertFalse(g.da_dang_nhap())                                          # lưu cookie chưa phải là đã đăng nhập
        with mock.patch.object(g, "_page", return_value=(object(), "sid")), mock.patch.object(g, "_open", return_value={"files": [{"multiple": True}]}):
            r = g.check()
        self.assertTrue(r["ok"])
        self.assertTrue(g.da_dang_nhap())
        g.import_cookies(json_cookie_editor())                                      # cookie mới: phải kiểm tra lại
        self.assertFalse(g.da_dang_nhap())

    def test_failed_check_records_the_reason_and_does_not_mark_logged_in(self):
        with mock.patch.object(g, "_page", return_value=(object(), "sid")), mock.patch.object(g, "_open", side_effect=g.GrokWebError("Cloudflare đang chặn")):
            with self.assertRaises(g.GrokWebError):
                g.check()
        self.assertFalse(g.da_dang_nhap())
        self.assertEqual((g.status()["last"]["ok"], g.status()["last"]["message"]), (False, "Cloudflare đang chặn"))

    def test_delete_removes_the_file_and_the_marks(self):
        g.import_cookies(json_cookie_editor())
        st = g.delete_cookies()
        self.assertFalse(g.COOKIE_FILE.exists())
        self.assertIsNone(st["cookies"])
        self.assertEqual((st["logged_in_at"], st["cookies_at"]), ("", ""))

    def test_a_corrupt_cookie_file_reads_as_empty(self):
        g.COOKIE_FILE.write_text("{hong", encoding="utf-8")
        self.assertEqual(g._doc_cookie(), [])
        self.assertIsNone(g.status()["cookies"])


class NapVaoTrinhDuyetTest(IsolatedCase):
    def test_params_for_normal_host_only_session_and_host_prefixed_cookies(self):
        base = {"name": "sso", "value": "v", "domain": ".grok.com", "path": "/", "secure": True, "httpOnly": True, "expires": 4102444800.0, "sameSite": "Lax"}
        p = g._tham_so_cookie(base)
        self.assertEqual((p["domain"], p["expires"], p["sameSite"], p["secure"], p["httpOnly"]), (".grok.com", 4102444800.0, "Lax", True, True))
        host_only = g._tham_so_cookie({**base, "hostOnly": True})
        self.assertEqual(host_only["domain"], "grok.com")                          # cookie chỉ của đúng host: không thêm dấu chấm đầu
        phien = g._tham_so_cookie({**base, "expires": None, "sameSite": None})
        self.assertNotIn("expires", phien)
        self.assertNotIn("sameSite", phien)
        host = g._tham_so_cookie({**base, "name": "__Host-x", "path": "/abc", "secure": False})
        self.assertEqual((host["url"], host["path"], host["secure"]), ("https://grok.com/", "/", True))   # __Host-: đặt bằng url, không Domain, Secure, path /
        self.assertNotIn("domain", host)

    def test_loads_every_valid_cookie_skips_expired_and_survives_a_failure(self):
        g.import_cookies(json.dumps([
            {"domain": ".grok.com", "name": "sso", "value": BI_MAT_SSO, "path": "/", "expirationDate": 4102444800},
            {"domain": ".grok.com", "name": "het_han", "value": "v", "path": "/", "expirationDate": 1000},
            {"domain": ".grok.com", "name": "loi", "value": "v", "path": "/"},
            {"domain": ".grok.com", "name": "cf_clearance", "value": BI_MAT_CF, "path": "/"}]))
        goi: list = []

        def call(method, params=None, session=None, timeout=None):
            goi.append((method, (params or {}).get("name")))
            if (params or {}).get("name") == "loi":
                raise RuntimeError("Invalid cookie fields")
            return {"success": True}
        cdp = mock.Mock()
        cdp.call.side_effect = call
        n = g._nap_cookie(cdp, "sid")
        self.assertEqual(n, 2)                                                      # sso và cf_clearance; cookie hết hạn bỏ, cookie lỗi không làm dừng
        self.assertEqual(goi[0], ("Network.enable", None))
        self.assertEqual([x[1] for x in goi if x[0] == "Network.setCookie"], ["sso", "loi", "cf_clearance"])

    def test_no_saved_cookies_means_no_devtools_calls(self):
        cdp = mock.Mock()
        self.assertEqual(g._nap_cookie(cdp, "sid"), 0)
        cdp.call.assert_not_called()


class MoTrangTest(IsolatedCase):
    def chay(self, states, clock_step=1.0):
        """Chạy `_open` với dãy trạng thái giả; đồng hồ giả tiến `clock_step` giây mỗi lần đọc."""
        seq = iter(states)
        last = {"v": states[-1]}
        t = {"now": 0.0}

        def state(cdp, sid):
            t["now"] += clock_step
            last["v"] = next(seq, last["v"])
            return last["v"]
        cdp = mock.Mock()
        with mock.patch.object(g, "_state", state), mock.patch.object(g.time, "sleep", lambda s: None), mock.patch.object(g.time, "time", lambda: t["now"]):
            return g._open(cdp, "sid")

    def test_signed_in_page_returns_its_state(self):
        st = self.chay([{"input": True, "login_cta": False, "cloudflare": False, "files": [{"multiple": True}]}])
        self.assertTrue(g.signed_in(st))

    def test_cloudflare_that_clears_in_time_is_waited_for(self):
        cf = {"input": False, "cloudflare": True}
        st = self.chay([cf, cf, cf, {"input": True, "login_cta": False, "cloudflare": False}])
        self.assertTrue(g.signed_in(st))

    def test_cloudflare_that_stays_is_a_clear_error_mentioning_cf_clearance(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([{"input": False, "cloudflare": True}])
        self.assertIn("Cloudflare", str(cm.exception))
        self.assertIn("cf_clearance", str(cm.exception))

    def test_login_prompt_means_cookies_are_missing_or_expired(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([{"input": True, "login_cta": True, "cloudflare": False}])
        self.assertIn("Chưa đăng nhập", str(cm.exception))
        self.assertIn("sso", str(cm.exception))

    def test_no_input_box_is_reported_as_a_changed_page(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([{"input": False, "login_cta": False, "cloudflare": False}])
        self.assertIn("GROK_INPUT_SELECTOR", str(cm.exception))


class RouteTest(IsolatedCase):
    def chay(self, coro):
        return asyncio.run(coro)

    def test_import_route_returns_safe_summary_and_status(self):
        r = self.chay(route.nhap_cookie_grok(NhapCookieGrok(text=json_cookie_editor())))
        self.khong_ro_ri(r)
        self.assertEqual((r["cookies"]["count"], r["status"]["cookies"]["count"]), (3, 3))

    def test_bad_input_is_a_400_without_the_pasted_text(self):
        with self.assertRaises(HTTPException) as cm:
            self.chay(route.nhap_cookie_grok(NhapCookieGrok(text="dong rac " + BI_MAT_SSO)))
        self.assertEqual(cm.exception.status_code, 400)
        self.khong_ro_ri(cm.exception.detail)

    def test_the_request_model_accepts_any_length_so_validation_can_never_echo_it(self):
        # pydantic đưa nguyên giá trị vào lỗi 422 khi vi phạm ràng buộc: model không được có ràng buộc nào
        NhapCookieGrok(text="x" * 2_000_000)
        self.assertEqual(NhapCookieGrok.model_fields["text"].metadata, [])

    def test_delete_route_and_check_route_error_mapping(self):
        g.import_cookies(json_cookie_editor())
        self.assertIsNone(self.chay(route.xoa_cookie_grok())["cookies"])
        with mock.patch.object(g, "check", side_effect=g.GrokWebError("Chưa đăng nhập Grok")):
            with self.assertRaises(HTTPException) as cm:
                self.chay(route.kiem_tra_grok())
        self.assertEqual(cm.exception.status_code, 502)

    def test_routes_are_registered(self):
        paths = {r.path for r in route.bo_dinh_tuyen.routes}
        self.assertTrue({"/api/grok", "/api/grok/cookies", "/api/grok/login", "/api/grok/login/cancel", "/api/grok/test"} <= paths)


if __name__ == "__main__":
    unittest.main()
