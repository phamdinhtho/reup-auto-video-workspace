"""Vùng che theo vật thể lưu RIÊNG cho từng video trong Kho (giai đoạn 2): kho.set_track_regions, các route /api/library/{id}/track-regions,
quy_trinh.effective_options / signature_options và chỉnh sửa tự động của quy trình (long_tieng._auto_edit, quy_trinh._process_original) dùng chúng.
Kho tạm và video thử dựng bằng ffmpeg; không đụng dữ liệu thật."""

import asyncio
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.models.chinh_sua import EditRegion
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.kho_video.models.kho import LibraryTrackRegions
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.kho_video.routes import kho as route
from backend.dung_video.services import che_vung_dong, quy_trinh_chuan
from backend.giong_noi.services import long_tieng
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh
from tests.kho_video.test_kho_loai_bo import DungKho
from tests.dung_video import test_theo_vat_the as T

CO_MAY = T.cv2 is not None and T.CO_FFMPEG


def vung_theo_dau_vet(thuc, mode="blur", **kw) -> dict:
    track = [[i / T.FPS, *T.chuan(h)] for i, h in enumerate(thuc)]
    x, y, w, h = T.chuan(thuc[0])
    return EditRegion(x=x, y=y, w=w, h=h, mode=mode, track=track, **kw).model_dump()


def vung_tinh(mode="box", x=0.0) -> EditRegion:
    return EditRegion(x=x, y=0.0, w=0.1, h=0.1, mode=mode)


class GhepVaoTuyChonTest(unittest.TestCase):
    """quy_trinh.effective_options: vùng riêng của video đứng trước, chỉ khi quy trình bật chỉnh sửa tự động, tối đa 6."""

    def _opts(self, **ae):
        return WorkflowOptions(langs=["vi"], auto_edit=AutoEdit(**ae) if ae is not None else None)

    def _item(self, n=1):
        return {"id": "s1", "track_regions": [EditRegion(x=0.1 * i, y=0.1, w=0.1, h=0.1, mode="inpaint", track=[[0, 0.1 * i, 0.1, 0.1, 0.1], [1, 0.1 * i, 0.2, 0.1, 0.1]]).model_dump() for i in range(n)]}

    def test_ghep_dung_thu_tu_va_giu_vung_cua_quy_trinh(self):
        opts = self._opts(regions=[vung_tinh("blur", 0.5), vung_tinh("box", 0.6)])
        eff = quy_trinh.effective_options(self._item(2), opts)
        self.assertEqual([r.mode for r in eff.auto_edit.regions], ["inpaint", "inpaint", "blur", "box"])      # vùng riêng của video đứng trước
        self.assertEqual(len(opts.auto_edit.regions), 2)                                                    # tuỳ chọn gốc không bị sửa tại chỗ

    def test_toi_da_sau_vung_uu_tien_vung_rieng(self):
        opts = self._opts(regions=[vung_tinh("blur", 0.1 * i) for i in range(5)])
        eff = quy_trinh.effective_options(self._item(4), opts)
        self.assertEqual(len(eff.auto_edit.regions), 6)
        self.assertEqual([bool(r.track) for r in eff.auto_edit.regions], [True] * 4 + [False] * 2)

    def test_khong_bat_chinh_sua_tu_dong_thi_khong_tu_bat(self):
        eff = quy_trinh.effective_options(self._item(2), WorkflowOptions(langs=["vi"]))
        self.assertIsNone(eff.auto_edit)

    def test_video_khong_co_vung_rieng_thi_giu_nguyen_doi_tuong(self):
        opts = self._opts()
        self.assertIs(quy_trinh.effective_options({"id": "s1"}, opts), opts)
        self.assertIs(quy_trinh.effective_options({"id": "s1", "track_regions": []}, opts), opts)

    def test_du_lieu_cu_sai_dang_bi_bo_qua_khong_lam_hong_viec_chay(self):
        opts = self._opts()
        eff = quy_trinh.effective_options({"id": "s1", "track_regions": [{"x": "hỏng"}]}, opts)
        self.assertEqual(eff.auto_edit.regions, [])

    def test_chu_ky_cong_doan_chinh_sua_doi_khi_vung_rieng_doi(self):
        opts = self._opts()
        item = {"id": "s1", "size": 100, "duration": 5, "key": "k"}
        truoc = quy_trinh_chuan.signatures(item, quy_trinh.signature_options(item, opts))["edit"]
        item2 = {**item, **self._item(1)}
        sau = quy_trinh_chuan.signatures(item2, quy_trinh.signature_options(item2, opts))["edit"]
        item3 = {**item, **self._item(2)}
        sau2 = quy_trinh_chuan.signatures(item3, quy_trinh.signature_options(item3, opts))["edit"]
        self.assertNotEqual(truoc, sau)
        self.assertNotEqual(sau, sau2)


class LuuTrongKhoTest(DungKho, unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"), mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()
        lib._save_index([self._source("s1")])
        self.vung = [vung_theo_dau_vet([(10 * i, 20, 80, 60) for i in range(30)])]

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_luu_doc_lai_xoa_va_dem_so_vung(self):
        self.assertEqual(lib.public_item(lib.get_item("s1"))["track_regions"], 0)
        self.assertTrue(lib.set_track_regions("s1", self.vung))
        self.assertEqual(lib.public_item(lib.get_item("s1"))["track_regions"], 1)
        self.assertEqual(lib.get_item("s1")["track_regions"][0]["mode"], "blur")
        self.assertTrue(lib.set_track_regions("s1", []))
        self.assertNotIn("track_regions", lib.get_item("s1"))
        self.assertTrue(lib.set_track_regions("s1", None))                                   # xoá khi chưa có: không lỗi
        self.assertFalse(lib.set_track_regions("khong-co", self.vung))

    def test_toi_da_sau_vung(self):
        lib.set_track_regions("s1", self.vung * 9)
        self.assertEqual(len(lib.get_item("s1")["track_regions"]), lib.TRACK_REGIONS_MAX)

    def test_route_luu_doc_xoa(self):
        body = LibraryTrackRegions(regions=[EditRegion(**self.vung[0])])
        self.assertEqual(asyncio.run(route.api_library_track_regions_save("s1", body)), {"ok": True, "count": 1})
        self.assertEqual(len(asyncio.run(route.api_library_track_regions("s1"))["regions"]), 1)
        asyncio.run(route.api_library_track_regions_save("s1", LibraryTrackRegions(regions=[])))
        self.assertEqual(asyncio.run(route.api_library_track_regions("s1"))["regions"], [])

    def test_route_tu_choi_vung_khong_theo_doi_video_dang_chay_va_ma_la(self):
        tinh = LibraryTrackRegions(regions=[vung_tinh()])
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(route.api_library_track_regions_save("s1", tinh))
        self.assertEqual(ctx.exception.status_code, 400)
        for kwargs, ma in (({"flow": {"status": "running", "job_id": "j"}}, 409),):
            lib._save_index([self._source("s1", **kwargs)])
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(route.api_library_track_regions_save("s1", LibraryTrackRegions(regions=[EditRegion(**self.vung[0])])))
            self.assertEqual(ctx.exception.status_code, ma)
        for ham, args in ((route.api_library_track_regions, ("khong-co",)), (route.api_library_track_regions_save, ("khong-co", LibraryTrackRegions(regions=[])))):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(ham(*args))
            self.assertEqual(ctx.exception.status_code, 404)

    def test_mo_hinh_gioi_han_sau_vung(self):
        with self.assertRaises(Exception):
            LibraryTrackRegions(regions=[EditRegion(**self.vung[0])] * 7)


@unittest.skipUnless(CO_MAY, "cần opencv, numpy và ffmpeg")
class ChinhSuaTuDongDungVungRiengTest(DungKho, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._vtmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.nguon = Path(cls._vtmp.name) / "nguon.mp4"
        cls.thuc = T.tao_video(cls.nguon, "di_chuyen", am_thanh=True)

    @classmethod
    def tearDownClass(cls):
        cls._vtmp.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name) / "kho"
        (self.root / "YouTube" / "Kenh").mkdir(parents=True)
        self.edit = Path(self._tmp.name) / "edit"
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"), mock.patch.object(lib, "_index_cache", None),
                         mock.patch.object(quy_trinh, "THU_MUC_BIEN_TAP", self.edit)]
        for p in self._patches:
            p.start()
        shutil.copyfile(self.nguon, self.root / "YouTube" / "Kenh" / "s1.mp4")
        item = self._source("s1", title="Video thử", duration=4.0)
        item.pop("audio_rel", None), item.pop("audio_ext", None)
        for k in ("cues_rel", "tr_rel", "scan_rel", "srt_rel", "thumb_vi_rel", "voice_rel", "stages", "edit"):
            item.pop(k, None)
        (self.root / "YouTube" / "Kenh" / "s1.mp4").write_bytes(self.nguon.read_bytes())
        lib._save_index([item])
        self.job_dir = Path(self._tmp.name) / "job"
        self.job_dir.mkdir()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _net(self, mp4, giay):
        x, y, w, h = self.thuc[int(giay * T.FPS)]
        a = T.khung_tai(mp4, giay)[y:y + h, x:x + w].astype("int16")
        return float(abs(a[:, 1:] - a[:, :-1]).mean())

    def test_auto_edit_che_dung_cho_voi_vung_theo_vat_the(self):
        cfg = AutoEdit(regions=[EditRegion(**vung_theo_dau_vet(self.thuc, "blur"))])
        files: dict = {}
        job = {"cancel": False}
        note = long_tieng._auto_edit(job, self.job_dir, cfg, self.nguon, "thu", files)
        self.assertIsNone(note)
        ra = Path(files["video-edited"][0])
        for giay in (0.5, 2.0, 3.5):
            self.assertGreater(self._net_nguon(giay), 5, "video gốc phải có nét ở vật thể")
            self.assertLess(self._net(ra, giay), 2.0, f"giây {giay}: vật thể chưa bị xoá (lấp từ viền)")
        self.assertTrue(co_audio(ra))

    def _net_nguon(self, giay):
        return self._net(self.nguon, giay)

    def test_loi_o_buoc_che_giu_ban_dung_va_bao_loi_khong_lam_hong_tac_vu(self):
        cfg = AutoEdit(regions=[EditRegion(**vung_theo_dau_vet(self.thuc, "box"))])
        files: dict = {}
        with mock.patch.object(che_vung_dong, "ap_dung", side_effect=RuntimeError("hỏng giả")):
            note = long_tieng._auto_edit({"cancel": False}, self.job_dir, cfg, self.nguon, "thu", files)
        self.assertIn("hỏng giả", note)
        self.assertNotIn("video-edited", files)

    def test_huy_giua_buoc_che_van_la_huy(self):
        cfg = AutoEdit(regions=[EditRegion(**vung_theo_dau_vet(self.thuc, "box"))])
        job = {"cancel": False}

        def huy_roi_ngat(*a, **k):
            job["cancel"] = True
            raise RuntimeError("Đã huỷ")

        with mock.patch.object(che_vung_dong, "ap_dung", side_effect=huy_roi_ngat), self.assertRaises(RuntimeError):
            long_tieng._auto_edit(job, self.job_dir, cfg, self.nguon, "thu", {})

    def test_giu_video_goc_tu_kho_dung_vung_rieng_cua_video_va_khong_dung_khi_chua_bat_chinh_sua_tu_dong(self):
        lib.set_track_regions("s1", [vung_theo_dau_vet(self.thuc, "blur")])
        fresh = lib.get_item("s1")
        for bat, ky_vong_mo in ((True, True), (False, False)):
            opts = WorkflowOptions(langs=["vi"], mode="original", save_product=True, auto_edit=AutoEdit() if bat else None)
            st: dict = {}
            quy_trinh._process_original(fresh, opts, "Quy trình thử", st, {"cancel": False})
            self.assertEqual(st.get("product_id") is not None, True, st)
            sp = lib.get_item(st["product_id"])
            ra = self.root / sp["rel"]
            net = self._net(ra, 2.0)
            self.assertEqual(net < 2.0, ky_vong_mo, f"auto_edit={bat}: độ nét {net:.1f}")


def co_audio(mp4) -> bool:
    from backend.shared.tac_vu import co_so_tac_vu
    return bool(co_so_tac_vu._do_file(str(mp4)).get("has_audio"))


if __name__ == "__main__":
    unittest.main()
