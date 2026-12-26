"""Bộ canh `tools/chay_an_toan.py` (28/11/2026, thay `uvicorn --reload`): thấy code backend đổi thì chỉ khởi động lại server khi máy rảnh
(`GET /api/he-thong/ban`), dừng server êm bằng Ctrl+Break. Phần quyết định chạy với đồng hồ giả; phần dừng êm chạy tiến trình con thật (Windows)."""

import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from contextlib import redirect_stdout

PATH = Path(__file__).resolve().parents[2] / "tools" / "chay_an_toan.py"
spec = importlib.util.spec_from_file_location("chay_an_toan", PATH)
ca = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ca)


class ChupFileTest(unittest.TestCase):
    def test_thay_sua_them_xoa_bo_pycache(self):
        with tempfile.TemporaryDirectory() as d:
            g = Path(d)
            (g / "a.py").write_text("x = 1")
            (g / "con").mkdir()
            (g / "con" / "b.py").write_text("y = 1")
            (g / "__pycache__").mkdir()
            (g / "__pycache__" / "a.cpython-314.py").write_text("")
            (g / "ghi-chu.txt").write_text("không phải .py")
            cu = ca.chup(g)
            self.assertEqual(sorted(Path(k).name for k in cu), ["a.py", "b.py"])
            self.assertEqual(ca.khac(cu, ca.chup(g)), [])
            (g / "con" / "b.py").write_text("y = 2")
            os.utime(g / "con" / "b.py", ns=(cu[str(g / "con" / "b.py")] + 10 ** 9,) * 2)
            (g / "c.py").write_text("")
            (g / "a.py").unlink()
            self.assertEqual(ca.khac(cu, ca.chup(g)), sorted([str(g / "a.py"), str(g / "c.py"), str(g / "con" / "b.py")]), "xoá, thêm, sửa đều tính")


class BoCanhTest(unittest.TestCase):
    """Đồng hồ giả: t = giây. `hoi` trả lần lượt các câu trả lời của /api/he-thong/ban."""

    def setUp(self):
        self.canh = ca.BoCanh()
        self.tra_loi = []
        self.so_lan_hoi = 0

    def hoi(self):
        self.so_lan_hoi += 1
        return self.tra_loi.pop(0)

    def buoc(self, t, con_song=True):
        with redirect_stdout(io.StringIO()) as out:
            kq = self.canh.buoc(t, con_song, self.hoi)
        self.in_ra = out.getvalue()
        return kq

    def test_khong_doi_thi_khong_lam_gi(self):
        self.assertEqual(self.buoc(100), "")
        self.assertEqual(self.so_lan_hoi, 0)

    def test_cho_code_dung_yen_roi_moi_hoi_va_ranh_hai_lan_lien_thi_nap(self):
        self.canh.thay_doi(0, ["a.py"])
        self.canh.thay_doi(2, ["b.py"])                          # còn đang sửa
        self.assertEqual(self.buoc(4), "", "chưa đứng yên đủ LANG giây kể từ lần sửa cuối")
        self.assertEqual(self.so_lan_hoi, 0)
        self.tra_loi = [(False, []), (False, [])]
        self.assertEqual(self.buoc(5.1), "", "rảnh lần một: chưa nạp")
        self.assertEqual(self.buoc(6), "", "chưa tới lần hỏi kế tiếp")
        self.assertEqual(self.buoc(10.2), "nap_lai")
        self.assertEqual(self.canh.file, {"a.py", "b.py"})
        self.canh.da_nap()
        self.assertEqual(self.buoc(30), "")

    def test_ban_thi_cho_va_in_viec_dang_chay_mot_lan(self):
        self.canh.thay_doi(0, ["a.py"])
        self.tra_loi = [(True, ["Quy trình «A» đang xử lý video"]), (True, ["Quy trình «A» đang xử lý video"]), (False, []), (True, ["Đang đăng bài lên TikTok"]),
                        (False, []), (False, [])]
        self.assertEqual(self.buoc(5), "")
        self.assertIn("chờ máy rảnh để nạp lại: Quy trình «A» đang xử lý video", self.in_ra)
        self.assertEqual(self.buoc(10), "")
        self.assertEqual(self.in_ra, "", "cùng việc thì không in lại")
        self.assertEqual(self.buoc(15), "", "rảnh một lần")
        self.assertEqual(self.buoc(20), "", "lại bận: đếm rảnh về 0")
        self.assertIn("Đang đăng bài lên TikTok", self.in_ra)
        self.assertEqual(self.buoc(25), "")
        self.assertEqual(self.buoc(30), "nap_lai")

    def test_khong_hoi_duoc_server_thi_coi_nhu_ban(self):
        self.canh.thay_doi(0, ["a.py"])
        self.tra_loi = [(None, ["không hỏi được server (URLError)"])] * 5
        for t in (5, 10, 15, 20, 25):
            self.assertEqual(self.buoc(t), "")

    def test_server_da_dung_thi_chay_lai_ngay_khong_hoi(self):
        self.canh.thay_doi(0, ["a.py"])
        self.assertEqual(self.buoc(5, con_song=False), "chay")
        self.assertEqual(self.so_lan_hoi, 0)

    def test_cho_toi_da_thi_nap_du_ban(self):
        self.canh = ca.BoCanh(cho_toi_da=60)
        self.canh.thay_doi(0, ["a.py"])
        self.tra_loi = [(True, ["Việc lịch tầng Studio đang chạy"])] * 20
        self.assertEqual(self.buoc(30), "")
        self.assertEqual(self.buoc(61), "nap_lai")
        self.assertIn("NAP_LAI_CHO_TOI_DA", self.in_ra)


class HoiBanTest(unittest.TestCase):
    def test_khong_co_server_thi_none(self):
        ban, viec = ca.hoi_ban("http://127.0.0.1:9/api/he-thong/ban", cho=2)
        self.assertIsNone(ban)
        self.assertIn("không hỏi được server", viec[0])


@unittest.skipUnless(os.name == "nt", "dừng êm bằng Ctrl+Break chỉ có trên Windows")
class DungEmTest(unittest.TestCase):
    def test_ctrl_break_de_tien_trinh_tu_don_dep_roi_thoat(self):
        with tempfile.TemporaryDirectory() as d:
            dau = Path(d) / "da-don.txt"
            kich_ban = Path(d) / "con.py"
            kich_ban.write_text(textwrap.dedent(f"""
                import signal, sys, time
                def thoat(*_):
                    open(r"{dau}", "w").write("đã dọn")
                    sys.exit(0)
                signal.signal(signal.SIGBREAK, thoat)
                open(r"{dau}.san-sang", "w").write("")
                while True:
                    time.sleep(0.1)
            """), encoding="utf-8")
            p = subprocess.Popen([sys.executable, str(kich_ban)], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            self.addCleanup(lambda: p.poll() is None and p.kill())
            for _ in range(100):
                if Path(f"{dau}.san-sang").exists():
                    break
                time.sleep(0.1)
            t0 = time.time()
            ca.dung(p)
            self.assertLess(time.time() - t0, 10)
            self.assertEqual(p.returncode, 0)
            self.assertEqual(dau.read_text(), "đã dọn", "tiến trình con chạy bước dọn của nó (như lifespan của uvicorn), không bị giết cứng")


if __name__ == "__main__":
    unittest.main()
