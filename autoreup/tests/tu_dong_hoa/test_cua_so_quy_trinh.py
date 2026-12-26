"""Khung giờ chạy tự động của quy trình theo lịch (tu_dong_hoa/services/quy_trinh.py: in_window, _tick, _run)."""

from datetime import datetime
import unittest
from unittest import mock

from backend.tu_dong_hoa.services import quy_trinh as wfs


def ts(h: int, m: int = 0, day: int = 15) -> float:
    return datetime(2026, 10, day, h, m).timestamp()


NIGHT = {"window_on": True, "window_from": "22:00", "window_to": "06:00"}
DAY = {"window_on": True, "window_from": "09:00", "window_to": "17:00"}


class WindowTest(unittest.TestCase):
    def test_off_or_broken_means_always_open(self):
        self.assertTrue(wfs.in_window({}, ts(3)))
        self.assertTrue(wfs.in_window({"window_on": False, "window_from": "22:00", "window_to": "06:00"}, ts(12)))
        self.assertTrue(wfs.in_window({"window_on": True, "window_from": "08:00", "window_to": "08:00"}, ts(12)))   # bắt đầu = kết thúc
        self.assertTrue(wfs.in_window({"window_on": True, "window_from": "abc", "window_to": "06:00"}, ts(12)))

    def test_same_day_window(self):
        self.assertTrue(wfs.in_window(DAY, ts(9)))
        self.assertTrue(wfs.in_window(DAY, ts(16, 59)))
        self.assertFalse(wfs.in_window(DAY, ts(17)))
        self.assertFalse(wfs.in_window(DAY, ts(8, 59)))

    def test_window_across_midnight(self):
        for h, m in ((22, 0), (23, 59), (0, 0), (5, 59)):
            self.assertTrue(wfs.in_window(NIGHT, ts(h, m)), (h, m))
        for h, m in ((6, 0), (12, 0), (21, 59)):
            self.assertFalse(wfs.in_window(NIGHT, ts(h, m)), (h, m))

    def test_next_open(self):
        self.assertEqual(wfs.next_window_open(NIGHT, ts(23)), ts(23))                 # đang mở thì là chính nó
        self.assertEqual(wfs.next_window_open(NIGHT, ts(10)), ts(22))                 # hôm nay 22:00
        self.assertEqual(wfs.next_window_open(DAY, ts(18)), ts(9, 0, 16))             # sang ngày mai
        self.assertEqual(wfs.next_window_open(DAY, ts(9, 0) - 1), ts(9))


class ScheduleTest(unittest.TestCase):
    def test_apply_schedule_keeps_and_updates_window(self):
        s = wfs._apply_schedule({}, {"enabled": True, "mode": "daily", "at": "08:00", **NIGHT})
        self.assertEqual((s["window_on"], s["window_from"], s["window_to"]), (True, "22:00", "06:00"))
        again = wfs._apply_schedule(s, {"enabled": False})                              # bật/tắt lịch không làm mất khung giờ
        self.assertTrue(again["window_on"])
        off = wfs._apply_schedule(again, {"window_on": False})
        self.assertFalse(off["window_on"])
        self.assertEqual(off["window_from"], "22:00")

    def test_schema_accepts_window_and_rejects_bad_times(self):
        from pydantic import ValidationError
        from backend.tu_dong_hoa.models.quy_trinh import WorkflowSchedule
        s = WorkflowSchedule(window_on=False, window_from="22:00", window_to="06:30").model_dump(exclude_none=True)
        self.assertEqual(s, {"window_on": False, "window_from": "22:00", "window_to": "06:30"})   # False vẫn được gửi (tắt khung)
        with self.assertRaises(ValidationError):
            WorkflowSchedule(window_from="25:00")

    def test_public_schedule_moves_next_run_to_the_window(self):
        w = {"schedule": {**NIGHT, "enabled": True, "mode": "daily", "next_run": ts(10)}}
        with mock.patch.object(wfs.time, "time", return_value=ts(9)):
            s = wfs._public_schedule(w)
        self.assertEqual((s["next_run"], s["in_window"]), (ts(22), False))
        with mock.patch.object(wfs.time, "time", return_value=ts(23)):
            s = wfs._public_schedule({"schedule": {**NIGHT, "enabled": True, "next_run": ts(23, 30)}})
        self.assertEqual((s["next_run"], s["in_window"]), (ts(23, 30), True))
        no_win = wfs._public_schedule({"schedule": {"enabled": True, "next_run": ts(10)}})
        self.assertEqual(no_win["next_run"], ts(10))


class ApiRoundTripTest(unittest.TestCase):
    """Tạo/sửa quy trình qua API thật (file cấu hình tạm): khung giờ được lưu, trả về và dời giờ chạy tới."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from backend.kho_video.services import kho as lib
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        (root / "kho").mkdir()
        self._patches = [mock.patch.object(wfs, "WORKFLOWS_FILE", root / "workflows.json"),
                         mock.patch.object(lib, "LIBRARY_DIR", root / "kho"),
                         mock.patch.object(lib, "INDEX_FILE", root / "kho" / "index.json"),
                         mock.patch.object(lib, "_index_cache", None)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_window_is_saved_and_survives_a_toggle(self):
        import asyncio
        from pydantic import ValidationError
        from backend.tu_dong_hoa.routes import quy_trinh_theo_lich as routes
        from backend.tu_dong_hoa.models.quy_trinh import TaoQuyTrinh, CapNhatQuyTrinh
        made = asyncio.run(routes.tao_quy_trinh(TaoQuyTrinh(
            name="Đêm", options={"langs": ["vi"]}, limit=3,
            schedule={"enabled": True, "mode": "daily", "at": "10:00", "window_on": True, "window_from": "22:00", "window_to": "06:00"})))
        w = made["workflows"][0]
        self.assertEqual((w["schedule"]["window_on"], w["schedule"]["window_from"], w["schedule"]["window_to"]), (True, "22:00", "06:00"))
        self.assertIn("in_window", w["schedule"])
        # Bật/tắt lịch từ danh sách chỉ gửi mode/every_hours/at/enabled: khung giờ phải còn nguyên
        toggled = asyncio.run(routes.cap_nhat_quy_trinh(w["id"], CapNhatQuyTrinh(
            schedule={"enabled": False, "mode": "daily", "every_hours": 6, "at": "10:00"})))
        self.assertTrue(toggled["workflows"][0]["schedule"]["window_on"])
        off = asyncio.run(routes.cap_nhat_quy_trinh(w["id"], CapNhatQuyTrinh(schedule={"window_on": False})))
        self.assertFalse(off["workflows"][0]["schedule"]["window_on"])
        with self.assertRaises(ValidationError):
            CapNhatQuyTrinh(schedule={"window_from": "99:99"})


class TickTest(unittest.TestCase):
    """Lịch riêng của quy trình KHÔNG còn chạy (29/11/2026): lịch tự chạy duy nhất là việc «Chạy quy trình» của tầng Xử lý (xem
    `tang/services/chuyen_lich_quy_trinh.py`), nên dấu `enabled` còn sót (khôi phục bản sao lưu cũ...) không làm quy trình chạy hai lịch."""

    def _wf(self, window):
        return {"id": "w1", "name": "A", "schedule": {"enabled": True, "mode": "interval", "every_hours": 6, "next_run": ts(10), **window}}

    def _tick(self, now, wf):
        with mock.patch.object(wfs.time, "time", return_value=now), mock.patch.object(wfs, "_load", return_value=[wf]),                 mock.patch.object(wfs, "_doc_hang_cho", return_value=[]), mock.patch.object(wfs, "_save"), mock.patch.object(wfs, "run_now") as run:
            wfs._tick()
        return run

    def test_lich_rieng_den_han_khong_tu_chay(self):
        for now, window in ((ts(23), NIGHT), (ts(12), {})):
            self._tick(now, self._wf(window)).assert_not_called()

    def test_api_khong_bat_duoc_lich_rieng(self):
        s = wfs._apply_schedule({}, {"enabled": True, "mode": "daily", "at": "08:00"})
        self.assertEqual((s["enabled"], s["next_run"], s["mode"], s["at"]), (False, None, "daily", "08:00"))


class DanhSachNheTest(unittest.TestCase):
    """GET /api/workflows/nhe (29/11/2026): ô chọn quy trình ở hộp "Thêm bằng link" chỉ cần mã / tên / loại / nguồn, không thống kê Kho."""

    def test_chi_doc_cau_hinh(self):
        ds = [{"id": "a", "name": "A", "options": {"mode": "original"}, "sources": ["YouTube"], "history": [{"x": 1}]}, {"id": "b", "options": {}}]
        with mock.patch.object(wfs, "_load", return_value=ds), mock.patch.object(wfs, "get_overview") as nang:
            ra = wfs.danh_sach_nhe()
        nang.assert_not_called()
        self.assertEqual(ra, [{"id": "a", "name": "A", "mode": "original", "sources": ["YouTube"]}, {"id": "b", "name": "", "mode": "dub", "sources": []}])


class MaMucTheoQuyTrinhTest(unittest.TestCase):
    """Bộ lọc Quy trình ở trang Kho (29/11/2026): video gốc theo gán tay → quy trình đã xử lý (theo tên) → nguồn; thành phẩm theo quy trình ghi trên nó,
    không có thì theo video gốc; "khac" = không thuộc quy trình nào đang có (kể cả quy trình đã xoá)."""

    WFS = [{"id": "w1", "name": "Trẻ em", "sources": ["Bilibili/玩乐剧场"]}, {"id": "w2", "name": "Ăn gì", "sources": ["Bilibili/小贝饿了"]}]
    ITEMS = [
        {"id": "nguon", "platform": "Bilibili", "channel": "玩乐剧场"},                                   # khớp nguồn w1
        {"id": "gan", "platform": "YouTube", "channel": "X", "workflow_id": "w2"},                     # gán tay vào w2
        {"id": "da_xu_ly", "platform": "YouTube", "channel": "Y", "flow": {"status": "done", "by": "Trẻ em"}},
        {"id": "qt_da_xoa", "platform": "YouTube", "channel": "Z", "flow": {"status": "done", "by": "Cậu Vàng Review"}},
        {"id": "le", "platform": "Douyin", "channel": "K"},                                             # không thuộc quy trình nào
        {"id": "tp1", "platform": "AutoReup", "product": {"workflow": "Ăn gì", "source_id": "nguon"}},   # ghi tên quy trình trên thành phẩm
        {"id": "tp2", "platform": "AutoReup", "product": {"workflow": "", "source_id": "nguon"}},       # không ghi: theo video gốc
        {"id": "tp3", "platform": "AutoReup", "product": {"workflow": "Cậu Vàng Review", "source_id": "le"}},
    ]

    def _loc(self, chon):
        with mock.patch.object(wfs, "_load", return_value=self.WFS), mock.patch.object(wfs.lib, "list_items", return_value=self.ITEMS):
            return wfs.ma_muc_theo_quy_trinh(chon)

    def test_theo_tung_quy_trinh_va_muc_khac(self):
        self.assertEqual(self._loc("w1"), {"nguon", "da_xu_ly", "tp2"})
        self.assertEqual(self._loc("w2"), {"gan", "tp1"})
        self.assertEqual(self._loc(wfs.LOC_KHAC), {"qt_da_xoa", "le", "tp3"})
        self.assertEqual(self._loc("khong-co"), set())


class RunTest(unittest.TestCase):
    def _run(self, trigger, now):
        items = [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}]
        run = {"id": "r", "status": "running", "trigger": trigger, "started_at": now, "finished_at": None, "cancel": False,
               "items": [], "ok": 0, "failed": 0, "skipped": 0, "error": None, "stage": None, "crawl": None}
        wf = {"id": "w1", "name": "A", "options": {"langs": ["vi"]}, "sources": [], "limit": 5, "schedule": {**NIGHT, "enabled": True}}
        with mock.patch.object(wfs.time, "time", return_value=now), \
                mock.patch.object(wfs, "_eligible_items", return_value=items), mock.patch.object(wfs, "_crawl_profiles", return_value=[]), \
                mock.patch.object(wfs, "_process_item", side_effect=lambda i, o, n, st, r: st.update(status="done")) as proc, \
                mock.patch.object(wfs, "_load", return_value=[]), mock.patch.object(wfs, "_save"):
            wfs._run(wf, run)
        return run, proc

    def test_auto_run_outside_the_window_starts_no_new_video(self):
        run, proc = self._run("auto", ts(12))
        proc.assert_not_called()
        self.assertEqual([i["status"] for i in run["items"]], ["skipped", "skipped"])
        self.assertIn("khung giờ", run["note"])
        self.assertEqual((run["status"], run["skipped"]), ("done", 2))

    def test_auto_run_inside_the_window_processes_everything(self):
        run, proc = self._run("auto", ts(23))
        self.assertEqual(proc.call_count, 2)
        self.assertIsNone(run.get("note"))

    def test_manual_run_ignores_the_window(self):
        run, proc = self._run("manual", ts(12))
        self.assertEqual(proc.call_count, 2)


if __name__ == "__main__":
    unittest.main()
