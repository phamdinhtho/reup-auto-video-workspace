"""Dọn tác vụ và file tải lên quá hạn (`co_so_tac_vu._don_dep_tac_vu`) và luật Kho giữ tác vụ (`kho.ma_tac_vu_dang_giu`), 27/11/2026: máy người dùng có
151 GB tác vụ vì (1) Kho giữ MÃI tác vụ của video đã đăng / dọn xong, (2) việc dọn chỉ chạy khi có người mở tab Chỉnh sửa, (3) thứ không có trong bộ nhớ
(file tải lên sau khi server khởi động lại, thư mục tác vụ hỏng) không bao giờ bị dọn. Mọi thứ trong thư mục tạm."""

import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from backend.kho_video.services import kho
from backend.shared.tac_vu import co_so_tac_vu

CU = time.time() - 30 * 86400          # quá mọi hạn


class LuatGiuCuaKhoTest(unittest.TestCase):
    def test_chi_giu_tac_vu_cua_video_goc_con_can(self):
        muc = [
            {"id": "g1", "flow": {"status": "done", "job_id": "j1"}},                                   # chưa có thành phẩm: cần để lưu thành phẩm
            {"id": "g2", "flow": {"status": "done", "job_id": "j2"}},
            {"id": "tp2", "product": {"source_id": "g2"}},                                              # thành phẩm chưa đăng: có thể làm lại
            {"id": "g3", "flow": {"status": "done", "job_id": "j3"}},
            {"id": "tp3", "product": {"source_id": "g3"}, "publish": {"status": "published"}},          # đã đăng
            {"id": "g4", "flow": {"status": "done", "job_id": "j4"}, "completed": True},                 # Hoàn thành
            {"id": "g5", "flow": {"status": "done", "job_id": "j5"}, "archived": {"reason": "Hoàn thành"}},   # đã dọn file
            {"id": "g6", "flow": {"status": "done", "job_id": "j6"}, "excluded": {"at": 1}},             # đã loại bỏ
            {"id": "g7", "flow": {"status": "done", "job_id": "j7"}},
            {"id": "tp7a", "product": {"source_id": "g7"}, "completed": True},
            {"id": "tp7b", "product": {"source_id": "g7"}},                                             # còn MỘT thành phẩm chưa đăng: vẫn giữ
            {"id": "g8", "flow": {"status": "running", "job_id": "j8"}},
        ]
        with mock.patch.object(kho, "list_items", return_value=muc):
            self.assertEqual(kho.ma_tac_vu_dang_giu(), {"j1", "j2", "j7"})
            self.assertEqual(kho.ma_tac_vu_cua_video_da_xong(), {"j3", "j4", "j5", "j6"}, "video đã xong hẳn: tác vụ chỉ giữ 2 ngày")

    def test_kho_da_dang_ky_nguon_da_xong(self):
        self.assertIn(kho.ma_tac_vu_cua_video_da_xong, co_so_tac_vu._cac_ham_tac_vu_da_xong)


class DonDepTest(unittest.TestCase):
    def setUp(self):
        self.goc = Path(tempfile.mkdtemp(prefix="don-tac-vu-"))
        (self.goc / "jobs").mkdir()
        (self.goc / "uploads").mkdir()
        self.tac_vu: dict = {}
        self.tep: dict = {}
        for p in (mock.patch.object(co_so_tac_vu.thung_rac, "THUNG", self.goc / "thung-rac"), mock.patch.object(co_so_tac_vu, "THU_MUC_BIEN_TAP", self.goc), mock.patch.object(co_so_tac_vu, "_cac_tac_vu", self.tac_vu),
                  mock.patch.object(co_so_tac_vu, "_cac_tep_tai_len", self.tep),
                  mock.patch.object(co_so_tac_vu, "_cac_ham_giu_tac_vu", [lambda: {"a00000000001", "a00000000006"}]),
                  mock.patch.object(co_so_tac_vu, "_cac_ham_tac_vu_da_xong", [lambda: {"c00000000001", "c00000000002"}]),
                  mock.patch.object(co_so_tac_vu, "_lan_don_gan_nhat", {})):
            p.start()
            self.addCleanup(p.stop)

    def thu_muc(self, ma, bo_nho=False, cu=True, kind="dub", status="done", so_byte=1000):
        d = self.goc / "jobs" / ma
        d.mkdir()
        (d / "out.mp4").write_bytes(b"x" * so_byte)
        (d / "job.json").write_text(json.dumps({"id": ma}), encoding="utf-8")
        if cu:
            for p in (d / "out.mp4", d / "job.json", d):
                os.utime(p, (CU, CU))
        if bo_nho:
            self.tac_vu[ma] = {"id": ma, "kind": kind, "status": status, "created": CU if cu else time.time(), "dir": d}
        return d

    def tai_len(self, ma, bo_nho=False, cu=True, so_byte=500):
        f = self.goc / "uploads" / f"{ma}.mp4"
        f.write_bytes(b"y" * so_byte)
        if cu:
            os.utime(f, (CU, CU))
        if bo_nho:
            self.tep[ma] = {"path": str(f), "created": CU if cu else time.time()}
        return f

    def test_don_dung_thu_qua_han_ke_ca_thu_khong_co_trong_bo_nho(self):
        giu = self.thu_muc("a00000000001", bo_nho=True)                     # quá hạn nhưng Kho còn giữ
        het = self.thu_muc("a00000000002", bo_nho=True)                     # quá hạn, không ai giữ
        moi = self.thu_muc("a00000000003", bo_nho=True, cu=False)           # chưa tới hạn
        mo_coi_cu = self.thu_muc("a00000000004")                            # không nạp được (không có trong bộ nhớ), đã cũ
        mo_coi_moi = self.thu_muc("a00000000005", cu=False)                 # không có trong bộ nhớ nhưng vừa sửa: có thể đang được tạo
        mo_coi_giu = self.thu_muc("a00000000006")                           # không có trong bộ nhớ nhưng Kho còn giữ
        la = self.goc / "jobs" / "khong-phai-ma"
        la.mkdir()
        os.utime(la, (CU, CU))
        dang_chay = self.thu_muc("a00000000007", bo_nho=True, status="running")
        u_bo_nho = self.tai_len("b00000000001", bo_nho=True)
        u_mo_coi_cu = self.tai_len("b00000000002")
        u_mo_coi_moi = self.tai_len("b00000000003", cu=False)
        goc_link = self.goc / "ket-qua.mp4"
        goc_link.write_bytes(b"z" * 300)
        os.utime(goc_link, (CU, CU))
        u_link = self.goc / "uploads" / "b00000000004.mp4"
        os.link(goc_link, u_link)                                         # hard link tới video kết quả: xoá cũng không lấy lại chỗ

        co_so_tac_vu._don_dep_tac_vu()

        for p in (giu, moi, mo_coi_moi, mo_coi_giu, la, dang_chay, u_mo_coi_moi, u_link):
            self.assertTrue(p.exists(), p.name)
        for p in (het, mo_coi_cu, u_bo_nho, u_mo_coi_cu):
            self.assertFalse(p.exists(), p.name)
        self.assertNotIn("a00000000002", self.tac_vu)
        self.assertNotIn("b00000000001", self.tep)
        tk = co_so_tac_vu.lan_don_gan_nhat()
        self.assertEqual((tk["tac_vu"], tk["tep"]), (2, 2))
        self.assertEqual(tk["byte"], 2 * (1000 + len(json.dumps({"id": "x" * 12}))) + 2 * 500)

    def test_tac_vu_cua_video_da_xong_chi_giu_2_ngay(self):
        ngay = 86400
        cu = self.thu_muc("c00000000001", bo_nho=True, cu=False)
        self.tac_vu["c00000000001"]["created"] = time.time() - 3 * ngay       # video đã xong, 3 ngày: xoá
        moi = self.thu_muc("c00000000002", bo_nho=True, cu=False)
        self.tac_vu["c00000000002"]["created"] = time.time() - 1 * ngay       # video đã xong, 1 ngày: giữ
        khac = self.thu_muc("c00000000003", bo_nho=True, cu=False)
        self.tac_vu["c00000000003"]["created"] = time.time() - 3 * ngay       # không phải video đã xong: theo hạn 7 ngày
        co_so_tac_vu._don_dep_tac_vu()
        self.assertFalse(cu.exists())
        self.assertTrue(moi.exists())
        self.assertTrue(khac.exists())

    def test_thu_muc_tam_cua_lan_chay_bi_cat(self):
        tam = self.goc / "tmp"
        for ten, cu in (("d00000000001", True), ("d00000000002", True), ("d00000000003", False), ("khong-phai-ma", True)):
            (tam / ten).mkdir(parents=True)
            (tam / ten / "k.png").write_bytes(b"x")
            if cu:
                for p in (tam / ten / "k.png", tam / ten):
                    os.utime(p, (CU, CU))
        (tam / "d00000000002" / "k.png").write_bytes(b"moi")                  # thư mục cũ nhưng bên trong còn đang ghi
        co_so_tac_vu._don_dep_tac_vu()
        self.assertEqual(sorted(d.name for d in tam.iterdir()), ["d00000000002", "d00000000003", "khong-phai-ma"])

    def test_do_dung_luong(self):
        self.thu_muc("a00000000002", bo_nho=True, so_byte=1000)
        self.tai_len("b00000000002", so_byte=500)
        with mock.patch.object(co_so_tac_vu, "_dung_luong_da_do", {}):
            dl = co_so_tac_vu.do_dung_luong()
            self.assertEqual((dl["tac_vu"], dl["tai_len"], dl["so_tac_vu"]), (1000 + len(json.dumps({"id": "x" * 12})), 500, 1))
            self.assertEqual(co_so_tac_vu.dung_luong_da_do()["tac_vu"], dl["tac_vu"])

    def test_luong_dinh_ky_tat_duoc(self):
        with mock.patch.dict(os.environ, {"DON_TAC_VU": "0"}), mock.patch.object(co_so_tac_vu.threading, "Thread") as th:
            co_so_tac_vu.start_don_dep_dinh_ky()
        th.assert_not_called()


if __name__ == "__main__":
    unittest.main()
