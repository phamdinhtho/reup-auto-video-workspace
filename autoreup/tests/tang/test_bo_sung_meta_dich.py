"""Bù bản ghi bước "Viết lại tên và mô tả" cho video ở chế độ dịch đã xử lý trước 16/11/2026 (`bo_sung_cong_doan.bo_sung_meta_che_do_dich`): từ ngày đó bước này
là bước bắt buộc của thành phẩm; thiếu bản ghi thì cổng Studio chặn và quy trình tự xử lý lại hàng loạt. Kho tạm, dấu "đã chạy" giả: không đụng dữ liệu thật."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.kho_video.services import kho as lib
from backend.tang.services import bo_sung_cong_doan as bs

DUB = {"mode": "dub", "render": True, "save_product": True, "langs": ["vi"]}


class BoSungMetaDichTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        for ten in ("a", "b", "c", "d", "e"):
            (root / f"{ten}.mp4").write_bytes(b"v")
        self.dau: dict = {}
        for p in (mock.patch.object(lib, "LIBRARY_DIR", root), mock.patch.object(lib, "INDEX_FILE", root / "index.json"), mock.patch.object(lib, "_index_cache", None),
                  mock.patch.object(bs.lich_tang, "lay_meta", side_effect=lambda k: self.dau.get(k)),
                  mock.patch.object(bs.lich_tang, "dat_meta", side_effect=lambda k, v: self.dau.__setitem__(k, v)),
                  mock.patch.object(bs.san_sang, "_tuy_chon", side_effect=lambda n: ({**DUB, "mode": "original"} if n["id"] == "e" else DUB, "W"))):
            p.start()
            self.addCleanup(p.stop)
        muc = [{"id": k, "title": k, "rel": f"{k}.mp4", "ext": "mp4", "size": 1} for k in ("a", "b", "c", "d", "e")]
        muc[0]["stages"] = {"translate": {"status": "success", "sig": "x"}}           # đã qua bước dịch
        muc[1]["flow"] = {"status": "error", "job_id": "j1"}                            # đã có tác vụ lồng tiếng (lỗi sau đó)
        muc[3]["stages"] = {"meta": {"status": "success", "sig": "cu"}}               # đã có bản ghi: để nguyên
        muc[4]["stages"] = {"translate": {"status": "success", "sig": "x"}}            # chế độ giữ video gốc: không đụng
        muc.append({"id": "p", "title": "tp", "rel": "a.mp4", "ext": "mp4", "size": 1, "product": {"workflow": "W", "source_id": "c"}})   # c có thành phẩm
        lib._save_index(muc)

    def test_chi_bu_video_che_do_dich_co_bang_chung_va_chi_mot_lan(self):
        self.assertEqual(bs.bo_sung_meta_che_do_dich(), 3)                               # a, b, c
        for k in ("a", "b", "c"):
            rec = lib.get_item(k)["stages"]["meta"]
            self.assertEqual((rec["status"], rec["sig"]), ("success", chuan.signatures(lib.get_item(k), DUB)["meta"]), k)
        self.assertEqual(lib.get_item("d")["stages"]["meta"]["sig"], "cu")
        self.assertNotIn("meta", lib.get_item("e")["stages"])
        self.assertNotIn("stages", lib.get_item("p"))
        self.assertEqual(bs.bo_sung_meta_che_do_dich(), 0)                               # đã có dấu: không chạy lại

    def test_khong_co_bang_chung_thi_khong_ghi(self):
        lib._save_index([{"id": "z", "title": "z", "rel": "a.mp4", "ext": "mp4", "size": 1}])
        self.assertEqual(bs.bo_sung_meta_che_do_dich(), 0)
        self.assertNotIn("stages", lib.get_item("z"))


if __name__ == "__main__":
    unittest.main()
