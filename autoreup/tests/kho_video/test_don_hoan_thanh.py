"""Dọn video đã Hoàn thành: xoá thành phẩm và mọi dữ liệu, giữ hồ sơ link để quét kênh/lưu link sau không tải lại.

Chạy trên thư mục Kho tạm, không đụng dữ liệu thật."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from backend.kho_video.services import don_kho
from backend.kho_video.services import kho as lib

URL = "https://youtu.be/abc12345678"


class CleanCompletedTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "kho"
        self.root.mkdir()
        self._patches = [mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _file(self, rel, data=b"x" * 100):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return rel

    def _source(self, i="s1", url=URL, **extra):
        item = {"id": i, "key": lib.video_key(url), "url": url, "title": f"Gốc {i}", "channel": "Kênh A", "platform": "YouTube",
                "rel": self._file(f"YouTube/Kenh/{i}.mp4"), "ext": "mp4", "added_at": "2026-10-01T10:00:00", "size": 100,
                "audio_rel": self._file(f"YouTube/Kenh/{i}.m4a"), "audio_ext": "m4a",
                "thumb_rel": self._file(f"YouTube/Kenh/{i}.jpg"), "thumb_vi_rel": self._file(f"YouTube/Kenh/{i}.vi.jpg"),
                "srt_rel": self._file(f"YouTube/Kenh/{i}.srt"), "cues_rel": self._file(f"YouTube/Kenh/{i}.cues.json"),
                "tr_rel": self._file(f"YouTube/Kenh/{i}.tr.json"), "scan_rel": self._file(f"YouTube/Kenh/{i}.chu.json"),
                "voice_rel": f"YouTube/Kenh/{i}.voice", "stages": {"download": {"status": "success"}}, "edit": {"count": 1},
                "flow": {"status": "done", "job_id": "j1", "title_vi": "Tên Việt"}}
        self._file(f"YouTube/Kenh/{i}.voice/vi.mp3")
        self._file(f"YouTube/Kenh/{i}.voice/render/dub.mp4")
        item.update(extra)
        return item

    def _product(self, i, source_id="s1", completed=True):
        item = {"id": i, "key": f"local:{i}", "url": "", "title": f"Thành phẩm {i}", "platform": "AutoReup", "ext": "mp4",
                "rel": self._file(f"AutoReup/Thanh pham/{i}.mp4"), "thumb_rel": self._file(f"AutoReup/Thanh pham/{i}.jpg"),
                "added_at": "2026-10-02T10:00:00", "size": 100, "product": {"workflow": "W", "source_id": source_id}}
        if completed:
            item["completed"] = True
        return item

    def _exists(self, rel):
        return (self.root / rel).exists()

    def test_removes_products_and_all_source_data_but_keeps_the_link_record(self):
        lib._save_index([self._source(), self._product("p1"), self._product("p2")])
        out = lib.clean_completed(["s1"])
        self.assertEqual((out["cleaned"], out["products"], out["skipped"]), (1, 2, []))
        self.assertGreater(out["freed"], 0)
        # thành phẩm: file và hồ sơ đều mất
        self.assertIsNone(lib.get_item("p1"))
        self.assertIsNone(lib.get_item("p2"))
        for rel in ("AutoReup/Thanh pham/p1.mp4", "AutoReup/Thanh pham/p1.jpg", "AutoReup/Thanh pham/p2.mp4"):
            self.assertFalse(self._exists(rel), rel)
        # video gốc: mọi file mất, trừ ảnh bìa gốc
        for rel in ("s1.mp4", "s1.m4a", "s1.vi.jpg", "s1.srt", "s1.cues.json", "s1.tr.json", "s1.chu.json", "s1.voice/vi.mp3", "s1.voice/render/dub.mp4"):
            self.assertFalse(self._exists("YouTube/Kenh/" + rel), rel)
        self.assertTrue(self._exists("YouTube/Kenh/s1.jpg"))
        # hồ sơ giữ link, tên, kênh, ảnh bìa, dấu quy trình và đánh dấu đã dọn + hoàn thành
        s = lib.get_item("s1")
        self.assertEqual((s["url"], s["key"], s["title"], s["channel"]), (URL, lib.video_key(URL), "Gốc s1", "Kênh A"))
        self.assertEqual(s["thumb_rel"], "YouTube/Kenh/s1.jpg")
        self.assertEqual((s["flow"]["status"], s["flow"]["title_vi"]), ("done", "Tên Việt"))
        self.assertTrue(s["completed"])
        self.assertEqual(s["archived"]["reason"], "Hoàn thành")
        self.assertEqual(s["size"], 0)
        for key in lib._DERIVED_KEYS:
            self.assertNotIn(key, s)

    def test_crawl_and_save_still_see_the_video_so_it_is_not_downloaded_again(self):
        lib._save_index([self._source(), self._product("p1")])
        lib.clean_completed(["s1"])
        self.assertEqual(lib.find_by_key(lib.video_key(URL))["id"], "s1")           # luu_vao_kho/crawl bỏ qua video đã có
        self.assertEqual(lib.check_urls([URL]), {URL: "s1"})
        self.assertTrue(lib.public_item(lib.get_item("s1"))["archived"])

    def test_source_completed_without_products_is_cleaned_too(self):
        lib._save_index([self._source(completed=True)])
        out = lib.clean_completed(["s1"])
        self.assertEqual((out["cleaned"], out["products"]), (1, 0))
        self.assertFalse(self._exists("YouTube/Kenh/s1.mp4"))

    def test_not_eligible_items_are_left_alone(self):
        lib._save_index([
            self._source("a1"), self._product("pa", "a1", completed=False),                 # thành phẩm chưa Hoàn thành
            self._source("b2"),                                                              # video gốc chưa đánh dấu, không có thành phẩm
            self._source("c3", url="https://youtu.be/ccc12345678", flow={"status": "running", "job_id": "j"}, completed=True),   # chưa xử lý xong
            self._source("d4", url="https://youtu.be/ddd12345678"), self._product("pd1", "d4"), self._product("pd2", "d4", completed=False),  # còn thành phẩm chưa xong
        ])
        out = lib.clean_completed(["a1", "b2", "c3", "d4", "khong-co", "pa"])
        self.assertEqual(out["cleaned"], 0)
        self.assertEqual(sorted(out["skipped"]), sorted(["a1", "b2", "c3", "d4", "khong-co", "pa"]))
        for rel in ("a1.mp4", "b2.mp4", "c3.mp4", "d4.mp4"):
            self.assertTrue(self._exists("YouTube/Kenh/" + rel), rel)
        self.assertIsNotNone(lib.get_item("pa"))
        self.assertIsNotNone(lib.get_item("pd1"))
        self.assertTrue(self._exists("AutoReup/Thanh pham/pd1.mp4"))

    def test_second_run_has_nothing_left_to_clean(self):
        lib._save_index([self._source(), self._product("p1")])
        self.assertEqual(lib.clean_completed(["s1"])["cleaned"], 1)
        again = lib.clean_completed(["s1"])
        self.assertEqual((again["cleaned"], again["skipped"]), (0, ["s1"]))

    def test_a_product_of_another_video_is_not_touched(self):
        lib._save_index([self._source("s1"), self._product("p1", "s1"), self._source("s2", url="https://youtu.be/zzz12345678"), self._product("p2", "s2")])
        lib.clean_completed(["s1"])
        self.assertIsNotNone(lib.get_item("p2"))
        self.assertTrue(self._exists("AutoReup/Thanh pham/p2.mp4"))
        self.assertTrue(self._exists("YouTube/Kenh/s2.mp4"))

    def test_candidates_list_matches_what_gets_cleaned(self):
        lib._save_index([self._source("s1"), self._product("p1", "s1"), self._source("s2", url="https://youtu.be/zzz12345678"),
                         self._product("p2", "s2", completed=False)])
        found = don_kho.ung_vien_hoan_thanh(lib.list_items())
        self.assertEqual([c["id"] for c in found["items"]], ["s1"])
        self.assertEqual((found["count"], found["products"]), (1, 1))
        self.assertEqual(found["items"][0]["title"], "Tên Việt")                       # ưu tiên tên tiếng Việt
        self.assertGreater(found["bytes"], 400)                                         # video + tiếng + bản tiếng + thành phẩm
        lib.clean_completed(["s1"])
        self.assertEqual(don_kho.ung_vien_hoan_thanh(lib.list_items())["count"], 0)

    def test_disabled_library_does_nothing(self):
        lib._save_index([self._source(completed=True)])
        with mock.patch.object(lib, "LIBRARY_ENABLED", False):
            self.assertEqual(lib.clean_completed(["s1"])["cleaned"], 0)
        self.assertTrue(self._exists("YouTube/Kenh/s1.mp4"))




class TuDonSauNNgayTest(CleanCompletedTest):
    """Việc lịch tự dọn video Hoàn thành sau N ngày (21/11/2026, người dùng: "thêm trình dọn dẹp các video đã vào trạng thái hoàn thành sau 7 ngày",
    "dọn dẹp video nhưng vẫn giữ lại link để sau này crawl video vào kho không bị quét lại"): `don_kho.ung_vien_hoan_thanh_qua` + `tang_luu_tru._don_hoan_thanh`."""
    BAY_GIO = "2026-11-28T12:00:00"

    def _luc(self, moc):
        import time
        return time.mktime(time.strptime(moc, "%Y-%m-%dT%H:%M:%S"))

    def _cum(self, ma, url, goc_xong, tp_xong):
        p = self._product(f"p{ma}", ma)
        if tp_xong:
            p["completed_at"] = tp_xong
        return [self._source(ma, url=url, completed=True, completed_at=goc_xong), p]

    def test_moc_la_luc_ca_cum_hoan_thanh(self):
        items = self._cum("s1", URL, "2026-11-10T08:00:00", "2026-11-21T09:00:00")
        self.assertEqual(don_kho.moc_hoan_thanh(items, "s1"), self._luc("2026-11-21T09:00:00"), "thành phẩm Hoàn thành sau cùng quyết định mốc")

    def test_chi_lay_cum_da_du_so_ngay_khong_ro_ngay_thi_khong_don(self):
        lib._save_index([*self._cum("s1", URL, "2026-11-20T08:00:00", "2026-11-21T09:00:00"),                        # 7 ngày 3 giờ trước: dọn
                         *self._cum("s2", "https://youtu.be/bbb12345678", "2026-11-25T08:00:00", "2026-11-25T09:00:00"),  # mới 3 ngày: chưa
                         self._source("s3", url="https://youtu.be/ccc12345678", completed=True)])                    # không có mốc: không dọn
        ds = don_kho.ung_vien_hoan_thanh_qua(lib.list_items(), 7, self._luc(self.BAY_GIO))
        self.assertEqual([u["id"] for u in ds["items"]], ["s1"])
        self.assertEqual((ds["chua_du_ngay"], ds["khong_ro_ngay"]), (1, 1))

    def test_viec_lich_don_du_ngay_va_van_giu_link_de_khong_tai_lai(self):
        from backend.tang.services import tang_luu_tru
        lib._save_index([*self._cum("s1", URL, "2026-11-20T08:00:00", "2026-11-21T09:00:00"),
                         *self._cum("s2", "https://youtu.be/bbb12345678", "2026-11-25T08:00:00", "2026-11-25T09:00:00")])
        da_len = {"ps1": {"du": True}, "ps2": {"du": True}}
        with mock.patch("time.time", return_value=self._luc(self.BAY_GIO)), \
                mock.patch("backend.tu_dong_hoa.services.kiem_bai_dang.kiem", return_value=da_len):
            kq = tang_luu_tru._don_hoan_thanh({"so_ngay": 7})
        self.assertEqual((kq["don"], kq["thanh_pham"], kq["chua_du_ngay"], kq["chua_dang_du"]), (1, 1, 1, 0))
        self.assertGreater(kq["giai_phong"], 0)
        self.assertFalse(self._exists("YouTube/Kenh/s1.mp4"))
        self.assertIsNone(lib.get_item("ps1"))
        self.assertTrue(lib.get_item("s1")["archived"])
        self.assertEqual(lib.find_by_key(lib.video_key(URL))["id"], "s1", "lấy video về Kho sau này thấy video đã có (giữ link): không tải lại")
        self.assertTrue(self._exists("YouTube/Kenh/s2.mp4"), "chưa đủ 7 ngày: giữ nguyên")
        self.assertIsNotNone(lib.get_item("ps2"))

    def test_chua_thay_bai_tren_nen_tang_thi_khong_don_va_bao(self):
        """27/11/2026, người dùng: "cần check đủ đăng đủ các nền tảng thì mới được dọn dẹp ... phải mở nền tảng đó lên kiểm tra": cụm đủ ngày mà lần
        kiểm thật chưa thấy đủ bài (hoặc không kiểm được) thì GIỮ NGUYÊN và kể trong kết quả; cụm kiểm đủ thì dọn."""
        from backend.tang.services import tang_luu_tru
        lib._save_index([*self._cum("s1", URL, "2026-11-20T08:00:00", "2026-11-21T09:00:00"),
                         *self._cum("s2", "https://youtu.be/bbb12345678", "2026-11-20T08:00:00", "2026-11-21T09:00:00")])
        ket = {"ps1": {"du": True, "nen_tang": {"tiktok": {"kq": "co"}}},
               "ps2": {"du": False, "nen_tang": {"tiktok": {"kq": "khong_thay"}, "youtube": {"kq": "co"}}}}
        with mock.patch("time.time", return_value=self._luc(self.BAY_GIO)), \
                mock.patch("backend.tu_dong_hoa.services.kiem_bai_dang.kiem", return_value=ket) as kiem:
            kq = tang_luu_tru._don_hoan_thanh({"so_ngay": 7})
        self.assertEqual(sorted(tp["id"] for tp in kiem.call_args[0][0]), ["ps1", "ps2"], "kiểm mọi thành phẩm Hoàn thành")
        self.assertEqual((kq["don"], kq["chua_dang_du"]), (1, 1))
        self.assertEqual(kq["chua_dang_du_ds"][0]["id"], "s2")
        self.assertIn("TikTok: không thấy bài", kq["chua_dang_du_ds"][0]["ly_do"])
        self.assertTrue(self._exists("YouTube/Kenh/s2.mp4"), "chưa thấy đủ bài: KHÔNG dọn")
        self.assertIsNotNone(lib.get_item("ps2"))
        self.assertIsNone(lib.get_item("ps1"), "đã thấy đủ bài: dọn")

    def test_kiem_khong_duoc_thi_khong_don(self):
        from backend.tang.services import tang_luu_tru
        lib._save_index(self._cum("s1", URL, "2026-11-20T08:00:00", "2026-11-21T09:00:00"))
        ket = {"ps1": {"du": False, "nen_tang": {"facebook": {"kq": "khong_kiem", "chi_tiet": "chưa đăng nhập"}}}}
        with mock.patch("time.time", return_value=self._luc(self.BAY_GIO)), \
                mock.patch("backend.tu_dong_hoa.services.kiem_bai_dang.kiem", return_value=ket):
            kq = tang_luu_tru._don_hoan_thanh({"so_ngay": 7})
        self.assertEqual((kq["don"], kq["chua_dang_du"]), (0, 1))
        self.assertTrue(self._exists("YouTube/Kenh/s1.mp4"))

    def test_kiem_tra_so_ngay(self):
        from fastapi import HTTPException
        from backend.tang.services import tang_luu_tru
        self.assertEqual(tang_luu_tru._kiem_tra_don({}), {"so_ngay": 1}, "27/11/2026: mặc định 1 ngày (có kiểm bài trên nền tảng trước khi dọn)")
        for sai in (0, 366, "abc"):
            with self.assertRaises(HTTPException):
                tang_luu_tru._kiem_tra_don({"so_ngay": sai})


class CumMotLuotTest(unittest.TestCase):
    """`kho.completed_units` (một lượt qua Kho, 16/12/2026) phải cho ĐÚNG kết quả của `completed_unit` gọi từng mã, ở mọi trường hợp biên."""

    def _kho(self):
        tp = lambda i, src, xong=True: {"id": i, "platform": lib.PRODUCT_PLATFORM, "product": {"source_id": src}, "completed": xong}
        return [
            {"id": "a", "platform": "YouTube", "flow": {"status": "done"}},                       # có 2 thành phẩm đã Hoàn thành
            tp("a1", "a"), tp("a2", "a"),
            {"id": "b", "platform": "YouTube", "flow": {"status": "done"}},                       # một thành phẩm chưa Hoàn thành
            tp("b1", "b"), tp("b2", "b", xong=False),
            {"id": "c", "platform": "YouTube", "flow": {"status": "done"}, "completed": True},    # không thành phẩm, tự Hoàn thành
            {"id": "d", "platform": "YouTube", "flow": {"status": "done"}},                       # không thành phẩm, chưa Hoàn thành
            {"id": "e", "platform": "YouTube", "flow": {"status": "running"}, "completed": True}, # chưa xử lý xong
            {"id": "f", "platform": "YouTube", "flow": {"status": "done"}, "archived": {"at": "x"}, "completed": True},
            {"id": "c", "platform": "YouTube", "flow": {"status": "running"}},                    # trùng mã: chỉ mục đầu được xét
            tp("x1", "khong-co"),                                                                  # thành phẩm mồ côi
        ]

    def test_giong_het_completed_unit_tung_ma(self):
        items = self._kho()
        mot_luot = lib.completed_units(items)
        for ma in {i["id"] for i in items}:
            cu = lib.completed_unit(items, ma)
            moi = mot_luot.get(ma)
            self.assertEqual(None if cu is None else (cu[0]["id"], [p["id"] for p in cu[1]]),
                             None if moi is None else (moi[0]["id"], [p["id"] for p in moi[1]]), ma)
        self.assertEqual(set(mot_luot), {"a", "c", "f"})

    def test_cum_hoan_thanh_bo_cum_da_don(self):
        self.assertEqual(list(don_kho.cum_hoan_thanh(self._kho())), ["a", "c"])

    def test_tree_size_dem_ca_thu_muc_con(self):
        with tempfile.TemporaryDirectory() as tmp:
            goc = Path(tmp) / "v.voice"
            (goc / "con" / "chau").mkdir(parents=True)
            (goc / "a.mp3").write_bytes(b"x" * 10)
            (goc / "con" / "b.mp3").write_bytes(b"x" * 20)
            (goc / "con" / "chau" / "c.mp3").write_bytes(b"x" * 30)
            self.assertEqual(lib._tree_size(goc), 60)
            self.assertEqual(lib._tree_size(Path(tmp) / "khong-co"), 0)


if __name__ == "__main__":
    unittest.main()
