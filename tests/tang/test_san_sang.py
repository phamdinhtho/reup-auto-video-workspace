"""Cổng vào hàng chờ Studio và dữ liệu trang Kết quả video (tang/services/san_sang.py): chỉ thành phẩm của video đã xử lý ĐỦ các bước mới vào hàng chờ."""

import asyncio
from types import SimpleNamespace
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.tang.services import san_sang, tang_studio


def _buoc(trang_thai_cua: dict):
    """describe() giả: mọi công đoạn của quy trình chuẩn, trạng thái theo `trang_thai_cua` (mặc định done)."""
    return [{"key": s.key, "label": s.label, "state": trang_thai_cua.get(s.key, chuan.DONE), "needs": [], "at": "2026-11-06T10:00:00", "error": None, "job_id": None, "manual": False}
            for s in chuan.STAGES]


def _kho(muc: list, mat_file: set = ()):
    d = {m["id"]: m for m in muc}
    return [mock.patch.object(san_sang.kho, "get_item", side_effect=lambda i: d.get(i)), mock.patch.object(san_sang.kho, "list_items", return_value=muc),
            mock.patch.object(san_sang.kho, "public_item", side_effect=lambda m: {"missing": m["id"] in mat_file})]


class NenCong(unittest.TestCase):
    NGUON = {"id": "a", "title": "Video A", "platform": "Bilibili", "channel": "K", "flow": {"status": "done", "by": "QT", "at": "2026-11-06T10:00:00"}}
    SP = {"id": "p", "title": "Video A (vi)", "product": {"workflow": "QT", "source_id": "a"}, "added_at": "2026-11-06T10:05:00"}

    def _dung(self):
        for b in getattr(self, "_ban_va", []):
            b.stop()
        self._ban_va = []

    def chay(self, trang_thai_cua=None, nguon=None, sp=None, biet_qt=True, mat_file=()):
        """Dựng lại các patch theo trạng thái mong muốn (gọi được nhiều lần trong một test); luôn dọn khi test xong."""
        self._dung()
        if not getattr(self, "_da_dang_ky_don", False):
            self.addCleanup(self._dung)
            self._da_dang_ky_don = True
        nguon, sp = nguon or dict(self.NGUON), sp or dict(self.SP)
        self._ban_va = _kho([nguon, sp], set(mat_file)) + [
            mock.patch.object(san_sang, "_tuy_chon", return_value=({"x": 1} if biet_qt else None, "QT" if biet_qt else None)),
            mock.patch.object(san_sang.chuan, "describe", side_effect=lambda it, o: _buoc(trang_thai_cua or {})),
            mock.patch.object(tang_studio.lich_tang, "danh_sach", return_value=[])]                  # ảnh bìa khi đăng: không đọc việc lịch thật
        for b in self._ban_va:
            b.start()
        return san_sang


class CongTest(NenCong):
    def test_du_moi_buoc_thi_vao_duoc(self):
        ok, ly_do = self.chay().kiem_tra("p")
        self.assertEqual((ok, ly_do), (True, []))

    def test_buoc_loi_thi_chan_va_noi_ro_buoc_nao(self):
        ok, ly_do = self.chay({"translate": chuan.FAILED}).kiem_tra("p")
        self.assertFalse(ok)
        self.assertTrue(any("Dịch" in r and "lỗi" in r for r in ly_do), ly_do)

    def test_buoc_can_lam_lai_chua_lam_hoac_dang_chay_deu_chan(self):
        for tt in (chuan.STALE, chuan.PENDING, chuan.RUNNING):
            with self.subTest(tt):
                self.assertFalse(self.chay({"voice": tt}).kiem_tra("p")[0])

    def test_buoc_khong_dung_khong_tinh_va_buoc_dang_bai_khong_tinh(self):
        self.assertTrue(self.chay({"gender": chuan.OFF, "publish": chuan.PENDING}).kiem_tra("p")[0])   # đăng là việc của Studio

    def test_video_goc_chua_xong_thi_chan(self):
        nguon = {**self.NGUON, "flow": {"status": "error", "by": "QT", "error": "hết dung lượng"}}
        ok, ly_do = self.chay(nguon=nguon).kiem_tra("p")
        self.assertFalse(ok)
        self.assertIn("hết dung lượng", " ".join(ly_do))

    def test_khong_biet_quy_trinh_thi_khong_kiem_duoc_nen_chan(self):
        ok, ly_do = self.chay(biet_qt=False).kiem_tra("p")
        self.assertFalse(ok)
        self.assertIn("quy trình", ly_do[-1])

    def test_thanh_pham_mat_file_hoac_bi_loai_thi_chan_ca_khi_du_buoc(self):
        self.assertFalse(self.chay(mat_file=("p",)).kiem_tra("p")[0])
        self.assertFalse(self.chay(sp={**self.SP, "excluded": {"at": "x"}}).kiem_tra("p")[0])

    def test_chi_thanh_pham_moi_vao_hang_cho(self):
        ok, ly_do = self.chay().kiem_tra("a")                                                 # a là video gốc
        self.assertFalse(ok)
        self.assertIn("thành phẩm", ly_do[0])
        self.assertEqual(self.chay().kiem_tra("khong-co")[0], False)


class DuyetTayTest(NenCong):
    SP_DUYET = {**NenCong.SP, "studio_duyet": {"at": "2026-11-06T11:00:00", "ghi_chu": "video cũ"}}

    def test_duyet_tay_bo_qua_ly_do_ve_buoc(self):
        ok, _ = self.chay({"translate": chuan.FAILED}, sp=self.SP_DUYET).kiem_tra("p")
        self.assertTrue(ok)

    def test_duyet_tay_khong_bo_qua_mat_file(self):
        self.assertFalse(self.chay({"translate": chuan.FAILED}, sp=self.SP_DUYET, mat_file=("p",)).kiem_tra("p")[0])

    def test_ghi_dau_cho_thanh_pham(self):
        with mock.patch.object(san_sang.kho, "get_item", return_value=self.SP), mock.patch.object(san_sang.kho, "set_studio_duyet", return_value=True) as ghi:
            self.assertEqual(san_sang.duyet_tay("p", True, "ok"), {"ok": True, "duyet": True})
        ghi.assert_called_once_with("p", True, "ok")
        with mock.patch.object(san_sang.kho, "get_item", return_value=self.NGUON), self.assertRaises(HTTPException) as c:   # video gốc không duyệt được
            san_sang.duyet_tay("a", True)
        self.assertEqual(c.exception.status_code, 404)


class YeuCauTest(NenCong):
    def test_chan_bang_409_va_noi_ly_do(self):
        s = self.chay({"qc": chuan.FAILED})
        with self.assertRaises(HTTPException) as c:
            s.yeu_cau("p")
        self.assertEqual(c.exception.status_code, 409)
        self.assertIn("Kiểm tra", c.exception.detail)
        self.assertIn("Kết quả video", c.exception.detail)

    def test_du_thi_khong_nem_loi(self):
        self.chay().yeu_cau("p")


class DanhGiaVaTomTatTest(NenCong):
    def test_chi_tiet_theo_ma_video_goc_va_ma_thanh_pham_ra_cung_ket_qua(self):
        s = self.chay({"cover": chuan.FAILED})
        a, p = s.danh_gia("a"), s.danh_gia("p")
        self.assertEqual((a["ma"], p["ma"]), ("a", "a"))
        self.assertEqual(a["loi"], 1)
        self.assertEqual(a["xong"], a["tong"] - 1)
        self.assertFalse(a["thanh_pham"][0]["san_sang"])
        self.assertIsNone(s.danh_gia("khong-co"))

    def test_do_phan_giai_cua_video_goc_va_tung_thanh_pham(self):
        s = self.chay(nguon={**self.NGUON, "width": 1920, "height": 1080, "duration": 600.0}, sp={**self.SP, "width": 1280, "height": 720})
        a = s.danh_gia("a")
        self.assertEqual((a["rong"], a["cao"]), (1920, 1080))
        self.assertEqual((a["thanh_pham"][0]["rong"], a["thanh_pham"][0]["cao"]), (1280, 720))   # khung ra của thành phẩm, không phải của nguồn
        r = s.tom_tat()[0]
        self.assertEqual((r["rong"], r["cao"]), (1920, 1080))
        a = self.chay().danh_gia("a")                                                               # mục cũ chưa đo kích thước: không có số, không lỗi
        self.assertEqual((a["rong"], a["cao"], a["thanh_pham"][0]["rong"]), (None, None, None))

    def test_chi_tiet_kem_anh_bia_khi_dang_va_loi_anh_bia_khong_lam_hong_trang(self):
        s = self.chay()
        self.assertEqual(s.danh_gia("a")["thanh_pham"][0]["anh_bia"]["kieu"], "co_san")
        with mock.patch.object(tang_studio, "anh_bia_khi_dang", side_effect=OSError("ổ đĩa")), self.assertLogs("autoreup.tang", "ERROR"):
            tp = s.danh_gia("a")["thanh_pham"][0]
        self.assertIsNone(tp["anh_bia"])
        self.assertTrue(tp["san_sang"])

    def test_tom_tat_phan_nhom(self):
        s = self.chay()
        dong = s.tom_tat()
        self.assertEqual([(r["ma"], r["nhom"], r["so_san_sang"]) for r in dong], [("a", "san_sang", 1)])
        with mock.patch.object(san_sang.kho, "list_items", return_value=[self.NGUON, {**self.SP, "completed": True}]):
            self.assertEqual(s.tom_tat()[0]["nhom"], "da_dang")
        with mock.patch.object(san_sang.chuan, "describe", side_effect=lambda it, o: _buoc({"edit": chuan.FAILED})):
            self.assertEqual(s.tom_tat()[0]["nhom"], "loi")
        with mock.patch.object(san_sang.chuan, "describe", side_effect=lambda it, o: _buoc({"edit": chuan.PENDING})):
            self.assertEqual(s.tom_tat()[0]["nhom"], "thieu")
        with mock.patch.object(san_sang.kho, "list_items", return_value=[self.NGUON]):                  # đủ bước nhưng không có thành phẩm nào
            self.assertEqual(s.tom_tat()[0]["nhom"], "chua_co_tp")
        with mock.patch.object(san_sang.kho, "list_items", return_value=[{**self.NGUON, "archived": {"reason": "Hoàn thành"}}]):   # đã dọn thành phẩm có chủ ý
            self.assertEqual(s.tom_tat()[0]["nhom"], "da_dang")
        with mock.patch.object(san_sang.kho, "list_items", return_value=[{**self.NGUON, "excluded": {"at": "x"}}]):               # đã loại bỏ: không hiện
            self.assertEqual(s.tom_tat(), [])


class QuyTrinhHienCoTest(NenCong):
    """Bảng "Theo quy trình" xếp quy trình đang có trước và làm mờ quy trình đã xoá (29/11/2026): mỗi dòng nói tên quy trình của video còn là quy trình đang có không."""

    def _tom_tat(self, ten_video, cac_quy_trinh):
        s = self.chay()
        with mock.patch.object(san_sang, "_tuy_chon", return_value=({"x": 1}, ten_video)), \
                mock.patch("backend.tu_dong_hoa.services.quy_trinh.lich_cac_quy_trinh", return_value=[{"id": n, "name": n, "schedule": {}} for n in cac_quy_trinh]):
            return s.tom_tat()[0]["quy_trinh_hien_co"]

    def test_trung_ten_quy_trinh_dang_co(self):
        self.assertTrue(self._tom_tat("Xử lý - Ăn gì hôm nay", ["Xử lý - Ăn gì hôm nay", "QT khác"]))
        self.assertTrue(self._tom_tat("xử lý  - ăn gì hôm nay", ["Xử lý - Ăn gì hôm nay"]))          # khác hoa thường, khoảng trắng vẫn là một

    def test_quy_trinh_da_xoa_hoac_chi_giong_mot_phan_ten_thi_khong_con(self):
        self.assertFalse(self._tom_tat("Cậu Vàng Review", ["Xử lý - Ăn gì hôm nay"]))
        self.assertFalse(self._tom_tat("Ăn gì hôm nay", ["Xử lý - Ăn gì hôm nay"]))                  # tên cũ: không đoán là cùng quy trình

    def test_khong_ro_quy_trinh_hoac_khong_doc_duoc_danh_sach_thi_none(self):
        self.assertIsNone(self._tom_tat(None, ["QT"]))
        s = self.chay()
        with mock.patch("backend.tu_dong_hoa.services.quy_trinh.lich_cac_quy_trinh", side_effect=RuntimeError("hỏng")):
            self.assertIsNone(s.tom_tat()[0]["quy_trinh_hien_co"])


class BuocKetTest(NenCong):
    """Mỗi dòng danh sách Kết quả video nói được video đang đứng ở bước nào, vì sao (27/11/2026), kèm ảnh bìa và thời lượng cho giao diện."""

    def test_uu_tien_buoc_dang_chay_roi_buoc_loi_roi_buoc_chua_xong(self):
        nhom = [{"key": "a", "label": "A", "state": chuan.DONE}, {"key": "b", "label": "B", "state": chuan.PENDING},
                {"key": "c", "label": "C", "state": chuan.FAILED, "error": "hỏng"}, {"key": "d", "label": "D", "state": chuan.RUNNING, "tien_do": "đang dịch 3/9", "phan_tram": 33.0}]
        self.assertEqual(san_sang.buoc_ket(nhom, "running", None)["key"], "d")
        self.assertEqual(san_sang.buoc_ket(nhom, "running", None)["phan_tram"], 33.0)
        self.assertEqual(san_sang.buoc_ket(nhom[:3], "error", None)["error"], "hỏng")
        self.assertEqual(san_sang.buoc_ket(nhom[:2], None, None)["key"], "b")
        self.assertIsNone(san_sang.buoc_ket(nhom[:1], "done", None))

    def test_quy_trinh_loi_truoc_khi_vao_buoc_thi_tra_loi_cua_quy_trinh(self):
        b = san_sang.buoc_ket([{"key": "a", "label": "A", "state": chuan.PENDING}], "error", "Không chia được video")
        self.assertEqual((b["label"], b["state"], b["error"]), ("Quy trình", chuan.FAILED, "Không chia được video"))

    def test_loi_dai_duoc_rut_gon(self):
        b = san_sang.buoc_ket([{"key": "a", "label": "A", "state": chuan.FAILED, "error": "x" * 900}], "error", None)
        self.assertEqual(len(b["error"]), san_sang.LOI_NGAN_TOI_DA)

    def test_dong_tom_tat_co_buoc_anh_bia_thoi_luong(self):
        s = self.chay({"edit": chuan.FAILED}, nguon={**self.NGUON, "thumb_rel": "x/a.jpg", "duration": 125.0})
        r = s.tom_tat()[0]
        self.assertEqual((r["anh_bia"], r["thoi_luong"], r["buoc"]["state"]), (True, 125.0, chuan.FAILED))
        s = self.chay()
        with mock.patch.object(san_sang.kho, "list_items", return_value=[self.NGUON, {**self.SP, "completed": True}]):
            r = s.tom_tat()[0]
            self.assertEqual((r["nhom"], r["buoc"], r["anh_bia"]), ("da_dang", None, False))      # đã đăng: không cần bước


class TomTatNhanhTest(unittest.TestCase):
    """Danh sách trang Kết quả video (25/11/2026: 236 video mất 12 giây vì video nào cũng tra lại quy trình, mỗi lần đọc lại cả tài liệu quy trình): trong MỘT lần
    dựng danh sách chỉ tra một lần cho mỗi tên / mã quy trình, và không dựng dòng "Thông tin video" (đọc file lời gốc, file tiếng) mà chỉ trang chi tiết hiện."""

    def test_tra_quy_trinh_mot_lan_moi_ten_va_khong_doc_thong_tin_video(self):
        from backend.tu_dong_hoa.services import quy_trinh
        muc = [{"id": f"v{i}", "title": f"V{i}", "flow": {"status": "done", "by": "QT1" if i % 2 else "QT2", "at": f"2026-11-0{i % 9 + 1}T10:00:00"}} for i in range(10)]
        muc += [{"id": f"g{i}", "title": "Gán", "flow": {"status": "error"}, "workflow_id": "w9"} for i in range(2)]   # dấu flow không ghi tên: theo quy trình được gán
        tim = mock.Mock(side_effect=lambda ten: {"id": ten, "name": ten, "options": {"langs": ["vi"]}})
        tra_ma = mock.Mock(side_effect=lambda wf_id=None, name=None: {"id": wf_id, "name": "QT gán", "options": {"langs": ["vi"]}})
        thong_tin = mock.Mock(return_value="")
        with mock.patch.object(san_sang.kho, "list_items", return_value=muc), \
                mock.patch.object(san_sang.kho, "get_item", side_effect=lambda i: next((m for m in muc if m["id"] == i), None)), \
                mock.patch.object(san_sang, "_tim_quy_trinh", tim), mock.patch.object(quy_trinh, "lookup", tra_ma), \
                mock.patch.object(quy_trinh, "signature_options", return_value={"x": 1}), \
                mock.patch.object(san_sang.chuan, "describe", side_effect=lambda it, o: _buoc({})), \
                mock.patch.object(san_sang, "_thong_tin_video", thong_tin):
            dong = san_sang.tom_tat()
            self.assertEqual(len(dong), 12)
            self.assertEqual(sorted(c.args[0] for c in tim.call_args_list), ["QT1", "QT2"])     # 10 video của 2 quy trình: 2 lần tra
            self.assertEqual(tra_ma.call_count, 1)                                               # 2 video cùng gán một quy trình: 1 lần tra
            self.assertEqual({r["quy_trinh"] for r in dong}, {"QT1", "QT2", "QT gán"})
            thong_tin.assert_not_called()
            san_sang.danh_gia("v1")                                                              # trang chi tiết vẫn có dòng thông tin video
            thong_tin.assert_called_once()


class TimQuyTrinhTest(unittest.TestCase):
    """Video cũ ghi tên quy trình cũ: tìm gần đúng CHỈ khi duy nhất (quy trình đã đổi tên từ trước khi tên trên video được cập nhật cùng)."""

    def _tim(self, ten, cac_ten):
        qt = [{"id": f"w{i}", "name": t} for i, t in enumerate(cac_ten)]
        from backend.tu_dong_hoa.services import quy_trinh
        gia = lambda wf_id=None, name=None: ({"id": wf_id, "name": next(w["name"] for w in qt if w["id"] == wf_id), "options": {}} if wf_id else
                                             ({"id": "tt", "name": name, "options": {}} if any(w["name"] == name for w in qt) else None))
        with mock.patch.object(quy_trinh, "_load", return_value=qt), mock.patch.object(quy_trinh, "lookup", side_effect=gia):
            return san_sang._tim_quy_trinh(ten)

    def test_khop_ten_chinh_xac(self):
        self.assertEqual(self._tim("QT", ["QT", "Khác"])["name"], "QT")

    def test_ten_cu_nam_trong_ten_moi_thi_nhan(self):
        self.assertEqual(self._tim("Ăn gì hôm nay", ["Xử lý - Ăn gì hôm nay", "Cậu Vàng"])["name"], "Xử lý - Ăn gì hôm nay")

    def test_nhieu_ung_vien_thi_khong_doan(self):
        self.assertIsNone(self._tim("Review", ["Xử lý - Review A", "Xử lý - Review B"]))

    def test_khong_co_gi_gan_thi_none(self):
        self.assertIsNone(self._tim("口袋里的妖怪AI daily auto", ["Xử lý - Ăn gì hôm nay"]))


class QuyTrinhDuPhongTheoGanTest(unittest.TestCase):
    """15/11/2026, người dùng: "sao không có tích dấu xanh". Lưu lời gốc từ bên ngoài (hay "Làm lại từ bước này") xoá dấu `flow` nên mất `flow.by`; không biết quy trình
    thì công đoạn TẮT (nhận dạng giọng) thành "chưa làm" và kéo cả nhóm Lời gốc thành "Chưa làm". Nay rơi về quy trình video được GÁN (`workflow_id`)."""

    QT = {"id": "w1", "name": "Quy trình gán", "options": {"langs": ["vi"]}}

    def _tuy_chon(self, nguon, ten=None):
        from backend.tu_dong_hoa.services import quy_trinh
        with mock.patch.object(quy_trinh, "lookup", lambda wf_id=None, name=None: self.QT if wf_id == "w1" or name == "Quy trình gán" else None), \
                mock.patch.object(quy_trinh, "_load", return_value=[self.QT]):
            return san_sang._tuy_chon(nguon, ten)

    def test_khong_con_dau_flow_thi_theo_quy_trinh_duoc_gan(self):
        opts, ten = self._tuy_chon({"id": "a", "workflow_id": "w1"})
        self.assertIsNotNone(opts)
        self.assertEqual(ten, "Quy trình gán")

    def test_dau_flow_van_uu_tien_va_ten_truyen_vao_khong_bi_thay(self):
        self.assertEqual(self._tuy_chon({"id": "a", "workflow_id": "w9", "flow": {"by": "Quy trình gán"}})[1], "Quy trình gán")
        self.assertEqual(self._tuy_chon({"id": "a", "workflow_id": "w1"}, ten="Không có")[0], None, "tên truyền vào rõ ràng thì không đoán theo gán")
        self.assertEqual(self._tuy_chon({"id": "a"}), (None, None))

    def test_nhom_loi_goc_co_dau_xanh_khi_nhan_dang_giong_tat(self):
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        from backend.tu_dong_hoa.services import quy_trinh
        nguon = {"id": "a", "workflow_id": "w1", "stages": {}}
        opts, _ten = self._tuy_chon(nguon)
        with mock.patch.object(quy_trinh, "lookup", lambda wf_id=None, name=None: self.QT):
            sig = chuan.signatures(nguon, quy_trinh.signature_options(nguon, WorkflowOptions(langs=["vi"])))["transcript"]
        nguon["stages"]["transcript"] = chuan.make_record("success", sig)
        trang_thai = {b["key"]: b["state"] for b in chuan.describe(nguon, opts)}
        self.assertEqual((trang_thai["transcript"], trang_thai["gender"]), (chuan.DONE, chuan.OFF))
        nhom = san_sang.gop_hien_thi([b for b in chuan.describe(nguon, opts) if b["state"] != chuan.OFF and b["key"] not in san_sang.BO_QUA])
        self.assertEqual(next(g for g in nhom if g.get("nhom") == "trich_xuat" or g["key"] == "transcript")["state"], chuan.DONE)


class DoiTenQuyTrinhTest(unittest.TestCase):
    def test_doi_ten_cap_nhat_video_va_thanh_pham(self):
        from backend.kho_video.services import kho
        muc = [{"id": "a", "flow": {"status": "done", "by": "Cũ"}}, {"id": "p", "product": {"workflow": "Cũ", "source_id": "a"}},
               {"id": "b", "flow": {"status": "done", "by": "Khác"}}, {"id": "c"}]
        luu = []
        with mock.patch.object(kho, "LIBRARY_ENABLED", True), mock.patch.object(kho, "_load_index", return_value=muc),                 mock.patch.object(kho, "_save_index", side_effect=luu.append):
            n = kho.doi_ten_quy_trinh("Cũ", "Mới")
            self.assertEqual(kho.doi_ten_quy_trinh("Mới", "Mới"), 0)
        self.assertEqual(n, 2)
        self.assertEqual((muc[0]["flow"]["by"], muc[1]["product"]["workflow"], muc[2]["flow"]["by"]), ("Mới", "Mới", "Khác"))
        self.assertEqual(len(luu), 1)


class BoSungCongDoanTest(unittest.TestCase):
    """Bù bản ghi công đoạn mới cho video cũ (tang/services/bo_sung_cong_doan.py): chỉ ghi khi có bằng chứng."""

    def chay(self, nguon, sp, opts_co=True, da_chay=None):
        import tempfile
        from pathlib import Path
        from backend.he_thong.services import lich_tang
        from backend.database import csdl_lich_tang
        from backend.tang.services import bo_sung_cong_doan as bs
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        ghi = []
        ban_va = [mock.patch.object(csdl_lich_tang, "DB_FILE", Path(tam.name) / "l.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                  mock.patch.object(bs.kho, "list_items", return_value=[nguon, *sp]), mock.patch.object(bs.kho, "public_item", side_effect=lambda p: {"has_thumb_vi": bool(p.get("co_bia"))}),
                  mock.patch.object(bs.san_sang, "_tuy_chon", return_value=({"mode": "original", "rewrite_meta": True, "new_cover": True, "save_product": True} if opts_co else None, "QT")),
                  mock.patch.object(bs.chuan, "record", side_effect=lambda ma, e: ghi.append((ma, sorted(e)))) ]
        for b in ban_va:
            b.start()
            self.addCleanup(b.stop)
        return bs.bo_sung(), ghi, bs

    NGUON = {"id": "a", "title": "Gốc", "flow": {"status": "done"}}

    def test_ghi_dung_cac_buoc_co_bang_chung(self):
        sp = [{"id": "p", "title": "Tên mới", "product": {"source_id": "a"}, "co_bia": True}]
        kq, ghi, _ = self.chay(self.NGUON, sp)
        self.assertEqual(ghi, [("a", ["meta", "product"])])            # `newcover` luôn tắt từ 11/12/2026: không ghi bù nữa
        self.assertEqual(kq["buoc"], {"meta": 1, "product": 1, "newcover": 0})

    def test_khong_co_thanh_pham_thi_khong_ghi(self):
        _, ghi, _ = self.chay(self.NGUON, [])
        self.assertEqual(ghi, [])

    def test_ten_khong_doi_va_khong_co_meta_vi_thi_khong_suy_ra_meta(self):
        sp = [{"id": "p", "title": "Gốc", "product": {"source_id": "a"}}]
        _, ghi, _ = self.chay(self.NGUON, sp)
        self.assertEqual(ghi, [("a", ["product"])])                                   # không có bằng chứng viết lại, không có ảnh bìa

    def test_khong_biet_quy_trinh_thi_bo_qua(self):
        _, ghi, _ = self.chay(self.NGUON, [{"id": "p", "title": "X", "product": {"source_id": "a"}}], opts_co=False)
        self.assertEqual(ghi, [])

    def test_chi_chay_mot_lan_va_khong_ghi_de_buoc_da_co(self):
        sp = [{"id": "p", "title": "Tên mới", "product": {"source_id": "a"}}]
        nguon = {**self.NGUON, "stages": {"product": {"status": "success"}}}
        kq, ghi, bs = self.chay(nguon, sp)
        self.assertEqual(ghi, [("a", ["meta"])])                                      # product đã có bản ghi thì giữ nguyên
        self.assertEqual(bs.bo_sung(), {})                                            # lần hai không làm gì


class CacDuongVaoHangChoTest(NenCong):
    def test_viec_dang_theo_lich_chi_xep_thanh_pham_du_dieu_kien(self):
        s = self.chay({"voice": chuan.FAILED})
        muc = [self.SP, {**self.SP, "id": "p2", "added_at": "2026-11-06T10:06:00"}]
        with mock.patch.object(tang_studio, "_can_dang", return_value=True), mock.patch.object(tang_studio, "dang_mot_thanh_pham") as xep, \
                mock.patch("backend.kho_video.services.kho.require_library"), mock.patch("backend.kho_video.services.kho.list_items", return_value=muc), \
                mock.patch("backend.kho_video.services.kho.public_item", return_value={"missing": False}):
            kq = tang_studio._dang_thanh_pham({"dich_ids": ["d"], "limit": 5, "nhan_ai": False})
        xep.assert_not_called()
        self.assertEqual((kq["xep"], kq["chua_du"], kq["loi"]), (0, 2, []))               # chưa đủ bước: không xếp và không tính là lỗi

    def test_dang_tay_va_dang_mot_bi_chan_khi_chua_du(self):
        self.chay({"voice": chuan.FAILED})
        with self.assertRaises(HTTPException) as c:
            tang_studio.dang_mot_thanh_pham("p", ["d"])
        self.assertEqual(c.exception.status_code, 409)
        with mock.patch("backend.kho_video.services.kho.require_library"):
            kq = tang_studio.dang_tay(["p"], ["d"])
        self.assertEqual((kq["xep"], len(kq["loi"])), (0, 1))
        self.assertIn("Chưa đủ điều kiện", kq["loi"][0]["loi"])

    def test_chay_thu_khong_bi_chan(self):
        self.chay({"voice": chuan.FAILED})
        with mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.xep_hang", return_value=[{"id": "v"}]), \
                mock.patch("backend.tu_dong_hoa.services.dang_trinh_duyet.co_anh_bia", return_value=False):
            self.assertEqual(tang_studio.dang_mot_thanh_pham("p", ["d"], chay_thu=True), [{"id": "v"}])

    def test_nut_dang_tay_o_kho_va_gui_studio_lan_dau_bi_chan(self):
        from backend.tu_dong_hoa.models.dang_bai import YeuCauDang
        from backend.tu_dong_hoa.routes import dang_trinh_duyet as route_dang, tich_hop_studio as route_studio
        self.chay({"voice": chuan.FAILED})
        with self.assertRaises(HTTPException) as c:
            asyncio.run(route_dang.dang_thanh_pham("p", YeuCauDang(dich=["0123456789ab"])))
        self.assertEqual(c.exception.status_code, 409)
        with mock.patch.object(route_studio.dich_vu_studio, "send_item") as gui, self.assertRaises(HTTPException):
            asyncio.run(route_studio.gui_thanh_pham_sang_studio("p"))
        gui.assert_not_called()
        with mock.patch.object(route_studio.dich_vu_studio, "send_item", return_value={"ok": 1}) as gui:   # mục đã vào hàng chờ từ trước: gửi lại không bị chặn
            with mock.patch.object(route_studio.kho, "get_item", return_value={"id": "p", "publish": {"status": "error"}}):
                asyncio.run(route_studio.gui_thanh_pham_sang_studio("p"))
        gui.assert_called_once()


if __name__ == "__main__":
    unittest.main()
