"""Dò vị trí phụ đề gốc chạy SONG SONG với dịch và đọc giọng (14/12/2026, `long_tieng._DoViTriPhuDe`): trước đó `quy_trinh._build_request` quét cả video xong
(3,5 đến 8 phút với phim ~3 giờ) mới bắt đầu dịch, trong khi chỉ bước dựng video ở cuối mới cần kết quả."""

import threading
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.dung_video.models.tu_dong_chinh_sua import CoverSubs
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

CUES = [[0.5, 1.5, "你好"], [2.5, 1.5, "再见"]]
CUA_SO = [[0.0, 5.0, 0.8, 0.92, 0.1, 0.9]]


class JobPhuTest(unittest.TestCase):
    def test_huy_theo_tac_vu_chinh_ma_khong_ghi_de_tien_trinh(self):
        cha = {"status": "running", "proc": "chinh"}
        phu = long_tieng._JobPhu(cha)
        phu["proc"] = "phu"
        self.assertEqual((cha["proc"], phu.get("proc"), phu.get("cancel")), ("chinh", "phu", False))
        for doi in ({"cancel": True}, {"status": "error"}, {"status": "paused"}):
            self.assertTrue(long_tieng._JobPhu({"status": "running", **doi}).get("cancel"), doi)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DoSongSongTest(DubEnvCase):
    def _yeu_cau(self, **kw) -> DubJob:
        return DubJob(video=EditSource(kind="library", ref="a1"), cues=CUES, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=6,
                      render=True, burn_subs=False, cover_subs=CoverSubs(auto=True), meta={"coverAuto": False}, **kw)

    def _chay(self, do, req=None):
        with mock.patch.object(long_tieng.che_phu_de, "cua_so_cho_muc", side_effect=do):
            return self.wait_job(long_tieng.create_dub_job(req or self._yeu_cau()))

    def test_dich_va_doc_khong_cho_do_xong_con_dung_video_thi_cho(self):
        thay: dict = {}

        def do(item, job, tien_do=None):
            tien_do(0.4)
            thay["da_doc_khi_con_do"] = self.wait_until(lambda: bool(self.tts_calls), timeout=30)
            return CUA_SO
        with mock.patch.object(long_tieng, "_buoc_dung_video", wraps=long_tieng._buoc_dung_video) as dung:
            job = self._chay(do)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(thay["da_doc_khi_con_do"], "dịch và đọc giọng phải chạy trong lúc còn đang dò")
        self.assertEqual(dung.call_args.args[1].cover_subs.windows, CUA_SO, "bước dựng che đúng chỗ đã dò")
        b = next(x for x in job["steps"] if x["key"] == "phu-de-goc")
        self.assertEqual((b["status"], b["percent"]), ("done", 100))
        self.assertIn("1 đoạn che", b["detail"])
        self.assertTrue(job["meta"]["coverAuto"])
        self.assertEqual(job["resume"]["req"]["cover_subs"]["windows"], CUA_SO, "lần chạy lại so với yêu cầu đã điền đủ")

    def test_do_loi_thi_che_dai_co_dinh(self):
        job = self._chay(ValueError("ffmpeg hỏng"))
        self.assertEqual(job["status"], "done", job.get("error"))
        b = next(x for x in job["steps"] if x["key"] == "phu-de-goc")
        self.assertIn("dải cố định", b["detail"])
        self.assertIn("ffmpeg hỏng", b["detail"])
        self.assertFalse(job["meta"]["coverAuto"])

    def test_da_co_doan_che_thi_khong_do_lai(self):
        req = self._yeu_cau()
        req.cover_subs = req.cover_subs.model_copy(update={"windows": CUA_SO})
        job = self._chay(AssertionError("không được dò lại"), req)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertNotIn("phu-de-goc", [x["key"] for x in job["steps"]])

    def test_dich_loi_thi_viec_do_tu_dung(self):
        dung = threading.Event()

        def do(item, job, tien_do=None):
            if self.wait_until(lambda: job.get("cancel"), timeout=30):
                dung.set()
            raise RuntimeError("Đã huỷ")
        with mock.patch.object(long_tieng, "translate_texts", side_effect=RuntimeError("AI hỏng")):
            job = self._chay(do)
        self.assertEqual(job["status"], "error")
        self.assertTrue(dung.wait(10), "tác vụ lỗi thì luồng dò phải dừng, không quét tiếp cho không")


class HienThiTest(unittest.TestCase):
    """Đang dịch mà việc dò còn chạy: thẻ đang đứng phải là Dịch, không quay về Trích xuất lời thoại."""

    def test_video_dung_o_buoc_dich(self):
        from backend.dung_video.services import quy_trinh_chuan as chuan
        from backend.tang.services import san_sang
        live = {"stage": "Tiếng Việt: đang dịch", "steps": {
            "transcript": [{"key": "src:saved", "name": "Lời gốc", "status": "done", "started": 1.0, "seconds": 1.0},
                           {"key": "phu-de-goc", "name": "Dò", "status": "running", "percent": 30, "started": 2.0}],
            "translate": [{"key": "lang:vi", "name": "Dịch", "status": "running", "percent": 5, "started": 2.0}]}}
        ra = {b["key"]: b for b in san_sang._ap_truc_tiep([{"key": k, "state": chuan.PENDING, "error": None} for k in ("transcript", "translate", "voice")], live, 60.0)}
        self.assertEqual((ra["transcript"]["state"], ra["translate"]["state"]), (chuan.DONE, chuan.RUNNING))
        self.assertIn("đang dịch", ra["translate"]["tien_do"])
        self.assertEqual([x["status"] for x in ra["transcript"]["steps"]], ["done", "running"], "dòng bước con vẫn cho thấy việc dò đang chạy")


class ChayTiepTest(unittest.TestCase):
    """Tác vụ bị server cắt ngang trước khi dò xong: lần sau `_build_request` lấy được đoạn che đã lưu thì vẫn là cùng một yêu cầu."""

    def _so(self, cu, moi):
        def yc(cua_so, **kw):
            return DubJob(video=EditSource(kind="library", ref="a1"), cues=CUES, src_lang="zh", langs=["vi"], name="thu", render=True, emotion=True,
                          cover_subs=CoverSubs(auto=True, **kw).model_copy(update={"windows": cua_so}))
        job = {"id": "j1", "kind": "dub", "status": "paused", "resume": {"req": yc(*cu[0], **cu[1]).model_dump(exclude={"video", "audio", "cues", "meta"}), "cues": CUES}}
        with mock.patch.dict(long_tieng._cac_tac_vu, {"j1": job}), mock.patch.object(long_tieng, "_co_the_tiep_tuc", return_value=True), \
                mock.patch.object(long_tieng, "chay_tiep_tac_vu", return_value="j1"):
            return long_tieng.chay_tiep_neu_bi_cat("j1", yc(*moi[0], **moi[1]), ca_tam_dung=True)

    def test_chi_khac_doan_che_chua_do_thi_van_chay_tiep(self):
        self.assertEqual(self._so(([None], {}), ([CUA_SO], {})), "j1")
        self.assertEqual(self._so(([CUA_SO], {}), ([CUA_SO], {})), "j1")

    def test_doi_tuy_chon_che_that_thi_khong_chay_tiep(self):
        self.assertIsNone(self._so(([None], {"mode": "box"}), ([CUA_SO], {"mode": "blur"})))


if __name__ == "__main__":
    unittest.main()
