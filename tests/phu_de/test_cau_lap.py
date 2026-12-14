"""Câu lặp liền nhau trong lời gốc (25/11/2026): "ngoại trừ các biểu cảm như ha ha ha ha, thì các câu bình thường không được lặp lại cạnh nhau".
Dữ liệu lấy từ lời gốc thật của các video đã dịch (đọc qua API), xem docstring `backend/phu_de/services/cau_lap.py`."""
import unittest
from unittest import mock

from backend.phu_de.services import cau_lap


class CamThanTest(unittest.TestCase):
    def test_cam_than_duoc_nhan_ra(self):
        for chu in ("哈哈哈", "哈哈", "嗯", "啊啊啊", "Ha ha ha!", "Hahaha", "Ừm...", "Ôi!", "Hừ!", "Á!", "Hehe", "Ồ!"):
            self.assertTrue(cau_lap.la_cam_than(chu), chu)

    def test_cau_binh_thuong_khong_phai_cam_than(self):
        for chu in ("救命", "好吧", "这叫双赢", "Cứu mạng!", "Đúng, đúng!", "Thần lực! Trả lại cho ta!", "", "  "):
            self.assertFalse(cau_lap.la_cam_than(chu), chu)


class GiongNhauTest(unittest.TestCase):
    def test_cung_mot_cau(self):
        self.assertTrue(cau_lap.giong_nhau("反而会被这道符硬生生撕碎净化", "反而会被这道符硬生生撕碎净化"))
        self.assertTrue(cau_lap.giong_nhau("·怎么散", "怎么散"))                         # dấu câu, ký tự lạ không tính
        self.assertTrue(cau_lap.giong_nhau("列阵让", "列阵让道"))                        # OCR rơi một chữ ở một lần cắt
        self.assertTrue(cau_lap.giong_nhau("神力我的神力还给我", "神力我的神力还给戎"))   # đọc sai một chữ

    def test_khac_cau(self):
        self.assertFalse(cau_lap.giong_nhau("救命", "救命啊快来人救救我"))              # câu sau dài hơn hẳn: câu khác
        self.assertFalse(cau_lap.giong_nhau("这不纯纯的大善人吗", "善个屁"))
        self.assertFalse(cau_lap.giong_nhau("", ""))


class GopCauLapTest(unittest.TestCase):
    def test_mot_cau_phu_de_bi_cat_thanh_ba_dong(self):
        """2421f04fd80e, 0:20: cùng một câu phụ đề thành ba dòng 0,5 + 0,3 + 0,6 giây."""
        cues = [[19.0, 1.2, "大家都知道"], [20.3, 0.5, "反而会被这道符硬生生撕碎净化"], [20.8, 0.3, "反而会被这道符硬生生撕碎净化"],
                [21.7, 0.6, "反而会被这道符硬生生撕碎净化"], [22.5, 1.0, "帮修士恢复伤势和力气"]]
        gon, bo = cau_lap.gop_cau_lap(cues)
        self.assertEqual(bo, 2)
        self.assertEqual([c[2] for c in gon], ["大家都知道", "反而会被这道符硬生生撕碎净化", "帮修士恢复伤势和力气"])
        self.assertEqual(gon[1][0], 20.3)
        self.assertAlmostEqual(gon[1][0] + gon[1][1], 22.3)               # phủ tới hết dòng cuối của câu bị cắt

    def test_giu_chu_day_du_hon(self):
        gon, bo = cau_lap.gop_cau_lap([[1245.4, 0.4, "列阵让道"], [1245.8, 0.3, "列阵让"]])
        self.assertEqual((bo, [c[2] for c in gon]), (1, ["列阵让道"]))

    def test_cam_than_duoc_lap(self):
        cues = [[1.0, 0.5, "哈哈哈"], [1.5, 0.5, "哈哈哈"], [2.0, 0.4, "嗯"], [2.4, 0.4, "嗯"]]
        gon, bo = cau_lap.gop_cau_lap(cues)
        self.assertEqual((bo, len(gon)), (0, 4))

    def test_khoang_cach(self):
        sat = cau_lap.gop_cau_lap([[0.0, 1.0, "项将军"], [2.5, 1.0, "项将军"]])         # cách 1,5 giây: gộp
        self.assertEqual((sat[1], len(sat[0]), sat[0][0][1]), (1, 1, 3.5))
        xa = cau_lap.gop_cau_lap([[0.0, 1.0, "项将军"], [8.2, 0.8, "项将军"]])           # cách 7,2 giây (a78e302d76db): vẫn cạnh nhau, bỏ dòng sau
        self.assertEqual((xa[1], len(xa[0]), xa[0][0][1]), (1, 1, 1.0))
        rat_xa = cau_lap.gop_cau_lap([[0.0, 1.0, "项将军"], [30.0, 1.0, "项将军"]])      # nửa phút sau: không còn là "cạnh nhau"
        self.assertEqual((rat_xa[1], len(rat_xa[0])), (0, 2))

    def test_xep_theo_moc_truoc_khi_so(self):
        """Lời Meta AI có lúc hai dòng mốc đảo nhau (334ccbcbd119: 1120,6 rồi 1120,5); lồng tiếng xếp theo mốc nên ở đây cũng xếp."""
        gon, bo = cau_lap.gop_cau_lap([[1120.6, 0.8, "啊"], [1120.5, 1.4, "我来"], [1122.0, 1.0, "掉了"]])
        self.assertEqual(([c[2] for c in gon], bo), (["我来", "啊", "掉了"], 0))

    def test_gop_mot_lan_la_het_chay_lai_khong_gop_them(self):
        """Lỗi thật 14/12/2026 (tác vụ 4f7c7b825125): gộp lần hai trên lời đã lưu ra 2631 → 2629 dòng, quy trình tưởng lời gốc đổi nên dịch lại từ đầu."""
        cues = [[0.0, 0.4, "爆浪连续五息4K超清漫剧3473SiliDili"], [0.6, 0.4, "爆浪连续五息4K超清"], [1.2, 0.4, "爆浪连续五息4K超清漫剧3473"]]
        self.assertGreater(cau_lap._gop_mot_luot(cau_lap._gop_mot_luot(cues)[0])[1], 0, "ví dụ phải cần hơn một lượt")
        gon, bo = cau_lap.gop_cau_lap(cues)
        self.assertEqual((len(gon), bo), (1, 2))
        self.assertEqual(cau_lap.gop_cau_lap(gon), (gon, 0))

    def test_khong_doi_dau_vao_va_bo_dong_hong(self):
        cues = [[0.0, 1.0, "好吧"], [1.0, 1.0, "好吧"], ["x"]]
        cau_lap.gop_cau_lap(cues)
        self.assertEqual(cues[0], [0.0, 1.0, "好吧"])                                     # danh sách của bên gọi không bị sửa
        self.assertEqual(cau_lap.gop_cau_lap([]), ([], 0))
        self.assertEqual(cau_lap.gop_cau_lap(None), ([], 0))


# Đoạn dịch LỆCH thật của 8d1d0d0f2c75 (dòng 422-432): từ dòng 424 bản dịch bị đẩy lên một dòng, rồi "Đó gọi là đôi bên cùng có lợi." lặp để khớp lại
NGUON = {422: "一颗稻种催熟出来", 423: "至少能结4颗到10颗果子", 424: "给他们两颗当工钱", 425: "剩下的全归咱们", 426: "他们省去了种植和被抢的风险",
         427: "拿到就能服下增加战力", 428: "咱们坐在家里不用涉险", 429: "自自收割大批极品道果", 430: "这叫双赢", 431: "林小友你这法子简直是夺天地之造化", 432: "在大荒里"}
LECH = {422: "Một viên Đạo Chủng sau khi thúc chín,", 423: "ít nhất có thể kết ra 4 đến 10 quả.", 424: "còn lại đều thuộc về chúng ta.",
        425: "còn lại tất cả đều thuộc về chúng ta.", 426: "nhận được là có thể ăn ngay để tăng chiến lực.", 427: "Còn chúng ta chỉ cần ngồi nhà, không phải mạo hiểm,",
        428: "vẫn thu được cả đống Đạo Quả cực phẩm.", 429: "Đó gọi là đôi bên cùng có lợi.", 430: "Đó gọi là đôi bên cùng có lợi.", 431: "Ở Đại Hoang,", 432: "Ở Đại Hoang,"}


class NghiLechDongTest(unittest.TestCase):
    def test_doan_lech_that(self):
        nghi = cau_lap.nghi_lech_dong(NGUON, LECH)
        self.assertTrue({424, 425, 426, 427, 428, 429, 431}.issubset(nghi), nghi)   # mọi dòng mang bản dịch của dòng khác đều bị nghi
        self.assertNotIn(422, nghi)

    def test_nguon_cung_cau_hoac_cam_than_thi_khong_nghi(self):
        self.assertEqual(cau_lap.nghi_lech_dong({1: "列阵让道", 2: "列阵让"}, {1: "Dàn trận, tránh đường!", 2: "Dàn trận, tránh đường!"}), set())
        self.assertEqual(cau_lap.nghi_lech_dong({1: "哈哈哈", 2: "哈哈"}, {1: "Ha ha ha!", 2: "Ha ha ha!"}), set())
        self.assertEqual(cau_lap.nghi_lech_dong({1: "a", 2: "b"}, {1: "Một", 2: "Hai"}), set())


class GatherCuesGopTest(unittest.TestCase):
    """`quy_trinh.gather_cues` gộp câu lặp cho MỌI nguồn và lưu đè bản đã lưu để lời gốc, bản dịch, lồng tiếng cùng một danh sách dòng."""

    def setUp(self):
        from backend.tu_dong_hoa.services import quy_trinh
        self.qt = quy_trinh
        self.tho = [[4.0, 1.0, "这叫吞魔净煞符"], [7.1, 0.7, "这叫吞魔净煞符"], [7.8, 0.3, "这叫吞魔净煞符"], [9.0, 1.0, "帮修士恢复伤势和力气"]]

    def chay(self, da_luu, ghi=None):
        luu = []
        with mock.patch.object(self.qt, "_gather_cues_goc", return_value=(self.tho, "zh", "moc:ocr")), \
                mock.patch.object(self.qt.lib, "get_cues", return_value=da_luu), \
                mock.patch.object(self.qt.lib, "save_cues", side_effect=lambda *a, **k: luu.append((a, k)) or True):
            kq = self.qt.gather_cues({"id": "m1"}, "zh", **({"ghi": ghi} if ghi is not None else {}))
        return kq, luu

    def test_gop_va_luu_de_ban_da_luu(self):
        ghi = {"steps": []}
        (cues, lang, by), luu = self.chay(("zh", [list(c) for c in self.tho]), ghi)
        self.assertEqual([c[2] for c in cues], ["这叫吞魔净煞符", "帮修士恢复伤势和力气"])   # 7,1 và 7,8 cách dòng 4,0 hơn 2 giây: bỏ, không gộp
        self.assertEqual(cues[0][:2], [4.0, 1.0])
        self.assertEqual((lang, by), ("zh", "moc:ocr"))
        self.assertEqual(len(luu), 1)
        self.assertEqual(luu[0][0][0], "m1")
        self.assertEqual(luu[0][0][2], cues)                                           # không truyền `by`: giữ nguồn và nhãn cảm xúc đã ghi
        self.assertNotIn("by", luu[0][1])
        buoc = [b for b in ghi["steps"] if b.get("key") == "src:gop"]
        self.assertEqual(len(buoc), 1)
        self.assertIn("4 → 2 dòng", buoc[0]["detail"])

    def test_ban_da_luu_khac_thi_khong_luu_de(self):
        """Phụ đề YouTube chưa được lưu ở bước này; bản đã lưu là của nguồn khác thì không đụng."""
        (cues, _, _), luu = self.chay(("zh", [[0.0, 1.0, "khác"]]))
        self.assertEqual(len(cues), 2)
        self.assertEqual(luu, [])

    def test_khong_co_gi_de_gop_thi_tra_nguyen(self):
        self.tho = [[0.0, 1.0, "一"], [1.0, 1.0, "二"]]
        (cues, _, _), luu = self.chay(("zh", self.tho))
        self.assertIs(cues, self.tho)
        self.assertEqual(luu, [])


class XemBanDichTest(unittest.TestCase):
    def test_ghep_theo_thu_tu_da_xep_nhu_long_tieng(self):
        from backend.dung_video.services import xem_ket_qua_buoc as xem
        with mock.patch.object(xem.lib, "list_translations", return_value={"vi": ["Để tôi nào!", "Á!"]}), \
                mock.patch.object(xem.lib, "get_cues", return_value=("zh", [[1120.6, 0.8, "啊"], [1120.5, 1.4, "我来"]])), \
                mock.patch.object(xem, "_job_of", return_value=None):
            r = xem._translate({"id": "m1"})
        self.assertEqual([c[2] for c in r["source"]], ["我来", "啊"])


if __name__ == "__main__":
    unittest.main()
