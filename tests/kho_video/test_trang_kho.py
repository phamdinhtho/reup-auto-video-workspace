"""Trang Kho theo từng trang (kho_video/services/trang_kho.py, GET /api/library?tab=...): chia tab, đếm, lọc, sắp xếp, phân trang.
Chạy trên Kho tạm ở CẢ HAI chế độ: chỉ mục trong SQLite (đường SQL, như app thật) và file JSON (đường Python), và so hai đường với nhau
trên cùng dữ liệu. Không đụng dữ liệu thật."""

import asyncio
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from backend.database import csdl_chinh, dong_bo_firebase as fb
from backend.kho_video.routes import kho as route
from backend.kho_video.services import kho as lib
from backend.kho_video.services import trang_kho


class DuLieuMau:
    """Kho mẫu đủ mọi trường hợp chia tab."""

    def _file(self, rel):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 10)
        return rel

    def _goc(self, i, platform="YouTube", channel="Kênh Ẩm Thực", title=None, added="2026-11-01T10:00:00", size=100, co_file=True, **them):
        m = {"id": i, "key": f"youtube:{i}", "url": f"https://youtu.be/{i}", "platform": platform, "channel": channel,
             "title": title or f"Video {i}", "ext": "mp4", "added_at": added, "size": size, "duration": size / 10}
        if co_file:
            m["rel"] = self._file(f"{platform or 'Khac'}/{i}.mp4")
        else:
            m["rel"] = f"{platform or 'Khac'}/{i}.mp4"
        m.update(them)
        return m

    def _tp(self, i, source_id, completed=False, added="2026-11-02T10:00:00"):
        m = {"id": i, "key": f"local:{i}", "url": "", "platform": "AutoReup", "channel": "Thành phẩm: QT", "title": f"Thành phẩm {i}",
             "ext": "mp4", "rel": self._file(f"AutoReup/{i}.mp4"), "added_at": added, "size": 50, "product": {"workflow": "QT", "source_id": source_id}}
        if completed:
            m["completed"] = True
        return m

    def du_lieu(self):
        return [
            self._goc("s1", flow={"status": "done"}, added="2026-11-01T01:00:00"),                    # mọi thành phẩm đã Hoàn thành -> tab Hoàn thành
            self._tp("p1", "s1", completed=True),
            self._goc("s2", title="Phở Hà Nội", added="2026-11-01T02:00:00", size=300),                   # chưa xử lý
            self._goc("s3", platform="Bilibili", channel="đầu bếp", flow={"status": "error"}, added="2026-11-01T03:00:00", size=200),
            self._goc("s4", platform="Bilibili", channel="", flow={"status": "running"}, added="2026-11-01T04:00:00"),   # "Không rõ kênh"
            self._goc("s5", platform="Douyin", co_file=False, excluded={"at": "2026-11-03T00:00:00"}, archived={"reason": "Loại bỏ"}),
            self._goc("s6", co_file=False, completed=True, archived={"reason": "Dọn"}, flow={"status": "done"}),   # Hoàn thành đã dọn
            self._goc("s7", flow={"status": "done"}, added="2026-11-01T05:00:00"),                    # thành phẩm chưa Hoàn thành -> vẫn ở Video gốc
            self._tp("p2", "s7"),
            self._goc("s8", split_into=["s8a", "s8b"], added="2026-11-01T06:00:00", size=900),         # đã chia
            self._goc("s8a", title="Video s8 (1/2)", part_of={"source_id": "s8", "so_phan": 1, "tong": 2}, flow={"status": "done"}),
            self._goc("s8b", title="Video s8 (2/2)", part_of={"source_id": "s8", "so_phan": 2, "tong": 2}),
            {"id": "p3", "key": "local:p3", "url": "", "platform": "AutoReup", "channel": "Đã xử lý", "title": "Nối video",
             "ext": "mp4", "rel": self._file("AutoReup/p3.mp4"), "added_at": "2026-11-02T03:00:00", "size": 70},   # chia/nối: thành phẩm theo nền tảng
            self._goc("s9", platform="", channel="Kênh Lạ", added="2026-11-01T07:00:00"),             # nền tảng rỗng -> "Khác"
            self._goc("s10", channel="Ăn Vặt", co_file=False, added="2026-11-01T08:00:00"),           # mất file (không phải đã dọn)
            self._goc("s11", co_file=False, archived={"reason": "Xoá file, giữ link"}, added="2026-11-01T09:00:00"),   # đã dọn, chưa Hoàn thành
        ]

    def ids(self, **k):
        return [i["id"] for i in trang_kho.trang(**k)["items"]]


class QuyTacChung(DuLieuMau):
    """Các test dùng chung cho hai chế độ lưu chỉ mục."""

    def setUp(self):
        self.dung_kho()
        lib._save_index(self.du_lieu())

    def test_chia_tab_va_so_tren_tab(self):
        self.assertEqual(sorted(self.ids(tab="source", limit=500)), ["s10", "s2", "s3", "s4", "s7", "s8", "s8a", "s8b", "s9"])
        self.assertEqual(sorted(self.ids(tab="product")), ["p2", "p3"])
        self.assertEqual(sorted(self.ids(tab="completed")), ["p1", "s1"])                        # đã dọn bị ẩn
        self.assertEqual(sorted(self.ids(tab="completed", cleaned=True)), ["p1", "s1", "s6"])
        self.assertEqual(self.ids(tab="excluded"), ["s5"])
        d = trang_kho.trang(tab="source")
        self.assertEqual(d["counts"], {"source": 9, "source_cleaned": 1, "product": 2, "excluded": 1, "cleaned": 1, "completed": 2, "cho_don": 0})
        self.assertEqual(self.ids(tab="cho_don"), [])                                           # chưa kiểm cụm nào
        self.assertEqual({k: v for k, v in trang_kho.trang(tab="source", cleaned=True)["counts"].items() if k in ("source", "completed")},
                         {"source": 10, "completed": 3})
        self.assertEqual(d["status_counts"], {"": 9, "todo": 5, "active": 1, "done": 2, "error": 1})   # todo = none + error (s8 đã chia không tính)

    def test_video_goc_da_don_an_tru_khi_bat_hien(self):
        # Video gốc đã xoá file giữ link mà chưa Hoàn thành (dọn tay, dấu quy trình bị đặt lại) từng vẫn hiện ở Video gốc kèm nhãn "Mất file"
        self.assertNotIn("s11", self.ids(tab="source", limit=500))
        self.assertIn("s10", self.ids(tab="source", limit=500))                    # mất file thật (không dọn) vẫn hiện
        d = trang_kho.trang(tab="source", cleaned=True, limit=500)
        self.assertIn("s11", [i["id"] for i in d["items"]])
        self.assertEqual((d["total"], d["tab_total"]), (10, 10))
        self.assertTrue(next(i for i in d["items"] if i["id"] == "s11")["archived"])
        # lọc trạng thái luôn bỏ mục đã dọn: "Chờ xử lý" không có video không còn file để xử lý
        self.assertEqual(sorted(self.ids(tab="source", status="todo", cleaned=True)), ["s10", "s2", "s3", "s8b", "s9"])

    def test_loc_trang_thai_chi_ap_cho_video_goc(self):
        self.assertEqual(sorted(self.ids(tab="source", status="active")), ["s4"])
        self.assertEqual(sorted(self.ids(tab="source", status="todo")), ["s10", "s2", "s3", "s8b", "s9"])
        self.assertEqual(sorted(self.ids(tab="product", status="active")), ["p2", "p3"])

    def test_tim_khong_phan_biet_hoa_thuong_ca_chu_co_dau_va_ten_kenh(self):
        self.assertEqual(self.ids(tab="source", q="PHỞ"), ["s2"])
        self.assertEqual(self.ids(tab="source", q="ĐẦU BẾP"), ["s3"])            # tìm theo tên kênh
        self.assertEqual(self.ids(tab="source", q="100%"), [])                   # ký tự đặc biệt của LIKE không thành ký tự đại diện
        d = trang_kho.trang(tab="source", q="phở")
        self.assertEqual((d["total"], d["tab_total"]), (1, 9))

    def test_bo_loc_nen_tang_kenh_va_danh_sach_chon(self):
        d = trang_kho.trang(tab="source")
        self.assertEqual(d["platforms"], ["Bilibili", "Khác", "YouTube"])
        self.assertEqual(d["channels"], ["Ăn Vặt", "đầu bếp", "Kênh Ẩm Thực", "Kênh Lạ", "Không rõ kênh"])
        d = trang_kho.trang(tab="source", platform="Bilibili")
        self.assertEqual(d["channels"], ["đầu bếp", "Không rõ kênh"])
        self.assertEqual(sorted(i["id"] for i in d["items"]), ["s3", "s4"])
        self.assertEqual(self.ids(tab="source", platform="Bilibili", channel="Không rõ kênh"), ["s4"])

    def test_thu_tu_nen_tang_kenh_roi_moi_nhat_va_cac_cach_sap(self):
        # Bilibili < Khác < YouTube; trong YouTube "Ăn Vặt" < "Kênh Ẩm Thực" (bỏ dấu); trong kênh mới nhất trước (s8a, s8b thêm lúc 10:00), trùng giờ theo mã
        self.assertEqual(self.ids(tab="source", limit=500), ["s3", "s4", "s9", "s10", "s8a", "s8b", "s8", "s7", "s2"])
        self.assertEqual(self.ids(tab="source", platform="YouTube", channel="Kênh Ẩm Thực", sort="size"), ["s8", "s2", "s8a", "s8b", "s7"])
        self.assertEqual(self.ids(tab="source", platform="YouTube", channel="Kênh Ẩm Thực", sort="title"), ["s2", "s7", "s8", "s8a", "s8b"])
        self.assertEqual(self.ids(tab="source", platform="Bilibili", sort="status"), ["s3", "s4"])

    def test_phan_trang_noi_lai_dung_thu_tu_khong_trung(self):
        du = self.ids(tab="source", limit=500)
        gom, offset = [], 0
        while True:
            d = trang_kho.trang(tab="source", offset=offset, limit=2)
            gom += [i["id"] for i in d["items"]]
            offset += 2
            if not d["has_more"]:
                break
        self.assertEqual(gom, du)
        self.assertEqual(trang_kho.trang(tab="source", offset=100)["items"], [])

    def test_tong_tung_nhom_tinh_tren_ket_qua_da_loc_khong_chi_trang(self):
        d = trang_kho.trang(tab="source", limit=1)
        nhom = {(g["platform"], g["channel"]): (g["n"], g["bytes"]) for g in d["groups"]}
        self.assertEqual(nhom[("YouTube", "Kênh Ẩm Thực")], (5, 300 + 100 + 900 + 100 + 100))     # s2, s7, s8, s8a, s8b
        self.assertEqual((d["total"], d["bytes"]), (9, sum(nhom_[1] for nhom_ in nhom.values())))
        self.assertEqual(len(d["items"]), 1)

    def test_truong_them_cho_giao_dien(self):
        d = {i["id"]: i for i in trang_kho.trang(tab="source", limit=500)["items"]}
        self.assertTrue(d["s7"]["has_product"])
        self.assertFalse(d["s2"]["has_product"])
        self.assertFalse(d["s7"]["completed_unit"])
        self.assertTrue(d["s10"]["missing"])
        self.assertEqual([(p["id"], p["flow"]) for p in d["s8"]["split_parts"]], [("s8a", "done"), ("s8b", None)])
        hoan_thanh = {i["id"]: i for i in trang_kho.trang(tab="completed")["items"]}
        self.assertTrue(hoan_thanh["s1"]["completed_unit"])
        tp = {i["id"]: i for i in trang_kho.trang(tab="product")["items"]}
        self.assertEqual(tp["p2"]["source"], {"flow": lib._public_flow(lib.get_item("s7")), "missing": False})

    def test_route_co_tab_tra_mot_trang_khong_co_tab_tra_ca_kho(self):
        k = dict(q="", platform="", channel="", status="", sort="", cleaned=False, quy_trinh_loc="", offset=0, limit=2)
        d = asyncio.run(route.api_library_list(tab="source", **k))
        self.assertEqual((len(d["items"]), d["total"], d["has_more"]), (2, 9, True))
        for khoa in ("jobs", "crawls", "dir", "counts", "status_counts", "groups"):
            self.assertIn(khoa, d)
        ca = asyncio.run(route.api_library_list(tab=None, **k))
        self.assertEqual(ca["count"], len(self.du_lieu()))
        self.assertNotIn("counts", ca)

    def test_tab_cho_don_la_cum_hoan_thanh_da_kiem_du(self):
        """Tab Chờ dọn (06/12/2026): cụm Hoàn thành (video gốc + thành phẩm) đã thấy đủ bài trên mọi nền tảng rời tab Hoàn thành sang tab này."""
        self.assertEqual(sorted(self.ids(tab="cho_don", cum_du={"s1"})), ["p1", "s1"])
        self.assertEqual(self.ids(tab="completed", cum_du={"s1"}), [])
        self.assertEqual(self.ids(tab="completed", cum_du={"s1"}, cleaned=True), ["s6"])
        c = trang_kho.trang(tab="source", cum_du={"s1"})["counts"]
        self.assertEqual((c["completed"], c["cho_don"], c["cleaned"]), (0, 2, 1))
        # cụm đã dọn luôn ở Hoàn thành (bật "Hiện video đã dọn"), không sang Chờ dọn; mã không phải cụm Hoàn thành không đổi gì
        self.assertEqual(self.ids(tab="cho_don", cum_du={"s6", "s2", "s7"}), [])
        self.assertEqual(sorted(self.ids(tab="completed", cum_du={"s6"}, cleaned=True)), ["p1", "s1", "s6"])
        self.assertEqual(sorted(self.ids(tab="source", limit=500, cum_du={"s7"})), sorted(self.ids(tab="source", limit=500)))
        k = dict(q="", platform="", channel="", status="", sort="", cleaned=False, quy_trinh_loc="", offset=0, limit=500)
        with mock.patch("backend.tu_dong_hoa.services.kiem_bai_dang.cum_da_len_du", return_value={"s1"}):
            r = asyncio.run(route.api_library_list(tab="cho_don", **k))
        self.assertEqual((sorted(i["id"] for i in r["items"]), r["counts"]["cho_don"]), (["p1", "s1"], 2))

    def test_loc_theo_quy_trinh_bang_tap_ma(self):
        """Bộ lọc Quy trình (29/11/2026): route tính tập mã (`quy_trinh.ma_muc_theo_quy_trinh`), trang chỉ lấy các mã đó; số trên tab không đổi."""
        goc = trang_kho.trang(tab="source", limit=500)
        d = trang_kho.trang(tab="source", limit=500, chi_ma={"s2", "s3", "p2"})
        self.assertEqual(sorted(i["id"] for i in d["items"]), ["s2", "s3"])                         # p2 là thành phẩm: không thuộc tab này
        self.assertEqual((d["total"], d["counts"], d["status_counts"]), (2, goc["counts"], goc["status_counts"]))
        self.assertEqual(self.ids(tab="product", chi_ma=set()), [])
        k = dict(q="", platform="", channel="", status="", sort="", cleaned=False, offset=0, limit=500)
        with mock.patch("backend.tu_dong_hoa.services.quy_trinh.ma_muc_theo_quy_trinh", return_value={"s9"}) as tinh:
            r = asyncio.run(route.api_library_list(tab="source", quy_trinh_loc="khac", **k))
        tinh.assert_called_once_with("khac")
        self.assertEqual([i["id"] for i in r["items"]], ["s9"])


class TrangKhoTrenSqliteTest(QuyTacChung, unittest.TestCase):
    """Chỉ mục trong SQLite như app thật: đi đường SQL, và đường Python phải ra đúng như vậy trên cùng dữ liệu."""

    def dung_kho(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "library"                 # phải là <data>/library thì chỉ mục mới vào SQLite
        self.root.mkdir()
        self._patches = [
            mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
            mock.patch.object(lib, "_index_cache", None),
            mock.patch.object(fb, "THU_MUC_DU_LIEU", self.base), mock.patch.object(csdl_chinh, "THU_MUC_DU_LIEU", self.base),
            mock.patch.object(csdl_chinh, "DB_FILE", self.base / "autoreup.db"), mock.patch.object(csdl_chinh, "_da_khoi_tao", set()),
            mock.patch.dict(os.environ, {"FIREBASE_SYNC": "0"}),
        ]
        for p in self._patches:
            p.start()
        for k in ("LIBRARY_DIR", "SQLITE_CHINH", "FIREBASE_DB_URL", "FIREBASE_PRIMARY"):
            os.environ.pop(k, None)
        with csdl_chinh._khoa_bo_nho:
            csdl_chinh._bo_nho.clear()
        self.addCleanup(self.don_kho)

    def don_kho(self):
        with csdl_chinh._khoa_bo_nho:
            csdl_chinh._bo_nho.clear()
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_dung_duong_sql_va_cot_moi_co_gia_tri(self):
        self.assertTrue(trang_kho.dung_sql())
        self.assertEqual(trang_kho.trang(tab="source")["source"], "sql")
        db = sqlite3.connect(str(self.base / "autoreup.db"))
        try:
            hang = {r[0]: r[1:] for r in db.execute("SELECT khoa, da_loai_bo, da_don, so_phan_chia FROM ban_ghi WHERE nut='kho_chi_muc'")}
        finally:
            db.close()
        self.assertEqual(hang["s5"], (1, 1, 0))
        self.assertEqual(hang["s6"], (0, 1, 0))
        self.assertEqual(hang["s8"], (0, 0, 2))
        self.assertEqual(hang["s2"], (0, 0, 0))

    def test_duong_sql_va_duong_python_giong_het(self):
        tham = [dict(tab=t) for t in trang_kho.TABS] + [
            dict(tab="completed", cleaned=True), dict(tab="source", cleaned=True), dict(tab="source", cleaned=True, status="todo"),
            dict(tab="source", status="todo"), dict(tab="source", q="video"), dict(tab="source", q="KÊNH"),
            dict(tab="source", platform="YouTube"), dict(tab="source", platform="YouTube", channel="Kênh Ẩm Thực", sort="duration"),
            dict(tab="source", sort="status"), dict(tab="source", sort="title"), dict(tab="source", offset=3, limit=4), dict(tab="product", sort="size"),
        ]
        for t in tham:
            k = {"q": "", "platform": "", "channel": "", "status": "", "sort": "", "cleaned": False, "offset": 0, "limit": 60, **t}
            a = trang_kho._trang_sql(*(k[x] for x in ("tab", "q", "platform", "channel", "status", "sort", "cleaned", "offset", "limit")))
            b = trang_kho._trang_python(*(k[x] for x in ("tab", "q", "platform", "channel", "status", "sort", "cleaned", "offset", "limit")))
            a.pop("source"), b.pop("source")
            a["groups"] = sorted((g["platform"], g["channel"], g["n"], g["bytes"]) for g in a["groups"])
            b["groups"] = sorted((g["platform"], g["channel"], g["n"], g["bytes"]) for g in b["groups"])
            self.assertEqual(a, b, t)
        for t in (dict(tab="cho_don"), dict(tab="completed"), dict(tab="completed", cleaned=True), dict(tab="source")):
            k = {"q": "", "platform": "", "channel": "", "status": "", "sort": "", "cleaned": False, "offset": 0, "limit": 60, **t}
            a = trang_kho._trang_sql(*(k[x] for x in ("tab", "q", "platform", "channel", "status", "sort", "cleaned", "offset", "limit")), None, {"s1", "s6"})
            b = trang_kho._trang_python(*(k[x] for x in ("tab", "q", "platform", "channel", "status", "sort", "cleaned", "offset", "limit")), None, {"s1", "s6"})
            a.pop("source"), b.pop("source")
            a["groups"] = sorted((g["platform"], g["channel"], g["n"], g["bytes"]) for g in a["groups"])
            b["groups"] = sorted((g["platform"], g["channel"], g["n"], g["bytes"]) for g in b["groups"])
            self.assertEqual(a, b, ("cum_du", t))


class TrangKhoTrenFileTest(QuyTacChung, unittest.TestCase):
    """Chỉ mục là file JSON (SQLITE_CHINH=0 hoặc thư mục Kho ngoài data/): đi đường Python, cùng kết quả."""

    def dung_kho(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        self.addCleanup(self.don_kho)

    def don_kho(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_dung_duong_python(self):
        self.assertFalse(trang_kho.dung_sql())
        self.assertEqual(trang_kho.trang(tab="source")["source"], "bo_nho")


if __name__ == "__main__":
    unittest.main()
