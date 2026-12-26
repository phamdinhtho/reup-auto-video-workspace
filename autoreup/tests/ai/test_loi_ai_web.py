"""Bảng lỗi AI web chat (ai/services/loi_ai_web.py): ghi, gộp lỗi trùng, bỏ qua lỗi không đáng ghi, đánh dấu đã sửa, xoá, và hàm bọc không đổi hành vi."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import chat_web, loi_ai_web as loi
from backend.database import csdl_chinh


class LoiAiWebTest(unittest.TestCase):
    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        self.addCleanup(self._tam.cleanup)
        for p in (mock.patch.object(csdl_chinh, "DB_FILE", Path(self._tam.name) / "t.db"), mock.patch.object(csdl_chinh, "_da_khoi_tao", set())):
            p.start()
            self.addCleanup(p.stop)

    def test_ghi_mot_loi_giao_dien(self):
        ma = loi.ghi_loi("deepseek", "hỏi", chat_web.WebChatError("Không thấy ô chat của DeepSeek: giao diện trang có thể đã đổi."))
        ds = loi.liet_ke()
        self.assertEqual(len(ds), 1)
        self.assertEqual((ds[0]["id"], ds[0]["nguon"], ds[0]["thao_tac"], ds[0]["loai"], ds[0]["trang_thai"], ds[0]["so_lan"]),
                         (ma, "deepseek", "hỏi", "giao_dien", "moi", 1))
        self.assertIn("WebChatError", ds[0]["chi_tiet"])
        self.assertEqual(loi.dem_moi(), 1)

    def test_loi_trung_gop_mot_dong_du_so_khac(self):
        for giay in (30, 45, 60):
            loi.ghi_loi("chatgpt", "hỏi", chat_web.WebChatError(f"ChatGPT không phản hồi sau {giay} giây."))
        ds = loi.liet_ke()
        self.assertEqual(len(ds), 1)
        self.assertEqual(ds[0]["so_lan"], 3)
        self.assertEqual(ds[0]["loai"], "tra_loi")

    def test_khac_nguon_hoac_thao_tac_la_loi_khac(self):
        e = chat_web.WebChatError("Không thấy ô chat: giao diện đã đổi.")
        loi.ghi_loi("deepseek", "hỏi", e)
        loi.ghi_loi("qwen", "hỏi", chat_web.WebChatError(str(e)))
        loi.ghi_loi("deepseek", "đọc chữ trên hình", chat_web.WebChatError(str(e)))
        self.assertEqual(len(loi.liet_ke()), 3)

    def test_loi_khong_dang_ghi_thi_bo_qua(self):
        for cau in ("Grok hết lượt, thử lại sau.", "ChatGPT đang bận với lượt khác, hãy thử lại sau.", "Chưa đăng nhập DeepSeek hoặc phiên đã hết hạn.",
                    "Đang mở cửa sổ đăng nhập DeepSeek, hãy hoàn tất hoặc huỷ trước.", "Đã huỷ theo yêu cầu.", "Tác vụ bị tạm dừng."):
            self.assertIsNone(loi.ghi_loi("grok", "hỏi", RuntimeError(cau)), cau)
        self.assertIsNone(loi.ghi_loi("gemini", "tạo ảnh bìa", type("GeminiHetHanMuc", (RuntimeError,), {})("Hết quota ảnh.")))
        # Lỗi #57 (20/11/2026): Gemini từ chối vì chính sách nội dung, Meta AI đã làm thay: không phải lỗi sửa được bằng code
        self.assertIsNone(loi.ghi_loi("gemini", "tạo ảnh bìa", type("GeminiTuChoi", (RuntimeError,), {})("Gemini từ chối tạo ảnh này: “Sorry, I can't generate unsafe images.”")))
        # Qwen đang nghỉ gửi file sau một lần "Upload failed" (lỗi #55): lần hỏng thật đã ghi, các lần bỏ qua nhanh sau đó không ghi thêm
        self.assertIsNone(loi.ghi_loi("qwen", "nghe âm thanh", RuntimeError("Qwen đang nghỉ gửi file thêm khoảng 18 phút vì lần tải lên lúc 11:30 bị từ chối")))
        self.assertEqual(loi.liet_ke(), [])

    def test_phan_loai(self):
        self.assertEqual(loi.phan_loai(RuntimeError("Không tìm thấy Edge hoặc Chrome trên máy")), "khac")
        self.assertEqual(loi.phan_loai(RuntimeError("DeepSeek trả về kết quả sai định dạng")), "tra_loi")
        self.assertEqual(loi.phan_loai(RuntimeError("Không gõ được vào ô chat")), "giao_dien")

    def test_doan_trich_cau_tra_loi_khong_quyet_dinh_loai_loi(self):
        # Lỗi thật #28 (17/11/2026): chữ "phần tử" của bản tóm tắt làm lỗi câu trả lời bị xếp "nghi giao diện đổi"
        cau = ('ChatGPT trả về kết quả sai định dạng (nhận được 27730 ký tự, mảng JSON: 498/500 phần tử, đầu: "JSON [ {"text":"Tìm thấy rồi!"}"). '
               '[Chẩn đoán: cách lấy=[data-content-search-unit-key$=":assistant"], thấy tin của lượt này=có]')
        self.assertEqual(loi.phan_loai(RuntimeError(cau)), "tra_loi")
        # câu thoại trong đoạn trích có chữ "đã huỷ" / "tạm dừng": lỗi vẫn phải được ghi, không bị coi là người dùng huỷ
        cau = 'DeepSeek trả về kết quả sai định dạng (nhận được 900 ký tự, mảng JSON: chưa trọn, đầu: "json Copy [ "Kế hoạch đã huỷ, tạm dừng hết"")'
        self.assertEqual(loi.phan_loai(RuntimeError(cau)), "tra_loi")

    def test_da_sua_roi_loi_lai_thi_mo_lai(self):
        ma = loi.ghi_loi("meta", "đọc chữ trên hình", RuntimeError("Không thấy nút gửi trên giao diện"))
        self.assertTrue(loi.danh_dau_da_sua(ma))
        self.assertEqual((loi.dem_moi(), loi.liet_ke("da_sua")[0]["id"]), (0, ma))
        self.assertIsNotNone(loi.liet_ke("da_sua")[0]["da_sua_luc"])
        loi.ghi_loi("meta", "đọc chữ trên hình", RuntimeError("Không thấy nút gửi trên giao diện"))
        d = loi.liet_ke()[0]
        self.assertEqual((d["trang_thai"], d["so_lan"], d["da_sua_luc"], len(loi.liet_ke())), ("moi", 2, None, 1))

    def test_xoa_mot_xoa_da_sua_va_xoa_het(self):
        a = loi.ghi_loi("qwen", "hỏi", RuntimeError("Không thấy ô chat A"))
        b = loi.ghi_loi("qwen", "nghe âm thanh", RuntimeError("Không thấy ô chat B"))
        loi.ghi_loi("grok", "hỏi", RuntimeError("Không thấy ô chat C"))
        loi.danh_dau_da_sua(a)
        self.assertEqual(loi.xoa_da_sua(), 1)
        self.assertTrue(loi.xoa(b))
        self.assertFalse(loi.xoa(b))
        self.assertFalse(loi.danh_dau_da_sua(999))
        self.assertEqual(len(loi.liet_ke()), 1)
        self.assertEqual(loi.xoa_het(), 1)
        self.assertEqual(loi.tom_tat(), {"moi": 0, "theo_nguon": {}})

    def test_danh_dau_het_va_tom_tat(self):
        loi.ghi_loi("qwen", "hỏi", RuntimeError("Không thấy ô chat A"))
        loi.ghi_loi("grok", "hỏi", RuntimeError("Không thấy ô chat B"))
        self.assertEqual(loi.tom_tat(), {"moi": 2, "theo_nguon": {"grok": 1, "qwen": 1}})
        self.assertEqual(loi.danh_dau_het_da_sua(), 2)
        self.assertEqual(loi.tom_tat()["moi"], 0)

    def test_gioi_han_so_dong_xoa_dong_da_sua_truoc(self):
        with mock.patch.object(loi, "SO_DONG_TOI_DA", 3):
            ma = loi.ghi_loi("qwen", "hỏi", RuntimeError("Không thấy ô chat 0 cũ"))
            loi.danh_dau_da_sua(ma)
            for ten in "ABC":
                loi.ghi_loi("grok", "hỏi", RuntimeError(f"Không thấy ô chat {ten}"))
        ds = loi.liet_ke()
        self.assertEqual(len(ds), 3)
        self.assertNotIn(ma, [d["id"] for d in ds])

    def test_ham_boc_ghi_roi_nem_lai_dung_loi_cu(self):
        @loi.theo_doi("deepseek", "hỏi")
        def ask(prompt, done, timeout=5):
            raise chat_web.WebChatError("Không thấy ô chat của DeepSeek")
        with self.assertRaises(chat_web.WebChatError) as ctx:
            ask("xin chào thế giới", None)
        self.assertEqual(str(ctx.exception), "Không thấy ô chat của DeepSeek")
        ds = loi.liet_ke()
        self.assertEqual(len(ds), 1)
        self.assertIn("xin chào thế giới", ds[0]["chi_tiet"])        # đầu lời nhờ giúp tái hiện, không lưu cả nội dung dài
        self.assertNotIn("Admin", ds[0]["chi_tiet"])                  # đường dẫn dấu vết là tương đối dự án, không lộ tên người dùng
        self.assertIn("tests/ai/test_loi_ai_web.py", ds[0]["chi_tiet"])

    def test_duong_dan_o_vi_tri_dau_khong_bi_ghi_thanh_loi_nho(self):
        # Lỗi #58 (21/11/2026): `nghe_am_thanh(path, prompt)` làm "Lời nhờ" thành đường dẫn TUYỆT ĐỐI của file âm thanh, lời nhờ thật thì mất.
        thu_muc = Path(self._tam.name) / "edit" / "tmp" / "fdc6365185e9"

        @loi.theo_doi("qwen", "nghe âm thanh")
        def nghe_am_thanh(path, prompt, kiem_tra_huy=None):
            raise chat_web.WebChatError("Không thấy nút tải file")
        with self.assertRaises(chat_web.WebChatError):
            nghe_am_thanh(str(thu_muc / "nghe-0-0.mp3"), "Hãy nghe file âm thanh đính kèm và chép lời")
        ct = loi.liet_ke()[0]["chi_tiet"]
        self.assertIn("Lời nhờ: 43 ký tự, mở đầu: 'Hãy nghe file âm thanh", ct)
        self.assertIn("path: nghe-0-0.mp3", ct)
        self.assertNotIn(self._tam.name, ct, "không lộ đường dẫn thư mục của máy")
        self.assertNotIn("fdc6365185e9", ct)

    def test_tham_so_vi_tri_cua_tao_anh_bia_doc_dung_ten(self):
        @loi.theo_doi("gemini", "tạo ảnh bìa")
        def generate_cover(src, dst, prompt=None, key=None):
            raise chat_web.WebChatError("Không thấy ô chat")
        with self.assertRaises(chat_web.WebChatError):
            generate_cover(Path(self._tam.name) / "goc.jpg", Path(self._tam.name) / "moi.jpg", "Làm mới thumbnail")
        ct = loi.liet_ke()[0]["chi_tiet"]
        for chu in ("Lời nhờ: 17 ký tự", "src: goc.jpg", "dst: moi.jpg"):
            self.assertIn(chu, ct)
        self.assertNotIn(self._tam.name, ct)

    def test_chan_doan_cua_loi_vao_chi_tiet_khong_vao_thong_bao(self):
        e = chat_web.WebChatError("Qwen từ chối file tải lên: Upload failed.")
        e.chan_doan = "Yêu cầu mạng lúc tải file lên: PUT oss.example.com → lỗi net::ERR_TIMED_OUT"
        loi.ghi_loi("qwen", "nghe âm thanh", e)
        d = loi.liet_ke()[0]
        self.assertIn("Chẩn đoán: Yêu cầu mạng lúc tải file lên: PUT oss.example.com", d["chi_tiet"])
        self.assertNotIn("ERR_TIMED_OUT", d["thong_bao"], "thông báo giữ nguyên để lỗi trùng vẫn gộp một dòng")

    def test_ham_boc_tra_ket_qua_binh_thuong_va_khong_ghi(self):
        @loi.theo_doi("deepseek", "hỏi")
        def ask(x):
            return x * 2
        self.assertEqual(ask(21), 42)
        self.assertEqual(loi.liet_ke(), [])

    def test_ham_boc_long_nhau_chi_ghi_mot_lan(self):
        @loi.theo_doi("deepseek", "hỏi")
        def trong():
            raise chat_web.WebChatError("Không thấy ô chat")

        @loi.theo_doi("deepseek", "đọc chữ trên hình")
        def ngoai():
            return trong()
        with self.assertRaises(chat_web.WebChatError):
            ngoai()
        ds = loi.liet_ke()
        self.assertEqual((len(ds), ds[0]["thao_tac"], ds[0]["so_lan"]), (1, "hỏi", 1))

    def test_ghi_hong_khong_lam_hong_viec_dang_chay(self):
        @loi.theo_doi("deepseek", "hỏi")
        def ask():
            raise ValueError("lỗi gốc")
        with mock.patch.object(csdl_chinh, "ket_noi", side_effect=RuntimeError("DB hỏng")):
            with self.assertRaises(ValueError) as ctx:
                ask()
        self.assertEqual(str(ctx.exception), "lỗi gốc")

    def test_cac_ham_vao_cua_module_ai_da_duoc_boc(self):
        from backend.ai.services import chatgpt_web, claude_web, gemini_web, grok_web, meta_web, qwen_web
        for ham in (chat_web.ask, chat_web.ocr_images, chatgpt_web.ask, claude_web.ask, gemini_web.generate_cover, grok_web.ocr_images,
                    grok_web.nghe_am_thanh, qwen_web.ocr_images, qwen_web.nghe_am_thanh, meta_web.ask_video, meta_web.ocr_images, meta_web.generate_cover):
            self.assertTrue(hasattr(ham, "__wrapped__"), ham.__qualname__)

    def test_van_ban_gui_claude(self):
        loi.ghi_loi("deepseek", "hỏi", chat_web.WebChatError("Không thấy ô chat của DeepSeek: giao diện đã đổi."))
        van_ban = loi.tao_van_ban_gui(loi.liet_ke("moi"))
        self.assertIn("[deepseek] hỏi", van_ban)
        self.assertIn("Không thấy ô chat", van_ban)
        self.assertEqual(loi.tao_van_ban_gui([]), "Không có lỗi AI web chat nào.")


if __name__ == "__main__":
    unittest.main()
