"""Phần còn lại của ảnh bìa tạo SỚM (15/11/2026): `tao_anh_bia_moi(luu_vao=, khung_ra=)`, tên thành phẩm, và tiến trình hai đoạn của trang Kết quả.
Bước tạo sớm trong quy trình đã gỡ 11/12/2026 cùng toàn bộ ảnh bìa của quy trình (tầng Studio chuẩn bị ảnh bìa trước giờ đăng). AI tạo ảnh là hàm giả, Kho tạm."""

from pathlib import Path
from unittest import mock

from PIL import Image

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.kho_video.services import kho as lib
from backend.tang.services import san_sang
from backend.tu_dong_hoa.services import quy_trinh as wfs
from tests.dung_video.test_buoc_doc_lap import KhoTamBase


class TenThanhPhamTest(KhoTamBase):
    def test_ten_thanh_pham_va_ten_in_len_anh(self):
        meta = {"title": "原名", "titleVi": "Tên Việt", "isVi": False}
        self.assertEqual(wfs._ten_thanh_pham(meta, lib.get_item("a")), ("Tên Việt", "Tên Việt"))
        self.assertEqual(wfs._ten_thanh_pham({"title": "Tên", "titleVi": "Tên", "isVi": True}, lib.get_item("a"))[1], None)


class TaoAnhBiaLuuVaoTest(KhoTamBase):
    """`tao_anh_bia_moi(luu_vao=, khung_ra=)`: ghi ảnh ra chỗ chỉ định (không gắn vào ô ảnh bìa của mục) và dặn AI đúng khổ thành phẩm dự kiến."""

    def test_luu_vao_va_khung_ra(self):
        nhan = {}

        def tao_gia(video, thoi_luong, tieu_de, anh_goc, dich, ai=None, ai_bat_buoc=False, mot_khung=False):
            nhan["mot_khung"] = mot_khung
            khung = Path(self._tmp.name) / "khung.jpg"
            Image.new("RGB", (192, 108)).save(khung)                      # khung hình video gốc NGANG
            ai(khung, Path(self._tmp.name) / "ai.jpg")
            Path(dich).write_bytes(b"anh")
            return {"giay": 1}

        def lam_moi_gia(nen, dst, key=None, anh_goc=None, khung=None, **kw):
            nhan["khung"] = khung
            return {"nguon": "gemini"}
        ra = Path(self._tmp.name) / "ra.jpg"
        with mock.patch.object(wfs.lam_moi_thumbnail, "san_sang", return_value=True), mock.patch.object(wfs.anh_bia_moi, "tao", side_effect=tao_gia), \
                mock.patch.object(wfs.lam_moi_thumbnail, "lam_moi", side_effect=lam_moi_gia):
            wfs.tao_anh_bia_moi("a", nguon_id="a", anh_goc=(None, "x"), luu_vao=ra, khung_ra=(1080, 1920))
        self.assertEqual(ra.read_bytes(), b"anh")
        self.assertEqual(nhan["khung"], (1080, 1920))                     # khổ thành phẩm dự kiến (Reels dọc), không phải khổ khung hình gốc
        self.assertIs(nhan["mot_khung"], False)                           # không có ảnh bìa gốc: khung là ảnh đầu vào cho AI, vẫn chọn trong 8
        self.assertIsNone(lib.get_item("a").get("thumb_vi_rel"))


class HaiDoanTest(KhoTamBase):
    """Tiến trình hai đoạn (16/11/2026): bước nối tiếp nhau và bước độc lập (ảnh bìa mới, ảnh bìa tiếng Việt), mỗi bước độc lập một thẻ kèm "Cần: ..."."""

    def _nhom(self, khoa):
        ap_dung = [{"key": k, "label": chuan.BY_KEY[k].label, "state": chuan.DONE, "steps": [], "error": None, "at": None} for k in khoa]
        return san_sang.gop_hien_thi(ap_dung)

    def test_che_do_dich(self):
        ds = self._nhom(("download", "transcript", "meta", "translate", "voice", "render", "qc", "product", "newcover", "cover"))
        noi = [(g.get("nhom") or g["key"]) for g in ds if g["doan"] == "noi_tiep"]
        doc = {g["key"]: g["can"] for g in ds if g["doan"] == "doc_lap"}
        self.assertEqual(noi, ["nhan_video", "trich_xuat", "dich", "long_tieng", "dung", "kiem_tra", "thanh_pham"])
        self.assertEqual(doc, {"meta": ["Lời gốc"], "newcover": ["Viết lại tên và mô tả"], "cover": ["Tải về Kho"]})
        self.assertEqual([m["key"] for m in next(g for g in ds if g.get("nhom") == "dich")["thanh_vien"]], ["translate"])
        self.assertEqual([m["key"] for m in ds[0]["thanh_vien"]], ["download"])                # thẻ 1 chỉ còn Nhận video gốc
        self.assertEqual(next(g for g in ds if g.get("nhom") == "thanh_pham")["label"], "Lưu thành phẩm vào Kho")

    def test_che_do_giu_video_goc_anh_bia_can_buoc_viet_lai_ten_hoac_tai_ve(self):
        ds = self._nhom(("download", "meta", "product", "newcover"))
        self.assertEqual(next(g for g in ds if g["key"] == "newcover")["can"], ["Viết lại tên và mô tả"])
        self.assertEqual(next(g for g in ds if g["key"] == "meta")["can"], ["Tải về Kho"])
        ds = self._nhom(("download", "product", "newcover"))
        self.assertEqual(next(g for g in ds if g["key"] == "newcover")["can"], ["Tải về Kho"])


if __name__ == "__main__":
    import unittest
    unittest.main()
