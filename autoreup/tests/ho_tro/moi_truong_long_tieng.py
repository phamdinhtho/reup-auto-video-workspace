"""Môi trường dùng chung cho các test chạy thật tác vụ lồng tiếng: một Kho tạm có một video 6 giây thật (ffmpeg thật),
giọng đọc và bộ dịch là bản giả đếm số lần gọi. Không phải test (tên không bắt đầu bằng test_)."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

from backend.giong_noi.services import cam_xuc, long_tieng
from backend.shared.tac_vu import co_so_tac_vu
from backend.tu_dong_hoa.services import quy_trinh
from backend.kho_video.services import kho as lib

FFMPEG = shutil.which("ffmpeg")
HAVE_FFMPEG = bool(FFMPEG and shutil.which("ffprobe"))


def ff(*args) -> None:
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], check=True, capture_output=True)


class DubEnvCase(unittest.TestCase):
    """Mục Kho "a1" (Bilibili/K/v.mp4, 6 giây). self.tts_calls / self.translate_calls: số dòng của mỗi lần gọi."""
    VAN_BAN_SAN_SANG = False      # giá trị giả của `chatgpt_web.van_ban_san_sang()`; lớp con cần ChatGPT "sẵn sàng" (đã giả hàm dịch) thì đặt True

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.base = base
        self.root = base / "kho"
        (self.root / "Bilibili/K").mkdir(parents=True)
        ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=6", "-f", "lavfi", "-i", "sine=frequency=220:duration=6",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(self.root / "Bilibili/K/v.mp4"))
        self.tts_calls: list = []
        self.translate_calls: list = []

        async def fake_voices():
            return [{"ShortName": "vi-VN-HoaiMyNeural", "Locale": "vi-VN", "Gender": "Female"},
                    {"ShortName": "en-US-JennyNeural", "Locale": "en-US", "Gender": "Female"}]

        async def fake_tts(items, voice, job, on_progress, rate=0, nhan_dong=None):    # giọng có biểu cảm luôn bật nên luôn có nhan_dong
            self.tts_calls.append(len(items))
            out = []
            for _text, path in items:
                ff("-f", "lavfi", "-i", "sine=frequency=440:duration=1.2", "-ac", "1", "-ar", "24000", str(path))
                out.append(str(path))
            on_progress(1.0)
            return out

        def fake_translate(batch, target, genre=None, note=None, report=None, video=None):
            self.translate_calls.append(len(batch))
            if report is not None:
                report["engine"] = "api"       # chỉ dịch bằng AI (đã gỡ Google Translate 16/11/2026)
            return [{"text": "Xin chào " + t, "src": "zh"} for t in batch]

        self._patches = [
            mock.patch.object(lib, "LIBRARY_DIR", self.root), mock.patch.object(lib, "INDEX_FILE", self.root / "index.json"),
            mock.patch.object(lib, "_index_cache", None), mock.patch.object(co_so_tac_vu, "THU_MUC_BIEN_TAP", base / "edit"),
            mock.patch.object(long_tieng, "THU_MUC_BIEN_TAP", base / "edit"), mock.patch.object(long_tieng, "_list_voices", fake_voices),
            mock.patch.object(long_tieng, "_tts_all", fake_tts), mock.patch.object(long_tieng, "translate_texts", fake_translate),
            mock.patch.object(quy_trinh, "translate_texts", fake_translate),     # tên/mô tả dịch bằng bản giả, không gọi mạng
            mock.patch.object(quy_trinh.chat_web, "enabled", return_value=False),  # không chạm DeepSeek thật của máy đang chạy test
            mock.patch.object(quy_trinh.chatgpt_web, "van_ban_san_sang", return_value=self.VAN_BAN_SAN_SANG),  # và không chạm ChatGPT thật (mặc định tắt;
                                                                           # viết tên/mô tả qua ChatGPT, _translate_meta_plain dùng fake_translate)
            # Gắn nhãn cảm xúc chỉ xét DeepSeek (như trước 21/11/2026): chuỗi AI dự phòng mà thấy ChatGPT "sẵn sàng" (lớp con đặt VAN_BAN_SAN_SANG để giả lập DỊCH) sẽ gọi
            # `chatgpt_web.ask` THẬT (đã gặp ở test_dich_som: mở trình duyệt với hồ sơ trống). Test chuỗi AI tự patch lại `cam_xuc.ai_san_sang`.
            mock.patch.object(cam_xuc, "ai_san_sang", lambda: ["webchat"] if cam_xuc.chat_web.enabled() else []),
        ]
        for p in self._patches:
            p.start()
        lib._save_index([{"id": "a1", "key": "k:a1", "url": "", "title": "V", "rel": "Bilibili/K/v.mp4", "ext": "mp4",
                          "duration": 6, "size": 1, "added_at": "2026-10-01T10:00:00", "platform": "Bilibili"}])

    def tearDown(self):
        # Chờ các luồng nền của tác vụ (ghi dấu quy trình, theo dõi công đoạn) xong trước khi dọn Kho tạm: chúng ghi
        # index.json, nên dọn sớm sẽ lỗi "file đang được dùng" trên Windows và có thể ghi nhầm sang test sau
        for t in threading.enumerate():
            if t.name.startswith(("clipnest-watch-", "clipnest-dub-")):
                t.join(timeout=30)
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def wait_job(self, jid: str, timeout: float = 180) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            job = co_so_tac_vu._cac_tac_vu[jid]
            if job["status"] in ("done", "error"):
                return job
            time.sleep(0.2)
        self.fail("tác vụ không kết thúc trong thời hạn")

    def wait_until(self, cond, timeout: float = 15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if cond():
                return True
            time.sleep(0.2)
        return False
