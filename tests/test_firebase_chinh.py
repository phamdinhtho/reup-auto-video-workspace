"""Firebase là NGUỒN CHÍNH (không còn file JSON cục bộ): dùng Realtime Database GIẢ trên cổng cục bộ, không gọi Firebase thật."""

import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.he_thong.services import dong_bo_firebase as fb
from backend.he_thong.services import luu_tru
from backend.kho_video.services import kho
from tests.test_dong_bo_firebase import FirebaseGia


class FirebaseChinhTest(unittest.TestCase):
    def setUp(self):
        self.may_chu = FirebaseGia()
        threading.Thread(target=self.may_chu.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.thu_muc = Path(tempfile.mkdtemp(prefix="fb-chinh-"))
        (self.thu_muc / "library").mkdir()
        self.mvp = mock.patch.multiple(fb, THU_MUC_DU_LIEU=self.thu_muc, TRE_GHI_CHINH=0.05, HAN_CHO_NAP=2)
        self.mvp.start()
        self.env = mock.patch.dict(os.environ, {"FIREBASE_DB_URL": self.may_chu.url, "FIREBASE_SYNC": "1", "SQLITE_CHINH": "0", "FIREBASE_PRIMARY": "1", "FIREBASE_ROOT": "kiem_tra"})
        self.env.start()
        os.environ.pop("LIBRARY_DIR", None)
        with fb._dieu_kien:
            fb._cho.clear()
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()

    def tearDown(self):
        with fb._dieu_kien:
            fb._cho.clear()
        self.cho(lambda: not fb._dang_gui)
        self.env.stop()
        self.mvp.stop()
        self.may_chu.shutdown()
        self.may_chu.server_close()
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()

    def cho(self, dieu_kien, giay=5):
        han = time.time() + giay
        while time.time() < han:
            if dieu_kien():
                return True
            time.sleep(0.02)
        return False

    def tren_mang(self, nut):
        return self.may_chu.doc_nut("kiem_tra", nut)

    # ------------------------------------------------------------ đọc / ghi
    def test_firebase_trong_thi_doc_ra_none_va_khong_tao_file(self):
        self.assertIsNone(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"))
        self.assertEqual(list(self.thu_muc.glob("*.json")), [])

    def test_ghi_roi_doc_giu_nguyen_ca_mang_rong_va_none_va_khong_tao_file(self):
        du_lieu = [{"id": "a", "ten": "Kênh có dấu", "rong": [], "khong": None, "obj": {}}]
        luu_tru.ghi_json(self.thu_muc / "profiles.json", du_lieu, "kênh")
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), du_lieu)   # Firebase tự làm rơi [] và null nhưng ta lưu dạng chuỗi
        self.assertFalse((self.thu_muc / "profiles.json").exists())
        self.assertFalse((self.thu_muc / "profiles.json.tmp").exists())
        self.assertTrue(self.cho(lambda: self.tren_mang("profiles") == du_lieu))

    def test_moi_lan_doc_la_mot_ban_moi_nguoi_goi_duoc_tu_do_sua(self):
        luu_tru.ghi_json(self.thu_muc / "workflows.json", [{"id": "w", "ds": [1]}], "quy trình")
        a = luu_tru.doc_json(self.thu_muc / "workflows.json", "quy trình")
        a[0]["ds"].append(2)
        a.append({"id": "x"})
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "workflows.json", "quy trình"), [{"id": "w", "ds": [1]}])

    def test_chi_muc_kho_va_file_khac_deu_do_firebase_giu(self):
        luu_tru.ghi_json(self.thu_muc / "library" / "index.json", [{"id": "v1"}], "chỉ mục")
        luu_tru.ghi_json(self.thu_muc / "schedule.json", {"auto": True}, "lịch")
        self.assertEqual(list(self.thu_muc.rglob("*.json")), [])
        self.assertTrue(self.cho(lambda: self.tren_mang("kho_chi_muc") == [{"id": "v1"}] and self.tren_mang("schedule") == {"auto": True}))

    def test_file_nhay_cam_van_la_file_cuc_bo_khong_len_firebase(self):
        luu_tru.ghi_json(self.thu_muc / "translate.json", {"api_key": "bi-mat"}, "khoá")
        self.assertTrue((self.thu_muc / "translate.json").is_file())
        time.sleep(0.3)
        self.assertNotIn("bi-mat", json.dumps(self.may_chu.cay))

    def test_file_ngoai_thu_muc_data_van_la_file_thuong(self):
        khac = Path(tempfile.mkdtemp(prefix="fb-khac-"))
        luu_tru.ghi_json(khac / "profiles.json", [1], "kênh")
        self.assertTrue((khac / "profiles.json").is_file())
        self.assertEqual(self.may_chu.cay, {})

    # ------------------------------------------------------------ an toàn khi mất mạng
    def test_mat_mang_thi_doc_bao_503_chu_khong_tra_none(self):
        self.may_chu.loi = 503
        with self.assertRaises(HTTPException) as ctx:
            luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh")
        self.assertEqual(ctx.exception.status_code, 503)

    def test_mat_mang_thi_ghi_bao_503_va_khong_ghi_de_du_lieu_that(self):
        self._dat_tren_mang("profiles", '[{"id":"that"}]')
        self.may_chu.loi = 503
        with self.assertRaises(HTTPException):
            luu_tru.ghi_json(self.thu_muc / "profiles.json", [], "kênh")   # nếu coi là trống rồi ghi thì dữ liệu thật mất
        self.may_chu.loi = None
        time.sleep(0.3)
        self.assertEqual(self.tren_mang("profiles"), [{"id": "that"}])
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), [{"id": "that"}])   # có mạng lại thì nạp được, không cần khởi động lại

    def test_gui_loi_thi_thu_lai_mai_cho_toi_khi_len_duoc(self):
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [], "kênh")
        self.assertTrue(self.cho(lambda: self.tren_mang("profiles") == []))
        self.may_chu.loi = 500
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [{"id": "moi"}], "kênh")
        self.assertTrue(self.cho(lambda: fb.trang_thai()["error"]))
        self.assertEqual(self.tren_mang("profiles"), [])                    # chưa lên được
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), [{"id": "moi"}])   # nhưng app vẫn thấy bản mới
        self.may_chu.loi = None
        self.assertTrue(fb.xa_het(5))                                       # ép thử lại ngay, bỏ qua thời gian chờ
        self.assertEqual(self.tren_mang("profiles"), [{"id": "moi"}])

    def test_xa_het_day_not_hang_doi_khi_tat_may(self):
        with mock.patch.object(fb, "TRE_GHI_CHINH", 60):
            luu_tru.ghi_json(self.thu_muc / "studio.json", {"url": "http://127.0.0.1:1"}, "studio")
            self.assertIsNone(self.tren_mang("studio"))
            self.assertTrue(fb.xa_het(5))
        self.assertEqual(self.tren_mang("studio"), {"url": "http://127.0.0.1:1"})

    def test_ghi_lien_tuc_gop_lai_va_luon_gui_ban_moi_nhat(self):
        with mock.patch.object(fb, "TRE_GHI_CHINH", 0.3):
            for i in range(30):
                luu_tru.ghi_json(self.thu_muc / "workflows.json", [{"i": i}], "quy trình")
            self.assertTrue(self.cho(lambda: self.tren_mang("workflows") == [{"i": 29}]))
        self.assertLessEqual(sum(1 for p, d in self.may_chu.yeu_cau if p == "PATCH"), 3)

    # ------------------------------------------------------------ chuyển từ file cục bộ cũ
    def _dat_tren_mang(self, nut, van_ban, lui_giay=0):
        moc = int((time.time() - lui_giay) * 1000)
        self.may_chu.cay.setdefault("kiem_tra", {}).setdefault("_meta", {})[nut] = {"updated_at": moc, "may": "may-khac", "bytes": len(van_ban)}
        self.may_chu.cay["kiem_tra"][nut] = {"json": van_ban, "updated_at": moc, "may": "may-khac", "bytes": len(van_ban)}

    def test_file_cuc_bo_cu_moi_hon_thi_day_len_roi_chuyen_vao_sao_luu(self):
        file = self.thu_muc / "profiles.json"
        file.write_text('[{"id":"tren-may"}]', encoding="utf-8")
        self._dat_tren_mang("profiles", '[{"id":"cu-tren-mang"}]', lui_giay=3600)
        self.assertEqual(luu_tru.doc_json(file, "kênh"), [{"id": "tren-may"}])
        self.assertFalse(file.exists())
        sao_luu = list((self.thu_muc / "backup" / "truoc-firebase").glob("profiles.json.*"))
        self.assertEqual(len(sao_luu), 1)
        self.assertEqual(json.loads(sao_luu[0].read_text(encoding="utf-8")), [{"id": "tren-may"}])
        self.assertTrue(self.cho(lambda: self.tren_mang("profiles") == [{"id": "tren-may"}]))

    def test_firebase_moi_hon_thi_thang_va_file_cuc_bo_van_duoc_giu_lai_o_sao_luu(self):
        file = self.thu_muc / "schedule.json"
        file.write_text('{"auto": false}', encoding="utf-8")
        os.utime(file, (time.time() - 3600, time.time() - 3600))
        self._dat_tren_mang("schedule", '{"auto": true}')
        self.assertEqual(luu_tru.doc_json(file, "lịch"), {"auto": True})
        self.assertFalse(file.exists())
        sao_luu = list((self.thu_muc / "backup" / "truoc-firebase").glob("schedule.json.*"))
        self.assertEqual(json.loads(sao_luu[0].read_text(encoding="utf-8")), {"auto": False})
        self.assertEqual(self.tren_mang("schedule"), {"auto": True})   # không bị đè

    def test_file_cuc_bo_hong_khong_len_firebase_nhung_van_duoc_giu(self):
        file = self.thu_muc / "profiles.json"
        file.write_text("{khong phai json", encoding="utf-8")
        self.assertIsNone(luu_tru.doc_json(file, "kênh"))
        self.assertFalse(file.exists())
        self.assertEqual(len(list((self.thu_muc / "backup" / "truoc-firebase").glob("profiles.json.*"))), 1)
        time.sleep(0.2)
        self.assertEqual(self.may_chu.cay, {})

    def test_khoi_dong_nap_het_cac_nut(self):
        self._dat_tren_mang("profiles", "[]")
        ket_qua = fb.khoi_dong()
        self.assertIsNone(ket_qua["loi"])
        self.assertEqual(ket_qua["nap"], list(fb.TAT_CA_NUT))

    def test_khoi_dong_mat_mang_thi_ghi_loi_va_dung_o_nut_dau(self):
        self.may_chu.loi = 503
        with self.assertLogs("autoreup.firebase", "WARNING"):
            ket_qua = fb.khoi_dong()
        self.assertIn("503", ket_qua["loi"])
        self.assertEqual(ket_qua["nap"], [])
        self.assertEqual(sum(1 for p, d in self.may_chu.yeu_cau if p == "GET"), 1)

    # ------------------------------------------------------------ chữ ký bộ nhớ đệm của Kho
    def test_chu_ky_doi_sau_moi_lan_ghi(self):
        file = self.thu_muc / "library" / "index.json"
        self.assertIsNone(luu_tru.chu_ky_file(file))   # chưa nạp
        luu_tru.doc_json(file, "chỉ mục")
        a = luu_tru.chu_ky_file(file)
        luu_tru.ghi_json(file, [{"id": "1"}], "chỉ mục")
        b = luu_tru.chu_ky_file(file)
        luu_tru.ghi_json(file, [{"id": "1"}], "chỉ mục")   # cùng nội dung vẫn đổi phiên bản
        c = luu_tru.chu_ky_file(file)
        self.assertEqual(len({a, b, c}), 3)

    def test_chu_ky_file_thuong_van_la_mtime_va_size(self):
        khac = Path(tempfile.mkdtemp(prefix="fb-khac-")) / "x.json"
        self.assertIsNone(luu_tru.chu_ky_file(khac))
        khac.write_text("[]", encoding="utf-8")
        st = khac.stat()
        self.assertEqual(luu_tru.chu_ky_file(khac), (st.st_mtime_ns, st.st_size))

    def test_kho_dung_bo_nho_dem_chi_muc_khi_do_firebase_giu(self):
        with mock.patch.object(kho, "INDEX_FILE", self.thu_muc / "library" / "index.json"):
            kho._index_cache = None
            kho._save_index([{"id": "v1", "key": "youtube:1", "title": "Tiêu đề"}])
            self.assertFalse((self.thu_muc / "library" / "index.json").exists())
            with kho._index_lock:
                items, by_id, _ = kho._snapshot()
                self.assertIn("v1", by_id)
                self.assertIsNotNone(kho._index_cache, "chữ ký phải khác None thì mới có bộ nhớ đệm, nếu không mỗi lần tra cứu đọc lại cả chỉ mục")
                lan_1 = kho._index_cache
                kho._snapshot()
                self.assertIs(kho._index_cache, lan_1)
            kho._index_cache = None

    # ------------------------------------------------------------ sao lưu / khôi phục
    def test_sao_luu_gom_cac_nut_va_uu_tien_ban_trong_bo_nho(self):
        luu_tru.ghi_json(self.thu_muc / "schedule.json", {"auto": True}, "lịch")
        self._dat_tren_mang("workflows", '[{"id":"w"}]')
        self.assertTrue(self.cho(lambda: self.tren_mang("schedule") == {"auto": True}))   # đợi lần gửi nền xong rồi mới làm lệch
        self.may_chu.cay["kiem_tra"]["schedule"]["json"] = '{"auto": false}'   # Firebase đang lệch so với bộ nhớ
        kq = fb.sao_luu()
        noi_dung = json.loads((self.thu_muc / "backup" / kq["file"]).read_text(encoding="utf-8"))
        self.assertEqual(noi_dung["nut"]["schedule"], {"auto": True})       # bộ nhớ thắng
        self.assertEqual(noi_dung["nut"]["workflows"], [{"id": "w"}])       # nút chưa nạp thì lấy từ Firebase
        self.assertEqual(fb.trang_thai()["backups"][0], kq["file"])

    def test_sao_luu_chi_giu_so_ban_gan_nhat(self):
        thu_muc = self.thu_muc / "backup"
        thu_muc.mkdir()
        for ngay in range(1, 11):
            (thu_muc / f"firebase-202610{ngay:02d}.json").write_text("{}", encoding="utf-8")
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [], "kênh")
        fb.sao_luu()
        con_lai = fb.liet_ke_sao_luu()
        self.assertEqual(len(con_lai), fb.SO_BAN_SAO_LUU)
        self.assertEqual(con_lai[0], f"firebase-{time.strftime('%Y%m%d')}.json")
        self.assertNotIn("firebase-20261001.json", con_lai)

    def test_khoi_phuc_ghi_lai_va_tu_chup_ban_hien_tai(self):
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [{"id": "truoc"}], "kênh")
        fb.sao_luu("firebase-20261001.json")
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [{"id": "sau-khi-xoa-nham"}], "kênh")
        kq = fb.khoi_phuc("firebase-20261001.json")
        self.assertIn("profiles", kq["restored"])
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), [{"id": "truoc"}])
        truoc = json.loads((self.thu_muc / "backup" / kq["before"]).read_text(encoding="utf-8"))
        self.assertEqual(truoc["nut"]["profiles"], [{"id": "sau-khi-xoa-nham"}])   # hoàn tác được
        self.assertTrue(self.cho(lambda: self.tren_mang("profiles") == [{"id": "truoc"}]))

    def test_khoi_phuc_tu_choi_ten_la_va_file_hong(self):
        for ten in ("../x.json", "firebase-1.json", "x", "", None):
            with self.assertRaises(HTTPException) as ctx:
                fb.khoi_phuc(ten)
            self.assertEqual(ctx.exception.status_code, 400)
        (self.thu_muc / "backup").mkdir()
        (self.thu_muc / "backup" / "firebase-20261001.json").write_text("{hong", encoding="utf-8")
        with self.assertRaises(HTTPException) as ctx:
            fb.khoi_phuc("firebase-20261001.json")
        self.assertEqual(ctx.exception.status_code, 422)
        with self.assertRaises(HTTPException) as ctx:
            fb.khoi_phuc("firebase-20261002.json")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_khoi_phuc_chi_khi_firebase_la_nguon_chinh(self):
        with mock.patch.dict(os.environ, {"FIREBASE_PRIMARY": "0"}):
            with self.assertRaises(HTTPException) as ctx:
                fb.khoi_phuc("firebase-20261001.json")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_trang_thai_bao_che_do_chinh(self):
        self.assertTrue(fb.trang_thai()["primary"])
        with mock.patch.dict(os.environ, {"FIREBASE_PRIMARY": "0"}):
            self.assertFalse(fb.trang_thai()["primary"])

    def test_cau_hinh_doc_primary_tu_file_firebase_json(self):
        with mock.patch.dict(os.environ, {"FIREBASE_PRIMARY": "", "FIREBASE_DB_URL": ""}):
            (self.thu_muc / "firebase.json").write_text(json.dumps({"url": self.may_chu.url, "root": "kiem_tra", "primary": True}), encoding="utf-8")
            self.assertTrue(fb._cau_hinh()["chinh"])
            (self.thu_muc / "firebase.json").write_text(json.dumps({"url": self.may_chu.url, "root": "kiem_tra"}), encoding="utf-8")
            self.assertFalse(fb._cau_hinh()["chinh"])   # file đổi thì bộ nhớ đệm cấu hình phải đổi theo


if __name__ == "__main__":
    unittest.main()
