"""Thứ tự trong lệnh ffmpeg gộp của bước dựng (14/11/2026, người dùng: "logo và watermark đứng trước, phụ đề đứng sau cùng", mã hoá một lần):
che dải phụ đề gốc → chỉnh sửa tự động (che vùng, logo, watermark) → ĐỐT PHỤ ĐỀ MỚI sau cùng. Chạy ffmpeg thật."""

from pathlib import Path
import unittest
from unittest import mock

from backend.mo_hinh import AutoEdit, DubJob, EditRegion, EditSource, EditWatermark
from backend.services.giong_noi import long_tieng

from tests.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase
from tests.test_gop_chinh_sua import _khung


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


if __name__ == "__main__":
    unittest.main()
