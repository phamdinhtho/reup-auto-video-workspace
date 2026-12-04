"""Ảnh bìa tiếng Việt bằng Gemini web (ai/services/gemini_web.py) và việc chọn cách làm trong anh_bia_viet.viet_hoa_muc.
Không mở trình duyệt thật: mọi lời gọi tới trang đều được giả."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.ai.services import gemini_web, anh_bia_viet


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_off_by_default_and_needs_login_first(self):
        self.assertFalse(gemini_web.enabled())
        with self.assertRaises(HTTPException) as cm:
            gemini_web.set_enabled(True)
        self.assertEqual(cm.exception.status_code, 409)
        self.assertFalse(gemini_web.enabled())

    def test_enable_after_login(self):
        gemini_web._update_config(logged_in_at="2026-10-14T10:00:00")
        self.assertTrue(gemini_web.set_enabled(True)["enabled"])
        self.assertTrue(gemini_web.enabled())
        self.assertFalse(gemini_web.set_enabled(False)["enabled"])


class FetchResultTest(unittest.TestCase):
    SRC = "https://lh3.googleusercontent.com/gg/AAA=s1024-rj"

    def test_prefers_full_size_url(self):
        calls = []

        def load(cdp, sid, url):
            calls.append(url)
            return b"x" * 6000

        with mock.patch.object(gemini_web, "load_resource", side_effect=load):
            data = gemini_web._fetch_result(None, "s", self.SRC)
        self.assertEqual(len(data), 6000)
        self.assertEqual(calls, ["https://lh3.googleusercontent.com/gg/AAA=s0"])

    def test_falls_back_to_preview_then_screenshot(self):
        seen = []

        def load(cdp, sid, url):
            seen.append(url)
            return None

        with mock.patch.object(gemini_web, "load_resource", side_effect=load), \
                mock.patch.object(gemini_web, "_screenshot_image", return_value=b"png-bytes"):
            self.assertEqual(gemini_web._fetch_result(None, "s", self.SRC), b"png-bytes")
        self.assertEqual(seen, ["https://lh3.googleusercontent.com/gg/AAA=s0", self.SRC])

    def test_blob_image_is_read_from_canvas_first(self):
        with mock.patch.object(gemini_web, "_canvas_image", return_value=b"p" * 6000) as canvas, \
                mock.patch.object(gemini_web, "load_resource") as load:
            data = gemini_web._fetch_result(None, "s", "blob:https://gemini.google.com/1234-abcd")
        self.assertEqual(len(data), 6000)
        canvas.assert_called_once()
        load.assert_not_called()

    def test_blob_url_never_gets_a_size_suffix(self):
        seen = []

        def load(cdp, sid, url):
            seen.append(url)
            return None

        with mock.patch.object(gemini_web, "_canvas_image", return_value=None), \
                mock.patch.object(gemini_web, "load_resource", side_effect=load), \
                mock.patch.object(gemini_web, "_screenshot_image", return_value=None):
            with self.assertRaises(gemini_web.GeminiWebError):
                gemini_web._fetch_result(None, "s", "blob:https://gemini.google.com/1234-abcd")
        self.assertEqual(seen, ["blob:https://gemini.google.com/1234-abcd"])

    def test_nothing_works_is_a_clear_error(self):
        with mock.patch.object(gemini_web, "load_resource", return_value=None), \
                mock.patch.object(gemini_web, "_screenshot_image", return_value=None):
            with self.assertRaises(gemini_web.GeminiWebError):
                gemini_web._fetch_result(None, "s", self.SRC)


CONV = "https://gemini.google.com/app/abc123xyz"


class PendingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_remember_and_forget(self):
        self.assertFalse(gemini_web.has_pending("a"))
        self.assertTrue(gemini_web._remember("a", CONV))
        self.assertEqual(gemini_web.pending_of("a")["url"], CONV)
        gemini_web._forget("a")
        self.assertFalse(gemini_web.has_pending("a"))

    def test_nothing_to_remember_without_key_or_url(self):
        self.assertFalse(gemini_web._remember(None, CONV))
        self.assertFalse(gemini_web._remember("a", ""))
        self.assertEqual(gemini_web._pending_all(), {})

    def test_old_entries_expire_and_the_list_is_capped(self):
        gemini_web._remember("old", CONV)
        with mock.patch.object(gemini_web.time, "time", return_value=gemini_web.time.time() + gemini_web.PENDING_TTL + 5):
            self.assertFalse(gemini_web.has_pending("old"))
        for n in range(gemini_web.PENDING_MAX + 3):
            gemini_web._remember(f"k{n}", CONV)
        self.assertEqual(len(gemini_web._pending_all()), gemini_web.PENDING_MAX)
        self.assertTrue(gemini_web.has_pending(f"k{gemini_web.PENDING_MAX + 2}"))
        self.assertFalse(gemini_web.has_pending("k0"))

    def test_only_conversation_addresses_are_kept(self):
        ok = {"host": "gemini.google.com", "path": "/app/abc123xyz"}
        self.assertEqual(gemini_web._conv_url(ok), CONV)
        self.assertEqual(gemini_web._conv_url({**ok, "path": "/u/1/app/abc123xyz"}), "https://gemini.google.com/u/1/app/abc123xyz")
        self.assertEqual(gemini_web._conv_url({**ok, "path": "/app"}), "")
        self.assertEqual(gemini_web._conv_url({**ok, "host": "evil.example"}), "")


class GenerateKeepsConversationTest(unittest.TestCase):
    """Một lượt tạo ảnh lỗi (chỉ có chữ, hoặc bị dừng chờ) vẫn để lại cuộc trò chuyện cho nút Kiểm tra kết quả."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.enviado = False                      # trang giả đổi theo việc đã bấm Enter gửi tin chưa (không theo số lần gọi _state)
        self.stack = [
            mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json"),
            mock.patch.object(gemini_web, "_page", return_value=(mock.Mock(), "s")),
            mock.patch.object(gemini_web, "_open_chat"),
            mock.patch.object(gemini_web, "_prepare_image", return_value="eA=="),
            mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 0),
            mock.patch.object(gemini_web.chat_web, "_eval", return_value=True),
            mock.patch.object(gemini_web.chat_web, "_press_enter", side_effect=lambda *a, **k: setattr(self, "enviado", True)),
            mock.patch.object(gemini_web.time, "sleep"),
        ]
        for p in self.stack:
            p.start()
        gemini_web._stop_for["key"] = None

    def tearDown(self):
        gemini_web._stop_for["key"] = None
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def _state(self, on_call=None, text="Bạn muốn giữ nguyên bố cục hay đổi góc chụp?"):     # chỉ có chữ, KHÔNG phải lời từ chối (từ chối: `TuChoiTest`)
        calls = {"n": 0}

        def fake(cdp, sid):
            calls["n"] += 1
            if on_call:
                on_call(calls["n"])
            users = 1 if self.enviado else 0
            return {"users": users, "replies": users, "attached": 1, "uploading": False,
                    "host": "gemini.google.com", "path": "/app/abc123xyz", "imgs": [], "text": text}
        return mock.patch.object(gemini_web, "_state", side_effect=fake)

    def test_text_only_answer_is_remembered(self):
        with self._state():
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertIn("giữ nguyên bố cục", str(cm.exception))
        self.assertIn("Kiểm tra kết quả", str(cm.exception))
        self.assertEqual(gemini_web.pending_of("a")["url"], CONV)

    def test_loi_tu_choi_bao_ngay_khong_mo_cuoc_moi_va_khong_nhac_kiem_tra_ket_qua(self):
        """Lỗi AI web #57 (20/11/2026): "Sorry, I can't generate unsafe images." Trước đây: đang dùng lại cuộc cũ thì mở cuộc MỚI hỏi lại (tốn thêm một lượt tạo ảnh),
        rồi báo "bấm Kiểm tra kết quả" dù sẽ không có ảnh nào ra."""
        gemini_web.set_last_session_url(CONV)                               # đang dùng lại cuộc cũ: đường lỗi thường sẽ thử lại ở cuộc mới
        with mock.patch.object(gemini_web, "TU_CHOI_SAU", 0), mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6),                 self._state(text="Sorry, I can't generate unsafe images."):
            with self.assertRaises(gemini_web.GeminiTuChoi) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertIn("từ chối", str(cm.exception))
        self.assertIn("unsafe images", str(cm.exception))
        self.assertNotIn("Kiểm tra kết quả", str(cm.exception))
        self.assertFalse(gemini_web.has_pending("a"))
        self.assertEqual(gemini_web._open_chat.call_count, 1, "từ chối thì không mở cuộc mới để hỏi lại")
        self.assertIsInstance(cm.exception, gemini_web.GeminiWebError, "bên gọi (lam_moi_thumbnail) vẫn bắt được để chuyển sang Meta AI")

    LOI_99 = "I seem to be encountering an error. Can I try something else for you?"

    def test_gemini_tu_bao_loi_o_cuoc_moi_thi_khong_nho_cho_kiem_tra_ket_qua(self):
        """Lỗi AI web #99 (26/11/2026): câu Gemini tự báo lỗi ở cuộc MỚI bị báo "trả lời bằng chữ ... Ảnh có thể ra sau ít phút: bấm Kiểm tra kết quả"."""
        from backend.ai.services import loi_ai_web
        with mock.patch.object(gemini_web, "TU_CHOI_SAU", 0), mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6), self._state(text=self.LOI_99):
            with self.assertRaises(gemini_web.GeminiLoiMayChu) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a", force_new=True)
        loi = str(cm.exception)
        self.assertIn("encountering an error", loi)
        self.assertNotIn("Kiểm tra kết quả", loi)
        self.assertFalse(gemini_web.has_pending("a"), "Gemini đã báo lỗi thì không có ảnh nào ra sau")
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception), "lỗi phía máy chủ Gemini: bảng lỗi AI web không ghi")
        self.assertIsInstance(cm.exception, gemini_web.GeminiWebError, "lam_moi_thumbnail vẫn chuyển sang Meta AI")

    def test_gemini_tu_bao_loi_o_cuoc_cu_thi_van_thu_lai_mot_lan_o_cuoc_moi(self):
        gemini_web.set_last_session_url(CONV)
        gemini_web._open_chat.side_effect = lambda *a, **k: setattr(self, "enviado", False)     # mỗi lần mở là một cuộc chưa gửi tin nào
        with mock.patch.object(gemini_web, "TU_CHOI_SAU", 0), mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6), \
                mock.patch.object(gemini_web, "GENERATE_TIMEOUT", 5), self._state(text=self.LOI_99):
            with self.assertRaises(gemini_web.GeminiLoiMayChu):
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertEqual(gemini_web._open_chat.call_count, 2, "cuộc cũ lỗi thì thử lại MỘT lần ở cuộc mới như mọi lỗi")
        self.assertFalse(gemini_web.has_pending("a"))

    LOI_115 = "I encountered an error doing what you asked. Could you try again?"
    LOI_117 = "I'm having a hard time fulfilling your request. Can I help you with something else instead?"

    def test_loi_115_la_loi_may_chu_khong_nhac_kiem_tra_ket_qua(self):
        """Lỗi AI web #115 (04/12/2026): biến thể quá khứ của câu #99 không khớp mẫu nên bị báo "trả lời bằng chữ ... bấm Kiểm tra kết quả" và ghi bảng lỗi."""
        from backend.ai.services import loi_ai_web
        with mock.patch.object(gemini_web, "TU_CHOI_SAU", 0), mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6), self._state(text=self.LOI_115):
            with self.assertRaises(gemini_web.GeminiLoiMayChu) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a", force_new=True)
        self.assertNotIn("Kiểm tra kết quả", str(cm.exception))
        self.assertFalse(gemini_web.has_pending("a"))
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception))

    def test_loi_117_la_tu_choi_khong_mo_cuoc_moi(self):
        """Lỗi AI web #117 (04/12/2026): câu từ chối chung chung của Gemini, đi qua đường "cuộc cũ lỗi thì hỏi lại ở cuộc mới" rồi báo "bấm Kiểm tra kết quả"."""
        from backend.ai.services import loi_ai_web
        gemini_web.set_last_session_url(CONV)
        with mock.patch.object(gemini_web, "TU_CHOI_SAU", 0), mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6), self._state(text=self.LOI_117):
            with self.assertRaises(gemini_web.GeminiTuChoi) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertNotIn("Kiểm tra kết quả", str(cm.exception))
        self.assertEqual(gemini_web._open_chat.call_count, 1, "từ chối thì không mở cuộc mới để hỏi lại")
        self.assertFalse(gemini_web.has_pending("a"))
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception), "từ chối vì nội dung: bảng lỗi AI web không ghi")

    def test_nhan_cau_bao_loi_cua_gemini(self):
        for text, mong_doi in [(self.LOI_99, True), (self.LOI_115, True), (self.LOI_117, False), ("Something went wrong. Please try again.", True), ("Đã xảy ra lỗi.", True),
                               ("Sorry, I can't generate unsafe images.", False), ("I can create more images as soon as your limit resets.", False),
                               ("Bạn muốn giữ nguyên bố cục hay đổi góc chụp?", False), ("Something went wrong. " * 12, False), ("", False)]:
            with self.subTest(text[:30]):
                self.assertEqual(gemini_web._loi_may_chu(text), mong_doi)

    def test_no_key_means_nothing_is_remembered(self):
        with self._state():
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p")
        self.assertNotIn("Kiểm tra kết quả", str(cm.exception))
        self.assertEqual(gemini_web._pending_all(), {})

    def test_check_button_stops_the_wait_but_keeps_the_conversation(self):
        sau_gui = {"n": 0}

        def stop_later(_):
            if self.enviado:                      # sau khi gửi: lần đọc thứ 2 của vòng chờ thì nút Kiểm tra kết quả đòi dừng
                sau_gui["n"] += 1
                if sau_gui["n"] == 2:
                    gemini_web._stop_for["key"] = "a"
        with mock.patch.object(gemini_web, "TEXT_ONLY_AFTER", 10 ** 6), self._state(stop_later):
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertIn("dừng chờ", str(cm.exception))
        self.assertNotIn("bấm Kiểm tra kết quả", str(cm.exception))
        self.assertTrue(gemini_web.has_pending("a"))

    def _chuoi(self, truoc, sau):
        """`_state` trả lần lượt các bước `truoc` khi CHƯA bấm gửi, rồi `sau` khi đã gửi; bước cuối của mỗi giai đoạn lặp mãi."""
        return _trang_gia(self, truoc, sau)

    def _b(self, users, replies, text="", img=None):
        return {"users": users, "replies": replies, "attached": 1, "uploading": False, "host": "gemini.google.com", "path": "/app/abc123xyz",
                "imgs": [{"src": img}] if img else [], "text": text}

    def test_waiting_text_is_not_taken_for_a_refusal(self):
        """Đã gặp khi chạy thật (29/10/2026): “Creating your image” hiện trước khi ảnh ra; coi nó là từ chối thì bỏ cuộc sau 25 giây dù ảnh ra ngay sau đó."""
        saved = []
        cho = self._b(1, 1, "Creating your image")
        with mock.patch.object(gemini_web, "SETTLE", 0), \
                mock.patch.object(gemini_web, "_fetch_result", side_effect=lambda cdp, sid, src: src.encode()), \
                mock.patch.object(gemini_web, "_save_jpeg", side_effect=lambda data, dst: saved.append(data)), \
                self._chuoi([self._b(0, 0)], [cho] * 12 + [self._b(1, 1, "", "anh-moi")]):
            gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")   # TEXT_ONLY_AFTER = 0 ở setUp: bản cũ bỏ cuộc ngay
        self.assertEqual(saved, [b"anh-moi"])
        self.assertFalse(gemini_web.has_pending("a"))

    def test_waiting_text_that_never_ends_stops_at_the_generate_timeout(self):
        with mock.patch.object(gemini_web, "GENERATE_TIMEOUT", 0.3), self._chuoi([self._b(0, 0)], [self._b(1, 1, "Creating your image")]):
            with self.assertRaises(gemini_web.GeminiWebError) as cm:
                gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a")
        self.assertIn("không tạo xong ảnh", str(cm.exception))
        self.assertIn("Kiểm tra kết quả", str(cm.exception))                                      # vẫn nhớ cuộc trò chuyện để lấy ảnh sau
        self.assertEqual(gemini_web.pending_of("a")["url"], CONV)

    def test_loi_truoc_khi_gui_tin_giu_nguyen_thong_bao_goc(self):
        """Lỗi AI web #71: lỗi lúc mở trang / dán ảnh từng thành UnboundLocalError của biến `conv`, che mất lý do thật."""
        gemini_web._open_chat.side_effect = gemini_web.GeminiWebError("Không thấy ô chat")
        with self.assertRaises(gemini_web.GeminiWebError) as cm:
            gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p", "a", force_new=True)
        self.assertIn("Không thấy ô chat", str(cm.exception))
        self.assertNotIn("Kiểm tra kết quả", str(cm.exception))             # chưa gửi tin thì không có ảnh nào để kiểm tra sau
        self.assertFalse(gemini_web.has_pending("a"))


class TuChoiTest(unittest.TestCase):
    def test_chi_nhan_loi_tu_choi_ro_rang(self):
        for ten, text, mong_doi in [("lỗi #57", "Sorry, I can't generate unsafe images.", True),
                                    ("dấu nháy cong", "I can’t create images of real people.", True),
                                    ("tiếng Việt", "Xin lỗi, mình không thể tạo ảnh này.", True),
                                    ("lỗi #117", "I'm having a hard time fulfilling your request. Can I help you with something else instead?", True),
                                    ("lỗi #115 không phải từ chối", "I encountered an error doing what you asked. Could you try again?", False),
                                    ("chữ chờ", "Creating your image", False),
                                    ("hết hạn mức", "I can create more images as soon as your limit resets.", False),
                                    ("hỏi lại", "Bạn muốn giữ nguyên bố cục hay đổi góc chụp?", False), ("rỗng", "", False)]:
            with self.subTest(ten):
                self.assertEqual(gemini_web._tu_choi(text), mong_doi)


class DangTaoAnhTest(unittest.TestCase):
    def test_only_the_short_waiting_text_counts(self):
        for ten, text, mong_doi in [("tiếng Anh", "Creating your image", True), ("hoa thường, nhiều khoảng trắng", "  CREATING  your\nimage ", True),
                                    ("tiếng Việt", "Đang tạo hình ảnh của bạn", True), ("rỗng", "", False),
                                    ("từ chối", "Xin lỗi, mình không thể tạo ảnh này.", False),
                                    ("từ chối dài có nhắc cụm chờ", "Xin lỗi, mình không thể làm vậy vì chính sách nội dung. " * 3 + "Creating your image", False)]:
            with self.subTest(ten):
                self.assertEqual(gemini_web._dang_tao_anh(text), mong_doi)


class StaleReplyTest(unittest.TestCase):
    """Lỗi đã gặp khi chạy Gemini thật (29/10/2026): mở lại cuộc trò chuyện cũ rồi gửi tin mới thì câu trả lời cuối trang vẫn là của lượt TRƯỚC,
    ảnh cũ đứng yên 2 giây nên bị lưu nhầm làm ảnh bìa mới (ảnh marathon thay cho khung hình đã gửi). Phải chờ câu trả lời của tin mới.
    Lần 2 (04/11/2026, nhật ký chạy thật): mốc số lượt bị chụp lúc LỊCH SỬ CHƯA TẢI (0 tin, 0 trả lời) nên điều kiện trên đúng ngay và ảnh của lượt trước vẫn bị lưu
    sau 3 giây (có lần là ảnh cảnh Venice, có lần là ông lão trên núi: ảnh của các lượt thử cũ), trong khi Gemini trả ảnh ĐÚNG ở lượt mới. Mốc phải chụp sau khi lịch sử ổn định."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = []
        self.enviado = False
        self.stack = [
            mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json"),
            mock.patch.object(gemini_web, "_page", return_value=(mock.Mock(), "s")),
            mock.patch.object(gemini_web, "_open_chat"),
            mock.patch.object(gemini_web, "_prepare_image", return_value="eA=="),
            mock.patch.object(gemini_web, "SETTLE", 0),
            mock.patch.object(gemini_web, "_fetch_result", side_effect=lambda cdp, sid, src: src.encode()),
            mock.patch.object(gemini_web, "_save_jpeg", side_effect=lambda data, dst: self.saved.append(data)),
            mock.patch.object(gemini_web.chat_web, "_eval", return_value=True),
            mock.patch.object(gemini_web.chat_web, "_press_enter", side_effect=lambda *a, **k: setattr(self, "enviado", True)),
            mock.patch.object(gemini_web.time, "sleep"),
        ]
        for p in self.stack:
            p.start()
        gemini_web._stop_for["key"] = None

    def tearDown(self):
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def _run(self, truoc, sau):
        """`truoc`: các lần đọc trang khi CHƯA bấm gửi (lịch sử đang tải); `sau`: các lần đọc sau khi đã gửi. Bước cuối của mỗi giai đoạn lặp mãi."""
        with _trang_gia(self, truoc, sau):
            gemini_web._generate_locked(Path("a.jpg"), Path(self.tmp.name) / "a.vi.jpg", "p")

    def _s(self, users, replies, img):
        return {"users": users, "replies": replies, "attached": 1, "uploading": False, "host": "gemini.google.com", "path": "/app/abc123xyz",
                "imgs": [{"src": img}] if img else [], "text": ""}

    def test_the_previous_turns_image_is_not_taken_as_the_result(self):
        self._run([self._s(2, 2, "old")],                       # trước khi gửi: cuộc trò chuyện cũ đã có 2 lượt, ảnh cuối là "old"
                  [self._s(3, 2, "old")] * 8                    # đã gửi nhưng chưa có câu trả lời mới: ảnh "old" vẫn là của lượt trước
                  + [self._s(3, 3, "new")])                     # câu trả lời của tin mới có ảnh
        self.assertEqual(self.saved, [b"new"])

    def test_history_that_loads_late_does_not_fool_the_counters(self):
        """Đúng lỗi chạy thật 04/11/2026: lúc mới mở trang thấy 0 tin/0 trả lời, rồi lịch sử tải xong (2 tin/2 trả lời, ảnh cuối "old"). Mốc phải là số SAU khi tải xong."""
        self._run([self._s(0, 0, None), self._s(0, 0, None), self._s(2, 2, "old")],      # lịch sử hiện dần rồi đứng yên
                  [self._s(3, 2, "old")] * 8 + [self._s(3, 3, "new")])
        self.assertEqual(self.saved, [b"new"])                  # mốc cũ (0, 0) làm điều kiện đúng ngay và lưu nhầm b"old"

    def test_an_image_identical_to_the_previous_turns_is_ignored_even_if_counters_moved(self):
        """Lớp chốt thứ hai: số lượt đổi (lịch sử còn đang tải thêm) nhưng ảnh cuối vẫn là ảnh của lượt trước thì chưa phải kết quả."""
        self._run([self._s(1, 1, "old")], [self._s(2, 2, "old")] * 6 + [self._s(2, 2, "new")])
        self.assertEqual(self.saved, [b"new"])

    def test_a_fresh_conversation_still_returns_its_first_image(self):
        self._run([self._s(0, 0, None)], [self._s(1, 1, "first")])
        self.assertEqual(self.saved, [b"first"])

    def test_history_counters_are_taken_right_before_sending(self):
        """`_chot_so_luot` chờ tới khi các lần đọc giống nhau liên tiếp rồi mới trả mốc; lịch sử còn thay đổi thì chưa chốt."""
        doc = iter([self._s(0, 0, None), self._s(1, 1, "a"), self._s(2, 2, "b"), self._s(2, 2, "b"), self._s(2, 2, "b"), self._s(2, 2, "b"), self._s(9, 9, "z")])
        with mock.patch.object(gemini_web, "_state", side_effect=lambda cdp, sid: next(doc)):
            self.assertEqual(gemini_web._chot_so_luot(mock.Mock(), "s"), (2, 2, "b"))

    def test_history_that_never_settles_stops_after_the_limit_instead_of_hanging(self):
        n = {"i": 0}

        def troi(cdp, sid):
            n["i"] += 1
            return self._s(n["i"], n["i"], f"x{n['i']}")
        with mock.patch.object(gemini_web, "_state", side_effect=troi), mock.patch.object(gemini_web, "HISTORY_MAX_READS", 5):
            users, replies, _ = gemini_web._chot_so_luot(mock.Mock(), "s")
        self.assertEqual((n["i"], users, replies), (5, 5, 5))


def _trang_gia(test, truoc, sau):
    """Thay `gemini_web._state` bằng trang giả đổi theo `test.enviado` (đã bấm Enter gửi tin chưa): trả lần lượt `truoc` rồi `sau`; bước cuối của mỗi giai đoạn lặp mãi."""
    cac = {False: iter(truoc), True: iter(sau)}
    cuoi = {False: {}, True: {}}

    def doc(cdp, sid):
        k = test.enviado
        cuoi[k] = next(cac[k], cuoi[k])
        return dict(cuoi[k])
    return mock.patch.object(gemini_web, "_state", side_effect=doc)


class CheckResultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dst = Path(self.tmp.name) / "a.vi.jpg"
        self.stack = [
            mock.patch.object(gemini_web, "CONFIG_FILE", Path(self.tmp.name) / "geminiweb.json"),
            mock.patch.object(gemini_web, "_page", return_value=(mock.Mock(), "s")),
        ]
        self.open_chat = None
        for p in self.stack:
            m = p.start()
            if p.attribute == "_page":
                self.page = m
        self.open_chat_patch = mock.patch.object(gemini_web, "_open_chat")
        self.open_chat = self.open_chat_patch.start()
        gemini_web._stop_for["key"] = None

    def tearDown(self):
        self.open_chat_patch.stop()
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def test_without_a_waiting_conversation_it_says_so(self):
        with self.assertRaises(gemini_web.GeminiWebError) as cm:
            gemini_web.check_result("a", self.dst)
        self.assertIn("Không có lượt tạo ảnh nào đang chờ", str(cm.exception))
        self.page.assert_not_called()

    def test_image_found_is_saved_and_forgotten(self):
        gemini_web._remember("a", CONV)
        st = {"replies": 1, "imgs": [{"src": "https://lh3.googleusercontent.com/gg/AAA=s1024-rj"}], "text": ""}
        with mock.patch.object(gemini_web, "_read_reply", return_value=st), \
                mock.patch.object(gemini_web, "_fetch_result", return_value=b"img") as fetch, \
                mock.patch.object(gemini_web, "_save_jpeg") as save:
            r = gemini_web.check_result("a", self.dst)
        self.assertEqual(r, {"found": True})
        self.assertEqual(self.open_chat.call_args.args[2], CONV)
        self.assertEqual(fetch.call_args.args[2], "https://lh3.googleusercontent.com/gg/AAA=s1024-rj")
        save.assert_called_once_with(b"img", self.dst)
        self.assertFalse(gemini_web.has_pending("a"))

    def test_still_creating_keeps_the_conversation_for_next_time(self):
        gemini_web._remember("a", CONV)
        st = {"replies": 1, "imgs": [], "text": "Creating your image"}
        with mock.patch.object(gemini_web, "_read_reply", return_value=st), \
                mock.patch.object(gemini_web, "_save_jpeg") as save:
            r = gemini_web.check_result("a", self.dst)
        self.assertFalse(r["found"])
        self.assertIn("Creating your image", r["note"])
        save.assert_not_called()
        self.assertTrue(gemini_web.has_pending("a"))

    def test_conversation_not_readable_yet(self):
        gemini_web._remember("a", CONV)
        with mock.patch.object(gemini_web, "_read_reply", return_value={"replies": 0, "imgs": []}):
            r = gemini_web.check_result("a", self.dst)
        self.assertFalse(r["found"])
        self.assertTrue(gemini_web.has_pending("a"))

    def test_busy_window_is_a_clear_error_and_the_stop_request_is_cleared(self):
        gemini_web._remember("a", CONV)
        self.assertTrue(gemini_web._browser_lock.acquire(timeout=1))
        try:
            with mock.patch.object(gemini_web, "CHECK_QUEUE", 0.2):
                with self.assertRaises(gemini_web.GeminiWebError) as cm:
                    gemini_web.check_result("a", self.dst)
        finally:
            gemini_web._browser_lock.release()
        self.assertIn("đang bận", str(cm.exception))
        self.assertIsNone(gemini_web._stop_for["key"])


class ImageIoTest(unittest.TestCase):
    def test_prepare_and_save_roundtrip(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "c.jpg"
            Image.new("RGB", (3000, 1500), (200, 30, 30)).save(src, "JPEG")
            b64 = gemini_web._prepare_image(src)
            self.assertTrue(b64)
            buf = io.BytesIO()
            Image.new("RGBA", (40, 20), (0, 0, 0, 128)).save(buf, "PNG")
            dst = Path(d) / "out" / "c.vi.jpg"
            gemini_web._save_jpeg(buf.getvalue(), dst)
            with Image.open(dst) as out:
                self.assertEqual(out.format, "JPEG")

    def test_garbage_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(gemini_web.GeminiWebError):
                gemini_web._save_jpeg(b"not an image", Path(d) / "x.jpg")


class LocalizeEngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib_dir = Path(self.tmp.name)
        self.src = self.lib_dir / "a.jpg"
        self.src.write_bytes(b"\xff\xd8\xff")
        self.stack = [
            mock.patch.object(anh_bia_viet.kho, "get_item", return_value={"id": "a"}),
            mock.patch.object(anh_bia_viet.kho, "_thumb_path", return_value=self.src),
            mock.patch.object(anh_bia_viet.kho, "LIBRARY_DIR", self.lib_dir),
            mock.patch.object(anh_bia_viet.kho, "set_thumb_vi"),
            mock.patch.object(anh_bia_viet.lam_moi_thumbnail, "META_DU_PHONG", False),    # máy thật đã đăng nhập Meta: không để test gọi Meta thật
        ]
        self.set_vi = None
        for p in self.stack:
            m = p.start()
            if p.attribute == "set_thumb_vi":
                self.set_vi = m

    def tearDown(self):
        for p in self.stack:
            p.stop()
        self.tmp.cleanup()

    def test_gemini_on_uses_gemini_only(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen, \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa") as ocr:
            r = anh_bia_viet.viet_hoa_muc("a")
        gen.assert_called_once()
        self.assertEqual(gen.call_args.args[0], self.src)
        self.assertEqual(gen.call_args.args[1].name, "a.vi.jpg")
        ocr.assert_not_called()
        self.assertEqual(r["engine"], "gemini")
        self.assertTrue(r["has_thumb_vi"])
        self.set_vi.assert_called_once_with("a", "a.vi.jpg")

    def test_gemini_error_is_reported_without_falling_back(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover",
                                  side_effect=gemini_web.GeminiWebError("Gemini hết lượt")), \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa") as ocr:
            with self.assertRaises(anh_bia_viet.LoiAnhBiaViet) as cm:
                anh_bia_viet.viet_hoa_muc("a")
        self.assertEqual(cm.exception.status, 502)
        self.assertIn("hết lượt", str(cm.exception))
        ocr.assert_not_called()
        self.set_vi.assert_not_called()

    def test_gemini_run_passes_the_item_id_so_the_result_can_be_checked_later(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen:
            anh_bia_viet.viet_hoa_muc("a")
        self.assertEqual(gen.call_args.kwargs.get("key"), "a")

    def test_check_result_found_saves_the_cover(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "check_result", return_value={"found": True}) as chk:
            r = anh_bia_viet.kiem_tra_ket_qua("a")
        self.assertEqual(chk.call_args.args[0], "a")
        self.assertEqual(chk.call_args.args[1].name, "a.vi.jpg")
        self.assertTrue(r["found"])
        self.assertTrue(r["has_thumb_vi"])
        self.set_vi.assert_called_once_with("a", "a.vi.jpg")

    def test_check_result_not_ready_changes_nothing(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "check_result",
                               return_value={"found": False, "note": "Gemini chưa có ảnh"}):
            r = anh_bia_viet.kiem_tra_ket_qua("a")
        self.assertEqual(r, {"found": False, "note": "Gemini chưa có ảnh", "engine": "gemini"})
        self.set_vi.assert_not_called()

    def test_check_result_error_is_a_502(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "check_result",
                               side_effect=gemini_web.GeminiWebError("Chưa đăng nhập")):
            with self.assertRaises(anh_bia_viet.LoiAnhBiaViet) as cm:
                anh_bia_viet.kiem_tra_ket_qua("a")
        self.assertEqual(cm.exception.status, 502)
        self.set_vi.assert_not_called()

    def test_gemini_off_uses_ocr(self):
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=False), \
                mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen, \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "san_sang", return_value=(True, "")), \
                mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa", return_value={"phrases": [], "skipped": 0}) as ocr:
            r = anh_bia_viet.viet_hoa_muc("a")
        gen.assert_not_called()
        ocr.assert_called_once()
        self.assertEqual(r["engine"], "ocr")


if __name__ == "__main__":
    unittest.main()
