"""Bước LÀM MỚI THUMBNAIL dùng chung (services/ai/lam_moi_thumbnail.py): lời nhờ Gemini, chọn ảnh bìa gốc theo hướng, đo độ khác ảnh gốc."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from backend.services.ai import anh_bia_viet, gemini_web, lam_moi_thumbnail as lm


def _ve(duong_dan: Path, kich_thuoc: tuple, mau=(200, 80, 40), vach=False) -> Path:
    anh = Image.new("RGB", kich_thuoc, mau)
    if vach:                                                    # ảnh có hoa văn để "khác" ảnh phẳng cùng cỡ
        d = ImageDraw.Draw(anh)
        for x in range(0, kich_thuoc[0], 20):
            d.rectangle([x, 0, x + 9, kich_thuoc[1]], fill=(10, 10, 10))
    anh.save(duong_dan, "JPEG", quality=92)
    return duong_dan


class LoiNhoTest(unittest.TestCase):
    def test_dieu_chinh_chung_la_lam_moi_cho_khac_anh_goc(self):
        for che_do in (lm.CHE_DO_XOA_CHU, lm.CHE_DO_VIET_HOA):
            p = lm.soan_prompt(che_do)
            with self.subTest(che_do=che_do):
                self.assertIn("noticeably different from the original", p)   # mục đích: không phải bản sao của ảnh gốc
                self.assertIn("Edit the attached image", p)                       # phải là CHỈNH SỬA ảnh đính kèm (như các lời nhờ cũ), không phải tạo thumbnail mới
                self.assertIn("Do NOT replace the picture with a different scene", p)   # và vẫn là cùng chủ đề
                self.assertIn("exact aspect ratio", p)                     # giữ khổ ảnh để bộ đăng không phải cắt lại
                self.assertIn("REMOVE every logo, watermark, channel name", p)
                self.assertTrue(p.endswith("Reply with only the edited image."))

    def test_che_do_xoa_chu_khong_de_chu_tren_anh(self):
        p = lm.soan_prompt(lm.CHE_DO_XOA_CHU)
        self.assertIn("REMOVE every piece of text", p)
        self.assertIn("Do not add any new text", p)
        self.assertNotIn("Vietnamese", p)                                  # tên do máy in sau, không nhờ Gemini viết dấu tiếng Việt

    def test_che_do_viet_hoa_thay_chu_trung_bang_chu_viet(self):
        p = lm.soan_prompt(lm.CHE_DO_VIET_HOA)
        self.assertIn("translate every piece of Chinese text", p)
        self.assertIn("never just delete", p)                               # bài học 04/11: Gemini từng xoá trắng biển chữ Trung thay vì dịch
        self.assertNotIn("REMOVE every piece of text", p)
        self.assertIn("NEVER write 'tệ'", p)                              # biển giá 3元 thành 11k: cùng quy tắc tiền tệ với lời thoại, tên và mô tả
        self.assertLess(p.index("translate every piece of Chinese text"), p.index("Create a refreshed version"))   # dịch chữ đứng TRƯỚC làm mới

    def test_che_do_la_thi_lay_che_do_khong_them_chu(self):
        self.assertEqual(lm.soan_prompt("la-hoac"), lm.soan_prompt(lm.CHE_DO_XOA_CHU))
        self.assertEqual(lm.soan_prompt(), lm.soan_prompt(lm.CHE_DO_XOA_CHU))


class LayAnhBiaGocTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ngang = _ve(self.root / "ngang.jpg", (320, 180))
        self.doc = _ve(self.root / "doc.jpg", (180, 320))
        self.vuong = _ve(self.root / "vuong.jpg", (200, 200))

    def _lay(self, duong_dan, rong=None, cao=None):
        with mock.patch.object(lm.kho, "_thumb_path", return_value=duong_dan):
            return lm.lay_anh_bia_goc({"id": "s1"}, rong, cao)

    def test_khong_co_video_goc(self):
        self.assertEqual(lm.lay_anh_bia_goc(None)[0], None)

    def test_video_goc_chua_co_anh_bia(self):
        duong, ly_do = self._lay(None)
        self.assertIsNone(duong)
        self.assertIn("chưa có ảnh bìa", ly_do)

    def test_cung_huong_thi_dung(self):
        self.assertEqual(self._lay(self.ngang, 1920, 1080), (self.ngang, ""))
        self.assertEqual(self._lay(self.doc, 1080, 1920), (self.doc, ""))

    def test_khac_huong_thi_khong_dung_va_noi_ly_do(self):
        duong, ly_do = self._lay(self.ngang, 1080, 1920)                  # ảnh ngang của video dọc (Shorts): thường có hai dải đen
        self.assertIsNone(duong)
        self.assertIn("ảnh bìa gốc ngang nhưng video dọc", ly_do)
        self.assertIsNone(self._lay(self.doc, 1920, 1080)[0])

    def test_anh_vuong_khop_ca_hai_huong(self):
        self.assertEqual(self._lay(self.vuong, 1920, 1080)[0], self.vuong)
        self.assertEqual(self._lay(self.vuong, 1080, 1920)[0], self.vuong)
        self.assertEqual(self._lay(self.ngang, 1080, 1080)[0], self.ngang)

    def test_khong_biet_kich_thuoc_video_thi_cu_dung(self):
        self.assertEqual(self._lay(self.ngang), (self.ngang, ""))

    def test_anh_hong_thi_van_dung_de_gemini_tu_bao(self):
        hong = self.root / "hong.jpg"
        hong.write_bytes(b"khong phai anh")
        self.assertEqual(self._lay(hong, 1920, 1080), (hong, ""))


class LamMoiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.goc = _ve(self.root / "goc.jpg", (320, 180))
        self.dst = self.root / "moi.jpg"

    def _lam(self, ket_qua: Path | None, **kw):
        def gia(src, dst, prompt=None, key=None):
            if ket_qua is not None:
                dst.write_bytes(ket_qua.read_bytes())
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=gia) as gen:
            out = lm.lam_moi(self.goc, self.dst, key="p1", **kw)
        return out, gen

    def test_goi_gemini_voi_nen_prompt_chung_va_key(self):
        _, gen = self._lam(_ve(self.root / "kq.jpg", (320, 180), vach=True))
        gen.assert_called_once_with(self.goc, self.dst, prompt=lm.soan_prompt(lm.CHE_DO_XOA_CHU), key="p1")

    def test_ket_qua_khac_anh_goc_thi_bao_do_khac(self):
        out, _ = self._lam(_ve(self.root / "kq.jpg", (320, 180), vach=True))
        self.assertGreater(out["khac"], lm.KHAC_TOI_THIEU)
        self.assertFalse(out["con_giong"])

    def test_ket_qua_gan_nhu_giong_anh_goc_thi_bao_con_giong(self):
        out, _ = self._lam(self.goc)                                        # Gemini trả lại đúng ảnh cũ
        self.assertLess(out["khac"], lm.KHAC_TOI_THIEU)
        self.assertTrue(out["con_giong"])

    def test_do_khac_so_voi_anh_goc_chu_khong_phai_anh_nen(self):
        khung = _ve(self.root / "khung.jpg", (320, 180), vach=True)         # nền là khung hình (không có ảnh bìa gốc dùng được)
        goc_that = self.goc
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=lambda s, d, prompt=None, key=None: d.write_bytes(khung.read_bytes())):
            out = lm.lam_moi(khung, self.dst, anh_goc=goc_that)
        self.assertGreater(out["khac"], lm.KHAC_TOI_THIEU)                  # đo với ảnh gốc: khung có vạch nên khác ảnh phẳng

    def test_khong_do_duoc_thi_khong_bao_con_giong(self):
        with mock.patch.object(lm, "do_khac_anh", return_value=None):
            out, _ = self._lam(self.goc)
        self.assertIsNone(out["khac"])
        self.assertFalse(out["con_giong"])

    def test_gemini_loi_thi_nem_len_cho_nguoi_goi_quyet_dinh(self):
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("treo")):
            with self.assertRaises(gemini_web.GeminiWebError):
                lm.lam_moi(self.goc, self.dst, key="p1")

    def test_che_do_viet_hoa_dung_loi_nho_viet_hoa(self):
        _, gen = self._lam(_ve(self.root / "kq.jpg", (320, 180), vach=True), che_do=lm.CHE_DO_VIET_HOA)
        self.assertEqual(gen.call_args.kwargs["prompt"], lm.soan_prompt(lm.CHE_DO_VIET_HOA))


class ChungVoiVietHoaTest(unittest.TestCase):
    """`anh_bia_viet.viet_hoa_muc` (quy trình lồng tiếng, nút Việt hoá ở Kho) cũng đi qua lời nhờ làm mới dùng chung khi Gemini bật."""

    def test_viet_hoa_bang_gemini_dung_loi_nho_viet_hoa_dung_chung(self):
        with tempfile.TemporaryDirectory() as tmp:
            nguon = _ve(Path(tmp) / "goc.jpg", (320, 180))
            with mock.patch.object(anh_bia_viet, "_duong_dan_anh", return_value=(nguon, Path(tmp) / "goc.vi.jpg")), \
                    mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                    mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen, \
                    mock.patch.object(anh_bia_viet.kho, "set_thumb_vi"), \
                    mock.patch.object(anh_bia_viet.kho, "LIBRARY_DIR", Path(tmp)):
                r = anh_bia_viet.viet_hoa_muc("a")
        gen.assert_called_once_with(nguon, Path(tmp) / "goc.vi.jpg", prompt=lm.soan_prompt(lm.CHE_DO_VIET_HOA), key="a")
        self.assertEqual(r["engine"], "gemini")
        self.assertIn("khac", r)                                           # cùng đường với Quy trình 3 nên cũng báo độ khác ảnh gốc
        self.assertIn("con_giong", r)

    def test_viet_hoa_do_do_khac_va_bao_con_giong(self):
        with tempfile.TemporaryDirectory() as tmp:
            nguon = _ve(Path(tmp) / "goc.jpg", (320, 180))
            dich = Path(tmp) / "goc.vi.jpg"
            with mock.patch.object(anh_bia_viet, "_duong_dan_anh", return_value=(nguon, dich)), \
                    mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                    mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=lambda s, d, prompt=None, key=None: d.write_bytes(s.read_bytes())), \
                    mock.patch.object(anh_bia_viet.kho, "set_thumb_vi"), \
                    mock.patch.object(anh_bia_viet.kho, "LIBRARY_DIR", Path(tmp)):
                r = anh_bia_viet.viet_hoa_muc("a")                           # Gemini trả lại đúng ảnh cũ
        self.assertTrue(r["con_giong"])
        self.assertLess(r["khac"], lm.KHAC_TOI_THIEU)

    def test_viet_hoa_gemini_loi_van_la_loi_502_khong_doi_sang_ocr(self):
        with tempfile.TemporaryDirectory() as tmp:
            nguon = _ve(Path(tmp) / "goc.jpg", (320, 180))
            with mock.patch.object(anh_bia_viet, "_duong_dan_anh", return_value=(nguon, Path(tmp) / "goc.vi.jpg")), \
                    mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                    mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("hết lượt")), \
                    mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa") as ocr:
                with self.assertRaises(anh_bia_viet.LoiAnhBiaViet) as cm:
                    anh_bia_viet.viet_hoa_muc("a")
        self.assertEqual(cm.exception.status, 502)
        ocr.assert_not_called()


if __name__ == "__main__":
    unittest.main()
