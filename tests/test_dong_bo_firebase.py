"""Đồng bộ Firebase: dùng một Realtime Database GIẢ chạy trên cổng cục bộ, không bao giờ gọi Firebase thật."""

import http.server
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.he_thong.services import dong_bo_firebase as fb
from backend.he_thong.services import luu_tru


class FirebaseGia(http.server.ThreadingHTTPServer):
    """Chỉ đủ cho GET/PUT/PATCH `<đường dẫn>.json` trên một cây dict, giống hành vi Realtime Database."""

    def __init__(self):
        self.cay: dict = {}
        self.yeu_cau: list = []
        self.than: list = []               # (phương thức, đường dẫn, nội dung) của mọi lệnh ghi
        self.loi = None   # đặt mã HTTP để mọi lời gọi trả lỗi đó
        super().__init__(("127.0.0.1", 0), self._xu_ly())

    def _xu_ly(self):
        may_chu = self

        class XuLy(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _duong(self):
                return [p for p in self.path.split("?")[0][:-5].split("/") if p]

            def _tra(self, ma, du_lieu):
                than = json.dumps(du_lieu).encode()
                self.send_response(ma)
                self.send_header("Content-Length", str(len(than)))
                self.end_headers()
                self.wfile.write(than)

            def _than(self):
                return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")

            def do_GET(self):
                may_chu.yeu_cau.append(("GET", self.path))
                if may_chu.loi:
                    return self._tra(may_chu.loi, {"error": "gia"})
                nut = may_chu.cay
                for p in self._duong():
                    nut = nut.get(p) if isinstance(nut, dict) else None
                self._tra(200, nut)

            def _dat(self, duong, gia_tri):
                if gia_tri is None:            # như Realtime Database thật: null = xoá nút, nút cha rỗng thì biến mất
                    cha, nut = [may_chu.cay], may_chu.cay
                    for p in duong[:-1]:
                        nut = nut.get(p) if isinstance(nut, dict) else None
                        if nut is None:
                            return
                        cha.append(nut)
                    if isinstance(nut, dict):
                        nut.pop(duong[-1], None)
                    for i in range(len(duong) - 1, 0, -1):
                        if isinstance(cha[i], dict) and not cha[i]:
                            cha[i - 1].pop(duong[i - 1], None)
                    return
                nut = may_chu.cay
                for p in duong[:-1]:
                    nut = nut.setdefault(p, {})
                nut[duong[-1]] = gia_tri

            def do_PUT(self):
                may_chu.yeu_cau.append(("PUT", self.path))
                than = self._than()   # luôn đọc hết body trước khi trả lời, nếu không client bị treo tới hết giờ
                if may_chu.loi:
                    return self._tra(may_chu.loi, {"error": "gia"})
                may_chu.than.append(("PUT", self.path, than))
                self._dat(self._duong(), than)
                self._tra(200, None)

            def do_PATCH(self):
                may_chu.yeu_cau.append(("PATCH", self.path))
                than = self._than()
                if may_chu.loi:
                    return self._tra(may_chu.loi, {"error": "gia"})
                may_chu.than.append(("PATCH", self.path, than))
                for khoa, gia_tri in than.items():
                    self._dat(self._duong() + khoa.split("/"), gia_tri)
                self._tra(200, None)

        return XuLy

    def doc_nut(self, goc: str, nut: str):
        """Nội dung một nút như AutoReup nạp lại: cấu trúc v2 (mỗi bản ghi một nút, sắp theo q) nếu đã có `info`, không thì nút khối cũ."""
        cay = self.cay.get(goc, {})
        v2 = (cay.get("v2") or {}).get(nut)
        if isinstance(v2, dict) and isinstance(v2.get("info"), dict):
            cac_muc = sorted((v2.get("items") or {}).items(), key=lambda kv: (kv[1]["q"], kv[0]))
            return [json.loads(v["j"]) for _, v in cac_muc]
        node = cay.get(nut)
        return json.loads(node["json"]) if isinstance(node, dict) and "json" in node else None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class DongBoFirebaseTest(unittest.TestCase):
    def setUp(self):
        self.may_chu = FirebaseGia()
        threading.Thread(target=self.may_chu.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.thu_muc = Path(tempfile.mkdtemp(prefix="fb-test-"))
        (self.thu_muc / "library").mkdir()
        self.mvp = mock.patch.multiple(fb, THU_MUC_DU_LIEU=self.thu_muc, TRE_GHI=0.05)
        self.mvp.start()
        self.env = mock.patch.dict(os.environ, {"FIREBASE_DB_URL": self.may_chu.url, "FIREBASE_SYNC": "1", "SQLITE_CHINH": "0", "FIREBASE_ROOT": "kiem_tra"}, clear=False)
        self.env.start()
        os.environ.pop("LIBRARY_DIR", None)
        with fb._dieu_kien:
            fb._cho.clear()

    def tearDown(self):
        with fb._dieu_kien:
            fb._cho.clear()   # bỏ hàng thử lại; chỉ chờ lần gửi đang chạy dở kết thúc trước khi đóng máy chủ giả
        self.cho(lambda: not fb._dang_gui)
        self.env.stop()
        self.mvp.stop()
        self.may_chu.shutdown()
        self.may_chu.server_close()   # đóng hẳn cổng: nếu chỉ shutdown() thì luồng ghi toàn cục của test sau bị treo tới hết giờ

    def cho(self, dieu_kien, giay=5):
        han = time.time() + giay
        while time.time() < han:
            if dieu_kien():
                return True
            time.sleep(0.02)
        return False

    def test_tat_mac_dinh_khi_khong_cau_hinh(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FIREBASE_DB_URL")
            self.assertFalse(fb.dang_bat())
            self.assertEqual(fb.trang_thai(), {"enabled": False})

    def test_tat_hang_bang_firebase_sync_0(self):
        with mock.patch.dict(os.environ, {"FIREBASE_SYNC": "0"}):
            self.assertFalse(fb.dang_bat())

    def test_chi_nhan_dia_chi_firebase_hoac_cuc_bo(self):
        for dia_chi in ("https://evil.example.com", "http://example.com:80", "ftp://x.firebaseio.com", "https://user:pw@a.firebasedatabase.app",
                        "https://a.firebasedatabase.app/duong/dan", "http://192.168.1.5:9000"):
            with mock.patch.dict(os.environ, {"FIREBASE_DB_URL": dia_chi}):
                self.assertFalse(fb.dang_bat(), dia_chi)
        for dia_chi in ("https://phong-khap-default-rtdb.asia-southeast1.firebasedatabase.app/", "https://x.firebaseio.com"):
            with mock.patch.dict(os.environ, {"FIREBASE_DB_URL": dia_chi}):
                self.assertTrue(fb.dang_bat(), dia_chi)

    def test_goc_khong_hop_le_thi_tat(self):
        with mock.patch.dict(os.environ, {"FIREBASE_ROOT": "a/b"}):
            self.assertFalse(fb.dang_bat())

    def test_ghi_file_trong_danh_sach_trang_duoc_day_len_nguyen_van(self):
        du_lieu = [{"id": "a", "ten": "Kênh có dấu", "rong": [], "khong": None}]
        luu_tru.ghi_json(self.thu_muc / "profiles.json", du_lieu, "kênh")
        self.assertTrue(self.cho(lambda: "profiles" in self.may_chu.cay.get("kiem_tra", {})))
        nut = self.may_chu.cay["kiem_tra"]["profiles"]
        self.assertEqual(json.loads(nut["json"]), du_lieu)   # mảng rỗng và null không bị Firebase làm rơi vì lưu dạng chuỗi
        meta = self.may_chu.cay["kiem_tra"]["_meta"]["profiles"]
        self.assertEqual(meta["updated_at"], nut["updated_at"])
        self.assertNotIn("json", meta)
        self.assertEqual(fb.trang_thai()["pushes"] >= 1, True)

    def test_chi_muc_kho_duoc_dong_bo(self):
        luu_tru.ghi_json(self.thu_muc / "library" / "index.json", [{"id": "x"}], "chỉ mục")
        self.assertTrue(self.cho(lambda: "kho_chi_muc" in self.may_chu.cay.get("kiem_tra", {})))

    def test_file_nhay_cam_hoac_ngoai_danh_sach_khong_bao_gio_duoc_gui(self):
        for ten in ("translate.json", "webchat.json", "geminiweb.json", "metaweb.json", "bilibili.json", "snapwc.json"):
            luu_tru.ghi_json(self.thu_muc / ten, {"khoa": "bi-mat"}, "x")
        luu_tru.ghi_json(self.thu_muc / "profiles.json", [], "kênh")
        self.assertTrue(self.cho(lambda: "profiles" in self.may_chu.cay.get("kiem_tra", {})))
        time.sleep(0.3)
        self.assertEqual(set(self.may_chu.cay["kiem_tra"]) - {"_meta"}, {"profiles"})
        self.assertNotIn("bi-mat", json.dumps(self.may_chu.cay))

    def test_file_ngoai_thu_muc_data_khong_bi_gui(self):
        khac = Path(tempfile.mkdtemp(prefix="fb-khac-"))
        luu_tru.ghi_json(khac / "profiles.json", [1], "kênh")
        time.sleep(0.3)
        self.assertEqual(self.may_chu.cay, {})
        self.assertEqual(fb.trang_thai()["pending"], [])

    def test_ghi_lien_tuc_duoc_gop_thanh_it_lan_gui(self):
        with mock.patch.object(fb, "TRE_GHI", 0.3):
            for i in range(20):
                luu_tru.ghi_json(self.thu_muc / "workflows.json", [{"i": i}], "quy trình")
            self.assertTrue(self.cho(lambda: "workflows" in self.may_chu.cay.get("kiem_tra", {})))
            time.sleep(0.5)
        so_lan = sum(1 for p, d in self.may_chu.yeu_cau if p == "PATCH")
        self.assertLessEqual(so_lan, 3)
        self.assertEqual(json.loads(self.may_chu.cay["kiem_tra"]["workflows"]["json"]), [{"i": 19}])   # luôn là bản mới nhất trên đĩa

    def test_loi_mang_khong_lam_hong_viec_luu_file_cuc_bo(self):
        self.may_chu.loi = 500
        luu_tru.ghi_json(self.thu_muc / "schedule.json", {"auto": True}, "lịch")
        self.assertEqual(json.loads((self.thu_muc / "schedule.json").read_text(encoding="utf-8")), {"auto": True})
        self.assertTrue(self.cho(lambda: fb.trang_thai()["error"]))
        self.assertIn("500", fb.trang_thai()["error"])
        self.may_chu.loi = None

    def test_hong_hook_khong_lam_hong_ghi_file(self):
        with mock.patch.object(fb, "_xep_hang", side_effect=RuntimeError("hỏng")), self.assertLogs("autoreup.firebase", "ERROR"):
            luu_tru.ghi_json(self.thu_muc / "profiles.json", [], "kênh")
        self.assertTrue((self.thu_muc / "profiles.json").is_file())

    def test_khong_day_file_hong_len(self):
        (self.thu_muc / "profiles.json").write_text("{khong phai json", encoding="utf-8")
        with self.assertRaises(ValueError):
            fb._day_len(fb._cau_hinh(), "profiles", self.thu_muc / "profiles.json")
        self.assertEqual(self.may_chu.cay, {})

    def test_khoi_dong_firebase_trong_thi_day_file_dang_co_len(self):
        (self.thu_muc / "profiles.json").write_text('[{"id":"a"}]', encoding="utf-8")
        ket_qua = fb.keo_ve_khi_khoi_dong()
        self.assertEqual(ket_qua["day_len"], ["profiles"])
        self.assertTrue(self.cho(lambda: "profiles" in self.may_chu.cay.get("kiem_tra", {})))

    def _dat_tren_mang(self, nut, van_ban, lui_giay=0):
        moc = int((time.time() - lui_giay) * 1000)
        self.may_chu.cay.setdefault("kiem_tra", {}).setdefault("_meta", {})[nut] = {"updated_at": moc, "may": "may-khac", "bytes": len(van_ban)}
        self.may_chu.cay["kiem_tra"][nut] = {"json": van_ban, "updated_at": moc, "may": "may-khac", "bytes": len(van_ban)}

    def test_khoi_dong_ban_tren_mang_moi_hon_thi_keo_ve_va_giu_ban_cu(self):
        file = self.thu_muc / "profiles.json"
        file.write_text('[{"id":"cu"}]', encoding="utf-8")
        os.utime(file, (time.time() - 3600, time.time() - 3600))
        self._dat_tren_mang("profiles", '[{"id":"moi"}]')
        ket_qua = fb.keo_ve_khi_khoi_dong()
        self.assertEqual(ket_qua["keo_ve"], ["profiles"])
        self.assertEqual(json.loads(file.read_text(encoding="utf-8")), [{"id": "moi"}])
        self.assertEqual(json.loads((self.thu_muc / "profiles.json.truoc-firebase").read_text(encoding="utf-8")), [{"id": "cu"}])

    def test_khoi_dong_chua_co_file_cuc_bo_thi_keo_ve(self):
        self._dat_tren_mang("workflows", '[{"id":"w"}]', lui_giay=10)
        fb.keo_ve_khi_khoi_dong()
        self.assertEqual(json.loads((self.thu_muc / "workflows.json").read_text(encoding="utf-8")), [{"id": "w"}])

    def test_khoi_dong_ban_cuc_bo_moi_hon_thi_day_len_khong_keo_ve(self):
        file = self.thu_muc / "schedule.json"
        file.write_text('{"auto": false}', encoding="utf-8")
        self._dat_tren_mang("schedule", '{"auto": true}', lui_giay=3600)
        ket_qua = fb.keo_ve_khi_khoi_dong()
        self.assertEqual(ket_qua["day_len"], ["schedule"])
        self.assertEqual(ket_qua["keo_ve"], [])
        self.assertEqual(file.read_text(encoding="utf-8"), '{"auto": false}')

    def test_khoi_dong_ban_giong_nhau_thi_khong_doi_gi(self):
        file = self.thu_muc / "studio.json"
        file.write_text('{"a": 1}', encoding="utf-8")
        self._dat_tren_mang("studio", '{"a": 1}', lui_giay=0)
        os.utime(file, (time.time() - 100, time.time() - 100))
        ket_qua = fb.keo_ve_khi_khoi_dong()
        self.assertEqual(ket_qua["keo_ve"], [])
        self.assertFalse((self.thu_muc / "studio.json.truoc-firebase").exists())

    def test_khoi_dong_bo_qua_ban_tren_mang_hong(self):
        self._dat_tren_mang("profiles", "{khong json", lui_giay=0)
        with self.assertLogs("autoreup.firebase", "WARNING"):
            ket_qua = fb.keo_ve_khi_khoi_dong()
        self.assertEqual(ket_qua["keo_ve"], [])
        self.assertFalse((self.thu_muc / "profiles.json").exists())

    def test_khoi_dong_mat_mang_thi_dung_ngay_khong_nem_loi(self):
        self.may_chu.loi = 503
        with self.assertLogs("autoreup.firebase", "WARNING"):
            ket_qua = fb.keo_ve_khi_khoi_dong()
        self.assertIn("503", ket_qua["loi"])
        self.assertEqual(sum(1 for p, d in self.may_chu.yeu_cau if p == "GET"), 1)   # dừng ở lời gọi đầu, không thử tiếp từng nút
        self.may_chu.loi = None

    def test_day_tat_ca_chi_gui_file_dang_co(self):
        (self.thu_muc / "profiles.json").write_text("[]", encoding="utf-8")
        (self.thu_muc / "library" / "index.json").write_text("[]", encoding="utf-8")
        self.assertEqual(fb.day_tat_ca(), 2)
        self.assertTrue(self.cho(lambda: {"profiles", "kho_chi_muc"} <= set(self.may_chu.cay.get("kiem_tra", {}))))

    def test_trang_thai_khong_lo_dia_chi_day_du(self):
        trang_thai = fb.trang_thai()
        self.assertTrue(trang_thai["enabled"])
        self.assertEqual(trang_thai["host"], "127.0.0.1")
        self.assertNotIn("url", trang_thai)


if __name__ == "__main__":
    unittest.main()
