"""Bản dịch đã lưu nhớ AI đã dịch (28/11/2026): `kho.save_translation(..., by=)`, `kho.translation_by`, nhãn khi dùng lại bản đã lưu."""

from backend.giong_noi.services import long_tieng
from backend.kho_video.services import kho as lib

from tests.dung_video.test_quy_trinh_chuan_cac_giai_doan import LibraryCase


class BanDichAiTest(LibraryCase):
    def test_luu_va_doc_ten_ai(self):
        self.assertTrue(lib.save_translation("a1", "vi", "k1", ["Xin chào"], by="Claude"))
        self.assertEqual(lib.translation_by("a1", "vi", "k1"), "Claude")
        self.assertIsNone(lib.translation_by("a1", "vi", "k-khac"))       # khoá khác: không nói bừa
        self.assertIsNone(lib.translation_by("a1", "en", "k1"))
        self.assertEqual(lib.get_translation("a1", "vi", "k1", 1), ["Xin chào"])

    def test_luu_lai_khong_truyen_ten_thi_giu_ten_cu_cung_khoa(self):
        lib.save_translation("a1", "vi", "k1", ["Xin chào"], by="Claude")
        lib.save_translation("a1", "vi", "k1", ["Chào"])                  # lưu lại bản đã rút gọn dòng
        self.assertEqual(lib.translation_by("a1", "vi", "k1"), "Claude")
        lib.save_translation("a1", "vi", "k2", ["Chào bạn"])              # lời gốc đổi: tên cũ không còn đúng
        self.assertIsNone(lib.translation_by("a1", "vi", "k2"))

    def test_ban_luu_cu_khong_co_ten(self):
        lib.save_translation("a1", "vi", "k1", ["Xin chào"])
        self.assertIsNone(lib.translation_by("a1", "vi", "k1"))

    def test_nhan_khi_dung_lai(self):
        self.assertEqual(long_tieng._nhan_ban_dich_da_luu("Claude"), "Claude (bản đã lưu)")
        self.assertEqual(long_tieng._nhan_ban_dich_da_luu(None), "bản dịch đã nhớ")
