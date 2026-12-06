"""Grok (ai/services/grok_web.py): đăng nhập bằng COOKIE dán vào. Cdp giả, không mở trình duyệt, không đụng data/ thật.
Điểm kiểm quan trọng nhất: GIÁ TRỊ cookie không bao giờ xuất hiện trong kết quả trả về, trạng thái, thông báo lỗi hay phản hồi của route."""

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.ai.models.yeu_cau import NhapCookieGrok
from backend.ai.routes import quan_ly_ai as route
from backend.ai.services import cho_xac_minh, grok_web as g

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
                  mock.patch.object(g, "_close_session"), mock.patch.object(g, "_xac_minh", cho_xac_minh.ChoXacMinh("grok"))):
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


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 50


class FakeGrok:
    """Trang Grok giả: trạng thái thẻ ảnh `[data-attachment]` theo kịch bản và các lần đọc chữ của trang."""

    def __init__(self, states=None, pages=None, nen=(0, None), lich_su="", href="https://grok.com/c/0123456789abcdef"):
        self.states = list(states or [])          # trạng thái thẻ đính kèm SAU khi đính file (số TUYỆT ĐỐI, đã gồm mức nền `nen`)
        self.pages = list(pages or [])            # câu trả lời của Grok theo từng lần đọc trang
        self.files: list = []
        self.existed: list = []
        self.typed = ""
        self.enters = 0
        self.nen = nen                            # (số file, {trạng thái: số}) đã có trên trang TRƯỚC khi đính: file của các tin cũ trong lịch sử
        self.lich_su = lich_su                    # chữ của các tin cũ, nằm TRƯỚC tin vừa gõ trên trang
        self.href = href                          # địa chỉ trang sau khi gửi (trang gốc tự chuyển sang /c/<mã>)

    def sang_trang_moi(self) -> dict:
        """Mở trang / cuộc trò chuyện MỚI (`_open`): thẻ đính kèm và tin đã gõ của lần trước biến mất. Code hỏi lại ĐÚNG MỘT lần trong cuộc mới khi cuộc cũ
        (cuộc gần nhất mà trang giả báo qua `href`) không trả lời đúng; không mô phỏng thì lần hỏi thứ hai còn nguyên thẻ đính kèm cũ và báo lỗi tải ảnh."""
        self.files, self.existed, self.typed = [], [], ""
        return {}

    def trang(self) -> str:
        if not self.typed:
            return self.lich_su
        tra_loi = self.pages.pop(0) if len(self.pages) > 1 else (self.pages[0] if self.pages else "")
        return self.lich_su + self.typed + "\n" + tra_loi

    def eval(self, cdp, sid, expression, timeout=20):
        if "input[type=file]" in expression:      # script kiểm tra cuộc cũ còn dùng được (`_cuoc_dung_duoc`): trang giả không trả gì thì không kết luận cuộc hỏng, và không được tiêu hao `pages`
            return None
        if "[data-attachment]" in expression:
            if not self.files:                    # chưa đính gì: đây là lần đọc mức nền
                return json.dumps({"n": self.nen[0], "by": dict(self.nen[1] or {}), "send": None})
            st = self.states.pop(0) if len(self.states) > 1 else (self.states[0] if self.states else {"n": 0, "by": {}, "send": None})
            return json.dumps(st)
        if "e.focus()" in expression:
            return True
        if expression == "location.href":
            return self.href
        if "document.body.innerText.length" in expression:
            return len(self.trang_khong_doc())
        if "document.body.innerText" in expression:
            return self.trang()
        return None

    def trang_khong_doc(self) -> str:
        return self.lich_su + self.typed

    def call(self, method, params=None, session=None, timeout=None):
        if method == "DOM.getDocument":
            return {"root": {"nodeId": 1}}
        if method == "DOM.querySelector":
            return {"nodeId": 9}
        if method == "DOM.setFileInputFiles":
            self.files = list(params["files"])
            self.existed = [Path(f).is_file() for f in self.files]
        if method == "Input.insertText":
            self.typed = params["text"]
        return {}


class OcrImagesTest(IsolatedCase):
    def chay(self, images, counts, fake, **kw):
        cdp = mock.Mock()
        cdp.call.side_effect = fake.call
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]

        def enter(c, s):
            fake.enters += 1
        with mock.patch.object(g, "_page", return_value=(cdp, "sid")), mock.patch.object(g, "_open", side_effect=lambda *a, **k: fake.sang_trang_moi()), mock.patch.object(g.chat_web, "_eval", fake.eval), \
                mock.patch.object(g.chat_web, "_press_enter", enter), mock.patch.object(g.time, "sleep", lambda s: None), mock.patch.object(g.time, "time", now):
            return g.ocr_images(images, "Chinese", counts, **kw)

    def san_sang(self, n):
        return [{"n": n, "by": {"uploading": n}, "send": False}, {"n": n, "by": {"ready": n}, "send": True}]

    def test_attaches_waits_for_ready_sends_with_enter_and_maps_lines_to_strips(self):
        fake = FakeGrok(states=self.san_sang(2), pages=["(đang gõ)", "(đang gõ)", "1 | 你好\n2 | 再见\nDONE"])
        out = self.chay([PNG, JPG], [2, 1], fake)
        self.assertEqual(out, ["你好", "再见", ""])
        self.assertEqual(len(fake.files), 2)
        self.assertTrue(fake.files[0].endswith(".png") and fake.files[1].endswith(".jpg"))
        self.assertTrue(all(fake.existed))
        self.assertEqual(fake.enters, 1)                                             # gửi bằng Enter (đã dò thật: chạy được)
        self.assertIn("no JSON", fake.typed)                                         # lời nhờ dạng dòng chữ thuần, không phải JSON
        self.assertIn("numbered 1 to 3", fake.typed)
        self.assertTrue(g.status()["last"]["ok"])

    def test_waits_until_every_attachment_is_ready_and_send_is_enabled(self):
        fake = FakeGrok(states=[{"n": 3, "by": {"ready": 2, "uploading": 1}, "send": False}, {"n": 3, "by": {"ready": 3}, "send": False},
                                {"n": 3, "by": {"ready": 3}, "send": True}], pages=["DONE"])
        self.chay([PNG] * 3, [1, 1, 1], fake)
        self.assertEqual(fake.states[0], {"n": 3, "by": {"ready": 3}, "send": True})   # đã đọc tới trạng thái cuối trước khi gửi
        self.assertEqual(fake.enters, 1)

    def test_a_failed_attachment_state_is_a_clear_error_and_nothing_is_sent(self):
        fake = FakeGrok(states=[{"n": 2, "by": {"ready": 1, "error": 1}, "send": False}])
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([PNG, JPG], [1, 1], fake)
        self.assertIn("error", str(cm.exception))
        self.assertEqual(fake.enters, 0)

    def test_upload_that_never_finishes_is_an_error(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([PNG, JPG], [1, 1], FakeGrok(states=[{"n": 2, "by": {"uploading": 2}, "send": False}]))
        self.assertIn("chưa nhận xong 2 ảnh", str(cm.exception))

    def test_answer_without_done_is_not_accepted(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([PNG], [1], FakeGrok(states=self.san_sang(1), pages=["1 | 你好"]))
        self.assertIn("không trả lời đúng định dạng", str(cm.exception))

    def test_a_usage_limit_message_fails_fast_so_the_next_provider_can_take_over(self):
        fake = FakeGrok(states=self.san_sang(1), pages=["x", "Bạn đã đạt giới hạn sử dụng. Hãy thử lại sau."])
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay([PNG], [1], fake)
        self.assertIn("giới hạn", str(cm.exception))

    def test_limits_validation_and_cleanup(self):
        self.assertEqual(g.OCR_IMAGES_MAX, 100)                                      # đã đo: 100 ảnh lên hết sau 11,5 giây và đọc đúng 400/400 dải
        with self.assertRaises(g.GrokWebError):
            g.ocr_images([PNG] * (g.OCR_IMAGES_MAX + 1))
        with self.assertRaises(g.GrokWebError):
            g.ocr_images([PNG], "Chinese", [1, 1])
        with self.assertRaises(g.GrokWebError):
            g.ocr_images([b""], "Chinese", [1])
        self.assertEqual(g.ocr_images([]), [])
        fake = FakeGrok(states=[{"n": 1, "by": {"uploading": 1}, "send": False}])
        with self.assertRaises(g.GrokWebError):
            self.chay([PNG], [1], fake)
        self.assertFalse(any(Path(f).exists() for f in fake.files))                  # file tạm bị dọn cả khi lỗi

    def test_cancel_check_is_called_and_its_error_goes_through(self):
        def huy():
            raise RuntimeError("Đã huỷ")
        with self.assertRaises(RuntimeError) as cm:
            self.chay([PNG], [1], FakeGrok(states=self.san_sang(1)), kiem_tra_huy=huy)
        self.assertEqual(str(cm.exception), "Đã huỷ")
        self.assertNotIsInstance(cm.exception, g.GrokWebError)


class CuocCuBiXoaTest(IsolatedCase):
    """13/11/2026: xoá hết chat trên grok.com rồi chạy quy trình thì cuộc đã nhớ (`last_session_url`) không dùng được: phải bỏ link và mở cuộc MỚI, không báo lỗi."""

    CU = "https://grok.com/c/0123456789abcdef"

    def trang(self, **kw):
        """Trạng thái trang giả sau khi mở link cuộc cũ."""
        st = {"href": self.CU, "n": 5000, "text": "lịch sử dài", "file": 1}
        st.update(kw)
        return json.dumps(st)

    def chay(self, state_json, open_loi=None):
        g.set_last_session_url(self.CU)
        mo = []

        def open_(cdp, sid, url=g.URL):
            mo.append(url)
            if open_loi and url != g.URL:
                raise g.GrokWebError(open_loi)
            return {}
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]
        with mock.patch.object(g, "_open", open_), mock.patch.object(g.chat_web, "_eval", lambda c, s, e, timeout=20: state_json if "input[type=file]" in e else 1), \
                mock.patch.object(g.time, "sleep", lambda s: None), mock.patch.object(g.time, "time", now):
            return g._mo_cuoc(mock.Mock(), "sid"), mo

    def test_cuoc_con_song_thi_dung_lai_va_giu_link(self):
        dung_lai, mo = self.chay(self.trang())
        self.assertTrue(dung_lai)
        self.assertEqual(mo, [self.CU])
        self.assertEqual(g.get_last_session_url(), self.CU)

    def test_cuoc_bi_xoa_va_trang_tu_chuyen_ve_trang_goc_thi_mo_cuoc_moi(self):
        dung_lai, mo = self.chay(self.trang(href="https://grok.com/", n=800, file=1))
        self.assertFalse(dung_lai)
        self.assertEqual(mo, [self.CU, g.URL])                                       # mở cuộc cũ, thấy bị đẩy về trang gốc rồi mở lại trang gốc
        self.assertEqual(g.get_last_session_url(), "")

    def test_cuoc_bi_xoa_bao_khong_tim_thay_thi_mo_cuoc_moi(self):
        dung_lai, mo = self.chay(self.trang(n=60, text="Không tìm thấy cuộc trò chuyện này", file=1))
        self.assertFalse(dung_lai)
        self.assertEqual(mo[-1], g.URL)
        self.assertEqual(g.get_last_session_url(), "")

    def test_cuoc_khong_co_o_chon_file_qua_han_cho_thi_mo_cuoc_moi(self):
        dung_lai, mo = self.chay(self.trang(file=0))
        self.assertFalse(dung_lai)
        self.assertEqual(mo[-1], g.URL)
        self.assertEqual(g.get_last_session_url(), "")

    def test_chu_khong_tim_thay_trong_lich_su_dai_khong_lam_mat_cuoc(self):
        dung_lai, _ = self.chay(self.trang(n=9000, text="đoạn thoại: không tìm thấy anh ta đâu", file=1))
        self.assertTrue(dung_lai)
        self.assertEqual(g.get_last_session_url(), self.CU)

    def test_mo_cuoc_cu_loi_thi_roi_ve_trang_goc(self):
        dung_lai, mo = self.chay(self.trang(), open_loi="Không thấy ô nhập của Grok")
        self.assertFalse(dung_lai)
        self.assertEqual(mo, [self.CU, g.URL])
        self.assertEqual(g.get_last_session_url(), "")

    def test_trang_goc_cung_loi_thi_nem_loi_that_va_giu_link_cu(self):
        g.set_last_session_url(self.CU)

        def open_(cdp, sid, url=g.URL):
            raise g.GrokWebError("Chưa đăng nhập Grok" if url == g.URL else "cuộc cũ lỗi")
        with mock.patch.object(g, "_open", open_):
            with self.assertRaises(g.GrokWebError) as cm:
                g._mo_cuoc(mock.Mock(), "sid")
        self.assertIn("Chưa đăng nhập", str(cm.exception))
        self.assertEqual(g.get_last_session_url(), self.CU)                          # lỗi đăng nhập không phải lỗi của cuộc cũ: không bỏ link

    def test_cuoc_cu_hong_nhung_chua_nho_link_thi_van_ve_trang_goc(self):
        """Chưa có link đã nhớ: lấy cuộc gần nhất của tài khoản; cuộc đó mở không được thì phải về trang gốc (trước đây để nguyên trang lỗi)."""
        mo = []

        def open_(cdp, sid, url=g.URL):
            mo.append(url)
            if url != g.URL:
                raise g.GrokWebError("không mở được")
            return {}
        with mock.patch.object(g, "_open", open_), mock.patch.object(g, "_lay_url_cuoc", return_value=self.CU):
            self.assertFalse(g._mo_cuoc(mock.Mock(), "sid"))
        self.assertEqual(mo, [g.URL, self.CU, g.URL])
        self.assertEqual(g.get_last_session_url(), "")

    def test_ocr_cuoc_cu_khong_co_o_chon_file_thi_mo_cuoc_moi_va_hoi_lai_mot_lan(self):
        g.set_last_session_url(self.CU)
        fake = FakeGrok(states=OcrImagesTest.san_sang(None, 1), pages=["1 | 你好\nDONE"], href="https://grok.com/c/fedcba9876543210")
        lan = {"n": 0}

        def call(method, params=None, session=None, timeout=None):
            if method == "DOM.querySelector":
                lan["n"] += 1
                return {} if lan["n"] == 1 else {"nodeId": 9}                        # lần đầu (cuộc cũ) không có ô chọn file
            return fake.call(method, params, session, timeout)
        cdp = mock.Mock()
        cdp.call.side_effect = call
        mo = []
        with mock.patch.object(g, "_page", return_value=(cdp, "sid")), mock.patch.object(g, "_open", lambda c, s, url=g.URL: mo.append(url) or {}), \
                mock.patch.object(g.chat_web, "_eval", fake.eval), mock.patch.object(g.chat_web, "_press_enter", lambda c, s: None), \
                mock.patch.object(g.time, "sleep", lambda s: None), mock.patch.object(g.time, "time", iter(range(0, 10_000_000)).__next__):
            out = g.ocr_images([PNG], "Chinese", [1])
        self.assertEqual(out, ["你好"])
        self.assertEqual(mo, [self.CU, g.URL])                                       # cuộc cũ rồi cuộc mới, đúng hai lần mở
        self.assertEqual(g.get_last_session_url(), "https://grok.com/c/fedcba9876543210")   # nhớ cuộc mới cho lần sau


class NgheAmThanhTest(IsolatedCase):
    """`nghe_am_thanh` (13/11/2026): MỘT file âm thanh, chờ tải xong rồi gửi lời nhờ, đọc câu trả lời tới dòng DONE. Trang giả như `OcrImagesTest`; CHƯA chạy với grok.com thật."""

    def chay(self, fake, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tep = Path(tmp.name) / "nghe-0.mp3"
        tep.write_bytes(b"ID3" + b"\0" * 100)
        cdp = mock.Mock()
        cdp.call.side_effect = fake.call
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]

        def enter(c, s):
            fake.enters += 1
        with mock.patch.object(g, "_page", return_value=(cdp, "sid")), mock.patch.object(g, "_open", side_effect=lambda *a, **k: fake.sang_trang_moi()), mock.patch.object(g.chat_web, "_eval", fake.eval), \
                mock.patch.object(g.chat_web, "_press_enter", enter), mock.patch.object(g.time, "sleep", lambda s: None), mock.patch.object(g.time, "time", now):
            return g.nghe_am_thanh(str(tep), "LOI NHO NGHE", **kw)

    SAN_SANG = [{"n": 1, "by": {"uploading": 1}, "send": False}, {"n": 1, "by": {"ready": 1}, "send": True}]

    def test_dinh_kem_mot_file_cho_tai_xong_gui_bang_enter_va_tra_ve_chu_khi_co_done(self):
        fake = FakeGrok(states=self.SAN_SANG, pages=["(lời nhờ vừa gõ)", "0.5 | vui | 你好\n3 | gian | 你敢骗我\nDONE"])
        bao: list = []
        out = self.chay(fake, theo_doi=bao.append)
        self.assertIn("3 | gian | 你敢骗我", out)
        self.assertIn("DONE", out)
        self.assertEqual(len(fake.files), 1)
        self.assertTrue(fake.files[0].endswith("nghe-0.mp3"))
        self.assertTrue(all(fake.existed))
        self.assertEqual(fake.enters, 1)
        self.assertTrue(fake.typed.startswith("(ref-") and fake.typed.endswith("\nLOI NHO NGHE"), "tin gắn mã riêng của lượt rồi tới lời nhờ")
        self.assertTrue(any("đang trả lời" in t for t in bao), bao)
        self.assertTrue(g.status()["last"]["ok"])

    def test_chua_tai_xong_thi_chua_gui(self):
        fake = FakeGrok(states=[{"n": 1, "by": {"uploading": 1}, "send": True}, {"n": 1, "by": {"ready": 1}, "send": True}], pages=["DONE"])
        self.chay(fake)
        self.assertEqual(fake.states[0], {"n": 1, "by": {"ready": 1}, "send": True}, "nút Gửi bật mà thẻ còn đang tải thì phải chờ tiếp")
        self.assertEqual(fake.enters, 1)

    def test_doan_im_lang_chi_co_done_la_ket_qua_hop_le(self):
        out = self.chay(FakeGrok(states=self.SAN_SANG, pages=["x", "DONE"]))
        self.assertTrue(out.rstrip().endswith("DONE"))                         # trang hiện cả đuôi lời nhờ vừa gửi trước câu trả lời nên không so bằng đúng "DONE"
        self.assertEqual(g.NGHE_DONG_RE.findall(out), [])                     # không có dòng lời nào: đoạn im lặng chỉ có DONE vẫn là kết quả hợp lệ

    def test_co_dong_nhung_khong_co_done_thi_chi_nhan_khi_chu_dung_yen_du_lau(self):
        out = self.chay(FakeGrok(states=self.SAN_SANG, pages=["x", "1 | binh_thuong | 你好"]))
        self.assertIn("你好", out)

    def test_the_bi_loi_la_loi_ro_rang_va_khong_gui_gi(self):
        fake = FakeGrok(states=[{"n": 1, "by": {"error": 1}, "send": False}])
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay(fake)
        self.assertIn("tải âm thanh", str(cm.exception))
        self.assertEqual(fake.enters, 0)

    def test_file_khong_bao_gio_len_xong_la_loi_nhac_den_dinh_dang(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay(FakeGrok(states=[{"n": 0, "by": {}, "send": None}]))
        self.assertIn("chưa nhận xong file âm thanh", str(cm.exception))
        self.assertIn("định dạng", str(cm.exception))

    def test_grok_tra_loi_nhung_khong_co_dong_loi_nao_la_loi_kem_doan_cuoi_trang(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay(FakeGrok(states=self.SAN_SANG, pages=["x", "Xin lỗi, tôi không thể nghe file âm thanh này."]))
        self.assertIn("không có dòng lời nào", str(cm.exception))
        self.assertIn("không thể nghe file", str(cm.exception))

    def test_het_luot_bao_loi_ngay_de_nguon_khac_tiep_quan(self):
        fake = FakeGrok(states=self.SAN_SANG, pages=["x", "Bạn đã đạt giới hạn sử dụng. Hãy thử lại sau."])
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay(fake)
        self.assertIn("giới hạn", str(cm.exception))

    def test_file_khong_ton_tai_va_huy_giua_chung(self):
        with self.assertRaises(g.GrokWebError):
            g.nghe_am_thanh(str(self.dir / "khong-co.mp3"), "x")

        def huy():
            raise RuntimeError("Đã huỷ")
        with self.assertRaises(RuntimeError) as cm:
            self.chay(FakeGrok(states=self.SAN_SANG), kiem_tra_huy=huy)
        self.assertEqual(str(cm.exception), "Đã huỷ")
        self.assertNotIsInstance(cm.exception, g.GrokWebError, "huỷ không bị coi là lỗi Grok để nguồn khác không tiếp quản")

    def test_dong_nhan_ra_dung_dinh_dang_va_khong_nhan_loi_nhac(self):
        self.assertEqual(len(g.NGHE_DONG_RE.findall("1.5 | vui | A\n- **2:05** | buon | B\n| 3 | gian | C |")), 3)
        self.assertEqual(g.NGHE_DONG_RE.findall("start_seconds | emotion | original sentence\n- binh_thuong: lời kể"), [])
        self.assertTrue(g.NGHE_DONE_RE.search("abc\nDONE\n"))
        self.assertIsNone(g.NGHE_DONE_RE.search("output a line containing only DONE."))


class DonChatCuTest(IsolatedCase):
    """Dọn các cuộc trò chuyện cũ: phần Python với DevTools giả, và CHÍNH script chạy trong trang bằng Node với `fetch` giả (kiểm logic giữ/xoá thật)."""

    def cdp_tra(self, value):
        cdp = mock.Mock()
        cdp.call.return_value = {"result": {"value": value}}
        return cdp

    def chay(self, value, **kw):
        cdp = self.cdp_tra(value)
        with mock.patch.object(g, "_page", return_value=(cdp, "sid")), mock.patch.object(g, "_open"):
            return g.clean_old_sessions(**kw), cdp

    def test_returns_a_summary_and_passes_keep_and_dry_run_to_the_page(self):
        kq, cdp = self.chay(json.dumps({"ok": True, "deleted": 4, "would_delete": 0, "total": 6, "starred": 1}), keep=2)
        self.assertEqual((kq["ok"], kq["provider"], kq["deleted"], kq["kept"], kq["total"], kq["starred"]), (True, "grok", 4, 2, 6, 1))
        self.assertTrue(cdp.call.call_args.args[1]["expression"].endswith("(2, false)"))
        _, cdp2 = self.chay(json.dumps({"ok": True, "would_delete": 4, "total": 6}), keep=3, dry_run=True)
        self.assertTrue(cdp2.call.call_args.args[1]["expression"].endswith("(3, true)"))

    def test_a_refusal_from_the_page_is_an_error_not_a_fake_success(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay(json.dumps({"ok": False, "deleted": 1, "error": "Xoá cuộc trò chuyện lỗi (HTTP 405)."}))
        self.assertIn("HTTP 405", str(cm.exception))
        self.assertIn("đã xoá 1", str(cm.exception))
        with self.assertRaises(g.GrokWebError):
            self.chay("không phải json")

    def test_waiting_for_login_blocks_the_clean_and_does_not_take_the_browser(self):
        with mock.patch.dict(g._login, {"state": "waiting"}):
            with self.assertRaises(g.GrokWebError):
                g.clean_old_sessions()
        self.assertTrue(g._browser_lock.acquire(blocking=False))
        g._browser_lock.release()

    def test_the_browser_lock_is_released_even_when_the_page_fails(self):
        with mock.patch.object(g, "_page", side_effect=RuntimeError("hỏng")):
            with self.assertRaises(g.GrokWebError):
                g.clean_old_sessions()
        self.assertTrue(g._browser_lock.acquire(blocking=False))
        g._browser_lock.release()

    def test_clean_all_includes_grok_only_when_signed_in(self):
        from backend.ai.services import don_dep_phien as dd
        goi = []
        tat = {"ok": True, "deleted": 0, "kept": 0, "total": 0}
        with mock.patch.object(dd.chat_web, "clean_old_sessions", return_value=tat), mock.patch.object(dd.gemini_web, "clean_old_sessions", return_value=tat), \
                mock.patch.object(dd.meta_web, "clean_old_sessions", return_value=tat), mock.patch.object(dd.chatgpt_web, "da_dang_nhap", return_value=False), \
                mock.patch.object(dd.grok_web, "clean_old_sessions", side_effect=lambda keep: goi.append(keep) or tat), \
                mock.patch.object(dd, "_update_state"), mock.patch.object(dd, "_read_state", return_value={}):
            with mock.patch.object(dd.grok_web, "da_dang_nhap", return_value=False):
                dd.clean_ai_sessions("all", 2)
            self.assertEqual(goi, [])                                           # chưa đăng nhập: 'all' không mở trình duyệt vì Grok
            with mock.patch.object(dd.grok_web, "da_dang_nhap", return_value=True):
                r = dd.clean_ai_sessions("all", 2)
            self.assertEqual(goi, [2])
            self.assertIn("grok", r["results"])
            dd.clean_ai_sessions("grok", 5)                                     # chọn riêng thì luôn chạy
            self.assertEqual(goi, [2, 5])

    def test_route_is_registered(self):
        self.assertIn("/api/grok/clean", {r.path for r in route.bo_dinh_tuyen.routes})
        with mock.patch.object(route.don_dep_phien, "clean_ai_sessions", return_value={"ok": True}) as m:
            asyncio.run(route.don_dep_phien_grok(keep=3))
        m.assert_called_once_with("grok", 3)

    # ---- script thật chạy bằng Node với fetch giả
    HARNESS = """
const script = require('fs').readFileSync(process.argv[2], 'utf8');
const [keep, dry, mode] = [Number(process.argv[3]), process.argv[4] === 'true', process.argv[5]];
let dem = 0;
const mk = (id, sua, sao) => ({conversationId: id, modifyTime: sua, starred: !!sao, title: 't' + (dem++)});
let ds = JSON.parse(process.argv[6]).map((c) => mk(c[0], c[1], c[2]));
const goi = [];
global.setTimeout = (f) => { f(); return 0; };
global.fetch = async (url, opt) => {
  opt = opt || {};
  if (opt.method === 'DELETE') {
    const id = decodeURIComponent(url.split('/').pop());
    goi.push(id);
    if (mode === 'tu_choi') return {ok: false, status: 403, json: async () => ({}), text: async () => ''};
    if (mode !== 'khong_xoa') ds = ds.filter((c) => c.conversationId !== id);
    return {ok: true, status: 200, json: async () => ({}), text: async () => '{}'};
  }
  if (mode === 'loi_ds') return {ok: false, status: 500, json: async () => ({})};
  return {ok: true, status: 200, json: async () => ({conversations: ds.slice(), textSearchMatches: []})};
};
(async () => { const f = eval(script); const out = JSON.parse(await f(keep, dry)); console.log(JSON.stringify({out, goi})); })();
"""

    def chay_node(self, ds, keep=2, dry=False, mode="ok"):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("không có Node")
        js, kich_ban = self.dir / "h.js", self.dir / "s.js"
        js.write_text(self.HARNESS, encoding="utf-8")
        kich_ban.write_text(g._CLEAN_SCRIPT, encoding="utf-8")
        p = subprocess.run([node, str(js), str(kich_ban), str(keep), "true" if dry else "false", mode, json.dumps(ds)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        d = json.loads(p.stdout.strip().splitlines()[-1])
        return d["out"], d["goi"]

    CHAT = [["a", "2026-11-12T05:00"], ["b", "2026-11-12T06:00"], ["c", "2026-11-12T07:00"], ["d", "2026-11-12T08:00"], ["e", "2026-11-12T09:00"]]

    def test_script_keeps_the_newest_two_and_deletes_the_rest(self):
        out, goi = self.chay_node(self.CHAT)
        self.assertEqual((out["ok"], out["deleted"], out["total"]), (True, 3, 5))
        self.assertEqual(sorted(goi), ["a", "b", "c"])                            # d và e mới nhất được giữ dù thứ tự API là gì

    def test_script_does_not_touch_starred_chats_and_they_do_not_count_toward_keep(self):
        ds = [["a", "2026-11-12T05:00", True], *self.CHAT[1:]]
        out, goi = self.chay_node(ds)
        self.assertEqual((out["starred"], sorted(goi)), (1, ["b", "c"]))          # a có sao: giữ; thường còn b..e, giữ d và e, xoá b và c

    def test_dry_run_only_counts(self):
        out, goi = self.chay_node(self.CHAT, dry=True)
        self.assertEqual((out["ok"], out["would_delete"], out["deleted"], goi), (True, 3, 0, []))

    def test_nothing_to_delete_when_few_chats(self):
        out, goi = self.chay_node(self.CHAT[:2])
        self.assertEqual((out["ok"], out["deleted"], goi), (True, 0, []))

    def test_http_refusal_stops_with_the_status_code(self):
        out, goi = self.chay_node(self.CHAT, mode="tu_choi")
        self.assertFalse(out["ok"])
        self.assertIn("HTTP 403", out["error"])
        self.assertEqual(len(goi), 1)                                             # dừng ngay lần đầu, không xoá dồn

    def test_deleted_chats_that_reappear_are_reported_not_counted_as_success(self):
        out, _ = self.chay_node(self.CHAT, mode="khong_xoa")
        self.assertFalse(out["ok"])
        self.assertIn("vẫn còn", out["error"])

    def test_list_failure_is_reported(self):
        out, goi = self.chay_node(self.CHAT, mode="loi_ds")
        self.assertFalse(out["ok"])
        self.assertIn("HTTP 500", out["error"])
        self.assertEqual(goi, [])


class DonFileTest(IsolatedCase):
    """Dọn file đã tải lên Grok (chừa 3 file mới nhất): phần Python với DevTools giả, và CHÍNH script chạy bằng Node với `fetch` giả."""

    def chay(self, value, **kw):
        cdp = mock.Mock()
        cdp.call.return_value = {"result": {"value": value}}
        with mock.patch.object(g, "_page", return_value=(cdp, "sid")), mock.patch.object(g, "_open"):
            return g.clean_old_files(**kw), cdp

    def test_summary_passes_keep_and_dry_run_and_never_returns_file_names(self):
        kq, cdp = self.chay(json.dumps({"ok": True, "deleted": 4, "total": 7, "nguon": "/rest/assets", "khoa_mau": ["assetId", "name"], "da_thu": ["/rest/assets -> HTTP 200"]}))
        self.assertEqual((kq["ok"], kq["deleted"], kq["kept"], kq["total"], kq["nguon"]), (True, 4, 3, 7, "/rest/assets"))
        self.assertTrue(cdp.call.call_args.args[1]["expression"].endswith("(3, false)"))
        _, cdp2 = self.chay(json.dumps({"ok": True, "would_delete": 4, "total": 7}), keep=5, dry_run=True)
        self.assertTrue(cdp2.call.call_args.args[1]["expression"].endswith("(5, true)"))

    def test_a_refusal_from_the_page_is_an_error_with_the_count_in_files(self):
        with self.assertRaises(g.GrokWebError) as cm:
            self.chay(json.dumps({"ok": False, "deleted": 2, "error": "Xoá file lỗi (HTTP 403)."}))
        self.assertIn("HTTP 403", str(cm.exception))
        self.assertIn("đã xoá 2 file", str(cm.exception))

    HARNESS = """
const script = require('fs').readFileSync(process.argv[2], 'utf8');
const [keep, dry, mode] = [Number(process.argv[3]), process.argv[4] === 'true', process.argv[5]];
let ds = JSON.parse(process.argv[6]).map((c) => ({assetId: c[0], lastUseTime: c[1], name: 'bí mật ' + c[0], isModelGenerated: c[2] === 'ai', isDeleted: c[2] === 'xoa'}));
const goi = [], ds_url = [];
global.setTimeout = (f) => { f(); return 0; };
global.fetch = async (url, opt) => {
  opt = opt || {};
  const j = (o) => ({ok: true, status: 200, json: async () => o});
  if (opt.method === 'DELETE') {
    const id = decodeURIComponent(url.split('/').pop());
    goi.push(url);
    if (mode === 'tu_choi') return {ok: false, status: 403, json: async () => ({})};
    if (mode === 'duong_phu' && url.startsWith('/rest/assets/')) return {ok: false, status: 405, json: async () => ({})};
    if (mode !== 'khong_xoa') ds = ds.filter((c) => c.assetId !== id);
    return j({});
  }
  ds_url.push(url);
  if (mode === 'khong_co_api') return {ok: false, status: 404, json: async () => ({})};
  if (mode === 'duong_dau_loi' && url.includes('orderBy')) return {ok: false, status: 400, json: async () => ({})};
  if (mode === 'trang') {
    if (!url.includes('pageToken')) return j({assets: ds.slice(0, 2), nextPageToken: 'p2'});
    return j({assets: ds.slice(2)});
  }
  return j({assets: ds.slice()});
};
(async () => { const f = eval(script); const out = JSON.parse(await f(keep, dry)); console.log(JSON.stringify({out, goi, ds_url})); })();
"""

    FILES = [["a", "2026-11-10T05:00:00Z"], ["b", "2026-11-11T06:00:00Z"], ["c", "2026-11-12T07:00:00Z"], ["d", "2026-11-13T08:00:00Z"], ["e", "2026-11-13T09:00:00Z"]]

    def chay_node(self, ds, keep=3, dry=False, mode="ok"):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("không có Node")
        js, kich_ban = self.dir / "hf.js", self.dir / "sf.js"
        js.write_text(self.HARNESS, encoding="utf-8")
        kich_ban.write_text(g._CLEAN_FILES_SCRIPT, encoding="utf-8")
        p = subprocess.run([node, str(js), str(kich_ban), str(keep), "true" if dry else "false", mode, json.dumps(ds)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        d = json.loads(p.stdout.strip().splitlines()[-1])
        return d["out"], d["goi"]

    def test_script_keeps_the_newest_three_and_deletes_the_rest(self):
        out, goi = self.chay_node(self.FILES)
        self.assertEqual((out["ok"], out["deleted"], out["total"]), (True, 2, 5))
        self.assertEqual(sorted(u.split("/")[-1] for u in goi), ["a", "b"])        # c, d, e mới nhất được giữ dù thứ tự API là gì
        self.assertEqual(out["nguon"], "/rest/assets")

    def test_images_made_by_grok_and_already_deleted_files_are_never_touched_nor_counted(self):
        ds = [["ai1", "2026-11-01T00:00:00Z", "ai"], ["xoa1", "2026-11-02T00:00:00Z", "xoa"], *self.FILES]
        out, goi = self.chay_node(ds)
        self.assertEqual((out["total"], out["deleted"]), (5, 2))                  # chỉ 5 file người dùng tải lên được tính
        self.assertEqual(sorted(u.split("/")[-1] for u in goi), ["a", "b"])       # ai1 và xoa1 (cũ nhất) không bị gọi xoá
        self.assertEqual(sum(out["phan_loai"].values()), 7)                       # thống kê vẫn thấy cả hai loại bị bỏ

    def test_order_comes_from_time_not_from_the_api_order(self):
        out, goi = self.chay_node(list(reversed(self.FILES)))
        self.assertEqual(sorted(u.split("/")[-1] for u in goi), ["a", "b"])

    def test_sample_keys_list_field_names_only_never_values(self):
        out, _ = self.chay_node(self.FILES, dry=True)
        self.assertEqual(sorted(out["khoa_mau"]), ["assetId", "isDeleted", "isModelGenerated", "lastUseTime", "name"])
        self.assertNotIn("bí mật", json.dumps(out, ensure_ascii=False))

    def test_dry_run_only_counts_and_calls_no_delete(self):
        out, goi = self.chay_node(self.FILES, dry=True)
        self.assertEqual((out["ok"], out["would_delete"], out["deleted"], goi), (True, 2, 0, []))

    def test_nothing_to_delete_when_three_files_or_fewer(self):
        out, goi = self.chay_node(self.FILES[:3])
        self.assertEqual((out["ok"], out["deleted"], goi), (True, 0, []))

    def test_falls_back_to_the_second_list_url_when_the_first_is_refused(self):
        out, _ = self.chay_node(self.FILES, dry=True, mode="duong_dau_loi")
        self.assertTrue(out["ok"])
        self.assertTrue(any("HTTP 400" in s for s in out["da_thu"]))

    def test_no_working_list_api_is_an_error_listing_every_status_tried(self):
        out, goi = self.chay_node(self.FILES, mode="khong_co_api")
        self.assertFalse(out["ok"])
        self.assertIn("HTTP 404", out["error"])
        self.assertEqual(goi, [])

    def test_follows_pagination(self):
        out, _ = self.chay_node(self.FILES, dry=True, mode="trang")
        self.assertEqual((out["total"], out["would_delete"]), (5, 2))

    def test_falls_back_to_the_other_delete_path(self):
        out, goi = self.chay_node(self.FILES, mode="duong_phu")
        self.assertEqual((out["ok"], out["deleted"]), (True, 2))
        self.assertTrue(all("assets-metadata" in u for u in goi[-2:]))

    def test_http_refusal_stops_at_the_first_file(self):
        out, goi = self.chay_node(self.FILES, mode="tu_choi")
        self.assertFalse(out["ok"])
        self.assertIn("HTTP 403", out["error"])
        self.assertEqual(len(goi), 1)

    def test_files_that_reappear_are_reported_not_counted_as_success(self):
        out, _ = self.chay_node(self.FILES, mode="khong_xoa")
        self.assertFalse(out["ok"])
        self.assertIn("vẫn còn", out["error"])

    def test_route_maps_the_error_and_is_registered(self):
        self.assertIn("/api/grok/clean-files", {r.path for r in route.bo_dinh_tuyen.routes})
        with mock.patch.object(g, "clean_old_files", return_value={"ok": True}) as m:
            asyncio.run(route.don_dep_file_grok(keep=3, dry_run=True))
        m.assert_called_once_with(3, True)
        with mock.patch.object(g, "clean_old_files", side_effect=g.GrokWebError("Chưa đăng nhập Grok")):
            with self.assertRaises(HTTPException) as cm:
                asyncio.run(route.don_dep_file_grok())
        self.assertEqual(cm.exception.status_code, 502)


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


class CuocSessionTest(IsolatedCase):
    def test_lay_url_cuoc_khi_location_href_khop(self):
        cdp = mock.Mock()
        with mock.patch.object(g.chat_web, "_eval", return_value="https://grok.com/chat/abc123xyz"):
            u = g._lay_url_cuoc(cdp, "sid")
        self.assertEqual(u, "https://grok.com/chat/abc123xyz")

    def test_lay_url_cuoc_khi_location_chua_chuyen_nhung_dom_co_the_a(self):
        cdp = mock.Mock()
        def gia_eval(c, s, expr):
            if "location.href" in expr:
                return "https://grok.com/"
            return "https://grok.com/chat/dom789"
        with mock.patch.object(g.chat_web, "_eval", side_effect=gia_eval):
            u = g._lay_url_cuoc(cdp, "sid")
        self.assertEqual(u, "https://grok.com/chat/dom789")

    def test_lay_url_cuoc_qua_api_khi_dom_chua_co(self):
        cdp = mock.Mock()
        cdp.call.return_value = {"result": {"value": "https://grok.com/chat/api_conv_123"}}
        with mock.patch.object(g.chat_web, "_eval", return_value="https://grok.com/"):
            u = g._lay_url_cuoc(cdp, "sid")
        self.assertEqual(u, "https://grok.com/chat/api_conv_123")

    def test_set_va_get_last_session_url(self):
        self.assertEqual(g.get_last_session_url(), "")
        g.set_last_session_url("https://grok.com/chat/saved_session_456")
        self.assertEqual(g.get_last_session_url(), "https://grok.com/chat/saved_session_456")
        # url không hợp lệ bị bỏ qua
        g.set_last_session_url("https://evil.com/chat/123")
        self.assertEqual(g.get_last_session_url(), "https://grok.com/chat/saved_session_456")


class RetryTest(unittest.TestCase):
    """_thu_lai_neu_cau_dau_muon: thử lại khi câu đầu Grok trả về xuất hiện muộn hơn ngưỡng."""

    def _goi(self, text_ban_dau: str, danh_sach_tra_loi: list[str], nguong: float = 10.0):
        """Gọi _thu_lai_neu_cau_dau_muon với `text_ban_dau`; mỗi lần retry, _nghe_lai_trong_trang trả danh_sach_tra_loi[i]."""
        lan = [0]
        def nghe_lai_gia(cdp, sid, prompt, kiem_tra_huy, bao, han):
            i = lan[0]
            lan[0] += 1
            return danh_sach_tra_loi[i]
        cdp, sid = object(), "sid"
        with mock.patch.object(g, "_nghe_lai_trong_trang", nghe_lai_gia):
            ket_qua = g._thu_lai_neu_cau_dau_muon(cdp, sid, text_ban_dau, nguong, None, lambda _t: None, 900)
        return ket_qua, lan[0]

    def test_cau_dau_ok_thi_khong_retry(self):
        text = "5.123 | vui | Xin chào\nDONE"
        kq, so_lan = self._goi(text, [])
        self.assertEqual(so_lan, 0)
        self.assertEqual(kq, text)

    def test_cau_dau_muon_thi_retry_mot_lan_va_dung_khi_ok(self):
        text_muon = "15.000 | vui | Muộn\nDONE"
        text_ok = "3.456 | vui | Đúng\nDONE"
        kq, so_lan = self._goi(text_muon, [text_ok])
        self.assertEqual(so_lan, 1)
        self.assertEqual(kq, text_ok)

    def test_cau_dau_muon_nhieu_lan_thi_dung_o_lan_dung_dau_ok(self):
        muon = "20.000 | vui | Muộn\nDONE"
        ok = "2.500 | binh_thuong | OK\nDONE"
        with mock.patch.object(g, "NGHE_LAI_TOI_DA", 3):
            kq, so_lan = self._goi(muon, [muon, ok])
        self.assertEqual(so_lan, 2, "dừng ngay khi câu đầu đã OK, không retry thêm")
        self.assertEqual(kq, ok)

    def test_lan_cuoi_van_muon_thi_chap_nhan_khong_raise(self):
        muon = "12.000 | vui | Vẫn muộn\nDONE"
        with mock.patch.object(g, "NGHE_LAI_TOI_DA", 3):
            kq, so_lan = self._goi(muon, [muon, muon, muon])
        self.assertEqual(so_lan, 3, "phải thử đúng NGHE_LAI_TOI_DA lần")
        self.assertEqual(kq, muon, "lần cuối dù vẫn muộn vẫn trả về, không ném lỗi")

    def test_khong_co_dong_hop_le_thi_khong_retry(self):
        """Nếu text không có dòng mốc giờ nào (ví dụ chỉ có DONE) thì không thử lại."""
        text = "DONE"
        kq, so_lan = self._goi(text, [])
        self.assertEqual(so_lan, 0)
        self.assertEqual(kq, text)

    def test_prompt_retry_co_moc_gio_cau_dau(self):
        """Prompt gửi lại phải chứa mốc giờ câu đầu để Grok biết trả lời trước đó sai ở đâu."""
        text_muon = "18.500 | vui | Muộn\nDONE"
        prompts_nhan = []
        def nghe_lai_gia(cdp, sid, prompt, kiem_tra_huy, bao, han):
            prompts_nhan.append(prompt)
            return "1.000 | vui | OK\nDONE"
        with mock.patch.object(g, "_nghe_lai_trong_trang", nghe_lai_gia):
            g._thu_lai_neu_cau_dau_muon(object(), "sid", text_muon, 10.0, None, lambda _t: None, 900)
        self.assertEqual(len(prompts_nhan), 1)
        self.assertIn("18.500", prompts_nhan[0], "prompt phải đề cập mốc giờ câu đầu sai")


class FakeGrokApi(FakeGrok):
    """Trang Grok giả có thêm API đọc của trang (`_API_TRA_LOI`): `goc` = chữ gốc của câu trả lời (None = API không có), đếm số lần hỏi API."""

    def __init__(self, goc=None, **kw):
        super().__init__(**kw)
        self.goc, self.api = goc, []

    def call(self, method, params=None, session=None, timeout=None):
        if method == "Runtime.evaluate" and "load-responses" in (params or {}).get("expression", ""):
            self.api.append(params["expression"])
            v = {"msg": self.goc, "partial": False} if self.goc else {"loi": "chưa có câu trả lời"}
            return {"result": {"value": json.dumps(v)}}
        return super().call(method, params, session, timeout)


class CatBotTest(IsolatedCase):
    """Lỗi AI web #82 (24/11/2026, ĐÃ ĐO THẬT): câu trả lời 120 dòng `số|nhãn` của Grok chỉ hiện 40 dòng rồi "80 more rows not shown." (phần còn lại không có trong DOM),
    chữ gốc qua API của trang có đủ 120 dòng. Code cũ báo "sai định dạng" dù Grok trả đúng. Nay đọc chữ gốc qua API khi trang có dấu cắt bớt."""

    def setUp(self):
        super().setUp()
        from backend.giong_noi.services import cam_xuc
        self.cam_xuc = cam_xuc
        self.prompt = cam_xuc.soan_prompt([(k, f"台词{k}") for k in range(1, 121)], "Bối cảnh", "Phim", theo_dong=True)
        self.du = "\n".join(f"{k}|{'vui' if k % 7 == 0 else 'binh_thuong'}" for k in range(1, 121))
        self.hien = "\n".join(self.du.splitlines()[:40]) + "\n\n80 more rows not shown."

    def hoi(self, fake, prompt=None, done=None):
        cdp = mock.Mock()
        cdp.call.side_effect = fake.call
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]
        self.clock = clock
        done = done or self.cam_xuc._done_cho([(so, "x") for so in range(1, 121)], theo_dong=True)
        from backend.ai.services import loi_ai_web
        with mock.patch.object(g, "_page", return_value=(cdp, "sid")), mock.patch.object(g, "_mo_cuoc", return_value=False), \
                mock.patch.object(g.chat_web, "_eval", fake.eval), mock.patch.object(g.chat_web, "_press_enter", lambda c, s: None), \
                mock.patch.object(g.time, "sleep", lambda s: None), mock.patch.object(g.time, "time", now), \
                mock.patch.object(loi_ai_web, "ghi_loi"):
            return g.hoi_chu(prompt or self.prompt, done)

    def test_trang_cat_bot_thi_doc_chu_goc_qua_api_va_nhan_du_120_dong(self):
        fake = FakeGrokApi(goc=self.du, pages=["Hiển thị thêm\nGrok\n\n" + self.hien + "\n\nNhanh"])
        out = self.hoi(fake)
        self.assertEqual(len(self.cam_xuc.doc_nhan(out, 1, 120)), 120)
        self.assertEqual(len(fake.api), 1, "chữ trang không đổi thì chỉ hỏi API một lần")
        ma = fake.typed[1:fake.typed.index(")")]
        self.assertIn(json.dumps(ma), fake.api[0], "API tìm đúng lượt theo mã vừa gõ")

    def test_trang_khong_cat_bot_thi_khong_hoi_api(self):
        fake = FakeGrokApi(goc="KHÔNG ĐƯỢC DÙNG", pages=["Grok\n\n" + self.du])
        out = self.hoi(fake)
        self.assertEqual(len(self.cam_xuc.doc_nhan(out, 1, 120)), 120)
        self.assertEqual(fake.api, [])

    def test_api_khong_co_thi_bao_trang_cat_bot_trich_cau_tra_loi_khong_trich_loi_nho(self):
        fake = FakeGrokApi(goc=None, pages=["Hiển thị thêm\nGrok\n\n" + self.hien + "\n\nNhanh"])
        with self.assertRaises(g.GrokWebError) as cm:
            self.hoi(fake)
        loi = str(cm.exception)
        self.assertIn("trang cắt bớt câu trả lời: chỉ đọc được 40/120 dòng", loi)
        self.assertIn("more rows not shown", loi)
        from backend.ai.services import loi_ai_web
        self.assertEqual(loi_ai_web.phan_loai(cm.exception), "tra_loi")
        self.assertNotIn("biên tập viên lồng tiếng", loi, "lỗi #82 chỉ trích được chính lời nhờ")

    def test_chua_tra_loi_gi_thi_bao_khong_phan_hoi(self):
        fake = FakeGrokApi(pages=["Hiển thị thêm\nGrok\n\nNhanh"])
        with self.assertRaises(g.GrokWebError) as cm:
            self.hoi(fake)
        self.assertIn("không phản hồi", str(cm.exception))
        from backend.ai.services import loi_ai_web
        self.assertEqual(loi_ai_web.phan_loai(cm.exception), "tra_loi")

    def test_nghe_am_thanh_khong_nhan_ban_cut_khi_trang_cat_bot(self):
        """Nghe: có dòng mà không thấy DONE thì từng NHẬN bản cụt sau `NGHE_YEN_LANG` giây (40 câu đầu). Nay đọc chữ gốc có đủ câu và DONE."""
        du = "\n".join(f"{k}.0 | binh_thuong | 句子{k}" for k in range(1, 121)) + "\nDONE"
        hien = "\n".join(du.splitlines()[:40]) + "\n\n80 more rows not shown."
        fake = FakeGrokApi(goc=du, states=NgheAmThanhTest.SAN_SANG, pages=["(lời nhờ vừa gõ)", hien])
        out = NgheAmThanhTest.chay(self, fake)
        self.assertIn("120.0 | binh_thuong | 句子120", out)
        self.assertTrue(g.NGHE_DONE_RE.search(out))

    def test_doc_day_du_chi_hoi_khi_dung_yen_va_co_dau_cat_bot(self):
        cdp = mock.Mock()
        with mock.patch.object(g, "_tra_loi_qua_api", return_value="ĐỦ") as api:
            d = g._DocDayDu("ref-1")
            self.assertEqual(d.chu(cdp, "sid", "1|a\n\n80 more rows not shown.", 0.5), "1|a\n\n80 more rows not shown.", "chưa đứng yên: chưa hỏi")
            self.assertEqual(d.chu(cdp, "sid", "1|a", 9.0), "1|a", "không có dấu cắt bớt: giữ chữ trang")
            self.assertEqual(d.chu(cdp, "sid", "1|a\n\n80 more rows not shown.", 2.0), "ĐỦ")
            self.assertEqual(d.chu(cdp, "sid", "1|a\n\n80 more rows not shown.", 5.0), "ĐỦ")
            self.assertEqual(api.call_count, 1)
            self.assertEqual(d.chu(cdp, "sid", "1|a\n2|b\n\n79 more rows not shown.", 2.0), "ĐỦ")
            self.assertEqual(api.call_count, 2, "chữ trang đổi thì hỏi lại")
        with mock.patch.object(g, "_tra_loi_qua_api", return_value=None):
            self.assertEqual(g._DocDayDu("ref-2").chu(cdp, "sid", "x\n3 more rows not shown.", 2.0), "x\n3 more rows not shown.", "API không có thì giữ chữ trang")

    def test_tra_loi_qua_api_khong_bao_gio_nem_loi(self):
        def cdp_tra(v):
            c = mock.Mock()
            c.call.return_value = {"result": {"value": v}}
            return c
        self.assertEqual(g._tra_loi_qua_api(cdp_tra(json.dumps({"msg": "1|vui", "partial": False})), "sid", "ref-1"), "1|vui")
        self.assertIsNone(g._tra_loi_qua_api(cdp_tra(json.dumps({"msg": "1|vu", "partial": True})), "sid", "ref-1"), "còn đang viết")
        self.assertIsNone(g._tra_loi_qua_api(cdp_tra(json.dumps({"loi": "response-node 500"})), "sid", "ref-1"))
        self.assertIsNone(g._tra_loi_qua_api(cdp_tra("không phải json"), "sid", "ref-1"))
        hong = mock.Mock()
        hong.call.side_effect = RuntimeError("kết nối đứt")
        self.assertIsNone(g._tra_loi_qua_api(hong, "sid", "ref-1"))


if __name__ == "__main__":
    unittest.main()
