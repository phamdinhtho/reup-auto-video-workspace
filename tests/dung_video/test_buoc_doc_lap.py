"""Các bước KHÔNG phụ thuộc nhau thì làm lại bước này không làm lại bước kia (15/11/2026, người dùng: "ảnh bìa đã làm xong thì làm lại làm gì? nó không lệ
thuộc vào các quy trình trước; tìm các bước tương tự đưa vào một bước riêng").

- Ảnh bìa mới bằng AI (`newcover`) chỉ cần video gốc và TÊN in lên ảnh: tách khỏi `product`; ảnh lưu ở video gốc và chép sang mỗi thành phẩm mới, dựng lại video
  không gọi AI lại. Bản ghi cũ (chữ ký theo đồ thị cũ) vẫn là "xong", không thành "cần làm lại" hàng loạt.
- Làm lại từ Dịch / Nhận dạng giọng giữ nhãn cảm xúc và giọng đọc từng dòng (lưu theo nội dung).
- Nút làm lại riêng cho từng bước độc lập ở trang Kết quả; làm lại ảnh bìa của thành phẩm chưa đăng thì bù tại chỗ.
Chạy trên Kho tạm (vá `LIBRARY_DIR`/`INDEX_FILE`), AI tạo ảnh là hàm giả: không đụng dữ liệu thật, không gọi Gemini/Meta AI."""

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
            self.assertEqual([k for k in moi if moi[k] != cu.get(k)], ["product", "newcover"], v)


class ChuKyCuTest(unittest.TestCase):
    """Video đã xử lý trước khi tách: mọi bản ghi mang chữ ký theo đồ thị cũ."""

    def _item(self, sig_newcover):
        sigs = chuan.signatures({"id": "a", "size": 1}, DUB, cu=0)
        stages = {k: {"status": "success", "sig": v} for k, v in sigs.items()}
        stages["newcover"]["sig"] = sig_newcover(sigs)
        return {"id": "a", "size": 1, "stages": stages}

    def _trang_thai(self, item):
        return {d["key"]: d["state"] for d in chuan.describe(item, DUB)}

    def test_ban_ghi_cu_van_xong(self):
        st = self._trang_thai(self._item(lambda s: s["newcover"]))
        self.assertEqual(st["newcover"], chuan.DONE)
        self.assertTrue(all(v in (chuan.DONE, chuan.OFF) for k, v in st.items() if k != "publish"), st)

    def test_ban_ghi_moi_xong_va_chu_ky_la_thi_can_lam_lai(self):
        moi = chuan.signatures({"id": "a", "size": 1}, DUB)["newcover"]
        self.assertEqual(self._trang_thai(self._item(lambda s: moi))["newcover"], chuan.DONE)
        self.assertEqual(self._trang_thai(self._item(lambda s: "khac"))["newcover"], chuan.STALE)

    def test_thanh_pham_chua_xong_khong_lam_anh_bia_moi_thanh_can_lam_lai(self):
        item = self._item(lambda s: s["newcover"])
        for k in ("render", "edit", "qc", "product"):
            item["stages"].pop(k)                                          # như vừa bấm "Làm lại từ Dựng video"
        st = self._trang_thai(item)
        self.assertEqual(st["product"], chuan.PENDING)
        self.assertEqual(st["newcover"], chuan.DONE)

    def test_doi_tuy_chon_dung_video_sau_lan_chay_cu_anh_bia_van_xong_nho_chu_ky_da_ghi(self):
        """Đúng chuyện đã gặp 15/11/2026: ảnh bìa tạo ở lần chạy cũ, sau đó người dùng đổi kiểu phụ đề (tuỳ chọn của Dựng video)."""
        item = self._item(lambda s: s["newcover"])
        doi = {**DUB, "sub_style": {"box": True}}
        st = {d["key"]: d["state"] for d in chuan.describe(item, doi)}
        self.assertEqual(st["render"], chuan.STALE)
        self.assertEqual(st["newcover"], chuan.DONE)
        item["stages"].pop("product")                                      # mất bản ghi bước nó từng cần mà chưa nâng chữ ký: không kiểm được nữa
        self.assertEqual({d["key"]: d["state"] for d in chuan.describe(item, doi)}["newcover"], chuan.STALE)

    def test_doi_kieu_anh_bia_thi_can_lam_lai(self):
        item = self._item(lambda s: s["newcover"])
        self.assertEqual({d["key"]: d["state"] for d in chuan.describe(item, {**DUB, "cover_style": "nhan_vat"})}["newcover"], chuan.STALE)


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


class AnhBiaMoiDungLaiTest(KhoTamBase):
    def setUp(self):
        super().setUp()
        lib.clear_anh_bia_moi("a")
        self.opts = WorkflowOptions(langs=["vi"], new_cover=True)
        self.goi_ai = []

        def ai_gia(muc_id, tieu_de=None, nguon_id=None, anh_goc=None, kieu=None, ai=True):
            self.goi_ai.append(tieu_de)
            video = Path(lib.source_path(muc_id)[0])
            dich = video.with_name(video.stem + ".vi.jpg")
            dich.write_bytes(f"anh AI {len(self.goi_ai)}".encode())
            lib.set_thumb_vi(muc_id, dich.relative_to(lib.LIBRARY_DIR).as_posix())
            return {"ai_khac": 0.4, "ai_nen": "anh_goc", "ai_nguon": "gemini"}
        for p in (mock.patch.object(wfs, "tao_anh_bia_moi", side_effect=ai_gia), mock.patch.object(wfs, "lay_anh_bia_goc_cua_muc", return_value=(None, "không có"))):
            p.start()
            self.addCleanup(p.stop)

    def anh_cua(self, muc_id) -> bytes:
        return lib._thumb_vi_path(lib.get_item(muc_id)).read_bytes()

    def test_tao_mot_lan_roi_thanh_pham_moi_dung_lai_khong_goi_ai(self):
        p1 = self.thanh_pham()
        st: dict = {}
        wfs._make_new_cover(p1["id"], "a", "Tên mới - Phần 1", self.opts, st, co_ten_moi=True)
        self.assertEqual(self.goi_ai, ["Tên mới - Phần 1"])
        self.assertEqual(st["cover"], "done")
        p2 = self.thanh_pham()                                             # dựng lại video: thành phẩm mới thay bản cũ (xoá cả ảnh của nó)
        self.assertIsNone(lib.get_item(p1["id"]))
        st2: dict = {}
        wfs._make_new_cover(p2["id"], "a", "Tên mới - Phần 1", self.opts, st2, co_ten_moi=True)
        self.assertEqual(len(self.goi_ai), 1, "không được gọi AI lần hai")
        self.assertEqual(self.anh_cua(p2["id"]), b"anh AI 1")
        self.assertIn("Dùng lại", st2["cover_info"])
        rec = lib.get_item("a")["stages"]["newcover"]
        self.assertEqual(rec["status"], "success")
        self.assertEqual(rec["steps"][0]["name"], "Dùng lại ảnh bìa mới đã tạo")

    def test_ten_hay_kieu_khac_thi_tao_anh_moi(self):
        p1 = self.thanh_pham()
        wfs._make_new_cover(p1["id"], "a", "Tên A", self.opts, {}, co_ten_moi=True)
        p2 = self.thanh_pham()
        wfs._make_new_cover(p2["id"], "a", "Tên B", self.opts, {}, co_ten_moi=True)
        p3 = self.thanh_pham()
        wfs._make_new_cover(p3["id"], "a", "Tên B", self.opts.model_copy(update={"cover_style": "nhan_vat"}), {}, co_ten_moi=True)
        self.assertEqual(self.goi_ai, ["Tên A", "Tên B", "Tên B"])
        self.assertEqual(self.anh_cua(p3["id"]), b"anh AI 3")

    def test_anh_lam_tay_o_kho_duoc_giu_khi_buoc_con_xong(self):
        p1 = self.thanh_pham()
        lib.save_anh_bia_moi("a", self.anh("tay.jpg", b"anh tay"), {"khoa": None, "kieu": None, "tay": True})
        p2 = self.thanh_pham()
        with mock.patch.object(wfs, "_newcover_xong", return_value=True):
            wfs._make_new_cover(p2["id"], "a", "Tên A", self.opts, {}, co_ten_moi=True)
        self.assertEqual(self.goi_ai, [])
        self.assertEqual(self.anh_cua(p2["id"]), b"anh tay")
        p3 = self.thanh_pham()
        with mock.patch.object(wfs, "_newcover_xong", return_value=False):     # đổi tuỳ chọn ảnh bìa hay đã bấm làm lại: tạo ảnh mới
            wfs._make_new_cover(p3["id"], "a", "Tên A", self.opts, {}, co_ten_moi=True)
        self.assertEqual(self.goi_ai, ["Tên A"])
        self.assertIsNone(lib.get_item(p1["id"]))

    def test_ghi_anh_lam_tay_cua_thanh_pham_ve_video_goc(self):
        p = self.thanh_pham()
        dich = Path(lib.source_path(p["id"])[0]).with_name("x.vi.jpg")
        dich.write_bytes(b"anh tay o kho")
        lib.set_thumb_vi(p["id"], dich.relative_to(lib.LIBRARY_DIR).as_posix())
        wfs.ghi_anh_bia_moi_tay(p["id"], None)
        anh, tt = lib.get_anh_bia_moi("a")
        self.assertEqual(anh.read_bytes(), b"anh tay o kho")
        self.assertTrue(tt["tay"])
        wfs.ghi_anh_bia_moi_tay("a", None)                               # mục không phải thành phẩm: không làm gì
        self.assertEqual(lib.get_anh_bia_moi("a")[0].read_bytes(), b"anh tay o kho")

    def test_video_lam_truoc_khi_tach_chep_anh_cua_thanh_pham_cu_ve_video_goc(self):
        p1 = self.thanh_pham()
        dich = Path(lib.source_path(p1["id"])[0]).with_name("cu.vi.jpg")
        dich.write_bytes(b"anh AI cu")
        lib.set_thumb_vi(p1["id"], dich.relative_to(lib.LIBRARY_DIR).as_posix())
        with mock.patch.object(wfs, "_newcover_xong", return_value=True):
            wfs._giu_anh_bia_moi_cu("a", self.opts, "Tên mới - Phần 1", "W")
        p2 = self.thanh_pham()                                             # bản cũ bị thay và xoá
        self.assertIsNone(lib.get_item(p1["id"]))
        wfs._make_new_cover(p2["id"], "a", "Tên mới - Phần 1", self.opts, {}, co_ten_moi=True)
        self.assertEqual(self.goi_ai, [])
        self.assertEqual(self.anh_cua(p2["id"]), b"anh AI cu")

    def test_buoc_khong_con_xong_thi_khong_chep_anh_cu(self):
        p1 = self.thanh_pham()
        dich = Path(lib.source_path(p1["id"])[0]).with_name("cu.vi.jpg")
        dich.write_bytes(b"anh AI cu")
        lib.set_thumb_vi(p1["id"], dich.relative_to(lib.LIBRARY_DIR).as_posix())
        with mock.patch.object(wfs, "_newcover_xong", return_value=False):
            wfs._giu_anh_bia_moi_cu("a", self.opts, "Tên mới - Phần 1", "W")
        self.assertIsNone(lib.get_anh_bia_moi("a"))

    def test_khong_bat_anh_bia_moi_thi_khong_lam_gi(self):
        p1 = self.thanh_pham()
        wfs._make_new_cover(p1["id"], "a", "Tên", self.opts.model_copy(update={"new_cover": False}), {}, co_ten_moi=True)
        self.assertEqual(self.goi_ai, [])
        self.assertIsNone(lib.get_anh_bia_moi("a"))


class NutLamLaiTest(KhoTamBase):
    def setUp(self):
        super().setUp()
        lib.set_flow("a", "done")
        chuan.record("a", {k: chuan.make_record("success", "s") for k in ("render", "product", "newcover")})
        lib.save_anh_bia_moi("a", self.anh("da_tao.jpg", b"anh AI"), {"khoa": "k", "tay": False})

    def test_anh_bia_cua_thanh_pham_chua_dang_lam_lai_tai_cho(self):
        lib.bu_buoc_tang("a", "newcover")
        self.thanh_pham()
        kq = wfs.lam_lai_tu_buoc("a", "newcover")
        self.assertEqual(kq, {"dropped": ["newcover"], "tai_cho": True})
        item = lib.get_item("a")
        self.assertEqual(item["flow"]["status"], "done")                   # không đặt lại: không dựng lại video
        self.assertNotIn("newcover", item["stages"])
        self.assertFalse((item.get("bu_buoc") or {}).get("newcover"))
        self.assertIsNone(lib.get_anh_bia_moi("a"))

    def test_moi_thanh_pham_da_dang_thi_tu_choi_va_khong_xoa_gi(self):
        p = self.thanh_pham()
        lib.set_publish(p["id"], {"status": "published"})
        with self.assertRaises(HTTPException) as e:
            wfs.lam_lai_tu_buoc("a", "newcover")
        self.assertEqual(e.exception.status_code, 409)
        self.assertIn("newcover", lib.get_item("a")["stages"])
        self.assertIsNotNone(lib.get_anh_bia_moi("a"))

    def test_chua_co_thanh_pham_hay_buoc_khac_thi_dat_lai_nhu_truoc(self):
        kq = wfs.lam_lai_tu_buoc("a", "newcover")
        self.assertFalse(kq["tai_cho"])
        self.assertIsNone(lib.get_item("a").get("flow"))
        self.setUp()
        kq = wfs.lam_lai_tu_buoc("a", "render")
        self.assertEqual(kq["dropped"], ["render", "edit", "qc", "product", "shorts", "fbngan", "publish"])
        self.assertFalse(kq["tai_cho"])
        self.assertIn("newcover", lib.get_item("a")["stages"])


class NangChuKyTest(KhoTamBase):
    def test_nang_chu_ky_truoc_khi_xoa_buoc_truoc_thi_anh_bia_van_xong(self):
        cu = chuan.signatures(lib.get_item("a"), DUB, cu=0)
        chuan.record("a", {k: chuan.make_record("success", v) for k, v in cu.items()})
        doi = {**DUB, "sub_style": {"box": True}}
        self.assertEqual(chuan.nang_chu_ky("a", doi), ["newcover"])
        self.assertEqual(lib.get_item("a")["stages"]["newcover"]["sig"], chuan.signatures(lib.get_item("a"), doi)["newcover"])
        chuan.invalidate("a", "render")
        st = {d["key"]: d["state"] for d in chuan.describe(lib.get_item("a"), doi)}
        self.assertEqual(st["newcover"], chuan.DONE)
        self.assertEqual(st["product"], chuan.PENDING)
        self.assertEqual(chuan.nang_chu_ky("a", doi), [])                  # đã là chữ ký mới: không ghi lại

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
