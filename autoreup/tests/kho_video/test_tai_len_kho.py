"""Tải video từ máy lên Kho (kho_video/services/tai_len_kho.py): nhận file, chống trùng theo nội dung, đổi sang mp4, dọn file tạm khi lỗi / huỷ."""

import asyncio
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException
from starlette.requests import ClientDisconnect

from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib
from backend.kho_video.services import tai_len_kho as tl


class _LuongNgay:
    """Thay threading.Thread: chạy luôn để test đọc được kết quả ngay sau khi nhận xong file."""

    def __init__(self, target, args=(), daemon=None):
        self._chay = lambda: target(*args)

    def start(self):
        self._chay()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "cần ffmpeg/ffprobe")
class TaiLenKhoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._nguon = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._nguon.cleanup)
        d = Path(cls._nguon.name)

        def tao(ten, *ma_hoa, tieng=True):
            am = ["-f", "lavfi", "-i", "sine=duration=2"] if tieng else []
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=2",
                            *am, "-shortest", *ma_hoa, str(d / ten)], check=True)
            return (d / ten).read_bytes()

        cls.mp4 = tao("a.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
        cls.mkv = tao("a.mkv", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac")
        cls.webm = tao("a.webm", "-c:v", "libvpx", "-c:a", "libopus")
        cls.cam = tao("cam.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", tieng=False)
        # quay dọc bằng điện thoại: khung ghi 320x180 kèm dấu xoay 90°
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-display_rotation", "90", "-i", str(d / "a.mp4"), "-c", "copy",
                        str(d / "doc.mp4")], check=True)
        cls.doc = (d / "doc.mp4").read_bytes()

    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.root = Path(tam.name) / "kho"
        self.root.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None), mock.patch.dict(lib._jobs, clear=True),
                  mock.patch.object(lib, "_nghe_muc_moi", []), mock.patch.object(tl, "threading", mock.Mock(Thread=_LuongNgay))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(tam.cleanup)

    def _gui(self, noi_dung, ten="Video thử.mp4", co=None, khoi=50_000, giua=None, **kw):
        async def luong():
            for i in range(0, len(noi_dung), khoi):
                if giua and i:
                    giua()
                yield noi_dung[i:i + khoi]
            yield b""
        return asyncio.run(tl.nhan_tep(luong(), ten, len(noi_dung) if co is None else co, **kw))

    def _muc(self, kq):
        job = lib._jobs[kq["job_id"]]
        self.assertEqual(job["status"], "done", job.get("error"))
        return lib.get_item(job["item"]["id"])

    def _tep(self):
        return sorted(p.name for p in self.root.rglob("*") if p.is_file() and not p.name.startswith("index.json"))

    def test_mp4_giu_nguyen_tung_byte_va_thanh_video_goc(self):
        nghe = mock.Mock()
        lib.dang_ky_muc_moi(nghe)
        m = self._muc(self._gui(self.mp4, "Tập_1 phở bò.mp4", workflow_id="wf1"))
        self.assertEqual((self.root / m["rel"]).read_bytes(), self.mp4)
        self.assertEqual((m["title"], m["platform"], m["channel"], m["url"]), ("Tập 1 phở bò", "Máy tính", "Tải lên từ máy", ""))
        self.assertEqual((m["width"], m["height"], m["ext"], m["workflow_id"]), (320, 180, "mp4", "wf1"))
        self.assertAlmostEqual(m["duration"], 2, delta=0.3)
        self.assertEqual(m["size"], len(self.mp4))
        self.assertTrue((self.root / m["thumb_rel"]).is_file())
        self.assertFalse(lib.public_item(m)["missing"])
        nghe.assert_called_once_with(m["id"])
        self.assertEqual(len(self._tep()), 2)                     # video + ảnh, không sót .part

    def test_gui_lai_cung_file_thi_bao_da_co(self):
        m = self._muc(self._gui(self.mp4))
        kq = self._gui(self.mp4, "ten khac.mp4")
        self.assertEqual((kq["status"], kq["item"]["id"]), ("exists", m["id"]))
        self.assertEqual(len(lib.list_items()), 1)
        self.assertEqual(len(self._tep()), 2)
        self.assertEqual(len(lib._jobs), 1)

    def test_hai_video_trung_ten_khong_de_nhau(self):
        a, b = self._muc(self._gui(self.mp4)), self._muc(self._gui(self.cam))
        self.assertNotEqual(a["rel"], b["rel"])
        self.assertEqual((self.root / a["rel"]).read_bytes(), self.mp4)
        self.assertEqual((self.root / b["rel"]).read_bytes(), self.cam)

    def test_dinh_dang_khac_thanh_mp4(self):
        for ten, noi_dung, hinh, tieng in (("a.mkv", self.mkv, "h264", "aac"), ("b.webm", self.webm, "h264", "aac")):
            with self.subTest(ten):
                m = self._muc(self._gui(noi_dung, ten))
                self.assertTrue(m["rel"].endswith(".mp4"))
                tt = tl._do(self.root / m["rel"])
                self.assertEqual((tt["hinh"], tt["tieng"], tt["rong"], tt["cao"]), (hinh, tieng, 320, 180))
        self.assertEqual(len(self._tep()), 4)

    def test_video_dien_thoai_quay_doc_duoc_xoay_that(self):
        self.assertEqual(abs(tl._do(Path(self._nguon.name) / "doc.mp4")["xoay"]), 90)
        m = self._muc(self._gui(self.doc, "doc.mp4"))
        tt = tl._do(self.root / m["rel"])
        self.assertEqual((m["width"], m["height"], tt["rong"], tt["cao"], tt["xoay"]), (180, 320, 180, 320, 0))

    def test_file_khong_phai_video_bao_loi_va_khong_de_lai_gi(self):
        kq = self._gui(b"khong phai video" * 1000)
        job = lib._jobs[kq["job_id"]]
        self.assertEqual(job["status"], "error")
        self.assertIn("không phải video", job["error"])
        self.assertEqual((self._tep(), lib.list_items()), ([], []))

    def test_tu_choi_truoc_khi_nhan(self):
        for ma, ten, co in ((400, "a.exe", 10), (400, "khong-duoi", 10), (413, "a.mp4", tl.CO_TOI_DA + 1)):
            with self.subTest(ten), self.assertRaises(HTTPException) as cm:
                self._gui(self.mp4, ten, co=co)
            self.assertEqual(cm.exception.status_code, ma)
        with mock.patch.object(lib, "con_trong", return_value=1024), self.assertRaises(HTTPException) as cm:
            self._gui(self.mp4)
        self.assertEqual(cm.exception.status_code, 507)
        self.assertEqual((lib._jobs, self._tep()), ({}, []))

    def test_file_rong_va_file_thieu(self):
        for noi_dung, co in ((b"", 0), (self.mp4, len(self.mp4) + 5)):
            with self.assertRaises(HTTPException) as cm:
                self._gui(noi_dung, co=co)
            self.assertEqual(cm.exception.status_code, 400)
        self.assertEqual(self._tep(), [])
        self.assertEqual(lib.active_jobs(), [])

    def test_huy_hoac_mat_ket_noi_giua_chung(self):
        def huy():
            for jid in lib._jobs:
                lib.cancel_job(jid)

        def mat():
            raise ClientDisconnect()
        for giua in (huy, mat):
            with self.subTest(giua.__name__), self.assertRaises(HTTPException) as cm:
                self._gui(self.mp4, khoi=len(self.mp4) // 2, giua=giua)
            self.assertEqual(cm.exception.status_code, 409)
        self.assertEqual({j["status"] for j in lib._jobs.values()}, {"cancelled"})
        self.assertEqual(self._tep(), [])

    def test_huy_luc_dang_ma_hoa(self):
        def chay(doi_so, job):
            job["cancel"] = True
            return ffmpeg_that(doi_so, job)
        ffmpeg_that = tl._ffmpeg
        with mock.patch.object(tl, "_ffmpeg", side_effect=chay):
            kq = self._gui(self.webm, "a.webm")
        self.assertEqual(lib._jobs[kq["job_id"]]["status"], "cancelled")
        self.assertEqual((self._tep(), lib.list_items()), ([], []))

    def test_ghi_chi_muc_loi_thi_don_ca_file_da_dat_ten(self):
        with mock.patch.object(lib, "_save_index", side_effect=OSError("đầy ổ")):
            kq = self._gui(self.mp4)
        self.assertEqual(lib._jobs[kq["job_id"]]["status"], "error")
        self.assertEqual(self._tep(), [])

    def test_route_doi_dung_content_type(self):
        for kieu in ("", "text/plain", "multipart/form-data; boundary=x"):
            with self.assertRaises(HTTPException) as cm:
                asyncio.run(route.api_library_tai_len(mock.Mock(headers={"content-type": kieu}), "a.mp4", ""))
            self.assertEqual(cm.exception.status_code, 415)


if __name__ == "__main__":
    unittest.main()
