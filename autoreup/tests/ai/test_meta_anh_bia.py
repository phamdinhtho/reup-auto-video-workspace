"""Meta AI tạo/sửa ảnh bìa (ai/services/meta_web.py: `generate_cover`, `chon_anh_ket_qua`), dùng làm AI phụ khi Gemini hết hạn mức. Trang giả, không mở trình duyệt thật."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image

from backend.ai.services import loi_ai_web, meta_web


def _anh(thu_muc: Path) -> Path:
    p = thu_muc / "goc.jpg"
    Image.new("RGB", (320, 180), (200, 80, 40)).save(p, "JPEG")
    return p


class ChonAnhKetQuaTest(unittest.TestCase):
    def test_uu_tien_anh_gallery(self):
        imgs = [{"alt": "Hình ảnh khác", "w": 3000, "h": 2000, "src": "a"}, {"alt": "gallery/image_1.webp", "w": 2096, "h": 1184, "src": "b"}]
        self.assertEqual(meta_web.chon_anh_ket_qua(imgs)["src"], "b")

    def test_khong_co_gallery_thi_lay_anh_lon_nhat(self):
        imgs = [{"alt": "", "w": 500, "h": 500, "src": "a"}, {"alt": "", "w": 2096, "h": 1184, "src": "b"}]
        self.assertEqual(meta_web.chon_anh_ket_qua(imgs)["src"], "b")

    def test_khong_co_anh(self):
        self.assertIsNone(meta_web.chon_anh_ket_qua([]))

    def test_nhieu_gallery_thi_lay_cai_moi_nhat(self):
        imgs = [{"alt": "gallery/image_1.webp", "w": 1, "h": 1, "src": "cu"}, {"alt": "gallery/image_2.webp", "w": 1, "h": 1, "src": "moi"}]
        self.assertEqual(meta_web.chon_anh_ket_qua(imgs)["src"], "moi")


class ChanDoanTest(unittest.TestCase):
    def test_khong_doc_duoc_trang(self):
        self.assertIn("không đọc được", meta_web._chan_doan({}))

    def test_khong_lo_url_anh(self):
        st = {"path": "/prompt/abc", "stop": True, "imgs": [{"w": 2096, "h": 1184, "alt": "gallery/image_1.webp", "src": "https://scontent.xx.fbcdn.net/v/t39/BI_MAT?oh=token"}],
              "text": "  Đang tạo   ảnh  "}
        gon = meta_web._chan_doan(st)
        self.assertNotIn("fbcdn", gon)
        self.assertNotIn("token", gon)
        self.assertIn("còn", gon)                       # còn nút Dừng
        self.assertIn("2096x1184", gon)
        self.assertIn("KHÔNG khớp RE_CHAT", gon, "đường dẫn /prompt/ sai mẫu thì không bao giờ được tải lại: chẩn đoán phải nói ra")

    def test_duong_dan_dung_mau_va_dien_bien(self):
        gon = meta_web._chan_doan({"path": "/prompt/aaaaaaaa-1111-2222-3333-444444444444", "stop": False}, them="đã tải lại 2 lần")
        self.assertNotIn("KHÔNG khớp", gon)
        self.assertTrue(gon.endswith(", đã tải lại 2 lần"))


class GenerateCoverTest(unittest.TestCase):
    """Trang Meta AI giả: `chat_web._eval` trả theo nội dung kịch bản JS."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src, self.dst = _anh(self.root), self.root / "ra.jpg"
        self.cdp = mock.Mock()
        self.file_goi = []

        def cdp_call(ten, tham_so=None, session=None, timeout=None):
            if ten == "DOM.getDocument":
                return {"root": {"nodeId": 1}}
            if ten == "DOM.querySelector":
                return {"nodeId": 7 if self.co_o_file else 0}
            if ten == "DOM.setFileInputFiles":
                self.file_goi.append(Path(tham_so["files"][0]))
                return {}
            if ten == "Page.navigate":
                self.dieu_huong.append(tham_so["url"])
                if self.khi_dieu_huong:
                    self.khi_dieu_huong(tham_so["url"])
                return {}
            return {}
        self.cdp.call.side_effect = cdp_call
        self.co_o_file = True
        self.dieu_huong, self.khi_dieu_huong = [], None
        self.hrefs_truoc, self.hrefs_sau = [], []        # các liên kết /prompt/... ở thanh bên: trước và sau khi gửi
        self.trang = {"imgs": [], "stop": False, "path": "/prompt/x", "text": ""}      # trạng thái trang mà kịch bản đọc ảnh nhìn thấy
        self.da_gui = []
        self.su_kien = []                                 # thứ tự các việc: ("ngu", giây), "focus", "gui"

        def gia_eval(cdp, sid, js, timeout=20):
            if js == meta_web._SEND_STATE:
                return json.dumps({"disabled": False})
            if js == meta_web._SEND_CLICK:
                self.da_gui.append(True)
                self.su_kien.append("gui")
                return True
            if "subido" in js or "const subido" in js:
                return json.dumps({**self.trang, "hrefs": self.hrefs_sau if self.da_gui else self.hrefs_truoc})
            if js == meta_web._js(meta_web._FOCUS_O_NHAP):
                self.su_kien.append("focus")
            return True                                   # focus...
        mock.patch.object(meta_web, "_page", return_value=(self.cdp, "sid")).start()
        mock.patch.object(meta_web, "_open_chat").start()
        mock.patch.object(meta_web.chat_web, "_eval", side_effect=gia_eval).start()
        mock.patch.object(meta_web.time, "sleep", side_effect=lambda s: self.su_kien.append(("ngu", s))).start()
        mock.patch.object(meta_web, "GEN_SETTLE", 0).start()
        mock.patch.object(meta_web, "GEN_KHONG_ANH_SAU", 0).start()
        mock.patch.object(meta_web, "MO_CHAT_SAU", 0).start()
        self.tai = mock.patch.object(meta_web.gemini_web, "load_resource", return_value=b"x" * 6000).start()
        self.luu = mock.patch.object(meta_web.gemini_web, "_save_jpeg").start()
        self.addCleanup(mock.patch.stopall)

    def _anh_ket_qua(self, src="https://scontent.xx.fbcdn.net/v/t39/anh-moi"):
        return {"w": 2096, "h": 1184, "alt": "gallery/image_20261104.webp", "src": src}

    def test_thanh_cong_tai_anh_ve_va_luu_thanh_jpeg(self):
        self.trang["imgs"] = [self._anh_ket_qua()]
        meta_web.generate_cover(self.src, self.dst, "prompt chuan", key="p1")
        self.assertEqual(self.da_gui, [True])
        self.tai.assert_called_once()
        self.assertEqual(self.tai.call_args.args[2], "https://scontent.xx.fbcdn.net/v/t39/anh-moi")
        self.luu.assert_called_once_with(b"x" * 6000, self.dst)
        self.assertTrue(meta_web._last["ok"])

    def test_go_xong_cho_du_lau_roi_moi_bam_gui(self):
        """Lỗi AI web #74 đến #80 (đo thật 24/11/2026): lời nhờ ảnh bìa 4599 ký tự, bấm Gửi 0,8 hay 2,5 giây sau khi gõ thì Meta lưu tin mà không bao giờ trả lời;
        chờ 5 giây thì tạo ảnh sau ~24 giây. Phải focus đúng khung soạn đang hiện (không phải textarea ẩn) rồi chờ `_cho_sau_go` giây mới bấm Gửi."""
        self.trang["imgs"] = [self._anh_ket_qua()]
        loi_nho = "x" * 4599
        meta_web.generate_cover(self.src, self.dst, loi_nho)
        i_focus, i_gui = self.su_kien.index("focus"), self.su_kien.index("gui")
        self.assertLess(i_focus, i_gui)
        self.assertIn(("ngu", meta_web._cho_sau_go(loi_nho)), self.su_kien[i_focus:i_gui], self.su_kien[i_focus:i_gui])
        self.assertGreaterEqual(meta_web._cho_sau_go(loi_nho), 5.0)
        goi = [str(c.args[2]) for c in meta_web.chat_web._eval.call_args_list]
        self.assertNotIn("document.querySelector('textarea').focus()", goi, "textarea của trang là ô ẩn, focus vào nó không có tác dụng")

    def test_trang_dung_lai_giua_hai_lenh_dom_thi_thu_lai_khong_bo_luot(self):
        """Lỗi AI web #84 (24/11/2026): trang dựng lại giữa lệnh lấy `nodeId` và lệnh đặt file, DevTools báo "Could not find node with given id" và cả lượt bị báo
        "Không điều khiển được trình duyệt". Nay lấy lại `nodeId` rồi đặt file lần nữa."""
        goc = self.cdp.call.side_effect
        lan = {"n": 0}

        def call(ten, tham_so=None, session=None, timeout=None):
            if ten == "DOM.setFileInputFiles" and lan["n"] == 0:
                lan["n"] += 1
                raise RuntimeError("Could not find node with given id")
            return goc(ten, tham_so, session, timeout)
        self.cdp.call.side_effect = call
        self.trang["imgs"] = [self._anh_ket_qua()]
        meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(lan["n"], 1)
        self.assertEqual(len(self.file_goi), 1, "lần thử lại đặt file thành công")
        self.luu.assert_called_once()

    def test_tao_anh_tu_chu_cho_khung_soan_dung_xong_truoc_khi_go(self):
        self.trang["imgs"] = [self._anh_ket_qua()]
        meta_web.generate_cover(None, self.dst, "p")
        goi = [str(c.args[2]) for c in meta_web.chat_web._eval.call_args_list]
        self.assertLess(goi.index(meta_web._SEND_STATE), goi.index(meta_web._js(meta_web._FOCUS_O_NHAP)), "hỏi nút Gửi (khung soạn đã dựng) trước khi gõ")
        self.assertEqual(self.file_goi, [])

    def test_gui_ban_sao_ten_rieng_roi_xoa_thu_muc_tam(self):
        self.trang["imgs"] = [self._anh_ket_qua()]
        meta_web.generate_cover(self.src, self.dst, "p")
        tep = self.file_goi[0]
        self.assertTrue(tep.name.startswith("ar-") and tep.suffix == ".jpg")        # tên riêng: để nhận ra ảnh của người dùng trong trang và bỏ ra khỏi kết quả
        self.assertFalse(tep.parent.exists())                                         # thư mục tạm đã dọn
        self.assertFalse(meta_web._browser_lock.locked())

    def test_kich_ban_doc_anh_nhan_dung_ten_tep_da_gui(self):
        self.trang["imgs"] = [self._anh_ket_qua()]
        meta_web.generate_cover(self.src, self.dst, "p")
        ten = self.file_goi[0].name
        kich_ban = [c.args[2] for c in meta_web.chat_web._eval.call_args_list if "const subido" in str(c.args[2])]
        self.assertTrue(kich_ban and json.dumps(ten) in kich_ban[0])

    def test_chua_xong_khi_con_nut_dung(self):
        self.trang.update(imgs=[self._anh_ket_qua()], stop=True)
        with mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, "p")
        self.luu.assert_not_called()                                                   # còn đang tạo thì chưa lấy ảnh
        self.assertIn("không tạo xong ảnh", str(cm.exception))
        self.assertIn("nút Dừng còn", cm.exception.chan_doan)                         # lỗi hết giờ nêu trạng thái trang để biết vì sao (dòng "Chẩn đoán" của bảng lỗi)

    def test_tra_loi_bang_chu_thay_vi_anh_la_loi_ro_rang(self):
        self.trang["text"] = "Mình không thể tạo ảnh này vì đã hết lượt tạo ảnh hôm nay."
        with self.assertRaises(meta_web.MetaWebError) as cm:
            meta_web.generate_cover(self.src, self.dst, "p")
        self.assertIn("trả lời bằng chữ", str(cm.exception))
        self.assertIn("hết lượt tạo ảnh", str(cm.exception))
        self.luu.assert_not_called()
        self.assertFalse(meta_web._browser_lock.locked())

    def test_khong_thay_o_chon_file_thi_chi_cho_toi_da_roi_bao_loi(self):
        self.co_o_file = False
        with mock.patch.object(meta_web, "O_CHON_FILE_CHO", 0.05):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, "p")
        self.assertIn("ô chọn file", str(cm.exception))
        self.assertEqual(self.file_goi, [])

    def _dem_tai_lai(self, hien_o_file_sau_khi_tai_lai: bool) -> list:
        goc, tai_lai = self.cdp.call.side_effect, []

        def call(ten, tham_so=None, session=None, timeout=None):
            if ten == "Page.reload":
                tai_lai.append(True)
                self.co_o_file = hien_o_file_sau_khi_tai_lai
            return goc(ten, tham_so, session, timeout)
        self.cdp.call.side_effect = call
        return tai_lai

    def test_loi_116_khong_thay_o_chon_file_thi_tai_lai_trang_mot_lan(self):
        """Lỗi AI web #116 (04/12/2026): 20 giây không thấy ô chọn file lúc tạo ảnh bìa, nhưng đo lại thì giao diện không đổi (ô có sau 0,7 giây)."""
        tai_lai = self._dem_tai_lai(True)
        self.co_o_file = False
        self.trang["imgs"] = [self._anh_ket_qua()]
        with mock.patch.object(meta_web, "O_CHON_FILE_CHO", 0.05):
            meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(tai_lai, [True])
        self.assertEqual(len(self.file_goi), 1, "tải lại xong thì đặt được file và đi tiếp")
        self.luu.assert_called_once()

    def test_loi_116_tai_lai_van_khong_thay_thi_loi_co_chan_doan(self):
        tai_lai = self._dem_tai_lai(False)
        self.co_o_file = False
        goc_eval = meta_web.chat_web._eval.side_effect
        meta_web.chat_web._eval.side_effect = lambda c, s, js, timeout=20: ("hiển thị hidden (không focus), ô chọn file 0" if js == meta_web._CHAN_DOAN_O_FILE
                                                                           else goc_eval(c, s, js, timeout))
        with mock.patch.object(meta_web, "O_CHON_FILE_CHO", 0.05):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(tai_lai, [True], "chỉ tải lại một lần")
        self.assertIn("ô chọn file", str(cm.exception))
        cd = getattr(cm.exception, "chan_doan", "")
        self.assertIn("trước khi tải lại: ", cd)
        self.assertIn("sau khi tải lại: ", cd)
        self.assertIn("hiển thị hidden", cd, "dòng Chẩn đoán của bảng lỗi nêu trang lúc đó hiện gì")
        self.assertEqual(self.file_goi, [])

    def test_chua_dang_nhap_la_loi_cua_open_chat_va_nha_khoa(self):
        meta_web._open_chat.side_effect = meta_web.MetaWebError("Chưa đăng nhập Meta AI")
        with self.assertRaises(meta_web.MetaWebError):
            meta_web.generate_cover(self.src, self.dst, "p")
        self.assertFalse(meta_web._browser_lock.locked())

    def test_anh_tai_ve_qua_nho_la_loi(self):
        self.trang["imgs"] = [self._anh_ket_qua()]
        self.tai.return_value = b"x"
        with mock.patch.object(meta_web, "_chup_anh", return_value=None):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, "p")
        self.assertIn("không tải được ảnh về", str(cm.exception))

    CHAT_CU = "/prompt/aaaaaaaa-1111-2222-3333-444444444444"
    CHAT_MOI = "/prompt/bbbbbbbb-1111-2222-3333-444444444444"

    def test_trang_khong_tu_chuyen_thi_mo_doan_chat_moi_nhat(self):
        """Người dùng chụp ảnh 04/11/2026: sau khi gửi Meta AI đứng ở "/" (thanh bên hiện đoạn chat mới) nên ảnh tạo trong đó không bao giờ được thấy."""
        self.hrefs_truoc = [self.CHAT_CU]
        self.hrefs_sau = [self.CHAT_MOI, self.CHAT_CU]                 # đoạn mới nằm đầu danh sách
        self.trang.update(path="/", imgs=[])
        self.khi_dieu_huong = lambda url: self.trang.update(path=self.CHAT_MOI, imgs=[self._anh_ket_qua()])
        meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(self.dieu_huong, ["https://www.meta.ai" + self.CHAT_MOI])
        self.luu.assert_called_once()

    def test_chi_mo_mot_lan_va_chi_khi_trang_chua_chuyen(self):
        self.hrefs_sau = [self.CHAT_MOI]
        self.trang.update(path="/", imgs=[])
        self.khi_dieu_huong = lambda url: self.trang.update(path="/")      # điều hướng xong vẫn ở "/": không được mở lặp
        with mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05):
            with self.assertRaises(meta_web.MetaWebError):
                meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(len(self.dieu_huong), 1)

    def test_khong_mo_doan_chat_da_co_truoc_khi_gui(self):
        self.hrefs_truoc = self.hrefs_sau = [self.CHAT_CU]
        self.trang.update(path="/", imgs=[])
        with mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(self.dieu_huong, [])
        self.assertIn("1 đoạn chat ở thanh bên", cm.exception.chan_doan)   # chẩn đoán nói trang đứng ở "/" và có mấy đoạn chat

    def test_bo_qua_lien_ket_sai_dang(self):
        self.hrefs_sau = ["https://evil.example/prompt/bbbbbbbb-1111-2222-3333-444444444444", "/settings", "/prompt/xx", "/prompt/../../etc"]
        self.trang.update(path="/", imgs=[])
        with mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05):
            with self.assertRaises(meta_web.MetaWebError):
                meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(self.dieu_huong, [])                               # không điều hướng tới URL tuỳ ý

    def test_trang_da_tu_chuyen_thi_khong_can_dieu_huong(self):
        self.hrefs_sau = [self.CHAT_MOI]
        self.trang.update(path=self.CHAT_MOI, imgs=[self._anh_ket_qua()])
        meta_web.generate_cover(self.src, self.dst, "p")
        self.assertEqual(self.dieu_huong, [])

    LOI_NHO = "Edit the attached image.\nFRAME: keep this 9:16 portrait frame. Reply with only the edited image."
    TRANG_CHUA_TRA_LOI = "FRAME: keep this 9:16 portrait frame. Reply with only the edited image.\nHôm nay\nHỏi Meta AI...\nTức thì"

    def test_chi_thay_tin_vua_gui_va_giao_dien_thi_khong_phai_tra_loi_bang_chu(self):
        """Lỗi AI web #72, #73: đuôi lời nhờ + "Hôm nay Hỏi Meta AI... Tức thì" từng bị báo là Meta AI trả lời bằng chữ."""
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_CHUA_TRA_LOI)
        with mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05), mock.patch.object(meta_web, "GEN_TAI_LAI_SAU", 10 ** 6):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertIn("không tạo xong ảnh", str(cm.exception))
        self.assertNotIn("trả lời bằng chữ", str(cm.exception))
        self.assertNotIn("Chẩn đoán", str(cm.exception), "chẩn đoán đi vào thuộc tính, để lỗi trùng gộp một dòng (#121 và #124 từng thành hai dòng)")
        self.assertIn("nút Dừng hết", cm.exception.chan_doan)
        self.assertIn("đã tải lại 0 lần", cm.exception.chan_doan)

    def test_chua_tra_loi_thi_tai_lai_doan_chat_va_lay_duoc_anh(self):
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_CHUA_TRA_LOI)
        self.khi_dieu_huong = lambda url: self.trang.update(imgs=[self._anh_ket_qua()])
        with mock.patch.object(meta_web, "GEN_TAI_LAI_SAU", 0):
            meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertEqual(self.dieu_huong, ["https://www.meta.ai" + self.CHAT_MOI])
        self.luu.assert_called_once()

    def test_sau_khi_tai_lai_khong_lay_nham_anh_goc(self):
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_CHUA_TRA_LOI)
        self.khi_dieu_huong = lambda url: self.trang.update(imgs=[{"w": 1280, "h": 720, "alt": "Ảnh đã tải lên", "src": "anh-goc"}])
        meta_web._open_chat.side_effect = lambda *a, **k: self.trang.update(imgs=[])     # đoạn chat mới (lần thử lại) không có ảnh của đoạn chat cũ
        with mock.patch.object(meta_web, "GEN_TAI_LAI_SAU", 0), mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05):
            with self.assertRaises(meta_web.MetaWebError):
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.luu.assert_not_called()

    def test_tai_lai_co_gioi_han_roi_bao_khong_phan_hoi_va_thu_lai_o_doan_chat_moi(self):
        """Lỗi AI web #121 (04/12/2026): tải lại đủ lần mà đoạn chat vẫn chỉ có tin vừa gửi thì trước đây chờ tiếp tới hết 240 giây rồi báo lỗi thường, không thử
        đoạn chat mới. Nay báo `MetaKhongPhanHoi` ngay, thử lại một lần ở đoạn chat mới; vẫn ghi bảng lỗi AI web và là lỗi tạm thời của ảnh bìa."""
        from backend.ai.services import lam_moi_thumbnail
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_CHUA_TRA_LOI)
        with mock.patch.object(meta_web, "GEN_TAI_LAI_SAU", 0), mock.patch.object(meta_web, "GEN_TAI_LAI_TOI_DA", 2), mock.patch.object(meta_web, "GENERATE_TIMEOUT", 5):
            with self.assertRaises(meta_web.MetaKhongPhanHoi) as cm:
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertEqual(len(self.dieu_huong), 4, "mỗi lượt tải lại tối đa GEN_TAI_LAI_TOI_DA lần, hai lượt")
        self.assertEqual(meta_web._open_chat.call_count, 1 + meta_web.GEN_THU_LAI_LOI_META)
        loi = str(cm.exception)
        self.assertIn("không phản hồi lời nhờ tạo ảnh", loi)
        self.assertIn("kể cả sau 2 lần tải lại", loi)
        self.assertIn("Đã thử lại 1 lần ở đoạn chat mới", loi)
        self.assertNotIn("Chẩn đoán", loi, "chẩn đoán đi vào thuộc tính, để lỗi trùng gộp một dòng")
        self.assertIn("nút Dừng hết", cm.exception.chan_doan)
        self.assertIsNotNone(loi_ai_web.phan_loai(cm.exception), "khác lỗi Meta tự báo: VẪN ghi bảng lỗi AI web")
        self.assertTrue(lam_moi_thumbnail.loi_tam_thoi("Meta AI: " + loi))
        self.luu.assert_not_called()
        self.assertFalse(meta_web._browser_lock.locked())

    def test_loi_121_lan_thu_lai_o_doan_chat_moi_ra_anh(self):
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_CHUA_TRA_LOI)
        mo = []

        def mo_chat(cdp, sid, url=None, force_new=False):
            mo.append(force_new)
            if len(mo) == 2:
                self.trang.update(text="", imgs=[self._anh_ket_qua()])
        meta_web._open_chat.side_effect = mo_chat
        with mock.patch.object(meta_web, "GEN_TAI_LAI_SAU", 0), mock.patch.object(meta_web, "GENERATE_TIMEOUT", 5):
            meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertEqual(mo, [True, True])
        self.assertEqual(len(self.dieu_huong), meta_web.GEN_TAI_LAI_TOI_DA)
        self.luu.assert_called_once()
        self.assertTrue(meta_web._last["ok"])

    def test_loi_124_qua_han_tu_luc_gui_thi_bao_khong_phan_hoi_du_chua_tai_lai_lan_nao(self):
        """Lỗi AI web #124 (08/12/2026): có bản sửa #121 mà vẫn chờ đủ 240 giây, vì báo "không phản hồi" chỉ xảy ra sau khi ĐẾM đủ số lần tải lại.
        Nay quá `GEN_KHONG_PHAN_HOI_SAU` kể từ lúc gửi là báo, dù chưa tải lại lần nào; chẩn đoán kể số lần tải lại."""
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_CHUA_TRA_LOI)
        with mock.patch.object(meta_web, "GEN_TAI_LAI_SAU", 10 ** 6), mock.patch.object(meta_web, "GEN_KHONG_PHAN_HOI_SAU", 0), \
                mock.patch.object(meta_web, "GENERATE_TIMEOUT", 5):
            with self.assertRaises(meta_web.MetaKhongPhanHoi) as cm:
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertEqual(self.dieu_huong, [], "chưa tới giờ tải lại")
        self.assertEqual(meta_web._open_chat.call_count, 1 + meta_web.GEN_THU_LAI_LOI_META, "vẫn thử lại một lần ở đoạn chat mới")
        self.assertIn("kể cả sau 0 lần tải lại", str(cm.exception))
        self.assertIn("đã tải lại 0 lần", cm.exception.chan_doan)
        self.assertIn("thấy nút Dừng 0 giây", cm.exception.chan_doan)
        self.luu.assert_not_called()
        self.assertFalse(meta_web._browser_lock.locked())

    def test_loi_124_chu_giao_dien_doi_mai_van_bao_khong_phan_hoi_khi_qua_han(self):
        """Chữ trang đổi liên tục mà không có câu trả lời (chữ giao diện nhảy): trước đây không bao giờ "đứng yên" nên không tải lại, không báo, chờ đủ 240 giây."""
        dem = [0]
        goc = meta_web.chat_web._eval.side_effect

        def doc_va_doi_chu(cdp, sid, js, timeout=20):
            if "const subido" in js:
                dem[0] += 1
                self.trang["text"] = self.TRANG_CHUA_TRA_LOI.replace("Hỏi Meta AI...", "Hỏi Meta AI…" if dem[0] % 2 else "Hỏi Meta AI...")
            return goc(cdp, sid, js, timeout)
        meta_web.chat_web._eval.side_effect = doc_va_doi_chu
        self.trang.update(path=self.CHAT_MOI)
        with mock.patch.object(meta_web, "GEN_SETTLE", 10 ** 6), mock.patch.object(meta_web, "GEN_KHONG_PHAN_HOI_SAU", 0), \
                mock.patch.object(meta_web, "GENERATE_TIMEOUT", 5):
            with self.assertRaises(meta_web.MetaKhongPhanHoi) as cm:
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertNotIn("trả lời bằng chữ", str(cm.exception))
        self.luu.assert_not_called()

    def test_loi_124_meta_dang_viet_chu_thi_cho_dung_yen_chu_khong_bao_khong_phan_hoi(self):
        """Quá hạn mà Meta còn đang viết câu trả lời bằng chữ (chữ sau tin vừa gửi còn đổi): không báo "không phản hồi", chờ đứng yên như cũ."""
        self.trang.update(path=self.CHAT_MOI, text=self.LOI_NHO.split("\n")[-1] + "\nMình đang")
        with mock.patch.object(meta_web, "GEN_SETTLE", 10 ** 6), mock.patch.object(meta_web, "GEN_KHONG_PHAN_HOI_SAU", 0), \
                mock.patch.object(meta_web, "GENERATE_TIMEOUT", 0.05):
            with self.assertRaises(meta_web.MetaWebError) as cm:
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertNotIsInstance(cm.exception, meta_web.MetaKhongPhanHoi)
        self.assertIn("không tạo xong ảnh", str(cm.exception))

    def test_tra_loi_that_sau_tin_vua_gui_van_bao_loi_va_trich_dung_cau_tra_loi(self):
        self.trang.update(path=self.CHAT_MOI, text="FRAME: keep this 9:16 portrait frame. Reply with only the edited image.\nMình không thể sửa ảnh này.\nHôm nay\nHỏi Meta AI...\nTức thì")
        with self.assertRaises(meta_web.MetaWebError) as cm:
            meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertIn("trả lời bằng chữ: “Mình không thể sửa ảnh này.”", str(cm.exception))
        self.assertEqual(self.dieu_huong, [])

    # Lỗi AI web #98 (gặp 3 lần 24 đến 25/11/2026, chữ trích “Hôm nay Đã xảy ra lỗi. Vui lòng thử lại.”): Meta tự báo lỗi thay vì tạo ảnh
    TRANG_META_BAO_LOI = ("FRAME: keep this 9:16 portrait frame. Reply with only the edited image.\nHôm nay\nĐã xảy ra lỗi. Vui lòng thử lại.\n"
                          "Hỏi Meta AI...\nTức thì")

    def test_meta_tu_bao_loi_thi_thu_lai_mot_lan_o_doan_chat_moi(self):
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_META_BAO_LOI)
        mo = []

        def mo_chat(cdp, sid, url=None, force_new=False):
            mo.append(force_new)
            if len(mo) == 2:                                        # lần thử lại: đoạn chat mới ra ảnh
                self.trang.update(text="", imgs=[self._anh_ket_qua()])
        meta_web._open_chat.side_effect = mo_chat
        meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        self.assertEqual(mo, [True, True], "mỗi lần thử là một đoạn chat MỚI")
        self.assertEqual(len(self.da_gui), 2)
        self.luu.assert_called_once()
        self.assertTrue(meta_web._last["ok"])
        self.assertFalse(meta_web._browser_lock.locked())

    def test_meta_bao_loi_ca_lan_thu_lai_thi_bao_loi_phia_meta_va_bang_loi_khong_ghi(self):
        self.trang.update(path=self.CHAT_MOI, text=self.TRANG_META_BAO_LOI)
        with mock.patch.object(loi_ai_web, "ghi_loi") as ghi:
            with self.assertRaises(meta_web.MetaLoiPhiaMeta) as cm:
                meta_web.generate_cover(self.src, self.dst, self.LOI_NHO)
        loi = str(cm.exception)
        self.assertIn("báo lỗi thay vì tạo ảnh: “Đã xảy ra lỗi. Vui lòng thử lại.”", loi, "không còn chữ giao diện “Hôm nay” ở đầu đoạn trích")
        self.assertIn("Đã thử lại 1 lần ở đoạn chat mới", loi)
        self.assertNotIn("trả lời bằng chữ", loi)
        self.assertEqual(meta_web._open_chat.call_count, 1 + meta_web.GEN_THU_LAI_LOI_META)
        self.assertIsNone(loi_ai_web.phan_loai(cm.exception))
        ghi.assert_called_once()                                    # `theo_doi` vẫn gọi ghi_loi; chính ghi_loi bỏ qua nhờ phan_loai = None
        self.luu.assert_not_called()
        self.assertFalse(meta_web._last["ok"])
        self.assertFalse(meta_web._browser_lock.locked())

    def test_dang_dang_nhap_thi_khong_mo_trinh_duyet(self):
        with mock.patch.dict(meta_web._login, {"state": "waiting"}):
            with self.assertRaises(meta_web.MetaWebError):
                meta_web.generate_cover(self.src, self.dst, "p")
        meta_web._open_chat.assert_not_called()


class DaDangNhapTest(unittest.TestCase):
    def test_doc_tu_cau_hinh_khong_mo_trinh_duyet(self):
        with mock.patch.object(meta_web, "_read_config", return_value={"logged_in_at": "2026-10-16T15:57:19"}):
            self.assertTrue(meta_web.da_dang_nhap())
        with mock.patch.object(meta_web, "_read_config", return_value={}):
            self.assertFalse(meta_web.da_dang_nhap())


if __name__ == "__main__":
    unittest.main()
