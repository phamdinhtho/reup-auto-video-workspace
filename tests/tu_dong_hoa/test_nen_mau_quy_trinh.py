"""Ảnh nền mẫu của khung demo Chỉnh sửa tự động, lưu theo quy trình (tu_dong_hoa/services/nen_mau_quy_trinh.py)."""

import asyncio
from io import BytesIO
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.services import nen_mau_quy_trinh as nm


def _anh(w=300, h=500, dinh_dang="PNG", mau=(200, 40, 40, 255)) -> bytes:
    from PIL import Image
    b = BytesIO()
    Image.new("RGBA" if dinh_dang == "PNG" else "RGB", (w, h), mau if dinh_dang == "PNG" else mau[:3]).save(b, dinh_dang)
    return b.getvalue()


class NenMauTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(nm, "THU_MUC", self.tmp / "nen"), mock.patch.object(nm, "_kiem_tra_quy_trinh", lambda ma: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_luu_doc_xoa(self):
        self.assertEqual(nm.thong_tin("0123456789ab"), {"co": False})
        d = nm.luu("0123456789ab", _anh())
        self.assertTrue(d["co"])
        self.assertEqual((d["rong"], d["cao"]), (300, 500))
        self.assertTrue(nm.duong_dan("0123456789ab").is_file())
        self.assertEqual(nm.xoa("0123456789ab"), {"co": False})
        self.assertIsNone(nm.duong_dan("0123456789ab"))

    def test_thu_nho_anh_lon_va_giu_ti_le(self):
        d = nm.luu("0123456789ab", _anh(3200, 1800, "JPEG"))
        self.assertEqual(max(d["rong"], d["cao"]), nm.CANH_TOI_DA)
        self.assertAlmostEqual(d["rong"] / d["cao"], 3200 / 1800, places=2)

    def test_png_trong_suot_dat_len_nen_trang(self):
        from PIL import Image
        nm.luu("0123456789ab", _anh(40, 40, "PNG", (0, 0, 0, 0)))
        with Image.open(nm.duong_dan("0123456789ab")) as im:
            self.assertEqual(im.convert("RGB").getpixel((5, 5))[0] > 240, True)

    def test_tu_choi_khong_phai_anh_rong_va_qua_lon(self):
        for du_lieu, ma in ((b"khong phai anh", 400), (b"", 400), (b"x" * (nm.TOI_DA_BYTE + 1), 413)):
            with self.subTest(ma=ma):
                with self.assertRaises(HTTPException) as e:
                    nm.luu("0123456789ab", du_lieu)
                self.assertEqual(e.exception.status_code, ma)
        self.assertIsNone(nm.duong_dan("0123456789ab"))                                 # lần lỗi không để lại file

    def test_ma_quy_trinh_sai_dang_bi_chan_khong_ra_ngoai_thu_muc(self):
        for ma in ("../../etc/passwd", "ABCDEF123456", "12345", "..\\x", ""):
            with self.subTest(ma=ma):
                with self.assertRaises(HTTPException) as e:
                    nm.luu(ma, _anh())
                self.assertEqual(e.exception.status_code, 404)
        self.assertFalse((self.tmp / "nen").exists() and any((self.tmp / "nen").iterdir()))

    def test_xoa_quy_trinh_thi_xoa_anh(self):
        nm.luu("0123456789ab", _anh())
        nm.don_khi_xoa_quy_trinh("0123456789ab")
        self.assertIsNone(nm.duong_dan("0123456789ab"))
        nm.don_khi_xoa_quy_trinh("khong hop le")                                          # không ném lỗi


class RouteTest(unittest.TestCase):
    """Route nhận ảnh nguyên bản trong thân yêu cầu, gọi thẳng hàm route (venv không có httpx cho TestClient)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(nm, "THU_MUC", self.tmp / "nen"), mock.patch.object(nm, "_kiem_tra_quy_trinh", lambda ma: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_dat_anh_nen_va_lay_lai(self):
        from backend.tu_dong_hoa.routes import quy_trinh_theo_lich as r

        class Yeu:
            def __init__(self, du_lieu): self.du_lieu = du_lieu
            async def stream(self):
                for i in range(0, len(self.du_lieu), 4096):
                    yield self.du_lieu[i:i + 4096]

        d = asyncio.run(r.dat_anh_nen("0123456789ab", Yeu(_anh())))
        self.assertTrue(d["co"])
        self.assertEqual(asyncio.run(r.thong_tin_anh_nen("0123456789ab"))["co"], True)
        self.assertEqual(asyncio.run(r.lay_anh_nen("0123456789ab")).media_type, "image/jpeg")
        asyncio.run(r.xoa_anh_nen("0123456789ab"))
        with self.assertRaises(HTTPException) as e:
            asyncio.run(r.lay_anh_nen("0123456789ab"))
        self.assertEqual(e.exception.status_code, 404)

    def test_anh_qua_lon_bi_chan_khi_dang_doc(self):
        from backend.tu_dong_hoa.routes import quy_trinh_theo_lich as r

        class Lon:
            async def stream(self):
                for _ in range(10):
                    yield b"x" * (1024 * 1024)

        with self.assertRaises(HTTPException) as e:
            asyncio.run(r.dat_anh_nen("0123456789ab", Lon()))
        self.assertEqual(e.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
