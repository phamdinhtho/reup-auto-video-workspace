"""Gắn nhãn cảm xúc chạy SONG SONG với dịch (11/12/2026, `long_tieng._NhanCamXuc`): trước đó `_buoc_cam_xuc` chạy xong mới bắt đầu dịch, ~5 phút nằm thẳng trên
đường găng của video 3 giờ. Chỗ nào cần nhãn (đọc sớm, khoá bản tiếng, lượt đọc chính) thì chờ nhãn."""

from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import cam_xuc, long_tieng

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase, ff


def _cho(dieu_kien, giay=10.0) -> bool:
    han = time.time() + giay
    while time.time() < han:
        if dieu_kien():
            return True
        time.sleep(0.02)
    return False


class NhanCamXucTest(unittest.TestCase):
    def test_lay_cho_toi_khi_xong_roi_tra_nhan(self):
        mo = threading.Event()
        cx = long_tieng._NhanCamXuc(lambda: (mo.wait(5), ["vui", "buon"])[1])
        self.assertFalse(cx.xong())
        threading.Timer(0.3, mo.set).start()
        self.assertEqual(cx.lay(), ["vui", "buon"])
        self.assertTrue(cx.xong())

    def test_loi_cua_luong_gan_nhan_duoc_nem_lai_o_moi_noi_cho(self):
        def hong():
            raise RuntimeError("Đã huỷ")
        cx = long_tieng._NhanCamXuc(hong)
        for _ in range(2):                                   # hai ngôn ngữ cùng chờ: mỗi bên nhận một lỗi, cùng lời
            with self.assertRaisesRegex(RuntimeError, "Đã huỷ"):
                cx.lay()

    def test_kiem_nem_loi_thi_thoi_cho_ngay(self):
        mo = threading.Event()
        self.addCleanup(mo.set)
        cx = long_tieng._NhanCamXuc(lambda: mo.wait(10))
        dem = {"n": 0}

        def kiem():
            dem["n"] += 1
            if dem["n"] >= 2:
                raise RuntimeError("Đã huỷ")
        bat_dau = time.time()
        with self.assertRaisesRegex(RuntimeError, "Đã huỷ"):
            cx.lay(kiem)
        self.assertLess(time.time() - bat_dau, 3, "huỷ thì không được chờ nhãn xong")


class DocSomChoNhanTest(unittest.TestCase):
    """`_DocSom` nhận HÀM chờ nhãn: chỉ đọc khi đã có nhãn, và đọc đúng nhãn của từng dòng."""

    def _chay(self, fake, nhan):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(long_tieng, "_tts_co_nho", fake)
        p.start()
        self.addCleanup(p.stop)
        return long_tieng._DocSom("a1", {"status": "running"}, ["v"] * 6, 0, Path(tmp.name) / "som", nhan_dong=nhan)

    def test_cho_nhan_roi_moi_doc_va_doc_kem_nhan(self):
        da_doc: list = []

        async def doc(lib_item, items, giong, job, on_progress, rate=0, nhan_dong=None):
            da_doc.append(([int(p.stem) for _, p in items], nhan_dong))
            return [str(p) for _, p in items]
        mo = threading.Event()
        self.addCleanup(mo.set)
        nhan = ["vui", "buon", "gian", "so", "vui", "binh_thuong"]
        cx = long_tieng._NhanCamXuc(lambda: (mo.wait(10), nhan)[1])
        som = self._chay(doc, cx.lay)
        som.them(2, ["c", "d"])
        time.sleep(0.6)
        self.assertEqual(da_doc, [], "chưa có nhãn thì chưa được đọc")
        mo.set()
        self.assertTrue(_cho(lambda: da_doc), "có nhãn rồi thì đọc ngay")
        som.ket_thuc()
        self.assertEqual(da_doc, [([2, 3], ["gian", "so"])])

    def test_dung_trong_luc_cho_nhan_thi_khong_doc_gi(self):
        da_doc: list = []

        async def doc(lib_item, items, giong, job, on_progress, rate=0, nhan_dong=None):
            da_doc.append(len(items))
            return [str(p) for _, p in items]
        mo = threading.Event()
        self.addCleanup(mo.set)
        cx = long_tieng._NhanCamXuc(lambda: (mo.wait(10), ["vui"] * 6)[1])
        som = self._chay(doc, cx.lay)
        som.them(0, ["a", "b"])
        bat_dau = time.time()
        self.assertEqual(som.ket_thuc(), 0)                  # dịch xong trước khi có nhãn: lượt đọc chính sẽ đọc, bộ đọc sớm thôi chờ
        self.assertLess(time.time() - bat_dau, 3)
        self.assertEqual(da_doc, [])

    def test_khong_gan_duoc_nhan_thi_doc_deu(self):
        da_doc: list = []

        async def doc(lib_item, items, giong, job, on_progress, rate=0, **kw):
            da_doc.append(kw.get("nhan_dong"))
            return [str(p) for _, p in items]
        cx = long_tieng._NhanCamXuc(lambda: None)
        som = self._chay(doc, cx.lay)
        som.them(0, ["a"])
        self.assertTrue(_cho(lambda: da_doc))
        som.ket_thuc()
        self.assertEqual(da_doc, [None], "không có nhãn thì không truyền `nhan_dong` (hàm giả có chữ ký cố định)")


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class SongSongE2ETest(DubEnvCase):
    """Tác vụ lồng tiếng thật (ffmpeg thật, dịch, giọng và AI gắn nhãn giả)."""

    def setUp(self):
        super().setUp()
        self.nhan_tts: list = []                             # nhãn mà lượt đọc nhận được (None = đọc đều)

        async def tts(items, voice, job, on_progress, rate=0, nhan_dong=None):
            self.nhan_tts.append(list(nhan_dong) if nhan_dong else None)
            out = []
            for _text, path in items:
                ff("-f", "lavfi", "-i", "sine=frequency=440:duration=1.2", "-ac", "1", "-ar", "24000", str(path))
                out.append(str(path))
            on_progress(1.0)
            return out
        # Vá chồng lên bản vá của `DubEnvCase` (`_tts_all`, `ai_san_sang`) thì phải nằm trong `self._patches` để `tearDown` gỡ theo thứ tự ngược: gỡ bằng
        # `addCleanup` (chạy SAU tearDown) sẽ trả hàm về bản giả của lớp nền và làm hỏng các test chạy sau (đã gặp: 5 test của test_giong_vieneu)
        for p in (mock.patch.object(long_tieng, "_tts_all", tts), mock.patch.object(long_tieng, "current_engine", return_value="api"),
                  mock.patch.object(cam_xuc, "ai_san_sang", return_value=["webchat"])):
            p.start()
            self._patches.append(p)

    def _chay(self, dich, gan_nhan) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见!"]], src_lang="zh", langs=["vi"],
                     keep_original=False, name="thu", duration=6)
        with mock.patch.object(long_tieng, "translate_texts", dich), mock.patch.object(cam_xuc, "gan_nhan", gan_nhan):
            return self.wait_job(long_tieng.create_dub_job(req))

    def test_gan_nhan_va_dich_chay_cung_luc(self):
        """Mỗi bên chờ bên kia bắt đầu: chạy lần lượt như trước 11/12/2026 thì bên đầu chờ hết hạn và ghi False."""
        dich_bat_dau, nhan_bat_dau, thay = threading.Event(), threading.Event(), {}

        def dich(batch, target, genre=None, note=None, report=None, video=None):
            dich_bat_dau.set()
            thay["dich_thay_nhan"] = nhan_bat_dau.wait(10)
            if report is not None:
                report["engine"] = "api"
            return [{"text": "Xin chào " + t, "src": "zh"} for t in batch]

        def gan_nhan(texts, boi_canh, the_loai, check, progress, nho, dung_ai, cac_ai=None):
            nhan_bat_dau.set()
            thay["nhan_thay_dich"] = dich_bat_dau.wait(10)
            return ["vui", "ngac_nhien"], {"nho": 0, "dau_cau": 0, "loi": 0}
        job = self._chay(dich, gan_nhan)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(thay, {"dich_thay_nhan": True, "nhan_thay_dich": True}, "dịch và gắn nhãn phải chạy cùng lúc")
        self.assertEqual(self.nhan_tts, [["vui", "ngac_nhien"]], "lượt đọc nhận đủ nhãn")
        buoc = {b["key"]: b for b in job["steps"]}
        self.assertEqual(buoc["emotion"]["status"], "done")

    def test_dich_xong_truoc_thi_cho_nhan_roi_moi_doc(self):
        mo = threading.Event()

        def dich(batch, target, genre=None, note=None, report=None, video=None):
            if report is not None:
                report["engine"] = "api"
            threading.Timer(1.0, mo.set).start()               # nhãn xong 1 giây SAU khi dịch xong
            return [{"text": "Xin chào " + t, "src": "zh"} for t in batch]

        def gan_nhan(texts, boi_canh, the_loai, check, progress, nho, dung_ai, cac_ai=None):
            while not mo.wait(0.1):
                check()
            return ["buon", "binh_thuong"], {"nho": 0, "dau_cau": 0, "loi": 0}
        job = self._chay(dich, gan_nhan)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.nhan_tts, [["buon", "binh_thuong"]])
        gd = [p["text"] for b in job["steps"] if b["key"] == "lang:vi" for p in b.get("phases", [])]
        self.assertTrue(any("chờ gắn nhãn cảm xúc" in t for t in gd), gd)

    def test_dich_loi_thi_luong_gan_nhan_cung_dung(self):
        dang_gan = threading.Event()

        def dich(batch, target, genre=None, note=None, report=None, video=None):
            dang_gan.wait(10)
            raise RuntimeError("bộ dịch chết")

        def gan_nhan(texts, boi_canh, the_loai, check, progress, nho, dung_ai, cac_ai=None):
            dang_gan.set()
            while True:                                        # AI chậm: chỉ dừng khi `check` báo tác vụ đã huỷ
                check()
                time.sleep(0.05)
        job = self._chay(dich, gan_nhan)
        self.assertEqual(job["status"], "error")
        self.assertTrue(self.wait_until(lambda: not any(t.name == "clipnest-cam-xuc" and t.is_alive() for t in threading.enumerate()), timeout=10),
                        "luồng gắn nhãn phải dừng khi tác vụ lỗi, không gọi AI tiếp")


if __name__ == "__main__":
    unittest.main()
