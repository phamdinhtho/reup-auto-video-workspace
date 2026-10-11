"""Gửi thành phẩm sang Social Content Studio (xưởng đăng Facebook / YouTube, repo `social-content-studio`).

ClipNest chỉ biết địa chỉ HTTP của Studio, không import code hay đoán đường dẫn của nó. Mỗi thành phẩm đi theo mã
mục Kho (`ma`), nên gửi lại không tạo bản thứ hai: Studio trả trạng thái hiện có. Link gốc của video lấy từ mục
nguồn (thành phẩm có `url` rỗng, `product.source_id` trỏ về video đã tải) để Studio ghi nguồn và chống đăng trùng.

Chỉ nói chuyện với Studio chạy trên chính máy này: địa chỉ khác 127.0.0.1/localhost bị từ chối, vì thành phẩm
là file lớn và ClipNest không được biến thành cầu đẩy file ra máy lạ.
"""

import http.client
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlencode, urlparse

from fastapi import HTTPException

from backend.config import ROOT
from backend.services import library as lib


STUDIO_FILE = Path(os.environ.get("STUDIO_FILE") or ROOT / "data" / "studio.json")
DEFAULT_URL = os.environ.get("STUDIO_URL") or "http://127.0.0.1:8787"
TARGETS = ("facebook", "youtube")
MAX_UPLOAD_MB = 300                    # giới hạn của Studio (/api/clipnest/nhan); báo trước để khỏi gửi vô ích
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
UPLOAD_TIMEOUT = 900
PROBE_TIMEOUT = 5
CHUNK = 1 << 20

_lock = threading.Lock()


# ---------------------------------------------------------------- cấu hình
def _load_cfg() -> dict:
    try:
        d = json.loads(STUDIO_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        d = {}
    except (OSError, ValueError):
        raise HTTPException(500, f"Không đọc được file cấu hình Studio ({STUDIO_FILE.name})")   # không ghi đè file hỏng
    d = d if isinstance(d, dict) else {}
    targets = [t for t in (d.get("targets") or []) if t in TARGETS]   # rỗng = chưa chọn: lúc gửi theo nền tảng đã kết nối
    return {"url": str(d.get("url") or DEFAULT_URL), "page": str(d.get("page") or ""), "targets": targets}


def _save_cfg(cfg: dict) -> None:
    tmp = STUDIO_FILE.with_name(STUDIO_FILE.name + ".tmp")
    try:
        STUDIO_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, STUDIO_FILE)
    except OSError:
        raise HTTPException(503, "Không ghi được file cấu hình Studio (kiểm tra quyền ghi thư mục data/).")


def _endpoint(url: str) -> tuple:
    """(host, port) của Studio; chỉ nhận http trên máy này."""
    u = urlparse((url or "").strip())
    if u.scheme != "http" or (u.hostname or "") not in LOCAL_HOSTS or u.path not in ("", "/") or u.username or u.query:
        raise HTTPException(400, "Địa chỉ Studio phải dạng http://127.0.0.1:<cổng> (chỉ nhận Studio chạy trên máy này).")
    try:
        return u.hostname, u.port or 80
    except ValueError:
        raise HTTPException(400, "Cổng của địa chỉ Studio không hợp lệ.")


def update_config(url: str | None, page: str | None, targets: list | None) -> dict:
    with _lock:
        cfg = _load_cfg()
        if url is not None:
            _endpoint(url)
            cfg["url"] = url.strip().rstrip("/")
        if page is not None:
            cfg["page"] = page
        if targets is not None:
            cfg["targets"] = [t for t in dict.fromkeys(targets) if t in TARGETS]
        _save_cfg(cfg)
    return get_status()


# ---------------------------------------------------------------- gọi Studio
def _call(method: str, path: str, query: dict | None = None, file: Path | None = None, body: bytes | None = None,
          timeout: float = PROBE_TIMEOUT, content_type: str = "application/octet-stream") -> tuple:
    """(mã HTTP, JSON). Gửi file theo từng mảnh để không nạp cả video vào bộ nhớ. Không có kết nối thì HTTPException 502."""
    host, port = _endpoint(_load_cfg()["url"])
    target = path + ("?" + urlencode(query) if query else "")
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.putrequest(method, target)
        if file is not None:
            conn.putheader("Content-Type", "application/octet-stream")
            conn.putheader("Content-Length", str(file.stat().st_size))
            conn.endheaders()
            with open(file, "rb") as f:
                while True:
                    chunk = f.read(CHUNK)
                    if not chunk:
                        break
                    conn.send(chunk)
        else:
            data = body or b""
            conn.putheader("Content-Type", content_type)
            conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
        res = conn.getresponse()
        raw = res.read()
    except (OSError, http.client.HTTPException) as e:
        raise HTTPException(502, f"Không kết nối được Studio ({host}:{port}): {e}. Hãy chạy `bash core/dashboard/start.sh` trong social-content-studio.")
    finally:
        conn.close()
    try:
        data = json.loads(raw.decode("utf-8")) if raw else {}
    except ValueError:
        data = {}
    return res.status, data if isinstance(data, dict) else {}


def get_status() -> dict:
    """Cấu hình + Studio có đang chạy không + các page đã bật chế độ reup (chỉ những page đó nhận được)."""
    cfg = _load_cfg()
    out = {**cfg, "reachable": False, "pages": [], "error": None}
    try:
        code, data = _call("GET", "/api/khong_gian")
        if code != 200:
            raise HTTPException(502, f"Studio trả mã {code}")
        out["reachable"] = True
        out["pages"] = [{"slug": p.get("slug"), "name": p.get("ten") or p.get("slug"),
                         "facebook": bool(p.get("co_facebook")), "youtube": bool(p.get("co_youtube"))}   # nền tảng nào đã kết nối
                        for p in data.get("danh_sach") or [] if p.get("che_do") == "reup"]
    except HTTPException as e:
        out["error"] = e.detail
    return out


# ---------------------------------------------------------------- gửi
def _origin(item: dict) -> dict:
    """Mục mang link gốc: thành phẩm (url rỗng) thì tra về video nguồn đã tải."""
    src = (item.get("product") or {}).get("source_id")
    return (lib.get_item(src) if src else None) or item


def _workflow_default(item: dict) -> dict | None:
    """Page và nơi đăng đã đặt ở quy trình đã tạo ra thành phẩm này (gửi tay thì theo đúng quy trình đó)."""
    name = (item.get("product") or {}).get("workflow")
    if not name:
        return None
    try:
        from backend.services import workflows as wf          # import muộn: workflows import studio
        for w in wf._load():
            if w.get("name") == name and (w.get("options") or {}).get("studio"):
                return w["options"]["studio"]
    except Exception:
        return None                                           # chỉ là gợi ý mặc định, không được làm hỏng việc gửi
    return None


def send_item(item_id: str, page: str | None = None, targets: list | None = None, force: bool = False) -> dict:
    lib.require_library()
    item = lib.get_item(item_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy video trong kho.")
    cfg = _load_cfg()
    dflt = _workflow_default(item) if not (page and targets) else None   # thứ tự: yêu cầu > quy trình tạo ra nó > mặc định chung
    page = page or (dflt or {}).get("page") or cfg["page"]
    targets = [t for t in dict.fromkeys(targets or (dflt or {}).get("targets") or cfg["targets"]) if t in TARGETS]
    if not targets and page and re.fullmatch(r"[a-z0-9-]{2,40}", page):
        # Không ai chọn nơi đăng: chỉ gửi tới nền tảng mà nơi đăng đã kết nối (YouTube-only thì không chờ Facebook)
        conn = next((p for p in get_status()["pages"] if p["slug"] == page), None)
        targets = [t for t in TARGETS if conn and conn.get(t)] or list(TARGETS)
    if not page or not re.fullmatch(r"[a-z0-9-]{2,40}", page):
        raise HTTPException(400, "Chưa biết gửi tới page nào của Studio: chọn ở ô Page Studio (tab Kho) hoặc bật mục Gửi sang Studio trong quy trình đã tạo video này.")
    if not targets:
        raise HTTPException(400, "Chưa chọn nơi đăng (Facebook hoặc YouTube).")
    cur = lib.public_item(item)["publish"]
    if cur and cur["status"] != "error" and not force:
        return cur
    if item.get("audio_rel"):
        raise HTTPException(400, "Mục này lưu hình và tiếng riêng, chưa ghép. Chạy quy trình để có video hoàn chỉnh rồi gửi.")
    path, ext = lib.source_path(item_id)
    f = Path(path)
    if ext.lower() not in ("mp4", "mov", "m4v"):
        raise HTTPException(400, f"Studio chỉ nhận mp4, mov, m4v (video này là .{ext}).")
    if f.stat().st_size > MAX_UPLOAD_MB * 1048576:
        raise HTTPException(400, f"Video {f.stat().st_size // 1048576}MB, vượt giới hạn {MAX_UPLOAD_MB}MB của Studio.")

    origin = _origin(item)
    query = {
        "name": f"{item_id}.{ext.lower()}", "khong_gian": page, "ma": item_id,
        "nguon_url": origin.get("url") or "", "nguon_nen_tang": origin.get("platform") or "",
        "nguon_kenh": origin.get("channel") or "", "tieu_de": item.get("title") or "",
        "mo_ta": (origin.get("description") or "")[:800],
        "quy_trinh": ((item.get("product") or {}).get("workflow") or "")[:80], "dich": ",".join(targets),
    }
    try:
        code, res = _call("POST", "/api/clipnest/nhan", query, file=f, timeout=UPLOAD_TIMEOUT)
        if code != 200:
            raise HTTPException(502, res.get("loi") or f"Studio trả mã {code}")
    except HTTPException as e:
        lib.set_publish(item_id, {"status": "error", "page": page, "targets": targets, "error": str(e.detail)})
        raise

    # Caption do ClipNest dịch sẵn (tiêu đề + mô tả của thành phẩm); Studio không ghi đè bản chủ page đã sửa
    note = None
    try:
        payload = json.dumps({"ma": item_id, "tieu_de": item.get("title") or "", "mo_ta": item.get("description") or ""}).encode("utf-8")
        cc, rc = _call("POST", "/api/clipnest/caption", {"khong_gian": page}, body=payload, timeout=30, content_type="application/json")
        if cc != 200:
            note = f"Chưa gửi được caption: {rc.get('loi') or cc}"
    except HTTPException as e:
        note = f"Chưa gửi được caption: {e.detail}"

    srt = lib._srt_path(item)
    if srt is not None:                                   # phụ đề lỗi không làm hỏng lần gửi: video đã sang rồi
        try:
            c2, r2 = _call("POST", "/api/clipnest/phu_de", {"khong_gian": page, "ma": item_id}, body=srt.read_bytes(), timeout=60)
            if c2 != 200:
                note = ((note + " · ") if note else "") + f"Chưa gửi được phụ đề: {r2.get('loi') or c2}"
        except (HTTPException, OSError) as e:
            note = ((note + " · ") if note else "") + f"Chưa gửi được phụ đề: {getattr(e, 'detail', e)}"
    lib.set_publish(item_id, {"status": _status_of(res), "page": page, "targets": targets,
                              "studio_status": res.get("trang_thai"), "dang": res.get("dang"), "error": note})
    return lib.public_item(lib.get_item(item_id))["publish"]


def _status_of(res: dict) -> str:
    """Trạng thái Studio -> dấu của ClipNest: sent (đã gửi, chưa đăng), partial (đã đăng một nền tảng), published (đủ)."""
    st, dang = res.get("trang_thai"), res.get("dang") or {}
    if st == "da_dang":
        return "published"
    return "partial" if dang else "sent"


# ---------------------------------------------------------------- đồng bộ
def sync(retry: bool = True) -> dict:
    """Hỏi Studio các video đã gửi tới đâu rồi; `retry` gửi lại những mục lỗi (Studio nhận theo mã nên không tạo bản thứ hai)."""
    lib.require_library()
    items = [i for i in lib.list_items() if (i.get("publish") or {}).get("status") in lib.PUBLISH_STATUSES]
    updated, retried, errors = 0, 0, []
    by_page: dict = {}
    for i in items:
        p = i["publish"]
        if p["status"] in ("sent", "partial") and p.get("page"):
            by_page.setdefault(p["page"], []).append(i)
    for page, group in by_page.items():
        try:
            code, res = _call("GET", "/api/clipnest/trang_thai", {"khong_gian": page})
        except HTTPException as e:
            errors.append(str(e.detail))
            break                                         # Studio không chạy thì khỏi thử tiếp từng page
        if code != 200:
            errors.append(res.get("loi") or f"Studio trả mã {code}")
            continue
        known = {m.get("ma"): m for m in res.get("muc") or []}
        for i in group:
            m = known.get(i["id"])
            if not m:
                continue                                  # Studio chưa có mục này (bị xoá sổ hoặc khác máy): giữ nguyên
            lib.set_publish(i["id"], {"status": _status_of(m), "page": page, "targets": i["publish"].get("targets"),
                                      "sent_at": i["publish"].get("sent_at"), "studio_status": m.get("trang_thai"), "dang": m.get("dang")})
            updated += 1
    if retry and not errors:
        for i in items:
            p = i["publish"]
            if p["status"] == "error" and p.get("page") and p.get("targets"):
                try:
                    send_item(i["id"], p["page"], p["targets"], force=True)
                    retried += 1
                except HTTPException as e:
                    errors.append(str(e.detail))
    return {"updated": updated, "retried": retried, "errors": errors[:5]}
