"""Bước LÀM MỚI THUMBNAIL dùng chung (ai/services/lam_moi_thumbnail.py): lời nhờ Gemini, chọn ảnh bìa gốc theo hướng, đo độ khác ảnh gốc."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from backend.ai.services import anh_bia_viet, gemini_web, lam_moi_thumbnail as lm, meta_web


def _ve(duong_dan: Path, kich_thuoc: tuple, mau=(200, 80, 40), vach=False) -> Path:
    anh = Image.new("RGB", kich_thuoc, mau)
    if vach:                                                    # ảnh có hoa văn để "khác" ảnh phẳng cùng cỡ
        d = ImageDraw.Draw(anh)
        for x in range(0, kich_thuoc[0], 20):
            d.rectangle([x, 0, x + 9, kich_thuoc[1]], fill=(10, 10, 10))
    anh.save(duong_dan, "JPEG", quality=92)
    return duong_dan


class LoiNhoTest(unittest.TestCase):
    """MỘT prompt chuẩn cho mọi thumbnail (người dùng chốt 04/11/2026): ảnh khác ảnh gốc VÀ chữ trên ảnh cũng được viết lại khác."""

    def test_mot_prompt_duy_nhat_khong_con_che_do(self):
        import inspect
        # Mặc định vẫn MỘT prompt chuẩn: chỉ có tiêu đề mới và `kieu`. `kieu` (11/11/2026, người dùng chọn "cách C") là NGOẠI LỆ TƯỜNG MINH duy nhất: "ghep" dành cho ảnh ghép nhân vật cắt từ video,
        # nơi lời nhờ chuẩn (bắt AI đổi nhân vật, trang phục) sẽ phá đúng thứ cần giữ. Không còn chế độ xoá chữ/Việt hoá.
        # `khung` (06/12/2026) không phải chế độ: chỉ cho biết HƯỚNG khung để chọn số dòng chữ và lề an toàn.
        self.assertEqual(list(inspect.signature(lm.soan_prompt).parameters), ["tieu_de", "kieu", "khung"])
        self.assertEqual(inspect.signature(lm.soan_prompt).parameters["kieu"].default, None)
        self.assertEqual(inspect.signature(lm.soan_prompt).parameters["khung"].default, None)
        self.assertEqual(lm.soan_prompt("Tên"), lm.soan_prompt("Tên", None))                       # không truyền `kieu` = prompt chuẩn như cũ
        self.assertFalse(hasattr(lm, "CHE_DO_XOA_CHU") or hasattr(lm, "CHE_DO_VIET_HOA"))
        self.assertEqual(lm.soan_prompt(), lm.soan_prompt())
        self.assertEqual(lm.soan_prompt(None), lm.soan_prompt(""))

    def test_anh_phai_khac_anh_goc_nhung_cung_chu_de(self):
        p = lm.soan_prompt()
        self.assertIn("Edit the attached image", p)                          # phải là CHỈNH SỬA ảnh đính kèm (như các lời nhờ cũ), không phải tạo thumbnail mới
        self.assertIn("clearly different from the original", p)              # mục đích: không phải bản sao của ảnh gốc
        self.assertIn("is WRONG", p)                                          # lần chạy thật: khung/góc/màu y nguyên là SAI (ảnh chỉ khác 2% khi chữ được coi là việc quan trọng nhất)
        self.assertIn("Do NOT replace the picture with an unrelated scene or another story", p)  # vẫn là cùng chủ đề, cùng câu chuyện
        self.assertIn("exact aspect ratio", p)                                # giữ khổ ảnh để bộ đăng không phải cắt lại
        self.assertIn("REMOVE every logo, watermark, channel name", p)
        self.assertTrue(p.endswith("Reply with only the edited image."))

    def test_chu_tren_anh_duoc_viet_lai_bang_tieng_viet_khac_cau_chu_goc(self):
        p = lm.soan_prompt()
        self.assertIn("rewrite every piece of text and caption", p)
        self.assertIn("VIETNAMESE", p)
        self.assertIn("do NOT copy the original wording", p)                  # chữ cũng phải khác bản gốc
        self.assertIn("already Vietnamese is rephrased", p)
        self.assertIn("never just delete text", p)                            # Gemini từng xoá trắng biển chữ thay vì viết lại
        self.assertIn("If the picture has no text at all, add no text", p)    # ảnh không chữ thì không thêm chữ (không còn máy in tên)

    def test_hai_viec_ngang_nhau_va_chu_dung_truoc_lam_moi_anh(self):
        p = lm.soan_prompt()
        self.assertIn("TWO jobs of EQUAL importance", p)                      # đặt chữ là "quan trọng nhất" thì Meta chỉ sửa chữ, ảnh gần như y nguyên
        self.assertNotIn("MOST IMPORTANT", p)
        self.assertLess(p.index("JOB 1, THE TEXT"), p.index("JOB 2, THE PICTURE"))
        self.assertLess(p.index("never just delete text"), p.index("Redesign THIS picture"))   # chữ đứng TRƯỚC (lời nhờ làm mới đứng trước thì Gemini xoá trắng biển chữ)

    def test_quy_tac_doi_te_sang_dong_luon_co(self):
        p = lm.soan_prompt()
        self.assertIn("NEVER write 'tệ'", p)                                  # biển giá 3元 thành 11k: cùng quy tắc tiền tệ với lời thoại, tên và mô tả

    def test_duoc_phep_doi_nhan_vat_trang_phuc_boi_canh_nhung_giu_chu_de(self):
        """Người dùng chốt 04/11/2026: "đổi nhân vật, trang phục, bối cảnh nên làm vậy cho khác ảnh gốc"."""
        p = lm.soan_prompt()
        self.assertIn("the design of the characters (their look, hairstyle, outfit and accessories)", p)
        self.assertIn("their pose and facial expression", p)
        self.assertIn("the background and the location details", p)
        self.assertIn("at least three of", p)
        self.assertIn("same topic, genre, general setting and spirit", p)       # đổi hình thức, KHÔNG đổi chủ đề/câu chuyện
        self.assertIn("cinematic", p)
        self.assertNotIn("keep the same main subject, characters", p)           # câu cũ cấm đổi nhân vật đã bỏ


class TieuDeMoiTest(unittest.TestCase):
    """Có tiêu đề tiếng Việt MỚI thì chữ duy nhất trên ảnh là tiêu đề đó (chữ lớn, đậm, viền đen, 3D, đổ bóng, tự chia dòng)."""
    TIEU_DE = "Trọng Sinh Về Năm 1990, Ta Một Quyền Vả Mặt Cả Làng"

    def test_tieu_de_duoc_dua_vao_nguyen_van(self):
        p = lm.soan_prompt(self.TIEU_DE)
        self.assertIn(f'"{self.TIEU_DE}"', p)                                   # nguyên văn, đủ dấu
        self.assertIn("character by character", p)
        self.assertIn("NOTHING else", p)

    def test_bo_het_chu_cu_va_khong_them_chu_khac(self):
        p = lm.soan_prompt(self.TIEU_DE)
        self.assertIn("Delete ALL the original text", p)
        self.assertIn("never reuse any wording of them", p)
        self.assertIn("Do not add any other text, logo or watermark", p)
        self.assertNotIn("rewrite every piece of text", p)                      # không còn lời "viết lại chữ cũ"
        self.assertNotIn("NEVER write 'tệ'", p)                                 # chữ cũ đã bỏ nên quy tắc đổi tệ vô nghĩa

    def test_kieu_chu_hoc_tu_thumbnail_dep(self):
        """14/11/2026: người dùng gửi thumbnail đẹp của page khác ("Thợ Sửa Xe Cứu Nữ Tổng Tài..."): 2 dòng chữ to nghiêng, viền đen dày, vàng nhấn trắng trên dải đỏ, ở ĐÁY khung."""
        p = lm.soan_prompt(self.TIEU_DE)
        for can in ("exactly 2 balanced lines", "BOTTOM of the frame", "the bottom 30% of the image height", "slightly italic", "thick black outline", "bright yellow",
                    "slanted red banner", "phone screen", "safe margin", "duration badge"):
            self.assertIn(can, p)
        for bo in ("3D extruded", "HUGE, bold lettering", "2 to 4 well-balanced lines", "harmonious composition"):
            self.assertNotIn(bo, p)                                              # kiểu cũ làm AI vẽ chữ 4 dòng, 3D, đè lên nền rối

    def test_so_dong_chu_theo_do_dai_tieu_de(self):
        self.assertEqual(lm.so_dong_chu("Thợ Sửa Xe Cứu Nữ Tổng Tài Khỏi Âm Mưu Cắt Phanh"), (2, "30%"))      # tiêu đề của ảnh mẫu (48 ký tự): 2 dòng
        dai = "Từ Kẻ Trắng Tay Thành Ông Trùm Điện Thoại Nhờ Tài Sửa Đồ Điện Ở Đông Hoản"                     # tiêu đề của ảnh bị chê (72 ký tự): 3 dòng cho chữ vẫn to
        self.assertGreater(len(dai), lm.DONG_THU_BA_TREN)
        self.assertEqual(lm.so_dong_chu(dai), (3, "38%"))
        nhieu_tu = "Ab " * 30                                                                                  # nhiều từ (tiêu đề một từ thì một dòng)
        self.assertEqual(lm.so_dong_chu(nhieu_tu[:lm.DONG_THU_BA_TREN]), (2, "30%"))
        self.assertEqual(lm.so_dong_chu(nhieu_tu[:lm.DONG_THU_BA_TREN + 1]), (3, "38%"))
        self.assertEqual(lm.so_dong_chu("Chuyện"), (1, "30%"))
        self.assertIn("exactly 3 balanced lines", lm.soan_prompt(dai))
        self.assertIn("the bottom 38% of the image height", lm.soan_prompt(dai))
        self.assertIn("exactly 2 balanced lines", lm.soan_prompt("Thợ Sửa Xe Cứu Nữ Tổng Tài"))

    def test_bo_cuc_mot_canh_toi_da_hai_nhan_vat(self):
        """Ảnh bị chê: ba mặt khác tuổi xếp ngang như ảnh stock. Ảnh mẫu đẹp: MỘT khoảnh khắc, hai nhân vật cận cảnh nhìn nhau, có vật của truyện, ánh sáng điện ảnh."""
        p = lm.soan_prompt(self.TIEU_DE)
        for can in ("ONE dramatic moment in ONE single place", "never a collage and never a line-up of portraits", "ONE or TWO main subjects only", "tight close-ups that fill the frame",
                    "Never add a third face", "ONE clear story prop", "LIGHT AND COLOR", "thin rim light", "bokeh", "photo-real stays photo-real", "never plastic"):
            self.assertIn(can, p)
        self.assertLess(p.index("Redesign THIS picture"), p.index("COMPOSITION"))             # vẫn là làm mới ảnh gốc, bố cục là phần bổ sung

    def test_chua_day_khung_cho_chu_chi_khi_co_tieu_de(self):
        co_tieu_de, khong = lm.soan_prompt(self.TIEU_DE), lm.soan_prompt()
        self.assertIn("keep every face in the upper 70% of the frame", co_tieu_de)           # chữ do ta đặt ở đáy khung nên đáy phải trống mặt
        self.assertNotIn("SAFE AREAS", khong)                                                # không tiêu đề: chữ cũ được viết lại gần chỗ cũ, không ép vùng trống
        self.assertIn("ONE dramatic moment in ONE single place", khong)                      # nhưng bố cục một cảnh vẫn áp dụng

    def test_van_la_mot_prompt_hai_viec_chu_truoc_anh(self):
        p = lm.soan_prompt(self.TIEU_DE)
        self.assertIn("TWO jobs of EQUAL importance", p)
        self.assertLess(p.index("JOB 1, THE TEXT"), p.index("JOB 2, THE PICTURE"))
        self.assertIn("REMOVE every logo, watermark, channel name", p)
        self.assertTrue(p.endswith("Reply with only the edited image."))

    def test_dau_nhay_kep_khong_vo_chuoi_va_tieu_de_qua_dai_bi_cat(self):
        self.assertEqual(lm.chuan_hoa_tieu_de('  Ta "vô địch"\n  thiên hạ '), "Ta 'vô địch' thiên hạ")
        dai = lm.chuan_hoa_tieu_de("từ " * 100)
        self.assertLessEqual(len(dai), lm.TIEU_DE_TOI_DA)
        self.assertFalse(dai.endswith(" "))
        self.assertEqual(lm.chuan_hoa_tieu_de(None), "")
        self.assertEqual(lm.soan_prompt("   "), lm.soan_prompt())                 # tiêu đề toàn khoảng trắng = không có tiêu đề

    def test_so_dong_va_le_an_toan_theo_huong_khung(self):
        """06/12/2026: khung vuông / dọc hẹp hơn nên nhiều dòng hơn; khung dọc bị ứng dụng cắt về 3:4 và che đáy nên chữ nằm trong lề trên/dưới 13%."""
        tieu_de = "Thợ Sửa Xe Cứu Nữ Tổng Tài Khỏi Âm Mưu Cắt Phanh"                                            # 48 ký tự
        self.assertEqual(lm.so_dong_chu(tieu_de, "ngang"), (2, "30%"))
        self.assertEqual(lm.so_dong_chu(tieu_de, "vuong"), (3, "36%"))
        self.assertEqual(lm.so_dong_chu(tieu_de, "doc"), (3, "24%"))
        self.assertEqual(lm.so_dong_chu(tieu_de + " Giữa Đêm Mưa Ở Thành Phố", "doc"), (4, "28%"))
        doc = lm.soan_prompt(tieu_de, khung=(1080, 1920))
        self.assertIn("exactly 3 balanced lines", doc)
        self.assertIn("13% from the top and bottom", doc)
        self.assertIn("crop vertical covers to 3:4", doc)
        self.assertNotIn("duration badge there", doc)                                    # Shorts / TikTok không có nhãn thời lượng ở góc đó
        self.assertIn("keep every face in the upper 63% of the frame", doc)               # 100 - 24% chữ - 13% lề đáy
        self.assertEqual(lm.soan_prompt(tieu_de, khung=(1280, 720)), lm.soan_prompt(tieu_de))     # khung ngang = như không biết khung
        self.assertEqual(lm.soan_prompt(None, khung=(1080, 1920)), lm.soan_prompt(None))          # không tiêu đề: khung không đổi lời nhờ

    def test_bo_hau_to_chuyen_muc_khoi_chu_tren_anh(self):
        """06/12/2026: ảnh in cả "| TRIẾT LÝ CUỘC SỐNG" (chuyên mục của tên đăng)."""
        self.assertEqual(lm.bo_hau_to("Sống Chậm Lại Để Thấy Mình Đủ | TRIẾT LÝ CUỘC SỐNG"), "Sống Chậm Lại Để Thấy Mình Đủ")
        self.assertEqual(lm.bo_hau_to("REVIEW ｜ Cô Gái Mù Cứu Cả Ngôi Làng"), "Cô Gái Mù Cứu Cả Ngôi Làng")
        self.assertEqual(lm.bo_hau_to("Không có hậu tố"), "Không có hậu tố")
        self.assertEqual(lm.bo_hau_to("Đấu La Tái Xuất | Phim Hay Mỗi Ngày Cùng Bạn"), "Đấu La Tái Xuất")     # tên đứng trước dù chuyên mục dài hơn
        p = lm.soan_prompt("Sống Chậm Lại Để Thấy Mình Đủ | TRIẾT LÝ CUỘC SỐNG")
        self.assertIn('"Sống Chậm Lại Để Thấy Mình Đủ"', p)
        self.assertNotIn("TRIẾT LÝ", p)
        p = lm.soan_prompt("Phần 2 - Đấu La Tái Xuất | Phim Hay Mỗi Ngày")
        self.assertIn('"Đấu La Tái Xuất"', p)
        self.assertIn('reads exactly "PHẦN 2"', p)
        self.assertNotIn("Phim Hay", p)

    def test_mon_an_san_pham_la_nhan_vat_chinh(self):
        """06/12/2026: vlog ẩm thực một người dẫn ra ảnh chỉ còn mặt người, mất món ăn."""
        for p in (lm.soan_prompt(), lm.soan_prompt(self.TIEU_DE)):
            self.assertIn("that dish or product is the hero", p)
        self.assertIn("show that dish or product big", lm.soan_prompt(self.TIEU_DE, "ghep"))

    def test_loi_nho_khong_phinh_lai(self):
        """06/12/2026: lời nhờ cũ dài 4.000 đến 5.100 ký tự (quy tắc đổi tệ của bản dịch đã ~1.400), Meta AI từng treo không trả lời. Giữ gọn."""
        for p in (lm.soan_prompt(), lm.soan_prompt(self.TIEU_DE), lm.soan_prompt("Phần 2 - Đấu La Tái Xuất Giữa Chốn Giang Hồ"),
                  lm.soan_prompt(self.TIEU_DE, "ghep"), lm.soan_prompt(self.TIEU_DE, khung=(1080, 1920))):
            self.assertLess(len(p), 4300)
        p = lm.soan_prompt()
        self.assertIn("'11k'", p)                                                         # quy tắc đổi tệ bản ngắn cho ảnh
        self.assertNotIn("Examples:", p)                                                  # không nhét nguyên quy tắc của bản dịch

    @mock.patch.object(lm.gemini_web, "enabled", return_value=True)
    def test_lam_moi_dua_khung_vao_loi_nho(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            goc = _ve(Path(tmp) / "goc.jpg", (180, 320))
            dst = Path(tmp) / "ra.jpg"
            with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=lambda s, d, **kw: _ve(d, (180, 320), (10, 90, 200), vach=True)) as gen:
                lm.lam_moi(goc, dst, key="p1", tieu_de=self.TIEU_DE, khung=(180, 320))
        self.assertEqual(gen.call_args.kwargs["prompt"], lm.them_loi_dan_khung(lm.soan_prompt(self.TIEU_DE, khung=(180, 320)), 180, 320))
        self.assertIn("crop vertical covers to 3:4", gen.call_args.kwargs["prompt"])

    @mock.patch.object(lm.gemini_web, "enabled", return_value=True)
    def test_lam_moi_truyen_tieu_de_vao_prompt_gui_gemini(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            goc = _ve(Path(tmp) / "goc.jpg", (320, 180))
            dst = Path(tmp) / "ra.jpg"
            with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=lambda s, d, **kw: _ve(d, (320, 180), (10, 90, 200), vach=True)) as gen:
                lm.lam_moi(goc, dst, key="p1", tieu_de=self.TIEU_DE)
        self.assertEqual(gen.call_args.kwargs["prompt"], lm.soan_prompt(self.TIEU_DE))


class TieuDeCoSoPhanTest(unittest.TestCase):
    """Video thuộc series: tiêu đề "Phần N - <tên series>" (kiểu cũ "<tên series> - Phần N" cũng vậy) thì dòng tiêu đề chỉ còn tên chung và số phần thành NHÃN riêng "PHẦN N" ở góc trên trái, cùng kiểu ở mọi phần."""

    def test_so_phan_tach_khoi_tieu_de_thanh_nhan_rieng(self):
        p = lm.soan_prompt("Phần 2 - Đấu La Tái Xuất")
        self.assertIn('"Đấu La Tái Xuất"', p)                                    # dòng tiêu đề không còn "Phần 2"
        self.assertNotIn("Phần 2 - Đấu La Tái Xuất", p)
        self.assertIn('reads exactly "PHẦN 2"', p)                               # nhãn in hoa, đủ dấu
        self.assertIn("TOP-LEFT corner", p)
        self.assertIn("exactly TWO pieces of text and NOTHING else", p)
        self.assertIn("do not merge the badge into the title lines", p)
        self.assertIn("small, flat, rectangular label (straight, not rotated, not a ribbon)", p)     # ảnh bị chê có dải đỏ nghiêng ở góc trông rẻ tiền
        self.assertIn("never covering a face", p)
        self.assertIn("exactly 2 balanced lines", p)                                                  # số dòng tính trên tên chung, không tính "Phần N"

    def test_cac_phan_cua_cung_series_chi_khac_nhau_o_so_phan(self):
        p1, p2 = lm.soan_prompt("Phần 1 - Đấu La Tái Xuất"), lm.soan_prompt("Phần 2 - Đấu La Tái Xuất")
        self.assertEqual(p2, lm.soan_prompt("Đấu La Tái Xuất - Phần 2"), "tên kiểu cũ (số phần ở cuối) ra cùng lời nhờ")
        self.assertEqual(p1.replace("PHẦN 1", "PHẦN N").replace("number 1 exactly", "number N exactly"),
                         p2.replace("PHẦN 2", "PHẦN N").replace("number 2 exactly", "number N exactly"))      # cùng kiểu, cùng vị trí: thumbnail của cả bộ nhìn ra là một bộ

    def test_nhieu_dang_so_phan_deu_nhan_ra(self):
        for tieu_de, so in [("Truyện hay Part 3", 3), ("Truyện hay - Tập 12", 12), ("Truyện hay (4)", 4)]:
            with self.subTest(tieu_de):
                self.assertIn(f'"PHẦN {so}"', lm.soan_prompt(tieu_de))

    def test_khong_co_so_phan_thi_giu_nguyen_cach_cu(self):
        for tieu_de in ["Trọng Sinh Về Năm 1990, Ta Vả Mặt Cả Làng", "Chuyện năm 2024", "Step 2 của tôi"]:
            with self.subTest(tieu_de):
                p = lm.soan_prompt(tieu_de)
                self.assertNotIn("PART BADGE", p)
                self.assertIn(f'"{tieu_de}"', p)

    def test_tieu_de_chi_gom_so_phan_thi_giu_cach_cu_khong_nhan_doi(self):
        p = lm.soan_prompt("Tập 5")                                              # bỏ số phần thì hết chữ: không tạo nhãn thừa
        self.assertNotIn("PART BADGE", p)
        self.assertIn('"Tập 5"', p)

    def test_bo_het_chu_cu_va_khong_them_chu_khac_o_che_do_phan(self):
        p = lm.soan_prompt("Đấu La Tái Xuất - Phần 2")
        self.assertIn("Delete ALL the original text", p)
        self.assertIn("Do not add any other text, logo or watermark", p)
        self.assertLess(p.index("JOB 1, THE TEXT"), p.index("JOB 2, THE PICTURE"))
        self.assertTrue(p.endswith("Reply with only the edited image."))

    @mock.patch.object(lm.gemini_web, "enabled", return_value=True)
    def test_lam_moi_dung_prompt_che_do_phan_khi_tieu_de_co_so_phan(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            goc = _ve(Path(tmp) / "goc.jpg", (320, 180))
            dst = Path(tmp) / "ra.jpg"
            with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=lambda s, d, **kw: _ve(d, (320, 180), (10, 90, 200), vach=True)) as gen:
                lm.lam_moi(goc, dst, key="p1", tieu_de="Đấu La Tái Xuất - Phần 3")
        self.assertIn('reads exactly "PHẦN 3"', gen.call_args.kwargs["prompt"])


class LayAnhBiaGocTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ngang = _ve(self.root / "ngang.jpg", (320, 180))
        self.doc = _ve(self.root / "doc.jpg", (180, 320))
        self.vuong = _ve(self.root / "vuong.jpg", (200, 200))

    def _lay(self, duong_dan, rong=None, cao=None):
        with mock.patch.object(lm.kho, "_thumb_path", return_value=duong_dan):
            return lm.lay_anh_bia_goc({"id": "s1"}, rong, cao)

    def test_khong_co_video_goc(self):
        self.assertEqual(lm.lay_anh_bia_goc(None)[0], None)

    def test_video_goc_chua_co_anh_bia(self):
        duong, ly_do = self._lay(None)
        self.assertIsNone(duong)
        self.assertIn("chưa có ảnh bìa", ly_do)

    def test_cung_huong_thi_dung(self):
        self.assertEqual(self._lay(self.ngang, 1920, 1080), (self.ngang, ""))
        self.assertEqual(self._lay(self.doc, 1080, 1920), (self.doc, ""))

    def test_khac_huong_thi_khong_dung_va_noi_ly_do(self):
        duong, ly_do = self._lay(self.ngang, 1080, 1920)                  # ảnh ngang của video dọc (Shorts): thường có hai dải đen
        self.assertIsNone(duong)
        self.assertIn("ảnh bìa gốc ngang nhưng video dọc", ly_do)
        self.assertIsNone(self._lay(self.doc, 1920, 1080)[0])

    def test_lech_kho_qua_nhieu_thi_khong_dung_ke_ca_anh_vuong(self):
        # Khổ ảnh bìa theo khung video (15/11/2026): trước đây ảnh vuông "khớp mọi hướng" nên ảnh 16:9 làm nền cho video vuông và ngược lại
        duong, ly_do = self._lay(self.vuong, 1920, 1080)
        self.assertIsNone(duong)
        self.assertIn("ảnh bìa gốc 1:1 nhưng khung video 16:9", ly_do)
        self.assertIsNone(self._lay(self.vuong, 1080, 1920)[0])
        self.assertIsNone(self._lay(self.ngang, 1080, 1080)[0])

    def test_cung_huong_lech_it_thi_van_dung_de_cat_ve_khung(self):
        self.assertEqual(self._lay(self.ngang, 1440, 1080), (self.ngang, ""))    # 16:9 cho khung 4:3 (quy trình cắt bớt hai bên): đặt trọn vào khung 4:3 cho AI dựng lại
        self.assertEqual(self._lay(self.vuong, 1080, 1350), (self.vuong, ""))    # 1:1 cho khung 4:5

    def test_khong_biet_kich_thuoc_video_thi_cu_dung(self):
        self.assertEqual(self._lay(self.ngang), (self.ngang, ""))

    def test_anh_hong_thi_van_dung_de_gemini_tu_bao(self):
        hong = self.root / "hong.jpg"
        hong.write_bytes(b"khong phai anh")
        self.assertEqual(self._lay(hong, 1920, 1080), (hong, ""))


class EpKhoTest(unittest.TestCase):
    """Khổ ảnh bìa mới = khổ khung hình của thành phẩm (người dùng chốt 15/11/2026)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def _kho(self, duong_dan: Path) -> tuple:
        with Image.open(duong_dan) as a:
            return a.size

    def test_ten_ti_le_de_doc(self):
        self.assertEqual(lm.ti_le_chu(1920, 1080), "16:9")
        self.assertEqual(lm.ti_le_chu(1080, 1920), "9:16")
        self.assertEqual(lm.ti_le_chu(720, 720), "1:1")
        self.assertEqual(lm.ti_le_chu(1440, 1080), "4:3")
        self.assertEqual(lm.ti_le_chu(1850, 1000), "1,85:1")

    def test_dung_kho_thi_khong_dong_toi(self):
        anh = _ve(self.root / "a.jpg", (1280, 720))
        truoc = anh.read_bytes()
        self.assertIsNone(lm.ep_kho(anh, 1920, 1080))
        self.assertEqual(anh.read_bytes(), truoc)

    def test_lech_it_thi_giu_nguyen_anh_ai_khong_cat(self):
        anh = _ve(self.root / "a.jpg", (1344, 720))                        # Gemini hay trả 1344x768/1376x768: lệch vài phần trăm so với 16:9
        truoc = anh.read_bytes()
        self.assertIsNone(lm.ep_kho(anh, 1920, 1080))                     # hệ thống KHÔNG cắt ảnh của AI (người dùng hỏi lại 15/11/2026)
        self.assertEqual(anh.read_bytes(), truoc)

    def test_lech_nhieu_thi_dat_tron_anh_tren_nen_mo_khong_cat_chu(self):
        anh = self.root / "a.jpg"
        goc = Image.new("RGB", (800, 800), (240, 240, 240))
        ImageDraw.Draw(goc).rectangle([0, 700, 799, 799], fill=(220, 20, 20))   # dải chữ ở ĐÁY ảnh (chỗ AI vẽ tiêu đề): cắt giữa sẽ mất
        goc.save(anh, "JPEG", quality=95)
        self.assertEqual(lm.ep_kho(anh, 1920, 1080), "nen_mo")
        w, h = self._kho(anh)
        self.assertAlmostEqual(w / h, 16 / 9, delta=0.01)
        self.assertEqual(h, 800)                                         # ảnh AI giữ nguyên cỡ, chỉ thêm nền hai bên
        with Image.open(anh) as a:
            r, g, b = a.convert("RGB").getpixel((w // 2, 750))
        self.assertGreater(r, 150)
        self.assertLess(g, 90)                                           # dải đỏ ở đáy vẫn còn nguyên

    def test_anh_doc_cho_khung_doc(self):
        anh = _ve(self.root / "a.jpg", (1024, 1024))
        lm.ep_kho(anh, 1080, 1920)
        w, h = self._kho(anh)
        self.assertAlmostEqual(w / h, 9 / 16, delta=0.01)


class LamMoiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.goc = _ve(self.root / "goc.jpg", (320, 180))
        self.dst = self.root / "moi.jpg"
        mock.patch.object(lm, "META_DU_PHONG", False).start()               # máy thật đã đăng nhập Meta: không để test gọi Meta thật
        mock.patch.object(lm.gemini_web, "enabled", return_value=True).start()   # không phụ thuộc cấu hình Gemini của máy chạy test
        self.addCleanup(mock.patch.stopall)

    def _lam(self, ket_qua: Path | None, **kw):
        def gia(src, dst, prompt=None, key=None):
            if ket_qua is not None:
                dst.write_bytes(ket_qua.read_bytes())
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=gia) as gen:
            out = lm.lam_moi(self.goc, self.dst, key="p1", **kw)
        return out, gen

    def test_goi_gemini_voi_nen_prompt_chung_va_key(self):
        _, gen = self._lam(_ve(self.root / "kq.jpg", (320, 180), vach=True))
        gen.assert_called_once_with(self.goc, self.dst, prompt=lm.soan_prompt(), key="p1")

    def test_ket_qua_khac_anh_goc_thi_bao_do_khac(self):
        out, _ = self._lam(_ve(self.root / "kq.jpg", (320, 180), vach=True))
        self.assertGreater(out["khac"], lm.KHAC_TOI_THIEU)
        self.assertFalse(out["con_giong"])

    def test_ket_qua_gan_nhu_giong_anh_goc_thi_bao_con_giong(self):
        out, _ = self._lam(self.goc)                                        # Gemini trả lại đúng ảnh cũ
        self.assertLess(out["khac"], lm.KHAC_TOI_THIEU)
        self.assertTrue(out["con_giong"])

    def test_do_khac_so_voi_anh_goc_chu_khong_phai_anh_nen(self):
        khung = _ve(self.root / "khung.jpg", (320, 180), vach=True)         # nền là khung hình (không có ảnh bìa gốc dùng được)
        goc_that = self.goc
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=lambda s, d, prompt=None, key=None: d.write_bytes(khung.read_bytes())):
            out = lm.lam_moi(khung, self.dst, anh_goc=goc_that)
        self.assertGreater(out["khac"], lm.KHAC_TOI_THIEU)                  # đo với ảnh gốc: khung có vạch nên khác ảnh phẳng

    def test_khong_do_duoc_thi_khong_bao_con_giong(self):
        with mock.patch.object(lm, "do_khac_anh", return_value=None):
            out, _ = self._lam(self.goc)
        self.assertIsNone(out["khac"])
        self.assertFalse(out["con_giong"])

    def test_gemini_loi_thi_nem_len_cho_nguoi_goi_quyet_dinh(self):
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("treo")):
            with self.assertRaises(gemini_web.GeminiWebError):
                lm.lam_moi(self.goc, self.dst, key="p1")

    def test_nguon_la_gemini_va_khong_goi_meta_khi_gemini_duoc(self):
        with mock.patch.object(lm.meta_web, "generate_cover") as meta:
            out, _ = self._lam(_ve(self.root / "kq.jpg", (320, 180), vach=True))
        meta.assert_not_called()
        self.assertEqual((out["nguon"], out["ly_do_doi"]), ("gemini", None))

    def test_khung_video_4_3_thi_ai_nhan_tron_anh_tren_khung_4_3_va_loi_dan_khung(self):
        da_gui = {}

        def gia(src, dst, prompt=None, key=None):
            with Image.open(src) as a:
                da_gui["kho"] = a.size
                da_gui["giua"] = a.convert("RGB").getpixel((a.width // 2, a.height // 2))
                da_gui["mep"] = a.convert("RGB").getpixel((a.width // 2, 2))
            da_gui["prompt"] = prompt
            Image.new("RGB", da_gui["kho"], (10, 120, 60)).save(dst, "JPEG")
        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=gia):
            out = lm.lam_moi(self.goc, self.dst, key="p1", khung=(1440, 1080))     # ảnh bìa gốc 16:9, quy trình cắt khung còn 4:3
        w, h = da_gui["kho"]
        self.assertAlmostEqual(w / h, 4 / 3, delta=0.02)
        self.assertEqual(w, 320)                                             # ảnh gốc 320 rộng được giữ TRỌN (không cắt hai bên), khung cao thêm phần đệm
        self.assertGreater(da_gui["giua"][0], 150)                           # giữa khung là ảnh gốc (màu cam)
        self.assertLess(sum(da_gui["mep"]), sum(da_gui["giua"]))             # mép trên là nền mờ tối đi
        self.assertIn("exactly 4:3 landscape", da_gui["prompt"])
        self.assertIn("fills the ENTIRE frame", da_gui["prompt"])            # bảo AI dựng tiếp phần đệm
        self.assertTrue(da_gui["prompt"].endswith("Reply with only the edited image."))
        self.assertIsNone(out["khung_chinh"])                                # AI giữ đúng khổ đã gửi
        self.assertTrue(self.goc.exists())

    def test_anh_ai_tra_sai_kho_han_thi_dat_tron_vao_khung_tren_nen_mo(self):
        out, gen = self._lam(_ve(self.root / "kq.jpg", (512, 512), vach=True), khung=(1280, 720))   # AI trả ảnh vuông cho video 16:9
        self.assertEqual(gen.call_args.args[0], self.goc)                    # ảnh gốc đã đúng 16:9: gửi nguyên, không đệm
        prompt = gen.call_args.kwargs["prompt"]
        self.assertIn("exactly 16:9 landscape", prompt)
        self.assertNotIn("padding", prompt)
        self.assertEqual(out["khung_chinh"], "nen_mo")
        with Image.open(self.dst) as a:
            self.assertAlmostEqual(a.width / a.height, 16 / 9, delta=0.01)
            self.assertEqual(a.height, 512)                                  # ảnh AI giữ trọn, chỉ thêm nền hai bên

    def test_loi_dan_khung_doc(self):
        self.assertIn("exactly 9:16 portrait (vertical)", lm.loi_dan_khung(1080, 1920, False))

    def test_khong_truyen_khung_thi_giu_nhu_cu(self):
        out, _ = self._lam(_ve(self.root / "kq.jpg", (512, 512), vach=True))
        self.assertIsNone(out["khung_chinh"])
        with Image.open(self.dst) as a:
            self.assertEqual(a.size, (512, 512))


class ChungVoiVietHoaTest(unittest.TestCase):
    """`anh_bia_viet.viet_hoa_muc` (quy trình lồng tiếng, nút Việt hoá ở Kho) cũng đi qua lời nhờ làm mới dùng chung khi Gemini bật."""

    def setUp(self):
        mock.patch.object(lm, "META_DU_PHONG", False).start()
        self.addCleanup(mock.patch.stopall)

    def test_viet_hoa_bang_gemini_dung_loi_nho_viet_hoa_dung_chung(self):
        with tempfile.TemporaryDirectory() as tmp:
            nguon = _ve(Path(tmp) / "goc.jpg", (320, 180))
            with mock.patch.object(anh_bia_viet, "_duong_dan_anh", return_value=(nguon, Path(tmp) / "goc.vi.jpg")), \
                    mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                    mock.patch.object(anh_bia_viet.gemini_web, "generate_cover") as gen, \
                    mock.patch.object(anh_bia_viet.kho, "set_thumb_vi"), \
                    mock.patch.object(anh_bia_viet.kho, "LIBRARY_DIR", Path(tmp)):
                r = anh_bia_viet.viet_hoa_muc("a")
        gen.assert_called_once_with(nguon, Path(tmp) / "goc.vi.jpg", prompt=lm.soan_prompt(), key="a")
        self.assertEqual(r["engine"], "gemini")
        self.assertIn("khac", r)                                           # cùng đường với Quy trình 3 nên cũng báo độ khác ảnh gốc
        self.assertIn("con_giong", r)

    def test_viet_hoa_do_do_khac_va_bao_con_giong(self):
        with tempfile.TemporaryDirectory() as tmp:
            nguon = _ve(Path(tmp) / "goc.jpg", (320, 180))
            dich = Path(tmp) / "goc.vi.jpg"
            with mock.patch.object(anh_bia_viet, "_duong_dan_anh", return_value=(nguon, dich)), \
                    mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                    mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=lambda s, d, prompt=None, key=None: d.write_bytes(s.read_bytes())), \
                    mock.patch.object(anh_bia_viet.kho, "set_thumb_vi"), \
                    mock.patch.object(anh_bia_viet.kho, "LIBRARY_DIR", Path(tmp)):
                r = anh_bia_viet.viet_hoa_muc("a")                           # Gemini trả lại đúng ảnh cũ
        self.assertTrue(r["con_giong"])
        self.assertLess(r["khac"], lm.KHAC_TOI_THIEU)

    def test_viet_hoa_gemini_loi_van_la_loi_502_khong_doi_sang_ocr(self):
        with tempfile.TemporaryDirectory() as tmp:
            nguon = _ve(Path(tmp) / "goc.jpg", (320, 180))
            with mock.patch.object(anh_bia_viet, "_duong_dan_anh", return_value=(nguon, Path(tmp) / "goc.vi.jpg")), \
                    mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True), \
                    mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("hết lượt")), \
                    mock.patch.object(anh_bia_viet.chu_anh_bia, "viet_hoa") as ocr:
                with self.assertRaises(anh_bia_viet.LoiAnhBiaViet) as cm:
                    anh_bia_viet.viet_hoa_muc("a")
        self.assertEqual(cm.exception.status, 502)
        ocr.assert_not_called()



class DuPhongMetaTest(unittest.TestCase):
    """Gemini hết hạn mức / chưa bật / lỗi thì chuyển sang Meta AI (phụ, người dùng chốt 04/11/2026). Cả hai lỗi thì báo lỗi, KHÔNG có đường làm tại máy."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.goc = _ve(self.root / "goc.jpg", (320, 180))
        self.dst = self.root / "moi.jpg"
        self.moi = _ve(self.root / "kq.jpg", (320, 180), vach=True)
        self.meta = mock.patch.object(lm.meta_web, "generate_cover", side_effect=lambda s, d, p, k=None: Path(d).write_bytes(self.moi.read_bytes())).start()
        mock.patch.object(lm, "META_DU_PHONG", True).start()
        mock.patch.object(lm.meta_web, "da_dang_nhap", return_value=True).start()
        self.addCleanup(mock.patch.stopall)

    def _gemini(self, bat=True, loi=None):
        mock.patch.object(lm.gemini_web, "enabled", return_value=bat).start()
        return mock.patch.object(lm.gemini_web, "generate_cover", side_effect=loi or (lambda s, d, prompt=None, key=None: Path(d).write_bytes(self.moi.read_bytes()))).start()

    def test_gemini_het_han_muc_thi_dung_meta_voi_cung_mot_prompt(self):
        gem = self._gemini(loi=gemini_web.GeminiHetHanMuc("hết hạn mức tạo ảnh"))
        out = lm.lam_moi(self.goc, self.dst, key="p1")
        gem.assert_called_once()
        self.meta.assert_called_once_with(self.goc, self.dst, lm.soan_prompt(), "p1")        # cùng MỘT prompt chuẩn
        self.assertEqual(out["nguon"], "meta")
        self.assertIn("hết hạn mức", out["ly_do_doi"])
        self.assertTrue(self.dst.is_file())

    def test_gemini_loi_thuong_cung_chuyen_sang_meta(self):
        self._gemini(loi=gemini_web.GeminiWebError("không tạo xong ảnh sau 240 giây"))
        self.assertEqual(lm.lam_moi(self.goc, self.dst)["nguon"], "meta")

    def test_gemini_chua_bat_thi_dung_thang_meta_khong_ghi_ly_do(self):
        gem = self._gemini(bat=False)
        out = lm.lam_moi(self.goc, self.dst)
        gem.assert_not_called()
        self.assertEqual((out["nguon"], out["ly_do_doi"]), ("meta", None))

    def test_gemini_duoc_thi_khong_dung_meta(self):
        self._gemini()
        self.assertEqual(lm.lam_moi(self.goc, self.dst)["nguon"], "gemini")
        self.meta.assert_not_called()

    def test_ca_hai_loi_thi_bao_ca_hai_ly_do_va_khong_ghi_anh(self):
        self._gemini(loi=gemini_web.GeminiHetHanMuc("hết hạn mức"))
        self.meta.side_effect = meta_web.MetaWebError("không tạo xong ảnh")
        with self.assertRaises(gemini_web.GeminiWebError) as cm:
            lm.lam_moi(self.goc, self.dst)
        self.assertIn("Gemini: hết hạn mức", str(cm.exception))
        self.assertIn("Meta AI: không tạo xong ảnh", str(cm.exception))
        self.assertFalse(self.dst.exists())

    def test_meta_chua_dang_nhap_thi_gemini_loi_la_loi_cuoi(self):
        self._gemini(loi=gemini_web.GeminiHetHanMuc("hết hạn mức"))
        lm.meta_web.da_dang_nhap.return_value = False
        with self.assertRaises(gemini_web.GeminiHetHanMuc):
            lm.lam_moi(self.goc, self.dst)
        self.meta.assert_not_called()

    def test_khong_ai_nao_dung_duoc_thi_bao_ly_do_ro_rang(self):
        self._gemini(bat=False)
        lm.meta_web.da_dang_nhap.return_value = False
        self.assertFalse(lm.san_sang())
        with self.assertRaises(gemini_web.GeminiWebError) as cm:
            lm.lam_moi(self.goc, self.dst)
        self.assertIn("Gemini chưa bật và Meta AI chưa đăng nhập", str(cm.exception))

    def test_tat_du_phong_bang_bien_moi_truong(self):
        self._gemini(loi=gemini_web.GeminiHetHanMuc("hết hạn mức"))
        with mock.patch.object(lm, "META_DU_PHONG", False):
            self.assertEqual(lm.nguon_kha_dung(), ["gemini"])
            with self.assertRaises(gemini_web.GeminiHetHanMuc):
                lm.lam_moi(self.goc, self.dst)
        self.meta.assert_not_called()

    def test_nguon_kha_dung_theo_thu_tu_gemini_roi_meta(self):
        self._gemini()
        self.assertEqual(lm.nguon_kha_dung(), ["gemini", "meta"])


class DangNghiTest(unittest.TestCase):
    """`dang_nghi`: Gemini đang nghỉ vì hết hạn mức VÀ không có Meta AI dự phòng = mọi lượt làm mới thumbnail lúc này chắc chắn lỗi (việc tự bù ảnh bìa đợi)."""

    def _hoi(self, bat=True, con_nghi=600.0, meta=False):
        with mock.patch.object(gemini_web, "enabled", return_value=bat), mock.patch.object(gemini_web, "con_nghi", return_value=con_nghi), \
                mock.patch.object(lm, "meta_san_sang", return_value=meta):
            return lm.dang_nghi()

    def test_chi_dung_khi_gemini_nghi_va_khong_co_meta(self):
        self.assertTrue(self._hoi())
        self.assertFalse(self._hoi(con_nghi=0.0))           # hết nghỉ: thử lại được
        self.assertFalse(self._hoi(meta=True))              # còn Meta AI dự phòng
        self.assertFalse(self._hoi(bat=False))              # Gemini tắt hẳn không phải "đang nghỉ" (đó là chưa có AI: `san_sang`)


class LoiTamThoiTest(unittest.TestCase):
    """`loi_tam_thoi`: lỗi tạm thời phía AI tạo ảnh (việc tự bù ảnh bìa trả lại lượt), thông báo lấy đúng dạng `lam_moi` / `anh_bia_moi.tao` ném ra."""

    def test_ai_bao_loi_may_chu_dang_ban_dang_dang_nhap_la_tam_thoi(self):
        for loi in ("AI không tạo được ảnh bìa mới: Meta AI: Meta AI báo lỗi thay vì tạo ảnh: “Đã xảy ra lỗi. Vui lòng thử lại.” (lỗi phía máy chủ Meta). "
                    "Đã thử lại 1 lần ở đoạn chat mới.",
                    "AI không tạo được ảnh bìa mới: Meta AI: Meta AI đang bận với lượt khác, hãy thử lại sau.",
                    "Gemini báo lỗi thay vì tạo ảnh: “I seem to be encountering an error.” (lỗi phía máy chủ Gemini).",
                    "Đang mở cửa sổ đăng nhập Gemini, hãy hoàn tất hoặc huỷ trước."):
            self.assertTrue(lm.loi_tam_thoi(loi), loi)

    def test_loi_cua_video_hoac_can_nguoi_xu_ly_khong_phai_tam_thoi(self):
        for loi in ("Không thấy nhân vật nào rõ mặt, nhìn gần chính diện trong các khung hình của video.",
                    "AI không tạo được ảnh bìa mới: Meta AI: Chưa đăng nhập Meta AI hoặc phiên đã hết hạn: hãy bấm Đăng nhập lại.",
                    "AI không tạo được ảnh bìa mới: Meta AI: Không thấy ô chọn file của Meta AI (đã tải lại trang một lần): giao diện trang có thể đã đổi",
                    "", None):
            self.assertFalse(lm.loi_tam_thoi(loi), loi)

    def test_chi_xet_ai_thu_sau_cung(self):
        """Lỗi ghép "Gemini: ... Meta AI: ..." của `lam_moi`: Gemini bận nhưng Meta AI hỏng thật thì không phải tạm thời, và ngược lại."""
        self.assertFalse(lm.loi_tam_thoi("AI không tạo được ảnh bìa mới: Gemini: Gemini đang bận với lượt khác, hãy thử lại sau.. "
                                         "Meta AI: Không thấy ô chọn file của Meta AI: giao diện trang có thể đã đổi"))
        self.assertTrue(lm.loi_tam_thoi("AI không tạo được ảnh bìa mới: Gemini: Không thấy ô chat của Gemini.. "
                                        "Meta AI: Meta AI báo lỗi thay vì tạo ảnh: “Đã xảy ra lỗi.” (lỗi phía máy chủ Meta)."))


if __name__ == "__main__":
    unittest.main()
