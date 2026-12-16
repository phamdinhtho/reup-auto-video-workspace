"""Video gốc lưu tách hình / tiếng dùng chung file ghép với thành phẩm (`kho.dung_ban_ghep`, `quy_trinh._process_original`, 16/12/2026).

Trước đó quy trình giữ video gốc ghép hình + tiếng thành một file MỚI cho thành phẩm, cặp (hình) / (tiếng) vẫn nằm lại: Kho tốn gấp đôi tới khi dọn.
Chạy ffmpeg thật trên video vài giây do test tự tạo."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import kho
from backend.shared.constants.cau_hinh import FFMPEG
from backend.shared.tac_vu import thung_rac
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh

CO_FFMPEG = bool(FFMPEG and shutil.which(FFMPEG)) and bool(shutil.which("ffprobe"))


def _chay(*doi_so):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *doi_so], check=True, capture_output=True)


@unittest.skipUnless(CO_FFMPEG, "cần ffmpeg và ffprobe")
class CaBanGhep(unittest.TestCase):
    REL = "Bilibili/Kênh A/Phim hay p02 (hình).mp4"
    AUDIO_REL = "Bilibili/Kênh A/Phim hay p02 (tiếng).m4a"

    def setUp(self):
        self._tam = tempfile.TemporaryDirectory()
        goc = Path(self._tam.name)
        self.root = goc / "kho"
        self._va = [mock.patch.object(kho, "LIBRARY_DIR", self.root), mock.patch.object(kho, "INDEX_FILE", self.root / "index.json"),
                    mock.patch.object(kho, "_index_cache", None), mock.patch.object(thung_rac, "THUNG", goc / "thung-rac")]
        for v in self._va:
            v.start()
        self.hinh, self.tieng = self.root / self.REL, self.root / self.AUDIO_REL
        self.hinh.parent.mkdir(parents=True)
        _chay("-f", "lavfi", "-i", "testsrc=size=160x90:rate=10:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(self.hinh))
        _chay("-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "aac", "-vn", str(self.tieng))
        self.muc = {"id": "abc123def456", "key": "bilibili:BVx?p=2", "url": "https://www.bilibili.com/video/BVx?p=2", "title": "Phim hay p02",
                    "platform": "Bilibili", "channel": "Kênh A", "rel": self.REL, "ext": "mp4", "audio_rel": self.AUDIO_REL, "audio_ext": "m4a",
                    "size": self.hinh.stat().st_size + self.tieng.stat().st_size, "duration": 3.0, "added_at": "2026-12-16T10:00:00"}
        kho._save_index([self.muc])

    def tearDown(self):
        for v in reversed(self._va):
            v.stop()
        self._tam.cleanup()

    def _ghep(self) -> Path:
        ghep = self.hinh.with_name(self.hinh.name + ".ghep.part")
        _chay("-i", str(self.hinh), "-i", str(self.tieng), "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-f", "mp4", str(ghep))
        return ghep

    def test_dung_ban_ghep_lam_video_goc_va_xoa_cap_cu(self):
        ghep = self._ghep()
        moi = kho.dung_ban_ghep(self.muc["id"], ghep, self.REL, self.AUDIO_REL)
        self.assertEqual(moi, self.root / "Bilibili/Kênh A/Phim hay p02.mp4")
        self.assertTrue(moi.is_file())
        self.assertFalse(ghep.exists())
        self.assertFalse(self.hinh.exists(), "file (hình) cũ phải bị xoá")
        self.assertFalse(self.tieng.exists(), "file (tiếng) cũ phải bị xoá")
        muc = kho.get_item(self.muc["id"])
        self.assertEqual(muc["rel"], "Bilibili/Kênh A/Phim hay p02.mp4")
        self.assertIsNone(muc.get("audio_rel"))
        self.assertIsNone(muc.get("audio_ext"))
        self.assertEqual(muc["size"], moi.stat().st_size)
        self.assertFalse(kho.public_item(muc)["split"])
        self.assertEqual(kho.source_path(self.muc["id"])[0], str(moi))
        # Thành phẩm nối cứng vào chính file đó: Kho chỉ giữ một bản
        tp = kho.add_product(moi, "Phim hay (Phần 2)", "Quy trình A", self.muc["id"], 3.0)
        self.assertEqual((self.root / kho.get_item(tp["id"])["rel"]).stat().st_nlink, 2)

    def test_trung_ten_thi_them_ma(self):
        (self.root / "Bilibili/Kênh A/Phim hay p02.mp4").write_bytes(b"khac")
        moi = kho.dung_ban_ghep(self.muc["id"], self._ghep(), self.REL, self.AUDIO_REL)
        self.assertEqual(moi.name, "Phim hay p02 [abc123].mp4")
        self.assertEqual((self.root / "Bilibili/Kênh A/Phim hay p02.mp4").read_bytes(), b"khac")

    def test_thoi_luong_lech_thi_giu_nguyen(self):
        ghep = self.hinh.with_name(self.hinh.name + ".ghep.part")           # file ghép hụt: chỉ 0,5 giây trong khi video 3 giây
        _chay("-f", "lavfi", "-i", "testsrc=size=160x90:rate=10:duration=0.5", "-f", "lavfi", "-i", "sine=duration=0.5", "-c:v", "libx264",
              "-pix_fmt", "yuv420p", "-c:a", "aac", "-f", "mp4", str(ghep))
        self.assertIsNone(kho.dung_ban_ghep(self.muc["id"], ghep, self.REL, self.AUDIO_REL))
        self.assertTrue(ghep.is_file())
        self.assertTrue(self.hinh.is_file() and self.tieng.is_file())
        self.assertEqual(kho.get_item(self.muc["id"])["audio_rel"], self.AUDIO_REL)

    def test_muc_da_doi_file_thi_khong_dung(self):
        ghep = self._ghep()
        self.assertIsNone(kho.dung_ban_ghep(self.muc["id"], ghep, "Bilibili/Kênh A/khac (hình).mp4", self.AUDIO_REL))
        self.assertTrue(ghep.is_file() and self.hinh.is_file() and self.tieng.is_file())

    def test_file_ghep_khac_thu_muc_thi_khong_dung(self):
        ghep = self._ghep()
        khac = self.root / "noi-khac.mp4"
        ghep.rename(khac)
        self.assertIsNone(kho.dung_ban_ghep(self.muc["id"], khac, self.REL, self.AUDIO_REL))
        self.assertTrue(khac.is_file() and self.hinh.is_file())

    def test_ghi_chi_muc_loi_thi_tra_file_ve_cho_cu(self):
        ghep = self._ghep()
        with mock.patch.object(kho, "_save_index", side_effect=OSError("đĩa đầy")):
            self.assertIsNone(kho.dung_ban_ghep(self.muc["id"], ghep, self.REL, self.AUDIO_REL))
        self.assertTrue(ghep.is_file())
        self.assertFalse((self.root / "Bilibili/Kênh A/Phim hay p02.mp4").exists())
        self.assertTrue(self.hinh.is_file() and self.tieng.is_file())

    def _chay_quy_trinh(self):
        opts = WorkflowOptions(mode="original", save_product=True, langs=["vi"])
        st = {}
        with mock.patch.object(quy_trinh, "_mark"), mock.patch.object(quy_trinh, "_make_shorts"), mock.patch.object(quy_trinh, "_make_fb_ngan"):
            quy_trinh._process_original(dict(kho.get_item(self.muc["id"])), opts, "Quy trình A", st, {"cancel": False})
        return st

    def test_quy_trinh_giu_video_goc_chi_con_mot_ban(self):
        st = self._chay_quy_trinh()
        self.assertEqual(st.get("status"), "done", st)
        goc = kho.get_item(self.muc["id"])
        self.assertIsNone(goc.get("audio_rel"))
        tp = kho.get_item(st["product_id"])
        f_goc, f_tp = self.root / goc["rel"], self.root / tp["rel"]
        self.assertTrue(f_goc.samefile(f_tp), "thành phẩm phải là hard link của video gốc")
        media = sorted(p.name for p in self.root.rglob("*") if p.suffix in (".mp4", ".m4a", ".part"))
        self.assertEqual(len(media), 2, media)                  # một video gốc + một thành phẩm, cùng một dữ liệu trên đĩa
        self.assertFalse(any(p.endswith(".part") for p in media))

    def test_quy_trinh_khi_khong_dung_duoc_van_luu_thanh_pham_va_xoa_file_tam(self):
        with mock.patch.object(kho, "dung_ban_ghep", return_value=None):
            st = self._chay_quy_trinh()
        self.assertEqual(st.get("status"), "done", st)
        self.assertTrue(self.hinh.is_file() and self.tieng.is_file())
        self.assertTrue((self.root / kho.get_item(st["product_id"])["rel"]).is_file())
        self.assertFalse(any(self.root.rglob("*.part")), "file ghép tạm phải được xoá")


if __name__ == "__main__":
    unittest.main()
