"""Chỉnh mốc giờ lời Meta AI theo phụ đề in trên hình (`chinh_gio_ocr`, 15/11/2026).

Ca thật: video 1:14:42, Meta AI chép đúng chữ nhưng mốc giờ trôi theo BẬC (0 tới giây ~1864, rồi +21, +55 ... +397 giây), mỗi bậc ở chỗ Meta để trống
lâu. Ở đây dựng lại đúng kiểu đó bằng chữ Hán ngẫu nhiên (mỗi dòng một chuỗi riêng) để kiểm ghép mốc neo và chỉnh mốc."""

import asyncio
import os
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.phu_de.services import chinh_gio_ocr as cg
from backend.phu_de.services import phu_de_meta as mt
from backend.ai.services import meta_web as mw
from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

FONT_TRUNG = Path(r"C:\Windows\Fonts\msyh.ttc")


def chuoi_han(n: int, dai: int = 8, hat: int = 1) -> list:
    r = random.Random(hat)
    return ["".join(chr(0x4E00 + r.randrange(20000)) for _ in range(dai)) for _ in range(n)]


def dung_ca_thu(so_dong: int = 60, buoc: float = 10.0, bac: dict | None = None, moi_khung: int = 3):
    """(dòng Meta [(mốc Meta, chữ, "")], giờ thật từng dòng, khung OCR giả [(giây thật, [chữ])]). `bac` = {chỉ số dòng: độ lệch cộng thêm từ dòng đó}:
    Meta để trống thêm đúng chừng đó giây trước dòng ấy (bậc nhảy nằm ở khoảng trống dài, như đã đo)."""
    bac = bac or {}
    chu = chuoi_han(so_dong)
    that = [10.0 + buoc * i for i in range(so_dong)]
    lech, meta = 0.0, []
    for i in range(so_dong):
        lech += bac.get(i, 0.0)
        meta.append((that[i] + lech, chu[i], ""))
    khung = [(that[i] + 2.0, [chu[i][1:7]]) for i in range(0, so_dong, moi_khung)]     # khung rơi vào giữa câu, OCR đọc được một đoạn của câu
    return meta, that, khung


class GhepNeoTest(unittest.TestCase):
    def test_chon_day_moc_nhat_quan_va_bo_cap_ghep_nham(self):
        meta, that, khung = dung_ca_thu(bac={30: 60.0})
        khung.append((95.0, [meta[50][1][:6]]))           # chữ của dòng 50 hiện nhầm ở giây 95 (cảnh nhắc lại câu): lệch vô lý, phải bị loại
        khung.sort()
        neo = cg.ghep_neo(khung, meta)
        lech = sorted({round(s - t) for t, s in neo})
        self.assertEqual(lech, [-2, 58], "chỉ hai mức lệch thật (khung ở giữa câu nên sớm 2 giây), cặp nhầm bị loại")
        self.assertEqual([s for _t, s in neo], sorted(s for _t, s in neo), "mốc Meta không giảm")
        self.assertEqual(len(neo), 20)

    def test_khong_co_chu_trung_thi_khong_co_moc_neo(self):
        meta, _that, _khung = dung_ca_thu()
        self.assertEqual(cg.ghep_neo([(12.0, chuoi_han(1, hat=99))], meta), [])
        self.assertEqual(cg.ghep_neo([], meta), [])


class ChinhMocTest(unittest.TestCase):
    def kiem(self, bac, so_dong=60, sai=2.0):           # Meta AI vốn chỉ chính xác ±1 đến 2 giây

        meta, that, khung = dung_ca_thu(so_dong=so_dong, bac=bac)
        moi, tt = cg.chinh_moc(meta, cg.ghep_neo(khung, meta))
        self.assertTrue(tt["chinh"])
        theo_chu = {c: g for g, c, _v in moi}
        for i, (_s, c, _v) in enumerate(meta):
            self.assertAlmostEqual(theo_chu[c], that[i], delta=sai, msg=f"dòng {i}")
        return moi, tt

    def test_bac_nhay_duoc_don_vao_khoang_trong_dai_cac_dong_gan_do_khong_bi_doi(self):
        """Chia tuyến tính theo khoảng trống làm dòng ngay trước bậc +60 giây lệch ~6 giây; trọng số bình phương thì dưới 2 giây."""
        _moi, tt = self.kiem({30: 60.0})
        self.assertEqual(tt["lech_cuoi"], 60.0)

    def test_nhieu_bac_tang_dan_nhu_video_that(self):
        self.kiem({20: 21.0, 35: 34.0, 50: 23.0, 70: 77.0, 90: 160.0}, so_dong=110)

    def test_lech_nho_hon_nguong_thi_giu_nguyen_moc_meta(self):
        meta, _that, khung = dung_ca_thu()
        moi, tt = cg.chinh_moc(meta, cg.ghep_neo(khung, meta))
        self.assertEqual([g for g, _c, _v in moi], [s for s, _c, _v in meta])

    def test_it_moc_neo_thi_khong_chinh(self):
        meta, _that, khung = dung_ca_thu(bac={30: 60.0})
        neo = cg.ghep_neo(khung, meta)[: cg.NEO_TOI_THIEU - 1]
        moi, tt = cg.chinh_moc(meta, neo)
        self.assertFalse(tt["chinh"])
        self.assertEqual(moi, meta)

    def test_ket_qua_tang_dan_va_khong_vuot_do_dai_video(self):
        meta, that, khung = dung_ca_thu(bac={30: 60.0})
        moi, _tt = cg.chinh_moc(meta, cg.ghep_neo(khung, meta), tong=500.0)
        gio = [g for g, _c, _v in moi]
        self.assertEqual(gio, sorted(gio))
        self.assertLessEqual(max(gio), 500.0)


@unittest.skipUnless(HAVE_FFMPEG and FONT_TRUNG.exists() and cg.co_the(), "cần ffmpeg, RapidOCR và font chữ Hán (msyh.ttc)")
class DocKhungThatTest(unittest.TestCase):
    """ffmpeg + RapidOCR THẬT: video 24 giây, ba cảnh 8 giây, mỗi cảnh một dòng phụ đề chữ Hán ở đáy."""

    def test_doc_dung_chu_va_dung_gio(self):
        from PIL import Image, ImageDraw, ImageFont
        tam = Path(tempfile.mkdtemp())
        try:
            cau = ["实际上他是帮贺先生做事的", "然后自己去码头找个集装箱躲起来", "我们要去开拓海外市场了"]
            font = ImageFont.truetype(str(FONT_TRUNG), 46)
            for i, c in enumerate(cau):
                anh = Image.new("RGB", (1280, 720), (40, 60, 80))
                ve = ImageDraw.Draw(anh)
                w = ve.textlength(c, font=font)
                ve.text(((1280 - w) / 2, 640), c, font=font, fill="white", stroke_width=3, stroke_fill="black")
                anh.save(tam / f"{i}.png")
            ds = tam / "ds.txt"
            ds.write_text("".join(f"file '{i}.png'\nduration 8\n" for i in range(3)) + "file '2.png'\n", encoding="utf-8")
            video = tam / "v.mp4"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(ds), "-r", "25", "-g", "25",
                            "-pix_fmt", "yuv420p", "-c:v", "libx264", str(video)], check=True, cwd=tam)
            with mock.patch.dict(os.environ, {"META_CHINH_GIO_OCR": "1"}):
                khung = cg.doc_khung(str(video), 24.0)
            gio_theo_cau = {}
            for t, cac in khung:
                for i, c in enumerate(cau):
                    if any(cg.chu_han(c)[:5] in x or x in cg.chu_han(c) for x in cac):
                        gio_theo_cau.setdefault(i, []).append(t)
            self.assertEqual(sorted(gio_theo_cau), [0, 1, 2], f"đọc được cả ba câu: {khung}")
            for i, ds_gio in gio_theo_cau.items():            # cảnh cuối kéo tới hết video (concat lặp ảnh cuối)
                self.assertTrue(all(8 * i - 0.1 <= t and (i == 2 or t < 8 * (i + 1)) for t in ds_gio), (i, ds_gio))
        finally:
            shutil.rmtree(tam, ignore_errors=True)


class DocNenGia:
    def __init__(self, khung=None, loi=None):
        self.khung, self.loi, self.da_dung = khung or [], loi, False

    def ket_qua(self, cho=0, kiem_tra_huy=None):
        if kiem_tra_huy:
            kiem_tra_huy()
        if self.loi:
            raise self.loi
        return self.khung

    def dung(self):
        self.da_dung = True


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class MetaRunChinhGioTest(DubEnvCase):
    """`phu_de_meta.run`: câu trả lời đầu của Meta AI được chỉnh giờ theo phụ đề trước khi đánh giá độ phủ và lưu."""

    TONG = 4500.0

    def setUp(self):
        super().setUp()
        self._p = [mock.patch.object(mt, "THU_MUC_BIEN_TAP", self.base / "edit"),
                   mock.patch.object(mt, "_do_file", return_value={"duration": self.TONG, "has_video": True, "has_audio": True}),
                   mock.patch.object(mt, "_doc_muc_db", return_value=None)]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        super().tearDown()

    def chay(self, doc_nen, so_dong=448, bac=None):
        meta, that, khung = dung_ca_thu(so_dong=so_dong, bac=bac if bac is not None else {200: 120.0, 300: 180.0})
        tra_loi = "\n".join(f"{s:.1f} | {c}" for s, c, _v in meta)
        nen = doc_nen(khung) if callable(doc_nen) else doc_nen
        with mock.patch.object(mw, "ask_video", lambda *a, **k: tra_loi), mock.patch.object(mt.chinh_gio_ocr, "bat_dau_doc", return_value=nen):
            job = {}
            res = mt.run(job, mt.lib.get_item("a1"), "zh")
        return res, meta, that, nen, job

    def test_cau_tra_loi_troi_6_phut_duoc_chinh_ve_gio_that_roi_moi_luu(self):
        res, meta, that, nen, _job = self.chay(DocNenGia)
        self.assertEqual(res["by"], "meta")
        theo_chu = {c[2]: c[0] for c in res["cues"]}
        for i in (0, 199, 200, 250, 299, 300, 447):
            self.assertAlmostEqual(theo_chu[meta[i][1]], that[i], delta=1.0, msg=f"dòng {i}")
        self.assertLessEqual(res["cues"][-1][0], self.TONG, "không còn dòng nào nằm sau cuối video")
        self.assertTrue(nen.da_dung, "luồng đọc khung luôn được báo dừng")
        self.assertEqual(mt.lib.cues_by("a1"), "meta")

    def test_khong_co_phu_de_hay_loi_doc_khung_thi_giu_nguyen_moc_meta(self):
        for nen in (DocNenGia([]), DocNenGia(loi=ValueError("hỏng")), None):
            mt.lib.clear_cues("a1")
            res, meta, _that, _nen, _job = self.chay(nen, bac={})
            self.assertEqual([c[0] for c in res["cues"]], [s for s, _c, _v in meta])

    def test_huy_trong_luc_cho_doc_khung_thi_dung_han(self):
        meta, _that, khung = dung_ca_thu(so_dong=448)
        tra_loi = "\n".join(f"{s:.1f} | {c}" for s, c, _v in meta)
        nen = DocNenGia(khung)
        job = {}

        def hoi(*a, **k):
            job["cancel"] = True                       # người dùng bấm huỷ trong lúc chờ Meta AI
            return tra_loi
        with mock.patch.object(mw, "ask_video", hoi), mock.patch.object(mt.chinh_gio_ocr, "bat_dau_doc", return_value=nen):
            with self.assertRaises(RuntimeError):
                mt.run(job, mt.lib.get_item("a1"), "zh")
        self.assertTrue(nen.da_dung)
        self.assertIsNone(mt.lib.get_cues("a1"))


class LuuLoiGocRouteTest(DubEnvCase):
    """PUT /api/library/{id}/cues: ghi lời gốc QUA server (chỉ mục Kho nằm trong bộ nhớ server)."""

    def goi(self, item_id, **body):
        from backend.kho_video.models.kho import LibraryCues
        from backend.kho_video.routes.kho import api_library_cues_put
        return asyncio.run(api_library_cues_put(item_id, LibraryCues(**body)))

    def test_luu_va_doc_lai_dung_nguon(self):
        kq = self.goi("a1", lang="zh", cues=[[5, 2, "再见"], [1.5, 2, "你好"]], by="meta")
        self.assertEqual({k: kq[k] for k in ("ok", "count", "by")}, {"ok": True, "count": 2, "by": "meta"})
        self.assertEqual(mt.lib.get_cues("a1"), ("zh", [[1.5, 2.0, "你好"], [5.0, 2.0, "再见"]]))
        self.assertEqual(mt.lib.cues_by("a1"), "meta")

    def test_luu_xong_thi_trang_ket_qua_het_hien_loi_cu_cua_buoc_loi_goc(self):
        """15/11/2026, người dùng: "kết quả đã có nhưng state vẫn còn cũ": lần chạy trước ghi công đoạn Lời gốc là LỖI và dấu flow lỗi; lưu lời gốc qua route
        phải đổi công đoạn thành xong (theo quy trình đã xử lý video) và đặt flow về chưa xử lý, GIỮ lời gốc."""
        from backend.dung_video.services import quy_trinh_chuan as qc
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        from backend.tu_dong_hoa.services import quy_trinh as qt
        qt_found = {"id": "w1", "name": "Quy trình thử", "options": {"langs": ["vi"]}}
        with mock.patch.object(qt, "lookup", lambda wf_id=None, name=None: qt_found if name == "Quy trình thử" or wf_id == "w1" else None):
            mt.lib.set_flow("a1", "error", error="Meta AI chép lời chưa đủ", by="Quy trình thử")
            qt._mark("a1", WorkflowOptions(langs=["vi"]), "failed", ("transcript",), error="Meta AI chép lời chưa đủ")
            self.assertEqual(mt.lib.get_item("a1")["stages"]["transcript"]["status"], "failed")
            kq = self.goi("a1", lang="zh", cues=[[1, 2, "你好"]], by="meta")
            self.assertEqual((kq["cong_doan"], kq["flow_dat_lai"]), (True, True))
            item = mt.lib.get_item("a1")
            self.assertIsNone(item.get("flow"))
            rec = item["stages"]["transcript"]
            self.assertEqual(rec["status"], "success")
            self.assertIsNone(rec.get("error"))
            self.assertIn("nhập từ bên ngoài", rec["steps"][0]["name"])
            ds = {d["key"]: d["state"] for d in qc.describe(item, qt.signature_options(item, WorkflowOptions(langs=["vi"])))}
            self.assertEqual(ds["transcript"], qc.DONE)
            self.assertEqual(mt.lib.cues_by("a1"), "meta", "lời gốc vẫn còn")

    def test_khong_tim_ra_quy_trinh_thi_van_luu_va_chi_dat_lai_flow_loi(self):
        from backend.tu_dong_hoa.services import quy_trinh as qt
        with mock.patch.object(qt, "lookup", return_value=None):
            mt.lib.set_flow("a1", "done")
            kq = self.goi("a1", cues=[[1, 2, "你好"]])
        self.assertEqual((kq["cong_doan"], kq["flow_dat_lai"]), (False, False))
        self.assertEqual(mt.lib.get_item("a1")["flow"]["status"], "done", "video đã xong không bị đặt lại")

    def test_tu_choi_dong_sai_muc_khong_co_va_video_dang_chay(self):
        for cues in ([[1, 2]], [["x", 2, "a"]], [[1, 0, "a"]], [[1, 2, "   "]]):
            with self.assertRaises(HTTPException) as cm:
                self.goi("a1", cues=cues)
            self.assertEqual(cm.exception.status_code, 400, cues)
        with self.assertRaises(HTTPException) as cm:
            self.goi("khong-co", cues=[[1, 2, "a"]])
        self.assertEqual(cm.exception.status_code, 404)
        mt.lib.set_flow("a1", "running")
        with self.assertRaises(HTTPException) as cm:
            self.goi("a1", cues=[[1, 2, "a"]])
        self.assertEqual(cm.exception.status_code, 409)
        self.assertIsNone(mt.lib.get_cues("a1"))


if __name__ == "__main__":
    unittest.main()
