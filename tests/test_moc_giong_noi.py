"""Ghim mốc giờ Grok báo vào điểm tiếng nói bắt đầu thật (13/11/2026). Âm thanh TỔNG HỢP: nền ồn nhỏ + các đoạn "nói" (sóng có biên độ) đặt đúng mốc đã biết, nên đo được sai số thật tính bằng mili giây.
Không mở trình duyệt, không gọi AI."""
import unittest
from unittest import mock

import numpy as np

from backend.phu_de.services import moc_giong_noi as mg, phu_de_grok

SR = mg.SR


def dung_am(tong, doan, nen=0.002, seed=1):
    """Mảng float32 dài `tong` giây: nền ồn nhỏ, cộng các đoạn nói (bắt đầu, kết thúc) giây bằng sóng 180 Hz điều biên giống nhịp âm tiết."""
    rng = np.random.default_rng(seed)
    x = rng.normal(0, nen, int(tong * SR)).astype(np.float32)
    for bd, kt in doan:
        t = np.arange(int((kt - bd) * SR)) / SR
        giong = 0.25 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t) ** 2)
        x[int(bd * SR):int(bd * SR) + len(t)] += giong.astype(np.float32)
    return x


class DiemBatDauTest(unittest.TestCase):
    def test_tim_dung_diem_bat_dau_trong_vai_chuc_mili_giay(self):
        that = [0.32, 3.157, 7.481]
        pcm = dung_am(11, [(0.32, 2.2), (3.157, 5.4), (7.481, 9.9)])
        diem = mg.diem_bat_dau(pcm)
        self.assertEqual(len(diem), 3, diem)
        for d, t in zip(diem, that):
            self.assertLess(abs(d - t), 0.03, f"điểm {d} lệch {abs(d - t):.3f}s so với mốc thật {t}")

    def test_ngat_hoi_ngan_giua_cau_khong_tao_diem_bat_dau_moi(self):
        pcm = dung_am(6, [(1.0, 2.0), (2.07, 3.5)])              # ngắt 70 ms giữa hai âm tiết
        self.assertEqual(len(mg.diem_bat_dau(pcm)), 1)

    def test_tieng_dong_rat_ngan_bi_bo(self):
        pcm = dung_am(5, [(1.0, 1.03), (3.0, 4.2)])
        diem = mg.diem_bat_dau(pcm)
        self.assertEqual(len(diem), 1)
        self.assertLess(abs(diem[0] - 3.0), 0.03)

    def test_im_lang_so_tuyet_doi_kem_nhieu_khong_nghe_duoc_khong_bi_bat_nham(self):
        """Giống file edge-tts đã đo: im lặng tuyệt đối, nhiễu -95 dB từ 0,08 giây, giọng thật chỉ bật lên ở 0,5 giây."""
        pcm = dung_am(6, [(0.5, 2.5), (3.4, 5.2)], nen=0.0)
        pcm[int(0.08 * SR):int(0.5 * SR)] += np.random.default_rng(5).normal(0, 2e-5, int(0.42 * SR)).astype(np.float32)
        diem = mg.diem_bat_dau(pcm)
        self.assertEqual(len(diem), 2, diem)
        self.assertLess(abs(diem[0] - 0.5), 0.03, f"bắt nhầm nhiễu: {diem[0]}")
        self.assertLess(abs(diem[1] - 3.4), 0.03)

    def test_am_thanh_deu_khong_co_cau_truc_thi_khong_tra_diem_nao(self):
        rng = np.random.default_rng(3)
        self.assertEqual(mg.diem_bat_dau(rng.normal(0, 0.05, 8 * SR).astype(np.float32)), [])

    def test_qua_ngan_hoac_rong(self):
        self.assertEqual(mg.diem_bat_dau(np.zeros(100, dtype=np.float32)), [])


class DocDongChayTest(unittest.TestCase):
    """`doc_muc_db` đọc ffmpeg từng khối 30 giây (đoạn 3 giờ không được nạp cả vào bộ nhớ): kết quả phải giống hệt tính một lượt, kể cả khung vắt qua ranh giới khối."""

    def test_giong_het_tinh_mot_luot_va_tim_dung_diem_bat_dau_qua_ranh_gioi_khoi(self):
        import tempfile
        import wave
        from pathlib import Path
        doan = [(1.0, 4.0), (29.9, 31.2), (33.0, 35.5), (59.97, 61.0)]        # có câu bắt đầu ngay sát mốc 30 s và 60 s của khối
        pcm = dung_am(70, doan)
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "x.wav"
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(SR)
                w.writeframes((np.clip(pcm, -1, 1) * 32767).astype(np.int16).tobytes())
            doc_pcm = mg.doc_pcm(str(wav))
            db = mg.doc_muc_db(str(wav))
        self.assertIsNotNone(db)
        mot_luot = mg._muc_db(doc_pcm)
        self.assertEqual(len(db), len(mot_luot))
        self.assertLess(float(np.max(np.abs(db - mot_luot))), 1e-3, "đọc dòng chảy phải cho đúng từng khung như tính một lượt")
        diem = mg.diem_tu_db(db)
        self.assertEqual(diem, mg.diem_tu_db(mot_luot))
        for d, t in zip(diem, [1.0, 29.9, 33.0, 59.97]):
            self.assertLess(abs(d - t), 0.03, f"{d} so với {t}")

    def test_khong_doc_duoc_thi_none(self):
        self.assertIsNone(mg.doc_muc_db("khong-ton-tai.wav"))

    def test_ghim_dong_nhan_muc_am_tinh_san(self):
        pcm = dung_am(10, [(1.0, 3.0), (5.0, 7.0)])
        moi, so = mg.ghim_dong([(1.15, "vui", "a"), (4.9, "buon", "b")], db=mg._muc_db(pcm))
        self.assertEqual(so, 2)
        self.assertLess(abs(moi[0][0] - 1.0), 0.03)
        self.assertLess(abs(moi[1][0] - 5.0), 0.03)


class GhimTest(unittest.TestCase):
    def test_chon_diem_gan_nhat_trong_cua_so(self):
        out = mg.ghim([7.0, 13.0], [0.0, 7.16, 13.28])
        self.assertEqual(out, [(7.16, True), (13.28, True)])

    def test_grok_lam_tron_xuong_so_nguyen_o_file_dai_lech_gan_1_giay_van_ghim_duoc(self):
        """Đã đo thật ở file 60 phút: Grok trả `3578.0` cho câu bắt đầu ở 3578.763 (lệch 0,76 giây, cả 19/147 câu lệch trên 0,8 giây bị bỏ sót khi cửa sổ chỉ 0,8 giây)."""
        out = mg.ghim([3578.0, 3602.0], [3577.1, 3578.763, 3602.427])
        self.assertEqual(out, [(3578.763, True), (3602.427, True)])
        self.assertEqual(mg.ghim([100.0], [101.2]), [(100.0, False)], "xa hơn cửa sổ thì vẫn giữ mốc Grok")

    def test_ngoai_cua_so_thi_giu_moc_cu(self):
        self.assertEqual(mg.ghim([5.0], [9.0]), [(5.0, False)])

    def test_moi_diem_dung_mot_lan_va_luon_tang_dan(self):
        out = mg.ghim([4.9, 5.1, 5.2], [5.0, 5.5])
        giay = [g for g, _ in out]
        self.assertEqual(giay[0], 5.0)
        self.assertGreater(giay[1], giay[0])
        self.assertEqual(out[1], (5.5, True))
        self.assertEqual(out[2], (5.2, False), "hết điểm khả dụng gần mốc thì giữ mốc Grok")

    def test_khong_co_diem_nao(self):
        self.assertEqual(mg.ghim([1.0, 2.0], []), [(1.0, False), (2.0, False)])


class GhimDongTest(unittest.TestCase):
    def test_grok_lech_hang_tram_mili_giay_duoc_keo_ve_dung(self):
        pcm = dung_am(16, [(0.0, 5.0), (7.16, 11.5), (13.28, 15.8)])
        dong = [(0.18, "vui", "a"), (7.24, "gian", "b"), (13.16, "buon", "c")]   # đúng kiểu Grok đã đo thật: lệch 0,08 đến 0,18 giây
        moi, so = mg.ghim_dong(dong, pcm)
        self.assertEqual(so, 3)
        for (g, n, c), t, (_g0, n0, c0) in zip(moi, [0.0, 7.16, 13.28], dong):
            self.assertLess(abs(g - t), 0.03, f"{c}: {g} so với {t}")
            self.assertEqual((n, c), (n0, c0), "nhãn cảm xúc và chữ giữ nguyên")

    def test_khong_doc_duoc_am_thanh_thi_giu_nguyen(self):
        dong = [(1.5, "vui", "a")]
        self.assertEqual(mg.ghim_dong(dong, None), (dong, 0))
        self.assertEqual(mg.ghim_dong([], dung_am(3, [])), ([], 0))

    def test_loi_bat_ngo_khong_lam_hong_ket_qua(self):
        dong = [(1.5, "vui", "a")]
        with mock.patch.object(mg, "diem_bat_dau", side_effect=RuntimeError("hỏng")):
            self.assertEqual(mg.ghim_dong(dong, dung_am(3, [(1.0, 2.0)])), (dong, 0))


class LoiNhacTest(unittest.TestCase):
    def test_loi_nhac_ep_dinh_dang_mili_giay_va_cam_lam_tron(self):
        p = phu_de_grok.prompt_for("zh")
        self.assertIn("SSS.mmm", p)
        self.assertIn("EXACTLY 3 digits", p)
        self.assertIn("NEVER round", p)
        self.assertEqual(phu_de_grok.parse(p), [], "lời nhờ hiện lại trên trang không được đọc thành lời thoại")

    def test_doc_duoc_moc_mili_giay(self):
        out = phu_de_grok.parse("12.057 | vui | A\n75.920 | buon | B\nDONE")
        self.assertEqual([g for g, _, _ in out], [12.057, 75.92])


if __name__ == "__main__":
    unittest.main()
