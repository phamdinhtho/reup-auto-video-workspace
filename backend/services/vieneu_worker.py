"""Tiến trình đọc giọng VieNeu-TTS (chạy bằng Python RIÊNG có cài `vieneu`, xem services/vieneu.py).

Không import gì của dự án: file này chạy trong môi trường khác (Python 3.12) nên chỉ dùng thư viện chuẩn và `vieneu`.
Giao thức: mỗi dòng stdin/stdout là một JSON (ensure_ascii, UTF-8).
  ra:  {"ready": true, "voices": [tên...]}  hoặc {"ready": false, "error": "..."} rồi thoát
  vào: {"id": n, "text": "...", "voice": "tên preset", "out": "đường dẫn .wav"}
  ra:  {"id": n, "ok": true} hoặc {"id": n, "ok": false, "error": "..."}
Dùng: python -I vieneu_worker.py <thư mục mô hình có main/ và codec/>
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")        # mô hình đã nằm sẵn trong thư mục, không hỏi mạng

# Thư viện in log ra stdout sẽ làm hỏng giao thức: chuyển stdout thường sang stderr, giữ bản gốc để gửi JSON
_proto = sys.stdout
sys.stdout = sys.stderr
sys.stdin.reconfigure(encoding="utf-8")


def send(obj: dict) -> None:
    _proto.write(json.dumps(obj, ensure_ascii=True) + "\n")
    _proto.flush()


def load(model_dir: Path):
    main, codec = model_dir / "main", model_dir / "codec"
    import vieneu._v3_turbo_engine.onnx_runtime_lite as engine
    fetch = engine.OnnxV3LiteEngine._fetch
    # Bộ nạp mặc định tải codec qua cache Hugging Face (symlink), onnxruntime không nhận: trỏ thẳng thư mục thường
    engine.OnnxV3LiteEngine._fetch = staticmethod(
        lambda repo, files, sub: codec if repo == engine._CODEC_REPO else fetch(repo, files, sub))
    from vieneu import Vieneu
    return Vieneu(backbone_repo=str(main), onnx_dir=str(main / "onnx_update"))


def main() -> None:
    try:
        tts = load(Path(sys.argv[1]))
        import soundfile
        names = [v[1] for v in tts.list_preset_voices()]
    except Exception as e:
        send({"ready": False, "error": f"{type(e).__name__}: {str(e)[:300]}"})
        return
    send({"ready": True, "voices": names})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            audio = tts.infer(req["text"], voice=req["voice"])
            if audio is None or not len(audio):
                raise RuntimeError("không có âm thanh")
            soundfile.write(req["out"], audio, tts.sample_rate)
            send({"id": rid, "ok": True})
        except Exception as e:
            send({"id": rid, "ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"})


if __name__ == "__main__":
    main()
