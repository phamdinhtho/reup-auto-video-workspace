"""Quy trình theo lịch (tầng Xử lý): "xong" là dựng xong VÀ đã lưu thành phẩm vào Kho; video dựng xong mà chưa có thành phẩm (tác vụ còn file) được lưu
thành phẩm TRƯỚC video mới. Quy trình KHÔNG lấy video từ kênh và KHÔNG đăng (hai việc đó thuộc tầng Lưu trữ và Studio)
(tu_dong_hoa/services/quy_trinh.py: _xong_xu_ly, _ke_hoach_lam_not, _lam_not, _public, _run)."""

from types import SimpleNamespace
import unittest
from unittest import mock

from backend.tu_dong_hoa.services import quy_trinh as wfs


def _goc(ma, xong=True, **them):
    item = {"id": ma, "title": f"V{ma}", "platform": "Bilibili", "channel": "K", **them}
    return item, {"flow": {"status": "done", "attempts": 1} if xong else None, "missing": False, "product": False}


def _thanh_pham(ma, nguon, hoan_thanh=False, publish=None):
    return {"id": ma, "product": {"workflow": "W", "source_id": nguon}, "completed": hoan_thanh, "publish": publish}


def _opts(**kw):
    return SimpleNamespace(**{"mode": "dub", "save_product": True, **kw})


class XongXuLyTest(unittest.TestCase):
    def test_xong_la_dung_xong_khong_phu_thuoc_viec_dang(self):
        self.assertTrue(wfs._xong_xu_ly(_goc("a")[1]))
        self.assertFalse(wfs._xong_xu_ly(_goc("b", xong=False)[1]))
        self.assertFalse(wfs._xong_xu_ly({"flow": {"status": "running"}}))
        self.assertFalse(wfs._xong_xu_ly({"flow": {"status": "error"}}))


class KeHoachTest(unittest.TestCase):
    def test_da_co_thanh_pham_thi_khong_con_gi_de_lam(self):
        item = _goc("a")[0]
        with mock.patch.object(wfs, "_job_con_video", return_value={"id": "j"}), mock.patch.object(wfs, "_buoc_thieu", return_value=[]):
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [_thanh_pham("p", "a")], _opts()))       # đăng là việc của Studio, không phải của quy trình
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [_thanh_pham("p", "a", publish={"status": "error"})], _opts()))

    def test_chua_co_thanh_pham_thi_luu_tu_tac_vu_con_file(self):
        item = _goc("a")[0]
        with mock.patch.object(wfs, "_job_con_video", return_value={"id": "j"}):
            self.assertEqual(wfs._ke_hoach_lam_not(item, [], _opts()), "luu")
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [], _opts(mode="original")))        # giữ video gốc: thành phẩm do bước khác lưu
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [], _opts(save_product=False)))
        with mock.patch.object(wfs, "_job_con_video", return_value=None):                      # tác vụ đã hết hạn: không dựng lại
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [], _opts()))


class LamNotTest(unittest.TestCase):
    def _chay(self, san_pham, cho_luu=True):
        item = _goc("a")[0]
        st = {"status": "queued"}
        with mock.patch.object(wfs.lib, "get_item", return_value=item), mock.patch.object(wfs.lib, "list_items", return_value=[item]), \
                mock.patch.object(wfs, "_job_con_video", return_value={"id": "j"} if cho_luu else None), \
                mock.patch.object(wfs, "_save_product", side_effect=lambda job, it, ten, s, o=None: s.update(product_id=san_pham)) as luu:
            wfs._lam_not(item, _opts(), "W", st)
        return st, luu

    def test_luu_thanh_pham_tu_tac_vu_con_file_khong_dung_lai_video(self):
        st, luu = self._chay("p1")
        luu.assert_called_once()
        self.assertEqual((st["status"], st["stage"], st["product_id"]), ("done", "Đã lưu thành phẩm", "p1"))

    def test_khong_luu_duoc_thi_bao_loi(self):
        st, _ = self._chay(None)
        self.assertEqual(st["status"], "error")

    def test_het_viec_de_lam_thi_bo_qua(self):
        st, luu = self._chay("p1", cho_luu=False)
        luu.assert_not_called()
        self.assertEqual(st["status"], "skipped")


class ThuTuChayTest(unittest.TestCase):
    def test_luu_thanh_pham_truoc_video_moi_va_dung_chung_gioi_han(self):
        thu_tu = []
        cu, moi1, moi2 = ({"id": x, "title": x} for x in ("cu", "m1", "m2"))
        wf = {"id": "w", "name": "W", "options": {"langs": ["vi"]}, "limit": 2}
        run = {"cancel": False, "trigger": "manual", "items": [], "error": None, "crawl": None}
        with mock.patch.object(wfs, "_load", return_value=[]), \
                mock.patch.object(wfs, "_can_lam_not", return_value=[cu]), \
                mock.patch.object(wfs, "_eligible_items", return_value=[moi1, moi2]), \
                mock.patch.object(wfs, "_lam_not", side_effect=lambda i, o, n, st: (thu_tu.append(("nốt", i["id"])), st.update(status="done"))), \
                mock.patch.object(wfs, "_process_item", side_effect=lambda i, o, n, st, r: (thu_tu.append(("mới", i["id"])), st.update(status="done"))):
            wfs._run(wf, run)
        self.assertEqual(thu_tu, [("nốt", "cu"), ("mới", "m1")])                              # limit = 2 dùng chung: 1 lưu thành phẩm + 1 video mới
        self.assertEqual([i["finishing"] for i in run["items"]], [True, False])
        self.assertEqual((run["status"], run["ok"]), ("done", 2))

    def test_gioi_han_chung_khong_lay_video_moi_khi_con_nhieu_video_cho_luu(self):
        thu_tu = []
        cu = [{"id": x, "title": x} for x in ("c1", "c2", "c3")]
        wf = {"id": "w", "name": "W", "options": {"langs": ["vi"]}, "limit": 1}
        run = {"cancel": False, "trigger": "manual", "items": [], "error": None, "crawl": None}
        with mock.patch.object(wfs, "_load", return_value=[]), mock.patch.object(wfs, "_can_lam_not", return_value=cu), \
                mock.patch.object(wfs, "_eligible_items", return_value=[{"id": "m1", "title": "m1"}]), \
                mock.patch.object(wfs, "_lam_not", side_effect=lambda i, o, n, st: (thu_tu.append(i["id"]), st.update(status="done"))), \
                mock.patch.object(wfs, "_process_item", side_effect=lambda i, o, n, st, r: thu_tu.append(i["id"])):
            wfs._run(wf, run)
        self.assertEqual(thu_tu, ["c1"])

    def test_quy_trinh_khong_con_buoc_lay_video_tu_kenh(self):
        self.assertFalse(hasattr(wfs, "_crawl_step"))                                          # việc của tầng Lưu trữ (crawl_mot_kenh)
        self.assertFalse(hasattr(wfs, "_dang_trinh_duyet"))                                    # việc của tầng Studio (dang_thanh_pham)


class SoLieuTest(unittest.TestCase):
    def test_stats_xong_chi_khi_da_co_thanh_pham_va_xep_luu_thanh_pham_len_dau(self):
        goc = [_goc("xong"), _goc("do"), _goc("moi", xong=False)]
        w = {"id": "w", "name": "W", "options": {"langs": ["vi"]}, "limit": 5, "sources": []}
        with mock.patch.object(wfs.lib, "list_items", return_value=[g[0] for g in goc]), \
                mock.patch.object(wfs, "_job_con_video", side_effect=lambda it: {"id": "j"} if it["id"] == "do" else None), \
                mock.patch.object(wfs, "_crawl_public", return_value={}), mock.patch.object(wfs, "_public_schedule", return_value={}):
            ket_qua = wfs._public(w, goc)
        st = ket_qua["stats"]
        self.assertEqual((st["done"], st["active"], st["finishing"], st["pending"]), (1, 1, 1, 1))   # "do" dựng xong nhưng chưa có thành phẩm: đang xử lý
        self.assertEqual([(n["id"], n["finishing"]) for n in ket_qua["next"]], [("do", True), ("moi", False)])

    def test_dang_cu_trong_tuy_chon_bi_bo_khi_luu(self):
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        o = WorkflowOptions(langs=["vi"], dang={"dich": ["0123456789ab"]})
        self.assertIsNone(wfs._options_dict(o)["dang"])                                         # đăng không còn là tuỳ chọn của quy trình


if __name__ == "__main__":
    unittest.main()
