"""Trình duyệt dùng chung: kiểm logic bằng DevTools GIẢ (không mở Edge). Hành vi với Edge thật đã kiểm riêng khi làm tính năng."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from backend.services.ai import chat_web
from backend.services.he_thong import trinh_duyet_chung as tc


class KhachGia:
    """Giả `_KhachDevTools`: ghi lại lệnh, giữ danh sách target."""

    ds: list = []

    def __init__(self, url=None):
        self.url = url
        self.lenh: list = []
        self.dong = False
        self.targets: dict = {}   # dùng chung giữa các kết nối giả qua class attr

    def call(self, method, params=None, session=None, timeout=30):
        self.lenh.append((method, dict(params or {})))
        KhachGia.ds.append((method, dict(params or {})))
        if method == "Target.createTarget":
            ma = f"T{len(KhachGia.targets_chung) + 1}"
            KhachGia.targets_chung[ma] = {"targetId": ma, "type": "page", "url": (params or {}).get("url", "about:blank")}
            return {"targetId": ma}
        if method == "Target.getTargets":
            return {"targetInfos": list(KhachGia.targets_chung.values())}
        if method == "Target.closeTarget":
            KhachGia.targets_chung.pop((params or {}).get("targetId"), None)
            return {"success": True}
        if method == "Browser.close":
            raise AssertionError("Browser.close tới trình duyệt THẬT: sẽ đóng cả trình duyệt chung của mọi tính năng")
        return {}

    def close(self):
        self.dong = True

    targets_chung: dict = {}


class TrinhDuyetChungTest(unittest.TestCase):
    def setUp(self):
        self.ho_so = Path(tempfile.mkdtemp(prefix="tdc-"))
        (self.ho_so / "DevToolsActivePort").write_text("12345\n/devtools/browser/abc\n", encoding="utf-8")
        KhachGia.targets_chung = {}
        KhachGia.ds = []
        self.mocks = [
            mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG": "1", "TRINH_DUYET_HIEN": "0", "TRINH_DUYET_CHUNG_DIR": str(self.ho_so)}),
            mock.patch.object(tc.tdb, "_KhachDevTools", KhachGia),
        ]
        for m in self.mocks:
            m.start()
        self.chung = tc.TrinhDuyetChung()

    def tearDown(self):
        for m in self.mocks:
            m.stop()

    def mo(self, url="about:blank", size="900,760", an=False):
        """Như `chat_web._page` / `_CuaSo`: `_launch` rồi tính năng TỰ gọi createTarget để có tab làm việc. Trả (tiến trình, cdp, targetId)."""
        p, c = self.chung.mo_cua_so(url, size, an)
        return p, c, c.call("Target.createTarget", {"url": "about:blank"})["targetId"]

    # ---- cấu hình
    def test_tat_mac_dinh_va_bat_bang_env_hoac_file(self):
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG": ""}):
            with mock.patch.object(tc, "THU_MUC_DU_LIEU", self.ho_so):
                self.assertFalse(tc.bat())
                (self.ho_so / "trinh_duyet.json").write_text(json.dumps({"chung": True}), encoding="utf-8")
                self.assertTrue(tc.bat())
                (self.ho_so / "trinh_duyet.json").write_text("{hong", encoding="utf-8")
                self.assertFalse(tc.bat())
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG": "0"}):
            self.assertFalse(tc.bat())

    def test_hien_cau_hinh_bang_env_hoac_file(self):
        with mock.patch.dict(os.environ, {"TRINH_DUYET_HIEN": "", "WEBCHAT_SHOW": "0"}), mock.patch.object(tc, "THU_MUC_DU_LIEU", self.ho_so):
            self.assertFalse(tc.hien())
            (self.ho_so / "trinh_duyet.json").write_text(json.dumps({"chung": True, "hien": True}), encoding="utf-8")
            self.assertTrue(tc.hien())
            with mock.patch.dict(os.environ, {"TRINH_DUYET_HIEN": "0"}):
                self.assertFalse(tc.hien())      # biến môi trường thắng file
        with mock.patch.dict(os.environ, {"TRINH_DUYET_HIEN": "1"}):
            self.assertTrue(tc.hien())

    def test_che_do_hien_cua_so_van_an_thi_hien_ra_nhung_o_nen_khong_gianh_focus(self):
        with mock.patch.dict(os.environ, {"TRINH_DUYET_HIEN": "1"}):
            self.mo("about:blank", "900,700", an=True)     # kiểu DeepSeek: vốn ẩn ngoài màn hình
            self.mo("about:blank", "900,700", an=False)    # kiểu đăng bài: vốn hiện
        tao = [p for m, p in KhachGia.ds if m == "Target.createTarget"]
        self.assertNotIn("left", tao[0])
        self.assertTrue(tao[0]["background"])
        self.assertNotIn("left", tao[1])
        self.assertNotIn("background", tao[1])      # cửa sổ vốn hiện giữ nguyên cách cũ (ra trước mặt)

    def test_che_do_an_mac_dinh_khong_doi(self):
        self.mo("about:blank", "900,700", an=True)
        tao = [p for m, p in KhachGia.ds if m == "Target.createTarget"][0]
        self.assertEqual((tao["left"], tao["top"]), tc.AN_CUA_SO_NEO)
        self.assertNotIn("background", tao)

    def test_doc_cong_dieu_khien_tu_tep_hoi_so(self):
        self.assertEqual(self.chung._url_dieu_khien(), "ws://127.0.0.1:12345/devtools/browser/abc")
        (self.ho_so / "DevToolsActivePort").write_text("abc\n/x\n", encoding="utf-8")
        self.assertIsNone(self.chung._url_dieu_khien())
        (self.ho_so / "DevToolsActivePort").unlink()
        self.assertIsNone(self.chung._url_dieu_khien())

    # ---- cửa sổ có phạm vi
    def test_moi_lan_mo_la_mot_cua_so_moi_va_chi_thay_cua_so_cua_minh(self):
        p1, c1 = self.chung.mo_cua_so("https://a.example/", "1280,900", an=True)
        p2, c2 = self.chung.mo_cua_so("https://b.example/", "900,760", an=False)
        tao = [(m, p) for m, p in KhachGia.ds if m == "Target.createTarget"]
        self.assertEqual(len(tao), 2)
        self.assertTrue(all(p["newWindow"] for m, p in tao))                      # không bao giờ chen tab vào cửa sổ tính năng khác
        self.assertEqual((tao[0][1]["left"], tao[0][1]["top"]), tc.AN_CUA_SO_NEO)  # cửa sổ ẩn nằm ngoài màn hình
        self.assertNotIn("left", tao[1][1])                                         # cửa sổ hiện thì để hệ điều hành đặt
        self.assertEqual((tao[0][1]["width"], tao[0][1]["height"]), (1280, 900))
        self.assertEqual([t["targetId"] for t in c1.call("Target.getTargets")["targetInfos"]], ["T1"])
        self.assertEqual([t["targetId"] for t in c2.call("Target.getTargets")["targetInfos"]], ["T2"])

    def test_khong_de_lai_cua_so_trong_about_blank_cua_so_dau_la_chinh_cua_so_tinh_nang_tu_tao(self):
        p, c = self.chung.mo_cua_so("about:blank", "900,760", an=False)
        self.assertEqual([m for m, _ in KhachGia.ds if m == "Target.createTarget"], [])      # mở trình duyệt chưa tạo cửa sổ nào
        self.assertIsNone(p.poll())                                                          # nhưng cũng chưa coi là đã đóng
        ma = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.assertEqual(len([m for m, _ in KhachGia.ds if m == "Target.createTarget"]), 1)   # đúng MỘT cửa sổ
        self.assertEqual(set(KhachGia.targets_chung), {ma})
        self.assertEqual((KhachGia.ds[-1][1]["width"], KhachGia.ds[-1][1]["height"]), (900, 760))   # cửa sổ đó nhận cỡ đã xin lúc mở

    def test_xem_cua_so_truoc_khi_tu_tao_thi_tao_cua_so_dau_giup(self):
        p, c = self.chung.mo_cua_so("about:blank")
        ds = c.call("Target.getTargets")["targetInfos"]       # kiểu _attach_page: lấy tab đầu tiên
        self.assertEqual(len(ds), 1)
        self.assertEqual(len(KhachGia.targets_chung), 1)

    def test_tinh_nang_tu_tao_them_tab_cung_thanh_cua_so_moi_cua_no(self):
        p, c, dau = self.mo()
        ma = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.assertEqual({t["targetId"] for t in c.call("Target.getTargets")["targetInfos"]}, {dau, ma})
        self.assertNotIn("width", [pr for m, pr in KhachGia.ds if m == "Target.createTarget"][-1])   # cỡ/vị trí chỉ áp cho cửa sổ đầu
        self.assertTrue([pr for m, pr in KhachGia.ds if m == "Target.createTarget"][-1]["newWindow"])

    def test_browser_close_chi_dong_cua_so_cua_minh_khong_dong_trinh_duyet(self):
        p1, c1, t1 = self.mo()
        p2, c2, t2 = self.mo()
        c1.call("Browser.close")     # KhachGia ném AssertionError nếu lệnh này tới trình duyệt thật
        self.assertEqual(set(KhachGia.targets_chung), {t2})
        self.assertEqual(p1.poll(), 0)
        self.assertIsNone(p2.poll())
        c1.close()
        with self.assertRaises(RuntimeError):
            c1.call("Page.enable")        # đã đóng thì mọi lệnh báo lỗi ngay

    def test_chan_lenh_xoa_cookie_ca_ho_so(self):
        p, c = self.chung.mo_cua_so("about:blank")
        for lenh in ("Storage.clearCookies", "Network.clearBrowserCookies"):
            with self.assertRaises(RuntimeError) as ctx:
                c.call(lenh)
            self.assertIn("bị chặn", str(ctx.exception))
        self.assertNotIn("Storage.clearCookies", [m for m, _ in KhachGia.ds])   # lệnh không bao giờ tới trình duyệt

    def test_shutdown_cua_chat_web_chay_dung_voi_cua_so_chung(self):
        p, c, _ = self.mo()
        chat_web._shutdown(p, c)     # đúng đường mà DeepSeek / đăng bài dùng để dọn
        self.assertEqual(KhachGia.targets_chung, {})
        self.assertEqual(p.poll(), 0)

    def test_kill_giong_popen_dong_cua_so_va_wait_tra_ve(self):
        p, c, _ = self.mo()
        self.assertIsNone(p.poll())
        with self.assertRaises(subprocess.TimeoutExpired):
            p.wait(timeout=0.2)
        p.kill()
        self.assertEqual(p.wait(timeout=2), 0)
        self.assertEqual(KhachGia.targets_chung, {})

    def test_nguoi_dung_dong_tay_cua_so_thi_poll_bao_da_dong(self):
        p, c, _ = self.mo()
        KhachGia.targets_chung.clear()   # cửa sổ biến mất khỏi trình duyệt
        self.assertEqual(p.poll(), 0)

    def test_dong_tu_luong_khac_dung_ket_noi_moi_khong_dung_ket_noi_dang_cho(self):
        p, c, _ = self.mo()
        so_ket_noi_truoc = len([1 for m, _ in KhachGia.ds])
        ket_noi_da_tao = []
        goc = KhachGia.__init__

        def theo_doi(self_, url=None):
            ket_noi_da_tao.append(url)
            goc(self_, url)
        with mock.patch.object(KhachGia, "__init__", theo_doi):
            t = threading.Thread(target=p.kill)
            t.start()
            t.join(5)
        self.assertEqual(len(ket_noi_da_tao), 1, "đóng cửa sổ phải đi qua MỘT kết nối mới, vì kết nối của cửa sổ có thể đang bận ở luồng khác")
        self.assertGreater(len(KhachGia.ds), so_ket_noi_truoc)

    # ---- đăng nhập thường
    def test_dang_nhap_thuong_chan_tinh_nang_khac_cho_toi_khi_dong(self):
        thuong = mock.Mock()
        thuong.poll.return_value = None
        self.chung._thuong = thuong
        with self.assertRaises(tc.LoiTrinhDuyet) as ctx:
            self.chung.mo_cua_so("about:blank")
        self.assertIn("đăng nhập", str(ctx.exception))
        thuong.poll.return_value = 0       # người dùng đã đóng cửa sổ đăng nhập
        p, c = self.chung.mo_cua_so("about:blank")
        self.assertIsNone(self.chung._thuong)
        self.assertIsNone(p.poll())

    def test_chat_web_dung_trinh_duyet_chung_khi_bat_va_doi_loi_thanh_webchat_error(self):
        p, c = chat_web._launch("about:blank", offscreen=True)
        self.assertIsInstance(p, tc._TienTrinhCuaSo)
        with mock.patch.object(tc, "mo_cua_so", side_effect=tc.LoiTrinhDuyet("hỏng thử")):
            with self.assertRaises(chat_web.WebChatError):
                chat_web._launch("about:blank")
        with mock.patch.object(tc, "mo_dang_nhap_thuong", side_effect=tc.LoiTrinhDuyet("hỏng thử")):
            with self.assertRaises(chat_web.WebChatError):
                chat_web._launch_plain("about:blank")

    def test_tat_chung_thi_chat_web_van_mo_trinh_duyet_rieng_nhu_cu(self):
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG": "0"}), \
                mock.patch.object(chat_web.trinh_duyet_bilibili, "tim_trinh_duyet", return_value=None):
            with self.assertRaises(chat_web.WebChatError) as ctx:
                chat_web._launch("about:blank")
        self.assertIn("Edge hoặc Chrome", str(ctx.exception))   # đi nhánh cũ (không tìm thấy trình duyệt), không đụng trình duyệt chung

    def test_trang_thai(self):
        self.assertEqual(self.chung.trang_thai()["enabled"], True)
        p, c, _ = self.mo()
        self.assertEqual(len(self.chung.trang_thai()["windows"]), 1)
        p.kill()
        self.assertEqual(self.chung.trang_thai()["windows"], [])

    def test_liet_ke_cua_so_chi_tra_ten_mien_va_phan_biet_cua_so_cua_tinh_nang_voi_cua_so_khac(self):
        KhachGia.targets_chung["NEO"] = {"targetId": "NEO", "type": "page", "url": "edge://newtab/"}                       # cửa sổ chính
        KhachGia.targets_chung["NGUOI"] = {"targetId": "NGUOI", "type": "page", "url": "https://tu-mo.example/bi-mat?x=1"}  # tab người dùng tự mở
        KhachGia.targets_chung["SW"] = {"targetId": "SW", "type": "service_worker", "url": "https://sw.example/"}
        self.chung.mo_cua_so("https://chat.deepseek.com/a/chat/s/ma-cuoc-tro-chuyen-rieng-tu", "900,700", an=True)
        ds = self.chung.liet_ke_cua_so()
        self.assertEqual(sorted((c["owner"], c["host"]) for c in ds),
                         [("autoreup", "chat.deepseek.com"), ("other", "edge://newtab"), ("other", "tu-mo.example")])
        self.assertNotIn("ma-cuoc-tro-chuyen", repr(ds))     # không lộ đường dẫn
        self.assertEqual(self.chung.trang_thai()["windows"], ds)

    def test_liet_ke_khi_trinh_duyet_chua_chay_la_rong(self):
        (self.ho_so / "DevToolsActivePort").unlink()
        self.assertEqual(self.chung.liet_ke_cua_so(), [])


if __name__ == "__main__":
    unittest.main()
