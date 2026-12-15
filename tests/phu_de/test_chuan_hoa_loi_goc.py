"""Hai lớp làm sạch lời gốc ĐỌC TỪ HÌNH (15/12/2026): lớp 1 bỏ chữ watermark lẫn vào phụ đề (`cau_lap.bo_chu_nen`, bằng mã), lớp 2 Claude chuẩn hoá
(`chuan_hoa_loi_goc`), cả hai nối trong `quy_trinh.gather_cues`. Lỗi thật: video fa7329206a1b ("Thân Xác Tự Lành ... Phần 1 - 1/3"), 1640/2629 dòng lời gốc dính
"4K超清漫剧3473 bilibili" nên các dòng của cùng một câu khác chữ, gộp câu lặp không nhận ra, bản dịch có 110 dòng tiếng Việt giống hệt dòng liền trước."""
import json
import unittest
from unittest import mock

from backend.ai.services import claude_code
from backend.phu_de.services import cau_lap, chuan_hoa_loi_goc as chl

NEN = "4K超清漫剧3473 bilibili"
CAU = ["我就说我怎么可能没有金手指", "临时有了六层修为", "跟我说这些", "这是月尘师叔的", "取过珠", "你要干什么", "他到底是谁", "快走",
       "师兄小心", "这里有埋伏", "我们中计了", "别慌", "先退出去", "来不及了", "那就拼了", "好大的胆子", "谁敢动我徒弟", "师父", "您怎么来了",
       "为师来晚了", "让你受苦了", "没事", "弟子还撑得住", "走"]


def video_co_nen() -> list:
    """Lời gốc giả theo đúng kiểu lỗi đã gặp: phần lớn dòng có chữ nền dính sau câu, máy đọc lệch vài chữ của chữ nền ở mỗi dòng."""
    duoi = ["4K超清漫剧3473 DiliDili", "4K超清漫剧3473 bilibili", "超清漫剧3473 iliDili", "4K超清浸剧3473 bilibili", "4K超清漫剧3473"]
    cues, t = [], 0.0
    for k, cau in enumerate(CAU * 2):
        cues.append([t, 1.5, cau + duoi[k % len(duoi)]])
        t += 2.0
    return cues


class BoChuNenTest(unittest.TestCase):
    def test_hoc_chu_nen_va_bo_khoi_dong(self):
        cues = video_co_nen()
        moi, tk = cau_lap.bo_chu_nen(cues)
        self.assertEqual(tk["chu_nen"], "超清漫剧")
        self.assertEqual([c[2] for c in moi], CAU * 2)
        self.assertEqual((tk["sua"], tk["bo"]), (len(cues), 0))
        self.assertEqual([c[:2] for c in moi], [c[:2] for c in cues])          # mốc giữ nguyên
        self.assertEqual(cues[0][2], CAU[0] + "4K超清漫剧3473 DiliDili")      # không sửa danh sách của bên gọi

    def test_dong_chi_co_chu_nen_bi_bo(self):
        cues = video_co_nen() + [[100.0, 1.0, NEN], [102.0, 1.0, "超清漫剧3473 川D山"]]
        moi, tk = cau_lap.bo_chu_nen(cues)
        self.assertEqual(tk["bo"], 2)
        self.assertEqual(len(moi), len(cues) - 2)

    def test_chu_that_sat_chu_nen_duoc_giu(self):
        """Chữ Hán đứng sát chữ nền mà không thuộc chữ nền ("青" của "修为青") không bị ăn theo; chữ nền đọc lệch một chữ ("浸剧") vẫn bỏ được."""
        chu_nen = set("超清漫剧")
        self.assertEqual(cau_lap.bo_chu_nen_dong("临时有了六层修为青漫剧3473 DiliDili", chu_nen), "临时有了六层修为青")
        self.assertEqual(cau_lap.bo_chu_nen_dong("你要干什么4K超清浸剧3473 bilibili", chu_nen), "你要干什么")
        self.assertEqual(cau_lap.bo_chu_nen_dong("超清漫剧3473 bilibili 快走", chu_nen), "快走")
        # các ca thật (fa7329206a1b): chữ thật ngay trước "4K" không bị ăn, logo đọc sai thành chữ Hán ở đuôi thì bỏ
        for goc, sach in (("我要5颗4K超清漫剧3473iliili", "我要5颗"), ("找个清静处4K超清漫剧3473i", "找个清静处"),
                          ("后来给我的九颗清心丹4K超清漫剧3473iliDili", "后来给我的九颗清心丹"), ("完好都值154K超清滑剧3473iliii", "完好都值15"),
                          ("师兄饶...命清漫剧3473DD川", "师兄饶...命"), ("取过珠漫剧3473川山", "取过珠"), ("可以明日午时4K超清漫剧3473山", "可以明日午时"),
                          ("跟柳眉有关4K超清漫剧3473D川D川", "跟柳眉有关"), ("往后就别想再进超清温刷3473", "往后就别想再进"),
                          ("一颗练气用的破境丹4频漫剧2473 bli", "一颗练气用的破境丹")):
            self.assertEqual(cau_lap.bo_chu_nen_dong(goc, chu_nen), sach, goc)

    def test_so_cua_chu_nen_bat_duoc_chu_nen_doc_nham(self):
        """Số của chữ nền ("3473", học từ dữ liệu) là bằng chứng thứ hai: bỏ được mẩu chữ nền đọc nhầm tới mức không còn đủ chữ nền (ca thật fa7329206a1b),
        mà không ăn chữ thật đứng trước."""
        self.assertEqual(cau_lap.hoc_so_nen([c[2] for c in video_co_nen()]), "3473")
        self.assertIsNone(cau_lap.hoc_so_nen(CAU + ["价格是3000", "给我500"]))
        for day, dung in (("3473", True), ("2343", True), ("12473", True), ("283474", True), ("34736", True), ("047", False), ("3000", False),
                          ("500", False), ("1000", False)):
            self.assertEqual(cau_lap.giong_so_nen(day, "3473"), dung, day)
        nen, so = "超清漫剧", "3473"
        for goc, sach in (("第一层十年寿元3473 DD", "第一层十年寿元"), ("你去...有八成3473ii", "你去...有八成"), ("彼此有个照应34736", "彼此有个照应"),
                          ("师兄别告我娘行吗4超有2343", "师兄别告我娘行吗"), ("东丹制符东器布阵清温283474", "东丹制符东器布阵"),
                          ("有没有更快的剧3473 Silibili", "有没有更快的"), ("就是拍卖场转卖魔俠的人K超消漫影", "就是拍卖场转卖魔俠的人"),
                          ("师徒不是主母4K超消漫展/3473 Lilibi", "师徒不是主母"), ("我还以为再见不到师弟爱剧3473 山山", "我还以为再见不到师弟爱"),
                          # chữ thật đứng trước không bị ăn: chữ lạ ngay trước chữ nền ("死"), chữ nền là chữ thật ("清毒", "两清"), số trong lời thoại
                          ("你若想死漫剧3473 DiliDili", "你若想死"), ("这不够买清毒4k超清漫剧3473iiii", "这不够买清毒"), ("钱货两清3473", "钱货两清"),
                          ("找个清静处4K超清漫剧3473i", "找个清静处"), ("师兄饶...命清漫剧3473DD川", "师兄饶...命"), ("灵矿还清漫剧3473iliDili", "灵矿还"),
                          ("玄冰玉起价500灵石4K超清漫剧3473bilibili", "玄冰玉起价500灵石"), ("余款不足2004K超清漫剧3473 iibi", "余款不足200")):
            self.assertEqual(cau_lap.bo_chu_nen_dong(goc, nen, so), sach, goc)
        self.assertEqual(cau_lap.bo_chu_nen_dong("第一层十年寿元3473 DD", nen), "第一层十年寿元3473 DD")   # không có số nền thì như trước

    def test_video_khong_co_chu_nen_khong_doi(self):
        cues = [[float(k), 1.0, c] for k, c in enumerate(CAU)] + [[30.0, 1.0, "OK"], [31.0, 1.0, "3473"]]
        moi, tk = cau_lap.bo_chu_nen(cues)
        self.assertIsNone(tk["chu_nen"])
        self.assertEqual(moi, cues)

    def test_chay_lai_khong_doi_them(self):
        moi, _ = cau_lap.bo_chu_nen(video_co_nen())
        lai, tk = cau_lap.bo_chu_nen(moi)
        self.assertEqual(lai, moi)
        self.assertEqual((tk["sua"], tk["bo"]), (0, 0))

    def test_sau_khi_bo_chu_nen_cau_lap_gop_duoc(self):
        """Lý do của cả lớp 1: một câu đọc hai lần với hai đuôi chữ nền khác nhau trước đây không gộp được."""
        cues = video_co_nen() + [[200.0, 0.5, "师兄小心4K超清漫剧3473 bilibili"], [200.6, 0.5, "师兄小心超清浸剧3473 川D山"]]
        self.assertEqual(cau_lap.gop_cau_lap(cues)[1], 0)
        moi, _ = cau_lap.bo_chu_nen(cues)
        self.assertEqual(cau_lap.gop_cau_lap(moi)[1], 1)


def tra_loi(*muc) -> str:
    return "```json\n" + json.dumps(list(muc), ensure_ascii=False) + "\n```"


class ChuanHoaTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(chl, "THU_LAI", 0)                                 # không nghỉ giữa các lần thử lại
        p.start()
        self.addCleanup(p.stop)
        self.cues = [[float(2 * k), 1.5, c] for k, c in enumerate(CAU)]

    def chay(self, *tra, nho=None, cues=None):
        goi = []

        def hoi(prompt, **kw):
            goi.append(prompt)
            r = tra[min(len(goi), len(tra)) - 1]
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(claude_code, "hoi", side_effect=hoi):
            out, st = chl.chuan_hoa(cues or self.cues, "zh", nho=nho)
        return out, st, goi

    def test_sua_loi_nhan_dang(self):
        out, st, goi = self.chay(tra_loi({"i": 1, "text": "临时有了六层修为"}, {"i": 0, "text": "我就说我怎么可能没有金手指啊"}))
        self.assertEqual(len(goi), 1)
        self.assertIn('"i": 0', goi[0])
        self.assertEqual(out[0][2], "我就说我怎么可能没有金手指啊")
        self.assertEqual(st["sua"], 1)                                            # dòng 1 không đổi: không tính
        self.assertTrue(st["xong"])

    def test_ban_sua_qua_khac_bi_bo(self):
        out, st, _ = self.chay(tra_loi({"i": 2, "text": "这是一句完全不同的很长很长的话"}))
        self.assertEqual(out[2][2], CAU[2])
        self.assertEqual(st["sua"], 0)

    def test_xoa_dong_nhieu_co_gioi_han(self):
        out, st, _ = self.chay(tra_loi(*({"i": k, "text": ""} for k in range(10))))
        self.assertLessEqual(st["bo"], int(0.15 * len(self.cues)))
        self.assertEqual(len(out), len(self.cues) - st["bo"])

    def test_dong_lap_chi_gop_khi_giong_va_gan(self):
        cues = [[0.0, 1.0, "师兄小心"], [1.2, 1.0, "师兄小"], [3.0, 1.0, "这里有埋伏"], [4.5, 1.0, "我们中计了"], [30.0, 1.0, "我们中计了啊"]]
        out, st, _ = self.chay(tra_loi({"i": 1, "lap": True}, {"i": 3, "lap": True}, {"i": 4, "lap": True}), cues=cues)
        self.assertEqual(st["lap"], 1)                                            # dòng 3 khác câu với dòng 2, dòng 4 cách quá xa
        self.assertEqual([c[2] for c in out[:2]], ["师兄小心", "师兄小心"])
        gon, bo = cau_lap.gop_cau_lap(out)
        self.assertEqual((bo, [c[2] for c in gon]), (1, ["师兄小心", "这里有埋伏", "我们中计了", "我们中计了啊"]))

    def test_het_luot_dung_ngay(self):
        cues = [[float(k), 0.5, CAU[k % len(CAU)]] for k in range(chl.LO * 3)]
        out, st, goi = self.chay(claude_code.ClaudeCodeHetLuot("hết hạn mức"), cues=cues)
        self.assertEqual(len(goi), 1)
        self.assertEqual((st["xong"], st["het_luot"]), (False, True))
        self.assertEqual(out, cues)

    def test_sai_dinh_dang_la_loi_lo(self):
        out, st, _ = self.chay("không phải JSON")
        self.assertFalse(st["xong"])
        self.assertEqual(st["loi"], 1)
        self.assertEqual(out, self.cues)

    def test_dung_lai_lo_da_luu(self):
        kho = {}
        nho = {"doc": lambda: dict(kho), "ghi": lambda d: kho.update(d)}
        lan1, _, goi1 = self.chay(tra_loi({"i": 0, "text": "我就说我怎么可能没有金手指啊"}), nho=nho)
        self.assertEqual(len(goi1), 1)
        self.assertEqual(len(kho), 1)
        lan2, st, goi2 = self.chay(RuntimeError("không được hỏi lại"), nho=nho)
        self.assertEqual(goi2, [])
        self.assertEqual(lan2, lan1)
        self.assertTrue(st["xong"])

    def test_doc_tra_loi(self):
        self.assertEqual(chl.doc_tra_loi(tra_loi({"i": 3, "text": "a"}, {"i": 4, "lap": True}, {"i": 99, "text": "ngoài lô"}), 0, 10), {3: "a", 4: True})
        self.assertEqual(chl.doc_tra_loi("[]", 0, 10), {})
        self.assertIsNone(chl.doc_tra_loi('[{"i": "1", "text": "a"}]', 0, 10))
        self.assertIsNone(chl.doc_tra_loi("xin chào", 0, 10))


class GatherCuesHaiLopTest(unittest.TestCase):
    """`gather_cues`: lời đọc từ hình qua lớp 1 → gộp → lớp 2 (Claude, chỉ dùng khi xong mọi lô); bản thô giữ ở `.cues-tho.json`, có dấu đã chuẩn hoá thì không hỏi lại."""

    def setUp(self):
        from backend.tu_dong_hoa.services import quy_trinh
        self.qt = quy_trinh
        self.tho = video_co_nen()
        self.da_luu = ("zh", [list(c) for c in self.tho])
        self.tho_luu, self.dau, self.goi = [], {}, []
        self.cp = {}
        ps = [
            mock.patch.object(quy_trinh, "_gather_cues_goc", side_effect=lambda *a, **k: (self.da_luu[1], "zh", self.by)),
            mock.patch.object(quy_trinh.lib, "cues_by", return_value="moc:ocr"),
            mock.patch.object(quy_trinh.lib, "get_cues", side_effect=lambda i: self.da_luu),
            mock.patch.object(quy_trinh.lib, "save_cues", side_effect=self._luu),
            mock.patch.object(quy_trinh.lib, "get_cues_tho", side_effect=lambda i: ("zh", self.tho_luu[0]) if self.tho_luu else None),
            mock.patch.object(quy_trinh.lib, "save_cues_tho", side_effect=lambda i, lang, c, by=None: self.tho_luu.append(c) or True),
            mock.patch.object(quy_trinh.lib, "get_chuan_hoa", side_effect=lambda i: self.dau or None),
            mock.patch.object(quy_trinh.lib, "danh_dau_chuan_hoa", side_effect=lambda i, c, info: self.dau.update(info, bam=quy_trinh.lib.bam_cues(c)) or True),
            mock.patch.object(quy_trinh.lib, "get_checkpoint", side_effect=lambda i, ten, khoa: dict(self.cp.get(khoa, {}))),
            mock.patch.object(quy_trinh.lib, "save_checkpoint", side_effect=lambda i, ten, khoa, d: self.cp.__setitem__(khoa, dict(d)) or True),
            mock.patch.object(quy_trinh.lib, "clear_checkpoint", side_effect=lambda i, ten: self.cp.clear()),
            mock.patch.object(quy_trinh.nguon_loi_goc, "chuan_hoa_claude_bat", side_effect=lambda: self.bat),
            mock.patch.object(chl, "san_sang", side_effect=lambda: self.san_sang),
            mock.patch.object(claude_code, "hoi", side_effect=self._hoi),
            mock.patch.object(chl, "THU_LAI", 0),
        ]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        self.by, self.bat, self.san_sang, self.tra = "saved", True, True, tra_loi({"i": 1, "text": "临时有了六层修为啊"})

    def _luu(self, item_id, lang, cues, by=None):
        self.da_luu = (lang, [list(c) for c in cues])
        return True

    def _hoi(self, prompt, **kw):
        self.goi.append(prompt)
        if isinstance(self.tra, Exception):
            raise self.tra
        return self.tra

    def chay(self, ghi=None):
        return self.qt.gather_cues({"id": "m1"}, "zh", ghi=ghi if ghi is not None else {"steps": []})

    def test_hai_lop_luu_ban_sach_giu_ban_tho_va_danh_dau(self):
        ghi = {"steps": []}
        cues, lang, by = self.chay(ghi)
        self.assertEqual((lang, by), ("zh", "saved"))
        self.assertEqual(len(cues), len(CAU) * 2)
        self.assertFalse(any("3473" in c[2] for c in cues))
        self.assertEqual(cues[1][2], "临时有了六层修为啊")                       # bản sửa của Claude
        self.assertEqual(self.da_luu[1], cues)                                   # lưu đè bản đã lưu
        self.assertEqual(self.tho_luu, [self.tho])                               # chữ máy đọc nguyên bản giữ ở bản thô
        self.assertEqual((self.dau["v"], self.dau["ai"]), (chl.PHIEN_BAN, "claude"))
        self.assertEqual(self.cp, {})                                            # xong thì xoá điểm dừng
        buoc = {b["key"]: b for b in ghi["steps"]}
        self.assertEqual(buoc["src:nen"]["status"], "done")
        self.assertEqual(buoc["src:chuan"]["status"], "done")
        # chạy lại: lời đã lưu là kết quả chuẩn hoá, không hỏi Claude, không đổi gì
        n = len(self.goi)
        lai, _, _ = self.chay()
        self.assertEqual(len(self.goi), n)
        self.assertEqual(lai, cues)

    def test_claude_loi_dung_lop_1_va_lan_sau_lam_tiep(self):
        self.tra = claude_code.ClaudeCodeLoi("mất kết nối")
        ghi = {"steps": []}
        cues, _, _ = self.chay(ghi)
        self.assertEqual([c[2] for c in cues], CAU * 2)                          # lớp 1 vẫn được dùng
        self.assertEqual(self.dau, {})
        self.assertEqual({b["key"]: b["status"] for b in ghi["steps"]}["src:chuan"], "error")
        self.tra = tra_loi({"i": 0, "text": "我就说我怎么可能没有金手指啊"})
        cues2, _, _ = self.chay()
        self.assertEqual(cues2[0][2], "我就说我怎么可能没有金手指啊")
        self.assertEqual(self.dau["v"], chl.PHIEN_BAN)
        self.assertEqual(self.tho_luu, [self.tho])                               # bản thô không bị ghi đè bằng bản đã qua lớp 1

    def test_tat_cong_tac_hoac_claude_chua_san_sang(self):
        self.bat = False
        cues, _, _ = self.chay()
        self.assertEqual(self.goi, [])
        self.assertEqual([c[2] for c in cues], CAU * 2)
        self.da_luu = ("zh", [list(c) for c in self.tho])
        self.bat, self.san_sang = True, False
        ghi = {"steps": []}
        self.chay(ghi)
        self.assertEqual(self.goi, [])
        self.assertEqual({b["key"]: b["status"] for b in ghi["steps"]}["src:chuan"], "skip")

    def test_nguon_nghe_khong_qua_hai_lop(self):
        """Lời do AI NGHE (Meta, Grok...) không có chữ nền in trên hình: chỉ gộp câu lặp như trước."""
        self.by = "meta"
        cues, _, _ = self.chay()
        self.assertEqual(self.goi, [])
        self.assertEqual(cues, self.tho)
        self.assertEqual(self.tho_luu, [])


if __name__ == "__main__":
    unittest.main()
