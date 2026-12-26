"""Theo dõi vật thể và che vùng di động / tái tạo (inpaint): dung_video/services/theo_vat_the.py, che_vung_dong.py và đường tạo tác vụ ở dung_video/routes/chinh_sua.py.
Video thử được dựng bằng numpy + ffmpeg (nền mờ ngẫu nhiên, vật thể có hoạ tiết rõ nên biết chính xác nó ở đâu từng khung); thư mục tạm riêng, không đụng dữ liệu thật."""

import asyncio
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from backend.dung_video.models.chinh_sua import EditJob, EditRegion, EditSource, TrackObject
from backend.dung_video.routes import chinh_sua as route
from backend.dung_video.services import bien_tap, che_vung_dong, theo_vat_the
from backend.shared.tac_vu import co_so_tac_vu

try:
    import cv2
    import numpy as np
except ImportError:                                  # chạy không có gói local: bỏ qua cả bộ
    cv2 = None

CO_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
RONG, CAO, FPS = 640, 360, 25
VAT_THE = (80, 60)                                   # rộng, cao của vật thể (pixel)


def _nen(dao: bool = False):
    rng = np.random.default_rng(1)
    nen = cv2.GaussianBlur(rng.integers(0, 255, (CAO, RONG, 3), dtype=np.uint8), (0, 0), 6)
    nen = cv2.normalize(nen, None, 40, 200, cv2.NORM_MINMAX)
    return 255 - nen if dao else nen


def _vat_the():
    v = np.zeros((VAT_THE[1], VAT_THE[0], 3), np.uint8)
    v[:] = (30, 60, 220)
    cv2.rectangle(v, (8, 8), (72, 52), (240, 240, 240), 3)
    cv2.putText(v, "AR", (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 220, 220), 3)
    return v


def tao_video(duong_dan: Path, kieu: str, so_khung: int = 100, am_thanh: bool = False, logo_tinh: bool = False) -> list:
    """Dựng video thử; trả vị trí thật (x, y, w, h) của vật thể từng khung (None khi vật thể không có mặt)."""
    nen, nen_dao, vat = _nen(), _nen(True), _vat_the()
    lenh = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{RONG}x{CAO}", "-r", str(FPS), "-i", "-"]
    if am_thanh:
        lenh += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={so_khung / FPS:.2f}", "-c:a", "aac", "-shortest"]
    lenh += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", str(duong_dan)]
    p = subprocess.Popen(lenh, stdin=subprocess.PIPE)
    thuc = []
    for i in range(so_khung):
        f = (nen_dao if kieu == "cat_canh" and i >= 50 else nen).copy()
        if kieu == "ra_khung":
            x, y = 60 + i * 8, 140
        else:
            x, y = int(60 + (RONG - 200) * i / so_khung + 20 * np.sin(i / 8)), int(120 + 70 * np.sin(i / 20))
        co_mat = not (kieu == "bien_mat" and i >= 60)
        if logo_tinh:
            f[20:60, 540:620] = (0, 255, 255)                          # logo tĩnh màu vàng sáng ở góc trên phải
        if co_mat:
            xs, xe = max(0, x), min(RONG, x + VAT_THE[0])
            if xe > xs:
                f[y:y + VAT_THE[1], xs:xe] = vat[:, xs - x:xe - x]
        thuc.append((x, y, VAT_THE[0], VAT_THE[1]) if co_mat else None)
        p.stdin.write(f.tobytes())
    p.stdin.close()
    p.wait()
    return thuc


def khung_tai(mp4: Path, giay: float):
    ra = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{giay:.3f}", "-i", str(mp4), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "bmp", "-"], capture_output=True).stdout
    return cv2.imdecode(np.frombuffer(ra, np.uint8), cv2.IMREAD_COLOR)


def chuan(hop) -> tuple:
    x, y, w, h = hop
    return x / RONG, y / CAO, w / RONG, h / CAO


@unittest.skipUnless(cv2 is not None and CO_FFMPEG, "cần opencv, numpy và ffmpeg")
class TheoDoiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.thu_muc = Path(cls._tmp.name)
        cls.cac = {}
        for kieu in ("di_chuyen", "cat_canh", "bien_mat", "ra_khung"):
            p = cls.thu_muc / f"{kieu}.mp4"
            cls.cac[kieu] = (p, tao_video(p, kieu))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _theo(self, kieu, **kw):
        p, thuc = self.cac[kieu]
        return theo_vat_the.theo_doi(str(p), 0.0, chuan(thuc[0]), 100 / FPS, **kw), thuc

    @unittest.skipUnless(theo_vat_the.tim_mo_hinh(), "chưa có mô hình theo dõi chính xác (vittrack.onnx)")
    def test_bam_sat_vat_the_di_chuyen(self):
        kq, thuc = self._theo("di_chuyen")
        self.assertEqual(kq["tracker"], "vit")
        self.assertIsNone(kq["stopped"])
        self.assertGreater(kq["end"], 3.8)                                          # theo tới gần hết video 4 giây
        sai = []
        for t, x, y, w, h in kq["keyframes"]:
            tx, ty, tw, th = thuc[min(len(thuc) - 1, int(round(t * FPS)))]
            sai.append(np.hypot((x + w / 2) * RONG - (tx + tw / 2), (y + h / 2) * CAO - (ty + th / 2)))
        self.assertLess(float(np.mean(sai)), 8.0)
        self.assertLess(float(np.max(sai)), 20.0)

    def test_dung_khi_video_doi_canh(self):
        kq, _ = self._theo("cat_canh")
        self.assertEqual(kq["stopped"]["reason"], "doi_canh")
        self.assertAlmostEqual(kq["stopped"]["t"], 2.0, delta=0.15)                 # đổi cảnh ở khung 50 = giây 2,0
        self.assertLess(kq["end"], 2.0)
        self.assertTrue(any("đổi cảnh" in w for w in kq["warnings"]))

    def test_dung_khi_vat_the_bien_mat(self):
        kq, _ = self._theo("bien_mat")
        self.assertIsNotNone(kq["stopped"])
        self.assertIn(kq["stopped"]["reason"], ("mat_vat_the", "ra_khoi_khung"))
        self.assertGreater(kq["stopped"]["t"], 2.0)                                 # vật thể còn tới khung 60 = giây 2,4
        self.assertLess(kq["end"], 3.0)

    def test_dung_khi_vat_the_ra_khoi_khung(self):
        kq, _ = self._theo("ra_khung")
        self.assertIn(kq["stopped"]["reason"], ("ra_khoi_khung", "mat_vat_the"))
        self.assertLess(kq["end"], 3.2)                                              # ra khỏi khung quanh khung 73 = giây 2,9

    def test_chi_theo_tu_giay_da_khoanh_tro_di(self):
        p, thuc = self.cac["di_chuyen"]
        kq = theo_vat_the.theo_doi(str(p), 1.0, chuan(thuc[25]), 100 / FPS, giay_cuoi=2.0)
        self.assertAlmostEqual(kq["start"], 1.0)
        self.assertLessEqual(kq["end"], 2.01)
        self.assertGreaterEqual(kq["keyframes"][1][0], 1.0)

    def test_huy_giua_chung(self):
        with self.assertRaises(RuntimeError):
            self._theo("di_chuyen", huy=lambda: True)

    def test_khung_khoanh_qua_nho_va_doan_con_lai_qua_ngan(self):
        p, thuc = self.cac["di_chuyen"]
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            theo_vat_the.theo_doi(str(p), 0.0, (0.1, 0.1, 0.005, 0.005), 4.0)
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx:
            theo_vat_the.theo_doi(str(p), 3.9, chuan(thuc[0]), 4.0)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_tien_do_chay_tu_0_den_100(self):
        moc = []
        self._theo("di_chuyen", tien_do=moc.append)
        self.assertEqual(moc[-1], 100.0)
        self.assertEqual(moc, sorted(moc))


@unittest.skipUnless(cv2 is not None and CO_FFMPEG, "cần opencv, numpy và ffmpeg")
class CheVungDongTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.thu_muc = Path(cls._tmp.name)
        cls.nguon = cls.thu_muc / "nguon.mp4"
        cls.thuc = tao_video(cls.nguon, "di_chuyen", am_thanh=True)
        cls.logo = cls.thu_muc / "logo.mp4"
        tao_video(cls.logo, "di_chuyen", logo_tinh=True)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _vung_theo_dau_vet(self, mode, **kw):
        track = [[i / FPS, *chuan(h)] for i, h in enumerate(self.thuc)]
        x, y, w, h = chuan(self.thuc[0])
        return EditRegion(x=x, y=y, w=w, h=h, mode=mode, track=track, **kw)

    def test_hop_den_di_theo_vat_the(self):
        ra = self.thu_muc / "den.mp4"
        kq = che_vung_dong.ap_dung(str(self.nguon), ra, [self._vung_theo_dau_vet("box")], 0.0, None, 4.0, "aac")
        self.assertEqual(kq["frames"], 100)
        for giay in (0.4, 1.6, 3.2):                                                  # vật thể ở các chỗ khác nhau: luôn bị che đúng chỗ
            x, y, w, h = self.thuc[int(giay * FPS)]
            tam = khung_tai(ra, giay)[y + 15:y + h - 15, x + 15:x + w - 15]
            self.assertLess(float(tam.mean()), 30, f"giây {giay}: vật thể chưa bị che")
            goc = khung_tai(ra, giay)[CAO - 40:CAO - 10, 5:60]                          # góc dưới trái không có gì: giữ nguyên
            self.assertGreater(float(goc.mean()), 35)

    def test_lam_mo_khong_con_hoa_tiet_ro_cua_vat_the(self):
        ra = self.thu_muc / "mo.mp4"
        che_vung_dong.ap_dung(str(self.nguon), ra, [self._vung_theo_dau_vet("blur")], 0.0, None, 4.0, None)
        x, y, w, h = self.thuc[50]
        truoc, sau = khung_tai(self.nguon, 2.0)[y:y + h, x:x + w], khung_tai(ra, 2.0)[y:y + h, x:x + w]
        # độ chênh giữa các điểm ảnh kề nhau (độ nét) phải giảm mạnh
        nét = lambda a: float(np.abs(np.diff(a.astype(np.int16), axis=1)).mean())
        self.assertLess(nét(sau), nét(truoc) * 0.45)

    def test_tai_tao_xoa_logo_tinh_ma_nen_gan_giong_that(self):
        ra = self.thu_muc / "tai_tao.mp4"
        vung = EditRegion(x=535 / RONG, y=15 / CAO, w=90 / RONG, h=50 / CAO, mode="inpaint")
        che_vung_dong.ap_dung(str(self.logo), ra, [vung], 0.0, None, 4.0, None)
        sau = khung_tai(ra, 1.0)[20:60, 540:620].astype(np.int16)
        nen = _nen()[20:60, 540:620].astype(np.int16)
        self.assertGreater(float(np.abs(sau - np.array([0, 255, 255])).mean()), 90)    # màu vàng chói của logo biến mất
        self.assertLess(float(np.abs(sau - nen).mean()), 22)                           # nền thay vào gần giống nền thật bên dưới

    def test_giu_tieng_va_giu_dung_do_dai_khi_cat_doan(self):
        ra = self.thu_muc / "cat.mp4"
        che_vung_dong.ap_dung(str(self.nguon), ra, [self._vung_theo_dau_vet("box")], 1.0, 2.0, 4.0, "aac")
        thong_tin = co_so_tac_vu._do_file(str(ra))
        self.assertTrue(thong_tin["has_audio"])
        self.assertAlmostEqual(thong_tin["duration"], 2.0, delta=0.15)

    def test_vung_het_dau_vet_khong_che_bua(self):
        track = [[i / FPS, *chuan(self.thuc[i])] for i in range(0, 30)]                # chỉ theo được tới giây 1,16
        x, y, w, h = chuan(self.thuc[0])
        vung = EditRegion(x=x, y=y, w=w, h=h, mode="box", track=track)
        ra = self.thu_muc / "het_dau_vet.mp4"
        che_vung_dong.ap_dung(str(self.nguon), ra, [vung], 0.0, None, 4.0, None)
        x2, y2, w2, h2 = self.thuc[75]                                                 # giây 3,0: dấu vết đã hết
        self.assertGreater(float(khung_tai(ra, 3.0)[y2 + 15:y2 + h2 - 15, x2 + 15:x2 + w2 - 15].mean()), 40)

    def test_huy_ngat_viec_ngay(self):
        with self.assertRaises(RuntimeError):
            che_vung_dong.ap_dung(str(self.nguon), self.thu_muc / "huy.mp4", [self._vung_theo_dau_vet("box")], 0.0, None, 4.0, None, huy=lambda: True)

    def test_noi_suy_va_gioi_han_hieu_luc(self):
        vung = EditRegion(x=0, y=0, w=.1, h=.1, mode="box", start=1.0, end=3.0,
                          track=[[0.0, 0.0, 0.0, .1, .1], [2.0, .5, .5, .1, .1], [4.0, .9, .9, .1, .1]])
        m = che_vung_dong._chuan_bi([vung])[0]
        self.assertIsNone(che_vung_dong._hop_tai(m, 0.5))                              # trước start
        self.assertIsNone(che_vung_dong._hop_tai(m, 3.0))                              # từ end trở đi
        x, y, w, h = che_vung_dong._hop_tai(m, 1.0)                                    # giữa điểm 0 và 1: x = 0,25 (+ lề nới 6%)
        self.assertAlmostEqual(x + w / 2, 0.25 + 0.05, places=3)
        self.assertAlmostEqual(w, 0.1 * (1 + 2 * che_vung_dong.LE_THEO_DOI), places=3)


@unittest.skipUnless(cv2 is not None and CO_FFMPEG, "cần opencv, numpy và ffmpeg")
class DuongTaoTacVuTest(unittest.TestCase):
    """Đi qua đúng các route: theo dõi -> tạo tác vụ chỉnh sửa có vùng theo vật thể -> kiểm tra file xuất."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.thu_muc = Path(cls._tmp.name)
        cls.nguon = cls.thu_muc / "nguon.mp4"
        cls.thuc = tao_video(cls.nguon, "di_chuyen", am_thanh=True)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self._patches = [mock.patch.object(route, "THU_MUC_BIEN_TAP", self.thu_muc / "edit"), mock.patch.object(co_so_tac_vu, "THU_MUC_BIEN_TAP", self.thu_muc / "edit")]
        for p in self._patches:
            p.start()
        self.uid = "abcdef012345"
        co_so_tac_vu._cac_tep_tai_len[self.uid] = {"path": str(self.nguon), "created": time.time(), **co_so_tac_vu._do_file(str(self.nguon))}
        self.nguon_ref = EditSource(kind="upload", ref=self.uid)

    def tearDown(self):
        co_so_tac_vu._cac_tep_tai_len.pop(self.uid, None)
        for p in reversed(self._patches):
            p.stop()

    def _cho(self, jid, toi_da=120):
        for _ in range(toi_da * 10):
            tv = co_so_tac_vu._cac_tac_vu[jid]
            if tv["status"] in ("done", "error"):
                return tv
            time.sleep(0.1)
        self.fail("tác vụ không xong")

    def test_theo_doi_roi_xuat_video_che_dung_cho_ke_ca_khi_cat_doan(self):
        jid = asyncio.run(route.api_edit_track(TrackObject(video=self.nguon_ref, t=0.0, x=self.thuc[0][0] / RONG, y=self.thuc[0][1] / CAO,
                                                          w=VAT_THE[0] / RONG, h=VAT_THE[1] / CAO)))["id"]
        tv = self._cho(jid)
        self.assertEqual(tv["status"], "done", tv.get("error"))
        self.assertEqual(tv["kind"], "track")
        kq = co_so_tac_vu._thong_tin_tac_vu_cong_khai(tv)["result"]
        self.assertGreater(len(kq["keyframes"]), 30)

        vung = EditRegion(x=kq["keyframes"][0][1], y=kq["keyframes"][0][2], w=kq["keyframes"][0][3], h=kq["keyframes"][0][4], mode="box",
                          start=kq["start"], end=kq["end"] + 0.05, track=kq["keyframes"])
        job = asyncio.run(route.api_edit_create(EditJob(video=self.nguon_ref, start=1.0, end=3.0, duration=4.0, output="mp4", regions=[vung])))
        tv = self._cho(job["id"])
        self.assertEqual(tv["status"], "done", tv.get("error"))
        ra = self.thu_muc / "edit" / "jobs" / job["id"] / tv["filename"]
        thong_tin = co_so_tac_vu._do_file(str(ra))
        self.assertAlmostEqual(thong_tin["duration"], 2.0, delta=0.2)
        self.assertTrue(thong_tin["has_audio"])
        for giay_ra in (0.5, 1.5):                                                    # giây 0,5 của bản xuất = giây 1,5 của video nguồn
            x, y, w, h = self.thuc[int((1.0 + giay_ra) * FPS)]
            self.assertLess(float(khung_tai(ra, giay_ra)[y + 15:y + h - 15, x + 15:x + w - 15].mean()), 30, f"giây xuất {giay_ra}")

    def test_vung_tinh_va_vung_di_dong_cung_luc_va_khong_co_vung_di_dong_thi_khong_dung_buoc_trung_gian(self):
        tinh = EditRegion(x=0.0, y=0.0, w=0.2, h=0.2, mode="box")
        job = asyncio.run(route.api_edit_create(EditJob(video=self.nguon_ref, duration=4.0, output="mp4", regions=[tinh])))
        tv = self._cho(job["id"])
        self.assertEqual(tv["status"], "done", tv.get("error"))
        self.assertFalse((self.thu_muc / "edit" / "jobs" / job["id"] / "pre.mp4").exists())      # chỉ vùng tĩnh: đường ffmpeg cũ, không qua bước OpenCV
        self.assertEqual(float(khung_tai(self.thu_muc / "edit" / "jobs" / job["id"] / tv["filename"], 1.0)[5:50, 5:100].mean()) < 12, True)

    def test_huy_giua_buoc_che(self):
        track = [[i / FPS, *chuan(h)] for i, h in enumerate(self.thuc)]
        x, y, w, h = chuan(self.thuc[0])
        job = asyncio.run(route.api_edit_create(EditJob(video=self.nguon_ref, duration=4.0, output="mp4",
                                                       regions=[EditRegion(x=x, y=y, w=w, h=h, mode="inpaint", track=track)])))
        co_so_tac_vu._cac_tac_vu[job["id"]]["cancel"] = True
        tv = self._cho(job["id"])
        self.assertEqual(tv["status"], "error")
        self.assertEqual(tv["error"], "Đã huỷ")

    def test_loi_theo_doi_duoc_bao_ro(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(route.api_edit_track(TrackObject(video=self.nguon_ref, t=3.95, x=.1, y=.1, w=.2, h=.2)))
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException):
            asyncio.run(route.api_edit_track(TrackObject(video=EditSource(kind="upload", ref="khongco00000"), t=0, x=.1, y=.1, w=.2, h=.2)))


class MoHinhVaBoDungLenhTest(unittest.TestCase):
    def test_vung_dong_la_vung_theo_vat_the_hoac_tai_tao(self):
        a = EditRegion(x=0, y=0, w=.1, h=.1, mode="blur")
        b = EditRegion(x=0, y=0, w=.1, h=.1, mode="inpaint")
        c = EditRegion(x=0, y=0, w=.1, h=.1, mode="box", track=[[0, 0, 0, .1, .1]])
        self.assertEqual(bien_tap.vung_dong([a, b, c]), [b, c])

    def test_diem_theo_doi_sai_bi_tu_choi(self):
        for track in ([[0, 0, 0, .1]], [[1, 0, 0, .1, .1], [0, 0, 0, .1, .1]], [[0, 0, 0, 0, .1]], [[0, 1.5, 0, .1, .1]], [[0, float("nan"), 0, .1, .1]]):
            with self.subTest(track=track), self.assertRaises(Exception):
                EditRegion(x=0, y=0, w=.1, h=.1, track=track)

    def test_lenh_ffmpeg_dung_file_trung_gian_thay_nguon_va_khong_cat_hai_lan(self):
        with tempfile.TemporaryDirectory() as d:
            thu_muc = Path(d)
            nguon = ("nguon.mp4", "mp4", {"has_video": True, "has_audio": True, "vcodec": "h264", "acodec": "aac", "width": 640, "height": 360})
            tinh = EditRegion(x=0.1, y=0.1, w=0.2, h=0.2, mode="box")
            req = EditJob(video=EditSource(kind="upload", ref="x"), start=1.5, end=3.5, output="mp4", regions=[tinh])
            pre = thu_muc / "pre.mp4"
            cmd = bien_tap._build_ffmpeg(thu_muc, req, nguon, None, 2.0, 640, 360, pre)
            dau_vao = [cmd[i + 1] for i, c in enumerate(cmd) if c == "-i"]
            self.assertEqual(dau_vao, [str(pre)])                                      # tiếng nằm sẵn trong file trung gian: không mở lại nguồn gốc
            self.assertNotIn("-ss", cmd)                                               # file trung gian đã cắt sẵn
            self.assertIn("drawbox", " ".join(cmd))                                    # vùng tĩnh vẫn đi bộ lọc ffmpeg
            cmd = bien_tap._build_ffmpeg(thu_muc, req, nguon, None, 2.0, 640, 360)
            self.assertIn("-ss", cmd)                                                  # không có `pre`: hành vi cũ

    def test_tieng_rieng_van_cat_theo_start(self):
        with tempfile.TemporaryDirectory() as d:
            thu_muc = Path(d)
            hinh = ("hinh.mp4", "mp4", {"has_video": True, "vcodec": "h264", "width": 640, "height": 360})
            tieng = ("tieng.m4a", "m4a", {"has_audio": True, "acodec": "aac"})
            req = EditJob(video=EditSource(kind="upload", ref="x"), start=2.0, output="mp4")
            cmd = bien_tap._build_ffmpeg(thu_muc, req, hinh, tieng, 1.0, 640, 360, thu_muc / "pre.mp4")
            self.assertEqual(cmd.count("-ss"), 1)                                      # chỉ đầu vào tiếng riêng còn phải cắt


if __name__ == "__main__":
    unittest.main()
