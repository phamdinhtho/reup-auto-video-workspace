"""Dịch theo ngân sách thời lượng và co giãn thời gian giọng đọc: chọn dòng quá dài, rút gọn bằng AI, đọc lại, bộ lọc rubberband."""

import array
import os
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng
from backend.ai.services import dich, chatgpt_web

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase, ff


class TempoFilterTest(unittest.TestCase):
    def test_rubberband_when_available_else_atempo(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"rubberband", "atempo"}), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_STRETCH", None)
            self.assertEqual(long_tieng._tempo_filter(1.5), "rubberband=tempo=1.500:formant=preserved")
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"atempo"}):
            self.assertEqual(long_tieng._tempo_filter(1.5), "atempo=1.500")

    def test_env_switch_forces_atempo(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"rubberband", "atempo"}), mock.patch.dict(os.environ, {"DUB_STRETCH": "atempo"}):
            self.assertEqual(long_tieng._tempo_filter(1.25), "atempo=1.250")


class CandidatesTest(unittest.TestCase):
    CUES = [[0.0, 2.0, "a"], [2.5, 2.0, "b"], [5.0, 2.0, "c"], [7.0, 2.0, "d"]]

    def test_only_lines_needing_much_more_than_the_slot_are_picked_worst_first(self):
        texts = ["x" * 40, "y" * 40, "z" * 40, "w" * 40]
        # giới hạn từng dòng: 2,5 | 2,5 | 2,0 (còn 2 giây đến dòng sau) | 2,0 (dòng cuối, hết video)
        durs = [2.6, 5.0, 6.0, None]          # dòng 0 chỉ vượt chút (<1,3), dòng 1 gấp 2 lần, dòng 2 gấp 3 lần, dòng 3 không có tiếng
        out = long_tieng._fit_candidates(self.CUES, texts, durs, 9.0)
        self.assertEqual([i for i, _ in out], [2, 1])                   # dòng quá nhất (gấp 3 lần khoảng) đứng trước
        by = dict(out)
        self.assertEqual(by[1], int(40 * 2.5 * long_tieng.FIT_TARGET / 5.0))
        self.assertLess(by[1], 40)

    def test_budget_never_below_six_chars_and_capped_in_number(self):
        n = long_tieng.FIT_MAX_LINES + 20                       # nhiều dòng hơn trần
        cues = [[float(i) * 3, 1.0, "t"] for i in range(n)]
        texts = ["một câu khá dài để đọc" for _ in cues]
        durs = [9.0] * n
        out = long_tieng._fit_candidates(cues, texts, durs, n * 3 + 10.0)
        self.assertEqual(len(out), long_tieng.FIT_MAX_LINES)
        self.assertTrue(all(b >= 6 for _, b in out))

    def test_cap_covers_a_long_video_not_just_the_60_worst_lines(self):
        """Người dùng: giọng lúc nhanh lúc chậm. Trần cũ 60 dòng bỏ sót phần lớn dòng bị nén của video dài; 100 dòng quá dài đều phải được xét."""
        n = 100
        cues = [[float(i) * 3, 1.0, "t"] for i in range(n)]
        texts = ["một câu khá dài để đọc" for _ in cues]
        out = long_tieng._fit_candidates(cues, texts, [9.0] * n, n * 3 + 10.0)
        self.assertEqual(len(out), n)
        self.assertGreaterEqual(long_tieng.FIT_MAX_LINES, 100)

    def test_short_text_with_no_room_to_shorten_is_skipped(self):
        self.assertEqual(long_tieng._fit_candidates([[0.0, 1.0, "a"]], ["ok"], [9.0], 5.0), [])


class FitToSlotsTest(unittest.TestCase):
    def setUp(self):
        self.cues = [[0.0, 2.0, "a"], [3.0, 2.0, "b"]]
        self.lengths = {"p0": 6.0, "p1": 1.0, "n0": 2.0}

        def fake_decode(path, tempo=None):
            return [0] * int(self.lengths[path] * long_tieng.SAMPLE_RATE)
        self._p = mock.patch.object(long_tieng, "_decode_pcm", fake_decode)
        self._p.start()

    def tearDown(self):
        self._p.stop()

    def test_shortened_line_replaces_text_and_audio_when_really_shorter(self):
        texts, paths = ["một câu rất rất dài cần rút gọn", "ok"], ["p0", "p1"]
        asked = []
        n = long_tieng._fit_to_slots(self.cues, texts, paths, 8.0, lambda items: asked.append(items) or ["ngắn hơn"], lambda pairs: ["n0"])
        self.assertEqual(n, 1)
        self.assertEqual((texts, paths), (["ngắn hơn", "ok"], ["n0", "p1"]))
        self.assertEqual(asked[0][0]["max_chars"], int(len("một câu rất rất dài cần rút gọn") * 3.0 * long_tieng.FIT_TARGET / 6.0))

    def test_reread_that_is_not_shorter_is_discarded(self):
        self.lengths["n0"] = 6.5
        texts, paths = ["một câu rất rất dài cần rút gọn", "ok"], ["p0", "p1"]
        n = long_tieng._fit_to_slots(self.cues, texts, paths, 8.0, lambda items: ["ngắn hơn"], lambda pairs: ["n0"])
        self.assertEqual((n, texts[0], paths[0]), (0, "một câu rất rất dài cần rút gọn", "p0"))

    def test_nothing_to_do_never_calls_the_ai(self):
        self.lengths["p0"] = 2.0
        shorten = mock.Mock()
        self.assertEqual(long_tieng._fit_to_slots(self.cues, ["a b c d", "ok"], ["p0", "p1"], 8.0, shorten, mock.Mock()), 0)
        shorten.assert_not_called()

    def test_unchanged_answer_skips_the_reread(self):
        redo = mock.Mock()
        texts = ["một câu rất rất dài cần rút gọn", "ok"]
        self.assertEqual(long_tieng._fit_to_slots(self.cues, texts, ["p0", "p1"], 8.0, lambda items: [texts[0]], redo), 0)
        redo.assert_not_called()


class XepGiongTest(unittest.TestCase):
    """Xếp giọng theo lịch giãn (17/11/2026, người dùng: "bỏ lúc nhanh lúc chậm"): cụm thoại dày đọc CHUNG một tốc độ ≤ TOC_DO_TOI_DA, giọng trễ sau
    lời gốc tối đa TRE_TOI_DA rồi bắt kịp ở khoảng lặng, không bao giờ đọc chồng; chỉ khi cụm quá dày mới nén riêng dòng tới 1,8 lần như cũ."""

    def _xep(self, cues, durs, total, env=None):
        with mock.patch.dict(os.environ, env or {}, clear=False):
            if not env:
                os.environ.pop("DUB_TOC_DO_SAN", None)
            return long_tieng._xep_giong(cues, durs, total)

    def _khong_chong(self, durs, dat):
        truoc = None
        for i, d in enumerate(dat):
            if not d:
                continue
            if truoc is not None:
                self.assertGreaterEqual(d[0] + 1e-3, truoc + long_tieng.KHE_GIONG, f"dòng {i} đọc chồng lên dòng trước")
            truoc = d[0] + durs[i] / d[1]

    def test_dong_vua_khoang_doc_dung_moc_dung_toc_do_tu_nhien(self):
        cues = [[0.0, 2.0, "a"], [3.0, 2.0, "b"], [6.0, 1.0, "c"]]
        self.assertEqual(self._xep(cues, [1.5, 2.0, 0.8], 10.0), [(0.0, 1.0), (3.0, 1.0), (6.0, 1.0)])

    def test_cum_day_doc_chung_mot_toc_do_va_tre_khong_qua_muc_cho_phep(self):
        cues = [[i * 1.6, 1.5, "x"] for i in range(6)] + [[20.0, 1.5, "y"]]
        durs = [2.0] * 6 + [1.4]
        dat = self._xep(cues, durs, 30.0)
        toc = {d[1] for d in dat[:6]}
        self.assertEqual(len(toc), 1, f"cả cụm phải đọc một tốc độ, được {toc}")
        self.assertGreater(toc.pop(), 1.0)
        self.assertLessEqual(max(d[1] for d in dat), long_tieng.TOC_DO_TOI_DA)
        self.assertLessEqual(max(d[0] - c[0] for d, c in zip(dat, cues)), long_tieng.TRE_TOI_DA + 0.01)
        self.assertEqual(dat[6], (20.0, 1.0), "sau khoảng lặng dài giọng vào lại đúng mốc, đọc tốc độ tự nhiên")
        self._khong_chong(durs, dat)

    def test_dong_dai_mot_minh_tran_sang_khoang_lang_khong_bi_tang_toc(self):
        """Cách cũ: dòng 1 giây đọc mất 2,5 giây bị nén 1,56 lần (chỉ được tràn 1,6 lần khoảng của nó) giữa hai dòng đọc tốc độ tự nhiên."""
        cues = [[0.0, 1.0, "a"], [2.0, 1.0, "b"], [8.0, 1.0, "c"]]
        dat = self._xep(cues, [0.8, 2.5, 0.8], 12.0)
        self.assertEqual([d[1] for d in dat], [1.0, 1.0, 1.0])
        self.assertEqual(dat[1][0], 2.0)

    def test_dong_dai_bat_dau_som_vao_khoang_lang_phia_truoc(self):
        cues = [[0.0, 1.0, "a"], [4.0, 1.0, "b"], [5.2, 1.0, "c"]]
        dat = self._xep(cues, [0.8, 1.5, 0.8], 10.0)
        self.assertLess(dat[1][0], 4.0, "dòng b dài hơn chỗ trống tới dòng c nên được bắt đầu sớm hơn mốc")
        self.assertGreaterEqual(dat[1][0], 4.0 - long_tieng.SOM_TOI_DA - 1e-9)
        self.assertEqual(dat[2], (5.2, 1.0), "nhờ bắt đầu sớm, dòng c vẫn vào đúng mốc")

    def test_khong_bao_gio_doc_chong_ke_ca_hai_dong_cung_moc(self):
        cues = [[0.0, 1.0, "a"], [0.0, 1.0, "b"], [0.5, 1.0, "c"], [9.0, 0.5, "d"]]
        durs = [1.0, 1.0, 1.0, 0.5]
        self._khong_chong(durs, self._xep(cues, durs, 12.0))

    def test_cum_qua_day_moi_nen_rieng_toi_da_1_8(self):
        cues = [[float(i), 1.0, "x"] for i in range(20)] + [[60.0, 1.0, "y"]]
        durs = [4.0] * 20 + [1.0]
        dat = self._xep(cues, durs, 80.0)
        self.assertTrue(all(d[1] <= long_tieng.TOC_DO_CUNG for d in dat))
        self.assertTrue(any(d[1] > long_tieng.TOC_DO_TOI_DA for d in dat), "đọc 4 giây trong khoảng 1 giây: phải nén riêng")
        self.assertEqual(dat[20], (60.0, 1.0))
        self._khong_chong(durs, dat)

    def test_cum_cuoi_xong_truoc_het_video_bang_mot_toc_do_chung(self):
        cues = [[0.0, 1.0, "a"], [1.2, 1.0, "b"], [2.4, 1.0, "c"]]
        durs = [1.5, 1.5, 1.5]
        dat = self._xep(cues, durs, 4.6)
        self.assertLessEqual(dat[2][0] + durs[2] / dat[2][1], 4.6 + 1e-3)
        self.assertEqual(len({d[1] for d in dat}), 1, "không để riêng dòng cuối bị nén")
        self._khong_chong(durs, dat)

    def test_muc_san_toc_do_ap_cho_moi_dong(self):
        dat = self._xep([[0.0, 2.0, "a"], [5.0, 2.0, "b"]], [1.0, 1.0], 10.0, {"DUB_TOC_DO_SAN": "1.1"})
        self.assertEqual([d[1] for d in dat], [1.1, 1.1])

    def test_dong_khong_co_tieng_bo_qua(self):
        self.assertEqual(self._xep([[0.0, 1.0, "a"], [2.0, 1.0, "b"]], [None, 0.5], 5.0), [None, (2.0, 1.0)])
        self.assertEqual(self._xep([[0.0, 1.0, "a"]], [None], 5.0), [None])


class GhepGiongTest(unittest.TestCase):
    """`_compose_track`: dùng lịch của `_xep_giong`, cân âm lượng từng dòng, ghi thống kê và mốc thật của giọng."""
    SR = long_tieng.SAMPLE_RATE
    CUES = [[0.0, 1.0, "a"], [1.2, 1.0, "b"], [2.4, 1.0, "c"], [10.0, 1.0, "d"]]
    DUR = {"a": 2.2, "b": 2.2, "c": 2.2, "d": 0.5}                   # a, b, c đọc tự nhiên thì c trễ 2,24 giây (quá TRE_TOI_DA)
    MUC = {"a": 3000, "b": 3000, "c": 6000, "d": 3000}        # c to hơn 6 dB: phải được hạ về như các dòng khác

    def _fake(self, calls):
        def fake(path, tempo=None):
            calls.append((path, tempo))
            pcm = array.array("h", [self.MUC[path]] * int(self.SR * self.DUR[path]))
            return pcm[: int(len(pcm) / tempo)] if tempo else pcm
        return fake

    def _chay(self, **kw):
        calls, tk, lich = [], {}, []
        with mock.patch.object(long_tieng, "_decode_pcm", side_effect=self._fake(calls)), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_TOC_DO_SAN", None)
            out = long_tieng._compose_track(self.CUES, ["a", "b", "c", "d"], 12.0, thong_ke=tk, lich=lich, **kw)
        return out, calls, tk, lich

    def test_thong_ke_va_lich_theo_cho_giong_that_su_nam(self):
        out, calls, tk, lich = self._chay()
        self.assertEqual(tk["so_dong"], 4)
        self.assertEqual(tk["tang_toc"], 3, "a, b, c là một cụm dày: đọc chung một tốc độ nhanh hơn tự nhiên")
        self.assertEqual(tk["nhanh"], 0, "không dòng nào phải nén quá TOC_DO_TOI_DA")
        self.assertLessEqual(tk["toi_da"], long_tieng.TOC_DO_TOI_DA)
        self.assertAlmostEqual(tk["tre_toi_da"], long_tieng.TRE_TOI_DA, delta=0.01, msg="dùng hết độ trễ cho phép trước khi đọc nhanh hơn")
        self.assertEqual(lich[3], [10.0, 10.5])
        for i in range(3):
            self.assertGreaterEqual(lich[i + 1][0] + 1e-3, lich[i][1] + long_tieng.KHE_GIONG)
            self.assertNotEqual(int(out[int(lich[i][0] * self.SR) + 10]), 0, "có tiếng đúng ở chỗ lịch ghi")
        self.assertEqual([t for p, t in calls if p == "d"], [None], "dòng d đọc tốc độ tự nhiên: chỉ giải mã một lần")

    def test_dong_to_hon_han_duoc_ha_ve_ngang_cac_dong_khac(self):
        out, _, _, lich = self._chay()
        muc = [abs(int(out[int(g[0] * self.SR) + 100])) for g in lich]
        self.assertTrue(all(abs(m - 3000) <= 15 for m in muc), muc)          # hệ số làm tròn 0,1 dB: sai tối đa ~0,6%

    def test_tat_can_bang_thi_giu_do_to_tu_nhien(self):
        with mock.patch.object(long_tieng, "CAN_BANG_GIONG", False):
            out, _, _, lich = self._chay()
        self.assertEqual(int(out[int(lich[2][0] * self.SR) + 100]), 6000)

    def test_ban_khong_numpy_ra_ket_qua_giong_ban_numpy(self):
        import numpy as np  # noqa: F401
        for env in ({}, {"DUB_TOC_DO_SAN": "1.1"}):
            calls, l1, l2 = [], [], []
            with mock.patch.object(long_tieng, "_decode_pcm", side_effect=self._fake(calls)), mock.patch.dict(os.environ, env, clear=False):
                if not env:
                    os.environ.pop("DUB_TOC_DO_SAN", None)
                fast = long_tieng._compose_track(self.CUES, ["a", "b", "c", "d"], 12.0, lich=l1, nhan_dong=["vui", None, "thi_tham", None])
                slow = long_tieng._compose_track_py(self.CUES, ["a", "b", "c", "d"], 12.0, lich=l2, nhan_dong=["vui", None, "thi_tham", None])
            self.assertEqual(list(fast), list(slow), env)
            self.assertEqual(l1, l2)


class CanBangAmLuongTest(unittest.TestCase):
    """`_he_so_can_bang`: các dòng to đều nhau, giữ phần to nhỏ CỐ Ý của nhãn cảm xúc, không làm vỡ tiếng."""

    @staticmethod
    def _pcm(bien_do, giay=1.0):
        return array.array("h", [bien_do, -bien_do] * int(long_tieng.SAMPLE_RATE * giay / 2))

    @staticmethod
    def _db(he_so):
        import math
        return round(20 * math.log10(he_so), 1)

    def test_dong_to_bi_ha_dong_nho_duoc_nang_ve_trung_vi(self):
        he_so = long_tieng._he_so_can_bang([self._pcm(4000), self._pcm(4000), self._pcm(8000), self._pcm(2000)])
        self.assertEqual([self._db(h) for h in he_so], [0.0, 0.0, -6.0, 6.0])

    def test_nhan_cam_xuc_giu_nguyen_phan_to_nho_co_y(self):
        from backend.giong_noi.services import cam_xuc
        nho = int(round(4000 * 10 ** (cam_xuc.thong_so("thi_tham")[2] / 20)))     # dòng thì thầm đã nhỏ hơn đúng mức nhãn đặt ra
        he_so = long_tieng._he_so_can_bang([self._pcm(4000), self._pcm(4000), self._pcm(nho)], [None, None, "thi_tham"])
        self.assertEqual([self._db(h) for h in he_so], [0.0, 0.0, 0.0])

    def test_khong_tang_qua_tran_dinh(self):
        """Dòng có đỉnh cao mà mức nói thấp: chỉ được tăng tới khi đỉnh chạm DINH_DONG."""
        nhon = array.array("h", [26000] + [800, -800] * 12000)
        he_so = long_tieng._he_so_can_bang([self._pcm(4000), self._pcm(4000), nhon])
        self.assertGreater(he_so[2], 1.0)
        self.assertLessEqual(26000 * he_so[2], long_tieng.DINH_DONG * 32768 * 1.006)

    def test_toi_da_8_db_va_mot_dong_hay_dong_im_lang_thi_khong_doi(self):
        he_so = long_tieng._he_so_can_bang([self._pcm(4000), self._pcm(4000), self._pcm(30000)])
        self.assertEqual(self._db(he_so[2]), -long_tieng.CAN_BANG_TOI_DA)
        self.assertEqual(long_tieng._he_so_can_bang([self._pcm(4000)]), [1.0])
        self.assertEqual(long_tieng._he_so_can_bang([None, self._pcm(0), self._pcm(4000)]), [1.0, 1.0, 1.0])

    def test_muc_noi_bo_qua_cho_ngat_hoi(self):
        """Câu ngắn và câu dài có cùng độ to khi nói phải đo ra cùng mức dù câu dài có chỗ lặng ở giữa."""
        ngan = self._pcm(4000, 0.5)
        dai = array.array("h", list(self._pcm(4000, 1.0)) + [0] * long_tieng.SAMPLE_RATE + list(self._pcm(4000, 1.0)))
        self.assertAlmostEqual(long_tieng._muc_dong(ngan)[0], long_tieng._muc_dong(dai)[0], places=3)


class MocPhuDeTest(unittest.TestCase):
    def test_khong_co_lich_thi_giu_moc_loi_goc(self):
        cues = [[0.0, 1.0, "a"], [2.0, 1.5, "b"]]
        self.assertEqual(long_tieng._moc_phu_de(cues, None), [(0.0, 1.0), (2.0, 3.5)])

    def test_phu_de_theo_giong_tre_va_khong_de_dong_sau(self):
        cues = [[0.0, 2.0, "a"], [1.5, 1.0, "b"], [6.0, 1.0, "c"], [6.5, 1.0, "d"]]
        lich = [[0.0, 2.4], [2.52, 3.8], None, [6.6, 7.0]]
        moc = long_tieng._moc_phu_de(cues, lich)
        self.assertEqual(moc[0], (0.0, 2.4), "giọng đọc quá khoảng lời gốc: phụ đề theo giọng")
        self.assertEqual(moc[1], (2.52, 3.8), "giọng trễ: phụ đề hiện cùng lúc giọng đọc")
        self.assertEqual(moc[2], (6.0, 6.56), "dòng không có tiếng giữ mốc lời gốc, không đè dòng sau")
        self.assertEqual(moc[3], (6.6, 7.5), "giọng xong sớm: phụ đề vẫn hiện tới hết khoảng lời gốc")


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class HaTiengGocTheoLichTest(unittest.TestCase):
    """`_mix_bed` với `vung_giong`: tiếng gốc hạ đúng chỗ có giọng, GIỮ hạ qua chỗ ngắt câu ngắn (cách cũ phồng lên ở mỗi chỗ ngắt), lên lại ở khoảng lặng dài."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        long_tieng._write_wav(self.d / "giong.wav", array.array("h", bytes(12 * long_tieng.SAMPLE_RATE * 2)))     # giọng câm: chỉ đo tiếng gốc
        ff("-f", "lavfi", "-i", "sine=frequency=300:sample_rate=44100:duration=12", "-ac", "2", str(self.d / "goc.wav"))

    def _muc(self, wav, tu, den):
        import math
        import subprocess
        raw = subprocess.run([long_tieng.FFMPEG, "-v", "error", "-ss", str(tu), "-t", str(den - tu), "-i", str(wav), "-f", "s16le", "-ac", "1", "-"],
                             capture_output=True).stdout
        x = array.array("h")
        x.frombytes(raw[: len(raw) // 2 * 2])
        return 10 * math.log10(sum(v * v for v in x) / len(x) + 1e-9)

    def test_ha_dung_lich_giu_qua_cho_ngat_ngan_va_len_lai_o_khoang_lang_dai(self):
        out = self.d / "mix.wav"
        long_tieng._mix_bed(self.d / "giong.wav", out, 12.0, self.d / "goc.wav", None, 0.5, 0.0, True, vung_giong=[(1.0, 3.0), (3.8, 5.5)])
        ha, ngat, lang = self._muc(out, 1.5, 2.5), self._muc(out, 3.2, 3.6), self._muc(out, 8.0, 10.0)
        self.assertAlmostEqual(lang - ha, long_tieng.HA_NEN_DB, delta=1.0)
        self.assertAlmostEqual(ngat, ha, delta=1.0, msg="chỗ ngắt 0,8 giây giữa hai câu: tiếng gốc vẫn hạ")
        self.assertFalse((self.d / "mix.nen.wav").exists(), "file đường âm lượng tạm phải được xoá")

    def test_khong_co_lich_thi_van_ha_bang_sidechaincompress_nhu_cu(self):
        out = self.d / "mix.wav"
        long_tieng._mix_bed(self.d / "giong.wav", out, 12.0, self.d / "goc.wav", None, 0.5, 0.0, True)
        self.assertTrue(out.is_file())


class KhoaBoNhoTheoTuyChonTest(unittest.TestCase):
    """Đổi `DUB_CAM_XUC_CUONG_DO` hay `DUB_TOC_DO_SAN` thì bộ nhớ đệm phải không khớp (14/11/2026): trước đó video đã đọc rồi dùng lại bản cũ nên thử tuỳ chọn mới không thấy gì đổi,
    mà kiểm giọng lại tốn cả lần lồng tiếng. Khoá của mọi thứ đã lưu với giá trị MẶC ĐỊNH thì không đổi."""

    def _voice_key(self):
        return long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None)

    def test_khoa_dong_mac_dinh_giu_nguyen_nhu_truoc_khi_co_cuong_do(self):
        import hashlib
        import json
        cu = hashlib.sha1(json.dumps([1, "v", 0, "x"], ensure_ascii=False).encode("utf-8")).hexdigest()
        cu_vui = hashlib.sha1(json.dumps([1, "v", 0, "x", "vui"], ensure_ascii=False).encode("utf-8")).hexdigest()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_CAM_XUC_CUONG_DO", None)
            self.assertEqual(long_tieng._khoa_dong("v", 0, "x"), cu)
            self.assertEqual(long_tieng._khoa_dong("v", 0, "x", "vui"), cu_vui, "cường độ mặc định không vào khoá: dòng đã đọc kiểu cũ vẫn dùng lại")

    def test_doi_cuong_do_cam_xuc_thi_dong_co_nhan_phai_doc_lai_con_dong_binh_thuong_thi_khong(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_CAM_XUC_CUONG_DO", None)
            vui_1, thuong_1 = long_tieng._khoa_dong("v", 0, "x", "vui"), long_tieng._khoa_dong("v", 0, "x", "binh_thuong")
        with mock.patch.dict(os.environ, {"DUB_CAM_XUC_CUONG_DO": "1.5"}):
            vui_15, thuong_15 = long_tieng._khoa_dong("v", 0, "x", "vui"), long_tieng._khoa_dong("v", 0, "x", None)
        with mock.patch.dict(os.environ, {"DUB_CAM_XUC_CUONG_DO": "2"}):
            vui_2 = long_tieng._khoa_dong("v", 0, "x", "vui")
        self.assertNotEqual(vui_1, vui_15)
        self.assertNotEqual(vui_15, vui_2)
        self.assertEqual(thuong_1, thuong_15, "dòng bình thường không có thay đổi cảm xúc nên không phụ thuộc cường độ")

    def test_khoa_ban_tieng_doi_theo_muc_san_toc_do_va_giu_nguyen_khi_mac_dinh(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_TOC_DO_SAN", None)
            mac_dinh, parts_mac_dinh = self._voice_key(), long_tieng._voice_parts(["a"], "v", 0, 6.0, 0.0, True, None)
        with mock.patch.dict(os.environ, {"DUB_TOC_DO_SAN": "1"}):
            self.assertEqual(self._voice_key(), mac_dinh, "đặt đúng giá trị mặc định thì khoá không đổi")
        with mock.patch.dict(os.environ, {"DUB_TOC_DO_SAN": "1.1"}):
            self.assertNotEqual(self._voice_key(), mac_dinh)
            parts_san = long_tieng._voice_parts(["a"], "v", 0, 6.0, 0.0, True, None)
        self.assertIsNone(parts_mac_dinh["tốc độ sàn"])
        self.assertEqual(parts_san["tốc độ sàn"], 1.1, "lần đọc lại sau đó nói rõ vì tốc độ sàn khác")


class ShortenTextsTest(unittest.TestCase):
    def test_uses_the_active_ai_with_the_shorten_instruction_and_keeps_longer_answers_out(self):
        seen = {}

        def fake_chatgpt(items, target, genre=None, note=None, system=None):
            seen.update(items=items, system=system)
            return [{"text": "gọn"}, {"text": "dài hơn bản gốc rất nhiều"}, {"text": "  "}]
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(dich, "_translate_chatgpt", fake_chatgpt):
            out = dich.shorten_texts([{"text": "một dòng rất dài", "max_chars": 8}, {"text": "ngắn", "max_chars": 3}, {"text": "trống", "max_chars": 3}], "vi")
        self.assertEqual(out, ["gọn", "ngắn", "trống"])                  # dài hơn hoặc rỗng thì giữ bản gốc
        self.assertIn("max_chars", seen["system"])
        self.assertEqual(seen["items"][0], {"text": "một dòng rất dài", "max_chars": 8})

    def test_only_chatgpt_is_used_never_the_other_translators(self):
        # Quy ước dự án (09/11/2026): AI viết/dịch văn bản là ChatGPT. Có API key cũng không rơi sang đó.
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False), \
                mock.patch.object(dich, "_ai_config", return_value={"model": "m", "base": "b", "key": "k"}), \
                mock.patch.object(dich, "_translate_ai") as api:
            with self.assertRaises(RuntimeError) as cm:
                dich.shorten_texts([{"text": "a", "max_chars": 3}], "vi")
        self.assertIn("ChatGPT", str(cm.exception))
        api.assert_not_called()


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DubFitEndToEndTest(DubEnvCase):
    """Chạy thật: giọng giả dài 0,45 giây mỗi ký tự, nên dòng dịch dài vượt khoảng 2 giây và phải được rút gọn."""

    def setUp(self):
        super().setUp()
        self.shorten_calls: list = []

        async def tts(items, voice, job, on_progress, rate=0, nhan_dong=None):
            self.tts_calls.append(len(items))
            out = []
            for text, path in items:
                ff("-f", "lavfi", "-i", f"sine=frequency=440:duration={max(0.3, 0.45 * len(text)):.2f}", "-ac", "1", "-ar", "24000", str(path))
                out.append(str(path))
            on_progress(1.0)
            return out
        self._more = [mock.patch.object(long_tieng, "_tts_all", tts), mock.patch.object(chatgpt_web, "van_ban_san_sang", lambda: True)]
        for p in self._more:
            p.start()

    def tearDown(self):
        for p in reversed(self._more):
            p.stop()
        super().tearDown()

    def _run(self):
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=False, name="thu", duration=6)
        return self.wait_job(long_tieng.create_dub_job(req))

    def shorten(self, items, gcode):
        self.shorten_calls.append(items)
        return ["Chào" for _ in items]

    def test_long_lines_are_shortened_reread_cached_and_reused(self):
        with mock.patch.object(long_tieng, "shorten_texts", self.shorten):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(len(self.shorten_calls), 1)
        self.assertEqual([i["text"] for i in self.shorten_calls[0]], ["Xin chào 你好", "Xin chào 再见"])
        self.assertEqual(self.tts_calls, [2, 2])                                   # đọc cả hai dòng, rồi đọc lại hai dòng đã rút gọn
        self.assertTrue(any("rút gọn 2 dòng" in w for w in job["result"]["warnings"]))
        self.assertIn("Chào", (self.root / "Bilibili/K/v.tr.json").read_text(encoding="utf-8"))
        # Chạy lại: lấy bản dịch đã rút gọn và bản tiếng đã lưu, không rút gọn hay đọc lại
        with mock.patch.object(long_tieng, "shorten_texts", self.shorten):
            again = self._run()
        self.assertEqual(again["status"], "done", again.get("error"))
        self.assertEqual(len(self.shorten_calls), 1)
        self.assertEqual(self.tts_calls, [2, 2])

    def test_ai_failure_keeps_the_original_lines_and_warns(self):
        def boom(items, gcode):
            raise RuntimeError("hết lượt AI")
        with mock.patch.object(long_tieng, "shorten_texts", boom):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(any("không rút gọn được" in w and "hết lượt AI" in w for w in job["result"]["warnings"]))
        self.assertEqual(self.tts_calls, [2])

    def test_without_chatgpt_the_fit_step_is_skipped_silently(self):
        shorten = mock.Mock()
        with mock.patch.object(long_tieng, "shorten_texts", shorten), mock.patch.object(chatgpt_web, "van_ban_san_sang", lambda: False):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        shorten.assert_not_called()

    def test_fit_can_be_switched_off(self):
        shorten = mock.Mock()
        with mock.patch.object(long_tieng, "shorten_texts", shorten), mock.patch.object(long_tieng, "FIT_ENABLED", False):
            self.assertEqual(self._run()["status"], "done")
        shorten.assert_not_called()


if __name__ == "__main__":
    unittest.main()
