"""Quy trình theo lịch: "xong" chỉ đếm video đã Hoàn thành, video dựng xong mà chưa Hoàn thành được làm nốt trước video mới
(services/tu_dong_hoa/quy_trinh.py: _completed, _ke_hoach_lam_not, _lam_not, _public, _run)."""

from types import SimpleNamespace
import unittest
from unittest import mock

from backend.services.tu_dong_hoa import quy_trinh as wfs


def _goc(ma, xong=True, hoan_thanh=False, **them):
    item = {"id": ma, "title": f"V{ma}", "platform": "Bilibili", "channel": "K", **them}
    if hoan_thanh:
        item["completed"] = True
    return item, {"flow": {"status": "done", "attempts": 1} if xong else None, "missing": False, "product": False,
                  "completed": hoan_thanh}


def _thanh_pham(ma, nguon, hoan_thanh=False, publish=None):
    return {"id": ma, "product": {"workflow": "W", "source_id": nguon}, "completed": hoan_thanh, "publish": publish}


def _opts(**kw):
    return SimpleNamespace(**{"dang": object(), "studio": None, "mode": "dub", "save_product": True, **kw})


class HoanThanhTest(unittest.TestCase):
    def test_xong_chi_khi_hoan_thanh(self):
        a, pub_a = _goc("a")
        self.assertFalse(wfs._completed(a, pub_a, {}))                                       # dựng xong, chưa thành phẩm, chưa hoàn thành
        a2, pub_a2 = _goc("a2", hoan_thanh=True)
        self.assertTrue(wfs._completed(a2, pub_a2, {}))                                      # video gốc có dấu Hoàn thành
        self.assertFalse(wfs._completed(a, pub_a, {"a": [_thanh_pham("p1", "a", True), _thanh_pham("p2", "a", False)]}))
        self.assertTrue(wfs._completed(a, pub_a, {"a": [_thanh_pham("p1", "a", True)]}))     # mọi thành phẩm đã Hoàn thành
        b, pub_b = _goc("b", xong=False)
        self.assertFalse(wfs._completed(b, pub_b, {"b": [_thanh_pham("p", "b", True)]}))     # chưa dựng xong thì không


class KeHoachTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(wfs.dang_trinh_duyet, "dang_cho_muc", return_value=False)
        self.cho = patch.start()
        self.addCleanup(patch.stop)

    def test_thanh_pham_chua_dang_thi_dang(self):
        item = _goc("a")[0]
        self.assertEqual(wfs._ke_hoach_lam_not(item, [_thanh_pham("p", "a")], _opts()), "dang")

    def test_khong_tu_dang_lai_khi_lan_truoc_loi_hoac_dang_xep_hang(self):
        item = _goc("a")[0]
        loi = _thanh_pham("p", "a", publish={"status": "error", "error": "Không đăng được"})
        self.assertIsNone(wfs._ke_hoach_lam_not(item, [loi], _opts()))                       # bộ đăng báo lỗi dù video có thể đã lên: để người dùng xem
        self.cho.return_value = True
        self.assertIsNone(wfs._ke_hoach_lam_not(item, [_thanh_pham("p", "a")], _opts()))     # đã có việc đăng đang chờ: không xếp trùng

    def test_khong_co_buoc_dang_thi_khong_lam_not(self):
        item = _goc("a")[0]
        self.assertIsNone(wfs._ke_hoach_lam_not(item, [_thanh_pham("p", "a")], _opts(dang=None, studio=None)))

    def test_chua_co_thanh_pham_thi_luu_tu_tac_vu_con_file(self):
        item = _goc("a")[0]
        with mock.patch.object(wfs, "_job_con_video", return_value={"id": "j"}):
            self.assertEqual(wfs._ke_hoach_lam_not(item, [], _opts()), "luu")
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [], _opts(mode="original")))        # giữ video gốc: thành phẩm do bước khác lưu
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [], _opts(save_product=False)))
        with mock.patch.object(wfs, "_job_con_video", return_value=None):                      # tác vụ đã hết hạn: không dựng lại
            self.assertIsNone(wfs._ke_hoach_lam_not(item, [], _opts()))


class LamNotTest(unittest.TestCase):
    def setUp(self):
        for ten, kq in (("dang_cho_muc", False),):
            p = mock.patch.object(wfs.dang_trinh_duyet, ten, return_value=kq)
            p.start()
            self.addCleanup(p.stop)

    def _chay(self, dat_dang):
        item = _goc("a")[0]
        sp = _thanh_pham("p", "a")
        st = {"status": "queued"}
        with mock.patch.object(wfs.lib, "get_item", return_value=item), \
                mock.patch.object(wfs.lib, "list_items", return_value=[item, sp]), \
                mock.patch.object(wfs, "_dang_trinh_duyet", side_effect=lambda pid, o, s, src=None: s.update(dang=dat_dang)) as dang:
            wfs._lam_not(item, _opts(), "W", st)
        return st, dang

    def test_xep_hang_dang_khong_dung_lai_video(self):
        st, dang = self._chay("queued")
        dang.assert_called_once()
        self.assertEqual((dang.call_args.args[0], dang.call_args.args[3]), ("p", "a"))        # thành phẩm p của video gốc a
        self.assertEqual((st["status"], st["stage"]), ("done", "Đã xếp hàng đăng"))

    def test_da_dang_du_thi_bao_chuyen_hoan_thanh(self):
        st, _ = self._chay("skipped")
        self.assertEqual((st["status"], st["stage"]), ("done", "Đã đăng đủ các nơi, chuyển sang Hoàn thành"))

    def test_xep_hang_loi_thi_bao_loi(self):
        st, _ = self._chay("error")
        self.assertEqual(st["status"], "error")


class ThuTuChayTest(unittest.TestCase):
    def test_lam_not_truoc_video_moi_va_khong_tinh_vao_gioi_han(self):
        thu_tu = []
        cu, moi1, moi2 = ({"id": x, "title": x} for x in ("cu", "m1", "m2"))
        wf = {"id": "w", "name": "W", "options": {"langs": ["vi"]}, "limit": 2}
        run = {"cancel": False, "trigger": "manual", "items": [], "error": None, "crawl": None}
        with mock.patch.object(wfs, "_crawl_step"), mock.patch.object(wfs, "_load", return_value=[]), \
                mock.patch.object(wfs, "_can_lam_not", return_value=[cu]), \
                mock.patch.object(wfs, "_eligible_items", return_value=[moi1, moi2]), \
                mock.patch.object(wfs, "_lam_not", side_effect=lambda i, o, n, st: (thu_tu.append(("nốt", i["id"])), st.update(status="done"))), \
                mock.patch.object(wfs, "_process_item", side_effect=lambda i, o, n, st, r: (thu_tu.append(("mới", i["id"])), st.update(status="done"))):
            wfs._run(wf, run)
        self.assertEqual(thu_tu, [("nốt", "cu"), ("mới", "m1")])                              # limit = 2 dùng chung: 1 làm nốt + 1 video mới
        self.assertEqual([i["finishing"] for i in run["items"]], [True, False])
        self.assertEqual((run["status"], run["ok"]), ("done", 2))


class GioiHanTest(unittest.TestCase):
    def test_lam_not_chung_gioi_han_voi_video_moi(self):
        """limit = 1 mà có 3 video chờ làm nốt: chỉ làm nốt 1, không lấy video mới, không đổ cả kho tồn vào hàng đợi đăng công khai."""
        thu_tu = []
        cu = [{"id": x, "title": x} for x in ("c1", "c2", "c3")]
        wf = {"id": "w", "name": "W", "options": {"langs": ["vi"]}, "limit": 1}
        run = {"cancel": False, "trigger": "manual", "items": [], "error": None, "crawl": None}
        with mock.patch.object(wfs, "_crawl_step"), mock.patch.object(wfs, "_load", return_value=[]),                 mock.patch.object(wfs, "_can_lam_not", return_value=cu),                 mock.patch.object(wfs, "_eligible_items", return_value=[{"id": "m1", "title": "m1"}]),                 mock.patch.object(wfs, "_lam_not", side_effect=lambda i, o, n, st: (thu_tu.append(i["id"]), st.update(status="done"))),                 mock.patch.object(wfs, "_process_item", side_effect=lambda i, o, n, st, r: thu_tu.append(i["id"])):
            wfs._run(wf, run)
        self.assertEqual(thu_tu, ["c1"])


class SoLieuTest(unittest.TestCase):
    def test_stats_chi_dem_hoan_thanh_va_xep_lam_not_len_dau(self):
        goc = [_goc("hoan", hoan_thanh=True), _goc("do"), _goc("moi", xong=False)]
        sp = [_thanh_pham("p", "do")]
        w = {"id": "w", "name": "W", "options": {"langs": ["vi"], "dang": {"dich": ["0123456789ab"]}}, "limit": 5, "sources": []}
        with mock.patch.object(wfs.lib, "list_items", return_value=[*(g[0] for g in goc), *sp]), \
                mock.patch.object(wfs.dang_trinh_duyet, "dang_cho_muc", return_value=False), \
                mock.patch.object(wfs, "_crawl_public", return_value={}), mock.patch.object(wfs, "_public_schedule", return_value={}):
            ket_qua = wfs._public(w, goc)
        st = ket_qua["stats"]
        self.assertEqual((st["done"], st["active"], st["finishing"], st["pending"]), (1, 1, 1, 1))   # xong chỉ là "hoan"; "do" đang xử lý
        self.assertEqual([(n["id"], n["finishing"]) for n in ket_qua["next"]], [("do", True), ("moi", False)])


if __name__ == "__main__":
    unittest.main()
