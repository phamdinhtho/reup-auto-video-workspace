"""Grok nghe ÂM THANH để lấy lời gốc và cảm xúc (13/11/2026): đọc câu trả lời, chia đoạn video dài, làm đến đâu lưu đến đó, nhãn cảm xúc đi cùng lời gốc,
thứ tự nguồn trong `gather_cues` (Grok mặc định bật, OCR bằng AI mặc định tắt) và bước "Gắn nhãn cảm xúc" dùng thẳng nhãn nghe được. Không mở trình duyệt, không gọi AI thật."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.ai.services import chat_web, grok_web, qwen_web
from backend.giong_noi.services import cam_xuc, long_tieng
from backend.kho_video.services import kho as lib
from backend.phu_de.services import do_phu_loi, doc_chu, moc_giong_noi, nguon_loi_goc, phu_de_grok
from backend.tu_dong_hoa.services import quy_trinh

CUES = [[0.0, 2.5, "你好"], [3.0, 1.5, "你敢骗我？！"], [5.0, 2.0, "再见……"]]
NHAN = ["binh_thuong", "gian", "buon"]


class Base(unittest.TestCase):
    """Kho tạm có một video `a1` (tệp giả) để lưu lời gốc, nhãn và điểm dừng thật ra đĩa."""
    DURATION = 90.0
    DUNG_SAI = 1.0              # các test cũ dùng câu trả lời giả ngắn hơn video: tắt lớp đánh giá độ phủ (`DoPhuLoiGrokTest` đặt lại 0,02). KHÔNG chồng hai patch lên cùng một giá trị: dọn dẹp lệch thứ tự làm giá trị rò sang test khác

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(b"x")
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None),
                         mock.patch.object(do_phu_loi, "DUNG_SAI_TI_LE", self.DUNG_SAI)]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "标题", "description": "说明", "platform": "Bilibili", "size": 7, "duration": self.DURATION,
                          "rel": "Bilibili/K/v.mp4", "ext": "mp4", "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class ParseTest(unittest.TestCase):
    def test_dong_dung_dinh_dang(self):
        out = phu_de_grok.parse("0.5 | binh_thuong | 你好\n3 | gian | 你敢骗我？！\nDONE")
        self.assertEqual(out, [(0.5, "binh_thuong", "你好"), (3.0, "gian", "你敢骗我？！")])

    def test_chiu_duoc_moc_phut_giay_dau_phay_va_markdown(self):
        txt = "- **1:05** | vui | A\n| 01:02:03.5 | buon | B |\n12,5 s | thi_tham | C\n> `7` | nhan-manh | D"
        out = phu_de_grok.parse(txt)
        self.assertEqual(out, [(7.0, "nhan_manh", "D"), (12.5, "thi_tham", "C"), (65.0, "vui", "A"), (3723.5, "buon", "B")])

    def test_ma_cam_xuc_viet_hoa_la_hoac_bo_trong_van_giu_loi_thoai(self):
        out = phu_de_grok.parse("1 | Vui | A\n2 | cuoi_lon | B\n3 | | C")
        self.assertEqual([n for _, n, _ in out], ["vui", "binh_thuong", "binh_thuong"], "mã lạ hoặc để trống thì coi là bình thường, không làm mất câu thoại")
        self.assertEqual([c for _, _, c in out], ["A", "B", "C"])

    def test_bo_loi_nhac_bi_lap_lai_tren_trang_va_dong_rong(self):
        loi_nhac = phu_de_grok.prompt_for("zh")
        self.assertEqual(phu_de_grok.parse(loi_nhac), [], "lời nhờ hiện trên trang không được đọc thành lời thoại")
        self.assertEqual(phu_de_grok.parse("5 | vui | \n6 | vui |   |"), [])

    def test_sap_theo_gio(self):
        out = phu_de_grok.parse("9 | vui | B\n2 | vui | A")
        self.assertEqual([c for _, _, c in out], ["A", "B"])

    def test_chuan_hoa_thang_do_giay_khi_grok_ghi_phut_giay_dau_cham(self):
        # 41 câu ghi dạng 0.04 -> 4s, 1.06 -> 66s, 4.17 -> 257s
        dong = [(0.04, "vui", "A"), (1.06, "vui", "B"), (4.17, "vui", "C")]
        out = phu_de_grok._chuan_hoa_thang_do_giay(dong, 260.0)
        self.assertEqual(out[0][0], 4.0)
        self.assertEqual(out[1][0], 66.0)
        self.assertEqual(out[2][0], 257.0)

    def test_chuan_hoa_thang_do_giay_khi_grok_chia_100(self):
        # 55 câu bị chia cho 100 từ 0.04s đến 2.40s trong đoạn 260s
        dong = [(round(i * 0.04 + 0.04, 3), "vui", f"câu {i}") for i in range(55)]
        out = phu_de_grok._chuan_hoa_thang_do_giay(dong, 260.0)
        self.assertEqual(out[0][0], 4.0)
        self.assertEqual(out[-1][0], round(54 * 0.04 * 100 + 4.0, 3))

    def test_khong_nhan_100_khi_moc_da_dung_thang_do(self):
        dong = [(4.0, "vui", "A"), (20.0, "binh_thuong", "B"), (50.0, "gian", "C")]
        out = phu_de_grok._chuan_hoa_thang_do_giay(dong, 60.0)
        self.assertEqual(out, dong, "mốc bình thường không bị nhân 100")

    def test_loi_nhac_neu_du_tam_ma_cam_xuc_va_dong_done(self):
        p = phu_de_grok.prompt_for("zh")
        for ma in cam_xuc.NHAN:
            self.assertIn(ma, p)
        self.assertIn("DONE", p)
        self.assertIn("(âm nhạc)", p)
        self.assertNotIn("simplified Chinese", p)


class KeHoachTest(unittest.TestCase):
    def test_chia_deu_khong_de_doan_cuoi_ngan_cut(self):
        with mock.patch.object(phu_de_grok, "DOAN_GIAY", 600):
            kh = phu_de_grok.ke_hoach(1250)
        self.assertEqual(len(kh), 3)
        self.assertAlmostEqual(sum(d for _, d in kh), 1250, places=2)
        self.assertEqual([b for b, _ in kh], [0.0, round(1250 / 3, 3), round(2 * 1250 / 3, 3)])
        self.assertTrue(all(d <= 600 for _, d in kh))

    def test_video_ngan_chi_mot_doan(self):
        self.assertEqual(phu_de_grok.ke_hoach(90), [(0.0, 90.0)])

    def test_mac_dinh_chi_cat_khi_file_vuot_150_mb(self):
        """Người dùng 13/11/2026: grok.com cho đính tối đa 150 MB, nên không cần cắt 10 phút; mp3 32 kbps = 4000 byte/giây."""
        dai_nhat = phu_de_grok.TOI_DA_GIAY
        self.assertEqual(phu_de_grok.ke_hoach(dai_nhat), [(0.0, float(dai_nhat))], "video dài nhất cho phép (6 giờ) gửi trọn một lần")
        self.assertLess(dai_nhat * phu_de_grok.BYTE_MOI_GIAY, 150 * 1_000_000)
        kh = phu_de_grok.ke_hoach(12 * 3600)                                  # hơn 9 giờ rưỡi thì file mp3 vượt 150 MB nên mới phải chia
        self.assertEqual(len(kh), 2)
        self.assertTrue(all(d * phu_de_grok.BYTE_MOI_GIAY <= 150 * 1_000_000 for _b, d in kh))


class NhanCuesTest(Base):
    def test_luu_va_doc_nhan_theo_tung_dong(self):
        lib.save_cues("a1", "zh", CUES, by="grok")
        self.assertTrue(lib.save_nhan_cues("a1", CUES, NHAN))
        self.assertEqual(lib.get_nhan_cues("a1", CUES), NHAN)

    def test_chua_luu_hoac_khac_do_dai_la_none(self):
        lib.save_cues("a1", "zh", CUES, by="grok")
        self.assertIsNone(lib.get_nhan_cues("a1", CUES))
        self.assertFalse(lib.save_nhan_cues("a1", CUES, NHAN[:2]))

    def test_luu_lai_loi_goc_cung_nguon_van_giu_nhan_ke_ca_khi_duyet_sua_gio(self):
        lib.save_cues("a1", "zh", CUES, by="grok")
        lib.save_nhan_cues("a1", CUES, NHAN)
        sua = [[0.2, 2.0, c[2]] for c in CUES]                       # người dùng chỉnh mốc giờ ở bước duyệt, chữ giữ nguyên
        lib.save_cues("a1", "zh", sua)
        self.assertEqual(lib.get_nhan_cues("a1", sua), NHAN)

    def test_bo_bot_mot_dong_cuoi_van_dung_duoc_nhan_cua_cac_dong_con_lai(self):
        cues = [[float(i), 1.0, f"câu {i}"] for i in range(20)]
        nhan = ["vui" if i % 2 else "binh_thuong" for i in range(20)]
        lib.save_cues("a1", "zh", cues, by="grok")
        lib.save_nhan_cues("a1", cues, nhan)
        self.assertEqual(lib.get_nhan_cues("a1", cues[:19]), nhan[:19], "cắt đoạn kết làm mất một dòng: các dòng còn lại giữ nhãn")

    def test_chu_doi_nhieu_hoac_nguon_khac_thi_khong_dung_nhan_cu(self):
        lib.save_cues("a1", "zh", CUES, by="grok")
        lib.save_nhan_cues("a1", CUES, NHAN)
        khac = [[0.0, 1.0, "hoàn toàn khác"], [2.0, 1.0, "nội dung khác"], [4.0, 1.0, "lại khác"]]
        self.assertIsNone(lib.get_nhan_cues("a1", khac))
        lib.save_cues("a1", "zh", CUES, by="asr")                  # nguồn khác ghi đè lời gốc: nhãn của Grok không còn hợp lệ
        self.assertIsNone(lib.get_nhan_cues("a1", CUES))

    def test_dong_trung_chu_lay_nhan_theo_thu_tu(self):
        cues = [[0.0, 1.0, "à"], [2.0, 1.0, "à"], [4.0, 1.0, "à"]]
        lib.save_cues("a1", "zh", cues, by="grok")
        lib.save_nhan_cues("a1", cues, ["vui", "buon", "gian"])
        self.assertEqual(lib.get_nhan_cues("a1", cues), ["vui", "buon", "gian"])


class RunTest(Base):
    DURATION = 1500.0                                              # 3 đoạn 500 giây khi DOAN_GIAY = 600

    def setUp(self):
        super().setUp()
        self.hoi: list = []
        self.kws: list = []
        self._doan = mock.patch.object(phu_de_grok, "DOAN_GIAY", 600)
        self._doan.start()
        self.addCleanup(self._doan.stop)

    def chay(self, tra_loi, lang="zh"):
        """`tra_loi(k)` trả chữ trả lời của Grok cho lần hỏi thứ k (k đếm từ 0 trong lần chạy này)."""
        def nghe(path, prompt, kiem_tra_huy=None, theo_doi=None, **kw):
            self.hoi.append(path)
            self.kws.append(kw)
            return tra_loi(len(self.hoi) - 1)
        with mock.patch.object(phu_de_grok, "_nguon_am_thanh", return_value="x.mp4"), \
                mock.patch.object(phu_de_grok.moc_giong_noi, "doc_muc_db", return_value=None), \
                mock.patch.object(phu_de_grok, "_tach_am_thanh", side_effect=lambda nguon, bd, dai, out: f"doan@{bd}"), \
                mock.patch.object(grok_web, "nghe_am_thanh", nghe):
            return phu_de_grok.run({}, lib.get_item("a1"), lang)

    TRA_LOI = ["2 | binh_thuong | một\n9 | vui | hai\nDONE", "1 | gian | ba\nDONE", "4 | buon | bốn\nDONE"]

    def test_cong_moc_gio_cua_tung_doan_va_luu_loi_goc_kem_nhan(self):
        out = self.chay(lambda k: self.TRA_LOI[k])
        self.assertEqual(out["by"], "grok")
        self.assertEqual([c[2] for c in out["cues"]], ["một", "hai", "ba", "bốn"])
        self.assertEqual([c[0] for c in out["cues"]], [2.0, 9.0, round(500 + 1, 2), round(1000 + 4, 2)])
        self.assertEqual(out["nhan"], ["binh_thuong", "vui", "gian", "buon"])
        self.assertEqual(lib.cues_by("a1"), "grok")
        self.assertEqual(lib.get_cues("a1")[1], out["cues"])
        self.assertEqual(lib.get_nhan_cues("a1", out["cues"]), out["nhan"])
        self.assertEqual(lib.get_checkpoint("a1", phu_de_grok.TEN_DIEM_DUNG, phu_de_grok._khoa_diem_dung(lib.get_item("a1"), "zh", 3)), {}, "xong thì dọn điểm dừng")

    def test_moc_gio_duoc_ghim_vao_diem_tieng_noi_bat_dau_roi_moi_cong_moc_doan(self):
        from tests.phu_de.test_moc_giong_noi import dung_am
        pcm = dung_am(12, [(2.0, 5.0), (9.0, 11.0)])
        # Chỉ đoạn đầu có sóng âm tổng hợp; hai đoạn sau không đọc được nên giữ mốc Grok.
        def nghe(path, prompt, kiem_tra_huy=None, theo_doi=None, **_kw):
            self.hoi.append(path)
            return ["2.150 | vui | một\n9.080 | buon | hai\nDONE", "1 | gian | ba\nDONE", "4 | buon | bốn\nDONE"][len(self.hoi) - 1]
        doc = iter([moc_giong_noi._muc_db(pcm), None, None, None])      # ba lần đọc từng đoạn, lần cuối cho lớp đánh giá độ phủ
        with mock.patch.object(phu_de_grok, "_nguon_am_thanh", return_value="x.mp4"), \
                mock.patch.object(phu_de_grok.moc_giong_noi, "doc_muc_db", side_effect=lambda *_a, **_k: next(doc)), \
                mock.patch.object(phu_de_grok, "_tach_am_thanh", side_effect=lambda nguon, bd, dai, out: f"doan@{bd}"), \
                mock.patch.object(grok_web, "nghe_am_thanh", nghe):
            out = phu_de_grok.run({}, lib.get_item("a1"), "zh")
        gio = [c[0] for c in out["cues"]]
        self.assertAlmostEqual(gio[0], 2.0, delta=0.03)
        self.assertAlmostEqual(gio[1], 9.0, delta=0.03)
        self.assertEqual(gio[2:], [501.0, 1004.0], "đoạn không đọc được sóng âm giữ nguyên mốc Grok cộng mốc đoạn")

    def test_bao_do_dai_doan_cho_grok_de_keo_dai_han_cho(self):
        self.chay(lambda k: self.TRA_LOI[k])
        self.assertEqual([kw.get("do_dai") for kw in self.kws], [500.0, 500.0, 500.0])

    def test_truyen_kiem_tra_cau_dau_qua_muon_cho_grok(self):
        """nghe_doan() phải truyền kiem_tra_cau_dau=CUE_DAU_QUA_MUON để grok_web tự retry khi câu đầu muộn."""
        self.chay(lambda k: self.TRA_LOI[k])
        for kw in self.kws:
            self.assertAlmostEqual(kw.get("kiem_tra_cau_dau"), phu_de_grok.CUE_DAU_QUA_MUON)

    def test_tra_loi_bi_cut_thieu_done_thi_chia_doi_doan_va_nghe_lai_tung_nua(self):
        tra = ["2 | vui | bị cụt giữa chừng", "3 | vui | nửa đầu\nDONE", "5 | buon | nửa sau\nDONE", "1 | gian | ba\nDONE", "4 | buon | bốn\nDONE"]
        out = self.chay(lambda k: tra[k])
        self.assertEqual(self.hoi, ["doan@0.0", "doan@0.0", "doan@250.0", "doan@500.0", "doan@1000.0"], "đoạn 1 bị cụt nên nghe lại hai nửa 250 giây")
        self.assertEqual([c[2] for c in out["cues"]], ["nửa đầu", "nửa sau", "ba", "bốn"], "phần cụt KHÔNG được nhận")
        self.assertEqual([c[0] for c in out["cues"]], [3.0, 255.0, 501.0, 1004.0])
        self.assertEqual([kw.get("do_dai") for kw in self.kws][:3], [500.0, 250.0, 250.0])

    def test_cut_nhieu_lan_thi_dung_o_gioi_han_chia_doi_roi_nhan_phan_co_duoc(self):
        tra = lambda k: "2 | vui | luôn cụt" if k < 40 else "DONE"
        with mock.patch.object(phu_de_grok, "TACH_DOI_TOI_DA", 2), mock.patch.object(phu_de_grok, "DOAN_GIAY", 1500):
            out = self.chay(tra)
        self.assertEqual(len(self.hoi), 1 + 2 + 4, "chia đôi tối đa hai lần: 1 + 2 + 4 lần hỏi")
        self.assertTrue(out["cues"], "đến giới hạn thì nhận phần Grok trả được thay vì bỏ cuộc")

    def test_doan_ngan_thieu_done_van_nhan_phan_co_duoc_khong_chia(self):
        lib._save_index([{**lib.get_item("a1"), "duration": 100.0}])
        out = self.chay(lambda k: "2 | vui | ngắn")
        self.assertEqual(len(self.hoi), 1)
        self.assertEqual([c[2] for c in out["cues"]], ["ngắn"])

    def test_cat_ngang_giua_chung_chay_lai_chi_nghe_tiep_cac_doan_con_thieu(self):
        def hong_o_doan_hai(k):
            if k == 1:
                raise grok_web.GrokWebError("Grok bận")
            return self.TRA_LOI[k]
        with self.assertRaises(grok_web.GrokWebError):
            self.chay(hong_o_doan_hai)
        self.assertEqual(len(self.hoi), 2, "đoạn 1 xong, đoạn 2 hỏng")
        self.assertIsNone(lib.cues_by("a1"), "chưa nghe đủ thì chưa lưu lời gốc")
        self.hoi.clear()
        out = self.chay(lambda k: self.TRA_LOI[k + 1])             # lần này hỏi lại: chỉ còn đoạn 2 và 3
        self.assertEqual(self.hoi, ["doan@500.0", "doan@1000.0"], "đoạn đầu đã nghe và lưu từ lần trước nên không nghe lại")
        self.assertEqual([c[2] for c in out["cues"]], ["một", "hai", "ba", "bốn"])

    def test_chay_lai_khi_da_co_loi_grok_thi_dung_lai_khong_hoi(self):
        self.chay(lambda k: self.TRA_LOI[k])
        self.hoi.clear()
        out = self.chay(lambda k: (_ for _ in ()).throw(AssertionError("không được hỏi Grok lại")))
        self.assertEqual(out["by"], "saved")
        self.assertEqual(out["nhan"], ["binh_thuong", "vui", "gian", "buon"])
        self.assertEqual(self.hoi, [])

    def test_doan_im_lang_co_done_khong_co_dong_la_hop_le(self):
        out = self.chay(lambda k: ["DONE", "3 | vui | chỉ ở giữa\nDONE", "DONE"][k])
        self.assertEqual([c[2] for c in out["cues"]], ["chỉ ở giữa"])
        self.assertEqual(out["cues"][0][0], 503.0)

    def test_khong_nghe_thay_loi_nao_la_loi_ro_rang(self):
        with self.assertRaises(RuntimeError) as cm:
            self.chay(lambda k: "DONE")
        self.assertIn("không thấy lời nào", str(cm.exception))
        self.assertIsNone(lib.cues_by("a1"))

    def test_moc_gio_vuot_do_dai_doan_la_nham_don_vi(self):
        with self.assertRaises(RuntimeError) as cm:
            self.chay(lambda k: "5000 | vui | sai đơn vị\nDONE")
        self.assertIn("vượt quá độ dài", str(cm.exception))

    def test_dong_lap_o_cho_noi_hai_doan_chi_giu_mot(self):
        out = self.chay(lambda k: ["499 | vui | cuối đoạn một\nDONE", "0.5 | vui | cuối đoạn một\n20 | vui | khác\nDONE", "DONE"][k])
        self.assertEqual([c[2] for c in out["cues"]], ["cuối đoạn một", "khác"])

    def test_video_qua_dai_bao_chia_nho(self):
        lib._save_index([{**lib.get_item("a1"), "duration": phu_de_grok.TOI_DA_GIAY + 3600.0}])
        with self.assertRaises(RuntimeError) as cm:
            self.chay(lambda k: "DONE")
        self.assertIn("chia", str(cm.exception))


class DoPhuLoiGrokTest(Base):
    """Lớp đánh giá độ phủ (14/11/2026): Grok/Qwen chép thiếu thì nghe lại ĐÚNG khoảng thiếu, gộp vào, đánh giá lại; vẫn thiếu thì báo lỗi."""
    DURATION = 300.0                                               # một đoạn, dung sai max(2% x 300, 8) = 8 giây
    DUNG_SAI = 0.02                                                # bật lại dung sai thật (Base tắt nó cho các test cũ)

    def setUp(self):
        super().setUp()
        self.hoi: list = []
        self.kws: list = []

    chay = RunTest.chay

    def test_chep_thieu_duoi_thi_nghe_lai_dung_khoang_thieu_roi_gop(self):
        tra = ["2 | vui | a\n10 | vui | b\nDONE",                   # chỉ tới giây 10 của video 300 giây
               "5 | buon | c\n100 | gian | d\n270 | vui | e\nDONE"]  # đoạn bù bắt đầu ở 19 (lùi 3 giây trước khoảng thiếu từ 22)
        out = self.chay(lambda k: tra[k])
        self.assertEqual([c[2] for c in out["cues"]], ["a", "b", "c", "d", "e"])
        self.assertEqual([c[0] for c in out["cues"]], [2.0, 10.0, 24.0, 119.0, 289.0])
        self.assertEqual(self.hoi, ["doan@0.0", "doan@19.0"], "lần hai chỉ gửi đoạn thiếu, không gửi lại cả video")
        self.assertAlmostEqual(self.kws[1]["do_dai"], 281.0)
        self.assertEqual(out["nhan"], ["vui", "vui", "buon", "gian", "vui"], "nhãn cảm xúc đi theo từng dòng đã gộp, kể cả dòng nghe bù")

    def test_du_roi_thi_khong_nghe_them(self):
        out = self.chay(lambda k: "2 | vui | a\n290 | vui | z\nDONE")
        self.assertEqual(len(self.hoi), 1)
        self.assertEqual([c[2] for c in out["cues"]], ["a", "z"])

    def test_nghe_bu_khong_them_duoc_gi_thi_dung_sau_hai_lan_va_bao_loi_khong_luu(self):
        with self.assertRaises(RuntimeError) as cm:
            self.chay(lambda k: "2 | vui | a\n10 | vui | b\nDONE" if k == 0 else "DONE")
        self.assertIn("chép lời chưa đủ", str(cm.exception))
        self.assertIn("thiếu", str(cm.exception))
        self.assertEqual(len(self.hoi), 1 + 2, "hai lần liền không thêm được dòng nào thì dừng, không thử đủ ba lần")
        self.assertIsNone(lib.cues_by("a1"), "thiếu thì KHÔNG lưu lời gốc: lồng tiếng sẽ im ở phần thiếu")

    def test_khong_do_duoc_song_am_thi_chi_so_duoi_khong_bat_loi_lo_hong_o_giua(self):
        """`doc_muc_db` None (mô phỏng như nhạc nền liên tục): chỉ so đuôi, lỗ hổng giữa chừng không bị coi là thiếu (không có bằng chứng tiếng nói)."""
        out = self.chay(lambda k: "2 | vui | a\n289 | vui | z\nDONE")
        self.assertEqual([c[2] for c in out["cues"]], ["a", "z"])
        self.assertEqual(len(self.hoi), 1)

    def test_nghe_bu_gap_loi_giua_chung_thi_bo_khoang_do_va_van_bao_thieu(self):
        def tra(k):
            if k == 0:
                return "2 | vui | a\n10 | vui | b\nDONE"
            raise grok_web.GrokWebError("Grok bận")
        with self.assertRaises(RuntimeError) as cm:
            self.chay(tra)
        self.assertIn("chép lời chưa đủ", str(cm.exception))
        self.assertEqual(len(self.hoi), 1 + 2, "lỗi mỗi lần bù: hai lần liền không có dòng mới thì dừng")


class KhopCauTest(unittest.TestCase):
    def test_khop_theo_gio_khong_theo_thu_tu_nen_cau_sot_khong_lam_lech_cac_cau_sau(self):
        that = [(0.0, "A", "x"), (30.0, "B", "x"), (60.0, "C", "x")]
        nghe = [(0.2, "vui", "A"), (60.4, "buon", "C")]                  # Grok sót câu giữa
        self.assertEqual(phu_de_grok._khop_cau(that, nghe), [0, None, 1])

    def test_moi_dong_chi_dung_mot_lan(self):
        that = [(10.0, "A", "x"), (10.5, "B", "x")]
        self.assertEqual(phu_de_grok._khop_cau(that, [(10.2, "vui", "A")]), [0, None])


class KiemTraNgheTest(unittest.TestCase):
    """Nút "Thử nghe": so lời Grok nghe được với đáp án của đoạn tiếng nói tự tạo (đoạn tiếng và Grok đều giả)."""
    THAT = [(0.0, "A", "vui"), (6.0, "B", "gian"), (12.0, "C", "buon")]

    def chay(self, tra_loi):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.object(phu_de_grok, "THU_MUC_BIEN_TAP", Path(tmp.name)), \
                mock.patch.object(phu_de_grok, "_tao_doan_thu", return_value=("x.mp3", self.THAT)), \
                mock.patch.object(phu_de_grok.moc_giong_noi, "doc_muc_db", return_value=(moc_giong_noi._muc_db(self.pcm) if self.pcm is not None else None)), \
                mock.patch.object(grok_web, "nghe_am_thanh", return_value=tra_loi) as nghe:
            return phu_de_grok.kiem_tra(), nghe

    pcm = None                                                      # không đọc được sóng âm: giữ mốc Grok nguyên

    def test_do_lech_gio_va_nhan_tung_cau(self):
        kq, nghe = self.chay("0.4 | vui | A\n6.2 | binh_thuong | B\n12.5 | buon | C\nDONE")
        self.assertTrue(kq["ok"])
        self.assertEqual(kq["so_dong"], 3)
        self.assertEqual([c["lech"] for c in kq["cau"]], [0.4, 0.2, 0.5])
        self.assertEqual(kq["lech_trung_binh"], 0.367)
        self.assertEqual(kq["lech_tho_trung_binh"], 0.367)
        self.assertEqual(kq["so_ghim"], 0)
        self.assertEqual([c["grok_nhan"] for c in kq["cau"]], ["vui", "binh_thuong", "buon"])
        self.assertEqual([c["nhan_mong_doi"] for c in kq["cau"]], ["vui", "gian", "buon"])
        self.assertIn("DONE", nghe.call_args.args[1], "prompt phải yêu cầu Grok kết thúc bằng DONE")
        self.assertNotIn("simplified Chinese", nghe.call_args.args[1], "prompt không ép ngôn ngữ")

    def test_co_song_am_thi_ghim_moc_va_bao_ca_lech_tho_lan_lech_sau_khi_ghim(self):
        from tests.phu_de.test_moc_giong_noi import dung_am
        self.pcm = dung_am(16, [(0.0, 4.0), (6.0, 10.0), (12.0, 15.0)])
        kq, _ = self.chay("0.18 | vui | A\n6.24 | gian | B\n11.9 | buon | C\nDONE")
        self.assertEqual(kq["so_ghim"], 3)
        self.assertLess(kq["lech_tho_trung_binh"], 0.2)
        self.assertLess(kq["lech_trung_binh"], 0.03, "sau khi ghim vào sóng âm phải lệch dưới 30 ms")
        self.assertTrue(all(c["lech"] < c["lech_tho"] for c in kq["cau"]))

    def test_thieu_cau_thi_khong_ok_nhung_van_tra_phan_nghe_duoc(self):
        kq, _ = self.chay("1 | vui | A\nDONE")
        self.assertFalse(kq["ok"])
        self.assertEqual(kq["so_dong"], 1)
        self.assertIsNone(kq["cau"][1]["grok_giay"])
        self.assertEqual(kq["lech_trung_binh"], 1.0)

    def test_route_da_dang_ky(self):
        from backend.ai.routes import quan_ly_ai
        self.assertIn("/api/grok/nghe-thu", [r.path for r in quan_ly_ai.bo_dinh_tuyen.routes])

    def test_cau_thu_co_du_ba_kieu_giong_va_nhan_hop_le(self):
        self.assertEqual(len(phu_de_grok.CAU_THU), 3)
        for _chu, _tham_so, nhan in phu_de_grok.CAU_THU:
            self.assertIn(nhan, cam_xuc.NHAN)


class NguonLoiGocRouteTest(unittest.TestCase):
    def test_get_va_put_cong_tac(self):
        import asyncio
        from backend.phu_de.models.yeu_cau import CapNhatNguonLoiGoc
        from backend.phu_de.routes import lay_phu_de
        with tempfile.TemporaryDirectory() as td, mock.patch.object(nguon_loi_goc, "CONFIG_FILE", Path(td) / "loi_goc.json"), \
                mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(grok_web, "da_dang_nhap", return_value=False), \
                mock.patch.object(lay_phu_de.meta_web, "status", return_value={"logged_in_at": None}), \
                mock.patch.object(lay_phu_de.qwen_web, "da_dang_nhap", return_value=False), mock.patch.object(lay_phu_de.chat_web, "enabled", return_value=False), \
                mock.patch.object(lay_phu_de.claude_code, "san_sang", return_value=False):
            for k in ("LOI_GOC_MOC_PHU_DE", "LOI_GOC_MOC_OCR", "LOI_GOC_META_NGHE", "LOI_GOC_GROK_NGHE", "LOI_GOC_QWEN_NGHE", "LOI_GOC_OCR_AI", "LOI_GOC_DEEPSEEK_CUOI", "LOI_GOC_CHUAN_HOA_CLAUDE"):
                os.environ.pop(k, None)
            nen = {"grok_dang_nhap": False, "meta_dang_nhap": False, "qwen_dang_nhap": False, "deepseek_bat": False, "claude_san_sang": False}
            mac_dinh = {"moc_phu_de": True, "moc_ocr": True, "chuan_hoa_claude": True, "meta_nghe": True, "grok_nghe": True, "qwen_nghe": True, "ocr_ai": False,
                        "deepseek_cuoi": True}
            self.assertEqual(asyncio.run(lay_phu_de.lay_nguon_loi_goc()), {**mac_dinh, **nen})
            kq = asyncio.run(lay_phu_de.doi_nguon_loi_goc(CapNhatNguonLoiGoc(ocr_ai=True)))
            self.assertEqual(kq, {**mac_dinh, "ocr_ai": True, **nen}, "chỉ đổi trường được gửi")
            kq = asyncio.run(lay_phu_de.doi_nguon_loi_goc(CapNhatNguonLoiGoc(grok_nghe=False, meta_nghe=False, deepseek_cuoi=False)))
            self.assertEqual(kq, {"moc_phu_de": True, "moc_ocr": True, "chuan_hoa_claude": True, "meta_nghe": False, "grok_nghe": False, "qwen_nghe": True, "ocr_ai": True, "deepseek_cuoi": False, **nen}, "tắt Grok KHÔNG kéo theo Qwen")
            kq = asyncio.run(lay_phu_de.doi_nguon_loi_goc(CapNhatNguonLoiGoc(qwen_nghe=False)))
            self.assertEqual((kq["grok_nghe"], kq["qwen_nghe"], kq["meta_nghe"]), (False, False, False))


class NguonLoiGocTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        p = mock.patch.object(nguon_loi_goc, "CONFIG_FILE", Path(self._tmp.name) / "loi_goc.json")
        p.start()
        self.addCleanup(p.stop)
        e = mock.patch.dict(os.environ, {}, clear=False)
        e.start()
        self.addCleanup(e.stop)
        for k in ("LOI_GOC_MOC_PHU_DE", "LOI_GOC_MOC_OCR", "LOI_GOC_META_NGHE", "LOI_GOC_GROK_NGHE", "LOI_GOC_QWEN_NGHE", "LOI_GOC_OCR_AI", "LOI_GOC_DEEPSEEK_CUOI", "LOI_GOC_CHUAN_HOA_CLAUDE"):
            os.environ.pop(k, None)

    def test_mac_dinh_meta_grok_qwen_nghe_bat_ocr_ai_tat_deepseek_cuoi_bat(self):
        self.assertTrue(nguon_loi_goc.meta_nghe_bat())
        self.assertTrue(nguon_loi_goc.grok_nghe_bat())
        self.assertTrue(nguon_loi_goc.qwen_nghe_bat())
        self.assertFalse(nguon_loi_goc.ocr_ai_bat())
        self.assertTrue(nguon_loi_goc.deepseek_cuoi_bat())
        self.assertEqual(nguon_loi_goc.doc(), {"moc_phu_de": True, "moc_ocr": True, "chuan_hoa_claude": True, "meta_nghe": True, "grok_nghe": True, "qwen_nghe": True, "ocr_ai": False,
                                                "deepseek_cuoi": True})

    def test_qwen_chua_tung_dat_thi_theo_grok_nhu_truoc_khi_co_cong_tac_rieng(self):
        """Trước 14/11/2026 Qwen dùng chung công tắc Grok: ai đã tắt Grok không được thấy Qwen tự bật sau khi nâng cấp."""
        import json
        nguon_loi_goc.CONFIG_FILE.write_text(json.dumps({"grok_nghe": False}), encoding="utf-8")
        self.assertFalse(nguon_loi_goc.grok_nghe_bat())
        self.assertFalse(nguon_loi_goc.qwen_nghe_bat(), "file cũ chỉ có grok_nghe=false: Qwen theo Grok")
        nguon_loi_goc.CONFIG_FILE.write_text(json.dumps({"grok_nghe": True}), encoding="utf-8")
        self.assertTrue(nguon_loi_goc.qwen_nghe_bat())

    def test_lan_ghi_dau_chot_gia_tri_qwen_de_hai_cong_tac_doc_lap(self):
        import json
        nguon_loi_goc.CONFIG_FILE.write_text(json.dumps({"grok_nghe": False}), encoding="utf-8")       # file cũ: Qwen đang theo Grok = tắt
        nguon_loi_goc.ghi(grok_nghe=True)                                                               # bật lại Grok
        self.assertTrue(nguon_loi_goc.grok_nghe_bat())
        self.assertFalse(nguon_loi_goc.qwen_nghe_bat(), "Qwen giữ giá trị đang theo (tắt), không bị kéo theo Grok")
        self.assertIs(json.loads(nguon_loi_goc.CONFIG_FILE.read_text(encoding="utf-8"))["qwen_nghe"], False)
        nguon_loi_goc.ghi(qwen_nghe=True)
        self.assertTrue(nguon_loi_goc.qwen_nghe_bat())
        nguon_loi_goc.ghi(grok_nghe=False)
        self.assertTrue(nguon_loi_goc.qwen_nghe_bat(), "tắt Grok không kéo Qwen tắt")

    def test_bien_moi_truong_qwen_khong_bi_ghi_vao_file(self):
        with mock.patch.dict(os.environ, {"LOI_GOC_QWEN_NGHE": "0"}):
            self.assertFalse(nguon_loi_goc.qwen_nghe_bat())
            nguon_loi_goc.ghi(meta_nghe=True)
        self.assertTrue(nguon_loi_goc.qwen_nghe_bat(), "biến môi trường chỉ ghi đè lúc đọc, không ghi vào file")

    def test_ghi_roi_doc_lai_va_chi_nhan_khoa_hop_le(self):
        nguon_loi_goc.ghi(grok_nghe=False, ocr_ai=True, meta_nghe=False, deepseek_cuoi=False, la="x")
        self.assertFalse(nguon_loi_goc.grok_nghe_bat())
        self.assertTrue(nguon_loi_goc.ocr_ai_bat())
        self.assertFalse(nguon_loi_goc.meta_nghe_bat())
        self.assertFalse(nguon_loi_goc.deepseek_cuoi_bat())
        nguon_loi_goc.ghi(ocr_ai="co")                             # không phải bool: bỏ qua
        self.assertTrue(nguon_loi_goc.ocr_ai_bat())

    def test_bien_moi_truong_uu_tien_hon_file(self):
        nguon_loi_goc.ghi(grok_nghe=True, meta_nghe=True, deepseek_cuoi=True)
        with mock.patch.dict(os.environ, {"LOI_GOC_GROK_NGHE": "0", "LOI_GOC_OCR_AI": "1", "LOI_GOC_META_NGHE": "0", "LOI_GOC_DEEPSEEK_CUOI": "0"}):
            self.assertFalse(nguon_loi_goc.grok_nghe_bat())
            self.assertTrue(nguon_loi_goc.ocr_ai_bat())
            self.assertFalse(nguon_loi_goc.meta_nghe_bat())
            self.assertFalse(nguon_loi_goc.deepseek_cuoi_bat())


class GatherCuesTest(Base):
    """Thứ tự nguồn (14/11/2026): đã lưu → phụ đề YouTube → (OCR nếu bật và video có phụ đề cứng) → Meta AI nghe → Grok nghe → Qwen → whisper → DeepSeek ngoại lệ cuối."""
    HARD = {"pos": "auto", "lang": "zh"}

    def setUp(self):
        super().setUp()
        self.goi: list = []
        ps = {
            "stt": mock.patch.object(quy_trinh, "_stt_ready", return_value=False),
            "meta": mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": None}),
            "grok_dn": mock.patch.object(grok_web, "da_dang_nhap", return_value=True),
            "grok_nghi": mock.patch.object(grok_web, "dang_het_luot", return_value=False),    # không đọc cấu hình Grok thật của người dùng
            "qwen_dn": mock.patch.object(qwen_web, "da_dang_nhap", return_value=False),       # mặc định Qwen chưa đăng nhập: không nghe thật
            "qwen_nghi": mock.patch.object(qwen_web, "dang_het_luot", return_value=False),
            "qwen_tai_len": mock.patch.object(qwen_web, "dang_hong_tai_len", return_value=False),   # không đọc cấu hình Qwen thật (nghỉ gửi file sau "Upload failed")
            "doc": mock.patch.object(doc_chu, "co_the_doc_chu", return_value=True),
            "ds": mock.patch.object(quy_trinh.chat_web, "enabled", return_value=False),       # mặc định DeepSeek chưa bật: không có ngoại lệ cuối
            "grok_run": mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=self._grok),
            "ocr": mock.patch.object(quy_trinh, "_read_hard_subs", side_effect=self._ocr),
        }
        for p in ps.values():
            p.start()
            self.addCleanup(p.stop)

    def _grok(self, job, item, lang):
        self.goi.append("grok")
        return {"lang": lang, "cues": CUES, "by": "grok", "nhan": NHAN}

    def _ocr(self, item, hard, run, job=None, **kw):
        self.goi.append("ocr")
        return "zh", [[0.0, 20.0, "ocr"]]                          # phủ > 5% thời lượng video (90 giây) nên không bị coi là "đọc được quá ít"

    def _meta(self, item, lang, run, job=None, **kw):
        self.goi.append("meta")
        return "zh", CUES, "meta"

    def gather(self, hard=None, **kw):
        return quy_trinh.gather_cues(lib.get_item("a1"), "zh", hard=hard, **kw)

    def with_toggles(self, grok=True, ocr=False, meta=True, deepseek=True, qwen=None):
        """`qwen` None = theo `grok` (như trước khi Qwen có công tắc riêng): các test cũ viết `grok=False` để nói "không nghe bằng Grok và Qwen"."""
        for p in (mock.patch.object(nguon_loi_goc, "grok_nghe_bat", return_value=grok), mock.patch.object(nguon_loi_goc, "ocr_ai_bat", return_value=ocr),
                  mock.patch.object(nguon_loi_goc, "qwen_nghe_bat", return_value=grok if qwen is None else qwen),
                  mock.patch.object(nguon_loi_goc, "meta_nghe_bat", return_value=meta), mock.patch.object(nguon_loi_goc, "deepseek_cuoi_bat", return_value=deepseek)):
            p.start()
            self.addCleanup(p.stop)

    def meta_dang_nhap(self, meta_run=None):
        """Meta AI đã đăng nhập; `meta_run` thay `_transcribe_meta` (mặc định trả CUES)."""
        for p in (mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": "x"}),
                  mock.patch.object(quy_trinh, "_transcribe_meta", side_effect=meta_run or self._meta)):
            p.start()
            self.addCleanup(p.stop)

    def qwen_vang(self):
        """Qwen chưa đăng nhập (lớp con `GrokHetLuotChuyenQwenTest` bật Qwen sẵn nên test cần Qwen vắng phải nói rõ)."""
        p = mock.patch.object(qwen_web, "da_dang_nhap", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def whisper(self, loi=None):
        """Nhận dạng giọng nói tại máy sẵn sàng (nguồn nghe sau Qwen)."""
        def asr(*a, **kw):
            self.goi.append("asr")
            if loi:
                raise loi
            return "zh", CUES
        for p in (mock.patch.object(quy_trinh, "_stt_ready", return_value=True), mock.patch.object(quy_trinh, "_transcribe_item", side_effect=asr)):
            p.start()
            self.addCleanup(p.stop)

    def test_mac_dinh_video_thuong_nghe_bang_grok_khi_meta_chua_dang_nhap(self):
        self.with_toggles()
        cues, lang, by = self.gather()
        self.assertEqual((by, cues, self.goi), ("grok", CUES, ["grok"]))

    def test_meta_da_dang_nhap_thi_dung_dau_va_khong_goi_grok(self):
        self.with_toggles()
        self.meta_dang_nhap()
        cues, _, by = self.gather()
        self.assertEqual((by, cues, self.goi), ("meta", CUES, ["meta"]))

    def test_meta_chua_dang_nhap_thi_ghi_ly_do_roi_xuong_grok(self):
        self.with_toggles()
        ghi = {"steps": []}
        _, _, by = self.gather(ghi=ghi)
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(by, "grok")
        self.assertEqual(buoc["src:meta"]["status"], "skip")
        self.assertIn("chưa đăng nhập", buoc["src:meta"]["detail"])

    def test_meta_tat_bang_cong_tac_thi_khong_thu_meta(self):
        self.with_toggles(meta=False)
        self.meta_dang_nhap(meta_run=AssertionError("công tắc Meta AI tắt thì không được gọi"))
        _, _, by = self.gather()
        self.assertEqual((by, self.goi), ("grok", ["grok"]))

    def test_meta_loi_hoac_khong_phan_hoi_thi_xuong_grok_va_ghi_loi(self):
        self.with_toggles()
        ghi = {"steps": []}
        self.meta_dang_nhap(meta_run=quy_trinh.meta_web.MetaWebError("Meta AI không trả lời xong sau 15 phút."))
        _, _, by = self.gather(ghi=ghi)
        self.assertEqual((by, self.goi), ("grok", ["grok"]))
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:meta"]["status"], "error")
        self.assertIn("không trả lời", buoc["src:meta"]["detail"])
        self.assertIn("chuyển sang Grok", buoc["src:meta"]["detail"])
        self.assertEqual(buoc["src:grok"]["status"], "done")

    def test_video_dai_hon_mot_gio_van_nghe_bang_meta_khong_chuyen_sang_grok(self):
        """Người dùng 14/11/2026: "Meta AI vẫn nhận" video dài hơn 1 giờ; trước đó `MAX_SECONDS` chặn và đẩy thẳng sang Grok."""
        self.with_toggles()
        lib._save_index([{**lib.get_item("a1"), "duration": 2 * 3600.0}])      # 2 giờ
        ghi = {"steps": []}
        self.meta_dang_nhap()
        _, _, by = self.gather(ghi=ghi)
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual((by, self.goi), ("meta", ["meta"]), "video dài vẫn đi Meta AI, Grok không được gọi")
        self.assertEqual(buoc["src:meta"]["status"], "done")
        self.assertNotIn("dài hơn", buoc["src:meta"]["detail"])

    def test_nguoi_dung_huy_luc_meta_nghe_thi_khong_roi_xuong_grok(self):
        self.with_toggles()
        job = {"cancel": False}

        def meta_bi_huy(*a, **kw):
            job["cancel"] = True
            raise RuntimeError("Đã huỷ")
        self.meta_dang_nhap(meta_run=meta_bi_huy)
        with self.assertRaises(RuntimeError) as cm:
            self.gather(job=job)
        self.assertIn("huỷ", str(cm.exception))
        self.assertEqual(self.goi, [], "huỷ thì không rơi sang Grok")

    def test_video_co_phu_de_cung_nhung_ocr_tat_thi_van_nghe_bang_grok(self):
        self.with_toggles(ocr=False)
        _, _, by = self.gather(hard=self.HARD)
        self.assertEqual((by, self.goi), ("grok", ["grok"]), "OCR tắt thì không đọc chữ trên hình dù video có phụ đề cứng")

    def test_ocr_bat_va_video_co_phu_de_cung_thi_doc_chu_truoc(self):
        self.with_toggles(ocr=True)
        _, _, by = self.gather(hard=self.HARD)
        self.assertEqual((by, self.goi), ("ocr", ["ocr"]))

    def test_ocr_bat_nhung_video_khong_co_phu_de_cung_thi_van_la_grok(self):
        self.with_toggles(ocr=True)
        _, _, by = self.gather(hard=None)
        self.assertEqual((by, self.goi), ("grok", ["grok"]))

    def test_grok_tat_thi_bo_qua_roi_xuong_nguon_sau(self):
        self.with_toggles(grok=False)
        self.meta_dang_nhap()
        _, _, by = self.gather()
        self.assertEqual((by, self.goi), ("meta", ["meta"]))

    def test_grok_chua_dang_nhap_thi_bo_qua(self):
        self.with_toggles()
        self.qwen_vang()
        with mock.patch.object(grok_web, "da_dang_nhap", return_value=False):
            cues, lang, by = self.gather()
        self.assertEqual((cues, by, self.goi), (None, None, []))

    def meta_gan_du(self):
        """Meta AI chép GẦN ĐỦ (`phu_de_meta.MetaGanDu`, như video 71 phút ngày 16/11/2026: thiếu 1:42 = 2,4%, quá 2% nhưng dưới 5%), mang sẵn lời."""
        dg = {"du": False, "gan_du": True, "thieu_giay": 102.0, "khoang_thieu": [(1200.0, 1230.0)], "dung_sai": 85.6, "dung_sai_mem": 214.0, "tong": 4281.0}

        def meta(*a, **kw):
            self.goi.append("meta")
            raise quy_trinh.phu_de_meta.MetaGanDu("Meta AI chép lời chưa đủ: thiếu khoảng 1:42 (2%)", "zh", CUES, dg)
        self.meta_dang_nhap(meta_run=meta)

    def test_meta_gan_du_ma_grok_va_qwen_tat_thi_luu_va_dung_luon_khong_bao_loi(self):
        """Người dùng 16/11/2026: "đang chạy mà lỗi làm sao được?" (Grok và Qwen tắt để chạy thử Meta AI, Meta chép gần đủ mà cả bước lỗi)."""
        self.with_toggles(grok=False)
        self.meta_gan_du()
        ghi = {"steps": []}
        cues, lang, by = self.gather(ghi=ghi)
        self.assertEqual((by, lang, cues, self.goi), ("meta", "zh", CUES, ["meta"]))
        self.assertEqual(lib.cues_by("a1"), "meta", "bản gần đủ được LƯU: lần sau và các bước sau dùng lại")
        b = {x["key"]: x for x in ghi["steps"]}["src:meta"]
        self.assertEqual(b["status"], "done")
        self.assertIn("gần đủ", b["detail"])
        self.assertIn("20:00-20:30", b["detail"], "nêu chỗ thiếu để người dùng biết chỗ nào có thể bị im")
        self.assertIn("Grok và Qwen đang tắt", b["detail"])

    def test_meta_gan_du_thi_van_thu_grok_truoc_grok_ra_loi_thi_dung_grok(self):
        self.with_toggles()
        self.meta_gan_du()
        ghi = {"steps": []}
        cues, _, by = self.gather(ghi=ghi)
        self.assertEqual((by, cues, self.goi), ("grok", CUES, ["meta", "grok"]), "luật 2% giữ nguyên: còn nguồn nghe khác thì thử trước")
        b = {x["key"]: x for x in ghi["steps"]}["src:meta"]
        self.assertEqual(b["status"], "error")
        self.assertIn("thử Grok trước", b["detail"])
        self.assertNotEqual(lib.cues_by("a1"), "meta", "Grok ra lời thì không lưu bản gần đủ của Meta AI")

    def test_meta_gan_du_cac_nguon_sau_loi_thi_dung_ban_meta_thay_vi_bao_loi(self):
        self.with_toggles()
        self.qwen_vang()
        self.meta_gan_du()
        self.whisper(loi=AssertionError("bản gần đủ của Meta AI đứng trước nhận dạng tại máy"))
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=RuntimeError("Grok hỏng")):
            cues, lang, by = self.gather(ghi=ghi)
        self.assertEqual((by, lang, cues), ("meta", "zh", CUES))
        buoc = {x["key"]: x for x in ghi["steps"]}
        self.assertEqual(buoc["src:grok"]["status"], "error")
        self.assertEqual(buoc["src:meta"]["status"], "done", "bước Meta AI đổi từ lỗi sang xong khi dùng bản gần đủ")
        self.assertIn("các nguồn nghe sau không ra lời", buoc["src:meta"]["detail"])
        self.assertEqual(lib.cues_by("a1"), "meta")

    def test_grok_loi_thi_ghi_loi_roi_xuong_nguon_sau_chu_khong_chet(self):
        self.with_toggles()
        self.qwen_vang()
        ghi = {"steps": []}
        self.whisper()
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokWebError("Grok bận")):
            _, _, by = self.gather(ghi=ghi)
        self.assertEqual(by, "asr")
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:grok"]["status"], "error")
        self.assertIn("Grok bận", buoc["src:grok"]["detail"])

    def test_nguoi_dung_huy_thi_khong_roi_xuong_nguon_khac(self):
        self.with_toggles()
        self.whisper(loi=AssertionError("không được chạy tiếp sau khi huỷ"))
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=RuntimeError("Đã huỷ")):
            with self.assertRaises(RuntimeError) as cm:
                self.gather(job={"cancel": True})
        self.assertIn("huỷ", str(cm.exception))
        self.assertNotIn("asr", self.goi)

    def test_ban_da_luu_tu_grok_van_dung_lai_ke_ca_video_co_phu_de_cung_khi_ocr_tat(self):
        self.with_toggles(ocr=False)
        lib.save_cues("a1", "zh", CUES, by="grok")
        cues, _, by = self.gather(hard=self.HARD)
        self.assertEqual((by, cues, self.goi), ("saved", CUES, []))

    def test_ban_da_luu_tu_am_thanh_bi_bo_khi_ocr_bat_va_video_co_phu_de_cung(self):
        self.with_toggles(ocr=True)
        lib.save_cues("a1", "zh", CUES, by="grok")
        _, _, by = self.gather(hard=self.HARD)
        self.assertEqual((by, self.goi), ("ocr", ["ocr"]), "hành vi cũ khi OCR bật: video có phụ đề cứng đọc lại từ chữ trên hình")

    # ---- DeepSeek: ngoại lệ cuối (đọc chữ in trên hình) khi mọi nguồn nghe đều không ra lời
    def meta_va_grok_loi(self):
        self.meta_dang_nhap(meta_run=quy_trinh.meta_web.MetaWebError("Meta AI lỗi"))
        p = mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokWebError("Grok lỗi"))
        p.start()
        self.addCleanup(p.stop)

    def tat_ca_nguon_nghe_loi(self):
        """Meta AI, Grok lỗi và Qwen không có: mọi nguồn nghe đều không ra lời."""
        self.meta_va_grok_loi()
        self.qwen_vang()

    def test_deepseek_ngoai_le_cuoi_doc_chu_khi_moi_nguon_nghe_deu_loi_va_video_co_phu_de_cung(self):
        self.with_toggles(deepseek=True)
        self.tat_ca_nguon_nghe_loi()
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh.chat_web, "enabled", return_value=True):
            cues, _, by = self.gather(hard=self.HARD, ghi=ghi)
        self.assertEqual((by, self.goi), ("ocr", ["ocr"]))
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:deepseek"]["status"], "done")
        self.assertEqual((buoc["src:meta"]["status"], buoc["src:grok"]["status"]), ("error", "error"))

    def test_deepseek_cuoi_tat_hoac_deepseek_chua_bat_hoac_khong_co_phu_de_cung_thi_bao_loi_cac_nguon_nghe(self):
        for dsc, ds_bat, hard in ((False, True, self.HARD), (True, False, self.HARD), (True, True, None)):
            with self.subTest(deepseek_cuoi=dsc, deepseek_bat=ds_bat, hard=bool(hard)):
                self.goi.clear()
                p1 = mock.patch.object(nguon_loi_goc, "deepseek_cuoi_bat", return_value=dsc)
                p2 = mock.patch.object(quy_trinh.chat_web, "enabled", return_value=ds_bat)
                self.with_toggles()
                self.tat_ca_nguon_nghe_loi()
                with p1, p2, self.assertRaises(RuntimeError) as cm:
                    self.gather(hard=hard)
                self.assertIn("Meta AI không nghe được", str(cm.exception))
                self.assertIn("Grok không nghe được", str(cm.exception))
                self.assertNotIn("ocr", self.goi, "DeepSeek không được đọc chữ khi công tắc/điều kiện không thoả")

    def test_deepseek_cuoi_khong_doc_lai_neu_ocr_da_thu_truoc_khi_nghe(self):
        self.with_toggles(ocr=True)
        self.tat_ca_nguon_nghe_loi()
        with mock.patch.object(quy_trinh.chat_web, "enabled", return_value=True), \
                mock.patch.object(quy_trinh, "_read_hard_subs", side_effect=self._ocr_loi):
            with self.assertRaises(RuntimeError):
                self.gather(hard=self.HARD)
        self.assertEqual(self.goi.count("ocr"), 1, "OCR đã thử (và lỗi) trước khi nghe thì ngoại lệ cuối không đọc lại")

    def _ocr_loi(self, item, hard, run, job=None, **kw):
        self.goi.append("ocr")
        raise RuntimeError("DeepSeek không đọc được")

    def test_nguoi_dung_huy_luc_deepseek_doc_chu_thi_khong_nuot_loi(self):
        self.with_toggles()
        self.tat_ca_nguon_nghe_loi()
        job = {"cancel": False}

        def ocr_bi_huy(item, hard, run, job=None, **kw):
            hang["cancel"] = True                                    # người dùng bấm huỷ đúng lúc DeepSeek đang đọc chữ
            raise RuntimeError("Đã huỷ")
        hang = job
        with mock.patch.object(quy_trinh.chat_web, "enabled", return_value=True), mock.patch.object(quy_trinh, "_read_hard_subs", side_effect=ocr_bi_huy):
            with self.assertRaises(RuntimeError) as cm:
                self.gather(hard=self.HARD, job=job)
        self.assertIn("huỷ", str(cm.exception))


class GrokHetLuotChuyenQwenTest(GatherCuesTest):
    """Qwen nghe thay Grok khi Grok không dùng được (hết lượt, lỗi, chưa đăng nhập) và ghi rõ vào bước con để thông báo; Grok đang nghỉ thì đi thẳng sang Qwen."""

    def _qwen(self, job, item, lang):
        self.goi.append("qwen")
        return {"lang": lang, "cues": CUES, "by": "qwen", "nhan": NHAN}

    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(qwen_web, "da_dang_nhap", return_value=True),
                  mock.patch.object(quy_trinh.phu_de_qwen, "run", side_effect=self._qwen)):
            p.start()
            self.addCleanup(p.stop)

    def test_grok_chua_dang_nhap_thi_qwen_nghe_thay(self):
        self.with_toggles()
        ghi = {"steps": []}
        with mock.patch.object(grok_web, "da_dang_nhap", return_value=False):
            cues, _, by = self.gather(ghi=ghi)
        self.assertEqual((by, cues, self.goi), ("qwen", CUES, ["qwen"]))
        self.assertEqual({b["key"]: b for b in ghi["steps"]}["src:grok"]["status"], "skip")

    def test_nguoi_dung_huy_thi_khong_roi_xuong_nguon_khac(self):
        self.with_toggles()
        self.whisper(loi=AssertionError("không được chạy tiếp sau khi huỷ"))
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=RuntimeError("Đã huỷ")):
            with self.assertRaises(RuntimeError) as cm:
                self.gather(job={"cancel": True})
        self.assertIn("huỷ", str(cm.exception))
        self.assertEqual([x for x in self.goi if x in ("qwen", "asr")], [], "huỷ thì Qwen và whisper không chạy tiếp")

    def test_meta_va_grok_deu_loi_thi_qwen_nghe(self):
        self.with_toggles()
        self.meta_va_grok_loi()
        _, _, by = self.gather()
        self.assertEqual((by, self.goi), ("qwen", ["qwen"]))

    def test_grok_het_luot_thi_qwen_nghe_thay_va_ghi_vao_buoc(self):
        self.with_toggles()
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("Grok báo hết lượt hoặc giới hạn sử dụng.")):
            cues, _, by = self.gather(ghi=ghi)
        self.assertEqual((by, cues, self.goi), ("qwen", CUES, ["qwen"]))
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:grok"]["status"], "error")
        self.assertIn("chuyển sang Qwen", buoc["src:grok"]["detail"])
        self.assertEqual(buoc["src:qwen"]["status"], "done")

    def test_qwen_tat_thi_grok_het_luot_khong_xuong_qwen_va_khong_noi_chuyen_sang_qwen(self):
        """Người dùng 14/11/2026: công tắc riêng cho Qwen. Qwen tắt thì không hỏi Qwen và chú thích của Grok không hứa 'chuyển sang Qwen'."""
        self.with_toggles(qwen=False)
        self.whisper()                                             # nguồn sau Qwen, để gather có nguồn cuối ra kết quả
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("Grok báo hết lượt hoặc giới hạn sử dụng.")):
            _, _, by = self.gather(ghi=ghi)
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(by, "asr")
        self.assertNotIn("qwen", self.goi)
        self.assertNotIn("src:qwen", buoc, "Qwen tắt thì không có cả bước Qwen")
        self.assertNotIn("Qwen", buoc["src:grok"]["detail"])

    def test_grok_tat_nhung_qwen_bat_thi_van_nghe_bang_qwen_sau_khi_meta_loi(self):
        self.with_toggles(grok=False, qwen=True)
        self.meta_va_grok_loi()
        _, _, by = self.gather()
        self.assertEqual((by, self.goi), ("qwen", ["qwen"]), "tắt Grok không kéo theo Qwen")

    def test_che_do_chay_thu_meta_tat_ca_grok_va_qwen_thi_loi_meta_hien_thang(self):
        """Tắt cả Grok và Qwen để chạy thử Meta AI: Meta lỗi thì KHÔNG có nguồn nào che, thông báo nêu rõ vì sao không còn nguồn nào."""
        self.with_toggles(grok=False, qwen=False, deepseek=False)
        ghi = {"steps": []}
        self.meta_dang_nhap(meta_run=quy_trinh.meta_web.MetaWebError("Meta AI không thấy ô chọn file"))
        with self.assertRaises(Exception):
            self.gather(ghi=ghi)
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:meta"]["status"], "error")
        self.assertIn("không thấy ô chọn file", buoc["src:meta"]["detail"])
        self.assertIn("Grok và Qwen đang tắt", buoc["src:meta"]["detail"])
        self.assertNotIn("src:grok", buoc)
        self.assertNotIn("src:qwen", buoc)
        self.assertEqual(self.goi, [], "Grok và Qwen không được gọi")

    def test_che_do_chay_thu_meta_thanh_cong_thi_dung_ket_qua_meta(self):
        self.with_toggles(grok=False, qwen=False)
        self.meta_dang_nhap()
        _, _, by = self.gather()
        self.assertEqual((by, self.goi), ("meta", ["meta"]))

    def test_grok_loi_thuong_khong_phai_het_luot_thi_cung_xuong_qwen(self):
        self.with_toggles()
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokWebError("Grok bận")):
            _, _, by = self.gather()
        self.assertEqual((by, self.goi), ("qwen", ["qwen"]), "Grok lỗi thường cũng rơi xuống Qwen (không chỉ khi hết lượt)")

    def test_grok_dang_nghi_vi_het_luot_thi_di_thang_sang_qwen_khong_dung_grok(self):
        self.with_toggles()
        ghi = {"steps": []}
        with mock.patch.object(grok_web, "dang_het_luot", return_value=True), mock.patch.object(grok_web, "con_lai_het_luot", return_value=600):
            _, _, by = self.gather(ghi=ghi)
        self.assertEqual((by, self.goi), ("qwen", ["qwen"]), "Grok đang nghỉ thì không tải âm thanh lên Grok")
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:grok"]["status"], "skip")
        self.assertIn("10 phút", buoc["src:grok"]["detail"])

    def test_qwen_dang_nghi_gui_file_thi_bo_qua_ngay_va_ghi_ly_do(self):
        """Lỗi AI web #55 (20/11/2026): Qwen từ chối tải file lên ("Upload failed") thì nghỉ gửi file; trong lúc nghỉ không tải âm thanh lên Qwen (mỗi lần mất ~60 giây để hỏng)."""
        self.with_toggles()
        ghi = {"steps": []}
        with mock.patch.object(qwen_web, "dang_hong_tai_len", return_value=True), mock.patch.object(qwen_web, "con_lai_tai_len_hong", return_value=900),                 mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("hết lượt")):
            with self.assertRaises(RuntimeError):
                self.gather(ghi=ghi)
        self.assertEqual(self.goi, [], "Qwen không được gọi")
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:qwen"]["status"], "skip")
        self.assertIn("nghỉ gửi file", buoc["src:qwen"]["detail"])
        self.assertIn("15 phút", buoc["src:qwen"]["detail"])

    def test_qwen_chua_dang_nhap_thi_ghi_ly_do_va_bao_loi_ro(self):
        self.with_toggles()
        ghi = {"steps": []}
        with mock.patch.object(qwen_web, "da_dang_nhap", return_value=False), \
                mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("hết lượt")):
            with self.assertRaises(RuntimeError) as cm:
                self.gather(ghi=ghi)
        self.assertEqual(self.goi, [])
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:qwen"]["status"], "skip")
        self.assertIn("Qwen chưa đăng nhập", buoc["src:qwen"]["detail"])
        self.assertIn("Grok không nghe được", str(cm.exception))

    def test_qwen_cung_loi_thi_xuong_whisper_va_loi_nho_ca_hai(self):
        self.with_toggles()
        self.whisper()
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("hết lượt")), \
                mock.patch.object(quy_trinh.phu_de_qwen, "run", side_effect=qwen_web.QwenHetLuot("Qwen hết lượt")):
            _, _, by = self.gather()
        self.assertEqual(by, "asr")
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=False), \
                mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("hết lượt")), \
                mock.patch.object(quy_trinh.phu_de_qwen, "run", side_effect=qwen_web.QwenWebError("Qwen không nhận file")):
            with self.assertRaises(RuntimeError) as cm:
                self.gather()
        self.assertIn("Qwen cũng lỗi", str(cm.exception))

    def test_nguoi_dung_huy_luc_qwen_nghe_thi_khong_roi_xuong_nguon_khac(self):
        self.with_toggles()
        job = {"cancel": False}

        def qwen_bi_huy(j, item, lang):
            job["cancel"] = True                                     # người dùng bấm huỷ trong lúc Qwen đang nghe
            raise RuntimeError("Đã huỷ")
        self.whisper(loi=AssertionError("không được chạy tiếp sau khi huỷ"))
        with mock.patch.object(quy_trinh.phu_de_grok, "run", side_effect=grok_web.GrokHetLuot("hết lượt")), \
                mock.patch.object(quy_trinh.phu_de_qwen, "run", side_effect=qwen_bi_huy):
            with self.assertRaises(RuntimeError) as cm:
                self.gather(job=job)
        self.assertIn("huỷ", str(cm.exception))

    def test_ban_da_luu_tu_qwen_duoc_dung_lai_nhu_ban_grok(self):
        self.with_toggles()
        lib.save_cues("a1", "zh", CUES, by="qwen")
        cues, _, by = self.gather()
        self.assertEqual((by, cues, self.goi), ("saved", CUES, []))


class PhuDeQwenRunTest(Base):
    """`phu_de_qwen.run` dùng chung `phu_de_grok.run` nhưng nghe bằng Qwen, lưu `by="qwen"` và điểm dừng riêng."""

    def test_nghe_bang_qwen_luu_by_qwen_va_khong_goi_grok(self):
        from backend.phu_de.services import phu_de_qwen
        goi = []

        def qwen_nghe(tep, lenh, **kw):
            goi.append(tep)
            return "0.0 | binh_thuong | 你好\n3.0 | gian | 你敢骗我？！\n5.0 | buon | 再见……\nDONE"
        with mock.patch.object(phu_de_grok, "_tach_am_thanh", side_effect=lambda nguon, bd, dai, out: str(out)), \
                mock.patch.object(phu_de_grok.moc_giong_noi, "doc_muc_db", return_value=None), \
                mock.patch.object(phu_de_grok.moc_giong_noi, "ghim_dong", side_effect=lambda dong, db=None: (dong, 0)), \
                mock.patch.object(qwen_web, "nghe_am_thanh", side_effect=qwen_nghe), \
                mock.patch.object(grok_web, "nghe_am_thanh", side_effect=AssertionError("Qwen nghe thì không gọi Grok")):
            job: dict = {}
            out = phu_de_qwen.run(job, lib.get_item("a1"), "zh")
        self.assertEqual(out["by"], "qwen")
        self.assertEqual(len(goi), 1)
        self.assertEqual(lib.cues_by("a1"), "qwen")
        self.assertEqual(lib.get_nhan_cues("a1", out["cues"]), ["binh_thuong", "gian", "buon"])
        self.assertIn("Qwen", job["stage"])

    def test_mac_dinh_qwen_gui_tron_mot_file_nhu_grok_khong_cat_nho(self):
        from backend.phu_de.services import phu_de_qwen
        if os.environ.get("QWEN_NGHE_DOAN"):
            self.skipTest("QWEN_NGHE_DOAN đang được đặt trong môi trường")
        self.assertIsNone(qwen_web.NGHE_DOAN_GIAY, "mặc định không cắt nhỏ: dùng mức của Grok")
        self.assertIsNone(phu_de_qwen.nguon()["doan_giay"])
        self.assertEqual(phu_de_grok.ke_hoach(7200, qwen_web.NGHE_DOAN_GIAY), [(0.0, 7200.0)], "video 2 giờ gửi trọn một lần")

    def test_chia_doan_theo_do_dai_cua_qwen_khong_phai_cua_grok(self):
        kh = phu_de_grok.ke_hoach(1250, 600)
        self.assertEqual(len(kh), 3)
        self.assertAlmostEqual(sum(d for _b, d in kh), 1250, places=2)
        self.assertEqual(phu_de_grok.ke_hoach(1250), [(0.0, 1250.0)], "mặc định (Grok) vẫn gửi trọn một lần")


class BuocCamXucDungNhanNgheTest(Base):
    def _chay(self, lib_item="a1"):
        job: dict = {}
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=CUES, src_lang="zh", langs=["vi"])
        import threading
        with mock.patch.object(chat_web, "enabled", return_value=True), \
                mock.patch.object(chat_web, "ask", side_effect=AssertionError("đã có nhãn nghe được thì không nhờ DeepSeek đoán")), \
                mock.patch.object(chat_web, "reset_session"):
            nhan = long_tieng._buoc_cam_xuc(job, req, CUES, lib_item, None, [], threading.Lock())
        return job, nhan

    def test_co_nhan_grok_nghe_thi_dung_thang_va_khong_hoi_deepseek(self):
        lib.save_cues("a1", "zh", CUES, by="grok")
        lib.save_nhan_cues("a1", CUES, NHAN)
        job, nhan = self._chay()
        self.assertEqual(nhan, NHAN)
        b = next(b for b in job["steps"] if b["key"] == "emotion")
        self.assertEqual(b["status"], "done")
        self.assertIn("Grok", b["detail"])
        self.assertIn("2/3 dòng có biểu cảm", b["detail"])

    def test_nhan_la_trong_file_duoc_doi_thanh_binh_thuong(self):
        lib.save_cues("a1", "zh", CUES, by="grok")
        lib.save_nhan_cues("a1", CUES, ["vui", "khong_co_nhan_nay", "buon"])
        _, nhan = self._chay()
        self.assertEqual(nhan, ["vui", "binh_thuong", "buon"])

    def test_khong_co_nhan_nghe_duoc_thi_van_hoi_deepseek_nhu_cu(self):
        lib.save_cues("a1", "zh", CUES, by="asr")
        with mock.patch.object(chat_web, "enabled", return_value=True), \
                mock.patch.object(chat_web, "ask", return_value="1|binh_thuong\n2|gian\n3|buon\nDONE") as ask, \
                mock.patch.object(chat_web, "reset_session"):
            import threading
            nhan = long_tieng._buoc_cam_xuc({}, DubJob(video=EditSource(kind="library", ref="a1"), cues=CUES, src_lang="zh", langs=["vi"]),
                                             CUES, "a1", None, [], threading.Lock())
        self.assertEqual(nhan, NHAN)
        self.assertEqual(ask.call_count, 1)


if __name__ == "__main__":
    unittest.main()
