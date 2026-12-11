"""Giao diện cũ public/ đã gỡ: mở thẳng cổng AutoReup hay link *.html cũ được chuyển sang trang tương ứng của autoreup-web."""

import asyncio
import os
import unittest
from unittest import mock

from backend import dev


class ChuyenHuongTest(unittest.TestCase):
    def test_trang_chu_sang_giao_dien_moi(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AUTOREUP_WEB_URL", None)
            r = asyncio.run(dev.trang_chu())
        self.assertEqual(r.status_code, 307)
        self.assertEqual(r.headers["location"], "http://127.0.0.1:5173/")

    def test_trang_cu_giu_tham_so(self):
        self.assertTrue(dev.dich_den("ket-qua.html", "id=abc").endswith("/ket-qua?id=abc"))
        self.assertTrue(dev.dich_den("library.html", "open=x1").endswith("/kho?mo=x1"))
        self.assertTrue(dev.dich_den("schedule.html", "").endswith("/quy-trinh"))
        self.assertTrue(dev.dich_den("lich.html", "tang=studio").endswith("/lich?tang=studio"))     # chu_y: việc «Chuẩn bị ảnh bìa»
        self.assertTrue(dev.dich_den("khong-co.html", "").endswith(":5173/"))

    def test_chi_nhan_dia_chi_tren_may_nay(self):
        with mock.patch.dict(os.environ, {"AUTOREUP_WEB_URL": "http://localhost:5180/"}):
            self.assertEqual(dev.dia_chi_giao_dien(), "http://localhost:5180")
        for xau in ("https://evil.example/", "javascript:alert(1)", "http://user:pw@127.0.0.1:5173", "ftp://127.0.0.1"):
            with mock.patch.dict(os.environ, {"AUTOREUP_WEB_URL": xau}):
                self.assertEqual(dev.dia_chi_giao_dien(), "http://127.0.0.1:5173", xau)

    def test_khong_con_phuc_vu_file_tinh(self):
        self.assertFalse(any(getattr(r, "name", "") == "public" for r in dev.app.routes))


if __name__ == "__main__":
    unittest.main()
