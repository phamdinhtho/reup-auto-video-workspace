"""Giao diện tĩnh luôn được trình duyệt hỏi lại server (Cache-Control: no-cache), tránh giữ JS/CSS cũ."""

import asyncio
import unittest

from backend.dev import NoCacheStaticFiles, app
from backend.config import ROOT


class StaticCacheTest(unittest.TestCase):
    def _get(self, path):
        static = NoCacheStaticFiles(directory=ROOT / "public", html=True)
        scope = {"type": "http", "method": "GET", "path": "/" + path, "headers": [], "query_string": b"", "root_path": ""}
        return asyncio.run(static.get_response(path, scope))

    def test_js_and_html_must_revalidate(self):
        for path in ("js/shared/core.js", "index.html", "css/styles.css"):
            r = self._get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertEqual(r.headers.get("cache-control"), "no-cache", path)
            self.assertTrue(r.headers.get("etag"), path)             # có ETag thì hỏi lại chỉ tốn một lần 304

    def test_app_mounts_the_no_cache_class(self):
        mounted = [r for r in app.routes if getattr(r, "name", "") == "public"]
        self.assertTrue(mounted)
        self.assertIsInstance(mounted[0].app, NoCacheStaticFiles)


if __name__ == "__main__":
    unittest.main()
