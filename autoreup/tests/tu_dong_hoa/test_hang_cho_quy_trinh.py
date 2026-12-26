"""Hàng đợi quy trình (tu_dong_hoa/services/quy_trinh.py: `run_now`, `chay_hang_cho`, `cancel_run`, `lan_chay`, `get_overview`, `delete`).

20/11/2026, người dùng: "nếu đang có quy trình chạy thì quy trình khác chạy thì cần thêm vào hàng đợi". Trước đây bấm chạy khi máy đang chạy quy trình
khác thì lỗi 409 (và việc lịch của tầng Xử lý ghi lỗi)."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.tu_dong_hoa.services import quy_trinh


def _wf(ma):
    return {"id": ma, "name": f"QT {ma}", "sources": [], "options": {"mode": "original"}, "limit": 1, "history": []}


class _LuongGia:
    """Thay threading.Thread: ghi lại việc cần chạy, không chạy thật (test tự gọi khi cần)."""

    def __init__(self, ds, target=None, args=(), **_kw):
        self.target, self.args = target, args
        ds.append(self)

    def start(self):
        pass


class HangChoTest(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.wfs = [_wf("w1"), _wf("w2"), _wf("w3")]
        self.luong: list = []
        for p in (mock.patch.object(quy_trinh, "HANG_CHO_FILE", Path(tam.name) / "hang_cho_quy_trinh.json"),
                  mock.patch.object(quy_trinh.lib, "require_library"),
                  mock.patch.object(quy_trinh, "_load", side_effect=lambda: self.wfs),
                  mock.patch.object(quy_trinh, "_save", side_effect=lambda ds: setattr(self, "wfs", ds)),
                  mock.patch.object(quy_trinh, "_chon_theo_ma", side_effect=lambda ids, *a: [{"id": i} for i in ids if i != "het"]),
                  mock.patch.object(quy_trinh.lib, "bo_gan_quy_trinh"),
                  mock.patch.object(quy_trinh, "_crawl_profiles", return_value=[]),
                  mock.patch.object(quy_trinh, "get_overview", return_value={}),
                  mock.patch.dict(quy_trinh._runs, {}, clear=True),
                  mock.patch.dict(quy_trinh._hang_cho_ket_thuc, {}, clear=True),
                  mock.patch.object(quy_trinh, "_active", None),
                  mock.patch.object(quy_trinh, "_dang_bat_dau", None),
                  mock.patch.object(quy_trinh.threading, "Thread", side_effect=lambda *a, **k: _LuongGia(self.luong, *a, **k))):
            p.start()
            self.addCleanup(p.stop)

    def _xong(self, wf_id):
        """Lần chạy của `wf_id` kết thúc (như cuối `_run`): nhả máy rồi chạy luồng tiếp hàng đợi nếu có."""
        run = quy_trinh._runs[wf_id]
        dem = len(self.luong)
        with mock.patch.object(quy_trinh, "_process_item"), mock.patch.object(quy_trinh, "_eligible_items", return_value=[]), \
                mock.patch.object(quy_trinh, "_can_lam_not", return_value=[]), mock.patch.object(quy_trinh, "_dat_lai_buoc_thieu", return_value=[]), \
                mock.patch.object(quy_trinh, "_crawl_profiles", return_value=[]):
            quy_trinh._run(next(w for w in self.wfs if w["id"] == wf_id), run)
        for l in self.luong[dem:]:
            if l.target is quy_trinh._chay_hang_cho_nen:
                l.target()

    def test_may_ban_thi_vao_hang_doi_khong_bao_loi(self):
        a = quy_trinh.run_now("w1")
        self.assertEqual(a["status"], "running")
        b = quy_trinh.run_now("w2")
        self.assertEqual((b["status"], b["vi_tri"]), ("queued", 1))
        c = quy_trinh.run_now("w3", "manual", ["x"])
        self.assertEqual((c["status"], c["vi_tri"], c["so_video"]), ("queued", 2, 1))
        self.assertEqual(quy_trinh.run_now("w2")["id"], b["id"])                       # bấm lại: không xếp trùng
        self.assertEqual(quy_trinh.run_now("w1")["id"], a["id"])                       # đúng quy trình đang chạy: trả lần đó như cũ
        self.assertEqual([m["wf_id"] for m in quy_trinh._doc_hang_cho()], ["w2", "w3"])
        self.assertEqual(quy_trinh._active, "w1")

    def test_cung_quy_trinh_dang_chay_ma_chon_video_thi_cung_vao_hang(self):
        quy_trinh.run_now("w1")
        d = quy_trinh.run_now("w1", "manual", ["v1"])
        self.assertEqual(d["status"], "queued")
        self.assertEqual(quy_trinh._doc_hang_cho()[0]["only_ids"], ["v1"])

    def test_xong_thi_tu_chay_lan_dau_hang_voi_dung_ma_lan(self):
        quy_trinh.run_now("w1")
        b = quy_trinh.run_now("w2")
        c = quy_trinh.run_now("w3", "manual", ["x"])
        self._xong("w1")
        self.assertEqual(quy_trinh._active, "w2")
        self.assertEqual(quy_trinh._runs["w2"]["id"], b["id"])                         # tầng Xử lý chờ đúng mã đã nhận lúc xếp hàng
        self.assertEqual(quy_trinh.lan_chay("w3", c["id"])["status"], "queued")
        self.assertEqual(quy_trinh.lan_chay("w3", c["id"])["vi_tri"], 1)
        self._xong("w2")
        self.assertEqual(quy_trinh._active, "w3")
        self.assertEqual(quy_trinh._runs["w3"]["only_ids"], ["x"])
        self.assertEqual(quy_trinh._doc_hang_cho(), [])

    def test_lan_cho_khong_bat_dau_duoc_thi_bo_ghi_loi_va_chay_lan_ke(self):
        quy_trinh.run_now("w1")
        with self.assertRaises(HTTPException) as cm:                                   # video đã chọn không hợp lệ ngay lúc bấm: báo luôn, không xếp hàng
            quy_trinh.run_now("w2", "manual", ["het"])
        self.assertEqual(cm.exception.status_code, 422)
        b = {"id": "b1", "wf_id": "w2", "trigger": "manual", "only_ids": ["het"], "queued_at": 1.0}
        quy_trinh._ghi_hang_cho([b])                                                   # hợp lệ lúc xếp hàng, tới lượt thì video đã được xử lý ở nơi khác: 422
        c = quy_trinh.run_now("w3")
        self.assertEqual(c["vi_tri"], 2)
        self._xong("w1")
        self.assertEqual(quy_trinh._active, "w3")
        loi = quy_trinh.lan_chay("w2", b["id"])
        self.assertEqual(loi["status"], "error")
        self.assertIsNotNone(loi["finished_at"])
        self.assertIn("hàng đợi", loi["error"])
        self.assertEqual(self.wfs[1]["history"][0]["status"], "error")                 # người dùng thấy ở lịch sử chạy của quy trình
        self.assertEqual(quy_trinh._runs["w3"]["id"], c["id"])

    def test_huy_lan_dang_cho(self):
        quy_trinh.run_now("w1")
        b = quy_trinh.run_now("w2")
        self.assertTrue(quy_trinh.cancel_run("w2"))
        self.assertEqual(quy_trinh._doc_hang_cho(), [])
        self.assertEqual(quy_trinh.lan_chay("w2", b["id"])["status"], "cancelled")
        self.assertFalse(quy_trinh.cancel_run("w3"))
        self._xong("w1")
        self.assertIsNone(quy_trinh._active)

    def test_xoa_quy_trinh_thi_bo_khoi_hang(self):
        quy_trinh.run_now("w1")
        quy_trinh.run_now("w2")
        with mock.patch("backend.tu_dong_hoa.services.nen_mau_quy_trinh.don_khi_xoa_quy_trinh"):
            quy_trinh.delete("w2")
        self.assertEqual(quy_trinh._doc_hang_cho(), [])

    def test_may_ranh_ma_con_hang_cho_thi_lan_moi_xep_sau(self):
        """Hàng đợi đọc lại từ file sau khi khởi động lại: máy rảnh nhưng còn lần chờ thì lần bấm mới không được chen lên trước."""
        quy_trinh._ghi_hang_cho([{"id": "cho1", "wf_id": "w2", "trigger": "manual", "only_ids": None, "queued_at": 1.0}])
        d = quy_trinh.run_now("w3")
        self.assertEqual((d["status"], d["vi_tri"]), ("queued", 2))
        kick = [l for l in self.luong if l.target is quy_trinh._chay_hang_cho_nen]
        self.assertTrue(kick)
        kick[0].target()
        self.assertEqual(quy_trinh._active, "w2")
        self.assertEqual(quy_trinh._runs["w2"]["id"], "cho1")

    def test_hang_day_thi_bao_loi(self):
        quy_trinh.run_now("w1")
        with mock.patch.object(quy_trinh, "HANG_CHO_TOI_DA", 1):
            quy_trinh.run_now("w2")
            with self.assertRaises(HTTPException) as cm:
                quy_trinh.run_now("w3")
        self.assertEqual(cm.exception.status_code, 409)

    def test_tick_uu_tien_hang_doi_truoc_lich(self):
        quy_trinh._ghi_hang_cho([{"id": "cho1", "wf_id": "w2", "trigger": "manual", "only_ids": None, "queued_at": 1.0}])
        self.wfs[2]["schedule"] = {"enabled": True, "mode": "interval", "every_hours": 1, "next_run": 1}
        quy_trinh._tick()
        self.assertEqual(quy_trinh._active, "w2")


class TongQuanHangChoTest(unittest.TestCase):
    """`get_overview` ghi `cho` (lần chờ sớm nhất + số lần chờ) ở từng quy trình để trang Quy trình hiện "Trong hàng đợi"."""

    def test_moi_quy_trinh_kem_lan_cho_som_nhat(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        tep = Path(tam.name) / "hang_cho_quy_trinh.json"
        with mock.patch.object(quy_trinh, "HANG_CHO_FILE", tep), \
                mock.patch.object(quy_trinh.lib, "require_library"), \
                mock.patch.object(quy_trinh, "_load", return_value=[_wf("w1"), _wf("w2")]), \
                mock.patch.object(quy_trinh, "_snapshot", return_value=[]), \
                mock.patch.object(quy_trinh, "_public", side_effect=lambda w, snap: {"id": w["id"]}), \
                mock.patch.object(quy_trinh, "_tts_installed", return_value=True), \
                mock.patch.object(quy_trinh, "_stt_ready", return_value=True):
            quy_trinh._ghi_hang_cho([{"id": "c1", "wf_id": "w2", "trigger": "manual", "only_ids": ["a", "b"], "queued_at": 1.0},
                                     {"id": "c2", "wf_id": "w2", "trigger": "auto", "only_ids": None, "queued_at": 2.0}])
            d = quy_trinh.get_overview()
        theo_ma = {w["id"]: w["cho"] for w in d["workflows"]}
        self.assertIsNone(theo_ma["w1"])
        self.assertEqual((theo_ma["w2"]["id"], theo_ma["w2"]["vi_tri"], theo_ma["w2"]["so_video"], theo_ma["w2"]["so_lan"]), ("c1", 1, 2, 2))
        self.assertEqual(d["hang_cho"], 2)


if __name__ == "__main__":
    unittest.main()


class TaoQuyTrinhTraMaTest(unittest.TestCase):
    """27/11/2026: nút "Tạo và sửa tiếp" của giao diện mở khung sửa theo `id` trong phản hồi; trước đó `create` chỉ trả bảng tổng quan nên khung
    sửa không bao giờ mở (lộ ra khi bấm thật trên bản cách ly)."""

    def test_tra_ma_quy_trinh_vua_tao_kem_bang_tong_quan(self):
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
        luu: list = []
        with mock.patch.object(quy_trinh.lib, "require_library"), mock.patch.object(quy_trinh, "_load", return_value=[]), \
                mock.patch.object(quy_trinh, "_save", side_effect=lambda ds: luu.extend(ds)), \
                mock.patch.object(quy_trinh, "get_overview", return_value={"workflows": ["x"]}):
            ra = quy_trinh.create("QT mới", WorkflowOptions(langs=["vi"]), [], 2, {"enabled": False})
        self.assertEqual(ra["id"], luu[0]["id"])
        self.assertEqual(ra["workflows"], ["x"])
