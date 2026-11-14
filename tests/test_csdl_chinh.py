"""SQLite là cơ sở dữ liệu chính (he_thong/services/csdl_chinh.py): đọc/ghi qua luu_tru, ghi theo bản ghi, chuyển dữ liệu cũ từ file JSON và từ Firebase
(GIẢ, không gọi Firebase thật), sao lưu. Mọi thứ trong thư mục tạm."""

import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.he_thong.services import csdl_chinh, dong_bo_firebase as fb, luu_tru
from tests.test_dong_bo_firebase import FirebaseGia


class NenCsdl(unittest.TestCase):
    def setUp(self):
        self.thu_muc = Path(tempfile.mkdtemp(prefix="csdl-"))
        (self.thu_muc / "library").mkdir()
        self.ban_va = [mock.patch.object(fb, "THU_MUC_DU_LIEU", self.thu_muc), mock.patch.object(csdl_chinh, "THU_MUC_DU_LIEU", self.thu_muc),
                       mock.patch.object(csdl_chinh, "DB_FILE", self.thu_muc / "autoreup.db"), mock.patch.object(csdl_chinh, "_da_khoi_tao", set()),
                       mock.patch.dict(os.environ, {"FIREBASE_SYNC": "0"})]
        for b in self.ban_va:
            b.start()
        for k in ("LIBRARY_DIR", "SQLITE_CHINH", "FIREBASE_DB_URL", "FIREBASE_PRIMARY"):
            os.environ.pop(k, None)
        self.quen_bo_nho()

    def tearDown(self):
        self.quen_bo_nho()
        for b in reversed(self.ban_va):
            b.stop()

    def quen_bo_nho(self):
        """Như tiến trình mới: bỏ bản trong RAM, lần đọc sau nạp lại từ cơ sở dữ liệu."""
        with csdl_chinh._khoa_bo_nho:
            csdl_chinh._bo_nho.clear()

    def sql(self, cau, *tham):
        db = sqlite3.connect(str(self.thu_muc / "autoreup.db"))
        try:
            return db.execute(cau, tham).fetchall()
        finally:
            db.close()


class DocGhiTest(NenCsdl):
    def test_tai_lieu_khoi_doc_ghi_khong_tao_file_va_nho_sau_khi_khoi_dong_lai(self):
        tep = self.thu_muc / "schedule.json"
        self.assertIsNone(luu_tru.doc_json(tep, "lịch"))
        du_lieu = {"auto": {"enabled": True}, "channels": {}, "history": [], "ten": "Có dấu", "rong": [], "khong": None}
        luu_tru.ghi_json(tep, du_lieu, "lịch")
        self.assertEqual(luu_tru.doc_json(tep, "lịch"), du_lieu)          # giữ nguyên mảng rỗng và null (Firebase làm rơi, SQLite thì không)
        self.assertFalse(tep.exists())
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "lịch"), du_lieu)

    def test_chu_ky_doi_moi_lan_ghi(self):
        tep = self.thu_muc / "studio.json"
        luu_tru.ghi_json(tep, {"a": 1}, "studio")
        a = luu_tru.chu_ky_file(tep)
        luu_tru.ghi_json(tep, {"a": 1}, "studio")
        self.assertNotEqual(luu_tru.chu_ky_file(tep), a)

    def test_danh_sach_giu_thu_tu_va_moi_lan_doc_la_ban_moi(self):
        tep = self.thu_muc / "profiles.json"
        ds = [{"id": "c", "ten": "C"}, {"id": "a", "ten": "A"}, {"id": "b", "ten": "B", "rong": []}]
        luu_tru.ghi_json(tep, ds, "kênh")
        doc = luu_tru.doc_json(tep, "kênh")
        self.assertEqual(doc, ds)
        doc[0]["ten"] = "sửa ngoài"
        doc.append({"id": "x"})
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), ds)
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), ds)
        self.assertEqual([r[0] for r in self.sql("SELECT khoa FROM ban_ghi WHERE nut='profiles' ORDER BY q")], ["c", "a", "b"])

    def test_ghi_chi_cham_cac_ban_ghi_doi(self):
        tep = self.thu_muc / "workflows.json"
        ds = [{"id": f"w{i}", "ten": f"Quy trình {i}"} for i in range(5)]
        luu_tru.ghi_json(tep, ds, "quy trình")
        goc = csdl_chinh._cot_loc
        with mock.patch.object(csdl_chinh, "_cot_loc", side_effect=goc) as dem:
            ds2 = [dict(b) for b in ds]
            ds2[3]["ten"] = "Đã đổi"
            luu_tru.ghi_json(tep, ds2, "quy trình")
            self.assertEqual(dem.call_count, 1)                                  # chỉ w3
            ds3 = ds2[:2] + ds2[3:]                                              # xoá w2: các bản ghi sau dịch chỗ nên ghi lại thứ tự, w2 mất
            luu_tru.ghi_json(tep, ds3, "quy trình")
        self.assertEqual(luu_tru.doc_json(tep, "quy trình"), ds3)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM ban_ghi WHERE nut='workflows'")[0][0], 4)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM ban_ghi WHERE nut='workflows' AND khoa='w2'")[0][0], 0)

    def test_danh_sach_rong_khac_chua_co_du_lieu(self):
        tep = self.thu_muc / "profiles.json"
        self.assertIsNone(luu_tru.doc_json(tep, "kênh"))
        luu_tru.ghi_json(tep, [], "kênh")
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), [])
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), [])

    def test_id_trung_thieu_hoac_la_khong_lam_hong_danh_sach(self):
        tep = self.thu_muc / "profiles.json"
        ds = [{"id": "a", "n": 1}, {"id": "a", "n": 2}, {"n": 3}, {"id": "co/gach", "n": 4}, "chuỗi", 5]
        luu_tru.ghi_json(tep, ds, "kênh")
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), ds)

    def test_chi_muc_kho_co_cot_loc(self):
        tep = self.thu_muc / "library" / "index.json"
        ds = [{"id": "s1", "platform": "Bilibili", "added_at": "2026-11-01T10:00:00", "flow": {"status": "done"}},
              {"id": "p1", "platform": "AutoReup", "product": {"source_id": "s1"}, "completed": True},
              {"id": "s2", "platform": "Douyin", "archived": {"reason": "x"}}]
        luu_tru.ghi_json(tep, ds, "chỉ mục kho")
        self.assertEqual(self.sql("SELECT khoa FROM ban_ghi WHERE nut='kho_chi_muc' AND thanh_pham=1 AND hoan_thanh=1"), [("p1",)])
        self.assertEqual(self.sql("SELECT khoa FROM ban_ghi WHERE nut='kho_chi_muc' AND quy_trinh='done'"), [("s1",)])
        self.assertEqual(self.sql("SELECT khoa FROM ban_ghi WHERE nut='kho_chi_muc' AND da_loai=1"), [("s2",)])
        self.assertEqual(self.sql("SELECT nen_tang FROM ban_ghi WHERE nut='kho_chi_muc' AND khoa='s1'"), [("Bilibili",)])

    def muc_kho_day_du(self, **them):
        m = {"id": "v1", "key": "bilibili:BV1", "url": "https://www.bilibili.com/video/BV1", "platform": "Bilibili", "title": "Tiêu đề có dấu",
             "channel": "Kênh A", "profile_id": "pf1", "duration": 125.5, "width": 1080, "height": 1920, "fps": 30, "size": 63000000, "ext": "mp4",
             "rel": "Bilibili/Kênh A/Tiêu đề có dấu (hình).mp4", "thumb_rel": "Bilibili/Kênh A/Tiêu đề có dấu (hình).jpg",
             "audio_rel": "Bilibili/Kênh A/Tiêu đề có dấu (tiếng).m4a", "added_at": "2026-11-01T10:00:00",
             "flow": {"status": "error", "attempts": 2, "at": "2026-11-02T08:00:00"}, "publish": {"status": "partial"}, "workflow_id": "w9",
             "completed_at": "2026-11-03T09:00:00"}
        m.update(them)
        return m

    def test_chi_muc_kho_tach_thuoc_tinh_va_trang_thai_ra_cot(self):
        tep = self.thu_muc / "library" / "index.json"
        sp = {"id": "p1", "key": "local:p1", "platform": "AutoReup", "title": "Thành phẩm", "product": {"workflow": "QT1", "source_id": "v1"}, "ext": "mp4"}
        ex = self.muc_kho_day_du(id="v2", key="bilibili:BV2", excluded={"at": "2026-11-04T01:00:00"})
        luu_tru.ghi_json(tep, [self.muc_kho_day_du(), sp, ex], "chỉ mục kho")
        cot = "video_key, tieu_de, kenh, profile_id, thoi_luong, rong, cao, fps, kich_thuoc, dinh_dang, duong_dan, anh_bia, tieng_rel, tach_hinh_tieng, " \
              "trang_thai_dang, quy_trinh_id, flow_lan_thu, flow_luc, hoan_thanh_luc"
        self.assertEqual(self.sql(f"SELECT {cot} FROM ban_ghi WHERE nut='kho_chi_muc' AND khoa='v1'"),
                         [("bilibili:BV1", "Tiêu đề có dấu", "Kênh A", "pf1", 125.5, 1080, 1920, 30.0, 63000000, "mp4", "Bilibili/Kênh A/Tiêu đề có dấu (hình).mp4",
                           "Bilibili/Kênh A/Tiêu đề có dấu (hình).jpg", "Bilibili/Kênh A/Tiêu đề có dấu (tiếng).m4a", 1, "partial", "w9", 2, "2026-11-02T08:00:00",
                           "2026-11-03T09:00:00")])
        self.assertEqual(self.sql("SELECT ten_quy_trinh, nguon_id, tach_hinh_tieng, duong_dan FROM ban_ghi WHERE khoa='p1'"), [("QT1", "v1", 0, None)])
        self.assertEqual(self.sql("SELECT khoa, loai_bo_luc FROM ban_ghi WHERE loai_bo_luc IS NOT NULL"), [("v2", "2026-11-04T01:00:00")])
        self.assertEqual(self.sql("SELECT khoa FROM ban_ghi WHERE nut='kho_chi_muc' AND video_key='bilibili:BV2'"), [("v2",)])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM ban_ghi WHERE nut='kho_chi_muc' AND cot_pb = ?", csdl_chinh.PB_COT), [(3,)])
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "chỉ mục kho")[0], self.muc_kho_day_du())     # cột thêm không làm đổi JSON

    def test_sua_muc_kho_thi_cot_doi_theo_va_nut_khac_khong_co_cot_kho(self):
        tep = self.thu_muc / "library" / "index.json"
        luu_tru.ghi_json(tep, [self.muc_kho_day_du()], "chỉ mục kho")
        luu_tru.ghi_json(tep, [self.muc_kho_day_du(publish={"status": "published"}, height=720, title="Tên mới")], "chỉ mục kho")
        self.assertEqual(self.sql("SELECT trang_thai_dang, cao, tieu_de FROM ban_ghi WHERE khoa='v1'"), [("published", 720, "Tên mới")])
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [{"id": "k1", "platform": "YouTube", "title": "không phải video"}], "kênh")
        self.assertEqual(self.sql("SELECT tieu_de, video_key, duong_dan FROM ban_ghi WHERE nut='profiles'"), [(None, None, None)])

    def test_gia_tri_la_khong_thanh_rac_trong_cot(self):
        tep = self.thu_muc / "library" / "index.json"
        luu_tru.ghi_json(tep, [self.muc_kho_day_du(duration="abc", width=True, height=None, fps=float("inf"), size="12", flow=[], publish="x", title="")], "chỉ mục kho")
        self.assertEqual(self.sql("SELECT thoi_luong, rong, cao, fps, kich_thuoc, flow_lan_thu, trang_thai_dang, tieu_de FROM ban_ghi WHERE khoa='v1'"),
                         [(None, None, None, None, 12, None, None, None)])

    def test_db_cu_khong_co_cot_moi_duoc_nang_cap_va_json_nguyen_ven(self):
        cu = self.thu_muc / "autoreup.db"
        db = sqlite3.connect(str(cu))
        db.executescript(csdl_chinh._LUOC_DO)                               # cấu trúc CŨ: chưa có cột thuộc tính
        db.execute("INSERT INTO nut (nut, kieu, phien_ban, co_du_lieu, nguon, sua_luc) VALUES ('kho_chi_muc','ds',3,1,'tep',0)")
        j = json.dumps(self.muc_kho_day_du(), ensure_ascii=False, separators=(",", ":"))
        db.execute("INSERT INTO ban_ghi (nut, khoa, q, j, nen_tang) VALUES ('kho_chi_muc','v1',0,?, 'Bilibili')", (j,))
        db.execute("INSERT INTO ban_ghi (nut, khoa, q, j) VALUES ('kho_chi_muc','hong',1,'không phải json')")
        db.commit()
        db.close()
        csdl_chinh.ket_noi().close()                                        # mở lần đầu: thêm cột + tính lại
        self.assertEqual(self.sql("SELECT tieu_de, cao, trang_thai_dang, cot_pb FROM ban_ghi WHERE khoa='v1'"), [("Tiêu đề có dấu", 1920, "partial", csdl_chinh.PB_COT)])
        self.assertEqual(self.sql("SELECT tieu_de, cot_pb FROM ban_ghi WHERE khoa='hong'"), [(None, csdl_chinh.PB_COT)])      # dòng hỏng không làm kẹt nâng cấp
        self.assertEqual(self.sql("SELECT j FROM ban_ghi WHERE khoa='v1'"), [(j,)])
        self.assertEqual(len(list((self.thu_muc / "backup").glob("truoc-cot-*.db"))), 1)               # có chép DB trước khi tính lại
        csdl_chinh._da_khoi_tao.clear()
        csdl_chinh.ket_noi().close()                                        # mở lại: không làm gì nữa, không chép thêm
        self.assertEqual(len(list((self.thu_muc / "backup").glob("truoc-cot-*.db"))), 1)

    def test_file_ngoai_danh_sach_va_thu_muc_khac_van_la_file_json(self):
        khac = self.thu_muc / "khac.json"
        luu_tru.ghi_json(khac, {"x": 1}, "khác")
        self.assertTrue(khac.is_file())
        tam = Path(tempfile.mkdtemp(prefix="csdl-tam-"))
        luu_tru.ghi_json(tam / "profiles.json", [{"id": "z"}], "kênh")               # cùng tên nhưng không ở data/: test ghi thư mục tạm không vào DB thật
        self.assertTrue((tam / "profiles.json").is_file())
        self.assertFalse((self.thu_muc / "autoreup.db").exists())

    def test_tat_bang_bien_moi_truong_thi_ve_file_json(self):
        with mock.patch.dict(os.environ, {"SQLITE_CHINH": "0"}):
            tep = self.thu_muc / "profiles.json"
            luu_tru.ghi_json(tep, [{"id": "a"}], "kênh")
            self.assertTrue(tep.is_file())
            self.assertIsNone(csdl_chinh.nut_cua(tep))
        self.assertFalse((self.thu_muc / "autoreup.db").exists())

    def test_ghi_sai_kieu_bao_loi_va_giu_ban_cu(self):
        tep = self.thu_muc / "profiles.json"
        luu_tru.ghi_json(tep, [{"id": "a"}], "kênh")
        with self.assertRaises(HTTPException):
            luu_tru.ghi_json(tep, {"khong": "phai danh sach"}, "kênh")
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), [{"id": "a"}])
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), [{"id": "a"}])

    def test_nhieu_luong_ghi_cung_luc_khong_mat_du_lieu(self):
        tep = self.thu_muc / "workflows.json"
        luu_tru.ghi_json(tep, [], "quy trình")

        def them(i):
            for j in range(5):
                with csdl_chinh._khoa_bo_nho:                                        # như các module thật: đọc-sửa-ghi dưới khoá của chúng
                    ds = luu_tru.doc_json(tep, "quy trình")
                    ds.append({"id": f"t{i}-{j}"})
                    luu_tru.ghi_json(tep, ds, "quy trình")
        cac_luong = [threading.Thread(target=them, args=(i,)) for i in range(4)]
        for t in cac_luong:
            t.start()
        for t in cac_luong:
            t.join()
        self.assertEqual(len(luu_tru.doc_json(tep, "quy trình")), 20)
        self.quen_bo_nho()
        self.assertEqual(len(luu_tru.doc_json(tep, "quy trình")), 20)


class ChuyenDuLieuCuTest(NenCsdl):
    def test_chuyen_tu_file_json_cu_giu_ban_goc_va_khong_xoa(self):
        tep = self.thu_muc / "profiles.json"
        ds = [{"id": "k1", "name": "Kênh 1"}]
        tep.write_text(json.dumps(ds, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), ds)
        self.assertFalse(tep.exists())                                              # đã dời đi
        truoc = self.thu_muc / "backup" / "truoc-sqlite"
        self.assertEqual(len(list(truoc.glob("profiles.json.*"))), 1)               # file cũ còn nguyên
        ban_chup = list(truoc.glob("profiles.*.json"))
        self.assertEqual(json.loads(ban_chup[0].read_text(encoding="utf-8")), ds)   # nguyên văn trước khi ghi
        self.assertEqual(self.sql("SELECT nguon FROM nut WHERE nut='profiles'"), [("tep",)])
        self.quen_bo_nho()
        self.assertEqual(luu_tru.doc_json(tep, "kênh"), ds)                         # lần sau đọc từ DB, không chuyển lại

    def test_file_cu_hong_thi_bao_loi_khong_ghi_de(self):
        tep = self.thu_muc / "workflows.json"
        tep.write_text("{ không phải json", encoding="utf-8")
        with self.assertRaises(HTTPException) as c:
            luu_tru.doc_json(tep, "quy trình")
        self.assertEqual(c.exception.status_code, 500)
        self.assertEqual(tep.read_text(encoding="utf-8"), "{ không phải json")     # file vẫn nguyên
        with self.assertRaises(HTTPException):
            luu_tru.ghi_json(tep, [], "quy trình")                                   # không cho ghi đè dữ liệu chưa chuyển được
        self.assertEqual(self.sql("SELECT COUNT(*) FROM nut WHERE nut='workflows'")[0][0], 0)

    def test_may_moi_khong_co_gi_thi_doc_ra_none(self):
        self.assertIsNone(luu_tru.doc_json(self.thu_muc / "studio.json", "studio"))
        self.assertEqual(self.sql("SELECT nguon, co_du_lieu FROM nut WHERE nut='studio'"), [("trong", 0)])


class ChuyenTuFirebaseTest(NenCsdl):
    def setUp(self):
        super().setUp()
        self.may_chu = FirebaseGia()
        threading.Thread(target=self.may_chu.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.env = mock.patch.dict(os.environ, {"FIREBASE_DB_URL": self.may_chu.url, "FIREBASE_SYNC": "1", "FIREBASE_PRIMARY": "1", "FIREBASE_ROOT": "kiem_tra"})
        self.env.start()
        a, b = {"id": "a", "name": "Kênh A", "rong": []}, {"id": "b", "name": "Kênh B"}
        self.may_chu.cay["kiem_tra"] = {
            "v2": {"profiles": {"info": {"n": 2, "ver": 2, "updated_at": 1}, "items": {
                "a": {"j": json.dumps(a, ensure_ascii=False), "q": 1000}, "b": {"j": json.dumps(b, ensure_ascii=False), "q": 2000}}}},
            "schedule": {"json": json.dumps({"auto": {"enabled": False}}), "updated_at": 5},
        }
        self.profiles = [a, b]

    def tearDown(self):
        self.env.stop()
        self.may_chu.shutdown()
        self.may_chu.server_close()
        super().tearDown()

    def test_chuyen_ca_cau_truc_v2_va_khoi_va_khong_ghi_gi_len_firebase(self):
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), self.profiles)
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "schedule.json", "lịch"), {"auto": {"enabled": False}})
        self.assertEqual(self.sql("SELECT nguon FROM nut ORDER BY nut"), [("firebase",), ("firebase",)])
        luu_tru.ghi_json(self.thu_muc / "profiles.json", self.profiles + [{"id": "c"}], "kênh")   # ghi mới chỉ vào SQLite
        self.assertEqual(self.may_chu.than, [])                                     # Firebase chỉ bị ĐỌC, không bị ghi/xoá
        self.assertEqual(len(self.may_chu.cay["kiem_tra"]["v2"]["profiles"]["items"]), 2)
        self.assertEqual(fb._cau_hinh(), None)                                      # và Firebase không còn là nguồn chính
        self.assertEqual(len(list((self.thu_muc / "backup" / "truoc-sqlite").glob("profiles.*.json"))), 1)

    def test_firebase_trong_thi_dung_file_cu_neu_con(self):
        (self.thu_muc / "workflows.json").write_text(json.dumps([{"id": "w"}]), encoding="utf-8")
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "workflows.json", "quy trình"), [{"id": "w"}])
        self.assertEqual(self.sql("SELECT nguon FROM nut WHERE nut='workflows'"), [("tep",)])

    def test_khong_voi_toi_firebase_thi_503_khong_coi_la_trong_roi_chuyen_duoc_khi_co_mang(self):
        self.may_chu.loi = 500
        with self.assertRaises(HTTPException) as c:
            luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh")
        self.assertEqual(c.exception.status_code, 503)
        with self.assertRaises(HTTPException):
            luu_tru.ghi_json(self.thu_muc / "profiles.json", [], "kênh")             # không ghi mù, nếu không sẽ đè dữ liệu thật bằng rỗng
        self.assertEqual(self.sql("SELECT COUNT(*) FROM nut WHERE nut='profiles'")[0][0], 0)
        self.may_chu.loi = None
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), self.profiles)

    def test_khoi_dong_nap_du_sau_nut_va_dung_o_loi(self):
        kq = csdl_chinh.khoi_dong()
        self.assertEqual(kq["nap"], list(csdl_chinh.TAT_CA_NUT))
        self.assertIsNone(kq["loi"])
        self.assertEqual(csdl_chinh.thong_tin()["nodes"]["profiles"]["so_ban_ghi"], 2)
        self.quen_bo_nho()
        self.may_chu.loi = 500                                                      # đã chuyển rồi: mất mạng cũng không sao
        self.assertIsNone(csdl_chinh.khoi_dong()["loi"])
        self.assertEqual(luu_tru.doc_json(self.thu_muc / "profiles.json", "kênh"), self.profiles)


class SaoLuuTest(NenCsdl):
    def test_sao_luu_la_mot_db_doc_duoc_va_giu_toi_da_7_ban(self):
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [{"id": "a"}], "kênh")
        kq = csdl_chinh.sao_luu()
        db = sqlite3.connect(str(self.thu_muc / "backup" / kq["file"]))
        try:
            self.assertEqual(db.execute("SELECT khoa FROM ban_ghi WHERE nut='profiles'").fetchall(), [("a",)])
        finally:
            db.close()
        for ngay in range(10, 20):
            csdl_chinh.sao_luu(f"autoreup-202601{ngay}.db")
        self.assertEqual(len(csdl_chinh.liet_ke_sao_luu()), csdl_chinh.SO_BAN_SAO_LUU)
        with self.assertRaises(HTTPException):
            csdl_chinh.sao_luu("../x.db")

    def test_thong_tin(self):
        luu_tru.ghi_json(self.thu_muc / "library" / "index.json", [{"id": "a"}, {"id": "b"}], "chỉ mục")
        tt = csdl_chinh.thong_tin()
        self.assertTrue(tt["enabled"])
        self.assertEqual(tt["nodes"]["kho_chi_muc"]["so_ban_ghi"], 2)
        self.assertGreater(tt["bytes"], 0)


if __name__ == "__main__":
    unittest.main()
