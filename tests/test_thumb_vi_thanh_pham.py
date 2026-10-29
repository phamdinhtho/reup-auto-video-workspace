"""Ảnh bìa tiếng Việt (`thumb_vi`) đi từ video nguồn sang thành phẩm rồi tới bộ đăng (services/tu_dong_hoa/quy_trinh.py: `_make_thumb_vi`,
`_dang_trinh_duyet`, `_process_original`, `_save_product`).

Chạy trên Kho tạm với ffmpeg và OCR thật; chỉ giả bộ dịch và các bước gửi đi (Studio, xếp hàng đăng), không đụng dữ liệu thật."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from backend.mo_hinh import DangTrinhDuyet, WorkflowOptions
from backend.services.ai import anh_bia_viet, chu_anh_bia
from backend.services.dung_video import anh_bia_moi, quy_trinh_chuan
from backend.services.kho_video import kho as lib
from backend.services.tu_dong_hoa import quy_trinh

FFMPEG = shutil.which("ffmpeg")
FONT_HAN = r"C:\Windows\Fonts\msyhbd.ttc"
DICH = ["0123456789ab"]


def _opts(**kw):
    base = {"mode": "original", "langs": ["vi"], "save_product": True, "thumb_vi": True, "dang": DangTrinhDuyet(dich=DICH)}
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


def _bia_chu_trung(duong_dan: Path) -> None:
    from PIL import ImageDraw, ImageFont
    anh = _nen()
    ImageDraw.Draw(anh).text((110, 270), "人上人的一天", font=ImageFont.truetype(FONT_HAN, 150), fill=(255, 255, 255), stroke_width=9, stroke_fill=(0, 0, 0))
    anh.save(duong_dan, quality=92)


def _bia_khong_chu(duong_dan: Path) -> None:
    _nen().save(duong_dan, quality=92)


def _dich_gia(cum):
    return [{"text": "Một ngày của người trên người", "src": "zh-CN"} for _ in cum]


@unittest.skipUnless(FFMPEG, "cần ffmpeg")
class KhoTamTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "kho"
        self.root.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None),
                  mock.patch.object(anh_bia_viet.gemini_web, "enabled", return_value=False),          # OCR tại máy, không gọi Gemini
                  mock.patch.object(anh_bia_viet, "translate_texts", side_effect=lambda cum, dich: _dich_gia(cum))):
            p.start()
            self.addCleanup(p.stop)

    def _nguon(self, bia=_bia_chu_trung, thumb_vi: bool = False) -> dict:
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


@unittest.skipUnless(FFMPEG and os.path.exists(FONT_HAN) and chu_anh_bia.san_sang()[0], "cần ffmpeg, font Hán và OCR")
class ChayThuTrongQuyTrinhTest(KhoTamTest):
    """Chạy thật `_process_original` và `_save_product` với ảnh bìa chữ Trung."""

    def _chay_original(self, **kw):
        st, hang = {}, []
        with mock.patch.object(quy_trinh, "_send_studio"), \
                mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", side_effect=lambda *a, **k: hang.append(k) or []):
            quy_trinh._process_original(self._nguon(), _opts(**kw), "Quy trình thử", st, {"cancel": False})
        return st, hang

    def test_original_mode_gives_the_product_its_own_copy_and_asks_the_poster_to_use_it(self):
        st, hang = self._chay_original()
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["thumb_vi"], "ok")
        goc, moi = self._co_anh("s1"), self._co_anh(st["product_id"])
        self.assertIsNotNone(goc)
        self.assertIsNotNone(moi, "thành phẩm phải có ảnh bìa tiếng Việt: bộ đăng chỉ đọc ảnh của thành phẩm")
        self.assertNotEqual(goc, moi)                                                       # hai file riêng: xoá thành phẩm không mất ảnh của nguồn
        self.assertEqual(hang[0]["anh_bia"], True)

    def test_dub_mode_does_the_same(self):
        self._nguon()
        video = self.root / "YouTube" / "Kenh" / "goc.mp4"
        job, st, hang = {"id": "j1", "files": {"video": [str(video)]}, "meta": {}}, {}, []
        with mock.patch.object(quy_trinh, "_send_studio"), \
                mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", side_effect=lambda *a, **k: hang.append(k) or []):
            quy_trinh._save_product(job, lib.get_item("s1"), "Quy trình thử", st, _opts(mode="dub"))
        self.assertIsNotNone(self._co_anh(st["product_id"]))
        self.assertEqual(hang[0]["anh_bia"], True)

    def test_deleting_the_product_keeps_the_source_cover(self):
        st, _ = self._chay_original()
        goc = self._co_anh("s1")
        lib.delete_item(st["product_id"])
        self.assertTrue(goc.is_file())

    def test_cover_without_chinese_text_is_skipped_not_failed(self):
        self._nguon(bia=_bia_khong_chu)
        st = {"product_id": self._thanh_pham()["id"]}
        opts = _opts()
        quy_trinh._make_thumb_vi("s1", opts, st)
        self.assertEqual(st["thumb_vi"], "skip")
        self.assertIn("giữ ảnh bìa gốc", st["note"])
        self.assertIsNone(self._co_anh(st["product_id"]))
        quy_trinh._mark("s1", opts, "success", ("publish",))                                # đăng xong rồi
        trang_thai = {d["key"]: d["state"] for d in quy_trinh_chuan.describe(lib.get_item("s1"), quy_trinh.signature_options(lib.get_item("s1"), opts))}
        self.assertEqual(trang_thai["cover"], "done")                                       # không có gì để thay không phải lỗi
        self.assertEqual(trang_thai["publish"], "done")                                     # và không làm công đoạn đăng bị coi là cần làm lại

    def test_translation_error_is_still_an_error(self):
        self._nguon()
        st = {"product_id": self._thanh_pham()["id"]}
        with mock.patch.object(anh_bia_viet, "translate_texts", side_effect=lambda cum, dich: [{"text": "", "error": True} for _ in cum]):
            quy_trinh._make_thumb_vi("s1", _opts(), st)
        self.assertEqual(st["thumb_vi"], "error")
        self.assertEqual(lib.get_item("s1")["stages"]["cover"]["status"], "failed")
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

    def test_posting_later_backfills_a_product_made_before_the_fix(self):
        self._co_san()
        ma = self._thanh_pham()["id"]                                                       # thành phẩm cũ: chưa có ảnh bìa
        self.assertIsNone(self._co_anh(ma))
        hang = []
        with mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", side_effect=lambda *a, **k: hang.append(k) or []):
            quy_trinh._dang_trinh_duyet(ma, _opts(), {}, "s1")
        self.assertIsNotNone(self._co_anh(ma))
        self.assertEqual(hang[0]["anh_bia"], True)

    def test_poster_is_asked_for_the_cover_only_when_there_is_one_to_use(self):
        cac_truong_hop = [("thumb_vi bật", {}, True), ("anh_bia bật tay", {"thumb_vi": False, "dang": DangTrinhDuyet(dich=DICH, anh_bia=True)}, True),
                          ("không có ảnh bìa nào", {"thumb_vi": False}, False)]
        for ten, kw, mong_doi in cac_truong_hop:
            with self.subTest(ten), mock.patch.object(quy_trinh.dang_trinh_duyet, "xep_hang", return_value=[]) as xh, \
                    mock.patch.object(quy_trinh, "_chep_anh_bia_sang_thanh_pham"):
                quy_trinh._dang_trinh_duyet("p1", _opts(**kw), {}, "s1")
            self.assertEqual(xh.call_args.kwargs["anh_bia"], mong_doi)


if __name__ == "__main__":
    unittest.main()
