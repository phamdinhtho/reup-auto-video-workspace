"""Gộp công đoạn thành 6 step ở trang Kết quả video (`san_sang.gop_hien_thi`, 13/11/2026): chỉ là lớp trình bày, công đoạn gốc giữ nguyên trong `thanh_vien`."""
import unittest
from unittest import mock

from backend.dung_video.services import quy_trinh_chuan as chuan
from backend.tang.services import san_sang


def b(key, state="done", label=None, **kw):
    return {"key": key, "label": label or key, "state": state, **kw}


class GopHienThiTest(unittest.TestCase):
    def test_video_long_tieng_6_cong_doan_thanh_6_step_voi_ten_theo_yeu_cau(self):
        ap = [b("download"), b("transcript"), b("translate"), b("voice"), b("render"), b("qc")]
        out = san_sang.gop_hien_thi(ap)
        self.assertEqual([g["label"] for g in out], ["Nhận video gốc", "Trích xuất lời thoại và mốc thời gian", "Dịch nội dung và biên tập phụ đề",
                                                       "voice", "render", "qc"])

    def test_day_du_6_yeu_to_khi_co_chinh_sua(self):
        ap = [b("download", label="Tải về Kho"), b("transcript"), b("gender"), b("translate"), b("voice", label="Lồng tiếng và trộn âm"), b("render"), b("edit"),
              b("qc", label="Kiểm tra thành phẩm"), b("product"), b("newcover")]
        out = san_sang.gop_hien_thi(ap)
        self.assertEqual([g["label"] for g in out], ["Nhận video gốc", "Trích xuất lời thoại và mốc thời gian (kèm nhận dạng giọng)", "Dịch nội dung và biên tập phụ đề",
                                                       "Lồng tiếng và trộn âm", "Chỉnh sửa tự động và dựng video", "Kiểm tra thành phẩm", "product", "newcover"])
        # Ảnh bìa mới là bước ĐỘC LẬP (16/11/2026): thẻ riêng ở đoạn "Các bước độc lập", không gộp với Lưu thành phẩm
        self.assertEqual([[m["key"] for m in g["thanh_vien"]] for g in out], [["download"], ["transcript", "gender"], ["translate"], ["voice"], ["render", "edit"], ["qc"], ["product"], ["newcover"]])
        self.assertEqual([g["doan"] for g in out], ["noi_tiep"] * 7 + ["doc_lap"])

    def test_khong_chinh_sua_thi_giu_nhan_dung_video(self):
        out = san_sang.gop_hien_thi([b("render", label="Dựng video"), b("qc")])
        self.assertEqual(out[0]["label"], "Dựng video")

    def test_che_do_giu_video_goc_chi_viet_lai_ten_va_mo_ta(self):
        out = san_sang.gop_hien_thi([b("download"), b("meta", label="Viết lại tên và mô tả"), b("product", label="Lưu thành phẩm vào Kho")])
        self.assertEqual([g["label"] for g in out], ["Nhận video gốc", "Viết lại tên và mô tả", "Lưu thành phẩm vào Kho"])

    def test_trang_thai_nhom_la_cai_xau_nhat(self):
        for trang_thai, mong in ((["done", "done"], "done"), (["done", "pending"], "pending"), (["done", "stale"], "stale"), (["stale", "failed"], "failed"),
                                 (["done", "running"], "running"), (["failed", "running"], "running")):
            out = san_sang.gop_hien_thi([b("render", trang_thai[0]), b("edit", trang_thai[1])])
            self.assertEqual(out[0]["state"], mong, trang_thai)

    def test_cong_thoi_gian_noi_buoc_con_va_lay_tien_do_cua_thanh_vien_dang_chay(self):
        ap = [b("render", "done", seconds=10.0, work=8.0, steps=[{"key": "a"}]),
              b("edit", "running", seconds=30.5, work=20.0, overlap=5.0, steps=[{"key": "b"}, {"key": "c"}], tien_do="đang che", phan_tram=40)]
        g = san_sang.gop_hien_thi(ap)[0]
        self.assertEqual((g["seconds"], g["work"], g["overlap"]), (40.5, 28.0, 5.0))
        self.assertEqual([s["key"] for s in g["steps"]], ["a", "b", "c"])
        self.assertEqual((g["tien_do"], g["phan_tram"]), ("đang che", 40))

    def test_khong_so_lieu_thoi_gian_thi_none_va_ly_do_cu_cua_thanh_vien_stale(self):
        g = san_sang.gop_hien_thi([b("render", "done"), b("edit", "stale", stale_why="buoc_truoc", stale_by="Dựng")])[0]
        self.assertIsNone(g["seconds"])
        self.assertIsNone(g["work"])
        self.assertEqual((g["stale_why"], g["stale_by"]), ("buoc_truoc", "Dựng"))

    def test_loi_dau_tien_va_gio_moi_nhat(self):
        g = san_sang.gop_hien_thi([b("render", "failed", error="hỏng", at="2026-11-13T10:00:00"), b("edit", "pending", at="2026-11-13T11:00:00")])[0]
        self.assertEqual((g["error"], g["at"]), ("hỏng", "2026-11-13T11:00:00"))

    def test_cong_doan_ngoai_nhom_dung_rieng(self):
        out = san_sang.gop_hien_thi([b("download"), b("lạ")])
        self.assertEqual([g["key"] for g in out], ["download", "lạ"])

    def test_step_nhan_video_co_dong_thong_tin(self):
        nguon = {"id": "a1", "platform": "Bilibili", "duration": 3725, "width": 1080, "height": 1920, "size": 50 * 1024 * 1024, "audio_rel": "x.m4a"}
        with mock.patch.object(san_sang.kho, "get_cues", return_value=("zh", [[0, 1, "a"]])):
            g = san_sang.gop_hien_thi([b("download")], nguon)[0]
        tt = g["steps"][0]
        self.assertEqual((tt["key"], tt["status"]), ("thong-tin", "done"))
        for mong in ("Bilibili", "1:02:05", "1080×1920", "50 MB", "ngôn ngữ nói: zh", "tiếng lưu riêng"):
            self.assertIn(mong, tt["detail"])

    def test_tieng_luu_rieng_ghi_ten_dung_luong_va_dinh_dang(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            tep = Path(tmp) / "Bilibili" / "K" / "video_1.m4a"
            tep.parent.mkdir(parents=True)
            tep.write_bytes(b"\0" * int(3.25 * 1024 * 1024))
            nguon = {"id": "a1", "platform": "Bilibili", "audio_rel": "Bilibili/K/video_1.m4a", "audio_ext": "m4a"}
            with mock.patch.object(san_sang.kho, "get_cues", return_value=None), mock.patch.object(san_sang.kho, "_audio_path", return_value=tep):
                tt = san_sang._thong_tin_video(nguon)
        self.assertIn("tiếng lưu riêng: video_1.m4a · 3.2 MB · M4A", tt)
        self.assertNotIn("Bilibili/K", tt, "chỉ tên file, không lộ đường dẫn trong Kho")

    def test_tieng_luu_rieng_lon_lam_tron_va_file_mat_van_khong_loi(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            tep = Path(tmp) / "a.mp3"
            tep.write_bytes(b"\0" * (27 * 1024 * 1024))
            with mock.patch.object(san_sang.kho, "_audio_path", return_value=tep):
                self.assertEqual(san_sang._thong_tin_tieng_rieng({"audio_rel": "x/a.mp3", "audio_ext": ".mp3"}), "tiếng lưu riêng: a.mp3 · 27 MB · MP3")
        with mock.patch.object(san_sang.kho, "_audio_path", return_value=Path(tmp) / "khong-co.m4a"):
            tt = san_sang._thong_tin_tieng_rieng({"audio_rel": "x/khong-co.m4a"})
        self.assertEqual(tt, "tiếng lưu riêng: khong-co.m4a · file không còn trong Kho · M4A", "định dạng lấy từ đuôi file khi mục không ghi audio_ext")

    def test_thong_tin_thieu_du_lieu_van_khong_loi(self):
        with mock.patch.object(san_sang.kho, "get_cues", return_value=None):
            self.assertIn("ngôn ngữ nói:", san_sang._thong_tin_video({"id": "a1"}))

    def test_danh_gia_nguon_co_so_dem_theo_nhom_va_giu_so_dem_cu(self):
        item = {"id": "a1", "size": 1, "flow": {"status": "done", "by": "Q"}}
        opts = {"mode": "dub", "langs": ["vi"], "render": True, "save_product": False}
        with mock.patch.object(san_sang, "_tuy_chon", return_value=(opts, "Q")):
            dg = san_sang.danh_gia_nguon(item)
        self.assertEqual(dg["tong"], len([x for x in dg["buoc"] if x["state"] != chuan.OFF and x["key"] != "publish"]))
        self.assertLessEqual(dg["nhom_tong"], dg["tong"])
        self.assertEqual(dg["nhom_tong"], len(dg["nhom"]))
        self.assertEqual(dg["nhom_xong"], sum(1 for g in dg["nhom"] if g["state"] == chuan.DONE))


if __name__ == "__main__":
    unittest.main()
