"""Cần chú ý (28/11/2026): Claude sắp hết / đang nghỉ vì hạn mức gói (`claude_code.canh_bao_han_muc`) và quy trình sắp hết / đã hết video để xử lý
(`dieu_phoi.doi_video`). Cảnh báo "quy trình có hai lịch cùng bật" đã gỡ 29/11/2026: lịch riêng của quy trình không còn chạy, chỉ còn việc lịch tầng Xử lý."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import claude_code
from backend.he_thong.services import chu_y
from backend.tang.services import dieu_phoi


class HanMucClaudeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(claude_code, "CONFIG_FILE", Path(self.tmp.name) / "claude_code.json")
        p.start()
        self.addCleanup(p.stop)
        self.now = time.time()

    def dat(self, **kw):
        claude_code._update_config(enabled=True, **kw)

    def cua_so(self, **ds):
        return {"han_muc": {"luc": self.now, "cua_so": {ma: {"ti_le": tl, "reset": self.now + 3600, "status": "allowed"} for ma, tl in ds.items()}}}

    def test_tat_hoac_duoi_muc_thi_khong_bao(self):
        claude_code._update_config(enabled=False, **self.cua_so(seven_day=0.95))
        self.assertIsNone(claude_code.canh_bao_han_muc(self.now))
        self.dat(**self.cua_so(seven_day=0.5, five_hour=0.99))         # cửa sổ 5 giờ đặt lại nhanh: không báo
        self.assertIsNone(claude_code.canh_bao_han_muc(self.now))

    def test_tuan_gan_nguong_thi_bao(self):
        self.dat(**self.cua_so(seven_day=0.82, seven_day_opus=0.86))
        x = claude_code.canh_bao_han_muc(self.now)
        self.assertEqual((x["kieu"], x["cua_so"], round(x["ti_le"], 2), x["nguong"]), ("gan_het", "tuần (Opus)", 0.86, 0.9))
        self.assertIsNone(claude_code.canh_bao_han_muc(self.now + 7200))    # đã qua giờ đặt lại: số đo cũ không còn đúng

    def test_muc_bao_theo_nguong_nguoi_dung(self):
        self.dat(nguong=0.7, **self.cua_so(seven_day=0.62))
        self.assertEqual(claude_code.canh_bao_han_muc(self.now)["kieu"], "gan_het")

    def test_dang_nghi(self):
        self.dat(nghi_den=self.now + 600, nghi_ly_do="hạn mức tuần đã dùng 91% (ngưỡng tự nghỉ 90%)", **self.cua_so(seven_day=0.91))
        x = claude_code.canh_bao_han_muc(self.now)
        self.assertEqual(x["kieu"], "nghi")
        self.assertIn("91%", x["ly_do"])

    def test_dong_can_chu_y(self):
        gan = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, self.now,
                              han_muc_claude={"kieu": "gan_het", "cua_so": "tuần", "ti_le": 0.83, "reset": self.now + 3600, "nguong": 0.9})
        self.assertEqual((gan[0]["key"], gan[0]["level"], gan[0]["title"]), ("claude-han-muc:tuan", chu_y.CANH_BAO, "Claude đã dùng 83% hạn mức tuần"))
        nghi = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, self.now, han_muc_claude={"kieu": "nghi", "ly_do": "x", "den": self.now + 600})
        self.assertEqual(nghi[0]["key"], "claude-han-muc:nghi")
        self.assertTrue(nghi[0]["title"].startswith("Claude đang nghỉ tới "))


class DoiVideoTest(unittest.TestCase):
    """Quy trình sắp hết / đã hết video (28/11/2026, "Trẻ em" hết video mà chỉ Dây chuyền ghi ở khâu Lấy video)."""

    KENH = {"id": "pa", "platform": "Bilibili", "name": "Kênh A"}

    def q(self, con, lay_luu=0, lich_bat=True, tu_bo_sung=True, het=False, sources=("Bilibili/Kênh A",)):
        w = {"id": "w1", "name": "Trẻ em", "sources": list(sources), "crawl": {"profiles": []}, "limit": 1,
             "schedule": {"enabled": False, "mode": "daily", "at": "03:00"},
             "stats": {"pending": con, "failed": 0}, "history": [], "run": None}
        kq = {"luu": lay_luu, **({"bo_sung": {"het": True, "luu": 0}} if het else {})}
        lay = {"id": "c1", "ten": "Lấy video: Trẻ em", "loai": "crawl_mot_kenh", "bat": True, "che_do": "khoang", "moi_gio": 6, "luc": "08:00",
               "tham_so": {"profile_id": "pa", "tu_bo_sung": tu_bo_sung}, "lan_toi": 2_000_000_100,
               "lan_cuoi": {"trang_thai": "xong", "bat_dau": 1_900_000_000, "ket_qua": json.dumps(kq), "loi": ""}}
        with mock.patch.object(dieu_phoi, "_phan_loai_thanh_pham", return_value={"loi_dang": [], "dang_dang": [], "cho_dang": [], "chua_du": []}):
            xu_ly = [{"id": "x1", "ten": "Xử lý: Trẻ em", "loai": "chay_quy_trinh", "bat": lich_bat, "che_do": "hang_ngay", "moi_gio": 6, "luc": "03:00",
                      "tham_so": {"workflow_id": "w1"}, "lan_toi": 2_000_000_000 if lich_bat else None, "lan_cuoi": None}]
            return dieu_phoi.danh_gia_quy_trinh(w, None, [self.KENH], [], {"luu_tru": [lay], "xu_ly": xu_ly, "studio": []})

    def test_het_video_va_kenh_da_quet_het(self):
        x = dieu_phoi.doi_video(self.q(0, het=True))
        self.assertEqual((x["id"], x["con"]), ("w1", 0))
        self.assertIn("đã quét hết kênh", x["ly_do"])
        muc = chu_y.gom_chu_y([], {}, [], None, doi_video=[x])
        self.assertEqual([(m["key"], m["level"]) for m in muc], [("het-video:w1", chu_y.CANH_BAO)])
        self.assertEqual(muc[0]["title"], "Quy trình «Trẻ em» đã hết video để xử lý")
        self.assertIn("Khâu Lấy video: Kênh không còn video mới hay cũ", muc[0]["detail"])
        self.assertEqual((muc[0]["href"], muc[0]["action"]), ("schedule.html?wf=Tr%E1%BA%BB%20em", "Mở quy trình"))

    def test_kenh_chua_luu_va_sap_het(self):
        x = dieu_phoi.doi_video(self.q(0, sources=("Bilibili/Chưa lưu",)))
        self.assertIn("chưa có trong Kênh đã lưu", x["ly_do"])
        self.assertEqual(chu_y._doi_video([x])[0]["action"], "Mở Kênh đã lưu")
        sap = {**x, "con": 1, "moi_ngay": 3.0}
        self.assertIn("sắp hết video: còn 1 video, chưa tới một ngày xử lý (~3 video/ngày)", chu_y._doi_video([sap])[0]["title"])

    def test_khong_bao_khi_con_du_hoac_lay_video_van_tot_hoac_khong_tu_chay(self):
        self.assertIsNone(dieu_phoi.doi_video(self.q(3)), "còn 3 video, nhịp 1 video/ngày: đủ hơn một ngày")
        self.assertIsNone(dieu_phoi.doi_video(self.q(0, lay_luu=2)), "lần lấy gần nhất có lưu video: khâu Lấy video vẫn Tốt")
        self.assertIsNone(dieu_phoi.doi_video(self.q(0, het=True, lich_bat=False)), "lịch xử lý tắt: không ai trông chờ quy trình này")


if __name__ == "__main__":
    unittest.main()
