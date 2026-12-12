"""Bù ảnh bìa gốc cho các phần của video dài đã chia trước 12/12/2026 (`bo_sung_anh_bia_phan.bo_sung`). Kho tạm, dấu "đã chạy" giả: không đụng dữ liệu thật."""

from pathlib import Path
import os
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import kho as lib
from backend.tang.services import bo_sung_anh_bia_phan as bs
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang


class BoSungAnhBiaPhanTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.dau: dict = {}
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"), mock.patch.object(lib, "_index_cache", None),
                  mock.patch.object(dang, "ANH_BIA_GOC_DIR", self.root / "dang"),
                  mock.patch.object(bs.lich_tang, "lay_meta", side_effect=lambda k: self.dau.get(k)),
                  mock.patch.object(bs.lich_tang, "dat_meta", side_effect=lambda k, v: self.dau.__setitem__(k, v))):
            p.start()
            self.addCleanup(p.stop)
        self._anh("goc.jpg", (480, 270), (200, 30, 30))
        for ten in ("g1", "g2", "mo_coi", "le"):
            self._anh(f"{ten}.jpg", (480, 270), (30, 200, 30))
        phan = lambda ma, goc, k: {"id": ma, "title": ma, "rel": f"{ma}.mp4", "ext": "mp4", "size": 1, "thumb_rel": f"{ma}.jpg", "part_of": {"source_id": goc, "so_phan": k, "tong": 2}}
        lib._save_index([
            {"id": "goc", "title": "goc", "rel": "goc.mp4", "ext": "mp4", "size": 0, "thumb_rel": "goc.jpg", "split_into": ["g1", "g2"], "archived": {"reason": "Đã chia phần"}},
            phan("g1", "goc", 1), phan("g2", "goc", 2), phan("mo_coi", "da-xoa", 1),
            {"id": "le", "title": "le", "rel": "le.mp4", "ext": "mp4", "size": 1, "thumb_rel": "le.jpg"},
            {"id": "tp", "title": "tp", "rel": "tp.mp4", "ext": "mp4", "size": 1, "product": {"workflow": "W", "source_id": "g1"}},
        ])

    def _anh(self, ten, co, mau):
        from PIL import Image
        Image.new("RGB", co, mau).save(self.root / ten, "JPEG")

    def _doc(self, ten) -> bytes:
        return (self.root / ten).read_bytes()

    def test_chep_anh_cua_video_goc_cho_moi_phan_va_chi_mot_lan(self):
        mo_coi, le = self._doc("mo_coi.jpg"), self._doc("le.jpg")
        self.assertEqual(bs.bo_sung(), {"phan": 2, "bo_qua": 1, "loi": 0})
        self.assertEqual((self._doc("g1.jpg"), self._doc("g2.jpg")), (self._doc("goc.jpg"),) * 2)
        self.assertEqual((self._doc("mo_coi.jpg"), self._doc("le.jpg")), (mo_coi, le), "không còn video gốc / không phải phần: để nguyên")
        self.assertEqual(list(self.root.glob("*.part")), [])
        self.assertEqual(bs.bo_sung(), {}, "đã có dấu: không chạy lại")

    def test_ban_jpeg_de_dang_lam_truoc_do_duoc_lam_lai_tu_anh_moi(self):
        """Đã đăng một lần bằng khung hình (bản đệm ở `ANH_BIA_GOC_DIR`): sau khi bù, lần đăng sau phải ra ảnh bìa gốc dù file của video gốc cũ hơn bản đệm."""
        from PIL import Image
        os.utime(self.root / "goc.jpg", (1_000_000, 1_000_000))
        for ten in ("g1.jpg",):
            os.utime(self.root / ten, (2_000_000, 2_000_000))
        cu, _ = dang.anh_bia_goc_dang(lib.get_item("tp"))
        os.utime(cu, (3_000_000, 3_000_000))
        bs.bo_sung()
        moi, ly_do = dang.anh_bia_goc_dang(lib.get_item("tp"))
        self.assertEqual(ly_do, "")
        with Image.open(moi) as a:
            r, g, _ = a.getpixel((a.width // 2, a.height // 2))
        self.assertGreater(r, g, "màu đỏ của ảnh bìa gốc, không phải màu xanh của khung hình")

    def test_chep_loi_thi_khong_dat_dau_de_lan_sau_thu_lai(self):
        with mock.patch.object(lib.shutil, "copyfile", side_effect=OSError("đầy ổ")):
            self.assertEqual(bs.bo_sung(), {"phan": 0, "bo_qua": 1, "loi": 2})
        self.assertEqual(self.dau, {})
        self.assertEqual(bs.bo_sung()["phan"], 2)


if __name__ == "__main__":
    unittest.main()
