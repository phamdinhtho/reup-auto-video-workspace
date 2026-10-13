"""Chuyển dữ liệu khi đổi tên: nhóm thành phẩm của Kho từ "ClipNest" sang "AutoReup".

Chạy một lần mỗi lần khởi động (lifespan, trước các luồng nền), idempotent: không còn gì để đổi thì không ghi gì.
Đổi tên thư mục `<kho>/ClipNest/` thành `<kho>/AutoReup/`, sửa các trường đường dẫn tương đối và `platform` trong chỉ mục
Kho, và các nguồn `ClipNest`/`ClipNest/<kênh>` của quy trình theo lịch. Không bao giờ ghi đè file có sẵn: nếu thư mục
mới đã tồn tại thì chuyển từng mục con, mục nào trùng tên thì để nguyên chỗ cũ (đường dẫn của nó giữ như cũ).
"""

import shutil

from backend.services import library as lib
from backend.services import workflows

OLD_PLATFORM = "ClipNest"
# Các trường của một mục Kho giữ đường dẫn tương đối so với thư mục kho (file hoặc thư mục)
REL_FIELDS = ("rel", "audio_rel", "thumb_rel", "thumb_vi_rel", "srt_rel", "cues_rel", "tr_rel", "voice_rel")


def _move_dir(old, new) -> None:
    """Chuyển `old` thành `new`; nếu `new` đã có thì gộp đệ quy từng mục con, mục trùng tên (file) thì giữ chỗ cũ."""
    if not old.is_dir():
        return
    if not new.exists():
        old.rename(new)
        return
    for child in list(old.iterdir()):
        target = new / child.name
        if not target.exists():
            shutil.move(str(child), str(target))
        elif child.is_dir() and target.is_dir():
            _move_dir(child, target)
        # trùng tên file: không ghi đè, giữ chỗ cũ
    try:
        old.rmdir()                                     # chỉ xoá khi đã rỗng
    except OSError:
        pass

def rename_product_platform(old: str = OLD_PLATFORM, new: str | None = None) -> dict:
    """Trả về {"moved_dir", "items", "sources"} (số mục/nguồn đã sửa). Không làm gì khi Kho tắt hoặc chưa có dữ liệu cũ."""
    new = new or lib.PRODUCT_PLATFORM
    out = {"moved_dir": False, "items": 0, "sources": 0}
    if old == new or not lib.LIBRARY_ENABLED:
        return out
    root = lib.LIBRARY_DIR
    old_dir, new_dir = root / old, root / new
    with lib._index_lock:
        items = lib._load_index()
        stale = [i for i in items if i.get("platform") == old
                 or any(str(i.get(f) or "").startswith(old + "/") for f in REL_FIELDS)]
        if old_dir.is_dir():
            _move_dir(old_dir, new_dir)
            out["moved_dir"] = True
        for i in stale:
            for f in REL_FIELDS:
                v = i.get(f)
                if isinstance(v, str) and v.startswith(old + "/"):
                    cand = f"{new}/{v[len(old) + 1:]}"
                    if (root / cand).exists():          # chỉ đổi khi file/thư mục đã nằm ở chỗ mới
                        i[f] = cand
            if i.get("platform") == old:
                i["platform"] = new
        if stale:
            lib._save_index(items)
            out["items"] = len(stale)
    with workflows._lock:
        wfs = workflows._load()
        changed = 0
        for w in wfs:
            src = w.get("sources")
            if not isinstance(src, list):
                continue
            fixed = [f"{new}{s[len(old):]}" if isinstance(s, str) and (s == old or s.startswith(old + "/")) else s for s in src]
            if fixed != src:
                w["sources"] = fixed
                changed += 1
        if changed:
            workflows._save(wfs)
            out["sources"] = changed
    if out["moved_dir"] or out["items"] or out["sources"]:
        print(f"Đã chuyển nhóm Kho '{old}' sang '{new}': {out['items']} mục, {out['sources']} quy trình.")
    return out
