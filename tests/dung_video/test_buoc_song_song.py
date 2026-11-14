"""Các bước của tác vụ (job["steps"]) và dò chữ chạy SONG SONG: ghi bước an toàn nhiều luồng, dò chữ trên video gốc lúc còn dịch/đọc rồi `_auto_edit` dùng lại,
dò lại khi kết quả không còn khớp, hai lần dò độc lập chạy cùng lúc."""

import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit, CoverCorners, CoverText
from backend.dung_video.services import tim_chu_can_che as tc
from backend.giong_noi.services import long_tieng as lt
from tests.dung_video.test_che_chu_o_goc import tao_video_goc
from tests.dung_video.test_che_chu_theo_noi_dung import _san_sang_that, doc_khung


class GhiBuocTest(unittest.TestCase):
    def test_vong_doi_mot_buoc(self):
        job: dict = {}
        lt._ghi_buoc(job, "a", "Bước A", status="pending")
        self.assertEqual(job["steps"][0]["status"], "pending")
        lt._ghi_buoc(job, "a", status="running", percent=10)
        t0 = job["steps"][0]["started"]
        self.assertIsNotNone(t0)
        lt._ghi_buoc(job, "a", status="running", percent=50)
        self.assertEqual(job["steps"][0]["started"], t0)                         # cập nhật tiến độ không đặt lại giờ bắt đầu
        time.sleep(0.05)
        lt._ghi_buoc(job, "a", status="done", detail="ok")
        b = job["steps"][0]
        self.assertEqual((b["status"], b["percent"], b["detail"]), ("done", 100, "ok"))
        self.assertGreaterEqual(b["seconds"], 0.0)
        giay = b["seconds"]
        lt._ghi_buoc(job, "a", status="done")
        self.assertEqual(job["steps"][0]["seconds"], giay)                       # báo xong lần nữa không đổi số giây
        self.assertEqual(len(job["steps"]), 1)

    def test_giu_thu_tu_xuat_hien(self):
        job: dict = {}
        for k in ("transcript", "lang:vi", "scan-texts", "render"):
            lt._ghi_buoc(job, k, k, status="pending")
        lt._ghi_buoc(job, "lang:vi", status="running")
        self.assertEqual([b["key"] for b in job["steps"]], ["transcript", "lang:vi", "scan-texts", "render"])

    def test_dong_cac_buoc_dang_chay_khi_loi(self):
        job: dict = {}
        lt._ghi_buoc(job, "a", "A", status="running")
        lt._ghi_buoc(job, "b", "B", status="done")
        lt._ghi_buoc(job, "c", "C", status="pending")
        lt._dong_buoc_dang_chay(job, "error", "hỏng")
        st = {b["key"]: (b["status"], b["detail"]) for b in job["steps"]}
        self.assertEqual(st["a"], ("error", "hỏng"))
        self.assertEqual(st["b"][0], "done")
        self.assertEqual(st["c"][0], "pending")

    def test_nhieu_luong_ghi_cung_luc_khong_mat_buoc(self):
        job: dict = {}

        def ghi(i: int) -> None:
            for j in range(50):
                lt._ghi_buoc(job, f"b{i}", f"B{i}", status="running", percent=j)
            lt._ghi_buoc(job, f"b{i}", status="done")

        ts = [threading.Thread(target=ghi, args=(i,)) for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(job["steps"]), 8)
        self.assertTrue(all(b["status"] == "done" for b in job["steps"]))


class KhongApDungTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.video = self.tmp / "v.mp4"
        self.video.write_bytes(b"x")
        p = mock.patch.object(tc, "san_sang", return_value=(True, ""))
        p.start()
        self.addCleanup(p.stop)

    def test_khong_bat_do_chu_thi_khong_lam_gi(self):
        self.assertIsNone(lt._bat_dau_quet_truoc({}, AutoEdit(), (str(self.video), "mp4", None), 10.0))

    def test_nguon_la_link_hoac_khong_co_file(self):
        cfg = AutoEdit(cover_texts=[CoverText(text="abc")])
        self.assertIsNone(lt._bat_dau_quet_truoc({}, cfg, ("https://cdn.example/v.mp4", "mp4", None), 10.0))
        self.assertIsNone(lt._bat_dau_quet_truoc({}, cfg, (str(self.tmp / "khong_co.mp4"), "mp4", None), 10.0))

    def test_chua_biet_thoi_luong_hoac_cat_vo_ly(self):
        cfg = AutoEdit(cover_texts=[CoverText(text="abc")])
        self.assertIsNone(lt._bat_dau_quet_truoc({}, cfg, (str(self.video), "mp4", None), 0))
        self.assertIsNone(lt._bat_dau_quet_truoc({}, AutoEdit(cover_texts=[CoverText(text="abc")], trim_start=20), (str(self.video), "mp4", None), 10.0))
        self.assertIsNone(lt._bat_dau_quet_truoc({}, AutoEdit(cover_texts=[CoverText(text="abc")], trim_end=9.9), (str(self.video), "mp4", None), 10.0))

    def test_chua_cai_ocr(self):
        with mock.patch.object(tc, "san_sang", return_value=(False, "thiếu OCR")):
            cfg = AutoEdit(cover_texts=[CoverText(text="abc")])
            self.assertIsNone(lt._bat_dau_quet_truoc({}, cfg, (str(self.video), "mp4", None), 10.0))


@unittest.skipUnless(_san_sang_that(), "Cần ffmpeg và RapidOCR")
class ChayThatSongSongTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.video = cls.tmp / "nguon.mp4"
        tao_video_goc(cls.video)
        cls._cache_cu = tc.THU_MUC_CACHE

    @classmethod
    def tearDownClass(cls):
        tc.THU_MUC_CACHE = cls._cache_cu
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        tc.THU_MUC_CACHE = self.tmp / f"cache_{self._testMethodName}"            # mỗi test một cache riêng: không dùng chung kết quả quét
        self.job_dir = self.tmp / f"job_{self._testMethodName}"
        self.job_dir.mkdir()

    cfg = AutoEdit(cover_texts=[CoverText(text="Nâu ReviewPhim", mode="box")], cover_corners=CoverCorners(corners=["tl", "br"], w=0.55, h=0.12, mode="box"))

    def _edit(self, ket, job=None):
        job = job if job is not None else {"status": "running"}
        files: dict = {}
        note = lt._auto_edit(job, self.job_dir, self.cfg, self.video, "t", files, ket)
        self.assertIsNone(note, note)
        return job, Path(files["video-edited"][0])

    def _kiem_video_da_che(self, out):
        for giay in (1.0, 2.5, 5.0, 6.0):
            chu = tc.chuan_hoa(" ".join(doc_khung(out, giay)))
            self.assertNotIn("REVIEW", chu, f"giây {giay}: chữ vẫn còn: {chu}")
            self.assertIn("DECOY", chu, f"giây {giay}: chữ ở giữa bị che nhầm: {chu}")

    def test_do_truoc_tren_video_goc_roi_dung_lai(self):
        job = {"status": "running"}
        ket = lt._bat_dau_quet_truoc(job, self.cfg, (str(self.video), "mp4", None), 10.0)
        self.assertIsNotNone(ket)
        self.assertEqual(set(ket["futs"]), {"texts", "corners"})
        for f in ket["futs"].values():
            f.result(timeout=120)
        steps = {b["key"]: b for b in job["steps"]}
        self.assertEqual(steps["scan-texts"]["status"], "done")
        self.assertEqual(steps["scan-corners"]["status"], "done")
        with mock.patch.object(tc, "dung_vung", side_effect=AssertionError("dò lại chữ cần che")), \
                mock.patch.object(tc, "dung_vung_goc", side_effect=AssertionError("dò lại chữ ở góc")):
            job, out = self._edit(ket, job)                                       # dùng kết quả dò sẵn: không dò lần nữa
        self._kiem_video_da_che(out)
        self.assertEqual({b["key"]: b["status"] for b in job["steps"]}["edit"], "done")

    def test_ket_qua_do_sau_khong_khop_thi_do_lai(self):
        job = {"status": "running"}
        ket = lt._bat_dau_quet_truoc(job, self.cfg, (str(self.video), "mp4", None), 10.0)
        for f in ket["futs"].values():
            f.result(timeout=120)
        ket["hieu_luc"] = 6.0                                                     # lệch hơn 2 giây so với video thật (10 giây)
        lan = {"n": 0}
        goc = tc.dung_vung

        def dem(*a, **k):
            lan["n"] += 1
            return goc(*a, **k)

        with mock.patch.object(tc, "dung_vung", side_effect=dem):
            _, out = self._edit(ket, job)
        self.assertEqual(lan["n"], 1)                                             # dò lại trên video đã dựng
        self._kiem_video_da_che(out)

    def test_khong_co_do_truoc_thi_hai_lan_do_chay_cung_luc(self):
        hien_tai, cao_nhat, khoa = {"n": 0}, {"n": 0}, threading.Lock()
        g1, g2 = tc.dung_vung, tc.dung_vung_goc

        def boc(ham):
            def chay(*a, **k):
                with khoa:
                    hien_tai["n"] += 1
                    cao_nhat["n"] = max(cao_nhat["n"], hien_tai["n"])
                try:
                    time.sleep(0.3)                                               # giữ đủ lâu để hai luồng chồng lên nhau
                    return ham(*a, **k)
                finally:
                    with khoa:
                        hien_tai["n"] -= 1
            return chay

        with mock.patch.object(tc, "dung_vung", side_effect=boc(g1)), mock.patch.object(tc, "dung_vung_goc", side_effect=boc(g2)):
            job, out = self._edit(None)
        self.assertEqual(cao_nhat["n"], 2)
        self._kiem_video_da_che(out)
        self.assertEqual({b["key"]: b["status"] for b in job["steps"] if b["key"].startswith("scan-")}, {"scan-texts": "done", "scan-corners": "done"})

    def test_huy_khi_dang_do_truoc_thi_dung(self):
        job = {"status": "running"}
        ket = lt._bat_dau_quet_truoc(job, self.cfg, (str(self.video), "mp4", None), 10.0)
        job["cancel"] = True
        for f in ket["futs"].values():
            try:
                f.result(timeout=120)
            except RuntimeError as e:
                self.assertIn("huỷ", str(e))
        steps = {b["key"]: b["status"] for b in job["steps"]}
        self.assertTrue(all(steps[k] in ("done", "error") for k in ("scan-texts", "scan-corners")), steps)

    def test_toc_do_song_song_khong_cham_hon_lan_luot(self):
        goc = CoverCorners(corners=["tl", "br"], w=0.55, h=0.12)
        t0 = time.time()
        tc.dung_vung(str(self.video), 0.0, None, 10.0, [CoverText(text="Nâu ReviewPhim")])
        tc.dung_vung_goc(str(self.video), 0.0, None, 10.0, goc)
        lan_luot = time.time() - t0
        tc.THU_MUC_CACHE = self.tmp / "cache_song_song_moi"                       # cache mới: đo lại lần dò thật
        job = {"status": "running"}
        t0 = time.time()
        ket = lt._bat_dau_quet_truoc(job, self.cfg, (str(self.video), "mp4", None), 10.0)
        for f in ket["futs"].values():
            f.result(timeout=120)
        song_song = time.time() - t0
        print(f"\n[dò chữ] lần lượt {lan_luot:.1f}s, song song {song_song:.1f}s cho 10 giây video 720x1280")
        self.assertLess(song_song, lan_luot * 1.3 + 0.5)


if __name__ == "__main__":
    unittest.main()
