"""Thứ tự trong lệnh ffmpeg gộp của bước dựng (14/11/2026, người dùng: "logo và watermark đứng trước, phụ đề đứng sau cùng", mã hoá một lần):
che dải phụ đề gốc → chỉnh sửa tự động (che vùng, logo, watermark) → ĐỐT PHỤ ĐỀ MỚI sau cùng. Chạy ffmpeg thật."""

from pathlib import Path
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditRegion, EditSource, EditWatermark
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.giong_noi.models.long_tieng import DubJob
from backend.giong_noi.services import long_tieng

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase
from tests.dung_video.test_gop_chinh_sua import _khung


def _cfg(**kw) -> AutoEdit:
    """Hộp đen phủ 40% phía dưới khung (chỗ phụ đề mới nằm): phụ đề đốt SAU CÙNG thì chữ trắng vẫn thấy trên nền đen, đốt trước thì hộp đen che mất."""
    return AutoEdit(regions=[EditRegion(x=0.0, y=0.6, w=1.0, h=0.4, mode="box")], watermark=EditWatermark(text="THU", x=0.05, y=0.05, size=15, move_every_min=0), **kw)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class ThuTuPhuDeTest(DubEnvCase):
    def _run(self, auto_edit=None, **kw) -> tuple:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=True, burn_subs=True, name="thu", duration=6, auto_edit=auto_edit or _cfg(), **kw)
        lenh: list = []
        real = long_tieng._chay_tien_trinh

        def spy(job, cmd, *a, **k):
            lenh.append(list(cmd))
            return real(job, cmd, *a, **k)
        with mock.patch.object(long_tieng, "_chay_tien_trinh", spy):
            job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        return job, lenh

    @staticmethod
    def _chuoi_loc(lenh: list) -> str:
        ra = [c for c in lenh if "-filter_complex" in c and str(c[-1]).endswith("out.mp4")]
        assert len(ra) == 1, "đường gộp: đúng MỘT lệnh mã hoá out.mp4"
        c = ra[0]
        return c[c.index("-filter_complex") + 1]

    @staticmethod
    def _so_diem_sang(file: Path, giay: float) -> int:
        """Số điểm ảnh sáng (chữ phụ đề trắng) trong 40% phía dưới khung 320x180, nơi hộp đen phủ lên."""
        return int((_khung(file, giay)[108:] > 200).sum())

    def test_subtitle_overlay_is_the_last_step_of_the_filter_graph(self):
        job, lenh = self._run()
        fc = self._chuoi_loc(lenh)
        buoc = fc.split(";")
        i_hop = next(i for i, b in enumerate(buoc) if "drawbox" in b)
        i_phu_de = next(i for i, b in enumerate(buoc) if b.endswith("[gvout]"))
        i_wm = max(i for i, b in enumerate(buoc) if "shortest=1" in b)
        self.assertEqual(i_phu_de, len(buoc) - 1, "phụ đề mới là bước CUỐI của chuỗi lọc")
        self.assertGreater(i_phu_de, i_wm, "phụ đề đốt sau watermark/logo")
        self.assertGreater(i_phu_de, i_hop, "phụ đề đốt sau vùng che")
        self.assertTrue(buoc[-1].startswith("[e_vout]"), "phụ đề chồng lên đầu ra của chuỗi chỉnh sửa")
        self.assertIn("-map", lenh[-1])
        self.assertIn("[gvout]", lenh[-1][lenh[-1].index("-map") + 1])
        self.assertEqual(sum(1 for c in lenh if str(c[-1]).endswith(("out.mp4", "dub.mp4"))), 1, "chỉ MỘT lần mã hoá")

    def test_new_subtitles_stay_visible_on_top_of_a_cover_box(self):
        job, _ = self._run()
        file = Path(job["files"]["video-edited"][0])
        self.assertGreater(self._so_diem_sang(file, 1.0), 40, "chữ phụ đề trắng phải còn thấy trên hộp đen che (đốt sau cùng)")
        self.assertLess(self._so_diem_sang(file, 2.25), 15, "giữa hai dòng phụ đề (2,0 đến 2,5 giây) không có chữ nào")

    def test_subtitle_timing_follows_a_start_trim_even_when_a_cue_is_on_screen_at_the_cut(self):
        """Cắt đầu 1,0 giây giữa lúc dòng 1 (0 đến 2 giây) đang hiện: ở giây 0,3 của video ra (1,3 của nguồn) dòng 1 vẫn phải hiện, ở 1,3 (nguồn 2,3) không có dòng nào,
        ở 1,8 (nguồn 2,8) là dòng 2."""
        job, _ = self._run(_cfg(trim_start=1))
        file = Path(job["files"]["video-edited"][0])
        self.assertGreater(self._so_diem_sang(file, 0.3), 40, "dòng đang hiện lúc điểm cắt không được mất")
        self.assertLess(self._so_diem_sang(file, 1.3), 15, "khoảng trống giữa hai dòng")
        self.assertGreater(self._so_diem_sang(file, 2.0), 40, "dòng 2 hiện đúng lúc sau khi dịch mốc")


def _anh_xam(file: Path, giay: float, rong: int, cao: int):
    """Một khung hình xám thu nhỏ `rong` x `cao` (mảng numpy) tại `giay`."""
    import subprocess
    import numpy as np
    from tests.ho_tro.moi_truong_long_tieng import FFMPEG
    r = subprocess.run([FFMPEG, "-v", "error", "-ss", str(giay), "-i", str(file), "-frames:v", "1", "-vf", f"scale={rong}:{cao}", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.uint8).reshape(cao, rong).astype(np.int16)


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class DoiKhungGopTest(DubEnvCase):
    """Đổi khung xuất (Reels 9:16) trong lệnh gộp: phụ đề vẽ theo cỡ khung RA, đặt đúng chỗ dải phụ đề gốc đã che (đổi sang toạ độ khung ra)."""

    def _run(self, auto_edit, **kw) -> tuple:
        from backend.phu_de.services import dot_phu_de
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=True, burn_subs=True, name="thu", duration=6, auto_edit=auto_edit, **kw)
        lenh: list = []
        kich_thuoc: list = []
        real, real_ov = long_tieng._chay_tien_trinh, dot_phu_de.render_overlay

        def spy(job, cmd, *a, **k):
            lenh.append(list(cmd))
            return real(job, cmd, *a, **k)

        def spy_ov(cues, style, width, height, *a, **k):
            kich_thuoc.append((width, height))
            return real_ov(cues, style, width, height, *a, **k)
        with mock.patch.object(long_tieng, "_chay_tien_trinh", spy), mock.patch.object(dot_phu_de, "render_overlay", spy_ov):
            job = self.wait_job(long_tieng.create_dub_job(req))
        self.assertEqual(job["status"], "done", job.get("error"))
        return job, lenh, kich_thuoc

    @staticmethod
    def _tam_chu(img) -> tuple:
        """(số điểm sáng, hàng trung bình 0..1) của chữ trắng trên nền đen."""
        import numpy as np
        ys, _ = np.nonzero(img > 60)            # khung thu nhỏ nhiều lần nên nét chữ trắng chỉ còn xám; nền đã đen hoàn toàn nên ngưỡng thấp vẫn sạch
        return len(ys), (float(ys.mean()) / img.shape[0] if len(ys) else -1.0)

    @staticmethod
    def _den_hoan_toan() -> list:
        return [EditRegion(x=0.0, y=0.0, w=1.0, h=1.0, mode="box")]

    def test_reels_is_one_encode_and_the_subtitles_are_drawn_at_the_output_size(self):
        job, lenh, kich_thuoc = self._run(AutoEdit(format="reels", regions=self._den_hoan_toan()))
        self.assertEqual(sum(1 for c in lenh if str(c[-1]).endswith(("out.mp4", "dub.mp4"))), 1, "đổi khung vẫn chỉ MỘT lần mã hoá")
        self.assertFalse(any(str(c[-1]).endswith("dub.mp4") for c in lenh))
        self.assertEqual(kich_thuoc, [(720, 1280)], "ảnh phụ đề vẽ theo cỡ khung 9:16 (khung 720 vì nguồn 640x360), không theo cỡ nguồn")
        file = Path(job["files"]["video-edited"][0])
        diem, hang = self._tam_chu(_anh_xam(file, 1.0, 108, 192))
        self.assertGreater(diem, 30, "chữ phụ đề thấy rõ trên khung 9:16")
        self.assertGreater(hang, 0.7, "không đặt dải phụ đề: chữ nằm ở đáy khung 9:16")
        self.assertLess(self._tam_chu(_anh_xam(file, 2.25, 108, 192))[0], 10, "giữa hai dòng không có chữ")

    def test_subtitles_land_where_the_covered_band_ends_up_in_the_new_frame(self):
        """Dải phụ đề gốc bị che ở 50% đến 70% chiều cao nguồn (640x360); đổi sang 9:16 với nền mờ, hình nguồn nằm giữa khung (34% đến 66%) nên dải che nằm ở
        50% đến 56%: phụ đề mới phải rơi đúng đó chứ không phải đáy khung."""
        from backend.dung_video.models.tu_dong_chinh_sua import CoverSubs
        job, _, kich_thuoc = self._run(AutoEdit(format="reels", regions=self._den_hoan_toan()), cover_subs=CoverSubs(auto=False, top=0.5, height=0.2))
        self.assertEqual(kich_thuoc, [(720, 1280)])
        diem, hang = self._tam_chu(_anh_xam(Path(job["files"]["video-edited"][0]), 1.0, 108, 192))
        self.assertGreater(diem, 30)
        self.assertTrue(0.47 < hang < 0.6, f"chữ phải nằm quanh 53% chiều cao khung ra, đang ở {hang:.2f}")

    def test_crop_is_merged_and_the_subtitles_follow_the_cropped_size(self):
        from backend.dung_video.models.chinh_sua import EditCrop
        job, lenh, kich_thuoc = self._run(AutoEdit(crop=EditCrop(x=0.0, y=0.0, w=0.5, h=1.0, scale=False), regions=self._den_hoan_toan()))
        self.assertFalse(any(str(c[-1]).endswith("dub.mp4") for c in lenh), "cắt khung hình cũng gộp, không có dub.mp4")
        self.assertEqual(kich_thuoc, [(320, 360)], "ảnh phụ đề vẽ theo cỡ hình đã cắt")
        file = Path(job["files"]["video-edited"][0])
        diem, _ = self._tam_chu(_anh_xam(file, 1.0, 64, 72))
        self.assertGreater(diem, 5, "phụ đề thấy trên hình đã cắt")


class AnhXaYTest(unittest.TestCase):
    """`bien_tap.anh_xa_y_dau_ra`: vị trí dọc của hình nguồn → vị trí dọc của khung ra, theo đúng các bước của `_loc_hinh`."""

    def _anh_xa(self, **kw):
        from backend.dung_video.models.chinh_sua import EditJob
        from backend.dung_video.services import bien_tap
        return bien_tap.anh_xa_y_dau_ra(EditJob(name="x", output="mp4", **kw), 640, 360)

    def test_no_geometry_change_has_no_mapping(self):
        self.assertIsNone(self._anh_xa())

    def test_blur_and_pad_centre_the_picture(self):
        for fit in ("blur", "pad"):
            xa = self._anh_xa(format="reels", fit=fit)
            self.assertAlmostEqual(xa(0.0), 0.3418, places=3)         # 640x360 vừa chiều rộng 1080 → cao 607,5, lệch (1920-607,5)/2
            self.assertAlmostEqual(xa(1.0), 0.6582, places=3)
            self.assertAlmostEqual(xa(0.5), 0.5, places=3)

    def test_crop_fit_fills_the_frame_height(self):
        xa = self._anh_xa(format="reels", fit="crop")
        self.assertAlmostEqual(xa(0.0), 0.0, places=3)
        self.assertAlmostEqual(xa(1.0), 1.0, places=3)

    def test_same_ratio_frame_is_a_plain_scale(self):
        xa = self._anh_xa(format="youtube")
        self.assertAlmostEqual(xa(0.25), 0.25, places=3)

    def test_crop_shifts_and_stretches_the_vertical_axis(self):
        from backend.dung_video.models.chinh_sua import EditCrop
        xa = self._anh_xa(crop=EditCrop(x=0.0, y=0.25, w=1.0, h=0.5, scale=False))
        self.assertAlmostEqual(xa(0.25), 0.0, places=3)
        self.assertAlmostEqual(xa(0.75), 1.0, places=3)
        self.assertAlmostEqual(xa(0.5), 0.5, places=3)


if __name__ == "__main__":
    unittest.main()
