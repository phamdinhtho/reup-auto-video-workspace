"""snapwc.py: link chuẩn, chọn nút, kiểm tra file, nghỉ khi hỏng liên tiếp, và luồng fetch với trình duyệt giả (không mạng)."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.services import snapwc


class CanonicalUrlTest(unittest.TestCase):
    def test_strips_tracking_and_normalises(self):
        self.assertEqual(snapwc.canonical_url("https://www.bilibili.com/video/BV1tmwRzdExn/?vd_source=abc&spm_id_from=333"),
                         "https://www.bilibili.com/video/BV1tmwRzdExn")
        self.assertEqual(snapwc.canonical_url("http://m.bilibili.com/video/bv1tmwRzdExn"), "https://www.bilibili.com/video/BV1tmwRzdExn")
        self.assertEqual(snapwc.canonical_url("https://www.bilibili.com/video/av170001?p=1"), "https://www.bilibili.com/video/av170001")

    def test_rejects_non_video_links_and_other_hosts(self):
        for bad in ("https://evil.com/video/BV1tmwRzdExn", "https://notbilibili.com/video/BV1tmwRzdExn",
                    "https://space.bilibili.com/12345", "https://b23.tv/abc", "file:///etc/passwd", "",
                    "https://www.bilibili.com/video/BV1tmwRzdExn?p=3"):
            with self.assertRaises(snapwc.SnapError, msg=bad) as cm:
                snapwc.canonical_url(bad)
            self.assertEqual(cm.exception.kind, "invalid")


class PickButtonTest(unittest.TestCase):
    def test_prefers_mp4_video_over_cover_and_audio(self):
        buttons = [{"t": "Tải ảnh bìa", "ctx": "Tải ảnh bìa"}, {"t": "Tải xuống", "ctx": "Âm thanh M4A 8 MB Tải xuống"},
                   {"t": "Tải xuống", "ctx": "Original MP4 Dung lượng không xác định Tải xuống"}]
        self.assertEqual(snapwc._pick_button(buttons), buttons[2])
        self.assertIsNone(snapwc._pick_button([]))
        only = [{"t": "Download", "ctx": "x"}]
        self.assertEqual(snapwc._pick_button(only), only[0])


class CooldownTest(unittest.TestCase):
    def setUp(self):
        self._state = dict(snapwc._state)
        snapwc._state.update(fails=0, cooldown_until=0.0, last_error="", last_ok_at=0.0)

    def tearDown(self):
        snapwc._state.clear()
        snapwc._state.update(self._state)

    def test_two_blocks_in_a_row_start_a_cooldown_and_success_resets(self):
        snapwc._record(False, "captcha", "captcha")
        self.assertEqual(snapwc._state["cooldown_until"], 0.0)
        snapwc._record(False, "hết giờ", "timeout")
        self.assertGreater(snapwc._state["cooldown_until"], 0)
        with mock.patch.object(snapwc, "ENV_ENABLED", True), mock.patch.object(snapwc, "_config", return_value={}), \
                mock.patch.object(snapwc.bb, "find_browser", return_value="edge.exe"):
            self.assertFalse(snapwc.available())                  # đang nghỉ
            snapwc._state["cooldown_until"] = 0.0
            self.assertTrue(snapwc.available())
        snapwc._record(False, "x", "blocked")
        snapwc._record(True)
        self.assertEqual(snapwc._state["fails"], 0)

    def test_invalid_or_cancelled_do_not_count_as_service_failures(self):
        for kind in ("invalid", "cancelled", "bad_file", "browser"):
            snapwc._record(False, "x", kind)
        self.assertEqual((snapwc._state["fails"], snapwc._state["cooldown_until"]), (0, 0.0))

    def test_disabled_by_env_or_config(self):
        with mock.patch.object(snapwc, "_config", return_value={"enabled": False}):
            self.assertFalse(snapwc.enabled())
        with mock.patch.object(snapwc, "ENV_ENABLED", False), mock.patch.object(snapwc, "_config", return_value={}):
            self.assertFalse(snapwc.enabled())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "cần ffmpeg/ffprobe")
class ValidateTest(unittest.TestCase):
    def test_rejects_truncated_and_accepts_full_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "v.mp4"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=5",
                            "-f", "lavfi", "-i", "sine=duration=5", "-shortest", "-pix_fmt", "yuv420p", str(f)], check=True)
            info = snapwc.validate(f, 5)
            self.assertEqual((info["width"], info["height"], info["has_audio"]), (320, 240, True))
            with self.assertRaises(snapwc.SnapError) as cm:
                snapwc.validate(f, 60)                            # video dài 60 giây mà file chỉ 5 giây
            self.assertEqual(cm.exception.kind, "bad_file")
            (Path(tmp) / "x.mp4").write_bytes(b"khong phai video")
            with self.assertRaises(snapwc.SnapError):
                snapwc.validate(Path(tmp) / "x.mp4", None)


class FakeCDP:
    """Trình duyệt giả: nhận diện script theo chú thích đầu (/*state*/, /*fill*/, /*progress*/) và kịch bản trạng thái."""

    def __init__(self, script):
        self.script = script          # {"state": [...các trạng thái lần lượt...], "progress": [...]}
        self.calls, self.clicks, self.dl_dir = [], [], None
        self.n = {"state": 0, "progress": 0}
        self.closed = []

    def call(self, method, params=None, session=None, timeout=30):
        self.calls.append(method)
        params = params or {}
        if method == "Browser.setDownloadBehavior":
            self.dl_dir = Path(params["downloadPath"])
        elif method == "Target.getTargets":
            return {"targetInfos": [{"type": "page", "targetId": "T1"}, {"type": "page", "targetId": "AD"}]}
        elif method == "Target.closeTarget":
            self.closed.append(params["targetId"])
        elif method == "Input.dispatchMouseEvent" and params["type"] == "mousePressed":
            self.clicks.append((params["x"], params["y"]))
            if len(self.clicks) == 2 and self.script.get("write_file"):        # lần bấm "Tải xuống": trang lưu file
                (self.dl_dir / "Video - Original.mp4").write_bytes(b"x" * 100)
        elif method == "Runtime.evaluate":
            expr = params["expression"]
            for name in ("state", "fill", "progress"):
                if expr.startswith(f"/*{name}*/"):
                    if name == "fill":
                        self.filled = expr
                        return {"result": {"value": json.dumps({"ok": True, "x": 10, "y": 20})}}
                    seq = self.script[name]
                    i = min(self.n[name], len(seq) - 1)
                    self.n[name] += 1
                    return {"result": {"value": json.dumps(seq[i])}}
        return {}


READY = {"ready": "complete", "hasInput": True, "buttons": [], "text": ""}
RESULT = {"ready": "complete", "hasInput": True, "text": "",
          "buttons": [{"t": "Tải xuống", "ctx": "Original MP4 Tải xuống", "x": 300, "y": 400}]}


class FetchFlowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        patches = [mock.patch.object(snapwc, "DL_ROOT", Path(self._tmp.name)), mock.patch.object(snapwc, "ENV_ENABLED", True),
                   mock.patch.object(snapwc, "_config", return_value={}), mock.patch.object(snapwc, "POLL", 0.01),
                   mock.patch.object(snapwc.time, "sleep", lambda s: None),
                   mock.patch.object(snapwc, "validate", return_value={"duration": 60.0}),
                   mock.patch.dict(snapwc._session_holder, {}, clear=False) if hasattr(snapwc, "_session_holder") else mock.patch.object(snapwc, "_reaper_started", True)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        snapwc._state.update(fails=0, cooldown_until=0.0, last_error="")
        snapwc._session = {"proc": mock.Mock(poll=lambda: None), "cdp": None, "sid": "S", "target": "T1", "used": 0}

    def tearDown(self):
        snapwc._session = None

    def _run(self, script, **kw):
        cdp = FakeCDP(script)
        snapwc._session["cdp"] = cdp
        progress = []
        path = snapwc.fetch("https://www.bilibili.com/video/BV1tmwRzdExn?vd_source=zzz", kw.get("job"), 60, progress.append)
        return cdp, path, progress

    def test_happy_path_clicks_submit_then_download_and_returns_file(self):
        script = {"state": [READY, RESULT], "write_file": True,
                  "progress": [{"got": 10e6, "total": 64e6, "done": False}, {"got": 64e6, "total": 64e6, "done": True}]}
        cdp, path, progress = self._run(script)
        self.assertEqual(path.name, "Video - Original.mp4")
        self.assertEqual(cdp.clicks, [(10, 20), (300, 400)])        # nút gửi rồi nút "Tải xuống"
        self.assertIn("BV1tmwRzdExn", cdp.filled)
        self.assertNotIn("vd_source", cdp.filled)                     # tham số theo dõi không gửi cho dịch vụ
        self.assertEqual(cdp.closed, ["AD"])                          # tab quảng cáo bị dọn, tab làm việc được giữ
        self.assertGreaterEqual(max(progress), 15)
        self.assertEqual(snapwc._state["fails"], 0)

    def test_captcha_is_reported_and_leaves_no_files(self):
        blocked = {**READY, "captcha": True}
        with self.assertRaises(snapwc.SnapError) as cm:
            self._run({"state": [blocked], "progress": [{}]})
        self.assertEqual(cm.exception.kind, "captcha")
        self.assertEqual(list(Path(self._tmp.name).iterdir()), [])    # thư mục tạm đã dọn

    def test_cancel_stops_the_wait(self):
        with self.assertRaises(snapwc.SnapError) as cm:
            self._run({"state": [READY]}, job={"cancel": True})
        self.assertEqual(cm.exception.kind, "cancelled")

    def test_no_download_button_times_out_with_page_text(self):
        with mock.patch.object(snapwc, "RESULT_TIMEOUT", 0.05):
            with self.assertRaises(snapwc.SnapError) as cm:
                self._run({"state": [READY, {**READY, "text": "Không tìm thấy video"}]})
        self.assertEqual(cm.exception.kind, "timeout")
        self.assertIn("Không tìm thấy video", str(cm.exception))

    def test_stalled_download_gives_up(self):
        with mock.patch.object(snapwc, "DL_STALL", 0.05):
            with self.assertRaises(snapwc.SnapError) as cm:
                self._run({"state": [READY, RESULT], "progress": [{"got": 5e6, "total": 64e6, "done": False}]})
        self.assertEqual(cm.exception.kind, "stalled")


if __name__ == "__main__":
    unittest.main()
