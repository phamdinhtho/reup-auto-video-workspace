"""Số liệu trang Tổng quan dạng quản trị (he_thong/services/quan_tri.py, GET /api/quan-tri): trạng thái từng AI, hiệu quả từng công đoạn,
sản lượng, và một nhóm hỏng không làm hỏng cả trang. Dữ liệu giả, không mở trình duyệt, không đụng Kho thật."""

import time
import unittest
from unittest import mock

from backend.he_thong.services import quan_tri as qt


def _iso(giay_truoc: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - giay_truoc))


NGAY = 86400


class AiMotTest(unittest.TestCase):
    def mot(self, st=None, bat=True, loi_moi=0, nghi=0):
        return qt._ai_mot("x", "X", {"logged_in_at": "2026-11-01", **(st or {})}, ["Việc"], bat, loi_moi, nghi)

    def test_thu_tu_trang_thai(self):
        self.assertEqual(self.mot(bat=False)["trang_thai"], "tat")
        self.assertEqual(qt._ai_mot("x", "X", {}, ["Việc"], True, 0)["trang_thai"], "loi")            # đang dùng mà chưa đăng nhập
        n = self.mot(nghi=600)
        self.assertEqual(n["trang_thai"], "nghi")
        self.assertIn("10 phút", n["ly_do"])
        l = self.mot(st={"last": {"ok": False, "message": "Không thấy ô chat", "at": time.time() - 60}})
        self.assertEqual(l["trang_thai"], "loi")
        self.assertIn("Không thấy ô chat", l["ly_do"])
        cu = self.mot(st={"last": {"ok": False, "message": "cũ", "at": time.time() - 3 * NGAY}})   # lỗi đã lâu: không tính là đang lỗi
        self.assertEqual(cu["trang_thai"], "san_sang")
        self.assertEqual(self.mot(loi_moi=2)["trang_thai"], "canh_bao")
        self.assertEqual(self.mot()["trang_thai"], "san_sang")

    def test_grok_dang_nhap_bang_cookie_cung_tinh(self):
        self.assertTrue(qt._ai_mot("grok", "Grok", {"cookies_at": "2026-11-02"}, ["Nghe"], True, 0)["dang_nhap"])


class CongDoanTest(unittest.TestCase):
    def items(self):
        return [
            {"id": "a", "title": "A", "stages": {
                "download": {"status": "success", "at": _iso(3600), "seconds": 40},
                "transcript": {"status": "success", "at": _iso(3600), "work": 600, "seconds": 900},
                "translate": {"status": "failed", "at": _iso(1800), "error": "AI dịch lỗi"},
                "voice": {"status": "running", "at": _iso(60)},                                        # đang chạy: không tính
            }},
            {"id": "b", "title": "B", "stages": {
                "download": {"status": "success", "at": _iso(7200), "seconds": 60},
                "transcript": {"status": "success", "at": _iso(10 * NGAY), "work": 9999},              # ngoài 7 ngày
                "translate": {"status": "success", "at": _iso(7200), "work": 120},
                "khong_co": {"status": "success", "at": _iso(60), "work": 5},                          # mã lạ: bỏ qua
            }},
        ]

    def test_dem_lan_loi_thoi_gian_va_danh_dau(self):
        d = qt.cong_doan(7, items=self.items())
        g = {c["ma"]: c for c in d["cong_doan"]}
        self.assertEqual(set(g), {"download", "transcript", "translate"})
        self.assertEqual((g["download"]["lan"], g["download"]["loi"], g["download"]["tb"], g["download"]["tong"]), (2, 0, 50.0, 100.0))
        self.assertEqual((g["transcript"]["lan"], g["transcript"]["tong"]), (1, 600.0))                # dùng `work`, không dùng `seconds`
        self.assertEqual((g["translate"]["lan"], g["translate"]["loi"], g["translate"]["ti_le_loi"]), (2, 1, 0.5))
        self.assertEqual(g["translate"]["loi_gan"]["loi"], "AI dịch lỗi")
        self.assertTrue(g["transcript"]["cham_nhat"])
        self.assertTrue(g["translate"]["hay_loi_nhat"])
        self.assertEqual(d["tong_giay"], 820.0)
        self.assertAlmostEqual(sum(c["ty_trong"] for c in d["cong_doan"]), 1.0, places=2)
        self.assertEqual(len(qt.cong_doan(30, items=self.items())["cong_doan"]), 3)
        self.assertEqual(qt.cong_doan(30, items=self.items())["cong_doan"][1]["lan"], 2)                # 30 ngày: có cả bản ghi 10 ngày trước


class SanLuongTest(unittest.TestCase):
    def test_dem_dau_ra_cua_chuoi(self):
        items = [
            {"id": "a", "added_at": _iso(NGAY), "flow": {"status": "done", "at": _iso(3600)},
             "stages": {"download": {"status": "success", "seconds": 60}, "voice": {"status": "success", "work": 240}}},
            {"id": "b", "added_at": _iso(2 * NGAY), "flow": {"status": "error", "at": _iso(3600)}},
            {"id": "c", "added_at": _iso(20 * NGAY)},
            {"id": "p", "product": {"source_id": "a"}, "added_at": _iso(3600), "completed": True, "completed_at": _iso(600)},
            {"id": "q", "product": {"source_id": "x"}, "added_at": _iso(3600)},
        ]
        self.assertEqual(qt.san_luong(7, items=items),
                         {"so_ngay": 7, "lay_ve": 2, "xu_ly_xong": 1, "loi": 1, "thanh_pham": 2, "da_dang": 1, "giay_moi_video": 300.0})


class TongHopTest(unittest.TestCase):
    def test_mot_nhom_hong_khong_lam_hong_ca_trang(self):
        with mock.patch.object(qt, "ai", side_effect=RuntimeError("đọc cấu hình hỏng")), \
                mock.patch.object(qt, "he_thong", return_value=[{"ma": "o_dia"}]), \
                mock.patch.object(qt, "cong_doan", return_value={"cong_doan": []}), mock.patch.object(qt, "san_luong", return_value={}):
            d = qt.tong_hop(500)
        self.assertEqual(d["so_ngay"], 90)
        self.assertEqual(d["ai"], [])
        self.assertIn("đọc cấu hình hỏng", d["loi"]["ai"])
        self.assertEqual(d["he_thong"], [{"ma": "o_dia"}])

    def test_chay_that_tren_du_lieu_rong(self):
        """Gọi thật mọi module (cấu hình AI, cookie, nơi đăng, cơ sở dữ liệu...) trên DATA_DIR tạm của bộ test: không nhóm nào được lỗi."""
        d = qt.tong_hop(7)
        self.assertEqual(d["loi"], {})
        self.assertEqual([a["ma"] for a in d["ai"]], ["claude_code", "chatgpt", "deepseek", "meta", "grok", "qwen", "gemini", "claude", "api"])
        self.assertTrue(all(a["trang_thai"] in ("tat", "loi", "nghi", "canh_bao", "san_sang") for a in d["ai"]))
        self.assertIn("o_dia", [m["ma"] for m in d["he_thong"]])
        self.assertEqual(d["san_luong"]["lay_ve"], 0)

    def test_ten_ban_sao_luu(self):
        self.assertIsNotNone(qt._thoi_diem_sao_luu("autoreup-20261120.db"))
        self.assertIsNotNone(qt._thoi_diem_sao_luu("autoreup-20261120-083000.db"))
        self.assertIsNone(qt._thoi_diem_sao_luu("la.db"))


class DungLuongTacVuTest(unittest.TestCase):
    """27/11/2026: khối Hệ thống chỉ có dung lượng Kho nên 151 GB kết quả tác vụ bị giữ mãi không ai thấy. Dòng mới đọc số đo của luồng dọn định kỳ."""
    GB = 1024 ** 3

    def dong(self, dl, ld=None, kho_gb=30, trong_gb=20):
        from backend.shared.tac_vu import co_so_tac_vu
        with mock.patch.object(co_so_tac_vu, "dung_luong_da_do", return_value=dl), mock.patch.object(co_so_tac_vu, "lan_don_gan_nhat", return_value=ld or {}):
            return qt._dung_luong_tac_vu(kho_gb * self.GB, trong_gb * self.GB)

    def test_chua_do(self):
        self.assertIn("Chưa đo", self.dong({})["chi_tiet"])

    def test_binh_thuong_kem_lan_don(self):
        luc = time.mktime((2026, 11, 27, 17, 56, 0, 0, 0, -1))
        d = self.dong({"tac_vu": 12 * self.GB, "tai_len": self.GB // 2, "so_tac_vu": 40}, {"luc": luc, "tac_vu": 139, "tep": 74, "byte": 83 * self.GB})
        self.assertEqual(d["trang_thai"], "ok")
        self.assertEqual(d["chi_tiet"], "Kết quả tác vụ 12.0 GB (40 tác vụ) · file tải lên 0.5 GB · lần dọn 17:56 xoá 213 mục, 83.0 GB")

    def test_nhieu_bat_thuong_thi_canh_bao(self):
        d = self.dong({"tac_vu": 151 * self.GB, "tai_len": 0, "so_tac_vu": 233})
        self.assertEqual(d["trang_thai"], "canh_bao")
        self.assertIn("chiếm nhiều chỗ trong lúc ổ sắp đầy", d["chi_tiet"])
        self.assertEqual(self.dong({"tac_vu": 50 * self.GB, "tai_len": 0}, kho_gb=60)["trang_thai"], "ok", "không lớn hơn Kho thì không cảnh báo")
        self.assertEqual(self.dong({"tac_vu": 66 * self.GB, "tai_len": 0}, trong_gb=91)["trang_thai"], "ok", "ổ còn nhiều chỗ: tác vụ giữ 7 ngày là bình thường")


if __name__ == "__main__":
    unittest.main()
