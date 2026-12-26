"""Tab "Link đã lưu" của Kho (kho_video/services/link_kho.py): liệt kê mọi video gốc kể cả đã xoá file, và "Xoá file, giữ link". Kho tạm, không đụng dữ liệu thật."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.models.kho import LibraryXoaFile
from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib
from backend.kho_video.services import link_kho
from tests.kho_video.test_kho_loai_bo import DungKho


class LinkDaLuuTest(DungKho, unittest.TestCase):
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

    def _kho_mau(self):
        s1 = self._source("s1", url="https://youtu.be/aaaaaaaaaaa", flow={"status": "done"})
        s2 = self._source("s2", url="https://youtu.be/bbbbbbbbbbb", added_at="2026-10-05T10:00:00")
        s3 = self._source("s3", url="https://youtu.be/ccccccccccc", archived={"at": "2026-11-01T10:00:00", "reason": "Hoàn thành", "freed": 500})
        s4 = self._source("s4", url="https://youtu.be/ddddddddddd", excluded={"at": "2026-11-02T10:00:00"}, archived={"at": "2026-11-02T10:00:00", "reason": "Loại bỏ"})
        s5 = self._source("s5", url="https://youtu.be/eeeeeeeeeee", flow={"status": "running"})
        lib._save_index([s1, s2, s3, s4, s5, self._product("p1", "s1"), self._product("p2", "s1")])

    def test_liet_ke_moi_video_goc_ke_ca_da_xoa_file_khong_co_thanh_pham(self):
        self._kho_mau()
        d = link_kho.danh_sach()
        theo = {x["id"]: x for x in d["links"]}
        self.assertEqual(set(theo), {"s1", "s2", "s3", "s4", "s5"}, "thành phẩm không phải link đã lưu")
        self.assertEqual(d["links"][0]["id"], "s2", "mới lưu trước")
        self.assertTrue(theo["s1"]["co_file"])
        self.assertEqual(theo["s1"]["thanh_pham"], 2)
        self.assertEqual(theo["s1"]["dung_luong"], 200, "file video + file tiếng")
        self.assertEqual(theo["s1"]["url"], "https://youtu.be/aaaaaaaaaaa")
        self.assertFalse(theo["s3"]["co_file"])
        self.assertEqual(theo["s3"]["da_xoa"]["ly_do"], "Hoàn thành")
        self.assertTrue(theo["s4"]["loai_bo"])
        self.assertEqual(theo["s5"]["khong_xoa"], "Video đang được xử lý.")
        self.assertEqual(d["dem"], {"tong": 5, "con_file": 3, "da_xoa_file": 1, "loai_bo": 1, "dung_luong": 600})

    def test_xoa_file_giu_link_giu_ho_so_va_loi_goc_ban_dich(self):
        self._kho_mau()
        out = link_kho.xoa_file_giu_link(["s1"])
        self.assertEqual((out["xoa"], out["bo_qua"]), (1, []))
        self.assertGreater(out["giai_phong"], 0)
        for rel in ("s1.mp4", "s1.m4a", "s1.voice/vi.mp3"):
            self.assertFalse(self._co("YouTube/Kenh/" + rel), rel)
        for rel in ("s1.cues.json", "s1.tr.json", "s1.srt", "s1.jpg"):
            self.assertTrue(self._co("YouTube/Kenh/" + rel), "giữ lời gốc, bản dịch, phụ đề, ảnh bìa: " + rel)
        muc = lib.get_item("s1")
        self.assertEqual(muc["archived"]["reason"], link_kho.LY_DO_XOA)
        self.assertEqual(muc["flow"], {"status": "done"}, "giữ dấu quy trình")
        self.assertIsNotNone(lib.get_item("p1"), "thành phẩm giữ nguyên")
        self.assertEqual(lib.find_by_key(lib.video_key("https://youtu.be/aaaaaaaaaaa"))["id"], "s1", "lưu link lại thì vẫn thấy video: không tải lại")
        theo = {x["id"]: x for x in link_kho.danh_sach()["links"]}
        self.assertFalse(theo["s1"]["co_file"])
        self.assertEqual(theo["s1"]["khong_xoa"], "Đã không còn file video.")

    def test_may_chu_tu_kiem_tung_ma(self):
        self._kho_mau()
        out = link_kho.xoa_file_giu_link(["s3", "s5", "p1", "khong-co", "s2", "s2"])
        self.assertEqual(out["xoa"], 1, "chỉ s2 xoá được, mã trùng chỉ tính một lần")
        ly_do = {x["id"]: x["ly_do"] for x in out["bo_qua"]}
        self.assertEqual(ly_do["s3"], "Đã không còn file video.")
        self.assertEqual(ly_do["s5"], "Video đang được xử lý.")
        self.assertIn("thành phẩm", ly_do["p1"])
        self.assertIn("Không thấy", ly_do["khong-co"])
        self.assertTrue(self._co("YouTube/Kenh/s5.mp4"), "video đang xử lý không bị đụng")

    def test_phan_cua_video_dai_ghi_ro_phan_may(self):
        goc = self._source("g", url="https://youtu.be/fffffffffff", split_into=["g1", "g2"], archived={"at": "2026-11-01T10:00:00", "reason": "Đã chia phần"})
        p1 = self._source("g1", url="https://youtu.be/fffffffffff", part_of={"source_id": "g", "so_phan": 1, "tong": 2, "tu": 0, "den": 60})
        lib._save_index([goc, p1])
        theo = {x["id"]: x for x in link_kho.danh_sach()["links"]}
        self.assertEqual((theo["g"]["da_chia"], theo["g"]["phan"]), (2, ""))
        self.assertEqual((theo["g1"]["phan"], theo["g1"]["da_chia"]), ("Phần 1/2", 0))

    def test_link_khong_phai_http_thi_khong_dua_ra(self):
        lib._save_index([self._source("s1", url="local:abc")])
        self.assertEqual(link_kho.danh_sach()["links"][0]["url"], "")

    def test_route_va_gioi_han_so_ma(self):
        self._kho_mau()
        self.assertEqual(asyncio.run(route.liet_ke_link_da_luu())["dem"]["tong"], 5)
        self.assertEqual(asyncio.run(route.xoa_file_giu_link(LibraryXoaFile(item_ids=["s2"])))["xoa"], 1)
        with self.assertRaises(Exception):
            LibraryXoaFile(item_ids=[])
        with self.assertRaises(Exception):
            LibraryXoaFile(item_ids=["a"] * 501)


if __name__ == "__main__":
    unittest.main()
