"""Giọng đọc tiếng Việt VieNeu-TTS (mô hình AI chạy tại máy bằng CPU, miễn phí, giấy phép Apache 2.0).

`vieneu` cần Python 3.10 đến 3.13 (phụ thuộc `kaldi-native-fbank` chưa có bản dựng sẵn cho 3.14) nên KHÔNG cài vào
`.venv` của dự án mà chạy trong một Python riêng qua tiến trình con (`vieneu_worker.py`), nạp mô hình một lần rồi giữ
cho các dòng sau. Cấu hình bằng biến môi trường (`run-windows.bat` tự đặt nếu thấy `\\Tools\\vieneu-spike` cùng ổ):
  VIENEU_PYTHON     python.exe của môi trường đã `pip install vieneu`
  VIENEU_MODEL_DIR  thư mục có `main/` (VieNeu-TTS-v3-Turbo) và `codec/` (MOSS-Audio-Tokenizer-Nano-ONNX), file thường
  VIENEU=0          tắt hẳn (quay về giọng edge-tts)
Tên giọng trong dự án có tiền tố `vieneu:` (vd. `vieneu:Trúc Ly`) để không lẫn với tên giọng edge-tts.
"""

import atexit
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time

PREFIX = "vieneu:"

# Chỉ mở ba giọng người dùng đã chọn sau khi nghe thử (VieNeu có 25 giọng). Thứ tự = thứ tự hiện trong danh sách.
VOICES = [
    ("Trúc Ly", "Female"),
    ("Adam bựa", "Male"),
    ("Thiện Minh", "Male"),
]
DEFAULT_BY_GENDER = {"Female": "Trúc Ly", "Male": "Adam bựa"}

START_TIMEOUT = 180         # giây: nạp mô hình lần đầu (đo trên i3-10100: ~5 giây khi đã có cache hệ điều hành)
LINE_TIMEOUT = 180          # giây cho một dòng đọc (dòng dài nhất ~256 ký tự mất vài giây)
IDLE_CLOSE = 300            # giây rảnh thì tắt tiến trình để nhả bộ nhớ (~1 GB)

WORKER = Path(__file__).with_name("vieneu_worker.py")


class Unavailable(RuntimeError):
    """Không chạy được VieNeu (chưa cài, thiếu mô hình, tiến trình lỗi). Thông báo đã là tiếng Việt, hiển thị được."""


def _python() -> Path | None:
    p = (os.environ.get("VIENEU_PYTHON") or "").strip().strip('"')
    return Path(p) if p else None


def _model_dir() -> Path | None:
    p = (os.environ.get("VIENEU_MODEL_DIR") or "").strip().strip('"')
    return Path(p) if p else None


def available() -> bool:
    """Đã cấu hình và đủ file để chạy (chưa khởi động tiến trình)."""
    if (os.environ.get("VIENEU") or "").strip() == "0":
        return False
    py, model = _python(), _model_dir()
    if not py or not model or not py.is_file():
        return False
    return (model / "main" / "onnx_update" / "vieneu_prefill.onnx").is_file() and \
        (model / "codec" / "moss_audio_tokenizer_decode_full.onnx").is_file()


def voice_id(name: str) -> str:
    return PREFIX + name


def voice_ok(voice: str) -> bool:
    """Tên giọng (đủ tiền tố) có trong danh sách mở và VieNeu đang dùng được."""
    return voice.startswith(PREFIX) and voice[len(PREFIX):] in {n for n, _ in VOICES} and available()


def default_voice(gender: str) -> str:
    return voice_id(DEFAULT_BY_GENDER.get(gender) or DEFAULT_BY_GENDER["Female"])


def label(voice: str) -> str:
    return voice[len(PREFIX):] if voice.startswith(PREFIX) else voice


def catalog() -> list:
    """Danh sách giọng cho `/api/dub/voices` (rỗng khi VieNeu chưa dùng được)."""
    if not available():
        return []
    return [{"name": voice_id(n), "label": f"{n} (VieNeu)", "locale": "vi-VN", "gender": g} for n, g in VOICES]


# ----- Tiến trình con -----
_lock = threading.Lock()                # một yêu cầu tại một thời điểm (mô hình chạy tuần tự trên CPU)
_proc: subprocess.Popen | None = None
_lines: "queue.Queue[str | None]" = queue.Queue()
_last_used = 0.0
_next_id = 0
_reaper = None


def _read_stdout(proc: subprocess.Popen, out: "queue.Queue[str | None]") -> None:
    try:
        for line in proc.stdout:
            out.put(line)
    except Exception:
        pass
    out.put(None)                       # hết dòng: tiến trình đã thoát


def _kill() -> None:
    global _proc
    proc, _proc = _proc, None
    if proc is not None:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except Exception:
            pass
        for pipe in (proc.stdin, proc.stdout):          # đóng ống để không rò file và để luồng đọc kết thúc
            try:
                pipe.close()
            except Exception:
                pass


def _get(timeout: float) -> dict:
    """Đọc một dòng JSON từ tiến trình con; quá hạn hoặc tiến trình đã chết thì ném Unavailable."""
    try:
        line = _lines.get(timeout=timeout)
    except queue.Empty:
        _kill()
        raise Unavailable("Giọng VieNeu không phản hồi (quá thời gian chờ).")
    if line is None:
        _kill()
        raise Unavailable("Tiến trình giọng VieNeu đã dừng bất ngờ.")
    try:
        return json.loads(line)
    except ValueError:
        return {}                       # dòng rác của thư viện: bỏ qua, vòng gọi đọc tiếp


def _start() -> None:
    global _proc, _lines, _reaper
    if not available():
        raise Unavailable("Chưa cấu hình giọng VieNeu (VIENEU_PYTHON, VIENEU_MODEL_DIR) hoặc thiếu file mô hình.")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen([str(_python()), "-I", str(WORKER), str(_model_dir())], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                bufsize=1, creationflags=flags)
    except OSError as e:
        raise Unavailable(f"Không chạy được Python của VieNeu: {e.strerror or e}.")
    _proc, _lines = proc, queue.Queue()
    threading.Thread(target=_read_stdout, args=(proc, _lines), daemon=True, name="clipnest-vieneu-read").start()
    deadline = time.time() + START_TIMEOUT
    while True:
        msg = _get(max(deadline - time.time(), 0.1))
        if "ready" in msg:
            break
    if not msg.get("ready"):
        _kill()
        raise Unavailable(f"Không nạp được mô hình VieNeu: {msg.get('error', 'lỗi không rõ')}")
    if _reaper is None:
        _reaper = threading.Thread(target=_reap_idle, daemon=True, name="clipnest-vieneu-idle")
        _reaper.start()
        atexit.register(_kill)


def _reap_idle() -> None:
    while True:
        time.sleep(30)
        if _proc is not None and time.time() - _last_used > IDLE_CLOSE and _lock.acquire(blocking=False):
            try:
                if time.time() - _last_used > IDLE_CLOSE:
                    _kill()
            finally:
                _lock.release()


def synthesize(text: str, voice: str, out: Path) -> bool:
    """Đọc `text` bằng giọng `voice` (đủ tiền tố) vào file wav `out`. True khi có âm thanh.
    Lỗi riêng của dòng này trả False; không dùng được VieNeu (chưa cài, tiến trình chết) thì ném Unavailable."""
    global _next_id, _last_used
    name = voice[len(PREFIX):] if voice.startswith(PREFIX) else ""
    if name not in {n for n, _ in VOICES}:
        raise Unavailable("Giọng VieNeu không hợp lệ.")
    with _lock:
        if _proc is None or _proc.poll() is not None:
            _kill()
            _start()
        _next_id += 1
        rid = _next_id
        try:
            _proc.stdin.write(json.dumps({"id": rid, "text": text, "voice": name, "out": str(out)}, ensure_ascii=True) + "\n")
            _proc.stdin.flush()
        except OSError:
            _kill()
            raise Unavailable("Tiến trình giọng VieNeu đã dừng bất ngờ.")
        deadline = time.time() + LINE_TIMEOUT
        while True:
            msg = _get(max(deadline - time.time(), 0.1))
            if msg.get("id") == rid:
                break
        _last_used = time.time()
    return bool(msg.get("ok")) and out.exists() and out.stat().st_size > 0
