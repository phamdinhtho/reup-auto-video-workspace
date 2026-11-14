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


if __name__ == "__main__":
    unittest.main()
