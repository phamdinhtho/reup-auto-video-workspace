"""Tab Nội dung (noi_dung/services/ + noi_dung/routes/): prompt, CSDL SQLite, lập kế hoạch, viết bài, tạo ảnh, lịch.

Không mở trình duyệt thật: Claude / Gemini / Meta AI được giả lập, hàng đợi được chạy đồng bộ trong test."""

import asyncio
import json
import queue
import shutil
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from fastapi import HTTPException
from pydantic import ValidationError

from backend.ai.models.yeu_cau import CapNhatWebChat
from backend.noi_dung.models.yeu_cau import NdCaiDat, NdDangBai, NdMauPrompt, NdMucNhap, NdNhapFacebook, NdNhieuBai, NdTrang, NdXacNhanDang, NdYeuCauKeHoach
from backend.noi_dung.routes import noi_dung as R
from backend.ai.services import chatgpt_web, cho_xac_minh, claude_web, gemini_web, meta_web
from backend.noi_dung.services import anh_phu_de, dang_bai, du_lieu as dl, lich, nhap_facebook, prompt as pr, san_xuat as sx
from backend.database import csdl_noi_dung as csdl
from backend.tu_dong_hoa.services import dang_trinh_duyet as dang_ngoai

ANH_GIA = b"\xff\xd8\xff\xe0" + b"0" * 9000          # đủ lớn để qua kiểm tra kích thước; Pillow (nếu có) sẽ từ chối nên test vá _kiem_tra_anh


def tra_loi_ke_hoach(so_ngay=3, so_bai=6, bot=0):
    ds = [{"ma": f"D{d}-B{b}", "chu_de": f"Chủ đề số {d}-{b} về cà phê", "tieu_de": f"Tiêu đề {d}-{b}", "goc_trien_khai": "Góc " + str(b),
           "dang_bai": "Kiến thức", "muc_tieu": "Bình luận"} for d in range(1, so_ngay + 1) for b in range(1, so_bai + 1)]
    return "json\nCopy\n```json\n" + json.dumps(ds[:len(ds) - bot], ensure_ascii=False) + "\n```"


BAI_VIET = ("@@@BAI_VIET@@@\nCà phê sáng và ba điều nên biết\n\nMỗi sáng một ly cà phê, nhưng bạn đã thật sự hiểu hạt cà phê mình uống chưa? "
            "Hãy cùng khám phá câu chuyện đằng sau từng tách.\n\nBạn thích cà phê nào nhất?\n\n#caphe #sangtinhtao #thuongthuc\n@@@HET@@@")


class DbTam(unittest.TestCase):
    """CSDL, thư mục ảnh và cấu hình Claude/Gemini/Meta tách riêng cho mỗi test."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(csdl, "DB_FILE", self.tmp / "t.db"), mock.patch.object(chatgpt_web, "CONFIG_FILE", self.tmp / "gpt.json"), mock.patch.object(csdl, "_da_khoi_tao", set()),
                  mock.patch.object(dl, "ANH_DIR", self.tmp / "anh"), mock.patch.object(sx, "_khoi_dong", lambda: None),
                  mock.patch.object(sx, "_kiem_tra_anh", lambda p: None),
                  mock.patch.object(claude_web, "enabled", lambda: True), mock.patch.object(claude_web, "da_dang_nhap", lambda: True),
                  mock.patch.object(claude_web, "san_sang", lambda: True),
                  mock.patch.object(gemini_web, "enabled", lambda: True), mock.patch.object(meta_web, "da_dang_nhap", lambda: False)):
            p.start()
            self.addCleanup(p.stop)
        self.fb = {"dang_nhap": True, "dich": [
            {"id": "a1b2c3d4e5f6", "nen_tang": "facebook", "loai": "page", "ten": "Tên cũ", "ten_kenh": "Quán Cà Phê Phố Cổ"},
            {"id": "b1b2c3d4e5f6", "nen_tang": "facebook", "loai": "page", "ten": "Page Hai"},
            {"id": "c1b2c3d4e5f6", "nen_tang": "facebook", "loai": "ca_nhan", "ten": "Cá nhân"},
            {"id": "d1b2c3d4e5f6", "nen_tang": "youtube", "ten": "Kênh YouTube"}]}
        for hang in (sx._hang_chu, sx._hang_anh, sx._hang_dang):              # hàng đợi nằm ở mức module: việc còn sót của test trước không được lọt sang test này
            while not hang.empty():
                hang.get_nowait()
        sx._huy.clear()
        p = mock.patch.object(nhap_facebook, "_doc_noi_dang", lambda: (
            self.fb["dang_nhap"], "2026-11-05T09:00:00" if self.fb["dang_nhap"] else "",
            [x for x in self.fb["dich"] if x["nen_tang"] == "facebook" and x.get("loai") == "page"]))
        p.start()
        self.addCleanup(p.stop)
        self.trang = dl.tao_trang({"ten": "Cà phê Sài Gòn", "chu_de": "Văn hoá cà phê Việt Nam"})

    def chay_hang(self, hang):
        """Chạy mọi việc đang chờ trong hàng đợi (đồng bộ)."""
        while True:
            try:
                ma, ham, args = hang.get_nowait()
            except queue.Empty:
                return
            sx.chay_mot_viec(ma, ham, *args)

    def lap_ke_hoach(self, trang_id=None, text=None):
        with mock.patch.object(claude_web, "ask", return_value=(text or tra_loi_ke_hoach(), "https://claude.ai/chat/abc")):
            lc = sx.xep_ke_hoach(trang_id or self.trang["id"], "2026-11-06", "tay")
            self.chay_hang(sx._hang_chu)
        return dl.lay_lan_chay(lc["id"])


class PromptTest(unittest.TestCase):
    def test_ke_hoach_doc_du_bai_va_bo_chu_thua_cua_giao_dien(self):
        bai = pr.doc_ke_hoach(tra_loi_ke_hoach(), 3, 6)
        self.assertEqual(len(bai), 18)
        self.assertEqual((bai[0]["ma"], bai[0]["ngay"], bai[0]["stt"]), ("D1-B1", 1, 1))
        self.assertEqual((bai[17]["ma"], bai[17]["ngay"], bai[17]["stt"]), ("D3-B6", 3, 6))

    def test_ke_hoach_thieu_bai_la_chua_xong_thua_bai_thi_cat(self):
        self.assertIsNone(pr.doc_ke_hoach(tra_loi_ke_hoach(bot=1), 3, 6))
        self.assertIsNone(pr.doc_ke_hoach("không có mảng nào", 3, 6))
        self.assertEqual(len(pr.doc_ke_hoach(tra_loi_ke_hoach(3, 8), 3, 6)), 18)

    def test_ma_bai_tinh_lai_theo_vi_tri_khong_tin_ma_claude_tra(self):
        arr = json.loads(tra_loi_ke_hoach(1, 2).split("```json\n")[1].split("\n```")[0])
        arr[0]["ma"], arr[1]["ma"] = "X", "D9-B9"
        bai = pr.doc_ke_hoach(json.dumps(arr), 1, 2)
        self.assertEqual([b["ma"] for b in bai], ["D1-B1", "D1-B2"])

    def test_chu_de_trong_la_sai_dinh_dang(self):
        arr = [{"chu_de": "a"}, {"chu_de": ""}]
        self.assertIsNone(pr.doc_ke_hoach(json.dumps(arr), 1, 2))

    def test_canh_bao_trung(self):
        bai = [{"ma": "D1-B1", "chu_de": "Cách pha cà phê phin ngon"}, {"ma": "D1-B2", "chu_de": "Cách pha cà phê phin ngon hơn"}, {"ma": "D1-B3", "chu_de": "Lịch sử hạt Robusta"}]
        self.assertIn("D1-B1 và D1-B2", pr.canh_bao_trung(bai))
        self.assertEqual(pr.canh_bao_trung(bai[2:]), "")

    def test_bai_viet_tach_tieu_de_noi_dung_hashtag(self):
        kq = pr.doc_bai_viet("Đây là bài của bạn:\n" + BAI_VIET + "\nHy vọng bạn thích")
        self.assertEqual(kq["tieu_de"], "Cà phê sáng và ba điều nên biết")
        self.assertEqual(kq["hashtags"], "#caphe #sangtinhtao #thuongthuc")
        self.assertTrue(kq["noi_dung"].startswith("Cà phê sáng"))
        self.assertNotIn("@@@", kq["noi_dung"])

    def test_hai_dau_mo_lien_tiep_khong_lot_dau_vao_bai(self):
        """Lỗi thật 05/11/2026: câu trả lời có hai dòng @@@BAI_VIET@@@ liên tiếp làm tiêu đề thành "@@@BAI_VIET@@@" và bài lên Facebook kèm dòng đó."""
        than = BAI_VIET.replace("@@@BAI_VIET@@@\n", "", 1).replace("\n@@@HET@@@", "")
        for text in ("@@@BAI_VIET@@@\n@@@BAI_VIET@@@\n" + than + "\n@@@HET@@@", "@@@BAI_VIET@@@\n\n@@@BAI_VIET@@@\n" + than + "\n@@@HET@@@\n"):
            kq = pr.doc_bai_viet(text)
            self.assertEqual(kq["tieu_de"], "Cà phê sáng và ba điều nên biết")
            self.assertNotIn("@@@", kq["noi_dung"])
            self.assertTrue(kq["noi_dung"].startswith("Cà phê sáng"))

    def test_dau_con_sot_trong_bai_va_dau_la_deu_bi_go(self):
        than = BAI_VIET.replace("@@@BAI_VIET@@@\n", "", 1).replace("\n@@@HET@@@", "")
        kq = pr.doc_bai_viet("@@@BAI_VIET@@@\n" + than.replace("\n\nBạn thích", "\n@@@GIA_LA@@@\n\nBạn thích") + "\n@@@GIA_LA@@@\n@@@HET@@@")
        self.assertNotIn("@@@", kq["noi_dung"])
        self.assertIn("Bạn thích cà phê nào nhất?", kq["noi_dung"])

    def test_lan_ca_loi_dan_cua_prompt_thi_lay_bai_that_khong_lay_vi_du(self):
        loi_dan = "Đặt bài viết giữa hai dòng:\n@@@BAI_VIET@@@\n(dòng đầu tiên là tiêu đề; các đoạn tiếp theo là nội dung; dòng cuối là các hashtag cách nhau bằng dấu cách)\n@@@HET@@@\n"
        self.assertEqual(pr.doc_bai_viet(loi_dan + BAI_VIET)["tieu_de"], "Cà phê sáng và ba điều nên biết")
        self.assertIsNone(pr.doc_bai_viet(loi_dan))                                   # chỉ có lời dặn: chưa phải bài
        self.assertIsNone(pr.doc_bai_viet(loi_dan + "@@@BAI_VIET@@@\nĐang viết dở..."))    # bài thật chưa xong: KHÔNG lấy ví dụ của lời dặn làm bài

    def test_bai_viet_chua_du_dau_hoac_qua_ngan_la_chua_xong(self):
        self.assertIsNone(pr.doc_bai_viet("@@@BAI_VIET@@@\nđang viết dở..."))
        self.assertIsNone(pr.doc_bai_viet("@@@BAI_VIET@@@\nNgắn quá\n@@@HET@@@"))
        self.assertIsNone(pr.doc_bai_viet(""))

    def test_thay_bien_va_bien_la(self):
        self.assertEqual(pr.thay_bien("A {{TEN_PAGE}} B {{KHONG_CO}}", {"TEN_PAGE": "X"}), "A X B {{KHONG_CO}}")
        self.assertEqual(pr.bien_la("anh_bai", "{{TEN_PAGE}} {{MA_BAI}}"), ["MA_BAI"])

    def test_soan_luon_noi_phan_dinh_dang_co_dinh_du_nguoi_dung_sua_mau(self):
        p = pr.soan("viet_bai", "Mẫu riêng {{CHU_DE_BAI}} và {{NEN_TANG}}", {"CHU_DE_BAI": "Rang xay", "NEN_TANG": "Facebook"})
        self.assertIn("Mẫu riêng Rang xay và Facebook", p)
        self.assertIn("@@@BAI_VIET@@@", p)
        self.assertNotIn("{{", p)

    def test_mau_mac_dinh_chi_dung_bien_hop_le(self):
        for loai in pr.LOAI:
            self.assertEqual(pr.bien_la(loai, pr.MAC_DINH[loai] + pr.DINH_DANG[loai]), [], loai)


class CsdlTest(DbTam):
    def test_tao_schema_va_bat_khoa_ngoai(self):
        with csdl.ket_noi() as db:
            ten = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(csdl.MIGRATIONS))
        self.assertTrue({"trang", "ke_hoach", "bai", "phien_ban", "anh_bai", "mau_prompt", "lan_chay", "cai_dat"} <= ten)

    def test_khung_gio_bu_deu_va_bao_loi_sai_dinh_dang(self):
        self.assertEqual(dl.chuan_khung_gio("", 6).count(","), 5)
        self.assertEqual(dl.chuan_khung_gio("09:00,07:00", 2), "07:00,09:00")
        self.assertEqual(dl.chuan_khung_gio(["08:00", "10:00", "12:00"], 2), "08:00,10:00")
        with self.assertRaises(Exception):
            dl.chuan_khung_gio("25:00", 3)

    def test_trang_mac_dinh_khong_tu_dong_gi_het(self):
        t = self.trang
        self.assertEqual((t["tu_dong_ke_hoach"], t["tu_dong_viet"], t["tao_anh"]), (0, 0, 1))
        self.assertEqual(len(t["khung_gio"].split(",")), 6)

    def test_sua_so_bai_ngay_tinh_lai_khung_gio(self):
        t = dl.sua_trang(self.trang["id"], {"so_bai_ngay": 3})
        self.assertEqual(len(t["khung_gio"].split(",")), 3)


class KeHoachTest(DbTam):
    def test_lap_ke_hoach_ghi_18_bai_voi_gio_dang_dung_lich(self):
        lc = self.lap_ke_hoach()
        self.assertEqual((lc["trang_thai"], lc["thong_bao"]), ("xong", "Đã lập 18 bài."))
        ds = dl.ds_bai(trang_id=self.trang["id"])
        self.assertEqual(ds["tong"], 18)
        b = {x["ma"]: x for x in ds["bai"]}
        self.assertEqual(b["D1-B1"]["gio_du_kien"], "2026-11-06T07:00")
        self.assertEqual(b["D3-B6"]["gio_du_kien"], "2026-11-08T21:00")
        self.assertTrue(all(x["trang_thai"] == "chua_viet" and x["anh_trang_thai"] == "chua" for x in ds["bai"]))
        self.assertEqual(dl.ds_trang()[0]["ngay_cuoi_ke_hoach"], "2026-11-08")

    def test_prompt_ke_hoach_co_chu_de_page_va_chu_de_da_dung(self):
        self.lap_ke_hoach()
        p = sx.soan_ke_hoach(self.trang["id"])
        self.assertIn("Văn hoá cà phê Việt Nam", p)
        self.assertIn("18", p)
        self.assertIn("- Chủ đề số 1-1 về cà phê", p)             # chủ đề của kế hoạch trước, để kế hoạch sau không lặp
        self.assertNotIn("{{", p)

    def test_goi_y_bat_dau_la_ngay_sau_ke_hoach_cuoi(self):
        self.assertEqual(dl.goi_y_bat_dau(self.trang["id"], datetime(2026, 11, 5, 8, 0)), "2026-11-05")
        self.assertEqual(dl.goi_y_bat_dau(self.trang["id"], datetime(2026, 11, 5, 22, 0)), "2026-11-06")   # quá giờ đăng cuối
        self.lap_ke_hoach()
        self.assertEqual(dl.goi_y_bat_dau(self.trang["id"], datetime(2026, 11, 5, 8, 0)), "2026-11-09")

    def test_claude_tra_thieu_bai_thi_ke_hoach_loi_va_khong_ghi_bai(self):
        lc = self.lap_ke_hoach(text=tra_loi_ke_hoach(bot=2))
        # ask giả trả luôn text sai định dạng (ask thật sẽ tự bỏ cuộc), nên việc báo lỗi
        self.assertEqual(lc["trang_thai"], "loi")
        self.assertEqual(dl.ds_bai(trang_id=self.trang["id"])["tong"], 0)
        k = dl.ds_ke_hoach(self.trang["id"])[0]
        self.assertEqual(k["trang_thai"], "loi")
        self.assertIn("18", k["loi"])

    def test_khong_lap_hai_ke_hoach_cung_luc(self):
        sx.xep_ke_hoach(self.trang["id"], "2026-11-06", "tay")
        with self.assertRaises(Exception) as ctx:
            sx.xep_ke_hoach(self.trang["id"], "2026-11-09", "tay")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_chua_bat_claude_thi_409(self):
        with mock.patch.object(claude_web, "enabled", lambda: False):
            with self.assertRaises(Exception) as ctx:
                sx.xep_ke_hoach(self.trang["id"], "2026-11-06", "tay")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_xoa_trang_xoa_het_bai_va_anh(self):
        self.lap_ke_hoach()
        dl.xoa_trang(self.trang["id"])
        with csdl.ket_noi() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM bai").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ke_hoach").fetchone()[0], 0)


class VietBaiVaAnhTest(DbTam):
    def setUp(self):
        super().setUp()
        self.lap_ke_hoach()
        self.bai = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]

    def viet(self, nguon="tay", text=BAI_VIET, anh="ok"):
        """Viết bài D1-B1 rồi chạy cả hàng chữ lẫn hàng ảnh. `anh`: "ok" | "gemini_loi" | "gemini_het" | "ca_hai_loi"."""
        def gemini(src, dst, prompt=None, key=None, force_new=False, url=None, rieng=False):
            self.assertIsNone(src)
            self.assertTrue(force_new)
            if anh in ("gemini_loi", "ca_hai_loi"):
                raise gemini_web.GeminiWebError("Gemini từ chối")
            if anh == "gemini_het":
                raise gemini_web.GeminiHetHanMuc("hết hạn mức")
            Path(dst).write_bytes(ANH_GIA)

        def meta(src, dst, prompt, key=None):
            self.assertIsNone(src)
            if anh == "ca_hai_loi":
                raise meta_web.MetaWebError("Meta lỗi")
            Path(dst).write_bytes(ANH_GIA)
        with mock.patch.object(claude_web, "ask", return_value=(text, "https://claude.ai/chat/xyz")) as hoi, \
             mock.patch.object(gemini_web, "generate_cover", side_effect=gemini), mock.patch.object(meta_web, "generate_cover", side_effect=meta), \
             mock.patch.object(meta_web, "da_dang_nhap", lambda: anh in ("gemini_loi", "gemini_het", "ca_hai_loi")):
            lc = sx.xep_viet_bai(self.bai["id"], nguon)
            self.chay_hang(sx._hang_chu)
            self.chay_hang(sx._hang_anh)
        self.hoi = hoi
        return dl.lay_lan_chay(lc["id"]), dl.lay_bai(self.bai["id"])

    def test_viet_xong_roi_tu_tao_anh_bang_gemini(self):
        lc, b = self.viet()
        self.assertEqual(lc["trang_thai"], "xong")
        self.assertEqual((b["trang_thai"], b["tieu_de"], b["so_lan_viet"]), ("da_viet", "Cà phê sáng và ba điều nên biết", 1))
        self.assertEqual(b["chat_url"], "https://claude.ai/chat/xyz")
        self.assertEqual(b["anh_trang_thai"], "xong")
        self.assertEqual([a["nguon"] for a in b["anh"]], ["gemini"])
        self.assertTrue((self.tmp / "anh" / b["id"] / "1.jpg").is_file())
        self.assertEqual(len(b["phien_ban"]), 1)
        prompt_da_gui = self.hoi.call_args.args[0]
        self.assertIn("Chủ đề số 1-1 về cà phê", prompt_da_gui)
        self.assertIn("@@@HET@@@", prompt_da_gui)

    def test_prompt_anh_co_tieu_de_noi_dung_va_ten_page(self):
        self.viet()
        p = sx.soan_anh(self.bai["id"])
        self.assertIn("Cà phê Sài Gòn", p)
        self.assertIn("Cà phê sáng và ba điều nên biết", p)
        self.assertIn("ly cà phê", p)
        self.assertNotIn("{{", p)

    def test_gemini_loi_thi_meta_lam_phu(self):
        _, b = self.viet(anh="gemini_loi")
        self.assertEqual([a["nguon"] for a in b["anh"]], ["meta"])
        self.assertEqual(b["anh_trang_thai"], "xong")

    def test_ca_hai_loi_thi_bai_van_ok_chi_anh_loi_va_noi_ca_hai_ly_do(self):
        _, b = self.viet(anh="ca_hai_loi")
        self.assertEqual(b["trang_thai"], "da_viet")
        self.assertEqual(b["anh_trang_thai"], "loi")
        self.assertIn("Gemini: Gemini từ chối", b["anh_loi"])
        self.assertIn("Meta AI: Meta lỗi", b["anh_loi"])

    def test_page_tat_tao_anh_thi_khong_xep_viec_anh(self):
        dl.sua_trang(self.trang["id"], {"tao_anh": False})
        _, b = self.viet()
        self.assertEqual(b["anh_trang_thai"], "chua")
        self.assertTrue(sx._hang_anh.empty())

    def test_tao_anh_lai_giu_ban_cu_va_chon_ban_moi(self):
        self.viet()
        with mock.patch.object(gemini_web, "generate_cover", side_effect=lambda s, d, **k: Path(d).write_bytes(ANH_GIA)):
            sx.xep_anh(self.bai["id"], "tay")
            self.chay_hang(sx._hang_anh)
        b = dl.lay_bai(self.bai["id"])
        self.assertEqual([(a["so"], a["chon"]) for a in b["anh"]], [(2, 1), (1, 0)])
        dl.chon_anh(b["id"], b["anh"][1]["id"])
        self.assertEqual([a["chon"] for a in dl.lay_bai(b["id"])["anh"]], [0, 1])
        b = dl.xoa_anh(b["id"], b["anh"][1]["id"])
        self.assertEqual([(a["so"], a["chon"]) for a in b["anh"]], [(2, 1)])
        self.assertFalse((self.tmp / "anh" / b["id"] / "1.jpg").exists())

    def test_viet_lai_khi_claude_tra_sai_dinh_dang_bam_tay_thanh_loi(self):
        lc, b = self.viet(text="Xin lỗi tôi không viết được")
        self.assertEqual(lc["trang_thai"], "loi")
        self.assertEqual((b["trang_thai"], b["so_lan_loi"]), ("loi", 0))     # bấm tay: lỗi ngay, không đếm lần tự động
        self.assertIn("định dạng", b["loi"])

    def test_lich_tu_dong_loi_thi_ve_chua_viet_cho_thu_lai_roi_het_lan_thi_loi(self):
        for lan in (1, 2):
            _, b = self.viet("lich", text="sai")
            self.assertEqual((b["trang_thai"], b["so_lan_loi"]), ("chua_viet", lan))
            self.assertTrue(b["thu_lai_luc"])
        _, b = self.viet("lich", text="sai")
        self.assertEqual((b["trang_thai"], b["so_lan_loi"]), ("loi", 3))

    def test_claude_het_luot_khong_tinh_lan_loi(self):
        with mock.patch.object(claude_web, "ask", side_effect=claude_web.ClaudeHetHanMuc("hết lượt")), \
             mock.patch.object(claude_web, "con_nghi_giay", lambda: 1800):
            sx.xep_viet_bai(self.bai["id"], "lich")
            self.chay_hang(sx._hang_chu)
        b = dl.lay_bai(self.bai["id"])
        self.assertEqual((b["trang_thai"], b["so_lan_loi"]), ("chua_viet", 0))
        self.assertGreater(b["thu_lai_luc"], csdl.bay_gio())

    def test_gemini_het_han_muc_khong_tinh_lan_loi_anh(self):
        _, b = self.viet("lich", anh="gemini_het")
        self.assertEqual(b["anh_trang_thai"], "xong")       # Gemini hết hạn mức thì Meta (đã đăng nhập ở nhánh này) tạo thay
        self.assertEqual([a["nguon"] for a in b["anh"]], ["meta"])
        self.assertEqual(b["anh_so_lan_loi"], 0)

    def test_sua_tay_noi_dung_tao_phien_ban_va_khoi_phuc(self):
        self.viet()
        b = dl.sua_bai(self.bai["id"], {"noi_dung": "Bản đã sửa tay, vẫn đủ dài để hợp lệ nhé.", "tieu_de": "Tiêu đề mới"})
        self.assertEqual([p["nguon"] for p in b["phien_ban"]], ["tay", "ai"])
        b = dl.khoi_phuc_phien_ban(b["id"], 1)
        self.assertTrue(b["noi_dung"].startswith("Cà phê sáng"))
        self.assertEqual(len(b["phien_ban"]), 3)

    def test_duyet_dang_va_dat_lai(self):
        self.viet()
        b = dl.doi_trang_thai(self.bai["id"], "da_duyet")
        self.assertTrue(b["duyet_luc"])
        with self.assertRaises(Exception) as ctx:
            sx.xep_viet_bai(self.bai["id"], "tay")           # đã duyệt thì phải đặt lại trước khi viết lại
        self.assertEqual(ctx.exception.status_code, 409)
        b = dl.doi_trang_thai(self.bai["id"], "da_viet")
        self.assertEqual(b["duyet_luc"], "")

    def test_khong_dat_da_viet_khi_chua_co_noi_dung(self):
        with self.assertRaises(Exception) as ctx:
            dl.doi_trang_thai(self.bai["id"], "da_duyet")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_huy_viec_dang_cho_tra_bai_ve_trang_thai_cu(self):
        lc = sx.xep_viet_bai(self.bai["id"], "tay")
        self.assertEqual(dl.lay_bai(self.bai["id"])["trang_thai"], "dang_viet")
        sx.huy_lan_chay(lc["id"])
        self.assertEqual(dl.lay_bai(self.bai["id"])["trang_thai"], "chua_viet")
        with mock.patch.object(claude_web, "ask") as hoi:
            self.chay_hang(sx._hang_chu)                      # việc đã huỷ không được chạy
        hoi.assert_not_called()

    def test_khoi_dong_lai_don_viec_do_dang(self):
        sx.xep_viet_bai(self.bai["id"], "tay")
        dl.don_dep_khoi_dong()
        self.assertEqual(dl.lay_bai(self.bai["id"])["trang_thai"], "chua_viet")
        self.assertEqual(dl.ds_lan_chay(5)[0]["trang_thai"], "loi")


class LichTest(DbTam):
    def test_tu_dong_ke_hoach_chi_chay_khi_bat_va_sau_gio_lap(self):
        with mock.patch.object(claude_web, "ask", return_value=(tra_loi_ke_hoach(), "")):
            self.assertEqual(lich.quet(datetime(2026, 11, 5, 6, 0))["ke_hoach"], 0)             # Page chưa bật tự động
            dl.sua_trang(self.trang["id"], {"tu_dong_ke_hoach": True, "gio_lap_ke_hoach": "05:00"})
            self.assertEqual(lich.quet(datetime(2026, 11, 5, 4, 0))["ke_hoach"], 0)             # chưa tới giờ lập
            self.assertEqual(lich.quet(datetime(2026, 11, 5, 6, 0))["ke_hoach"], 1)
            self.assertEqual(lich.quet(datetime(2026, 11, 5, 6, 1))["ke_hoach"], 0)             # đang lập thì không lập thêm
            self.chay_hang(sx._hang_chu)
        k = dl.ds_ke_hoach(self.trang["id"])[0]
        self.assertEqual((k["trang_thai"], k["nguon"], k["bat_dau"]), ("xong", "lich", "2026-11-05"))
        self.assertEqual(lich.quet(datetime(2026, 11, 5, 7, 0))["ke_hoach"], 0)                 # ngày mai đã có bài
        self.assertEqual(lich.quet(datetime(2026, 11, 7, 6, 0))["ke_hoach"], 1)                 # tới 07/11 thì ngày 08/11 vẫn có, nhưng 09/11 chưa
        k2 = [x for x in dl.ds_ke_hoach(self.trang["id"]) if x["trang_thai"] == "dang_lap"][0]
        self.assertEqual(k2["bat_dau"], "2026-11-08")

    def test_tu_dong_viet_dung_gio_va_theo_thu_tu(self):
        self.lap_ke_hoach()
        dl.sua_trang(self.trang["id"], {"tu_dong_viet": True, "viet_truoc_phut": 60})
        with mock.patch.object(claude_web, "ask", return_value=(BAI_VIET, "")), mock.patch.object(sx, "nguon_anh", lambda: []):
            self.assertEqual(lich.quet(datetime(2026, 11, 6, 5, 59))["viet_bai"], 0)            # bài đầu đăng 07:00, viết từ 06:00
            self.assertEqual(lich.quet(datetime(2026, 11, 6, 6, 0))["viet_bai"], 1)
            self.chay_hang(sx._hang_chu)
            self.assertEqual(lich.quet(datetime(2026, 11, 6, 6, 1))["viet_bai"], 0)             # bài kế đăng 09:30
            n = lich.quet(datetime(2026, 11, 6, 23, 0))["viet_bai"]
            self.assertEqual(n, lich.MOI_LAN_TOI_DA)                                             # không đổ cả kho vào hàng đợi
        self.assertEqual(dl.ds_bai(trang_thai="da_viet")["tong"], 1)

    def test_tam_dung_chan_moi_viec_tu_dong(self):
        dl.sua_trang(self.trang["id"], {"tu_dong_ke_hoach": True})
        lich.dat_tam_dung(True)
        self.assertEqual(lich.quet(datetime(2026, 11, 5, 9, 0)), {"ke_hoach": 0, "viet_bai": 0, "anh": 0, "trang_moi": 0, "dang": 0})
        lich.dat_tam_dung(False)
        self.assertEqual(lich.quet(datetime(2026, 11, 5, 9, 0))["ke_hoach"], 1)

    def test_hai_ke_hoach_tu_dong_lien_tiep_loi_thi_nghi(self):
        dl.sua_trang(self.trang["id"], {"tu_dong_ke_hoach": True, "gio_lap_ke_hoach": "00:00"})
        for _ in range(2):
            with mock.patch.object(claude_web, "ask", return_value=("hỏng", "")):
                self.assertEqual(lich.quet(datetime.now())["ke_hoach"], 1)
                self.chay_hang(sx._hang_chu)
        self.assertEqual(lich.quet(datetime.now())["ke_hoach"], 0)

    def test_tu_dong_tao_anh_cho_bai_da_viet_ma_chua_co_anh(self):
        self.lap_ke_hoach()
        dl.sua_trang(self.trang["id"], {"tao_anh": False})
        with mock.patch.object(claude_web, "ask", return_value=(BAI_VIET, "")):
            b = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]
            sx.xep_viet_bai(b["id"], "tay")
            self.chay_hang(sx._hang_chu)
        dl.sua_trang(self.trang["id"], {"tao_anh": True})
        with mock.patch.object(gemini_web, "generate_cover", side_effect=lambda s, d, **k: Path(d).write_bytes(ANH_GIA)):
            self.assertEqual(lich.quet(datetime(2026, 11, 6, 9, 0))["anh"], 1)
            self.chay_hang(sx._hang_anh)
        self.assertEqual(dl.lay_bai(b["id"])["anh_trang_thai"], "xong")


class MauPromptTest(DbTam):
    def test_luu_mau_rieng_duoc_dung_va_dat_lai_ve_mac_dinh(self):
        self.assertFalse(dl.lay_mau("viet_bai")["tuy_chinh"])
        dl.luu_mau("viet_bai", "Hãy viết bài về {{CHU_DE_BAI}} cho Page {{TEN_PAGE}}, thật ngắn gọn và giàu cảm xúc nhé.")
        m = dl.lay_mau("viet_bai")
        self.assertTrue(m["tuy_chinh"])
        self.assertEqual(m["phien_ban"], 1)
        dl.luu_mau("viet_bai", m["noi_dung"] + " Thêm một câu nữa.")
        self.assertEqual(dl.lay_mau("viet_bai")["phien_ban"], 2)
        self.assertFalse(dl.dat_lai_mau("viet_bai")["tuy_chinh"])

    def test_tu_choi_bien_la_va_mau_qua_ngan(self):
        for nd in ("{{BIEN_LA}} " + "x" * 60, "ngắn"):
            with self.assertRaises(Exception) as ctx:
                dl.luu_mau("viet_bai", nd)
            self.assertEqual(ctx.exception.status_code, 400)


class RouteTest(DbTam):
    """Gọi thẳng hàm route (cách các test khác của dự án làm, không cần httpx)."""

    def goi(self, ham, *args, **kw):
        return asyncio.run(ham(*args, **kw))

    def loi(self, ham, *args, **kw):
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(ham(*args, **kw))
        return ctx.exception

    def test_vong_doi_qua_route(self):
        t = self.goi(R.tao_trang, NdTrang(ten="Trang thử", chu_de="Chủ đề thử", khung_gio="08:00,10:00,12:00,14:00,16:00,18:00"))
        ma = t["id"]
        with mock.patch.object(claude_web, "ask", return_value=(tra_loi_ke_hoach(), "")):
            lc = self.goi(R.lap_ke_hoach, ma, NdYeuCauKeHoach(bat_dau="2026-11-06"))
            self.assertEqual(lc["trang_thai"], "cho")
            self.chay_hang(sx._hang_chu)
        ks = self.goi(R.ds_ke_hoach, ma)
        self.assertEqual((len(ks), ks[0]["tong"], ks[0]["trang_thai"]), (1, 18, "xong"))
        bai = self.goi(R.ds_bai, trang_id=ma, ngay="2026-11-07")
        self.assertEqual((bai["tong"], bai["bai"][0]["ma"], bai["bai"][0]["gio_du_kien"]), (6, "D2-B1", "2026-11-07T08:00"))
        self.assertEqual(self.goi(R.ds_bai, q="2-3")["tong"], 1)
        # kế hoạch 3 ngày từ 06/11 kết thúc 08/11 nên gợi ý là ngày 09/11, trừ khi hôm nay đã qua ngày đó (`goi_y_bat_dau` không lùi về quá khứ)
        self.assertEqual(self.goi(R.lay_trang, ma)["goi_y_bat_dau"], max(date.today(), date(2026, 11, 9)).isoformat())

    def test_viet_nhieu_xep_hang_va_bao_bai_bi_bo_qua(self):
        self.lap_ke_hoach()
        ids = [b["id"] for b in dl.ds_bai(trang_id=self.trang["id"])["bai"][:3]]
        r = self.goi(R.viet_nhieu, NdNhieuBai(ids=ids + ["khong-co"]))
        self.assertEqual((len(r["xep_hang"]), len(r["bo_qua"])), (3, 1))
        self.assertEqual(len(self.goi(R.tao_anh_nhieu, NdNhieuBai(ids=["x"]))["bo_qua"]), 1)

    def test_duong_dan_co_dinh_dung_truoc_ma_bai(self):
        """"viet-nhieu" / "anh-nhieu" phải khớp route riêng, không bị coi là mã bài của /bai/{ma}."""
        for duong_dan in ("/api/noi-dung/bai/viet-nhieu", "/api/noi-dung/bai/anh-nhieu"):
            khop = [r for r in R.bo_dinh_tuyen.routes if r.matches({"type": "http", "path": duong_dan, "method": "POST"})[0].name == "FULL"]
            self.assertEqual(khop[0].endpoint.__name__, "viet_nhieu" if "viet" in duong_dan else "tao_anh_nhieu")

    def test_404_va_validate(self):
        self.assertEqual(self.loi(R.lay_bai, "khong-co").status_code, 404)
        self.assertEqual(self.loi(R.lay_mau, "khong-co").status_code, 404)
        self.assertEqual(self.loi(R.lay_anh, 9999).status_code, 404)
        with self.assertRaises(ValidationError):
            NdTrang(ten="", chu_de="x")
        with self.assertRaises(ValidationError):
            NdYeuCauKeHoach(bat_dau="06/11/2026")
        self.assertEqual(self.loi(R.tao_trang, NdTrang(ten="a", chu_de="b", khung_gio="99:99")).status_code, 400)

    def test_phuc_vu_anh_chi_trong_thu_muc_anh(self):
        self.lap_ke_hoach()
        b = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]
        dl.sua_bai(b["id"], {"noi_dung": "Nội dung đủ dài để tạo ảnh cho bài viết này, không có gì đặc biệt."})
        with mock.patch.object(gemini_web, "generate_cover", side_effect=lambda s, d, **k: Path(d).write_bytes(ANH_GIA)):
            sx.xep_anh(b["id"], "tay")
            self.chay_hang(sx._hang_anh)
        anh = dl.lay_bai(b["id"])["anh"][0]
        r = self.goi(R.lay_anh, anh["id"])
        self.assertEqual((r.media_type, Path(r.path).read_bytes()[:2]), ("image/jpeg", b"\xff\xd8"))
        with csdl.ket_noi() as db:
            db.execute("UPDATE anh_bai SET tep = ? WHERE id = ?", ("../../t.db", anh["id"]))      # đường dẫn trong CSDL bị sửa ra ngoài
        self.assertEqual(self.loi(R.lay_anh, anh["id"]).status_code, 404)

    def test_xuat_csv_chan_cong_thuc_excel(self):
        self.lap_ke_hoach()
        b = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]
        dl.sua_bai(b["id"], {"chu_de": "=HYPERLINK(\"http://x\")"})
        k = dl.ds_ke_hoach(self.trang["id"])[0]
        r = self.goi(R.xuat_ke_hoach, k["id"])
        text = r.body.decode("utf-8")
        self.assertIn("'=HYPERLINK", text)
        self.assertNotIn(",=HYPERLINK", text)
        self.assertIn("attachment", r.headers["content-disposition"])
        self.assertIn("## D1-B1", self.goi(R.xuat_ke_hoach, k["id"], dinh_dang="md").body.decode("utf-8"))
        self.assertEqual(self.loi(R.xuat_ke_hoach, k["id"], dinh_dang="exe").status_code, 400)

    def test_tong_quan_co_trang_thai_claude_va_nguon_anh(self):
        d = self.goi(R.tong_quan)
        self.assertIn("claude", d)
        self.assertEqual(d["anh"]["nguon"], ["gemini"])
        self.assertFalse(d["lich"]["tam_dung"])

    def test_claude_chua_dang_nhap_khong_bat_duoc(self):
        with mock.patch.object(claude_web, "da_dang_nhap", lambda: False), mock.patch.object(claude_web, "CONFIG_FILE", self.tmp / "claudeweb.json"):
            self.assertEqual(self.loi(R.bat_tat_claude, CapNhatWebChat(enabled=True)).status_code, 409)


DE_XUAT = ("```json\n[{\"chu_de\": \"Page chia sẻ văn hoá và kiến thức cà phê phố cổ Hà Nội\", \"doi_tuong\": \"Người trẻ yêu cà phê\", "
           "\"giong_van\": \"Ấm áp, gần gũi\", \"tru_cot\": [\"Quán xưa\", \"Pha chế\", \"Hạt cà phê\", \"Người làm nghề\"]}]\n```")


class NhapFacebookTest(DbTam):
    def nhap(self, ids=("a1b2c3d4e5f6",), de_xuat=True, goi_y=""):
        return nhap_facebook.nhap([{"id": i, "goi_y": goi_y} for i in ids], de_xuat)

    def chay_de_xuat(self, text=DE_XUAT):
        with mock.patch.object(claude_web, "ask", return_value=(text, "https://claude.ai/chat/dx")) as hoi:
            self.chay_hang(sx._hang_chu)
        return hoi

    def test_nguon_chi_lay_page_facebook_khong_lay_ca_nhan_hay_youtube_va_khong_lo_link(self):
        d = nhap_facebook.ds_nguon()
        self.assertTrue(d["dang_nhap"])
        self.assertEqual([m["ten"] for m in d["muc"]], ["Quán Cà Phê Phố Cổ", "Page Hai"])      # ưu tiên tên thật của page (ten_kenh)
        self.assertTrue(all(set(m) == {"id", "ten", "co_logo", "trang_id"} for m in d["muc"]))

    def test_chua_dang_nhap_facebook_thi_khong_nhap_duoc(self):
        self.fb["dang_nhap"] = False
        self.assertFalse(nhap_facebook.ds_nguon()["dang_nhap"])
        self.assertIn("Đăng nhập", nhap_facebook.ds_nguon()["chu_thich"])
        with self.assertRaises(HTTPException) as ctx:
            self.nhap()
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(len(dl.ds_trang()), 1)                                     # chỉ có Page tạo sẵn ở setUp

    def test_nhap_tao_page_lien_ket_va_ai_de_xuat_chu_de(self):
        r = self.nhap(goi_y="Quán ở phố cổ, bán cà phê trứng")
        self.assertEqual((len(r["da_tao"]), r["de_xuat"], r["bo_qua"]), (1, 1, []))
        t = r["da_tao"][0]
        self.assertEqual((t["ten"], t["nen_tang"], t["chu_de"], t["dich_dang_id"]), ("Quán Cà Phê Phố Cổ", "facebook", "", "a1b2c3d4e5f6"))
        self.assertEqual(dl.lay_trang(t["id"])["de_xuat_trang_thai"], "cho")
        hoi = self.chay_de_xuat()
        prompt_da_gui = hoi.call_args.args[0]
        self.assertIn("Quán Cà Phê Phố Cổ", prompt_da_gui)
        self.assertIn("cà phê trứng", prompt_da_gui)
        self.assertIn("KHÔNG xem được trang thật", prompt_da_gui)
        self.assertNotIn("{{", prompt_da_gui)
        t = dl.lay_trang(t["id"])
        self.assertEqual((t["de_xuat_ai"], t["de_xuat_trang_thai"], t["doi_tuong"], t["giong_van"]), (1, "xong", "Người trẻ yêu cà phê", "Ấm áp, gần gũi"))
        self.assertIn("phố cổ Hà Nội", t["chu_de"])
        self.assertIn("Các trụ cột nội dung: Quán xưa; Pha chế; Hạt cà phê; Người làm nghề.", t["chu_de"])
        self.assertEqual(t["ghi_chu"], "Quán ở phố cổ, bán cà phê trứng")             # gợi ý của người dùng giữ nguyên
        self.assertEqual((t["tu_dong_ke_hoach"], t["tu_dong_viet"]), (0, 0))         # mọi công tắc tự động vẫn tắt

    def test_khong_nhap_hai_lan_va_id_la_bi_bo_qua(self):
        self.nhap()
        r = self.nhap(ids=("a1b2c3d4e5f6", "b1b2c3d4e5f6", "khong-co", "c1b2c3d4e5f6", "d1b2c3d4e5f6"))
        self.assertEqual([t["ten"] for t in r["da_tao"]], ["Page Hai"])
        self.assertEqual(len(r["bo_qua"]), 4)                                         # đã có Page, không có, cá nhân, YouTube
        self.assertIn("đã có Page", r["bo_qua"][0]["loi"])
        self.assertEqual(len([t for t in dl.ds_trang() if t["dich_dang_id"]]), 2)

    def test_claude_chua_bat_thi_van_tao_page_nhung_khong_xep_viec_ai(self):
        with mock.patch.object(claude_web, "enabled", lambda: False):
            r = self.nhap()
        self.assertEqual((len(r["da_tao"]), r["de_xuat"]), (1, 0))
        self.assertIn("Chưa bật AI viết chữ", r["de_xuat_ghi_chu"])
        self.assertTrue(sx._hang_chu.empty())
        self.assertEqual(dl.lay_trang(r["da_tao"][0]["id"])["de_xuat_trang_thai"], "")

    def test_khong_nho_ai_khi_tat_de_xuat_ai(self):
        r = self.nhap(de_xuat=False)
        self.assertEqual((len(r["da_tao"]), r["de_xuat"]), (1, 0))
        self.assertTrue(sx._hang_chu.empty())

    def test_chua_co_chu_de_hoac_ai_dang_de_xuat_thi_chua_lap_ke_hoach(self):
        t = self.nhap()["da_tao"][0]
        with self.assertRaises(HTTPException) as ctx:
            sx.xep_ke_hoach(t["id"], "2026-11-06", "tay")                           # AI đang chờ đề xuất
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("đề xuất", ctx.exception.detail)
        dl.dat_de_xuat(t["id"], "")
        with self.assertRaises(HTTPException) as ctx:
            sx.xep_ke_hoach(t["id"], "2026-11-06", "tay")                           # không ai nhập chủ đề
        self.assertIn("chưa có chủ đề", ctx.exception.detail)

    def test_page_nhap_khong_de_xuat_ai_cung_bi_chan_lap_ke_hoach_cho_toi_khi_co_chu_de(self):
        t = self.nhap(de_xuat=False)["da_tao"][0]
        with self.assertRaises(HTTPException) as ctx:
            sx.xep_ke_hoach(t["id"], "2026-11-06", "tay")
        self.assertIn("chưa có chủ đề", ctx.exception.detail)
        dl.sua_trang(t["id"], {"chu_de": "Cà phê phố cổ"})
        self.assertEqual(self.lap_ke_hoach(trang_id=t["id"])["trang_thai"], "xong")

    def test_sau_khi_co_de_xuat_lap_ke_hoach_duoc(self):
        t = self.nhap()["da_tao"][0]
        self.chay_de_xuat()
        self.assertEqual(self.lap_ke_hoach(trang_id=t["id"])["trang_thai"], "xong")
        self.assertIn("phố cổ Hà Nội", sx.soan_ke_hoach(t["id"]))

    def test_de_xuat_sai_dinh_dang_thi_bao_loi_va_de_xuat_lai_duoc(self):
        t = self.nhap()["da_tao"][0]
        self.chay_de_xuat(text="Xin lỗi, tôi không biết Page này làm gì")
        t = dl.lay_trang(t["id"])
        self.assertEqual((t["de_xuat_trang_thai"], t["chu_de"], t["de_xuat_ai"]), ("loi", "", 0))
        self.assertIn("định dạng", t["de_xuat_loi"])
        sx.xep_de_xuat(t["id"], "tay")
        self.chay_de_xuat()
        self.assertEqual(dl.lay_trang(t["id"])["de_xuat_trang_thai"], "xong")

    def test_khong_xep_hai_viec_de_xuat_cung_luc(self):
        t = self.nhap()["da_tao"][0]
        with self.assertRaises(HTTPException) as ctx:
            sx.xep_de_xuat(t["id"], "tay")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_sua_tay_hoac_xac_nhan_thi_bo_co_ai_de_xuat(self):
        a = self.nhap()["da_tao"][0]
        self.chay_de_xuat()
        self.assertEqual(dl.lay_trang(a["id"])["de_xuat_ai"], 1)
        dl.sua_trang(a["id"], {"tu_dong_viet": True})                                # đổi công tắc không tính là đã xem
        self.assertEqual(dl.lay_trang(a["id"])["de_xuat_ai"], 1)
        self.assertEqual(dl.xac_nhan_de_xuat(a["id"])["de_xuat_ai"], 0)
        b = self.nhap(ids=("b1b2c3d4e5f6",))["da_tao"][0]
        self.chay_de_xuat()
        self.assertEqual(dl.sua_trang(b["id"], {"giong_van": "Hài hước"})["de_xuat_ai"], 0)

    def test_huy_viec_de_xuat_dang_cho(self):
        t = self.nhap()["da_tao"][0]
        lc = [x for x in dl.ds_lan_chay(5) if x["loai"] == "de_xuat_trang"][0]
        sx.huy_lan_chay(lc["id"])
        self.assertEqual(dl.lay_trang(t["id"])["de_xuat_trang_thai"], "")

    def test_khoi_dong_lai_danh_dau_de_xuat_do_dang_la_loi(self):
        t = self.nhap()["da_tao"][0]
        dl.don_dep_khoi_dong()
        t = dl.lay_trang(t["id"])
        self.assertEqual(t["de_xuat_trang_thai"], "loi")
        self.assertIn("khởi động lại", t["de_xuat_loi"])

    def test_tu_nhap_mac_dinh_tat_bat_thi_nhap_toi_da_hai_page_moi_lan(self):
        self.fb["dich"] += [{"id": f"e{i}b2c3d4e5f6", "nen_tang": "facebook", "loai": "page", "ten": f"Page {i}"} for i in range(3)]
        self.assertEqual(nhap_facebook.quet_tu_dong(), 0)                           # công tắc tắt
        lich.dat_cai_dat(tu_nhap_fb=True)
        self.assertEqual(nhap_facebook.quet_tu_dong(), 2)
        self.assertEqual(nhap_facebook.quet_tu_dong(), 2)
        self.assertEqual(nhap_facebook.quet_tu_dong(), 1)
        self.assertEqual(nhap_facebook.quet_tu_dong(), 0)                           # đã nhập hết
        self.assertEqual(len([t for t in dl.ds_trang() if t["dich_dang_id"]]), 5)
        self.assertEqual(len([x for x in dl.ds_lan_chay(20) if x["loai"] == "de_xuat_trang"]), 5)

    def test_tu_nhap_cho_claude_va_dang_nhap_facebook(self):
        lich.dat_cai_dat(tu_nhap_fb=True)
        with mock.patch.object(claude_web, "san_sang", lambda: False):
            self.assertEqual(nhap_facebook.quet_tu_dong(), 0)
        self.fb["dang_nhap"] = False
        self.assertEqual(nhap_facebook.quet_tu_dong(), 0)
        self.assertEqual(len([t for t in dl.ds_trang() if t["dich_dang_id"]]), 0)

    def test_page_da_xoa_thi_tu_nhap_khong_tao_lai_nhung_nhap_tay_van_duoc(self):
        lich.dat_cai_dat(tu_nhap_fb=True)
        for _ in range(2):
            nhap_facebook.quet_tu_dong()
        with csdl.ket_noi() as db:
            db.execute("UPDATE lan_chay SET trang_thai = 'huy'")                  # việc đề xuất đang chờ thì Page chưa xoá được (409)
        for t in [t for t in dl.ds_trang() if t["dich_dang_id"]]:
            dl.xoa_trang(t["id"])
        self.assertEqual(nhap_facebook.quet_tu_dong(), 0)
        self.assertEqual(len([t for t in dl.ds_trang() if t["dich_dang_id"]]), 0)
        self.assertEqual(len(self.nhap(ids=("a1b2c3d4e5f6",), de_xuat=False)["da_tao"]), 1)

    def test_lich_quet_tu_nhap_facebook_va_bo_qua_page_chua_co_chu_de(self):
        lich.dat_cai_dat(tu_nhap_fb=True)
        r = lich.quet(datetime(2026, 11, 5, 9, 0))
        self.assertEqual(r["trang_moi"], 2)
        for t in dl.ds_trang():
            if t["dich_dang_id"]:
                dl.sua_trang(t["id"], {"tu_dong_ke_hoach": True, "gio_lap_ke_hoach": "00:00"})
                dl.dat_de_xuat(t["id"], "")                                        # AI không chạy: chủ đề vẫn trống
        self.assertEqual(lich.quet(datetime(2026, 11, 5, 9, 1))["ke_hoach"], 0)

    def test_nang_cap_csdl_phien_ban_1_len_2_giu_du_lieu(self):
        with mock.patch.object(csdl, "DB_FILE", self.tmp / "cu.db"), mock.patch.object(csdl, "_da_khoi_tao", set()):
            with mock.patch.object(csdl, "MIGRATIONS", csdl.MIGRATIONS[:1]):
                with csdl.ket_noi() as db:
                    db.execute("INSERT INTO trang (id, ten, chu_de, tao_luc, sua_luc) VALUES ('p1', 'Cũ', 'Chủ đề cũ', 'x', 'x')")
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            with mock.patch.object(csdl, "_da_khoi_tao", set()):
                t = dl.lay_trang("p1")
                with csdl.ket_noi() as db:
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(csdl.MIGRATIONS))
        self.assertEqual((t["ten"], t["chu_de"], t["dich_dang_id"], t["de_xuat_ai"], t["de_xuat_trang_thai"]), ("Cũ", "Chủ đề cũ", "", 0, ""))

    def test_chi_muc_duy_nhat_chan_hai_page_cung_noi_dang(self):
        dl.tao_trang_tu_noi_dang("a1b2c3d4e5f6", "X")
        with self.assertRaises(HTTPException) as ctx:
            dl.tao_trang_tu_noi_dang("a1b2c3d4e5f6", "Y")
        self.assertEqual(ctx.exception.status_code, 409)
        with csdl.ket_noi() as db, self.assertRaises(Exception):
            db.execute("INSERT INTO trang (id, ten, chu_de, dich_dang_id, tao_luc, sua_luc) VALUES ('zz', 'Z', '', 'a1b2c3d4e5f6', 'x', 'x')")

    def test_route_nguon_nhap_de_xuat_xac_nhan_va_cai_dat(self):
        goi = lambda ham, *a, **k: asyncio.run(ham(*a, **k))
        self.assertEqual(len(goi(R.nguon_facebook)["muc"]), 2)
        r = goi(R.nhap_tu_facebook, NdNhapFacebook(muc=[NdMucNhap(id="a1b2c3d4e5f6", goi_y="Quán cà phê")], de_xuat_ai=True))
        self.assertEqual(len(r["da_tao"]), 1)
        self.chay_de_xuat()
        ma = r["da_tao"][0]["id"]
        self.assertIn("Quán Cà Phê Phố Cổ", goi(R.xem_truoc_de_xuat, ma)["prompt"])
        self.assertEqual(goi(R.xac_nhan_trang, ma)["de_xuat_ai"], 0)
        sx.xep_de_xuat(ma, "tay")                                                    # đề xuất lại
        self.assertEqual(goi(R.tong_quan)["facebook"], {"dang_nhap": True, "tong": 2, "chua_nhap": 1})
        self.assertEqual(goi(R.cai_dat, NdCaiDat(tu_nhap_facebook=True)), {"tam_dung": False, "tu_nhap_facebook": True})
        self.assertEqual(goi(R.cai_dat, NdCaiDat(tam_dung=True)), {"tam_dung": True, "tu_nhap_facebook": True})
        with self.assertRaises(ValidationError):
            NdNhapFacebook(muc=[])
        with self.assertRaises(ValidationError):
            NdMucNhap(id="")


class PromptDeXuatTest(unittest.TestCase):
    def test_doc_de_xuat_noi_tru_cot_vao_chu_de(self):
        kq = pr.doc_de_xuat(DE_XUAT)
        self.assertEqual((kq["doi_tuong"], kq["giong_van"]), ("Người trẻ yêu cà phê", "Ấm áp, gần gũi"))
        self.assertTrue(kq["chu_de"].endswith("Các trụ cột nội dung: Quán xưa; Pha chế; Hạt cà phê; Người làm nghề."))
        self.assertLessEqual(len(kq["chu_de"]), 1000)

    def test_doc_de_xuat_tu_choi_chu_de_ngan_hoac_sai_dinh_dang(self):
        for text in ("", "không có json", '[{"chu_de": "ngắn"}]', "[]", '[{"giong_van": "x"}]', "[1, 2]"):
            self.assertIsNone(pr.doc_de_xuat(text), text)

    def test_doc_de_xuat_khong_co_tru_cot_van_duoc(self):
        kq = pr.doc_de_xuat('[{"chu_de": "Page bán đồ gia dụng thông minh cho căn hộ nhỏ", "doi_tuong": "", "giong_van": ""}]')
        self.assertEqual(kq["chu_de"], "Page bán đồ gia dụng thông minh cho căn hộ nhỏ")


class DuPhongChatGPTTest(DbTam):
    """Claude hết lượt (hoặc đang nghỉ) thì tự chuyển sang ChatGPT nếu đã bật; chỉ chuyển khi HẾT LƯỢT."""

    def setUp(self):
        super().setUp()
        self.lap_ke_hoach()                                                    # kế hoạch lập bằng Claude (ChatGPT chưa bật ở bước này)
        self.bai = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]
        for p in (mock.patch.object(chatgpt_web, "enabled", lambda: True), mock.patch.object(chatgpt_web, "da_dang_nhap", lambda: True),
                  mock.patch.object(chatgpt_web, "san_sang", lambda: True), mock.patch.object(sx, "nguon_anh", lambda: [])):
            p.start()
            self.addCleanup(p.stop)

    def viet(self, claude, chatgpt, nguon="tay"):
        """Viết bài D1-B1 với hai AI giả (`claude`/`chatgpt` là mock.Mock đã cài side_effect/return_value). Trả (lan_chay, bài)."""
        with mock.patch.object(claude_web, "ask", claude), mock.patch.object(chatgpt_web, "ask", chatgpt):
            lc = sx.xep_viet_bai(self.bai["id"], nguon)
            self.chay_hang(sx._hang_chu)
        return dl.lay_lan_chay(lc["id"]), dl.lay_bai(self.bai["id"])

    def test_claude_het_luot_thi_chatgpt_viet_va_ghi_nhan_ai(self):
        claude = mock.Mock(side_effect=claude_web.ClaudeHetHanMuc("hết lượt"))
        chatgpt = mock.Mock(return_value=(BAI_VIET, "https://chatgpt.com/c/abc"))
        lc, b = self.viet(claude, chatgpt)
        self.assertEqual(lc["trang_thai"], "xong")
        self.assertIn("ChatGPT", lc["thong_bao"])
        self.assertEqual((b["trang_thai"], b["ai_viet"], b["chat_url"]), ("da_viet", "chatgpt", "https://chatgpt.com/c/abc"))
        claude.assert_called_once()
        chatgpt.assert_called_once()
        self.assertEqual(chatgpt.call_args.args[0], claude.call_args.args[0])      # cùng prompt

    def test_claude_dang_nghi_thi_di_thang_chatgpt_khong_goi_claude(self):
        claude, chatgpt = mock.Mock(), mock.Mock(return_value=(BAI_VIET, ""))
        with mock.patch.object(claude_web, "con_nghi_giay", lambda: 1800):
            _, b = self.viet(claude, chatgpt)
        claude.assert_not_called()
        self.assertEqual((b["trang_thai"], b["ai_viet"]), ("da_viet", "chatgpt"))

    def test_claude_binh_thuong_thi_khong_dung_chatgpt(self):
        claude, chatgpt = mock.Mock(return_value=(BAI_VIET, "https://claude.ai/chat/x")), mock.Mock()
        _, b = self.viet(claude, chatgpt)
        chatgpt.assert_not_called()
        self.assertEqual(b["ai_viet"], "claude")

    def test_loi_khac_cua_claude_khong_tu_chuyen_ai(self):
        claude, chatgpt = mock.Mock(side_effect=claude_web.ClaudeWebError("bị xác minh Cloudflare")), mock.Mock()
        lc, b = self.viet(claude, chatgpt)
        chatgpt.assert_not_called()
        self.assertEqual((lc["trang_thai"], b["trang_thai"]), ("loi", "loi"))
        self.assertIn("Cloudflare", b["loi"])

    def test_chi_bat_chatgpt_thi_dung_chatgpt(self):
        claude, chatgpt = mock.Mock(), mock.Mock(return_value=(BAI_VIET, ""))
        with mock.patch.object(claude_web, "enabled", lambda: False):
            _, b = self.viet(claude, chatgpt)
        claude.assert_not_called()
        self.assertEqual(b["ai_viet"], "chatgpt")

    def test_ca_hai_het_luot_thi_cho_thu_lai_khong_tinh_lan_loi_va_noi_ro(self):
        claude = mock.Mock(side_effect=claude_web.ClaudeHetHanMuc("hết lượt"))
        chatgpt = mock.Mock(side_effect=chatgpt_web.ChatGPTHetHanMuc("hết lượt"))
        lc, b = self.viet(claude, chatgpt, nguon="lich")
        self.assertEqual(lc["trang_thai"], "loi")
        self.assertIn("Claude và ChatGPT đều hết lượt", lc["thong_bao"])
        self.assertEqual((b["trang_thai"], b["so_lan_loi"]), ("chua_viet", 0))
        self.assertTrue(b["thu_lai_luc"])

    def test_claude_het_luot_ma_chua_bat_chatgpt_thi_goi_y_bat_du_phong(self):
        claude = mock.Mock(side_effect=claude_web.ClaudeHetHanMuc("hết lượt"))
        with mock.patch.object(chatgpt_web, "enabled", lambda: False):
            lc, _ = self.viet(claude, mock.Mock())
        self.assertIn("Bật ChatGPT dự phòng", lc["thong_bao"])

    def test_ke_hoach_va_de_xuat_page_cung_chuyen_sang_chatgpt(self):
        claude = mock.Mock(side_effect=claude_web.ClaudeHetHanMuc("hết lượt"))
        chatgpt = mock.Mock(return_value=(tra_loi_ke_hoach(), "https://chatgpt.com/c/kh"))
        with mock.patch.object(claude_web, "ask", claude), mock.patch.object(chatgpt_web, "ask", chatgpt):
            sx.xep_ke_hoach(self.trang["id"], "2026-11-09", "tay")
            self.chay_hang(sx._hang_chu)
        k = [x for x in dl.ds_ke_hoach(self.trang["id"]) if x["bat_dau"] == "2026-11-09"][0]
        self.assertEqual((k["trang_thai"], k["ai"]), ("xong", "chatgpt"))
        dx = mock.Mock(return_value=(DE_XUAT, ""))
        t = dl.tao_trang_tu_noi_dang("a1b2c3d4e5f6", "Quán Cà Phê Phố Cổ")
        with mock.patch.object(claude_web, "ask", claude), mock.patch.object(chatgpt_web, "ask", dx):
            sx.xep_de_xuat(t["id"], "tay")
            self.chay_hang(sx._hang_chu)
        self.assertEqual(dl.lay_trang(t["id"])["de_xuat_trang_thai"], "xong")

    def test_lich_van_chay_khi_chi_chatgpt_san_sang(self):
        dl.sua_trang(self.trang["id"], {"tu_dong_viet": True, "viet_truoc_phut": 60})
        with mock.patch.object(claude_web, "enabled", lambda: False), mock.patch.object(claude_web, "ask") as claude, \
             mock.patch.object(chatgpt_web, "ask", return_value=(BAI_VIET, "")):
            self.assertTrue(sx.ai_chu_san_sang())
            self.assertEqual(lich.quet(datetime(2026, 11, 6, 6, 0))["viet_bai"], 1)
            self.chay_hang(sx._hang_chu)
        claude.assert_not_called()
        self.assertEqual(dl.lay_bai(self.bai["id"])["ai_viet"], "chatgpt")

    def test_khong_co_ai_chu_nao_thi_409(self):
        with mock.patch.object(claude_web, "enabled", lambda: False), mock.patch.object(chatgpt_web, "enabled", lambda: False):
            self.assertFalse(sx.co_ai_chu())
            with self.assertRaises(HTTPException) as ctx:
                sx.xep_viet_bai(self.bai["id"], "tay")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_route_chatgpt_va_tong_quan(self):
        goi = lambda ham, *a, **k: asyncio.run(ham(*a, **k))
        self.assertEqual(goi(R.tong_quan)["chatgpt"]["label"], "ChatGPT")
        self.assertEqual(goi(R.trang_thai_chatgpt)["label"], "ChatGPT")
        with mock.patch.object(chatgpt_web, "da_dang_nhap", lambda: False):
            with self.assertRaises(HTTPException) as ctx:
                goi(R.bat_tat_chatgpt, CapNhatWebChat(enabled=True))
        self.assertEqual(ctx.exception.status_code, 409)


class _KhongLayDauXacMinh(unittest.TestCase):
    """Dấu "đang chờ xác minh Cloudflare" (cho_xac_minh) nằm trong bộ nhớ của module: mỗi test một dấu mới, để test gặp xác minh không làm
    các lượt hỏi của test sau báo lỗi ngay."""

    def setUp(self):
        for p in (mock.patch.object(chatgpt_web, "_xac_minh", cho_xac_minh.ChoXacMinh("chatgpt")),
                  mock.patch.object(claude_web, "_xac_minh", cho_xac_minh.ChoXacMinh("claude"))):
            p.start()
            self.addCleanup(p.stop)


class ChatGPTWebTest(_KhongLayDauXacMinh):
    def test_trang_thai_khong_lo_gia_tri_nhay_cam_va_mac_dinh_tat(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(chatgpt_web, "CONFIG_FILE", Path(t) / "g.json"):
            st = chatgpt_web.status()
            self.assertFalse(chatgpt_web.san_sang())
        self.assertEqual(set(st), {"label", "enabled", "van_ban", "logged_in_at", "browser", "login", "last", "nghi_giay", "xac_minh"})
        self.assertFalse(st["enabled"])
        self.assertFalse(st["van_ban"])

    def test_san_sang_can_dang_nhap_bat_va_khong_dang_nghi(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(chatgpt_web, "CONFIG_FILE", Path(t) / "g.json"):
            chatgpt_web._update_config(enabled=True, logged_in_at="2026-11-05T10:00:00")
            self.assertTrue(chatgpt_web.san_sang())
            with mock.patch.object(chatgpt_web, "_het_han_muc_den", __import__("time").time() + 600):
                self.assertFalse(chatgpt_web.san_sang())
                self.assertGreater(chatgpt_web.con_nghi_giay(), 0)

    def test_van_ban_switch_is_independent_of_the_fallback_switch(self):
        """Công tắc "dịch và viết nội dung" (AI dịch, 09/11/2026: thay DeepSeek cho mọi việc văn bản) độc lập với "dùng làm dự phòng"
        (tab Nội dung)."""
        with tempfile.TemporaryDirectory() as t, mock.patch.object(chatgpt_web, "CONFIG_FILE", Path(t) / "g.json"):
            self.assertFalse(chatgpt_web.van_ban_enabled())
            with self.assertRaises(HTTPException) as cm:                    # chưa đăng nhập thì không bật được
                chatgpt_web.set_van_ban(True)
            self.assertEqual(cm.exception.status_code, 409)

            chatgpt_web._update_config(logged_in_at="2026-11-05T10:00:00")
            st = chatgpt_web.set_van_ban(True)
            self.assertTrue(st["van_ban"])
            self.assertFalse(st["enabled"])                                # bật van_ban không tự bật công tắc dự phòng
            self.assertTrue(chatgpt_web.van_ban_san_sang())

            chatgpt_web.set_enabled(True)
            self.assertTrue(chatgpt_web.van_ban_enabled())                 # bật công tắc kia không tắt van_ban
            chatgpt_web.set_van_ban(False)
            self.assertTrue(chatgpt_web.enabled())                        # tắt van_ban không tắt công tắc dự phòng
            self.assertFalse(chatgpt_web.van_ban_san_sang())

    def test_chat_an_danh_khong_tinh_la_da_dang_nhap(self):
        self.assertTrue(chatgpt_web._can_dang_nhap({"input": True, "path": "/", "anonymous": True}))
        self.assertTrue(chatgpt_web._can_dang_nhap({"path": "/auth/login"}))
        self.assertFalse(chatgpt_web._can_dang_nhap({"input": True, "path": "/", "anonymous": False}))

    def test_cho_o_chat_bao_chua_dang_nhap_khi_con_nut_dang_nhap(self):
        with mock.patch.object(chatgpt_web, "_state", return_value={"input": True, "path": "/", "anonymous": True}):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as ctx:
                chatgpt_web._cho_o_chat(None, None, "", 5)
        self.assertIn("Chưa đăng nhập ChatGPT", str(ctx.exception))

    def test_cho_o_chat_ok_khi_da_dang_nhap(self):
        with mock.patch.object(chatgpt_web, "_state", return_value={"input": True, "path": "/", "anonymous": False}):
            self.assertTrue(chatgpt_web._cho_o_chat(None, None, "", 5)["input"])

    def test_bi_xac_minh_cloudflare_bao_dung_nguyen_nhan_va_goi_ten_chatgpt(self):
        st = {"input": False, "path": "/api/challenge_redirect", "title": "Just a moment..."}
        with mock.patch.object(chatgpt_web, "_state", return_value=st), mock.patch.object(claude_web, "THU_THACH_CHO", 0):
            with self.assertRaises(chatgpt_web.ChatGPTWebError) as ctx:
                chatgpt_web._cho_o_chat(None, None, "", 5)
        self.assertIn("chatgpt.com", str(ctx.exception))
        self.assertIn("không giả", str(ctx.exception))

    def test_script_dung_bo_chon_chatgpt_khong_phai_cua_claude(self):
        s = chatgpt_web._script(claude_web._STATE_SCRIPT, "ref-abc")
        self.assertIn("data-message-author-role", s)
        self.assertIn("prompt-textarea", s)
        self.assertNotIn("font-claude", s)
        for ph in ("__INPUT__", "__MESSAGES__", "__MESSAGE__", "__STREAMING__", "__NONCE__"):
            self.assertNotIn(ph, s)

    def test_mau_nhan_ra_cau_hoi_het_luot_cua_chatgpt(self):
        import re
        m = re.search(r"const limitRe = /(.+)/i;", claude_web._STATE_SCRIPT)
        re_limit = re.compile(m.group(1), re.IGNORECASE)
        for cau in ("You've reached our limit of messages per hour.", "You've hit the Free plan limit for GPT-5.", "Too many requests in 1 hour. Try again later.",
                    "You've reached your usage limit", "Claude usage limit reached"):
            self.assertTrue(re_limit.search(cau), cau)
        self.assertFalse(re_limit.search("Chào bạn, hôm nay bạn muốn viết gì?"))


class DangBaiTest(DbTam):
    """Đăng bài lên Facebook: bộ đăng thật (`dang_trinh_duyet.dang_bai_anh`) được giả lập, KHÔNG có gì được đăng. Kiểm các lớp chặn."""

    def setUp(self):
        super().setUp()
        t = dl.tao_trang_tu_noi_dang("a1b2c3d4e5f6", "Quán Cà Phê Phố Cổ")
        dl.sua_trang(t["id"], {"chu_de": "Cà phê phố cổ"})
        self.page = dl.lay_trang(t["id"])
        self.lap_ke_hoach(trang_id=t["id"])
        self.bai = dl.ds_bai(trang_id=t["id"])["bai"][0]               # D1-B1, đăng dự kiến 2026-11-06 07:00
        self.noi_dung = pr.doc_bai_viet(BAI_VIET)["noi_dung"]
        dl.sua_bai(self.bai["id"], {"noi_dung": self.noi_dung})
        self.goi = []

    def them_anh(self, bai_id=None):
        bai_id = bai_id or self.bai["id"]
        dst, rel, so = dl.duong_dan_anh_moi(bai_id)
        dst.write_bytes(ANH_GIA)
        dl.luu_anh(bai_id, rel, so, "gemini")
        return dst

    def san_sang(self, duyet=True):
        self.anh = self.them_anh()
        if duyet:
            dl.doi_trang_thai(self.bai["id"], "da_duyet")

    def chay(self, kieu, chay_thu=False, bai_id=None, nguon="tay", cho_chua_duyet=False):
        """Xếp rồi chạy việc đăng. `kieu`: ok | chay_thu | loi_truoc (lỗi trước khi bấm Đăng) | loi_sau (đã bấm Đăng rồi báo lỗi)."""
        def gia(dich_id, anh, noi_dung, chay_thu=False, buoc=None, giu=None, chup_thu=None):
            self.goi.append({"dich_id": dich_id, "anh": anh, "noi_dung": noi_dung, "chay_thu": chay_thu, "chup": chup_thu})
            if kieu == "chay_thu":
                chup_thu.write_bytes(b"\x89PNG")
                raise dang_ngoai.DangChayThu("Đã tới nút Đăng của Facebook, chưa bấm.")
            if kieu == "ok":
                buoc(dang_ngoai.BUOC_DA_BAM + ", đang chờ Facebook đăng xong...")
                return ""
            if kieu == "loi_truoc":
                raise dang_ngoai.DangLoi("Không mở được trình soạn bài của Facebook.")
            if kieu == "loi_sau":
                buoc(dang_ngoai.BUOC_DA_BAM + ", đang chờ Facebook đăng xong...")
                raise dang_ngoai.DangLoi("Đã bấm Đăng nhưng chưa thấy Facebook xác nhận bài đã lên.")
        with mock.patch.object(dang_ngoai, "dang_bai_anh", side_effect=gia):
            lc = dang_bai.xep_dang(bai_id or self.bai["id"], chay_thu, nguon, cho_chua_duyet)
            self.chay_hang(sx._hang_dang)
        return dl.lay_lan_chay(lc["id"]), dl.lay_bai(bai_id or self.bai["id"])

    def chan(self, **kw):
        with self.assertRaises(HTTPException) as ctx:
            dang_bai.xep_dang(kw.pop("bai_id", self.bai["id"]), kw.pop("chay_thu", False), **kw)
        self.assertEqual(ctx.exception.status_code, 409)
        return ctx.exception.detail

    # ---- các lớp chặn
    def test_chua_duyet_thi_khong_dang_that_nhung_duoc_chay_thu(self):
        self.san_sang(duyet=False)
        self.assertIn("ĐÃ DUYỆT", self.chan())
        self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], "")         # bị chặn thì không để lại dấu
        lc, b = self.chay("chay_thu", chay_thu=True)
        self.assertEqual((lc["trang_thai"], b["dang_trang_thai"], b["trang_thai"]), ("xong", "chay_thu", "da_viet"))

    def test_chua_co_anh_hoac_noi_dung_hoac_page_chua_lien_ket_thi_chan(self):
        dl.doi_trang_thai(self.bai["id"], "da_duyet")
        self.assertIn("chưa có ảnh", self.chan().lower())
        self.them_anh()
        self.lap_ke_hoach(trang_id=self.trang["id"])                                    # Page KHÔNG liên kết Facebook cũng có kế hoạch
        khong_lk = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]
        dl.sua_bai(khong_lk["id"], {"noi_dung": self.noi_dung})
        self.them_anh(khong_lk["id"])
        dl.doi_trang_thai(khong_lk["id"], "da_duyet")
        self.assertIn("chưa liên kết", self.chan(bai_id=khong_lk["id"]))
        trong = dl.ds_bai(trang_id=self.page["id"])["bai"][1]
        self.assertIn("chưa có nội dung", self.chan(bai_id=trong["id"], chay_thu=True).lower())

    def test_facebook_chua_dang_nhap_hoac_noi_dang_da_xoa_thi_chan_va_tra_bai_ve_trang_thai_cu(self):
        self.san_sang()
        self.fb["dang_nhap"] = False
        self.assertIn("Chưa đăng nhập Facebook", self.chan())
        self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], "")
        self.fb["dang_nhap"] = True
        self.fb["dich"] = [x for x in self.fb["dich"] if x["id"] != "a1b2c3d4e5f6"]
        self.assertIn("không còn trong mục Nơi đăng", self.chan())
        self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], "")

    def test_bai_con_dau_noi_bo_khong_bao_gio_duoc_dang(self):
        """Lỗi thật 05/11/2026: bài lên Facebook kèm dòng @@@BAI_VIET@@@. Dù bộ đọc có sót, chốt chặn này không cho đăng (cả chạy thử)."""
        self.san_sang()
        dl.sua_bai(self.bai["id"], {"noi_dung": "@@@BAI_VIET@@@\n" + self.noi_dung})
        self.assertIn("@@@", self.chan())
        self.assertIn("@@@", self.chan(chay_thu=True))
        self.assertEqual(self.goi, [])                                                  # bộ đăng không hề được gọi
        dl.sua_bai(self.bai["id"], {"noi_dung": self.noi_dung})                          # người dùng xoá dòng đó thì đăng được
        lc, b = self.chay("ok")
        self.assertEqual(b["trang_thai"], "da_dang")

    def test_bai_bo_qua_hoac_dang_viet_khong_dang_duoc(self):
        self.san_sang()
        dl.doi_trang_thai(self.bai["id"], "bo_qua")
        self.chan()
        self.chan(chay_thu=True)

    # ---- chạy thử
    def test_chay_thu_dung_truoc_nut_dang_chup_man_hinh_va_mo_khoa_tu_dang(self):
        self.san_sang()
        self.assertFalse(dl.lay_trang(self.page["id"])["chay_thu_luc"])
        lc, b = self.chay("chay_thu", chay_thu=True)
        self.assertEqual((b["trang_thai"], b["dang_trang_thai"], b["dang_luc"]), ("da_duyet", "chay_thu", ""))     # CHƯA đăng
        self.assertIn("CHƯA đăng", b["dang_buoc"])
        self.assertTrue(dl.lay_trang(self.page["id"])["chay_thu_luc"])
        self.assertTrue(self.goi[0]["chay_thu"])
        self.assertEqual(self.goi[0]["chup"].name, "chay_thu.png")
        self.assertEqual(dl.duong_dan_chay_thu(self.bai["id"]).read_bytes(), b"\x89PNG")

    # ---- đăng thật
    def test_dang_that_bai_da_duyet_ghi_da_dang_va_dung_tham_so(self):
        self.san_sang()
        lc, b = self.chay("ok")
        self.assertEqual((lc["trang_thai"], lc["thong_bao"]), ("xong", "Đã đăng lên Facebook."))
        self.assertEqual((b["trang_thai"], b["dang_trang_thai"]), ("da_dang", "da_dang"))
        self.assertTrue(b["dang_luc"])
        g = self.goi[0]
        self.assertEqual((g["dich_dang_id"] if "dich_dang_id" in g else g["dich_id"], g["noi_dung"], g["chay_thu"]), ("a1b2c3d4e5f6", self.noi_dung, False))
        self.assertEqual(g["anh"], [str(self.anh)])
        self.chan()                                                                     # đã đăng rồi thì không đăng lại
        self.chan(chay_thu=True)

    def test_loi_truoc_khi_bam_dang_ghi_loi_cho_nguoi_dung_bam_lai_khong_tu_thu_lai(self):
        self.san_sang()
        lc, b = self.chay("loi_truoc")
        self.assertEqual((lc["trang_thai"], b["dang_trang_thai"], b["trang_thai"]), ("loi", "loi", "da_duyet"))
        self.assertIn("trình soạn bài", b["dang_loi"])
        lc, b = self.chay("ok")                                                         # người dùng bấm lại: đăng được
        self.assertEqual(b["dang_trang_thai"], "da_dang")

    def test_da_bam_dang_roi_bao_loi_thi_khong_bao_gio_cho_dang_lai_cho_toi_khi_nguoi_dung_xac_nhan(self):
        self.san_sang()
        lc, b = self.chay("loi_sau")
        self.assertEqual((lc["trang_thai"], b["dang_trang_thai"], b["trang_thai"]), ("loi", "da_bam", "da_duyet"))
        self.assertIn("chưa thấy Facebook xác nhận", b["dang_loi"])
        self.assertIn("kiểm tra Facebook", self.chan())
        self.assertIn("kiểm tra Facebook", self.chan(chay_thu=True))
        dl.sua_trang(self.page["id"], {"ghi_chu": "x"})
        self.assertEqual(lich.quet(datetime(2026, 11, 6, 7, 5))["dang"], 0)            # lịch cũng không đụng tới
        b = dl.xac_nhan_dang(self.bai["id"], da_len=False)                              # xem Facebook: chưa lên
        self.assertEqual(b["dang_trang_thai"], "")
        _, b = self.chay("ok")
        self.assertEqual(b["trang_thai"], "da_dang")

    def test_xac_nhan_da_len_danh_dau_da_dang(self):
        self.san_sang()
        self.chay("loi_sau")
        b = dl.xac_nhan_dang(self.bai["id"], da_len=True)
        self.assertEqual((b["trang_thai"], b["dang_trang_thai"]), ("da_dang", "da_dang"))
        with self.assertRaises(HTTPException) as ctx:
            dl.xac_nhan_dang(self.bai["id"], da_len=True)                               # không còn ở dấu da_bam
        self.assertEqual(ctx.exception.status_code, 409)

    def test_dang_hai_lan_cung_luc_chi_xep_mot(self):
        self.san_sang()
        dang_bai.xep_dang(self.bai["id"], False)
        self.assertIn("đang được đăng", self.chan())

    def test_huy_khi_con_cho_tra_bai_ve_trang_thai_cu(self):
        self.san_sang()
        lc = dang_bai.xep_dang(self.bai["id"], False)
        sx.huy_lan_chay(lc["id"])
        self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], "")
        with mock.patch.object(dang_ngoai, "dang_bai_anh") as bo_dang:
            self.chay_hang(sx._hang_dang)                                               # việc đã huỷ không được chạy
        bo_dang.assert_not_called()

    def test_khoi_dong_lai_giua_luc_dang_that_la_da_bam_con_chay_thu_va_cho_ve_trong(self):
        self.san_sang()
        for trang_thai, chay_thu, mong_doi in (("dang", 0, "da_bam"), ("dang", 1, ""), ("cho", 0, "")):
            with csdl.ket_noi() as db:
                db.execute("UPDATE bai SET dang_trang_thai = ?, dang_chay_thu = ? WHERE id = ?", (trang_thai, chay_thu, self.bai["id"]))
            dl.don_dep_khoi_dong()
            self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], mong_doi, (trang_thai, chay_thu))

    def test_loi_ngoai_du_kien_cua_bo_dang_duoc_ghi_ro(self):
        self.san_sang()
        with mock.patch.object(dang_ngoai, "dang_bai_anh", side_effect=RuntimeError("hỏng")):
            dang_bai.xep_dang(self.bai["id"], False)
            self.chay_hang(sx._hang_dang)
        b = dl.lay_bai(self.bai["id"])
        self.assertEqual(b["dang_trang_thai"], "loi")
        self.assertIn("RuntimeError", b["dang_loi"])

    def test_file_anh_bi_xoa_thi_bao_loi_khong_mo_trinh_duyet(self):
        self.san_sang()
        self.anh.unlink()
        with mock.patch.object(dang_ngoai, "dang_bai_anh") as bo_dang:
            dang_bai.xep_dang(self.bai["id"], False)
            self.chay_hang(sx._hang_dang)
        bo_dang.assert_not_called()
        self.assertIn("Không còn file ảnh", dl.lay_bai(self.bai["id"])["dang_loi"])

    # ---- công tắc của Page
    def test_bat_tu_dang_can_page_lien_ket_va_da_chay_thu(self):
        with self.assertRaises(HTTPException) as ctx:
            dl.sua_trang(self.trang["id"], {"tu_dang": True})                           # Page không liên kết Facebook
        self.assertIn("chưa liên kết", ctx.exception.detail)
        with self.assertRaises(HTTPException) as ctx:
            dl.sua_trang(self.page["id"], {"tu_dang": True})                            # liên kết rồi nhưng chưa chạy thử
        self.assertIn("chạy thử", ctx.exception.detail)
        self.san_sang()
        self.chay("chay_thu", chay_thu=True)
        self.assertEqual(dl.sua_trang(self.page["id"], {"tu_dang": True})["tu_dang"], 1)

    def test_cong_tac_ca_bai_chua_duyet_chi_khi_tu_dang_bat_va_tat_theo(self):
        self.san_sang()
        self.chay("chay_thu", chay_thu=True)
        with self.assertRaises(HTTPException):
            dl.sua_trang(self.page["id"], {"tu_dang_khong_duyet": True})                # Tự đăng chưa bật
        dl.sua_trang(self.page["id"], {"tu_dang": True})
        self.assertEqual(dl.sua_trang(self.page["id"], {"tu_dang_khong_duyet": True})["tu_dang_khong_duyet"], 1)
        p = dl.sua_trang(self.page["id"], {"tu_dang": False})
        self.assertEqual((p["tu_dang"], p["tu_dang_khong_duyet"]), (0, 0))              # tắt Tự đăng thì "cả bài chưa duyệt" tắt theo

    def test_mac_dinh_moi_cong_tac_dang_deu_tat(self):
        for t in (self.trang, self.page):
            t = dl.lay_trang(t["id"])
            self.assertEqual((t["tu_dang"], t["tu_dang_khong_duyet"]), (0, 0))

    # ---- lịch tự đăng
    def bat_tu_dang(self, khong_duyet=False):
        self.san_sang()
        self.chay("chay_thu", chay_thu=True)
        dl.sua_trang(self.page["id"], {"tu_dang": True})
        if khong_duyet:
            dl.sua_trang(self.page["id"], {"tu_dang_khong_duyet": True})

    def quet_dang(self, gio):
        with mock.patch.object(dang_ngoai, "dang_bai_anh", side_effect=lambda *a, **k: (k["buoc"](dang_ngoai.BUOC_DA_BAM + "..."), "")[1]):
            n = lich.quet(gio)["dang"]
            self.chay_hang(sx._hang_dang)
        return n

    def test_lich_chi_dang_bai_da_duyet_dung_gio(self):
        self.bat_tu_dang()
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 6, 59)), 0)               # chưa tới giờ 07:00
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 0)), 1)
        self.assertEqual(dl.lay_bai(self.bai["id"])["trang_thai"], "da_dang")
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 1)), 0)                # không đăng lại

    def test_lich_khong_dang_bai_chua_duyet_neu_khong_bat_cong_tac_nguy_hiem(self):
        self.bat_tu_dang()
        dl.doi_trang_thai(self.bai["id"], "da_viet")                                    # bỏ duyệt
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 5)), 0)
        self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], "chay_thu")

    def test_cong_tac_ca_bai_chua_duyet_cho_phep_lich_dang_bai_da_viet(self):
        self.bat_tu_dang(khong_duyet=True)
        dl.doi_trang_thai(self.bai["id"], "da_viet")
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 5)), 1)
        self.assertEqual(dl.lay_bai(self.bai["id"])["trang_thai"], "da_dang")

    def test_lich_bo_qua_bai_tre_qua_6_gio_va_trang_tu_dang_tat_va_tam_dung(self):
        self.bat_tu_dang()
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 13, 1)), 0)               # trễ hơn 6 giờ
        lich.dat_tam_dung(True)
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 5)), 0)
        lich.dat_tam_dung(False)
        dl.sua_trang(self.page["id"], {"tu_dang": False})
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 5)), 0)

    def test_lich_khong_dang_khi_facebook_chua_dang_nhap_va_khong_tu_thu_lai_sau_loi(self):
        self.bat_tu_dang()
        self.fb["dang_nhap"] = False
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 5)), 0)
        self.fb["dang_nhap"] = True
        with mock.patch.object(dang_ngoai, "dang_bai_anh", side_effect=dang_ngoai.DangLoi("Facebook đổi giao diện")):
            self.assertEqual(lich.quet(datetime(2026, 11, 6, 7, 6))["dang"], 1)
            self.chay_hang(sx._hang_dang)
        self.assertEqual(dl.lay_bai(self.bai["id"])["dang_trang_thai"], "loi")
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 7, 7)), 0)                # lỗi thì KHÔNG tự thử lại

    def test_lich_moi_lan_quet_toi_da_mot_bai(self):
        self.bat_tu_dang()
        b2 = dl.ds_bai(trang_id=self.page["id"])["bai"][1]
        dl.sua_bai(b2["id"], {"noi_dung": self.noi_dung, "gio_du_kien": "2026-11-06T07:30"})
        self.them_anh(b2["id"])
        dl.doi_trang_thai(b2["id"], "da_duyet")
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 8, 0)), 1)
        self.assertEqual(dl.lay_bai(self.bai["id"])["trang_thai"], "da_dang")           # bài tới giờ trước đăng trước
        self.assertEqual(dl.lay_bai(b2["id"])["trang_thai"], "da_duyet")
        self.assertEqual(self.quet_dang(datetime(2026, 11, 6, 8, 1)), 1)
        self.assertEqual(dl.lay_bai(b2["id"])["trang_thai"], "da_dang")

    # ---- API
    def test_route_chay_thu_bat_buoc_noi_ro_va_anh_chup(self):
        goi = lambda ham, *a, **k: asyncio.run(ham(*a, **k))
        with self.assertRaises(ValidationError):
            NdDangBai()                                                                 # không có mặc định: không thể lỡ tay đăng thật
        self.san_sang()
        with mock.patch.object(dang_ngoai, "dang_bai_anh", side_effect=lambda *a, **k: (k["chup_thu"].write_bytes(b"\x89PNG"), (_ for _ in ()).throw(dang_ngoai.DangChayThu("dừng")))[1]):
            r = goi(R.dang_bai_len_facebook, self.bai["id"], NdDangBai(chay_thu=True))
            self.assertEqual(r["trang_thai"], "cho")
            self.chay_hang(sx._hang_dang)
        self.assertEqual(goi(R.anh_chay_thu, self.bai["id"]).media_type, "image/png")
        with self.assertRaises(HTTPException) as ctx:
            goi(R.anh_chay_thu, "khong-co")
        self.assertEqual(ctx.exception.status_code, 404)
        with self.assertRaises(HTTPException) as ctx:
            goi(R.xac_nhan_dang, self.bai["id"], NdXacNhanDang(da_len=True))            # bài đang ở 'chay_thu', không phải 'da_bam'
        self.assertEqual(ctx.exception.status_code, 409)

    def test_cac_cot_dang_co_trong_csdl_va_bai_tra_ve_thong_tin_page(self):
        with csdl.ket_noi() as db:
            cot = {r[1] for r in db.execute("PRAGMA table_info(bai)")}
            cot_trang = {r[1] for r in db.execute("PRAGMA table_info(trang)")}
        self.assertTrue({"dang_trang_thai", "dang_loi", "dang_buoc", "dang_nguon", "dang_chay_thu", "chay_thu_luc"} <= cot)
        self.assertTrue({"tu_dang", "tu_dang_khong_duyet", "chay_thu_luc"} <= cot_trang)
        b = dl.ds_bai(trang_id=self.page["id"])["bai"][0]
        self.assertEqual((b["dich_dang_id"], b["trang_tu_dang"]), ("a1b2c3d4e5f6", 0))


BAI_NGAN = ("@@@BAI_VIET@@@\nThứ Hai: tôi đã dậy sớm... để nhìn đồng hồ rồi ngủ tiếp. Bạn có giống mình không?\n#thuhai #meoluoi\n"
            "@@@PHU_DE@@@\nDậy sớm là chuyện của ngày mai\n"
            "@@@CANH@@@\nChú mèo cam mập đeo kính nằm dài trên giường, mắt lim dim nhìn đồng hồ báo thức.\n@@@HET@@@")


def anh_that(duong_dan, mau=(120, 160, 200)):
    """Ghi một ảnh JPEG THẬT (bộ vẽ phụ đề cần mở được ảnh); các test khác dùng ANH_GIA vì chỉ kiểm kích thước."""
    from PIL import Image
    Image.new("RGB", (480, 600), mau).save(duong_dan, "JPEG")


class DocBaiNganTest(unittest.TestCase):
    def test_doc_du_ba_phan(self):
        kq = pr.doc_bai_ngan(BAI_NGAN)
        self.assertEqual(kq["phu_de"], "Dậy sớm là chuyện của ngày mai")
        self.assertEqual(kq["tieu_de"], kq["phu_de"])
        self.assertEqual(kq["hashtags"], "#thuhai #meoluoi")
        self.assertTrue(kq["noi_dung"].startswith("Thứ Hai:") and kq["noi_dung"].endswith("#thuhai #meoluoi"))
        self.assertIn("mèo cam", kq["canh"])
        self.assertNotIn("@@@", kq["noi_dung"] + kq["phu_de"] + kq["canh"])

    def test_thieu_phan_hoac_chua_xong_la_none(self):
        self.assertIsNone(pr.doc_bai_ngan(BAI_NGAN.replace("@@@PHU_DE@@@\nDậy sớm là chuyện của ngày mai\n", "")))
        self.assertIsNone(pr.doc_bai_ngan(BAI_NGAN.replace("@@@CANH@@@\nChú mèo cam mập đeo kính nằm dài trên giường, mắt lim dim nhìn đồng hồ báo thức.\n", "")))
        self.assertIsNone(pr.doc_bai_ngan(BAI_NGAN.replace("\n@@@HET@@@", "")))                    # chưa có dấu kết thúc
        self.assertIsNone(pr.doc_bai_ngan(""))

    def test_hai_dau_mo_va_dau_thua_khong_lot_vao_ket_qua(self):
        kq = pr.doc_bai_ngan(BAI_NGAN.replace("@@@BAI_VIET@@@\n", "@@@BAI_VIET@@@\n@@@BAI_VIET@@@\n", 1))
        self.assertTrue(kq["noi_dung"].startswith("Thứ Hai:"))
        self.assertEqual(kq["phu_de"], "Dậy sớm là chuyện của ngày mai")

    def test_bo_nhay_kep_quanh_phu_de_va_cat_phu_de_qua_dai(self):
        kq = pr.doc_bai_ngan(BAI_NGAN.replace("Dậy sớm là chuyện của ngày mai", "“Dậy sớm là chuyện của ngày mai”"))
        self.assertEqual(kq["phu_de"], "Dậy sớm là chuyện của ngày mai")
        dai = pr.doc_bai_ngan(BAI_NGAN.replace("Dậy sớm là chuyện của ngày mai", "chữ " * 80))
        self.assertLessEqual(len(dai["phu_de"]), pr.CHU_PHU_DE_TOI_DA)

    def test_khong_lay_loi_dan_cua_prompt_lam_bai(self):
        loi_dan = pr.DINH_DANG["viet_bai_hai"]
        self.assertIsNone(pr.doc_bai_ngan(loi_dan))
        self.assertEqual(pr.doc_bai_ngan(loi_dan + "\n" + BAI_NGAN)["phu_de"], "Dậy sớm là chuyện của ngày mai")

    def test_bai_dai_khong_duoc_coi_la_bai_ngan_va_nguoc_lai(self):
        self.assertIsNone(pr.doc_bai_ngan(BAI_VIET))                 # kiểu dài không có phụ đề và cảnh
        self.assertIsNotNone(pr.doc_bai_viet(BAI_NGAN) or True)      # kiểu dài đọc khung ngắn thì không được làm hỏng chương trình


class AnhPhuDeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.goc = self.tmp / "goc.jpg"
        anh_that(self.goc, (30, 40, 50))

    def ve(self, chu, ten="kq.jpg"):
        kq = anh_phu_de.ve(self.goc, self.tmp / ten, chu)
        return kq, self.tmp / ten

    def test_ve_chu_o_phan_duoi_va_khong_dung_phan_tren(self):
        from PIL import Image, ImageChops
        kq, p = self.ve("Ủa, sao deadline lại đến sớm hơn lương vậy?")
        with Image.open(self.goc) as a, Image.open(p) as b:
            khac = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L").point(lambda v: 255 if v > 20 else 0)
            hop = khac.getbbox()
            self.assertEqual(b.size, a.size)
        self.assertIsNotNone(hop)
        self.assertGreater(hop[1], 600 * 0.55)                       # chữ nằm nửa dưới ảnh, không che phần trên (nhân vật)
        self.assertLessEqual(hop[3], 600 * 0.97)                     # và không tràn mép dưới
        self.assertGreaterEqual(hop[0], 480 * 0.02)
        self.assertLessEqual(hop[2], 480 * 0.98)                     # không tràn mép ngang

    def test_cau_ngan_uu_tien_hai_dong_cau_dai_toi_da_ba_dong(self):
        self.assertLessEqual(self.ve("Dậy sớm là chuyện của ngày mai")[0]["so_dong"], 2)
        kq, _ = self.ve("Tôi không lười, tôi chỉ đang tiết kiệm năng lượng cho những việc thật sự quan trọng như ngủ nướng")
        self.assertLessEqual(kq["so_dong"], anh_phu_de.SO_DONG_TOI_DA)

    def test_font_du_dau_tieng_viet_khong_ra_o_vuong(self):
        from backend.phu_de.services import dot_phu_de
        kq, _ = self.ve("Ừ thì… Ở đây Ư Ơ Ê Ô Ă Â Đ, ẳng ỗ ữ ệ ặ ợ ừ ử")
        duong_dan, _ = dot_phu_de.font_path_cho_chu("Arial", True, "Ừ thì… Ở đây Ư Ơ Ê Ô Ă Â Đ, ẳng ỗ ữ ệ ặ ợ ừ ử")
        self.assertEqual(dot_phu_de.glyph_thieu(duong_dan, "Ừ thì… Ở đây Ư Ơ Ê Ô Ă Â Đ, ẳng ỗ ữ ệ ặ ợ ừ ử"), [])

    def test_loi_ro_rang_khi_trong_qua_dai_hoac_anh_hong(self):
        for chu, mong in (("", "trống"), ("   ", "trống"), ("chữ " * 60, "quá dài")):
            with self.assertRaises(anh_phu_de.LoiPhuDe) as ctx:
                self.ve(chu)
            self.assertIn(mong, str(ctx.exception))
        (self.tmp / "hong.jpg").write_bytes(b"khong phai anh")
        with self.assertRaises(anh_phu_de.LoiPhuDe):
            anh_phu_de.ve(self.tmp / "hong.jpg", self.tmp / "x.jpg", "Có phụ đề")

    def test_ten_anh_goc(self):
        self.assertEqual(anh_phu_de.ten_anh_goc("abc123/3.jpg"), "abc123/3_goc.jpg")
        self.assertEqual(anh_phu_de.ten_anh_goc("3.jpg"), "3_goc.jpg")


class KieuNganHaiTest(DbTam):
    """Kiểu bài NGẮN HÀI HƯỚC: bộ prompt riêng, bài có phụ đề + cảnh, ảnh có nhân vật; AI vẽ luôn phụ đề (mặc định) hoặc AutoReup vẽ."""

    def setUp(self):
        super().setUp()
        dl.sua_trang(self.trang["id"], {"kieu_bai": "ngan_hai", "nhan_vat": "Chú mèo cam mập đeo kính, hay ngáp"})
        self.lap_ke_hoach()
        self.bai = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]
        self.prompts = []

    def viet(self, text=BAI_NGAN):
        with mock.patch.object(claude_web, "ask", return_value=(text, "https://claude.ai/chat/hai")) as hoi:
            sx.xep_viet_bai(self.bai["id"], "tay")
            self.chay_hang(sx._hang_chu)
        self.hoi = hoi
        return dl.lay_bai(self.bai["id"])

    def tao_anh(self, bai_id=None):
        def gem(src, dst, prompt=None, key=None, force_new=False, url=None, rieng=False):
            self.assertIsNone(src)
            self.prompts.append(prompt)
            anh_that(dst)
        with mock.patch.object(gemini_web, "generate_cover", side_effect=gem):
            self.chay_hang(sx._hang_anh)

    def test_mac_dinh_page_dai_va_ai_ve_phu_de(self):
        t = dl.tao_trang({"ten": "Mới", "chu_de": "x"})
        self.assertEqual((t["kieu_bai"], t["phu_de_do"], t["nhan_vat"]), ("dai", "ai", ""))
        with self.assertRaises(HTTPException) as ctx:
            dl.sua_trang(t["id"], {"kieu_bai": "khac"})
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException):
            dl.sua_trang(t["id"], {"phu_de_do": "khac"})
        self.assertEqual(dl.sua_trang(t["id"], {"nhan_vat": "  mèo \n cam  "})["nhan_vat"], "mèo cam")

    def test_ke_hoach_dung_mau_hai_huoc_va_ghi_kieu_theo_ke_hoach(self):
        p = sx.soan_ke_hoach(self.trang["id"])
        self.assertIn("biên kịch hài", p)
        self.assertIn("Chú mèo cam mập đeo kính, hay ngáp", p)
        self.assertIn("HÀI HƯỚC NGẮN", p)
        self.assertNotIn("{{", p)
        self.assertEqual([k["kieu_bai"] for k in dl.ds_ke_hoach(self.trang["id"])], ["ngan_hai"])
        self.assertEqual(self.bai["kieu_bai"], "ngan_hai")
        dl.sua_trang(self.trang["id"], {"kieu_bai": "dai"})                        # đổi kiểu Page sau này không làm đổi bài của kế hoạch cũ
        self.assertEqual(dl.lay_bai(self.bai["id"], day_du=False)["kieu_bai"], "ngan_hai")
        self.assertIn("chuyên gia chiến lược nội dung", sx.soan_ke_hoach(self.trang["id"]))   # kế hoạch MỚI theo kiểu dài

    def test_chua_co_nhan_vat_thi_dan_ai_tu_tao_nhan_vat_gốc(self):
        dl.sua_trang(self.trang["id"], {"nhan_vat": ""})
        self.assertIn("tạo MỘT nhân vật gốc", sx.soan_ke_hoach(self.trang["id"]))

    def test_viet_bai_ngan_luu_chu_phu_de_va_canh_va_tu_tao_anh(self):
        b = self.viet()
        p = self.hoi.call_args.args[0]
        self.assertIn("MỘT bài đăng hài hước NGẮN", p)
        self.assertIn("@@@PHU_DE@@@", p)
        self.assertIn("Chú mèo cam mập đeo kính, hay ngáp", p)
        self.assertEqual((b["trang_thai"], b["phu_de"], b["tieu_de"]), ("da_viet", "Dậy sớm là chuyện của ngày mai", "Dậy sớm là chuyện của ngày mai"))
        self.assertIn("mèo cam", b["canh_anh"])
        self.assertLess(len(b["noi_dung"]), 200)
        self.assertEqual(b["anh_trang_thai"], "dang_tao")                           # viết xong tự xếp việc tạo ảnh

    def test_bai_ngan_ma_ai_tra_khung_kieu_dai_thi_bao_sai_dinh_dang(self):
        b = self.viet(text=BAI_VIET)
        self.assertEqual((b["trang_thai"], b["phu_de"]), ("loi", ""))
        self.assertIn("định dạng", b["loi"])

    def test_ai_ve_phu_de_prompt_yeu_cau_nguyen_van_du_dau_va_khong_ghep_chu(self):
        self.viet()
        self.tao_anh()
        p = self.prompts[0]
        self.assertIn('NGUYÊN VĂN từng chữ: "Dậy sớm là chuyện của ngày mai"', p)
        self.assertIn("ĐỦ DẤU", p)
        self.assertIn("Chú mèo cam mập đeo kính, hay ngáp", p)
        self.assertNotIn("TUYỆT ĐỐI KHÔNG có chữ", p)
        self.assertNotIn("{{", p)
        b = dl.lay_bai(self.bai["id"])
        self.assertEqual(b["anh_trang_thai"], "xong")
        self.assertEqual([a["co_goc"] for a in b["anh"]], [False])                  # ảnh AI vẽ cả chữ: không có bản gốc
        self.assertEqual(list((self.tmp / "anh" / b["id"]).glob("*_goc.jpg")), [])

    def test_autoreup_ve_phu_de_ai_ve_anh_khong_chu_roi_ta_ve_chu(self):
        dl.sua_trang(self.trang["id"], {"phu_de_do": "autoreup"})
        self.viet()
        self.tao_anh()
        p = self.prompts[0]
        self.assertIn("TUYỆT ĐỐI KHÔNG có chữ", p)
        self.assertNotIn("NGUYÊN VĂN", p)
        b = dl.lay_bai(self.bai["id"])
        self.assertEqual([a["co_goc"] for a in b["anh"]], [True])
        thu_muc = self.tmp / "anh" / b["id"]
        from PIL import Image, ImageChops
        with Image.open(thu_muc / "1_goc.jpg") as goc, Image.open(thu_muc / "1.jpg") as kq:
            self.assertIsNotNone(ImageChops.difference(goc.convert("RGB"), kq.convert("RGB")).getbbox())     # ảnh kết quả có chữ, ảnh gốc thì không

    def test_chua_co_phu_de_thi_khong_cho_tao_anh_kieu_ngan(self):
        with self.assertRaises(HTTPException) as ctx:
            sx.xep_anh(self.bai["id"], "tay")
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("phụ đề", ctx.exception.detail)

    def test_ve_lai_phu_de_tao_anh_moi_giu_anh_cu(self):
        dl.sua_trang(self.trang["id"], {"phu_de_do": "autoreup"})
        self.viet()
        self.tao_anh()
        dl.sua_bai(self.bai["id"], {"phu_de": "Ngày mai tính tiếp"})
        b = sx.ve_lai_phu_de(self.bai["id"])
        self.assertEqual([(a["so"], a["chon"], a["co_goc"]) for a in b["anh"]], [(2, 1, True), (1, 0, True)])
        self.assertTrue((self.tmp / "anh" / b["id"] / "2.jpg").is_file())
        self.assertTrue((self.tmp / "anh" / b["id"] / "2_goc.jpg").is_file())

    def test_ve_lai_phu_de_bao_ro_khi_anh_khong_co_ban_goc_hoac_phu_de_hong(self):
        self.viet()
        self.tao_anh()                                                              # chế độ AI vẽ: không có bản gốc
        with self.assertRaises(HTTPException) as ctx:
            sx.ve_lai_phu_de(self.bai["id"])
        self.assertIn("AutoReup vẽ phụ đề", ctx.exception.detail)
        dl.sua_trang(self.trang["id"], {"phu_de_do": "autoreup"})
        sx.xep_anh(self.bai["id"], "tay")
        self.tao_anh()
        dl.sua_bai(self.bai["id"], {"phu_de": ""})
        with self.assertRaises(HTTPException) as ctx:
            sx.ve_lai_phu_de(self.bai["id"])
        self.assertIn("chưa có phụ đề", ctx.exception.detail)
        with self.assertRaises(HTTPException) as ctx:
            dl.sua_bai(self.bai["id"], {"phu_de": "chữ " * 80})
        self.assertEqual(ctx.exception.status_code, 400)

    def test_xoa_anh_xoa_ca_ban_goc(self):
        dl.sua_trang(self.trang["id"], {"phu_de_do": "autoreup"})
        self.viet()
        self.tao_anh()
        b = dl.lay_bai(self.bai["id"])
        dl.xoa_anh(b["id"], b["anh"][0]["id"])
        self.assertEqual(list((self.tmp / "anh" / b["id"]).glob("*.jpg")), [])

    def test_loi_ve_phu_de_trong_luc_tao_anh_duoc_ghi_va_khong_de_file_thua(self):
        dl.sua_trang(self.trang["id"], {"phu_de_do": "autoreup"})
        self.viet()
        with mock.patch.object(anh_phu_de, "ve", side_effect=anh_phu_de.LoiPhuDe("Không tìm thấy font")), \
             mock.patch.object(gemini_web, "generate_cover", side_effect=lambda s, d, **k: anh_that(d)):
            self.chay_hang(sx._hang_anh)
        b = dl.lay_bai(self.bai["id"])
        self.assertEqual(b["anh_trang_thai"], "loi")
        self.assertIn("font", b["anh_loi"])
        self.assertEqual(list((self.tmp / "anh" / b["id"]).glob("*.jpg")), [])

    def test_dang_bai_ngan_dang_dung_chu_ngan_va_anh_da_co_phu_de(self):
        self.viet()
        self.tao_anh()
        dl.doi_trang_thai(self.bai["id"], "da_duyet")
        b = dl.lay_bai(self.bai["id"])
        self.assertLess(len(b["noi_dung"]), 200)
        self.assertEqual(sx.soan_anh(self.bai["id"]).count("NGUYÊN VĂN"), 1)

    def test_route_ve_lai_phu_de_va_truong_moi_cua_page(self):
        goi = lambda ham, *a, **k: asyncio.run(ham(*a, **k))
        t = goi(R.tao_trang, NdTrang(ten="Page hài", chu_de="Hài công sở", kieu_bai="ngan_hai", nhan_vat="Chú gấu trúc", phu_de_do="autoreup"))
        self.assertEqual((t["kieu_bai"], t["nhan_vat"], t["phu_de_do"]), ("ngan_hai", "Chú gấu trúc", "autoreup"))
        with self.assertRaises(ValidationError):
            NdTrang(ten="a", chu_de="b", kieu_bai="la")
        with self.assertRaises(HTTPException) as ctx:
            goi(R.ve_lai_phu_de, self.bai["id"])                                    # bài chưa có ảnh
        self.assertEqual(ctx.exception.status_code, 409)


class RiengTungPageTest(DbTam):
    """Thiết lập RIÊNG TỪNG PAGE của kiểu ngắn hài hước: phong cách hài, prompt ghi đè, ảnh mẫu nhân vật."""

    def setUp(self):
        super().setUp()
        dl.sua_trang(self.trang["id"], {"kieu_bai": "ngan_hai", "nhan_vat": "Chú mèo cam mập đeo kính"})
        self.trang_hai = dl.tao_trang({"ten": "Page khác", "chu_de": "Hài gia đình", "kieu_bai": "ngan_hai"})
        self.lap_ke_hoach()
        self.bai = dl.ds_bai(trang_id=self.trang["id"])["bai"][0]

    @staticmethod
    def png(kich_thuoc=(2000, 1000), mau=(200, 80, 40, 255)):
        from io import BytesIO
        from PIL import Image
        b = BytesIO()
        Image.new("RGBA", kich_thuoc, mau).save(b, "PNG")
        return b.getvalue()

    def viet_xong(self):
        with mock.patch.object(claude_web, "ask", return_value=(BAI_NGAN, "https://claude.ai/chat/hai")):
            sx.xep_viet_bai(self.bai["id"], "tay")
            self.chay_hang(sx._hang_chu)

    # ---- phong cách
    def test_phong_cach_noi_vao_prompt_chu_cua_kieu_ngan_va_khong_thay_bien(self):
        self.assertNotIn("PHONG CÁCH RIÊNG", sx.soan_ke_hoach(self.trang["id"]))
        dl.sua_trang(self.trang["id"], {"phong_cach": "  Châm biếm  nhẹ,\n hay chơi chữ {{TEN_PAGE}} "})
        t = dl.lay_trang(self.trang["id"])
        self.assertEqual(t["phong_cach"], "Châm biếm nhẹ, hay chơi chữ {{TEN_PAGE}}")
        for p in (sx.soan_ke_hoach(self.trang["id"]), sx.soan_viet_bai(self.bai["id"])):
            self.assertIn("PHONG CÁCH RIÊNG CỦA PAGE NÀY", p)
            self.assertIn("Châm biếm nhẹ, hay chơi chữ {{TEN_PAGE}}", p)         # chèn nguyên văn, biến trong chữ người dùng không bị thay
        self.assertNotIn("PHONG CÁCH RIÊNG", sx.soan_ke_hoach(self.trang_hai["id"]))     # Page khác không bị ảnh hưởng

    def test_phong_cach_khong_ap_dung_cho_kieu_dai_va_bi_cat_qua_dai(self):
        t = dl.sua_trang(self.trang["id"], {"phong_cach": "x" * 900})
        self.assertEqual(len(t["phong_cach"]), 400)
        dl.sua_trang(self.trang["id"], {"kieu_bai": "dai", "phong_cach": "Châm biếm"})
        self.assertNotIn("PHONG CÁCH RIÊNG", sx.soan_ke_hoach(self.trang["id"]))

    # ---- prompt riêng từng Page
    def test_prompt_rieng_chi_ap_dung_cho_page_do_va_roi_ve_mau_chung_khi_chua_co(self):
        mau = "Hãy nghĩ ra các tình huống hài cho Page {{TEN_PAGE}} với nhân vật {{NHAN_VAT}}, thật bất ngờ, gần gũi, đời thường nhé."
        chung = dl.lay_mau("ke_hoach_hai", self.trang["id"])
        self.assertEqual((chung["pham_vi"], chung["tuy_chinh"], chung["noi_dung"]), ("trang", False, chung["mac_dinh"]))
        r = dl.luu_mau("ke_hoach_hai", mau, self.trang["id"])
        self.assertEqual((r["tuy_chinh"], r["phien_ban"], r["chung_tuy_chinh"]), (True, 1, False))
        self.assertIn("thật bất ngờ, gần gũi", sx.soan_ke_hoach(self.trang["id"]))
        self.assertNotIn("thật bất ngờ, gần gũi", sx.soan_ke_hoach(self.trang_hai["id"]))
        self.assertFalse(dl.lay_mau("ke_hoach_hai")["tuy_chinh"])                      # mẫu chung giữ nguyên
        self.assertEqual(dl.ds_mau_rieng(self.trang["id"]), ["ke_hoach_hai"])
        self.assertEqual(dl.ds_mau_rieng(self.trang_hai["id"]), [])
        dl.luu_mau("ke_hoach_hai", mau + " Thêm.", self.trang["id"])
        self.assertEqual(dl.lay_mau("ke_hoach_hai", self.trang["id"])["phien_ban"], 2)

    def test_page_chua_co_ban_rieng_dung_mau_chung_da_sua(self):
        chung = "Mẫu chung mới cho {{TEN_PAGE}}: viết các tình huống hài thật ngắn, có nhân vật {{NHAN_VAT}}, nhớ chừa chỗ cho câu chốt."
        dl.luu_mau("ke_hoach_hai", chung)
        m = dl.lay_mau("ke_hoach_hai", self.trang_hai["id"])
        self.assertEqual((m["tuy_chinh"], m["chung_tuy_chinh"], m["noi_dung"]), (False, True, chung))
        self.assertIn("nhớ chừa chỗ cho câu chốt", sx.soan_ke_hoach(self.trang_hai["id"]))
        dl.luu_mau("ke_hoach_hai", chung.replace("nhớ chừa chỗ", "để chỗ"), self.trang["id"])
        self.assertIn("để chỗ cho câu chốt", sx.soan_ke_hoach(self.trang["id"]))      # bản riêng thắng mẫu chung

    def test_dat_lai_prompt_rieng_ve_mau_chung(self):
        dl.luu_mau("viet_bai_hai", "Viết bài hài ngắn về {{CHU_DE_BAI}} cho {{TEN_PAGE}}, kết bằng một câu chốt thật bất ngờ nhé.", self.trang["id"])
        self.assertIn("kết bằng một câu chốt thật bất ngờ", sx.soan_viet_bai(self.bai["id"]))
        m = dl.dat_lai_mau("viet_bai_hai", self.trang["id"])
        self.assertFalse(m["tuy_chinh"])
        self.assertEqual(dl.ds_mau_rieng(self.trang["id"]), [])
        self.assertNotIn("kết bằng một câu chốt thật bất ngờ", sx.soan_viet_bai(self.bai["id"]))

    def test_prompt_rieng_van_kiem_bien_la_va_de_xuat_page_chi_co_mau_chung(self):
        with self.assertRaises(HTTPException) as ctx:
            dl.luu_mau("viet_bai_hai", "{{BIEN_LA}} " + "x" * 60, self.trang["id"])
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            dl.lay_mau("de_xuat_trang", self.trang["id"])
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            dl.lay_mau("viet_bai_hai", "khong-co")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_xoa_page_xoa_luon_prompt_rieng(self):
        dl.luu_mau("anh_bai_hai", "Vẽ ảnh hài cho {{TEN_PAGE}} với nhân vật {{NHAN_VAT}} trong cảnh {{CANH}}, màu sắc tươi vui, dễ thương nhé.", self.trang_hai["id"])
        dl.xoa_trang(self.trang_hai["id"])
        with csdl.ket_noi() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM mau_prompt_trang").fetchone()[0], 0)

    # ---- ảnh mẫu nhân vật
    def test_luu_anh_mau_doi_sang_jpeg_thu_nho_va_xoa_duoc(self):
        t = dl.luu_anh_mau(self.trang["id"], self.png((3000, 1500)))
        self.assertTrue(t["anh_mau"])
        f = dl.duong_dan_anh_mau(self.trang["id"])
        from PIL import Image
        with Image.open(f) as im:
            self.assertEqual((im.format, max(im.size)), ("JPEG", 1280))
        self.assertTrue(f.is_relative_to(self.tmp))                                       # nằm trong thư mục dữ liệu, không lọt ra ngoài
        self.assertIsNone(dl.duong_dan_anh_mau(self.trang_hai["id"]))
        self.assertEqual(dl.xoa_anh_mau(self.trang["id"])["anh_mau"], "")
        self.assertFalse(f.exists())
        self.assertIsNone(dl.duong_dan_anh_mau(self.trang["id"]))

    def test_anh_mau_tu_choi_tep_rong_khong_phai_anh_va_qua_lon(self):
        for du_lieu, ma in ((b"", 400), (b"khong phai anh " * 100, 400), (b"0" * (dl.ANH_MAU_TOI_DA_BYTE + 1), 413)):
            with self.assertRaises(HTTPException) as ctx:
                dl.luu_anh_mau(self.trang["id"], du_lieu)
            self.assertEqual(ctx.exception.status_code, ma)
        self.assertEqual(dl.lay_trang(self.trang["id"])["anh_mau"], "")

    def test_anh_mau_duoc_dinh_kem_cho_gemini_va_dan_ai_giu_dung_nhan_vat(self):
        dl.luu_anh_mau(self.trang["id"], self.png())
        self.viet_xong()
        da_nhan = []

        def gem(src, dst, prompt=None, key=None, force_new=False, url=None, rieng=False):
            da_nhan.append((src, prompt))
            anh_that(dst)
        with mock.patch.object(gemini_web, "generate_cover", side_effect=gem):
            self.chay_hang(sx._hang_anh)
        src, prompt = da_nhan[0]
        self.assertEqual(src, dl.duong_dan_anh_mau(self.trang["id"]))
        self.assertIn("GIỐNG HỆT nhân vật trong ảnh mẫu", prompt)
        self.assertIn("Chú mèo cam mập đeo kính", prompt)                                 # mô tả chữ vẫn được kèm thêm
        self.assertEqual(dl.lay_bai(self.bai["id"])["anh_trang_thai"], "xong")

    def test_anh_mau_cung_dinh_kem_khi_gemini_loi_va_phai_sang_meta(self):
        dl.luu_anh_mau(self.trang["id"], self.png())
        self.viet_xong()
        meta_nhan = []

        def meta(src, dst, prompt, key=None):
            meta_nhan.append(src)
            anh_that(dst)
        with mock.patch.object(gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("lỗi")), \
                mock.patch.object(meta_web, "da_dang_nhap", lambda: True), mock.patch.object(meta_web, "generate_cover", side_effect=meta):
            self.chay_hang(sx._hang_anh)
        self.assertEqual(meta_nhan, [dl.duong_dan_anh_mau(self.trang["id"])])

    def test_khong_co_anh_mau_thi_khong_dinh_kem_va_kieu_dai_khong_dung_anh_mau(self):
        self.viet_xong()
        da_nhan = []
        with mock.patch.object(gemini_web, "generate_cover", side_effect=lambda s, d, **k: (da_nhan.append((s, k.get("prompt"))), anh_that(d))):
            self.chay_hang(sx._hang_anh)
        self.assertIsNone(da_nhan[0][0])
        self.assertNotIn("GIỐNG HỆT", da_nhan[0][1])
        # Page kiểu dài có ảnh mẫu: bài kiểu dài không đính kèm
        trang_dai = dl.tao_trang({"ten": "Dài", "chu_de": "Cà phê"})
        dl.luu_anh_mau(trang_dai["id"], self.png())
        k = dl.tao_ke_hoach(trang_dai["id"], "2026-11-05", "tay")
        dl.luu_ke_hoach(k["id"], [{"ma": "D1-B1", "ngay": 1, "stt": 1, "chu_de": "Cà phê sáng", "tieu_de": "", "goc_trien_khai": "", "dang_bai": "", "muc_tieu": ""}], "", "", "claude")
        b = dl.ds_bai(trang_id=trang_dai["id"])["bai"][0]
        self.assertIsNone(sx.anh_mau_cua_bai(dl.lay_bai(b["id"], day_du=False)))

    def test_xoa_page_xoa_tep_anh_mau(self):
        dl.luu_anh_mau(self.trang_hai["id"], self.png())
        f = dl.duong_dan_anh_mau(self.trang_hai["id"])
        self.assertTrue(f.is_file())
        dl.xoa_trang(self.trang_hai["id"])
        self.assertFalse(f.exists())

    def test_route_anh_mau_va_prompt_theo_page(self):
        goi = lambda ham, *a, **k: asyncio.run(ham(*a, **k))

        class YeuCauGia:
            def __init__(self, du_lieu):
                self.du_lieu = du_lieu

            async def stream(self):
                for i in range(0, len(self.du_lieu), 4096):
                    yield self.du_lieu[i:i + 4096]
        t = goi(R.dat_anh_mau, self.trang["id"], YeuCauGia(self.png()))
        self.assertTrue(t["anh_mau"])
        self.assertEqual(goi(R.lay_anh_mau, self.trang["id"]).media_type, "image/jpeg")
        with self.assertRaises(HTTPException) as ctx:
            goi(R.lay_anh_mau, self.trang_hai["id"])
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(goi(R.xoa_anh_mau, self.trang["id"])["anh_mau"], "")
        with self.assertRaises(HTTPException) as ctx:
            goi(R.dat_anh_mau, self.trang["id"], YeuCauGia(b"0" * (dl.ANH_MAU_TOI_DA_BYTE + 10)))
        self.assertEqual(ctx.exception.status_code, 413)
        mau = "Viết bài hài ngắn về {{CHU_DE_BAI}} cho {{TEN_PAGE}}, kết bằng một câu chốt thật bất ngờ để người đọc bật cười nhé."
        r = goi(R.luu_mau, "viet_bai_hai", NdMauPrompt(noi_dung=mau), trang=self.trang["id"])
        self.assertEqual((r["pham_vi"], r["tuy_chinh"]), ("trang", True))
        self.assertEqual(goi(R.ds_mau_rieng, self.trang["id"]), {"loai": ["viet_bai_hai"]})
        self.assertFalse(goi(R.lay_mau, "viet_bai_hai", trang="")["tuy_chinh"])
        self.assertFalse(goi(R.dat_lai_mau, "viet_bai_hai", trang=self.trang["id"])["tuy_chinh"])
        t = goi(R.tao_trang, NdTrang(ten="Mới", chu_de="x", kieu_bai="ngan_hai", phong_cach="Dễ thương"))
        self.assertEqual(t["phong_cach"], "Dễ thương")


class NhomChatRiengPageTest(DbTam):
    """Mỗi Page một cuộc trò chuyện riêng với mỗi AI, dùng lại qua nhiều lượt (giữ ngữ cảnh, không tạo cuộc mới mỗi lần)."""

    def setUp(self):
        super().setUp()
        self.trang_hai = dl.tao_trang({"ten": "Page khác", "chu_de": "Hài gia đình"})
        self.lap_ke_hoach()                                                   # lượt đầu: chưa có cuộc riêng nên mở cuộc mới
        self.bai = dl.ds_bai(trang_id=self.trang["id"])["bai"]

    def viet(self, bai, link, ask=None):
        with mock.patch.object(claude_web, "ask", ask or mock.Mock(return_value=(BAI_VIET, link))) as hoi:
            sx.xep_viet_bai(bai["id"], "tay")
            self.chay_hang(sx._hang_chu)
        return hoi

    def phien(self, trang_id=None):
        return {p["ai"]: (p["url"], p["so_luot"]) for p in dl.ds_phien_chat(trang_id or self.trang["id"])}

    def test_luot_dau_mo_cuoc_moi_roi_cac_luot_sau_tiep_tuc_dung_cuoc_do(self):
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/abc", 1)})       # lap_ke_hoach đã dùng một lượt
        hoi = self.viet(self.bai[0], "https://claude.ai/chat/abc")
        self.assertEqual(hoi.call_args.kwargs, {"url": "https://claude.ai/chat/abc"})
        hoi = self.viet(self.bai[1], "https://claude.ai/chat/abc")
        self.assertEqual(hoi.call_args.kwargs, {"url": "https://claude.ai/chat/abc"})
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/abc", 3)})
        self.assertEqual(len(dl.ds_trang()[0]["phien_chat"] + dl.ds_trang()[1]["phien_chat"]), 1)

    def test_moi_page_mot_cuoc_rieng_khong_dung_chung(self):
        with mock.patch.object(claude_web, "ask", return_value=(tra_loi_ke_hoach(), "https://claude.ai/chat/trang-b")) as hoi:
            sx.xep_ke_hoach(self.trang_hai["id"], "2026-11-09", "tay")             # Page B lượt đầu: KHÔNG được dùng cuộc của Page A
            self.chay_hang(sx._hang_chu)
            self.assertEqual(hoi.call_args.kwargs, {})
            sx.xep_ke_hoach(self.trang_hai["id"], "2026-11-16", "tay")
            self.chay_hang(sx._hang_chu)
            self.assertEqual(hoi.call_args.kwargs, {"url": "https://claude.ai/chat/trang-b"})
        self.assertEqual(self.phien(self.trang_hai["id"]), {"claude": ("https://claude.ai/chat/trang-b", 2)})
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/abc", 1)})                        # Page A không đổi

    def test_cuoc_cu_mat_thi_link_moi_thay_the_va_dem_lai_tu_mot(self):
        self.viet(self.bai[0], "https://claude.ai/chat/abc")
        self.assertEqual(self.phien()["claude"][1], 2)
        self.viet(self.bai[1], "https://claude.ai/chat/da-doi")                    # web báo link khác: cuộc cũ đã bị xoá, AutoReup mở cuộc mới
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/da-doi", 1)})

    def test_du_luot_thi_mo_cuoc_moi_thay_the(self):
        with mock.patch.dict(dl.LUOT_TOI_DA, {"claude": 2}):
            self.viet(self.bai[0], "https://claude.ai/chat/abc")                 # lượt 2
            self.assertEqual(dl.phien_chat_dang_dung(self.trang["id"], "claude"), "")        # đủ 2 lượt: lần tới mở cuộc mới
            hoi = self.viet(self.bai[1], "https://claude.ai/chat/moi")
            self.assertEqual(hoi.call_args.kwargs, {})
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/moi", 1)})

    def test_tat_che_do_thi_moi_lan_mo_cuoc_moi_va_khong_nho(self):
        dl.sua_trang(self.trang["id"], {"phien_rieng": False})
        hoi = self.viet(self.bai[0], "https://claude.ai/chat/khac")
        self.assertEqual(hoi.call_args.kwargs, {})
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/abc", 1)})       # không thêm lượt khi tắt
        dl.sua_trang(self.trang["id"], {"phien_rieng": True})
        self.assertEqual(self.viet(self.bai[1], "https://claude.ai/chat/abc").call_args.kwargs, {"url": "https://claude.ai/chat/abc"})

    def test_cuoc_trang_thai_khong_co_link_thi_khong_ghi(self):
        dl.xoa_phien_chat(self.trang["id"])
        self.viet(self.bai[0], "")
        self.assertEqual(self.phien(), {})

    def test_chatgpt_du_phong_co_cuoc_rieng_va_claude_giu_nguyen(self):
        gpt = mock.Mock(return_value=(BAI_VIET, "https://chatgpt.com/c/gpt1"))
        with mock.patch.object(claude_web, "ask", side_effect=claude_web.ClaudeHetHanMuc("hết lượt")), mock.patch.object(chatgpt_web, "ask", gpt), \
                mock.patch.object(chatgpt_web, "enabled", lambda: True), mock.patch.object(chatgpt_web, "da_dang_nhap", lambda: True), \
                mock.patch.object(chatgpt_web, "san_sang", lambda: True), mock.patch.object(claude_web, "con_nghi_giay", lambda: 0):
            sx.xep_viet_bai(self.bai[0]["id"], "tay")
            self.chay_hang(sx._hang_chu)
            sx.xep_viet_bai(self.bai[1]["id"], "tay")
            self.chay_hang(sx._hang_chu)
        self.assertEqual(self.phien(), {"claude": ("https://claude.ai/chat/abc", 1), "chatgpt": ("https://chatgpt.com/c/gpt1", 2)})
        self.assertEqual(gpt.call_args_list[0].kwargs, {})
        self.assertEqual(gpt.call_args_list[1].kwargs, {"url": "https://chatgpt.com/c/gpt1"})

    def test_xoa_phien_chat_bo_mot_ai_hoac_tat_ca_va_xoa_page_xoa_het(self):
        with csdl.ket_noi() as db:
            db.execute("INSERT INTO phien_chat (trang_id, ai, url, so_luot, tao_luc, dung_luc) VALUES (?, 'gemini', 'https://gemini.google.com/app/x', 3, 'a', 'b')", (self.trang["id"],))
        self.assertEqual(set(self.phien()), {"claude", "gemini"})
        self.assertEqual([p["ai"] for p in dl.xoa_phien_chat(self.trang["id"], "claude")], ["gemini"])
        self.assertEqual(dl.xoa_phien_chat(self.trang["id"]), [])
        with self.assertRaises(HTTPException) as ctx:
            dl.xoa_phien_chat(self.trang["id"], "khac")
        self.assertEqual(ctx.exception.status_code, 400)
        dl.ghi_phien_chat(self.trang_hai["id"], "claude", "https://claude.ai/chat/q")
        dl.xoa_trang(self.trang_hai["id"])
        with csdl.ket_noi() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM phien_chat WHERE trang_id = ?", (self.trang_hai["id"],)).fetchone()[0], 0)
        dl.ghi_phien_chat(self.trang_hai["id"], "claude", "https://claude.ai/chat/q")             # Page đã xoá: ghi muộn không được làm hỏng gì

    # ---- ảnh (Gemini)
    def tao_anh(self, bai, tra):
        calls = []

        def gem(src, dst, prompt=None, key=None, force_new=False, url=None, rieng=False):
            calls.append({"force_new": force_new, "url": url, "rieng": rieng})
            anh_that(dst)
            return tra
        with mock.patch.object(gemini_web, "generate_cover", side_effect=gem):
            self.viet(bai, "https://claude.ai/chat/abc")
            self.chay_hang(sx._hang_anh)
        return calls

    def test_gemini_cuoc_anh_rieng_cua_page_duoc_dung_lai(self):
        c1 = self.tao_anh(self.bai[0], "https://gemini.google.com/app/aaa")
        self.assertEqual(c1, [{"force_new": True, "url": None, "rieng": True}])
        c2 = self.tao_anh(self.bai[1], "https://gemini.google.com/app/aaa")
        self.assertEqual(c2, [{"force_new": False, "url": "https://gemini.google.com/app/aaa", "rieng": True}])
        self.assertEqual(self.phien()["gemini"], ("https://gemini.google.com/app/aaa", 2))

    def test_gemini_cuoc_anh_du_luot_thi_mo_cuoc_moi(self):
        with mock.patch.dict(dl.LUOT_TOI_DA, {"gemini": 1}):
            self.tao_anh(self.bai[0], "https://gemini.google.com/app/aaa")
            c = self.tao_anh(self.bai[1], "https://gemini.google.com/app/bbb")
        self.assertEqual(c[0]["force_new"], True)
        self.assertEqual(self.phien()["gemini"], ("https://gemini.google.com/app/bbb", 1))

    def test_meta_du_phong_khong_dung_va_khong_ghi_cuoc_rieng(self):
        meta_nhan = []

        def meta(src, dst, prompt, key=None):
            meta_nhan.append(1)
            anh_that(dst)
        with mock.patch.object(gemini_web, "generate_cover", side_effect=gemini_web.GeminiWebError("lỗi")), \
                mock.patch.object(meta_web, "da_dang_nhap", lambda: True), mock.patch.object(meta_web, "generate_cover", side_effect=meta):
            self.viet(self.bai[0], "https://claude.ai/chat/abc")
            self.chay_hang(sx._hang_anh)
        self.assertEqual(meta_nhan, [1])
        self.assertNotIn("gemini", self.phien())

    def test_route_phien_chat_va_truong_phien_rieng(self):
        goi = lambda ham, *a, **k: asyncio.run(ham(*a, **k))
        self.assertEqual([p["ai"] for p in goi(R.ds_phien_chat, self.trang["id"])["phien"]], ["claude"])
        self.assertEqual(goi(R.xoa_phien_chat, self.trang["id"], ai="claude"), {"phien": []})
        self.assertTrue(dl.lay_trang(self.trang["id"])["phien_rieng"])
        t = goi(R.tao_trang, NdTrang(ten="Mới", chu_de="x", phien_rieng=False))
        self.assertEqual(t["phien_rieng"], 0)


class TiepTucCuocTroChuyenWebTest(unittest.TestCase):
    """Phần điều khiển trình duyệt: có link thì mở lại đúng cuộc trò chuyện; cuộc đó không còn thì mới mở cuộc mới."""

    def chay(self, mod, url, loi_dau=None, link="https://claude.ai/chat/abc"):
        cdp = mock.Mock()
        loi = claude_web.ClaudeWebError if mod is claude_web else chatgpt_web.ChatGPTWebError
        cho = mock.Mock(side_effect=[loi(loi_dau), {}] if loi_dau else [{}])
        for ten, gia_tri in (("_cuoc_day", False), ("_don_o_soan", None), ("_dau_moc", {}), ("_gui_tin", None), ("_tra_loi_theo_moc", {})):
            if hasattr(mod, ten):                       # chỉ chatgpt_web có các bước kiểm cuộc đầy, dọn nháp, đếm mốc, chờ nút Gửi và đọc theo mốc
                p = mock.patch.object(mod, ten, return_value=gia_tri)
                p.start()
                self.addCleanup(p.stop)
        if hasattr(mod, "CUOC_DAY_CHO"):                # vòng dò biểu ngữ "đã đầy" chạy theo đồng hồ thật (sleep đã bị patch): bỏ thời gian chờ
            p = mock.patch.object(mod, "CUOC_DAY_CHO", 0)
            p.start()
            self.addCleanup(p.stop)
        with mock.patch.object(mod, "_page", return_value=(cdp, "sid")), mock.patch.object(mod, "_cho_o_chat", cho), mock.patch.object(mod, "_go_chu"), \
                mock.patch.object(mod, "_state", return_value={"n": 1, "text": "xong", "typed": 0}), mock.patch.object(mod.chat_web, "_press_enter"), \
                mock.patch.object(mod.chat_web, "_eval", return_value=link), mock.patch.object(mod.time, "sleep", lambda s: None), mock.patch.object(mod, "SETTLE", 0):
            kq = mod._hoi_mot_lan("câu hỏi", lambda t: True, 5, url)
        return kq, [c.args[1]["url"] for c in cdp.call.call_args_list if c.args[0] == "Page.navigate"], cho

    def test_claude_co_link_thi_mo_dung_cuoc_do_khong_mo_cuoc_moi(self):
        kq, nav, cho = self.chay(claude_web, "https://claude.ai/chat/abc")
        self.assertEqual(nav, ["https://claude.ai/chat/abc"])
        self.assertEqual(kq[0], "xong")

    def test_claude_khong_link_hoac_link_la_thi_mo_cuoc_moi(self):
        for url in ("", "https://example.com/chat/abc"):
            _, nav, _ = self.chay(claude_web, url)
            self.assertEqual(nav, [claude_web.URL_CUOC_MOI])

    def test_claude_cuoc_cu_khong_con_thi_mo_cuoc_moi_nhung_loi_dang_nhap_thi_bao_loi(self):
        _, nav, cho = self.chay(claude_web, "https://claude.ai/chat/abc", loi_dau="Không thấy ô chat của Claude: x")
        self.assertEqual(nav, ["https://claude.ai/chat/abc", claude_web.URL_CUOC_MOI])
        with self.assertRaises(claude_web.ClaudeWebError):
            self.chay(claude_web, "https://claude.ai/chat/abc", loi_dau="Chưa đăng nhập Claude hoặc phiên đã hết hạn")

    def test_chatgpt_cung_tiep_tuc_cuoc_cu_va_roi_ve_cuoc_moi_khi_cuoc_cu_mat(self):
        _, nav, _ = self.chay(chatgpt_web, "https://chatgpt.com/c/zzz", link="https://chatgpt.com/c/zzz")
        self.assertEqual(nav, ["https://chatgpt.com/c/zzz"])
        _, nav, _ = self.chay(chatgpt_web, "https://chatgpt.com/c/zzz", loi_dau="Không thấy ô chat của ChatGPT: x", link="https://chatgpt.com/c/new")
        self.assertEqual(nav, ["https://chatgpt.com/c/zzz", chatgpt_web.URL_CUOC_MOI])


class ClaudeWebTest(_KhongLayDauXacMinh):
    def test_trang_thai_khong_lo_gia_tri_nhay_cam(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(claude_web, "CONFIG_FILE", Path(t) / "c.json"):
            st = claude_web.status()
        self.assertEqual(set(st), {"label", "enabled", "logged_in_at", "browser", "login", "last", "nghi_giay", "xac_minh"})
        self.assertFalse(st["enabled"])

    def test_san_sang_can_dang_nhap_bat_va_khong_dang_nghi(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(claude_web, "CONFIG_FILE", Path(t) / "c.json"):
            self.assertFalse(claude_web.san_sang())
            claude_web._update_config(enabled=True, logged_in_at="2026-11-05T10:00:00")
            self.assertTrue(claude_web.san_sang())
            with mock.patch.object(claude_web, "_het_han_muc_den", __import__("time").time() + 600):
                self.assertFalse(claude_web.san_sang())

    def test_script_trang_thai_co_du_bo_chon(self):
        s = claude_web._script(claude_web._STATE_SCRIPT, "ref-abc")
        for token in ("ref-abc", claude_web.MESSAGE_SELECTOR.split(",")[0], "contenteditable"):
            self.assertIn(token, s)
        self.assertNotIn("__INPUT__", s)
        self.assertNotIn("__STREAMING__", s)

    def test_nhan_ra_trang_xac_minh_cloudflare(self):
        # đúng như ảnh chụp người dùng gửi: đường dẫn challenge_redirect, tiêu đề "Chờ một chút…"
        self.assertTrue(claude_web._thu_thach({"path": "/api/challenge_redirect", "title": "Chờ một chút…"}))
        self.assertTrue(claude_web._thu_thach({"path": "/new", "title": "Just a moment..."}))
        self.assertFalse(claude_web._thu_thach({"path": "/new", "title": "Claude"}))
        self.assertFalse(claude_web._thu_thach({}))

    def test_cho_o_chat_bao_dung_nguyen_nhan_khi_bi_xac_minh_khong_bao_khong_thay_o_chat(self):
        thu_thach = {"input": False, "path": "/api/challenge_redirect", "title": "Chờ một chút…"}
        with mock.patch.object(claude_web, "_state", return_value=thu_thach), mock.patch.object(claude_web, "THU_THACH_CHO", 0):
            with self.assertRaises(claude_web.ClaudeWebError) as ctx:
                claude_web._cho_o_chat(None, None, "", 5)
        self.assertIn("Cloudflare", str(ctx.exception))
        self.assertIn("không giả", str(ctx.exception))                        # nói rõ không che dấu hiệu tự động hoá

    def test_xac_minh_tu_qua_thi_khong_bao_loi(self):
        seq = [{"path": "/api/challenge_redirect", "title": "Chờ một chút…"}, {"input": True, "path": "/new", "title": "Claude"}]
        with mock.patch.object(claude_web, "_state", side_effect=seq), mock.patch.object(claude_web.time, "sleep", lambda s: None):
            self.assertTrue(claude_web._cho_o_chat(None, None, "", 5)["input"])


if __name__ == "__main__":
    unittest.main()
