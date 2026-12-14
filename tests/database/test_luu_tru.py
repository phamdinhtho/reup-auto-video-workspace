"""Kiểm tra backend/database/luu_tru.py. Chạy: python -m unittest tests.database.test_luu_tru"""

import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.database import luu_tru
from backend.database.luu_tru import doc_json, ghi_json, ghi_rieng_tu, tao_ma_moi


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

    def test_file_dang_ban_thi_thu_lai(self):
        """Lỗi thật 14/12/2026: giao diện đọc cấu hình Claude đúng lúc ghi, Windows từ chối đổi tên, bước gắn nhãn cảm xúc hỏng."""
        p = self.thu_muc / "cau-hinh.json"
        ghi_json(p, {"bat": True}, "file thử")
        that, lan = os.replace, []

        def ban_hai_lan(a, b):
            lan.append(1)
            if len(lan) <= 2:
                raise PermissionError(13, "Access is denied")
            return that(a, b)
        with mock.patch.object(luu_tru.os, "replace", ban_hai_lan), mock.patch.object(luu_tru.time, "sleep"):
            ghi_json(p, {"bat": False}, "file thử")
        self.assertEqual((len(lan), doc_json(p, "file thử")), (3, {"bat": False}))

    def test_ban_mai_thi_503_giu_ban_cu_va_khong_de_lai_file_tam(self):
        p = self.thu_muc / "cau-hinh.json"
        ghi_json(p, {"bat": True}, "file thử")
        with mock.patch.object(luu_tru.os, "replace", side_effect=PermissionError(13, "x")), mock.patch.object(luu_tru.time, "sleep"), \
                self.assertRaises(HTTPException):
            ghi_json(p, {}, "file thử")
        self.assertEqual(doc_json(p, "file thử"), {"bat": True})
        self.assertEqual([f.name for f in self.thu_muc.iterdir()], ["cau-hinh.json"])

    def test_nhieu_luong_vua_doc_vua_ghi_khong_loi(self):
        p = self.thu_muc / "cau-hinh.json"
        ghi_json(p, {"n": -1}, "file thử")
        xong, loi = threading.Event(), []

        def lam(viec):
            try:
                viec()
            except Exception as e:
                loi.append(e)

        def doc():
            while not xong.wait(0.002):
                self.assertIn("n", doc_json(p, "file thử"))

        def ghi():
            for n in range(30):
                ghi_json(p, {"n": n}, "file thử")
        ds = [threading.Thread(target=lam, args=(doc,)) for _ in range(3)]
        ghis = [threading.Thread(target=lam, args=(ghi,)) for _ in range(2)]
        for t in ds + ghis:
            t.start()
        for t in ghis:
            t.join()
        xong.set()
        for t in ds:
            t.join()
        self.assertEqual(loi, [])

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
