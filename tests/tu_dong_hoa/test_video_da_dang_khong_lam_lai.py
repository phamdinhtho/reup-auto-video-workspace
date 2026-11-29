"""Video gốc có bản dài ĐÃ ĐĂNG thì không bao giờ bị đặt lại / dựng lại (29/11/2026, lỗi thật: bấm "Làm lại" bước Dựng của video đã đăng, vì đổi tuỳ chọn dựng
sau khi đăng, đặt video về "chưa xử lý"; lần chạy sau dựng bản dài thứ hai và việc đăng sẽ đăng nó thành bài trùng). Gồm: `_ban_dai_da_dang`, chọn video
(`_eligible_items`), nút Làm lại (`lam_lai_tu_buoc`), tự đặt lại (`_ung_vien_dat_lai`), khôi phục (`khoi_phuc_video_da_dang`) và cổng Studio (`san_sang`)."""

from types import SimpleNamespace
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.tang.services import san_sang
from backend.tu_dong_hoa.services import quy_trinh as wfs

LINK = "https://youtu.be/abc"


def _goc(ma="g", **them):
    return {"id": ma, "title": "Video gốc", "platform": "Bilibili", "channel": "K", **them}


def _dai(ma="d", nguon="g", **them):
    return {"id": ma, "title": "Bản dài", "added_at": "2026-11-28T03:00:00", "product": {"workflow": "W", "source_id": nguon}, **them}


def _shorts(ma="s", nguon="g", cha="d", **them):
    return {"id": ma, "title": "Shorts", "added_at": "2026-11-29T18:24:51", "product": {"workflow": "W", "source_id": nguon, "kind": "shorts", "cha": cha}, **them}


DA_DANG = {"publish": {"status": "published", "dang": {"youtube": {"link": LINK}}}}


class BanDaiDaDangTest(unittest.TestCase):
    def test_ban_dai_co_link_hoac_hoan_thanh_la_da_dang(self):
        self.assertEqual([p["id"] for p in wfs._ban_dai_da_dang([_dai(**DA_DANG)])], ["d"])
        self.assertEqual([p["id"] for p in wfs._ban_dai_da_dang([_dai(completed=True)])], ["d"])

    def test_shorts_da_dang_hay_ban_dai_moi_gui_chua_tinh(self):
        self.assertEqual(wfs._ban_dai_da_dang([_shorts(**DA_DANG)]), [])
        self.assertEqual(wfs._ban_dai_da_dang([_dai(publish={"status": "sent", "dang": {}})]), [])
        self.assertEqual(wfs._ban_dai_da_dang([_dai()]), [])

    def test_thong_tin_ban_dai_moi_nhat(self):
        moi = _dai("d2", added_at="2026-11-29T00:00:00", **DA_DANG)
        self.assertEqual(wfs.ban_dai_da_dang("g", [_dai(completed=True), moi]), {"id": "d2", "link": LINK, "nen_tang": "youtube", "da_hoan_thanh": False})
        self.assertIsNone(wfs.ban_dai_da_dang("g", [_dai()]))


class KhongChonLaiTest(unittest.TestCase):
    def test_video_goc_da_dang_khong_vao_hang_xu_ly_du_mat_dau_quy_trinh(self):
        snap = [(_goc("g"), {"flow": None}), (_goc("h"), {"flow": None})]
        with mock.patch.object(wfs, "_snapshot", return_value=snap), \
                mock.patch.object(wfs, "_product_map", return_value={"g": [_dai(**DA_DANG)], "h": [_dai("e", "h")]}):
            self.assertEqual([i["id"] for i in wfs._eligible_items([])], ["h"])

    def test_tu_dat_lai_bo_qua_video_da_dang(self):
        snap = [(_goc("g"), {"flow": {"status": "done"}})]
        pm = {"g": [_dai(completed=True), _dai("d2")]}                      # có cả bản dài chưa đăng (bản dựng lại) vẫn không đặt lại
        with mock.patch.object(wfs, "_buoc_thieu", return_value=["render"]) as bt, mock.patch.object(wfs, "_matches", return_value=True):
            self.assertEqual(wfs._ung_vien_dat_lai(snap, pm, [], [], SimpleNamespace(save_product=True), None), [])
        bt.assert_not_called()


class NutLamLaiTest(unittest.TestCase):
    def _lam_lai(self, key, item, products):
        with mock.patch.object(wfs.lib, "get_item", return_value=item), mock.patch.object(wfs, "_product_map", return_value={item["id"]: products}), \
                mock.patch.object(wfs, "_nang_chu_ky_cua_muc"), mock.patch.object(wfs.quy_trinh_chuan, "invalidate", return_value=[key]) as inv, \
                mock.patch.object(wfs.lib, "set_flow") as sf, mock.patch.object(wfs.lib, "bu_buoc_xoa"), \
                mock.patch.object(wfs.lib, "public_item", return_value={"missing": False}):
            try:
                return wfs.lam_lai_tu_buoc(item["id"], key), inv, sf
            except HTTPException as e:
                return e, inv, sf

    def test_lam_lai_buoc_dung_cua_video_da_dang_bi_tu_choi(self):
        for key in ("render", "edit", "translate", "product"):
            kq, inv, sf = self._lam_lai(key, _goc(flow={"status": "done"}), [_dai(**DA_DANG)])
            self.assertIsInstance(kq, HTTPException)
            self.assertEqual(kq.status_code, 409)
            self.assertIn("đã đăng lên YouTube (" + LINK + ")", kq.detail)
            inv.assert_not_called()
            sf.assert_not_called()

    def test_video_chua_dang_van_lam_lai_nhu_cu(self):
        kq, inv, sf = self._lam_lai("render", _goc(flow={"status": "done"}), [_dai()])
        self.assertEqual(kq, {"dropped": ["render"], "tai_cho": False})
        sf.assert_called_once_with("g", None)

    def test_lam_lai_shorts_cua_video_da_dang_van_duoc_ke_ca_khi_bi_dat_ve_chua_xu_ly(self):
        kq, inv, sf = self._lam_lai("shorts", _goc(), [_dai(**DA_DANG), _shorts()])
        self.assertEqual(kq, {"dropped": ["shorts"], "tai_cho": True})
        sf.assert_not_called()

    def test_shorts_bao_dung_ly_do(self):
        kq, _, _ = self._lam_lai("shorts", _goc(archived={"at": "x"}), [])
        self.assertIn("đã được dọn khỏi Kho", kq.detail)
        kq, _, _ = self._lam_lai("shorts", _goc(), [])
        self.assertIn("không còn file", kq.detail)
        kq, _, _ = self._lam_lai("shorts", _goc(), [_dai()])                 # chưa đăng, video gốc đang chờ xử lý lại
        self.assertIn("đang chờ xử lý lại", kq.detail)


class KhoiPhucTest(unittest.TestCase):
    def test_video_da_dang_bi_dat_lai_ve_xong_giu_chi_tiet_buoc_con_ban_ghi(self):
        goc = _goc(stages={"shorts": {"status": "success", "sig": "cu", "at": "2026-11-29T18:24:51", "steps": [{"name": "Cắt bản Shorts", "status": "done"}]}})
        mo_ta = [{"key": "download", "state": chuan.DONE}, {"key": "render", "state": chuan.PENDING}, {"key": "product", "state": chuan.PENDING},
                 {"key": "shorts", "state": chuan.STALE}, {"key": "fbngan", "state": chuan.PENDING}, {"key": "publish", "state": chuan.PENDING}]
        sigs = {"download": "1", "render": "2", "product": "3", "shorts": "4", "fbngan": "5", "publish": "6"}
        with mock.patch.object(wfs, "_snapshot", return_value=[(goc, {"flow": None})]), \
                mock.patch.object(wfs, "_product_map", return_value={"g": [_dai(**DA_DANG), _shorts()]}), \
                mock.patch.object(wfs, "lookup", return_value={"name": "W", "options": {}}), mock.patch.object(wfs, "WorkflowOptions"), \
                mock.patch.object(wfs, "signature_options", return_value={}), mock.patch.object(wfs.quy_trinh_chuan, "signatures", return_value=sigs), \
                mock.patch.object(wfs.quy_trinh_chuan, "describe", return_value=mo_ta), mock.patch.object(wfs.quy_trinh_chuan, "record") as rec, \
                mock.patch.object(wfs.lib, "set_flow") as sf, mock.patch.object(wfs.lib, "bu_buoc_xoa"), mock.patch.object(wfs.lib, "danh_dau_phu") as cha:
            self.assertEqual(wfs.khoi_phuc_video_da_dang(), ["g"])
        sf.assert_called_once_with("g", "done", by="W")
        ghi = rec.call_args[0][1]
        self.assertEqual(sorted(ghi), ["product", "render", "shorts"])         # không có bản Facebook thì không ghi fbngan; publish không bao giờ
        self.assertEqual(ghi["shorts"]["sig"], "4")
        self.assertEqual(ghi["shorts"]["steps"], [{"name": "Cắt bản Shorts", "status": "done"}])   # bản ghi thật giữ nguyên, chỉ ký lại
        self.assertEqual(ghi["render"]["status"], "success")
        self.assertIn("đã đăng", ghi["render"]["steps"][0]["detail"])
        cha.assert_not_called()

    def test_khong_dung_video_chua_dang_hay_dang_xu_ly(self):
        snap = [(_goc("g"), {"flow": None}), (_goc("h"), {"flow": {"status": "running"}})]
        with mock.patch.object(wfs, "_snapshot", return_value=snap), \
                mock.patch.object(wfs, "_product_map", return_value={"g": [_dai()], "h": [_dai("e", "h", **DA_DANG)]}), \
                mock.patch.object(wfs.lib, "set_flow") as sf:
            self.assertEqual(wfs.khoi_phuc_video_da_dang(), [])
        sf.assert_not_called()

    def test_shorts_tro_toi_ban_dai_da_xoa_thi_tro_lai_ban_da_dang(self):
        with mock.patch.object(wfs, "_snapshot", return_value=[(_goc(), {"flow": {"status": "done"}})]), \
                mock.patch.object(wfs, "_product_map", return_value={"g": [_dai(**DA_DANG), _shorts(cha="da_xoa")]}), \
                mock.patch.object(wfs.lib, "danh_dau_phu") as cha:
            wfs.khoi_phuc_video_da_dang()
        cha.assert_called_once_with("s", "shorts", "d")


class CongStudioTest(unittest.TestCase):
    MO_TA = [{"key": "download", "label": "Tải về Kho", "state": chuan.DONE}, {"key": "render", "label": "Dựng video", "state": chuan.STALE},
             {"key": "product", "label": "Lưu thành phẩm vào Kho", "state": chuan.PENDING}, {"key": "shorts", "label": "Cắt bản Shorts", "state": chuan.STALE}]

    def _dg(self, san_pham, flow=None):
        with mock.patch.object(san_sang, "_tuy_chon", return_value=({}, "W")), mock.patch.object(chuan, "describe", return_value=[dict(b) for b in self.MO_TA]):
            return san_sang.danh_gia_nguon(_goc(flow=flow), san_pham=san_pham, chi_tiet=False)

    def test_video_da_dang_khong_con_bi_chan_boi_buoc_cua_video(self):
        dg = self._dg([_dai(**DA_DANG), _shorts()])
        self.assertEqual(dg["ly_do"], [])
        self.assertEqual(dg["ban_dai_da_dang"]["id"], "d")
        self.assertEqual((dg["xong"], dg["thieu"]), (dg["tong"], 0))
        self.assertTrue(all(b.get("da_dang") for b in dg["buoc"] if b["key"] in ("render", "product")))

    def test_video_da_dang_chi_con_nut_lam_lai_ban_phu(self):
        nhom = [{"key": "render", "lam_lai": [{"key": "render"}]}, {"key": "shorts", "lam_lai": [{"key": "shorts"}]}, {"key": "x"}]
        self.assertEqual([[x["key"] for x in g["lam_lai"]] for g in san_sang._bo_lam_lai_da_dang(nhom)], [[], ["shorts"], []])

    def test_ban_phu_da_co_chi_can_lam_lai_vi_buoc_truoc_thi_tinh_xong(self):
        self.MO_TA = [dict(b) for b in self.MO_TA]
        self.MO_TA[3] = {**self.MO_TA[3], "stale_why": "buoc_truoc", "stale_by": "Lưu thành phẩm vào Kho"}
        dg = self._dg([_dai(**DA_DANG), _shorts()])
        self.assertEqual(next(b for b in dg["buoc"] if b["key"] == "shorts")["state"], chuan.DONE)
        dg = self._dg([_dai(**DA_DANG)])                                   # chưa có bản Shorts: vẫn là "cần làm"
        self.assertEqual(next(b for b in dg["buoc"] if b["key"] == "shorts")["state"], chuan.STALE)

    def test_video_chua_dang_van_chan_nhu_cu(self):
        dg = self._dg([_dai()])
        self.assertTrue(any("Video gốc chưa xử lý" in x for x in dg["ly_do"]))
        self.assertTrue(any("Dựng video" in x for x in dg["ly_do"]))
        self.assertIsNone(dg["ban_dai_da_dang"])

    def test_ban_dai_thu_hai_cua_video_da_dang_bi_chan_duyet_tay_moi_mo(self):
        bd = wfs.ban_dai_da_dang("g", [_dai(**DA_DANG)])
        with mock.patch.object(san_sang.kho, "public_item", return_value={"missing": False}):
            lai = san_sang._thanh_pham(_dai("d2"), [], bd)
            self.assertFalse(lai["san_sang"])
            self.assertIn("bài TRÙNG", lai["ly_do"][0])
            self.assertTrue(san_sang._thanh_pham(_dai("d2", studio_duyet={"at": "x"}), [], bd)["san_sang"])
            self.assertTrue(san_sang._thanh_pham(_shorts(), [], bd)["san_sang"])         # Shorts của video đã đăng đi đăng bình thường
            self.assertTrue(san_sang._thanh_pham(_dai(**DA_DANG), [], bd)["san_sang"])


if __name__ == "__main__":
    unittest.main()
