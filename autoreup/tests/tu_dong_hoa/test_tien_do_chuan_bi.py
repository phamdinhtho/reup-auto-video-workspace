"""Tiến độ của phần máy tự làm TRƯỚC khi có tác vụ lồng tiếng (17/11/2026).

Người dùng: "bước 2 trích xuất lời thoại chưa show phần xử lý hệ thống sau khi Meta trích xuất xong", "nó đang chạy ngầm chứ không được show ra phải không", rồi
"hiện tại bước này đang làm gì mà treo hơi lâu" (thẻ "Viết lại tên và mô tả" ghi "Đang nhận dạng giọng nói và dịch tên..." suốt ~5 phút). Thật ra lúc đó máy đang
quét cả video 71 phút để dò vị trí phụ đề gốc (để che khi dựng), việc này không báo gì nên chữ tiến độ đứng yên ở câu cũ."""

import unittest
from unittest import mock

from backend.dung_video.models.tu_dong_chinh_sua import CoverSubs
from backend.giong_noi.services import long_tieng
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh

CUES = [[0.0, 1.5, "你好"], [2.0, 1.5, "再见"]]
ITEM = {"id": "a1", "platform": "Bilibili", "title": "标题", "description": "说明", "url": "https://www.bilibili.com/video/BV1", "duration": 30}


class DoViTriPhuDeTest(unittest.TestCase):
    """`_build_request`: dò vị trí phụ đề gốc là MỘT bước con có phần trăm, chữ tiến độ chung đổi theo từng việc, bước Viết lại tên ghi đang chạy khi chạy thật."""

    def _build(self, cua_so, da_do=True):
        chu: list = []
        pre = {"steps": [], "bao": chu.append}
        opts = WorkflowOptions(langs=["vi"], hard_subs=True, render=True, cut_outro=False, cover=CoverSubs(auto=True))
        thay_meta = {}

        def ten(*a, **k):                                               # lúc viết tên: bước con meta phải đang chạy
            thay_meta["luc_viet"] = {b["key"]: b["status"] for b in pre["steps"]}
            return ("Tiêu đề", "Mô tả", [])
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), \
                mock.patch.object(quy_trinh.lib, "save_meta_vi"), \
                mock.patch.object(quy_trinh, "_ten_theo_chuoi", side_effect=ten), \
                mock.patch.object(quy_trinh.che_phu_de, "da_do", return_value=da_do), \
                mock.patch.object(quy_trinh.che_phu_de, "cua_so_cho_muc", side_effect=cua_so):
            req, _ = quy_trinh._build_request(dict(ITEM), opts, None, CUES, "zh", "moc:meta", buoc_truoc=pre)
        return req, pre, chu, thay_meta

    def test_buoc_do_vi_tri_co_phan_tram_va_ket_qua(self):
        def cua_so(item, job, tien_do=None):
            tien_do(0.5)
            return [[0.0, 2.0, 0.8, 0.9], [2.0, 4.0, 0.8, 0.9]]
        req, pre, chu, thay_meta = self._build(cua_so)
        self.assertEqual(len(req.cover_subs.windows), 2)
        b = {x["key"]: x for x in pre["steps"]}
        self.assertEqual((b["phu-de-goc"]["status"], b["phu-de-goc"]["percent"]), ("done", 100))
        self.assertIn("2 đoạn che", b["phu-de-goc"]["detail"])
        self.assertIsNotNone(b["phu-de-goc"]["seconds"])
        self.assertIn("Đang dò vị trí phụ đề gốc từng lúc để che khi dựng video: 50%", chu)
        self.assertIn("Đang viết lại tên, mô tả và hashtag...", chu)
        self.assertEqual(thay_meta["luc_viet"]["meta"], "running", "thẻ Viết lại tên chỉ 'đang chạy' khi nó chạy thật")
        self.assertEqual(b["meta"]["status"], "done")
        self.assertEqual(sorted(b["meta"]), ["detail", "key", "name", "seconds", "started", "status"], "bản ghi bền giữ đúng dạng cũ")
        chia = quy_trinh._buoc_theo_cong_doan(pre["steps"])
        self.assertEqual([x["key"] for x in chia["transcript"]], ["phu-de-goc"], "đứng ở công đoạn Lời gốc, không làm công đoạn Dựng video 'xong' sớm")

    def test_khong_do_duoc_thi_ghi_che_dai_co_dinh(self):
        req, pre, _chu, _ = self._build(mock.Mock(side_effect=ValueError("ffmpeg hỏng")))
        b = {x["key"]: x for x in pre["steps"]}["phu-de-goc"]
        self.assertEqual(b["status"], "done")
        self.assertIn("dải cố định", b["detail"])
        self.assertIn("ffmpeg hỏng", b["detail"])
        self.assertFalse(req.cover_subs.windows)

    def test_chua_tung_do_thi_de_tac_vu_do_song_song_voi_dich(self):
        """14/12/2026: quét cả video mất 3,5 đến 8 phút mà chỉ bước dựng ở cuối cần kết quả, nên không được chặn bước dịch."""
        do = mock.Mock(side_effect=AssertionError("không được quét trước khi có tác vụ"))
        req, pre, chu, _ = self._build(do, da_do=False)
        do.assert_not_called()
        self.assertIsNone(req.cover_subs.windows)
        self.assertTrue(long_tieng._can_do_vi_tri(req, "a1"), "tác vụ phải tự dò")
        self.assertFalse(long_tieng._can_do_vi_tri(req, None), "nguồn không phải mục Kho: không có chỗ lưu, che bằng dải cố định")
        self.assertNotIn("phu-de-goc", [b["key"] for b in pre["steps"]])
        self.assertFalse([c for c in chu if "dò vị trí" in c])

    def test_khong_co_noi_ghi_thi_van_chay_nhu_cu(self):
        opts = WorkflowOptions(langs=["vi"], hard_subs=True, render=True, cut_outro=False, cover=CoverSubs(auto=True))
        with mock.patch.object(quy_trinh.lib, "source_path", return_value=("/x/a.mp4", "mp4")), \
                mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=("Tiêu đề", "Mô tả")), \
                mock.patch.object(quy_trinh.lib, "get_meta_tags", return_value=[]), \
                mock.patch.object(quy_trinh.che_phu_de, "da_do", return_value=True), \
                mock.patch.object(quy_trinh.che_phu_de, "cua_so_cho_muc", return_value=[[0.0, 2.0, 0.8, 0.9]]):
            req, _ = quy_trinh._build_request(dict(ITEM), opts, None, CUES, "zh", "moc:meta")
        self.assertEqual(len(req.cover_subs.windows), 1)


class KhoaGiaiDoanTest(unittest.TestCase):
    def test_moc_gio_co_gio_thu_hai_van_la_mot_giai_doan(self):
        a = long_tieng._khoa_giai_doan("Đang cắt mốc phụ đề in trên hình: 59:40 / 1:11:45, 1269 câu")
        b = long_tieng._khoa_giai_doan("Đang cắt mốc phụ đề in trên hình: 1:11:40 / 1:11:45, 1473 câu")
        self.assertEqual(a, b)
        self.assertEqual(long_tieng._khoa_giai_doan("đang dịch nháp 12/334 dòng"), long_tieng._khoa_giai_doan("đang dịch nháp 80/334 dòng"))


class CamXucChuTienDoTest(unittest.TestCase):
    """Gắn nhãn cảm xúc chạy trước khi dịch: chữ tiến độ CHUNG của tác vụ phải đổi (trước đó đứng ở "Đang chờ đến lượt...")."""

    def test_chu_tien_do_chung_doi_theo_buoc_gan_nhan(self):
        job = {"stage": "Đang chờ đến lượt...", "steps": []}
        thay: list = []

        def gan_nhan(texts, boi_canh, the_loai, check, progress, nho, dung_ai, cac_ai=None):
            progress("đang gắn nhãn cảm xúc 120/240 dòng", 0.5)
            thay.append(job["stage"])
            return ["binh_thuong"] * len(texts), {"nho": 0, "dau_cau": 0, "loi": 0}
        req = mock.Mock(emotion=True, genre=None)
        with mock.patch.object(long_tieng.cam_xuc, "gan_nhan", side_effect=gan_nhan), \
                mock.patch.object(long_tieng.cam_xuc, "ai_san_sang", return_value=["webchat"]), \
                mock.patch.object(long_tieng.chat_web, "enabled", return_value=True):
            long_tieng._buoc_cam_xuc(job, req, CUES, None, None, [], __import__("threading").Lock())
        self.assertEqual(thay, ["Đang gắn nhãn cảm xúc 120/240 dòng"])


if __name__ == "__main__":
    unittest.main()
