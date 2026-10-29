"""Ảnh bìa MỚI trong quy trình giữ video gốc (services/tu_dong_hoa/quy_trinh.py: `_make_new_cover`, `_process_original`, `_dang_trinh_duyet`)."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.mo_hinh import DangTrinhDuyet, WorkflowOptions
from backend.services.dung_video.anh_bia_moi import LoiAnhBia
from backend.services.tu_dong_hoa import quy_trinh


def _opts(**kw):
    base = {"mode": "original", "langs": ["vi"], "save_product": True, "new_cover": True}
    base.update(kw)
    return WorkflowOptions(**base)


class TuyChonTest(unittest.TestCase):
    def test_new_cover_needs_save_product(self):
        with self.assertRaises(HTTPException) as cm:
            quy_trinh._options_dict(_opts(save_product=False))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertTrue(quy_trinh._options_dict(_opts())["new_cover"])

    def test_cover_ai_needs_new_cover(self):
        with self.assertRaises(HTTPException) as cm:
            quy_trinh._options_dict(_opts(new_cover=False, cover_ai=True))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertTrue(quy_trinh._options_dict(_opts(cover_ai=True))["cover_ai"])

    def test_defaults_are_off(self):
        self.assertFalse(WorkflowOptions(langs=["vi"]).cover_ai)
        self.assertFalse(WorkflowOptions(langs=["vi"]).new_cover)
        self.assertFalse(DangTrinhDuyet(dich=["0123456789ab"]).anh_bia)
        self.assertTrue(DangTrinhDuyet(dich=["0123456789ab"], anh_bia=True).anh_bia)


class TaoAnhBiaMoiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "AutoReup" / "Thanh pham" / "video.mp4"
        self.goc = self.root / "YouTube" / "Kenh" / "goc.jpg"
        items = {"p1": {"id": "p1", "duration": 7578}, "s1": {"id": "s1"}}
        for p in (
            mock.patch.object(quy_trinh.lib, "LIBRARY_DIR", self.root),
            mock.patch.object(quy_trinh.lib, "get_item", side_effect=lambda i: items.get(i)),
            mock.patch.object(quy_trinh.lib, "source_path", side_effect=lambda i, t=None: (str(self.video), "mp4")),
            mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=self.goc),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.set_thumb = mock.patch.object(quy_trinh.lib, "set_thumb_vi").start()
        self.addCleanup(mock.patch.stopall)

    def test_off_does_nothing(self):
        st = {}
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao") as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(new_cover=False), st)
        tao.assert_not_called()
        self.assertEqual(st, {})
        self.set_thumb.assert_not_called()

    def test_creates_cover_next_to_the_product_and_records_it(self):
        st = {}
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 31.4, "khac": 0.42}) as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên mới", _opts(), st)
        video, duration, title, goc, dich = tao.call_args.args
        self.assertEqual((video, duration, title, goc), (self.video, 7578, "Tên mới", self.goc))   # so với ảnh bìa gốc của video NGUỒN
        self.assertEqual(dich, self.video.with_name("video.vi.jpg"))                                # cạnh thành phẩm
        self.set_thumb.assert_called_once_with("p1", "AutoReup/Thanh pham/video.vi.jpg")             # ô thumb_vi_rel của THÀNH PHẨM
        self.assertEqual(st["cover"], "done")
        self.assertEqual(st["cover_info"], "khung hình ở giây 31, khác ảnh gốc 42%")

    def test_cover_info_without_original_thumb(self):
        st = {}
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 5.0, "khac": None}):
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(), st)
        self.assertEqual(st["cover_info"], "khung hình ở giây 5")

    def _chay_ai(self, bat_gemini: bool, ket_qua: dict):
        st = {}
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=bat_gemini), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value=ket_qua) as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên mới", _opts(cover_ai=True), st)
        return st, tao

    def test_ai_on_and_gemini_ready_passes_a_callable_that_calls_gemini(self):
        st, tao = self._chay_ai(True, {"giay": 12.0, "khac": 0.3, "ai": True, "ai_loi": None})
        ai = tao.call_args.kwargs["ai"]
        self.assertTrue(callable(ai))
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen:
            ai(Path("khung.jpg"), Path("ra.jpg"))
        gen.assert_called_once_with(Path("khung.jpg"), Path("ra.jpg"), prompt=quy_trinh.anh_bia_moi.PROMPT_AI, key="p1")   # key = mã thành phẩm: lấy lại được ảnh khi Gemini treo
        self.assertIn("AI làm sạch khung hình", st["cover_info"])
        self.assertNotIn("cover_note", st)

    def test_ai_on_but_gemini_not_enabled_falls_back_with_a_note(self):
        st, tao = self._chay_ai(False, {"giay": 12.0, "khac": 0.3, "ai": False, "ai_loi": None})
        self.assertIsNone(tao.call_args.kwargs["ai"])                                       # không gọi Gemini khi chưa bật/đăng nhập
        self.assertEqual(st["cover"], "done")
        self.assertIn("AI chưa bật", st["cover_note"])

    def test_ai_error_is_reported_but_the_cover_still_exists(self):
        st, _ = self._chay_ai(True, {"giay": 12.0, "khac": 0.3, "ai": False, "ai_loi": "treo ở Creating your image"})
        self.assertEqual(st["cover"], "done")
        self.assertIn("treo ở Creating your image", st["cover_note"])
        self.assertNotIn("AI làm sạch", st["cover_info"])

    def test_ai_off_never_touches_gemini(self):
        st = {}
        with mock.patch.object(quy_trinh.gemini_web, "enabled", side_effect=AssertionError("không được hỏi Gemini")), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 1.0, "khac": None, "ai": False, "ai_loi": None}) as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(cover_ai=False), st)
        self.assertIsNone(tao.call_args.kwargs["ai"])

    def test_failure_is_noted_and_never_raises(self):
        st = {}
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=LoiAnhBia("Không lấy được khung hình nào từ video")):
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(), st)
        self.assertEqual(st["cover"], "error")
        self.assertIn("khung hình", st["cover_error"])
        self.set_thumb.assert_not_called()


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
        self.addCleanup(mock.patch.stopall)

    def _tao(self, muc, **kw):
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 9.0, "khac": 0.3, "ai": False, "ai_loi": None}) as tao:
            info = quy_trinh.tao_anh_bia_moi(muc, **kw)
        return info, tao

    def test_plain_item_uses_its_own_title_and_own_thumbnail_as_the_original(self):
        info, tao = self._tao("m1")
        video, duration, title, goc, dich = tao.call_args.args
        self.assertEqual((video, duration, title, goc), (self.video, 60, "Tên mục", self.root / "m1.jpg"))
        self.assertEqual(dich, self.video.with_name("video.vi.jpg"))
        self.set_thumb.assert_called_once_with("m1", "YouTube/Kenh/video.vi.jpg")
        self.assertIsNone(info["ghi_chu"])

    def test_product_compares_against_the_source_thumbnail(self):
        _, tao = self._tao("p1")
        self.assertEqual(tao.call_args.args[3], self.root / "s1.jpg")
        self.assertEqual(tao.call_args.args[2], "Tên thành phẩm")

    def test_title_can_be_overridden(self):
        _, tao = self._tao("m1", tieu_de="Tên khác")
        self.assertEqual(tao.call_args.args[2], "Tên khác")

    def test_missing_item_raises_cover_error(self):
        with self.assertRaises(LoiAnhBia):
            quy_trinh.tao_anh_bia_moi("khong-co")
        self.set_thumb.assert_not_called()

    def test_failure_propagates_and_does_not_record_a_cover(self):
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=LoiAnhBia("Không lấy được khung hình nào từ video")):
            with self.assertRaises(LoiAnhBia):
                quy_trinh.tao_anh_bia_moi("m1")
        self.set_thumb.assert_not_called()

    def test_ai_requested_but_gemini_off_makes_it_locally_with_a_note(self):
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=False):
            info, tao = self._tao("m1", ai=True)
        self.assertIsNone(tao.call_args.kwargs["ai"])
        self.assertIn("AI chưa bật", info["ghi_chu"])

    def test_ai_requested_and_gemini_on_passes_a_callable_keyed_by_the_item(self):
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True):
            _, tao = self._tao("m1", ai=True)
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen:
            tao.call_args.kwargs["ai"](Path("khung.jpg"), Path("ra.jpg"))
        gen.assert_called_once_with(Path("khung.jpg"), Path("ra.jpg"), prompt=quy_trinh.anh_bia_moi.PROMPT_AI, key="m1")

    def _goi_route(self, ten_muc="m1", ai=False):
        import asyncio
        from backend.mo_hinh import LibraryNewCover
        from backend.routes.kho_video import kho as route
        return asyncio.run(route.api_library_thumb_new(ten_muc, LibraryNewCover(ai=ai)))

    def test_route_returns_summary_and_marks_the_cover_stage(self):
        with mock.patch.object(quy_trinh.lib, "require_library"), \
                mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value={"giay": 31.4, "khac": 0.42, "ai": True, "ai_loi": None, "ghi_chu": None}) as tao, \
                mock.patch.object(quy_trinh, "mark_cover") as mark:
            out = self._goi_route(ai=True)
        tao.assert_called_once_with("m1", True)
        mark.assert_called_once_with("m1")
        self.assertEqual(out, {"ok": True, "giay": 31, "khac": 0.42, "ai": True, "note": ""})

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


class ProcessOriginalAnhBiaTest(unittest.TestCase):
    ITEM = {"id": "a1", "title": "Original title", "description": "mô tả", "duration": 30}

    def _run(self, **kw):
        st, goi = {}, []
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "set_flow"), \
                mock.patch.object(quy_trinh, "_dang_trinh_duyet", side_effect=lambda *a, **k: goi.append("dang")), \
                mock.patch.object(quy_trinh, "_make_new_cover", side_effect=lambda *a, **k: goi.append(("cover", a[0], a[1], a[2]))):
            quy_trinh._process_original(dict(self.ITEM), _opts(**kw), "Quy trình thử", st, {"cancel": False})
        return st, goi

    def test_cover_runs_after_the_product_exists_and_before_posting(self):
        st, goi = self._run(rewrite_meta=False)
        self.assertEqual(goi, [("cover", "p1", "a1", "Original title"), "dang"])            # cover trước đăng: bộ đăng cần ảnh đã có
        self.assertEqual(st["status"], "done")

    def test_cover_failure_does_not_block_saving_or_posting(self):
        goi, st = [], {}
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "set_flow"), \
                mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=LoiAnhBia("hỏng")), \
                mock.patch.object(quy_trinh, "_dang_trinh_duyet", side_effect=lambda *a, **k: goi.append("dang")):
            quy_trinh._process_original(dict(self.ITEM), _opts(rewrite_meta=False), "Quy trình thử", st, {"cancel": False})
        self.assertEqual((st["status"], st["cover"], st["product_id"]), ("done", "error", "p1"))
        self.assertEqual(goi, ["dang"])                                                      # vẫn đăng (với ảnh bìa mặc định)

    def test_cover_uses_the_rewritten_title(self):
        with mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tên đã viết lại", "mô tả mới", [])), \
                mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), mock.patch.object(quy_trinh.lib, "save_meta_vi"):
            st, goi = self._run(rewrite_meta=True)
        self.assertEqual(goi[0], ("cover", "p1", "a1", "Tên đã viết lại"))                  # tên in lên ảnh là tên sẽ đăng, không phải tên gốc


class DangTruyenAnhBiaTest(unittest.TestCase):
    def test_flag_goes_to_the_posting_queue(self):
        for co in (True, False):
            with self.subTest(anh_bia=co), mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", return_value=[]) as xh, \
                    mock.patch.object(quy_trinh, "_mark"):
                opts = _opts(dang={"dich": ["0123456789ab"], "nhan_ai": False, "anh_bia": co})
                quy_trinh._dang_trinh_duyet("p1", opts, {}, "a1")
            self.assertEqual(xh.call_args.kwargs["anh_bia"], co)


if __name__ == "__main__":
    unittest.main()
