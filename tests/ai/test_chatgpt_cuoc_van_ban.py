"""ChatGPT web cho việc văn bản (AI dịch): dùng lại cuộc trò chuyện gần nhất, chỉ mở cuộc mới khi cuộc đó lỗi; và dọn chat cũ.

Người dùng báo 09/11/2026: mỗi lần dịch ChatGPT lại mở một đoạn chat mới, sai quy ước "chỉ dùng đoạn chat gần nhất, đoạn đó lỗi mới mở
đoạn mới" (quy ước có từ DeepSeek, xem `chat_web`). Cùng lúc thêm việc dọn chat cũ cho ChatGPT như DeepSeek/Gemini/Meta.
"""

import contextlib
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.ai.services import chat_web, chatgpt_web, claude_web, dich, don_dep_phien
from backend.shared.trinh_duyet import dieu_khien_trinh_duyet

CUOC_A = "https://chatgpt.com/c/aaaa-1111"
CUOC_B = "https://chatgpt.com/c/bbbb-2222"


class _Cau(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(chatgpt_web, "CONFIG_FILE", Path(self.tmp.name) / "g.json"),
                  mock.patch.object(chatgpt_web, "_het_han_muc_den", 0.0),
                  mock.patch.object(chatgpt_web, "_loi_lien_tiep", 0),
                  mock.patch.object(chatgpt_web, "_cuoc_gan_nhat", return_value="")):       # không mở trình duyệt thật để tìm cuộc gần nhất
            p.start()
            self.addCleanup(p.stop)


class DungLaiCuocTest(_Cau):
    def hoi(self, *ket_qua):
        """Giả `_hoi_mot_lan`: lần lượt trả/ném theo `ket_qua`, ghi lại link được yêu cầu mở."""
        self.mo: list = []
        kq = list(ket_qua)

        def fake(prompt, done, timeout, url=""):
            self.mo.append(url)
            r = kq.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return mock.patch.object(chatgpt_web, "_hoi_mot_lan", fake)

    def test_lan_dau_mo_cuoc_moi_roi_cac_lan_sau_gui_tiep_vao_cuoc_do(self):
        with self.hoi(("a", CUOC_A), ("b", CUOC_A), ("c", CUOC_A)):
            for _ in range(3):
                chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(self.mo, ["", CUOC_A, CUOC_A])
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A)

    def test_mot_lan_loi_khong_bo_cuoc_nen_lan_thu_lai_van_dung_cuoc_cu(self):
        """13/11/2026: trước đây MỌI lỗi đều bỏ cuộc nên lỗi đọc câu trả lời khiến mỗi lần thử đẻ ra một chat mới (bị coi là spam)."""
        loi = chatgpt_web.ChatGPTWebError("ChatGPT trả về kết quả sai định dạng (nhận được: \"...\").")
        with self.hoi(("a", CUOC_A), loi, ("c", CUOC_A), ("d", CUOC_A)):
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            with self.assertRaises(chatgpt_web.ChatGPTWebError):
                chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A, "một lần lỗi vẫn giữ cuộc")
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(self.mo, ["", CUOC_A, CUOC_A, CUOC_A], "không lần nào mở cuộc mới sau lần đầu")

    def test_loi_hoai_khong_het_moi_bo_cuoc_sau_nhieu_lan_lien_tiep(self):
        n = chatgpt_web.LOI_LIEN_TIEP_DOI_CUOC
        loi = chatgpt_web.ChatGPTWebError("ChatGPT không phản hồi sau 300 giây.")
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(*([loi] * n), ("x", CUOC_B)):
            for k in range(n):
                with self.assertRaises(chatgpt_web.ChatGPTWebError):
                    chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
                self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A if k < n - 1 else "", f"lần lỗi thứ {k + 1}")
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(self.mo, [CUOC_A] * n + [""], "đủ số lần lỗi liên tiếp mới mở cuộc mới")
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_B)

    def test_thanh_cong_dat_lai_bo_dem_loi_lien_tiep(self):
        loi = chatgpt_web.ChatGPTWebError("ChatGPT không phản hồi sau 300 giây.")
        n = chatgpt_web.LOI_LIEN_TIEP_DOI_CUOC
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(*([loi] * (n - 1)), ("ok", CUOC_A), *([loi] * (n - 1))):
            for _ in range(n - 1):
                with self.assertRaises(chatgpt_web.ChatGPTWebError):
                    chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            for _ in range(n - 1):
                with self.assertRaises(chatgpt_web.ChatGPTWebError):
                    chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A, "lỗi bị ngắt quãng bởi một lần thành công thì không cộng dồn")

    def test_chua_nho_cuoc_nao_thi_dung_cuoc_gan_nhat_cua_tai_khoan_khong_mo_cuoc_moi(self):
        with mock.patch.object(chatgpt_web, "_cuoc_gan_nhat", return_value=CUOC_A), self.hoi(("a", CUOC_A), ("b", CUOC_A)):
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(self.mo, [CUOC_A, CUOC_A])
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A)

    def test_tab_noi_dung_khong_di_tim_cuoc_gan_nhat(self):
        with mock.patch.object(chatgpt_web, "_cuoc_gan_nhat", side_effect=AssertionError("tab Nội dung không dùng cuộc gần nhất")), self.hoi(("x", CUOC_B)):
            chatgpt_web.ask("p", lambda t: True)
        self.assertEqual(self.mo, [""])

    def test_loi_khong_phai_cua_cuoc_thi_giu_cuoc(self):
        """Chưa đăng nhập, bị xác minh, hết lượt: mở cuộc mới không giúp gì nên giữ cuộc đang dùng."""
        for loi in (chatgpt_web.ChatGPTWebError(chatgpt_web.MSG_CHUA_DANG_NHAP), chatgpt_web.ChatGPTWebError(chatgpt_web.MSG_THU_THACH),
                    chatgpt_web.ChatGPTHetHanMuc("hết lượt")):
            chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
            with self.subTest(loi=str(loi)[:30]), self.hoi(loi), mock.patch.object(chatgpt_web, "HET_HAN_MUC_NGHI", 0):
                with self.assertRaises(chatgpt_web.ChatGPTWebError):
                    chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
                self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A)

    def test_tab_noi_dung_khong_dung_cuoc_van_ban(self):
        """Không truyền url (Page chưa có cuộc riêng) vẫn là cuộc MỚI và không ghi đè cuộc của việc văn bản."""
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(("x", CUOC_B)):
            chatgpt_web.ask("p", lambda t: True)
        self.assertEqual(self.mo, [""])
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A)

    def test_cac_viec_van_ban_cua_ai_dich_deu_xin_dung_lai_cuoc(self):
        with mock.patch.object(chatgpt_web, "ask", return_value=('```json\n[{"text": "xin chào", "src": "zh"}]\n```', CUOC_A)) as ask:
            self.assertEqual(dich._translate_chatgpt(["你好"], "vi")[0]["text"], "xin chào")
        self.assertEqual(ask.call_args.kwargs.get("url"), chatgpt_web.CUOC_VAN_BAN)


class CuocGanNhatVaDocTraLoiTest(unittest.TestCase):
    def test_cuoc_gan_nhat_lay_link_dau_thanh_ben(self):
        cdp = mock.Mock()
        seq = iter(["", "", "/c/6af73193-ad4c-83ec-8eea-0ac43e375399?x=1"])               # thanh bên dựng chậm: vài lần đầu chưa có
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "sid")), mock.patch.object(chatgpt_web.chat_web, "_eval", lambda c, s, e, timeout=20: next(seq)), \
                mock.patch.object(chatgpt_web.time, "sleep", lambda s: None):
            self.assertEqual(chatgpt_web._cuoc_gan_nhat(), "https://chatgpt.com/c/6af73193-ad4c-83ec-8eea-0ac43e375399")
        self.assertEqual(cdp.call.call_args_list[0].args[0], "Page.navigate")

    def test_cuoc_gan_nhat_loi_thi_tra_rong_chu_khong_nem(self):
        with mock.patch.object(chatgpt_web, "_page", side_effect=RuntimeError("trình duyệt hỏng")):
            self.assertEqual(chatgpt_web._cuoc_gan_nhat(), "")

    def test_cuoc_gan_nhat_khong_thay_link_thi_rong(self):
        clock = {"t": 0.0}

        def now():
            clock["t"] += 3.0
            return clock["t"]
        with mock.patch.object(chatgpt_web, "_page", return_value=(mock.Mock(), "sid")), mock.patch.object(chatgpt_web.chat_web, "_eval", lambda c, s, e, timeout=20: ""), \
                mock.patch.object(chatgpt_web.time, "sleep", lambda s: None), mock.patch.object(chatgpt_web.time, "time", now):
            self.assertEqual(chatgpt_web._cuoc_gan_nhat(), "")

    def test_bo_chon_cau_tra_loi_moi_dung_dau_va_bo_nhan_an(self):
        """Đã đo 13/11/2026: giao diện mới không còn data-message-author-role; lượt trả lời là div[data-content-search-unit-key$=":assistant"] kèm tiêu đề ẩn "ChatGPT đã nói:"."""
        self.assertEqual(chatgpt_web.MESSAGE_SELECTORS[0], '[data-content-search-unit-key$=":assistant"]')
        self.assertIn('[data-message-author-role="assistant"]', chatgpt_web.MESSAGE_SELECTORS, "bộ chọn cũ vẫn còn cho giao diện cũ")
        self.assertEqual(chatgpt_web.bo_nhan_dau("ChatGPT đã nói:\n[1, 2]"), "[1, 2]")
        self.assertEqual(chatgpt_web.bo_nhan_dau("ChatGPT said: hi"), "hi")
        self.assertEqual(chatgpt_web.bo_nhan_dau("[\"ChatGPT đã nói\"]"), "[\"ChatGPT đã nói\"]", "chỉ bỏ nhãn ở ĐẦU chữ")
        self.assertEqual(chatgpt_web.bo_nhan_dau(""), "")


class CuocDayTest(_Cau):
    """Cuộc trò chuyện đầy cửa sổ ngữ cảnh ("Cửa sổ ngữ cảnh đã đầy", ảnh người dùng 12/11/2026): sang cuộc mới ngay, không chờ hết ASK_TIMEOUT."""

    def hoi(self, *ket_qua):
        self.mo: list = []
        kq = list(ket_qua)

        def fake(prompt, done, timeout, url=""):
            self.mo.append(url)
            r = kq.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return mock.patch.object(chatgpt_web, "_hoi_mot_lan", fake)

    def test_cuoc_van_ban_day_thi_bo_cuoc_va_gui_lai_dung_loi_nho_vao_cuoc_moi(self):
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(chatgpt_web.ChatGPTCuocDay(chatgpt_web.MSG_CUOC_DAY), ("kết quả", CUOC_B)):
            text, link = chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual((text, link), ("kết quả", CUOC_B))
        self.assertEqual(self.mo, [CUOC_A, ""])                       # lần hai mở cuộc MỚI
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_B)          # link cuộc mới thay link cuộc đầy

    def test_cuoc_rieng_cua_page_day_thi_cung_sang_cuoc_moi_va_tra_link_moi(self):
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(chatgpt_web.ChatGPTCuocDay("đầy"), ("x", CUOC_B)):
            _, link = chatgpt_web.ask("p", lambda t: True, url="https://chatgpt.com/c/cua-page")
        self.assertEqual(self.mo, ["https://chatgpt.com/c/cua-page", ""])
        self.assertEqual(link, CUOC_B)                                 # người gọi lưu link mới làm cuộc riêng của Page
        self.assertEqual(chatgpt_web.cuoc_van_ban(), CUOC_A)           # cuộc của việc văn bản không bị đụng

    def test_cuoc_moi_van_bao_day_thi_loi_di_len_va_chi_gui_hai_lan(self):
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(chatgpt_web.ChatGPTCuocDay("đầy"), chatgpt_web.ChatGPTCuocDay("lại đầy")):
            with self.assertRaises(chatgpt_web.ChatGPTWebError):
                chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(self.mo, [CUOC_A, ""])
        self.assertEqual(chatgpt_web.cuoc_van_ban(), "")

    def test_cuoc_day_khong_phai_het_luot_nen_khong_nghi_30_phut(self):
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        with self.hoi(chatgpt_web.ChatGPTCuocDay("đầy"), ("x", CUOC_B)):
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(chatgpt_web._het_han_muc_den, 0.0)
        self.assertFalse(issubclass(chatgpt_web.ChatGPTCuocDay, chatgpt_web.ChatGPTHetHanMuc))


class HoiMotLanCuocDayTest(unittest.TestCase):
    """`_hoi_mot_lan` với trang giả: kiểm biểu ngữ TRƯỚC khi gửi và trong lúc chờ."""

    def chay(self, *, day, states, url=CUOC_A):
        """`day`: giá trị lần lượt của `_cuoc_day`; `states`: trạng thái lần lượt của `_state`. Trả (kết quả, danh sách trang đã mở, số lần gõ chữ)."""
        cdp = mock.Mock()
        mo, go = [], []
        cdp.call.side_effect = lambda method, params=None, **kw: mo.append((params or {}).get("url")) if method == "Page.navigate" else None
        ds, st = list(day), list(states)
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), \
             mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}), \
             mock.patch.object(chatgpt_web, "_go_chu", side_effect=lambda *a, **k: go.append(a[2])), \
             mock.patch.object(chatgpt_web, "_don_o_soan"), mock.patch.object(chatgpt_web, "_gui_tin"), \
             mock.patch.object(chatgpt_web.chat_web, "_press_enter"), \
             mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/moi"), \
             mock.patch.object(chatgpt_web, "_cuoc_day", side_effect=lambda *a, **k: ds.pop(0) if ds else False), \
             mock.patch.object(chatgpt_web, "_state", side_effect=lambda *a, **k: st.pop(0) if len(st) > 1 else st[0]), \
             mock.patch.object(chatgpt_web.time, "sleep"), \
             mock.patch.object(chatgpt_web, "CUOC_DAY_CHO", 0.0), \
             mock.patch.object(chatgpt_web, "SETTLE", 0.0):
            try:
                kq = chatgpt_web._hoi_mot_lan("p", lambda t: True, 5.0, url)
            except Exception as e:                   # noqa: BLE001 - trả lỗi để test kiểm loại lỗi
                kq = e
        return kq, mo, go

    TRA_LOI = {"n": 1, "text": "xin chào", "typed": 0, "path": "/c/moi"}
    CHUA_TRA_LOI = {"n": 0, "text": "", "typed": 5, "path": "/c/aaaa-1111"}

    def test_cuoc_da_luu_day_thi_mo_cuoc_moi_truoc_khi_go_chu(self):
        kq, mo, go = self.chay(day=[True], states=[self.TRA_LOI])
        self.assertEqual(mo, [CUOC_A, chatgpt_web.URL_CUOC_MOI])      # mở cuộc cũ, thấy đầy, sang cuộc mới
        self.assertEqual(len(go), 1)                                    # chỉ gõ MỘT lần, vào cuộc mới
        self.assertEqual(kq[0], "xin chào")

    def test_cuoc_da_luu_con_trong_thi_giu_nguyen(self):
        kq, mo, go = self.chay(day=[False], states=[self.TRA_LOI])
        self.assertEqual(mo, [CUOC_A])
        self.assertEqual(kq[0], "xin chào")

    def test_cuoc_moi_khong_can_kiem_day_truoc_khi_gui(self):
        kq, mo, go = self.chay(day=[True], states=[self.TRA_LOI], url="")
        self.assertEqual(mo, [chatgpt_web.URL_CUOC_MOI])                # không điều hướng thêm vì đã là cuộc mới
        self.assertEqual(kq[0], "xin chào")

    def test_gui_xong_ma_trang_bao_day_va_chua_co_tra_loi_thi_bao_cuoc_day(self):
        kq, mo, go = self.chay(day=[False, True], states=[self.CHUA_TRA_LOI])
        self.assertIsInstance(kq, chatgpt_web.ChatGPTCuocDay)
        self.assertNotIsInstance(kq, chatgpt_web.ChatGPTHetHanMuc)

    def test_da_co_tra_loi_thi_dung_duoc_du_bieu_ngu_day_hien_sau_do(self):
        """Lượt này làm đầy cuộc NHƯNG câu trả lời đã có: giữ câu trả lời, lượt sau mới sang cuộc mới."""
        kq, mo, go = self.chay(day=[False, True, True], states=[self.TRA_LOI])
        self.assertEqual(kq[0], "xin chào")

    def test_chu_doc_theo_cau_truc_khong_che_bieu_ngu_day(self):
        """Lỗi AI web #44 (18/11/2026): không bộ chọn nào khớp câu trả lời, cách tìm theo cấu trúc đọc được 39 ký tự ở chỗ câu trả lời; vì "đã có chữ" nên biểu ngữ
        cuộc đã đầy không bao giờ được dò, làm mới trang 2 lần rồi báo pending (6 lần). Nay đọc theo cấu trúc vẫn dò biểu ngữ."""
        cau_truc = {"n": 1, "text": "ChatGPT đã nói:\nCửa sổ ngữ cảnh đã đầy.", "typed": 0, "path": "/c/aaaa-1111", "diag": {"method": "cau-truc", "start": True}}
        kq, mo, go = self.chay(day=[False, True], states=[cau_truc])
        self.assertIsInstance(kq, chatgpt_web.ChatGPTCuocDay, "trước đây chữ của biểu ngữ còn bị nhận làm câu trả lời")


TRONG = {"typed": 0, "chips": 0, "send": False, "send_on": False, "stop": False}
DANG_XU_LY = {"typed": 0, "chips": 1, "send": True, "send_on": True, "stop": True}       # văn bản dài đã thành thẻ, nút tròn còn hiện "Ngừng" (đã đo ~7 giây)
SAN_SANG = {"typed": 0, "chips": 1, "send": True, "send_on": True, "stop": False}


class _KhungSoan:
    """Khung soạn tin giả của chatgpt.com: kịch bản trạng thái (`states`, phần tử cuối lặp lại), ghi lại số lần bấm nút Gửi / Enter / xoá nháp."""

    def __init__(self, states, gui_bang="nut", paste_len=0, typed_len=0):
        self.states = list(states)
        self.gui_bang = gui_bang                    # "nut": chỉ nút Gửi gửi được; "enter": chỉ Enter; "khong": không cách nào
        self.paste_len, self.typed_len = paste_len, typed_len
        self.doc = 0
        self.clicks = self.enters = self.xoa = 0
        self.doc_khi_bam = None
        self.sent = False

    def eval(self, cdp, sid, expression, timeout=20):
        if "send_on" in expression:
            self.doc += 1
            return json.dumps(self.states.pop(0) if len(self.states) > 1 else self.states[0])
        if "execCommand" in expression:
            self.xoa += 1
            self.states = [TRONG]
            return True
        if "b.click()" in expression and "send-button" in expression:
            self.clicks += 1
            self.doc_khi_bam = self.doc
            self.sent = self.sent or self.gui_bang == "nut"
            return True
        if "trong:" in expression:
            return json.dumps({"trong": self.sent, "thay": self.sent})
        if "ClipboardEvent" in expression:
            return self.paste_len
        if "activeElement" in expression:
            return True
        if "el.value" in expression:
            return self.typed_len
        return None

    def enter(self, cdp, sid):
        self.enters += 1
        self.sent = self.sent or self.gui_bang == "enter"


class KhongGoDuocChanDoanTest(unittest.TestCase):
    """Lỗi AI web #78 (24/11/2026, 1 lần, chưa rõ nguyên nhân): "Không gõ được vào ô chat của ChatGPT". Nay lỗi mang chẩn đoán khung soạn (số đếm và cờ, không có chữ của tin)."""

    def go(self, soan):
        def eval_gia(cdp, sid, expr, timeout=20):
            if expr == chatgpt_web._js_soan(chatgpt_web._SOAN_TIN_SCRIPT):
                return soan
            return {"location.pathname": "/c/abcd-1234", "document.readyState": "complete"}.get(expr, 0)
        with mock.patch.object(chatgpt_web.chat_web, "_eval", eval_gia), mock.patch.object(chatgpt_web.time, "sleep", lambda s: None):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
                chatgpt_web._go_chu(mock.Mock(), "sid", "BÍ MẬT CỦA TIN " * 800)
        return cm.exception

    def test_khong_thay_o_soan(self):
        e = self.go(None)
        self.assertEqual(str(e), "Không gõ được vào ô chat của ChatGPT: trang vẫn đang dựng lại hoặc ô nhập đã đổi.", "giữ câu báo để lỗi cũ gộp cùng dòng")
        self.assertIn("không thấy ô soạn", e.chan_doan)
        self.assertIn("12000 ký tự", e.chan_doan)
        self.assertIn("/c/abcd-1234", e.chan_doan)

    def test_co_o_soan_nhung_khong_vao_chu(self):
        e = self.go(json.dumps({"typed": 0, "chips": 0, "send": False, "send_on": False, "stop": True}))
        self.assertIn('"stop": true', e.chan_doan)
        self.assertNotIn("BÍ MẬT", e.chan_doan, "không có chữ của tin")


class KhungSoanTest(unittest.TestCase):
    def chay(self, ham, khung, *args, **kw):
        cdp = mock.Mock()
        clock = {"t": 0.0}

        def now():
            clock["t"] += 0.5
            return clock["t"]
        with mock.patch.object(chatgpt_web.chat_web, "_eval", khung.eval), mock.patch.object(chatgpt_web.chat_web, "_press_enter", khung.enter), \
                mock.patch.object(chatgpt_web.time, "sleep", lambda s: None), mock.patch.object(chatgpt_web.time, "time", now):
            self.cdp = cdp
            return ham(cdp, "sid", *args, **kw)

    # ---- dán
    def test_van_ban_dai_thanh_the_dinh_kem_thi_khong_dan_lai_lan_nua(self):
        """Ô nhập trống nhưng có thẻ "Văn bản đã dán": trước đây coi là chưa dán được rồi dán trùng bằng insertText."""
        khung = _KhungSoan([SAN_SANG], paste_len=0)
        self.chay(chatgpt_web._go_chu, khung, "văn bản rất dài")
        self.cdp.call.assert_not_called()

    def test_van_ban_ngan_nam_trong_o_thi_xong_ngay(self):
        khung = _KhungSoan([{**TRONG, "typed": 40, "send": True, "send_on": True}], paste_len=40)
        self.chay(chatgpt_web._go_chu, khung, "ngắn")
        self.cdp.call.assert_not_called()

    def test_thanh_the_dinh_kem_ma_o_trong_thi_go_them_ghi_chu_co_ma_cua_luot(self):
        """Lỗi thật 15/11/2026: chỉ có thẻ "Văn bản đã dán", ô trống, ChatGPT hỏi lại "Bạn muốn mình dịch toàn bộ...?" thay vì làm."""
        khung = _KhungSoan([SAN_SANG, {**SAN_SANG, "typed": 150}], paste_len=0)
        ghi_chu = chatgpt_web.GHI_CHU_DINH_KEM.format(nonce="ref-abc")
        self.chay(chatgpt_web._go_chu, khung, "(ref-abc)\nvăn bản rất dài\n(ref-abc-end)", ghi_chu)
        self.cdp.call.assert_called_once_with("Input.insertText", {"text": ghi_chu}, session="sid", timeout=30)
        self.assertIn("(ref-abc)", ghi_chu)
        self.assertIn("(ref-abc-end)", ghi_chu)

    def test_loi_nho_nam_trong_o_thi_khong_go_ghi_chu(self):
        khung = _KhungSoan([{**TRONG, "typed": 40, "send": True, "send_on": True}], paste_len=40)
        self.chay(chatgpt_web._go_chu, khung, "ngắn", "ghi chú")
        self.cdp.call.assert_not_called()

    def test_go_ghi_chu_khong_duoc_thi_van_xong_khong_chan_viec(self):
        khung = _KhungSoan([SAN_SANG], paste_len=0)
        self.chay(chatgpt_web._go_chu, khung, "văn bản rất dài", "ghi chú")
        self.assertEqual(self.cdp.call.call_count, 1)

    def test_dan_khong_vao_thi_thu_go_tung_phim_roi_bao_loi_neu_van_khong(self):
        khung = _KhungSoan([TRONG], paste_len=0)
        with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
            self.chay(chatgpt_web._go_chu, khung, "x")
        self.assertIn("Không gõ được", str(cm.exception))
        self.assertEqual(self.cdp.call.call_count, chatgpt_web.TYPE_ATTEMPTS - 1)            # lần đầu dán bằng paste, các lần sau insertText

    # ---- chờ nút Gửi
    def test_con_nut_ngung_thi_chua_gui_den_khi_thanh_gui(self):
        khung = _KhungSoan([DANG_XU_LY] * 12 + [SAN_SANG], gui_bang="nut")
        self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertEqual((khung.clicks, khung.enters), (1, 0))
        self.assertGreaterEqual(khung.doc_khi_bam, 13, "chỉ bấm Gửi sau khi nút Ngừng đã hết (thẻ dán xử lý xong)")

    def test_het_gio_ma_nut_gui_chua_san_sang_thi_bao_loi_ro_va_khong_gui(self):
        khung = _KhungSoan([DANG_XU_LY])
        with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
            self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        msg = str(cm.exception)
        self.assertIn("chưa sẵn sàng nhận tin", msg)
        self.assertIn("nút Ngừng=có", msg)
        self.assertEqual((khung.clicks, khung.enters), (0, 0), "không gửi bừa khi nút chưa sẵn sàng")

    def test_het_gio_thi_loi_ghi_chu_tren_the_va_thong_bao_cua_trang(self):
        """Lỗi AI web #38: nút Gửi tắt 60 giây mà không biết vì sao; nay lỗi kèm chữ trên thẻ đính kèm và thông báo đang hiện của trang."""
        class K(_KhungSoan):
            def eval(self, cdp, sid, expression, timeout=20):
                if "bao:" in expression:
                    return json.dumps({"the": "Văn bản đã dán (3).txt Không tải lên được", "bao": "Bạn đã đạt giới hạn tải tệp"})
                return super().eval(cdp, sid, expression, timeout)
        khung = K([{**SAN_SANG, "typed": 230, "send_on": False}])
        with mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
                self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        msg = str(cm.exception)
        self.assertIn("nút Gửi=có nhưng tắt", msg)
        self.assertIn('chữ trên thẻ="Văn bản đã dán (3).txt Không tải lên được"', msg)
        self.assertIn('thông báo của trang="Bạn đã đạt giới hạn tải tệp"', msg)

    def test_nut_gui_bi_tat_thi_cung_phai_cho(self):
        khung = _KhungSoan([{**SAN_SANG, "send_on": False}] * 4 + [SAN_SANG])
        self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertGreaterEqual(khung.doc_khi_bam, 5)

    def test_nut_gui_bi_khoa_ma_trang_bao_cuoc_day_thi_sang_cuoc_moi_ngay(self):
        """Đã đo 13/11/2026: cuộc đầy cửa sổ ngữ cảnh thì tin dài bị khoá nút Gửi (không phải thẻ đang xử lý); trước đây chờ cả phút rồi báo lỗi mơ hồ."""
        khung = _KhungSoan([{**SAN_SANG, "send_on": False}])
        with mock.patch.object(chatgpt_web, "_cuoc_day", return_value=True):
            with self.assertRaises(chatgpt_web.ChatGPTCuocDay):
                self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertEqual((khung.clicks, khung.enters), (0, 0))

    def test_nut_gui_bi_khoa_nhung_khong_phai_cuoc_day_thi_van_cho_het_gio(self):
        khung = _KhungSoan([{**SAN_SANG, "send_on": False}])
        with mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
                self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertNotIsInstance(cm.exception, chatgpt_web.ChatGPTCuocDay)
        self.assertIn("chưa sẵn sàng nhận tin", str(cm.exception))

    def test_nut_gui_da_bat_thi_khong_quet_bieu_ngu_cuoc_day(self):
        khung = _KhungSoan([SAN_SANG])
        with mock.patch.object(chatgpt_web, "_cuoc_day", side_effect=AssertionError("nút Gửi bật thì không cần quét cả trang")):
            self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertEqual(khung.clicks, 1)

    def test_o_trong_hoan_toan_thi_khong_gui(self):
        khung = _KhungSoan([{**TRONG, "send": True, "send_on": True}])
        with self.assertRaises(chatgpt_web.ChatGPTWebError):
            self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertEqual(khung.clicks, 0)

    # ---- kiểm tin đã đi
    def test_bam_gui_khong_an_thi_thu_enter(self):
        khung = _KhungSoan([SAN_SANG], gui_bang="enter")
        self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertGreaterEqual(khung.clicks, 1)
        self.assertEqual(khung.enters, 1)

    def test_khong_cach_nao_gui_duoc_thi_bao_loi_thay_vi_cho_het_gio(self):
        khung = _KhungSoan([SAN_SANG], gui_bang="khong")
        with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
            self.chay(chatgpt_web._gui_tin, khung, "ref-abc")
        self.assertIn("không gửi được tin", str(cm.exception))
        self.assertEqual(khung.clicks + khung.enters, chatgpt_web.GUI_THU_TOI_DA)

    def test_da_gui_can_ca_o_trong_va_thay_ma_cua_luot(self):
        class K(_KhungSoan):
            def eval(self, cdp, sid, expression, timeout=20):
                if "trong:" in expression:
                    return json.dumps(self.kq)
                return super().eval(cdp, sid, expression, timeout)
        for kq, mong in (({"trong": True, "thay": True}, True), ({"trong": False, "thay": True}, False), ({"trong": True, "thay": False}, False)):
            khung = K([SAN_SANG])
            khung.kq = kq
            with self.subTest(kq=kq):
                self.assertEqual(self.chay(chatgpt_web._da_gui, khung, "ref-abc", 3.0), mong)

    # ---- dọn nháp
    def test_don_nhap_cu_truoc_khi_dan(self):
        khung = _KhungSoan([{**TRONG, "typed": 5753, "chips": 1}])
        self.chay(chatgpt_web._don_o_soan, khung)
        self.assertEqual(khung.xoa, 1)
        self.assertEqual(khung.states, [TRONG])

    def test_o_da_trong_thi_khong_xoa_gi(self):
        khung = _KhungSoan([TRONG])
        self.chay(chatgpt_web._don_o_soan, khung)
        self.assertEqual(khung.xoa, 0)

    def test_xoa_khong_duoc_thi_thoi_khong_chan_viec(self):
        class K(_KhungSoan):
            def eval(self, cdp, sid, expression, timeout=20):
                if "execCommand" in expression:
                    self.xoa += 1
                    return True                                     # không xoá được: trạng thái vẫn còn nháp
                return super().eval(cdp, sid, expression, timeout)
        khung = K([{**TRONG, "typed": 9}])
        self.chay(chatgpt_web._don_o_soan, khung)
        self.assertEqual(khung.xoa, 3)

    def test_hoi_mot_lan_don_nhap_roi_dan_roi_gui_theo_thu_tu(self):
        thu_tu = []
        cdp = mock.Mock()
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}), \
                mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False), \
                mock.patch.object(chatgpt_web, "_don_o_soan", side_effect=lambda *a, **k: thu_tu.append("don")), \
                mock.patch.object(chatgpt_web, "_go_chu", side_effect=lambda *a, **k: thu_tu.append("dan")), \
                mock.patch.object(chatgpt_web, "_gui_tin", side_effect=lambda *a, **k: thu_tu.append("gui")), \
                mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/moi"), \
                mock.patch.object(chatgpt_web, "_state", return_value={"n": 1, "text": "xin chào", "typed": 0, "path": "/c/moi"}), \
                mock.patch.object(chatgpt_web.time, "sleep"), mock.patch.object(chatgpt_web, "SETTLE", 0.0):
            text, _ = chatgpt_web._hoi_mot_lan("p", lambda t: True, 5.0, "")
        self.assertEqual(thu_tu, ["don", "dan", "gui"])
        self.assertEqual(text, "xin chào")


class PendingTest(unittest.TestCase):
    """Kiểm phản hồi (13/11/2026): gửi xong mà ChatGPT không trả lời (pending) hoặc kẹt giữa chừng thì làm mới trang để xem tin đã lên máy chủ chưa, gửi lại nếu chưa, và báo `ChatGPTPending`
    nếu vẫn không được, thay vì chờ hết giờ rồi để bước bị lặng lẽ bỏ qua."""
    PENDING = {"n": 0, "text": "", "typed": 0, "streaming": 0, "path": "/c/aaaa-1111"}
    TRA_LOI = {"n": 1, "text": "xin chào", "typed": 0, "streaming": 0, "path": "/c/aaaa-1111"}
    DANG_VIET_KET = {"n": 1, "text": "xin chà", "typed": 0, "streaming": 1, "path": "/c/aaaa-1111"}

    def chay(self, *, state_truoc, state_sau=None, thay_tin=True, done=lambda t: True, cuoc_day=True, api=None, timeout=600.0):
        """`state_truoc`: trạng thái trang TRƯỚC khi làm mới; `state_sau` (mặc định TRA_LOI): sau khi làm mới. Trả (kết quả hoặc lỗi, số lần làm mới, số lần dán, số lần gửi).
        `cuoc_day=False`: không giả `_cuoc_day` (test tự giả). `api`: kết quả `_theo_api` (dict, hoặc hàm nhận số lần hỏi); mặc định {} = không đọc được API."""
        self.moi = 0
        self.dan = 0
        self.gui = 0
        self.api_goi = 0
        self.go_args = []
        sau = state_sau if state_sau is not None else self.TRA_LOI
        clock = {"t": 0.0}

        def theo_api(*a, **k):
            self.api_goi += 1
            if api is None:
                return {}
            return api(self.api_goi) if callable(api) else api

        def now():
            clock["t"] += 1.0
            return clock["t"]

        def lam_moi(*a, **k):
            self.moi += 1
            return thay_tin
        cdp = mock.Mock()
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}), \
                (mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False) if cuoc_day else contextlib.nullcontext()), \
                mock.patch.object(chatgpt_web, "_don_o_soan"), \
                mock.patch.object(chatgpt_web, "_go_chu", side_effect=lambda *a, **k: (self.go_args.append(a), setattr(self, "dan", self.dan + 1))), \
                mock.patch.object(chatgpt_web, "_gui_tin", side_effect=lambda *a, **k: setattr(self, "gui", self.gui + 1)), \
                mock.patch.object(chatgpt_web, "_lam_moi_trang", side_effect=lam_moi), \
                mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/aaaa-1111"), \
                mock.patch.object(chatgpt_web, "_state", side_effect=lambda *a, **k: sau if self.moi else state_truoc), \
                mock.patch.object(chatgpt_web.time, "sleep"), mock.patch.object(chatgpt_web.time, "time", now), \
                mock.patch.object(chatgpt_web, "PENDING_SAU", 10), mock.patch.object(chatgpt_web, "STUCK_SAU", 10), \
                mock.patch.object(chatgpt_web, "SETTLE", 0.0), mock.patch.object(chatgpt_web, "CUOC_DAY_CHO", 0.0), \
                mock.patch.object(chatgpt_web, "_theo_api", side_effect=theo_api):
            try:
                kq = chatgpt_web._hoi_mot_lan("p", done, timeout, CUOC_A)
            except Exception as e:                   # noqa: BLE001 - trả lỗi để test kiểm loại lỗi
                kq = e
        return kq, self.moi, self.dan, self.gui

    def test_pending_lam_moi_thay_tin_da_len_thi_doc_lai_cau_tra_loi_khong_gui_lai(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.PENDING, thay_tin=True)
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual((moi, dan, gui), (1, 1, 1), "tin đã lên máy chủ thì chỉ làm mới trang, không dán và gửi lần nữa")

    def test_pending_lam_moi_khong_thay_tin_thi_gui_lai_dung_tin(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.PENDING, thay_tin=False)
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual((moi, dan, gui), (1, 2, 2), "máy chủ chưa nhận tin: dán và gửi lại một lần")

    def test_pending_mai_khong_het_thi_bao_chatgpt_pending_sau_so_lan_lam_moi_toi_da(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.PENDING, state_sau=self.PENDING, thay_tin=True)
        self.assertIsInstance(kq, chatgpt_web.ChatGPTPending)
        self.assertIn("pending", str(kq))
        self.assertEqual(moi, chatgpt_web.PENDING_LAM_MOI_TOI_DA)

    def test_dang_viet_ma_chu_dung_yen_thi_cung_lam_moi_de_doc_lai(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.DANG_VIET_KET, thay_tin=True, done=lambda t: t == "xin chào")
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual((moi, dan, gui), (1, 1, 1))

    def test_dang_tra_loi_binh_thuong_thi_khong_lam_moi(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.TRA_LOI)
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual(moi, 0)

    def test_cau_tra_loi_xong_ma_sai_dinh_dang_thi_bao_sai_dinh_dang_khong_coi_la_pending(self):
        """Lỗi thật 15/11/2026: ChatGPT trả lời bằng câu hỏi lại (156 ký tự, đã xong, không nút Ngừng). Trước đây đứng yên quá PENDING_SAU thì bị coi là pending:
        làm mới trang 2 lần rồi báo "không phản hồi (pending)", mất ~3 phút và không biết ChatGPT đã nói gì."""
        hoi_lai = {"n": 1, "typed": 0, "streaming": 0, "path": "/c/aaaa-1111",
                   "text": "ChatGPT đã nói:Bạn đã gửi nội dung phụ đề. Bạn muốn mình dịch toàn bộ sang tiếng Việt tự nhiên, giữ nguyên thứ tự và định dạng JSON như yêu cầu trong tệp."}
        kq, moi, dan, gui = self.chay(state_truoc=hoi_lai, state_sau=hoi_lai, done=lambda t: t.startswith("["))
        self.assertIsInstance(kq, chatgpt_web.ChatGPTWebError)
        self.assertNotIsInstance(kq, chatgpt_web.ChatGPTPending)
        self.assertIn("sai định dạng", str(kq))
        self.assertIn("Bạn muốn mình dịch", str(kq), "lỗi phải cho biết ChatGPT đã trả lời gì")
        self.assertEqual((moi, dan, gui), (0, 1, 1), "câu trả lời đã xong thì không làm mới trang, không gửi lại")

    def test_tom_tat_cau_tra_loi_sai_dinh_dang_cho_biet_doc_thieu_hay_ai_tra_sai(self):
        du = "JSON\n" + json.dumps([{"text": "câu %d" % i} for i in range(30)], ensure_ascii=False)
        tom = chatgpt_web._tom_tat_tra_loi(du)
        self.assertIn("mảng JSON: 30 phần tử", tom)
        self.assertIn("cuối:", tom)
        cut = chatgpt_web._tom_tat_tra_loi(du[:200])                     # đọc thiếu: mảng không đóng
        self.assertIn("mảng JSON: chưa trọn", cut)
        self.assertLess(len(chatgpt_web._tom_tat_tra_loi("x" * 5000)), 260, "bảng lỗi chỉ giữ 400 ký tự, phần tóm tắt phải ngắn")
        self.assertLess(len("ChatGPT trả về kết quả sai định dạng (" + tom), 400)

    def test_tom_tat_ghi_so_phan_tu_can_co_khi_biet(self):
        # 17/11/2026: lô 500 dòng, ChatGPT trả 498 dòng; ghi "498/500" thì biết ngay AI thiếu dòng chứ không phải trang đổi giao diện
        du = "JSON\n" + json.dumps(["câu %d" % i for i in range(498)], ensure_ascii=False)
        self.assertIn("mảng JSON: 498/500 phần tử", chatgpt_web._tom_tat_tra_loi(du, 500))
        self.assertIn("mảng JSON: 498/500 phần tử", chat_web.tom_tat_tra_loi(du, 500), "DeepSeek dùng chung bản tóm tắt")
        self.assertIn("mảng JSON: chưa trọn", chat_web.tom_tat_tra_loi(du[:3000], 500), "câu trả lời bị cụt")

    def test_chan_doan_dat_do_dai_chu_truoc_phan_dai(self):
        s = {"text": "abc", "path": "/c/x", "diag": {"method": "sel", "start": True, "counts": {"a" * 300: 1}, "outline": ["b" * 300]}}
        d = chatgpt_web._chan_doan(s)
        self.assertLess(d.index("độ dài chữ=3"), d.index("khối khớp bộ chọn"))

    def test_chu_doc_theo_cau_truc_khong_phai_cau_tra_loi_da_xong(self):
        """Lỗi AI web #45 (18/11/2026): không có khối trả lời nào, cách tìm theo cấu trúc đọc dòng chân trang "ChatGPT có thể mắc lỗi..." (58 ký tự ≥ 40) nên bị coi là câu
        trả lời đã xong, bỏ qua kiểm pending và báo "sai định dạng" sau 60 giây. Nay chữ đọc theo cấu trúc vẫn đi đường pending (làm mới trang rồi đọc lại)."""
        chan_trang = {"n": 1, "text": "ChatGPT có thể mắc lỗi. Hãy kiểm tra thông tin quan trọng.", "typed": 0, "streaming": 0, "path": "/c/aaaa-1111",
                      "diag": {"method": "cau-truc", "start": True}}
        kq, moi, dan, gui = self.chay(state_truoc=chan_trang, thay_tin=True, done=lambda t: t == "xin chào")
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual((moi, dan, gui), (1, 1, 1))

    def test_nghi_pending_ma_trang_bao_cuoc_day_thi_sang_cuoc_moi_khong_lam_moi_trang(self):
        """Khối trả lời chỉ có tiêu đề ẩn (chữ ngắn, đứng yên): trước khi làm mới trang vì nghi pending thì dò biểu ngữ "đã đầy" (làm mới cuộc đầy là vô ích)."""
        chi_tieu_de = {"n": 1, "text": "ChatGPT đã nói:", "typed": 0, "streaming": 0, "path": "/c/aaaa-1111", "diag": {"method": "[sel]", "start": True}}
        lan = {"n": 0}

        def day(*a, **k):
            lan["n"] += 1
            return lan["n"] >= 2                 # lần dò trước khi gửi: chưa đầy; lần dò lúc nghi pending: đã đầy
        with mock.patch.object(chatgpt_web, "_cuoc_day", side_effect=day):
            kq, moi, dan, gui = self.chay(state_truoc=chi_tieu_de, state_sau=chi_tieu_de, done=lambda t: False, cuoc_day=False)
        self.assertIsInstance(kq, chatgpt_web.ChatGPTCuocDay)
        self.assertEqual((moi, dan, gui), (0, 1, 1))

    def test_chan_doan_ghi_dau_chu_doc_theo_cau_truc(self):
        s = {"text": "ChatGPT đã nói:\nĐã xảy ra lỗi \"x\"", "path": "/c/x", "diag": {"method": "cau-truc", "start": True, "counts": {"a" * 300: 1}}}
        d = chatgpt_web._chan_doan(s)
        self.assertIn("chữ đọc theo cấu trúc=\"ChatGPT đã nói: Đã xảy ra lỗi 'x'\"", d)
        self.assertLess(d.index("chữ đọc theo cấu trúc"), d.index("khối khớp bộ chọn"), "đứng trước phần dài (bảng lỗi chỉ giữ 400 ký tự)")
        self.assertNotIn("chữ đọc theo cấu trúc", chatgpt_web._chan_doan({**s, "diag": {"method": "[sel]"}}), "đọc bằng bộ chọn thì không ghi chữ trả lời")

    def test_tra_loi_ngan_duoi_nguong_ma_dung_yen_van_kiem_pending(self):
        """Chỉ có tiêu đề ẩn "ChatGPT đã nói:" (chưa có chữ thật) thì vẫn là chưa trả lời: giữ đường làm mới trang."""
        chi_tieu_de = {"n": 1, "text": "ChatGPT đã nói:", "typed": 0, "streaming": 0, "path": "/c/aaaa-1111"}
        kq, moi, dan, gui = self.chay(state_truoc=chi_tieu_de, thay_tin=True, done=lambda t: t == "xin chào")
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual(moi, 1)

    def test_hoi_mot_lan_gui_ghi_chu_dinh_kem_cung_ma_voi_loi_nho(self):
        self.chay(state_truoc=self.TRA_LOI)
        a = self.go_args[0]
        nonce = a[2].split(")", 1)[0].lstrip("(")
        self.assertTrue(nonce.startswith("ref-"))
        self.assertEqual(a[3], chatgpt_web.GHI_CHU_DINH_KEM.format(nonce=nonce))

    def test_chatgpt_pending_la_loi_chatgpt_nen_cac_noi_goi_bat_duoc_nhu_cu(self):
        self.assertTrue(issubclass(chatgpt_web.ChatGPTPending, chatgpt_web.ChatGPTWebError))
        self.assertFalse(issubclass(chatgpt_web.ChatGPTPending, chatgpt_web.ChatGPTHetHanMuc))

    # ---- Lỗi AI web #48 (19/11/2026): khối trả lời của lượt RỖNG (độ dài chữ 0, không nút Ngừng) cả sau hai lần làm mới; nay hỏi API của trang.
    KHOI_RONG = {"n": 1, "text": "", "typed": 0, "streaming": 0, "path": "/c/aaaa-1111", "diag": {"method": '[data-content-search-unit-key$=":assistant"]', "start": True}}
    API_DANG = {"ok": True, "user": True, "msgs": [{"role": "assistant", "ct": "text", "st": "in_progress", "len": 0}]}
    API_CHUA = {"ok": True, "user": True, "msgs": []}

    @staticmethod
    def api_xong(text: str) -> dict:
        return {"ok": True, "user": True, "msgs": [{"role": "assistant", "ct": "text", "st": "finished_successfully", "len": len(text)}],
                "tra_loi": {"st": "finished_successfully", "het": True, "cuoi": True, "text": text}}

    def test_khoi_tra_loi_rong_ma_may_chu_da_xong_thi_lay_qua_api_khong_lam_moi_khong_gui_lai(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.KHOI_RONG, state_sau=self.KHOI_RONG, api=self.api_xong("xin chào"), done=lambda t: t == "xin chào")
        self.assertEqual(kq, ("xin chào", "https://chatgpt.com/c/aaaa-1111"))
        self.assertEqual((moi, dan, gui), (0, 1, 1), "trước đây: làm mới trang 2 lần rồi báo pending, người gọi gửi lại cùng lời nhờ")
        self.assertEqual(chatgpt_web._last["cach"], "api")

    def test_may_chu_con_dang_nghi_thi_cho_khong_lam_moi_khong_gui_lai(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.KHOI_RONG, state_sau=self.KHOI_RONG, done=lambda t: t == "xin chào",
                                      api=lambda n: self.API_DANG if n < 8 else self.api_xong("xin chào"))
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual((moi, dan, gui), (0, 1, 1), "ChatGPT còn đang nghĩ / viết là tiến triển, không phải pending")
        self.assertGreaterEqual(self.api_goi, 8)

    def test_may_chu_dang_nghi_mai_thi_het_gio_kem_chan_doan_khong_bao_pending(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.KHOI_RONG, state_sau=self.KHOI_RONG, api=self.API_DANG, timeout=200.0, done=lambda t: False)
        self.assertIsInstance(kq, chatgpt_web.ChatGPTWebError)
        self.assertNotIsInstance(kq, chatgpt_web.ChatGPTPending)
        self.assertIn("không phản hồi sau 200 giây", str(kq))
        self.assertIn("api=text:in_progress:0", str(kq))
        self.assertEqual((moi, gui), (0, 1))

    def test_may_chu_chua_co_tra_loi_thi_van_lam_moi_roi_bao_pending_kem_chan_doan_api(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.KHOI_RONG, state_sau=self.KHOI_RONG, api=self.API_CHUA, done=lambda t: False)
        self.assertIsInstance(kq, chatgpt_web.ChatGPTPending)
        self.assertEqual(moi, chatgpt_web.PENDING_LAM_MOI_TOI_DA)
        d = str(kq)
        self.assertIn("api=máy chủ có tin nhưng chưa có tin trả lời", d)
        self.assertLess(d.index("api="), d.index("độ dài chữ"), "điều máy chủ thấy đứng đầu chẩn đoán (bảng lỗi chỉ giữ 400 ký tự)")

    def test_may_chu_tra_loi_xong_ma_sai_dinh_dang_thi_bao_ngay(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.KHOI_RONG, state_sau=self.KHOI_RONG, api=self.api_xong("Bạn muốn mình dịch toàn bộ phụ đề không?"),
                                      done=lambda t: t.startswith("["))
        self.assertIsInstance(kq, chatgpt_web.ChatGPTWebError)
        self.assertNotIsInstance(kq, chatgpt_web.ChatGPTPending)
        self.assertIn("sai định dạng", str(kq))
        self.assertIn("đọc qua API của trang", str(kq))
        self.assertIn("Bạn muốn mình dịch", str(kq))
        self.assertEqual(moi, 0)

    def test_chu_tren_trang_thieu_ma_may_chu_du_thi_dung_ban_cua_may_chu_thay_vi_bao_sai_dinh_dang(self):
        thieu = {"n": 1, "text": "ChatGPT đã nói:" + "[[1, \"câu một\"], [2, \"câu" * 3, "typed": 0, "streaming": 0, "path": "/c/aaaa-1111",
                 "diag": {"method": "[sel]", "start": True}}
        du = '[[1, "câu một"], [2, "câu hai"]]'
        kq, moi, dan, gui = self.chay(state_truoc=thieu, state_sau=thieu, api=self.api_xong(du), done=lambda t: t == du)
        self.assertEqual(kq[0], du)
        self.assertEqual(moi, 0)

    def test_chu_tren_trang_dung_yen_ma_may_chu_con_viet_thi_chua_bao_sai_dinh_dang(self):
        dung_yen = {"n": 1, "text": "ChatGPT đã nói:" + "x" * 80, "typed": 0, "streaming": 0, "path": "/c/aaaa-1111", "diag": {"method": "[sel]", "start": True}}
        lan = {"n": 0}

        def api(n):
            lan["n"] = n
            return self.API_DANG if n < 3 else self.api_xong("xong rồi")
        kq, moi, dan, gui = self.chay(state_truoc=dung_yen, state_sau=dung_yen, api=api, done=lambda t: t == "xong rồi")
        self.assertEqual(kq[0], "xong rồi")
        self.assertEqual(moi, 0)

    def test_api_khong_doc_duoc_thi_giu_nguyen_duong_cu(self):
        kq, moi, dan, gui = self.chay(state_truoc=self.KHOI_RONG, thay_tin=True, done=lambda t: t == "xin chào")
        self.assertEqual(kq[0], "xin chào")
        self.assertEqual(moi, 1, "không đọc được API: làm mới trang như trước")
        self.assertGreater(self.api_goi, 0)

    def test_trang_dang_viet_binh_thuong_thi_khong_hoi_api(self):
        self.chay(state_truoc=self.TRA_LOI)
        self.assertEqual(self.api_goi, 0, "trang cho chữ trả lời bình thường thì không tốn thêm lần đọc API")


class XetApiTest(unittest.TestCase):
    XONG = {"st": "finished_successfully", "het": True, "cuoi": True, "text": "[1]"}

    def test_ket_luan(self):
        x = chatgpt_web._xet_api
        self.assertEqual(x({}), "")
        self.assertEqual(x({"ok": False, "loi": "HTTP 403"}), "")
        self.assertEqual(x({"ok": True, "user": False}), "", "máy chủ không có tin của lượt: để đường cũ gửi lại")
        self.assertEqual(x({"ok": True, "user": True, "msgs": []}), "chua")
        self.assertEqual(x({"ok": True, "user": True, "msgs": [{"ct": "reasoning_recap", "st": "finished_successfully"}, {"ct": "text", "st": "in_progress"}]}), "dang")
        self.assertEqual(x({"ok": True, "user": True, "msgs": [{"ct": "text", "st": "finished_successfully"}], "tra_loi": self.XONG}), "xong")
        self.assertEqual(x({"ok": True, "user": True, "msgs": [{"ct": "text", "st": "finished_successfully"}],
                            "tra_loi": {**self.XONG, "het": False, "cuoi": False}}), "chua", "còn tin khác sau câu chữ (công cụ...) thì chưa coi là xong")
        self.assertEqual(x({"ok": True, "user": True, "msgs": [{"ct": "text", "st": "finished_successfully"}], "tra_loi": {**self.XONG, "text": " "}}), "chua")
        self.assertEqual(x("không phải dict"), "")

    def test_tom_tat_ngan_khong_co_noi_dung(self):
        t = chatgpt_web._tom_tat_api
        self.assertEqual(t(None), "")
        self.assertEqual(t({}), "api=không đọc được")
        self.assertEqual(t({"ok": False, "loi": "HTTP 403"}), "api=lỗi (HTTP 403)")
        self.assertEqual(t({"ok": True, "user": False}), "api=máy chủ không có tin của lượt này")
        self.assertEqual(t({"ok": True, "user": True, "msgs": [{"ct": "reasoning_recap", "st": "finished_successfully", "len": 0},
                                                               {"ct": "text", "st": "in_progress", "len": 120}],
                            "tra_loi": {"text": "BÍ MẬT"}}), "api=reasoning_recap:finished_successfully:0 text:in_progress:120")

    def test_theo_api_khong_bao_gio_nem(self):
        cdp = mock.Mock()
        cdp.call.side_effect = RuntimeError("mất kết nối")
        self.assertEqual(chatgpt_web._theo_api(cdp, "s", "ref-1"), {})
        cdp.call.side_effect = None
        cdp.call.return_value = {"result": {"value": json.dumps({"ok": True, "user": True})}}
        self.assertEqual(chatgpt_web._theo_api(cdp, "s", "ref-1"), {"ok": True, "user": True})
        self.assertTrue(cdp.call.call_args.args[1]["awaitPromise"])


class NeoTheoMocTest(unittest.TestCase):
    """Neo theo số khối trả lời thay vì mã ref- (13/11/2026): tin dài bị chatgpt.com chuyển thành tệp đính kèm nên mã ref-
    biến mất khỏi trang; code dựa vào mốc số tin người dùng và các khối trả lời xuất hiện sau mốc."""

    def test_dau_moc_va_tra_loi_theo_moc_chong_loi_eval(self):
        cdp = mock.Mock()
        with mock.patch.object(chatgpt_web.chat_web, "_eval", side_effect=RuntimeError("eval lỗi")):
            self.assertEqual(chatgpt_web._dau_moc(cdp, "s"), {"user": 0, "sels": {}})
            self.assertEqual(chatgpt_web._tra_loi_theo_moc(cdp, "s", {"user": 0}), {"n": 0, "text": ""})

        with mock.patch.object(chatgpt_web.chat_web, "_eval", return_value=json.dumps({"user": 3, "sels": {"sel": 2}})):
            self.assertEqual(chatgpt_web._dau_moc(cdp, "s"), {"user": 3, "sels": {"sel": 2}})

        with mock.patch.object(chatgpt_web.chat_web, "_eval", return_value=json.dumps({"n": 1, "text": "câu trả lời", "sel": "sel"})):
            self.assertEqual(chatgpt_web._tra_loi_theo_moc(cdp, "s", {"user": 3}), {"n": 1, "text": "câu trả lời", "sel": "sel"})

    def test_da_gui_nhan_tin_di_qua_so_tin_user_hoac_nut_ngung(self):
        cdp = mock.Mock()
        # Không có ref- nhưng có stop button (đang trả lời)
        with mock.patch.object(chatgpt_web.chat_web, "_eval", return_value=json.dumps({"trong": True, "thay": False, "stop": True, "user": 1})):
            self.assertTrue(chatgpt_web._da_gui(cdp, "s", "ref-1", cho=0.1, moc={"user": 1}))

        # Không có ref- và không có stop nhưng có tin người dùng MỚI sau tin cuối lúc lấy mốc
        with mock.patch.object(chatgpt_web.chat_web, "_eval", return_value=json.dumps({"trong": True, "thay": False, "stop": False, "user": 2, "moi": True})):
            self.assertTrue(chatgpt_web._da_gui(cdp, "s", "ref-1", cho=0.1, moc={"user": 1}))

        # Số tin tăng mà không có tin mới sau mốc (trang vừa vẽ thêm lượt CŨ): chưa coi là đã gửi (lỗi AI web #39)
        with mock.patch.object(chatgpt_web.chat_web, "_eval", return_value=json.dumps({"trong": True, "thay": False, "stop": False, "user": 2, "moi": False})):
            self.assertFalse(chatgpt_web._da_gui(cdp, "s", "ref-1", cho=0.1, moc={"user": 1}))

        # Ô soạn chưa trống thì chưa coi là đã gửi
        with mock.patch.object(chatgpt_web.chat_web, "_eval", return_value=json.dumps({"trong": False, "thay": False, "stop": False, "user": 2})):
            self.assertFalse(chatgpt_web._da_gui(cdp, "s", "ref-1", cho=0.1, moc={"user": 1}))

    def test_tin_da_len_kiem_qua_moc_khi_khong_thay_nonce(self):
        cdp = mock.Mock()
        moc = {"user": 1, "sels": {"sel": 1}, "last_user": "m1:user"}
        # Không thấy nonce nhưng có tin người dùng mới sau mốc
        with mock.patch.object(chatgpt_web.chat_web, "_eval", side_effect=["khác", json.dumps({"moi": True})]):
            self.assertTrue(chatgpt_web._tin_da_len(cdp, "s", "ref-1", moc))

        # Không thấy nonce, không có tin mới (khối trả lời cũ vừa vẽ thêm không tính)
        with mock.patch.object(chatgpt_web.chat_web, "_eval", side_effect=["khác", json.dumps({"moi": False})]):
            self.assertFalse(chatgpt_web._tin_da_len(cdp, "s", "ref-1", moc))

        # Đọc lỗi thì coi là chưa lên
        with mock.patch.object(chatgpt_web.chat_web, "_eval", side_effect=["khác", "không phải JSON"]):
            self.assertFalse(chatgpt_web._tin_da_len(cdp, "s", "ref-1", moc))

    def test_moc_chi_lay_khi_trang_da_ve_xong_cac_luot_cu(self):
        """Lỗi AI web #39: mốc lấy lúc trang mới vẽ một phần; nay đọc lại tới khi ba lần liền giống nhau, cuộc cũ phải có ít nhất một tin người dùng."""
        cdp = mock.Mock()
        doc = [{"user": 0, "sels": {}}, {"user": 0, "sels": {}}, {"user": 0, "sels": {}}, {"user": 2, "sels": {"a": 1}, "last_user": "m2:user"},
               {"user": 3, "sels": {"a": 2}, "last_user": "m3:user"}, {"user": 3, "sels": {"a": 2}, "last_user": "m3:user"},
               {"user": 3, "sels": {"a": 2}, "last_user": "m3:user"}, {"user": 9, "sels": {}}]
        with mock.patch.object(chatgpt_web, "_dau_moc", side_effect=doc), mock.patch.object(chatgpt_web.time, "sleep"):
            self.assertEqual(chatgpt_web._moc_on_dinh(cdp, "s", True)["last_user"], "m3:user")
        with mock.patch.object(chatgpt_web, "_dau_moc", side_effect=doc[:3] + [{"user": 0, "sels": {}}] * 20), mock.patch.object(chatgpt_web.time, "sleep"):
            self.assertEqual(chatgpt_web._moc_on_dinh(cdp, "s", False), {"user": 0, "sels": {}}, "cuộc mới: trống mà ổn định là đủ")
        dem = mock.Mock(return_value={"user": 0, "sels": {}})
        with mock.patch.object(chatgpt_web, "_dau_moc", dem), mock.patch.object(chatgpt_web.time, "sleep"):
            chatgpt_web._moc_on_dinh(cdp, "s", True)
        self.assertEqual(dem.call_count, chatgpt_web.MOC_DOC_TOI_DA + 1, "cuộc cũ không bao giờ hiện tin thì thôi chờ sau số lần tối đa")

    def test_ghi_chu_go_khong_vao_thi_dan_thu_mot_lan(self):
        khung = _KhungSoan([SAN_SANG, SAN_SANG, SAN_SANG, SAN_SANG, SAN_SANG, {**SAN_SANG, "typed": 150}])
        dan: list = []
        goc = khung.eval

        def ev(cdp, sid, expression, timeout=20):
            if "ClipboardEvent" in expression:
                dan.append(expression)
            return goc(cdp, sid, expression, timeout)
        cdp = mock.Mock()
        with mock.patch.object(chatgpt_web.chat_web, "_eval", ev), mock.patch.object(chatgpt_web.time, "sleep"):
            self.assertTrue(chatgpt_web._them_ghi_chu(cdp, "sid", "(ref-abc) ghi chú (ref-abc-end)"))
        self.assertEqual(cdp.call.call_count, 1, "gõ một lần bằng insertText")
        self.assertEqual(len(dan), 1, "không vào thì dán đúng một lần")
        self.assertIn("ref-abc", dan[0])

    def test_hoi_mot_lan_doc_theo_moc_thi_chan_doan_ghi_ro_cach_lay(self):
        cdp = mock.Mock()
        state_khong_start = {"n": 0, "text": "", "typed": 0, "streaming": 0, "diag": {"start": False}, "path": "/c/moi"}
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}), \
                mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False), mock.patch.object(chatgpt_web, "_don_o_soan"), \
                mock.patch.object(chatgpt_web, "_moc_on_dinh", return_value={"user": 1, "sels": {}, "last_user": "m1:user"}), \
                mock.patch.object(chatgpt_web, "_go_chu"), mock.patch.object(chatgpt_web, "_gui_tin"), \
                mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/moi"), \
                mock.patch.object(chatgpt_web, "_state", return_value=state_khong_start), \
                mock.patch.object(chatgpt_web, "_tra_loi_theo_moc", return_value={"n": 1, "text": "x" * 80, "sel": "sel"}), \
                mock.patch.object(chatgpt_web.time, "sleep"), mock.patch.object(chatgpt_web, "SETTLE", 0.0), mock.patch.object(chatgpt_web, "GIVE_UP_STABLE", 0):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
                chatgpt_web._hoi_mot_lan("p", lambda t: False, 5.0, "")
        self.assertIn("cách lấy=theo mốc (sel)", str(cm.exception))

    def _hoi_voi_cac_trang_thai(self, cac_trang_thai: list, done, timeout: float = 5.0):
        cdp, seq = mock.Mock(), iter(cac_trang_thai)

        def state(*a, **k):
            return next(seq, cac_trang_thai[-1])
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}), \
                mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False), mock.patch.object(chatgpt_web, "_don_o_soan"), \
                mock.patch.object(chatgpt_web, "_moc_on_dinh", return_value={"user": 1, "sels": {}, "last_user": "m1:user"}), \
                mock.patch.object(chatgpt_web, "_go_chu"), mock.patch.object(chatgpt_web, "_gui_tin"), mock.patch.object(chatgpt_web, "_theo_api", return_value={}), \
                mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/moi"), mock.patch.object(chatgpt_web, "_state", state), \
                mock.patch.object(chatgpt_web.time, "sleep"), mock.patch.object(chatgpt_web, "SETTLE", 0.0), mock.patch.object(chatgpt_web, "GIVE_UP_STABLE", 0):
            return chatgpt_web._hoi_mot_lan("p", done, timeout, "")

    def test_con_dang_viet_thi_chu_trang_thai_dung_yen_khong_phai_sai_dinh_dang(self):
        """Lỗi AI web #61: ChatGPT đang "Đang tìm kiếm và kiểm tra tệp đính kèm" (còn nút Ngừng) mà chữ đứng yên quá GIVE_UP_STABLE thì trước đây bị báo sai định dạng."""
        dang_tim = {"n": 1, "text": "Đang tìm kiếm và kiểm tra tệp đính kèm Đang tìm kiếm và kiểm tra tệp đính kèm", "typed": 0, "streaming": 1,
                    "diag": {"start": True, "method": "cau-truc"}, "path": "/c/moi"}
        xong = {"n": 1, "text": '[[1, "Xin chào"]]', "typed": 0, "streaming": 0, "diag": {"start": True, "method": "sel"}, "path": "/c/moi"}
        text, _ = self._hoi_voi_cac_trang_thai([dang_tim] * 8 + [xong], lambda t: t.startswith("[[1"))
        self.assertEqual(text, '[[1, "Xin chào"]]')

    def test_da_xong_ma_sai_dinh_dang_van_bao_nhu_cu(self):
        sai = {"n": 1, "text": "Bạn muốn mình dịch toàn bộ sang tiếng Việt như yêu cầu trong tệp không?", "typed": 0, "streaming": 0,
               "diag": {"start": True, "method": "sel"}, "path": "/c/moi"}
        with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
            self._hoi_voi_cac_trang_thai([sai], lambda t: False)
        self.assertIn("sai định dạng", str(cm.exception))

    def test_hoi_mot_lan_doc_cau_tra_loi_theo_moc_khi_mat_ma_ref(self):
        cdp = mock.Mock()
        # State không có start (diag.start = False do mã ref- nằm trong tệp đính kèm bị ẩn), nhưng tra_loi_theo_moc thấy khối mới
        state_khong_start = {"n": 0, "text": "", "typed": 0, "streaming": 0, "diag": {"start": False}, "path": "/c/moi"}
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), \
                mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}), \
                mock.patch.object(chatgpt_web, "_cuoc_day", return_value=False), \
                mock.patch.object(chatgpt_web, "_don_o_soan"), \
                mock.patch.object(chatgpt_web, "_dau_moc", return_value={"user": 1, "sels": {"sel": 1}}), \
                mock.patch.object(chatgpt_web, "_go_chu"), \
                mock.patch.object(chatgpt_web, "_gui_tin"), \
                mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/moi"), \
                mock.patch.object(chatgpt_web, "_state", return_value=state_khong_start), \
                mock.patch.object(chatgpt_web, "_tra_loi_theo_moc", return_value={"n": 1, "text": "câu trả lời dài", "sel": "sel"}), \
                mock.patch.object(chatgpt_web.time, "sleep"), \
                mock.patch.object(chatgpt_web, "SETTLE", 0.0):
            text, link = chatgpt_web._hoi_mot_lan("prompt dài", lambda t: "câu trả lời dài" in t, 5.0, "")
        self.assertEqual(text, "câu trả lời dài")
        self.assertEqual(link, "https://chatgpt.com/c/moi")


# Trang giả có cấu trúc chatgpt.com đã đo (13/11 và 15/11/2026): mỗi lượt bọc trong [data-turn-key], tin người dùng / trả lời có data-content-search-unit-key "<mã>:user" / ":assistant".
def _luot(ma: str, hoi: str, tra_loi: str | None) -> str:
    tl = f'<div data-content-search-unit-key="{ma}:assistant"><h4>ChatGPT đã nói:</h4><p>{tra_loi}</p></div>' if tra_loi is not None else ""
    return f'<div data-turn-key="{ma}"><div data-content-search-unit-key="{ma}:user"><p>{hoi}</p></div>{tl}</div>'


_KHUNG = ('<form><div data-composer-attachments><div class="composer-attachment-surface">Văn bản đã dán (3).txt<br>Tài liệu</div></div>'
          '<div id="prompt-textarea" contenteditable="true">ghi chú</div><button aria-label="Gửi lời nhắc" disabled>↑</button></form>'
          '<div role="alert">Không tải lên được tệp</div>')


@unittest.skipUnless(dieu_khien_trinh_duyet.tim_trinh_duyet(), "cần Edge/Chrome để chạy script trên DOM thật")
class ScriptTrenTrangThatTest(unittest.TestCase):
    """Chạy ĐÚNG các script đọc trang của `chatgpt_web` trên Edge/Chrome ẩn (hồ sơ tạm, không đụng hồ sơ đăng nhập). Lỗi AI web #39 (17/11/2026): đọc theo mốc ĐẾM khối nên khi mốc thiếu
    lượt trước (trang chưa vẽ xong), câu trả lời của lượt trước bị coi là câu trả lời mới; nay neo theo tin người dùng cuối cùng lúc lấy mốc."""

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
        v = r.get("result", {}).get("value")
        return json.loads(v) if isinstance(v, str) else v

    def trang(self, *luot: str, khung: str = ""):
        self.chay("document.body.innerHTML = " + json.dumps("<main>" + "".join(luot) + "</main>" + khung) + "; true")

    def moc(self) -> dict:
        return self.chay(chatgpt_web._js_soan(chatgpt_web._MOC_SCRIPT))

    def theo_moc(self, moc: dict) -> dict:
        return self.chay(chatgpt_web._js_soan(chatgpt_web._TRA_LOI_THEO_MOC_SCRIPT, moc=moc))

    def test_moc_ghi_khoa_cua_tin_nguoi_dung_cuoi(self):
        self.trang(_luot("m1", "hỏi 1", "đáp 1"), _luot("m2", "hỏi 2", "đáp 2"))
        m = self.moc()
        self.assertEqual((m["user"], m["last_user"]), (2, "m2:user"))

    def test_chua_co_tin_moi_thi_khong_doc_cau_tra_loi_cu_du_dem_khoi_sai(self):
        self.trang(_luot("m1", "hỏi thuật ngữ", '[{"term": "林枫", "use": "Lâm Phong"}]'))
        m = {**self.moc(), "sels": {}}                                  # mốc đếm thiếu khối trả lời (trang chưa vẽ xong lượt trước), như lỗi #39
        self.assertEqual(self.theo_moc(m)["n"], 0, "cách cũ đọc khối trả lời CŨ thành câu trả lời của lượt này")
        self.assertFalse(self.chay(chatgpt_web._js_soan(chatgpt_web._TIN_MOI_SCRIPT, moc=m))["moi"])

    def test_co_tin_moi_thi_chi_doc_cau_tra_loi_sau_no(self):
        cu = _luot("m1", "hỏi thuật ngữ", "bảng thuật ngữ cũ")
        self.trang(cu)
        m = self.moc()
        self.trang(cu, _luot("m2", "rà lại", None))
        self.assertEqual(self.theo_moc(m)["n"], 0, "tin đã lên nhưng chưa có câu trả lời")
        self.assertTrue(self.chay(chatgpt_web._js_soan(chatgpt_web._TIN_MOI_SCRIPT, moc=m))["moi"])
        self.trang(cu, _luot("m2", "rà lại", "[[1, \"câu mới\"]]"))
        r = self.theo_moc(m)
        self.assertEqual(r["n"], 1)
        self.assertIn("câu mới", r["text"])
        self.assertNotIn("bảng thuật ngữ cũ", r["text"])

    def test_luot_cu_bi_an_bot_khoi_van_doc_dung(self):
        """Trang chỉ giữ vài lượt gần nhất (ảo hoá): số tin người dùng GIẢM sau khi gửi mà vẫn nhận ra tin mới."""
        self.trang(_luot("m1", "a", "b"), _luot("m2", "c", "d"), _luot("m3", "e", "f"))
        m = self.moc()
        self.trang(_luot("m3", "e", "f"), _luot("m4", "rà lại", "đáp mới"))
        self.assertEqual(self.theo_moc(m)["text"].count("đáp mới"), 1)

    def test_moc_mat_tin_neo_thi_khong_doan(self):
        self.trang(_luot("m1", "a", "b"))
        m = self.moc()
        self.trang(_luot("m9", "khác", "trả lời khác"))
        self.assertEqual(self.theo_moc(m)["n"], 0)

    def test_cuoc_moi_chua_co_tin_thi_so_theo_so_luong(self):
        self.trang()
        m = self.moc()
        self.assertEqual((m["user"], m["last_user"]), (0, ""))
        self.trang(_luot("m1", "hỏi", "đáp"))
        self.assertEqual(self.theo_moc(m)["n"], 1)

    def test_tim_theo_cau_truc_khong_doc_dong_chan_trang_dinh(self):
        """Lỗi AI web #45: chưa có khối trả lời, cách tìm theo cấu trúc leo lên tới khung trò chuyện và đọc dòng "ChatGPT có thể mắc lỗi..." (div.sticky cạnh khung)."""
        nonce = "ref-abc123"
        tin = f'<div data-turn-key="m1"><div data-content-search-unit-key="m1:user"><p>({nonce}) dịch giúp ({nonce}-end)</p></div></div>'
        chan = '<div style="position: {}; bottom: 0">ChatGPT có thể mắc lỗi. Hãy kiểm tra thông tin quan trọng.</div>'
        doc = lambda: self.chay(chatgpt_web._script(claude_web._STATE_SCRIPT, nonce))      # noqa: E731
        self.chay("document.body.innerHTML = " + json.dumps(f'<main><div class="khung">{tin}</div>{chan.format("static")}</main>') + "; true")
        self.assertEqual(doc()["n"], 1, "phần tử thường đứng sau khung vẫn được đọc như trước (dò lại test nếu đổi)")
        self.chay("document.body.innerHTML = " + json.dumps(f'<main><div class="khung">{tin}</div>{chan.format("sticky")}</main>') + "; true")
        s = doc()
        self.assertEqual((s["n"], s["text"]), (0, ""), "phần tử dính (sticky) không phải câu trả lời")

    def test_bieu_ngu_day_khong_nham_cau_thoai_cu_hay_loi_nho(self):
        nonce = "ref-abc123"
        do = lambda: self.chay(chatgpt_web._DAY_SCRIPT.replace("__NONCE__", json.dumps(nonce)).replace("__PATTERN__", json.dumps(chatgpt_web.CUOC_DAY_MAU)))  # noqa: E731
        cu = _luot("m1", "Cuộc trò chuyện này quá dài rồi.", None) + \
            '<div data-content-search-unit-key="m1:assistant"><pre><code><span>[57, "Cuộc trò chuyện này quá dài rồi."]</span></code></pre></div>'
        self.trang(cu)
        self.assertFalse(do(), "câu thoại trong tin người dùng và trong khối mã của bản dịch cũ không phải biểu ngữ")
        self.trang(cu, f'<div data-turn-key="m2"><div data-content-search-unit-key="m2:user"><p>({nonce}) hỏi</p></div>'
                       '<div data-content-search-unit-key="m2:system"><h4>ChatGPT đã nói:</h4><p>Cửa sổ ngữ cảnh đã đầy.</p></div></div>')
        self.assertTrue(do())

    # ---- _API_SCRIPT (lỗi AI web #48): `fetch` giả trả cấu trúc /backend-api/conversation/<mã> như đã đo 19/11/2026 (mapping, current_node, reasoning_recap không có chữ).
    NONCE = "ref-abc123"

    @staticmethod
    def cuoc(current: str, a1_status: str = "finished_successfully") -> dict:
        def tin(cha, con, role, ct, chu, status="finished_successfully", end=None, channel=None):
            m = {"author": {"role": role}, "content": {"content_type": ct, "parts": [chu] if chu is not None else []}, "status": status,
                 "end_turn": end, "recipient": "all", "channel": channel}
            return {"message": m, "parent": cha, "children": con}
        mp = {"r": {"message": None, "parent": None, "children": ["u0"]},
              "u0": tin("r", ["a0", "x"], "user", "text", "lượt cũ (ref-cu0000)"),
              "a0": tin("u0", ["u1"], "assistant", "text", "đáp cũ", end=True, channel="final"),
              "x": tin("u0", [], "assistant", "text", "nhánh khác", end=True, channel="final"),
              "u1": tin("a0", ["rr"], "user", "text", "(ref-abc123)\nrà lại\n(ref-abc123-end)"),
              "rr": tin("u1", ["a1"], "assistant", "reasoning_recap", None),
              "a1": tin("rr", ["u2"], "assistant", "text", '```json\n[[1, "câu một"]]\n```', status=a1_status, end=a1_status != "in_progress", channel="final"),
              "u2": tin("a1", ["a2"], "user", "text", "lượt sau"),
              "a2": tin("u2", [], "assistant", "text", "đáp của lượt sau", end=True, channel="final")}
        return {"mapping": mp, "current_node": current}

    def api(self, conv: dict, nonce: str = NONCE) -> tuple[dict, str]:
        self.chay("window.fetch = async (url, opt) => { window.__hdr = (opt && opt.headers) || {}; return {ok: true, status: 200, json: async () => "
                  "(String(url).includes('/api/auth/session') ? {accessToken: 'TOKEN-BI-MAT'} : " + json.dumps(conv) + ")}; }; true")
        r = self.cdp.call("Runtime.evaluate", {"expression": f"{chatgpt_web._API_SCRIPT}({json.dumps(nonce)}, '6afe0000-0000-0000-0000-000000000000')",
                                               "returnByValue": True, "awaitPromise": True}, session=self.sid)
        if "exceptionDetails" in r:
            raise AssertionError(str(r["exceptionDetails"])[:300])
        tho = r["result"]["value"]
        return json.loads(tho), tho

    def test_api_doc_cau_tra_loi_cua_luot_bo_qua_tin_nghi_va_luot_sau(self):
        a, tho = self.api(self.cuoc("a2"))
        self.assertTrue(a["ok"] and a["user"])
        self.assertEqual([(m["ct"], m["st"]) for m in a["msgs"]], [("reasoning_recap", "finished_successfully"), ("text", "finished_successfully")],
                         "dừng ở tin người dùng kế tiếp, không lấy câu trả lời của lượt sau")
        self.assertEqual(a["tra_loi"]["text"], '```json\n[[1, "câu một"]]\n```')
        self.assertEqual(chatgpt_web._xet_api(a), "xong")
        self.assertEqual(chatgpt_web.chat_web.extract_json_array(a["tra_loi"]["text"]), [[1, "câu một"]], "chữ thô của máy chủ (markdown) vẫn đọc được mảng")
        self.assertNotIn("TOKEN-BI-MAT", tho, "dấu đăng nhập không bao giờ ra khỏi trang")
        self.assertEqual(self.chay("JSON.stringify(window.__hdr)"), {"Authorization": "Bearer TOKEN-BI-MAT"})

    def test_api_dang_viet_va_nhanh_hien_tai_o_cho_khac(self):
        a, _ = self.api(self.cuoc("a1", a1_status="in_progress"))
        self.assertEqual(chatgpt_web._xet_api(a), "dang")
        a, _ = self.api(self.cuoc("x"))                                 # nhánh đang hiện không đi qua tin của lượt: theo con cuối cùng
        self.assertEqual(a["tra_loi"]["text"], '```json\n[[1, "câu một"]]\n```')

    def test_api_khong_thay_tin_cua_luot(self):
        a, _ = self.api(self.cuoc("a2"), nonce="ref-khac99")
        self.assertEqual((a["ok"], a["user"]), (True, False))
        self.assertEqual(chatgpt_web._xet_api(a), "")

    def test_da_gui_va_chan_doan_khung_soan(self):
        self.trang(_luot("m1", "a", "b"), khung=_KHUNG)
        m = self.moc()
        d = self.chay(chatgpt_web._js_soan(chatgpt_web._DA_GUI_SCRIPT, "ref-x", moc=m))
        self.assertEqual((d["trong"], d["moi"]), (False, False))
        k = self.chay(chatgpt_web._js_soan(chatgpt_web._KET_SOAN_SCRIPT))
        self.assertEqual(k["the"], "Văn bản đã dán (3).txt Tài liệu")
        self.assertEqual(k["bao"], "Không tải lên được tệp")
        s = self.chay(chatgpt_web._js_soan(chatgpt_web._SOAN_TIN_SCRIPT))
        self.assertEqual((s["chips"], s["send"], s["send_on"]), (1, True, False))

    def test_o_gop_y_cua_bang_khao_sat_khong_bi_nham_la_o_soan_tin(self):
        # Lỗi AI web #56 (20/11/2026): sau câu trả lời dịch, chatgpt.com hiện bảng khảo sát có `textarea` "Share any additional feedback..." đứng TRƯỚC ô soạn tin (ProseMirror trong form,
        # không còn id prompt-textarea). Bộ chọn cũ có `textarea` trơn nên lời nhờ bị gõ vào ô góp ý, ô soạn trống, nút Gửi không hiện ("nút Gửi=không thấy").
        khao_sat = ('<div><span>Select all that apply. Optional.</span><button>Follow my instructions more closely</button>'
                    '<textarea placeholder="Share any additional feedback...">lời nhờ gõ nhầm</textarea><button>Submit feedback</button></div>')
        soan = ('<form><div class="ProseMirror" contenteditable="true"><p>lời nhờ</p></div>'
                '<button aria-label="Thêm tệp và nội dung khác">+</button><button aria-label="Gửi">↑</button></form>')
        self.trang(_luot("m1", "a", "b") + khao_sat, khung=soan)
        self.assertEqual(self.chay(chatgpt_web._script("(() => JSON.stringify(document.querySelector(__INPUT__).tagName))()")), "DIV")
        s = self.chay(chatgpt_web._js_soan(chatgpt_web._SOAN_TIN_SCRIPT))
        self.assertEqual((s["typed"], s["send"], s["send_on"]), (len("lời nhờ"), True, True))
        self.assertTrue(self.chay(chatgpt_web._js_soan(chatgpt_web._BAM_GUI_CG_SCRIPT)), "bấm được nút Gửi của khung soạn")


class DonChatCuTest(_Cau):
    def test_ma_cuoc_lay_tu_link(self):
        self.assertEqual(chatgpt_web._ma_cuoc(CUOC_A), "aaaa-1111")
        self.assertEqual(chatgpt_web._ma_cuoc(CUOC_A + "?model=x"), "aaaa-1111")
        self.assertEqual(chatgpt_web._ma_cuoc("https://chatgpt.com/"), "")

    def test_luon_giu_cuoc_van_ban_va_cuoc_rieng_cua_page(self):
        chatgpt_web._update_config(cuoc_van_ban=CUOC_A)
        cdp = mock.Mock()
        cdp.call.side_effect = lambda method, params=None, **kw: (
            {"result": {"value": json.dumps({"ok": True, "deleted": 5, "total": 9, "protected": 2})}} if method == "Runtime.evaluate" else {})
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), \
             mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}):
            kq = chatgpt_web.clean_old_sessions(keep=2, giu_lai=[CUOC_B, "rác", ""])
        bieu_thuc = next(c.args[1]["expression"] for c in cdp.call.call_args_list if c.args[0] == "Runtime.evaluate")
        self.assertTrue(bieu_thuc.endswith('(2, false, ["aaaa-1111", "bbbb-2222"])'))
        self.assertEqual((kq["deleted"], kq["kept"], kq["protected"]), (5, 4, 2))
        self.assertNotIn("accessToken", json.dumps(kq))

    def test_trang_bao_loi_thi_bao_loi_khong_gia_vo_thanh_cong(self):
        cdp = mock.Mock()
        cdp.call.side_effect = lambda method, params=None, **kw: (
            {"result": {"value": json.dumps({"ok": False, "error": "Xoá cuộc trò chuyện lỗi (HTTP 403)."})}} if method == "Runtime.evaluate" else {})
        with mock.patch.object(chatgpt_web, "_page", return_value=(cdp, "s")), \
             mock.patch.object(chatgpt_web, "_cho_o_chat", return_value={"input": True}):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as cm:
                chatgpt_web.clean_old_sessions()
        self.assertIn("HTTP 403", str(cm.exception))

    def test_bo_don_chung_truyen_cuoc_rieng_cua_page_va_bo_qua_khi_chua_dang_nhap(self):
        with mock.patch.object(don_dep_phien, "CLEANUP_FILE", Path(self.tmp.name) / "c.json"), \
             mock.patch.object(don_dep_phien, "_cuoc_chatgpt_can_giu", return_value=[CUOC_B]), \
             mock.patch.object(chatgpt_web, "clean_old_sessions", return_value={"ok": True, "deleted": 1}) as don:
            kq = don_dep_phien.clean_ai_sessions("chatgpt")
            self.assertTrue(kq["ok"])
            self.assertEqual(don.call_args.kwargs["giu_lai"], [CUOC_B])
            with mock.patch.object(chatgpt_web, "da_dang_nhap", return_value=False), \
                 mock.patch.object(don_dep_phien.grok_web, "da_dang_nhap", return_value=False), \
                 mock.patch.object(don_dep_phien.chat_web, "clean_old_sessions", return_value={"ok": True}), \
                 mock.patch.object(don_dep_phien.gemini_web, "clean_old_sessions", return_value={"ok": True}), \
                 mock.patch.object(don_dep_phien.meta_web, "clean_old_sessions", return_value={"ok": True}):
                don.reset_mock()
                kq = don_dep_phien.clean_ai_sessions("all")
            don.assert_not_called()
            self.assertNotIn("chatgpt", kq["results"])

    def test_khong_doc_duoc_cuoc_rieng_cua_page_thi_khong_don(self):
        with mock.patch.object(don_dep_phien, "CLEANUP_FILE", Path(self.tmp.name) / "c.json"), \
             mock.patch("backend.noi_dung.services.du_lieu.cac_link_phien_chat", side_effect=RuntimeError("hỏng")), \
             mock.patch.object(chatgpt_web, "clean_old_sessions") as don:
            kq = don_dep_phien.clean_ai_sessions("chatgpt")
        don.assert_not_called()
        self.assertFalse(kq["ok"])
        self.assertIn("ChatGPT", kq["message"])


if __name__ == "__main__":
    unittest.main()
