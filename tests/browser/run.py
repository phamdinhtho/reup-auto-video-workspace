"""Chạy bộ kiểm tra giao diện trên Chrome thật. Xem README.md cùng thư mục.

    python tests/browser/run.py                    # so với golden.json
    python tests/browser/run.py --update-golden    # ghi lại golden.json (sau khi đổi giao diện có chủ đích)
    python tests/browser/run.py --against <git ref> # so với giao diện ở một commit/nhánh khác (thay cho golden)

Mã thoát: 0 đạt, 1 lệch hoặc có lỗi, 3 bỏ qua (thiếu Node hoặc Chrome).
"""

import argparse
import io
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden.json"
SKIP = 3

# biến môi trường của người dùng có thể đổi hành vi server (tắt Kho, đổi thư mục...): bỏ đi để kết quả cố định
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


def node(*args) -> int:
    return subprocess.run(["node", str(HERE / "check.mjs"), *args], cwd=ROOT).returncode


def seed(target: Path):
    subprocess.run([sys.executable, str(HERE / "seed.py"), str(target)], cwd=ROOT, check=True, env=server_env(target),
                   stdout=subprocess.DEVNULL)


def export_public(ref: str, target: Path) -> Path:
    data = subprocess.run(["git", "archive", "--format=tar", ref, "public"], cwd=ROOT, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(target, filter="data")
    return target / "public"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--update-golden", action="store_true", help="ghi lại golden.json từ kết quả lần chạy này")
    ap.add_argument("--against", metavar="REF", help="so với giao diện ở git ref này thay vì golden.json")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)        # in đúng thứ tự xen kẽ với đầu ra của Node

    if not shutil.which("node"):
        print("Bỏ qua: không có Node (cần Node 22+).")
        return SKIP
    probe = subprocess.run(["node", str(HERE / "check.mjs"), "--find-chrome"], cwd=ROOT, capture_output=True, text=True)
    if probe.returncode == SKIP:
        print("Bỏ qua: không có Chrome/Edge (đặt CHROME_PATH nếu cài ở chỗ khác).")
        return SKIP

    work = Path(tempfile.mkdtemp(prefix="clipnest-browser-"))
    servers = []
    try:
        seed(work / "data")
        cur = Server("backend.dev:app", work / "data", work)
        servers.append(cur)
        actual = work / "actual.json"
        if args.against:
            print(f"== Giao diện hiện tại ({cur.base})")
            rc = node("--base", cur.base, "--out", str(actual))
            seed(work / "data-ref")
            ref_public = export_public(args.against, work / "ref")
            old = Server("tests.browser.serve_public:app", work / "data-ref", work, PUBLIC_DIR=str(ref_public))
            servers.append(old)
            print(f"== Giao diện ở {args.against} ({old.base})")
            expected = work / "expected.json"
            rc_ref = node("--base", old.base, "--out", str(expected))
            if rc_ref not in (0, 1):
                return rc_ref
            print(f"== So sánh {args.against} -> hiện tại")
            return 1 if (node("--compare", str(expected), str(actual)) or rc) else 0
        extra = ["--golden", str(GOLDEN)] + (["--update-golden"] if args.update_golden else [])
        print(f"== Giao diện hiện tại ({cur.base})")
        return node("--base", cur.base, *extra)
    except RuntimeError as e:
        print(e)
        return 1
    finally:
        for s in servers:
            s.stop()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
