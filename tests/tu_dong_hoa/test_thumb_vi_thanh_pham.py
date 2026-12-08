"""Ảnh bìa tiếng Việt (`thumb_vi`) đi từ video nguồn sang thành phẩm rồi tới bộ đăng (tu_dong_hoa/services/quy_trinh.py: `_make_thumb_vi`,
`_process_original`, `_save_product`). Quy trình không đăng: bộ đăng của tầng Studio lấy ảnh này khi đăng (tests/tang/test_lich_tang.py).

Chạy trên Kho tạm với ffmpeg thật; AI tạo ảnh là Gemini GIẢ (Meta AI tắt, Claude kiểm chưa bật), không đụng dữ liệu thật. Từ 09/12/2026 ảnh bìa tiếng Việt
luôn do AI làm (đường thay chữ Trung tại máy bằng OCR đã gỡ)."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.tu_dong_hoa.models.dang_bai import DangTrinhDuyet
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.ai.services import anh_bia_viet, gemini_web, kiem_anh_bia
from backend.dung_video.services import anh_bia_moi, quy_trinh_chuan
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh

FFMPEG = shutil.which("ffmpeg")
DICH = ["0123456789ab"]


def _opts(**kw):
    base = {"mode": "original", "langs": ["vi"], "save_product": True, "thumb_vi": True}
    base.update(kw)
    return WorkflowOptions(**base)


def _nen(w=1280, h=720):
    from PIL import Image
    anh = Image.new("RGB", (w, h))
    px = anh.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (30 + x * 90 // w, 70 + y * 110 // h, 140 - y * 60 // h)
    return anh


def _bia(duong_dan: Path) -> None:
    _nen().save(duong_dan, quality=92)


def _ve_gia(src, dst, prompt=None, key=None):
    """Gemini GIẢ: "làm mới" ảnh bằng cách lật ngược ảnh nguồn."""
    from PIL import Image
    with Image.open(src) as a:
        a.convert("RGB").transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(dst, "JPEG", quality=90)


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class KhoTamTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "kho"
        self.root.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None),
                  mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=True),
                  mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=_ve_gia),
                  # Meta AI phải tắt: máy đã đăng nhập Meta AI thì lỗi Gemini giả rơi sang Meta AI THẬT (mất cả phút mỗi ảnh, tốn lượt tạo ảnh; đã gặp 11/11/2026)
                  mock.patch.object(anh_bia_viet.lam_moi_thumbnail, "meta_san_sang", return_value=False),
                  mock.patch.object(kiem_anh_bia, "dang_bat", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def _nguon(self, bia=_bia, thumb_vi: bool = False) -> dict:
        thu_muc = self.root / "YouTube" / "Kenh"
        thu_muc.mkdir(parents=True, exist_ok=True)
        video = thu_muc / "goc.mp4"
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=2",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", "-pix_fmt", "yuv420p", str(video)], check=True)
        bia(thu_muc / "goc.jpg")
        item = {"id": "s1", "key": "youtube:s1", "url": "https://www.youtube.com/watch?v=s1s1s1s1s1s", "title": "Gốc", "channel": "Kênh", "platform": "YouTube",
                "rel": "YouTube/Kenh/goc.mp4", "ext": "mp4", "thumb_rel": "YouTube/Kenh/goc.jpg", "size": video.stat().st_size, "duration": 2.0,
                "added_at": "2026-10-29T10:00:00"}
        if thumb_vi:
            item["thumb_vi_rel"] = "YouTube/Kenh/goc.vi.jpg"
        lib._save_index([item])
        return item

    def _thanh_pham(self) -> dict:
        return lib.add_product(self.root / "YouTube" / "Kenh" / "goc.mp4", "Thành phẩm", "Quy trình thử", "s1", 2.0, None)

    def _co_anh(self, ma: str) -> Path | None:
        muc = lib.get_item(ma)
        return lib._thumb_vi_path(muc) if muc else None


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class ChayThuTrongQuyTrinhTest(KhoTamTest):
    """Chạy thật `_process_original` và `_save_product`, AI tạo ảnh giả."""

    def _chay_original(self, **kw):
        st = {}
        quy_trinh._process_original(self._nguon(), _opts(**kw), "Quy trình thử", st, {"cancel": False})
        return st

    def test_original_mode_gives_the_product_its_own_copy(self):
        st = self._chay_original()
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["thumb_vi"], "ok")
        goc, moi = self._co_anh("s1"), self._co_anh(st["product_id"])
        self.assertIsNotNone(goc)
        self.assertIsNotNone(moi, "thành phẩm phải có ảnh bìa tiếng Việt: bộ đăng chỉ đọc ảnh của thành phẩm")
        self.assertNotEqual(goc, moi)                                                       # hai file riêng: xoá thành phẩm không mất ảnh của nguồn

    def test_dub_mode_does_the_same(self):
        self._nguon()
        video = self.root / "YouTube" / "Kenh" / "goc.mp4"
        job, st = {"id": "j1", "files": {"video": [str(video)]}, "meta": {}}, {}
        quy_trinh._save_product(job, lib.get_item("s1"), "Quy trình thử", st, _opts(mode="dub"))
        self.assertIsNotNone(self._co_anh(st["product_id"]))

    def test_deleting_the_product_keeps_the_source_cover(self):
        st = self._chay_original()
        goc = self._co_anh("s1")
        lib.delete_item(st["product_id"])
        self.assertTrue(goc.is_file())

    def test_khong_co_ai_la_loi_khong_lam_tai_may(self):
        """Không còn đường thay chữ Trung tại máy: không có AI tạo ảnh thì công đoạn ảnh bìa lỗi (cổng Studio chặn), không có ảnh nào."""
        self._nguon()
        st = {"product_id": self._thanh_pham()["id"]}
        with mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=False):
            quy_trinh._make_thumb_vi("s1", _opts(), st)
        self.assertEqual(st["thumb_vi"], "error")
        self.assertIn("Gemini chưa bật", st["note"])
        self.assertEqual(lib.get_item("s1")["stages"]["cover"]["status"], "failed")
        self.assertIsNone(self._co_anh(st["product_id"]))

    def test_ai_error_is_still_an_error(self):
        self._nguon()
        st = {"product_id": self._thanh_pham()["id"]}
        with mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("Gemini hết lượt tạo ảnh")):
            quy_trinh._make_thumb_vi("s1", _opts(), st)
        self.assertEqual(st["thumb_vi"], "error")
        self.assertEqual(lib.get_item("s1")["stages"]["cover"]["status"], "failed")
        self.assertIsNone(self._co_anh(st["product_id"]))

    def test_claude_van_chua_dat_thi_khong_co_anh_va_cong_doan_loi(self):
        """Claude kiểm (09/12/2026): ảnh chưa đạt cả sau khi AI vẽ lại thì quy trình không dùng ảnh đó."""
        self._nguon()
        st = {"product_id": self._thanh_pham()["id"]}
        chua_dat = {"trang_thai": "chua_dat", "loi": ["Còn chữ Trung"], "sua": "Remove the Chinese text.", "ly_do": "", "giay": 5.0}
        with mock.patch.object(kiem_anh_bia, "dang_bat", return_value=True),                 mock.patch.object(kiem_anh_bia, "kiem", return_value=chua_dat),                 mock.patch.object(anh_bia_viet.gemini_web, "generate_cover", side_effect=_ve_gia) as ve:
            quy_trinh._make_thumb_vi("s1", _opts(), st)
        self.assertEqual(ve.call_count, 2, "vẽ lại đúng một lần theo lời dặn của Claude")
        self.assertIn("Remove the Chinese text.", ve.call_args_list[1].kwargs["prompt"])
        self.assertEqual(st["thumb_vi"], "error")
        self.assertIn("Còn chữ Trung", st["note"])
        cong_doan = lib.get_item("s1")["stages"]["cover"]
        self.assertEqual(cong_doan["status"], "failed")
        self.assertIsNone(self._co_anh("s1"), "ảnh chưa đạt không được gắn vào video gốc")
        self.assertIsNone(self._co_anh(st["product_id"]))


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class AnhBiaDenTayBoDangTest(KhoTamTest):
    """Không cần OCR: ảnh bìa tiếng Việt của nguồn đã có sẵn."""

    def _co_san(self, kich_thuoc=(1280, 720)) -> None:
        """Ảnh `goc.vi.jpg` có sẵn ở video nguồn (đã tạo ở lần chạy trước hoặc bằng nút ở Kho)."""
        self._nguon(thumb_vi=True)
        from PIL import Image
        Image.effect_noise(kich_thuoc, 80).convert("RGB").save(self.root / "YouTube" / "Kenh" / "goc.vi.jpg", quality=95)

    def test_oversize_cover_is_recompressed_for_the_product(self):
        self._co_san((3000, 2000))
        goc = self.root / "YouTube" / "Kenh" / "goc.vi.jpg"
        self.assertGreater(goc.stat().st_size, anh_bia_moi.DUNG_LUONG_TOI_DA)               # đề bài: ảnh nguồn quá lớn cho YouTube
        st = {"product_id": self._thanh_pham()["id"]}
        quy_trinh._make_thumb_vi("s1", _opts(), st)
        moi = self._co_anh(st["product_id"])
        self.assertLessEqual(moi.stat().st_size, anh_bia_moi.DUNG_LUONG_TOI_DA)
        self.assertGreater(goc.stat().st_size, anh_bia_moi.DUNG_LUONG_TOI_DA)               # ảnh của nguồn không bị đụng tới

    def test_product_that_already_has_a_cover_keeps_it(self):
        self._co_san()
        ma = self._thanh_pham()["id"]
        rieng = self.root / "AutoReup" / "rieng.vi.jpg"
        rieng.parent.mkdir(parents=True, exist_ok=True)
        rieng.write_bytes(b"\xff\xd8\xff-anh-bia-moi")
        lib.set_thumb_vi(ma, "AutoReup/rieng.vi.jpg")
        quy_trinh._make_thumb_vi("s1", _opts(), {"product_id": ma})
        self.assertEqual(self._co_anh(ma), rieng)                                           # ảnh bìa MỚI (khung hình khác + tên) không bị ảnh nguồn đè
        self.assertEqual(rieng.read_bytes(), b"\xff\xd8\xff-anh-bia-moi")

if __name__ == "__main__":
    unittest.main()
