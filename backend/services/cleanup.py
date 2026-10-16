"""Gợi ý dọn Kho: video gốc đã xử lý xong và đã có thành phẩm thì file gốc (thường là phần nặng nhất) không còn cần nữa.

Dọn = `library.archive_item`: xoá file video/tiếng gốc nhưng giữ hồ sơ để các lần quét kênh sau không tải lại và xử lý
trùng. Máy chủ luôn tính lại danh sách ứng viên lúc dọn, không tin danh sách mã do trình duyệt gửi."""

from backend.services import library as lib

# "Đã đăng xong": mọi thành phẩm của video đều có dấu published (Studio báo đã lên Facebook/YouTube)
REASON_PUBLISHED = "Đã đăng xong"
REASON_UNPOSTED = "Có thành phẩm, chưa đăng"


def _is_source(item: dict) -> bool:
    return not item.get("product") and item.get("platform") not in (lib.PRODUCT_PLATFORM, "ClipNest")


def _size(item: dict) -> int:
    """Dung lượng thật trên đĩa của file video và file tiếng riêng (nếu có); khớp số sẽ được giải phóng."""
    total = 0
    for p in (lib._file_path(item), lib._audio_path(item)):
        if p is not None and p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def candidates(items: list, include_unposted: bool = False) -> dict:
    """Video gốc nên dọn: còn file, quy trình đã xong, có ít nhất một thành phẩm còn file; mặc định chỉ khi mọi thành phẩm đã
    đăng. `include_unposted` thêm các video có thành phẩm nhưng chưa đăng (người dùng tự chịu)."""
    products: dict = {}
    for it in items:
        sid = (it.get("product") or {}).get("source_id")
        if sid and lib._file_path(it).is_file():
            products.setdefault(sid, []).append(it)
    out = []
    for it in items:
        if not _is_source(it) or it.get("archived") or not lib._file_path(it).is_file():
            continue
        if (lib._public_flow(it) or {}).get("status") != "done":
            continue
        prods = products.get(it["id"])
        if not prods:
            continue
        posted = all((lib._public_publish(p) or {}).get("status") == "published" for p in prods)
        if not posted and not include_unposted:
            continue
        out.append({"id": it["id"], "title": it.get("title") or "", "platform": it.get("platform") or "", "channel": it.get("channel") or "",
                    "size": _size(it), "added_at": it.get("added_at"), "reason": REASON_PUBLISHED if posted else REASON_UNPOSTED,
                    "posted": posted, "products": len(prods)})
    out.sort(key=lambda c: (-c["size"], c["title"]))
    return {"items": out, "count": len(out), "bytes": sum(c["size"] for c in out)}


def archive(item_ids: list, include_unposted: bool = False) -> dict:
    """Dọn các mã được chọn, nhưng chỉ những mã hiện vẫn là ứng viên (kiểm lại ở máy chủ)."""
    allowed = {c["id"]: c for c in candidates(lib.list_items(), include_unposted)["items"]}
    done, skipped, freed = 0, [], 0
    for iid in dict.fromkeys(item_ids):                    # bỏ mã trùng, giữ thứ tự
        cand = allowed.get(iid)
        got = lib.archive_item(iid, cand["reason"]) if cand else None
        if got is None:
            skipped.append(iid)
            continue
        done += 1
        freed += got
    return {"archived": done, "freed": freed, "skipped": skipped}
