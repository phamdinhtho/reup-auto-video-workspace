"""Cần chú ý (28/11/2026): quy trình bị hai lịch cùng chạy (`dieu_phoi.lich_trung`), Claude sắp hết / đang nghỉ vì hạn mức gói (`claude_code.canh_bao_han_muc`)
và quy trình sắp hết / đã hết video để xử lý (`dieu_phoi.doi_video`)."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import claude_code
from backend.he_thong.services import chu_y
from backend.tang.services import dieu_phoi


def _wf(bat=True, mode="daily", at="03:00", every=4):
    return {"id": "w1", "name": "Trẻ em", "schedule": {"enabled": bat, "mode": mode, "at": at, "every_hours": every}}


def _viec(bat=True, wf="w1", loai="chay_quy_trinh", che_do="hang_ngay", luc="10:00", moi_gio=2.0):
    return {"id": "v1", "ten": "AI Short Film - Xử lý", "loai": loai, "bat": bat, "che_do": che_do, "luc": luc, "moi_gio": moi_gio, "tham_so": {"workflow_id": wf}}


class LichTrungTest(unittest.TestCase):
    def test_trung_khi_ca_hai_cung_bat(self):
        self.assertEqual([v["id"] for v in dieu_phoi.lich_trung(_wf(), [_viec()])], ["v1"])
        cau = dieu_phoi.cau_lich_trung(_wf(), [_viec()])
        self.assertIn("lịch riêng (hằng ngày 03:00)", cau)
        self.assertIn("«AI Short Film - Xử lý» (hằng ngày 10:00)", cau)

    def test_khong_trung(self):
        self.assertEqual(dieu_phoi.lich_trung(_wf(bat=False), [_viec()]), [])           # lịch riêng tắt: dùng việc lịch tầng là đúng cách
        self.assertEqual(dieu_phoi.lich_trung(_wf(), [_viec(bat=False)]), [])           # việc lịch tắt
        self.assertEqual(dieu_phoi.lich_trung(_wf(), [_viec(wf="w2")]), [])             # việc của quy trình khác
        self.assertEqual(dieu_phoi.lich_trung(_wf(), [_viec(loai="kiem_phien_ai")]), [])

    def test_mo_ta_lich(self):
        self.assertEqual(dieu_phoi.mo_ta_lich_rieng({"mode": "interval", "every_hours": 5}), "mỗi 5 giờ")
        self.assertEqual(dieu_phoi.mo_ta_lich_rieng({"mode": "after_crawl"}), "sau mỗi lần lấy video xong")
        self.assertEqual(dieu_phoi.mo_ta_viec(_viec(che_do="khoang", moi_gio=2.5)), "mỗi 2.5 giờ")

    def test_khau_xu_ly_bao_va_goi_y_sua_viec(self):
        w = {**_wf(), "stats": {"pending": 2}, "history": []}
        k = dieu_phoi._khau_xu_ly(w, None, [_viec()])
        self.assertEqual(k["trang_thai"], "cho")
        self.assertTrue(any("Hai lịch cùng chạy" in x for x in k["ly_do"]))
        self.assertIn({"kieu": "sua_viec", "tang": "xu_ly", "id": "v1", "nhan": "Sửa việc lịch trùng"}, k["hanh_dong"])
        k2 = dieu_phoi._khau_xu_ly({**w, "schedule": {**w["schedule"], "enabled": False}}, None, [_viec()])
        self.assertFalse(any("Hai lịch" in x for x in k2["ly_do"]))

    def test_cac_lich_trung_doc_cau_hinh_nhe(self):
        with mock.patch("backend.tu_dong_hoa.services.quy_trinh.lich_cac_quy_trinh", return_value=[_wf(), {**_wf(), "id": "w2"}]), \
                mock.patch.object(dieu_phoi.lich_tang, "danh_sach", return_value=[_viec()]):
            ds = dieu_phoi.cac_lich_trung()
        self.assertEqual([(x["id"], x["ten"], x["viec_id"]) for x in ds], [("w1", "Trẻ em", "v1")])

    def test_dong_can_chu_y(self):
        ds = [{"id": "w1", "ten": "Trẻ em", "chi_tiet": "Hai lịch cùng chạy quy trình này: ...", "viec_id": "v1"}]
        ra = chu_y.gom_chu_y([], {"platforms": []}, [], 50 * 1024 ** 3, 1000.0, lich_trung=ds)
        self.assertEqual([(m["key"], m["level"], m["href"]) for m in ra], [("lich-trung:w1", chu_y.CANH_BAO, "tang.html")])
        self.assertIn("Trẻ em", ra[0]["title"])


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
             "schedule": {"enabled": lich_bat, "mode": "daily", "at": "03:00", "next_run": 2_000_000_000},
             "stats": {"pending": con, "failed": 0}, "history": [], "run": None}
        kq = {"luu": lay_luu, **({"bo_sung": {"het": True, "luu": 0}} if het else {})}
        lay = {"id": "c1", "ten": "Lấy video: Trẻ em", "loai": "crawl_mot_kenh", "bat": True, "che_do": "khoang", "moi_gio": 6, "luc": "08:00",
               "tham_so": {"profile_id": "pa", "tu_bo_sung": tu_bo_sung}, "lan_toi": 2_000_000_100,
               "lan_cuoi": {"trang_thai": "xong", "bat_dau": 1_900_000_000, "ket_qua": json.dumps(kq), "loi": ""}}
        with mock.patch.object(dieu_phoi, "_phan_loai_thanh_pham", return_value={"loi_dang": [], "dang_dang": [], "cho_dang": [], "chua_du": []}):
            return dieu_phoi.danh_gia_quy_trinh(w, None, [self.KENH], [], {"luu_tru": [lay], "xu_ly": [], "studio": []})

    def test_het_video_va_kenh_da_quet_het(self):
        x = dieu_phoi.doi_video(self.q(0, het=True))
        self.assertEqual((x["id"], x["con"]), ("w1", 0))
        self.assertIn("đã quét hết kênh", x["ly_do"])
        muc = chu_y.gom_chu_y([], {}, [], None, doi_video=[x])
        self.assertEqual([(m["key"], m["level"]) for m in muc], [("het-video:w1", chu_y.CANH_BAO)])
        self.assertEqual(muc[0]["title"], "Quy trình «Trẻ em» đã hết video để xử lý")
        self.assertIn("Khâu Lấy video: Kênh không còn video mới hay cũ", muc[0]["detail"])
        self.assertEqual((muc[0]["href"], muc[0]["action"]), ("schedule.html?wf=Tr%E1%BA%BB%20em", "Mở trang Quy trình"))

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
