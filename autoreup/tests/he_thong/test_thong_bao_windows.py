"""Thông báo của Windows khi "Cần chú ý" có mục mới (he_thong/services/thong_bao_windows.py). Hàm hiện toast là GIẢ: không hiện gì thật."""

import base64
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.he_thong.services import thong_bao_windows as tb


def _muc(key, level="error", title="T", detail="D"):
    return {"key": key, "level": level, "title": title, "detail": detail}


class ChonMoiTest(unittest.TestCase):
    def test_chi_bao_loi_va_canh_bao_chua_tung_bao(self):
        moi, so, doi = tb.chon_moi([_muc("a"), _muc("b", "warn"), _muc("c", "info")], {}, 100.0)
        self.assertEqual([m["key"] for m in moi], ["a", "b"])
        self.assertEqual(set(so), {"a", "b"})
        self.assertTrue(doi)

    def test_con_do_thi_khong_bao_lai_va_khong_ghi(self):
        _, so, _ = tb.chon_moi([_muc("a")], {}, 100.0)
        moi, so2, doi = tb.chon_moi([_muc("a")], so, 200.0)
        self.assertEqual((moi, doi), ([], False))
        self.assertEqual(so2, so)

    def test_bien_mat_roi_quay_lai_som_khong_bao_lau_thi_bao_lai(self):
        _, so, _ = tb.chon_moi([_muc("a")], {}, 100.0)
        _, so, doi = tb.chon_moi([], so, 200.0)                       # biến mất: ghi lúc mất
        self.assertTrue(doi)
        self.assertEqual(so["a"]["mat"], 200.0)
        moi, so_som, _ = tb.chon_moi([_muc("a")], so, 300.0)          # quay lại sớm: không báo
        self.assertEqual(moi, [])
        self.assertIsNone(so_som["a"]["mat"])
        _, so_lau, _ = tb.chon_moi([], so, 200.0 + tb.NHAC_LAI + 1)   # vắng lâu: bỏ khỏi sổ
        self.assertNotIn("a", so_lau)
        moi, _, _ = tb.chon_moi([_muc("a")], so_lau, 200.0 + tb.NHAC_LAI + 2)
        self.assertEqual([m["key"] for m in moi], ["a"])


class SoanTest(unittest.TestCase):
    def test_mot_muc(self):
        t, n = tb.soan([_muc("a", title="Gemini cần đăng nhập lại", detail="Lần kiểm lúc 20:30:  chưa đăng nhập.")])
        self.assertEqual(t, "AutoReup · Gemini cần đăng nhập lại")
        self.assertEqual(n, "Lần kiểm lúc 20:30: chưa đăng nhập.")

    def test_nhieu_muc_gop_mot_thong_bao(self):
        t, n = tb.soan([_muc(str(i), "error" if i < 2 else "warn", title=f"Việc {i}") for i in range(5)])
        self.assertEqual(t, "AutoReup · 5 việc cần chú ý mới (2 lỗi)")
        self.assertEqual(n, "Việc 0; Việc 1; Việc 2 và 2 việc khác.")


class MotVongTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(tb, "FILE", Path(self.tmp.name) / "thong_bao.json"),
                  mock.patch.dict(os.environ, {"THONG_BAO_WINDOWS": "1"})):
            p.start()
            self.addCleanup(p.stop)
        self.da_hien = []
        self.muc = [_muc("ai-phien:gemini", title="Gemini cần đăng nhập lại")]

    def hien(self, tieu_de, noi_dung, mo):
        self.da_hien.append((tieu_de, noi_dung, mo))
        return True, ""

    def vong(self, t):
        return tb.mot_vong(t, chup=lambda: {"entries": self.muc}, hien=self.hien)

    def test_bao_mot_lan_roi_thoi(self):
        self.assertEqual(self.vong(100.0), {"moi": 1, "ok": True, "loi": ""})
        self.assertEqual(self.vong(220.0), {"moi": 0})
        self.assertEqual(len(self.da_hien), 1)
        self.assertEqual(self.da_hien[0][2], "http://127.0.0.1:5173/")
        lan = tb.trang_thai()["lan_cuoi"]
        self.assertEqual((lan["so"], lan["ok"]), (1, True))

    def test_tat_thi_khong_doc_khong_bao(self):
        tb.dat_bat(False)
        self.assertEqual(self.vong(100.0), {"bo_qua": "tat"})
        self.assertEqual(self.da_hien, [])
        self.assertFalse(tb.trang_thai()["bat"])
        tb.dat_bat(True)
        self.assertEqual(self.vong(200.0)["moi"], 1)

    def test_bien_moi_truong_tat_han(self):
        with mock.patch.dict(os.environ, {"THONG_BAO_WINDOWS": "0"}):
            self.assertEqual(self.vong(100.0), {"bo_qua": "tat"})
            self.assertTrue(tb.trang_thai()["tat_bang_bien"])

    def test_loi_khi_hien_van_ghi_so_de_khong_bao_don_dap(self):
        kq = tb.mot_vong(100.0, chup=lambda: {"entries": self.muc}, hien=lambda *a: (False, "PowerShell thoát mã 1."))
        self.assertEqual(kq["ok"], False)
        self.assertEqual(tb.trang_thai()["lan_cuoi"]["loi"], "PowerShell thoát mã 1.")
        self.assertEqual(self.vong(220.0), {"moi": 0})

    def test_dia_chi_giao_dien_chi_may_nay(self):
        with mock.patch.dict(os.environ, {"AUTOREUP_WEB_URL": "http://localhost:5174"}):
            self.assertEqual(tb._dia_chi_mo(), "http://localhost:5174/")
        with mock.patch.dict(os.environ, {"AUTOREUP_WEB_URL": "https://example.com"}):
            self.assertEqual(tb._dia_chi_mo(), "http://127.0.0.1:5173/")


class LenhPowerShellTest(unittest.TestCase):
    def test_ma_lenh_co_dinh_chi_doc_chu_tu_bien_moi_truong(self):
        ps = base64.b64decode(tb._MA_LENH).decode("utf-16-le")
        self.assertEqual(ps, tb._PS)
        self.assertTrue(ps.isascii())
        for bien in ("$env:TB_TIEU_DE", "$env:TB_NOI_DUNG", "$env:TB_MO"):
            self.assertIn(f"[System.Security.SecurityElement]::Escape({bien})", ps)

    def test_chu_di_qua_bien_moi_truong_khong_vao_lenh(self):
        with mock.patch.object(tb, "ho_tro", return_value=True), mock.patch.object(tb.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stderr=b"")
            self.assertEqual(tb._hien('Tên "lạ" <b>&', "nội dung", "http://127.0.0.1:5173/"), (True, ""))
        lenh, kw = run.call_args.args[0], run.call_args.kwargs
        self.assertNotIn('Tên "lạ" <b>&', " ".join(lenh))
        self.assertEqual(kw["env"]["TB_TIEU_DE"], 'Tên "lạ" <b>&')
        self.assertEqual(lenh[-1], tb._MA_LENH)


if __name__ == "__main__":
    unittest.main()
