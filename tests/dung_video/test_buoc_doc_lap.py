"""Các bước KHÔNG phụ thuộc nhau thì làm lại bước này không làm lại bước kia (15/11/2026, người dùng: "ảnh bìa đã làm xong thì làm lại làm gì? nó không lệ
thuộc vào các quy trình trước; tìm các bước tương tự đưa vào một bước riêng").

- Ảnh bìa mới bằng AI (`newcover`) chỉ cần video gốc và TÊN in lên ảnh: tách khỏi `product`; ảnh lưu ở video gốc và chép sang mỗi thành phẩm mới, dựng lại video
  không gọi AI lại. Bản ghi cũ (chữ ký theo đồ thị cũ) vẫn là "xong", không thành "cần làm lại" hàng loạt.
- Làm lại từ Dịch / Nhận dạng giọng giữ nhãn cảm xúc và giọng đọc từng dòng (lưu theo nội dung).
- Nút làm lại riêng cho từng bước độc lập ở trang Kết quả; làm lại ảnh bìa của thành phẩm chưa đăng thì bù tại chỗ.
Chạy trên Kho tạm (vá `LIBRARY_DIR`/`INDEX_FILE`), AI tạo ảnh là hàm giả: không đụng dữ liệu thật, không gọi Gemini/Meta AI.

Từ 11/12/2026 ảnh bìa không còn là công đoạn của quy trình (tầng Studio chuẩn bị trước giờ đăng, `tests/tang/test_anh_bia_studio.py`): `newcover` và
`cover` luôn tắt, chỉ còn trong bản ghi cũ; các test tách / dùng lại ảnh bìa mới của quy trình đã gỡ cùng tính năng."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.kho_video.services import kho as lib
from backend.tang.services import san_sang
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh as wfs

DUB = {"mode": "dub", "render": True, "save_product": True, "new_cover": True, "auto_edit": {"logo": None}, "langs": ["vi"]}


class DoThiTest(unittest.TestCase):
    def test_lam_lai_dung_video_chinh_sua_thanh_pham_khong_keo_theo_anh_bia_moi(self):
        for k in ("render", "edit", "qc", "product", "voice"):
            self.assertNotIn("newcover", chuan.descendants(k), k)
        self.assertEqual(chuan.descendants("newcover"), ["newcover"])

    def test_doi_ten_thi_anh_bia_moi_lam_lai(self):
        self.assertIn("newcover", chuan.descendants("meta"))               # tên in lên ảnh là tên đã viết lại (cả hai chế độ, từ 16/11/2026)
        self.assertIn("newcover", chuan.descendants("transcript"))         # tên viết theo lời gốc
        self.assertNotIn("newcover", chuan.descendants("translate"))       # dịch lại lời thoại không đổi tên

    def test_phu_thuoc_theo_che_do(self):
        self.assertEqual(chuan.deps("newcover", DUB), ["meta"])
        self.assertEqual(chuan.deps("meta", DUB), ["transcript"])
        goc = {"mode": "original", "save_product": True, "new_cover": True, "rewrite_meta": True}
        self.assertEqual(chuan.deps("newcover", goc), ["meta"])
        self.assertEqual(chuan.deps("newcover", {**goc, "rewrite_meta": False}), ["download"])
        self.assertEqual(chuan.deps("newcover", DUB, cu=0), ["product"])               # đồ thị cũ trước 15/11
        self.assertEqual(chuan.deps("newcover", DUB, cu=1), ["translate"])             # đồ thị 15/11
        self.assertEqual(chuan.deps("product", DUB, cu=0), ["qc"])                     # chế độ dịch chưa có `meta`
        self.assertEqual(chuan.deps("meta", goc), ["download"])                        # giữ video gốc: không có lời gốc, như trước

    def test_chi_chu_ky_thanh_pham_va_anh_bia_moi_khac_giua_cac_do_thi(self):
        moi = chuan.signatures({"id": "a", "size": 1}, DUB)
        for v in range(chuan.SO_DO_THI_CU):
            cu = chuan.signatures({"id": "a", "size": 1}, DUB, cu=v)
            self.assertEqual([k for k in moi if moi[k] != cu.get(k)], ["product"], v)       # `newcover` luôn tắt từ 11/12/2026


class KhoTamBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "K").mkdir(parents=True)
        self.work = Path(self._tmp.name) / "work"
        self.work.mkdir()
        for p in (mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                  mock.patch.object(lib, "_index_cache", None)):
            p.start()
            self.addCleanup(p.stop)
        (self.root / "K" / "a.mp4").write_bytes(b"video goc")
        lib._save_index([{"id": "a", "title": "原名", "platform": "Bilibili", "channel": "K", "rel": "K/a.mp4", "ext": "mp4", "size": 9}])
        self.vdir = lib._ensure_voice_dir("a")
        self._n = 0

    def ghi(self, rel: str, noi_dung: bytes = b"x") -> Path:
        p = self.vdir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(noi_dung)
        return p

    def thanh_pham(self, ten="Tên mới - Phần 1", **kw) -> dict:
        self._n += 1
        f = self.work / f"v{self._n}.mp4"
        f.write_bytes(f"ban{self._n}".encode())
        return lib.add_product(f, ten, "W", "a", 120.0, None, **kw)

    def anh(self, ten: str, noi_dung: bytes) -> Path:
        p = self.work / ten
        p.write_bytes(noi_dung)
        return p


class GiuKetQuaKhiLamLaiTest(KhoTamBase):
    def setUp(self):
        super().setUp()
        for rel in ("lines/d1.flac", "ck/cam_xuc.json", "ck/ocr.json", "ck/dich_vi.json", "render/dub.mp4", "vi.mp3", lib.ANH_BIA_MOI):
            self.ghi(rel)
        self.ghi(lib.ANH_BIA_MOI_GHI, b'{"khoa": "k", "tay": false}')

    def con(self) -> set:
        return {p.relative_to(self.vdir).as_posix() for p in self.vdir.rglob("*") if p.is_file()} if self.vdir.exists() else set()

    def test_lam_lai_tu_dich_giu_giong_tung_dong_nhan_cam_xuc_va_anh_bia(self):
        chuan.invalidate("a", "translate")
        self.assertEqual(self.con(), {"lines/d1.flac", "ck/cam_xuc.json", lib.ANH_BIA_MOI, lib.ANH_BIA_MOI_GHI})
        self.assertIsNotNone(lib.get_item("a").get("voice_rel"))

    def test_lam_lai_nhan_dang_giong_cung_giu(self):
        chuan.invalidate("a", "gender")
        self.assertIn("lines/d1.flac", self.con())
        self.assertIn("ck/cam_xuc.json", self.con())

    def test_lam_lai_chinh_long_tieng_hay_loi_goc_thi_doc_lai_het_chi_giu_anh_bia(self):
        for k in ("voice", "transcript"):
            with self.subTest(k=k):
                self.setUp()
                chuan.invalidate("a", k)
                self.assertEqual(self.con(), {lib.ANH_BIA_MOI, lib.ANH_BIA_MOI_GHI})

    def test_khong_con_gi_de_giu_thi_xoa_ca_thu_muc(self):
        lib.clear_anh_bia_moi("a")
        chuan.invalidate("a", "voice")
        self.assertFalse(self.vdir.exists())
        self.assertIsNone(lib.get_item("a").get("voice_rel"))

    def test_lam_lai_dung_video_giu_ban_ghi_anh_bia_moi(self):
        chuan.record("a", {k: chuan.make_record("success", "s") for k in ("render", "edit", "qc", "product", "newcover")})
        chuan.invalidate("a", "render")
        stages = lib.get_item("a")["stages"]
        self.assertEqual(set(stages), {"newcover"})
        self.assertIsNotNone(lib.get_anh_bia_moi("a"))
        self.assertFalse((self.vdir / "render" / "dub.mp4").exists())

    def test_bam_lam_lai_anh_bia_moi_bo_anh_da_luu_va_giu_buoc_khac(self):
        chuan.record("a", {k: chuan.make_record("success", "s") for k in ("product", "newcover")})
        self.assertEqual(chuan.invalidate("a", "newcover"), ["newcover"])
        self.assertIsNone(lib.get_anh_bia_moi("a"))
        self.assertEqual(set(lib.get_item("a")["stages"]), {"product"})
        self.assertIn("lines/d1.flac", self.con())

    def test_bam_lam_lai_anh_bia_tieng_viet_xoa_anh_o_video_goc(self):
        p = self.root / "K" / "a.vi.jpg"
        p.write_bytes(b"anh")
        lib.set_thumb_vi("a", "K/a.vi.jpg")
        chuan.invalidate("a", "cover")
        self.assertFalse(p.exists())
        self.assertIsNone(lib.get_item("a").get("thumb_vi_rel"))


class NutLamLaiTest(KhoTamBase):
    def setUp(self):
        super().setUp()
        lib.set_flow("a", "done")
        chuan.record("a", {k: chuan.make_record("success", "s") for k in ("render", "product", "newcover")})

    def test_lam_lai_buoc_anh_bia_cu_bi_tu_choi_va_khong_dong_toi_gi(self):
        """Ảnh bìa của quy trình đã gỡ 11/12/2026: làm lại `cover` / `newcover` (bản ghi cũ) không được dựng lại cả video."""
        for k in wfs.BUOC_ANH_BIA_CU:
            with self.assertRaises(HTTPException) as e:
                wfs.lam_lai_tu_buoc("a", k)
            self.assertEqual(e.exception.status_code, 409)
            self.assertIn("tầng Studio", e.exception.detail)
        item = lib.get_item("a")
        self.assertEqual(item["flow"]["status"], "done")
        self.assertIn("newcover", item["stages"])

    def test_lam_lai_buoc_khac_dat_lai_nhu_truoc(self):
        kq = wfs.lam_lai_tu_buoc("a", "render")
        self.assertEqual(kq["dropped"], ["render", "edit", "qc", "product", "shorts", "fbngan", "publish"])
        self.assertFalse(kq["tai_cho"])
        self.assertIsNone(lib.get_item("a").get("flow"))


class NangChuKyTest(KhoTamBase):
    def test_khong_nang_ban_ghi_khong_con_hop_le(self):
        chuan.record("a", {"translate": chuan.make_record("success", chuan.signatures(lib.get_item("a"), DUB)["translate"]),
                           "newcover": chuan.make_record("success", "la")})
        self.assertEqual(chuan.nang_chu_ky("a", DUB), [])
        self.assertEqual(lib.get_item("a")["stages"]["newcover"]["sig"], "la")


class NutLamLaiTrenTheTest(unittest.TestCase):
    def _the(self, khoa):
        ap_dung = [{"key": k, "label": chuan.BY_KEY[k].label, "state": chuan.DONE, "steps": [], "error": None, "at": None} for k in khoa]
        return {g.get("nhom") or g["key"]: [x["key"] for x in g["lam_lai"]] for g in san_sang.gop_hien_thi(ap_dung)}

    def test_moi_buoc_doc_lap_mot_nut(self):
        the = self._the(["download", "transcript", "gender", "translate", "voice", "render", "edit", "qc", "product", "newcover", "cover"])
        self.assertEqual(the["thanh_pham"], ["product"])
        self.assertEqual(the["dung"], ["render"])                          # chỉnh sửa cần video đã dựng: làm lại theo Dựng video
        self.assertEqual(the["trich_xuat"], ["transcript"])
        self.assertEqual(the["nhan_video"], [])                            # tải về không làm lại được
        self.assertEqual((the["newcover"], the["cover"]), (["newcover"], ["cover"]))     # bước độc lập: mỗi bước một thẻ, một nút

    def test_keo_theo(self):
        ap_dung = [{"key": k, "label": chuan.BY_KEY[k].label, "state": chuan.DONE, "steps": [], "error": None, "at": None} for k in ("render", "edit", "product", "newcover")]
        nut = {x["key"]: x["keo_theo"] for g in san_sang.gop_hien_thi(ap_dung) for x in g["lam_lai"]}
        self.assertEqual(nut, {"render": True, "product": False, "newcover": False})


if __name__ == "__main__":
    unittest.main()
