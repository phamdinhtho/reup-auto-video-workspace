"""Máy chủ AutoReup thật chạy trong tiến trình con cho test cần gọi HTTP (venv không có httpx nên không dùng được TestClient).
Chuyển từ tests/browser/run.py (bộ kiểm giao diện cũ, gỡ 26/11/2026 cùng public/)."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]

SCRUB = ("DATA_DIR", "LIBRARY", "LIBRARY_DIR", "EDIT_DIR", "EDITOR", "PROFILES_FILE", "SCHEDULE_FILE", "WORKFLOWS_FILE",
         "STUDIO_FILE", "STUDIO_URL", "PROXY_DOWNLOAD", "COOKIES_FROM_BROWSER", "TIMINGS_FILE")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def server_env(data_dir: Path, **extra) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in SCRUB and not k.startswith("COOKIES_")}
    env.update(DATA_DIR=str(data_dir), PYTHONUTF8="1", PYTHONIOENCODING="utf-8", STUDIO_AUTO="0", **extra)   # không gọi Studio thật
    return env


class Server:
    def __init__(self, app: str, data_dir: Path, work: Path, **env):
        self.port = free_port()
        self.log_path = work / f"server-{self.port}.log"
        self.log = open(self.log_path, "wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "warning"],
            cwd=ROOT, env=server_env(data_dir, **env), stdout=self.log, stderr=subprocess.STDOUT,
        )
        self.base = f"http://127.0.0.1:{self.port}"
        deadline = time.time() + 45
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Server dừng sớm:\n{self.tail()}")
            try:
                with urllib.request.urlopen(f"{self.base}/api/library", timeout=2) as r:
                    if r.status == 200:
                        return
            except OSError:
                time.sleep(0.4)
        raise RuntimeError(f"Server không sẵn sàng sau 45 giây:\n{self.tail()}")

    def tail(self) -> str:
        self.log.flush()
        return self.log_path.read_text(encoding="utf-8", errors="replace")[-1500:]

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.log.close()


