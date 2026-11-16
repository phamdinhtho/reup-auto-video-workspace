"""Nhận dạng giọng nói: whisper.cpp tại máy hoặc API kiểu OpenAI."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid

import yt_dlp
from yt_dlp.networking import Request

from backend.shared.constants.cau_hinh import CHUOI_DAI_DIEN_BILIBILI, FFMPEG, THU_MUC_BIEN_TAP
from backend.shared.tac_vu.co_so_tac_vu import _kiem_tra_huy, _tuy_chon_dau_vao_ffmpeg, _chay_tien_trinh


# ---------------------------------------------------------------------------
# Nhận dạng giọng nói (STT) và lồng tiếng đa ngôn ngữ. Chỉ chạy trên máy cá nhân (cùng điều kiện với chỉnh sửa).
#   STT:  API kiểu OpenAI (TRANSCRIBE_API_KEY, TRANSCRIBE_MODEL, TRANSCRIBE_API_BASE) hoặc whisper.cpp chạy tại máy
#   Dịch: dùng lại translate_texts (chỉ AI: ChatGPT, DeepSeek hoặc API key)
#   Đọc:  edge-tts (giọng tổng hợp của Microsoft Edge, không chính thức, cần mạng)
#   Ghép: ghép các đoạn đọc vào đúng mốc thời gian (co giãn nếu dài hơn), mỗi ngôn ngữ một luồng tiếng
# ---------------------------------------------------------------------------
# WHISPER_BIN: đường dẫn tới whisper-cli (đặt khi không muốn thêm vào PATH; run-windows.bat tự đặt nếu thấy \Tools\whisper)
WHISPER_BIN = (
    (os.environ.get("WHISPER_BIN") if os.path.isfile(os.environ.get("WHISPER_BIN") or "") else None)
    or shutil.which("whisper-cli") or shutil.which("whisper-cpp")
)

# whisper.cpp TẮT HOÀN TOÀN trừ khi đặt WHISPER_ENABLED=1 (người dùng chọn 17/10/2026): quy trình lấy lời gốc bằng AI
# (phụ đề có sẵn, Meta AI nghe video, DeepSeek đọc chữ trên hình). WHISPER_BIN rỗng thì mọi chỗ kiểm tra "có whisper không"
# (quy trình, lồng tiếng, trạng thái hiển thị) đều coi là chưa có, không cần sửa từng nơi.
WHISPER_ENABLED = os.environ.get("WHISPER_ENABLED", "0") == "1"
if not WHISPER_ENABLED:
    WHISPER_BIN = None

MODELS_DIR = THU_MUC_BIEN_TAP.parent / "models"


def _whisper_model_path() -> Path:
    env = os.environ.get("WHISPER_MODEL")
    return Path(env) if env else MODELS_DIR / f"ggml-{os.environ.get('WHISPER_MODEL_NAME', 'small')}.bin"


def _stt_api_configured() -> bool:
    return bool(os.environ.get("TRANSCRIBE_API_KEY"))


# Mô hình VAD Silero (ggml, ~0,9 MB): chỉ đọc đoạn có tiếng nói, bớt nhận dạng "ma" trên nhạc/im lặng và chạy nhanh hơn.
VAD_MODEL_NAME = "ggml-silero-v5.1.2.bin"
VAD_MODEL_URL = "https://huggingface.co/ggml-org/whisper-vad/resolve/main/" + VAD_MODEL_NAME

# Ngôn ngữ truyền thẳng cho whisper (-l) khi đã biết; ngoài danh sách thì để whisper tự nhận
WHISPER_LANGS = {"vi", "en", "es", "pt", "id", "de", "fr", "it", "tr", "ru", "ar", "hi", "th", "ko", "zh", "ja"}


def _vad_model_path() -> Path:
    env = os.environ.get("WHISPER_VAD_MODEL")
    return Path(env) if env else MODELS_DIR / VAD_MODEL_NAME


def _whisper_fast_args() -> list:
    """Tuỳ chọn tăng tốc whisper.cpp: giải mã tham lam (beam 1), bỏ token không phải lời nói, VAD nếu đã có mô hình.
    Đo 10/2026 trên 60 giây tiếng Trung (i3-10100, small): 35,3s → 22,1s, văn bản gần như giữ nguyên.
    WHISPER_FAST=0 quay về mặc định của whisper-cli (beam 5, không VAD)."""
    if os.environ.get("WHISPER_FAST", "1") == "0":
        return []
    args = ["-bs", "1", "-bo", "1", "-sns"]
    if _vad_model_path().is_file():
        args += ["--vad", "-vm", str(_vad_model_path())]
    return args


def _whisper_cmd(wav: Path, base: Path, lang: str | None = None) -> list:
    code = lang.split("-")[0].lower() if lang else ""
    return [WHISPER_BIN, "-m", str(_whisper_model_path()), "-f", str(wav), "-l", code if code in WHISPER_LANGS else "auto",
            "-oj", "-of", str(base), "-pp", "-t", str(max(2, (os.cpu_count() or 4) - 1)), *_whisper_fast_args()]


# ----- Nhận dạng giọng nói -----
def _extract_wav(job: dict, src: str, out: Path) -> None:
    job["stage"] = "Đang lấy âm thanh từ video..."
    proc = _chay_tien_trinh(job, [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *_tuy_chon_dau_vao_ffmpeg(src), "-i", src,
                           "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)],
                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    err = proc.communicate()[1]
    job.pop("proc", None)
    _kiem_tra_huy(job)
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError("Không lấy được âm thanh từ video: " + (err or "")[-200:])


def _transcribe_whisper(job: dict, wav: Path, lo: float, hi: float, lang: str | None = None):
    base = wav.with_suffix("")
    cmd = _whisper_cmd(wav, base, lang)
    job["stage"] = "Đang nhận dạng giọng nói (whisper.cpp)..."
    proc = _chay_tien_trinh(job, cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    for line in proc.stderr:
        m = re.search(r"progress\s*=\s*(\d+)%", line)
        if m:
            job["percent"] = lo + (hi - lo) * int(m.group(1)) / 100
        if job.get("cancel"):
            proc.terminate()
    proc.wait()
    job.pop("proc", None)
    _kiem_tra_huy(job)
    out = Path(str(base) + ".json")
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError("whisper.cpp không chạy được. Kiểm tra mô hình và thử lại.")
    data = json.loads(out.read_text(encoding="utf-8", errors="ignore"))
    lang = ((data.get("result") or {}).get("language") or "").split("-")[0] or None
    cues = []
    for seg in data.get("transcription") or []:
        text = (seg.get("text") or "").strip()
        off = seg.get("offsets") or {}
        if text and "from" in off and "to" in off and off["to"] > off["from"]:
            cues.append([round(off["from"] / 1000, 2), round((off["to"] - off["from"]) / 1000, 2), text[:300]])
    return lang, cues


def _multipart(fields: dict, file_field: str, filename: str, content: bytes, ctype: str):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
                  f'Content-Type: {ctype}\r\n\r\n').encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _transcribe_api(job: dict, wav: Path, lo: float, hi: float, hint: str | None = None):
    """Gửi từng đoạn 10 phút lên API kiểu OpenAI (/audio/transcriptions). hint: ngôn ngữ nói nếu đã biết."""
    base = os.environ.get("TRANSCRIBE_API_BASE", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("TRANSCRIBE_MODEL", "whisper-1")
    chunk_dir = wav.parent / "chunks"
    chunk_dir.mkdir(exist_ok=True)
    job["stage"] = "Đang chia nhỏ âm thanh..."
    proc = _chay_tien_trinh(job, [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(wav), "-ac", "1",
                           "-b:a", "32k", "-f", "segment", "-segment_time", "600", "-reset_timestamps", "1",
                           str(chunk_dir / "c%03d.mp3")], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    proc.communicate()
    job.pop("proc", None)
    chunks = sorted(chunk_dir.glob("c*.mp3"))
    if not chunks:
        raise RuntimeError("Không chia được âm thanh để gửi nhận dạng.")
    lang, cues = None, []
    with yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 120}) as ydl:
        for i, ch in enumerate(chunks):
            _kiem_tra_huy(job)
            job["stage"] = f"Đang nhận dạng giọng nói qua API ({i + 1}/{len(chunks)})..."
            fields = {"model": model, "response_format": "verbose_json"}
            if hint and hint.split("-")[0].lower() in WHISPER_LANGS:
                fields["language"] = hint.split("-")[0].lower()
            body, ctype = _multipart(fields, "file", ch.name, ch.read_bytes(), "audio/mpeg")
            req = Request(base + "/audio/transcriptions", data=body, method="POST",
                          headers={"Authorization": "Bearer " + os.environ["TRANSCRIBE_API_KEY"], "Content-Type": ctype})
            data = json.loads(ydl.urlopen(req).read().decode())
            lang = lang or (str(data.get("language") or "")[:2].lower() or None)
            for seg in data.get("segments") or []:
                text = (seg.get("text") or "").strip()
                if text and seg.get("end", 0) > seg.get("start", 0):
                    cues.append([round(i * 600 + seg["start"], 2), round(seg["end"] - seg["start"], 2), text[:300]])
            job["percent"] = lo + (hi - lo) * (i + 1) / len(chunks)
    return lang, cues


def _transcribe(job: dict, src: str, lo: float = 0.0, hi: float = 100.0, lang: str | None = None):
    """Nhận dạng giọng nói của nguồn; trả (mã ngôn ngữ, các dòng [bắt đầu, độ dài, chữ]).
    lang: ngôn ngữ nói nếu đã biết (nhanh và đúng hơn tự nhận trên đoạn dạo nhạc); None thì để whisper tự nhận."""
    if not _stt_api_configured() and not (WHISPER_BIN and _whisper_model_path().exists()):
        raise RuntimeError("Chưa có bộ nhận dạng giọng nói: cài whisper.cpp và tải mô hình, hoặc cấu hình TRANSCRIBE_API_KEY.")
    wav = job["dir"] / "audio.wav"
    _extract_wav(job, src, wav)
    job["percent"] = lo + (hi - lo) * 0.05
    if _stt_api_configured():
        found, cues = _transcribe_api(job, wav, lo, hi, lang)
    else:
        found, cues = _transcribe_whisper(job, wav, lo, hi, lang)
    wav.unlink(missing_ok=True)
    if not cues:
        raise RuntimeError("Không nhận dạng được lời nói nào trong video (có thể chỉ có nhạc hoặc tiếng ồn).")
    return found, cues


API_LANG_NAMES = {
    "vietnamese": "vi", "chinese": "zh", "english": "en", "japanese": "ja", "korean": "ko", "french": "fr",
    "german": "de", "spanish": "es", "portuguese": "pt", "russian": "ru", "thai": "th", "indonesian": "id",
    "italian": "it", "arabic": "ar", "hindi": "hi", "turkish": "tr", "polish": "pl", "dutch": "nl", "malay": "ms",
}


def _detect_language(src: str) -> dict:
    """Nghe 30 giây đầu của nguồn để đoán ngôn ngữ nói; trả {"lang": mã, "p": độ tin cậy hoặc None}."""
    if not _stt_api_configured() and not (WHISPER_BIN and _whisper_model_path().exists()):
        raise RuntimeError("Chưa có bộ nhận dạng giọng nói: cài whisper.cpp và tải mô hình, hoặc cấu hình TRANSCRIBE_API_KEY.")
    tmp = THU_MUC_BIEN_TAP / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=tmp))
    try:
        wav = work / "a.wav"
        out = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *_tuy_chon_dau_vao_ffmpeg(src), "-t", "30",
                              "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if out.returncode != 0 or not wav.exists():
            raise RuntimeError("Không lấy được âm thanh từ video: " + (out.stderr or "")[-200:])
        if _stt_api_configured():
            base = os.environ.get("TRANSCRIBE_API_BASE", "https://api.openai.com/v1").rstrip("/")
            body, ctype = _multipart({"model": os.environ.get("TRANSCRIBE_MODEL", "whisper-1"), "response_format": "verbose_json"},
                                     "file", "a.wav", wav.read_bytes(), "audio/wav")
            req = Request(base + "/audio/transcriptions", data=body, method="POST",
                          headers={"Authorization": "Bearer " + os.environ["TRANSCRIBE_API_KEY"], "Content-Type": ctype})
            with yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 120}) as ydl:
                name = str(json.loads(ydl.urlopen(req).read().decode()).get("language") or "").lower()
            return {"lang": API_LANG_NAMES.get(name) or (name if len(name) == 2 else None), "p": None}
        res = subprocess.run([WHISPER_BIN, "-m", str(_whisper_model_path()), "-f", str(wav), "-dl",
                              "-t", str(max(2, (os.cpu_count() or 4) - 1))], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        m = re.search(r"auto-detected language:\s*(\w+)\s*\(p\s*=\s*([0-9.]+)\)", (res.stderr or "") + (res.stdout or ""))
        if not m:
            raise RuntimeError("Không phát hiện được ngôn ngữ (có thể chỉ có nhạc hoặc tiếng ồn).")
        return {"lang": m.group(1), "p": round(float(m.group(2)), 2)}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run_stt_job(job: dict, src: str) -> None:
    try:
        job["status"] = "running"
        lang, cues = _transcribe(job, src)
        job.update(status="done", percent=100.0, stage="Hoàn tất", result={"lang": lang, "cues": cues})
    except Exception as e:
        job.update(status="error", error=str(e)[:300])


# ----- Tải mô hình whisper -----
def _run_model_job(job: dict, name: str) -> None:
    try:
        job["status"] = "running"
        job["stage"] = f"Đang tải mô hình whisper {name}..."
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        dest = MODELS_DIR / f"ggml-{name}.bin"
        tmp = dest.with_suffix(".part")
        url = f"https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-{name}.bin"
        with yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 60}) as ydl:
            resp = ydl.urlopen(Request(url, headers={"User-Agent": CHUOI_DAI_DIEN_BILIBILI}))
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            with open(tmp, "wb") as f:
                while chunk := resp.read(1024 * 1024):
                    _kiem_tra_huy(job)
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        job["percent"] = got / total * 100
        os.replace(tmp, dest)
        _fetch_vad_model()
        job.update(status="done", percent=100.0, stage="Hoàn tất")
    except Exception as e:
        job.update(status="error", error=str(e)[:300])


def _fetch_vad_model() -> None:
    """Tải mô hình VAD (nhỏ) nếu chưa có. Không tải được thì thôi: whisper vẫn chạy, chỉ không có VAD."""
    dest = _vad_model_path()
    if dest.is_file():
        return
    tmp = dest.with_suffix(".part")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with yt_dlp.YoutubeDL({"quiet": True, "cachedir": False, "socket_timeout": 60}) as ydl:
            data = ydl.urlopen(Request(VAD_MODEL_URL, headers={"User-Agent": CHUOI_DAI_DIEN_BILIBILI})).read()
        if len(data) > 100_000:                                     # chặn trang lỗi HTML thay cho file mô hình
            tmp.write_bytes(data)
            os.replace(tmp, dest)
    except Exception:
        tmp.unlink(missing_ok=True)
