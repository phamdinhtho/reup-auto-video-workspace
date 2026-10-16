"""Nhật ký lỗi tập trung (services/errorlog.py): gom, sắp xếp, bỏ trùng và khối chẩn đoán."""

import asyncio
from datetime import datetime
import unittest
from unittest import mock

from backend.routes import errors as routes
from backend.services import errorlog
from backend.services import library as lib


def ts(h, m=0, day=15):
    return datetime(2026, 10, day, h, m).timestamp()


def iso(h, m=0, day=15):
    return datetime(2026, 10, day, h, m).strftime("%Y-%m-%dT%H:%M:%S")


def item(i, title="V", flow=None, publish=None, **kw):
    return {"id": i, "title": title, "missing": False, "product": None, "flow": flow, "publish": publish, **kw}


class CollectTest(unittest.TestCase):
    def collect(self, items=(), wf=(), sched=(), crawls=()):
        return errorlog.collect(list(items), list(wf), list(sched), list(crawls))

    def test_video_and_studio_errors_carry_time_reason_and_link(self):
        out = self.collect([item("a", "Phim A", flow={"status": "error", "error": "hết hạn mức", "at": iso(10), "by": "Quy trình A"}),
                            item("b", "Phim B", publish={"status": "error", "error": "Studio tắt", "sent_at": iso(11), "page": "reup"})])
        self.assertEqual([e["kind"] for e in out], ["studio", "video"])          # mới nhất trước
        v = out[1]
        self.assertEqual((v["title"], v["detail"], v["by"], v["href"], v["at"]), ("Phim A", "hết hạn mức", "Quy trình A", "library.html?open=a", ts(10)))
        self.assertEqual(out[0]["by"], "reup")

    def test_missing_items_products_and_non_errors_are_ignored(self):
        bad = {"status": "error", "error": "x", "at": iso(9)}
        out = self.collect([item("a", flow=bad, missing=True), item("b", flow=bad, product="Quy trình A"), item("c", flow={"status": "done"}),
                            item("d", publish={"status": "published"})])
        self.assertEqual(out, [])

    def test_workflow_history_run_and_item_errors(self):
        runs = [{"finished_at": ts(8), "error": "ffmpeg thiếu", "items": []},
                {"finished_at": ts(9), "error": None, "items": [{"title": "Clip 1", "status": "error", "error": "TTS lỗi"}, {"title": "Clip 2", "status": "done"}]}]
        out = self.collect(wf=[("Quy trình A", runs)])
        self.assertEqual([(e["title"], e["detail"], e["by"]) for e in out], [("Clip 1", "TTS lỗi", "Quy trình A"), ("Quy trình Quy trình A dừng vì lỗi", "ffmpeg thiếu", "Quy trình A")])

    def test_schedule_history_and_crawl_errors(self):
        sched = [{"finished_at": ts(7), "error": None, "items": [{"name": "东方", "status": "error", "error": "Bilibili 412"}, {"name": "ok", "status": "done"}]}]
        crawls = [{"id": "c", "name": "小贝", "finished_at": ts(12), "errors": [{"title": "Video lỗi", "error": "link hết hạn"}]}]
        out = self.collect(sched=sched, crawls=crawls)
        self.assertEqual([(e["kind"], e["title"], e["detail"]) for e in out], [("lưu kênh", "Video lỗi", "link hết hạn"), ("lịch", "Lấy video từ kênh 东方", "Bilibili 412")])

    def test_same_video_and_reason_from_two_sources_is_listed_once(self):
        it = item("a", "Phim A", flow={"status": "error", "error": "hết hạn mức", "at": iso(10), "by": "Quy trình A"})
        runs = [{"finished_at": ts(10, 5), "items": [{"title": "Phim A", "status": "error", "error": "hết hạn mức"}]}]
        out = self.collect([it], wf=[("Quy trình A", runs)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["at"], ts(10, 5))                                 # giữ lần mới nhất

    def test_unreadable_time_sinks_to_the_bottom_and_list_is_capped(self):
        out = self.collect([item("a", "Không giờ", flow={"status": "error", "error": "x", "at": "không phải giờ"}),
                            item("b", "Có giờ", flow={"status": "error", "error": "y", "at": iso(9)})])
        self.assertEqual([e["title"] for e in out], ["Có giờ", "Không giờ"])
        many = [item(f"i{n}", f"V{n}", flow={"status": "error", "error": "z", "at": iso(9)}) for n in range(errorlog.EVENTS_MAX + 20)]
        self.assertEqual(len(self.collect(many)), errorlog.EVENTS_MAX)


class DiagnosticsTest(unittest.TestCase):
    def events(self):
        return [{"kind": "video", "at": ts(10), "title": "Phim A", "detail": "hết hạn mức", "by": "Quy trình A", "href": None}]

    def test_text_has_machine_info_and_recent_errors_but_no_paths(self):
        text = errorlog.diagnostics(self.events(), now=ts(12))
        self.assertIn("AutoReup · chẩn đoán", text)
        self.assertIn("Python ", text)
        self.assertIn("Video [Quy trình A]: Phim A -> hết hạn mức", text)
        self.assertIn("1 lỗi gần nhất (trên tổng 1)", text)
        for bad in ("D:\\", "C:\\", "Users", "cookie", "token"):
            self.assertNotIn(bad, text)

    def test_no_errors_message(self):
        self.assertIn("Không có lỗi nào", errorlog.diagnostics([], now=ts(12)))


class RouteTest(unittest.TestCase):
    def test_route_returns_events_and_diagnostics(self):
        with mock.patch.object(errorlog, "snapshot", return_value={"events": [], "diagnostics": "x", "kinds": errorlog.KINDS}):
            out = asyncio.run(routes.api_errors())
        self.assertEqual(out["diagnostics"], "x")

    def test_library_off(self):
        with mock.patch.object(lib, "LIBRARY_ENABLED", False):
            self.assertEqual(asyncio.run(routes.api_errors())["events"], [])


if __name__ == "__main__":
    unittest.main()
