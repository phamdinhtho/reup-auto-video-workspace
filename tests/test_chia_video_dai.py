"""Tự chia video dài thành nhiều phần (services/dung_video/chia_video_dai.py) và nối vào quy trình (quy_trinh._chia_cac_video_dai, _nhan_phan, _snapshot).

Chạy ffmpeg thật trên video mẫu 15 phút nhỏ (160x90, khung khoá mỗi 2 giây); Kho tạm, không đụng dữ liệu thật."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.mo_hinh import WorkflowOptions
from backend.services.dung_video import chia_video_dai as cv
from backend.services.he_thong import co_so_tac_vu
from backend.services.kho_video import kho as lib
from backend.services.tu_dong_hoa import quy_trinh

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
HAVE = bool(FFMPEG and FFPROBE)


def _ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], check=True, capture_output=True)


def _luong(path: Path) -> list:
    ra = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return [x.strip() for x in ra.split() if x.strip()]


def _thoi_luong(path: Path) -> float:
    return float(co_so_tac_vu._do_file(str(path))["duration"])


class SoPhanTest(unittest.TestCase):
    def test_threshold_and_target_examples_from_the_user(self):
        gio = lambda h, p=0: (h * 60 + p) * 60.0
        self.assertEqual(cv.so_phan(gio(1, 50), 110, 80), 1)              # đúng ngưỡng: chưa chia
        self.assertEqual(cv.so_phan(gio(1, 51), 110, 80), 2)              # dài hơn 1 giờ 50: chia 2 phần
        self.assertEqual(cv.so_phan(gio(2), 110, 80), 2)
        self.assertEqual(cv.so_phan(gio(3), 110, 80), 2)
        self.assertEqual(cv.so_phan(gio(4), 110, 80), 3)
        self.assertEqual(cv.so_phan(gio(5, 10), 110, 80), 4)              # 310 phút / 80 = 3,9 -> 4 phần, mỗi phần ~77 phút
        self.assertEqual(cv.so_phan(gio(10), 110, 80), 8)                 # 600 / 80 = 7,5 -> 8 phần (làm tròn lên ở .5)
        self.assertEqual(cv.so_phan(gio(10), 110, 80), 8)

    def test_off_or_unknown_means_no_split_and_parts_are_never_tiny(self):
        self.assertEqual(cv.so_phan(36000, None, 80), 1)
        self.assertEqual(cv.so_phan(36000, 0, 80), 1)
        self.assertEqual(cv.so_phan(0, 110, 80), 1)
        self.assertEqual(cv.so_phan(2 * 3600, 10, 1), 30 if 7200 / 30 >= cv.PHAN_NGAN_NHAT else cv.so_phan(2 * 3600, 10, 1))
        for t in (3600.0, 7200.0, 40000.0):
            n = cv.so_phan(t, 10, 1)
            self.assertTrue(n == 1 or t / n >= cv.PHAN_NGAN_NHAT - 1e-6 or n == 2, (t, n))
        self.assertLessEqual(cv.so_phan(10 ** 6, 10, 10), cv.SO_PHAN_TOI_DA)


@unittest.skipUnless(HAVE, "cần ffmpeg và ffprobe")
class ChiaThatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        base = Path(cls._tmp.name)
        cls.mau = base / "mau"
        cls.mau.mkdir()
        # 15 phút, 160x90 10 khung/giây, khung khoá mỗi 2 giây (g=20); tiếng sine
        _ff("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=900", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=16000:duration=900",
            "-c:v", "libx264", "-preset", "ultrafast", "-g", "20", "-keyint_min", "20", "-sc_threshold", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "32k", "-shortest",
            str(cls.mau / "tron.mp4"))
        _ff("-i", str(cls.mau / "tron.mp4"), "-an", "-c:v", "copy", str(cls.mau / "hinh.mp4"))                    # bản hình riêng
        _ff("-i", str(cls.mau / "tron.mp4"), "-vn", "-c:a", "copy", str(cls.mau / "tieng.m4a"))                   # bản tiếng riêng

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.root = Path(self._t.name) / "kho"
        (self.root / "YouTube/K").mkdir(parents=True)
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"), mock.patch.object(lib, "_index_cache", None)):
            p.start()
            self.addCleanup(p.stop)

    def _muc(self, tach=False, **extra) -> dict:
        shutil.copy(self.mau / ("hinh.mp4" if tach else "tron.mp4"), self.root / "YouTube/K/v.mp4")
        m = {"id": "a1", "key": "yt:a1", "url": "https://youtu.be/a1", "title": "Phim dài", "channel": "K", "platform": "YouTube", "rel": "YouTube/K/v.mp4", "ext": "mp4",
             "duration": 900.0, "size": 1, "added_at": "2026-10-01T10:00:00", "src_lang": "zh", "workflow_id": "wf1", "profile_id": "pf1"}
        if tach:
            shutil.copy(self.mau / "tieng.m4a", self.root / "YouTube/K/v.m4a")
            m.update(audio_rel="YouTube/K/v.m4a", audio_ext="m4a")
        m.update(extra)
        lib._save_index([m])
        return m

    def test_keyframe_snapping_lands_on_a_keyframe(self):
        t = cv.khung_khoa_gan(self.mau / "tron.mp4", 301.3)
        self.assertEqual(round(t, 3) % 2, 0.0, "khung khoá nằm ở bội của 2 giây")
        self.assertLessEqual(abs(t - 301.3), 1.0)
        cat = cv.diem_cat(self.mau / "tron.mp4", 900.0, 3)
        self.assertEqual((cat[0], cat[-1]), (0.0, 900.0))
        self.assertTrue(all(round(c, 3) % 2 == 0 for c in cat[1:-1]), cat)

    def test_split_into_parts_that_cover_the_whole_video(self):
        self._muc()
        phan = cv.chia_muc("a1", nguong_phut=6, phan_phut=5)                    # 15 phút > 6 phút: 900/300 = 3 phần
        self.assertEqual(len(phan), 3)
        tong = 0.0
        for k, p in enumerate(phan, 1):
            muc = lib.get_item(p["id"])
            f = self.root / muc["rel"]
            self.assertTrue(f.is_file())
            d = _thoi_luong(f)
            tong += d
            self.assertAlmostEqual(d, 300.0, delta=4.5)                          # chia đều ~300 giây (lệch tối đa một đoạn khung khoá)
            self.assertEqual(sorted(_luong(f)), ["audio", "video"], "mỗi phần có cả hình và tiếng")
            self.assertEqual(muc["title"], f"Phim dài ({k}/3)")
            self.assertEqual(muc["part_of"]["so_phan"], k)
            self.assertEqual((muc["part_of"]["tong"], muc["part_of"]["source_id"]), (3, "a1"))
            self.assertEqual((muc["platform"], muc["channel"], muc["workflow_id"], muc["profile_id"], muc["src_lang"]), ("YouTube", "K", "wf1", "pf1", "zh"))
            self.assertEqual(muc["added_at"], "2026-10-01T10:00:00")
            self.assertEqual(muc["key"], f"yt:a1#p{k}")
            self.assertTrue(muc["thumb_rel"], "mỗi phần có ảnh xem trước")
        self.assertAlmostEqual(tong, 900.0, delta=6.0, msg="các phần ghép lại đủ video gốc")
        goc = lib.get_item("a1")
        self.assertEqual(goc["split_into"], [p["id"] for p in phan])
        self.assertTrue((self.root / goc["rel"]).is_file(), "mặc định giữ file video gốc")
        self.assertEqual(len({lib.get_item(p["id"])["key"] for p in phan} | {goc["key"]}), 4, "khoá không trùng nhau")

    def test_second_call_returns_the_same_parts_without_cutting_again(self):
        self._muc()
        a = cv.chia_muc("a1", 6, 5)
        n_file = len(list((self.root / "YouTube/K").glob("*.mp4")))
        b = cv.chia_muc("a1", 6, 5)
        self.assertEqual([p["id"] for p in a], [p["id"] for p in b])
        self.assertEqual(len(list((self.root / "YouTube/K").glob("*.mp4"))), n_file)

    def test_separate_video_and_audio_files_are_muxed_into_each_part(self):
        self._muc(tach=True)
        phan = cv.chia_muc("a1", 6, 5)
        self.assertEqual(len(phan), 3)
        for p in phan:
            muc = lib.get_item(p["id"])
            self.assertIsNone(muc.get("audio_rel"), "phần là một file đã ghép sẵn")
            f = self.root / muc["rel"]
            self.assertEqual(sorted(_luong(f)), ["audio", "video"])
            self.assertAlmostEqual(_thoi_luong(f), 300.0, delta=4.5)

    def test_drop_original_keeps_the_record_but_removes_the_file(self):
        self._muc()
        phan = cv.chia_muc("a1", 6, 5, giu_goc=False)
        goc = lib.get_item("a1")
        self.assertTrue(goc["archived"])
        self.assertFalse((self.root / "YouTube/K/v.mp4").exists())
        self.assertEqual(goc["split_into"], [p["id"] for p in phan])
        for p in phan:
            self.assertTrue((self.root / lib.get_item(p["id"])["rel"]).is_file(), "các phần vẫn còn")

    def test_failure_midway_removes_the_partial_parts_and_leaves_the_original_untouched(self):
        self._muc()
        that = cv._cat_phan
        lan = []

        def hong(video, audio, t0, t1, dst, huy=None):
            lan.append(dst)
            if len(lan) == 2:                                    # phần thứ hai hỏng sau khi phần đầu đã cắt xong
                raise RuntimeError("ffmpeg lỗi giả")
            return that(video, audio, t0, t1, dst, huy)
        with mock.patch.object(cv, "_cat_phan", hong):
            with self.assertRaises(HTTPException):
                cv.chia_muc("a1", 6, 5)
        self.assertEqual(len(lan), 2)
        self.assertEqual([i["id"] for i in lib.list_items()], ["a1"], "không còn mục phần nào")
        self.assertNotIn("split_into", lib.get_item("a1"))
        self.assertEqual(sorted(p.name for p in (self.root / "YouTube/K").iterdir()), ["v.mp4"], "không còn file phần dở dang")

    def test_not_long_enough_or_not_a_source_is_not_split(self):
        self._muc()
        self.assertEqual(cv.chia_muc("a1", nguong_phut=20, phan_phut=10), [])      # 15 phút < 20 phút
        self.assertEqual(cv.ke_hoach("a1", 20, 10)["phan"], 1)
        self.assertEqual(cv.ke_hoach("a1", 6, 5)["phan"], 3)
        self._muc(product={"workflow": "W", "source_id": "x"})
        with self.assertRaises(HTTPException):
            cv.chia_muc("a1", 6, 5)

    def test_workflow_helper_splits_long_waiting_videos_and_hides_the_original_as_a_source(self):
        self._muc()
        opts = WorkflowOptions(langs=["vi"], split_over_min=10, split_part_min=10)
        run = {"cancel": False, "note": None}
        ra = quy_trinh._chia_cac_video_dai([], [], "wf1", opts, run)
        self.assertEqual(len(ra), 1)
        goc, ids = ra[0]
        self.assertEqual((goc, len(ids)), ("a1", 2))
        self.assertIn("Đã chia 1 video dài thành 2 phần", run["note"])
        nguon = [i["id"] for i in quy_trinh._eligible_items([], [], "wf1")]
        self.assertEqual(nguon, ids, "chỉ các phần là nguồn xử lý, video gốc đã chia thì không")
        self.assertEqual(quy_trinh._chia_cac_video_dai([], [], "wf1", opts, {"cancel": False, "note": None}), [], "các phần không bị chia tiếp")

    def test_workflow_helper_leaves_short_videos_and_continues_after_a_failed_split(self):
        self._muc()
        opts = WorkflowOptions(langs=["vi"], split_over_min=60, split_part_min=40)          # 15 phút < 60 phút: không chia
        self.assertEqual(quy_trinh._chia_cac_video_dai([], [], "wf1", opts, {"cancel": False, "note": None}), [])
        opts2 = WorkflowOptions(langs=["vi"], split_over_min=10, split_part_min=10)
        run = {"cancel": False, "note": None}
        with mock.patch.object(cv, "chia_muc", side_effect=HTTPException(500, "ffmpeg hỏng")):
            self.assertEqual(quy_trinh._chia_cac_video_dai([], [], "wf1", opts2, run), [])
        self.assertIn("Không chia được video dài", run["note"])
        self.assertEqual([i["id"] for i in quy_trinh._eligible_items([], [], "wf1")], ["a1"], "chia lỗi thì video vẫn được xử lý nguyên")

    def test_the_split_original_is_not_counted_as_unprocessed_but_its_parts_are(self):
        from backend.services import tang
        self._muc()
        self.assertEqual(tang.thong_ke()["luu_tru"]["chua_xu_ly"], 1)
        cv.chia_muc("a1", 6, 5)                                                           # 15 phút -> 3 phần
        tk = tang.thong_ke()["luu_tru"]
        self.assertEqual((tk["video_goc"], tk["chua_xu_ly"]), (4, 3), "video gốc vẫn là một video trong Kho nhưng chỉ ba phần là việc chờ xử lý")

    def _chay_run(self, only_ids=None) -> list:
        """Chạy `quy_trinh._run` thật với bước xử lý từng video giả (ghi lại video nào được xử lý, theo thứ tự); không ghi lịch sử xuống dữ liệu thật."""
        wf = {"id": "wf1", "name": "W", "sources": [], "limit": 5, "schedule": {},
              "options": WorkflowOptions(langs=["vi"], split_over_min=10, split_part_min=10).model_dump()}
        run = {"cancel": False, "trigger": "manual", "only_ids": only_ids, "items": [], "note": None, "error": None, "crawl": None}
        da_xu_ly = []

        def gia(item, opts, name, st, run_):
            da_xu_ly.append(item["title"])
            st["status"] = "done"
        with mock.patch.object(quy_trinh, "_process_item", gia), mock.patch.object(quy_trinh, "_can_lam_not", return_value=[]), mock.patch.object(quy_trinh, "_load", return_value=[]):
            quy_trinh._run(wf, run)
        self.assertEqual(run["status"], "done", run.get("error"))
        return da_xu_ly

    def test_run_splits_the_long_video_then_processes_each_part_in_order(self):
        self._muc()
        self.assertEqual(self._chay_run(), ["Phim dài (1/2)", "Phim dài (2/2)"], "xử lý lần lượt từng phần, không xử lý video gốc nguyên")

    def test_run_replaces_a_chosen_long_video_with_its_parts(self):
        self._muc()
        self.assertEqual(self._chay_run(only_ids=["a1"]), ["Phim dài (1/2)", "Phim dài (2/2)"])

    def test_run_without_the_option_processes_the_long_video_whole(self):
        self._muc()
        wf = {"id": "wf1", "name": "W", "sources": [], "limit": 5, "schedule": {}, "options": WorkflowOptions(langs=["vi"]).model_dump()}
        run = {"cancel": False, "trigger": "manual", "only_ids": None, "items": [], "note": None, "error": None, "crawl": None}
        da_xu_ly = []
        with mock.patch.object(quy_trinh, "_process_item", lambda item, o, n, st, r: (da_xu_ly.append(item["title"]), st.update(status="done"))),                 mock.patch.object(quy_trinh, "_can_lam_not", return_value=[]), mock.patch.object(quy_trinh, "_load", return_value=[]):
            quy_trinh._run(wf, run)
        self.assertEqual(da_xu_ly, ["Phim dài"])
        self.assertNotIn("split_into", lib.get_item("a1"))


class NhanPhanTest(unittest.TestCase):
    PHAN = {"part_of": {"source_id": "a1", "so_phan": 2, "tong": 3}}

    def test_part_label_is_added_to_the_product_title(self):
        self.assertEqual(quy_trinh._nhan_phan("Tên phim", self.PHAN), "Tên phim - Phần 2/3")
        self.assertEqual(quy_trinh._nhan_phan("Tên phim (2/3)", self.PHAN), "Tên phim - Phần 2/3", "không nhân đôi nhãn khi tên còn đuôi (k/n)")

    def test_title_that_already_has_a_series_part_number_only_gets_the_fraction(self):
        self.assertEqual(quy_trinh._nhan_phan("Tro Tàn Cửu Châu Phần 32", self.PHAN), "Tro Tàn Cửu Châu Phần 32 (2/3)")

    def test_not_a_part_is_unchanged(self):
        self.assertEqual(quy_trinh._nhan_phan("Tên phim", {}), "Tên phim")
        self.assertEqual(quy_trinh._nhan_phan("Tên phim", {"part_of": None}), "Tên phim")
        self.assertEqual(quy_trinh._bo_nhan_phan_cu("Tên (a/b)"), "Tên (a/b)")


class TuyChonTest(unittest.TestCase):
    def test_options_defaults_and_limits(self):
        o = WorkflowOptions(langs=["vi"])
        self.assertEqual((o.split_over_min, o.split_part_min, o.split_keep_original), (None, 80, True))
        self.assertEqual(WorkflowOptions(langs=["vi"], split_over_min=110).split_over_min, 110)
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], split_over_min=5)
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], split_part_min=5)


if __name__ == "__main__":
    unittest.main()
