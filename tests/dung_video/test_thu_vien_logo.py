"""Thư viện logo của chỉnh sửa tự động (dung_video/services/thu_vien_logo.py): tải lên, dùng lại, xoá; mỗi quy trình chọn logo riêng và video thật sự được chèn logo đó."""

import asyncio
from io import BytesIO
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, AutoEditLogo
from backend.dung_video.services import thu_vien_logo as tv


def _png(w=60, h=60, mau=(255, 0, 0, 255), dinh_dang="PNG") -> bytes:
    from PIL import Image
    b = BytesIO()
    im = Image.new("RGBA", (w, h), mau)
    if dinh_dang == "JPEG":
        im = im.convert("RGB")
    im.save(b, dinh_dang)
    return b.getvalue()


class ThuVienTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(tv, "THU_MUC", self.tmp / "thu_vien")
        p.start()
        self.addCleanup(p.stop)

    def test_tai_len_dung_lai_va_lay_lai(self):
        a = tv.luu(_png(), "Logo kenh A.png")
        self.assertEqual((a["rong"], a["cao"]), (60, 60))
        self.assertEqual(a["ten"], "Logo kenh A")
        self.assertTrue(tv.duong_dan(a["id"]).is_file())
        self.assertEqual([t["id"] for t in tv.danh_sach()], [a["id"]])

    def test_cung_mot_anh_chi_co_mot_ban(self):
        a, b = tv.luu(_png(), "a.png"), tv.luu(_png(), "b.png")
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(tv.danh_sach()), 1)
        self.assertEqual(tv.luu(_png(mau=(0, 255, 0, 255)), "c.png")["id"] != a["id"], True)
        self.assertEqual(len(tv.danh_sach()), 2)

    def test_giu_nen_trong_suot_va_cat_hinh_tron(self):
        from PIL import Image
        a = tv.luu(_png(60, 60, (255, 0, 0, 255)), "tron.png")
        with Image.open(tv.duong_dan(a["id"])) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((0, 0))[3], 0)                          # 4 góc ngoài đường tròn phải trong suốt (alpha = 0)
            self.assertEqual(im.getpixel((59, 0))[3], 0)
            self.assertEqual(im.getpixel((0, 59))[3], 0)
            self.assertEqual(im.getpixel((59, 59))[3], 0)
            self.assertEqual(im.getpixel((30, 30)), (255, 0, 0, 255))            # tâm hình tròn giữ nguyên màu đỏ

    def test_jpg_va_anh_lon_duoc_thu_nho(self):
        a = tv.luu(_png(3000, 1500, (1, 2, 3, 255), "JPEG"), "to.jpg")
        self.assertEqual((a["rong"], a["cao"]), (tv.CANH_TOI_DA, tv.CANH_TOI_DA)) # crop vuông tâm rồi thu nhỏ thành hình vuông

    def test_tu_choi_khong_phai_anh_rong_va_qua_lon(self):
        for du_lieu, ma in ((b"khong phai anh", 400), (b"", 400), (b"x" * (tv.TOI_DA_BYTE + 1), 413)):
            with self.subTest(ma=ma):
                with self.assertRaises(HTTPException) as e:
                    tv.luu(du_lieu, "x.png")
                self.assertEqual(e.exception.status_code, ma)
        self.assertEqual(tv.danh_sach(), [])

    def test_ma_sai_dang_khong_ra_ngoai_thu_muc(self):
        for ma in ("../../etc/passwd", "ABCDEF0123456789", "123", "", "0123456789abcde/"):
            with self.subTest(ma=ma):
                self.assertIsNone(tv.duong_dan(ma))
                with self.assertRaises(HTTPException) as e:
                    tv.xoa(ma)
                self.assertEqual(e.exception.status_code, 404)

    def test_logo_dang_duoc_quy_trinh_dung_thi_khong_xoa_duoc(self):
        a = tv.luu(_png(), "a.png")
        with mock.patch.object(tv, "dung_boi", return_value=["Reup phim"]):
            with self.assertRaises(HTTPException) as e:
                tv.xoa(a["id"])
        self.assertEqual(e.exception.status_code, 409)
        self.assertIn("Reup phim", e.exception.detail)
        self.assertIsNotNone(tv.duong_dan(a["id"]))
        with mock.patch.object(tv, "dung_boi", return_value=[]):
            self.assertEqual(tv.xoa(a["id"]), {"ok": True})
        self.assertIsNone(tv.duong_dan(a["id"]))
        self.assertEqual(tv.danh_sach(), [])

    def test_dung_boi_tim_quy_trinh_theo_ma(self):
        from backend.tu_dong_hoa.services import quy_trinh
        wfs = [{"id": "1", "name": "A", "options": {"auto_edit": {"logo": {"file": "0123456789abcdef"}}}},
               {"id": "2", "name": "B", "options": {"auto_edit": {"logo": {}}}},
               {"id": "3", "name": "C", "options": {}}]
        with mock.patch.object(quy_trinh, "_load", return_value=wfs):
            self.assertEqual(tv.dung_boi("0123456789abcdef"), ["A"])
            self.assertEqual(tv.dung_boi("ffffffffffffffff"), [])

    def test_gioi_han_so_logo(self):
        with mock.patch.object(tv, "TOI_DA_LOGO", 2):
            tv.luu(_png(mau=(1, 1, 1, 255)), "1")
            tv.luu(_png(mau=(2, 2, 2, 255)), "2")
            with self.assertRaises(HTTPException) as e:
                tv.luu(_png(mau=(3, 3, 3, 255)), "3")
            self.assertEqual(e.exception.status_code, 409)
            tv.luu(_png(mau=(1, 1, 1, 255)), "da co")                           # ảnh đã có thì không tính thêm


class MoHinhTest(unittest.TestCase):
    def test_khong_chon_logo_rieng_thi_khong_doi_chu_ky(self):
        self.assertNotIn("file", AutoEdit(logo=AutoEditLogo()).model_dump()["logo"])
        self.assertEqual(AutoEdit(logo=AutoEditLogo(file="0123456789abcdef")).model_dump()["logo"]["file"], "0123456789abcdef")

    def test_doi_logo_thi_chu_ky_doi(self):
        a = AutoEdit(logo=AutoEditLogo(file="0123456789abcdef")).model_dump()
        b = AutoEdit(logo=AutoEditLogo(file="fedcba9876543210")).model_dump()
        self.assertNotEqual(a, b)

    def test_ma_sai_dang_bi_tu_choi(self):
        for ma in ("../x", "ABCDEF0123456789", "short", ""):
            with self.subTest(ma=ma):
                with self.assertRaises(Exception):
                    AutoEditLogo(file=ma)


class RouteTest(unittest.TestCase):
    """Gọi thẳng hàm route (venv không có httpx cho TestClient)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(tv, "THU_MUC", self.tmp / "thu_vien"),
                  mock.patch("backend.dung_video.routes.chinh_sua._yeu_cau_bien_tap", lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_them_liet_ke_lay_file_va_xoa(self):
        from backend.dung_video.routes import chinh_sua as r

        class Yeu:
            def __init__(self, du_lieu): self.du_lieu = du_lieu
            async def stream(self):
                for i in range(0, len(self.du_lieu), 4096):
                    yield self.du_lieu[i:i + 4096]

        a = asyncio.run(r.api_them_logo(Yeu(_png()), "kenh.png"))
        self.assertEqual(asyncio.run(r.api_thu_vien_logo())["logos"][0]["id"], a["id"])
        self.assertEqual(asyncio.run(r.api_logo_thu_vien_file(a["id"])).media_type, "image/png")
        with mock.patch.object(tv, "dung_boi", return_value=[]):
            asyncio.run(r.api_xoa_logo_thu_vien(a["id"]))
        with self.assertRaises(HTTPException) as e:
            asyncio.run(r.api_logo_thu_vien_file(a["id"]))
        self.assertEqual(e.exception.status_code, 404)

    def test_logo_qua_lon_bi_chan_khi_dang_doc(self):
        from backend.dung_video.routes import chinh_sua as r

        class Lon:
            async def stream(self):
                for _ in range(12):
                    yield b"x" * (1024 * 1024)

        with self.assertRaises(HTTPException) as e:
            asyncio.run(r.api_them_logo(Lon(), "to.png"))
        self.assertEqual(e.exception.status_code, 413)


def _co_ffmpeg() -> bool:
    from backend.shared.constants.cau_hinh import FFMPEG
    try:
        subprocess.run([FFMPEG, "-version"], capture_output=True, timeout=10, check=True)
        return True
    except Exception:
        return False


@unittest.skipUnless(_co_ffmpeg(), "Cần ffmpeg")
class ChenLogoThatTest(unittest.TestCase):
    """Chạy thật `_auto_edit` với logo riêng của quy trình: logo đỏ phải xuất hiện ở góc dưới phải của video xanh."""

    def setUp(self):
        from backend.giong_noi.services import long_tieng
        self.long_tieng = long_tieng
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(tv, "THU_MUC", self.tmp / "thu_vien"), mock.patch.object(long_tieng, "THU_MUC_BIEN_TAP", self.tmp / "bien_tap")):
            p.start()
            self.addCleanup(p.stop)
        from backend.shared.constants.cau_hinh import FFMPEG
        self.FFMPEG = FFMPEG
        self.video = self.tmp / "nguon.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x1030c0:s=320x240:d=2:r=25", "-pix_fmt", "yuv420p", str(self.video)], check=True)

    def _pixel(self, video: Path, x: int, y: int):
        import cv2
        import numpy as np
        ra = subprocess.run([self.FFMPEG, "-v", "error", "-ss", "0.5", "-i", str(video), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "bmp", "-"], capture_output=True).stdout
        anh = cv2.imdecode(np.frombuffer(ra, np.uint8), cv2.IMREAD_COLOR)
        return [int(v) for v in anh[y, x]]                                       # B, G, R

    def _chay(self, cfg):
        job_dir = self.tmp / "job"
        job_dir.mkdir(exist_ok=True)
        files: dict = {}
        job: dict = {}
        note = self.long_tieng._auto_edit(job, job_dir, cfg, self.video, "t", files)
        return note, files

    def test_chen_logo_rieng_cua_quy_trinh(self):
        ma = tv.luu(_png(60, 60, (255, 0, 0, 255)), "do.png")["id"]
        note, files = self._chay(AutoEdit(logo=AutoEditLogo(position="br", size=20, opacity=1.0, file=ma)))
        self.assertIsNone(note)
        out = Path(files["video-edited"][0])
        b, g, r = self._pixel(out, 282, 202)                                     # giữa logo: rộng 64px, cách mép 6px
        self.assertGreater(r, 200)
        self.assertLess(g, 60)
        self.assertLess(b, 60)
        b2, g2, r2 = self._pixel(out, 40, 40)                                    # chỗ khác vẫn là nền xanh
        self.assertGreater(b2, r2)

    def test_logo_da_chon_khong_con_thi_bao_ro_va_khong_dung_logo_mac_dinh(self):
        note, files = self._chay(AutoEdit(logo=AutoEditLogo(file="aaaaaaaaaaaaaaaa")))
        self.assertIn("không còn trong thư viện logo", note)
        self.assertNotIn("video-edited", files)

    def test_khong_chon_logo_rieng_thi_dung_logo_mac_dinh_nhu_cu(self):
        with mock.patch.object(self.long_tieng, "_saved_logo_path", return_value=None):
            note, files = self._chay(AutoEdit(logo=AutoEditLogo()))
        self.assertIn("Chưa lưu logo mặc định", note)


if __name__ == "__main__":
    unittest.main()
