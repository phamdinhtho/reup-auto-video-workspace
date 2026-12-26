"""Công tắc "Đặt tên phim riêng" của quy trình (13/12/2026): `WorkflowOptions.ten_phim`, tên thành "<Tên Phim> | <tình tiết ngắn> (Phần 1/3)"."""

import json
import unittest
from unittest import mock

from backend.ai.services import dich, lam_moi_thumbnail
from backend.dung_video.services import quy_trinh_chuan
from backend.kho_video.services import chuoi_phan
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh

ITEM = {"id": "a1", "platform": "Bilibili", "title": "Tên gốc", "description": "Mô tả gốc", "duration": 60, "size": 1, "rel": "x.mp4"}
TEN = "Chủ Trọ Tận Thế | Ai cũng đánh zombie, anh mở cho thuê"


def _tra(*muc) -> str:
    return "```json\n" + json.dumps(list(muc), ensure_ascii=False) + "\n```"


class HoiAiTest(unittest.TestCase):
    """`dich._compose_meta_via` với `ten_phim`: AI trả 4 mục, máy ghép tên."""

    def hoi(self, *cau_tra, chuoi=None, ten_phim=True, loi=("l",)):
        loi_nhac = []

        def ask_fn(prompt, done):
            loi_nhac.append(prompt)
            tra = cau_tra[min(len(loi_nhac), len(cau_tra)) - 1]
            if isinstance(tra, Exception):
                raise tra
            return tra

        return dich._compose_meta_via(ask_fn, "AI giả", "末世公寓", "mô tả", list(loi), "movie", None, chuoi, ten_phim=ten_phim), loi_nhac

    def test_ghep_ten_phim_va_tinh_tiet(self):
        kq, loi_nhac = self.hoi(_tra("chủ trọ tận thế", "Ai cũng đánh zombie, anh mở cho thuê", "Mô tả.", ["tanthe"]))
        self.assertEqual(kq, (TEN, "Mô tả.", ["tanthe"]))
        self.assertEqual(len(loi_nhac), 1)
        self.assertIn("MOVIE NAME MODE", loi_nhac[0])
        self.assertIn("exactly four items", loi_nhac[0])

    def test_tat_thi_loi_nhac_va_cach_doc_nhu_cu(self):
        kq, loi_nhac = self.hoi(_tra("Một câu tình tiết", "Mô tả.", ["a"]), ten_phim=False)
        self.assertEqual(kq, ("Một câu tình tiết", "Mô tả.", ["a"]))
        self.assertNotIn("MOVIE NAME", loi_nhac[0])
        self.assertIn("exactly three items", loi_nhac[0])

    def test_dai_qua_thi_hoi_lai_mot_lan_va_lay_ban_ngan(self):
        dai = _tra("Người Đàn Ông Cho Thuê Nhà Giữa Tận Thế", "Trong khi tất cả mọi người đang liều mạng đánh zombie thì anh lại cho thuê", "Mô tả.", [])
        kq, loi_nhac = self.hoi(dai, _tra("Chủ Trọ Tận Thế", "Ai cũng đánh zombie, anh mở cho thuê", "Mô tả.", []))
        self.assertEqual(kq[0], TEN)
        self.assertEqual(len(loi_nhac), 2)
        self.assertIn("too long", loi_nhac[1])

    def test_hoi_lai_van_dai_hoac_loi_thi_cat_gon_dung_tran(self):
        dai = _tra("Người Đàn Ông Cho Thuê Nhà Giữa Tận Thế", "Trong khi tất cả mọi người đang liều mạng đánh zombie thì anh lại cho thuê", "Mô tả.", [])
        for lan_hai in (dai, RuntimeError("lỗi mạng")):
            kq, loi_nhac = self.hoi(dai, lan_hai)
            phim, tinh_tiet = kq[0].split(dich.NGAN_TEN_PHIM)
            self.assertLessEqual(len(phim), dich.TEN_PHIM_MAX)
            self.assertLessEqual(len(tinh_tiet), dich.TINH_TIET_MAX)
            self.assertEqual(len(loi_nhac), 2, "chỉ hỏi lại đúng một lần")

    def test_ten_phim_duoc_lam_sach(self):
        for tho, sach in (("《Ác Tiên》", "Ác Tiên"), ("CHỦ TRỌ TẬN THẾ", "Chủ Trọ Tận Thế"), ('"tòa tháp | hóa thế giới".', "Tòa Tháp Hóa Thế Giới"), ("《》", "")):
            self.assertEqual(dich._sach_ten_phim(tho), sach)

    def test_thieu_ten_phim_la_sai_dinh_dang(self):
        for tra in (_tra("Tên", "Mô tả.", ["a"]), _tra("", "Tình tiết", "Mô tả.", ["a"])):
            with self.assertRaises(dich.chat_web.WebChatError):
                self.hoi(tra)

    def test_series_da_co_ten_thi_khong_dat_ten_phim_nua(self):
        kq, loi_nhac = self.hoi(_tra(TEN, "Mô tả.", []), chuoi={"so_phan": 2, "ten_series": TEN, "nhan": "Phần 2/3"})
        self.assertEqual(kq[0], TEN)
        self.assertNotIn("MOVIE NAME", loi_nhac[0])

    def test_gui_nhieu_loi_thoai_hon(self):
        loi = [f"câu thoại số {k}" for k in range(1000)]
        _, bat = self.hoi(_tra("Chủ Trọ Tận Thế", "Anh mở cho thuê", "Mô tả.", []), loi=loi)
        _, tat = self.hoi(_tra("Một câu", "Mô tả.", []), loi=loi, ten_phim=False)
        self.assertIn("câu thoại số 300", bat[0])
        self.assertNotIn("câu thoại số 300", tat[0])


class AnhBiaTest(unittest.TestCase):
    def test_anh_bia_chi_in_ten_phim_va_so_phan(self):
        self.assertEqual(lam_moi_thumbnail.chu_tren_anh(chuoi_phan.ghep_ten(TEN, 1, "Phần 1/3"))[0], "Chủ Trọ Tận Thế")
        self.assertEqual(lam_moi_thumbnail.chu_tren_anh(TEN), ("Chủ Trọ Tận Thế", None))


class LoiVietTenTest(unittest.TestCase):
    CUES = [[k, 1.0, f"c{k}"] for k in range(1000)]

    def test_tat_thi_80_cau_dau_nhu_cu(self):
        self.assertEqual(quy_trinh._loi_viet_ten(self.CUES), [f"c{k}" for k in range(80)])

    def test_bat_thi_rai_toi_het_phim_dung_thu_tu_khong_lap(self):
        loi = quy_trinh._loi_viet_ten(self.CUES, True)
        self.assertEqual(loi[:60], [f"c{k}" for k in range(60)])
        self.assertEqual(loi[-1], "c999")
        so = [int(x[1:]) for x in loi]
        self.assertEqual(so, sorted(set(so)))
        self.assertEqual(len(loi), 160)

    def test_phim_ngan_thi_lay_het_va_khong_co_loi_thoai_thi_rong(self):
        for n in (1, 70, 160, 161, 165):
            loi = quy_trinh._loi_viet_ten(self.CUES[:n], True)
            so = [int(x[1:]) for x in loi]
            self.assertEqual((so, so[-1]), (sorted(set(so)), n - 1), n)
        self.assertEqual(quy_trinh._loi_viet_ten(None, True), [])


class QuyTrinhTest(unittest.TestCase):
    def test_mac_dinh_tat(self):
        self.assertFalse(WorkflowOptions(langs=["vi"]).ten_phim)

    def test_tat_thi_khoa_bo_nho_dem_khong_doi_bat_thi_khoa_khac(self):
        import hashlib
        tat, bat = WorkflowOptions(langs=["vi"], genre="movie"), WorkflowOptions(langs=["vi"], genre="movie", ten_phim=True)
        cu = hashlib.sha1(json.dumps(["v5", "t", "d", "movie", None, ["l"]], ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertEqual(quy_trinh._khoa_ten("t", "d", tat, ["l"]), cu, "tên đã viết trước khi có công tắc vẫn dùng lại được")
        self.assertNotEqual(quy_trinh._khoa_ten("t", "d", bat, ["l"]), cu)

    def test_bat_tat_khong_doi_chu_ky_cong_doan(self):
        """Bật công tắc không được làm viết lại tên hay dựng lại thành phẩm của video đã xử lý."""
        for mode in ("dub", "original"):
            base = {"mode": mode, "langs": ["vi"], "save_product": True, "rewrite_meta": mode == "original"}
            tat, bat = (WorkflowOptions(**base, ten_phim=b).model_dump() for b in (False, True))
            self.assertEqual(quy_trinh_chuan.signatures(ITEM, bat), quy_trinh_chuan.signatures(ITEM, tat), mode)

    def _build(self, lang, **kw):
        buoc = {}
        with mock.patch.object(quy_trinh, "gather_cues", return_value=([[0.0, 1.0, "lời"]], lang, "ocr")), \
                mock.patch.object(quy_trinh, "_audio_path_of", return_value="x.mp4"), \
                mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), mock.patch.object(quy_trinh.lib, "save_meta_vi") as luu, \
                mock.patch.object(quy_trinh, "_speaker_gender", return_value=("Female", None, None)), \
                mock.patch.object(quy_trinh, "_cue_genders", return_value=(None, None)), \
                mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=None), \
                mock.patch.object(quy_trinh, "_translate_meta", return_value=(TEN, "Mô tả mới", ["a"])) as tm:
            _, info = quy_trinh._build_request(dict(ITEM), WorkflowOptions(langs=["vi"], **kw), buoc_truoc=buoc)
        return info, tm, luu, buoc

    def test_che_do_dich_truyen_cong_tac_toi_ai(self):
        for bat in (False, True):
            info, tm, _, _ = self._build("zh", ten_phim=bat)
            self.assertEqual(tm.call_args.kwargs["ten_phim"], bat)
            self.assertEqual(info["titleVi"], TEN)

    def test_video_tieng_viet_chi_viet_lai_ten_khi_bat(self):
        info, tm, luu, buoc = self._build("vi")
        tm.assert_not_called()
        self.assertEqual(info["titleVi"], "Tên gốc")
        self.assertEqual(quy_trinh._ten_thanh_pham(info, ITEM), ("Tên gốc", None))
        self.assertIn("giữ tên và mô tả gốc", buoc["steps"][-1]["detail"])
        info, tm, luu, buoc = self._build("vi", ten_phim=True)
        tm.assert_called_once()
        luu.assert_called_once()
        self.assertEqual(quy_trinh._ten_thanh_pham(info, ITEM), (TEN, TEN))
        self.assertIn(TEN, buoc["steps"][-1]["detail"])

    def test_giu_video_goc_truyen_cong_tac_toi_ai(self):
        opts = WorkflowOptions(mode="original", langs=["vi"], save_product=True, rewrite_meta=True, ten_phim=True)
        with mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=None), mock.patch.object(quy_trinh.lib, "save_meta_vi"), \
                mock.patch.object(quy_trinh, "_translate_meta", return_value=(TEN, "Mô tả mới", ["a"])) as tm:
            out = quy_trinh._rewrite_meta(ITEM, opts, {})
        self.assertEqual(out[0], TEN)
        self.assertTrue(tm.call_args.kwargs["ten_phim"])

    def test_phan_cua_video_dai_mang_ten_phim_va_so_phan(self):
        item = {**ITEM, "part_of": {"source_id": "g1", "so_phan": 1, "tong": 3}}
        with mock.patch.object(quy_trinh.lib, "list_items", return_value=[]), mock.patch.object(quy_trinh.lib, "get_item", return_value=None), \
                mock.patch.object(chuoi_phan, "tim_chuoi", return_value=None), mock.patch.object(chuoi_phan, "ghi_phan") as ghi, \
                mock.patch.object(quy_trinh, "_translate_meta", return_value=(TEN, "d", [])) as tm:
            ten, _, _ = quy_trinh._ten_theo_chuoi(item, "Tên gốc", "", None, None, [], True)
        self.assertEqual(ten, f"{TEN} (Phần 1/3)")
        self.assertTrue(tm.call_args.kwargs["ten_phim"])
        self.assertEqual(ghi.call_args.args[3], TEN, "các phần sau và danh sách phát dùng lại đúng tên này")


if __name__ == "__main__":
    unittest.main()
