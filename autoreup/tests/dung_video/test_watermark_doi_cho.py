"""Watermark chữ dời chỗ ngẫu nhiên mỗi vài phút (14/11/2026, người dùng: "không đứng yên một chỗ mà khoảng 5 phút dịch chuyển random một chỗ khác trên màn hình"):
`bien_tap.vi_tri_doi_cho`, `bieu_thuc_theo_doan`, biểu thức x/y trong bộ lọc overlay, mặc định của chỉnh sửa tự động và một lần chạy ffmpeg thật."""

import json
import math
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from backend.dung_video.models.chinh_sua import EditJob, EditWatermark
from backend.dung_video.models.tu_dong_chinh_sua import AutoEdit
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.dung_video.services import bien_tap, quy_trinh_chuan
from backend.shared.constants.cau_hinh import FFMPEG, FFPROBE
from backend.phu_de.services import dot_phu_de
from backend.tu_dong_hoa.services import quy_trinh

VIDEO = ("/tmp/v.mp4", "mp4", {"has_video": True, "vcodec": "h264", "acodec": "aac"})


def fc_cua(duration, **wm) -> str:
    """Chuỗi -filter_complex của một lần chỉnh sửa chỉ có watermark, video dài `duration` giây."""
    req = EditJob(name="x", output="mp4", watermark={"text": "@kenh", **wm})
    with tempfile.TemporaryDirectory() as d:
        cmd = bien_tap._build_ffmpeg(Path(d), req, VIDEO, None, float(duration), 1920, 1080)
    return cmd[cmd.index("-filter_complex") + 1]


class ViTriTest(unittest.TestCase):
    def test_first_segment_is_the_chosen_spot_and_every_move_is_far_enough(self):
        vt = bien_tap.vi_tri_doi_cho(0.04, 0.95, 30, random.Random(7))
        self.assertEqual(len(vt), 30)
        self.assertEqual(vt[0], (0.04, 0.95))
        for (ax, ay), (bx, by) in zip(vt, vt[1:]):
            self.assertGreaterEqual(math.hypot(ax - bx, ay - by), bien_tap.WM_DOI_CHO_CACH_TOI_THIEU - 1e-9)
        self.assertTrue(all(0 <= x <= 1 and 0 <= y <= 1 for x, y in vt), "luôn nằm trong khung hình")

    def test_positions_really_vary(self):
        vt = bien_tap.vi_tri_doi_cho(0.5, 0.5, 40, random.Random(1))
        self.assertGreater(len({round(x, 2) for x, _ in vt}), 20)
        self.assertGreater(len({round(y, 2) for _, y in vt}), 20)

    def test_one_segment_is_just_the_start(self):
        self.assertEqual(bien_tap.vi_tri_doi_cho(0.1, 0.2, 1), [(0.1, 0.2)])
        self.assertEqual(bien_tap.vi_tri_doi_cho(0.1, 0.2, 0), [(0.1, 0.2)])


class BieuThucTest(unittest.TestCase):
    @staticmethod
    def danh_gia(bt: str, t: float) -> float:
        """Tính biểu thức if(lt(t,B),a,b) bằng Python (chỉ cú pháp mà bieu_thuc_theo_doan sinh ra)."""
        py = bt.replace("if(", "_if(").replace("lt(", "_lt(")
        return eval(py, {"_if": lambda c, a, b: a if c else b, "_lt": lambda a, b: a < b, "t": t})

    def test_each_segment_gets_its_own_value_and_the_last_runs_on(self):
        gia_tri = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
        bt = bien_tap.bieu_thuc_theo_doan(gia_tri, 300)
        for k, v in enumerate(gia_tri):
            self.assertAlmostEqual(self.danh_gia(bt, k * 300 + 1), v, places=3, msg=f"đoạn {k}")
            self.assertAlmostEqual(self.danh_gia(bt, (k + 1) * 300 - 0.5), v, places=3)
        self.assertAlmostEqual(self.danh_gia(bt, 99999), 0.7, places=3, msg="hết mốc thì giữ vị trí cuối")

    def test_expression_depth_stays_small_for_very_long_videos(self):
        bt = bien_tap.bieu_thuc_theo_doan([i / 400 for i in range(400)], 300)
        sau = deepest = 0
        for ch in bt:
            sau += ch == "("
            deepest = max(deepest, sau)
            sau -= ch == ")"
        self.assertLess(deepest, 40, "cây nhị phân, không lồng hàng trăm tầng")

    def test_single_value_is_a_plain_number(self):
        self.assertEqual(bien_tap.bieu_thuc_theo_doan([0.25], 300), "0.2500")


class BoLocTest(unittest.TestCase):
    def test_without_the_option_the_watermark_stays_put_as_before(self):
        fc = fc_cua(3600)
        self.assertIn("overlay=(W-w)*0.0400:(H-h)*0.9500:shortest=1", fc, "tab Chỉnh sửa tay (không có trường) vẫn đứng yên, chuỗi lọc y như cũ")
        self.assertNotIn("if(lt(t", fc)

    def test_zero_means_fixed(self):
        self.assertNotIn("if(lt(t", fc_cua(3600, move_every_min=0))

    def test_a_long_video_gets_a_moving_expression_quoted_for_ffmpeg(self):
        fc = fc_cua(3600, move_every_min=5)
        self.assertIn("overlay='(W-w)*if(lt(t,", fc)
        self.assertIn(":'(H-h)*if(lt(t,", fc)
        self.assertEqual(fc.count("if(lt(t,"), 2 * 11, "3600 giây / 300 giây = 12 đoạn = 11 mốc cho mỗi trục")
        self.assertIn("shortest=1", fc)

    def test_a_video_shorter_than_one_period_does_not_move(self):
        fc = fc_cua(240, move_every_min=5)
        self.assertNotIn("if(lt(t", fc)
        self.assertIn("overlay=(W-w)*0.0400:(H-h)*0.9500", fc)

    def test_filter_graph_still_parses_as_one_chain_per_step(self):
        """Dấu phẩy trong biểu thức nằm trong nháy đơn nên không tách chuỗi lọc: số bước ngăn bởi dấu ; không đổi."""
        so_buoc_dung_yen = fc_cua(3600).count(";")
        self.assertEqual(fc_cua(3600, move_every_min=5).count(";"), so_buoc_dung_yen)


class MacDinhTuDongTest(unittest.TestCase):
    def test_model_field_is_optional_and_unset_by_default(self):
        self.assertIsNone(EditWatermark(text="x").move_every_min)
        self.assertEqual(EditWatermark(text="x", move_every_min=0).move_every_min, 0)
        with self.assertRaises(ValueError):
            EditWatermark(text="x", move_every_min=-1)
        with self.assertRaises(ValueError):
            EditWatermark(text="x", move_every_min=61)

    def test_default_period_is_five_minutes(self):
        self.assertEqual(bien_tap.WM_DOI_CHO_MAC_DINH_PHUT, 5.0)

    def test_old_workflow_signature_does_not_change(self):
        """Quy trình cũ có watermark nhưng chưa có trường này: bản lưu không thêm `move_every_min`, nên chữ ký công đoạn Chỉnh sửa giữ nguyên (video đã xử lý không STALE)."""
        o = WorkflowOptions(langs=["vi"], render=True, save_product=True, auto_edit=AutoEdit(watermark=EditWatermark(text="@kenh")))
        d = quy_trinh._options_dict(o)
        self.assertNotIn("move_every_min", d["auto_edit"]["watermark"])
        item = {"id": "a1", "size": 1}
        goc = quy_trinh_chuan.signatures(item, d)["edit"]
        o2 = WorkflowOptions(langs=["vi"], render=True, save_product=True, auto_edit=AutoEdit(watermark=EditWatermark(text="@kenh", move_every_min=5)))
        self.assertNotEqual(quy_trinh_chuan.signatures(item, quy_trinh._options_dict(o2))["edit"], goc, "đổi chu kỳ dời chỗ thì làm lại bước chỉnh sửa")

    def test_explicit_value_is_kept(self):
        o = WorkflowOptions(langs=["vi"], render=True, save_product=True, auto_edit=AutoEdit(watermark=EditWatermark(text="@kenh", move_every_min=0)))
        self.assertEqual(quy_trinh._options_dict(o)["auto_edit"]["watermark"]["move_every_min"], 0)


@unittest.skipUnless(FFMPEG and FFPROBE and dot_phu_de.available(), "cần ffmpeg, ffprobe và Pillow")
class FfmpegThatTest(unittest.TestCase):
    """Chạy ffmpeg thật: biểu thức dời chỗ hợp lệ và chữ THẬT SỰ nằm ở chỗ khác sau mỗi chu kỳ."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.src = self.d / "src.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=640x360:d=19:r=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.src)], check=True)

    def _khung(self, path: Path, giay: float):
        raw = subprocess.run([FFMPEG, "-v", "error", "-ss", str(giay), "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True, check=True).stdout
        return raw

    @staticmethod
    def _tam_chu(raw: bytes, w=640, h=360):
        """Tâm của vùng sáng (chữ trắng trên nền đen), theo tỉ lệ 0..1."""
        xs = ys = n = 0
        for i, v in enumerate(raw):
            if v > 128:
                xs += i % w
                ys += i // w
                n += 1
        return (xs / n / w, ys / n / h) if n else None

    def test_text_moves_after_each_period(self):
        probe = {"has_video": True, "vcodec": "h264", "acodec": None}
        req = EditJob(name="x", output="mp4", mute=True, watermark={"text": "WWWW", "x": 0.0, "y": 0.0, "size": 20, "opacity": 1.0, "outline": 0, "move_every_min": 0.1})   # 6 giây một đoạn
        cmd = bien_tap._build_ffmpeg(self.d, req, (str(self.src), "mp4", probe), None, None, 640, 360)
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        out = self.d / "out.mp4"
        dai = float(json.loads(subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(out)], capture_output=True, text=True, check=True).stdout)["format"]["duration"])
        self.assertGreater(dai, 18)
        c0, c1, c2 = (self._tam_chu(self._khung(out, g)) for g in (2.0, 8.0, 14.0))
        self.assertTrue(all(c is not None for c in (c0, c1, c2)), "thấy chữ ở cả ba đoạn")
        self.assertLess(c0[0], 0.2, "đoạn đầu ở đúng góc trên trái đã chọn")
        self.assertLess(c0[1], 0.2)
        for a, b in ((c0, c1), (c1, c2)):
            self.assertGreater(math.hypot(a[0] - b[0], a[1] - b[1]), 0.1, f"chữ phải dời chỗ giữa hai đoạn: {a} -> {b}")


if __name__ == "__main__":
    unittest.main()
