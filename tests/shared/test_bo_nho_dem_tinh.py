"""Giao diện tĩnh luôn được trình duyệt hỏi lại server (Cache-Control: no-cache), tránh giữ JS/CSS cũ."""

import asyncio
import unittest

from backend import dev
from backend.dev import NoCacheStaticFiles, app
from backend.shared.constants.cau_hinh import THU_MUC_GOC


class StaticCacheTest(unittest.TestCase):
    def _get(self, path):
        static = NoCacheStaticFiles(directory=THU_MUC_GOC / "public", html=True)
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


async def _asgi_get(path, cookie=None):
    """Gọi thẳng ứng dụng ASGI (không cần httpx): trả (mã trạng thái, header dạng dict thường)."""
    headers = [(b"host", b"127.0.0.1")]
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": headers,
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8000)}
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    return start["status"], {k.decode().lower(): v.decode() for k, v in start["headers"]}


class FlushStaleCacheTest(unittest.TestCase):
    def test_first_visit_gets_clear_site_data_and_a_marker_cookie(self):
        status, h = asyncio.run(_asgi_get("/api/cookies/login"))
        self.assertEqual(status, 200)
        self.assertEqual(h.get("clear-site-data"), '"cache"')
        self.assertIn(f"{dev.COOKIE_NAME}={dev.STATIC_VERSION}", h.get("set-cookie", ""))

    def test_same_version_is_not_flushed_again(self):
        status, h = asyncio.run(_asgi_get("/api/cookies/login", cookie=f"{dev.COOKIE_NAME}={dev.STATIC_VERSION}"))
        self.assertEqual(status, 200)
        self.assertNotIn("clear-site-data", h)

    def test_old_version_is_flushed(self):
        _, h = asyncio.run(_asgi_get("/", cookie=f"{dev.COOKIE_NAME}=1"))
        self.assertEqual(h.get("clear-site-data"), '"cache"')

    def test_static_assets_do_not_carry_the_flush_header(self):
        _, h = asyncio.run(_asgi_get("/js/shared/core.js"))
        self.assertNotIn("clear-site-data", h)
        self.assertEqual(h.get("cache-control"), "no-cache")

if __name__ == "__main__":
    unittest.main()
