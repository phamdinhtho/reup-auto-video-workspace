"""Dịch dự phòng bằng Meta AI, Grok, Qwen (20/11/2026, người dùng: "làm thêm dịch ChatGPT -> DeepSeek -> Meta AI -> Grok -> Qwen theo thứ tự nếu AI lỗi"):
thứ tự và công tắc trong chuỗi (`dich.translator_chain`), lời nhờ dạng dòng `số | bản dịch` và bộ đọc của nó, chuyển AI kế tiếp khi lỗi ở dịch ngắn (`translate_texts`)
lẫn dịch nháp lời thoại dài (`dich_dai`). Trang web của các AI là giả (`hoi_chu`); không gửi gì thật."""

import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.ai.models.yeu_cau import CapNhatWebChat
from backend.ai.routes import quan_ly_ai
from backend.ai.services import chat_web, chatgpt_web, claude_code, dich, dich_dai, grok_web, meta_web, qwen_web


def tra_loi_dong(tien_to: str = "vi:", bo: set = frozenset()):
    """`hoi_chu` giả: đọc mảng nguồn `[[số, câu], ...]` ở cuối lời nhờ, trả CẢ lời nhờ (trang hiện lại tin vừa gửi) rồi các dòng `số | bản dịch` (trừ số trong `bo`)."""
    goi: list = []

    def hoi_chu(prompt, done, timeout=None):
        nguon = json.loads(prompt.rsplit("\n", 1)[-1])
        goi.append((prompt, [n for n, _ in nguon]))
        tl = prompt + "\n" + "\n".join(f"{n} | {tien_to}{c}" for n, c in nguon if n not in bo)
        return tl
    hoi_chu.goi = goi
    return hoi_chu


class Moi(unittest.TestCase):
    """Cấu hình của mọi AI nằm trong thư mục tạm; mặc định chưa AI nào đăng nhập / bật."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        goc = Path(self._tmp.name)
        ps = [mock.patch.object(dich, "AI_FILE", goc / "translate.json"), mock.patch.object(chatgpt_web, "CONFIG_FILE", goc / "chatgptweb.json"),
              mock.patch.object(meta_web, "CONFIG_FILE", goc / "metaweb.json"), mock.patch.object(grok_web, "CONFIG_FILE", goc / "grokweb.json"),
              mock.patch.object(qwen_web, "CONFIG_FILE", goc / "qwenweb.json"), mock.patch.object(claude_code, "CONFIG_FILE", goc / "claude_code.json"),
              mock.patch.dict(os.environ, {}, clear=False),
              mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False), mock.patch.object(chat_web, "enabled", return_value=False),
              mock.patch.object(dich_dai, "RETRY_PAUSE", 0)]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        for k in ("TRANSLATE_API_KEY", "TRANSLATE_MODEL", "TRANSLATE_API_BASE"):
            os.environ.pop(k, None)
        dich._ai_error = None
        dich._translate_cache.clear()
        dich._loi_trinh.clear()
        self.addCleanup(dich._loi_trinh.clear)
        self.addCleanup(self._tmp.cleanup)

    def dang_nhap(self, *ai):
        """Các AI trong `ai` coi như đã đăng nhập, còn lại chưa."""
        for ten, m in (("meta", meta_web), ("grok", grok_web), ("qwen", qwen_web)):
            p = mock.patch.object(m, "da_dang_nhap", return_value=ten in ai)
            p.start()
            self.addCleanup(p.stop)

    def chuoi(self):
        c = dich.translator_chain()
        return c["current"], {i["id"]: i for i in c["chain"]}


class ThuTuTest(Moi):
    def test_thu_tu_va_trang_thai_tung_ai_du_phong(self):
        self.dang_nhap("meta", "grok")
        with mock.patch.object(grok_web, "con_lai_het_luot", return_value=600):
            cur, by = self.chuoi()
            self.assertEqual(list(by), ["claude", "chatgpt", "webchat", "meta", "grok", "qwen", "api"])
            self.assertEqual(cur, "meta", "ChatGPT, DeepSeek tắt: Meta AI là AI đầu tiên dùng được")
            self.assertEqual((by["meta"]["state"], by["meta"]["ten"], by["meta"]["test"]), ("active", "Meta AI", True))
            self.assertEqual(by["grok"]["state"], "off")
            self.assertIn("hết lượt", by["grok"]["note"])
            self.assertEqual((by["qwen"]["state"], by["qwen"]["switch"], by["qwen"]["test"]), ("off", {"on": True, "can": False}, False))
            self.assertIn("Lấy lời từ video", by["qwen"]["note"])
            self.assertEqual(dich.engine_name(dich.current_engine()), "Meta AI (web chat)")

    def test_chatgpt_deepseek_dung_truoc_meta(self):
        self.dang_nhap("meta", "grok", "qwen")
        with mock.patch.object(chat_web, "enabled", return_value=True), mock.patch.object(grok_web, "dang_het_luot", return_value=False), \
                mock.patch.object(qwen_web, "dang_het_luot", return_value=False):
            self.assertEqual(dich.trinh_web_san_sang(), ["webchat", "meta", "grok", "qwen"])
            with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True):
                self.assertEqual(dich.trinh_web_san_sang()[:2], ["chatgpt", "webchat"])

    def test_cong_tac_luu_trong_cau_hinh_cua_tung_ai(self):
        self.dang_nhap("meta")
        st = asyncio.run(quan_ly_ai.bat_tat_dich_web_khac("meta", CapNhatWebChat(enabled=False)))
        by = {i["id"]: i for i in st["chain"]}
        self.assertEqual((by["meta"]["state"], by["meta"]["note"], by["meta"]["switch"]["on"]), ("off", "Đang tắt.", False))
        self.assertFalse(meta_web.dich_bat())
        self.assertIs(json.loads(meta_web.CONFIG_FILE.read_text(encoding="utf-8"))["dich"], False)
        self.assertTrue(grok_web.dich_bat(), "mỗi AI một công tắc")
        dich.set_dich_web_khac("meta", True)
        self.assertEqual(self.chuoi()[0], "meta")
        with self.assertRaises(HTTPException) as cm:
            dich.set_dich_web_khac("gemini", True)
        self.assertEqual(cm.exception.status_code, 404)


class DinhDangDongTest(unittest.TestCase):
    def test_doc_dong_so_va_ban_dich(self):
        tl = ("lời nhờ [[1, \"源\"], [2, \"二\"]]\n1 | Chào bạn\n**2** | Khỏe không?\n3 | ngoài lô\n- 4. | dòng bốn\n5 | nguồn | bản dịch năm\n6\tô bảng\n7 |")
        self.assertEqual(dich.doc_dong_danh_so(tl, [1, 2, 4, 5, 6, 7]),
                         {1: "Chào bạn", 2: "Khỏe không?", 4: "dòng bốn", 5: "bản dịch năm", 6: "ô bảng", 7: ""})
        self.assertEqual(dich.doc_dong_danh_so("1 | câu trả lời cũ\n1 | câu trả lời mới", [1]), {1: "câu trả lời mới"}, "trùng số thì lấy lần cuối")

    def test_loi_nho_khong_co_dong_nao_bi_doc_nham_la_cau_tra_loi(self):
        hoi = tra_loi_dong()
        with mock.patch.object(grok_web, "hoi_chu", hoi):
            out = dich._translate_dong("grok", ["你好", "再见"], "vi")
        prompt = hoi.goi[0][0]
        self.assertEqual([o["text"] for o in out], ["vi:你好", "vi:再见"])
        self.assertEqual(dich.doc_dong_danh_so(prompt, [1, 2]), {}, "chỉ lời nhờ thì không đọc ra dòng nào")
        self.assertFalse([ln for ln in prompt.splitlines() if re.match(r"\s*\d", ln)])
        self.assertIn(dich.DINH_DANG_DONG, prompt)
        self.assertNotIn(dich.DINH_DANG_DANH_SO, prompt, "không đòi mảng JSON (Meta AI dựng JSON thành khung cây)")
        self.assertNotIn("```json", prompt)

    def test_loi_dan_dich_nhap_dai_doi_sang_dang_dong(self):
        he = dich_dai._draft_system("vi", None, None, [{"src": "上一句", "translation": "Câu trước"}], "Video về đảo hoang")
        hoi = tra_loi_dong()
        with mock.patch.object(meta_web, "hoi_chu", hoi):
            dich._translate_dong("meta", ["一"], "vi", system=he)
        prompt = hoi.goi[0][0]
        self.assertIn("Câu trước", prompt, "giữ ngữ cảnh lô trước")
        self.assertIn(dich.DINH_DANG_DONG, prompt)
        self.assertNotIn(dich.DINH_DANG_DANH_SO, prompt)

    def test_dong_bo_sot_hoi_lai_rieng_van_sot_thi_loi(self):
        hoi = tra_loi_dong(bo={2})
        with mock.patch.object(qwen_web, "hoi_chu", hoi):
            with self.assertRaises(dich.DichWebLoi) as cm:
                dich._translate_dong("qwen", ["一", "二", "三"], "vi")
        self.assertEqual([so for _p, so in hoi.goi], [[1, 2, 3], [2]], "hỏi lại RIÊNG dòng bị sót")
        self.assertIn("Qwen bỏ sót 1/3 dòng", str(cm.exception))
        self.assertIsInstance(cm.exception, chat_web.WebChatError, "cùng họ lỗi để vòng thử lại của dịch dài bắt được")

    def test_loi_trang_doi_thanh_loi_dich(self):
        with mock.patch.object(meta_web, "hoi_chu", side_effect=meta_web.MetaWebError("Meta AI không trả lời xong sau 300 giây.")):
            with self.assertRaises(dich.DichWebLoi) as cm:
                dich._translate_dong("meta", ["一"], "vi")
        self.assertIn("300 giây", str(cm.exception))

    def test_trinh_duyet_chung_dong_vi_dang_nhap_thi_la_loi_dich_de_chuyen_ai_ke(self):
        """Lỗi AI web #93: đăng nhập kiểu thường đóng trình duyệt chung giữa lượt. `LoiTrinhDuyet` là RuntimeError, không đổi thì lọt qua `_retrying` /
        `_thu_lan_luot` (chỉ bắt WebChatError) và cả lượt dịch hỏng thay vì chuyển sang AI kế."""
        from backend.shared.trinh_duyet import trinh_duyet_chung
        with mock.patch.object(meta_web, "hoi_chu", side_effect=trinh_duyet_chung.LoiTrinhDuyet(trinh_duyet_chung.LY_DO_DANG_NHAP)):
            with self.assertRaises(dich.DichWebLoi) as cm:
                dich._translate_dong("meta", ["一"], "vi")
        self.assertIsInstance(cm.exception, chat_web.WebChatError)
        self.assertIn("đăng nhập", str(cm.exception))


class DichNganTest(Moi):
    """`translate_texts` (tiêu đề, bài đăng, lời ngắn): AI lỗi thì AI kế tiếp, cuối cùng mới API key."""

    def test_chatgpt_deepseek_loi_thi_meta_dich(self):
        self.dang_nhap("meta", "grok")
        hoi_meta, hoi_grok = tra_loi_dong("meta:"), tra_loi_dong("grok:")
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(chat_web, "enabled", return_value=True), \
                mock.patch.object(dich, "_translate_chatgpt", side_effect=chatgpt_web.ChatGPTWebError("ChatGPT kẹt")), \
                mock.patch.object(dich, "_translate_web", side_effect=chat_web.WebChatError("DeepSeek sai định dạng")), \
                mock.patch.object(meta_web, "hoi_chu", hoi_meta), mock.patch.object(grok_web, "hoi_chu", hoi_grok), \
                mock.patch.object(grok_web, "dang_het_luot", return_value=False), mock.patch.object(dich, "_translate_ai", side_effect=AssertionError("chưa tới API key")):
            rep: dict = {}
            out = dich.translate_texts(["Hello", "World"], "vi", report=rep)
            _cur, by = self.chuoi()
        self.assertEqual([o["text"] for o in out], ["meta:Hello", "meta:World"])
        self.assertEqual((rep["engine"], rep.get("error")), ("meta", None), "báo đúng AI đã dịch")
        self.assertEqual(hoi_grok.goi, [], "Meta dịch được thì không hỏi Grok")
        self.assertIn("ChatGPT kẹt", by["chatgpt"]["error"], "lỗi gần nhất hiện ở đúng dòng của AI đó")
        self.assertIn("DeepSeek sai định dạng", by["webchat"]["error"])
        self.assertNotIn("error", by["meta"])

    def test_moi_ai_web_loi_thi_api_key_dich(self):
        self.dang_nhap("meta")
        dich.add_ai_key("gemini", "AIzaFAKE-KEY-123456", "gemini-2.5-flash", None, None)
        dich._translate_cache.clear()
        with mock.patch.object(meta_web, "hoi_chu", side_effect=meta_web.MetaWebError("Meta AI lỗi")), \
                mock.patch.object(dich, "_translate_ai", return_value=[{"text": "Từ key", "src": "en"}]):
            rep: dict = {}
            out = dich.translate_texts(["Hello key"], "vi", report=rep)
        self.assertEqual((out[0]["text"], rep["engine"]), ("Từ key", "api"))

    def test_khong_dung_web_thi_bo_qua_ca_ai_du_phong(self):
        self.dang_nhap("meta")
        with mock.patch.object(meta_web, "hoi_chu", side_effect=AssertionError("use_web=False: không hỏi AI web chat nào")):
            out = dich.translate_texts(["Hello"], "vi", use_web=False)
        self.assertTrue(out[0]["error"])


class DichDaiTest(Moi):
    """Dịch nháp lời thoại dài: lô lỗi ở ChatGPT thì AI kế tiếp dịch lại ĐÚNG lô đó; lô to thì chỉ AI đầu rồi chia đôi."""

    def test_lo_loi_chuyen_sang_meta_va_bao_tien_do(self):
        self.dang_nhap("meta")
        hoi = tra_loi_dong()
        tien_do: list = []
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(dich_dai, "BATCH", 30), \
                mock.patch.object(dich_dai, "_translate_chatgpt", side_effect=chatgpt_web.ChatGPTWebError("ChatGPT trả về kết quả sai định dạng.")), \
                mock.patch.object(meta_web, "hoi_chu", hoi), mock.patch.object(dich_dai, "translate_texts", side_effect=AssertionError("không rơi về API key")):
            res = dich_dai.translate_series([f"câu{i}" for i in range(40)], "vi", progress=lambda t, f: tien_do.append(t), ra_soat=False)
        self.assertEqual(res["texts"], [f"vi:câu{i}" for i in range(40)])
        self.assertEqual(res["failed"], [])
        self.assertEqual([len(so) for _p, so in hoi.goi], [30, 10])
        self.assertTrue(any("ChatGPT lỗi" in t and "chuyển sang Meta AI" in t for t in tien_do), tien_do)

    def test_lo_to_chi_hoi_ai_dau_roi_chia_doi(self):
        self.dang_nhap("meta")
        hoi = tra_loi_dong()
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(dich_dai, "BATCH", 200), \
                mock.patch.object(dich_dai, "_translate_chatgpt", side_effect=chatgpt_web.ChatGPTWebError("cụt")), mock.patch.object(meta_web, "hoi_chu", hoi):
            res = dich_dai.translate_series([f"c{i}" for i in range(200)], "vi", ra_soat=False)
        self.assertEqual(res["failed"], [])
        self.assertTrue(hoi.goi and all(len(so) <= dich_dai.BATCH_TOI_THIEU for _p, so in hoi.goi), "lô > 60 dòng không gửi sang AI dự phòng")

    def test_dich_nhap_som_cung_di_theo_chuoi(self):
        self.dang_nhap("grok")
        with mock.patch.object(grok_web, "dang_het_luot", return_value=False), mock.patch.object(grok_web, "hoi_chu", tra_loi_dong("g:")), \
                mock.patch.object(dich_dai, "BATCH", 30):
            self.assertEqual(dich_dai.dich_nhap_mot_lo(["a", "b"], [], 0, "vi", None, None), ["g:a", "g:b"])
        with mock.patch.object(grok_web, "dang_het_luot", return_value=False), mock.patch.object(grok_web, "hoi_chu", side_effect=grok_web.GrokHetLuot("hết lượt")):
            self.assertIsNone(dich_dai.dich_nhap_mot_lo(["a"], [], 0, "vi", None, None))


if __name__ == "__main__":
    unittest.main()
