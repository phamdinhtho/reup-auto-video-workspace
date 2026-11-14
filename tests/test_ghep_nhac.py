"""Quy trình 2: nhạc nền khi ghép video (editor._build_compose). Phần lệnh không cần ffmpeg; phần chạy thật dùng ffmpeg nếu có."""

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from fastapi import HTTPException

from backend.dung_video.models.chinh_sua import ComposeJob, EditSource
from backend.dung_video.services import bien_tap

SRC = EditSource(kind="upload", ref="x")                  # chỉ để thoả schema; _build_compose nhận đường dẫn đã resolve


def _req(**kw):
    return ComposeJob(clips=[SRC], audio=SRC, **kw)


def _clip(path="clip.mp4", dur=10.0):
    return (path, "mp4", {"has_video": True, "has_audio": False, "duration": dur, "width": 1280, "height": 720})


def _aud(path="voice.m4a", dur=8.0):
    return (path, "m4a", {"has_video": False, "has_audio": True, "duration": dur})


class ComposeCommandTest(unittest.TestCase):
    def build(self, req, clips, audio, music=None):
        with tempfile.TemporaryDirectory() as d:
            cmd, length, _ = bien_tap._build_compose(Path(d), req, clips, audio, music)
        return [str(c) for c in cmd], length

    @staticmethod
    def graph(cmd):
        return cmd[cmd.index("-filter_complex") + 1]

    def test_without_music_maps_the_source_audio_directly(self):
        cmd, _ = self.build(_req(), [_clip()], _aud())
        self.assertNotIn("-stream_loop", cmd)
        self.assertEqual(cmd[cmd.index("-map", cmd.index("-map") + 1) + 1], "1:a:0")
        self.assertNotIn("amix", self.graph(cmd))

    def test_music_adds_looped_input_and_mix(self):
        cmd, length = self.build(_req(music=SRC, music_volume=0.4), [_clip()], _aud(), _aud("bg.mp3", 3.0))
        self.assertEqual(cmd.count("-i"), 3)                       # 1 clip + âm thanh + nhạc
        i = cmd.index("-stream_loop")
        self.assertEqual((cmd[i + 1], cmd[i + 2], cmd[i + 3]), ("-1", "-i", "bg.mp3"))   # nhạc ngắn hơn video thì lặp
        g = self.graph(cmd)
        self.assertIn("[1:a:0]", g)                                # giọng
        self.assertIn("[2:a:0]", g)                                # nhạc
        self.assertIn("volume=0.400", g)
        self.assertIn("amix=inputs=2:duration=first", g)
        self.assertIn("apad", g)                                   # đệm im lặng để amix không đẩy to nhạc khi giọng hết
        self.assertIn(f"atrim=0:{length:.2f}", g)
        self.assertEqual(cmd[len(cmd) - cmd[::-1].index("-map") ], "[aout]")

    def test_music_index_follows_looped_clips(self):
        # clip 3 giây, âm thanh 8 giây, fit=loop: clip lặp 3 lần nên nhạc là đầu vào số 4
        cmd, _ = self.build(_req(fit="loop", music=SRC), [_clip(dur=3.0)], _aud(dur=8.0), _aud("bg.mp3", 20.0))
        self.assertEqual(cmd.count("-i"), 5)
        g = self.graph(cmd)
        self.assertIn("[3:a:0]", g)                                # giọng sau 3 lần lặp clip
        self.assertIn("[4:a:0]", g)

    def test_zero_volume_or_missing_music_means_off(self):
        for req, music in ((_req(music=SRC, music_volume=0), _aud("bg.mp3")), (_req(music=SRC), None)):
            cmd, _ = self.build(req, [_clip()], _aud(), music)
            self.assertNotIn("-stream_loop", cmd)
            self.assertNotIn("amix", self.graph(cmd))

    def test_music_file_without_audio_is_rejected(self):
        with self.assertRaises(HTTPException) as ctx:
            self.build(_req(music=SRC), [_clip()], _aud(), ("pic.mp4", "mp4", {"has_video": True, "has_audio": False, "duration": 5}))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_music_volume_is_bounded_by_schema(self):
        with self.assertRaises(ValueError):
            _req(music=SRC, music_volume=1.5)


FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


@unittest.skipUnless(FFMPEG and FFPROBE, "cần ffmpeg và ffprobe")
class ComposeRealFfmpegTest(unittest.TestCase):
    """Chạy lệnh dựng được bằng ffmpeg thật trên media sinh ra tại chỗ và đo mức âm thanh của kết quả."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls._tmp.name)
        cls.clip = cls._gen("clip.mp4", ["-f", "lavfi", "-i", "color=c=blue:s=320x180:r=15:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p"])
        cls.silence = cls._gen("silence.m4a", ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1", "-c:a", "aac"])
        cls.music = cls._gen("music.m4a", ["-f", "lavfi", "-i", "sine=frequency=440:duration=5", "-c:a", "aac"])
        # Giọng thật 3 giây. Phải là stereo: mono được nâng lên stereo với mỗi kênh nhỏ đi 3 dB (bảo toàn công suất) nên so mức
        # theo kênh sẽ lệch dù không có lỗi gì.
        cls.tone = cls._gen("tone.m4a", ["-f", "lavfi", "-i", "sine=frequency=880:duration=3", "-ac", "2", "-c:a", "aac"])
        cls.short = cls._gen("short.m4a", ["-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac"])   # ngắn hơn video 3 giây

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def _gen(cls, name, args):
        out = cls.dir / name
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args, str(out)], check=True)
        return out

    def compose(self, name, fit="video", music=True, volume=0.5, music_file=None, voice_file=None, voice_dur=1.0):
        clip = (self.clip, "mp4", {"has_video": True, "has_audio": False, "duration": 3.0, "width": 320, "height": 180})
        voice = (voice_file or self.silence, "m4a", {"has_video": False, "has_audio": True, "duration": voice_dur})
        bg = (music_file or self.music, "m4a", {"has_video": False, "has_audio": True, "duration": 5.0}) if music else None
        job = self.dir / name
        job.mkdir()
        req = _req(fit=fit, music=SRC if music else None, music_volume=volume)
        cmd, _, _ = bien_tap._build_compose(job, req, [clip], voice, bg)
        subprocess.run([str(c) for c in cmd], check=True, capture_output=True)
        return job / "out.mp4"

    @staticmethod
    def level(path, start, dur):
        """Mức trung bình (dB) của đoạn [start, start+dur] của âm thanh."""
        r = subprocess.run([FFMPEG, "-hide_banner", "-ss", str(start), "-t", str(dur), "-i", str(path), "-vn", "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"mean_volume:\s*(-?[\d.]+|-inf) dB", r.stderr)
        if not m:
            return -200.0
        return -200.0 if m.group(1) == "-inf" else float(m.group(1))

    def test_music_is_audible_in_the_result(self):
        out = self.compose("with", music=True)
        self.assertGreater(self.level(out, 0.1, 0.5), -45)          # giọng im lặng nên có tiếng là do nhạc

    def test_music_off_keeps_the_result_silent(self):
        out = self.compose("without", music=False)
        self.assertLess(self.level(out, 0.1, 0.5), -80)

    def test_music_continues_at_the_same_level_after_the_voice_ends(self):
        # Giọng chỉ dài 1 giây, video 3 giây. Thiếu apad thì âm thanh dừng hẳn khi giọng hết (duration=first);
        # chỉ dùng duration=longest mà không đệm thì nhạc lại bị amix đẩy to gấp đôi. Cả hai đều phải bị bắt.
        out = self.compose("tail", fit="video")
        before = self.level(out, 0.3, 0.4)
        after = self.level(out, 1.3, 0.4)
        self.assertGreater(after, -60, f"âm thanh dừng khi giọng hết: {after} dB")
        self.assertLessEqual(after, before + 0.5, f"nhạc to lên sau khi giọng hết: {before} dB -> {after} dB")

    def test_main_audio_keeps_its_level_when_music_is_mixed_in(self):
        # Giọng thật (sine 880 Hz); nhạc rất nhỏ để gần như không đóng góp: mức phải giữ nguyên. amix chia mỗi lớp cho 2,
        # nên thiếu bước nhân lại 2 thì giọng tụt 6 dB.
        plain = self.compose("voice_plain", fit="audio", music=False, voice_file=self.tone, voice_dur=3.0)
        mixed = self.compose("voice_mixed", fit="audio", music=True, volume=0.02, voice_file=self.tone, voice_dur=3.0)
        a, b = self.level(plain, 0.2, 1.0), self.level(mixed, 0.2, 1.0)
        self.assertLess(abs(a - b), 1.5, f"mức giọng đổi: {a} dB -> {b} dB")

    def test_music_loops_to_cover_a_longer_video(self):
        # nhạc chỉ dài 1 giây, video 3 giây: đoạn 1,6 - 2,0 giây chỉ có tiếng nếu nhạc được lặp lại
        out = self.compose("loop", fit="video", music_file=self.short)
        self.assertGreater(self.level(out, 1.6, 0.4), -60)


if __name__ == "__main__":
    unittest.main()
