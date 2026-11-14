"""File tải lên còn trên đĩa nhưng mất khỏi bộ nhớ (server khởi động lại, kể cả --reload): dùng tiếp được, không báo hết hạn."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.models.chinh_sua import EditSource
from backend.shared.tac_vu import co_so_tac_vu

FFMPEG = shutil.which("ffmpeg")
HAVE_FFMPEG = bool(FFMPEG and shutil.which("ffprobe"))


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg")
class RecoverUploadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.edit = Path(self.tmp.name) / "edit"
        (self.edit / "uploads").mkdir(parents=True)
        self.uid = "a1b2c3d4e5f6"
        self.path = self.edit / "uploads" / f"{self.uid}.mp4"
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                        "testsrc=size=320x180:rate=10:duration=1", "-pix_fmt", "yuv420p", str(self.path)], check=True)
        self.patches = [mock.patch.object(co_so_tac_vu, "THU_MUC_BIEN_TAP", self.edit), mock.patch.dict(co_so_tac_vu._cac_tep_tai_len, {}, clear=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def src(self, ref):
        return EditSource(kind="upload", ref=ref)

    def test_mat_khoi_bo_nho_van_dung_lai_duoc(self):
        self.assertNotIn(self.uid, co_so_tac_vu._cac_tep_tai_len)             # như sau khi server khởi động lại
        path, ext, info = co_so_tac_vu._giai_nguon(self.src(self.uid))
        self.assertEqual(Path(path), self.path)
        self.assertEqual(ext, "mp4")
        self.assertTrue(info["has_video"])
        self.assertIn(self.uid, co_so_tac_vu._cac_tep_tai_len)                 # đã đăng ký lại cho các lần sau

    def test_ma_la_hoac_co_ky_tu_duong_dan_bi_tu_choi(self):
        for ref in ("../uploads/" + self.uid, "khong-co-file", "A1B2C3D4E5F6", self.uid + "/../x", ""):
            with self.assertRaises(HTTPException, msg=ref) as cm:
                co_so_tac_vu._giai_nguon(self.src(ref))
            self.assertEqual(cm.exception.status_code, 404)

    def test_file_qua_han_thi_van_het_han(self):
        old = time.time() - co_so_tac_vu.THOI_HAN_TAI_LEN - 60
        os.utime(self.path, (old, old))
        with self.assertRaises(HTTPException) as cm:
            co_so_tac_vu._giai_nguon(self.src(self.uid))
        self.assertEqual(cm.exception.status_code, 404)

    def test_khong_phai_video_hop_le_thi_khong_dang_ky(self):
        bad = self.edit / "uploads" / "ffffffffffff.mp4"
        bad.write_bytes(b"khong phai video")
        with self.assertRaises(HTTPException):
            co_so_tac_vu._giai_nguon(self.src("ffffffffffff"))
        self.assertNotIn("ffffffffffff", co_so_tac_vu._cac_tep_tai_len)


if __name__ == "__main__":
    unittest.main()
