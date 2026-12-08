"""Quy trình tự bù công đoạn còn thiếu của thành phẩm đã có (tu_dong_hoa/services/quy_trinh.py: _buoc_thieu, _ke_hoach_lam_not "bu_bia",
_bu_bia, _dat_lai_buoc_thieu, _make_thumb_vi). Trước đây thành phẩm thiếu công đoạn (thường do tuỳ chọn quy trình bật SAU khi nó đã làm) bị cổng Studio chặn
mãi mà không cơ chế nào bù."""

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
    return SimpleNamespace(**{"mode": "dub", "save_product": True, "thumb_vi": True, "new_cover": False, **kw})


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


def _ai_anh(san_sang=True, nghi=False):
    """Vá trạng thái AI tạo ảnh (`lam_moi_thumbnail`): `DATA_DIR` tạm của bộ test không bật AI nào. `nghi` là giá trị hoặc hàm (đổi giữa chừng)."""
    return mock.patch.multiple(wfs.lam_moi_thumbnail, san_sang=mock.Mock(return_value=san_sang),
                               dang_nghi=mock.Mock(side_effect=nghi if callable(nghi) else (lambda: nghi)))


class KeHoachBuBiaTest(unittest.TestCase):
    def _plan(self, thieu, products=None, item=None, opts=None, **ai):
        with mock.patch.object(wfs, "_buoc_thieu", return_value=thieu) as bt, _ai_anh(**ai):
            kq = wfs._ke_hoach_lam_not(item or _goc(), [_tp()] if products is None else products, opts or _opts())
        return kq, bt

    def test_chi_thieu_anh_bia_thi_bu_tai_cho(self):
        self.assertEqual(self._plan(["cover"])[0], "bu_bia")
        self.assertEqual(self._plan(["newcover"])[0], "bu_bia")

    def test_con_thieu_buoc_truoc_do_thi_khong_bu_tai_cho(self):
        self.assertIsNone(self._plan(["edit", "product", "newcover"])[0])      # do _dat_lai_buoc_thieu làm lại từ công đoạn đó
        self.assertIsNone(self._plan(["product", "cover"])[0])

    def test_du_buoc_thi_khong_co_gi_de_lam(self):
        self.assertIsNone(self._plan([])[0])

    def test_het_luot_bu_thi_dung(self):
        self.assertIsNone(self._plan(["cover"], item=_goc(bu_buoc={"cover": wfs.BU_BUOC_TOI_DA}))[0])
        self.assertEqual(self._plan(["cover"], item=_goc(bu_buoc={"cover": wfs.BU_BUOC_TOI_DA - 1}))[0], "bu_bia")
        self.assertEqual(self._plan(["cover"], item=_goc(bu_buoc={"edit": 9}))[0], "bu_bia")      # chỉ tính lượt của đúng công đoạn thiếu

    def test_thanh_pham_da_dang_hay_hoan_thanh_thi_khong_dong_toi_va_khong_tinh_cong_doan(self):
        for p in (_tp(completed=True), _tp(publish={"status": "published"}), _tp(archived=True)):
            kq, bt = self._plan(["cover"], products=[p])
            self.assertIsNone(kq)
            bt.assert_not_called()

    def test_khong_luu_thanh_pham_thi_khong_bu(self):
        self.assertIsNone(self._plan(["cover"], opts=_opts(save_product=False))[0])

    def test_khong_tinh_duoc_cong_doan_thi_bo_qua_video_do(self):
        with mock.patch.object(wfs, "_buoc_thieu", side_effect=ValueError("dữ liệu lạ")):
            self.assertIsNone(wfs._ke_hoach_lam_not(_goc(), [_tp()], _opts()))

    def test_ai_anh_dang_nghi_thi_doi_khong_bu_anh_bia(self):
        """Gemini nghỉ vì hết hạn mức, không có Meta AI: thử bù lúc này chắc chắn lỗi và đốt lượt (hai lần là kẹt cổng Studio mãi), nên đợi lần chạy sau."""
        self.assertIsNone(self._plan(["newcover"], nghi=True)[0])
        self.assertIsNone(self._plan(["cover"], nghi=True)[0])                  # ảnh bìa tiếng Việt cũng do AI làm khi có AI
        self.assertEqual(self._plan(["cover", "shorts"], nghi=True)[0], "bu_bia")   # việc không cần AI tạo ảnh vẫn làm

    def test_chua_co_ai_nao_thi_doi_ca_hai_anh_bia(self):
        """09/12/2026: đường thay chữ Trung tại máy (OCR) đã gỡ, ảnh bìa tiếng Việt cũng chỉ do AI làm nên cũng phải đợi."""
        self.assertIsNone(self._plan(["newcover"], san_sang=False)[0])
        self.assertIsNone(self._plan(["cover"], san_sang=False)[0])
        self.assertEqual(self._plan(["cover", "shorts"], san_sang=False)[0], "bu_bia")   # việc không cần AI tạo ảnh vẫn làm

    def test_doi_ai_khong_che_het_luot_cua_buoc_khac(self):
        item = _goc(bu_buoc={"newcover": wfs.BU_BUOC_TOI_DA})
        self.assertIsNone(self._plan(["newcover", "shorts"], item=item)[0])                          # AI sẵn sàng: ảnh bìa mới hết lượt thì dừng như cũ
        self.assertEqual(self._plan(["newcover", "shorts"], item=item, nghi=True)[0], "bu_bia")      # AI nghỉ: ảnh bìa mới đứng ngoài, Shorts vẫn bù


class BuBiaTest(unittest.TestCase):
    def _chay(self, thieu, tp=None, opts=None, cover_loi=False, moi_loi=None, tam_thoi=False, item=None, **ai):
        """`tam_thoi`: bước ảnh bìa lỗi vì lỗi tạm thời phía AI (cờ `*_tam_thoi` mà `_make_new_cover` / `_make_thumb_vi` thật ghi)."""
        st = {"status": "queued"}

        def thumb(src, o, s, tieu_de=None):
            s["thumb_vi"] = "error" if cover_loi else "ok"
            if cover_loi:
                s.update(note="Ảnh bìa tiếng Việt: Gemini hết hạn mức", thumb_vi_tam_thoi=tam_thoi)

        def anh_moi(*a, **k):
            if moi_loi:
                moi_loi()                                                    # vd. AI chuyển sang nghỉ ngay trong lượt này
            a[4].update(cover="error" if (cover_loi or moi_loi) else "done", cover_error="hết lượt")
            if cover_loi or moi_loi:
                a[4]["cover_tam_thoi"] = tam_thoi

        item = item or _goc()
        with mock.patch.object(wfs, "_buoc_thieu", return_value=thieu), mock.patch.object(wfs, "_make_thumb_vi", side_effect=thumb) as mt, \
                mock.patch.object(wfs, "_make_new_cover", side_effect=anh_moi) as mn, _ai_anh(**ai), \
                mock.patch.object(wfs.lib, "bu_buoc_tang") as tang, mock.patch.object(wfs.lib, "bu_buoc_xoa") as xoa:
            wfs._bu_bia(item, [tp or _tp()], opts or _opts(), st)
        return st, mt, mn, tang, xoa

    def test_bu_anh_bia_tieng_viet_roi_xoa_bo_dem(self):
        st, mt, mn, tang, xoa = self._chay(["cover"])
        mt.assert_called_once()
        self.assertEqual(mt.call_args.kwargs["tieu_de"], None)                      # tên thành phẩm = tên gốc: chưa viết lại thì không in tên lên ảnh
        mn.assert_not_called()
        tang.assert_called_once_with("a", "cover")                                   # tính lượt TRƯỚC khi chạy
        xoa.assert_called_once_with("a", ["cover"])
        self.assertEqual((st["status"], st["product_id"]), ("done", "p"))

    def test_ten_da_viet_lai_thi_dua_len_anh(self):
        _, mt, _, _, _ = self._chay(["cover"], tp=_tp(title="Tên mới"))
        self.assertEqual(mt.call_args.kwargs["tieu_de"], "Tên mới")

    def test_bu_anh_bia_moi_bang_ai(self):
        st, mt, mn, tang, xoa = self._chay(["newcover"], opts=_opts(thumb_vi=False, new_cover=True), tp=_tp(title="Tên mới"))
        mn.assert_called_once()
        self.assertEqual(mn.call_args.args[:3], ("p", "a", "Tên mới"))
        self.assertTrue(mn.call_args.kwargs["co_ten_moi"])
        mt.assert_not_called()
        self.assertEqual(st["status"], "done")

    def test_loi_thi_bao_loi_va_giu_bo_dem_de_het_luot_thi_dung(self):
        st, _, _, tang, xoa = self._chay(["cover"], cover_loi=True)
        self.assertEqual(st["status"], "error")
        self.assertIn("Gemini hết hạn mức", st["error"])
        tang.assert_called_once()
        xoa.assert_not_called()

    def test_ai_anh_vua_chuyen_sang_nghi_thi_bo_qua_va_khong_tinh_luot(self):
        """Lúc lập kế hoạch AI còn dùng được, tới lượt video này thì Gemini đã nghỉ: không thử, không tính lượt, báo bỏ qua."""
        st, mt, mn, tang, xoa = self._chay(["newcover"], opts=_opts(thumb_vi=False, new_cover=True), nghi=True)
        mn.assert_not_called()
        tang.assert_not_called()
        xoa.assert_not_called()
        self.assertEqual(st["status"], "skipped")
        self.assertIn("hết hạn mức", st["stage"])

    def test_loi_vi_ai_vua_het_han_muc_thi_tra_lai_luot(self):
        """Lần ĐẦU gặp hết hạn mức chỉ biết sau khi thử: lỗi mà AI giờ đang nghỉ thì trả lại lượt đã tính trước khi chạy."""
        trang = {"nghi": False}
        st, _, mn, tang, xoa = self._chay(["newcover"], opts=_opts(thumb_vi=False, new_cover=True),
                                          moi_loi=lambda: trang.update(nghi=True), nghi=lambda: trang["nghi"])
        mn.assert_called_once()
        self.assertEqual(tang.call_args_list, [mock.call("a", "newcover"), mock.call("a", "newcover", -1)])
        xoa.assert_not_called()
        self.assertEqual(st["status"], "error")

    def test_loi_khi_ai_van_dung_duoc_thi_van_tinh_luot(self):
        st, _, _, tang, _ = self._chay(["newcover"], opts=_opts(thumb_vi=False, new_cover=True), moi_loi=lambda: None)
        tang.assert_called_once_with("a", "newcover")                       # lỗi thật của video (không phải AI nghỉ): hết lượt thì dừng như cũ
        self.assertEqual(st["status"], "error")
        self.assertNotIn("lỗi tạm thời", st["error"])

    def test_loi_tam_thoi_phia_ai_thi_tra_lai_luot_va_dem_o_khoa_phu(self):
        """Meta AI báo lỗi máy chủ / đang bận (không phải lỗi của video): trước 06/12/2026 hai lần như vậy là hết lượt và thành phẩm kẹt cổng Studio mãi."""
        st, _, mn, tang, xoa = self._chay(["newcover"], opts=_opts(thumb_vi=False, new_cover=True), moi_loi=lambda: None, tam_thoi=True)
        mn.assert_called_once()
        self.assertEqual(tang.call_args_list, [mock.call("a", "newcover"), mock.call("a", "newcover", -1), mock.call("a", "newcover~tam")])
        xoa.assert_not_called()
        self.assertEqual(st["status"], "error")
        self.assertIn("lỗi tạm thời phía AI", st["error"])

    def test_loi_tam_thoi_qua_so_lan_cho_phep_thi_tinh_luot_nhu_loi_thuong(self):
        """Không thử mãi một ảnh mà AI luôn báo lỗi: đã trả lại `BU_TAM_THOI_TOI_DA` lần thì lần này tính lượt (mỗi lần bù chiếm một chỗ trong `limit`)."""
        item = _goc(bu_buoc={"newcover": 1, "newcover~tam": wfs.BU_TAM_THOI_TOI_DA})
        st, _, _, tang, _ = self._chay(["newcover"], opts=_opts(thumb_vi=False, new_cover=True), moi_loi=lambda: None, tam_thoi=True, item=item)
        tang.assert_called_once_with("a", "newcover")
        self.assertNotIn("lỗi tạm thời", st["error"])

    def test_anh_bia_tieng_viet_loi_tam_thoi_cung_tra_lai_luot(self):
        st, _, _, tang, _ = self._chay(["cover"], cover_loi=True, tam_thoi=True)
        self.assertEqual(tang.call_args_list, [mock.call("a", "cover"), mock.call("a", "cover", -1), mock.call("a", "cover~tam")])
        self.assertEqual(st["status"], "error")

    def test_lam_not_dieu_phoi_ke_hoach_bu_bia(self):
        item, st = _goc(), {"status": "queued"}
        with mock.patch.object(wfs.lib, "get_item", return_value=item), mock.patch.object(wfs.lib, "list_items", return_value=[item, _tp()]), \
                mock.patch.object(wfs, "_ke_hoach_lam_not", return_value="bu_bia"), mock.patch.object(wfs, "_bu_bia") as bu:
            wfs._lam_not(item, _opts(), "W", st)
        bu.assert_called_once()
        self.assertEqual(bu.call_args.args[1], [_tp()])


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
        kq, inv, flow, tang, xoa = self._chay(["edit", "product", "newcover"])
        self.assertEqual(kq, ["a"])
        tang.assert_called_once_with("a", "edit")
        inv.assert_called_once_with("a", "edit")
        flow.assert_called_once_with("a", None)                                      # về "chưa xử lý" để chính lần chạy này nhặt lại

    def test_chi_thieu_anh_bia_thi_de_cho_bu_tai_cho(self):
        kq, inv, flow, _, _ = self._chay(["cover"])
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


class MakeThumbViKhongCoAnhGocTest(unittest.TestCase):
    def test_video_goc_khong_co_anh_bia_thi_ghi_success_de_khong_ket_cong(self):
        st = {}
        with mock.patch.object(wfs.lib, "get_item", return_value={"id": "a", "thumb_rel": None}), mock.patch.object(wfs, "_mark") as mark:
            wfs._make_thumb_vi("a", _opts(), st)
        mark.assert_called_once()
        self.assertEqual(mark.call_args.args[2:4], ("success", ("cover",)))
        self.assertEqual(st["thumb_vi"], "skip")
        self.assertIn("không có ảnh bìa", st["note"])

    def test_tat_thumb_vi_thi_khong_lam_gi(self):
        with mock.patch.object(wfs, "_mark") as mark:
            wfs._make_thumb_vi("a", _opts(thumb_vi=False), {})
        mark.assert_not_called()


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
