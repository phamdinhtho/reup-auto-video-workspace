"""Chạy lại cùng video bằng cùng quy trình thì thành phẩm mới ĐÈ LÊN bản cũ, không để một video có hai thành phẩm giống nhau
(services/kho_video/kho.py: `add_product`, `thanh_pham_cu`). Chạy trên Kho tạm, không đụng dữ liệu thật."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.services.kho_video import kho as lib


class DeLenThanhPhamTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self.work = Path(self._tmp.name) / "work"
        self.work.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None)):
            p.start()
            self.addCleanup(p.stop)
        lib._save_index([])
        self._n = 0

    def video(self, noi_dung: bytes = b"video") -> Path:
        self._n += 1
        f = self.work / f"v{self._n}.mp4"
        f.write_bytes(noi_dung)
        return f

    def them(self, workflow="Xử lý - Cậu Vàng Review", nguon="src1", title="Xuyên Không", **kw) -> dict:
        return lib.add_product(self.video(f"ban{self._n}".encode()), title, workflow, nguon, 120.0, None, **kw)

    def thanh_pham(self, nguon="src1", workflow=None) -> list:
        return [i for i in lib.list_items() if (i.get("product") or {}).get("source_id") == nguon and (workflow is None or i["product"]["workflow"] == workflow)]

    def test_chay_lai_de_len_ban_cu_chi_con_mot_thanh_pham(self):
        cu = self.them()
        cu_file = lib._file_path(lib.get_item(cu["id"]))
        self.assertTrue(cu_file.is_file())
        moi = self.them()
        ds = self.thanh_pham()
        self.assertEqual([i["id"] for i in ds], [moi["id"]])
        self.assertFalse(cu_file.exists(), "file của bản cũ phải được xoá")
        self.assertTrue(lib._file_path(lib.get_item(moi["id"])).is_file())

    def test_hai_ban_da_trung_nhau_tu_truoc_cung_gop_thanh_mot(self):
        a, b = self.them(), self.them(thay_ban_cu=False)         # đúng tình trạng đã gặp: một video có hai thành phẩm cùng quy trình
        self.assertEqual(len(self.thanh_pham()), 2)
        moi = self.them()
        self.assertEqual([i["id"] for i in self.thanh_pham()], [moi["id"]])
        self.assertIsNone(lib.get_item(a["id"]))
        self.assertIsNone(lib.get_item(b["id"]))

    def test_quy_trinh_khac_hoac_video_khac_giu_nguyen(self):
        a = self.them(workflow="Quy trình A")
        b = self.them(workflow="Quy trình B")                    # cùng video, quy trình khác: thành phẩm khác nhau thật
        c = self.them(workflow="Quy trình A", nguon="src2")      # cùng quy trình, video khác
        self.assertEqual({i["id"] for i in lib.list_items() if i.get("product")}, {a["id"], b["id"], c["id"]})
        self.them(workflow="Quy trình A")                        # chạy lại A cho video 1: chỉ thay bản A của video 1
        ids = {i["id"] for i in lib.list_items() if i.get("product")}
        self.assertNotIn(a["id"], ids)
        self.assertIn(b["id"], ids)
        self.assertIn(c["id"], ids)

    def test_giu_dau_da_dang_cua_ban_cu_de_khong_dang_trung(self):
        cu = self.them()
        lib.set_publish(cu["id"], {"status": "published", "via": "browser", "dang": {"youtube": {"link": "https://youtu.be/abc"}}})
        moi = self.them()
        pub = lib.get_item(moi["id"]).get("publish")
        self.assertTrue(pub and pub.get("status") == "published")
        self.assertEqual(pub["dang"]["youtube"]["link"], "https://youtu.be/abc")
        pub["status"] = "x"                                       # bản sao, không dùng chung dict với bản đã xoá
        self.assertIsNone(lib.get_item(cu["id"]))

    def test_thanh_pham_da_hoan_thanh_hoac_da_don_khong_bi_xoa(self):
        xong = self.them()
        self.assertTrue(lib.toggle_completed(xong["id"], True))
        moi = self.them()
        ids = {i["id"] for i in self.thanh_pham()}
        self.assertEqual(ids, {xong["id"], moi["id"]}, "bản đã Hoàn thành là việc người dùng đã chốt, chạy lại không được xoá")

    def test_tat_thay_ban_cu_giu_ca_hai(self):
        a = self.them()
        b = self.them(thay_ban_cu=False)
        self.assertEqual({i["id"] for i in self.thanh_pham()}, {a["id"], b["id"]})

    def test_chinh_sua_nhieu_phan_khong_de_len_nhau_nhung_lan_sau_thay_ca_bo(self):
        # Xuất chia phần: add_product được gọi nhiều lần cùng video và cùng "quy trình" Chỉnh sửa, các phần không được xoá nhau
        lib._save_index([{"id": "src1", "key": "k:src1", "url": "", "title": "V", "rel": "a/b.mp4", "ext": "mp4", "size": 1}])
        lan1 = lib.save_edit_products("src1", [(self.video(b"p1"), "Phần 1", 10.0), (self.video(b"p2"), "Phần 2", 10.0)])
        self.assertEqual(len(lan1), 2)
        self.assertEqual({i["id"] for i in self.thanh_pham("src1", "Chỉnh sửa")}, set(lan1))
        lib.set_edit("src1", {"product_ids": lan1, "product_id": lan1[0]})      # như bien_tap sau khi xuất: nhớ mã các phần để lần sau thay
        lan2 = lib.save_edit_products("src1", [(self.video(b"q1"), "Phần 1", 10.0)])
        self.assertEqual({i["id"] for i in self.thanh_pham("src1", "Chỉnh sửa")}, set(lan2), "lần xuất sau thay trọn bộ phần của lần trước")


if __name__ == "__main__":
    unittest.main()
