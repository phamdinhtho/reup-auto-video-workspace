"""Tổng quan "Cần chú ý" (he_thong/services/chu_y.py): gom việc cần người để mắt tới."""

from datetime import datetime
import time
import unittest
from unittest import mock

from backend.he_thong.services import chu_y
from backend.kho_video.services import kho

GIB = 1024 ** 3


def _muc(ma, tieu_de="V", quy_trinh=None, gui_studio=None, **tuy_chon):
    return {"id": ma, "title": tieu_de, "missing": False, "product": None, "flow": quy_trinh, "publish": gui_studio, **tuy_chon}


class GomChuYTest(unittest.TestCase):
    def gom(self, cac_muc=(), cookie=None, cac_luot=(), dung_luong_con=50 * GIB, hien_tai=1000.0):
        return chu_y.gom_chu_y(list(cac_muc), cookie or {"platforms": []}, list(cac_luot), dung_luong_con, hien_tai)

    def test_khong_co_muc_can_chu_y(self):
        self.assertEqual(self.gom([_muc("a", quy_trinh={"status": "done"})]), [])

    def test_video_loi_hien_tieu_de_va_nguyen_nhan(self):
        muc = self.gom([_muc("a", "Phim", quy_trinh={"status": "error", "error": "hết hạn mức", "attempts": 2})])[0]
        self.assertEqual((muc["level"], muc["href"]), ("error", "library.html?open=a"))
        self.assertIn("Phim", muc["title"])
        self.assertIn("hết hạn mức", muc["detail"])
        self.assertIn("2 lần", muc["detail"])

    def test_nhieu_loi_duoc_gom_thanh_mot_dong(self):
        cac_muc = [_muc(f"i{so}", quy_trinh={"status": "error", "error": "x"}) for so in range(8)]
        ket_qua = self.gom(cac_muc)
        self.assertEqual(len([muc for muc in ket_qua if muc["key"].startswith("flow:i")]), chu_y.MUC_HIEN_RIENG)
        self.assertIn("3 video", next(muc for muc in ket_qua if muc["key"] == "flow:more")["title"])

    def test_bo_qua_thanh_pham_va_file_thieu(self):
        trang_thai_loi = {"status": "error", "error": "x"}
        self.assertEqual(self.gom([_muc("p", quy_trinh=trang_thai_loi, product="Quy trình A"), _muc("m", quy_trinh=trang_thai_loi, missing=True)]), [])

    def test_tam_dung_la_canh_bao_va_loi_dung_truoc(self):
        ket_qua = self.gom([_muc("p", quy_trinh={"status": "paused"}), _muc("e", quy_trinh={"status": "error", "error": "x"})])
        self.assertEqual([muc["level"] for muc in ket_qua], ["error", "warn"])

    def test_loi_studio_la_canh_bao_den_khi_het_luot_tu_gui_lai(self):
        muc = self.gom([_muc("a", gui_studio={"status": "error", "error": "Studio tắt", "attempts": 1})])[0]
        self.assertEqual(muc["level"], "warn")
        self.assertIn("Còn 2 lần", muc["detail"])
        ket_qua = self.gom([_muc("a", gui_studio={"status": "error", "error": "Studio tắt", "attempts": 3})])[0]
        self.assertEqual(ket_qua["level"], "error")
        self.assertIn("gửi tay", ket_qua["detail"])
        self.assertEqual(self.gom([_muc("a", gui_studio={"status": "published"})]), [])

    def test_cookie_het_han_va_sap_het_han(self):
        trang_thai = {"platforms": [{"platform": "Bilibili", "expired": True}, {"platform": "Douyin", "expiring_soon": True, "expires_at": "2026-10-20T00:00:00+00:00"},
                                     {"platform": "TikTok"}]}
        ket_qua = self.gom(cookie=trang_thai)
        self.assertEqual([(muc["level"], muc["do"]) for muc in ket_qua], [("error", "settings"), ("warn", "settings")])
        self.assertIn("2026-10-20", ket_qua[1]["detail"])

    def test_nguong_dung_luong_o_dia(self):
        self.assertEqual(self.gom(dung_luong_con=20 * GIB), [])
        self.assertEqual(self.gom(dung_luong_con=None), [])
        self.assertEqual(self.gom(dung_luong_con=8 * GIB)[0]["level"], "warn")
        muc = self.gom(dung_luong_con=2 * GIB)[0]
        self.assertEqual(muc["level"], "error")
        self.assertIn("2.0 GB", muc["title"])

    def test_loi_quy_trinh_chi_hien_khi_vua_xong(self):
        luot = {"id": "r", "workflow_id": "w", "name": "A", "status": "error", "error": "ffmpeg thiếu", "finished_at": 900.0}
        self.assertEqual(self.gom(cac_luot=[luot])[0]["href"], "schedule.html")
        self.assertEqual(self.gom(cac_luot=[{**luot, "finished_at": 900.0}], hien_tai=900.0 + chu_y.LOI_GAN_DAY + 1), [])
        self.assertEqual(self.gom(cac_luot=[{**luot, "status": "running"}]), [])

    def test_tong_so_muc_co_gioi_han(self):
        cac_muc = [_muc(f"i{so}", quy_trinh={"status": "paused"}) for so in range(30)]
        trang_thai = {"platforms": [{"platform": nen_tang, "expired": True} for nen_tang in "ABCDEFGHIJKLMN"]}
        self.assertEqual(len(self.gom(cac_muc, trang_thai)), chu_y.MUC_TOI_DA)


class ChupTrangThaiTest(unittest.TestCase):
    def test_chup_trang_thai_dem_so_loi(self):
        with mock.patch.object(kho, "list_items", return_value=[]), \
                mock.patch.object(kho, "public_item", side_effect=lambda muc: muc), \
                mock.patch.object(chu_y.cookie, "trang_thai", return_value={"platforms": [{"platform": "Bilibili", "expired": True}]}), \
                mock.patch.object(chu_y.quy_trinh, "public_runs", return_value=[]), \
                mock.patch.object(chu_y.lich_tang, "viec_loi_gan_day", return_value=[]), mock.patch.object(chu_y, "_thu_thap_thanh_pham", return_value=[]), \
                mock.patch.object(chu_y, "_dung_luong_con_lai", return_value=100 * GIB):
            du_lieu = chu_y.chup_trang_thai()
        self.assertEqual((du_lieu["errors"], len(du_lieu["entries"])), (1, 1))

    def _chup(self, **patch):
        with mock.patch.object(kho, "list_items", return_value=[]), mock.patch.object(kho, "public_item", side_effect=lambda muc: muc), \
                mock.patch.object(chu_y.cookie, "trang_thai", return_value={"platforms": []}), mock.patch.object(chu_y.quy_trinh, "public_runs", return_value=[]), \
                mock.patch.object(chu_y, "_dung_luong_con_lai", return_value=100 * GIB), \
                mock.patch.object(chu_y.lich_tang, "viec_loi_gan_day", **patch.get("viec", {"return_value": []})), \
                mock.patch.object(chu_y, "_thu_thap_thanh_pham", **patch.get("tp", {"return_value": []})):
            return chu_y.chup_trang_thai()

    def test_viec_lich_loi_vao_muc_can_chu_y(self):
        du_lieu = self._chup(viec={"return_value": [{"tang": "xu_ly", "ten": "Xử lý A", "loi": "Meta AI chưa đăng nhập", "luc": 1.0, "bat": True}]})
        self.assertEqual((du_lieu["errors"], du_lieu["entries"][0]["href"]), (1, "tang.html"))

    def test_nguon_phu_loi_thi_bo_qua_phan_do_chu_khong_hong_ca_trang(self):
        du_lieu = self._chup(viec={"side_effect": RuntimeError("DB khoá")}, tp={"side_effect": RuntimeError("không kiểm được")})
        self.assertEqual(du_lieu["entries"], [])


def _tp(ma="p", san_sang=True, tuoi_gio=30, co_viec=False, ly_do=(), **them):
    return {"id": ma, "title": f"TP {ma}", "quy_trinh": "QT", "san_sang": san_sang, "ly_do": list(ly_do), "tuoi_gio": tuoi_gio, "co_viec_dang_bat": co_viec, **them}


class ThanhPhamCanChuYTest(unittest.TestCase):
    def gom(self, cac_tp=(), viec_loi=()):
        return chu_y.gom_chu_y([], {"platforms": []}, [], 50 * GIB, 1000.0, viec_loi=list(viec_loi), cac_tp=list(cac_tp))

    def test_thanh_pham_ket_o_cong_studio_nhac_kem_ly_do_va_lien_ket(self):
        muc = self.gom([_tp(san_sang=False, ly_do=["Bước «Ảnh bìa tiếng Việt»: chưa làm", "khác"])])[0]
        self.assertEqual((muc["level"], muc["href"], muc["key"]), ("warn", "ket-qua.html", "tp-ket:p"))
        self.assertIn("Ảnh bìa tiếng Việt", muc["detail"])
        self.assertIn("duyệt thủ công", muc["detail"])

    def test_cho_dang_qua_24_gio_ma_khong_co_viec_dang_bat_thi_nhac(self):
        muc = self.gom([_tp(tuoi_gio=30)])[0]
        self.assertEqual((muc["level"], muc["href"], muc["key"]), ("warn", "tang.html", "tp-cho:p"))
        self.assertIn("30 giờ", muc["detail"])

    def test_khong_nhac_khi_moi_lam_xong_hoac_da_co_viec_dang_bat(self):
        self.assertEqual(self.gom([_tp(tuoi_gio=3)]), [])
        self.assertEqual(self.gom([_tp(tuoi_gio=99, co_viec=True)]), [])

    def test_khong_nhac_hai_lan_cho_mot_thanh_pham_ket(self):
        self.assertEqual([m["key"] for m in self.gom([_tp(san_sang=False, tuoi_gio=99, ly_do=["x"])])], ["tp-ket:p"])

    def test_nhieu_thanh_pham_duoc_gom_thanh_mot_dong(self):
        cac_tp = [_tp(f"p{so}", san_sang=False, ly_do=["x"]) for so in range(8)]
        ket_qua = self.gom(cac_tp)
        self.assertEqual(len([m for m in ket_qua if m["key"].startswith("tp-ket:p")]), chu_y.MUC_HIEN_RIENG)
        self.assertIn("3 thành phẩm", next(m for m in ket_qua if m["key"] == "tp-ket:more")["title"])

    def test_viec_lich_loi_o_tren_va_gom_dong_thua(self):
        viec = [{"tang": "luu_tru", "ten": f"V{so}", "loi": "412", "luc": 1.0, "bat": True} for so in range(7)]
        ket_qua = self.gom([_tp(san_sang=False, ly_do=["x"])], viec)
        self.assertEqual(ket_qua[0]["level"], "error")
        self.assertIn("Lưu trữ", ket_qua[0]["title"])
        self.assertIn("2 việc lịch", next(m for m in ket_qua if m["key"] == "tang:more")["title"])
        self.assertEqual(ket_qua[-1]["level"], "warn")


class ThuThapThanhPhamTest(unittest.TestCase):
    def _chay(self, cac_muc, kiem_tra, viec_dang, hien_tai=None):
        with mock.patch.object(kho, "list_items", return_value=cac_muc), mock.patch.object(chu_y.lich_tang, "danh_sach", return_value=viec_dang), \
                mock.patch("backend.tang.services.san_sang.kiem_tra", side_effect=lambda ma: kiem_tra[ma]):
            return chu_y._thu_thap_thanh_pham(time.time() if hien_tai is None else hien_tai)

    def test_chi_xet_thanh_pham_chua_dang_va_tinh_tuoi_theo_gio(self):
        def tp(ma, **k):
            return {"id": ma, "title": ma, "product": {"workflow": "QT", "source_id": "g"}, "added_at": "2020-01-01T00:00:00", **k}
        cac_muc = [tp("a"), tp("b", completed=True), tp("c", publish={"status": "sent"}), tp("d", archived=True), {"id": "g", "title": "gốc"}]
        ket = self._chay(cac_muc, {"a": (False, ["thiếu bước"])}, [])
        self.assertEqual([k["id"] for k in ket], ["a"])
        self.assertFalse(ket[0]["san_sang"])
        self.assertEqual(ket[0]["ly_do"], ["thiếu bước"])
        self.assertGreater(ket[0]["tuoi_gio"], 1000)

    def test_co_viec_dang_bat_phu_quy_trinh_cua_thanh_pham(self):
        tp = {"id": "a", "title": "a", "product": {"workflow": "QT", "source_id": "g"}, "added_at": "2020-01-01T00:00:00"}

        def dang(qt, bat=True, loai="dang_thanh_pham"):
            return {"loai": loai, "bat": bat, "ten": "x", "tham_so": {"quy_trinh": qt}}
        self.assertTrue(self._chay([tp], {"a": (True, [])}, [dang("QT")])[0]["co_viec_dang_bat"])
        self.assertTrue(self._chay([tp], {"a": (True, [])}, [dang(None)])[0]["co_viec_dang_bat"])              # không lọc quy trình: đăng mọi quy trình
        self.assertFalse(self._chay([tp], {"a": (True, [])}, [dang("QT_KHAC")])[0]["co_viec_dang_bat"])
        self.assertFalse(self._chay([tp], {"a": (True, [])}, [dang("QT", bat=False)])[0]["co_viec_dang_bat"])   # việc đang tắt không tính
        self.assertFalse(self._chay([tp], {"a": (True, [])}, [dang("QT", loai="quet_noi_dung")])[0]["co_viec_dang_bat"])

    def test_added_at_hong_thi_tuoi_bang_0(self):
        tp = {"id": "a", "title": "a", "product": {"workflow": "QT", "source_id": "g"}, "added_at": "không phải ngày"}
        self.assertEqual(self._chay([tp], {"a": (True, [])}, [])[0]["tuoi_gio"], 0.0)

    def test_chi_doc_buoc_chan_cua_thanh_pham_ket(self):
        tp = {"id": "a", "title": "a", "product": {"workflow": "QT", "source_id": "g"}, "added_at": "2020-01-01T00:00:00"}
        chan = {"nguon": "g", "buoc": [{"key": "newcover", "label": "Ảnh bìa", "state": "failed", "error": "x", "at": 1.0}]}
        with mock.patch("backend.tang.services.san_sang.buoc_chan", return_value=chan) as goi:
            self.assertEqual(self._chay([tp], {"a": (False, ["x"])}, [])[0]["chan"], chan)
            self.assertIsNone(self._chay([tp], {"a": (True, [])}, [])[0]["chan"])
        self.assertEqual(goi.call_count, 1, "thành phẩm đủ điều kiện thì không tốn công tìm bước chặn")


LOI_GEMINI = ("AI không tạo được ảnh bìa mới: Gemini: Chưa đăng nhập Gemini hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.. Meta AI: Meta AI không tạo ảnh mà "
              "trả lời bằng chữ: “Hôm nay Đã xảy ra lỗi”")


def _ket(ma, nguon, buoc="newcover", loi=LOI_GEMINI, luc=100.0, nhan="Ảnh bìa mới bằng AI"):
    return _tp(ma, san_sang=False, ly_do=[f"Bước «{nhan}»: lỗi ({loi})"], chan={"nguon": nguon, "buoc": [{"key": buoc, "label": nhan, "state": "failed", "error": loi, "at": luc}]})


class GomTheoNguyenNhanTest(unittest.TestCase):
    """26/11/2026: thành phẩm kẹt cùng một bước thành MỘT dòng (lỗi chung, nguyên nhân đã hết chưa, lệnh làm lại cả nhóm cho bước làm lại tại chỗ)."""

    def gom(self, cac_tp):
        with mock.patch.object(chu_y, "_nguyen_nhan_da_het", return_value=""):
            return chu_y.gom_chu_y([], {"platforms": []}, [], 50 * GIB, 1000.0, viec_loi=[], cac_tp=list(cac_tp))

    def test_ba_thanh_pham_cung_ket_o_anh_bia_thanh_mot_dong_co_lenh_lam_lai(self):
        loi_meta_khac = LOI_GEMINI.replace("trả lời bằng chữ", "tạo xong ảnh sau 240 giây")
        ket_qua = self.gom([_ket("p1", "g1"), _ket("p2", "g2", loi=loi_meta_khac), _ket("p3", "g2")])
        self.assertEqual([m["key"] for m in ket_qua], ["tp-ket:buoc:newcover"])
        muc = ket_qua[0]
        self.assertIn("3 thành phẩm kẹt ở bước «Ảnh bìa mới bằng AI»", muc["title"])
        self.assertIn("Lỗi chung: AI không tạo được ảnh bìa mới: Gemini: Chưa đăng nhập Gemini hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.", muc["detail"])
        self.assertNotIn("240 giây", muc["detail"], "chỉ phần lỗi giống nhau, không lặp phần riêng của từng video")
        self.assertEqual(muc["do"], {"kieu": "lam_lai_buoc", "buoc": "newcover", "nhan_buoc": "Ảnh bìa mới bằng AI", "nguon": ["g1", "g2"], "nhan": "Làm lại cả 3"})

    def test_mot_thanh_pham_giu_dong_cu_kem_lenh(self):
        muc = self.gom([_ket("p1", "g1")])[0]
        self.assertEqual(muc["key"], "tp-ket:p1")
        self.assertEqual(muc["do"]["nhan"], "Làm lại bước này")

    def test_buoc_lam_lai_keo_theo_ca_video_thi_khong_co_nut_hang_loat(self):
        muc = self.gom([_ket("p1", "g1", buoc="translate", nhan="Dịch"), _ket("p2", "g2", buoc="translate", nhan="Dịch")])[0]
        self.assertEqual(muc["key"], "tp-ket:buoc:translate")
        self.assertIsNone(muc["do"], "làm lại bước Dịch xoá kết quả các bước sau: không làm hàng loạt từ Tổng quan")

    def test_khac_buoc_thi_khac_dong_va_khong_ro_buoc_thi_dong_rieng(self):
        ket_qua = self.gom([_ket("p1", "g1"), _ket("p2", "g2", buoc="translate", nhan="Dịch"), _tp("p3", san_sang=False, ly_do=["Thành phẩm không còn file video trong Kho"])])
        self.assertEqual([m["key"] for m in ket_qua], ["tp-ket:p1", "tp-ket:p2", "tp-ket:p3"])
        self.assertIsNone(ket_qua[2]["do"])

    def test_loi_chung_khong_co_phan_giong_thi_lay_loi_dau(self):
        self.assertEqual(chu_y._loi_chung(["Lỗi A hoàn toàn khác", "Chuyện B"]), "Lỗi A hoàn toàn khác")
        self.assertEqual(chu_y._loi_chung([None, ""]), "")

    def test_nguyen_nhan_da_het_khi_ai_dang_nhap_lai_sau_lan_loi(self):
        gemini = mock.Mock()
        gemini.status.return_value = {"logged_in_at": "2026-11-25T21:04:24"}
        sau = datetime(2026, 11, 25, 21, 4, 24).timestamp()
        with mock.patch("importlib.import_module", return_value=gemini):
            self.assertIn("Gemini đã đăng nhập lại lúc 21:04 25/11", chu_y._nguyen_nhan_da_het([LOI_GEMINI], [sau - 3600]))
            self.assertEqual(chu_y._nguyen_nhan_da_het([LOI_GEMINI], [sau + 60]), "", "lỗi xảy ra SAU lần đăng nhập: chưa hết")
            self.assertEqual(chu_y._nguyen_nhan_da_het(["Meta AI lỗi"], [sau - 3600]), "")


class TuLamLucNaoTest(unittest.TestCase):
    """27/11/2026: 5 thành phẩm kẹt cả ngày mà "Cần chú ý" chỉ ghi "chưa xong", che mất vòng kẹt. Nay nói lần tự chạy nào sẽ làm tiếp (mức thông tin,
    không đếm vào "cần chú ý"), hoặc vì sao không có lần nào và lỗi lần cuối (cảnh báo)."""

    NEXT = datetime(2026, 11, 27, 18, 7).timestamp()

    def hang(self, vi_tri, lich=True):
        return {"wf_id": "w1", "wf": "QT", "vi_tri": vi_tri, "limit": 1, "lich": lich, "kieu_lich": "interval", "next_run": self.NEXT if lich else None}

    def gom(self, cac_tp):
        with mock.patch.object(chu_y, "_nguyen_nhan_da_het", return_value=""), mock.patch.object(chu_y.time, "time", return_value=self.NEXT - 3600):
            return chu_y.gom_chu_y([], {"platforms": []}, [], 50 * GIB, 1000.0, viec_loi=[], cac_tp=list(cac_tp))

    def test_moi_thanh_pham_deu_se_tu_lam_thi_la_thong_tin(self):
        muc = self.gom([_ket("p1", "g1", buoc="translate", nhan="Dịch", loi=None) | {"tu_lam": self.hang(0)},
                        _ket("p2", "g2", buoc="translate", nhan="Dịch", loi=None) | {"tu_lam": self.hang(1)}])[0]
        self.assertEqual(muc["level"], chu_y.THONG_TIN)
        self.assertEqual(muc["title"], "2 thành phẩm đang chờ làm lại bước «Dịch»")
        self.assertIn("Sẽ tự làm tiếp: quy trình «QT» chạy kế tiếp 18:07, mỗi lần 1 video (đứng thứ 1 đến 2 trong hàng).", muc["detail"])

    def test_co_video_khong_ai_lam_tiep_thi_canh_bao_kem_loi_lan_cuoi(self):
        muc = self.gom([_ket("p1", "g1") | {"tu_lam": self.hang(0)},
                        _ket("p2", "g2") | {"tu_lam": None, "loi_cu": ("Gemini: Chưa đăng nhập Gemini hoặc phiên đã hết hạn", 50.0)}])[0]
        self.assertEqual(muc["level"], chu_y.CANH_BAO)
        self.assertIn("2 thành phẩm kẹt ở bước", muc["title"])
        self.assertIn("1 video không có lần tự chạy nào làm tiếp.", muc["detail"])
        self.assertIn("Lỗi lần cuối: Gemini: Chưa đăng nhập Gemini hoặc phiên đã hết hạn.", muc["detail"])
        self.assertEqual(muc["do"]["nhan"], "Làm lại cả 2", "vẫn có nút làm lại")

    def test_quy_trinh_tat_lich_thi_noi_ro(self):
        muc = self.gom([_ket("p1", "g1") | {"tu_lam": self.hang(0, lich=False)}])[0]
        self.assertEqual(muc["level"], chu_y.CANH_BAO)
        self.assertIn("Không có lần tự chạy nào làm tiếp (quy trình «QT» đang tắt lịch tự chạy).", muc["detail"])

    def doi_ai(self, den=None, lich=True, ly_do="Gemini đang nghỉ vì hết hạn mức tạo ảnh và chưa có Meta AI dự phòng"):
        return {"wf_id": "w1", "wf": "QT", "limit": 1, "lich": lich, "tam_dung": False, "next_run": self.NEXT if lich else None, "doi_ai": ly_do, "doi_den": den}

    def test_gemini_nghi_thi_noi_dang_doi_ai_va_la_thong_tin(self):
        """06/12/2026: video chỉ còn thiếu ảnh bìa mà Gemini đang nghỉ vì hết hạn mức: tự hết, nên là mức thông tin và nói lúc nào làm tiếp."""
        muc = self.gom([_ket("p1", "g1") | {"tu_lam": self.doi_ai(den=self.NEXT)}])[0]
        self.assertEqual(muc["level"], chu_y.THONG_TIN)
        self.assertIn("Đang đợi AI tạo ảnh bìa: Gemini đang nghỉ vì hết hạn mức tạo ảnh và chưa có Meta AI dự phòng; lần tự chạy của quy trình «QT» "
                      "sau 18:07 sẽ làm tiếp.", muc["detail"])
        self.assertNotIn("Không có lần tự chạy", muc["detail"])

    def test_chua_co_ai_tao_anh_thi_canh_bao_va_noi_can_bat_ai(self):
        muc = self.gom([_ket("p1", "g1") | {"tu_lam": self.doi_ai(ly_do="chưa có AI tạo ảnh nào dùng được (bật Gemini hoặc đăng nhập Meta AI ở trang AI)")}])[0]
        self.assertEqual(muc["level"], chu_y.CANH_BAO)
        self.assertIn("Đang đợi AI tạo ảnh bìa: chưa có AI tạo ảnh nào dùng được (bật Gemini hoặc đăng nhập Meta AI ở trang AI). "
                      "Không có lần tự chạy nào làm tiếp.", muc["detail"])
        self.assertNotIn("tắt lịch", muc["detail"], "quy trình VẪN có lịch: không đổ lỗi cho lịch")

    def test_doi_ai_ma_quy_trinh_tat_lich_thi_noi_ca_hai(self):
        muc = self.gom([_ket("p1", "g1") | {"tu_lam": self.doi_ai(den=self.NEXT, lich=False)}])[0]
        self.assertEqual(muc["level"], chu_y.CANH_BAO)
        self.assertIn("Không có lần tự chạy nào làm tiếp (quy trình «QT» đang tắt lịch tự chạy).", muc["detail"])

    def test_tron_doi_ai_va_xep_hang(self):
        muc = self.gom([_ket("p1", "g1") | {"tu_lam": self.hang(0)}, _ket("p2", "g2") | {"tu_lam": self.doi_ai(den=self.NEXT)}])[0]
        self.assertEqual(muc["level"], chu_y.THONG_TIN)
        self.assertIn("Sẽ tự làm tiếp: quy trình «QT» chạy kế tiếp 18:07, mỗi lần 1 video (đứng thứ 1 trong hàng). 1 video đang đợi AI tạo ảnh bìa: ",
                      muc["detail"])

    def test_muc_thong_tin_xuong_cuoi(self):
        ket_qua = self.gom([_ket("p1", "g1", buoc="translate", nhan="Dịch") | {"tu_lam": self.hang(0)}, _ket("p2", "g2")])
        self.assertEqual([m["level"] for m in ket_qua], [chu_y.CANH_BAO, chu_y.THONG_TIN])


class HangTuChayTest(unittest.TestCase):
    """`quy_trinh.hang_tu_chay` / `loi_lan_cuoi`: cùng thứ tự với lần chạy thật (video làm lại trước video mới), lỗi mới nhất trong lịch sử. Lịch tự chạy là
    việc «Chạy quy trình» ĐANG BẬT ở tầng Xử lý (29/11/2026); lịch riêng `schedule` của quy trình còn bật cũng không tính."""

    VIEC = [{"loai": "chay_quy_trinh", "bat": True, "tham_so": {"workflow_id": "w1"}, "lan_toi": 2_000_000_000.0},
            {"loai": "chay_quy_trinh", "bat": False, "tham_so": {"workflow_id": "w1"}, "lan_toi": None},
            {"loai": "kiem_phien_ai", "bat": True, "tham_so": {}, "lan_toi": 1.0}]

    def test_thu_tu_va_loi_lan_cuoi(self):
        from backend.tu_dong_hoa.services import quy_trinh
        wf = {"id": "w1", "name": "QT", "limit": 1, "options": {"langs": ["vi"]}, "sources": [],
              "schedule": {"enabled": True, "mode": "interval", "every_hours": 3, "next_run": 2_000_000_000.0},
              "history": [{"finished_at": 20, "items": [{"id": "lai", "status": "done", "cover": "error", "cover_error": "Lỗi ảnh bìa mới hơn"}]},
                          {"finished_at": 10, "items": [{"id": "lai", "status": "error", "error": "Lỗi cũ"}]}]}
        snap = [({"id": "moi"}, {"flow": None}), ({"id": "lai"}, {"flow": None}), ({"id": "xong"}, {"flow": {"status": "done"}})]
        pm = {"lai": [{"id": "tp", "product": {"source_id": "lai"}}]}
        with mock.patch.object(quy_trinh, "_load", return_value=[wf]), mock.patch.object(quy_trinh, "_snapshot", return_value=snap), \
                mock.patch.object(quy_trinh, "_product_map", return_value=pm), mock.patch.object(quy_trinh, "_matches", return_value=True):
            with mock.patch("backend.he_thong.services.lich_tang.danh_sach", return_value=self.VIEC):
                hang = quy_trinh.hang_tu_chay()
            with mock.patch("backend.he_thong.services.lich_tang.danh_sach", return_value=self.VIEC[1:]):
                hang_tat = quy_trinh.hang_tu_chay()
            loi = quy_trinh.loi_lan_cuoi()
        self.assertEqual({k: v["vi_tri"] for k, v in hang.items()}, {"lai": 0, "moi": 1})
        self.assertEqual((hang["lai"]["wf"], hang["lai"]["limit"], hang["lai"]["lich"], hang["lai"]["next_run"]), ("QT", 1, True, 2_000_000_000.0))
        self.assertEqual((hang_tat["lai"]["lich"], hang_tat["lai"]["next_run"]), (False, None))     # chỉ còn việc lịch TẮT: không tự chạy
        self.assertEqual(loi, {"lai": ("Lỗi ảnh bìa mới hơn", 20)})

    def _hang_chi_bia(self, san_sang=True, dang_nghi=False, con_nghi=0.0):
        """Một quy trình, 5 video: mới, cần làm lại, hết lượt bù, chỉ thiếu ảnh bìa mới, đã đăng. AI tạo ảnh theo tham số (máy test không bật AI nào)."""
        from backend.tu_dong_hoa.services import quy_trinh
        wf = {"id": "w1", "name": "QT", "limit": 1, "options": {"langs": ["vi"], "save_product": True}, "sources": [],
              "schedule": {"enabled": True, "mode": "interval", "every_hours": 5, "next_run": 2_000_000_000.0}, "history": []}
        xong = {"flow": {"status": "done"}}
        snap = [({"id": "moi"}, {"flow": None}), ({"id": "cu"}, xong), ({"id": "het_luot", "bu_buoc": {"edit": 2}}, xong), ({"id": "chi_bia"}, xong),
                ({"id": "da_dang"}, xong)]
        pm = {k: [{"id": "tp-" + k, "product": {"source_id": k}}] for k in ("cu", "het_luot", "chi_bia")}
        pm["da_dang"] = [{"id": "tp-dd", "product": {"source_id": "da_dang"}, "publish": {"status": "published"}}]
        thieu = {"cu": ["edit", "qc", "product"], "het_luot": ["edit", "qc"], "chi_bia": ["newcover"], "da_dang": ["edit"]}
        ai = quy_trinh.lam_moi_thumbnail
        with mock.patch.object(quy_trinh, "_load", return_value=[wf]), mock.patch.object(quy_trinh, "_snapshot", return_value=snap), \
                mock.patch.object(quy_trinh, "_product_map", return_value=pm), mock.patch.object(quy_trinh, "_matches", return_value=True), \
                mock.patch.object(quy_trinh, "_buoc_thieu", side_effect=lambda item, opts, *_: thieu.get(item["id"], [])), \
                mock.patch.object(ai, "san_sang", return_value=san_sang), mock.patch.object(ai, "dang_nghi", return_value=dang_nghi), \
                mock.patch.object(ai.gemini_web, "con_nghi", return_value=con_nghi), \
                mock.patch("backend.he_thong.services.lich_tang.danh_sach", return_value=HangTuChayTest.VIEC):
            return quy_trinh.hang_tu_chay()

    def test_video_se_duoc_dat_lai_lam_lai_cung_vao_hang(self):
        """28/11/2026: đổi tuỳ chọn Chỉnh sửa của quy trình làm thành phẩm chưa đăng "cần làm lại"; lần tự chạy kế tiếp sẽ đặt lại và làm lại video
        (`_dat_lai_buoc_thieu`), nhưng `hang_tu_chay` không biết nên Cần chú ý báo nhầm "Không có lần tự chạy nào làm tiếp"."""
        hang = self._hang_chi_bia()
        self.assertEqual({k: v["vi_tri"] for k, v in hang.items()}, {"chi_bia": 0, "cu": 1, "moi": 2},
                         "bù ảnh bìa tại chỗ trước, rồi video làm lại, rồi video mới; hết lượt bù và thành phẩm đã đăng thì không tự làm")
        self.assertNotIn("doi_ai", hang["chi_bia"])

    def test_chua_co_ai_tao_anh_thi_video_chi_thieu_anh_bia_dang_doi_ai(self):
        """06/12/2026: không có AI tạo ảnh nào thì lần chạy bỏ qua video chỉ thiếu ảnh bìa mới (`_buoc_doi_ai_anh`, không tốn lượt bù); trước đây video đó
        biến khỏi hàng và Cần chú ý chỉ ghi "Không có lần tự chạy nào làm tiếp", không nói phải bật AI."""
        hang = self._hang_chi_bia(san_sang=False)
        self.assertEqual({k: v["vi_tri"] for k, v in hang.items() if "vi_tri" in v}, {"cu": 0, "moi": 1})
        self.assertIn("chưa có AI tạo ảnh nào dùng được", hang["chi_bia"]["doi_ai"])
        self.assertIsNone(hang["chi_bia"]["doi_den"], "phải có người bật AI: không tự hết")
        self.assertEqual((hang["chi_bia"]["wf"], hang["chi_bia"]["lich"]), ("QT", True))

    def test_gemini_nghi_vi_het_han_muc_thi_doi_toi_luc_het_nghi(self):
        truoc = time.time()
        hang = self._hang_chi_bia(dang_nghi=True, con_nghi=600.0)
        self.assertIn("Gemini đang nghỉ vì hết hạn mức", hang["chi_bia"]["doi_ai"])
        self.assertAlmostEqual(hang["chi_bia"]["doi_den"], truoc + 600, delta=5)

    def test_het_luot_bu_anh_bia_thi_khong_noi_dang_doi_ai(self):
        """Hết lượt bù thì AI có lại lần chạy cũng không làm: để câu "không có lần tự chạy nào làm tiếp" (cần người)."""
        from backend.tu_dong_hoa.services import quy_trinh
        with mock.patch.object(quy_trinh, "_buoc_thieu", return_value=["newcover"]), \
                mock.patch.object(quy_trinh.lam_moi_thumbnail, "san_sang", return_value=False), \
                mock.patch.object(quy_trinh.lam_moi_thumbnail, "dang_nghi", return_value=False):
            opts = quy_trinh.WorkflowOptions(langs=["vi"], save_product=True)
            tp = [{"id": "tp", "product": {"source_id": "g"}}]
            doi, doi_het = [], []
            self.assertIsNone(quy_trinh._ke_hoach_lam_not({"id": "g"}, tp, opts, doi_ai=doi))
            self.assertIsNone(quy_trinh._ke_hoach_lam_not({"id": "g", "bu_buoc": {"newcover": 2}}, tp, opts, doi_ai=doi_het))
        self.assertEqual((doi, doi_het), (["newcover"], []))


if __name__ == "__main__":
    unittest.main()
