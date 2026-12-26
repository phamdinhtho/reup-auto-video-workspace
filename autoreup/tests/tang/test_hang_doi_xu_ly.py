"""Hàng đợi xử lý (`tang/services/hang_doi_xu_ly.py`, GET /api/tang/xu_ly/hang-doi): lượt nào đang chạy, lượt nào đang đợi, mỗi lượt sẽ lấy video nào.

12/12/2026, người dùng: "tới lịch thì thêm video đó vào hàng đợi xử lý khi mà xử lý video đang xử lý video khác". Phần xem trước phải nói ĐÚNG như máy làm, nên có
test chạy `_run` thật (chỉ giả bước xử lý từng video) rồi so với danh sách đã xem trước."""

import asyncio
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.database import csdl_lich_tang
from backend.he_thong.services import lich_tang
from backend.kho_video.services import kho as lib
from backend.tang.routes import tang as route
from backend.tang.services import gioi_han_kho, hang_doi_xu_ly
from backend.tu_dong_hoa.services import quy_trinh
from tests.kho_video.test_kho_loai_bo import DungKho


def _wf(ma, ten, kenh, limit=1, **kw):
    return {"id": ma, "name": ten, "sources": [f"YouTube/{kenh}"], "options": {"mode": "original", "langs": ["vi"], **kw.pop("options", {})}, "limit": limit, "history": [], **kw}


class _Chung(DungKho, unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.root = Path(tam.name) / "kho"
        self.root.mkdir()
        self.wfs = [_wf("wA", "Trẻ em", "A", limit=2), _wf("wB", "Tán gái đường phố", "B"), _wf("wC", "Thơ Phạm Review", "C")]
        self.con_duoc = {}                                        # mã quy trình -> còn được xử lý mấy video mới (giới hạn tồn thành phẩm); thiếu = không giới hạn
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None), mock.patch.object(lib, "thieu_cho", return_value=None),
                  mock.patch.object(quy_trinh, "HANG_CHO_FILE", Path(tam.name) / "hang_cho_quy_trinh.json"),
                  mock.patch.object(quy_trinh, "_load", side_effect=lambda: self.wfs),
                  mock.patch.object(quy_trinh, "_save", side_effect=lambda ds: setattr(self, "wfs", ds)),
                  mock.patch.dict(quy_trinh._runs, {}, clear=True), mock.patch.object(quy_trinh, "_active", None),
                  mock.patch.object(quy_trinh, "_dang_bat_dau", None),
                  mock.patch.object(gioi_han_kho, "con_duoc_xu_ly", side_effect=lambda ma=None: self.con_duoc.get(ma)),
                  mock.patch.object(gioi_han_kho, "doc", return_value={"cho_dang": 5, "chua_xu_ly": 0}),
                  mock.patch.object(csdl_lich_tang, "DB_FILE", Path(tam.name) / "lich_tang.db"), mock.patch.object(csdl_lich_tang, "_da_khoi_tao", set()),
                  mock.patch.dict(lich_tang._dang_ky, {}, clear=True), mock.patch.dict(lich_tang._cho_luc, {}, clear=True),
                  mock.patch.object(lich_tang, "NHIP_CHO", 0.01)):
            p.start()
            self.addCleanup(p.stop)
        lich_tang.dang_ky("xu_ly", "chay_quy_trinh", lambda ts: None, "chạy quy trình")
        lich_tang.dang_ky("xu_ly", "kiem_phien_ai", lambda ts: None, "kiểm AI")

    def _kho(self, *muc):
        lib._save_index(list(muc))

    def _video(self, i, kenh, phut=10, **extra):
        return self._source(i, f"https://youtu.be/{i:x<11}", channel=kenh, duration=phut * 60, added_at=f"2026-10-01T10:{int(i[1:]):02d}:00", **extra)

    def _viec(self, ten, wf_id=None, **kw):
        loai = "chay_quy_trinh" if wf_id else "kiem_phien_ai"
        return lich_tang.tao("xu_ly", loai, ten, bat=kw.pop("bat", True), tham_so={"workflow_id": wf_id} if wf_id else {}, **kw)["id"]

    def _den_gio(self, viec_id, phut_truoc):
        with csdl_lich_tang.phien() as s:
            s.get(lich_tang.Viec, viec_id).lan_toi = time.time() - phut_truoc * 60

    def _dang_chay(self, wf_id, items=(), trigger="manual", **kw):
        run = {"id": "lan1", "status": "running", "trigger": trigger, "started_at": time.time() - 60, "finished_at": None, "cancel": False, "items": list(items),
               "ok": 0, "failed": 0, "skipped": 0, "error": None, "stage": None, "crawl": None, "only_ids": None, **kw}
        quy_trinh._runs[wf_id] = run
        quy_trinh._active = wf_id
        return run

    def _ma(self, luot):
        return [v["id"] for v in luot["video"]]


class LichTangTest(_Chung):
    def test_viec_toi_gio_ma_chua_chay_thi_co_co_den_han(self):
        a, b = self._viec("a", "wA"), self._viec("b", "wB", bat=False)
        self.assertEqual([v["den_han"] for v in lich_tang.danh_sach("xu_ly")], [False, False])       # chưa tới giờ / đang tắt
        self._den_gio(a, 5)
        self._den_gio(b, 5)
        self.assertEqual({v["id"]: v["den_han"] for v in lich_tang.danh_sach("xu_ly")}, {a: True, b: False})

    def test_viec_dang_chay_theo_lich_khong_tinh_la_dang_doi(self):
        """`lan_toi` chỉ đổi SAU khi chạy xong, nên trong lúc chạy nó vẫn là giờ đã qua."""
        a, b = self._viec("a", "wA"), self._viec("b", "wB")
        self._den_gio(a, 5)
        self._den_gio(b, 2)
        thay = []
        lich_tang.dang_ky("xu_ly", "chay_quy_trinh", lambda ts: thay.append(lich_tang.hang_doi("xu_ly")), "chạy quy trình")
        self.assertEqual(lich_tang.quet_den_han("xu_ly"), 2)
        self.assertEqual((thay[0]["dang_chay"]["id"], [v["id"] for v in thay[0]["den_han"]]), (a, [b]))
        self.assertEqual((thay[1]["dang_chay"]["id"], thay[1]["den_han"]), (b, []))
        self.assertIsNone(lich_tang.hang_doi("xu_ly")["dang_chay"])

    def test_viec_bam_tay_luc_tang_ban_co_gio_bat_dau_cho(self):
        a = self._viec("a", "wA", bat=False)
        self.assertTrue(lich_tang._khoa_tang["xu_ly"].acquire(blocking=False))
        try:
            lich_tang.chay_ngay("xu_ly", a)
            v = lich_tang.hang_doi("xu_ly")["tay"]
            self.assertEqual([(x["id"], x["cho"]) for x in v], [(a, 1)])
            self.assertAlmostEqual(v[0]["cho_tu"], time.time(), delta=5)
            lich_tang.bo_cho("xu_ly", a)
            self.assertEqual((lich_tang.hang_doi("xu_ly")["tay"], lich_tang._cho_luc), ([], {}))
        finally:
            lich_tang._khoa_tang["xu_ly"].release()


class XemTruocTest(_Chung):
    def _xem(self, *luot):
        return quy_trinh.xem_truoc_hang([{"workflow_id": w, "trigger": t, "only_ids": ids} for w, t, ids in luot])

    def test_moi_luot_lay_dung_gioi_han_va_khong_ke_trung_video(self):
        self._kho(*(self._video(f"a{n}", "A") for n in range(1, 6)), self._video("b1", "B"))
        l = self._xem(("wA", "auto", None), ("wB", "auto", None), ("wA", "manual", None))
        self.assertEqual([self._ma(x) for x in l], [["a1", "a2"], ["b1"], ["a3", "a4"]])
        self.assertEqual([x["ghi_chu"] for x in l], [None, None, None])

    def test_video_lan_dang_chay_se_lam_thi_luot_sau_khong_ke_lai(self):
        self._kho(*(self._video(f"a{n}", "A") for n in range(1, 6)))
        self._dang_chay("wA", [{"id": "a1", "status": "done"}, {"id": "a2", "status": "running"}, {"id": "a3", "status": "queued"}, {"id": "a4", "status": "error"}])
        self.assertEqual(self._ma(self._xem(("wA", "auto", None))[0]), ["a1", "a4"])     # a1 chưa có dấu xong trong Kho mẫu; a4 lỗi nên được thử lại

    def test_thu_tu_nguoi_dung_xep_va_video_chi_dinh(self):
        self._kho(*(self._video(f"a{n}", "A") for n in range(1, 6)))
        self.wfs[0]["thu_tu"] = ["a5", "a3"]
        l = self._xem(("wA", "manual", ["a2", "khong-co", "a1"]), ("wA", "auto", None))
        self.assertEqual([self._ma(x) for x in l], [["a2", "a1"], ["a5", "a3"]])

    def test_gioi_han_ton_thanh_pham_chi_cat_luot_tu_dong(self):
        self._kho(*(self._video(f"a{n}", "A") for n in range(1, 4)))
        self.con_duoc["wA"] = 0
        tu_dong, tay = self._xem(("wA", "auto", None))[0], self._xem(("wA", "manual", None))[0]
        self.assertEqual(tu_dong["video"], [])
        self.assertIn("5 thành phẩm chờ đăng", tu_dong["ghi_chu"])
        self.assertEqual((self._ma(tay), tay["ghi_chu"]), (["a1", "a2"], None))

    def test_video_dai_bao_truoc_se_chia_may_phan(self):
        self._kho(self._video("c1", "C", phut=300), self._video("a1", "A", phut=300))
        self.wfs[2]["options"].update(split_over_min=60, split_part_min=30)
        l = self._xem(("wC", "auto", None), ("wA", "auto", None))
        self.assertEqual([x["video"][0]["so_phan"] for x in l], [10, None])

    def test_mot_luot_loi_khong_lam_hong_luot_khac(self):
        self._kho(self._video("b1", "B"))
        self.wfs[0]["options"] = {"langs": "sai kiểu"}
        l = self._xem(("wA", "auto", None), ("da-xoa", "auto", None), ("wB", "auto", None))
        self.assertIn("Không xem trước được", l[0]["ghi_chu"])
        self.assertIn("đã xoá", l[1]["ghi_chu"])
        self.assertEqual(self._ma(l[2]), ["b1"])

    def test_lan_chay_that_lay_dung_cac_video_da_xem_truoc(self):
        self._kho(*(self._video(f"a{n}", "A") for n in range(1, 6)))
        self.wfs[0]["thu_tu"] = ["a4"]
        for trigger, con in (("manual", None), ("auto", 1), ("auto", None)):
            self.con_duoc["wA"] = con
            truoc = self._ma(self._xem(("wA", trigger, None))[0])
            run = self._dang_chay("wA", trigger=trigger)
            with mock.patch.object(quy_trinh, "_process_item", side_effect=lambda i, o, n, st, r: st.update(status="done")), \
                    mock.patch.object(quy_trinh, "khoi_phuc_video_da_dang", return_value=[]):
                quy_trinh._run(self.wfs[0], run)
            self.assertEqual([m["id"] for m in run["items"]], truoc, (trigger, con))
            self.assertIsNone(run["error"])
        self.assertEqual(truoc, ["a4", "a1"])

    def test_lan_chay_that_lam_het_cac_phan_cua_mot_video_truoc(self):
        """Phần 1 của mọi video về Kho trước, phần 2 về sau: lần chạy vẫn lấy phần 1, 2 của video đầu (12/12/2026)."""
        phan = lambda i, bv, p: self._video(i, "A", nhieu_phan={"bvid": bv, "p": p, "tong": 2})
        self._kho(phan("a1", "BVa", 1), phan("a2", "BVb", 1), phan("a3", "BVa", 2), phan("a4", "BVb", 2))
        truoc = self._ma(self._xem(("wA", "auto", None))[0])
        run = self._dang_chay("wA", trigger="auto")
        with mock.patch.object(quy_trinh, "_process_item", side_effect=lambda i, o, n, st, r: st.update(status="done")), \
                mock.patch.object(quy_trinh, "khoi_phuc_video_da_dang", return_value=[]):
            quy_trinh._run(self.wfs[0], run)
        self.assertEqual(([m["id"] for m in run["items"]], truoc), (["a1", "a3"], ["a1", "a3"]))


class HangDoiTest(_Chung):
    def test_lich_toi_gio_luc_may_dang_chay_video_khac(self):
        """Đúng tình huống người dùng hỏi: 22:00 đang xử lý, 22:20 và 22:40 tới giờ thì hai lượt đó đứng chờ, kèm video sẽ lấy."""
        self._kho(self._video("a1", "A"), self._video("a2", "A"), self._video("b1", "B"), self._video("c1", "C"))
        dang, som, muon = self._viec("Thơ Phạm Review · Xử lý", "wC"), self._viec("Tán gái · Xử lý", "wB"), self._viec("Trẻ em · Xử lý", "wA")
        for ma, phut in ((dang, 40), (som, 20), (muon, 5)):
            self._den_gio(ma, phut)
        ra = {}

        def chay(ts):
            if ts["workflow_id"] == "wC":
                self._dang_chay("wC", [{"id": "c1", "title": "Gốc c1", "platform": "YouTube", "status": "running", "stage": "Dịch", "percent": 40.0}], trigger="auto")
                ra.update(hang_doi_xu_ly.xem())
                quy_trinh._active = None
        lich_tang.dang_ky("xu_ly", "chay_quy_trinh", chay, "chạy quy trình")
        lich_tang.quet_den_han("xu_ly")
        (d,) = ra["dang_chay"]
        self.assertEqual((d["loai"], d["nguon"], d["ten"], d["viec_id"], d["video"][0]["id"], d["video"][0]["dang"]), ("quy_trinh", "lich", "Thơ Phạm Review", dang, "c1", "Dịch"))
        self.assertEqual([(l["vi_tri"], l["nguon"], l["ten"], l["viec_id"], self._ma(l)) for l in ra["cho"]],
                         [(1, "lich", "Tán gái đường phố", som, ["b1"]), (2, "lich", "Trẻ em", muon, ["a1", "a2"])])
        self.assertAlmostEqual(ra["cho"][0]["cho_tu"], time.time() - 20 * 60, delta=10)
        self.assertTrue({"trigger", "only_ids"}.isdisjoint(ra["cho"][0]))

    def test_dang_chay_tay_thi_viec_lich_toi_gio_nam_trong_hang_quy_trinh(self):
        """Máy bận một lần bấm tay: việc lịch đã "chạy" (giữ khoá tầng) nhưng quy trình của nó mới chỉ đứng chờ. Phải hiện MỘT lượt chờ, không phải đang chạy."""
        self._kho(self._video("b1", "B"), self._video("a1", "A"), self._video("c1", "C"))
        self._dang_chay("wC", [{"id": "c1", "status": "running"}])
        viec, sau = self._viec("Tán gái · Xử lý", "wB"), self._viec("Trẻ em · Xử lý", "wA")
        self._den_gio(viec, 3)
        self._den_gio(sau, 1)
        ra = {}

        def chay(ts):
            if not ra:
                self.assertEqual(quy_trinh.run_now(ts["workflow_id"], "auto")["status"], "queued")
                ra.update(hang_doi_xu_ly.xem())
                ds = lich_tang.danh_sach("xu_ly")
                ra.update(so=hang_doi_xu_ly.danh_dau(ds), cho_may={v["id"]: v["cho_may"] for v in ds})
                quy_trinh.cancel_run(ts["workflow_id"])
        lich_tang.dang_ky("xu_ly", "chay_quy_trinh", chay, "chạy quy trình")
        with mock.patch.object(lib, "require_library"):
            lich_tang.quet_den_han("xu_ly")
        self.assertEqual([(d["ten"], d["nguon"], d["viec_id"]) for d in ra["dang_chay"]], [("Thơ Phạm Review", "tay", None)])
        self.assertEqual([(l["ten"], l["nguon"], l["viec_id"], self._ma(l)) for l in ra["cho"]],
                         [("Tán gái đường phố", "lich", viec, ["b1"]), ("Trẻ em", "lich", sau, ["a1"])])
        self.assertEqual((ra["so"], ra["cho_may"]), (2, {viec: True, sau: False}))          # số trên thẻ tầng khớp số lượt trong khối

    def test_thu_tu_hang_quy_trinh_roi_bam_tay_roi_toi_gio(self):
        self._kho(self._video("a1", "A"), self._video("b1", "B"), self._video("c1", "C"))
        gio, tay = self._viec("Trẻ em · Xử lý", "wA"), self._viec("Kiểm AI", bat=False)
        self._den_gio(gio, 30)                                    # tới giờ SỚM nhất nhưng vẫn chạy sau hai loại kia
        self._dang_chay("wC")
        with mock.patch.object(lib, "require_library"):
            quy_trinh.run_now("wB", "manual")
        khoa = lich_tang._khoa_tang["xu_ly"]
        self.assertTrue(khoa.acquire(blocking=False))
        try:
            lich_tang.chay_ngay("xu_ly", tay)
            ra = hang_doi_xu_ly.xem()
            lich_tang.bo_cho("xu_ly", tay)
        finally:
            khoa.release()
        self.assertEqual([(l["loai"], l["nguon"], l["ten"]) for l in ra["cho"]],
                         [("quy_trinh", "tay", "Tán gái đường phố"), ("viec", "tay", "Kiểm AI"), ("quy_trinh", "lich", "Trẻ em")])
        self.assertEqual(len({l["id"] for l in ra["cho"]}), 3)

    def test_luot_se_khong_chay_thi_noi_ly_do_va_khong_giu_video(self):
        self._kho(self._video("a1", "A"), self._video("b1", "B"))
        gio = time.localtime(time.time() + 3 * 3600).tm_hour      # khung giờ mở sau 3 tiếng nữa: lúc này đang ngoài khung
        a, b = self._viec("a", "wA"), self._viec("b", "wB")
        lich_tang.sua("xu_ly", a, khung_bat=True, khung_tu=f"{gio:02d}:00", khung_den=f"{(gio + 1) % 24:02d}:00")
        self.wfs[1]["tam_dung"] = {"luc": 1.0}
        self._den_gio(a, 2)
        self._den_gio(b, 1)
        ra = hang_doi_xu_ly.xem()["cho"]
        self.assertIn(f"dời sang {gio:02d}:00", ra[0]["bo_qua"])
        self.assertIn("tạm dừng", ra[1]["bo_qua"])
        self.assertEqual([l["video"] for l in ra], [[], []])
        lich_tang._dang_ky[("xu_ly", "chay_quy_trinh")]["ngoai_khung"] = lambda ts: "chỉ còn 0 thành phẩm"       # giữ tồn thành phẩm: vẫn chạy ngoài khung
        ra = hang_doi_xu_ly.xem()["cho"]
        self.assertEqual((ra[0]["bo_qua"], self._ma(ra[0])), (None, ["a1"]))

    def test_viec_lich_bam_chay_tay_la_tay(self):
        self._kho(self._video("c1", "C"))
        v = self._viec("Thơ Phạm Review · Xử lý", "wC", bat=False)
        xong, ra = threading.Event(), {}

        def chay(ts):
            self._dang_chay("wC", [{"id": "c1", "status": "queued"}], trigger="auto")
            ra.update(hang_doi_xu_ly.xem())
            xong.set()
        lich_tang.dang_ky("xu_ly", "chay_quy_trinh", chay, "chạy quy trình")
        lich_tang.chay_ngay("xu_ly", v)
        self.assertTrue(xong.wait(10))
        for _ in range(200):                                     # đợi luồng ghi xong lần chạy trước khi thư mục tạm bị xoá
            if not lich_tang.dang_chay("xu_ly"):
                break
            time.sleep(0.02)
        self.assertEqual([(d["nguon"], d["viec_id"]) for d in ra["dang_chay"]], [("tay", v)])

    def test_video_lam_tay_ngoai_hang_van_thay(self):
        self._kho(self._video("a1", "A", flow={"status": "running", "at": "2026-12-12T09:00:00"}), self._video("a2", "A"))
        ra = hang_doi_xu_ly.xem()
        self.assertEqual([(d["loai"], [v["id"] for v in d["video"]]) for d in ra["dang_chay"]], [("thu_cong", ["a1"])])
        self.assertEqual(ra["cho"], [])

    def test_may_ranh(self):
        ra = asyncio.run(route.xem_hang_doi_xu_ly())
        self.assertEqual((ra["dang_chay"], ra["cho"]), ([], []))

    def test_the_tang_dem_ca_viec_toi_gio(self):
        a = self._viec("a", "wA")
        self._den_gio(a, 3)
        with mock.patch.object(route, "thong_ke", return_value={}):
            ds = asyncio.run(route.tong_quan_cac_tang())
        self.assertEqual({t["tang"]: (t["dang_cho"], t["luot_cho"]) for t in ds}, {"luu_tru": (0, 0), "xu_ly": (0, 1), "studio": (0, 0)})


class ChoTheoQuyTrinhTest(_Chung):
    """`GET /api/tang/xu_ly/cho-xu-ly` (tab Video gốc của trang Kho): video thuộc quy trình nào, đứng thứ mấy, lượt tới lấy video nào."""

    def _xem(self):
        ra = asyncio.run(route.xem_cho_xu_ly())
        return {w["id"]: w for w in ra["quy_trinh"]}, {ma: (v["wf"], v["vi_tri"]) for ma, v in ra["video"].items()}

    def test_thu_tu_trong_hang_va_video_luot_toi(self):
        self._kho(*(self._video(f"a{n}", "A") for n in range(1, 5)), self._video("b1", "B"), self._video("x1", "Kênh lạ"))
        self.wfs[0]["thu_tu"] = ["a3"]
        viec = self._viec("Trẻ em · Xử lý", "wA")
        self._viec("Tán gái · Xử lý", "wB", bat=False)
        qt, video = self._xem()
        self.assertEqual(video, {"a3": ("wA", 0), "a1": ("wA", 1), "a2": ("wA", 2), "a4": ("wA", 3), "b1": ("wB", 0), "x1": (None, None)})
        self.assertEqual((qt["wA"]["ten"], qt["wA"]["lich"], qt["wA"]["luot_toi"], qt["wA"]["ghi_chu"]), ("Trẻ em", True, ["a3", "a1"], None))
        self.assertEqual(qt["wA"]["lan_toi"], next(v for v in lich_tang.danh_sach("xu_ly") if v["id"] == viec)["lan_toi"])
        self.assertEqual((qt["wB"]["lich"], qt["wB"]["lan_toi"], qt["wB"]["luot_toi"]), (False, None, []))       # việc lịch tắt: có hàng nhưng không tự chạy

    def test_du_thanh_pham_cho_dang_thi_luot_toi_khong_lay_video_moi(self):
        self._kho(self._video("a1", "A"), self._video("a2", "A"))
        self._viec("Trẻ em · Xử lý", "wA")
        self.con_duoc["wA"] = 0
        qt, video = self._xem()
        self.assertEqual((qt["wA"]["luot_toi"], video["a1"]), ([], ("wA", 0)))
        self.assertIn("5 thành phẩm chờ đăng", qt["wA"]["ghi_chu"])

    def test_quy_trinh_tam_dung_va_dang_chay(self):
        self._kho(self._video("a1", "A"), self._video("b1", "B", flow={"status": "running", "by": "Tán gái đường phố", "at": "2026-12-12T09:00:00"}))
        self._viec("Trẻ em · Xử lý", "wA")
        self.wfs[0]["tam_dung"] = {"luc": 1.0}
        self._dang_chay("wB", [{"id": "b1", "status": "running"}])
        qt, video = self._xem()
        self.assertEqual((qt["wA"]["tam_dung"], qt["wA"]["lich"], qt["wA"]["luot_toi"]), (True, False, []))
        self.assertEqual({m: w["dang_chay"] for m, w in qt.items()}, {"wA": False, "wB": True, "wC": False})
        self.assertEqual(video["b1"], ("wB", None))                # đang xử lý: thuộc quy trình B nhưng không còn đứng trong hàng

    def test_khong_ke_thanh_pham_video_hoan_thanh_va_loai_bo(self):
        self._kho(self._video("a1", "A"), self._video("a2", "A", completed=True), self._video("a3", "A", excluded={"at": "2026-12-01T00:00:00"}),
                  {**self._video("p1", "A"), "product": {"workflow": "Trẻ em", "source_id": "a1"}})
        self.assertEqual(list(self._xem()[1]), ["a1"])


if __name__ == "__main__":
    unittest.main()
