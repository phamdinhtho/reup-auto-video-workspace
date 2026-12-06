"""Qwen (ai/services/qwen_web.py): nơi THAY Grok khi Grok báo hết lượt (13/11/2026). Cdp giả, không mở trình duyệt, không đụng data/ thật.
Phần Grok liên quan: lỗi `GrokHetLuot`, thời gian nghỉ khi hết lượt. Phần đọc chữ: thứ tự Grok → Qwen → DeepSeek trong `doc_chu`."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.ai.services import chat_web, grok_web, loi_ai_web, qwen_web as q
from backend.phu_de.services import doc_chu

CU = "https://chat.qwen.ai/c/0123456789abcdef"
MOI = "https://chat.qwen.ai/c/fedcba9876543210"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 50


class Isolated(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        for p in (mock.patch.object(q, "CONFIG_FILE", d / "qwenweb.json"), mock.patch.object(grok_web, "CONFIG_FILE", d / "grokweb.json"),
                  mock.patch.object(q, "_close_session"), mock.patch.object(grok_web, "_close_session")):
            p.start()
            self.addCleanup(p.stop)
        self.dir = d


class CauHinhTest(Isolated):
    def test_chua_dang_nhap_thi_chua_san_sang(self):
        self.assertFalse(q.da_dang_nhap())
        self.assertFalse(q.san_sang())
        self.assertEqual(q.status()["het_luot_con"], 0)

    def test_dang_nhap_roi_thi_san_sang_va_het_luot_thi_nghi(self):
        q._update_config(logged_in_at="2026-11-13T10:00:00")
        self.assertTrue(q.san_sang())
        err = q._het_luot()
        self.assertIsInstance(err, q.QwenHetLuot)
        self.assertTrue(err.het_luot)
        self.assertFalse(q.san_sang(), "hết lượt thì nghỉ, không dùng thay Grok nữa")
        self.assertTrue(q.da_dang_nhap())
        self.assertGreater(q.status()["het_luot_con"], 0)
        q._xoa_het_luot()
        self.assertTrue(q.san_sang())

    def test_chi_nho_dia_chi_cuoc_dung_dinh_dang(self):
        q.set_last_session_url("https://chat.qwen.ai/")
        q.set_last_session_url("https://evil.example/c/abc")
        self.assertEqual(q.get_last_session_url(), "")
        q.set_last_session_url(CU)
        self.assertEqual(q.get_last_session_url(), CU)
        q.clear_last_session_url()
        self.assertEqual(q.get_last_session_url(), "")


class GrokHetLuotTest(Isolated):
    def test_het_luot_ghi_thoi_gian_nghi_va_bo_duoc(self):
        self.assertFalse(grok_web.dang_het_luot())
        err = grok_web._het_luot()
        self.assertIsInstance(err, grok_web.GrokHetLuot)
        self.assertIsInstance(err, grok_web.GrokWebError, "code cũ bắt GrokWebError vẫn bắt được")
        self.assertTrue(err.het_luot)
        self.assertFalse(grok_web.GrokWebError("x").het_luot)
        self.assertTrue(grok_web.dang_het_luot())
        st = grok_web.status()
        self.assertGreater(st["het_luot_con"], 0)
        self.assertNotEqual(st["het_luot_luc"], "")
        after = grok_web.bo_het_luot()
        self.assertEqual(after["het_luot_con"], 0)
        self.assertFalse(grok_web.dang_het_luot())

    def test_thoi_gian_nghi_het_han_thi_dung_lai_duoc(self):
        grok_web._het_luot()
        with mock.patch.object(grok_web.time, "time", return_value=grok_web.time.time() + grok_web.NGHI_SAU_HET_LUOT + 5):
            self.assertFalse(grok_web.dang_het_luot())


class FakeQwen:
    """Trang Qwen giả: trạng thái trang, thẻ đính kèm theo kịch bản, câu trả lời theo từng lần đọc."""

    def __init__(self, state=None, dinh_kem=None, pages=None, href=CU, co_o_file=True, enter_gui=True, menu_ok=True):
        self.state = state or {"input": True, "login_cta": False, "files": [{"accept": "", "multiple": True}]}
        self.dinh_kem = list(dinh_kem or [])        # trạng thái {n, busy, send} SAU khi đính file (số tuyệt đối)
        self.pages = list(pages or [])
        self.href = href
        self.co_o_file = co_o_file                  # bấm "Upload attachment" có mở hộp chọn file (sự kiện fileChooserOpened) không
        self.menu_ok = menu_ok                      # tìm thấy nút menu / mục tải file để bấm không
        self.chuot: list = []
        self.enter_gui = enter_gui                  # Enter có gửi được tin không (False: phải bấm nút Gửi)
        self.files: list = []
        self.typed = ""
        self.sent = False
        self.clicks = 0
        self.navigated: list = []
        self.intercept: list = []
        self.loi_nen = ""                           # thông báo lỗi đã hiện sẵn trên trang TRƯỚC khi đính file (mức nền)
        self.n_doc = 0                              # số lần trang bị đọc trạng thái đính kèm SAU khi đã chọn file
        self.n_doc_khi_go = None                    # đã đọc bao nhiêu lần thì câu hỏi được gõ vào (câu hỏi chỉ được gõ sau khi file lên xong)

    def cho_su_kien(self, method, timeout=8.0):
        return {"backendNodeId": 22, "mode": "selectMultiple"} if self.co_o_file else None

    def xoa_su_kien(self, method=None):
        return None

    def trang(self) -> str:
        if not (self.typed and self.sent):
            return ""                               # chữ đang gõ trong textarea KHÔNG nằm trong innerText của trang, chỉ tin đã gửi mới hiện
        tra_loi = self.pages.pop(0) if len(self.pages) > 1 else (self.pages[0] if self.pages else "")
        return self.typed + "\n" + tra_loi

    def eval(self, cdp, sid, expression, timeout=20):
        if "login_cta" in expression:
            return json.dumps(self.state)
        if "getBoundingClientRect" in expression:    # tìm toạ độ để bấm chuột thật (`_toa_do`): menu và mục "Upload attachment" luôn có, trừ khi kịch bản cho hỏng
            return json.dumps([10, 20]) if self.menu_ok else None
        if "const busy" in expression:
            if not self.files:
                return json.dumps({"n": 0, "busy": 0, "send": None, "loi": self.loi_nen})
            self.n_doc += 1
            st = self.dinh_kem.pop(0) if len(self.dinh_kem) > 1 else (self.dinh_kem[0] if self.dinh_kem else {"n": 0, "busy": 0, "send": None})
            return json.dumps(st)
        if "b.click()" in expression:
            self.clicks += 1
            self.sent = True
            return True
        if "e.focus()" in expression:
            return True
        if expression == "location.href":
            return self.href
        if "input[type=file]" in expression:         # `grok_web._cuoc_dung_duoc`: không trả gì thì không kết luận cuộc hỏng
            return None
        if "document.body.innerText.length" in expression:
            return len(self.typed)
        if "document.body.innerText" in expression:
            return self.trang()
        return None

    def call(self, method, params=None, session=None, timeout=None):
        if method == "DOM.getDocument":
            return {"root": {"nodeId": 1}}
        if method == "Page.setInterceptFileChooserDialog":
            self.intercept.append(params["enabled"])
        if method == "Input.insertText":
            self.n_doc_khi_go = self.n_doc
        if method == "Input.dispatchMouseEvent":
            self.chuot.append(params["type"])
        if method == "DOM.setFileInputFiles":
            assert params.get("backendNodeId") == 22, "file phải được nhét vào ô của hộp chọn file đã chặn, không phải ô input có sẵn"
            self.files = list(params["files"])
        if method == "Input.insertText":
            self.typed = params["text"]
        if method == "Page.navigate":
            self.navigated.append(params["url"])
        return {}


class MoTrangTest(Isolated):
    def chay(self, state):
        fake = FakeQwen(state=state)
        clock = {"t": 0.0}

        def now():
            clock["t"] += 1.0
            return clock["t"]
        with mock.patch.object(q.chat_web, "_eval", fake.eval), mock.patch.object(q.time, "sleep", lambda s: None), mock.patch.object(q.time, "time", now):
            return q._open(mock.Mock(call=fake.call), "sid")

    def test_da_dang_nhap_thi_tra_trang_thai(self):
        self.assertTrue(q.signed_in(self.chay({"input": True, "login_cta": False})))

    def test_khach_bi_hoi_dang_nhap_la_chua_dang_nhap(self):
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay({"input": True, "login_cta": True})
        self.assertIn("Chưa đăng nhập Qwen", str(cm.exception))

    def test_khong_co_o_nhap_la_giao_dien_doi(self):
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay({"input": False, "login_cta": False})
        self.assertIn("QWEN_INPUT_SELECTOR", str(cm.exception))


class HoiQwenTest(Isolated):
    SAN_SANG = [{"n": 2, "busy": 1, "send": False}, {"n": 2, "busy": 0, "send": True}]

    def setUp(self):
        super().setUp()
        q._update_config(logged_in_at="2026-11-13T10:00:00")

    def chay(self, ham, fake, **kw):
        cdp = mock.Mock()
        cdp.call.side_effect = fake.call
        cdp.cho_su_kien.side_effect = lambda *a, **k: fake.cho_su_kien(*a, **k)
        cdp.xoa_su_kien.side_effect = lambda *a, **k: fake.xoa_su_kien(*a, **k)
        if hasattr(fake, "lay_su_kien"):
            cdp.lay_su_kien.side_effect = lambda *a, **k: fake.lay_su_kien(*a, **k)
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]

        def enter(c, s):
            if fake.enter_gui:
                fake.sent = True
        mo = []
        with mock.patch.object(q, "_page", return_value=(cdp, "sid")), mock.patch.object(q, "_open", lambda c, s, url=q.URL: mo.append(url) or {}), \
                mock.patch.object(q.chat_web, "_eval", fake.eval), mock.patch.object(q.chat_web, "_press_enter", enter), \
                mock.patch.object(q.time, "sleep", lambda s: None), mock.patch.object(q.time, "time", now):
            self.mo = mo
            return ham(**kw)

    # ---- đọc chữ
    def test_ocr_dinh_anh_cho_len_xong_gui_va_doc_cac_dong(self):
        fake = FakeQwen(dinh_kem=self.SAN_SANG, pages=["(đang trả lời)", "1 | 你好\n2 | 再见\nDONE"], href=CU)
        out = self.chay(q.ocr_images, fake, images=[PNG, PNG], languages="Chinese", counts=[2, 1])
        self.assertEqual(out, ["你好", "再见", ""])
        self.assertEqual(len(fake.files), 2)
        self.assertTrue(all(f.endswith(".png") for f in fake.files))
        self.assertEqual(fake.intercept, [True, False], "chặn hộp chọn file khi bấm, rồi trả lại như cũ")
        self.assertEqual(fake.chuot.count("mousePressed"), 2, "bấm chuột thật hai lần: nút menu rồi mục Upload attachment")
        self.assertIn("numbered 1 to 3", fake.typed)
        self.assertEqual(q.get_last_session_url(), CU, "nhớ cuộc trò chuyện để lần sau dùng lại")
        self.assertTrue(q._last["ok"])

    def test_anh_khong_hien_the_dinh_kem_la_loi_ro_va_khong_gui(self):
        fake = FakeQwen(dinh_kem=[{"n": 0, "busy": 0, "send": False}])
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.ocr_images, fake, images=[PNG], counts=[1])
        self.assertIn("không hiện file vừa đính", str(cm.exception))
        self.assertEqual(fake.typed, "")

    def test_gioi_han_so_anh_va_kiem_tra_dau_vao(self):
        with self.assertRaises(q.QwenWebError):
            q.ocr_images([PNG] * (q.OCR_IMAGES_MAX + 1))
        with self.assertRaises(q.QwenWebError):
            q.ocr_images([PNG], "Chinese", [1, 1])
        with self.assertRaises(q.QwenWebError):
            q.ocr_images([b""], "Chinese", [1])
        self.assertEqual(q.ocr_images([]), [])

    def test_ocr_bao_het_luot_thi_nem_loi_rieng_va_nghi_qwen(self):
        fake = FakeQwen(dinh_kem=self.SAN_SANG, pages=["x", "You have reached the daily usage limit. Please try again tomorrow."])
        with self.assertRaises(q.QwenHetLuot):
            self.chay(q.ocr_images, fake, images=[PNG], counts=[1])
        self.assertTrue(q._read_config().get("het_luot_den"), "đã ghi thời gian nghỉ (đồng hồ giả của test nên không đo bằng san_sang)")

    def test_tra_loi_khong_co_done_la_loi(self):
        fake = FakeQwen(dinh_kem=self.SAN_SANG[:1] + [{"n": 2, "busy": 0, "send": True}], pages=["1 | 你好"])
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.ocr_images, fake, images=[PNG, PNG], counts=[1, 1])
        self.assertIn("không trả lời đúng định dạng", str(cm.exception))

    # ---- nghe âm thanh
    def mp3(self) -> str:
        p = self.dir / "nghe-0-0.mp3"
        p.write_bytes(b"ID3" + b"\0" * 100)
        return str(p)

    def test_nghe_gui_mot_file_va_tra_ve_chu_sau_tin_vua_gui(self):
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["(đang nghe)", "0.5 | vui | 你好\n3 | gian | 你敢骗我\nDONE"], href=MOI)
        bao = []
        text = self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="LOI NHO NGHE", theo_doi=bao.append)
        self.assertIn("你敢骗我", text)
        self.assertTrue(q.NGHE_DONE_RE.search(text))
        self.assertEqual(len(fake.files), 1)
        self.assertIn("LOI NHO NGHE", fake.typed)
        self.assertEqual(q.get_last_session_url(), MOI)
        self.assertTrue(any("Qwen" in t for t in bao))

    def test_enter_khong_gui_thi_bam_nut_gui(self):
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["0 | vui | 你好\nDONE"], enter_gui=False)
        text = self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("DONE", text)
        self.assertEqual(fake.clicks, 1)

    def test_khong_gui_duoc_la_loi_nhac_den_selector(self):
        class KhongGui(FakeQwen):
            def eval(self, cdp, sid, expression, timeout=20):
                if "b.click()" in expression:
                    return False
                return super().eval(cdp, sid, expression, timeout)
        fake = KhongGui(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["x"], enter_gui=False)
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("QWEN_SEND_SELECTOR", str(cm.exception))

    def test_file_khong_ton_tai(self):
        with self.assertRaises(q.QwenWebError):
            q.nghe_am_thanh(str(self.dir / "khong-co.mp3"), "P")

    def test_nghe_bao_het_luot(self):
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["x", "Daily usage limit reached for this model."])
        with self.assertRaises(q.QwenHetLuot):
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")

    def test_huy_giua_chung_di_thang_len(self):
        def huy():
            raise RuntimeError("Đã huỷ")
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["x"])
        with self.assertRaises(RuntimeError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P", kiem_tra_huy=huy)
        self.assertNotIsInstance(cm.exception, q.QwenWebError)

    # ---- chờ upload xong rồi mới hỏi, upload thất bại thì báo
    def test_cho_het_dau_dang_tai_roi_moi_go_cau_hoi_va_bao_tien_do(self):
        dang_tai = {"n": 1, "busy": 1, "send": True}
        xong = {"n": 1, "busy": 0, "send": True}
        fake = FakeQwen(dinh_kem=[dang_tai] * 12 + [xong], pages=["0 | vui | 你好\nDONE"])
        bao = []
        self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P", theo_doi=bao.append)
        self.assertGreaterEqual(fake.n_doc_khi_go, 12 + q.DINH_KEM_YEN, "còn biểu tượng đang tải thì chưa được hỏi; hết rồi còn đợi đủ vài lần đọc liên tiếp cho chắc")
        tai = [t for t in bao if "đang tải file lên Qwen" in t]
        self.assertGreaterEqual(len(tai), 2, "báo tiến độ trong lúc chờ (Qwen xử lý lâu)")
        self.assertTrue(any("giây" in t for t in tai))

    def test_trang_bao_loi_dinh_dang_thi_thong_bao_nguyen_van_va_khong_gui(self):
        loi = "The selected model or feature does not support the file type you uploaded."
        fake = FakeQwen(dinh_kem=[{"n": 0, "busy": 0, "loi": loi}])
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("từ chối file", str(cm.exception))
        self.assertIn("does not support the file type", str(cm.exception))
        self.assertIsNone(fake.n_doc_khi_go, "upload lỗi thì không gõ và không gửi câu hỏi")
        self.assertFalse(q._last["ok"], "lỗi được ghi để thẻ Qwen hiện")
        self.assertFalse(q._read_config().get("tai_len_hong_den"), "định dạng không hỗ trợ là lỗi của file này, không phải Qwen hỏng tải lên: không nghỉ gửi file")

    def test_the_file_o_trang_thai_loi_la_loi_ro(self):
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "chip_loi": 1}])
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("báo lỗi khi tải file lên", str(cm.exception))
        self.assertIsNone(fake.n_doc_khi_go)

    def test_thong_bao_loi_co_san_tu_truoc_khong_bi_nham_la_loi_cua_lan_nay(self):
        cu = "Some old error"
        fake = FakeQwen(dinh_kem=[{"n": 0, "busy": 0, "loi": cu}, {"n": 1, "busy": 0, "loi": cu}], pages=["0 | vui | 你好\nDONE"])
        fake.loi_nen = cu                                           # thông báo đó đã hiện sẵn trước khi đính file: không phải lỗi của lần tải này
        text = self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("DONE", text)

    def test_file_rong_bi_chan_truoc_khi_mo_menu(self):
        rong = self.dir / "rong.mp3"
        rong.write_bytes(b"")
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0}])
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=str(rong), prompt="P")
        self.assertIn("bị rỗng", str(cm.exception))
        self.assertEqual((fake.intercept, fake.chuot), ([], []), "không mở menu, không bấm gì")

    def test_tai_len_mai_khong_xong_thi_bao_het_gio_va_khong_gui(self):
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 1, "send": True}])
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("chưa tải xong file", str(cm.exception))
        self.assertIn("chưa gửi câu hỏi", str(cm.exception))
        self.assertIsNone(fake.n_doc_khi_go)

    # ---- cuộc cũ
    def test_cuoc_cu_khong_dinh_duoc_file_thi_mo_cuoc_moi_va_hoi_lai_mot_lan(self):
        q.set_last_session_url(CU)
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["0 | vui | 你好\nDONE"], href=MOI)
        goi = {"n": 0}

        def cho(method, timeout=8.0):
            goi["n"] += 1
            return None if goi["n"] <= 2 else {"backendNodeId": 22}                 # hai lần thử ở cuộc cũ không mở được hộp chọn file, cuộc mới thì được
        fake.cho_su_kien = cho
        text = self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("DONE", text)
        self.assertEqual(self.mo, [CU, q.URL], "mở cuộc cũ rồi cuộc mới, đúng hai lần")
        self.assertEqual(q.get_last_session_url(), MOI)

    def test_khong_mo_duoc_menu_o_cuoc_moi_la_loi_ro(self):
        fake = FakeQwen(menu_ok=False)
        with self.assertRaises(q.QwenWebError) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("Upload attachment", str(cm.exception))
        self.assertIn("QWEN_MENU_SELECTOR", str(cm.exception))
        self.assertEqual(fake.typed, "", "không đính được file thì không gửi tin")
        self.assertEqual(fake.intercept[-1], False)

    # ---- tải file lên hỏng: "Upload failed" (lỗi AI web #55, 20/11/2026)
    UPLOAD_FAILED = "Upload failed. Please try again after your network connection is restored."

    def test_upload_failed_thi_nghi_gui_file_va_lan_sau_bo_qua_ngay(self):
        # Đã đo: hỏng cả ở cuộc mới với mp3 8 giây; mỗi lần mất ~60 giây chờ thẻ file. Nghe bù gọi 3 khoảng x 2 lượt nên một video mất 7 lần chờ như vậy.
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 1}, {"n": 1, "busy": 0, "loi": self.UPLOAD_FAILED, "chip_loi": 1}])
        with self.assertRaises(q.QwenTaiLenHong) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertIn("Upload failed", str(cm.exception))
        self.assertIn("Tạm ngưng gửi file", str(cm.exception))
        self.assertIsNone(fake.n_doc_khi_go, "tải lên hỏng thì không gửi câu hỏi")
        self.assertTrue(q._read_config().get("tai_len_hong_den"))
        self.assertIn("Upload failed", q._read_config().get("tai_len_hong_loi"))
        self.assertIsNotNone(loi_ai_web.phan_loai(cm.exception), "lần hỏng THẬT vẫn được ghi vào bảng lỗi AI web")
        for ham, kw in ((q.nghe_am_thanh, {"path": self.mp3(), "prompt": "P"}), (q.ocr_images, {"images": [PNG], "counts": [1]})):
            sau = FakeQwen(dinh_kem=self.SAN_SANG, pages=["0 | vui | 你好\nDONE"])
            with self.subTest(ham.__name__), self.assertRaises(q.QwenTaiLenHong) as cm2:
                self.chay(ham, sau, **kw)
            self.assertEqual((self.mo, sau.navigated, sau.files), ([], [], []), "đang nghỉ thì không mở trang, không đính file (khỏi chờ ~60 giây để hỏng lại)")
            self.assertIn("đang nghỉ gửi file", str(cm2.exception))
            self.assertTrue(cm2.exception.tam_nghi, "đọc chữ trên hình chuyển ngay sang nơi khác, không thử lại Qwen")
            self.assertIsNone(loi_ai_web.phan_loai(cm2.exception), "lần bỏ qua nhanh không ghi thêm vào bảng lỗi")

    def test_upload_failed_kem_yeu_cau_mang_trong_chan_doan(self):
        # Lỗi #58 (21/11/2026): câu báo của trang không nói bước nào hỏng; lỗi mang theo các yêu cầu mạng của tab lúc tải lên (chỉ máy chủ + mã + thời gian).
        class CoMang(FakeQwen):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.lenh: list = []
                self.da_phat = False

            def call(self, method, params=None, session=None, timeout=None):
                self.lenh.append(method)
                return super().call(method, params, session, timeout)

            def lay_su_kien(self, tien_to):
                if not self.files or self.da_phat:
                    return []
                self.da_phat = True
                return GhiMangTest.SU_KIEN_PUT_BI_HUY
        fake = CoMang(dinh_kem=[{"n": 1, "busy": 1}, {"n": 1, "busy": 0, "loi": self.UPLOAD_FAILED, "chip_loi": 1}])
        with self.assertRaises(q.QwenTaiLenHong) as cm:
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        cd = cm.exception.chan_doan
        self.assertIn("PUT qwen-webui-prod.oss-accelerate.aliyuncs.com → bị trang huỷ (net::ERR_ABORTED) sau 60 giây", cd)
        self.assertNotIn("Signature", cd)
        self.assertNotIn("Chẩn đoán", str(cm.exception), "thông báo lỗi không đổi (gộp lỗi trùng theo thông báo)")
        self.assertIn("Chẩn đoán: Yêu cầu mạng lúc tải file lên", loi_ai_web._chi_tiet(cm.exception, {}))
        self.assertLess(fake.lenh.index("Network.enable"), fake.lenh.index("DOM.setFileInputFiles"), "bật ghi mạng TRƯỚC khi chọn file")
        self.assertEqual(fake.lenh[-1], "Network.disable", "tắt ghi mạng khi xong")

    def test_tai_len_duoc_thi_tat_ghi_mang_va_khong_doc_noi_dung_phan_hoi(self):
        class CoMang(FakeQwen):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.lenh: list = []

            def call(self, method, params=None, session=None, timeout=None):
                self.lenh.append(method)
                return super().call(method, params, session, timeout)

            def lay_su_kien(self, tien_to):
                return []
        fake = CoMang(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["0 | vui | 你好\nDONE"])
        self.assertIn("DONE", self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P"))
        self.assertIn("Network.disable", fake.lenh)
        self.assertNotIn("Network.getResponseBody", fake.lenh, "tải lên được thì không đọc phản hồi nào (phản hồi xin quyền tải lên chứa khoá tạm)")
        self.assertLess(fake.lenh.index("Network.disable"), fake.lenh.index("Input.insertText"), "tắt ghi mạng trước khi gõ câu hỏi")

    def test_the_file_do_khong_kem_thong_bao_cung_nghi_gui_file(self):
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "chip_loi": 1}])
        with self.assertRaises(q.QwenTaiLenHong):
            self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertTrue(q._read_config().get("tai_len_hong_den"))

    def test_dang_nghi_gui_file_thi_khong_thay_grok_nhung_dich_chu_van_dung(self):
        from backend.ai.services import dich
        q._tai_len_hong(self.UPLOAD_FAILED)
        self.assertTrue(q.dang_hong_tai_len())
        self.assertFalse(q.san_sang(), "nghe âm thanh / đọc chữ (gửi file) bỏ qua Qwen")
        st = q.status()
        self.assertGreater(st["tai_len_hong_con"], 0)
        self.assertIn("Upload failed", st["tai_len_hong_loi"])
        self.assertTrue(dich._web_khac_san_sang("qwen"), "dịch chữ không gửi file nên vẫn dùng Qwen")
        q.xoa_tai_len_hong()
        self.assertTrue(q.san_sang())
        self.assertEqual(q.status()["tai_len_hong_con"], 0)

    def test_het_gio_nghi_thi_thu_lai_va_tai_len_duoc_thi_bo_dau_nghi(self):
        q._update_config(tai_len_hong_den=0.5, tai_len_hong_luc="2026-11-20T11:30:00", tai_len_hong_loi=self.UPLOAD_FAILED)   # đã hết hạn theo đồng hồ giả của `chay`
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["0 | vui | 你好\nDONE"])
        self.assertIn("DONE", self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P"))
        self.assertIsNone(q._read_config().get("tai_len_hong_den"))
        self.assertIsNone(q._read_config().get("tai_len_hong_loi"))

    def test_lan_hoi_thanh_cong_bo_thoi_gian_nghi(self):
        q._het_luot()
        self.assertFalse(q.san_sang())
        fake = FakeQwen(dinh_kem=[{"n": 1, "busy": 0, "send": True}], pages=["0 | vui | 你好\nDONE"])
        self.chay(q.nghe_am_thanh, fake, path=self.mp3(), prompt="P")
        self.assertTrue(q.san_sang())


def _yc(ma, url, pt="POST", loai="XHR", ts=100.0, sid="sid"):
    return {"method": "Network.requestWillBeSent", "sessionId": sid,
            "params": {"requestId": ma, "type": loai, "timestamp": ts, "request": {"url": url, "method": pt}}}


def _ma(ma, status, sid="sid"):
    return {"method": "Network.responseReceived", "sessionId": sid, "params": {"requestId": ma, "response": {"status": status}}}


def _xong(ma, ts, sid="sid"):
    return {"method": "Network.loadingFinished", "sessionId": sid, "params": {"requestId": ma, "timestamp": ts}}


def _hong(ma, ts, loi, huy=False, sid="sid"):
    return {"method": "Network.loadingFailed", "sessionId": sid, "params": {"requestId": ma, "timestamp": ts, "errorText": loi, "canceled": huy}}


PUT_DA_KY = ("https://qwen-webui-prod.oss-accelerate.aliyuncs.com/user-7781234/nghe-0-0.mp3?OSSAccessKeyId=STS.NTxyzABCDEF0123456789&Expires=1795205349"
             "&Signature=SECRETsig%2Babc&security-token=CAIS-VERY-LONG-TOKEN-0123456789")


class GhiMangTest(unittest.TestCase):
    """`qwen_web._GhiMang`: tóm tắt yêu cầu mạng lúc tải file lên, không giữ chuỗi truy vấn hay khoá tạm."""

    SU_KIEN_PUT_BI_HUY = [
        _yc("1", "https://chat.qwen.ai/api/v2/files/getstsToken?x=1", ts=100.0), _ma("1", 200), _xong("1", 100.3),
        _yc("2", PUT_DA_KY, pt="PUT", ts=100.5), _hong("2", 160.5, "net::ERR_ABORTED", huy=True),
        _yc("3", "https://chat.qwen.ai/static/logo.png", pt="GET", loai="Image", ts=100.6),           # ảnh của trang: bỏ
        _yc("4", "data:image/png;base64,AAAA", pt="GET", loai="Fetch", ts=100.7),                      # không phải http(s): bỏ
        _yc("5", "https://other.example.com/x", ts=100.8, sid="tab-khac"),                             # tab khác: bỏ
    ]

    def cdp(self, su_kien, than=None):
        class Cdp:
            def __init__(self):
                self.lenh, self.su_kien = [], list(su_kien)

            def call(self, method, params=None, session=None, timeout=None):
                self.lenh.append((method, (params or {}).get("requestId")))
                if method == "Network.getResponseBody":
                    b = (than or {}).get(params["requestId"])
                    if b is None:
                        raise RuntimeError("No resource with given identifier found")
                    return {"body": b, "base64Encoded": False}
                return {}

            def lay_su_kien(self, tien_to):
                ds, self.su_kien = self.su_kien, []
                return ds
        return Cdp()

    def ghi(self, cdp):
        """Bật ghi (lúc bật, sự kiện cũ bị bỏ); test đặt `cdp.su_kien` SAU đó là các sự kiện đến trong lúc tải lên."""
        g = q._GhiMang(cdp, "sid")
        g.bat()
        return g

    def test_tom_tat_dua_yeu_cau_hong_len_truoc_va_khong_lo_khoa(self):
        sts_thanh_cong = json.dumps({"success": True, "data": {"access_key_id": "STS.NTxyzABCDEF0123456789", "access_key_secret": "SECRETKEY0123456789abcdef",
                                                                "security_token": "CAIS-VERY-LONG-TOKEN-0123456789", "code": "ok-but-not-an-error"}})
        c = self.cdp([], than={"1": sts_thanh_cong})
        g = self.ghi(c)
        c.su_kien = list(self.SU_KIEN_PUT_BI_HUY)
        s = g.tom_tat()
        self.assertTrue(s.startswith("Yêu cầu mạng lúc tải file lên: PUT qwen-webui-prod.oss-accelerate.aliyuncs.com → bị trang huỷ (net::ERR_ABORTED) sau 60 giây; "), s)
        self.assertIn("POST chat.qwen.ai/api/v2/files/getstsToken → 200", s)
        for bi_mat in ("?", "Signature", "OSSAccessKeyId", "security-token", "STS.", "SECRET", "CAIS", "user-7781234", "nghe-0-0", "logo.png", "other.example.com", "ok-but"):
            self.assertNotIn(bi_mat, s)
        g.tat()
        self.assertIn(("Network.disable", None), c.lenh)

    def test_api_cua_qwen_bao_that_bai_thi_lay_ma_loi(self):
        c = self.cdp([], than={"1": json.dumps({"success": False, "request_id": "abc", "data": {"code": "RateLimited", "details": "Too many uploads, token=AbCdEfGhIjKlMnOpQrStUvWxYz0123"}})})
        g = self.ghi(c)
        c.su_kien = [_yc("1", "https://chat.qwen.ai/api/v2/files/getstsToken"), _ma("1", 200), _xong("1", 100.2)]
        s = g.tom_tat()
        self.assertIn("POST chat.qwen.ai/api/v2/files/getstsToken → 200 [code=RateLimited, details=Too many uploads, token=…]", s)
        self.assertNotIn("AbCdEf", s, "chuỗi dài giống khoá bị che")

    def test_may_chu_luu_file_tra_loi_xml_chi_lay_code_va_message(self):
        xml = ("<?xml version=\"1.0\"?><Error><Code>AccessDenied</Code><Message>The bucket you access does not belong to you.</Message>"
               "<RequestId>65A1B2C3D4E5F60718293A4B</RequestId><OSSAccessKeyId>STS.NTxyzABCDEF0123456789</OSSAccessKeyId></Error>")
        c = self.cdp([], than={"2": xml})
        g = self.ghi(c)
        c.su_kien = [_yc("2", PUT_DA_KY, pt="PUT"), _ma("2", 403), _xong("2", 100.4)]
        s = g.tom_tat()
        self.assertIn("PUT qwen-webui-prod.oss-accelerate.aliyuncs.com → 403 [Code=AccessDenied, Message=The bucket you access does not belong to you.]", s)
        self.assertNotIn("STS.", s)
        self.assertNotIn("65A1B2", s)

    def test_yeu_cau_chua_xong_luc_hong_va_gop_yeu_cau_giong_nhau(self):
        c = self.cdp([])
        g = self.ghi(c)
        c.su_kien = [_yc("a", "https://log.example.com/r?u=1", pt="POST"), _ma("a", 200), _xong("a", 100.1),
                     _yc("b", "https://log.example.com/r?u=2", pt="POST"), _ma("b", 200), _xong("b", 100.1),
                     _yc("c", PUT_DA_KY, pt="PUT")]
        with mock.patch.object(q.time, "time", side_effect=[1000.0, 1000.0, 1000.0, 1045.0]):
            g.gom()
            s = g.tom_tat()
        self.assertIn("PUT qwen-webui-prod.oss-accelerate.aliyuncs.com → chưa xong sau 45 giây; POST log.example.com → 200 (x2)", s)
        self.assertNotIn("getResponseBody", str(c.lenh), "phản hồi 200 của máy chủ ngoài Qwen không bao giờ được đọc")

    def test_che_ma_trong_duong_dan_cua_qwen_va_bo_chuoi_truy_van(self):
        self.assertEqual(q._gon_url("https://chat.qwen.ai/api/v2/chats/0d9e8f12-3456-7890-abcd-ef0123456789/messages?chat_id=x"), "chat.qwen.ai/api/v2/chats/*/messages")
        self.assertEqual(q._gon_url("https://chat.qwen.ai/api/v1/files/1795205349123/content"), "chat.qwen.ai/api/v1/files/*/content")
        self.assertEqual(q._gon_url(PUT_DA_KY), "qwen-webui-prod.oss-accelerate.aliyuncs.com")
        self.assertEqual(q._gon_url("blob:https://chat.qwen.ai/123"), "")

    def test_khong_co_ham_lay_su_kien_hoac_loi_thi_bo_qua_lang_le(self):
        g = q._GhiMang(object(), "sid")
        g.bat()
        g.gom()
        self.assertEqual(g.tom_tat(), "")
        g.tat()
        hong = mock.Mock()
        hong.call.side_effect = RuntimeError("Trình duyệt không trả lời (Network.enable)")
        g2 = q._GhiMang(hong, "sid")
        g2.bat()
        self.assertEqual(g2.tom_tat(), "", "không bật được ghi mạng thì không có chẩn đoán, việc tải lên vẫn chạy")

    def test_lay_su_kien_cua_khach_devtools_chi_lay_dung_tien_to(self):
        from backend.shared.trinh_duyet import dieu_khien_trinh_duyet as dk
        k = dk._KhachDevTools.__new__(dk._KhachDevTools)
        k.su_kien = [{"method": "Network.requestWillBeSent"}, {"method": "Page.fileChooserOpened"}, {"method": "Network.loadingFailed"}]
        self.assertEqual([m["method"] for m in k.lay_su_kien("Network.")], ["Network.requestWillBeSent", "Network.loadingFailed"])
        self.assertEqual([m["method"] for m in k.su_kien], ["Page.fileChooserOpened"], "sự kiện khác vẫn còn cho người chờ")
        self.assertEqual(k.lay_su_kien("Network."), [])


class SuKienDevToolsTest(unittest.TestCase):
    """`_KhachDevTools` giữ sự kiện đến xen kẽ giữa các lệnh (trước đây bị bỏ), để chờ được `Page.fileChooserOpened` sau khi bấm nút chọn file."""

    def khach(self, tin: list):
        from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
        k = dieu_khien_trinh_duyet._KhachDevTools.__new__(dieu_khien_trinh_duyet._KhachDevTools)
        k.n = 0
        k.su_kien = []
        hang = [json.dumps(m) for m in tin]

        class WS:
            def send(self, raw):
                pass

            def recv(self, timeout=None):
                if not hang:
                    raise TimeoutError
                return hang.pop(0)
        k.ws = WS()
        return k

    def test_su_kien_den_truoc_phan_hoi_van_con_de_lay(self):
        k = self.khach([{"method": "Page.fileChooserOpened", "params": {"backendNodeId": 22}}, {"id": 1, "result": {"ok": 1}}])
        self.assertEqual(k.call("Input.dispatchMouseEvent"), {"ok": 1})
        self.assertEqual(k.cho_su_kien("Page.fileChooserOpened", 1.0), {"backendNodeId": 22})
        self.assertIsNone(k.cho_su_kien("Page.fileChooserOpened", 0.05), "mỗi sự kiện chỉ lấy một lần")

    def test_cho_su_kien_doc_tiep_tu_ket_noi_va_het_gio_thi_none(self):
        k = self.khach([{"method": "Page.frameNavigated", "params": {}}, {"method": "Page.fileChooserOpened", "params": {"mode": "selectMultiple"}}])
        self.assertEqual(k.cho_su_kien("Page.fileChooserOpened", 1.0), {"mode": "selectMultiple"})
        self.assertEqual([m["method"] for m in k.su_kien], ["Page.frameNavigated"], "sự kiện khác được giữ lại")
        self.assertIsNone(k.cho_su_kien("Page.nothing", 0.05))

    def test_xoa_su_kien_chi_loai_dung_loai(self):
        k = self.khach([])
        k.su_kien = [{"method": "Page.fileChooserOpened"}, {"method": "Page.loadEventFired"}]
        k.xoa_su_kien("Page.fileChooserOpened")
        self.assertEqual([m["method"] for m in k.su_kien], ["Page.loadEventFired"])
        k.xoa_su_kien()
        self.assertEqual(k.su_kien, [])

    def test_bo_nho_sau_su_kien_co_gioi_han(self):
        from backend.shared.trinh_duyet import dieu_khien_trinh_duyet
        k = self.khach([])
        for i in range(dieu_khien_trinh_duyet.SU_KIEN_TOI_DA + 50):
            k._giu_su_kien({"method": f"E{i}"})
        self.assertEqual(len(k.su_kien), dieu_khien_trinh_duyet.SU_KIEN_TOI_DA)
        self.assertEqual(k.su_kien[-1]["method"], f"E{dieu_khien_trinh_duyet.SU_KIEN_TOI_DA + 49}")


class ChuoiDocChuTest(Isolated):
    """`doc_chu._nha_cung_cap`: Grok → Qwen (thay Grok) → DeepSeek (→ Meta AI tuỳ chọn)."""

    def ten(self, **bat):
        patches = [mock.patch.object(doc_chu, "_grok_san_sang", return_value=bat.get("grok", False)),
                   mock.patch.object(doc_chu, "_qwen_san_sang", return_value=bat.get("qwen", False)),
                   mock.patch.object(doc_chu, "_meta_san_sang", return_value=bat.get("meta", False)),
                   mock.patch.object(chat_web, "enabled", return_value=bat.get("ds", True))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return [p["ten"] for p in doc_chu._nha_cung_cap({})]

    def test_thu_tu_grok_qwen_deepseek(self):
        self.assertEqual(self.ten(grok=True, qwen=True), ["Grok", "Qwen", "DeepSeek"])

    def test_grok_het_luot_nghi_thi_qwen_len_dau(self):
        self.assertEqual(self.ten(grok=False, qwen=True), ["Qwen", "DeepSeek"])

    def test_qwen_chua_dang_nhap_thi_nhu_cu(self):
        self.assertEqual(self.ten(grok=True, qwen=False), ["Grok", "DeepSeek"])

    def test_deepseek_tat_ma_qwen_san_sang_thi_bo_deepseek(self):
        self.assertEqual(self.ten(grok=False, qwen=True, ds=False), ["Qwen"])

    def test_san_sang_cua_qwen_theo_cong_tac_va_dang_nhap(self):
        q._update_config(logged_in_at="x")
        with mock.patch.object(doc_chu, "OCR_QWEN_THAY_GROK", True):
            self.assertTrue(doc_chu._qwen_san_sang())
        with mock.patch.object(doc_chu, "OCR_QWEN_THAY_GROK", False):
            self.assertFalse(doc_chu._qwen_san_sang())

    def test_co_the_doc_chu_khi_chi_con_qwen(self):
        with mock.patch.object(chat_web, "enabled", return_value=False), mock.patch.object(doc_chu, "_grok_san_sang", return_value=False), \
                mock.patch.object(doc_chu, "_qwen_san_sang", return_value=True):
            self.assertTrue(doc_chu.co_the_doc_chu())

    def test_grok_het_luot_thi_khong_thu_lai_grok_ma_chuyen_ngay_sang_qwen(self):
        goi = []

        def hoi(ten, loi):
            def f(images, nm, counts):
                goi.append(ten)
                if loi:
                    raise loi
                return ["chữ"] * len(images)
            return f
        ncc = [{"ten": "Grok", "toi_da": 100, "loi": (grok_web.GrokWebError,), "chia_doi": False, "so_lan_khong_cuoi": 2, "so_lan_cuoi": 3, "hong": 0, "doc": "read_grok",
                "hoi": hoi("Grok", grok_web.GrokHetLuot("hết lượt"))},
               {"ten": "Qwen", "toi_da": 10, "loi": (q.QwenWebError,), "chia_doi": False, "so_lan_khong_cuoi": 2, "so_lan_cuoi": 3, "hong": 0, "doc": "read_qwen",
                "hoi": hoi("Qwen", None)}]

        def hoi_theo_khuc(group, names, ham, toi_da):
            return ham(group, names, [len(s) for s in group])
        job: dict = {}
        with mock.patch.object(doc_chu, "_nha_cung_cap", return_value=ncc), mock.patch.object(doc_chu, "_hoi_theo_khuc", hoi_theo_khuc):
            out = doc_chu._read_batches([PNG, PNG, PNG], "zh", job, 0.0, 100.0)
        self.assertEqual(goi, ["Grok", "Qwen"], "hết lượt thì Grok chỉ được hỏi một lần rồi sang Qwen")
        self.assertEqual(job["read_qwen"], 1)
        self.assertEqual(job["read_grok"], 0)
        self.assertTrue(out)

    def test_qwen_dang_nghi_gui_file_thi_khong_thu_lai_ma_chuyen_ngay_sang_noi_sau(self):
        goi = []

        def hoi(ten, loi):
            def f(images, nm, counts):
                goi.append(ten)
                if loi:
                    raise loi
                return ["chữ"] * len(images)
            return f
        ncc = [{"ten": "Qwen", "toi_da": 10, "loi": (q.QwenWebError,), "chia_doi": False, "so_lan_khong_cuoi": 2, "so_lan_cuoi": 3, "hong": 0, "doc": "read_qwen",
                "hoi": hoi("Qwen", q.QwenTaiLenHong("Qwen đang nghỉ gửi file thêm khoảng 18 phút"))},
               {"ten": "DeepSeek", "toi_da": 32, "loi": (chat_web.WebChatError,), "chia_doi": True, "so_lan_khong_cuoi": 2, "so_lan_cuoi": 3, "hong": 0, "doc": "read_deepseek",
                "hoi": hoi("DeepSeek", None)}]

        def hoi_theo_khuc(group, names, ham, toi_da):
            return ham(group, names, [len(s) for s in group])
        job: dict = {}
        with mock.patch.object(doc_chu, "_nha_cung_cap", return_value=ncc), mock.patch.object(doc_chu, "_hoi_theo_khuc", hoi_theo_khuc):
            out = doc_chu._read_batches([PNG, PNG, PNG], "zh", job, 0.0, 100.0)
        self.assertEqual(goi, ["Qwen", "DeepSeek"], "đang nghỉ gửi file thì Qwen chỉ được hỏi một lần rồi sang nơi sau")
        self.assertTrue(out)


class QuaTaiTest(Isolated):
    """Lỗi AI web #83 (24/11/2026, ĐÃ ĐO THẬT): thay cho câu trả lời gắn nhãn cảm xúc, trang Qwen hiện thông báo quá tải và đứng yên; code cũ chờ 60 giây rồi báo
    "sai định dạng" và trích chính lời nhờ. Lần thử lại ngay sau đó trả đủ 120/120 dòng."""

    QUA_TAI = ("Oops! There was an issue connecting to Qwen3.8-Omni-Flash.\nThe service is currently experiencing high demand. Please try again later.\n"
               "Fast\nAI-generated content may not be accurate.")

    def setUp(self):
        super().setUp()
        q._update_config(logged_in_at="2026-11-13T10:00:00")
        from backend.giong_noi.services import cam_xuc
        self.prompt = cam_xuc.soan_prompt([(k, f"台词{k}") for k in range(1, 121)], "Bối cảnh", "Phim", theo_dong=True)
        self.done = cam_xuc._done_cho([(so, "x") for so in range(1, 121)], theo_dong=True)

    def hoi(self, fake, prompt=None):
        cdp = mock.Mock()
        cdp.call.side_effect = fake.call
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]
        self.clock = clock

        def enter(c, s):
            fake.sent = True
        with mock.patch.object(q, "_page", return_value=(cdp, "sid")), mock.patch.object(q, "_mo_cuoc", return_value=False), \
                mock.patch.object(q.chat_web, "_eval", fake.eval), mock.patch.object(q.chat_web, "_press_enter", enter), \
                mock.patch.object(q.time, "sleep", lambda s: None), mock.patch.object(q.time, "time", now), mock.patch.object(loi_ai_web, "ghi_loi"):
            return q.hoi_chu(prompt or self.prompt, self.done)

    def test_qua_tai_thi_bao_dang_ban_ngay_khong_doi_60_giay(self):
        with self.assertRaises(q.QwenBan) as cm:
            self.hoi(FakeQwen(pages=[self.QUA_TAI]))
        loi = str(cm.exception)
        self.assertIn("đang bận", loi)
        self.assertIn("high demand", loi)
        self.assertNotIn("biên tập viên lồng tiếng", loi, "trích thông báo của Qwen, không trích lời nhờ")
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception), "quá tải thoáng qua phía Qwen: bảng lỗi AI web không ghi")
        self.assertLess(self.clock["t"], q.CHU_SAI_DINH_DANG * 2, "báo sau vài giây, không chờ ngưỡng sai định dạng")

    def test_cau_qua_tai_nam_trong_du_lieu_cua_loi_nho_khong_bi_nhan_nham(self):
        prompt = self.prompt.replace("台词7", "Please try again later")
        self.assertIsNone(q._qua_tai(")\n" + prompt + "\n\n1|binh_thuong", prompt))
        self.assertIsNone(q._qua_tai(")\n" + prompt + "\nFast", prompt))
        self.assertIsInstance(q._qua_tai(")\n" + prompt + "\n\n" + self.QUA_TAI, prompt), q.QwenBan)

    def test_tra_loi_du_thi_van_nhan(self):
        du = "\n".join(f"{k}|binh_thuong" for k in range(1, 121))
        out = self.hoi(FakeQwen(pages=[du + "\nFast\nAI-generated content may not be accurate."]))
        from backend.giong_noi.services import cam_xuc
        self.assertEqual(len(cam_xuc.doc_nhan(out, 1, 120)), 120)

    def test_sai_dinh_dang_trich_cau_tra_loi_chua_tra_loi_thi_khong_phan_hoi(self):
        with self.assertRaises(q.QwenWebError) as cm:
            self.hoi(FakeQwen(pages=["Tất cả các dòng đều bình thường.\nFast\nAI-generated content may not be accurate."]))
        self.assertIn("sai định dạng", str(cm.exception))
        self.assertIn("Tất cả các dòng đều bình thường", str(cm.exception))
        self.assertNotIn("biên tập viên lồng tiếng", str(cm.exception))
        with self.assertRaises(q.QwenWebError) as cm:
            self.hoi(FakeQwen(pages=["Fast\nAI-generated content may not be accurate."]))
        self.assertIn("không phản hồi", str(cm.exception))

    CHUA_VIET = "Fast\nAI-generated content may not be accurate."

    def test_chua_viet_gi_thi_cho_qua_60_giay_vi_may_chu_co_the_con_dang_xu_ly(self):
        """Lỗi AI web #97 (25/11/2026): Qwen chưa viết chữ nào sau 60 giây bị báo "không phản hồi", lần thử lại 18 giây sau bị Qwen trả "The chat is in progress!"
        (máy chủ còn đang xử lý tin trước). Nay chờ tới `CHU_CHO_BAT_DAU` giây khi chưa có chữ nào."""
        du = "\n".join(f"{k}|binh_thuong" for k in range(1, 121))
        out = self.hoi(FakeQwen(pages=[self.CHUA_VIET] * 100 + [du + "\n" + self.CHUA_VIET]))
        from backend.giong_noi.services import cam_xuc
        self.assertEqual(len(cam_xuc.doc_nhan(out, 1, 120)), 120)
        self.assertGreater(self.clock["t"], q.CHU_SAI_DINH_DANG, "câu trả lời tới sau mốc 60 giây cũ vẫn được nhận")

    def test_chua_viet_gi_mai_thi_bao_khong_phan_hoi_sau_cho_bat_dau(self):
        with self.assertRaises(q.QwenWebError) as cm:
            self.hoi(FakeQwen(pages=[self.CHUA_VIET]))
        self.assertIn("không phản hồi", str(cm.exception))
        self.assertGreaterEqual(self.clock["t"], q.CHU_CHO_BAT_DAU)
        self.assertLess(self.clock["t"], q.CHU_TRA_LOI, "không chờ tới hết hạn trả lời")

    def test_da_viet_mot_phan_roi_dung_van_bao_sau_60_giay(self):
        with self.assertRaises(q.QwenWebError) as cm:
            self.hoi(FakeQwen(pages=["1|vui\n" + self.CHUA_VIET]))
        self.assertIn("dừng giữa câu trả lời: mới có 1/120 dòng", str(cm.exception), "lỗi #120: không gọi câu trả lời dở là sai định dạng")
        self.assertLess(self.clock["t"], q.CHU_CHO_BAT_DAU, "đã có chữ trả lời thì giữ ngưỡng 60 giây như cũ")


if __name__ == "__main__":
    unittest.main()
