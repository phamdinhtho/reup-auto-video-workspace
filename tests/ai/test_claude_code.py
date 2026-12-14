"""Claude qua Claude Code CLI (26/11/2026, ai/services/claude_code.py): đứng ĐẦU chuỗi dịch và viết nội dung, tính vào hạn mức gói (không API key); lỗi thì báo và các AI
sau vẫn làm. CLI ở đây là một script Python GIẢ chạy bằng subprocess thật (không bao giờ gọi Claude thật): nó in các tin stream-json như `claude -p --output-format
stream-json` và ghi lại argv / biến môi trường / lời nhờ đã nhận để test kiểm."""

import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.ai.services import chat_web, chatgpt_web, claude_code, dich, dich_dai, loi_ai_web
from backend.giong_noi.services import cam_xuc

RESET = int(time.time()) + 3600
RESET_TUAN = int(time.time()) + 5 * 86400

CLI_GIA = r'''
import json, os, sys, time
case = os.environ.get("FAKE_CLAUDE_CASE", "ok")
prompt = sys.stdin.buffer.read().decode("utf-8")
with open(os.environ["FAKE_CLAUDE_LOG"], "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "env": sorted(os.environ), "prompt": prompt, "cwd": os.getcwd()}, f, ensure_ascii=False)
def out(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n"); sys.stdout.flush()
if case == "treo":
    time.sleep(30)
if case != "khong_init":
    out({"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY" if case == "key" else "none", "model": "claude-gia"})
if case == "key":
    time.sleep(20)
tuan = 0.95 if case == "gan_het" else 0.18
tt = "rejected" if case == "het" else "allowed"
out({"type": "rate_limit_event", "rate_limit_info": {"status": tt, "resetsAt": RESET, "unifiedWindows": {
    "five_hour": {"utilization": 0.06, "resetsAt": RESET, "status": "allowed"},
    "seven_day": {"utilization": tuan, "resetsAt": RESET_TUAN, "status": tt}}}})
if case == "het":
    out({"type": "result", "subtype": "success", "is_error": True, "result": "Claude AI usage limit reached|" + str(RESET)})
elif case == "login":
    out({"type": "result", "subtype": "success", "is_error": True, "result": "Invalid API key · Please run /login"})
elif case in ("rong", "tu_choi") or (case == "rong_mot_lan" and not os.path.exists(os.environ["FAKE_CLAUDE_LOG"] + ".rong")):
    if case == "rong_mot_lan":
        open(os.environ["FAKE_CLAUDE_LOG"] + ".rong", "w").close()
    out({"type": "result", "subtype": "success", "is_error": False, "result": "", "stop_reason": "refusal" if case == "tu_choi" else "end_turn",
         "num_turns": 1, "duration_ms": 2100, "usage": {"input_tokens": 900, "output_tokens": 0}})
else:
    tl = "OK"
    if "JSON array to translate:" in prompt:
        arr = json.loads(prompt.rsplit("JSON array to translate:", 1)[1])
        bo = set(int(x) for x in os.environ.get("FAKE_CLAUDE_BO", "").split(",") if x) if "Neighbouring" not in prompt and "left out" not in prompt else set()
        tl = "```json\n" + json.dumps([[n, "cl:" + t] for n, t in arr if n not in bo], ensure_ascii=False) + "\n```"
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": tl}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "result": tl, "total_cost_usd": 0.001})
'''.replace("RESET_TUAN", str(RESET_TUAN)).replace("RESET", str(RESET))


class CoCliGia(unittest.TestCase):
    """Cấu hình Claude / ChatGPT / API key trong thư mục tạm; `tim_cli` trả python, `_lenh` chạy script CLI giả."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        goc = Path(self._tmp.name)
        self.log = goc / "cli_log.json"
        ps = [mock.patch.object(claude_code, "CONFIG_FILE", goc / "claude_code.json"), mock.patch.object(dich, "AI_FILE", goc / "translate.json"),
              mock.patch.object(chatgpt_web, "CONFIG_FILE", goc / "chatgptweb.json"),
              mock.patch.object(claude_code, "tim_cli", return_value=sys.executable),
              mock.patch.object(claude_code, "_lenh", lambda cli: [sys.executable, "-c", CLI_GIA]),
              mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=False), mock.patch.object(chat_web, "enabled", return_value=False),
              mock.patch.object(loi_ai_web, "ghi_loi", return_value=None),
              mock.patch.dict(os.environ, {"FAKE_CLAUDE_LOG": str(self.log), "FAKE_CLAUDE_CASE": "ok", "ANTHROPIC_API_KEY": "sk-ant-GIA",
                                           "CLAUDECODE": "1"}, clear=False)]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        for k in ("TRANSLATE_API_KEY", "TRANSLATE_MODEL", "TRANSLATE_API_BASE", "FAKE_CLAUDE_BO"):
            os.environ.pop(k, None)
        dich._loi_trinh.clear()
        dich._translate_cache.clear()
        dich._ai_error = None
        self.addCleanup(dich._loi_trinh.clear)
        claude_code.cap_nhat(enabled_=True)

    def truong_hop(self, ten: str):
        os.environ["FAKE_CLAUDE_CASE"] = ten

    def da_goi(self) -> dict:
        return json.loads(self.log.read_text(encoding="utf-8"))


class GoiCliTest(CoCliGia):
    def test_tra_loi_va_luu_muc_han_muc_da_dung(self):
        self.assertEqual(claude_code.hoi("Xin chào"), "OK")
        st = claude_code.status()
        self.assertEqual(st["han_muc"]["cua_so"]["seven_day"]["ti_le"], 0.18)
        self.assertTrue(claude_code.san_sang())
        self.assertIn("tuần 18%", claude_code.ghi_chu())
        self.assertIn("5 giờ 6%", claude_code.ghi_chu())
        self.assertTrue(st["last"]["ok"])

    def test_khong_ghi_duoc_cau_hinh_van_tra_loi(self):
        """Lỗi thật 14/12/2026: Claude trả lời xong mà ghi sổ báo 503 thì câu trả lời bị vứt, cả bước gắn nhãn cảm xúc hỏng."""
        with mock.patch.object(claude_code, "ghi_json", side_effect=HTTPException(503, "Không ghi được cấu hình Claude Code")):
            self.assertEqual(claude_code.hoi("Xin chào"), "OK")

    def test_doc_cau_hinh_hut_thi_khong_ghi_de_mat_cong_tac_bat(self):
        with mock.patch.object(claude_code, "doc_json", side_effect=HTTPException(500, "bận")):
            claude_code._set_last(True)
        self.assertTrue(claude_code.enabled())

    def test_khong_dung_api_key_va_chay_cach_ly(self):
        claude_code.hoi("Xin chào")
        g = self.da_goi()
        self.assertNotIn("ANTHROPIC_API_KEY", g["env"], "tiến trình con không được thấy API key (phải dùng đăng nhập gói)")
        self.assertNotIn("CLAUDECODE", g["env"])
        self.assertEqual(g["prompt"], "Xin chào", "lời nhờ đi qua stdin")

    def test_dang_dung_api_key_thi_giet_va_bao_loi(self):
        self.truong_hop("key")
        t0 = time.time()
        with self.assertRaises(claude_code.ClaudeCodeLoi) as cm:
            claude_code.hoi("Xin chào")
        self.assertLess(time.time() - t0, 15, "giết ngay khi thấy apiKeySource khác none, không chờ")
        self.assertIn("tính tiền API", str(cm.exception))
        self.assertFalse(claude_code.san_sang(), "lỗi thì tạm bỏ qua Claude")
        loi_ai_web.ghi_loi.assert_called_once()
        self.assertEqual(loi_ai_web.ghi_loi.call_args[0][0], "claude")

    def test_loi_113_tra_loi_rong_mot_lan_thi_hoi_lai_ngay(self):
        """Lỗi AI web #113 (01/12/2026): CLI báo xong mà câu trả lời rỗng một lần; trước đây Claude bị tạm bỏ qua 10 phút và bảng lỗi không cho biết vì sao."""
        self.truong_hop("rong_mot_lan")
        with mock.patch.object(claude_code, "_chay", wraps=claude_code._chay) as chay:
            self.assertEqual(claude_code.hoi("Xin chào"), "OK")
        self.assertEqual(chay.call_count, 2)
        loi_ai_web.ghi_loi.assert_not_called()
        self.assertTrue(claude_code.san_sang(), "hỏi lại được thì không tạm bỏ qua Claude")

    def test_tra_loi_rong_hai_lan_thi_bao_loi_kem_chan_doan(self):
        self.truong_hop("rong")
        with mock.patch.object(claude_code, "_chay", wraps=claude_code._chay) as chay:
            with self.assertRaises(claude_code.ClaudeCodeLoi) as cm:
                claude_code.hoi("Xin chào")
        self.assertEqual(chay.call_count, 2, "chỉ hỏi lại một lần")
        self.assertIn("trả lời rỗng", str(cm.exception))
        cd = getattr(cm.exception, "chan_doan", "")
        self.assertIn("stop_reason=end_turn", cd)
        self.assertIn("output_tokens=0", cd)
        loi_ai_web.ghi_loi.assert_called_once()
        self.assertFalse(claude_code.san_sang())

    def test_tu_choi_thi_khong_hoi_lai(self):
        self.truong_hop("tu_choi")
        with mock.patch.object(claude_code, "_chay", wraps=claude_code._chay) as chay:
            with self.assertRaisesRegex(claude_code.ClaudeCodeLoi, "từ chối"):
                claude_code.hoi("Xin chào")
        self.assertEqual(chay.call_count, 1)

    def test_thieu_tin_init_thi_khong_dung_ket_qua(self):
        self.truong_hop("khong_init")
        with self.assertRaisesRegex(claude_code.ClaudeCodeLoi, "nguồn đăng nhập"):
            claude_code.hoi("Xin chào")

    def test_gan_toi_nguong_tuan_thi_nghi_toi_gio_reset(self):
        self.truong_hop("gan_het")
        self.assertEqual(claude_code.hoi("Xin chào"), "OK", "lần này vẫn dùng được câu trả lời")
        self.assertFalse(claude_code.san_sang())
        self.assertGreater(claude_code.con_nghi_giay(), 4 * 86400, "nghỉ tới giờ reset của cửa sổ tuần")
        self.assertIn("Đang nghỉ", claude_code.ghi_chu())
        self.assertIn("95%", claude_code.ghi_chu())
        with self.assertRaises(claude_code.ClaudeCodeHetLuot):
            claude_code.hoi("lần sau")

    def test_het_han_muc_thi_het_luot_khong_ghi_bang_loi(self):
        self.truong_hop("het")
        with self.assertRaises(claude_code.ClaudeCodeHetLuot) as cm:
            claude_code.hoi("Xin chào")
        self.assertTrue(cm.exception.het_luot)
        self.assertTrue(claude_code.dang_het_luot())
        loi_ai_web.ghi_loi.assert_not_called()

    def test_chua_dang_nhap_bao_cach_sua(self):
        self.truong_hop("login")
        with self.assertRaisesRegex(claude_code.ClaudeCodeLoi, "/login"):
            claude_code.hoi("Xin chào")
        self.assertGreater(claude_code.con_tam_nghi_giay(), 0)
        self.assertIn("Tạm bỏ qua", claude_code.ghi_chu())

    def test_treo_thi_het_gio(self):
        self.truong_hop("treo")
        with self.assertRaisesRegex(claude_code.ClaudeCodeLoi, "không trả lời sau 2 giây"):
            claude_code.hoi("Xin chào", timeout=2)

    def test_tat_thi_khong_goi(self):
        claude_code.cap_nhat(enabled_=False)
        with self.assertRaisesRegex(claude_code.ClaudeCodeLoi, "đang tắt"):
            claude_code.hoi("Xin chào")
        self.assertFalse(self.log.exists())

    def test_doi_model_va_nguong(self):
        claude_code.cap_nhat(model_="sonnet", nguong_phan_tram=80)
        self.assertEqual((claude_code.model(), claude_code.nguong()), ("sonnet", 0.8))
        with self.assertRaises(HTTPException):
            claude_code.cap_nhat(model_="gpt-5")
        with self.assertRaises(HTTPException, msg="người dùng dặn không dùng Fable"):
            claude_code.cap_nhat(model_="fable")
        with self.assertRaises(HTTPException):
            claude_code.cap_nhat(nguong_phan_tram=5)


class LenhCliTest(unittest.TestCase):
    def test_lenh_khong_bare_khong_cong_cu_khong_luu_phien(self):
        with mock.patch.object(claude_code, "_read_config", return_value={}):
            lenh = claude_code._lenh("claude.exe")
        self.assertNotIn("--bare", lenh, "--bare chỉ nhận API key, không đọc đăng nhập gói")
        for co in ("-p", "--no-session-persistence", "--strict-mcp-config"):
            self.assertIn(co, lenh)
        self.assertEqual(lenh[lenh.index("--tools") + 1], "")
        self.assertEqual(lenh[lenh.index("--setting-sources") + 1], "")
        self.assertEqual(lenh[lenh.index("--model") + 1], "opus")

    def test_moi_truong_bo_bien_tinh_tien_api(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": "y", "CLAUDE_CODE_USE_BEDROCK": "1", "PATH": "p"}):
            env = claude_code._moi_truong()
        self.assertFalse({"ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK"} & set(env))
        self.assertIn("PATH", env)

    def test_tim_ban_moi_nhat_trong_extension_vscode(self):
        with tempfile.TemporaryDirectory() as tmp:
            nha = Path(tmp)
            for v in ("2.1.99", "2.1.314", "2.1.312"):
                d = nha / ".vscode" / "extensions" / f"anthropic.claude-code-{v}-win32-x64" / "resources" / "native-binary"
                d.mkdir(parents=True)
                (d / "claude.exe").write_bytes(b"")
            with mock.patch.object(Path, "home", return_value=nha), mock.patch("shutil.which", return_value=None), \
                    mock.patch.dict(os.environ, {"CLAUDE_CODE_CLI": ""}):
                self.assertIn("claude-code-2.1.314", claude_code._tim_cli())


class ChuoiDichTest(CoCliGia):
    """Claude đứng đầu; lỗi thì báo ở dòng của nó và AI sau vẫn dịch."""

    def test_claude_dung_dau_va_dich_qua_cli(self):
        cur = dich.translator_chain()
        self.assertEqual(cur["current"], "claude")
        self.assertEqual(cur["chain"][0]["id"], "claude")
        self.assertEqual(cur["chain"][0]["state"], "active")
        rep: dict = {}
        out = dich.translate_texts(["Hello", "World"], "vi", report=rep)
        self.assertEqual([o["text"] for o in out], ["cl:Hello", "cl:World"])
        self.assertEqual(rep["engine"], "claude")

    def test_bo_sot_dong_thi_hoi_lai_rieng(self):
        os.environ["FAKE_CLAUDE_BO"] = "2"
        out = dich._translate_claude(["a", "b", "c"], "vi")
        self.assertEqual([o["text"] for o in out], ["cl:a", "cl:b", "cl:c"])

    def test_claude_loi_thi_chatgpt_dich_va_loi_hien_o_dong_claude(self):
        self.truong_hop("login")
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(dich, "_translate_chatgpt", return_value=[{"text": "gpt:Hello", "src": None}]):
            rep: dict = {}
            out = dich.translate_texts(["Hello"], "vi", report=rep)
            c = dich.translator_chain()
        self.assertEqual((out[0]["text"], rep["engine"]), ("gpt:Hello", "chatgpt"))
        by = {i["id"]: i for i in c["chain"]}
        self.assertIn("/login", by["claude"]["error"])
        self.assertEqual(c["current"], "chatgpt", "Claude đang tạm bỏ qua: ChatGPT là AI đầu")
        self.assertIn("Tạm bỏ qua", by["claude"]["note"])

    def test_dich_thu_van_goi_khi_dang_tam_bo_qua(self):
        self.truong_hop("login")
        with self.assertRaises(claude_code.ClaudeCodeLoi):
            claude_code.hoi("x")
        self.assertFalse(claude_code.san_sang())
        self.truong_hop("ok")
        d = dich.test_claude_translate()
        self.assertTrue(d["ok"])
        self.assertIn("cl:Hello", d["sample"])
        self.assertTrue(claude_code.san_sang(), "dịch thử được thì hết tạm bỏ qua")

    def test_lo_to_claude_loi_thi_nguyen_lo_sang_ai_ke_khong_chia_doi(self):
        self.truong_hop("login")
        lo_gpt: list = []

        def gpt(batch, *a, **k):
            lo_gpt.append(len(batch))
            return [{"text": "g:" + b, "src": None} for b in batch]
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), mock.patch.object(dich_dai, "BATCH", 200), \
                mock.patch.object(dich_dai, "_translate_chatgpt", side_effect=gpt), mock.patch.object(dich_dai, "RETRY_PAUSE", 0):
            res = dich_dai.translate_series([f"c{i}" for i in range(200)], "vi", ra_soat=False)
        self.assertEqual(res["failed"], [])
        self.assertEqual(res["texts"][0], "g:c0")
        self.assertEqual(lo_gpt, [200], "Claude lỗi rồi bị tạm bỏ qua: ChatGPT nhận nguyên lô 200 dòng")

    def test_viet_ten_mo_ta_claude_truoc_loi_thi_chatgpt(self):
        with mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True), \
                mock.patch.object(dich, "compose_meta_chatgpt", return_value=("Tên GPT", "Mô tả", [])) as gpt, \
                mock.patch.object(dich, "compose_meta_claude", side_effect=claude_code.ClaudeCodeLoi("lỗi")) as cl:
            self.assertEqual(dich.compose_meta("t", "d", ["a"])[0], "Tên GPT")
        cl.assert_called_once()
        gpt.assert_called_once()

    def test_gan_nhan_cam_xuc_claude_dung_dau(self):
        self.assertEqual(cam_xuc.THU_TU_AI[0], "claude")
        self.assertEqual(cam_xuc.ai_san_sang()[0], "claude")


if __name__ == "__main__":
    unittest.main()
