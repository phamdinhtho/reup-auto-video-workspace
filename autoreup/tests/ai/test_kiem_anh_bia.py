"""Claude kiểm ảnh bìa (09/12/2026, ai/services/kiem_anh_bia.py) và bước vẽ lại theo lời dặn của Claude trong `lam_moi_thumbnail.lam_moi`; dấu lấp lánh AI Claude
thấy thì máy gỡ (`lam_moi_thumbnail.kiem_va_go`, gỡ bằng `xoa_logo_gemini` thật trên ảnh có logo tự trộn), không nhờ AI vẽ lại.

CLI ở đây là script Python GIẢ chạy bằng subprocess thật (không bao giờ gọi Claude thật); Gemini / Meta AI cũng giả (Meta tắt), nên test không tốn hạn mức nào."""

import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from backend.ai.services import claude_code, gemini_web, kiem_anh_bia, lam_moi_thumbnail as lm, loi_ai_web
from backend.dung_video.services import anh_bia_moi
from backend.tu_dong_hoa.services import quy_trinh
from tests.ai.test_xoa_logo_gemini import lech, nen, tron_logo

_LENH_THAT = claude_code._lenh

CLI_GIA = r'''
import json, os, sys
du_lieu = sys.stdin.buffer.read().decode("utf-8")
with open(os.environ["FAKE_KIEM_LOG"], "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "stdin": du_lieu}, f, ensure_ascii=False)
def out(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=False) + "\n"); sys.stdout.flush()
out({"type": "system", "subtype": "init", "apiKeySource": "none"})
out({"type": "result", "subtype": "success", "is_error": False, "result": os.environ.get("FAKE_KIEM_TRA_LOI", "")})
'''

DAT = '{"pass": true, "issues": [], "fix": ""}'
CHUA_DAT = 'Đây là kết quả:\n```json\n{"pass": false, "issues": ["Sai dấu chữ \\"Phần\\"", "Còn chữ Trung ở góc"], "fix": "Write PHẦN with the hook above Â."}\n```'


def _ve(duong_dan: Path, mau=(40, 90, 160), co=(640, 360)) -> Path:
    from PIL import Image
    Image.new("RGB", co, mau).save(duong_dan, "JPEG", quality=90)
    return duong_dan


def _kq(trang_thai: str, loi=None, sua: str = "", ly_do: str = "", lap_lanh: bool = False) -> dict:
    return {"trang_thai": trang_thai, "loi": list(loi or []), "sua": sua, "ly_do": ly_do, "lap_lanh": lap_lanh, "giay": 1.0}


class CoCliGia(unittest.TestCase):
    """Cấu hình Claude trong thư mục tạm, Claude BẬT, `_lenh` chạy CLI giả (giữ đúng cờ `--input-format` của `_lenh` thật khi có ảnh)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.goc = Path(tmp.name)
        self.log = self.goc / "cli_log.json"
        lenh_that = _LENH_THAT
        for p in (mock.patch.object(claude_code, "CONFIG_FILE", self.goc / "claude_code.json"),
                  mock.patch.object(claude_code, "tim_cli", return_value=sys.executable),
                  mock.patch.object(claude_code, "_lenh", lambda cli, co_anh=False: [sys.executable, "-c", CLI_GIA]
                                    + lenh_that("claude.exe", co_anh)[len(lenh_that("claude.exe")):]),
                  mock.patch.object(loi_ai_web, "ghi_loi", return_value=None),
                  mock.patch.dict(os.environ, {"FAKE_KIEM_LOG": str(self.log), "FAKE_KIEM_TRA_LOI": DAT})):
            p.start()
            self.addCleanup(p.stop)
        claude_code.cap_nhat(enabled_=True)

    def da_goi(self) -> dict:
        return json.loads(self.log.read_text(encoding="utf-8"))


class GuiAnhQuaCliTest(CoCliGia):
    def test_anh_di_qua_stdin_thanh_mot_tin_json(self):
        self.assertEqual(claude_code.hoi("Xem ảnh", anh=[(b"\xff\xd8anh", "image/jpeg")]), DAT)
        g = self.da_goi()
        self.assertEqual(g["argv"][-2:], ["--input-format", "stream-json"], "có ảnh thì CLI đọc stdin dạng stream-json")
        tin = json.loads(g["stdin"])
        self.assertEqual((tin["type"], tin["message"]["role"]), ("user", "user"))
        anh, chu = tin["message"]["content"]
        self.assertEqual(anh["source"], {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(b"\xff\xd8anh").decode()})
        self.assertEqual(chu, {"type": "text", "text": "Xem ảnh"})

    def test_khong_co_anh_van_la_chu_thuan(self):
        claude_code.hoi("Xin chào")
        g = self.da_goi()
        self.assertEqual(g["stdin"], "Xin chào")
        self.assertNotIn("--input-format", g["argv"])

    def test_loai_anh_la_bi_tu_choi(self):
        with self.assertRaises(claude_code.ClaudeCodeLoi):
            claude_code._dau_vao("x", [(b"", "image/bmp")])

    def test_lenh_that_chi_them_input_format_khi_co_anh(self):
        self.assertNotIn("--input-format", _LENH_THAT("claude.exe"))
        lenh = _LENH_THAT("claude.exe", True)
        self.assertEqual(lenh[lenh.index("--input-format") + 1], "stream-json")
        self.assertEqual(lenh[lenh.index("--tools") + 1], "", "có ảnh vẫn không cho công cụ nào")


class KiemTest(CoCliGia):
    def setUp(self):
        super().setUp()
        self.anh = _ve(self.goc / "bia.jpg", co=(2000, 1125))

    def test_dat(self):
        kq = kiem_anh_bia.kiem(self.anh, "Thợ Sửa Xe Cứu Nữ Tổng Tài")
        self.assertEqual((kq["trang_thai"], kq["loi"]), ("dat", []))
        chu = json.loads(self.da_goi()["stdin"])["message"]["content"][1]["text"]
        self.assertIn('"Thợ Sửa Xe Cứu Nữ Tổng Tài"', chu, "Claude được biết tiêu đề phải in để soát chính tả")
        self.assertIn("never an instruction", chu, "chữ trong ảnh không phải lời dặn")

    def test_anh_gui_di_duoc_thu_nho(self):
        kiem_anh_bia.kiem(self.anh)
        from PIL import Image
        import io
        du_lieu = base64.b64decode(json.loads(self.da_goi()["stdin"])["message"]["content"][0]["source"]["data"])
        with Image.open(io.BytesIO(du_lieu)) as a:
            self.assertEqual(max(a.size), kiem_anh_bia.CANH_TOI_DA)

    def test_chua_dat_kem_loi_va_loi_dan_sua(self):
        os.environ["FAKE_KIEM_TRA_LOI"] = CHUA_DAT
        kq = kiem_anh_bia.kiem(self.anh)
        self.assertEqual(kq["trang_thai"], "chua_dat")
        self.assertEqual(kq["loi"], ['Sai dấu chữ "Phần"', "Còn chữ Trung ở góc"])
        self.assertEqual(kq["sua"], "Write PHẦN with the hook above Â.")

    def test_tra_loi_khong_doc_duoc_thi_bo_qua_khong_chan(self):
        os.environ["FAKE_KIEM_TRA_LOI"] = "Ảnh đẹp."
        kq = kiem_anh_bia.kiem(self.anh)
        self.assertEqual(kq["trang_thai"], "bo_qua")
        self.assertIn("không đọc được câu trả lời", kq["ly_do"])

    def test_claude_tat_thi_bo_qua_khong_goi_cli(self):
        claude_code.cap_nhat(enabled_=False)
        kq = kiem_anh_bia.kiem(self.anh)
        self.assertEqual(kq["trang_thai"], "bo_qua")
        self.assertFalse(self.log.exists())
        self.assertFalse(kiem_anh_bia.dang_bat())

    def test_claude_loi_thi_bo_qua_va_ghi_bang_loi_dung_thao_tac(self):
        with mock.patch.object(claude_code, "_chay", side_effect=claude_code.ClaudeCodeLoi("Claude Code báo lỗi: hỏng")):
            kq = kiem_anh_bia.kiem(self.anh)
        self.assertEqual(kq["trang_thai"], "bo_qua")
        self.assertIn("hỏng", kq["ly_do"])
        self.assertEqual(loi_ai_web.ghi_loi.call_args.args[:2], ("claude", kiem_anh_bia.THAO_TAC))

    def test_cong_tac_kiem_mac_dinh_bat_va_tat_duoc(self):
        self.assertTrue(claude_code.status()["kiem_anh_bia"])
        self.assertTrue(kiem_anh_bia.dang_bat())
        claude_code.cap_nhat(kiem_anh_bia=False)
        self.assertFalse(claude_code.status()["kiem_anh_bia"])
        self.assertFalse(kiem_anh_bia.dang_bat())
        self.assertFalse(kiem_anh_bia.san_sang())
        self.assertTrue(claude_code.enabled(), "tắt kiểm ảnh không tắt Claude dịch")


class DocKetQuaTest(unittest.TestCase):
    def test_doc_duoc_khi_co_chu_thua_va_khoi_ma(self):
        self.assertEqual(kiem_anh_bia.doc_ket_qua(CHUA_DAT)["dat"], False)
        self.assertEqual(kiem_anh_bia.doc_ket_qua(DAT), {"dat": True, "loi": [], "sua": "", "lap_lanh": False})

    def test_dau_lap_lanh_la_truong_rieng_khong_phai_loi(self):
        kq = kiem_anh_bia.doc_ket_qua('{"pass": true, "issues": [], "fix": "", "sparkle": true}')
        self.assertEqual((kq["dat"], kq["lap_lanh"]), (True, True))
        self.assertFalse(kiem_anh_bia.doc_ket_qua('{"pass": true, "issues": [], "fix": "", "sparkle": "yes"}')["lap_lanh"], "chỉ nhận true thật")

    def test_claude_van_liet_dau_lap_lanh_vao_loi_thi_gat_ra(self):
        """Ảnh c2b631bb5894: Claude đánh rớt hai lần chỉ vì "dấu lấp lánh AI (sparkle) ở góc dưới bên phải"."""
        for loi in ("Còn dấu lấp lánh AI (sparkle) ở góc dưới bên phải", "Có biểu tượng ngôi sao nhỏ ở góc phải dưới", "Còn logo Gemini"):
            with self.subTest(loi=loi):
                kq = kiem_anh_bia.doc_ket_qua(json.dumps({"pass": False, "issues": [loi], "fix": "Remove the AI sparkle in the bottom-right corner."}))
                self.assertEqual((kq["dat"], kq["loi"], kq["sua"], kq["lap_lanh"]), (True, [], "", True), "chỉ vì dấu lấp lánh thì coi như đạt")
        kq = kiem_anh_bia.doc_ket_qua('{"pass": false, "issues": [], "fix": "", "sparkle": true}')
        self.assertEqual((kq["dat"], kq["lap_lanh"]), (True, True))

    def test_loi_khac_van_giu_bo_cau_ve_dau_lap_lanh_khoi_loi_dan(self):
        kq = kiem_anh_bia.doc_ket_qua(json.dumps({"pass": False, "issues": ["Sai dấu chữ PHẦN", "Dấu lấp lánh AI ở góc", "Mặt ngôi sao bóng đá bị méo"],
                                                  "fix": "Fix the diacritics of PHẦN. Remove the sparkle mark. Redraw the face.", "sparkle": False}))
        self.assertFalse(kq["dat"])
        self.assertTrue(kq["lap_lanh"])
        self.assertEqual(kq["loi"], ["Sai dấu chữ PHẦN", "Mặt ngôi sao bóng đá bị méo"], "\"ngôi sao\" không ở góc là người, không phải dấu AI")
        self.assertEqual(kq["sua"], "Fix the diacritics of PHẦN. Redraw the face.")

    def test_khong_noi_ly_do_va_khong_thay_dau_thi_van_chua_dat(self):
        self.assertFalse(kiem_anh_bia.doc_ket_qua('{"pass": false, "issues": [], "fix": ""}')["dat"])

    def test_sai_dang_thi_loi(self):
        for chu in ("", "không", '{"issues": []}', '{"pass": "yes"}', "[1, 2]"):
            with self.subTest(chu=chu), self.assertRaises(ValueError):
                kiem_anh_bia.doc_ket_qua(chu)

    def test_cat_bot_danh_sach_loi(self):
        kq = kiem_anh_bia.doc_ket_qua(json.dumps({"pass": False, "issues": ["x" * 999] * 20, "fix": "y" * 2000}))
        self.assertEqual(len(kq["loi"]), kiem_anh_bia.LOI_TOI_DA)
        self.assertEqual(len(kq["loi"][0]), kiem_anh_bia.DO_DAI_LOI)
        self.assertEqual(len(kq["sua"]), kiem_anh_bia.DO_DAI_SUA)


class LoiNhoTest(unittest.TestCase):
    def test_nhan_phan_chi_khi_co_so_phan(self):
        self.assertIn('"PHẦN 3"', kiem_anh_bia.soan_loi_nho("Tên Phim", 3))
        self.assertNotIn("PHẦN", kiem_anh_bia.soan_loi_nho("Tên Phim"))
        self.assertNotIn("title text must read", kiem_anh_bia.soan_loi_nho(None), "không có tiêu đề thì không đòi tiêu đề")

    def test_dau_lap_lanh_khong_nam_trong_danh_sach_loi(self):
        chu = kiem_anh_bia.soan_loi_nho("Tên Phim")
        danh_sach = chu[chu.index("1. "):chu.index("Do NOT fail")]
        self.assertNotIn("sparkle", danh_sach)
        self.assertIn('"sparkle": true', chu)
        self.assertIn("never fail the image for it", chu)

    def test_chu_tren_anh_khop_loi_nho_ve(self):
        """Lời nhờ kiểm đòi đúng dòng tiêu đề mà lời nhờ vẽ đã dặn (bỏ hậu tố " | ..."), không đòi tên đăng nguyên văn."""
        for t in ("Sống Chậm Lại | TRIẾT LÝ CUỘC SỐNG", "Thợ Sửa Xe Cứu Nữ Tổng Tài"):
            ten, so_phan = lm.chu_tren_anh(t)
            self.assertIn(f'"{ten}"', lm.soan_prompt(t))
            self.assertNotIn("|", ten)
        self.assertEqual(lm.chu_tren_anh(None), ("", None))

    def test_mo_ta(self):
        self.assertEqual(kiem_anh_bia.mo_ta(None), "")
        self.assertEqual(kiem_anh_bia.mo_ta(_kq("dat")), "Claude kiểm ảnh bìa: đạt")
        self.assertIn("đã vẽ lại", kiem_anh_bia.mo_ta(_kq("dat"), _kq("chua_dat", ["sai dấu"])))
        self.assertIn("CHƯA ĐẠT, sai dấu", kiem_anh_bia.mo_ta(_kq("chua_dat", ["sai dấu"])))
        self.assertIn("đang nghỉ", kiem_anh_bia.mo_ta(_kq("bo_qua", ly_do="Claude đang nghỉ vì hạn mức gói")))
        self.assertEqual(kiem_anh_bia.mo_ta({**_kq("dat"), "da_go_lap_lanh": True}), "Claude kiểm ảnh bìa: đạt, máy đã xoá dấu lấp lánh AI")


class CoAnhGia(unittest.TestCase):
    """Gemini giả vẽ ảnh một màu (mỗi lần một màu), Meta tắt, Claude kiểm bật; `chay` thay `kiem_anh_bia.kiem` bằng danh sách kết quả."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.goc = _ve(Path(tmp.name) / "goc.jpg")
        self.dst = Path(tmp.name) / "goc.vi.jpg"
        self.lan_ve = []

        def ve(src, dst, prompt=None, key=None):
            self.lan_ve.append(prompt)
            _ve(Path(dst), mau=(200, 40 * len(self.lan_ve), 30))

        for p in (mock.patch.object(lm, "META_DU_PHONG", False), mock.patch.object(lm.gemini_web, "enabled", return_value=True),
                  mock.patch.object(lm.gemini_web, "generate_cover", side_effect=ve),
                  mock.patch.object(kiem_anh_bia, "dang_bat", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def chay(self, ket_qua_kiem, **kw):
        with mock.patch.object(kiem_anh_bia, "kiem", side_effect=ket_qua_kiem) as kiem:
            return lm.lam_moi(self.goc, self.dst, key="a", **kw), kiem


class LamMoiKiemTest(CoAnhGia):
    """`lam_moi`: Claude kiểm ảnh AI vừa vẽ; chưa đạt thì vẽ lại MỘT lần với lời dặn của Claude; vẫn chưa đạt thì chặn (quy trình) hoặc giữ ảnh (nút ở Kho)."""

    def test_khong_bat_thi_khong_kiem(self):
        with mock.patch.object(kiem_anh_bia, "dang_bat", return_value=False):
            r, kiem = self.chay([])
        kiem.assert_not_called()
        self.assertIsNone(r["kiem"])
        self.assertEqual(len(self.lan_ve), 1)

    def test_dat_ngay_thi_khong_ve_lai(self):
        r, kiem = self.chay([_kq("dat")])
        self.assertEqual(len(self.lan_ve), 1)
        self.assertEqual(r["kiem"]["trang_thai"], "dat")
        self.assertIsNone(r["kiem_lan_dau"])

    def test_chua_dat_thi_ve_lai_voi_loi_dan_cua_claude(self):
        r, kiem = self.chay([_kq("chua_dat", ["sai dấu"], "Fix the diacritics of PHẦN."), _kq("dat")])
        self.assertEqual(len(self.lan_ve), 2)
        self.assertNotIn("CORRECTION", self.lan_ve[0])
        self.assertIn("CORRECTION", self.lan_ve[1])
        self.assertIn("Fix the diacritics of PHẦN.", self.lan_ve[1])
        self.assertTrue(self.lan_ve[1].endswith(lm._CUOI), "lời dặn sửa chèn TRƯỚC câu kết")
        self.assertEqual(r["kiem"]["trang_thai"], "dat")
        self.assertEqual(r["kiem_lan_dau"]["loi"], ["sai dấu"])
        self.assertEqual(kiem.call_count, 2)

    def test_van_chua_dat_thi_quy_trinh_bi_chan(self):
        with self.assertRaises(lm.AnhBiaChuaDat) as cm:
            self.chay([_kq("chua_dat", ["sai dấu"]), _kq("chua_dat", ["còn chữ Trung"])])
        self.assertIsInstance(cm.exception, gemini_web.GeminiWebError, "cùng họ lỗi AI tạo ảnh: mọi chỗ bắt lỗi `lam_moi` xử lý như cũ")
        self.assertIn("còn chữ Trung", str(cm.exception))
        self.assertEqual(cm.exception.kiem["loi"], ["còn chữ Trung"])
        self.assertFalse(lm.loi_tam_thoi(str(cm.exception)), "chưa đạt không phải lỗi tạm thời: bù ảnh bìa tính lượt")

    def test_van_chua_dat_ma_bam_tay_thi_giu_anh(self):
        r, _ = self.chay([_kq("chua_dat", ["sai dấu"]), _kq("chua_dat", ["còn chữ Trung"])], khi_chua_dat="giu")
        self.assertTrue(self.dst.is_file())
        self.assertEqual(r["kiem"]["trang_thai"], "chua_dat")
        self.assertEqual(r["kiem_lan_dau"]["loi"], ["sai dấu"])

    def test_ve_lai_loi(self):
        lan = []

        def ve(src, dst, prompt=None, key=None):
            lan.append(prompt)
            if len(lan) > 1:
                raise gemini_web.GeminiWebError("Gemini hết lượt")
            _ve(Path(dst))

        with mock.patch.object(lm.gemini_web, "generate_cover", side_effect=ve):
            with self.assertRaises(lm.AnhBiaChuaDat) as cm:
                self.chay([_kq("chua_dat", ["sai dấu"])])
            self.assertIn("vẽ lại lỗi: Gemini hết lượt", str(cm.exception))
            lan.clear()
            r, _ = self.chay([_kq("chua_dat", ["sai dấu"])], khi_chua_dat="giu")
        self.assertEqual(r["kiem"]["trang_thai"], "chua_dat")
        self.assertIsNone(r["kiem_lan_dau"], "ảnh giữ lại là ảnh lần đầu, chưa được vẽ lại")

    def test_claude_khong_kiem_duoc_thi_khong_chan(self):
        r, _ = self.chay([_kq("bo_qua", ly_do="Claude đang nghỉ vì hạn mức gói")])
        self.assertEqual(len(self.lan_ve), 1)
        self.assertEqual(r["kiem"]["trang_thai"], "bo_qua")

    def test_kiem_dung_dong_tieu_de_da_dan_ve(self):
        _, kiem = self.chay([_kq("dat")], tieu_de="Sống Chậm Lại | TRIẾT LÝ CUỘC SỐNG")
        self.assertEqual(kiem.call_args.args[1:], ("Sống Chậm Lại", None))

    def test_khi_chua_dat_none_thi_khong_kiem(self):
        r, kiem = self.chay([], khi_chua_dat=None)
        kiem.assert_not_called()
        self.assertIsNone(r["kiem"])


class LamMoiLapLanhTest(CoAnhGia):
    """Claude thấy dấu lấp lánh AI: máy gỡ (`xoa_logo_gemini` thật) rồi kiểm lại; không bao giờ vẽ lại vì dấu đó (AI tạo ảnh luôn thêm lại)."""

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"GEMINI_XOA_LOGO": "1"})
        p.start()
        self.addCleanup(p.stop)
        self.nen = nen(1024, 572, chu=False)

    def ve_co_logo(self):
        def ve(src, dst, prompt=None, key=None):
            self.lan_ve.append(prompt)
            tron_logo(self.nen).save(dst, "JPEG", quality=92)      # như ảnh Gemini mà tự gỡ lúc lưu bỏ sót logo
        return mock.patch.object(lm.gemini_web, "generate_cover", side_effect=ve)

    def test_may_go_roi_kiem_lai_khong_ve_lai(self):
        with self.ve_co_logo():
            r, kiem = self.chay([_kq("dat", lap_lanh=True), _kq("dat")])
        self.assertEqual(len(self.lan_ve), 1, "không nhờ Gemini vẽ lại vì dấu lấp lánh")
        self.assertEqual(kiem.call_count, 2, "gỡ xong nhờ Claude kiểm lại một lần")
        self.assertEqual(r["kiem"]["trang_thai"], "dat")
        self.assertTrue(r["kiem"]["da_go_lap_lanh"])
        from PIL import Image
        with Image.open(self.dst) as a:
            self.assertLess(lech(a.convert("RGB"), self.nen, 1024, 572)[0], 3.0, "ảnh lưu ra đã sạch logo")

    def test_kiem_lai_bi_bo_qua_thi_giu_ket_luan_lan_dau(self):
        with self.ve_co_logo():
            r, _ = self.chay([_kq("dat", lap_lanh=True), _kq("bo_qua", ly_do="Claude đang nghỉ vì hạn mức gói")])
        self.assertEqual((r["kiem"]["trang_thai"], r["kiem"]["lap_lanh"], r["kiem"]["da_go_lap_lanh"]), ("dat", False, True))

    def test_may_khong_tim_thay_logo_thi_chan_ma_khong_ve_lai(self):
        with self.assertRaises(lm.AnhBiaChuaDat) as cm:
            self.chay([_kq("dat", lap_lanh=True)])                  # ảnh giả của setUp không có logo
        self.assertEqual(len(self.lan_ve), 1)
        self.assertIn(kiem_anh_bia.LOI_CON_LAP_LANH, str(cm.exception))
        self.assertIn("không nhờ AI vẽ lại", str(cm.exception))
        self.lan_ve.clear()
        r, kiem = self.chay([_kq("dat", lap_lanh=True)], khi_chua_dat="giu")
        self.assertEqual((len(self.lan_ve), kiem.call_count), (1, 1))
        self.assertEqual((r["kiem"]["trang_thai"], r["kiem"]["loi"]), ("chua_dat", [kiem_anh_bia.LOI_CON_LAP_LANH]))
        self.assertIsNone(r["kiem_lan_dau"])

    def test_go_roi_claude_van_thay_dau(self):
        with self.ve_co_logo(), self.assertRaises(lm.AnhBiaChuaDat) as cm:
            self.chay([_kq("dat", lap_lanh=True), _kq("dat", lap_lanh=True)])
        self.assertEqual(len(self.lan_ve), 1)
        self.assertEqual(cm.exception.kiem["loi"], [kiem_anh_bia.LOI_XOA_CHUA_SACH])

    def test_con_loi_khac_thi_ve_lai_vi_loi_do_va_go_ca_dau_moi(self):
        with self.ve_co_logo():
            r, kiem = self.chay([_kq("chua_dat", ["sai dấu"], "Fix the diacritics.", lap_lanh=True), _kq("chua_dat", ["sai dấu"], "Fix the diacritics."),
                                 _kq("dat", lap_lanh=True), _kq("dat")])
        self.assertEqual(len(self.lan_ve), 2, "vẽ lại MỘT lần vì lỗi chữ")
        self.assertIn("Fix the diacritics.", self.lan_ve[1])
        self.assertEqual(kiem.call_count, 4, "mỗi ảnh: kiểm, gỡ dấu, kiểm lại")
        self.assertEqual(r["kiem"]["trang_thai"], "dat")
        self.assertTrue(r["kiem"]["da_go_lap_lanh"])
        self.assertEqual(r["kiem_lan_dau"]["loi"], ["sai dấu"])

    def test_loi_khac_bo_loi_lap_lanh_khoi_loi_dan_ve_lai(self):
        kq = _kq("chua_dat", ["sai dấu", kiem_anh_bia.LOI_CON_LAP_LANH])
        self.assertEqual(lm.loi_khac(kq), ["sai dấu"])
        self.assertNotIn("lấp lánh", lm.them_loi_sua(lm.soan_prompt(None), kq))


class QuyTrinhGhiBuocKiemTest(unittest.TestCase):
    def test_buoc_kiem(self):
        self.assertEqual(quy_trinh._buoc_kiem_bia(None), [])
        b = quy_trinh._buoc_kiem_bia(_kq("dat"), _kq("chua_dat", ["sai dấu"]))[0]
        self.assertEqual((b["name"], b["status"], b["seconds"]), ("Claude kiểm ảnh bìa", "done", 2.0))
        self.assertEqual(quy_trinh._buoc_kiem_bia(_kq("bo_qua", ly_do="x"))[0]["status"], "skip")
        self.assertEqual(quy_trinh._buoc_kiem_bia(_kq("chua_dat", ["y"]))[0]["status"], "error")

    def test_lay_ket_qua_kiem_qua_loi_bi_boc(self):
        kq = _kq("chua_dat", ["sai dấu"])
        try:
            try:
                raise lm.AnhBiaChuaDat("chưa đạt", kq)
            except Exception as e:
                raise anh_bia_moi.LoiAnhBia(f"AI không tạo được ảnh bìa mới: {e}") from e
        except anh_bia_moi.LoiAnhBia as boc:
            self.assertIs(quy_trinh._kiem_cua_loi(boc), kq)
        self.assertIsNone(quy_trinh._kiem_cua_loi(RuntimeError("khác")))

    def test_mo_ta_anh_bia_chi_ghi_dat_vao_mo_ta(self):
        info = {"ai_nen": "anh_goc", "ai_khac": 0.3, "kiem": _kq("dat"), "kiem_mo_ta": "Claude kiểm ảnh bìa: đạt"}
        self.assertTrue(quy_trinh._mo_ta_anh_bia(info).endswith(" · Claude kiểm ảnh bìa: đạt"))
        self.assertNotIn("Claude", quy_trinh._mo_ta_anh_bia({**info, "kiem": _kq("bo_qua")}))


if __name__ == "__main__":
    unittest.main()
