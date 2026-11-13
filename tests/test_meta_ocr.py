"""Meta AI đọc chữ trên ảnh (services/ai/meta_web.py `ocr_images`) và dự phòng trong `doc_chu._read_batches`: cdp giả, không mở trình duyệt, không gọi Meta AI thật."""

import json
import unittest
from pathlib import Path
from unittest import mock

from backend.services.ai import chat_web, meta_web as mw
from backend.services.phu_de import doc_chu

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 50


class ParseReplyTest(unittest.TestCase):
    def test_lines_before_done_are_read_by_strip_number(self):
        out, done = mw.parse_ocr_reply("1 | 你好朋友\n3 | 今天天气 / 很好\nDONE", 4)
        self.assertEqual((out, done), (["你好朋友", "", "今天天气 / 很好", ""], True))

    def test_the_prompt_echo_never_looks_like_an_answer_line(self):
        echo = chat_web.ocr_prompt(2, [4, 4], "Chinese", reply=mw.OCR_REPLY_LINES, note="")
        out, done = mw.parse_ocr_reply(echo, 8)
        self.assertEqual((out, done), ([""] * 8, False))                          # lời nhờ không có dòng "số | chữ" và không có dòng DONE đứng riêng

    def test_numbers_out_of_range_repeats_and_missing_done(self):
        out, done = mw.parse_ocr_reply("0 | sai\n9 | sai\n2 | a\n2 | b\nghi chu thua\n", 3)
        self.assertEqual((out, done), (["", "a b", ""], False))
        self.assertEqual(mw.parse_ocr_reply("DONE", 2), (["", ""], True))          # không dải nào có chữ vẫn là câu trả lời hợp lệ
        self.assertEqual(mw.parse_ocr_reply("2 | a\nDONE\n3 | sau DONE", 3), (["", "a", ""], True))   # dừng ở DONE

    def test_ocr_prompt_is_shared_with_deepseek_and_asks_for_plain_lines_for_meta(self):
        ds = chat_web.ocr_prompt(2, [4, 1])
        self.assertIn("JSON array", ds)
        self.assertIn("```json", ds)
        meta = chat_web.ocr_prompt(2, [4, 1], "Chinese", reply=mw.OCR_REPLY_LINES, note="")
        self.assertIn("no JSON", meta)
        self.assertNotIn("```json", meta)
        self.assertIn("numbered 1 to 5", meta)


class FakeMeta:
    """Trang Meta AI giả: ghi lại file đã đính, trả trạng thái ảnh thu nhỏ và các lần đọc chữ của trang theo kịch bản."""

    def __init__(self, thumbs_ok=True, pages=None):
        self.files: list = []
        self.existed: list = []
        self.thumbs_ok = thumbs_ok
        self.pages = list(pages or [])
        self.n_images = 0
        self.sent = False

    def eval(self, cdp, sid, expression, timeout=20):
        if "document.querySelectorAll('img')" in expression:
            return json.dumps({"thumbs": self.n_images if self.thumbs_ok else 0, "send": self.thumbs_ok})
        if "textarea').focus" in expression:
            return True
        if "b.click()" in expression:
            self.sent = True
            return True
        if "document.body.innerText" in expression:
            return self.pages.pop(0) if len(self.pages) > 1 else (self.pages[0] if self.pages else "")
        return None

    def call(self, method, params=None, session=None, timeout=None):
        if method == "DOM.getDocument":
            return {"root": {"nodeId": 1}}
        if method == "DOM.querySelector":
            return {"nodeId": 7}
        if method == "DOM.setFileInputFiles":
            self.files = list(params["files"])
            self.existed = [Path(f).is_file() for f in self.files]
            self.n_images = len(self.files)
        return {}


class OcrImagesTest(unittest.TestCase):
    def run_ocr(self, images, counts, fake, **kw):
        cdp = mock.Mock()
        cdp.call.side_effect = fake.call
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]
        with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat"), mock.patch.object(mw.chat_web, "_eval", fake.eval), \
                mock.patch.object(mw.time, "sleep", lambda s: None), mock.patch.object(mw.time, "time", now), mock.patch.object(mw, "_close_session"):
            return mw.ocr_images(images, "Chinese", counts, **kw)

    def test_attaches_every_image_sends_and_maps_lines_back_to_strips(self):
        fake = FakeMeta(pages=["(đang gõ)", "(đang gõ)", "1 | 你好\n2 | 再见\nDONE"])
        out = self.run_ocr([PNG, JPG], [2, 1], fake)
        self.assertEqual(out, ["你好", "再见", ""])
        self.assertEqual(len(fake.files), 2)
        self.assertTrue(fake.files[0].endswith(".png") and fake.files[1].endswith(".jpg"))
        self.assertTrue(all(fake.existed))                                           # file tạm có thật lúc đính
        self.assertTrue(fake.sent)

    def test_temp_files_are_removed_afterwards_even_on_error(self):
        fake = FakeMeta(thumbs_ok=False)
        with self.assertRaises(mw.MetaWebError):
            self.run_ocr([PNG], [1], fake)
        self.assertFalse(any(Path(f).exists() for f in fake.files))

    def test_upload_that_never_completes_is_a_clear_error(self):
        with self.assertRaises(mw.MetaWebError) as cm:
            self.run_ocr([PNG, JPG], [1, 1], FakeMeta(thumbs_ok=False))
        self.assertIn("chưa nhận xong 2 ảnh", str(cm.exception))

    def test_answer_without_done_is_not_accepted_as_complete(self):
        with self.assertRaises(mw.MetaWebError) as cm:
            self.run_ocr([PNG], [1], FakeMeta(pages=["1 | 你好"]))                       # có dòng nhưng chưa có DONE: chưa chắc đã trả xong
        self.assertIn("không trả lời đúng định dạng", str(cm.exception))

    def test_only_done_means_no_text_anywhere(self):
        self.assertEqual(self.run_ocr([PNG], [2], FakeMeta(pages=["x", "DONE"])), ["", ""])

    def test_limits_and_validation(self):
        self.assertEqual(mw.OCR_IMAGES_MAX, 10)                                      # Meta AI nhận tối đa 10 file mỗi tin
        with self.assertRaises(mw.MetaWebError):
            mw.ocr_images([PNG] * (mw.OCR_IMAGES_MAX + 1))
        with self.assertRaises(mw.MetaWebError):
            mw.ocr_images([PNG], "Chinese", [1, 1])
        with self.assertRaises(mw.MetaWebError):
            mw.ocr_images([b""], "Chinese", [1])
        self.assertEqual(mw.ocr_images([]), [])

    def test_cancel_check_is_called_and_its_error_goes_through(self):
        def huy():
            raise RuntimeError("Đã huỷ")
        with self.assertRaises(RuntimeError) as cm:
            self.run_ocr([PNG], [1], FakeMeta(), kiem_tra_huy=huy)
        self.assertEqual(str(cm.exception), "Đã huỷ")
        self.assertNotIsInstance(cm.exception, mw.MetaWebError)


def jpeg_dai(i: int) -> bytes:
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new("RGB", (64, 16), (i % 256, 40, 40)).save(buf, "JPEG")
    return buf.getvalue()


class MetaDuPhongTest(unittest.TestCase):
    """`doc_chu._read_batches`: DeepSeek lỗi thì gửi qua Meta AI (tuỳ chọn, tắt mặc định)."""

    def setUp(self):
        for p in (mock.patch.object(chat_web, "IMAGES_MAX", 8), mock.patch.object(doc_chu, "_meta_san_sang", return_value=True), mock.patch.object(chat_web, "reset_session"),
                  mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", False), mock.patch.object(doc_chu, "OCR_QWEN_THAY_GROK", False)):
            p.start()
            self.addCleanup(p.stop)
        self.ds_goi: list = []
        self.meta_goi: list = []

    def strips(self, n):
        return [jpeg_dai(i) for i in range(n)]

    def ds(self, hong=True):
        def fake(images, names, counts=None):
            self.ds_goi.append(list(counts))
            if hong:
                raise chat_web.WebChatError("Server busy")
            return ["ds"] * sum(counts)
        return fake

    def meta(self, hong=False):
        def fake(images, names, counts=None, kiem_tra_huy=None):
            self.meta_goi.append((len(images), list(counts)))
            if hong:
                raise mw.MetaWebError("Meta chậm")
            return ["meta"] * sum(counts)
        return fake

    def test_deepseek_failure_goes_to_meta_in_chunks_of_ten_after_fewer_attempts(self):
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds()), mock.patch.object(mw, "ocr_images", self.meta()):
            out = doc_chu._read_batches(self.strips(4 * 12), "zh", job, 0.0, 100.0)       # 48 dải = 12 ảnh = một lần hỏi 8 ảnh + một lần 4 ảnh (IMAGES_MAX 8)
        self.assertEqual(out, ["meta"] * 48)
        self.assertTrue(all(n <= mw.OCR_IMAGES_MAX for n, _ in self.meta_goi))
        self.assertEqual((job["read_failed"], job["read_meta"]), (0, 2))

    def test_deepseek_gets_only_the_reduced_number_of_attempts_when_meta_is_ready(self):
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds()), mock.patch.object(mw, "ocr_images", self.meta()):
            doc_chu._read_batches(self.strips(4 * 2), "zh", job, 0.0, 100.0)               # một lần hỏi 2 ảnh (không chia đôi được ít hơn)
        self.assertEqual(len(self.ds_goi), doc_chu.READ_ATTEMPTS_CO_META)                 # 2 lượt thử (lượt cuối chia đôi nhưng nửa đầu lỗi ngay nên chỉ một lần gọi), không phải 3 như khi không có Meta
        self.assertEqual(doc_chu.READ_ATTEMPTS_CO_META, 2)
        self.assertLess(doc_chu.READ_ATTEMPTS_CO_META, doc_chu.READ_ATTEMPTS)

    def test_after_two_deepseek_failures_the_rest_goes_straight_to_meta(self):
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds()), mock.patch.object(mw, "ocr_images", self.meta()):
            out = doc_chu._read_batches(self.strips(4 * 8 * 4), "zh", job, 0.0, 100.0)    # 4 lần hỏi 8 ảnh
        self.assertEqual(out, ["meta"] * (4 * 8 * 4))
        self.assertEqual(job["read_meta"], 4)
        n_ds = len(self.ds_goi)
        self.assertLessEqual(n_ds, 2 * (doc_chu.READ_ATTEMPTS_CO_META + 1))              # DeepSeek chỉ bị hỏi ở hai lần hỏi đầu; hai lần hỏi sau đi thẳng Meta AI
        self.assertEqual(doc_chu.META_THAY_SAU, 2)

    def test_deepseek_that_works_never_touches_meta(self):
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds(hong=False)), mock.patch.object(mw, "ocr_images", self.meta()):
            out = doc_chu._read_batches(self.strips(8), "zh", job, 0.0, 100.0)
        self.assertEqual(out, ["ds"] * 8)
        self.assertEqual((self.meta_goi, job["read_meta"]), ([], 0))

    def test_meta_also_failing_stops_with_the_last_error_like_deepseek_alone(self):
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds()), mock.patch.object(mw, "ocr_images", self.meta(hong=True)):
            with self.assertRaises(RuntimeError):                                           # hỏng liên tiếp READ_FAILS_MAX lần thì dừng với lỗi cuối (Meta)
                doc_chu._read_batches(self.strips(4 * 8 * 3), "zh", job, 0.0, 100.0)
        self.assertGreaterEqual(job["read_failed"], 1)

    def test_cancel_during_meta_is_not_swallowed(self):
        def huy(images, names, counts=None, kiem_tra_huy=None):
            raise RuntimeError("Đã huỷ")
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds()), mock.patch.object(mw, "ocr_images", huy):
            with self.assertRaises(RuntimeError) as cm:
                doc_chu._read_batches(self.strips(8), "zh", job, 0.0, 100.0)
        self.assertEqual(str(cm.exception), "Đã huỷ")

    def test_meta_result_is_saved_as_you_go_like_deepseek(self):
        store: dict = {}
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d))}
        job = {"stage": "", "percent": 0.0}
        with mock.patch.object(chat_web, "ocr_images", self.ds()), mock.patch.object(mw, "ocr_images", self.meta()):
            doc_chu._read_batches(self.strips(8), "zh", job, 0.0, 100.0, nho=nho)
        self.assertEqual(list(store.values()), [["meta"] * 8])

    def test_switched_off_by_default(self):
        self.assertFalse(doc_chu.OCR_META_DU_PHONG)                                         # Meta AI chậm: chỉ bật bằng OCR_META=1


if __name__ == "__main__":
    unittest.main()
