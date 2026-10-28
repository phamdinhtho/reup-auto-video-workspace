"""Danh sách video của kênh đã lưu theo cách sắp xếp và năm đăng (services/kho_video/kenh.py: `browse_profile_videos`,
services/tai_ve/video_kenh_bilibili.py): con trỏ phân trang không giới hạn, lọc theo năm, YouTube Phổ biến. Không dùng mạng."""

import asyncio
from datetime import datetime
import unittest
from unittest import mock

from fastapi import HTTPException
import yt_dlp

from backend.routes.kho_video import kenh as route
from backend.services.kho_video import kenh
from backend.services.tai_ve import video_kenh_bilibili as bili
from backend.services.tai_ve.kham_pha import BilibiliBlocked

KENH_BILIBILI = {"id": "p1", "name": "小贝饿了", "platform": "Bilibili", "url": "https://space.bilibili.com/31220044"}
KENH_YOUTUBE = {"id": "p2", "name": "CC", "platform": "YouTube", "url": "https://www.youtube.com/channel/UCTwECeGqMZee77BjdoYtI2Q"}
KENH_TIKTOK = {"id": "p3", "name": "tt", "platform": "TikTok", "url": "https://www.tiktok.com/@tt"}


def _ngay(nam: int) -> int:
    return int(datetime(nam, 6, 15, 12).timestamp())


def _video(i: int, nam: int = 2024, **them) -> dict:
    return {"id": f"BV{i}", "title": f"v{i}", "thumbnail": None, "duration": 60, "view_count": 1000 - i,
            "published": _ngay(nam), "url": f"https://www.bilibili.com/video/BV{i}", **them}


def kenh_gia(nams: list):
    """Thay `trang_video` bằng một kênh giả: video thứ i đăng năm nams[i], chia trang PAGE_SIZE; đếm số lần gọi."""
    muc = [_video(i, n) for i, n in enumerate(nams)]
    goi = []

    def trang_video(mid, sap_xep, so_trang):
        goi.append((sap_xep, so_trang))
        dau = (so_trang - 1) * bili.PAGE_SIZE
        return {"items": muc[dau:dau + bili.PAGE_SIZE], "total": len(muc)}, None

    return mock.patch.object(bili, "trang_video", side_effect=trang_video), goi


class KyWbiTest(unittest.TestCase):
    def test_khoa_tron_khop_tai_lieu_bilibili(self):
        self.assertEqual(bili.khoa_tron("7cd084941338484aae1ad9425b84077c", "4932caff0ff746eab6f01bf08b70ac45"),
                         "ea1db124af3c7062474693fa704f4ff8")

    def test_chu_ky_giong_ham_cua_yt_dlp(self):
        # Giá trị này đã được đối chiếu với `BilibiliBaseIE._sign_wbi` của yt-dlp với cùng khoá và cùng wts
        ky = bili.ky_wbi({"foo": "114", "bar": "514", "zab": 1}, "ea1db124af3c7062474693fa704f4ff8", now=1702204169)
        self.assertEqual(ky["w_rid"], "b2ac7a19463b9039015e9aa23687a9f0")
        self.assertEqual(list(ky)[:4], ["bar", "foo", "wts", "zab"])             # tham số xếp theo tên

    def test_bo_ky_tu_dac_biet_trong_gia_tri(self):
        self.assertEqual(bili.ky_wbi({"q": "a!b'c(d)e*f"}, "k", now=1)["q"], "abcdef")

    def test_tham_so_dm_du_cac_khoa(self):
        dm = bili._dm_params()
        self.assertEqual(set(dm), {"dm_img_list", "dm_img_str", "dm_cover_img_str", "dm_img_inter"})
        self.assertEqual(dm["dm_img_list"], "[]")


class ChuanHoaMucTest(unittest.TestCase):
    def test_muc_binh_thuong(self):
        m = bili._muc({"bvid": "BV1x", "title": "T", "pic": "//i0.hdslb.com/a.jpg", "length": "05:57", "play": 123, "created": 1600000000})
        self.assertEqual((m["id"], m["thumbnail"], m["duration"], m["view_count"], m["published"]),
                         ("BV1x", "https://i0.hdslb.com/a.jpg", 357, 123, 1600000000))
        self.assertEqual(m["url"], "https://www.bilibili.com/video/BV1x")

    def test_luot_xem_bi_an_va_anh_http(self):
        m = bili._muc({"bvid": "BV1x", "pic": "http://i0.hdslb.com/a.jpg", "length": "1:02:03", "play": "--"})
        self.assertIsNone(m["view_count"])
        self.assertEqual((m["thumbnail"], m["duration"], m["published"]), ("https://i0.hdslb.com/a.jpg", 3723, None))

    def test_muc_khong_co_bvid_bi_bo(self):
        self.assertIsNone(bili._muc({"title": "tập hợp ẩn"}))


class TrangNhoTest(unittest.TestCase):
    def setUp(self):
        bili._pages.clear()

    def test_trang_nho_khong_goi_lai_trong_han(self):
        with mock.patch.object(bili, "_lay_trang", return_value={"items": [], "total": 0}) as lay:
            bili.trang_video("1", "popular", 1)
            trang, cu = bili.trang_video("1", "popular", 1)
            bili.trang_video("1", "new", 1)                                       # cách xếp khác: trang khác
        self.assertEqual(lay.call_count, 2)
        self.assertIsNone(cu)
        self.assertEqual(lay.call_args_list[0].args, ("1", "click", 1))          # popular -> order=click

    def test_dang_bi_chan_thi_dung_ban_cu(self):
        bili._pages[("1", "click", 1)] = (1.0, {"items": [{"id": "BVcu"}], "total": 1})   # hết hạn nhưng chưa quá STALE_MAX
        with mock.patch.object(bili.time, "time", return_value=1.0 + bili.BILIBILI_LIST_TTL + 5), \
                mock.patch.object(bili, "_lay_trang", side_effect=BilibiliBlocked("412")):
            trang, cu = bili.trang_video("1", "popular", 1)
        self.assertEqual(trang["items"][0]["id"], "BVcu")
        self.assertEqual(cu, 1.0)

    def test_chan_ma_khong_co_ban_cu_thi_bao_loi(self):
        with mock.patch.object(bili, "_lay_trang", side_effect=BilibiliBlocked("412")):
            with self.assertRaises(BilibiliBlocked):
                bili.trang_video("1", "new", 1)


class LayBilibiliTest(unittest.TestCase):
    def test_xem_them_di_het_kenh_khong_sot_khong_lap(self):
        vá, _ = kenh_gia([2024] * 70)
        thay = []
        with vá:
            con_tro, het = 0, False
            while not het:
                kq = kenh.browse_profile_videos(KENH_BILIBILI, 18, con_tro, "new", 0)
                thay += [i["id"] for i in kq["items"]]
                con_tro, het = kq["next_offset"], not kq["has_more"]
        self.assertEqual(thay, [f"BV{i}" for i in range(70)])                   # đủ 70, đúng thứ tự, qua ranh giới trang
        self.assertEqual(kq["total"], 70)

    def test_con_tro_o_ranh_gioi_trang(self):
        vá, _ = kenh_gia([2024] * 70)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 18, 18, "new", 0)
        self.assertEqual([i["id"] for i in kq["items"]], [f"BV{i}" for i in range(18, 36)])
        self.assertEqual((kq["next_offset"], kq["has_more"]), (36, True))       # 30 + 6: trang 2, vị trí 6

    def test_dung_dung_cuoi_kenh_thi_het(self):
        vá, _ = kenh_gia([2024] * 70)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 10, 60, "new", 0)
        self.assertEqual(len(kq["items"]), 10)
        self.assertFalse(kq["has_more"])

    def test_gan_ten_kenh_va_cach_xep_vao_goi_trang(self):
        vá, goi = kenh_gia([2024] * 5)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 5, 0, "saved", 0)
        self.assertEqual(goi, [("saved", 1)])
        self.assertEqual((kq["items"][0]["channel"], kq["server_sort"], kq["can_year"]), ("小贝饿了", True, True))

    def test_ban_cu_khi_bi_chan_duoc_bao_len(self):
        with mock.patch.object(bili, "trang_video", return_value=({"items": [_video(0)], "total": 1}, 1700000000.0)):
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 5, 0, "new", 0)
        self.assertEqual(kq["stale_at"], 1700000000.0)

    def test_trang_khong_co_tong_so_thi_chi_dung_khi_gap_trang_thieu(self):
        trang = [({"items": [_video(i) for i in range(30)], "total": 0}, None), ({"items": [_video(30)], "total": 0}, None)]
        with mock.patch.object(bili, "trang_video", side_effect=trang):
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 24, 18, "new", 0)
        self.assertEqual(len(kq["items"]), 13)                                  # 12 cuối trang 1 + 1 ở trang 2
        self.assertFalse(kq["has_more"])


class LocTheoNamTest(unittest.TestCase):
    NAMS = [2024] * 20 + [2023] * 25 + [2022] * 25                             # mới -> cũ, 70 video

    def test_loc_dung_nam_va_dung_som_khi_qua_nam_do(self):
        vá, goi = kenh_gia(self.NAMS)
        with vá:
            lo1 = kenh.browse_profile_videos(KENH_BILIBILI, 18, 0, "new", 2023)
            lo2 = kenh.browse_profile_videos(KENH_BILIBILI, 18, lo1["next_offset"], "new", 2023)
        self.assertEqual([i["id"] for i in lo1["items"]], [f"BV{i}" for i in range(20, 38)])
        self.assertTrue(lo1["has_more"])
        self.assertEqual(lo1["next_offset"], 38)                                # ngay sau video cuối của lô, không nhảy cả trang
        self.assertEqual([i["id"] for i in lo2["items"]], [f"BV{i}" for i in range(38, 45)])
        self.assertFalse(lo2["has_more"])                                       # gặp liền 5 video 2022 -> đã qua năm 2023

    def test_nam_khong_co_video_thi_quet_het_roi_bao_het(self):
        vá, _ = kenh_gia(self.NAMS)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 18, 0, "new", 2025)
        # 2025 mới hơn mọi video và danh sách xếp mới → cũ: dừng ngay sau YEAR_OLDER_STOP video cũ hơn, khỏi quét cả kênh
        self.assertEqual((kq["items"], kq["has_more"], kq["next_offset"]), ([], False, kenh.YEAR_OLDER_STOP))

    def test_xep_theo_luot_xem_khong_dung_som_vi_ngay_khong_theo_thu_tu(self):
        nams = [2024, 2021, 2022, 2021, 2023, 2022, 2021, 2024, 2022, 2021, 2020, 2020]
        vá, _ = kenh_gia(nams)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 18, 0, "popular", 2021)
        self.assertEqual([i["id"] for i in kq["items"]], ["BV1", "BV3", "BV6", "BV9"])
        self.assertFalse(kq["has_more"])

    def test_gioi_han_so_vong_quet_moi_yeu_cau(self):
        vá, goi = kenh_gia([2020] * 300)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 18, 0, "popular", 2019)
        self.assertEqual(kq["items"], [])
        self.assertTrue(kq["has_more"])                                         # chưa quét hết: giao diện gọi tiếp
        self.assertEqual(kq["next_offset"], kenh.YEAR_SCAN_ROUNDS * kenh.YEAR_SCAN_CHUNK)
        self.assertEqual(len(goi), kenh.YEAR_SCAN_ROUNDS)

    def test_video_ghim_cu_dau_danh_sach_khong_chan_som(self):
        nams = [2020, 2020] + [2023] * 10                                      # 2 video ghim cũ ở đầu, ít hơn ngưỡng dừng
        vá, _ = kenh_gia(nams)
        with vá:
            kq = kenh.browse_profile_videos(KENH_BILIBILI, 18, 0, "new", 2023)
        self.assertEqual(len(kq["items"]), 10)


class LayYtdlpTest(unittest.TestCase):
    def test_pho_bien_chuyen_cho_ham_lay_va_giu_co_xep_dung(self):
        with mock.patch.object(kenh, "_list_ytdlp", return_value=([_video(1), _video(2)], True)) as lay:
            kq = kenh.browse_profile_videos(KENH_YOUTUBE, 2, 0, "popular", 0)
        self.assertEqual(lay.call_args.kwargs, {"popular": True})
        self.assertEqual((kq["server_sort"], kq["next_offset"], kq["has_more"]), (True, 2, True))

    def test_tiktok_khong_xep_theo_luot_xem_duoc(self):
        with mock.patch.object(kenh, "_list_ytdlp", return_value=([_video(1)], False)):
            kq = kenh.browse_profile_videos(KENH_TIKTOK, 5, 0, "popular", 0)
        self.assertFalse(kq["server_sort"])
        self.assertFalse(kq["has_more"])                                        # 1 < 5: hết

    def test_luot_luu_chi_co_o_bilibili(self):
        with self.assertRaises(HTTPException) as cm:
            kenh.browse_profile_videos(KENH_YOUTUBE, 5, 0, "saved", 0)
        self.assertEqual(cm.exception.status_code, 400)

    def test_youtube_khong_co_ngay_thi_khong_loc_theo_nam(self):
        khong_ngay = [_video(i, published=None) for i in range(3)]
        with mock.patch.object(kenh, "_list_ytdlp", return_value=(khong_ngay, True)):
            with self.assertRaises(HTTPException) as cm:
                kenh.browse_profile_videos(KENH_YOUTUBE, 5, 0, "new", 2024)
            kq = kenh.browse_profile_videos(KENH_YOUTUBE, 5, 0, "new", 0)
        self.assertEqual(cm.exception.status_code, 400)
        self.assertFalse(kq["can_year"])                                        # giao diện dựa vào đây để tắt ô chọn năm

    def test_tiktok_co_ngay_thi_loc_duoc(self):
        lo = [_video(0, 2024), _video(1, 2023), _video(2, 2023)]
        with mock.patch.object(kenh, "_list_ytdlp", return_value=(lo, True)):
            kq = kenh.browse_profile_videos(KENH_TIKTOK, 5, 0, "new", 2023)
        self.assertEqual([i["id"] for i in kq["items"]], ["BV1", "BV2"])
        self.assertTrue(kq["can_year"])


class PhoBienYoutubeTest(unittest.TestCase):
    def tearDown(self):
        kenh._youtube_channel_ids.clear()

    def test_link_kenh_co_ma_thi_khong_hoi_mang(self):
        with mock.patch.object(kenh.yt_dlp, "YoutubeDL", side_effect=AssertionError("không được gọi yt-dlp")):
            self.assertEqual(kenh._youtube_popular_target(KENH_YOUTUBE["url"], {}),
                             "https://www.youtube.com/playlist?list=UULPTwECeGqMZee77BjdoYtI2Q")

    def test_link_ten_kenh_hoi_yt_dlp_mot_lan_roi_nho(self):
        class Gia:
            lan = 0

            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False

            def extract_info(self, url, download=False):
                Gia.lan += 1
                return {"channel_id": "UCTwECeGqMZee77BjdoYtI2Q"}

        with mock.patch.object(kenh.yt_dlp, "YoutubeDL", Gia):
            moi = kenh._youtube_popular_target("https://www.youtube.com/@creativecommons", {})
            lai = kenh._youtube_popular_target("https://www.youtube.com/@creativecommons", {})
        self.assertEqual((moi, lai, Gia.lan), ("https://www.youtube.com/playlist?list=UULPTwECeGqMZee77BjdoYtI2Q",) * 2 + (1,))

    def test_ma_kenh_la_thi_bao_loi(self):
        with mock.patch.object(kenh.yt_dlp, "YoutubeDL") as yt:
            yt.return_value.__enter__.return_value.extract_info.return_value = {"channel_id": "khong-phai-ma"}
            with self.assertRaises(RuntimeError):
                kenh._youtube_popular_target("https://www.youtube.com/@x", {})

    def test_playlist_pho_bien_loi_thi_roi_ve_moi_nhat(self):
        dich_den = []

        class Gia:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False

            def extract_info(self, url, download=False):
                dich_den.append(url)
                if "UULP" in url:
                    raise yt_dlp.utils.DownloadError("playlist không tồn tại")
                return {"entries": [{"id": "abc", "url": "https://www.youtube.com/watch?v=abc", "title": "t", "view_count": 5}]}

        with mock.patch.object(kenh.yt_dlp, "YoutubeDL", Gia):
            items, xep_dung = kenh._list_ytdlp(KENH_YOUTUBE, 5, 0, popular=True)
        self.assertFalse(xep_dung)                                              # giao diện sẽ tự xếp các video đã tải
        self.assertEqual([i["id"] for i in items], ["abc"])
        self.assertTrue(dich_den[0].endswith("UULPTwECeGqMZee77BjdoYtI2Q"))
        self.assertTrue(dich_den[1].endswith("/videos"))


class VideoHoiVienTest(unittest.TestCase):
    """Video chỉ dành cho hội viên trả phí của kênh YouTube (yt-dlp đánh dấu `availability: subscriber_only`): bị bỏ qua, không hiện."""

    @staticmethod
    def _kenh_thu(thanh_vien: set):
        """_list_ytdlp giả: kênh 40 video BV0..BV39, các chỉ số trong `thanh_vien` là video hội viên; trả đoạn [offset, offset + n)."""
        tho = [_video(i, **({"members_only": True} if i in thanh_vien else {})) for i in range(40)]
        return mock.patch.object(kenh, "_list_ytdlp", side_effect=lambda profile, n, offset, popular=False: (tho[offset:offset + n], True))

    def test_danh_dau_tu_availability_cua_yt_dlp(self):
        class Gia:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False

            def extract_info(self, url, download=False):
                return {"entries": [
                    {"id": "a", "url": "https://www.youtube.com/watch?v=a", "title": "thường", "availability": "public"},
                    {"id": "b", "url": "https://www.youtube.com/watch?v=b", "title": "hội viên", "availability": "subscriber_only"},
                    {"id": "c", "url": "https://www.youtube.com/watch?v=c", "title": "không có trường"},
                ]}

        with mock.patch.object(kenh.yt_dlp, "YoutubeDL", Gia):
            items, _ = kenh._list_ytdlp(KENH_YOUTUBE, 5, 0)
        self.assertEqual({i["id"]: i.get("members_only", False) for i in items}, {"a": False, "b": True, "c": False})
        self.assertNotIn("members_only", items[0])                              # giữ nguyên dạng mục cũ khi không phải video hội viên

    def test_bo_qua_roi_lay_bu_cho_du_lo_va_con_tro_di_qua_chung(self):
        with self._kenh_thu({1, 2}):
            kq = kenh.browse_profile_videos(KENH_YOUTUBE, 4, 0, "new", 0)
        self.assertEqual([i["id"] for i in kq["items"]], ["BV0", "BV3", "BV4", "BV5"])
        self.assertEqual((kq["skipped_members"], kq["next_offset"], kq["has_more"]), (2, 6, True))

    def test_het_kenh_van_bao_het_khi_cuoi_kenh_toan_video_hoi_vien(self):
        with self._kenh_thu(set(range(36, 40))):
            kq = kenh.browse_profile_videos(KENH_YOUTUBE, 8, 32, "new", 0)
        self.assertEqual([i["id"] for i in kq["items"]], ["BV32", "BV33", "BV34", "BV35"])
        self.assertEqual((kq["skipped_members"], kq["next_offset"], kq["has_more"]), (4, 40, False))

    def test_ca_chuoi_dai_toan_video_hoi_vien_van_tien_duoc(self):
        with self._kenh_thu(set(range(40))):
            kq = kenh.browse_profile_videos(KENH_YOUTUBE, 4, 0, "new", 0)
        self.assertEqual(kq["items"], [])
        self.assertEqual(kq["next_offset"], 4 * kenh.MEMBERS_SCAN_ROUNDS)       # hết số lượt lấy bù nhưng con trỏ đã đi tới: lần "Xem thêm" sau không kẹt
        self.assertTrue(kq["has_more"])

    def test_khong_co_video_hoi_vien_thi_giu_hanh_vi_cu(self):
        with self._kenh_thu(set()) as lay:
            kq = kenh.browse_profile_videos(KENH_YOUTUBE, 5, 0, "new", 0)
        self.assertEqual(lay.call_count, 1)                                     # đủ lô ngay lần đầu, không lấy bù
        self.assertEqual((len(kq["items"]), kq["skipped_members"], kq["next_offset"]), (5, 0, 5))


class NgayDangYtdlpTest(unittest.TestCase):
    def test_timestamp_va_upload_date(self):
        self.assertEqual(kenh._published({"timestamp": 1700000000.9}), 1700000000)
        self.assertEqual(kenh._published({"upload_date": "20231114"}), 1699920000)
        self.assertIsNone(kenh._published({"upload_date": "hôm qua"}))
        self.assertIsNone(kenh._published({}))


class RouteDanhSachVideoTest(unittest.TestCase):
    def goi(self, kenh_luu, **tham_so):
        mac_dinh = {"limit": 18, "offset": 0, "sort": "new", "year": 0}
        with mock.patch.object(route, "_load_profiles", return_value=[kenh_luu]):
            return asyncio.run(route.api_profile_videos(kenh_luu["id"], **{**mac_dinh, **tham_so}))

    def test_tra_them_con_tro_va_co(self):
        ket_qua = {"items": [], "next_offset": 7, "has_more": True, "total": 9, "server_sort": True, "can_year": True, "stale_at": None}
        with mock.patch.object(route, "browse_profile_videos", return_value=ket_qua) as lo:
            tra = self.goi(KENH_BILIBILI, sort="popular", year=2021, offset=4)
        self.assertEqual(lo.call_args.args[1:], (18, 4, "popular", 2021))
        self.assertEqual((tra["next_offset"], tra["has_more"], tra["total"], tra["profile"]["id"]), (7, True, 9, "p1"))

    def test_loi_400_cua_service_khong_bi_goi_thanh_422(self):
        with mock.patch.object(route, "browse_profile_videos", side_effect=HTTPException(400, "không lọc được")):
            with self.assertRaises(HTTPException) as cm:
                self.goi(KENH_YOUTUBE, year=2024)
        self.assertEqual(cm.exception.status_code, 400)

    def test_loi_khac_thanh_422(self):
        with mock.patch.object(route, "browse_profile_videos", side_effect=RuntimeError("hỏng")):
            with self.assertRaises(HTTPException) as cm:
                self.goi(KENH_BILIBILI)
        self.assertEqual(cm.exception.status_code, 422)

    def test_con_tro_duoc_phep_vuot_480_cu(self):
        self.assertGreater(kenh.PROFILE_OFFSET_MAX, 480)                        # "xem thêm" không còn bị chặn ở video thứ 480


if __name__ == "__main__":
    unittest.main()
