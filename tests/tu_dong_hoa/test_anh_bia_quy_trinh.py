"""Ảnh bìa MỚI trong quy trình giữ video gốc (tu_dong_hoa/services/quy_trinh.py: `_make_new_cover`, `tao_anh_bia_moi`, `_process_original`)."""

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
    base = {"mode": "original", "langs": ["vi"], "save_product": True, "new_cover": True}
    base.update(kw)
    return WorkflowOptions(**base)


class TuyChonTest(unittest.TestCase):
    def test_new_cover_needs_save_product(self):
        with self.assertRaises(HTTPException) as cm:
            quy_trinh._options_dict(_opts(save_product=False))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertTrue(quy_trinh._options_dict(_opts())["new_cover"])

    def test_cover_ai_flag_is_ignored_and_never_blocks_saving(self):
        """Từ 04/11/2026 mọi thumbnail mới đều do AI tạo nên `cover_ai` không còn công tắc: cấu hình cũ có cờ này (kể cả bật mà tắt new_cover) vẫn đọc và lưu được."""
        self.assertTrue(quy_trinh._options_dict(_opts(new_cover=False, cover_ai=True))["cover_ai"] is True)
        self.assertTrue(quy_trinh._options_dict(_opts(cover_ai=False))["new_cover"])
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
        mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True).start()          # mặc định Gemini bật; test Gemini tắt tự ghi đè
        mock.patch.object(quy_trinh.lam_moi_thumbnail, "META_DU_PHONG", False).start()          # máy thật đã đăng nhập Meta: không để test gọi Meta thật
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
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover"), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=lambda *a, **kw: (kw["ai"](Path("khung.jpg"), Path("ra.jpg")), {"giay": 31.4, "khac": 0.42})[1]) as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên mới", _opts(), st)
        video, duration, title, goc, dich = tao.call_args.args
        self.assertEqual((video, duration, title, goc), (self.video, 7578, "", self.goc))   # so với ảnh bìa gốc của video NGUỒN; tên "" = máy KHÔNG in tên (chữ do AI viết lại)
        self.assertEqual(dich, self.video.with_name("video.vi.jpg"))                                # cạnh thành phẩm
        self.assertIs(tao.call_args.kwargs["ai_bat_buoc"], True)                                    # AI lỗi thì lỗi, KHÔNG dùng khung hình làm tại máy thay thế
        self.assertIs(tao.call_args.kwargs["mot_khung"], True)                                      # AI làm mới từ ảnh bìa gốc: khung chỉ để biết khổ, khỏi chọn trong 8
        self.set_thumb.assert_called_once_with("p1", "AutoReup/Thanh pham/video.vi.jpg")             # ô thumb_vi_rel của THÀNH PHẨM
        self.assertEqual(st["cover"], "done")
        self.assertIn("AI làm mới từ ảnh bìa gốc", st["cover_info"])
    def test_cover_info_without_original_thumb(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=None), mock.patch.object(quy_trinh.gemini_web, "generate_cover"), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=lambda *a, **kw: (kw["ai"](Path("khung.jpg"), Path("ra.jpg")), {"giay": 5.0, "khac": None})[1]) as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(), st)
        self.assertEqual(st["cover_info"], "AI làm mới từ khung hình của video")                       # không có ảnh bìa gốc dùng được: nền là khung hình, vẫn do AI làm
        self.assertIs(tao.call_args.kwargs["mot_khung"], False)                                        # khung là ảnh đầu vào cho AI: vẫn chọn khung tốt nhất trong 8

    def test_new_title_goes_onto_the_image_only_when_it_was_really_rewritten(self):
        """Chữ trên ảnh mới không bao giờ là tên GỐC: chưa viết lại (same/error/không bật) thì AI tự viết lại chữ sẵn có như trước."""
        for st, mong_doi in (({"meta": "done"}, "Tên mới"), ({"meta": "same"}, None), ({"meta": "error"}, None), ({}, None)):
            with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, \
                    mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=lambda *a, **kw: (kw["ai"](Path("khung.jpg"), Path("ra.jpg")), {"giay": 1.0, "khac": 0.3})[1]):
                quy_trinh._make_new_cover("p1", "s1", "Tên mới", _opts(), dict(st))
            self.assertEqual(gen.call_args.kwargs["prompt"], quy_trinh.lam_moi_thumbnail.soan_prompt(mong_doi), st)

    def test_tao_anh_bia_moi_passes_the_title_to_the_shared_prompt(self):
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=lambda *a, **kw: (kw["ai"](Path("khung.jpg"), Path("ra.jpg")), {"giay": 1.0, "khac": 0.3})[1]):
            quy_trinh.tao_anh_bia_moi("p1", tieu_de="Trọng Sinh Về Năm 1990")
        self.assertIn('"Trọng Sinh Về Năm 1990"', gen.call_args.kwargs["prompt"])

    def _chay_ai(self, bat_gemini: bool, ket_qua: dict, goi_ai: bool = False):
        """Chạy `_make_new_cover` với `cover_ai`. `goi_ai`: hàm `anh_bia_moi.tao` giả gọi luôn hàm AI được truyền vào (như `tao` thật khi đã chọn xong khung hình)."""
        st = {}

        def tao_gia(*a, **kw):
            if goi_ai and kw.get("ai"):
                kw["ai"](Path("khung.jpg"), Path("ra.jpg"))
            return ket_qua
        with mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=bat_gemini), \
                mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=tao_gia) as tao:
            quy_trinh._make_new_cover("p1", "s1", "Tên mới", _opts(cover_ai=True), st)
        return st, tao, gen

    def test_ai_on_and_gemini_ready_refreshes_the_ORIGINAL_cover_with_the_shared_prompt(self):
        st, tao, gen = self._chay_ai(True, {"giay": 12.0, "khac": 0.3, "ai": True, "ai_loi": None}, goi_ai=True)
        self.assertTrue(callable(tao.call_args.kwargs["ai"]))
        # nền của AI là ảnh bìa GỐC của video gốc (không phải khung hình), lời nhờ là lời làm mới dùng chung, key = mã thành phẩm (lấy lại được ảnh khi Gemini treo)
        gen.assert_called_once_with(self.goc, Path("ra.jpg"), prompt=quy_trinh.lam_moi_thumbnail.soan_prompt(), key="p1")
        self.assertEqual(st["cover_goc"], "done")
        self.assertIn("AI làm mới từ ảnh bìa gốc", st["cover_info"])
        self.assertNotIn("cover_note", st)

    def test_ai_falls_back_to_the_chosen_frame_when_there_is_no_original_cover(self):
        with mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=None):
            st, _, gen = self._chay_ai(True, {"giay": 12.0, "khac": None, "ai": True, "ai_loi": None}, goi_ai=True)
        self.assertEqual(gen.call_args.args[0], Path("khung.jpg"))                           # khung hình đã chọn
        self.assertEqual(st["cover_goc"], "skip")
        self.assertIn("chưa có ảnh bìa", st["cover_goc_note"])
        self.assertIn("AI làm mới từ khung hình của video", st["cover_info"])

    def test_gemini_not_enabled_is_an_error_and_no_local_cover_is_made(self):
        """Người dùng chốt 04/11/2026: mọi thumbnail mới đều do AI tạo, không tự xử lý. Gemini chưa bật thì KHÔNG có ảnh, không đụng tới `anh_bia_moi.tao`, không ghi ô ảnh bìa."""
        st, tao, gen = self._chay_ai(False, {"giay": 12.0, "khac": 0.3})
        tao.assert_not_called()
        gen.assert_not_called()
        self.set_thumb.assert_not_called()
        self.assertEqual(st["cover"], "error")
        self.assertIn("Gemini chưa bật", st["cover_error"])
        self.assertNotIn("cover_info", st)
    def test_ai_failure_is_an_error_and_no_local_cover_is_made(self):
        """Hết hạn mức tạo ảnh của Gemini (đã gặp 04/11/2026: "I can create more images as soon as your limit resets") hoặc treo: báo lỗi, KHÔNG dùng khung hình thay thế."""
        st = {}
        loi = LoiAnhBia("AI không tạo được ảnh bìa mới: Gemini không tạo ảnh mà trả lời bằng chữ: “I can create more images as soon as your limit resets.”")
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=loi):
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(), st)
        self.assertEqual(st["cover"], "error")
        self.assertIn("limit resets", st["cover_error"])
        self.assertNotIn("cover_info", st)
        self.set_thumb.assert_not_called()
    def test_ai_result_still_too_similar_to_the_original_is_flagged(self):
        with mock.patch.object(quy_trinh.lam_moi_thumbnail, "do_khac_anh", return_value=0.02):
            st, _, _ = self._chay_ai(True, {"giay": 12.0, "khac": 0.3, "ai": True, "ai_loi": None}, goi_ai=True)
        self.assertEqual(st["cover"], "done")
        self.assertIn("còn giống ảnh gốc", st["cover_note"])
        self.assertIn("khác ảnh gốc 2%", st["cover_info"])

    def test_cover_goc_step_is_recorded_even_without_ai(self):
        st = {}
        with mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 5.0, "khac": 0.2}):
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(), st)
        self.assertEqual((st["cover_goc"], st["cover_goc_note"]), ("done", ""))

    def test_no_original_cover_is_a_skip_not_an_error(self):
        st = {}
        with mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=None), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", return_value={"giay": 5.0, "khac": None}):
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(), st)
        self.assertEqual((st["cover_goc"], st["cover"]), ("skip", "done"))

    def test_legacy_cover_ai_false_still_uses_ai(self):
        """Quy trình lưu từ trước có `cover_ai: false` (làm tại máy) nay cũng dùng AI: không còn công tắc."""
        st = {}
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=lambda *a, **kw: (kw["ai"](Path("khung.jpg"), Path("ra.jpg")), {"giay": 1.0, "khac": None})[1]):
            quy_trinh._make_new_cover("p1", "s1", "Tên", _opts(cover_ai=False), st)
        gen.assert_called_once()
        self.assertEqual(st["cover"], "done")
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


class ProcessOriginalAnhBiaTest(unittest.TestCase):
    ITEM = {"id": "a1", "title": "Original title", "description": "mô tả", "duration": 30}

    def _run(self, **kw):
        st, goi = {}, []
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "set_flow"), \
                mock.patch.object(quy_trinh, "_make_new_cover", side_effect=lambda *a, **k: goi.append(("cover", a[0], a[1], a[2]))):
            quy_trinh._process_original(dict(self.ITEM), _opts(**kw), "Quy trình thử", st, {"cancel": False})
        return st, goi

    def test_cover_runs_after_the_product_exists(self):
        st, goi = self._run(rewrite_meta=False)
        self.assertEqual(goi, [("cover", "p1", "a1", "Original title")])                    # quy trình không đăng: ảnh bìa là bước cuối trước khi xong
        self.assertEqual(st["status"], "done")

    def _anh_bia_loi(self, loi: Exception) -> dict:
        st = {}
        # Gemini phải "bật": DATA_DIR tạm của bộ test không bật AI nào, khi đó lỗi là "Gemini chưa bật" ngay trước `anh_bia_moi.tao` và test qua mà không hề
        # chạy tới lỗi tạo ảnh cần kiểm (đã gặp 06/12/2026)
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "set_flow"), \
                mock.patch.object(quy_trinh.lib, "get_item", return_value={"id": "p1"}), \
                mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=None), \
                mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True), \
                mock.patch.object(quy_trinh.lam_moi_thumbnail, "META_DU_PHONG", False), \
                mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=loi) as tao:
            quy_trinh._process_original(dict(self.ITEM), _opts(rewrite_meta=False), "Quy trình thử", st, {"cancel": False})
        tao.assert_called_once()
        return st

    def test_cover_failure_does_not_block_saving_the_product(self):
        st = self._anh_bia_loi(LoiAnhBia("hỏng"))
        self.assertEqual((st["status"], st["cover"], st["product_id"]), ("done", "error", "p1"))
        self.assertIn("hỏng", st["cover_error"])
        self.assertFalse(st["cover_tam_thoi"])                                              # lỗi thường: việc tự bù tính lượt

    def test_transient_ai_error_is_flagged_from_the_full_message(self):
        """Cờ lỗi tạm thời phía AI (`_bu_bia` trả lại lượt) xét trên thông báo ĐẦY ĐỦ: lỗi Gemini dài đứng trước đẩy phần của Meta AI ra khỏi bản cắt 200 ký tự."""
        st = self._anh_bia_loi(LoiAnhBia("AI không tạo được ảnh bìa mới: Gemini: " + "x" * 250
                                         + ". Meta AI: Meta AI báo lỗi thay vì tạo ảnh: “Đã xảy ra lỗi.” (lỗi phía máy chủ Meta)."))
        self.assertNotIn("lỗi phía máy chủ", st["cover_error"])
        self.assertTrue(st["cover_tam_thoi"])

    def test_cover_uses_the_rewritten_title(self):
        with mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tên đã viết lại", "mô tả mới", [])), \
                mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), mock.patch.object(quy_trinh.lib, "save_meta_vi"):
            st, goi = self._run(rewrite_meta=True)
        self.assertEqual(goi[0], ("cover", "p1", "a1", "Tên đã viết lại"))                  # tên in lên ảnh là tên sẽ đăng, không phải tên gốc


class ProcessOriginalGhiCongDoanTest(unittest.TestCase):
    """Chế độ giữ video gốc ghi nhận từng công đoạn thật (viết lại tên/mô tả, lưu thành phẩm, ảnh bìa mới) để trang Kết quả video và cổng Studio kiểm được."""
    ITEM = {"id": "a1", "title": "Tên gốc", "description": "mô tả", "duration": 30}

    def _chay(self, meta="done", add_loi=None, rewrite=True, new_cover=True):
        ghi, st = [], {}

        def rewrite_meta(item, opts, s):
            s.update(meta=meta, meta_error="hỏng" if meta == "error" else None)
            return "Tên mới", "mô tả mới", None
        add_product = mock.Mock(side_effect=add_loi) if add_loi else mock.Mock(return_value={"id": "p1"})
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("x.mp4", "mp4")), mock.patch.object(quy_trinh.lib, "add_product", add_product), \
                mock.patch.object(quy_trinh.lib, "set_flow") as flow, mock.patch.object(quy_trinh, "_rewrite_meta", side_effect=rewrite_meta), \
                mock.patch.object(quy_trinh, "_make_thumb_vi"), \
                mock.patch.object(quy_trinh, "_make_new_cover", side_effect=lambda *a, **k: quy_trinh._mark("a1", a[3], "success", ("newcover",)) if a[3].new_cover else None), \
                mock.patch.object(quy_trinh, "_mark", side_effect=lambda ma, o, tt, keys, error=None, job_id=None, steps_by=None: ghi.append((tt, tuple(keys), error))):
            quy_trinh._process_original(dict(self.ITEM), _opts(rewrite_meta=rewrite, new_cover=new_cover), "QT", st, {"cancel": False})
        return st, ghi, flow

    def test_thanh_cong_ghi_du_ba_cong_doan_theo_thu_tu(self):
        st, ghi, _ = self._chay()
        self.assertEqual([g[:2] for g in ghi], [("running", ("meta",)), ("success", ("meta",)), ("running", ("product",)), ("success", ("product",)), ("success", ("newcover",))])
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
        _, ghi, _ = self._chay(rewrite=False, new_cover=False)
        self.assertEqual([g[:2] for g in ghi], [("running", ("product",)), ("success", ("product",))])


if __name__ == "__main__":
    unittest.main()
