"""Gộp công đoạn thành ít step hơn ở trang Kết quả video (`san_sang.gop_hien_thi`, 13/11/2026): chỉ là lớp trình bày, công đoạn gốc giữ nguyên trong `thanh_vien`."""
import unittest

from backend.services.dung_video import quy_trinh_chuan as chuan
from backend.services.tang import san_sang


def b(key, state="done", label=None, **kw):
    return {"key": key, "label": label or key, "state": state, **kw}


class GopHienThiTest(unittest.TestCase):
    def test_video_long_tieng_6_buoc_con_3_step(self):
        ap = [b("download", label="Tải về Kho"), b("transcript", label="Lời gốc (phụ đề / chữ trên hình / nhận dạng giọng)"), b("translate", label="Dịch"),
              b("voice", label="Lồng tiếng và trộn âm"), b("render", label="Dựng video"), b("qc", label="Kiểm tra thành phẩm")]
        out = san_sang.gop_hien_thi(ap)
        self.assertEqual([g["label"] for g in out], ["Tải về và lấy lời gốc", "Dịch và lồng tiếng", "Dựng video và kiểm tra"])
        self.assertEqual([[m["key"] for m in g["thanh_vien"]] for g in out], [["download", "transcript"], ["translate", "voice"], ["render", "qc"]])
        self.assertEqual([g["key"] for g in out], ["download", "translate", "render"])

    def test_nhom_chi_co_mot_cong_doan_giu_nhan_goc(self):
        out = san_sang.gop_hien_thi([b("download", label="Tải về Kho"), b("meta", label="Viết lại tên và mô tả"), b("product", label="Lưu thành phẩm vào Kho")])
        self.assertEqual([g["label"] for g in out], ["Tải về Kho", "Viết lại tên và mô tả", "Lưu thành phẩm vào Kho"])

    def test_nhan_khi_co_chinh_sua_va_anh_bia(self):
        ap = [b("render"), b("edit"), b("qc"), b("product"), b("newcover")]
        self.assertEqual([g["label"] for g in san_sang.gop_hien_thi(ap)], ["Dựng, chỉnh sửa và kiểm tra", "Lưu thành phẩm và ảnh bìa"])

    def test_trang_thai_nhom_la_cai_xau_nhat(self):
        for trang_thai, mong in ((["done", "done"], "done"), (["done", "pending"], "pending"), (["done", "stale"], "stale"), (["stale", "failed"], "failed"),
                                 (["done", "running"], "running"), (["failed", "running"], "running")):
            out = san_sang.gop_hien_thi([b("translate", trang_thai[0]), b("voice", trang_thai[1])])
            self.assertEqual(out[0]["state"], mong, trang_thai)

    def test_cong_thoi_gian_noi_buoc_con_va_lay_tien_do_cua_thanh_vien_dang_chay(self):
        ap = [b("translate", "done", seconds=10.0, work=8.0, steps=[{"key": "a"}]),
              b("voice", "running", seconds=30.5, work=20.0, overlap=5.0, steps=[{"key": "b"}, {"key": "c"}], tien_do="đang đọc", phan_tram=40)]
        g = san_sang.gop_hien_thi(ap)[0]
        self.assertEqual((g["seconds"], g["work"], g["overlap"]), (40.5, 28.0, 5.0))
        self.assertEqual([s["key"] for s in g["steps"]], ["a", "b", "c"])
        self.assertEqual((g["tien_do"], g["phan_tram"]), ("đang đọc", 40))

    def test_khong_so_lieu_thoi_gian_thi_none_va_ly_do_cu_cua_thanh_vien_stale(self):
        g = san_sang.gop_hien_thi([b("translate", "done"), b("voice", "stale", stale_why="buoc_truoc", stale_by="Dịch")])[0]
        self.assertIsNone(g["seconds"])
        self.assertIsNone(g["work"])
        self.assertEqual((g["stale_why"], g["stale_by"]), ("buoc_truoc", "Dịch"))

    def test_loi_dau_tien_va_gio_moi_nhat(self):
        g = san_sang.gop_hien_thi([b("render", "failed", error="hỏng", at="2026-11-13T10:00:00"), b("qc", "pending", at="2026-11-13T11:00:00")])[0]
        self.assertEqual((g["error"], g["at"]), ("hỏng", "2026-11-13T11:00:00"))

    def test_cong_doan_ngoai_nhom_dung_rieng_va_thu_tu_chay_giu_nguyen(self):
        out = san_sang.gop_hien_thi([b("download"), b("lạ"), b("transcript")])
        self.assertEqual([g["key"] for g in out], ["download", "lạ"])
        self.assertEqual([m["key"] for m in out[0]["thanh_vien"]], ["download", "transcript"])

    def test_danh_gia_nguon_co_so_dem_theo_nhom_va_giu_so_dem_cu(self):
        item = {"id": "a1", "size": 1, "flow": {"status": "done", "by": "Q"}}
        opts = {"mode": "dub", "langs": ["vi"], "render": True, "save_product": False}
        from unittest import mock
        with mock.patch.object(san_sang, "_tuy_chon", return_value=(opts, "Q")):
            dg = san_sang.danh_gia_nguon(item)
        self.assertEqual(dg["tong"], len([x for x in dg["buoc"] if x["state"] != chuan.OFF and x["key"] != "publish"]))
        self.assertLess(dg["nhom_tong"], dg["tong"])
        self.assertEqual(dg["nhom_tong"], len(dg["nhom"]))
        self.assertEqual(dg["nhom_xong"], sum(1 for g in dg["nhom"] if g["state"] == chuan.DONE))


if __name__ == "__main__":
    unittest.main()
