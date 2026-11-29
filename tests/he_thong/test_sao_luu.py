"""Sao lưu và khôi phục cấu hình (he_thong/services/sao_luu_cau_hinh.py), không chứa bí mật."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.he_thong.routes import sao_luu as tuyen_sao_luu
from backend.he_thong.models.yeu_cau import YeuCauKhoiPhucSaoLuu
from backend.he_thong.services import sao_luu_cau_hinh as dich_vu_sao_luu
from backend.kho_video.services import kho as lib
from backend.kho_video.services import kenh as profiles_mod
from backend.tu_dong_hoa.services import lich as schedule_mod
from backend.tu_dong_hoa.services import gui_studio as studio_mod
from backend.tu_dong_hoa.services import quy_trinh as wf_mod


def wf(wid="w1", name="Quy trình A", **kw):
    return {"id": wid, "name": name, "options": {"mode": "dub", "langs": ["vi", "en"], "gender": "Female"}, "sources": ["YouTube"], "limit": 5,
            "schedule": {"enabled": True, "mode": "daily", "at": "09:30", "window_on": True, "window_from": "22:00", "window_to": "06:00"},
            "crawl": {"profiles": ["pr1"], "limit": 20}, "created_at": "2026-10-01T08:00:00", **kw}


PROFILES = [
    {"id": "pr1", "platform": "YouTube", "name": "Kênh Ẩm Thực", "url": "https://www.youtube.com/@amthuc", "avatar": "https://img.example/a.jpg",
     "added_at": "2026-10-01T00:00:00+00:00", "last_checked_at": None, "seen_ids": [], "crawled_to": 30, "crawl_complete": False, "crawled_at": 1700000000.0},
    {"id": "pr2", "platform": "TikTok", "name": "nguoidung", "url": "https://www.tiktok.com/@nguoidung", "avatar": None, "seen_ids": []},
]


class CaSaoLuu(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "kho").mkdir()
        self._patches = [
            mock.patch.object(lib, "LIBRARY_DIR", self.root / "kho"), mock.patch.object(lib, "INDEX_FILE", self.root / "kho" / "index.json"),
            mock.patch.object(lib, "_index_cache", None),
            mock.patch.object(profiles_mod, "PROFILES_FILE", self.root / "profiles.json"),
            mock.patch.object(wf_mod, "WORKFLOWS_FILE", self.root / "workflows.json"),
            mock.patch.object(schedule_mod, "SCHEDULE_FILE", self.root / "schedule.json"),
            mock.patch.object(studio_mod, "STUDIO_FILE", self.root / "studio.json"),
            mock.patch.object(wf_mod, "_active", None)]
        for p in self._patches:
            p.start()
        profiles_mod._save_profiles([dict(p) for p in PROFILES])
        wf_mod._save([wf(history=[{"id": "run1"}])])
        schedule_mod._save_state({"auto": {"enabled": True, "mode": "daily", "every_hours": 6, "at": "07:15", "next_run": 1.0},
                                  "channels": {"pr1": {"enabled": True, "limit": 7}}, "history": [{"id": "h1"}]})
        studio_mod._save_cfg({"url": "http://127.0.0.1:8787", "page": "reup", "targets": ["facebook"]})

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()


class XuatBanSaoTest(CaSaoLuu):
    def test_ban_sao_co_bon_phan_va_khong_co_lich_su_chay(self):
        ban_sao = dich_vu_sao_luu.tao_ban_sao_cau_hinh()
        self.assertEqual((ban_sao["app"], ban_sao["version"]), (dich_vu_sao_luu.TEN_UNG_DUNG, dich_vu_sao_luu.PHIEN_BAN))
        self.assertEqual([kenh["id"] for kenh in ban_sao["profiles"]], ["pr1", "pr2"])
        self.assertEqual(ban_sao["workflows"][0]["name"], "Quy trình A")
        self.assertNotIn("history", ban_sao["workflows"][0])
        self.assertEqual(ban_sao["schedule"]["channels"]["pr1"]["limit"], 7)
        self.assertNotIn("history", ban_sao["schedule"])
        self.assertEqual(ban_sao["studio"]["page"], "reup")

    def test_ban_sao_la_json_va_khong_chua_khoa_bi_mat(self):
        van_ban = json.dumps(dich_vu_sao_luu.tao_ban_sao_cau_hinh(), ensure_ascii=False).lower()
        for chuoi_bi_mat in ("cookie", "api_key", "apikey", "token", "password", "sessdata"):
            self.assertNotIn(chuoi_bi_mat, van_ban)


class KhoiPhucTest(CaSaoLuu):
    def test_khoi_phuc_lai_day_du_sau_khi_mat_cau_hinh(self):
        ban_sao = dich_vu_sao_luu.tao_ban_sao_cau_hinh()
        for f in ("profiles.json", "workflows.json", "schedule.json", "studio.json"):
            (self.root / f).unlink()
        ket_qua = dich_vu_sao_luu.khoi_phuc_cau_hinh(ban_sao)
        self.assertEqual(ket_qua["restored"], {"profiles": 2, "workflows": 1, "schedule": 1, "studio": 1})
        self.assertEqual(ket_qua["skipped"], {})
        cac_kenh = profiles_mod._load_profiles()
        self.assertEqual([(kenh["id"], kenh["url"], kenh.get("crawled_to")) for kenh in cac_kenh], [("pr1", "https://www.youtube.com/@amthuc", 30), ("pr2", "https://www.tiktok.com/@nguoidung", None)])
        quy_trinh = wf_mod._load()[0]
        self.assertEqual((quy_trinh["id"], quy_trinh["name"], quy_trinh["crawl"]["profiles"], quy_trinh["schedule"]["window_on"], quy_trinh["options"]["langs"]), ("w1", "Quy trình A", ["pr1"], True, ["vi", "en"]))
        # lịch riêng trong bản sao cũ KHÔNG bật lại (29/11/2026): lịch tự chạy là việc lịch tầng Xử lý, bật lịch riêng sẽ thành hai lịch
        self.assertEqual((quy_trinh["schedule"]["enabled"], quy_trinh["schedule"]["next_run"], quy_trinh["schedule"]["at"]), (False, None, "09:30"))
        trang_thai_lich = schedule_mod._load_state()
        self.assertEqual(trang_thai_lich["channels"], {"pr1": {"enabled": True, "limit": 7}})
        self.assertEqual(trang_thai_lich["auto"]["at"], "07:15")
        self.assertEqual(studio_mod._load_cfg(), {"url": "http://127.0.0.1:8787", "page": "reup", "targets": ["facebook"]})

    def test_khoi_phuc_giu_ban_bak_va_lich_su_lich_hien_tai(self):
        dich_vu_sao_luu.khoi_phuc_cau_hinh(dich_vu_sao_luu.tao_ban_sao_cau_hinh())
        self.assertTrue((self.root / "profiles.json.bak").is_file())
        self.assertTrue((self.root / "workflows.json.bak").is_file())
        self.assertEqual(schedule_mod._load_state()["history"], [{"id": "h1"}])

    def test_bo_qua_va_bao_lai_muc_khong_hop_le(self):
        ban_sao = dich_vu_sao_luu.tao_ban_sao_cau_hinh()
        ban_sao["profiles"] += [{"id": "bad1", "platform": "YouTube", "name": "x", "url": "https://evil.example.com/@x"},
                               {"id": "pr1", "platform": "YouTube", "name": "trùng mã", "url": "https://www.youtube.com/@khac"},
                               {"id": "pr3", "platform": "YouTube", "name": "trùng link", "url": "https://www.youtube.com/@amthuc"}, "rác", {"name": "thiếu mã"}]
        ban_sao["workflows"] += [wf("w2", "Sai ngôn ngữ", options={"mode": "dub", "langs": ["xx"]}), wf("w1", "Trùng mã"), wf("w3", "")]
        ket_qua = dich_vu_sao_luu.khoi_phuc_cau_hinh(ban_sao)
        self.assertEqual(ket_qua["restored"]["profiles"], 2)
        self.assertEqual(ket_qua["skipped"]["profiles"], 5)
        self.assertEqual((ket_qua["restored"]["workflows"], ket_qua["skipped"]["workflows"]), (1, 3))

    def test_loai_kenh_thuoc_ho_so_khong_ton_tai(self):
        ban_sao = dich_vu_sao_luu.tao_ban_sao_cau_hinh()
        ban_sao["schedule"]["channels"]["ghost"] = {"enabled": True, "limit": 5}
        dich_vu_sao_luu.khoi_phuc_cau_hinh(ban_sao)
        self.assertEqual(list(schedule_mod._load_state()["channels"]), ["pr1"])

    def test_tu_choi_studio_ngoai_may_nhung_van_khoi_phuc_phan_khac(self):
        ban_sao = dich_vu_sao_luu.tao_ban_sao_cau_hinh()
        ban_sao["studio"]["url"] = "http://evil.example.com:8787"
        ket_qua = dich_vu_sao_luu.khoi_phuc_cau_hinh(ban_sao)
        self.assertNotIn("studio", ket_qua["restored"])
        self.assertTrue(any("Studio" in ghi_chu for ghi_chu in ket_qua["notes"]))
        self.assertEqual(studio_mod._load_cfg()["url"], "http://127.0.0.1:8787")          # giữ cấu hình cũ

    def test_ban_sao_mot_phan_chi_cap_nhat_cac_phan_co_mat(self):
        ket_qua = dich_vu_sao_luu.khoi_phuc_cau_hinh({"app": dich_vu_sao_luu.TEN_UNG_DUNG, "version": 1, "studio": {"url": "http://localhost:9000", "page": "p", "targets": ["youtube", "x"]}})
        self.assertEqual(ket_qua["restored"], {"studio": 1})
        self.assertEqual(studio_mod._load_cfg()["targets"], ["youtube"])
        self.assertEqual(len(profiles_mod._load_profiles()), 2)

    def test_tu_choi_sai_file_phien_ban_moi_hon_va_quy_trinh_dang_chay(self):
        with self.assertRaises(HTTPException) as e:
            dich_vu_sao_luu.khoi_phuc_cau_hinh({"app": "Khac", "version": 1})
        self.assertEqual(e.exception.status_code, 400)
        with self.assertRaises(HTTPException):
            dich_vu_sao_luu.khoi_phuc_cau_hinh({"app": dich_vu_sao_luu.TEN_UNG_DUNG, "version": dich_vu_sao_luu.PHIEN_BAN + 1})
        with self.assertRaises(HTTPException) as e:
            dich_vu_sao_luu.khoi_phuc_cau_hinh({"app": dich_vu_sao_luu.TEN_UNG_DUNG, "version": 1})
        self.assertEqual(e.exception.status_code, 400)
        with mock.patch.object(wf_mod, "_active", "w1"):
            with self.assertRaises(HTTPException) as e:
                dich_vu_sao_luu.khoi_phuc_cau_hinh(dich_vu_sao_luu.tao_ban_sao_cau_hinh())
            self.assertEqual(e.exception.status_code, 409)


class RouteTest(CaSaoLuu):
    def test_route_xuat_va_khoi_phuc_ban_sao(self):
        ban_sao = asyncio.run(tuyen_sao_luu.xuat_ban_sao_cau_hinh())
        ket_qua = asyncio.run(tuyen_sao_luu.khoi_phuc_cau_hinh(YeuCauKhoiPhucSaoLuu(bundle=ban_sao)))
        self.assertEqual(ket_qua["restored"]["profiles"], 2)

    def test_tu_choi_ban_sao_qua_lon(self):
        ban_sao_lon = {"app": dich_vu_sao_luu.TEN_UNG_DUNG, "version": 1, "profiles": [{"x": "y" * 1000}] * 3000}
        with self.assertRaises(HTTPException) as e:
            asyncio.run(tuyen_sao_luu.khoi_phuc_cau_hinh(YeuCauKhoiPhucSaoLuu(bundle=ban_sao_lon)))
        self.assertEqual(e.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
