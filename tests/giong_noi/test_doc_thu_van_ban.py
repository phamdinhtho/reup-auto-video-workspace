"""Nghe thử giọng đọc bằng văn bản người dùng dán vào (`POST /api/dub/sample`, `giong_noi/services/doc_thu.py`): làm sạch văn bản (bỏ số thứ tự dòng, mốc thời gian
.srt), đọc từng dòng bằng đường đọc của lồng tiếng rồi ghép có khoảng nghỉ, và các lỗi của route. Giọng đọc được thay bằng giọng giả; ffmpeg thật chỉ để giải mã."""

import asyncio
import io
from pathlib import Path
import unittest
from unittest import mock
import wave

from fastapi import HTTPException

from backend.giong_noi.models.long_tieng import DocThuVanBan
from backend.giong_noi.routes import long_tieng as route
from backend.giong_noi.services import doc_thu, long_tieng

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG

# Đúng dạng người dùng dán từ bảng phụ đề: số thứ tự dòng xen giữa các dòng lời thoại
BANG_PHU_DE = """1
Tôi tên là Trần Huân
2
Vào Vạn Thành đầu năm 2005
3
Lúc đó, tôi vẫn là một người đàn ông nghèo chỉ có 85 nhân dân tệ.
4
Và bây giờ tôi có giá trị hàng trăm triệu"""


class ChuanBiVanBanTest(unittest.TestCase):
    def test_pasted_subtitle_table_keeps_only_the_spoken_lines(self):
        dong, tong = doc_thu.chuan_bi_van_ban(BANG_PHU_DE)
        self.assertEqual(dong, ["Tôi tên là Trần Huân", "Vào Vạn Thành đầu năm 2005", "Lúc đó, tôi vẫn là một người đàn ông nghèo chỉ có 85 nhân dân tệ.",
                                "Và bây giờ tôi có giá trị hàng trăm triệu"])
        self.assertEqual(tong, 4)

    def test_srt_blocks_webvtt_and_music_marks_are_skipped(self):
        dong, _ = doc_thu.chuan_bi_van_ban("WEBVTT\n\n1\n00:00:01,000 --> 00:00:03,500\nXin chào\n\n2\n00:00:04.000 --> 00:00:06.000 align:start\n♪\n\n3\n0:01:02,5 --> 0:01:04,0\nTạm biệt")
        self.assertEqual(dong, ["Xin chào", "Tạm biệt"])

    def test_a_sentence_that_is_only_digits_inside_text_is_kept(self):
        """Chỉ dòng chỉ có MỘT số là số thứ tự; số nằm trong câu vẫn đọc."""
        dong, _ = doc_thu.chuan_bi_van_ban("12\nNăm 2005 tôi có 85 tệ\n2005")
        self.assertEqual(dong, ["Năm 2005 tôi có 85 tệ"])

    def test_blank_and_control_characters_are_cleaned(self):
        dong, _ = doc_thu.chuan_bi_van_ban("\n\n  Dòng\t một \x00 đây  \r\n\r\n   \nDòng hai\n")
        self.assertEqual(dong, ["Dòng một đây", "Dòng hai"])

    def test_empty_or_nothing_to_read(self):
        self.assertEqual(doc_thu.chuan_bi_van_ban(""), ([], 0))
        self.assertEqual(doc_thu.chuan_bi_van_ban("1\n2\n3\n♪\n…"), ([], 0))

    def test_stops_at_a_whole_line_when_the_text_is_too_long(self):
        van_ban = "\n".join(f"Đây là dòng lời thoại số {i:03d} dài vừa phải để thử" for i in range(100))
        dong, tong = doc_thu.chuan_bi_van_ban(van_ban)
        self.assertEqual(tong, 100)
        self.assertLessEqual(sum(len(d) for d in dong), doc_thu.TOI_DA_KY_TU)
        self.assertLessEqual(len(dong), doc_thu.TOI_DA_DONG)
        self.assertEqual(dong[0], "Đây là dòng lời thoại số 000 dài vừa phải để thử")
        self.assertTrue(all(d.endswith("để thử") for d in dong), "không bao giờ cắt giữa dòng")

    def test_a_very_long_line_is_split_so_each_piece_is_short_enough_for_vieneu(self):
        dong, tong = doc_thu.chuan_bi_van_ban(" ".join(["từ"] * 400))
        self.assertGreater(tong, 1)
        self.assertTrue(all(len(d) <= doc_thu.TOI_DA_MOT_DONG for d in dong))


def _tao_wav(duong_dan: Path, giay: float, toc: int = 24000) -> None:
    with wave.open(str(duong_dan), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(toc)
        w.writeframes(b"\x10\x10" * int(toc * giay))


def _tts_gia(giay: float = 0.5, loi=()):
    """Thay `long_tieng._tts_all`: mỗi dòng thành một file wav `giay` giây (như VieNeu), dòng có chỉ số trong `loi` thì None (đọc lỗi)."""
    async def gia(items, voice, job, on_progress, rate=0):
        gia.da_goi = (items, voice, rate)
        kq = []
        for i, (_, p) in enumerate(items):
            if i in loi:
                kq.append(None)
                continue
            w = Path(p).with_suffix(".wav")
            _tao_wav(w, giay)
            kq.append(str(w))
        return kq
    return gia


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DocThuTest(unittest.TestCase):
    def _doc(self, dong, **kw):
        gia = _tts_gia(**kw)
        with mock.patch.object(long_tieng, "_tts_all", gia):
            kq = asyncio.run(doc_thu.doc_thu(dong, "vi-VN-NamMinhNeural", 10))
        return kq, gia

    @staticmethod
    def _thoi_luong(wav_bytes: bytes) -> float:
        with wave.open(io.BytesIO(wav_bytes)) as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, long_tieng.SAMPLE_RATE)
            return w.getnframes() / w.getframerate()

    def test_lines_are_joined_with_a_short_pause_between_them(self):
        (wav, so_doc), gia = self._doc(["một", "hai", "ba"])
        self.assertEqual(so_doc, 3)
        self.assertAlmostEqual(self._thoi_luong(wav), 3 * 0.5 + 2 * doc_thu.NGHI_GIUA_DONG, delta=0.15)
        items, giong, toc_do = gia.da_goi
        self.assertEqual([t for t, _ in items], ["một", "hai", "ba"])
        self.assertEqual((giong, toc_do), ("vi-VN-NamMinhNeural", 10), "đọc đúng giọng và tốc độ được chọn, qua đúng đường đọc của lồng tiếng")

    def test_failed_lines_are_skipped_without_a_pause_for_them(self):
        (wav, so_doc), _ = self._doc(["một", "hai", "ba"], loi=(1,))
        self.assertEqual(so_doc, 2)
        self.assertAlmostEqual(self._thoi_luong(wav), 2 * 0.5 + doc_thu.NGHI_GIUA_DONG, delta=0.15)

    def test_nothing_read_is_an_error_with_a_readable_message(self):
        with mock.patch.object(long_tieng, "_tts_all", _tts_gia(loi=(0, 1))):
            with self.assertRaises(RuntimeError) as ctx:
                asyncio.run(doc_thu.doc_thu(["một", "hai"], "vi-VN-NamMinhNeural", 0))
        self.assertIn("Không đọc được dòng nào", str(ctx.exception))


GIONG = [{"ShortName": "vi-VN-HoaiMyNeural", "Locale": "vi-VN", "Gender": "Female"}, {"ShortName": "vi-VN-NamMinhNeural", "Locale": "vi-VN", "Gender": "Male"},
         {"ShortName": "en-US-GuyNeural", "Locale": "en-US", "Gender": "Male"}]


class RouteTest(unittest.TestCase):
    def setUp(self):
        async def danh_sach_giong():
            return GIONG
        for p in (mock.patch.object(route, "_yeu_cau_bien_tap", lambda: None), mock.patch.object(route, "_tts_installed", lambda: True),
                  mock.patch.object(route, "_list_voices", danh_sach_giong),
                  mock.patch("backend.giong_noi.services.giong_vieneu.san_sang", return_value=False)):       # máy có VieNeu hay không cũng chọn giọng edge-tts như nhau
            p.start()
            self.addCleanup(p.stop)

    def _goi(self, **kw):
        yeu_cau = DocThuVanBan(**{"lang": "vi", "gender": "Male", "text": BANG_PHU_DE, **kw})
        return asyncio.run(route.doc_thu_van_ban(yeu_cau))

    def test_reads_the_cleaned_lines_with_the_default_voice_of_the_gender(self):
        da_goi = {}

        async def gia(dong, giong, toc_do):
            da_goi.update(dong=dong, giong=giong, toc_do=toc_do)
            return b"RIFF....", len(dong)
        with mock.patch.object(doc_thu, "doc_thu", gia):
            res = self._goi(rate=-10)
        self.assertEqual(da_goi["giong"], "vi-VN-NamMinhNeural")
        self.assertEqual(da_goi["toc_do"], -10)
        self.assertEqual(len(da_goi["dong"]), 4, "số thứ tự dòng đã bị bỏ")
        self.assertEqual((res.media_type, res.headers["X-Doc-Dong"], res.headers["Cache-Control"]), ("audio/wav", "4/4", "no-store"))

    def test_a_chosen_voice_wins_and_a_cut_text_reports_how_many_lines_were_read(self):
        da_goi = {}

        async def gia(dong, giong, toc_do):
            da_goi["giong"] = giong
            return b"RIFF....", len(dong)
        van_ban = "\n".join(f"Đây là dòng lời thoại số {i:03d} dài vừa phải để thử" for i in range(100))
        with mock.patch.object(doc_thu, "doc_thu", gia):
            res = self._goi(voice="vi-VN-HoaiMyNeural", text=van_ban)
        self.assertEqual(da_goi["giong"], "vi-VN-HoaiMyNeural")
        doc, tong = res.headers["X-Doc-Dong"].split("/")
        self.assertEqual(tong, "100")
        self.assertLess(int(doc), 100)

    def test_rejects_bad_requests_with_a_clear_message(self):
        def loi(**kw):
            with self.assertRaises(HTTPException) as ctx:
                self._goi(**kw)
            return ctx.exception
        self.assertEqual(loi(text="1\n2\n♪").status_code, 400)                               # không có chữ nào để đọc
        self.assertEqual(loi(lang="xx").status_code, 400)                                    # ngôn ngữ lạ
        self.assertEqual(loi(voice="en-US-GuyNeural").status_code, 400)                      # giọng không thuộc ngôn ngữ đã chọn
        self.assertEqual(loi(voice="giong-tuy-y").status_code, 400)

    def test_a_voice_that_cannot_read_becomes_a_502_with_the_reason(self):
        async def hong(dong, giong, toc_do):
            raise RuntimeError("Không đọc được dòng nào (giọng edge-tts cần mạng, giọng VieNeu cần cấu hình).")
        with mock.patch.object(doc_thu, "doc_thu", hong):
            with self.assertRaises(HTTPException) as ctx:
                self._goi()
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("Không đọc được dòng nào", ctx.exception.detail)

    def test_request_text_is_bounded(self):
        with self.assertRaises(ValueError):
            DocThuVanBan(lang="vi", text="x" * 6001)
        with self.assertRaises(ValueError):
            DocThuVanBan(lang="vi", text="x", rate=51)


if __name__ == "__main__":
    unittest.main()
