"""Chuỗi nơi đọc chữ trên hình (doc_chu._read_batches): GROK chính (tin tới 100 ảnh) → DEEPSEEK phụ → META AI tuỳ chọn. Mọi nơi đều là hàm giả, không mở trình duyệt, không gọi AI thật."""

import io
import unittest
from unittest import mock

from backend.ai.services import chat_web, grok_web, meta_web
from backend.phu_de.services import doc_chu


def dai(i: int) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 16), (i % 256, 40, 40)).save(buf, "JPEG")
    return buf.getvalue()


class ChuoiTest(unittest.TestCase):
    def setUp(self):
        self.goi = {"grok": [], "deepseek": [], "meta": []}
        self.hong = {"grok": False, "deepseek": False, "meta": False}
        for p in (mock.patch.object(chat_web, "IMAGES_MAX", 8), mock.patch.object(grok_web, "OCR_IMAGES_MAX", 8), mock.patch.object(chat_web, "reset_session"),
                  mock.patch.object(doc_chu, "_grok_san_sang", return_value=True), mock.patch.object(doc_chu, "_meta_san_sang", return_value=False), mock.patch.object(doc_chu, "_qwen_san_sang", return_value=False),
                  mock.patch.object(chat_web, "enabled", return_value=True),
                  mock.patch.object(grok_web, "ocr_images", self.hoi("grok", grok_web.GrokWebError)),
                  mock.patch.object(chat_web, "ocr_images", self.hoi("deepseek", chat_web.WebChatError)),
                  mock.patch.object(meta_web, "ocr_images", self.hoi("meta", meta_web.MetaWebError))):
            p.start()
            self.addCleanup(p.stop)

    def hoi(self, ten, loi):
        def fake(images, names, counts=None, kiem_tra_huy=None):
            self.goi[ten].append((len(images), list(counts)))
            if self.hong[ten]:
                raise loi(f"{ten} lỗi")
            return [ten] * sum(counts)
        return fake

    def strips(self, n_anh: int) -> list:
        return [dai(i) for i in range(4 * n_anh)]

    def doc(self, n_anh: int, **kw) -> tuple:
        job = {"stage": "", "percent": 0.0}
        return doc_chu._read_batches(self.strips(n_anh), "zh", job, 0.0, 100.0, **kw), job

    def test_grok_is_the_primary_and_takes_a_big_message_that_deepseek_could_not(self):
        out, job = self.doc(6)                                                    # 6 ảnh > 4 ảnh/tin? Grok mock nhận tới 8 ảnh: một tin duy nhất
        self.assertEqual(out, ["grok"] * 24)
        self.assertEqual(self.goi["grok"], [(6, [4] * 6)])
        self.assertEqual((self.goi["deepseek"], self.goi["meta"]), ([], []))
        self.assertEqual((job["read_grok"], job["read_deepseek"], job["read_failed"]), (1, 0, 0))

    def test_group_size_follows_the_primary_provider(self):
        self.doc(20)
        self.assertEqual([n for n, _ in self.goi["grok"]], [8, 8, 4])             # Grok: nhóm 8 ảnh (đã giả lập trần), không phải 8 theo DeepSeek (cùng số trong test, nên đổi trần để phân biệt)
        with mock.patch.object(grok_web, "OCR_IMAGES_MAX", 100), mock.patch.object(chat_web, "IMAGES_MAX", 32):
            self.goi["grok"].clear()
            self.doc(40)
        self.assertEqual([n for n, _ in self.goi["grok"]], [40])                  # 40 ảnh = MỘT tin cho Grok; DeepSeek (32 ảnh/tin) sẽ phải hai tin

    def test_grok_failure_falls_back_to_deepseek_in_deepseek_sized_messages(self):
        self.hong["grok"] = True
        with mock.patch.object(grok_web, "OCR_IMAGES_MAX", 100):
            out, job = self.doc(20)                                               # một nhóm 20 ảnh gửi Grok hỏng, DeepSeek nhận tối đa 8 ảnh mỗi tin
        self.assertEqual(out, ["deepseek"] * 80)
        self.assertEqual(len(self.goi["grok"]), doc_chu.READ_ATTEMPTS_GROK)       # Grok chỉ thử 2 lần khi còn DeepSeek phía sau
        self.assertEqual([n for n, _ in self.goi["deepseek"]], [8, 8, 4])
        self.assertEqual((job["read_grok"], job["read_deepseek"], job["read_failed"]), (0, 1, 0))
        self.assertIn("Grok lỗi, đang gửi qua DeepSeek", job["stage"])

    def test_after_two_failed_groups_grok_is_skipped_for_the_rest_of_the_video(self):
        self.hong["grok"] = True
        out, job = self.doc(8 * 4)                                                # 4 nhóm 8 ảnh
        self.assertEqual(out, ["deepseek"] * (4 * 8 * 4))
        self.assertEqual(len(self.goi["grok"]), 2 * doc_chu.READ_ATTEMPTS_GROK)   # chỉ hai nhóm đầu hỏi Grok; hai nhóm sau đi thẳng DeepSeek
        self.assertEqual(job["read_deepseek"], 4)
        self.assertEqual(doc_chu.THAY_NOI_SAU, 2)

    def test_deepseek_is_the_last_resort_and_gets_the_full_attempts(self):
        self.hong["grok"] = self.hong["deepseek"] = True
        with self.assertRaises(RuntimeError):                                      # hỏng liên tiếp READ_FAILS_MAX lần hỏi thì dừng với lỗi cuối
            self.doc(8 * 3)
        self.assertEqual(len(self.goi["grok"]) // doc_chu.READ_ATTEMPTS_GROK, 2)
        self.assertEqual(len(self.goi["deepseek"]) // doc_chu.READ_ATTEMPTS, 2)   # nơi cuối thử đủ READ_ATTEMPTS lượt

    def test_deepseek_switched_off_means_grok_only(self):
        self.hong["grok"] = True
        with mock.patch.object(chat_web, "enabled", return_value=False):
            with self.assertRaises(RuntimeError):
                self.doc(8 * 3)
        self.assertEqual(self.goi["deepseek"], [])                                # người dùng đã tắt DeepSeek: không tự gọi nó

    def test_deepseek_only_when_grok_is_not_ready_is_the_old_behaviour(self):
        with mock.patch.object(doc_chu, "_grok_san_sang", return_value=False):
            out, job = self.doc(12)
        self.assertEqual(out, ["deepseek"] * 48)
        self.assertEqual(self.goi["grok"], [])
        self.assertEqual([n for n, _ in self.goi["deepseek"]], [8, 4])

    def test_meta_ai_is_the_last_when_enabled(self):
        self.hong["grok"] = self.hong["deepseek"] = True
        with mock.patch.object(doc_chu, "_meta_san_sang", return_value=True):
            out, job = self.doc(8)
        self.assertEqual(out, ["meta"] * 32)
        self.assertEqual((job["read_grok"], job["read_deepseek"], job["read_meta"], job["read_failed"]), (0, 0, 1, 0))
        self.assertEqual(len(self.goi["deepseek"]), doc_chu.READ_ATTEMPTS_CO_META - 1 + 1)   # DeepSeek còn Meta phía sau: tối đa 2 lượt (lượt cuối chia đôi nhưng nửa đầu lỗi ngay)

    def test_cancel_is_never_swallowed_by_any_provider(self):
        def huy(images, names, counts=None, kiem_tra_huy=None):
            raise RuntimeError("Đã huỷ")
        with mock.patch.object(grok_web, "ocr_images", huy):
            with self.assertRaises(RuntimeError) as cm:
                self.doc(2)
        self.assertEqual(str(cm.exception), "Đã huỷ")
        self.assertEqual(self.goi["deepseek"], [])

    def test_results_are_saved_as_you_go_whichever_provider_read_them(self):
        store: dict = {}
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d))}
        self.hong["grok"] = True
        self.doc(8, nho=nho)
        self.assertEqual(list(store.values()), [["deepseek"] * 32])

    def test_provider_availability_rules(self):
        with mock.patch.object(doc_chu, "_grok_san_sang", return_value=False), mock.patch.object(chat_web, "enabled", return_value=False):
            self.assertFalse(doc_chu.co_the_doc_chu())
        with mock.patch.object(doc_chu, "_grok_san_sang", return_value=True), mock.patch.object(chat_web, "enabled", return_value=False):
            self.assertTrue(doc_chu.co_the_doc_chu())                              # chỉ Grok cũng đủ để đọc chữ
        with mock.patch.object(doc_chu, "_grok_san_sang", return_value=False), mock.patch.object(chat_web, "enabled", return_value=True):
            self.assertTrue(doc_chu.co_the_doc_chu())

    def test_grok_is_on_by_default_but_meta_is_off(self):
        self.assertTrue(doc_chu.OCR_GROK_UU_TIEN)
        self.assertFalse(doc_chu.OCR_META_DU_PHONG)


class SanSangTest(unittest.TestCase):
    def test_grok_ready_needs_the_switch_and_a_logged_in_session(self):
        with mock.patch.object(grok_web, "da_dang_nhap", return_value=True), mock.patch.object(grok_web, "dang_het_luot", return_value=False):
            with mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", True):
                self.assertTrue(doc_chu._grok_san_sang())
            with mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", False):
                self.assertFalse(doc_chu._grok_san_sang())
        with mock.patch.object(grok_web, "da_dang_nhap", return_value=False), mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", True):
            self.assertFalse(doc_chu._grok_san_sang())

    def test_grok_dang_nghi_vi_het_luot_thi_khong_san_sang(self):
        with mock.patch.object(grok_web, "da_dang_nhap", return_value=True), mock.patch.object(doc_chu, "OCR_GROK_UU_TIEN", True), \
                mock.patch.object(grok_web, "dang_het_luot", return_value=True):
            self.assertFalse(doc_chu._grok_san_sang())


if __name__ == "__main__":
    unittest.main()
