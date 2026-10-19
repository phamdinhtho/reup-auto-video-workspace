"""Bộ kiểm tra giao diện trên Chrome thật (tests/browser/). Mất ~1 phút nên chỉ chạy khi đặt BROWSER_TESTS=1.

    BROWSER_TESTS=1 python -m unittest tests.test_browser
    python tests/browser/run.py          # hoặc chạy thẳng, xem tests/browser/README.md
"""

import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("BROWSER_TESTS") == "1", "đặt BROWSER_TESTS=1 để chạy (cần Node 22+ và Chrome)")
class BrowserTest(unittest.TestCase):
    def test_pages_and_scenarios_match_golden(self):
        run = subprocess.run([sys.executable, str(ROOT / "tests" / "browser" / "run.py")], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode == 3:
            self.skipTest(run.stdout.strip() or "thiếu Node hoặc Chrome")
        self.assertEqual(run.returncode, 0, f"\n{run.stdout}\n{run.stderr}")


if __name__ == "__main__":
    unittest.main()
