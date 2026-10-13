"""Kiểm tra tools/update_ytdlp.py: giới hạn 24 giờ, tắt bằng biến môi trường, không bao giờ chặn khởi động."""

import importlib.util
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest import mock

PATH = Path(__file__).resolve().parents[1] / "tools" / "update_ytdlp.py"
spec = importlib.util.spec_from_file_location("update_ytdlp", PATH)
upd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upd)


def _done(code=0, err=""):
    return subprocess.CompletedProcess([], code, stdout="", stderr=err)


class UpdateYtdlpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.stamp = Path(self._tmp.name) / "venv" / ".stamp"
        self.addCleanup(self._tmp.cleanup)
        self.out = []

    def go(self, env=None, run=None, versions=("1.0", "2.0")):
        seq = iter(versions)
        return upd.main(env=env or {}, run=run or mock.Mock(return_value=_done()), stamp=self.stamp,
                        version=lambda: next(seq), out=self.out.append)

    def test_due_when_no_stamp_or_older_than_a_day(self):
        self.assertTrue(upd.is_due(self.stamp))
        self.stamp.parent.mkdir(parents=True)
        self.stamp.touch()
        now = time.time()
        self.assertFalse(upd.is_due(self.stamp, now=now + 3600))
        self.assertTrue(upd.is_due(self.stamp, now=now + upd.PERIOD + 1))

    def test_runs_pip_with_upgrade_and_reports_new_version(self):
        run = mock.Mock(return_value=_done())
        self.assertEqual(self.go(run=run), 0)
        args = run.call_args.args[0]
        self.assertEqual(args[1:4], ["-m", "pip", "install"])
        self.assertIn("-U", args)
        self.assertEqual(args[-1], "yt-dlp[default,curl-cffi]")   # chỉ nâng yt-dlp (kèm extras như requirements.txt), không đụng gói khác
        self.assertTrue(self.stamp.exists())
        self.assertIn("1.0 -> 2.0", self.out[-1])

    def test_second_launch_within_a_day_does_nothing(self):
        self.go()
        run = mock.Mock()
        self.assertEqual(self.go(run=run), 0)
        run.assert_not_called()

    def test_disabled_by_env(self):
        run = mock.Mock()
        self.assertEqual(self.go(env={"YTDLP_UPDATE": "0"}, run=run), 0)
        run.assert_not_called()
        self.assertFalse(self.stamp.exists())

    def test_now_ignores_the_daily_limit(self):
        self.go()
        run = mock.Mock(return_value=_done())
        self.go(env={"YTDLP_UPDATE": "now"}, run=run)
        run.assert_called_once()

    def test_offline_failure_warns_but_never_blocks_launch(self):
        run = mock.Mock(return_value=_done(1, "ERROR: Could not find a version that satisfies"))
        self.assertEqual(self.go(run=run, versions=("1.0",)), 0)
        self.assertIn("Chưa cập nhật được", self.out[-1])
        self.assertTrue(self.stamp.exists())                      # không thử lại mỗi lần mở khi mất mạng

    def test_timeout_and_missing_python_are_handled(self):
        for exc in (subprocess.TimeoutExpired("pip", 180), FileNotFoundError("python")):
            self.stamp.unlink(missing_ok=True)
            self.assertEqual(self.go(run=mock.Mock(side_effect=exc), versions=("1.0",)), 0)
            self.assertIn("Chưa cập nhật được", self.out[-1])

    def test_same_version_message(self):
        self.go(versions=("2.0", "2.0"))
        self.assertIn("đã là bản mới nhất", self.out[-1])


if __name__ == "__main__":
    unittest.main()
