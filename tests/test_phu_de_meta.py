"""Lời gốc bằng Meta AI (services/ai/meta_web.py: parse_lines, to_cues, ask_video; services/phu_de/phu_de_meta.py): không mở trình duyệt thật."""

import json
from pathlib import Path
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.services.phu_de import phu_de_meta as mt
from backend.services.ai import meta_web as mw

from tests.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase

ANSWER = """Hôm nay
Chuyển ngữ phụ đề video
3.3 | 中秋国庆小长假，假期人群实力排行， | Kỳ nghỉ dài Trung thu Quốc khánh,
[5.5] | 继续上班的， | Nhóm vẫn phải tiếp tục đi làm,
7.2s | 只有这种人群吧， | Chỉ có nhóm người này thôi nhỉ,
dòng thừa không đúng định dạng
start_seconds | original sentence | Vietnamese translation
0.5 | 大家好 | Xin chào
Hỏi Meta AI...
"""


class ParseTest(unittest.TestCase):
    def test_parses_lines_in_any_bracket_style_and_sorts_by_time(self):
        lines = mw.parse_lines(ANSWER)
        self.assertEqual([l[0] for l in lines], [0.5, 3.3, 5.5, 7.2])
        self.assertEqual(lines[1][1:], ("中秋国庆小长假，假期人群实力排行，", "Kỳ nghỉ dài Trung thu Quốc khánh,"))

    def test_the_prompt_echo_and_page_chrome_are_not_lines(self):
        self.assertEqual(mw.parse_lines("start_seconds | original sentence | Vietnamese translation\nTức thì"), [])
        self.assertEqual(mw.parse_lines(""), [])

    def test_cues_run_to_the_next_line_capped_and_the_last_to_the_end(self):
        cues = mw.to_cues([(0.5, "a", "x"), (3.3, "b", "y"), (30.0, "c", "z")], total=36.0)
        self.assertEqual([c[0] for c in cues], [0.5, 3.3, 30.0])
        self.assertEqual(cues[0][1], 2.8)
        self.assertEqual(cues[1][1], mw.to_cues([(3.3, "b", "y"), (30.0, "c", "z")])[0][1])
        self.assertEqual(cues[1][1], 8.0)                                  # câu dài khoảng lặng: trần 8 giây
        self.assertEqual(cues[2][1], 6.0)                                  # câu cuối tới hết video
        self.assertEqual(mw.to_cues([(1.0, "a", "x")])[0][1], 4.0)         # không biết tổng thì 4 giây

    def test_prompt_names_the_language(self):
        self.assertIn("simplified Chinese", mw.prompt_for("zh"))
        self.assertIn("the original language", mw.prompt_for(None))
        self.assertIn("start_seconds | original sentence", mw.prompt_for("zh"))


class FakeAskTest(unittest.TestCase):
    """ask_video với trang giả: chờ tải xong, gửi, chờ nút Gửi hiện lại và chữ đứng yên."""

    def run_ask(self, bodies, send_states):
        cdp = mock.Mock()
        cdp.call.side_effect = lambda m, *a, **k: {"root": {"nodeId": 1}} if m == "DOM.getDocument" else {"nodeId": 7} if m == "DOM.querySelector" else {}
        bodies, send_states = iter(bodies), iter(send_states)
        last = {"b": ""}

        def fake_eval(c, s, expr, timeout=20):
            if expr == mw._SEND_CLICK:
                return True
            if "aria-label" in expr and "disabled" in expr:
                return next(send_states, '{"disabled": false}')
            if "document.body.innerText" in expr:
                last["b"] = next(bodies, last["b"])
                return last["b"]
            return None
        clock = {"t": 0.0}
        with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat"), \
                mock.patch.object(mw.chat_web, "_eval", fake_eval), mock.patch.object(mw.time, "sleep", lambda s: clock.update(t=clock["t"] + s)), \
                mock.patch.object(mw.time, "time", lambda: clock["t"]):
            return mw.ask_video("x.mp4", "p", {})

    def test_waits_through_the_thinking_pause_and_returns_the_final_text(self):
        page = "\n".join(["Chuyển ngữ", "đang nghe lại"])
        done = page + "\n1.0 | 你好 | Xin chào\n3.0 | 再见 | Tạm biệt"
        bodies = ["", page] + [page] * 20 + [done] * 40          # lâu không có dòng nào, rồi mới có
        out = self.run_ask(bodies, ['{"disabled": true}', '{"disabled": false}'])
        self.assertIn("再见", out)

    def test_upload_never_finishing_is_a_clear_error(self):
        with self.assertRaises(mw.MetaWebError) as cm:
            self.run_ask(["x"], ['{"disabled": true}'] * 5000)
        self.assertIn("chưa nhận xong", str(cm.exception))


class StartJobTest(DubEnvCase):
    def setUp(self):
        super().setUp()
        self._p = [mock.patch.object(mw, "CONFIG_FILE", self.base / "metaweb.json"), mock.patch.object(mt, "THU_MUC_BIEN_TAP", self.base / "edit")]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        super().tearDown()

    def test_refused_when_not_logged_in(self):
        with self.assertRaises(HTTPException) as cm:
            mt.start_job("a1")
        self.assertEqual(cm.exception.status_code, 409)
        self.assertIn("Meta AI", cm.exception.detail)

    def login(self):
        mw._update_config(logged_in_at="2026-10-16T10:00:00")

    def test_unknown_item_is_404(self):
        self.login()
        with self.assertRaises(HTTPException) as cm:
            mt.start_job("khong-co")
        self.assertEqual(cm.exception.status_code, 404)

    @unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
    def test_job_returns_cues_from_the_answer(self):
        self.login()
        asked = {}

        def fake_ask(path, prompt, job):
            asked.update(path=path, prompt=prompt, exists=Path(path).is_file())
            return ANSWER
        with mock.patch.object(mw, "ask_video", fake_ask):
            job = self.wait_job(mt.start_job("a1", "zh")["id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        res = job["result"]
        self.assertEqual((res["lang"], res["by"]), ("zh", "meta"))
        self.assertEqual([c[0] for c in res["cues"]], [0.5, 3.3, 5.5, 7.2])
        self.assertEqual(res["vi"][0], "Xin chào")
        self.assertTrue(asked["exists"])
        self.assertIn("simplified Chinese", asked["prompt"])
        self.assertFalse(list((self.base / "edit" / "tmp").glob("*")), "phải dọn thư mục tạm")

    @unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
    def test_unusable_answer_and_meta_errors_become_job_errors(self):
        self.login()
        with mock.patch.object(mw, "ask_video", lambda *a: "Xin lỗi, tôi không nghe được video này."):
            job = self.wait_job(mt.start_job("a1")["id"])
        self.assertEqual(job["status"], "error")
        self.assertIn("không đúng định dạng", job["error"])
        with mock.patch.object(mw, "ask_video", side_effect=mw.MetaWebError("Meta AI chưa nhận xong file video")):
            job = self.wait_job(mt.start_job("a1")["id"])
        self.assertIn("chưa nhận xong", job["error"])


if __name__ == "__main__":
    unittest.main()
