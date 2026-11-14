"""Kiểm tra vòng tự đồng bộ và tự gửi lại sang Studio (tu_dong_hoa/services/gui_studio.py) với Studio được thay bằng mock."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.dung_video.services import quy_trinh_chuan
from backend.kho_video.services import kho as lib
from backend.tu_dong_hoa.services import gui_studio


def _ok_studio(page_items=None):
    """Studio giả đang chạy: /api/khong_gian trả danh sách rỗng, trang_thai trả các mục cho trước."""
    def call(method, path, query=None, **kw):
        if path == "/api/khong_gian":
            return 200, {"danh_sach": []}
        if path == "/api/clipnest/trang_thai":
            return 200, {"muc": page_items or []}
        return 200, {}
    return mock.Mock(side_effect=call)


def _down_studio():
    return mock.Mock(side_effect=HTTPException(502, "Không kết nối được Studio"))


class StudioAutoTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        (root / "kho").mkdir()
        patches = [mock.patch.object(lib, "LIBRARY_DIR", root / "kho"),
                   mock.patch.object(lib, "INDEX_FILE", root / "kho" / "index.json"),
                   mock.patch.object(lib, "_index_cache", None),
                   mock.patch.object(lib, "LIBRARY_ENABLED", True),
                   mock.patch.object(gui_studio, "STUDIO_FILE", root / "studio.json"),
                   mock.patch.dict(gui_studio._auto, {"last_run": None, "last": None})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)

    def add(self, item_id, **publish):
        items = lib._load_index()
        pub = {"page": "pagethu", "targets": ["facebook"], "sent_at": "2026-10-01T00:00:00", **publish}
        items.append({"id": item_id, "key": f"k:{item_id}", "url": "https://youtu.be/x", "rel": f"A/{item_id}.mp4", "ext": "mp4",
                      "added_at": "2026-10-01T00:00:00", "publish": pub})
        lib._save_index(items)

    def pub(self, item_id):
        return lib.get_item(item_id)["publish"]

    @staticmethod
    def failing_send(item_id, page=None, targets=None, force=False):
        """Giống send_item thật khi Studio nhận lỗi: ghi dấu lỗi (về 0 lượt) rồi ném."""
        lib.set_publish(item_id, {"status": "error", "page": page, "targets": targets, "error": "Studio trả mã 500"})
        raise HTTPException(502, "Studio trả mã 500")

    # ------------------------------------------------------------ gửi tay đánh dấu video gốc
    def _add_product(self, root):
        (root / "kho" / "A").mkdir(exist_ok=True)
        (root / "kho" / "A" / "tp.mp4").write_bytes(b"video")
        items = lib._load_index()
        items.append({"id": "src", "key": "k:src", "url": "https://youtu.be/x", "rel": "A/src.mp4", "ext": "mp4", "added_at": "2026-10-01T00:00:00"})
        items.append({"id": "tp", "key": "k:tp", "url": "", "rel": "A/tp.mp4", "ext": "mp4", "title": "TP", "added_at": "2026-10-01T00:00:00",
                      "product": {"workflow": "", "source_id": "src"}})
        lib._save_index(items)

    def _publish_stage(self):
        return next(d for d in quy_trinh_chuan.describe(lib.get_item("src"), None) if d["key"] == "publish")

    def test_manual_send_marks_the_source_video_stage_green(self):
        root = Path(self._tmp.name)
        self._add_product(root)
        with mock.patch.object(gui_studio, "_call", _ok_studio()):
            gui_studio.send_item("tp", "pagethu", ["facebook"], thu_cong=True)
        d = self._publish_stage()
        self.assertEqual((d["state"], d["label"], d["manual"]), ("done", "Đã gửi Studio (thủ công)", True))

    def test_automatic_send_does_not_mark_manual(self):
        root = Path(self._tmp.name)
        self._add_product(root)
        with mock.patch.object(gui_studio, "_call", _ok_studio()):
            gui_studio.send_item("tp", "pagethu", ["facebook"])
        self.assertEqual(self._publish_stage()["state"], "pending")

    def test_pressing_the_button_on_an_already_sent_product_still_marks(self):
        root = Path(self._tmp.name)
        self._add_product(root)
        with mock.patch.object(gui_studio, "_call", _ok_studio()):
            gui_studio.send_item("tp", "pagethu", ["facebook"])                    # đã gửi từ trước, chưa có dấu
            self.assertEqual(self._publish_stage()["state"], "pending")
            gui_studio.send_item("tp", "pagethu", ["facebook"], thu_cong=True)     # bấm tay lần nữa: trả trạng thái cũ nhưng ghi dấu
        self.assertEqual(self._publish_stage()["state"], "done")

    def test_failed_manual_send_leaves_the_stage_alone(self):
        root = Path(self._tmp.name)
        self._add_product(root)
        with mock.patch.object(gui_studio, "_call", _down_studio()):
            with self.assertRaises(HTTPException):
                gui_studio.send_item("tp", "pagethu", ["facebook"], thu_cong=True)
        self.assertEqual(self._publish_stage()["state"], "pending")

    # ------------------------------------------------------------ không có việc
    def test_nothing_to_do_does_not_call_studio(self):
        self.add("done", status="published")
        with mock.patch.object(gui_studio, "_call") as call:
            self.assertIsNone(gui_studio.auto_sync(now=1000))
        call.assert_not_called()

    def test_library_disabled_is_a_noop(self):
        self.add("w", status="sent")
        with mock.patch.object(lib, "LIBRARY_ENABLED", False), mock.patch.object(gui_studio, "_call") as call:
            self.assertIsNone(gui_studio.auto_sync(now=1000))
        call.assert_not_called()

    # ------------------------------------------------------------ cập nhật trạng thái
    def test_sent_item_becomes_published(self):
        self.add("w", status="sent")
        m = {"ma": "w", "trang_thai": "da_dang", "dang": {"facebook": {"link": "https://fb/x"}}}
        with mock.patch.object(gui_studio, "_call", _ok_studio([m])):
            res = gui_studio.auto_sync(now=1000)
        self.assertEqual(res["updated"], 1)
        p = self.pub("w")
        self.assertEqual((p["status"], p["dang"]["facebook"]["link"]), ("published", "https://fb/x"))
        self.assertEqual(gui_studio._auto["last_run"], 1000)

    # ------------------------------------------------------------ Studio tắt
    def test_studio_down_waits_and_keeps_attempts(self):
        self.add("e", status="error", error="x", attempts=1, retry_at=None)
        send = mock.Mock()
        with mock.patch.object(gui_studio, "_call", _down_studio()), mock.patch.object(gui_studio, "send_item", send):
            res = gui_studio.auto_sync(now=1000)
        self.assertTrue(res["unreachable"])
        send.assert_not_called()
        self.assertEqual(self.pub("e")["attempts"], 1)               # Studio tắt không tốn lượt

    # ------------------------------------------------------------ tự gửi lại
    def test_successful_retry_clears_attempts(self):
        self.add("e", status="error", error="x", attempts=2, retry_at=None)

        def ok_send(item_id, page=None, targets=None, force=False):
            lib.set_publish(item_id, {"status": "sent", "page": page, "targets": targets, "studio_status": "cho_duyet"})
            return {}

        with mock.patch.object(gui_studio, "_call", _ok_studio()), mock.patch.object(gui_studio, "send_item", side_effect=ok_send):
            res = gui_studio.auto_sync(now=1000)
        self.assertEqual(res["retried"], 1)
        p = self.pub("e")
        self.assertEqual((p["status"], p["attempts"], p["retry_at"]), ("sent", 0, None))

    def test_failed_retries_back_off_then_stop_after_three(self):
        self.add("e", status="error", error="x")
        send = mock.Mock(side_effect=self.failing_send)
        with mock.patch.object(gui_studio, "_call", _ok_studio()), mock.patch.object(gui_studio, "send_item", send):
            gui_studio.auto_sync(now=1000)
            p = self.pub("e")
            self.assertEqual((p["status"], p["attempts"], p["retry_at"]), ("error", 1, 1000 + 300))
            self.assertIsNone(gui_studio.auto_sync(now=1100))                 # chưa tới giờ thử tiếp
            self.assertEqual(send.call_count, 1)
            gui_studio.auto_sync(now=1300)
            p = self.pub("e")
            self.assertEqual((p["attempts"], p["retry_at"]), (2, 1300 + 900))
            gui_studio.auto_sync(now=2200)
            p = self.pub("e")
            self.assertEqual((p["attempts"], p["retry_at"]), (3, 2200 + 3600))
            self.assertIsNone(gui_studio.auto_sync(now=10 ** 7))              # hết lượt: không tự gửi nữa
        self.assertEqual(send.call_count, 3)
        self.assertEqual(self.pub("e")["status"], "error")                # vẫn là lỗi để người dùng thấy

    def test_exhausted_item_still_retried_by_manual_sync(self):
        self.add("e", status="error", error="x", attempts=3, retry_at=5000)
        send = mock.Mock(return_value={})
        with mock.patch.object(gui_studio, "_call", _ok_studio()), mock.patch.object(gui_studio, "send_item", send):
            self.assertIsNone(gui_studio.auto_sync(now=10 ** 7))
            send.assert_not_called()
            res = gui_studio.sync()                                           # bấm tay: không giới hạn lượt
        self.assertEqual(res["retried"], 1)
        send.assert_called_once()

    def test_sync_in_auto_mode_respects_attempts_and_retry_at_directly(self):
        self.add("spent", status="error", error="x", attempts=3, retry_at=None)
        self.add("later", status="error", error="x", attempts=1, retry_at=5000)
        self.add("ready", status="error", error="x", attempts=2, retry_at=900)
        send = mock.Mock(return_value={})
        with mock.patch.object(gui_studio, "_call", _ok_studio()), mock.patch.object(gui_studio, "send_item", send):
            res = gui_studio.sync(auto=True, now=1000)
        self.assertEqual(res["retried"], 1)
        self.assertEqual([c.args[0] for c in send.call_args_list], ["ready"])

    def test_manual_sync_ignores_retry_at(self):
        self.add("e", status="error", error="x", attempts=1, retry_at=10 ** 9)
        send = mock.Mock(return_value={})
        with mock.patch.object(gui_studio, "_call", _ok_studio()), mock.patch.object(gui_studio, "send_item", send):
            self.assertEqual(gui_studio.sync()["retried"], 1)

    def test_item_without_page_or_targets_is_not_retried(self):
        self.add("e", status="error", error="x", page=None)
        self.assertIsNone(gui_studio.auto_sync(now=1000))

    # ------------------------------------------------------------ khoá
    def test_auto_does_not_wait_for_a_running_sync(self):
        self.add("w", status="sent")
        with gui_studio._sync_lock, mock.patch.object(gui_studio, "_call", _ok_studio()):
            res = gui_studio.sync(auto=True, now=1000)
        self.assertTrue(res["busy"])

    # ------------------------------------------------------------ luồng nền
    def test_background_loop_updates_waiting_items_and_stops(self):
        import time
        self.add("w", status="sent")
        m = {"ma": "w", "trang_thai": "da_dang", "dang": {"facebook": {"link": "https://fb/x"}}}
        patches = [mock.patch.object(gui_studio, "AUTO_FIRST_DELAY", 0), mock.patch.object(gui_studio, "AUTO_INTERVAL", 0.05),
                   mock.patch.object(gui_studio, "AUTO_ENABLED", True), mock.patch.object(gui_studio, "_auto_started", False),
                   mock.patch.object(gui_studio, "_call", _ok_studio([m]))]
        for p in patches:
            p.start()
        gui_studio._auto_stop.clear()
        t = None
        try:
            t = gui_studio.start_auto_sync()
            self.assertIsNotNone(t)
            self.assertIsNone(gui_studio.start_auto_sync())                  # gọi lần hai không tạo luồng thứ hai
            deadline = time.time() + 5
            while time.time() < deadline and self.pub("w")["status"] != "published":
                time.sleep(0.05)
            self.assertEqual(self.pub("w")["status"], "published")
        finally:
            gui_studio._auto_stop.set()
            if t:
                t.join(3)
            for p in reversed(patches):
                p.stop()
            gui_studio._auto_stop.clear()
        self.assertFalse(t.is_alive())

    def test_disabled_flag_starts_no_thread(self):
        with mock.patch.object(gui_studio, "AUTO_ENABLED", False), mock.patch.object(gui_studio, "_auto_started", False):
            self.assertIsNone(gui_studio.start_auto_sync())

    # ------------------------------------------------------------ lưu trữ
    def test_set_publish_roundtrips_attempts_and_resets_when_omitted(self):
        self.add("e", status="sent")
        lib.set_publish("e", {"status": "error", "page": "pagethu", "targets": ["facebook"], "attempts": 2, "retry_at": 1234.5})
        pub = lib.public_item(lib.get_item("e"))["publish"]
        self.assertEqual((pub["attempts"], pub["retry_at"]), (2, 1234.5))
        lib.set_publish("e", {"status": "sent", "page": "pagethu", "targets": ["facebook"]})
        pub = lib.public_item(lib.get_item("e"))["publish"]
        self.assertEqual((pub["attempts"], pub["retry_at"]), (0, None))

    def test_status_reports_auto_settings(self):
        with mock.patch.object(gui_studio, "_call", _ok_studio()):
            auto = gui_studio.get_status()["auto"]
        self.assertEqual((auto["interval"], auto["max_retries"]), (gui_studio.AUTO_INTERVAL, gui_studio.AUTO_MAX_RETRIES))


if __name__ == "__main__":
    unittest.main()
