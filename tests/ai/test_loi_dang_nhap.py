"""Câu báo lỗi bất ngờ khi đăng nhập AI web chat (chat_web.loi_dang_nhap, 25/11/2026): mọi module nói đúng bước hỏng và kèm nội dung lỗi.

Người dùng chỉ thấy "Không mở được cửa sổ đăng nhập (RuntimeError)" ở Meta AI dù cửa sổ đã mở: lỗi thật nằm ở bước kiểm tra phiên sau
khi đóng cửa sổ. Không mở trình duyệt thật: mở cửa sổ, lấy trang và đóng phiên đều giả lập."""

import unittest
from unittest import mock

from backend.ai.services import chat_web, chatgpt_web, claude_web, gemini_web, grok_web, meta_web, qwen_web

MODULE = {"DeepSeek": chat_web, "ChatGPT": chatgpt_web, "Claude": claude_web, "Gemini": gemini_web, "Grok": grok_web,
          "Meta AI": meta_web, "Qwen": qwen_web}


class CauBaoLoiTest(unittest.TestCase):
    def test_hai_buoc_va_noi_dung_loi(self):
        self.assertEqual(chat_web.loi_dang_nhap(OSError("Access is denied"), False),
                         "Không mở được cửa sổ đăng nhập (OSError: Access is denied). Bấm nút để thử lại.")
        self.assertEqual(chat_web.loi_dang_nhap(RuntimeError("Cửa sổ trình duyệt đã đóng"), True),
                         "Không kiểm tra được phiên đăng nhập sau khi đóng cửa sổ (RuntimeError: Cửa sổ trình duyệt đã đóng). Bấm nút để thử lại.")

    def test_loi_khong_co_noi_dung_chi_ghi_loai(self):
        self.assertIn("(RuntimeError).", chat_web.loi_dang_nhap(RuntimeError(), True))

    def test_noi_dung_dai_bi_cat_va_gop_dong(self):
        tb = chat_web.loi_dang_nhap(RuntimeError("dòng 1\n  dòng 2 " + "x" * 500), False)
        self.assertIn("RuntimeError: dòng 1 dòng 2 x", tb)
        self.assertNotIn("\n", tb)
        self.assertLess(len(tb), 220)


class MoiModuleTest(unittest.TestCase):
    """Chạy `_login_run` của từng module với cửa sổ đăng nhập đã đóng (proc.poll() = 0)."""

    def _chay(self, mod, launch=None, page=None) -> dict:
        proc = mock.Mock()
        proc.poll.return_value = 0                        # người dùng đã đóng cửa sổ đăng nhập
        cu = dict(mod._login)
        self.addCleanup(lambda: (mod._login.clear(), mod._login.update(cu)))
        mod._browser_lock.acquire()                       # login_start giữ khoá, _login_run nhả
        with mock.patch.object(chat_web, "_launch_plain", side_effect=launch, return_value=proc), \
                mock.patch.object(mod, "_close_session"), \
                mock.patch.object(mod, "_page", side_effect=page, return_value=(mock.Mock(), "sid")):
            mod._login_run()
        self.assertFalse(mod._browser_lock.locked())
        return dict(mod._login)

    def test_loi_khi_kiem_tra_phien_sau_khi_dong_cua_so(self):
        for ten, mod in MODULE.items():
            with self.subTest(ten):
                dn = self._chay(mod, page=RuntimeError("Trình duyệt không trả lời (Target.attachToTarget)"))
                self.assertEqual(dn["state"], "failed")
                self.assertEqual(dn["message"], "Không kiểm tra được phiên đăng nhập sau khi đóng cửa sổ "
                                                "(RuntimeError: Trình duyệt không trả lời (Target.attachToTarget)). Bấm nút để thử lại.")

    def test_loi_khi_mo_cua_so(self):
        for ten, mod in MODULE.items():
            with self.subTest(ten):
                dn = self._chay(mod, launch=OSError("Access is denied"))
                self.assertEqual(dn["state"], "failed")
                self.assertEqual(dn["message"], "Không mở được cửa sổ đăng nhập (OSError: Access is denied). Bấm nút để thử lại.")

    def test_loi_co_chu_dich_van_giu_nguyen_cau(self):
        for ten, mod in MODULE.items():
            with self.subTest(ten):
                dn = self._chay(mod, page=chat_web.WebChatError("Đang đăng nhập ở cửa sổ khác."))
                self.assertEqual((dn["state"], dn["message"]), ("failed", "Đang đăng nhập ở cửa sổ khác."))


if __name__ == "__main__":
    unittest.main()
