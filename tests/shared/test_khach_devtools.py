"""`_KhachDevTools` giữ kết nối lâu mà không đọc, trong lúc trình duyệt vẫn bắn sự kiện, không được bị keepalive cắt.

Lỗi thật (18/11/2026, log server): "keepalive ping failed ... sent 1011 (internal error) keepalive ping timeout". Thư viện `websockets`
dừng đọc socket khi có đủ `max_queue` (mặc định 16) khung chưa ai lấy, nên khung pong kẹt sau các sự kiện DevTools và kết nối bị đóng.
Test dùng server WebSocket cục bộ (không mở trình duyệt) và rút chu kỳ ping xuống 0,3 giây để lỗi hiện ra trong vài giây.
"""

import json
import threading
import time
import unittest
import warnings
from unittest import mock

from websockets.sync import client as ws_client
from websockets.sync.server import serve

from backend.shared.trinh_duyet import dieu_khien_trinh_duyet

SO_SU_KIEN = 100
PING = 0.3


def _xu_ly(ws):
    """Giả trình duyệt: vừa nối là bắn một loạt sự kiện (như trang đang tải khi đã bật Page/Runtime), rồi trả lời từng lệnh theo `id`."""
    for i in range(SO_SU_KIEN):
        ws.send(json.dumps({"method": "Runtime.consoleAPICalled", "params": {"i": i}}))
    for raw in ws:
        m = json.loads(raw)
        ws.send(json.dumps({"id": m["id"], "result": {"value": m["method"]}}))


class KhachDevToolsGiuLauTest(unittest.TestCase):
    def setUp(self):
        self.server = serve(_xu_ly, "127.0.0.1", 0, ping_interval=None)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.url = f"ws://127.0.0.1:{self.server.socket.getsockname()[1]}"
        goc = ws_client.connect

        def connect_ping_nhanh(*a, **kw):
            return goc(*a, ping_interval=PING, ping_timeout=PING, **kw)

        p = mock.patch.object(ws_client, "connect", connect_ping_nhanh)
        p.start()
        self.addCleanup(p.stop)
        w = warnings.catch_warnings()
        w.__enter__()
        self.addCleanup(w.__exit__, None, None, None)
        warnings.filterwarnings("ignore", message=r"connect\(\) must be used", category=DeprecationWarning)

    def test_khong_doc_su_kien_lau_van_con_ket_noi(self):
        cdp = dieu_khien_trinh_duyet._KhachDevTools(self.url)
        try:
            time.sleep(PING * 6)              # quá vài chu kỳ ping + hạn chờ pong, không đọc gì (cửa sổ giữ lại / đang rảnh)
            self.assertEqual(cdp.call("Runtime.evaluate", timeout=5), {"value": "Runtime.evaluate"})
            self.assertEqual(len(cdp.su_kien), SO_SU_KIEN)    # sự kiện tồn đọng vẫn được giữ cho `cho_su_kien`
        finally:
            t0 = time.time()
            cdp.close()
            self.assertLess(time.time() - t0, 2, "close() không được chờ hết hạn đóng (10 giây) vì luồng đọc bị dừng")


if __name__ == "__main__":
    unittest.main()
