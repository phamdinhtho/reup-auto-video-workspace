"""Chạy ngay một quy trình theo lịch với video do người dùng CHỈ ĐỊNH (tu_dong_hoa/services/quy_trinh.py: `_chon_theo_ma`, `run_now(item_ids=)`, `_public()["pick"]`)."""

import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.services import quy_trinh


def _muc(ma, flow=None, nen_tang="YouTube", kenh="Kênh A", **kw):
    item = {"id": ma, "platform": nen_tang, "channel": kenh, "title": f"Video {ma}", **kw}
    return item, {"flow": flow, "missing": False, "product": False}


KHO = [
    _muc("a"),                                                         # chưa chạy
    _muc("b", {"status": "error", "attempts": 1}),                     # lỗi, còn được thử lại
    _muc("c", {"status": "done"}),                                     # đã xong
    _muc("d", {"status": "running"}),                                  # đang chạy
    _muc("e", {"status": "error", "attempts": quy_trinh.MAX_ATTEMPTS}),  # hết số lần thử
    _muc("f", nen_tang="Bilibili", kenh="Kênh B"),                     # khác nguồn
    _muc("g"),
]


class ChonTheoMaTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(quy_trinh, "_snapshot", return_value=KHO)
        p.start()
        self.addCleanup(p.stop)

    def ids(self, chon, nguon=("YouTube",)):
        return [i["id"] for i in quy_trinh._chon_theo_ma(chon, list(nguon), [], "wf1")]

    def test_giu_dung_thu_tu_da_chon_khong_theo_thu_tu_kho(self):
        self.assertEqual(self.ids(["g", "a"]), ["g", "a"])

    def test_bo_video_khong_du_dieu_kien(self):
        self.assertEqual(self.ids(["a", "c", "d", "e", "b"]), ["a", "b"])

    def test_bo_video_khong_thuoc_nguon_va_ma_la(self):
        self.assertEqual(self.ids(["f", "khong-co", "a"]), ["a"])
        self.assertEqual(self.ids(["f"], nguon=("Bilibili",)), ["f"])

    def test_bo_ma_trung(self):
        self.assertEqual(self.ids(["a", "a", "g", "a"]), ["a", "g"])

    def test_khong_bi_gioi_han_limit(self):
        """Chọn nhiều hơn `limit` của quy trình thì vẫn chạy hết (limit chỉ áp cho lần tự chọn)."""
        self.assertEqual(self.ids(["a", "b", "g"]), ["a", "b", "g"])

    def test_quy_trinh_khac_da_gan_tay_thi_khong_lay(self):
        kho = [_muc("x", workflow_id="wf-khac"), _muc("y", workflow_id="wf1")]
        with mock.patch.object(quy_trinh, "_snapshot", return_value=kho):
            self.assertEqual(self.ids(["x", "y"], nguon=()), ["y"])


class RunNowChonTest(unittest.TestCase):
    WF = {"id": "wf1", "name": "QT", "sources": ["YouTube"], "options": {"mode": "original"}, "limit": 1}

    def test_khong_con_video_hop_le_thi_422_va_khong_bat_dau_lan_chay(self):
        with mock.patch.object(quy_trinh.lib, "require_library"), \
             mock.patch.object(quy_trinh, "_load", return_value=[self.WF]), \
             mock.patch.object(quy_trinh, "_snapshot", return_value=KHO), \
             mock.patch.object(quy_trinh.threading, "Thread") as luong:
            with self.assertRaises(HTTPException) as cm:
                quy_trinh.run_now("wf1", "manual", ["c", "d", "khong-co"])
            self.assertEqual(cm.exception.status_code, 422)
            luong.assert_not_called()
            self.assertIsNone(quy_trinh._active)

    def test_lan_chay_ghi_dung_cac_ma_hop_le(self):
        quy_trinh._runs.pop("wf1", None)
        try:
            with mock.patch.object(quy_trinh.lib, "require_library"), \
                 mock.patch.object(quy_trinh, "_load", return_value=[self.WF]), \
                 mock.patch.object(quy_trinh, "_snapshot", return_value=KHO), \
                 mock.patch.object(quy_trinh.threading, "Thread") as luong:
                quy_trinh.run_now("wf1", "manual", ["g", "c", "a"])
                self.assertEqual(quy_trinh._runs["wf1"]["only_ids"], ["g", "a"])
                luong.return_value.start.assert_called_once()
        finally:
            quy_trinh._runs.pop("wf1", None)
            quy_trinh._active = None

    def test_khong_chi_dinh_thi_giu_hanh_vi_cu(self):
        quy_trinh._runs.pop("wf1", None)
        try:
            with mock.patch.object(quy_trinh.lib, "require_library"), \
                 mock.patch.object(quy_trinh, "_load", return_value=[self.WF]), \
                 mock.patch.object(quy_trinh.threading, "Thread"):
                quy_trinh.run_now("wf1", "manual")
                self.assertIsNone(quy_trinh._runs["wf1"]["only_ids"])
        finally:
            quy_trinh._runs.pop("wf1", None)
            quy_trinh._active = None


class DanhSachChonTest(unittest.TestCase):
    def test_pick_liet_ke_video_cho_xu_ly_khong_bi_limit_cat(self):
        wf = {"id": "wf1", "name": "QT", "sources": ["YouTube"], "options": {"mode": "original"}, "limit": 1, "schedule": {}}
        with mock.patch.object(quy_trinh, "_product_map", return_value={}), \
             mock.patch.object(quy_trinh, "_public_schedule", return_value={}):
            pub = quy_trinh._public(wf, KHO)
        self.assertEqual([p["id"] for p in pub["pick"]], ["a", "b", "g"])
        self.assertEqual(len(pub["next"]), 1)                          # `next` vẫn theo `limit`
        self.assertTrue(pub["pick"][1]["retry"])


class XepThuTuTest(unittest.TestCase):
    """Thứ tự xử lý video chờ do người dùng xếp (`wf["thu_tu"]`, PUT /api/workflows/{id}/thu-tu), 28/11/2026."""
    WF = {"id": "wf1", "name": "QT", "sources": ["YouTube"], "options": {"mode": "original"}, "limit": 1, "schedule": {}}

    def _muc_cho(self, *ma):
        return [dict(id=m) for m in ma]

    def test_video_da_xep_dung_truoc_dung_thu_tu_video_moi_xep_sau_theo_mac_dinh(self):
        wf = {**self.WF, "thu_tu": ["g", "khong-con", "a"]}
        with mock.patch.object(quy_trinh, "_la_lam_lai", side_effect=lambda i, pm: i["id"] == "h"):
            ra = quy_trinh._xep_cho_xu_ly(wf, self._muc_cho("a", "b", "g", "h"), {})
        self.assertEqual([i["id"] for i in ra], ["g", "a", "h", "b"])      # h (làm lại) vẫn trước b trong phần chưa xếp

    def test_chua_xep_thi_giu_thu_tu_mac_dinh(self):
        with mock.patch.object(quy_trinh, "_la_lam_lai", side_effect=lambda i, pm: i["id"] == "g"):
            ra = quy_trinh._xep_cho_xu_ly(self.WF, self._muc_cho("a", "b", "g"), {})
        self.assertEqual([i["id"] for i in ra], ["g", "a", "b"])

    def _public(self, wf):
        with mock.patch.object(quy_trinh, "_product_map", return_value={}), \
             mock.patch.object(quy_trinh, "_public_schedule", return_value={}):
            return quy_trinh._public(wf, KHO)

    def test_khoi_video_se_chay_theo_thu_tu_da_xep(self):
        pub = self._public({**self.WF, "thu_tu": ["g", "b"]})
        self.assertEqual([p["id"] for p in pub["pick"]], ["g", "b", "a"])
        self.assertEqual([p["id"] for p in pub["next"]], ["g"])             # lần tới chạy đúng video xếp đầu
        self.assertEqual([p["da_xep"] for p in pub["pick"]], [True, True, False])
        self.assertTrue(pub["thu_tu_rieng"])
        self.assertIn("anh", pub["pick"][0])
        self.assertFalse(self._public(self.WF)["thu_tu_rieng"])

    def test_hang_tu_chay_theo_thu_tu_da_xep(self):
        wf = {**self.WF, "options": {"mode": "original", "langs": ["vi"]}, "thu_tu": ["g", "a"]}
        with mock.patch.object(quy_trinh, "_load", return_value=[wf]), \
             mock.patch.object(quy_trinh, "_snapshot", return_value=KHO), \
             mock.patch.object(quy_trinh, "_product_map", return_value={}), \
             mock.patch.object(quy_trinh, "_ke_hoach_lam_not", return_value=None), \
             mock.patch.object(quy_trinh, "_ung_vien_dat_lai", return_value=[]), \
             mock.patch.object(quy_trinh, "_public_schedule", return_value={}):
            hang = quy_trinh.hang_tu_chay()
        self.assertEqual({m: hang[m]["vi_tri"] for m in ("g", "a", "b")}, {"g": 0, "a": 1, "b": 2})

    def test_luu_thu_tu_chi_giu_video_dang_cho_cua_quy_trinh(self):
        luu = []
        with mock.patch.object(quy_trinh.lib, "require_library"), \
             mock.patch.object(quy_trinh, "_load", side_effect=lambda: [dict(self.WF)]), \
             mock.patch.object(quy_trinh, "_save", side_effect=lambda wfs: luu.append(wfs[0])), \
             mock.patch.object(quy_trinh, "_snapshot", return_value=KHO), \
             mock.patch.object(quy_trinh, "get_overview", return_value={}):
            quy_trinh.dat_thu_tu("wf1", ["g", "c", "f", "khong-co", "a", "g"])   # c đã xong, f khác nguồn, mã lạ, mã trùng
            quy_trinh.dat_thu_tu("wf1", [])
        self.assertEqual(luu[0]["thu_tu"], ["g", "a"])
        self.assertNotIn("thu_tu", luu[1])                                  # rỗng = về thứ tự mặc định

    def test_mo_hinh_chi_nhan_ma_video_hop_le(self):
        from pydantic import ValidationError
        from backend.tu_dong_hoa.models.quy_trinh import XepThuTuVideo
        self.assertEqual(XepThuTuVideo(ids=["0123456789ab"]).ids, ["0123456789ab"])
        with self.assertRaises(ValidationError):
            XepThuTuVideo(ids=["../x"])


class GomTheoVideoTest(unittest.TestCase):
    """12/12/2026: làm xong hết các phần của một video rồi mới sang video khác (các phần về Kho theo từng đợt, nên xếp theo lúc vào Kho thì chúng nằm rải rác)."""
    WF = {"id": "wf1", "name": "QT", "sources": ["Bilibili"], "options": {"mode": "original"}, "limit": 1, "schedule": {}}

    def phan(self, bv, p, phut, tong=3, **kw):
        ma = f"{bv}-{p}"
        return {"id": ma, "platform": "Bilibili", "added_at": f"2026-12-11T10:{phut:02d}:00", "title": ma, "nhieu_phan": {"bvid": bv, "p": p, "tong": tong}, **kw}

    def manh(self, goc, k, tong=3, **kw):
        return {"id": f"{goc['id']}.{k}", "platform": goc["platform"], "added_at": goc["added_at"], "title": f"{goc['title']} ({k}/{tong})",
                "part_of": {"source_id": goc["id"], "so_phan": k, "tong": tong}, **kw}

    def xep(self, todo, kho=None, wf=None, lam_lai=()):
        todo = sorted(todo, key=lambda i: i.get("added_at") or "")                       # như `_snapshot`
        with mock.patch.object(quy_trinh.lib, "list_items", return_value=list(reversed(kho if kho is not None else todo))), \
             mock.patch.object(quy_trinh, "_la_lam_lai", side_effect=lambda i, pm: i["id"] in lam_lai):
            return [i["id"] for i in quy_trinh._xep_cho_xu_ly(wf or self.WF, todo, {})]

    def test_cac_phan_ve_theo_dot_van_lien_nhau_dung_thu_tu(self):
        le = {"id": "le", "platform": "Bilibili", "added_at": "2026-12-11T10:02:00", "title": "Video một phần", "nhieu_phan": {"bvid": "L", "p": 1, "tong": 1}}
        todo = [self.phan("A", 2, 1), self.phan("B", 1, 3), self.phan("A", 1, 5), self.phan("B", 2, 6), self.phan("A", 10, 7, tong=12), le]
        self.assertEqual(self.xep(todo), ["A-1", "A-2", "A-10", "le", "B-1", "B-2"])

    def test_video_dang_lam_do_duoc_lam_not_truoc_video_vao_kho_sau_no(self):
        """Phần 1 đã xong (không còn trong hàng) vẫn giữ chỗ cho cả video, kể cả khi file của nó đã dọn."""
        kho = [self.phan("A", 1, 1, archived=True, rel=None), self.phan("B", 1, 2), self.phan("A", 2, 30), self.phan("B", 2, 31)]
        self.assertEqual(self.xep(kho[1:], kho), ["A-2", "B-1", "B-2"])

    def test_manh_cua_phan_dung_dung_cho_cua_phan(self):
        a1, a2 = self.phan("A", 1, 1, split_into=["x"]), self.phan("A", 2, 20, split_into=["x"])
        b = self.phan("B", 1, 5)
        todo = [*(self.manh(a2, k) for k in (2, 1)), b, *(self.manh(a1, k) for k in (1, 3, 2))]
        self.assertEqual(self.xep(todo, [a1, a2, *todo]), ["A-1.1", "A-1.2", "A-1.3", "A-2.1", "A-2.2", "B-1"])

    def test_video_dai_da_chia_khong_phai_bilibili(self):
        goc = {"id": "dai", "platform": "YouTube", "title": "Video dài", "added_at": "2026-12-11T10:04:00", "split_into": ["x"]}
        khac = {"id": "k", "platform": "YouTube", "title": "Khác", "added_at": "2026-12-11T10:04:00"}
        todo = [self.manh(goc, 10, 10), khac, self.manh(goc, 2, 10)]
        self.assertEqual(self.xep(todo, [goc, *todo]), ["dai.2", "dai.10", "k"])          # cùng giây: không trộn với video khác, 2 trước 10

    def test_lam_lai_va_thu_tu_nguoi_dung_van_dung_truoc(self):
        todo = [self.phan("A", 1, 1), self.phan("B", 1, 2), self.phan("A", 2, 3), self.phan("B", 2, 4), self.phan("C", 1, 5)]
        self.assertEqual(self.xep(todo, lam_lai=("B-2", "C-1")), ["B-2", "C-1", "A-1", "A-2", "B-1"])
        self.assertEqual(self.xep(todo, wf={**self.WF, "thu_tu": ["C-1", "A-2"]}), ["C-1", "A-2", "A-1", "B-1", "B-2"])

    def test_khong_co_video_nhieu_phan_thi_khong_doc_kho(self):
        todo = [{"id": m} for m in "cab"]
        with mock.patch.object(quy_trinh.lib, "list_items", side_effect=AssertionError("không cần đọc Kho")):
            self.assertEqual(quy_trinh._gom_theo_video(todo), todo)


if __name__ == "__main__":
    unittest.main()
