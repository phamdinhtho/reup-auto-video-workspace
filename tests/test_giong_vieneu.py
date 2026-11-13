"""Giọng VieNeu (services/giong_noi/giong_vieneu.py): chọn giọng mặc định, giao thức tiến trình con, nối vào lồng tiếng (dub.py).
Dùng một worker giả (không cần mô hình thật, không cần Python 3.12)."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.services.giong_noi import long_tieng, giong_vieneu

# Worker giả nói đúng giao thức của worker_vieneu.py: ghi file wav 0,5 giây; văn bản chứa "LOI" thì báo lỗi dòng,
# "CHET" thì tự thoát (để thử khởi động lại)
STUB = r'''
import json, os, sys, time, wave
print(json.dumps({"ready": True, "voices": ["Trúc Ly"]}), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    if os.environ.get("STUB_PIDS"):
        with open(os.environ["STUB_PIDS"], "a") as f:
            f.write(str(os.getpid()) + "\n")
    if "CHAM" in r["text"]:
        time.sleep(0.5)
    if "CHET" in r["text"]:
        sys.exit(1)
    if "LOI" in r["text"]:
        print(json.dumps({"id": r["id"], "ok": False, "error": "x"}), flush=True)
        continue
    with wave.open(r["out"], "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x00\x01" * 12000)
    print(json.dumps({"id": r["id"], "ok": True}), flush=True)
'''


class VieneuEnv(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        model = self.root / "model"
        (model / "main" / "onnx_update").mkdir(parents=True)
        (model / "codec").mkdir()
        (model / "main" / "onnx_update" / "vieneu_prefill.onnx").write_bytes(b"x")
        (model / "codec" / "moss_audio_tokenizer_decode_full.onnx").write_bytes(b"x")
        self.stub = self.root / "stub_worker.py"
        self.stub.write_text(STUB, encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {"VIENEU_PYTHON": sys.executable, "VIENEU_MODEL_DIR": str(model)})
        self.env.start()
        os.environ.pop("VIENEU", None)
        self._dat_lai_nhom()                    # nhóm tiến trình là trạng thái chung của module: mỗi test dựng lại theo VIENEU_WORKERS
        self.worker = mock.patch.object(giong_vieneu, "TEP_WORKER", self.stub)
        self.worker.start()

    def _dat_lai_nhom(self):
        giong_vieneu._tat_tien_trinh()
        giong_vieneu._nhom.clear()
        while not giong_vieneu._ranh.empty():
            giong_vieneu._ranh.get_nowait()

    def tearDown(self):
        self._dat_lai_nhom()
        self.worker.stop()
        self.env.stop()
        self.tmp.cleanup()


class CatalogTest(VieneuEnv):
    def test_mo_du_25_giong_ba_giong_dau_la_giong_da_chon_va_mac_dinh_theo_gioi_tinh(self):
        names = [v["name"] for v in giong_vieneu.danh_sach_catalog()]
        self.assertEqual(names[:3], ["vieneu:Trúc Ly", "vieneu:Adam bựa", "vieneu:Thiện Minh"])
        self.assertEqual((len(names), len(set(names))), (25, 25))
        self.assertEqual(giong_vieneu.giong_mac_dinh("Female"), "vieneu:Trúc Ly")
        self.assertEqual(giong_vieneu.giong_mac_dinh("Male"), "vieneu:Adam bựa")
        self.assertEqual(giong_vieneu.nhan_giong("vieneu:Trúc Ly"), "Trúc Ly")

    def test_moi_giong_co_vung_va_phong_cach_de_giao_dien_chia_nhom(self):
        cat = giong_vieneu.danh_sach_catalog()
        for v in cat:
            self.assertIn(v["style"], giong_vieneu.PHONG_CACH, v["name"])
            self.assertIn(v["region"], ("Bắc", "Trung", "Nam"), v["name"])
        self.assertEqual({g: sum(1 for v in cat if v["gender"] == g) for g in ("Female", "Male")}, {"Female": 11, "Male": 14})
        self.assertEqual({v["style"] for v in cat}, set(giong_vieneu.PHONG_CACH), "nhóm nào cũng có giọng")
        thien_minh = next(v for v in cat if v["name"] == "vieneu:Thiện Minh")
        self.assertEqual((thien_minh["region"], thien_minh["style"]), ("Bắc", "Kể chuyện"))

    def test_chua_cau_hinh_hoac_tat_thi_khong_dung(self):
        with mock.patch.dict(os.environ, {"VIENEU": "0"}):
            self.assertFalse(giong_vieneu.san_sang())
            self.assertEqual(giong_vieneu.danh_sach_catalog(), [])
        with mock.patch.dict(os.environ, {"VIENEU_PYTHON": str(self.root / "khong-co.exe")}):
            self.assertFalse(giong_vieneu.san_sang())
        with mock.patch.dict(os.environ, {"VIENEU_MODEL_DIR": str(self.root / "khong-co")}):
            self.assertFalse(giong_vieneu.san_sang())

    def test_chi_nhan_giong_trong_danh_sach(self):
        self.assertTrue(giong_vieneu.giong_hop_le("vieneu:Adam bựa"))
        self.assertTrue(giong_vieneu.giong_hop_le("vieneu:Quang Sơn"))        # đã mở đủ 25 giọng của mô hình (13/11/2026)
        self.assertFalse(giong_vieneu.giong_hop_le("vieneu:Giọng Không Có"))   # tên tuỳ ý không có trong danh sách thì bị từ chối
        self.assertFalse(giong_vieneu.giong_hop_le("vi-VN-HoaiMyNeural"))

    def test_chon_giong_trong_dub(self):
        edge = [{"ShortName": "vi-VN-HoaiMyNeural", "Locale": "vi-VN", "Gender": "Female"},
                {"ShortName": "vi-VN-NamMinhNeural", "Locale": "vi-VN", "Gender": "Male"},
                {"ShortName": "en-US-JennyNeural", "Locale": "en-US", "Gender": "Female"}]
        self.assertEqual(long_tieng._pick_voice(edge, "vi-VN", "Female"), "vieneu:Trúc Ly")
        self.assertEqual(long_tieng._pick_voice(edge, "vi-VN", "Male"), "vieneu:Adam bựa")
        self.assertEqual(long_tieng._pick_voice(edge, "en-US", "Female"), "en-US-JennyNeural")      # ngôn ngữ khác không đổi
        self.assertTrue(long_tieng._voice_ok(edge, "vi", "vieneu:Thiện Minh"))
        self.assertFalse(long_tieng._voice_ok(edge, "en", "vieneu:Thiện Minh"))                      # chỉ dành cho tiếng Việt
        self.assertTrue(long_tieng._voice_ok(edge, "vi", "vi-VN-HoaiMyNeural"))                      # giọng edge vẫn chọn được
        with mock.patch.dict(os.environ, {"VIENEU": "0"}):
            self.assertEqual(long_tieng._pick_voice(edge, "vi-VN", "Female"), "vi-VN-HoaiMyNeural")  # tắt VieNeu thì về edge-tts
            self.assertFalse(long_tieng._voice_ok(edge, "vi", "vieneu:Trúc Ly"))

    def test_danh_sach_giong_danh_dau_giong_mac_dinh(self):
        """/api/dub/voices ghi `default` cho đúng giọng mà tác vụ sẽ dùng khi không chọn riêng (giao diện ghi tên giọng đó)."""
        from backend.routes.giong_noi import long_tieng as route
        edge = [{"ShortName": "vi-VN-HoaiMyNeural", "Locale": "vi-VN", "Gender": "Female"},
                {"ShortName": "vi-VN-NamMinhNeural", "Locale": "vi-VN", "Gender": "Male"},
                {"ShortName": "en-US-AvaNeural", "Locale": "en-US", "Gender": "Female"},
                {"ShortName": "en-US-AndrewNeural", "Locale": "en-US", "Gender": "Male"},
                {"ShortName": "en-US-BrianNeural", "Locale": "en-US", "Gender": "Male"}]

        async def fake_list():
            return edge

        def defaults(data, lang):
            return {v["gender"]: v["name"] for v in data[lang] if v["default"]}

        with mock.patch.object(route, "_list_voices", fake_list), mock.patch.object(route, "_tts_installed", lambda: True):
            data = asyncio.run(route.liet_ke_giong_doc())
            self.assertEqual(defaults(data, "vi"), {"Female": "vieneu:Trúc Ly", "Male": "vieneu:Adam bựa"})
            self.assertEqual(defaults(data, "en"), {"Female": "en-US-AvaNeural", "Male": "en-US-AndrewNeural"})
            self.assertEqual([v["name"] for v in data["vi"]][:3], ["vieneu:Trúc Ly", "vieneu:Adam bựa", "vieneu:Thiện Minh"])
            with mock.patch.dict(os.environ, {"VIENEU": "0"}):               # tắt VieNeu: mặc định về edge-tts
                data = asyncio.run(route.liet_ke_giong_doc())
                self.assertEqual(defaults(data, "vi"), {"Female": "vi-VN-HoaiMyNeural", "Male": "vi-VN-NamMinhNeural"})

    def test_nhan_hien_thi(self):
        self.assertEqual(long_tieng._voice_label("vieneu:Trúc Ly"), "Trúc Ly")
        self.assertEqual(long_tieng._voice_label("vi-VN-HoaiMyNeural"), "HoaiMy")


class WorkerTest(VieneuEnv):
    def test_doc_mot_dong(self):
        out = self.root / "a.wav"
        self.assertTrue(giong_vieneu.tong_hop_giong("Xin chào", "vieneu:Trúc Ly", out))
        self.assertGreater(out.stat().st_size, 1000)

    def test_dong_loi_khong_lam_hong_tien_trinh(self):
        out = self.root / "b.wav"
        self.assertFalse(giong_vieneu.tong_hop_giong("LOI", "vieneu:Trúc Ly", out))
        self.assertTrue(giong_vieneu.tong_hop_giong("ổn", "vieneu:Trúc Ly", self.root / "c.wav"))   # vẫn dùng được tiếp

    def test_tien_trinh_chet_thi_khoi_dong_lai(self):
        with self.assertRaises(giong_vieneu.KhongSanSang):
            giong_vieneu.tong_hop_giong("CHET", "vieneu:Trúc Ly", self.root / "d.wav")
        self.assertTrue(giong_vieneu.tong_hop_giong("lại", "vieneu:Trúc Ly", self.root / "e.wav"))

    def test_giong_la_bi_tu_choi(self):
        with self.assertRaises(giong_vieneu.KhongSanSang):
            giong_vieneu.tong_hop_giong("x", "vieneu:../etc", self.root / "f.wav")

    def test_khong_cau_hinh_thi_bao_ro(self):
        with mock.patch.dict(os.environ, {"VIENEU": "0"}):
            with self.assertRaises(giong_vieneu.KhongSanSang):
                giong_vieneu.tong_hop_giong("x", "vieneu:Trúc Ly", self.root / "g.wav")


class PoolTest(VieneuEnv):
    def _doc(self, texts: list, workers: int) -> tuple:
        """(đường dẫn kết quả, số tiến trình thật sự đã đọc, giây đọc) khi đọc `texts` bằng `_tts_all` với `workers` tiến trình."""
        log = self.root / f"pids{workers}.txt"
        items = [(t, self.root / f"p{workers}_{i}.mp3") for i, t in enumerate(texts)]
        with mock.patch.dict(os.environ, {"VIENEU_WORKERS": str(workers), "STUB_PIDS": str(log)}):
            t0 = time.time()
            paths = asyncio.run(long_tieng._tts_all(items, "vieneu:Trúc Ly", {}, lambda f: None, 0))
            giay = time.time() - t0
        pids = set(log.read_text().split()) if log.exists() else set()
        return paths, len(pids), giay

    def test_so_tien_trinh_theo_bien_moi_truong(self):
        with mock.patch.dict(os.environ, {"VIENEU_WORKERS": ""}):
            self.assertEqual(giong_vieneu.so_tien_trinh(), 2)
        for gia_tri, mong_doi in (("1", 1), ("3", 3), ("99", 4), ("0", 1), ("abc", 2)):
            with mock.patch.dict(os.environ, {"VIENEU_WORKERS": gia_tri}):
                self.assertEqual(giong_vieneu.so_tien_trinh(), mong_doi, gia_tri)

    def test_hai_tien_trinh_chia_nhau_cac_dong_va_giu_thu_tu(self):
        texts = [f"CHAM dòng {i}" for i in range(4)]
        paths, so_pid, giay = self._doc(texts, 2)
        self.assertEqual(so_pid, 2)
        self.assertEqual([Path(p).stem for p in paths], [f"p2_{i}" for i in range(4)])
        self.assertTrue(all(Path(p).exists() for p in paths))
        self.assertLess(giay, 4 * 0.5 * 0.85, "hai tiến trình phải nhanh hơn đọc tuần tự")

    def test_mot_tien_trinh_thi_tuan_tu(self):
        _, so_pid, _ = self._doc([f"CHAM {i}" for i in range(3)], 1)
        self.assertEqual(so_pid, 1)

    def test_doc_tung_dong_mot_thi_khong_goi_tien_trinh_thu_hai(self):
        with mock.patch.dict(os.environ, {"VIENEU_WORKERS": "2", "STUB_PIDS": str(self.root / "lan.txt")}):
            for i in range(3):
                self.assertTrue(giong_vieneu.tong_hop_giong(f"dòng {i}", "vieneu:Trúc Ly", self.root / f"l{i}.wav"))
        self.assertEqual(len(set((self.root / "lan.txt").read_text().split())), 1)


class DubTest(VieneuEnv):
    def test_tts_all_ghi_wav_va_bo_dong_khong_doc_duoc(self):
        items = [("Xin chào", self.root / "0000.mp3"), ("♪", self.root / "0001.mp3"), ("LOI", self.root / "0002.mp3")]
        seen = []
        paths = asyncio.run(long_tieng._tts_all(items, "vieneu:Trúc Ly", {}, seen.append, 0))
        self.assertTrue(paths[0].endswith("0000.wav") and Path(paths[0]).exists())
        self.assertIsNone(paths[1])             # không có chữ để đọc
        self.assertIsNone(paths[2])             # dòng lỗi (đã thử lại)
        self.assertEqual(seen[-1], 1.0)

    def test_huy_thi_khong_doc(self):
        paths = asyncio.run(long_tieng._tts_all([("Xin chào", self.root / "0.mp3")], "vieneu:Trúc Ly", {"cancel": True}, lambda f: None, 0))
        self.assertEqual(paths, [None])

    def test_khong_dung_duoc_thi_loi_tieng_viet_ro_rang(self):
        with mock.patch.dict(os.environ, {"VIENEU": "0"}):
            with self.assertRaises(RuntimeError) as cm:
                asyncio.run(long_tieng._tts_all([("Xin chào", self.root / "0.mp3")], "vieneu:Trúc Ly", {}, lambda f: None, 0))
        self.assertIn("HoaiMy/NamMinh", str(cm.exception))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "cần ffmpeg")
    def test_toc_do_doc_chinh_bang_atempo(self):
        wav = self.root / "r.wav"
        self.assertTrue(long_tieng._vieneu_line("Xin chào", "vieneu:Trúc Ly", wav, 0))

        def seconds(p):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)],
                               capture_output=True, text=True, check=True)
            return float(json.loads(r.stdout)["format"]["duration"])

        base = seconds(wav)
        fast = self.root / "fast.wav"
        self.assertTrue(long_tieng._vieneu_line("Xin chào", "vieneu:Trúc Ly", fast, 50))      # +50% = nhanh gấp 1,5
        self.assertAlmostEqual(seconds(fast), base / 1.5, delta=0.08)

    def test_mau_nghe_thu_tra_wav(self):
        audio = asyncio.run(long_tieng._synthesize_sample("Xin chào", "vieneu:Trúc Ly", 0))
        self.assertEqual(audio[:4], b"RIFF")


if __name__ == "__main__":
    unittest.main()
