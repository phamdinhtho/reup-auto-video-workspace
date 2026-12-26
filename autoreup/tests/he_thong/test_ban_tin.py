"""Bản tin buổi sáng (he_thong/services/ban_tin.py): soạn từ dữ liệu giả, tới giờ thì tạo một lần mỗi ngày, đếm bài mới lên so với lần trước."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.he_thong.services import ban_tin as bt

GIB = 1024 ** 3


def _iso(ts):
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def _goc(ma, by, status, at, error=""):
    return {"id": ma, "title": f"Video {ma}", "flow": {"status": status, "by": by, "at": _iso(at), "error": error}}


def _tp(ma, added, dang=None):
    return {"id": ma, "title": f"TP {ma}", "product": {"workflow": "A"}, "added_at": _iso(added),
            "publish": {"via": "browser", "dang": {nt: {"link": l} for nt, l in (dang or {}).items()}}}


T0 = datetime(2026, 11, 28, 7, 30).timestamp()


class SoanTest(unittest.TestCase):
    def test_dem_theo_quy_trinh_trong_khoang(self):
        items = [_goc("a", "Thơ Phạm", "done", T0 - 3600), _goc("b", "Thơ Phạm", "error", T0 - 7200, "Gemini chưa đăng nhập"),
                 _goc("c", "Trẻ em", "done", T0 - 600), _goc("d", "Trẻ em", "done", T0 - 3 * 86400),          # ngoài khoảng
                 _goc("e", "Trẻ em", "running", T0 - 100), _tp("p1", T0 - 500), _tp("p2", T0 - 5 * 86400)]
        x = bt.soan(T0 - 86400, T0, items, None, [{"ten": "A", "so": 3}, {"ten": "B", "so": 0}], 140 * GIB, [])
        self.assertEqual((x["xong"], x["loi"], x["thanh_pham_moi"]), (2, 1, 1))
        self.assertEqual([(g["ten"], g["xong"], g["loi"]) for g in x["xu_ly"]], [("Thơ Phạm", 1, 1), ("Trẻ em", 1, 0)])
        self.assertEqual(x["loi_ds"][0]["loi"], "Gemini chưa đăng nhập")
        self.assertEqual((x["cho_dang"], x["tong_cho_dang"]), ([{"ten": "A", "so": 3}], 3))
        self.assertIsNone(x["dang"])
        self.assertEqual(x["tom_tat"], "Xử lý xong 2 video, 1 lỗi · chưa đếm được bài đăng (bản tin đầu tiên) · 3 thành phẩm sẵn sàng đăng · ổ trống 140 GB · "
                                       "không có việc cần chú ý.")

    def test_bai_moi_so_voi_anh_chup_truoc(self):
        items = [_tp("p1", T0 - 500, {"youtube": "https://y/1", "tiktok": "https://t/1"}), _tp("p2", T0 - 500, {"facebook": None})]
        x = bt.soan(T0 - 86400, T0, items, ["p1|youtube"], [], None, [{"level": "error", "title": "Gemini cần đăng nhập lại"}, {"level": "info", "title": "x"}])
        self.assertEqual([(d["id"], d["nen_tang"]) for d in x["dang"]], [("p1", "TikTok")])
        self.assertEqual(x["can_chu_y"], {"loi": 1, "canh_bao": 0, "tieu_de": ["Gemini cần đăng nhập lại"]})
        self.assertIn("lên 1 bài", x["tom_tat"])
        self.assertIn("1 việc cần chú ý (1 lỗi)", x["tom_tat"])
        self.assertEqual(bt.cap_da_dang(items), ["p1|tiktok", "p1|youtube"])


class LichTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(bt, "FILE", Path(self.tmp.name) / "ban_tin.json")
        p.start()
        self.addCleanup(p.stop)
        self.items = [_goc("a", "A", "done", T0 - 3600), _tp("p1", T0 - 100, {"youtube": "https://y/1"})]
        self.da_hien = []

    def thu_thap(self):
        return self.items, [], 50 * GIB, []

    def hien(self, tieu_de, noi_dung):
        self.da_hien.append((tieu_de, noi_dung))
        return True, ""

    def vong(self, t):
        return bt.mot_vong(t, self.thu_thap, self.hien)

    def test_truoc_gio_khong_tao_toi_gio_tao_mot_lan(self):
        self.assertIsNone(self.vong(T0 - 60))
        x = self.vong(T0 + 60)
        self.assertEqual(x["xong"], 1)
        self.assertEqual(self.da_hien[0][0], "AutoReup · Bản tin sáng 28/11")
        self.assertIsNone(self.vong(T0 + 3600))                                   # cùng ngày: không tạo lại
        self.assertEqual(bt.trang_thai(T0 + 3600)["gan_nhat"]["thong_bao"], {"ok": True, "loi": ""})
        self.assertEqual(bt.trang_thai(T0 + 3600)["ke_tiep"], T0 + 86400)

    def test_hom_sau_tinh_tu_ban_tin_truoc_va_dem_bai_moi(self):
        self.vong(T0 + 60)
        self.items.append(_tp("p2", T0 + 5000, {"tiktok": "https://t/2"}))
        self.items.append(_goc("b", "A", "done", T0 + 4000))
        x = self.vong(T0 + 86400 + 60)
        self.assertEqual(x["tu"], T0 + 60)
        self.assertEqual(x["xong"], 1)                                            # video "a" đã nằm trong bản tin trước
        self.assertEqual([(d["id"], d["nen_tang"]) for d in x["dang"]], [("p2", "TikTok")])

    def test_tat_thi_khong_tao_va_doi_gio(self):
        bt.cai_dat(bat=False)
        self.assertIsNone(self.vong(T0 + 60))
        self.assertIsNone(bt.trang_thai(T0)["ke_tiep"])
        bt.cai_dat(bat=True, gio="09:00")
        self.assertIsNone(self.vong(T0 + 60))                                     # 07:31 chưa tới 09:00
        self.assertIsNotNone(self.vong(T0 + 2 * 3600))
        with self.assertRaises(HTTPException):
            bt.cai_dat(gio="25:00")

    def test_tao_tay_khong_hien_thong_bao_va_khong_lam_mat_ban_tin_sang(self):
        x = bt.tao(T0 - 3600, self.thu_thap)
        self.assertEqual(self.da_hien, [])
        self.assertEqual(bt.trang_thai(T0 - 3600)["gan_nhat"]["den"], x["den"])
        sang = self.vong(T0 + 60)                                                 # 06:30 tạo tay, 07:31 vẫn có bản tin sáng
        self.assertEqual(sang["tu"], T0 - 3600)
        self.assertEqual(len(self.da_hien), 1)


if __name__ == "__main__":
    unittest.main()
