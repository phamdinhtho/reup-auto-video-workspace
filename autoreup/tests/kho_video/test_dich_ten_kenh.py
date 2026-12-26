"""Dịch tên kênh nguồn sang tiếng Việt: POST /api/profiles/{id}/translate-name lưu `name_vi` cạnh tên gốc, Lịch nhận lại qua `_crawl_public`."""

import asyncio
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.kho_video.routes import kenh as route
from backend.tu_dong_hoa.services import quy_trinh


def _kenh(**them):
    return {"id": "p1", "platform": "Bilibili", "name": "口袋里的妖怪AI", "url": "https://space.bilibili.com/1", **them}


class DichTenKenhTest(unittest.TestCase):
    def chay(self, kenh, kq, pid="p1"):
        luu = []
        with mock.patch.object(route, "_load_profiles", return_value=[kenh]), \
                mock.patch.object(route, "_save_profiles", side_effect=luu.append), \
                mock.patch.object(route, "translate_texts", return_value=[kq]) as dich:
            ket_qua = asyncio.run(route.api_profiles_translate_name(pid))
        return ket_qua, luu, dich

    def test_luu_ten_viet_canh_ten_goc(self):
        kenh = _kenh()
        ket_qua, luu, dich = self.chay(kenh, {"text": "  Yêu quái   trong túi AI ", "src": "zh"})
        self.assertEqual(ket_qua["name_vi"], "Yêu quái trong túi AI")              # gộp khoảng trắng
        self.assertEqual(ket_qua["name"], "口袋里的妖怪AI")                         # tên gốc giữ nguyên
        self.assertEqual(luu[0][0]["name_vi"], "Yêu quái trong túi AI")
        self.assertEqual(dich.call_args.args[:2], (["口袋里的妖怪AI"], "vi"))

    def test_ten_khong_doi_sau_khi_dich_thi_khong_luu(self):
        _, luu, _ = self.chay(_kenh(name="Ăn Gì Hôm Nay"), {"text": "ăn gì hôm nay", "src": "vi"})
        self.assertEqual(luu, [])

    def test_khong_co_trinh_dich_thi_bao_loi_va_khong_luu(self):
        luu = []
        with mock.patch.object(route, "_load_profiles", return_value=[_kenh()]), \
                mock.patch.object(route, "_save_profiles", side_effect=luu.append), \
                mock.patch.object(route, "translate_texts", return_value=[{"text": "口袋里的妖怪AI", "src": None, "error": True}]):
            with self.assertRaises(HTTPException) as cm:
                asyncio.run(route.api_profiles_translate_name("p1"))
        self.assertEqual(cm.exception.status_code, 422)
        self.assertEqual(luu, [])

    def test_khong_co_kenh_thi_404(self):
        with self.assertRaises(HTTPException) as cm:
            self.chay(_kenh(), {"text": "x"}, pid="khac")
        self.assertEqual(cm.exception.status_code, 404)

    def test_lich_nhan_ten_viet_qua_crawl_public(self):
        w = {"crawl": {"limit": 5, "profiles": ["p1", "p2", "mat"]}}
        with mock.patch.object(quy_trinh, "_load_profiles", return_value=[_kenh(name_vi="Yêu quái trong túi AI"), _kenh(id="p2", name="K")]):
            ds = quy_trinh._crawl_public(w)["profiles"]
        self.assertEqual([(p["id"], p["name_vi"], p["missing"]) for p in ds], [("p1", "Yêu quái trong túi AI", False), ("p2", None, False), ("mat", None, True)])


if __name__ == "__main__":
    unittest.main()
