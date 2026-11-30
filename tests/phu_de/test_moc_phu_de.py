"""Lời gốc theo MỐC PHỤ ĐỀ IN TRÊN HÌNH (`phu_de/services/moc_phu_de.py`, 16/11/2026): máy cắt mốc từng câu phụ đề (ffmpeg + numpy thật trên video tự tạo bằng Pillow),
Meta AI điền chữ theo mốc (giả), câu không xác định / bỏ sót / lô lệch mốc thì OCR (giả), cách 2 OCR hết, điểm dừng, và chỗ nối vào `gather_cues`. OCR theo lô
(`cat_dong` + `doc_nhieu`, 20/11/2026): cắt dòng bằng numpy thật, bộ nhận dạng giả, và một test RapidOCR thật trên ảnh chữ Hán tự vẽ."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

from backend.ai.services import meta_web
from backend.kho_video.services import kho as lib
from backend.phu_de.services import moc_phu_de as mp, nguon_loi_goc
from backend.shared.constants.cau_hinh import FFMPEG
from backend.tu_dong_hoa.services import quy_trinh

W, H, FPS_VIDEO, DAI = 640, 360, 25, 10.0
# (từ giây, tới giây, chữ): A và B liền nhau (đổi câu không có khoảng trống), C và D cách nhau
CAU = [(1.0, 2.5, "HELLO THERE FRIEND"), (2.5, 4.0, "ANOTHER LINE HERE"), (5.0, 6.2, "THIRD ONE"), (7.0, 9.0, "THE FOURTH SENTENCE")]


def _font(co: int):
    from PIL import ImageFont
    for ten in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(ten, co)
        except OSError:
            continue
    return ImageFont.load_default(size=co)


def tao_video(duong: Path, co_phu_de: bool = True) -> None:
    """Video 640x360 dài 10 giây: nền xanh tối có nhiễu, logo cố định chữ trắng viền đen ở góc PHẢI DƯỚI (cùng hàng với phụ đề), phụ đề chữ trắng viền đen canh
    giữa theo `CAU`. Khung then chốt mỗi 0,2 giây để `tim_dai` (chỉ đọc khung then chốt) có đủ mẫu."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(7)
    nen = np.zeros((H, W, 3), np.uint8)
    nen[..., 2] = np.linspace(40, 120, W, dtype=np.uint8)[None, :]
    nen[..., 1] = np.linspace(20, 60, H, dtype=np.uint8)[:, None]
    f_cau, f_logo = _font(26), _font(14)
    p = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS_VIDEO), "-i", "-",
                          "-f", "lavfi", "-i", f"sine=frequency=220:duration={DAI:g}", "-map", "0:v", "-map", "1:a",
                          "-c:v", "libx264", "-g", "5", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", str(duong)], stdin=subprocess.PIPE)
    for i in range(int(DAI * FPS_VIDEO)):
        t = i / FPS_VIDEO
        anh = Image.fromarray(np.clip(nen.astype(np.int16) + rng.integers(-12, 12, nen.shape), 0, 255).astype(np.uint8))
        ve = ImageDraw.Draw(anh)
        ve.text((560, 318), "LOGO TV", font=f_logo, fill="white", stroke_width=2, stroke_fill="black")
        for a, b, chu in CAU:
            if co_phu_de and a <= t < b:
                ve.text((W // 2, 322), chu, font=f_cau, fill="white", stroke_width=3, stroke_fill="black", anchor="mm")
        p.stdin.write(np.asarray(anh).tobytes())
    p.stdin.close()
    p.wait()


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class CatMocTest(unittest.TestCase):
    """ffmpeg + numpy THẬT trên video tự tạo: tìm dải, bỏ logo cố định, cắt đúng mốc từng câu (kể cả hai câu liền nhau)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.thu_muc = Path(cls._tmp.name)
        cls.video = cls.thu_muc / "co.mp4"
        tao_video(cls.video)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_tim_dung_dai_phu_de_va_bo_qua_logo_o_goc(self):
        dai = mp.tim_dai(str(self.video), W, H, DAI)
        self.assertIsNotNone(dai)
        self.assertLess(dai["y0"], 322 / H)
        self.assertGreater(dai["y1"], 322 / H)
        self.assertLess(dai["y1"] - dai["y0"], mp.CAO_DAI_TOI_DA + 2 * mp.LE_DOC)
        self.assertLess(dai["x1"], 560 / W, "logo ở góc phải không lọt vào dải (phụ đề canh giữa)")
        self.assertGreater(dai["co_chu"], 0.3)

    def test_cat_dung_moc_tung_cau_ke_ca_hai_cau_lien_nhau(self):
        dai = mp.tim_dai(str(self.video), W, H, DAI)
        cau = mp.cat_moc(str(self.video), W, H, dai, self.thu_muc / "anh", DAI, {})
        self.assertEqual(len(cau), len(CAU), cau)
        for (a, b, _chu), c in zip(CAU, cau):
            self.assertAlmostEqual(c["tu"], a, delta=0.15)
            self.assertAlmostEqual(c["den"], b, delta=0.15)
            self.assertTrue(Path(c["anh"]).is_file(), "mỗi câu có một ảnh dải để OCR khi cần")

    def test_video_khong_co_phu_de_cung_thi_none(self):
        khong = self.thu_muc / "khong.mp4"
        tao_video(khong, co_phu_de=False)
        self.assertIsNone(mp.tim_dai(str(khong), W, H, DAI), "chỉ có logo cố định: không phải phụ đề cứng")

    def test_huy_giua_chung_thi_dung(self):
        dai = mp.tim_dai(str(self.video), W, H, DAI)
        with self.assertRaises(RuntimeError) as cm:
            mp.cat_moc(str(self.video), W, H, dai, self.thu_muc / "huy", DAI, {"cancel": True})
        self.assertIn("huỷ", str(cm.exception))


class TraLoiTest(unittest.TestCase):
    def test_doc_cau_tra_loi_theo_so_chi_nhan_so_cua_lo(self):
        tl = mp.doc_tra_loi("lời nhờ lặp lại\n#3 1.0s-2.0s\n3 | 你好\n4｜ (không xác định)\n#5 | 第五句 | Câu năm\n6. | 听不清\n99 | ngoài lô\n3 | trùng", {3, 4, 5, 6, 7})
        self.assertEqual(tl, {3: "你好", 4: None, 5: "第五句", 6: None})
        self.assertNotIn(7, tl, "số Meta bỏ sót không có trong kết quả (sẽ OCR)")

    def test_loi_nho_khong_bi_doc_nham_la_cau_tra_loi(self):
        p = mp.prompt_moc([(1, 0.2, 1.2), (2, 1.4, 2.7)], "zh", "ref-abc", dau=True)
        self.assertIn("ref-abc", p)
        self.assertIn("#1 0.2s-1.2s", p)
        self.assertIn(mp.KHONG_XAC_DINH, p)
        self.assertEqual(mp.doc_tra_loi(p, {1, 2}), {}, "danh sách mốc trong lời nhờ không phải câu trả lời")
        self.assertEqual(meta_web.parse_lines(p), [], "ask_video không coi lời nhờ lặp lại trên trang là đã trả lời xong")
        self.assertIn("Same video", mp.prompt_moc([(3, 3.0, 4.0)], "zh", "ref-x", dau=False))

    def test_lam_sach_ky_tu_rac_dau_cuoi_cau(self):
        """Đã gặp trên video thật: nền sau phụ đề bị OCR thành ký tự rác dính đầu/cuối câu."""
        self.assertEqual(mp.lam_sach_ocr("70而你们呢"), "而你们呢")
        self.assertEqual(mp.lam_sach_ocr("若晴妹做饭辛苦7"), "若晴妹做饭辛苦了", "chữ 7 cuối câu là 了 đọc nhầm (Meta nghe: 做饭辛苦了)")
        self.assertEqual(mp.lam_sach_ocr("M本就觅食不方便"), "本就觅食不方便")
        self.assertEqual(mp.lam_sach_ocr("你有意见'"), "你有意见")
        self.assertEqual(mp.lam_sach_ocr("定制款市价130万"), "定制款市价130万", "số giữa câu giữ nguyên")

    def test_chu_le_doc_nham_thanh_7_va_rac_latin_dau_phay_thua(self):
        """Video thật 16/11/2026: phông phụ đề làm RapidOCR đọc "了" thành "7" ở hàng chục câu; số thật phải giữ."""
        for sai, dung in [("为7取水", "为了取水"), ("吃饱7吧", "吃饱了吧"), ("东西少7当然分的少", "东西少了当然分的少"), ("虽然颜色怪7点", "虽然颜色怪了点"),
                          ("他死洞里7吗", "他死洞里了吗"), ("上岛这么久7..", "上岛这么久了"), ("別说是不要脸MAN", "別说是不要脸"), ("，他一出发6，", "他一出发"),
                          ("我们就派人跟上去、", "我们就派人跟上去")]:
            self.assertEqual(mp.lam_sach_ocr(sai), dung, sai)
        for giu in ["你们17个人举手的时候想过自私吗", "这7个人", "第7集", "恐怕连1/3路都走不完", "不是你的T台", "的苹果14居然才2千多", "你说什么？"]:
            self.assertEqual(mp.lam_sach_ocr(giu), giu, giu)

    def test_bo_net_rac_sau_dau_cau_cuoi(self):
        """Video thật 20/11/2026: nền sau phụ đề thành "一", "V", "7" dính SAU dấu chấm than cuối câu."""
        for sai, dung in [("十人，足矣！一", "十人，足矣！"), ("还能吃上饱饭哩！V", "还能吃上饱饭哩！"), ("大碗喝酒，大秤分金！7", "大碗喝酒，大秤分金！")]:
            self.assertEqual(mp.lam_sach_ocr(sai), dung, sai)
        for giu in ["第一！", "我说一", "好！！", "大哥，这……这是金子！", "什么？！"]:
            self.assertEqual(mp.lam_sach_ocr(giu), giu, giu)

    def test_phon_the_ve_gian_the_khi_ca_video_la_gian_the(self):
        """Bộ nhận dạng đôi khi trả chữ phồn thể cho phụ đề giản thể ("四海之內皆兄弟", "不曉得"); video phụ đề phồn thể thì giữ nguyên."""
        gian = mp._ve_gian_the({0: "四海之內皆兄弟！", 1: "具体多少俺不曉得", 2: "这个人们说", 3: ""})
        self.assertEqual(gian, {0: "四海之内皆兄弟！", 1: "具体多少俺不晓得", 2: "这个人们说", 3: ""})
        phon = {0: "這個人們說的話", 1: "四海之內皆兄弟", 2: "你好"}
        self.assertEqual(mp._ve_gian_the(phon), phon)
        k = mp._PHON_GIAN[0::2]
        self.assertEqual((len(mp._PHON_GIAN) % 2, len(set(k)), set(k) & set(mp._PHON_GIAN[1::2])), (0, len(k), set()), "bảng từng cặp, không trùng, không chuỗi")

    def test_meta_lech_moc_khi_da_so_mau_khac_han_chu_ocr(self):
        meta = {0: "我刚花了半小时", 1: "清理出一条能吃的鱼", 2: "你们刚才在干嘛", 3: "你看他这个态度"}
        self.assertFalse(mp._meta_lech(meta, {0: "我刚花了半小时", 1: "心里出一条能吃的鱼", 2: "你们刚才在干嘛"}), "nghe nhầm vài chữ vẫn là đúng mốc")
        self.assertTrue(mp._meta_lech(meta, {0: "既然不欢迎那我走", 1: "等一下小兄弟", 2: "毕竟大家不认识"}))
        self.assertFalse(mp._meta_lech(meta, {0: "", 1: "嗯"}), "quá ít mẫu đọc được thì không kết luận")


def anh_dai(dong: list, logo: bool = False, chi_logo: bool = False, font=None) -> np.ndarray:
    """Ảnh dải phụ đề 640x96 (cỡ ảnh `cat_moc` lưu): nền tối có nhiễu, mỗi phần tử của `dong` một dòng chữ trắng viền đen canh giữa, `logo` = chữ cố định ở góc phải
    cùng hàng dòng dưới."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(3)
    anh = Image.fromarray(np.clip(rng.integers(30, 90, (96, 640, 3)), 0, 255).astype(np.uint8))
    ve = ImageDraw.Draw(anh)
    if logo or chi_logo:
        ve.text((590, 70), "TV", font=_font(14), fill="white", stroke_width=2, stroke_fill="black", anchor="mm")
    if not chi_logo:
        f = font or _font(26)
        for k, chu in enumerate(dong):
            ve.text((320, 26 + 44 * k if len(dong) > 1 else 70), chu, font=f, fill="white", stroke_width=3, stroke_fill="black", anchor="mm")
    return np.asarray(anh)


class DocNhieuTest(unittest.TestCase):
    """OCR theo lô (20/11/2026): `cat_dong` (numpy thật) cắt từng dòng chữ, `doc_nhieu` chỉ chạy bộ nhận dạng (giả ở đây) rồi ghép chữ, đọc lại bằng `doc_anh` khi rỗng."""

    def test_cat_tung_dong_tren_xuong_duoi(self):
        dong = mp.cat_dong(anh_dai(["A VERY LONG FIRST LINE", "SHORT"]))
        self.assertEqual(len(dong), 2, "phụ đề hai dòng: hai ảnh dòng")
        self.assertGreater(dong[0].shape[1], 2 * dong[1].shape[1], "dòng trên (dài) trước, dòng dưới (ngắn) sau, mỗi dòng cắt sát chữ")
        for d in dong:
            self.assertEqual((d.ndim, d.shape[2]), (3, 3))
            self.assertLess(d.shape[0], 60, "mỗi ảnh chỉ một dòng")
        self.assertEqual(mp.cat_dong(anh_dai([])), [], "không có chữ thì không có dòng")

    def test_bo_chu_co_dinh_cung_hang(self):
        co_dinh = mp.mat_na_chu(anh_dai([], chi_logo=True))
        lien = mp.cat_dong(anh_dai(["HELLO"], logo=True))
        bo = mp.cat_dong(anh_dai(["HELLO"], logo=True), co_dinh)
        self.assertEqual((len(lien), len(bo)), (1, 1))
        self.assertGreater(lien[0].shape[1], 200, "không trừ chữ cố định thì dòng kéo tới tận logo")
        self.assertLess(bo[0].shape[1], 150, "trừ chữ cố định (`co_dinh`) thì chỉ còn chữ phụ đề")

    def _luu(self, thu_muc: Path, ten: str, anh: np.ndarray) -> str:
        from PIL import Image
        duong = thu_muc / ten
        Image.fromarray(anh).save(duong)
        return str(duong)

    def test_ghep_dong_loc_diem_thap_va_doc_lai_khi_rong(self):
        nhan: list = []

        def recognize_txt(dong):
            nhan.append(len(dong))                           # cả lô một lần: 2 dòng của ảnh đầu + 1 dòng của ảnh thứ ba
            return SimpleNamespace(txts=("第一行", "第二行", "噪"), scores=(0.9, 0.8, 0.3))
        doc_anh = mock.Mock(return_value="一")
        with tempfile.TemporaryDirectory() as td, mock.patch.object(mp.chinh_gio_ocr, "_ocr", return_value=SimpleNamespace(recognize_txt=recognize_txt)), \
                mock.patch.object(mp, "doc_anh", doc_anh):
            hai = self._luu(Path(td), "hai.png", anh_dai(["LINE ONE", "LINE TWO"]))
            trong = self._luu(Path(td), "trong.png", anh_dai([]))
            mot = self._luu(Path(td), "mot.png", anh_dai(["NOISE"]))
            kq = mp.doc_nhieu([hai, trong, None, mot])
        self.assertEqual(nhan, [3])
        self.assertEqual(kq, ["第一行第二行", "一", "", "一"], "ảnh không có dòng hoặc chỉ có chữ điểm thấp thì đọc lại bằng doc_anh; đường dẫn None thì rỗng")
        self.assertEqual([c.args[0] for c in doc_anh.call_args_list], [trong, mot])

    def test_bo_nhan_dang_loi_thi_doc_lai_bang_cach_cu(self):
        def hong(_dong):
            raise RuntimeError("The text recognize result is empty")
        with tempfile.TemporaryDirectory() as td, mock.patch.object(mp.chinh_gio_ocr, "_ocr", return_value=SimpleNamespace(recognize_txt=hong)), \
                mock.patch.object(mp, "doc_anh", return_value="你好"):
            self.assertEqual(mp.doc_nhieu([self._luu(Path(td), "a.png", anh_dai(["HELLO"]))]), ["你好"])

    @unittest.skipUnless(importlib.util.find_spec("rapidocr") and Path(r"C:\Windows\Fonts\msyh.ttc").is_file(), "cần RapidOCR và font chữ Hán")
    def test_rapidocr_that_doc_phu_de_hai_dong(self):
        """RapidOCR THẬT (đúng phiên bản trong .venv): `recognize_txt` vẫn là đường dùng được, ảnh chữ Hán trắng viền đen đọc đúng cả hai dòng."""
        from PIL import ImageFont
        f = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 28)
        with tempfile.TemporaryDirectory() as td:
            duong = self._luu(Path(td), "zh.png", anh_dai(["四海之内皆兄弟！", "这才对嘛"], font=f))
            with mock.patch.object(mp, "doc_anh", side_effect=AssertionError("đọc được bằng cách nhanh thì không đọc lại")):
                self.assertEqual(mp.doc_nhieu([duong]), ["四海之内皆兄弟！这才对嘛"])


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class RunTest(unittest.TestCase):
    """`moc_phu_de.run` trên Kho tạm có video tự tạo; Meta AI và OCR là giả."""

    @classmethod
    def setUpClass(cls):
        cls._tmp_video = tempfile.TemporaryDirectory()
        cls.mau = Path(cls._tmp_video.name) / "v.mp4"
        tao_video(cls.mau)

    @classmethod
    def tearDownClass(cls):
        cls._tmp_video.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(self.mau.read_bytes())
        self._p = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                   mock.patch.object(lib, "_index_cache", None), mock.patch.object(mp, "THU_MUC_BIEN_TAP", base / "edit"),
                   mock.patch.object(mp, "doc_nhieu", side_effect=self._doc_nhieu)]
        for p in self._p:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "T", "platform": "Bilibili", "size": 7, "duration": DAI,
                          "rel": "Bilibili/K/v.mp4", "ext": "mp4", "added_at": "2026-10-01T10:00:00"}])
        self.ocr_goi: list = []
        self.lo_goi: list = []
        self.ocr_chu = {0: "大家好朋友", 1: "这是第二句话", 2: "第三句话来了", 3: "最后一句话了"}

    def _doc_nhieu(self, cac_duong, co_dinh=None, cap=()):
        self.lo_goi.append(len(cac_duong))
        if co_dinh is not None:
            self.assertEqual(co_dinh.ndim, 2, "mặt nạ chữ cố định theo cỡ ảnh dải")
        return [self._ocr(d) if d else "" for d in cac_duong]

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        self._tmp.cleanup()

    def _ocr(self, duong):
        so = int(Path(duong).stem.split("-")[-1])
        self.ocr_goi.append(so)
        return self.ocr_chu.get(so, "")

    def chay(self, ask, tiep=None, cach=mp.CACH_META, lo=2):
        with mock.patch.object(mp, "LO_MOC", lo), mock.patch.object(meta_web, "ask_video", side_effect=ask), \
                mock.patch.object(meta_web, "hoi_tiep", side_effect=tiep or (lambda *a, **k: self.fail("không được viết tiếp"))):
            return mp.run({}, lib.get_item("a1"), "zh", cach)

    def test_meta_dien_theo_moc_cho_khong_xac_dinh_va_bo_sot_thi_ocr(self):
        gui = {}

        def ask(path, prompt, job, do_dai=None):
            gui["file"], gui["prompt"] = Path(path).name, prompt
            return "trang cũ 9 | không phải của lô này\n" + prompt + "\n1 | 你好啊朋友\n2 | (không xác định)"

        def tiep(prompt, job, do_dai=None, nhan=None):
            gui["tiep"], gui["nhan"] = prompt, nhan
            return prompt + "\n3 | 第三句话来啦"                         # số 4 bị bỏ sót
        res = self.chay(ask, tiep)
        self.assertEqual(gui["file"], "meta-nhe.mp4", "gửi bản nhẹ (hình đen + giọng) như Meta AI nghe thường")
        self.assertRegex(gui["prompt"], r"#1 (0\.9|1\.0|1\.1)s-2\.\ds\n#2 2\.\ds-")
        self.assertIn("Same video", gui["tiep"])
        self.assertEqual(gui["nhan"], "Meta AI đang điền chữ theo mốc: lô 2/2", "lô sau không ghi nhầm là 'viết tiếp phần lời còn thiếu'")
        self.assertEqual(res["by"], "moc:meta")
        self.assertEqual([c[2] for c in res["cues"]], ["你好啊朋友", "这是第二句话", "第三句话来啦", "最后一句话了"])
        for (a, b, _x), c in zip(CAU, res["cues"]):
            self.assertAlmostEqual(c[0], a, delta=0.15)
            self.assertAlmostEqual(c[0] + c[1], b, delta=0.15, msg="mốc lấy từ phụ đề trên hình, không từ Meta")
        self.assertEqual(sorted(set(self.ocr_goi) - {0, 2}), [1, 3], "chỉ OCR câu không xác định và câu bị bỏ sót (ngoài vài câu đối chiếu)")
        self.assertIn("2 câu Meta không xác định", res["ghi_chu"])
        self.assertIn("Meta AI điền 2/4 câu", res["ghi_chu"], "đo được Meta đóng góp bao nhiêu (lần chạy thật đầu tiên không biết được)")
        self.assertEqual(lib.cues_by("a1"), "moc:meta")
        tho = lib.get_checkpoint("a1", mp.DIEM_DUNG_THO, mp._khoa_dai(lib.get_item("a1"), DAI, mp.tim_dai(str(self.root / "Bilibili/K/v.mp4"), W, H, DAI)))
        self.assertEqual(sorted(tho["lo"]), ["0", "1"], "câu trả lời thô của từng lô được GIỮ sau khi xong")
        self.assertIn("1 | 你好啊朋友", tho["lo"]["0"])
        self.assertNotIn("trang cũ", tho["lo"]["0"], "chỉ phần sau mã ref của đúng tin đó")

    def test_lo_meta_dien_lech_moc_thi_ca_lo_dung_ocr(self):
        def ask(path, prompt, job, do_dai=None):
            return prompt + "\n1 | 既然不欢迎那我走\n2 | 等一下小兄弟\n3 | 毕竟大家不认识\n4 | 我提个折中方案"
        res = self.chay(ask, lo=4)
        self.assertEqual([c[2] for c in res["cues"]], ["大家好朋友", "这是第二句话", "第三句话来了", "最后一句话了"])
        self.assertIn("lệch mốc", res["ghi_chu"])
        self.assertIn("Meta AI điền 0/4 câu", res["ghi_chu"])

    def test_meta_loi_thi_phan_con_lai_ocr_khong_bao_loi(self):
        def ask(path, prompt, job, do_dai=None):
            raise meta_web.MetaWebError("Meta AI không trả lời xong sau 15 phút.")
        res = self.chay(ask)
        self.assertEqual(len(res["cues"]), 4)
        self.assertIn("Meta AI lỗi giữa chừng", res["ghi_chu"])

    def test_khong_tao_duoc_ban_nhe_thi_ocr_khong_bao_loi(self):
        from backend.phu_de.services import phu_de_meta
        with mock.patch.object(phu_de_meta, "_prepare", side_effect=RuntimeError("Không tạo được bản nhẹ để gửi Meta AI: không có luồng tiếng")):
            res = self.chay(lambda *a, **k: self.fail("không có bản nhẹ thì không hỏi Meta"))
        self.assertEqual(len(res["cues"]), 4)
        self.assertIn("bản nhẹ", res["ghi_chu"])

    def test_cach_ocr_khong_hoi_meta(self):
        res = self.chay(lambda *a, **k: self.fail("cách OCR không hỏi Meta AI"), cach=mp.CACH_OCR)
        self.assertEqual((res["by"], len(res["cues"])), ("moc:ocr", 4))
        self.assertEqual(sorted(self.ocr_goi), [0, 1, 2, 3])
        self.assertEqual(self.lo_goi, [4], "đọc cả lô một lần, không từng câu")

    def test_cach_ocr_doc_theo_lo_va_doi_phon_the(self):
        self.ocr_chu[1] = "這是第二句話"                              # bộ nhận dạng trả phồn thể cho một câu của video giản thể
        with mock.patch.object(mp, "LO_DOC", 3):
            res = self.chay(lambda *a, **k: self.fail("cách OCR không hỏi Meta AI"), cach=mp.CACH_OCR)
        self.assertEqual(self.lo_goi, [3, 1])
        self.assertEqual([c[2] for c in res["cues"]], ["大家好朋友", "这是第二句话", "第三句话来了", "最后一句话了"])

    def test_huy_giua_chung_giu_moc_da_cat_lan_sau_khong_cat_lai(self):
        def ask(path, prompt, job, do_dai=None):
            raise RuntimeError("Đã huỷ")
        with self.assertRaises(RuntimeError):
            self.chay(ask)
        with mock.patch.object(mp, "cat_moc", side_effect=AssertionError("đã có mốc lưu ở điểm dừng, không cắt lại")):
            res = self.chay(lambda path, prompt, job, do_dai=None: prompt + "\n1 | 一\n2 | 二", lambda prompt, job, do_dai=None, nhan=None: prompt + "\n3 | 三\n4 | 四")
        self.assertEqual([c[2] for c in res["cues"]], ["一", "二", "三", "四"])

    def test_bao_tien_do_phan_may_tu_lam_sau_khi_meta_tra_loi(self):
        """17/11/2026, người dùng: "chưa show phần xử lý hệ thống sau khi Meta trích xuất xong". Sau câu trả lời của Meta, máy đọc câu mẫu để kiểm rồi đọc lại tại máy
        các câu Meta không điền được: hai việc này phải có chữ tiến độ riêng, không được nằm dưới dòng chờ Meta AI."""
        class GhiLai(dict):
            def __init__(self):
                super().__init__()
                self.cac_chu: list = []

            def __setitem__(self, k, v):
                super().__setitem__(k, v)
                if k == "stage":
                    self.cac_chu.append(v)
        job = GhiLai()

        def ask(path, prompt, job, do_dai=None):                      # cả lô điền lệch mốc: phải đọc lại cả 4 câu tại máy
            job["stage"] = "Meta AI đang nghe video..."
            return prompt + "\n1 | 既然不欢迎那我走\n2 | 等一下小兄弟\n3 | 毕竟大家不认识\n4 | 我提个折中方案"
        with mock.patch.object(mp, "LO_MOC", 4), mock.patch.object(meta_web, "ask_video", side_effect=ask):
            res = mp.run(job, lib.get_item("a1"), "zh", mp.CACH_META)
        self.assertIn("Meta AI điền 0/4 câu", res["ghi_chu"])
        sau_meta = job.cac_chu[job.cac_chu.index("Meta AI đang nghe video..."):]
        doi_chieu = [c for c in sau_meta if c.startswith("Đối chiếu chữ Meta AI")]
        self.assertEqual(doi_chieu[-1], "Đối chiếu chữ Meta AI với 4 câu mẫu máy tự đọc: lô 1/1 · Meta điền 4/4 câu · 1 lô lệch mốc")
        self.assertIn("Máy tự đọc chữ phụ đề cho câu Meta AI không điền được hoặc lô lệch mốc: 4/4 câu", sau_meta)
        self.assertEqual(sau_meta[-1], "Đang bỏ chữ đọc nhầm lặp lại và lưu lời gốc...")
        from backend.giong_noi.services import long_tieng
        self.assertEqual(len({long_tieng._khoa_giai_doan(c) for c in doi_chieu}), 1, "mọi lô gộp thành MỘT giai đoạn ở trang Kết quả")

    def test_huy_trong_luc_may_doc_lai_thi_dung_khong_luu(self):
        """Trước 17/11/2026 vòng đọc lại tại máy (cả chục phút ở video dài) không kiểm nút Huỷ."""
        def ask(path, prompt, job, do_dai=None):
            job["cancel"] = True                                      # người dùng bấm Huỷ ngay sau khi Meta trả lời
            return prompt + "\n1 | 既然不欢迎那我走\n2 | 等一下小兄弟\n3 | 毕竟大家不认识\n4 | 我提个折中方案"
        with mock.patch.object(mp, "LO_MOC", 4), mock.patch.object(meta_web, "ask_video", side_effect=ask), self.assertRaises(RuntimeError):
            mp.run({}, lib.get_item("a1"), "zh", mp.CACH_META)
        self.assertIsNone(lib.get_cues("a1"), "huỷ thì không lưu lời gốc")

    def test_video_khong_co_phu_de_cung_bao_khong_co_phu_de(self):
        tao_video(self.root / "Bilibili/K/v.mp4", co_phu_de=False)
        with self.assertRaises(mp.KhongCoPhuDe):
            self.chay(lambda *a, **k: self.fail("không có phụ đề thì không hỏi Meta"))

    def test_cau_bu_o_cho_trong_gop_vao_loi_goc_va_luu_cung_diem_dung(self):
        """30/11/2026: câu bù ở chỗ trống (kiểu chữ bộ dò không nhận) vào lời gốc đúng thứ tự; câu bù trùng câu liền kề (mép câu còn mờ) và chú thích bị bỏ."""
        bu = [{"tu": 4.1, "den": 4.9, "chu": "补上的一句"}, {"tu": 6.3, "den": 6.8, "chu": "第三句话来了"}]
        goi: list = []

        def bu_gia(cau, mau, tong, co_dinh=None, job=None, giua=None, can_chu_han=False):
            goi.append((len(cau), can_chu_han, giua is not None))
            return bu
        with mock.patch.object(mp, "bu_cho_trong", side_effect=bu_gia):
            res = self.chay(lambda *a, **k: self.fail("cách OCR không hỏi Meta AI"), cach=mp.CACH_OCR)
        self.assertEqual(goi, [(4, True, True)], "kiểm chỗ trống ngay sau khi cắt mốc, với các câu đã cắt; video tiếng Trung đòi chữ Hán, chữ phải canh giữa")
        self.assertEqual([c[2] for c in res["cues"]], ["大家好朋友", "这是第二句话", "补上的一句", "第三句话来了", "最后一句话了"])
        self.assertAlmostEqual(res["cues"][2][0], 4.1)
        self.assertIn("bù 1 câu ở chỗ trống", res["ghi_chu"], "câu bù giống câu liền kề (第三句话来了) là mép câu đó, không thêm")

    def test_chay_lai_dung_cau_bu_da_luu_khong_kiem_lai(self):
        def ask(path, prompt, job, do_dai=None):
            raise RuntimeError("Đã huỷ")
        with mock.patch.object(mp, "bu_cho_trong", return_value=[{"tu": 4.1, "den": 4.9, "chu": "补上的一句"}]), self.assertRaises(RuntimeError):
            self.chay(ask)
        with mock.patch.object(mp, "cat_moc", side_effect=AssertionError("đã có mốc lưu ở điểm dừng, không cắt lại")), \
                mock.patch.object(mp, "bu_cho_trong", side_effect=AssertionError("câu bù đã lưu cùng mốc, không kiểm lại")):
            res = self.chay(lambda *a, **k: self.fail("cách OCR không hỏi Meta AI"), cach=mp.CACH_OCR)
        self.assertIn("补上的一句", [c[2] for c in res["cues"]])


KIEU_VIDEO = {"trang_den": ("white", "black"), "trang_hong": ("white", (235, 100, 150)), "vang_den": ((255, 230, 0), "black")}
# (từ giây, tới giây, chữ, kiểu): lời hai người hai kiểu chữ như video thật (chữ trắng viền đen / trắng viền hồng) và một câu vàng viền đen, cùng một dải
CAU_KIEU = [(1.0, 2.5, "HELLO THERE FRIEND", "trang_den"), (2.5, 4.0, "PINK OUTLINE LINE", "trang_hong"), (5.0, 6.2, "YELLOW WORDS", "vang_den"),
            (7.0, 9.0, "THE FOURTH SENTENCE", "trang_den")]


def tao_video_kieu(duong: Path, cac_cau=CAU_KIEU) -> None:
    """Như `tao_video` nhưng mỗi câu một kiểu chữ (`KIEU_VIDEO`), không có logo."""
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(11)
    nen = np.zeros((H, W, 3), np.uint8)
    nen[..., 2] = np.linspace(40, 120, W, dtype=np.uint8)[None, :]
    nen[..., 1] = np.linspace(20, 60, H, dtype=np.uint8)[:, None]
    f = _font(26)
    p = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS_VIDEO), "-i", "-",
                          "-c:v", "libx264", "-g", "5", "-crf", "18", "-pix_fmt", "yuv420p", str(duong)], stdin=subprocess.PIPE)
    for i in range(int(DAI * FPS_VIDEO)):
        t = i / FPS_VIDEO
        anh = Image.fromarray(np.clip(nen.astype(np.int16) + rng.integers(-12, 12, nen.shape), 0, 255).astype(np.uint8))
        for a, b, chu, kieu in cac_cau:
            if a <= t < b:
                fill, vien = KIEU_VIDEO[kieu]
                ImageDraw.Draw(anh).text((W // 2, 322), chu, font=f, fill=fill, stroke_width=3, stroke_fill=vien, anchor="mm")
        p.stdin.write(np.asarray(anh).tobytes())
    p.stdin.close()
    p.wait()


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class NhieuKieuChuTest(unittest.TestCase):
    """30/11/2026, người dùng: "nếu khác dạng ví dụ màu khác hoặc font chữ khác thì máy không cut được dẫn đến thiếu phụ đề". ffmpeg + numpy THẬT."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.thu_muc = Path(cls._tmp.name)
        cls.video = cls.thu_muc / "kieu.mp4"
        tao_video_kieu(cls.video)
        cls.dai = mp.tim_dai(str(cls.video), W, H, DAI)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_hoc_cap_mau_va_cat_du_cau_khac_mau(self):
        self.assertIsNotNone(self.dai)
        self.assertTrue(self.dai["cap"], "học được cặp màu ngoài trắng viền đen")
        cau = mp.cat_moc(str(self.video), W, H, self.dai, self.thu_muc / "moi", DAI, {})
        self.assertEqual(len(cau), len(CAU_KIEU), cau)
        for (a, b, _chu, _k), c in zip(CAU_KIEU, cau):
            self.assertAlmostEqual(c["tu"], a, delta=0.15)
            self.assertAlmostEqual(c["den"], b, delta=0.15)

    def test_khong_co_cap_hoc_duoc_thi_mat_cau_khac_mau_nhu_loi_cu(self):
        """Bộ dò cũ (chỉ trắng viền đen): câu trắng viền hồng và câu vàng bị bỏ sót, đúng lỗi người dùng gặp."""
        cau = mp.cat_moc(str(self.video), W, H, dict(self.dai, cap=[]), self.thu_muc / "cu", DAI, {})
        self.assertEqual(len(cau), 2, cau)

    def test_cat_dong_doc_duoc_dong_chu_trang_vien_hong(self):
        cau = mp.cat_moc(str(self.video), W, H, self.dai, self.thu_muc / "dong", DAI, {})
        from PIL import Image
        anh = np.asarray(Image.open(cau[1]["anh"]).convert("RGB"))
        self.assertEqual(mp.cat_dong(anh), [], "không có cặp màu thì không cắt được dòng (rơi xuống doc_anh chậm)")
        self.assertEqual(len(mp.cat_dong(anh, None, self.dai["cap"])), 1)

    def test_kiem_cho_trong_bu_cau_kieu_chu_khong_nhan_ra(self):
        """Lưới an toàn: bộ dò KHÔNG nhận câu vàng (không có cặp học được), chỗ trống 4,0-7,0 giây có mẫu; OCR (giả: thấy điểm vàng là đọc ra chữ) bù đúng mốc."""
        mau: list = []
        cau = mp.cat_moc(str(self.video), W, H, dict(self.dai, cap=[]), self.thu_muc / "trong", DAI, {}, mau_trong=mau)
        self.assertTrue(any(5.0 < t < 6.2 for t, _d in mau), "có mẫu lúc câu vàng hiện")
        self.assertTrue(all(not (c["tu"] < t < c["den"]) for t, _d in mau for c in cau), "mẫu chỉ lấy lúc không có câu nào")

        def doc_gia(duong, co_dinh=None, giua=None):
            from PIL import Image
            a = np.asarray(Image.open(duong).convert("RGB")).astype(int)
            vang = ((a[..., 0] > 200) & (a[..., 1] > 180) & (a[..., 2] < 90)).sum()
            return "黄色的字" if vang > 50 else ""
        with mock.patch.object(mp, "_doc_mau", side_effect=doc_gia):
            bu = mp.bu_cho_trong(cau, mau, DAI, None, {})
        self.assertEqual([c["chu"] for c in bu], ["黄色的字"])
        self.assertAlmostEqual(bu[0]["tu"], 5.0, delta=mp.BUOC_BU / mp.FPS)
        self.assertAlmostEqual(bu[0]["den"], 6.2, delta=mp.BUOC_BU / mp.FPS)


class ChoTrongTest(unittest.TestCase):
    """Kiểm chỗ trống (`cho_trong`, `bu_cho_trong`, `_co_net`, `_doc_mau`) bằng mẫu và OCR giả."""

    def test_cho_trong_tu_khoang_trong_tro_len_ke_ca_dau_cuoi(self):
        cau = [{"tu": 2.0, "den": 3.0}, {"tu": 3.5, "den": 5.0}, {"tu": 8.0, "den": 9.0}]
        self.assertEqual(mp.cho_trong(cau, 12.0), [(0.0, 2.0), (5.0, 8.0), (9.0, 12.0)], "khoảng 3,0-3,5 ngắn hơn KHOANG_TRONG")

    def _bu(self, doc: dict, mau_t: list, cau=None, tong=10.0, can_chu_han=False):
        mau = [(t, f"m-{t}") for t in mau_t]
        with mock.patch.object(mp, "_doc_mau", side_effect=lambda d, co_dinh=None, giua=None: doc.get(float(d.split("-")[1]), "")):
            return mp.bu_cho_trong(cau or [], mau, tong, None, {}, can_chu_han=can_chu_han)

    def test_mau_lien_nhau_cung_chu_gop_mot_cau(self):
        bu = self._bu({2.0: "你好啊", 2.5: "你好啊！", 3.0: "你好", 3.5: "", 4.0: "再见了朋友"}, [2.0, 2.5, 3.0, 3.5, 4.0])
        self.assertEqual([(c["tu"], c["den"], c["chu"]) for c in bu], [(1.75, 3.25, "你好啊！"), (3.75, 4.25, "再见了朋友")], "lấy lần đọc dài nhất")

    def test_mau_sat_cau_da_cat_va_chu_thich_bi_bo(self):
        cau = [{"tu": 0.0, "den": 2.0}, {"tu": 6.0, "den": 7.0}]
        bu = self._bu({2.1: "边缘", 4.0: "*抢", 5.0: "真的话"}, [2.1, 4.0, 5.0], cau)
        self.assertEqual([c["chu"] for c in bu], ["真的话"], "mẫu cách câu đã cắt dưới CACH_CAU bỏ; chú thích '*抢' không phải lời nói")

    def test_mau_khong_lien_nhau_thi_hai_cau(self):
        bu = self._bu({2.0: "一样的话", 3.0: "一样的话"}, [2.0, 3.0])
        self.assertEqual(len(bu), 2, "giữa hai mẫu thiếu một mẫu (không có nét / đọc rỗng): hai câu")

    def test_video_tieng_trung_bo_chu_canh_nen_khong_co_chu_han(self):
        bu = self._bu({2.0: "EASY TO BUILD", 3.0: "00:00:19 3..2..1", 5.0: "开不了"}, [2.0, 3.0, 5.0], can_chu_han=True)
        self.assertEqual([c["chu"] for c in bu], ["开不了"])

    def test_mau_giong_het_mau_truoc_thi_dung_lai_ket_qua_doc(self):
        """Cảnh tĩnh: video trẻ em thật có 1013 mẫu chỗ trống, đọc hết mất 112 giây."""
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            mau = []
            for k, t in enumerate([2.0, 2.5, 3.0, 4.0]):
                duong = Path(td) / f"m-{t}.png"
                Image.fromarray(anh_dai(["SAME"] if k < 3 else ["OTHER TEXT HERE"])).save(duong)
                mau.append((t, str(duong)))
            doc = mock.Mock(side_effect=["一样的话", "别的话呢"])
            with mock.patch.object(mp, "_doc_mau", doc):
                bu = mp.bu_cho_trong([], mau, 10.0, None, {})
        self.assertEqual(doc.call_count, 2, "ba mẫu đầu giống hệt nhau: chỉ đọc một lần; mẫu 4,0 cách quá một bước nên đọc")
        self.assertEqual([(c["tu"], c["den"], c["chu"]) for c in bu], [(1.75, 3.25, "一样的话"), (3.75, 4.25, "别的话呢")])

    def test_qua_nhieu_mau_thi_gian_buoc_lay_mau_van_gop_cau(self):
        """Chi phí có trần (video không có phụ đề, cảnh nhiều màu): 40 mẫu, trần 10 thì đọc 1/4 số mẫu, các mẫu cách 2 giây vẫn gộp thành một câu."""
        mau = [(round(2.0 + 0.5 * k, 2), f"m-{round(2.0 + 0.5 * k, 2)}") for k in range(40)]
        doc = mock.Mock(return_value="一样的话")
        with mock.patch.object(mp, "MAU_TOI_THIEU", 10), mock.patch.object(mp, "MAU_MOI_GIAY", 0.0), mock.patch.object(mp, "_doc_mau", doc):
            bu = mp.bu_cho_trong([], mau, 30.0, None, {})
        self.assertEqual(doc.call_count, 10)
        self.assertEqual([(c["tu"], c["den"]) for c in bu], [(1.0, 21.0)], "đọc mẫu 2,0 / 4,0 / ... / 20,0; mốc lệch tối đa nửa bước đã giãn (1 giây)")

    def test_mau_khong_co_net_thi_khoi_doc(self):
        phang = np.full((96, 640, 3), 120, np.uint8)
        self.assertFalse(mp._co_net(phang, 0.004 * 640 * 96))
        self.assertTrue(mp._co_net(anh_dai(["HELLO"]), 0.004 * 640 * 96))

    def test_doc_mau_bo_o_chu_tren_chu_co_dinh_va_diem_thap(self):
        anh = anh_dai(["HELLO"], logo=True)
        co_dinh = mp.mat_na_chu(anh_dai([], chi_logo=True))
        kq = SimpleNamespace(boxes=np.array([[[250, 55], [390, 55], [390, 85], [250, 85]], [[575, 60], [605, 60], [605, 80], [575, 80]],
                                             [[100, 10], [200, 10], [200, 30], [100, 30]]], float),
                             txts=("你好你好", "电视台标", "噪声噪声"), scores=(0.95, 0.95, 0.2))
        with tempfile.TemporaryDirectory() as td:
            from PIL import Image
            duong = Path(td) / "m.jpg"
            Image.fromarray(anh).save(duong)
            with mock.patch.object(mp.chinh_gio_ocr, "_ocr", return_value=lambda arr, **kw: kq):
                self.assertEqual(mp._doc_mau(str(duong), co_dinh), "你好你好", "ô chữ trên logo cố định và ô độ tin thấp bị bỏ")
                self.assertEqual(mp._doc_mau(str(duong)), "你好你好电视台标")
                self.assertEqual(mp._doc_mau(str(duong), None, (320, 80)), "你好你好", "chữ lệch xa tâm khung (biển hiệu, logo ở góc) không phải phụ đề")
                self.assertEqual(mp._giua_dai({"x0": 0.25, "x1": 0.75}, 640), (320.0, mp.LECH_GIUA / 0.5 * 640))


class GatherCuesMocTest(unittest.TestCase):
    """`quy_trinh.gather_cues`: lời theo mốc đứng TRƯỚC các nguồn nghe; không có phụ đề cứng hay lỗi thì rơi xuống Meta AI nghe như cũ."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name) / "kho"
        (root / "Bilibili/K").mkdir(parents=True)
        (root / "Bilibili/K/v.mp4").write_bytes(b"x")
        ps = [mock.patch.object(lib, "LIBRARY_DIR", root), mock.patch.object(lib, "INDEX_FILE", root / "index.json"), mock.patch.object(lib, "_index_cache", None),
              mock.patch.dict(os.environ, {"LOI_GOC_MOC_PHU_DE": "1", "LOI_GOC_MOC_OCR": "0", "LOI_GOC_META_NGHE": "1", "LOI_GOC_GROK_NGHE": "0",
                                           "LOI_GOC_QWEN_NGHE": "0", "LOI_GOC_OCR_AI": "0", "LOI_GOC_DEEPSEEK_CUOI": "0"}),
              mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": "x"}),
              mock.patch.object(quy_trinh.grok_web, "da_dang_nhap", return_value=False), mock.patch.object(quy_trinh.grok_web, "dang_het_luot", return_value=False),
              mock.patch.object(quy_trinh.qwen_web, "da_dang_nhap", return_value=False), mock.patch.object(quy_trinh, "_stt_ready", return_value=False),
              mock.patch.object(quy_trinh.chat_web, "enabled", return_value=False)]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "T", "platform": "Bilibili", "size": 1, "duration": 90.0,
                          "rel": "Bilibili/K/v.mp4", "ext": "mp4", "added_at": "2026-10-01T10:00:00"}])
        self.cach: list = []

    def moc(self, ket_qua=None, loi=None):
        def run(job, item, lang, cach):
            self.cach.append(cach)
            if loi:
                raise loi
            return ket_qua
        p = mock.patch.object(quy_trinh.moc_phu_de, "run", side_effect=run)
        p.start()
        self.addCleanup(p.stop)

    def meta(self):
        p = mock.patch.object(quy_trinh, "_transcribe_meta", return_value=("zh", [[0.0, 2.0, "meta"]], "meta"))
        p.start()
        self.addCleanup(p.stop)

    def test_mac_dinh_may_tu_doc_chu_theo_moc(self):
        """20/11/2026: Meta AI điền lệch mốc gần hết ở lần chạy thật đầu, OCR theo lô nhanh hơn cả Meta lúc tốt nhất: mặc định máy tự đọc chữ."""
        self.moc({"lang": "zh", "cues": [[1.0, 1.5, "你好"]], "by": "moc:ocr", "ghi_chu": "1 câu phụ đề"})
        os.environ.pop("LOI_GOC_MOC_OCR")
        with mock.patch.object(nguon_loi_goc, "CONFIG_FILE", Path(self._tmp.name) / "loi_goc.json"):
            ghi = {"steps": []}
            _c, _l, by = quy_trinh.gather_cues(lib.get_item("a1"), "zh", ghi=ghi)
        self.assertEqual((by, self.cach), ("moc:ocr", ["ocr"]))
        self.assertIn("máy tự đọc chữ", {x["key"]: x for x in ghi["steps"]}["src:moc"]["name"])

    def test_tat_ocr_thi_meta_dien_chu_theo_moc(self):
        self.moc({"lang": "zh", "cues": [[1.0, 1.5, "你好"]], "by": "moc:meta", "ghi_chu": "1 câu phụ đề"})
        self.meta()
        ghi = {"steps": []}
        cues, lang, by = quy_trinh.gather_cues(lib.get_item("a1"), "zh", ghi=ghi)
        self.assertEqual((cues, lang, by, self.cach), ([[1.0, 1.5, "你好"]], "zh", "moc:meta", ["meta"]))
        b = {x["key"]: x for x in ghi["steps"]}["src:moc"]
        self.assertEqual(b["status"], "done")
        self.assertIn("Meta AI điền chữ", b["name"])

    def test_cong_tac_ocr_hoac_meta_chua_dang_nhap_thi_may_tu_doc_chu(self):
        self.moc({"lang": "zh", "cues": [[1.0, 1.5, "你好"]], "by": "moc:ocr"})
        with mock.patch.dict(os.environ, {"LOI_GOC_MOC_OCR": "1"}):
            quy_trinh.gather_cues(lib.get_item("a1"), "zh")
        with mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": None}):
            quy_trinh.gather_cues(lib.get_item("a1"), "zh")
        self.assertEqual(self.cach, ["ocr", "ocr"])

    def test_khong_co_phu_de_cung_hoac_loi_thi_nghe_bang_meta_nhu_cu(self):
        self.moc(loi=quy_trinh.moc_phu_de.KhongCoPhuDe("Không thấy phụ đề in trên hình"))
        self.meta()
        ghi = {"steps": []}
        cues, _l, by = quy_trinh.gather_cues(lib.get_item("a1"), "zh", ghi=ghi)
        self.assertEqual((by, cues), ("meta", [[0.0, 2.0, "meta"]]))
        self.assertEqual({x["key"]: x for x in ghi["steps"]}["src:moc"]["status"], "skip")
        self.cach.clear()
        quy_trinh.moc_phu_de.run.side_effect = RuntimeError("ffmpeg hỏng")
        ghi = {"steps": []}
        _c, _l, by = quy_trinh.gather_cues(lib.get_item("a1"), "zh", ghi=ghi)
        self.assertEqual(by, "meta")
        self.assertIn("ffmpeg hỏng", {x["key"]: x for x in ghi["steps"]}["src:moc"]["detail"])

    def test_cong_tac_tat_thi_khong_cat_moc(self):
        self.moc(loi=AssertionError("công tắc tắt thì không được gọi"))
        self.meta()
        with mock.patch.dict(os.environ, {"LOI_GOC_MOC_PHU_DE": "0"}):
            _c, _l, by = quy_trinh.gather_cues(lib.get_item("a1"), "zh")
        self.assertEqual((by, self.cach), ("meta", []))

    def test_huy_thi_khong_roi_xuong_nguon_khac(self):
        job = {"cancel": False}

        def run(*a, **k):
            job["cancel"] = True
            raise RuntimeError("Đã huỷ")
        p = mock.patch.object(quy_trinh.moc_phu_de, "run", side_effect=run)
        p.start()
        self.addCleanup(p.stop)
        p2 = mock.patch.object(quy_trinh, "_transcribe_meta", side_effect=AssertionError("huỷ thì không nghe tiếp"))
        p2.start()
        self.addCleanup(p2.stop)
        with self.assertRaises(RuntimeError):
            quy_trinh.gather_cues(lib.get_item("a1"), "zh", job=job)

    def test_cong_tac_mac_dinh_va_luu(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for k in ("LOI_GOC_MOC_PHU_DE", "LOI_GOC_MOC_OCR"):
                os.environ.pop(k, None)
            with mock.patch.object(nguon_loi_goc, "CONFIG_FILE", Path(self._tmp.name) / "loi_goc.json"):
                d = nguon_loi_goc.doc()
                self.assertEqual((d["moc_phu_de"], d["moc_ocr"]), (True, True), "mặc định: bật, máy tự đọc chữ (từ 20/11/2026)")
                d = nguon_loi_goc.ghi(moc_ocr=False)
                self.assertFalse(d["moc_ocr"])


if __name__ == "__main__":
    unittest.main()
