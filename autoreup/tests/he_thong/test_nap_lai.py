"""Máy có đang làm việc gì mà khởi động lại server sẽ cắt ngang không (he_thong/services/nap_lai.py, GET /api/he-thong/ban): bộ canh
`tools/chay_an_toan.py` chỉ nạp code mới khi rảnh. Mọi sổ tác vụ đều giả."""

import unittest
from unittest import mock

from backend.he_thong.services import lich_tang, nap_lai
from backend.kho_video.services import crawl_kenh, kho
from backend.noi_dung.services import du_lieu
from backend.shared.tac_vu import co_so_tac_vu as tv
from backend.tu_dong_hoa.services import bai_dang, dang_trinh_duyet, kiem_bai_dang, lich, quy_trinh


class RanhTest(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(quy_trinh, "public_runs", return_value=[{"name": "QT A", "status": "done"}]),
                  mock.patch.object(quy_trinh, "_active", None),
                  mock.patch.object(crawl_kenh, "list_crawls", return_value=[{"name": "Kênh A", "status": "done"}]),
                  mock.patch.object(kho, "active_jobs", return_value=[]),
                  mock.patch.object(tv, "_cac_tac_vu", {"t1": {"kind": "dub", "status": "paused", "name": "Video tạm dừng"},
                                                         "t2": {"kind": "edit", "status": "done", "name": "Xong"}}),
                  mock.patch.object(dang_trinh_duyet, "_viec", [{"nen_tang": "YouTube", "trang_thai": "done"}]),
                  mock.patch.object(lich_tang, "dang_chay", return_value=False),
                  mock.patch.object(lich, "_current", {"status": "done"}),
                  mock.patch.object(bai_dang, "_lan_chay", [{"trang_thai": "done"}]),
                  mock.patch.object(du_lieu, "dem_viec_mo", return_value=0),
                  mock.patch.dict(kiem_bai_dang._trang_thai, {"dang_chay": False})):
            p.start()
            self.addCleanup(p.stop)

    def test_khong_co_gi_chay_thi_ranh(self):
        kq = nap_lai.viec_dang_chay()
        self.assertEqual((kq["ban"], kq["viec"], kq["loi"]), (False, [], []), "tác vụ TẠM DỪNG chạy tiếp được sau khi khởi động lại: không tính là bận")

    def test_moi_loai_viec_dang_chay_deu_tinh_la_ban(self):
        cac_vá = [
            (mock.patch.object(quy_trinh, "public_runs", return_value=[{"name": "QT A", "status": "running"}]), "Quy trình «QT A» đang xử lý video"),
            (mock.patch.object(crawl_kenh, "list_crawls", return_value=[{"name": "Kênh A", "status": "listing"}]), "Đang lấy video của kênh Kênh A"),
            (mock.patch.object(kho, "active_jobs", return_value=[{"id": "j"}, {"id": "k"}]), "2 video đang lưu vào Kho"),
            (mock.patch.object(tv, "_cac_tac_vu", {"t": {"kind": "dub", "status": "running", "name": "Phim A"}}), "Tác vụ lồng tiếng đang chạy: Phim A"),
            (mock.patch.object(tv, "_cac_tac_vu", {"t": {"status": "queued", "name": "thu.mp4"}}), "Tác vụ chỉnh sửa đang chạy: thu.mp4"),
            (mock.patch.object(dang_trinh_duyet, "_viec", [{"nen_tang": "TikTok", "trang_thai": "queued"}]), "Đang đăng bài lên TikTok"),
            (mock.patch.object(lich_tang, "dang_chay", side_effect=lambda t: t == "studio"), "Việc lịch tầng Studio đang chạy"),
            (mock.patch.object(lich, "_current", {"status": "running"}), "Tab Lịch đang lấy video"),
            (mock.patch.object(bai_dang, "_lan_chay", [{"trang_thai": "running"}]), "reup bài đăng"),
            (mock.patch.object(du_lieu, "dem_viec_mo", return_value=3), "3 việc của tab Nội dung"),
            (mock.patch.dict(kiem_bai_dang._trang_thai, {"dang_chay": True}), "kiểm bài đã đăng"),
        ]
        for vá, chu in cac_vá:
            with self.subTest(chu=chu), vá:
                kq = nap_lai.viec_dang_chay()
                self.assertTrue(kq["ban"])
                self.assertEqual(len(kq["viec"]), 1)
                self.assertIn(chu, kq["viec"][0])

    def test_nguon_loi_thi_bo_qua_va_ghi_lai(self):
        with mock.patch.object(kho, "active_jobs", side_effect=RuntimeError("hỏng")):
            kq = nap_lai.viec_dang_chay()
        self.assertFalse(kq["ban"], "một nguồn hỏng không được chặn việc nạp code mãi")
        self.assertEqual(kq["loi"], ["luu_kho: RuntimeError: hỏng"])


if __name__ == "__main__":
    unittest.main()
