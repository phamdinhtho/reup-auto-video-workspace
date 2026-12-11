"""Hàng chờ đăng của từng việc `dang_thanh_pham` (28/11/2026, người dùng: "giống như quy trình thì studio cũng cần có hàng chờ cho từng lịch"):
thứ tự xếp tay lưu riêng theo mã việc, việc đăng dùng đúng thứ tự đó khi chạy, hàng chờ cho biết thành phẩm nào lần tới sẽ đăng và vì sao cái khác chưa."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.services import kho
from backend.tang.services import tang_studio as ts
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang

VIEC = {"id": "v1", "loai": "dang_thanh_pham", "tham_so": {"dich_ids": ["yt", "fb"], "limit": 2, "nhan_ai": False, "quy_trinh": "Q"}}
DICH = [{"id": "yt", "nen_tang": "youtube", "ten": "Kênh A"}, {"id": "fb", "nen_tang": "facebook", "ten": "Page B"}]


def muc(ma, ngay, phu=None):
    return {"id": ma, "title": f"Video {ma}", "added_at": f"2026-11-{ngay:02d}T00:00:00", "duration": 600, "phu": phu,
            "product": {"workflow": "Q", "source_id": "g" + ma}}


class HangChoDangTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ds = [muc("a", 1), muc("b", 2), muc("c", 3), muc("s", 4, "shorts")]
        self.chua_du = set()
        self.video_dai_da_dang = False
        viec = {"v1": VIEC, "v2": {**VIEC, "id": "v2"}, "khac": {"id": "khac", "loai": "quet_noi_dung", "tham_so": {}}}

        def lay(_tang, ma):
            if ma not in viec:
                raise HTTPException(404, "Không tìm thấy việc này trong tầng.")
            return viec[ma]
        for p in (
            mock.patch.object(ts, "FILE_THU_TU", Path(tmp.name) / "thu_tu_dang.json"),
            mock.patch.object(ts.lich_tang, "lay", side_effect=lay),
            mock.patch.object(ts, "ung_vien_dang", side_effect=lambda _t: list(self.ds)),
            mock.patch.object(ts, "loc_noi_dang", side_effect=lambda m, d: ["yt"] if m.get("phu") else list(d)),
            mock.patch.object(ts.san_sang, "kiem_tra", side_effect=lambda ma: (ma not in self.chua_du, ["Thiếu bước Ảnh bìa"] if ma in self.chua_du else [])),
            mock.patch.object(kho, "public_item", side_effect=lambda m: {"has_thumb": True, "has_thumb_vi": False, "missing": False}),
            mock.patch.object(kho, "kieu_phu", side_effect=lambda m: m.get("phu")),
            mock.patch.object(dang, "danh_sach_dich", side_effect=lambda: DICH),
            mock.patch.object(dang, "video_dai_cua_shorts", side_effect=lambda m: {"da_dang": self.video_dai_da_dang}),
        ):
            p.start()
            self.addCleanup(p.stop)

    def ids(self, hc):
        return [x["id"] for x in hc["ds"]]

    def test_kieu_anh_bia_ai_thi_thanh_pham_chua_co_anh_dung_cho(self):
        """11/12/2026: việc đăng chọn ảnh bìa AI thì thành phẩm chưa có ảnh "chờ ảnh bìa" (không tính vào lần tới); bản Shorts không cần ảnh riêng."""
        viec = {**VIEC, "tham_so": {**VIEC["tham_so"], "anh_bia": "ai"}}
        with mock.patch.object(ts.lich_tang, "lay", return_value=viec), \
                mock.patch.object(kho, "_thumb_vi_path", side_effect=lambda m: Path("b.vi.jpg") if m.get("id") == "b" else None):
            hc = ts.hang_cho("v1")
        self.assertEqual(hc["anh_bia"], "ai")
        self.assertEqual([x["trang_thai"] for x in hc["ds"]], ["cho_anh_bia", "san_sang", "cho_anh_bia", "cho_video_dai"])
        self.assertEqual([x["lan_toi"] for x in hc["ds"]], [False, True, False, False])
        self.assertIn("Chuẩn bị ảnh bìa", hc["ds"][0]["ly_do"][0])

    def test_mac_dinh_cu_nhat_truoc_va_lan_toi_theo_gioi_han(self):
        hc = ts.hang_cho("v1")
        self.assertEqual(self.ids(hc), ["a", "b", "c", "s"])
        self.assertEqual([x["lan_toi"] for x in hc["ds"]], [True, True, False, False])
        self.assertEqual((hc["limit"], hc["tong"], hc["thu_tu_rieng"]), (2, 4, False))
        self.assertEqual(hc["ds"][0]["dich"], ["YouTube · Kênh A", "Facebook · Page B"])
        self.assertEqual(hc["ds"][3]["dich"], ["YouTube · Kênh A"])

    def test_chua_du_va_cho_video_dai_khong_chiem_cho_lan_toi(self):
        self.chua_du = {"a"}
        self.ds = [muc("s", 1, "shorts"), muc("a", 2), muc("b", 3), muc("c", 4)]
        hc = ts.hang_cho("v1")
        tt = {x["id"]: (x["trang_thai"], x["lan_toi"]) for x in hc["ds"]}
        self.assertEqual(tt, {"s": ("cho_video_dai", False), "a": ("chua_du", False), "b": ("san_sang", True), "c": ("san_sang", True)})
        self.assertEqual(hc["ds"][1]["ly_do"], ["Thiếu bước Ảnh bìa"])
        self.video_dai_da_dang = True
        self.assertTrue(ts.hang_cho("v1")["ds"][0]["lan_toi"])

    def test_khong_co_noi_dang_hop(self):
        with mock.patch.object(ts, "loc_noi_dang", return_value=[]):
            hc = ts.hang_cho("v1")
        self.assertEqual({x["trang_thai"] for x in hc["ds"]}, {"khong_noi"})
        self.assertFalse(any(x["lan_toi"] for x in hc["ds"]))

    def test_xep_tay_dung_truoc_moi_ve_sau_theo_mac_dinh_va_rieng_tung_viec(self):
        hc = ts.dat_thu_tu("v1", ["c", "khong-con", "a", "c"])        # mã lạ và mã lặp bị bỏ
        self.assertEqual(self.ids(hc), ["c", "a", "b", "s"])
        self.assertTrue(hc["thu_tu_rieng"])
        self.assertEqual(ts.thu_tu_cua("v1"), ["c", "a"])
        self.assertEqual(self.ids(ts.hang_cho("v2")), ["a", "b", "c", "s"])     # việc khác không bị ảnh hưởng
        self.ds.insert(0, muc("moi", 5))                                     # video mới về sau khi xếp: đứng sau phần đã xếp
        self.assertEqual(self.ids(ts.hang_cho("v1")), ["c", "a", "moi", "b", "s"])

    def test_ve_mac_dinh_va_xoa_viec(self):
        ts.dat_thu_tu("v1", ["c"])
        self.assertFalse(ts.dat_thu_tu("v1", [])["thu_tu_rieng"])
        self.assertEqual(ts.thu_tu_cua("v1"), [])
        ts.dat_thu_tu("v1", ["b"])
        ts.bo_thu_tu("v1")
        self.assertEqual(ts.thu_tu_cua("v1"), [])

    def test_chi_viec_dang_thanh_pham_co_hang_cho(self):
        for ham in (lambda: ts.hang_cho("khac"), lambda: ts.dat_thu_tu("khac", ["a"])):
            with self.assertRaises(HTTPException) as e:
                ham()
            self.assertEqual(e.exception.status_code, 400)
        with self.assertRaises(HTTPException) as e:
            ts.hang_cho("khong-co")
        self.assertEqual(e.exception.status_code, 404)

    def test_viec_dang_dung_thu_tu_xep_tay_cua_chinh_no(self):
        ts.dat_thu_tu("v1", ["c", "b"])
        da_xep = []

        def dang_mot(ma, dich, nhan_ai, **kw):
            da_xep.append(ma)
            return [{"id": "viec-" + ma}]
        with mock.patch.object(kho, "require_library"), \
                mock.patch.object(ts, "dang_mot_thanh_pham", side_effect=dang_mot):
            kq = ts._dang_thanh_pham({**VIEC["tham_so"], "_viec_id": "v1"})
            self.assertEqual((da_xep, kq["xep"]), (["c", "b"], 2))
            da_xep.clear()
            ts._dang_thanh_pham({**VIEC["tham_so"], "_viec_id": "v2"})          # việc khác: thứ tự mặc định
            self.assertEqual(da_xep, ["a", "b"])
            da_xep.clear()
            ts._dang_thanh_pham(dict(VIEC["tham_so"]))                          # chạy không qua lịch (không có mã việc): mặc định
            self.assertEqual(da_xep, ["a", "b"])


if __name__ == "__main__":
    unittest.main()
