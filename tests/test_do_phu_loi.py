"""Lớp đánh giá độ phủ của lời gốc do AI nghe (`do_phu_loi`, 14/11/2026): biết dòng cuối ở giây thứ mấy, tiếng nói còn tới đâu, thiếu bao nhiêu, và vòng bổ sung. Thuần số liệu, không ffmpeg."""
import unittest
from unittest import mock

import numpy as np

from backend.services.phu_de import do_phu_loi as dp
from backend.services.phu_de import moc_giong_noi as mg


def tao_db(tong: float, noi: list) -> np.ndarray:
    """Mức âm giả: -80 dB (lặng) cả video, các đoạn `noi` = [(từ giây, tới giây)] là -20 dB (tiếng nói). Muốn dò được cấu trúc, lặng phải chiếm hơn 15% (xem `moc_giong_noi._mat_na_noi`)."""
    db = np.full(int(round(tong / mg.BUOC)), -80.0, dtype=np.float32)
    for a, b in noi:
        db[int(a / mg.BUOC):int(b / mg.BUOC)] = -20.0
    return db


def dong_moi(*giay, chu="câu"):
    return [(g, f"{chu} {g}") for g in giay]


class DoanNoiTest(unittest.TestCase):
    def test_tim_cac_doan_co_tieng_noi_va_noi_khe_ngat_hoi_ngan(self):
        db = tao_db(60, [(5, 10), (10.05, 12), (30, 40)])               # khe 0,05 giây giữa hai đoạn đầu là ngắt hơi
        doan = mg.doan_noi(db)
        self.assertEqual(len(doan), 2)
        self.assertAlmostEqual(doan[0][0], 5.0, delta=0.02)
        self.assertAlmostEqual(doan[0][1], 12.0, delta=0.02)
        self.assertAlmostEqual(doan[1][1], 40.0, delta=0.02)

    def test_khong_co_cau_truc_lang_noi_thi_rong(self):
        self.assertEqual(mg.doan_noi(np.full(6000, -30.0, dtype=np.float32)), [], "nhạc nền liên tục: không có cấu trúc để tin")
        self.assertEqual(mg.doan_noi(np.zeros(3)), [])
        self.assertEqual(mg.doan_noi(tao_db(100, [(0, 95)])), [], "lặng dưới 15%: không đủ cấu trúc, quay về chỉ so đuôi")

    def test_diem_bat_dau_khong_doi_sau_khi_tach_ham_dung_chung(self):
        db = tao_db(60, [(5, 10), (30, 40)])
        diem = mg.diem_tu_db(db)
        self.assertEqual(len(diem), 2)
        self.assertAlmostEqual(diem[0], 5.0, delta=0.12)
        self.assertAlmostEqual(diem[1], 30.0, delta=0.12)


class DanhGiaTest(unittest.TestCase):
    def test_cut_o_phut_20_cua_video_1_gio_la_thieu_phan_con_lai(self):
        tong = 3600.0
        noi = [(t, t + 40) for t in range(0, 3600, 60)]                  # mỗi phút nói 40 giây rồi lặng 20 giây
        db = tao_db(tong, noi)
        dg = dp.danh_gia(dong_moi(*range(0, 1201, 10)), tong, db)       # dòng cuối ở giây 1200
        self.assertFalse(dg["du"])
        self.assertTrue(dg["co_song_am"])
        self.assertEqual(dg["cue_cuoi"], 1200.0)
        self.assertAlmostEqual(dg["noi_cuoi"], 3580.0, delta=0.05, msg="biết tiếng nói còn tới giây nào từ sóng âm")
        self.assertGreater(dg["thieu_giay"], 1500)
        self.assertAlmostEqual(dg["khoang_thieu"][0][0], 1200 + dp.CUA_CAU_SAU, delta=0.05)
        self.assertAlmostEqual(dg["khoang_thieu"][-1][1], 3580.0, delta=0.05)

    def test_du_khi_cac_dong_phu_het_tieng_noi(self):
        tong = 600.0
        db = tao_db(tong, [(10, 100), (200, 300), (400, 590)])
        dg = dp.danh_gia(dong_moi(*range(10, 100, 5), *range(200, 300, 5), *range(400, 590, 5)), tong, db)
        self.assertTrue(dg["du"])
        self.assertEqual(dg["thieu_giay"], 0.0)

    def test_lo_hong_giua_chung_cung_bi_bat(self):
        tong = 1000.0
        db = tao_db(tong, [(10, 590)])                                   # nói liền một mạch 10 đến 590, lặng 42% còn lại
        dg = dp.danh_gia(dong_moi(*range(10, 200, 5), *range(400, 590, 5)), tong, db)   # sót 200 đến 400
        self.assertFalse(dg["du"])
        a, b = dg["khoang_thieu"][0]
        self.assertGreater(dg["thieu_giay"], 150)
        self.assertAlmostEqual(a, 195 + dp.CUA_CAU_SAU, delta=0.05)      # dòng cuối trước lỗ hổng ở 195, phủ tới 207
        self.assertAlmostEqual(b, 400 - dp.CUA_CAU_TRUOC, delta=0.05)    # dòng đầu sau lỗ hổng ở 400, phủ từ 398

    def test_dung_sai_2_phan_tram(self):
        tong = 3600.0
        lien_tuc = [*range(0, 2000, 5), *range(2200, 2300, 5)]
        db60 = tao_db(tong, [(0, 2000), (2200, 2300), (3500, 3560)])    # đoạn nói cuối (3500 đến 3560) dài 60 giây, không có dòng nào
        dg = dp.danh_gia(dong_moi(*lien_tuc), tong, db60)
        self.assertTrue(dg["du"], dg)
        self.assertAlmostEqual(dg["dung_sai"], 72.0)
        self.assertAlmostEqual(dg["thieu_giay"], 60.0, delta=0.1)
        db90 = tao_db(tong, [(0, 2000), (2200, 2300), (3500, 3590)])    # 90 giây thiếu: quá 72 giây
        dg = dp.danh_gia(dong_moi(*lien_tuc), tong, db90)
        self.assertFalse(dg["du"])
        self.assertAlmostEqual(dg["thieu_giay"], 90.0, delta=0.1)

    def test_video_ngan_dung_sai_toi_thieu_8_giay(self):
        self.assertEqual(dp.dung_sai(100), 8.0)
        self.assertEqual(dp.dung_sai(3600), 72.0)

    def test_tieng_dong_ngan_khong_tinh_la_thieu(self):
        tong = 300.0
        db = tao_db(tong, [(0, 100), (200, 202)])                        # 2 giây tiếng động sau cùng, dưới DOAN_THIEU_TOI_THIEU
        dg = dp.danh_gia(dong_moi(*range(0, 100, 5)), tong, db)
        self.assertTrue(dg["du"])

    def test_dong_am_nhac_phu_toi_dong_ke_tiep(self):
        tong = 600.0
        db = tao_db(tong, [(0, 50), (60, 380)])                          # đoạn dài 320 giây là nhạc có biên độ lớn
        dong = dong_moi(*range(0, 50, 5)) + [(60.0, "(âm nhạc)"), (390.0, "kết")]
        dg = dp.danh_gia(dong, tong, db)
        self.assertTrue(dg["du"], "dòng (âm nhạc) phủ tới dòng kế tiếp thì đoạn nhạc dài không bị coi là thiếu")
        dg2 = dp.danh_gia(dong_moi(*range(0, 50, 5)) + [(60.0, "một câu thường"), (390.0, "kết")], tong, db)
        self.assertFalse(dg2["du"], "dòng thường chỉ phủ vài giây")

    def test_khong_do_duoc_song_am_thi_chi_so_duoi(self):
        tong = 3600.0
        dg = dp.danh_gia(dong_moi(*range(0, 1201, 20)), tong, None)
        self.assertFalse(dg["co_song_am"])
        self.assertFalse(dg["du"])
        self.assertEqual(dg["khoang_thieu"], [(1212.0, 3600.0)])
        dg = dp.danh_gia(dong_moi(*range(0, 3600, 20)), tong, None)
        self.assertTrue(dg["du"])

    def test_chua_co_dong_nao_la_thieu_ca_video(self):
        dg = dp.danh_gia([], 600.0, None)
        self.assertFalse(dg["du"])
        self.assertEqual(dg["khoang_thieu"], [(0.0, 600.0)])
        self.assertIsNone(dg["cue_cuoi"])

    def test_muc_am_ngan_hon_video_hoac_hong_thi_khong_dung_lam_bang_chung(self):
        tong = 3600.0
        db_ngan = tao_db(100, [(0, 60)])                                 # chỉ đọc được 100 giây âm thanh của video 3600 giây
        dg = dp.danh_gia(dong_moi(*range(0, 1201, 20)), tong, db_ngan)  # mức âm không đủ tin: quay về chỉ so đuôi
        self.assertFalse(dg["co_song_am"])
        self.assertFalse(dg["du"])
        self.assertFalse(dp.danh_gia(dong_moi(0), 100.0, object())["co_song_am"], "đối tượng lạ không làm vỡ")

    def test_mo_ta_noi_ro_dong_cuoi_va_thieu_bao_nhieu(self):
        tong = 3600.0
        db = tao_db(tong, [(t, t + 40) for t in range(0, 3600, 60)])
        dg = dp.danh_gia(dong_moi(*range(0, 1201, 10)), tong, db)
        mo_ta = dp.mo_ta(dg)
        self.assertIn("dòng cuối ở 20:00", mo_ta)
        self.assertIn("tiếng nói còn tới 59:40", mo_ta)
        self.assertIn("1:00:00", mo_ta)
        self.assertIn("thiếu", mo_ta)
        self.assertEqual(dp.dinh_dang_gio(75), "1:15")
        self.assertEqual(dp.dinh_dang_gio(3725), "1:02:05")


class BoSungTest(unittest.TestCase):
    TONG = 600.0

    def dong(self, *giay):
        return [(float(g), f"câu {g}") for g in giay]

    def test_du_roi_thi_khong_goi_lay_them(self):
        lay = mock.Mock(side_effect=AssertionError("không được gọi"))
        dong, dg = dp.bo_sung_den_du(self.dong(*range(0, 600, 10)), self.TONG, None, lay)
        self.assertTrue(dg["du"])
        self.assertEqual(dg["so_lan_tiep"], 0)
        lay.assert_not_called()

    def test_thieu_thi_goi_lay_them_voi_khoang_thieu_roi_danh_gia_lai(self):
        da_goi = []

        def lay(khoang, lan):
            da_goi.append((khoang, lan))
            return self.dong(*range(310, 600, 10))
        dong, dg = dp.bo_sung_den_du(self.dong(*range(0, 301, 10)), self.TONG, None, lay)
        self.assertEqual(da_goi, [([(312.0, 600.0)], 1)])
        self.assertTrue(dg["du"])
        self.assertEqual(dg["so_lan_tiep"], 1)
        self.assertEqual(len(dong), 31 + 29)
        self.assertEqual([d[0] for d in dong], sorted(d[0] for d in dong))

    def test_loc_dong_trung_dong_ngoai_video_va_dem_dong_that_su_moi(self):
        dong = self.dong(10, 20)
        gop, them = dp._gop_moi(dong, [(10.5, "câu 10"), (25.0, "mới"), (-3.0, "âm"), (900.0, "quá xa")], 1, 600.0)
        self.assertEqual(them, 1)
        self.assertEqual([d[1] for d in gop], ["câu 10", "câu 20", "mới"])

    def test_toi_da_ba_lan_khi_moi_lan_chi_them_it(self):
        lan_goi = []

        def lay(khoang, lan):
            lan_goi.append(lan)
            return self.dong(310 + lan * 7)
        _, dg = dp.bo_sung_den_du(self.dong(*range(0, 301, 10)), self.TONG, None, lay)
        self.assertEqual(lan_goi, [1, 2, 3])
        self.assertFalse(dg["du"])
        self.assertEqual(dg["so_lan_tiep"], 3)

    def test_hai_lan_lien_khong_them_duoc_dong_nao_thi_dung(self):
        lan_goi = []
        _, dg = dp.bo_sung_den_du(self.dong(*range(0, 301, 10)), self.TONG, None, lambda k, lan: lan_goi.append(lan) or [])
        self.assertEqual(lan_goi, [1, 2])
        self.assertFalse(dg["du"])

    def test_mot_lan_khong_them_roi_lan_sau_them_duoc_thi_van_tiep_tuc(self):
        ket_qua = {1: [], 2: self.dong(*range(310, 600, 10))}
        _, dg = dp.bo_sung_den_du(self.dong(*range(0, 301, 10)), self.TONG, None, lambda k, lan: ket_qua[lan])
        self.assertTrue(dg["du"])
        self.assertEqual(dg["so_lan_tiep"], 2)

    def test_loi_cua_lay_them_bay_ra_nguyen_ven(self):
        def hong(k, lan):
            raise RuntimeError("Meta AI lỗi")
        with self.assertRaises(RuntimeError):
            dp.bo_sung_den_du(self.dong(0, 10), self.TONG, None, hong)

    def test_kiem_tra_huy_va_theo_doi_duoc_goi_moi_lan(self):
        huy, noi = mock.Mock(), []
        dp.bo_sung_den_du(self.dong(0, 10), self.TONG, None, lambda k, lan: [], kiem_tra_huy=huy, theo_doi=noi.append)
        self.assertEqual(huy.call_count, 2)
        self.assertEqual(len(noi), 2)
        self.assertIn("nhờ viết tiếp (lần 1/3)", noi[0])

    def test_dong_ba_phan_tu_nhu_cua_grok_giu_nguyen_nhan_cam_xuc(self):
        dong = [(0.0, "vui", "a"), (10.0, "gian", "b")]
        gop, _dg = dp.bo_sung_den_du(dong, 100.0, None, lambda k, lan: [(15.0, "buon", "c")], vi_tri_chu=2)
        self.assertEqual(gop, [(0.0, "vui", "a"), (10.0, "gian", "b"), (15.0, "buon", "c")], "dòng mới giữ nguyên nhãn cảm xúc ở giữa")

    def test_thong_bao_thieu_noi_so_lan_va_tac_dung_len_long_tieng(self):
        _, dg = dp.bo_sung_den_du(self.dong(0, 10), self.TONG, None, lambda k, lan: [])
        tb = dp.thong_bao_thieu("Meta AI", dg)
        self.assertIn("Meta AI chép lời chưa đủ", tb)
        self.assertIn("2 lần nhờ viết tiếp", tb)
        self.assertIn("lồng tiếng", tb)


if __name__ == "__main__":
    unittest.main()
