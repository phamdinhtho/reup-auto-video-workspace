"""Quy trình tự bù công đoạn còn thiếu của thành phẩm đã có (tu_dong_hoa/services/quy_trinh.py: _buoc_thieu, _ke_hoach_lam_not "bu_bia",
_bu_bia, _dat_lai_buoc_thieu). Trước đây thành phẩm thiếu công đoạn (thường do tuỳ chọn quy trình bật SAU khi nó đã làm) bị cổng Studio chặn mãi mà không
cơ chế nào bù. Từ 11/12/2026 quy trình không làm ảnh bìa (tầng Studio chuẩn bị), "bù tại chỗ" chỉ còn bản Shorts / bản rút gọn cho Facebook; các test bù ảnh
bìa bằng AI đã gỡ cùng tính năng."""

from types import SimpleNamespace
import unittest
from unittest import mock

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.tu_dong_hoa.services import quy_trinh as wfs


def _goc(ma="a", **them):
    return {"id": ma, "title": "Tên gốc", "platform": "Bilibili", "channel": "K", **them}


def _pub(xong=True):
    return {"flow": {"status": "done"} if xong else None, "missing": False, "product": False}


def _tp(ma="p", nguon="a", title="Tên gốc", **them):
    return {"id": ma, "title": title, "product": {"workflow": "W", "source_id": nguon}, **them}


def _opts(**kw):
    return SimpleNamespace(**{"mode": "dub", "save_product": True, "shorts": True, **kw})


class ThanhPhamChuaDangTest(unittest.TestCase):
    def test_loai_thanh_pham_da_hoan_thanh_da_don_da_loai_va_da_co_dau_dang(self):
        ds = [_tp("a"), _tp("b", completed=True), _tp("c", archived=True), _tp("d", excluded={"at": "x"}), _tp("e", publish={"status": "sent"}), _tp("f", publish=None)]
        self.assertEqual([p["id"] for p in wfs._thanh_pham_chua_dang(ds)], ["a", "f"])


class BuocThieuTest(unittest.TestCase):
    def test_chi_lay_buoc_ap_dung_chua_dat_theo_thu_tu_va_bo_publish(self):
        mo_ta = [{"key": "download", "state": chuan.DONE}, {"key": "edit", "state": chuan.PENDING}, {"key": "qc", "state": chuan.OFF},
                 {"key": "product", "state": chuan.STALE}, {"key": "cover", "state": chuan.FAILED}, {"key": "publish", "state": chuan.PENDING}]
        with mock.patch.object(wfs, "signature_options", return_value={}), mock.patch.object(wfs.quy_trinh_chuan, "describe", return_value=mo_ta):
            self.assertEqual(wfs._buoc_thieu(_goc(), _opts()), ["edit", "product", "cover"])


class KeHoachBuBiaTest(unittest.TestCase):
    def _plan(self, thieu, products=None, item=None, opts=None):
        with mock.patch.object(wfs, "_buoc_thieu", return_value=thieu) as bt:
            kq = wfs._ke_hoach_lam_not(item or _goc(), [_tp()] if products is None else products, opts or _opts())
        return kq, bt

    def test_chi_thieu_ban_phu_thi_bu_tai_cho(self):
        self.assertEqual(self._plan(["shorts"])[0], "bu_bia")
        self.assertEqual(self._plan(["shorts", "fbngan"])[0], "bu_bia")

    def test_anh_bia_cu_khong_con_bu_tai_cho(self):
        """`cover` / `newcover` luôn tắt từ 11/12/2026 (không bao giờ thiếu); bản ghi lạ còn báo thiếu thì cũng không bù: ảnh bìa là việc của tầng Studio."""
        self.assertIsNone(self._plan(["cover"])[0])
        self.assertIsNone(self._plan(["newcover", "shorts"])[0])

    def test_con_thieu_buoc_truoc_do_thi_khong_bu_tai_cho(self):
        self.assertIsNone(self._plan(["edit", "product", "shorts"])[0])        # do _dat_lai_buoc_thieu làm lại từ công đoạn đó
        self.assertIsNone(self._plan(["product", "shorts"])[0])

    def test_du_buoc_thi_khong_co_gi_de_lam(self):
        self.assertIsNone(self._plan([])[0])

    def test_het_luot_bu_thi_dung(self):
        self.assertIsNone(self._plan(["shorts"], item=_goc(bu_buoc={"shorts": wfs.BU_BUOC_TOI_DA}))[0])
        self.assertEqual(self._plan(["shorts"], item=_goc(bu_buoc={"shorts": wfs.BU_BUOC_TOI_DA - 1}))[0], "bu_bia")
        self.assertEqual(self._plan(["shorts"], item=_goc(bu_buoc={"edit": 9}))[0], "bu_bia")    # chỉ tính lượt của đúng công đoạn thiếu

    def test_thanh_pham_da_dang_hay_hoan_thanh_thi_khong_dong_toi_va_khong_tinh_cong_doan(self):
        for p in (_tp(completed=True), _tp(publish={"status": "published"}), _tp(archived=True)):
            kq, bt = self._plan(["shorts"], products=[p], opts=_opts(shorts=False))
            self.assertIsNone(kq)
            bt.assert_not_called()

    def test_khong_luu_thanh_pham_thi_khong_bu(self):
        self.assertIsNone(self._plan(["shorts"], opts=_opts(save_product=False))[0])

    def test_khong_tinh_duoc_cong_doan_thi_bo_qua_video_do(self):
        with mock.patch.object(wfs, "_buoc_thieu", side_effect=ValueError("dữ liệu lạ")):
            self.assertIsNone(wfs._ke_hoach_lam_not(_goc(), [_tp()], _opts()))


class BuBiaTest(unittest.TestCase):
    """`_bu_bia` chỉ còn cắt bản phụ (Shorts, bản rút gọn cho Facebook) cho thành phẩm chưa đăng mới nhất; không gọi AI tạo ảnh nào."""

    def _chay(self, thieu, loi=None):
        st = {"status": "queued"}

        def shorts(tp_id, goc_id, tieu_de, o, s):
            s["shorts"] = "error" if loi else "done"
            if loi:
                s["shorts_error"] = loi
        with mock.patch.object(wfs, "_buoc_thieu", return_value=thieu), mock.patch.object(wfs, "_make_shorts", side_effect=shorts) as ms, \
                mock.patch.object(wfs, "_make_fb_ngan") as mf, mock.patch.object(wfs.lib, "bu_buoc_tang") as tang, mock.patch.object(wfs.lib, "bu_buoc_xoa") as xoa, \
                mock.patch.object(wfs, "tao_anh_bia_moi") as ai:
            wfs._bu_bia(_goc(), [_tp()], _opts(), st, products=[_tp()])
        ai.assert_not_called()
        return st, ms, mf, tang, xoa

    def test_cat_ban_shorts_roi_xoa_bo_dem(self):
        st, ms, mf, tang, xoa = self._chay(["shorts"])
        self.assertEqual(st["status"], "done")
        ms.assert_called_once()
        mf.assert_not_called()
        tang.assert_called_once_with("a", "shorts")
        xoa.assert_called_once_with("a", ["shorts"])

    def test_loi_thi_bao_loi_va_giu_bo_dem(self):
        st, _, _, tang, xoa = self._chay(["shorts"], loi="ffmpeg hỏng")
        self.assertEqual((st["status"], st["error"]), ("error", "ffmpeg hỏng"))
        tang.assert_called_once()
        xoa.assert_not_called()

    def test_anh_bia_cu_khong_lam_gi(self):
        st, ms, mf, tang, _ = self._chay(["cover", "newcover"])
        self.assertEqual(st["status"], "skipped")
        ms.assert_not_called()
        tang.assert_not_called()


class DatLaiBuocThieuTest(unittest.TestCase):
    def _chay(self, thieu, item=None, products=None, toi_da=5, khop=True):
        item = item or _goc()
        with mock.patch.object(wfs, "_snapshot", return_value=[(item, _pub())]), \
                mock.patch.object(wfs, "_product_map", return_value={"a": [_tp()] if products is None else products}), \
                mock.patch.object(wfs, "_matches", return_value=khop), mock.patch.object(wfs, "_buoc_thieu", return_value=thieu), \
                mock.patch.object(wfs.quy_trinh_chuan, "invalidate") as inv, mock.patch.object(wfs.lib, "set_flow") as flow, \
                mock.patch.object(wfs.lib, "bu_buoc_tang") as tang, mock.patch.object(wfs.lib, "bu_buoc_xoa") as xoa:
            kq = wfs._dat_lai_buoc_thieu([], [], _opts(), "wf", toi_da)
        return kq, inv, flow, tang, xoa

    def test_lam_lai_tu_cong_doan_thieu_dau_tien_nhu_nut_lam_lai(self):
        kq, inv, flow, tang, xoa = self._chay(["edit", "product", "shorts"])
        self.assertEqual(kq, ["a"])
        tang.assert_called_once_with("a", "edit")
        inv.assert_called_once_with("a", "edit")
        flow.assert_called_once_with("a", None)                                      # về "chưa xử lý" để chính lần chạy này nhặt lại

    def test_chi_thieu_ban_phu_thi_de_cho_bu_tai_cho(self):
        kq, inv, flow, _, _ = self._chay(["shorts", "fbngan"])
        self.assertEqual(kq, [])
        inv.assert_not_called()
        flow.assert_not_called()

    def test_du_cong_doan_thi_xoa_bo_dem(self):
        kq, inv, _, _, xoa = self._chay([])
        self.assertEqual(kq, [])
        xoa.assert_called_once_with("a")
        inv.assert_not_called()

    def test_het_luot_cua_cong_doan_do_thi_thoi(self):
        kq, inv, _, tang, _ = self._chay(["edit", "product"], item=_goc(bu_buoc={"edit": wfs.BU_BUOC_TOI_DA}))
        self.assertEqual(kq, [])
        inv.assert_not_called()
        tang.assert_not_called()

    def test_thanh_pham_da_dang_thi_khong_dong_toi(self):
        kq, inv, _, _, _ = self._chay(["edit"], products=[_tp(publish={"status": "published"})])
        self.assertEqual(kq, [])
        inv.assert_not_called()
        kq, inv, _, _, _ = self._chay(["edit"], products=[])                         # chưa có thành phẩm: việc của đường xử lý thường
        self.assertEqual(kq, [])

    def test_khong_thuoc_quy_trinh_hoac_het_cho_thi_bo_qua(self):
        self.assertEqual(self._chay(["edit"], khop=False)[0], [])
        self.assertEqual(self._chay(["edit"], toi_da=0)[0], [])

    def test_khong_tinh_duoc_thi_bo_qua(self):
        item = _goc()
        with mock.patch.object(wfs, "_snapshot", return_value=[(item, _pub())]), mock.patch.object(wfs, "_product_map", return_value={"a": [_tp()]}), \
                mock.patch.object(wfs, "_matches", return_value=True), mock.patch.object(wfs, "_buoc_thieu", side_effect=KeyError("x")):
            self.assertEqual(wfs._dat_lai_buoc_thieu([], [], _opts(), "wf", 5), [])


class RunDatLaiTest(unittest.TestCase):
    def test_run_dat_lai_truoc_khi_chon_viec_va_ghi_chu(self):
        wf = {"id": "wf", "name": "W", "options": {"langs": ["vi"]}, "limit": 3, "sources": [], "schedule": {}}
        run = {"id": "r", "status": "running", "trigger": "manual", "cancel": False, "items": [], "ok": 0, "failed": 0, "skipped": 0, "error": None, "only_ids": None}
        with mock.patch.object(wfs, "_dat_lai_buoc_thieu", return_value=["a", "b"]) as dat, mock.patch.object(wfs, "_can_lam_not", return_value=[]), \
                mock.patch.object(wfs, "_eligible_items", return_value=[]), mock.patch.object(wfs, "_load", return_value=[]), mock.patch.object(wfs, "_save"):
            wfs._run(wf, run)
        dat.assert_called_once()
        self.assertEqual(dat.call_args.args[-1], 3)                                  # tối đa bằng `limit`
        self.assertIn("2 video", run["note"])
        self.assertEqual(run["status"], "done")

    def test_lan_tu_chay_ngoai_khung_gio_thi_khong_dat_lai(self):
        wf = {"id": "wf", "name": "W", "options": {"langs": ["vi"]}, "limit": 3, "sources": [], "schedule": {}}
        run = {"id": "r", "status": "running", "trigger": "auto", "cancel": False, "items": [], "ok": 0, "failed": 0, "skipped": 0, "error": None, "only_ids": None}
        with mock.patch.object(wfs, "_dat_lai_buoc_thieu") as dat, mock.patch.object(wfs, "in_window", return_value=False), mock.patch.object(wfs, "_can_lam_not", return_value=[]), \
                mock.patch.object(wfs, "_eligible_items", return_value=[]), mock.patch.object(wfs, "_load", return_value=[]), mock.patch.object(wfs, "_save"):
            wfs._run(wf, run)
        dat.assert_not_called()

    def test_loi_khi_dat_lai_khong_chan_lan_chay(self):
        wf = {"id": "wf", "name": "W", "options": {"langs": ["vi"]}, "limit": 3, "sources": [], "schedule": {}}
        run = {"id": "r", "status": "running", "trigger": "manual", "cancel": False, "items": [], "ok": 0, "failed": 0, "skipped": 0, "error": None, "only_ids": None}
        with mock.patch.object(wfs, "_dat_lai_buoc_thieu", side_effect=RuntimeError("hỏng")), mock.patch.object(wfs, "_can_lam_not", return_value=[]), \
                mock.patch.object(wfs, "_eligible_items", return_value=[]), mock.patch.object(wfs, "_load", return_value=[]), mock.patch.object(wfs, "_save"):
            wfs._run(wf, run)
        self.assertEqual(run["status"], "done")
        self.assertIn("Không kiểm được", run["note"])


if __name__ == "__main__":
    unittest.main()
