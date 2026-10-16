"""Sao lưu và khôi phục cấu hình (services/backup.py): xuất, khôi phục an toàn, không có bí mật."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.routes import backup as routes
from backend.schemas import BackupRestore
from backend.services import backup
from backend.services import library as lib
from backend.services import profiles as profiles_mod
from backend.services import schedule as schedule_mod
from backend.services import studio as studio_mod
from backend.services import workflows as wf_mod


def wf(wid="w1", name="Quy trình A", **kw):
    return {"id": wid, "name": name, "options": {"mode": "dub", "langs": ["vi", "en"], "gender": "Female"}, "sources": ["YouTube"], "limit": 5,
            "schedule": {"enabled": True, "mode": "daily", "at": "09:30", "window_on": True, "window_from": "22:00", "window_to": "06:00"},
            "crawl": {"profiles": ["pr1"], "limit": 20}, "created_at": "2026-10-01T08:00:00", **kw}


PROFILES = [
    {"id": "pr1", "platform": "YouTube", "name": "Kênh Ẩm Thực", "url": "https://www.youtube.com/@amthuc", "avatar": "https://img.example/a.jpg",
     "added_at": "2026-10-01T00:00:00+00:00", "last_checked_at": None, "seen_ids": [], "crawled_to": 30, "crawl_complete": False, "crawled_at": 1700000000.0},
    {"id": "pr2", "platform": "TikTok", "name": "nguoidung", "url": "https://www.tiktok.com/@nguoidung", "avatar": None, "seen_ids": []},
]


class BackupCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "kho").mkdir()
        self._patches = [
            mock.patch.object(lib, "LIBRARY_DIR", self.root / "kho"), mock.patch.object(lib, "INDEX_FILE", self.root / "kho" / "index.json"),
            mock.patch.object(lib, "_index_cache", None),
            mock.patch.object(profiles_mod, "PROFILES_FILE", self.root / "profiles.json"),
            mock.patch.object(wf_mod, "WORKFLOWS_FILE", self.root / "workflows.json"),
            mock.patch.object(schedule_mod, "SCHEDULE_FILE", self.root / "schedule.json"),
            mock.patch.object(studio_mod, "STUDIO_FILE", self.root / "studio.json"),
            mock.patch.object(wf_mod, "_active", None)]
        for p in self._patches:
            p.start()
        profiles_mod._save_profiles([dict(p) for p in PROFILES])
        wf_mod._save([wf(history=[{"id": "run1"}])])
        schedule_mod._save_state({"auto": {"enabled": True, "mode": "daily", "every_hours": 6, "at": "07:15", "next_run": 1.0},
                                  "channels": {"pr1": {"enabled": True, "limit": 7}}, "history": [{"id": "h1"}]})
        studio_mod._save_cfg({"url": "http://127.0.0.1:8787", "page": "reup", "targets": ["facebook"]})

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class ExportTest(BackupCase):
    def test_export_has_the_four_parts_and_no_run_history(self):
        b = backup.export()
        self.assertEqual((b["app"], b["version"]), (backup.APP, backup.VERSION))
        self.assertEqual([p["id"] for p in b["profiles"]], ["pr1", "pr2"])
        self.assertEqual(b["workflows"][0]["name"], "Quy trình A")
        self.assertNotIn("history", b["workflows"][0])
        self.assertEqual(b["schedule"]["channels"]["pr1"]["limit"], 7)
        self.assertNotIn("history", b["schedule"])
        self.assertEqual(b["studio"]["page"], "reup")

    def test_export_is_json_and_contains_no_secret_keys(self):
        text = json.dumps(backup.export(), ensure_ascii=False).lower()
        for word in ("cookie", "api_key", "apikey", "token", "password", "sessdata"):
            self.assertNotIn(word, text)


class RestoreTest(BackupCase):
    def test_round_trip_restores_everything_after_loss(self):
        bundle = backup.export()
        for f in ("profiles.json", "workflows.json", "schedule.json", "studio.json"):
            (self.root / f).unlink()
        out = backup.restore(bundle)
        self.assertEqual(out["restored"], {"profiles": 2, "workflows": 1, "schedule": 1, "studio": 1})
        self.assertEqual(out["skipped"], {})
        got = profiles_mod._load_profiles()
        self.assertEqual([(p["id"], p["url"], p.get("crawled_to")) for p in got], [("pr1", "https://www.youtube.com/@amthuc", 30), ("pr2", "https://www.tiktok.com/@nguoidung", None)])
        w = wf_mod._load()[0]
        self.assertEqual((w["id"], w["name"], w["crawl"]["profiles"], w["schedule"]["window_on"], w["options"]["langs"]), ("w1", "Quy trình A", ["pr1"], True, ["vi", "en"]))
        self.assertTrue(w["schedule"]["next_run"])
        st = schedule_mod._load_state()
        self.assertEqual(st["channels"], {"pr1": {"enabled": True, "limit": 7}})
        self.assertEqual(st["auto"]["at"], "07:15")
        self.assertEqual(studio_mod._load_cfg(), {"url": "http://127.0.0.1:8787", "page": "reup", "targets": ["facebook"]})

    def test_restore_keeps_a_bak_copy_and_the_current_schedule_history(self):
        backup.restore(backup.export())
        self.assertTrue((self.root / "profiles.json.bak").is_file())
        self.assertTrue((self.root / "workflows.json.bak").is_file())
        self.assertEqual(schedule_mod._load_state()["history"], [{"id": "h1"}])

    def test_invalid_entries_are_skipped_and_reported(self):
        bundle = backup.export()
        bundle["profiles"] += [{"id": "bad1", "platform": "YouTube", "name": "x", "url": "https://evil.example.com/@x"},    # không thuộc nền tảng hỗ trợ
                               {"id": "pr1", "platform": "YouTube", "name": "trùng mã", "url": "https://www.youtube.com/@khac"},
                               {"id": "pr3", "platform": "YouTube", "name": "trùng link", "url": "https://www.youtube.com/@amthuc"}, "rác", {"name": "thiếu mã"}]
        bundle["workflows"] += [wf("w2", "Sai ngôn ngữ", options={"mode": "dub", "langs": ["xx"]}), wf("w1", "Trùng mã"), wf("w3", "")]
        out = backup.restore(bundle)
        self.assertEqual(out["restored"]["profiles"], 2)
        self.assertEqual(out["skipped"]["profiles"], 5)
        self.assertEqual((out["restored"]["workflows"], out["skipped"]["workflows"]), (1, 3))

    def test_channels_of_unknown_profiles_are_dropped(self):
        bundle = backup.export()
        bundle["schedule"]["channels"]["ghost"] = {"enabled": True, "limit": 5}
        backup.restore(bundle)
        self.assertEqual(list(schedule_mod._load_state()["channels"]), ["pr1"])

    def test_non_local_studio_address_is_refused_but_rest_restores(self):
        bundle = backup.export()
        bundle["studio"]["url"] = "http://evil.example.com:8787"
        out = backup.restore(bundle)
        self.assertNotIn("studio", out["restored"])
        self.assertTrue(any("Studio" in n for n in out["notes"]))
        self.assertEqual(studio_mod._load_cfg()["url"], "http://127.0.0.1:8787")          # giữ cấu hình cũ

    def test_partial_bundle_only_touches_its_parts(self):
        out = backup.restore({"app": backup.APP, "version": 1, "studio": {"url": "http://localhost:9000", "page": "p", "targets": ["youtube", "x"]}})
        self.assertEqual(out["restored"], {"studio": 1})
        self.assertEqual(studio_mod._load_cfg()["targets"], ["youtube"])
        self.assertEqual(len(profiles_mod._load_profiles()), 2)

    def test_rejects_wrong_file_newer_version_and_running_workflow(self):
        with self.assertRaises(HTTPException) as e:
            backup.restore({"app": "Khac", "version": 1})
        self.assertEqual(e.exception.status_code, 400)
        with self.assertRaises(HTTPException):
            backup.restore({"app": backup.APP, "version": backup.VERSION + 1})
        with self.assertRaises(HTTPException) as e:
            backup.restore({"app": backup.APP, "version": 1})                               # không có phần nào
        self.assertEqual(e.exception.status_code, 400)
        with mock.patch.object(wf_mod, "_active", "w1"):
            with self.assertRaises(HTTPException) as e:
                backup.restore(backup.export())
            self.assertEqual(e.exception.status_code, 409)


class RouteTest(BackupCase):
    def test_export_and_restore_routes(self):
        b = asyncio.run(routes.api_backup_export())
        out = asyncio.run(routes.api_backup_restore(BackupRestore(bundle=b)))
        self.assertEqual(out["restored"]["profiles"], 2)

    def test_oversized_bundle_is_refused(self):
        big = {"app": backup.APP, "version": 1, "profiles": [{"x": "y" * 1000}] * 3000}
        with self.assertRaises(HTTPException) as e:
            asyncio.run(routes.api_backup_restore(BackupRestore(bundle=big)))
        self.assertEqual(e.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
