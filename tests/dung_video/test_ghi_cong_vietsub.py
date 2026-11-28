"""Ghi công người thuyết minh ("Phim được thuyết minh bởi <tên>", trường `sub_credit`): `dot_phu_de.tim_cho_ghi_cong` tìm khoảng trống KHÔNG Ở ĐẦU video, và tác vụ lồng tiếng
chèn câu đó thành một dòng riêng SAU KHI DỊCH để giọng đọc luôn (14/11/2026; trước đó nó là chữ «Phim được vietsub bởi» chỉ hiện ở ĐẦU phụ đề, không được đọc).

Phần chạy thật dùng môi trường lồng tiếng chung (ffmpeg thật, giọng đọc và dịch giả), không đụng dữ liệu thật."""

from pathlib import Path
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.dung_video.services import quy_trinh_chuan
from backend.giong_noi.services import long_tieng
from backend.kho_video.services import kho
from backend.phu_de.services import dot_phu_de

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

TEN = "Thơ Phạm Review"
DONG = f"Phim được thuyết minh bởi {TEN}"
NHAC = "(âm nhạc)"


def noi_duoc(t: str) -> bool:
    return t != NHAC


class TimChoGhiCongTest(unittest.TestCase):
    def tim(self, cues, texts=None, tong=600.0, ten=TEN):
        return dot_phu_de.tim_cho_ghi_cong(cues, texts if texts is not None else ["x"] * len(cues), tong, ten, noi_duoc)

    def test_sentence_and_empty_name(self):
        self.assertEqual(dot_phu_de.dong_ghi_cong(f"  Thơ   Phạm \n Review "), DONG)
        self.assertEqual(dot_phu_de.dong_ghi_cong("   "), "")
        self.assertIsNone(self.tim([[100.0, 2.0]], ten=""))
        self.assertIsNone(self.tim([[100.0, 2.0]], ten="   "))

    def test_never_in_the_opening_of_the_video(self):
        vi_tri, bd, dai = self.tim([[10.0, 3.0], [100.0, 3.0]])                     # khoảng trống rộng ngay từ giây 15, nhưng 60 giây đầu bị bỏ
        self.assertGreaterEqual(bd, 60.0)
        self.assertEqual(vi_tri, 1, "đứng sau dòng ở giây 10, trước dòng ở giây 100")
        self.assertGreaterEqual(dai, dot_phu_de.GHI_CONG_TOI_THIEU_GIAY)

    def test_an_empty_video_start_is_not_used_either(self):
        vi_tri, bd, _ = self.tim([[200.0, 2.0]], tong=300.0)                           # 10% của 300 giây = 30 giây đầu bị bỏ
        self.assertGreaterEqual(bd, 30.0)
        self.assertEqual(vi_tri, 0)

    def test_the_credit_never_overlaps_a_spoken_line_or_its_overflow(self):
        cues = [[55.0, 20.0], [120.0, 5.0]]                                           # dòng đầu bắt đầu trong khoảng đầu video và đọc tràn tới giây 87
        vi_tri, bd, dai = self.tim(cues)
        self.assertGreaterEqual(bd, 55.0 + 20.0 * dot_phu_de.DOC_TRAN_TOI_DA)
        self.assertLessEqual(bd + dai, 120.0 - dot_phu_de.GHI_CONG_LE_GIAY)
        self.assertEqual(vi_tri, 1)

    def test_a_music_line_does_not_block_the_gap(self):
        cues = [[65.0, 30.0], [300.0, 2.0]]                                           # dòng ở giây 65 cách mốc 60 giây có 5 giây: không đủ chỗ cho câu ghi công
        vi_tri, bd, _ = self.tim(cues, [NHAC, "xin chào"])
        self.assertAlmostEqual(bd, 60.0 + dot_phu_de.GHI_CONG_LE_GIAY)
        self.assertEqual(vi_tri, 0, "dòng nhạc không phải lời thoại nên không chiếm chỗ")
        self.assertGreater(self.tim(cues, ["xin", "chào"])[1], 65.0 + 30.0 * dot_phu_de.DOC_TRAN_TOI_DA, "nhưng lời thoại thật ở giây 65 thì chiếm tới hết phần tràn")

    def test_continuous_dialogue_has_no_room(self):
        cues = [[float(t), 2.5] for t in range(0, 200, 3)]
        self.assertIsNone(self.tim(cues, tong=200.0))

    def test_room_after_the_last_line_can_be_used(self):
        cues = [[float(t), 2.5] for t in range(0, 200, 3)]
        vi_tri, bd, dai = self.tim(cues, tong=300.0)
        self.assertEqual(vi_tri, len(cues))
        self.assertLessEqual(bd + dai, 300.0)

    def test_a_video_too_short_gets_no_credit(self):
        self.assertIsNone(self.tim([[3.0, 1.5]], tong=6.0))

    def test_unsorted_or_mismatched_input_is_safe(self):
        self.assertIsNone(dot_phu_de.tim_cho_ghi_cong([[1.0, 1.0]], [], 100.0, TEN))
        self.assertIsNone(self.tim([[1.0, 1.0]], tong=0.0))


class MoiMuoiLamPhutTest(unittest.TestCase):
    """Mỗi 15 phút đọc một lần (28/11/2026, người dùng: "cần 15 phút chọn đoạn trống đọc 1 lần")."""
    def test_cach_nhau_it_nhat_15_phut(self):
        cues = [[float(t), 2.0] for t in range(30, 2400, 120)]          # 40 phút, mỗi 2 phút một câu ngắn: khoảng trống ở khắp nơi
        cac = dot_phu_de.tim_cac_cho_ghi_cong(cues, ["x"] * len(cues), 2400.0, TEN, noi_duoc)
        self.assertEqual(len(cac), 3, cac)                               # ~1 phút, ~16 phút, ~31 phút
        self.assertGreaterEqual(cac[0][1], 60.0, "không ở đầu video")
        for (k0, b0, _), (k1, b1, _) in zip(cac, cac[1:]):
            self.assertGreaterEqual(b1 - b0, dot_phu_de.GHI_CONG_MOI_GIAY)
            self.assertLess(b1 - b0, dot_phu_de.GHI_CONG_MOI_GIAY + 130, "đọc ở khoảng trống ĐẦU TIÊN sau mốc 15 phút")
            self.assertGreater(k1, k0)
        self.assertEqual(cac[0], dot_phu_de.tim_cho_ghi_cong(cues, ["x"] * len(cues), 2400.0, TEN, noi_duoc), "lần đầu giữ đúng như trước")

    def test_video_ngan_hon_15_phut_doc_mot_lan(self):
        cues = [[float(t), 2.0] for t in range(30, 600, 60)]
        self.assertEqual(len(dot_phu_de.tim_cac_cho_ghi_cong(cues, ["x"] * len(cues), 600.0, TEN, noi_duoc)), 1)

    def test_khong_co_cho_thi_rong(self):
        cues = [[float(t), 2.5] for t in range(0, 40, 3)]
        self.assertEqual(dot_phu_de.tim_cac_cho_ghi_cong(cues, ["x"] * len(cues), 40.0, TEN, noi_duoc), [])


class TuyChonTest(unittest.TestCase):
    def test_name_is_cleaned_and_limited(self):
        self.assertEqual(WorkflowOptions(langs=["vi"], sub_credit=f"  Thơ   Phạm \n Review ").sub_credit, "Thơ Phạm Review")
        self.assertIsNone(WorkflowOptions(langs=["vi"], sub_credit="   ").sub_credit)
        self.assertIsNone(WorkflowOptions(langs=["vi"]).sub_credit)
        self.assertNotIn("<", WorkflowOptions(langs=["vi"], sub_credit="A<b>B").sub_credit)          # chữ này được đọc, vẽ lên hình và ghi vào .srt
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], sub_credit="x" * 61)

    def test_signature_of_old_workflows_is_unchanged_and_changes_with_the_credit(self):
        item = {"id": "a1", "size": 1}
        goc = {"mode": "dub", "langs": ["vi"], "render": True, "save_product": True}
        s0 = quy_trinh_chuan.signatures(item, goc)["render"]
        self.assertEqual(quy_trinh_chuan.signatures(item, {**goc, "sub_credit": None})["render"], s0, "quy trình cũ không được thành STALE")
        self.assertEqual(quy_trinh_chuan.signatures(item, {**goc, "sub_credit": ""})["render"], s0)
        self.assertNotEqual(quy_trinh_chuan.signatures(item, {**goc, "sub_credit": TEN})["render"], s0, "đổi tên người thuyết minh thì phải dựng lại")


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class GhiCongTrongTacVuTest(DubEnvCase):
    def _chay(self, cues, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=kw.pop("langs", ["vi"]), keep_original=False,
                     render=False, name="thu", duration=kw.pop("duration", 210), **kw)
        job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        return job

    @staticmethod
    def _srt(job, lang) -> str:
        return Path(job["files"][f"srt-{lang}"][0]).read_text(encoding="utf-8")

    CUES = [[3.0, 1.5, "你好"], [200.0, 1.0, "再见"]]

    def test_vietnamese_gets_the_spoken_credit_in_a_gap_and_other_languages_do_not(self):
        job = self._chay(self.CUES, langs=["vi", "en"], sub_credit=TEN)
        vi, en = self._srt(job, "vi"), self._srt(job, "en")
        self.assertIn(DONG, vi)
        self.assertLess(vi.index("Xin chào 你好"), vi.index(DONG), "không ở đầu: đứng SAU lời thoại đầu tiên")
        self.assertLess(vi.index(DONG), vi.index("Xin chào 再见"), "và trước lời thoại ở giây 200")
        self.assertNotIn(DONG, en, "ghi công chỉ ở tiếng Việt")
        self.assertEqual(vi.count("-->"), 3)                                         # 2 dòng thoại + 1 dòng ghi công
        self.assertNotIn("vietsub", vi)

    def test_the_credit_is_one_of_the_lines_the_voice_reads(self):
        doc: list = []
        goc = long_tieng._tts_all                                                    # giọng giả do môi trường dựng

        async def do_tieng(items, *a, **k):
            doc.extend(t for t, _ in items)
            return await goc(items, *a, **k)
        with mock.patch.object(long_tieng, "_tts_all", do_tieng):
            self._chay(self.CUES, sub_credit=TEN)
        self.assertEqual(doc.count(DONG), 1, doc)
        self.assertEqual(len(doc), 3, "hai dòng thoại và câu ghi công đều được đưa vào bước đọc giọng")

    def test_the_saved_translation_does_not_contain_the_credit(self):
        job = self._chay(self.CUES, sub_credit=TEN)
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=self.CUES, src_lang="zh", langs=["vi"])
        khoa = long_tieng._translation_key([c[2] for c in self.CUES], "vi", req.genre, req.style_note)
        luu = kho.get_translation("a1", "vi", khoa, len(self.CUES))
        self.assertIsNotNone(luu, "bản dịch vẫn lưu theo đúng danh sách lời gốc")
        self.assertNotIn(DONG, luu)
        self.assertEqual(len(luu), 2)

    def test_video_dai_doc_moi_15_phut_va_ban_dich_luu_khong_co_dong_nao(self):
        cues = [[3.0, 1.5, "你好"], [1000.0, 1.0, "再见"], [1950.0, 1.0, "好的"]]
        job = self._chay(cues, duration=2100, sub_credit=TEN)
        vi = self._srt(job, "vi")
        self.assertEqual(vi.count(DONG), 3, vi)                                       # ~1 phút, ~16 phút, ~31 phút
        self.assertEqual(vi.count("-->"), 6)
        khoa = long_tieng._translation_key([c[2] for c in cues], "vi", DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, langs=["vi"]).genre,
                                           DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, langs=["vi"]).style_note)
        luu = kho.get_translation("a1", "vi", khoa, len(cues))
        self.assertIsNotNone(luu)
        self.assertNotIn(DONG, luu)

    def test_dense_dialogue_skips_the_credit_with_a_warning(self):
        cues = [[float(t), 2.5, "你好"] for t in range(0, 40, 3)]
        job = self._chay(cues, duration=40, sub_credit=TEN)
        self.assertNotIn(DONG, self._srt(job, "vi"))
        canh_bao = (job.get("result") or {}).get("warnings") or []
        self.assertTrue(any("khoảng trống" in w for w in canh_bao), canh_bao)

    def test_without_the_credit_the_srt_is_exactly_as_before(self):
        job = self._chay(self.CUES)
        vi = self._srt(job, "vi")
        self.assertNotIn("thuyết minh", vi)
        self.assertEqual(vi.count("-->"), 2)


if __name__ == "__main__":
    unittest.main()
