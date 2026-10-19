"""Tác vụ đã lưu vẫn tìm thấy file sau khi thư mục dự án/dữ liệu đổi chỗ (job.json lưu đường dẫn tuyệt đối)."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.services.he_thong import co_so_tac_vu


class JobRebaseTest(unittest.TestCase):
    def test_existing_path_is_kept(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "x.mp3"
            f.write_bytes(b"x")
            self.assertEqual(co_so_tac_vu._doi_goc_duong_dan(str(f), Path(t)), f)

    def test_missing_path_is_rebased_into_current_job_dir(self):
        with tempfile.TemporaryDirectory() as t:
            job_dir = Path(t) / "data" / "edit" / "jobs" / "abc123"
            (job_dir / "out").mkdir(parents=True)
            (job_dir / "out" / "vi.mp3").write_bytes(b"x")
            old = r"D:\workspace\clipnest\data\edit\jobs\abc123\out\vi.mp3"
            self.assertEqual(co_so_tac_vu._doi_goc_duong_dan(old, job_dir), job_dir / "out" / "vi.mp3")

    def test_load_jobs_uses_rebased_files(self):
        with tempfile.TemporaryDirectory() as t:
            edit_dir = Path(t) / "edit"
            job_dir = edit_dir / "jobs" / "abc123"
            job_dir.mkdir(parents=True)
            (job_dir / "vi.mp3").write_bytes(b"x")
            (job_dir / "job.json").write_text(json.dumps({
                "id": "abc123", "kind": "dub", "status": "done", "percent": 100,
                "files": {"mp3_vi": [r"D:\cu\clipnest\data\edit\jobs\abc123\vi.mp3", "vi.mp3"]},
            }), encoding="utf-8")
            with mock.patch.object(co_so_tac_vu, "THU_MUC_BIEN_TAP", edit_dir), mock.patch.dict(co_so_tac_vu._cac_tac_vu, {}, clear=True):
                co_so_tac_vu._nap_cac_tac_vu()
                path, name = co_so_tac_vu._cac_tac_vu["abc123"]["files"]["mp3_vi"]
                self.assertEqual(path, job_dir / "vi.mp3")
                self.assertTrue(path.exists())
                self.assertEqual(name, "vi.mp3")


if __name__ == "__main__":
    unittest.main()
