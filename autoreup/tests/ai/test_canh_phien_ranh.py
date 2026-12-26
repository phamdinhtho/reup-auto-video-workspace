"""Vòng canh phiên rảnh dùng chung của 7 module AI web (ai/services/canh_phien_ranh.py).

Đây là bản gộp của 7 hàm `_reap_idle` từng giống hệt nhau; test chốt hành vi cũ: đóng cửa sổ khi rảnh quá hạn, không chen vào lúc khoá
trình duyệt đang bị giữ, và mỗi module nối đúng biến của CHÍNH nó (tra lúc chạy, không chụp lúc khởi động luồng).
"""
import importlib
import threading
import time
import unittest
from unittest import mock

from backend.ai.services import canh_phien_ranh as cp


class Dung(Exception):
    """Thoát khỏi vòng lặp vô hạn trong test."""


def _khong_ngu(_giay):
    return None


class CanhPhienRanhTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(cp.time, "sleep", _khong_ngu)
        p.start()
        self.addCleanup(p.stop)

    def _chay(self, phien, han=10.0, khoa=None, dong=None, so_vong=3):
        khoa = khoa or threading.Lock()
        vong = {"n": 0}

        def lay_phien():
            vong["n"] += 1
            if vong["n"] > so_vong:
                raise Dung()
            return phien

        goi = []

        def dong_phien():
            goi.append(1)
            if dong is not None:
                dong()

        with self.assertRaises(Dung):
            cp.canh_phien_ranh(lay_phien, lambda: han, lambda: khoa, dong_phien)
        return goi, khoa

    def test_phien_ranh_qua_han_thi_dong(self):
        goi, khoa = self._chay({"used": time.time() - 1000}, han=10)
        self.assertEqual(len(goi), 3)                       # vòng nào cũng thấy quá hạn và gọi đóng
        self.assertFalse(khoa.locked())                     # đóng xong phải nhả khoá

    def test_phien_con_dung_thi_khong_dong(self):
        goi, _ = self._chay({"used": time.time()}, han=10)
        self.assertEqual(goi, [])

    def test_chua_co_phien_thi_khong_lam_gi(self):
        goi, _ = self._chay(None)
        self.assertEqual(goi, [])

    def test_khoa_dang_bi_giu_thi_khong_chen_vao(self):
        khoa = threading.Lock()
        khoa.acquire()                                      # đang dịch hay đang đăng nhập
        goi, _ = self._chay({"used": time.time() - 1000}, khoa=khoa)
        self.assertEqual(goi, [])
        self.assertTrue(khoa.locked())                      # không được nhả khoá của người khác

    def test_loi_khi_dong_van_nha_khoa(self):
        khoa = threading.Lock()

        def hong():
            raise Dung()

        with self.assertRaises(Dung):
            cp.canh_phien_ranh(lambda: {"used": 0}, lambda: 1, lambda: khoa, hong)
        self.assertFalse(khoa.locked())

    def test_han_tra_moi_lan_khong_chup_gia_tri_cu(self):
        han = {"v": 10_000.0}
        dong = []

        def lay_han():
            return han["v"]

        vong = {"n": 0}

        def lay_phien():
            vong["n"] += 1
            if vong["n"] == 2:
                han["v"] = 1.0                              # đổi ngưỡng giữa chừng
            if vong["n"] > 3:
                raise Dung()
            return {"used": time.time() - 100}

        with self.assertRaises(Dung):
            cp.canh_phien_ranh(lay_phien, lay_han, lambda: threading.Lock(), lambda: dong.append(1))
        self.assertEqual(len(dong), 2)                      # vòng 1 chưa quá hạn, vòng 2 và 3 quá hạn


MODULES = ["chat_web", "chatgpt_web", "claude_web", "gemini_web", "grok_web", "meta_web", "qwen_web"]


class BayModuleNoiDungBienCuaMinhTest(unittest.TestCase):
    def test_moi_module_dong_dung_phien_cua_chinh_no(self):
        for ten in MODULES:
            with self.subTest(module=ten):
                mod = importlib.import_module(f"backend.ai.services.{ten}")
                da_dong = []

                def dong():
                    da_dong.append(ten)
                    raise Dung()

                with mock.patch.object(cp.time, "sleep", _khong_ngu), \
                        mock.patch.object(mod, "_session", {"used": time.time() - 100000}), \
                        mock.patch.object(mod, "_close_session", dong):
                    with self.assertRaises(Dung):
                        mod._reap_idle()
                self.assertEqual(da_dong, [ten])
                self.assertFalse(mod._browser_lock.locked())

    def test_module_khong_dong_khi_phien_vua_dung(self):
        for ten in MODULES:
            with self.subTest(module=ten):
                mod = importlib.import_module(f"backend.ai.services.{ten}")
                vong = {"n": 0}

                def ngu(_giay):
                    vong["n"] += 1
                    if vong["n"] > 2:
                        raise Dung()

                dong = mock.Mock()
                with mock.patch.object(cp.time, "sleep", ngu), \
                        mock.patch.object(mod, "_session", {"used": time.time()}), \
                        mock.patch.object(mod, "_close_session", dong):
                    with self.assertRaises(Dung):
                        mod._reap_idle()
                dong.assert_not_called()


if __name__ == "__main__":
    unittest.main()
