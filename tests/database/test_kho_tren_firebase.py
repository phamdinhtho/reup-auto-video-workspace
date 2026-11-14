"""Các tính năng của Kho khi CHỈ MỤC KHO NẰM TRÊN FIREBASE (chế độ chính): chạy lại toàn bộ test "dọn Hoàn thành" trên Firebase giả,
vì mọi test cũ chạy trên file chỉ mục cục bộ nên không phủ đường này. Không gọi Firebase thật."""

import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.database import dong_bo_firebase as fb
from backend.kho_video.services import kho as lib
from tests.database.test_dong_bo_firebase import FirebaseGia
from tests.kho_video.test_don_hoan_thanh import CleanCompletedTest


class KhoTrenFirebaseMixin:
    """Dựng Kho tạm có chỉ mục do Firebase giả giữ. Dùng thay `setUp`/`tearDown` của test Kho thường."""

    def dung_kho_firebase(self):
        self.may_chu = FirebaseGia()
        threading.Thread(target=self.may_chu.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "library"            # phải là <data>/library thì `dong_bo_firebase` mới nhận là chỉ mục Kho
        self.root.mkdir()
        self._patches = [
            mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
            mock.patch.object(lib, "_index_cache", None),
            mock.patch.multiple(fb, THU_MUC_DU_LIEU=self.base, TRE_GHI_CHINH=0.05, HAN_CHO_NAP=2),
            mock.patch.dict(os.environ, {"FIREBASE_DB_URL": self.may_chu.url, "FIREBASE_SYNC": "1", "SQLITE_CHINH": "0", "FIREBASE_PRIMARY": "1", "FIREBASE_ROOT": "kiem_tra"}),
        ]
        for p in self._patches:
            p.start()
        os.environ.pop("LIBRARY_DIR", None)
        with fb._dieu_kien:
            fb._cho.clear()
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()

    def don_kho_firebase(self):
        with fb._dieu_kien:
            fb._cho.clear()
        han = time.time() + 5
        while fb._dang_gui and time.time() < han:
            time.sleep(0.02)
        for p in reversed(self._patches):
            p.stop()
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()
        self.may_chu.shutdown()
        self.may_chu.server_close()
        self._tmp.cleanup()

    def chi_muc_tren_mang(self, doi=lambda items: True, giay=5):
        """Chỉ mục như đang nằm trên Firebase (đợi hàng đợi nền gửi xong)."""
        han = time.time() + giay
        while time.time() < han:
            items = self.may_chu.doc_nut("kiem_tra", "kho_chi_muc")
            if items is not None and doi(items):
                return items
            time.sleep(0.03)
        return None


class DonHoanThanhTrenFirebaseTest(KhoTrenFirebaseMixin, CleanCompletedTest):
    """Chạy lại MỌI test dọn Hoàn thành hiện có, nhưng chỉ mục nằm trên Firebase."""

    def setUp(self):
        self.dung_kho_firebase()

    def tearDown(self):
        self.don_kho_firebase()

    def test_khong_sinh_file_chi_muc_tren_may(self):
        lib._save_index([self._source(), self._product("p1")])
        lib.clean_completed(["s1"])
        self.assertFalse((self.root / "index.json").exists())
        self.assertFalse((self.root / "index.json.tmp").exists())

    def test_ban_tren_firebase_phan_anh_dung_ket_qua_don(self):
        lib._save_index([self._source(), self._product("p1"), self._product("p2")])
        lib.clean_completed(["s1"])
        items = self.chi_muc_tren_mang(lambda it: len(it) == 1 and "archived" in it[0])
        self.assertIsNotNone(items, "bản trên Firebase phải thành: chỉ còn hồ sơ video gốc đã dọn")
        goc = items[0]
        self.assertEqual(goc["id"], "s1")
        self.assertTrue(goc["completed"])
        self.assertEqual(goc["archived"]["reason"], "Hoàn thành")
        self.assertNotIn("p1", json.dumps(items))

    def test_sau_khi_don_van_nhan_ra_video_de_lich_khong_luu_lai(self):
        lib._save_index([self._source(), self._product("p1")])
        lib.clean_completed(["s1"])
        self.assertIsNotNone(lib.find_by_key(lib.video_key("https://youtu.be/abc12345678")))   # crawl/lưu link nhận ra video đã có
        self.assertEqual(lib.check_urls(["https://youtu.be/abc12345678"]), {"https://youtu.be/abc12345678": "s1"})

    def test_khoi_dong_lai_van_con_ho_so_da_don_vi_chi_muc_o_tren_firebase(self):
        lib._save_index([self._source(), self._product("p1")])
        lib.clean_completed(["s1"])
        self.assertIsNotNone(self.chi_muc_tren_mang(lambda it: len(it) == 1))
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()                     # như tiến trình mới: bộ nhớ trống, nạp lại từ Firebase
        fb._da_gui.clear()
        lib._index_cache = None
        muc = lib.get_item("s1")
        self.assertTrue(muc["archived"] and muc["completed"])
        self.assertIsNone(lib.get_item("p1"))


if __name__ == "__main__":
    unittest.main()
