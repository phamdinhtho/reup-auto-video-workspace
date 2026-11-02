"""Kênh THẬT của một bài YouTube đã đăng (services/tu_dong_hoa/dang_trinh_duyet.py: ma_video_youtube, kenh_cua_bai_youtube): dùng cho bài đăng trước khi
AutoReup ghi nơi đăng, để người dùng xem bài đã lên kênh nào. Không dùng mạng: urlopen được giả."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from fastapi import HTTPException

from backend.services.tu_dong_hoa import dang_trinh_duyet as dang

MA = "dQw4w9WgXcQ"


class MaVideoTest(unittest.TestCase):
    def test_cac_dang_link_bai(self):
        for link in (f"https://youtu.be/{MA}", f"https://youtu.be/{MA}?si=abc", f"https://www.youtube.com/watch?v={MA}", f"https://www.youtube.com/watch?v={MA}&t=5",
                     f"https://youtube.com/shorts/{MA}", f"https://m.youtube.com/watch?v={MA}", f"https://studio.youtube.com/video/{MA}/edit", f"https://www.youtube.com/live/{MA}"):
            with self.subTest(link=link):
                self.assertEqual(dang.ma_video_youtube(link), MA)

    def test_link_khong_phai_bai_thi_none(self):
        for link in ("", None, "không phải link", f"http://youtu.be/{MA}", f"https://evil.example/watch?v={MA}", f"https://youtube.com.evil.example/watch?v={MA}",
                     "https://www.youtube.com/channel/UCwqt8imb3VnHOijVX1SJ4Nw", "https://www.youtube.com/watch?v=ngan", f"https://user:pw@www.youtube.com@evil.example/watch?v={MA}",
                     f"https://www.youtube.com/watch?v={MA}extra", "https://youtu.be/"):
            with self.subTest(link=link):
                self.assertIsNone(dang.ma_video_youtube(link))


def phan_hoi(du_lieu):
    r = mock.MagicMock()
    r.read.return_value = json.dumps(du_lieu).encode("utf-8")
    r.__enter__.return_value = r
    return r


class KenhBaiTest(unittest.TestCase):
    def setUp(self):
        dang._kenh_bai_nho.clear()
        self.addCleanup(dang._kenh_bai_nho.clear)

    def test_tra_ten_kenh_va_chi_hoi_dung_host_co_dinh(self):
        with mock.patch.object(dang.urllib.request, "urlopen", return_value=phan_hoi({"author_name": "Cậu Vàng Review", "author_url": "https://www.youtube.com/@cauvang"})) as m:
            kq = dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}?si=thamso")
        self.assertEqual(kq, {"ten": "Cậu Vàng Review", "url": "https://www.youtube.com/@cauvang"})
        req = m.call_args[0][0]
        self.assertTrue(req.full_url.startswith("https://www.youtube.com/oembed?format=json&url="))
        self.assertIn(MA, req.full_url)
        self.assertNotIn("si%3Dthamso", req.full_url)                                  # chỉ mã video đi tiếp, tham số lạ của link bị bỏ

    def test_link_la_khong_goi_ra_ngoai(self):
        with mock.patch.object(dang.urllib.request, "urlopen") as m, self.assertRaises(HTTPException) as cm:
            dang.kenh_cua_bai_youtube(f"https://evil.example/watch?v={MA}")
        self.assertEqual(cm.exception.status_code, 400)
        m.assert_not_called()

    def test_nho_ket_qua_de_khong_hoi_lai(self):
        with mock.patch.object(dang.urllib.request, "urlopen", return_value=phan_hoi({"author_name": "A", "author_url": ""})) as m:
            dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}")
            dang.kenh_cua_bai_youtube(f"https://www.youtube.com/shorts/{MA}")          # cùng video, link khác dạng
        self.assertEqual(m.call_count, 1)

    def test_het_han_nho_thi_hoi_lai(self):
        with mock.patch.object(dang.urllib.request, "urlopen", return_value=phan_hoi({"author_name": "A"})) as m:
            dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}")
            dang._kenh_bai_nho[MA] = (dang.time.time() - dang.KENH_BAI_NHO_GIAY - 1, {"ten": "A", "url": ""})
            dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}")
        self.assertEqual(m.call_count, 2)

    def test_youtube_khong_cho_xem_thi_404_va_khong_nho(self):
        loi = urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b""))
        with mock.patch.object(dang.urllib.request, "urlopen", side_effect=loi), self.assertRaises(HTTPException) as cm:
            dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}")
        self.assertEqual(cm.exception.status_code, 404)
        self.assertEqual(dang._kenh_bai_nho, {})

    def test_loi_may_chu_hoac_mang_thi_502(self):
        for loi in (urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO(b"")), urllib.error.URLError("mất mạng"), TimeoutError()):
            with self.subTest(loi=type(loi).__name__):
                with mock.patch.object(dang.urllib.request, "urlopen", side_effect=loi), self.assertRaises(HTTPException) as cm:
                    dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}")
                self.assertEqual(cm.exception.status_code, 502)

    def test_khong_nho_ket_qua_rong_va_khong_tin_url_la(self):
        with mock.patch.object(dang.urllib.request, "urlopen", return_value=phan_hoi({"author_name": "", "author_url": "https://evil.example/x"})):
            kq = dang.kenh_cua_bai_youtube(f"https://youtu.be/{MA}")
        self.assertEqual(kq, {"ten": "", "url": ""})                                   # url ngoài youtube.com bị bỏ
        self.assertEqual(dang._kenh_bai_nho, {})                                       # không có tên thì không nhớ (lần sau hỏi lại)


if __name__ == "__main__":
    unittest.main()
