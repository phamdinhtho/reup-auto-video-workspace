"""Meta AI web (ai/services/meta_web.py): trạng thái, nhận biết đã đăng nhập, kiểm tra phiên và đăng nhập, không mở trình duyệt thật."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.ai.routes import quan_ly_ai as routes
from backend.ai.services import meta_web as mw
from backend.ai.services import chat_web


class MetaCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._p = [mock.patch.object(mw, "CONFIG_FILE", Path(self._tmp.name) / "metaweb.json"),
                   mock.patch.object(mw, "_session", None), mock.patch.object(mw.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe")]
        for p in self._p:
            p.start()
        mw._login.update(state="idle", message="")
        mw._last.update(ok=None, message="")

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        self._tmp.cleanup()


class StatusTest(MetaCase):
    def test_default_status_is_logged_out_with_browser_found(self):
        s = mw.status()
        self.assertEqual((s["label"], s["logged_in_at"], s["browser"], s["login"]["state"]), ("Meta AI", "", True, "idle"))

    def test_no_browser_is_reported(self):
        with mock.patch.object(mw.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value=None):
            self.assertFalse(mw.status()["browser"])
            with self.assertRaises(HTTPException) as cm:
                mw.login_start()
        self.assertEqual(cm.exception.status_code, 503)


class SignedInTest(unittest.TestCase):
    def test_needs_an_input_and_no_login_prompt(self):
        self.assertTrue(mw.signed_in({"input": True, "login_cta": False}))
        self.assertFalse(mw.signed_in({"input": True, "login_cta": True}))        # có ô nhập nhưng trang còn mời đăng nhập
        self.assertFalse(mw.signed_in({"input": False, "login_cta": False}))
        self.assertFalse(mw.signed_in({}))


class CheckTest(MetaCase):
    def fake_page(self, states):
        cdp = mock.Mock()
        states = iter(states)
        return mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_state", lambda *a: next(states))

    def test_signed_in_returns_file_inputs_so_we_can_see_if_mp4_is_accepted(self):
        page, state = self.fake_page([{"input": True, "login_cta": False, "files": [{"accept": "image/*,video/mp4", "multiple": True}], "attach": True}])
        with page, state:
            out = mw.check()
        self.assertTrue(out["ok"])
        self.assertEqual(out["files"], [{"accept": "image/*,video/mp4", "multiple": True}])
        self.assertTrue(out["attach"])
        self.assertTrue(mw._last["ok"])

    def test_login_prompt_means_not_signed_in(self):
        page, state = self.fake_page([{"input": False, "login_cta": True}])
        with page, state, self.assertRaises(mw.MetaWebError) as cm:
            mw.check()
        self.assertIn("Chưa đăng nhập", str(cm.exception))
        self.assertFalse(mw._last["ok"])

    def test_page_that_never_shows_an_input_is_a_clear_error(self):
        page, _ = self.fake_page([])
        clock = iter(range(0, 10000, 20))
        with page, mock.patch.object(mw, "_state", lambda *a: {}), mock.patch.object(mw.time, "sleep", lambda s: None), \
                mock.patch.object(mw.time, "time", lambda: next(clock)):
            with self.assertRaises(mw.MetaWebError) as cm:
                mw.check()
        self.assertIn("META_INPUT_SELECTOR", str(cm.exception))

    def test_lock_is_released_after_an_error(self):
        page, state = self.fake_page([{"input": False, "login_cta": True}])
        with page, state, self.assertRaises(mw.MetaWebError):
            mw.check()
        self.assertTrue(mw._browser_lock.acquire(blocking=False))
        mw._browser_lock.release()


class MoTrangKhongChoTimDoanChatTest(MetaCase):
    def test_khong_co_dia_chi_thi_mo_thang_trang_chu_khong_cho_tim_doan_chat_gan_nhat(self):
        """29/11/2026: trước đây mở trang chủ rồi chờ 10 giây tìm liên kết "/c/" | "/chat/" (đoạn chat Meta là `/prompt/<mã>` nên không bao giờ thấy)."""
        cdp = mock.Mock()
        with mock.patch.object(mw, "_state", return_value={"input": True, "login_cta": False}), mock.patch.object(mw.chat_web, "_eval") as ev, \
                mock.patch.object(mw, "get_last_session_url", return_value="https://www.meta.ai/prompt/aaaaaaaa-1111-2222-3333-444444444444"):
            mw._open_chat(cdp, "sid")
        dieu_huong = [c.args[1]["url"] for c in cdp.call.call_args_list if c.args[0] == "Page.navigate"]
        self.assertEqual(dieu_huong, [mw.URL], "không có `url` thì trang chủ, KHÔNG mở đoạn chat của lần nghe video")
        ev.assert_not_called()

    def test_la_doan_chat_meta(self):
        self.assertTrue(mw._la_doan_chat_meta("https://www.meta.ai/prompt/aaaaaaaa-1111-2222-3333-444444444444"))
        for sai in ("", "https://www.meta.ai/", "https://www.meta.ai/c/123", "https://www.meta.ai/prompt/xx",
                    "https://evil.example/prompt/aaaaaaaa-1111-2222-3333-444444444444", "http://www.meta.ai/prompt/aaaaaaaa-1111-2222-3333-444444444444"):
            self.assertFalse(mw._la_doan_chat_meta(sai), sai)


class TabBiDongTest(MetaCase):
    """Lỗi AI web #110 (29/11/2026): bấm Kiểm tra Meta AI hai lần liền đều báo "Không điều khiển được trình duyệt (RuntimeError: Session with given id not found.)".
    Đo bằng Edge thật cùng ngày: câu DevTools đó nghĩa là tab đã bị đóng từ ngoài (trình duyệt chung đang hiện, cửa sổ có thể bị đóng tay)."""

    def chay_check(self, loi_mo):
        mo = mock.Mock(side_effect=loi_mo)
        with mock.patch.object(mw, "_page", return_value=(mock.Mock(), "sid")) as page, mock.patch.object(mw, "_open_chat", mo), \
                mock.patch.object(mw, "_close_session") as dong:
            try:
                return mw.check(), mo, page, dong
            except mw.MetaWebError as e:
                return e, mo, page, dong

    def test_nhan_ra_cau_devtools_cua_tab_da_dong(self):
        self.assertTrue(chat_web.tab_da_dong(RuntimeError("Session with given id not found.")))
        self.assertTrue(chat_web.tab_da_dong(RuntimeError("No target with given id found")))
        self.assertFalse(chat_web.tab_da_dong(RuntimeError("Trình duyệt không trả lời (Runtime.evaluate)")))   # trang sập: treo tới hết giờ, không phải tab đóng
        self.assertFalse(chat_web.tab_da_dong(RuntimeError("Could not find node with given id")))            # nút trên trang cũ, tab vẫn còn
        self.assertFalse(chat_web.tab_da_dong(RuntimeError("Đã huỷ")))

    def test_tab_bi_dong_thi_mo_cua_so_moi_thu_lai_mot_lan(self):
        out, mo, page, dong = self.chay_check([RuntimeError("Session with given id not found."), {"input": True, "login_cta": False}])
        self.assertIsInstance(out, dict)
        self.assertTrue(out["ok"])
        self.assertEqual((mo.call_count, page.call_count, dong.call_count), (2, 2, 1), "bỏ cửa sổ cũ rồi mở cửa sổ mới đúng một lần")
        self.assertTrue(mw._last["ok"])

    def test_tab_bi_dong_ca_hai_lan_thi_bao_ro_va_giu_cau_devtools_o_chan_doan(self):
        e, mo, _, _ = self.chay_check(RuntimeError("Session with given id not found."))
        self.assertIsInstance(e, mw.MetaWebError)
        self.assertEqual(str(e), mw.THONG_BAO_TAB_DONG)
        self.assertNotIn("Session with given id", str(e), "thông báo là câu tiếng Việt, câu DevTools chỉ ở dòng Chẩn đoán")
        self.assertIn("Session with given id not found", e.chan_doan)
        self.assertEqual(mo.call_count, 2, "chỉ thử lại một lần")
        self.assertFalse(mw._last["ok"])
        self.assertTrue(mw._browser_lock.acquire(blocking=False))
        mw._browser_lock.release()

    def test_loi_devtools_khac_khong_thu_lai_va_giu_cau_bao_cu(self):
        e, mo, _, dong = self.chay_check(RuntimeError("Trình duyệt không trả lời (Page.navigate)"))
        self.assertIsInstance(e, mw.MetaWebError)
        self.assertIn("Không điều khiển được trình duyệt (RuntimeError: Trình duyệt không trả lời", str(e))
        self.assertEqual(mo.call_count, 1)
        self.assertEqual(dong.call_count, 1, "vẫn đóng cửa sổ hỏng để lần sau mở lại")


class MoTrangLoiMangTest(MetaCase):
    """Đo thật 24/11/2026: 1 trong 5 lần mở meta.ai liền nhau, cả trang chỉ là "AsyncSocketException: Network error, type = Network error, errno = 104 (Connection
    reset by peer)". Code cũ chờ đủ 45 giây rồi báo "Không thấy ô nhập... giao diện trang có thể đã đổi"; nay tải lại ngay, tối đa `MO_LAI_LOI_MANG` lần."""

    LOI = {"input": False, "login_cta": False, "loi_mang": "AsyncSocketException: Network error, type = Network error, errno = 104 (Connection reset by peer)"}

    def mo(self, states):
        cdp, it = mock.Mock(), iter(states)
        with mock.patch.object(mw, "_state", lambda *a: next(it)), mock.patch.object(mw.time, "sleep", lambda s: None):
            try:
                return mw._open_chat(cdp, "sid", force_new=True), cdp
            finally:
                self.dieu_huong = [c.args[1]["url"] for c in cdp.call.call_args_list if c.args[0] == "Page.navigate"]

    def test_trang_loi_mang_thi_tai_lai_ngay_va_mo_duoc(self):
        st, _ = self.mo([self.LOI, {"input": True, "login_cta": False}])
        self.assertTrue(mw.signed_in(st))
        self.assertEqual(self.dieu_huong, [mw.URL, mw.URL])

    def test_loi_mang_mai_thi_bao_dung_nguyen_nhan_khong_phai_giao_dien(self):
        with self.assertRaises(mw.MetaWebError) as cm:
            self.mo([self.LOI] * 10)
        loi = str(cm.exception)
        self.assertIn("lỗi mạng", loi)
        self.assertIn("Connection reset", loi)
        self.assertNotIn("giao diện", loi)
        self.assertEqual(len(self.dieu_huong), 1 + mw.MO_LAI_LOI_MANG)
        from backend.ai.services import loi_ai_web
        self.assertNotEqual(loi_ai_web.phan_loai(cm.exception), "giao_dien")

    def test_khong_thay_o_nhap_thi_loi_kem_chan_doan_trang_va_giu_nguyen_cau_bao(self):
        """Lỗi AI web #95 (25/11/2026): "Không thấy ô nhập" không cho biết trang đang hiện gì. Chẩn đoán vào dòng riêng, câu báo giữ nguyên để lỗi cũ gộp cùng dòng."""
        cdp = mock.Mock()
        cd = 'máy www.meta.ai, đường dẫn /, trang complete, tiêu đề "Meta AI", chữ 12 ký tự "Đã xảy ra lỗi", ô nhập 0/1 đang hiện, nút Thử lại'
        goi = []

        def gia_eval(c, s, js, timeout=20):
            goi.append(js)
            return cd if js == mw._js(mw._CHAN_DOAN_TRANG) else None
        with mock.patch.object(mw, "_state", lambda *a: {"input": False, "login_cta": False}), mock.patch.object(mw.time, "sleep", lambda s: None), \
                mock.patch.object(mw, "READY_TIMEOUT", 0.05), mock.patch.object(mw.chat_web, "_eval", gia_eval):
            with self.assertRaises(mw.MetaWebError) as cm:
                mw._open_chat(cdp, "sid", force_new=True)
        self.assertTrue(str(cm.exception).startswith("Không thấy ô nhập của Meta AI: giao diện trang có thể đã đổi"))
        self.assertEqual(cm.exception.chan_doan, cd)
        js = mw._js(mw._CHAN_DOAN_TRANG)
        self.assertIn(json.dumps(mw.INPUT_SELECTOR), js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("document.cookie", js)


class StateScriptTest(unittest.TestCase):
    def test_script_embeds_the_input_selector_and_never_reads_storage(self):
        js = mw._js(mw._STATE_SCRIPT)
        self.assertIn(json.dumps(mw.INPUT_SELECTOR), js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("document.cookie", js)


class LoginTest(MetaCase):
    def test_login_start_marks_waiting_and_a_second_start_does_not_open_another_window(self):
        with mock.patch.object(mw.threading, "Thread") as thread:
            first = mw.login_start()
            second = mw.login_start()
        self.assertEqual(first["login"]["state"], "waiting")
        self.assertEqual(second["login"]["state"], "waiting")
        thread.assert_called_once()
        mw._browser_lock.release()

    def test_login_blocked_while_the_browser_is_in_use(self):
        mw._browser_lock.acquire()
        try:
            with self.assertRaises(HTTPException) as cm:
                mw.login_start()
        finally:
            mw._browser_lock.release()
        self.assertEqual(cm.exception.status_code, 409)

    def test_cancel_sets_the_flag(self):
        mw._login_cancel.clear()
        mw.login_cancel()
        self.assertTrue(mw._login_cancel.is_set())
        mw._login_cancel.clear()


class LoginLoiNeuRoBuocTest(MetaCase):
    """Lỗi bất ngờ khi đăng nhập (25/11/2026, người dùng chỉ thấy "Không mở được cửa sổ đăng nhập (RuntimeError)"): nói đúng bước hỏng và kèm nội dung lỗi."""

    def _chay(self, launch=None, page=None):
        proc = mock.Mock()
        proc.poll.return_value = 0                        # người dùng đã đóng cửa sổ đăng nhập
        mw._browser_lock.acquire()                        # login_start giữ khoá, _login_run nhả
        with mock.patch.object(mw.chat_web, "_launch_plain", side_effect=launch, return_value=proc), \
                mock.patch.object(mw, "_page", side_effect=page, return_value=(mock.Mock(), "sid")), mock.patch.object(mw, "_open_chat"):
            mw._login_run()
        self.assertFalse(mw._browser_lock.locked())
        return mw.status()["login"]

    def test_loi_khi_kiem_tra_phien_sau_khi_dong_cua_so(self):
        dn = self._chay(page=RuntimeError("Cửa sổ trình duyệt đã đóng"))
        self.assertEqual(dn["state"], "failed")
        self.assertIn("Không kiểm tra được phiên đăng nhập", dn["message"])
        self.assertIn("RuntimeError: Cửa sổ trình duyệt đã đóng", dn["message"])

    def test_loi_khi_mo_cua_so(self):
        dn = self._chay(launch=OSError("Access is denied"))
        self.assertIn("Không mở được cửa sổ đăng nhập (OSError: Access is denied)", dn["message"])

    def test_dang_nhap_xong_van_bao_done(self):
        self.assertEqual(self._chay()["state"], "done")


class RouteTest(MetaCase):
    def test_status_and_test_routes(self):
        self.assertEqual(asyncio.run(routes.lay_trang_thai_meta())["label"], "Meta AI")
        with mock.patch.object(mw, "check", side_effect=mw.MetaWebError("Chưa đăng nhập Meta AI")):
            with self.assertRaises(HTTPException) as cm:
                asyncio.run(routes.kiem_tra_meta())
        self.assertEqual(cm.exception.status_code, 502)

    def test_profile_is_separate_from_deepseek_and_gemini(self):
        from backend.ai.services import gemini_web
        self.assertEqual(mw.PROFILE.name, "meta-web")
        self.assertNotEqual(mw.PROFILE, chat_web._profile_dir())
        self.assertNotEqual(mw.PROFILE, gemini_web.PROFILE)


if __name__ == "__main__":
    unittest.main()


class LoginTwiceDoesNotDeadlockTest(unittest.TestCase):
    """login_start bấm lần hai khi cửa sổ đang chờ từng tự khoá chết (giữ _login_lock rồi gọi status() cũng cần khoá đó)."""

    def run_with_timeout(self, fn, seconds=5):
        import threading
        out = {}
        t = threading.Thread(target=lambda: out.update(v=fn()), daemon=True)
        t.start()
        t.join(seconds)
        self.assertFalse(t.is_alive(), "login_start bị treo (khoá chết)")
        return out["v"]

    def check_module(self, mod):
        with mock.patch.object(mod.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), mock.patch.dict(mod._login, {"state": "waiting", "message": "x"}):
            st = self.run_with_timeout(mod.login_start)
        self.assertEqual(st["login"]["state"], "waiting")

    def test_meta(self):
        self.check_module(mw)

    def test_deepseek(self):
        with mock.patch.object(chat_web, "CONFIG_FILE", Path(tempfile.gettempdir()) / "khong-ton-tai-webchat.json"):
            self.check_module(chat_web)

    def test_gemini(self):
        from backend.ai.services import gemini_web
        with mock.patch.object(gemini_web, "CONFIG_FILE", Path(tempfile.gettempdir()) / "khong-ton-tai-gemini.json"):
            self.check_module(gemini_web)
