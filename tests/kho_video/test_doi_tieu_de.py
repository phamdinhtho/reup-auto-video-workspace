"""Đổi tiêu đề (tên sẽ đăng) của thành phẩm chưa gửi đi đăng (08/12/2026, người dùng: "sửa lại tên" các thành phẩm mang tên dịch sát chữ
"Phần 1 (2/2) - 【Mùa 1-4】..."): `kho.doi_tieu_de` và route `PUT /api/library/{id}/tieu-de`. Chạy trên Kho tạm, không đụng dữ liệu thật."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.models.kho import LibraryTieuDe
from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib

TEN_CU = "Phần 1 (2/2) - 【Mùa 1-4】Cả thế giới xuyên không vào cáp treo sinh tồn, mỗi lần lên cấp, bản thân và"
TEN_MOI = "Cả thế giới mắc kẹt trên cáp treo sinh tồn, lên cấp là được chọn cơ hội sống còn (Phần 1 - 2/2)"


class DoiTieuDeTest(unittest.TestCase):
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
        lib._save_index([{"id": "goc1", "title": "【第1-4季】全民穿越缆车求生", "platform": "Bilibili", "channel": "Kênh A",
                          "flow": {"status": "done", "title_vi": TEN_CU}}])
        f = self.work / "v.mp4"
        f.write_bytes(b"video")
        self.tp = lib.add_product(f, TEN_CU, "Quy trình A", "goc1", 120.0, None)

    def test_doi_ten_thanh_pham_va_ten_hien_thi_cua_video_goc(self):
        kq = lib.doi_tieu_de(self.tp["id"], "  " + TEN_MOI + "  ")
        self.assertEqual((kq["cu"], kq["moi"], kq["source_id"]), (TEN_CU, TEN_MOI, "goc1"))
        self.assertEqual(lib.get_item(self.tp["id"])["title"], TEN_MOI)
        self.assertEqual(lib.get_item("goc1")["flow"]["title_vi"], TEN_MOI, "video gốc đang mang đúng tên cũ thì đổi theo")
        self.assertEqual(lib.get_item("goc1")["title"], "【第1-4季】全民穿越缆车求生", "tên gốc trên nền tảng nguồn không đổi")

    def test_lam_sach_va_gioi_han_do_dai(self):
        self.assertEqual(lib.doi_tieu_de(self.tp["id"], "Tên\n<b>mới</b>")["moi"], "Tên b mới /b", "bỏ ký tự điều khiển và < >")
        for xau in ("", "   ", "x" * (lib.TIEU_DE_TOI_DA + 1)):
            with self.assertRaises(HTTPException) as e:
                lib.doi_tieu_de(self.tp["id"], xau)
            self.assertEqual(e.exception.status_code, 400)

    def test_tu_choi_video_goc_muc_khong_co_va_thanh_pham_da_gui_dang(self):
        for ma, ma_loi in (("goc1", 400), ("khong-co", 404)):
            with self.assertRaises(HTTPException) as e:
                lib.doi_tieu_de(ma, TEN_MOI)
            self.assertEqual(e.exception.status_code, ma_loi)
        lib.set_publish(self.tp["id"], {"status": "sent"})
        with self.assertRaises(HTTPException) as e:
            lib.doi_tieu_de(self.tp["id"], TEN_MOI)
        self.assertEqual(e.exception.status_code, 409, "bài đã gửi đi đăng: đổi ở Kho không đổi được bài đã lên")
        self.assertEqual(lib.get_item(self.tp["id"])["title"], TEN_CU)

    def test_route_doi_ten_va_sua_ten_phan_o_bang_series(self):
        with mock.patch.object(route.chuoi_phan, "sua_ten_phan", return_value=1) as sua:
            kq = asyncio.run(route.api_library_tieu_de(self.tp["id"], LibraryTieuDe(title=TEN_MOI)))
        self.assertEqual(kq, {"ok": True, "title": TEN_MOI, "cu": TEN_CU})
        sua.assert_called_once_with("goc1", TEN_MOI, TEN_CU)

    def test_route_loi_bang_series_khong_lam_hong_viec_doi_ten(self):
        with mock.patch.object(route.chuoi_phan, "sua_ten_phan", side_effect=RuntimeError("hỏng")):
            kq = asyncio.run(route.api_library_tieu_de(self.tp["id"], LibraryTieuDe(title=TEN_MOI)))
        self.assertEqual(kq["title"], TEN_MOI)
        self.assertEqual(lib.get_item(self.tp["id"])["title"], TEN_MOI)


if __name__ == "__main__":
    unittest.main()
