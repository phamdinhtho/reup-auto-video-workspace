"""Tiến trình đọc giọng VieNeu-TTS (chạy bằng Python RIÊNG có cài `vieneu`, xem services/giong_noi/giong_vieneu.py).

Không import gì của dự án: file này chạy trong môi trường khác (Python 3.12) nên chỉ dùng thư viện chuẩn và `vieneu`.
Giao thức: mỗi dòng stdin/stdout là một JSON (ensure_ascii, UTF-8).
  ra:  {"ready": true, "voices": [tên...]}  hoặc {"ready": false, "error": "..."} rồi thoát
  vào: {"id": n, "text": "...", "voice": "tên preset", "out": "đường dẫn .wav"}
  ra:  {"id": n, "ok": true} hoặc {"id": n, "ok": false, "error": "..."}
Dùng: python -I worker_vieneu.py <thư mục mô hình có main/ và codec/>
"""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")        # mô hình đã nằm sẵn trong thư mục, không hỏi mạng

# Thư viện in log ra stdout sẽ làm hỏng giao thức: chuyển stdout thường sang stderr, giữ bản gốc để gửi JSON
_giao_thuc = sys.stdout
sys.stdout = sys.stderr
sys.stdin.reconfigure(encoding="utf-8")


def gui(du_lieu: dict) -> None:
    _giao_thuc.write(json.dumps(du_lieu, ensure_ascii=True) + "\n")
    _giao_thuc.flush()


def nap_mo_hinh(thu_muc_mo_hinh: Path):
    chinh, codec = thu_muc_mo_hinh / "main", thu_muc_mo_hinh / "codec"
    import vieneu._v3_turbo_engine.onnx_runtime_lite as engine
    lay_ban_goc = engine.OnnxV3LiteEngine._fetch
    # Bộ nạp mặc định tải codec qua cache Hugging Face (symlink), onnxruntime không nhận: trỏ thẳng thư mục thường
    engine.OnnxV3LiteEngine._fetch = staticmethod(
        lambda repo, files, sub: codec if repo == engine._CODEC_REPO else lay_ban_goc(repo, files, sub))
    from vieneu import Vieneu
    return Vieneu(backbone_repo=str(chinh), onnx_dir=str(chinh / "onnx_update"))


def chay_chinh() -> None:
    try:
        tts = nap_mo_hinh(Path(sys.argv[1]))
        import soundfile
        ten_giong = [v[1] for v in tts.list_preset_voices()]
    except Exception as loi:
        gui({"ready": False, "error": f"{type(loi).__name__}: {str(loi)[:300]}"})
        return
    gui({"ready": True, "voices": ten_giong})
    for dong in sys.stdin:
        dong = dong.strip()
        if not dong:
            continue
        ma_yeu_cau = None
        try:
            yeu_cau = json.loads(dong)
            ma_yeu_cau = yeu_cau.get("id")
            am_thanh = tts.infer(yeu_cau["text"], voice=yeu_cau["voice"])
            if am_thanh is None or not len(am_thanh):
                raise RuntimeError("không có âm thanh")
            soundfile.write(yeu_cau["out"], am_thanh, tts.sample_rate)
            gui({"id": ma_yeu_cau, "ok": True})
        except Exception as loi:
            gui({"id": ma_yeu_cau, "ok": False, "error": f"{type(loi).__name__}: {str(loi)[:200]}"})


# Tên tương thích chuyển tiếp
send = gui
load = nap_mo_hinh
main = chay_chinh

if __name__ == "__main__":
    chay_chinh()
