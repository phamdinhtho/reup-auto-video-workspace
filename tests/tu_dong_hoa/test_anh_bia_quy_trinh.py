"""Ảnh bìa MỚI (tu_dong_hoa/services/quy_trinh.py: `tao_anh_bia_moi`, nút "Tạo ảnh bìa mới" ở Kho) và chế độ giữ video gốc (`_process_original`).

Từ 11/12/2026 quy trình KHÔNG làm ảnh bìa nữa (`new_cover`, `cover_style`, `thumb_vi` đã gỡ, `_make_new_cover` xoá): ảnh bìa để đăng do tầng Studio
chuẩn bị (`tests/tang/test_anh_bia_studio.py`). Các test bước ảnh bìa của quy trình đã gỡ cùng tính năng."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.models.dang_bai import DangTrinhDuyet
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.dung_video.services.anh_bia_moi import LoiAnhBia
from backend.tu_dong_hoa.services import quy_trinh


def _opts(**kw):
    base = {"mode": "original", "langs": ["vi"], "save_product": True}
    base.update(kw)
    return WorkflowOptions(**base)


class TuyChonTest(unittest.TestCase):
    def test_tuy_chon_anh_bia_cu_bi_bo_qua_va_khong_chan_luu(self):
        """Cấu hình cũ còn `new_cover` / `thumb_vi` / `cover_style` (trước 11/12/2026) vẫn đọc và lưu được, kể cả khi tắt lưu thành phẩm; khoá cũ không còn."""
        cu = WorkflowOptions(mode="original", langs=["vi"], save_product=False, new_cover=True, thumb_vi=True, cover_style="nhan_vat")
        d = quy_trinh._options_dict(cu)
        for k in ("new_cover", "thumb_vi", "cover_style"):
            self.assertNotIn(k, d)

    def test_cover_ai_flag_is_ignored_and_never_blocks_saving(self):
        """Từ 04/11/2026 mọi thumbnail mới đều do AI tạo nên `cover_ai` không còn công tắc: cấu hình cũ có cờ này vẫn đọc và lưu được."""
        self.assertTrue(quy_trinh._options_dict(_opts(cover_ai=True))["cover_ai"] is True)

    def test_defaults_are_off(self):
        self.assertFalse(WorkflowOptions(langs=["vi"]).cover_ai)
        self.assertFalse(DangTrinhDuyet(dich=["0123456789ab"]).anh_bia)
        self.assertTrue(DangTrinhDuyet(dich=["0123456789ab"], anh_bia=True).anh_bia)


class AnhBiaMoiThuCongTest(unittest.TestCase):
    """Nút "Tạo ảnh bìa mới" ở Kho (`quy_trinh.tao_anh_bia_moi`, route POST /api/library/{id}/thumb/new): cùng bước với quy trình nhưng chạy tay trên mục bất kỳ."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "YouTube" / "Kenh" / "video.mp4"
        self.items = {
            "m1": {"id": "m1", "title": "Tên mục", "duration": 60},                                           # video gốc: ảnh bìa gốc là của chính nó
            "p1": {"id": "p1", "title": "Tên thành phẩm", "duration": 7578, "product": {"source_id": "s1"}},  # thành phẩm: ảnh bìa gốc là của video nguồn
            "s1": {"id": "s1", "title": "Tên nguồn"},
        }
        self.thumb_path = mock.Mock(side_effect=lambda item: self.root / f"{item['id']}.jpg")
        for p in (
            mock.patch.object(quy_trinh.lib, "LIBRARY_DIR", self.root),
            mock.patch.object(quy_trinh.lib, "get_item", side_effect=lambda i: self.items.get(i)),
            mock.patch.object(quy_trinh.lib, "source_path", side_effect=lambda i, t=None: (str(self.video), "mp4")),
            mock.patch.object(quy_trinh.lib, "_thumb_path", self.thumb_path),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.set_thumb = mock.patch.object(quy_trinh.lib, "set_thumb_vi").start()
        mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True).start()
        mock.patch.object(quy_trinh.lam_moi_thumbnail, "META_DU_PHONG", False).start()
        self.addCleanup(mock.patch.stopall)

    def _tao(self, muc, **kw):
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 9.0, "khac": 0.3, "ai": False, "ai_loi": None}) as tao:
            info = quy_trinh.tao_anh_bia_moi(muc, **kw)
        return info, tao

    def test_plain_item_uses_its_own_title_and_own_thumbnail_as_the_original(self):
        info, tao = self._tao("m1")
        video, duration, title, goc, dich = tao.call_args.args
        self.assertEqual((video, duration, title, goc), (self.video, 60, "", self.root / "m1.jpg"))
        self.assertEqual(dich, self.video.with_name("video.vi.jpg"))
        self.set_thumb.assert_called_once_with("m1", "YouTube/Kenh/video.vi.jpg")
        self.assertIsNone(info["ghi_chu"])

    def test_product_compares_against_the_source_thumbnail(self):
        _, tao = self._tao("p1")
        self.assertEqual(tao.call_args.args[3], self.root / "s1.jpg")

    def test_the_machine_no_longer_prints_a_title_on_the_cover(self):
        """Từ 04/11/2026 chữ trên ảnh do AI viết lại, máy không in tên nữa: `anh_bia_moi.tao` luôn nhận tên rỗng, kể cả khi người gọi truyền `tieu_de`."""
        _, tao = self._tao("m1", tieu_de="Tên khác")
        self.assertEqual(tao.call_args.args[2], "")
        _, tao = self._tao("p1")
        self.assertEqual(tao.call_args.args[2], "")
    def test_missing_item_raises_cover_error(self):
        with self.assertRaises(LoiAnhBia):
            quy_trinh.tao_anh_bia_moi("khong-co")
        self.set_thumb.assert_not_called()

    def test_failure_propagates_and_does_not_record_a_cover(self):
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=LoiAnhBia("Không lấy được khung hình nào từ video")):
            with self.assertRaises(LoiAnhBia):
                quy_trinh.tao_anh_bia_moi("m1")
        self.set_thumb.assert_not_called()

    def test_gemini_off_raises_and_writes_nothing(self):
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=False), mock.patch.object(quy_trinh.anh_bia_moi, "tao") as tao:
            with self.assertRaises(LoiAnhBia) as cm:
                quy_trinh.tao_anh_bia_moi("m1", ai=True)
        self.assertIn("Gemini chưa bật", str(cm.exception))
        tao.assert_not_called()
        self.set_thumb.assert_not_called()

    def test_the_old_ai_false_argument_no_longer_gives_a_local_cover(self):
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=False):
            with self.assertRaises(LoiAnhBia):
                quy_trinh.tao_anh_bia_moi("m1", ai=False)
        self.set_thumb.assert_not_called()

    def test_ai_is_required_so_a_failing_ai_is_never_replaced_by_the_frame(self):
        _, tao = self._tao("m1")
        self.assertIs(tao.call_args.kwargs["ai_bat_buoc"], True)
    def test_ai_requested_and_gemini_on_passes_a_callable_keyed_by_the_item(self):
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True):
            _, tao = self._tao("m1", ai=True)
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen:
            tao.call_args.kwargs["ai"](Path("khung.jpg"), Path("ra.jpg"))
        # nền là ảnh bìa gốc của chính mục (m1.jpg), không phải khung hình; lời nhờ là lời làm mới dùng chung
        gen.assert_called_once_with(self.root / "m1.jpg", Path("ra.jpg"), prompt=quy_trinh.lam_moi_thumbnail.soan_prompt(), key="m1")

    def test_ai_on_a_product_refreshes_the_source_videos_cover(self):
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True):
            _, tao = self._tao("p1", ai=True)
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen:
            tao.call_args.kwargs["ai"](Path("khung.jpg"), Path("ra.jpg"))
        self.assertEqual(gen.call_args.args[0], self.root / "s1.jpg")                       # ảnh bìa gốc của video NGUỒN, không phải của thành phẩm

    def test_no_original_cover_means_ai_starts_from_the_frame(self):
        self.thumb_path.side_effect = lambda item: None
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True):
            _, tao = self._tao("m1", ai=True)
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen:
            tao.call_args.kwargs["ai"](Path("khung.jpg"), Path("ra.jpg"))
        self.assertEqual(gen.call_args.args[0], Path("khung.jpg"))

    def test_character_composite_needs_only_one_frame_even_without_original_cover(self):
        self.thumb_path.side_effect = lambda item: None
        _, tao = self._tao("m1", kieu="nhan_vat")                    # ảnh ghép cắt thẳng từ video nguồn: khung chỉ để biết khổ
        self.assertIs(tao.call_args.kwargs["mot_khung"], True)

    def test_precomputed_original_cover_is_not_looked_up_again(self):
        self.thumb_path.reset_mock()
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True):
            _, tao = self._tao("m1", ai=True, anh_goc=(Path("da-co.jpg"), ""))
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen:
            tao.call_args.kwargs["ai"](Path("khung.jpg"), Path("ra.jpg"))
        self.assertEqual(gen.call_args.args[0], Path("da-co.jpg"))

    def _goi_route(self, ten_muc="m1", ai=False, kieu=None, **them):
        import asyncio
        from backend.kho_video.models.kho import LibraryNewCover
        from backend.kho_video.routes import kho as route
        return asyncio.run(route.api_library_thumb_new(ten_muc, LibraryNewCover(ai=ai, kieu=kieu, **them)))

    def test_route_passes_the_character_composite_style_and_reports_the_count(self):
        info = {"giay": 5.0, "khac": 0.3, "ai": True, "ai_loi": None, "ghi_chu": None, "ai_nen": "ghep", "ai_khac": 0.4, "ai_nguon": "gemini", "so_nhan_vat": 3}
        with mock.patch.object(quy_trinh.lib, "require_library"), mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value=info) as tao, mock.patch.object(quy_trinh, "mark_cover"):
            out = self._goi_route(kieu="nhan_vat")
        tao.assert_called_once_with("m1", kieu="nhan_vat", tieu_de=None, khi_chua_dat="giu")    # bấm tay: Claude thấy chưa đạt thì vẫn giữ ảnh
        self.assertEqual((out["nen"], out["so_nhan_vat"], out["nguon"]), ("ghep", 3, "gemini"))

    def test_route_returns_summary_and_marks_the_cover_stage(self):
        with mock.patch.object(quy_trinh.lib, "require_library"), \
                mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value={"giay": 31.4, "khac": 0.42, "ai": True, "ai_loi": None, "ghi_chu": None}) as tao, \
                mock.patch.object(quy_trinh, "mark_cover") as mark:
            out = self._goi_route(ai=False)                          # body.ai bị bỏ qua: luôn bằng AI
        tao.assert_called_once_with("m1", kieu=None, tieu_de=None, khi_chua_dat="giu")    # không chọn kiểu ghép nhân vật, không gửi tiêu đề: AI làm mới ảnh bìa gốc như cũ
        mark.assert_called_once_with("m1")
        self.assertEqual(out, {"ok": True, "giay": 31, "khac": 0.42, "ai": True, "nen": None, "nguon": None, "note": "", "so_nhan_vat": None,
                               "kiem": None, "kiem_mo_ta": ""})

    def test_route_bao_ket_qua_claude_kiem(self):
        kiem = {"trang_thai": "chua_dat", "loi": ["Sai dấu"], "sua": "Fix it.", "ly_do": "", "giay": 7.0}
        info = {"giay": 9.0, "khac": 0.3, "ghi_chu": "Claude kiểm ảnh bìa: CHƯA ĐẠT, Sai dấu", "kiem": kiem, "kiem_mo_ta": "Claude kiểm ảnh bìa: CHƯA ĐẠT, Sai dấu"}
        with mock.patch.object(quy_trinh.lib, "require_library"), mock.patch.object(quy_trinh, "mark_cover"),                 mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value=info):
            out = self._goi_route()
        self.assertEqual(out["kiem"], {"trang_thai": "chua_dat", "loi": ["Sai dấu"], "ly_do": ""}, "không trả lời dặn sửa tiếng Anh ra giao diện")
        self.assertIn("CHƯA ĐẠT", out["note"])

    def test_route_passes_an_explicit_title_to_print_on_the_cover(self):
        with mock.patch.object(quy_trinh.lib, "require_library"), mock.patch.object(quy_trinh, "mark_cover"), \
                mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value={"giay": 1.0, "khac": 0.3}) as tao:
            self._goi_route(tieu_de="  Sống Chậm Lại\n Để Thấy Mình Đủ ")
            self._goi_route(tieu_de="   ")
        self.assertEqual(tao.call_args_list[0].kwargs["tieu_de"], "Sống Chậm Lại Để Thấy Mình Đủ")
        self.assertIsNone(tao.call_args_list[1].kwargs["tieu_de"])               # chỉ khoảng trắng = không gửi tiêu đề

    def test_route_reports_the_ai_refresh_source_and_its_difference_from_the_original(self):
        info = {"giay": 31.4, "khac": 0.42, "ai": True, "ai_loi": None, "ghi_chu": None, "ai_nen": "anh_goc", "ai_khac": 0.31}
        with mock.patch.object(quy_trinh.lib, "require_library"), mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value=info), \
                mock.patch.object(quy_trinh, "mark_cover"):
            out = self._goi_route(ai=True)
        self.assertEqual((out["nen"], out["khac"]), ("anh_goc", 0.31))                       # độ khác của ảnh AI so với ảnh gốc, không phải của khung hình

    def test_route_maps_cover_error_to_422_and_unknown_item_to_404(self):
        with mock.patch.object(quy_trinh.lib, "require_library"), mock.patch.object(quy_trinh, "mark_cover") as mark:
            with mock.patch.object(quy_trinh, "tao_anh_bia_moi", side_effect=LoiAnhBia("Không lấy được khung hình nào từ video")):
                with self.assertRaises(HTTPException) as cm:
                    self._goi_route()
            self.assertEqual(cm.exception.status_code, 422)
            with self.assertRaises(HTTPException) as cm:
                self._goi_route("khong-co")
            self.assertEqual(cm.exception.status_code, 404)
        mark.assert_not_called()


class ProcessOriginalKhongLamAnhBiaTest(unittest.TestCase):
    def test_luu_thanh_pham_xong_la_xong_khong_tao_anh_bia(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "set_flow"), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao") as tao, mock.patch.object(quy_trinh, "tao_anh_bia_moi") as tao_moi:
            quy_trinh._process_original({"id": "a1", "title": "Tên", "description": "", "duration": 30}, _opts(new_cover=True), "QT", st, {"cancel": False})
        self.assertEqual((st["status"], st["product_id"]), ("done", "p1"))
        tao.assert_not_called()
        tao_moi.assert_not_called()
        self.assertNotIn("cover", st)


class ProcessOriginalGhiCongDoanTest(unittest.TestCase):
    """Chế độ giữ video gốc ghi nhận từng công đoạn thật (viết lại tên/mô tả, lưu thành phẩm) để trang Kết quả video và cổng Studio kiểm được."""
    ITEM = {"id": "a1", "title": "Tên gốc", "description": "mô tả", "duration": 30}

    def _chay(self, meta="done", add_loi=None, rewrite=True):
        ghi, st = [], {}

        def rewrite_meta(item, opts, s):
            s.update(meta=meta, meta_error="hỏng" if meta == "error" else None)
            return "Tên mới", "mô tả mới", None
        add_product = mock.Mock(side_effect=add_loi) if add_loi else mock.Mock(return_value={"id": "p1"})
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), mock.patch.object(quy_trinh.lib, "add_product", add_product), \
                mock.patch.object(quy_trinh.lib, "set_flow") as flow, mock.patch.object(quy_trinh, "_rewrite_meta", side_effect=rewrite_meta), \
                mock.patch.object(quy_trinh, "_mark", side_effect=lambda ma, o, tt, keys, error=None, job_id=None, steps_by=None: ghi.append((tt, tuple(keys), error))):
            quy_trinh._process_original(dict(self.ITEM), _opts(rewrite_meta=rewrite), "QT", st, {"cancel": False})
        return st, ghi, flow

    def test_thanh_cong_ghi_du_cac_cong_doan_theo_thu_tu(self):
        st, ghi, _ = self._chay()
        self.assertEqual([g[:2] for g in ghi], [("running", ("meta",)), ("success", ("meta",)), ("running", ("product",)), ("success", ("product",))])
        self.assertEqual(st["status"], "done")

    def test_viet_lai_ten_loi_thi_cong_doan_meta_loi_nhung_van_luu_thanh_pham(self):
        st, ghi, _ = self._chay(meta="error")
        self.assertIn(("failed", ("meta",), "hỏng"), ghi)
        self.assertIn(("success", ("product",), None), ghi)                          # thành phẩm vẫn lưu (giữ tên gốc); cổng Studio chặn vì meta lỗi
        self.assertEqual(st["status"], "done")

    def test_luu_thanh_pham_loi_thi_cong_doan_product_loi_va_video_loi(self):
        st, ghi, flow = self._chay(add_loi=RuntimeError("hết dung lượng"))
        self.assertIn(("failed", ("product",), "hết dung lượng"), ghi)
        self.assertEqual(st["status"], "error")
        self.assertEqual(flow.call_args.args[1], "error")

    def test_khong_bat_viet_lai_thi_khong_ghi_meta(self):
        _, ghi, _ = self._chay(rewrite=False)
        self.assertEqual([g[:2] for g in ghi], [("running", ("product",)), ("success", ("product",))])


if __name__ == "__main__":
    unittest.main()
