"""Lớp chuẩn bị trước (14/12/2026, `tu_dong_hoa/services/chuan_bi_truoc.py`): làm sẵn lời gốc, dịch, đọc giọng cho phim đứng đầu hàng lúc máy rảnh, và
nhường ngay khi phim chính cần máy."""

import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.dung_video.models.tu_dong_chinh_sua import CoverSubs
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng
from backend.kho_video.services import kho as lib
from backend.shared.tac_vu import co_so_tac_vu
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import chuan_bi_truoc as cb, quy_trinh

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

CUES = [[0.5, 1.5, "你好"], [2.5, 1.5, "再见"]]
CUA_SO = [[0.0, 5.0, 0.8, 0.92, 0.1, 0.9]]


class MoiTruong(DubEnvCase):
    """Một quy trình có việc lịch lấy cả Kho; sổ chuẩn bị nằm trong thư mục tạm; ổ đĩa luôn đủ chỗ."""

    def setUp(self):
        super().setUp()
        self.wf = {"id": "w1", "name": "Phim", "sources": [], "limit": 5, "schedule": {}, "options": {"langs": ["vi"], "render": True, "save_product": True}}
        for p in (mock.patch.object(cb, "FILE", self.base / "chuan_bi.json"), mock.patch.object(cb, "THU_MUC_BIEN_TAP", self.base / "edit"),
                  mock.patch.object(cb, "_ranh_tu", 1.0), mock.patch.object(cb, "_dang", None), mock.patch.object(cb, "NHIP_CANH", 0.1),
                  mock.patch.object(quy_trinh, "_load", side_effect=lambda: [self.wf]), mock.patch.object(quy_trinh, "_runs", {}),
                  mock.patch.object(quy_trinh, "_active", None), mock.patch.object(quy_trinh, "_doc_hang_cho", return_value=[]),
                  mock.patch.object(quy_trinh, "lich_viec_tu_chay", return_value={"w1": 100.0}), mock.patch.object(lib, "thieu_cho", return_value=None),
                  mock.patch.object(quy_trinh, "_loi_file_cut", return_value=None),
                  mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=["phim"]), mock.patch.dict(co_so_tac_vu._cac_tac_vu, {}, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def co_loi(self, ma="a1"):
        lib.save_cues(ma, "zh", CUES, by="asr")

    def so(self, ma="a1"):
        return cb._doc()["phim"].get(ma)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class ChuanBiTacVuTest(DubEnvCase):
    """`long_tieng.chuan_bi_truoc`: dừng đúng chỗ, và lượt thật dùng lại hết."""

    def _yeu_cau(self):
        return DubJob(video=EditSource(kind="library", ref="a1"), cues=CUES, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=6,
                      render=True, burn_subs=False, cover_subs=CoverSubs(auto=True), meta={})

    def _chuan_bi(self, muc):
        d = self.base / "tam"
        d.mkdir(exist_ok=True)
        job = {"id": "cb1", "kind": "dub", "status": "queued", "percent": 0.0, "stage": None, "error": None, "dir": d, "chuan_bi": muc, "meta": {}, "resume": {}}
        long_tieng.chuan_bi_truoc(job, self._yeu_cau())
        return job

    def test_muc_mang_chi_dich_khong_doc_khong_do(self):
        with mock.patch.object(long_tieng.che_phu_de, "cua_so_cho_muc", side_effect=AssertionError("mức mạng không được quét hình")):
            job = self._chuan_bi(long_tieng.CHUAN_BI_MANG)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((len(self.translate_calls), self.tts_calls), (1, []))

    def test_muc_doc_xong_thi_luot_that_khong_dich_khong_doc_lai(self):
        with mock.patch.object(long_tieng.che_phu_de, "cua_so_cho_muc", return_value=CUA_SO) as do, \
                mock.patch.object(long_tieng, "_buoc_dung_video", side_effect=AssertionError("chuẩn bị không được dựng video")):
            job = self._chuan_bi(long_tieng.CHUAN_BI_DOC)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(do.call_count, 1)
        self.assertEqual(len(self.translate_calls), 1)
        self.assertEqual(sum(self.tts_calls), 2)
        self.assertIsNone((lib.get_item("a1") or {}).get("flow"), "video vẫn là chưa xử lý")
        self.assertNotIn("cb1", co_so_tac_vu._cac_tac_vu)
        with mock.patch.object(long_tieng.che_phu_de, "cua_so_cho_muc", return_value=CUA_SO):
            that = self.wait_job(long_tieng.create_dub_job(self._yeu_cau()))
        self.assertEqual(that["status"], "done", that.get("error"))
        self.assertTrue((that.get("files") or {}).get("video"))
        self.assertEqual(len(self.translate_calls), 1, "không dịch lại")
        self.assertEqual(sum(self.tts_calls), 2, "không đọc lại dòng nào")

    def test_bi_huy_giua_chung_giu_cac_luot_da_doc(self):
        d = self.base / "tam"
        d.mkdir(exist_ok=True)
        job = {"id": "cb2", "kind": "dub", "status": "queued", "percent": 0.0, "stage": None, "error": None, "dir": d, "chuan_bi": long_tieng.CHUAN_BI_DOC,
               "meta": {}, "resume": {}}
        that = long_tieng._tts_all

        async def doc_roi_huy(*a, **kw):
            ra = await that(*a, **kw)
            job["cancel"] = True
            return ra
        with mock.patch.object(long_tieng.che_phu_de, "cua_so_cho_muc", return_value=CUA_SO), mock.patch.object(long_tieng, "DOC_SOM", False), \
                mock.patch.object(long_tieng, "LUOT_CHUAN_BI", 1), mock.patch.object(long_tieng, "_tts_all", doc_roi_huy):
            long_tieng.chuan_bi_truoc(job, self._yeu_cau())
        self.assertEqual((job["status"], self.tts_calls), ("error", [1]))
        self._chuan_bi(long_tieng.CHUAN_BI_DOC)
        self.assertEqual(sum(self.tts_calls), 2, "lần sau chỉ đọc dòng còn thiếu")


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class MotLuotTest(MoiTruong):
    def test_may_ranh_lam_toi_doc_giong_roi_lan_chay_that_dung_lai(self):
        self.co_loi()
        self.assertTrue(cb.mot_luot())
        self.assertEqual(self.so()["muc"], "doc", self.so())
        dich, doc = list(self.translate_calls), sum(self.tts_calls)
        self.assertEqual(doc, 2)
        self.assertFalse(cb.mot_luot(), "đã xong thì không làm lại")
        self.assertIn("đã chuẩn bị xong", cb.trang_thai()["ly_do"])
        self.assertEqual(list((self.base / "edit" / "tmp").glob("*")), [], "dọn thư mục tạm")
        st, run = {"id": "a1"}, {"cancel": False}
        quy_trinh._process_item(lib.get_item("a1"), WorkflowOptions(**{**self.wf["options"], "save_product": False}), "Phim", st, run)
        self.assertEqual(st["status"], "done", st)
        self.assertEqual((self.translate_calls, sum(self.tts_calls)), (dich, doc), "lượt thật không gọi AI, không đọc giọng lại")

    def test_doi_giong_thi_chuan_bi_lai(self):
        self.co_loi()
        cb.mot_luot()
        self.wf["options"]["rate"] = 10
        self.assertTrue(cb.mot_luot())
        self.assertEqual(sum(self.tts_calls), 4)

    def test_loi_thi_thu_lai_co_han(self):
        self.co_loi()
        with mock.patch.object(quy_trinh, "_build_request", side_effect=RuntimeError("AI hỏng")) as goi:
            for lan in (1, 2, 3):
                cb.mot_luot()
                self.assertEqual((self.so()["so_loi"], self.so()["loi"]), (lan, "AI hỏng"))
                self.assertFalse(cb.mot_luot(), "chưa tới giờ thử lại")
                d = cb._doc()
                d["phim"]["a1"]["thu_lai"] = 0
                cb.ghi_json(cb.FILE, d, "sổ")
            self.assertFalse(cb.mot_luot(), "quá số lần thì thôi")
            self.assertEqual(goi.call_count, 3)
        self.assertIsNone((lib.get_item("a1") or {}).get("flow"), "lỗi chuẩn bị không được ghi vào video")

    def test_may_ban_thi_nhuong_va_khong_tinh_loi(self):
        self.co_loi()
        dang_lam = threading.Event()

        def build(item, opts, run, buoc_truoc=None):
            dang_lam.set()
            while not run["cancel"]:
                time.sleep(0.02)
            raise RuntimeError("Đã huỷ")
        with mock.patch.object(quy_trinh, "_build_request", side_effect=build), \
                mock.patch.object(cb, "may", side_effect=lambda: "ban" if dang_lam.is_set() else "ranh"):
            self.assertFalse(cb.mot_luot())
        self.assertIsNone(self.so())
        self.assertIsNone(cb._dang)

    def test_lan_chay_that_cho_dung_video_dung_han(self):
        self.co_loi()
        dang_lam, xong = threading.Event(), []

        def build(item, opts, run, buoc_truoc=None):
            dang_lam.set()
            while not run["cancel"]:
                time.sleep(0.02)
            time.sleep(0.3)                                      # lượt AI đang gửi dở: không cắt được
            xong.append(1)
            raise RuntimeError("Đã huỷ")
        with mock.patch.object(quy_trinh, "_build_request", side_effect=build):
            t = threading.Thread(target=cb.mot_luot)
            t.start()
            self.assertTrue(dang_lam.wait(10))
            cb.nhuong("a1", cho=10)
            self.assertEqual(xong, [1], "chỉ trả về khi việc chuẩn bị đã dừng hẳn")
            t.join(10)

    def test_video_vua_bi_lan_chay_that_nhan_thi_thoi(self):
        self.co_loi()
        chon = cb._chon("doc")
        lib.set_flow("a1", "running", langs=["vi"], by="Phim")
        with mock.patch.object(cb, "_chon", return_value=chon), mock.patch.object(quy_trinh, "_build_request", side_effect=AssertionError("không được làm")):
            self.assertFalse(cb.mot_luot())
        self.assertIsNone(self.so())


class DieuKienTest(MoiTruong):
    def test_tat_hoac_o_dia_day(self):
        self.co_loi()
        cb.dat(bat=False)
        self.assertIsNone(cb._muc_lam_duoc())
        self.assertEqual(cb._ly_do, "Đang tắt.")
        cb.dat(bat=True)
        with mock.patch.object(lib, "thieu_cho", return_value="Ổ chứa Kho chỉ còn 1,0 GB (dưới 2,0 GB)"):
            self.assertIsNone(cb._muc_lam_duoc())
            self.assertIn("1,0 GB", cb._ly_do)
        self.assertEqual(cb._muc_lam_duoc(), "doc")

    def test_vua_ranh_thi_cho(self):
        with mock.patch.object(cb, "_ranh_tu", None):
            self.assertIsNone(cb._muc_lam_duoc())

    def test_ban_nhung_da_qua_phan_mang(self):
        dub = {"kind": "dub", "status": "running", "steps": [{"key": "lang:vi", "status": "running", "percent": 5}]}
        co_so_tac_vu._cac_tac_vu["j1"] = dub
        self.assertEqual(cb.may(), "ban", "đang dịch")
        dub["steps"][0]["percent"] = 40
        self.assertEqual(cb.may(), "mang", "đang đọc giọng")
        dub["steps"].append({"key": "emotion", "status": "running"})
        self.assertEqual(cb.may(), "ban", "còn gắn cảm xúc bằng AI")
        dub["steps"][1]["status"] = "done"
        co_so_tac_vu._cac_tac_vu["j2"] = {"kind": "stt", "status": "running"}
        self.assertEqual(cb.may(), "ban", "đang nhận dạng giọng nói")
        co_so_tac_vu._cac_tac_vu.pop("j2")
        quy_trinh._runs["w1"], quy_trinh._active = {"status": "running", "items": [{"id": "x", "status": "preparing"}]}, "w1"
        self.assertEqual(cb.may(), "ban", "quy trình đang lấy lời cho phim khác")

    def test_muc_mang_bo_qua_phim_chua_co_loi_goc(self):
        self.assertIsNone(cb._chon("mang"))
        self.assertIn("chưa có lời gốc", cb._ly_do)
        self.assertIsNotNone(cb._chon("doc"))
        self.co_loi()
        self.assertIsNotNone(cb._chon("mang"))

    def test_chuan_bi_xong_phan_mang_thi_khi_ranh_lam_tiep_phan_doc(self):
        self.co_loi()
        item, opts, _ten, khoa, _cu = cb._chon("mang")
        cb._ghi_phim("a1", khoa=khoa, muc="mang", title="V")
        self.assertIsNone(cb._chon("mang"))
        self.assertIsNotNone(cb._chon("doc"))


class UngVienTest(MoiTruong):
    def setUp(self):
        super().setUp()
        goc = lib.list_items()[0]
        for k in range(2, 6):
            (self.root / f"Bilibili/K/v{k}.mp4").write_bytes(b"x")
        lib._save_index([goc] + [{**goc, "id": f"a{k}", "key": f"k:a{k}", "rel": f"Bilibili/K/v{k}.mp4", "title": f"V{k}",
                                  "added_at": f"2026-10-0{k}T10:00:00"} for k in range(2, 6)])

    def ma(self, n=9):
        return [i["id"] for i, _o, _t in cb.ung_vien(n)]

    def test_theo_thu_tu_se_chay(self):
        self.assertEqual(self.ma(), ["a1", "a2", "a3", "a4", "a5"])
        self.assertEqual(self.ma(2), ["a1", "a2"])
        quy_trinh._doc_hang_cho.return_value = [{"id": "r2", "wf_id": "w1", "only_ids": ["a4"]}]
        self.assertEqual(self.ma(2), ["a4", "a1"], "lượt đang chờ đứng trước lượt tự chạy")
        quy_trinh._runs["w1"], quy_trinh._active = {"status": "running", "items": [
            {"id": "a1", "status": "running"}, {"id": "a5", "status": "queued"}, {"id": "a3", "status": "queued", "finishing": True}]}, "w1"
        lib.set_flow("a1", "running", langs=["vi"], by="Phim")
        self.assertEqual(self.ma(2), ["a5", "a4"], "video còn chờ của lượt đang chạy đứng đầu; video chỉ làm nốt thì không cần chuẩn bị")

    def test_xep_theo_luot_chay_khong_de_mot_quy_trinh_chiem_het_cho(self):
        ds = lib.list_items()
        for i in ds:
            i["workflow_id"] = "w2" if i["id"] in ("a4", "a5") else "w1"
        lib._save_index(ds)
        w2 = {**self.wf, "id": "w2", "name": "Phim khác", "limit": 1}
        self.wf["limit"] = 1
        with mock.patch.object(quy_trinh, "_load", side_effect=lambda: [self.wf, w2]), \
                mock.patch.object(quy_trinh, "lich_viec_tu_chay", return_value={"w1": 100.0, "w2": 200.0}):
            self.assertEqual(self.ma(), ["a1", "a4", "a2", "a5", "a3"], "lượt tới của mọi quy trình trước, rồi mới tới lượt sau nữa")

    def test_bo_video_khong_nen_chuan_bi(self):
        lib.set_flow("a1", "done", langs=["vi"], by="Phim")
        self.assertEqual(self.ma(1), ["a2"])
        self.wf["tam_dung"] = True
        self.assertEqual(self.ma(), [])
        self.wf["tam_dung"] = False
        self.wf["options"]["mode"] = "original"
        self.assertEqual(self.ma(), [])
        self.wf["options"].update(mode="dub", split_over_min=10)
        with mock.patch("backend.dung_video.services.chia_video_dai.so_phan", return_value=2):
            self.assertEqual(self.ma(), [], "sẽ bị chia thành nhiều phần")

    def test_quy_trinh_khong_tu_chay_thi_khong_chuan_bi(self):
        with mock.patch.object(quy_trinh, "lich_viec_tu_chay", return_value={}):
            self.assertEqual(self.ma(), [])

    def test_trang_thai_cho_giao_dien(self):
        tt = cb.trang_thai()
        self.assertEqual([p["id"] for p in tt["phim"]], ["a1", "a2"])
        self.assertEqual((tt["bat"], tt["so_phim"], tt["dang"], tt["phim"][0]["muc"]), (True, 2, None, None))
        self.assertEqual(len(cb.dat(so_phim=3)["phim"]), 3)


if __name__ == "__main__":
    unittest.main()
