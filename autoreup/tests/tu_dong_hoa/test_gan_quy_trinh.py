"""Chuyển tay một video vào quy trình theo lịch (video tải lẻ ở kênh không nằm trong nguồn nào) và cảnh báo khi video đã có quy trình.
Chạy trên thư mục Kho tạm và danh sách quy trình giả trong bộ nhớ, không đụng dữ liệu thật."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.models.kho import LibraryWorkflow
from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh
from tests.kho_video.test_kho_loai_bo import DungKho

URL_LE = "https://youtu.be/lelelele123"          # video tải lẻ ở một kênh mà không quy trình nào lấy nguồn


def _wf(wf_id, ten, nguon, **kw):
    return {"id": wf_id, "name": ten, "sources": nguon, "options": {"mode": "dub"}, "limit": 5, **kw}


class GanQuyTrinhTest(DungKho, unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self.wfs = [_wf("wA", "Quy trình A", ["YouTube/Kênh A"]), _wf("wB", "Quy trình B", ["Bilibili"]), _wf("wC", "Quy trình C", ["TikTok"])]
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None),
                         mock.patch.object(quy_trinh, "_load", side_effect=lambda: self.wfs),
                         mock.patch.object(quy_trinh, "_save", side_effect=self._ghi_wfs)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _ghi_wfs(self, wfs):
        self.wfs = wfs

    def _le(self, i="s1", **extra):
        """Video tải lẻ: kênh "Kênh Lẻ" không có trong nguồn của quy trình nào."""
        return self._source(i, URL_LE if i == "s1" else f"https://youtu.be/{i * 3}xxxxxxxx", channel="Kênh Lẻ", **extra)

    # ---------------------------------------------------------------- chọn video
    def test_video_le_khong_quy_trinh_nao_lay_duoc(self):
        lib._save_index([self._le()])
        for w in self.wfs:
            self.assertEqual(quy_trinh._eligible_items(w["sources"], (), w["id"]), [])
        self.assertIsNone(quy_trinh.quy_trinh_cua_muc(lib.get_item("s1")))

    def test_gan_roi_chi_quy_trinh_do_lay_video(self):
        lib._save_index([self._le()])
        self.assertTrue(quy_trinh.gan_vao_quy_trinh("s1", "wB")["changed"])
        self.assertEqual([i["id"] for i in quy_trinh._eligible_items(["Bilibili"], (), "wB")], ["s1"])    # nguồn Bilibili nhưng video là YouTube: vẫn lấy vì đã gán
        self.assertEqual(quy_trinh._eligible_items(["YouTube/Kênh Lẻ"], (), "wA"), [])
        self.assertEqual(quy_trinh._eligible_items([], (), "wA"), [])                                       # kể cả quy trình nguồn "cả Kho"
        self.assertEqual(quy_trinh._eligible_items([]), [])                                                 # không truyền mã quy trình thì không ai lấy

    def test_video_da_gan_khong_con_khop_nguon_cu(self):
        lib._save_index([self._source("s1", channel="Kênh A")])
        self.assertTrue(quy_trinh._matches(lib.get_item("s1"), ["YouTube/Kênh A"], (), "wA"))
        quy_trinh.gan_vao_quy_trinh("s1", "wB", force=True)                                                 # đang khớp nguồn wA, ép chuyển sang wB
        self.assertFalse(quy_trinh._matches(lib.get_item("s1"), ["YouTube/Kênh A"], (), "wA"))
        self.assertTrue(quy_trinh._matches(lib.get_item("s1"), ["Bilibili"], (), "wB"))

    def test_thong_ke_quy_trinh_dem_video_da_gan(self):
        lib._save_index([self._le()])
        quy_trinh.gan_vao_quy_trinh("s1", "wB")
        snap = quy_trinh._snapshot()
        b = quy_trinh._public(self.wfs[1], snap)
        a = quy_trinh._public(self.wfs[0], snap)
        self.assertEqual((b["stats"]["total"], b["stats"]["pending"]), (1, 1))
        self.assertEqual((a["stats"]["total"], a["stats"]["pending"]), (0, 0))

    # ---------------------------------------------------------------- quy trình hiện có của video
    def test_quy_trinh_hien_co_theo_nguon_dau_flow_va_gan_tay(self):
        lib._save_index([self._source("s1", channel="Kênh A"), self._le("s2"),
                         self._source("s3", "https://youtu.be/s3s3s3s3s3s", channel="Kênh Lẻ", flow={"status": "done", "by": "Quy trình C", "job_id": "j"}),
                         self._source("s4", "https://youtu.be/s4s4s4s4s4s", channel="Kênh Lẻ", flow={"status": "done", "job_id": "j"})])
        quy_trinh.gan_vao_quy_trinh("s2", "wB")
        cur = {k: quy_trinh.quy_trinh_cua_muc(lib.get_item(k)) for k in ("s1", "s2", "s3", "s4")}
        self.assertEqual((cur["s1"]["reason"], cur["s1"]["id"]), ("source", "wA"))
        self.assertEqual((cur["s2"]["reason"], cur["s2"]["id"]), ("assigned", "wB"))
        self.assertEqual((cur["s3"]["reason"], cur["s3"]["id"], cur["s3"]["status"]), ("flow", "wC", "done"))
        self.assertEqual((cur["s4"]["reason"], cur["s4"]["id"], cur["s4"]["name"]), ("flow", None, None))      # chạy tay ở tab Quy trình

    def test_gan_vao_quy_trinh_da_bi_xoa_xet_lai_theo_nguon(self):
        lib._save_index([self._source("s1", channel="Kênh A", workflow_id="da-xoa")])
        cur = quy_trinh.quy_trinh_cua_muc(lib.get_item("s1"))
        self.assertEqual((cur["reason"], cur["id"]), ("source", "wA"))

    # ---------------------------------------------------------------- chuyển và cảnh báo
    def test_chuyen_video_chua_co_quy_trinh_thi_ghi_luon(self):
        lib._save_index([self._le()])
        kq = quy_trinh.gan_vao_quy_trinh("s1", "wA")
        self.assertEqual((kq["ok"], kq["changed"], kq["workflow"]["name"]), (True, True, "Quy trình A"))
        muc = lib.get_item("s1")
        self.assertEqual(muc["workflow_id"], "wA")
        self.assertTrue(muc["workflow_at"])
        self.assertEqual(lib.public_item(muc)["workflow_id"], "wA")

    def test_video_da_nam_trong_nguon_quy_trinh_khac_thi_canh_bao_va_khong_doi(self):
        lib._save_index([self._source("s1", channel="Kênh A")])
        kq = quy_trinh.gan_vao_quy_trinh("s1", "wB")
        self.assertFalse(kq["ok"])
        self.assertEqual((kq["conflict"]["reason"], kq["conflict"]["id"]), ("source", "wA"))
        self.assertIn("«Quy trình A»", kq["message"])
        self.assertIn("«Quy trình B»", kq["message"])
        self.assertNotIn("workflow_id", lib.get_item("s1"))                          # chưa đồng ý thì không đổi gì

    def test_video_da_xu_ly_boi_quy_trinh_thi_canh_bao_khong_chay_lai(self):
        lib._save_index([self._le(flow={"status": "done", "by": "Quy trình C", "job_id": "j"})])
        kq = quy_trinh.gan_vao_quy_trinh("s1", "wA")
        self.assertFalse(kq["ok"])
        self.assertEqual(kq["conflict"]["reason"], "flow")
        self.assertIn("đã xử lý xong", kq["message"])
        self.assertIn("Đặt lại", kq["message"])

    def test_video_da_gan_quy_trinh_khac_thi_canh_bao_roi_ep_chuyen_duoc(self):
        lib._save_index([self._le()])
        quy_trinh.gan_vao_quy_trinh("s1", "wA")
        kq = quy_trinh.gan_vao_quy_trinh("s1", "wB")
        self.assertFalse(kq["ok"])
        self.assertEqual(kq["conflict"]["reason"], "assigned")
        self.assertEqual(lib.get_item("s1")["workflow_id"], "wA")
        kq = quy_trinh.gan_vao_quy_trinh("s1", "wB", force=True)
        self.assertEqual((kq["ok"], kq["changed"], kq["replaced"]["id"]), (True, True, "wA"))
        self.assertEqual(lib.get_item("s1")["workflow_id"], "wB")

    def test_chuyen_vao_dung_quy_trinh_dang_co_thi_khong_lam_gi(self):
        lib._save_index([self._source("s1", channel="Kênh A"), self._le("s2")])
        quy_trinh.gan_vao_quy_trinh("s2", "wA")
        for ma in ("s1", "s2"):                                                      # s1 đã khớp nguồn wA, s2 đã gán wA
            kq = quy_trinh.gan_vao_quy_trinh(ma, "wA")
            self.assertEqual((kq["ok"], kq["changed"]), (True, False), ma)
        self.assertNotIn("workflow_id", lib.get_item("s1"))                          # video khớp nguồn không bị ghim thừa

    def test_tu_choi_video_dang_chay_thanh_pham_da_loai_bo_va_mat_file(self):
        lib._save_index([self._le(flow={"status": "running", "job_id": "j"}), self._product("p1", "s9"),
                         self._le("s3"), self._le("s4")])
        lib.exclude_items(["s3"])
        (self.root / "YouTube/Kenh/s4.mp4").unlink()
        for ma, ma_loi in (("s1", 409), ("p1", 400), ("s3", 400), ("s4", 400)):
            with self.subTest(ma=ma):
                with self.assertRaises(HTTPException) as ctx:
                    quy_trinh.gan_vao_quy_trinh(ma, "wA", force=True)
                self.assertEqual(ctx.exception.status_code, ma_loi)

    def test_ma_khong_ton_tai(self):
        lib._save_index([self._le()])
        with self.assertRaises(HTTPException) as ctx:
            quy_trinh.gan_vao_quy_trinh("khong-co", "wA")
        self.assertEqual(ctx.exception.status_code, 404)
        with self.assertRaises(HTTPException) as ctx:
            quy_trinh.gan_vao_quy_trinh("s1", "khong-co-quy-trinh")
        self.assertEqual(ctx.exception.status_code, 404)

    # ---------------------------------------------------------------- gỡ gán, xoá quy trình
    def test_go_gan_tra_video_ve_chon_theo_nguon(self):
        lib._save_index([self._source("s1", channel="Kênh A")])
        quy_trinh.gan_vao_quy_trinh("s1", "wB", force=True)
        quy_trinh.bo_gan_quy_trinh("s1")
        muc = lib.get_item("s1")
        self.assertNotIn("workflow_id", muc)
        self.assertNotIn("workflow_at", muc)
        self.assertTrue(quy_trinh._matches(muc, ["YouTube/Kênh A"], (), "wA"))

    def test_xoa_quy_trinh_go_gan_cac_video_cua_no(self):
        lib._save_index([self._le(), self._le("s2")])
        quy_trinh.gan_vao_quy_trinh("s1", "wC")
        quy_trinh.gan_vao_quy_trinh("s2", "wB")
        quy_trinh.delete("wC")
        self.assertNotIn("workflow_id", lib.get_item("s1"))                          # không bị bỏ rơi: không còn trỏ vào quy trình đã xoá
        self.assertEqual(lib.get_item("s2")["workflow_id"], "wB")
        self.assertEqual([w["id"] for w in self.wfs], ["wA", "wB"])

    def test_thong_tin_gan_liet_ke_quy_trinh_va_quy_trinh_hien_co(self):
        lib._save_index([self._source("s1", channel="Kênh A")])
        info = quy_trinh.thong_tin_gan("s1")
        self.assertEqual([w["id"] for w in info["workflows"]], ["wA", "wB", "wC"])
        self.assertEqual(info["current"]["id"], "wA")
        with self.assertRaises(HTTPException):
            quy_trinh.thong_tin_gan("khong-co")

    # ---------------------------------------------------------------- route
    def test_route_tra_409_kem_canh_bao_roi_chuyen_khi_force(self):
        lib._save_index([self._source("s1", channel="Kênh A")])
        phan_hoi = asyncio.run(route.api_library_workflow_assign("s1", LibraryWorkflow(workflow_id="wB")))
        self.assertEqual(phan_hoi.status_code, 409)
        import json
        noi_dung = json.loads(phan_hoi.body)
        self.assertEqual(noi_dung["conflict"]["id"], "wA")
        self.assertIn("Quy trình A", noi_dung["detail"])
        self.assertEqual(noi_dung["workflow"]["id"], "wB")
        kq = asyncio.run(route.api_library_workflow_assign("s1", LibraryWorkflow(workflow_id="wB", force=True)))
        self.assertEqual((kq["ok"], kq["changed"]), (True, True))
        kq = asyncio.run(route.api_library_workflow_unassign("s1"))
        self.assertTrue(kq["ok"])

    def test_mo_hinh_yeu_cau_co_ma_quy_trinh(self):
        with self.assertRaises(Exception):
            LibraryWorkflow(workflow_id="")
        self.assertFalse(LibraryWorkflow(workflow_id="a").force)


if __name__ == "__main__":
    unittest.main()
