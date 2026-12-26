"""Chọn bản theo tốc độ khung hình tối đa (MAX_FPS / LIBRARY_MAX_FPS) ở tai_ve/services/phan_tich_video.py, yt-dlp được thay bằng giả."""

import unittest
from unittest import mock

from backend.shared.constants import cau_hinh
from backend.tai_ve.services import phan_tich_video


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
        self.assertEqual(phan_tich_video._bo_chon_format(0), "b[height<=?1080][ext=mp4]/b[height<=?1080]/b")

    def test_limit_is_tried_first_then_falls_back(self):
        sel = phan_tich_video._bo_chon_format(30).split("/")
        self.assertEqual(sel[0], "b[height<=?1080][fps<=?30][ext=mp4]")
        self.assertEqual(sel[1], "b[height<=?1080][fps<=?30]")
        self.assertEqual(sel[-2:], ["b[height<=?1080]", "b"])   # không có bản đủ thấp thì vẫn lấy được bản tốt nhất

    def test_fps_rounds_ntsc_and_ignores_unknown(self):
        self.assertEqual((phan_tich_video._fps(29.97), phan_tich_video._fps(59.94), phan_tich_video._fps(None), phan_tich_video._fps(0)), (30, 60, None, None))


class PickSplitTest(unittest.TestCase):
    def _info(self, *videos):
        return {"formats": [*videos, AUDIO]}

    def test_prefers_highest_resolution_within_limit(self):
        info = self._info(_fmt(1080, 60), _fmt(1080, 30, ext="webm"), _fmt(720, 30))
        v = phan_tich_video._chon_luong_tach(info, 30)["video"]
        self.assertEqual((v["height"], v["fps"]), (1080, 30))

    def test_without_limit_takes_best_regardless_of_fps(self):
        info = self._info(_fmt(1080, 60), _fmt(1080, 30), _fmt(720, 30))
        self.assertEqual(phan_tich_video._chon_luong_tach(info, 0)["video"]["fps"], 60)

    def test_falls_back_when_every_video_is_above_limit(self):
        info = self._info(_fmt(1080, 60), _fmt(720, 60))
        v = phan_tich_video._chon_luong_tach(info, 30)["video"]
        self.assertEqual((v["height"], v["fps"]), (1080, 60))


class ShortSideTest(unittest.TestCase):
    """Giới hạn 1080p tính theo cạnh NGẮN: video dọc 1080×1920 (cao 1920) phải được chọn, không rơi xuống 852p."""

    @staticmethod
    def _v(w, h, url, ext="mp4", acodec="none", tbr=None):
        return {**_fmt(h, 30, url=url, ext=ext, acodec=acodec), "width": w, "tbr": tbr or h}

    def test_vertical_1080x1920_is_picked_for_split_streams_and_reported_as_1080p(self):
        info = {"formats": [self._v(360, 640, "https://cdn/360"), self._v(480, 852, "https://cdn/480"),
                            self._v(720, 1280, "https://cdn/720"), self._v(1080, 1920, "https://cdn/1080"), AUDIO]}
        split = phan_tich_video._chon_luong_tach(info, 0)
        self.assertEqual((split["video"]["url"], split["video"]["short"], split["video"]["height"]), ("https://cdn/1080", 1080, 1920))
        self.assertEqual([a["short"] for a in split["alternates"]["video"]], [720, 480, 360])

    def test_landscape_above_1080_is_excluded_but_vertical_1080_is_not(self):
        info = {"formats": [self._v(1920, 1080, "https://cdn/land"), self._v(2560, 1440, "https://cdn/2k"),
                            self._v(1080, 1920, "https://cdn/vert"), AUDIO]}
        split = phan_tich_video._chon_luong_tach(info, 0)
        self.assertEqual(split["video"]["url"], "https://cdn/vert")        # cùng cạnh ngắn 1080 (hiếm trong một video): cao hơn thắng
        picks = {f["url"] for f in [split["video"], *split["alternates"]["video"]]}
        self.assertNotIn("https://cdn/2k", picks)                          # cạnh ngắn 1440 vượt giới hạn

    def test_combined_vertical_formats_use_short_side_and_report_it(self):
        def comb(w, h, url, tbr):
            return {"url": url, "width": w, "height": h, "ext": "mp4", "protocol": "https", "vcodec": "avc1", "acodec": "mp4a", "fps": 30, "tbr": tbr}

        info = {"title": "t", "url": "https://cdn/576", "ext": "mp4", "protocol": "https", "height": 1024, "width": 576, "fps": 30,
                "formats": [comb(576, 1024, "https://cdn/576", 900), comb(1080, 1920, "https://cdn/1080", 3000)]}
        FakeYDL.info = info
        with mock.patch.object(phan_tich_video.yt_dlp, "YoutubeDL", FakeYDL):
            d = phan_tich_video.phan_tich_video("https://www.tiktok.com/@u/video/1", "TikTok", 0)
        self.assertEqual((d["direct_url"], d["download_height"], d["max_height"], d["capped"]), ("https://cdn/1080", 1080, 1080, False))
        self.assertEqual([a["url"] for a in d["direct_alternates"]], ["https://cdn/576"])

    def test_pick_direct_ignores_hls_and_video_only(self):
        info = {"formats": [{"url": "https://cdn/hls", "protocol": "m3u8_native", "vcodec": "avc1", "acodec": "mp4a", "height": 1080},
                            {"url": "https://cdn/v", "protocol": "https", "vcodec": "avc1", "acodec": "none", "height": 1080}]}
        self.assertIsNone(phan_tich_video._chon_truc_tiep(info, 0))


class UuTienHdYoutubeTest(unittest.TestCase):
    """YouTube chỉ có file gộp tới 360p (itag 18), 720p/1080p là luồng tách riêng: Kho (`uu_tien_hd`) lấy cặp tách riêng khi nó cao hơn,
    tab Tải video (mặc định) giữ file gộp."""

    @staticmethod
    def _info(*extra):
        gop = {"url": "https://cdn/18", "protocol": "https", "height": 360, "width": 640, "fps": 30, "ext": "mp4", "vcodec": "avc1",
               "acodec": "mp4a", "tbr": 500}
        v1080 = {"url": "https://cdn/137", "protocol": "https", "height": 1080, "width": 1920, "fps": 30, "ext": "mp4", "vcodec": "avc1",
                 "acodec": "none", "tbr": 2500}
        return {"title": "t", **gop, "formats": [gop, v1080, {**AUDIO, "url": "https://cdn/140"}, *extra]}

    def _run(self, info, nen_tang="YouTube", **kw):
        FakeYDL.info = info
        with mock.patch.object(phan_tich_video.yt_dlp, "YoutubeDL", FakeYDL):
            return phan_tich_video.phan_tich_video("https://www.youtube.com/watch?v=x", nen_tang, 0, **kw)

    def test_default_keeps_the_combined_360p_file(self):
        d = self._run(self._info())
        self.assertEqual((d["direct_url"], d["split"], d["download_height"], d["max_height"]), ("https://cdn/18", None, 360, 1080))

    def test_hd_preferred_takes_the_split_pair_when_it_is_higher(self):
        d = self._run(self._info(), uu_tien_hd=True)
        self.assertIsNone(d["direct_url"])
        self.assertEqual((d["split"]["video"]["url"], d["split"]["audio"]["url"], d["download_height"]), ("https://cdn/137", "https://cdn/140", 1080))
        self.assertIn("https://cdn/137", d["_dl"])                               # header tải cũng có cho cặp tách riêng

    def test_hd_preferred_but_split_is_not_better_keeps_the_combined_file(self):
        info = self._info()
        info["formats"][1].update(height=360, width=640, url="https://cdn/134")  # luồng hình riêng cũng chỉ 360p
        d = self._run(info, uu_tien_hd=True)
        self.assertEqual((d["direct_url"], d["split"]), ("https://cdn/18", None))

    def test_hd_preferred_without_an_audio_stream_keeps_the_combined_file(self):
        info = self._info()
        info["formats"] = [f for f in info["formats"] if f.get("acodec") != "mp4a" or f.get("vcodec") != "none"]
        info["formats"] = [f for f in info["formats"] if f["url"] != "https://cdn/140"]
        d = self._run(info, uu_tien_hd=True)
        self.assertEqual((d["direct_url"], d["split"]), ("https://cdn/18", None))      # không ghép được nếu thiếu tiếng

    def test_other_platforms_ignore_the_flag(self):
        d = self._run(self._info(), nen_tang="TikTok", uu_tien_hd=True)
        self.assertEqual((d["direct_url"], d["split"]), ("https://cdn/18", None))


class AlternatesTest(unittest.TestCase):
    def test_alternates_exclude_the_chosen_stream_and_keep_best_first(self):
        info = {"formats": [_fmt(852, 30, url="https://cdn/avc"), _fmt(852, 30, url="https://cdn/hevc", vcodec="hev1"),
                            _fmt(640, 30, url="https://cdn/low"), AUDIO,
                            {**AUDIO, "url": "https://cdn/a2", "abr": 64}]}
        info["formats"][0]["tbr"], info["formats"][1]["tbr"] = 647, 359
        split = phan_tich_video._chon_luong_tach(info, 0)
        self.assertEqual(split["video"]["url"], "https://cdn/avc")
        self.assertEqual([a["url"] for a in split["alternates"]["video"]], ["https://cdn/hevc", "https://cdn/low"])
        self.assertEqual([a["url"] for a in split["alternates"]["audio"]], ["https://cdn/a2"])

    def test_alternates_never_mix_containers(self):
        info = {"formats": [_fmt(1080, 30, url="https://cdn/mp4", ext="mp4"), _fmt(1080, 30, url="https://cdn/webm", ext="webm"),
                            _fmt(720, 30, url="https://cdn/low", ext="mp4"), AUDIO,
                            {**AUDIO, "url": "https://cdn/opus", "ext": "webm", "abr": 160}]}
        split = phan_tich_video._chon_luong_tach(info, 0)
        self.assertEqual(split["video"]["url"], "https://cdn/mp4")
        self.assertEqual([a["url"] for a in split["alternates"]["video"]], ["https://cdn/low"])   # webm bị loại
        self.assertEqual(split["alternates"]["audio"], [])                                         # opus/webm khác m4a

    def test_direct_alternates_are_other_combined_https_files_of_same_ext(self):
        def comb(url, h, ext="mp4", proto="https", v="avc1", a="mp4a", tbr=None):
            return {"url": url, "height": h, "ext": ext, "protocol": proto, "vcodec": v, "acodec": a, "fps": 30, "tbr": tbr or h}

        info = {"ext": "mp4", "formats": [comb("https://cdn/hd", 1080), comb("https://cdn/sd", 720), comb("https://cdn/4k", 2160),
                                          comb("https://cdn/hls", 1080, proto="m3u8_native"), comb("https://cdn/webm", 1080, ext="webm"),
                                          comb("https://cdn/vonly", 1080, a="none"), comb("https://cdn/chosen", 1080)]}
        alt = phan_tich_video._cac_luong_thay_the(info, "https://cdn/chosen", 0)
        self.assertEqual([a["url"] for a in alt], ["https://cdn/hd", "https://cdn/sd"])   # ≤1080p, không m3u8/webm/chỉ hình, không gồm bản đã chọn
        self.assertEqual(phan_tich_video._cac_luong_thay_the(info, None, 0), [])

    def test_alternate_urls_get_download_headers_too(self):
        FakeYDL.info = {"title": "t", "protocol": "https", "formats": [
            _fmt(852, 30, url="https://cdn/avc"), _fmt(852, 30, url="https://cdn/hevc", vcodec="hev1"), AUDIO]}
        with mock.patch.object(phan_tich_video.yt_dlp, "YoutubeDL", FakeYDL), \
                mock.patch.object(phan_tich_video, "_header_tai", side_effect=lambda jar, base, u: {"Referer": u}):
            # lần đầu yt-dlp báo thiếu format gộp sẵn nên rơi vào nhánh tách riêng
            first = [True]
            real_extract = FakeYDL.extract_info

            def extract(self, url, download=False):
                if first[0]:
                    first[0] = False
                    raise phan_tich_video.yt_dlp.utils.DownloadError("Requested format is not available")
                return real_extract(self, url, download)

            with mock.patch.object(FakeYDL, "extract_info", extract):
                d = phan_tich_video.phan_tich_video("https://www.bilibili.com/video/BV1xx", "Bilibili", 0)
        self.assertIn("https://cdn/hevc", d["_dl"])


class AnalyzeVideoTest(unittest.TestCase):
    def _run(self, info, max_fps):
        FakeYDL.info = info
        with mock.patch.object(phan_tich_video.yt_dlp, "YoutubeDL", FakeYDL):
            return phan_tich_video.phan_tich_video("https://www.tiktok.com/@u/video/1", "TikTok", max_fps)

    def _combined(self, **kw):
        return {"title": "t", "url": "https://cdn/v.mp4", "ext": "mp4", "protocol": "https", "height": 720, "fps": 30,
                "formats": [_fmt(1080, 60, acodec="mp4a"), _fmt(720, 30, acodec="mp4a")], **kw}

    def test_reports_max_and_download_fps(self):
        d = self._run(self._combined(), 30)
        self.assertEqual((d["max_fps"], d["download_fps"], d["fps_limit"], d["fps_over"]), (60, 30, 30, False))
        self.assertIn("[fps<=?30]", FakeYDL.last_opts["format"])

    def test_flags_when_selected_fps_exceeds_limit(self):
        only60 = [_fmt(1080, 60, acodec="mp4a"), _fmt(720, 60, acodec="mp4a")]      # không có bản nào ≤ 30 fps
        d = self._run(self._combined(fps=60, formats=only60), 30)
        self.assertEqual((d["download_fps"], d["fps_over"]), (60, True))

    def test_picker_enforces_fps_limit_itself_even_if_ytdlp_chose_the_60fps_one(self):
        d = self._run(self._combined(fps=60), 30)       # yt-dlp trả bản 60 fps nhưng có bản 720p30
        self.assertEqual((d["download_height"], d["download_fps"], d["fps_over"]), (720, 30, False))

    def test_no_limit_means_no_flag(self):
        d = self._run(self._combined(fps=60), 0)
        self.assertEqual((d["fps_limit"], d["fps_over"]), (None, False))
        self.assertNotIn("fps<=", FakeYDL.last_opts["format"])


class ConfigTest(unittest.TestCase):
    def test_env_int_parses_and_ignores_garbage(self):
        with mock.patch.dict("os.environ", {"X_FPS": "30"}):
            self.assertEqual(cau_hinh.so_nguyen_moi_truong("X_FPS"), 30)
        for bad in ("", "abc", "-5", "0"):
            with mock.patch.dict("os.environ", {"X_FPS": bad}):
                self.assertEqual(cau_hinh.so_nguyen_moi_truong("X_FPS"), 0)
        self.assertEqual(cau_hinh.so_nguyen_moi_truong("KHONG_CO_BIEN_NAY"), 0)


if __name__ == "__main__":
    unittest.main()


class ChiXemThuBilibiliTest(unittest.TestCase):
    """Video Bilibili chỉ dành cho người ủng hộ (充电专属): yt-dlp chỉ CẢNH BÁO rồi trả đoạn xem thử (27/11/2026: mp4 55 phút của video 2 giờ 45)."""

    def _phan_tich(self, canh_bao: str | None, nen_tang="Bilibili", url="https://www.bilibili.com/video/BV1sCy2zvEAY"):
        info = {"title": "t", "id": "BV1sCy2zvEAY_p1", "url": "https://cdn/v.mp4", "ext": "mp4", "protocol": "https", "height": 1080, "width": 1920,
                "formats": [{"url": "https://cdn/v.mp4", "protocol": "https", "vcodec": "avc1", "acodec": "mp4a", "ext": "mp4", "height": 1080, "width": 1920}]}

        class CoCanhBao(FakeYDL):
            def extract_info(self, u, download=False):
                if canh_bao:
                    FakeYDL.last_opts["logger"].warning(canh_bao)
                return info
        with mock.patch.object(phan_tich_video.yt_dlp, "YoutubeDL", CoCanhBao):
            return phan_tich_video.phan_tich_video(url, nen_tang, 0)

    def test_canh_bao_doan_xem_thu_thanh_co(self):
        d = self._phan_tich("[BiliBili] BV1sCy2zvEAY: This is a supporter-only video, only the preview will be extracted: 专属. Use --cookies")
        self.assertTrue(d["chi_xem_thu"])
        self.assertEqual(d["phan_bilibili"], 1)

    def test_khong_canh_bao_hoac_canh_bao_khac_thi_khong(self):
        self.assertFalse(self._phan_tich(None)["chi_xem_thu"])
        self.assertFalse(self._phan_tich("[BiliBili] x: Some other warning")["chi_xem_thu"])
        self.assertFalse(self._phan_tich("This is a supporter-only video, only the preview will be extracted", nen_tang="YouTube",
                                         url="https://youtu.be/x")["chi_xem_thu"])
