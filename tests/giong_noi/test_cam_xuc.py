"""Biểu cảm giọng đọc (bản thử, `DubJob.emotion`): bảng nhãn, lời nhờ DeepSeek, đọc kết quả theo số dòng, gắn nhãn theo lô có lưu từng lô, áp vào edge-tts và VieNeu,
chữ ký công đoạn, và chạy trọn tác vụ lồng tiếng (ffmpeg thật, giọng đọc, dịch và DeepSeek là bản giả; không đụng dữ liệu thật)."""

import array
import asyncio
from contextlib import ExitStack
import json
from pathlib import Path
import re
import tempfile
import unittest
import wave
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.ai.services import chat_web, chatgpt_web, dich, dich_dai, grok_web, loi_ai_web, meta_web, qwen_web
from backend.dung_video.services import quy_trinh_chuan
from backend.giong_noi.services import cam_xuc, giong_vieneu, long_tieng
from backend.kho_video.services import kho

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase, ff


class ThongSoTest(unittest.TestCase):
    def test_binh_thuong_va_nhan_la_khong_doi_gi(self):
        self.assertEqual(cam_xuc.cho_edge(None, 15), {"rate": "+15%", "volume": "+0%", "pitch": "+0Hz"})
        self.assertEqual(cam_xuc.cho_edge("binh_thuong", -10), {"rate": "-10%", "volume": "+0%", "pitch": "+0Hz"})
        self.assertEqual(cam_xuc.thong_so("khong_co_nhan_nay"), (0, 0.0, 0.0))
        self.assertEqual(cam_xuc.thong_so(None), (0, 0.0, 0.0))

    def test_moi_nhan_deu_la_tham_so_edge_tts_hop_le(self):
        """edge-tts từ chối sai dạng (`8%`, cao độ `+10%`): mọi nhãn, kể cả khi tốc độ gốc ở hai đầu, phải qua được bước kiểm tra của nó."""
        import edge_tts
        for ma in cam_xuc.NHAN:
            for goc in (-50, 0, 15, 50):
                edge_tts.Communicate("x", "vi-VN-HoaiMyNeural", **cam_xuc.cho_edge(ma, goc))

    def test_toc_do_ket_qua_giu_trong_khoang_cho_phep(self):
        self.assertEqual(cam_xuc.cho_edge("vui", 50)["rate"], "+50%")
        self.assertEqual(cam_xuc.cho_edge("buon", -50)["rate"], "-50%")

    def test_huong_thay_doi_dung_voi_y_nghia_cua_nhan(self):
        tc = {m: cam_xuc.thong_so(m) for m in cam_xuc.NHAN}
        self.assertGreater(tc["vui"][0], 0), self.assertGreater(tc["vui"][1], 0)            # nhanh hơn, cao hơn
        self.assertLess(tc["buon"][0], 0), self.assertLess(tc["buon"][1], 0)                # chậm hơn, trầm hơn
        self.assertGreater(tc["gian"][2], 0)                                                # to hơn
        self.assertGreater(tc["ngac_nhien"][1], tc["vui"][1])                               # cao độ vọt lên nhiều nhất
        self.assertLess(tc["thi_tham"][2], min(tc[m][2] for m in cam_xuc.NHAN if m != "thi_tham"))   # nhỏ nhất

    def test_cuong_do_nhan_moi_muc_thay_doi(self):
        with mock.patch.dict("os.environ", {"DUB_CAM_XUC_CUONG_DO": "0"}):
            self.assertTrue(all(cam_xuc.thong_so(m) == (0, 0.0, 0.0) for m in cam_xuc.NHAN))
        with mock.patch.dict("os.environ", {"DUB_CAM_XUC_CUONG_DO": "2"}):
            self.assertEqual(cam_xuc.thong_so("vui")[0], 16)
        with mock.patch.dict("os.environ", {"DUB_CAM_XUC_CUONG_DO": "rác"}):
            self.assertEqual(cam_xuc.thong_so("vui")[0], 8)                               # giá trị hỏng thì dùng mức mặc định

    def test_dem_chi_tinh_dong_khac_binh_thuong(self):
        self.assertEqual(cam_xuc.dem(["vui", "binh_thuong", "vui", None, "gian"]), {"vui": 2, "gian": 1})


class LoiNhoTest(unittest.TestCase):
    def test_lien_quan_toi_dung_cac_nhan_va_dong(self):
        p = cam_xuc.soan_prompt([(1, "你好"), (2, "你敢骗我？！")], "Phim cổ trang", "Review phim")
        for ma, t in cam_xuc.NHAN.items():
            self.assertIn(f"- {ma}: {t[1]}", p)
        self.assertIn("BỐI CẢNH VIDEO: Phim cổ trang", p)
        self.assertIn("THỂ LOẠI: Review phim", p)
        self.assertTrue(p.rstrip().endswith("1|你好\n2|你敢骗我？！"), "các dòng cần gắn nhãn đứng CUỐI lời nhờ")
        self.assertIn("Dòng cuối cùng ghi đúng chữ DONE", p)

    def test_so_dong_la_so_toan_video_khong_danh_lai_o_moi_lo(self):
        p = cam_xuc.soan_prompt([(121, "a"), (122, "b")])
        self.assertTrue(p.rstrip().endswith("121|a\n122|b"))

    def test_thieu_boi_canh_va_the_loai_van_co_cau_tra_loi(self):
        p = cam_xuc.soan_prompt([(1, "a")])
        self.assertIn("BỐI CẢNH VIDEO: Không có thông tin", p)
        self.assertIn("THỂ LOẠI: Không rõ", p)

    def test_chu_cua_video_co_dau_the_cung_khong_bi_the_lan_nua(self):
        p = cam_xuc.soan_prompt([(1, "ghi {danh_sach_dong} vào đây")], "bối cảnh {the_loai}", "{nhan}")
        self.assertIn("1|ghi {danh_sach_dong} vào đây", p)
        self.assertIn("BỐI CẢNH VIDEO: bối cảnh {the_loai}", p)
        self.assertIn("THỂ LOẠI: {nhan}", p)

    def test_dong_nhieu_khoang_trang_va_xuong_dong_duoc_gon_lai(self):
        p = cam_xuc.soan_prompt([(1, "một\n  hai\t\tba")])
        self.assertTrue(p.rstrip().endswith("1|một hai ba"))


class DocNhanTest(unittest.TestCase):
    def test_moi_dong_mot_ket_qua(self):
        self.assertEqual(cam_xuc.doc_nhan("1|binh_thuong\n2|gian\n3|buon\nDONE", 1, 3), {1: "binh_thuong", 2: "gian", 3: "buon"})

    def test_trang_chat_don_cac_dong_thanh_mot_doan_van_doc_duoc(self):
        self.assertEqual(cam_xuc.doc_nhan("1|vui 2|so\r\n3 | thi_tham\t4|nhan_manh", 1, 4), {1: "vui", 2: "so", 3: "thi_tham", 4: "nhan_manh"})

    def test_chi_nhan_dung_nhan_va_dung_khoang_so(self):
        got = cam_xuc.doc_nhan("1|vui\n2|nhan_la\n99|gian\n0|buon\n3|Ngac_Nhien", 1, 3)
        self.assertEqual(got, {1: "vui", 3: "ngac_nhien"})                                 # nhãn lạ, số ngoài lô bị bỏ; chữ hoa được chấp nhận

    def test_so_xuat_hien_lai_thi_giu_lan_dau(self):
        self.assertEqual(cam_xuc.doc_nhan("1|vui\n1|buon", 1, 1), {1: "vui"})

    def test_chu_khac_trong_cau_tra_loi_khong_lam_hong_ket_qua(self):
        self.assertEqual(cam_xuc.doc_nhan("Dưới đây là kết quả:\n```\n1|gian\n2|vui\n```\nDONE", 1, 2), {1: "gian", 2: "vui"})
        self.assertEqual(cam_xuc.doc_nhan("", 1, 2), {})
        self.assertEqual(cam_xuc.doc_nhan(None, 1, 2), {})

    def test_xong_khi_co_done_hoac_du_so_dong(self):
        xong = cam_xuc._done_cho([(1, "a"), (2, "b")], theo_dong=False)
        self.assertTrue(xong("1|vui\n2|buon"))
        self.assertFalse(xong("1|vui"))
        self.assertTrue(xong("1|vui\nDONE"))                                                # AI bỏ sót dòng nhưng đã báo xong thì khỏi chờ hết giờ
        theo_trang = cam_xuc._done_cho([(so, "x") for so in range(1, 11)], theo_dong=True)
        self.assertFalse(theo_trang("1|vui\nDONE"), "AI đọc chữ của trang: DONE có thể là của tin vừa gửi")
        self.assertTrue(theo_trang(" ".join(f"{so}|vui" for so in range(1, 10))), "thiếu tới 10% số dòng vẫn nhận (`dich.du_de_nhan`)")

    def test_bo_cuoi_bo_ket_qua_doc_duoc_sau_cung(self):
        """Câu trả lời bị bỏ dở: kết quả cuối có thể là nhãn bị cắt mà vẫn trùng nhãn ngắn hơn (ví dụ "so" của "so_..."), nên bỏ."""
        self.assertEqual(cam_xuc.doc_nhan("1|vui 2|buon 3|so", 1, 3, bo_cuoi=True), {1: "vui", 2: "buon"})
        self.assertEqual(cam_xuc.doc_nhan("1|vui 2|buon 3|binh_th", 1, 3, bo_cuoi=True), {1: "vui"}, "nhãn cụt không đọc được thì bỏ kết quả đúng cuối cùng")
        self.assertEqual(cam_xuc.doc_nhan("", 1, 3, bo_cuoi=True), {})


class DauCauTest(unittest.TestCase):
    def test_doan_theo_dau_cau_cuoi_dong(self):
        d = cam_xuc.doan_theo_dau_cau
        self.assertEqual(d("Anh dám lừa tôi sao?!"), "ngac_nhien")
        self.assertEqual(d("你敢骗我？！"), "ngac_nhien")
        self.assertEqual(d("Thật tuyệt vời!"), "vui")
        self.assertEqual(d("Thật tuyệt vời！"), "vui")
        self.assertEqual(d("Không thể nào!!"), "nhan_manh")
        self.assertEqual(d("Cô ấy đã đi rồi..."), "buon")
        self.assertEqual(d("她已经走了……"), "buon")
        self.assertEqual(d("Chuyện này là thế nào?"), "binh_thuong")
        self.assertEqual(d("Bình thường thôi."), "binh_thuong")
        self.assertEqual(d("Anh nói \"được rồi!\""), "vui")                                 # dấu nháy đóng ở cuối không che mất dấu cảm thán
        self.assertEqual(d(""), "binh_thuong")
        self.assertEqual(d(None), "binh_thuong")


class GanNhanTest(unittest.TestCase):
    def dong_trong_prompt(self, prompt: str) -> list:
        """Số dòng trong phần "CÁC DÒNG CẦN GẮN NHÃN" của lời nhờ (không tính ví dụ)."""
        return [int(m.group(1)) for m in re.finditer(r"(?m)^(\d+)\|", prompt.split("CÁC DÒNG CẦN GẮN NHÃN")[1])]

    def chay(self, texts, ask, **kw):
        asked: list = []

        def fake_ask(prompt, done, timeout=240, images=None):
            asked.append(prompt)
            return ask(len(asked), prompt)
        with ExitStack() as st:
            st.enter_context(mock.patch.object(chat_web, "ask", fake_ask))
            st.enter_context(mock.patch.object(chat_web, "reset_session"))
            st.enter_context(mock.patch.object(dich_dai, "RETRY_PAUSE", 0))
            out, stats = cam_xuc.gan_nhan(texts, **kw)
        return out, stats, asked

    def tra_loi_theo_so(self, nhan_cua_so):
        def ask(n, prompt):
            return "\n".join(f"{so}|{nhan_cua_so(so)}" for so in self.dong_trong_prompt(prompt)) + "\nDONE"
        return ask

    def test_danh_so_toan_video_chia_lo_va_ghep_dung_thu_tu(self):
        n = cam_xuc.CHUNK * 2 + 7
        out, stats, asked = self.chay([f"dòng {i}" for i in range(n)], self.tra_loi_theo_so(lambda so: "vui" if so % 10 == 0 else "binh_thuong"))
        self.assertEqual(len(asked), 3)
        self.assertEqual(self.dong_trong_prompt(asked[1])[0], cam_xuc.CHUNK + 1, "lô thứ hai tiếp số của lô đầu, không đánh lại từ 1")
        self.assertEqual(len(out), n)
        self.assertEqual(out[9], "vui")                                                     # dòng số 10
        self.assertEqual(out[0], "binh_thuong")
        self.assertEqual(stats["ai"], n)
        self.assertEqual((stats["nho"], stats["dau_cau"], stats["loi"], stats["dung"]), (0, 0, 0, False))

    def test_bao_tien_do_den_het(self):
        got: list = []
        self.chay([f"d{i}" for i in range(cam_xuc.CHUNK + 5)], self.tra_loi_theo_so(lambda so: "binh_thuong"), progress=lambda t, f: got.append(f))
        self.assertEqual(got[-1], 1.0)
        self.assertEqual(got, sorted(got))

    def test_dong_bi_bo_sot_la_binh_thuong(self):
        def ask(n, prompt):
            return "\n".join(f"{so}|gian" for so in self.dong_trong_prompt(prompt)[:9]) + "\nDONE"      # 9/10 dòng: đủ ngưỡng
        out, stats, asked = self.chay([f"d{i}" for i in range(10)], ask)
        self.assertEqual(out, ["gian"] * 9 + ["binh_thuong"])
        self.assertEqual(len(asked), 1)

    def test_tra_loi_qua_thieu_thi_hoi_lai_cung_lo(self):
        def ask(n, prompt):
            ds = self.dong_trong_prompt(prompt)
            return "\n".join(f"{so}|buon" for so in (ds[:3] if n == 1 else ds)) + "\nDONE"            # lần đầu 3/10 dòng: sai định dạng
        out, stats, asked = self.chay([f"d{i}" for i in range(10)], ask)
        self.assertEqual(len(asked), 2)
        self.assertEqual(out, ["buon"] * 10)
        self.assertEqual((stats["ai"], stats["dau_cau"]), (10, 0))

    def test_hong_hai_lo_lien_tiep_thi_dung_hoi_va_doan_theo_dau_cau(self):
        n = cam_xuc.CHUNK * 3
        texts = [f"dòng {i}!" for i in range(n)]

        def ask(k, prompt):
            raise chat_web.WebChatError("trang chat lỗi")
        out, stats, asked = self.chay(texts, ask)
        self.assertEqual(len(asked), 2 * (dich_dai.DRAFT_RETRIES + 1), "lô thứ ba không còn được hỏi")
        self.assertEqual((stats["loi"], stats["dung"], stats["dau_cau"], stats["ai"]), (2, True, n, 0))
        self.assertEqual(out, ["vui"] * n)                                                  # dấu `!` cuối dòng

    def test_lo_hong_le_thi_lo_sau_van_duoc_hoi(self):
        n = cam_xuc.CHUNK * 2

        def ask(k, prompt):
            ds = self.dong_trong_prompt(prompt)
            if ds[0] == 1:
                raise chat_web.WebChatError("lỗi")
            return "\n".join(f"{so}|so" for so in ds) + "\nDONE"
        out, stats, asked = self.chay([f"d{i}" for i in range(n)], ask)
        self.assertEqual((stats["loi"], stats["dung"], stats["ai"], stats["dau_cau"]), (1, False, cam_xuc.CHUNK, cam_xuc.CHUNK))
        self.assertEqual(out[:cam_xuc.CHUNK], ["binh_thuong"] * cam_xuc.CHUNK)
        self.assertEqual(out[cam_xuc.CHUNK:], ["so"] * cam_xuc.CHUNK)

    def test_xong_mot_lo_la_luu_ngay_va_chay_lai_khong_hoi_nua(self):
        """Làm đến đâu lưu đến đó: mỗi lô lưu ngay khi xong, lần chạy lại dùng bản đã lưu."""
        n = cam_xuc.CHUNK * 2 + 3
        texts = [f"d{i}" for i in range(n)]
        store: dict = {}
        saves: list = []
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d), saves.append(len(d)))}
        ask = self.tra_loi_theo_so(lambda so: "vui" if so % 2 else "gian")
        out1, st1, asked1 = self.chay(texts, ask, nho=nho)
        self.assertEqual(saves, [1, 2, 3])
        out2, st2, asked2 = self.chay(texts, ask, nho=nho)
        self.assertEqual(asked2, [], "lô đã gắn nhãn thì không hỏi lại")
        self.assertEqual(out2, out1)
        self.assertEqual((st2["nho"], st2["ai"]), (n, 0))

    def test_ban_luu_sai_dang_thi_bo_va_hoi_lai(self):
        texts = [f"d{i}" for i in range(5)]
        store: dict = {}
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d))}
        self.chay(texts, self.tra_loi_theo_so(lambda so: "vui"), nho=nho)
        (ma,) = store.keys()
        for hong in (["vui"] * 4, ["vui"] * 4 + ["nhan_la"], "không phải danh sách", None):
            store[ma] = hong
            out, stats, asked = self.chay(texts, self.tra_loi_theo_so(lambda so: "gian"), nho=nho)
            self.assertEqual(len(asked), 1, f"bản lưu hỏng {hong!r} phải được hỏi lại")
            self.assertEqual(out, ["gian"] * 5)

    def test_doi_boi_canh_hoac_chu_thi_khong_dung_lai_ban_cu(self):
        texts = ["a", "b"]
        store: dict = {}
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d))}
        ask = self.tra_loi_theo_so(lambda so: "vui")
        self.chay(texts, ask, boi_canh="A", nho=nho)
        _, _, asked = self.chay(texts, ask, boi_canh="B", nho=nho)
        self.assertEqual(len(asked), 1)
        _, _, asked = self.chay(["a", "khác"], ask, boi_canh="B", nho=nho)
        self.assertEqual(len(asked), 1)

    def test_loi_doc_hoac_ghi_ban_luu_khong_lam_hong_viec(self):
        def hong(*a):
            raise OSError("đĩa đầy")
        out, stats, asked = self.chay(["a", "b"], self.tra_loi_theo_so(lambda so: "buon"), nho={"doc": hong, "ghi": hong})
        self.assertEqual(out, ["buon", "buon"])

    def test_khong_dung_ai_thi_khong_hoi_va_doan_theo_dau_cau(self):
        out, stats, asked = self.chay(["xong rồi!", "thôi..."], lambda n, p: self.fail("không được hỏi AI"), dung_ai=False)
        self.assertEqual(out, ["vui", "buon"])
        self.assertEqual((stats["dau_cau"], stats["ai"], stats["loi"]), (2, 0, 0))

    def test_huy_thi_ngat_ngay(self):
        def huy():
            raise RuntimeError("Đã huỷ")
        with self.assertRaises(RuntimeError):
            self.chay(["a"], lambda n, p: self.fail("đã huỷ thì không hỏi"), check=huy)

    def test_khong_co_dong_nao(self):
        out, stats, asked = self.chay([], lambda n, p: self.fail("không có gì để hỏi"))
        self.assertEqual((out, asked), ([], []))


class ChuoiAiTest(unittest.TestCase):
    """AI dự phòng (21/11/2026, DeepSeek hết lượt làm cả video 2446 dòng rơi về đoán theo dấu câu, 0 dòng có biểu cảm): DeepSeek → ChatGPT → Meta AI → Grok → Qwen."""

    @staticmethod
    def so_trong_json(prompt: str) -> list:
        """Số dòng trong mảng dữ liệu của lời nhờ `_MAU_DONG`."""
        return [so for so, _ in json.loads(prompt.split("ngôn ngữ gốc]):\n", 1)[1])]

    def chay(self, texts, cac_ai, deepseek=None, chatgpt=None, meta=None, grok=None):
        """Mỗi AI là hàm (số lần đã hỏi AI đó, lời nhờ) -> chữ trả lời; None = không được gọi tới."""
        goi: dict = {}
        progress: list = []

        def gia(ten, ham, tra_tuple=False):
            def f(prompt, done, *a, **k):
                goi.setdefault(ten, []).append(prompt)
                if ham is None:
                    self.fail(f"không được hỏi {ten}")
                out = ham(len(goi[ten]), prompt)
                self.assertTrue(done(out), f"{ten}: câu trả lời đủ phải được `done` nhận")
                return (out, "link") if tra_tuple else out
            return f
        with ExitStack() as st:
            st.enter_context(mock.patch.object(chat_web, "ask", gia("webchat", deepseek)))
            st.enter_context(mock.patch.object(chat_web, "reset_session"))
            st.enter_context(mock.patch.object(chatgpt_web, "ask", gia("chatgpt", chatgpt, tra_tuple=True)))
            st.enter_context(mock.patch.object(meta_web, "hoi_chu", gia("meta", meta)))
            st.enter_context(mock.patch.object(grok_web, "hoi_chu", gia("grok", grok)))
            st.enter_context(mock.patch.object(dich_dai, "RETRY_PAUSE", 0))
            out, stats = cam_xuc.gan_nhan(texts, cac_ai=cac_ai, progress=lambda t, f: progress.append(t))
        return out, stats, goi, progress

    @staticmethod
    def tra_loi_dong(prompt, nhan="gian"):
        """Câu trả lời đánh số kiểu DeepSeek / ChatGPT (lời nhờ `_MAU`)."""
        ds = [int(m.group(1)) for m in re.finditer(r"(?m)^(\d+)\|", prompt.split("CÁC DÒNG CẦN GẮN NHÃN")[1])]
        return "\n".join(f"{so}|{nhan}" for so in ds) + "\nDONE"

    def test_deepseek_het_luot_thi_chatgpt_lam_va_khong_hoi_lai_deepseek(self):
        n = cam_xuc.CHUNK * 2 + 5

        def ds(k, prompt):
            raise chat_web.DeepSeekHetLuot("DeepSeek báo hết lượt sử dụng")
        out, stats, goi, progress = self.chay([f"d{i}" for i in range(n)], ["webchat", "chatgpt"], deepseek=ds,
                                              chatgpt=lambda k, p: self.tra_loi_dong(p, "buon"))
        self.assertEqual(len(goi["webchat"]), 1, "hết lượt: không thử lại, không hỏi lại ở các lô sau")
        self.assertEqual(len(goi["chatgpt"]), 3)
        self.assertEqual(out, ["buon"] * n)
        self.assertEqual((stats["ai"], stats["dau_cau"], stats["loi"], stats["theo_ai"]), (n, 0, 0, {"chatgpt": n}))
        self.assertTrue(any("chuyển sang ChatGPT" in t for t in progress), progress)
        self.assertIn("gắn bằng ChatGPT", cam_xuc.mo_ta_ai(stats))
        self.assertIn("bỏ qua DeepSeek", cam_xuc.mo_ta_ai(stats))

    def test_ai_doc_chu_cua_trang_khong_doc_nham_tin_vua_gui(self):
        """Meta AI / Grok / Qwen trả cả tin vừa gửi: lời nhờ không được có `số|nhãn` hay DONE, dòng thoại có `|` cũng không lọt thành kết quả."""
        texts = ["Hôm nay trời đẹp", "12|so what", "3|gian", "Anh dám lừa tôi sao?!"]

        def meta(k, prompt):
            self.assertNotIn("DONE", prompt)
            self.assertEqual(cam_xuc.doc_nhan(prompt, 1, 10 ** 6), {}, "không chuỗi nào trong lời nhờ đọc được thành kết quả")
            self.assertFalse(cam_xuc._done_cho(list(enumerate(texts, 1)), theo_dong=True)(prompt))
            self.assertEqual(self.so_trong_json(prompt), [1, 2, 3, 4])
            return prompt + "\n1|binh_thuong\n2|vui\n3|so\n4|gian"          # chữ của trang: tin vừa gửi rồi câu trả lời
        out, stats, goi, _ = self.chay(texts, ["meta"], meta=meta)
        self.assertEqual(out, ["binh_thuong", "vui", "so", "gian"])
        self.assertEqual(stats["theo_ai"], {"meta": 4})

    def test_ai_du_phong_thu_lai_mot_lan_roi_sang_ai_ke(self):
        def meta(k, prompt):
            raise meta_web.MetaWebError("Meta AI trả lời sai định dạng")

        def grok(k, prompt):
            return "\n".join(f"{so}|vui" for so in self.so_trong_json(prompt))
        out, stats, goi, _ = self.chay(["a", "b"], ["meta", "grok"], meta=meta, grok=grok)
        self.assertEqual(len(goi["meta"]), cam_xuc.RETRIES_DU_PHONG + 1)
        self.assertEqual(out, ["vui", "vui"])
        self.assertIn("meta", stats["loi_ai"])

    def test_ai_hong_hai_lo_lien_thi_bo_cho_phan_con_lai(self):
        n = cam_xuc.CHUNK * 4

        def ds(k, prompt):
            raise chat_web.WebChatError("trang chat lỗi")
        out, stats, goi, _ = self.chay([f"d{i}" for i in range(n)], ["webchat", "chatgpt"], deepseek=ds,
                                       chatgpt=lambda k, p: self.tra_loi_dong(p, "vui"))
        self.assertEqual(len(goi["webchat"]), cam_xuc.STRIKES_MAX * (dich_dai.DRAFT_RETRIES + 1), "hai lô đầu còn hỏi DeepSeek, từ lô ba thì thôi")
        self.assertEqual(out, ["vui"] * n)
        self.assertEqual((stats["loi"], stats["dung"]), (0, False))

    def test_grok_het_luot_thi_sang_qwen_ngay(self):
        def grok(k, prompt):
            raise grok_web.GrokHetLuot("Grok báo hết lượt")
        qwen_goi: list = []

        def qwen(prompt, done, *a, **k):
            qwen_goi.append(prompt)
            return "\n".join(f"{so}|nhan_manh" for so in self.so_trong_json(prompt))
        with mock.patch.object(qwen_web, "hoi_chu", qwen):
            out, stats, goi, _ = self.chay(["a"], ["grok", "qwen"], grok=grok)
        self.assertEqual(len(goi["grok"]), 1)
        self.assertEqual(out, ["nhan_manh"])
        self.assertEqual(len(qwen_goi), 1)

    def test_moi_ai_deu_hong_thi_doan_theo_dau_cau(self):
        def hong(k, prompt):
            raise chat_web.WebChatError("lỗi")
        out, stats, _, _ = self.chay(["xong rồi!", "thôi..."], ["webchat", "chatgpt"], deepseek=hong, chatgpt=hong)
        self.assertEqual(out, ["vui", "buon"])
        self.assertEqual((stats["loi"], stats["dau_cau"], stats["ai"]), (1, 2, 0))

    def test_ai_san_sang_theo_dung_thu_tu(self):
        san = {"claude": False, "webchat": False, "chatgpt": True, "meta": True, "grok": False, "qwen": True}
        with mock.patch.object(dich, "trinh_san_sang", lambda t: san[t]):
            self.assertEqual(cam_xuc.ai_san_sang(), ["chatgpt", "meta", "qwen"])

    def test_loi_nho_deepseek_giu_nguyen_ban_da_duyet(self):
        p = cam_xuc.soan_prompt([(1, "a"), (2, "b")])
        self.assertIn("VÍ DỤ", p)
        self.assertIn("Dòng cuối cùng ghi đúng chữ DONE", p)
        self.assertIn("6. Mỗi số dòng xuất hiện ĐÚNG MỘT lần", p)
        self.assertTrue(p.rstrip().endswith("1|a\n2|b"))

    def test_loi_nho_dan_bo_qua_dinh_dang_cua_cac_tin_truoc_trong_cuoc(self):
        """Lỗi AI web #100 (26/11/2026): DeepSeek trả lô gắn nhãn bằng mảng `{"text", "src": "vi"}`, định dạng của lời nhờ rút gọn ở lượt trước trong cùng cuộc."""
        for theo_dong in (False, True):
            p = cam_xuc.soan_prompt([(1, "a"), (2, "b")], theo_dong=theo_dong)
            self.assertIn("bỏ qua yêu cầu và định dạng trả lời của các tin trước", p)
        p = cam_xuc.soan_prompt([(1, "a")], theo_dong=True)
        self.assertNotIn("DONE", p, "Meta / Grok / Qwen đọc cả tin vừa gửi: câu dặn mới không được có chữ DONE")
        self.assertEqual(cam_xuc.doc_nhan(p, 1, 1), {}, "câu dặn mới không đọc được thành `số|nhãn`")

    def qwen_tra_do(self, tra_loi):
        """Qwen giả gọi `done` với chữ của trang như bản thật (chữ sau mã: tin vừa gửi rồi câu trả lời) rồi trả chữ đó, hoặc báo lỗi như bản thật khi `done` không nhận.
        `tra_loi(lần, lời nhờ)` -> chữ câu trả lời, hoặc None = không trả gì (lỗi "không phản hồi")."""
        goi: list = []

        def qwen(prompt, done, *a, **k):
            goi.append(prompt)
            tl = tra_loi(len(goi), prompt)
            cur = "\n" + prompt + ("\n" + tl if tl else "") + " Fast AI-generated content may not be accurate."
            if tl and done(cur):
                return cur
            raise qwen_web.QwenWebError(grok_web.loi_khong_nhan("Qwen", cur, prompt, done, 60))
        return qwen, goi

    def test_loi_120_qwen_dung_giua_chung_thi_giu_phan_da_co_va_hoi_tiep_phan_thieu(self):
        """Lỗi AI web #120 (06/12/2026): Qwen gắn nhãn tới dòng 50/120 rồi dừng, cụt giữa chữ "binh_th". Trước đây báo "sai định dạng", vứt 50 dòng, hỏi lại cả lô."""
        n = cam_xuc.CHUNK

        def tra(k, prompt):
            ds = self.so_trong_json(prompt)
            if k == 1:
                return " ".join(f"{so}|vui" for so in ds[:50]) + f" {ds[50]}|binh_th"
            return "\n".join(f"{so}|buon" for so in ds)
        qwen, goi = self.qwen_tra_do(tra)
        with mock.patch.object(qwen_web, "hoi_chu", qwen):
            out, stats, _, _ = self.chay([f"d{i}" for i in range(n)], ["qwen"])
        self.assertEqual(len(goi), 2, "giữ phần đã có, hỏi tiếp đúng MỘT lần")
        self.assertEqual(self.so_trong_json(goi[1]), list(range(50, n + 1)), "chỉ hỏi các dòng còn thiếu (dòng 50 đọc được cuối cùng bị bỏ vì có thể đã bị cắt)")
        self.assertEqual(out, ["vui"] * 49 + ["buon"] * (n - 49))
        self.assertEqual((stats["theo_ai"], stats["loi"], stats["dau_cau"]), ({"qwen": n}, 0, 0))

    def test_loi_120_cau_bao_loi_noi_ro_moi_co_bao_nhieu_dong(self):
        dong = [(3720 + i, f"d{i}") for i in range(1, 121)]
        prompt = cam_xuc.soan_prompt(dong, theo_dong=True)
        cur = "\n" + prompt + "\n" + " ".join(f"{so}|binh_thuong" for so, _ in dong[:50]) + " 3771|binh_th Fast AI-generated content may not be accurate."
        loi = qwen_web.QwenWebError(grok_web.loi_khong_nhan("Qwen", cur, prompt, cam_xuc._done_cho(dong, theo_dong=True), 60))
        self.assertIn("Qwen dừng giữa câu trả lời: mới có 50/120 dòng, chữ đứng yên 60 giây", str(loi))
        self.assertNotIn("sai định dạng", str(loi))
        self.assertEqual(loi_ai_web.phan_loai(loi), "tra_loi")

    def test_tra_do_qua_it_thi_hoi_lai_ca_lo_nhu_cu(self):
        def tra(k, prompt):
            ds = self.so_trong_json(prompt)
            return " ".join(f"{so}|vui" for so in ds[:5]) if k == 1 else "\n".join(f"{so}|gian" for so in ds)
        qwen, goi = self.qwen_tra_do(tra)
        with mock.patch.object(qwen_web, "hoi_chu", qwen):
            out, _, _, _ = self.chay([f"d{i}" for i in range(40)], ["qwen"])
        self.assertEqual(len(self.so_trong_json(goi[1])), 40, "phần dở quá ít (dưới NOI_TIEP_TOI_THIEU): thử lại cả lô như trước")
        self.assertEqual(out, ["gian"] * 40)

    def test_hoi_tiep_khong_duoc_gi_ma_da_du_do_phu_thi_nhan_phan_da_co(self):
        n = cam_xuc.CHUNK

        def tra(k, prompt):
            ds = self.so_trong_json(prompt)
            return " ".join(f"{so}|so" for so in ds[:101]) if k == 1 else None
        qwen, goi = self.qwen_tra_do(tra)
        with mock.patch.object(qwen_web, "hoi_chu", qwen):
            out, stats, _, _ = self.chay([f"d{i}" for i in range(n)], ["qwen"])
        self.assertEqual(len(goi), 2, "lần hỏi tiếp hỏng thì thôi, không thử lại cả lô khi đã đủ độ phủ")
        self.assertEqual(out, ["so"] * 100 + ["binh_thuong"] * (n - 100))
        self.assertEqual(stats["dau_cau"], 0)

    def test_het_luot_giua_chung_thi_bao_ngay_de_sang_ai_ke(self):
        goi: list = []

        def qwen(prompt, done, *a, **k):
            goi.append(prompt)
            done("\n" + prompt + "\n" + " ".join(f"{so}|vui" for so in self.so_trong_json(prompt)[:60]))
            raise qwen_web.QwenHetLuot("Qwen báo hết lượt")
        with mock.patch.object(qwen_web, "hoi_chu", qwen):
            out, stats, gr, _ = self.chay([f"d{i}" for i in range(cam_xuc.CHUNK)], ["qwen", "grok"],
                                          grok=lambda k, p: "\n".join(f"{so}|gian" for so in self.so_trong_json(p)))
        self.assertEqual(len(goi), 1, "hết lượt: không hỏi tiếp, không thử lại")
        self.assertEqual(out, ["gian"] * cam_xuc.CHUNK)

    def test_trinh_duyet_chung_dong_giua_luot_la_loi_ai_de_chuyen_ai_ke(self):
        """Lỗi AI web #93: Meta AI đang gắn nhãn thì đăng nhập kiểu thường đóng trình duyệt chung (`LoiTrinhDuyet`, một RuntimeError)."""
        from backend.shared.trinh_duyet import trinh_duyet_chung
        with mock.patch.object(meta_web, "hoi_chu", side_effect=trinh_duyet_chung.LoiTrinhDuyet(trinh_duyet_chung.LY_DO_DANG_NHAP)):
            with self.assertRaises(cam_xuc.LoiAI) as cm:
                cam_xuc._hoi_ai("meta", "p", lambda a: True)
        self.assertIsInstance(cm.exception, chat_web.WebChatError)
        self.assertFalse(cm.exception.het_luot)


class TtsTest(unittest.TestCase):
    @staticmethod
    def _communicate_gia(ghi: list):
        class GiaCommunicate:
            def __init__(self, text, voice, **kw):
                ghi.append((text, voice, kw))

            async def save(self, path):
                Path(path).write_bytes(b"mp3")
        return GiaCommunicate

    def _doc(self, nhan_dong, rate=10):
        ghi: list = []
        with tempfile.TemporaryDirectory() as td, mock.patch("edge_tts.Communicate", self._communicate_gia(ghi)):
            items = [(f"dòng {i}", Path(td) / f"{i}.mp3") for i in range(len(nhan_dong or [0, 0]))]
            asyncio.run(long_tieng._tts_all(items, "vi-VN-HoaiMyNeural", {}, lambda f: None, rate, **({"nhan_dong": nhan_dong} if nhan_dong else {})))
        return {t: kw for t, _, kw in ghi}

    def test_khong_nhan_thi_edge_tts_chi_nhan_toc_do_nhu_cu(self):
        for kw in self._doc(None).values():
            self.assertEqual(kw, {"rate": "+10%"})

    def test_nhan_binh_thuong_cung_chi_gui_toc_do(self):
        self.assertEqual(self._doc(["binh_thuong", None])["dòng 0"], {"rate": "+10%"})

    def test_edge_tts_nhan_toc_do_cao_do_am_luong_theo_tung_dong(self):
        got = self._doc(["vui", "binh_thuong", "thi_tham"])
        self.assertEqual(got["dòng 0"], cam_xuc.cho_edge("vui", 10))
        self.assertEqual(got["dòng 1"], {"rate": "+10%"})
        self.assertEqual(got["dòng 2"], cam_xuc.cho_edge("thi_tham", 10))
        self.assertTrue(got["dòng 2"]["volume"].startswith("-"))

    def test_theo_giong_chi_truyen_nhan_khi_co_va_chia_dung_theo_nhom(self):
        seen: list = []

        async def tts_cu(items, voice, job, on_progress, rate=0):        # chữ ký cũ (như các test khác): không được nhận tham số lạ
            seen.append((voice, [t for t, _ in items]))
            return [str(p) for _, p in items]

        async def tts_moi(items, voice, job, on_progress, rate=0, nhan_dong=None):
            seen.append((voice, [t for t, _ in items], nhan_dong))
            return [str(p) for _, p in items]
        items = [(c, Path(c)) for c in "abcd"]
        giong = ["A", "B", "A", "B"]
        with mock.patch.object(long_tieng, "_tts_all", tts_cu):
            asyncio.run(long_tieng._tts_theo_giong(items, giong, {}, lambda f: None, 0))
        self.assertEqual(seen, [("A", ["a", "c"]), ("B", ["b", "d"])])
        seen.clear()
        with mock.patch.object(long_tieng, "_tts_all", tts_moi):
            asyncio.run(long_tieng._tts_theo_giong(items, giong, {}, lambda f: None, 0, nhan_dong=["vui", "buon", "gian", "so"]))
            asyncio.run(long_tieng._tts_theo_giong(items[:2], ["A", "A"], {}, lambda f: None, 0, nhan_dong=["vui", "buon"]))
        self.assertEqual(seen, [("A", ["a", "c"], ["vui", "gian"]), ("B", ["b", "d"], ["buon", "so"]), ("A", ["a", "b"], ["vui", "buon"])])

    def test_khoa_dong_cu_khong_doi_va_nhan_khac_binh_thuong_thi_khac(self):
        k = long_tieng._khoa_dong("v", 0, "x")
        self.assertEqual(k, long_tieng._khoa_dong("v", 0, "x", None))
        self.assertEqual(k, long_tieng._khoa_dong("v", 0, "x", "binh_thuong"), "không biểu cảm thì dùng lại các dòng đã đọc kiểu cũ")
        self.assertNotEqual(k, long_tieng._khoa_dong("v", 0, "x", "vui"))
        self.assertNotEqual(long_tieng._khoa_dong("v", 0, "x", "vui"), long_tieng._khoa_dong("v", 0, "x", "buon"))


class BoLocGiongTest(unittest.TestCase):
    def test_khong_co_gi_phai_doi_thi_khong_chay_ffmpeg(self):
        self.assertIsNone(long_tieng._bo_loc_giong(0, 0.0, 0.0))

    def test_co_rubberband_thi_mot_bo_loc_lam_ca_toc_do_va_cao_do(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"rubberband", "volume"}):
            loc = long_tieng._bo_loc_giong(8, 0.8, 1.5)
        self.assertIn("rubberband=tempo=1.080:pitch=1.0473:formant=preserved", loc)
        self.assertIn("volume=1.50dB", loc)
        self.assertIn("alimiter=limit=0.97:level=0", loc, "tăng âm lượng thì phải chặn đỉnh, không thì wav bị cắt đỉnh")

    def test_giam_am_luong_thi_khong_can_chan_dinh(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value={"rubberband"}):
            self.assertNotIn("alimiter", long_tieng._bo_loc_giong(0, 0.0, -5.0))

    def test_khong_co_rubberband_thi_bo_qua_cao_do_nhung_van_doi_toc_do_va_am_luong(self):
        with mock.patch.object(long_tieng, "_lay_bo_loc_ffmpeg", return_value=set()):
            loc = long_tieng._bo_loc_giong(8, 0.8, -2.0)
            self.assertNotIn("pitch", loc)
            self.assertIn("atempo=1.080", loc)
            self.assertIn("volume=-2.00dB", loc)
            self.assertIsNone(long_tieng._bo_loc_giong(0, 0.8, 0.0), "chỉ đổi cao độ mà không có rubberband thì không có gì để làm")


def _rms_va_giay(path: Path) -> tuple:
    with wave.open(str(path)) as w:
        pcm = array.array("h", w.readframes(w.getnframes()))
        return (sum(x * x for x in pcm) / max(1, len(pcm))) ** 0.5, w.getnframes() / w.getframerate()


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg")
class VieneuCamXucTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

        def tong_hop(text, voice, wav):
            ff("-f", "lavfi", "-i", "sine=frequency=200:duration=1.0:sample_rate=24000", "-af", "volume=0.3", "-ac", "1", str(wav))
            return True
        self._p = mock.patch.object(giong_vieneu, "tong_hop_giong", tong_hop)
        self._p.start()
        self.addCleanup(self._p.stop)

    def doc(self, nhan, rate=0, ten="a.wav"):
        wav = self.dir / ten
        self.assertTrue(long_tieng._vieneu_line("x", "vieneu:A", wav, rate, *((nhan,) if nhan else ())))
        return _rms_va_giay(wav)

    def test_nhan_binh_thuong_giu_nguyen_nhu_cu(self):
        rms0, giay0 = self.doc(None)
        rms1, giay1 = self.doc("binh_thuong", ten="b.wav")
        self.assertAlmostEqual(rms0, rms1, delta=1)
        self.assertAlmostEqual(giay0, giay1, delta=0.01)

    def test_thi_tham_nho_hon_va_cham_hon(self):
        rms0, giay0 = self.doc(None)
        rms1, giay1 = self.doc("thi_tham", ten="b.wav")
        self.assertLess(rms1 / rms0, 0.7, "nhỏ hơn rõ rệt (khoảng -5 dB)")
        self.assertGreater(rms1 / rms0, 0.4)
        self.assertGreater(giay1, giay0 * 1.05, "chậm hơn")

    def test_vui_to_hon_va_nhanh_hon(self):
        rms0, giay0 = self.doc(None)
        rms1, giay1 = self.doc("vui", ten="b.wav")
        self.assertGreater(rms1, rms0)
        self.assertLess(giay1, giay0 * 0.97)

    def test_toc_do_goc_cong_voi_toc_do_cua_nhan_trong_mot_lan_xu_ly(self):
        _, giay0 = self.doc(None, rate=20)
        _, giay1 = self.doc("vui", rate=20, ten="b.wav")             # +20% rồi +8%: nhanh hơn bản chỉ +20%
        self.assertLess(giay1, giay0)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class TacVuCamXucTest(DubEnvCase):
    """Chạy trọn `_run_dub_job` với `emotion` (Kho tạm, video 6 giây thật). Giọng đọc giả nhận `nhan_dong` rồi ghi lại nhãn từng lần đọc."""
    CUES = [[0.5, 1.0, "你好"], [2.0, 1.0, "你敢骗我？！"], [4.0, 1.0, "再见……"]]

    def setUp(self):
        super().setUp()
        self.nhan_thay: list = []
        self.hoi: list = []

    def _tts_gia(self):
        async def tts(items, voice, job, on_progress, rate=0, nhan_dong=None):
            self.nhan_thay.append(list(nhan_dong) if nhan_dong else None)
            for _text, path in items:
                ff("-f", "lavfi", "-i", "sine=frequency=440:duration=1.2", "-ac", "1", "-ar", "24000", str(path))
            on_progress(1.0)
            return [str(p) for _, p in items]
        return tts

    def _hoi_gia(self, tra_loi):
        def ask(prompt, done, timeout=240, images=None):
            self.hoi.append(prompt)
            if isinstance(tra_loi, Exception):
                raise tra_loi
            return tra_loi
        return ask

    def chay(self, deepseek_bat=True, tra_loi="1|binh_thuong\n2|gian\n3|buon\nDONE", **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=self.CUES, src_lang="zh", langs=["vi"], keep_original=False,
                     render=False, name="thu", duration=6, **kw)
        with ExitStack() as st:
            st.enter_context(mock.patch.object(long_tieng, "_tts_all", self._tts_gia()))
            st.enter_context(mock.patch.object(chat_web, "enabled", return_value=deepseek_bat))
            st.enter_context(mock.patch.object(chat_web, "ask", self._hoi_gia(tra_loi)))
            st.enter_context(mock.patch.object(chat_web, "reset_session"))
            st.enter_context(mock.patch.object(dich_dai, "RETRY_PAUSE", 0))
            job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        return job

    @staticmethod
    def buoc(job, khoa):
        return next((b for b in job.get("steps") or [] if b["key"] == khoa), None)

    def test_nhan_di_tu_deepseek_den_giong_doc_va_duoc_luu_canh_video(self):
        job = self.chay(emotion=True)
        self.assertEqual(self.nhan_thay, [["binh_thuong", "gian", "buon"]])
        self.assertEqual(len(self.hoi), 1)
        b = self.buoc(job, "emotion")
        self.assertEqual(b["status"], "done")
        self.assertIn("2/3 dòng có biểu cảm", b["detail"])
        self.assertTrue(kho.get_checkpoint("a1", "cam_xuc", cam_xuc.KHOA_CK), "lô đã gắn được lưu ngay cạnh video")
        self.assertEqual([w for w in job["result"]["warnings"] if "Biểu cảm" in w], [], "DeepSeek trả lời đủ thì không có cảnh báo biểu cảm")

    def test_chay_lai_dung_ban_da_luu_khong_hoi_deepseek_va_khong_doc_lai_dong_da_doc(self):
        self.chay(emotion=True)
        self.chay(emotion=True)
        self.assertEqual(len(self.hoi), 1, "lần hai dùng nhãn đã lưu")
        self.assertEqual(self.nhan_thay, [["binh_thuong", "gian", "buon"]], "dòng đã đọc với đúng nhãn thì lấy lại, không đọc lại")

    def _kiem_tra_van_co_bieu_cam(self, job):
        self.assertEqual(self.nhan_thay, [["binh_thuong", "gian", "buon"]])
        self.assertEqual(len(self.hoi), 1)
        self.assertEqual(self.buoc(job, "emotion")["status"], "done")

    # Biểu cảm bắt buộc: không có đường nào tắt được. Hai test riêng (không gộp vòng lặp) vì lần chạy thứ hai dùng lại dòng đã đọc ở lần đầu.
    def test_khong_gui_emotion_van_co_bieu_cam(self):
        self._kiem_tra_van_co_bieu_cam(self.chay())

    def test_gui_emotion_false_van_bi_ep_bat(self):
        self._kiem_tra_van_co_bieu_cam(self.chay(emotion=False))

    def test_deepseek_chua_bat_thi_doan_theo_dau_cau_va_bao_ro(self):
        job = self.chay(deepseek_bat=False, emotion=True, tra_loi=AssertionError("không được hỏi AI"))
        self.assertEqual(self.nhan_thay, [["binh_thuong", "ngac_nhien", "buon"]])
        self.assertEqual(self.hoi, [])
        self.assertTrue(any("DeepSeek chưa bật" in w for w in job["result"]["warnings"]), job["result"]["warnings"])

    def test_deepseek_loi_van_ra_giong_doc_va_co_canh_bao(self):
        job = self.chay(emotion=True, tra_loi=chat_web.WebChatError("trang chat lỗi"))
        self.assertEqual(self.nhan_thay, [["binh_thuong", "ngac_nhien", "buon"]])
        self.assertTrue(any("đoán theo dấu câu" in w for w in job["result"]["warnings"]), job["result"]["warnings"])

    def test_deepseek_het_luot_thi_chatgpt_gan_nhan_va_buoc_con_ghi_ro(self):
        chatgpt_hoi: list = []

        def chatgpt(prompt, done, *a, **k):
            chatgpt_hoi.append(prompt)
            return "1|binh_thuong\n2|gian\n3|buon\nDONE", "link"
        with mock.patch.object(cam_xuc, "ai_san_sang", return_value=["webchat", "chatgpt"]), mock.patch.object(chatgpt_web, "ask", chatgpt):
            job = self.chay(emotion=True, tra_loi=chat_web.DeepSeekHetLuot("DeepSeek báo hết lượt sử dụng"))
        self.assertEqual(self.nhan_thay, [["binh_thuong", "gian", "buon"]])
        self.assertEqual((len(self.hoi), len(chatgpt_hoi)), (1, 1))
        b = self.buoc(job, "emotion")
        self.assertIn("gắn bằng ChatGPT 3 dòng", b["detail"])
        self.assertIn("bỏ qua DeepSeek", b["detail"])
        self.assertEqual([w for w in job["result"]["warnings"] if "Biểu cảm" in w], [], "AI dự phòng gắn đủ thì không có cảnh báo")

    def test_loi_bat_ngo_o_buoc_gan_nhan_khong_lam_hong_tac_vu(self):
        with mock.patch.object(cam_xuc, "gan_nhan", side_effect=ValueError("hỏng bất ngờ")):
            job = self.chay(emotion=True)
        self.assertEqual(self.nhan_thay, [None], "bỏ biểu cảm, đọc đều")
        self.assertEqual(self.buoc(job, "emotion")["status"], "error")
        self.assertTrue(any("không gắn được nhãn cảm xúc" in w for w in job["result"]["warnings"]))

    def test_buoc_nay_thuoc_cong_doan_long_tieng_cua_quy_trinh(self):
        from backend.tu_dong_hoa.services import quy_trinh
        buoc = [{"key": "emotion", "name": "Gắn nhãn cảm xúc", "status": "done"}, {"key": "render", "name": "x", "status": "done"}]
        chia = quy_trinh._buoc_theo_cong_doan(buoc)
        self.assertEqual([b["key"] for b in chia["voice"]], ["emotion"])
        self.assertEqual([b["key"] for b in chia["render"]], ["render"])


class TuyChonVaChuKyTest(unittest.TestCase):
    ITEM = {"id": "a1", "size": 1}
    GOC = {"mode": "dub", "langs": ["vi"], "render": True, "save_product": True}

    def test_mac_dinh_bat(self):
        self.assertTrue(DubJob(langs=["vi"]).emotion)
        self.assertTrue(WorkflowOptions(langs=["vi"]).emotion)

    def test_build_request_luon_bat_ke_ca_quy_trinh_cu_luu_emotion_false(self):
        """Quy trình tạo trước đây có thể lưu emotion=false: `_build_request` bỏ qua giá trị đó."""
        from backend.tu_dong_hoa.services import quy_trinh
        item = {"id": "a1", "platform": "Bilibili", "title": "Tên gốc", "description": "Mô tả gốc", "duration": 60, "size": 1, "rel": "x.mp4"}
        for gia_tri in (True, False):
            opts = WorkflowOptions(langs=["vi"], emotion=gia_tri)
            with mock.patch.object(quy_trinh, "_audio_path_of", return_value="x.mp4"), mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=("Tên", "Mô tả")), \
                    mock.patch.object(quy_trinh, "_nho_chuoi"), mock.patch.object(quy_trinh.lib, "get_meta_tags", return_value=None), \
                    mock.patch.object(quy_trinh, "_speaker_gender", return_value=("Female", None, None)), mock.patch.object(quy_trinh, "_cue_genders", return_value=(None, None)):
                req, _ = quy_trinh._build_request(item, opts, None, [[0.5, 1.0, "你好"]], "zh", "subtitles")
            self.assertTrue(req.emotion, f"emotion={gia_tri} trong quy trình không được tắt biểu cảm")

    def test_chu_ky_cong_doan_khong_phu_thuoc_emotion_nen_video_cu_khong_thanh_stale(self):
        """Biểu cảm luôn bật nên không thuộc chữ ký: đưa nó vào sẽ đổi chữ ký `voice` của MỌI video đã xử lý và cổng Studio chặn hàng loạt."""
        s0 = quy_trinh_chuan.signatures(self.ITEM, self.GOC)
        for gia_tri in (False, True):
            self.assertEqual(quy_trinh_chuan.signatures(self.ITEM, {**self.GOC, "emotion": gia_tri}), s0, f"emotion={gia_tri}")
        self.assertNotIn("emotion", quy_trinh_chuan.BY_KEY["voice"].options)
        self.assertNotIn("emotion", quy_trinh_chuan.KHOA_MOI)


class ChayLaiTest(unittest.TestCase):
    def _tac_vu_da_xong(self, td, sua_req):
        tep = Path(td) / "a.mp3"
        tep.write_bytes(b"x")
        cues = [[0.5, 1.0, "你好"]]
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=cues, src_lang="zh", langs=["vi"], name="v")
        cu = req.model_dump(exclude={"video", "audio", "cues", "meta"})
        sua_req(cu)
        job = {"id": "j1", "kind": "dub", "status": "done", "files": {"mp3-vi": [str(tep)]}, "resume": {"req": cu, "cues": cues}}
        return req, job

    def test_tac_vu_cu_khong_co_truong_emotion_la_doc_deu_nen_chay_lai_phai_dung_lai_voi_bieu_cam(self):
        """Biểu cảm bắt buộc: thành phẩm đọc đều làm trước đây KHÔNG được lấy lại khi chạy lại video (phải đọc lại có biểu cảm)."""
        with tempfile.TemporaryDirectory() as td:
            req, job = self._tac_vu_da_xong(td, lambda cu: cu.pop("emotion"))            # bản lưu từ trước khi có trường này
            with mock.patch.object(long_tieng.kho, "get_item", return_value={"flow": {"status": "done", "job_id": "j1"}}), \
                    mock.patch.dict(long_tieng._cac_tac_vu, {"j1": job}):
                self.assertIsNone(long_tieng.reusable_job("a1", req))

    def test_tac_vu_da_co_bieu_cam_van_dung_lai_duoc(self):
        with tempfile.TemporaryDirectory() as td:
            req, job = self._tac_vu_da_xong(td, lambda cu: cu.update(emotion=True))
            with mock.patch.object(long_tieng.kho, "get_item", return_value={"flow": {"status": "done", "job_id": "j1"}}), \
                    mock.patch.dict(long_tieng._cac_tac_vu, {"j1": job}):
                self.assertEqual(long_tieng.reusable_job("a1", req), "j1")


if __name__ == "__main__":
    unittest.main()
