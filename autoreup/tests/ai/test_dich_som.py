"""N1 của docs/memory/toi-uu-quy-trinh.md: dịch nháp SỚM trong lúc hiệu đính chữ OCR còn đang chạy (`dich_som.DichSom`).
Toàn bộ dùng ChatGPT/DeepSeek GIẢ: chưa chạy được với trang chat thật, nên tính năng tắt mặc định (`DUB_DICH_SOM`)."""

import threading
import time
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditSource
from backend.giong_noi.models.long_tieng import DubJob
from backend.ai.services import chat_web, chatgpt_web, dich_dai, dich_som
from backend.giong_noi.services import long_tieng
from backend.kho_video.services import kho
from backend.phu_de.services import doc_chu, hieu_dinh
from backend.tu_dong_hoa.services import quy_trinh

from tests.ho_tro.moi_truong_long_tieng import HAVE_FFMPEG, DubEnvCase
from tests.ai.test_dich_dai import FakeChat, lines


def setUpModule():
    """Cỡ lô thật là 500 dòng (14/11/2026); các test dịch sớm này tính theo lô 30 dòng nên cố định lại cho cả module."""
    p = mock.patch.object(dich_dai, "BATCH", 30)
    p.start()
    unittest.addModuleCleanup(p.stop)


def cho_den_khi(dieu_kien, giay: float = 10.0) -> bool:
    han = time.time() + giay
    while time.time() < han:
        if dieu_kien():
            return True
        time.sleep(0.02)
    return False


def kho_luu_tam():
    """Chỗ lưu giả cho DichSom: {khoá tham số: {khoá lô: các dòng dịch}}."""
    luu: dict = {}
    return luu, {"doc": lambda khoa: dict(luu.get(khoa, {})), "ghi": lambda khoa, d: luu.__setitem__(khoa, dict(d))}


# ------------------------------------------------------------------------------------------------ hiệu đính báo dòng đã chốt
class HieuDinhOnStableTest(unittest.TestCase):
    def chay(self, dong, cac_tra_loi, chunk=4, nho=None):
        """`cac_tra_loi`: mỗi phần tử là dict {số dòng: chữ mới} hoặc Exception cho MỖI LẦN hỏi (hỏng thì thử lại 3 lần, mỗi lần dùng một phần tử)."""
        it = iter(cac_tra_loi)
        da_hoi: list = []

        def hoi(items, before, after, lang, lo, hi):
            da_hoi.append((lo, hi))
            v = next(it, {})
            if isinstance(v, Exception):
                raise v
            return v
        nhan: list = []
        for p in (mock.patch.object(hieu_dinh, "_ask_fixes", hoi), mock.patch.object(hieu_dinh, "CHUNK", chunk),
                  mock.patch.object(chat_web, "reset_session"), mock.patch.object(dich_dai, "RETRY_PAUSE", 0)):
            p.start()
            self.addCleanup(p.stop)
        out, stats = hieu_dinh.proofread([[float(i), 1.0, t] for i, t in enumerate(dong)], "zh", on_stable=nhan.append, **({"nho": nho} if nho else {}))
        return out, stats, nhan, da_hoi

    def test_each_chunk_reports_its_final_lines_in_order_and_together_they_are_the_result(self):
        dong = [f"第{i}句话" for i in range(10)]
        out, stats, nhan, _ = self.chay(dong, [])
        self.assertEqual(nhan, [dong[0:4], dong[4:8], dong[8:10]])
        self.assertEqual([t for lo in nhan for t in lo], [c[2] for c in out])

    def test_fixed_and_removed_lines_are_what_gets_reported(self):
        dong = ["第一句话", "我要5O只", "第三句话", "ǁ ǁ ¦", "第五句话", "第六句话", "第七句话", "第八句话", "第九句话", "第十句话", "第十一句", "第十二句"]
        out, stats, nhan, _ = self.chay(dong, [{1: "我要50只", 3: ""}], chunk=10)
        self.assertEqual(stats["fixed"], 1)
        self.assertEqual(stats["removed"], 1)
        self.assertEqual(nhan[0], ["第一句话", "我要50只", "第三句话", "第五句话", "第六句话", "第七句话", "第八句话", "第九句话", "第十句话"])   # dòng 3 bị xoá, dòng 1 đã sửa
        self.assertEqual([t for lo in nhan for t in lo], [c[2] for c in out])

    def test_a_failed_chunk_keeps_the_ocr_text_and_is_still_reported(self):
        dong = [f"第{i}句话" for i in range(8)]
        loi = chat_web.WebChatError("hết lượt")
        out, stats, nhan, _ = self.chay(dong, [{}, loi, loi, loi])        # đoạn 1 tốt; đoạn 2 hỏng cả 3 lần thử
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(nhan, [dong[0:4], dong[4:8]])
        self.assertEqual([t for lo in nhan for t in lo], [c[2] for c in out])

    def test_after_the_stop_the_unreported_lines_are_still_in_the_final_result(self):
        dong = [f"第{i}句话" for i in range(16)]
        loi = chat_web.WebChatError("hết lượt")
        out, stats, nhan, _ = self.chay(dong, [{}] + [loi] * 6)             # đoạn 1 tốt, đoạn 2 và 3 hỏng liền nhau thì dừng
        self.assertTrue(stats["stopped"])
        self.assertEqual(len(nhan), 3)
        self.assertEqual([t for lo in nhan for t in lo], dong[:12])        # đoạn 4 không được báo
        self.assertEqual([c[2] for c in out], dong, "kết quả cuối vẫn đủ 16 dòng: người gọi lấy phần chưa báo từ đây")

    def test_chunks_reused_from_the_saved_state_are_reported_too(self):
        dong = [f"第{i}句话" for i in range(8)]
        store: dict = {}
        nho = {"doc": lambda: dict(store), "ghi": lambda d: (store.clear(), store.update(d))}
        self.chay(dong, [], nho=nho)
        out, _, nhan, da_hoi = self.chay(dong, [], nho=nho)
        self.assertEqual(da_hoi, [], "chạy lại: không hỏi trang chat nữa")
        self.assertEqual(nhan, [dong[0:4], dong[4:8]])

    def test_a_failing_receiver_never_breaks_the_proofreading(self):
        dong = [f"第{i}句话" for i in range(6)]
        for p in (mock.patch.object(hieu_dinh, "_ask_fixes", lambda *a: {}), mock.patch.object(hieu_dinh, "CHUNK", 3)):
            p.start()
            self.addCleanup(p.stop)

        def hong(_):
            raise RuntimeError("bộ dịch hỏng")
        out, _ = hieu_dinh.proofread([[float(i), 1.0, t] for i, t in enumerate(dong)], "zh", on_stable=hong)
        self.assertEqual([c[2] for c in out], dong)


# ------------------------------------------------------------------------------------------------ khoá theo chuỗi nội dung
class KhoaChuoiTest(unittest.TestCase):
    def test_a_batch_key_depends_on_every_batch_before_it(self):
        goc = dich_dai.khoa_tham_so("vi", None, None, None)
        a = [f"dong{i}" for i in range(30)]
        b = [f"tiep{i}" for i in range(30)]
        khoa_b = dich_dai.khoa_lo(dich_dai.khoa_lo(goc, a), b)
        a2 = list(a)
        a2[5] = "KHAC"
        self.assertNotEqual(khoa_b, dich_dai.khoa_lo(dich_dai.khoa_lo(goc, a2), b), "đổi một dòng ở lô đầu phải làm đổi khoá của lô sau (lô sau dùng bản dịch lô trước làm ngữ cảnh)")
        self.assertEqual(khoa_b, dich_dai.khoa_lo(dich_dai.khoa_lo(goc, list(a)), list(b)))

    def test_every_translation_parameter_changes_the_root_key(self):
        goc = dich_dai.khoa_tham_so("vi", "phim", "ghi chú", "bối cảnh")
        for khac in (("en", "phim", "ghi chú", "bối cảnh"), ("vi", "khac", "ghi chú", "bối cảnh"), ("vi", "phim", "KHÁC", "bối cảnh"), ("vi", "phim", "ghi chú", "khác")):
            self.assertNotEqual(goc, dich_dai.khoa_tham_so(*khac), khac)
        self.assertEqual(goc, dich_dai.khoa_tham_so("vi", "phim", " ghi chú ", "bối cảnh"), "khoảng trắng thừa ở ghi chú không làm đổi khoá")

    def test_reading_back_returns_the_continuous_prefix_that_matches(self):
        dong = [f"nguon{i}" for i in range(70)]
        goc = dich_dai.khoa_tham_so("vi", None, None, None)
        luu: dict = {}
        truoc = goc
        for lo in range(0, 60, 30):                                          # chỉ hai lô đầu có bản dịch
            khoa = dich_dai.khoa_lo(truoc, dong[lo:lo + 30])
            luu[khoa] = [f"vi:{t}" for t in dong[lo:lo + 30]]
            truoc = khoa
        self.assertEqual(dich_dai.doc_ban_nhap_som(luu, dong, goc), [f"vi:{t}" for t in dong[:60]])
        self.assertEqual(dich_dai.doc_ban_nhap_som(luu, dong, dich_dai.khoa_tham_so("en", None, None, None)), [], "tham số khác: không dùng")
        sai = list(dong)
        sai[40] = "lời đã đổi"
        self.assertEqual(dich_dai.doc_ban_nhap_som(luu, sai, goc), [f"vi:{t}" for t in dong[:30]], "lô 2 đổi chữ: chỉ còn dùng được lô 1")
        luu[dich_dai.khoa_lo(goc, dong[:30])] = ["thiếu dòng"]                # lô sai độ dài bị bỏ
        self.assertEqual(dich_dai.doc_ban_nhap_som(luu, dong, goc), [])
        self.assertEqual(dich_dai.doc_ban_nhap_som({}, dong, goc), [])

    def test_one_batch_uses_the_last_lines_as_context_and_gives_none_when_the_page_fails(self):
        chat = FakeChat()
        for p in (mock.patch.object(dich_dai, "_translate_chatgpt", chat.web), mock.patch.object(chatgpt_web, "quen_cuoc_van_ban"), mock.patch.object(dich_dai, "RETRY_PAUSE", 0),
                  mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        dong = lines(70)
        out = ["vi:" + t for t in dong[:30]]
        kq = dich_dai.dich_nhap_mot_lo(dong, out, 30, "vi", None, None)
        self.assertEqual(kq, ["vi:" + t for t in dong[30:60]])
        self.assertIn("CONTEXT ONLY", chat.calls[0][0])
        self.assertIn("vi:nguon29", chat.calls[0][0])                      # dòng cuối lô trước làm ngữ cảnh
        loi = FakeChat(fail_calls={1, 2, 3})
        with mock.patch.object(dich_dai, "_translate_chatgpt", loi.web):
            self.assertIsNone(dich_dai.dich_nhap_mot_lo(dong, out, 30, "vi", None, None))


# ------------------------------------------------------------------------------------------------ bộ dịch nền
class DichSomTest(unittest.TestCase):
    def setUp(self):
        self.chat = FakeChat()
        for p in (mock.patch.object(dich_dai, "_translate_chatgpt", self.chat.web), mock.patch.object(chatgpt_web, "quen_cuoc_van_ban"),
                  mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True),    # dịch nháp chỉ gọi ChatGPT khi nó sẵn sàng (không thì DeepSeek / API key)
                  mock.patch.object(dich_dai, "RETRY_PAUSE", 0)):
            p.start()
            self.addCleanup(p.stop)
        self.luu, self.nho = kho_luu_tam()

    def tao(self, **kw) -> dich_som.DichSom:
        som = dich_som.DichSom(kw.pop("target", "vi"), kw.pop("genre", None), kw.pop("note", None), kw.pop("video", None), self.nho, **kw)
        self.addCleanup(som.dung)
        return som

    def test_only_full_batches_are_translated_while_streaming_and_the_tail_waits_for_the_end(self):
        som = self.tao()
        dong = lines(40)
        som.them(dong[:20])
        time.sleep(0.3)
        self.assertEqual(self.chat.n, 0, "chưa đủ một lô 30 dòng: chưa dịch")
        som.them(dong[20:])
        self.assertTrue(cho_den_khi(lambda: self.chat.n == 1), "đủ 30 dòng là dịch ngay lô đầu")
        time.sleep(0.3)
        self.assertEqual(self.chat.n, 1, "10 dòng còn lại chưa đủ lô: đợi tới khi báo hết lời")
        som.xong(dong)
        self.assertTrue(som.cho(10))
        self.assertEqual(self.chat.n, 2)
        self.assertEqual(som.out, ["vi:" + t for t in dong])
        self.assertEqual(som.so_lo_moi, 2)

    def test_each_batch_is_saved_as_it_finishes_and_the_job_side_can_read_all_of_it(self):
        som = self.tao()
        dong = lines(70)
        som.them(dong)
        som.xong(dong)
        self.assertTrue(som.cho(10))
        khoa = som.khoa_goc
        self.assertEqual(len(self.luu[khoa]), 3)                              # 30 + 30 + 10
        self.assertEqual(dich_dai.doc_ban_nhap_som(self.luu[khoa], dong, khoa), ["vi:" + t for t in dong])

    def test_a_second_run_reuses_the_saved_batches_without_asking_again(self):
        dong = lines(70)
        a = self.tao()
        a.them(dong)
        a.xong(dong)
        a.cho(10)
        da_hoi = self.chat.n
        b = self.tao()
        b.them(dong)
        b.xong(dong)
        self.assertTrue(b.cho(10))
        self.assertEqual(self.chat.n, da_hoi, "chạy lại: không hỏi trang chat nữa")
        self.assertEqual((b.so_lo_moi, b.so_lo_dung_lai), (0, 3))
        self.assertEqual(b.out, a.out)

    def test_a_page_failure_stops_quietly_and_saves_nothing_wrong(self):
        self.chat.fail_calls = {1, 2, 3}
        som = self.tao()
        dong = lines(40)
        som.them(dong)
        self.assertTrue(cho_den_khi(lambda: not som._luong.is_alive()))
        self.assertEqual(som.ly_do_dung, "trang chat lỗi")
        self.assertEqual(self.luu, {}, "lô hỏng không được lưu")

    def test_cancel_stops_the_translator(self):
        da_huy = threading.Event()

        def check():
            if da_huy.is_set():
                raise RuntimeError("Đã huỷ")
        som = self.tao(check=check)
        da_huy.set()
        som.them(lines(40))
        self.assertTrue(cho_den_khi(lambda: not som._luong.is_alive()))
        self.assertEqual(som.ly_do_dung, "RuntimeError")
        self.assertEqual(self.chat.n, 0)

    def test_final_lines_that_differ_from_what_was_received_stop_it(self):
        som = self.tao()
        dong = lines(35)
        som.them(dong)
        self.assertTrue(cho_den_khi(lambda: self.chat.n == 1))
        som.xong(lines(33) + ["khác", "hẳn"])                                 # hiệu đính cuối đổi phần đã nhận
        self.assertTrue(cho_den_khi(lambda: not som._luong.is_alive()))
        self.assertEqual(som.ly_do_dung, "lời cuối khác phần đã nhận")

    def test_waiting_has_a_deadline_and_stops_a_stuck_translator(self):
        giu = threading.Event()
        self.addCleanup(giu.set)

        def treo(*a, **kw):
            giu.wait(20)
            return None
        with mock.patch.object(dich_dai, "dich_nhap_mot_lo", treo):
            som = self.tao()
            som.them(lines(30))
            som.xong(lines(30))
            self.assertFalse(som.cho(0.3), "bộ dịch treo: hết hạn thì bỏ, bước dịch chính tự dịch")
            self.assertEqual(som.ly_do_dung, "quá hạn chờ")
            giu.set()

    def test_lines_are_cut_to_300_characters_like_the_job_does_before_keying(self):
        som = self.tao()
        som.them(["x" * 400] * 3)
        self.assertEqual(len(som._dong[0]), dich_som.CHU_TOI_DA)

    def test_every_parameter_of_the_translation_is_part_of_the_key(self):
        a, b = self.tao(genre="phim"), self.tao(genre="khac")
        self.assertNotEqual(a.khoa_goc, b.khoa_goc)
        self.assertEqual(dich_som.ten_diem_dung("zh-CN"), "dich_som_zhcn", "tên điểm dừng chỉ chữ thường và số: Kho từ chối `zh-CN`")


class BatDauTest(unittest.TestCase):
    CFG = {"target": "vi", "genre": None, "note": None, "video": None}

    def goi(self, so_dong=100, cfg=CFG, bat=True, engine="chatgpt", san_sang=True, nho=True):
        with mock.patch.object(dich_som, "DICH_SOM", bat), mock.patch.object(dich_som, "current_engine", return_value=engine), \
                mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=san_sang), mock.patch.object(dich_som, "DichSom") as lop:
            kq = dich_som.bat_dau(cfg, so_dong, kho_luu_tam()[1] if nho else None)
            return kq, lop

    def test_starts_only_when_every_condition_holds(self):
        kq, lop = self.goi()
        self.assertIs(kq, lop.return_value)
        lop.assert_called_once()
        for ten, kw in (("công tắc tắt (mặc định)", {"bat": False}), ("lời ngắn: đường dịch từng lô", {"so_dong": 30}), ("trình dịch không phải ChatGPT", {"engine": "api"}),
                        ("ChatGPT chưa sẵn sàng", {"san_sang": False}), ("không có chỗ lưu", {"nho": False}), ("không có cấu hình", {"cfg": None}), ("không có ngôn ngữ đích", {"cfg": {"target": ""}})):
            with self.subTest(ten):
                kq, lop = self.goi(**kw)
                self.assertIsNone(kq)
                lop.assert_not_called()

    def test_it_is_off_by_default(self):
        self.assertFalse(dich_som.DICH_SOM, "tắt mặc định cho tới khi chạy thử với ChatGPT thật")


# ------------------------------------------------------------------------------------------------ nối vào luồng lấy lời gốc của quy trình
class DocChuTichHopTest(unittest.TestCase):
    """`quy_trinh._read_hard_subs` với đọc chữ giả, hiệu đính THẬT (hỏi trang chat giả) và bộ dịch nền thật (ChatGPT giả)."""

    ITEM = {"id": "a1", "size": 1}
    HARD = {"pos": "bottom", "lang": "zh"}

    def setUp(self):
        self.chat = FakeChat()
        self.ck: dict = {}
        self.dong = [f"第{i}句话啊" for i in range(70)]
        cues = [[float(i), 1.0, t] for i, t in enumerate(self.dong)]
        self.patches = [
            mock.patch.object(doc_chu, "run_ocr", return_value={"cues": cues, "lang": "zh", "by": "grok", "failed": False}),
            mock.patch.object(hieu_dinh, "_ask_fixes", lambda *a: {}), mock.patch.object(hieu_dinh, "CHUNK", 30),
            mock.patch.object(dich_dai, "_translate_chatgpt", self.chat.web), mock.patch.object(chatgpt_web, "quen_cuoc_van_ban"),
            mock.patch.object(dich_dai, "RETRY_PAUSE", 0), mock.patch.object(chat_web, "reset_session"),
            mock.patch.object(dich_som, "current_engine", return_value="chatgpt"), mock.patch.object(chatgpt_web, "van_ban_san_sang", return_value=True),
            mock.patch.object(quy_trinh.lib, "get_checkpoint", lambda item, ten, khoa: dict((self.ck.get((item, ten)) or {}).get("don_vi", {})) if (self.ck.get((item, ten)) or {}).get("khoa") == khoa else {}),
            mock.patch.object(quy_trinh.lib, "save_checkpoint", lambda item, ten, khoa, don_vi: self.ck.__setitem__((item, ten), {"khoa": khoa, "don_vi": dict(don_vi)}) or True),
            mock.patch.object(quy_trinh.lib, "clear_checkpoint", lambda item, ten: self.ck.pop((item, ten), None) and None),
            mock.patch.object(quy_trinh.lib, "save_cues"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    CFG = {"target": "vi", "genre": None, "note": None, "video": None}

    def test_translation_runs_during_proofreading_and_is_finished_when_the_cues_come_back(self):
        with mock.patch.object(dich_som, "DICH_SOM", True):
            lang, cues = quy_trinh._read_hard_subs(self.ITEM, self.HARD, None, dich_som_cfg=self.CFG)
        self.assertEqual([c[2] for c in cues], self.dong)
        self.assertEqual(self.chat.n, 3, "70 dòng = 3 lô, đã dịch xong TRƯỚC khi hàm trả lời gốc")
        ten = dich_som.ten_diem_dung("vi")
        khoa = dich_dai.khoa_tham_so("vi", None, None, None)
        self.assertEqual(dich_dai.doc_ban_nhap_som(self.ck[("a1", ten)]["don_vi"], self.dong, khoa), ["vi:" + t for t in self.dong])

    def test_default_off_translates_nothing_and_returns_the_same_cues(self):
        lang, cues = quy_trinh._read_hard_subs(self.ITEM, self.HARD, None, dich_som_cfg=self.CFG)
        self.assertEqual(self.chat.n, 0)
        self.assertEqual([c[2] for c in cues], self.dong)
        self.assertNotIn(("a1", dich_som.ten_diem_dung("vi")), self.ck)

    def test_without_the_option_the_old_signature_is_untouched(self):
        lang, cues = quy_trinh._read_hard_subs(self.ITEM, self.HARD, None)
        self.assertEqual((lang, self.chat.n), ("zh", 0))

    def test_a_cancel_during_proofreading_stops_the_background_translator(self):
        huy = {"cancel": False}
        da_goi = []

        def hoi(items, before, after, lang, lo, hi):
            da_goi.append(lo)
            if len(da_goi) == 2:
                huy["cancel"] = True
                raise RuntimeError("Đã huỷ")
            return {}
        run = {"cancel": False, "pre_job": None}
        with mock.patch.object(dich_som, "DICH_SOM", True), mock.patch.object(hieu_dinh, "_ask_fixes", hoi):
            with self.assertRaises(RuntimeError):
                quy_trinh._read_hard_subs(self.ITEM, self.HARD, run, dich_som_cfg=self.CFG)
        self.assertTrue(cho_den_khi(lambda: not any(t.name == "clipnest-dich-som" and t.is_alive() for t in threading.enumerate())), "luồng dịch nền phải dừng khi hiệu đính bị huỷ")

    def test_build_request_gives_the_translator_the_same_parameters_as_the_main_translation(self):
        """Khoá lô phải giống bước dịch chính: tham số do `_build_request` dựng phải khớp những gì `long_tieng._work` dùng (thể loại, ghi chú, ngôn ngữ đích, phần giới thiệu video)."""
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        from backend.ai.services.dich import video_context
        item = {"id": "a1", "platform": "Bilibili", "title": "Tên gốc", "description": "Mô tả gốc", "duration": 60, "size": 1, "rel": "x.mp4", "hard_subs": True}
        thay: dict = {}

        def gather(it, pref, run, **kw):
            thay.update(kw)
            return [[0.0, 1.0, "你好"]], "zh", "ocr"
        opts = WorkflowOptions(langs=["vi"], genre="phim", style_note="xưng hô mình")
        with mock.patch.object(dich_som, "DICH_SOM", True), mock.patch.object(quy_trinh, "gather_cues", gather), \
                mock.patch.object(quy_trinh, "_audio_path_of", return_value="x.mp4"), mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=("Tên", "Mô tả")), \
                mock.patch.object(quy_trinh, "_nho_chuoi"), mock.patch.object(quy_trinh.lib, "get_meta_tags", return_value=None), \
                mock.patch.object(quy_trinh, "_speaker_gender", return_value=("Female", None, None)), mock.patch.object(quy_trinh, "_cue_genders", return_value=(None, None)), \
                mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=None):
            quy_trinh._build_request(item, opts)
        self.assertEqual(thay["dich_som_cfg"], {"target": "vi", "genre": "phim", "note": "xưng hô mình", "video": video_context("Tên gốc", "Mô tả gốc")})
        thay.clear()
        with mock.patch.object(dich_som, "DICH_SOM", True), mock.patch.object(quy_trinh, "gather_cues", gather), \
                mock.patch.object(quy_trinh, "_audio_path_of", return_value="x.mp4"), mock.patch.object(quy_trinh.lib, "get_meta_vi", return_value=("Tên", "Mô tả")), \
                mock.patch.object(quy_trinh, "_nho_chuoi"), mock.patch.object(quy_trinh.lib, "get_meta_tags", return_value=None), \
                mock.patch.object(quy_trinh, "_speaker_gender", return_value=("Female", None, None)), mock.patch.object(quy_trinh, "_cue_genders", return_value=(None, None)), \
                mock.patch.object(quy_trinh, "_goi_y_hashtag", return_value=None):
            quy_trinh._build_request(item, WorkflowOptions(langs=["en"]))
        self.assertNotIn("dich_som_cfg", thay, "quy trình không dịch ra tiếng Việt thì không dịch sớm")


# ------------------------------------------------------------------------------------------------ tác vụ lồng tiếng dùng lại phần đã dịch sớm
@unittest.skipUnless(HAVE_FFMPEG, "cần ffmpeg và ffprobe")
class TacVuDungLaiBanDichSomTest(DubEnvCase):
    N = 70
    VAN_BAN_SAN_SANG = True        # dịch nháp chỉ gọi `_translate_chatgpt` (đã giả) khi ChatGPT sẵn sàng; không thì rơi xuống DeepSeek thật

    def setUp(self):
        super().setUp()
        self.chat = FakeChat()
        self.cues = [[i * 0.05, 0.05, f"句{i}"] for i in range(self.N)]
        # KHÔNG patch `chatgpt_web.van_ban_san_sang` ở đây: `DubEnvCase.setUp` đã patch nó thành False (để test không chạm ChatGPT thật của máy). Patch lại cùng thuộc tính trong
        # `setUp` của lớp con làm hai patch chồng nhau; `tearDown` của lớp cha chạy TRƯỚC `addCleanup` nên patch của lớp con được gỡ sau cùng và khôi phục về bản giả của lớp cha:
        # bản giả đó rò sang MỌI test sau (đã làm hỏng `test_noi_dung...van_ban_switch...`). Không cần: POLISH_ENABLED tắt nên `translate_series` không gọi hàm này.
        # `_fit_available` tắt thêm để bước rút gọn dòng dài không bao giờ hỏi ChatGPT/DeepSeek thật.
        for p in (mock.patch.object(dich_som, "DICH_SOM", True), mock.patch.object(dich_dai, "_translate_chatgpt", self.chat.web), mock.patch.object(chatgpt_web, "quen_cuoc_van_ban"),
                  mock.patch.object(dich_dai, "RETRY_PAUSE", 0), mock.patch.object(dich_dai, "POLISH_ENABLED", False),
                  mock.patch.object(long_tieng, "current_engine", return_value="chatgpt"), mock.patch.object(long_tieng, "_fit_available", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def dich_som_san(self, bao_nhieu: int, **tham_so):
        """Chạy bộ dịch sớm THẬT với Kho thật của bài test, cho `bao_nhieu` dòng đầu, rồi dừng."""
        ten = dich_som.ten_diem_dung("vi")
        nho = {"doc": lambda khoa: kho.get_checkpoint("a1", ten, khoa), "ghi": lambda khoa, d: kho.save_checkpoint("a1", ten, khoa, d)}
        som = dich_som.DichSom("vi", tham_so.get("genre"), None, None, nho)
        dong = [c[2] for c in self.cues][:bao_nhieu]
        som.them(dong)
        if bao_nhieu >= self.N:
            som.xong(dong)
        self.assertTrue(cho_den_khi(lambda: len(som.out) >= (bao_nhieu // 30) * 30 if bao_nhieu < self.N else not som._luong.is_alive()), "bộ dịch sớm phải làm xong phần đủ lô")
        som.dung()
        return som

    def chay_tac_vu(self, **kw) -> dict:
        req = DubJob(video=EditSource(kind="library", ref="a1"), cues=self.cues, src_lang="zh", langs=["vi"], keep_original=False, name="thu", duration=8, **kw)
        return self.wait_job(long_tieng.create_dub_job(req))

    def test_job_translates_nothing_when_every_batch_was_translated_early(self):
        self.dich_som_san(self.N)
        da_hoi = self.chat.n
        self.assertEqual(da_hoi, 3)
        job = self.chay_tac_vu()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.chat.n, da_hoi, "bước dịch chính không hỏi ChatGPT thêm lần nào")
        self.assertEqual(kho.get_translation("a1", "vi", long_tieng._translation_key([c[2] for c in self.cues], "vi", None, None), self.N), ["vi:" + c[2] for c in self.cues])
        self.assertEqual(kho.get_checkpoint("a1", dich_som.ten_diem_dung("vi"), dich_dai.khoa_tham_so("vi", None, None, None)), {}, "dịch xong thì dọn các lô dịch sớm")

    def test_job_translates_only_the_missing_tail(self):
        self.dich_som_san(65)                                                    # 2 lô đầu (60 dòng) đã có; 5 dòng cuối chưa dịch
        da_hoi = self.chat.n
        self.assertEqual(da_hoi, 2)
        job = self.chay_tac_vu()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.chat.n - da_hoi, 1, "chỉ dịch nốt lô cuối (10 dòng)")
        texts = kho.get_translation("a1", "vi", long_tieng._translation_key([c[2] for c in self.cues], "vi", None, None), self.N)
        self.assertEqual(texts, ["vi:" + c[2] for c in self.cues])

    def test_early_batches_with_other_parameters_are_never_reused(self):
        self.dich_som_san(self.N, genre="khac")                                  # dịch sớm với thể loại khác thể loại của tác vụ
        da_hoi = self.chat.n
        job = self.chay_tac_vu()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.chat.n - da_hoi, 3, "khoá không khớp: dịch lại cả 3 lô, không dùng nhầm bản của thể loại khác")

    def test_switch_off_ignores_the_early_batches(self):
        self.dich_som_san(self.N)
        da_hoi = self.chat.n
        with mock.patch.object(dich_som, "DICH_SOM", False):
            job = self.chay_tac_vu()
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(self.chat.n - da_hoi, 3, "tắt công tắc: bước dịch chính chạy y như trước")


if __name__ == "__main__":
    unittest.main()
