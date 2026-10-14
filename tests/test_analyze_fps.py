"""Chọn bản theo tốc độ khung hình tối đa (MAX_FPS / LIBRARY_MAX_FPS) ở services/analyze.py, yt-dlp được thay bằng giả."""

import unittest
from unittest import mock

from backend import config
from backend.services import analyze


def _fmt(height, fps, ext="mp4", vcodec="avc1", acodec="none", url=None):
    return {"url": url or f"https://cdn/{height}p{fps}.{ext}", "protocol": "https", "height": height, "fps": fps,
            "ext": ext, "vcodec": vcodec, "acodec": acodec, "tbr": height}


AUDIO = {"url": "https://cdn/a.m4a", "protocol": "https", "vcodec": "none", "acodec": "mp4a", "ext": "m4a", "abr": 128}


class FakeYDL:
    """Thay yt_dlp.YoutubeDL: trả sẵn một `info`, ghi lại format đã yêu cầu."""
    last_opts = None
    info: dict = {}

    def __init__(self, opts):
        FakeYDL.last_opts = opts
        self.cookiejar = mock.Mock(get_cookie_header=lambda url: "")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        return FakeYDL.info


class FormatSelectorTest(unittest.TestCase):
    def test_no_limit_keeps_old_selector(self):
        self.assertEqual(analyze._format_selector(0), "b[height<=?1080][ext=mp4]/b[height<=?1080]")

    def test_limit_is_tried_first_then_falls_back(self):
        sel = analyze._format_selector(30).split("/")
        self.assertEqual(sel[0], "b[height<=?1080][fps<=?30][ext=mp4]")
        self.assertEqual(sel[1], "b[height<=?1080][fps<=?30]")
        self.assertEqual(sel[-1], "b[height<=?1080]")          # không có bản đủ thấp thì vẫn lấy được bản tốt nhất

    def test_fps_rounds_ntsc_and_ignores_unknown(self):
        self.assertEqual((analyze._fps(29.97), analyze._fps(59.94), analyze._fps(None), analyze._fps(0)), (30, 60, None, None))


class PickSplitTest(unittest.TestCase):
    def _info(self, *videos):
        return {"formats": [*videos, AUDIO]}

    def test_prefers_highest_resolution_within_limit(self):
        info = self._info(_fmt(1080, 60), _fmt(1080, 30, ext="webm"), _fmt(720, 30))
        v = analyze._pick_split(info, 30)["video"]
        self.assertEqual((v["height"], v["fps"]), (1080, 30))

    def test_without_limit_takes_best_regardless_of_fps(self):
        info = self._info(_fmt(1080, 60), _fmt(1080, 30), _fmt(720, 30))
        self.assertEqual(analyze._pick_split(info, 0)["video"]["fps"], 60)

    def test_falls_back_when_every_video_is_above_limit(self):
        info = self._info(_fmt(1080, 60), _fmt(720, 60))
        v = analyze._pick_split(info, 30)["video"]
        self.assertEqual((v["height"], v["fps"]), (1080, 60))


class AlternatesTest(unittest.TestCase):
    def test_alternates_exclude_the_chosen_stream_and_keep_best_first(self):
        info = {"formats": [_fmt(852, 30, url="https://cdn/avc"), _fmt(852, 30, url="https://cdn/hevc", vcodec="hev1"),
                            _fmt(640, 30, url="https://cdn/low"), AUDIO,
                            {**AUDIO, "url": "https://cdn/a2", "abr": 64}]}
        info["formats"][0]["tbr"], info["formats"][1]["tbr"] = 647, 359
        split = analyze._pick_split(info, 0)
        self.assertEqual(split["video"]["url"], "https://cdn/avc")
        self.assertEqual([a["url"] for a in split["alternates"]["video"]], ["https://cdn/hevc", "https://cdn/low"])
        self.assertEqual([a["url"] for a in split["alternates"]["audio"]], ["https://cdn/a2"])

    def test_alternates_never_mix_containers(self):
        info = {"formats": [_fmt(1080, 30, url="https://cdn/mp4", ext="mp4"), _fmt(1080, 30, url="https://cdn/webm", ext="webm"),
                            _fmt(720, 30, url="https://cdn/low", ext="mp4"), AUDIO,
                            {**AUDIO, "url": "https://cdn/opus", "ext": "webm", "abr": 160}]}
        split = analyze._pick_split(info, 0)
        self.assertEqual(split["video"]["url"], "https://cdn/mp4")
        self.assertEqual([a["url"] for a in split["alternates"]["video"]], ["https://cdn/low"])   # webm bị loại
        self.assertEqual(split["alternates"]["audio"], [])                                         # opus/webm khác m4a

    def test_direct_alternates_are_other_combined_https_files_of_same_ext(self):
        def comb(url, h, ext="mp4", proto="https", v="avc1", a="mp4a", tbr=None):
            return {"url": url, "height": h, "ext": ext, "protocol": proto, "vcodec": v, "acodec": a, "fps": 30, "tbr": tbr or h}

        info = {"ext": "mp4", "formats": [comb("https://cdn/hd", 1080), comb("https://cdn/sd", 720), comb("https://cdn/4k", 2160),
                                          comb("https://cdn/hls", 1080, proto="m3u8_native"), comb("https://cdn/webm", 1080, ext="webm"),
                                          comb("https://cdn/vonly", 1080, a="none"), comb("https://cdn/chosen", 1080)]}
        alt = analyze._direct_alternates(info, "https://cdn/chosen", 0)
        self.assertEqual([a["url"] for a in alt], ["https://cdn/hd", "https://cdn/sd"])   # ≤1080p, không m3u8/webm/chỉ hình, không gồm bản đã chọn
        self.assertEqual(analyze._direct_alternates(info, None, 0), [])

    def test_alternate_urls_get_download_headers_too(self):
        FakeYDL.info = {"title": "t", "protocol": "https", "formats": [
            _fmt(852, 30, url="https://cdn/avc"), _fmt(852, 30, url="https://cdn/hevc", vcodec="hev1"), AUDIO]}
        with mock.patch.object(analyze.yt_dlp, "YoutubeDL", FakeYDL), \
                mock.patch.object(analyze, "_dl_headers", side_effect=lambda jar, base, u: {"Referer": u}):
            # lần đầu yt-dlp báo thiếu format gộp sẵn nên rơi vào nhánh tách riêng
            first = [True]
            real_extract = FakeYDL.extract_info

            def extract(self, url, download=False):
                if first[0]:
                    first[0] = False
                    raise analyze.yt_dlp.utils.DownloadError("Requested format is not available")
                return real_extract(self, url, download)

            with mock.patch.object(FakeYDL, "extract_info", extract):
                d = analyze.analyze_video("https://www.bilibili.com/video/BV1xx", "Bilibili", 0)
        self.assertIn("https://cdn/hevc", d["_dl"])


class AnalyzeVideoTest(unittest.TestCase):
    def _run(self, info, max_fps):
        FakeYDL.info = info
        with mock.patch.object(analyze.yt_dlp, "YoutubeDL", FakeYDL):
            return analyze.analyze_video("https://www.tiktok.com/@u/video/1", "TikTok", max_fps)

    def _combined(self, **kw):
        return {"title": "t", "url": "https://cdn/v.mp4", "ext": "mp4", "protocol": "https", "height": 720, "fps": 30,
                "formats": [_fmt(1080, 60, acodec="mp4a"), _fmt(720, 30, acodec="mp4a")], **kw}

    def test_reports_max_and_download_fps(self):
        d = self._run(self._combined(), 30)
        self.assertEqual((d["max_fps"], d["download_fps"], d["fps_limit"], d["fps_over"]), (60, 30, 30, False))
        self.assertIn("[fps<=?30]", FakeYDL.last_opts["format"])

    def test_flags_when_selected_fps_exceeds_limit(self):
        d = self._run(self._combined(fps=60), 30)       # yt-dlp buộc lấy bản 60 fps vì không còn bản nào thấp hơn
        self.assertEqual((d["download_fps"], d["fps_over"]), (60, True))

    def test_no_limit_means_no_flag(self):
        d = self._run(self._combined(fps=60), 0)
        self.assertEqual((d["fps_limit"], d["fps_over"]), (None, False))
        self.assertNotIn("fps<=", FakeYDL.last_opts["format"])


class ConfigTest(unittest.TestCase):
    def test_env_int_parses_and_ignores_garbage(self):
        with mock.patch.dict("os.environ", {"X_FPS": "30"}):
            self.assertEqual(config._env_int("X_FPS"), 30)
        for bad in ("", "abc", "-5", "0"):
            with mock.patch.dict("os.environ", {"X_FPS": bad}):
                self.assertEqual(config._env_int("X_FPS"), 0)
        self.assertEqual(config._env_int("KHONG_CO_BIEN_NAY"), 0)


if __name__ == "__main__":
    unittest.main()
