"""Lọc từ nhạy cảm với người xem dưới 18 tuổi trong tiêu đề, mô tả và hashtag (16/12/2026)."""
import unittest
from unittest import mock

from backend.ai.services import dich, loc_nhay_cam


def _ask(text):
    """Giả `chatgpt_web.ask`: trả (chữ, link cuộc trò chuyện)."""
    return (text, "https://chatgpt.com/c/x")


class TimVaLamSachTest(unittest.TestCase):
    def test_finds_vietnamese_and_english_words(self):
        self.assertEqual(set(loc_nhay_cam.tim("Trận chiến đẫm máu và cảnh nóng")), {"đẫm máu", "cảnh nóng"})
        self.assertEqual(loc_nhay_cam.tim("Cô gái SEXY nhất phố"), ["sexy"])
        self.assertIn("18+", loc_nhay_cam.tim("Phim 18+ hay nhất"))

    def test_ordinary_story_words_are_not_flagged(self):
        for chu in ("Lồng tiếng Việt: chàng trai báo thù cho gia đình", "Tiệm đĩa cũ của ông lão", "Kẻ gác xác đêm",
                    "Cô gái bị giết oan trở về trả thù", "Đánh bại kẻ thù", "Heroine mạnh nhất", "Lâm Tình Nhi xuyên không"):
            self.assertEqual(loc_nhay_cam.tim(chu), [], chu)

    def test_clean_replaces_or_removes_and_tidies(self):
        self.assertEqual(loc_nhay_cam.lam_sach("Trận chiến đẫm máu giữa hai phe"), "Trận chiến khốc liệt giữa hai phe")
        self.assertEqual(loc_nhay_cam.lam_sach("Đẫm máu, hai phe giao chiến"), "Khốc liệt, hai phe giao chiến")
        self.assertEqual(loc_nhay_cam.lam_sach("Cô gái sexy , nhà giàu"), "Cô gái, nhà giàu")
        self.assertEqual(loc_nhay_cam.lam_sach("Dòng 1 tự tử\n\nDòng 2", giu_dong=True), "Dòng 1 buông xuôi\n\nDòng 2")

    def test_clean_keeps_safe_text_verbatim(self):
        chu = "  Tên   bình thường  "
        self.assertEqual(loc_nhay_cam.lam_sach(chu), chu)

    def test_hashtags(self):
        for the in ("phimsex", "cảnhnóng", "canhnong", "khieudam", "nsfw", "phimnong", "SEXY"):
            self.assertTrue(loc_nhay_cam.hashtag_nhay_cam(the), the)
        for the in ("lồngtiếng", "longtieng", "dianhac", "đĩanhạc", "heroine", "phimhay", "xuyenkhong", "baothu", "chapter18"):
            self.assertFalse(loc_nhay_cam.hashtag_nhay_cam(the), the)

    def test_clean_hashtags_drops_sensitive_tags(self):
        self.assertEqual(dich.clean_hashtags(["phimhay", "#phimsex", "18+", "cảnh nóng", "xuyenkhong"]), ["phimhay", "xuyenkhong"])


class ComposeMetaDuoi18Test(unittest.TestCase):
    def test_prompts_carry_the_under_18_rule(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask('["Tên mới", "Mô tả.", ["phimhay"]]')) as ask:
            dich.compose_meta_chatgpt("原标题", "", [])
        prompt = ask.call_args[0][0]
        self.assertIn("UNDER 18", prompt)
        self.assertIn("safe for viewers under 18", prompt)

    def test_sensitive_answer_is_asked_again_once_and_the_clean_one_is_kept(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", side_effect=[
                 _ask('["Cảnh nóng của nữ sát thủ", "Trận chiến đẫm máu.", ["phimsex", "satthu"]]'),
                 _ask('["Bí mật của nữ sát thủ", "Trận chiến khốc liệt.", ["satthu"]]')]) as ask:
            t, d, tags = dich.compose_meta_chatgpt("原标题", "", [])
        self.assertEqual(ask.call_count, 2)
        self.assertIn("cảnh nóng", ask.call_args_list[1][0][0])
        self.assertEqual((t, d, tags), ("Bí mật của nữ sát thủ", "Trận chiến khốc liệt.", ["satthu"]))

    def test_still_sensitive_after_asking_again_is_cleaned_by_the_machine(self):
        same = '["Trận chiến đẫm máu ở làng", "Có cảnh tra tấn.", ["phimsex", "langque"]]'
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", side_effect=[_ask(same), _ask(same)]) as ask:
            t, d, tags = dich.compose_meta_chatgpt("原标题", "", [])
        self.assertEqual(ask.call_count, 2)
        self.assertEqual((t, d, tags), ("Trận chiến khốc liệt ở làng", "Có cảnh hành hạ.", ["langque"]))

    def test_safe_answer_is_not_asked_again(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", return_value=_ask('["Xuyên không thành chủ quán", "Mô tả."]')) as ask:
            dich.compose_meta_chatgpt("原标题", "", [])
        self.assertEqual(ask.call_count, 1)

    def test_movie_name_mode_is_also_checked(self):
        with mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=True), \
             mock.patch.object(dich.chatgpt_web, "ask", side_effect=[
                 _ask('["Đêm Đẫm Máu", "Cô gái trở về", "Mô tả.", []]'),
                 _ask('["Đêm Trở Về Làng", "Cô gái trở về", "Mô tả.", []]')]):
            t, _d, _tags = dich.compose_meta_chatgpt("原标题", "", [], ten_phim=True)
        self.assertEqual(t, "Đêm Trở Về Làng | Cô gái trở về")


if __name__ == "__main__":
    unittest.main()
