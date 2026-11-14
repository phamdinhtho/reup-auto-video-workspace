"""Loại bỏ video khỏi Kho: không xử lý, và lịch / quét kênh / lưu link không bao giờ lưu lại. Chạy ở cả hai chế độ lưu chỉ mục
(file cục bộ và Firebase giả) trên thư mục Kho tạm, không đụng dữ liệu thật."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.models.kho import LibraryExclude
from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib
from backend.kho_video.services import luu_vao_kho
from backend.tu_dong_hoa.services import quy_trinh
from tests.database.test_kho_tren_firebase import KhoTrenFirebaseMixin

URL = "https://youtu.be/abc12345678"


class DungKho:
    """Bộ dựng mục Kho mẫu (giống test dọn Hoàn thành)."""

    def _file(self, rel, data=b"x" * 100):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return rel

    def _source(self, i="s1", url=URL, **extra):
        item = {"id": i, "key": lib.video_key(url), "url": url, "title": f"Gốc {i}", "channel": "Kênh A", "platform": "YouTube",
                "rel": self._file(f"YouTube/Kenh/{i}.mp4"), "ext": "mp4", "added_at": "2026-10-01T10:00:00", "size": 100,
                "audio_rel": self._file(f"YouTube/Kenh/{i}.m4a"), "audio_ext": "m4a",
                "thumb_rel": self._file(f"YouTube/Kenh/{i}.jpg"), "thumb_vi_rel": self._file(f"YouTube/Kenh/{i}.vi.jpg"),
                "srt_rel": self._file(f"YouTube/Kenh/{i}.srt"), "cues_rel": self._file(f"YouTube/Kenh/{i}.cues.json"),
                "tr_rel": self._file(f"YouTube/Kenh/{i}.tr.json"), "scan_rel": self._file(f"YouTube/Kenh/{i}.chu.json"),
                "voice_rel": f"YouTube/Kenh/{i}.voice", "stages": {"download": {"status": "success"}}, "edit": {"count": 1}}
        self._file(f"YouTube/Kenh/{i}.voice/vi.mp3")
        item.update(extra)
        return item

    def _product(self, i, source_id="s1"):
        return {"id": i, "key": f"local:{i}", "url": "", "title": f"Thành phẩm {i}", "platform": "AutoReup", "ext": "mp4",
                "rel": self._file(f"AutoReup/Thanh pham/{i}.mp4"), "added_at": "2026-10-02T10:00:00", "size": 100,
                "product": {"workflow": "W", "source_id": source_id}}

    def _co(self, rel):
        return (self.root / rel).exists()


class LoaiBoCoBan:
    """Các test dùng chung; lớp con quyết định chế độ lưu chỉ mục."""

    def test_xoa_file_va_du_lieu_suy_ra_nhung_giu_ho_so_va_anh_bia(self):
        lib._save_index([self._source()])
        out = lib.exclude_items(["s1"])
        self.assertEqual((out["excluded"], out["skipped"]), (1, []))
        self.assertGreater(out["freed"], 0)
        for rel in ("s1.mp4", "s1.m4a", "s1.vi.jpg", "s1.srt", "s1.cues.json", "s1.tr.json", "s1.chu.json", "s1.voice/vi.mp3"):
            self.assertFalse(self._co("YouTube/Kenh/" + rel), rel)
        self.assertTrue(self._co("YouTube/Kenh/s1.jpg"))               # ảnh bìa gốc còn để nhận ra video ở tab Loại bỏ
        muc = lib.get_item("s1")
        self.assertEqual(muc["title"], "Gốc s1")
        self.assertEqual(muc["url"], URL)
        self.assertEqual(muc["archived"]["reason"], "Loại bỏ")
        self.assertTrue(muc["excluded"]["at"])
        self.assertEqual(muc["size"], 0)
        for khoa in ("cues_rel", "tr_rel", "voice_rel", "stages", "edit", "flow"):
            self.assertNotIn(khoa, muc)

    def test_public_item_bao_excluded_va_missing(self):
        lib._save_index([self._source()])
        lib.exclude_items(["s1"])
        pub = lib.public_item(lib.get_item("s1"))
        self.assertTrue(pub["excluded"])
        self.assertTrue(pub["missing"])
        self.assertTrue(pub["archived"])
        self.assertTrue(pub["excluded_at"])
        self.assertFalse(lib.public_item(self._source("s2", "https://youtu.be/zzzzzzzzzzz"))["excluded"])

    def test_lich_va_luu_link_nhan_ra_video_da_loai_bo_de_khong_luu_lai(self):
        lib._save_index([self._source()])
        lib.exclude_items(["s1"])
        self.assertIsNotNone(lib.find_by_key(lib.video_key(URL)))                 # quét kênh / quy trình theo lịch bỏ qua video đã có
        self.assertEqual(lib.check_urls([URL]), {URL: "s1"})
        with mock.patch.object(luu_vao_kho, "_check_link", return_value=("YouTube", lib.video_key(URL))):
            kq = luu_vao_kho.start_batch([URL])
        ban_ghi = kq["results"][0] if isinstance(kq, dict) else kq[0]
        self.assertEqual(ban_ghi["status"], "exists")
        self.assertTrue(ban_ghi["excluded"])                                      # giao diện nói rõ "đã bị loại bỏ" thay vì "đã có"
        with mock.patch.object(luu_vao_kho, "_check_link", return_value=("YouTube", lib.video_key(URL))):
            ket_qua = luu_vao_kho.start_save(URL)
        self.assertEqual(ket_qua["status"], "exists")
        self.assertTrue(ket_qua["item"]["excluded"])

    def test_quy_trinh_theo_lich_khong_chon_video_da_loai_bo(self):
        lib._save_index([self._source("s1"), self._source("s2", "https://youtu.be/zzzzzzzzzzz")])
        truoc = {i["id"] for i in quy_trinh._eligible_items([])}        # [] = mọi nguồn: đúng hàm lịch dùng để chọn video chưa xử lý
        lib.exclude_items(["s1"])
        sau = {i["id"] for i in quy_trinh._eligible_items([])}
        self.assertEqual(truoc, {"s1", "s2"})
        self.assertEqual(sau, {"s2"})                                   # video đã loại bỏ không bao giờ được lịch lấy ra xử lý

    def test_khong_loai_bo_duoc_thanh_pham_video_dang_chay_video_da_co_thanh_pham_hoac_ma_la(self):
        lib._save_index([self._source("s1"), self._source("s2", "https://youtu.be/bbbbbbbbbbb", flow={"status": "running", "job_id": "j"}),
                         self._source("s3", "https://youtu.be/ccccccccccc"), self._product("p1", "s3"), self._product("p2", "khac")])
        out = lib.exclude_items(["p2", "s2", "s3", "khong-co"])
        self.assertEqual(out["excluded"], 0)
        ly_do = {x["id"]: x["reason"] for x in out["skipped"]}
        self.assertIn("Thành phẩm", ly_do["p2"])
        self.assertIn("đang được xử lý", ly_do["s2"])
        self.assertIn("thành phẩm", ly_do["s3"])
        self.assertIn("Không thấy", ly_do["khong-co"])
        self.assertTrue(self._co("YouTube/Kenh/s2.mp4"))                         # không bị xoá nhầm
        self.assertTrue(self._co("YouTube/Kenh/s3.mp4"))

    def test_loai_bo_hai_lan_khong_lam_gi_them(self):
        lib._save_index([self._source()])
        lib.exclude_items(["s1"])
        out = lib.exclude_items(["s1"])
        self.assertEqual(out["excluded"], 0)
        self.assertIn("rồi", out["skipped"][0]["reason"])

    def test_loai_bo_hang_loat_va_bo_qua_id_trung(self):
        lib._save_index([self._source("s1"), self._source("s2", "https://youtu.be/bbbbbbbbbbb"), self._source("s3", "https://youtu.be/ccccccccccc")])
        out = lib.exclude_items(["s1", "s2", "s1"])
        self.assertEqual(out["excluded"], 2)
        self.assertFalse(lib.get_item("s3").get("excluded"))
        self.assertTrue(self._co("YouTube/Kenh/s3.mp4"))

    def test_video_da_xu_ly_loi_van_loai_bo_duoc_va_xoa_dau_loi(self):
        lib._save_index([self._source(flow={"status": "error", "error": "Lỗi nhận dạng", "attempts": 2})])
        self.assertEqual(lib.exclude_items(["s1"])["excluded"], 1)
        self.assertNotIn("flow", lib.get_item("s1"))

    def test_khoi_phuc_xoa_ho_so_de_lich_co_the_luu_lai(self):
        lib._save_index([self._source()])
        lib.exclude_items(["s1"])
        out = lib.restore_excluded(["s1"])
        self.assertEqual((out["restored"], out["skipped"]), (1, []))
        self.assertIsNone(lib.get_item("s1"))
        self.assertIsNone(lib.find_by_key(lib.video_key(URL)))                    # không còn dấu: lần quét / lưu kế tiếp lưu lại được

    def test_khoi_phuc_chi_nhan_muc_dang_loai_bo(self):
        lib._save_index([self._source()])
        out = lib.restore_excluded(["s1", "khong-co"])
        self.assertEqual(out["restored"], 0)
        self.assertEqual(len(out["skipped"]), 2)
        self.assertIsNotNone(lib.get_item("s1"))                                  # video bình thường không bị xoá nhầm
        self.assertTrue(self._co("YouTube/Kenh/s1.mp4"))

    def test_route_loai_bo_va_khoi_phuc(self):
        lib._save_index([self._source()])
        kq = asyncio.run(route.loai_bo_cac_muc(LibraryExclude(item_ids=["s1"])))
        self.assertEqual(kq["excluded"], 1)
        kq = asyncio.run(route.khoi_phuc_cac_muc_loai_bo(LibraryExclude(item_ids=["s1"])))
        self.assertEqual(kq["restored"], 1)

    def test_mo_hinh_yeu_cau_gioi_han_so_luong(self):
        with self.assertRaises(Exception):
            LibraryExclude(item_ids=[])
        with self.assertRaises(Exception):
            LibraryExclude(item_ids=["a"] * 501)


class LoaiBoFileCucBoTest(DungKho, LoaiBoCoBan, unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class LoaiBoTrenFirebaseTest(KhoTrenFirebaseMixin, DungKho, LoaiBoCoBan, unittest.TestCase):
    def setUp(self):
        self.dung_kho_firebase()

    def tearDown(self):
        self.don_kho_firebase()

    def test_ban_tren_firebase_giu_dau_loai_bo_de_may_khac_hay_lan_khoi_dong_sau_van_thay(self):
        lib._save_index([self._source()])
        lib.exclude_items(["s1"])
        items = self.chi_muc_tren_mang(lambda it: len(it) == 1 and "excluded" in it[0])
        self.assertIsNotNone(items)
        self.assertEqual(items[0]["archived"]["reason"], "Loại bỏ")
        with fb_bo_nho():                                   # như khởi động lại: bộ nhớ trống, nạp từ Firebase
            lib._index_cache = None
            self.assertTrue(lib.get_item("s1")["excluded"])
            self.assertIsNotNone(lib.find_by_key(lib.video_key(URL)))

    def test_khong_sinh_file_chi_muc_cuc_bo(self):
        lib._save_index([self._source()])
        lib.exclude_items(["s1"])
        self.assertFalse((self.root / "index.json").exists())


class fb_bo_nho:
    """Xoá bộ nhớ đệm của chế độ chính trong một khối lệnh (giả lập tiến trình mới)."""

    def __enter__(self):
        from backend.database import dong_bo_firebase as fb
        with fb._khoa_bo_nho:
            fb._bo_nho.clear()
        fb._da_gui.clear()

    def __exit__(self, *a):
        return False


if __name__ == "__main__":
    unittest.main()
