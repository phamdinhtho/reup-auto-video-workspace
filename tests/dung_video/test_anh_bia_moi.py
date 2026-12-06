"""Ảnh bìa mới của thành phẩm giữ video gốc (dung_video/services/anh_bia_moi.py): chọn khung KHÁC ảnh bìa gốc rồi in tên lên.
Dùng ffmpeg thật với video mẫu `testsrc2` (bỏ qua nếu máy không có ffmpeg, Pillow hoặc numpy)."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.dung_video.services import anh_bia_moi

CO_THE, LY_DO = anh_bia_moi.san_sang()


def _video_mau(thu_muc: Path, rong: int = 640, cao: int = 360, giay: int = 8) -> Path:
    out = thu_muc / "mau.mp4"
    r = subprocess.run([anh_bia_moi.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                        f"testsrc2=size={rong}x{cao}:rate=10:duration={giay}", "-pix_fmt", "yuv420p", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise unittest.SkipTest("ffmpeg không tạo được video mẫu: " + r.stderr[-120:])
    return out


def _video_hai_nua(thu_muc: Path) -> Path:
    """8 giây: 4 giây đầu một màu đỏ phẳng (ảnh bìa gốc lấy ở đây), 4 giây sau hoạ tiết testsrc2 (khung "khác" nằm ở đây)."""
    out = thu_muc / "hai-nua.mp4"
    loc = ("color=c=red:s=640x360:r=10:d=4,format=yuv420p[a];testsrc2=s=640x360:r=10:d=4,format=yuv420p[b];"
           "[a][b]concat=n=2:v=1:a=0[v]")
    r = subprocess.run([anh_bia_moi.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-filter_complex", loc, "-map", "[v]", str(out)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise unittest.SkipTest("ffmpeg không tạo được video mẫu: " + r.stderr[-120:])
    return out


@unittest.skipUnless(CO_THE, f"Không tạo được ảnh bìa trên máy này: {LY_DO}")
class AnhBiaMoiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _anh_goc(self, video: Path, giay: float = 0.5) -> Path:
        goc = self.dir / "goc.jpg"
        self.assertTrue(anh_bia_moi._lay_khung(video, giay, goc))
        return goc

    def test_new_cover_differs_from_original(self):
        from PIL import Image
        video = _video_hai_nua(self.dir)
        goc = self._anh_goc(video)                                                       # khung đỏ phẳng ở giây 0,5
        dich = self.dir / "moi.vi.jpg"
        info = anh_bia_moi.tao(video, 8.0, "Tên mới của video để đăng", goc, dich)
        self.assertTrue(dich.is_file())
        self.assertLessEqual(dich.stat().st_size, anh_bia_moi.DUNG_LUONG_TOI_DA)
        self.assertGreaterEqual(info["giay"], 4)                                         # bỏ các khung đỏ giống ảnh gốc, lấy từ nửa hoạ tiết
        self.assertGreaterEqual(info["khac"], anh_bia_moi.KHAC_TOI_THIEU)
        with Image.open(dich) as moi, Image.open(goc) as cu:
            self.assertEqual(moi.format, "JPEG")
            self.assertLessEqual(max(moi.size), anh_bia_moi.CANH_TOI_DA)
            self.assertGreater(anh_bia_moi.do_khac(moi.convert("RGB"), cu.convert("RGB")), anh_bia_moi.KHAC_TOI_THIEU)   # khác thật, không chỉ khác nhờ chữ

    def test_falls_back_to_most_different_frame(self):
        video = _video_mau(self.dir)
        goc = self.dir / "goc.jpg"
        goc.write_bytes(b"")                                                             # ảnh gốc rỗng = hỏng: bỏ qua, không so
        info = anh_bia_moi.tao(video, 8.0, "Ảnh gốc rỗng", goc, self.dir / "f.vi.jpg")
        self.assertIsNone(info["khac"])

    def test_title_is_drawn(self):
        from PIL import Image
        video = _video_mau(self.dir)
        khung = self.dir / "k.jpg"
        self.assertTrue(anh_bia_moi._lay_khung(video, 4.0, khung))
        img = Image.open(khung).convert("RGB")
        co_chu = anh_bia_moi.ve_tieu_de(img, "Một tiêu đề khá dài để thử xuống dòng và cắt bớt khi vượt quá ba dòng chữ trên ảnh bìa mới của video")
        khong_chu = anh_bia_moi.ve_tieu_de(img, "")
        self.assertEqual(co_chu.size, khong_chu.size)
        self.assertGreater(anh_bia_moi.do_khac(co_chu, khong_chu), 0.005)                # có vẽ gì đó lên dải dưới
        w, h = co_chu.size
        tren = (co_chu.crop((0, 0, w, h // 4)), khong_chu.crop((0, 0, w, h // 4)))
        self.assertLess(anh_bia_moi.do_khac(*tren), 0.005)                                # phần trên không bị đụng

    def test_vertical_video_keeps_aspect(self):
        from PIL import Image
        video = _video_mau(self.dir, 360, 640, 6)
        dich = self.dir / "doc.vi.jpg"
        anh_bia_moi.tao(video, 6.0, "Video dọc", None, dich)
        with Image.open(dich) as im:
            w, h = im.size
        self.assertLess(w, h)

    def test_without_original_picks_a_frame(self):
        video = _video_mau(self.dir)
        info = anh_bia_moi.tao(video, 8.0, "Không có ảnh gốc để so", None, self.dir / "x.vi.jpg")
        self.assertIsNone(info["khac"])

    def test_unknown_duration_and_missing_video(self):
        video = _video_mau(self.dir)
        anh_bia_moi.tao(video, None, "Không biết thời lượng", None, self.dir / "y.vi.jpg")
        with self.assertRaises(anh_bia_moi.LoiAnhBia):
            anh_bia_moi.tao(self.dir / "khong-co.mp4", 5.0, "x", None, self.dir / "z.vi.jpg")

    def test_ai_cleaned_frame_is_used_and_the_title_is_still_drawn_locally(self):
        from PIL import Image
        video = _video_mau(self.dir)
        nhan = {}

        def ai(khung, dst):                                                                 # AI giả: trả một ảnh xanh phẳng 16:9
            nhan["khung"] = (Path(khung).is_file(), Path(khung).suffix)
            Image.new("RGB", (960, 540), (0, 60, 200)).save(dst, "JPEG")

        dich = self.dir / "ai.vi.jpg"
        info = anh_bia_moi.tao(video, 8.0, "Tên do máy in lên", None, dich, ai=ai)
        self.assertEqual((info["ai"], info["ai_loi"]), (True, None))
        self.assertEqual(nhan["khung"], (True, ".jpg"))                                     # AI nhận khung đã chọn dưới dạng tệp ảnh
        with Image.open(dich) as im:
            ket_qua = im.convert("RGB")
        w, h = ket_qua.size
        xanh = Image.new("RGB", (w, h // 4), (0, 60, 200))
        self.assertLess(anh_bia_moi.do_khac(ket_qua.crop((0, 0, w, h // 4)), xanh), 0.05)    # phần trên là ảnh của AI chứ không phải khung video
        self.assertGreater(anh_bia_moi.do_khac(ket_qua.crop((0, h * 3 // 4, w, h)), Image.new("RGB", (w, h // 4), (0, 60, 200))), 0.05)   # dải dưới có tên

    def test_ai_failure_falls_back_to_the_local_frame_and_still_makes_a_cover(self):
        video = _video_mau(self.dir)

        def ai(khung, dst):
            raise RuntimeError("Gemini đang bận với lượt khác")

        dich = self.dir / "loi.vi.jpg"
        info = anh_bia_moi.tao(video, 8.0, "Tên", None, dich, ai=ai)
        self.assertTrue(dich.is_file())                                                     # ảnh bìa mới luôn có
        self.assertEqual(info["ai"], False)
        self.assertIn("Gemini đang bận", info["ai_loi"])

    def test_required_ai_failure_raises_and_writes_no_cover(self):
        """Người dùng chốt 04/11/2026: mọi thumbnail mới đều do AI tạo, không tự xử lý. Với `ai_bat_buoc` (cách dùng của quy trình và nút ở Kho) AI lỗi thì KHÔNG có ảnh."""
        video = _video_mau(self.dir)

        def ai(khung, dst):
            raise RuntimeError("I can create more images as soon as your limit resets")

        dich = self.dir / "bat-buoc.vi.jpg"
        with self.assertRaises(anh_bia_moi.LoiAnhBia) as cm:
            anh_bia_moi.tao(video, 8.0, "Tên", None, dich, ai=ai, ai_bat_buoc=True)
        self.assertIn("limit resets", str(cm.exception))
        self.assertTrue(str(cm.exception).startswith("AI không tạo được ảnh bìa mới: "))
        self.assertFalse(dich.exists())                                                     # không có ảnh làm tại máy thay thế

    def test_required_ai_passes_its_own_cover_error_through_unchanged(self):
        """`ai` tự ném LoiAnhBia (bước chuẩn bị ảnh của nó hỏng TRƯỚC khi gọi AI, như ghép nhân vật không thấy người rõ mặt): ném lại nguyên văn, không gắn
        "AI không tạo được ảnh bìa mới" (thông báo đó chỉ AI lỗi, người dùng sẽ đi xem AI trong khi lỗi nằm ở video)."""
        video = _video_mau(self.dir)

        def ai(khung, dst):
            raise anh_bia_moi.LoiAnhBia("Không thấy nhân vật nào rõ mặt")

        dich = self.dir / "ghep.vi.jpg"
        with self.assertRaises(anh_bia_moi.LoiAnhBia) as cm:
            anh_bia_moi.tao(video, 8.0, "", None, dich, ai=ai, ai_bat_buoc=True)
        self.assertEqual(str(cm.exception), "Không thấy nhân vật nào rõ mặt")
        self.assertFalse(dich.exists())

    def test_required_ai_success_is_unchanged(self):
        from PIL import Image
        video = _video_mau(self.dir)
        dich = self.dir / "bat-buoc-ok.vi.jpg"
        info = anh_bia_moi.tao(video, 8.0, "Tên", None, dich, ai=lambda khung, dst: Image.new("RGB", (960, 540), (0, 60, 200)).save(dst, "JPEG"), ai_bat_buoc=True)
        self.assertEqual((info["ai"], info["ai_loi"], dich.is_file()), (True, None, True))

    def test_without_ai_nothing_changes(self):
        info = anh_bia_moi.tao(_video_mau(self.dir), 8.0, "Tên", None, self.dir / "x.vi.jpg")
        self.assertEqual((info["ai"], info["ai_loi"]), (False, None))

    def test_unreadable_original_is_ignored(self):
        video = _video_mau(self.dir)
        hong = self.dir / "hong.jpg"
        hong.write_bytes(b"khong phai anh")
        info = anh_bia_moi.tao(video, 8.0, "Ảnh gốc hỏng", hong, self.dir / "w.vi.jpg")
        self.assertIsNone(info["khac"])

    def _dem_ffmpeg(self, **kw):
        """Số lần lấy khung (mỗi lần một tiến trình ffmpeg) của một lượt `tao` với AI giả."""
        from PIL import Image
        video = _video_mau(self.dir)
        with mock.patch.object(anh_bia_moi, "_lay_khung", wraps=anh_bia_moi._lay_khung) as lay:
            anh_bia_moi.tao(video, 8.0, "", None, self.dir / "dem.vi.jpg", ai_bat_buoc=True,
                            ai=lambda khung, dst: Image.new("RGB", (960, 540), (0, 60, 200)).save(dst, "JPEG"), **kw)
        return lay

    def test_one_frame_mode_runs_ffmpeg_once_from_the_middle(self):
        """AI làm mới từ ảnh bìa gốc thì khung chỉ để biết khổ: một lần ffmpeg thay vì 8 (đã đo 06/12/2026: ~1,9 giây so với ~0,3 giây trên 1080p)."""
        self.assertEqual(self._dem_ffmpeg().call_count, len(anh_bia_moi.MOC))
        lay = self._dem_ffmpeg(mot_khung=True)
        self.assertEqual(lay.call_count, 1)
        self.assertAlmostEqual(lay.call_args.args[1], round(8.0 * anh_bia_moi.MOC[len(anh_bia_moi.MOC) // 2], 2))

    def test_one_frame_mode_tries_the_next_moment_when_a_frame_fails(self):
        that = anh_bia_moi._lay_khung
        hong = {"lan": 0}

        def lay_khung(video, giay, out):
            hong["lan"] += 1
            return False if hong["lan"] == 1 else that(video, giay, out)
        with mock.patch.object(anh_bia_moi, "_lay_khung", side_effect=lay_khung):
            anh_bia_moi.tao(_video_mau(self.dir), 8.0, "", None, self.dir / "tiep.vi.jpg", mot_khung=True)
        self.assertEqual(hong["lan"], 2)

    def test_empty_title_needs_no_font(self):
        """Máy không in tên nữa (AI viết chữ): thiếu font không được chặn ảnh bìa AI; chỉ chặn khi thật sự có tên cần in."""
        from PIL import Image
        video = _video_mau(self.dir)
        with mock.patch.object(anh_bia_moi.dot_phu_de, "available", return_value=False):
            info = anh_bia_moi.tao(video, 8.0, "", None, self.dir / "khong-font.vi.jpg", ai_bat_buoc=True,
                                   ai=lambda khung, dst: Image.new("RGB", (960, 540), (0, 60, 200)).save(dst, "JPEG"))
            self.assertTrue(info["ai"])
            with self.assertRaises(anh_bia_moi.LoiAnhBia) as cm:
                anh_bia_moi.tao(video, 8.0, "Có tên", None, self.dir / "can-font.vi.jpg")
        self.assertIn("font", str(cm.exception))


TIEU_DE_VIET = "Phần 6 | Ai Nói Công Tử Ăn Chơi Không Thể Làm Trạng Nguyên? ẦỬƠỂẠ ắằẵặ ịỵ đĐ"


@unittest.skipUnless(CO_THE, f"Không tạo được ảnh bìa trên máy này: {LY_DO}")
class FontTiengVietTest(unittest.TestCase):
    """Lỗi đã gặp khi xem ảnh thật: Arial Black thiếu ơ, ạ, ầ, ử, ể... nên tên tiếng Việt thành ô vuông. Font phải phủ đủ mọi ký tự của tên."""

    def test_the_chosen_font_has_every_character_of_a_vietnamese_title(self):
        duong_dan, _ = anh_bia_moi.chon_font(TIEU_DE_VIET)
        self.assertEqual(anh_bia_moi.glyph_thieu(duong_dan, TIEU_DE_VIET), [])

    def test_arial_black_would_have_been_wrong(self):
        # chứng minh phép đo bắt được lỗi: nếu máy có Arial Black thì nó thiếu ký tự (máy không có thì bỏ qua)
        duong_dan, _ = anh_bia_moi.dot_phu_de.font_path("Arial Black", True)
        if not duong_dan or "black" not in duong_dan.lower() and "ariblk" not in duong_dan.lower():
            self.skipTest("máy không có Arial Black")
        self.assertTrue(anh_bia_moi.glyph_thieu(duong_dan, TIEU_DE_VIET))

    def test_no_missing_glyph_box_in_the_drawn_title(self):
        from PIL import Image
        nen = Image.new("RGB", (1280, 720), (30, 30, 30))
        with_text = anh_bia_moi.ve_tieu_de(nen, TIEU_DE_VIET)
        self.assertEqual(with_text.size, (1280, 720))
        self.assertEqual(anh_bia_moi.glyph_thieu(anh_bia_moi.chon_font(TIEU_DE_VIET)[0], TIEU_DE_VIET), [])

    def test_unavoidable_missing_characters_pick_the_least_bad_font(self):
        chu = "Tiêu đề 漢字"                                           # chữ Hán: không font nào trong danh sách có; vẫn phải trả một font dùng được
        duong_dan, _ = anh_bia_moi.chon_font(chu)
        self.assertTrue(Path(duong_dan).is_file())


class DoKhacTest(unittest.TestCase):
    @unittest.skipUnless(CO_THE, LY_DO)
    def test_identical_is_zero_and_opposite_is_large(self):
        from PIL import Image
        den, trang = Image.new("RGB", (64, 36), (0, 0, 0)), Image.new("RGB", (64, 36), (255, 255, 255))
        self.assertEqual(anh_bia_moi.do_khac(den, den), 0.0)
        self.assertAlmostEqual(anh_bia_moi.do_khac(den, trang), 1.0, places=3)


if __name__ == "__main__":
    unittest.main()
