"""Quy trình chuẩn (dung_video/services/quy_trinh_chuan.py): đồ thị công đoạn, chữ ký, trạng thái "cần làm lại", ghi nhận từ quy trình
theo lịch và bộ nhớ đệm bản dịch."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.tu_dong_hoa.models.dang_bai import DangTrinhDuyet
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.giong_noi.services import long_tieng
from backend.dung_video.services import quy_trinh_chuan
from backend.tu_dong_hoa.services import quy_trinh
from backend.kho_video.services import kho as lib


def _opts(**kw) -> dict:
    return WorkflowOptions(langs=["vi"], **kw).model_dump()


ITEM = {"id": "a1", "size": 1000}


class GraphTest(unittest.TestCase):
    def test_declared_order_is_topological_and_unique(self):
        seen = set()
        for s in quy_trinh_chuan.STAGES:
            self.assertNotIn(s.key, seen)
            self.assertTrue(set(s.needs) <= seen, s.key)
            seen.add(s.key)

    def test_bad_declaration_is_rejected_at_import_time(self):
        bad = (quy_trinh_chuan.Stage("a", "A", ("b",)), quy_trinh_chuan.Stage("b", "B"))
        with mock.patch.object(quy_trinh_chuan, "STAGES", bad):
            with self.assertRaises(ValueError):
                quy_trinh_chuan._check_graph()

    def test_enabled_follows_options(self):
        keys = lambda o: [s.key for s in quy_trinh_chuan.enabled(o)]   # noqa: E731
        self.assertEqual(keys(_opts()), ["download", "transcript", "meta", "translate", "voice", "render", "qc", "product"])   # meta: viết lại tên và mô tả (cả chế độ dịch từ 16/11/2026)
        full = _opts(auto_edit=AutoEdit(trim_start=3), thumb_vi=True, auto_gender=True, dang=_dang())
        self.assertEqual(keys(full), [s.key for s in quy_trinh_chuan.STAGES if s.key not in ("newcover", "cover", "shorts", "fbngan")])   # ảnh bìa: tầng Studio từ 11/12/2026
        self.assertEqual(keys(_opts(shorts=True))[-1], "shorts", "bản Shorts (28/11/2026): chỉ khi bật, sau khi lưu thành phẩm")
        self.assertNotIn("shorts", keys(_opts(shorts=True, save_product=False)))
        self.assertEqual(keys(_opts(auto_gender=True)), ["download", "transcript", "meta", "gender", "translate", "voice", "render", "qc", "product"])
        self.assertEqual(keys(_opts(render=False)), ["download", "transcript", "translate", "voice"])
        self.assertEqual(keys(_opts(mode="original", auto_edit=AutoEdit(trim_start=3))), ["download", "edit", "product"])
        # giữ video gốc: viết lại tên/mô tả và lưu thành phẩm là các công đoạn riêng; ảnh bìa (`new_cover` cũ bị bỏ qua) do tầng Studio làm từ 11/12/2026
        self.assertEqual(keys(_opts(mode="original", rewrite_meta=True, new_cover=True)), ["download", "meta", "product"])
        self.assertEqual(keys(_opts(mode="original", rewrite_meta=True, new_cover=True, save_product=False)), ["download"])

    def test_disabled_stage_is_skipped_when_resolving_dependencies(self):
        self.assertEqual(quy_trinh_chuan.deps("qc", _opts()), ["render"])                        # edit tắt: qc nối thẳng render
        self.assertEqual(quy_trinh_chuan.deps("qc", _opts(auto_edit=AutoEdit(trim_start=3))), ["edit"])   # edit đã sau render
        dang = _dang()
        self.assertEqual(quy_trinh_chuan.deps("publish", _opts(dang=dang)), ["qc"])
        self.assertEqual(quy_trinh_chuan.deps("publish", _opts(dang=dang, mode="original")), ["download"])

    def test_descendants_use_the_full_graph(self):
        # Ảnh bìa mới không cần video đã dựng (15/11/2026, xem test_buoc_doc_lap.py): làm lại Dựng video không kéo theo nó
        self.assertEqual(quy_trinh_chuan.descendants("render"), ["render", "edit", "qc", "product", "shorts", "fbngan", "publish"])
        self.assertEqual(quy_trinh_chuan.descendants("cover"), ["cover", "publish"])
        self.assertEqual(quy_trinh_chuan.descendants("transcript")[:5], ["transcript", "meta", "gender", "translate", "voice"])
        self.assertNotIn("cover", quy_trinh_chuan.descendants("transcript"))


class SignatureTest(unittest.TestCase):
    def _changed(self, **kw) -> set:
        base = quy_trinh_chuan.signatures(ITEM, _full())
        other = quy_trinh_chuan.signatures(ITEM, {**_full(), **kw})
        return {k for k in base if base[k] != other.get(k)}

    def test_same_options_same_signatures(self):
        self.assertEqual(quy_trinh_chuan.signatures(ITEM, _full()), quy_trinh_chuan.signatures(ITEM, _full()))

    def test_changing_voice_option_invalidates_from_voice_onward_only(self):
        self.assertEqual(self._changed(gender="Male"), {"voice", "render", "edit", "qc", "product", "publish"})

    def test_changing_translation_style_invalidates_from_translate(self):
        self.assertEqual(self._changed(genre="movie"), {"meta", "translate", "voice", "render", "edit", "qc", "product", "publish"})   # tên/mô tả viết theo thể loại

    def test_changing_source_language_invalidates_everything_after_download(self):
        self.assertEqual(self._changed(src_lang="zh"), {"transcript", "meta", "translate", "voice", "render", "edit", "qc", "product", "publish"})

    def test_old_cover_options_change_no_signature(self):
        """Tuỳ chọn ảnh bìa cũ của quy trình (`thumb_vi`, `new_cover`, `cover_style`) đã gỡ 11/12/2026: đổi chúng không làm công đoạn nào cần làm lại."""
        self.assertEqual(self._changed(thumb_vi=False, new_cover=True, cover_style="nhan_vat"), set())

    def test_changing_edit_keeps_render(self):
        got = self._changed(auto_edit={"trim_start": 5, "trim_end": 0, "logo": None, "watermark": None, "regions": [],
                                       "format": "original", "fit": "blur"})
        self.assertEqual(got, {"edit", "qc", "product", "publish"})

    def test_download_signature_follows_the_file(self):
        a = quy_trinh_chuan.signatures({"id": "a1", "size": 1}, _full())["download"]
        b = quy_trinh_chuan.signatures({"id": "a1", "size": 2}, _full())["download"]
        self.assertNotEqual(a, b)


def _dang() -> DangTrinhDuyet:
    return DangTrinhDuyet(dich=["0123456789ab"])


def _full() -> dict:
    return _opts(auto_edit=AutoEdit(trim_start=3), thumb_vi=True, dang=_dang())


class LibraryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        (self.root / "Bilibili/K/v.mp4").write_bytes(b"x")
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root),
                         mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "V", "rel": "Bilibili/K/v.mp4", "ext": "mp4",
                          "size": 1000, "added_at": "2026-10-01T10:00:00"}])

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def item(self) -> dict:
        return lib.get_item("a1")

    def state(self, options) -> dict:
        return {d["key"]: d["state"] for d in quy_trinh_chuan.describe(self.item(), options)}


class DescribeTest(LibraryCase):
    def test_fresh_item_is_pending_with_download_done(self):
        st = self.state(_opts())
        self.assertEqual(st["download"], "done")
        self.assertEqual(st["transcript"], "pending")
        self.assertEqual(st["edit"], "off")
        self.assertEqual(quy_trinh_chuan.next_runs(self.item(), _opts()), ["transcript", "meta", "translate", "voice", "render", "qc", "product"])

    def test_recorded_success_is_done_until_options_change(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {k: quy_trinh_chuan.make_record("success", sigs[k]) for k in sigs if k != "download"})
        self.assertEqual(set(self.state(o).values()), {"done", "off"})
        self.assertEqual(quy_trinh_chuan.next_runs(self.item(), o), [])
        st = self.state(_opts(gender="Male"))
        self.assertEqual((st["transcript"], st["translate"], st["voice"], st["render"], st["qc"]),
                         ("done", "done", "stale", "stale", "stale"))
        self.assertEqual(quy_trinh_chuan.next_runs(self.item(), _opts(gender="Male")), ["voice", "render", "qc", "product"])

    def test_failed_and_running_states(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {"transcript": quy_trinh_chuan.make_record("success", sigs["transcript"]),
                               "translate": quy_trinh_chuan.make_record("failed", sigs["translate"], error="hết hạn mức"),
                               "voice": quy_trinh_chuan.make_record("running", sigs["voice"])})
        st = self.state(o)
        self.assertEqual((st["transcript"], st["translate"], st["voice"]), ("done", "failed", "running"))
        failed = next(d for d in quy_trinh_chuan.describe(self.item(), o) if d["key"] == "translate")
        self.assertEqual(failed["error"], "hết hạn mức")

    def test_without_options_reports_only_recorded_state(self):
        quy_trinh_chuan.record("a1", {"voice": quy_trinh_chuan.make_record("success", "x")})
        st = self.state(None)
        self.assertEqual((st["voice"], st["render"]), ("done", "pending"))

    def test_finished_item_without_options_treats_unrecorded_optional_stages_as_off(self):
        # Chạy tay xong (không biết cấu hình): chỉnh sửa/ảnh bìa/Studio chưa từng ghi thì là "không dùng", không kẹt 6/9
        done = {"success": quy_trinh_chuan.make_record("success", "x")}
        quy_trinh_chuan.record("a1", {k: done["success"] for k in ("transcript", "translate", "voice", "render", "qc")})
        item = {**self.item(), "flow": {"status": "done"}}
        st = {d["key"]: d["state"] for d in quy_trinh_chuan.describe(item, None)}
        self.assertEqual((st["edit"], st["cover"], st["publish"]), ("off", "off", "off"))
        self.assertEqual(sum(1 for v in st.values() if v == "done"), 6)
        self.assertNotIn("pending", st.values())
        # Công đoạn tuỳ chọn đã ghi nhận thì vẫn là done; video chưa xong thì vẫn là pending
        quy_trinh_chuan.record("a1", {"publish": done["success"]})
        self.assertEqual({d["key"]: d["state"] for d in quy_trinh_chuan.describe({**self.item(), "flow": {"status": "done"}}, None)}["publish"], "done")
        self.assertEqual({d["key"]: d["state"] for d in quy_trinh_chuan.describe(self.item(), None)}["edit"], "pending")

    def test_library_summary_counts_present_items_and_bytes(self):
        self.assertEqual(lib.summary(), {"count": 1, "bytes": 1000})
        (self.root / "Bilibili/K/v.mp4").unlink()
        self.assertEqual(lib.summary(), {"count": 0, "bytes": 1000})

    def test_unknown_stage_key_is_rejected(self):
        with self.assertRaises(KeyError):
            quy_trinh_chuan.record("a1", {"khong-co": quy_trinh_chuan.make_record("success", "x")})
        with self.assertRaises(KeyError):
            quy_trinh_chuan.invalidate("a1", "khong-co")


class BuocConTest(LibraryCase):
    """Chi tiết từng bước con của một công đoạn (trang Kết quả video): lưu cùng bản ghi công đoạn nên bền, không làm đổi trạng thái."""

    def test_steps_are_saved_with_the_record_and_returned_by_describe(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        ghi = {k: quy_trinh_chuan.make_record("success", sigs[k]) for k in sigs if k != "download"}      # đủ các bước đứng trước, nếu không `voice` bị STALE
        ghi["voice"] = quy_trinh_chuan.make_record("success", sigs["voice"], steps=[
            {"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "done", "seconds": 12.34, "detail": "120 dòng", "percent": 100, "started": 5}])
        quy_trinh_chuan.record("a1", ghi)
        ds = {d["key"]: d for d in quy_trinh_chuan.describe(self.item(), o)}
        self.assertEqual(ds["voice"]["steps"], [{"name": "Dịch và đọc: Tiếng Việt", "status": "done", "seconds": 12.3, "detail": "120 dòng"}])
        self.assertEqual(ds["transcript"]["steps"], [])           # không truyền thì rỗng, bản ghi cũ không có khoá `steps` vẫn đọc được
        self.assertNotIn("steps", lib.get_item("a1")["stages"]["transcript"])
        self.assertEqual(self.state(o)["voice"], "done")          # bước con chỉ để xem: không đổi trạng thái hay chữ ký

    def test_malformed_and_excess_steps_are_dropped_not_raised(self):
        gon = quy_trinh_chuan.gon_buoc([{"name": "A", "status": "lạ"}, "x", None, {"detail": "không tên"}, {"name": "B", "detail": "d" * 500, "seconds": True}]
                                       + [{"name": f"N{i}"} for i in range(30)])
        self.assertEqual(len(gon), quy_trinh_chuan.BUOC_CON_TOI_DA)
        self.assertEqual(gon[0], {"name": "A", "status": "done"})   # trạng thái lạ về "done"
        self.assertEqual(len(gon[1]["detail"]), 200)
        self.assertNotIn("seconds", gon[1])                         # bool không phải số giây

    def test_rerun_from_a_stage_drops_its_steps(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {k: quy_trinh_chuan.make_record("success", sigs[k], steps=[{"name": "bước", "status": "done"}]) for k in sigs if k != "download"})
        quy_trinh_chuan.invalidate("a1", "voice")
        ds = {d["key"]: d for d in quy_trinh_chuan.describe(self.item(), o)}
        self.assertEqual(ds["voice"]["steps"], [])
        self.assertEqual(len(ds["translate"]["steps"]), 1)          # bước đứng trước giữ nguyên

    def test_mark_stores_steps_per_stage_and_job_steps_are_split_by_stage(self):
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        from backend.tu_dong_hoa.services import quy_trinh
        chia = quy_trinh._buoc_theo_cong_doan([{"key": "lang:vi", "name": "Dịch và đọc", "status": "done"}, {"key": "scan-texts", "name": "Dò chữ", "status": "done"},
                                               {"key": "edit", "name": "Chỉnh sửa", "status": "done"}, {"key": "render", "name": "Dựng", "status": "done"},
                                               {"key": "lạ", "name": "bỏ"}])
        self.assertEqual({k: [b["name"] for b in v] for k, v in chia.items()},
                         {"translate": ["Dịch: Dịch và đọc"], "voice": ["Dịch và đọc"], "edit": ["Dò chữ", "Chỉnh sửa"], "render": ["Dựng"]})
        quy_trinh._mark("a1", WorkflowOptions(langs=["vi"]), "success", ("voice", "render"), steps_by=chia)
        st = lib.get_item("a1")["stages"]
        self.assertEqual(st["voice"]["steps"][0]["name"], "Dịch và đọc")
        self.assertEqual(st["render"]["steps"][0]["name"], "Dựng")
        self.assertNotIn("edit", st)                                # chỉ ghi công đoạn nằm trong `keys`


class ThoiGianBuocTest(LibraryCase):
    """Thời gian từng công đoạn, lý do "cần làm lại" và tổng thời gian (trang Kết quả video)."""

    def _ds(self, options) -> dict:
        return {d["key"]: d for d in quy_trinh_chuan.describe(self.item(), options)}

    def test_seconds_come_from_the_running_record_written_before(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        with mock.patch.object(quy_trinh_chuan, "now_iso", side_effect=["2026-11-12T10:00:00", "2026-11-12T10:02:05"]):
            quy_trinh_chuan.record("a1", {"product": quy_trinh_chuan.make_record("running", sigs["product"])})
            quy_trinh_chuan.record("a1", {"product": quy_trinh_chuan.make_record("success", sigs["product"])})
        rec = lib.get_item("a1")["stages"]["product"]
        self.assertEqual((rec["seconds"], rec["started"]), (125.0, "2026-11-12T10:00:00"))

    def test_no_running_record_means_no_seconds_and_explicit_seconds_win(self):
        quy_trinh_chuan.record("a1", {"qc": quy_trinh_chuan.make_record("success", "x")})
        self.assertNotIn("seconds", lib.get_item("a1")["stages"]["qc"])
        self.assertIsNone(self._ds(None)["qc"]["seconds"])
        quy_trinh_chuan.record("a1", {"qc": quy_trinh_chuan.make_record("success", "x", seconds=7.26, started="2026-11-12T10:00:00")})
        self.assertEqual(self._ds(None)["qc"]["seconds"], 7.3)

    def test_old_record_falls_back_to_the_sum_of_its_sub_steps(self):
        quy_trinh_chuan.record("a1", {"voice": quy_trinh_chuan.make_record("success", "x", steps=[{"name": "a", "seconds": 10}, {"name": "b", "seconds": 5.5}])})
        self.assertEqual(self._ds(None)["voice"]["seconds"], 15.5)

    def test_stale_reason_separates_changed_options_from_a_stale_previous_step(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {k: quy_trinh_chuan.make_record("success", sigs[k]) for k in sigs if k != "download"})
        ds = self._ds(_opts(gender="Male"))                       # đổi giọng đọc: chỉ bước Lồng tiếng đổi tuỳ chọn, các bước sau chỉ bị kéo theo
        self.assertEqual((ds["voice"]["state"], ds["voice"]["stale_why"], ds["voice"]["stale_by"]), ("stale", "tuy_chon", None))
        self.assertEqual((ds["render"]["state"], ds["render"]["stale_why"], ds["render"]["stale_by"]), ("stale", "buoc_truoc", "Lồng tiếng và trộn âm"))
        self.assertEqual((ds["translate"]["state"], ds["translate"]["stale_why"]), ("done", None))

    def test_hop_khoang_counts_overlap_once(self):
        self.assertEqual(quy_trinh_chuan.hop_khoang([(0, 10), (5, 12), (20, 25)]), 17)
        self.assertEqual(quy_trinh_chuan.hop_khoang([(0, 10), (2, 4)]), 10)
        self.assertEqual(quy_trinh_chuan.hop_khoang([]), 0)

    def test_total_counts_ran_stages_and_overlap_once(self):
        from backend.tang.services import san_sang
        buoc = [{"state": "done", "seconds": 60, "started": "2026-11-12T10:00:00"},
                {"state": "done", "seconds": 60, "started": "2026-11-12T10:00:30"},     # chạy chồng 30 giây với bước trên
                {"state": "failed", "seconds": 10, "started": None},                    # bản ghi cũ: cộng thẳng
                {"state": "stale", "seconds": 100, "started": "2026-11-01T10:00:00"},   # chờ làm lại: vẫn là thời gian của lần chạy trước
                {"state": "pending", "seconds": 999, "started": None},                  # chưa chạy: bỏ qua dù còn số liệu
                {"state": "running", "seconds": None, "started": None}]
        self.assertEqual(san_sang._tong_giay(buoc), 200.0)
        self.assertIsNone(san_sang._tong_giay([{"state": "done", "seconds": None, "started": None}]))
        self.assertIn("phía trước", san_sang._chu_trang_thai({"state": "stale", "stale_why": "buoc_truoc", "stale_by": "Dịch"}))
        self.assertIn("tuỳ chọn", san_sang._chu_trang_thai({"state": "stale", "stale_why": "tuy_chon"}))

    def test_job_steps_become_one_span_per_stage_and_mark_stores_it(self):
        gio = quy_trinh._thoi_gian_theo_cong_doan({
            "voice": [{"started": 1000.0, "seconds": 30.0}, {"started": 1010.0, "seconds": 50.0}],      # hai ngôn ngữ song song: 1000 → 1060
            "render": [{"started": 1060.0, "seconds": 20.0}, {"name": "thiếu số liệu"}],
            "qc": [{"name": "không có giờ"}]})
        self.assertEqual(gio["voice"][1], 60.0)
        self.assertEqual(gio["render"][1], 20.0)
        self.assertNotIn("qc", gio)
        quy_trinh._mark("a1", WorkflowOptions(langs=["vi"]), "success", ("voice", "render"), timing_by=gio)
        st = lib.get_item("a1")["stages"]
        self.assertEqual((st["voice"]["seconds"], st["render"]["seconds"]), (60.0, 20.0))
        self.assertEqual(st["voice"]["started"], gio["voice"][0])

    def test_work_seconds_leave_out_the_waiting_and_overlap_is_counted_against_other_stages(self):
        # Hình dạng của lần chạy thật: dò chữ ở góc (thuộc công đoạn chỉnh sửa) chạy sớm lúc đọc giọng, ffmpeg chỉnh sửa chỉ chạy SAU khi dựng xong,
        # nên khoảng thời gian của công đoạn chỉnh sửa trùm cả đọc giọng và dựng. Ở đây "translate" đóng vai công đoạn có hai đoạn cách xa nhau.
        khoang = {"translate": [(0.0, 150.0), (500.0, 600.0)],
                  "voice": [(100.0, 300.0)],
                  "render": [(300.0, 500.0)]}
        lam = quy_trinh_chuan.giay_lam_va_chong(khoang)
        self.assertEqual(lam["translate"], (250.0, 50.0))          # 150 + 100 làm việc; 0..150 trùng 100..150 của voice
        self.assertEqual(lam["voice"], (200.0, 50.0))
        self.assertEqual(lam["render"], (200.0, 0.0))              # chỉ chạm nhau ở mốc 300 và 500, không chồng
        self.assertEqual(quy_trinh_chuan.giay_lam_va_chong({"a": [], "b": [(5.0, 5.0)]}), {})       # không có khoảng nào thì bỏ
        # Hai bước con của CÙNG một công đoạn chồng nhau (hai ngôn ngữ song song) chỉ tính một lần và không tự coi là chồng với chính nó
        self.assertEqual(quy_trinh_chuan.giay_lam_va_chong({"voice": [(0.0, 60.0), (10.0, 40.0)]})["voice"], (60.0, 0.0))

    def test_mark_stores_work_beside_the_span_and_the_total_still_uses_the_span(self):
        from backend.tang.services import san_sang
        raw = {"translate": [{"started": 1000.0, "seconds": 150.0}, {"started": 1500.0, "seconds": 100.0}],
               "voice": [{"started": 1100.0, "seconds": 200.0}],
               "render": [{"started": 1300.0, "seconds": 200.0}]}
        gio, lam = quy_trinh._thoi_gian_theo_cong_doan(raw), quy_trinh._giay_lam_theo_cong_doan(raw)
        self.assertEqual(gio["translate"][1], 600.0)               # khoảng thời gian: từ đầu bước con đầu tới cuối bước con cuối
        self.assertEqual(lam["translate"], (250.0, 50.0))
        quy_trinh._mark("a1", WorkflowOptions(langs=["vi"]), "success", ("translate", "voice", "render"), timing_by=gio, work_by=lam)
        ds = self._ds(None)
        self.assertEqual((ds["translate"]["seconds"], ds["translate"]["work"], ds["translate"]["overlap"]), (600.0, 250.0, 50.0))
        self.assertEqual((ds["voice"]["work"], ds["voice"]["overlap"]), (200.0, 50.0))
        self.assertEqual((ds["render"]["work"], ds["render"]["overlap"]), (200.0, None))      # không chồng thì không lưu `overlap`
        # Tổng thời gian thật vẫn là hợp các KHOẢNG (1000 → 1600), không phải cộng `work` (650) và không bị rút xuống chỉ còn phần làm việc
        self.assertEqual(san_sang._tong_giay([ds[k] for k in ("translate", "voice", "render")]), 600.0)

    def test_old_record_work_is_the_sub_step_total_capped_by_the_span(self):
        # Bản ghi đã lưu trước khi có `work` (như video đã chạy xong): thẻ chỉnh sửa có khoảng 94 phút nhưng bước con chỉ cộng lại 31 phút
        quy_trinh_chuan.record("a1", {"voice": quy_trinh_chuan.make_record(
            "success", "x", seconds=5668.8, started="2026-11-12T13:21:07",
            steps=[{"name": "Dò chữ ở các góc", "seconds": 482.3}, {"name": "ffmpeg", "seconds": 1392.2}])})
        d = self._ds(None)["voice"]
        self.assertEqual((d["seconds"], d["work"], d["overlap"]), (5668.8, 1874.5, None))
        # Các ngôn ngữ chạy song song cộng lại có thể vượt khoảng của công đoạn: lấy khoảng, không để thời gian làm việc dài hơn thời gian đã trôi qua
        quy_trinh_chuan.record("a1", {"render": quy_trinh_chuan.make_record(
            "success", "x", seconds=60.0, started="2026-11-12T13:21:07", steps=[{"name": "a", "seconds": 50.0}, {"name": "b", "seconds": 50.0}])})
        self.assertEqual(self._ds(None)["render"]["work"], 60.0)
        # Không có bước con nào thì `work` = khoảng thời gian như trước
        quy_trinh_chuan.record("a1", {"qc": quy_trinh_chuan.make_record("success", "x", seconds=7.0, started="2026-11-12T13:21:07")})
        self.assertEqual(self._ds(None)["qc"]["work"], 7.0)
        self.assertIsNone(self._ds(None)["product"]["work"])


class GiaiDoanNhoTest(unittest.TestCase):
    """Giai đoạn nhỏ (cấp 3) của bước con: `long_tieng._ghi_buoc` ghi, `quy_trinh_chuan.gon_buoc` rút gọn."""

    def _ghi(self, job, gio, *a, **kw):
        with mock.patch.object(long_tieng.time, "time", return_value=gio):
            long_tieng._ghi_buoc(job, *a, **kw)

    def test_phase_changes_only_when_the_work_changes_and_timing_accumulates(self):
        job = {}
        self._ghi(job, 100.0, "lang:vi", "Dịch và đọc: Tiếng Việt", status="running", detail="Tiếng Việt: đang dịch nháp 12/334 dòng")
        self._ghi(job, 110.0, "lang:vi", detail="Tiếng Việt: đang dịch nháp 200/334 dòng")        # cùng việc, chỉ khác số đếm: không thêm dòng
        self._ghi(job, 130.0, "lang:vi", detail="Tiếng Việt: đang đọc bằng giọng Trúc Ly")
        self._ghi(job, 190.0, "lang:vi", detail="Tiếng Việt: đang dịch nháp 300/334 dòng")        # quay lại việc cũ: mở lại, cộng dồn thời gian
        self._ghi(job, 200.0, "lang:vi", status="done", detail="")
        gd = job["steps"][0]["phases"]
        self.assertEqual([p["text"] for p in gd], ["đang dịch nháp 300/334 dòng", "đang đọc bằng giọng Trúc Ly"])   # tên ngôn ngữ ở đầu chữ được bỏ
        self.assertEqual([p["seconds"] for p in gd], [40.0, 60.0])                                                # 30 + 10 và 60
        self.assertEqual({p["status"] for p in gd}, {"done"})

    def test_terminal_detail_is_a_summary_not_a_phase_and_error_closes_the_phase(self):
        job = {}
        self._ghi(job, 10.0, "transcript", "Lời gốc", status="running")
        self._ghi(job, 20.0, "transcript", status="done", detail="334 dòng, ngôn ngữ zh")
        self.assertNotIn("phases", job["steps"][0])
        self._ghi(job, 30.0, "render", "Dựng", status="running", detail="Đang vẽ phụ đề...")
        self._ghi(job, 45.0, "render", status="error", detail="ffmpeg lỗi")
        self.assertEqual([(p["text"], p["status"], p["seconds"]) for p in job["steps"][1]["phases"]], [("Đang vẽ phụ đề...", "error", 15.0)])

    def test_gon_buoc_keeps_phases_and_live_mode_adds_elapsed_and_percent(self):
        raw = [{"name": "Dịch và đọc: Tiếng Việt", "status": "running", "percent": 41.6, "started": 100.0, "detail": "x",
                "phases": [{"text": "đang dịch", "status": "done", "seconds": 30.0}, {"text": "đang đọc", "status": "running", "seconds": 5.0, "started": 140.0}]}]
        luu = quy_trinh_chuan.gon_buoc(raw)
        self.assertNotIn("percent", luu[0])
        self.assertEqual(luu[0]["phases"][1]["status"], "done")                       # ghi bền: giai đoạn còn chạy dở coi như xong (bước không lỗi)
        live = quy_trinh_chuan.gon_buoc(raw, truc_tiep=True, bay_gio=160.0)
        self.assertEqual((live[0]["status"], live[0]["percent"], live[0]["seconds"]), ("running", 42, 60.0))
        self.assertEqual([(p["status"], p["seconds"]) for p in live[0]["phases"]], [("done", 30.0), ("running", 25.0)])   # 5 + (160 - 140)
        loi = quy_trinh_chuan.gon_buoc([{**raw[0], "status": "error"}])
        self.assertEqual(loi[0]["phases"][1]["status"], "error")

    def test_language_step_is_split_into_translate_and_voice_steps(self):
        b = {"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "done", "percent": 100, "seconds": 90.0, "started": 1000.0, "detail": "",
             "phases": [{"text": "đang dịch bằng DeepSeek", "status": "done", "seconds": 30.0, "t0": 1000.0, "t1": 1030.0},
                        {"text": "đang rà lại", "status": "done", "seconds": 10.0, "t0": 1030.0, "t1": 1040.0},
                        {"text": "đang đọc bằng giọng Trúc Ly", "status": "done", "seconds": 45.0, "t0": 1040.0, "t1": 1085.0},
                        {"text": "đang ghép vào mốc thời gian", "status": "done", "seconds": 5.0, "t0": 1085.0, "t1": 1090.0}]}
        chia = quy_trinh._buoc_theo_cong_doan([b])
        self.assertEqual(sorted(chia), ["translate", "voice"])
        self.assertEqual(chia["translate"][0]["name"], "Dịch: Tiếng Việt")
        self.assertEqual([p["text"] for p in chia["translate"][0]["phases"]], ["đang dịch bằng DeepSeek", "đang rà lại"])
        self.assertEqual(chia["voice"][0]["name"], "Đọc giọng: Tiếng Việt")
        gio = quy_trinh._thoi_gian_theo_cong_doan(chia)
        self.assertEqual((gio["translate"][1], gio["voice"][1]), (40.0, 50.0))        # công đoạn Dịch cũng có thời gian riêng
        # không có giai đoạn (bản ghi cũ, hoặc ngôn ngữ chưa bắt đầu): giữ nguyên là MỘT bước của công đoạn voice
        cu = quy_trinh._buoc_theo_cong_doan([{"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "pending"}])
        self.assertEqual(list(cu), ["voice"])
        # ĐÃ XONG mà không có giai đoạn (tác vụ chạy tiếp sau khi bị cắt ngang, 27/11/2026): Dịch cũng xong, không có thời gian
        xong = quy_trinh._buoc_theo_cong_doan([{"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "done", "started": 1000.0, "seconds": 30.0}])
        self.assertEqual([(b["name"], b["status"]) for b in xong["translate"]], [("Dịch: Tiếng Việt", "done")])
        self.assertEqual(xong["voice"][0]["name"], "Dịch và đọc: Tiếng Việt")
        self.assertNotIn("translate", quy_trinh._thoi_gian_theo_cong_doan(xong), "không đoán thời gian của Dịch")


class TienDoTrucTiepTest(LibraryCase):
    """Trang Kết quả video của video ĐANG chạy: trạng thái, thời gian, phần trăm và giai đoạn nhỏ lấy từ tác vụ đang chạy."""

    def _chay(self, steps, stage="Tiếng Việt: đang đọc bằng giọng Trúc Ly", job_id="J1"):
        from backend.tang.services import san_sang
        lib.set_flow("a1", "running", job_id=job_id, langs=["vi"], by="Quy trình thử")
        job = {"id": job_id, "status": "running", "stage": stage, "percent": 50, "steps": steps}
        with mock.patch.dict(quy_trinh._cac_tac_vu, {job_id: job}), mock.patch.object(san_sang.time, "time", return_value=1200.0):
            return {b["key"]: b for b in san_sang.danh_gia_nguon(self.item())["buoc"]}

    def test_running_video_shows_live_states_percent_and_three_levels(self):
        buoc = self._chay([
            {"key": "transcript", "name": "Lời gốc", "status": "done", "started": 1000.0, "seconds": 5.0, "detail": "Dùng lời gốc có sẵn (10 dòng)", "percent": 100},
            {"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "running", "percent": 42, "started": 1010.0, "detail": "", "seconds": None,
             "phases": [{"text": "đang dịch nháp", "status": "done", "seconds": 40.0, "t0": 1010.0, "t1": 1050.0, "started": None},
                        {"text": "đang đọc bằng giọng Trúc Ly", "status": "running", "seconds": 0.0, "t0": 1050.0, "t1": None, "started": 1050.0}]}])
        self.assertEqual((buoc["transcript"]["state"], buoc["translate"]["state"], buoc["voice"]["state"], buoc["render"]["state"]),
                         ("done", "done", "running", "pending"))
        voice = buoc["voice"]
        self.assertEqual(voice["phan_tram"], 42)
        self.assertEqual(voice["seconds"], 150.0)                                                   # 1200 - 1050: đã chạy
        self.assertEqual(voice["tien_do"], "Tiếng Việt: đang đọc bằng giọng Trúc Ly")
        self.assertEqual(voice["steps"][0]["name"], "Đọc giọng: Tiếng Việt")
        self.assertEqual([(p["text"], p["status"], p["seconds"]) for p in voice["steps"][0]["phases"]], [("đang đọc bằng giọng Trúc Ly", "running", 150.0)])
        self.assertEqual(buoc["translate"]["steps"][0]["phases"][0]["text"], "đang dịch nháp")   # cấp 1 bước → cấp 2 bước con → cấp 3 giai đoạn
        self.assertEqual(buoc["translate"]["seconds"], 40.0)

    def test_old_stale_or_failed_records_show_as_waiting_during_a_run(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {"render": quy_trinh_chuan.make_record("failed", sigs["render"], error="lỗi cũ")})
        buoc = self._chay([{"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "pending"}])
        self.assertNotEqual(buoc["render"]["state"], "failed")
        self.assertIsNone(buoc["render"]["error"])

    def test_no_job_yet_marks_the_first_unfinished_step_as_running_with_the_run_text(self):
        from backend.tang.services import san_sang
        lib.set_flow("a1", "running", langs=["vi"], by="Quy trình thử")             # chưa có tác vụ lồng tiếng: đang nhận dạng giọng và dịch tên
        run = {"items": [{"id": "a1", "status": "preparing", "stage": "Đang nhận dạng giọng nói và dịch tên..."}]}
        with mock.patch.dict(quy_trinh._runs, {"wf1": run}, clear=False), \
                mock.patch.object(san_sang, "_tuy_chon", return_value=(_opts(), "Quy trình thử")):   # lần chạy của một quy trình đã biết: bước không dùng thì là OFF
            buoc = {b["key"]: b for b in san_sang.danh_gia_nguon(self.item())["buoc"]}
        self.assertEqual(buoc["transcript"]["state"], "running")
        self.assertEqual(buoc["transcript"]["tien_do"], "Đang nhận dạng giọng nói và dịch tên...")

    def test_finished_video_is_not_touched_by_the_live_overlay(self):
        from backend.tang.services import san_sang
        lib.set_flow("a1", "done", langs=["vi"], by="Quy trình thử")
        self.assertIsNone(quy_trinh.tien_do_truc_tiep(self.item()))
        self.assertNotIn("tien_do", {b["key"]: b for b in san_sang.danh_gia_nguon(self.item())["buoc"]}["transcript"])

    def test_live_work_seconds_leave_out_the_waiting_and_report_overlap(self):
        # "Bây giờ" = 1200. Dò góc xong lúc 1100 (chạy sớm), đọc giọng chạy từ 1050, ffmpeg chỉnh sửa mới bắt đầu lúc 1150: khoảng của công đoạn chỉnh sửa là
        # 1000 → 1200 (200 giây) nhưng làm việc thật 100 + 50 = 150 giây; phần trùng với đọc giọng: 1050..1100 và 1150..1200.
        buoc = self._chay([
            {"key": "scan-corners", "name": "Dò chữ ở các góc", "status": "done", "started": 1000.0, "seconds": 100.0},
            {"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "running", "percent": 10, "started": 1050.0, "seconds": None, "detail": "",
             "phases": [{"text": "đang đọc bằng giọng Trúc Ly", "status": "running", "seconds": 0.0, "t0": 1050.0, "t1": None, "started": 1050.0}]},
            {"key": "edit", "name": "Chỉnh sửa tự động", "status": "running", "started": 1150.0, "seconds": None}])
        edit, voice = buoc["edit"], buoc["voice"]
        self.assertEqual((edit["seconds"], edit["work"], edit["overlap"]), (200.0, 150.0, 100.0))
        self.assertEqual((voice["work"], voice["overlap"]), (150.0, 100.0))


class LayLoiGocTest(LibraryCase):
    """Công đoạn "Lời gốc": mỗi nguồn đã thử là một bước con (cấp 2), chữ tiến độ bên trong nguồn là giai đoạn nhỏ (cấp 3), có thời gian thật."""

    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(quy_trinh.nguon_loi_goc, "ocr_ai_bat", lambda: True),      # OCR bằng AI mặc định TẮT từ 13/11/2026; các test này kiểm đường OCR
                  mock.patch.object(quy_trinh.nguon_loi_goc, "grok_nghe_bat", lambda: False),    # và không để Grok nghe thật chen vào
                  mock.patch.object(quy_trinh.nguon_loi_goc, "qwen_nghe_bat", lambda: False)):   # (Qwen có công tắc riêng từ 14/11/2026, trước đó đi cùng công tắc Grok)
            p.start()
            self.addCleanup(p.stop)

    def _gather(self, ghi, **kw):
        return quy_trinh.gather_cues(self.item(), None, ghi=ghi, **kw)

    def _buoc(self, ghi) -> dict:
        return {b["key"]: b for b in ghi["steps"]}

    def test_saved_then_youtube_subtitles_are_recorded_with_skip_reasons(self):
        item = {**self.item(), "platform": "YouTube", "url": "https://www.youtube.com/watch?v=abc"}
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh, "lay_phu_de_youtube", return_value={"source": {"cues": [[0, 1, "a"], [1, 1, "b"]], "lang": "en"}}):
            cues, lang, by = quy_trinh.gather_cues(item, None, ghi=ghi)
        self.assertEqual((by, lang, len(cues)), ("subtitles", "en", 2))
        b = self._buoc(ghi)
        self.assertEqual([(k, v["status"]) for k, v in b.items()], [("src:saved", "skip"), ("src:subtitles", "done")])
        self.assertEqual(b["src:saved"]["detail"], "Chưa có bản đã lưu")
        self.assertIn("2 dòng", b["src:subtitles"]["detail"])
        self.assertIsNotNone(b["src:subtitles"]["seconds"])                                   # có thời gian thật

    def test_saved_cues_are_used_and_recorded(self):
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        ghi = {"steps": []}
        cues, lang, by = self._gather(ghi)
        self.assertEqual((by, lang), ("saved", "zh"))
        self.assertEqual([(k, v["status"]) for k, v in self._buoc(ghi).items()], [("src:saved", "done")])

    def test_ocr_progress_text_becomes_phases_of_the_ocr_step(self):
        def doc_chu(item, hard, run, job, theo_doi):
            theo_doi("stage", "Đang dò vị trí phụ đề trên hình...")
            theo_doi("percent", 10.0)
            theo_doi("stage", "Đang đọc chữ trên hình bằng DeepSeek (lần 1/3)...")
            theo_doi("stage", "Đang đọc chữ trên hình bằng DeepSeek (lần 2/3)...")       # cùng việc, chỉ khác số đếm: một giai đoạn
            theo_doi("percent", 60.0)
            return "zh", [[0.0, 1.0, "你好"]]
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh.chat_web, "enabled", return_value=True), mock.patch.object(quy_trinh, "_read_hard_subs", side_effect=doc_chu), \
                mock.patch.object(quy_trinh, "_stt_ready", return_value=True):
            cues, lang, by = self._gather(ghi, hard={"pos": "auto", "lang": "zh"})
        self.assertEqual(by, "ocr")
        ocr = self._buoc(ghi)["src:ocr"]
        self.assertEqual((ocr["status"], ocr["percent"]), ("done", 100))                    # xong thì phần trăm về 100
        self.assertEqual([p["text"] for p in ocr["phases"]], ["Đang dò vị trí phụ đề trên hình...", "Đang đọc chữ trên hình bằng DeepSeek (lần 2/3)..."])
        self.assertTrue(all(p["status"] == "done" for p in ocr["phases"]))
        b = quy_trinh._buoc_theo_cong_doan(ghi["steps"])
        self.assertEqual(list(b), ["transcript"])                                              # mọi nguồn thuộc công đoạn "Lời gốc"
        self.assertEqual([x["key"] for x in b["transcript"]], ["src:saved", "src:ocr"])

    def test_ocr_failure_falls_through_to_listening_and_every_attempt_is_recorded(self):
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh.chat_web, "enabled", return_value=True), mock.patch.object(quy_trinh, "_read_hard_subs", side_effect=RuntimeError("DeepSeek bận")), \
                mock.patch.object(quy_trinh, "_stt_ready", return_value=True), mock.patch.object(quy_trinh, "_audio_path_of", return_value="x"), \
                mock.patch.object(quy_trinh, "_transcribe_item", return_value=("zh", [[0.0, 1.0, "你好"]])):
            cues, lang, by = self._gather(ghi, hard={"pos": "auto", "lang": "zh"})
        self.assertEqual(by, "asr")
        b = self._buoc(ghi)
        self.assertEqual([(k, v["status"]) for k, v in b.items()], [("src:saved", "skip"), ("src:ocr", "error"), ("src:meta", "skip"), ("src:asr", "done")])   # Meta AI chưa đăng nhập: ghi lý do bỏ qua
        self.assertIn("DeepSeek bận", b["src:ocr"]["detail"])

    def test_listening_error_is_recorded_and_still_raised(self):
        ghi = {"steps": []}
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=True), mock.patch.object(quy_trinh, "_audio_path_of", return_value="x"), \
                mock.patch.object(quy_trinh, "_transcribe_item", side_effect=RuntimeError("không có lời nói")):
            with self.assertRaises(RuntimeError):
                self._gather(ghi)
        self.assertEqual(self._buoc(ghi)["src:asr"]["status"], "error")

    def test_gather_without_a_recorder_behaves_as_before(self):
        with mock.patch.object(quy_trinh, "_stt_ready", return_value=False), mock.patch.object(quy_trinh.meta_web, "status", return_value={"logged_in_at": None}):
            self.assertEqual(quy_trinh.gather_cues(self.item(), None), (None, None, None))

    def test_temporary_job_forwards_only_stage_and_percent(self):
        got = []
        job = quy_trinh._JobTheoDoi({"cancel": False, "stage": None}, ghi=lambda k, v: got.append((k, v)))
        job["stage"] = "a"
        job["percent"] = 5.0
        job["cancel"] = True
        job.update(stage="b")                                                                  # update không qua __setitem__: chỉ dict thường, không báo
        self.assertEqual(got, [("stage", "a"), ("percent", 5.0)])
        self.assertTrue(job["cancel"])

    def test_merging_drops_the_tasks_own_reuse_line_only_when_sources_were_recorded(self):
        truoc = [{"key": "src:saved", "name": "Lời gốc đã lưu", "status": "done"}]
        job = [{"key": "transcript", "name": "Lời gốc", "status": "done", "detail": "Dùng lời gốc có sẵn (10 dòng)"}, {"key": "render", "name": "Dựng", "status": "done"}]
        self.assertEqual([b["key"] for b in quy_trinh._gop_buoc_truoc(truoc, job)], ["src:saved", "render"])
        self.assertEqual([b["key"] for b in quy_trinh._gop_buoc_truoc(None, job)], ["transcript", "render"])      # không có nguồn nào: giữ dòng của tác vụ

    def test_live_progress_puts_sources_before_the_tasks_own_steps(self):
        lib.set_flow("a1", "running", job_id="J2", langs=["vi"], by="Quy trình thử")
        pre = [{"key": "src:ocr", "name": "Đọc chữ in trên hình", "status": "done", "started": 100.0, "seconds": 50.0, "phases": []}]
        run = {"items": [{"id": "a1", "status": "running", "steps": pre, "steps_truoc": pre}]}
        job = {"id": "J2", "status": "running", "stage": "x", "percent": 10,
               "steps": [{"key": "transcript", "name": "Lời gốc", "status": "done", "detail": "Dùng lời gốc có sẵn (3 dòng)"},
                         {"key": "lang:vi", "name": "Dịch và đọc: Tiếng Việt", "status": "pending"}]}
        with mock.patch.dict(quy_trinh._runs, {"wf1": run}, clear=False), mock.patch.dict(quy_trinh._cac_tac_vu, {"J2": job}):
            live = quy_trinh.tien_do_truc_tiep(self.item())
        self.assertEqual([b["key"] for b in live["steps"]["transcript"]], ["src:ocr"])
        self.assertIn("voice", live["steps"])


class BanDichDoTest(LibraryCase):
    """Bản dịch dở lưu cạnh video (làm đến đâu lưu đến đó): đúng khoá mới dùng, không bao giờ được coi là bản dịch xong, dịch xong thì tự dọn."""

    def test_roundtrip_and_only_the_same_content_key_matches(self):
        self.assertTrue(lib.save_partial_translation("a1", "vi", "k1", ["a", "b"], {"glossary_done": True, "chunks": {}}))
        got = lib.get_partial_translation("a1", "vi", "k1", 5)
        self.assertEqual(got, {"drafts": ["a", "b"], "polish": {"glossary_done": True, "chunks": {}}})
        self.assertIsNone(lib.get_partial_translation("a1", "vi", "khac", 5))                  # đổi lời gốc/cách dịch thì không dùng bản dở cũ
        self.assertIsNone(lib.get_partial_translation("a1", "en", "k1", 5))                    # ngôn ngữ khác
        self.assertIsNone(lib.get_partial_translation("a1", "vi", "k1", 1))                    # dài hơn số dòng hiện có: không khớp
        self.assertIsNone(lib.get_translation("a1", "vi", "k1", 2))                            # bản dở KHÔNG phải bản dịch xong

    def test_finishing_the_translation_removes_its_partial_but_keeps_other_languages(self):
        lib.save_partial_translation("a1", "vi", "k1", ["a"], None)
        lib.save_partial_translation("a1", "en", "k2", ["x"], None)
        self.assertTrue(lib.save_translation("a1", "vi", "k1", ["a", "b"]))
        self.assertEqual(lib.get_translation("a1", "vi", "k1", 2), ["a", "b"])
        self.assertIsNone(lib.get_partial_translation("a1", "vi", "k1", 5))
        self.assertEqual(lib.get_partial_translation("a1", "en", "k2", 5)["drafts"], ["x"])
        # lưu bản dở không làm mất bản dịch đã xong của ngôn ngữ khác
        lib.save_partial_translation("a1", "fr", "k3", ["y"], None)
        self.assertEqual(lib.get_translation("a1", "vi", "k1", 2), ["a", "b"])

    def test_clearing_translations_also_drops_partials(self):
        lib.save_partial_translation("a1", "vi", "k1", ["a"], None)
        lib.clear_translations("a1")                                                           # "Làm lại từ bước này" của Dịch
        self.assertIsNone(lib.get_partial_translation("a1", "vi", "k1", 5))

    def test_corrupt_file_is_ignored(self):
        lib.save_partial_translation("a1", "vi", "k1", ["a"], None)
        (self.root / "Bilibili/K/v.tr.json").write_text("{khong phai json", encoding="utf-8")
        self.assertIsNone(lib.get_partial_translation("a1", "vi", "k1", 5))
        self.assertIsNone(lib.get_translation("a1", "vi", "k1", 1))


class DiemLuuChungTest(LibraryCase):
    """Chỗ lưu chung của Kho cho việc dài gọi AI nhiều lần (`get/save/clear_checkpoint`): đúng khoá mới dùng, nằm trong thư mục `.voice` nên tự dọn theo."""

    def test_roundtrip_and_only_the_same_key_matches(self):
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "k1"), {})
        self.assertTrue(lib.save_checkpoint("a1", "ocr", "k1", {"u1": ["a", "b"]}))
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "k1"), {"u1": ["a", "b"]})
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "khac"), {})                         # đổi đầu vào: không dùng nhầm bản cũ
        self.assertEqual(lib.get_checkpoint("a1", "hieu_dinh", "k1"), {})                     # việc khác
        lib.save_checkpoint("a1", "ocr", "k2", {"u2": ["x"]})                                  # khoá mới thay hẳn bản cũ
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "k1"), {})

    def test_bad_names_are_refused_and_clear_removes_only_that_job(self):
        self.assertFalse(lib.save_checkpoint("a1", "../x", "k", {"u": 1}))
        self.assertFalse(lib.save_checkpoint("a1", "", "k", {"u": 1}))
        self.assertEqual(lib.get_checkpoint("a1", "../x", "k"), {})
        lib.save_checkpoint("a1", "ocr", "k", {"u": 1})
        lib.save_checkpoint("a1", "dich_vi", "k", {"u": 2})
        lib.clear_checkpoint("a1", "ocr")
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "k"), {})
        self.assertEqual(lib.get_checkpoint("a1", "dich_vi", "k"), {"u": 2})

    def test_it_goes_away_with_the_voice_folder_and_a_broken_file_is_ignored(self):
        lib.save_checkpoint("a1", "ocr", "k", {"u": 1})
        (self.root / "Bilibili/K/v.voice/ck/ocr.json").write_text("{hong", encoding="utf-8")
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "k"), {})
        lib.save_checkpoint("a1", "ocr", "k", {"u": 1})
        lib.clear_voice("a1")                                                                   # "Làm lại từ bước Lồng tiếng" hoặc xoá/dọn video
        self.assertEqual(lib.get_checkpoint("a1", "ocr", "k"), {})

    def test_item_without_a_file_cannot_hold_a_checkpoint(self):
        self.assertFalse(lib.save_checkpoint("khong-co", "ocr", "k", {"u": 1}))
        self.assertEqual(lib.get_checkpoint("khong-co", "ocr", "k"), {})


class InvalidateTest(LibraryCase):
    def test_drops_stage_and_descendants_and_their_saved_results(self):
        o = _opts()
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {k: quy_trinh_chuan.make_record("success", sigs[k]) for k in sigs})
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        dropped = quy_trinh_chuan.invalidate("a1", "voice")
        self.assertEqual(dropped, ["voice", "render", "edit", "qc", "product", "shorts", "fbngan", "publish"])      # ảnh bìa mới không phụ thuộc giọng đọc
        st = self.state(o)
        self.assertEqual((st["transcript"], st["translate"], st["voice"], st["render"]), ("done", "done", "pending", "pending"))
        self.assertIsNotNone(lib.get_cues("a1"))                 # công đoạn trước giữ kết quả
        self.assertIsNotNone(lib.get_translation("a1", "vi", "k", 1))

    def test_invalidating_transcript_also_clears_cues_and_translations(self):
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        quy_trinh_chuan.invalidate("a1", "transcript")
        self.assertIsNone(lib.get_cues("a1"))
        self.assertIsNone(lib.get_translation("a1", "vi", "k", 1))

    def test_invalidating_translate_clears_translations_but_keeps_cues(self):
        lib.save_cues("a1", "zh", [[0.0, 1.0, "你好"]])
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        quy_trinh_chuan.invalidate("a1", "translate")
        self.assertIsNotNone(lib.get_cues("a1"))
        self.assertIsNone(lib.get_translation("a1", "vi", "k", 1))


class TranslationCacheTest(LibraryCase):
    def test_roundtrip_per_language_and_file_beside_video(self):
        self.assertTrue(lib.save_translation("a1", "vi", "k1", ["a", "b"]))
        self.assertTrue(lib.save_translation("a1", "en", "k2", ["c", "d"]))
        self.assertTrue((self.root / "Bilibili/K/v.tr.json").is_file())
        self.assertEqual(lib.get_translation("a1", "vi", "k1", 2), ["a", "b"])
        self.assertEqual(lib.get_translation("a1", "en", "k2", 2), ["c", "d"])

    def test_key_or_length_mismatch_is_a_miss(self):
        lib.save_translation("a1", "vi", "k1", ["a", "b"])
        self.assertIsNone(lib.get_translation("a1", "vi", "k-khac", 2))
        self.assertIsNone(lib.get_translation("a1", "vi", "k1", 3))
        self.assertIsNone(lib.get_translation("a1", "fr", "k1", 2))

    def test_delete_item_removes_the_file(self):
        lib.save_translation("a1", "vi", "k1", ["a"])
        self.assertTrue(lib.delete_item("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.tr.json").exists())

    def test_key_changes_with_text_language_and_style(self):
        base = long_tieng._translation_key(["a", "b"], "vi", None, None)
        self.assertEqual(base, long_tieng._translation_key(["a", "b"], "vi", None, "  "))
        for other in (long_tieng._translation_key(["a", "c"], "vi", None, None), long_tieng._translation_key(["a", "b"], "en", None, None),
                      long_tieng._translation_key(["a", "b"], "vi", "movie", None), long_tieng._translation_key(["a", "b"], "vi", None, "ngắn gọn")):
            self.assertNotEqual(base, other)


class VoiceCacheTest(LibraryCase):
    def _files(self, with_m4a=True):
        d = Path(self._tmp.name)
        (d / "x.mp3").write_bytes(b"mp3")
        if with_m4a:
            (d / "x.m4a").write_bytes(b"m4a")
        return d / "x.mp3", (d / "x.m4a" if with_m4a else None)

    def test_roundtrip_next_to_the_video(self):
        mp3, m4a = self._files()
        self.assertIsNone(lib.get_voice("a1", "vi", "k"))
        self.assertTrue(lib.save_voice("a1", "vi", "k", mp3, m4a))
        self.assertTrue((self.root / "Bilibili/K/v.voice/vi.mp3").is_file())
        got = lib.get_voice("a1", "vi", "k", need_m4a=True)
        self.assertEqual((got["mp3"].read_bytes(), got["m4a"].read_bytes()), (b"mp3", b"m4a"))

    def test_voice_timings_are_kept_with_the_voice_for_subtitles(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k", mp3, m4a, moc=[[0.0, 1.2], None, [2.5, 3.0]])
        self.assertEqual(lib.get_voice("a1", "vi", "k")["moc"], [[0.0, 1.2], None, [2.5, 3.0]])
        lib.save_voice("a1", "vi", "k", mp3, m4a)                         # bản lưu không có mốc (kiểu cũ): phụ đề giữ mốc lời gốc
        self.assertIsNone(lib.get_voice("a1", "vi", "k")["moc"])

    def test_wrong_key_or_missing_m4a_is_a_miss(self):
        mp3, _ = self._files(with_m4a=False)
        lib.save_voice("a1", "vi", "k", mp3, None)
        self.assertIsNone(lib.get_voice("a1", "vi", "k-khac"))
        self.assertIsNotNone(lib.get_voice("a1", "vi", "k", need_m4a=False))
        self.assertIsNone(lib.get_voice("a1", "vi", "k", need_m4a=True))
        self.assertIsNone(lib.get_voice("a1", "en", "k"))

    def test_bad_language_code_is_rejected(self):
        mp3, m4a = self._files()
        self.assertFalse(lib.save_voice("a1", "../x", "k", mp3, m4a))
        self.assertIsNone(lib.get_voice("a1", "../x", "k"))

    def test_resave_without_m4a_drops_the_old_m4a(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k1", mp3, m4a)
        lib.save_voice("a1", "vi", "k2", mp3, None)
        self.assertFalse((self.root / "Bilibili/K/v.voice/vi.m4a").exists())

    def test_clear_delete_and_invalidate_remove_the_directory(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        self.assertTrue(lib.clear_voice("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.voice").exists())
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        quy_trinh_chuan.invalidate("a1", "voice")
        self.assertFalse((self.root / "Bilibili/K/v.voice").exists())
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        self.assertTrue(lib.delete_item("a1"))
        self.assertFalse((self.root / "Bilibili/K/v.voice").exists())

    def test_line_cache_roundtrip_and_removed_with_the_voice(self):
        key = "a" * 40
        f = Path(self._tmp.name) / "d.flac"
        f.write_bytes(b"flac")
        self.assertIsNone(lib.get_line("a1", key))
        self.assertTrue(lib.save_line("a1", key, f))
        got = lib.get_line("a1", key)
        self.assertEqual((got.name, got.read_bytes()), (key + ".flac", b"flac"))
        self.assertTrue(lib.clear_voice("a1"))
        self.assertIsNone(lib.get_line("a1", key))

    def test_line_cache_rejects_bad_key_extension_and_unknown_item(self):
        f = Path(self._tmp.name) / "d.flac"
        f.write_bytes(b"flac")
        w = Path(self._tmp.name) / "d.wav"
        w.write_bytes(b"wav")
        self.assertFalse(lib.save_line("a1", "../x", f))
        self.assertFalse(lib.save_line("a1", "b" * 40, w))
        self.assertFalse(lib.save_line("khong-co", "b" * 40, f))
        self.assertIsNone(lib.get_line("a1", "../x"))

    def test_invalidating_render_keeps_the_voice(self):
        mp3, m4a = self._files()
        lib.save_voice("a1", "vi", "k", mp3, m4a)
        quy_trinh_chuan.invalidate("a1", "render")
        self.assertIsNotNone(lib.get_voice("a1", "vi", "k", need_m4a=True))

    def test_voice_key_follows_every_input_that_changes_the_sound(self):
        base = long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None)
        self.assertEqual(base, long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None))
        for other in (long_tieng._voice_key(["b"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, True, None),
                      long_tieng._voice_key(["a"], "vi-VN-NamMinhNeural", 0, 6.0, 0.0, True, None),
                      long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 10, 6.0, 0.0, True, None),
                      long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 7.0, 0.0, True, None),
                      long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.2, True, None),
                      long_tieng._voice_key(["a"], "vi-VN-HoaiMyNeural", 0, 6.0, 0.0, False, None)):
            self.assertNotEqual(base, other)


class ManualStageTest(LibraryCase):
    """Công đoạn làm bằng tay (nút "Gửi sang Studio" ở Kho) hiện xanh dù quy trình không có công đoạn đó."""

    def _publish(self, options) -> dict:
        return next(d for d in quy_trinh_chuan.describe(self.item(), options) if d["key"] == "publish")

    def test_without_the_mark_publish_is_off_when_the_workflow_does_not_send(self):
        self.assertEqual(self._publish(_opts())["state"], "off")

    def test_manual_mark_is_green_with_its_own_label_even_if_the_workflow_has_no_studio(self):
        self.assertTrue(quy_trinh_chuan.record_manual("a1", "publish", "Đã gửi Studio (thủ công)"))
        for options in (_opts(), None):
            d = self._publish(options)
            self.assertEqual((d["state"], d["label"], d["manual"]), ("done", "Đã gửi Studio (thủ công)", True))

    def test_manual_mark_stays_done_when_the_steps_before_it_were_never_recorded(self):
        quy_trinh_chuan.record_manual("a1", "publish", "Đã gửi Studio (thủ công)")
        o = _opts(save_product=True, dang=_dang())
        self.assertEqual(self._publish(o)["state"], "done")          # video cũ: qc/edit/cover chưa có bản ghi vẫn không thành "cần làm lại"

    def test_automatic_success_keeps_the_normal_label_and_is_not_manual(self):
        o = _opts(save_product=True, dang=_dang())
        sigs = quy_trinh_chuan.signatures(self.item(), o)
        quy_trinh_chuan.record("a1", {"publish": quy_trinh_chuan.make_record("success", sigs["publish"])})
        d = self._publish(o)
        self.assertEqual((d["label"], d["manual"]), ("Gửi sang Studio", False))

    def test_manual_edit_is_green_and_clearing_it_removes_only_the_manual_mark(self):
        from backend.dung_video.services import bien_tap
        job = {"lib_edit": {"item_id": "a1", "params": {"format": "reels", "fit": "blur", "output": "mp4", "name": "x"}, "save": False}, "name": "x"}
        bien_tap._mark_library_edit(job, Path(self._tmp.name) / "out.mp4")
        self.assertTrue(job.get("marked"), job.get("note"))
        d = next(d for d in quy_trinh_chuan.describe(self.item(), _opts()) if d["key"] == "edit")
        self.assertEqual((d["state"], d["label"], d["manual"]), ("done", "Đã chỉnh sửa (thủ công)", True))     # dù quy trình không bật chỉnh sửa tự động
        self.assertTrue(quy_trinh_chuan.clear_manual("a1", "edit"))
        self.assertEqual(next(d for d in quy_trinh_chuan.describe(self.item(), _opts()) if d["key"] == "edit")["state"], "off")

    def test_clear_manual_leaves_an_automatic_record_alone(self):
        quy_trinh_chuan.record("a1", {"edit": quy_trinh_chuan.make_record("success", "abc")})
        self.assertFalse(quy_trinh_chuan.clear_manual("a1", "edit"))
        self.assertEqual(self.item()["stages"]["edit"]["status"], "success")


    def test_edit_exported_inside_the_workflow_tab_marks_the_source_item(self):
        """Trình chỉnh sửa nhúng ở tab Quy trình chỉnh file lồng tiếng đã tải lên: bản xuất mang `mark_item` (mã mục Kho) để đánh dấu bước."""
        from backend.dung_video.services import bien_tap
        job = {"name": "x.mp4", "mark_item": "a1"}
        bien_tap._mark_library_edit(job, Path(self._tmp.name) / "out.mp4")
        self.assertTrue(job.get("marked"), job.get("note"))
        d = next(d for d in quy_trinh_chuan.describe(self.item(), _opts()) if d["key"] == "edit")
        self.assertEqual((d["state"], d["manual"]), ("done", True))
        self.assertIsNone(lib.get_edit("a1"))                  # không có thông số nguồn Kho để "Sửa lại", nên không đặt dấu `edited`

    def test_unknown_mark_item_does_not_break_the_export(self):
        from backend.dung_video.services import bien_tap
        job = {"name": "x.mp4", "mark_item": "khong-co"}
        bien_tap._mark_library_edit(job, Path(self._tmp.name) / "out.mp4")
        self.assertFalse(job.get("marked"))
        self.assertIn("Chưa đánh dấu", job.get("note", ""))

    def test_public_item_lists_the_manual_marks(self):
        self.assertEqual(lib.public_item(self.item())["marks"], [])
        quy_trinh_chuan.record_manual("a1", "edit", "Đã chỉnh sửa (thủ công)")
        quy_trinh_chuan.record_manual("a1", "publish", "Đã gửi Studio (thủ công)")
        quy_trinh_chuan.record("a1", {"qc": quy_trinh_chuan.make_record("success", "x")})        # bước tự chạy không phải dấu tay
        self.assertEqual(lib.public_item(self.item())["marks"], ["Đã chỉnh sửa (thủ công)", "Đã gửi Studio (thủ công)"])

    def test_failed_manual_record_is_not_treated_as_manual(self):
        quy_trinh_chuan.record("a1", {"publish": {**quy_trinh_chuan.make_record("failed", error="x"), "manual": True}})
        self.assertEqual(self._publish(_opts())["state"], "off")


class MarkJobResultTest(LibraryCase):
    def _result(self, job: dict, **opt) -> dict:
        opts = WorkflowOptions(langs=["vi"], **opt)
        quy_trinh._mark("a1", opts, "success", ("transcript",))     # như _process_item: lời gốc xong trước khi tạo tác vụ
        quy_trinh._mark_job_result("a1", opts, {"id": "j1", **job})
        return {d["key"]: d for d in quy_trinh_chuan.describe(self.item(), opts.model_dump())}

    def test_done_marks_all_applicable_stages(self):
        st = self._result({"status": "done", "result": {}})
        self.assertEqual([st[k]["state"] for k in ("translate", "voice", "render", "qc")], ["done"] * 4)
        self.assertEqual(st["edit"]["state"], "off")

    def test_soft_edit_failure_is_recorded(self):
        st = self._result({"status": "done", "result": {"edit_error": "logo chưa lưu"}}, auto_edit=AutoEdit(trim_start=3))
        self.assertEqual(st["edit"]["state"], "failed")
        self.assertEqual(st["edit"]["error"], "logo chưa lưu")
        self.assertEqual(st["render"]["state"], "done")

    def test_error_in_render_keeps_translate_and_fails_render(self):
        st = self._result({"status": "error", "error": "ffmpeg lỗi", "phase": "render"})
        self.assertEqual((st["translate"]["state"], st["render"]["state"], st["voice"]["state"]), ("done", "failed", "pending"))

    def test_error_in_voice_only_fails_voice(self):
        st = self._result({"status": "error", "error": "TTS lỗi", "phase": "voice"})
        self.assertEqual((st["translate"]["state"], st["voice"]["state"]), ("pending", "failed"))

    def test_cancelled_job_records_nothing(self):
        st = self._result({"status": "error", "error": "Đã huỷ", "phase": "voice"})
        self.assertEqual([st[k]["state"] for k in ("translate", "voice", "render", "qc")], ["pending"] * 4)


class StagesRouteTest(LibraryCase):
    def setUp(self):
        super().setUp()
        self._wf_dir = tempfile.TemporaryDirectory()
        self._wf = mock.patch.object(quy_trinh, "WORKFLOWS_FILE", Path(self._wf_dir.name) / "wf.json")
        self._wf.start()
        self.wf_id = quy_trinh.create("Quy trình A", WorkflowOptions(langs=["vi"]), [], 5, None)["workflows"][0]["id"]

    def tearDown(self):
        self._wf.stop()
        self._wf_dir.cleanup()
        super().tearDown()

    def _get(self, **kw):
        import asyncio
        from backend.kho_video.routes import kho as routes
        return asyncio.run(routes.api_library_stages("a1", **{"workflow": None, **kw}))

    def test_lookup_by_id_and_by_name(self):
        by_id = quy_trinh.lookup(wf_id=self.wf_id)
        by_name = quy_trinh.lookup(name="Quy trình A")
        self.assertEqual(by_id, by_name)
        self.assertEqual(by_id["options"], WorkflowOptions(langs=["vi"]).model_dump())
        self.assertIsNone(quy_trinh.lookup(name="Không có"))
        self.assertIsNone(quy_trinh.lookup(wf_id="khong-co"))

    def test_route_uses_the_workflow_that_processed_the_item(self):
        lib.set_flow("a1", "done", job_id="j1", by="Quy trình A")
        d = self._get()
        self.assertEqual((d["workflow"], d["workflow_name"]), (self.wf_id, "Quy trình A"))
        self.assertIn("transcript", d["next"])
        self.assertEqual({s["key"]: s["state"] for s in d["stages"]}["edit"], "off")

    def test_route_without_any_workflow_reports_only_recorded(self):
        d = self._get()
        self.assertEqual((d["workflow"], d["next"]), (None, None))
        self.assertNotIn("off", {s["state"] for s in d["stages"]})

    def test_route_explicit_workflow_and_unknown_workflow(self):
        from fastapi import HTTPException
        self.assertEqual(self._get(workflow=self.wf_id)["workflow"], self.wf_id)
        with self.assertRaises(HTTPException) as cm:
            self._get(workflow="khong-co")
        self.assertEqual(cm.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
