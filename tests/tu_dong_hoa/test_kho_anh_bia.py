"""Khổ ảnh bìa mới theo KHUNG HÌNH của thành phẩm (tu_dong_hoa/services/quy_trinh.py: tao_anh_bia_moi, _anh_bia_moi_dung_lai; ai/services/lam_moi_thumbnail.py).

Người dùng chốt 15/11/2026: "Tạo ảnh bìa AI mặc định khung hình gốc, nếu có điều chỉnh khung hình thì cũng phải điều chỉnh theo". Khung đã chọn để tạo ảnh được
lấy từ chính file thành phẩm (đã cắt khung / đổi khung xuất), nên cỡ của nó là khổ phải theo."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from backend.ai.services import lam_moi_thumbnail
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh


def _anh(duong_dan: Path, kich_thuoc: tuple, mau=(200, 80, 40)) -> Path:
    Image.new("RGB", kich_thuoc, mau).save(duong_dan, "JPEG", quality=92)
    return duong_dan


class TaoAnhBiaTheoKhungTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "AutoReup" / "Thanh pham" / "video.mp4"
        self.goc = _anh(self.root / "goc.jpg", (1280, 720))                 # ảnh bìa gốc của video gốc: 16:9
        self.items = {"s1": {"id": "s1", "title": "Nguồn", "duration": 300}}
        self.da_gui: list = []
        self.ai_tra = None                                                 # cỡ ảnh AI trả về (None = đúng cỡ ảnh nhận được)
        for p in (mock.patch.object(quy_trinh.lib, "LIBRARY_DIR", self.root), mock.patch.object(quy_trinh.lib, "get_item", side_effect=lambda i: self.items.get(i)),
                  mock.patch.object(quy_trinh.lib, "source_path", side_effect=lambda i, t=None: (str(self.video), "mp4")),
                  mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=self.goc), mock.patch.object(quy_trinh.lib, "set_thumb_vi"),
                  mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True), mock.patch.object(lam_moi_thumbnail, "META_DU_PHONG", False),
                  mock.patch.object(quy_trinh.gemini_web, "generate_cover", side_effect=self._gemini_gia)):
            p.start()
            self.addCleanup(p.stop)

    def _gemini_gia(self, src, dst, prompt=None, key=None):
        with Image.open(src) as a:
            self.da_gui.append((Path(src), a.size))
            _anh(Path(dst), self.ai_tra or a.size, (20, 120, 200))

    def _tao(self, khung_tp: tuple) -> tuple:
        """Thành phẩm có khung `khung_tp` (cỡ thật do Kho đo); `anh_bia_moi.tao` thật lấy khung hình từ video, ở đây đưa thẳng một khung đúng cỡ đó."""
        self.items["p1"] = {"id": "p1", "title": "Thành phẩm", "duration": 300, "width": khung_tp[0], "height": khung_tp[1], "product": {"source_id": "s1"}}
        khung = _anh(self.root / "khung.jpg", khung_tp, (90, 90, 90))
        ra = self.root / "ra.jpg"

        def tao_gia(*a, **kw):
            kw["ai"](khung, ra)
            return {"giay": 5.0}
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=tao_gia):
            info = quy_trinh.tao_anh_bia_moi("p1")
        with Image.open(ra) as a:
            return info, a.size

    def test_khong_chinh_khung_thi_theo_khung_goc_va_dung_anh_bia_goc(self):
        info, kho_ra = self._tao((1920, 1080))
        self.assertEqual(self.da_gui[0], (self.goc, (1280, 720)))            # gửi nguyên ảnh bìa gốc, không cắt
        self.assertEqual((info["ai_nen"], info["kho"]), ("anh_goc", "16:9"))
        self.assertAlmostEqual(kho_ra[0] / kho_ra[1], 16 / 9, delta=0.01)

    def test_doi_khung_xuat_sang_reels_9_16_thi_anh_bia_9_16(self):
        self.ai_tra = (1280, 720)                                          # AI vẫn trả ảnh ngang
        info, kho_ra = self._tao((1080, 1920))
        src, kho_gui = self.da_gui[0]
        self.assertNotEqual(src, self.goc)                                 # ảnh bìa gốc 16:9 không hợp khung dọc: làm mới từ khung hình của thành phẩm
        self.assertEqual(kho_gui, (1080, 1920))
        self.assertEqual((info["ai_nen"], info["kho"], info["khung_chinh"]), ("khung_hinh", "9:16", "nen_mo"))
        self.assertAlmostEqual(kho_ra[0] / kho_ra[1], 9 / 16, delta=0.01)
        self.assertIn("đặt vừa khung 9:16", info["ghi_chu"])

    def test_cat_khung_con_4_3_thi_ai_dung_lai_anh_bia_goc_trong_khung_4_3(self):
        info, kho_ra = self._tao((1440, 1080))
        src, (w, h) = self.da_gui[0]
        self.assertNotEqual(src, self.goc)                                 # bản tạm: ảnh bìa gốc đặt TRỌN vào khung 4:3 (không cắt), AI dựng tiếp phần đệm
        self.assertEqual(w, 1280)
        self.assertAlmostEqual(w / h, 4 / 3, delta=0.02)
        self.assertEqual((info["ai_nen"], info["kho"]), ("anh_goc", "4:3"))
        self.assertAlmostEqual(kho_ra[0] / kho_ra[1], 4 / 3, delta=0.02)
        with Image.open(self.goc) as a:
            self.assertEqual(a.size, (1280, 720))                          # ảnh bìa gốc trong Kho không bị sửa


class DungLaiAnhBiaTheoKhoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.anh = _anh(Path(tmp.name) / "anh-bia-moi.jpg", (1280, 720))
        self.opts = WorkflowOptions(langs=["vi"], new_cover=True)
        da_co = (self.anh, {"khoa": quy_trinh._khoa_anh_bia_moi("Tên", None), "tay": False})
        p = mock.patch.object(quy_trinh.lib, "get_anh_bia_moi", return_value=da_co)
        p.start()
        self.addCleanup(p.stop)

    def test_cung_kho_thi_dung_lai(self):
        self.assertIsNotNone(quy_trinh._anh_bia_moi_dung_lai("s1", self.opts, "Tên", (1920, 1080)))

    def test_quy_trinh_doi_khung_thi_tao_anh_moi(self):
        self.assertIsNone(quy_trinh._anh_bia_moi_dung_lai("s1", self.opts, "Tên", (1080, 1920)))
        self.assertIsNone(quy_trinh._anh_bia_moi_dung_lai("s1", self.opts, "Tên", (1080, 1080)))

    def test_khong_biet_khung_thi_dung_lai_nhu_cu(self):
        self.assertIsNotNone(quy_trinh._anh_bia_moi_dung_lai("s1", self.opts, "Tên", None))
        self.assertIsNotNone(quy_trinh._anh_bia_moi_dung_lai("s1", self.opts, "Tên"))


if __name__ == "__main__":
    unittest.main()
