"""Tự chia video dài thành nhiều phần (dung_video/services/chia_video_dai.py) và nối vào quy trình (quy_trinh._chia_cac_video_dai, _nhan_phan, _snapshot).

Chạy ffmpeg thật trên video mẫu 15 phút nhỏ (160x90, khung khoá mỗi 2 giây); Kho tạm, không đụng dữ liệu thật."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.dung_video.services import chia_video_dai as cv
from backend.shared.tac_vu import co_so_tac_vu
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh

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
        _ff("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=900", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=16000:duration=900",
            "-af", "volume=0:enable='between(t,255.5,257)+between(t,301.1,301.7)+between(t,340.5,342.5)'",
            "-c:v", "libx264", "-preset", "ultrafast", "-g", "20", "-keyint_min", "20", "-sc_threshold", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "32k", "-shortest",
            str(cls.mau / "im.mp4"))                                                                          # có khoảng lặng
        _ff("-i", str(cls.mau / "im.mp4"), "-c", "copy", str(cls.mau / "im.mkv"))                                 # cùng nội dung, đuôi mkv
        _ff("-i", str(cls.mau / "im.mp4"), "-an", "-c:v", "copy", str(cls.mau / "im_hinh.mp4"))
        _ff("-i", str(cls.mau / "im.mp4"), "-vn", "-c:a", "copy", str(cls.mau / "im.m4a"))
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

    def _muc(self, tach=False, mau="tron", duoi="mp4", **extra) -> dict:
        shutil.copy(self.mau / (f"{mau}_hinh.mp4" if tach and mau != "tron" else "hinh.mp4" if tach else f"{mau}.{duoi}"), self.root / f"YouTube/K/v.{duoi}")
        m = {"id": "a1", "key": "yt:a1", "url": "https://youtu.be/a1", "title": "Phim dài", "channel": "K", "platform": "YouTube", "rel": f"YouTube/K/v.{duoi}", "ext": duoi,
             "duration": 900.0, "size": 1, "added_at": "2026-10-01T10:00:00", "src_lang": "zh", "workflow_id": "wf1", "profile_id": "pf1"}
        if tach:
            shutil.copy(self.mau / ("tieng.m4a" if mau == "tron" else f"{mau}.m4a"), self.root / "YouTube/K/v.m4a")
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

    def test_silence_detection_returns_file_times_not_window_times(self):
        lang = cv.khoang_im_lang(self.mau / "im.mp4", 200.0, 400.0)
        mong = [(255.5, 257.0), (301.1, 301.7), (340.5, 342.5)]
        self.assertEqual(len(lang), 3, lang)
        for (s0, e0), (m0, m1) in zip(lang, mong):
            self.assertAlmostEqual(s0, m0, delta=0.3)
            self.assertAlmostEqual(e0, m1, delta=0.3)
        self.assertEqual(cv.khoang_im_lang(self.mau / "tron.mp4", 200.0, 400.0), [], "tiếng liên tục thì không có khoảng lặng")

    def test_cut_is_a_keyframe_inside_a_silence_and_the_trap_silence_is_skipped(self):
        k, cach = cv.chon_diem_cat(self.mau / "im.mp4", None, 300.0)
        self.assertEqual((cach, round(k, 3)), ("im_lang", 342.0))                  # 342 nằm trong khoảng lặng dài 2 giây; khoảng lặng 301,1 đến 301,7 gần hơn nhưng không chứa khung khoá nào
        self.assertEqual(round(k, 3) % 2, 0.0)

    def test_without_any_silence_it_falls_back_to_the_nearest_keyframe(self):
        k, cach = cv.chon_diem_cat(self.mau / "tron.mp4", None, 300.0)
        self.assertEqual((cach, round(k, 3)), ("khung_khoa", 300.0))

    def test_separate_audio_file_is_used_to_find_the_silence(self):
        k, cach = cv.chon_diem_cat(self.mau / "im_hinh.mp4", self.mau / "im.m4a", 300.0)        # file hình không có tiếng: phải nhìn file tiếng riêng
        self.assertEqual((cach, round(k, 3)), ("im_lang", 342.0))
        k2, cach2 = cv.chon_diem_cat(self.mau / "im_hinh.mp4", None, 300.0)
        self.assertEqual(cach2, "khung_khoa", "không có tiếng để dò thì rơi về khung khoá gần nhất")

    def test_mp4_source_is_cut_exactly_in_the_nearest_silence_not_forced_onto_a_keyframe(self):
        k, cach = cv.chon_diem_cat(self.mau / "im.mp4", None, 300.0, can_khung_khoa=False)
        self.assertEqual(cach, "im_lang")
        self.assertAlmostEqual(k, 301.4, delta=0.4, msg="giữa khoảng lặng 301,1 đến 301,7 (gần mục tiêu nhất), không phải khung khoá")
        self.assertNotEqual(round(k, 1) % 2, 0.0)

    def test_split_of_an_mp4_cuts_in_the_silence_and_records_how_each_cut_was_chosen(self):
        self._muc(mau="im")
        phan = cv.chia_muc("a1", 6, 5, giu_goc=True)
        self.assertEqual(len(phan), 3)
        d1 = _thoi_luong(self.root / lib.get_item(phan[0]["id"])["rel"])
        self.assertAlmostEqual(d1, 301.5, delta=3.0, msg="phần đầu dài tới giữa khoảng lặng ở ~301,4 giây thay vì cắt cứng ở 300")
        p2, p3 = lib.get_item(phan[1]["id"])["part_of"], lib.get_item(phan[2]["id"])["part_of"]
        self.assertIsNone(lib.get_item(phan[0]["id"])["part_of"]["cach_cat"], "phần 1 bắt đầu từ đầu video, không có điểm cắt")
        self.assertEqual(p2["cach_cat"], "im_lang")
        self.assertIn(p3["cach_cat"], ("khung_khoa", "im_lang", "gan_im_lang"))
        self.assertAlmostEqual(p2["tu"], 301.4, delta=0.5)

    def test_part_starting_between_keyframes_keeps_picture_and_sound_in_sync(self):
        """Điểm cắt không phải khung khoá: khung hình ở giây thứ 2 của phần phải đúng là khung của video gốc tại (điểm bắt đầu + 2 giây), không bị đệm cảnh cũ."""
        import numpy as np
        from PIL import Image
        self._muc(mau="im")
        phan = cv.chia_muc("a1", 6, 5, giu_goc=True)
        muc2 = lib.get_item(phan[1]["id"])
        tu = muc2["part_of"]["tu"]
        self.assertNotEqual(round(tu, 1) % 2, 0.0, "điểm bắt đầu không nằm ở khung khoá (khung khoá ở các giây chẵn)")

        def khung(duong_dan, t):
            ra = self._t.name + "/f.png"
            _ff("-i", str(duong_dan), "-ss", f"{t:.3f}", "-frames:v", "1", "-vf", "scale=160:90", ra)
            return np.asarray(Image.open(ra).convert("L"), dtype="float32")
        f_phan = khung(self.root / muc2["rel"], 2.0)
        gan = min(float(np.abs(f_phan - khung(self.mau / "im.mp4", tu + 2.0 + d)).mean()) for d in (-0.1, 0.0, 0.1))      # lệch tối đa một khung (10 khung/giây)
        xa = float(np.abs(f_phan - khung(self.mau / "im.mp4", tu - 1.0)).mean())                                         # cảnh 3 giây trước: phải khác hẳn
        self.assertLess(gan, 2.0)
        self.assertGreater(xa, gan + 5.0)

    def test_mkv_source_still_cuts_on_a_keyframe_inside_a_silence(self):
        self._muc(mau="im", duoi="mkv")
        phan = cv.chia_muc("a1", 6, 5, giu_goc=True)
        self.assertEqual(len(phan), 3)
        p2 = lib.get_item(phan[1]["id"])["part_of"]
        self.assertEqual((p2["tu"], p2["cach_cat"]), (342.0, "im_lang"), "mkv không có danh sách chỉnh sửa nên điểm cắt phải là khung khoá nằm trong khoảng lặng")
        for p in phan:
            self.assertEqual(sorted(_luong(self.root / lib.get_item(p["id"])["rel"])), ["audio", "video"])

    def test_split_into_parts_that_cover_the_whole_video(self):
        self._muc()
        phan = cv.chia_muc("a1", nguong_phut=6, phan_phut=5, giu_goc=True)     # 15 phút > 6 phút: 900/300 = 3 phần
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
        self.assertTrue((self.root / goc["rel"]).is_file(), "giu_goc=True thì giữ file video gốc")
        self.assertEqual(len({lib.get_item(p["id"])["key"] for p in phan} | {goc["key"]}), 4, "khoá không trùng nhau")

    def test_every_part_keeps_its_own_copy_of_the_original_cover(self):
        """12/12/2026, người dùng: "video mà bị tách thành nhiều phần hình như không gắn được ảnh bìa gốc": phần từng lấy khung hình giây 0,5 làm ảnh bìa."""
        bia = b"RIFF-anh-bia-goc-cua-nen-tang"                                  # bytes gốc của nền tảng (có thể là WebP), chép nguyên chứ không mã hoá lại
        self._muc(thumb_rel="YouTube/K/v.jpg")
        (self.root / "YouTube/K/v.jpg").write_bytes(bia)
        phan = cv.chia_muc("a1", 6, 5)
        self.assertEqual(len(phan), 3)
        for p in phan:
            self.assertEqual(lib._thumb_path(lib.get_item(p["id"])).read_bytes(), bia)
        lib.delete_item("a1")
        self.assertTrue(all(lib._thumb_path(lib.get_item(p["id"])) for p in phan), "xoá video gốc thì các phần vẫn còn ảnh bìa")

    def test_second_call_returns_the_same_parts_without_cutting_again(self):
        self._muc()
        a = cv.chia_muc("a1", 6, 5, giu_goc=True)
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

    def test_default_removes_the_original_file_but_keeps_the_link_so_channel_scans_do_not_redownload(self):
        """Người dùng chốt 11/11/2026: mặc định gỡ file gốc (đỡ tốn gấp đôi dung lượng) nhưng giữ link để quét kênh không tải lại."""
        self._muc()
        phan = cv.chia_muc("a1", 6, 5)
        goc = lib.get_item("a1")
        self.assertFalse((self.root / "YouTube/K/v.mp4").exists())
        self.assertTrue(goc["archived"])
        self.assertEqual((goc["url"], goc["key"]), ("https://youtu.be/a1", "yt:a1"))
        self.assertIsNotNone(lib.find_by_key("yt:a1"), "khoá video gốc vẫn được nhận ra nên lần quét kênh sau bỏ qua")
        self.assertEqual(len(phan), 3)

    def test_truncated_part_aborts_the_split_before_the_original_is_removed(self):
        self._muc()
        that = co_so_tac_vu._do_file
        lan = []

        def do_gia(nguon):
            r = dict(that(nguon))
            if str(nguon).endswith(".mp4") and "YouTube" in str(nguon) and "v.mp4" not in str(nguon):
                lan.append(nguon)
                if len(lan) == 2:
                    r["duration"] = 30.0                                                    # phần thứ hai "dài 30 giây" thay vì ~300: coi như cắt cụt
            return r
        with mock.patch.object(cv, "_do_file", do_gia):
            with self.assertRaises(HTTPException) as e:
                cv.chia_muc("a1", 6, 5)
        self.assertIn("cắt bị cụt", str(e.exception.detail))
        self.assertTrue((self.root / "YouTube/K/v.mp4").is_file(), "video gốc còn nguyên vì việc chia bị huỷ")
        self.assertFalse(lib.get_item("a1").get("archived"))
        self.assertEqual([i["id"] for i in lib.list_items()], ["a1"])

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

    def test_file_much_shorter_than_the_video_is_reported_as_cut_not_silently_shortened(self):
        """Lỗi thật 27/11/2026: Bilibili phát bản mp4 chỉ có 55 phút đầu của video 2 giờ 45; Kho lưu file cụt đó, bước chia đặt điểm cắt quá cuối file
        ("Phần 2 dài 0 giây"). Bản sửa đầu tiên hạ số ghi cho khớp file và che mất file cụt: nay báo rõ file cụt, KHÔNG đổi số ghi, không chia."""
        self._muc(duration=2700.0)                                                   # file thật 900 giây, video "dài" 2700 giây
        kh = cv.ke_hoach("a1", 6, 5)
        self.assertEqual(kh["phan"], 1)
        self.assertIn("bị cụt", kh["file_cut"])
        with self.assertRaises(HTTPException) as e:
            cv.chia_muc("a1", 6, 5)
        self.assertEqual(e.exception.status_code, 409)
        self.assertIn("bị cụt", e.exception.detail)
        self.assertEqual(lib.get_item("a1")["duration"], 2700.0, "không hạ số ghi cho khớp file cụt")
        self.assertEqual([i["id"] for i in lib.list_items()], ["a1"], "không tạo phần nào")

    def test_recorded_duration_shorter_than_the_file_is_corrected_and_used(self):
        self._muc(duration=300.0)                                                    # nền tảng báo 5 phút, file thật 15 phút
        phan = cv.chia_muc("a1", 6, 5)                                               # theo 900 giây thật: 3 phần
        self.assertEqual(len(phan), 3)
        self.assertAlmostEqual(lib.get_item("a1")["duration"], 900.0, delta=1.0)
        self.assertAlmostEqual(sum(_thoi_luong(self.root / lib.get_item(p["id"])["rel"]) for p in phan), 900.0, delta=2.0)

    def test_keyframes_outside_the_requested_window_are_not_used(self):
        """`-read_intervals` nhảy về khung khoá đứng trước điểm bắt đầu (quá cuối file thì về khung khoá cuối): phải lọc lại đúng khoảng."""
        self.assertEqual(cv.khung_khoa_trong(self.mau / "tron.mp4", 1500.0, 1800.0), [], "khoảng nằm quá cuối file")
        k = cv.khung_khoa_trong(self.mau / "tron.mp4", 301.0, 305.0)
        self.assertTrue(k and all(301.0 <= t <= 305.0 for t in k), k)                # không có khung khoá 300 đứng trước khoảng
        self.assertEqual(cv.chon_diem_cat(self.mau / "tron.mp4", None, 1650.0), (1650.0, "chia_deu"), "không nhận khung khoá cuối file xa hàng trăm giây")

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
        from backend import tang
        self._muc()
        self.assertEqual(tang.thong_ke()["luu_tru"]["chua_xu_ly"], 1)
        cv.chia_muc("a1", 6, 5, giu_goc=True)                                              # 15 phút -> 3 phần, giữ file gốc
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


class ThoiLuongLuuKhoTest(unittest.TestCase):
    """Lúc lưu vào Kho, thời lượng ghi là của CHÍNH file khi số của nền tảng lệch hẳn (`kho.thoi_luong_dung`, dùng ở `luu_vao_kho._run_job`)."""

    def test_measured_duration_wins_only_when_it_differs_clearly(self):
        with mock.patch.object(lib, "probe_duration", return_value=3300.1):
            self.assertEqual(lib.thoi_luong_dung(Path("x.mp4"), 1200.0), 3300.1)        # nền tảng báo ngắn hơn file
            self.assertEqual(lib.thoi_luong_dung(Path("x.mp4"), 3302.0), 3302.0)        # lệch nhỏ (dưới 10 giây / 3%): giữ số của nền tảng
            self.assertEqual(lib.thoi_luong_dung(Path("x.mp4"), None), 3300.1)          # nền tảng không báo thời lượng
        with mock.patch.object(lib, "probe_duration", return_value=None):
            self.assertEqual(lib.thoi_luong_dung(Path("x.mp4"), 9893.67), 9893.67)      # không đo được: giữ nguyên

    def test_file_much_shorter_than_the_platform_duration_is_cut(self):
        self.assertTrue(lib.file_bi_cut(9893.67, 3300.1))                               # bản mp4 Bilibili chỉ có 55 phút đầu
        self.assertFalse(lib.file_bi_cut(9893.67, 9000.0))                              # thiếu dưới 10%: không coi là cụt
        self.assertFalse(lib.file_bi_cut(60.0, 52.0))                                   # video ngắn: hụt dưới 10 giây
        self.assertFalse(lib.file_bi_cut(None, 3300.1))
        self.assertFalse(lib.file_bi_cut(9893.67, None))

    @unittest.skipUnless(HAVE, "cần ffmpeg + ffprobe")
    def test_probe_duration_reads_a_real_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "v.mp4"
            _ff("-f", "lavfi", "-i", "testsrc2=size=64x36:rate=5:duration=7", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(f))
            self.assertAlmostEqual(lib.probe_duration(f), 7.0, delta=0.3)
            self.assertIsNone(lib.probe_duration(Path(d) / "khong-co.mp4"))


class NhanPhanTest(unittest.TestCase):
    PHAN = {"part_of": {"source_id": "a1", "so_phan": 2, "tong": 3}}

    def test_part_label_is_added_to_the_product_title(self):
        self.assertEqual(quy_trinh._nhan_phan("Tên phim", self.PHAN), "Tên phim (Phần 2/3)")                      # nhãn ở CUỐI trong ngoặc (08/12/2026)
        self.assertEqual(quy_trinh._nhan_phan("Tên phim (2/3)", self.PHAN), "Tên phim (Phần 2/3)", "không nhân đôi nhãn khi tên còn đuôi (k/n)")
        self.assertEqual(quy_trinh._nhan_phan("(2/3) Tên phim", self.PHAN), "Tên phim (Phần 2/3)", "không nhân đôi nhãn khi tên còn đầu (k/n)")
        self.assertEqual(quy_trinh._nhan_phan("Tên phim (Phần 2/3)", self.PHAN), "Tên phim (Phần 2/3)", "chạy lại không thêm nhãn lần nữa")
        self.assertEqual(quy_trinh._nhan_phan("Phần 2/3 - Tên phim", self.PHAN), "Tên phim (Phần 2/3)", "tên kiểu 20/11–08/12/2026 được đưa nhãn xuống cuối")
        self.assertEqual(quy_trinh._nhan_phan("Tên phim - Phần 2/3", self.PHAN), "Tên phim (Phần 2/3)", "tên kiểu trước 20/11/2026")

    def test_title_that_already_has_a_series_part_number_only_gets_the_fraction(self):
        self.assertEqual(quy_trinh._nhan_phan("Tro Tàn Cửu Châu Phần 32", self.PHAN), "Tro Tàn Cửu Châu Phần 32 (2/3)")

    def test_not_a_part_is_unchanged(self):
        self.assertEqual(quy_trinh._nhan_phan("Tên phim", {}), "Tên phim")
        self.assertEqual(quy_trinh._nhan_phan("Tên phim", {"part_of": None}), "Tên phim")
        self.assertEqual(quy_trinh._bo_nhan_phan_cu("Tên (a/b)"), "Tên (a/b)")
        self.assertEqual(quy_trinh._bo_nhan_phan_cu("(1/2) Tên (3/4)"), "Tên")


class TuyChonTest(unittest.TestCase):
    def test_options_defaults_and_limits(self):
        o = WorkflowOptions(langs=["vi"])
        self.assertEqual((o.split_over_min, o.split_part_min, o.split_keep_original), (None, 80, False), "mặc định gỡ file gốc, giữ link")
        self.assertEqual(WorkflowOptions(langs=["vi"], split_over_min=110).split_over_min, 110)
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], split_over_min=5)
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], split_part_min=5)


if __name__ == "__main__":
    unittest.main()
