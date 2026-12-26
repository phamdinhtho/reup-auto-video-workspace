"""Cắt một đoạn của video trong Kho thành video mới (dung_video/services/cong_cu_media.py: `start_trim`).
Chạy trên Kho tạm với ffmpeg thật; video gốc phải giữ nguyên từng byte."""

from pathlib import Path
import hashlib
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.services import cong_cu_media as cc
from backend.shared.tac_vu.co_so_tac_vu import _do_file
from backend.shared.constants.cau_hinh import FFMPEG
from backend.kho_video.services import kho as lib


def _bam(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class NhanDoanTest(unittest.TestCase):
    def test_nhan_ghi_ro_doan_da_cat(self):
        self.assertEqual(cc._nhan_doan(0, 600), "10 phút đầu")
        self.assertEqual(cc._nhan_doan(0, 90), "90 giây đầu")       # không tròn phút thì ghi bằng giây
        self.assertEqual(cc._nhan_doan(0, 45), "45 giây đầu")
        self.assertEqual(cc._nhan_doan(300, 600), "đoạn 5:00-15:00")
        self.assertEqual(cc._nhan_doan(3600, 600), "đoạn 1:00:00-1:10:00")


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class CatDoanTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None)):
            p.start()
            self.addCleanup(p.stop)
        lib._save_index([])
        self.nguon = self.root / "Bilibili" / "Kênh thử" / "Phim thử.mp4"
        self.nguon.parent.mkdir(parents=True)
        # 6 giây ĐỎ rồi 6 giây XANH, có tiếng: nhìn màu ở một giây bất kỳ là biết đoạn cắt bắt đầu từ đâu
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=6", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=25:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
                        "-c:v", "libx264", "-g", "50", "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.nguon)], check=True)
        lib._save_index([{
            "id": "nguon1", "key": "bilibili:BV1", "url": "https://www.bilibili.com/video/BV1", "platform": "Bilibili", "title": "Phim thử (2/2)",
            "channel": "Kênh thử", "ext": "mp4", "rel": self.nguon.relative_to(self.root).as_posix(), "size": self.nguon.stat().st_size,
            "duration": 12.0, "added_at": "2026-11-13T10:00:00",
        }])
        self.bam_truoc = _bam(self.nguon)

    def test_chia_thanh_cac_phan_thi_phan_nao_cung_mang_anh_bia_goc(self):
        bia = b"anh-bia-goc"
        self.nguon.with_suffix(".jpg").write_bytes(bia)
        muc = dict(lib.get_item("nguon1"), thumb_rel=self.nguon.with_suffix(".jpg").relative_to(self.root).as_posix())
        lib._save_index([muc])
        self._cho(cc.start_split("nguon1", 2)["job_id"])
        phan = [i for i in lib.list_items() if i["id"] != "nguon1"]
        self.assertEqual([lib._thumb_path(p).read_bytes() for p in phan], [bia, bia])

    def chay(self, start, seconds, name=""):
        return self._cho(cc.start_trim("nguon1", start, seconds, name)["job_id"])

    def _cho(self, job_id):
        han = time.time() + 120
        while time.time() < han:
            job = lib._jobs[job_id]
            if job["status"] in ("done", "error", "cancelled"):
                break
            time.sleep(0.2)
        self.assertEqual(job["status"], "done", job.get("error"))
        return job["item"]

    def mau_o(self, file: Path, giay: float) -> tuple:
        """Màu (R, G, B) của khung hình ở giây `giay`, đọc bằng ffmpeg từ một điểm ảnh giữa khung."""
        r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", str(giay), "-i", str(file), "-frames:v", "1",
                            "-vf", "crop=16:16:152:82,scale=1:1,format=rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True)
        return tuple(r.stdout[:3])

    def test_cat_tu_dau_ra_video_moi_trong_kho_va_giu_nguyen_video_cu(self):
        moi = self.chay(0, 4)
        self.assertEqual(moi["title"], "Phim thử (2/2) (4 giây đầu)")
        item = lib.get_item(moi["id"])
        self.assertEqual(item["key"], f"local:{moi['id']}")
        self.assertEqual((item["platform"], item["channel"], item["url"]), (lib.PRODUCT_PLATFORM, "Đã xử lý", ""))
        file = lib.LIBRARY_DIR / item["rel"]
        self.assertTrue(file.is_file())
        self.assertAlmostEqual(_do_file(str(file))["duration"], 4.0, delta=0.3)
        r, g, b = self.mau_o(file, 0.5)
        self.assertTrue(r > 200 and b < 80, f"khung đầu phải là đỏ, được {(r, g, b)}")
        # video cũ: còn mục, còn file, từng byte như trước
        self.assertEqual(_bam(self.nguon), self.bam_truoc)
        self.assertEqual({i["id"] for i in lib.list_items()}, {"nguon1", moi["id"]})
        self.assertEqual(lib.get_item("nguon1")["duration"], 12.0)

    def test_cat_giua_video_bat_dau_dung_moc(self):
        moi = self.chay(4, 4, "Đoạn thử")                 # giây 4-6 đỏ, 6-8 xanh
        file = lib.LIBRARY_DIR / lib.get_item(moi["id"])["rel"]
        self.assertEqual(moi["title"], "Đoạn thử")
        self.assertAlmostEqual(_do_file(str(file))["duration"], 4.0, delta=0.3)
        r, _, b = self.mau_o(file, 1.0)
        self.assertTrue(r > 200 and b < 80, f"giây 1 của đoạn (= giây 5 của nguồn) phải là đỏ, được {(r, 0, b)}")
        r, _, b = self.mau_o(file, 3.0)
        self.assertTrue(b > 200 and r < 80, f"giây 3 của đoạn (= giây 7 của nguồn) phải là xanh, được {(r, 0, b)}")
        self.assertTrue(_do_file(str(file))["has_audio"])
        self.assertEqual(_bam(self.nguon), self.bam_truoc)

    def test_doan_dai_hon_phan_con_lai_bi_tu_choi_va_khong_tao_gi(self):
        with self.assertRaises(HTTPException) as e:
            cc.start_trim("nguon1", 0, 20)
        self.assertEqual(e.exception.status_code, 400)
        with self.assertRaises(HTTPException) as e:
            cc.start_trim("nguon1", 8, 6)
        self.assertEqual(e.exception.status_code, 400)
        with self.assertRaises(HTTPException) as e:
            cc.start_trim("nguon1", 12, 1)
        self.assertEqual(e.exception.status_code, 400)
        self.assertEqual([i["id"] for i in lib.list_items()], ["nguon1"])

    def test_ma_khong_co_trong_kho_thi_404(self):
        with self.assertRaises(HTTPException) as e:
            cc.start_trim("khong_co", 0, 5)
        self.assertEqual(e.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
