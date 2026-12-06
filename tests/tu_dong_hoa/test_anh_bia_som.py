"""Ảnh bìa mới tạo SỚM, hiện ở bước 1 "Nhận video gốc" (15/11/2026, người dùng: "đưa bước Lấy ảnh bìa gốc / Tạo ảnh bìa mới bằng AI vào bước 1, tách khỏi 7.
Lưu thành phẩm và ảnh bìa", chọn "chạy sớm"). Ngay khi biết tên in lên ảnh, ảnh được tạo từ khung hình VIDEO GỐC theo khổ thành phẩm dự kiến ở luồng nền,
song song với dịch lời / lồng tiếng / dựng; lúc lưu thành phẩm chỉ chép sang. AI tạo ảnh là hàm giả, Kho tạm: không gọi Gemini/Meta, không đụng dữ liệu thật."""

import time
from pathlib import Path
from unittest import mock

from PIL import Image

from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.kho_video.services import kho as lib
from backend.tang.services import san_sang
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh as wfs
from tests.dung_video.test_buoc_doc_lap import KhoTamBase


class KhungDuKienTest(KhoTamBase):
    def setUp(self):
        super().setUp()
        lib.update_stages("a", lambda st: None)
        self.item = {**lib.get_item("a"), "width": 1920, "height": 1078}

    def test_khong_chinh_sua_thi_la_khung_video_goc(self):
        self.assertEqual(wfs._khung_thanh_pham_du_kien(self.item, WorkflowOptions(langs=["vi"])), (1920, 1078))

    def test_doi_khung_xuat_reels_thi_theo_khung_reels(self):
        o = WorkflowOptions(langs=["vi"], auto_edit=AutoEdit(format="reels"))
        w, h = wfs._khung_thanh_pham_du_kien(self.item, o)
        self.assertLess(w, h)                                                # dọc 9:16
        self.assertAlmostEqual(w / h, 9 / 16, places=2)

    def test_khong_biet_co_video_thi_none(self):
        self.assertIsNone(wfs._khung_thanh_pham_du_kien({**self.item, "width": None}, WorkflowOptions(langs=["vi"])))


class AnhBiaSomTest(KhoTamBase):
    def setUp(self):
        super().setUp()
        lib.clear_anh_bia_moi("a")
        self.opts = WorkflowOptions(langs=["vi"], new_cover=True)
        self.goi = []
        self.cho = 0.0
        self.loi = None

        def ai_gia(muc_id, tieu_de=None, nguon_id=None, anh_goc=None, kieu=None, ai=True, luu_vao=None, khung_ra=None):
            time.sleep(self.cho)
            self.goi.append({"muc": muc_id, "tieu_de": tieu_de, "luu_vao": luu_vao is not None, "khung_ra": khung_ra})
            if self.loi:
                raise RuntimeError(self.loi)
            if luu_vao is not None:
                Path(luu_vao).write_bytes(f"anh som {len(self.goi)}".encode())
            else:
                video = Path(lib.source_path(muc_id)[0])
                dich = video.with_name(video.stem + ".vi.jpg")
                dich.write_bytes(f"anh cuoi {len(self.goi)}".encode())
                lib.set_thumb_vi(muc_id, dich.relative_to(lib.LIBRARY_DIR).as_posix())
            return {"ai_khac": 0.4, "ai_nen": "anh_goc", "ai_nguon": "gemini"}
        for p in (mock.patch.object(wfs, "tao_anh_bia_moi", side_effect=ai_gia), mock.patch.object(wfs.lam_moi_thumbnail, "lay_anh_bia_goc", return_value=(None, "không có")),
                  mock.patch.object(wfs, "lay_anh_bia_goc_cua_muc", return_value=(None, "không có"))):
            p.start()
            self.addCleanup(p.stop)
        # Dịch đã xong (tên đã có): công đoạn ảnh bìa mới cần nó
        sigs = chuan.signatures(lib.get_item("a"), wfs.signature_options(lib.get_item("a"), self.opts))
        chuan.record("a", {k: chuan.make_record("success", sigs[k]) for k in ("transcript", "meta", "translate")})

    def anh_cua(self, muc_id) -> bytes:
        return lib._thumb_vi_path(lib.get_item(muc_id)).read_bytes()

    def test_tao_som_luu_o_video_goc_khong_dung_o_anh_bia_tieng_viet(self):
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên mới", lambda: False)
        self.assertEqual(len(self.goi), 1)
        self.assertTrue(self.goi[0]["luu_vao"])
        anh, tt = lib.get_anh_bia_moi("a")
        self.assertEqual(anh.read_bytes(), b"anh som 1")
        self.assertTrue(tt["som"])
        self.assertIsNone(lib.get_item("a").get("thumb_vi_rel"), "không được chiếm ô ảnh bìa tiếng Việt của video gốc")
        rec = lib.get_item("a")["stages"]["newcover"]
        self.assertEqual(rec["status"], "success")
        self.assertEqual([b["name"] for b in rec["steps"]], ["Lấy ảnh bìa gốc của video gốc", "Tạo ảnh bìa mới bằng AI"])
        self.assertIn("tạo sớm", rec["steps"][1]["detail"])

    def test_luu_thanh_pham_chi_chep_va_giu_chi_tiet_buoc_tao_som(self):
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên mới", lambda: False)
        p = self.thanh_pham(ten="Tên mới")
        wfs._make_new_cover(p["id"], "a", "Tên mới", self.opts, {}, co_ten_moi=True)
        self.assertEqual(len(self.goi), 1, "lúc lưu thành phẩm không được gọi AI lần hai")
        self.assertEqual(self.anh_cua(p["id"]), b"anh som 1")
        self.assertEqual(lib.get_item("a")["stages"]["newcover"]["steps"][1]["name"], "Tạo ảnh bìa mới bằng AI")

    def test_luong_nen_chua_xong_thi_luu_thanh_pham_cho_roi_dung_lai(self):
        self.cho = 0.4
        with mock.patch.object(wfs, "ANH_BIA_SOM", True), mock.patch.object(wfs.lam_moi_thumbnail, "san_sang", return_value=True):
            wfs._bat_dau_anh_bia_som(lib.get_item("a"), self.opts, "Tên mới", {"cancel": False})
        p = self.thanh_pham(ten="Tên mới")
        wfs._make_new_cover(p["id"], "a", "Tên mới", self.opts, {}, co_ten_moi=True)
        self.assertEqual(len(self.goi), 1)
        self.assertEqual(self.anh_cua(p["id"]), b"anh som 1")
        self.assertNotIn("a", wfs._bia_som)

    def test_tao_som_loi_thi_luu_thanh_pham_thu_lai(self):
        self.loi = "Gemini hết hạn mức"
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên mới", lambda: False)
        rec = lib.get_item("a")["stages"]["newcover"]
        self.assertEqual(rec["status"], "failed")
        self.assertIn("thử lại lúc lưu thành phẩm", rec["error"])
        self.loi = None
        p = self.thanh_pham(ten="Tên mới")
        st: dict = {}
        wfs._make_new_cover(p["id"], "a", "Tên mới", self.opts, st, co_ten_moi=True)
        self.assertEqual(st["cover"], "done")
        self.assertEqual(len(self.goi), 2)

    def test_da_co_anh_dung_thi_khong_tao_lai(self):
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên mới", lambda: False)
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên mới", lambda: False)
        self.assertEqual(len(self.goi), 1)
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên khác", lambda: False)    # tên đổi: ảnh cũ in tên cũ
        self.assertEqual(len(self.goi), 2)

    def test_da_huy_hay_khong_bat_anh_bia_moi_thi_khong_lam(self):
        wfs._anh_bia_moi_som(lib.get_item("a"), self.opts, "Tên mới", lambda: True)
        with mock.patch.object(wfs, "ANH_BIA_SOM", True), mock.patch.object(wfs.lam_moi_thumbnail, "san_sang", return_value=True):
            wfs._bat_dau_anh_bia_som(lib.get_item("a"), self.opts.model_copy(update={"new_cover": False}), "Tên mới", {"cancel": False})
        self.assertNotIn("a", wfs._bia_som)
        self.assertEqual(self.goi, [])

    def test_ai_tao_anh_chua_san_sang_hay_tat_cong_tac_thi_khong_chay_som(self):
        for bat, san_sang in ((True, False), (False, True)):
            with mock.patch.object(wfs, "ANH_BIA_SOM", bat), mock.patch.object(wfs.lam_moi_thumbnail, "san_sang", return_value=san_sang):
                wfs._bat_dau_anh_bia_som(lib.get_item("a"), self.opts, "Tên mới", {"cancel": False})
            self.assertNotIn("a", wfs._bia_som)
        self.assertEqual(self.goi, [])

    def test_ai_dang_nghi_vi_het_han_muc_thi_khong_chay_som(self):
        """Gemini đang nghỉ (không có Meta AI): lượt tạo sớm chắc chắn lỗi, chỉ tốn lấy khung hình và ghi công đoạn lỗi; để lúc lưu thành phẩm làm như trước."""
        with mock.patch.object(wfs, "ANH_BIA_SOM", True), mock.patch.object(wfs.lam_moi_thumbnail, "san_sang", return_value=True), \
                mock.patch.object(wfs.lam_moi_thumbnail, "dang_nghi", return_value=True):
            wfs._bat_dau_anh_bia_som(lib.get_item("a"), self.opts, "Tên mới", {"cancel": False})
        self.assertNotIn("a", wfs._bia_som)
        self.assertEqual(self.goi, [])

    def test_ten_tao_som_trung_ten_luc_luu_thanh_pham(self):
        meta = {"title": "原名", "titleVi": "Tên Việt", "isVi": False}
        self.assertEqual(wfs._ten_thanh_pham(meta, lib.get_item("a")), ("Tên Việt", "Tên Việt"))
        self.assertEqual(wfs._ten_thanh_pham({"title": "Tên", "titleVi": "Tên", "isVi": True}, lib.get_item("a"))[1], None)


class TaoAnhBiaLuuVaoTest(KhoTamBase):
    """`tao_anh_bia_moi(luu_vao=, khung_ra=)`: ghi ảnh ra chỗ chỉ định (không gắn vào ô ảnh bìa của mục) và dặn AI đúng khổ thành phẩm dự kiến."""

    def test_luu_vao_va_khung_ra(self):
        nhan = {}

        def tao_gia(video, thoi_luong, tieu_de, anh_goc, dich, ai=None, ai_bat_buoc=False, mot_khung=False):
            nhan["mot_khung"] = mot_khung
            khung = Path(self._tmp.name) / "khung.jpg"
            Image.new("RGB", (192, 108)).save(khung)                      # khung hình video gốc NGANG
            ai(khung, Path(self._tmp.name) / "ai.jpg")
            Path(dich).write_bytes(b"anh")
            return {"giay": 1}

        def lam_moi_gia(nen, dst, key=None, anh_goc=None, khung=None, **kw):
            nhan["khung"] = khung
            return {"nguon": "gemini"}
        ra = Path(self._tmp.name) / "ra.jpg"
        with mock.patch.object(wfs.lam_moi_thumbnail, "san_sang", return_value=True), mock.patch.object(wfs.anh_bia_moi, "tao", side_effect=tao_gia), \
                mock.patch.object(wfs.lam_moi_thumbnail, "lam_moi", side_effect=lam_moi_gia):
            wfs.tao_anh_bia_moi("a", nguon_id="a", anh_goc=(None, "x"), luu_vao=ra, khung_ra=(1080, 1920))
        self.assertEqual(ra.read_bytes(), b"anh")
        self.assertEqual(nhan["khung"], (1080, 1920))                     # khổ thành phẩm dự kiến (Reels dọc), không phải khổ khung hình gốc
        self.assertIs(nhan["mot_khung"], False)                           # không có ảnh bìa gốc: khung là ảnh đầu vào cho AI, vẫn chọn trong 8
        self.assertIsNone(lib.get_item("a").get("thumb_vi_rel"))


class HaiDoanTest(KhoTamBase):
    """Tiến trình hai đoạn (16/11/2026): bước nối tiếp nhau và bước độc lập (ảnh bìa mới, ảnh bìa tiếng Việt), mỗi bước độc lập một thẻ kèm "Cần: ..."."""

    def _nhom(self, khoa):
        ap_dung = [{"key": k, "label": chuan.BY_KEY[k].label, "state": chuan.DONE, "steps": [], "error": None, "at": None} for k in khoa]
        return san_sang.gop_hien_thi(ap_dung)

    def test_che_do_dich(self):
        ds = self._nhom(("download", "transcript", "meta", "translate", "voice", "render", "qc", "product", "newcover", "cover"))
        noi = [(g.get("nhom") or g["key"]) for g in ds if g["doan"] == "noi_tiep"]
        doc = {g["key"]: g["can"] for g in ds if g["doan"] == "doc_lap"}
        self.assertEqual(noi, ["nhan_video", "trich_xuat", "dich", "long_tieng", "dung", "kiem_tra", "thanh_pham"])
        self.assertEqual(doc, {"meta": ["Lời gốc"], "newcover": ["Viết lại tên và mô tả"], "cover": ["Tải về Kho"]})
        self.assertEqual([m["key"] for m in next(g for g in ds if g.get("nhom") == "dich")["thanh_vien"]], ["translate"])
        self.assertEqual([m["key"] for m in ds[0]["thanh_vien"]], ["download"])                # thẻ 1 chỉ còn Nhận video gốc
        self.assertEqual(next(g for g in ds if g.get("nhom") == "thanh_pham")["label"], "Lưu thành phẩm vào Kho")

    def test_che_do_giu_video_goc_anh_bia_can_buoc_viet_lai_ten_hoac_tai_ve(self):
        ds = self._nhom(("download", "meta", "product", "newcover"))
        self.assertEqual(next(g for g in ds if g["key"] == "newcover")["can"], ["Viết lại tên và mô tả"])
        self.assertEqual(next(g for g in ds if g["key"] == "meta")["can"], ["Tải về Kho"])
        ds = self._nhom(("download", "product", "newcover"))
        self.assertEqual(next(g for g in ds if g["key"] == "newcover")["can"], ["Tải về Kho"])


if __name__ == "__main__":
    import unittest
    unittest.main()
