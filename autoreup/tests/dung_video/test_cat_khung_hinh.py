"""Cắt khung hình (crop) ở tab Chỉnh sửa và Chỉnh sửa tự động: chỉ giữ vùng đã chọn, bỏ logo / chữ ở viền."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from fastapi import HTTPException
from pydantic import ValidationError

from backend.dung_video.models.chinh_sua import EditCrop, EditJob
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.dung_video.services import bien_tap
from backend.dung_video.services import quy_trinh_chuan
from backend.giong_noi.services import long_tieng
from backend.shared.constants.cau_hinh import FFMPEG, FFPROBE

VIDEO = ("/tmp/v.mp4", "mp4", {"has_video": True, "vcodec": "h264", "acodec": "aac"})
# Khung đỏ trong ảnh người dùng gửi: bỏ viền trái/trên (logo "AI | T16") và góc phải (logo kênh)
CROP = {"x": 0.08, "y": 0.06, "w": 0.9, "h": 0.9}


def _fc(cmd):
    return cmd[cmd.index("-filter_complex") + 1]


def _build(width=1920, height=1080, **kw):
    req = EditJob(name="x", output="mp4", **kw)
    with tempfile.TemporaryDirectory() as d:
        return bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, None, width, height)


class MoHinhTest(unittest.TestCase):
    def test_vung_phai_nam_trong_khung(self):
        with self.assertRaises(ValidationError):
            EditCrop(x=0.5, y=0, w=0.6, h=1)
        with self.assertRaises(ValidationError):
            EditCrop(x=0, y=0, w=0.1, h=1)          # quá nhỏ

    def test_khong_crop_thi_ban_dump_khong_doi(self):
        # Quy trình cũ (không crop): bản dump của auto_edit KHÔNG có khoá `crop`, nên chữ ký công đoạn "edit" và khoá bản chỉnh sửa giữ nguyên
        ae = AutoEdit(trim_start=2)
        self.assertNotIn("crop", ae.model_dump())
        self.assertNotIn("crop", WorkflowOptions(langs=["vi"], auto_edit=ae).model_dump()["auto_edit"])
        self.assertNotIn("crop", json.loads(ae.model_dump_json()))
        co = AutoEdit(trim_start=2, crop=CROP)
        self.assertEqual(co.model_dump()["crop"]["w"], 0.9)

    def test_doi_crop_thi_chu_ky_cong_doan_doi(self):
        item = {"id": "a", "size": 1}
        base = {"langs": ["vi"], "render": True, "auto_edit": AutoEdit().model_dump()}
        voi = {**base, "auto_edit": AutoEdit(crop=CROP).model_dump()}
        s1, s2 = quy_trinh_chuan.signatures(item, base), quy_trinh_chuan.signatures(item, voi)
        if "edit" in s1:
            self.assertNotEqual(s1["edit"], s2["edit"])


class BuildFfmpegCropTest(unittest.TestCase):
    def test_crop_roi_phong_ve_co_goc(self):
        fc = _fc(_build(crop=CROP))
        # 0.08*1920 = 153.6 -> 152 (chẵn); 0.9*1920 = 1728; 0.9*1080 = 972
        self.assertIn("crop=1728:972:152:64", fc)
        self.assertIn("scale=1920:1080:flags=lanczos", fc)
        self.assertTrue(fc.endswith("[vout]"))

    def test_khong_phong_thi_giu_co_da_cat(self):
        fc = _fc(_build(crop={**CROP, "scale": False}))
        self.assertIn("crop=1728:972:152:64", fc)
        self.assertNotIn("lanczos", fc)

    def test_ti_le_khac_thi_vua_khung_khong_meo(self):
        fc = _fc(_build(crop={"x": 0.25, "y": 0, "w": 0.5, "h": 1}))      # dải dọc giữa của video ngang
        self.assertIn("crop=960:1080:480:0", fc)
        self.assertNotIn("scale=", fc)               # đã cao bằng khung gốc: không phóng (và không phóng méo sang 1920 rộng)
        fc = _fc(_build(crop={"x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5}))
        self.assertIn("scale=1920:1080:flags=lanczos", fc)     # cùng tỉ lệ 16:9 thì phóng lại đủ khung gốc

    def test_crop_chay_sau_che_vung_truoc_doi_khung(self):
        fc = _fc(_build(crop=CROP, format="reels", fit="blur",
                        regions=[{"x": 0.1, "y": 0.8, "w": 0.5, "h": 0.1, "mode": "blur"}]))
        self.assertLess(fc.index("[r0]"), fc.index("crop=1728"))
        self.assertLess(fc.index("crop=1728"), fc.index("1080:1920"))
        self.assertNotIn("lanczos", fc)              # đổi khung lo việc co giãn, không phóng hai lần

    def test_crop_gan_het_khung_bo_qua(self):
        cmd = _build(crop={"x": 0, "y": 0, "w": 1, "h": 1})
        self.assertNotIn("-filter_complex", cmd)
        self.assertIn("copy", cmd)

    def test_crop_bat_buoc_ma_hoa_lai(self):
        self.assertIn("libx264", _build(crop=CROP))

    def test_khong_biet_kich_thuoc_thi_tu_choi(self):
        with self.assertRaises(HTTPException):
            _build(width=None, height=None, crop=CROP)

    def test_logo_tinh_theo_khung_sau_khi_cat(self):
        fc = _fc(_build(crop={**CROP, "scale": False}, watermark={"text": "@kenh"}))
        # watermark rộng 25% chiều rộng KHUNG ĐÃ CẮT (1728), không phải 1920
        self.assertIn(f"scale={round(1728 * 25 / 100 / 2) * 2}:-1", fc)


@unittest.skipUnless(FFMPEG and FFPROBE, "cần ffmpeg và ffprobe")
class FfmpegThatTest(unittest.TestCase):
    """Chạy ffmpeg thật: video đầu ra đúng cỡ và đúng phần hình được giữ."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.src = self.d / "src.mp4"
        # Nền xanh 640x360, ô ĐỎ ở góc trên trái (giả làm logo nằm ngoài vùng giữ lại), ô TRẮNG ở giữa
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=640x360:d=2:r=10",
                        "-vf", "drawbox=x=0:y=0:w=60:h=40:color=red:t=fill,drawbox=x=300:y=160:w=40:h=40:color=white:t=fill",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.src)], check=True)

    def _xuat(self, crop):
        probe = {"has_video": True, "vcodec": "h264", "acodec": None}
        req = EditJob(name="x", output="mp4", mute=True, crop=crop)
        cmd = bien_tap._build_ffmpeg(self.d, req, (str(self.src), "mp4", probe), None, None, 640, 360)
        subprocess.run(cmd, check=True, capture_output=True)
        return self.d / "out.mp4"

    def _co(self, path):
        out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
        s = json.loads(out)["streams"][0]
        return s["width"], s["height"]

    def _diem(self, path, x, y, w, h):
        """Màu RGB của một điểm ở khung đầu."""
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        i = (y * w + x) * 3
        return tuple(raw[i:i + 3])

    def test_cat_bo_logo_goc_va_phong_ve_co_goc(self):
        out = self._xuat({"x": 0.125, "y": 0.125, "w": 0.75, "h": 0.75})
        w, h = self._co(out)
        self.assertEqual((w, h), (640, 360))
        r, g, b = self._diem(out, 5, 5, w, h)            # góc trên trái: logo đỏ đã bị cắt bỏ, chỉ còn nền xanh
        self.assertGreater(b, 150)
        self.assertLess(r, 80)
        r, g, b = self._diem(out, 320, 180, w, h)        # ô trắng ở giữa vẫn còn (vùng giữ lại cân giữa)
        self.assertGreater(min(r, g, b), 200)

    def test_khong_phong_thi_ra_co_da_cat(self):
        out = self._xuat({"x": 0.125, "y": 0.125, "w": 0.75, "h": 0.75, "scale": False})
        self.assertEqual(self._co(out), (480, 270))


class AutoEditCropTest(unittest.TestCase):
    def test_auto_edit_truyen_crop_va_khong_bo_qua_khi_chi_co_crop(self):
        seen = {}

        def fake_build(job_dir, req, v, a, length, w, h, *rest):
            seen["req"] = req
            raise HTTPException(400, "dừng ở đây")

        cfg = AutoEdit(crop=CROP, format="reels")
        info = {"duration": 10, "width": 1080, "height": 1920}           # video đã đúng khung reels: có crop thì KHÔNG được bỏ qua
        orig_do, orig_build = long_tieng._do_file, long_tieng._build_ffmpeg
        long_tieng._do_file, long_tieng._build_ffmpeg = (lambda p: info), fake_build
        try:
            with tempfile.TemporaryDirectory() as d:
                note = long_tieng._auto_edit({}, Path(d), cfg, Path(d) / "dub.mp4", "x", {})
        finally:
            long_tieng._do_file, long_tieng._build_ffmpeg = orig_do, orig_build
        self.assertIn("dừng ở đây", note)
        self.assertEqual(seen["req"].crop.w, 0.9)
        self.assertEqual(seen["req"].format, "reels")


if __name__ == "__main__":
    unittest.main()
