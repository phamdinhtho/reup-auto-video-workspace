"""Kiểm đăng nhập AI web trước giờ chạy đêm (ai/services/kiem_phien_ai.py) và dòng "Cần chú ý" của nó. Mọi AI là module GIẢ: không mở trình duyệt."""

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import kiem_phien_ai as kp
from backend.he_thong.services import chu_y, lich_tang


class AiGia:
    """Module AI web giả: công tắc, đăng nhập, kết quả check(), trạng thái."""

    def __init__(self, bat=True, dang_nhap=True, loi=None, het_luot=False, treo=False):
        self.bat, self.dang_nhap_, self.loi, self.het_luot, self.treo = bat, dang_nhap, loi, het_luot, treo
        self._browser_lock = threading.Lock()
        self.so_lan_check = 0
        self.last: dict = {}
        self.logged_in_at = "2026-11-20T10:00:00"

    # công tắc của từng loại AI
    def enabled(self):
        return self.bat

    def van_ban_enabled(self):
        return self.bat

    def da_dang_nhap(self):
        return self.dang_nhap_

    def dang_het_luot(self):
        return self.het_luot

    def check(self):
        self.so_lan_check += 1
        if self.treo:
            time.sleep(1.0)
        if self.loi:
            raise RuntimeError(self.loi)
        return {"ok": True}

    def status(self):
        return {"last": self.last, "logged_in_at": self.logged_in_at}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(kp, "KET_QUA_FILE", Path(self.tmp.name) / "kiem_phien_ai.json")
        p.start()
        self.addCleanup(p.stop)
        # mặc định: mọi AI giả TẮT / chưa đăng nhập, từng test bật cái mình cần
        self.ai = {ma: AiGia(bat=False, dang_nhap=False) for ma, *_ in kp._AI}
        theo_mo_dun = {ai[2]: self.ai[ai[0]] for ai in kp._AI}
        p2 = mock.patch.object(kp, "_mo_dun", side_effect=lambda ten: theo_mo_dun[ten])
        p2.start()
        self.addCleanup(p2.stop)

    def dung(self, ma, **kw):
        a = self.ai[ma]
        a.bat, a.dang_nhap_ = True, True
        for k, v in kw.items():
            setattr(a, k, v)
        return a


class ChayTest(Base):
    def test_khong_co_ai_nao_dang_dung(self):
        self.assertEqual(kp.chay()["trang_thai"], "khong_co_ai")
        self.assertTrue(all(a.so_lan_check == 0 for a in self.ai.values()))

    def test_chi_kiem_ai_dang_dung_va_ghi_ket_qua(self):
        self.dung("gemini", loi="Chưa đăng nhập Gemini: hãy bấm Đăng nhập lại.")
        self.dung("meta")
        kq = kp.chay()
        self.assertEqual(kq["trang_thai"], "mat_phien")
        self.assertEqual([x["ten"] for x in kq["ai_loi"]], ["Gemini"])
        self.assertEqual(kq["ai_dat"], ["Meta AI"])
        self.assertIn("Không qua: Gemini", kq["ghi_chu"])
        self.assertEqual(self.ai["chatgpt"].so_lan_check, 0)          # tắt thì không mở trang
        luu = kp.ket_qua_da_luu()
        self.assertEqual(luu["gemini"]["kq"], kp.LOI)
        self.assertEqual(luu["meta"]["kq"], kp.OK)
        self.assertEqual(luu["gemini"]["href"], "ai.html?tab=web")
        # kết quả của lần chạy không được có khoá mà giao diện hiểu theo loại việc khác ("ok"/"failed", "luu", "xep", "don")
        for khoa in ("ok", "failed", "luu", "xep", "don"):
            self.assertNotIn(khoa, kq)

    def test_meta_grok_qwen_theo_da_dang_nhap(self):
        self.ai["meta"].dang_nhap_ = True                              # không có công tắc chung: đã đăng nhập = đang dùng
        self.assertEqual([ma for ma, *_ in kp.cac_ai_dang_dung()], ["meta"])

    def test_ai_dang_ban_khong_cho_va_giu_ket_qua_cu(self):
        a = self.dung("gemini", loi="Chưa đăng nhập Gemini")
        kp.chay()
        a.loi = None
        a._browser_lock.acquire()                                      # một bước đang dùng Gemini
        try:
            kq = kp.chay()
        finally:
            a._browser_lock.release()
        self.assertEqual(a.so_lan_check, 1)                            # không gọi check() lần hai
        self.assertEqual(kq["trang_thai"], "xong")
        self.assertIn("Gemini", kq["ai_bo_qua"][0])
        self.assertEqual(kp.ket_qua_da_luu()["gemini"]["kq"], kp.LOI)  # không ghi đè bằng "bận"

    def test_loi_dang_ban_cua_check_tinh_la_ban(self):
        self.dung("webchat", loi="DeepSeek đang bận với lượt khác, hãy thử lại sau.")
        kq = kp.chay()
        self.assertEqual(kq["ai_loi"], [])
        self.assertNotIn("webchat", kp.ket_qua_da_luu())

    def test_dang_nghi_het_luot_thi_khong_kiem(self):
        a = self.dung("grok", het_luot=True)
        kq = kp.chay()
        self.assertEqual(a.so_lan_check, 0)
        self.assertIn("hết lượt", kq["ai_bo_qua"][0])

    def test_check_treo_tinh_la_loi_va_sang_ai_ke(self):
        self.dung("gemini", treo=True)
        b = self.dung("meta")
        with mock.patch.object(kp, "CHO_TOI_DA", 0.1):
            kq = kp.chay()
        self.assertIn("không phản hồi", kq["ai_loi"][0]["loi"])
        self.assertEqual(b.so_lan_check, 1)


class DangMatPhienTest(Base):
    def test_loi_hien_toi_khi_dang_nhap_lai_hoac_dung_duoc(self):
        a = self.dung("gemini", loi="Chưa đăng nhập Gemini")
        kp.chay()
        ds = kp.dang_mat_phien()
        self.assertEqual([(x["ma"], x["ten"]) for x in ds], [("gemini", "Gemini")])
        a.last = {"ok": True, "at": time.time() + 5}                  # một lần dùng thành công SAU lần kiểm
        self.assertEqual(kp.dang_mat_phien(), [])
        a.last = {"ok": False, "at": time.time() + 5}
        a.logged_in_at = time.time() + 5                               # đăng nhập lại sau lần kiểm
        self.assertEqual(kp.dang_mat_phien(), [])

    def test_ai_da_tat_hoac_ket_qua_qua_cu_thi_khong_hien(self):
        a = self.dung("gemini", loi="Chưa đăng nhập Gemini")
        kp.chay()
        self.assertEqual(len(kp.dang_mat_phien(time.time() + kp.HIEU_LUC + 10)), 0)
        a.bat = False
        self.assertEqual(kp.dang_mat_phien(), [])

    def test_lan_kiem_sau_qua_thi_het(self):
        a = self.dung("gemini", loi="Chưa đăng nhập Gemini")
        kp.chay()
        a.loi = None
        kp.chay()
        self.assertEqual(kp.dang_mat_phien(), [])


class BoClaudeNoiDungTest(Base):
    """Người dùng 29/11/2026: "bỏ kiểm tra claude nội dung" (Cần chú ý báo Claude tab Nội dung cần đăng nhập lại vì Cloudflare)."""

    def test_khong_kiem_claude_web_va_ket_qua_cu_khong_con_hien(self):
        self.assertNotIn("claude_web", [a[0] for a in kp._AI])
        cu = time.time() - 600                                        # kết quả lỗi đã lưu từ lần kiểm trước khi bỏ
        kp.ghi_json(kp.KET_QUA_FILE, {"version": 1, "luc": cu, "ai": {"claude_web": {"ten": "Claude (tab Nội dung)", "kq": kp.LOI, "loi": "Cloudflare",
                                                                                       "luc": cu, "href": "noi-dung.html"}}}, kp.NOI_DUNG)
        self.assertEqual(kp.dang_mat_phien(), [])


class ChatGptChiKhiLamViecChuTest(Base):
    """09/12/2026 (người dùng: "fix lỗi xác minh bạn là con người (Cloudflare)"): ChatGPT chỉ là dự phòng tab Nội dung thì không kiểm mỗi tối."""

    def test_chi_bat_du_phong_noi_dung_thi_khong_kiem(self):
        a = self.dung("chatgpt", loi="chatgpt.com đang đòi xác minh \"bạn là con người\" (Cloudflare).")
        a.van_ban_enabled = lambda: False                              # công tắc việc chữ của video tắt, chỉ còn `enabled` (tab Nội dung)
        self.assertEqual(kp.chay()["trang_thai"], "khong_co_ai")
        self.assertEqual(a.so_lan_check, 0)

    def test_bat_viec_chu_cua_video_thi_van_kiem(self):
        a = self.dung("chatgpt")
        a.enabled = lambda: False
        kp.chay()
        self.assertEqual(a.so_lan_check, 1)


class ChuYTest(unittest.TestCase):
    def test_cloudflare_neu_dung_cach_tick_xac_minh(self):
        bay_gio = time.time()
        ds = [{"ma": "grok", "ten": "Grok", "loi": "grok.com đang đòi xác minh \"bạn là con người\" (Cloudflare). Cách xử lý: ...", "luc": bay_gio - 60,
               "href": "ai.html?tab=web"}]
        m = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, bay_gio, phien_ai=ds)[0]
        self.assertEqual(m["title"], "Grok đòi xác minh «bạn là con người» (Cloudflare)")
        self.assertIn("«Đăng nhập lại» ở thẻ Grok", m["detail"])
        self.assertIn("tick ô xác minh", m["detail"])
        self.assertEqual((m["key"], m["level"], m["href"]), ("ai-phien:grok", chu_y.LOI, "ai.html?tab=web"))

    def test_moi_ai_mot_dong_loi_kem_trang_ai(self):
        bay_gio = time.time()
        ds = [{"ma": "gemini", "ten": "Gemini", "loi": "Chưa đăng nhập Gemini: hãy bấm Đăng nhập lại.", "luc": bay_gio - 60, "href": "ai.html"},
              {"ma": "claude_web", "ten": "Claude (tab Nội dung)", "loi": "Trang không phản hồi sau 180 giây.", "luc": bay_gio - 60, "href": "noi-dung.html"}]
        ra = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, bay_gio, phien_ai=ds)
        self.assertEqual([m["key"] for m in ra], ["ai-phien:gemini", "ai-phien:claude_web"])
        self.assertTrue(all(m["level"] == chu_y.LOI for m in ra))
        self.assertEqual(ra[0]["title"], "Gemini cần đăng nhập lại")
        self.assertEqual(ra[1]["title"], "Claude (tab Nội dung) không mở được trang chat")
        self.assertEqual((ra[0]["href"], ra[1]["href"]), ("ai.html", "noi-dung.html"))
        self.assertIn("Chưa đăng nhập Gemini", ra[0]["detail"])

    def test_khong_truyen_thi_nhu_cu(self):
        self.assertEqual(chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, 1000.0), [])


class DangKyViecTest(unittest.TestCase):
    def test_loai_viec_co_o_tang_xu_ly(self):
        from backend.tang.services import tang_xu_ly
        tang_xu_ly.dang_ky_viec()
        loai = {x["loai"]: x for x in lich_tang.cac_loai("xu_ly")}
        self.assertIn("kiem_phien_ai", loai)
        self.assertEqual(loai["kiem_phien_ai"]["tham_so_mau"], {})


if __name__ == "__main__":
    unittest.main()
