"""Quy trình 2 qua API thật: tải file lên -> POST /api/edit/compose (có/không nhạc nền) -> lấy kết quả và đo âm thanh.

Dựng một server thật trên cổng trống với dữ liệu tạm; cần ffmpeg (bỏ qua nếu không có)."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from tests.ho_tro.may_chu_thu import Server

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def _http(base, method, path, body=None):
    req = urllib.request.Request(base + path, data=body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None),
                                 method=method, headers={"Content-Type": "application/json"} if isinstance(body, dict) else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


@unittest.skipUnless(FFMPEG and FFPROBE, "cần ffmpeg và ffprobe")
class ComposeApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name)
        (cls.dir / "data").mkdir()
        cls.server = Server("backend.main:app", cls.dir / "data", cls.dir)
        cls.base = cls.server.base
        cls.clip = cls._gen("clip.mp4", ["-f", "lavfi", "-i", "color=c=blue:s=320x180:r=15:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p"])
        cls.voice = cls._gen("voice.m4a", ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "3", "-c:a", "aac"])
        cls.music = cls._gen("music.m4a", ["-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac"])

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()
        cls._tmp.cleanup()

    @classmethod
    def _gen(cls, name, args):
        out = cls.dir / name
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args, str(out)], check=True)
        return out

    def upload(self, path):
        res = json.loads(_http(self.base, "POST", f"/api/edit/upload?name={path.name}", path.read_bytes()))
        return {"kind": "upload", "ref": res["id"]}

    def compose(self, **extra):
        body = {"clips": [self.upload(self.clip)], "audio": self.upload(self.voice), "fit": "audio", "name": "kq", **extra}
        job = json.loads(_http(self.base, "POST", "/api/edit/compose", body))
        deadline = time.time() + 90
        while time.time() < deadline:
            st = json.loads(_http(self.base, "GET", f"/api/edit/jobs/{job['id']}"))
            if st["status"] == "done":
                out = self.dir / f"{job['id']}.mp4"
                out.write_bytes(_http(self.base, "GET", f"/api/edit/jobs/{job['id']}/file"))
                return out
            self.assertNotEqual(st["status"], "error", st.get("error"))
            time.sleep(0.3)
        self.fail("tác vụ ghép không xong sau 90 giây")

    @staticmethod
    def level(path, start=0.2, dur=0.6):
        r = subprocess.run([FFMPEG, "-hide_banner", "-ss", str(start), "-t", str(dur), "-i", str(path), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True)
        m = re.search(r"mean_volume:\s*(-?[\d.]+|-inf) dB", r.stderr)
        return -200.0 if not m or m.group(1) == "-inf" else float(m.group(1))

    def test_music_is_mixed_through_the_real_route(self):
        music = self.upload(self.music)
        out = self.compose(music=music, music_volume=0.5)
        self.assertGreater(self.level(out), -45)                    # giọng im lặng nên có tiếng là nhờ nhạc
        self.assertGreater(self.level(out, 1.5, 0.4), -60)          # nhạc chỉ dài 1 giây: sau đó vẫn có tiếng nhờ được lặp

    def test_without_music_the_result_is_silent(self):
        out = self.compose()
        self.assertLess(self.level(out), -80)

    def test_music_file_without_audio_is_rejected_with_400(self):
        try:
            self.compose(music=self.upload(self.clip))               # clip chỉ có hình
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            self.assertIn("không có âm thanh", json.loads(e.read())["detail"])
            e.close()
        else:
            self.fail("phải bị từ chối")

    def test_expired_or_unknown_music_reports_a_clear_error(self):
        try:
            self.compose(music={"kind": "upload", "ref": "khong-ton-tai"})
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)
            self.assertIn("hết hạn", json.loads(e.read())["detail"])
            e.close()
        else:
            self.fail("phải bị từ chối")


if __name__ == "__main__":
    unittest.main()
