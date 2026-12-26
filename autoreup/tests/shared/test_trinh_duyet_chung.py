"""Trình duyệt dùng chung: kiểm logic bằng DevTools GIẢ (không mở Edge). Hành vi với Edge thật đã kiểm riêng khi làm tính năng."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from backend.ai.services import chat_web
from backend.shared.trinh_duyet import trinh_duyet_chung as tc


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
            mock.patch.object(tc.dieu_khien_trinh_duyet, "_KhachDevTools", KhachGia),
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

    def test_dang_nhap_thuong_dong_trinh_duyet_thi_cua_so_dang_dung_bao_dung_ly_do(self):
        """Lỗi AI web #93 (25/11/2026): bấm "Đăng nhập lại ChatGPT" lúc Meta AI đang gắn nhãn, lượt của Meta báo câu trần "Cửa sổ trình duyệt đã đóng"
        và bị ghi vào bảng lỗi AI web như lỗi của trang. Nay báo `LoiTrinhDuyet` nói lý do; bảng lỗi bỏ qua."""
        from backend.ai.services import loi_ai_web
        p, c, _ = self.mo()
        thuong = mock.Mock()
        thuong.poll.return_value = None
        with mock.patch.object(tc, "CHO_THOAT", 0), mock.patch.object(tc.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="edge.exe"), \
                mock.patch.object(tc.subprocess, "Popen", return_value=thuong):
            self.chung.mo_dang_nhap_thuong("https://chatgpt.com/")
        with self.assertRaises(tc.LoiTrinhDuyet) as cm:
            c.call("Runtime.evaluate", {"expression": "1"})
        self.assertEqual(str(cm.exception), tc.LY_DO_DANG_NHAP)
        self.assertIn("đăng nhập", str(cm.exception))
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception), "người dùng đang đăng nhập, không phải lỗi giao diện của trang AI")
        self.assertEqual(p.poll(), 0)

    def test_lenh_dang_chay_do_luc_dong_vi_dang_nhap_cung_bao_dung_ly_do(self):
        p, c, _ = self.mo()
        c._ly_do_dong = tc.LY_DO_DANG_NHAP                      # `_dong_het_khong_khoa` gắn lý do TRƯỚC khi đóng trình duyệt
        with mock.patch.object(c._c, "call", side_effect=RuntimeError("Trình duyệt không trả lời (Runtime.evaluate)")):
            with self.assertRaises(tc.LoiTrinhDuyet) as cm:
                c.call("Runtime.evaluate", {"expression": "1"})
        self.assertEqual(str(cm.exception), tc.LY_DO_DANG_NHAP)

    def test_cua_so_dong_binh_thuong_van_bao_nhu_cu(self):
        p, c, _ = self.mo()
        c.close()
        with self.assertRaises(RuntimeError) as cm:
            c.call("Runtime.evaluate", {"expression": "1"})
        self.assertNotIsInstance(cm.exception, tc.LoiTrinhDuyet)
        self.assertEqual(str(cm.exception), "Cửa sổ trình duyệt đã đóng")
        p2, c2, _ = self.mo()
        with mock.patch.object(c2._c, "call", side_effect=OSError("mạng")):
            with self.assertRaises(OSError, msg="không có lý do đóng thì lỗi kết nối giữ nguyên như cũ"):
                c2.call("Runtime.evaluate", {"expression": "1"})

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
                mock.patch.object(chat_web.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value=None):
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


class CuaSoMotPhanTuTest(unittest.TestCase):
    """Cửa sổ hiện cho người dùng (đăng nhập, cửa sổ đầu của trình duyệt chung, cửa sổ Grok để xem) chỉ chiếm 1/4 màn hình (13/11/2026)."""

    def man_hinh(self, rong, cao):
        return mock.patch.object(tc, "kich_thuoc_man_hinh", return_value=(rong, cao))

    def test_mot_phan_tu_dien_tich_la_nua_rong_nua_cao(self):
        with self.man_hinh(1920, 1080):
            self.assertEqual(tc.cua_so_mot_phan_tu(), (960, 540))
            self.assertEqual(tc.chuoi_cua_so_mot_phan_tu(), "960,540")
        with self.man_hinh(2560, 1400):
            self.assertEqual(tc.cua_so_mot_phan_tu(), (1280, 700))

    def test_man_nho_khong_xuong_duoi_toi_thieu_va_khong_vuot_man_hinh(self):
        with self.man_hinh(1366, 728):
            self.assertEqual(tc.cua_so_mot_phan_tu(), (683, 480))      # 1/4 diện tích sẽ chỉ cao 364: nâng lên tối thiểu để trang còn dùng được
        with self.man_hinh(500, 400):
            self.assertEqual(tc.cua_so_mot_phan_tu(), (500, 400))      # màn hẹp hơn mức tối thiểu: không to hơn màn hình

    def test_khong_doc_duoc_man_hinh_thi_dung_1920x1080(self):
        hong = mock.Mock()
        hong.user32.SystemParametersInfoW.return_value = 0
        with mock.patch("ctypes.windll", hong, create=True):
            self.assertEqual(tc.kich_thuoc_man_hinh(), (1920, 1080))
        with mock.patch("ctypes.windll", mock.Mock(side_effect=OSError), create=True):
            self.assertEqual(tc.kich_thuoc_man_hinh(), (1920, 1080))

    def test_dang_nhap_thuong_cua_trinh_duyet_chung_mac_dinh_1_phan_tu_va_ton_trong_size_truyen_vao(self):
        ho_so = Path(tempfile.mkdtemp(prefix="tdc-"))
        chung = tc.TrinhDuyetChung()
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG_DIR": str(ho_so)}), self.man_hinh(1920, 1080), \
                mock.patch.object(tc.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="exe"), mock.patch.object(chung, "_dong_het_khong_khoa"), \
                mock.patch.object(tc.subprocess, "Popen") as popen:
            chung.mo_dang_nhap_thuong("https://x.example")
            self.assertIn("--window-size=960,540", popen.call_args.args[0])
            chung._thuong = None
            chung.mo_dang_nhap_thuong("https://x.example", "700,500")
            self.assertIn("--window-size=700,500", popen.call_args.args[0])

    def test_launch_plain_mac_dinh_1_phan_tu_o_nhanh_trinh_duyet_rieng(self):
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG": "0"}), self.man_hinh(1920, 1080), \
                mock.patch.object(chat_web.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="exe"), \
                mock.patch.object(chat_web.subprocess, "Popen") as popen:
            chat_web._launch_plain("https://x.example", profile=Path(tempfile.mkdtemp(prefix="tdc-")))
            self.assertIn("--window-size=960,540", popen.call_args.args[0])
            self.assertIn("--window-position=60,40", popen.call_args.args[0])
            chat_web._launch_plain("https://x.example", "700,500", profile=Path(tempfile.mkdtemp(prefix="tdc-")))
            self.assertIn("--window-size=700,500", popen.call_args.args[0])

    def test_cua_so_dau_cua_trinh_duyet_chung_o_che_do_hien_la_1_phan_tu(self):
        ho_so = Path(tempfile.mkdtemp(prefix="tdc-"))
        chung = tc.TrinhDuyetChung()
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG_DIR": str(ho_so), "TRINH_DUYET_HIEN": "1"}), self.man_hinh(1920, 1080), \
                mock.patch.object(tc.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="exe"), mock.patch.object(tc.dieu_khien_trinh_duyet, "_doc_cong_dieu_khien"), \
                mock.patch.object(tc.subprocess, "Popen") as popen:
            chung._mo()
        self.assertIn("--window-size=960,540", popen.call_args.args[0])
        with mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG_DIR": str(ho_so), "TRINH_DUYET_HIEN": "0"}), self.man_hinh(1920, 1080), \
                mock.patch.object(tc.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="exe"), mock.patch.object(tc.dieu_khien_trinh_duyet, "_doc_cong_dieu_khien"), \
                mock.patch.object(tc.subprocess, "Popen") as popen:
            chung._mo()
        self.assertIn("--window-size=800,600", popen.call_args.args[0])         # ẩn ngoài màn hình: giữ cỡ làm việc, không đổi

    def test_cua_so_grok_hien_ra_1_phan_tu_va_cat_di_thi_tra_ve_co_lam_viec(self):
        from backend.ai.services import grok_web
        cdp = mock.Mock()
        cdp.call.side_effect = lambda method, params=None, **kw: {"windowId": 7} if method == "Browser.getWindowForTarget" else {}
        with self.man_hinh(1920, 1080):
            grok_web._hien_cua_so(cdp, "sid", True)
            grok_web._hien_cua_so(cdp, "sid", False)
        gan = [c.args[1]["bounds"] for c in cdp.call.call_args_list if c.args[0] == "Browser.setWindowBounds"]
        self.assertEqual((gan[0]["left"], gan[0]["top"], gan[0]["width"], gan[0]["height"]), (60, 40, 960, 540))
        self.assertEqual((gan[1]["left"], gan[1]["top"], gan[1]["width"], gan[1]["height"]), (-32000, -32000, 1280, 900))


class ThuNhoTest(unittest.TestCase):
    """Chế độ thu nhỏ xuống taskbar (14/12/2026): kiểm đúng lệnh được gửi. Hành vi của Edge thật (khung hình, chụp ảnh, focus) đã đo riêng."""

    def setUp(self):
        self.ho_so = Path(tempfile.mkdtemp(prefix="tdc-"))
        (self.ho_so / "DevToolsActivePort").write_text("12345\n/devtools/browser/abc\n", encoding="utf-8")
        KhachGia.targets_chung = {}
        KhachGia.ds = []
        self.trang_thai_cua_so = "minimized"
        kiem = self

        class Khach(KhachGia):
            def call(self, method, params=None, session=None, timeout=30):
                kq = super().call(method, params, session, timeout)
                if method == "Browser.getWindowForTarget":
                    return {"windowId": int(params["targetId"][1:]), "bounds": {"left": 60, "windowState": kiem.trang_thai_cua_so}}
                if method == "SystemInfo.getProcessInfo":
                    return {"processInfo": [{"type": "renderer", "id": 1}, {"type": "browser", "id": 77}]}
                if method == "Target.attachToTarget":
                    return {"sessionId": "S-" + params["targetId"]}
                return kq

        self.dua = mock.Mock(return_value=1)
        for m in (mock.patch.dict(os.environ, {"TRINH_DUYET_CHUNG": "1", "TRINH_DUYET_HIEN": "", "TRINH_DUYET_THU_NHO": "", "WEBCHAT_SHOW": "0",
                                               "TRINH_DUYET_CHUNG_DIR": str(self.ho_so)}),
                  mock.patch.object(tc, "THU_MUC_DU_LIEU", self.ho_so), mock.patch.object(tc.dieu_khien_trinh_duyet, "_KhachDevTools", Khach),
                  mock.patch.object(tc.cua_so_windows, "dua_ve_man_hinh", self.dua)):
            m.start()
            self.addCleanup(m.stop)
        self.tep = self.ho_so / "trinh_duyet.json"
        self.luu(thu_nho=True)
        self.chung = tc.TrinhDuyetChung()

    def luu(self, **them):
        self.tep.write_text(json.dumps({"chung": True, "hien": True, **them}), encoding="utf-8")

    def lenh(self, ten):
        return [p for m, p in KhachGia.ds if m == ten]

    def test_cau_hinh_bang_file_va_moi_truong(self):
        self.assertTrue(tc.thu_nho())
        self.luu()
        self.assertFalse(tc.thu_nho())                      # chưa bật công tắc thì như cũ
        with mock.patch.dict(os.environ, {"TRINH_DUYET_THU_NHO": "1"}):
            self.assertTrue(tc.thu_nho())
        self.luu(thu_nho=True)
        with mock.patch.dict(os.environ, {"WEBCHAT_SHOW": "1"}):
            self.assertFalse(tc.thu_nho())                  # gỡ lỗi: phải nhìn thấy cửa sổ

    def test_moi_cua_so_ke_ca_dang_bai_mo_thu_nho_o_nen_giu_nguyen_co(self):
        for an in (True, False):
            _, c = self.chung.mo_cua_so("about:blank", "1280,900", an)
            c.call("Target.createTarget", {"url": "about:blank"})
            c.call("Target.createTarget", {"url": "about:blank", "newWindow": True})      # `_CuaSo.tab_moi`, tab ảnh của Gemini
        tao = self.lenh("Target.createTarget")
        self.assertEqual(len(tao), 4)
        for p in tao:
            self.assertEqual((p["windowState"], p["background"], p["newWindow"]), ("minimized", True, True))
        self.assertEqual((tao[0]["width"], tao[0]["height"]), (1280, 900))                # khung hẹp làm YouTube Studio đổi layout
        self.assertEqual(self.dua.call_args.args, (77,))

    def test_trinh_duyet_khong_nhan_tham_so_thu_nho_thi_thu_nho_bang_lenh_rieng(self):
        self.trang_thai_cua_so = "normal"
        _, c = self.chung.mo_cua_so("about:blank")
        c.call("Target.createTarget", {"url": "about:blank"})
        self.assertEqual(self.lenh("Browser.setWindowBounds"), [{"windowId": 1, "bounds": {"windowState": "minimized"}}])

    def test_loi_khi_cat_cua_so_khong_lam_hong_tinh_nang(self):
        self.dua.side_effect = OSError("win32")
        _, c = self.chung.mo_cua_so("about:blank")
        with self.assertLogs("autoreup.trinh_duyet", "WARNING"):
            self.assertEqual(c.call("Target.createTarget", {"url": "about:blank"}), {"targetId": "T1"})

    def test_gan_vao_tab_thi_giu_trang_thuc_o_moi_che_do(self):
        for thu_nho in (True, False):                       # cả khi tắt: người dùng có thể tự bấm thu nhỏ, hoặc bật công tắc lúc việc đang chạy
            KhachGia.ds = []
            self.luu(thu_nho=thu_nho)
            _, c = self.chung.mo_cua_so("about:blank")
            ma = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.assertEqual(c.call("Target.attachToTarget", {"targetId": ma, "flatten": True}), {"sessionId": "S-" + ma})
            self.assertEqual(self.lenh("Emulation.setFocusEmulationEnabled"), [{"enabled": True}])
            self.assertGreater(self.lenh("Page.startScreencast")[0]["everyNthFrame"], 10000)

    def test_mo_trinh_duyet_khong_giu_focus_va_co_cua_so_chinh_o_taskbar(self):
        def mo():
            KhachGia.ds = []
            with mock.patch.object(tc.dieu_khien_trinh_duyet, "tim_trinh_duyet", return_value="exe"), \
                    mock.patch.object(tc.dieu_khien_trinh_duyet, "_doc_cong_dieu_khien"), mock.patch.object(tc.subprocess, "Popen") as popen, \
                    mock.patch.object(self.chung, "_xoa_tep_cong"):
                self.chung._mo()
            return popen.call_args.args[0]
        co = mo()
        self.assertIn("--no-startup-window", co)
        self.assertFalse([x for x in co if x.startswith("--window-position") or x == "about:blank"])
        self.assertEqual([(p["url"], p["windowState"]) for p in self.lenh("Target.createTarget")], [("chrome://newtab/", "minimized")])
        self.assertFalse(self.lenh("Target.closeTarget"))
        self.luu()
        self.assertNotIn("--no-startup-window", mo())
        self.assertFalse(self.lenh("Target.createTarget"))

    def test_bat_tat_cong_tac_giu_cau_hinh_khac_va_ap_cho_cua_so_dang_mo(self):
        self.luu(khac=5)
        KhachGia.targets_chung = {"T1": {"targetId": "T1", "type": "page"}, "T2": {"targetId": "T2", "type": "service_worker"}}
        self.trang_thai_cua_so = "normal"
        self.chung.dat_thu_nho(True)
        self.assertEqual(json.loads(self.tep.read_text(encoding="utf-8")), {"chung": True, "hien": True, "khac": 5, "thu_nho": True})
        self.assertEqual(self.lenh("Browser.setWindowBounds"), [{"windowId": 1, "bounds": {"windowState": "minimized"}}])
        self.trang_thai_cua_so, KhachGia.ds = "minimized", []
        self.chung.dat_thu_nho(False)
        self.assertIs(json.loads(self.tep.read_text(encoding="utf-8"))["thu_nho"], False)
        self.assertEqual(self.lenh("Browser.setWindowBounds"), [{"windowId": 1, "bounds": {"windowState": "normal"}}])

    def test_tat_khi_trinh_duyet_von_chay_an_thi_khong_bat_cua_so_len(self):
        self.tep.write_text(json.dumps({"chung": True, "thu_nho": True}), encoding="utf-8")
        KhachGia.targets_chung = {"T1": {"targetId": "T1", "type": "page"}}
        self.chung.dat_thu_nho(False)
        self.assertFalse(self.lenh("Browser.setWindowBounds"))

    def test_khong_luu_khi_moi_truong_da_dinh_hoac_file_hong(self):
        with mock.patch.dict(os.environ, {"TRINH_DUYET_THU_NHO": "0"}):
            self.assertTrue(self.chung.trang_thai()["minimized_locked"])
            with self.assertRaises(tc.LoiTrinhDuyet):
                self.chung.dat_thu_nho(True)
        self.tep.write_text("{hong", encoding="utf-8")
        with self.assertRaises(tc.LoiTrinhDuyet):
            self.chung.dat_thu_nho(True)
        self.assertEqual(self.tep.read_text(encoding="utf-8"), "{hong")

    def test_route_bat_tat_tra_trang_thai_moi_va_loi_thanh_409(self):
        from fastapi import HTTPException
        from backend.he_thong.models.yeu_cau import YeuCauTrinhDuyet
        from backend.he_thong.routes import trinh_duyet as route
        with mock.patch.object(route.dich_vu_trinh_duyet, "dat_thu_nho", self.chung.dat_thu_nho):
            self.assertFalse(asyncio.run(route.cai_dat_trinh_duyet(YeuCauTrinhDuyet(minimized=False)))["minimized"])
            self.assertTrue(asyncio.run(route.cai_dat_trinh_duyet(YeuCauTrinhDuyet(minimized=True)))["minimized"])
            with mock.patch.dict(os.environ, {"TRINH_DUYET_THU_NHO": "1"}), self.assertRaises(HTTPException) as loi:
                asyncio.run(route.cai_dat_trinh_duyet(YeuCauTrinhDuyet(minimized=False)))
        self.assertEqual(loi.exception.status_code, 409)

    def test_grok_khong_dua_cua_so_len_man_hinh(self):
        from backend.ai.services import grok_web
        cdp = mock.Mock()
        grok_web._hien_cua_so(cdp, "sid", True)
        grok_web._hien_cua_so(cdp, "sid", False)
        cdp.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
