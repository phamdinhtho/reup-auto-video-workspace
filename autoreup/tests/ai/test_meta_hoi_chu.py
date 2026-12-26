"""Meta AI hỏi bằng chữ (`meta_web.hoi_chu`, `_gui_tin`, `_phan_moi`) với trang giả, lỗi AI web #60 (21/11/2026): lời nhờ dịch dài bị bấm Gửi khi nút còn tắt
(lời nhờ nằm lại trong ô nhập), Meta viết dở rồi đứng yên, và bảng lỗi chỉ trích được chính lời nhờ. Không mở trình duyệt, không gửi gì thật."""
import json
import unittest
from unittest import mock

from backend.ai.services import loi_ai_web, meta_web as mw

PROMPT = 'Translate every item into Vietnamese.\n[[1, "你好"], [2, "再见"]]'
DUOI_CU = 'Translate every item into Vietnamese.\n[[1, "早上好"], [2, "晚安"]]'
TRUOC = "Đoạn chat dịch\n" + DUOI_CU + "\n1 | Chào buổi sáng\n2 | Chúc ngủ ngon\nHỏi Meta AI... Tức thì"
DU = "\n1 | Xin chào\n2 | Tạm biệt\n"


class _Done:
    """`done` của chuỗi dịch: đủ khi đọc được dòng 1 và 2."""
    can = 2

    def __call__(self, phan):
        return "1 | Xin chào" in phan and "2 | Tạm biệt" in phan

    def dem(self, phan):
        return sum(1 for x in ("1 | ", "2 | ") if x in phan)


class _Trang:
    """Trang Meta giả. `nut`: trạng thái nút Gửi lần lượt ('tat' | 'bat' | 'dung' = không có nút Gửi, đang là nút Dừng); `nut_sau_gui`: trạng thái
    nút từ khi tin đã đi (bỏ trống thì vẫn theo `nut`); `o_nhap`: số ký tự còn trong ô nhập sau
    mỗi lần bấm Gửi; `chu`: chữ của trang lần lượt sau khi gửi; `sau_tai_lai`: chữ của trang sau khi tải lại đoạn chat."""

    def __init__(self, nut=("bat",), o_nhap=(0,), chu=(), sau_tai_lai=None, nut_sau_gui=None):
        self.nut, self.o_nhap, self.chu = list(nut), list(o_nhap), list(chu)
        self.sau_tai_lai, self.nut_sau_gui = sau_tai_lai, nut_sau_gui
        self.cur, self.bam, self.tai_lai, self.da_gui = TRUOC, [], [], False
        self.t = 0.0
        self.cau_hinh, self.da_ghi = {"cuoc_dich": "https://www.meta.ai/prompt/abc123def456"}, []

    def _nut(self):
        if self.da_gui and self.nut_sau_gui is not None:
            return self.nut_sau_gui
        return self.nut.pop(0) if len(self.nut) > 1 else self.nut[0]

    def eval(self, c, s, expr, timeout=20):
        if expr == "location.href":
            return "https://www.meta.ai/prompt/abc123def456"
        if expr == mw._SEND_CLICK:
            st = self._nut()
            self.bam.append((self.t, st))
            if st == "dung":
                return False
            if st == "bat":
                con = self.o_nhap.pop(0) if self.o_nhap else 0
                self.da_gui = self.da_gui or con == 0
            return True
        if expr == mw._SEND_STATE:
            st = self._nut()
            return None if st == "dung" else json.dumps({"disabled": st == "tat"})
        if expr == mw._js(mw._O_NHAP_CON):
            return 0 if self.da_gui else len(PROMPT)
        if expr == "document.body.innerText":
            if self.da_gui and self.chu:
                self.cur = self.chu.pop(0)
            return self.cur
        return None

    def mo_lai(self, c, s, url=None, force_new=False):
        if not self.da_gui:
            return                                           # `hoi_chu` mở đoạn chat dịch trước khi gửi: không phải tải lại
        self.tai_lai.append(url)
        if self.sau_tai_lai is not None:
            self.cur, self.chu = self.sau_tai_lai, []

    def ngu(self, s):
        self.t += s

    def ghi_cau_hinh(self, *a, **k):
        self.da_ghi.append(k)

    def chay(self, ham, *a, **k):
        cdp = mock.Mock()
        cdp.call.side_effect = getattr(self, "goi", None)
        with mock.patch.object(mw, "_page", return_value=(cdp, "sid")), mock.patch.object(mw, "_open_chat", self.mo_lai), \
                mock.patch.object(mw, "_read_config", return_value=self.cau_hinh), \
                mock.patch.object(mw, "_update_config", self.ghi_cau_hinh), mock.patch.object(mw, "_close_session"), \
                mock.patch.object(mw.chat_web, "_eval", self.eval), mock.patch.object(mw.time, "sleep", self.ngu), \
                mock.patch.object(mw.time, "time", lambda: self.t), mock.patch.object(loi_ai_web, "ghi_loi"):
            return ham(cdp, *a, **k)


class PhanMoiTest(unittest.TestCase):
    def test_bo_tin_vua_gui_ma_trang_hien_lai(self):
        sau = TRUOC + "\n" + PROMPT + DU + "Hỏi Meta AI... Tức thì"
        phan = mw._phan_moi(TRUOC, sau, PROMPT)
        self.assertNotIn("Translate every item", phan, "bảng lỗi phải trích câu trả lời, không phải lời nhờ")
        self.assertIn("1 | Xin chào", phan)

    def test_tin_dai_bi_thu_gon_van_bo_duoc_phan_loi_dan(self):
        """Meta thu gọn tin dài (nút "Mở rộng tin nhắn"): trang chỉ hiện tới hết lời dặn, không có mảng câu nguồn (đo thật 21/11/2026)."""
        sau = TRUOC + "\nTranslate every item into Vietnamese.\nTôi chưa thấy nội dung đầu vào.\nHỏi Meta AI... Tức thì"
        phan = mw._phan_moi(TRUOC, sau, PROMPT)
        self.assertNotIn("Translate every item", phan)
        self.assertIn("chưa thấy nội dung đầu vào", phan)
        self.assertEqual(mw._phan_moi("", sau, PROMPT, chac=True), "", "sau khi tải lại chỉ tin đuôi riêng của lô này")

    def test_trang_dung_lai_khong_thay_duoi_loi_nho_nay_thi_khong_nhan_cau_tra_loi_cu(self):
        """Sau khi tải lại, trang chỉ có lô trước (cùng câu mở đầu, khác đuôi): không được nhận câu trả lời của lô trước."""
        self.assertEqual(mw._phan_moi("", TRUOC, PROMPT, chac=True), "")
        self.assertIn("1 | Chào buổi sáng", mw._phan_moi("", TRUOC, PROMPT), "không `chac` thì giữ cách cũ (lấy dư)")
        self.assertIn("1 | Xin chào", mw._phan_moi("", TRUOC + "\n" + PROMPT + DU, PROMPT, chac=True))


class GuiTinTest(unittest.TestCase):
    def test_cho_nut_gui_bat_roi_moi_bam(self):
        trang = _Trang(nut=("tat", "tat", "tat", "tat", "bat"))
        trang.chay(lambda cdp: mw._gui_tin(cdp, "sid", PROMPT))
        self.assertEqual([st for _, st in trang.bam], ["bat"], "chỉ bấm một lần, khi nút đã bật")
        self.assertTrue(trang.da_gui)

    def test_bam_ma_loi_nho_van_nam_trong_o_nhap_thi_bam_lai(self):
        trang = _Trang(o_nhap=(len(PROMPT), 0))
        trang.chay(lambda cdp: mw._gui_tin(cdp, "sid", PROMPT))
        self.assertEqual(len(trang.bam), 2)
        self.assertTrue(trang.da_gui)

    def test_bam_mai_khong_di_thi_bao_loi_ro_rang(self):
        trang = _Trang(o_nhap=(len(PROMPT),) * 5)
        enter = []
        with mock.patch.object(mw.chat_web, "_press_enter", lambda c, s: enter.append(trang.t)):
            with self.assertRaises(mw.MetaWebError) as cm:
                trang.chay(lambda cdp: mw._gui_tin(cdp, "sid", PROMPT))
        self.assertIn("không nhận tin", str(cm.exception))
        self.assertEqual(len(trang.bam), mw.GUI_THU)
        self.assertEqual(len(enter), 1, "bấm không đi thì nhấn Enter thêm đúng một lần trước khi báo lỗi")

    def test_loi_114_bam_khong_di_thi_nhan_enter_va_loi_co_chan_doan(self):
        """Lỗi AI web #114 (01/12/2026): bấm Gửi 3 lần không đi, bảng lỗi không cho biết nút Gửi lúc đó bật hay tắt."""
        trang = _Trang(o_nhap=(len(PROMPT),) * 5)
        goc = trang.eval
        trang.eval = lambda c, s, expr, timeout=20: ("đường dẫn /prompt/x, nút composer-send-button|Gửi(tắt)" if expr == mw._js(mw._CHAN_DOAN_SOAN)
                                                    else goc(c, s, expr, timeout))
        with mock.patch.object(mw.chat_web, "_press_enter"):
            with self.assertRaises(mw.MetaWebError) as cm:
                trang.chay(lambda cdp: mw._gui_tin(cdp, "sid", PROMPT))
        self.assertIn("nhấn Enter", str(cm.exception))
        self.assertIn("Gửi(tắt)", getattr(cm.exception, "chan_doan", ""), "dòng Chẩn đoán của bảng lỗi nêu trạng thái nút Gửi")

    def test_bam_khong_di_ma_enter_di_thi_khong_loi(self):
        trang = _Trang(o_nhap=(len(PROMPT),) * 5)
        with mock.patch.object(mw.chat_web, "_press_enter", lambda c, s: setattr(trang, "da_gui", True)):
            trang.chay(lambda cdp: mw._gui_tin(cdp, "sid", PROMPT))
        self.assertTrue(trang.da_gui)
        self.assertEqual(len(trang.bam), mw.GUI_THU)

    def test_khong_doc_duoc_o_nhap_thi_coi_nhu_da_gui(self):
        trang = _Trang()
        goc = trang.eval
        trang.eval = lambda c, s, expr, timeout=20: None if expr == mw._js(mw._O_NHAP_CON) else goc(c, s, expr, timeout)
        trang.chay(lambda cdp: mw._gui_tin(cdp, "sid", PROMPT))
        self.assertEqual(len(trang.bam), 1)


class KhungSoanTest(unittest.TestCase):
    """Lỗi AI web #74 đến #81 (24/11/2026). #74 đến #80: bấm Gửi chỉ 0,5 giây sau khi gõ thì meta.ai lưu tin mà KHÔNG BAO GIỜ trả lời (đo thật: lời nhờ 339 và 4599
    ký tự hỏng ở 0,8 giây, được ở 5 giây). #81: "Không bấm được nút Gửi" lúc máy bận, trang vừa tải có ô nhập trước khi có nút Gửi."""

    CHAN_DOAN = "đường dẫn /prompt/abc1, trang complete, ô nhập soạn:0, nút composer-send-button|Gửi(tắt)"

    def chay_gui(self, trang, prompt=PROMPT):
        go = self.go = []

        def ham(cdp):
            cdp.call.side_effect = lambda ten, *a, **k: go.append(trang.t) if ten == "Input.insertText" else None
            return mw._gui_tin(cdp, "sid", prompt)
        goc = trang.eval
        trang.eval = lambda c, s, expr, timeout=20: self.CHAN_DOAN if expr == mw._js(mw._CHAN_DOAN_SOAN) else goc(c, s, expr, timeout)
        trang.chay(ham)
        return go

    def test_cho_du_lau_sau_khi_go_roi_moi_bam_gui(self):
        trang = _Trang()
        go = self.chay_gui(trang)
        self.assertEqual(len(go), 1)
        self.assertGreaterEqual(trang.bam[0][0] - go[0], mw._cho_sau_go(PROMPT), "lỗi #74 đến #80: bấm Gửi ngay sau khi gõ thì Meta không trả lời")
        self.assertTrue(trang.da_gui)

    def test_thoi_gian_cho_tang_theo_do_dai_va_co_tran(self):
        self.assertEqual(mw._cho_sau_go("x" * 339), mw.GUI_CHO_SAU_GO)
        self.assertAlmostEqual(mw._cho_sau_go("x" * 4599), mw.GUI_CHO_SAU_GO + 2.599)
        self.assertGreaterEqual(mw._cho_sau_go("x" * 4599), 5.0, "đã đo: 4599 ký tự hỏng khi chờ 2,5 giây, được khi chờ 5 giây")
        self.assertEqual(mw._cho_sau_go("x" * 100000), mw.GUI_CHO_SAU_GO_TOI_DA)

    def test_chua_co_nut_gui_thi_cho_khung_soan_dung_xong_roi_moi_go(self):
        trang = _Trang(nut=("dung", "dung", "dung", "tat", "bat"))
        go = self.chay_gui(trang)
        self.assertEqual(len(go), 1)
        self.assertGreaterEqual(go[0], 1.5, "chỉ gõ sau khi nút Gửi đã xuất hiện")
        self.assertEqual([st for _, st in trang.bam], ["bat"])

    def test_khong_bao_gio_co_nut_gui_thi_bao_loi_kem_chan_doan_va_khong_go(self):
        trang = _Trang(nut=("dung",))
        with self.assertRaises(mw.MetaWebError) as cm:
            self.chay_gui(trang)
        self.assertIn("Không thấy nút Gửi", str(cm.exception))
        self.assertEqual(getattr(cm.exception, "chan_doan", ""), self.CHAN_DOAN, "chẩn đoán vào dòng riêng của bảng lỗi, không vào thông báo")
        self.assertEqual((self.go, trang.bam), ([], []), "không gõ, không bấm gì")
        self.assertEqual(loi_ai_web.phan_loai(cm.exception), "giao_dien")

    def test_nut_gui_bien_mat_sau_khi_go_thi_bao_khong_bam_duoc_kem_chan_doan(self):
        trang = _Trang(nut=("tat", "dung"))
        with self.assertRaises(mw.MetaWebError) as cm:
            self.chay_gui(trang)
        self.assertEqual(str(cm.exception), "Không bấm được nút Gửi của Meta AI.", "giữ nguyên câu báo để lỗi #81 cũ gộp cùng dòng")
        self.assertEqual(cm.exception.chan_doan, self.CHAN_DOAN)
        self.assertGreaterEqual(trang.t, mw.GUI_CHO_BAT, "chờ nút Gửi xuất hiện trở lại trước khi kết luận")

    def test_script_focus_khung_soan_dang_hien_khong_phai_textarea_an(self):
        js = mw._js(mw._FOCUS_O_NHAP)
        self.assertIn("isContentEditable", js)
        self.assertIn(json.dumps(mw.INPUT_SELECTOR), js)
        self.assertIn("composer-send-button", mw._SEND_STATE)
        self.assertIn("composer-send-button", mw._SEND_CLICK)


class HoiChuTest(unittest.TestCase):
    def test_tra_loi_binh_thuong(self):
        xong = TRUOC + "\n" + PROMPT + DU + "Hỏi Meta AI... Tức thì"
        trang = _Trang(chu=[xong])
        out = trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertIn("1 | Xin chào", out)
        self.assertNotIn("Translate every item", out)
        self.assertEqual(trang.tai_lai, [], "không đứng yên thì không tải lại")

    def test_viet_do_roi_dung_thi_tai_lai_doan_chat_mot_lan_va_doc_cau_tra_loi(self):
        do = TRUOC + "\n" + PROMPT + "\nHôm nay\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[do], nut_sau_gui="dung", sau_tai_lai=TRUOC + "\n" + PROMPT + DU + "Hỏi Meta AI... Tức thì")
        out = trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertEqual(trang.tai_lai, ["https://www.meta.ai/prompt/abc123def456"])
        self.assertIn("2 | Tạm biệt", out)

    def test_tai_lai_van_dung_thi_bao_khong_phan_hoi_khong_phai_sai_dinh_dang(self):
        # Trang chỉ có tin vừa gửi + chữ giao diện, còn nút Dừng: chưa có chữ nào của câu trả lời (trước 26/11/2026 câu báo là "viết dở", nhưng Meta chưa viết gì)
        do = TRUOC + "\n" + PROMPT + "\nHôm nay\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[do], nut_sau_gui="dung", sau_tai_lai=do)
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        loi = str(cm.exception)
        self.assertIn("không phản hồi", loi)
        self.assertIn("chưa có chữ nào", loi)
        self.assertIn("kể cả sau khi tải lại", loi)
        self.assertNotIn("Translate every item", loi, "đoạn trích là câu trả lời, không phải lời nhờ")
        self.assertEqual(loi_ai_web.phan_loai(cm.exception), "tra_loi")
        self.assertEqual(len(trang.tai_lai), 1, "chỉ tải lại MỘT lần")

    def test_tai_lai_ma_trang_chi_con_lo_truoc_thi_khong_nhan_nham(self):
        """Lời nhờ chưa tới máy chủ: trang tải lại chỉ có lô trước với câu trả lời đủ số dòng. Không được trả câu trả lời đó cho lô này."""
        do = TRUOC + "\n" + PROMPT + "\nHôm nay\nHỏi Meta AI... Tức thì"
        cu_du = TRUOC.replace("Chào buổi sáng", "Xin chào").replace("Chúc ngủ ngon", "Tạm biệt")
        trang = _Trang(chu=[do], nut_sau_gui="dung", sau_tai_lai=cu_du)
        with self.assertRaises(mw.MetaWebError):
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))

    def test_meta_tra_loi_xong_ma_khong_co_dong_nao_thi_bao_som(self):
        """Đo thật: Meta "suy nghĩ" rồi kết luận "chưa thấy nội dung đầu vào", nút Gửi hiện lại. Báo sau QUIET_FALLBACK giây, không chờ đủ 60 giây."""
        xong = TRUOC + "\n" + PROMPT + "\nXác định yêu cầu dịch\nTôi chưa thấy nội dung đầu vào.\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[xong])
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertIn("chưa thấy nội dung đầu vào", str(cm.exception))
        self.assertLess(trang.t, mw.CHU_SAI_DINH_DANG, "Meta đã xong thì không chờ đủ ngưỡng 60 giây")
        self.assertEqual(trang.tai_lai, [])

    def test_viet_do_that_roi_dung_van_bao_viet_do(self):
        do = TRUOC + "\n" + PROMPT + "\n1 | Xin chào\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[do], nut_sau_gui="dung", sau_tai_lai=do)
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertIn("viết dở", str(cm.exception))
        self.assertIn("1 | Xin chào", str(cm.exception))

    def test_chi_co_chu_giao_dien_sau_tin_vua_gui_la_khong_phan_hoi(self):
        """Lỗi AI web #94 (25/11/2026): phần mới chỉ là "Hôm nay Hỏi Meta AI... Tức thì" (nhóm ngày ở thanh bên + ô nhập trống), nút Gửi đã hiện lại.
        Trước đây báo "sai định dạng (nhận được 30 ký tự...)"."""
        chi_giao_dien = TRUOC + "\n" + PROMPT + "\nHôm nay\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[chi_giao_dien])
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        loi = str(cm.exception)
        self.assertIn("không phản hồi: trang chỉ có tin vừa gửi", loi)
        self.assertNotIn("sai định dạng", loi)
        self.assertEqual(loi_ai_web.phan_loai(cm.exception), "tra_loi")

    def test_meta_tu_bao_loi_thi_noi_dung_la_loi_phia_meta_va_bang_loi_khong_ghi(self):
        bao_loi = TRUOC + "\n" + PROMPT + "\nHôm nay\nĐã xảy ra lỗi. Vui lòng thử lại.\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[bao_loi])
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        loi = str(cm.exception)
        self.assertIn("báo lỗi thay cho câu trả lời: “Đã xảy ra lỗi. Vui lòng thử lại.”", loi)
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception), "lỗi phía máy chủ Meta, sửa code không giúp được")

    def test_bo_chu_giao_dien_hai_dau(self):
        self.assertEqual(mw._bo_giao_dien("Hôm nay Hỏi Meta AI... Tức thì"), "")
        self.assertEqual(mw._bo_giao_dien("Hôm nay Đã xảy ra lỗi. Vui lòng thử lại."), "Đã xảy ra lỗi. Vui lòng thử lại.")
        self.assertEqual(mw._bo_giao_dien("Hôm nay trời đẹp Hỏi Meta AI… Tức thì"), "trời đẹp")
        self.assertTrue(mw._meta_bao_loi("Something went wrong. Please try again."))
        self.assertFalse(mw._meta_bao_loi("Mình không thể sửa ảnh này, vui lòng thử lại với ảnh khác."), "lời từ chối vẫn là trả lời bằng chữ")
        self.assertFalse(mw._meta_bao_loi("Đã xảy ra lỗi " + "x" * mw.LOI_META_DAI_TOI_DA), "câu dài là câu trả lời thật có chữ lỗi, không phải Meta báo lỗi")

    def test_viet_xong_ma_sai_dinh_dang_van_bao_sai_dinh_dang(self):
        sai = TRUOC + "\n" + PROMPT + "\nXin chào, tạm biệt.\nHỏi Meta AI... Tức thì"
        trang = _Trang(chu=[sai])
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertIn("sai định dạng", str(cm.exception))
        self.assertIn("Xin chào, tạm biệt", str(cm.exception))
        self.assertEqual(trang.tai_lai, [], "nút Gửi đã hiện lại (Meta viết xong): tải lại không giúp gì")


CHAT_CU = "/prompt/00000000-1111-2222-3333-444444444444"
CHAT_MOI = "/prompt/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
# Chữ của trang trong lỗi AI web #118 (06/12/2026): chỉ thanh bên + trang chủ, không có tin vừa gửi
TRANG_CHU = "Đoạn chat mới Ctrl+Shift+O Tìm kiếm Ctrl+K File phương tiện\nLịch sử\nEdit the attached image\nKhám phá Hỏi bất kỳ điều gì Hành động Tạo hình ảnh"


class _TrangChu(_Trang):
    """Gửi ở trang chủ (chưa có đoạn chat dịch) mà Meta KHÔNG tự chuyển sang đoạn chat mới. `co_chat_moi`: thanh bên có hiện đoạn chat mới của lượt này không.
    Điều hướng tới đoạn chat mới thì trang hiện tin vừa gửi + câu trả lời đủ."""

    def __init__(self, co_chat_moi=True):
        super().__init__(chu=["Đoạn chat mới\n" + TRANG_CHU])
        self.cur, self.co_chat_moi, self.href, self.di = TRANG_CHU, co_chat_moi, "https://www.meta.ai/", []
        self.cau_hinh = {}

    def eval(self, c, s, expr, timeout=20):
        if expr == "location.href":
            return self.href
        if expr == mw._DOAN_CHAT_JS:
            return json.dumps(([CHAT_MOI] if self.da_gui and self.co_chat_moi else []) + [CHAT_CU])
        return super().eval(c, s, expr, timeout)

    def goi(self, method, params=None, **k):
        if method == "Page.navigate":
            self.di.append((self.t, params["url"]))
            if params["url"] == "https://www.meta.ai" + CHAT_MOI:
                self.href, self.cur, self.chu = params["url"], PROMPT + DU + "Hỏi Meta AI... Tức thì", []
        return {}


class TrangKhongSangDoanChatMoiTest(unittest.TestCase):
    """Lỗi AI web #118: chữ "trả lời" bị báo sai định dạng thật ra là trang chủ + thanh bên, vì trang không ở đoạn chat chứa tin vừa gửi."""

    def test_mo_doan_chat_moi_o_thanh_ben_va_doc_cau_tra_loi(self):
        trang = _TrangChu()
        out = trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertIn("2 | Tạm biệt", out)
        self.assertNotIn("Translate every item", out)
        mo = [x for x in trang.di if x[1].endswith(CHAT_MOI)]
        self.assertEqual(len(mo), 1, "mở đoạn chat mới đúng MỘT lần")
        self.assertGreaterEqual(mo[0][0], mw.MO_CHAT_SAU, "cho Meta tự chuyển trang trước")
        self.assertLess(mo[0][0], mw.QUIET_FALLBACK, "không chờ tới lúc báo lỗi mới mở")
        self.assertIn({"cuoc_dich": "https://www.meta.ai" + CHAT_MOI}, trang.da_ghi, "nhớ đoạn chat dịch để lần sau gửi thẳng vào đó")

    def test_khong_co_doan_chat_moi_thi_bao_khong_hien_tin_vua_gui(self):
        trang = _TrangChu(co_chat_moi=False)
        with self.assertRaises(mw.MetaWebError) as cm:
            trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        loi = str(cm.exception)
        self.assertIn("không hiện tin vừa gửi", loi)
        self.assertIn("không thấy đoạn chat mới ở thanh bên", loi)
        self.assertNotIn("sai định dạng", loi)
        self.assertNotIn("Khám phá", loi, "không trích chữ của trang chủ như thể là câu trả lời")
        self.assertEqual(loi_ai_web.phan_loai(cm.exception), "tra_loi")
        self.assertIn("thanh bên: 1 trước khi gửi", cm.exception.chan_doan)
        self.assertGreaterEqual(trang.t, mw.CHU_SAI_DINH_DANG, "chờ thanh bên hiện đoạn chat mới tới ngưỡng sai định dạng rồi mới bỏ")

    def test_da_o_doan_chat_thi_khong_mo_gi_them(self):
        trang = _Trang(chu=[TRUOC + "\n" + PROMPT + DU + "Hỏi Meta AI... Tức thì"])
        trang.di = []
        trang.goi = lambda method, params=None, **k: trang.di.append(params.get("url")) if method == "Page.navigate" else None
        trang.chay(lambda cdp: mw.hoi_chu(PROMPT, _Done()))
        self.assertEqual(trang.di, ["https://www.meta.ai/prompt/abc123def456"], "chỉ có lần trả trang về chỗ cũ ở cuối")


if __name__ == "__main__":
    unittest.main()
