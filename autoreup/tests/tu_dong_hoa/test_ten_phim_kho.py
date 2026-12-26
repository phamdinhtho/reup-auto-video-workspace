"""Tên phim đặt ngay ở Kho (tu_dong_hoa/services/ten_phim.py, 13/12/2026): gom phần thành phim, đặt tên sau khi lưu, nút hàng loạt, phim đã đăng chỉ đề xuất, quy trình dùng lại đúng tên.
Kho và cơ sở dữ liệu ở thư mục tạm; AI giả."""

import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.ai.services import dich
from backend.database import csdl_chinh
from backend.kho_video.services import chuoi_phan, trang_kho
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import quy_trinh, ten_phim

A, B = "Tà Thần Giáng Thế | Cậu bé mang ác tiên trong người", "Chủ Trọ Tận Thế | Ai cũng đánh zombie, anh cho thuê"


def muc(ma, title, p=None, tong=3, bvid="BV1aa", **them):
    ra = {"id": ma, "key": f"bilibili:{ma}", "url": f"https://www.bilibili.com/video/{bvid}?p={p or 1}", "platform": "Bilibili", "channel": "Kênh Phim", "title": title, "description": "",
          "rel": f"Bilibili/{ma}.mp4", "ext": "mp4", "added_at": "2026-12-01T00:00:00", "workflow_id": "w1", **them}
    if p:
        ra["nhieu_phan"] = {"bvid": bvid, "p": p, "tong": tong}
    return ra


class _Nen(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        goc = Path(tam.name)
        self.quy_trinh = [{"id": "w1", "name": "Phim", "sources": [], "options": {"ten_phim": True}}, {"id": "w2", "name": "Khác", "sources": ["Bilibili"], "options": {}}]
        self.ai = mock.Mock(side_effect=[A, B, "Phim Ba | Tình tiết ba"])
        for p in (mock.patch.object(lib, "LIBRARY_DIR", goc), mock.patch.object(lib, "INDEX_FILE", goc / "index.json"), mock.patch.object(lib, "_index_cache", None),
                  mock.patch.object(csdl_chinh, "DB_FILE", goc / "a.db"), mock.patch.object(csdl_chinh, "THU_MUC_DU_LIEU", goc), mock.patch.object(csdl_chinh, "_da_khoi_tao", set()),
                  mock.patch.object(quy_trinh, "_load", lambda: self.quy_trinh), mock.patch.object(dich, "dat_ten_phim", self.ai), mock.patch.object(ten_phim, "_ai_san_sang", lambda: True),
                  mock.patch.object(ten_phim, "_hang", []), mock.patch.object(ten_phim, "_luot", None), mock.patch.object(ten_phim, "_luong", None)):
            p.start()
            self.addCleanup(p.stop)

    def kho(self, *items):
        lib._save_index(list(items))

    def cho(self):
        for _ in range(500):
            if not ten_phim.dang_lam():
                return
            time.sleep(0.01)
        self.fail("luồng đặt tên không dừng")

    def moi(self, ma):
        ten_phim._co_muc_moi(ma)
        self.cho()

    def nut(self, khoa=None):
        ten_phim.bat_dau(khoa)
        self.cho()
        return ten_phim.trang_thai()

    def ten(self, *ids):
        return [chuoi_phan.ten_cua_cac_muc(list(ids)).get(i) or lib.get_item(i).get("ten_phim") for i in ids]


class SauKhiLuuTest(_Nen):
    def test_cac_phan_chung_mot_ten_hoi_ai_mot_lan_va_vao_danh_sach_phat(self):
        self.kho(muc("p1", "【1-3季】恶仙 p01 第1季", 1))
        self.moi("p1")
        lib._save_index([*lib._load_index(), muc("p2", "【1-3季】恶仙 p02 第2季", 2)])
        self.moi("p2")
        self.assertEqual(self.ai.call_count, 1)
        self.assertEqual(self.ai.call_args.args[0], "【1-3季】恶仙")            # AI nhận tên của cả phim, không kèm đuôi phần
        self.assertEqual(self.ten("p1", "p2"), [f"{A} (Phần 1/3)", f"{A} (Phần 2/3)"])
        self.assertEqual(chuoi_phan.ten_danh_sach_phat(lib.get_item("p2"))["ten"], A)
        series = chuoi_phan.danh_sach_phat()[0]["series"]
        self.assertEqual([(s["ten"], [p["nhan"] for p in s["phan"]]) for s in series], [(A, ["Phần 1", "Phần 2"])])

    def test_quy_trinh_khong_bat_cong_tac_thi_khong_lam(self):
        self.kho(muc("k1", "恶仙", workflow_id="w2"))
        self.moi("k1")
        self.ai.assert_not_called()
        self.assertEqual(ten_phim.trang_thai()["chua_co"], [])

    def test_video_le_giu_ten_o_muc_kho_khong_tao_series(self):
        self.kho(muc("d1", "恶仙"))
        self.moi("d1")
        self.assertEqual(lib.get_item("d1")["ten_phim"], A)
        self.assertEqual(chuoi_phan.danh_sach_phat(), [])                    # một video thì YouTube không cần danh sách phát
        self.assertEqual(trang_kho.trang("source")["items"][0]["ten_phim"], A)

    def test_chia_ra_sau_thi_cac_manh_lay_ten_da_dat(self):
        self.kho(muc("d1", "恶仙"))
        self.moi("d1")
        goc = {**lib.get_item("d1"), "split_into": ["m1", "m2"], "archived": True}
        manh = [muc(f"m{k}", f"恶仙 ({k}/2)", part_of={"source_id": "d1", "so_phan": k, "tong": 2}) for k in (1, 2)]
        self.kho(goc, *manh)
        self.moi("m1")
        self.assertEqual(self.ai.call_count, 1)
        self.assertEqual(self.ten("m1", "m2"), [f"{A} (Phần 1/2)", f"{A} (Phần 2/2)"])

    def test_manh_cua_phan_bilibili_thay_cho_phan_goc_trong_danh_sach_phat(self):
        self.kho(muc("p1", "恶仙 p01 第1季", 1, 2))
        self.moi("p1")
        self.kho({**lib.get_item("p1"), "split_into": ["m1"], "archived": True}, muc("m1", "恶仙 p01 第1季 (1/2)", part_of={"source_id": "p1", "so_phan": 1, "tong": 2}))
        self.moi("m1")
        self.assertEqual(self.ten("m1"), [f"{A} (Phần 1 - 1/2)"])
        self.assertEqual([p["muc_id"] for p in chuoi_phan.danh_sach_phat()[0]["series"][0]["phan"]], ["m1"])

    def test_ban_dang_lai_cung_phim_dung_chung_ten(self):
        self.kho(muc("p1", "【1-7季】末日全球随机分配庇护所，抽到最差破楼塔 p01 第1季", 1), muc("q8", "【1-8季】末日全球随机分配庇护所，抽到最差破楼塔 p08 第8季", 8, 8, "BV2bb"))
        self.moi("p1")
        self.moi("q8")
        self.assertEqual(self.ai.call_count, 1)
        self.assertEqual(self.ten("q8"), [f"{A} (Phần 8/8)"])

    def test_ai_khong_ro_hoac_loi_thi_de_trong(self):
        self.ai.side_effect = ["", RuntimeError("hết lượt")]
        self.kho(muc("d1", "在座的各位都有责任"))
        for _ in range(2):
            self.moi("d1")
            self.assertEqual(self.ten("d1"), [None])

    def test_dang_xu_ly_thi_de_quy_trinh_tu_dat(self):
        self.kho(muc("p1", "恶仙 p01", 1, flow={"status": "running"}), muc("p2", "恶仙 p02", 2))
        self.moi("p2")
        self.ai.assert_not_called()

    def test_kho_bao_khi_luu_xong_va_loi_khong_anh_huong_viec_luu(self):
        nhan = []
        nghe = nhan.append
        with mock.patch.object(lib, "_nghe_muc_moi", []):
            lib.dang_ky_muc_moi(lambda ma: 1 / 0)
            lib.dang_ky_muc_moi(nghe)
            lib.dang_ky_muc_moi(nghe)
            with self.assertLogs("autoreup.kho", "ERROR"):
                lib.bao_muc_moi("x1")
        self.assertEqual(nhan, ["x1"])


class NutTrongKhoTest(_Nen):
    def test_lam_het_phim_chua_co_ten_va_khong_hoi_lai_phim_da_co(self):
        self.kho(muc("p1", "恶仙 p01", 1), muc("p2", "恶仙 p02", 2), muc("d1", "末世公寓楼"), muc("x1", "别的", workflow_id="w2"), muc("y1", "已清理", archived=True))
        self.assertEqual([p["so_phan"] for p in ten_phim.trang_thai()["chua_co"]], [2, 1])
        tt = self.nut()
        self.assertEqual((tt["luot"]["da_dat"], tt["luot"]["tong"], tt["luot"]["dang_chay"]), (2, 2, False))
        self.assertEqual((tt["chua_co"], [p["ten"] for p in tt["da_co"]]), ([], [A, B]))
        self.assertEqual(self.ai.call_args.args[4], ["Tà Thần Giáng Thế"])   # phim sau biết tên phim trước để không trùng
        with self.assertRaises(HTTPException):
            ten_phim.bat_dau()

    def test_phim_da_dang_chi_de_xuat_roi_nguoi_dung_xac_nhan(self):
        self.kho(muc("p1", "恶仙 p01", 1, completed=True, flow={"status": "done", "by": "Phim"}), muc("p2", "恶仙 p02", 2))
        s = chuoi_phan.ghi_phan(lib.get_item("p1"), "bili:BV1aa", 1, "Một câu tên cũ rất dài", "Một câu tên cũ rất dài (Phần 1/3)", anh_em=[])
        chuoi_phan.ghi_ds_phat(s["id"], "dich1", "Một câu tên cũ rất dài")
        tt = self.nut()
        self.assertEqual([(x["ten_youtube"], x["de_xuat"]) for x in tt["sua_youtube"]], [("Một câu tên cũ rất dài", A)])
        self.assertEqual(chuoi_phan.tim_theo_khoa("bili:BV1aa")["ten_moi"], "Một câu tên cũ rất dài")   # chưa xác nhận thì chưa đổi gì
        with self.assertRaises(HTTPException):
            ten_phim.sua_ten("bili:BV1aa", B)
        self.assertIn("Một câu tên cũ rất dài", self.ai.call_args.args[1])
        self.moi("p2")                                                       # phần mới của phim đã đăng: theo tên đang có trên YouTube
        lib._save_index([*lib._load_index(), muc("q4", "【1-4季】恶仙 p04", 4, 4, "BV2bb")])     # cùng phim, bản đăng lại có thêm phần 4
        self.moi("q4")
        self.assertEqual(self.ten("p2", "q4"), ["Một câu tên cũ rất dài (Phần 2/3)", "Một câu tên cũ rất dài (Phần 4/4)"])
        ten_phim.xac_nhan_youtube(s["id"], f"  {A} ")
        self.assertEqual((chuoi_phan.ten_ds_phat(s["id"], "dich1"), self.ten("p2", "q4")), (A, [f"{A} (Phần 2/3)", f"{A} (Phần 4/4)"]))
        self.assertEqual(ten_phim.trang_thai()["sua_youtube"], [])
        self.assertEqual(self.ai.call_count, 1)

    def test_giu_ten_cu_thi_khong_de_xuat_nua(self):
        self.kho(muc("p1", "恶仙 p01", 1, completed=True, flow={"status": "done", "by": "Phim"}))
        s = chuoi_phan.ghi_phan(lib.get_item("p1"), "bili:BV1aa", 1, "Tên cũ", "", anh_em=[])
        chuoi_phan.ghi_ds_phat(s["id"], "dich1", "Tên cũ")
        self.assertEqual(ten_phim.trang_thai()["sua_youtube"][0]["de_xuat"], None)
        ten_phim.xac_nhan_youtube(s["id"], None)
        self.assertEqual(ten_phim.trang_thai()["sua_youtube"], [])
        with self.assertRaises(HTTPException):
            ten_phim.bat_dau()

    def test_sua_tay_va_dat_lai_doi_ca_series_lan_thanh_pham_chua_dang(self):
        tp = {"id": "t1", "key": "local:t1", "url": "", "platform": "AutoReup", "title": f"{A} (Phần 1/3)", "rel": "t1.mp4", "added_at": "2026-12-02T00:00:00", "product": {"workflow": "Phim", "source_id": "p1"}}
        self.kho(muc("p1", "恶仙 p01", 1, meta_vi={"key": "k", "title": A, "desc": "d"}), muc("p2", "恶仙 p02", 2), tp)
        self.nut()
        self.assertEqual(ten_phim.sua_ten("bili:BV1aa", " Tên Tay  | Hay hơn "), "Tên Tay | Hay hơn")
        self.assertEqual(self.ten("p1", "p2"), ["Tên Tay | Hay hơn (Phần 1/3)", "Tên Tay | Hay hơn (Phần 2/3)"])
        self.assertEqual(lib.get_item("t1")["title"], "Tên Tay | Hay hơn (Phần 1/3)")
        self.assertNotIn("meta_vi", lib.get_item("p1"))
        self.nut(["bili:BV1aa"])
        self.assertEqual(self.ten("p2"), [f"{B} (Phần 2/3)"])
        self.assertEqual(self.ai.call_args.args[4], ["Tên Tay"])             # đặt lại = muốn tên khác hẳn tên đang có

    def test_ai_loi_lien_tiep_thi_dung_luot(self):
        self.ai.side_effect = RuntimeError("hết lượt")
        self.kho(*[muc(f"d{n}", f"末世公寓{chr(0x4e00 + n * 50) * 6}") for n in range(6)])
        luot = self.nut()["luot"]
        self.assertEqual((luot["loi"], luot["dang_chay"], luot["loi_cuoi"]), (3, False, "hết lượt"))
        self.assertIn("còn 3 phim", luot["dung"])

    def test_dung_giua_chung(self):
        vao, ra = threading.Event(), threading.Event()
        self.ai.side_effect = lambda *a, **k: (vao.set(), ra.wait(5), A)[2]
        self.kho(muc("d1", "末世公寓楼"), muc("d2", "恶仙"))
        ten_phim.bat_dau()
        self.assertTrue(vao.wait(5))
        self.assertEqual(ten_phim.trang_thai()["dang"], "末世公寓楼")
        with self.assertRaises(HTTPException):
            ten_phim.bat_dau()
        ten_phim.dung()
        ra.set()
        self.cho()
        self.assertEqual(self.ten("d1", "d2"), [A, None])


class QuyTrinhDungTenTest(_Nen):
    def viet(self, ma, title, tra=("Tên AI viết lúc xử lý", "Mô tả.", ["a"])):
        with mock.patch.object(quy_trinh, "_translate_meta", return_value=tra) as m:
            return quy_trinh._ten_theo_chuoi(lib.get_item(ma), title, "", None, None, [], True), m

    def test_video_le_va_phim_nhieu_phan_lay_dung_ten_o_kho(self):
        self.kho(muc("d1", "末世公寓楼"), muc("p1", "恶仙 p01", 1))
        self.nut()
        (t, d, tags), m = self.viet("d1", "末世公寓楼")
        self.assertEqual((t, d, tags), (A, "Mô tả.", ["a"]))
        self.assertFalse(m.call_args.kwargs["ten_phim"])                     # đã có tên: không nhờ AI nghĩ tên nữa
        (t, _, _), m = self.viet("p1", "恶仙 p01")
        self.assertEqual(t, f"{B} (Phần 1/3)")
        self.assertEqual(m.call_args.kwargs["chuoi"]["ten_series"], B)

    def test_manh_chua_vao_series_van_lay_ten_cua_video_goc(self):
        self.kho(muc("d1", "末世公寓楼", ten_phim=A, split_into=["m1"]), muc("m1", "末世公寓楼 (1/2)", part_of={"source_id": "d1", "so_phan": 1, "tong": 2}))
        self.assertEqual(self.viet("m1", "末世公寓楼 (1/2)")[0][0], f"{A} (Phần 1/2)")

    def test_chua_co_ten_o_kho_thi_nhu_cu(self):
        self.kho(muc("d1", "末世公寓楼"))
        (t, _, _), m = self.viet("d1", "末世公寓楼")
        self.assertEqual((t, m.call_args.kwargs["ten_phim"]), ("Tên AI viết lúc xử lý", True))


class HoiAiTest(unittest.TestCase):
    """`dich.dat_ten_phim`: lời nhờ và cách đọc câu trả lời."""

    def hoi(self, *cau):
        nhac = []

        def gia(prompt, done):
            nhac.append(prompt)
            tra = json.dumps(cau[min(len(nhac), len(cau)) - 1], ensure_ascii=False)
            self.assertTrue(done(tra))
            return tra
        with mock.patch.object(dich.claude_code, "san_sang", return_value=True), mock.patch.object(dich.claude_code, "hoi", side_effect=gia), \
                mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=False), mock.patch.object(dich.chat_web, "enabled", return_value=False):
            return dich.dat_ten_phim("《恶仙》", "mô tả", "movie", None, ["Chủ Trọ Tận Thế"]), nhac

    def test_ghep_ten_va_gui_ten_da_dung(self):
        kq, nhac = self.hoi(["tà thần giáng thế", "Cậu bé mang ác tiên trong người"])
        self.assertEqual(kq, A)
        self.assertIn("Chủ Trọ Tận Thế", nhac[0])
        self.assertIn("exactly two items", nhac[0])

    def test_khong_du_thong_tin_thi_rong(self):
        self.assertEqual(self.hoi(["", ""])[0], "")

    def test_dai_qua_thi_hoi_lai_mot_lan(self):
        kq, nhac = self.hoi(["Đứa Trẻ Mang Trong Mình Ác Tiên Nghìn Năm", "Ngắn"], ["tà thần giáng thế", "Cậu bé mang ác tiên trong người"])
        self.assertEqual((kq, len(nhac)), (A, 2))

    def test_chua_bat_ai_nao_thi_bao_loi(self):
        with mock.patch.object(dich.claude_code, "san_sang", return_value=False), mock.patch.object(dich.chatgpt_web, "van_ban_san_sang", return_value=False), \
                mock.patch.object(dich.chat_web, "enabled", return_value=False), self.assertRaises(RuntimeError):
            dich.dat_ten_phim("a", "b")


if __name__ == "__main__":
    unittest.main()
