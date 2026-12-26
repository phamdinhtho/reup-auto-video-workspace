"""stop-windows.bat (`tools/dung_ca_hai.py`, 12/12/2026): báo bộ canh dừng API êm bằng file, hỏi lại khi máy bận, và chỉ tắt đúng Vite của autoreup-web."""

import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import chay_an_toan as ca     # noqa: E402
import dung_ca_hai as dung    # noqa: E402
sys.path.remove(str(TOOLS))

WEB = r"D:\ws\autoreup\..\autoreup-web"
VITE = r'"node"   "D:\ws\autoreup-web\node_modules\.bin\\..\vite\bin\vite.js"'


def tt(pid, cha, ten, lenh):
    return {"ProcessId": pid, "ParentProcessId": cha, "Name": ten, "CommandLine": lenh}


class ChonDeTatTest(unittest.TestCase):
    def test_cua_so_do_run_windows_mo_thi_tat_ca_cua_so(self):
        ds = [tt(1, 0, "explorer.exe", None), tt(10, 1, "cmd.exe", 'cmd  /c "title AutoReup Web& (npm run dev) || pause"'),
              tt(11, 10, "node.exe", "npm-cli.js run dev"), tt(12, 11, "cmd.exe", "cmd.exe /d /s /c vite"), tt(13, 12, "node.exe", VITE)]
        self.assertEqual(dung.chon_de_tat(ds, 13, WEB), 10)

    def test_nguoi_dung_tu_go_npm_run_dev_thi_chi_tat_vite_giu_terminal(self):
        ds = [tt(10, 1, "powershell.exe", "powershell"), tt(11, 10, "node.exe", "npm-cli.js run dev"), tt(13, 11, "node.exe", VITE)]
        self.assertEqual(dung.chon_de_tat(ds, 13, WEB), 13)

    def test_vite_cua_project_khac_hay_chuong_trinh_khac_thi_khong_dung(self):
        self.assertIsNone(dung.chon_de_tat([tt(13, 1, "node.exe", r"node D:\khac\node_modules\vite\bin\vite.js")], 13, WEB))
        self.assertIsNone(dung.chon_de_tat([tt(13, 1, "python.exe", None)], 13, WEB))
        self.assertIsNone(dung.chon_de_tat([], 13, WEB))

    def test_vong_cha_con_do_pid_dung_lai_khong_lap_mai(self):
        self.assertEqual(dung.chon_de_tat([tt(13, 14, "node.exe", VITE), tt(14, 13, "node.exe", "")], 13, WEB), 13)

    def test_dau_khop_voi_run_windows_bat(self):
        self.assertIn(f'cmd /c "{dung.DAU_WEB}&', (TOOLS.parent / "run-windows.bat").read_text(encoding="utf-8"))


class HoiTruocKhiTatTest(unittest.TestCase):
    def hoi(self, ban, tra_loi):
        with mock.patch.object(dung, "hoi_ban", return_value=ban), mock.patch("builtins.input", side_effect=tra_loi) as nhap, redirect_stdout(io.StringIO()) as ra:
            return dung.dong_y_tat(8000), nhap.call_count, ra.getvalue()

    def test_ranh_thi_khong_hoi(self):
        self.assertEqual(self.hoi((False, []), [])[:2], (True, 0))

    def test_ban_thi_liet_ke_va_mac_dinh_la_khong(self):
        kq, _, ra = self.hoi((True, ["Đang đăng bài lên TikTok"]), [""])
        self.assertFalse(kq)
        self.assertIn("Đang đăng bài lên TikTok", ra)
        self.assertTrue(self.hoi((True, ["x"]), ["c"])[0])
        self.assertFalse(self.hoi((True, ["x"]), [EOFError])[0], "chạy không có bàn phím: không tự tắt")

    def test_khong_hoi_duoc_server_thi_cung_hoi_nguoi_dung(self):
        self.assertEqual(self.hoi((None, ["không hỏi được"]), [""])[:2], (False, 1))


class FileBaoDungTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.goc = Path(d.name)
        (self.goc / "backend").mkdir()
        v = mock.patch.object(ca, "GOC", self.goc)
        v.start()
        self.addCleanup(v.stop)

    def test_bo_canh_thay_file_thi_dung_server_va_thoat_file_sot_thi_bo_qua(self):
        ca.file_dung(8799).write_text("")                          # sót từ lần trước: không được tắt server vừa mở
        con = []

        def mo(_lenh):
            self.assertFalse(ca.file_dung(8799).exists())
            con.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0))
            threading.Timer(0.5, lambda: ca.file_dung(8799).write_text("")).start()
            return con[0]

        with mock.patch.object(ca, "khoi_dong", mo), mock.patch.object(ca, "NHIP", 0.2), mock.patch.object(sys, "argv", ["x", "--port", "8799"]), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(ca.main(), 0)
        self.assertIsNotNone(con[0].poll(), "server con đã dừng")
        self.assertFalse(ca.file_dung(8799).exists())

    def test_khong_ai_nhan_thi_bao_va_khong_de_sot_file(self):
        with mock.patch.object(dung, "cong_mo", return_value=True), mock.patch.object(dung, "CHO_NHAN", 0.5), redirect_stdout(io.StringIO()) as ra:
            t0 = time.time()
            self.assertFalse(dung.tat_api(8799))
        self.assertLess(time.time() - t0, 5)
        self.assertIn("Ctrl+C", ra.getvalue())
        self.assertFalse(ca.file_dung(8799).exists())


if __name__ == "__main__":
    unittest.main()
