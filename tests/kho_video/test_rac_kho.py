"""File rác của Kho (14/12/2026): xoá hụt thì vào sổ và xoá lại được, file sót chỉ liệt kê chứ không tự xoá (`rac_kho`, `don_rac`, `tools/kiem_rac.py`).

Mọi thứ trong thư mục tạm. "File đang mở" giả bằng cách cho `Path.unlink` và `os.replace` (chuyển vào thùng rác) báo PermissionError, nên chạy được cả ngoài Windows."""

import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

from backend.kho_video.services import don_rac, kho, rac_kho
from backend.shared.tac_vu import thung_rac
from tools import kiem_rac

MB = 1024 * 1024
CU = time.time() - 5 * 86400


@contextlib.contextmanager
def dang_mo(*tep):
    """Các file này đang được chương trình khác mở: không xoá được."""
    khoa = {Path(t).resolve() for t in tep}
    that, that_os, that_chuyen = Path.unlink, os.unlink, os.replace

    def unlink(self, *a, **k):
        if self.resolve() in khoa:
            raise PermissionError(13, "file đang mở")
        return that(self, *a, **k)

    def os_unlink(p, *a, **k):
        if k.get("dir_fd") is None and Path(p).resolve() in khoa:
            raise PermissionError(13, "file đang mở")
        return that_os(p, *a, **k)

    def chuyen(tu, den, **k):
        tu_that = Path(tu).resolve()
        if any(tu_that == f or tu_that in f.parents for f in khoa):      # Windows cũng không cho đổi tên thư mục đang có file mở
            raise PermissionError(13, "file đang mở")
        return that_chuyen(tu, den, **k)
    with mock.patch.object(Path, "unlink", unlink), mock.patch.object(os, "unlink", os_unlink), mock.patch.object(os, "replace", chuyen):
        yield


class KhoTam(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.tam = Path(tam.name)
        self.goc = self.tam / "library"
        self.goc.mkdir()
        self.thung = self.tam / "thung-rac"
        va = mock.patch.object(thung_rac, "THUNG", self.thung)
        va.start()
        self.addCleanup(va.stop)

    def tep(self, rel, co=2 * MB, cu=True):
        p = self.goc / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\0" * co)
        if cu:
            os.utime(p, (CU, CU))
        return p


class ThungRacTest(KhoTam):
    """`data/thung-rac`: mỗi đợt dọn chuyển vào thùng, hết đợt thì đổ."""

    def trong(self):
        return sorted(p.name.split("-", 1)[1] for p in self.thung.iterdir()) if self.thung.is_dir() else []

    def test_bo_roi_do(self):
        a, b = self.tep("A/phim.mp4"), self.tep("B/phim.mp4")
        c = self.tep("C/tieng/vi.mp3").parent
        self.assertTrue(thung_rac.bo(a) and thung_rac.bo(b) and thung_rac.bo(c))
        self.assertEqual(self.trong(), ["phim.mp4", "phim.mp4", "tieng"], "hai file trùng tên không đè nhau")
        self.assertFalse(a.exists() or b.exists() or c.exists())
        self.assertEqual(thung_rac.dung_luong(), (3, 6 * MB))
        self.assertEqual(thung_rac.do(), 0)
        self.assertEqual((self.trong(), thung_rac.dung_luong()), ([], (0, 0)))

    def test_ten_rat_dai_van_chuyen_duoc(self):
        self.assertTrue(thung_rac.bo(self.tep("A/" + "x" * 90 + ".mp4")))

    def test_khong_chuyen_duoc_thi_bao_false(self):
        a = self.tep("A/phim.mp4")
        with dang_mo(a):
            self.assertFalse(thung_rac.bo(a))
        self.assertTrue(a.exists())
        self.assertFalse(thung_rac.bo(self.goc / "khong-co.mp4"))

    def test_chua_xoa_duoc_thi_nam_lai_trong_thung(self):
        thung_rac.bo(self.tep("A/phim.mp4"))
        with dang_mo(*self.thung.iterdir()):
            self.assertEqual(thung_rac.do(), 1)
        self.assertEqual(self.trong(), ["phim.mp4"])
        self.assertEqual(thung_rac.do(), 0)

    def test_moi_dot_don_cua_kho_deu_di_qua_thung_roi_do(self):
        with mock.patch.object(kho, "LIBRARY_DIR", self.goc), mock.patch.object(kho, "INDEX_FILE", self.goc / "index.json"), \
                mock.patch.object(kho, "_index_cache", None), mock.patch.object(thung_rac, "bo", wraps=thung_rac.bo) as bo:
            for ma, lam in (("a" * 12, kho.delete_item), ("b" * 12, kho.archive_item), ("c" * 12, lambda m: kho.exclude_items([m])),
                            ("d" * 12, lambda m: kho.clean_completed([m]))):
                with self.subTest(ma=ma):
                    bo.reset_mock()
                    p = self.tep(f"YouTube/A/{ma}.mp4")
                    kho._save_index([{"id": ma, "key": "k" + ma, "rel": f"YouTube/A/{ma}.mp4", "title": "t", **({"completed": True, "flow": {"status": "done"}} if ma[0] == "d" else {})}])
                    lam(ma)
                    self.assertFalse(p.exists())
                    self.assertIn(mock.call(p), bo.mock_calls)
                    self.assertEqual(self.trong(), [], "hết đợt thì thùng trống")


class SoXoaHutTest(KhoTam):
    def test_file_dang_mo_vao_so_roi_xoa_lai_duoc(self):
        p = self.tep("YouTube/A/phim.mp4")
        with dang_mo(p):
            self.assertEqual(rac_kho.xoa_tep(self.goc, p), 0, "chưa xoá được thì không báo đã giải phóng")
            self.assertEqual(rac_kho.thu_lai(self.goc, []), {"xoa": 0, "giai_phong": 0, "con": 1})
        self.assertEqual(rac_kho.doc_so(self.goc)["YouTube/A/phim.mp4"]["thu"], 2)
        self.assertEqual(rac_kho.thu_lai(self.goc, []), {"xoa": 1, "giai_phong": 2 * MB, "con": 0})
        self.assertFalse(p.exists())
        self.assertFalse((self.goc / rac_kho.TEN_SO).exists(), "hết việc thì gỡ sổ")

    def test_khong_xoa_lai_khi_dang_co_video_dung(self):
        p = self.tep("YouTube/A/phim.mp4")
        with dang_mo(p):
            rac_kho.xoa_tep(self.goc, p)
        rac_kho.thu_lai(self.goc, [{"id": "m", "rel": "YouTube/A/Phim.mp4"}])
        self.assertTrue(p.exists())
        self.assertEqual(rac_kho.doc_so(self.goc), {})

    def test_khong_xoa_video_moi_ghi_vao_dung_ten_cu(self):
        p = self.tep("YouTube/A/phim.mp4")
        with dang_mo(p):
            rac_kho.xoa_tep(self.goc, p)
        p.unlink()
        self.tep("YouTube/A/phim.mp4", co=3 * MB, cu=False)          # tải lại cùng tên, chưa kịp vào chỉ mục
        self.assertEqual(rac_kho.thu_lai(self.goc, [])["xoa"], 0)
        self.assertTrue(p.exists())

    def test_so_tro_ra_ngoai_kho_bi_bo(self):
        ngoai = self.tam / "ngoai.mp4"
        ngoai.write_bytes(b"x")
        (self.goc / rac_kho.TEN_SO).write_text(json.dumps({"../ngoai.mp4": {}, "": {}, ".": {}}), encoding="utf-8")
        rac_kho.thu_lai(self.goc, [])
        self.assertTrue(ngoai.exists())
        self.assertTrue(self.goc.is_dir())

    def test_con_hard_link_thi_chua_lay_lai_cho(self):
        p = self.tep("AutoReup/T/tp.mp4")
        os.link(p, self.tam / "out.mp4")
        self.assertEqual(rac_kho.xoa_tep(self.goc, p), 0)
        self.assertFalse(p.exists())

    def test_thu_muc_ban_tieng(self):
        a = self.tep("YouTube/A/phim.voice/vi.mp3")
        self.tep("YouTube/A/phim.voice/en.mp3")
        with dang_mo(a):
            self.assertEqual(rac_kho.xoa_cay(self.goc, a.parent), 2 * MB)
        self.assertEqual(list(rac_kho.doc_so(self.goc)), ["YouTube/A/phim.voice"])
        self.assertEqual(rac_kho.thu_lai(self.goc, [])["xoa"], 1)
        self.assertFalse(a.parent.exists())

    def test_xoa_va_don_muc_kho_khong_nuot_loi(self):
        """Lỗi thật: hồ sơ bị gỡ mà file đang mở nằm lại, không nơi nào biết."""
        with mock.patch.object(kho, "LIBRARY_DIR", self.goc), mock.patch.object(kho, "INDEX_FILE", self.goc / "index.json"), \
                mock.patch.object(kho, "_index_cache", None):
            for ma, lam in (("a" * 12, kho.delete_item), ("b" * 12, kho.archive_item)):
                p = self.tep(f"YouTube/A/{ma}.mp4")
                kho._save_index([{"id": ma, "rel": f"YouTube/A/{ma}.mp4", "title": "t"}])
                with dang_mo(p):
                    lam(ma)
                self.assertIn(f"YouTube/A/{ma}.mp4", rac_kho.doc_so(self.goc))
                self.assertEqual(rac_kho.thu_lai(self.goc, kho.list_items())["xoa"], 1)
                self.assertFalse(p.exists())


class FileSotTest(KhoTam):
    def muc(self):
        return [{"id": "m1", "title": "Đang dùng", "rel": "YouTube/A/a.mp4", "audio_rel": "YouTube/A/a.m4a", "voice_rel": "YouTube/A/a.voice"},
                {"id": "m2", "title": "Đã dọn", "rel": "YouTube/A/cu.mp4", "archived": {"reason": "Hoàn thành"}}]

    def test_quet(self):
        for rel in ("YouTube/A/a.mp4", "YouTube/A/a.m4a", "YouTube/A/a.voice/render/dub.mp4"):
            self.tep(rel)                                            # đang dùng
        self.tep("YouTube/A/cu.mp4", co=3 * MB)                      # hồ sơ đã dọn mà file còn
        self.tep("AutoReup/T/tp.mp4")                                # không hồ sơ nào
        self.tep("AutoReup/T/moi.mp4", cu=False)                     # vừa ghi: có thể đang tải
        self.tep("AutoReup/T/nho.mp4", co=100)
        self.tep("AutoReup/T/anh.jpg")
        ds = rac_kho.quet(self.goc, self.muc())
        self.assertEqual([x["tep"] for x in ds], ["YouTube/A/cu.mp4", "AutoReup/T/tp.mp4"])
        self.assertEqual(ds[0]["video"], {"id": "m2", "title": "Đã dọn", "ly_do": "Hoàn thành"})
        self.assertIsNone(ds[1]["video"])

    def test_nguoi_dung_chon_moi_xoa_va_chi_xoa_file_sot(self):
        dung = self.tep("YouTube/A/a.mp4")
        sot, khac = self.tep("AutoReup/T/tp.mp4"), self.tep("AutoReup/T/khac.mp4")
        ngoai = self.tam / "ngoai.mp4"
        ngoai.write_bytes(b"\0" * 2 * MB)
        with mock.patch.object(kho, "LIBRARY_DIR", self.goc), mock.patch.object(kho, "list_items", side_effect=self.muc), mock.patch.object(don_rac, "_lan_quet", {}):
            kq = don_rac.xoa(["AutoReup/T/tp.mp4", "YouTube/A/a.mp4", "../ngoai.mp4"])
            self.assertEqual([t["tep"] for t in don_rac.lan_quet()["tep"]], ["AutoReup/T/khac.mp4"])
        self.assertEqual((kq["xoa"], kq["giai_phong"], len(kq["bo_qua"])), (1, 2 * MB, 2))
        self.assertFalse(sot.exists())
        self.assertTrue(dung.exists() and khac.exists() and ngoai.exists())

    def test_tat_luong_nen(self):
        with mock.patch.dict(os.environ, {"DON_RAC_KHO": "0"}), mock.patch.object(don_rac.threading, "Thread") as th:
            don_rac.start()
        th.assert_not_called()


class KiemRacTest(KhoTam):
    """`tools/kiem_rac.py`: chỉ đọc."""

    def csdl(self, muc):
        f = self.tam / "autoreup.db"
        db = sqlite3.connect(f)
        db.execute("CREATE TABLE ban_ghi (nut TEXT, j TEXT)")
        db.executemany("INSERT INTO ban_ghi VALUES (?, ?)", [("kho_chi_muc", json.dumps(m)) for m in muc] + [("profiles", "{}")])
        db.commit()
        db.close()
        return f

    def kiem(self, muc):
        return kiem_rac.kiem(self.tam, self.goc, self.tam / "edit", self.csdl(muc))

    def test_du_sau_nhom_va_khong_xoa_gi(self):
        self.tep("YouTube/A/a.mp4")
        self.tep("AutoReup/T/tp.mp4")
        edit = self.tam / "edit"
        for d in ("jobs/a00000000001", "jobs/a00000000002", "tmp/b00000000001", "uploads"):
            (edit / d).mkdir(parents=True)
        (edit / "jobs/a00000000001/job.json").write_text(json.dumps({"status": "paused", "name": "phim"}), encoding="utf-8")
        (edit / "jobs/a00000000002/job.json").write_text(json.dumps({"status": "done"}), encoding="utf-8")
        khung = edit / "tmp/b00000000001/k.png"
        khung.write_bytes(b"1" * 10)
        for p in (khung, khung.parent):
            os.utime(p, (CU, CU))
        (edit / "uploads/1.mp4").write_bytes(b"2" * 10)
        os.link(edit / "uploads/1.mp4", edit / "uploads/2.mp4")
        self.thung.mkdir()
        (self.thung / "ab-x.mp4").write_bytes(b"3" * 7)
        truoc = sorted(str(p) for p in self.tam.rglob("*"))
        kq = self.kiem([{"id": "m", "rel": "YouTube/A/a.mp4"}])
        self.assertEqual([x["tep"] for x in kq["file_sot"]], ["AutoReup/T/tp.mp4"])
        self.assertEqual([x["ma"] for x in kq["tam_dung"]], ["a00000000001"])
        self.assertEqual([x["ma"] for x in kq["tam"]], ["b00000000001"])
        self.assertEqual([x["bytes"] for x in kq["tai_len"]], [10])
        self.assertEqual(kq["thung_rac"], {"so": 1, "bytes": 7})
        with contextlib.redirect_stdout(io.StringIO()) as ra:
            kiem_rac.in_bao_cao(kq, 1)
        self.assertIn("AutoReup/T/tp.mp4", ra.getvalue())
        self.assertEqual([p for p in sorted(str(p) for p in self.tam.rglob("*")) if not p.endswith("autoreup.db")], truoc)
        self.assertFalse(kiem_rac.co_van_de(kq, 1))
        self.assertTrue(kiem_rac.co_van_de(kq, 0.001))

    def test_file_xoa_hut_qua_lau_la_van_de(self):
        p = self.tep("YouTube/A/a.mp4")
        with dang_mo(p):
            rac_kho.xoa_tep(self.goc, p)
        kq = self.kiem([{"id": "m", "rel": "x.mp4"}])
        self.assertFalse(kiem_rac.co_van_de(kq, 1))
        self.assertTrue(kiem_rac.co_van_de({**kq, "luc": kq["luc"] + 2 * 86400}, 1))

    def test_chi_muc_trong_thi_bao_loi_chu_khong_coi_ca_kho_la_rac(self):
        self.tep("YouTube/A/a.mp4")
        with self.assertRaises(ValueError):
            self.kiem([])


if __name__ == "__main__":
    unittest.main()
