"""ChatGPT web cho việc văn bản (AI dịch): dùng lại cuộc trò chuyện gần nhất, chỉ mở cuộc mới khi cuộc đó lỗi; và dọn chat cũ.

Người dùng báo 09/11/2026: mỗi lần dịch ChatGPT lại mở một đoạn chat mới, sai quy ước "chỉ dùng đoạn chat gần nhất, đoạn đó lỗi mới mở
đoạn mới" (quy ước có từ DeepSeek, xem `chat_web`). Cùng lúc thêm việc dọn chat cũ cho ChatGPT như DeepSeek/Gemini/Meta.
"""

from pathlib import Path
import json
import tempfile
import unittest
from unittest import mock

from backend.services.ai import chatgpt_web, dich, don_dep_phien

CUOC_A = "https://chatgpt.com/c/aaaa-1111"
CUOC_B = "https://chatgpt.com/c/bbbb-2222"


class _Cau(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(chatgpt_web, "CONFIG_FILE", Path(self.tmp.name) / "g.json"),
                  mock.patch.object(chatgpt_web, "_het_han_muc_den", 0.0)):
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

    def test_cuoc_loi_thi_quen_de_lan_thu_lai_mo_cuoc_moi(self):
        with self.hoi(("a", CUOC_A), chatgpt_web.ChatGPTWebError("ChatGPT không phản hồi sau 300 giây."), ("c", CUOC_B), ("d", CUOC_B)):
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            with self.assertRaises(chatgpt_web.ChatGPTWebError):
                chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            self.assertEqual(chatgpt_web.cuoc_van_ban(), "")
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
            chatgpt_web.ask("p", lambda t: True, url=chatgpt_web.CUOC_VAN_BAN)
        self.assertEqual(self.mo, ["", CUOC_A, "", CUOC_B])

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
             mock.patch.object(chatgpt_web.chat_web, "_press_enter"), \
             mock.patch.object(chatgpt_web.chat_web, "_eval", return_value="https://chatgpt.com/c/moi"), \
             mock.patch.object(chatgpt_web, "_cuoc_day", side_effect=lambda *a, **k: ds.pop(0) if ds else False), \
             mock.patch.object(chatgpt_web, "_state", side_effect=lambda *a, **k: st.pop(0) if len(st) > 1 else st[0]), \
             mock.patch.object(chatgpt_web.time, "sleep"), \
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
             mock.patch("backend.services.noi_dung.du_lieu.cac_link_phien_chat", side_effect=RuntimeError("hỏng")), \
             mock.patch.object(chatgpt_web, "clean_old_sessions") as don:
            kq = don_dep_phien.clean_ai_sessions("chatgpt")
        don.assert_not_called()
        self.assertFalse(kq["ok"])
        self.assertIn("ChatGPT", kq["message"])


if __name__ == "__main__":
    unittest.main()
