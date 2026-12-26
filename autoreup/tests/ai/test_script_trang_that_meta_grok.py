"""Chạy ĐÚNG các script trong trang của lỗi AI web #74 đến #83 (24/11/2026), không gửi gì tới AI thật:
- script thanh soạn tin của Meta AI (`meta_web`) trên Edge/Chrome ẩn (hồ sơ tạm), với trang dựng lại đúng cấu trúc đã đo trên meta.ai: hai ô `data-testid="composer-input"`
  (`textarea` ẩn và `div[contenteditable]` hiện), nút `data-testid="composer-send-button"`; và trang lỗi mạng "AsyncSocketException ... Connection reset by peer".
- script đọc câu trả lời qua API của grok.com (`grok_web._API_TRA_LOI`) bằng Node với `fetch` và `location` giả, theo đúng dạng dữ liệu đã đo (response-node + load-responses)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.ai.services import grok_web, meta_web
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet

KHUNG_META = ('<nav><a href="/prompt/aaaaaaaa-1111-2222-3333-444444444444">Đoạn chat cũ</a></nav><main>'
              '<textarea data-testid="composer-input" placeholder="Hỏi Meta AI..." style="display:none"></textarea>'
              '<div role="textbox" data-testid="composer-input" contenteditable="true"></div>'
              '<button aria-label="Thêm file đính kèm" data-testid="composer-add-attachment-button">+</button>'
              '<button data-testid="composer-mode-dropdown-button">Tức thì</button>'
              '<button aria-label="Gửi" data-testid="composer-send-button" disabled onclick="window.__bam = (window.__bam || 0) + 1">↑</button></main>')


@unittest.skipUnless(dieu_khien_trinh_duyet.tim_trinh_duyet(), "cần Edge/Chrome để chạy script trên DOM thật")
class MetaKhungSoanTrangThatTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.thu_muc = tempfile.mkdtemp()
        cls.tt = subprocess.Popen([dieu_khien_trinh_duyet.tim_trinh_duyet(), "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={cls.thu_muc}",
                                   "--no-first-run", "--no-default-browser-check", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            cong, duong = dieu_khien_trinh_duyet._doc_cong_dieu_khien(Path(cls.thu_muc), cls.tt)
            cls.cdp = dieu_khien_trinh_duyet._KhachDevTools(f"ws://127.0.0.1:{cong}{duong}")
            ma = cls.cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            cls.sid = cls.cdp.call("Target.attachToTarget", {"targetId": ma, "flatten": True})["sessionId"]
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            cls.cdp.call("Browser.close", timeout=5)
        except Exception:
            pass
        try:
            cls.tt.wait(timeout=10)
        except Exception:
            cls.tt.kill()
        shutil.rmtree(cls.thu_muc, ignore_errors=True)

    def chay(self, bieu_thuc: str):
        r = self.cdp.call("Runtime.evaluate", {"expression": bieu_thuc, "returnByValue": True}, session=self.sid)
        if "exceptionDetails" in r:
            raise AssertionError(str(r["exceptionDetails"])[:300])
        return r.get("result", {}).get("value")

    def trang(self, html: str = KHUNG_META):
        self.chay("document.body.innerHTML = " + json.dumps(html) + "; window.__bam = 0; true")

    def test_nut_gui_doc_theo_data_testid_tat_bat_va_bam(self):
        self.trang()
        self.assertEqual(json.loads(self.chay(meta_web._SEND_STATE)), {"disabled": True}, "ô trống: nút Gửi có nhưng tắt")
        self.chay("document.querySelector('[data-testid=composer-send-button]').disabled = false")
        self.assertEqual(json.loads(self.chay(meta_web._SEND_STATE)), {"disabled": False})
        self.assertIs(self.chay(meta_web._SEND_CLICK), True)
        self.assertEqual(self.chay("window.__bam"), 1)

    def test_dang_tra_loi_la_nut_dung_thi_khong_co_nut_gui(self):
        self.trang(KHUNG_META.replace('<button aria-label="Gửi" data-testid="composer-send-button" disabled', '<button aria-label="Dừng" data-testid="composer-stop-button"'))
        self.assertIsNone(self.chay(meta_web._SEND_STATE))
        self.assertIs(self.chay(meta_web._SEND_CLICK), False)
        self.trang(KHUNG_META.replace('aria-label="Gửi" data-testid="composer-send-button"', 'aria-label="Dừng" data-testid="composer-send-button"'))
        self.assertIsNone(self.chay(meta_web._SEND_STATE), "nút mang nhãn Dừng không phải nút Gửi dù cùng data-testid")

    def test_khong_co_data_testid_thi_tim_theo_nhan_gui_hoac_send(self):
        self.trang(KHUNG_META.replace(' data-testid="composer-send-button"', '').replace('aria-label="Gửi"', 'aria-label="Send"'))
        self.assertEqual(json.loads(self.chay(meta_web._SEND_STATE)), {"disabled": True})

    def test_focus_vao_khung_soan_hien_khong_phai_textarea_an(self):
        self.trang()
        self.chay("document.querySelector('textarea').focus(); true")              # cách cũ: không có tác dụng vì textarea bị ẩn
        self.assertNotEqual(self.chay("document.activeElement.tagName"), "TEXTAREA")
        self.assertIs(self.chay(meta_web._js(meta_web._FOCUS_O_NHAP)), True)
        self.assertEqual(self.chay("document.activeElement.isContentEditable && document.activeElement.getAttribute('data-testid')"), "composer-input")

    def test_so_ky_tu_trong_o_va_chan_doan_thanh_soan_tin(self):
        self.trang()
        self.chay("document.querySelector('[contenteditable]').innerText = 'xin chào'; true")
        self.assertEqual(self.chay(meta_web._js(meta_web._O_NHAP_CON)), 8)
        cd = self.chay(meta_web._js(meta_web._CHAN_DOAN_SOAN))
        self.assertIn("soạn:8", cd)
        self.assertIn("composer-send-button|Gửi(tắt)", cd)
        self.assertNotIn("xin chào", cd, "chẩn đoán không chứa nội dung tin")

    def test_trang_loi_mang_cua_meta(self):
        self.trang("AsyncSocketException: Network error, type = Network error, errno = 104 (Connection reset by peer)")
        st = json.loads(self.chay(meta_web._js(meta_web._STATE_SCRIPT)))
        self.assertFalse(st["input"])
        self.assertIn("Connection reset by peer", st["loi_mang"])
        self.trang()
        st = json.loads(self.chay(meta_web._js(meta_web._STATE_SCRIPT)))
        self.assertTrue(st["input"])
        self.assertEqual(st["loi_mang"], "")
        self.trang(KHUNG_META + "<p>Nhân vật nói: Network error, errno = 104 rồi</p>")
        self.assertEqual(json.loads(self.chay(meta_web._js(meta_web._STATE_SCRIPT)))["loi_mang"], "", "trang có ô nhập: chữ trong đoạn chat không phải trang lỗi")


class GrokApiTraLoiNodeTest(unittest.TestCase):
    """`_API_TRA_LOI` bằng Node, `fetch` giả theo đúng dữ liệu đã đo 24/11/2026: `response-node` trả `responseNodes` [{responseId, sender: human|assistant,
    parentResponseId}], `load-responses` (POST {responseIds}) trả `responses` [{responseId, message, sender, parentResponseId, partial, ...}]."""

    DU = "\n".join(f"{k}|binh_thuong" for k in range(1, 121))
    HARNESS = """
const script = require('fs').readFileSync(process.argv[2], 'utf8');
const [mode, du] = [process.argv[3], process.argv[4]];
global.location = {pathname: mode === 'khong_ma_cuoc' ? '/' : '/c/b058ccae-b7cc-4787-8d00-000000000000'};
const R = {
  h1: {responseId: 'h1', sender: 'human', message: '(ref-cu)\\nlời nhờ cũ'},
  a1: {responseId: 'a1', sender: 'assistant', parentResponseId: 'h1', message: '1|vui'},
  h2: {responseId: 'h2', sender: 'human', parentResponseId: 'a1', message: '(ref-moi)\\nlời nhờ mới'},
  a2: {responseId: 'a2', sender: 'assistant', parentResponseId: 'h2', message: du, partial: mode === 'dang_viet'},
};
const goi = [];
global.fetch = async (url, opt) => {
  opt = opt || {};
  goi.push([opt.method || 'GET', url.split('?')[0]]);
  if (mode === 'loi_500') return {ok: false, status: 500, json: async () => ({})};
  if (url.includes('/response-node')) {
    const nodes = ['h1', 'a1', 'h2'].concat(mode === 'chua_tra_loi' ? [] : ['a2']).map((k) => ({responseId: k, sender: R[k].sender, parentResponseId: R[k].parentResponseId}));
    return {ok: true, status: 200, json: async () => ({responseNodes: nodes})};
  }
  const ids = JSON.parse(opt.body).responseIds;
  return {ok: true, status: 200, json: async () => ({responses: ids.map((k) => R[k]).filter(Boolean)})};
};
(async () => { const out = await eval(script); console.log(JSON.stringify({out: JSON.parse(out), goi})); })();
"""

    def chay(self, ma: str, mode: str = "ok"):
        node = shutil.which("node")
        if not node:
            self.skipTest("không có Node")
        with tempfile.TemporaryDirectory() as tmp:
            js, kb = Path(tmp) / "h.js", Path(tmp) / "s.js"
            js.write_text(self.HARNESS, encoding="utf-8")
            kb.write_text(grok_web._API_TRA_LOI.replace("__MA__", json.dumps(ma)), encoding="utf-8")
            p = subprocess.run([node, str(js), str(kb), mode, self.DU], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        d = json.loads(p.stdout.strip().splitlines()[-1])
        return d["out"], d["goi"]

    def test_lay_dung_cau_tra_loi_cua_luot_co_ma(self):
        out, goi = self.chay("ref-moi")
        self.assertEqual(out, {"msg": self.DU, "partial": False})
        self.assertEqual(len(out["msg"].splitlines()), 120, "chữ gốc đủ 120 dòng dù trang chỉ hiện 40")
        self.assertEqual(goi, [["GET", "/rest/app-chat/conversations/b058ccae-b7cc-4787-8d00-000000000000/response-node"],
                               ["POST", "/rest/app-chat/conversations/b058ccae-b7cc-4787-8d00-000000000000/load-responses"]])
        out, _ = self.chay("ref-cu")
        self.assertEqual(out["msg"], "1|vui", "lượt cũ trong cùng cuộc trò chuyện")

    def test_cac_truong_hop_khong_co_cau_tra_loi(self):
        self.assertIn("không thấy tin có mã", self.chay("ref-khac")[0]["loi"])
        self.assertIn("chưa có câu trả lời", self.chay("ref-moi", "chua_tra_loi")[0]["loi"])
        self.assertTrue(self.chay("ref-moi", "dang_viet")[0]["partial"])
        self.assertIn("500", self.chay("ref-moi", "loi_500")[0]["loi"])
        self.assertIn("mã cuộc trò chuyện", self.chay("ref-moi", "khong_ma_cuoc")[0]["loi"])


if __name__ == "__main__":
    unittest.main()
