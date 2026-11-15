"""Tạo thư mục dữ liệu mẫu cố định cho bộ kiểm tra trình duyệt (Kho 6 mục, 2 kênh, 1 quy trình theo lịch).

Dùng: python tests/browser/seed.py <thư_mục_dữ_liệu>
Mọi mã và thời gian đều cố định để kết quả không đổi giữa các lần chạy. Chạy bằng tiến trình riêng vì DATA_DIR
phải được đặt trước khi nạp backend.
"""

import json
import os
from pathlib import Path
import sys

if len(sys.argv) != 2:
    sys.exit(__doc__)
ROOT = Path(__file__).resolve().parents[2]
DATA = Path(sys.argv[1]).resolve()
DATA.mkdir(parents=True, exist_ok=True)
for key in ("LIBRARY_DIR", "EDIT_DIR", "PROFILES_FILE", "SCHEDULE_FILE", "WORKFLOWS_FILE", "STUDIO_FILE"):
    os.environ.pop(key, None)
os.environ["DATA_DIR"] = str(DATA)
sys.path.insert(0, str(ROOT))

LIB = DATA / "library"
LIB.mkdir(parents=True, exist_ok=True)


def item(i, platform, channel, **kw):
    rel = kw.get("rel") or f"{platform}/{channel}/Video thử {i}.mp4"
    path = LIB / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * 2048)
    base = {
        "id": f"it{i:02d}", "key": f"{platform.lower()}:k{i}", "url": f"https://youtu.be/k{i}", "platform": platform,
        "title": f"Video thử số {i}: nấu phở bò kiểu Hà Nội", "channel": channel, "channel_url": None,
        "description": "Mô tả video thử " * 8, "duration": 30 + i * 7, "height": 720, "ext": "mp4", "audio_rel": None,
        "audio_ext": None, "rel": rel, "thumb_rel": None, "size": 2048 * i,
        "added_at": f"2026-10-0{i}T10:00:00", "profile_id": "pr1",
    }
    base.update(kw)
    return base


items = [
    item(1, "YouTube", "Kênh Ẩm Thực"),
    item(2, "YouTube", "Kênh Ẩm Thực",
         flow={"status": "done", "job_id": "j1", "langs": ["vi", "en"], "by": "Quy trình A", "attempts": 1, "at": "2026-10-02T11:00:00"}),
    item(3, "TikTok", "nguoidung",
         flow={"status": "error", "job_id": "j2", "langs": ["vi"], "error": "Lỗi thử", "attempts": 2, "at": "2026-10-03T11:00:00"}),
    item(4, "Bilibili", "UP chủ", rel="Bilibili/UP chủ/Video thử 4 (hình).mp4",
         audio_rel="Bilibili/UP chủ/Video thử 4 (tiếng).m4a", audio_ext="m4a"),
    item(5, "AutoReup", "Thành phẩm: Quy trình A", rel="AutoReup/Thành phẩm/Video thử 5.mp4", url="",
         product={"workflow": "Quy trình A", "source_id": "it02"},
         publish={"status": "published", "page": "pagethu", "targets": ["facebook"],
                  "dang": {"facebook": {"link": "https://facebook.com/x"}}}),
    item(6, "Douyin", "抖音号",
         flow={"status": "running", "job_id": "j3", "langs": ["vi"], "by": "Quy trình A", "attempts": 1}),
]
(LIB / "Bilibili" / "UP chủ" / "Video thử 4 (tiếng).m4a").write_bytes(b"\0" * 512)
(LIB / "index.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

profiles = [
    {"id": "pr1", "platform": "YouTube", "url": "https://www.youtube.com/@amthuc", "name": "Kênh Ẩm Thực",
     "created_at": "2026-10-01T00:00:00", "last_checked_at": None, "seen_ids": [], "crawled_to": 24},
    {"id": "pr2", "platform": "TikTok", "url": "https://www.tiktok.com/@nguoidung", "name": "nguoidung",
     "created_at": "2026-10-02T00:00:00", "last_checked_at": None, "seen_ids": []},
]
(DATA / "profiles.json").write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")

# Quy trình theo lịch: tạo qua service để đúng hình dạng dữ liệu, rồi cố định mã và thời gian tạo
from backend.tu_dong_hoa.models.quy_trinh import WorkflowOptions
from backend.tu_dong_hoa.services import quy_trinh

quy_trinh.create(
    "Quy trình A", WorkflowOptions(mode="dub", langs=["vi", "en"], gender="Female"), ["YouTube"], 5,
    {"enabled": False, "mode": "interval", "every_hours": 6}, {"profiles": ["pr1"], "limit": 10},
)
# Đọc/ghi qua `_load`/`_save` của service (lớp `luu_tru`): từ 06/11/2026 quy trình nằm trong SQLite (`autoreup.db`), không còn file workflows.json
wfs = quy_trinh._load()
wfs[0].update(id="0000000000a1", created_at="2026-10-01T08:00:00")      # mã đúng dạng thật (12 ký tự hex): route ảnh nền mẫu từ chối mã khác (404)
quy_trinh._save(wfs)
print(f"đã tạo dữ liệu mẫu ở {DATA}")
