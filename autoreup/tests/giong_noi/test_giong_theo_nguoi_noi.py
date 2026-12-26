"""Mỗi người nói một giọng: giới tính từng dòng lời gốc (`nhan_dien_gioi_tinh.f0_tung_dong/gan_nguoi_noi`), đọc theo nhóm giọng
(`long_tieng._tts_theo_giong`) và việc quy trình dùng chúng (`quy_trinh._cue_genders`)."""

import asyncio
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.giong_noi.services import long_tieng, nhan_dien_gioi_tinh as ngt
from backend.tu_dong_hoa.services import quy_trinh

FFMPEG = shutil.which("ffmpeg")


def f0(hz, frames=80):
    return {"f0": hz, "frames": frames}


def cues(n, dai=3.0):
    return [[i * 4.0, dai, f"d{i}"] for i in range(n)]


class GanNguoiNoi(unittest.TestCase):
    def test_nam_nu_xen_ke_duoc_tach(self):
        d = [f0(220), f0(225), f0(110), f0(105), f0(230), f0(100)]
        self.assertTrue(ngt.gan_nguoi_noi(d, cues(6))["split"])        # mỗi giới đủ SO_DONG_CHAC_TOI_THIEU dòng chắc
        d = [f0(220), f0(225), f0(110), f0(105), f0(230), f0(100), f0(228), f0(112)]
        r = ngt.gan_nguoi_noi(d, cues(8))
        self.assertTrue(r["split"])
        self.assertEqual(r["genders"], ["Female", "Female", "Male", "Male", "Female", "Male", "Female", "Male"])

    def test_vlog_mot_host_va_vai_dong_nguoi_khac_noi(self):
        # host nữ 220 Hz, hai dòng giọng nam rõ (105 Hz): đúng kiểu video đã đo, hai dòng đó phải đọc bằng giọng nam
        r = ngt.gan_nguoi_noi([f0(220)] * 10 + [f0(105)] + [f0(220)] * 10 + [f0(118)] + [f0(220)] * 5, cues(27))
        self.assertTrue(r["split"])
        self.assertEqual([i for i, g in enumerate(r["genders"]) if g == "Male"], [10, 21])

    def test_gioi_it_do_yeu_hoac_khong_co_thi_khong_tach(self):
        # dòng lẻ sát ngưỡng (150 Hz, chỉ cách 10 Hz) hoặc ít khung có thanh thì coi là đo sai
        r = ngt.gan_nguoi_noi([f0(220)] * 20 + [f0(150)] * 2, cues(22))
        self.assertFalse(r["split"])
        self.assertEqual(r["genders"], [None] * 22)
        self.assertFalse(ngt.gan_nguoi_noi([f0(220)] * 20 + [f0(105, frames=28)], cues(21))["split"])
        self.assertFalse(ngt.gan_nguoi_noi([f0(220)] * 10, cues(10))["split"])        # chỉ một giới
        self.assertFalse(ngt.gan_nguoi_noi([], [])["split"])

    def test_dong_khong_chac_theo_dong_truoc(self):
        d = [f0(220), f0(225), f0(230), f0(110), f0(105), f0(100), f0(None, 0), f0(165), f0(230, 5), f0(228)]
        r = ngt.gan_nguoi_noi(d, cues(10))
        self.assertTrue(r["split"])
        self.assertEqual(r["genders"][6:9], ["Male", "Male", "Male"])   # không đo được / sát ngưỡng / quá ít khung: giữ giới của dòng trước

    def test_dong_dau_khong_chac_theo_dong_sau(self):
        d = [f0(None, 0)] + [f0(220)] * 4 + [f0(105)] * 4
        r = ngt.gan_nguoi_noi(d, cues(9))
        self.assertEqual(r["genders"][0], "Female")

    def test_chong_lat_le_o_dong_ngan(self):
        d = [f0(220)] * 5 + [f0(150)] + [f0(220)] * 5 + [f0(105)] * 4        # dòng lẻ đo yếu (150 Hz) giữa hai dòng nữ
        cs = cues(len(d))
        cs[5][1] = 1.0                                                  # dòng lẻ ngắn
        r = ngt.gan_nguoi_noi(d, cs)
        self.assertTrue(r["split"])
        self.assertEqual(r["genders"][5], "Female")
        cs[5][1] = 3.0                                                  # dòng lẻ dài: có thể là người khác thật
        self.assertEqual(ngt.gan_nguoi_noi(d, cs)["genders"][5], "Male")

    def test_dong_ngan_nhung_do_ro_la_nguoi_khac_that(self):
        d = [f0(220)] * 5 + [f0(105)] + [f0(220)] * 5 + [f0(105)] * 4        # dòng ngắn 1 giây nhưng giọng nam rất rõ: giữ
        cs = cues(len(d))
        cs[5][1] = 1.0
        self.assertEqual(ngt.gan_nguoi_noi(d, cs)["genders"][5], "Male")


@unittest.skipUnless(FFMPEG, "máy không có ffmpeg")
class F0TungDong(unittest.TestCase):
    def test_do_cao_do_tung_dong_tu_file(self):
        """Ba đoạn giọng giả: nữ (220 Hz), nam (110 Hz), nữ: mỗi dòng ra đúng giới."""
        def giong(hz, giay=3.0):
            rng = np.random.default_rng(3)
            t = np.arange(int(ngt.TAN_SO * giay)) / ngt.TAN_SO
            x = sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, 12)) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
            return (0.2 * x / np.abs(x).max() + 0.01 * rng.standard_normal(t.size))
        pcm = np.concatenate([giong(220), giong(110), giong(220)])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.wav"
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(ngt.TAN_SO)
                w.writeframes((pcm * 32767).astype(np.int16).tobytes())
            cs = [[0.0, 3.0, "a"], [3.0, 3.0, "b"], [6.0, 3.0, "c"], [20.0, 3.0, "ngoài file"]]
            kq = ngt.f0_tung_dong(str(p), cs)
            self.assertAlmostEqual(kq[0]["f0"], 220, delta=10)
            self.assertAlmostEqual(kq[1]["f0"], 110, delta=6)
            self.assertAlmostEqual(kq[2]["f0"], 220, delta=10)
            self.assertIsNone(kq[3]["f0"])                              # dòng nằm ngoài âm thanh
            self.assertEqual([ngt.phan_loai(k["f0"])[0] for k in kq[:3]], ["Female", "Male", "Female"])

    def test_file_hong_thi_moi_dong_la_none(self):
        kq = ngt.f0_tung_dong("khong_co_file.wav", cues(3))
        self.assertEqual([k["f0"] for k in kq], [None] * 3)


class TtsTheoGiong(unittest.TestCase):
    def test_nhom_theo_giong_va_giu_thu_tu(self):
        goi = []

        async def gia(items, voice, job, on_progress, rate=0):
            goi.append((voice, [t for t, _ in items]))
            on_progress(1.0)
            return [f"{voice}:{t}" for t, _ in items]
        items = [(f"d{i}", Path(f"{i}.mp3")) for i in range(6)]
        voices = ["N", "M", "N", "N", "M", "N"]
        tien_do = []
        with mock.patch.object(long_tieng, "_tts_all", gia):
            out = asyncio.run(long_tieng._tts_theo_giong(items, voices, {}, tien_do.append, 0))
        self.assertEqual(out, ["N:d0", "M:d1", "N:d2", "N:d3", "M:d4", "N:d5"])
        self.assertEqual(sorted(g[0] for g in goi), ["M", "N"])
        self.assertAlmostEqual(tien_do[-1], 1.0)

    def test_mot_giong_thi_dung_tts_all(self):
        async def gia(items, voice, job, on_progress, rate=0):
            return [voice] * len(items)
        with mock.patch.object(long_tieng, "_tts_all", gia):
            self.assertEqual(asyncio.run(long_tieng._tts_theo_giong([("a", Path("a"))] * 2, ["V", "V"], {}, lambda f: None)), ["V", "V"])
            self.assertEqual(asyncio.run(long_tieng._tts_theo_giong([], [], {}, lambda f: None)), [])


class CueGendersTrongQuyTrinh(unittest.TestCase):
    ITEM = {"id": "a", "size": 123}

    def opts(self, **kw):
        return WorkflowOptions(langs=["vi"], **kw)

    def test_khong_bat_auto_gender_hoac_multi_voice_thi_bo_qua(self):
        cs = cues(8)
        with mock.patch.object(ngt, "f0_tung_dong") as do:
            self.assertEqual(quy_trinh._cue_genders(self.ITEM, "x.m4a", cs, self.opts(auto_gender=False)), (None, None))
            self.assertEqual(quy_trinh._cue_genders(self.ITEM, "x.m4a", cs, self.opts(auto_gender=True, multi_voice=False)), (None, None))
            do.assert_not_called()

    def test_tach_duoc_va_luu_dung_lai(self):
        cs = cues(8)
        d = [f0(220), f0(225), f0(110), f0(105), f0(230), f0(100), f0(228), f0(112)]
        luu = {}
        with mock.patch.object(ngt, "f0_tung_dong", return_value=d) as do, \
                mock.patch.object(quy_trinh.lib, "get_speakers", side_effect=lambda i, k: luu.get(k)), \
                mock.patch.object(quy_trinh.lib, "save_speakers", side_effect=lambda i, k, r: luu.setdefault(k, r)):
            g1, info1 = quy_trinh._cue_genders(self.ITEM, "x.m4a", cs, self.opts(auto_gender=True))
            g2, info2 = quy_trinh._cue_genders(self.ITEM, "x.m4a", cs, self.opts(auto_gender=True))
        self.assertEqual(g1, g2)
        self.assertEqual(g1[:3], ["Female", "Female", "Male"])
        self.assertTrue(info1["split"] and not info1["cached"] and info2["cached"])
        self.assertEqual(do.call_count, 1)                                       # lần sau dùng bản đã lưu

    def test_chi_mot_gioi_thi_khong_tach(self):
        cs = cues(8)
        with mock.patch.object(ngt, "f0_tung_dong", return_value=[f0(220)] * 8), \
                mock.patch.object(quy_trinh.lib, "get_speakers", return_value=None), \
                mock.patch.object(quy_trinh.lib, "save_speakers"):
            g, info = quy_trinh._cue_genders(self.ITEM, "x.m4a", cs, self.opts(auto_gender=True))
        self.assertIsNone(g)
        self.assertFalse(info["split"])

    def test_loi_do_am_thanh_khong_lam_hong_quy_trinh(self):
        with mock.patch.object(ngt, "f0_tung_dong", side_effect=RuntimeError("hỏng")), \
                mock.patch.object(quy_trinh.lib, "get_speakers", return_value=None), \
                mock.patch.object(quy_trinh.lib, "save_speakers"):
            g, info = quy_trinh._cue_genders(self.ITEM, "x.m4a", cues(8), self.opts(auto_gender=True))
        self.assertIsNone(g)
        self.assertFalse(info["split"])


from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase, ff


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DubTheoNguoiNoi(DubEnvCase):
    """Chạy thật tác vụ lồng tiếng (giọng đọc giả ghi lại giọng của từng dòng) với giới tính từng dòng."""

    def setUp(self):
        super().setUp()
        self.dong_giong: list = []

        async def voices():
            return [{"ShortName": "vi-VN-HoaiMyNeural", "Locale": "vi-VN", "Gender": "Female"},
                    {"ShortName": "vi-VN-NamMinhNeural", "Locale": "vi-VN", "Gender": "Male"}]

        async def tts(items, voice, job, on_progress, rate=0, nhan_dong=None):
            for text, path in items:
                self.dong_giong.append((text, voice))
                ff("-f", "lavfi", "-i", "sine=frequency=440:duration=1.0", "-ac", "1", "-ar", "24000", str(path))
            on_progress(1.0)
            return [str(p) for _, p in items]
        # Gỡ patch của test này TRƯỚC tearDown của lớp cha (nó gỡ bản giả của DubEnvCase): gỡ sai thứ tự sẽ để bản giả rò sang test khác
        self._patches_rieng = [mock.patch.object(long_tieng, "_list_voices", voices), mock.patch.object(long_tieng, "_tts_all", tts),
                               mock.patch.object(long_tieng.giong_vieneu, "san_sang", return_value=False)]
        for p in self._patches_rieng:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches_rieng):
            p.stop()
        super().tearDown()

    def chay(self, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[2.5, 2.0, "再见"], [0.0, 2.0, "你好"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=False, name="thu", duration=6, **kw)
        return self.wait_job(long_tieng.create_dub_job(req))

    def test_moi_dong_doc_bang_giong_dung_gioi(self):
        # cues đưa vào KHÔNG theo thứ tự thời gian: giới tính phải đi theo đúng dòng sau khi sắp xếp
        job = self.chay(gender="Female", cue_genders=["Male", "Female"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(dict(self.dong_giong), {"Xin chào 你好": "vi-VN-HoaiMyNeural", "Xin chào 再见": "vi-VN-NamMinhNeural"})

    def test_giong_theo_gioi_rieng_cua_nguoi_dung_duoc_uu_tien(self):
        job = self.chay(gender="Female", cue_genders=["Male", "Female"], voices_by={"Male": {"vi": "vi-VN-NamMinhNeural"}, "Female": None})
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(dict(self.dong_giong)["Xin chào 再见"], "vi-VN-NamMinhNeural")

    def test_khong_co_gioi_tinh_tung_dong_thi_mot_giong(self):
        job = self.chay(gender="Male")
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual({v for _, v in self.dong_giong}, {"vi-VN-NamMinhNeural"})

    def test_ban_tieng_da_luu_chi_dung_lai_khi_cung_cach_chia_giong(self):
        self.assertEqual(self.chay(gender="Female", cue_genders=["Male", "Female"])["status"], "done")
        so_lan = len(self.dong_giong)
        self.assertEqual(self.chay(gender="Female", cue_genders=["Male", "Female"])["status"], "done")
        self.assertEqual(len(self.dong_giong), so_lan, "cùng cách chia giọng thì không đọc lại")
        self.assertEqual(self.chay(gender="Female")["status"], "done")
        self.assertGreater(len(self.dong_giong), so_lan, "đổi sang một giọng thì phải đọc lại")


if __name__ == "__main__":
    unittest.main()
