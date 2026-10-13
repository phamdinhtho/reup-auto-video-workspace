"""/api/activity: dữ liệu gọn cho khung hoạt động nổi (lưu kênh, lưu video, quy trình theo lịch)."""

import asyncio
import time
import unittest
from unittest import mock

from backend.routes import activity
from backend.services import library as lib
from backend.services import library_crawl as crawl
from backend.services import workflows


def _crawl(cid, status="running", log=None, **kw):
    c = {"id": cid, "profile_id": "p1", "name": "小贝饿了", "platform": "Bilibili", "limit": 20, "offset": 0, "status": status,
         "total": 20, "done": 3, "saved": 1, "skipped": 1, "failed": 1, "current": "Video đang xử lý", "error": None,
         "errors": [{"title": "x", "error": "y"}], "log": log if log is not None else [], "cancel": False, "job_id": "j1",
         "created": time.time()}
    c.update(kw)
    return c


class ActivityTest(unittest.TestCase):
    def setUp(self):
        self._saved = dict(crawl._crawls)
        crawl._crawls.clear()

    def tearDown(self):
        crawl._crawls.clear()
        crawl._crawls.update(self._saved)

    def _get(self, runs=None):
        with mock.patch.object(workflows, "public_runs", return_value=runs or []), \
                mock.patch.object(lib, "active_jobs", return_value=[{"id": "j", "status": "downloading", "percent": 40,
                                                                      "url": "u", "platform": "Bilibili", "title": "T"}]):
            return asyncio.run(activity.api_activity())

    def test_crawl_is_slim_and_has_a_trimmed_log(self):
        log = [{"title": f"v{i}", "status": "saved", "error": None, "at": float(i)} for i in range(100)]
        crawl._crawls["c1"] = _crawl("c1", log=log)
        d = self._get()
        c = d["crawls"][0]
        self.assertEqual((c["id"], c["status"], c["done"], c["total"]), ("c1", "running", 3, 20))
        self.assertEqual(len(c["log"]), activity.CRAWL_LOG_TAIL)
        self.assertEqual(c["log"][-1]["title"], "v99")                 # giữ các dòng mới nhất
        for private in ("cancel", "job_id", "profile_id", "errors"):
            self.assertNotIn(private, c)

    def test_finished_crawl_reports_when_it_finished(self):
        crawl._crawls["c2"] = _crawl("c2", status="done", finished_at=1234.5)
        c = self._get()["crawls"][0]
        self.assertEqual((c["status"], c["finished_at"]), ("done", 1234.5))

    def test_jobs_and_runs_are_included(self):
        run = {"id": "r1", "workflow_id": "w1", "name": "Quy trình A", "status": "running", "stage": "Dịch", "trigger": "manual",
               "started_at": 1.0, "finished_at": None, "ok": 1, "failed": 0, "skipped": 0, "error": None,
               "items": [{"id": "i1", "title": "V1", "status": "running", "stage": "Dịch", "platform": "Bilibili"}]}
        d = self._get(runs=[run])
        self.assertEqual(d["jobs"][0]["percent"], 40)
        r = d["runs"][0]
        self.assertEqual((r["name"], r["total"]), ("Quy trình A", 1))
        self.assertEqual(r["items"], [{"title": "V1", "status": "running", "stage": "Dịch"}])

    def test_library_off_returns_empty(self):
        with mock.patch.object(lib, "LIBRARY_ENABLED", False):
            d = asyncio.run(activity.api_activity())
        self.assertEqual((d["crawls"], d["jobs"], d["runs"]), ([], [], []))


class PublicRunsTest(unittest.TestCase):
    def test_adds_workflow_name_and_id(self):
        run = {"id": "r1", "status": "done", "items": [], "ok": 0, "failed": 0, "skipped": 0, "cancel": False}
        with mock.patch.object(workflows, "_runs", {"w1": run}), \
                mock.patch.object(workflows, "_load", return_value=[{"id": "w1", "name": "Quy trình A"}]):
            out = workflows.public_runs()
        self.assertEqual((out[0]["workflow_id"], out[0]["name"]), ("w1", "Quy trình A"))


if __name__ == "__main__":
    unittest.main()
