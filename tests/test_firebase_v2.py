"""Cấu trúc v2 của Firebase (chế độ chính): MỖI BẢN GHI MỘT NÚT cho profiles / workflows / chỉ mục Kho. Dùng Firebase giả cục bộ, không gọi Firebase thật."""

import json
import math
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.services.he_thong import dong_bo_firebase as fb
from backend.services.he_thong import luu_tru
from tests.test_dong_bo_firebase import FirebaseGia

GOC = "kiem_tra"


class GanQTest(unittest.TestCase):
    """Số thứ tự q: giữ nguyên khi thứ tự không đổi, chỉ bản ghi mới / bị chuyển chỗ nhận q mới."""

    def test_danh_so_lan_dau_va_them_cuoi(self):
        q = fb._gan_q(["a", "b", "c"], {})
        self.assertEqual(q, [1000.0, 2000.0, 3000.0])
        snap = {"a": ("", 1000.0), "b": ("", 2000.0), "c": ("", 3000.0)}
        self.assertEqual(fb._gan_q(["a", "b", "c", "d"], snap), [1000.0, 2000.0, 3000.0, 4000.0])

    def test_chen_giua_nhan_trung_diem_va_khong_dung_den_ban_ghi_khac(self):
        snap = {"a": ("", 1000.0), "b": ("", 2000.0), "c": ("", 3000.0)}
        self.assertEqual(fb._gan_q(["a", "x", "b", "c"], snap), [1000.0, 1500.0, 2000.0, 3000.0])

    def test_xoa_giua_khong_doi_q_cua_cac_ban_ghi_con_lai(self):
        snap = {"a": ("", 1000.0), "b": ("", 2000.0), "c": ("", 3000.0)}
        self.assertEqual(fb._gan_q(["a", "c"], snap), [1000.0, 3000.0])

    def test_doi_cho_chi_doi_q_cua_ban_ghi_bi_chuyen(self):
        snap = {"a": ("", 1000.0), "b": ("", 2000.0), "c": ("", 3000.0)}
        q = fb._gan_q(["c", "a", "b"], snap)
        self.assertEqual(q[0], 3000.0)                              # c giữ nguyên
        self.assertTrue(q[0] < q[1] < q[2])

    def test_het_cho_giua_hai_so_sat_nhau_thi_danh_so_lai_toan_bo(self):
        snap = {"a": ("", 1.0), "b": ("", math.nextafter(1.0, 2.0))}        # hai số liền kề nhau: không còn số nào ở giữa
        q = fb._gan_q(["a", "x", "b"], snap)
        self.assertEqual(q, [1000.0, 2000.0, 3000.0])


class XepKhoaTest(unittest.TestCase):
    def test_id_hop_le_la_khoa(self):
        ban = fb._xep_khoa([{"id": "abc123"}, {"id": "d-e_f"}])
        self.assertEqual([k for k, _, _ in ban], ["abc123", "d-e_f"])

    def test_id_trung_thieu_hoac_ky_tu_cam_thi_khoa_on_dinh_theo_noi_dung(self):
        ds = [{"id": "x"}, {"id": "x", "v": 1}, {"v": 2}, {"id": "a.b"}, {"id": "a/b"}, {"id": ""}, "chuỗi lạ", {"id": 5}]
        khoa = [k for k, _, _ in fb._xep_khoa(ds)]
        self.assertEqual(khoa[0], "x")
        self.assertEqual(len(set(khoa)), len(ds), "mọi khoá phải khác nhau")
        for k in khoa:
            self.assertRegex(k, r"^[A-Za-z0-9_-]{1,64}$")
        self.assertEqual(khoa, [k for k, _, _ in fb._xep_khoa(ds)], "cùng danh sách thì cùng khoá (để so sánh phần đổi)")

    def test_hai_ban_ghi_giong_het_nhau_van_co_khoa_rieng(self):
        khoa = [k for k, _, _ in fb._xep_khoa([{"v": 1}, {"v": 1}, {"v": 1}])]
        self.assertEqual(len(set(khoa)), 3)


class FirebaseV2Test(unittest.TestCase):
    def setUp(self):
        self.may_chu = FirebaseGia()
        threading.Thread(target=self.may_chu.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.thu_muc = Path(tempfile.mkdtemp(prefix="fb-v2-"))
        (self.thu_muc / "library").mkdir()
        self.mvp = mock.patch.multiple(fb, THU_MUC_DU_LIEU=self.thu_muc, TRE_GHI_CHINH=0.05, HAN_CHO_NAP=2)
        self.mvp.start()
        self.env = mock.patch.dict(os.environ, {"FIREBASE_DB_URL": self.may_chu.url, "FIREBASE_SYNC": "1", "SQLITE_CHINH": "0", "FIREBASE_PRIMARY": "1", "FIREBASE_ROOT": GOC})
        self.env.start()
        os.environ.pop("LIBRARY_DIR", None)
        self.dat_lai()

    def dat_lai(self):
        with fb._dieu_kien:
            fb._cho.clear()
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()

    def tearDown(self):
        with fb._dieu_kien:
            fb._cho.clear()
        han = time.time() + 5
        while fb._dang_gui and time.time() < han:
            time.sleep(0.02)
        self.env.stop()
        self.mvp.stop()
        self.may_chu.shutdown()
        self.may_chu.server_close()
        self.dat_lai()

    # ---- tiện ích
    def cho(self, dk, giay=5):
        han = time.time() + giay
        while time.time() < han:
            if dk():
                return True
            time.sleep(0.02)
        return False

    def dang_xong(self):
        return self.cho(lambda: not fb._cho and not fb._dang_gui)

    def v2(self, nut):
        return (self.may_chu.cay.get(GOC, {}).get("v2") or {}).get(nut) or {}

    def ghi(self, ten_file, du_lieu):
        luu_tru.ghi_json(self.thu_muc / ten_file, du_lieu, "x")

    def moi_nap(self):
        """Như tiến trình mới: bộ nhớ trống, nạp lại từ Firebase."""
        self.dang_xong()
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()

    def so_lenh_ghi(self):
        return len(self.may_chu.than)

    # ---- cấu trúc
    def test_moi_ban_ghi_mot_nut_kem_thu_tu_va_truong_loc(self):
        self.ghi("profiles.json", [{"id": "k1", "platform": "YouTube", "added_at": "2026-10-01T10:00:00", "name": "Một"},
                                   {"id": "k2", "platform": "Bilibili", "name": "Hai"}])
        self.assertTrue(self.cho(lambda: self.v2("profiles").get("info")))
        items = self.v2("profiles")["items"]
        self.assertEqual(sorted(items), ["k1", "k2"])
        self.assertEqual(json.loads(items["k1"]["j"]), {"id": "k1", "platform": "YouTube", "added_at": "2026-10-01T10:00:00", "name": "Một"})
        self.assertLess(items["k1"]["q"], items["k2"]["q"])
        self.assertEqual((items["k1"]["p"], items["k2"]["p"]), ("YouTube", "Bilibili"))
        self.assertEqual(self.v2("profiles")["info"]["n"], 2)
        self.assertEqual(self.v2("profiles")["info"]["ver"], 2)
        self.assertNotIn("profiles", self.may_chu.cay[GOC], "không còn ghi nút khối cho danh sách ở v2")
        self.assertEqual(self.may_chu.cay[GOC]["_meta"]["profiles"]["bytes"], len(json.dumps([{"id": "k1", "platform": "YouTube", "added_at": "2026-10-01T10:00:00", "name": "Một"},
                                                                                              {"id": "k2", "platform": "Bilibili", "name": "Hai"}], ensure_ascii=False, separators=(",", ":")).encode()))

    def test_truong_loc_cua_chi_muc_kho(self):
        self.ghi("library/index.json", [{"id": "v1", "platform": "YouTube", "added_at": "2026-10-02T10:00:00", "flow": {"status": "running"}},
                                        {"id": "v2", "platform": "Bilibili", "archived": {"at": "x"}, "excluded": {"at": "y"}},
                                        {"id": "v3", "platform": "AutoReup", "product": {"workflow": "W"}, "completed": True}])
        self.assertTrue(self.cho(lambda: self.v2("kho_chi_muc").get("info")))
        it = self.v2("kho_chi_muc")["items"]
        self.assertEqual((it["v1"]["s"], it["v1"]["x"], it["v1"]["r"], it["v1"]["c"]), ("running", 0, 0, 0))
        self.assertEqual((it["v2"]["s"], it["v2"]["x"]), ("none", 1))
        self.assertEqual((it["v3"]["r"], it["v3"]["c"]), (1, 1))

    def test_cac_nut_nho_van_la_khoi(self):
        self.ghi("schedule.json", {"auto": True})
        self.ghi("studio.json", {"url": "http://127.0.0.1:1"})
        self.ghi("dich_dang.json", {"version": 1, "dich": []})
        self.assertTrue(self.cho(lambda: all(n in self.may_chu.cay.get(GOC, {}) for n in ("schedule", "studio", "dich_dang"))))
        self.assertNotIn("v2", self.may_chu.cay[GOC])

    # ---- ghi chỉ phần đổi
    def test_doi_mot_ban_ghi_chi_gui_dung_ban_ghi_do(self):
        self.ghi("profiles.json", [{"id": f"k{i}", "name": f"Kênh {i}"} for i in range(30)])
        self.assertTrue(self.dang_xong())
        truoc = self.so_lenh_ghi()
        self.ghi("profiles.json", [{"id": f"k{i}", "name": f"Kênh {i}" + (" ĐỔI" if i == 7 else "")} for i in range(30)])
        self.assertTrue(self.dang_xong())
        moi = self.may_chu.than[truoc:]
        self.assertEqual(len(moi), 1)
        khoa = set(moi[0][2])
        self.assertIn("v2/profiles/items/k7", khoa)
        self.assertEqual(len([k for k in khoa if k.startswith("v2/profiles/items/")]), 1, "chỉ MỘT bản ghi được gửi")
        self.assertTrue({"v2/profiles/info", "_meta/profiles"} <= khoa)
        self.assertLess(len(json.dumps(moi[0][2])), 2000, "gửi vài trăm byte chứ không phải cả danh sách")
        self.assertEqual(self.may_chu.doc_nut(GOC, "profiles")[7]["name"], "Kênh 7 ĐỔI")

    def test_ghi_noi_dung_y_het_thi_khong_gui_gi(self):
        self.ghi("workflows.json", [{"id": "w1", "name": "A"}])
        self.assertTrue(self.dang_xong())
        truoc = self.so_lenh_ghi()
        self.ghi("workflows.json", [{"id": "w1", "name": "A"}])
        self.dang_xong()
        self.assertEqual(self.so_lenh_ghi(), truoc)

    def test_xoa_ban_ghi_gui_null_va_nap_lai_dung(self):
        self.ghi("profiles.json", [{"id": "a"}, {"id": "b"}, {"id": "c"}])
        self.assertTrue(self.dang_xong())
        self.ghi("profiles.json", [{"id": "a"}, {"id": "c"}])
        self.assertTrue(self.dang_xong())
        self.assertIsNone(self.may_chu.than[-1][2]["v2/profiles/items/b"])
        self.assertEqual(sorted(self.v2("profiles")["items"]), ["a", "c"])
        self.assertEqual(self.v2("profiles")["info"]["n"], 2)
        self.moi_nap()
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "x"), [{"id": "a"}, {"id": "c"}])

    def test_xoa_het_van_giu_danh_sach_rong_thay_vi_mat_nut(self):
        self.ghi("profiles.json", [{"id": "a"}])
        self.assertTrue(self.dang_xong())
        self.ghi("profiles.json", [])
        self.assertTrue(self.dang_xong())
        self.assertEqual(self.v2("profiles")["info"]["n"], 0)             # info còn: lần nạp sau biết là danh sách rỗng, không phải "chưa có dữ liệu"
        self.moi_nap()
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "x"), [])

    def test_them_cuoi_va_chen_giua_giu_dung_thu_tu_sau_khi_nap_lai(self):
        self.ghi("library/index.json", [{"id": "a"}, {"id": "b"}, {"id": "c"}])
        self.assertTrue(self.dang_xong())
        truoc = self.so_lenh_ghi()
        self.ghi("library/index.json", [{"id": "a"}, {"id": "x"}, {"id": "b"}, {"id": "c"}, {"id": "z"}])
        self.assertTrue(self.dang_xong())
        khoa_gui = [k for k in self.may_chu.than[truoc][2] if k.startswith("v2/kho_chi_muc/items/")]
        self.assertEqual(sorted(khoa_gui), ["v2/kho_chi_muc/items/x", "v2/kho_chi_muc/items/z"], "chỉ hai bản ghi mới được gửi, a b c không đổi")
        self.moi_nap()
        self.assertEqual([i["id"] for i in luu_tru.doc_json(self.thu_muc / "library" / "index.json", "x")], ["a", "x", "b", "c", "z"])

    def test_doi_cho_giu_dung_thu_tu_moi(self):
        self.ghi("library/index.json", [{"id": "a"}, {"id": "b"}, {"id": "c"}])
        self.assertTrue(self.dang_xong())
        self.ghi("library/index.json", [{"id": "c"}, {"id": "a"}, {"id": "b"}])
        self.assertTrue(self.dang_xong())
        self.moi_nap()
        self.assertEqual([i["id"] for i in luu_tru.doc_json(self.thu_muc / "library" / "index.json", "x")], ["c", "a", "b"])

    def test_nap_lai_chinh_xac_ca_mang_rong_none_va_chuoi_la(self):
        goc = [{"id": "a", "ds": [], "o": {}, "khong": None, "so": 1.5, "chu": "Tiếng Việt 日本語 \"trích\" \\ /", "long": {"x": [1, [], {"y": None}]}}]
        self.ghi("workflows.json", goc)
        self.assertTrue(self.dang_xong())
        self.moi_nap()
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "workflows.json", "x"), goc)

    def test_id_la_trung_hay_thieu_van_nap_lai_nguyen_ven_dung_thu_tu(self):
        goc = [{"id": "x", "v": 1}, {"id": "x", "v": 2}, {"v": 3}, {"id": "a.b", "v": 4}, {"id": "a/b"}, {"id": ""}, {"v": 3}]
        self.ghi("library/index.json", goc)
        self.assertTrue(self.dang_xong())
        for k in self.v2("kho_chi_muc")["items"]:
            self.assertRegex(k, r"^[A-Za-z0-9_-]{1,64}$")
        self.moi_nap()
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "library" / "index.json", "x"), goc)

    def test_chia_lo_khi_co_nhieu_ban_ghi(self):
        with mock.patch.object(fb, "TOI_DA_MOI_LAN", 50):
            self.ghi("library/index.json", [{"id": f"v{i:04d}", "t": "x" * 20} for i in range(120)])
            self.assertTrue(self.dang_xong())
        lenh_items = [t for t in self.may_chu.than if any(k.startswith("v2/kho_chi_muc/items/") for k in t[2])]
        self.assertGreaterEqual(len(lenh_items), 3)
        self.assertTrue(all(len([k for k in t[2] if "/items/" in k]) <= 50 for t in lenh_items))
        self.assertEqual(len(self.v2("kho_chi_muc")["items"]), 120)
        self.assertEqual(self.v2("kho_chi_muc")["info"]["n"], 120)

    # ---- chuyển từ khối cũ
    def dat_khoi(self, nut, van_ban):
        moc = int(time.time() * 1000)
        self.may_chu.cay.setdefault(GOC, {}).setdefault("_meta", {})[nut] = {"updated_at": moc, "may": "cu", "bytes": len(van_ban)}
        self.may_chu.cay[GOC][nut] = {"json": van_ban, "updated_at": moc, "may": "cu", "bytes": len(van_ban)}

    def test_chuyen_tu_khoi_cu_sang_v2_giu_nguyen_khoi_cu(self):
        ds = [{"id": f"v{i}", "title": f"Video {i}", "rong": []} for i in range(5)]
        khoi = json.dumps(ds, ensure_ascii=False, separators=(",", ":"))
        self.dat_khoi("kho_chi_muc", khoi)
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "library" / "index.json", "x"), ds)       # đọc được ngay từ khối cũ
        self.assertTrue(self.cho(lambda: self.v2("kho_chi_muc").get("info")), "tự chuyển sang v2 sau lần nạp đầu")
        self.assertEqual(self.may_chu.doc_nut(GOC, "kho_chi_muc"), ds)
        self.assertEqual(self.may_chu.cay[GOC]["kho_chi_muc"]["json"], khoi, "khối cũ KHÔNG bị xoá hay sửa: là bản dự phòng")
        self.moi_nap()
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "library" / "index.json", "x"), ds)

    def test_chuyen_do_chua_co_info_thi_van_doc_khoi_cu_va_chuyen_lai(self):
        ds = [{"id": "a"}, {"id": "b"}]
        self.dat_khoi("profiles", json.dumps(ds, separators=(",", ":")))
        self.may_chu.cay[GOC]["v2"] = {"profiles": {"items": {"a": {"j": json.dumps({"id": "a", "cu": True}), "q": 1000.0}}}}     # ghi dở: có bản ghi, CHƯA có info
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "x"), ds, "chưa có info nên dùng khối cũ, không dùng bản ghi dở")
        self.assertTrue(self.cho(lambda: self.v2("profiles").get("info")))
        self.assertEqual(self.may_chu.doc_nut(GOC, "profiles"), ds)

    def test_co_info_thi_v2_thang_khoi_cu_da_cu(self):
        self.dat_khoi("profiles", '[{"id":"cu"}]')
        self.may_chu.cay[GOC]["v2"] = {"profiles": {"info": {"n": 1, "ver": 2}, "items": {"moi": {"j": '{"id":"moi"}', "q": 1000.0}}}}
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "x"), [{"id": "moi"}])

    def test_ban_ghi_hong_tren_firebase_thi_bao_503_khong_bo_qua_im_lang(self):
        self.may_chu.cay.setdefault(GOC, {})["v2"] = {"profiles": {"info": {"n": 2}, "items": {"a": {"j": '{"id":"a"}', "q": 1000.0}, "b": {"j": "{hỏng", "q": 2000.0}}}}
        with self.assertRaises(HTTPException) as ctx:
            luu_tru.doc_json(self.thu_muc / "profiles.json", "x")
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn("Bản ghi b", str(ctx.exception.detail))              # nêu đúng bản ghi hỏng
        self.may_chu.cay[GOC]["v2"]["profiles"]["items"]["b"] = {"q": 2000.0}
        with self.assertRaises(HTTPException):
            luu_tru.doc_json(self.thu_muc / "profiles.json", "x")

    def test_kiem_tra_lan_dau_phat_hien_lech_va_chua_ghi_info(self):
        goc_goi = fb._goi

        def goi_lech(cau_hinh, phuong_thuc, duong, du_lieu=None, han=None):
            kq = goc_goi(cau_hinh, phuong_thuc, duong, du_lieu, han)
            if phuong_thuc == "GET" and duong.endswith("v2/profiles/items") and isinstance(kq, dict):
                kq = {k: {**v, "j": v["j"] + " "} for k, v in kq.items()}          # Firebase "trả" khác với điều đã ghi
            return kq
        with mock.patch.object(fb, "_goi", goi_lech):
            self.ghi("profiles.json", [{"id": "a"}])
            self.assertTrue(self.cho(lambda: fb.trang_thai()["error"]))
        self.assertIn("không khớp", fb.trang_thai()["error"])
        self.assertNotIn("info", self.v2("profiles"), "chưa so khớp được thì chưa đánh dấu đã chuyển")
        self.assertNotIn("profiles", fb._da_gui, "bản chụp không được coi là đã gửi")

    def test_gui_loi_thi_thu_lai_gui_du_phan_doi(self):
        self.ghi("profiles.json", [{"id": "a"}, {"id": "b"}])
        self.assertTrue(self.dang_xong())
        self.may_chu.loi = 500
        self.ghi("profiles.json", [{"id": "a"}, {"id": "b", "sua": 1}, {"id": "c"}])
        self.assertTrue(self.cho(lambda: fb.trang_thai()["error"]))
        self.assertEqual(self.may_chu.doc_nut(GOC, "profiles"), [{"id": "a"}, {"id": "b"}])        # chưa lên được
        self.assertEqual(sorted(fb._da_gui["profiles"]), ["a", "b"], "bản chụp chưa đổi")
        self.may_chu.loi = None
        self.assertTrue(fb.xa_het(5))
        self.assertEqual(self.may_chu.doc_nut(GOC, "profiles"), [{"id": "a"}, {"id": "b", "sua": 1}, {"id": "c"}])

    def test_chua_nap_duoc_thi_tu_choi_ghi_chu_khong_ghi_mu_len_du_lieu_that(self):
        self.may_chu.cay.setdefault(GOC, {})["v2"] = {"profiles": {"info": {"n": 1}, "items": {"that": {"j": '{"id":"that"}', "q": 1000.0}}}}
        self.may_chu.loi = 503
        with self.assertRaises(HTTPException) as ctx:
            self.ghi("profiles.json", [{"id": "khac"}])
        self.assertEqual(ctx.exception.status_code, 503)
        self.may_chu.loi = None
        self.assertEqual(self.may_chu.doc_nut(GOC, "profiles"), [{"id": "that"}])         # dữ liệu thật còn nguyên
        self.assertEqual(self.so_lenh_ghi(), 0)

    def test_trang_thai_bao_nut_dang_o_v2(self):
        self.ghi("profiles.json", [{"id": "a"}])
        self.assertTrue(self.dang_xong())
        self.assertIn("profiles", fb.trang_thai()["structure_v2"])

    # ---- sao lưu / khôi phục
    def test_sao_luu_va_khoi_phuc_hieu_cau_truc_v2(self):
        self.ghi("profiles.json", [{"id": "a", "name": "Một"}, {"id": "b", "name": "Hai"}])
        self.ghi("schedule.json", {"auto": True})
        self.assertTrue(self.dang_xong())
        kq = fb.sao_luu("firebase-20261001.json")
        noi_dung = json.loads((self.thu_muc / "backup" / kq["file"]).read_text(encoding="utf-8"))
        self.assertEqual(noi_dung["nut"]["profiles"], [{"id": "a", "name": "Một"}, {"id": "b", "name": "Hai"}])
        self.ghi("profiles.json", [{"id": "chi-con-mot"}])
        self.assertTrue(self.dang_xong())
        fb.khoi_phuc("firebase-20261001.json")
        self.assertTrue(self.dang_xong())
        self.assertEqual(self.may_chu.doc_nut(GOC, "profiles"), [{"id": "a", "name": "Một"}, {"id": "b", "name": "Hai"}])

    def test_sao_luu_khi_chua_nap_nut_nao_van_doc_duoc_tu_v2_tren_firebase(self):
        self.may_chu.cay.setdefault(GOC, {})["v2"] = {"workflows": {"info": {"n": 1}, "items": {"w": {"j": '{"id":"w","ten":"Thử"}', "q": 1000.0}}}}
        self.dat_khoi("schedule", '{"auto": false}')
        kq = fb.sao_luu("firebase-20261002.json")
        noi_dung = json.loads((self.thu_muc / "backup" / kq["file"]).read_text(encoding="utf-8"))
        self.assertEqual(noi_dung["nut"]["workflows"], [{"id": "w", "ten": "Thử"}])
        self.assertEqual(noi_dung["nut"]["schedule"], {"auto": False})


if __name__ == "__main__":
    unittest.main()
