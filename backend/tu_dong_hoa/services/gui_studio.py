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

from backend.shared.constants.cau_hinh import THU_MUC_DU_LIEU
from backend.kho_video.services import kho as lib
from backend.ai.services import anh_bia_viet
from backend.dung_video.services import quy_trinh_chuan
from backend.shared.du_lieu.luu_tru import doc_json, ghi_json


STUDIO_FILE = Path(os.environ.get("STUDIO_FILE") or THU_MUC_DU_LIEU / "studio.json")
DEFAULT_URL = os.environ.get("STUDIO_URL") or "http://127.0.0.1:8787"
TARGETS = ("facebook", "youtube")
MAX_UPLOAD_MB = 300                    # giới hạn của Studio (/api/clipnest/nhan); báo trước để khỏi gửi vô ích
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
UPLOAD_TIMEOUT = 900
PROBE_TIMEOUT = 5
CHUNK = 1 << 20

# Tự đồng bộ: luồng nền hỏi Studio các video đã gửi tới đâu và gửi lại mục lỗi (tắt bằng STUDIO_AUTO=0)
AUTO_ENABLED = os.environ.get("STUDIO_AUTO", "1") != "0"
AUTO_INTERVAL = 300                    # giây giữa hai lần kiểm tra
AUTO_FIRST_DELAY = 30                  # chờ sau khi server khởi động rồi mới kiểm tra lần đầu
AUTO_MAX_RETRIES = 3                   # số lần tự gửi lại tối đa cho mỗi mục lỗi (thử tay bằng nút Đồng bộ thì không giới hạn)
AUTO_BACKOFF = (300, 900, 3600)        # giây chờ sau lần tự gửi lại lỗi thứ 1, 2, 3 (sau lần thứ 3 thì dừng, không còn lượt)

_lock = threading.Lock()
_sync_lock = threading.Lock()          # một lần đồng bộ tại một thời điểm (tay hay tự động)
_auto = {"last_run": None, "last": None}
_auto_started = False
_auto_stop = threading.Event()         # chỉ để test dừng luồng nền có kiểm soát


# ---------------------------------------------------------------- cấu hình
def _load_cfg() -> dict:
    d = doc_json(STUDIO_FILE, "file cấu hình Studio")
    d = d if isinstance(d, dict) else {}
    targets = [t for t in (d.get("targets") or []) if t in TARGETS]   # rỗng = chưa chọn: lúc gửi theo nền tảng đã kết nối
    return {"url": str(d.get("url") or DEFAULT_URL), "page": str(d.get("page") or ""), "targets": targets}


def _save_cfg(cfg: dict) -> None:
    ghi_json(STUDIO_FILE, cfg, "file cấu hình Studio")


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
    out = {**cfg, "reachable": False, "pages": [], "error": None,
           "auto": {"enabled": AUTO_ENABLED, "interval": AUTO_INTERVAL, "max_retries": AUTO_MAX_RETRIES, **_auto}}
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
        from backend.tu_dong_hoa.services import quy_trinh as wf
        for w in wf._load():
            if w.get("name") == name and (w.get("options") or {}).get("studio"):
                return w["options"]["studio"]
    except Exception:
        return None                                           # chỉ là gợi ý mặc định, không được làm hỏng việc gửi
    return None


def _danh_dau_thu_cong(item: dict) -> None:
    """Gửi tay xong thì ghi vào video GỐC của thành phẩm: công đoạn "Gửi sang Studio" đã xong (xanh) dù quy trình của nó không bật
    Studio. Chỉ là dấu hiển thị, lỗi ghi dấu không được làm hỏng việc đã gửi."""
    source_id = (item.get("product") or {}).get("source_id")
    if not source_id:
        return
    try:
        quy_trinh_chuan.record_manual(source_id, "publish", "Đã gửi Studio (thủ công)")
    except Exception:
        pass


def send_item(item_id: str, page: str | None = None, targets: list | None = None, force: bool = False, thu_cong: bool = False) -> dict:
    """Gửi một thành phẩm sang Studio. `thu_cong`: do người dùng bấm nút (không phải bước của quy trình), thành công thì đánh dấu
    công đoạn "Gửi sang Studio" của video gốc là đã xong."""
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
        if thu_cong:                                          # đã gửi từ trước (kể cả trước khi có dấu này): bấm tay thì cũng ghi dấu
            _danh_dau_thu_cong(item)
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
    # Ảnh bìa tiếng Việt (nếu đã tạo ở Kho hoặc bởi quy trình): Studio đặt làm ảnh bìa YouTube khi đăng
    cover = anh_bia_viet.anh_bia_cho_studio(item, origin)
    if cover is not None:
        try:
            c3, r3 = _call("POST", "/api/clipnest/anh_bia", {"khong_gian": page, "ma": item_id}, body=cover.read_bytes(),
                           timeout=60, content_type="image/jpeg")
            if c3 != 200:
                why = "Studio bản cũ chưa nhận ảnh bìa, hãy cập nhật Studio" if c3 == 404 else (r3.get("loi") or c3)
                note = ((note + " · ") if note else "") + f"Chưa gửi được ảnh bìa: {why}"
        except (HTTPException, OSError) as e:
            note = ((note + " · ") if note else "") + f"Chưa gửi được ảnh bìa: {getattr(e, 'detail', e)}"
    lib.set_publish(item_id, {"status": _status_of(res), "page": page, "targets": targets,
                              "studio_status": res.get("trang_thai"), "dang": res.get("dang"), "error": note})
    if thu_cong:
        _danh_dau_thu_cong(item)
    return lib.public_item(lib.get_item(item_id))["publish"]


def _status_of(res: dict) -> str:
    """Trạng thái Studio -> dấu của ClipNest: sent (đã gửi, chưa đăng), partial (đã đăng một nền tảng), published (đủ)."""
    st, dang = res.get("trang_thai"), res.get("dang") or {}
    if st == "da_dang":
        return "published"
    return "partial" if dang else "sent"


# ---------------------------------------------------------------- đồng bộ
def sync(retry: bool = True, auto: bool = False, now: float | None = None) -> dict:
    """Hỏi Studio các video đã gửi tới đâu rồi; `retry` gửi lại những mục lỗi (Studio nhận theo mã nên không tạo bản thứ hai).

    Bấm tay (auto=False) thì gửi lại mọi mục lỗi. Tự động (auto=True) chỉ gửi lại mục còn lượt (AUTO_MAX_RETRIES) và đã
    tới hạn chờ (AUTO_BACKOFF), mỗi lần lỗi tính một lượt; không chờ khoá nếu đang có lần đồng bộ khác."""
    lib.require_library()
    if not _sync_lock.acquire(blocking=not auto):
        return {"updated": 0, "retried": 0, "errors": [], "busy": True}
    try:
        return _sync_locked(retry, auto, time.time() if now is None else now)
    finally:
        _sync_lock.release()


def _muc_cua_studio() -> list:
    """Mục có dấu gửi sang Studio. Bỏ mục đăng bằng trình duyệt (`via == "browser"`, tu_dong_hoa/services/dang_trinh_duyet.py):
    Studio không biết chúng, tự gửi lại mục lỗi sẽ đẩy nhầm sang Studio."""
    return [i for i in lib.list_items()
            if (i.get("publish") or {}).get("status") in lib.PUBLISH_STATUSES and (i.get("publish") or {}).get("via") != "browser"]


def _sync_locked(retry: bool, auto: bool, now: float) -> dict:
    items = _muc_cua_studio()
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
            if p["status"] != "error" or not p.get("page") or not p.get("targets"):
                continue
            n = p.get("attempts") or 0
            if auto and (n >= AUTO_MAX_RETRIES or (p.get("retry_at") or 0) > now):
                continue                                  # hết lượt tự gửi lại, hoặc chưa tới giờ thử tiếp
            try:
                send_item(i["id"], p["page"], p["targets"], force=True)
                retried += 1
            except HTTPException as e:
                errors.append(str(e.detail))
                if auto:                                  # send_item đã ghi dấu lỗi (về 0 lượt); ghi lại số lượt đã dùng
                    n += 1
                    lib.set_publish(i["id"], {"status": "error", "page": p["page"], "targets": p["targets"], "error": str(e.detail),
                                              "attempts": n, "retry_at": now + AUTO_BACKOFF[min(n, len(AUTO_BACKOFF)) - 1]})
    return {"updated": updated, "retried": retried, "errors": errors[:5]}


# ---------------------------------------------------------------- tự đồng bộ
def auto_sync(now: float | None = None) -> dict | None:
    """Một vòng tự đồng bộ. Không có việc gì (không mục nào đã gửi chờ đăng hay lỗi tới hạn) thì không gọi Studio và trả None.

    Studio không chạy thì chờ chứ không tính lượt: lượt chỉ bị trừ khi Studio đang chạy mà việc gửi vẫn lỗi, nên mở máy
    qua đêm với Studio tắt không làm mục lỗi hết lượt."""
    if not lib.LIBRARY_ENABLED:
        return None
    now = time.time() if now is None else now
    items = _muc_cua_studio()
    waiting = any(i["publish"]["status"] in ("sent", "partial") and i["publish"].get("page") for i in items)
    due = any(
        i["publish"]["status"] == "error" and i["publish"].get("page") and i["publish"].get("targets")
        and (i["publish"].get("attempts") or 0) < AUTO_MAX_RETRIES and (i["publish"].get("retry_at") or 0) <= now
        for i in items)
    if not (waiting or due):
        return None
    try:
        _call("GET", "/api/khong_gian")                   # Studio đang chạy không?
    except HTTPException as e:
        res = {"updated": 0, "retried": 0, "errors": [str(e.detail)[:200]], "unreachable": True}
    else:
        res = sync(retry=True, auto=True, now=now)
    _auto.update(last_run=now, last=res)
    return res


def _auto_loop() -> None:
    if _auto_stop.wait(AUTO_FIRST_DELAY):
        return
    while True:
        try:
            auto_sync()
        except Exception:
            pass                                          # luồng nền không được chết vì một lỗi bất ngờ
        if _auto_stop.wait(AUTO_INTERVAL):
            return


def start_auto_sync() -> threading.Thread | None:
    """Gọi một lần khi server khởi động (lifespan trong backend/main.py). Trả luồng đã khởi động (None nếu tắt/đã chạy)."""
    global _auto_started
    if _auto_started or not AUTO_ENABLED:
        return None
    _auto_started = True
    t = threading.Thread(target=_auto_loop, daemon=True, name="clipnest-studio-sync")
    t.start()
    return t
