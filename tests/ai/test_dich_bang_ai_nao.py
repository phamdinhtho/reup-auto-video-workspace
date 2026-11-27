"""Dịch nháp ghi rõ AI nào THẬT SỰ dịch từng lô (27/11/2026, người dùng: "hiển thị thêm dịch bằng AI nào"): dòng tiến độ "bằng <AI>" và
`translate_series(...)["theo_ai"]`. AI giả, không mở trình duyệt."""

import unittest
from unittest import mock

from backend.ai.services import chat_web, dich_dai


class DichBangAiNaoTest(unittest.TestCase):
    def chay(self, n, hong_tu=None):
        """Dịch `n` dòng với hai AI giả: "claude" dịch được tới khi `hong_tu` (số lần gọi) thì lỗi, "chatgpt" luôn dịch được."""
        goi = {"claude": 0}

        def hoi(t, batch, *a, **k):
            if t == "claude":
                goi["claude"] += 1
                if hong_tu is not None and goi["claude"] > hong_tu:
                    raise chat_web.WebChatError("Claude hết lượt")
            return [{"text": f"[{t}] {b}"} for b in batch]

        tien_do = []
        with mock.patch.object(dich_dai, "trinh_web_san_sang", return_value=["claude", "chatgpt"]), mock.patch.object(dich_dai, "_hoi_trinh", side_effect=hoi), \
                mock.patch.object(dich_dai, "BATCH", 10), mock.patch.object(dich_dai, "BATCH_TOI_THIEU", 10), mock.patch.object(dich_dai, "POLISH_ENABLED", False), \
                mock.patch.object(dich_dai, "RETRIES_DU_PHONG", 0), mock.patch.object(dich_dai, "ten_trinh", side_effect=lambda t: {"claude": "Claude", "chatgpt": "ChatGPT"}[t]):
            res = dich_dai.translate_series([f"câu {i}" for i in range(n)], "vi", progress=lambda text, f: tien_do.append(text))
        return res, tien_do

    def test_mot_ai_dich_het(self):
        res, tien_do = self.chay(20)
        self.assertEqual(res["theo_ai"], {"Claude": 20})
        self.assertIn("đang dịch nháp 0/20 dòng bằng Claude", tien_do)
        self.assertIn("đang dịch nháp 20/20 dòng bằng Claude", tien_do)

    def test_doi_ai_giua_chung_thi_ghi_ca_hai(self):
        res, tien_do = self.chay(30, hong_tu=1)
        self.assertEqual(res["theo_ai"], {"Claude": 10, "ChatGPT": 20})
        self.assertTrue(any(t.endswith("bằng ChatGPT") for t in tien_do))
        self.assertEqual(res["failed"], [])


if __name__ == "__main__":
    unittest.main()
