"""Param xử lý riêng của từng video trong Kho (giọng đọc, thể loại dịch, phụ đề in trên hình): đè lên tuỳ chọn của form
và đi vào chữ ký công đoạn, nên trạng thái "cần làm lại" khớp với thứ video thật sự được chạy."""
import asyncio
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.models.kho import LibraryParams
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.kho_video.routes import kho as route
from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh

CUES = [[0.0, 1.0, "Hello everyone"], [1.0, 1.0, "Welcome back"]]
VOICES_BY = {"Female": {"vi": "vieneu:Trúc Ly"}, "Male": {"vi": "vieneu:Adam bựa"}}


def opts(**kw):
    return WorkflowOptions(langs=["vi"], **kw)


class EffectiveOptionsTest(unittest.TestCase):
    def test_no_param_keeps_the_form(self):
        o = opts(gender="Female", genre="phim")
        self.assertIs(quy_trinh.effective_options({"id": "a"}, o), o)

    def test_gender_pick_overrides_form_and_takes_the_matching_voices(self):
        o = opts(gender="Female", voices={"vi": "vieneu:Trúc Ly"}, voices_by=VOICES_BY, auto_gender=True)
        e = quy_trinh.effective_options({"id": "a", "gender": "Male"}, o)
        self.assertEqual((e.gender, e.auto_gender), ("Male", False))
        self.assertEqual(e.voices, {"vi": "vieneu:Adam bựa"})
        self.assertEqual(o.gender, "Female")                          # bản của form không bị sửa

    def test_gender_pick_without_voices_by_leaves_voices_to_the_server(self):
        e = quy_trinh.effective_options({"id": "a", "gender": "Male"}, opts(gender="Female", voices={"vi": "x"}))
        self.assertIsNone(e.voices)                                   # giọng của form thuộc giới tính kia

    def test_gender_pick_equal_to_the_form_keeps_its_voices(self):
        e = quy_trinh.effective_options({"id": "a", "gender": "Female"}, opts(gender="Female", voices={"vi": "x"}))
        self.assertEqual(e.voices, {"vi": "x"})

    def test_auto_pick_turns_detection_on(self):
        e = quy_trinh.effective_options({"id": "a", "gender": "auto"}, opts(auto_gender=False))
        self.assertTrue(e.auto_gender)

    def test_genre_and_hard_subs(self):
        e = quy_trinh.effective_options({"id": "a", "genre": "co_trang", "hard_subs": True, "hard_sub_lang": "zh"}, opts(genre="phim"))
        self.assertEqual((e.genre, e.hard_subs, e.hard_sub_lang), ("co_trang", True, "zh"))
        e = quy_trinh.effective_options({"id": "a", "hard_subs": True, "hard_sub_lang": "zh"}, opts(hard_sub_lang="en"))
        self.assertEqual(e.hard_sub_lang, "en")                       # form chọn rõ thì form thắng, như _build_request vốn làm


class SignatureTest(unittest.TestCase):
    def sigs(self, item, o=None):
        return chuan.signatures(item, quy_trinh.signature_options(item, o or opts()))

    def test_each_param_changes_only_the_stages_it_affects(self):
        base = {"id": "a", "size": 1}
        s0 = self.sigs(base)
        s_gender = self.sigs({**base, "gender": "Male"})
        self.assertEqual(s0["translate"], s_gender["translate"])      # đổi giọng không bắt dịch lại
        self.assertNotEqual(s0["voice"], s_gender["voice"])
        self.assertNotEqual(s0["render"], s_gender["render"])         # công đoạn sau theo dây chuyền
        s_genre = self.sigs({**base, "genre": "phim"})
        self.assertEqual(s0["transcript"], s_genre["transcript"])
        self.assertNotEqual(s0["translate"], s_genre["translate"])

    def test_source_language_set_on_the_video_changes_the_transcript(self):
        base = {"id": "a", "size": 1, "platform": "YouTube"}
        self.assertNotEqual(self.sigs(base)["transcript"], self.sigs({**base, "src_lang": "ja"})["transcript"])

    def test_platform_default_language_does_not_change_the_signature(self):
        base = {"id": "a", "size": 1}
        self.assertEqual(self.sigs({**base, "platform": "YouTube"})["transcript"], self.sigs({**base, "platform": "TikTok"})["transcript"])

    def test_two_videos_with_different_params_do_not_share_a_state(self):
        a, b = {"id": "a", "size": 1, "gender": "Male"}, {"id": "b", "size": 1, "gender": "Female"}
        o = opts()
        self.assertNotEqual(self.sigs(a, o)["voice"], self.sigs(b, o)["voice"])


class BuildRequestTest(unittest.TestCase):
    def _req(self, item, o):
        item = {"id": "a1", "platform": "Bilibili", "title": "T", "description": "D", "url": "https://x/", "duration": 30, **item}
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
             mock.patch.object(quy_trinh.lib, "get_cues", return_value=None), \
             mock.patch.object(quy_trinh, "_stt_ready", return_value=False), \
             mock.patch.object(quy_trinh, "_translate_meta", return_value=("Tiêu đề", "Mô tả", [])):
            return quy_trinh._build_request(item, o, cues=CUES, cues_lang="zh", cues_by="asr")

    def test_request_uses_the_video_param_not_the_form(self):
        req, _ = self._req({"gender": "Male", "genre": "phim"}, opts(gender="Female", genre="khac", voices_by=VOICES_BY))
        self.assertEqual((req.gender, req.genre), ("Male", "phim"))
        self.assertEqual(req.voices, {"vi": "vieneu:Adam bựa"})

    def test_request_without_param_follows_the_form(self):
        req, _ = self._req({}, opts(gender="Female", genre="khac"))
        self.assertEqual((req.gender, req.genre), ("Female", "khac"))


class StoreTest(unittest.TestCase):
    def test_params_are_stored_and_cleared(self):
        item = {"id": "p1", "platform": "Douyin"}
        with mock.patch.object(lib, "LIBRARY_ENABLED", True), mock.patch.object(lib, "_load_index", return_value=[item]), \
             mock.patch.object(lib, "_save_index"):
            self.assertTrue(lib.set_video_params("p1", {"gender": "Male", "genre": "phim"}))
            self.assertEqual((item["gender"], item["genre"]), ("Male", "phim"))
            self.assertTrue(lib.set_video_params("p1", {"gender": None, "genre": ""}))
            self.assertNotIn("gender", item)                          # trả về "theo form"
            self.assertNotIn("genre", item)

    def test_model_rejects_unknown_gender_and_bad_genre(self):
        with self.assertRaises(ValueError):
            LibraryParams(gender="Other")
        with self.assertRaises(ValueError):
            LibraryParams(genre="Bad Genre!")


class RouteTest(unittest.TestCase):
    def test_cannot_change_params_while_the_video_runs(self):
        item = {"id": "p1", "flow": {"status": "running"}}
        with mock.patch.object(route.lib, "require_library"), mock.patch.object(route.lib, "get_item", return_value=item):
            with self.assertRaises(HTTPException) as cm:
                asyncio.run(route.api_library_params("p1", LibraryParams(gender="Male")))
        self.assertEqual(cm.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
