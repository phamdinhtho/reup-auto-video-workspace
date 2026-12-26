"""B1 của docs/memory/toi-uu-quy-trinh.md: chỉnh sửa tự động được gộp vào lệnh ffmpeg của bước dựng video (MỘT lần mã hoá thay vì hai).
Chạy thật (ffmpeg thật, giọng và dịch giả): so hình và tiếng với đường hai lượt, kiểm các trường hợp quay về hai lượt và bộ nhớ đệm."""

from pathlib import Path
import subprocess
import unittest
from unittest import mock

import numpy as np

from backend.dung_video.models.chinh_sua import EditRegion, EditSource, EditWatermark
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.giong_noi.models.long_tieng import DubJob
from backend.dung_video.services import bien_tap, quy_trinh_chuan
from backend.giong_noi.services import long_tieng
from backend.shared.tac_vu import co_so_tac_vu
from backend.kho_video.services import kho as lib

from tests.ho_tro.moi_truong_long_tieng import FFMPEG, HAVE_FFMPEG, DubEnvCase


def _cfg(**kw) -> AutoEdit:
    """Một vùng che hộp đen ở góc phải trên (chỗ chắc chắn đổi hình) + chữ watermark: cả hai chạy bằng bộ lọc ffmpeg, không cần OCR."""
    return AutoEdit(regions=[EditRegion(x=0.7, y=0.0, w=0.3, h=0.2, mode="box")],
                    watermark=EditWatermark(text="THU", x=0.05, y=0.9, size=20), **kw)


def _khung(path: Path, giay: float) -> np.ndarray:
    """Một khung hình xám 320x180 tại `giay` (để so hai video có cùng nội dung)."""
    r = subprocess.run([FFMPEG, "-v", "error", "-ss", str(giay), "-i", str(path), "-frames:v", "1", "-vf", "scale=320:180", "-pix_fmt", "gray",
                        "-f", "rawvideo", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.int16).reshape(180, 320)


def _pcm(path: Path) -> np.ndarray:
    r = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float64)


def _lech_tieng(a: Path, b: Path) -> float:
    """Độ lệch mốc (giây) của tiếng video `a` so với `b`, bằng tương quan chéo trên 2 giây đầu (dương = `a` trễ hơn). Cùng nội dung thì 0."""
    x, y = _pcm(a), _pcm(b)
    n = min(len(x), len(y), 16000)
    x, y = x[:n] - x[:n].mean(), y[:n] - y[:n].mean()
    c = np.fft.irfft(np.fft.rfft(x, 2 * n) * np.conj(np.fft.rfft(y, 2 * n)))
    lag = int(np.argmax(c))
    return (lag - 2 * n if lag > n else lag) / 8000.0


@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class GopChinhSuaTest(DubEnvCase):
    def _run(self, auto_edit=None, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=[[0.0, 2.0, "你好"], [2.5, 2.0, "再见"]], src_lang="zh",
                     langs=["vi"], keep_original=False, render=True, name="thu", duration=6, auto_edit=auto_edit or _cfg(), **kw)
        return self.wait_job(long_tieng.create_dub_job(req))

    def _spy(self):
        seen: list = []
        real = long_tieng._chay_tien_trinh

        def spy(job, cmd, *a, **kw):
            seen.append(Path(str(cmd[-1])).name)
            return real(job, cmd, *a, **kw)
        return mock.patch.object(long_tieng, "_chay_tien_trinh", spy), seen

    def test_one_encode_gives_the_same_picture_and_sound_as_two_passes(self):
        patch, seen = self._spy()
        with patch:
            gop = self._run()
            self.assertEqual(gop["status"], "done", gop.get("error"))
            self.assertEqual(seen.count("out.mp4"), 1)
            self.assertEqual(seen.count("dub.mp4"), 0, "gộp thì không có lần mã hoá dub.mp4 riêng")
            self.assertIn("video-edited", gop["files"])
            self.assertNotIn("video", gop["files"])
            self.assertTrue(gop["result"]["has_edited"])
            self.assertIsNotNone(gop["result"]["qc"])
            self.assertGreater(gop["result"]["qc"]["max_volume"], -50)
            buoc = {b["key"]: b for b in gop["steps"]}
            self.assertEqual(buoc["edit"]["status"], "done")
            self.assertIn("gộp", buoc["edit"]["name"])
            # từng thao tác chỉnh sửa vẫn được liệt kê dù đã gộp vào lần mã hoá của bước dựng, theo thứ tự chạy thật và không ghi giờ riêng
            thao_tac = {k: b for k, b in buoc.items() if k.startswith("sua-")}
            self.assertEqual(list(thao_tac), ["sua-regions", "sua-watermark"])
            self.assertEqual({b["status"] for b in thao_tac.values()}, {"done"})
            self.assertTrue(all(b["seconds"] is None and b["started"] is None for b in thao_tac.values()))
            self.assertEqual(thao_tac["sua-regions"]["detail"], "1 vùng: 1 hộp đen")
            self.assertIn("gộp", buoc["render"]["phases"][-1]["text"] if buoc["render"].get("phases") else "gộp")
            # bước dựng cũng liệt kê từng việc của nó; không bật in phụ đề thì tên bước không nhắc phụ đề và việc in phụ đề ghi rõ là đang tắt (29/11/2026)
            self.assertEqual(buoc["render"]["name"], "Dựng video (lồng tiếng)")
            dung = {k: b for k, b in buoc.items() if k.startswith("dung-")}
            self.assertEqual(list(dung), ["dung-phu-de", "dung-tieng", "dung-ma-hoa"])
            self.assertEqual(dung["dung-phu-de"]["status"], "skip")
            self.assertEqual((dung["dung-tieng"]["status"], dung["dung-tieng"]["detail"]), ("done", "Tiếng Việt (lồng tiếng)"))
            self.assertEqual(dung["dung-ma-hoa"]["detail"], "Mã hoá lại hình H.264 (crf 20), cùng lượt với chỉnh sửa tự động")
            gop_file = Path(gop["files"]["video-edited"][0])
            # làm lại bằng đường hai lượt (xoá bản dựng và chỉnh sửa đã lưu, tắt gộp) rồi so từng khung
            quy_trinh_chuan.invalidate("a1", "render")
            seen.clear()
            with mock.patch.object(long_tieng, "GOP_CHINH_SUA", False):
                hai = self._run()
            self.assertEqual(hai["status"], "done", hai.get("error"))
            self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (1, 1))
            self.assertIn("video", hai["files"])
            hai_file = Path(hai["files"]["video-edited"][0])
        a, b = co_so_tac_vu._do_file(str(gop_file)), co_so_tac_vu._do_file(str(hai_file))
        self.assertEqual((a["width"], a["height"]), (b["width"], b["height"]))
        self.assertAlmostEqual(a["duration"], b["duration"], delta=0.15)
        self.assertEqual(a.get("acodec"), b.get("acodec"))
        for giay in (0.5, 2.0, 4.5):
            fa, fb = _khung(gop_file, giay), _khung(hai_file, giay)
            # Đã đo (video mẫu testsrc): gộp và hai lượt cho khung giống hệt (sai khác trung bình 0,00), còn lệch MỘT khung hình (40 ms) cùng video cho 0,35 đến 0,41;
            # ngưỡng 0,25 vừa không báo sai vì nhiễu mã hoá vừa bắt được lệch mốc thời gian một khung hình giữa phụ đề, mặt nạ che và hình
            self.assertLess(float(np.abs(fa - fb).mean()), 0.25, f"khung ở {giay}s khác giữa gộp và hai lượt")
            self.assertLess(float(fa[:30, 240:].mean()), 25, "vùng che hộp đen ở góc phải trên phải gần đen")      # 20% cao, 30% rộng của 320x180
            self.assertGreater(float(_khung(gop_file, giay)[100:].std()), 0)                                        # phần còn lại vẫn là hình

    def test_logo_and_corner_scan_run_inside_the_merged_encode(self):
        """Đúng cấu hình đang dùng thật: logo trong thư viện + dò chữ ở góc (OCR chạy TRƯỚC lệnh ffmpeg, trên video nguồn) rồi một lần mã hoá."""
        from backend.dung_video.models.tu_dong_chinh_sua import AutoEditLogo, CoverCorners
        from backend.dung_video.services import thu_vien_logo as tv
        from tests.dung_video.test_thu_vien_logo import _png
        with mock.patch.object(tv, "THU_MUC", self.base / "thu_vien"):
            ma = tv.luu(_png(60, 60, (255, 0, 0, 255)), "do.png")["id"]
            patch, seen = self._spy()
            with patch:
                job = self._run(AutoEdit(logo=AutoEditLogo(position="br", size=20, opacity=1.0, file=ma), cover_corners=CoverCorners(corners=["tl", "tr"])))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (0, 1), "dò góc + logo vẫn chỉ MỘT lần mã hoá")
        self.assertIsNone(job["result"]["edit_error"])
        self.assertIn("scan-corners", {b["key"] for b in job["steps"]}, "bước dò chữ ở góc vẫn được ghi (công đoạn chỉnh sửa vẫn có chi tiết)")
        thao_tac = {b["key"]: b["status"] for b in job["steps"] if b["key"].startswith("sua-")}
        self.assertEqual(thao_tac["sua-logo"], "done")
        self.assertIn(thao_tac["sua-corners"], ("done", "skip"), "che góc: làm thật khi thấy chữ, bỏ qua (kèm lý do) khi không thấy chữ nào")
        r = subprocess.run([FFMPEG, "-v", "error", "-ss", "2", "-i", str(Path(job["files"]["video-edited"][0])), "-frames:v", "1", "-vf", "scale=320:180",
                            "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True)
        anh = np.frombuffer(r.stdout, dtype=np.uint8).reshape(180, 320, 3).astype(np.int16)
        o = anh[130:155, 270:295]                                       # giữa logo đỏ 64px ở góc dưới phải (cách mép 2% chiều rộng)
        self.assertGreater(float(o[..., 0].mean()), 200)
        self.assertLess(float(o[..., 1].mean()), 60)
        self.assertLess(float(o[..., 2].mean()), 60)

    def test_unchanged_rerun_uses_the_saved_edit_and_does_not_encode_at_all(self):
        patch, seen = self._spy()
        with patch:
            self.assertEqual(self._run()["status"], "done")
            seen.clear()
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual([n for n in seen if n in ("dub.mp4", "out.mp4")], [], "bản chỉnh sửa đã lưu, không dựng lại video nào")
        self.assertTrue(job["result"]["has_edited"])
        self.assertNotIn("video", job["files"])
        self.assertEqual(self.tts_calls, [2])
        self.assertIsNotNone(lib.get_render("a1", "edit"))
        self.assertIsNone(lib.get_render("a1", "dub"), "gộp không lưu video dựng riêng")

    def _so_hai_duong(self, cat: dict, mong_doi_giay: float, **kw_job):
        """Chạy cùng cấu hình bằng đường GỘP rồi đường HAI LƯỢT (xoá bản dựng đã lưu, tắt gộp) và so: một lần mã hoá, thời lượng, từng khung hình, tiếng không lệch mốc."""
        patch, seen = self._spy()
        with patch:
            gop = self._run(_cfg(**cat), **kw_job)
            self.assertEqual(gop["status"], "done", gop.get("error"))
            self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (0, 1), "cắt đầu/cuối vẫn gộp vào MỘT lần mã hoá")
            gop_file = Path(gop["files"]["video-edited"][0])
            quy_trinh_chuan.invalidate("a1", "render")
            seen.clear()
            with mock.patch.object(long_tieng, "GOP_CHINH_SUA", False):
                hai = self._run(_cfg(**cat), **kw_job)
            self.assertEqual(hai["status"], "done", hai.get("error"))
            self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (1, 1))
            hai_file = Path(hai["files"]["video-edited"][0])
        a, b = co_so_tac_vu._do_file(str(gop_file)), co_so_tac_vu._do_file(str(hai_file))
        self.assertAlmostEqual(a["duration"], mong_doi_giay, delta=0.2)
        self.assertAlmostEqual(a["duration"], b["duration"], delta=0.15)
        for giay in (0.4, mong_doi_giay / 2, mong_doi_giay - 0.5):
            fa, fb = _khung(gop_file, giay), _khung(hai_file, giay)
            self.assertLess(float(np.abs(fa - fb).mean()), 0.25, f"khung ở {giay}s của video đã cắt khác giữa gộp và hai lượt")
        lech = _lech_tieng(gop_file, hai_file)
        self.assertLessEqual(abs(lech), 0.005, f"tiếng của đường gộp lệch {lech * 1000:.1f} ms so với đường hai lượt")
        return gop

    def test_trim_both_ends_is_merged_and_matches_two_passes(self):
        self._so_hai_duong({"trim_start": 1, "trim_end": 1}, 4.0)            # nguồn 6 giây

    def test_trim_start_only_is_merged_and_matches_two_passes(self):
        self._so_hai_duong({"trim_start": 1.5}, 4.5)

    def test_trim_end_only_is_merged_and_matches_two_passes(self):
        self._so_hai_duong({"trim_end": 2}, 4.0)

    def test_trim_start_with_a_cut_outro_ends_at_the_cut_point(self):
        """`cut_end` (đoạn kết bị cắt) + cắt đầu: sau khi cắt đầu giờ bị dịch đi, nên điểm kết thúc phải tính theo giờ NGUỒN (5 giây), không phải 5 giây sau điểm cắt đầu."""
        self._so_hai_duong({"trim_start": 1}, 4.0, cut_end=5)

    def test_trim_that_is_too_long_falls_back_and_keeps_the_note(self):
        patch, seen = self._spy()
        with patch:
            job = self._run(_cfg(trim_start=5, trim_end=3))                   # 5 >= 6 - 3: cắt quá dài
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(seen.count("out.mp4"), 0)
        self.assertIn("Cắt bỏ đầu/cuối quá dài", job["result"]["edit_error"])

    def test_frame_change_is_merged_into_one_encode(self):
        """Từ 14/11/2026 đổi khung xuất (Reels 9:16, vuông...) cũng gộp: phụ đề đốt sau cùng nên vẽ được theo cỡ khung đích."""
        patch, seen = self._spy()
        with patch:
            job = self._run(AutoEdit(format="square"))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (0, 1))
        info = co_so_tac_vu._do_file(str(Path(job["files"]["video-edited"][0])))
        self.assertEqual((info["width"], info["height"]), (720, 720))           # nguồn mẫu 720p trở xuống: khung vuông 720 (`bien_tap.khung_xuat`)

    def test_regions_that_follow_an_object_stay_on_the_two_pass_path(self):
        """Vùng tái tạo (`inpaint`) và vùng theo vật thể đi bước OpenCV riêng, ghi file trung gian trước ffmpeg chính: vẫn dựng rồi mới chỉnh sửa."""
        patch, seen = self._spy()
        with patch:
            job = self._run(AutoEdit(regions=[EditRegion(x=0.7, y=0.0, w=0.3, h=0.2, mode="inpaint")]))
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (1, 1))

    def test_switch_off_keeps_the_old_behaviour(self):
        patch, seen = self._spy()
        with patch, mock.patch.object(long_tieng, "GOP_CHINH_SUA", False):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual((seen.count("dub.mp4"), seen.count("out.mp4")), (1, 1))
        self.assertIsNotNone(lib.get_render("a1", "dub"))

    def test_failed_merged_command_falls_back_to_two_passes_with_a_warning(self):
        patch, seen = self._spy()
        real = bien_tap._loc_hinh

        def hong(*a, **kw):
            dau_vao, steps, src, soft, sub = real(*a, **kw)
            return dau_vao, [*steps, f"{src}khong_co_bo_loc_nay[loi]"], "[loi]", soft, sub       # ffmpeg từ chối: bộ lọc không tồn tại

        with patch, mock.patch.object(long_tieng, "_loc_hinh", hong):
            job = self._run()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(seen.count("out.mp4"), 2, "một lần gộp hỏng rồi một lần chỉnh sửa riêng")
        self.assertEqual(seen.count("dub.mp4"), 1)
        self.assertTrue(job["result"]["has_edited"])
        self.assertIsNone(job["result"]["edit_error"])
        self.assertTrue(any("Gộp chỉnh sửa vào bước dựng bị lỗi" in w for w in job["result"]["warnings"]), job["result"]["warnings"])
        self.assertIn("video", job["files"])

    def test_cancel_during_the_merged_encode_is_not_swallowed_by_the_fallback(self):
        real = long_tieng._chay_tien_trinh

        def huy(job, cmd, *a, **kw):
            job["cancel"] = True                               # người dùng bấm huỷ lúc đang mã hoá
            return real(job, cmd, *a, **kw)
        with mock.patch.object(long_tieng, "_chay_tien_trinh", huy):
            job = self._run()
        self.assertEqual(job["status"], "error")
        self.assertIn("huỷ", (job.get("error") or "").lower())


class DoiTenNhanTest(unittest.TestCase):
    def test_renames_only_intermediate_labels(self):
        buoc = ["[gsrc]split[s0a][s0b];[s0b]crop=10:10:0:0[s0c];[s0a][s0c]overlay=0:0[r0]", "[r0][3:v]overlay=1:2:shortest=1[vout]", "[0:v:0]null[x]"]
        ra = bien_tap.doi_ten_nhan(buoc, "e_", giu=("gsrc",))
        self.assertEqual(ra[0], "[gsrc]split[e_s0a][e_s0b];[e_s0b]crop=10:10:0:0[e_s0c];[e_s0a][e_s0c]overlay=0:0[e_r0]")
        self.assertEqual(ra[1], "[e_r0][3:v]overlay=1:2:shortest=1[e_vout]")      # nhãn đầu vào [3:v] giữ nguyên
        self.assertEqual(ra[2], "[0:v:0]null[e_x]")


if __name__ == "__main__":
    unittest.main()
