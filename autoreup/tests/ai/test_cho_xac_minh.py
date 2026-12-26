"""Chờ người dùng qua màn xác minh Cloudflare (ai/services/cho_xac_minh.py) và cách ChatGPT, Claude, Grok dùng nó (lỗi AI web #59, 21/11/2026).

Người dùng: bấm Đăng nhập lại ChatGPT rồi tick ô xác minh là qua được. Trước đây (1) mỗi lượt hỏi vẫn mở trang chờ ~25 giây rồi mới báo lại
cùng lỗi (34 lần trong 2 giờ), (2) đăng nhập lại xong thẻ AI và bảng lỗi vẫn báo lỗi xác minh. Không test nào mở trình duyệt thật."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import chatgpt_web, cho_xac_minh, claude_web, grok_web, loi_ai_web
from backend.database import csdl_chinh

THU_THACH = {"input": False, "path": "/api/challenge_redirect", "title": "Just a moment..."}


class _DbTam(unittest.TestCase):
    """Bảng lỗi AI web ở CSDL tạm (hàm bọc `theo_doi` của ask/check ghi lỗi vào đó)."""

    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.tam = Path(tam.name)
        for p in (mock.patch.object(csdl_chinh, "DB_FILE", self.tam / "t.db"), mock.patch.object(csdl_chinh, "_da_khoi_tao", set())):
            p.start()
            self.addCleanup(p.stop)


class ChoXacMinhTest(unittest.TestCase):
    def test_gap_roi_het_thoi_gian_nghi(self):
        d = cho_xac_minh.ChoXacMinh("chatgpt", nghi=600)
        self.assertFalse(d.dang_cho())
        self.assertFalse(d.can_xac_minh())
        d.gap()
        self.assertTrue(d.dang_cho())
        self.assertTrue(d.can_xac_minh())
        with mock.patch.object(cho_xac_minh.time, "monotonic", return_value=d._tu + 601):
            self.assertFalse(d.dang_cho())          # quá thời gian nghỉ: lượt kế tiếp thử thật một lần
            self.assertTrue(d.can_xac_minh())       # nhưng giao diện vẫn nhắc xác minh cho tới khi vào được trang

    def test_xong_chi_danh_dau_bang_loi_khi_co_dau_hoac_vua_dang_nhap_lai(self):
        d = cho_xac_minh.ChoXacMinh("chatgpt")
        with mock.patch.object(loi_ai_web, "danh_dau_da_sua_xac_minh") as ghi:
            d.xong()                                 # lượt bình thường, chưa từng gặp xác minh: không đụng CSDL
            ghi.assert_not_called()
            d.gap()
            d.xong()
            ghi.assert_called_once_with("chatgpt")
            self.assertFalse(d.can_xac_minh())
            ghi.reset_mock()
            d.xong(dang_nhap_lai=True)               # dấu đã mất (khởi động lại server) mà người dùng vừa đăng nhập lại: vẫn đóng lỗi cũ
            ghi.assert_called_once_with("chatgpt")

    def test_thu_lai_bo_dau_ma_khong_dong_loi(self):
        d = cho_xac_minh.ChoXacMinh("grok")
        d.gap()
        with mock.patch.object(loi_ai_web, "danh_dau_da_sua_xac_minh") as ghi:
            d.thu_lai()
        ghi.assert_not_called()
        self.assertFalse(d.dang_cho())

    def test_ghi_bang_loi_hong_khong_lam_hong_luot_da_thanh_cong(self):
        d = cho_xac_minh.ChoXacMinh("claude")
        d.gap()
        with mock.patch.object(loi_ai_web, "danh_dau_da_sua_xac_minh", side_effect=RuntimeError("CSDL khoá")):
            d.xong()
        self.assertFalse(d.can_xac_minh())

    def test_thong_bao_neu_cach_xu_ly_truoc_va_van_duoc_ghi_vao_bang_loi(self):
        for tb, nut in ((chatgpt_web.MSG_THU_THACH, "Đăng nhập lại ChatGPT"), (claude_web.THU_THACH_THONG_BAO, "Đăng nhập lại Claude"),
                        (grok_web.MSG_CLOUDFLARE, "Đăng nhập lại Grok")):        # đúng chữ trên nút của thẻ AI
            with self.subTest(tb=tb[:20]):
                self.assertIn("Cloudflare", tb)
                self.assertLess(tb.index("Cách xử lý"), 160)           # trạng thái AI ở Tổng quan chỉ hiện ~160 ký tự đầu
                self.assertIn(nut, tb)
                self.assertIn("tick ô xác minh", tb)
                self.assertNotIn("dán kết quả thủ công", tb)          # cách chưa từng có, đã bỏ khỏi lời khuyên
                self.assertEqual(loi_ai_web.phan_loai(RuntimeError(tb)), "khac")
        self.assertIn("cf_clearance", grok_web.MSG_CLOUDFLARE)


class BangLoiTest(_DbTam):
    def test_chi_dong_loi_cloudflare_moi_cua_dung_nguon(self):
        cf = chatgpt_web.ChatGPTWebError(chatgpt_web.MSG_THU_THACH)
        ma_cf = loi_ai_web.ghi_loi("chatgpt", "hỏi", cf)
        ma_khac = loi_ai_web.ghi_loi("chatgpt", "hỏi", chatgpt_web.ChatGPTWebError("ChatGPT trả về kết quả sai định dạng."))
        ma_claude = loi_ai_web.ghi_loi("claude", "hỏi", claude_web.ClaudeWebError(claude_web.THU_THACH_THONG_BAO))
        self.assertEqual(loi_ai_web.danh_dau_da_sua_xac_minh("chatgpt"), 1)
        trang_thai = {r["id"]: r["trang_thai"] for r in loi_ai_web.liet_ke()}
        self.assertEqual(trang_thai, {ma_cf: "da_sua", ma_khac: "moi", ma_claude: "moi"})
        # gặp lại (lỗi mới, cùng câu) thì dòng cũ mở lại như mọi lỗi lặp lại
        self.assertEqual(loi_ai_web.ghi_loi("chatgpt", "hỏi", chatgpt_web.ChatGPTWebError(chatgpt_web.MSG_THU_THACH)), ma_cf)
        dong = next(r for r in loi_ai_web.liet_ke() if r["id"] == ma_cf)
        self.assertEqual((dong["trang_thai"], dong["so_lan"]), ("moi", 2))


class _AiTam(_DbTam):
    """Một module AI web (chatgpt_web / claude_web) với cấu hình tạm, dấu xác minh mới, trạng thái lần dùng và đăng nhập riêng của test."""
    mod = None
    nguon = ""

    def setUp(self):
        super().setUp()
        m = self.mod
        self.dau = cho_xac_minh.ChoXacMinh(self.nguon)
        for p in (mock.patch.object(m, "CONFIG_FILE", self.tam / "cfg.json"), mock.patch.object(m, "_xac_minh", self.dau),
                  mock.patch.object(m, "_last", {"ok": None, "message": "", "at": 0.0}),
                  mock.patch.object(m, "_login", {"state": "idle", "message": "", "started_at": 0.0}),
                  mock.patch.object(m, "_browser_lock", threading.Lock()), mock.patch.object(m, "_session", None),
                  mock.patch.object(m, "_close_session"), mock.patch.object(m.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)


class ChatGPTTest(_AiTam):
    mod = chatgpt_web
    nguon = "chatgpt"

    def test_dang_cho_xac_minh_thi_bao_ngay_khong_mo_trang(self):
        self.dau.gap()
        with mock.patch.object(chatgpt_web, "_page", side_effect=AssertionError("không được mở trang")), \
                mock.patch.object(chatgpt_web, "_hoi_mot_lan", side_effect=AssertionError("không được hỏi")):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
                chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(str(cm.exception), chatgpt_web.MSG_THU_THACH)
        self.assertFalse(chatgpt_web._browser_lock.locked())

    def test_het_thoi_gian_nghi_thi_thu_that_mot_lan(self):
        self.dau.gap()
        self.dau.nghi = 0
        with mock.patch.object(chatgpt_web, "_hoi_mot_lan", return_value=("ok", "https://chatgpt.com/c/abc")) as hoi:
            self.assertEqual(chatgpt_web.ask("p", lambda t: True), ("ok", "https://chatgpt.com/c/abc"))
        hoi.assert_called_once()

    def test_cho_o_chat_gap_xac_minh_thi_ghi_dau_vao_duoc_trang_thi_xoa(self):
        with mock.patch.object(chatgpt_web, "_state", return_value=THU_THACH), mock.patch.object(claude_web, "THU_THACH_CHO", 0):
            with self.assertRaises(chatgpt_web.ChatGPTWebError):
                chatgpt_web._cho_o_chat(None, None, "", 5)
        self.assertTrue(chatgpt_web.status()["xac_minh"])
        with mock.patch.object(chatgpt_web, "_state", return_value={"input": True, "path": "/"}), mock.patch.object(chatgpt_web, "_can_dang_nhap", return_value=False), \
                mock.patch.object(loi_ai_web, "danh_dau_da_sua_xac_minh") as ghi:
            chatgpt_web._cho_o_chat(None, None, "", 5)
        self.assertFalse(chatgpt_web.status()["xac_minh"])
        ghi.assert_called_once_with("chatgpt")

    def test_kiem_tra_van_mo_trang_that_khi_dang_cho(self):
        self.dau.gap()
        cdp = mock.Mock()
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "sid")), mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}):
            self.assertTrue(chatgpt_web.check()["ok"])
        cdp.call.assert_called()                     # Page.navigate thật

    def _dang_nhap(self, trang_sau: dict):
        """Chạy `_login_run` với cửa sổ thường đã đóng và trang kiểm tra lại là `trang_sau`."""
        proc = mock.Mock()
        proc.poll.return_value = 0
        chatgpt_web._browser_lock.acquire()          # login_start giữ khoá, _login_run nhả
        with mock.patch.object(chatgpt_web.chat_web, "_launch_plain", return_value=proc), mock.patch.object(chatgpt_web, "_page", return_value=(mock.Mock(), "sid")), \
                mock.patch.object(chatgpt_web, "_state", return_value=trang_sau), mock.patch.object(chatgpt_web, "_can_dang_nhap", return_value=False), \
                mock.patch.object(claude_web, "THU_THACH_CHO", 0), mock.patch.object(chatgpt_web, "READY_TIMEOUT", 1):
            chatgpt_web._login_run()
        self.assertFalse(chatgpt_web._browser_lock.locked())

    def test_dang_nhap_lai_xong_thi_bo_loi_cu_va_dong_loi_xac_minh(self):
        chatgpt_web._set_last(False, chatgpt_web.MSG_THU_THACH)
        ma = loi_ai_web.ghi_loi("chatgpt", "hỏi", chatgpt_web.ChatGPTWebError(chatgpt_web.MSG_THU_THACH))
        self.dau.gap()
        self._dang_nhap({"input": True, "path": "/"})
        st = chatgpt_web.status()
        self.assertEqual(st["login"]["state"], "done")
        self.assertIs(st["last"]["ok"], True)        # thẻ ChatGPT không còn "Lần dùng gần nhất lỗi: ...Cloudflare..."
        self.assertFalse(st["xac_minh"])
        self.assertEqual(next(r for r in loi_ai_web.liet_ke() if r["id"] == ma)["trang_thai"], "da_sua")

    def test_dang_nhap_lai_ma_van_bi_xac_minh_thi_bao_va_giu_dau(self):
        self._dang_nhap(THU_THACH)
        st = chatgpt_web.status()
        self.assertEqual(st["login"]["state"], "failed")
        self.assertIn("Cloudflare", st["login"]["message"])
        self.assertTrue(st["xac_minh"])


class ClaudeTest(_AiTam):
    mod = claude_web
    nguon = "claude"

    def test_dang_cho_xac_minh_thi_bao_ngay_khong_mo_trang(self):
        self.dau.gap()
        with mock.patch.object(claude_web, "_hoi_mot_lan", side_effect=AssertionError("không được hỏi")):
            with self.assertRaises(claude_web.ClaudeWebError) as cm:
                claude_web.ask("p", lambda t: True)
        self.assertEqual(str(cm.exception), claude_web.THU_THACH_THONG_BAO)
        self.assertTrue(claude_web.status()["xac_minh"])


class GrokTest(_DbTam):
    def setUp(self):
        super().setUp()
        self.dau = cho_xac_minh.ChoXacMinh("grok")
        for p in (mock.patch.object(grok_web, "_xac_minh", self.dau), mock.patch.object(grok_web, "CONFIG_FILE", self.tam / "g.json"),
                  mock.patch.object(grok_web, "COOKIE_FILE", self.tam / "c.json"), mock.patch.object(grok_web, "_close_session"),
                  mock.patch.object(grok_web.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_mo_trang_khi_dang_cho_thi_bao_ngay(self):
        self.dau.gap()
        cdp = mock.Mock()
        with self.assertRaises(grok_web.GrokWebError) as cm:
            grok_web._open(cdp, "sid")
        self.assertEqual(str(cm.exception), grok_web.MSG_CLOUDFLARE)
        cdp.call.assert_not_called()

    def test_kiem_tra_va_dang_nhap_mo_trang_that_va_vao_duoc_thi_xoa_dau(self):
        self.dau.gap()
        cdp = mock.Mock()
        with mock.patch.object(grok_web, "_state", return_value={"input": True, "login_cta": False, "cloudflare": False}), \
                mock.patch.object(loi_ai_web, "danh_dau_da_sua_xac_minh") as ghi:
            grok_web._open(cdp, "sid", that=True)
        cdp.call.assert_called()
        self.assertFalse(self.dau.can_xac_minh())
        ghi.assert_called_once_with("grok")

    def test_cloudflare_khong_qua_thi_ghi_dau(self):
        with mock.patch.object(grok_web, "_state", return_value={"input": False, "cloudflare": True}), mock.patch.object(grok_web, "CLOUDFLARE_CHO", -1):
            with self.assertRaises(grok_web.GrokWebError):
                grok_web._open(mock.Mock(), "sid")
        self.assertTrue(grok_web.status()["xac_minh"])

    def test_nhap_cookie_moi_thi_luot_sau_thu_that(self):
        self.dau.gap()
        grok_web.import_cookies("# Netscape HTTP Cookie File\n.grok.com\tTRUE\t/\tTRUE\t4102444800\tcf_clearance\tGIA_TRI_GIA")
        self.assertFalse(self.dau.dang_cho())


if __name__ == "__main__":
    unittest.main()
