"""Ảnh bìa kiểu GHÉP NHÂN VẬT (dung_video/services/tach_nhan_vat.py, `lam_moi_thumbnail.soan_prompt(kieu="ghep")`, `quy_trinh.tao_anh_bia_moi(kieu="nhan_vat")`).

Không cần mô hình ONNX thật: phần dò mặt, nhận dạng mặt, tách người được giả bằng `mock` để kiểm logic chọn người, loại trùng, cắt, bố cục và nối vào quy trình.
Một test chạy mô hình tách thật khi thư mục `Tools\\tach-nhan-vat` có đủ file (bỏ qua nếu không)."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np

from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.ai.services import lam_moi_thumbnail
from backend.dung_video.services import anh_bia_moi, quy_trinh_chuan, tach_nhan_vat as nv
from backend.tu_dong_hoa.services import quy_trinh


def _mat(x, y, w, h, diem=0.95, lech=0.0):
    """Hàng YuNet [x, y, w, h, mắt phải(2), mắt trái(2), mũi(2), mép phải(2), mép trái(2), điểm]; `lech` = mũi lệch khỏi giữa hai mắt theo khoảng cách hai mắt."""
    m1, m2 = (x + w * 0.3, y + h * 0.4), (x + w * 0.7, y + h * 0.4)
    mui = ((m1[0] + m2[0]) / 2 + lech * (m2[0] - m1[0]), y + h * 0.6)
    return np.array([x, y, w, h, *m1, *m2, *mui, x + w * 0.35, y + h * 0.8, x + w * 0.65, y + h * 0.8, diem], dtype="float32")


def _nguoi(w=200, h=300, mat_h=80, mau=(40, 80, 160)):
    """Ảnh cắt giả (BGRA, hình chữ nhật đặc) của một nhân vật."""
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = mau
    rgba[..., 3] = 255
    return {"rgba": rgba, "mat_h": float(mat_h), "mat_cx": w / 2, "mat_cy": mat_h, "day_mo": 0}


class MatDungDuocTest(unittest.TestCase):
    R, C = 1280, 720

    def test_good_face_passes(self):
        self.assertTrue(nv.mat_dung_duoc(_mat(500, 200, 120, 150), self.R, self.C))

    def test_rejects_low_confidence_small_edge_profile_and_low_faces(self):
        casos = {
            "độ tin cậy thấp": _mat(500, 200, 120, 150, diem=0.6),
            "mặt nhỏ (< 10% chiều cao khung)": _mat(500, 200, 40, 50),
            "sát mép trái": _mat(2, 200, 120, 150),
            "sát mép phải": _mat(1280 - 125, 200, 120, 150),
            "đỉnh đầu ra khỏi khung": _mat(500, 20, 120, 150),
            "cằm quá thấp (không còn chỗ cho vai ngực trên đường cắt phụ đề)": _mat(500, 480, 120, 150),
            "mặt nghiêng nhiều": _mat(500, 200, 120, 150, lech=0.8),
        }
        for ten, m in casos.items():
            self.assertFalse(nv.mat_dung_duoc(m, self.R, self.C), ten)


class CatNguoiTest(unittest.TestCase):
    """`cat_nguoi` với mô hình tách giả: mặt nạ do test dựng, để kiểm cách chọn thành phần, xoá người khác, mép trên và mép dưới."""

    def setUp(self):
        self.anh = np.full((720, 1280, 3), 90, np.uint8)
        self.mat = _mat(600, 200, 100, 120)                     # tâm mặt (650, 260); vùng cắt x 360..940, y 0..604

    def _cat(self, nguoi_ra_mat_na, mat_khac=()):
        with mock.patch.object(nv, "_mat_na_nguoi", side_effect=nguoi_ra_mat_na):
            return nv.cat_nguoi(self.anh, self.mat, mat_khac)

    @staticmethod
    def _mn_hop(y0, y1, x0, x1, hang=604, cot=580):
        def f(vung):
            mn = np.zeros(vung.shape[:2], np.float32)
            mn[y0:y1, x0:x1] = 1.0
            return mn
        return f

    def test_cuts_the_person_containing_the_face(self):
        cat = self._cat(self._mn_hop(100, 600, 200, 380))      # trong vùng cắt (gốc x 360, y 0): người ở x 560..740, y 100..600; tâm mặt (290, 260) nằm trong
        self.assertIsNotNone(cat)
        self.assertEqual(cat["rgba"].shape[2], 4)
        self.assertGreater(cat["mat_h"], 0)
        self.assertTrue(0 < cat["mat_cx"] < cat["rgba"].shape[1])

    def test_returns_none_when_nobody_is_found_or_too_small(self):
        self.assertIsNone(self._cat(lambda v: np.zeros(v.shape[:2], np.float32)))
        self.assertIsNone(self._cat(self._mn_hop(250, 262, 280, 300)))             # có người nhưng quá bé so với vùng cắt

    def test_other_detected_faces_are_erased_from_the_mask(self):
        # hai người liền một khối; người thứ hai ở bên phải có mặt dò được -> bị xoá, người đang cắt không dính người kia
        def hai_nguoi(vung):
            mn = np.zeros(vung.shape[:2], np.float32)
            mn[100:600, 200:560] = 1.0                           # một khối rộng: người 1 (đang cắt) + người 2 sát bên phải
            return mn
        khac = _mat(800, 200, 100, 120)                          # mặt người 2 (gốc x 800..900) = trong vùng cắt x 440..540
        voi = self._cat(hai_nguoi, [khac])
        khong = self._cat(hai_nguoi)
        self.assertLess(voi["rgba"].shape[1], khong["rgba"].shape[1], "xoá người khác phải làm ảnh cắt hẹp lại")

    def test_rejects_a_head_cut_off_by_the_top_of_the_frame(self):
        self.mat = _mat(600, 200, 100, 120)                      # y0 = max(0, 200 - 1.7*120) = 0: vùng cắt bắt đầu ở mép trên khung
        self.assertIsNone(self._cat(self._mn_hop(0, 500, 200, 380)))   # mặt nạ chạm hàng đầu tiên = đầu bị khung cắt cụt

    def test_bottom_fade_is_reported_only_when_the_person_reaches_the_cut_line(self):
        cham = self._cat(self._mn_hop(100, 604, 200, 380))       # tràn tới đường cắt (hàng cuối)
        self.assertGreater(cham["day_mo"], 0)
        het = self._cat(self._mn_hop(100, 400, 200, 380))        # tự hết ở giữa vùng
        self.assertEqual(het["day_mo"], 0)


class ChonNhanVatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _khung(self, n):
        out = []
        for i in range(n):
            f = Path(self.tmp.name) / f"k{i}.jpg"
            f.write_bytes(b"x")
            out.append((float(i * 100), f))
        return out

    def _chay(self, mats_theo_khung: dict, vec_theo_mat: dict, cat=lambda a, m, k: _nguoi(), so=3):
        """mats_theo_khung {chỉ số khung: [mat...]}; vec_theo_mat {id(mat): vector}."""
        anh = np.full((720, 1280, 3), 100, np.uint8)
        thu_tu = iter(range(100))
        dem = {"khung": -1}

        def doc(_duong):
            dem["khung"] += 1
            return anh.copy()
        mat_cua = lambda a: mats_theo_khung.get(dem["khung"], [])
        with mock.patch.object(nv, "_doc_anh", side_effect=doc), mock.patch.object(nv, "_do_mat", side_effect=mat_cua), \
                mock.patch.object(nv, "_vec_mat", side_effect=lambda a, m: vec_theo_mat[id(m)]), mock.patch.object(nv, "cat_nguoi", side_effect=cat), \
                mock.patch.object(nv, "chat_luong_mat", side_effect=lambda a, m: float(m[3])):          # chất lượng = chiều cao mặt: rõ nhất = to nhất
            return nv.chon_nhan_vat(self._khung(max(mats_theo_khung) + 1), so)

    @staticmethod
    def _vec(*v):
        a = np.array(v, dtype="float32")
        return a / np.linalg.norm(a)

    def test_picks_distinct_people_best_first_and_skips_the_same_person(self):
        a1, a2, b, c = _mat(300, 200, 120, 150), _mat(300, 200, 100, 130), _mat(500, 200, 110, 140), _mat(700, 200, 90, 120)
        vec = {id(a1): self._vec(1, 0, 0), id(a2): self._vec(0.99, 0.05, 0), id(b): self._vec(0, 1, 0), id(c): self._vec(0, 0, 1)}
        chon, khung = self._chay({0: [a1], 1: [a2], 2: [b], 3: [c]}, vec)
        self.assertEqual([round(float(n["mat"][3])) for n in chon], [150, 140, 120])      # a1 (to nhất), b, c; a2 cùng người với a1 nên bị bỏ
        self.assertEqual(len(khung), 4)

    def test_limits_the_number_of_characters(self):
        mats = [_mat(100 + 150 * i, 200, 100 + i, 130) for i in range(4)]
        vec = {id(m): self._vec(*[1 if j == i else 0 for j in range(4)]) for i, m in enumerate(mats)}
        chon, _ = self._chay({0: mats}, vec, so=2)
        self.assertEqual(len(chon), 2)

    def test_skips_a_candidate_that_cannot_be_cut_out_and_takes_the_next(self):
        a, b = _mat(300, 200, 150, 150), _mat(600, 200, 110, 140)
        vec = {id(a): self._vec(1, 0), id(b): self._vec(0, 1)}
        chon, _ = self._chay({0: [a, b]}, vec, cat=lambda anh, m, k: None if float(m[3]) == 150 else _nguoi())
        self.assertEqual([round(float(n["mat"][3])) for n in chon], [140])

    def test_passes_the_other_faces_of_the_frame_to_the_cutter(self):
        a, b = _mat(300, 200, 150, 150), _mat(700, 200, 110, 140)
        vec = {id(a): self._vec(1, 0), id(b): self._vec(0, 1)}
        thay = []
        self._chay({0: [a, b]}, vec, cat=lambda anh, m, k: (thay.append((float(m[3]), [float(o[3]) for o in k])), _nguoi())[1])
        self.assertEqual(dict((h, tuple(k)) for h, k in thay), {150.0: (140.0,), 140.0: (150.0,)})

    def test_errors_when_no_clear_face(self):
        with self.assertRaises(anh_bia_moi.LoiAnhBia) as e:
            self._chay({0: [_mat(500, 200, 30, 40)], 1: []}, {})
        self.assertIn("rõ mặt", str(e.exception))

    def test_errors_when_faces_exist_but_none_can_be_cut(self):
        a = _mat(300, 200, 150, 150)
        with self.assertRaises(anh_bia_moi.LoiAnhBia) as e:
            self._chay({0: [a]}, {id(a): self._vec(1, 0)}, cat=lambda anh, m, k: None)
        self.assertIn("không tách được", str(e.exception))


class BoCucVaGhepTest(unittest.TestCase):
    def test_layout_puts_the_best_character_in_the_middle_and_draws_it_last(self):
        bc = nv.bo_cuc(3, 1280, 720)
        self.assertEqual(bc[-1][0], 0)                          # người rõ nhất vẽ sau cùng (đè lên hai bên)
        self.assertAlmostEqual(bc[-1][1], 0.5)
        self.assertEqual(sorted(i for i, _, _ in bc), [0, 1, 2])
        self.assertEqual(len(nv.bo_cuc(2, 1280, 720)), 2)
        self.assertEqual(len(nv.bo_cuc(1, 1280, 720)), 1)

    def test_portrait_canvas_uses_at_most_two_characters(self):
        self.assertEqual(len(nv.bo_cuc(3, 720, 1280)), 2)

    def test_compose_has_the_requested_size_and_paints_characters_over_the_blurred_background(self):
        nen = np.full((540, 960, 3), 120, np.uint8)
        anh = nv.ghep([_nguoi(mau=(255, 0, 0)), _nguoi(mau=(0, 255, 0)), _nguoi(mau=(0, 0, 255))], nen, (1280, 720))
        self.assertEqual(anh.size, (1280, 720))
        px = np.asarray(anh)
        gan_day_giua = px[650, 640]                              # BGR (255,0,0) = xanh dương; đổi sang RGB là (0,0,255)
        self.assertGreater(int(gan_day_giua[2]), 200)
        self.assertLess(int(px[10, 640][0]), 140)                # trên đầu nhân vật vẫn là nền mờ tối, không bị tô

    def test_compose_works_for_a_single_character_and_a_portrait_canvas(self):
        nen = np.full((540, 960, 3), 120, np.uint8)
        self.assertEqual(nv.ghep([_nguoi()], nen, (1280, 720)).size, (1280, 720))
        self.assertEqual(nv.ghep([_nguoi(), _nguoi(), _nguoi()], nen, (720, 1280)).size, (720, 1280))

    def test_background_prefers_a_sharp_frame_with_few_faces_and_not_a_dark_one(self):
        tuoi = np.full((100, 100, 3), 120, np.uint8)
        toi = np.zeros((100, 100, 3), np.uint8)
        khung = [{"giay": 1, "anh": tuoi, "net": 50.0, "mat_tong": 0.3}, {"giay": 2, "anh": tuoi, "net": 40.0, "mat_tong": 0.0},
                 {"giay": 3, "anh": toi, "net": 999.0, "mat_tong": 0.0}]
        self.assertEqual(nv.chon_nen(khung)[1], 2)


class ModelVaLoiNhacTest(unittest.TestCase):
    def test_missing_models_are_reported_with_the_folder(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(nv, "THU_MUC_MO_HINH", Path(t)):
            ok, ly_do = nv.san_sang()
            self.assertFalse(ok)
            self.assertIn("Thiếu mô hình", ly_do)
            self.assertIn(t, ly_do)
            with self.assertRaises(anh_bia_moi.LoiAnhBia):
                nv.ghep_tu_video(Path("khong-co.mp4"), 100.0, Path(t) / "ra.jpg")

    def test_composite_prompt_keeps_the_identities_but_rebuilds_the_layout_and_default_prompt_is_unchanged(self):
        ghep = lam_moi_thumbnail.soan_prompt("Tên video", "ghep")
        self.assertIn("KEEP each character's IDENTITY exactly", ghep)          # mặt, tóc, trang phục vẫn phải giữ
        self.assertIn("do NOT give anyone a different face or a different outfit", ghep)
        self.assertIn("Do NOT add any extra person", ghep)
        # 14/11/2026: bố cục ghép chỉ là bản nháp. Bản cũ ép "giữ đúng thứ tự và cỡ" nên ra hàng ba chân dung rời nhau; nay phải dựng lại thành một cảnh, hai người chính cận cảnh.
        self.assertNotIn("same left-to-right order", ghep)
        self.assertNotIn("Do NOT redraw", ghep)
        self.assertIn("must NOT copy", ghep)
        self.assertIn("re-pose, re-scale, overlap, re-order and re-light", ghep)
        self.assertIn("ONE dramatic moment in ONE single place", ghep)
        self.assertIn("two most important characters", ghep)
        self.assertIn("never in a row of equally sized faces", ghep)
        self.assertIn("LIGHT AND COLOR", ghep)
        self.assertIn('"Tên video"', ghep)                       # phần chữ vẫn là tiêu đề mới
        self.assertIn("keep every face in the upper 70% of the frame", ghep)   # chữ ở đáy khung nên đáy phải trống mặt
        self.assertNotIn("Redesign THIS picture", ghep)
        self.assertIn("REMOVE every logo", ghep)                 # dấu mờ kênh gốc dính vào nhân vật vẫn phải bỏ
        self.assertIn("If two cut-outs show the same person, keep only ONE of them", ghep)   # 06/12/2026: vlog một người dẫn ra ảnh ghép cùng một người hai lần
        mac_dinh = lam_moi_thumbnail.soan_prompt("Tên video")
        self.assertEqual(mac_dinh, lam_moi_thumbnail.soan_prompt("Tên video", None))
        self.assertIn("Redesign THIS picture", mac_dinh)
        self.assertNotIn("KEEP each character's IDENTITY exactly", mac_dinh)

    def test_style_does_not_change_the_signature_of_existing_workflows(self):
        item = {"id": "a1", "size": 1}
        goc = {"mode": "original", "langs": ["vi"], "save_product": True, "new_cover": True}
        s0 = quy_trinh_chuan.signatures(item, goc)["newcover"]
        self.assertEqual(quy_trinh_chuan.signatures(item, {**goc, "cover_style": None})["newcover"], s0, "quy trình cũ không được thành STALE")
        self.assertNotEqual(quy_trinh_chuan.signatures(item, {**goc, "cover_style": "nhan_vat"})["newcover"], s0, "đổi kiểu thì ảnh bìa phải làm lại")

    def test_options_accept_only_known_styles(self):
        self.assertEqual(WorkflowOptions(langs=["vi"], cover_style="nhan_vat").cover_style, "nhan_vat")
        self.assertIsNone(WorkflowOptions(langs=["vi"]).cover_style)
        with self.assertRaises(ValueError):
            WorkflowOptions(langs=["vi"], cover_style="khac")

    @unittest.skipUnless(nv.san_sang()[0], "chưa có mô hình ở Tools\\tach-nhan-vat")
    def test_real_segmentation_model_returns_a_mask_of_the_same_size(self):
        mn = nv._mat_na_nguoi(np.random.randint(0, 255, (200, 150, 3), dtype=np.uint8))
        self.assertEqual(mn.shape, (200, 150))
        self.assertTrue(0.0 <= float(mn.min()) and float(mn.max()) <= 1.0)


class NoiVaoQuyTrinhTest(unittest.TestCase):
    """`quy_trinh.tao_anh_bia_moi(kieu="nhan_vat")`: ảnh đính kèm cho AI là ảnh GHÉP (không phải ảnh bìa gốc), lời nhờ là kiểu `ghep`, lỗi ghép thì lỗi (không rơi về kiểu thường)."""

    def setUp(self):
        from PIL import Image
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "YouTube" / "Kenh" / "video.mp4"
        self.khung = self.root / "khung.jpg"
        Image.new("RGB", (1280, 720), (30, 30, 30)).save(self.khung)
        self.items = {"p1": {"id": "p1", "title": "Thành phẩm", "duration": 7578, "product": {"source_id": "s1"}},
                      "s1": {"id": "s1", "title": "Nguồn", "duration": 7554}}
        for p in (mock.patch.object(quy_trinh.lib, "LIBRARY_DIR", self.root), mock.patch.object(quy_trinh.lib, "get_item", side_effect=lambda i: self.items.get(i)),
                  mock.patch.object(quy_trinh.lib, "source_path", side_effect=lambda i, t=None: (str(self.video), "mp4")),
                  mock.patch.object(quy_trinh.lib, "_thumb_path", return_value=self.root / "goc.jpg"), mock.patch.object(quy_trinh.lib, "set_thumb_vi"),
                  mock.patch.object(quy_trinh.gemini_web, "enabled", return_value=True), mock.patch.object(quy_trinh.lam_moi_thumbnail, "META_DU_PHONG", False)):
            p.start()
            self.addCleanup(p.stop)

    def _tao_gia(self, *a, **kw):
        kw["ai"](self.khung, self.root / "ra.jpg")
        return {"giay": 5.0, "khac": 0.3}

    def test_composite_is_what_gemini_receives_with_the_composite_prompt(self):
        with mock.patch.object(quy_trinh.tach_nhan_vat, "ghep_tu_video", return_value={"so_nhan_vat": 3, "giay": [10, 20, 30], "nen_giay": 5, "kich_thuoc": [1280, 720]}) as ghep, \
                mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=self._tao_gia):
            info = quy_trinh.tao_anh_bia_moi("p1", kieu="nhan_vat")
        args = ghep.call_args.args
        self.assertEqual((args[0], args[1], args[3]), (self.video, 7554, (1280, 720)))     # video NGUỒN, thời lượng nguồn, cùng khổ với khung đã chọn
        self.assertEqual(gen.call_args.kwargs["prompt"], lam_moi_thumbnail.them_loi_dan_khung(lam_moi_thumbnail.soan_prompt(None, "ghep"), 1280, 720))   # kèm câu dặn khổ theo khung thành phẩm (15/11/2026)
        self.assertEqual(Path(gen.call_args.args[0]).name, "ghep.jpg")                       # ảnh đính kèm là ảnh ghép, không phải ảnh bìa gốc hay khung hình
        self.assertEqual((info["ai_nen"], info["so_nhan_vat"], info["giay_nhan_vat"]), ("ghep", 3, [10, 20, 30]))

    def test_composite_failure_is_an_error_and_gemini_is_not_called(self):
        with mock.patch.object(quy_trinh.tach_nhan_vat, "ghep_tu_video", side_effect=anh_bia_moi.LoiAnhBia("Không thấy nhân vật nào rõ mặt")), \
                mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=self._tao_gia_bat_buoc):
            with self.assertRaises(anh_bia_moi.LoiAnhBia) as e:
                quy_trinh.tao_anh_bia_moi("p1", kieu="nhan_vat")
        gen.assert_not_called()
        self.assertIn("rõ mặt", str(e.exception))

    def _tao_gia_bat_buoc(self, *a, **kw):
        try:
            kw["ai"](self.khung, self.root / "ra.jpg")
        except anh_bia_moi.LoiAnhBia:                            # như `anh_bia_moi.tao` thật: lỗi của bước ghép (chưa tới AI) giữ nguyên văn
            raise
        except Exception as e:                                   # như `anh_bia_moi.tao` thật khi `ai_bat_buoc`
            raise anh_bia_moi.LoiAnhBia(f"AI không tạo được ảnh bìa mới: {e}") from e

    def test_default_style_still_sends_the_original_cover_with_the_normal_prompt(self):
        with mock.patch.object(quy_trinh.gemini_web, "generate_cover") as gen, mock.patch.object(quy_trinh.anh_bia_moi, "tao", side_effect=self._tao_gia), \
                mock.patch.object(quy_trinh.tach_nhan_vat, "ghep_tu_video") as ghep:
            quy_trinh.tao_anh_bia_moi("p1")
        ghep.assert_not_called()
        self.assertEqual(gen.call_args.kwargs["prompt"], lam_moi_thumbnail.them_loi_dan_khung(lam_moi_thumbnail.soan_prompt(None), 1280, 720))

    def test_make_new_cover_uses_the_workflow_style_and_describes_it(self):
        st = {}
        opts = WorkflowOptions(mode="original", langs=["vi"], save_product=True, new_cover=True, cover_style="nhan_vat")
        with mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value={"giay": 1.0, "ai_nen": "ghep", "so_nhan_vat": 3, "ai_khac": 0.4, "ai_nguon": "gemini", "ghi_chu": None}) as tao, \
                mock.patch.object(quy_trinh, "_mark"), mock.patch.object(quy_trinh, "lay_anh_bia_goc_cua_muc", return_value=(None, "không có ảnh")):
            quy_trinh._make_new_cover("p1", "s1", "Tên", opts, st)
        self.assertEqual(tao.call_args.kwargs["kieu"], "nhan_vat")
        self.assertEqual(st["cover"], "done")
        self.assertIn("ảnh ghép 3 nhân vật", st["cover_info"])


class AnhBiaMoiOCheDoDichTest(unittest.TestCase):
    """Chế độ dịch và lồng tiếng cũng có ảnh bìa mới (kể cả kiểu ghép nhân vật), 11/11/2026: trước đó công tắc chỉ có ở chế độ giữ video gốc."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.video = Path(tmp.name) / "dub.mp4"
        self.video.write_bytes(b"x")
        self.job = {"id": "j1", "files": {"video": [str(self.video)]}, "meta": {"titleVi": "Tên Việt mới", "title": "原名", "isVi": False, "descVi": "mô tả"}}
        self.item = {"id": "s1", "title": "原名", "duration": 600}

    def _luu(self, opts, job=None):
        st = {}
        with mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "pp"}), mock.patch.object(quy_trinh, "_mark") as mark,                 mock.patch.object(quy_trinh, "_make_new_cover") as moi, mock.patch.object(quy_trinh, "_make_thumb_vi") as vi:
            quy_trinh._save_product(job or self.job, self.item, "Quy trình thử", st, opts)
        return st, mark, moi, vi

    def test_new_cover_runs_and_replaces_the_vietnamese_cover_so_it_is_made_once(self):
        opts = WorkflowOptions(langs=["vi"], save_product=True, new_cover=True, cover_style="nhan_vat", thumb_vi=True)
        st, mark, moi, vi = self._luu(opts)
        moi.assert_called_once()
        args, kw = moi.call_args
        self.assertEqual(args[:3], ("pp", "s1", "Tên Việt mới"))
        self.assertIs(kw["co_ten_moi"], True)                      # tên tiếng Việt đã được viết lại thật: chữ trên ảnh là tên đó
        vi.assert_not_called()                                      # không tạo thêm ảnh bìa tiếng Việt (một lượt tạo ảnh của tài khoản)

    def test_title_goes_on_the_image_only_when_it_was_really_rewritten(self):
        opts = WorkflowOptions(langs=["vi"], save_product=True, new_cover=True)
        for meta, mong in (({"titleVi": "Tên", "title": "Tên", "isVi": False}, False), ({"titleVi": "Tên", "title": "Tên", "isVi": True}, False),
                           ({"titleVi": "Tên mới", "title": "原名", "isVi": False}, True)):
            _, _, moi, _ = self._luu(opts, {**self.job, "meta": meta})
            self.assertIs(moi.call_args.kwargs["co_ten_moi"], mong, meta)

    def test_without_new_cover_the_vietnamese_cover_is_made_as_before(self):
        opts = WorkflowOptions(langs=["vi"], save_product=True, thumb_vi=True)
        _, _, moi, vi = self._luu(opts)
        moi.assert_not_called()
        vi.assert_called_once()

    def test_a_failure_before_the_cover_step_does_not_mark_the_product_as_failed(self):
        opts = WorkflowOptions(langs=["vi"], save_product=True, new_cover=True)
        st = {}
        with mock.patch.object(quy_trinh.lib, "add_product", return_value={"id": "pp"}), mock.patch.object(quy_trinh, "_mark") as mark,                 mock.patch.object(quy_trinh, "_make_new_cover", side_effect=RuntimeError("không lấy được ảnh bìa gốc")):
            quy_trinh._save_product(self.job, self.item, "Quy trình thử", st, opts)
        self.assertEqual(st["cover"], "error")
        self.assertNotIn("Không lưu được thành phẩm", st.get("note") or "")
        trang_thai = [(c.args[2], tuple(c.args[3])) for c in mark.call_args_list]
        self.assertIn(("success", ("product",)), trang_thai)
        self.assertIn(("failed", ("newcover",)), trang_thai)
        self.assertNotIn(("failed", ("product",)), trang_thai)

    def test_stage_applies_to_translate_mode_only_when_enabled_and_a_video_is_saved(self):
        dub = {"mode": "dub", "langs": ["vi"], "render": True, "save_product": True}
        bat = lambda o: "newcover" in [s.key for s in quy_trinh_chuan.enabled(o)]
        self.assertFalse(bat(dub))
        self.assertTrue(bat({**dub, "new_cover": True}))
        self.assertFalse(bat({**dub, "new_cover": True, "render": False}), "không dựng video thì không có thành phẩm để làm ảnh bìa")
        self.assertFalse(bat({**dub, "new_cover": True, "save_product": False}))
        self.assertTrue(bat({"mode": "original", "new_cover": True, "save_product": True}), "chế độ giữ video gốc không đổi")

    def test_make_new_cover_title_override(self):
        st = {}
        opts = WorkflowOptions(langs=["vi"], save_product=True, new_cover=True)
        with mock.patch.object(quy_trinh, "lay_anh_bia_goc_cua_muc", return_value=(None, "không có")), mock.patch.object(quy_trinh, "_mark"),                 mock.patch.object(quy_trinh, "tao_anh_bia_moi", return_value={"giay": 1.0, "ai_nen": "khung_hinh"}) as tao:
            quy_trinh._make_new_cover("pp", "s1", "Tên mới", opts, st, co_ten_moi=True)         # không có st["meta"] (chế độ dịch) nhưng người gọi nói tên đã mới
            self.assertEqual(tao.call_args.kwargs["tieu_de"], "Tên mới")
            quy_trinh._make_new_cover("pp", "s1", "Tên gốc", opts, {}, co_ten_moi=False)
            self.assertIsNone(tao.call_args.kwargs["tieu_de"])
            quy_trinh._make_new_cover("pp", "s1", "Tên", opts, {"meta": "done"})                 # đường giữ video gốc: suy từ st["meta"]
            self.assertEqual(tao.call_args.kwargs["tieu_de"], "Tên")


if __name__ == "__main__":
    unittest.main()
