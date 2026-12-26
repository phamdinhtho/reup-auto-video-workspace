"""Nơi đăng ĐÃ ĐỊNH của video (`publish.muc_tieu`, {nền tảng: mã nơi đăng}): ghi lúc xếp hàng, giữ qua mọi lần ghi dấu sau đó và trả ra API,
để nút "Đăng lại" về đúng kênh của quy trình thay vì nơi đầu danh sách Nơi đăng (lỗi đã gặp: đăng lại lên nhầm kênh YouTube khác)."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang

KENH_A = "UC" + "a" * 22
KENH_B = "UC" + "b" * 22
YT_CAU_VANG = {"id": "ad33f05e71ab", "nen_tang": "youtube", "ten": "Cậu Vàng Review", "url": f"https://studio.youtube.com/channel/{KENH_A}"}
YT_AM_THUC = {"id": "99e64a59debd", "nen_tang": "youtube", "ten": "Ẩm thực và Đời sống", "url": f"https://studio.youtube.com/channel/{KENH_B}"}
FB_PAGE = {"id": "434375d69916", "nen_tang": "facebook", "ten": "Cậu Vàng Review", "loai": "page", "url": "https://business.facebook.com/latest/home?asset_id=1"}
DICH = {d["id"]: d for d in (YT_CAU_VANG, YT_AM_THUC, FB_PAGE)}


class MucTieuDangTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        goc = Path(tmp.name)
        (goc / "kho").mkdir()
        self.tep = goc / "m1.mp4"
        self.tep.write_bytes(b"x")
        for p in (
            mock.patch.object(lib, "LIBRARY_DIR", goc / "kho"),
            mock.patch.object(lib, "INDEX_FILE", goc / "kho" / "index.json"),
            mock.patch.object(lib, "_index_cache", None),
            mock.patch.object(lib, "LIBRARY_ENABLED", True),
            mock.patch.object(lib, "source_path", side_effect=lambda i, t=None: (str(self.tep), "mp4")),
            mock.patch.object(dang, "_tim_dich", side_effect=lambda i: DICH[i]),
            mock.patch.object(dang, "_can_dang_nhap"),
            mock.patch.object(dang, "_bat_luong_nen"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.don_hang_doi)
        self.don_hang_doi()                    # `_viec` / `_hang` là trạng thái cấp module: việc "đang chờ" của test trước chặn xếp hàng trùng
        lib._save_index([{"id": "m1", "key": "k:m1", "url": "", "rel": "A/m1.mp4", "ext": "mp4", "title": "Video", "added_at": "2026-10-01T00:00:00"}])

    @staticmethod
    def don_hang_doi():
        dang._viec.clear()
        while not dang._hang.empty():
            dang._hang.get_nowait()

    def pub(self):
        return lib.public_item(lib.get_item("m1"))["publish"]

    def test_xep_hang_ghi_noi_dang_da_dinh_cua_tung_nen_tang(self):
        dang.xep_hang("m1", [YT_CAU_VANG["id"], FB_PAGE["id"]])
        self.assertEqual(self.pub()["muc_tieu"], {"youtube": YT_CAU_VANG["id"], "facebook": FB_PAGE["id"]})

    def test_giu_noi_da_dinh_qua_cac_lan_ghi_dau_sau_do(self):
        dang.xep_hang("m1", [YT_CAU_VANG["id"], FB_PAGE["id"]])
        dang._ghi_dang_do("m1", "youtube", dich=YT_CAU_VANG["id"], da_bam=False, thu=1)
        dang._ghi_dau("m1", ["youtube"], YT_CAU_VANG["id"], "youtube", loi="Hết thời gian chờ trang nhập chi tiết video.")   # việc đăng lỗi
        dang._ghi_dau("m1", ["facebook"], FB_PAGE["id"], "facebook", link="https://www.facebook.com/x/videos/1")            # nền tảng kia đăng xong
        dang.danh_dau_da_dang("m1", "youtube")                                                                                # người dùng xác nhận tay
        self.assertEqual(self.pub()["muc_tieu"], {"youtube": YT_CAU_VANG["id"], "facebook": FB_PAGE["id"]})

    def test_ket_qua_anh_bia_giu_qua_cac_lan_ghi_dau(self):
        dang.xep_hang("m1", [YT_CAU_VANG["id"], FB_PAGE["id"]])
        dang._ghi_dau("m1", ["youtube"], YT_CAU_VANG["id"], "youtube", link="https://youtu.be/A", anh_bia="khong_cho")
        dang._ghi_dau("m1", ["facebook"], FB_PAGE["id"], "facebook", link="https://www.facebook.com/x/videos/1", anh_bia="da_dat")
        dang._ghi_dau("m1", ["youtube"], YT_CAU_VANG["id"], "youtube", loi="lỗi lần đăng lại")
        d = self.pub()["dang"]
        self.assertEqual((d["youtube"], d["facebook"]), ({"link": "https://youtu.be/A", "anh_bia": "khong_cho"},
                                                         {"link": "https://www.facebook.com/x/videos/1", "anh_bia": "da_dat"}))

    def test_xep_hang_lai_chi_doi_nen_tang_duoc_nhac_toi(self):
        dang.xep_hang("m1", [YT_CAU_VANG["id"], FB_PAGE["id"]])
        self.don_hang_doi()
        dang.xep_hang("m1", [YT_AM_THUC["id"]], force=True)                    # người dùng chủ động chọn kênh YouTube khác
        self.assertEqual(self.pub()["muc_tieu"], {"youtube": YT_AM_THUC["id"], "facebook": FB_PAGE["id"]})

    def da_dang_youtube(self):
        yt = YT_CAU_VANG["id"]
        lib.set_publish("m1", {"status": "published", "page": yt, "targets": ["youtube"], "via": "browser",
                               "dang": {"youtube": {"link": "https://youtu.be/CU"}}, "muc_tieu": {"youtube": yt}})
        return yt

    def test_dang_lai_noi_da_co_bai_can_force_giu_bai_cu_roi_thay_link_khi_xong(self):
        yt = self.da_dang_youtube()
        self.assertEqual(dang.xep_hang("m1", [yt]), [])                            # không force: đã có bài thì không đăng trùng
        viec = dang.xep_hang("m1", [yt], force=True)                               # nút "Đăng lại" ở nơi đã đăng
        self.assertEqual(len(viec), 1)
        pub = self.pub()
        self.assertEqual(pub["dang"]["youtube"]["link"], "https://youtu.be/CU")    # bài cũ vẫn được ghi nhận trong lúc việc mới còn chờ
        self.assertEqual(pub["status"], "published")
        dang._ghi_dau("m1", ["youtube"], yt, "youtube", link="https://youtu.be/MOI")     # việc đăng lại xong
        self.assertEqual(self.pub()["dang"]["youtube"]["link"], "https://youtu.be/MOI")
        self.assertEqual(self.pub()["muc_tieu"], {"youtube": yt})

    def test_dang_lai_that_bai_van_giu_bai_cu_va_ghi_loi(self):
        yt = self.da_dang_youtube()
        dang.xep_hang("m1", [yt], force=True)
        dang._ghi_dau("m1", ["youtube"], yt, "youtube", loi="Hết thời gian chờ trang nhập chi tiết video.")
        pub = self.pub()
        self.assertEqual(pub["dang"]["youtube"]["link"], "https://youtu.be/CU")    # bài cũ không bị mất vì lần đăng lại lỗi
        self.assertEqual(pub["status"], "error")
        self.assertTrue(pub["error"].startswith("YouTube: "))                      # giao diện lấy dòng này hiện "Lần đăng lại gần nhất lỗi"

    def test_dang_lai_khong_xep_chong_khi_da_co_viec_chay(self):
        yt = self.da_dang_youtube()
        self.assertEqual(len(dang.xep_hang("m1", [yt], force=True)), 1)
        self.assertEqual(dang.xep_hang("m1", [yt], force=True), [])                # bấm hai lần liên tiếp chỉ xếp một việc, không đăng trùng

    def test_loi_dai_cua_bo_dang_duoc_luu_nguyen_ven(self):
        loi = "YouTube: " + "Đã thử chuyển kênh nhưng YouTube vẫn không cho mở kênh này. [Chẩn đoán: " + "x" * 560 + "]"     # dài ~650: trước đây bị cắt ở 300
        lib.set_publish("m1", {"status": "error", "targets": ["youtube"], "via": "browser", "error": loi})
        self.assertEqual(self.pub()["error"], loi)
        lib.set_publish("m1", {"status": "error", "targets": ["youtube"], "via": "browser", "error": "y" * 2000})
        self.assertEqual(len(self.pub()["error"]), 700)                         # vẫn có trần để chỉ mục không phình

    def test_chay_thu_khong_ghi_dau_nen_khong_ghi_noi_da_dinh(self):
        dang.xep_hang("m1", [YT_AM_THUC["id"]], chay_thu=True)
        self.assertIsNone(self.pub())

    def test_dau_cu_khong_co_noi_da_dinh_van_doc_duoc(self):
        lib.set_publish("m1", {"status": "error", "page": YT_CAU_VANG["id"], "targets": ["youtube"], "via": "browser",
                               "dang_do": {"youtube": {"dich": YT_CAU_VANG["id"], "da_bam": False, "thu": 2}}})
        pub = self.pub()
        self.assertEqual(pub["muc_tieu"], {})                                  # giao diện rơi về `dang_do[nền tảng].dich` (kdNoiDinh)
        self.assertEqual(pub["dang_do"]["youtube"]["dich"], YT_CAU_VANG["id"])

    def test_luu_bo_gia_tri_rong_va_gioi_han_so_nen_tang(self):
        lib.set_publish("m1", {"status": "sent", "targets": ["youtube"], "via": "browser",
                               "muc_tieu": {"youtube": "", "": "x", "facebook": "y" * 100, "a": "1", "b": "2", "c": "3", "d": "4"}})
        muc_tieu = self.pub()["muc_tieu"]
        self.assertNotIn("youtube", muc_tieu)                                  # giá trị rỗng bị bỏ
        self.assertNotIn("", muc_tieu)                                         # khoá rỗng bị bỏ
        self.assertEqual(muc_tieu["facebook"], "y" * 40)                       # mã bị cắt ở 40 ký tự
        self.assertLessEqual(len(muc_tieu), 4)


if __name__ == "__main__":
    unittest.main()
