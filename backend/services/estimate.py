"""Ước tính thời gian xử lý trước khi bấm chạy, học từ các lần chạy thật trên chính máy này.

Mỗi lần nhận dạng giọng nói hoặc tác vụ lồng tiếng xong, `record` ghi lại (độ dài video, thời gian thực tế) vào
`data/timings.json`. `predict` lấy trung vị của tỉ lệ (giây xử lý / giây video) từ các mẫu gần đây; chưa có mẫu thì
dùng hệ số khởi điểm đo trên máy i3 đời cũ (đủ để ra con số cùng bậc, giao diện ghi rõ là "ước tính ban đầu").
Chỉ là gợi ý cho người dùng: lỗi đọc/ghi file không bao giờ làm hỏng việc xử lý video.
"""

import os
from pathlib import Path
import statistics
import threading
import time

from backend.config import DATA_DIR
from backend.services import library as lib
from backend.services.store import read_json, write_json

TIMINGS_FILE = Path(os.environ.get("TIMINGS_FILE") or DATA_DIR / "timings.json")

KINDS = ("asr", "job")                 # asr: nhận dạng giọng nói; job: dịch + đọc + dựng video (một tác vụ lồng tiếng)
SAMPLES_MAX = 40                       # mẫu giữ lại cho mỗi loại (cũ bị bỏ dần)
MIN_VIDEO_SEC = 5                      # video quá ngắn thì tỉ lệ nhiễu, bỏ qua
MAX_RATIO = 30                         # tỉ lệ vô lý (tác vụ tạm dừng nhiều giờ rồi chạy tiếp): không ghi
# Hệ số khởi điểm (giây xử lý cho mỗi giây video): whisper small có cờ nhanh ~0,4 đến 0,6; một ngôn ngữ lồng + dựng ~1,0
DEFAULT_RATIO = {"asr": 0.6, "job": 1.0}

_lock = threading.Lock()


def _load() -> dict:
    try:
        data = read_json(TIMINGS_FILE, "file thời gian xử lý") or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def record(kind: str, video_sec: float | None, took_sec: float, langs: int = 1) -> None:
    """Ghi một lần chạy thật. `langs` là số ngôn ngữ lồng tiếng của tác vụ (1 với nhận dạng giọng)."""
    try:
        if kind not in KINDS or not video_sec or video_sec < MIN_VIDEO_SEC or took_sec <= 0:
            return
        langs = max(1, int(langs or 1))
        ratio = took_sec / (video_sec * langs)
        if ratio > MAX_RATIO:
            return
        with _lock:
            data = _load()
            rows = [r for r in data.get(kind, []) if isinstance(r, dict)]
            rows.append({"ratio": round(ratio, 4), "langs": langs, "video": round(video_sec, 1), "took": round(took_sec, 1),
                         "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())})
            data[kind] = rows[-SAMPLES_MAX:]
            write_json(TIMINGS_FILE, data, "file thời gian xử lý")
    except Exception:
        pass


def ratio(kind: str) -> tuple:
    """(giây xử lý cho mỗi giây video mỗi ngôn ngữ, số mẫu đã học). Chưa có mẫu thì dùng hệ số khởi điểm, số mẫu 0."""
    rows = [r["ratio"] for r in _load().get(kind, []) if isinstance(r, dict) and isinstance(r.get("ratio"), (int, float))]
    if not rows:
        return DEFAULT_RATIO[kind], 0
    return float(statistics.median(rows)), len(rows)


def _needs_asr(item: dict) -> bool:
    """Chưa có lời gốc lưu sẵn và không phải YouTube (YouTube lấy phụ đề có sẵn, gần như tức thì)."""
    if lib.get_cues(item["id"]):
        return False
    return (item.get("platform") or "") != "YouTube"


def predict(item_ids: list, langs: int) -> dict:
    """Ước tính cho một danh sách mục Kho với `langs` ngôn ngữ lồng tiếng.
    Trả {total, asr, job, items[{id, sec, asr}], samples: {asr, job}, learned: bool}; thời gian tính bằng giây."""
    langs = max(1, min(int(langs or 1), 16))
    r_asr, n_asr = ratio("asr")
    r_job, n_job = ratio("job")
    items, total_asr, total_job = [], 0.0, 0.0
    for iid in item_ids:
        item = lib.get_item(iid)
        if not item:
            continue
        dur = float(item.get("duration") or 0)
        a = dur * r_asr if _needs_asr(item) else 0.0
        j = dur * r_job * langs
        total_asr += a
        total_job += j
        items.append({"id": iid, "sec": round(a + j), "asr": a > 0})
    return {"total": round(total_asr + total_job), "asr": round(total_asr), "job": round(total_job), "items": items,
            "samples": {"asr": n_asr, "job": n_job}, "learned": bool(n_job)}
