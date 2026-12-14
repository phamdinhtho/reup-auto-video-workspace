"""Gợi ý dọn Kho (kho_video/services/don_kho.py) và dọn file gốc giữ hồ sơ."""

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.routes import kho as cac_tuyen_kho
from backend.kho_video.models.kho import LibraryCleanup, LibraryExclude
from backend.kho_video.services import don_kho
from backend.kho_video.services import kho
from backend.shared.tac_vu import co_so_tac_vu

DA_XONG = {"status": "done", "job_id": None, "langs": [], "error": None, "at": "2026-10-10T10:00:00", "by": "A", "attempts": 1}


class CaDonKho(unittest.TestCase):
    def setUp(self):
        self._thu_muc_tam = tempfile.TemporaryDirectory()
        self.root = Path(self._thu_muc_tam.name) / "kho"
        self._ban_va = [mock.patch.object(kho, "LIBRARY_DIR", self.root), mock.patch.object(kho, "INDEX_FILE", self.root / "index.json"),
                        mock.patch.object(kho, "_index_cache", None)]
        for ban_va in self._ban_va:
            ban_va.start()
        self.root.mkdir(parents=True)
        cac_muc = []
        # s1: xong + thành phẩm đã đăng -> ứng viên chính; có file tiếng riêng và thư mục tiếng đã đọc
        cac_muc.append(self.video_nguon("s1", "Bilibili/K/s1.mp4", 1000, audio="Bilibili/K/s1.m4a", kich_thuoc_tieng=200, co_ban_doc=True))
        cac_muc.append(self.thanh_pham("p1", "s1", {"status": "published"}))
        # s2: xong + thành phẩm chưa đăng -> chỉ khi chọn gồm cả chưa đăng
        cac_muc.append(self.video_nguon("s2", "Bilibili/K/s2.mp4", 500))
        cac_muc.append(self.thanh_pham("p2", "s2", None))
        # s3: chưa xử lý, s4: xong nhưng không có thành phẩm, s5: thành phẩm đã mất file
        cac_muc.append(self.video_nguon("s3", "Bilibili/K/s3.mp4", 300, quy_trinh=None))
        cac_muc.append(self.video_nguon("s4", "Bilibili/K/s4.mp4", 300))
        cac_muc.append(self.video_nguon("s5", "Bilibili/K/s5.mp4", 300))
        cac_muc.append(self.thanh_pham("p5", "s5", {"status": "published"}, co_file=False))
        # s6: một thành phẩm đã đăng, một chưa -> chưa phải "đã đăng xong"
        cac_muc.append(self.video_nguon("s6", "Bilibili/K/s6.mp4", 400))
        cac_muc.append(self.thanh_pham("p6a", "s6", {"status": "published"}))
        cac_muc.append(self.thanh_pham("p6b", "s6", {"status": "sent"}))
        kho._save_index(cac_muc)

    def tearDown(self):
        for ban_va in reversed(self._ban_va):
            ban_va.stop()
        self._thu_muc_tam.cleanup()

    def _ghi_file(self, duong_dan_tuong_doi, kich_thuoc):
        duong_dan = self.root / duong_dan_tuong_doi
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        duong_dan.write_bytes(b"x" * kich_thuoc)

    def video_nguon(self, ma, duong_dan_tuong_doi, kich_thuoc, quy_trinh=DA_XONG, audio=None, kich_thuoc_tieng=0, co_ban_doc=False):
        self._ghi_file(duong_dan_tuong_doi, kich_thuoc)
        lien_ket = f"https://www.bilibili.com/video/BV{ma}"
        muc = {"id": ma, "key": kho.video_key(lien_ket), "url": lien_ket, "title": f"Video {ma}", "platform": "Bilibili",
               "channel": "K", "rel": duong_dan_tuong_doi, "ext": "mp4", "size": kich_thuoc, "added_at": "2026-10-01T10:00:00", "flow": quy_trinh}
        if audio:
            self._ghi_file(audio, kich_thuoc_tieng)
            muc.update(audio_rel=audio, audio_ext="m4a")
        if co_ban_doc:
            self._ghi_file("Bilibili/K/s1.voice/vi.mp3", 50)
            muc["voice_rel"] = "Bilibili/K/s1.voice"
        return muc

    def thanh_pham(self, ma, ma_nguon, trang_thai_gui, co_file=True):
        duong_dan_tuong_doi = f"AutoReup/Thanh pham A/{ma}.mp4"
        if co_file:
            self._ghi_file(duong_dan_tuong_doi, 100)
        muc = {"id": ma, "key": f"local:{ma}", "url": "", "title": f"Thành phẩm {ma}", "platform": kho.PRODUCT_PLATFORM, "rel": duong_dan_tuong_doi, "ext": "mp4",
               "size": 100, "added_at": "2026-10-02T10:00:00", "flow": DA_XONG, "product": {"workflow": "A", "source_id": ma_nguon}}
        if trang_thai_gui:
            muc["publish"] = {"status": trang_thai_gui["status"]}
        return muc

    def ma_ung_vien(self, **tuy_chon):
        return [ung_vien["id"] for ung_vien in don_kho.ung_vien_de_don(kho.list_items(), **tuy_chon)["items"]]


class UngVienDonTest(CaDonKho):
    def test_mac_dinh_chi_lay_video_da_dang_xong(self):
        self.assertEqual(self.ma_ung_vien(), ["s1"])

    def test_tuy_chon_bao_gom_video_chua_dang(self):
        self.assertEqual(sorted(self.ma_ung_vien(gom_ca_chua_dang=True)), ["s1", "s2", "s6"])
        cac_ung_vien = {ung_vien["id"]: ung_vien for ung_vien in don_kho.ung_vien_de_don(kho.list_items(), True)["items"]}
        self.assertTrue(cac_ung_vien["s1"]["posted"])
        self.assertFalse(cac_ung_vien["s2"]["posted"])
        self.assertEqual(cac_ung_vien["s6"]["reason"], don_kho.LY_DO_CHUA_DANG)

    def test_dung_luong_tinh_ca_video_va_file_tieng_rieng(self):
        ket_qua = don_kho.ung_vien_de_don(kho.list_items())
        self.assertEqual(ket_qua["items"][0]["size"], 1200)
        self.assertEqual((ket_qua["count"], ket_qua["bytes"]), (1, 1200))

    def test_thanh_pham_khong_bao_gio_la_ung_vien(self):
        self.assertFalse({"p1", "p2", "p6a"} & set(self.ma_ung_vien(gom_ca_chua_dang=True)))


class DonKhoTest(CaDonKho):
    def test_don_file_nhung_giu_ho_so_de_chong_trung(self):
        dung_luong_da_giai_phong = kho.archive_item("s1", "Đã đăng xong")
        self.assertEqual(dung_luong_da_giai_phong, 1000 + 200 + 50)
        muc = kho.get_item("s1")
        self.assertTrue(muc["archived"]["freed"] and muc["archived"]["reason"] == "Đã đăng xong")
        self.assertEqual(muc["size"], 0)
        self.assertFalse((self.root / "Bilibili/K/s1.mp4").exists())
        self.assertFalse((self.root / "Bilibili/K/s1.voice").exists())
        muc_cong_khai = kho.public_item(muc)
        self.assertTrue(muc_cong_khai["archived"] and muc_cong_khai["missing"])
        # Quét kênh sau vẫn thấy video này: không tải lại, không xử lý trùng
        self.assertEqual(kho.find_by_key(kho.video_key("https://www.bilibili.com/video/BVs1"))["id"], "s1")
        self.assertEqual(kho.check_urls(["https://www.bilibili.com/video/BVs1"]), {"https://www.bilibili.com/video/BVs1": "s1"})
        self.assertIsNone(kho.archive_item("s1"))
        self.assertEqual(kho.usage()["bytes"], sum(muc.get("size") or 0 for muc in kho.list_items()))

    def test_muc_da_don_khong_con_la_ung_vien(self):
        kho.archive_item("s1")
        self.assertEqual(self.ma_ung_vien(), [])

    def test_thanh_pham_con_nguyen_sau_khi_don_video_nguon(self):
        kho.archive_item("s1")
        self.assertTrue((self.root / "AutoReup/Thanh pham A/p1.mp4").is_file())

    def test_service_kiem_tra_lai_ung_vien_tren_may_chu(self):
        ket_qua = don_kho.don_file_goc(["s1", "s3", "s4", "khong-co", "s1"])
        self.assertEqual((ket_qua["archived"], ket_qua["freed"]), (1, 1250))
        self.assertEqual(sorted(ket_qua["skipped"]), ["khong-co", "s3", "s4"])
        self.assertTrue((self.root / "Bilibili/K/s3.mp4").is_file())
        self.assertTrue((self.root / "Bilibili/K/s4.mp4").is_file())
        khong_don = don_kho.don_file_goc(["s2"])
        self.assertEqual((khong_don["archived"], khong_don["skipped"]), (0, ["s2"]))
        da_don = don_kho.don_file_goc(["s2"], gom_ca_chua_dang=True)
        self.assertEqual(da_don["archived"], 1)


class RouteTest(CaDonKho):
    def test_route_liet_ke_va_don_kho(self):
        danh_sach = asyncio.run(cac_tuyen_kho.liet_ke_ung_vien_don_kho(False))
        self.assertEqual([ung_vien["id"] for ung_vien in danh_sach["items"]], ["s1"])
        ket_qua = asyncio.run(cac_tuyen_kho.don_cac_muc_kho(LibraryCleanup(item_ids=["s1"])))
        self.assertEqual(ket_qua["archived"], 1)
        self.assertEqual(asyncio.run(cac_tuyen_kho.liet_ke_ung_vien_don_kho(False))["count"], 0)


class LoaiBoTest(unittest.TestCase):
    """Video đã loại bỏ: tác vụ lồng tiếng còn lại sang tab Dọn dẹp (14/12/2026)."""

    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.goc = Path(tam.name)
        self.tac_vu = {}
        for va in (mock.patch.object(kho, "LIBRARY_DIR", self.goc / "kho"), mock.patch.object(kho, "INDEX_FILE", self.goc / "kho" / "index.json"),
                   mock.patch.object(kho, "_index_cache", None), mock.patch.object(co_so_tac_vu, "THU_MUC_BIEN_TAP", self.goc),
                   mock.patch.object(co_so_tac_vu, "_cac_tac_vu", self.tac_vu), mock.patch.object(co_so_tac_vu.thung_rac, "THUNG", self.goc / "thung-rac")):
            va.start()
            self.addCleanup(va.stop)
        (self.goc / "kho").mkdir()
        kho._save_index([{"id": i, "key": "k" + i, "title": "Phim " + i, "platform": "YouTube", "channel": "K", "rel": i + ".mp4", "flow": {"status": "paused", "job_id": "j" + i}} for i in "abc"])
        self.them("ja1", "a", "paused", 100)
        self.them("ja2", "a", "done", 50)
        self.them("ja3", "a", "running", 70)
        self.them("jb", "b", "done", 30)
        self.them("jx", None, "paused", 10)

    def them(self, ma, video, tt, co):
        d = self.goc / "jobs" / ma
        d.mkdir(parents=True)
        (d / "out.mp4").write_bytes(b"x" * co)
        self.tac_vu[ma] = {"id": ma, "kind": "dub", "status": tt, "dir": d, "meta": {"libId": video} if video else None}

    def test_loai_bo_thi_hien_o_don_dep_roi_don(self):
        self.assertEqual(don_kho.ung_vien_loai_bo(kho.list_items())["items"], [])
        kq = asyncio.run(cac_tuyen_kho.loai_bo_cac_muc(LibraryExclude(item_ids=["a", "c"])))
        self.assertEqual((kq["excluded"], kq["con_lai"]), (2, {"count": 1, "bytes": 150}), "video c không có tác vụ nào")
        ds = asyncio.run(cac_tuyen_kho.liet_ke_don_loai_bo())
        self.assertEqual([(u["id"], u["title"], u["size"], sorted(t["id"] for t in u["jobs"])) for u in ds["items"]], [("a", "Phim a", 150, ["ja1", "ja2"])])
        kq = asyncio.run(cac_tuyen_kho.don_cac_muc_loai_bo(LibraryExclude(item_ids=["a", "b", "c"])))
        self.assertEqual(kq, {"cleaned": 1, "jobs": 2, "freed": 150, "skipped": ["b", "c"]}, "video không bị loại bỏ thì không đụng")
        self.assertEqual(sorted(self.tac_vu), ["ja3", "jb", "jx"], "tác vụ đang chạy, của video khác, không rõ video: giữ")
        self.assertFalse((self.goc / "jobs" / "ja1").exists())
        self.assertTrue((self.goc / "jobs" / "jb" / "out.mp4").exists())
        self.assertTrue(kho.get_item("a")["excluded"], "hồ sơ link vẫn giữ")


if __name__ == "__main__":
    unittest.main()
