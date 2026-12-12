"""Xem kết quả đã lưu của từng công đoạn (dung_video/services/xem_ket_qua_buoc.py và các route /api/library/{id}/...)."""

import asyncio
from pathlib import Path
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.routes import kho as route
from backend.dung_video.services import quy_trinh_chuan, xem_ket_qua_buoc
from backend.kho_video.services import kho as lib

from tests.dung_video.test_quy_trinh_chuan_cac_giai_doan import LibraryCase


class StageResultTest(LibraryCase):
    def result(self, key: str) -> dict:
        return xem_ket_qua_buoc.stage_result("a1", key)

    def test_every_stage_has_a_viewer_and_an_unknown_item_is_none(self):
        for s in quy_trinh_chuan.STAGES:
            self.assertIn(s.key, xem_ket_qua_buoc.VIEWERS, s.key)
        self.assertIsNone(xem_ket_qua_buoc.stage_result("khong-co", "transcript"))

    def test_nothing_saved_is_an_explicit_empty_result(self):
        for key in ("transcript", "gender", "translate", "voice", "render", "edit", "qc", "cover", "publish"):
            r = self.result(key)
            self.assertEqual(r["kind"], "empty", key)
            self.assertTrue(r["message"], key)

    def test_download_shows_the_video_in_the_library(self):
        self.assertEqual(self.result("download"), {"kind": "video", "title": "Video đã tải về Kho", "url": "/api/library/a1/file"})

    def test_transcript_returns_the_saved_cues_and_where_they_came_from(self):
        cues = [[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]]
        lib.save_cues("a1", "zh", cues, by="asr")
        r = self.result("transcript")
        self.assertEqual((r["kind"], r["lang"], r["lang_name"], r["by"], r["cues"]), ("cues", "zh", "Tiếng Trung (giản thể)", "nhận dạng giọng nói", cues))

    def test_translation_lists_every_language_next_to_the_source(self):
        lib.save_cues("a1", "zh", [[0.0, 2.0, "你好"]], by="asr")
        lib.save_translation("a1", "vi", "k", ["Xin chào"])
        lib.save_translation("a1", "en", "k", ["Hello"])
        r = self.result("translate")
        self.assertEqual(r["kind"], "translation")
        self.assertEqual(r["source"], [[0.0, 2.0, "你好"]])
        self.assertEqual({l["code"]: (l["name"], l["texts"]) for l in r["langs"]}, {"vi": ("Tiếng Việt", ["Xin chào"]), "en": ("Tiếng Anh", ["Hello"])})

    def test_product_is_the_long_video_even_when_a_newer_shorts_was_cut_from_it(self):
        """12/12/2026, người dùng: "xem kết quả Lưu thành phẩm vào Kho hiện đang bị Short ghi đè không xem video dài được"."""
        goc = lib.get_item("a1")
        tp = lambda ma, luc, **sp: {"id": ma, "key": f"local:{ma}", "url": "", "title": ma, "rel": f"{ma}.mp4", "ext": "mp4", "size": 1, "added_at": luc, "product": {"workflow": "W", "source_id": "a1", **sp}}
        dai, ngan, fb = tp("dai", "2026-12-12T14:23:40"), tp("ngan", "2026-12-12T14:24:18", kind="shorts", cha="dai"), tp("fb", "2026-12-12T14:25:00", kind="fb_ngan", cha="dai")
        lib._save_index([goc, dai, ngan, fb])
        self.assertEqual(self.result("product"), {"kind": "video", "title": "dai", "url": "/api/library/dai/file"})
        self.assertEqual(self.result("shorts")["url"], "/api/library/ngan/file")
        self.assertEqual(self.result("fbngan")["url"], "/api/library/fb/file")
        lib._save_index([goc, ngan])                                          # thành phẩm dài đã bị xoá: nói rõ, không đưa bản Shorts ra thay
        r = self.result("product")
        self.assertEqual(r["kind"], "empty")
        self.assertIn("Thành phẩm chính không còn", r["message"])

    def _tac_vu(self, files: dict | None = None) -> Path:
        """Tác vụ lồng tiếng giả của mục a1 (dấu flow trỏ tới nó) và thư mục tác vụ tạm."""
        from backend.shared.tac_vu import co_so_tac_vu
        jobs = Path(self._tmp.name) / "edit"
        jdir = jobs / "jobs" / "j1"
        jdir.mkdir(parents=True)
        p = mock.patch.object(xem_ket_qua_buoc, "THU_MUC_BIEN_TAP", jobs)
        p.start()
        self.addCleanup(p.stop)
        co_so_tac_vu._cac_tac_vu["j1"] = {"id": "j1", "kind": "dub", "files": files or {},
                                          "result": {"langs": [{"code": "vi", "name": "Tiếng Việt"}],
                                                     "translate": [{"code": "vi", "by": "DeepSeek (web chat) lỗi, một phần dịch bằng trình khác"}]}}
        self.addCleanup(co_so_tac_vu._cac_tac_vu.pop, "j1", None)
        lib.set_flow("a1", "done", job_id="j1")
        return jdir

    def test_old_runs_read_the_translation_back_from_the_job_subtitles(self):
        # Video dựng TRƯỚC khi có bản đã dùng: đọc lại .srt của tác vụ, xếp theo mốc lời gốc; dòng ghi công chèn thêm không trùng mốc nào nên bị bỏ
        lib.save_cues("a1", "zh", [[0.0, 2.0, "你好"], [3.25, 1.5, "再见"]], by="asr")
        jdir = self._tac_vu()
        (jdir / "vi.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nXin chào\n\n2\n00:01:00,000 --> 00:01:04,000\n"
                                     "Phim được thuyết minh bởi X\n\n3\n00:00:03,250 --> 00:00:04,750\nTạm biệt\n", encoding="utf-8")
        r = self.result("translate")
        self.assertEqual([(l["code"], l["texts"]) for l in r["langs"]], [("vi", ["Xin chào", "Tạm biệt"])])
        self.assertIn("DeepSeek (web chat) lỗi", r["langs"][0]["note"])

    def test_job_subtitles_that_do_not_match_the_source_are_not_shown(self):
        lib.save_cues("a1", "zh", [[0.0, 2.0, "你好"], [3.0, 2.0, "再见"], [6.0, 2.0, "好"]], by="asr")
        jdir = self._tac_vu()
        (jdir / "vi.srt").write_text("1\n00:00:09,000 --> 00:00:10,000\nKhác hẳn\n", encoding="utf-8")
        self.assertEqual(self.result("translate")["kind"], "empty")

    def test_voice_falls_back_to_the_audio_of_the_last_render(self):
        mp3 = Path(self._tmp.name) / "vi.mp3"
        mp3.write_bytes(b"mp3")
        self._tac_vu({"audio-vi": (str(mp3), "V.vi.mp3")})
        r = self.result("voice")
        self.assertEqual([(t["code"], t["url"]) for t in r["tracks"]], [("vi", "/api/dub/jobs/j1/files/audio-vi")])
        self.assertTrue(r["tracks"][0]["note"])
        lib.save_voice("a1", "vi", "k", mp3, None)                           # có bản lưu cạnh video thì chỉ hiện bản đó
        self.assertEqual([t["url"] for t in self.result("voice")["tracks"]], ["/api/library/a1/voice/vi"])

    def test_voice_lists_tracks_with_a_playable_url(self):
        mp3 = Path(self._tmp.name) / "x.mp3"
        mp3.write_bytes(b"mp3")
        lib.save_voice("a1", "vi", "k", mp3, None)
        r = self.result("voice")
        self.assertEqual((r["kind"], [(t["code"], t["url"]) for t in r["tracks"]]), ("audio", [("vi", "/api/library/a1/voice/vi")]))
        self.assertEqual(lib.get_voice_file("a1", "vi").read_bytes(), b"mp3")
        self.assertIsNone(lib.get_voice_file("a1", "../x"))
        self.assertIsNone(lib.get_voice_file("a1", "en"))

    def test_render_and_edit_point_to_the_saved_videos(self):
        mp4 = Path(self._tmp.name) / "v.mp4"
        mp4.write_bytes(b"mp4")
        key = "c" * 40
        self.assertTrue(lib.save_render("a1", "dub", key, mp4))
        self.assertTrue(lib.save_render("a1", "edit", key, mp4))
        self.assertEqual(self.result("render")["url"], "/api/library/a1/render/dub")
        self.assertEqual(self.result("edit")["url"], "/api/library/a1/render/edit")
        self.assertEqual(lib.get_render("a1", "dub", key).read_bytes(), b"mp4")
        self.assertIsNone(lib.get_render("a1", "dub", "d" * 40))             # sai khoá: không dùng
        self.assertIsNotNone(lib.get_render("a1", "dub"))                    # không truyền khoá: bản đang lưu để xem
        self.assertFalse(lib.save_render("a1", "dub", "../x", mp4))
        self.assertFalse(lib.save_render("a1", "xxx", key, mp4))

    def test_gender_summary_is_a_readable_table(self):
        lib.save_gender("a1", "k", {"gender": "Female", "f0": 212.5, "frames": 400, "sure": True})
        r = self.result("gender")
        self.assertEqual(r["kind"], "info")
        self.assertEqual(r["rows"][0], ["Giọng chủ đạo", "Nữ"])

    def test_route_returns_404_for_unknown_stage_or_item(self):
        with self.assertRaises(HTTPException) as cm:
            asyncio.run(route.api_library_stage_result("a1", "khong-co-buoc"))
        self.assertEqual(cm.exception.status_code, 404)
        with self.assertRaises(HTTPException) as cm:
            asyncio.run(route.api_library_stage_result("khong-co", "transcript"))
        self.assertEqual(cm.exception.status_code, 404)
        self.assertEqual(asyncio.run(route.api_library_stage_result("a1", "transcript"))["kind"], "empty")

    def test_file_routes_reject_missing_results(self):
        for call in (lambda: route.api_library_voice("a1", "vi"), lambda: route.api_library_render("a1", "dub", 0)):
            with self.assertRaises(HTTPException) as cm:
                asyncio.run(call())
            self.assertEqual(cm.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
