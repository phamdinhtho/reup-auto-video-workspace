"""Dịch đánh số: dòng bị AI dịch LỆCH (bản dịch của dòng sau đẩy lên dòng trước, rồi lặp một câu để khớp lại) được hỏi lại riêng (25/11/2026).
Đoạn thật của video 8d1d0d0f2c75, dòng 422-432 (đánh số lại 1-11)."""
import json
import unittest

from backend.ai.services import chatgpt_web, dich

NGUON = ["一颗稻种催熟出来", "至少能结4颗到10颗果子", "给他们两颗当工钱", "剩下的全归咱们", "他们省去了种植和被抢的风险", "拿到就能服下增加战力",
         "咱们坐在家里不用涉险", "自自收割大批极品道果", "这叫双赢", "林小友你这法子简直是夺天地之造化", "在大荒里"]
DUNG = ["Một viên Đạo Chủng sau khi thúc chín,", "ít nhất có thể kết ra 4 đến 10 quả.", "Cho họ hai quả làm tiền công,", "còn lại đều thuộc về chúng ta.",
        "Họ khỏi phải trồng, khỏi sợ bị cướp,", "nhận được là có thể ăn ngay để tăng chiến lực.", "Còn chúng ta chỉ cần ngồi nhà, không phải mạo hiểm,",
        "vẫn thu được cả đống Đạo Quả cực phẩm.", "Đó gọi là đôi bên cùng có lợi.", "Lâm tiểu hữu, cách này đúng là đoạt tạo hoá của trời đất!", "Ở Đại Hoang,"]
LECH = [DUNG[0], DUNG[1], DUNG[3], "còn lại tất cả đều thuộc về chúng ta.", DUNG[5], DUNG[6], DUNG[7], DUNG[8], DUNG[8], DUNG[10], DUNG[10]]


class LechDongTest(unittest.TestCase):
    def hoi_gia(self, lan_dau, lan_sau=None):
        """AI giả: lượt đầu trả `lan_dau` cho mọi dòng, các lượt sau trả `lan_sau` (mặc định bản đúng) cho đúng các dòng được hỏi lại."""
        lan_sau = lan_sau or DUNG
        self.prompts = []

        def hoi(prompt, done):
            self.prompts.append(prompt)
            dong = json.loads(prompt.split("JSON array to translate:\n", 1)[1])
            nguon = lan_dau if len(self.prompts) == 1 else lan_sau
            return json.dumps([[d[0], nguon[d[0] - 1]] for d in dong], ensure_ascii=False)
        return hoi

    def test_doan_lech_duoc_hoi_lai_va_sua_dung(self):
        kq = dich._dich_danh_so(self.hoi_gia(LECH), NGUON, "S", True, chatgpt_web.ChatGPTWebError, "ChatGPT")
        self.assertEqual([x["text"] for x in kq], DUNG)
        self.assertEqual(len(self.prompts), 2)
        self.assertIn("wrong line number", self.prompts[1])
        hoi_lai = [d[0] for d in json.loads(self.prompts[1].split("JSON array to translate:\n", 1)[1])]
        self.assertTrue({3, 4, 5, 6, 7, 8, 10}.issubset(hoi_lai), hoi_lai)            # mọi dòng mang bản dịch của dòng khác
        self.assertNotIn(1, hoi_lai)

    def test_ra_soat_khong_hoi_lai_dong_lech_giu_ban_nhap(self):
        kq = dich._dich_danh_so(self.hoi_gia(LECH), [{"src": s, "draft": d} for s, d in zip(NGUON, DUNG)], "S", False,
                                chatgpt_web.ChatGPTWebError, "ChatGPT")
        self.assertEqual(len(self.prompts), 1)
        self.assertIsNone(kq[7]["text"])                                               # dòng 8: bước rà lại giữ bản nháp
        self.assertEqual(kq[0]["text"], DUNG[0])

    def test_hai_cau_khac_nhau_cung_nghia_hoi_lai_van_vay_thi_nhan(self):
        nguon, ban = ["快走", "走吧", "后面有人"], ["Đi thôi!", "Đi thôi!", "Phía sau có người."]
        kq = dich._dich_danh_so(self.hoi_gia(ban, ban), nguon, "S", True, chatgpt_web.ChatGPTWebError, "ChatGPT")
        self.assertEqual([x["text"] for x in kq], ban)
        self.assertEqual(len(self.prompts), 2)                                         # hỏi lại đúng một lần, không lặp mãi, không báo lỗi

    def test_cam_than_lap_khong_hoi_lai(self):
        nguon, ban = ["哈哈哈", "哈哈", "好"], ["Ha ha ha!", "Ha ha ha!", "Được."]
        kq = dich._dich_danh_so(self.hoi_gia(ban), nguon, "S", True, chatgpt_web.ChatGPTWebError, "ChatGPT")
        self.assertEqual([x["text"] for x in kq], ban)
        self.assertEqual(len(self.prompts), 1)

    def test_dinh_dang_dong_cua_meta_grok_qwen_cung_duoc_kiem(self):
        self.prompts = []

        def hoi(prompt, done):
            self.prompts.append(prompt)
            dong = json.loads(prompt.split("JSON array to translate:\n", 1)[1])
            nguon = LECH if len(self.prompts) == 1 else DUNG
            return "\n".join(f"{d[0]} | {nguon[d[0] - 1]}" for d in dong)
        kq = dich._dich_danh_so(hoi, NGUON, "S", True, dich.DichWebLoi, "Meta AI", doc=dich.doc_dong_danh_so, duoi=dich.DUOI_DONG)
        self.assertEqual([x["text"] for x in kq], DUNG)


if __name__ == "__main__":
    unittest.main()
