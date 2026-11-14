"""Kiểm tra backend/he_thong/services/luu_tru.py. Chạy: python -m unittest tests.test_luu_tru"""

from pathlib import Path
import tempfile
import unittest

from fastapi import HTTPException

from backend.he_thong.services.luu_tru import doc_json, ghi_json, ghi_rieng_tu, tao_ma_moi


class LuuTruTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.thu_muc = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_file_khong_ton_tai_tra_ve_none(self):
        self.assertIsNone(doc_json(self.thu_muc / "khong-co.json", "file thử"))

    def test_ghi_doc_giu_nguyen_tieng_viet_va_khong_de_lai_file_tam(self):
        duong_dan = self.thu_muc / "con" / "du-lieu.json"             # thư mục cha chưa có: ghi_json tự tạo
        du_lieu = [{"id": "a1", "title": "Kênh nấu ăn: Phở bò"}]
        ghi_json(duong_dan, du_lieu, "file thử")
        self.assertEqual(doc_json(duong_dan, "file thử"), du_lieu)
        self.assertIn("Phở bò", duong_dan.read_text(encoding="utf-8"))   # ensure_ascii=False
        self.assertEqual([p.name for p in duong_dan.parent.iterdir()], ["du-lieu.json"])

    def test_file_hong_bao_loi_500_va_khong_bi_ghi_de(self):
        duong_dan = self.thu_muc / "hong.json"
        duong_dan.write_text("{ không phải json", encoding="utf-8")
        with self.assertRaises(HTTPException) as ctx:
            doc_json(duong_dan, "file thử")
        self.assertEqual(ctx.exception.status_code, 500)
        self.assertIn("hong.json", ctx.exception.detail)
        self.assertEqual(duong_dan.read_text(encoding="utf-8"), "{ không phải json")

    def test_khong_co_quyen_ghi_bao_loi_503(self):
        chan_tep = self.thu_muc / "la-file"
        chan_tep.write_text("x", encoding="utf-8")
        with self.assertRaises(HTTPException) as ctx:
            ghi_json(chan_tep / "con.json", {}, "file thử", "thư mục kho")   # cha là file, không tạo được
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn("thư mục kho", ctx.exception.detail)

    def test_ghi_rieng_tu_ghi_de_va_tra_ve_duong_dan(self):
        duong_dan = self.thu_muc / "bi-mat.txt"
        self.assertEqual(ghi_rieng_tu(duong_dan, "dài hơn bản sau"), str(duong_dan))
        ghi_rieng_tu(duong_dan, "ngắn")
        self.assertEqual(duong_dan.read_text(encoding="utf-8"), "ngắn")      # O_TRUNC: không sót phần cũ

    def test_tao_ma_moi_du_12_ky_tu_hex_va_khong_trung(self):
        danh_sach_ma = {tao_ma_moi() for _ in range(500)}
        self.assertEqual(len(danh_sach_ma), 500)
        self.assertTrue(all(len(i) == 12 and int(i, 16) >= 0 for i in danh_sach_ma))


if __name__ == "__main__":
    unittest.main()
