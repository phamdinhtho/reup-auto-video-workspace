"""Video Bilibili NHIỀU PHẦN (分P) lấy đủ mọi phần (27/11/2026, người dùng: "có, làm thêm tự lấy đủ mọi phần").

Danh sách phần của Bilibili giả lập (không gọi mạng), Kho tạm."""

import unittest
from unittest import mock

from backend.kho_video.services import kho as lib
from backend.kho_video.services import crawl_kenh as crawl
from backend.kho_video.services import luu_vao_kho as save
from backend.kho_video.services import kenh
from backend.tai_ve.services import bilibili_nhieu_phan as bnp
from backend.tai_ve.services import snap_wc as snap_wc_mod
from tests.kho_video.test_luu_kho_crawl import _LibraryCase, _data, _fake_download

BV = "BV1sCy2zvEAY"
BA_PHAN = [{"p": 1, "ten": "1", "giay": 3300.1}, {"p": 2, "ten": "2", "giay": 3290.0}, {"p": 3, "ten": "3", "giay": 3303.5}]


class KhoaVaLinkTest(unittest.TestCase):
    def test_moi_phan_tu_2_co_khoa_rieng_phan_1_giu_khoa_cu(self):
        goc = lib.video_key(f"https://www.bilibili.com/video/{BV}")
        self.assertEqual(goc, f"bilibili.com/video/{BV}")
        self.assertEqual(lib.video_key(f"https://www.bilibili.com/video/{BV}?p=1"), goc)                      # phần 1 = video đã lưu trước đây
        self.assertEqual(lib.video_key(f"https://www.bilibili.com/video/{BV}/?p=2&vd_source=abc"), goc + "?p=2")   # tham số khác không vào khoá
        self.assertNotEqual(lib.video_key(f"https://m.bilibili.com/video/{BV}?p=3"), goc + "?p=2")
        self.assertEqual(lib.video_key("https://www.youtube.com/watch?v=abc&p=2"), "youtube:abc")               # không đụng nền tảng khác

    def test_doc_link_va_tieu_de(self):
        self.assertEqual(bnp.bv_va_phan(f"https://www.bilibili.com/video/{BV}?p=2"), (BV, 2))
        self.assertEqual(bnp.bv_va_phan(f"https://www.bilibili.com/video/{BV}/"), (BV, None))
        self.assertEqual(bnp.bv_va_phan("https://www.youtube.com/watch?v=x"), (None, None))
        self.assertEqual((bnp.link_phan(BV, 1), bnp.link_phan(BV, 3)), (f"https://www.bilibili.com/video/{BV}", f"https://www.bilibili.com/video/{BV}?p=3"))
        self.assertEqual((bnp.phan_tu_id(f"{BV}_p2"), bnp.phan_tu_id(BV)), (2, None))
        self.assertEqual(bnp.bo_duoi_tieu_de("全程笑到跺脚 p01 1"), "全程笑到跺脚")
        self.assertEqual(bnp.bo_duoi_tieu_de("Phim p01 第1季"), "Phim")
        self.assertIsNone(bnp.DUOI_TIEU_DE.search("Top 10 phim hay"))
        self.assertEqual(bnp.ten_phan_tu_tieu_de("【1-10季】Phim p04 10季", 4), "10季")
        self.assertEqual(bnp.ten_phan_tu_tieu_de("Phim có chữ p02 ở giữa p02 5-7季", 2), "5-7季")   # đuôi tìm từ cuối
        self.assertEqual((bnp.ten_phan_tu_tieu_de("Phim p01 1-4季", 2), bnp.ten_phan_tu_tieu_de("", 1)), ("", ""))

    def test_danh_sach_phan_doc_api_pagelist(self):
        tra = [{"cid": 1, "page": 2, "part": "Hai", "duration": 3290}, {"cid": 2, "page": 1, "part": "Một", "duration": 3300}, {"page": "x"}]
        with mock.patch.object(bnp, "bilibili_cached", lambda key, fetch, ttl=None: fetch()), \
                mock.patch.object(bnp, "bilibili_cookie", return_value=""), \
                mock.patch.object(bnp, "_bilibili_json", return_value=tra) as goi:
            ra = bnp.danh_sach_phan(BV)
        self.assertIn("x/player/pagelist?bvid=" + BV, goi.call_args.args[1])
        self.assertEqual(ra, [{"p": 1, "ten": "Một", "giay": 3300.0}, {"p": 2, "ten": "Hai", "giay": 3290.0}])


class LuuMotPhanTest(_LibraryCase):
    def _chay(self, url, phan_bilibili=1, ds=BA_PHAN):
        platform, key = save._check_link(url)
        job_id, _ = save._new_job(url, platform, key)
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(title="Phim p01 1", duration=9893.67, phan_bilibili=phan_bilibili, channel="K"))), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(lib, "probe_duration", return_value=None), \
                mock.patch.object(bnp, "danh_sach_phan", return_value=ds) as hoi:
            save._run_job(job_id, url, platform, key)
        return lib._jobs[job_id], lib.find_by_key(key), hoi

    def test_luu_phan_1_ghi_so_phan_thoi_luong_cua_phan_va_cac_phan_con_thieu(self):
        job, item, _ = self._chay(f"https://www.bilibili.com/video/{BV}")
        self.assertEqual(job["status"], "done")
        self.assertEqual(item["nhieu_phan"], {"bvid": BV, "p": 1, "tong": 3, "ten_phan": "1"})   # tên phần để so trùng nội dung về sau
        self.assertEqual(item["duration"], 3300.1, "thời lượng của phần 1, không phải tổng 9893 của cả video")
        self.assertEqual([p["url"] for p in job["phan_khac"]], [f"https://www.bilibili.com/video/{BV}?p=2", f"https://www.bilibili.com/video/{BV}?p=3"])
        self.assertEqual(lib.public_item(item)["nhieu_phan"]["tong"], 3)

    def test_video_mot_phan_khong_hoi_danh_sach(self):
        job, item, hoi = self._chay(f"https://www.bilibili.com/video/{BV}", phan_bilibili=None)
        hoi.assert_not_called()
        self.assertNotIn("nhieu_phan", item)
        self.assertNotIn("phan_khac", job)

    def test_hoi_danh_sach_loi_van_luu_nhu_video_thuong(self):
        platform, key = save._check_link(f"https://www.bilibili.com/video/{BV}")
        job_id, _ = save._new_job(f"https://www.bilibili.com/video/{BV}", platform, key)
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(phan_bilibili=1))), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(bnp, "danh_sach_phan", side_effect=RuntimeError("412")):
            save._run_job(job_id, f"https://www.bilibili.com/video/{BV}", platform, key)
        self.assertEqual(lib._jobs[job_id]["status"], "done")
        self.assertNotIn("nhieu_phan", lib.find_by_key(key))

    def test_luu_tay_mot_phan_thi_xep_hang_cac_phan_con_thieu(self):
        lan = []
        with mock.patch.object(save, "_run_job", lambda job_id, *a, **k: lib._jobs[job_id].update(status="done", phan_khac=[{"url": f"https://www.bilibili.com/video/{BV}?p=2", "title": "x"}])), \
                mock.patch.object(save, "start_batch", side_effect=lambda urls, workflow_id=None, tu_dong=False: lan.append((urls, workflow_id, tu_dong))):
            platform, key = save._check_link(f"https://www.bilibili.com/video/{BV}")
            job_id, _ = save._new_job(f"https://www.bilibili.com/video/{BV}", platform, key, extra={"gan_quy_trinh": "wf1"})
            save._luu_roi_xep_phan(job_id, f"https://www.bilibili.com/video/{BV}", platform, key)
        # các phần còn thiếu vào cùng quy trình đã chọn, đánh dấu do máy xếp (link `?p=N` của chúng không phải người dùng chọn riêng phần)
        self.assertEqual(lan, [([f"https://www.bilibili.com/video/{BV}?p=2"], "wf1", True)])


class ChonQuyTrinhKhiThemLinkTest(LuuMotPhanTest):
    """Hộp "Thêm video vào Kho bằng link" có chọn quy trình (29/11/2026, người dùng: "chỗ này thêm chọn Quy trình")."""

    def test_video_luu_moi_mang_quy_trinh_da_chon_ngay_luc_tao_muc(self):
        url = f"https://www.bilibili.com/video/{BV}"
        with mock.patch.object(save.threading, "Thread") as luong:
            kq = save.start_batch([url, "https://youtu.be/dang-co"], workflow_id="wf1")
        self.assertEqual([r["status"] for r in kq], ["started", "started"])
        self.assertEqual(luong.call_args.kwargs["args"][1], "wf1")                          # lô chạy nền mang quy trình đã chọn
        job_id = kq[0]["job_id"]
        self.assertEqual(lib._jobs[job_id]["gan_quy_trinh"], "wf1")
        platform, key = save._check_link(url)
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(channel="K"))), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download), \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(lib, "probe_duration", return_value=None):
            save._run_job(job_id, url, platform, key)
        self.assertEqual(lib.find_by_key(key)["workflow_id"], "wf1")

    def test_khong_chon_thi_khong_gan_va_video_da_co_giu_nguyen(self):
        self._save_item("i1", "youtube:have")
        with mock.patch.object(save.threading, "Thread"):
            kq = save.start_batch(["https://youtu.be/have", "https://youtu.be/moi"], workflow_id="wf1")
            kq2 = save.start_batch(["https://youtu.be/khac"])
        self.assertEqual(kq[0]["status"], "exists")
        self.assertNotIn("workflow_id", lib.get_item("i1"))                                   # video đã có: không tự chuyển quy trình
        self.assertNotIn("gan_quy_trinh", lib._jobs[kq2[0]["job_id"]])
        with mock.patch.object(save.threading, "Thread"):                                    # link đang lưu dở: lần dán sau có chọn quy trình thì theo quy trình đó
            save.start_batch(["https://youtu.be/khac"], workflow_id="wf2")
        self.assertEqual(lib._jobs[kq2[0]["job_id"]]["gan_quy_trinh"], "wf2")


class FileCutTest(_LibraryCase):
    """Lỗi thật 27/11/2026: Bilibili phát bản mp4 gộp sẵn chỉ có 55 phút đầu của video 2 giờ 45 (đủ từng byte theo dung lượng nó báo), Kho lưu luôn,
    rồi bước chia video dài báo "Phần 2 dài 0 giây". Nay file / luồng ngắn hơn hẳn thời lượng của nền tảng là file CỤT: thử cách tải khác, không lưu."""
    URL = "https://www.bilibili.com/video/BV1zzzzzzzzz"

    def _chay(self, luong=None, file=None, snap=None, ung_ho=False):
        platform, key = save._check_link(self.URL)
        job_id, _ = save._new_job(self.URL, platform, key)
        tai = []

        def download(*a, **k):
            tai.append(1)
            return _fake_download(*a, **k)
        pv = [mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(duration=9893.67, download_height=1080))),
              mock.patch.object(save, "_download_stream", side_effect=download),
              mock.patch.object(save, "_fetch_thumb", return_value=False),
              mock.patch.object(save, "_thoi_luong_luong", return_value=luong),
              mock.patch.object(lib, "probe_duration", return_value=file),
              mock.patch.object(bnp, "chi_cho_nguoi_ung_ho", return_value=ung_ho)]
        if snap is not None:
            pv += [mock.patch.object(snap_wc_mod, "available", return_value=True), mock.patch.object(save, "_via_snapwc", side_effect=snap)]
        for p in pv:
            p.start()
        try:
            save._run_job(job_id, self.URL, platform, key)
        finally:
            for p in pv:
                p.stop()
        return lib._jobs[job_id], lib.find_by_key(key), tai

    def test_luong_cut_do_truoc_khi_tai_thi_khong_tai_va_khong_luu(self):
        job, item, tai = self._chay(luong=3300.1)
        self.assertEqual(job["status"], "error")
        self.assertIn("bị cụt", job["error"])
        self.assertIn("55 phút", job["error"])
        self.assertIsNone(item)
        self.assertEqual(tai, [], "không tải hàng trăm MB một luồng đã biết là cụt")

    def test_file_cut_sau_khi_tai_thi_xoa_file_va_khong_luu(self):
        job, item, tai = self._chay(luong=None, file=3300.1)
        self.assertEqual((job["status"], item), ("error", None))
        self.assertEqual(tai, [1])
        self.assertEqual([p for p in self.root.rglob("*.mp4")], [], "file cụt đã bị xoá")

    def test_luong_cut_thi_thu_snapwc(self):
        f = self.root / "snap.mp4"

        def snap(url, data, job):
            f.write_bytes(b"x" * 50)
            return f
        job, item, tai = self._chay(luong=3300.1, file=9893.0, snap=snap)
        self.assertEqual(job["status"], "done")
        self.assertEqual((tai, item["duration"]), ([], 9893.67))

    def test_luong_cut_vi_chi_cho_nguoi_ung_ho_thi_bao_dung_ly_do_va_khong_thu_snapwc(self):
        snap = mock.Mock(return_value=None)
        job, item, tai = self._chay(luong=3300.1, snap=snap, ung_ho=True)
        self.assertEqual(job["status"], "error")
        self.assertTrue(job["error"].startswith(save.LOI_CHI_NGUOI_UNG_HO), job["error"])
        snap.assert_not_called()
        self.assertEqual((item, tai), (None, []))

    def test_file_du_thi_luu_binh_thuong(self):
        job, item, _ = self._chay(luong=9893.6, file=9893.6)
        self.assertEqual((job["status"], item["duration"]), ("done", 9893.67))

    def test_quy_trinh_khong_xu_ly_file_cut(self):
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        from backend.tu_dong_hoa.services import quy_trinh
        self._save_item("v", lib.video_key(self.URL), rel="Bilibili/K/v.mp4", platform="Bilibili", duration=9893.67)
        st, run = {}, {"cancel": False}
        with mock.patch.object(lib, "probe_duration", return_value=3300.1), mock.patch.object(quy_trinh, "_build_request") as dung:
            quy_trinh._process_item(lib.get_item("v"), WorkflowOptions(langs=["vi"]), "QT", st, run)
        dung.assert_not_called()
        self.assertEqual(st["status"], "error")
        self.assertIn("bị cụt", st["error"])
        flow = lib.public_item(lib.get_item("v"))["flow"]
        self.assertEqual((flow["status"], flow["attempts"]), ("error", 1))

    def test_video_chi_cho_nguoi_ung_ho_khong_tai_khong_luu(self):
        """Bilibili 充电专属: phân tích đã biết chỉ có đoạn xem thử (`chi_xem_thu`) thì không tải gì, lỗi nói rõ lý do."""
        platform, key = save._check_link(self.URL)
        job_id, _ = save._new_job(self.URL, platform, key)
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", _data(duration=9893.67, chi_xem_thu=True))), \
                mock.patch.object(save, "_download_stream") as tai:
            save._run_job(job_id, self.URL, platform, key)
        tai.assert_not_called()
        self.assertEqual(lib._jobs[job_id]["status"], "error")
        self.assertTrue(lib._jobs[job_id]["error"].startswith(save.LOI_CHI_NGUOI_UNG_HO))
        self.assertIsNone(lib.find_by_key(key))


class PhanConThieuTest(_LibraryCase):
    def _muc(self, item_id, url, **extra):
        self._save_item(item_id, lib.video_key(url), rel=f"Bilibili/K/{item_id}.mp4", platform="Bilibili", **extra)
        items = lib._load_index()
        items[-1]["url"] = url
        lib._save_index(items)
        return lib.get_item(item_id)

    def test_bo_qua_phan_da_co_va_phan_dang_luu(self):
        m = self._muc("a", f"https://www.bilibili.com/video/{BV}", title="Phim p01 1", nhieu_phan={"bvid": BV, "p": 1, "tong": 4})
        self._muc("b", f"https://www.bilibili.com/video/{BV}?p=3", title="Phim p03 3", archived={"reason": "Hoàn thành"})   # đã xử lý và dọn: vẫn là "đã có"
        save._new_job(f"https://www.bilibili.com/video/{BV}?p=4", "Bilibili", lib.video_key(f"https://www.bilibili.com/video/{BV}?p=4"))   # đang lưu
        self.assertEqual([p["url"] for p in save.phan_con_thieu(m)], [f"https://www.bilibili.com/video/{BV}?p=2"])
        self.assertEqual(save.phan_con_thieu(m)[0]["title"], "Phim (phần 2/4)")

    def test_phan_bi_loai_bo_hoac_khong_phai_bilibili_thi_khong_lay(self):
        m = self._muc("a", f"https://www.bilibili.com/video/{BV}", title="Phim p01 1", nhieu_phan={"bvid": BV, "p": 1, "tong": 3}, excluded={"at": "x"})
        self.assertEqual(save.phan_con_thieu(m), [])
        self.assertEqual(save.phan_con_thieu({"platform": "YouTube", "nhieu_phan": {"bvid": BV, "p": 1, "tong": 3}}), [])

    def test_muc_cu_chi_hoi_khi_tieu_de_co_duoi_pNN_va_ghi_lai_ket_qua(self):
        m = self._muc("a", f"https://www.bilibili.com/video/{BV}", title="全程笑到跺脚 p01 1")
        with mock.patch.object(bnp, "danh_sach_phan", return_value=BA_PHAN) as hoi:
            self.assertEqual(save.phan_con_thieu(m), [], "không được hỏi khi không cho phép")
            hoi.assert_not_called()
            self.assertEqual(len(save.phan_con_thieu(m, hoi_bilibili=True)), 2)
        self.assertEqual(lib.get_item("a")["nhieu_phan"], {"bvid": BV, "p": 1, "tong": 3})
        khac = self._muc("c", "https://www.bilibili.com/video/BV1xxxxxxxxx", title="Video thường")
        with mock.patch.object(bnp, "danh_sach_phan") as hoi:
            self.assertEqual(save.phan_con_thieu(khac, hoi_bilibili=True), [])
            hoi.assert_not_called()
        mot = self._muc("d", "https://www.bilibili.com/video/BV1yyyyyyyyy", title="Lạ p01 x")
        with mock.patch.object(bnp, "danh_sach_phan", return_value=BA_PHAN[:1]):
            self.assertEqual(save.phan_con_thieu(mot, hoi_bilibili=True), [])
        self.assertEqual(lib.get_item("d")["nhieu_phan"]["tong"], 1, "ghi lại 'không phải nhiều phần' để khỏi hỏi lần sau")
        self.assertIsNone(lib.public_item(lib.get_item("d"))["nhieu_phan"])


class QuetKenhTest(_LibraryCase):
    PROFILE = {"id": "pb", "name": "Kênh B", "platform": "Bilibili", "url": "https://space.bilibili.com/1"}

    def _run(self, videos, run_job, limit=10, toi_da_luu=0):
        c = {"id": "c1", "profile_id": "pb", "name": "", "platform": "Bilibili", "limit": limit, "offset": 0, "status": "listing",
             "total": 0, "done": 0, "saved": 0, "skipped": 0, "failed": 0, "current": None, "error": None, "errors": [],
             "cancel": False, "job_id": None, "created": 0, "toi_da_luu": toi_da_luu}
        crawl._crawls["c1"] = c
        with mock.patch.object(kenh, "list_profile_videos", return_value=videos), \
                mock.patch.object(crawl, "_run_job", side_effect=run_job), \
                mock.patch.object(crawl, "_remember_crawl_progress") as remember, \
                mock.patch.object(crawl.time, "sleep"):
            crawl._run_crawl("c1", dict(self.PROFILE))
        return c, remember

    def _luu_gia(self, so_phan: dict):
        """_run_job giả: ghi mục vào Kho; BV có trong `so_phan` thì là video nhiều phần (như _run_job thật: ghi nhieu_phan + phan_khac)."""
        da_luu = []

        def run_job(job_id, url, platform, key, profile_id=None, **_):
            da_luu.append(url)
            bv, p = bnp.bv_va_phan(url)
            extra = {"nhieu_phan": {"bvid": bv, "p": p or 1, "tong": so_phan[bv]}} if bv in so_phan else {}
            item = {"id": f"m{len(da_luu)}", "key": key, "url": url, "title": f"{bv} p{(p or 1):02d} x", "platform": "Bilibili",
                    "rel": f"Bilibili/K/m{len(da_luu)}.mp4", "ext": "mp4", "added_at": f"2026-11-27T00:00:{len(da_luu):02d}", "profile_id": profile_id, **extra}
            items = lib._load_index()
            items.append(item)
            lib._save_index(items)
            lib._jobs[job_id].update(status="done", error=None, phan_khac=save.phan_con_thieu(item) if extra else None)
        return run_job, da_luu

    def test_cac_phan_luu_ngay_sau_phan_1_khong_tinh_vao_moc_da_quet(self):
        A, B = "BV1aaaaaaaaa", "BV1bbbbbbbbb"
        run_job, da_luu = self._luu_gia({A: 3})
        c, remember = self._run([{"url": f"https://www.bilibili.com/video/{A}", "title": "A"}, {"url": f"https://www.bilibili.com/video/{B}", "title": "B"}], run_job)
        self.assertEqual(da_luu, [f"https://www.bilibili.com/video/{A}", f"https://www.bilibili.com/video/{A}?p=2", f"https://www.bilibili.com/video/{A}?p=3",
                                  f"https://www.bilibili.com/video/{B}"])
        self.assertEqual((c["status"], c["saved"], c["done"]), ("done", 4, 2))
        remember.assert_called_once_with("pb", 0, 2, exhausted=True)                     # mốc chỉ tính 2 video của danh sách kênh

    def test_gioi_han_ton_kho_tinh_ca_cac_phan(self):
        A = "BV1aaaaaaaaa"
        run_job, da_luu = self._luu_gia({A: 5})
        c, _ = self._run([{"url": f"https://www.bilibili.com/video/{A}", "title": "A"}, {"url": "https://www.bilibili.com/video/BV1bbbbbbbbb", "title": "B"}],
                         run_job, toi_da_luu=3)
        self.assertEqual(len(da_luu), 3, "phần 1 + 2 phần, dừng ở giới hạn tồn Kho")

    def test_khong_co_gioi_han_ton_kho_thi_moi_luot_them_toi_da_limit_phan(self):
        A = "BV1aaaaaaaaa"
        run_job, da_luu = self._luu_gia({A: 8})
        c, _ = self._run([{"url": f"https://www.bilibili.com/video/{A}", "title": "A"}], run_job, limit=2)
        self.assertEqual(len(da_luu), 3, "phần 1 (của danh sách) + tối đa 2 phần thêm")

    def test_luot_sau_bu_phan_con_thieu_cua_video_da_co_ke_ca_khi_khong_con_trong_danh_sach(self):
        A = "BV1aaaaaaaaa"
        self._save_item("goc", lib.video_key(f"https://www.bilibili.com/video/{A}"), rel="Bilibili/K/goc.mp4", platform="Bilibili",
                        profile_id="pb", nhieu_phan={"bvid": A, "p": 1, "tong": 3})
        items = lib._load_index()
        items[-1]["url"] = f"https://www.bilibili.com/video/{A}"
        lib._save_index(items)
        run_job, da_luu = self._luu_gia({A: 3})
        c, remember = self._run([{"url": "https://www.bilibili.com/video/BV1ccccccccc", "title": "C"}], run_job)
        self.assertEqual(da_luu, [f"https://www.bilibili.com/video/{A}?p=2", f"https://www.bilibili.com/video/{A}?p=3", "https://www.bilibili.com/video/BV1ccccccccc"])
        self.assertEqual(c["done"], 1)
        remember.assert_called_once_with("pb", 0, 1, exhausted=True)

    def test_video_chi_cho_nguoi_ung_ho_la_bo_qua_khong_phai_loi(self):
        """Kênh có nhiều video 充电专属 liền nhau: trước đây (sau khi thêm kiểm file cụt) 5 video "lỗi" liên tiếp là lượt quét dừng hẳn."""
        def run_job(job_id, url, platform, key, profile_id=None, **_):
            lib._jobs[job_id].update(status="error", error=f"{save.LOI_CHI_NGUOI_UNG_HO}: chỉ có đoạn xem thử")
        videos = [{"url": f"https://www.bilibili.com/video/BV1{c * 9}", "title": c} for c in "abcdefg"]
        c, _ = self._run(videos, run_job)
        self.assertEqual((c["status"], c["skipped"], c["failed"], c["done"]), ("done", 7, 0, 7))

    def test_kenh_khong_phai_bilibili_khong_xet_phan(self):
        with mock.patch.object(crawl, "phan_con_thieu") as xet:
            self.assertEqual(crawl._phan_thieu_cua_kenh({"id": "y", "platform": "YouTube"}), [])
            xet.assert_not_called()

    def test_phan_trung_noi_dung_la_bo_qua_va_van_luu_phan_moi(self):
        A = "BV1aaaaaaaaa"
        da_luu = []

        def run_job(job_id, url, platform, key, profile_id=None, **_):
            da_luu.append(url)
            if bnp.bv_va_phan(url)[1] is None:                 # phần 1 trùng nội dung; chỉ phần 3 là mới
                lib._jobs[job_id].update(status="error", error=f"{save.LOI_TRUNG_NOI_DUNG}: phần \"1-4季\" ...",
                                         phan_khac=[{"url": f"https://www.bilibili.com/video/{A}?p=3", "title": "x"}])
            else:
                lib._jobs[job_id].update(status="done", error=None)
        c, _ = self._run([{"url": f"https://www.bilibili.com/video/{A}", "title": "A"}], run_job)
        self.assertEqual(da_luu, [f"https://www.bilibili.com/video/{A}", f"https://www.bilibili.com/video/{A}?p=3"])
        self.assertEqual((c["status"], c["skipped"], c["failed"], c["saved"], c["done"]), ("done", 1, 0, 1, 1))

    def test_ho_so_trung_noi_dung_da_co_thi_khong_tai_lai_nhung_van_bu_phan_moi(self):
        A = "BV1aaaaaaaaa"
        url = f"https://www.bilibili.com/video/{A}"
        self._save_item("h", lib.video_key(url), rel="Bilibili/K/h.mp4", url=url, platform="Bilibili", nhieu_phan={"bvid": A, "p": 1, "tong": 2},
                        excluded={"at": "x"}, archived={"reason": "Trùng nội dung"}, trung_noi_dung={"id": "goc"})
        run_job, da_luu = self._luu_gia({A: 2})
        c, _ = self._run([{"url": url, "title": "A"}], run_job)
        self.assertEqual(da_luu, [f"{url}?p=2"])
        self.assertEqual(c["log"][0]["error"], "Trùng nội dung với phần đã có trong Kho, không lưu")


class PhanTrungNoiDungTest(_LibraryCase):
    """Video tổng hợp ĐĂNG LẠI có thêm phần mới (11/12/2026, người dùng: kênh đăng 【1-10季】 rồi 【1-11季】, hai BV chung các phần "1-4季"...;
    "tôi muốn chỉ lấy phần 11 thôi")."""
    CU, MOI, KENH = "BV1a6k6zxE8e", "BV1iPkxz9Esn", "帧燃忆漫馆"
    PHAN_CU = [("1-4季", 24557.0), ("5-7季", 23745.0), ("8-9季", 19102.0), ("10季", 14775.0)]
    DS_MOI = [{"p": i + 1, "ten": t, "giay": g} for i, (t, g) in enumerate(PHAN_CU + [("11季", 9001.0)])]

    def setUp(self):
        super().setUp()
        for p, (ten, giay) in enumerate(self.PHAN_CU, 1):           # video cũ đã có trong Kho (đã xử lý xong, đã dọn: chỉ còn hồ sơ)
            url = bnp.link_phan(self.CU, p)
            extra = {"nhieu_phan": {"bvid": self.CU, "p": p, "tong": 4}} if p < 4 else {}   # phần 4: mục cũ chưa có `nhieu_phan`
            self._save_item(f"cu{p}", lib.video_key(url), rel=f"Bilibili/K/cu{p}.mp4", url=url, platform="Bilibili", channel=self.KENH,
                            title=f"【1-10季】Phim p{p:02d} {ten}", duration=giay, archived={"reason": "Hoàn thành"}, **extra)

    def _link(self, p=None, bv=None):
        return f"https://www.bilibili.com/video/{bv or self.MOI}" + (f"?p={p}" if p else "")

    def _chay(self, url, ten_phan, channel=None, ds=None, job_extra=None):
        platform, key = save._check_link(url)
        job_id, _ = save._new_job(url, platform, key, extra=job_extra)
        p = bnp.bv_va_phan(url)[1] or 1
        data = _data(title=f"【1-11季】Phim p{p:02d} {ten_phan}", duration=100000, phan_bilibili=p, channel=channel or self.KENH)
        with mock.patch.object(save, "phan_tich_hoac_bao_loi", return_value=("Bilibili", data)), \
                mock.patch.object(save, "_download_stream", side_effect=_fake_download) as tai, \
                mock.patch.object(save, "_fetch_thumb", return_value=False), \
                mock.patch.object(lib, "probe_duration", return_value=None), \
                mock.patch.object(bnp, "danh_sach_phan", return_value=ds or self.DS_MOI):
            save._run_job(job_id, url, platform, key)
        return lib._jobs[job_id], tai

    def _ho_so(self, p):
        return lib.find_by_key(lib.video_key(bnp.link_phan(self.MOI, p)))

    def test_phan_trung_khong_tai_ghi_ho_so_cho_moi_phan_trung_va_xep_phan_moi(self):
        job, tai = self._chay(self._link(), "1-4季")
        tai.assert_not_called()
        self.assertEqual(job["status"], "error")
        self.assertTrue(job["error"].startswith(save.LOI_TRUNG_NOI_DUNG))
        self.assertIn(self._link(1), job["error"], "chỉ cách lấy lại phần này")
        self.assertEqual([p["url"] for p in job["phan_khac"]], [self._link(5)])
        for p in range(1, 5):
            h = self._ho_so(p)
            self.assertTrue(h and h.get("excluded") and h.get("archived"), p)
            self.assertEqual(h["trung_noi_dung"], {"id": f"cu{p}", "bvid": self.CU, "p": p})
        self.assertIsNone(self._ho_so(5), "phần 11季 là phần mới: phải được lưu, không giữ chỗ")
        pub = lib.public_item(self._ho_so(1))
        self.assertTrue(pub["excluded"] and pub["missing"])
        self.assertEqual(pub["trung_voi"], "cu1")
        self.assertIn("1-4季", pub["excluded_ly_do"])
        # lần quét sau gặp hồ sơ giữ chỗ: vẫn bù phần mới còn thiếu (khác video người dùng tự loại bỏ)
        self.assertEqual([p["url"] for p in save.phan_con_thieu(self._ho_so(1))], [self._link(5)])

    def test_phan_moi_luu_binh_thuong_va_cac_phan_trung_khong_bi_xep_tai(self):
        job, tai = self._chay(self._link(5), "11季")
        self.assertEqual(job["status"], "done")
        item = lib.find_by_key(lib.video_key(self._link(5)))
        self.assertEqual(item["nhieu_phan"], {"bvid": self.MOI, "p": 5, "tong": 5, "ten_phan": "11季"})
        self.assertEqual(job["phan_khac"], [])
        self.assertTrue(all(self._ho_so(p).get("trung_noi_dung") for p in range(1, 5)))

    def test_khac_kenh_thi_van_lay_du_moi_phan(self):
        job, _ = self._chay(self._link(), "1-4季", channel="Kênh khác")
        self.assertEqual(job["status"], "done")
        self.assertEqual(len(job["phan_khac"]), 4)

    def test_lech_thoi_luong_thi_van_tai_phan_do(self):
        ds = [dict(x) for x in self.DS_MOI]
        ds[0]["giay"] += 10                                            # phần 1 đã bị cắt / dựng lại: không coi là trùng
        job, _ = self._chay(self._link(), "1-4季", ds=ds)
        self.assertEqual(job["status"], "done")
        self.assertEqual([p["url"] for p in job["phan_khac"]], [self._link(5)], "phần 2-4 vẫn trùng nên không xếp tải")

    def test_dan_link_p_n_chi_lay_dung_phan_do_ke_ca_khi_trung(self):
        with mock.patch.object(save.threading, "Thread"):
            kq = save.start_save(self._link(1))
            thuong = save.start_save(self._link(bv="BV1zzzzzzzzz"))
        self.assertTrue(lib._jobs[kq["job_id"]].get("chi_phan"))
        self.assertFalse(lib._jobs[thuong["job_id"]].get("chi_phan"), "link không có ?p= vẫn lấy đủ mọi phần")
        lib._jobs.clear()
        job, tai = self._chay(self._link(1), "1-4季", job_extra={"chi_phan": True})
        self.assertEqual(job["status"], "done")
        tai.assert_called()
        item = lib.find_by_key(lib.video_key(self._link(1)))
        self.assertTrue(item["nhieu_phan"]["chi_phan"])
        self.assertEqual(job["phan_khac"], [])
        self.assertEqual(save.phan_con_thieu(item, hoi_bilibili=True), [], "quét kênh sau này không tự bù các phần khác từ mục này")
        self.assertIsNone(self._ho_so(2))

    def test_dan_link_p_n_lay_lai_phan_da_bo_vi_trung(self):
        self._chay(self._link(), "1-4季")
        lib._jobs.clear()
        with mock.patch.object(save.threading, "Thread"):
            tu_dong = save.start_batch([self._link(2)], tu_dong=True)
            cu = save.start_batch([self._link(3, self.CU)])
            kq = save.start_batch([self._link(2)])
        self.assertEqual((tu_dong[0]["status"], tu_dong[0]["trung_noi_dung"]), ("exists", True), "máy tự xếp thì không xoá hồ sơ")
        self.assertEqual(cu[0]["status"], "exists", "mục thật (không phải hồ sơ trùng) giữ nguyên")
        self.assertEqual(kq[0]["status"], "started")
        self.assertTrue(lib._jobs[kq[0]["job_id"]]["chi_phan"])
        self.assertIsNone(self._ho_so(2), "hồ sơ giữ chỗ đã xoá để lưu được")
        self.assertIsNotNone(self._ho_so(3))


if __name__ == "__main__":
    unittest.main()


class TacVuGanDayTest(_LibraryCase):
    """GET /api/library/jobs: tác vụ lưu vào Kho gần đây (đang chạy, xong, lỗi), mới nhất trước, để giao diện hiện lý do không vào Kho."""

    def test_liet_ke_moi_trang_thai_moi_nhat_truoc(self):
        a, _ = save._new_job("https://youtu.be/a", "YouTube", "youtube:a", "Video A")
        b, _ = save._new_job("https://youtu.be/b", "YouTube", "youtube:b")
        lib._jobs[a].update(status="error", error="File tải về bị cụt", created=100.0, log=[{"at": 150.0, "text": "x"}])
        lib._jobs[b].update(status="done", item={"id": "m1", "title": "B"}, title="B", created=200.0)
        ds = lib.recent_jobs()
        self.assertEqual([j["id"] for j in ds], [b, a])
        self.assertEqual((ds[0]["item"], ds[0]["dang_chay"], ds[0]["title"]), ("m1", False, "B"))
        self.assertEqual((ds[1]["error"], ds[1]["title"], ds[1]["luc"]), ("File tải về bị cụt", "Video A", 150.0))
        lib._jobs[b]["status"] = "downloading"
        self.assertTrue(lib.recent_jobs(1)[0]["dang_chay"])
        self.assertEqual(len(lib.recent_jobs(1)), 1)
